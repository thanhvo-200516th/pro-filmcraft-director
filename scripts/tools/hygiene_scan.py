#!/usr/bin/env python3
"""R6.hygiene_ratchet scanner (SPEC 1.0): per-file hygiene counts in scripts/**/*.py (vendor included) and scripts/**/*.mjs
may only go down against tests/hygiene_baseline.json, and are 0 for any file added or changed after the baseline commit.

Counted (alias-aware AST: `import subprocess as sp`, `from subprocess import run as r`, `from os import system`):
  subprocess_no_timeout   subprocess run / call / check_call / check_output and any .communicate() without timeout=
  text_no_encoding        subprocess call with text=True / universal_newlines=True without both encoding= and errors=
  except_pass             an except handler whose whole body is `pass` (or `...`)
  open_no_encoding        builtin open() / io.open() in text mode (no 'b' in a literal mode, or a non-literal mode) without encoding=
  os_shell                os.system / os.popen (also through `f = os.system`, `getattr(os, ...)`)
  subprocess (aliases)    `run = subprocess.run; run(...)`, `getattr(subprocess, "run")(...)`, `p = Popen(...); p.wait()` without timeout=
  RATCHET_ONLY categories (baseline-limited per file, 0 in a file added after the baseline):
  except_swallow          an except handler whose whole body is continue / break / return [None] / a bare None
  path_text_no_encoding   Path.read_text() / write_text() / .open() in text mode without encoding= (Path typed by assignment / annotation)
  os_exec                 os.spawn* / os.exec* / os.posix_spawn*
  node_sync_no_timeout    .mjs execSync / spawnSync / execFileSync call without a timeout
  dynamic_import          constructs that hide which module is called, banned outright in scripts: `from <subprocess|os|io|pathlib|
                          builtins|importlib> import *`, any `__import__(...)`, `importlib.import_module("subprocess" / "os" / ...)`
                          and `importlib.import_module(<non-literal>).attr` (they are also resolved when the argument is a literal, so
                          the calls behind them are still counted). Loading a plugin into a variable stays allowed.
  containers              `T = {"r": subprocess.run}; T["r"](...)`, `T.get("r")(...)`, `T[k](...)`, attribute-held `self.p = Popen(...);
                          self.p.wait()` and attribute-held paths are followed like plain aliases
  parse_error             the file does not parse

`ratchet_violations()` is the enforcement function (tests/test_hygiene_ratchet.py); `write_baseline(COMMIT)` rebuilds the
baseline from the git blobs of COMMIT (`python3 tests/test_hygiene_ratchet.py --write-baseline COMMIT`).
"""

from __future__ import annotations

import ast
import builtins
import datetime as _dt
import hashlib
import json
import io
import os
import pathlib
import re
import subprocess
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
BASELINE = SKILL_ROOT / "tests" / "hygiene_baseline.json"
CATEGORIES = ("subprocess_no_timeout", "text_no_encoding", "except_pass", "open_no_encoding", "os_shell",
              "node_sync_no_timeout", "parse_error", "dynamic_import", "except_swallow", "path_text_no_encoding", "os_exec")
# Categories added after the baseline (the stricter R6 scan): per-file counts may only go down against the baseline, which holds
# their count at the baseline commit; a file that did not exist then is 0. The older categories are 0 in every changed file.
RATCHET_ONLY = frozenset({"except_swallow", "path_text_no_encoding", "os_exec"})
SUBPROC_TIMEOUT_FNS = {"run", "call", "check_call", "check_output"}
SUBPROC_TEXT_FNS = SUBPROC_TIMEOUT_FNS | {"Popen"}
GIT_TIMEOUT_S = 60


# ----------------------------------------------------------------------------- scanners
MODULES = ("subprocess", "os", "io", "pathlib", "builtins", "importlib")
_STAR = {"importlib": {}, "subprocess": vars(subprocess), "os": vars(os), "io": vars(io), "pathlib": vars(pathlib), "builtins": vars(builtins)}
IMPORTERS = ("builtins.__import__", "importlib.import_module", "importlib.__import__")
PATH_FNS = {"read_text", "write_text"}
PATH_ATTRS = {"parent", "with_suffix", "with_name", "resolve", "absolute", "expanduser", "joinpath", "relative_to"}
OS_SHELL = re.compile(r"^os\.(system|popen)$")
OS_EXEC = re.compile(r"^os\.(spawn\w+|exec\w+|posix_spawn\w*)$")
SWALLOW = (ast.Continue, ast.Break)


def _key(node: ast.AST) -> str | None:
    """A name or attribute chain (`p`, `self.p`) as a dictionary key, else None."""
    return ast.unparse(node) if isinstance(node, (ast.Name, ast.Attribute)) else None


def _origin(func: ast.AST, names: dict[str, str]) -> str | None:
    """Dotted origin of a callee: `r` / `sp.run` / `getattr(subprocess, "run")` / `run` (run = subprocess.run) /
    `__import__("subprocess").run` / `importlib.import_module("os").system` / `T["r"]` (T = {"r": subprocess.run})."""
    if isinstance(func, ast.Name):
        return names.get(func.id, {"open": "builtins.open", "__import__": "builtins.__import__"}.get(func.id))
    if isinstance(func, ast.Attribute):
        base = _origin(func.value, names)
        return f"{base}.{func.attr}" if base else None
    if isinstance(func, ast.Subscript) and isinstance(func.value, ast.Name):
        sl = func.slice
        hit = names.get(f"{func.value.id}[{sl.value!r}]") if isinstance(sl, ast.Constant) else None
        if hit:
            return hit
        held = names.get(f"{func.value.id}[*]")
        return f"{held.rsplit('.', 1)[0]}.<dynamic>" if held else None
    if isinstance(func, ast.Call) and isinstance(func.func, ast.Attribute) and func.func.attr == "get" and isinstance(
            func.func.value, ast.Name) and func.args and isinstance(func.args[0], ast.Constant):
        return names.get(f"{func.func.value.id}[{func.args[0].value!r}]")
    if isinstance(func, ast.Call) and _origin(func.func, names) in IMPORTERS:
        arg = func.args[0] if func.args else None
        mod = arg.value.split(".")[0] if isinstance(arg, ast.Constant) and isinstance(arg.value, str) else None
        return mod if mod in MODULES else None
    if isinstance(func, ast.Call) and isinstance(func.func, ast.Name) and func.func.id == "getattr" and len(func.args) >= 2:
        base = _origin(func.args[0], names)
        lit = func.args[1]
        if base and isinstance(lit, ast.Constant) and isinstance(lit.value, str):
            return f"{base}.{lit.value}"
        if base:
            return f"{base}.<dynamic>"
    return None


def _aliases(tree: ast.AST) -> dict[str, str]:
    """local name -> dotted origin ('subprocess', 'subprocess.run', 'os.system', 'pathlib.Path'), following imports, `as`
    renames and `x = subprocess.run` / `x = getattr(subprocess, "run")` assignments (to a fixpoint)."""
    names: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name in MODULES:
                    names[a.asname or a.name] = a.name
        elif isinstance(node, ast.ImportFrom) and node.module in MODULES:
            for a in node.names:
                if a.name == "*":
                    names.update({n: f"{node.module}.{n}" for n in _STAR[node.module] if not n.startswith("_")})
                else:
                    names[a.asname or a.name] = f"{node.module}.{a.name}"
    for _ in range(4):
        grew = False
        for node in ast.walk(tree):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) and node.value else []
            value = getattr(node, "value", None)
            if value is None:
                continue
            org = _origin(value, names)
            if org:
                for t in targets:
                    if isinstance(t, ast.Name) and names.get(t.id) != org:
                        names[t.id] = org
                        grew = True
            for t in targets:                # containers that hold a callable: T = {"r": subprocess.run}, T["r"] = ..., L = [run]
                if isinstance(t, ast.Name):
                    held = (list(zip([k.value if isinstance(k, ast.Constant) else None for k in value.keys], value.values))
                            if isinstance(value, ast.Dict) else list(enumerate(value.elts))
                            if isinstance(value, (ast.List, ast.Tuple, ast.Set)) else [])
                    pairs = [(f"{t.id}[{k!r}]", v) for k, v in held if k is not None] + [(f"{t.id}[*]", v) for _, v in held]
                elif isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name) and isinstance(t.slice, ast.Constant):
                    pairs = [(f"{t.value.id}[{t.slice.value!r}]", value), (f"{t.value.id}[*]", value)]
                else:
                    pairs = []
                for key, v in pairs:
                    o = _origin(v, names)
                    if o and names.get(key) != o:
                        names[key] = o
                        grew = True
        if not grew:
            break
    return names


def _kw(call: ast.Call, name: str) -> ast.keyword | None:
    return next((k for k in call.keywords if k.arg == name), None)


def _true(k: ast.keyword | None) -> bool:
    return k is not None and not (isinstance(k.value, ast.Constant) and not k.value.value)


def _is_path(node: ast.AST, names: dict[str, str], pathvars: set[str]) -> bool:
    if isinstance(node, ast.Name):
        return node.id in pathvars
    if isinstance(node, ast.Attribute) and _key(node) in pathvars:
        return True                                  # self.out = Path(...); self.out.open("w")
    if isinstance(node, ast.Call):
        org = _origin(node.func, names)
        if org in ("pathlib.Path", "pathlib.PurePath"):
            return True
        return isinstance(node.func, ast.Attribute) and node.func.attr in PATH_ATTRS and _is_path(node.func.value, names, pathvars)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        return _is_path(node.left, names, pathvars)
    if isinstance(node, ast.Attribute):
        return node.attr in PATH_ATTRS and _is_path(node.value, names, pathvars)
    return False


def _path_vars(tree: ast.AST, names: dict[str, str]) -> set[str]:
    out: set[str] = set()
    for node in ast.walk(tree):          # parameters annotated Path / pathlib.Path
        if isinstance(node, ast.arg) and node.annotation is not None and "Path" in ast.unparse(node.annotation):
            out.add(node.arg)
    for _ in range(4):
        n0 = len(out)
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and _is_path(node.value, names, out):
                out |= {_key(t) for t in node.targets if _key(t)}
            elif isinstance(node, ast.AnnAssign) and _key(node.target) and (
                    "Path" in ast.unparse(node.annotation) or (node.value is not None and _is_path(node.value, names, out))):
                out.add(_key(node.target))
            elif isinstance(node, (ast.For, ast.comprehension)) and isinstance(node.target, ast.Name):
                it = node.iter
                if isinstance(it, ast.Call) and isinstance(it.func, ast.Attribute) and it.func.attr in (
                        "glob", "rglob", "iterdir") and _is_path(it.func.value, names, out):
                    out.add(node.target.id)
        if len(out) == n0:
            break
    return out


def _popen_vars(tree: ast.AST, names: dict[str, str]) -> set[str]:
    """Names and attribute chains (`p`, `self.p`) bound to a subprocess.Popen."""
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and isinstance(node.value, ast.Call) and _origin(
                node.value.func, names) == "subprocess.Popen":
            out |= {_key(t) for t in (node.targets if isinstance(node, ast.Assign) else [node.target]) if _key(t)}
        elif isinstance(node, ast.withitem) and isinstance(node.context_expr, ast.Call) and node.optional_vars is not None and (
                _origin(node.context_expr.func, names) == "subprocess.Popen") and _key(node.optional_vars):
            out.add(_key(node.optional_vars))
    return out


def _hidden_module(call: ast.Call) -> bool:
    """`importlib.import_module("subprocess")`: the literal names one of the modules this scan watches."""
    arg = call.args[0] if call.args else None
    return isinstance(arg, ast.Constant) and isinstance(arg.value, str) and arg.value.split(".")[0] in MODULES


def _swallows(body: list[ast.stmt]) -> bool:
    """An except body that only discards the error: pass / ... / continue / break / return [None] / a bare None."""
    if len(body) != 1:
        return False
    s = body[0]
    if isinstance(s, SWALLOW):
        return True
    if isinstance(s, ast.Return):
        return s.value is None or (isinstance(s.value, ast.Constant) and s.value.value is None)
    return isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant) and (s.value.value is None or s.value.value is Ellipsis)


def _text_mode(call: ast.Call, mode_pos: int) -> bool:
    m = call.args[mode_pos] if len(call.args) > mode_pos else (_kw(call, "mode").value if _kw(call, "mode") else None)
    return not (isinstance(m, ast.Constant) and isinstance(m.value, str) and "b" in m.value)


def scan_py(src: str) -> dict[str, int]:
    counts = dict.fromkeys(CATEGORIES, 0)
    try:
        tree = ast.parse(src)
    except (SyntaxError, ValueError):
        counts["parse_error"] = 1
        return counts
    names = _aliases(tree)
    pathvars = _path_vars(tree, names)
    popens = _popen_vars(tree, names)
    chained = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Call)}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module in MODULES and any(a.name == "*" for a in node.names):
            counts["dynamic_import"] += 1
        if isinstance(node, ast.ExceptHandler):
            b = node.body
            if len(b) == 1 and (isinstance(b[0], ast.Pass) or (isinstance(b[0], ast.Expr) and isinstance(
                    b[0].value, ast.Constant) and b[0].value.value is Ellipsis)):
                counts["except_pass"] += 1
            elif _swallows(b):
                counts["except_swallow"] += 1
            continue
        if not isinstance(node, ast.Call):
            continue
        org = _origin(node.func, names)
        f = node.func
        if org in IMPORTERS and (org == "builtins.__import__" or _hidden_module(node) or (
                id(node) in chained and not (node.args and isinstance(node.args[0], ast.Constant)))):
            counts["dynamic_import"] += 1
        if isinstance(f, ast.Attribute) and f.attr in ("communicate", "wait") and _kw(node, "timeout") is None and not node.args and (
                f.attr == "communicate" or _key(f.value) in popens
                or (isinstance(f.value, ast.Call) and _origin(f.value.func, names) == "subprocess.Popen")):
            counts["subprocess_no_timeout"] += 1
        if org and org.startswith("subprocess."):
            fn = org.split(".", 1)[1]
            if fn in SUBPROC_TIMEOUT_FNS and _kw(node, "timeout") is None:
                counts["subprocess_no_timeout"] += 1
            if fn == "<dynamic>":
                counts["subprocess_no_timeout"] += 1      # getattr(subprocess, name): which call is unknown, so unprovable
            if fn in SUBPROC_TEXT_FNS and (_true(_kw(node, "text")) or _true(_kw(node, "universal_newlines"))) and (
                    _kw(node, "encoding") is None or _kw(node, "errors") is None):
                counts["text_no_encoding"] += 1
        elif org and OS_SHELL.match(org):
            counts["os_shell"] += 1
        elif org and OS_EXEC.match(org) or org == "os.<dynamic>":
            counts["os_exec"] += 1
        elif org in ("builtins.open", "io.open"):
            if _text_mode(node, 1) and _kw(node, "encoding") is None:
                counts["open_no_encoding"] += 1
        elif isinstance(f, ast.Attribute) and f.attr in PATH_FNS and _kw(node, "encoding") is None and not (
                f.attr == "read_text" and len(node.args) > 0 or f.attr == "write_text" and len(node.args) > 1):
            counts["path_text_no_encoding"] += 1          # Path.read_text() / write_text(): text mode, locale encoding
        elif isinstance(f, ast.Attribute) and f.attr == "open" and _is_path(f.value, names, pathvars) and _text_mode(
                node, 0) and _kw(node, "encoding") is None and len(node.args) < 3:
            counts["path_text_no_encoding"] += 1          # Path.open("w") / Path.open()
    return counts


_NODE_SYNC = re.compile(r"\b(execSync|spawnSync|execFileSync)\s*\(")


def scan_mjs(src: str) -> dict[str, int]:
    counts = dict.fromkeys(CATEGORIES, 0)
    for m in _NODE_SYNC.finditer(src):
        if src[max(0, m.start() - 9):m.start()].rstrip().endswith("function"):
            continue                       # a declaration, not a call
        depth, i = 0, m.end() - 1
        while i < len(src):
            depth += {"(": 1, ")": -1}.get(src[i], 0)
            if depth == 0:
                break
            i += 1
        if "timeout" not in src[m.end():i]:
            counts["node_sync_no_timeout"] += 1
    return counts


def scan(rel: str, src: str) -> dict[str, int]:
    return scan_py(src) if rel.endswith(".py") else scan_mjs(src)


def _nonzero(c: dict[str, int]) -> dict[str, int]:
    return {k: v for k, v in c.items() if v}


# ----------------------------------------------------------------------------- git
def _git(*args: str) -> str | None:
    """stdout of a git call, None when git is missing, times out or fails."""
    out: str | None = None
    try:
        r = subprocess.run(["git", *args], cwd=SKILL_ROOT, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=GIT_TIMEOUT_S, check=False)
        out = r.stdout if r.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        out = None
    return out


def _in_scope(rel: str) -> bool:
    return rel.startswith("scripts/") and rel.endswith((".py", ".mjs"))


def current_files() -> list[str]:
    return sorted(p.relative_to(SKILL_ROOT).as_posix() for p in (SKILL_ROOT / "scripts").rglob("*")
                  if p.is_file() and p.suffix in (".py", ".mjs") and "__pycache__" not in p.parts)


def changed_since(commit: str) -> set[str] | None:
    """Files changed (tracked diff vs the working tree) or added (untracked) since `commit`; None without git."""
    diff = _git("diff", "--name-only", commit, "--", "scripts")
    new = _git("ls-files", "--others", "--exclude-standard", "--", "scripts")
    if diff is None or new is None:
        return None
    return {ln.strip() for ln in (diff + new).splitlines() if _in_scope(ln.strip())}


def write_baseline(commit: str, soft_from_tree: bool = False) -> dict:
    """Baseline from the git blobs of `commit`. soft_from_tree=True takes the RATCHET_ONLY categories from the working tree
    instead (used once, when a category is introduced after the baseline commit)."""
    sha = (_git("rev-parse", commit) or "").strip()
    listing = _git("ls-tree", "-r", "--name-only", sha, "--", "scripts")
    if not sha or listing is None:
        raise SystemExit(f"git cannot resolve {commit}")
    files: dict[str, dict[str, int]] = {}
    scanned = 0
    for rel in sorted(x for x in listing.splitlines() if _in_scope(x)):
        r = subprocess.run(["git", "show", f"{sha}:{rel}"], cwd=SKILL_ROOT, capture_output=True, timeout=GIT_TIMEOUT_S,
                           check=True)
        scanned += 1
        c = _nonzero(scan(rel, r.stdout.decode("utf-8", errors="replace")))
        if c:
            files[rel] = c
    if soft_from_tree:
        for rel in current_files():
            now = _nonzero(scan(rel, (SKILL_ROOT / rel).read_text(encoding="utf-8")))
            merged = {k: v for k, v in files.get(rel, {}).items() if k not in RATCHET_ONLY}
            merged.update({k: v for k, v in now.items() if k in RATCHET_ONLY})
            if merged:
                files[rel] = merged
            else:
                files.pop(rel, None)
    doc = {"_doc": "R6 hygiene ratchet baseline (tests/test_hygiene_ratchet.py). Per-file counts may only go down; any file "
                   "added or changed after baseline_commit must be 0, except the RATCHET_ONLY categories "
                   f"({', '.join(sorted(RATCHET_ONLY))}), which are limited to the counts recorded here (for the existing "
                   "files: the working tree when the stricter scan was introduced) and are 0 in a file added later. Files not "
                   "listed had 0.",
           "baseline_commit": sha, "generated": _dt.date.today().isoformat(), "files_scanned": scanned,
           "categories": list(CATEGORIES), "allowlist_sha256": {}, "files": files,
           "totals": {k: sum(c.get(k, 0) for c in files.values()) for k in CATEGORIES}}
    BASELINE.write_text(json.dumps(doc, indent=1, sort_keys=False) + "\n", encoding="utf-8")
    return doc


# ----------------------------------------------------------------------------- ratchet
def ratchet_violations(baseline: dict, root: Path = SKILL_ROOT, files: list[str] | None = None,
                       changed: set[str] | None = None) -> list[str]:
    bad: list[str] = []
    allow = baseline.get("allowlist_sha256", {})
    for rel in files if files is not None else current_files():
        src_b = (root / rel).read_bytes()
        if allow.get(rel) == hashlib.sha256(src_b).hexdigest():
            continue
        now = _nonzero(scan(rel, src_b.decode("utf-8", errors="replace")))
        base = baseline["files"].get(rel, {})
        must_be_zero = changed is not None and rel in changed
        for k, v in now.items():
            limit = 0 if must_be_zero and k not in RATCHET_ONLY else base.get(k, 0)
            if v > limit:
                why = "changed / added since the baseline: must be 0" if must_be_zero else f"baseline {base.get(k, 0)}"
                bad.append(f"{rel}: {k} = {v} ({why})")
    return bad
