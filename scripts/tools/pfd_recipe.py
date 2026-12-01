#!/usr/bin/env python3
"""The Look S recipe as data (SPEC 1.6, rule R7d): presets/recipe_look_s.json is the single source; the SKILL.md 3.5 block
between `<!-- RECIPE:look_s -->` and `<!-- /RECIPE:look_s -->` is generated from it.

  load(path)              the validated recipe (InputError on a malformed file)
  render_block(recipe)    the markdown block (markers included)
  recipe_problems(recipe) order and data-flow checks, including "no double plates": the plates are composited exactly once,
                          by the master step (--overlays); the 4b base render carries no overlay flag; 4a only emits
  block_problems(text, recipe)  the SKILL.md block differs from render_block(recipe) (a hand edit or a stale render)
  argv(step)              the step's argv with optional groups expanded (for dry runs)

CLI: `pfd_recipe.py --check` (exit 1 on any problem) | `--write` (regenerate the SKILL.md block) | `--print`.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path

_TOOLS = Path(__file__).resolve().parent
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

from gate_api import EXIT_INPUT, EXIT_OK, EXIT_REJECTED, InputError  # noqa: E402

SKILL_ROOT = _TOOLS.parent.parent
RECIPE_PATH = SKILL_ROOT / "presets" / "recipe_look_s.json"
BEGIN, END = "<!-- RECIPE:look_s -->", "<!-- /RECIPE:look_s -->"
ORDER = ("probe", "studio_recipe", "beats", "plan_plates", "emit", "matte", "base", "voice_prep", "spec", "glue", "compile",
         "master", "publish")
OVERLAY_FLAGS = ("--overlays", "--overlays-from-plan")
STEP_KEYS = {"cli": {"id", "title", "kind", "script", "argv", "inputs", "outputs", "expect_exit"},
             "api": {"id", "title", "kind", "calls", "text", "inputs", "outputs", "expect_exit"}}
OPTIONAL_KEYS = {"note", "when"}
_PLACEHOLDER = re.compile(r"<[^<>]+>")


def load(path: Path = RECIPE_PATH) -> dict:
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InputError(f"recipe {path} not readable JSON: {exc}") from exc
    if not isinstance(doc, dict) or not isinstance(doc.get("steps"), list) or not doc["steps"]:
        raise InputError(f"recipe {path}: needs a non-empty 'steps' list")
    for i, st in enumerate(doc["steps"]):
        kind = st.get("kind") if isinstance(st, dict) else None
        if kind not in STEP_KEYS:
            raise InputError(f"recipe {path} step {i}: kind {kind!r} is not cli / api")
        missing = sorted(STEP_KEYS[kind] - set(st))
        extra = sorted(set(st) - STEP_KEYS[kind] - OPTIONAL_KEYS)
        if missing or extra:
            raise InputError(f"recipe {path} step {st.get('id', i)}: missing {missing}, unknown {extra}")
        if not isinstance(st["expect_exit"], int):
            raise InputError(f"recipe {path} step {st['id']}: expect_exit must be an int")
    return doc


def _flat(argv: list) -> list[str]:
    out: list[str] = []
    for a in argv:
        out += _flat(a) if isinstance(a, list) else [str(a)]
    return out


def argv(step: dict, optional: bool = True) -> list[str]:
    """Step argv with optional groups expanded (optional=True) or dropped."""
    out: list[str] = []
    for a in step.get("argv", []):
        if isinstance(a, list):
            out += _flat(a) if optional else []
        else:
            out.append(str(a))
    return out


def flag_names(step: dict) -> list[str]:
    """The option names a step passes, in any spelling argparse accepts: `--x v`, `--x=v` (the `=value` is dropped); optional groups
    included. Placeholders (`<work>/x`) and values are not options."""
    return [t.split("=", 1)[0] for t in _flat(step.get("argv", [])) if t.startswith("--") and not _PLACEHOLDER.match(t)]


def passes(step: dict, flag: str) -> bool:
    """True when the step passes `flag` exactly, as `flag=value`, or as an unambiguous-looking abbreviation (argparse accepts any
    prefix of a long option: `--overlay` / `--overl` reach `--overlays`)."""
    return any(n == flag or (len(n) > 2 and flag.startswith(n)) for n in flag_names(step))


def _value(step: dict, flag: str) -> str | None:
    a = _flat(step.get("argv", []))
    for i, tok in enumerate(a):
        if tok == flag and i + 1 < len(a):
            return a[i + 1]
        if tok.startswith(flag + "="):
            return tok.split("=", 1)[1]
    return None


def script_flags(root: Path, script: str) -> set[str] | None:
    """Every literal `--option` the script's argparse `add_argument` calls define (all sub-parsers), None when the file is missing."""
    path = root / script
    if not path.is_file():
        return None
    flags: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "add_argument":
            flags |= {a.value for a in node.args if isinstance(a, ast.Constant) and isinstance(a.value, str) and a.value.startswith("--")}
    return flags


def flag_problems(recipe: dict, root: Path = SKILL_ROOT, ledger: dict | None = None) -> list[str]:
    """Every CLI step passes only options its script defines, spelled out in full (no `--overlay` abbreviation, no invented
    `--overlay-json`), and none of them is a ledger waiver (in any step, optional groups included)."""
    if ledger is None:
        import rules_ledger
        ledger = rules_ledger.load()
    waivers: dict[str, set[str]] = {}
    for f in ledger.get("flags", []):
        if f.get("kind") == "waiver":
            waivers.setdefault(f["tool"], set()).add(f["flag"])
    probs: list[str] = []
    for st in recipe["steps"]:
        script = st.get("script")
        if st["kind"] != "cli" or not script:
            continue
        known = script_flags(root, script)
        for name in dict.fromkeys(flag_names(st)):
            if known is not None and name not in known:
                hit = sorted(k for k in known if k.startswith(name))
                probs.append(f"step {st['id']}: {name} is " + (f"an abbreviation of {hit[0]} (spell the option out)" if hit else
                                                              f"not an option of {script}"))
            if any(w == name or (len(name) > 2 and w.startswith(name)) for w in waivers.get(Path(script).name, ())):
                probs.append(f"step {st['id']}: {name} is a rule waiver flag (a recipe step never passes a waiver)")
    return probs


def _render_argv(items: list) -> str:
    parts = []
    for a in items:
        parts.append(f"[{_render_argv(a)}]" if isinstance(a, list) else str(a))
    return " ".join(parts)


def render_block(recipe: dict) -> str:
    lines = [BEGIN, f"*Generated from [`presets/recipe_look_s.json`](./presets/recipe_look_s.json) by `pfd_recipe.py --write`; "
                    f"do not edit by hand.*"]
    for n, st in enumerate(recipe["steps"], 1):
        if st["kind"] == "cli":
            body = f"`{recipe.get('python', 'python3')} ./{st['script']} {_render_argv(st['argv'])}`"
        else:
            body = st["text"]
        extra = [x for x in (f"only when {st['when']}" if st.get("when") else "", st.get("note", "")) if x]
        tail = f" ({'; '.join(extra)})" if extra else ""
        lines.append(f"{n}. **{st['title']}:** {body} -> exit {st['expect_exit']}{tail}")
    lines.append(END)
    return "\n".join(lines)


def skill_block(text: str) -> str | None:
    if text.count(BEGIN) != 1 or text.count(END) != 1 or text.index(BEGIN) > text.index(END):
        return None
    return text[text.index(BEGIN):text.index(END) + len(END)]


def block_problems(text: str, recipe: dict) -> list[str]:
    got = skill_block(text)
    if got is None:
        return [f"SKILL.md must contain exactly one {BEGIN} ... {END} block"]
    want = render_block(recipe)
    if got == want:
        return []
    gl, wl = got.splitlines(), want.splitlines()
    i = next((k for k in range(min(len(gl), len(wl))) if gl[k] != wl[k]), min(len(gl), len(wl)))
    return [f"SKILL.md recipe block differs from presets/recipe_look_s.json at block line {i + 1} (run pfd_recipe.py --write): "
            f"got {gl[i] if i < len(gl) else '<end>'!r}, want {wl[i] if i < len(wl) else '<end>'!r}"]


def recipe_problems(recipe: dict, root: Path = SKILL_ROOT, ledger: dict | None = None) -> list[str]:
    steps = recipe["steps"]
    ids = [s["id"] for s in steps]
    probs: list[str] = []
    if tuple(ids) != ORDER:
        probs.append(f"recipe order is {ids}, must be {list(ORDER)}")
    by = {s["id"]: s for s in steps}
    produced: set[str] = set()
    users = set(recipe.get("user_inputs", []))
    for s in steps:
        for inp in s["inputs"]:
            if inp not in users and inp not in produced:
                probs.append(f"step {s['id']}: input {inp} is neither a user input nor an earlier step's output")
        for tok in _flat(s.get("argv", [])):
            for ph in _PLACEHOLDER.findall(tok):
                if ph not in users:
                    probs.append(f"step {s['id']}: placeholder {ph} in {tok} is not a user input")
        produced |= set(s["outputs"])
    renders = [s for s in steps if s.get("script", "").endswith("look_s_render.py")]
    compositing = [s for s in renders if passes(s, "--overlays")]
    if [s["id"] for s in compositing] != ["master"]:
        probs.append(f"no double plates: exactly the master step may pass --overlays, got {[s['id'] for s in compositing]}")
    base = by.get("base", {})
    for f in OVERLAY_FLAGS:
        if passes(base, f):
            probs.append(f"no double plates: the 4b base render passes {f} (the plates would be baked into V1 and the master)")
    emit = by.get("emit", {})
    for f in ("--dry-run", "--overlays-from-plan", "--emit-overlays", "--emit-scenes"):
        if not passes(emit, f):
            probs.append(f"4a emit step must pass {f}")
    master = by.get("master", {})
    for f in ("--master", "--audio"):
        if not passes(master, f):
            probs.append(f"master step must pass {f}")
    if base and by.get("glue") and _value(by["glue"], "--base") != _value(base, "--out"):
        probs.append("glue --base must be the 4b base render's --out")
    if by.get("spec") and _value(by["spec"], "--voice") != _value(by.get("voice_prep", {}), "--out"):
        probs.append("spec_from_plan --voice must be voice_prep's --out")
    comp = by.get("compile", {})
    if _value(comp, "--audio-profile") != "studio_14" or not passes(comp, "--strict-rules"):
        probs.append("compile must pass --audio-profile studio_14 --strict-rules")
    pub = by.get("publish", {})
    if not pub.get("script", "").endswith("master_gate.py") or not passes(pub, "--publish"):
        probs.append("the last step must be master_gate.py --publish (the only delivery path)")
    for s in steps:
        if s["expect_exit"] != 0:
            probs.append(f"step {s['id']}: expect_exit {s['expect_exit']} (every recipe step must exit 0)")
    return probs + flag_problems(recipe, root, ledger)


def main(argv_: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="R7d: the Look S recipe (presets/recipe_look_s.json) and its SKILL.md 3.5 block.")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", action="store_true", help="validate the recipe and the SKILL.md block; exit 1 on any problem")
    g.add_argument("--write", action="store_true", help="regenerate the SKILL.md block from the recipe")
    g.add_argument("--print", action="store_true", help="print the generated block")
    ap.add_argument("--recipe", type=Path, default=RECIPE_PATH, help="recipe JSON (default presets/recipe_look_s.json)")
    ap.add_argument("--skill", type=Path, default=SKILL_ROOT / "SKILL.md", help="SKILL.md to check / write")
    args = ap.parse_args(argv_)
    try:
        rec = load(args.recipe)
        if args.print:
            print(render_block(rec))
            return EXIT_OK
        text = args.skill.read_text(encoding="utf-8")
        if args.write:
            old = skill_block(text)
            if old is None:
                raise InputError(f"{args.skill}: needs exactly one {BEGIN} ... {END} block to replace")
            args.skill.write_text(text.replace(old, render_block(rec)), encoding="utf-8")
            text = args.skill.read_text(encoding="utf-8")
        probs = recipe_problems(rec) + block_problems(text, rec)
    except (InputError, OSError) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return EXIT_INPUT
    for p in probs:
        print(f"[FAIL] {p}")
    print(f"{'[PASS]' if not probs else '[FAIL]'} recipe look_s: {len(probs)} problem(s)")
    return EXIT_REJECTED if probs else EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
