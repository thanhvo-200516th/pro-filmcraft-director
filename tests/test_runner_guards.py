#!/usr/bin/env python3
"""M6 / M7 runner guards (attacker round 3, breaches 4, 5, 6).

The suite verdict is only as good as tests/run_all.py and the pre-push hook that calls it. These tests import run_all and feed it
synthetic failing results (a failed file, a failed M1.can_fail phase, a skip-ratchet overflow, a timeout), freeze the RELEASE_ONLY
membership, and run the real pre-push hook in a temp git repo with a stub run_all.py: the hook must run run_all.py itself (not
`echo` it) and must refuse an interpreter that cannot import numpy and cv2 (FILMCRAFT_VENV_PYTHON=/bin/true).
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "tests"))
import _harness  # noqa: E402,F401
import run_all  # noqa: E402

# Frozen (breach 5): only these suites may leave --fast. The gate suites below must always run in --fast / pre-push.
RELEASE_ONLY_ALLOWED = ("test_text_legibility_v79.py", "test_render_gate_perf.py", "test_recipe_dryrun.py")
MUST_BE_FAST = ("test_rules_ledger.py", "test_hygiene_ratchet.py", "test_doc_invariants.py", "test_master_gate.py",
                "test_render_checks.py", "test_track_a_provenance.py", "test_delivery_checks.py", "test_runner_guards.py")
STUB_MARK = "PFD-STUB-RUN-ALL-RAN"


# ----------------------------------------------------------------------------- membership
def test_release_only_membership_frozen() -> None:
    assert tuple(run_all.RELEASE_ONLY) == RELEASE_ONLY_ALLOWED, f"RELEASE_ONLY changed: {run_all.RELEASE_ONLY}"
    every = sorted(p.name for p in run_all.TESTS.glob("test_*.py"))
    fast = [p.name for p in run_all.ordered_files(False)]
    assert fast[0] == "test_rules_ledger.py", fast[:3]
    assert sorted(fast) == sorted(set(every) - set(RELEASE_ONLY_ALLOWED)), sorted(set(every) ^ set(fast))
    assert sorted(p.name for p in run_all.ordered_files(True)) == every
    missing = [s for s in MUST_BE_FAST if s not in fast]
    assert not missing, f"gate suites missing from --fast (pre-push): {missing}"
    print(f"[PASS] breach 5: RELEASE_ONLY is exactly {len(RELEASE_ONLY_ALLOWED)} frozen suites; --fast runs the other {len(fast)} "
          f"test files, ledger first, including {', '.join(MUST_BE_FAST[3:])}")


# ----------------------------------------------------------------------------- verdict logic of run_all.main
def _row(f: Path, status: str, skips: int = 0) -> dict:
    rel = f"tests/{f.name}"
    return {"file": rel, "status": status, "rc": 0 if status == "PASS" else 1, "seconds": 0.0, "passes": 1, "skips": skips,
            "nodes": {f"{rel}::test_synthetic": status}, "tail": "" if status == "PASS" else "[FAIL] synthetic"}


def _main_with(file_status=lambda f: "PASS", m1_status: str = "PASS", skip_lines: int | None = None,
               runtime_skips: int = 0) -> tuple[int, dict]:
    """run_all.main(['--fast']) with synthetic per-file results, M1 result and skip-marker counts. -> (exit code, run log)."""
    def m1(nodes: dict, timeout: float) -> dict:
        return {"file": "M1.can_fail", "status": m1_status, "rc": 0 if m1_status == "PASS" else 1, "seconds": 0.0, "passes": 0,
                "skips": 0, "nodes": {}, "tail": ""}
    first = [True]

    def rf(f: Path, timeout: float, root: Path = run_all.SKILL_ROOT) -> dict:
        skips, first[0] = (runtime_skips if first[0] else 0), False
        return _row(f, file_status(f), skips)
    with tempfile.TemporaryDirectory() as td:
        log = Path(td) / ".run_log.json"
        patches = [mock.patch.object(run_all, "run_file", rf), mock.patch.object(run_all, "run_m1", m1),
                   mock.patch.object(run_all, "RUN_LOG", log), mock.patch.object(run_all, "SKILL_ROOT", Path(td))]
        if skip_lines is not None:
            patches.append(mock.patch.object(run_all, "skip_line_count", lambda: skip_lines))
        with contextlib.ExitStack() as st, contextlib.redirect_stdout(io.StringIO()):
            for p in patches:
                st.enter_context(p)
            code = run_all.main(["--fast"])
        return code, json.loads(log.read_text(encoding="utf-8"))


def test_run_all_exit_follows_every_failure() -> None:
    """Breach 6: run_all.main exits 1 on a failed test file, on a failed M1.can_fail phase, on more skip-marker lines in the sources than
    tests/skip_baseline.txt and on more runtime skip-marker lines than node_baseline.json allows; all green exits 0."""
    code, log = _main_with()
    assert code == 0 and all(v["status"] == "PASS" for v in log["files"].values()), (code, log["files"])
    code, log = _main_with(file_status=lambda f: "FAIL" if f.name == "test_hygiene_ratchet.py" else "PASS")
    assert code == 1 and log["files"]["tests/test_hygiene_ratchet.py"]["status"] == "FAIL", (code, "one failed file")
    code, log = _main_with(m1_status="FAIL")
    assert code == 1 and log["files"]["M1.can_fail"]["status"] == "FAIL", (code, "M1.can_fail failed")
    code, log = _main_with(skip_lines=run_all.skip_baseline() + 1)
    assert code == 1 and log["files"]["skip-ratchet"]["status"] == "FAIL", (code, "source skip-marker lines over the baseline")
    code, log = _main_with(runtime_skips=int(run_all.node_baseline().get("runtime_skip_lines", 0)) + 1)
    assert code == 1 and log["files"]["skip-ratchet"]["status"] == "FAIL", (code, "runtime skip-marker lines over the ceiling")
    print("[PASS] breach 6: run_all exits 1 on a failed file, a failed M1.can_fail, a source or runtime skip-marker overflow; 0 when green")


def test_run_m1_and_run_file_fail_closed() -> None:
    """Breach 6: run_m1 is FAIL when the M1 process exits non-zero or times out; run_file is FAIL with rc None on a timeout (a
    timeout is never rewritten into a passing return code)."""
    def done(rc: int, out: str = ""):
        return lambda *a, **k: subprocess.CompletedProcess(a[0] if a else k.get("args"), rc, out, "")

    def timeout(*a, **k):
        raise subprocess.TimeoutExpired(a[0] if a else k.get("args"), k.get("timeout", 1), output=b"partial")
    with mock.patch.object(run_all.subprocess, "run", done(1, "[FAIL] R9a: negative control still passes")):
        assert run_all.run_m1({}, 5)["status"] == "FAIL"
    with mock.patch.object(run_all.subprocess, "run", done(0, "[PASS] M1")):
        assert run_all.run_m1({}, 5)["status"] == "PASS"
    with mock.patch.object(run_all.subprocess, "run", timeout):
        r = run_all.run_m1({}, 5)
        assert r["status"] == "FAIL" and r["rc"] is None, r
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "tests").mkdir()
        f = root / "tests" / "test_synthetic.py"
        f.write_text("def test_a():\n    print('[PASS] a')\n", encoding="utf-8")
        with mock.patch.object(run_all.subprocess, "run", timeout):
            r = run_all.run_file(f, 1, root)
        assert r["status"] == "FAIL" and r["rc"] is None and "timeout" in r["tail"], r
        with mock.patch.object(run_all.subprocess, "run", done(0, "[PASS] a\n")):
            r = run_all.run_file(f, 1, root)
        assert r["status"] == "FAIL", ("exit 0 without the signed node line", r)
    print("[PASS] breach 6: M1 exit 1 / timeout -> FAIL; a file timeout -> FAIL rc None; exit 0 without a signed node line -> FAIL")


# ----------------------------------------------------------------------------- pre-push hook, executed
def _hook_repo(td: Path) -> Path:
    root = td / "repo"
    (root / ".githooks").mkdir(parents=True)
    (root / "tests").mkdir()
    subprocess.run(["git", "init", "-q", str(root)], check=True, capture_output=True, timeout=60)
    shutil.copy2(SKILL_ROOT / ".githooks" / "pre-push", root / ".githooks" / "pre-push")
    (root / ".githooks" / "pre-push").chmod(0o755)
    (root / "tests" / "run_all.py").write_text(f"import sys\nprint({STUB_MARK!r}, *sys.argv[1:])\n", encoding="utf-8")
    return root


def _push(root: Path, python: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "FILMCRAFT_VENV_PYTHON": python}
    return subprocess.run(["bash", str(root / ".githooks" / "pre-push")], cwd=root, env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=120, check=False)


def test_pre_push_hook_runs_run_all_with_a_real_python() -> None:
    """Breach 4: the real hook, run in a temp repo whose tests/run_all.py is a stub, executes run_all.py --fast with the venv python
    (exit 0, the stub ran); with FILMCRAFT_VENV_PYTHON=/bin/true, or a python that cannot import numpy / cv2, it fails without
    running anything."""
    with tempfile.TemporaryDirectory() as td:
        root = _hook_repo(Path(td))
        ok = _push(root, sys.executable)
        assert ok.returncode == 0 and f"{STUB_MARK} --fast" in ok.stdout, (ok.returncode, ok.stdout[-300:], ok.stderr[-300:])
        no_site = Path(td) / "python_no_site"
        no_site.write_text(f'#!/bin/sh\nexec "{sys.executable}" -S "$@"\n', encoding="utf-8")
        no_site.chmod(0o755)
        for py in ("/bin/true", str(no_site)):
            bad = _push(root, py)
            assert bad.returncode != 0 and STUB_MARK not in bad.stdout, (py, bad.returncode, bad.stdout[-300:])
    print("[PASS] breach 4: the hook runs run_all.py --fast with a numpy + cv2 python; /bin/true or a python without them fails the push")


if __name__ == "__main__":
    raise SystemExit(_harness.main(globals()))
