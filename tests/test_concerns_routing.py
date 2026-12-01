#!/usr/bin/env python3
"""M2 concerns / warnings / issues routing (SPEC 1.0 M2, breach 13). Independent of meta_checks.bare_warning_problems on purpose:
it also covers `.extend`, `.insert`, `+=`, `x["concerns"].append`, `ctx.warnings.append` and the `issues` sink.

Rule: in every gate module, any list named concerns / warnings / warns / issues (a bare name, an attribute `a.warnings`, or a
subscript `a["concerns"]`) receives only `rules_ledger.report("<ledger id>", ...)` values. A non-`concerns` sink may instead carry
an `# M2: diagnostic <reason>` comment on its line or the line above (a render note that never enters a verdict).
"""

from __future__ import annotations

import ast
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _harness  # noqa: E402

import rules_ledger  # noqa: E402

ROOT = _harness.SKILL_ROOT
GATE_FILES = ("compile_and_verify.py", "look_s_render.py", "web_plate_builder.py", "master_gate.py", "look_s_glue.py",
              "spec_from_plan.py", "voice_prep.py", "delivery_checks.py", "plate_checks.py", "render_checks.py")
GATE_GLOBS = ("*_checks.py",)
SINK = re.compile(r"(?:^|_)(concerns|warnings|warns|issues)$")
MARK = "# M2: diagnostic"
MUTATORS = {"append", "extend", "insert"}


def _sink(node: ast.AST) -> str | None:
    """The sink name of `concerns`, `a.warnings`, `a["concerns"]`, or None."""
    if isinstance(node, ast.Name):
        name = node.id
    elif isinstance(node, ast.Attribute):
        name = node.attr
    elif isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
        name = node.slice.value
    else:
        return None
    return name if SINK.search(name) else None


def _ledger_ids() -> set[str]:
    led = rules_ledger.load()
    return {r["id"] for r in led["rules"]} | {f for r in led["rules"] for f in r.get("finding_ids", [])}


def _is_report(node: ast.AST, ids: set[str]) -> bool:
    if not (isinstance(node, ast.Call) and node.args):
        return False
    f = node.func
    name = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""
    a0 = node.args[0]
    return name == "report" and isinstance(a0, ast.Constant) and a0.value in ids


def _values(call_args: list[ast.expr]) -> list[ast.expr]:
    """Elements being added: the argument itself, or the elements of a list / tuple / comprehension argument."""
    out: list[ast.expr] = []
    for a in call_args:
        if isinstance(a, (ast.List, ast.Tuple, ast.Set)):
            out += list(a.elts)
        elif isinstance(a, (ast.ListComp, ast.GeneratorExp)):
            out.append(a.elt)
        else:
            out.append(a)
    return out


def routing_problems(files: list[Path], root: Path, ids: set[str]) -> list[str]:
    probs: list[str] = []
    for p in files:
        src = p.read_text(encoding="utf-8")
        lines = src.splitlines()
        rel = p.relative_to(root).as_posix()
        for node in ast.walk(ast.parse(src)):
            target, vals, what = None, [], ""
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in MUTATORS:
                target, what = _sink(node.func.value), f".{node.func.attr}"
                # insert(i, x): the value is the last argument
                vals = _values(node.args[-1:] if node.func.attr == "insert" else node.args)
            elif isinstance(node, ast.AugAssign) and isinstance(node.op, ast.Add):
                target, what, vals = _sink(node.target), " +=", _values([node.value])
            if not target:
                continue
            span = lines[max(0, node.lineno - 2):node.end_lineno or node.lineno]
            marked = target != "concerns" and not target.endswith("concerns") and any(MARK in ln for ln in span)
            if marked or (vals and all(_is_report(v, ids) for v in vals)):
                continue
            probs.append(f"{rel}:{node.lineno}: {target}{what} records a value without rules_ledger.report('<ledger id>', ...)")
    return probs


def _gate_files() -> list[Path]:
    tools = ROOT / "scripts" / "tools"
    found = {tools / n for n in GATE_FILES} | {q for g in GATE_GLOBS for q in tools.glob(g)}
    return sorted(q for q in found if q.is_file())


def _scan_src(src: str) -> list[str]:
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "g.py"
        f.write_text(src, encoding="utf-8")
        return routing_problems([f], Path(td), _ledger_ids())


def test_ctrl_every_bare_form_caught() -> None:
    src = ('concerns, warnings, issues = [], [], []\ncontext = ctx = summary = plan = {}\n'
           'concerns.append("a")\nconcerns.extend(["b"])\nconcerns += ["c"]\nconcerns.insert(0, "d")\n'
           'summary["concerns"].append("e")\nctx.warnings.append("f")\nissues.append("g")\nplan["warnings"].append("h")\n'
           'concerns.append(report("R99.nope", False, "x"))\n# M2: diagnostic: a note cannot excuse concerns\nconcerns.append("i")\n')
    probs = _scan_src(src)
    assert len(probs) == 10, "\n".join(probs)
    print(f"[PASS] M2 negative control: append / extend / += / insert / subscript / attribute / issues sinks all caught ({len(probs)})")


def test_ctrl_reported_and_marked_pass() -> None:
    src = ('import rules_ledger\nconcerns, warnings = [], []\nsummary = {}\n'
           'concerns.append(rules_ledger.report("R1a.text_clear_exact", False, "x"))\n'
           'concerns.extend([rules_ledger.report("R3b.stem_gate_blocking", False, "y")])\n'
           'summary["concerns"].append(rules_ledger.report("R9b.ink_reconciliation", False, "z"))\n'
           '# M2: diagnostic: B-roll skipped, pool check is R5a\nwarnings.append("b.mp4 skipped")\n')
    assert _scan_src(src) == []
    print("[PASS] M2 positive control: ledger reports and a marked non-concerns note pass")


def test_gate_modules_route_through_ledger() -> None:
    files = _gate_files()
    assert {f.name for f in files} >= {"compile_and_verify.py", "look_s_render.py", "master_gate.py"}, [f.name for f in files]
    probs = routing_problems(files, ROOT, _ledger_ids())
    assert probs == [], "\n".join(probs)
    print(f"[PASS] M2: {len(files)} gate modules route every concerns / warnings / issues entry through rules_ledger.report")


if __name__ == "__main__":
    raise SystemExit(_harness.main(globals()))
