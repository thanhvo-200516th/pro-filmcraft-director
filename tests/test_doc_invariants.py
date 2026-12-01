#!/usr/bin/env python3
"""Doc invariants (SPEC 1.6): R7a skill structure, R7b version sync, R7c CLI / doc parity, R7d recipe single source, plus the
M4 delivery wording. `test_*_ctrl_*` nodes are the ledger's negative / positive controls (temp trees, no media); the
`test_*_repo_*` nodes run the same checks on this skill.
"""

from __future__ import annotations

import copy
import json
import shutil
import sys
import tempfile
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "tests"))
import _harness  # noqa: E402

import pfd_recipe  # noqa: E402
import skill_structure as ss  # noqa: E402
import sync_version as sv  # noqa: E402
from meta_checks import delivery_doc_problems  # noqa: E402

LINKED_DIRS = ("scripts", "presets", "docs", "data", "styles", "packs", "templates", "tests")


def _skill_copy(td: Path) -> Path:
    """A temp skill root: SKILL.md, README.md and references/ copied (editable), everything else symlinked."""
    root = td / "skill"
    root.mkdir()
    for name in ("SKILL.md", "README.md"):
        shutil.copy2(SKILL_ROOT / name, root / name)
    shutil.copytree(SKILL_ROOT / "references", root / "references")
    for name in LINKED_DIRS + ("requirements.txt", "install.sh"):
        if (SKILL_ROOT / name).exists():
            (root / name).symlink_to(SKILL_ROOT / name)
    return root


# ----------------------------------------------------------------------------- R7a
def test_r7a_ctrl_broken_skill_caught() -> None:
    """Negative control: a duplicate ### 3.5., an 1100-char description, a dead link and two 05_* files are all reported."""
    with tempfile.TemporaryDirectory() as td:
        root = _skill_copy(Path(td))
        p = root / "SKILL.md"
        text = p.read_text(encoding="utf-8")
        fm = ss.read_frontmatter(text)
        text = text.replace(fm["description"], fm["description"] + " x" * ((1100 - len(fm["description"])) // 2 + 1), 1)
        text = text.replace("### 3.6. ", "### 3.5. ", 1)
        text = text.replace("## 1. Overview", "## 1. Overview\nSee [gone](./references/99_gone.md).", 1)
        p.write_text(text, encoding="utf-8")
        shutil.copy2(root / "references" / "05_typography_masterclass.md", root / "references" / "05_duplicate.md")
        probs = ss.structure_problems(root)
    joined = "\n".join(probs)
    for needle in ("duplicate heading number 3.5", "description is", "dead link ./references/99_gone.md",
                   "number 05 is used by 2 files"):
        assert needle in joined, f"R7a must report {needle!r}; got:\n{joined}"
    print(f"[PASS] R7a negative control: {len(probs)} problems (duplicate 3.5, long description, dead link, two 05_*)")


def test_r7a_ctrl_clean_skill_passes() -> None:
    with tempfile.TemporaryDirectory() as td:
        probs = ss.structure_problems(_skill_copy(Path(td)))
    assert probs == [], probs
    print("[PASS] R7a positive control: an unmodified copy has no structure problem")


def test_r7a_repo_structure() -> None:
    probs = ss.structure_problems()
    assert probs == [], "\n".join(probs)
    print("[PASS] R7a: SKILL.md numbering, cross-references, references 01..36, links and description length")


# ----------------------------------------------------------------------------- R7b
def _version_tree(td: Path, ver: str = "1.2.3") -> Path:
    root = td / "v"
    (root / "scripts" / "tools").mkdir(parents=True)
    (root / "presets").mkdir()
    (root / "SKILL.md").write_text(f'---\nname: x\ndescription: >-\n  Pro FilmCraft Director v{ver} test.\nmetadata:\n'
                                   f'  version: "{ver}"\n---\n\n# X (`v{ver}`)\n', encoding="utf-8")
    (root / "README.md").write_text(f"# X v{ver}\n", encoding="utf-8")
    (root / "requirements.txt").write_text(f"# x v{ver}\nnumpy\n", encoding="utf-8")
    (root / "install.sh").write_text('#!/usr/bin/env bash\nPFD_VERSION="$(sed -n 1p "$D/SKILL.md")"\necho "v${PFD_VERSION}"\n',
                                     encoding="utf-8")
    (root / "presets" / "studio_scene_recipe.json").write_text(json.dumps({"version": ver}), encoding="utf-8")
    (root / "scripts" / "tools" / "tool.py").write_text(
        f'import argparse\nVERSION = "{ver}"\nap = argparse.ArgumentParser(description="tool v{ver}: does x")\n',
        encoding="utf-8")
    return root


NO_HISTORY = {"version_historical": []}


def test_r7b_ctrl_stale_constant_caught() -> None:
    """Negative control: a module with VERSION = "7.9.0" (and a v7.9.0 banner) next to metadata.version 1.2.3 fails."""
    with tempfile.TemporaryDirectory() as td:
        root = _version_tree(Path(td))
        (root / "scripts" / "tools" / "old.py").write_text(
            'import argparse\nVERSION = "7.9.0"\nap = argparse.ArgumentParser(description="old v7.9.0")\n', encoding="utf-8")
        probs = sv.problems(root, NO_HISTORY)
    assert any("old.py:2: const VERSION is 7.9.0" in p for p in probs), probs
    assert any("old.py:3: banner description is v7.9.0" in p for p in probs), probs
    print(f"[PASS] R7b negative control: stale VERSION and banner reported ({len(probs)} problems)")


def test_r7b_ctrl_synced_tree_passes() -> None:
    with tempfile.TemporaryDirectory() as td:
        probs = sv.problems(_version_tree(Path(td)), NO_HISTORY)
    assert probs == [], probs
    print("[PASS] R7b positive control: a tree whose literals equal metadata.version is in sync")


def test_r7b_write_repairs_and_bumps() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = _version_tree(Path(td))
        (root / "scripts" / "tools" / "old.py").write_text(
            'import argparse\nVERSION = "7.9.0"\nap = argparse.ArgumentParser(description="Bộ cũ v7.9 — v7.9.0")\n',
            encoding="utf-8")
        assert sv.problems(root, NO_HISTORY)
        sv.write(root, "2.0.0", NO_HISTORY)
        assert sv.problems(root, NO_HISTORY) == [], sv.problems(root, NO_HISTORY)
        assert sv.skill_version(root) == "2.0.0"
        old = (root / "scripts" / "tools" / "old.py").read_text(encoding="utf-8")
        assert 'VERSION = "2.0.0"' in old and "Bộ cũ v2.0.0 — v2.0.0" in old, old
        hist = {"version_historical": [{"path": "scripts/tools/tool.py", "symbol": "VERSION", "value": "2.0.0", "reason": "t"}]}
        sv.write(root, "2.0.1", hist)
        assert 'VERSION = "2.0.0"' in (root / "scripts" / "tools" / "tool.py").read_text(encoding="utf-8")
        assert sv.problems(root, hist) == []
    print("[PASS] R7b --write: bumps metadata.version, rewrites constants / banners (UTF-8 lines), keeps pinned historical ones")


def test_r7b_repo_versions_in_sync() -> None:
    """Red until the Phase 4 mechanical commit (sync_version.py --write --version 10.0.2)."""
    probs = sv.problems()
    assert probs == [], f"{len(probs)} version literals differ from metadata.version {sv.skill_version()}:\n  " + "\n  ".join(probs)
    print(f"[PASS] R7b: every version literal equals metadata.version {sv.skill_version()}")


# ----------------------------------------------------------------------------- R7c
_TOOL = ('import argparse\nap = argparse.ArgumentParser(description="t")\nap.add_argument("--alpha")\n'
         'ap.add_argument("--no-x", action="store_true")\nap.parse_args()\n')
_LEDGER_FLAGS = {"flags": [{"tool": "tool_a.py", "flag": "--no-x", "kind": "waiver", "rules": ["R1a.text_clear_exact"]}]}


def _parity_tree(td: Path, body: str) -> Path:
    root = td / "c"
    (root / "scripts" / "tools").mkdir(parents=True)
    (root / "scripts" / "tools" / "tool_a.py").write_text(_TOOL, encoding="utf-8")
    (root / "SKILL.md").write_text("---\nname: x\ndescription: d\n---\n\n# X\n\n## 1. One\n" + body, encoding="utf-8")
    return root


def test_r7c_ctrl_unknown_flag_caught() -> None:
    """Negative control: --overlay-from-plan (a typo) and --hook-gate-all in SKILL commands are reported."""
    body = ("Run `python3 ./scripts/tools/tool_a.py --alpha 1 --overlay-from-plan p.json`.\n"
            "```bash\npython3 ./scripts/tools/tool_a.py \\\n  --hook-gate-all\n```\n")
    with tempfile.TemporaryDirectory() as td:
        root = _parity_tree(Path(td), body)
        probs = ss.cli_doc_problems(root, ("SKILL.md",), ss.HelpCache(root, path=None).get)
    joined = "\n".join(probs)
    assert "no --overlay-from-plan" in joined and "no --hook-gate-all" in joined and "--alpha" not in joined, joined
    print("[PASS] R7c negative control: --overlay-from-plan and --hook-gate-all are not in tool_a.py --help")


def test_r7c_ctrl_undocumented_waiver_caught() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = _parity_tree(Path(td), "## 5. Five\n### 5.1. Errors\nNothing about waivers.\n")
        probs = ss.waiver_doc_problems(root, _LEDGER_FLAGS)
    assert any("tool_a.py --no-x" in p for p in probs) and any("never writes" in p for p in probs), probs
    print("[PASS] R7c negative control: an undocumented waiver flag and a missing 'agent never writes' line are reported")


def test_r7c_ctrl_documented_flags_pass() -> None:
    body = ("Run `python3 ./scripts/tools/tool_a.py --alpha 1`.\n## 2. Two\n## 3. Three\n## 4. Four\n## 5. Five\n"
            "### 5.1. A\n### 5.2. B\n### 5.3. C\n### 5.4. Errors\n- Waivers: the agent never writes `work/waivers.json`. "
            "Flags: `tool_a.py --no-x` (R1a).\n")
    with tempfile.TemporaryDirectory() as td:
        root = _parity_tree(Path(td), body)
        probs = ss.cli_doc_problems(root, ("SKILL.md",), ss.HelpCache(root, path=None).get)
        probs += ss.waiver_doc_problems(root, _LEDGER_FLAGS)
    assert probs == [], probs
    print("[PASS] R7c positive control: documented flags exist in --help and every waiver flag is in 5.4")


def test_r7c_repo_cli_parity() -> None:
    probs = ss.cli_doc_problems() + ss.waiver_doc_problems()
    assert probs == [], "\n".join(probs)
    print(f"[PASS] R7c: every --flag in {len(ss.PARITY_DOCS)} docs exists in its script's --help; 5.4 lists every waiver flag")


# ----------------------------------------------------------------------------- R7d
def test_r7d_ctrl_overlay_on_base_caught() -> None:
    """Negative control: --overlays-from-plan on the 4b base render (double plates) is reported."""
    rec = copy.deepcopy(pfd_recipe.load())
    base = next(s for s in rec["steps"] if s["id"] == "base")
    base["argv"] += ["--overlays-from-plan", "<work>/plan.json"]
    probs = pfd_recipe.recipe_problems(rec)
    assert any("4b base render passes --overlays-from-plan" in p for p in probs), probs
    print("[PASS] R7d negative control: an overlay flag on the base render is a double-plate problem")


def test_r7d_ctrl_hand_edit_caught() -> None:
    rec = pfd_recipe.load()
    text = "x\n" + pfd_recipe.render_block(rec).replace("--tier auto", "--tier fast") + "\ny\n"
    probs = pfd_recipe.block_problems(text, rec)
    assert probs and "differs" in probs[0], probs
    assert pfd_recipe.block_problems("no markers", rec), "a missing block must be reported"
    print("[PASS] R7d negative control: a hand edit of the generated block is reported")


def test_r7d_ctrl_generated_block_passes() -> None:
    rec = pfd_recipe.load()
    probs = pfd_recipe.recipe_problems(rec) + pfd_recipe.block_problems("a\n" + pfd_recipe.render_block(rec) + "\nb", rec)
    assert probs == [], probs
    print("[PASS] R7d positive control: the recipe is ordered and data-flow complete; a freshly rendered block matches")


def test_r7d_repo_recipe_block() -> None:
    rec = pfd_recipe.load()
    probs = pfd_recipe.recipe_problems(rec) + pfd_recipe.block_problems((SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8"), rec)
    assert probs == [], "\n".join(probs)
    print(f"[PASS] R7d: SKILL.md 3.5 block == presets/recipe_look_s.json ({len(rec['steps'])} steps, plates composited once)")


# ----------------------------------------------------------------------------- M4 wording
def test_m4_repo_delivery_docs() -> None:
    probs = delivery_doc_problems()
    assert probs == [], "\n".join(probs)
    print("[PASS] M4 docs: SKILL 1.3 / 3.8 say compile VERIFIED alone is not delivery; 3.8 names master_gate.py --publish")


if __name__ == "__main__":
    raise SystemExit(_harness.main(globals()))
