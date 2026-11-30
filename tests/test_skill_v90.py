#!/usr/bin/env python3
"""
Comprehensive Verification Suite for `pro-filmcraft-director` v9.0.0.
Verifies:
  1. Zero hardcoded machine-specific user paths across the ENTIRE skill repository + py_compile on every .py
  2. Progressive Disclosure v9.0.0 docs (`SKILL.md`, `README.md`, `references/34_v90_...md`, `install.sh`)
  3. All 5 Style-DNA Cartridges (`styles/*.dna.json`, schema_version == "9.0.0")
  4. All 11 Industry Knowledge Packs (`packs/industries/*.pack.json`) + legacy alias mapping + claim/HARD VETO guards
  5. 5 Orthogonal Composable Axes (`7×8×5×6×4 = 6,720` styles) + 8 Industry Color Grades (`composable_primitives_engine.py`)
  6. Isolated Lane D Sandbox Linter & Promotion Gate (`lane_d_sandbox_runner.py`)
  7. Reference Style-DNA Distiller (`learn_from_reference.py`), Universal Critic (`style_match_critic.py`),
     and Unified 4-Lane Scene-Graph Compiler (`scene_graph_compiler.py`)
"""
from __future__ import annotations

import json
import py_compile
import sys
import tempfile
from pathlib import Path

import numpy as np

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_ROOT / "scripts"
TOOLS_DIR = SCRIPTS_DIR / "tools"

for _p in (str(SCRIPTS_DIR), str(TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def test_01_zero_hardcoded_user_paths_and_syntax() -> None:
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
    assert py_count >= 19, f"Expected >=19 Python modules in v9.0.0, found {py_count}"
    print(f"[PASS] 0 hardcoded user paths across {checked} text files & {py_count} syntax-verified Python modules")


def test_02_v90_docs_and_progressive_disclosure() -> None:
    skill_md = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
    readme_md = (SKILL_ROOT / "README.md").read_text(encoding="utf-8")
    ref34 = SKILL_ROOT / "references" / "34_v90_composable_cross_industry_and_style_dna.md"
    assert ref34.is_file(), "Missing references/34_v90_composable_cross_industry_and_style_dna.md"
    assert ("v9.0.0" in skill_md or "v9.5.0" in skill_md or "v10.0.0" in skill_md), "Missing v9.x/v10.0 version in SKILL.md"
    assert ("v9.0.0" in readme_md or "v9.5.0" in readme_md or "v10.0.0" in readme_md), "Missing v9.x/v10.0 version in README.md"
    for token in (
        "learn_from_reference.py",
        "scene_graph_compiler.py",
        "style_match_critic.py",
        "composable_primitives_engine.py",
        "lane_d_sandbox_runner.py",
        "6,720",
    ):
        assert token in skill_md, f"Missing {token} in SKILL.md"
        assert token in readme_md, f"Missing {token} in README.md"
    # Progressive disclosure check: SKILL.md stays concise & scannable (<= 180 lines)
    skill_lines = skill_md.splitlines()
    assert len(skill_lines) <= 180, f"SKILL.md too bloated ({len(skill_lines)} lines)"
    print(f"[PASS] Progressive Disclosure v9.0.0/v10.0.0 docs verified (SKILL.md={len(skill_lines)} lines, Ref 23 present)")


def test_03_five_style_dna_cartridges() -> None:
    styles_dir = SKILL_ROOT / "styles"
    expected_ids = {
        "dviet_signature",
        "podcast_amber_orbit",
        "vinhomes_3d_spatial",
        "fnb_asmr_macro",
        "skincare_clinical_d65",
    }
    dna_files = sorted(styles_dir.glob("*.dna.json"))
    found_ids = set()
    for df in dna_files:
        data = json.loads(df.read_text(encoding="utf-8"))
        assert data.get("schema_version") == "9.0.0", f"Bad schema_version in {df.name}"
        sid = data.get("style_id")
        assert sid, f"Missing style_id in {df.name}"
        found_ids.add(sid)
        assert df.stat().st_size <= 16384, f"Style DNA {df.name} too large ({df.stat().st_size} B)"
    missing = expected_ids - found_ids
    assert not missing, f"Missing Style-DNA cartridges: {missing}"
    print(f"[PASS] Verified {len(dna_files)} Style-DNA cartridges ({sorted(found_ids)})")


def test_04_eleven_industry_packs_and_5axis_primitives() -> None:
    import composable_primitives_engine as cpe

    packs = cpe.list_industry_packs()
    assert len(packs) == 11, f"Expected 11 industry packs, got {len(packs)}: {packs}"
    assert cpe.total_combinable_styles() == 6720, f"Expected 6720 styles, got {cpe.total_combinable_styles()}"

    # Verify legacy aliases resolve cleanly
    assert cpe.load_industry_pack("dental_clinic")["pack_id"] == "dental_medical"
    assert cpe.load_industry_pack("luxury_skincare")["pack_id"] == "skincare_beauty"
    assert cpe.load_industry_pack("b2b_saas_realestate")["pack_id"] == "real_estate"

    # Verify forbidden claim detection + CRI-100 veto
    skincare = cpe.load_industry_pack("skincare_beauty")
    res_claim = cpe.validate_beat_against_industry_pack(
        {
            "headline": "Trị nám vĩnh viễn sau 1 đêm",
            "layout_id": "L3_bento_3card",
            "typo_shader_id": "T3_editorial_serif_swash",
            "motion_physics_id": "M1_c2_velvet",
            "prop_slot_id": "P5_tactile_card_receipt",
            "audio_genome_id": "A4_calm_narrative_lcut",
        },
        skincare,
    )
    assert not res_claim["ok"] and any(v.get("code") == "forbidden_claim" for v in res_claim.get("violations", []))

    dental = cpe.load_industry_pack("dental_medical")
    res_dental = cpe.validate_beat_against_industry_pack(
        {
            "headline": "Dán sứ Veneer chuẩn D65",
            "color_grade": "kodak_2383_pine_teal",
            "layout_id": "L2_split_50_50",
            "typo_shader_id": "T4_clean_grotesk_minimal",
            "motion_physics_id": "M4_documentary_drift",
            "prop_slot_id": "P6_data_chart_morph",
            "audio_genome_id": "A4_calm_narrative_lcut",
        },
        dental,
    )
    assert not res_dental["ok"] and len(res_dental.get("violations", [])) >= 1

    # Verify all 8 color grade profiles run cleanly on synthetic BGR frame
    bgr = np.full((64, 64, 3), (170, 195, 220), dtype=np.uint8)
    for prof in (
        "kodak_2383_pine_teal",
        "podcast_amber_obsidian",
        "architectural_neutral_warm",
        "clinical_d65_cri100",
        "fnb_warm_appetizing",
        "fashion_editorial_neutral",
        "saas_clean_slate",
        "skincare_porcelain_glow",
    ):
        out = cpe.apply_industry_color_grade(bgr, prof, cri100_lock=(prof == "clinical_d65_cri100"))
        assert out.shape == bgr.shape and out.dtype == np.uint8

    # Verify deterministic HTML synthesis for overlay & fullcanvas modes
    finance = cpe.load_industry_pack("finance_investing")
    html = cpe.compose_5axis_beat_html(
        {
            "layout_id": "L5_lower_third_doc",
            "typo_shader_id": "T7_news_doc_ticker",
            "motion_physics_id": "M1_c2_velvet",
            "prop_slot_id": "P6_data_chart_morph",
            "audio_genome_id": "A4_calm_narrative_lcut",
            "headline": "Phân Bổ Danh Mục 2025",
        },
        finance,
    )
    assert "window.__setFrame" in html and "@keyframes" not in html and "Phân Bổ" in html
    print("[PASS] Verified 11 Industry Packs, 6,720 Composable Styles, Claim/CRI-100 Guardrails & 8 Color Grades")


def test_05_lane_d_sandbox_linter_and_promotion_gate() -> None:
    import lane_d_sandbox_runner as lds

    bad_html = """<!doctype html><html><head>
    <script src="https://cdn.example.com/evil.js"></script>
    <style>@keyframes spin { from {transform:rotate(0)} to {transform:rotate(360deg)} }</style>
    </head><body><script>
      requestAnimationFrame(() => console.log(Math.random()));
    </script></body></html>"""
    bad_res = lds.lint_lane_d_html(bad_html)
    assert not bad_res["ok"] and len(bad_res["errors"]) >= 4, f"Expected bad HTML to be blocked: {bad_res}"

    good_html = """<!doctype html><html><head><meta charset="utf-8">
    <style>html,body{margin:0;width:1080px;height:1920px;background:transparent;overflow:hidden;}</style>
    </head><body>
    <svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1920"><text id="t" x="100" y="1400" fill="#fff">Đẹp Tự Nhiên</text></svg>
    <script>window.__setFrame = function(f, total, fps){ document.getElementById('t').setAttribute('opacity', String(Math.min(1, f/15))); };</script>
    </body></html>"""
    good_res = lds.lint_lane_d_html(good_html)
    assert good_res["ok"], f"Valid deterministic HTML failed lint: {good_res}"

    with tempfile.TemporaryDirectory(prefix="v90_promo_") as td:
        reg = Path(td) / "lane_d_registry.jsonl"
        sig = "bespoke_serum_drop_v1"
        rows = [
            {
                "pattern_signature": sig,
                "project_hash": f"proj_hash_{i}",
                "ok": True,
                "qa_score": 92.5,
                "sandbox_errors": [],
                "target_axis": next(iter(sorted(lds.VALID_SINGLE_AXES))),
                "single_axis_decomposable": True,
            }
            for i in range(1, 4)
        ]
        reg.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
        promo = lds.check_promotion_eligibility(sig, registry_path=reg)
        assert promo["eligible"] is True and promo["recommendation"] == "PROMOTE_TO_TIER3_PRIMITIVE", f"Unexpected promo: {promo}"
    print("[PASS] Verified Lane D Sandbox Static Linter (bad blocked, valid passed) & Promotion Gate")


def test_06_learn_critic_and_scene_graph_compiler_integration() -> None:
    import composable_primitives_engine as cpe
    import learn_from_reference as lfr
    import scene_graph_compiler as sgc
    import style_match_critic as smc

    # Verify CLI/function exports exist cleanly
    assert callable(getattr(lfr, "distill_style_dna_from_video", None)) or callable(getattr(lfr, "extract_style_dna", None))
    assert callable(getattr(smc, "evaluate_style_match", None))
    assert callable(getattr(sgc, "build_scene_graph_v9", None))
    assert callable(getattr(sgc, "compile_scene_graph_v9", None))

    # Build a synthetic multi-industry scene graph with claim interception
    dna = json.loads((SKILL_ROOT / "styles" / "skincare_clinical_d65.dna.json").read_text(encoding="utf-8"))
    pack = cpe.load_industry_pack("skincare_beauty")
    words_tl = [
        {"word": "Serum", "start": 0.0, "end": 0.45},
        {"word": "trị", "start": 0.45, "end": 0.70},
        {"word": "nám", "start": 0.70, "end": 1.00},
        {"word": "vĩnh", "start": 1.00, "end": 1.30},
        {"word": "viễn", "start": 1.30, "end": 1.65},
        {"word": "phục", "start": 1.70, "end": 2.00},
        {"word": "hồi", "start": 2.00, "end": 2.35},
        {"word": "hàng", "start": 2.35, "end": 2.65},
        {"word": "rào", "start": 2.65, "end": 2.95},
        {"word": "da", "start": 2.95, "end": 3.40},
    ]
    sg = sgc.build_scene_graph_v9(
        words_tl=words_tl,
        duration_sec=3.6,
        style_dna=dna,
        industry_pack=pack,
    )
    assert sg.get("schema_version") == "9.0.0"
    assert len(sg.get("beats", [])) >= 1
    assert sg.get("compliance_audit", {}).get("claims_flagged", 0) >= 1

    # Verify always-on mandatory disclaimer injection on finance_investing pack
    fin_pack = cpe.load_industry_pack("finance_investing")
    sg_fin = sgc.build_scene_graph_v9(
        words_tl=words_tl,
        duration_sec=3.6,
        style_dna=dna,
        industry_pack=fin_pack,
    )
    assert sg_fin.get("compliance_audit", {}).get("mandatory_disclaimer_injected") is True
    print("[PASS] Verified learn_from_reference, style_match_critic & scene_graph_compiler (claim-guard + disclaimer)")


if __name__ == "__main__":
    test_01_zero_hardcoded_user_paths_and_syntax()
    test_02_v90_docs_and_progressive_disclosure()
    test_03_five_style_dna_cartridges()
    test_04_eleven_industry_packs_and_5axis_primitives()
    test_05_lane_d_sandbox_linter_and_promotion_gate()
    test_06_learn_critic_and_scene_graph_compiler_integration()
    print("\nALL v9.0.0 VERIFICATION TESTS PASSED!")
