#!/usr/bin/env python3
"""Unit tests for training/ (deconstruct_editor_ref.py & notes_to_rules.py)."""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "training"))

import notes_to_rules as ntr  # noqa: E402


def test_notes_to_rules_parse_and_apply() -> None:
    sample = (
        "00:12 [PACING] Giữ khoảng thở 200ms trước câu lật ý.\n"
        "00:25 [TYPO] Tăng tương phản chữ phụ đề trên áo tối.\n"
        "00:31 [VISUAL] Bắt buộc dùng STACKED_SPLIT khi nói phía trên.\n"
    )
    notes = ntr.parse_notes(sample)
    assert len(notes) == 3, notes
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "brain").mkdir()
        (root / "styles" / "dark_agency_bento").mkdir(parents=True)
        (root / "brain" / "02_rhythm_pacing_flow.md").write_text("# Rhythm\n", encoding="utf-8")
        (root / "brain" / "03_visual_motivation.md").write_text("# Visual\n", encoding="utf-8")
        (root / "styles" / "dark_agency_bento" / "FRAME.md").write_text("# Frame\n", encoding="utf-8")
        counts = ntr.apply_notes(notes, root=root)
        assert sum(counts.values()) == 3, counts
        assert "[PACING @ 00:12]" in (root / "brain" / "02_rhythm_pacing_flow.md").read_text(encoding="utf-8")
        assert "[TYPO @ 00:25]" in (root / "styles" / "dark_agency_bento" / "FRAME.md").read_text(encoding="utf-8")
        assert "[VISUAL @ 00:31]" in (root / "brain" / "03_visual_motivation.md").read_text(encoding="utf-8")
    print("[PASS] notes_to_rules parses and routes [PACING]/[TYPO]/[VISUAL] notes cleanly")


def test_training_help_flags() -> None:
    for name in ("deconstruct_editor_ref.py", "notes_to_rules.py"):
        pr = subprocess.run([sys.executable, str(SKILL_ROOT / "training" / name), "--help"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
        assert pr.returncode == 0, f"{name} --help failed: {pr.stderr}"
    print("[PASS] training/ CLIs respond cleanly to --help")


if __name__ == "__main__":
    test_notes_to_rules_parse_and_apply()
    test_training_help_flags()
    print("ALL TRAINING TESTS PASSED")
