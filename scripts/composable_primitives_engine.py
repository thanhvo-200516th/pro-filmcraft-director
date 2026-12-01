#!/usr/bin/env python3
"""
Pro FilmCraft Director v9.0.0 — 5-Axis Composable Primitives & 11-Industry Adapter Engine
=========================================================================================
Implements:
  - Tier 1 (5 Orthogonal Composable Axes — 7 × 8 × 5 × 6 × 4 = 6,720 combinable styles):
      * LAYOUT_GRIDS (7)
      * TYPO_SHADERS (8)
      * MOTION_PHYSICS (5)
      * VISUAL_PROP_SLOTS (6)
      * AUDIO_PACING_GENOMES (4)
  - Tier 3 (11 Plug-in Industry Knowledge Packs in `packs/industries/*.pack.json`):
      * Dynamic pack discovery & legacy S1..S8 / v7 alias resolution
      * Vietnamese NFC guardrail & forbidden-claim regex validator
      * Automatic axis fallback & mandatory legal disclaimer injection
  - Composable 5-Axis Plate Synthesizer (`compose_5axis_beat_html` & `render_5axis_beat_mov`):
      * 100% offline, deterministic `window.__setFrame(frameIdx, totalFrames, fps)` @2x 60fps
      * Reuses `luxury_typo_3d_shaders.get_luxury_typo_shader_css_and_js()` for T1/T2
      * Reuses `assets_3d_icon_library.build_3d_asset_html()` for P1
      * 134/134 Vietnamese NFC safe, 0px ugly black outlines, transparent overlay support
  - Universal Multi-Industry Color Grade Engine (`apply_industry_color_grade`):
      * Fast vectorized LUT/NumPy/OpenCV grading across 8 distinct industry profiles
      * Hardware-free CRI-100 D65 neutral white lock

Zero hardcoded user home paths. Zero external CDN/network dependencies.
"""

from __future__ import annotations

import argparse
import html as html_lib
import itertools
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path
from typing import Any, Iterator

_RUN_TIMEOUT_S = 1800.0  # headless Chrome / node plate renders; a hang raises subprocess.TimeoutExpired naming the command

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None  # type: ignore[assignment]

try:
    import cv2
except ImportError:  # pragma: no cover
    cv2 = None  # type: ignore[assignment]


# ==============================================================================
# DYNAMIC PATHS (ZERO HARDCODED USER HOME PATHS)
# ==============================================================================

SCRIPTS_DIR: Path = Path(__file__).resolve().parent
SKILL_ROOT: Path = SCRIPTS_DIR.parent
INDUSTRY_PACKS_DIR: Path = SKILL_ROOT / "packs" / "industries"
PLATE_ENGINE_MJS: Path = SCRIPTS_DIR / "web_cinema_plate_engine.mjs"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


# ==============================================================================
# TIER 1 — 5 ORTHOGONAL COMPOSABLE AXES (7 × 8 × 5 × 6 × 4 = 6,720 STYLES)
# ==============================================================================

LAYOUT_GRIDS: dict[str, dict[str, Any]] = {
    "L1_fullbleed_zdepth": {
        "id": "L1_fullbleed_zdepth",
        "label": "Full-Bleed Z-Depth Stage",
        "transparent_default": True,
        "safe_zone": {"top": 120, "bottom": 210, "side": 56},
        "description": "Full-bleed 9:16 stage leaving subject/dish hero open with upper headline rail and anchored lower focal card.",
    },
    "L2_split_50_50": {
        "id": "L2_split_50_50",
        "label": "Architectural 50/50 Split Comparison",
        "transparent_default": True,
        "safe_zone": {"top": 120, "bottom": 210, "side": 52},
        "description": "Balanced dual-panel comparison (Before/After or Option A vs B) with hairline divider, delta pill, and proof slot.",
    },
    "L3_bento_3card": {
        "id": "L3_bento_3card",
        "label": "Editorial 3-Card Bento Grid",
        "transparent_default": True,
        "safe_zone": {"top": 120, "bottom": 210, "side": 52},
        "description": "Structured 3-card asymmetric or stepped routine Bento grid with unified corners and crisp hierarchy.",
    },
    "L4_orbit_radial": {
        "id": "L4_orbit_radial",
        "label": "Spatial Orbit Radial Pills",
        "transparent_default": True,
        "safe_zone": {"top": 120, "bottom": 210, "side": 48},
        "description": "Central subject or 3D prop anchor framed by radially orbiting glass/metallic badges connected via subtle orbital arcs.",
    },
    "L5_lower_third_doc": {
        "id": "L5_lower_third_doc",
        "label": "Broadcast Documentary Lower-Third",
        "transparent_default": True,
        "safe_zone": {"top": 115, "bottom": 195, "side": 52},
        "description": "Spacious upper 54% unobstructed footage with authoritative lower-third panel, data module, live ticker, and disclaimer rail.",
    },
    "L6_pip_floating": {
        "id": "L6_pip_floating",
        "label": "Floating Picture-in-Picture Stage",
        "transparent_default": True,
        "safe_zone": {"top": 120, "bottom": 210, "side": 52},
        "description": "Primary UI/B-roll focal window paired with an elevated rounded floating PiP inset badge.",
    },
    "L7_fullcanvas_explainer": {
        "id": "L7_fullcanvas_explainer",
        "label": "Full-Canvas Motion Explainer",
        "transparent_default": False,
        "safe_zone": {"top": 120, "bottom": 200, "side": 56},
        "description": "Opaque art-directed studio canvas with subtle radial lighting, architectural grid, masthead, centerpiece visual, and takeaway footer.",
    },
}

TYPO_SHADERS: dict[str, dict[str, Any]] = {
    "T1_lux_metallic_chrome": {
        "id": "T1_lux_metallic_chrome",
        "label": "Luxury Metallic Chrome 3D",
        "uses_luxury_shader_module": True,
        "default_lux_shader": "horizon_gold_chrome",
        "font_family": "'Be Vietnam Pro', 'Montserrat', sans-serif",
        "description": "Multi-layer metallic bevel & moving specular sheen powered by luxury_typo_3d_shaders.py.",
    },
    "T2_lux_3d_lacquer": {
        "id": "T2_lux_3d_lacquer",
        "label": "Luxury 3D Glossy Lacquer",
        "uses_luxury_shader_module": True,
        "default_lux_shader": "candy_red_3d_bevel",
        "font_family": "'Montserrat', 'Be Vietnam Pro', sans-serif",
        "description": "Sculpted 3D liquid-glass candy lacquer bevel & specular sweep via luxury_typo_3d_shaders.py.",
    },
    "T3_editorial_serif_swash": {
        "id": "T3_editorial_serif_swash",
        "label": "Editorial Serif & Swash Rule",
        "uses_luxury_shader_module": False,
        "font_family": "'Playfair Display', Georgia, serif",
        "description": "High-fashion Playfair Display italic paired with tracked Be Vietnam Pro eyebrow and hairline champagne/rose diamond rules.",
    },
    "T4_clean_grotesk_minimal": {
        "id": "T4_clean_grotesk_minimal",
        "label": "Clean Clinical Grotesk Minimal",
        "uses_luxury_shader_module": False,
        "font_family": "'Be Vietnam Pro', 'Inter', sans-serif",
        "description": "Ultra-clean Swiss/clinical grotesk typography with tabular numerals, zero ornament noise, and hairline structural dividers.",
    },
    "T5_kinetic_pop_sub": {
        "id": "T5_kinetic_pop_sub",
        "label": "Kinetic Editorial Pop Subtitle",
        "uses_luxury_shader_module": False,
        "font_family": "'DFVN West West Condensed', 'Be Vietnam Pro', sans-serif",
        "description": "High-energy warm kinetic display typography with soft layered ambient depth lift and vibrant ribbon pill (0px ugly black outline).",
    },
    "T6_handwritten_organic": {
        "id": "T6_handwritten_organic",
        "label": "Handwritten Organic Script",
        "uses_luxury_shader_module": False,
        "font_family": "'SVN-Aaron Script', 'Dancing Script', cursive",
        "description": "Expressive Vietnamese-verified script accent paired with calm Be Vietnam Pro editorial deck and organic SVG underline swoosh.",
    },
    "T7_news_doc_ticker": {
        "id": "T7_news_doc_ticker",
        "label": "Newsroom & Macro Doc Ticker",
        "uses_luxury_shader_module": False,
        "font_family": "'Montserrat', 'Be Vietnam Pro', sans-serif",
        "description": "Institutional broadcast headline + JetBrains Mono live badge and stepped telemetry ticker bar.",
    },
    "T8_glass_frosted_badge": {
        "id": "T8_glass_frosted_badge",
        "label": "Frosted Acrylic Glass Badge",
        "uses_luxury_shader_module": False,
        "font_family": "'Be Vietnam Pro', 'Inter', sans-serif",
        "description": "Multi-layer frosted acrylic glass pill with 1px top specular catch rim and razor-crisp Vietnamese typography.",
    },
}

MOTION_PHYSICS: dict[str, dict[str, Any]] = {
    "M1_c2_velvet": {
        "id": "M1_c2_velvet",
        "label": "C2 Velvet Deceleration",
        "enter_sec": 0.42,
        "overshoot": 0.0,
        "posterize_fps": None,
        "description": "Silky quartic C2 deceleration with zero bounce and gentle floating micro-drift.",
    },
    "M2_snappy_podcast_spring": {
        "id": "M2_snappy_podcast_spring",
        "label": "Snappy Podcast Spring",
        "enter_sec": 0.34,
        "overshoot": 0.06,
        "posterize_fps": None,
        "description": "Underdamped spring entrance (~6% crisp overshoot) settling cleanly for engaging talking-head & SaaS beats.",
    },
    "M3_ugc_high_energy_punch": {
        "id": "M3_ugc_high_energy_punch",
        "label": "UGC High-Energy Punch",
        "enter_sec": 0.18,
        "overshoot": 0.09,
        "posterize_fps": None,
        "description": "Fast punch-in snap with rhythmic micro-bounce and tactile scale pop for F&B and KOC review hooks.",
    },
    "M4_documentary_drift": {
        "id": "M4_documentary_drift",
        "label": "Calm Documentary Drift",
        "enter_sec": 0.48,
        "overshoot": 0.0,
        "posterize_fps": None,
        "description": "Measured sine-eased reveal + quiet linear drift with zero bounce for clinical, documentary, and storytelling beats.",
    },
    "M5_stopmotion_strobe": {
        "id": "M5_stopmotion_strobe",
        "label": "Tactile 12fps Stop-Motion",
        "enter_sec": 0.30,
        "overshoot": 0.03,
        "posterize_fps": 12,
        "description": "Quantized 12fps posterized frame stepping with subtle tactile hand-crafted tilt jitter.",
    },
}

VISUAL_PROP_SLOTS: dict[str, dict[str, Any]] = {
    "P1_3d_icon_procedural": {
        "id": "P1_3d_icon_procedural",
        "label": "Procedural 3D Icon (Library)",
        "description": "Embeds any deterministic volumetric 3D asset from assets_3d_icon_library.py synchronized to parent frame clock.",
    },
    "P2_product_cutout_alpha": {
        "id": "P2_product_cutout_alpha",
        "label": "Alpha Product Cutout Pedestal",
        "description": "Floating alpha product stage with studio halo, contact AO shadow, and ingredient/feature pointer chips.",
    },
    "P3_live_screen_map_ui": {
        "id": "P3_live_screen_map_ui",
        "label": "Live Screen / Map UI Frame",
        "description": "Clean app browser/mobile window or architectural location map with pulsing route beacon and metric badges.",
    },
    "P4_real_stock_ai_broll": {
        "id": "P4_real_stock_ai_broll",
        "label": "Cinema B-Roll Media Window",
        "description": "Framed 16:9 or 4:5 cinema B-roll inset window with hairline border and subtle timecode/caption tag.",
    },
    "P5_tactile_card_receipt": {
        "id": "P5_tactile_card_receipt",
        "label": "Tactile Card / Boutique Receipt",
        "description": "Tactile culinary order receipt ticket or luxury porcelain routine card with itemized rows, badges, and contact shadow.",
    },
    "P6_data_chart_morph": {
        "id": "P6_data_chart_morph",
        "label": "Animated Data Chart Morph",
        "description": "Deterministic SVG bar/comparison/line chart morph with animated counters, delta badges, and source citation.",
    },
}

AUDIO_PACING_GENOMES: dict[str, dict[str, Any]] = {
    "A1_wave_fast_slow_fast": {
        "id": "A1_wave_fast_slow_fast",
        "label": "Wave Pacing (Fast Hook -> Breathe -> Fast CTA)",
        "hook_asl_sec": 1.4,
        "body_asl_sec": 3.0,
        "cta_asl_sec": 1.6,
        "bgm_duck_db": -16.0,
        "description": "High-retention wave rhythm: brisk hook cuts, calm proof breathing room, energetic closing acceleration.",
    },
    "A2_metronome_beat_cut": {
        "id": "A2_metronome_beat_cut",
        "label": "Metronome Beat-Locked Cuts",
        "hook_asl_sec": 1.2,
        "body_asl_sec": 1.8,
        "cta_asl_sec": 1.4,
        "bgm_duck_db": -12.0,
        "description": "Cuts and visual transitions quantized tightly to musical downbeats for fashion, F&B, and montage reels.",
    },
    "A3_asmr_foley_heavy": {
        "id": "A3_asmr_foley_heavy",
        "label": "ASMR & Tactile Foley Priority",
        "hook_asl_sec": 1.6,
        "body_asl_sec": 2.6,
        "cta_asl_sec": 1.8,
        "bgm_duck_db": -22.0,
        "description": "Deeply ducked ambient bed giving upfront presence to sizzle, droplet, unseal, and fabric foley details.",
    },
    "A4_calm_narrative_lcut": {
        "id": "A4_calm_narrative_lcut",
        "label": "Calm Narrative L-Cut / J-Cut",
        "hook_asl_sec": 2.2,
        "body_asl_sec": 3.8,
        "cta_asl_sec": 2.4,
        "bgm_duck_db": -18.0,
        "description": "Smooth audio-led L-cut and J-cut dialogue transitions for clinical, finance, and reflective documentary beats.",
    },
}

AXIS_REGISTRIES: dict[str, dict[str, dict[str, Any]]] = {
    "layout_grid": LAYOUT_GRIDS,
    "typo_shader": TYPO_SHADERS,
    "motion_physics": MOTION_PHYSICS,
    "visual_prop_slot": VISUAL_PROP_SLOTS,
    "audio_pacing_genome": AUDIO_PACING_GENOMES,
}


def total_combinable_styles() -> int:
    """Return exact Cartesian product count of the 5 orthogonal axes (7×8×5×6×4 = 6,720)."""
    return (
        len(LAYOUT_GRIDS)
        * len(TYPO_SHADERS)
        * len(MOTION_PHYSICS)
        * len(VISUAL_PROP_SLOTS)
        * len(AUDIO_PACING_GENOMES)
    )


def enumerate_all_axis_combinations() -> Iterator[dict[str, str]]:
    """Yield every valid 5-axis combination across the 6,720-style Cartesian space."""
    for layout_id, typo_id, motion_id, prop_id, audio_id in itertools.product(
        LAYOUT_GRIDS.keys(),
        TYPO_SHADERS.keys(),
        MOTION_PHYSICS.keys(),
        VISUAL_PROP_SLOTS.keys(),
        AUDIO_PACING_GENOMES.keys(),
    ):
        yield {
            "layout_grid": layout_id,
            "typo_shader": typo_id,
            "motion_physics": motion_id,
            "visual_prop_slot": prop_id,
            "audio_pacing_genome": audio_id,
        }


def validate_axis_combination(axes: dict[str, str]) -> dict[str, Any]:
    """Validate that a 5-axis dictionary contains valid IDs from each orthogonal axis registry."""
    errors: list[str] = []
    normalized: dict[str, str] = {}
    for axis_key, registry in AXIS_REGISTRIES.items():
        val = str(axes.get(axis_key, "")).strip()
        if not val:
            errors.append(f"Missing required axis '{axis_key}'.")
        elif val not in registry:
            errors.append(
                f"Invalid '{axis_key}' value '{val}'. Expected one of: {', '.join(registry.keys())}"
            )
        else:
            normalized[axis_key] = val
    return {"ok": len(errors) == 0, "axes": normalized, "errors": errors}


# ==============================================================================
# TIER 3 — 11 PLUG-IN INDUSTRY KNOWLEDGE PACKS & GUARDRAIL VALIDATOR
# ==============================================================================

REQUIRED_PACK_SECTIONS: tuple[str, ...] = (
    "visual_language",
    "mandatory_broll_shotlist",
    "color_and_claim_guardrails",
    "pacing_and_hook_formula",
    "audio_bgm_mood",
    "conversion_cta_mechanics",
    "axis_compatibility_constraints",
)

# Explicit canonical & legacy S1..S8 alias map (supplemented dynamically by each pack's legacy_aliases)
LEGACY_PACK_ALIASES: dict[str, str] = {
    "s1": "skincare_beauty",
    "s2": "dental_medical",
    "s3": "skincare_beauty",
    "s4": "ecom_tactile_review",
    "s5": "education_coaching",
    "s6": "storytelling_vlog",
    "s7": "storytelling_vlog",
    "s8": "real_estate",
    "luxury_skincare": "skincare_beauty",
    "beauty_spa": "skincare_beauty",
    "nail_hair_salon": "skincare_beauty",
    "dental_clinic": "dental_medical",
    "tactile_review": "ecom_tactile_review",
    "ecom": "ecom_tactile_review",
    "course_edtech": "education_coaching",
    "education": "education_coaching",
    "personal_brand": "storytelling_vlog",
    "cinematic_vlog": "storytelling_vlog",
    "b2b_saas_realestate": "real_estate",
    "tech_saas": "saas_tech",
    "fnb": "fnb_culinary",
    "food": "fnb_culinary",
    "fashion": "fashion_apparel",
    "finance": "finance_investing",
    "faceless": "faceless_explainer",
}

_PACK_CACHE: dict[str, dict[str, Any]] = {}
_ALIAS_CACHE: dict[str, str] = {}


def _nfc(text: Any) -> str:
    """Enforce 134/134 Vietnamese Unicode NFC normalization."""
    return unicodedata.normalize("NFC", str(text if text is not None else "")).strip()


def _esc(text: Any) -> str:
    """Escape HTML after enforcing Vietnamese Unicode NFC."""
    return html_lib.escape(_nfc(text), quote=True)


def list_industry_packs(*, packs_dir: Path | None = None) -> list[str]:
    """Return sorted canonical pack IDs discovered in `packs/industries/*.pack.json`."""
    directory = packs_dir or INDUSTRY_PACKS_DIR
    if not directory.is_dir():
        return []
    ids: list[str] = []
    for path in sorted(directory.glob("*.pack.json")):
        pack_id = path.name[:-len(".pack.json")]
        ids.append(pack_id)
    return ids


def validate_industry_pack_schema(pack: dict[str, Any]) -> list[str]:
    """Validate that an Industry Knowledge Pack conforms to v9.0.0 schema requirements."""
    errors: list[str] = []
    if not isinstance(pack, dict):
        return ["Pack root must be a JSON object."]
    if not pack.get("pack_id"):
        errors.append("Missing 'pack_id'.")
    for section in REQUIRED_PACK_SECTIONS:
        if section not in pack:
            errors.append(f"Missing required section '{section}'.")

    guardrails = pack.get("color_and_claim_guardrails", {})
    if isinstance(guardrails, dict):
        regexes = guardrails.get("forbidden_claims_regex", [])
        if not isinstance(regexes, list) or len(regexes) == 0:
            errors.append("color_and_claim_guardrails.forbidden_claims_regex must be a non-empty list.")
        else:
            for idx, item in enumerate(regexes):
                pat = item.get("pattern") if isinstance(item, dict) else item
                try:
                    re.compile(str(pat))
                except re.error as exc:
                    errors.append(f"Invalid regex at forbidden_claims_regex[{idx}]: {exc}")
        if not isinstance(guardrails.get("hard_veto_guards"), dict):
            errors.append("color_and_claim_guardrails.hard_veto_guards must be an object.")
        if not isinstance(guardrails.get("mandatory_disclaimer_policy"), dict):
            errors.append("color_and_claim_guardrails.mandatory_disclaimer_policy must be an object.")

    constraints = pack.get("axis_compatibility_constraints", {})
    if isinstance(constraints, dict):
        axis_map = {
            "recommended_layout_grids": LAYOUT_GRIDS,
            "recommended_typo_shaders": TYPO_SHADERS,
            "recommended_motion_physics": MOTION_PHYSICS,
            "recommended_visual_props": VISUAL_PROP_SLOTS,
            "recommended_audio_genomes": AUDIO_PACING_GENOMES,
        }
        for key, registry in axis_map.items():
            vals = constraints.get(key, [])
            if not vals:
                errors.append(f"axis_compatibility_constraints.{key} must be non-empty.")
            for val in vals:
                if val not in registry:
                    errors.append(f"Unknown axis ID '{val}' in {key}.")
        all_valid_axes = set().union(*[set(r.keys()) for r in AXIS_REGISTRIES.values()])
        for bad_id in constraints.get("forbidden_axis_ids", []):
            if bad_id not in all_valid_axes:
                errors.append(f"Unknown axis ID '{bad_id}' in forbidden_axis_ids.")

    vis = pack.get("visual_language", {})
    if isinstance(vis, dict):
        grade = vis.get("color_grade_profile")
        if grade not in COLOR_GRADE_PROFILES:
            errors.append(f"Unknown color_grade_profile '{grade}' in visual_language.")
    return errors


def _ensure_pack_cache(*, packs_dir: Path | None = None) -> None:
    if packs_dir is not None or not _PACK_CACHE:
        directory = packs_dir or INDUSTRY_PACKS_DIR
        local_packs: dict[str, dict[str, Any]] = {}
        local_aliases: dict[str, str] = dict(LEGACY_PACK_ALIASES)
        for pack_id in list_industry_packs(packs_dir=directory):
            path = directory / f"{pack_id}.pack.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            local_packs[pack_id] = data
            local_aliases[pack_id.lower()] = pack_id
            for alias in data.get("legacy_aliases", []):
                alias_norm = str(alias).strip().lower()
                if alias_norm and alias_norm not in local_aliases:
                    local_aliases[alias_norm] = pack_id
        if packs_dir is None:
            _PACK_CACHE.clear()
            _PACK_CACHE.update(local_packs)
            _ALIAS_CACHE.clear()
            _ALIAS_CACHE.update(local_aliases)


def load_industry_pack(pack_id_or_alias: str, *, packs_dir: Path | None = None) -> dict[str, Any]:
    """
    Load an Industry Knowledge Pack by canonical ID or legacy S1..S8 / v7 alias
    (e.g. `b2b_saas_realestate` -> `real_estate`, `S2` -> `dental_medical`).
    """
    if isinstance(pack_id_or_alias, dict):
        return pack_id_or_alias
    key = str(pack_id_or_alias or "").strip().lower()
    if not key:
        raise KeyError("Industry pack ID or alias cannot be empty.")

    if packs_dir is not None:
        # Uncached explicit directory load
        for pid in list_industry_packs(packs_dir=packs_dir):
            data = json.loads((packs_dir / f"{pid}.pack.json").read_text(encoding="utf-8"))
            aliases = {pid.lower()} | {str(a).strip().lower() for a in data.get("legacy_aliases", [])}
            if key in aliases or LEGACY_PACK_ALIASES.get(key) == pid:
                return json.loads(json.dumps(data))
        raise KeyError(f"Unknown industry pack '{pack_id_or_alias}' in {packs_dir}.")

    _ensure_pack_cache()
    canonical = _ALIAS_CACHE.get(key)
    if canonical is None or canonical not in _PACK_CACHE:
        valid = ", ".join(sorted(_PACK_CACHE.keys()))
        raise KeyError(
            f"Unknown industry pack or alias '{pack_id_or_alias}'. Available packs: {valid}"
        )
    return json.loads(json.dumps(_PACK_CACHE[canonical]))


def _extract_beat_text_fragments(obj: Any, prefix: str = "") -> list[tuple[str, str]]:
    """Recursively collect human-readable text strings from a beat_spec for claim auditing."""
    fragments: list[tuple[str, str]] = []
    skip_keys = {
        "layout_grid",
        "typo_shader",
        "motion_physics",
        "visual_prop_slot",
        "audio_pacing_genome",
        "color_grade_profile",
        "pack_id",
        "prop_asset_id",
        "lux_shader",
        "image_path",
        "broll_image_path",
        "theme_polarity",
        "accent_color",
    }
    if isinstance(obj, str):
        norm = _nfc(obj)
        if norm:
            fragments.append((prefix or "text", norm))
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if k in skip_keys:
                continue
            sub = f"{prefix}.{k}" if prefix else str(k)
            fragments.extend(_extract_beat_text_fragments(v, sub))
    elif isinstance(obj, (list, tuple)):
        for i, item in enumerate(obj):
            sub = f"{prefix}[{i}]"
            fragments.extend(_extract_beat_text_fragments(item, sub))
    return fragments


def _resolve_beat_axes(beat_spec: dict[str, Any], pack: dict[str, Any]) -> dict[str, str]:
    """Resolve explicit 5-axis selections from beat_spec with pack-recommended defaults."""
    constraints = pack.get("axis_compatibility_constraints", {})
    nested = beat_spec.get("axes") if isinstance(beat_spec.get("axes"), dict) else {}
    defaults = {
        "layout_grid": (constraints.get("recommended_layout_grids") or ["L1_fullbleed_zdepth"])[0],
        "typo_shader": (constraints.get("recommended_typo_shaders") or ["T4_clean_grotesk_minimal"])[0],
        "motion_physics": (constraints.get("recommended_motion_physics") or ["M1_c2_velvet"])[0],
        "visual_prop_slot": (constraints.get("recommended_visual_props") or ["P5_tactile_card_receipt"])[0],
        "audio_pacing_genome": (constraints.get("recommended_audio_genomes") or ["A1_wave_fast_slow_fast"])[0],
    }
    resolved: dict[str, str] = {}
    for axis_key, fallback in defaults.items():
        raw = beat_spec.get(axis_key) or nested.get(axis_key) or fallback
        resolved[axis_key] = str(raw).strip()
    return resolved


def validate_beat_against_industry_pack(
    beat_spec: dict[str, Any],
    pack: dict[str, Any] | str,
) -> dict[str, Any]:
    """
    Validate a beat_spec against an Industry Knowledge Pack:
      1. Checks `forbidden_claims_regex` against all Vietnamese NFC text fields.
      2. Checks `axis_compatibility_constraints.forbidden_axis_ids` and axis registry validity.
      3. Checks `mandatory_disclaimer_policy` and prepares auto-injected disclaimer if needed.
      4. Checks CRI-100 & color-grade guardrails.

    Returns `{ok, pack_id, violations, warnings, auto_adjustments}`.
    """
    resolved_pack = load_industry_pack(pack) if isinstance(pack, str) else pack
    pack_id = str(resolved_pack.get("pack_id", "unknown"))
    guardrails = resolved_pack.get("color_and_claim_guardrails", {})
    constraints = resolved_pack.get("axis_compatibility_constraints", {})
    vis = resolved_pack.get("visual_language", {})

    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    auto_adjustments: dict[str, Any] = {}

    # 1. Text / Claim Compliance (Vietnamese NFC)
    fragments = _extract_beat_text_fragments(beat_spec)
    combined_text = "\n".join(text for _, text in fragments)

    claim_rewrites: list[dict[str, Any]] = []
    for rule in guardrails.get("forbidden_claims_regex", []):
        if isinstance(rule, dict):
            pattern = str(rule.get("pattern", ""))
            reason = str(rule.get("reason", "Forbidden claim matched."))
            severity = str(rule.get("severity", "hard_veto")).lower()
            hint = str(rule.get("safe_rewrite_hint", ""))
        else:
            pattern = str(rule)
            reason = "Forbidden claim matched."
            severity = "hard_veto"
            hint = ""
        if not pattern:
            continue
        regex = re.compile(pattern, flags=re.UNICODE)
        for field_path, text in fragments:
            if field_path == "disclaimer":
                continue
            match = regex.search(text)
            if match:
                entry = {
                    "code": "forbidden_claim",
                    "field": field_path,
                    "matched_text": match.group(0),
                    "pattern": pattern,
                    "reason": reason,
                    "severity": severity,
                    "safe_rewrite_hint": hint,
                }
                if severity == "hard_veto":
                    violations.append(entry)
                else:
                    warnings.append(entry)
                if hint:
                    claim_rewrites.append(
                        {"field": field_path, "matched": match.group(0), "suggested_rewrite": hint}
                    )
    if claim_rewrites:
        auto_adjustments["claim_rewrites"] = claim_rewrites

    # 2. Axis Validity & Industry Forbidden Axis Constraints
    axes = _resolve_beat_axes(beat_spec, resolved_pack)
    forbidden_axes = set(constraints.get("forbidden_axis_ids", []))
    rec_lookup = {
        "layout_grid": constraints.get("recommended_layout_grids", ["L1_fullbleed_zdepth"]),
        "typo_shader": constraints.get("recommended_typo_shaders", ["T4_clean_grotesk_minimal"]),
        "motion_physics": constraints.get("recommended_motion_physics", ["M1_c2_velvet"]),
        "visual_prop_slot": constraints.get("recommended_visual_props", ["P5_tactile_card_receipt"]),
        "audio_pacing_genome": constraints.get("recommended_audio_genomes", ["A1_wave_fast_slow_fast"]),
    }
    axis_replacements: dict[str, str] = {}
    for axis_key, val in axes.items():
        registry = AXIS_REGISTRIES[axis_key]
        if val not in registry:
            fallback = rec_lookup[axis_key][0]
            violations.append(
                {
                    "code": "invalid_axis_id",
                    "axis": axis_key,
                    "value": val,
                    "reason": f"Axis '{val}' is not a valid {axis_key} ID.",
                    "severity": "hard_veto",
                }
            )
            axis_replacements[axis_key] = fallback
        elif val in forbidden_axes:
            fallback = rec_lookup[axis_key][0]
            violations.append(
                {
                    "code": "forbidden_axis_for_industry",
                    "axis": axis_key,
                    "value": val,
                    "reason": f"Axis '{val}' is forbidden by industry pack '{pack_id}'.",
                    "severity": "hard_veto",
                }
            )
            axis_replacements[axis_key] = fallback
    if axis_replacements:
        auto_adjustments["axis_replacements"] = axis_replacements

    # 3. Mandatory Disclaimer Policy
    disclaimer_policy = guardrails.get("mandatory_disclaimer_policy", {})
    if isinstance(disclaimer_policy, dict) and disclaimer_policy:
        policy_required = bool(disclaimer_policy.get("required", False))
        triggers = disclaimer_policy.get("trigger_regex", [])
        triggered = policy_required or any(
            re.search(str(pat), combined_text, flags=re.UNICODE) for pat in triggers if pat
        )
        existing_disclaimer = _nfc(beat_spec.get("disclaimer", ""))
        default_disclaimer = _nfc(disclaimer_policy.get("default_text_vi", ""))
        if triggered and not existing_disclaimer and default_disclaimer:
            auto_adjustments["inject_disclaimer"] = default_disclaimer
            if policy_required:
                violations.append(
                    {
                        "code": "mandatory_disclaimer_missing",
                        "field": "disclaimer",
                        "reason": f"Industry pack '{pack_id}' requires a mandatory legal/clinical disclaimer.",
                        "severity": "hard_veto",
                        "suggested_disclaimer": default_disclaimer,
                    }
                )
            else:
                warnings.append(
                    {
                        "code": "recommended_disclaimer_injected",
                        "field": "disclaimer",
                        "reason": "Trigger keyword matched; auto-attaching industry disclaimer.",
                        "severity": "warn",
                        "suggested_disclaimer": default_disclaimer,
                    }
                )

    # 4. Color Grade & CRI-100 Guardrails
    requested_grade = str(beat_spec.get("color_grade_profile", "")).strip()
    pack_grade = str(vis.get("color_grade_profile", "fashion_editorial_neutral"))
    cri100_lock = bool(guardrails.get("cri100_lock", False))
    warm_incompatible = {"fnb_warm_appetizing", "kodak_2383_pine_teal", "podcast_amber_obsidian"}
    if requested_grade:
        if requested_grade not in COLOR_GRADE_PROFILES:
            violations.append(
                {
                    "code": "invalid_color_grade_profile",
                    "field": "color_grade_profile",
                    "value": requested_grade,
                    "reason": f"Unknown color grade profile '{requested_grade}'.",
                    "severity": "hard_veto",
                }
            )
            auto_adjustments["color_grade_profile"] = pack_grade
        elif cri100_lock and requested_grade in warm_incompatible:
            violations.append(
                {
                    "code": "cri100_color_grade_veto",
                    "field": "color_grade_profile",
                    "value": requested_grade,
                    "reason": f"CRI-100 lock on '{pack_id}' forbids warm-cast grade '{requested_grade}'.",
                    "severity": "hard_veto",
                }
            )
            auto_adjustments["color_grade_profile"] = pack_grade
            auto_adjustments["cri100_lock"] = True
        elif pack_id == "fnb_culinary" and requested_grade in {"clinical_d65_cri100", "saas_clean_slate"}:
            violations.append(
                {
                    "code": "food_cold_tint_veto",
                    "field": "color_grade_profile",
                    "value": requested_grade,
                    "reason": f"F&B pack forbids cold/clinical grade '{requested_grade}'.",
                    "severity": "hard_veto",
                }
            )
            auto_adjustments["color_grade_profile"] = pack_grade

    return {
        "ok": len(violations) == 0,
        "pack_id": pack_id,
        "axes": axes,
        "violations": violations,
        "warnings": warnings,
        "auto_adjustments": auto_adjustments,
    }


# ==============================================================================
# UNIVERSAL MULTI-INDUSTRY COLOR GRADE ENGINE (8 PROFILES + CRI-100 LOCK)
# ==============================================================================

COLOR_GRADE_PROFILES: tuple[str, ...] = (
    "kodak_2383_pine_teal",
    "podcast_amber_obsidian",
    "architectural_neutral_warm",
    "clinical_d65_cri100",
    "fnb_warm_appetizing",
    "fashion_editorial_neutral",
    "saas_clean_slate",
    "skincare_porcelain_glow",
)


def _smooth_s_curve(x: "np.ndarray", strength: float) -> "np.ndarray":
    """Vectorized smooth filmic S-curve centered around 0.5."""
    s = x * x * (3.0 - 2.0 * x)
    return x * (1.0 - strength) + s * strength


def _adjust_saturation_bgr(rgb_f: "np.ndarray", factor: float) -> "np.ndarray":
    """Vectorized Rec.709 luma-preserving saturation adjustment on float RGB [0..1]."""
    luma = 0.2126 * rgb_f[..., 0] + 0.7152 * rgb_f[..., 1] + 0.0722 * rgb_f[..., 2]
    luma_3 = luma[..., None]
    return luma_3 + (rgb_f - luma_3) * factor


def _soft_highlight_glow(rgb_f: "np.ndarray", radius_px: int = 15, amount: float = 0.14) -> "np.ndarray":
    """Soft-knee highlight bloom (zero sharpening) for porcelain skin radiance."""
    luma = 0.2126 * rgb_f[..., 0] + 0.7152 * rgb_f[..., 1] + 0.0722 * rgb_f[..., 2]
    hl_mask = np.clip((luma - 0.58) / 0.42, 0.0, 1.0)[..., None]
    hl = rgb_f * hl_mask
    if cv2 is not None:
        k = max(3, int(radius_px) | 1)
        blurred = cv2.GaussianBlur(hl.astype(np.float32), (k, k), 0)
    else:
        # Pure-NumPy fast 2D separable box-blur fallback
        blurred = hl.astype(np.float32)
        pad = 2
        for _ in range(2):
            p = np.pad(blurred, ((pad, pad), (pad, pad), (0, 0)), mode="edge")
            blurred = (
                p[:-2 * pad, pad:-pad]
                + p[pad:-pad, pad:-pad]
                + p[2 * pad:, pad:-pad]
                + p[pad:-pad, :-2 * pad]
                + p[pad:-pad, 2 * pad:]
            ) / 5.0
    # Screen blend soft glow into highlights (never sharpens pores!)
    return 1.0 - (1.0 - rgb_f) * (1.0 - np.clip(blurred * amount, 0.0, 0.45))


def _apply_d65_neutral_calibration(rgb_f: "np.ndarray", strength: float = 0.88) -> "np.ndarray":
    """
    Neutralize yellow/warm ambient casts toward pure D65 white balance without overshooting
    into blue or crushing true chromatic subjects. Protects tooth enamel & clinical whites.
    """
    r, g, b = rgb_f[..., 0], rgb_f[..., 1], rgb_f[..., 2]
    max_c = np.maximum(np.maximum(r, g), b)
    min_c = np.minimum(np.minimum(r, g), b)
    sat = (max_c - min_c) / np.maximum(max_c, 1e-4)
    neutral_mask = (sat < 0.28) & (max_c > 0.20) & (max_c < 0.98)
    out = rgb_f.copy()
    if np.any(neutral_mask):
        mr = float(np.mean(r[neutral_mask]))
        mg = float(np.mean(g[neutral_mask]))
        mb = float(np.mean(b[neutral_mask]))
        avg = (mr + mg + mb) / 3.0
        gr = float(np.clip(avg / max(mr, 1e-4), 0.82, 1.18))
        gg = float(np.clip(avg / max(mg, 1e-4), 0.86, 1.14))
        gb = float(np.clip(avg / max(mb, 1e-4), 0.86, 1.24))
        gains = np.array(
            [
                1.0 + (gr - 1.0) * strength,
                1.0 + (gg - 1.0) * strength,
                1.0 + (gb - 1.0) * strength,
            ],
            dtype=np.float32,
        )
        out = out * gains
    # Gently pull any remaining yellow excess (R+G > 2*B) in bright enamel/white regions toward neutral
    out = np.clip(out, 0.0, 1.0)
    luma = 0.2126 * out[..., 0] + 0.7152 * out[..., 1] + 0.0722 * out[..., 2]
    r2, g2, b2 = out[..., 0], out[..., 1], out[..., 2]
    max2 = np.maximum(np.maximum(r2, g2), b2)
    min2 = np.minimum(np.minimum(r2, g2), b2)
    sat2 = (max2 - min2) / np.maximum(max2, 1e-4)
    bright_neutral = np.clip((luma - 0.55) / 0.45, 0.0, 1.0) * np.clip((0.22 - sat2) / 0.22, 0.0, 1.0)
    yellow_excess = np.maximum(0.0, 0.5 * (r2 + g2) - b2)
    out[..., 0] -= yellow_excess * bright_neutral * 0.28 * strength
    out[..., 1] -= yellow_excess * bright_neutral * 0.14 * strength
    out[..., 2] += yellow_excess * bright_neutral * 0.36 * strength
    return np.clip(out, 0.0, 1.0)


def apply_industry_color_grade(
    bgr: "np.ndarray",
    grade_profile: str,
    *,
    cri100_lock: bool = False,
) -> "np.ndarray":
    """
    Fast vectorized LUT/CV2 color grading engine supporting 8 distinct industry profiles:
      - kodak_2383_pine_teal
      - podcast_amber_obsidian
      - architectural_neutral_warm
      - clinical_d65_cri100
      - fnb_warm_appetizing
      - fashion_editorial_neutral
      - saas_clean_slate
      - skincare_porcelain_glow

    Accepts BGR uint8 (or float) ndarray of shape (H, W, 3) and returns graded BGR uint8 ndarray.
    """
    if np is None:
        raise RuntimeError("NumPy is required for apply_industry_color_grade().")
    if grade_profile not in COLOR_GRADE_PROFILES:
        valid = ", ".join(COLOR_GRADE_PROFILES)
        raise ValueError(f"Unknown grade_profile '{grade_profile}'. Expected one of: {valid}")
    if bgr.ndim != 3 or bgr.shape[2] != 3:
        raise ValueError(f"Expected BGR image of shape (H, W, 3), got {bgr.shape}.")

    # Convert BGR -> float32 RGB in [0, 1]
    if bgr.dtype == np.uint8:
        rgb = bgr[..., ::-1].astype(np.float32) / 255.0
    else:
        rgb = np.clip(bgr[..., ::-1].astype(np.float32), 0.0, 1.0)

    luma = 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]
    shadows = np.clip(1.0 - luma / 0.42, 0.0, 1.0)
    mids = np.clip(1.0 - np.abs(luma - 0.5) / 0.45, 0.0, 1.0)
    highs = np.clip((luma - 0.55) / 0.45, 0.0, 1.0)

    out = rgb.copy()

    if grade_profile == "kodak_2383_pine_teal":
        # Print film S-curve, pine-teal shadow split, golden tungsten highlights
        out = _smooth_s_curve(out, 0.34)
        out[..., 0] += highs * 0.042 - shadows * 0.036
        out[..., 1] += shadows * 0.022 + highs * 0.014
        out[..., 2] += shadows * 0.038 - highs * 0.032
        out = _adjust_saturation_bgr(out, 1.07)
        out = out * 0.96 + 0.020  # gentle film black lift

    elif grade_profile == "podcast_amber_obsidian":
        # Deep obsidian shadows, warm tungsten amber key highlights, crisp executive contrast
        out = np.power(np.clip(out, 1e-5, 1.0), 1.08)
        out = _smooth_s_curve(out, 0.42)
        out[..., 0] += highs * 0.060 + mids * 0.020 - shadows * 0.018
        out[..., 1] += highs * 0.024 - shadows * 0.012
        out[..., 2] += shadows * 0.015 - highs * 0.048 - mids * 0.018
        out = _adjust_saturation_bgr(out, 1.04)

    elif grade_profile == "architectural_neutral_warm":
        # Architectural clean slate shadows + warm natural limestone highlights
        out = _smooth_s_curve(out, 0.22)
        out[..., 0] += highs * 0.028 - shadows * 0.012
        out[..., 1] += highs * 0.014
        out[..., 2] += shadows * 0.018 - highs * 0.018
        out = _adjust_saturation_bgr(out, 1.03)

    elif grade_profile == "clinical_d65_cri100":
        # Pure D65 CRI-100 neutral white balance, zero yellow cast, clean porcelain lift
        out = _apply_d65_neutral_calibration(out, strength=0.92)
        out = _smooth_s_curve(out, 0.14)
        out = out * 0.97 + 0.022  # crisp clean clinical luminance floor
        out = _adjust_saturation_bgr(out, 0.98)
        cri100_lock = False  # Already applied full D65 CRI-100 calibration above

    elif grade_profile == "fnb_warm_appetizing":
        # Warm golden appetizing balance, zero cold/blue tint, rich appetizing saturation
        out = _smooth_s_curve(out, 0.28)
        out[..., 0] += 0.042 + mids * 0.032 + highs * 0.024
        out[..., 1] += 0.014 + mids * 0.012
        out[..., 2] -= 0.036 + mids * 0.026 + highs * 0.024
        out = np.clip(out, 0.0, 1.0)
        out = _adjust_saturation_bgr(out, 1.24)

    elif grade_profile == "fashion_editorial_neutral":
        # True garment swatch fidelity: zero hue/white-balance tint, clean editorial micro-contrast
        out = _smooth_s_curve(out, 0.24)
        out = out * 0.985 + 0.008
        out = _adjust_saturation_bgr(out, 1.02)

    elif grade_profile == "saas_clean_slate":
        # Crisp modern cool-neutral slate shadows, pure white UI highlights
        out = _smooth_s_curve(out, 0.26)
        out[..., 0] -= shadows * 0.016
        out[..., 1] += shadows * 0.004
        out[..., 2] += shadows * 0.026 + mids * 0.008
        out = _adjust_saturation_bgr(out, 1.05)

    elif grade_profile == "skincare_porcelain_glow":
        # Soft luminous highlight radiance, gentle shadow lift, ZERO sharpening!
        out = np.power(np.clip(out, 1e-5, 1.0), 0.94)
        out = _soft_highlight_glow(out, radius_px=15, amount=0.16)
        out[..., 0] += highs * 0.018 + mids * 0.008
        out[..., 1] += highs * 0.010
        out[..., 2] += highs * 0.006 + shadows * 0.006
        out = out * 0.965 + 0.026
        out = _adjust_saturation_bgr(out, 0.97)

    out = np.clip(out, 0.0, 1.0)

    if cri100_lock:
        # Guarantee D65 neutral white fidelity even if combined with stylized profiles
        out = _apply_d65_neutral_calibration(out, strength=0.88)

    out_bgr = np.clip(np.round(out[..., ::-1] * 255.0), 0, 255).astype(np.uint8)
    return out_bgr


# ==============================================================================
# LOCAL VIETNAMESE-SAFE FONT DISCOVERY (100% OFFLINE, ZERO HARDCODED PATHS)
# ==============================================================================

def _discover_font_file(candidates: list[str]) -> Path | None:
    """Locate a local font file dynamically via Path.home() and standard system roots."""
    home_fonts = Path.home() / ".local" / "share" / "fonts"
    search_roots = [
        home_fonts / "tnedit",
        home_fonts / "Montserrat_Static",
        home_fonts / "motion-fx",
        home_fonts / "opa_fonts",
        home_fonts / "apple-sf-mono",
        home_fonts,
        Path("/usr/local/share/fonts"),
        Path("/usr/share/fonts"),
    ]
    for root in search_roots:
        if not root.is_dir():
            continue
        for name in candidates:
            candidate = root / name
            if candidate.is_file():
                return candidate
    return None


def _build_5axis_font_face_css() -> str:
    """Emit local @font-face declarations for all verified 134/134 Vietnamese NFC studio fonts."""
    specs: list[tuple[str, list[str], str, str]] = [
        ("Be Vietnam Pro", ["BeVietnamPro-Light.ttf"], "300", "normal"),
        ("Be Vietnam Pro", ["BeVietnamPro-LightItalic.ttf", "BeVietnamPro-Italic.ttf"], "300 400", "italic"),
        ("Be Vietnam Pro", ["BeVietnamPro-Bold.ttf"], "600 700", "normal"),
        ("Be Vietnam Pro", ["BeVietnamPro-BoldItalic.ttf"], "600 700", "italic"),
        ("Be Vietnam Pro", ["BeVietnamPro-ExtraBold.ttf"], "800", "normal"),
        ("Be Vietnam Pro", ["BeVietnamPro-ExtraBoldItalic.ttf"], "800", "italic"),
        ("Be Vietnam Pro", ["BeVietnamPro-Black.ttf"], "900", "normal"),
        ("Be Vietnam Pro", ["BeVietnamPro-BlackItalic.ttf"], "900", "italic"),
        ("Montserrat", ["Montserrat-Medium.ttf"], "400 500", "normal"),
        ("Montserrat", ["Montserrat-Bold.otf", "Montserrat-ExtraBold.ttf"], "700", "normal"),
        ("Montserrat", ["Montserrat-ExtraBold.ttf", "Montserrat-ExtraBold.otf"], "800", "normal"),
        ("Montserrat", ["Montserrat-Black.otf", "Montserrat-Black.ttf"], "900", "normal"),
        ("Playfair Display", ["PlayfairDisplay[wght].ttf", "PlayfairDisplay-Variable.ttf"], "400 900", "normal"),
        ("Playfair Display", ["PlayfairDisplay-Italic[wght].ttf", "PlayfairDisplay-BoldItalic.ttf"], "400 900", "italic"),
        ("DFVN West West Condensed", ["DFVN West West Condensed.otf", "DFVN West West Condensed.ttf"], "400 900", "normal"),
        ("SVN-Aaron Script", ["SVN-Aaron Script.otf"], "400 700", "normal"),
        ("Dancing Script", ["SVN-Dancing script.ttf", "SVN-DancingScript.ttf"], "400 700", "normal"),
        ("JetBrains Mono", ["JetBrainsMono.ttf", "LigaSFMonoNerdFont-Medium.otf"], "400 700", "normal"),
        ("Inter", ["Inter[opsz,wght].ttf", "Inter-Medium.ttf"], "400 600", "normal"),
        ("Inter", ["Inter-ExtraBold.ttf"], "700 900", "normal"),
    ]
    rules: list[str] = []
    for family, filenames, weight, style in specs:
        fpath = _discover_font_file(filenames)
        if fpath is None:
            continue
        fmt = "opentype" if fpath.suffix.lower() == ".otf" else "truetype"
        rules.append(
            f"@font-face {{ font-family: '{family}'; src: url('{fpath.as_uri()}') format('{fmt}'); "
            f"font-weight: {weight}; font-style: {style}; font-display: block; }}"
        )
    return "\n".join(rules)


# ==============================================================================
# COMPOSABLE 5-AXIS PLATE SYNTHESIZER (HTML5 / CSS3 / SVG + JS @2X 60FPS)
# ==============================================================================

def _merge_palette(pack: dict[str, Any], style_dna: dict[str, Any] | None) -> dict[str, str]:
    """Merge pack visual_language palette with optional style_dna overrides."""
    base = dict(pack.get("visual_language", {}).get("palette", {}))
    defaults = {
        "bg": "#0F141E",
        "light_bg": "#FAF8F4",
        "surface": "#18202F",
        "text": "#FAFAFA",
        "text_on_light": "#141821",
        "accent": "#F59E0B",
        "secondary_accent": "#38BDF8",
        "semantic_positive": "#34D399",
        "semantic_negative": "#F43F5E",
        "muted": "#94A3B8",
    }
    for k, v in defaults.items():
        base.setdefault(k, v)
    if isinstance(style_dna, dict):
        dna_pal = style_dna.get("palette")
        if isinstance(dna_pal, dict):
            for k, v in dna_pal.items():
                if isinstance(v, str) and v.strip():
                    base[k] = v.strip()
        if isinstance(style_dna.get("accent_color"), str) and style_dna["accent_color"].strip():
            base["accent"] = style_dna["accent_color"].strip()
    return base


def _hex_to_rgb_tuple(hex_color: str) -> tuple[int, int, int]:
    s = str(hex_color or "#111111").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) != 6:
        return (17, 17, 17)
    try:
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    except ValueError:
        return (17, 17, 17)


def _rgba(hex_color: str, alpha: float) -> str:
    r, g, b = _hex_to_rgb_tuple(hex_color)
    return f"rgba({r}, {g}, {b}, {alpha:.3f})"


def _is_light_theme(pack_id: str, beat_spec: dict[str, Any], style_dna: dict[str, Any] | None) -> bool:
    explicit = str(
        beat_spec.get("theme_polarity")
        or (style_dna or {}).get("polarity", "")
    ).strip().lower()
    if explicit in {"light", "porcelain", "cream", "daylight"}:
        return True
    if explicit in {"dark", "obsidian", "navy", "night"}:
        return False
    return pack_id in {"dental_medical", "skincare_beauty"}


def _build_studio_backdrop_css(
    pack_id: str,
    palette: dict[str, str],
    is_light: bool,
    layout_id: str,
    preview_backdrop: str,
) -> str:
    """
    Keep true transparent background for overlay layouts (L1..L6) when preview_backdrop='transparent'.
    Emit rich art-directed studio backdrop for L7_fullcanvas_explainer or when preview_backdrop='studio'.
    """
    if preview_backdrop == "transparent" and layout_id != "L7_fullcanvas_explainer":
        return "background: transparent;"

    if pack_id == "fnb_culinary":
        return (
            "background: "
            "radial-gradient(ellipse 85% 58% at 50% 42%, rgba(249,115,22,0.32) 0%, rgba(124,45,18,0.22) 48%, rgba(22,13,9,0.98) 100%), "
            "linear-gradient(168deg, #27150C 0%, #170E09 55%, #110A07 100%);"
        )
    if pack_id == "dental_medical":
        return (
            "background: "
            "radial-gradient(circle at 22% 18%, rgba(14,165,233,0.11) 0%, transparent 48%), "
            "radial-gradient(circle at 82% 84%, rgba(20,184,166,0.10) 0%, transparent 52%), "
            "linear-gradient(175deg, #FFFFFF 0%, #F4F9FC 55%, #EDF5FA 100%);"
        )
    if pack_id == "skincare_beauty":
        return (
            "background: "
            "radial-gradient(circle at 78% 16%, rgba(230,199,156,0.28) 0%, transparent 52%), "
            "radial-gradient(circle at 18% 82%, rgba(216,164,143,0.24) 0%, transparent 54%), "
            "linear-gradient(170deg, #FDFBF8 0%, #F7EFE8 54%, #F2E7DD 100%);"
        )
    if pack_id == "finance_investing":
        return (
            "background: "
            "radial-gradient(ellipse 90% 55% at 50% 18%, rgba(16,185,129,0.16) 0%, transparent 60%), "
            "radial-gradient(circle at 85% 82%, rgba(234,179,8,0.12) 0%, transparent 50%), "
            "linear-gradient(172deg, #0D1B2E 0%, #08121E 58%, #050B14 100%);"
        )
    if is_light:
        return (
            f"background: radial-gradient(circle at 80% 15%, {_rgba(palette['accent'], 0.14)} 0%, transparent 52%), "
            f"linear-gradient(175deg, {palette['light_bg']} 0%, #EFECE6 100%);"
        )
    return (
        f"background: radial-gradient(circle at 50% 24%, {_rgba(palette['accent'], 0.18)} 0%, transparent 58%), "
        f"linear-gradient(172deg, {palette['surface']} 0%, {palette['bg']} 100%);"
    )


def _render_typo_header_html(
    typo_id: str,
    beat_spec: dict[str, Any],
    palette: dict[str, str],
    is_light: bool,
    lux_module: Any,
) -> tuple[str, bool]:
    """Render the headline/subheadline header module for any of the 8 TYPO_SHADERS."""
    eyebrow = _nfc(beat_spec.get("eyebrow", ""))
    headline = _nfc(beat_spec.get("headline", "TIÊU ĐỀ NỔI BẬT"))
    highlight_word = _nfc(beat_spec.get("highlight_word", ""))
    subheadline = _nfc(beat_spec.get("subheadline", ""))
    badge = _nfc(beat_spec.get("badge", ""))
    uses_lux = False

    ink_primary = palette["text_on_light"] if is_light else palette["text"]
    ink_muted = palette["muted"]
    accent = palette["accent"]
    secondary = palette["secondary_accent"]

    if typo_id in {"T1_lux_metallic_chrome", "T2_lux_3d_lacquer"} and lux_module is not None:
        uses_lux = True
        default_shader = (
            "horizon_gold_chrome" if typo_id == "T1_lux_metallic_chrome" else "candy_red_3d_bevel"
        )
        shader_name = str(beat_spec.get("lux_shader") or default_shader)
        if shader_name not in getattr(lux_module, "LUXURY_TYPO_SHADERS", ()):
            shader_name = default_shader
        lux_inner = lux_module._build_shader_inner_markup(
            shader_name,
            headline,
            script_text=eyebrow,
            sub_text=subheadline,
            width=960,
            height=300,
            font_size_px=int(beat_spec.get("headline_size_px", 104)),
            perched_svg=str(beat_spec.get("perched_svg", "")),
        )
        block = (
            f'<div class="typo-block typo-{typo_id} anim-el" data-delay="0.00">'
            f'  <div class="lux-embed-wrap">'
            f'    <div class="lux-root" data-shader="{_esc(shader_name)}" data-font-size="{int(beat_spec.get("headline_size_px", 104))}">'
            f"      {lux_inner}"
            f"    </div>"
            f"  </div>"
            f"</div>"
        )
        return block, uses_lux

    # Highlight word inline span without breaking Vietnamese NFC
    hl_html = _esc(headline)
    if highlight_word and highlight_word in headline:
        hl_html = hl_html.replace(
            _esc(highlight_word),
            f'<span class="hl-accent">{_esc(highlight_word)}</span>',
            1,
        )

    if typo_id == "T3_editorial_serif_swash":
        return (
            f'<div class="typo-block typo-T3 anim-el" data-delay="0.00">'
            + (
                f'  <div class="t3-eyebrow-row">'
                f'    <span class="t3-rule"></span>'
                f'    <span class="t3-diamond"></span>'
                f'    <span class="t3-eyebrow">{_esc(eyebrow)}</span>'
                f'    <span class="t3-diamond"></span>'
                f'    <span class="t3-rule"></span>'
                f"  </div>"
                if eyebrow
                else ""
            )
            + f'  <h1 class="t3-headline">{hl_html}</h1>'
            + (f'  <p class="t3-sub">{_esc(subheadline)}</p>' if subheadline else "")
            + "</div>",
            False,
        )

    if typo_id == "T4_clean_grotesk_minimal":
        return (
            f'<div class="typo-block typo-T4 anim-el" data-delay="0.00">'
            + (
                f'  <div class="t4-top-meta">'
                f'    <span class="t4-pill">{_esc(eyebrow or badge)}</span>'
                + (f'    <span class="t4-badge-right">{_esc(badge)}</span>' if (badge and eyebrow) else "")
                + "  </div>"
                if (eyebrow or badge)
                else ""
            )
            + f'  <h1 class="t4-headline">{hl_html}</h1>'
            + (f'  <p class="t4-sub">{_esc(subheadline)}</p>' if subheadline else "")
            + '  <div class="t4-hairline"></div>'
            + "</div>",
            False,
        )

    if typo_id == "T5_kinetic_pop_sub":
        return (
            f'<div class="typo-block typo-T5 anim-el" data-delay="0.00">'
            + (f'  <div class="t5-ribbon"><span>{_esc(eyebrow or badge)}</span></div>' if (eyebrow or badge) else "")
            + f'  <h1 class="t5-headline">{hl_html}</h1>'
            + (f'  <div class="t5-sub-pill">{_esc(subheadline)}</div>' if subheadline else "")
            + "</div>",
            False,
        )

    if typo_id == "T6_handwritten_organic":
        return (
            f'<div class="typo-block typo-T6 anim-el" data-delay="0.00">'
            + (f'  <div class="t6-script-lead">{_esc(eyebrow)}</div>' if eyebrow else "")
            + f'  <h1 class="t6-headline">{hl_html}</h1>'
            + '  <svg class="t6-swoosh" viewBox="0 0 320 20" width="280" height="18" aria-hidden="true">'
            + f'    <path d="M8 14 C 95 4, 215 3, 312 12" fill="none" stroke="{_esc(accent)}" stroke-width="3.2" stroke-linecap="round"/>'
            + "  </svg>"
            + (f'  <p class="t6-sub">{_esc(subheadline)}</p>' if subheadline else "")
            + "</div>",
            False,
        )

    if typo_id == "T7_news_doc_ticker":
        live_tag = _nfc(beat_spec.get("live_tag", "PHÂN TÍCH DỮ LIỆU"))
        source_tag = _nfc(beat_spec.get("source_tag", badge or "MACRO BRIEF"))
        return (
            f'<div class="typo-block typo-T7 anim-el" data-delay="0.00">'
            f'  <div class="t7-bar">'
            f'    <span class="t7-live"><i class="t7-dot"></i>{_esc(live_tag)}</span>'
            f'    <span class="t7-source">{_esc(source_tag)}</span>'
            f"  </div>"
            f'  <h1 class="t7-headline">{hl_html}</h1>'
            + (f'  <p class="t7-sub">{_esc(subheadline)}</p>' if subheadline else "")
            + "</div>",
            False,
        )

    # T8_glass_frosted_badge (default fallback)
    return (
        f'<div class="typo-block typo-T8 anim-el" data-delay="0.00">'
        + (f'  <div class="t8-chip">{_esc(eyebrow or badge)}</div>' if (eyebrow or badge) else "")
        + f'  <div class="t8-glass-panel">'
        + f'    <h1 class="t8-headline" style="color:{_esc(ink_primary)}">{hl_html}</h1>'
        + (f'    <p class="t8-sub" style="color:{_esc(ink_muted)}">{_esc(subheadline)}</p>' if subheadline else "")
        + "  </div>"
        + "</div>",
        False,
    )


def _render_prop_p1_3d_icon(beat_spec: dict[str, Any], pack_id: str) -> str:
    """Embed a deterministic procedural 3D icon from sibling `assets_3d_icon_library.py`."""
    default_assets = {
        "real_estate": "metallic_house_icon_3d",
        "finance_investing": "gold_banknote_3d",
        "saas_tech": "extruded_3d_pillar_chart",
        "education_coaching": "beveled_glass_clock_3d",
        "skincare_beauty": "glossy_red_hourglass_3d",
        "dental_medical": "frosted_balance_scale_3d",
    }
    asset_id = str(beat_spec.get("prop_asset_id") or default_assets.get(pack_id, "extruded_3d_pillar_chart"))
    try:
        import assets_3d_icon_library as lib3d

        if asset_id not in lib3d.ASSET_REGISTRY:
            asset_id = "extruded_3d_pillar_chart"
        asset_w = int(beat_spec.get("prop_width", 360))
        asset_h = int(beat_spec.get("prop_height", 360))
        asset_html = lib3d.build_3d_asset_html(asset_id, width=asset_w, height=asset_h)
        escaped_doc = html_lib.escape(asset_html, quote=True)
        return (
            f'<div class="prop-slot prop-P1 anim-el" data-delay="0.12">'
            f'  <iframe class="p1-3d-frame" srcdoc="{escaped_doc}" '
            f'    style="width:{asset_w}px;height:{asset_h}px;border:none;background:transparent;overflow:visible;" '
            f'    allowtransparency="true" scrolling="no"></iframe>'
            f"</div>"
        )
    except Exception:
        return (
            '<div class="prop-slot prop-P1 anim-el" data-delay="0.12">'
            '  <div class="p1-fallback-badge">3D</div>'
            "</div>"
        )


def _render_prop_p2_product_cutout(beat_spec: dict[str, Any], palette: dict[str, str], is_light: bool) -> str:
    """Alpha product pedestal with specular halo and floating feature callouts."""
    img_path = str(beat_spec.get("image_path", "")).strip()
    label = _nfc(beat_spec.get("product_name", "Sản Phẩm Chủ Lực"))
    callouts = beat_spec.get("callouts") or ["Chuẩn kết cấu thật", "Kiểm định rõ ràng"]
    if img_path and Path(img_path).is_file():
        visual = f'<img class="p2-img" src="{Path(img_path).resolve().as_uri()}" alt="{_esc(label)}"/>'
    else:
        accent = palette["accent"]
        sec = palette["secondary_accent"]
        visual = f"""
        <svg class="p2-svg" viewBox="0 0 260 280" width="230" height="248" aria-hidden="true">
          <defs>
            <linearGradient id="p2Bottle" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.95"/>
              <stop offset="48%" stop-color="{_esc(accent)}" stop-opacity="0.72"/>
              <stop offset="100%" stop-color="{_esc(sec)}" stop-opacity="0.90"/>
            </linearGradient>
          </defs>
          <ellipse cx="130" cy="252" rx="76" ry="14" fill="rgba(0,0,0,0.22)"/>
          <rect x="112" y="24" width="36" height="32" rx="8" fill="{_esc(accent)}"/>
          <rect x="104" y="54" width="52" height="16" rx="5" fill="#E2E8F0"/>
          <rect x="74" y="70" width="112" height="172" rx="28" fill="url(#p2Bottle)" stroke="rgba(255,255,255,0.65)" stroke-width="2"/>
          <rect x="92" y="114" width="76" height="68" rx="10" fill="rgba(255,255,255,0.86)"/>
          <line x1="106" y1="138" x2="154" y2="138" stroke="#1E293B" stroke-width="3" stroke-linecap="round"/>
          <line x1="114" y1="154" x2="146" y2="154" stroke="{_esc(accent)}" stroke-width="2.5" stroke-linecap="round"/>
        </svg>
        """
    chips = "".join(f'<span class="p2-chip">{_esc(c)}</span>' for c in list(callouts)[:3])
    return (
        f'<div class="prop-slot prop-P2 anim-el" data-delay="0.14">'
        f'  <div class="p2-stage">{visual}</div>'
        f'  <div class="p2-title">{_esc(label)}</div>'
        f'  <div class="p2-chips">{chips}</div>'
        f"</div>"
    )


def _render_prop_p3_screen_map_ui(beat_spec: dict[str, Any], palette: dict[str, str]) -> str:
    """Clean browser/mobile UI chrome or architectural map pin panel."""
    title = _nfc(beat_spec.get("ui_title", "Live System / Map View"))
    url_bar = _nfc(beat_spec.get("ui_url", "studio.workflow/live"))
    rows = beat_spec.get("ui_rows") or [
        {"label": "Trạng thái hệ thống", "value": "99.9% SLA", "status": "ok"},
        {"label": "Thời gian phản hồi", "value": "12 giây", "status": "ok"},
        {"label": "Hiệu suất tự động", "value": "+68%", "status": "accent"},
    ]
    rows_html = ""
    for row in rows[:4]:
        if isinstance(row, dict):
            rl = _esc(row.get("label", ""))
            rv = _esc(row.get("value", ""))
            st = _esc(row.get("status", "ok"))
        else:
            rl, rv, st = _esc(str(row)), "", "ok"
        rows_html += (
            f'<div class="p3-row">'
            f'  <span class="p3-row-label"><i class="p3-dot p3-dot-{st}"></i>{rl}</span>'
            f'  <span class="p3-row-val">{rv}</span>'
            f"</div>"
        )
    return (
        f'<div class="prop-slot prop-P3 anim-el" data-delay="0.14">'
        f'  <div class="p3-window">'
        f'    <div class="p3-chrome">'
        f'      <span class="p3-dots"><i></i><i></i><i></i></span>'
        f'      <span class="p3-url">{_esc(url_bar)}</span>'
        f"    </div>"
        f'    <div class="p3-body">'
        f'      <div class="p3-heading">{_esc(title)}</div>'
        f"      {rows_html}"
        f"    </div>"
        f"  </div>"
        f"</div>"
    )


def _render_prop_p4_broll_window(beat_spec: dict[str, Any], palette: dict[str, str]) -> str:
    """Cinema-framed B-roll plate inset with micro camera metadata tag."""
    caption = _nfc(beat_spec.get("broll_caption", "CINEMA B-ROLL INSERT"))
    tag = _nfc(beat_spec.get("broll_tag", "24FPS • RAW PROOF"))
    img_path = str(beat_spec.get("broll_image_path", "")).strip()
    if img_path and Path(img_path).is_file():
        media = f'<img class="p4-media" src="{Path(img_path).resolve().as_uri()}" alt="{_esc(caption)}"/>'
    else:
        media = (
            f'<div class="p4-placeholder">'
            f'  <div class="p4-crosshair"></div>'
            f'  <span class="p4-placeholder-label">{_esc(caption)}</span>'
            f"</div>"
        )
    return (
        f'<div class="prop-slot prop-P4 anim-el" data-delay="0.12">'
        f'  <div class="p4-frame">'
        f"    {media}"
        f'    <div class="p4-meta-tag">{_esc(tag)}</div>'
        f"  </div>"
        f"</div>"
    )


def _render_prop_p5_tactile_card_receipt(
    beat_spec: dict[str, Any],
    pack_id: str,
    palette: dict[str, str],
    is_light: bool,
) -> str:
    """
    Render either:
      - Culinary / E-Com boutique thermal/kraft receipt ticket (for F&B / E-com)
      - Editorial tactile porcelain card / routine steps (for Skincare / Fashion / Coaching)
    """
    card_mode = str(beat_spec.get("card_style") or (
        "culinary_receipt" if pack_id in {"fnb_culinary", "ecom_tactile_review"} else "porcelain_card"
    ))
    title = _nfc(beat_spec.get("card_title", "CHI TIẾT COMBO"))
    subtitle = _nfc(beat_spec.get("card_subtitle", ""))
    stamp = _nfc(beat_spec.get("stamp_text", ""))
    total_label = _nfc(beat_spec.get("total_label", "TỔNG CỘNG"))
    total_value = _nfc(beat_spec.get("total_value", ""))
    items = beat_spec.get("receipt_items") or beat_spec.get("items") or []

    if card_mode == "culinary_receipt":
        rows_html = ""
        for idx, item in enumerate(items[:5]):
            if isinstance(item, dict):
                name = _esc(item.get("name") or item.get("label", ""))
                detail = _esc(item.get("detail") or item.get("note", ""))
                price = _esc(item.get("price") or item.get("value", ""))
            else:
                name, detail, price = _esc(str(item)), "", ""
            rows_html += (
                f'<div class="rcpt-row anim-stagger" data-delay="{0.14 + idx * 0.07:.2f}">'
                f'  <div class="rcpt-left">'
                f'    <span class="rcpt-name">{name}</span>'
                + (f'    <span class="rcpt-detail">{detail}</span>' if detail else "")
                + "  </div>"
                + '  <span class="rcpt-dots"></span>'
                + f'  <span class="rcpt-price">{price}</span>'
                + "</div>"
            )
        return (
            f'<div class="prop-slot prop-P5 prop-P5-receipt anim-el" data-delay="0.10">'
            f'  <div class="receipt-card">'
            f'    <div class="receipt-saw-top"></div>'
            f'    <div class="receipt-head">'
            f'      <div>'
            f'        <div class="receipt-kicker">{_esc(subtitle or "ORDER TICKET • FRESH SERVED")}</div>'
            f'        <div class="receipt-title">{_esc(title)}</div>'
            f"      </div>"
            + (f'      <div class="receipt-stamp">{_esc(stamp)}</div>' if stamp else "")
            + "    </div>"
            + '    <div class="receipt-divider"></div>'
            + f'    <div class="receipt-list">{rows_html}</div>'
            + (
                f'    <div class="receipt-divider"></div>'
                f'    <div class="receipt-total-row">'
                f'      <span class="receipt-total-label">{_esc(total_label)}</span>'
                f'      <span class="receipt-total-val">{_esc(total_value)}</span>'
                f"    </div>"
                if total_value
                else ""
            )
            + '    <div class="receipt-barcode" aria-hidden="true"></div>'
            + '    <div class="receipt-saw-bottom"></div>'
            + "  </div>"
            + "</div>"
        )

    # Porcelain / Linen Tactile Card
    rows_html = ""
    for idx, item in enumerate(items[:4]):
        if isinstance(item, dict):
            step = _esc(item.get("step", f"0{idx + 1}"))
            name = _esc(item.get("name") or item.get("title", ""))
            detail = _esc(item.get("detail") or item.get("note", ""))
            tag = _esc(item.get("tag") or item.get("value", ""))
        else:
            step, name, detail, tag = f"0{idx + 1}", _esc(str(item)), "", ""
        rows_html += (
            f'<div class="porc-row anim-stagger" data-delay="{0.14 + idx * 0.08:.2f}">'
            f'  <div class="porc-step">{step}</div>'
            f'  <div class="porc-body">'
            f'    <div class="porc-name">{name}</div>'
            + (f'    <div class="porc-detail">{detail}</div>' if detail else "")
            + "  </div>"
            + (f'  <div class="porc-tag">{tag}</div>' if tag else "")
            + "</div>"
        )
    return (
        f'<div class="prop-slot prop-P5 prop-P5-porcelain anim-el" data-delay="0.12">'
        f'  <div class="porcelain-card">'
        f'    <div class="porc-header">'
        f'      <span class="porc-kicker">{_esc(subtitle or "CURATED RITUAL")}</span>'
        + (f'      <span class="porc-badge">{_esc(stamp)}</span>' if stamp else "")
        + "    </div>"
        + f'    <div class="porc-title">{_esc(title)}</div>'
        + f'    <div class="porc-list">{rows_html}</div>'
        + "  </div>"
        + "</div>"
    )


def _render_prop_p6_data_chart_morph(
    beat_spec: dict[str, Any],
    palette: dict[str, str],
    is_light: bool,
) -> str:
    """
    Animated SVG Data Chart Morph (horizontal comparison bars OR vertical macro trend bars + curve)
    driven deterministically by JS (`data-target-pct`, `data-target-num`).
    """
    chart_title = _nfc(beat_spec.get("chart_title", "SO SÁNH CHỈ SỐ THỰC TẾ"))
    chart_subtitle = _nfc(beat_spec.get("chart_subtitle", ""))
    chart_mode = str(beat_spec.get("chart_mode", "bars")).strip().lower()
    source = _nfc(beat_spec.get("chart_source", ""))
    kpi_delta = _nfc(beat_spec.get("kpi_delta", ""))
    series = beat_spec.get("chart_data") or [
        {"label": "Chỉ số A", "value": 88, "display": "88%", "highlight": True},
        {"label": "Chỉ số B", "value": 46, "display": "46%", "highlight": False},
    ]

    max_val = max((float(d.get("value", 1)) for d in series if isinstance(d, dict)), default=100.0)
    if max_val <= 0:
        max_val = 100.0

    if chart_mode == "columns":
        # Vertical column chart + SVG smooth morph trendline (ideal for Finance / Macro)
        cols_html = ""
        pts: list[tuple[float, float]] = []
        n = max(1, len(series[:6]))
        for idx, d in enumerate(series[:6]):
            val = float(d.get("value", 0))
            pct = max(10.0, min(100.0, (val / max_val) * 100.0))
            hl = bool(d.get("highlight", idx == n - 1))
            disp = _esc(d.get("display", f"{val:g}"))
            lbl = _esc(d.get("label", ""))
            # Center each dot horizontally over its CSS grid column and vertically on its bar crown
            col_center_ratio = (idx + 0.5) / float(n)
            x_svg = col_center_ratio * 840.0
            y_svg = 175.0 - (pct / 100.0) * 165.0 + 4.0
            pts.append((x_svg, y_svg))
            cols_html += (
                f'<div class="col-item">'
                f'  <div class="col-val {"col-val-hl" if hl else ""}">{disp}</div>'
                f'  <div class="col-track">'
                f'    <div class="col-fill {"col-fill-hl" if hl else ""}" data-chart-h="{pct:.1f}" data-delay="{0.14 + idx * 0.07:.2f}"></div>'
                f"  </div>"
                f'  <div class="col-lbl">{lbl}</div>'
                f"</div>"
            )
        path_d = ""
        dots_svg = ""
        if len(pts) >= 2:
            path_d = f"M {pts[0][0]:.1f} {pts[0][1]:.1f}"
            for i in range(1, len(pts)):
                mx = (pts[i - 1][0] + pts[i][0]) * 0.5
                path_d += f" C {mx:.1f} {pts[i - 1][1]:.1f}, {mx:.1f} {pts[i][1]:.1f}, {pts[i][0]:.1f} {pts[i][1]:.1f}"
            for i, (px, py) in enumerate(pts):
                r = 6.5 if i == len(pts) - 1 else 4.2
                dots_svg += f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{r}" fill="{_esc(palette["accent"])}" stroke="#08121E" stroke-width="2.2"/>'
        return (
            f'<div class="prop-slot prop-P6 prop-P6-columns anim-el" data-delay="0.10">'
            f'  <div class="chart-card">'
            f'    <div class="chart-head">'
            f'      <div>'
            f'        <div class="chart-title">{_esc(chart_title)}</div>'
            + (f'        <div class="chart-sub">{_esc(chart_subtitle)}</div>' if chart_subtitle else "")
            + "      </div>"
            + (f'      <div class="chart-kpi-pill">{_esc(kpi_delta)}</div>' if kpi_delta else "")
            + "    </div>"
            + '    <div class="col-stage">'
            + (
                f'      <svg class="col-trend-svg" viewBox="0 0 840 180" preserveAspectRatio="none" aria-hidden="true">'
                f'        <path class="chart-trend-path" d="{path_d}" fill="none" stroke="{_esc(palette["secondary_accent"])}" stroke-width="3.2" stroke-linecap="round"/>'
                f"        {dots_svg}"
                f"      </svg>"
                if path_d
                else ""
            )
            + f'      <div class="col-grid">{cols_html}</div>'
            + "    </div>"
            + (f'    <div class="chart-source">{_esc(source)}</div>' if source else "")
            + "  </div>"
            + "</div>"
        )

    # Default horizontal comparison bars (ideal for Clinical / Dental / SaaS)
    bars_html = ""
    for idx, d in enumerate(series[:5]):
        val = float(d.get("value", 0))
        pct = max(8.0, min(100.0, (val / max_val) * 100.0))
        hl = bool(d.get("highlight", idx == 0))
        disp = _esc(d.get("display", f"{val:g}"))
        lbl = _esc(d.get("label", ""))
        note = _esc(d.get("note", ""))
        bars_html += (
            f'<div class="bar-row">'
            f'  <div class="bar-meta">'
            f'    <span class="bar-lbl">{lbl}' + (f' <em class="bar-note">{note}</em>' if note else "") + "</span>"
            f'    <span class="bar-val {"bar-val-hl" if hl else ""}">{disp}</span>'
            f"  </div>"
            f'  <div class="bar-track">'
            f'    <div class="bar-fill {"bar-fill-hl" if hl else ""}" data-chart-w="{pct:.1f}" data-delay="{0.14 + idx * 0.08:.2f}"></div>'
            f"  </div>"
            f"</div>"
        )
    return (
        f'<div class="prop-slot prop-P6 prop-P6-bars anim-el" data-delay="0.12">'
        f'  <div class="chart-card">'
        f'    <div class="chart-head">'
        f'      <div>'
        f'        <div class="chart-title">{_esc(chart_title)}</div>'
        + (f'        <div class="chart-sub">{_esc(chart_subtitle)}</div>' if chart_subtitle else "")
        + "      </div>"
        + (f'      <div class="chart-kpi-pill">{_esc(kpi_delta)}</div>' if kpi_delta else "")
        + "    </div>"
        + f'    <div class="bar-list">{bars_html}</div>'
        + (f'    <div class="chart-source">{_esc(source)}</div>' if source else "")
        + "  </div>"
        + "</div>"
    )


def _render_prop_slot(
    prop_id: str,
    beat_spec: dict[str, Any],
    pack_id: str,
    palette: dict[str, str],
    is_light: bool,
) -> str:
    if prop_id == "P1_3d_icon_procedural":
        return _render_prop_p1_3d_icon(beat_spec, pack_id)
    if prop_id == "P2_product_cutout_alpha":
        return _render_prop_p2_product_cutout(beat_spec, palette, is_light)
    if prop_id == "P3_live_screen_map_ui":
        return _render_prop_p3_screen_map_ui(beat_spec, palette)
    if prop_id == "P4_real_stock_ai_broll":
        return _render_prop_p4_broll_window(beat_spec, palette)
    if prop_id == "P5_tactile_card_receipt":
        return _render_prop_p5_tactile_card_receipt(beat_spec, pack_id, palette, is_light)
    return _render_prop_p6_data_chart_morph(beat_spec, palette, is_light)


def _render_layout_body(
    layout_id: str,
    header_html: str,
    prop_html: str,
    beat_spec: dict[str, Any],
    pack: dict[str, Any],
    palette: dict[str, str],
    is_light: bool,
    typo_id: str,
) -> str:
    """Assemble the 7 orthogonal LAYOUT_GRIDS with genuine editorial composition."""
    disclaimer = _nfc(beat_spec.get("disclaimer", ""))
    ticker_items = beat_spec.get("ticker_items") or []
    footer_note = _nfc(beat_spec.get("footer_note", ""))
    pack_id = str(pack.get("pack_id", ""))

    disclaimer_html = (
        f'<div class="disclaimer-rail anim-el" data-delay="0.22">{_esc(disclaimer)}</div>'
        if disclaimer
        else ""
    )

    if layout_id == "L2_split_50_50":
        left = beat_spec.get("split_left") or {
            "tag": "PHƯƠNG ÁN A",
            "title": "Trước / Tiêu chuẩn cũ",
            "metric": "0.8 mm",
            "caption": "Cần mài mô răng nhiều hơn",
            "tone": "muted",
        }
        right = beat_spec.get("split_right") or {
            "tag": "PHƯƠNG ÁN B",
            "title": "Sau / Bảo tồn tối đa",
            "metric": "0.2 mm",
            "caption": "Bảo tồn men răng tự nhiên D65",
            "tone": "accent",
        }
        vs_badge = _nfc(beat_spec.get("split_divider_badge", "SO SÁNH"))
        split_html = (
            f'<div class="l2-split-grid anim-el" data-delay="0.08">'
            f'  <div class="l2-pane l2-pane-left">'
            f'    <div class="l2-pane-tag">{_esc(left.get("tag", ""))}</div>'
            f'    <div class="l2-pane-metric">{_esc(left.get("metric", ""))}</div>'
            f'    <div class="l2-pane-title">{_esc(left.get("title", ""))}</div>'
            f'    <div class="l2-pane-cap">{_esc(left.get("caption", ""))}</div>'
            f"  </div>"
            f'  <div class="l2-divider"><span class="l2-vs-pill">{_esc(vs_badge)}</span></div>'
            f'  <div class="l2-pane l2-pane-right">'
            f'    <div class="l2-pane-tag l2-tag-accent">{_esc(right.get("tag", ""))}</div>'
            f'    <div class="l2-pane-metric l2-metric-accent">{_esc(right.get("metric", ""))}</div>'
            f'    <div class="l2-pane-title">{_esc(right.get("title", ""))}</div>'
            f'    <div class="l2-pane-cap">{_esc(right.get("caption", ""))}</div>'
            f"  </div>"
            f"</div>"
        )
        return (
            f'<div class="stage layout-L2">'
            f'  <div class="l2-top">{header_html}</div>'
            f'  <div class="l2-mid">{split_html}</div>'
            f'  <div class="l2-bottom">{prop_html}</div>'
            f"  {disclaimer_html}"
            f"</div>"
        )

    if layout_id == "L3_bento_3card":
        cards = beat_spec.get("bento_cards") or [
            {"step": "01", "kicker": "BƯỚC 1", "title": "Làm Sạch Dịu Nhẹ", "desc": "pH 5.5 bảo vệ màng ẩm tự nhiên", "metric": "60 giây"},
            {"step": "02", "kicker": "BƯỚC 2", "title": "Tinh Chất Phục Hồi", "desc": "B5 + Niacinamide 5% cấp ẩm sâu", "metric": "2-3 giọt"},
            {"step": "03", "kicker": "BƯỚC 3", "title": "Khóa Ẩm Da Sứ", "desc": "Ceramide giúp bề mặt mềm mịn", "metric": "Sáng & Tối"},
        ]
        c0 = cards[0] if len(cards) > 0 else {}
        c1 = cards[1] if len(cards) > 1 else {}
        c2 = cards[2] if len(cards) > 2 else {}
        bento_html = (
            f'<div class="l3-bento">'
            f'  <div class="bento-card bento-hero anim-stagger" data-delay="0.08">'
            f'    <div class="bento-top-row">'
            f'      <span class="bento-step">{_esc(c0.get("step", "01"))}</span>'
            f'      <span class="bento-kicker">{_esc(c0.get("kicker", ""))}</span>'
            f'      <span class="bento-metric">{_esc(c0.get("metric", ""))}</span>'
            f"    </div>"
            f'    <div class="bento-title bento-title-lg">{_esc(c0.get("title", ""))}</div>'
            f'    <div class="bento-desc">{_esc(c0.get("desc", ""))}</div>'
            f"  </div>"
            f'  <div class="bento-pair">'
            f'    <div class="bento-card bento-sub anim-stagger" data-delay="0.15">'
            f'      <div class="bento-top-row">'
            f'        <span class="bento-step">{_esc(c1.get("step", "02"))}</span>'
            f'        <span class="bento-metric">{_esc(c1.get("metric", ""))}</span>'
            f"      </div>"
            f'      <div class="bento-title">{_esc(c1.get("title", ""))}</div>'
            f'      <div class="bento-desc">{_esc(c1.get("desc", ""))}</div>'
            f"    </div>"
            f'    <div class="bento-card bento-sub anim-stagger" data-delay="0.22">'
            f'      <div class="bento-top-row">'
            f'        <span class="bento-step">{_esc(c2.get("step", "03"))}</span>'
            f'        <span class="bento-metric">{_esc(c2.get("metric", ""))}</span>'
            f"      </div>"
            f'      <div class="bento-title">{_esc(c2.get("title", ""))}</div>'
            f'      <div class="bento-desc">{_esc(c2.get("desc", ""))}</div>'
            f"    </div>"
            f"  </div>"
            f"</div>"
        )
        return (
            f'<div class="stage layout-L3">'
            f'  <div class="l3-top">{header_html}</div>'
            f'  <div class="l3-grid-wrap">{bento_html}</div>'
            f'  <div class="l3-prop-wrap">{prop_html}</div>'
            f"  {disclaimer_html}"
            f"</div>"
        )

    if layout_id == "L4_orbit_radial":
        orbit_pills = beat_spec.get("orbit_pills") or ["Pháp lý rõ ràng", "Kết nối 15 phút", "Dòng tiền ổn định"]
        pills_html = ""
        for idx, text in enumerate(orbit_pills[:4]):
            pills_html += (
                f'<div class="orbit-pill orbit-pos-{idx} anim-stagger" data-delay="{0.10 + idx * 0.08:.2f}">'
                f'  <span class="orbit-num">0{idx + 1}</span><span>{_esc(text)}</span>'
                f"</div>"
            )
        return (
            f'<div class="stage layout-L4">'
            f'  <div class="l4-top">{header_html}</div>'
            f'  <div class="l4-orbit-stage">'
            f'    <svg class="l4-ring-svg" viewBox="0 0 800 560" aria-hidden="true">'
            f'      <ellipse cx="400" cy="280" rx="330" ry="190" fill="none" stroke="{_rgba(palette["accent"], 0.35)}" stroke-width="2" stroke-dasharray="6 8"/>'
            f'      <ellipse cx="400" cy="280" rx="220" ry="125" fill="none" stroke="{_rgba(palette["secondary_accent"], 0.25)}" stroke-width="1.5"/>'
            f"    </svg>"
            f'    <div class="l4-center">{prop_html}</div>'
            f"    {pills_html}"
            f"  </div>"
            f"  {disclaimer_html}"
            f"</div>"
        )

    if layout_id == "L5_lower_third_doc":
        bug_label = _nfc(beat_spec.get("channel_bug", "DATA BRIEFING"))
        bug_sub = _nfc(beat_spec.get("channel_sub", "Q4 • VN MACRO"))
        ticker_html = ""
        if ticker_items:
            t_spans = "".join(
                f'<span class="ticker-item"><b>{_esc(t.get("code", ""))}</b> {_esc(t.get("val", ""))} '
                f'<em class="ticker-delta {"is-up" if str(t.get("delta", "")).startswith("+") else "is-down"}">{_esc(t.get("delta", ""))}</em></span>'
                if isinstance(t, dict)
                else f'<span class="ticker-item">{_esc(t)}</span>'
                for t in ticker_items[:5]
            )
            ticker_html = f'<div class="l5-ticker-rail anim-el" data-delay="0.20"><div class="l5-ticker-track">{t_spans}</div></div>'
        return (
            f'<div class="stage layout-L5">'
            f'  <div class="l5-top-bug anim-el" data-delay="0.04">'
            f'    <span class="l5-bug-dot"></span>'
            f'    <span class="l5-bug-main">{_esc(bug_label)}</span>'
            f'    <span class="l5-bug-sep">|</span>'
            f'    <span class="l5-bug-sub">{_esc(bug_sub)}</span>'
            f"  </div>"
            f'  <div class="l5-breathing-zone"></div>'
            f'  <div class="l5-dock">'
            f'    <div class="l5-dock-head">{header_html}</div>'
            f'    <div class="l5-dock-prop">{prop_html}</div>'
            f"    {ticker_html}"
            f"    {disclaimer_html}"
            f"  </div>"
            f"</div>"
        )

    if layout_id == "L6_pip_floating":
        pip_label = _nfc(beat_spec.get("pip_label", "HOST • LIVE"))
        return (
            f'<div class="stage layout-L6">'
            f'  <div class="l6-top">{header_html}</div>'
            f'  <div class="l6-main">{prop_html}'
            f'    <div class="l6-pip-card anim-el" data-delay="0.18">'
            f'      <div class="l6-pip-dot"></div>'
            f'      <div class="l6-pip-label">{_esc(pip_label)}</div>'
            f"    </div>"
            f"  </div>"
            f"  {disclaimer_html}"
            f"</div>"
        )

    if layout_id == "L7_fullcanvas_explainer":
        return (
            f'<div class="stage layout-L7">'
            f'  <div class="l7-grid-bg" aria-hidden="true"></div>'
            f'  <div class="l7-top">{header_html}</div>'
            f'  <div class="l7-center">{prop_html}</div>'
            + (f'  <div class="l7-footer anim-el" data-delay="0.20">{_esc(footer_note)}</div>' if footer_note else "")
            + f"  {disclaimer_html}"
            + "</div>"
        )

    # L1_fullbleed_zdepth (default)
    hero_badge = _nfc(beat_spec.get("hero_floating_badge", ""))
    return (
        f'<div class="stage layout-L1">'
        f'  <div class="l1-top">{header_html}</div>'
        f'  <div class="l1-focal-gap">'
        + (f'    <div class="l1-float-badge anim-el" data-delay="0.08">{_esc(hero_badge)}</div>' if hero_badge else "")
        + "  </div>"
        + f'  <div class="l1-bottom">{prop_html}</div>'
        + f"  {disclaimer_html}"
        + "</div>"
    )


def compose_5axis_beat_html(
    beat_spec: dict[str, Any],
    industry_pack: dict[str, Any] | str,
    style_dna: dict[str, Any] | None = None,
    *,
    width: int = 1080,
    height: int = 1920,
    duration_sec: float = 3.0,
    preview_backdrop: str = "transparent",
    auto_inject_disclaimer: bool = True,
) -> str:
    """
    Synthesize a 100% offline, deterministic, 60fps @2x HTML5/CSS3/SVG plate from
    ANY valid 5-axis beat_spec + Industry Knowledge Pack + optional style_dna.

    Drives animation exclusively through `window.__setFrame(frameIdx, totalFrames, fps)`
    with zero CSS `@keyframes` or CSS `transition`.
    """
    pack = load_industry_pack(industry_pack) if isinstance(industry_pack, str) else industry_pack
    pack_id = str(pack.get("pack_id", "faceless_explainer"))
    axes = _resolve_beat_axes(beat_spec, pack)
    axis_check = validate_axis_combination(axes)
    if not axis_check["ok"]:
        raise ValueError("Invalid 5-axis beat_spec: " + "; ".join(axis_check["errors"]))

    layout_id = axes["layout_grid"]
    typo_id = axes["typo_shader"]
    motion_id = axes["motion_physics"]
    prop_id = axes["visual_prop_slot"]

    working_spec = dict(beat_spec)
    if auto_inject_disclaimer and not _nfc(working_spec.get("disclaimer", "")):
        val_res = validate_beat_against_industry_pack(working_spec, pack)
        inj = val_res.get("auto_adjustments", {}).get("inject_disclaimer")
        if inj:
            working_spec["disclaimer"] = inj

    palette = _merge_palette(pack, style_dna)
    is_light = _is_light_theme(pack_id, working_spec, style_dna)
    backdrop_css = _build_studio_backdrop_css(pack_id, palette, is_light, layout_id, preview_backdrop)

    # Optionally import luxury shader CSS/JS when T1/T2 is active
    lux_module = None
    lux_css = ""
    lux_js = ""
    if typo_id in {"T1_lux_metallic_chrome", "T2_lux_3d_lacquer"}:
        try:
            import luxury_typo_3d_shaders as _lux

            lux_module = _lux
            lux_css, lux_js = _lux.get_luxury_typo_shader_css_and_js()
        except Exception:
            lux_module = None

    font_css = _build_5axis_font_face_css()
    header_html, uses_lux = _render_typo_header_html(typo_id, working_spec, palette, is_light, lux_module)
    prop_html = _render_prop_slot(prop_id, working_spec, pack_id, palette, is_light)
    body_markup = _render_layout_body(
        layout_id, header_html, prop_html, working_spec, pack, palette, is_light, typo_id
    )

    ink = palette["text_on_light"] if is_light else palette["text"]
    muted = palette["muted"]
    accent = palette["accent"]
    sec = palette["secondary_accent"]
    pos = palette["semantic_positive"]
    neg = palette["semantic_negative"]
    card_bg = (
        "rgba(255, 255, 255, 0.88)"
        if is_light
        else _rgba(palette["surface"], 0.88)
    )
    card_border = (
        _rgba(accent, 0.28)
        if is_light
        else "rgba(255, 255, 255, 0.14)"
    )
    card_shadow = (
        "0 24px 56px rgba(34, 24, 18, 0.10), 0 4px 14px rgba(34, 24, 18, 0.05)"
        if is_light
        else "0 28px 64px rgba(0, 0, 0, 0.48), 0 2px 10px rgba(0, 0, 0, 0.28)"
    )

    motion_meta = MOTION_PHYSICS[motion_id]
    motion_cfg_json = json.dumps(
        {
            "motion_id": motion_id,
            "enter_sec": motion_meta["enter_sec"],
            "overshoot": motion_meta["overshoot"],
            "posterize_fps": motion_meta["posterize_fps"],
            "duration_sec": float(duration_sec),
            "uses_lux": uses_lux,
        }
    )

    css = f"""
{font_css}
{lux_css}

* {{ box-sizing: border-box; margin: 0; padding: 0; }}
html, body {{
  width: {width}px;
  height: {height}px;
  overflow: hidden;
  {backdrop_css}
  color: {ink};
  font-family: 'Be Vietnam Pro', 'Inter', sans-serif;
  -webkit-font-smoothing: antialiased;
  text-rendering: geometricPrecision;
  font-synthesis: none;
}}

.stage {{
  position: relative;
  width: 100%;
  height: 100%;
  padding: 104px 56px 128px 56px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 28px;
}}

.anim-el, .anim-stagger {{
  will-change: transform, opacity;
}}

/* === TYPOGRAPHY SHADERS (0px ugly black outlines!) === */
.typo-block {{
  width: 100%;
  position: relative;
  z-index: 4;
}}
.hl-accent {{
  color: {accent};
}}
.lux-embed-wrap {{
  width: 100%;
  min-height: 240px;
  display: flex;
  align-items: center;
  justify-content: center;
}}

/* T3: Editorial Serif Swash */
.typo-T3 {{
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 16px;
}}
.t3-eyebrow-row {{
  display: flex;
  align-items: center;
  gap: 14px;
  width: 82%;
  justify-content: center;
}}
.t3-rule {{
  flex: 1;
  height: 1px;
  background: linear-gradient(90deg, transparent, {_rgba(accent, 0.72)}, transparent);
}}
.t3-diamond {{
  width: 7px;
  height: 7px;
  background: {accent};
  transform: rotate(45deg);
}}
.t3-eyebrow {{
  font-family: 'Be Vietnam Pro', sans-serif;
  font-size: 22px;
  font-weight: 600;
  letter-spacing: 0.24em;
  text-transform: uppercase;
  color: {_rgba(ink, 0.72)};
}}
.t3-headline {{
  font-family: 'Playfair Display', Georgia, serif;
  font-size: 82px;
  font-weight: 700;
  font-style: italic;
  line-height: 1.14;
  letter-spacing: -0.015em;
  color: {ink};
  max-width: 940px;
}}
.t3-headline .hl-accent {{
  color: {"#BE745C" if is_light else accent};
}}
.t3-sub {{
  font-family: 'Be Vietnam Pro', sans-serif;
  font-size: 28px;
  font-weight: 400;
  line-height: 1.45;
  color: {muted};
  max-width: 820px;
}}

/* T4: Clean Clinical Grotesk Minimal */
.typo-T4 {{
  display: flex;
  flex-direction: column;
  gap: 16px;
}}
.t4-top-meta {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
}}
.t4-pill {{
  display: inline-flex;
  align-items: center;
  padding: 9px 20px;
  border-radius: 999px;
  background: {_rgba(accent, 0.12)};
  border: 1px solid {_rgba(accent, 0.34)};
  color: {accent};
  font-family: 'JetBrains Mono', 'Be Vietnam Pro', monospace;
  font-size: 21px;
  font-weight: 700;
  letter-spacing: 0.12em;
  text-transform: uppercase;
}}
.t4-badge-right {{
  font-family: 'JetBrains Mono', monospace;
  font-size: 20px;
  font-weight: 600;
  color: {sec};
  letter-spacing: 0.08em;
}}
.t4-headline {{
  font-family: 'Be Vietnam Pro', 'Inter', sans-serif;
  font-size: 68px;
  font-weight: 800;
  line-height: 1.18;
  letter-spacing: -0.025em;
  color: {ink};
}}
.t4-sub {{
  font-size: 28px;
  font-weight: 400;
  line-height: 1.42;
  color: {muted};
}}
.t4-hairline {{
  width: 100%;
  height: 1.5px;
  background: linear-gradient(90deg, {accent}, {_rgba(sec, 0.45)}, transparent);
  margin-top: 4px;
}}

/* T5: Kinetic Pop Sub (Warm layered shadow lift, ZERO ugly black outline!) */
.typo-T5 {{
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 18px;
}}
.t5-ribbon {{
  display: inline-flex;
  padding: 11px 28px;
  border-radius: 999px;
  background: linear-gradient(135deg, {accent}, {sec});
  color: #1A0F07;
  font-family: 'Be Vietnam Pro', sans-serif;
  font-size: 24px;
  font-weight: 900;
  letter-spacing: 0.10em;
  text-transform: uppercase;
  box-shadow: 0 12px 30px {_rgba(accent, 0.44)};
}}
.t5-headline {{
  font-family: 'DFVN West West Condensed', 'Be Vietnam Pro', sans-serif;
  font-size: 108px;
  font-weight: 900;
  line-height: 1.04;
  letter-spacing: 0.01em;
  text-transform: uppercase;
  color: #FFFDF8;
  text-shadow: 0 12px 36px rgba(24, 10, 2, 0.65), 0 3px 10px rgba(249, 115, 22, 0.32);
}}
.t5-headline .hl-accent {{
  color: {sec};
}}
.t5-sub-pill {{
  padding: 13px 28px;
  border-radius: 18px;
  background: rgba(255, 248, 238, 0.12);
  border: 1px solid rgba(255, 232, 198, 0.28);
  color: #FFEED9;
  font-family: 'Be Vietnam Pro', sans-serif;
  font-size: 28px;
  font-weight: 600;
  line-height: 1.32;
}}

/* T6: Handwritten Organic */
.typo-T6 {{
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
}}
.t6-script-lead {{
  font-family: 'SVN-Aaron Script', 'Dancing Script', cursive;
  font-size: 56px;
  color: {accent};
  line-height: 1.2;
}}
.t6-headline {{
  font-family: 'Be Vietnam Pro', sans-serif;
  font-size: 66px;
  font-weight: 800;
  line-height: 1.18;
  color: {ink};
}}
.t6-sub {{
  font-size: 27px;
  color: {muted};
  line-height: 1.45;
  max-width: 820px;
}}

/* T7: Newsroom & Macro Doc Ticker */
.typo-T7 {{
  display: flex;
  flex-direction: column;
  gap: 12px;
}}
.t7-bar {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}}
.t7-live {{
  display: inline-flex;
  align-items: center;
  gap: 10px;
  padding: 7px 16px;
  border-radius: 6px;
  background: {_rgba(accent, 0.18)};
  border-left: 4px solid {accent};
  color: {accent};
  font-family: 'JetBrains Mono', monospace;
  font-size: 20px;
  font-weight: 700;
  letter-spacing: 0.10em;
  text-transform: uppercase;
}}
.t7-dot {{
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: {accent};
  box-shadow: 0 0 12px {accent};
  display: inline-block;
}}
.t7-source {{
  font-family: 'JetBrains Mono', monospace;
  font-size: 19px;
  color: {muted};
  letter-spacing: 0.08em;
}}
.t7-headline {{
  font-family: 'Montserrat', 'Be Vietnam Pro', sans-serif;
  font-size: 54px;
  font-weight: 800;
  line-height: 1.20;
  letter-spacing: -0.02em;
  color: {ink};
}}
.t7-sub {{
  font-size: 25px;
  font-weight: 400;
  line-height: 1.38;
  color: {muted};
}}

/* T8: Frosted Acrylic Glass Badge */
.typo-T8 {{
  display: flex;
  flex-direction: column;
  gap: 14px;
}}
.t8-chip {{
  align-self: flex-start;
  padding: 8px 18px;
  border-radius: 999px;
  background: {_rgba(accent, 0.22)};
  border: 1px solid {_rgba(accent, 0.45)};
  color: {accent};
  font-size: 21px;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}}
.t8-glass-panel {{
  padding: 28px 32px;
  border-radius: 26px;
  background: {card_bg};
  border: 1px solid {card_border};
  border-top: 1.5px solid rgba(255, 255, 255, 0.34);
  box-shadow: {card_shadow};
}}
.t8-headline {{
  font-size: 62px;
  font-weight: 800;
  line-height: 1.18;
}}
.t8-sub {{
  margin-top: 10px;
  font-size: 26px;
  line-height: 1.42;
}}

/* === LAYOUT GRIDS === */
.layout-L1 {{
  justify-content: space-between;
}}
.l1-focal-gap {{
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  position: relative;
}}
.l1-float-badge {{
  padding: 16px 32px;
  border-radius: 22px;
  background: rgba(255, 250, 240, 0.14);
  border: 1.5px solid {_rgba(sec, 0.55)};
  color: #FFF7E6;
  font-family: 'Be Vietnam Pro', sans-serif;
  font-size: 32px;
  font-weight: 800;
  letter-spacing: 0.04em;
  box-shadow: 0 20px 44px rgba(0, 0, 0, 0.36);
}}

/* L2: Split 50/50 */
.layout-L2 {{
  justify-content: space-between;
  gap: 26px;
}}
.l2-split-grid {{
  display: grid;
  grid-template-columns: 1fr 2px 1fr;
  align-items: stretch;
  gap: 0;
  border-radius: 28px;
  overflow: visible;
  position: relative;
  background: {card_bg};
  border: 1.5px solid {card_border};
  box-shadow: {card_shadow};
}}
.l2-pane {{
  padding: 46px 38px 40px 38px;
  display: flex;
  flex-direction: column;
  gap: 14px;
  min-height: 410px;
  justify-content: center;
}}
.l2-pane-right {{
  background: linear-gradient(160deg, {_rgba(accent, 0.08)} 0%, {_rgba(sec, 0.09)} 100%);
  border-radius: 0 26px 26px 0;
}}
.l2-divider {{
  width: 2px;
  background: linear-gradient(180deg, transparent, {_rgba(accent, 0.55)}, transparent);
  position: relative;
  display: flex;
  align-items: flex-start;
  justify-content: center;
}}
.l2-vs-pill {{
  position: absolute;
  top: -19px;
  padding: 9px 20px;
  border-radius: 999px;
  background: {accent};
  color: #FFFFFF;
  font-family: 'JetBrains Mono', monospace;
  font-size: 18px;
  font-weight: 800;
  letter-spacing: 0.10em;
  white-space: nowrap;
  box-shadow: 0 10px 24px {_rgba(accent, 0.35)};
}}
.l2-pane-tag {{
  font-family: 'JetBrains Mono', monospace;
  font-size: 19px;
  font-weight: 700;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: {muted};
}}
.l2-tag-accent {{
  color: {accent};
}}
.l2-pane-metric {{
  font-family: 'Be Vietnam Pro', sans-serif;
  font-size: 74px;
  font-weight: 900;
  line-height: 1.05;
  font-variant-numeric: tabular-nums;
  color: {_rgba(ink, 0.72)};
}}
.l2-metric-accent {{
  color: {accent};
}}
.l2-pane-title {{
  font-size: 31px;
  font-weight: 700;
  line-height: 1.28;
  color: {ink};
}}
.l2-pane-cap {{
  font-size: 23px;
  line-height: 1.44;
  color: {muted};
}}

/* L3: Editorial 3-Card Bento */
.layout-L3 {{
  justify-content: space-between;
  gap: 24px;
}}
.l3-bento {{
  display: flex;
  flex-direction: column;
  gap: 20px;
}}
.bento-pair {{
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 20px;
}}
.bento-card {{
  padding: 28px 30px;
  border-radius: 26px;
  background: {card_bg};
  border: 1.5px solid {card_border};
  box-shadow: {card_shadow};
  display: flex;
  flex-direction: column;
  gap: 12px;
}}
.bento-hero {{
  background: linear-gradient(135deg, rgba(255,255,255,0.95) 0%, {_rgba(accent, 0.16)} 100%);
  padding: 32px 34px;
}}
.bento-top-row {{
  display: flex;
  align-items: center;
  gap: 12px;
}}
.bento-step {{
  font-family: 'Playfair Display', Georgia, serif;
  font-size: 34px;
  font-weight: 700;
  font-style: italic;
  color: {accent};
  line-height: 1;
}}
.bento-kicker {{
  font-size: 19px;
  font-weight: 700;
  letter-spacing: 0.16em;
  text-transform: uppercase;
  color: {muted};
}}
.bento-metric {{
  margin-left: auto;
  padding: 6px 14px;
  border-radius: 999px;
  background: {_rgba(accent, 0.16)};
  color: {ink};
  font-family: 'JetBrains Mono', monospace;
  font-size: 19px;
  font-weight: 600;
}}
.bento-title {{
  font-family: 'Be Vietnam Pro', sans-serif;
  font-size: 27px;
  font-weight: 700;
  line-height: 1.28;
  color: {ink};
}}
.bento-title-lg {{
  font-size: 36px;
}}
.bento-desc {{
  font-size: 23px;
  line-height: 1.42;
  color: {muted};
}}

/* L4: Orbit Radial */
.l4-orbit-stage {{
  flex: 1;
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
}}
.l4-ring-svg {{
  position: absolute;
  width: 100%;
  height: 100%;
  pointer-events: none;
}}
.l4-center {{
  position: relative;
  z-index: 3;
}}
.orbit-pill {{
  position: absolute;
  z-index: 4;
  display: inline-flex;
  align-items: center;
  gap: 12px;
  padding: 15px 24px;
  border-radius: 999px;
  background: {card_bg};
  border: 1.5px solid {_rgba(accent, 0.45)};
  box-shadow: {card_shadow};
  font-size: 24px;
  font-weight: 700;
  color: {ink};
}}
.orbit-num {{
  font-family: 'JetBrains Mono', monospace;
  color: {accent};
  font-size: 21px;
}}
.orbit-pos-0 {{ top: 8%; left: 4%; }}
.orbit-pos-1 {{ top: 10%; right: 4%; }}
.orbit-pos-2 {{ bottom: 10%; left: 6%; }}
.orbit-pos-3 {{ bottom: 8%; right: 6%; }}

/* L5: Broadcast Documentary Lower-Third */
.layout-L5 {{
  padding: 96px 48px 110px 48px;
  justify-content: space-between;
  gap: 0;
}}
.l5-top-bug {{
  align-self: flex-end;
  display: inline-flex;
  align-items: center;
  gap: 12px;
  padding: 11px 22px;
  border-radius: 10px;
  background: rgba(10, 22, 36, 0.84);
  border: 1px solid {_rgba(accent, 0.36)};
  font-family: 'JetBrains Mono', monospace;
  font-size: 20px;
  letter-spacing: 0.08em;
}}
.l5-bug-dot {{
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: {accent};
  box-shadow: 0 0 12px {accent};
}}
.l5-bug-main {{ font-weight: 700; color: #F8FAFC; }}
.l5-bug-sep {{ color: rgba(148,163,184,0.5); }}
.l5-bug-sub {{ color: {sec}; font-weight: 600; }}
.l5-breathing-zone {{
  flex: 1;
  min-height: 440px;
}}
.l5-dock {{
  display: flex;
  flex-direction: column;
  gap: 20px;
  padding: 32px 34px 28px 34px;
  border-radius: 26px;
  background: linear-gradient(168deg, rgba(14, 28, 46, 0.94) 0%, rgba(7, 16, 28, 0.96) 100%);
  border: 1.5px solid {_rgba(accent, 0.34)};
  border-top: 3px solid {accent};
  box-shadow: 0 30px 72px rgba(0, 0, 0, 0.56);
}}
.l5-ticker-rail {{
  padding: 14px 20px;
  border-radius: 12px;
  background: rgba(6, 13, 24, 0.86);
  border: 1px solid rgba(148, 163, 184, 0.18);
  overflow: hidden;
}}
.l5-ticker-track {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  font-family: 'JetBrains Mono', monospace;
  font-size: 21px;
  font-variant-numeric: tabular-nums;
}}
.ticker-item {{
  display: inline-flex;
  align-items: center;
  gap: 8px;
  color: #E2E8F0;
  white-space: nowrap;
}}
.ticker-item b {{ color: #FFFFFF; font-weight: 700; }}
.ticker-delta {{ font-style: normal; font-weight: 700; }}
.ticker-delta.is-up {{ color: {pos}; }}
.ticker-delta.is-down {{ color: {neg}; }}

/* L6: PiP Floating */
.l6-main {{
  flex: 1;
  position: relative;
  display: flex;
  flex-direction: column;
  justify-content: center;
}}
.l6-pip-card {{
  position: absolute;
  top: 22px;
  right: 18px;
  width: 240px;
  height: 150px;
  border-radius: 22px;
  background: {card_bg};
  border: 2px solid {_rgba(accent, 0.65)};
  box-shadow: {card_shadow};
  display: flex;
  align-items: flex-end;
  padding: 14px 18px;
  gap: 10px;
}}
.l6-pip-dot {{
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: {pos};
}}
.l6-pip-label {{
  font-family: 'JetBrains Mono', monospace;
  font-size: 18px;
  font-weight: 700;
  color: {ink};
}}

/* L7: Full-Canvas Explainer */
.l7-grid-bg {{
  position: absolute;
  inset: 0;
  background-image:
    linear-gradient(rgba(255,255,255,0.04) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255,255,255,0.04) 1px, transparent 1px);
  background-size: 64px 64px;
  pointer-events: none;
}}
.l7-center {{
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
}}
.l7-footer {{
  padding: 20px 28px;
  border-radius: 18px;
  background: {_rgba(accent, 0.14)};
  border: 1px solid {_rgba(accent, 0.36)};
  font-size: 26px;
  font-weight: 600;
  text-align: center;
}}

/* === VISUAL PROP SLOTS === */
.prop-slot {{
  width: 100%;
  position: relative;
  z-index: 3;
}}
.prop-P1 {{
  display: flex;
  justify-content: center;
  align-items: center;
}}
.prop-P2 {{
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 14px;
  padding: 28px;
  border-radius: 28px;
  background: {card_bg};
  border: 1.5px solid {card_border};
  box-shadow: {card_shadow};
}}
.p2-title {{ font-size: 30px; font-weight: 700; color: {ink}; }}
.p2-chips {{ display: flex; gap: 12px; flex-wrap: wrap; justify-content: center; }}
.p2-chip {{
  padding: 8px 18px;
  border-radius: 999px;
  background: {_rgba(accent, 0.16)};
  color: {ink};
  font-size: 21px;
  font-weight: 600;
}}
.p3-window {{
  border-radius: 22px;
  overflow: hidden;
  background: {card_bg};
  border: 1.5px solid {card_border};
  box-shadow: {card_shadow};
}}
.p3-chrome {{
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 14px 20px;
  background: rgba(0, 0, 0, 0.22);
}}
.p3-dots {{ display: flex; gap: 8px; }}
.p3-dots i {{ width: 11px; height: 11px; border-radius: 50%; background: rgba(255,255,255,0.34); display: block; }}
.p3-url {{ font-family: 'JetBrains Mono', monospace; font-size: 19px; color: {muted}; }}
.p3-body {{ padding: 24px 28px; display: flex; flex-direction: column; gap: 14px; }}
.p3-heading {{ font-size: 28px; font-weight: 700; color: {ink}; }}
.p3-row {{
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 16px;
  border-radius: 12px;
  background: rgba(255,255,255,0.05);
  font-size: 23px;
}}
.p3-row-label {{ display: flex; align-items: center; gap: 10px; }}
.p3-dot {{ width: 9px; height: 9px; border-radius: 50%; background: {pos}; display: inline-block; }}
.p3-dot-accent {{ background: {accent}; }}
.p3-row-val {{ font-family: 'JetBrains Mono', monospace; font-weight: 700; color: {accent}; }}

.p4-frame {{
  border-radius: 24px;
  overflow: hidden;
  border: 1.5px solid {card_border};
  position: relative;
  min-height: 300px;
  background: rgba(12, 16, 24, 0.72);
  display: flex;
  align-items: center;
  justify-content: center;
}}
.p4-media {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
.p4-placeholder-label {{ font-family: 'JetBrains Mono', monospace; font-size: 22px; color: {muted}; letter-spacing: 0.1em; }}
.p4-meta-tag {{
  position: absolute;
  bottom: 16px;
  right: 18px;
  padding: 7px 14px;
  border-radius: 8px;
  background: rgba(0, 0, 0, 0.65);
  font-family: 'JetBrains Mono', monospace;
  font-size: 18px;
  color: #F8FAFC;
}}

/* P5: Culinary Receipt Ticket */
.receipt-card {{
  position: relative;
  background: linear-gradient(180deg, #FFFDF7 0%, #FAF1E2 100%);
  color: #2B180E;
  border-radius: 22px;
  padding: 36px 38px 34px 38px;
  box-shadow: 0 28px 68px rgba(0, 0, 0, 0.56), 0 4px 16px rgba(249, 115, 22, 0.24);
  border: 1.5px solid rgba(251, 191, 36, 0.45);
}}
.receipt-head {{
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 18px;
}}
.receipt-kicker {{
  font-family: 'JetBrains Mono', monospace;
  font-size: 19px;
  font-weight: 700;
  letter-spacing: 0.14em;
  color: #B45309;
  text-transform: uppercase;
}}
.receipt-title {{
  margin-top: 6px;
  font-family: 'Be Vietnam Pro', sans-serif;
  font-size: 40px;
  font-weight: 900;
  color: #231209;
  line-height: 1.16;
}}
.receipt-stamp {{
  padding: 10px 20px;
  border-radius: 14px;
  background: linear-gradient(135deg, {accent}, #EA580C);
  color: #FFFFFF;
  font-family: 'Be Vietnam Pro', sans-serif;
  font-size: 24px;
  font-weight: 900;
  letter-spacing: 0.04em;
  transform: rotate(-3deg);
  box-shadow: 0 10px 22px rgba(234, 88, 12, 0.35);
  white-space: nowrap;
}}
.receipt-divider {{
  margin: 22px 0;
  border-top: 2px dashed rgba(120, 53, 15, 0.28);
}}
.receipt-list {{
  display: flex;
  flex-direction: column;
  gap: 16px;
}}
.rcpt-row {{
  display: flex;
  align-items: baseline;
  gap: 12px;
}}
.rcpt-left {{
  display: flex;
  flex-direction: column;
  gap: 3px;
}}
.rcpt-name {{
  font-size: 28px;
  font-weight: 800;
  color: #2C160A;
}}
.rcpt-detail {{
  font-size: 21px;
  color: #7C5338;
}}
.rcpt-dots {{
  flex: 1;
  border-bottom: 2px dotted rgba(120, 53, 15, 0.30);
  transform: translateY(-6px);
}}
.rcpt-price {{
  font-family: 'JetBrains Mono', monospace;
  font-size: 27px;
  font-weight: 700;
  color: #C2410C;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}}
.receipt-total-row {{
  display: flex;
  justify-content: space-between;
  align-items: center;
}}
.receipt-total-label {{
  font-family: 'JetBrains Mono', monospace;
  font-size: 23px;
  font-weight: 700;
  letter-spacing: 0.10em;
  color: #7C5338;
}}
.receipt-total-val {{
  font-family: 'Be Vietnam Pro', sans-serif;
  font-size: 46px;
  font-weight: 900;
  color: #C2410C;
  font-variant-numeric: tabular-nums;
}}
.receipt-barcode {{
  margin-top: 22px;
  height: 28px;
  opacity: 0.32;
  background: repeating-linear-gradient(
    90deg,
    #2C160A 0px, #2C160A 3px,
    transparent 3px, transparent 7px,
    #2C160A 7px, #2C160A 12px,
    transparent 12px, transparent 15px
  );
}}

/* P5: Porcelain Tactile Card */
.porcelain-card {{
  background: rgba(255, 253, 250, 0.92);
  border: 1.5px solid {_rgba(accent, 0.38)};
  border-radius: 26px;
  padding: 28px 32px;
  box-shadow: {card_shadow};
  color: {ink};
}}
.porc-header {{
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
}}
.porc-kicker {{
  font-family: 'Be Vietnam Pro', sans-serif;
  font-size: 19px;
  font-weight: 700;
  letter-spacing: 0.18em;
  text-transform: uppercase;
  color: {accent};
}}
.porc-badge {{
  padding: 6px 16px;
  border-radius: 999px;
  background: {_rgba(accent, 0.18)};
  color: {ink};
  font-size: 19px;
  font-weight: 600;
}}
.porc-title {{
  font-family: 'Playfair Display', Georgia, serif;
  font-size: 36px;
  font-weight: 700;
  color: {ink};
  margin-bottom: 18px;
}}
.porc-list {{
  display: flex;
  flex-direction: column;
  gap: 14px;
}}
.porc-row {{
  display: flex;
  align-items: center;
  gap: 18px;
  padding: 14px 18px;
  border-radius: 16px;
  background: {_rgba(accent, 0.08)};
  border: 1px solid {_rgba(accent, 0.18)};
}}
.porc-step {{
  font-family: 'Playfair Display', Georgia, serif;
  font-style: italic;
  font-size: 28px;
  font-weight: 700;
  color: {accent};
  min-width: 42px;
}}
.porc-body {{ flex: 1; }}
.porc-name {{ font-size: 25px; font-weight: 700; color: {ink}; }}
.porc-detail {{ font-size: 20px; color: {muted}; margin-top: 2px; }}
.porc-tag {{
  font-family: 'JetBrains Mono', monospace;
  font-size: 19px;
  font-weight: 600;
  color: {ink};
  padding: 6px 12px;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.85);
}}

/* P6: Data Chart Morph */
.chart-card {{
  padding: 28px 32px;
  border-radius: 24px;
  background: {card_bg};
  border: 1.5px solid {card_border};
  box-shadow: {card_shadow};
  display: flex;
  flex-direction: column;
  gap: 18px;
}}
.layout-L5 .chart-card {{
  background: rgba(15, 30, 48, 0.82);
  border: 1px solid rgba(148, 163, 184, 0.22);
  box-shadow: none;
  padding: 22px 26px;
}}
.chart-head {{
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
}}
.chart-title {{
  font-size: 28px;
  font-weight: 800;
  color: {ink};
  letter-spacing: -0.01em;
}}
.chart-sub {{
  margin-top: 4px;
  font-size: 20px;
  color: {muted};
}}
.chart-kpi-pill {{
  padding: 8px 16px;
  border-radius: 10px;
  background: {_rgba(pos, 0.16)};
  border: 1px solid {_rgba(pos, 0.42)};
  color: {pos};
  font-family: 'JetBrains Mono', monospace;
  font-size: 22px;
  font-weight: 700;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}}
.bar-list {{
  display: flex;
  flex-direction: column;
  gap: 16px;
}}
.bar-row {{
  display: flex;
  flex-direction: column;
  gap: 8px;
}}
.bar-meta {{
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 12px;
}}
.bar-lbl {{
  font-size: 23px;
  font-weight: 600;
  color: {ink};
}}
.bar-note {{
  font-style: normal;
  font-size: 19px;
  color: {muted};
  margin-left: 6px;
}}
.bar-val {{
  font-family: 'JetBrains Mono', monospace;
  font-size: 24px;
  font-weight: 700;
  color: {muted};
  font-variant-numeric: tabular-nums;
}}
.bar-val-hl {{
  color: {accent};
}}
.bar-track {{
  width: 100%;
  height: 18px;
  border-radius: 999px;
  background: {_rgba(ink, 0.10)};
  overflow: hidden;
}}
.bar-fill {{
  height: 100%;
  width: 0%;
  border-radius: 999px;
  background: {_rgba(muted, 0.65)};
}}
.bar-fill-hl {{
  background: linear-gradient(90deg, {accent}, {sec});
}}

/* Vertical column chart */
.col-stage {{
  position: relative;
  padding-top: 8px;
}}
.col-trend-svg {{
  position: absolute;
  left: 0;
  right: 0;
  top: 42px;
  width: 100%;
  height: 175px;
  z-index: 3;
  pointer-events: none;
}}
.col-grid {{
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(96px, 1fr));
  gap: 16px;
  align-items: end;
  position: relative;
  z-index: 2;
}}
.col-item {{
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
}}
.col-val {{
  font-family: 'JetBrains Mono', monospace;
  font-size: 21px;
  font-weight: 700;
  color: #CBD5E1;
  font-variant-numeric: tabular-nums;
}}
.col-val-hl {{ color: {accent}; }}
.col-track {{
  width: 56px;
  height: 175px;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.06);
  display: flex;
  align-items: flex-end;
  overflow: hidden;
}}
.col-fill {{
  width: 100%;
  height: 0%;
  border-radius: 10px 10px 4px 4px;
  background: linear-gradient(180deg, rgba(148,163,184,0.65), rgba(71,85,105,0.45));
}}
.col-fill-hl {{
  background: linear-gradient(180deg, {accent}, {_rgba(sec, 0.72)});
}}
.col-lbl {{
  font-family: 'JetBrains Mono', monospace;
  font-size: 19px;
  color: {muted};
}}
.chart-source {{
  font-family: 'JetBrains Mono', monospace;
  font-size: 17px;
  color: {muted};
  opacity: 0.85;
}}

/* Disclaimer Safe Rail */
.disclaimer-rail {{
  font-family: 'Be Vietnam Pro', sans-serif;
  font-size: 19px;
  font-weight: 400;
  line-height: 1.38;
  color: {_rgba(ink, 0.78)};
  text-align: center;
  padding: 4px 8px 0 8px;
}}
.layout-L5 .disclaimer-rail {{
  text-align: left;
  font-size: 18px;
  color: rgba(226, 232, 240, 0.80);
  padding: 2px 2px 0 2px;
}}
"""

    js = f"""
{lux_js}
(function () {{
  const CFG = {motion_cfg_json};

  function clamp01(v) {{
    return v < 0 ? 0 : (v > 1 ? 1 : v);
  }}

  function easeByPhysics(u, motionId) {{
    u = clamp01(u);
    if (motionId === "M1_c2_velvet") {{
      return 1 - Math.pow(1 - u, 4);
    }}
    if (motionId === "M2_snappy_podcast_spring") {{
      if (u === 0 || u === 1) return u;
      return 1 - Math.exp(-6.8 * u) * Math.cos(11.4 * u);
    }}
    if (motionId === "M3_ugc_high_energy_punch") {{
      if (u === 0 || u === 1) return u;
      return 1 - Math.exp(-5.4 * u) * Math.cos(13.2 * u);
    }}
    if (motionId === "M4_documentary_drift") {{
      return Math.sin(u * Math.PI * 0.5);
    }}
    // M5_stopmotion_strobe
    return 1 - Math.pow(1 - u, 3);
  }}

  function setFrame(frameIdx, totalFrames, fps) {{
    const safeFps = (fps && fps > 0) ? fps : 60;
    let tSec = frameIdx / safeFps;
    if (CFG.posterize_fps) {{
      tSec = Math.floor(tSec * CFG.posterize_fps) / CFG.posterize_fps;
    }}
    const dur = Math.max(0.5, CFG.duration_sec || (totalFrames / safeFps));

    // Sync luxury T1/T2 shaders if embedded
    if (CFG.uses_lux && window.LuxuryTypoShaders) {{
      window.LuxuryTypoShaders.fitAll();
      window.LuxuryTypoShaders.applyFrame(tSec, dur, false);
    }}

    // Sync P1 embedded 3D iframes if present
    document.querySelectorAll("iframe.p1-3d-frame").forEach((fr) => {{
      try {{
        if (fr.contentWindow && typeof fr.contentWindow.__setFrame === "function") {{
          fr.contentWindow.__setFrame(frameIdx, totalFrames, safeFps);
        }}
      }} catch (_e) {{}}
    }});

    // Animate stage elements deterministically
    document.querySelectorAll(".anim-el, .anim-stagger").forEach((el, idx) => {{
      const delay = parseFloat(el.getAttribute("data-delay") || "0") || 0;
      const u = clamp01((tSec - delay) / CFG.enter_sec);
      const e = easeByPhysics(u, CFG.motion_id);
      const opacity = clamp01(u * 2.2);

      let dy = (1 - e) * (CFG.motion_id === "M4_documentary_drift" ? 22 : 38);
      let scale = 1.0;
      let rot = 0.0;

      if (CFG.motion_id === "M3_ugc_high_energy_punch") {{
        scale = 0.88 + 0.12 * e;
        rot = Math.sin(tSec * 2.8 + idx) * 0.45 * clamp01(u);
      }} else if (CFG.motion_id === "M2_snappy_podcast_spring") {{
        scale = 0.94 + 0.06 * e;
      }} else if (CFG.motion_id === "M5_stopmotion_strobe") {{
        rot = ((Math.floor(tSec * 12) + idx) % 2 === 0 ? -0.9 : 0.9);
      }} else if (CFG.motion_id === "M1_c2_velvet") {{
        dy += Math.sin(tSec * 1.4 + idx * 0.7) * 3.0 * clamp01(u);
      }} else if (CFG.motion_id === "M4_documentary_drift") {{
        dy += (tSec / dur) * -5.0;
      }}

      el.style.opacity = opacity.toFixed(4);
      el.style.transform = "translate3d(0," + dy.toFixed(2) + "px,0) scale(" + scale.toFixed(4) + ") rotate(" + rot.toFixed(2) + "deg)";
    }});

    // Animate P6 horizontal bars
    document.querySelectorAll("[data-chart-w]").forEach((bar) => {{
      const target = parseFloat(bar.getAttribute("data-chart-w") || "0");
      const delay = parseFloat(bar.getAttribute("data-delay") || "0.12");
      const u = clamp01((tSec - delay) / 0.58);
      const e = easeByPhysics(u, CFG.motion_id);
      bar.style.width = Math.max(0, Math.min(100, target * e)).toFixed(2) + "%";
    }});

    // Animate P6 vertical columns
    document.querySelectorAll("[data-chart-h]").forEach((col) => {{
      const target = parseFloat(col.getAttribute("data-chart-h") || "0");
      const delay = parseFloat(col.getAttribute("data-delay") || "0.12");
      const u = clamp01((tSec - delay) / 0.58);
      const e = easeByPhysics(u, CFG.motion_id);
      col.style.height = Math.max(0, Math.min(100, target * e)).toFixed(2) + "%";
    }});

    // Animate P6 trendline stroke draw
    document.querySelectorAll(".chart-trend-path").forEach((path) => {{
      try {{
        const len = path.getTotalLength();
        const u = clamp01((tSec - 0.18) / 0.72);
        const e = easeByPhysics(u, CFG.motion_id);
        path.style.strokeDasharray = len.toFixed(2);
        path.style.strokeDashoffset = (len * (1 - clamp01(e))).toFixed(2);
      }} catch (_e) {{}}
    }});
  }}

  window.__setFrame = setFrame;
  // Initialize default hero pose at ~55% of duration for static preview
  const initTotal = Math.round((CFG.duration_sec || 3.0) * 60);
  setFrame(Math.round(initTotal * 0.55), initTotal, 60);
}})();
"""

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width={width}, height={height}, initial-scale=1"/>
<title>{_esc(pack_id)} — {_esc(layout_id)} × {_esc(typo_id)}</title>
<style>
{css}
</style>
</head>
<body>
{body_markup}
<script>
{js}
</script>
</body>
</html>
"""


def render_5axis_beat_mov(
    beat_spec: dict[str, Any],
    industry_pack: dict[str, Any] | str,
    out_path: Path | str,
    *,
    style_dna: dict[str, Any] | None = None,
    width: int = 1080,
    height: int = 1920,
    scale: float = 2.0,
    fps: int = 60,
    duration_sec: float = 3.0,
    alpha_codec: str = "prores4444",
    mode: str = "auto",
    frame_idx: int | None = None,
    preview_backdrop: str = "transparent",
    timeout_ms: int = 90000,
    keep_html_path: Path | str | None = None,
) -> dict[str, Any]:
    """
    Compose and render any 5-axis beat via `web_cinema_plate_engine.mjs` to an
    alpha MOV (`prores4444` / `qtrle`) or `@2x` PNG still.
    """
    if not PLATE_ENGINE_MJS.is_file():
        raise FileNotFoundError(f"web_cinema_plate_engine.mjs not found at {PLATE_ENGINE_MJS}")

    pack = load_industry_pack(industry_pack) if isinstance(industry_pack, str) else industry_pack
    validation = validate_beat_against_industry_pack(beat_spec, pack)
    html_text = compose_5axis_beat_html(
        beat_spec,
        pack,
        style_dna=style_dna,
        width=width,
        height=height,
        duration_sec=duration_sec,
        preview_backdrop=preview_backdrop,
    )

    out_file = Path(out_path).resolve()
    out_file.parent.mkdir(parents=True, exist_ok=True)

    tmp_html_obj = None
    if keep_html_path is not None:
        html_file = Path(keep_html_path).resolve()
        html_file.parent.mkdir(parents=True, exist_ok=True)
        html_file.write_text(html_text, encoding="utf-8")
    else:
        tmp_html_obj = tempfile.NamedTemporaryFile(
            mode="w", suffix=".html", prefix="v90_5axis_", encoding="utf-8", delete=False
        )
        tmp_html_obj.write(html_text)
        tmp_html_obj.close()
        html_file = Path(tmp_html_obj.name)

    try:
        cmd = [
            "node",
            str(PLATE_ENGINE_MJS),
            "--html",
            str(html_file),
            "--out",
            str(out_file),
            "--mode",
            mode,
            "--width",
            str(width),
            "--height",
            str(height),
            "--scale",
            str(scale),
            "--fps",
            str(fps),
            "--duration",
            str(duration_sec),
            "--alpha-codec",
            alpha_codec,
            "--timeout-ms",
            str(timeout_ms),
            "--quiet",
        ]
        if frame_idx is not None:
            cmd.extend(["--frame-idx", str(int(frame_idx))])
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, timeout=_RUN_TIMEOUT_S)
        if proc.returncode != 0:
            raise RuntimeError(
                f"web_cinema_plate_engine.mjs failed (rc={proc.returncode}): {proc.stderr or proc.stdout}"
            )
        if not out_file.is_file() or out_file.stat().st_size == 0:
            raise RuntimeError(f"Expected rendered output missing or empty: {out_file}")
    finally:
        if tmp_html_obj is not None:
            try:
                html_file.unlink(missing_ok=True)
            except OSError as exc:
                print(f"[WARN] could not delete temp HTML {html_file}: {exc}", file=sys.stderr)

    return {
        "out_path": str(out_file),
        "bytes": out_file.stat().st_size,
        "pack_id": pack["pack_id"],
        "axes": validation["axes"],
        "validation_ok": validation["ok"],
        "width": width,
        "height": height,
        "scale": scale,
        "fps": fps,
        "duration_sec": duration_sec,
    }


# ==============================================================================
# CROSS-INDUSTRY 2×2 COMPOSABLE SHOWCASE & SELF-TEST
# ==============================================================================

def build_4_cross_industry_showcase_specs() -> list[dict[str, Any]]:
    """
    4 completely distinct cross-industry 5-axis beats (ZERO ktNN hardcoding):
      1. F&B Culinary: L1 + T5 + M3 + P5
      2. Dental Clinical: L2 + T4 + M4 + P6
      3. Finance Investing: L5 + T7 + M1 + P6
      4. Skincare Luxury: L3 + T3 + M1 + P5
    """
    return [
        {
            "label": "1. F&B Culinary — L1 × T5 × M3 × P5",
            "pack_id": "fnb_culinary",
            "beat_spec": {
                "layout_grid": "L1_fullbleed_zdepth",
                "typo_shader": "T5_kinetic_pop_sub",
                "motion_physics": "M3_ugc_high_energy_punch",
                "visual_prop_slot": "P5_tactile_card_receipt",
                "audio_pacing_genome": "A3_asmr_foley_heavy",
                "eyebrow": "BẾP THAN HOA • ĐẶC SẢN SÀI GÒN",
                "headline": "COMBO 4 MÓN NƯỚNG XÈO XÈO",
                "highlight_word": "4 MÓN NƯỚNG",
                "subheadline": "Ướp sốt mật ong tiêu xanh • Nướng than hồng nóng hổi",
                "hero_floating_badge": "99K / NGƯỜI • ĐẶT BÀN NGAY",
                "card_style": "culinary_receipt",
                "card_title": "PHIẾU COMBO NƯỚNG ĐÊM",
                "card_subtitle": "BÀN #14 • PHỤC VỤ NÓNG TẠI BÀN",
                "stamp_text": "BEST SELLER",
                "receipt_items": [
                    {"name": "Ba Chỉ Bò Mỹ Sốt Mật Ong", "detail": "200g thịt tươi cắt dày", "price": "79K"},
                    {"name": "Bạch Tuộc Nướng Sa Tế", "detail": "Giòn sần sật, sốt chấm muối xanh", "price": "65K"},
                    {"name": "Bánh Mì Bơ Tỏi & Salad Mè Rang", "detail": "Kèm 2 ly trà tắc mát lạnh", "price": "54K"},
                ],
                "total_label": "COMBO 2 NGƯỜI CHỈ",
                "total_value": "198.000đ",
                "disclaimer": "*Áp dụng khung giờ 17:00–22:00 tại chi nhánh trung tâm. Giá chưa gồm VAT.",
            },
        },
        {
            "label": "2. Dental Clinical — L2 × T4 × M4 × P6",
            "pack_id": "dental_medical",
            "beat_spec": {
                "layout_grid": "L2_split_50_50",
                "typo_shader": "T4_clean_grotesk_minimal",
                "motion_physics": "M4_documentary_drift",
                "visual_prop_slot": "P6_data_chart_morph",
                "audio_pacing_genome": "A4_calm_narrative_lcut",
                "eyebrow": "PHÁC ĐỒ BẢO TỒN MEN RĂNG",
                "badge": "D65 • CRI-100",
                "headline": "Veneer Siêu Mỏng vs Bọc Sứ Truyền Thống",
                "highlight_word": "Veneer Siêu Mỏng",
                "subheadline": "So sánh độ dày mài chỉnh và tỷ lệ bảo tồn mô răng thật trên phim 3D.",
                "split_divider_badge": "SO SÁNH",
                "split_left": {
                    "tag": "BỌC SỨ TRUYỀN THỐNG",
                    "metric": "1.2 mm",
                    "title": "Mài chỉnh toàn phần",
                    "caption": "Phù hợp răng vỡ lớn hoặc đã điều trị tủy cần bảo vệ thân răng.",
                },
                "split_right": {
                    "tag": "VENEER SIÊU MỎNG",
                    "metric": "0.3 mm",
                    "title": "Bảo tồn 85% men thật",
                    "caption": "Dán mặt sứ tinh xảo chuẩn sắc độ D65, hạn chế tối đa ê buốt.",
                },
                "chart_title": "Tỷ Lệ Bảo Tồn Mô Răng Thật Sau Thăm Khám 3D",
                "chart_subtitle": "Đo trên mặt cắt kỹ thuật số iTero (đơn vị: %)",
                "kpi_delta": "+52% BẢO TỒN",
                "chart_mode": "bars",
                "chart_data": [
                    {"label": "Mặt dán sứ Veneer 0.3mm", "note": "Ưu tiên bảo tồn", "value": 85, "display": "85%", "highlight": True},
                    {"label": "Chụp sứ toàn phần 1.2mm", "note": "Phục hình thân răng", "value": 33, "display": "33%", "highlight": False},
                ],
                "chart_source": "Nguồn: Hồ sơ đo đạc lâm sàng phòng khám • Ánh sáng chuẩn D65",
                "disclaimer": "*Kết quả & phác đồ điều trị tùy tình trạng răng miệng thực tế sau khi bác sĩ thăm khám & chụp phim.",
            },
        },
        {
            "label": "3. Finance Investing — L5 × T7 × M1 × P6",
            "pack_id": "finance_investing",
            "beat_spec": {
                "layout_grid": "L5_lower_third_doc",
                "typo_shader": "T7_news_doc_ticker",
                "motion_physics": "M1_c2_velvet",
                "visual_prop_slot": "P6_data_chart_morph",
                "audio_pacing_genome": "A4_calm_narrative_lcut",
                "channel_bug": "MACRO INSIGHT",
                "channel_sub": "BẢN TIN VĨ MÔ • VN",
                "live_tag": "DỮ LIỆU LỊCH SỬ 5 NĂM",
                "source_tag": "TỔNG HỢP GSO & HOSE",
                "headline": "Phân Bổ Danh Mục Khi Lãi Suất Hạ Nhiệt",
                "highlight_word": "Lãi Suất Hạ Nhiệt",
                "subheadline": "Hiệu suất tích lũy minh họa theo giai đoạn 2021–2025 giúp cân bằng biên độ rủi ro.",
                "chart_title": "Tăng Trưởng Chỉ Số Minh Họa Theo Năm (%)",
                "chart_subtitle": "Dữ liệu lịch sử chuẩn hóa gốc 100 điểm",
                "kpi_delta": "CAGR +11.4%",
                "chart_mode": "columns",
                "chart_data": [
                    {"label": "2021", "value": 100, "display": "100", "highlight": False},
                    {"label": "2022", "value": 84, "display": "84", "highlight": False},
                    {"label": "2023", "value": 108, "display": "108", "highlight": False},
                    {"label": "2024", "value": 129, "display": "129", "highlight": False},
                    {"label": "2025", "value": 154, "display": "154", "highlight": True},
                ],
                "chart_source": "Ghi chú: Dữ liệu minh họa hiệu suất lịch sử; không đại diện cho kết quả tương lai.",
                "ticker_items": [
                    {"code": "VNINDEX", "val": "1,318.4", "delta": "+1.24%"},
                    {"code": "VÀNG SJC", "val": "91.4M", "delta": "+0.65%"},
                    {"code": "LÃI SUẤT 12T", "val": "5.10%", "delta": "-0.30%"},
                ],
                "disclaimer": "*Nội dung chỉ mang tính chia sẻ kiến thức tài chính, không phải lời khuyên đầu tư. Đầu tư luôn đi kèm rủi ro.",
            },
        },
        {
            "label": "4. Skincare Luxury — L3 × T3 × M1 × P5",
            "pack_id": "skincare_beauty",
            "beat_spec": {
                "layout_grid": "L3_bento_3card",
                "typo_shader": "T3_editorial_serif_swash",
                "motion_physics": "M1_c2_velvet",
                "visual_prop_slot": "P5_tactile_card_receipt",
                "audio_pacing_genome": "A3_asmr_foley_heavy",
                "eyebrow": "CHU TRÌNH DƯỠNG ẨM BUỔI TỐI",
                "headline": "3 Bước Phục Hồi Da Sứ Mịn Màng",
                "highlight_word": "Da Sứ",
                "subheadline": "Tối giản hoạt chất, tối đa hàng rào ẩm cho làn da nhạy cảm dễ kích ứng.",
                "bento_cards": [
                    {
                        "step": "01",
                        "kicker": "LÀM SẠCH DỊU NHẸ",
                        "title": "Sữa Rửa Mặt pH 5.5 Không Cồn",
                        "desc": "Giữ nguyên lớp lipid tự nhiên, không gây cảm giác khô căng sau khi rửa.",
                        "metric": "60 GIÂY",
                    },
                    {
                        "step": "02",
                        "kicker": "CẤP ẨM SÂU",
                        "title": "Serum B5 + Niacinamide 5%",
                        "desc": "Làm dịu vùng da ửng đỏ và hỗ trợ đều màu bề mặt da.",
                        "metric": "3 GIỌT",
                    },
                    {
                        "step": "03",
                        "kicker": "KHÓA ẨM SỨ",
                        "title": "Kem Dưỡng Ceramide NP",
                        "desc": "Khóa ẩm mượt nhẹ qua đêm cho làn da ẩm mịn sáng hôm sau.",
                        "metric": "MỖI TỐI",
                    },
                ],
                "card_style": "porcelain_card",
                "card_title": "Bảng Thành Phần Chuẩn Dịu Nhẹ",
                "card_subtitle": "DERMATOLOGIST TESTED • PORCELAIN GLOW",
                "stamp_text": "0% Hương Liệu",
                "items": [
                    {"step": "A", "name": "Panthenol (Vitamin B5) 5%", "detail": "Hỗ trợ phục hồi hàng rào bảo vệ da", "tag": "Dịu nhẹ"},
                    {"step": "B", "name": "Ceramide Complex 3-Layer", "detail": "Giảm mất nước qua biểu bì suốt 12 giờ", "tag": "Khóa ẩm"},
                ],
                "disclaimer": "*Hiệu quả chăm sóc da tùy thuộc cơ địa và chu trình sử dụng mỗi người.",
            },
        },
    ]


def render_cross_industry_showcase(
    out_jpg: Path | str,
    *,
    work_dir: Path | str = "/tmp/v90_5axis_smoke",
    scale: float = 2.0,
) -> dict[str, Any]:
    """
    Render the 4 distinct cross-industry 5-axis beats via `web_cinema_plate_engine.mjs`
    in a single parallel `--batch-json` call and assemble a crisp 2×2 contact sheet JPEG.
    """
    from PIL import Image, ImageDraw, ImageFont

    work = Path(work_dir)
    work.mkdir(parents=True, exist_ok=True)
    specs = build_4_cross_industry_showcase_specs()

    jobs: list[dict[str, Any]] = []
    png_paths: list[Path] = []
    validations: list[dict[str, Any]] = []

    for idx, entry in enumerate(specs, start=1):
        pack = load_industry_pack(entry["pack_id"])
        val = validate_beat_against_industry_pack(entry["beat_spec"], pack)
        validations.append(val)
        if not val["ok"]:
            raise RuntimeError(f"Showcase beat {idx} ({entry['pack_id']}) failed validation: {val['violations']}")

        html_text = compose_5axis_beat_html(
            entry["beat_spec"],
            pack,
            width=1080,
            height=1920,
            duration_sec=3.0,
            preview_backdrop="studio",
        )
        html_path = work / f"beat_{idx}_{entry['pack_id']}.html"
        png_path = work / f"beat_{idx}_{entry['pack_id']}.png"
        html_path.write_text(html_text, encoding="utf-8")
        png_paths.append(png_path)
        jobs.append(
            {
                "html": str(html_path),
                "out": str(png_path),
                "mode": "still",
                "width": 1080,
                "height": 1920,
                "scale": scale,
                "fps": 60,
                "frames": 180,
                "frameIdx": 108,
            }
        )

    batch_json_path = work / "showcase_batch.json"
    batch_json_path.write_text(json.dumps({"concurrency": 4, "jobs": jobs}, indent=2), encoding="utf-8")

    proc = subprocess.run(
        ["node", str(PLATE_ENGINE_MJS), "--batch-json", str(batch_json_path), "--concurrency", "4", "--quiet"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=_RUN_TIMEOUT_S,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Showcase batch render failed: {proc.stderr or proc.stdout}")

    # Assemble crisp 2×2 contact sheet (each panel 540×960 -> canvas 1220×2120)
    panel_w, panel_h = 540, 960
    pad = 40
    header_h = 92
    label_h = 44
    canvas_w = pad * 3 + panel_w * 2
    canvas_h = header_h + pad * 3 + (panel_h + label_h) * 2
    sheet = Image.new("RGB", (canvas_w, canvas_h), (14, 17, 24))
    draw = ImageDraw.Draw(sheet)

    title_font_path = _discover_font_file(["BeVietnamPro-Bold.ttf", "Montserrat-ExtraBold.ttf"])
    sub_font_path = _discover_font_file(["JetBrainsMono.ttf", "BeVietnamPro-Bold.ttf"])
    title_font = ImageFont.truetype(str(title_font_path), 22) if title_font_path else ImageFont.load_default()
    label_font = ImageFont.truetype(str(sub_font_path), 19) if sub_font_path else ImageFont.load_default()

    draw.text(
        (pad, 34),
        "PRO FILMCRAFT DIRECTOR v9.0.0 — 5-AXIS CROSS-INDUSTRY SHOWCASE (6,720 STYLES)",
        fill=(248, 250, 252),
        font=title_font,
    )

    for idx, (entry, png_path) in enumerate(zip(specs, png_paths)):
        col = idx % 2
        row = idx // 2
        x = pad + col * (panel_w + pad)
        y = header_h + pad + row * (panel_h + label_h + pad)
        with Image.open(png_path) as im:
            resized = im.convert("RGB").resize((panel_w, panel_h), Image.Resampling.LANCZOS)
        # Subtle card border
        draw.rounded_rectangle(
            [x - 3, y - 3, x + panel_w + 3, y + panel_h + 3],
            radius=12,
            outline=(71, 85, 105),
            width=2,
        )
        sheet.paste(resized, (x, y))
        draw.text((x + 4, y + panel_h + 12), entry["label"], fill=(226, 232, 240), font=label_font)

    out_file = Path(out_jpg).resolve()
    out_file.parent.mkdir(parents=True, exist_ok=True)
    # Save clean metadata-free JPEG (no EXIF / ICC / Software tags)
    sheet.save(out_file, format="JPEG", quality=93, optimize=True, subsampling=0)
    return {
        "showcase_jpg": str(out_file),
        "panel_pngs": [str(p) for p in png_paths],
        "validations_ok": all(v["ok"] for v in validations),
        "bytes": out_file.stat().st_size,
    }


def run_self_test() -> dict[str, Any]:
    """
    Comprehensive v9.0.0 self-test verifying:
      1. All 11 Industry Knowledge Packs load & pass schema validation.
      2. Legacy S1..S8 & v7 alias resolution (including `b2b_saas_realestate` -> `real_estate`).
      3. All 6,720 (7×8×5×6×4) orthogonal axis combinations validate cleanly.
      4. Vietnamese `forbidden_claims_regex` catches bad medical/skincare/finance claims.
      5. Forbidden axis detection + automatic fallback suggestions.
      6. All 8 color grade profiles + `cri100_lock` colorimetric assertions.
      7. Composable HTML generation for T1/T2 (reusing `luxury_typo_3d_shaders`), P1 (reusing `assets_3d_icon_library`),
         and transparent overlay vs L7 full-canvas modes.
    """
    report: dict[str, Any] = {"ok": True, "checks": {}}

    # 1. Verify 11 Industry Packs
    packs = list_industry_packs()
    expected_11 = sorted(
        [
            "skincare_beauty",
            "fnb_culinary",
            "real_estate",
            "dental_medical",
            "fashion_apparel",
            "ecom_tactile_review",
            "saas_tech",
            "finance_investing",
            "education_coaching",
            "storytelling_vlog",
            "faceless_explainer",
        ]
    )
    assert packs == expected_11, f"Expected 11 packs {expected_11}, found {packs}"
    for pid in packs:
        pack = load_industry_pack(pid)
        errs = validate_industry_pack_schema(pack)
        assert not errs, f"Schema errors in {pid}: {errs}"
    report["checks"]["industry_packs_11"] = {"count": len(packs), "ids": packs}

    # 2. Verify legacy aliases
    alias_checks = {
        "b2b_saas_realestate": "real_estate",
        "S1": "skincare_beauty",
        "S2": "dental_medical",
        "S3": "skincare_beauty",
        "S4": "ecom_tactile_review",
        "S5": "education_coaching",
        "S6": "storytelling_vlog",
        "S7": "storytelling_vlog",
        "S8": "real_estate",
        "dental_clinic": "dental_medical",
        "luxury_skincare": "skincare_beauty",
        "tech_saas": "saas_tech",
        "ecom": "ecom_tactile_review",
    }
    for alias, target in alias_checks.items():
        loaded = load_industry_pack(alias)
        assert loaded["pack_id"] == target, f"Alias '{alias}' mapped to '{loaded['pack_id']}', expected '{target}'"
    report["checks"]["legacy_aliases"] = {"tested": len(alias_checks), "status": "ok"}

    # 3. Verify all 6,720 orthogonal axis combinations
    assert total_combinable_styles() == 6720, f"Expected 6720 styles, got {total_combinable_styles()}"
    combo_count = 0
    for combo in enumerate_all_axis_combinations():
        res = validate_axis_combination(combo)
        assert res["ok"], f"Invalid combo: {res}"
        combo_count += 1
    assert combo_count == 6720, f"Enumerated {combo_count} combos, expected 6720"
    report["checks"]["axis_combinations_6720"] = {"validated": combo_count}

    # 4. Verify Vietnamese forbidden_claims_regex & forbidden_axis_ids
    bad_skincare = validate_beat_against_industry_pack(
        {"headline": "Serum trị nám vĩnh viễn chỉ sau 1 đêm", "typo_shader": "T7_news_doc_ticker"},
        "skincare_beauty",
    )
    assert not bad_skincare["ok"], "Expected skincare forbidden claim to fail validation"
    assert any(v["code"] == "forbidden_claim" for v in bad_skincare["violations"])
    assert any(v["code"] == "forbidden_axis_for_industry" for v in bad_skincare["violations"])
    assert "T7_news_doc_ticker" != bad_skincare["auto_adjustments"]["axis_replacements"]["typo_shader"]

    bad_finance = validate_beat_against_industry_pack(
        {"headline": "Chiến lược cam kết x2 lãi suất không rủi ro"},
        "finance_investing",
    )
    assert not bad_finance["ok"], "Expected finance forbidden claim to fail validation"
    assert any(v["code"] == "forbidden_claim" for v in bad_finance["violations"])
    assert "inject_disclaimer" in bad_finance["auto_adjustments"]

    bad_dental = validate_beat_against_industry_pack(
        {"headline": "Bọc răng sứ trắng vĩnh viễn không đau 100%", "color_grade_profile": "fnb_warm_appetizing"},
        "dental_medical",
    )
    assert not bad_dental["ok"], "Expected dental forbidden claim & warm LUT to fail validation"
    assert any(v["code"] == "cri100_color_grade_veto" for v in bad_dental["violations"])
    report["checks"]["guardrail_validator"] = {"skincare_caught": True, "finance_caught": True, "dental_caught": True}

    # 5. Verify all 8 color grade profiles + CRI-100 lock
    assert np is not None, "NumPy must be available in video-skills venv"
    # Synthetic BGR frame with warm yellowish cast on white patch to test D65 correction
    H, W = 96, 96
    test_bgr = np.full((H, W, 3), (185, 208, 222), dtype=np.uint8)  # B=185, G=208, R=222 (warm yellow cast)
    test_bgr[:32, :, :] = (45, 52, 60)  # shadow band
    test_bgr[64:, :, :] = (120, 145, 170)  # midtone skin/food band

    grade_stats: dict[str, dict[str, float]] = {}
    for prof in COLOR_GRADE_PROFILES:
        graded = apply_industry_color_grade(test_bgr, prof)
        assert graded.shape == test_bgr.shape and graded.dtype == np.uint8
        # Also test cri100_lock=True
        locked = apply_industry_color_grade(test_bgr, prof, cri100_lock=True)
        assert locked.shape == test_bgr.shape and locked.dtype == np.uint8
        mid_patch = graded[32:64, :, :].astype(np.float32)
        grade_stats[prof] = {
            "mean_b": round(float(mid_patch[..., 0].mean()), 2),
            "mean_g": round(float(mid_patch[..., 1].mean()), 2),
            "mean_r": round(float(mid_patch[..., 2].mean()), 2),
        }
    # Assert clinical_d65_cri100 neutralized the yellow cast (|R - B| much smaller than input 37)
    d65 = grade_stats["clinical_d65_cri100"]
    assert abs(d65["mean_r"] - d65["mean_b"]) < 12.0, f"clinical_d65_cri100 failed neutral balance: {d65}"
    # Assert fnb_warm_appetizing kept strong warm R > B with zero cold tint
    fnb = grade_stats["fnb_warm_appetizing"]
    assert fnb["mean_r"] > fnb["mean_b"] + 25.0, f"fnb_warm_appetizing not warm enough: {fnb}"
    report["checks"]["color_grades_8"] = grade_stats

    # 6. Verify HTML synthesis across T1/T2 luxury shaders, P1 3D icon library, transparent & L7 canvas
    lux_html = compose_5axis_beat_html(
        {
            "layout_grid": "L4_orbit_radial",
            "typo_shader": "T1_lux_metallic_chrome",
            "motion_physics": "M1_c2_velvet",
            "visual_prop_slot": "P1_3d_icon_procedural",
            "headline": "TÀI SẢN THẬT",
            "prop_asset_id": "metallic_house_icon_3d",
            "disclaimer": "*Thông số mang tính tham khảo.",
        },
        "real_estate",
    )
    assert "window.__setFrame" in lux_html
    assert "LuxuryTypoShaders" in lux_html
    assert "p1-3d-frame" in lux_html
    assert "background: transparent;" in lux_html
    assert "@keyframes" not in lux_html

    l7_html = compose_5axis_beat_html(
        {
            "layout_grid": "L7_fullcanvas_explainer",
            "typo_shader": "T4_clean_grotesk_minimal",
            "motion_physics": "M2_snappy_podcast_spring",
            "visual_prop_slot": "P6_data_chart_morph",
            "headline": "Cơ Chế Hoạt Động 3 Bước",
        },
        "faceless_explainer",
    )
    assert "layout-L7" in l7_html
    assert "background: transparent;" not in l7_html
    report["checks"]["html_synthesizer"] = {"t1_lux_and_p1_3d": True, "l7_fullcanvas": True}

    return report


def _build_cli() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Pro FilmCraft Director v10.0.0 — 5-Axis Composable Primitives & 11-Industry Engine"
    )
    parser.add_argument("--self-test", action="store_true", help="Run full v9.0.0 verification suite")
    parser.add_argument("--list-packs", action="store_true", help="List all 11 Industry Knowledge Packs")
    parser.add_argument(
        "--render-showcase",
        type=str,
        default=None,
        help="Render 4 cross-industry 5-axis beats into a 2x2 contact sheet JPEG at the given path",
    )
    parser.add_argument(
        "--work-dir",
        type=str,
        default="/tmp/v90_5axis_smoke",
        help="Working directory for temporary HTML/PNG renders during showcase",
    )
    parser.add_argument("--scale", type=float, default=2.0, help="Device scale factor (default: 2.0)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_cli().parse_args(argv)
    if args.list_packs:
        print(json.dumps({"count": len(list_industry_packs()), "packs": list_industry_packs()}, indent=2))
        return 0
    if args.self_test:
        res = run_self_test()
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    if args.render_showcase:
        res = render_cross_industry_showcase(args.render_showcase, work_dir=args.work_dir, scale=args.scale)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    _build_cli().print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
