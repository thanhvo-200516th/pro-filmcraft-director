#!/usr/bin/env python3
"""R6.hygiene_ratchet tests. The scanner and the ratchet live in scripts/tools/hygiene_scan.py (the enforcement symbols the
ledger names, so tests/test_rules_ledger.py M1 can disable them and see the negative control fail).

`python3 tests/test_hygiene_ratchet.py --write-baseline COMMIT` rewrites the baseline from the git blobs of COMMIT.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "tests"))
import _harness  # noqa: E402

from hygiene_scan import (  # noqa: E402
    BASELINE, _nonzero, changed_since, current_files, ratchet_violations, scan_mjs, scan_py, write_baseline,
)


def test_scanner_catches_aliases() -> None:
    """Negative control: aliased subprocess without timeout / encoding, except-pass, open without encoding, os.system."""
    src = ("from subprocess import run as r\nimport subprocess as sp\nimport os\n"
           "def f():\n    r(['ls'], text=True)\n    sp.check_output(['ls'], timeout=3, text=True, encoding='utf-8')\n"
           "    try:\n        open('x').read()\n    except Exception:\n        pass\n    os.system('ls')\n"
           "    open('y', 'rb')\n    open('z', 'w', encoding='utf-8')\n    sp.Popen(['ls']).communicate()\n")
    c = scan_py(src)
    assert c["subprocess_no_timeout"] == 2 and c["text_no_encoding"] == 2, c      # r(): timeout + text; check_output: errors
    assert c["except_pass"] == 1 and c["open_no_encoding"] == 1 and c["os_shell"] == 1, c
    clean = ("import subprocess\ndef f():\n    subprocess.run(['ls'], text=True, encoding='utf-8', errors='replace', timeout=5)\n"
             "    with open('a', encoding='utf-8') as fh:\n        return fh.read()\n")
    assert not _nonzero(scan_py(clean)), scan_py(clean)
    js = "execSync('ls');\nspawnSync('ls', [], { timeout: 5000 });\nfunction execSync(x) {}\n"
    assert scan_mjs(js)["node_sync_no_timeout"] == 1, scan_mjs(js)
    with tempfile.TemporaryDirectory() as td:
        (Path(td) / "scripts").mkdir()
        (Path(td) / "scripts" / "bad.py").write_text("from subprocess import run as r\ndef f():\n    r(['ls'], text=True)\n"
                                                     "    try:\n        f()\n    except Exception:\n        pass\n",
                                                     encoding="utf-8")
        v = ratchet_violations({"files": {}}, root=Path(td), files=["scripts/bad.py"], changed=set())
        assert len(v) == 3, v
    print("[PASS] R6 scanner: aliased run / check_output / communicate, text without encoding, except-pass, open, os.system, "
          "execSync; a new file with violations fails the ratchet")


def test_scanner_resolves_bypass_forms() -> None:
    """Breach 16: the forms that used to hide a violation are counted (assignment alias, getattr, Popen().wait(), Path text I/O,
    swallowing excepts, os.spawn / exec); their clean spellings are not (negative controls of the scanner itself)."""
    bad = ("import subprocess, os\nfrom pathlib import Path\nfrom subprocess import Popen as P\n"
           "run = subprocess.run\nrun(['ls'], text=True)\n"                                            # alias: no timeout + text
           "getattr(subprocess, 'run')(['ls'])\n"                                            # getattr: still seen
           "getattr(subprocess, name)(['ls'])\n"                                                        # dynamic: unprovable
           "P(['ls']).wait()\np = subprocess.Popen(['ls'])\np.wait()\n"                                # wait without timeout
           "q = Path('x')\nq.read_text()\n(q / 'a').write_text('x')\nq.open('w')\nPath('y').open()\n"
           "for f in range(3):\n    try:\n        f()\n    except Exception:\n        continue\n"
           "def g():\n    try:\n        return 1\n    except OSError:\n        return None\n"
           "def h():\n    try:\n        return 1\n    except OSError:\n        None\n"
           "os.spawnlp(os.P_WAIT, 'ls', 'ls')\nos.execvp('ls', ['ls'])\nsh = os.system\nsh('ls')\n")
    c = scan_py(bad)
    assert c["subprocess_no_timeout"] == 5, c      # alias run, getattr literal, getattr dynamic, P().wait(), p.wait()
    assert c["text_no_encoding"] == 1, c
    assert c["path_text_no_encoding"] == 4, c
    assert c["except_swallow"] == 3, c
    assert c["os_exec"] == 2 and c["os_shell"] == 1, c
    good = ("import subprocess, os\nfrom pathlib import Path\nrun = subprocess.run\n"
            "run(['ls'], text=True, encoding='utf-8', errors='replace', timeout=3)\n"
            "p = subprocess.Popen(['ls'])\np.wait(timeout=3)\np.communicate(timeout=3)\n"
            "q = Path('x')\nq.read_text(encoding='utf-8')\nq.write_text('x', encoding='utf-8')\nq.open('rb')\nq.open('w', encoding='utf-8')\n"
            "from PIL import Image\nImage.open('a')\nimport threading\ne = threading.Event()\ne.wait()\n"
            "def g():\n    try:\n        return 1\n    except OSError as exc:\n        raise RuntimeError('x') from exc\n")
    assert not _nonzero(scan_py(good)), scan_py(good)
    print("[PASS] R6 scanner resolves alias assignments, getattr, Popen.wait, Path text I/O, swallowing excepts and os.spawn / exec; "
          "clean spellings stay at 0")


ESCAPES = {         # breach 9: each spelling hides a subprocess / os / open call from a name-only scan -> (source, category counted)
    "star import": ("from subprocess import *\nrun(['ls'])\n", "subprocess_no_timeout"),
    "star import banned": ("from os import *\n", "dynamic_import"),
    "__import__": ("__import__('subprocess').run(['ls'])\n", "subprocess_no_timeout"),
    "__import__ banned": ("__import__('subprocess')\n", "dynamic_import"),
    "__import__ non-literal banned": ("__import__(name)\n", "dynamic_import"),
    "import_module": ("import importlib\nimportlib.import_module('subprocess').run(['ls'])\n", "subprocess_no_timeout"),
    "import_module banned": ("import importlib\nimportlib.import_module('os')\n", "dynamic_import"),
    "import_module from-alias": ("from importlib import import_module as im\nim('os').system('ls')\n", "os_shell"),
    "import_module chained non-literal": ("import importlib\nimportlib.import_module(n).run(['ls'])\n", "dynamic_import"),
    "__import__ alias": ("imp = __import__\nimp('subprocess').run(['ls'])\n", "subprocess_no_timeout"),
    "getattr(builtins, '__import__')": ("import builtins\ngetattr(builtins, '__import__')('os').system('ls')\n", "os_shell"),
    "attribute-held Popen": ("import subprocess\nclass A:\n    def f(self):\n        self.p = subprocess.Popen(['ls'])\n"
                             "        self.p.wait()\n", "subprocess_no_timeout"),
    "with Popen as attribute": ("import subprocess\nclass A:\n    def f(self):\n        with subprocess.Popen(['ls']) as self.p:\n"
                                "            self.p.wait()\n", "subprocess_no_timeout"),
    "dict-held alias": ("import subprocess\nT = {'r': subprocess.run}\nT['r'](['ls'])\n", "subprocess_no_timeout"),
    "dict-held alias, dynamic key": ("import subprocess\nT = {'r': subprocess.run}\nT[k](['ls'])\n", "subprocess_no_timeout"),
    "dict-held alias, .get": ("import subprocess\nT = {'r': subprocess.run}\nT.get('r')(['ls'])\n", "subprocess_no_timeout"),
    "dict item assignment": ("import subprocess\nT = {}\nT['r'] = subprocess.run\nT['r'](['ls'])\n", "subprocess_no_timeout"),
    "list-held alias": ("import subprocess\nL = [subprocess.run]\nL[0](['ls'])\n", "subprocess_no_timeout"),
    "dict-held os.system": ("import os\nT = {'s': os.system}\nT['s']('ls')\n", "os_shell"),
    "attribute-held Path": ("from pathlib import Path\nclass A:\n    def f(self):\n        self.out = Path('x')\n"
                            "        self.out.open('w')\n", "path_text_no_encoding"),
}
ESCAPES_CLEAN = [       # the same shapes written correctly stay at 0 (so the new resolution is not a blanket ban)
    "import subprocess\nT = {'r': subprocess.run}\nT['r'](['ls'], timeout=3)\n",
    "import subprocess\nclass A:\n    def f(self):\n        self.p = subprocess.Popen(['ls'])\n        self.p.wait(timeout=3)\n",
    "import importlib\nmod = importlib.import_module(name)\nmod.run()\n",
    "from pathlib import Path\nclass A:\n    def f(self):\n        self.out = Path('x')\n        self.out.open('w', encoding='utf-8')\n",
]


def test_scanner_resolves_alias_escapes() -> None:
    """Breach 9: star imports, __import__, importlib.import_module, attribute-held Popen / Path and dict / list-held aliases were
    invisible. Every spelling is its own case, so weakening one resolution (skip star imports, ignore attribute targets, first
    dict key only, drop the __import__ origin ...) turns exactly that case red."""
    missed = [name for name, (src, cat) in ESCAPES.items() if scan_py(src)[cat] < 1]
    assert not missed, f"alias escapes the scan does not count: {missed}"
    dirty = [src for src in ESCAPES_CLEAN if _nonzero(scan_py(src))]
    assert not dirty, [(src, _nonzero(scan_py(src))) for src in dirty]
    print(f"[PASS] R6 scanner: {len(ESCAPES)} alias-escape spellings are counted, {len(ESCAPES_CLEAN)} clean spellings stay 0")


def test_r6_changed_file_with_dynamic_import_fails() -> None:
    """`dynamic_import` is not ratchet-only: a file changed / added after the baseline is 0, an unchanged file is held at its baseline (0)."""
    with tempfile.TemporaryDirectory() as td:
        (Path(td) / "scripts").mkdir()
        (Path(td) / "scripts" / "x.py").write_text("from subprocess import *\n", encoding="utf-8")
        v = ratchet_violations({"files": {}}, root=Path(td), files=["scripts/x.py"], changed={"scripts/x.py"})
        v2 = ratchet_violations({"files": {}}, root=Path(td), files=["scripts/x.py"], changed=set())
    assert len(v) == 1 and "dynamic_import" in v[0] and v2 and "dynamic_import" in v2[0], (v, v2)
    print("[PASS] R6 ratchet: a star import fails whether the file changed or not (baseline 0)")


def test_r6_ratchet_only_categories() -> None:
    """A swallowing except in a file added after the baseline fails; at the baseline count in an existing file it passes."""
    src = "def f():\n    try:\n        return 1\n    except OSError:\n        return None\n"
    with tempfile.TemporaryDirectory() as td:
        (Path(td) / "scripts").mkdir()
        (Path(td) / "scripts" / "new.py").write_text(src, encoding="utf-8")
        v = ratchet_violations({"files": {}}, root=Path(td), files=["scripts/new.py"], changed={"scripts/new.py"})
        assert len(v) == 1 and "except_swallow" in v[0], v
        ok = ratchet_violations({"files": {"scripts/new.py": {"except_swallow": 1}}}, root=Path(td), files=["scripts/new.py"],
                                changed={"scripts/new.py"})
        assert ok == [], ok
    print("[PASS] R6 ratchet-only categories: new file 0, existing file limited to its baseline count")


def test_r6_clean_module_passes() -> None:
    """Positive control: a new module with timeout / encoding / errors and no except-pass is clean."""
    with tempfile.TemporaryDirectory() as td:
        (Path(td) / "scripts").mkdir()
        (Path(td) / "scripts" / "good.py").write_text(
            "import subprocess\ndef f():\n    try:\n        return subprocess.run(['ls'], text=True, encoding='utf-8', "
            "errors='replace', timeout=5, check=False)\n    except OSError as exc:\n        raise RuntimeError(exc) from exc\n",
            encoding="utf-8")
        v = ratchet_violations({"files": {}}, root=Path(td), files=["scripts/good.py"], changed={"scripts/good.py"})
        assert v == [], v
    print("[PASS] R6 positive control: a clean new module has 0 violations")


def test_hygiene_ratchet() -> None:
    base = json.loads(BASELINE.read_text(encoding="utf-8"))
    changed = changed_since(base["baseline_commit"])
    if changed is None:
        print("note: git unavailable; ratchet against baseline counts only (changed-file zero rule not checked)")
    bad = ratchet_violations(base, changed=changed)
    assert not bad, f"{len(bad)} hygiene regressions:\n  " + "\n  ".join(bad)
    print(f"[PASS] R6 hygiene ratchet: {len(current_files())} files at or below baseline {base['baseline_commit'][:7]}; "
          f"{len(changed or ())} changed / added files at 0")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--write-baseline"] and len(sys.argv) in (3, 4):
        d = write_baseline(sys.argv[2], soft_from_tree="--soft-from-tree" in sys.argv)
        print(f"baseline {d['baseline_commit'][:7]}: {d['files_scanned']} files scanned, {len(d['files'])} with findings, "
              f"totals {d['totals']}")
        raise SystemExit(0)
    raise SystemExit(_harness.main(globals()))
