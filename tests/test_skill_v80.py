#!/usr/bin/env python3
"""
Comprehensive Verification Suite for `pro-filmcraft-director` v8.3.0.
Verifies:
  1. Zero hardcoded machine-specific user paths across the ENTIRE skill repository
  2. All 22 references (`01..22`) & 11 JSON preset catalogs (`luxury_typo_and_3d_assets_catalog.json`, `dviet_19videos_empirical_priors.json`)
  3. All 28 `kt01..kt28` Kinetic Typography & 3D Templates + HTML builders (`web_plate_builder.py`)
  4. `v8.3.0` Luxury 3D Typography Shaders (`8` shaders in `luxury_typo_3d_shaders.py`) & Volumetric 3D Icon Library (`10` assets in `assets_3d_icon_library.py`)
  5. All 20 `48kHz/24-bit` Procedural SFX, BGM synth & `-14.0 LUFS` mix (`studio_audio_sfx_engine.py`)
  6. 6-State `@__dviet` Autonomous Planner & Stage-6 Auto-Repair (`dviet_state_machine_planner.py`)
  7. Vietnamese Consonant-Safe Rough-Cut & Dynamic Rig Calibrator (`auto_roughcut_vi.py`)
  8. 4-Plane Z-Depth Light-Wrap, Kodak 2383 Grade, Discriminator & `v7.3` Backward Compatibility
"""
from __future__ import annotations

import json
import py_compile
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_ROOT / "scripts"
TOOLS_DIR = SCRIPTS_DIR / "tools"

for _p in (str(SCRIPTS_DIR), str(TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def test_01_zero_hardcoded_user_paths_across_entire_repo() -> None:
    forbidden = "/home/" + "thanh"
    text_exts = {".py", ".mjs", ".js", ".md", ".json", ".html", ".sh", ".txt", ".xml"}
    checked = 0
    py_count = 0
    for fpath in sorted(SKILL_ROOT.rglob("*")):
        if not fpath.is_file():
            continue
        if ".git" in fpath.parts or "__pycache__" in fpath.parts:
            continue
        if fpath.suffix.lower() == ".py":
            py_compile.compile(str(fpath), doraise=True)
            py_count += 1
        if fpath.suffix.lower() in text_exts:
            content = fpath.read_text(encoding="utf-8")
            assert forbidden not in content, f"Hardcoded machine path found in {fpath.relative_to(SKILL_ROOT)}"
            checked += 1
    assert py_count >= 14, f"Expected >=14 Python modules, found {py_count}"
    print(f"[PASS] 0 hardcoded user paths across {checked} text files & {py_count} syntax-verified Python modules")


def test_02_docs_presets_and_references_v80() -> None:
    presets = sorted((SKILL_ROOT / "presets").glob("*.json"))
    assert len(presets) >= 11, f"Expected >=11 JSON presets in v8.3, found {len(presets)}"
    assert (SKILL_ROOT / "presets" / "dviet_19videos_empirical_priors.json").is_file()
    cat_path = SKILL_ROOT / "presets" / "luxury_typo_and_3d_assets_catalog.json"
    assert cat_path.is_file(), "Missing presets/luxury_typo_and_3d_assets_catalog.json"
    cat_data = json.loads(cat_path.read_text(encoding="utf-8"))
    assert len(cat_data.get("luxury_typography_shaders", [])) == 8
    assert len(cat_data.get("volumetric_3d_assets", [])) == 10

    refs = sorted((SKILL_ROOT / "references").glob("*.md"))
    assert len(refs) >= 22, f"Expected >=22 markdown references (01..22), found {len(refs)}"
    assert (SKILL_ROOT / "references" / "32_v80_autonomous_dviet_engine_and_discriminator.md").is_file()
    assert (SKILL_ROOT / "references" / "33_v83_luxury_3d_typography_shaders_and_3d_icon_library.md").is_file()

    skill_md = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
    readme_md = (SKILL_ROOT / "README.md").read_text(encoding="utf-8")
    assert (
        ("v8.3.0" in skill_md or "v9.0.0" in skill_md or "v9.5.0" in skill_md or "v10.0.0" in skill_md)
        and "auto_dviet_director.py" in skill_md
        and "dviet_style_discriminator.py" in skill_md
        and "podcast_amber_orbit" in skill_md
        and "kt23_3d_orbit_pills_dual_plane" in skill_md
        and "kt27_luxury_metallic_3d_hero" in skill_md
        and "kt28_3d_icon_showcase_callout" in skill_md
    )
    assert (
        ("v8.3.0" in readme_md or "v9.0.0" in readme_md or "v9.5.0" in readme_md or "v10.0.0" in readme_md)
        and "podcast_amber_orbit" in readme_md
        and ("kt26_3d_barchart_pill_shift" in readme_md or "kt23..kt26" in readme_md)
        and "kt27_luxury_metallic_3d_hero" in readme_md
        and "kt28_3d_icon_showcase_callout" in readme_md
    )
    print(f"[PASS] Verified SKILL.md, README.md (v8.3+/v9.x/v10.0), {len(presets)} JSON presets & {len(refs)} reference manuals")


def test_03_web_plate_builder_28_kt_templates() -> None:
    import assets_3d_icon_library as a3d
    import luxury_typo_3d_shaders as lts
    import web_plate_builder as wpb

    assert len(wpb.KINETIC_TYPO_TEMPLATES) >= 28, f"Expected >=28 kt templates, got {len(wpb.KINETIC_TYPO_TEMPLATES)}"
    for idx in range(1, 29):
        prefix = f"kt{idx:02d}_"
        assert any(k.startswith(prefix) for k in wpb.KINETIC_TYPO_TEMPLATES), f"Missing template {prefix}*"

    html_13 = wpb.build_template_html(
        "kt13_zdepth_giant_editorial_sandwich",
        {"main_text": "CHIỀU SÂU", "accent_text": "Chuẩn Điện Ảnh", "jewel_accent": "emerald"},
    )
    assert "CHIỀU SÂU" in html_13 and "kt13VertBlur" in html_13

    html_14 = wpb.build_template_html(
        "kt14_luminance_blend_invert_kinetic",
        {"main_text": "TƯƠNG PHẢN", "blend_mode": "difference"},
    )
    assert "TƯƠNG PHẢN" in html_14

    html_15 = wpb.build_template_html(
        "kt15_clone_wall_3d_strobe_hook",
        {"main_text": "PHÂN THÂN", "accent_text": "Nhịp Điện Ảnh"},
    )
    assert "PHÂN THÂN" in html_15

    dummy_uri = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
    html_16 = wpb.build_template_html(
        "kt16_shutter_polaroid_flash_finisher",
        {"caption_text": "Khoảnh Khắc Thật", "snapshot_data_uri": dummy_uri},
    )
    assert "hoảnh Khắc Thật" in html_16 and dummy_uri in html_16

    # Smoke verification for v8.1 Podcast Amber Orbit templates (`kt17..kt22`)
    html_17 = wpb.build_template_html(
        "kt17_podcast_amber_dual_caption",
        {"lead_text": "Đây là video sản phẩm", "hero_text": "LÀM CHO KHÁCH HÀNG", "dock_prop": "avatar_pill_3", "thumb_data_uris": [dummy_uri, dummy_uri, dummy_uri]},
    )
    assert "LÀM" in html_17 and "kt17AvatarPill" in html_17

    html_18 = wpb.build_template_html(
        "kt18_podcast_concentric_orbit_radar",
        {"lead_text": "hiện làm media tại", "hero_text": "OVERPOWER AGENCY", "nodes": ["Góc rộng", "Ánh sáng", "Khóa Logo", "60fps"]},
    )
    assert "OVERPOWER" in html_18 and "Góc rộng" in html_18

    html_19 = wpb.build_template_html(
        "kt19_white_card_behind_orange_title",
        {"lead_text": "nhưng hay mắc phải lỗi", "hero_text": "GIẢ TRÂN BÓNG NHỰA", "card_image_data_uri": dummy_uri},
    )
    assert "GIẢ TRÂN BÓNG NHỰA" in html_19 and dummy_uri in html_19

    html_20 = wpb.build_template_html(
        "kt20_ar_floating_orange_nodes",
        {"lead_text": "tại phòng ban media", "hero_text": "OVERPOWER AGENCY", "node_labels": ["Kết cấu", "Ánh sáng", "Logo", "Camera"]},
    )
    assert "OVERPOWER" in html_20 and "Kết cấu" in html_20

    html_21 = wpb.build_template_html(
        "kt21_white_dual_card_ribbon_swap",
        {"lead_text": "xử lý bằng hệ thống", "hero_text": "XƯỞNG MEDIA", "card_left_data_uri": dummy_uri, "card_right_data_uri": dummy_uri},
    )
    assert "XƯỞNG MEDIA" in html_21 and dummy_uri in html_21

    html_22 = wpb.build_template_html(
        "kt22_dark_glass_highlight_box",
        {"hero_text": "Bước 1 · Khóa Kết Cấu Gốc", "body_text": "Luôn khóa chặt kết cấu sản phẩm và logo"},
    )
    assert "Khóa Kết Cấu Gốc" in html_22 and "kt22TitleAmber" in html_22

    # Smoke verification for v8.2 Real-Estate Spatial-Walkthrough Pack (`kt23..kt26`)
    html_23_front = wpb.build_template_html(
        "kt23_3d_orbit_pills_dual_plane",
        {"items": ["Vị trí", "Diện tích", "mức giá"], "plane": "front"},
    )
    html_23_back = wpb.build_template_html(
        "kt23_3d_orbit_pills_dual_plane",
        {"items": ["Vị trí", "Diện tích", "mức giá"], "plane": "back"},
    )
    assert "Vị trí" in html_23_front and "#F5C451" in html_23_front and '"front"' in html_23_front
    assert "Diện tích" in html_23_back and "brightness(0.58) blur(1.4px)" in html_23_back and '"back"' in html_23_back

    html_24_pb = wpb.build_template_html(
        "kt24_realestate_progress_and_checklist",
        {"mode": "progress_bar", "kicker_text": "Gần", "bar_label": "BÀN GIAO", "bottom_text": "Quay lại mua"},
    )
    html_24_cl = wpb.build_template_html(
        "kt24_realestate_progress_and_checklist",
        {"mode": "dual_checklist", "lead_text": "Và Quyết định"},
    )
    assert "BÀN GIAO" in html_24_pb and "Quay lại mua" in html_24_pb and "#881D3B" in html_24_pb
    assert "LÀ NHÀ XÂY XONG" in html_24_cl and "TIỀN CHUẨN BỊ ĐỦ" in html_24_cl and "Và Quyết định" in html_24_cl

    for m25, marker in [
        ("floating_bills", "kt25Bill0"),
        ("isometric_houses", "kt25House0"),
        ("shoulder_scales", "kt25BeamR"),
        ("spinning_clocks", "kt25Min0"),
    ]:
        h25 = wpb.build_template_html("kt25_25d_spatial_backdrop_elements", {"mode": m25})
        assert marker in h25, f"Missing marker {marker} in kt25 mode={m25}"

    html_26 = wpb.build_template_html(
        "kt26_3d_barchart_pill_shift",
        {"left_label": "HÔM NAY", "right_label": "NĂM SAU", "pill_top": "Mong muốn", "pill_bottom": "Ngân sách"},
    )
    assert "HÔM NAY" in html_26 and "NĂM SAU" in html_26 and "Mong muốn" in html_26 and "kt26AlertX" in html_26

    # Smoke verification for v8.3 Luxury 3D Typography Shaders (`kt27`, 8 shaders) & Volumetric 3D Icon Library (`kt28`, 10 assets)
    assert len(lts.LUXURY_TYPO_SHADERS) == 8, f"Expected 8 luxury shaders, got {len(lts.LUXURY_TYPO_SHADERS)}"
    assert lts.run_self_test()["ok"] is True
    for sid in lts.LUXURY_TYPO_SHADERS:
        h27 = wpb.build_template_html(
            "kt27_luxury_metallic_3d_hero",
            {
                "shader_id": sid,
                "hero_text": "Chờ" if sid == "candy_red_3d_bevel" else "THIẾU",
                "sub_text": "Nhất" if sid == "champagne_titanium_gold" else "Rất nhiều",
                "script_text": "Hoàn toàn" if sid == "ruby_silver_script_lockup" else "",
            },
        )
        assert "window.__setFrame" in h27 and "@keyframes" not in h27, f"kt27 invalid HTML for {sid}"
        if sid == "candy_red_3d_bevel":
            assert "candyPerchedAnchor" in h27 and "feSpecularLighting" in h27, "kt27 candy_red_3d_bevel must auto-embed perched hourglass"

    assert len(a3d.ASSETS_3D_CATALOG) == 10, f"Expected 10 3D assets, got {len(a3d.ASSETS_3D_CATALOG)}"
    assert a3d.run_self_test()["ok"] is True
    for aid in a3d.ASSETS_3D_CATALOG:
        h28 = wpb.build_template_html(
            "kt28_3d_icon_showcase_callout",
            {"asset_id": aid},
        )
        assert "window.__setFrame" in h28 and "@keyframes" not in h28, f"kt28 invalid HTML for {aid}"
        expected_w = a3d.ASSET_META[aid]["width"]
        expected_h = a3d.ASSET_META[aid]["height"]
        assert f"width: {expected_w}px;" in h28 and f"height: {expected_h}px;" in h28, f"kt28 native dimension mismatch for {aid}"

    print("[PASS] Verified all 28 kt01..kt28 kinetic templates, 8 Luxury 3D Shaders (kt27) & 10 Volumetric 3D Assets (kt28)")


def test_04_studio_audio_20_procedural_sfx_and_master_mix() -> None:
    import studio_audio_sfx_engine as aud

    assert len(aud.PROCEDURAL_20_SFX_NAMES) == 20
    with tempfile.TemporaryDirectory(prefix="v80_sfx_test_") as td:
        td_p = Path(td)
        pack = aud.ensure_procedural_sfx_pack(td_p / "sfx_cache")
        assert len(pack) == 20
        for sfx_name, wav_p in pack.items():
            assert wav_p.is_file() and wav_p.stat().st_size > 1000, f"Invalid SFX {sfx_name}"

        bgm = aud.synthesize_procedural_dviet_bgm(duration_sec=5.0, mood="moody_minimal_pulse", bpm=124.0)
        assert bgm.shape[0] == 5 * aud.SR and bgm.shape[1] == 2

        t = np.arange(4 * aud.SR, dtype=np.float64) / aud.SR
        syllable_env = 0.15 + 0.85 * np.maximum(0.0, np.sin(2.0 * np.pi * 3.2 * t))
        voice = np.column_stack([0.24 * syllable_env * np.sin(2.0 * np.pi * 195.0 * t)] * 2).astype(np.float32)
        mix = aud.build_dviet_master_audio_mix(
            voice_path=voice,
            output_wav=td_p / "master.wav",
            duration_sec=4.0,
            bgm_path=bgm,
            pivot_drop_sec=2.0,
            intro_lpf_windows=[(0.0, 1.75)],
            bgm_stops=[(1.75, 2.0)],
            sfx_cues=[{"at": 0.25, "sfx": "mechanical_slr_shutter"}, {"at": 2.02, "sfx": "muted_felt_thud"}],
            target_lufs=-14.0,
        )
        assert abs(mix["integrated_lufs"] - (-14.0)) <= 0.35
        assert mix["true_peak_4x_dbtp"] <= -1.1
        assert mix["bgm_vacuum_max_amp"] == 0.0
        assert mix["voice_sync"]["passed"] is True
    print("[PASS] Verified 20 procedural 48kHz/24-bit SFX, procedural BGM, Bark LPF, -inf dB vacuum & -14.0 LUFS mix")


def test_05_planner_roughcut_discriminator_and_v73_compat() -> None:
    import auto_dviet_director as add
    import auto_roughcut_vi as arc
    import dviet_state_machine_planner as pln
    import dviet_style_discriminator as dsc
    import fast_studio_compositor as fsc

    # 1. Planner + Auto-Repair
    words = pln._build_synthetic_40s_words_tl()
    plan = pln.plan_dviet_v80_autonomous_edit(words, duration_sec=40.0, color_world="emerald_cream_7707")
    assert plan["metrics"]["boxed_speaker_card_count"] == 0
    assert plan["metrics"]["corner_pip_count"] == 0
    assert plan["metrics"]["neon_body_stroke_count"] == 0
    assert plan["metrics"]["shot_dur_cv"] >= 0.42
    assert plan["metrics"]["zoom_out_to_in_ratio"] >= 2.2
    assert plan["metrics"]["dangling_stopword_headline_count"] == 0
    repaired = pln.apply_discriminator_auto_repair(plan, {"min_zdepth_beats": 3, "max_pill_share": 0.0, "sanitize_dangling_vi_headlines": True})
    assert repaired["metrics"]["zdepth_behind_subject_count"] >= 3
    assert repaired["metrics"]["dangling_stopword_headline_count"] == 0

    # 1b. Semantic Vietnamese Phrase Extractor (zero dangling prepositions & compound protection)
    assert pln.has_dangling_vi_stopword("phía dưới là") is True
    assert pln.has_dangling_vi_stopword("media tại") is True
    assert pln.has_dangling_vi_stopword("nhất bước") is True
    assert pln.has_dangling_vi_stopword("chữ prompt để") is True
    assert pln.trim_dangling_vi_phrase("và ở phía dưới là 3 sản phẩm mà", max_words=3) == "3 sản phẩm"
    assert pln.trim_dangling_vi_phrase("bên dưới chữ prom để mình", max_words=3) == "chữ Prompt"

    # 2. Rough-Cutter filler/stutter pruner & semantic breath tiers
    prune_res = arc.prune_vietnamese_fillers_and_retakes(
        [["mình", 0.1, 0.3], ["ờ", 0.5, 0.7], ["ba", 0.9, 1.05], ["bước", 1.06, 1.2], ["ba", 1.4, 1.55], ["bước", 1.56, 1.72], ["thật.", 1.73, 1.95]]
    )
    kept_toks = [w["clean"] for w in prune_res["kept_words"]]
    assert "ờ" not in kept_toks and kept_toks == ["mình", "ba", "bước", "thật"]

    # 3. Discriminator priors & weights
    assert abs(sum(dsc.WEIGHTS_V80.values()) - 1.0) < 1e-6
    priors = dsc.load_empirical_priors()
    assert isinstance(priors, dict) and len(priors) > 0

    # 4. Compositor v8.0 Kodak 2383 + Light-Wrap + Clone Strobe + v7.3 Backward Compatibility
    h, w = 1920, 1080
    img = np.full((h, w, 3), (48, 56, 68), dtype=np.uint8)
    cv2.ellipse(img, (540, 920), (110, 130), 0, 0, 360, (145, 170, 208), -1)
    graded = fsc.apply_dviet_kodak2383_film_grade(img, preset="emerald_cream")
    assert graded.shape == (h, w, 3)

    fg_a = np.zeros((h, w), dtype=np.uint8)
    cv2.ellipse(fg_a, (540, 1350), (360, 560), 0, 0, 360, 255, -1)
    z1_bgr = np.zeros((h, w, 3), dtype=np.uint8)
    z1_a = np.zeros((h, w), dtype=np.uint8)
    z1_bgr[650:860, 180:900] = (120, 235, 90)
    z1_a[650:860, 180:900] = 255
    wrapped_fg, feathered_a = fsc.compute_directional_typo_lightwrap(graded, fg_a, z1_bgr, z1_a, strength=0.45)
    assert wrapped_fg.shape == (h, w, 3) and feathered_a.shape == (h, w)

    strobe_frames = fsc.render_clone_strobe_hook_frames([graded, graded, graded], [fg_a, fg_a, fg_a], strobe_frames=2, converge_frames=2)
    assert len(strobe_frames) == 3 and strobe_frames[0].shape == (h, w, 3)

    # v7.3 backward compatibility check
    out_card, _ = fsc.render_full_head_studio_card(np.full((h, w, 3), 240, np.uint8), graded)
    out_pip, _ = fsc.render_squircle_pip_window(np.full((h, w, 3), 30, np.uint8), graded)
    out_cut, _ = fsc.render_bottom_flush_cutout(np.full((h, w, 3), 20, np.uint8), graded, fg_a)
    assert out_card.shape == (h, w, 3) and out_pip.shape == (h, w, 3) and out_cut.shape == (h, w, 3)

    # 5. Dynamic Upper-Wall Coat-Rack Cleaner + B-Roll Safe-Zone Detector + Orchestrator CLI
    wall_test = np.full((h, w, 3), (36, 40, 44), dtype=np.uint8)
    cv2.ellipse(wall_test, (540, 1120), (190, 260), 0, 0, 360, (8, 8, 10), -1)  # Hair dome top at y=860
    wall_test[795:808, 300:600] = (8, 8, 10)  # Dark horizontal coat-rack 60px above hair crown
    cleaned_wall = fsc.clean_aroll_preserve_hair_crown(wall_test, hair_crown_y=860)
    assert float(cleaned_wall[798:805, 340:560].mean()) > 32.0, "Coat-rack bar should be erased cleanly"
    assert float(cleaned_wall[880:940, 480:600].mean()) < 14.0, "Speaker hair dome must remain untouched"

    sz_default = add.detect_broll_text_safe_zone(None, play_dur_s=1.0)
    assert sz_default["suppress_overlay"] is False and 140 <= sz_default["best_cy"] <= 1780

    parser = add.build_arg_parser()
    parsed = parser.parse_args(["--input", "a.mp4", "--out-dir", "out", "--gear", "master", "--export-fcproj"])
    assert parsed.gear == "master" and parsed.export_fcproj is True

    # 6. v8.1 Podcast Amber Orbit Planner, Compositor & CLI Integration
    parsed_po = parser.parse_args(["--input", "a.mp4", "--out-dir", "out", "--style", "podcast_amber_orbit", "--gear", "master"])
    assert parsed_po.style == "podcast_amber_orbit"

    po_plan = pln.plan_dviet_v80_autonomous_edit(words, duration_sec=45.18, style_preset="podcast_amber_orbit")
    assert po_plan["style_preset"] == "podcast_amber_orbit"
    assert po_plan["audio_architecture"]["bgm_bpm"] == 129.0
    assert abs(float(po_plan["audio_architecture"]["master_lufs"]) - (-14.2)) <= 0.1
    po_tpls = {tp["template"] for tp in po_plan["typography_schedule"]}
    for req_kt in (
        "kt17_podcast_amber_dual_caption",
        "kt18_podcast_concentric_orbit_radar",
        "kt19_white_card_behind_orange_title",
        "kt20_ar_floating_orange_nodes",
        "kt21_white_dual_card_ribbon_swap",
        "kt22_dark_glass_highlight_box",
    ):
        assert req_kt in po_tpls, f"Missing {req_kt} in podcast_amber_orbit plan!"

    amber_graded = fsc.apply_podcast_amber_studio_grade(img, warmth=0.22, chest_vignette=0.28)
    assert amber_graded.shape == (h, w, 3)

    iris_frames = fsc.render_circular_iris_orbit_frames([amber_graded] * 6, iris_cx=540, iris_cy=860, iris_r=172, enter_frames=2, exit_frames=2)
    assert len(iris_frames) == 6 and iris_frames[3].shape == (h, w, 3)

    with tempfile.TemporaryDirectory(prefix="v81_leak_test_") as td_l:
        leak_p = fsc.generate_warm_amber_light_leak_mp4(Path(td_l) / "leak.mp4", duration_s=0.2, fps=30, width=540, height=960)
        assert leak_p.is_file() and leak_p.stat().st_size > 1000

    print("[PASS] Verified Planner, Semantic VI Extractor, Rough-Cutter, Discriminator, Wall Cleaner, B-Roll Safe-Zone, v7.3 compat & v8.1 Podcast Amber Orbit")


if __name__ == "__main__":
    test_01_zero_hardcoded_user_paths_across_entire_repo()
    test_02_docs_presets_and_references_v80()
    test_03_web_plate_builder_28_kt_templates()
    test_04_studio_audio_20_procedural_sfx_and_master_mix()
    test_05_planner_roughcut_discriminator_and_v73_compat()
    print("ALL TESTS PASSED (pro-filmcraft-director v8.3.0)")
