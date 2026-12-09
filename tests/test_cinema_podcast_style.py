#!/usr/bin/env python3
"""Unit & integration tests for v13.2.0 `--style cinema_podcast_coral` Style Pack,
Dynamic Transcript-First Routing, Anti-Dead-Black Tension Breath Card, Graceful rvm-matte
& HyperFrames Fallback, and 7-track FilmCraft `.fcproj` spec validation.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "engine"))
sys.path.insert(0, str(SKILL_ROOT / "scripts" / "vendor" / "ovs_core" / "scripts" / "apps" / "craft-handoff" / "tools"))

import cinema_podcast_engine as cp  # noqa: E402
import fc_build  # noqa: E402


def _make_arbitrary_podcast_beats() -> list[dict]:
    """Unrelated Vietnamese podcast storytelling script (proves ZERO hardcoded demo strings)."""
    return [
        {"beat_id": "B01", "start_s": 0.0, "end_s": 3.0, "duration_s": 3.0, "emotion_role": "HOOK", "headline_text": "Vậy Kỷ Luật", "subtitle_text": "Vậy kỷ luật thực ra là làm những điều bạn không muốn."},
        {"beat_id": "B02", "start_s": 3.0, "end_s": 6.2, "duration_s": 3.2, "emotion_role": "BUILDUP", "headline_text": "Thế Giới Hôm Nay", "subtitle_text": "Chúng ta đang sống trong thời đại ai cũng thích dễ dàng."},
        {"beat_id": "B03", "start_s": 6.2, "end_s": 9.2, "duration_s": 3.0, "emotion_role": "TENSION", "headline_text": "Điều Quan Trọng", "subtitle_text": "Nhưng sự thật quan trọng nhất không nằm ở cảm hứng nhất thời."},
        {"beat_id": "B04", "start_s": 9.2, "end_s": 13.0, "duration_s": 3.8, "emotion_role": "PROOF", "list_index": 1, "headline_text": "Đọc Sách Chạy Bộ", "subtitle_text": "Bước 1 dậy sớm, chạy bộ, đọc sách và làm việc sâu mỗi sáng."},
        {"beat_id": "B05", "start_s": 13.0, "end_s": 16.6, "duration_s": 3.6, "emotion_role": "PAYOFF", "headline_text": "Vượt Qua Khó Chịu", "subtitle_text": "Chính khoảnh khắc vượt qua sự khó chịu sẽ định hình con người bạn."},
        {"beat_id": "B06", "start_s": 16.6, "end_s": 19.8, "duration_s": 3.2, "emotion_role": "CTA", "headline_text": "Phương Tiện Hay Đích", "subtitle_text": "Với bạn kỷ luật là phương tiện hay mục đích cuối cùng?"},
    ]


def test_style_pack_files_and_preset() -> None:
    for rel in (
        "styles/cinema_podcast_coral/manifest.json",
        "styles/cinema_podcast_coral/style_dna.md",
        "styles/cinema_podcast_coral/preset.json",
        "styles/cinema_podcast_coral/rules.md",
        "styles/cinema_podcast_coral/adapter.py",
        "engine/cinema_podcast_engine.py",
    ):
        assert (SKILL_ROOT / rel).is_file(), f"Missing {rel}"
    cfg = cp.load_cinema_podcast_preset()
    assert cfg["style_id"] == "cinema_podcast_coral"
    assert cfg["palette"]["coral_serif"] == "#E0634D"
    assert cfg["palette"]["coral_plate_top"] == "#F85A41"
    assert cfg["timing"]["broll_montage_clip_s"] == 0.80
    assert cfg["master_gate_overrides"]["forbid_dead_black_frame_s"] == 0.30
    print("[PASS] cinema_podcast_coral Style Pack files & locked DNA preset")


def test_dynamic_routing_anti_dead_black_and_svg_depth() -> None:
    beats = _make_arbitrary_podcast_beats()
    fake_clips = [Path(f"/tmp/fake_{i}.mp4") for i in range(4)]
    plan = cp.plan_cinema_podcast_timeline(beats, depth_mode="behind_head_matte", broll_clips=fake_clips)

    assert len(plan["broll_montage"]) == 4, plan["broll_montage"]
    assert len(plan["depth_serif_track"]) == 1 and plan["depth_serif_track"][0]["component"] == "cp_depth_serif_stack"
    plate_comps = {p["component"] for p in plan["plates_track"]}
    assert "cp_tension_breath_card" in plate_comps
    assert "cp_coral_statement_plate" in plate_comps
    assert "cp_coral_whip_wipe" in plate_comps
    assert len(plan["rack_focus_times"]) >= 2

    # Verify Tension Breath Card has warm charcoal gradient + anchor word (NEVER raw #000000 dead black!)
    tb = next(p for p in plan["plates_track"] if p["component"] == "cp_tension_breath_card")
    tb_html = cp.build_cinema_podcast_html(tb)
    assert "radial-gradient" in tb_html and "#E0634D" in tb_html

    # Verify Behind-Head Depth Serif uses inline SVG gradient (zero Chromium -webkit-background-clip bug, zero demo leak!)
    ds_html = cp.build_cinema_podcast_html(plan["depth_serif_track"][0])
    assert "<linearGradient" in ds_html and "<feGaussianBlur" in ds_html
    assert "-webkit-background-clip" not in ds_html
    assert "Playfair Display" in ds_html
    for leaked in ("Overpowers", "Xưởng Media", "Disciplina", "PROMPT"):
        assert leaked not in ds_html, f"Hardcoded demo string leaked: {leaked}"
    print("[PASS] cinema_podcast_coral dynamic routing, anti-dead-black breath card & inline SVG depth")


def test_graceful_rvm_fallback_and_fcproj_validation() -> None:
    beats = _make_arbitrary_podcast_beats()
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        aroll = tmp / "aroll.mp4"
        wav = tmp / "mix.wav"
        tiny_mov = tmp / "ov.mov"
        beats_p = tmp / "beats.json"
        beats_p.write_text(json.dumps({"beats": beats}, ensure_ascii=False, indent=2), encoding="utf-8")

        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=0x1e293b:s=360x640:r=30:d=3.0",
             "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=3.0",
             "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(aroll)],
            check=True,
        )
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=220:sample_rate=48000:duration=3.0", "-c:a", "pcm_s16le", str(wav)],
            check=True,
        )
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=black@0.0:s=360x640:r=30:d=1.5,format=rgba", "-c:v", "qtrle", "-pix_fmt", "argb", str(tiny_mov)],
            check=True,
        )

        # Graceful fallback via composer CLI when rvm-matte & hyperframes are missing
        env = dict(os.environ)
        env["RVM_MATTE_BIN"] = "/nonexistent/rvm-matte"
        env["HYPERFRAMES_BIN"] = "/bin/false"
        pr = subprocess.run(
            [
                sys.executable, str(SKILL_ROOT / "engine" / "composer.py"),
                "--style", "cinema_podcast_coral", "--mode", "filmcraft+hyperframes",
                "--input", str(aroll), "--beats", str(beats_p), "--audio-mix", str(wav),
                "--out", str(tmp / "cp.mp4"), "--dry-run",
            ],
            capture_output=True, text=True, env=env, timeout=30,
        )
        assert pr.returncode == 0, pr.stderr
        j = json.loads(pr.stdout)
        assert j["style"] == "cinema_podcast_coral"
        assert j["depth_mode"] == "upper_clear_dual_font"
        assert j["rvm_fallback_triggered"] is True
        assert j["hyperframes_fallback_triggered"] is True
        assert "V4_Person_Matte_FG" not in j["tracks"]

        # Validate 7-track FilmCraft .fcproj spec via fc_build.validate()
        plan = cp.plan_cinema_podcast_timeline(beats[:4], depth_mode="behind_head_matte", broll_clips=[aroll, aroll])
        for it in plan["depth_serif_track"] + plan["front_typo_track"] + plan["plates_track"]:
            it["mov_path"] = str(tiny_mov)
        spec = cp.build_cinema_podcast_craft_spec(
            name="Test_CinemaPodcast_7Track", input_video=aroll, plan=plan, audio_mix_wav=wav, depth_matte_mov=tiny_mov, fps=60.0,
        )
        unsup = fc_build.validate(spec)
        assert unsup == [], f"Unsupported keys in cinema_podcast craft spec: {unsup}"
        tnames = [t["name"] for t in spec["tracks"]]
        assert "V1_Aroll_Reframe" in tnames and "V5_Kinetic_Typo_Front" in tnames and "A1_Master_Audio" in tnames
        print(f"[PASS] Graceful rvm-matte & HyperFrames fallback + fc_build validated ({len(tnames)} tracks)")


if __name__ == "__main__":
    test_style_pack_files_and_preset()
    test_dynamic_routing_anti_dead_black_and_svg_depth()
    test_graceful_rvm_fallback_and_fcproj_validation()
    print("ALL CINEMA PODCAST STYLE TESTS PASSED")
