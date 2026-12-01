#!/usr/bin/env python3
"""In-repo test harness (pytest is not installed). SPEC 1.0 M1 / M6 / M7.

Node ids look like `tests/test_render_checks.py::test_r1a_clean` (path relative to the skill root).

  run(node)                      run one test function in-process -> {"node", "status", "skips", "seconds", "error", "output"}
  run_disabled(node, symbols)    the same with every `enforced_by` symbol replaced by `lambda *a, **k: []` (can-fail proof);
                                 every loaded reference to the original (module attributes, `from x import f` copies and
                                 gate_api.Check entries in module-level lists such as CHECKS) is swapped, then restored
  disabled(symbols)              the context manager behind run_disabled
  patched(target, value)         monkeypatch `path.py::NAME` (or `(obj, "attr")`) for the duration of a with block
  m1_can_fail(run_log)           `--m1 RUN_LOG.json`: the dynamic half of M1 (tests/run_all.py final phase)
  main(globals())                `__main__` runner for a test file: runs every test_* function in definition order, prints
                                 [PASS] / [FAIL] per node, then one machine-readable `##PFD_NODES## {...}` line that
                                 tests/run_all.py records in tests/.run_log.json; exit 1 on any failure

Status: an exception (or a printed `[FAIL]` line) -> FAIL; otherwise a printed `[SKIP]` line with no `[PASS]` line -> SKIP
(run_all.py fails on any SKIP node); no `[PASS]` line at all (a silent return, SystemExit(0)) -> FAIL; otherwise PASS. `python3 tests/_harness.py NODE` runs one node; `--self-test` checks the harness itself.
"""

from __future__ import annotations

import contextlib
import importlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator

SKILL_ROOT = Path(__file__).resolve().parent.parent
TESTS_DIR = SKILL_ROOT / "tests"
NODE_MARK = "##PFD_NODES## "
TOKEN_ENV = "PFD_NODE_TOKEN"        # set by tests/run_all.py per file; the node line is signed with it (a printed copy has no token)
PASS, FAIL, SKIP = "PASS", "FAIL", "SKIP"

for _p in (SKILL_ROOT / "scripts", SKILL_ROOT / "scripts" / "tools", TESTS_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

_TEST_MODULES: dict[str, Any] = {}


# ----------------------------------------------------------------------------- resolution
def _abs(path: str | Path) -> Path:
    p = Path(path)
    return (p if p.is_absolute() else SKILL_ROOT / p).resolve()


def node_id(path: str | Path, name: str) -> str:
    p = _abs(path)
    try:
        rel = p.relative_to(SKILL_ROOT).as_posix()
    except ValueError:
        rel = p.as_posix()
    return f"{rel}::{name}"


def parse_node(node: str) -> tuple[Path, str]:
    path, sep, name = node.partition("::")
    if not sep or not name:
        raise ValueError(f"node {node!r} is not 'path.py::function'")
    return _abs(path), name


def _load_test_module(path: Path) -> Any:
    key = str(path)
    if key not in _TEST_MODULES:
        if not path.is_file():
            raise FileNotFoundError(f"test file not found: {path}")
        spec = importlib.util.spec_from_file_location(f"pfdtest_{path.stem}", path)
        if spec is None or spec.loader is None:
            raise ImportError(f"cannot load {path}")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        _TEST_MODULES[key] = mod
    return _TEST_MODULES[key]


def module_for(path: str | Path) -> Any:
    """The importable module object for a source path, imported by its stem (the same object the tests import)."""
    p = _abs(path)
    if p.suffix != ".py":
        raise ValueError(f"{p}: only Python symbols can be monkeypatched")
    if str(p.parent) not in sys.path:
        sys.path.insert(0, str(p.parent))
    mod = sys.modules.get(p.stem) or importlib.import_module(p.stem)
    got = Path(getattr(mod, "__file__", "") or "").resolve()
    if got != p:
        raise ImportError(f"module name {p.stem!r} resolves to {got}, not {p} (name shadowing)")
    return mod


def resolve_symbol(symbol: str) -> tuple[Any, str]:
    """'scripts/tools/x.py::name' or '::Cls.meth' -> (owner object, attribute name)."""
    path, sep, dotted = symbol.partition("::")
    if not sep or not dotted:
        raise ValueError(f"symbol {symbol!r} is not 'path.py::name'")
    owner = module_for(path)
    parts = dotted.split(".")
    for part in parts[:-1]:
        owner = getattr(owner, part)
    if not hasattr(owner, parts[-1]):
        raise AttributeError(f"{symbol}: {parts[-1]!r} not found")
    return owner, parts[-1]


# ----------------------------------------------------------------------------- patching
def _skill_modules() -> list[Any]:
    """Loaded modules from this skill or from a temp dir (tmp fixtures); third-party modules are never touched."""
    roots = (SKILL_ROOT, Path(tempfile.gettempdir()).resolve())
    out = []
    for mod in list(sys.modules.values()):
        f = getattr(mod, "__file__", None)
        if f and any(Path(f).resolve().is_relative_to(r) for r in roots):
            out.append(mod)
    return out


@contextlib.contextmanager
def patched(target: str | tuple[Any, str], value: Any) -> Iterator[Any]:
    """Monkeypatch one attribute; always restored."""
    owner, name = resolve_symbol(target) if isinstance(target, str) else target
    missing = object()
    old = owner.__dict__.get(name, missing) if hasattr(owner, "__dict__") else getattr(owner, name, missing)
    setattr(owner, name, value)
    try:
        yield value
    finally:
        if old is missing:
            delattr(owner, name)
        else:
            setattr(owner, name, old)


def _stub(*_a: Any, **_k: Any) -> list:
    return []


DISABLED_NOW: list[str] = []   # symbols disabled right now (fixture memos key on it, so no result crosses a disabled state)


@contextlib.contextmanager
def disabled(symbols: Iterable[str], replacement: Callable[..., Any] = _stub) -> Iterator[int]:
    """Replace every loaded reference to each symbol with `replacement`. Yields the number of references swapped."""
    from gate_api import Check

    undo: list[Callable[[], None]] = []
    symbols = list(symbols)
    DISABLED_NOW.extend(symbols)
    undo.append(lambda n=len(symbols): DISABLED_NOW.__delitem__(slice(len(DISABLED_NOW) - n, None)))
    try:
        for sym in symbols:
            owner, name = resolve_symbol(sym)
            orig = getattr(owner, name)
            setattr(owner, name, replacement)
            undo.append(lambda o=owner, n=name, v=orig: setattr(o, n, v))
            for mod in _skill_modules():
                for attr, val in list(vars(mod).items()):
                    if val is orig and mod is not owner:
                        setattr(mod, attr, replacement)
                        undo.append(lambda m=mod, a=attr, v=orig: setattr(m, a, v))
                    elif isinstance(val, list):
                        for i, item in enumerate(val):
                            if isinstance(item, Check) and item.fn is orig:
                                val[i] = Check(item.rules, replacement, item.tracks)
                                undo.append(lambda lst=val, j=i, v=item: lst.__setitem__(j, v))
        yield len(undo)
    finally:
        for fn in reversed(undo):
            fn()


# ----------------------------------------------------------------------------- running
class _Tee(io.TextIOBase):
    def __init__(self, echo: bool) -> None:
        self.buf = io.StringIO()
        self.echo = echo
        self.real = sys.stdout

    def write(self, s: str) -> int:
        self.buf.write(s)
        if self.echo:
            self.real.write(s)
        return len(s)

    def flush(self) -> None:
        if self.echo:
            self.real.flush()


def _status(output: str, error: str | None) -> tuple[str, int]:
    lines = output.splitlines()
    skips = sum("[SKIP]" in ln for ln in lines)
    if error or any(ln.lstrip().startswith("[FAIL]") for ln in lines):
        return FAIL, skips
    if not any(ln.lstrip().startswith("[PASS]") for ln in lines):
        return (SKIP if skips else FAIL), skips      # M6: a test that returns silently (no [PASS] line) proves nothing
    return PASS, skips


def run_callable(fn: Callable[[], Any], node: str, echo: bool = False) -> dict:
    tee = _Tee(echo)
    err: str | None = None
    t0 = time.monotonic()
    with contextlib.redirect_stdout(tee):
        try:
            fn()
        except KeyboardInterrupt:
            raise
        except SystemExit as exc:
            if exc.code not in (0, None):
                err = f"SystemExit({exc.code!r})"
        except BaseException:  # noqa: BLE001 - every failure of a test is a FAIL row, never swallowed
            err = traceback.format_exc()
    out = tee.buf.getvalue()
    status, skips = _status(out, err)
    if status == FAIL and not err and not any(ln.lstrip().startswith("[FAIL]") for ln in out.splitlines()):
        err = "no [PASS] line was printed: a test that returns or exits silently proves nothing (M6)"
    return {"node": node, "status": status, "skips": skips, "seconds": round(time.monotonic() - t0, 3), "error": err,
            "output": out}


def run(node: str, echo: bool = False) -> dict:
    path, name = parse_node(node)
    fn = getattr(_load_test_module(path), name, None)
    if not callable(fn):
        return {"node": node, "status": FAIL, "skips": 0, "seconds": 0.0, "error": f"{name} not found in {path}", "output": ""}
    return run_callable(fn, node, echo)


def run_disabled(node: str, symbols: Iterable[str], echo: bool = False) -> dict:
    """Run `node` with its enforcement symbols disabled. A sound negative control must now FAIL."""
    path, _ = parse_node(node)
    _load_test_module(path)          # import first so `from x import f` copies exist and get swapped
    with disabled(list(symbols)) as n:
        res = run(node, echo)
    res["swapped"] = n
    return res


def main(ns: dict, argv: list[str] | None = None, token: str | None = None) -> int:
    """`if __name__ == "__main__": raise SystemExit(_harness.main(globals()))`. `token`: the run's signature for the node line
    (default: the PFD_NODE_TOKEN environment variable, which is removed from the environment so test code does not see it)."""
    argv = sys.argv[1:] if argv is None else argv
    token = os.environ.pop(TOKEN_ENV, "") if token is None else token
    path = Path(ns["__file__"])
    tests = [(k, v) for k, v in ns.items() if k.startswith("test_") and callable(v) and getattr(v, "__module__", None) == ns["__name__"]]
    if argv:
        tests = [(k, v) for k, v in tests if k in argv]
    results = []
    for name, fn in tests:
        node = node_id(path, name)
        res = run_callable(fn, node, echo=True)
        if res["status"] == FAIL:
            print(f"[FAIL] {node}\n{res['error'] or '(a [FAIL] line was printed)'}")
        results.append(res)
    nodes = {r["node"]: r["status"] for r in results}
    print(NODE_MARK + json.dumps({"nodes": nodes, "token": token}, ensure_ascii=False))
    bad = [r["node"] for r in results if r["status"] == FAIL]
    print(f"{len(results) - len(bad)}/{len(results)} nodes ok" + (f"; FAILED: {', '.join(bad)}" if bad else ""))
    return 1 if bad or not results else 0


# ----------------------------------------------------------------------------- self-test
_TOOL_SRC = '''
from gate_api import Check

LIMIT = 5


def check_thing(x):
    return ["violation"] if x > LIMIT else []


CHECKS = [Check(("M1.ledger_complete",), check_thing)]
'''

_TEST_SRC = '''
import _pfd_selftest_tool as tool
from _pfd_selftest_tool import check_thing


def test_negative():
    assert tool.check_thing(9) and check_thing(9) and tool.CHECKS[0].fn(9), "the gate must catch 9 > LIMIT"
    print("[PASS] negative control caught")


def test_positive():
    assert not tool.check_thing(1)
    print("[PASS] positive control clean")


def test_skipping():
    print("[SK" "IP] nothing to do")


def test_failing():
    assert False, "boom"


def test_fail_line():
    print("[FA" "IL] reported without raising")
'''


def self_test() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_harness_") as td:
        d = Path(td)
        (d / "_pfd_selftest_tool.py").write_text(_TOOL_SRC, encoding="utf-8")
        (d / "test_pfd_selftest.py").write_text(_TEST_SRC, encoding="utf-8")
        sys.path.insert(0, str(d))
        try:
            node = lambda n: f"{d / 'test_pfd_selftest.py'}::{n}"  # noqa: E731
            assert run(node("test_negative"))["status"] == PASS
            assert run(node("test_positive"))["status"] == PASS
            assert run(node("test_skipping"))["status"] == SKIP
            r = run(node("test_failing"))
            assert r["status"] == FAIL and "boom" in (r["error"] or ""), r
            assert run(node("test_fail_line"))["status"] == FAIL
            assert run(node("test_missing"))["status"] == FAIL
            tool = sys.modules["_pfd_selftest_tool"]
            orig = tool.check_thing
            sym = f"{d / '_pfd_selftest_tool.py'}::check_thing"
            r = run_disabled(node("test_negative"), [sym])
            assert r["status"] == FAIL and r["swapped"] >= 3, r      # module attr + `from` copy + CHECKS entry
            assert tool.check_thing is orig and tool.CHECKS[0].fn is orig, "run_disabled must restore every reference"
            assert run(node("test_negative"))["status"] == PASS
            with patched(f"{d / '_pfd_selftest_tool.py'}::LIMIT", 100):
                assert run(node("test_negative"))["status"] == FAIL
            assert tool.LIMIT == 5
            with patched((tool, "NEW_ATTR"), 1):
                assert tool.NEW_ATTR == 1
            assert not hasattr(tool, "NEW_ATTR")
            missing_raised = False
            try:
                resolve_symbol(f"{d / '_pfd_selftest_tool.py'}::no_such_fn")
            except AttributeError:
                missing_raised = True
            assert missing_raised, "a missing symbol must raise"
            ns = vars(_load_test_module(d / "test_pfd_selftest.py"))
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc_all = main(ns, [])
                rc_ok = main(ns, ["test_negative", "test_positive"])
            assert rc_all == 1 and rc_ok == 0, (rc_all, rc_ok)
            mark = [ln for ln in buf.getvalue().splitlines() if ln.startswith(NODE_MARK)]
            nodes = json.loads(mark[0][len(NODE_MARK):])["nodes"]
            assert nodes[node_id(d / "test_pfd_selftest.py", "test_failing")] == FAIL and len(nodes) == 5, nodes
        finally:
            sys.path.remove(str(d))
            for k in ("_pfd_selftest_tool", "pfdtest_test_pfd_selftest"):
                sys.modules.pop(k, None)
            _TEST_MODULES.pop(str((d / "test_pfd_selftest.py").resolve()), None)
    print("[PASS] harness: run / SKIP / FAIL statuses, run_disabled swaps 3 references and restores them, patched, main()")


def run_file_main(path: str | Path) -> int:
    """`_harness.py --run-file FILE` (how tests/run_all.py runs every test file): import the file, run every top-level `test_*`
    function through main(), print the signed node line. The file's own `__main__` block never runs, so a file cannot opt out of
    the harness, and an exit / exception while importing it is a FAIL with no node line."""
    token = os.environ.pop(TOKEN_ENV, "")
    p = _abs(path)
    try:
        mod = _load_test_module(p)
    except SystemExit as exc:
        print(f"[FAIL] {p.name}: SystemExit({exc.code!r}) while importing: the file ended itself before any test ran")
        return 1
    except BaseException:  # noqa: BLE001 - an import failure is a FAIL row, never swallowed
        print(f"[FAIL] {p.name}: import failed\n{traceback.format_exc()}")
        return 1
    return main(vars(mod), [], token=token)


def m1_can_fail(run_log_path: Path) -> int:
    """M1 dynamic half (tests/run_all.py final phase): every ledger control PASS in the run log, every negative control FAILs
    with its rule's enforced_by symbols disabled. Prints every problem; exit 1 on any."""
    import meta_checks
    import rules_ledger

    import _harness as harness   # the module the test files import (not __main__): one _TEST_MODULES / DISABLED_NOW

    nodes = json.loads(Path(run_log_path).read_text(encoding="utf-8"))["nodes"]
    t0 = time.monotonic()
    probs = meta_checks.m1_problems(rules_ledger.load(), harness, run_log=nodes)
    for p in probs:
        print(f"[FAIL] {p}")
    n = sum(len(r["negative_controls"]) for r in rules_ledger.load()["rules"])
    if not probs:
        print(f"[PASS] M1: every ledger control PASS in this run, {n} negative controls FAIL with their gate disabled "
              f"({time.monotonic() - t0:.0f} s)")
    return 1 if probs else 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        self_test()
        raise SystemExit(0)
    if len(sys.argv) == 3 and sys.argv[1] == "--run-file":
        raise SystemExit(run_file_main(sys.argv[2]))
    if len(sys.argv) == 3 and sys.argv[1] == "--m1":
        raise SystemExit(m1_can_fail(Path(sys.argv[2])))
    if len(sys.argv) != 2 or "::" not in sys.argv[1]:
        print("usage: _harness.py tests/test_x.py::test_fn | --run-file tests/test_x.py | --self-test | --m1 RUN_LOG.json", file=sys.stderr)
        raise SystemExit(2)
    res = run(sys.argv[1], echo=True)
    print(f"[{res['status']}] {res['node']} ({res['seconds']} s)" + (f"\n{res['error']}" if res["error"] else ""))
    raise SystemExit(0 if res["status"] != FAIL else 1)
