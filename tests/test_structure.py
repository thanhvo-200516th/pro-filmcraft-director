#!/usr/bin/env python3
"""Structure tests for v13.1.0 5-block Editor-Brain + Multi-Style FilmCraft/HyperFrames hybrid architecture & release docs."""
from __future__ import annotations

from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent


def test_skill_md_compact_and_clean() -> None:
    p = SKILL_ROOT / "SKILL.md"
    text = p.read_text(encoding="utf-8")
    lines = text.splitlines()
    assert len(lines) < 180, f"SKILL.md too long: {len(lines)} lines"
    assert 'version: "13.2.0"' in text
    assert "Do NOT use" in text, "Missing Negative Triggers in SKILL.md description"
    print(f"[PASS] SKILL.md compact ({len(lines)} lines) with v13.2.0 & Negative Triggers")


def test_five_block_layout() -> None:
    required = [
        "README.md",
        "docs/BUILD_PLAYBOOK.md",
        "docs/assets/typo_specimen_1_to_8.jpg",
        "docs/assets/typo_specimen_9_to_12.jpg",
        "docs/assets/headline_motion_strip.jpg",
        "docs/assets/polarity_3punch_strip.jpg",
        "docs/assets/v8_polish_check.jpg",
        "docs/assets/v8_full_40s_contact_12f.jpg",
        "docs/assets/v8_vs_v13_full5_compare.jpg",
        "docs/assets/neon_hud_v5_1_check.jpg",
        "docs/assets/cinema_podcast_coral_qa.jpg",
        "brain/01_story_emotion_arc.md",
        "brain/02_rhythm_pacing_flow.md",
        "brain/03_visual_motivation.md",
        "brain/04_ai_editing_patterns.md",
        "brain/05_emotional_editing_dna.md",
        "engine/media_probe.py",
        "engine/transcribe_and_beat.py",
        "engine/broll_director.py",
        "engine/audio_designer.py",
        "engine/overlay_renderer.py",
        "engine/composer.py",
        "engine/style_hub.py",
        "engine/neon_hud_engine.py",
        "engine/cinema_podcast_engine.py",
        "engine/master_gate.py",
        "engine/asr_fixes.py",
        "engine/footage_library.py",
        "engine/adapters/__init__.py",
        "engine/adapters/filmcraft_adapter.py",
        "engine/adapters/hyperframes_adapter.py",
        "styles/registry.json",
        "styles/_shared/typography_layout_bible.md",
        "styles/_fonts/BeVietnamPro-Bold.ttf",
        "styles/_fonts/PlayfairDisplay-Italic-Variable.ttf",
        "styles/_fonts/DancingScript-Variable.ttf",
        "styles/dviet_dark_tutorial/FRAME.md",
        "styles/dviet_dark_tutorial/editor_dna.yaml",
        "styles/editorial_pinterest/manifest.json",
        "styles/editorial_pinterest/style_dna.md",
        "styles/editorial_pinterest/preset.json",
        "styles/editorial_pinterest/rules.md",
        "styles/editorial_pinterest/FRAME.md",
        "styles/editorial_pinterest/editor_dna.yaml",
        "styles/neon_hud_tutorial/manifest.json",
        "styles/neon_hud_tutorial/style_dna.md",
        "styles/neon_hud_tutorial/preset.json",
        "styles/neon_hud_tutorial/rules.md",
        "styles/neon_hud_tutorial/adapter.py",
        "styles/neon_hud_tutorial/FRAME.md",
        "styles/neon_hud_tutorial/editor_dna.yaml",
        "styles/cinema_podcast_coral/manifest.json",
        "styles/cinema_podcast_coral/style_dna.md",
        "styles/cinema_podcast_coral/preset.json",
        "styles/cinema_podcast_coral/rules.md",
        "styles/cinema_podcast_coral/adapter.py",
        "styles/cinema_podcast_coral/FRAME.md",
        "styles/cinema_podcast_coral/editor_dna.yaml",
        "styles/cinematic_essay_43/FRAME.md",
        "styles/cinematic_essay_43/editor_dna.yaml",
        "styles/dark_agency_bento/FRAME.md",
        "training/deconstruct_editor_ref.py",
        "training/notes_to_rules.py",
        "presets/edit_bible_talking_head.yaml",
        "presets/neon_hud_tutorial.json",
        "tests/test_modes.py",
        "tests/test_neon_hud_style.py",
        "tests/test_cinema_podcast_style.py",
        "tests/test_style_hub.py",
    ]
    missing = [r for r in required if not (SKILL_ROOT / r).is_file()]
    assert not missing, f"Missing required v13.2.0 files: {missing}"
    assert (SKILL_ROOT / "_archive_legacy").is_dir(), "_archive_legacy/ must exist"
    print(f"[PASS] 5-block layout & v13.2.0 Multi-Style Hub release assets verified ({len(required)} core files present)")


if __name__ == "__main__":
    test_skill_md_compact_and_clean()
    test_five_block_layout()
    print("ALL STRUCTURE TESTS PASSED")
