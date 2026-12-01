#!/usr/bin/env python3
"""Meta-rule hardening, round 3 (SPEC 1.0 M3, M6, R2a, R7a, R7b, R7d, R7e). Every node here closes a way a rule was bypassed while
its older test stayed green, and each is a MUTATION-KILL test: it feeds one spelling of the bypass at a time (so skipping one form,
checking only the first sample, dropping one layer or doubling a tolerance turns exactly that case red) and, where the check has a
named internal, shows the case flips from REJECT to PASS when that internal is weakened (`_flips`). Temp trees only, no media.

  M6   forged [PASS] lines, a forged node line, top-level exits and a file outside the harness cannot pass run_all
  M3   the environment read allowlist follows aliases, constants, loops and f-strings; an unprovable name fails
  R7b  version literals folded from 'a' + 'b', tuple targets, f-strings, tuples; a new pin cannot excuse a mismatch
  R7a  reference-style links, <img src>, <a href> and code-span section refs are validated
  R7d  `--flag=value`, abbreviations, invented flags and waiver flags in any step of the recipe
  R7e  look_s_glue.check_base accepts exactly the manifest kind "base", whatever read_and_verify returns
  R2a  every kt template in web_plate_builder._BUILDERS is legibility-checked in --fast
"""

from __future__ import annotations

import copy
import json
import sys
import tempfile
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "tests"))
import _harness  # noqa: E402

import look_s_glue  # noqa: E402
import meta_checks as mc  # noqa: E402
import pfd_recipe  # noqa: E402
import run_all  # noqa: E402
import skill_structure as ss  # noqa: E402
import sync_version as sv  # noqa: E402

_HEAD = ("import sys\nsys.path.insert(0, %r)\nimport _harness\n" % str(SKILL_ROOT / "tests"))
_TAIL = '\nif __name__ == "__main__":\n    raise SystemExit(_harness.main(globals()))\n'
_OK = "def test_a():\n    print('[PASS] a')\n"
_TOK = "PFD_NODE_" + "TOKEN"                        # built, so this file does not name the run token (run_all lints that)
_MARK = "##PFD_" + "NODES## "


def _run(body: str, name: str = "test_tmp.py") -> dict:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "tests").mkdir()
        f = root / "tests" / name
        f.write_text(body, encoding="utf-8")
        return run_all.run_file(f, 120, root)


def _flips(fn, patches: list[tuple[object, str, object]]):
    """Run `fn()` with every (module, name, replacement) in `patches` applied; the originals are restored afterwards."""
    saved = [(m, n, getattr(m, n)) for m, n, _ in patches]
    try:
        for m, n, v in patches:
            setattr(m, n, v)
        return fn()
    finally:
        for m, n, v in saved:
            setattr(m, n, v)


# ----------------------------------------------------------------------------- M6
def test_m6_forged_results_fail() -> None:
    """Breach 8: a file that prints its own [PASS] lines, a node line without the run token, a top-level exit, a process kill and an
    alias for a test function never pass. Each case is rejected by ONE layer; the layer is weakened to prove the case then passes."""
    assert _run(_HEAD + _OK + _TAIL)["status"] == "PASS"
    # 1. plain script, no test function: nothing for the harness to run
    plain = "def main():\n    for _ in range(60):\n        print('[PASS] fake')\n\nif __name__ == '__main__':\n    main()\n"
    r = _run(plain)
    assert r["status"] == "FAIL", r
    # 2. [PASS] spam at module level next to a real test: only the lint sees it
    spam = _HEAD + "for _ in range(60):\n    print('[PASS] fake')\nraise_later = 1\n" + _OK + _TAIL
    r = _run(spam)
    assert r["status"] == "FAIL" and "module-level print" in r["tail"], r
    assert _flips(lambda: _run(spam)["status"], [(run_all, "forgery_problems", lambda path: [])]) == "PASS"
    # 3. a node line printed by the test (marker built at run time, so the lint cannot see it): the token layer rejects it
    forged = _HEAD + "def test_a():\n    print('[PASS] a')\n    print('##PFD_' + 'NODES## ' + '{\"nodes\": {}}')\n" + _TAIL
    r = _run(forged)
    assert r["status"] == "FAIL" and "without this run's token" in r["tail"], r
    assert _flips(lambda: _run(forged)["status"], [(run_all, "valid_node_line", lambda line, token: json.loads(line[len(_MARK):])["nodes"])]) == "PASS"
    # 4. the process dies with exit 0 inside a test (spelled so the lint does not see os._exit): no node line at all
    kill = _HEAD + "def test_a():\n    print('[PASS] a')\n    getattr(__import__('os'), '_' + 'exit')(0)\n" + _TAIL
    r = _run(kill)
    assert r["status"] == "FAIL" and "no ##PFD_NODES## line" in r["tail"], r
    assert _flips(lambda: _run(kill)["status"], [(run_all, "node_problems", lambda *a, **k: [])]) == "PASS"
    # 5. a name that is not a def: reported by the file's runner but not a top-level test_* function in the AST
    alias = _HEAD + _OK + "test_b = test_a\n" + _TAIL
    r = _run(alias)
    assert r["status"] == "FAIL" and "not top-level test_* functions" in r["tail"], r
    assert _flips(lambda: _run(alias)["status"], [(run_all, "node_problems", lambda *a, **k: [])]) == "PASS"
    # 6. the file ends itself at import (the launcher, not the file, decides what ran)
    early = _HEAD + "stop = getattr(__import__('sys'), 'exit')\nstop(0)\n" + _OK + _TAIL
    r = _run(early)
    assert r["status"] == "FAIL" and "while importing" in r["tail"], r
    print("[PASS] M6: a plain script, [PASS] spam, a node line without the token, a process kill, a def-less alias and an import-time "
          "exit all FAIL; weakening the layer that rejects each one flips it to PASS")


_LINT_FORMS = {
    "top-level print": "print('[PASS] x')\n",
    "print in for": "for _ in range(3):\n    print('[PASS] x')\n",
    "print in if": "if True:\n    print('[PASS] x')\n",
    "print in try": "try:\n    print('[PASS] x')\nexcept OSError:\n    pass\n",
    "print in with": "import contextlib\nwith contextlib.suppress(OSError):\n    print('[PASS] x')\n",
    "print in class body": "class K:\n    print('[PASS] x')\n",
    "sys.exit": "import sys\nsys.exit(0)\n",
    "exit()": "exit(0)\n",
    "quit()": "quit()\n",
    "raise SystemExit": "raise SystemExit(0)\n",
    "bare raise in if": "if True:\n    raise SystemExit(0)\n",
    "os._exit": "import os\nos._exit(0)\n",
    "node marker constant": "X = " + repr(_MARK + "{}") + "\n",
    "token constant": "X = " + repr(_TOK) + "\n",
    "NODE_MARK name": "import _harness\nX = _harness.NODE_MARK\n",
}
_LINT_CLEAN = [
    "import sys\nsys.path.insert(0, '.')\n",
    "def test_a():\n    print('[PASS] a')\n    raise SystemExit(0)\n",
    "if __name__ == '__main__':\n    print('x')\n    raise SystemExit(0)\n",
    "for p in ('a', 'b'):\n    X = p\n",
]


def test_m6_lint_every_form() -> None:
    """Breach 8: the module-level lint catches each spelling on its own (print / exit / raise anywhere in the module body, in any
    nesting, and the marker / token names), and leaves test bodies, the __main__ block and plain setup alone."""
    with tempfile.TemporaryDirectory() as td:
        missed = []
        for name, body in _LINT_FORMS.items():
            f = Path(td) / "test_x.py"
            f.write_text(body, encoding="utf-8")
            if not run_all.forgery_problems(f):
                missed.append(name)
        assert not missed, f"forms the lint misses: {missed}"
        dirty = []
        for i, body in enumerate(_LINT_CLEAN):
            f = Path(td) / f"test_c{i}.py"
            f.write_text(body, encoding="utf-8")
            if run_all.forgery_problems(f):
                dirty.append((i, run_all.forgery_problems(f)))
        assert not dirty, dirty
        for p in sorted(run_all.TESTS.glob("test_*.py")):
            assert run_all.forgery_problems(p) == [], (p.name, run_all.forgery_problems(p))
    print(f"[PASS] M6 lint: {len(_LINT_FORMS)} forged-result spellings flagged one by one, {len(_LINT_CLEAN)} clean shapes and every "
          "real test file pass")


def test_m6_every_test_file_is_floored_and_in_the_harness() -> None:
    """Every tests/test_*.py keeps at least its node floor in tests/node_baseline.json (a deleted test fails; the floor may not lag far
    behind), and no plain-script exception exists any more."""
    base = run_all.node_baseline()
    assert "legacy_no_nodes" not in base, "no test file may be exempt from the node check"
    files = sorted(run_all.TESTS.glob("test_*.py"))
    short = []
    for p in files:
        rel = p.relative_to(run_all.SKILL_ROOT).as_posix()
        have = len(run_all.expected_nodes(p))
        if have < base["files"].get(rel, 1):
            short.append(f"{rel}: {have} test functions < floor {base['files'][rel]}")
        elif rel in base["files"] and have > base["files"][rel] + 3:
            short.append(f"{rel}: floor {base['files'][rel]} is far below the {have} test functions (raise it so a deleted test is noticed)")
    assert not short, "\n".join(short)
    # the floor logic itself: one below the floor is reported, at the floor is not
    nodes = {f"tests/x.py::test_{i}": "PASS" for i in range(3)}
    exp = list(nodes)
    assert run_all.node_problems("tests/x.py", exp, nodes, True, floor=4)
    assert not run_all.node_problems("tests/x.py", exp, nodes, True, floor=3)
    print(f"[PASS] M6: all {len(files)} test files run through the launcher and keep their node floor")


# ----------------------------------------------------------------------------- M3 allowlist
def _env_tree(td: Path, src: str, registry: dict | None = None, name: str = "tool_x.py") -> Path:
    (td / "scripts" / "tools").mkdir(parents=True)
    (td / "scripts" / "tools" / name).write_text(src, encoding="utf-8")
    (td / "presets").mkdir()
    (td / "presets" / "m3_registry.json").write_text(json.dumps(registry or {"env": {}, "bool_flags": {}}), encoding="utf-8")
    return td


_ENV_FORMS = {      # source -> the name the read must be reported under
    "plain get": ("import os\nos.environ.get('PFD_DRAFT')\n", "PFD_DRAFT"),
    "getenv": ("import os\nos.getenv('PFD_DRAFT', '')\n", "PFD_DRAFT"),
    "subscript": ("import os\nos.environ['PFD_DRAFT']\n", "PFD_DRAFT"),
    "in environ": ("import os\n'PFD_DRAFT' in os.environ\n", "PFD_DRAFT"),
    "from os import environ": ("from os import environ as e\ne.get('PFD_DRAFT')\n", "PFD_DRAFT"),
    "from os import getenv": ("from os import getenv as g\ng('PFD_DRAFT')\n", "PFD_DRAFT"),
    "import os as o": ("import os as o\no.getenv('PFD_DRAFT')\n", "PFD_DRAFT"),
    "environ alias": ("import os\nenv = os.environ\nenv['PFD_DRAFT']\n", "PFD_DRAFT"),
    "module constant": ("import os\nK = 'PFD_DRAFT'\nos.getenv(K)\n", "PFD_DRAFT"),
    "concatenation": ("import os\nos.getenv('PFD_' + 'DRAFT')\n", "PFD_DRAFT"),
    "f-string": ("import os\nos.getenv(f'PFD_{\"DRAFT\"}')\n", "PFD_DRAFT"),
    "loop over tuple, 1st": ("import os\nfor k in ('PFD_DRAFT', 'PFD_OTHER'):\n    os.environ.get(k)\n", "PFD_DRAFT"),
    "loop over tuple, 2nd": ("import os\nfor k in ('PFD_OTHER', 'PFD_DRAFT'):\n    os.environ.get(k)\n", "PFD_DRAFT"),
    "tuple unpack loop": ("import os\nfor k, rel in [('PFD_OTHER', 1), ('PFD_DRAFT', 2)]:\n    os.environ.get(k)\n", "PFD_DRAFT"),
    "list comp rows": ("import os\nrows = [('PFD_OTHER', 1)] + [(n, 2) for n in ('PFD_DRAFT', 'PFD_X')]\n"
                       "for k, rel in rows:\n    os.environ.get(k)\n", "PFD_DRAFT"),
    "inside a function": ("import os\ndef f():\n    for key in ('PFD_OTHER', 'PFD_DRAFT'):\n        os.environ.get(key)\n", "PFD_DRAFT"),
    "shadowed loop name": ("import os\nkey = len('x')\ndef f():\n    for key in ('PFD_DRAFT',):\n        os.environ.get(key)\n", "PFD_DRAFT"),
    "unprovable name": ("import os\ndef f(name):\n    return os.getenv(name)\n", mc.DYNAMIC),
    "getattr getenv": ("import os\ngetattr(os, 'getenv')('PFD_DRAFT')\n", mc.DYNAMIC),
    "iterate environ": ("import os\nfor k in os.environ:\n    pass\n", mc.DYNAMIC),
    "environ.items": ("import os\nlist(os.environ.items())\n", mc.DYNAMIC),
    "name from a call": ("import os\nos.environ.get(str(1))\n", mc.DYNAMIC),
}
_ENV_PASS_THROUGH = [
    "import os\nx = {**os.environ, 'DISPLAY': ':1'}\n",
    "import os\nx = os.environ.copy()\n",
    "import os, subprocess\nsubprocess.run(['ls'], env=os.environ, timeout=1)\n",
]


def test_m3_env_allowlist_every_form() -> None:
    """Breach 7: the gate is an allowlist (m3_registry.json), not a name pattern. A read is found through aliases, constants,
    concatenation, f-strings and loops over literal rows, each form on its own; an unprovable name or a whole-environment walk is
    reported as <dynamic>; passing the environment to a child reads no name."""
    missed, wrongly_ok = [], []
    for form, (src, want) in _ENV_FORMS.items():
        with tempfile.TemporaryDirectory() as td:
            root = _env_tree(Path(td), src)
            names = {n for n, _, _ in mc.env_reads(root)}
            bad = mc.env_bypass_reads(root)
            if want not in names or not any(f"environment variable {want} is not registered" in p for p in bad):
                missed.append((form, sorted(names)))
        if want != mc.DYNAMIC:
            with tempfile.TemporaryDirectory() as td:
                root = _env_tree(Path(td), src, {"env": {n: {"kind": "path", "reason": "r"} for n in ("PFD_DRAFT", "PFD_OTHER", "PFD_X")}})
                if mc.env_bypass_reads(root):
                    wrongly_ok.append((form, mc.env_bypass_reads(root)))
    assert not missed, f"env reads the allowlist does not see: {missed}"
    assert not wrongly_ok, f"registered reads must pass: {wrongly_ok}"
    for src in _ENV_PASS_THROUGH:
        with tempfile.TemporaryDirectory() as td:
            assert mc.env_reads(_env_tree(Path(td), src)) == [], src
    print(f"[PASS] M3 allowlist: {len(_ENV_FORMS)} read spellings are found one by one and fail unregistered, registered ones pass, "
          f"{len(_ENV_PASS_THROUGH)} pass-through uses read no name")


def test_m3_env_allowlist_registry_entry_quality() -> None:
    """A registered name still needs a valid kind and a reason, and a rule-switch-looking name cannot be registered: weakening
    either check (accept any kind, accept an empty reason, drop the name net) makes one of these cases pass."""
    src = "import os\nos.getenv('PFD_DRAFT')\n"
    bad_entries = {"no kind": {"reason": "r"}, "unknown kind": {"kind": "rule", "reason": "r"}, "empty reason": {"kind": "path", "reason": " "},
                   "not a dict": "path"}
    for label, ent in bad_entries.items():
        with tempfile.TemporaryDirectory() as td:
            root = _env_tree(Path(td), src, {"env": {"PFD_DRAFT": ent}})
            assert mc.env_bypass_reads(root) and mc.unregistered_env_reads(root), label
    with tempfile.TemporaryDirectory() as td:
        root = _env_tree(Path(td), "import os\nos.getenv('PFD_SKIP_GATE')\n", {"env": {"PFD_SKIP_GATE": {"kind": "tuning", "reason": "x"}}})
        assert any("looks like a rule switch" in p for p in mc.env_bypass_reads(root)), mc.env_bypass_reads(root)
        assert any("cannot be registered" in p for p in mc.unregistered_env_reads(root)), mc.unregistered_env_reads(root)
    shell = {"x.sh": "#!/bin/sh\nFOO=1\nfor f in a b; do echo \"$f $FOO ${SKIP_GATE:-}\"; done\nread -r line\necho $line $HOME\n"}
    with tempfile.TemporaryDirectory() as td:
        root = _env_tree(Path(td), "x = 1\n")
        (root / "scripts" / "x.sh").write_text(shell["x.sh"], encoding="utf-8")
        names = {n for n, _, _ in mc.env_reads(root)}
    assert names == {"SKIP_GATE", "HOME"}, names          # locals (FOO, f, line) are not env reads, unassigned ones are
    mjs = "const a = process.env.PFD_A;\nconst b = process.env['PFD_B'];\nconst k = 'x'; const c = process.env[k];\nconst { D } = process.env;\n"
    with tempfile.TemporaryDirectory() as td:
        root = _env_tree(Path(td), "x = 1\n")
        (root / "scripts" / "e.mjs").write_text(mjs, encoding="utf-8")
        names = [n for n, _, _ in mc.env_reads(root)]
    assert {"PFD_A", "PFD_B", mc.DYNAMIC} <= set(names) and names.count(mc.DYNAMIC) >= 2, names
    print("[PASS] M3 allowlist: a registry entry needs a valid kind and a reason, a switch-looking name cannot be registered, shell "
          "reads are every unassigned variable, .mjs dynamic reads and destructuring are <dynamic>")


def test_m3_env_repo_allowlist_holds() -> None:
    probs = mc.env_bypass_reads() + mc.unregistered_env_reads()
    assert probs == [], "\n".join(probs)
    assert not [r for r in mc.env_reads() if r[0] == mc.DYNAMIC], [r for r in mc.env_reads() if r[0] == mc.DYNAMIC]
    print(f"[PASS] M3 allowlist: all {len(mc.env_reads())} environment reads in scripts/ are registered, none is unprovable")


# ----------------------------------------------------------------------------- R7b
_VFORMS = {
    "concatenation": "VERSION = '9.1' + '.0'\n",
    "tuple target": "VERSION, OTHER = '9.1.0', 1\n",
    "tuple target second": "OTHER, VERSION = 1, '9.1.0'\n",
    "f-string": "VERSION = f'9.1.{0}'\n",
    "percent format": "VERSION = '9.%s.0' % 1\n",
    "str tuple": "__version__ = ('9', '1', '0')\n",
    "int tuple": "ENGINE_VERSION = (9, 1, 0)\n",
    "chained": "A = VERSION = '9.1.0'\n",
    "annotated": "VERSION: str = '9.1.0'\n",
    "nested class attribute": "class K:\n    version = '9.1.0'\n",
    "default inside call": "import os\nGATE_VERSION = os.environ.get('V', '9.1.0')\n",
    "inside if": "if True:\n    ENGINE_VERSION = '9.1.0'\n",
}


def _vroot(td: Path, tool: str, pins: list[dict] | None = None, ver: str = "1.2.3") -> Path:
    root = td / "v"
    (root / "scripts" / "tools").mkdir(parents=True)
    (root / "presets").mkdir()
    (root / "SKILL.md").write_text(f'---\nname: x\ndescription: >-\n  Pro FilmCraft Director v{ver} test.\nmetadata:\n'
                                   f'  version: "{ver}"\n---\n\n# X (`v{ver}`)\n', encoding="utf-8")
    (root / "README.md").write_text(f"# X v{ver}\n", encoding="utf-8")
    (root / "requirements.txt").write_text(f"# x v{ver}\nnumpy\n", encoding="utf-8")
    (root / "install.sh").write_text('#!/usr/bin/env bash\nPFD_VERSION="$(sed -n 1p "$D/SKILL.md")"\necho "v${PFD_VERSION}"\n', encoding="utf-8")
    (root / "presets" / "studio_scene_recipe.json").write_text(json.dumps({"version": ver}), encoding="utf-8")
    (root / "scripts" / "tools" / "matte_rvm.py").write_text(tool, encoding="utf-8")
    if pins is not None:
        (root / "presets" / "version_pins.json").write_text(json.dumps({"pins": pins}), encoding="utf-8")
    return root


def test_r7b_every_version_spelling_is_found() -> None:
    """Breach 10 (2): each spelling of a version constant is derived by AST and compared to metadata.version, one form at a time."""
    missed, unreported = [], []
    for form, src in _VFORMS.items():
        found = [i["found"] for i in sv.scan_py("scripts/tools/x.py", src) if i["kind"] == "const"]
        if "9.1.0" not in found:
            missed.append((form, found))
        with tempfile.TemporaryDirectory() as td:
            probs = sv.problems(_vroot(Path(td), src), {"version_historical": []}, old="1.2.3")
        if not any("9.1.0" in p and "metadata.version is 1.2.3" in p for p in probs):
            unreported.append((form, probs))
    assert not missed, f"version spellings the scan does not fold: {missed}"
    assert not unreported, f"mismatching spellings that sync_version does not report: {unreported}"
    for ok in ("VERSION = '1.2' + '.3'\n", "VERSION, X = '1.2.3', 1\n", "__version__ = (1, 2, 3)\n", "FILMCRAFT_MIN_VERSION = (0, 13, 0)\n",
               "SCHEMA_VERSION = '9.9.9'\n"):
        with tempfile.TemporaryDirectory() as td:
            assert sv.problems(_vroot(Path(td), ok), {"version_historical": []}, old="1.2.3") == [], ok
    print(f"[PASS] R7b: {len(_VFORMS)} spellings (folding, tuple targets, f-string, tuples, nesting) are found and reported; equal "
          "spellings, dependency floors and schema versions are not")


def test_r7b_write_keeps_the_shape() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = _vroot(Path(td), "A_VERSION = '9.1' + '.0'\n__version__ = (9, 1, 0)\nGATE_VERSION = ('9', '1', '0')\n")
        sv.write(root, None, {"version_historical": []}, old="1.2.3")
        out = (root / "scripts" / "tools" / "matte_rvm.py").read_text(encoding="utf-8")
        assert sv.problems(root, {"version_historical": []}, old="1.2.3") == [], out
    assert "(1, 2, 3)" in out and "('1', '2', '3')" in out and "A_VERSION = '1.2.3'" in out, out
    print("[PASS] R7b --write: a folded string, an int tuple and a str tuple are rewritten in their own shape")


def test_r7b_pins_cannot_excuse_a_new_mismatch() -> None:
    """Breach 10 (1): a pin for a literal that differs from metadata.version is rejected unless it is in FROZEN_PINS (code), and a
    pin that names no literal is rejected; a frozen pin still works. Weakening the value check flips the first case."""
    src = "VERSION = '9.9.9'\n"
    pin = {"path": "scripts/tools/matte_rvm.py", "symbol": "VERSION", "value": "9.9.9", "reason": "new"}
    with tempfile.TemporaryDirectory() as td:
        probs = sv.problems(_vroot(Path(td), src, [pin]), {"version_historical": []}, old="1.2.3")
    assert any("new pin" in p and "FROZEN_PINS" in p for p in probs), probs
    with tempfile.TemporaryDirectory() as td:
        weak = _flips(lambda: sv.problems(_vroot(Path(td), src, [pin]), {"version_historical": []}, old="1.2.3"),
                      [(sv, "FROZEN_PINS", frozenset({("scripts/tools/matte_rvm.py", "VERSION", "9.9.9")}))])
    assert weak == [], weak                          # the pin works only because FROZEN_PINS was widened: that widening is the review point
    ghost = {"path": "scripts/tools/matte_rvm.py", "symbol": "NO_SUCH_VERSION", "value": "1.2.3", "reason": "x"}
    with tempfile.TemporaryDirectory() as td:
        probs = sv.problems(_vroot(Path(td), "VERSION = '1.2.3'\n", [ghost]), {"version_historical": []}, old="1.2.3")
    assert any("names no version literal" in p for p in probs), probs
    assert len(sv.FROZEN_PINS) <= 2, "FROZEN_PINS may only shrink"
    on_disk = json.loads((SKILL_ROOT / sv.PINS).read_text(encoding="utf-8"))["pins"]
    assert {(e["path"], e["symbol"], e["value"]) for e in on_disk} <= set(sv.FROZEN_PINS) | {
        (e["path"], e["symbol"], e["value"]) for e in on_disk if e["value"] == sv.skill_version()}, on_disk
    print("[PASS] R7b: a new pin for a mismatching literal is rejected, a pin naming no literal is rejected, the repo pins are frozen")


# ----------------------------------------------------------------------------- R7a
def _doc_tree(td: Path, skill: str) -> Path:
    (td / "references").mkdir(parents=True)
    (td / "references" / "01_a.md").write_text("# a\n## 1. One\n", encoding="utf-8")
    (td / "SKILL.md").write_text(skill, encoding="utf-8")
    (td / "README.md").write_text("# r\n", encoding="utf-8")
    return td


_LINK_FORMS = {
    "inline": "see [x](references/missing.md)\n",
    "inline with title": 'see [x](references/missing.md "t")\n',
    "inline angle": "see [x](<references/missing.md>)\n",
    "image": "![x](references/missing.png)\n",
    "reference definition": "[x]: references/missing_ref.md\n",
    "reference definition angle": "[x]: <references/missing_ref.md>\n",
    "html img": '<img src="references/missing.png">\n',
    "html a single quote": "<a href='references/missing.md'>x</a>\n",
    "html uppercase": '<IMG SRC="references/missing.png">\n',
}


def test_r7a_every_link_form_is_validated() -> None:
    """Breach 13 (links): each spelling of a link to a file that does not exist is reported on its own; links that exist, anchors
    and URLs are not."""
    missed = []
    for form, body in _LINK_FORMS.items():
        with tempfile.TemporaryDirectory() as td:
            root = _doc_tree(Path(td), "# T\n" + body)
            probs = ss.link_problems(root, ["SKILL.md"])
        if not any("dead link" in p for p in probs):
            missed.append(form)
    assert not missed, f"dead links the check does not see: {missed}"
    ok = ("[x](references/01_a.md)\n[y]: references/01_a.md\n<img src=\"references/01_a.md\">\n[z](#anchor)\n[u](https://a.b/c.md)\n"
          "<a href=\"https://a.b/\">u</a>\n[m](mailto:a@b.c)\n")
    with tempfile.TemporaryDirectory() as td:
        assert ss.link_problems(_doc_tree(Path(td), "# T\n" + ok), ["SKILL.md"]) == []
    print(f"[PASS] R7a: {len(_LINK_FORMS)} spellings of a dead link are reported one by one; live links, anchors and URLs pass")


_REF_FORMS = {
    "code span section sign": "see `§9.9`\n",
    "plain section sign": "see §9.9 here\n",
    "code span section word": "see `section 9.9`\n",
    "code span sec": "see `sec 9.9`\n",
    "plain section word": "see section 9.9\n",
    "parenthesised": "see (9.9)\n",
    "code span reference": "see `ref 01 §9.9`\n",
    "plain reference": "see ref 01 §9.9\n",
    "capitalised reference": "see Reference 01 §9.9\n",
}


def test_r7a_every_section_ref_form_is_validated() -> None:
    text0 = "---\nname: x\ndescription: d\n---\n\n# T\n\n## 1. One\n\nbody\n\n"
    missed = []
    for form, body in _REF_FORMS.items():
        with tempfile.TemporaryDirectory() as td:
            probs = ss.crossref_problems(text0 + body, _doc_tree(Path(td), text0))
        if not any("9.9" in p for p in probs):
            missed.append(form)
    assert not missed, f"cross-references to a missing section the check does not see: {missed}"
    fine = "see `§1`, §1, section 1, ref 01 §1 and `ref 01 §1`\n"
    with tempfile.TemporaryDirectory() as td:
        assert ss.crossref_problems(text0 + fine, _doc_tree(Path(td), text0)) == [], ss.crossref_problems(text0 + fine, _doc_tree(Path(td), text0))
    print(f"[PASS] R7a: {len(_REF_FORMS)} spellings of a cross-reference to a missing section are reported one by one; real ones pass")


# ----------------------------------------------------------------------------- R7d
def _rec() -> dict:
    return copy.deepcopy(pfd_recipe.load())


def _step(rec: dict, sid: str) -> dict:
    return next(s for s in rec["steps"] if s["id"] == sid)


_RECIPE_FORMS = {       # (step, extra argv, text that must appear in a problem)
    "= form on the base render": ("base", ["--overlays=<work>/overlays_final.json"], "no double plates"),
    "= form of the plan flag on the base": ("base", ["--overlays-from-plan=<work>/plan.json"], "no double plates"),
    "abbreviation of --overlays": ("base", ["--overlay", "<work>/overlays_final.json"], "no double plates"),
    "longer abbreviation": ("base", ["--overlays-f", "<work>/plan.json"], "no double plates"),
    "optional group": ("base", [["--overlays", "<work>/overlays_final.json"]], "no double plates"),
    "invented flag": ("base", ["--overlay-json", "<work>/overlays_final.json"], "not an option of"),
    "waiver in the master step": ("master", ["--allow-broll-reuse"], "waiver"),
    "waiver abbreviation": ("master", ["--allow-broll"], "waiver"),
    "waiver in an optional group": ("master", [["--no-hook-motion"]], "waiver"),
    "waiver with =": ("master", ["--no-hook-motion=1"], "waiver"),
    "waiver in the base step": ("base", ["--no-broll-artifact-scan"], "waiver"),
    "waiver in the emit step": ("emit", ["--allow-broll-reuse"], "waiver"),
}


def test_r7d_every_flag_spelling_is_caught() -> None:
    """Breach 12: the recipe checks see `--flag=value`, prefix abbreviations, optional groups, flags the script does not define and
    waiver flags in any step, each on its own."""
    assert pfd_recipe.recipe_problems(_rec()) == [], pfd_recipe.recipe_problems(_rec())
    missed = []
    for form, (sid, extra, needle) in _RECIPE_FORMS.items():
        rec = _rec()
        _step(rec, sid)["argv"] = [*_step(rec, sid)["argv"], *extra]
        if not any(needle in p for p in pfd_recipe.recipe_problems(rec)):
            missed.append((form, pfd_recipe.recipe_problems(rec)))
    assert not missed, f"recipe bypasses that are not reported: {missed}"
    # the required flags may be spelled with = and still count; a required flag missing is still reported
    rec = _rec()
    st = _step(rec, "publish")
    st["argv"] = ["--master", "<out>/master.mp4", "--work", "<work>", "--publish=<deliver_dir>"]
    assert pfd_recipe.recipe_problems(rec) == [], pfd_recipe.recipe_problems(rec)
    rec = _rec()
    _step(rec, "master")["argv"] = [a for a in _step(rec, "master")["argv"] if a != "--audio" and a != "<work>/mix.wav"]
    assert any("master step must pass --audio" in p for p in pfd_recipe.recipe_problems(rec))
    print(f"[PASS] R7d: {len(_RECIPE_FORMS)} flag spellings (=, abbreviations, optional groups, invented, waivers) are caught one by one")


# ----------------------------------------------------------------------------- R7e
def test_r7e_glue_accepts_only_base_whatever_the_manifest_says() -> None:
    """Breach 11: check_base must reject every kind but "base" by its own comparison, not because render_manifest.read_and_verify
    happened to reject it: a forged read_and_verify that returns kind 'composite' / 'draft' / '' / a tuple member is still refused
    (a glue that accepts any kind outside render_manifest.KINDS, or composite, turns this red)."""
    import render_manifest as rm
    p = Path("/nonexistent/base.mp4")
    for kind in ("composite", "draft", "", "BASE", "base ", None, ("base",), ["base"]):
        forged = lambda video, _k=kind: {"kind": _k, "overlays_count": 0}      # noqa: E731
        with _harness.patched((look_s_glue.render_manifest, "read_and_verify"), forged):
            findings, man = look_s_glue.check_base(p)
        assert any("not 'base'" in f.detail for f in findings), (kind, findings)
    with _harness.patched((look_s_glue.render_manifest, "read_and_verify"), lambda video: {"kind": "base", "overlays_count": 0}):
        findings, man = look_s_glue.check_base(p)
    assert findings == [] and man is not None, findings
    with _harness.patched((look_s_glue.render_manifest, "read_and_verify"), lambda video: {"kind": "base", "overlays_count": 2}):
        findings, _ = look_s_glue.check_base(p)
    assert any("overlay" in f.detail for f in findings), findings
    assert tuple(rm.KINDS) == ("base", "composite"), f"render_manifest.KINDS changed to {rm.KINDS}: decide each kind for look_s_glue"
    print("[PASS] R7e: check_base refuses composite / draft / empty / odd-typed kinds even when the manifest reader returns them, "
          "accepts exactly 'base' with 0 overlays")


# ----------------------------------------------------------------------------- R2a
def test_r2a_every_kt_builder_is_legibility_checked() -> None:
    """Breach 20: a kt template registered only in web_plate_builder._BUILDERS (not in KINETIC_TYPO_TEMPLATES / TEMPLATE_DEFAULTS)
    is a template the --fast legibility file never saw. Every kt builder must be in the registry list AND have a legibility
    sample, and every builder must have TEMPLATE_DEFAULTS."""
    import test_kt_legibility_fast as kt
    import web_plate_builder as wpb
    builders_kt = sorted(k for k in wpb._BUILDERS if k.startswith("kt"))
    assert len(builders_kt) >= 34, builders_kt
    unlisted = [k for k in builders_kt if k not in kt.registered_kt()]
    assert not unlisted, (f"{unlisted}: kt builders that test_kt_legibility_fast.registered_kt() does not list: it must also read "
                          "web_plate_builder._BUILDERS")
    no_defaults = sorted(k for k in wpb._BUILDERS if k not in wpb.TEMPLATE_DEFAULTS)
    assert not no_defaults, f"builders without TEMPLATE_DEFAULTS (unreachable through build_template_html): {no_defaults}"
    probs = kt.legibility_problems(builders_kt, kt.samples_by_template())
    assert probs == [], "\n".join(probs)
    # the control: a kt builder that only _BUILDERS knows is reported by this node's own rule
    wpb._BUILDERS["kt35_builder_only"] = wpb._BUILDERS[builders_kt[0]]
    try:
        ghost = sorted(k for k in wpb._BUILDERS if k.startswith("kt") and k not in kt.registered_kt())
        assert ghost == ["kt35_builder_only"], ghost
        assert any("no legibility sample" in p for p in kt.legibility_problems(sorted(k for k in wpb._BUILDERS if k.startswith("kt")),
                                                                              kt.samples_by_template()))
    finally:
        del wpb._BUILDERS["kt35_builder_only"]
    print(f"[PASS] R2a: all {len(builders_kt)} kt builders are listed, sampled and legible; a builder-only kt35 is reported")


if __name__ == "__main__":
    raise SystemExit(_harness.main(globals()))
