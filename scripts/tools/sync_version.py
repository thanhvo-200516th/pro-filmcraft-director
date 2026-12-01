#!/usr/bin/env python3
"""One version source (SPEC 1.6, rule R7b): the SKILL.md frontmatter key `metadata.version`.

Every one of these must equal it (ast / text only, nothing is imported):
  const        module-level VERSION / ENGINE_VERSION / COMPILER_VERSION / __version__ string in scripts/** (vendor excluded)
  banner       every vX.Y[.Z] in an argparse description (ArgumentParser(...) / add_parser(...)) in scripts/** (vendor excluded)
  skill_h1     every vX.Y.Z in the SKILL.md H1
  skill_desc   the `Pro FilmCraft Director vX.Y.Z` banner in the SKILL.md description
  readme_h1    every vX.Y.Z in the README.md H1
  preset       presets/studio_scene_recipe.json "version"
  requirements every vX.Y.Z on requirements.txt line 1
  install      install.sh hardcodes no vX.Y.Z and reads the version from SKILL.md at runtime
Exceptions: only the (path, symbol, value) entries of the ledger's `version_historical` list (a pinned value; a historical
constant that changes is still a mismatch).

CLI: `sync_version.py --check` (exit 1 on any mismatch) | `--write [--version X.Y.Z]` (sets metadata.version first when
--version is given, then rewrites every mismatching literal in place; install.sh is never rewritten).
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
import sys
from pathlib import Path

_TOOLS = Path(__file__).resolve().parent
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

from gate_api import EXIT_INPUT, EXIT_OK, EXIT_REJECTED, InputError  # noqa: E402
from skill_structure import read_frontmatter  # noqa: E402

SKILL_ROOT = _TOOLS.parent.parent
GIT_TIMEOUT_S = 60
VERSION_NAMES = ("VERSION", "ENGINE_VERSION", "COMPILER_VERSION", "__version__")
DATA_VERSION = re.compile(r"SCHEMA|PACK|FORMAT|PROTOCOL|API|MODEL|CACHE|LEDGER|MANIFEST|SPEC|DATA|FIXTURE", re.I)
DEPENDENCY_FLOOR = re.compile(r"MIN|MAX|REQUIRE|FLOOR|CEIL", re.I)      # tuple-valued only: (0, 13, 0) is a tool floor
SEMVER_LIKE = re.compile(r"^v?\d+\.\d+(?:\.\d+)?$")
BANNER_KWARGS = ("description", "epilog", "usage", "prog", "version")    # ArgumentParser / add_parser / add_argument(action="version")
BANNER_ATTRS = ("description", "epilog", "usage", "prog")                # ap.description = ... / ap.epilog = ...
PINS = "presets/version_pins.json"
# The only pins allowed to differ from metadata.version (path, symbol, value). Shrinks only: a new pin in presets/version_pins.json
# whose value is not the skill version is rejected unless it is added here, in code, in the same reviewed change.
FROZEN_PINS = frozenset({
    ("scripts/tools/look_s_render.py", "epilog", "10.0.2"),
    ("scripts/web_cinema_plate_engine.mjs", "header", "7.9.1"),
})
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
_V_ANY = re.compile(r"\bv(\d+\.\d+(?:\.\d+)?)\b")
_V3 = re.compile(r"\bv(\d+\.\d+\.\d+)\b")
_DESC_BANNER = re.compile(r"Pro FilmCraft Director v(\d+\.\d+(?:\.\d+)?)")
INSTALL_RUNTIME = re.compile(r"^\s*PFD_VERSION=.*SKILL\.md", re.M)
PRESET = "presets/studio_scene_recipe.json"


def skill_version(root: Path = SKILL_ROOT) -> str:
    fm = read_frontmatter((root / "SKILL.md").read_text(encoding="utf-8"))
    meta = fm.get("metadata")
    ver = meta.get("version") if isinstance(meta, dict) else None
    if not isinstance(ver, str) or not SEMVER.match(ver):
        raise InputError(f"SKILL.md frontmatter metadata.version must be X.Y.Z, got {ver!r}")
    return ver


def _py_files(root: Path) -> list[Path]:
    return sorted(p for p in (root / "scripts").rglob("*.py") if "vendor" not in p.relative_to(root).parts
                  and "__pycache__" not in p.parts)


def _is_version_name(name: str) -> bool:
    """The skill version constants: VERSION, ENGINE_VERSION, GATE_VERSION, __version__ ... at ANY depth, but not data / schema
    versions (SCHEMA_VERSION, SFX_PACK_VERSION): those version a file format, not this skill."""
    low = name.lower()
    return (name in VERSION_NAMES or low.endswith("version")) and not DATA_VERSION.search(name)


def _fold(node: ast.AST) -> tuple[str, str] | None:
    """(text, shape) of a version expression that is constant: a literal, 'a' + 'b', an f-string / '%s' % of constants, a tuple of
    ints or strings ('9', '1', '0') / (9, 1, 0) -> '9.1.0' (shape 'str' / 'tuple_str' / 'tuple_int'). None = not constant."""
    if isinstance(node, ast.Constant):
        return (node.value, "str") if isinstance(node.value, str) else None
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        l, r = _fold(node.left), _fold(node.right)
        return (l[0] + r[0], "str") if l and r else None
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod) and isinstance(node.left, ast.Constant) and isinstance(
            node.left.value, str):
        args = node.right.elts if isinstance(node.right, ast.Tuple) else [node.right]
        folded = [_fold(a) or ((str(a.value), "str") if isinstance(a, ast.Constant) else None) for a in args]
        fmt = node.left.value
        if not all(folded) or re.sub(r"%s", "", fmt).count("%") or fmt.count("%s") != len(folded):
            return None                                   # only plain %s formats of constants are folded
        return fmt % tuple(f[0] for f in folded), "str"
    if isinstance(node, ast.JoinedStr):
        parts = []
        for v in node.values:
            inner = v.value if isinstance(v, ast.FormattedValue) else v
            if not isinstance(inner, ast.Constant) or isinstance(inner.value, bytes):
                return None
            parts.append(str(inner.value))
        return "".join(parts), "str"
    if isinstance(node, ast.Tuple) and node.elts and all(isinstance(e, ast.Constant) and isinstance(e.value, (str, int))
                                                          and not isinstance(e.value, bool) for e in node.elts):
        kinds = {type(e.value) for e in node.elts}
        return (".".join(str(e.value) for e in node.elts), "tuple_int" if kinds == {int} else "tuple_str") if len(kinds) == 1 else None
    return None


def _assign_pairs(node: ast.AST) -> list[tuple[str, ast.AST]]:
    """[(version-like target name, value node)] of an assignment: `A = B = v`, `A, B = v1, v2` (pairwise), `self.version = v`."""
    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
    out: list[tuple[str, ast.AST]] = []
    for t in targets:
        if isinstance(t, (ast.Tuple, ast.List)) and isinstance(node.value, (ast.Tuple, ast.List)) and len(t.elts) == len(node.value.elts):
            pairs = list(zip(t.elts, node.value.elts))
        else:
            pairs = [(t, node.value)]
        for tgt, val in pairs:
            name = tgt.id if isinstance(tgt, ast.Name) else tgt.attr if isinstance(tgt, ast.Attribute) else ""
            if name:
                out.append((name, val))
    return out


def _str_consts(node: ast.AST):
    for c in ast.walk(node):
        if isinstance(c, ast.Constant) and isinstance(c.value, str):
            yield c


def _banner_items(rel: str, expr: ast.AST, symbol: str) -> list[dict]:
    """Version tokens in every string literal under `expr` (description: vX.Y[.Z]; epilog / usage / prog / version: vX.Y.Z)."""
    rx = _V_ANY if symbol == "description" else _V3
    out = []
    for c in _str_consts(expr):
        for m in rx.finditer(c.value):
            multi = c.lineno != c.end_lineno
            out.append({"path": rel, "line": c.lineno, "end_line": c.end_lineno, "col": -1 if multi else c.col_offset,
                        "end_col": -1 if multi else c.end_col_offset, "kind": "banner", "symbol": symbol, "found": m.group(1),
                        "prefix": "v", "rx": "any" if rx is _V_ANY else "v3"})
    return out


def _docstring_nodes(tree: ast.AST) -> set[int]:
    ids = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.body and isinstance(
                n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant) and isinstance(n.body[0].value.value, str):
            ids.add(id(n.body[0].value))
    return ids


def scan_py(rel: str, src: str) -> list[dict]:
    """[{path, line, col, end_col, kind, symbol, found}] version literals of one source file (positions of the literal).
    Found at any depth: version-named assignments (VERSION, GATE_VERSION, self.version ...), and every vX.Y.Z in ArgumentParser / add_parser description, epilog, usage, prog (also `ap.epilog = ...`)."""
    try:
        tree = ast.parse(src)
    except SyntaxError as exc:
        raise InputError(f"{rel}: does not parse: {exc}") from exc
    out: list[dict] = []

    def const(sym: str, v: ast.AST, text: str, shape: str = "str") -> None:
        """One version literal at the span of `v` (a folded expression is rewritten as a whole)."""
        out.append({"path": rel, "line": v.lineno, "end_line": v.end_lineno, "col": v.col_offset, "end_col": v.end_col_offset,
                    "kind": "const", "symbol": sym, "found": text[1:] if text.startswith("v") and SEMVER_LIKE.match(text) else text,
                    "prefix": "v" if text.startswith("v") and SEMVER_LIKE.match(text) else "", "shape": shape})

    for node in ast.walk(tree):
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)) and getattr(node, "value", None) is not None:
            for name, value in _assign_pairs(node):
                if _is_version_name(name):
                    folded = _fold(value)
                    if folded is not None and folded[1] != "str" and DEPENDENCY_FLOOR.search(name):
                        continue                        # FILMCRAFT_MIN_VERSION = (0, 13, 0): a dependency floor, not this skill
                    if folded is not None:
                        const(name, value, folded[0], folded[1])
                    else:                               # not constant: any semver literal inside it still has to be right
                        for c in _str_consts(value):
                            if SEMVER_LIKE.match(c.value):
                                const(name, c, c.value)
            for t in node.targets if isinstance(node, ast.Assign) else [node.target]:
                if isinstance(t, ast.Attribute) and t.attr in BANNER_ATTRS:
                    out += _banner_items(rel, node.value, t.attr)
        elif isinstance(node, ast.Call):
            f = node.func
            name = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else "")
            for k in node.keywords:
                if name in ("ArgumentParser", "add_parser", "add_argument", "add_argument_group") and k.arg in BANNER_KWARGS:
                    out += _banner_items(rel, k.value, "description" if k.arg == "description" else k.arg)
    return out


def _mjs_items(rel: str, text: str) -> list[dict]:
    """The version in the title line of the leading block comment of a .mjs (` * Universal Studio Director v7.9.1 - ...`: the
    first comment line within the first 12 that carries a vX.Y.Z) and every `const X_VERSION = "..."`."""
    out: list[dict] = []
    lines = text.split("\n")
    for n, ln in enumerate(lines[:12], 1):
        if ln.lstrip().startswith(("*", "//", "/*")) and _V3.search(ln):
            out += [{"path": rel, "line": n, "col": -1, "end_col": -1, "kind": "mjs_header", "symbol": "header", "found": m.group(1),
                     "prefix": "v"} for m in _V3.finditer(ln)]
            break
    for n, ln in enumerate(lines, 1):
        m = re.match(r"\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_]\w*)\s*=\s*[\"'](v?\d+\.\d+(?:\.\d+)?)[\"']", ln)
        if m and _is_version_name(m.group(1)):
            out.append({"path": rel, "line": n, "col": -1, "end_col": -1, "kind": "mjs_const", "symbol": m.group(1),
                        "found": m.group(2).lstrip("v"), "prefix": "v" if m.group(2).startswith("v") else ""})
    return out


def _text_items(root: Path) -> list[dict]:
    out: list[dict] = []
    skill = (root / "SKILL.md").read_text(encoding="utf-8")
    h1 = next(((n, ln) for n, ln in enumerate(skill.splitlines(), 1) if ln.startswith("# ")), (0, ""))
    out += [{"path": "SKILL.md", "line": h1[0], "kind": "skill_h1", "symbol": "H1", "found": m.group(1), "prefix": "v"}
            for m in _V3.finditer(h1[1])] or [{"path": "SKILL.md", "line": h1[0], "kind": "skill_h1", "symbol": "H1",
                                               "found": None, "prefix": "v"}]
    desc = read_frontmatter(skill).get("description", "")
    out += [{"path": "SKILL.md", "line": 3, "kind": "skill_desc", "symbol": "description", "found": m.group(1),
             "prefix": "v"} for m in _DESC_BANNER.finditer(desc)] or [
        {"path": "SKILL.md", "line": 3, "kind": "skill_desc", "symbol": "description", "found": None, "prefix": "v"}]
    readme1 = (root / "README.md").read_text(encoding="utf-8").splitlines()[0]
    out += [{"path": "README.md", "line": 1, "kind": "readme_h1", "symbol": "H1", "found": m.group(1), "prefix": "v"}
            for m in _V3.finditer(readme1)] or [{"path": "README.md", "line": 1, "kind": "readme_h1", "symbol": "H1",
                                                 "found": None, "prefix": "v"}]
    req1 = (root / "requirements.txt").read_text(encoding="utf-8").splitlines()[0]
    out += [{"path": "requirements.txt", "line": 1, "kind": "requirements", "symbol": "line1", "found": m.group(1),
             "prefix": "v"} for m in _V3.finditer(req1)] or [
        {"path": "requirements.txt", "line": 1, "kind": "requirements", "symbol": "line1", "found": None, "prefix": "v"}]
    pv = json.loads((root / PRESET).read_text(encoding="utf-8")).get("version")
    out.append({"path": PRESET, "line": 0, "kind": "preset", "symbol": "version", "found": pv, "prefix": ""})
    return out


def _mjs_files(root: Path) -> list[Path]:
    return sorted(p for p in (root / "scripts").rglob("*.mjs") if "vendor" not in p.relative_to(root).parts
                  and "node_modules" not in p.parts)


def items(root: Path = SKILL_ROOT, old: str | None = None) -> list[dict]:
    out: list[dict] = []
    for p in _py_files(root):
        out += scan_py(p.relative_to(root).as_posix(), p.read_text(encoding="utf-8"))
    for p in _mjs_files(root):
        out += _mjs_items(p.relative_to(root).as_posix(), p.read_text(encoding="utf-8"))
    return out + _text_items(root) + stale_items(root, old)


def committed_version(root: Path = SKILL_ROOT) -> str | None:
    """metadata.version of SKILL.md at git HEAD (the version before an uncommitted bump); None without git / outside a repo."""
    out: str | None = None
    try:
        r = subprocess.run(["git", "show", "HEAD:SKILL.md"], cwd=root, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=GIT_TIMEOUT_S, check=False)
        meta = read_frontmatter(r.stdout).get("metadata") if r.returncode == 0 else None
        ver = meta.get("version") if isinstance(meta, dict) else None
        out = ver if isinstance(ver, str) and SEMVER.match(ver) else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        out = None
    return out


def stale_items(root: Path = SKILL_ROOT, old: str | None = None) -> list[dict]:
    """Every literal equal to the OLD version (HEAD metadata.version, or `old`) that is not the current one: any string
    constant that is not a docstring, the first line of a module docstring, and the first 40 lines of a .mjs. Docs and the
    CHANGELOG are exempt; a mention that must stay is pinned in presets/version_pins.json (symbol `<string>` / `<docstring>` /
    `<mjs>`). `--write` rewrites them with the rest."""
    old = old if old is not None else committed_version(root)
    if not old or old == skill_version(root):
        return []
    tok = re.compile(rf"(?<![\d.])v?{re.escape(old)}(?![\d.])")
    out: list[dict] = []

    def add(rel: str, line: int, kind: str, symbol: str, end_line: int | None = None) -> None:
        out.append({"path": rel, "line": line, "end_line": end_line or line, "col": -1, "end_col": -1, "kind": kind,
                    "symbol": symbol, "found": old, "prefix": "v", "stale": True})

    for p in _py_files(root):
        rel = p.relative_to(root).as_posix()
        tree = ast.parse(p.read_text(encoding="utf-8"))
        docs = _docstring_nodes(tree)
        for c in _str_consts(tree):
            if id(c) in docs:
                if c is tree.body[0].value and tok.search(c.value.split("\n", 1)[0]):     # type: ignore[attr-defined]
                    add(rel, c.lineno, "stale_docstring", "<docstring>")
            elif tok.search(c.value):
                add(rel, c.lineno, "stale_string", "<string>", c.end_lineno)
    for p in _mjs_files(root):
        rel = p.relative_to(root).as_posix()
        for n, ln in enumerate(p.read_text(encoding="utf-8").split("\n")[:40], 1):
            if tok.search(ln):
                add(rel, n, "stale_mjs", "<mjs>")
    for rel in ("install.sh",) + tuple(q.relative_to(root).as_posix() for q in sorted((root / "scripts").glob("*.sh"))):
        f = root / rel
        for n, ln in enumerate(f.read_text(encoding="utf-8").split("\n") if f.is_file() else [], 1):
            if tok.search(ln) and not ln.lstrip().startswith("#"):
                add(rel, n, "stale_shell", "<shell>")
    return out


def _historical(ledger: dict | None, root: Path = SKILL_ROOT) -> dict[tuple[str, str], str]:
    if ledger is None:
        import rules_ledger
        ledger = rules_ledger.load()
    hist: dict[tuple[str, str], str] = {}
    for e in ledger.get("version_historical", []):
        if not (isinstance(e, dict) and all(isinstance(e.get(k), str) and e[k] for k in ("path", "symbol", "value", "reason"))):
            raise InputError(f"ledger version_historical entry {e!r} needs path, symbol, value and reason")
        hist[(e["path"], e["symbol"])] = e["value"]
    pins = root / PINS
    for e in json.loads(pins.read_text(encoding="utf-8")).get("pins", []) if pins.is_file() else []:
        if not all(isinstance(e.get(k), str) and e[k] for k in ("path", "symbol", "value", "reason")):
            raise InputError(f"{PINS} entry {e!r} needs path, symbol, value and reason")
        hist[(e["path"], e["symbol"])] = e["value"]
    return hist


def pin_problems(root: Path, want: str, literals: set[tuple[str, str]]) -> list[str]:
    """presets/version_pins.json: a pin must name a literal that exists (items() is derived from the AST, never from this file), and
    a pin whose value is not the skill version must be one of FROZEN_PINS: a new pin cannot excuse a mismatch."""
    pins = root / PINS
    probs: list[str] = []
    for e in json.loads(pins.read_text(encoding="utf-8")).get("pins", []) if pins.is_file() else []:
        key = (e.get("path"), e.get("symbol"))
        if key not in literals:
            probs.append(f"{PINS}: pin {key[0]} {key[1]} names no version literal in the tree (delete it)")
        if e.get("value") != want and (e.get("path"), e.get("symbol"), e.get("value")) not in FROZEN_PINS:
            probs.append(f"{PINS}: new pin {key[0]} {key[1]} = {e.get('value')!r} differs from metadata.version {want}: a pin may only "
                         "excuse a value listed in sync_version.FROZEN_PINS (fix the literal instead)")
    return probs


def problems(root: Path = SKILL_ROOT, ledger: dict | None = None, old: str | None = None) -> list[str]:
    """Every R7b mismatch against metadata.version (empty = in sync). `old`: the previous version whose leftover literals fail
    (default: SKILL.md metadata.version at git HEAD)."""
    want = skill_version(root)
    hist = _historical(ledger, root)
    probs: list[str] = []
    for it in items(root, old):
        pinned = hist.get((it["path"], it["symbol"]))
        if pinned is not None:
            if it["found"] != pinned:
                probs.append(f"{it['path']}:{it['line']}: historical {it['symbol']} is {it['found']!r}, ledger pins {pinned!r}")
            continue
        if it["found"] != want:
            got = "missing" if it["found"] is None else f"{it['prefix']}{it['found']}"
            probs.append(f"{it['path']}:{it['line']}: {it['kind']} {it['symbol']} is {got}, metadata.version is {want}")
    probs += pin_problems(root, want, {(it["path"], it["symbol"]) for it in items(root, old)})
    inst = (root / "install.sh").read_text(encoding="utf-8")
    for n, ln in enumerate(inst.splitlines(), 1):
        if _V3.search(ln):
            probs.append(f"install.sh:{n}: hardcoded version literal (the banner must read SKILL.md metadata.version)")
    if not INSTALL_RUNTIME.search(inst):
        probs.append("install.sh: no `PFD_VERSION=...SKILL.md...` line (the banner must read metadata.version at runtime)")
    return probs


# ----------------------------------------------------------------------------- write
def _set_metadata_version(root: Path, version: str) -> bool:
    p = root / "SKILL.md"
    text = p.read_text(encoding="utf-8")
    new, n = re.subn(r"(?m)^(metadata:\n(?:[ \t]+\S.*\n)*?[ \t]+version:[ \t]*)\"?[^\"\n]*\"?", rf'\g<1>"{version}"', text, count=1)
    if n != 1:
        raise InputError("SKILL.md frontmatter has no `metadata:` / `  version:` lines to rewrite")
    p.write_text(new, encoding="utf-8")
    return new != text


def write(root: Path = SKILL_ROOT, version: str | None = None, ledger: dict | None = None, old: str | None = None) -> list[str]:
    """Rewrite every mismatching literal to metadata.version (after setting it to `version`). Returns changed paths."""
    if version is not None:
        if not SEMVER.match(version):
            raise InputError(f"--version must be X.Y.Z, got {version!r}")
        _set_metadata_version(root, version)
    want = skill_version(root)
    hist = _historical(ledger, root)
    changed: set[str] = set()
    todo: dict[str, list[dict]] = {}
    for it in items(root, old):
        if (it["path"], it["symbol"]) in hist or it["found"] == want:
            continue
        if it["found"] is None:
            raise InputError(f"{it['path']}:{it['line']}: {it['kind']} cannot be rewritten automatically; edit it by hand")
        todo.setdefault(it["path"], []).append(it)
    for rel, its in todo.items():
        p = root / rel
        if rel == PRESET:
            doc = json.loads(p.read_text(encoding="utf-8"))
            text = p.read_text(encoding="utf-8")
            new = re.sub(r'("version"\s*:\s*)"[^"]*"', rf'\g<1>"{want}"', text, count=1)
            if json.loads(new).get("version") != want or json.loads(new) != {**doc, "version": want}:
                raise InputError(f"{rel}: version rewrite changed more than the version key")
            p.write_text(new, encoding="utf-8")
            changed.add(rel)
            continue
        lines = p.read_text(encoding="utf-8").split("\n")
        done: set[tuple[int, int]] = set()
        for it in sorted(its, key=lambda x: (x["line"], x.get("col", 0)), reverse=True):
            i = it["line"] - 1
            ln = lines[i]
            if it.get("stale"):
                old_tok = re.compile(rf"(?<![\d.])(v?){re.escape(it['found'])}(?![\d.])")
                for j in range(i, it.get("end_line", it["line"])):
                    lines[j] = old_tok.sub(lambda m: f"{m.group(1)}{want}", lines[j])
            elif it["kind"] == "banner" and it["col"] == -1:      # a multi-line literal: every vX.Y(.Z) on its lines
                rx = _V_ANY if it.get("rx") == "any" else _V3
                for j in range(i, it["end_line"]):
                    lines[j] = rx.sub(f"v{want}", lines[j])
            elif it["kind"] == "mjs_const":
                lines[i] = re.sub(r"([\"']v?)\d+\.\d+(?:\.\d+)?([\"'])", rf"\g<1>{want}\g<2>", ln, count=1)
            elif it["kind"] in ("const", "banner"):
                if (i, it["col"]) in done:          # several vX.Y in one literal: one rewrite covers them all
                    continue
                done.add((i, it["col"]))
                raw = ln.encode("utf-8")            # ast offsets are UTF-8 byte offsets
                seg = raw[it["col"]:it["end_col"]].decode("utf-8")
                if it["kind"] == "const":
                    q = next((c for c in seg if c in "\"'"), '"')          # keep the file's own quote style
                    parts = want.split(".")
                    seg = (f"{q}{it['prefix']}{want}{q}" if it.get("shape", "str") == "str" else
                           "(" + ", ".join(parts if it["shape"] == "tuple_int" else [f"{q}{x}{q}" for x in parts]) + ")")
                else:
                    seg = _V_ANY.sub(f"v{want}", seg)
                lines[i] = (raw[:it["col"]] + seg.encode("utf-8") + raw[it["end_col"]:]).decode("utf-8")
            elif it["kind"] == "skill_desc":
                lines[i] = _DESC_BANNER.sub(f"Pro FilmCraft Director v{want}", ln)
            else:
                lines[i] = _V3.sub(f"v{want}", ln)
        if rel == "SKILL.md":       # the description is folded: rewrite its banner wherever it sits
            lines = [_DESC_BANNER.sub(f"Pro FilmCraft Director v{want}", x) for x in lines]
        p.write_text("\n".join(lines), encoding="utf-8")
        changed.add(rel)
    return sorted(changed)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="R7b: check / write every version literal against SKILL.md metadata.version.")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", action="store_true", help="exit 1 on any mismatch")
    g.add_argument("--write", action="store_true", help="rewrite mismatching literals in place")
    ap.add_argument("--version", default=None, help="with --write: set metadata.version to X.Y.Z first")
    ap.add_argument("--root", type=Path, default=SKILL_ROOT, help="skill root (default: this skill)")
    args = ap.parse_args(argv)
    if args.version and not args.write:
        ap.error("--version needs --write")
    try:
        if args.write:
            for rel in write(args.root, args.version):
                print(f"[WRITE] {rel}")
        probs = problems(args.root)
    except (InputError, OSError, ValueError) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return EXIT_INPUT
    for p in probs:
        print(f"[FAIL] {p}")
    print(f"{'[PASS]' if not probs else '[FAIL]'} version sync: {len(probs)} mismatch(es) against metadata.version")
    return EXIT_REJECTED if probs else EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
