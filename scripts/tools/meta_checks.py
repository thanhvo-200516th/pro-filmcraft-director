#!/usr/bin/env python3
"""Static checks behind the meta rules (SPEC 1.0): M1, M2 (static part), M3 (static part), M4 (static part), M5, M6, M7.

Every function returns a list of problem strings (empty = ok); tests/test_rules_ledger.py runs them on the repo and on
deliberately broken temp copies (negative controls). They are the ledger's `enforced_by` symbols, so M1 can disable them and
check that each negative control then fails.

  bare_warning_problems     M2: no gate file records a rule outcome as a bare concerns / warnings append or _add_diag WARN /
                            ERROR; a non-rule render note is marked '# M2: diagnostic <reason>'
  unclassified_flags        M3: every --no-* / --allow-* / --skip-* / --force* / --noise / --lenient option, every
                            BooleanOptionalAction(default=True) (as --no-X) and every --tier with a 'fast' choice in
                            scripts/**/*.py, plus the same flags in scripts/run_director.sh, is classified in ledger.flags
  env_bypass_reads          M3: no environment variable read whose name looks like a rule switch (PFD_DISABLE*, *SKIP*, ...)
  entrypoint_problems       M4: every ledger entrypoint reaches master_gate
  delivery_doc_problems     M4: SKILL 1.3 and 3.8 say compile VERIFIED alone is not delivery; 3.8 names master_gate.py --publish
  threshold_mirror_problems M5: every ledger threshold equals its mirror constant (code / JSON stays canonical)
  threshold_record_problems M5: code == ledger == tests/threshold_baseline.json for every threshold; a baseline change needs a
                            presets/threshold_changelog.md line (hash-chained)
  threshold_override_problems  M5: no preset / industry pack / Style-DNA cartridge sets a ledger threshold key to another value
  control_source_problems   M6: no ledger control (or a same-module helper it calls) has a skip path or reads /home run folders
  skip_ratchet_problems     M6: lines with a literal [SKIP] in tests/test_*.py <= tests/skip_baseline.txt
  runner_problems           M7: run_all.py runs the ledger test first, keeps the fast suites fast; pre-push hook and install.sh
                            call run_all.py
  m1_problems               M1: every rule enforced, controls pass and can fail, mirrors equal (harness injected)
"""

from __future__ import annotations

import ast
import hashlib
import importlib
import json
import os
import re
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
_ESCAPE = (r"(?:no|allow|skip|force|noise|lenient|raw|quick|fast|bypass|ignore|disable|unsafe|relax|permissive|unchecked|override|"
           r"insecure|legacy|final|off)")
WAIVER_LIKE = re.compile(rf"^--(?:no|allow|skip)-|^--noise$|^--lenient$|^--force|^--(?:[a-z0-9]+-)*{_ESCAPE}(?:-[a-z0-9]+)*$")
SHELL_FLAG = re.compile(r"(?<![\w-])(--(?:no|allow|skip)-[a-z0-9-]+|--force[a-z0-9-]*|--noise|--lenient|"
                        rf"--(?:[a-z0-9]+-)*{_ESCAPE}(?:-[a-z0-9]+)*)(?![\w-])")
ENV_BYPASS = re.compile(r"DISABLE|SKIP|BYPASS|LENIENT|WAIVE|NO_?GATE|NO_?CHECK|ALLOW|UNSAFE|QUICK|FAST|RAW|FINAL|IGNORE|RELAX|"
                        r"FORCE|OVERRIDE|(?:^|_)OFF(?:_|$)|LEGACY", re.I)
REGISTRY = "presets/m3_registry.json"
DELIVERY_PHRASE = "compile verified alone is not delivery"
FAST_SUITES = ("test_rules_ledger.py", "test_hygiene_ratchet.py", "test_doc_invariants.py")
OVERRIDE_GLOBS = ("presets/*.json", "packs/industries/*.pack.json", "styles/*.dna.json")
SKIP_MARK = "[SKIP]"


def _ledger(ledger: dict | None) -> dict:
    if ledger is not None:
        return ledger
    sys.path.insert(0, str(SKILL_ROOT / "scripts" / "tools"))
    import rules_ledger
    return rules_ledger.load()


def _code_lines(text: str) -> list[str]:
    return [ln for ln in text.splitlines() if not ln.lstrip().startswith("#")]


# ----------------------------------------------------------------------------- M2
M2_FILES = ("scripts/tools/compile_and_verify.py", "scripts/tools/look_s_render.py", "scripts/tools/web_plate_builder.py",
            "scripts/tools/master_gate.py")
M2_GLOBS = ("scripts/tools/*_checks.py",)
M2_SINK = re.compile(r"(?:^|_)(concerns|warnings|warns)$")
M2_MARK = "# M2: diagnostic"
M2_DIAG_SEVERITIES = ("WARN", "ERROR")


def _is_ledger_report(node: ast.AST, ids: set[str]) -> bool:
    """`rules_ledger.report("<ledger id>", ...)` / `report("<ledger id>", ...)` with a literal id that is in the ledger."""
    if not (isinstance(node, ast.Call) and node.args):
        return False
    f = node.func
    name = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""
    return name == "report" and _const_str(node.args[0]) in ids


def bare_warning_problems(root: Path = SKILL_ROOT, ledger: dict | None = None) -> list[str]:
    """M2: in the gate files, every `concerns.append`, `_add_diag(..., 'WARN' | 'ERROR')` and `*warnings / warns.append` records
    a rule outcome through rules_ledger.report("<ledger id>", ...). A warnings / warns append that is not a rule outcome (a render
    note, never part of a verdict) must say so with an `# M2: diagnostic <reason>` comment on its line or the line above;
    `concerns` and `_add_diag` WARN / ERROR have no such escape."""
    led = _ledger(ledger)
    ids = {r["id"] for r in led["rules"]} | {f for r in led["rules"] for f in r.get("finding_ids", [])}
    files = [root / f for f in M2_FILES] + sorted({p for g in M2_GLOBS for p in root.glob(g)})
    probs: list[str] = []
    for p in files:
        if not p.is_file():
            continue
        rel = p.relative_to(root).as_posix()
        src = p.read_text(encoding="utf-8")
        lines = src.splitlines()
        for node in ast.walk(ast.parse(src)):
            if not isinstance(node, ast.Call):
                continue
            f = node.func
            if isinstance(f, ast.Attribute) and f.attr == "append" and isinstance(f.value, ast.Name):
                m = M2_SINK.search(f.value.id)
                if not m or (node.args and _is_ledger_report(node.args[0], ids)):
                    continue
                span = lines[max(0, node.lineno - 2):node.end_lineno or node.lineno]
                if m.group(1) != "concerns" and any(M2_MARK in ln for ln in span):
                    continue
                probs.append(f"{rel}:{node.lineno}: {f.value.id}.append records a bare warning (M2: rules_ledger.report('<ledger "
                             f"id>', ...){'' if m.group(1) == 'concerns' else f', or mark a non-rule note {M2_MARK!r}'})")
            elif (isinstance(f, ast.Name) and f.id == "_add_diag") or (isinstance(f, ast.Attribute) and f.attr == "_add_diag"):
                if any(_const_str(a) in M2_DIAG_SEVERITIES for a in [*node.args, *(k.value for k in node.keywords)]):
                    probs.append(f"{rel}:{node.lineno}: _add_diag(..., WARN / ERROR) records a rule outcome outside rules_ledger.report")
    return probs


# ----------------------------------------------------------------------------- M3
def _const_str(node: ast.AST) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def argparse_flags(src: str) -> list[tuple[str, int]]:
    """[(flag, line)] of the waiver-like options an argparse-using source defines."""
    out: list[tuple[str, int]] = []
    for node in ast.walk(ast.parse(src)):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "add_argument"):
            continue
        opts = [s for s in (_const_str(a) for a in node.args) if s and s.startswith("--")]
        kw = {k.arg: k.value for k in node.keywords if k.arg}
        out += [(o, node.lineno) for o in opts if WAIVER_LIKE.match(o)]
        action = kw.get("action")
        if action is not None and "BooleanOptionalAction" in ast.unparse(action):
            default = kw.get("default")
            if isinstance(default, ast.Constant) and default.value is True:
                out += [(f"--no-{o[2:]}", node.lineno) for o in opts]
        if "--tier" in opts and kw.get("choices") is not None and "'fast'" in ast.unparse(kw["choices"]).replace('"', "'"):
            out.append(("--tier fast", node.lineno))
    return out


def flag_definitions(root: Path = SKILL_ROOT) -> list[tuple[str, str, str]]:
    """[(tool basename, flag, 'path:line')] for scripts/**/*.py (vendor included) and scripts/run_director.sh."""
    out: list[tuple[str, str, str]] = []
    for p in sorted((root / "scripts").rglob("*.py")):
        if "__pycache__" in p.parts:
            continue
        rel = p.relative_to(root).as_posix()
        out += [(p.name, f, f"{rel}:{ln}") for f, ln in argparse_flags(p.read_text(encoding="utf-8"))]
    sh = root / "scripts" / "run_director.sh"
    if sh.is_file():
        for n, ln in enumerate(sh.read_text(encoding="utf-8").splitlines(), 1):
            if not ln.lstrip().startswith("#"):
                out += [(sh.name, f, f"scripts/run_director.sh:{n}") for f in SHELL_FLAG.findall(ln)]
    return out


def _registry(root: Path) -> dict:
    p = root / REGISTRY
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}


def bool_flags(src: str) -> list[tuple[str, int]]:
    """[(flag, line)] of every plain switch (action store_true / store_false / store_const) an argparse source defines."""
    out: list[tuple[str, int]] = []
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "add_argument":
            act = next((_const_str(k.value) for k in node.keywords if k.arg == "action"), None)
            if act in ("store_true", "store_false", "store_const"):
                out += [(o, node.lineno) for o in (_const_str(a) for a in node.args) if o and o.startswith("--")]
    return out


def bool_flag_definitions(root: Path = SKILL_ROOT) -> list[tuple[str, str, str]]:
    out: list[tuple[str, str, str]] = []
    for p in sorted((root / "scripts").rglob("*.py")):
        if "__pycache__" not in p.parts:
            rel = p.relative_to(root).as_posix()
            out += [(p.name, f, f"{rel}:{ln}") for f, ln in bool_flags(p.read_text(encoding="utf-8"))]
    return out


def unclassified_flags(root: Path = SKILL_ROOT, ledger: dict | None = None) -> list[str]:
    """M3: every escape-shaped flag (WAIVER_LIKE: no- / allow- / skip- / force / raw / quick / fast / bypass / ignore ...) is in
    ledger.flags (waiver or non_waiver + reason); every other plain switch (store_true / store_false) is in ledger.flags or in
    presets/m3_registry.json `bool_flags` (reviewed benign switches), so a NEW switch fails until someone classifies it."""
    led = _ledger(ledger)
    known = {(f["tool"], f["flag"]) for f in led["flags"]}
    reviewed = {(t, f) for t, fl in _registry(root).get("bool_flags", {}).items() for f in fl}
    seen: set[tuple[str, str]] = set()
    probs = []
    for tool, flag, where in flag_definitions(root):
        if (tool, flag) not in known and (tool, flag) not in seen:
            seen.add((tool, flag))
            probs.append(f"{where}: {tool} {flag} is not classified in the rules ledger flags (waiver or non_waiver)")
    for tool, flag, where in bool_flag_definitions(root):
        if (tool, flag) not in known | reviewed and (tool, flag) not in seen:
            seen.add((tool, flag))
            probs.append(f"{where}: {tool} {flag} is a switch that is neither in the rules ledger flags nor reviewed in {REGISTRY} bool_flags "
                         "(a new switch must be classified: waiver with rules, or non_waiver with a reason)")
    probs += [f"{REGISTRY}: bool_flags {t} {f} looks like an escape switch: classify it in the rules ledger flags"
              for t, fl in _registry(root).get("bool_flags", {}).items() for f in fl if WAIVER_LIKE.match(f)]
    return probs


DYNAMIC = "<dynamic>"          # an env read whose name cannot be proven: never registered, so it always fails the allowlist


def _literals(node: ast.AST | None, consts: dict[str, set[str] | None]) -> set[str] | None:
    """Every string `node` can be: literals, `"a" + "b"`, f-strings of literals, names bound only to literals (module constants,
    loop variables over a literal tuple / list). None = not provable."""
    if isinstance(node, ast.Constant):
        return {node.value} if isinstance(node.value, str) else None
    if isinstance(node, ast.Name):
        return consts.get(node.id)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        l, r = _literals(node.left, consts), _literals(node.right, consts)
        return {x + y for x in l for y in r} if l is not None and r is not None else None
    if isinstance(node, ast.JoinedStr):
        parts = [_literals(v.value if isinstance(v, ast.FormattedValue) else v, consts) for v in node.values]
        out: set[str] | None = {""}
        for part in parts:
            out = None if out is None or part is None else {x + y for x in out for y in part}
        return out
    if isinstance(node, ast.IfExp):
        l, r = _literals(node.body, consts), _literals(node.orelse, consts)
        return l | r if l is not None and r is not None else None
    return None


Cells = list[list["set[str] | None"]]          # rows of a literal sequence: each cell is the set of strings it can be, None = unprovable


def _seq_rows(node: ast.AST, consts: dict[str, set[str] | None], seqs: dict[str, Cells]) -> Cells | None:
    """Rows of a literal tuple / list, `a + b` of them, a name bound to one, or a comprehension over one (`[(n, x) for n in (..)]`)."""
    if isinstance(node, (ast.Tuple, ast.List)):
        return [[_literals(c, consts) for c in (e.elts if isinstance(e, (ast.Tuple, ast.List)) else [e])] for e in node.elts]
    if isinstance(node, ast.Name):
        return seqs.get(node.id)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        l, r = _seq_rows(node.left, consts, seqs), _seq_rows(node.right, consts, seqs)
        return l + r if l is not None and r is not None else None
    if isinstance(node, (ast.ListComp, ast.GeneratorExp)) and len(node.generators) == 1 and not node.generators[0].ifs and isinstance(
            node.generators[0].target, ast.Name):
        gen = node.generators[0]
        src = _seq_rows(gen.iter, consts, seqs)
        if src is None or any(len(r) != 1 or r[0] is None for r in src):
            return None
        out: Cells = []
        for row in src:
            for v in sorted(row[0]):
                inner = {**consts, gen.target.id: {v}}
                out += _seq_rows(ast.Tuple(elts=[node.elt], ctx=ast.Load()), inner, seqs) or []
        return out
    return None


def _unbind(target: ast.AST, consts: dict[str, set[str] | None]) -> None:
    for n in ast.walk(target):
        if isinstance(n, ast.Name):
            consts[n.id] = None


def _bind_loop(target: ast.AST, rows: Cells | None, consts: dict[str, set[str] | None], seen: set[str]) -> None:
    """`for target in <rows>`: a name takes the union of its column; anything not provable is unbound (None)."""
    elts = target.elts if isinstance(target, (ast.Tuple, ast.List)) else [target]
    for i, t in enumerate(elts):
        if not isinstance(t, ast.Name):
            _unbind(t, consts)
            continue
        cells = [r[i] if i < len(r) else None for r in rows or []] if rows else [None]
        vals: set[str] | None = set()
        for c in cells:
            vals = None if vals is None or c is None else vals | c
        _merge(t.id, vals, consts, seen)


def _merge(name: str, vals: set[str] | None, consts: dict[str, set[str] | None], seen: set[str]) -> None:
    """A binding in this scope: the first one shadows whatever the outer scope held, later ones widen it."""
    old = consts.get(name, set()) if name in seen else set()
    seen.add(name)
    consts[name] = None if vals is None or old is None else old | vals


def _scope_nodes(scope: ast.AST) -> tuple[list[ast.AST], list[ast.AST]]:
    """(nodes of this scope, nested function / class scopes): a name bound in a function does not leak into its siblings."""
    nodes: list[ast.AST] = []
    nested: list[ast.AST] = []
    stack = list(ast.iter_child_nodes(scope))
    while stack:
        n = stack.pop()
        nodes.append(n)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            nested.append(n)
        else:
            stack.extend(ast.iter_child_nodes(n))
    return nodes, nested


def _scope_constants(nodes: list[ast.AST], scope: ast.AST, inherited: tuple[dict, dict]) -> tuple[dict, dict]:
    """(name -> strings it can hold, name -> literal rows) inside one scope, on top of the enclosing scope's."""
    seqs: dict[str, Cells] = dict(inherited[1])
    params = [a.arg for a in [*scope.args.posonlyargs, *scope.args.args, *scope.args.kwonlyargs, scope.args.vararg, scope.args.kwarg]
              if a is not None] if isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)) else []
    for _ in range(3):                                            # later passes see constants defined from earlier ones
        consts: dict[str, set[str] | None] = {**inherited[0], **dict.fromkeys(params)}
        seen = set(params)
        seqs2: dict[str, Cells] = {}
        for node in sorted(nodes, key=lambda n: (getattr(n, "lineno", 0), getattr(n, "col_offset", 0))):
            if isinstance(node, (ast.Assign, ast.AnnAssign)) and getattr(node, "value", None) is not None:
                for t in node.targets if isinstance(node, ast.Assign) else [node.target]:
                    rows = _seq_rows(node.value, consts, seqs)
                    if isinstance(t, ast.Name):
                        _merge(t.id, _literals(node.value, consts), consts, seen)
                        if rows is not None:
                            seqs2[t.id] = rows
                    else:
                        _unbind(t, consts)
            elif isinstance(node, (ast.For, ast.comprehension)):
                _bind_loop(node.target, _seq_rows(node.iter, consts, seqs), consts, seen)
            elif isinstance(node, (ast.AugAssign, ast.NamedExpr, ast.withitem)) or (
                    isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store) and node.id not in seen):
                for n in ast.walk(node):
                    if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                        consts[n.id] = None
                        seen.add(n.id)
        seqs = {**seqs, **seqs2}
    return consts, seqs


def _env_aliases(tree: ast.AST) -> tuple[set[str], set[str]]:
    """(names bound to os.environ, names bound to os.getenv): `from os import environ as e`, `env = os.environ`, `import os as o`."""
    env, getenv = {"os.environ"}, {"os.getenv"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name == "os" and a.asname:
                    env.add(f"{a.asname}.environ")
                    getenv.add(f"{a.asname}.getenv")
        elif isinstance(node, ast.ImportFrom) and node.module == "os":
            for a in node.names:
                if a.name == "environ":
                    env.add(a.asname or a.name)
                elif a.name == "getenv":
                    getenv.add(a.asname or a.name)
    for _ in range(3):
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], (ast.Name, ast.Attribute)):
                v, t = ast.unparse(node.value), ast.unparse(node.targets[0])
                if v in env:
                    env.add(t)
                elif v in getenv:
                    getenv.add(t)
                elif isinstance(node.value, ast.Call) and ast.unparse(node.value.func) == "getattr" and node.value.args and (
                        ast.unparse(node.value.args[0]) in {e.split(".")[0] for e in env | getenv}):
                    env.add(t)                   # getattr(os, "environ"): treated as the environment itself
    return env, getenv


def _env_names_py(src: str) -> list[tuple[str, int]]:
    """[(name, line)] of every environment read in a Python source, following aliases and string constants (scope by scope). A name
    that cannot be proven is reported as DYNAMIC (it is never registered, so it fails); so is iterating the whole environment."""
    tree = ast.parse(src)
    env, getenv = _env_aliases(tree)
    reads = {e + m for e in env for m in (".get", ".setdefault", ".pop")} | getenv
    roots = {e.split(".")[0] for e in env | getenv}
    out: list[tuple[str, int]] = []

    def visit(scope: ast.AST, inherited: tuple[dict, dict]) -> None:
        nodes, nested = _scope_nodes(scope)
        consts, seqs = _scope_constants(nodes, scope, inherited)

        def add(arg: ast.AST | None, line: int) -> None:
            vals = _literals(arg, consts)
            if vals:
                out.extend((v, line) for v in sorted(vals))
            else:
                out.append((DYNAMIC, line))

        for node in nodes:
            if isinstance(node, ast.Call):
                f = ast.unparse(node.func)
                if f in reads or f.endswith("environ.get") or f.endswith("getenv") or f.endswith("environ.setdefault"):
                    add(node.args[0] if node.args else next((k.value for k in node.keywords if k.arg in ("key", "name")), None),
                        node.lineno)
                elif f == "getattr" and node.args and ast.unparse(node.args[0]) in roots | env:
                    out.append((DYNAMIC, node.lineno))           # getattr(os, "getenv")(...) / getattr(os.environ, name)
            elif isinstance(node, ast.Subscript) and ast.unparse(node.value) in env:
                add(node.slice, node.lineno)
            elif isinstance(node, ast.Compare) and any(ast.unparse(c) in env for c in node.comparators):
                add(node.left, node.lineno)
            elif isinstance(node, (ast.For, ast.comprehension)) and ast.unparse(node.iter) in env:
                out.append((DYNAMIC, getattr(node, "lineno", getattr(node.iter, "lineno", 0))))     # for k in os.environ
            elif isinstance(node, ast.Attribute) and ast.unparse(node.value) in env and node.attr in (
                    "items", "keys", "values", "update", "__iter__", "__getitem__", "__contains__", "popitem"):
                out.append((DYNAMIC, node.lineno))
        for n in nested:
            visit(n, (consts, seqs))

    visit(tree, ({}, {}))
    return out


_SH_ASSIGN = re.compile(r"(?:^|[\s;&|(])(?:(?:export|local|declare|readonly|typeset)\s+(?:-\w+\s+)*)?([A-Za-z_][A-Za-z0-9_]*)\+?=")
_SH_BINDERS = re.compile(r"\b(?:for|select)\s+([A-Za-z_][A-Za-z0-9_]*)\s+in\b|\b(?:read|getopts|mapfile|readarray)\s+(?:-\w+\s+)*"
                         r"(?:[\w:]+\s+)?([A-Za-z_][A-Za-z0-9_]*)")
SH_BUILTINS = frozenset({"BASH_SOURCE", "BASH_REMATCH", "BASH_VERSION", "BASH", "PWD", "OLDPWD", "RANDOM", "UID", "EUID", "IFS", "LINENO",
                         "FUNCNAME", "PIPESTATUS", "SECONDS", "HOSTNAME", "OPTIND", "OPTARG", "REPLY", "SHELLOPTS", "PPID"})


def _sh_env_names(text: str) -> list[tuple[str, int]]:
    """Variables a shell script reads but never assigns, binds in a loop / read, or gets from the shell itself: the environment."""
    lines = [(n, ln) for n, ln in enumerate(text.splitlines(), 1) if not ln.lstrip().startswith("#")]
    local = set(SH_BUILTINS)
    for _, ln in lines:
        local |= {m.group(1) for m in _SH_ASSIGN.finditer(ln)}
        for m in _SH_BINDERS.finditer(ln):
            local |= {g for g in m.groups() if g}
    return [(m.group(1), n) for n, ln in lines for m in re.finditer(r"\$\{?([A-Za-z_][A-Za-z0-9_]*)", ln) if m.group(1) not in local]


def _mjs_env_names(text: str) -> list[tuple[str, int]]:
    names = [(m.group(1), text[:m.start()].count("\n") + 1)
             for m in re.finditer(r"process\.env(?:\.|\[\s*[\"'])([A-Za-z_][A-Za-z0-9_]*)", text)]
    dyn = [m.start() for m in re.finditer(r"process\.env\s*\[\s*(?![\"'])|(?:Object\.(?:keys|entries|values)\(|=\s*)process\.env\b(?!\.)"
                                          r"(?!\s*[,)}])|\}\s*=\s*process\.env", text)]
    return names + [(DYNAMIC, text[:i].count("\n") + 1) for i in dyn]


def env_reads(root: Path = SKILL_ROOT) -> list[tuple[str, str, int]]:
    """[(name, rel path, line)] of every environment variable read in scripts/**: os.environ[...] / .get / getenv / `in os.environ`
    (aliases and string constants followed; an unprovable name is DYNAMIC) in Python, process.env in .mjs, and every shell variable
    a script reads without assigning it. Passing the whole environment to a child (`{**os.environ}`, `.copy()`) reads no name."""
    out: list[tuple[str, str, int]] = []
    for p in sorted((root / "scripts").rglob("*")):
        if not p.is_file() or "__pycache__" in p.parts or p.suffix not in (".py", ".mjs", ".sh"):
            continue
        rel = p.relative_to(root).as_posix()
        text = p.read_text(encoding="utf-8")
        names = _env_names_py(text) if p.suffix == ".py" else _mjs_env_names(text) if p.suffix == ".mjs" else _sh_env_names(text)
        out += [(name, rel, ln) for name, ln in names]
    return out


ENV_KINDS = ("path", "binary", "tuning", "display", "visual_ab")


def _env_entry_ok(env: dict, name: str) -> bool:
    ent = env.get(name)
    return isinstance(ent, dict) and ent.get("kind") in ENV_KINDS and bool(str(ent.get("reason", "")).strip())


def _looks_like_switch(name: str) -> bool:
    return name.startswith("PFD_DISABLE") or bool(ENV_BYPASS.search(name))


def env_bypass_reads(root: Path = SKILL_ROOT) -> list[str]:
    """M3 allowlist (the ledger's `enforced_by` symbol): an environment read passes only when its name is in presets/m3_registry.json
    `env` with a kind and a reason; an unregistered or unprovable (`<dynamic>`) read fails, and a registered name that looks like a
    rule switch (PFD_DISABLE*, *SKIP*, *QUICK* ...) still fails. The name pattern is a second net, not the gate."""
    env = _registry(root).get("env", {})
    probs = []
    if not (root / REGISTRY).is_file():
        if root == SKILL_ROOT:
            return [f"{REGISTRY}: the env allowlist is missing (a deleted registry must not turn the allowlist off)"]
        env = None                                    # a bare fixture tree without a registry: only the name net applies
    for name, rel, ln in env_reads(root):
        if _looks_like_switch(name):
            probs.append(f"{rel}:{ln}: environment variable {name} looks like a rule switch (no env read may disable a rule)")
        elif env is not None and not _env_entry_ok(env, name):
            probs.append(f"{rel}:{ln}: environment variable {name} is not registered in {REGISTRY} env (allowlist: an env var may not "
                         "change a rule outcome; register path / binary / tuning / display / visual_ab inputs with a reason)")
    return probs


def unregistered_env_reads(root: Path = SKILL_ROOT) -> list[str]:
    """M3: every environment variable the scripts read is registered in presets/m3_registry.json `env` with a kind (path / binary /
    tuning / display / visual_ab) and a reason, and a name that looks like a rule switch can never be registered; a new read fails
    until it is reviewed. (An env var may not disable or relax a ledger rule: that is what flags are for.)"""
    env = _registry(root).get("env", {})
    probs, seen = [], set()
    for name, rel, ln in env_reads(root):
        if name in seen:
            continue
        if not _env_entry_ok(env, name):
            seen.add(name)
            probs.append(f"{rel}:{ln}: environment variable {name} is not registered in {REGISTRY} env "
                         f"(kind {'/'.join(ENV_KINDS)} + reason): an env var may not change a rule outcome")
    probs += [f"{REGISTRY}: env {n} looks like a rule switch and cannot be registered" for n in env if _looks_like_switch(n)]
    return probs


# ----------------------------------------------------------------------------- M4
def _reaches_master_gate_py(src: str) -> bool:
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Import) and any(a.name == "master_gate" for a in node.names):
            return True
        if isinstance(node, ast.ImportFrom) and node.module == "master_gate":
            return True
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.endswith("master_gate.py"):
            return True
    return False


def entrypoint_problems(root: Path = SKILL_ROOT, ledger: dict | None = None) -> list[str]:
    """Every ledger entrypoint reaches master_gate. `entrypoints_deferred` (Track A until SPEC Phase 4 / Q11) lists the
    entrypoints not wired yet, each with a reason and the phase that wires it; a path may not be in both lists."""
    led = _ledger(ledger)
    probs = []
    for d in led.get("entrypoints_deferred", []):
        if not (isinstance(d, dict) and d.get("path") and str(d.get("reason", "")).strip() and str(d.get("until", "")).strip()):
            probs.append(f"entrypoints_deferred entry {d!r} needs path, reason and until")
        elif d["path"] in led["entrypoints"]:
            probs.append(f"{d['path']}: listed both as an entrypoint and as deferred")
    for rel in led["entrypoints"]:
        p = root / rel
        if not p.is_file():
            probs.append(f"{rel}: ledger entrypoint does not exist")
            continue
        text = p.read_text(encoding="utf-8")
        ok = _reaches_master_gate_py(text) if p.suffix == ".py" else any("master_gate.py" in ln for ln in _code_lines(text))
        if not ok:
            probs.append(f"{rel}: entrypoint never reaches master_gate (M4: the master must go through master_gate)")
    return probs


def delivery_doc_problems(root: Path = SKILL_ROOT) -> list[str]:
    sys.path.insert(0, str(SKILL_ROOT / "scripts" / "tools"))
    from skill_structure import section_text
    text = (root / "SKILL.md").read_text(encoding="utf-8")
    probs = []
    for sec in ("1.3", "3.8"):
        body = re.sub(r"[`*]", "", section_text(text, sec)).lower()
        if DELIVERY_PHRASE not in body:
            probs.append(f"SKILL.md {sec} must say '{DELIVERY_PHRASE}' (M4)")
    if "master_gate.py --publish" not in section_text(text, "3.8"):
        probs.append("SKILL.md 3.8 must name `master_gate.py --publish` as the delivery path (M4)")
    return probs


# ----------------------------------------------------------------------------- M5
def _json_path(doc: Any, dotted: str) -> Any:
    for k in dotted.split("."):
        doc = doc[int(k)] if isinstance(doc, list) else doc[k]
    return doc


def _module(path: Path) -> ModuleType:
    if str(path.parent) not in sys.path:
        sys.path.insert(0, str(path.parent))
    mod = sys.modules.get(path.stem) or importlib.import_module(path.stem)
    if Path(getattr(mod, "__file__", "") or "").resolve() != path.resolve():
        raise ImportError(f"module name {path.stem!r} resolves to {getattr(mod, '__file__', None)}, not {path}")
    return mod


def mirror_value(mirror: str, root: Path = SKILL_ROOT) -> Any:
    rel, _, sym = mirror.partition("::")
    p = root / rel
    if p.suffix == ".json":
        return _json_path(json.loads(p.read_text(encoding="utf-8")), sym)
    owner: Any = _module(p)
    for part in sym.split("."):
        owner = getattr(owner, part)
    return owner


def _norm(v: Any) -> Any:
    if isinstance(v, (tuple, list)):
        return [_norm(x) for x in v]
    if isinstance(v, dict):
        return {k: _norm(x) for k, x in v.items()}
    return v


def threshold_mirror_problems(ledger: dict | None = None, root: Path = SKILL_ROOT) -> list[str]:
    probs = []
    for r in _ledger(ledger)["rules"]:
        for th in r["thresholds"]:
            try:
                got = mirror_value(th["mirror"], root)
            except Exception as exc:  # noqa: BLE001 - an unresolvable mirror is an M5 problem, never ignored
                probs.append(f"{r['id']}: threshold {th['name']} mirror {th['mirror']} unresolved ({type(exc).__name__}: {exc})"[:260])
                continue
            if _norm(got) != _norm(th["value"]):
                probs.append(f"{r['id']}: threshold {th['name']} = {th['value']!r} but mirror {th['mirror']} = {got!r}")
    return probs


THRESHOLD_BASELINE = "tests/threshold_baseline.json"
THRESHOLD_CHANGELOG = "presets/threshold_changelog.md"
_TH_LINE = re.compile(r"^threshold (\S+) (\S+) -> (\S+) (\d{4}-\d{2}-\d{2}) (\S.*)$")
_TH_FIX = "update baseline and add a CHANGELOG line"


def _canon_sha(values: dict[str, Any]) -> str:
    blob = json.dumps({k: _norm(v) for k, v in values.items()}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def threshold_record_problems(ledger: dict | None = None, root: Path = SKILL_ROOT, baseline: Path | None = None,
                              changelog: Path | None = None) -> list[str]:
    """M5 (breach 7): a gate threshold cannot change silently. Code mirror == ledger value == tests/threshold_baseline.json value
    for every ledger threshold; the baseline's sha256 equals `baseline_sha256` in presets/threshold_changelog.md; replaying the
    changelog's `threshold <name> <old> -> <new> <date> <reason>` lines backwards from the baseline must land on `origin_sha256`
    (so a changed baseline value without its changelog line is caught even when code, ledger and baseline agree).
    `baseline` / `changelog` default to root / THRESHOLD_BASELINE and root / THRESHOLD_CHANGELOG (tests pass temp copies)."""
    probs: list[str] = []
    try:
        base_bytes = Path(baseline or root / THRESHOLD_BASELINE).read_bytes()
        base = json.loads(base_bytes)["thresholds"]
        log = Path(changelog or root / THRESHOLD_CHANGELOG).read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return [f"{THRESHOLD_BASELINE} / {THRESHOLD_CHANGELOG} unreadable ({type(exc).__name__}: {exc}); {_TH_FIX}"]
    seen: set[str] = set()
    for r in _ledger(ledger)["rules"]:
        for th in r["thresholds"]:
            name = th["name"]
            seen.add(name)
            try:
                code: Any = mirror_value(th["mirror"], root)
            except Exception as exc:  # noqa: BLE001 - an unresolvable mirror is an M5 problem, never ignored
                code = f"<unresolved {type(exc).__name__}>"
            if name not in base:
                probs.append(f"{r['id']}: threshold {name} is not in {THRESHOLD_BASELINE}; {_TH_FIX}")
            elif not (_norm(code) == _norm(th["value"]) == _norm(base[name])):
                probs.append(f"{r['id']}: threshold {name}: code {code!r} / ledger {th['value']!r} / baseline {base[name]!r} disagree "
                             f"(a gate threshold changed): {_TH_FIX} ('threshold {name} <old> -> <new> <date> <reason>' in "
                             f"{THRESHOLD_CHANGELOG})")
    probs += [f"{THRESHOLD_BASELINE}: {k} is not a ledger threshold any more; {_TH_FIX}" for k in sorted(set(base) - seen)]
    heads = {k: [ln.split()[1] for ln in log if ln.startswith(k + " ") and len(ln.split()) == 2] for k in ("baseline_sha256", "origin_sha256")}
    for k, v in heads.items():
        if len(v) != 1:
            probs.append(f"{THRESHOLD_CHANGELOG}: needs exactly one '{k} <hex>' line, found {len(v)}")
    if probs:
        return probs
    sha = hashlib.sha256(base_bytes).hexdigest()
    if sha != heads["baseline_sha256"][0]:
        probs.append(f"{THRESHOLD_BASELINE} sha256 {sha[:12]}.. != baseline_sha256 {heads['baseline_sha256'][0][:12]}.. recorded in "
                     f"{THRESHOLD_CHANGELOG}: {_TH_FIX}")
    cur = dict(base)
    rows = [(n, ln) for n, ln in enumerate(log, 1) if ln.startswith("threshold ")]
    for n, ln in reversed(rows):
        m = _TH_LINE.match(ln)
        if not m:
            probs.append(f"{THRESHOLD_CHANGELOG}:{n}: not 'threshold <name> <old> -> <new> <date> <reason>'")
            continue
        name, old, new = m.group(1), m.group(2), m.group(3)
        try:
            old_v, new_v = json.loads(old), json.loads(new)
        except ValueError:
            probs.append(f"{THRESHOLD_CHANGELOG}:{n}: old / new value is not JSON")
            continue
        if (new_v is None and name in cur) or (new_v is not None and (name not in cur or _norm(cur[name]) != _norm(new_v))):
            probs.append(f"{THRESHOLD_CHANGELOG}:{n}: {name} -> {new} but the baseline (after later lines) has {cur.get(name)!r}")
            continue
        if old_v is None:            # `threshold NEW_NAME null -> 3 ...` adds a threshold, `... 3 -> null ...` removes one
            cur.pop(name)
        else:
            cur[name] = old_v
    origin = _canon_sha(cur)
    if not probs and origin != heads["origin_sha256"][0]:
        probs.append(f"replaying {THRESHOLD_CHANGELOG} backwards from {THRESHOLD_BASELINE} gives origin sha256 {origin[:12]}.. != "
                     f"origin_sha256 {heads['origin_sha256'][0][:12]}..: a baseline value changed without its changelog line; {_TH_FIX}")
    return probs


def _walk(o: Any, path: tuple = ()):
    if isinstance(o, dict):
        for k, v in o.items():
            yield path + (str(k),), v
            yield from _walk(v, path + (str(k),))
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from _walk(v, path + (str(i),))


def threshold_override_problems(ledger: dict | None = None, root: Path = SKILL_ROOT) -> list[str]:
    """A preset / pack / cartridge key named like a ledger threshold (case-insensitive), with a value of the same shape that
    differs from the ledger value, outside the threshold's own mirror location. Every file must load as JSON."""
    ths: dict[str, list[dict]] = {}
    for r in _ledger(ledger)["rules"]:
        for th in r["thresholds"]:
            ths.setdefault(th["name"].lower(), []).append(th)
    probs = []
    files = sorted({p for g in OVERRIDE_GLOBS for p in root.glob(g)})
    for p in files:
        rel = p.relative_to(root).as_posix()
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            probs.append(f"{rel}: does not load as JSON ({exc})")
            continue
        for path, val in _walk(doc):
            for th in ths.get(path[-1].lower(), []):
                if th["mirror"] == f"{rel}::{'.'.join(path)}":
                    continue
                want = _norm(th["value"])
                same_shape = isinstance(_norm(val), type(want)) or (isinstance(val, (int, float)) and isinstance(want, (int, float))
                                                                    and not isinstance(val, bool))
                if same_shape and _norm(val) != want:
                    probs.append(f"{rel}::{'.'.join(path)} = {val!r} overrides ledger threshold {th['name']} = {th['value']!r}")
    return probs


# ----------------------------------------------------------------------------- M6
def _function_sources(test_file: Path, name: str) -> list[str] | None:
    """Source of `name` and of every same-module function it calls (transitively); None when `name` is missing."""
    src = test_file.read_text(encoding="utf-8")
    tree = ast.parse(src)
    defs = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    if name not in defs:
        return None
    out, todo, seen = [], [name], set()
    while todo:
        fn = todo.pop()
        if fn in seen:
            continue
        seen.add(fn)
        out.append(ast.get_source_segment(src, defs[fn]) or "")
        todo += [c.func.id for c in ast.walk(defs[fn]) if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)
                 and c.func.id in defs]
    return out


def control_source_problems(ledger: dict | None = None, root: Path = SKILL_ROOT) -> list[str]:
    probs = []
    for r in _ledger(ledger)["rules"]:
        for node in r["negative_controls"] + r["positive_controls"]:
            rel, _, name = node.partition("::")
            f = Path(rel) if Path(rel).is_absolute() else root / rel
            srcs = _function_sources(f, name) if f.is_file() else None
            if srcs is None:
                probs.append(f"{r['id']}: control {node} not found")
                continue
            text = "\n".join(srcs)
            if SKIP_MARK in text or "[SK" in text:   # the skip marker, also when split to dodge the ratchet; a SKIP status value
                probs.append(f"{r['id']}: control {node} has a skip path (M6: controls never skip)")   # (audio_levels) is data
            if "/home/" in text or "Path.home(" in text or "expanduser(" in text:
                probs.append(f"{r['id']}: control {node} reads a home folder (M6: synthesized media only)")
    return probs


def skip_line_count(tests_dir: Path) -> int:
    return sum(SKIP_MARK in ln for p in sorted(tests_dir.glob("test_*.py"))
               for ln in p.read_text(encoding="utf-8").splitlines())


def skip_baseline(path: Path) -> int:
    for ln in path.read_text(encoding="utf-8").splitlines():
        if ln.strip() and not ln.lstrip().startswith("#"):
            return int(ln.strip())
    raise ValueError(f"{path}: no number")


def skip_ratchet_problems(tests_dir: Path = SKILL_ROOT / "tests", baseline: Path | None = None) -> list[str]:
    n, base = skip_line_count(tests_dir), skip_baseline(baseline or tests_dir / "skip_baseline.txt")
    return [f"{n} lines with a literal {SKIP_MARK} in tests/test_*.py > baseline {base} (M6: the count may only go down)"] \
        if n > base else []


# ----------------------------------------------------------------------------- M7
def _module_consts(path: Path) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            if isinstance(node.value, (ast.Constant, ast.Tuple, ast.List, ast.Dict, ast.Set, ast.UnaryOp)):
                out[node.targets[0].id] = ast.literal_eval(node.value)     # a Path expression etc. is not a runner constant
    return out


MASKS = (re.compile(r"\|\|"), re.compile(r"\bexit\s+0\b"), re.compile(r"\bset\s+\+[a-z]*e"), re.compile(r";\s*(?:true|:)\b"),
         re.compile(r"\btrap\b"), re.compile(r"&&\s*(?:true|:|exit\s+0)\b"), re.compile(r"\|\s*(?:tee|cat|grep|head|tail|sed|awk|true)\b"))
# the interpreter word is a shell variable or a python path, never `echo` / `printf` / `true` / `cat` (breach 4: `exec echo run_all.py`)
RUN_ALL_OK = re.compile(r"^(?:exec\s+)?(?:\$\{?[A-Za-z_][A-Za-z0-9_]*\}?|\S*/)?(?:\$\{?[A-Za-z_][A-Za-z0-9_]*\}?|python3?(?:\.\d+)?)"
                        r"\s+\S*run_all\.py(?:\s+(?:--fast|--release|--timeout\s+\S+|--m1-timeout\s+\S+))*(?:\s+</dev/null)?$")
HOOK_PROBE = "import numpy, cv2"


def hook_python_problems(label: str, text: str) -> list[str]:
    """Breach 4: the hook's run_all.py call runs through a variable interpreter (`exec "$PY" .../run_all.py --fast`) and the hook
    first proves that interpreter is a real Python with numpy and cv2: `if [ "$("$PY" -c 'import numpy, cv2; print("...")')" !=
    "..." ]; then ... exit 1; fi`. An override such as FILMCRAFT_VENV_PYTHON=/bin/true then fails the push instead of skipping
    every test (tests/test_runner_guards.py runs the hook to prove it)."""
    cmds = [c for _, c in _joined_code(text)]
    call = [c for c in cmds if "run_all.py" in c and not re.match(r"(?:echo|printf)\b", c)]
    if not call:
        return [f"{label}: no run_all.py call"]
    m = re.match(r"^(?:exec\s+)?\$\{?([A-Za-z_][A-Za-z0-9_]*)\}?\s", re.sub(r'"', "", call[-1]))
    if not m:
        return [f"{label}: the run_all.py call `{call[-1][:70]}` must run through the probed interpreter variable (`exec \"$PY\" ...`)"]
    var = m.group(1)
    probe = [c for c in cmds if re.search(rf'\$\(\s*"?\$\{{?{var}\}}?"?\s+-c\s', c) and HOOK_PROBE in c and "!=" in c]
    if not probe or not any(re.match(r"exit\s+[1-9]", c) for c in cmds):
        return [f"{label}: ${var} is never probed (`if [ \"$(\"${var}\" -c '{HOOK_PROBE}; print(...)')\" != ... ]; then ... exit 1; fi`): "
                "an override such as FILMCRAFT_VENV_PYTHON=/bin/true would skip every test"]
    return []


def _joined_code(text: str) -> list[tuple[int, str]]:
    """[(first line no, command)] of the code lines, with backslash continuations joined."""
    out, buf, start = [], "", 0
    for n, ln in enumerate(text.splitlines(), 1):
        if not buf and ln.lstrip().startswith("#"):
            continue
        start = start or n
        if ln.rstrip().endswith("\\"):
            buf += ln.rstrip()[:-1] + " "
            continue
        out.append((start, (buf + ln).strip()))
        buf, start = "", 0
    return out


def masked_exit_problems(label: str, text: str, whole_file: bool) -> list[str]:
    """M7: nothing may swallow the exit code of `run_all.py`. In a hook (whole_file) no line may carry `|| ...`, `exit 0`, `set +e`,
    `; true`, `trap` or a pipe; in install.sh the run_all command itself, and every line after it, may not, and its command must be
    exactly `[exec] PY .../run_all.py [--fast|--release|--timeout N] [</dev/null]`; `set +e` is banned everywhere."""
    probs: list[str] = []
    cmds = _joined_code(text)
    call = [i for i, (_, c) in enumerate(cmds) if "run_all.py" in c and not re.match(r"(?:echo|printf)\b", c)]
    for i, (n, c) in enumerate(cmds):
        scoped = whole_file or (call and i >= call[0])
        if re.search(r"\bset\s+\+[a-z]*e", c) or (scoped and any(m.search(c) for m in MASKS)):
            probs.append(f"{label}:{n}: `{c[:70]}` can mask the exit code of run_all.py (M7: a failing suite must fail the {label})")
    for i in call:
        n, c = cmds[i]
        if not RUN_ALL_OK.match(re.sub(r'"', "", c)) and not any(f"{label}:{n}:" in p for p in probs):
            probs.append(f"{label}:{n}: the run_all.py call `{c[:70]}` is not a bare `[exec] PY run_all.py [--fast|--release] [</dev/null]`")
    if not whole_file and not re.search(r"^\s*set\s+-[a-z]*e", text, re.M):
        probs.append(f"{label}: no `set -e` (a failing run_all.py would not stop it)")
    if whole_file and cmds and "run_all.py" not in cmds[-1][1]:
        probs.append(f"{label}: run_all.py must be the last command (anything after it can replace its exit code)")
    return probs


def runner_problems(root: Path = SKILL_ROOT) -> list[str]:
    probs = []
    ra = root / "tests" / "run_all.py"
    if not ra.is_file():
        return ["tests/run_all.py is missing"]
    c = _module_consts(ra)
    if c.get("FIRST") != "test_rules_ledger.py":
        probs.append(f"tests/run_all.py FIRST is {c.get('FIRST')!r}, must be 'test_rules_ledger.py'")
    slow = set(c.get("RELEASE_ONLY", ()))
    probs += [f"tests/run_all.py: {s} must run in --fast (it is listed in RELEASE_ONLY)" for s in FAST_SUITES if s in slow]
    probs += [f"tests/{s} is missing (run_all --fast must include it)" for s in FAST_SUITES if not (root / "tests" / s).is_file()]
    if not (isinstance(c.get("DEFAULT_TIMEOUT_S"), (int, float)) and c["DEFAULT_TIMEOUT_S"] > 0):
        probs.append("tests/run_all.py DEFAULT_TIMEOUT_S must be a positive number (every file runs with a timeout)")
    hook = root / ".githooks" / "pre-push"
    if not hook.is_file():
        probs.append(".githooks/pre-push is missing")
    else:
        if not os.access(hook, os.X_OK):
            probs.append(".githooks/pre-push is not executable")
        htext = hook.read_text(encoding="utf-8")
        if not any("run_all.py" in ln and "--fast" in ln for ln in _code_lines(htext)):
            probs.append(".githooks/pre-push does not call tests/run_all.py --fast")
        else:
            probs += masked_exit_problems(".githooks/pre-push", htext, True)
            probs += hook_python_problems(".githooks/pre-push", htext)
    for extra in sorted((root / ".githooks").glob("*")) if (root / ".githooks").is_dir() else []:
        if extra.name != "pre-push" and extra.is_file() and "run_all.py" in extra.read_text(encoding="utf-8"):
            probs += masked_exit_problems(f".githooks/{extra.name}", extra.read_text(encoding="utf-8"), True)
    inst = root / "install.sh"
    lines = _code_lines(inst.read_text(encoding="utf-8")) if inst.is_file() else []
    if not any("core.hooksPath" in ln for ln in lines):
        probs.append("install.sh does not set git core.hooksPath")
    if not any("run_all.py" in ln for ln in lines):
        probs.append("install.sh does not run tests/run_all.py")
    if inst.is_file() and any("run_all.py" in ln for ln in lines):
        probs += masked_exit_problems("install.sh", inst.read_text(encoding="utf-8"), False)
    probs += [f"install.sh hand-lists tests ({ln.strip()[:80]}); use tests/run_all.py" for ln in lines if "tests/test_" in ln]
    return probs


# ----------------------------------------------------------------------------- M1
def _control_exists(node: str) -> bool:
    path, sep, name = node.partition("::")
    p = Path(path) if Path(path).is_absolute() else SKILL_ROOT / path
    if not sep or not p.is_file():
        return False
    return any(isinstance(n, ast.FunctionDef) and n.name == name for n in ast.parse(p.read_text(encoding="utf-8")).body)


def m1_problems(doc: dict, harness: Any, run_controls: bool = True, run_log: dict | None = None) -> list[str]:
    """M1 on a ledger document. `harness` is tests/_harness.py (resolve_symbol, run, run_disabled).

    run_controls=False: the static half only (symbols importable and callable, mirrors equal, every control is a defined test
    function). run_log={node: status} (tests/run_all.py final phase): every control must be PASS in that run log (no re-run),
    then every negative control is re-run with the rule's enforced_by symbols disabled and must FAIL. Otherwise every control is
    run here first."""
    probs: list[str] = []
    for r in doc["rules"]:
        rid = r["id"]
        for k in ("enforced_by", "negative_controls", "positive_controls"):
            if not r[k]:
                probs.append(f"{rid}: no {k.replace('_', ' ').rstrip('s')}")
        if not r.get("applies_to") or not r.get("owner_group"):
            probs.append(f"{rid}: applies_to / owner_group not set")
        py_syms = [s for s in r["enforced_by"] if s.partition("::")[0].endswith(".py")]
        unresolved = False
        for s in r["enforced_by"]:
            if s not in py_syms:
                path = s.partition("::")[0]
                if not (SKILL_ROOT / path).is_file():
                    probs.append(f"{rid}: enforced_by {s}: {path} does not exist")
                continue
            try:
                owner, name = harness.resolve_symbol(s)
                if not callable(getattr(owner, name)):
                    probs.append(f"{rid}: enforced_by {s} is not callable")
            except Exception as exc:  # noqa: BLE001 - recorded as an M1 problem
                unresolved = True
                probs.append(f"{rid}: enforced_by {s} not importable: {exc!r}"[:240])
        for th in r["thresholds"]:
            try:
                got = mirror_value(th["mirror"])
            except Exception as exc:  # noqa: BLE001 - recorded as an M1 problem
                probs.append(f"{rid}: threshold {th['name']} mirror {th['mirror']} unresolved ({type(exc).__name__})")
                continue
            if _norm(got) != _norm(th["value"]):
                probs.append(f"{rid}: threshold {th['name']} = {th['value']!r} but mirror {th['mirror']} = {got!r}")
        if not run_controls:
            probs += [f"{rid}: control {node} is not a test function" for node in r["positive_controls"] + r["negative_controls"]
                      if not _control_exists(node)]
            continue
        for node in r["positive_controls"] + r["negative_controls"]:
            status = (run_log.get(node, "absent from the run log") if run_log is not None else harness.run(node)["status"])
            if status != "PASS":
                probs.append(f"{rid}: control {node} is {status}")
        for node in r["negative_controls"] if not unresolved else []:     # an unresolvable symbol is already reported
            if py_syms and harness.run_disabled(node, py_syms)["status"] != "FAIL":
                probs.append(f"{rid}: negative control {node} still passes with {py_syms} disabled (cannot fail)")
            if not py_syms:
                probs.append(f"{rid}: negative control {node} cannot be proven to fail (no Python enforced_by symbol)")
    return probs
