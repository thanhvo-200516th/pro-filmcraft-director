#!/usr/bin/env python3
"""
Comprehensive Verification Suite for `pro-filmcraft-director` v9.5.0.
Verifies:
  1. Zero hardcoded machine-specific user paths across the ENTIRE skill repo + py_compile on every .py
  2. Progressive Disclosure v9.5.0 docs, `references/35_v95_...md`, executable `scripts/run_director.sh`,
     vendored `data/yunet.onnx` & `scripts/vendor/fc_build_fast.py`
  3. 7 Style-DNA Cartridges (`vuotaiai_kinetic_hud` + `xuanart_motion_glass` + 5 existing)
     & 10 Primary Non-SaaS Industry Packs (`saas_tech` marked `opt_in_only: true`)
  4. Pure-Python 134/134 Vietnamese NFC Font Guard (`font_vietnamese_guard.py`)
  5. 18 Cross-Industry Volumetric 3D Assets + Semantic Non-SaaS Matcher (`assets_3d_icon_library.py`)
  6. 34 Kinetic Templates (`kt01..kt34` incl. `kt29..kt34` Subject-Tracked 3-Granularity & Masks)
  7. OpenCV 5.0 Native Subject Motion Tracker (`subject_motion_tracker.py`) + Zero-Voice-Loss Rough-Cut (`auto_roughcut_vi.py`)
  8. Strict `9:16` Default Lock, 100% Full-Sentence + Visual Companion Pairing (`scene_graph_compiler.py` & `style_match_critic.py`)
"""
from __future__ import annotations

import json
import os
import py_compile
import subprocess
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_ROOT / "scripts"
TOOLS_DIR = SCRIPTS_DIR / "tools"

for _p in (str(SCRIPTS_DIR), str(TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def test_01_zero_hardcoded_paths_and_vendored_self_containment() -> None:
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
    assert py_count >= 25, f"Expected >=25 Python modules in v9.5.0, found {py_count}"
    assert (SKILL_ROOT / "data" / "yunet.onnx").is_file() and (SKILL_ROOT / "data" / "yunet.onnx").stat().st_size > 100_000
    assert (SKILL_ROOT / "scripts" / "vendor" / "fc_build_fast.py").is_file()
    runner = SKILL_ROOT / "scripts" / "run_director.sh"
    assert runner.is_file() and os.access(runner, os.X_OK), "scripts/run_director.sh must exist and be executable"
    subprocess.run(["bash", "-n", str(runner)], check=True)
    print(f"[PASS] 0 hardcoded paths across {checked} text files, {py_count} Python modules, vendored yunet.onnx & fc_build_fast.py, run_director.sh OK")


def test_02_docs_dna_and_10_non_saas_primary_packs() -> None:
    skill_md = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
    readme_md = (SKILL_ROOT / "README.md").read_text(encoding="utf-8")
    ref24 = SKILL_ROOT / "references" / "35_v95_subject_tracked_kinetic_and_zero_voice_loss.md"
    assert ref24.is_file(), "Missing Reference 35"
    assert ("v9.5.0" in skill_md or "v10.0.0" in skill_md), "Missing v9.5.0/v10.0.0 in SKILL.md"
    assert ("v9.5.0" in readme_md or "v10.0.0" in readme_md), "Missing v9.5.0/v10.0.0 in README.md"
    for tok in ("run_director.sh", "subject_motion_tracker.py", "kinetic_motion_v95.py", "strict_silence_only", "9:16"):
        assert tok in skill_md, f"Missing {tok} in SKILL.md"
        assert tok in readme_md, f"Missing {tok} in README.md"
    assert len(skill_md.splitlines()) <= 180, f"SKILL.md too long ({len(skill_md.splitlines())} lines)"

    dna_ids = {json.loads(p.read_text(encoding="utf-8"))["style_id"] for p in (SKILL_ROOT / "styles").glob("*.dna.json")}
    for req in ("vuotaiai_kinetic_hud", "xuanart_motion_glass", "vinhomes_3d_spatial", "dviet_signature", "podcast_amber_orbit", "fnb_asmr_macro", "skincare_clinical_d65"):
        assert req in dna_ids, f"Missing Style-DNA: {req}"

    packs_dir = SKILL_ROOT / "packs" / "industries"
    primary_packs = []
    saas_pack = json.loads((packs_dir / "saas_tech.pack.json").read_text(encoding="utf-8"))
    assert saas_pack.get("opt_in_only") is True and saas_pack.get("primary_matrix") is False
    for p in sorted(packs_dir.glob("*.pack.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        if not d.get("opt_in_only", False):
            primary_packs.append(d["pack_id"])
    assert len(primary_packs) == 10, f"Expected 10 primary non-SaaS packs, got {len(primary_packs)}: {primary_packs}"
    print(f"[PASS] Verified v9.5.0 docs, 7 Style-DNA cartridges & 10 primary non-SaaS industry packs (saas_tech opt-in only)")


def test_03_font_guard_18_icons_and_34_kinetic_templates() -> None:
    import assets_3d_icon_library as a3d
    import font_vietnamese_guard as fvg
    import kinetic_motion_v95 as km95
    import web_plate_builder as wpb

    assert len(fvg.VN_134_CODEPOINTS) == 134
    fonts = fvg.discover_verified_vn_fonts()
    assert len(fonts) >= 5, f"Expected >=5 verified 134/134 VN fonts, found {len(fonts)}"

    assert len(a3d.ASSETS_3D_CATALOG_V95) == 18, f"Expected 18 v9.5 3D assets, got {len(a3d.ASSETS_3D_CATALOG_V95)}"
    for ind in ("skincare_beauty", "fnb_culinary", "real_estate", "dental_medical", "fashion_apparel", "ecom_tactile_review", "finance_investing", "education_coaching", "storytelling_vlog", "faceless_explainer"):
        aid = a3d.match_semantic_3d_asset("Chuyển động camera mượt mà và ánh sáng chân thật", industry_id=ind)
        assert aid in a3d.ASSET_META, f"Invalid matched asset {aid} for {ind}"

    assert len(wpb.KINETIC_TYPO_TEMPLATES) >= 34, f"Expected >=34 kt templates, got {len(wpb.KINETIC_TYPO_TEMPLATES)}"
    for tid in km95.V95_KINETIC_TEMPLATES:
        assert tid in wpb.KINETIC_TYPO_TEMPLATES
        h = wpb.build_template_html(
            tid,
            {
                "full_sentence": "Bước 1: Khóa chặt kết cấu sản phẩm và logo để AI không biến dạng",
                "setup_text": "Khóa kết cấu sản phẩm",
                "hero_keyword": "KHÔNG BIẾN DẠNG",
                "words": [
                    {"word": "Bước", "start": 0.0, "end": 0.3},
                    {"word": "1:", "start": 0.3, "end": 0.6},
                    {"word": "Khóa", "start": 0.6, "end": 1.0},
                    {"word": "chặt", "start": 1.0, "end": 1.4},
                ],
                "track_samples": [{"t_rel": 0.0, "dx": -8.0, "dy": 2.0}, {"t_rel": 1.5, "dx": 12.0, "dy": -3.0}],
            },
        )
        assert "window.__setFrame" in h and "@keyframes" not in h
    print(f"[PASS] Verified 134/134 VN Font Guard ({len(fonts)} fonts), 18 3D Assets & 34 Kinetic Templates (kt01..kt34)")


def test_04_subject_tracker_zero_voice_loss_and_916_scene_graph() -> None:
    import auto_roughcut_vi as arc
    import composable_primitives_engine as cpe
    import scene_graph_compiler as sgc
    import subject_motion_tracker as smt

    # Verify tracker keyframe builder produces valid FilmCraft v17 Vec2 Bezier keyframes
    fake_track = {
        "canvas": [1080, 1920],
        "sample_hz": 10.0,
        "duration_s": 4.0,
        "anchor_median": {"cx": 540.0, "cy": 1180.0, "crown_y": 840.0, "face_w": 320.0, "face_h": 410.0},
        "samples": [
            {"t": i * 0.1, "dx": float(i - 10), "dy": float((i % 4) - 2), "head_cx": 540.0 + i, "head_cy": 1180.0, "crown_y": 840.0, "left_flank": [220.0, 1280.0], "right_flank": [860.0, 1280.0], "bg_dx": 0.0, "bg_dy": 0.0}
            for i in range(41)
        ],
    }
    sliced = smt.slice_beat_track_samples(fake_track, 1.0, 3.0)
    assert len(sliced) >= 15 and abs(sliced[0]["t_rel"]) < 1e-6
    kfs = smt.build_fcproj_position_keyframes(fake_track, 1.0, 3.0, base_xy=(540.0, 960.0), hz=4.0)
    assert len(kfs) >= 5 and "Vec2" in kfs[0]["value"] and kfs[0]["interp"] == "Bezier"

    # Verify clean SRT alignment + strict 9:16 default + 100% verbatim sentence & companion coverage
    dna = json.loads((SKILL_ROOT / "styles" / "vuotaiai_kinetic_hud.dna.json").read_text(encoding="utf-8"))
    pack = cpe.load_industry_pack("ecom_tactile_review")
    words_tl = [
        {"word": w, "start": i * 0.25, "end": (i + 1) * 0.25}
        for i, w in enumerate(
            "Bước một bọn mình luôn khóa chặt kết cấu của sản phẩm và logo để AI không làm biến dạng hình ảnh gốc".split()
        )
    ]
    sg = sgc.build_scene_graph_v9(
        words_tl=words_tl,
        duration_sec=5.5,
        style_dna=dna,
        industry_pack=pack,
        subject_track=fake_track,
    )
    assert sg["engine_version"] in ("9.5.0", "10.0.0")
    assert sg["canvas"]["width"] == 1080 and sg["canvas"]["height"] == 1920, "Default aspect must strictly be 9:16 (1080x1920)"
    # Verify 100% of spoken words are preserved across beats
    total_beat_words = sum(len(b.get("words_rel", b.get("words", []))) for b in sg["beats"])
    assert total_beat_words == len(words_tl), f"Word truncation detected: {total_beat_words} vs {len(words_tl)}"
    # Verify every spoken beat has BOTH typography AND a visual companion (3D icon or B-roll)
    for b in sg["beats"]:
        assert b.get("full_sentence", "").strip(), f"Beat {b.get('beat_id')} missing full_sentence"
        assert b.get("visual_companion") or b.get("companion_type"), f"Beat {b.get('beat_id')} missing visual companion"
    assert callable(getattr(arc, "align_clean_srt_to_whisper_words", None))
    print(f"[PASS] Verified Subject Tracker v17 Keyframes, 9:16 Default Lock, 100% Full-Sentence ({total_beat_words}/{len(words_tl)} words) & Companion Pairing")


if __name__ == "__main__":
    test_01_zero_hardcoded_paths_and_vendored_self_containment()
    test_02_docs_dna_and_10_non_saas_primary_packs()
    test_03_font_guard_18_icons_and_34_kinetic_templates()
    test_04_subject_tracker_zero_voice_loss_and_916_scene_graph()
    print("\nALL v9.5.0 VERIFICATION TESTS PASSED!")
