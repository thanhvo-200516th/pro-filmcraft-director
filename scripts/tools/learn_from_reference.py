#!/usr/bin/env python3
"""
Pro FilmCraft Director v9.0 — Reference-to-Style-DNA Distillation Engine
========================================================================
Distills ANY reference video (or corpus of reference videos) into a portable,
machine-independent `v9.0.0` Style DNA Cartridge (`styles/<style_id>.dna.json`,
`~2.5–4.5 KB`) ready to condition both the Autonomous Director Planner and the
Universal Style-Match Critic (`style_match_critic.py`).

Signals extracted per reference video via SIMD 10fps `360x640` + `48kHz` PCM DSP:
  - Scene cuts -> semantic ASL median/mean, `shot_dur_cv`, `>=2.0s` glide share
  - LK Optical Flow -> `velvet_drift_ratio`, `p90_jerk`, signed zoom-in/out bias
  - YCrCb / HSV Color -> shadow `Cr-Cb` tint, `skin_hue_deg`, `luma_dr_p95_p05`,
    `black_toe_p05`, `inter_shot_luma_span`, top-2 hue coherence, dominant palette hexes
  - 3-Zone Typography Edge Motion -> `upper / mid_behind / chest` shares, entropy,
    top-slot occupancy, clean breathing frame percentage
  - 48kHz PCM Audio (`studio_audio_sfx_engine`) -> source LUFS, LRA, BPM,
    discrete SFX density (`/40s`), Underwater LPF centroid jump & pre-drop RMS dip
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

SKILL_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = SKILL_ROOT / "scripts"
TOOLS_DIR = SCRIPTS_DIR / "tools"

for _p in (str(SCRIPTS_DIR), str(TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from style_match_critic import DEFAULT_WEIGHTS_V90, extract_reference_signals  # noqa: E402


_REPLACE_DICT_KEYS = frozenset({"repair_grade_hint", "palette_hex", "zone_shares_target"})


def _deep_merge(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict) and k not in _REPLACE_DICT_KEYS:
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _r(val: float, digits: int = 3) -> float:
    return round(float(val), digits)


def _median(vals: list[float], default: float = 0.0) -> float:
    return float(np.median(vals)) if vals else float(default)


def _classify_color_profile(shadow_cr_cb: float, light_ratio: float) -> tuple[str, dict[str, Any]]:
    if light_ratio >= 0.55 and abs(shadow_cr_cb) <= 3.5:
        return (
            "clinical_neutral_d65",
            {
                "enforce_cri100_d65_neutral": True,
                "target_shadow_cr_minus_cb": 0.0,
                "skin_vectorscope_lock_deg": 124.0,
            },
        )
    if shadow_cr_cb >= 3.5:
        return (
            "warm_amber_cinematic",
            {
                "shadow_warm_amber_target_cr_cb": _r(shadow_cr_cb, 1),
                "preserve_warm_practical_glow": True,
                "skin_vectorscope_lock_deg": 126.0,
            },
        )
    if shadow_cr_cb <= -2.0:
        return (
            "cool_pine_teal_split",
            {
                "shadow_lift_pine_teal_rgb": [-6, 2, 7],
                "skin_vectorscope_lock_deg": 124.0,
                "remove_double_tv_lutyuv_clamp": True,
            },
        )
    return (
        "neutral_editorial_balanced",
        {
            "target_shadow_cr_minus_cb": _r(shadow_cr_cb, 1),
            "skin_vectorscope_lock_deg": 124.0,
            "remove_double_tv_lutyuv_clamp": True,
        },
    )


def distill_style_dna_from_video(
    video_paths: list[Path] | list[str] | Path | str,
    style_id: str,
    out_json: Path | str,
    *,
    display_name: str = "",
    compatible_industries: list[str] | None = None,
    empirical_priors_path: Path | str | None = None,
    overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Distills one or more reference videos into a `v9.0.0` Style DNA JSON cartridge."""
    if isinstance(video_paths, (str, Path)):
        paths = [Path(video_paths).expanduser().resolve()]
    else:
        paths = [Path(p).expanduser().resolve() for p in video_paths]
    if not paths:
        raise ValueError("video_paths must contain at least one reference video")

    signals = [extract_reference_signals(vp, sample_fps=10.0, include_bpm=True) for vp in paths]
    basenames = [s["video_basename"] for s in signals]

    # Aggregate raw medians across reference corpus
    asl_med = _median([s["semantic_asl_median_s"] for s in signals], 2.8)
    asl_mean = _median([s["semantic_asl_s"] for s in signals], 3.0)
    cv_med = _median([s["shot_dur_cv"] for s in signals], 0.72)
    glide_med = _median([s["glide_screen_ratio_ge_2s"] for s in signals], 0.80)
    velvet_med = _median([s["cam_velvet_drift_ratio"] for s in signals], 0.50)
    p90_jerk_med = _median([s["p90_jerk"] for s in signals], 12.0)
    zoom_signed_med = _median([s["zoom_signed_median_pct_s"] for s in signals], 0.0)
    zoom_in_med = _median([s["zoom_in_share"] for s in signals], 0.50)
    fps_med = _median([s["native_fps"] for s in signals], 30.0)

    u_med = _median([s["typo_zone_shares"][0] for s in signals], 0.22)
    m_med = _median([s["typo_zone_shares"][1] for s in signals], 0.38)
    c_med = _median([s["typo_zone_shares"][2] for s in signals], 0.40)
    z_sum = max(u_med + m_med + c_med, 1e-6)
    u_med, m_med, c_med = u_med / z_sum, m_med / z_sum, c_med / z_sum
    ent_med = _median([s["typo_zone_entropy_norm"] for s in signals], 0.90)
    kicker_med = _median([s["top_kicker_slot_ratio"] for s in signals], 0.18)
    breath_med = _median([s["clean_breathing_frames_pct"] for s in signals], 16.0)

    shadow_med = _median([s["aroll_shadow_warm_cast_cr_minus_cb"] for s in signals], 1.0)
    skin_med = _median([s["skin_vectorscope_deg"] for s in signals], 126.0)
    dr_med = _median([s["luma_dr_p95_p05"] for s in signals], 145.0)
    p05_med = _median([s["luma_black_toe_p05"] for s in signals], 5.0)
    span_med = _median([s["inter_shot_luma_span"] for s in signals], 120.0)
    top2_med = _median([s["color_world_top2_concentration"] for s in signals], 0.65)
    multi_hue_med = _median([s["multi_hue_frame_pct"] for s in signals], 5.0)
    light_ratio_med = _median([s["light_frame_ratio"] for s in signals], 0.15)

    lufs_med = _median([s["integrated_lufs"] for s in signals], -13.5)
    lra_med = _median([s["lra_lu"] for s in signals], 2.2)
    bpm_med = _median([s["detected_bpm"] for s in signals], 124.0)
    sfx_med = _median([s["discrete_sfx_per40s"] for s in signals], 10.0)
    lpf_jump_med = _median([s["beat_drop_centroid_jump_hz"] for s in signals], 1200.0)
    lpf_ratio_med = _median([s["beat_drop_centroid_jump_ratio"] for s in signals], 1.85)
    pre_dip_med = _median([s["pre_drop_dip_db"] for s in signals], -12.0)

    # Optional enrichment from empirical multi-video priors JSON (e.g., 19-video @__dviet priors)
    priors_info: dict[str, Any] = {}
    if empirical_priors_path is not None:
        pp = Path(empirical_priors_path).expanduser().resolve()
        if pp.is_file():
            raw_p = json.loads(pp.read_text(encoding="utf-8"))
            gt = raw_p.get("canonical_45582_frame_ground_truth") or {}
            corp = raw_p.get("corpus") or {}
            priors_info = {
                "priors_basename": pp.name,
                "corpus_videos": int(corp.get("total_videos") or 0),
                "corpus_frames": int(corp.get("total_native_frames_analyzed") or 0),
                "asl_median_s": float((gt.get("video_asl_semantic_s") or {}).get("median", asl_med)),
                "shot_dur_cv_median": float((gt.get("shot_dur_cv") or {}).get("median", cv_med)),
                "lra_median_lu": float((gt.get("loudness_range_lra_lu") or {}).get("median", lra_med)),
                "sfx_optimal_band": (gt.get("discrete_sfx_events_per40s") or {}).get("optimal_studio_band_per40s", [8.0, 18.0]),
            }

    if zoom_in_med >= 0.60 and zoom_signed_med > 0.6:
        zoom_bias = "zoom_in"
    elif zoom_in_med <= 0.40 and zoom_signed_med < -0.6:
        zoom_bias = "zoom_out"
    else:
        zoom_bias = "balanced"

    profile_id, default_grade_hint = _classify_color_profile(shadow_med, light_ratio_med)
    polarity_flip_req = bool(span_med >= 135.0)
    lpf_present = bool(lpf_jump_med >= 950.0 or lpf_ratio_med >= 1.68 or pre_dip_med <= -9.5)

    # Palette from first reference video's distilled hexes
    palette_hex = dict(signals[0]["dominant_palette_hex"])

    sh_lo = _r(shadow_med - 6.0, 1)
    sh_hi = _r(shadow_med + 6.0, 1)
    sh_outer = [_r(sh_lo - 6.0, 1), _r(sh_hi + 7.0, 1)]

    asl_lo = _r(max(1.0, min(asl_med, asl_mean) * 0.68), 2)
    asl_hi = _r(max(asl_mean * 2.2, 7.5), 2)
    glide_min = _r(max(0.35, min(0.82, glide_med * 0.85)), 2)
    velvet_min = _r(max(0.30, min(0.68, velvet_med * 0.88)), 2)

    dna: dict[str, Any] = {
        "schema_version": "9.0.0",
        "style_id": style_id,
        "display_name": display_name or style_id.replace("_", " ").title(),
        "compatible_industries": list(compatible_industries or ["personal_brand", "b2b_saas"]),
        "source_telemetry": {
            "distilled_from_mode": "empirical_plus_reference" if priors_info else "reference_video",
            "source_basenames": basenames,
            "sample_count": len(signals),
            "native_fps_median": _r(fps_med, 2),
            "aspect_ratio": "9:16" if signals[0]["orig_h"] >= signals[0]["orig_w"] else "16:9",
            "measured_summary": {
                "asl_median_s": _r(asl_med, 3),
                "asl_mean_s": _r(asl_mean, 3),
                "shot_dur_cv": _r(cv_med, 3),
                "glide_ratio_ge_2s": _r(glide_med, 4),
                "velvet_drift_ratio": _r(velvet_med, 4),
                "zoom_direction_bias": zoom_bias,
                "zoom_signed_median_pct_s": _r(zoom_signed_med, 3),
                "shadow_cr_minus_cb": _r(shadow_med, 2),
                "skin_hue_deg": _r(skin_med, 2),
                "luma_dr_p95_p05": _r(dr_med, 1),
                "inter_shot_luma_span": _r(span_med, 2),
                "typo_zone_shares": [_r(u_med, 3), _r(m_med, 3), _r(c_med, 3)],
                "bpm": _r(bpm_med, 2),
                "lufs_source": _r(lufs_med, 2),
                "lra_lu": _r(lra_med, 2),
                "sfx_per_40s": _r(sfx_med, 2),
                "lpf_centroid_jump_hz": _r(lpf_jump_med, 1),
                "pre_drop_dip_db": _r(pre_dip_med, 2),
            },
        },
        "pacing_camera": {
            "asl_target_s": _r(priors_info.get("asl_median_s", asl_mean), 2),
            "asl_band_s": [asl_lo, asl_hi],
            "shot_dur_cv_band": [_r(max(0.32, cv_med * 0.52), 2), _r(max(1.45, cv_med * 1.9), 2)],
            "glide_ratio_min": glide_min,
            "velvet_drift_min": velvet_min,
            "p90_jerk_max": _r(max(16.0, p90_jerk_med * 1.35), 1),
            "zoom_direction_bias": zoom_bias,
            "zoom_signed_rate_pct_s": _r(zoom_signed_med, 3),
            "allow_continuous_spatial_walkthrough": False,
            "target_fps": 60,
        },
        "color_grade": {
            "profile_id": profile_id,
            "palette_hex": palette_hex,
            "shadow_cr_minus_cb_target": _r(shadow_med, 1),
            "shadow_cr_minus_cb_band": [sh_lo, sh_hi],
            "shadow_cr_minus_cb_outer": sh_outer,
            "skin_hue_deg_band": [105.0, 136.0],
            "luma_dr_p95_p05_band": [_r(max(78.0, dr_med * 0.58), 1), _r(min(225.0, max(205.0, dr_med * 1.25)), 1)],
            "black_toe_p05_max": _r(max(14.0, p05_med + 6.0), 1),
            "inter_shot_luma_span_min": _r(44.0 if polarity_flip_req else 12.0, 1),
            "polarity_flip_required": polarity_flip_req,
            "top2_hue_concentration_min": _r(max(0.38, min(0.70, top2_med * 0.84)), 2),
            "multi_hue_clutter_max_pct": _r(max(8.0, multi_hue_med * 1.5), 1),
            "cri_d65_strict_lock": False,
            "cold_tint_food_veto": False,
            "light_canvas_expected": bool(light_ratio_med >= 0.55),
            "repair_grade_hint": default_grade_hint,
        },
        "typography_zdepth": {
            "preferred_templates": ["kt01..kt16"],
            "shader_engine": "kinetic_web_plate_60fps",
            "zdepth_mode": "behind_subject_matte",
            "zone_shares_target": {
                "upper": _r(u_med, 3),
                "mid_behind": _r(m_med, 3),
                "chest": _r(c_med, 3),
            },
            "upper_share_max": _r(min(0.42, max(0.24, u_med + 0.08)), 2),
            "chest_mid_share_min": _r(max(0.58, (m_med + c_med) - 0.10), 2),
            "zone_entropy_min": _r(max(0.50, ent_med - 0.18), 2),
            "top_kicker_ratio_max": _r(min(0.80, max(0.32, kicker_med + 0.10)), 2),
            "hard_vetoes": [
                "webcam_box_on_white",
                "corner_pip",
                "neon_body_stroke",
                "face_core_overlap",
                "hair_crown_guillotine",
            ],
            "allow_circular_iris_orbit": False,
            "clean_breathing_min_pct": _r(max(1.0, min(14.0, breath_med * 0.62)), 1),
            "clean_breathing_max_pct": 68.0,
            "outro_flash_expected": polarity_flip_req,
        },
        "audio_master": {
            "target_lufs_studio_master": -14.0,
            "lufs_tolerance_lu": 0.75,
            "max_true_peak_dbtp": -1.05,
            "lra_band_lu": [1.5, 5.8],
            "bpm_target": _r(bpm_med, 1),
            "bpm_band": [_r(max(72.0, bpm_med - 14.0), 1), _r(min(165.0, bpm_med + 14.0), 1)],
            "lpf_drop_required": lpf_present,
            "lpf_centroid_jump_min_hz": 950.0,
            "lpf_centroid_ratio_min": 1.68,
            "pre_drop_dip_max_db": -8.5,
            "sfx_density_per40s_band": [
                _r(max(3.5, min(6.0, sfx_med * 0.5)), 1),
                _r(max(20.0, sfx_med * 1.25), 1),
            ],
            "diegetic_foley_priority": False,
        },
        "critic_weights": dict(DEFAULT_WEIGHTS_V90),
        "pass_gates": {
            "composite_min": 86.0,
            "subscore_min": 72.0,
            "zero_hard_veto_failures": True,
        },
    }

    if priors_info:
        dna["source_telemetry"]["empirical_priors"] = priors_info

    if overrides:
        dna = _deep_merge(dna, overrides)

    # Atomic write to out_json
    out_p = Path(out_json).expanduser().resolve()
    out_p.parent.mkdir(parents=True, exist_ok=True)
    tmp_p = out_p.parent / f".tmp_{out_p.name}"
    tmp_p.write_text(json.dumps(dna, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp_p.replace(out_p)
    return dna


def write_domain_style_dna(
    style_id: str,
    out_json: Path | str,
    spec: dict[str, Any],
) -> dict[str, Any]:
    """Writes a validated `v9.0.0` domain-authored Style DNA cartridge (e.g. F&B ASMR or Clinical D65)."""
    dna: dict[str, Any] = {
        "schema_version": "9.0.0",
        "style_id": style_id,
        "display_name": spec["display_name"],
        "compatible_industries": list(spec["compatible_industries"]),
        "source_telemetry": spec["source_telemetry"],
        "pacing_camera": spec["pacing_camera"],
        "color_grade": spec["color_grade"],
        "typography_zdepth": spec["typography_zdepth"],
        "audio_master": spec["audio_master"],
        "critic_weights": spec.get("critic_weights") or dict(DEFAULT_WEIGHTS_V90),
        "pass_gates": spec.get("pass_gates")
        or {
            "composite_min": 86.0,
            "subscore_min": 72.0,
            "zero_hard_veto_failures": True,
        },
    }
    out_p = Path(out_json).expanduser().resolve()
    out_p.parent.mkdir(parents=True, exist_ok=True)
    tmp_p = out_p.parent / f".tmp_{out_p.name}"
    tmp_p.write_text(json.dumps(dna, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp_p.replace(out_p)
    return dna


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Pro FilmCraft Director v10.0.0 Reference-to-Style-DNA Distillation Engine"
    )
    parser.add_argument("--videos", nargs="+", type=Path, required=True, help="One or more reference video files")
    parser.add_argument("--style-id", required=True, type=str, help="Unique style_id (e.g. podcast_amber_orbit)")
    parser.add_argument("--out", required=True, type=Path, help="Output path for styles/<style_id>.dna.json")
    parser.add_argument("--display-name", type=str, default="", help="Human-readable style name")
    parser.add_argument(
        "--industries",
        type=str,
        default="",
        help="Comma-separated compatible industry pack ids",
    )
    parser.add_argument("--priors", type=Path, default=None, help="Optional empirical priors JSON path")
    parser.add_argument("--overrides-json", type=Path, default=None, help="Optional JSON overrides patch")
    args = parser.parse_args(argv)

    inds = [x.strip() for x in args.industries.split(",") if x.strip()] if args.industries else None
    ov = (
        json.loads(args.overrides_json.expanduser().read_text(encoding="utf-8"))
        if args.overrides_json is not None and args.overrides_json.expanduser().is_file()
        else None
    )

    dna = distill_style_dna_from_video(
        args.videos,
        args.style_id,
        args.out,
        display_name=args.display_name,
        compatible_industries=inds,
        empirical_priors_path=args.priors,
        overrides=ov,
    )
    print(
        json.dumps(
            {
                "ok": True,
                "style_id": dna["style_id"],
                "out_json": str(args.out.expanduser().resolve()),
                "bytes": args.out.expanduser().resolve().stat().st_size,
                "bpm_target": dna["audio_master"]["bpm_target"],
                "shadow_band": dna["color_grade"]["shadow_cr_minus_cb_band"],
                "lpf_drop_required": dna["audio_master"]["lpf_drop_required"],
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
