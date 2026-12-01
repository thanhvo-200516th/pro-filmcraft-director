#!/usr/bin/env python3
"""R7d release check (run_all.py --release only): the Look S recipe in presets/recipe_look_s.json is executable as written.

  test_recipe_cli_steps_match_help   every CLI step's script exists and its --help lists every flag of the step's argv
                                     (optional groups included); each --help exits 0 and writes nothing
  test_recipe_api_steps_exist        every API step names functions that are defined in their modules
  test_recipe_static_rules           order, data flow and "no double plates" (pfd_recipe.recipe_problems)

Phase 1 scope: the synthetic end-to-end execution of the 13 steps (6 s clip, draft gear, master gear for G0.binding) is added
once master_gate / voice_prep / matte_rvm are integrated (Phase 2-4).
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "tests"))
import _harness  # noqa: E402

import pfd_recipe  # noqa: E402
import skill_structure as ss  # noqa: E402


def test_recipe_cli_steps_match_help() -> None:
    rec = pfd_recipe.load()
    cache = ss.HelpCache()
    probs = []
    for st in rec["steps"]:
        if st["kind"] != "cli":
            continue
        script = SKILL_ROOT / st["script"]
        if not script.is_file():
            probs.append(f"step {st['id']}: {st['script']} does not exist")
            continue
        try:
            text = cache.get(script, None)
        except ss.InputError as exc:
            probs.append(f"step {st['id']}: {exc}")
            continue
        for flag in (a for a in pfd_recipe.argv(st) if a.startswith("--")):
            if not re.search(rf"(?<![\w-]){re.escape(flag)}(?![\w-])", text):
                probs.append(f"step {st['id']}: {script.name} --help has no {flag}")
    assert not probs, "\n".join(probs)
    print(f"[PASS] recipe: {sum(s['kind'] == 'cli' for s in rec['steps'])} CLI steps, every flag is in its script's --help")


def test_recipe_api_steps_exist() -> None:
    probs = []
    for st in pfd_recipe.load()["steps"]:
        for call in st.get("calls", []):
            rel, _, name = call.partition("::")
            tree = ast.parse((SKILL_ROOT / rel).read_text(encoding="utf-8"))
            if not any(isinstance(n, ast.FunctionDef) and n.name == name for n in tree.body):
                probs.append(f"step {st['id']}: {rel} defines no top-level {name}()")
    assert not probs, "\n".join(probs)
    print("[PASS] recipe: every API step function is defined")


def test_recipe_static_rules() -> None:
    probs = pfd_recipe.recipe_problems(pfd_recipe.load())
    assert not probs, "\n".join(probs)
    print("[PASS] recipe: ordered, data flow complete, plates composited once (master step only)")


if __name__ == "__main__":
    raise SystemExit(_harness.main(globals()))
