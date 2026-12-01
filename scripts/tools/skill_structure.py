#!/usr/bin/env python3
"""SKILL.md structure and CLI / doc parity checks (SPEC 1.6, rules R7a and R7c).

R7a.skill_structure
  heading_problems      `##`..`####` headings are numbered (depth = level - 1), start at 1, contiguous, no duplicate
  crossref_problems     a textual section reference (`(3.8.1)`, `sec 3.5`, `ref 31 §4.2`) names an existing heading
  reference_problems    references/NN_*.md are unique and contiguous 01..REFERENCES_COUNT, each linked from SKILL 2.7
  link_problems         every relative markdown link in SKILL.md, README.md and references/*.md exists
  description_problems  the folded frontmatter description is <= DESCRIPTION_MAX_CHARS characters
R7c.cli_doc_parity
  cli_doc_problems      every `--flag` written after a script in a fenced block or an inline code span of SKILL.md, README.md
                        and references 21/24/25/28/31 exists in that script's `--help` (exit 0, no files written)
  waiver_doc_problems   every ledger waiver flag is written as `tool [sub] flag` in SKILL 5.4, which also says that the agent
                        never writes work/waivers.json

Every check returns a list of problem strings (empty = ok). CLI: `skill_structure.py --check [--root DIR] [--no-cli]`
prints the problems and exits 1 when there are any (2 on unreadable input).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable

_TOOLS = Path(__file__).resolve().parent
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

from gate_api import EXIT_INPUT, EXIT_OK, EXIT_REJECTED, InputError  # noqa: E402

SKILL_ROOT = _TOOLS.parent.parent
DESCRIPTION_MAX_CHARS = 1024
REFERENCES_COUNT = 36
PARITY_DOCS = ("SKILL.md", "README.md", "references/21_craft_json_minimal_spec.md", "references/24_studio_look_recipe.md",
               "references/25_loudness_tiktok_vs_nle.md", "references/28_hook_first_5s_and_pacing.md",
               "references/31_v81_universal_cinema_and_look_s_manual.md")
HELP_TIMEOUT_S = 180
WAIVER_AGENT_PHRASE = "the agent never writes work/waivers.json"
HELP_CACHE = SKILL_ROOT / "tests" / ".help_cache.json"

_HEADING = re.compile(r"^(#{2,4})\s+(.*)$")
_NUMBERED = re.compile(r"^(\d+(?:\.\d+)*)\.\s+\S")
_FENCE = re.compile(r"^\s*(```|~~~)")
_LINK = re.compile(r"\]\(\s*<?([^)\s>]+)>?")
_LINK_REFDEF = re.compile(r"^ {0,3}\[[^\]]+\]:\s*<?([^\s>]+)>?")      # [label]: references/x.md
_LINK_HTML = re.compile(r"""\b(?:src|href|data|poster)\s*=\s*(?:"([^"]*)"|'([^']*)')""", re.I)     # <img src="..."> <a href='...'>
_CODE_SPAN = re.compile(r"`([^`]*)`")
_BARE_SECTION_MARK = re.compile(r"§\s*(\d+(?:\.\d+)*)|\b(?:section|sec\.?)\s+(\d+\.\d+(?:\.\d+)?)", re.I)
_REF_FILE = re.compile(r"^(\d{2})_.+\.md$")
_REF_SECTION = re.compile(r"\bref(?:erence)?\s+(\d{2})\s*§\s*(\d+(?:\.\d+)*)", re.I)
_SECTION_NUM = re.compile(r"(?<![\w.§/+\-])([1-9]\.[1-9]\d?(?:\.[1-9]\d?)?)(?![\w%+]|\.\d)")
_NOT_A_SECTION_BEFORE = re.compile(r"(?:\bv|OpenCV\s|Python\s|README\.md\S*\s+section\s|ref(?:erence)?\s+\d{2}\s*§\s*)$", re.I)
_SCRIPT_TOKEN = re.compile(r"(?:^|/)([A-Za-z0-9_]+\.(?:py|sh|mjs))$")
_FLAG = re.compile(r"(?<![\w-])(--[a-z0-9][a-z0-9-]*)")
_SEPARATORS = {";", "&&", "||", "|", "->", "→", "then", "·", ">", "2>&1", "or"}
_SUBCOMMAND = re.compile(r"^[a-z][a-z0-9_-]*$")


# ----------------------------------------------------------------------------- frontmatter
def read_frontmatter(text: str) -> dict:
    """The SKILL.md frontmatter: `name`, `description` (plain or `>-` / `>` folded, `|` literal) and the `metadata` map.

    Only the shapes SKILL.md uses are accepted; anything else raises InputError (never guessed)."""
    if not text.startswith("---\n"):
        raise InputError("SKILL.md does not start with a '---' frontmatter line")
    end = text.find("\n---\n", 4)
    if end < 0:
        raise InputError("SKILL.md frontmatter is not closed by a '---' line")
    lines = text[4:end].split("\n")
    out: dict = {}
    i = 0
    while i < len(lines):
        ln = lines[i]
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", ln)
        if not m:
            raise InputError(f"SKILL.md frontmatter line {i + 2} is not 'key: value': {ln!r}")
        key, val = m.group(1), m.group(2).strip()
        block: list[str] = []
        i += 1
        while i < len(lines) and (lines[i].startswith((" ", "\t")) or not lines[i].strip()):
            block.append(lines[i])
            i += 1
        if val in (">-", ">"):
            out[key] = " ".join(b.strip() for b in block if b.strip())
        elif val in ("|", "|-"):
            out[key] = "\n".join(b.strip() for b in block).strip()
        elif val == "" and block:
            sub: dict = {}
            for b in block:
                if not b.strip():
                    continue
                mm = re.match(r"^\s+([A-Za-z_][\w-]*):\s*(.*)$", b)
                if not mm:
                    raise InputError(f"SKILL.md frontmatter map {key!r} has an unsupported line: {b!r}")
                sub[mm.group(1)] = _scalar(mm.group(2))
            out[key] = sub
        else:
            if block and any(b.strip() for b in block):
                raise InputError(f"SKILL.md frontmatter key {key!r} has a plain value and indented lines")
            out[key] = _scalar(val)
    return out


def _scalar(v: str):
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v[1:-1]
    return v


# ----------------------------------------------------------------------------- R7a
def _body_lines(text: str):
    """(line number, line) outside fenced code blocks."""
    fenced = False
    for n, ln in enumerate(text.splitlines(), 1):
        if _FENCE.match(ln):
            fenced = not fenced
            continue
        if not fenced:
            yield n, ln


def headings(text: str) -> list[tuple[int, int, str, str]]:
    """[(line, level, number or '', title)] for every `##`..`####` heading outside code fences."""
    out = []
    for n, ln in _body_lines(text):
        m = _HEADING.match(ln)
        if m:
            num = _NUMBERED.match(m.group(2))
            out.append((n, len(m.group(1)), num.group(1) if num else "", m.group(2)))
    return out


def heading_problems(text: str, where: str = "SKILL.md") -> list[str]:
    probs: list[str] = []
    seen: set[str] = set()
    prev: tuple[int, ...] = ()
    for line, level, num, title in headings(text):
        if not num:
            probs.append(f"{where}:{line}: heading {title!r} is not numbered")
            continue
        parts = tuple(int(x) for x in num.split("."))
        if len(parts) != level - 1:
            probs.append(f"{where}:{line}: heading {num} has {len(parts)} number part(s) but level {'#' * level}")
        if num in seen:
            probs.append(f"{where}:{line}: duplicate heading number {num}")
            continue
        seen.add(num)
        allowed = {prev + (1,)} if prev else {(1,)}
        for k in range(len(prev)):
            allowed.add(prev[:k] + (prev[k] + 1,))
        if parts not in allowed:
            want = " or ".join(".".join(map(str, a)) for a in sorted(allowed))
            probs.append(f"{where}:{line}: heading {num} breaks the numbering (expected {want})")
        prev = parts
    return probs


def _strip_code_spans(line: str) -> str:
    return re.sub(r"`[^`]*`", lambda m: " " * len(m.group(0)), line)


def section_refs(text: str) -> list[tuple[int, str, str | None]]:
    """[(line, section, reference number or None)]: `(3.8.1)` / `sec 3.5` / `5.2` style refs and `ref 31 §4.2` refs."""
    out = []
    for n, ln in _body_lines(text):
        if _HEADING.match(ln) or ln.startswith("# "):
            continue
        linked = re.sub(r"\]\([^)]*\)", "]()", ln)
        plain = _strip_code_spans(linked)
        for m in _REF_SECTION.finditer(plain):
            out.append((n, m.group(2), m.group(1)))
        for m in _SECTION_NUM.finditer(plain):
            if not _NOT_A_SECTION_BEFORE.search(linked[:m.start()]):
                out.append((n, m.group(1), None))
        # a section marker (`§9.9`, `section 9.9`, `ref 31 §4.2`) is a cross-reference wherever it sits, code spans included, and a
        # bare `§N` that is not part of `ref NN §N` points into this file
        for span in _CODE_SPAN.findall(linked):
            out += [(n, m.group(2), m.group(1)) for m in _REF_SECTION.finditer(span)]
            out += [(n, m.group(1) or m.group(2), None) for m in _BARE_SECTION_MARK.finditer(_REF_SECTION.sub(" ", span))]
        out += [(n, m.group(1), None) for m in re.finditer(r"§\s*(\d+(?:\.\d+)*)", _CODE_SPAN.sub(" ", _REF_SECTION.sub(" ", linked)))]
    return list(dict.fromkeys(out))


def crossref_problems(text: str, root: Path = SKILL_ROOT, where: str = "SKILL.md") -> list[str]:
    own = {num for _, _, num, _ in headings(text) if num}
    probs: list[str] = []
    ref_cache: dict[str, set[str]] = {}
    for line, sec, ref in section_refs(text):
        if ref is None:
            if sec not in own:
                probs.append(f"{where}:{line}: cross-reference {sec} names no heading")
            continue
        if ref not in ref_cache:
            hits = sorted((root / "references").glob(f"{ref}_*.md"))
            ref_cache[ref] = {num for _, _, num, _ in headings(hits[0].read_text(encoding="utf-8"))} if hits else set()
        if sec not in ref_cache[ref]:
            probs.append(f"{where}:{line}: cross-reference ref {ref} §{sec} names no heading of reference {ref}")
    return probs


def section_text(text: str, number: str) -> str:
    """The body of the numbered heading `number` up to the next heading of the same or a higher level ('' if absent)."""
    lines = text.splitlines()
    hs = headings(text)
    for i, (line, level, num, _) in enumerate(hs):
        if num == number:
            end = next((h[0] for h in hs[i + 1:] if h[1] <= level), len(lines) + 1)
            return "\n".join(lines[line:end - 1])
    return ""


def reference_problems(root: Path = SKILL_ROOT, skill_text: str | None = None) -> list[str]:
    refs = root / "references"
    probs: list[str] = []
    by_num: dict[int, list[str]] = {}
    for p in sorted(refs.glob("*.md")):
        m = _REF_FILE.match(p.name)
        if m:
            by_num.setdefault(int(m.group(1)), []).append(p.name)
        else:
            probs.append(f"references/{p.name}: not named NN_*.md")
    for num, names in sorted(by_num.items()):
        if len(names) > 1:
            probs.append(f"references: number {num:02d} is used by {len(names)} files: {', '.join(names)}")
    want = set(range(1, REFERENCES_COUNT + 1))
    if set(by_num) != want:
        missing, extra = sorted(want - set(by_num)), sorted(set(by_num) - want)
        probs.append(f"references: numbers must be 01..{REFERENCES_COUNT}; missing {missing}, unexpected {extra}")
    text = skill_text if skill_text is not None else (root / "SKILL.md").read_text(encoding="utf-8")
    index = section_text(text, "2.7")
    if not index:
        probs.append("SKILL.md: section 2.7 (reference index) not found")
    linked = {Path(m.group(1).split("#", 1)[0]).name for m in _LINK.finditer(index)}
    for names in by_num.values():
        for name in names:
            if name not in linked:
                probs.append(f"SKILL.md 2.7 does not link references/{name}")
    return probs


def link_problems(root: Path = SKILL_ROOT, files: list[str] | None = None) -> list[str]:
    rels = files if files is not None else ["SKILL.md", "README.md"] + sorted(
        p.relative_to(root).as_posix() for p in (root / "references").glob("*.md"))
    probs: list[str] = []
    for rel in rels:
        src = root / rel
        for n, ln in _body_lines(src.read_text(encoding="utf-8")):
            found = [m.group(1) for m in _LINK.finditer(ln)] + [m.group(1) for m in _LINK_REFDEF.finditer(ln)] + [
                a or b for m in _LINK_HTML.finditer(ln) for a, b in [m.groups()]]
            for link in found:
                if not link or link.startswith(("http://", "https://", "#", "mailto:", "data:", "//")):
                    continue
                target = (src.parent / link.split("#", 1)[0]).resolve()
                if not target.exists():
                    probs.append(f"{rel}:{n}: dead link {link}")
    return probs


def description_problems(text: str) -> list[str]:
    try:
        fm = read_frontmatter(text)
    except InputError as exc:
        return [f"SKILL.md frontmatter: {exc}"]
    desc = fm.get("description")
    if not isinstance(desc, str) or not desc.strip():
        return ["SKILL.md frontmatter has no description"]
    if len(desc) > DESCRIPTION_MAX_CHARS:
        return [f"SKILL.md description is {len(desc)} chars (> {DESCRIPTION_MAX_CHARS})"]
    return []


def structure_problems(root: Path = SKILL_ROOT) -> list[str]:
    """Every R7a check on a skill tree."""
    text = (root / "SKILL.md").read_text(encoding="utf-8")
    return (heading_problems(text) + crossref_problems(text, root) + reference_problems(root, text)
            + link_problems(root) + description_problems(text))


# ----------------------------------------------------------------------------- R7c
def code_segments(text: str) -> list[tuple[int, str]]:
    """[(line, code)] for every fenced block line (backslash continuations joined) and every inline code span."""
    out: list[tuple[int, str]] = []
    fenced = False
    pending: tuple[int, str] | None = None
    for n, ln in enumerate(text.splitlines(), 1):
        if _FENCE.match(ln):
            fenced = not fenced
            continue
        if fenced:
            body = ln.split(" #", 1)[0] if not ln.lstrip().startswith("#") else ""
            if pending:
                pending = (pending[0], pending[1] + " " + body.strip())
            else:
                pending = (n, body.strip())
            if pending[1].endswith("\\"):
                pending = (pending[0], pending[1][:-1])
                continue
            out.append(pending)
            pending = None
        else:
            out += [(n, m.group(1)) for m in re.finditer(r"`([^`\n]+)`", ln)]
    if pending:
        out.append(pending)
    return out


def script_index(root: Path = SKILL_ROOT) -> dict[str, Path]:
    """basename -> script path (non-vendor wins over vendor; the first sorted path wins otherwise)."""
    idx: dict[str, Path] = {}
    files = sorted(p for p in (root / "scripts").rglob("*") if p.suffix in (".py", ".sh", ".mjs") and "__pycache__" not in p.parts)
    for p in sorted(files, key=lambda q: ("vendor" in q.parts, str(q))):
        idx.setdefault(p.name, p)
    return idx


def doc_commands(text: str, scripts: dict[str, Path]) -> list[tuple[int, str, str | None, list[str]]]:
    """[(line, script basename, subcommand or None, flags)] for every script token in the code segments of a doc."""
    out = []
    for line, code in code_segments(text):
        toks = code.replace("(", " ").replace(")", " ").split()
        cur: list | None = None
        for i, tok in enumerate(toks):
            m = _SCRIPT_TOKEN.search(tok.strip("[]`,;\"'"))
            if m and m.group(1) not in scripts and "scripts/" in tok:
                out.append((line, m.group(1), None, ["<missing script>"]))
                continue
            if m and m.group(1) in scripts:
                if cur:
                    out.append(tuple(cur))
                sub = None
                nxt = toks[i + 1] if i + 1 < len(toks) else ""
                if _SUBCOMMAND.match(nxt) and nxt not in _SEPARATORS:
                    sub = nxt
                cur = [line, m.group(1), sub, []]
                continue
            if cur is None:
                continue
            if tok in _SEPARATORS:
                out.append(tuple(cur))
                cur = None
                continue
            cur[3] += [f for f in _FLAG.findall(tok.split("=", 1)[0]) if f not in cur[3]]
        if cur:
            out.append(tuple(cur))
    return out


def _tree_sha(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted((root / "scripts").rglob("*")):
        if p.is_file() and p.suffix in (".py", ".sh", ".mjs") and "__pycache__" not in p.parts:
            h.update(p.relative_to(root).as_posix().encode())
            h.update(hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest()


def _node_bin() -> str:
    for c in (os.environ.get("NODE_BIN", ""), str(Path.home() / ".local/bin/node")):
        if c and os.access(c, os.X_OK):
            return c
    return "node"


def run_help(script: Path, sub: str | None = None) -> str:
    """`script [sub] --help` in an empty temp cwd: exit 0 and no file written, else InputError. Returns stdout + stderr."""
    if script.suffix == ".py":
        cmd = [sys.executable, str(script)]
    elif script.suffix == ".sh":
        cmd = ["bash", str(script)]
    else:
        cmd = [_node_bin(), str(script)]
    cmd += ([sub] if sub else []) + ["--help"]
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
    with tempfile.TemporaryDirectory(prefix="pfd_help_") as td:
        try:
            r = subprocess.run(cmd, cwd=td, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=HELP_TIMEOUT_S, env=env, stdin=subprocess.DEVNULL, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise InputError(f"{script.name}{' ' + sub if sub else ''} --help did not run: {exc!r}") from exc
        written = sorted(p.name for p in Path(td).iterdir())
    if r.returncode != 0:
        raise InputError(f"{script.name}{' ' + sub if sub else ''} --help exited {r.returncode}: {(r.stderr or r.stdout)[-300:]}")
    if written:
        raise InputError(f"{script.name}{' ' + sub if sub else ''} --help wrote files: {written}")
    return (r.stdout or "") + (r.stderr or "")


class HelpCache:
    """`--help` texts keyed by the sha256 of the whole scripts/ tree (any script edit invalidates every entry)."""

    def __init__(self, root: Path = SKILL_ROOT, path: Path | None = HELP_CACHE) -> None:
        self.root, self.path = root, path
        self.key = _tree_sha(root)
        self.data: dict[str, str] = {}
        if path is not None and path.is_file():
            try:
                doc = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                print(f"[WARN] help cache {path} unreadable, rebuilding: {exc!r}", file=sys.stderr)
                doc = {}
            if doc.get("tree_sha256") == self.key:
                self.data = doc.get("help", {})

    def get(self, script: Path, sub: str | None) -> str:
        k = f"{script.relative_to(self.root).as_posix()}|{sub or ''}"
        if k not in self.data:
            self.data[k] = run_help(script, sub)
            if self.path is not None:
                self.path.write_text(json.dumps({"tree_sha256": self.key, "help": self.data}, ensure_ascii=False, indent=0)
                                     + "\n", encoding="utf-8")
        return self.data[k]


def cli_doc_problems(root: Path = SKILL_ROOT, docs: tuple[str, ...] = PARITY_DOCS,
                     help_fn: Callable[[Path, str | None], str] | None = None) -> list[str]:
    scripts = script_index(root)
    get = help_fn or HelpCache(root).get
    probs: list[str] = []
    for rel in docs:
        for line, name, sub, flags in doc_commands((root / rel).read_text(encoding="utf-8"), scripts):
            if flags == ["<missing script>"]:
                probs.append(f"{rel}:{line}: {name} is not a script of this skill")
                continue
            try:
                text = get(scripts[name], None)
                if sub and re.search(rf"(?<![\w-]){re.escape(sub)}(?![\w-])", text):
                    text += "\n" + get(scripts[name], sub)
            except InputError as exc:
                probs.append(f"{rel}:{line}: {exc}")
                continue
            for f in flags:
                if f != "--help" and not re.search(rf"(?<![\w-]){re.escape(f)}(?![\w-])", text):
                    probs.append(f"{rel}:{line}: {name}{' ' + sub if sub else ''} has no {f} in its --help")
    return probs


def waiver_doc_problems(root: Path = SKILL_ROOT, ledger: dict | None = None) -> list[str]:
    if ledger is None:
        import rules_ledger
        ledger = rules_ledger.load()
    sec = section_text((root / "SKILL.md").read_text(encoding="utf-8"), "5.4")
    spans = re.findall(r"`([^`\n]+)`", sec)
    probs = [] if WAIVER_AGENT_PHRASE in re.sub(r"[`*]", "", sec).lower() else [
        f"SKILL.md 5.4 must say '{WAIVER_AGENT_PHRASE}' (only the user authors waivers)"]
    for fl in ledger["flags"]:
        pat = re.compile(rf"^{re.escape(fl['tool'])}(?: [a-z][a-z0-9_-]*)? {re.escape(fl['flag'])}$")
        if fl["kind"] == "waiver" and not any(pat.match(x) for x in spans):
            probs.append(f"SKILL.md 5.4 does not document the waiver flag `{fl['tool']} {fl['flag']}`")
    return probs


# ----------------------------------------------------------------------------- CLI
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="R7a SKILL.md structure and R7c CLI / doc parity checks.")
    ap.add_argument("--check", action="store_true", required=True, help="run the checks; exit 1 on any problem")
    ap.add_argument("--root", type=Path, default=SKILL_ROOT, help="skill root (default: this skill)")
    ap.add_argument("--structure-only", action="store_true", help="R7a only (no --help runs)")
    args = ap.parse_args(argv)
    try:
        probs = structure_problems(args.root)
        if not args.structure_only:
            probs += cli_doc_problems(args.root) + waiver_doc_problems(args.root)
    except (InputError, OSError, UnicodeDecodeError) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return EXIT_INPUT
    for p in probs:
        print(f"[FAIL] {p}")
    print(f"{'[PASS]' if not probs else '[FAIL]'} skill structure{'' if args.structure_only else ' + CLI parity'}: "
          f"{len(probs)} problem(s)")
    return EXIT_REJECTED if probs else EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
