#!/usr/bin/env python3
"""Unit & integration tests for v13.1.0 `--style neon_hud_tutorial` Style Pack,
Multi-Style Router, Dynamic Transcript-First Routing, Graceful rvm-matte & HyperFrames Fallback,
and 8-track FilmCraft `.fcproj` spec validation.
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

import composer  # noqa: E402
import fc_build  # noqa: E402
import neon_hud_engine as nh  # noqa: E402


def _make_arbitrary_tutorial_beats() -> list[dict]:
    """Completely unrelated Vietnamese tutorial transcript (proves ZERO hardcoded demo strings)."""
    return [
        {
            "beat_id": "B01",
            "start_s": 0.0,
            "end_s": 2.8,
            "duration_s": 2.8,
            "emotion_role": "HOOK",
            "headline_text": "Landing Page Tự Động",
            "subtitle_text": "Phía trên là trang bán hàng chốt đơn tự động mình vừa triển khai.",
            "text_anim_style": "vertical_kinetic_stack",
        },
        {
            "beat_id": "B02",
            "start_s": 2.8,
            "end_s": 5.6,
            "duration_s": 2.8,
            "emotion_role": "HOOK",
            "headline_text": "3 Mẫu Nháp Gốc",
            "subtitle_text": "Phía dưới là 3 ảnh bản nháp chụp vội trên giấy ghi chú.",
            "text_anim_style": "multi_size_editorial_stack",
        },
        {
            "beat_id": "B03",
            "start_s": 5.6,
            "end_s": 8.4,
            "duration_s": 2.8,
            "emotion_role": "BUILDUP",
            "headline_text": "Minh · Growth Lab",
            "subtitle_text": "Và mình là Minh, hiện đang làm sản phẩm tại Growth Lab.",
            "text_anim_style": "clip_path_mask_reveal",
        },
        {
            "beat_id": "B04",
            "start_s": 8.4,
            "end_s": 11.4,
            "duration_s": 3.0,
            "emotion_role": "TENSION",
            "headline_text": "Chậm · Sai sót · Mất khách",
            "subtitle_text": "Rất nhiều đội nhóm gặp lỗi chậm, sai sót và mất khách liên tục.",
            "text_anim_style": "polarity_rapid_font_swap",
        },
        {
            "beat_id": "B05",
            "start_s": 11.4,
            "end_s": 15.6,
            "duration_s": 4.2,
            "emotion_role": "PROOF",
            "headline_text": "Quy Trình 3 Bước",
            "subtitle_text": "Mình đã đóng gói quy trình 3 bước tự động hóa như sau.",
            "text_anim_style": "before_after_odometer",
        },
        {
            "beat_id": "B06",
            "start_s": 15.6,
            "end_s": 19.6,
            "duration_s": 4.0,
            "emotion_role": "PROOF",
            "list_index": 1,
            "headline_text": "01 · Chuẩn hóa Dữ liệu",
            "subtitle_text": "Bước 1, gom toàn bộ câu hỏi khách hàng, lọc ý chính, và chuẩn hóa bảng biểu.",
            "text_anim_style": "tactile_paper_card_slide",
        },
        {
            "beat_id": "B07",
            "start_s": 19.6,
            "end_s": 24.0,
            "duration_s": 4.4,
            "emotion_role": "PROOF",
            "list_index": 2,
            "headline_text": "02 · So sánh Tốc độ",
            "subtitle_text": "Bước 2, so sánh trước và sau khi nối luồng phản hồi tự động.",
            "text_anim_style": "brush_highlight_3font",
        },
        {
            "beat_id": "B08",
            "start_s": 24.0,
            "end_s": 28.0,
            "duration_s": 4.0,
            "emotion_role": "PAYOFF",
            "list_index": 3,
            "headline_text": "03 · Góc quay Trực quan",
            "subtitle_text": "Bước 3, quay màn hình theo góc quay điện ảnh rõ từng thao tác.",
            "text_anim_style": "smoky_halo_ink_sweep",
        },
        {
            "beat_id": "B09",
            "start_s": 28.0,
            "end_s": 31.2,
            "duration_s": 3.2,
            "emotion_role": "PAYOFF",
            "headline_text": "Checklist Triển Khai",
            "subtitle_text": "Mình đã tổng hợp trọn bộ file tài liệu checklist để bạn áp dụng ngay.",
            "text_anim_style": "blur_in_glow",
        },
        {
            "beat_id": "B10",
            "start_s": 31.2,
            "end_s": 34.5,
            "duration_s": 3.3,
            "emotion_role": "CTA",
            "headline_text": 'Bình luận "CHECKLIST"',
            "subtitle_text": 'Hãy bình luận "CHECKLIST" ở bên dưới để mình gửi tặng ngay nhé.',
            "text_anim_style": "handwritten_script_glow",
        },
    ]


def test_style_pack_assets_and_preset_v51() -> None:
    for rel in (
        "styles/neon_hud_tutorial/style_dna.md",
        "styles/neon_hud_tutorial/FRAME.md",
        "styles/neon_hud_tutorial/editor_dna.yaml",
        "presets/neon_hud_tutorial.json",
        "engine/neon_hud_engine.py",
    ):
        assert (SKILL_ROOT / rel).is_file(), f"Missing {rel}"

    cfg = nh.load_neon_hud_preset()
    assert cfg["style_id"] == "neon_hud_tutorial"
    assert cfg["palette"]["accent_lime"] == "#D8FA04"
    assert cfg["palette"]["hud_glass"] == "#14130D"
    assert cfg["timing_v5_1"]["bumper_duration_ms"] == 1000
    assert cfg["timing_v5_1"]["camera_scale_kick_duration_s"] == 0.34
    assert cfg["timing_v5_1"]["camera_scale_kick_amplitude"] == 0.030
    assert cfg["audio"]["target_lufs"] == -14.0
    assert "editorial_pinterest" in composer.VALID_STYLES and "neon_hud_tutorial" in composer.VALID_STYLES
    print("[PASS] neon_hud_tutorial Style Pack files, V5.1 preset locks & router choices")


def test_dynamic_transcript_first_routing_zero_hardcode() -> None:
    beats = _make_arbitrary_tutorial_beats()
    # Tight headroom probe: crown_y at 35% of 1280 = 448 -> 672px on 1080x1920 -> HUD ceiling <= 656px
    probe = {"width": 720, "height": 1280, "face_box": {"x": 200, "y": 540, "w": 260, "h": 260, "crown_y": 448}}
    plan = nh.plan_neon_hud_timeline(beats, probe=probe, cta_depth_mode="behind_head_matte")

    assert plan["headroom"]["crown_y"] == 672
    assert plan["headroom"]["hud_max_bottom_px"] <= 656, plan["headroom"]

    all_hud = plan["hud_track_a"] + plan["hud_track_b"]
    by_bid = {it["beat_id"]: it for it in all_hud}

    assert by_bid["B01"]["component"] == "nh_hero_product_card"
    assert by_bid["B02"]["component"] == "nh_before_3photos"
    assert by_bid["B03"]["component"] == "nh_speaker_id_hud"
    assert by_bid["B03"]["params"]["speaker_name"] == "Minh"
    assert "Growth Lab" in by_bid["B03"]["params"]["speaker_org"]
    assert by_bid["B04"]["component"] == "nh_pain_split_inspector"
    assert by_bid["B05"]["component"] == "nh_sysboot_roadmap"
    assert by_bid["B06"]["component"] == "nh_prompt_terminal"
    assert by_bid["B07"]["component"] == "nh_before_after_slider"
    assert by_bid["B08"]["component"] == "nh_cinema_viewfinder"
    assert plan["resource_morph"] is not None and plan["resource_morph"]["component"] == "nh_cta_pdf_morph"
    assert by_bid["B10"]["component"] == "nh_cta_depth_100"
    assert by_bid["B10"]["params"]["cta_keyword"] == "CHECKLIST"

    # Roadmap cards dynamically inherited real step titles (zero hardcoded demo titles!)
    rm_titles = [c["title"] for c in by_bid["B05"]["params"]["roadmap_cards"]]
    assert any("Chuẩn hóa" in t for t in rm_titles), rm_titles
    assert any("So sánh" in t for t in rm_titles), rm_titles

    # Verify 3 breathing bumpers (NO.1, NO.2, NO.3) cycling diagonal_sweep -> shutter_split -> hyper_zoom + T1 + T5
    bumpers = [t for t in plan["transitions"] if t["component"] == "nh_chapter_bumper"]
    assert len(bumpers) == 3, bumpers
    assert [b["params"]["enter_style"] for b in bumpers] == ["diagonal_sweep", "shutter_split", "hyper_zoom"]
    assert all(0.95 <= b["duration_s"] <= 1.05 for b in bumpers), bumpers
    # Self-intro B03 [5.6..8.4] MUST NOT overlap any bumper
    for bmp in bumpers:
        assert not (bmp["start_s"] < 8.4 and bmp["end_s"] > 5.6), f"Bumper collided with speaker intro: {bmp}"

    tr_comps = {t["component"] for t in plan["transitions"]}
    assert "T1_rgb_aberration" in tr_comps and "T5_asymmetric_flash" in tr_comps

    # Verify generated HTML contains dynamic CTA keyword & inline SVG (no Chromium text-clip bug, no leaked demo strings)
    with tempfile.TemporaryDirectory() as td:
        assets = nh.discover_client_assets(None, Path(td))
        cta_html = nh.build_neon_hud_component_html(by_bid["B10"], assets)
        assert "CHECKLIST" in cta_html
        assert "<linearGradient" in cta_html and "<feGaussianBlur" in cta_html
        assert "-webkit-background-clip" not in cta_html
        for leaked in ("Overpowers", "Xưởng Media", "Giả trân", "PROMPT"):
            assert leaked not in cta_html, f"Demo string leaked into dynamic CTA HTML: {leaked}"
    print("[PASS] Dynamic Transcript-First routing, headroom clamp & zero hardcoded demo leakage")


def test_graceful_rvm_matte_fallback_and_cli_dry_run() -> None:
    beats = _make_arbitrary_tutorial_beats()
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        aroll = tmp / "aroll.mp4"
        wav = tmp / "mix.wav"
        beats_p = tmp / "beats.json"
        beats_p.write_text(json.dumps({"beats": beats}, ensure_ascii=False, indent=2), encoding="utf-8")

        subprocess.run(
            [
                "ffmpeg", "-y", "-loglevel", "error",
                "-f", "lavfi", "-i", "color=c=0x1e293b:s=360x640:r=30:d=3.0",
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=3.0",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(aroll),
            ],
            check=True,
        )
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=220:sample_rate=48000:duration=3.0", "-c:a", "pcm_s16le", str(wav)],
            check=True,
        )

        # 1) Missing rvm-matte & missing hyperframes via env -> graceful fallback in composer CLI dry-run!
        env = dict(os.environ)
        env["RVM_MATTE_BIN"] = "/nonexistent/rvm-matte"
        env["HYPERFRAMES_BIN"] = "/bin/false"
        pr_hf = subprocess.run(
            [
                sys.executable, str(SKILL_ROOT / "engine" / "composer.py"),
                "--style", "neon_hud_tutorial", "--mode", "filmcraft+hyperframes",
                "--input", str(aroll), "--beats", str(beats_p), "--audio-mix", str(wav),
                "--out", str(tmp / "nh_hf.mp4"), "--dry-run",
            ],
            capture_output=True, text=True, env=env, timeout=30,
        )
        assert pr_hf.returncode == 0, pr_hf.stderr
        j = json.loads(pr_hf.stdout)
        assert j["style"] == "neon_hud_tutorial"
        assert j["cta_depth_mode"] == "upper_hud_fallback"
        assert j["rvm_fallback_triggered"] is True
        assert j["hyperframes_fallback_triggered"] is True
        assert "V5_CTA_Person_Matte" not in j["tracks"]
        assert "V3_HUD_Track_A" in j["tracks"] and "V7_Calibrated_Transitions" in j["tracks"]

        # 2) Verify Upper-HUD fallback HTML renders cleanly
        plan_fb = nh.plan_neon_hud_timeline(beats, cta_depth_mode="upper_hud_fallback")
        cta_fb = next(x for x in (plan_fb["hud_track_a"] + plan_fb["hud_track_b"]) if x["beat_id"] == "B10")
        assert cta_fb["component"] == "nh_cta_upper_fallback"
        assets = nh.discover_client_assets(None, tmp)
        fb_html = nh.build_neon_hud_component_html(cta_fb, assets)
        assert "CHECKLIST" in fb_html and "PDF" in fb_html

        # 3) Verify default --style remains editorial_pinterest (100% backward compatible!)
        pr_def = subprocess.run(
            [
                sys.executable, str(SKILL_ROOT / "engine" / "composer.py"),
                "--input", str(aroll), "--beats", str(beats_p),
                "--out", str(tmp / "ed_def.mp4"), "--preview-sample", "--dry-run",
            ],
            capture_output=True, text=True, timeout=30,
        )
        assert pr_def.returncode == 0, pr_def.stderr
        assert "-color_range tv" in pr_def.stdout and "-t 15.0" in pr_def.stdout

        # 4) Validate 8-track FilmCraft .fcproj spec via fc_build.validate()
        tiny_mov = tmp / "ov.mov"
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=black@0.0:s=360x640:r=30:d=1.5,format=rgba", "-c:v", "qtrle", "-pix_fmt", "argb", str(tiny_mov)],
            check=True,
        )
        plan_full = nh.plan_neon_hud_timeline(beats[:4], cta_depth_mode="behind_head_matte")
        for it in plan_full["hud_track_a"] + plan_full["hud_track_b"] + plan_full["transitions"]:
            it["mov_path"] = str(tiny_mov)
        if plan_full.get("resource_morph"):
            plan_full["resource_morph"]["mov_path"] = str(tiny_mov)
        spec = nh.build_neon_hud_craft_spec(
            name="Test_NeonHUD_8Track", input_video=aroll, plan=plan_full,
            audio_mix_wav=wav, hero_video=aroll, cta_matte_mov=tiny_mov, fps=60.0,
        )
        unsup = fc_build.validate(spec)
        assert unsup == [], f"Unsupported keys in neon_hud craft spec: {unsup}"
        tnames = [t["name"] for t in spec["tracks"]]
        assert "V1_Aroll" in tnames and "V3_HUD_Track_A" in tnames and "A1_Master_Audio" in tnames
        print(f"[PASS] Graceful rvm-matte & HyperFrames fallback, default style preserved & fc_build validated ({len(tnames)} tracks)")


if __name__ == "__main__":
    test_style_pack_assets_and_preset_v51()
    test_dynamic_transcript_first_routing_zero_hardcode()
    test_graceful_rvm_matte_fallback_and_cli_dry_run()
    print("ALL NEON HUD STYLE TESTS PASSED")
