#!/usr/bin/env python3
"""Meta-rule hardening (SPEC 1.0 M3, M6, M7, R7b, R7e): each node here closes a way the rule could be bypassed while its older
test stayed green. Temp trees only, no media. `test_*_repo_*` nodes run the same checks on this skill.

  M3   a new switch / an escape-shaped flag / any env read must be classified or registered (AST, all scripts)
  M7   a hook or install.sh that masks the exit code of run_all.py (`|| true`, `exit 0`, `|| echo`, a pipe) fails
  M6   run_all.py fails a file that exits early, skips through a split marker, returns silently or lost a test function
  R7b  version literals in epilog / nested assignments / `ap.description =` / the .mjs header, and any leftover of the old version
  R7e  look_s_glue.check_base accepts exactly the manifest kind "base"
"""

from __future__ import annotations

import ast
import json
import shutil
import sys
import tempfile
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "tests"))
import _harness  # noqa: E402

import look_s_glue  # noqa: E402
import meta_checks as mc  # noqa: E402
import render_manifest as rm  # noqa: E402
import run_all  # noqa: E402
import sync_version as sv  # noqa: E402

_SK = "[SK" "IP]"          # split so this file adds no literal skip marker to the M6 source count


# ----------------------------------------------------------------------------- M3
def _tool_root(td: Path, src: str, registry: dict | None = None) -> Path:
    (td / "scripts" / "tools").mkdir(parents=True)
    (td / "scripts" / "tools" / "tool_x.py").write_text(src, encoding="utf-8")
    if registry is not None:
        (td / "presets").mkdir()
        (td / "presets" / "m3_registry.json").write_text(json.dumps(registry), encoding="utf-8")
    return td


_LEDGER = {"flags": []}


def test_m3_ctrl_new_switches_caught() -> None:
    """Breach 10: --raw-text (any store_true switch, escape-shaped or not) must be classified; before, only --no/--allow/--skip
    prefixes were noticed."""
    src = ('import argparse\nap = argparse.ArgumentParser()\nap.add_argument("--raw-text", action="store_true")\n'
           'ap.add_argument("--quick", action="store_true")\nap.add_argument("--final-pass", action="store_true")\n'
           'ap.add_argument("--wild", action="store_true")\n')
    with tempfile.TemporaryDirectory() as td:
        probs = mc.unclassified_flags(_tool_root(Path(td), src), _LEDGER)
    joined = "\n".join(probs)
    for f in ("--raw-text", "--quick", "--final-pass", "--wild"):
        assert f"tool_x.py {f} " in joined, (f, joined)
    print("[PASS] M3: --raw-text / --quick / --final-pass (escape-shaped) and --wild (plain switch) are all reported")


def test_m3_ctrl_classified_switches_pass() -> None:
    src = 'import argparse\nap = argparse.ArgumentParser()\nap.add_argument("--raw-text", action="store_true")\nap.add_argument("--wild", action="store_true")\n'
    led = {"flags": [{"tool": "tool_x.py", "flag": "--raw-text", "kind": "non_waiver", "reason": "r"}]}
    with tempfile.TemporaryDirectory() as td:
        probs = mc.unclassified_flags(_tool_root(Path(td), src, {"bool_flags": {"tool_x.py": ["--wild"]}, "env": {}}), led)
        bad_reg = mc.unclassified_flags(_tool_root(Path(td) / "b", src, {"bool_flags": {"tool_x.py": ["--wild", "--raw-text"]}}), _LEDGER)
    assert probs == [], probs
    assert any("looks like an escape switch" in p for p in bad_reg), bad_reg      # an escape flag cannot hide in the benign registry
    print("[PASS] M3: ledger-classified and registry-reviewed switches pass; an escape-shaped flag cannot be 'reviewed' in the registry")


def test_m3_ctrl_env_reads_caught() -> None:
    """Breach 10: PFD_QUICK (not matched by the old name filter) is a rule switch; any unregistered env read fails."""
    src = ('import os\nA = os.environ.get("PFD_QUICK")\nB = os.getenv("PFD_NEW_KNOB", "")\nC = os.environ["PFD_FONT_DIR"]\n'
           'D = "PFD_FINAL" in os.environ\n')
    reg = {"env": {"PFD_FONT_DIR": {"kind": "path", "reason": "dir"}, "PFD_QUICK": {"kind": "tuning", "reason": "x"}}}
    with tempfile.TemporaryDirectory() as td:
        root = _tool_root(Path(td), src, reg)
        bypass = mc.env_bypass_reads(root)
        unreg = mc.unregistered_env_reads(root)
    assert sum("PFD_QUICK" in p for p in bypass) == 1 and sum("PFD_FINAL" in p for p in bypass) == 1, bypass
    assert any("PFD_NEW_KNOB is not registered" in p for p in unreg), unreg
    assert any("PFD_QUICK looks like a rule switch and cannot be registered" in p for p in unreg), unreg
    assert not any("PFD_FONT_DIR" in p for p in unreg), unreg
    print("[PASS] M3: PFD_QUICK / PFD_FINAL are rule switches, an unregistered PFD_NEW_KNOB fails, a registered path variable passes")


def test_m3_repo_registry() -> None:
    probs = mc.unclassified_flags() + mc.env_bypass_reads() + mc.unregistered_env_reads()
    assert probs == [], "\n".join(probs)
    reg = json.loads((SKILL_ROOT / mc.REGISTRY).read_text(encoding="utf-8"))
    assert reg["env"] and reg["bool_flags"], "the M3 registry must exist and be filled"
    print(f"[PASS] M3: every switch classified or reviewed ({sum(map(len, reg['bool_flags'].values()))} reviewed), "
          f"{len(reg['env'])} environment variables registered, no rule-switch env read")


# ----------------------------------------------------------------------------- M7
def _hook_tree(td: Path, hook: str | None = None, install_edit=None) -> Path:
    (td / "tests").mkdir(parents=True)
    (td / ".githooks").mkdir()
    shutil.copy2(SKILL_ROOT / "tests" / "run_all.py", td / "tests" / "run_all.py")
    for s in mc.FAST_SUITES:
        (td / "tests" / s).write_text("", encoding="utf-8")
    h = td / ".githooks" / "pre-push"
    h.write_text(hook if hook is not None else (SKILL_ROOT / ".githooks" / "pre-push").read_text(encoding="utf-8"), encoding="utf-8")
    h.chmod(0o755)
    inst = (SKILL_ROOT / "install.sh").read_text(encoding="utf-8")
    (td / "install.sh").write_text(install_edit(inst) if install_edit else inst, encoding="utf-8")
    return td


def test_m7_ctrl_masked_exit_caught() -> None:
    """Breach 14: `|| true; exit 0` in the hook, `|| echo` / `; true` / a pipe on install.sh's run_all line are reported."""
    hook = ('#!/usr/bin/env bash\nset -euo pipefail\nPY=python3\n"$PY" tests/run_all.py --fast || true\nexit 0\n')
    with tempfile.TemporaryDirectory() as td:
        p1 = mc.runner_problems(_hook_tree(Path(td) / "a", hook))
    assert any("pre-push" in p and "mask the exit code" in p for p in p1), p1
    for name, edit in (("echo", lambda t: t.replace('/tests/run_all.py" --fast --timeout "$TEST_TIMEOUT" </dev/null',
                                                    '/tests/run_all.py" --fast --timeout "$TEST_TIMEOUT" </dev/null || echo failed')),
                       ("true", lambda t: t.replace('/tests/run_all.py" --release --timeout "$TEST_TIMEOUT" </dev/null',
                                                    '/tests/run_all.py" --release --timeout "$TEST_TIMEOUT" </dev/null; true')),
                       ("pipe", lambda t: t.replace('/tests/run_all.py" --fast', '/tests/run_all.py" --fast | tee /tmp/x')),
                       ("set+e", lambda t: t.replace("set -euo pipefail", "set -uo pipefail\nset +e"))):
        with tempfile.TemporaryDirectory() as td:
            probs = mc.runner_problems(_hook_tree(Path(td), install_edit=edit))
        assert any("install.sh" in p for p in probs), (name, probs)
    with tempfile.TemporaryDirectory() as td:
        h2 = mc.runner_problems(_hook_tree(Path(td), '#!/usr/bin/env bash\nset -e\nexec python3 tests/run_all.py --fast\nexit 0\n'))
    assert any("exit 0" in p for p in h2), h2
    print("[PASS] M7: `|| true`, `exit 0`, `|| echo`, `; true`, a pipe and `set +e` around run_all.py are reported (hook and install.sh)")


def test_m7_ctrl_clean_wiring_passes() -> None:
    with tempfile.TemporaryDirectory() as td:
        probs = mc.runner_problems(_hook_tree(Path(td)))
    assert probs == [], probs
    print("[PASS] M7: the real pre-push hook and install.sh copies expose no exit-code mask")


def test_m7_repo_no_masked_exit() -> None:
    probs = mc.runner_problems()
    assert probs == [], "\n".join(probs)
    print("[PASS] M7: the repo hook and install.sh pass run_all.py's exit code through")


# ----------------------------------------------------------------------------- M6
_TEST_HEAD = ("import sys\nsys.path.insert(0, %r)\nimport _harness\n" % str(SKILL_ROOT / "tests"))
_TEST_TAIL = '\nif __name__ == "__main__":\n    raise SystemExit(_harness.main(globals()))\n'


def _run_tmp_test(body: str, name: str = "test_tmp.py") -> dict:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "tests").mkdir()
        f = root / "tests" / name
        f.write_text(body, encoding="utf-8")
        return run_all.run_file(f, 120, root)


def test_m6_ctrl_early_exit_and_skip_forms_fail() -> None:
    """Breach 15: SystemExit(0) at the top, a split skip marker, a silent return and a lost test function all FAIL run_all."""
    good = _TEST_HEAD + "def test_a():\n    print('[PASS] a')\n" + _TEST_TAIL
    assert _run_tmp_test(good)["status"] == "PASS"
    early = "raise SystemExit(0)\n" + good
    r = _run_tmp_test(early)
    assert r["status"] == "FAIL" and "module-level raise" in r["tail"], r
    split = _TEST_HEAD + "def test_a():\n    print('[SK' 'IP] nothing here')\n    return\n" + _TEST_TAIL
    r = _run_tmp_test(split)
    assert r["status"] == "FAIL" and "status SKIP" in r["tail"], r
    silent = _TEST_HEAD + "def test_a():\n    return\n" + _TEST_TAIL
    r = _run_tmp_test(silent)
    assert r["status"] == "FAIL" and "no [PASS] line" in r["tail"], r
    exits = _TEST_HEAD + "def test_a():\n    raise SystemExit(0)\n" + _TEST_TAIL
    assert _run_tmp_test(exits)["status"] == "FAIL"
    # a file whose own main block names only some functions: the launcher ignores it and runs (and requires) every test_* function
    partial = _TEST_HEAD + "def test_a():\n    print('[PASS] a')\n\ndef test_b():\n    print('[PASS] b')\n\n" \
        "if __name__ == '__main__':\n    raise SystemExit(_harness.main(globals(), ['test_a']))\n"
    r = _run_tmp_test(partial)
    assert r["status"] == "PASS" and len(r["nodes"]) == 2, r
    print("[PASS] M6: SystemExit(0) at the top, a split skip marker, a silent return, an exiting test and an unreported test all FAIL")


def test_m6_ctrl_node_floor() -> None:
    probs = run_all.node_problems("tests/test_x.py", ["tests/test_x.py::test_a"], {"tests/test_x.py::test_a": "PASS"}, True, floor=3)
    assert len(probs) == 1 and "baseline floor is 3" in probs[0], probs
    assert run_all.node_problems("tests/test_x.py", ["tests/test_x.py::test_a"], {"tests/test_x.py::test_a": "PASS"}, True, 1) == []
    base = run_all.node_baseline()
    for p in sorted(run_all.TESTS.glob("test_*.py")):
        rel = p.relative_to(run_all.SKILL_ROOT).as_posix()
        assert len(run_all.expected_nodes(p)) >= base["files"].get(rel, 1), (rel, "fewer test functions than the node baseline")
    print(f"[PASS] M6: a file below its node floor fails; all {len(base['files'])} test files are at or above tests/node_baseline.json")


def test_m6_ctrl_no_file_passes_on_printed_lines() -> None:
    """Breach 8: there is no plain-script exception any more. A file without test_* functions, a file whose main() prints [PASS] lines
    and a file that is not in node_baseline.json all go through the harness launcher: printed lines alone never pass."""
    base = run_all.node_baseline()
    assert "legacy_no_nodes" not in base and not hasattr(run_all, "legacy_problems")
    body = "def main():\n    print('[PASS] x')\n\nif __name__ == '__main__':\n    main()\n"
    r = _run_tmp_test(body, "test_legacy_new.py")
    assert r["status"] == "FAIL" and r["nodes"] == {}, r
    print("[PASS] M6: a plain script that prints [PASS] lines runs no node and FAILs; the legacy exception is gone")


def test_m6_harness_silent_return_is_fail() -> None:
    r = _harness.run_callable(lambda: None, "x::silent")
    assert r["status"] == "FAIL" and "no [PASS] line" in r["error"], r
    r = _harness.run_callable(lambda: (_ for _ in ()).throw(SystemExit(0)), "x::exit0")
    assert r["status"] == "FAIL", r
    r = _harness.run_callable(lambda: print("[PASS] ok"), "x::ok")
    assert r["status"] == "PASS", r
    print("[PASS] M6 harness: a node that prints no [PASS] line, or exits 0, is FAIL")


# ----------------------------------------------------------------------------- R7b
def _vtree(td: Path, tool_src: str, ver: str = "1.2.3", mjs: str | None = None) -> Path:
    root = td / "v"
    (root / "scripts" / "tools").mkdir(parents=True)
    (root / "presets").mkdir()
    (root / "SKILL.md").write_text(f'---\nname: x\ndescription: >-\n  Pro FilmCraft Director v{ver} test.\nmetadata:\n'
                                   f'  version: "{ver}"\n---\n\n# X (`v{ver}`)\n', encoding="utf-8")
    (root / "README.md").write_text(f"# X v{ver}\n", encoding="utf-8")
    (root / "requirements.txt").write_text(f"# x v{ver}\nnumpy\n", encoding="utf-8")
    (root / "install.sh").write_text('#!/usr/bin/env bash\nPFD_VERSION="$(sed -n 1p "$D/SKILL.md")"\necho "v${PFD_VERSION}"\n', encoding="utf-8")
    (root / "presets" / "studio_scene_recipe.json").write_text(json.dumps({"version": ver}), encoding="utf-8")
    (root / "scripts" / "tools" / "tool.py").write_text(tool_src, encoding="utf-8")
    if mjs is not None:
        (root / "scripts" / "engine.mjs").write_text(mjs, encoding="utf-8")
    return root


NO_HISTORY = {"version_historical": []}
_STALE_TOOL = ('"""tool.py (v1.2.3) docs."""\nimport argparse\n'
               'ap = argparse.ArgumentParser(description="tool v1.2.3", epilog="built by v1.2.3 engine")\n'
               'ap.description = "also v1.2.3"\nGATE_VERSION = "1.2.3"\n'
               'if True:\n    ENGINE_VERSION = "1.2.3"\n    class K:\n        version = "1.2.3"\n')


def test_r7b_ctrl_synced_tree_passes() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = _vtree(Path(td), _STALE_TOOL, mjs="/**\n * Studio Director v1.2.3 - engine\n */\nconst ENGINE_VERSION = '1.2.3';\n")
        probs = sv.problems(root, NO_HISTORY, old="1.2.3")
    assert probs == [], probs
    print("[PASS] R7b: a tree whose constants, epilog, description assignment, nested constants and .mjs header equal metadata.version passes")


def test_r7b_ctrl_hidden_literals_caught() -> None:
    """Breach 17: the version was bumped in a few spots only; the epilog, `ap.description =`, GATE_VERSION, a nested ENGINE_VERSION
    and the .mjs header are all found."""
    old_tool = _STALE_TOOL.replace("1.2.3", "1.1.0")
    mjs = "/**\n * Studio Director v1.1.0 - engine\n */\nconst ENGINE_VERSION = '1.1.0';\n"
    with tempfile.TemporaryDirectory() as td:
        root = _vtree(Path(td), old_tool, mjs=mjs)
        probs = sv.problems(root, NO_HISTORY, old="1.2.2")
    joined = "\n".join(probs)
    for needle in ("banner epilog is v1.1.0", "banner description is v1.1.0", "const GATE_VERSION is 1.1.0",
                   "const ENGINE_VERSION is 1.1.0", "const version is 1.1.0", "mjs_header header is v1.1.0",
                   "mjs_const ENGINE_VERSION is 1.1.0"):
        assert needle in joined, f"{needle!r} missing from:\n{joined}"
    print(f"[PASS] R7b: epilog, description assignment, GATE_VERSION, nested ENGINE_VERSION / version and the .mjs header are found "
          f"({len(probs)} problems)")


def test_r7b_ctrl_old_version_leftover_caught() -> None:
    """Breach 17: a docstring banner, a plain string and an .mjs line holding the OLD version fail; --write repairs them."""
    src = ('"""tool.py (v1.2.2) docs."""\nMSG = "engine v1.2.2 ready"\nVERSION = "1.2.3"\nDOC = """\nv1.2.2 historical doc string\n"""\n'
           'def f():\n    """v1.2.2 inside a function docstring is not swept."""\n')
    mjs = "/**\n * Studio Director v1.2.3 - engine\n */\nconsole.log('built with 1.2.2');\n"
    with tempfile.TemporaryDirectory() as td:
        root = _vtree(Path(td), src, mjs=mjs)
        probs = sv.problems(root, NO_HISTORY, old="1.2.2")
        joined = "\n".join(probs)
        for needle in ("stale_docstring <docstring> is v1.2.2", "stale_string <string> is v1.2.2", "stale_mjs <mjs> is v1.2.2"):
            assert needle in joined, f"{needle!r} missing from:\n{joined}"
        sv.write(root, None, NO_HISTORY, old="1.2.2")
        assert sv.problems(root, NO_HISTORY, old="1.2.2") == [], sv.problems(root, NO_HISTORY, old="1.2.2")
        out = (root / "scripts" / "tools" / "tool.py").read_text(encoding="utf-8")
        assert "(v1.2.3)" in out and "engine v1.2.3 ready" in out and "1.2.2 inside" in out, out
    print("[PASS] R7b: leftovers of the old version (docstring banner, string, .mjs line) fail and --write rewrites exactly those")


def test_r7b_ctrl_write_rewrites_hidden_literals() -> None:
    old_tool = _STALE_TOOL.replace("1.2.3", "1.1.0")
    with tempfile.TemporaryDirectory() as td:
        root = _vtree(Path(td), old_tool, mjs="/**\n * Studio Director v1.1.0 - engine\n */\nconst ENGINE_VERSION = '1.1.0';\n")
        assert sv.problems(root, NO_HISTORY, old="1.1.0")
        sv.write(root, None, NO_HISTORY, old="1.1.0")
        assert sv.problems(root, NO_HISTORY, old="1.1.0") == [], sv.problems(root, NO_HISTORY, old="1.1.0")
    print("[PASS] R7b --write: rewrites epilog, nested constants and the .mjs header, then the check is clean")


def test_r7b_repo_no_hidden_version() -> None:
    probs = sv.problems()
    assert probs == [], "\n".join(probs)
    kinds = {it["kind"] for it in sv.items()}
    assert {"const", "banner", "mjs_header"} <= kinds, kinds
    print(f"[PASS] R7b: epilog / nested / .mjs-header scanning is active on the repo ({len(sv.items())} literals, all equal "
          f"metadata.version {sv.skill_version()} or pinned)")


# ----------------------------------------------------------------------------- R7e
def _manifest_fields(kind: str) -> dict:
    sha = "ab" * 32
    plates = [] if kind == "base" else [{"id": "p", "at": 0.0, "dur": 1.0, "sha256": sha}]
    return {"kind": kind, "width": 108, "height": 192, "fps": "60/1", "gear": "draft", "overlays_count": len(plates),
            "overlays_sha256": None if not plates else sha, "plates": plates, "audio_src": "none", "audio_input_sha256": None,
            "aroll_sha256": sha, "scenes_sha256": sha, "matte": {"backend": "rvm", "model_sha256": sha}, "waivers": []}


def test_r7e_ctrl_glue_accepts_only_base() -> None:
    """Breach 20: check_base must reject every manifest kind except "base" (a composite render with 0 recorded overlays passed once
    check_base accepted 'composite'), and the kind set is frozen."""
    assert tuple(rm.KINDS) == ("base", "composite"), f"render_manifest.KINDS changed to {rm.KINDS}: decide each kind for look_s_glue"
    with tempfile.TemporaryDirectory() as td:
        for kind in rm.KINDS:
            v = Path(td) / f"{kind}.mp4"
            v.write_bytes(b"not a real video, only hashed")
            fields = _manifest_fields(kind)
            if kind != "base":
                fields.update(overlays_count=0, overlays_sha256=None, plates=[])    # composite whose overlays were not recorded
            rm.write(v, **fields)
            findings, man = look_s_glue.check_base(v)
            if kind == "base":
                assert findings == [] and man is not None, findings
            else:
                assert any("not 'base'" in f.detail for f in findings), (kind, findings)
    tree = ast.parse((SKILL_ROOT / "scripts" / "tools" / "look_s_glue.py").read_text(encoding="utf-8"))
    fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "check_base")
    lits = {c.value for c in ast.walk(fn) if isinstance(c, ast.Constant) and isinstance(c.value, str)} & set(rm.KINDS)
    assert lits == {"base"}, f"check_base names kinds {lits}: only 'base' may be accepted"
    print("[PASS] R7e: check_base rejects a 'composite' manifest even with 0 recorded overlays; its code names only the kind 'base'")


if __name__ == "__main__":
    raise SystemExit(_harness.main(globals()))
