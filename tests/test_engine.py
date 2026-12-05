#!/usr/bin/env python3
"""Unit tests for engine/ (media_probe, transcribe_and_beat, composer, master_gate)."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "engine"))

import composer  # noqa: E402
import master_gate  # noqa: E402
import media_probe  # noqa: E402
import overlay_renderer  # noqa: E402
import transcribe_and_beat as tb  # noqa: E402


def test_parse_float_fps() -> None:
    assert abs(media_probe._parse_fps("30000/1001") - 29.97003) < 1e-4
    assert media_probe._parse_fps("30/1") == 30.0
    print("[PASS] media_probe exact float FPS parsing")


def test_composer_flags_and_preview() -> None:
    cmd = composer.build_ffmpeg_command(Path("in.mp4"), Path("out.mp4"), src_fps=29.97, target_fps=60, preview_sample=True)
    joined = " ".join(cmd)
    assert "-t 15.0" in joined, "Missing 15s --preview-sample"
    assert "-color_range tv" in joined and "-colorspace bt709" in joined
    assert "lutyuv=y='clip(val,22,233)'" in joined
    assert "loudnorm=I=-14:TP=-1.2:LRA=11" in joined
    print("[PASS] composer FFmpeg command flags (bt709/tv, legal luma, -14 LUFS, 15s preview)")


def test_beats_sequential_list_and_asset_slot() -> None:
    words = [
        {"word": "Phía", "start": 0.0, "end": 0.3},
        {"word": "trên", "start": 0.3, "end": 0.6},
        {"word": "là", "start": 0.6, "end": 0.9},
        {"word": "video", "start": 0.9, "end": 1.2},
        {"word": "sản", "start": 1.2, "end": 1.5},
        {"word": "phẩm.", "start": 1.5, "end": 1.9},
        {"word": "Bước", "start": 2.1, "end": 2.4},
        {"word": "1,", "start": 2.4, "end": 2.7},
        {"word": "khóa", "start": 2.7, "end": 3.1},
        {"word": "kết", "start": 3.1, "end": 3.5},
        {"word": "cấu.", "start": 3.5, "end": 4.0},
    ]
    beats = tb.build_beats(words, allow_behind_matte=False, style="editorial_pinterest")
    assert all("headline_text" in b and "subtitle_text" in b and "text_anim_style" in b for b in beats)
    assert beats[1]["list_index"] == 1 and beats[1]["layout"] == "L6_LIST_123", beats[1]
    md = tb.render_beat_plan_md(beats)
    assert "`headline_text`" in md and "`text_anim_style`" in md and "`subtitle_text`" in md
    print("[PASS] transcribe_and_beat: clause-first + headline/subtitle/anim_style split")


def test_overlay_renderer_html_and_fonts() -> None:
    beat = {"beat_id": "B01", "start_s": 0.0, "duration_s": 2.0, "headline_text": "Giả trân · Nhựa", "subtitle_text": "Nhưng mắc căn bệnh giả trân bóng bẩy", "text_anim_style": "polarity_rapid_font_swap"}
    h = overlay_renderer.build_beat_html(beat, style_name="editorial_pinterest")
    assert "BeVietnamPro-Regular.ttf" in h and "PlayfairDisplay-Italic-Variable.ttf" in h
    assert "window.__setTimeMs" in h and "polarity-full" in h and "rapidFontSwap" in h
    assert "top: 1392px;" in h, "Caption must be locked at y=72%-76% (below chin)"
    for forbidden in ("TENSION", "SPLIT VIEW", "VISUAL SHOWCASE", "EDITORIAL"):
        assert forbidden not in h, f"Forbidden internal badge rendered: {forbidden}"
    print("[PASS] overlay_renderer: 1:1 Bible (No-Box Hero, y=72%-76% caption, Full-Screen Polarity, 0 badges)")


def test_master_gate_placeholders_and_safe_zone() -> None:
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "beats.json"
        p.write_text(json.dumps({"beats": [{"beat_id": "B01", "text": "Mong muốn và Điểm nhấn 1"}]}, ensure_ascii=False), encoding="utf-8")
        errs = master_gate.check_placeholders([p])
        assert len(errs) >= 2, errs
    sz_errs = master_gate.check_safe_zone({"beats": [{"beat_id": "B01", "overlay_box": {"x": 800, "y": 300, "w": 200, "h": 100}}]})
    assert sz_errs and "safe_zone_violation" in sz_errs[0]
    print("[PASS] master_gate blocks placeholders ('Mong muốn', 'Điểm nhấn 1') & Safe Zone overflow")


def test_engine_help_flags() -> None:
    for name in ("media_probe.py", "transcribe_and_beat.py", "broll_director.py", "audio_designer.py", "overlay_renderer.py", "composer.py", "master_gate.py"):
        pr = subprocess.run([sys.executable, str(SKILL_ROOT / "engine" / name), "--help"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
        assert pr.returncode == 0, f"{name} --help failed: {pr.stderr}"
    print("[PASS] all 7 engine/ CLIs respond cleanly to --help")


if __name__ == "__main__":
    test_parse_float_fps()
    test_composer_flags_and_preview()
    test_beats_sequential_list_and_asset_slot()
    test_overlay_renderer_html_and_fonts()
    test_master_gate_placeholders_and_safe_zone()
    test_engine_help_flags()
    print("ALL ENGINE TESTS PASSED")
