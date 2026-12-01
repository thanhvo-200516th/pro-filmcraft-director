#!/usr/bin/env python3
"""Run the whole test suite (SPEC 1.0 M6 / M7). pytest is not installed: every tests/test_*.py is a plain `__main__` runner.

  run_all.py [--fast]     (default) test_rules_ledger.py first, then every tests/test_*.py except the release-only ones
  run_all.py --release    also the release-only suites (legibility, perf, recipe dry-run) and fails when FilmCraft, Chrome or
                          the RVM model ($PFD_RVM_MODEL) is missing

Each file runs in its own process with a timeout, always through the harness launcher (`_harness.py --run-file FILE`): the file is
imported, every top-level `test_*` function is run by `_harness.main`, and the launcher (not the file) prints the one
`##PFD_NODES## {...}` line, signed with a per-run token that only run_all and the launcher know. A file cannot pass on `[PASS]`
lines it prints itself, on a forged node line, or by exiting 0 early: only nodes the launcher ran and signed count, and they must
equal the file's `test_*` functions read from its AST. After every file, the final phase `M1.can_fail` (`_harness.py --m1`, own
timeout) checks that every ledger control is PASS in this run and that every negative control FAILs with its gate disabled.
Results go to tests/.run_log.json (node -> PASS / FAIL / SKIP); a table is printed; exit 1 on
any FAIL, on a missing release dependency, or when the [SKIP] line count exceeds tests/skip_baseline.txt. M6: a node that is not a
top-level `test_*` function or is missing, a node with status SKIP, a node without a [PASS] line, a node line without the run's
token, a test file that prints / exits / raises at module level or names the node marker or the token, fewer test functions than
tests/node_baseline.json, or more runtime [SKIP] lines than its ceiling all FAIL.
"""

from __future__ import annotations

import argparse
import ast
import datetime as _dt
import json
import os
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

TESTS = Path(__file__).resolve().parent
SKILL_ROOT = TESTS.parent
RUN_LOG = TESTS / ".run_log.json"
SKIP_BASELINE = TESTS / "skip_baseline.txt"
NODE_BASELINE = TESTS / "node_baseline.json"
NODE_MARK = "##PFD_NODES## "
TOKEN_ENV = "PFD_NODE_TOKEN"
HARNESS = TESTS / "_harness.py"
FIRST = "test_rules_ledger.py"
RELEASE_ONLY = ("test_text_legibility_v79.py", "test_render_gate_perf.py", "test_recipe_dryrun.py")
DEFAULT_TIMEOUT_S = 900
M1_TIMEOUT_S = 3600
PROBE_TIMEOUT_S = 30


def ordered_files(release: bool) -> list[Path]:
    files = sorted(TESTS.glob("test_*.py"))
    files.sort(key=lambda p: p.name != FIRST)          # stable: the ledger test first, the rest alphabetical
    return [p for p in files if release or p.name not in RELEASE_ONLY]


def skip_line_count() -> int:
    return sum(ln.count("[SKIP]") > 0 for p in TESTS.glob("test_*.py") for ln in p.read_text(encoding="utf-8").splitlines())


def expected_nodes(path: Path, root: Path = SKILL_ROOT) -> list[str]:
    """Node ids a test file must report: its top-level `test_*` functions (what `_harness.main` runs)."""
    rel = path.relative_to(root).as_posix()
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [f"{rel}::{n.name}" for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test_")]


def node_baseline() -> dict:
    """tests/node_baseline.json: per-file node floors and the runtime skip-line ceiling (both only move in the safe direction)."""
    return json.loads(NODE_BASELINE.read_text(encoding="utf-8"))


def node_problems(rel: str, expected: list[str], nodes: dict[str, str], emitted: bool, floor: int) -> list[str]:
    """M6: a test file proves nothing unless it reports every test function as a node. Empty = fine."""
    if not emitted:
        return [f"{rel}: emitted no ##PFD_NODES## line (exited or returned before reporting; a file that exits 0 early passes nothing)"]
    probs = []
    base = rel.rsplit("/", 1)[-1]
    mine = {k.split("::", 1)[-1]: k for k in nodes if k.partition("::")[0].rsplit("/", 1)[-1] == base}   # tmp roots: absolute ids
    missing = sorted(e for e in expected if e.split("::", 1)[-1] not in mine)
    extra = sorted(set(nodes) - set(mine.values()) | {v for k, v in mine.items() if k not in {e.split("::", 1)[-1] for e in expected}})
    if missing:
        probs.append(f"{rel}: {len(missing)} test function(s) never reported a node: {', '.join(m.split('::')[1] for m in missing[:5])}")
    if extra:
        probs.append(f"{rel}: reported nodes that are not top-level test_* functions: {', '.join(extra[:5])}")
    if len(expected) < floor:
        probs.append(f"{rel}: defines {len(expected)} test functions, baseline floor is {floor} (a test was deleted: lower "
                     "tests/node_baseline.json only with a reason in the same change)")
    probs += [f"{n}: status SKIP (M6: a node never skips; it passes or fails)" for n, v in nodes.items() if v == "SKIP"]
    return probs


_EXIT_CALLS = {"print", "exit", "quit", "sys.exit", "os._exit", "_exit", "os.abort", "abort"}


def forgery_problems(path: Path) -> list[str]:
    """M6 lint of one test file. Importing a test file runs its module level; there it may not print, exit, abort or raise (that is
    how a file fakes [PASS] lines or ends the run early), and nowhere may it name the node marker or the token variable. The
    `if __name__ == "__main__"` block is never run by the launcher and is skipped. Empty = fine."""
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src)
    probs: list[str] = []
    for c in ast.walk(tree):
        if (isinstance(c, ast.Constant) and isinstance(c.value, str) and (c.value.lstrip().startswith(NODE_MARK.strip())
                                                                          or TOKEN_ENV in c.value)) or (
                isinstance(c, (ast.Name, ast.Attribute)) and ast.unparse(c).rsplit(".", 1)[-1] in ("NODE_MARK", "TOKEN_ENV")):
            probs.append(f"{path.name}:{c.lineno}: names the node marker or the run token (only the harness may write or read them)")

    def import_time(node: ast.AST):
        """`node` and everything under it that runs when the module is imported (function / lambda bodies do not)."""
        yield node
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            for child in ast.iter_child_nodes(node):
                yield from import_time(child)

    def walk(nodes: list[ast.stmt]) -> None:
        for n in nodes:
            if isinstance(n, ast.If) and ast.unparse(n.test).replace('"', "'") == "__name__ == '__main__'":
                continue
            for c in import_time(n):
                if isinstance(c, ast.Raise):
                    probs.append(f"{path.name}:{c.lineno}: module-level raise (a test file cannot end itself at import)")
                if isinstance(c, ast.Call) and ast.unparse(c.func) in _EXIT_CALLS:
                    probs.append(f"{path.name}:{c.lineno}: module-level {ast.unparse(c.func)}(...) (prints / exits at import fake results)")

    walk(tree.body)
    return list(dict.fromkeys(probs))


def valid_node_line(line: str, token: str) -> dict | None:
    """The node table of a `##PFD_NODES##` line when it carries this run's token, else None (a forged or stale line)."""
    try:
        doc = json.loads(line[len(NODE_MARK):])
    except json.JSONDecodeError:
        return None
    ok = isinstance(doc, dict) and isinstance(doc.get("nodes"), dict) and bool(token) and doc.get("token") == token
    return doc["nodes"] if ok else None


def skip_baseline() -> int:
    for ln in SKIP_BASELINE.read_text(encoding="utf-8").splitlines():
        if ln.strip() and not ln.lstrip().startswith("#"):
            return int(ln.strip())
    raise ValueError(f"{SKIP_BASELINE}: no number")


def _node_bin() -> str | None:
    for c in (os.environ.get("NODE_BIN", ""), str(Path.home() / ".local/bin/node"), shutil.which("node") or ""):
        if c and os.access(c, os.X_OK):
            return c
    return None


def release_dependencies() -> list[str]:
    """Missing release dependencies (empty list = all present)."""
    missing = []
    model = os.environ.get("PFD_RVM_MODEL", "")
    if not model or not Path(model).is_file():
        missing.append(f"RVM model: PFD_RVM_MODEL={model or '(unset)'} is not a file")
    node = _node_bin()
    chrome_ok = False
    if node:
        try:
            r = subprocess.run([node, str(SKILL_ROOT / "scripts" / "web_cinema_plate_engine.mjs"), "--print-chrome"],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=PROBE_TIMEOUT_S,
                               check=False)
            chrome_ok = r.returncode == 0 and bool(r.stdout.strip()) and Path(r.stdout.strip().splitlines()[-1]).exists()
        except (OSError, subprocess.TimeoutExpired):
            chrome_ok = False
    if not chrome_ok:
        missing.append("Chrome: web_cinema_plate_engine.mjs --print-chrome found no browser" + ("" if node else " (no node)"))
    sys.path.insert(0, str(SKILL_ROOT / "scripts" / "tools"))
    try:
        import filmcraft_cli
        fc = filmcraft_cli.filmcraft_binary()
    except Exception as exc:  # noqa: BLE001 - reported as a missing dependency, never swallowed
        fc = None
        missing.append(f"FilmCraft: filmcraft_cli import failed: {exc!r}")
    else:
        if not fc:
            missing.append("FilmCraft: no filmcraft binary (filmcraft_cli.filmcraft_binary)")
    return missing


def run_file(path: Path, timeout: float, root: Path = SKILL_ROOT) -> dict:
    rel = path.relative_to(root).as_posix()
    token = secrets.token_hex(16)
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1", TOKEN_ENV: token}
    t0 = time.monotonic()
    try:
        r = subprocess.run([sys.executable, str(HARNESS), "--run-file", str(path)], cwd=root, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout, env=env, check=False)
        rc, out = r.returncode, (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired as exc:
        part = exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        rc, out = None, part + f"\n[FAIL] timeout after {timeout:.0f} s"
    secs = round(time.monotonic() - t0, 1)
    lines = out.splitlines()
    nodes: dict[str, str] = {}
    emitted = False
    probs = forgery_problems(path)
    for ln in lines:
        if ln.startswith(NODE_MARK):
            table = valid_node_line(ln, token)
            if table is None:
                probs.append(f"{rel}: a {NODE_MARK.strip()} line without this run's token (printed by the test, not the harness)")
            else:
                emitted = True
                nodes.update(table)
    passes = sum(ln.lstrip().startswith("[PASS]") for ln in lines)
    skips = sum("[SKIP]" in ln for ln in lines)
    floor = int(node_baseline().get("files", {}).get(rel, 1))
    probs += node_problems(rel, expected_nodes(path, root), nodes, emitted, floor) if rc == 0 or emitted else []
    if rc != 0 or any(v == "FAIL" for v in nodes.values()) or probs:
        status = "FAIL"
    else:
        status = "PASS"
    tail = "\n".join(lines[-30:]) if status == "FAIL" else ""
    if probs:
        tail = "\n".join(f"[FAIL] {p}" for p in probs) + "\n" + tail
    return {"file": rel, "status": status, "rc": rc, "seconds": secs, "passes": passes, "skips": skips, "nodes": nodes, "tail": tail}


def run_m1(nodes: dict[str, str], timeout: float) -> dict:
    """M1 dynamic half in a fresh process: controls PASS in `nodes` (this run), negative controls FAIL when disabled."""
    log = TESTS / ".run_log.m1_input.json"
    log.write_text(json.dumps({"nodes": nodes}, ensure_ascii=False), encoding="utf-8")
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}
    t0 = time.monotonic()
    try:
        r = subprocess.run([sys.executable, str(TESTS / "_harness.py"), "--m1", str(log)], cwd=SKILL_ROOT, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=timeout, env=env, check=False)
        rc, out = r.returncode, (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired:
        rc, out = None, f"[FAIL] M1 can-fail phase timed out after {timeout:.0f} s"
    finally:
        log.unlink(missing_ok=True)
    lines = out.splitlines()
    ok = rc == 0
    return {"file": "M1.can_fail", "status": "PASS" if ok else "FAIL", "rc": rc, "seconds": round(time.monotonic() - t0, 1),
            "passes": sum(ln.lstrip().startswith("[PASS]") for ln in lines), "skips": 0, "nodes": {},
            "tail": "" if ok else "\n".join(ln for ln in lines if "[FAIL]" in ln or "Error" in ln)[-6000:]}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run every tests/test_*.py (fast or release) and write tests/.run_log.json.")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--fast", action="store_true", help="default: everything except the release-only suites")
    mode.add_argument("--release", action="store_true", help="also the release-only suites; missing FilmCraft / Chrome / RVM fails")
    ap.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_S, help=f"per-file timeout in s (default {DEFAULT_TIMEOUT_S})")
    ap.add_argument("--m1-timeout", type=float, default=M1_TIMEOUT_S, help=f"timeout of the final M1 can-fail phase in s "
                                                                          f"(default {M1_TIMEOUT_S})")
    args = ap.parse_args(argv)
    release = bool(args.release)
    rows: list[dict] = []
    if release:
        missing = release_dependencies()
        rows.append({"file": "release-dependencies", "status": "FAIL" if missing else "PASS", "rc": None, "seconds": 0.0,
                     "passes": 0, "skips": 0, "nodes": {}, "tail": "\n".join(missing)})
    files = ordered_files(release)
    for i, f in enumerate(files, 1):
        print(f"[{i}/{len(files)}] {f.name} ...", flush=True)
        rows.append(run_file(f, args.timeout))
    done: dict[str, str] = {}
    for r in rows:
        done.update(r["nodes"])
    print(f"[{len(files) + 1}/{len(files) + 1}] M1.can_fail ...", flush=True)
    rows.append(run_m1(done, args.m1_timeout))
    n_skip, base = skip_line_count(), skip_baseline()
    run_skips, run_base = sum(r["skips"] for r in rows if r["file"].startswith("tests/")), int(node_baseline().get("runtime_skip_lines", 0))
    tails = ([f"[SKIP] lines in tests/test_*.py: {n_skip} > baseline {base}"] if n_skip > base else []) + (
        [f"[SKIP] lines printed by the tests at run time: {run_skips} > baseline {run_base} (a skip marker built at run time "
         "is still a skip)"] if run_skips > run_base and not release else [])
    rows.append({"file": "skip-ratchet", "status": "FAIL" if tails else "PASS", "rc": None, "seconds": 0.0,
                 "passes": 0, "skips": n_skip, "nodes": {}, "tail": "\n".join(tails)})

    print(f"\n{'file':<44} {'status':<6} {'rc':>4} {'sec':>7} {'pass':>5} {'skip':>5}")
    for r in rows:
        print(f"{r['file'].replace('tests/', ''):<44} {r['status']:<6} {str(r['rc'] if r['rc'] is not None else '-'):>4} "
              f"{r['seconds']:>7} {r['passes']:>5} {r['skips']:>5}")
    for r in rows:
        if r["status"] == "FAIL":
            print(f"\n----- FAIL {r['file']} -----\n{r['tail']}")
    nodes: dict[str, str] = {}
    for r in rows:
        nodes[r["file"]] = r["status"]
        nodes.update(r["nodes"])
    RUN_LOG.write_text(json.dumps({"mode": "release" if release else "fast", "finished": _dt.datetime.now().isoformat(
        timespec="seconds"), "python": sys.executable, "skip_lines": n_skip, "skip_baseline": base, "nodes": nodes,
        "files": {r["file"]: {k: r[k] for k in ("status", "rc", "seconds", "passes", "skips")} for r in rows}},
        indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    bad = [r["file"] for r in rows if r["status"] == "FAIL"]
    print(f"\n{len(rows) - len(bad)}/{len(rows)} ok ({'release' if release else 'fast'}); log {RUN_LOG.relative_to(SKILL_ROOT)}"
          + (f"; FAILED: {', '.join(bad)}" if bad else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
