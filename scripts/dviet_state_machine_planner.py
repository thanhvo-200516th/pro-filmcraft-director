#!/usr/bin/env python3
"""
dviet_state_machine_planner.py (v8.0.0) — 6-State `@__dviet` Canonical Visual & Wave-Pacing
Autonomous Edit Planner + Closed-Loop Discriminator Auto-Repair Engine.

Enforces ALL empirical `@__dviet` 19-video (`45,582`-frame) laws:
  1. Strict Bans on `v7.3` Anti-Patterns (`0%` in `@__dviet`):
     - `use_boxed_speaker_card = False` (`0` speakers trapped in rounded Canva/webcam cards on white slides;
       `ST03_FULL_CANVAS_LIGHT_EXPLAINER` renders a 100% Full-Canvas 3D Studio Plate with `0` speaker box!).
     - `use_corner_pip = False` by default in `dviet_signature` (`0` corner Squircle PiP webcam boxes).
     - `use_neon_body_stroke = False` (`0` 360-degree red/orange neon body strokes).
  2. 6-State `@__dviet` Visual Progression & Wave Pacing:
     - `shot_dur_cv >= 0.42`, `wave_sign_flip_ratio >= 0.40`.
     - Alternates Fast Montage Bursts (`0.75–1.45s`) with Velvet Cognitive/Emotional Glides
       (`2.60–5.20s`, `>= 82%` glide screen-time).
     - Enforces `Zoom-Out : Zoom-In >= 2.2 : 1` (`Post-Cut Velvet Settle-Out 1.18 -> 1.02` +
       `1/3` Asymmetric Reframe `x_offset_px = ±95..135px` on close-ups opening a `2/3` wall stage).
     - Canonical 6 States:
         * `ST01_HOOK_CLONE_STROBE`          (`0.0s – ~2.8s`: 2-Frame White RVM Clone Strobe + `kt15` / `kt13`, `<= 0.10s`)
         * `ST02_ZDEPTH_GIANT_BEHIND_HERO`   (`>= 2–3` flagship A-roll beats / 40s: Kodak-2383 + `kt13` `156–212px`
                                              `z_plane="behind_subject"`, `Y in [340, 740]`, RVM `Z2` + Optical Light-Wrap)
         * `ST03_FULL_CANVAS_LIGHT_EXPLAINER` (`1–2` flips / 40s on `#EEF4EA` / `#FAFAFA`: 100% Full-Canvas 3D Studio Plate
                                              `frosted_glass_bento_steps` / `isometric_3d_prompt_browser` / `skewed_3d_polaroid_trio`,
                                              `0` speaker box, `0` overlapping text collision!)
         * `ST04_LUMINANCE_BLEND_BROLL`      (B-Roll or Living Motion Canvas + Bimodal `J-Cut -360ms` +
                                              `kt14_luminance_blend_invert_kinetic` `difference`/`exclusion`/`overlay_guarded`)
         * `ST05_MOODY_MYTH_UNDERWATER_DROP` (Pain/contrast thesis: `380Hz` Underwater LPF -> `0.18–0.48s` `-inf dB`
                                              Silence Vacuum -> Beat-Drop + `kt09_strike_myth_laser_2phase` + Edge Optical Film-Burn)
         * `ST06_SHUTTER_POLAROID_FINISHER`  (Final `1.6–2.4s` CTA/payoff: `kt16_shutter_polaroid_flash_finisher`
                                              `4f` X-Ray Negative Invert -> tilted `#F5F2EB` Polaroid freeze + `leica_shutter_flash`)
  3. Anti-Monotony `kt01..kt16` & Strict `@__dviet` SFX Restraint:
     - Syllable-onset locked `kt01..kt16` (`0` `ALL CAPS KICKER`, `<= 15%` pills, `>= 5` silhouettes, `15–28%` clean breathing).
     - 7-Category Organic SFX Cue List (`10–16` events / `40s`, `200ms` sonic mutex, `0` whisper/breath-cut SFX).
     - `apply_discriminator_auto_repair(plan_dict, repair_patch) -> dict` for Stage 6 Closed-Loop Auto-Tuning.

CLI Usage:
  ~/.venvs/video-skills/bin/python3 scripts/dviet_state_machine_planner.py --self-test
  ~/.venvs/video-skills/bin/python3 scripts/dviet_state_machine_planner.py --words-tl <WORDS_TL_JSON> --out <PLAN_JSON>
"""
from __future__ import annotations

import argparse
from collections.abc import Sequence
import copy
import json
import math
import random
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

import numpy as np

VERSION = "11.0.0"
SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_ROOT / "scripts"
TOOLS_DIR = SCRIPTS_DIR / "tools"

for _p in (str(SCRIPTS_DIR), str(TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# Canonical 6 `@__dviet` Visual States
CANONICAL_DVIET_STATES: tuple[str, ...] = (
    "ST01_HOOK_CLONE_STROBE",
    "ST02_ZDEPTH_GIANT_BEHIND_HERO",
    "ST03_FULL_CANVAS_LIGHT_EXPLAINER",
    "ST04_LUMINANCE_BLEND_BROLL",
    "ST05_MOODY_MYTH_UNDERWATER_DROP",
    "ST06_SHUTTER_POLAROID_FINISHER",
)

# Canonical 7-Category Organic/Tactile SFX Pack (`visual_archetypes_catalog.json` -> `organic_foley_7_pack`)
ORGANIC_7_SFX_CATEGORIES: tuple[str, ...] = (
    "archival_paper_slide",
    "mech_key_tactile_tick",
    "leica_shutter_click",
    "muted_felt_thud",
    "crystal_glass_ping",
    "linen_cloth_brush",
    "soft_air_puff",
)

# Full `v8.0` 16-Template Kinetic Typography Catalog (`kt01..kt16`)
KINETIC_16_CATALOG: dict[str, dict[str, Any]] = {
    "kt01_kiss_editorial_2line": {
        "silhouette": "SIL_KISS_2L",
        "entrance_style": "player3_air_cushion_kiss_20f",
        "tier": "hero",
        "supports_pill": True,
        "default_z_plane": "foreground_over_subject",
    },
    "kt02_feather_swash_overlap": {
        "silhouette": "SIL_FEATHER_SWASH",
        "entrance_style": "feather29_swash_bloom_22f",
        "tier": "hero",
        "supports_pill": False,
        "default_z_plane": "foreground_over_subject",
    },
    "kt03_per_word_nonlinear_bloom": {
        "silhouette": "SIL_WORD_STAGGER",
        "entrance_style": "nonlinear_word_stagger_18f",
        "tier": "hero",
        "supports_pill": False,
        "default_z_plane": "foreground_over_subject",
    },
    "kt04_ghost_to_focus_stack": {
        "silhouette": "SIL_GHOST_STACK",
        "entrance_style": "ghost_defocus_rack_14f",
        "tier": "counterpoint",
        "supports_pill": False,
        "default_z_plane": "foreground_over_subject",
    },
    "kt05_wall_spatial_counterpoint": {
        "silhouette": "SIL_WALL_HOP",
        "entrance_style": "wall_diagonal_hop_16f",
        "tier": "counterpoint",
        "supports_pill": False,
        "default_z_plane": "foreground_over_subject",
    },
    "kt06_bridge_anchor_live_swap": {
        "silhouette": "SIL_BRIDGE_SWAP",
        "entrance_style": "anchor_slot_roll_12f",
        "tier": "counterpoint",
        "supports_pill": True,
        "default_z_plane": "foreground_over_subject",
    },
    "kt07_telescoping_char_rollout": {
        "silhouette": "SIL_CHAR_ACCORDION",
        "entrance_style": "grapheme_telescope_rollout_16f",
        "tier": "counterpoint",
        "supports_pill": False,
        "default_z_plane": "foreground_over_subject",
    },
    "kt08_mist_evaporation_reveal": {
        "silhouette": "SIL_MIST_GRADIENT",
        "entrance_style": "gaussian_mist_evaporation_18f",
        "tier": "counterpoint",
        "supports_pill": False,
        "default_z_plane": "foreground_over_subject",
    },
    "kt09_strike_myth_laser_2phase": {
        "silhouette": "SIL_MYTH_STRIKE",
        "entrance_style": "laser_strike_2phase_flip_20f",
        "tier": "hero",
        "supports_pill": False,
        "default_z_plane": "foreground_over_subject",
    },
    "kt10_cursor_bars_pillar_gate": {
        "silhouette": "SIL_CURSOR_HUD",
        "entrance_style": "center_pillar_gate_wipe_18f",
        "tier": "hero",
        "supports_pill": True,
        "default_z_plane": "foreground_over_subject",
    },
    "kt11_cranial_svg_arc_or_tilt": {
        "silhouette": "SIL_TILT_OR_ARC",
        "entrance_style": "cranial_arc_clockwise_20f",
        "tier": "special",
        "supports_pill": False,
        "default_z_plane": "midground_behind_subject",
    },
    "kt12_whisper_or_directional_echo": {
        "silhouette": "SIL_WHISPER_ECHO",
        "entrance_style": "whisper_directional_echo_12f",
        "tier": "whisper",
        "supports_pill": False,
        "default_z_plane": "foreground_over_subject",
    },
    "kt13_zdepth_giant_editorial_sandwich": {
        "silhouette": "SIL_ZDEPTH_GIANT",
        "entrance_style": "player3_aircushion_zdepth_settle",
        "tier": "hero_zdepth",
        "supports_pill": False,
        "default_z_plane": "behind_subject",
    },
    "kt14_luminance_blend_invert_kinetic": {
        "silhouette": "SIL_BLEND_INVERT",
        "entrance_style": "horiz_motion_blur_invert_glide",
        "tier": "broll_blend",
        "supports_pill": False,
        "default_z_plane": "front",
    },
    "kt15_clone_wall_3d_strobe_hook": {
        "silhouette": "SIL_3D_WALL_STROBE",
        "entrance_style": "wall_3d_2frame_strobe_rgb",
        "tier": "hook_strobe",
        "supports_pill": True,
        "default_z_plane": "front",
    },
    "kt16_shutter_polaroid_flash_finisher": {
        "silhouette": "SIL_POLAROID_FINISHER",
        "entrance_style": "shutter_flash_xray_polaroid_settle",
        "tier": "finisher",
        "supports_pill": False,
        "default_z_plane": "front",
    },
}

# Canonical 6 `v8.1` Podcast Amber Orbit States
PODCAST_AMBER_ORBIT_STATES: tuple[str, ...] = (
    "PO01_AMBER_DUAL_CAPTION",
    "PO02_CONCENTRIC_ORBIT_RADAR",
    "PO03_WHITE_CARD_ORANGE_BEHIND",
    "PO04_AR_FLOATING_ORANGE_NODES",
    "PO05_WHITE_DUAL_CARD_RIBBON",
    "PO06_DARK_GLASS_HIGHLIGHT_BOX",
)

# `v8.1` 6-Piece Podcast Amber Orbit Kinetic Catalog (`kt17..kt22`)
KINETIC_PODCAST_6_CATALOG: dict[str, dict[str, Any]] = {
    "kt17_podcast_amber_dual_caption": {
        "silhouette": "SIL_PODCAST_AMBER_DUAL",
        "entrance_style": "podcast_amber_word_spring",
        "tier": "podcast_caption",
        "supports_pill": True,
        "default_z_plane": "front",
    },
    "kt18_podcast_concentric_orbit_radar": {
        "silhouette": "SIL_PODCAST_ORBIT_RADAR",
        "entrance_style": "concentric_orbit_expand",
        "tier": "podcast_orbit",
        "supports_pill": False,
        "default_z_plane": "front",
    },
    "kt19_white_card_behind_orange_title": {
        "silhouette": "SIL_WHITE_CARD_ORANGE_BG",
        "entrance_style": "white_polarity_title_rise",
        "tier": "podcast_white_card",
        "supports_pill": False,
        "default_z_plane": "front",
    },
    "kt20_ar_floating_orange_nodes": {
        "silhouette": "SIL_AR_ORANGE_NODES",
        "entrance_style": "ar_nodes_svg_connect",
        "tier": "podcast_ar_nodes",
        "supports_pill": False,
        "default_z_plane": "front",
    },
    "kt21_white_dual_card_ribbon_swap": {
        "silhouette": "SIL_WHITE_DUAL_RIBBON",
        "entrance_style": "ribbon_dual_card_swap",
        "tier": "podcast_dual_ribbon",
        "supports_pill": False,
        "default_z_plane": "front",
    },
    "kt22_dark_glass_highlight_box": {
        "silhouette": "SIL_DARK_GLASS_HIGHLIGHT",
        "entrance_style": "dark_glass_amber_wipe",
        "tier": "podcast_glass_box",
        "supports_pill": False,
        "default_z_plane": "front",
    },
}

KINETIC_22_CATALOG: dict[str, dict[str, Any]] = {**KINETIC_16_CATALOG, **KINETIC_PODCAST_6_CATALOG}

COLOR_WORLDS_V80: dict[str, dict[str, str]] = {
    "podcast_amber_orbit": {
        "primary_hex": "#FF9436",
        "primary_dark_ink": "#D95404",
        "pain_hex": "#FF6A1A",
        "light_canvas_hex": "#FFFFFF",
        "light_canvas_alt_hex": "#FFFFFF",
        "dark_canvas_hex": "#050508",
        "text_on_dark": "#FFFFFF",
        "text_on_light": "#141418",
        "polaroid_hex": "#FFFFFF",
        "grade_lut": "podcast_amber_studio_v81",
    },
    "emerald_cream_7707": {
        "primary_hex": "#2EE86E",
        "primary_dark_ink": "#065F46",
        "pain_hex": "#FF4D5E",
        "light_canvas_hex": "#EEF4EA",
        "light_canvas_alt_hex": "#FAFAFA",
        "dark_canvas_hex": "#0B0F0E",
        "text_on_dark": "#FAFAFA",
        "text_on_light": "#0F172A",
        "polaroid_hex": "#F5F2EB",
        "grade_lut": "kodak_2383_warm_emerald",
    },
    "amber_obsidian_7706": {
        "primary_hex": "#F59E0B",
        "primary_dark_ink": "#92400E",
        "pain_hex": "#EF4444",
        "light_canvas_hex": "#FAFAFA",
        "light_canvas_alt_hex": "#EEF4EA",
        "dark_canvas_hex": "#0C0A09",
        "text_on_dark": "#FAFAFA",
        "text_on_light": "#111827",
        "polaroid_hex": "#F5F2EB",
        "grade_lut": "kodak_2383_amber_halation",
    },
    "sapphire_porcelain_7688": {
        "primary_hex": "#38BDF8",
        "primary_dark_ink": "#1D4ED8",
        "pain_hex": "#F43F5E",
        "light_canvas_hex": "#FAFAFA",
        "light_canvas_alt_hex": "#EEF4EA",
        "dark_canvas_hex": "#090D16",
        "text_on_dark": "#FAFAFA",
        "text_on_light": "#0F172A",
        "polaroid_hex": "#F5F2EB",
        "grade_lut": "kodak_2383_clean_ tungsten",
    },
    "violet_studio_7677": {
        "primary_hex": "#8C6CFF",
        "primary_dark_ink": "#4C1D95",
        "pain_hex": "#FF4D5E",
        "light_canvas_hex": "#FAFAFA",
        "light_canvas_alt_hex": "#EEF4EA",
        "dark_canvas_hex": "#0D0B14",
        "text_on_dark": "#FAFAFA",
        "text_on_light": "#111111",
        "polaroid_hex": "#F5F2EB",
        "grade_lut": "kodak_2383_editorial_violet",
    },
}

STUDIO_3D_LIGHT_PLATES: tuple[str, ...] = (
    "frosted_glass_bento_steps",
    "isometric_3d_prompt_browser",
    "skewed_3d_polaroid_trio",
)

_PAIN_MYTH_KEYWORDS: frozenset[str] = frozenset(
    {
        "sai lầm", "giả trân", "không phải", "mắc bệnh", "nhựa", "không thật",
        "lỗi", "thất bại", "tại sao", "đừng", "chán", "nghi ngờ", "bế tắc",
        "phá hỏng", "mất", "xấu", "dở", "khó",
    }
)
_EXPLAINER_STEP_KEYWORDS: frozenset[str] = frozenset(
    {
        "3 bước", "ba bước", "bước 1", "bước 2", "bước 3", "quy trình",
        "công thức", "hệ thống", "cấu trúc", "thứ nhất", "thứ hai",
    }
)
_PROMPT_TECH_KEYWORDS: frozenset[str] = frozenset(
    {"prompt", "website", "công cụ", "tool", "ai", "code", "mẫu câu", "browser"}
)
_POLAROID_PROOF_KEYWORDS: frozenset[str] = frozenset(
    {"3 ảnh", "ba ảnh", "tấm ảnh", "ví dụ", "kết quả", "khách hàng", "sản phẩm"}
)

_ALL_CAPS_KICKER_RE = re.compile(r"^(?:[—–\-•|]+\s*)?[A-ZÀÁẢÃẠĂẮẰẲẴẶÂẤẦẨẪẬĐÈÉẺẼẸÊẾỀỂỄỆÌÍỈĨỊÒÓỎÕỌÔỐỒỔỖỘƠỚỜỞỠỢÙÚỦŨỤƯỨỪỬỮỰỲÝỶỸỴ0-9\s•/|:-]{5,}$")


# ---------------------------------------------------------------------------
# Normalization & Helper Utilities
# ---------------------------------------------------------------------------

def nfc(val: Any) -> str:
    if val is None:
        return ""
    return " ".join(unicodedata.normalize("NFC", str(val)).split())


def snap_frame_s(t_s: float, fps: int = 60) -> float:
    return round(round(float(t_s) * fps) / float(fps), 6)


def _parse_words_tl(words_tl: Any) -> list[dict[str, Any]]:
    if words_tl is None:
        return []
    src = words_tl
    if isinstance(src, (str, Path)):
        p = Path(str(src)).expanduser()
        if p.is_file():
            src = json.loads(p.read_text(encoding="utf-8"))
        else:
            return []

    if isinstance(src, dict):
        seq = (
            src.get("words")
            or src.get("words_tl")
            or src.get("words_nfc")
            or [w for seg in (src.get("segments") or []) if isinstance(seg, dict) for w in (seg.get("words") or [])]
        )
    elif isinstance(src, (list, tuple)):
        seq = list(src)
    else:
        seq = []

    out: list[dict[str, Any]] = []
    for item in seq:
        if isinstance(item, (list, tuple)) and len(item) >= 2:
            w = nfc(item[0])
            t0 = float(item[1])
            t1 = float(item[2]) if len(item) >= 3 else (t0 + 0.16)
        elif isinstance(item, dict):
            w = nfc(item.get("word") if item.get("word") is not None else (item.get("text") or item.get("w") or ""))
            if item.get("start_ms") is not None or item.get("tl_start_ms") is not None:
                ms0 = float(item["start_ms"] if item.get("start_ms") is not None else item["tl_start_ms"])
                ms1 = item.get("end_ms") if item.get("end_ms") is not None else item.get("tl_end_ms")
                t0 = ms0 / 1000.0
                t1 = (float(ms1) / 1000.0) if ms1 is not None else (t0 + 0.16)
            else:
                s0 = item.get("t0") if item.get("t0") is not None else (item.get("start") if item.get("start") is not None else item.get("s"))
                if s0 is None:
                    continue
                t0 = float(s0)
                s1 = item.get("t1") if item.get("t1") is not None else (item.get("end") if item.get("end") is not None else item.get("e"))
                t1 = float(s1) if s1 is not None else (t0 + 0.16)
        else:
            continue
        if not w:
            continue
        clean = w.lower().strip(" ,.;:!?\"'()[]{}«»“”‘’…—–-")
        out.append({"word": w, "clean": clean, "t0": round(max(0.0, t0), 6), "t1": round(max(t0 + 0.035, t1), 6)})
    out.sort(key=lambda d: (d["t0"], d["t1"]))
    return out


def _normalize_rig_profile(rig_profile: dict[str, Any] | None) -> dict[str, Any]:
    base = {
        "hair_crown_y": 790.0,
        "eye_y": 935.0,
        "chin_y": 1145.0,
        "face_cx": 540.0,
        "shoulder_w": 740.0,
        "torso_bot_y": 1920.0,
        "wall_luma": 92.0,
        "is_daylight": False,
        "dy_flush": 0.0,
    }
    if isinstance(rig_profile, dict):
        for k in list(base.keys()):
            if rig_profile.get(k) is not None:
                base[k] = rig_profile[k]
    base["hair_crown_y"] = float(base["hair_crown_y"])
    base["eye_y"] = float(base["eye_y"])
    base["chin_y"] = float(base["chin_y"])
    base["face_cx"] = float(base["face_cx"])
    base["shoulder_w"] = float(base["shoulder_w"])
    base["torso_bot_y"] = float(base["torso_bot_y"])
    base["wall_luma"] = float(base["wall_luma"])
    base["is_daylight"] = bool(base["is_daylight"])
    base["dy_flush"] = float(base["dy_flush"])
    return base


def _normalize_broll_clips(broll_clips: Sequence[Any] | None) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for idx, item in enumerate(broll_clips or ()):
        if isinstance(item, (str, Path)):
            out.append({"id": f"broll_{idx+1:02d}", "path": str(item), "dur_s": 4.0})
        elif isinstance(item, dict):
            p = item.get("path") or item.get("src") or f"virtual_broll_{idx+1:02d}"
            out.append({**item, "id": str(item.get("id") or f"broll_{idx+1:02d}"), "path": str(p)})
    return out


def sanitize_no_all_caps_kicker(text: str) -> str:
    """Strictly ban fabricated `— ALL CAPS KICKER` corporate headers (`0%` in `@__dviet`)."""
    t = nfc(text).strip()
    if not t:
        return ""
    t = re.sub(r"^[—–\-•|]+\s*", "", t).strip()
    if _ALL_CAPS_KICKER_RE.match(t) and any(ch.isalpha() for ch in t):
        return ""
    return t.lower()


# ---------------------------------------------------------------------------
# Wave-Pacing Shot Segmenter (`shot_dur_cv >= 0.42`, `wave_sign_flip_ratio >= 0.40`, `>=82%` Glides)
# ---------------------------------------------------------------------------

def _build_wave_pacing_shot_windows(
    duration_sec: float,
    words: Sequence[dict[str, Any]],
    *,
    fps: int = 60,
    seed: int = 8001,
) -> list[dict[str, Any]]:
    """
    Partition `[0.0, duration_sec]` into an alternating `@__dviet` Tempo Contrast Wave:
      - Shot 0 (`ST01`): `~2.65–2.80s` (`0.0s – ~2.8s`) single-take Hook Clone Strobe glide
      - Interior shots: alternates Fast Montage Bursts (`0.75–1.45s`) with Velvet Cognitive/Emotional
        Glides (`2.60–5.20s`, oscillating between medium glides `~2.65–3.05s` and deep glides `~4.55–5.15s`
        so `wave_sign_flip_ratio >= 0.40` AND `shot_dur_cv >= 0.42` AND `glide_screen_time_share >= 0.82`!)
      - Final shot (`ST06`): `1.65–2.25s` (`1.6–2.4s`) Polaroid Shutter Finisher
    Snaps interior cut points gently to nearby spoken word boundaries when possible without violating bounds.
    """
    rng = random.Random(seed)
    total_f = max(int(round(6.0 * fps)), int(round(duration_sec * fps)))
    dur_s = total_f / float(fps)

    # Ultra-short clip fallback (< 14s)
    if dur_s < 14.0:
        d_fin = min(2.0, max(1.6, dur_s * 0.18))
        d_b1 = min(1.0, max(0.75, dur_s * 0.09))
        rem = max(3.0, dur_s - d_fin - d_b1)
        g1 = rem * 0.38
        g2 = rem * 0.62
        raw_durs = [g1, d_b1, g2, d_fin]
        kinds = ["velvet_glide", "fast_burst", "velvet_glide", "polaroid_finisher"]
    else:
        finisher_hi = min(2.15, max(1.66, dur_s * 0.106))
        finisher_lo = min(finisher_hi - 0.02, max(1.62, dur_s * 0.095))
        finisher_dur = round(rng.uniform(finisher_lo, finisher_hi), 3)
        hook_dur = min(2.80, max(2.62, round(rng.uniform(2.63, min(2.80, max(2.65, dur_s * 0.168))), 3)))
        rem_mid = dur_s - hook_dur - finisher_dur

        # Target ~3 fast bursts per 40s (~7.5% of timeline) so Velvet Glides own ~85-89% (>= 82%!)
        n_bursts = max(1, int(round(3.0 * (dur_s / 40.0))))
        b_hi = min(1.08, max(0.79, dur_s * 0.052))
        burst_durs = [round(rng.uniform(0.77, b_hi), 3) for _ in range(n_bursts)]
        while sum(burst_durs) + finisher_dur > 0.162 * dur_s and len(burst_durs) > 1:
            burst_durs.pop()
        n_bursts = len(burst_durs)

        glide_budget = rem_mid - sum(burst_durs)
        # Choose interior glide count so average interior glide is ~3.65-3.90s (oscillating 2.64s <-> 5.15s!)
        n_int_glides = max(2, int(round(glide_budget / 3.72)))
        while glide_budget / n_int_glides < 2.90 and n_int_glides > 1:
            n_int_glides -= 1
        while glide_budget / n_int_glides > 4.70:
            n_int_glides += 1

        # Construct high-contrast alternating Velvet Glides (5.14s deep glide <-> 2.65s crisp glide)
        mean_g = glide_budget / float(n_int_glides)
        amp_g = max(0.25, min(1.38, max(5.14 - mean_g, mean_g - 2.65)))
        int_glides: list[float] = []
        for gi in range(n_int_glides):
            sign = 1.0 if (gi % 2 == 0) else -1.0
            jitter = rng.uniform(-0.03, 0.03) * amp_g
            int_glides.append(max(2.64, min(5.16, mean_g + sign * amp_g + jitter)))

        # Iteratively distribute budget remainder across unclamped glides to preserve peak-to-trough spread
        for _ in range(6):
            diff_rem = glide_budget - sum(int_glides)
            if abs(diff_rem) <= 1e-6:
                break
            free_idxs = [
                gi for gi in range(n_int_glides)
                if (diff_rem > 0 and int_glides[gi] < 5.16 - 1e-4) or (diff_rem < 0 and int_glides[gi] > 2.64 + 1e-4)
            ]
            if not free_idxs:
                break
            step_adj = diff_rem / float(len(free_idxs))
            for gi in free_idxs:
                int_glides[gi] = max(2.64, min(5.16, int_glides[gi] + step_adj))

        # Interleave Fast Montage Bursts across the interior Velvet Glides cleanly
        burst_slots = set()
        if n_bursts > 0:
            for bi in range(n_bursts):
                slot = int(round((bi + 0.4) * n_int_glides / float(n_bursts)))
                while slot in burst_slots and slot + 1 <= n_int_glides:
                    slot += 1
                burst_slots.add(min(n_int_glides, slot))

        raw_durs = [hook_dur]
        kinds = ["velvet_glide"]
        b_cursor = 0
        for gi in range(n_int_glides):
            if gi in burst_slots and b_cursor < len(burst_durs):
                raw_durs.append(burst_durs[b_cursor])
                kinds.append("fast_burst")
                b_cursor += 1
            raw_durs.append(int_glides[gi])
            kinds.append("velvet_glide")
        while b_cursor < len(burst_durs):
            raw_durs.append(burst_durs[b_cursor])
            kinds.append("fast_burst")
            b_cursor += 1
        raw_durs.append(finisher_dur)
        kinds.append("polaroid_finisher")

    # Convert to cumulative cut points & gently snap to nearby word boundaries where safe
    word_edges = sorted({float(w["t0"]) for w in words} | {float(w["t1"]) for w in words})
    bounds = [0.0]
    acc = 0.0
    for d in raw_durs[:-1]:
        acc += d
        bounds.append(acc)
    bounds.append(dur_s)

    def _valid_kind_dur(k: str, d_val: float) -> bool:
        if dur_s < 14.0:
            return d_val >= 0.65
        if k == "velvet_glide":
            return 2.605 <= d_val <= 5.195
        if k == "fast_burst":
            return 0.755 <= d_val <= 1.445
        return 1.605 <= d_val <= 2.395

    if word_edges and dur_s >= 14.0:
        for bi in range(1, len(bounds) - 1):
            target_t = bounds[bi]
            # Look for closest word boundary within ±0.16s that preserves left & right shot duration bounds
            near = [we for we in word_edges if abs(we - target_t) <= 0.16]
            near.sort(key=lambda we: abs(we - target_t))
            for cand_t in near:
                cand_f_t = snap_frame_s(cand_t, fps)
                d_left = cand_f_t - bounds[bi - 1]
                d_right = bounds[bi + 1] - cand_f_t
                if _valid_kind_dur(kinds[bi - 1], d_left) and _valid_kind_dur(kinds[bi], d_right):
                    bounds[bi] = cand_f_t
                    break

    # Quantize exact frame boundaries at `fps`
    f_bounds = [0]
    for b_val in bounds[1:-1]:
        f_cand = max(f_bounds[-1] + int(round(0.75 * fps)), min(total_f - int(round(1.60 * fps)), int(round(b_val * fps))))
        f_bounds.append(f_cand)
    f_bounds.append(total_f)

    shots_out: list[dict[str, Any]] = []
    for i in range(len(f_bounds) - 1):
        f0, f1 = f_bounds[i], f_bounds[i + 1]
        s0 = round(f0 / float(fps), 6)
        s1 = round(f1 / float(fps), 6)
        shots_out.append(
            {
                "shot_index": i,
                "shot_id": f"sh_{i+1:02d}",
                "start_s": s0,
                "end_s": s1,
                "dur_s": round((f1 - f0) / float(fps), 6),
                "start_frame": f0,
                "end_frame": f1,
                "pacing_role": kinds[i],
            }
        )
    return shots_out


# ---------------------------------------------------------------------------
# Semantic Phrase Extraction & State Assignment (`ST01` .. `ST06`)
# ---------------------------------------------------------------------------

def _words_in_window(words: Sequence[dict[str, Any]], t0: float, t1: float) -> list[dict[str, Any]]:
    hits = [w for w in words if float(w["t1"]) > t0 + 0.02 and float(w["t0"]) < t1 - 0.02]
    if not hits and words:
        mid = 0.5 * (t0 + t1)
        nearest = min(words, key=lambda w: abs(0.5 * (float(w["t0"]) + float(w["t1"])) - mid))
        if abs(0.5 * (float(nearest["t0"]) + float(nearest["t1"])) - mid) <= 2.5:
            hits = [nearest]
    return hits


# ---------------------------------------------------------------------------
# Semantic Vietnamese Lexicon & Phrase Extractor (`text_vi.json` + Zero-Dangling Prepositions)
# ---------------------------------------------------------------------------

_TEXT_VI_LEXICON_CACHE: dict[str, Any] | None = None

_CORE_DANGLING_PREPOSITIONS_VI: frozenset[str] = frozenset(
    {
        "tại", "là", "để", "của", "với", "nhưng", "và", "hay", "hoặc", "thì", "mà",
        "bị", "được", "trong", "trên", "dưới", "phía", "một", "các", "những", "rất",
        "cái", "ở", "vào", "từ", "về", "do", "bởi", "theo", "khi", "nếu", "vì",
        "nên", "rằng", "như", "đang", "đã", "sẽ", "vẫn", "vừa", "cũng", "còn", "chỉ",
        "cho", "qua", "tới", "đến",
    }
)

_DANGLING_HEAD_ONLY_VI: frozenset[str] = frozenset(
    {
        "nhất", "này", "đó", "ấy", "kia", "nhé", "nha", "ạ", "thôi", "nữa", "lắm",
        "bạn", "mình", "tôi", "anh", "chị", "em", "họ", "nó", "bọn", "chúng",
        "tất", "nhiên", "phải", "có", "thành", "bên", "nhá", "vừa",
    }
)

_DANGLING_TAIL_ONLY_VI: frozenset[str] = frozenset(
    {
        "nhé", "nha", "nhá", "ạ", "đâu", "thôi", "lắm", "hơn", "thứ", "tất", "nhiên",
        "bạn", "mình", "tôi", "bọn", "chúng", "vừa", "luôn", "hiện", "ra", "trông",
        "bên", "mắc", "làm", "chú", "phức",
    }
)

_IMPLICIT_SENTENCE_STARTERS_VI: frozenset[str] = frozenset(
    {
        "bước", "và", "rất", "nếu", "tại", "hãy", "ở", "nhưng", "tất", "còn", "khi", "để", "vì",
    }
)

_CLAUSE_BREAK_CONNECTORS_VI: frozenset[str] = frozenset(
    {
        "nhưng", "hoặc", "mà", "thì", "vì", "nên", "nếu", "khi", "để", "vừa",
    }
)

_NUMBER_WORDS_VI: frozenset[str] = frozenset(
    {"1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín", "mười"}
)

_EXTRA_COMPOUND_PAIRS_VI: frozenset[str] = frozenset(
    {
        "sản phẩm", "giả trân", "bóng nhựa", "bóng bẩy", "kết cấu", "ánh sáng",
        "chuyển động", "phòng ban", "bình luận", "hệ thống", "khách hàng", "biến dạng",
        "đổ bóng", "khuyết điểm", "điện ảnh", "ống kính", "tương phản", "chiều sâu",
        "gửi tặng", "mẫu câu", "thương hiệu", "chân thật", "tự nhiên", "sắc nét",
        "xưởng media", "sử dụng", "khóa chặt", "khóa ảnh", "chữ prompt", "mẫu prompt",
        "video sản", "ảnh sản", "không thật", "bước 1", "bước 2", "bước 3",
        "thứ 1", "thứ 2", "thứ 3", "thứ nhất", "thứ hai", "thứ ba",
    }
)

_ASR_LOANWORD_NORMALIZE_VI: dict[str, str] = {
    "prom": "Prompt",
    "promt": "Prompt",
    "tài": "tại",
    "xã": "giả",
}


def _load_text_vi_lexicon() -> dict[str, Any]:
    global _TEXT_VI_LEXICON_CACHE
    if _TEXT_VI_LEXICON_CACHE is not None:
        return _TEXT_VI_LEXICON_CACHE

    data_p = SKILL_ROOT / "data" / "text_vi.json"
    raw: dict[str, Any] = {}
    if data_p.is_file():
        try:
            raw = json.loads(data_p.read_text(encoding="utf-8"))
        except Exception:
            raw = {}

    pairs = set(str(x).strip().lower() for x in (raw.get("pairs") or [])) | set(_EXTRA_COMPOUND_PAIRS_VI)
    func = set(str(x).strip().lower() for x in (raw.get("function") or []))
    leads = set(str(x).strip().lower() for x in (raw.get("leads") or []))
    trails = set(str(x).strip().lower() for x in (raw.get("trails") or []))
    units = set(str(x).strip().lower() for x in (raw.get("units") or [])) | {"bước", "ảnh", "video", "phần", "lỗi", "cách"}
    cta_verbs = set(str(x).strip().lower() for x in (raw.get("cta_verbs") or [])) | {"bình luận", "comment", "gửi tặng", "nhắn", "gõ"}

    _TEXT_VI_LEXICON_CACHE = {
        "pairs": frozenset(pairs),
        "function": frozenset(func),
        "leads": frozenset(leads),
        "trails": frozenset(trails),
        "units": frozenset(units),
        "cta_verbs": frozenset(cta_verbs),
    }
    return _TEXT_VI_LEXICON_CACHE


def _clean_vi_token(tok: str) -> str:
    return nfc(tok).strip(" ,.;:!?\"'()[]{}«»“”‘’…—–-").lower()


def has_dangling_vi_stopword(phrase: str) -> bool:
    """Return True if `phrase` starts or ends on a dangling Vietnamese preposition/connector."""
    toks = [_clean_vi_token(w) for w in nfc(phrase).split()]
    toks = [t for t in toks if t]
    if not toks:
        return False
    first_t = toks[0]
    last_t = toks[-1]
    if first_t in _CORE_DANGLING_PREPOSITIONS_VI or first_t in _DANGLING_HEAD_ONLY_VI:
        return True
    if last_t in _CORE_DANGLING_PREPOSITIONS_VI or last_t in _DANGLING_TAIL_ONLY_VI:
        return True
    if last_t == "bước" and (len(toks) == 1 or toks[-2] not in _NUMBER_WORDS_VI):
        return True
    if len(toks) >= 2 and last_t in _NUMBER_WORDS_VI and toks[-2] not in ("bước", "thứ", "phần", "cấp", "số", "lần"):
        if not any(ch.isdigit() for ch in last_t):
            return True
    return False


def trim_dangling_vi_phrase(
    text: str,
    max_words: int | None = None,
    *,
    preserve_compounds: bool = True,
) -> str:
    """
    Trim leading/trailing Vietnamese prepositions & function connectors and enforce `max_words`
    without slicing 2-word `text_vi.json` compounds in half or leaving dangling tails.
    """
    lex = _load_text_vi_lexicon()
    pairs = lex["pairs"]
    raw_toks = [w.strip(" ,.;:!?\"'()[]{}«»“”‘’…—–-") for w in nfc(text).split()]
    raw_toks = [w for w in raw_toks if w]
    if not raw_toks:
        return ""

    norm_toks: list[str] = []
    for idx_w, w in enumerate(raw_toks):
        low = w.lower()
        if low == "prom" or low == "promt":
            norm_toks.append("Prompt")
        elif low == "tài" and idx_w + 1 < len(raw_toks) and raw_toks[idx_w + 1].lower() in ("phòng", "xưởng", "công", "nhà"):
            norm_toks.append("tại")
        else:
            norm_toks.append(w)

    lo = 0
    hi = len(norm_toks)

    while lo < hi:
        t_lo = _clean_vi_token(norm_toks[lo])
        if t_lo in _CORE_DANGLING_PREPOSITIONS_VI or t_lo in _DANGLING_HEAD_ONLY_VI:
            lo += 1
            continue
        break

    if max_words is not None and (hi - lo) > max_words:
        cand_hi = lo + max_words
        if preserve_compounds and cand_hi < hi and cand_hi > lo:
            pair_cut = f"{_clean_vi_token(norm_toks[cand_hi - 1])} {_clean_vi_token(norm_toks[cand_hi])}"
            if pair_cut in pairs:
                if max_words >= 2 and (cand_hi - 1) > lo:
                    cand_hi -= 1
                elif cand_hi + 1 <= hi and (cand_hi + 1 - lo) <= max_words + 1:
                    cand_hi += 1
        hi = cand_hi

    while hi > lo:
        t_hi = _clean_vi_token(norm_toks[hi - 1])
        prev_t = _clean_vi_token(norm_toks[hi - 2]) if (hi - lo) >= 2 else ""
        if t_hi in _CORE_DANGLING_PREPOSITIONS_VI or t_hi in _DANGLING_TAIL_ONLY_VI:
            hi -= 1
            continue
        if t_hi == "bước" and prev_t not in _NUMBER_WORDS_VI:
            hi -= 1
            continue
        if t_hi in ("1", "một") and prev_t in ("mắc", "có", "là", "như"):
            hi -= 1
            continue
        break

    kept = norm_toks[lo:hi]
    if not kept:
        # Fallback: pick strongest content token in raw_toks
        content = [w for w in norm_toks if _clean_vi_token(w) not in _CORE_DANGLING_PREPOSITIONS_VI]
        kept = content[: max(1, min(2, max_words or 2))] if content else norm_toks[:1]
    return " ".join(kept)


def extract_semantic_hero_phrase_vi(
    shot_words: Sequence[dict[str, Any]],
    shot_start_s: float,
    *,
    all_words: Sequence[dict[str, Any]] | None = None,
    shot_end_s: float | None = None,
    state: str = "",
) -> dict[str, Any]:
    """
    Grammar-aware Vietnamese Hero / Counterpoint / CTA Phrase Extractor (`Fix #2`):
      - Respects hard punctuation boundaries (`.,;!?…`) so adjacent sentence ends/starts (`"nhất. Bước 1"`) NEVER merge.
      - Protects `data/text_vi.json` `1,199+` 2-word compounds (`"sản phẩm"`, `"kết cấu"`, `"chuyển động"`, `"ánh sáng"`, etc.).
      - Uses a `±0.85s` clause-completion lookahead/lookback across fast J-cut boundaries when a micro-burst ends on a preposition (`"media tại"` -> `"media Overpower"`).
      - Strictly bans dangling prepositions/connectors at head or tail (`0` `"Phía Dưới Là"`, `0` `"MEDIA TẠI"`, `0` `"NHẤT BƯỚC"`, `0` `"Chữ Prompt Để"`).
    """
    if not shot_words and not all_words:
        return {
            "lead_text": "",
            "main_text": "điểm nhấn thị giác",
            "accent_text": "",
            "lead_onset_s": round(shot_start_s, 4),
            "main_onset_s": round(shot_start_s + 0.08, 4),
            "accent_onset_s": round(shot_start_s + 0.28, 4),
            "word_triggers": [],
            "raw_transcript": "",
        }

    lex = _load_text_vi_lexicon()
    pairs = lex["pairs"]
    func_set = lex["function"]
    units_set = lex["units"]

    s_end = float(shot_end_s) if shot_end_s is not None else (float(shot_words[-1]["t1"]) if shot_words else shot_start_s + 2.0)

    # Build extended clause context when shot is a micro-burst or ends on a dangling preposition, or ST06 CTA
    pool_words: list[dict[str, Any]] = list(shot_words)
    if all_words:
        last_clean = _clean_vi_token(pool_words[-1]["word"]) if pool_words else ""
        need_lookahead = (len(pool_words) <= 4) or (last_clean in _CORE_DANGLING_PREPOSITIONS_VI) or (last_clean in ("thứ", "bước"))
        need_lookback = (state == "ST06_SHUTTER_POLAROID_FINISHER") or (len(pool_words) <= 2)
        lo_t = (shot_start_s - 1.35) if need_lookback else (shot_start_s - 0.02)
        hi_t = (s_end + 0.95) if need_lookahead else (s_end + 0.02)
        ext = [w for w in all_words if float(w["t1"]) > lo_t and float(w["t0"]) < hi_t]
        if ext:
            pool_words = ext

    if not pool_words:
        pool_words = list(shot_words)

    # Normalize common ASR homophones in context (e.g. "xã chân" -> "giả trân", "prom" -> "Prompt")
    norm_pool: list[dict[str, Any]] = []
    for idx_p, w_item in enumerate(pool_words):
        w_copy = dict(w_item)
        raw_w = str(w_copy["word"])
        cl_w = _clean_vi_token(raw_w)
        nxt_cl = _clean_vi_token(pool_words[idx_p + 1]["word"]) if idx_p + 1 < len(pool_words) else ""
        if cl_w in ("prom", "promt"):
            punct = raw_w[len(raw_w.rstrip(".,;!?")) :]
            w_copy["word"] = "Prompt" + punct
            w_copy["clean"] = "prompt"
        elif cl_w == "xã" and nxt_cl in ("chân", "trân"):
            w_copy["word"] = "giả"
            w_copy["clean"] = "giả"
        elif cl_w == "chân" and idx_p > 0 and _clean_vi_token(pool_words[idx_p - 1]["word"]) in ("xã", "giả"):
            punct = raw_w[len(raw_w.rstrip(".,;!?")) :]
            w_copy["word"] = "trân" + punct
            w_copy["clean"] = "trân"
        elif cl_w == "tài" and nxt_cl in ("phòng", "xưởng"):
            w_copy["word"] = "Tại"
            w_copy["clean"] = "tại"
        elif cl_w == "niên" and nxt_cl == "ảnh":
            w_copy["word"] = "điện"
            w_copy["clean"] = "điện"
        norm_pool.append(w_copy)

    # Split `norm_pool` into grammatical sub-clauses at:
    #   (a) hard punctuation (.,;!?…),
    #   (b) implicit Whisper capitalized sentence starters ("...tốt nhất Bước 1", "...Agency Rất nhiều"),
    #   (c) mid-sentence clause break connectors ("nhưng", "hoặc", "mà", "để", "nếu", "vừa")!
    clauses: list[list[dict[str, Any]]] = []
    cur_cl: list[dict[str, Any]] = []
    for idx_np, w_item in enumerate(norm_pool):
        raw_s = str(w_item["word"]).strip()
        cl_tok = _clean_vi_token(raw_s)
        is_cap_start = (
            idx_np > 0
            and len(cur_cl) >= 1
            and bool(raw_s)
            and raw_s[0].isupper()
            and cl_tok in _IMPLICIT_SENTENCE_STARTERS_VI
        )
        if is_cap_start and cur_cl:
            clauses.append(cur_cl)
            cur_cl = []
        if cl_tok in _CLAUSE_BREAK_CONNECTORS_VI:
            if cur_cl:
                clauses.append(cur_cl)
                cur_cl = []
            continue
        cur_cl.append(w_item)
        if raw_s.endswith((".", "!", "?", ";", "…")) or (raw_s.endswith(",") and len(cur_cl) >= 2):
            clauses.append(cur_cl)
            cur_cl = []
    if cur_cl:
        clauses.append(cur_cl)

    def _score_span(sub_ws: Sequence[dict[str, Any]]) -> tuple[float, str, list[dict[str, Any]]]:
        raw_join = " ".join(str(x["word"]).strip(" ,.;:!?\"'()[]{}…") for x in sub_ws)
        trimmed = trim_dangling_vi_phrase(raw_join, max_words=4, preserve_compounds=True)
        if not trimmed or has_dangling_vi_stopword(trimmed):
            return (-999.0, "", [])
        t_toks = [_clean_vi_token(x) for x in trimmed.split() if _clean_vi_token(x)]
        if not t_toks:
            return (-999.0, "", [])

        # Match back to word objects for exact onset timing
        matched_ws = [
            x for x in sub_ws
            if _clean_vi_token(x["word"]) in t_toks
        ] or list(sub_ws[:1])

        sc = 0.0
        # 1. Reward 2-word `text_vi.json` compounds
        for k_i in range(len(t_toks) - 1):
            bg = f"{t_toks[k_i]} {t_toks[k_i + 1]}"
            if bg in pairs:
                sc += 4.2
            if t_toks[k_i] in _NUMBER_WORDS_VI and t_toks[k_i + 1] in units_set:
                sc += 4.0
            if t_toks[k_i] == "bước" and (t_toks[k_i + 1] in _NUMBER_WORDS_VI or t_toks[k_i + 1] == "thứ"):
                sc += 4.5

        # 2. Reward content nouns/verbs & technical/brand anchors; penalize pure function words
        content_cnt = 0
        for orig_w in trimmed.split():
            ct = _clean_vi_token(orig_w)
            if ct not in func_set and ct not in _CORE_DANGLING_PREPOSITIONS_VI and ct not in _DANGLING_HEAD_ONLY_VI:
                content_cnt += 1
                sc += 1.8
            if ct in ("ai", "prompt", "studio", "camera", "media", "agency", "logo", "video", "ảnh"):
                sc += 2.2
            if any(ch.isupper() for ch in orig_w) and len(orig_w) >= 2:
                sc += 1.4

        if content_cnt == 0:
            sc -= 14.0
        internal_preps = sum(1 for tok_x in t_toks[1:-1] if tok_x in ("tại", "của", "cho", "với", "trên", "dưới", "ở"))
        sc -= 2.8 * internal_preps

        # 3. State-specific semantic boosts
        joined_low = " ".join(t_toks)
        if state == "ST06_SHUTTER_POLAROID_FINISHER":
            if any(cta in joined_low for cta in ("prompt", "bình luận", "comment", "gửi tặng")):
                sc += 6.0
        elif state == "ST05_MOODY_MYTH_UNDERWATER_DROP":
            if any(pk in joined_low for pk in _PAIN_MYTH_KEYWORDS):
                sc += 5.0

        # 4. Prefer 2..3 crisp words for maximum kinetic visual impact
        if 2 <= len(t_toks) <= 3:
            sc += 2.2
        elif len(t_toks) == 4:
            sc += 1.0
        else:
            sc -= 1.2

        # 5. Prefer words whose acoustic onset falls directly inside `[shot_start_s, s_end]`
        in_win = sum(1 for x in matched_ws if shot_start_s - 0.06 <= float(x["t0"]) <= s_end + 0.06)
        sc += 1.5 * in_win
        return (sc, trimmed, matched_ws)

    candidates: list[tuple[float, str, list[dict[str, Any]], int, int, int]] = []
    for cl_idx, cl_ws in enumerate(clauses):
        m_len = len(cl_ws)
        for i0 in range(m_len):
            for win_l in range(1, min(6, m_len - i0 + 1)):
                i1 = i0 + win_l
                # Respect compound boundary on left and right of `[i0:i1]`
                if i0 > 0 and f"{_clean_vi_token(cl_ws[i0 - 1]['word'])} {_clean_vi_token(cl_ws[i0]['word'])}" in pairs:
                    continue
                if i1 < m_len and f"{_clean_vi_token(cl_ws[i1 - 1]['word'])} {_clean_vi_token(cl_ws[i1]['word'])}" in pairs:
                    continue
                sc, tr_str, m_ws = _score_span(cl_ws[i0:i1])
                if sc > -100.0 and tr_str:
                    candidates.append((sc, tr_str, m_ws, cl_idx, i0, i1))

    # Also allow bridging `"media tại" + "Overpower Agency"` -> `"media Overpower"` when a preposition sits between nouns!
    for cl_ws in clauses:
        for idx_prep in range(1, len(cl_ws) - 1):
            mid_tok = _clean_vi_token(cl_ws[idx_prep]["word"])
            if mid_tok in ("tại", "của", "với", "cho"):
                l_noun = trim_dangling_vi_phrase(cl_ws[idx_prep - 1]["word"], max_words=1)
                r_phrase = trim_dangling_vi_phrase(
                    " ".join(x["word"] for x in cl_ws[idx_prep + 1 : min(len(cl_ws), idx_prep + 3)]),
                    max_words=2,
                )
                if l_noun and r_phrase and not has_dangling_vi_stopword(f"{l_noun} {r_phrase}"):
                    bridged = trim_dangling_vi_phrase(f"{l_noun} {r_phrase}", max_words=3)
                    if bridged and not has_dangling_vi_stopword(bridged):
                        candidates.append((9.2, bridged, [cl_ws[idx_prep - 1], cl_ws[idx_prep + 1]], -1, 0, 2))

    if candidates:
        candidates.sort(key=lambda item: item[0], reverse=True)
        _, best_main_raw, best_main_ws, best_cl_idx, best_i0, best_i1 = candidates[0]
    else:
        best_main_raw = trim_dangling_vi_phrase(" ".join(w["word"] for w in norm_pool), max_words=3) or "điểm nhấn"
        best_main_ws = list(norm_pool[: min(2, len(norm_pool))])
        best_cl_idx, best_i0, best_i1 = 0, 0, len(best_main_ws)

    # Pick non-overlapping secondary phrase (`accent_text` / `lead_text`) for counterpoint & 2-line templates
    best_main_toks_set = set(_clean_vi_token(t) for t in best_main_raw.split())
    lead_raw = ""
    acc_raw = ""
    lead_on = float(shot_words[0]["t0"]) if shot_words else shot_start_s
    main_on = max(shot_start_s, min(s_end - 0.08, float(best_main_ws[0]["t0"]))) if best_main_ws else shot_start_s
    acc_on = min(s_end - 0.04, main_on + 0.22)

    for sc_2, tr_2, ws_2, c_idx_2, j0, j1 in candidates[1:]:
        toks_2 = set(_clean_vi_token(t) for t in tr_2.split())
        if not toks_2 or len(toks_2 & best_main_toks_set) > 0:
            continue
        t2_on = float(ws_2[0]["t0"]) if ws_2 else main_on
        if t2_on < main_on - 0.05 and not lead_raw:
            lead_raw = tr_2
            lead_on = max(shot_start_s, t2_on)
        elif not acc_raw:
            acc_raw = tr_2
            acc_on = max(main_on + 0.12, min(s_end - 0.04, t2_on))
        if lead_raw and acc_raw:
            break

    main_txt = sanitize_no_all_caps_kicker(best_main_raw) or "điểm nhấn"
    lead_txt = sanitize_no_all_caps_kicker(lead_raw)
    acc_txt = sanitize_no_all_caps_kicker(acc_raw)

    base_trig_ws = list(shot_words) if shot_words else list(norm_pool)
    triggers = [
        {"word": nfc(w["word"]), "onset_s": round(float(w["t0"]), 4), "end_s": round(float(w["t1"]), 4)}
        for w in base_trig_ws[:10]
    ]
    return {
        "lead_text": lead_txt,
        "main_text": main_txt,
        "accent_text": acc_txt,
        "lead_onset_s": round(lead_on, 4),
        "main_onset_s": round(main_on, 4),
        "accent_onset_s": round(acc_on, 4),
        "word_triggers": triggers,
        "raw_transcript": " ".join(w["word"] for w in (shot_words or norm_pool)),
    }


def _extract_editorial_clauses_from_words(
    shot_words: Sequence[dict[str, Any]],
    shot_start_s: float,
    *,
    all_words: Sequence[dict[str, Any]] | None = None,
    shot_end_s: float | None = None,
    state: str = "",
) -> dict[str, Any]:
    """Backward-compatible wrapper around `extract_semantic_hero_phrase_vi`."""
    return extract_semantic_hero_phrase_vi(
        shot_words,
        shot_start_s,
        all_words=all_words,
        shot_end_s=shot_end_s,
        state=state,
    )


def _choose_light_plate_template(transcript_lower: str, flip_idx: int) -> str:
    if any(k in transcript_lower for k in _PROMPT_TECH_KEYWORDS):
        return "isometric_3d_prompt_browser"
    if any(k in transcript_lower for k in _POLAROID_PROOF_KEYWORDS):
        return "skewed_3d_polaroid_trio"
    if any(k in transcript_lower for k in _EXPLAINER_STEP_KEYWORDS):
        return "frosted_glass_bento_steps"
    return STUDIO_3D_LIGHT_PLATES[flip_idx % len(STUDIO_3D_LIGHT_PLATES)]


# ---------------------------------------------------------------------------
# Telemetry & Metrics Computation
# ---------------------------------------------------------------------------

def compute_plan_metrics(plan_dict: dict[str, Any]) -> dict[str, Any]:
    """Compute objective `@__dviet` 19-Video verification metrics on `plan_dict`."""
    shots = plan_dict.get("shots") or []
    typo_sched = plan_dict.get("typography_schedule") or []
    plates_3d = plan_dict.get("studio_plates_3d") or []
    sfx_cues = plan_dict.get("sfx_cues") or []
    fps = int(plan_dict.get("fps") or 60)
    dur_s = float(plan_dict.get("duration_sec") or (shots[-1]["end_s"] if shots else 40.0))
    total_f = max(1, int(round(dur_s * fps)))

    durs = np.array([float(s["dur_s"]) for s in shots], dtype=np.float64)
    mean_d = float(np.mean(durs)) if len(durs) > 0 else 1.0
    std_d = float(np.std(durs)) if len(durs) > 0 else 0.0
    shot_dur_cv = (std_d / mean_d) if mean_d > 1e-9 else 0.0

    # Wave sign-flip ratio across consecutive duration deltas
    if len(durs) >= 3:
        deltas = np.diff(durs)
        flips = 0
        valid_pairs = 0
        for i in range(1, len(deltas)):
            if abs(deltas[i - 1]) > 1e-6 and abs(deltas[i]) > 1e-6:
                valid_pairs += 1
                if deltas[i - 1] * deltas[i] < 0.0:
                    flips += 1
        wave_sign_flip_ratio = flips / float(max(1, valid_pairs))
    else:
        wave_sign_flip_ratio = 1.0

    glide_dur_sum = sum(float(s["dur_s"]) for s in shots if 2.60 - 1e-3 <= float(s["dur_s"]) <= 5.20 + 1e-3)
    glide_share = glide_dur_sum / max(1e-6, dur_s)

    zoom_out_cnt = sum(1 for s in shots if (s.get("camera") or {}).get("zoom_polarity") == "zoom_out")
    zoom_in_cnt = sum(1 for s in shots if (s.get("camera") or {}).get("zoom_polarity") == "zoom_in")
    zoom_ratio = (zoom_out_cnt / float(zoom_in_cnt)) if zoom_in_cnt > 0 else float(zoom_out_cnt)
    asym_cnt = sum(1 for s in shots if abs(float((s.get("camera") or {}).get("x_offset_px") or 0.0)) >= 95.0)

    state_counts: dict[str, int] = {st: 0 for st in CANONICAL_DVIET_STATES}
    for s in shots:
        st_name = str(s.get("state") or "")
        state_counts[st_name] = state_counts.get(st_name, 0) + 1

    zdepth_cnt = sum(1 for t in typo_sched if t.get("z_plane") == "behind_subject")
    zdepth_dur = sum(float(t["dur_s"]) for t in typo_sched if t.get("z_plane") == "behind_subject")
    light_flips = sum(1 for s in shots if s.get("polarity") == "light")

    # Typography anti-monotony metrics
    sils = [str(t.get("silhouette") or "") for t in typo_sched if t.get("silhouette")]
    sil_freq: dict[str, int] = {}
    max_consec_sil = 0
    cur_run = 0
    prev_sil = ""
    for sv in sils:
        sil_freq[sv] = sil_freq.get(sv, 0) + 1
        cur_run = (cur_run + 1) if sv == prev_sil else 1
        prev_sil = sv
        max_consec_sil = max(max_consec_sil, cur_run)

    max_sil_share = (max(sil_freq.values()) / float(len(typo_sched))) if typo_sched and sil_freq else 0.0
    all_caps_cnt = sum(
        1 for t in typo_sched if t.get("lead_text") and _ALL_CAPS_KICKER_RE.match(str(t["lead_text"]))
    )
    dangling_cnt = sum(
        1
        for t in typo_sched
        if has_dangling_vi_stopword(str(t.get("main_text") or ""))
        or (t.get("accent_text") and has_dangling_vi_stopword(str(t.get("accent_text") or "")))
    ) + sum(
        1
        for pl in plates_3d
        if has_dangling_vi_stopword(str(pl.get("headline_text") or ""))
    )
    pill_cnt = sum(1 for t in typo_sched if bool(t.get("has_pill_badge")))
    pill_share = (pill_cnt / float(len(typo_sched))) if typo_sched else 0.0

    # Frame-exact Clean Zero-Overlay Breathing ratio & Plate-Text Collision check
    occupied = np.zeros(total_f, dtype=bool)
    plate_mask = np.zeros(total_f, dtype=bool)
    for pl in plates_3d:
        f0 = max(0, int(round(float(pl["start_s"]) * fps)))
        f1 = min(total_f, int(round(float(pl["end_s"]) * fps)))
        occupied[f0:f1] = True
        plate_mask[f0:f1] = True

    collision_frames = 0
    for tp in typo_sched:
        f0 = max(0, int(round(float(tp["at_s"]) * fps)))
        f1 = min(total_f, int(round((float(tp["at_s"]) + float(tp["dur_s"])) * fps)))
        collision_frames += int(plate_mask[f0:f1].sum())
        occupied[f0:f1] = True

    clean_breathing_ratio = float(1.0 - occupied.mean())

    # Extract contiguous clean breathing windows
    breathing_windows: list[list[float]] = []
    in_b = False
    b_s = 0
    for fi in range(total_f):
        if not occupied[fi] and not in_b:
            in_b = True
            b_s = fi
        elif occupied[fi] and in_b:
            in_b = False
            if fi - b_s >= 3:
                breathing_windows.append([round(b_s / float(fps), 4), round(fi / float(fps), 4)])
    if in_b and (total_f - b_s) >= 3:
        breathing_windows.append([round(b_s / float(fps), 4), round(total_f / float(fps), 4)])
    plan_dict["clean_breathing_windows"] = breathing_windows

    # SFX restraint & sonic mutex metrics
    sfx_sorted = sorted(sfx_cues, key=lambda c: float(c["at_s"]))
    if len(sfx_sorted) >= 2:
        min_sfx_gap_ms = min(
            (float(sfx_sorted[i + 1]["at_s"]) - float(sfx_sorted[i]["at_s"])) * 1000.0
            for i in range(len(sfx_sorted) - 1)
        )
    else:
        min_sfx_gap_ms = 9999.0

    forbidden_sfx_cnt = sum(
        1
        for c in sfx_sorted
        if c.get("event_kind") in ("bottom_whisper_caption", "same_angle_breath_cut")
        or c.get("category") not in ORGANIC_7_SFX_CATEGORIES
    )

    boxed_cnt = sum(1 for s in shots if bool(s.get("use_boxed_speaker_card")))
    pip_cnt = sum(1 for s in shots if bool(s.get("use_corner_pip")))
    neon_cnt = sum(1 for s in shots if bool(s.get("use_neon_body_stroke")))
    first_energy = float((shots[0].get("vfx") or {}).get("first_energy_at_s", 0.0167)) if shots else 0.0

    return {
        "shot_count": len(shots),
        "shot_dur_cv": round(shot_dur_cv, 4),
        "wave_sign_flip_ratio": round(wave_sign_flip_ratio, 4),
        "glide_screen_time_share": round(glide_share, 4),
        "zoom_out_count": zoom_out_cnt,
        "zoom_in_count": zoom_in_cnt,
        "zoom_out_to_in_ratio": round(zoom_ratio, 4),
        "asymmetric_reframe_count": asym_cnt,
        "state_counts": state_counts,
        "zdepth_behind_subject_count": zdepth_cnt,
        "zdepth_behind_subject_share": round(zdepth_dur / max(1e-6, dur_s), 4),
        "light_polarity_flip_count": light_flips,
        "distinct_kt_silhouettes": len(sil_freq),
        "max_kt_silhouette_share": round(max_sil_share, 4),
        "max_consecutive_same_silhouette": max_consec_sil,
        "all_caps_kicker_count": all_caps_cnt,
        "dangling_stopword_headline_count": dangling_cnt,
        "pill_badge_count": pill_cnt,
        "pill_badge_share": round(pill_share, 4),
        "clean_breathing_ratio": round(clean_breathing_ratio, 4),
        "sfx_cue_count": len(sfx_sorted),
        "sfx_cues_per_40s": round(len(sfx_sorted) * (40.0 / max(1e-6, dur_s)), 3),
        "min_sfx_gap_ms": round(min_sfx_gap_ms, 2),
        "whisper_or_breath_cut_sfx_count": forbidden_sfx_cnt,
        "boxed_speaker_card_count": boxed_cnt,
        "corner_pip_count": pip_cnt,
        "neon_body_stroke_count": neon_cnt,
        "overlapping_plate_text_collisions": collision_frames,
        "first_visual_energy_at_s": round(first_energy, 4),
    }


def _calibrate_clean_breathing_budget(
    plan_dict: dict[str, Any],
    *,
    target_min: float = 0.165,
    target_max: float = 0.255,
) -> None:
    """
    Adjust kinetic `.mov` tail hold durations (`dur_s`) in `typography_schedule` so clean zero-overlay
    breathing frames land strictly inside `[15%, 28%]` (`[0.165, 0.255]` nominal sweet spot) with
    zero collision against `ST03` 3D Studio Plates.
    """
    fps = int(plan_dict.get("fps") or 60)
    dur_s = float(plan_dict["duration_sec"])
    shots_by_id = {s["shot_id"]: s for s in plan_dict["shots"]}
    plates_3d = plan_dict["studio_plates_3d"]
    typo_sched = plan_dict["typography_schedule"]

    # First strictly clamp any typography clip away from ST03 full-canvas 3D plates (`0` overlap!)
    for tp in typo_sched:
        sh = shots_by_id.get(tp["shot_id"])
        if sh is not None:
            tp["at_s"] = max(float(sh["start_s"]), float(tp["at_s"]))
            max_end = float(sh["end_s"]) - (1.0 / fps)
            tp["dur_s"] = max(round(12.0 / fps, 6), min(float(tp["dur_s"]), max_end - float(tp["at_s"])))
        for pl in plates_3d:
            p0, p1 = float(pl["start_s"]), float(pl["end_s"])
            t0, t1 = float(tp["at_s"]), float(tp["at_s"]) + float(tp["dur_s"])
            if t0 < p0 < t1:
                tp["dur_s"] = max(round(10.0 / fps, 6), snap_frame_s(p0 - (1.0 / fps) - t0, fps))
            elif p0 <= t0 < p1:
                tp["at_s"] = snap_frame_s(p1 + (1.0 / fps), fps)

    for _ in range(12):
        m = compute_plan_metrics(plan_dict)
        cb = float(m["clean_breathing_ratio"])
        if target_min <= cb <= target_max:
            break
        if cb < target_min:
            # Need MORE clean breathing -> trim tail hold of longest non-finisher kinetic overlays
            deficit_s = (0.5 * (target_min + target_max) - cb) * dur_s
            adjustable = [
                tp for tp in typo_sched
                if tp["template"] != "kt16_shutter_polaroid_flash_finisher" and float(tp["dur_s"]) > 0.85
            ]
            if not adjustable:
                break
            per_clip = deficit_s / float(len(adjustable))
            for tp in adjustable:
                min_hold = max(0.70, (float(tp.get("accent_rel_s") or tp.get("main_rel_s") or 0.15)) + 0.32)
                new_d = max(min_hold, float(tp["dur_s"]) - max(0.08, per_clip))
                tp["dur_s"] = snap_frame_s(new_d, fps)
        else:
            # Need LESS empty gap (clean_breathing > target_max) -> extend tail holds up to shot boundary
            excess_s = (cb - 0.5 * (target_min + target_max)) * dur_s
            adjustable = []
            for tp in typo_sched:
                sh = shots_by_id.get(tp["shot_id"])
                if sh is not None:
                    room = (float(sh["end_s"]) - (2.0 / fps)) - (float(tp["at_s"]) + float(tp["dur_s"]))
                    if room > 0.08:
                        adjustable.append((tp, room))
            if not adjustable:
                break
            per_clip = excess_s / float(len(adjustable))
            for tp, room in adjustable:
                tp["dur_s"] = snap_frame_s(float(tp["dur_s"]) + min(room, max(0.08, per_clip)), fps)


    for tp in typo_sched:
        tp["at"] = tp["at_s"]
        tp["dur"] = tp["dur_s"]
        tp["layout_silhouette"] = tp["silhouette"]


_CATEGORY_TO_PROCEDURAL_SFX: dict[str, str] = {
    "archival_paper_slide": "archival_paper_slide",
    "mech_key_tactile_tick": "tactile_keycap_tap",
    "leica_shutter_click": "mechanical_slr_shutter",
    "muted_felt_thud": "muted_felt_thud",
    "crystal_glass_ping": "glass_harmonic_ping",
    "linen_cloth_brush": "soft_silk_swish",
    "soft_air_puff": "velvet_air_whoosh",
}


def _schedule_restrained_organic_sfx(
    shots: Sequence[dict[str, Any]],
    typo_sched: Sequence[dict[str, Any]],
    plates_3d: Sequence[dict[str, Any]],
    *,
    duration_sec: float,
    sonic_mutex_ms: float = 200.0,
    min_per_40s: float = 10.0,
    max_per_40s: float = 16.0,
) -> list[dict[str, Any]]:
    """
    Build a restrained, strictly causal 7-Category Organic SFX Cue List:
      - `10–16` events per `40s` (scaled proportionally to `duration_sec`)
      - `>= 200ms` sonic mutex between any two adjacent cues
      - `0` SFX on bottom whisper captions (`kt12` whisper) or same-angle breath cuts!
    """
    min_cues = max(3, int(math.ceil(min_per_40s * (duration_sec / 40.0))))
    max_cues = max(min_cues + 1, int(math.floor(max_per_40s * (duration_sec / 40.0))))
    target_cues = int(round(0.5 * (min_cues + max_cues)))
    mutex_s = max(0.200, sonic_mutex_ms / 1000.0)

    candidates: list[dict[str, Any]] = []

    # Priority 1: Canonical 6-State Visual Landmarks
    for sh in shots:
        st = sh["state"]
        s0 = float(sh["start_s"])
        sid = sh["shot_id"]
        if st == "ST01_HOOK_CLONE_STROBE":
            candidates.append(
                {
                    "priority": 100,
                    "at_s": round(s0 + 0.0167, 4),
                    "category": "leica_shutter_click",
                    "event_kind": "hook_clone_strobe_2f",
                    "shot_id": sid,
                    "state": st,
                    "gain_dbfs": -9.5,
                    "preserve_full_tail": True,
                }
            )
        elif st == "ST03_FULL_CANVAS_LIGHT_EXPLAINER":
            candidates.append(
                {
                    "priority": 95,
                    "at_s": round(s0 + 0.0333, 4),
                    "category": "archival_paper_slide",
                    "event_kind": "full_canvas_3d_plate_reveal",
                    "shot_id": sid,
                    "state": st,
                    "gain_dbfs": -10.5,
                    "preserve_full_tail": True,
                }
            )
            if sh.get("studio_plate_template") == "isometric_3d_prompt_browser" and float(sh["dur_s"]) >= 1.6:
                candidates.append(
                    {
                        "priority": 72,
                        "at_s": round(s0 + 0.62, 4),
                        "category": "mech_key_tactile_tick",
                        "event_kind": "prompt_browser_typewriter_burst",
                        "shot_id": sid,
                        "state": st,
                        "gain_dbfs": -11.5,
                        "preserve_full_tail": True,
                    }
                )
        elif st == "ST05_MOODY_MYTH_UNDERWATER_DROP":
            drop_fx = sh.get("audio_drop_fx") or {}
            vac_at = float(drop_fx.get("vacuum_start_s") or (s0 + 0.35 * float(sh["dur_s"])))
            drop_at = float(drop_fx.get("beat_drop_at_s") or (vac_at + 0.32))
            candidates.append(
                {
                    "priority": 92,
                    "at_s": round(vac_at, 4),
                    "category": "soft_air_puff",
                    "event_kind": "underwater_silence_vacuum_entry",
                    "shot_id": sid,
                    "state": st,
                    "gain_dbfs": -11.0,
                    "preserve_full_tail": True,
                }
            )
            candidates.append(
                {
                    "priority": 98,
                    "at_s": round(max(vac_at + mutex_s + 0.06, drop_at), 4),
                    "category": "muted_felt_thud",
                    "event_kind": "post_vacuum_laser_beat_drop",
                    "shot_id": sid,
                    "state": st,
                    "gain_dbfs": -8.5,
                    "preserve_full_tail": True,
                }
            )
        elif st == "ST06_SHUTTER_POLAROID_FINISHER":
            candidates.append(
                {
                    "priority": 99,
                    "at_s": round(s0 + 0.0667, 4),
                    "category": "leica_shutter_click",
                    "event_kind": "polaroid_xray_shutter_freeze",
                    "shot_id": sid,
                    "state": st,
                    "gain_dbfs": -8.8,
                    "preserve_full_tail": True,
                }
            )
        elif st == "ST04_LUMINANCE_BLEND_BROLL":
            candidates.append(
                {
                    "priority": 82,
                    "at_s": round(max(0.02, s0), 4),
                    "category": "linen_cloth_brush",
                    "event_kind": "bimodal_jcut_broll_entry",
                    "shot_id": sid,
                    "state": st,
                    "gain_dbfs": -11.2,
                    "preserve_full_tail": True,
                }
            )

    # Priority 2: Hero & Counterpoint Typography Syllable Locks (STRICTLY excluding `kt12` whisper!)
    kt_sfx_map = {
        "kt13_zdepth_giant_editorial_sandwich": ("muted_felt_thud", 90),
        "kt01_kiss_editorial_2line": ("crystal_glass_ping", 76),
        "kt02_feather_swash_overlap": ("soft_air_puff", 74),
        "kt03_per_word_nonlinear_bloom": ("crystal_glass_ping", 75),
        "kt04_ghost_to_focus_stack": ("soft_air_puff", 68),
        "kt05_wall_spatial_counterpoint": ("linen_cloth_brush", 78),
        "kt06_bridge_anchor_live_swap": ("archival_paper_slide", 70),
        "kt07_telescoping_char_rollout": ("mech_key_tactile_tick", 77),
        "kt08_mist_evaporation_reveal": ("soft_air_puff", 71),
        "kt10_cursor_bars_pillar_gate": ("mech_key_tactile_tick", 79),
        "kt11_cranial_svg_arc_or_tilt": ("crystal_glass_ping", 73),
    }
    for tp in typo_sched:
        tpl = tp["template"]
        if tpl == "kt12_whisper_or_directional_echo":
            # Strictly 0 SFX on bottom whisper captions!
            continue
        if tpl in kt_sfx_map:
            cat, prio = kt_sfx_map[tpl]
            trig_s = float(tp["at_s"]) + float(tp.get("main_rel_s") or 0.05)
            candidates.append(
                {
                    "priority": prio,
                    "at_s": round(min(duration_sec - 0.08, max(0.02, trig_s)), 4),
                    "category": cat,
                    "event_kind": f"syllable_kinetic_lock_{tpl[:4]}",
                    "shot_id": tp["shot_id"],
                    "state": tp["state"],
                    "gain_dbfs": -10.8,
                    "preserve_full_tail": True,
                }
            )

    # Priority 3: Asymmetric 1/3 Camera Reframe foley (if additional cues needed to reach min_cues)
    for sh in shots:
        cam = sh.get("camera") or {}
        if abs(float(cam.get("x_offset_px") or 0.0)) >= 95.0:
            candidates.append(
                {
                    "priority": 64,
                    "at_s": round(min(duration_sec - 0.12, float(sh["start_s"]) + 0.28), 4),
                    "category": "linen_cloth_brush",
                    "event_kind": "asymmetric_third_velvet_reframe",
                    "shot_id": sh["shot_id"],
                    "state": sh["state"],
                    "gain_dbfs": -12.0,
                    "preserve_full_tail": True,
                }
            )

    # Greedy selection by priority enforcing >= 200ms Sonic Mutex
    candidates.sort(key=lambda c: (-int(c["priority"]), float(c["at_s"])))
    selected: list[dict[str, Any]] = []
    for cand in candidates:
        if len(selected) >= target_cues:
            break
        t_c = float(cand["at_s"])
        if all(abs(t_c - float(s["at_s"])) >= mutex_s + 1e-6 for s in selected):
            selected.append(cand)

    # If still below min_cues on sparse timelines, add spaced step accents on plates/glides
    if len(selected) < min_cues:
        step_cats = ("crystal_glass_ping", "archival_paper_slide", "mech_key_tactile_tick", "soft_air_puff")
        for idx_s, sh in enumerate(shots):
            if len(selected) >= min_cues:
                break
            mid_t = round(float(sh["start_s"]) + 0.52 * float(sh["dur_s"]), 4)
            if 0.05 < mid_t < duration_sec - 0.10 and all(abs(mid_t - float(s["at_s"])) >= mutex_s + 1e-6 for s in selected):
                selected.append(
                    {
                        "priority": 50,
                        "at_s": mid_t,
                        "category": step_cats[idx_s % len(step_cats)],
                        "event_kind": "editorial_accent_lock",
                        "shot_id": sh["shot_id"],
                        "state": sh["state"],
                        "gain_dbfs": -11.8,
                        "preserve_full_tail": True,
                    }
                )

    selected = selected[:max_cues]
    selected.sort(key=lambda c: float(c["at_s"]))
    for i, c in enumerate(selected):
        c["cue_id"] = f"sfx_{i+1:02d}"
        c["at"] = c["at_s"]
        if c.get("event_kind") == "underwater_silence_vacuum_entry":
            c["sfx"] = "mute_vacuum_suck"
        else:
            c["sfx"] = _CATEGORY_TO_PROCEDURAL_SFX.get(c["category"], "archival_paper_slide")
    return selected


# ---------------------------------------------------------------------------
# Primary API 1B (`v8.1`): `plan_podcast_amber_orbit_edit` (`--style podcast_amber_orbit`)
# ---------------------------------------------------------------------------

def _split_podcast_lead_hero_vi(
    shot_words: Sequence[dict[str, Any]],
    shot_start_s: float,
    *,
    all_words: Sequence[dict[str, Any]] | None = None,
    shot_end_s: float | None = None,
) -> tuple[str, str, str, list[float]]:
    """Extract clean Vietnamese `(lead_text, hero_text_upper, body_text, word_rel_onsets)` from spoken words."""
    cl = extract_semantic_hero_phrase_vi(
        shot_words,
        shot_start_s,
        all_words=all_words,
        shot_end_s=shot_end_s,
        state="PO01_AMBER_DUAL_CAPTION",
    )
    raw_txt = nfc(cl.get("raw_transcript") or "").strip()
    lead = nfc(cl.get("lead_text") or "").strip()
    main = nfc(cl.get("main_text") or "").strip()
    acc = nfc(cl.get("accent_text") or "").strip()

    raw_toks = [w.strip(" ,.;:!?\"'()[]{}…—–-") for w in raw_txt.split() if w.strip(" ,.;:!?\"'()[]{}…—–-")]
    if not lead and len(raw_toks) >= 5:
        lead = " ".join(raw_toks[:4])
    if not main:
        main = " ".join(raw_toks[-3:]) if raw_toks else "ĐIỂM NHẤN STUDIO"
    hero = trim_dangling_vi_phrase(main, max_words=4) or main
    if len(hero.split()) < 2 and acc:
        hero = trim_dangling_vi_phrase(f"{hero} {acc}", max_words=4) or hero
    lead_clean = lead if lead else (trim_dangling_vi_phrase(" ".join(raw_toks[:3]), max_words=4) if raw_toks else "")
    body_clean = raw_txt if len(raw_toks) >= 4 else f"{lead_clean} {hero}".strip()
    onsets = [
        round(max(0.02, float(w["t0"]) - shot_start_s), 4)
        for w in shot_words[:12]
    ]
    return lead_clean, hero.upper(), body_clean, onsets


def plan_podcast_amber_orbit_edit(
    words_tl: Any,
    keep_spans: Sequence[dict[str, Any]] | None = None,
    rig_profile: dict[str, Any] | None = None,
    broll_clips: Sequence[Any] | None = None,
    *,
    duration_sec: float | None = None,
    seed: int = 8101,
    fps: int = 60,
    beats_override: Sequence[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    Plan a native `v8.1` Podcast Amber Orbit edit (`--style podcast_amber_orbit`) featuring all 6
    signature visual set-pieces (`kt17..kt22`), warm amber studio grade, live circular iris orbit
    morph, warm amber light-leak glow dissolve, 2-frame `#FFFFFF` flash cut, and `129 BPM` warm
    sub-bass `-14.2 LUFS` audio master with `14–16` causal organic SFX cues.
    """
    words = _parse_words_tl(words_tl)
    rig = _normalize_rig_profile(rig_profile)
    brolls = _normalize_broll_clips(broll_clips)

    if duration_sec is None:
        if keep_spans:
            duration_sec = float(keep_spans[-1].get("dst_out_s") or keep_spans[-1].get("src_out_s") or 45.0)
        elif words:
            duration_sec = max(12.0, float(words[-1]["t1"]) + 0.15)
        else:
            duration_sec = 45.18
    dur_s = max(8.0, snap_frame_s(float(duration_sec), fps))
    palette = copy.deepcopy(COLOR_WORLDS_V80["podcast_amber_orbit"])

    # Canonical 11-Beat Podcast Amber Orbit Arc (normalized to 45.18s reference cadence, scales cleanly to any duration!)
    canonical_arc: list[dict[str, Any]] = [
        {"t0_ref": 0.00, "t1_ref": 3.60, "state": "PO01_AMBER_DUAL_CAPTION", "template": "kt17_podcast_amber_dual_caption", "dock_prop": "avatar_pill_3"},
        {"t0_ref": 3.60, "t1_ref": 6.80, "state": "PO01_AMBER_DUAL_CAPTION", "template": "kt17_podcast_amber_dual_caption", "dock_prop": "corner_badge", "badge_label": "3x"},
        {"t0_ref": 6.80, "t1_ref": 10.60, "state": "PO02_CONCENTRIC_ORBIT_RADAR", "template": "kt18_podcast_concentric_orbit_radar", "nodes": ["Góc rộng", "Ánh sáng", "Khóa Logo", "60fps"]},
        {"t0_ref": 10.60, "t1_ref": 13.50, "state": "PO01_AMBER_DUAL_CAPTION", "template": "kt17_podcast_amber_dual_caption", "dock_prop": "ghost_question_marks"},
        {"t0_ref": 13.50, "t1_ref": 16.80, "state": "PO03_WHITE_CARD_ORANGE_BEHIND", "template": "kt19_white_card_behind_orange_title", "exit_transition": "warm_amber_light_leak"},
        {"t0_ref": 16.80, "t1_ref": 20.40, "state": "PO04_AR_FLOATING_ORANGE_NODES", "template": "kt20_ar_floating_orange_nodes", "node_labels": ["Kết cấu", "Ánh sáng", "Logo", "Camera"], "exit_transition": "white_flash_2f"},
        {"t0_ref": 20.40, "t1_ref": 23.80, "state": "PO05_WHITE_DUAL_CARD_RIBBON", "template": "kt21_white_dual_card_ribbon_swap"},
        {"t0_ref": 23.80, "t1_ref": 29.80, "state": "PO06_DARK_GLASS_HIGHLIGHT_BOX", "template": "kt22_dark_glass_highlight_box"},
        {"t0_ref": 29.80, "t1_ref": 36.20, "state": "PO01_AMBER_DUAL_CAPTION", "template": "kt17_podcast_amber_dual_caption", "dock_prop": "side_icons"},
        {"t0_ref": 36.20, "t1_ref": 39.80, "state": "PO06_DARK_GLASS_HIGHLIGHT_BOX", "template": "kt22_dark_glass_highlight_box"},
        {"t0_ref": 39.80, "t1_ref": 45.18, "state": "PO01_AMBER_DUAL_CAPTION", "template": "kt17_podcast_amber_dual_caption", "dock_prop": "corner_badge", "badge_label": "AI"},
    ]

    if beats_override and len(beats_override) >= 2:
        raw_spec = [dict(b) for b in beats_override]
    else:
        scale_t = dur_s / 45.18
        raw_spec = []
        for idx_c, item in enumerate(canonical_arc):
            s0 = snap_frame_s(item["t0_ref"] * scale_t, fps)
            s1 = dur_s if idx_c == len(canonical_arc) - 1 else snap_frame_s(item["t1_ref"] * scale_t, fps)
            raw_spec.append({**item, "start_s": s0, "end_s": max(s0 + 0.5, s1)})

    # Compute speaker chest-rail safe Y for `kt17` and `kt22` (strictly below lifted chin -> 0% face overlap!)
    chin_y = float(rig.get("chin_y") or 1145.0)
    # In podcast_amber_orbit we lift lower-framed speakers (`chin_y > 1180`) up by up to -110px at scale>=1.15
    lift_y_px = -min(115.0, max(0.0, chin_y - 1140.0))
    eff_chin_y = chin_y + lift_y_px
    chest_caption_y = round(max(1340.0, min(1520.0, eff_chin_y + 235.0)), 1)
    ar_caption_y = round(max(1220.0, min(1450.0, eff_chin_y + 215.0)), 1)

    shots: list[dict[str, Any]] = []
    typography_schedule: list[dict[str, Any]] = []
    sfx_cues: list[dict[str, Any]] = []
    light_leak_transitions: list[dict[str, Any]] = []
    white_flash_cuts: list[dict[str, Any]] = []

    for idx_s, spec in enumerate(raw_spec):
        s0 = snap_frame_s(float(spec.get("start_s", 0.0)), fps)
        s1 = snap_frame_s(min(dur_s, float(spec.get("end_s", dur_s))), fps)
        if idx_s == len(raw_spec) - 1:
            s1 = dur_s
        sdur = round(max(1.0 / fps, s1 - s0), 6)
        f0 = int(round(s0 * fps))
        f1 = max(f0 + 1, int(round(s1 * fps)))
        sid = f"sh_{idx_s + 1:02d}"
        st = str(spec.get("state") or "PO01_AMBER_DUAL_CAPTION")
        tpl = str(spec.get("template") or "kt17_podcast_amber_dual_caption")
        exit_tr = str(spec.get("exit_transition") or "")
        is_white = st in ("PO03_WHITE_CARD_ORANGE_BEHIND", "PO05_WHITE_DUAL_CARD_RIBBON")
        is_iris = st == "PO02_CONCENTRIC_ORBIT_RADAR"

        sw = _words_in_window(words, s0, s1)
        auto_lead, auto_hero, auto_body, auto_onsets = _split_podcast_lead_hero_vi(
            sw, s0, all_words=words, shot_end_s=s1
        )

        # Gentle podcast breathing camera (`scale >= 1.15` when lifting lower-framed speakers so bottom stays 100% flush!)
        base_sc = 1.16 if abs(lift_y_px) > 10.0 else 1.04
        if is_white or is_iris:
            cam_obj = {
                "preset": "podcast_locked_orbit" if is_iris else "podcast_white_polarity",
                "zoom_polarity": "neutral_parallax",
                "scale_start": 1.0,
                "scale_end": 1.0,
                "x_offset_px": 0.0,
                "y_offset_px": 0.0,
                "cubic_bezier": [0.22, 0.12, 0.28, 0.96],
            }
        else:
            is_zoom_in = (idx_s % 3 == 1)
            cam_obj = {
                "preset": "podcast_warm_breath_in" if is_zoom_in else "podcast_warm_settle_out",
                "zoom_polarity": "zoom_in" if is_zoom_in else "zoom_out",
                "scale_start": round(base_sc, 3) if is_zoom_in else round(base_sc + 0.05, 3),
                "scale_end": round(base_sc + 0.04, 3) if is_zoom_in else round(base_sc, 3),
                "transition_dur_s": round(min(sdur * 0.65, 0.72), 3),
                "x_offset_px": 0.0,
                "y_offset_px": round(lift_y_px, 1),
                "cubic_bezier": [0.16, 0.84, 0.24, 1.00],
            }

        sh_entry: dict[str, Any] = {
            "shot_index": idx_s,
            "shot_id": sid,
            "start_s": s0,
            "end_s": s1,
            "dur_s": sdur,
            "start_frame": f0,
            "end_frame": f1,
            "pacing_role": "velvet_glide",
            "state": st,
            "kt_template": tpl,
            "polarity": "light" if is_white else "dark",
            "speaker_present": not is_white,
            "canvas_bg_hex": "#FFFFFF" if is_white else "#050508",
            "grade": "podcast_amber_studio_v81",
            "spoken_text": " ".join(w["word"] for w in sw),
            "use_boxed_speaker_card": False,
            "use_corner_pip": False,
            "use_neon_body_stroke": False,
            "camera": cam_obj,
            "vfx": {
                "circular_iris_orbit": is_iris,
                "iris_cx": 540,
                "iris_cy": 860,
                "iris_r": 172,
                "enter_frames": 18,
                "exit_frames": 18,
                "exit_transition": exit_tr,
                "white_flash_2f_exit": (exit_tr == "white_flash_2f"),
                "warm_amber_light_leak_exit": (exit_tr == "warm_amber_light_leak"),
            },
        }
        shots.append(sh_entry)

        if exit_tr == "warm_amber_light_leak":
            light_leak_transitions.append({"shot_id": sid, "at_s": round(max(0.0, s1 - 0.14), 4), "dur_s": 0.35})
        if exit_tr == "white_flash_2f":
            white_flash_cuts.append({"shot_id": sid, "at_s": round(max(0.0, s1 - 2.0 / fps), 4), "frames": 2})

        # Support multi-caption sub-beats inside long PO01 segments (`sub_beats`) or single beat
        sub_beats = spec.get("sub_beats")
        if not sub_beats:
            sub_beats = [spec]

        for sb_i, sb in enumerate(sub_beats):
            sb_s0 = snap_frame_s(float(sb.get("start_s", s0)), fps)
            sb_s1 = snap_frame_s(min(s1, float(sb.get("end_s", s1))), fps)
            # Leave 2 frames cleanly for exit flash if `white_flash_2f`
            if exit_tr == "white_flash_2f" and sb_i == len(sub_beats) - 1:
                sb_s1 = max(sb_s0 + 0.3, snap_frame_s(sb_s1 - 2.0 / fps, fps))
            sb_dur = round(max(0.35, sb_s1 - sb_s0), 6)
            sb_tpl = str(sb.get("template") or tpl)
            kt_meta = KINETIC_22_CATALOG.get(sb_tpl, KINETIC_PODCAST_6_CATALOG["kt17_podcast_amber_dual_caption"])

            sb_lead = nfc(sb.get("lead_text")) if sb.get("lead_text") is not None else auto_lead
            sb_hero = nfc(sb.get("hero_text") or sb.get("main_text")) if (sb.get("hero_text") or sb.get("main_text")) else auto_hero
            sb_body = nfc(sb.get("body_text")) if sb.get("body_text") is not None else auto_body

            is_full_canvas = sb_tpl in (
                "kt18_podcast_concentric_orbit_radar",
                "kt19_white_card_behind_orange_title",
                "kt20_ar_floating_orange_nodes",
                "kt21_white_dual_card_ribbon_swap",
            )
            anchor_xy = [540.0, 960.0] if is_full_canvas else [540.0, chest_caption_y]

            tp_entry: dict[str, Any] = {
                "beat_id": f"po_{len(typography_schedule) + 1:02d}",
                "shot_id": sid,
                "state": st,
                "template": sb_tpl,
                "silhouette": kt_meta["silhouette"],
                "layout_silhouette": kt_meta["silhouette"],
                "entrance_style": kt_meta["entrance_style"],
                "render_format": "qtrle_mov_60fps",
                "at_s": sb_s0,
                "at": sb_s0,
                "dur_s": sb_dur,
                "dur": sb_dur,
                "z_plane": "front",
                "blend_mode": "normal",
                "font_size_px": 76 if sb_tpl == "kt17_podcast_amber_dual_caption" else 96,
                "anchor_xy": anchor_xy,
                "lead_text": sb_lead,
                "main_text": sb_hero,
                "hero_text": sb_hero,
                "accent_text": "",
                "body_text": sb_body,
                "dock_prop": str(sb.get("dock_prop") or ""),
                "badge_label": str(sb.get("badge_label") or ""),
                "nodes": list(sb.get("nodes") or spec.get("nodes") or []),
                "node_labels": list(sb.get("node_labels") or spec.get("node_labels") or []),
                "card_broll_hint": str(sb.get("card_broll_hint") or spec.get("card_broll_hint") or ""),
                "caption_y": float(sb.get("caption_y", ar_caption_y if sb_tpl == "kt20_ar_floating_orange_nodes" else 1230.0)),
                "syllable_onsets": auto_onsets,
                "lead_rel_s": 0.02,
                "main_rel_s": 0.14,
                "accent_rel_s": 0.34,
                "word_triggers": [],
                "has_pill_badge": False,
                "badge_text": "",
                "primary_hex": palette["primary_hex"],
                "body_hex": palette["text_on_dark"],
            }
            typography_schedule.append(tp_entry)

        # Schedule 14–16 crisp causal SFX cues locked to set-piece entrances & transitions
        if idx_s == 0:
            sfx_cues.append({"at_s": round(s0 + 0.12, 4), "sfx": "glass_harmonic_ping", "category": "crystal_glass_ping", "event_kind": "podcast_hook_avatar_pill", "shot_id": sid, "state": st})
        elif st == "PO02_CONCENTRIC_ORBIT_RADAR":
            sfx_cues.append({"at_s": round(s0 + 0.02, 4), "sfx": "velvet_air_whoosh", "category": "soft_air_puff", "event_kind": "circular_iris_enter", "shot_id": sid, "state": st})
            sfx_cues.append({"at_s": round(s0 + 0.38, 4), "sfx": "glass_harmonic_ping", "category": "crystal_glass_ping", "event_kind": "orbit_radar_nodes_lock", "shot_id": sid, "state": st})
            sfx_cues.append({"at_s": round(max(s0 + 0.9, s1 - 0.28), 4), "sfx": "soft_silk_swish", "category": "linen_cloth_brush", "event_kind": "circular_iris_expand_exit", "shot_id": sid, "state": st})
        elif st == "PO03_WHITE_CARD_ORANGE_BEHIND":
            sfx_cues.append({"at_s": round(s0 + 0.03, 4), "sfx": "archival_paper_slide", "category": "archival_paper_slide", "event_kind": "white_polarity_card_flip", "shot_id": sid, "state": st})
            sfx_cues.append({"at_s": round(max(s0 + 0.5, s1 - 0.16), 4), "sfx": "film_burn_sizzle", "category": "soft_air_puff", "event_kind": "warm_amber_light_leak_exit", "shot_id": sid, "state": st})
        elif st == "PO04_AR_FLOATING_ORANGE_NODES":
            sfx_cues.append({"at_s": round(s0 + 0.14, 4), "sfx": "ui_micro_tick", "category": "mech_key_tactile_tick", "event_kind": "ar_nodes_connect_web", "shot_id": sid, "state": st})
            sfx_cues.append({"at_s": round(max(s0 + 0.5, s1 - 0.05), 4), "sfx": "mechanical_slr_shutter", "category": "leica_shutter_click", "event_kind": "white_flash_2f_cut", "shot_id": sid, "state": st})
        elif st == "PO05_WHITE_DUAL_CARD_RIBBON":
            sfx_cues.append({"at_s": round(s0 + 0.04, 4), "sfx": "paper_crisp_unfold", "category": "archival_paper_slide", "event_kind": "dual_card_ribbon_sweep", "shot_id": sid, "state": st})
            sfx_cues.append({"at_s": round(s0 + 0.48, 4), "sfx": "tactile_keycap_tap", "category": "mech_key_tactile_tick", "event_kind": "sync_icon_spin_lock", "shot_id": sid, "state": st})
        elif st == "PO06_DARK_GLASS_HIGHLIGHT_BOX":
            sfx_cues.append({"at_s": round(s0 + 0.06, 4), "sfx": "muted_felt_thud", "category": "muted_felt_thud", "event_kind": "dark_glass_card_open", "shot_id": sid, "state": st})
            sfx_cues.append({"at_s": round(s0 + 0.34, 4), "sfx": "glass_harmonic_ping", "category": "crystal_glass_ping", "event_kind": "amber_title_sweep_highlight", "shot_id": sid, "state": st})
        else:
            # PO01 secondary beats (`corner_badge`, `ghost_question_marks`, `side_icons`, CTA)
            dk = str(spec.get("dock_prop") or "")
            sfx_pick = (
                "tactile_keycap_tap" if dk == "corner_badge"
                else ("soft_silk_swish" if dk == "ghost_question_marks" else "ui_micro_tick")
            )
            cat_pick = "mech_key_tactile_tick" if sfx_pick != "soft_silk_swish" else "linen_cloth_brush"
            sfx_cues.append({"at_s": round(s0 + 0.14, 4), "sfx": sfx_pick, "category": cat_pick, "event_kind": f"podcast_dock_{dk or 'caption'}", "shot_id": sid, "state": st})

    # Enforce >= 220ms sonic mutex and sort cleanly
    sfx_cues.sort(key=lambda c: float(c["at_s"]))
    dedup_sfx: list[dict[str, Any]] = []
    for c in sfx_cues:
        t_c = float(c["at_s"])
        if 0.02 <= t_c <= dur_s - 0.05 and all(abs(t_c - float(prev["at_s"])) >= 0.22 for prev in dedup_sfx):
            c["cue_id"] = f"sfx_{len(dedup_sfx) + 1:02d}"
            c["at"] = t_c
            c["gain_dbfs"] = -10.2
            c["preserve_full_tail"] = True
            dedup_sfx.append(c)

    plan: dict[str, Any] = {
        "version": VERSION,
        "style_preset": "podcast_amber_orbit",
        "color_world": "podcast_amber_orbit",
        "color_palette": palette,
        "seed": seed,
        "fps": fps,
        "duration_sec": dur_s,
        "rig_profile": rig,
        "anti_pattern_bans": {
            "use_boxed_speaker_card": False,
            "use_corner_pip": False,
            "use_neon_body_stroke": False,
            "forbid_all_caps_kicker": False,
            "forbid_whisper_sfx": True,
            "forbid_same_angle_breath_cut_sfx": True,
        },
        "shots": shots,
        "typography_schedule": typography_schedule,
        "studio_plates_3d": [],
        "clean_breathing_windows": [],
        "sfx_cues": dedup_sfx,
        "transitions": {
            "warm_amber_light_leaks": light_leak_transitions,
            "white_flash_2f_cuts": white_flash_cuts,
        },
        "audio_architecture": {
            "master_lufs": -14.2,
            "true_peak_dbtp": -1.2,
            "sample_rate_hz": 48000,
            "bgm_bpm": 129.0,
            "bgm_mood": "moody_minimal_pulse",
            "underwater_myth_drops": [],
            "bimodal_jcuts": [],
        },
        "metrics": {},
        "repair_history": [],
    }
    plan["metrics"] = compute_plan_metrics(plan)
    return plan


# ---------------------------------------------------------------------------
# Primary API 1: `plan_dviet_v80_autonomous_edit`
# ---------------------------------------------------------------------------

def plan_dviet_v80_autonomous_edit(
    words_tl: Any,
    keep_spans: Sequence[dict[str, Any]] | None = None,
    rig_profile: dict[str, Any] | None = None,
    broll_clips: Sequence[Any] | None = None,
    *,
    duration_sec: float | None = None,
    color_world: str = "emerald_cream_7707",
    style_preset: str = "dviet_signature",
    seed: int = 8001,
    fps: int = 60,
    beats_override: Sequence[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    Plan an autonomous `v8.1` 6-State `@__dviet` or `podcast_amber_orbit` edit:
      - When `style_preset == "podcast_amber_orbit"`, routes directly to `plan_podcast_amber_orbit_edit`
        (`kt17..kt22`, circular iris orbit, white polarity cards, warm amber light leak, 2f white flash, 129 BPM `-14.2 LUFS`).
      - Otherwise enforces all 19-video `@__dviet` empirical laws (`ST01..ST06`, `kt01..kt16`, `-14.0 LUFS`).
    """
    if str(style_preset or "").strip().lower() == "podcast_amber_orbit":
        return plan_podcast_amber_orbit_edit(
            words_tl,
            keep_spans=keep_spans,
            rig_profile=rig_profile,
            broll_clips=broll_clips,
            duration_sec=duration_sec,
            seed=seed,
            fps=fps,
            beats_override=beats_override,
        )
    rng = random.Random(seed)
    words = _parse_words_tl(words_tl)
    rig = _normalize_rig_profile(rig_profile)
    brolls = _normalize_broll_clips(broll_clips)

    if duration_sec is None:
        if keep_spans:
            duration_sec = float(keep_spans[-1].get("dst_out_s") or keep_spans[-1].get("src_out_s") or 40.0)
        elif words:
            duration_sec = max(12.0, float(words[-1]["t1"]) + 0.35)
        else:
            duration_sec = 40.0
    dur_s = max(6.0, snap_frame_s(float(duration_sec), fps))

    world_key = color_world if color_world in COLOR_WORLDS_V80 else "emerald_cream_7707"
    palette = copy.deepcopy(COLOR_WORLDS_V80[world_key])

    # 1. Build Wave-Pacing Shot Windows
    shots = _build_wave_pacing_shot_windows(dur_s, words, fps=fps, seed=seed)
    n_shots = len(shots)

    # Extract per-shot spoken words & semantic scores
    shot_clauses: list[dict[str, Any]] = []
    for sh in shots:
        sw = _words_in_window(words, float(sh["start_s"]), float(sh["end_s"]))
        cl = _extract_editorial_clauses_from_words(sw, float(sh["start_s"]))
        shot_clauses.append(cl)
        sh["spoken_text"] = cl["raw_transcript"]

    # 2. Assign Canonical 6 States (`ST01` .. `ST06`) across `shots`
    states: list[str] = [""] * n_shots
    states[0] = "ST01_HOOK_CLONE_STROBE"
    states[-1] = "ST06_SHUTTER_POLAROID_FINISHER"

    interior_indices = list(range(1, max(1, n_shots - 1)))
    glide_interiors = [i for i in interior_indices if shots[i]["pacing_role"] == "velvet_glide"]
    burst_interiors = [i for i in interior_indices if shots[i]["pacing_role"] == "fast_burst"]

    # Fast Montage Bursts map naturally to `ST04_LUMINANCE_BLEND_BROLL` (Bimodal J-Cut -360ms + kt14!)
    for bi in burst_interiors:
        states[bi] = "ST04_LUMINANCE_BLEND_BROLL"

    # Pick `ST05_MOODY_MYTH_UNDERWATER_DROP` on the strongest pain/myth interior Velvet Glide
    avail_glides = list(glide_interiors)
    if avail_glides:
        def _myth_score(idx_g: int) -> tuple[int, float]:
            txt_l = shot_clauses[idx_g]["raw_transcript"].lower()
            kw_hits = sum(1 for kw in _PAIN_MYTH_KEYWORDS if kw in txt_l)
            # Prefer 22%..62% narrative Act 2/3 zone
            mid_frac = 0.5 * (shots[idx_g]["start_s"] + shots[idx_g]["end_s"]) / dur_s
            pos_bonus = 1.0 - abs(mid_frac - 0.38)
            return (kw_hits, pos_bonus)

        myth_idx = max(avail_glides, key=_myth_score)
        states[myth_idx] = "ST05_MOODY_MYTH_UNDERWATER_DROP"
        avail_glides.remove(myth_idx)

    # Pick `1–2` `ST03_FULL_CANVAS_LIGHT_EXPLAINER` polarity flips per 40s (`0` speaker box!)
    target_light_flips = 2 if (dur_s >= 32.0 and len(avail_glides) >= 4) else (1 if avail_glides else 0)
    light_indices: list[int] = []
    for lf in range(target_light_flips):
        if not avail_glides:
            break
        # Space light flips cleanly apart so two ST03 plates are never adjacent
        non_adj = [idx_g for idx_g in avail_glides if all(abs(idx_g - prev_l) >= 2 for prev_l in light_indices)]
        pool = non_adj if non_adj else avail_glides

        def _explainer_score(idx_g: int) -> tuple[int, float]:
            txt_l = shot_clauses[idx_g]["raw_transcript"].lower()
            hits = sum(
                1
                for kw in (*_EXPLAINER_STEP_KEYWORDS, *_PROMPT_TECH_KEYWORDS, *_POLAROID_PROOF_KEYWORDS)
                if kw in txt_l
            )
            target_pos = 0.48 if lf == 0 else 0.78
            mid_frac = 0.5 * (shots[idx_g]["start_s"] + shots[idx_g]["end_s"]) / dur_s
            return (hits, -abs(mid_frac - target_pos))

        pick_l = max(pool, key=_explainer_score)
        states[pick_l] = "ST03_FULL_CANVAS_LIGHT_EXPLAINER"
        light_indices.append(pick_l)
        avail_glides.remove(pick_l)

    # Ensure ST04 exists even if there were 0 fast bursts (e.g. ultra-short clip)
    if "ST04_LUMINANCE_BLEND_BROLL" not in states and len(avail_glides) >= 2:
        st04_pick = avail_glides[len(avail_glides) // 2]
        states[st04_pick] = "ST04_LUMINANCE_BLEND_BROLL"
        avail_glides.remove(st04_pick)

    # Remaining interior Velvet Glides become `ST02_ZDEPTH_GIANT_BEHIND_HERO` (flagship A-roll + editorial glides!)
    for rem_i in interior_indices:
        if not states[rem_i]:
            states[rem_i] = "ST02_ZDEPTH_GIANT_BEHIND_HERO"

    # Re-run state-aware + J-cut clause-completed semantic phrase extraction (`extract_semantic_hero_phrase_vi`)
    for i_sc, sh_sc in enumerate(shots):
        sw_sc = _words_in_window(words, float(sh_sc["start_s"]), float(sh_sc["end_s"]))
        shot_clauses[i_sc] = extract_semantic_hero_phrase_vi(
            sw_sc,
            float(sh_sc["start_s"]),
            all_words=words,
            shot_end_s=float(sh_sc["end_s"]),
            state=states[i_sc],
        )
        sh_sc["spoken_text"] = shot_clauses[i_sc]["raw_transcript"]

    # 3. Assign Camera Physics (`Zoom-Out : Zoom-In >= 2.2 : 1` + `1/3` Asymmetric Reframe `±95..135px`)
    aroll_candidates = [i for i, st in enumerate(states) if st in ("ST02_ZDEPTH_GIANT_BEHIND_HERO", "ST05_MOODY_MYTH_UNDERWATER_DROP")]
    # Budget Zoom-Ins so Zoom-Out : Zoom-In >= 2.2 : 1 strictly!
    non_plate_count = sum(1 for st in states if st != "ST03_FULL_CANVAS_LIGHT_EXPLAINER")
    max_zoom_ins = max(1, int(math.floor(non_plate_count / 3.25)))  # guarantees (N - Z_in)/Z_in >= 2.25 >= 2.2!
    zoom_in_indices: set[int] = set()
    if aroll_candidates:
        step_zi = max(1, len(aroll_candidates) // max_zoom_ins)
        for zi_k in range(max_zoom_ins):
            cand_idx = aroll_candidates[min(len(aroll_candidates) - 1, zi_k * step_zi)]
            # Avoid back-to-back zoom-in
            if all(abs(cand_idx - prev_z) >= 2 for prev_z in zoom_in_indices):
                zoom_in_indices.add(cand_idx)
        if not zoom_in_indices:
            zoom_in_indices.add(aroll_candidates[0])

    reframe_sign = 1 if rig["face_cx"] <= 545.0 else -1
    for i, sh in enumerate(shots):
        st = states[i]
        sh["state"] = st
        # Strict v7.3 Anti-Pattern Bans on EVERY shot
        sh["use_boxed_speaker_card"] = False
        sh["use_corner_pip"] = False if style_preset == "dviet_signature" else False
        sh["use_neon_body_stroke"] = False

        if st == "ST03_FULL_CANVAS_LIGHT_EXPLAINER":
            sh["polarity"] = "light"
            sh["speaker_present"] = False
            sh["camera"] = {
                "preset": "3d_studio_parallax_glide",
                "zoom_polarity": "neutral_parallax",
                "scale_start": 1.04,
                "scale_end": 1.00,
                "x_offset_px": 0.0,
                "y_offset_px": 0.0,
                "cubic_bezier": [0.22, 0.12, 0.28, 0.96],
            }
        elif i in zoom_in_indices:
            sh["polarity"] = "dark"
            sh["speaker_present"] = True
            x_mag = round(rng.uniform(98.0, 132.0), 1)  # strictly inside ±95..135px!
            x_off = float(reframe_sign * x_mag)
            reframe_sign *= -1
            sh["camera"] = {
                "preset": "silky_asymmetric_reframe_zoom_in",
                "zoom_polarity": "zoom_in",
                "scale_start": 1.02,
                "scale_end": 1.24,
                "transition_dur_s": 0.58,
                "x_offset_px": x_off,
                "y_offset_px": -26.0,
                "wall_counterpoint_stage": "left_two_thirds" if x_off > 0 else "right_two_thirds",
                "cubic_bezier": [0.14, 0.90, 0.20, 1.00],
            }
        else:
            sh["polarity"] = "dark"
            sh["speaker_present"] = st != "ST04_LUMINANCE_BLEND_BROLL"
            preset_name = "post_cut_velvet_settle_out" if (i % 3 != 2) else "velvet_mid_shot_zoom_out"
            sh["camera"] = {
                "preset": preset_name,
                "zoom_polarity": "zoom_out",
                "scale_start": 1.18 if preset_name == "post_cut_velvet_settle_out" else 1.23,
                "scale_end": 1.02 if preset_name == "post_cut_velvet_settle_out" else 1.03,
                "transition_dur_s": 0.68 if preset_name == "post_cut_velvet_settle_out" else 0.72,
                "x_offset_px": 0.0,
                "y_offset_px": 0.0,
                "cubic_bezier": [0.13, 0.20, 0.35, 0.95] if preset_name == "post_cut_velvet_settle_out" else [0.34, 0.02, 0.16, 1.00],
            }

    # 4. Build State-Specific VFX, 3D Light Plates & Anti-Monotony `kt01..kt16` Schedule
    studio_plates_3d: list[dict[str, Any]] = []
    typography_schedule: list[dict[str, Any]] = []
    audio_drop_events: list[dict[str, Any]] = []
    jcut_bridges: list[dict[str, Any]] = []

    # Target flagship `kt13` Z-Depth behind-subject count (`2–3` per 40s, <= 30% max silhouette share!)
    st02_indices = [i for i, st in enumerate(states) if st == "ST02_ZDEPTH_GIANT_BEHIND_HERO"]
    estimated_typo_beats = max(6, n_shots - len(light_indices))
    max_per_sil = max(2, int(math.floor(estimated_typo_beats * 0.30)))
    target_kt13_count = min(len(st02_indices), max_per_sil, max(2, int(round(2.6 * (dur_s / 40.0)))))

    # Evenly distribute flagship `kt13` beats across non-adjacent `ST02` shots
    kt13_shot_set: set[int] = set()
    if st02_indices:
        stride_z = max(1, len(st02_indices) / float(max(1, target_kt13_count)))
        for zk in range(target_kt13_count):
            cand_s2 = st02_indices[min(len(st02_indices) - 1, int(round(zk * stride_z)))]
            if all(abs(cand_s2 - prev_k) >= 2 for prev_k in kt13_shot_set):
                kt13_shot_set.add(cand_s2)
        for cand_s2 in st02_indices:
            if len(kt13_shot_set) >= target_kt13_count:
                break
            if all(abs(cand_s2 - prev_k) >= 2 for prev_k in kt13_shot_set):
                kt13_shot_set.add(cand_s2)

    # Diverse rotation pool across `kt01..kt12` for non-kt13 ST02 glides & secondary beats
    secondary_kt_pool = [
        "kt05_wall_spatial_counterpoint",
        "kt02_feather_swash_overlap",
        "kt08_mist_evaporation_reveal",
        "kt01_kiss_editorial_2line",
        "kt06_bridge_anchor_live_swap",
        "kt11_cranial_svg_arc_or_tilt",
        "kt03_per_word_nonlinear_bloom",
        "kt12_whisper_or_directional_echo",
        "kt07_telescoping_char_rollout",
        "kt04_ghost_to_focus_stack",
        "kt10_cursor_bars_pillar_gate",
    ]
    blend_modes_cycle = ("difference", "exclusion", "overlay_guarded")
    sil_counts: dict[str, int] = {}
    prev_silhouette = ""
    light_flip_counter = 0
    broll_cursor = 0
    pills_used = 0
    max_pills = max(0, int(math.floor(estimated_typo_beats * 0.15)))  # strictly <= 15% pills!

    # Compute dynamic safe Y for `kt13` behind-subject (`Y in [340, 740]`) from `rig["hair_crown_y"]`
    zdepth_hero_y = round(max(340.0, min(740.0, rig["hair_crown_y"] - 85.0)), 1)
    cranial_upper_safe_y = round(max(210.0, min(680.0, rig["hair_crown_y"] - 140.0)), 1)

    for i, sh in enumerate(shots):
        st = sh["state"]
        cl = shot_clauses[i]
        s0, s1, sdur = float(sh["start_s"]), float(sh["end_s"]), float(sh["dur_s"])

        if st == "ST03_FULL_CANVAS_LIGHT_EXPLAINER":
            plate_tpl = _choose_light_plate_template(cl["raw_transcript"].lower(), light_flip_counter)
            bg_hex = palette["light_canvas_hex"] if (light_flip_counter % 2 == 0) else palette["light_canvas_alt_hex"]
            light_flip_counter += 1
            sh["canvas_bg_hex"] = bg_hex
            sh["studio_plate_template"] = plate_tpl
            sh["card_text_mutex"] = True
            sh["overlapping_text_collision"] = False
            sh["vfx"] = {"full_canvas_3d_plate": True, "speaker_box": False}
            studio_plates_3d.append(
                {
                    "plate_id": f"plate_{light_flip_counter:02d}",
                    "shot_id": sh["shot_id"],
                    "template": plate_tpl,
                    "start_s": s0,
                    "end_s": s1,
                    "dur_s": sdur,
                    "canvas_bg_hex": bg_hex,
                    "ink_hex": palette["text_on_light"],
                    "accent_hex": palette["primary_dark_ink"],
                    "headline_text": cl["main_text"],
                    "sub_text": cl["accent_text"] or cl["lead_text"],
                    "use_boxed_speaker_card": False,
                    "speaker_present": False,
                }
            )
            continue

        # Select `kt` template for this shot with strict anti-monotony guard
        if st == "ST01_HOOK_CLONE_STROBE":
            sh["vfx"] = {
                "rvm_white_clone_strobe_2f": True,
                "clone_strobe_frames": 2,
                "first_energy_at_s": 0.0167,
                "rvm_z2_foreground": True,
            }
            sh["grade"] = palette["grade_lut"]
            chosen_kt = "kt15_clone_wall_3d_strobe_hook"
        elif st == "ST05_MOODY_MYTH_UNDERWATER_DROP":
            vac_dur = 0.32
            vac_start = round(s0 + max(0.35, min(sdur - vac_dur - 0.45, 0.46 * sdur)), 4)
            drop_at = round(vac_start + vac_dur, 4)
            drop_fx = {
                "underwater_lpf_hz": 380.0,
                "lpf_start_s": s0,
                "vacuum_start_s": vac_start,
                "silence_vacuum_dur_s": vac_dur,
                "silence_vacuum_db": "-inf",
                "beat_drop_at_s": drop_at,
                "beat_drop_reentry": True,
            }
            sh["audio_drop_fx"] = drop_fx
            sh["optical_bridge"] = {
                "type": "edge_optical_film_burn",
                "duration_frames": 16,
                "intensity": 0.46,
                "plate_only": True,
            }
            sh["vfx"] = {"edge_optical_film_burn": True, "plate_only_halation": True}
            sh["grade"] = "kodak_2383_moody_contrast"
            audio_drop_events.append({"shot_id": sh["shot_id"], **drop_fx})
            chosen_kt = "kt09_strike_myth_laser_2phase"
        elif st == "ST06_SHUTTER_POLAROID_FINISHER":
            sh["vfx"] = {
                "xray_negative_invert_frames": 4,
                "polaroid_freeze_bg_hex": palette["polaroid_hex"],
                "polaroid_tilt_deg": -5.5,
                "transition": "leica_shutter_flash",
            }
            sh["grade"] = palette["grade_lut"]
            chosen_kt = "kt16_shutter_polaroid_flash_finisher"
        elif st == "ST04_LUMINANCE_BLEND_BROLL":
            b_src = brolls[broll_cursor % len(brolls)] if brolls else {"id": f"motion_canvas_{broll_cursor+1:02d}", "path": "living_motion_canvas"}
            broll_cursor += 1
            sh["broll_source"] = b_src
            sh["j_cut_offset_s"] = -0.360
            sh["vfx"] = {"bimodal_jcut_ms": -360.0, "luminance_blend_active": True}
            sh["grade"] = palette["grade_lut"]
            jcut_bridges.append({"shot_id": sh["shot_id"], "at_s": s0, "j_cut_offset_s": -0.360, "broll_id": b_src["id"]})
            if sil_counts.get("SIL_BLEND_INVERT", 0) < max_per_sil and prev_silhouette != "SIL_BLEND_INVERT":
                chosen_kt = "kt14_luminance_blend_invert_kinetic"
            else:
                chosen_kt = next(
                    t for t in secondary_kt_pool
                    if KINETIC_16_CATALOG[t]["silhouette"] != prev_silhouette
                    and sil_counts.get(KINETIC_16_CATALOG[t]["silhouette"], 0) < max_per_sil
                )
        else:
            # ST02_ZDEPTH_GIANT_BEHIND_HERO
            sh["grade"] = palette["grade_lut"]
            is_flagship_z = (
                i in kt13_shot_set
                and prev_silhouette != "SIL_ZDEPTH_GIANT"
                and sil_counts.get("SIL_ZDEPTH_GIANT", 0) < max_per_sil
            )
            if is_flagship_z:
                chosen_kt = "kt13_zdepth_giant_editorial_sandwich"
                sh["vfx"] = {
                    "rvm_z2_foreground": True,
                    "dy_flush_px": rig["dy_flush"],
                    "directional_optical_light_wrap": {"enabled": True, "radius_px": 18, "strength": 0.34},
                }
            else:
                sh["vfx"] = {
                    "rvm_z2_foreground": True,
                    "dy_flush_px": rig["dy_flush"],
                    "directional_optical_light_wrap": {"enabled": True, "radius_px": 14, "strength": 0.24},
                }
                # Prefer `kt05_wall_spatial_counterpoint` when shot has `1/3` Asymmetric Reframe!
                has_asym = abs(float((sh.get("camera") or {}).get("x_offset_px") or 0.0)) >= 95.0
                ordered_pool = (
                    ["kt05_wall_spatial_counterpoint"] + [t for t in secondary_kt_pool if t != "kt05_wall_spatial_counterpoint"]
                    if has_asym
                    else list(secondary_kt_pool)
                )
                chosen_kt = ordered_pool[0]
                for cand_t in ordered_pool:
                    c_sil = KINETIC_16_CATALOG[cand_t]["silhouette"]
                    if c_sil != prev_silhouette and sil_counts.get(c_sil, 0) < max_per_sil:
                        chosen_kt = cand_t
                        break

        kt_meta = KINETIC_16_CATALOG[chosen_kt]
        sil_name = kt_meta["silhouette"]
        sil_counts[sil_name] = sil_counts.get(sil_name, 0) + 1
        prev_silhouette = sil_name
        sh["kt_template"] = chosen_kt

        # Lock kinetic clip start & internal syllable triggers to actual spoken words inside `[s0, s1]`
        at_s = max(s0, snap_frame_s(min(s1 - 0.45, max(s0, float(cl["lead_onset_s"]) - (1.0 / fps))), fps))
        # Leave natural clean breathing room at the tail of long Velvet Glides (except ST06 finisher)
        if st == "ST06_SHUTTER_POLAROID_FINISHER":
            at_s = s0
            kt_dur = sdur
        elif sdur >= 3.20:
            kt_dur = snap_frame_s(min(sdur * 0.72, sdur - 0.95), fps)
        else:
            kt_dur = snap_frame_s(max(0.55, sdur - 0.18), fps)

        lead_rel = round(max(0.0, float(cl["lead_onset_s"]) - at_s), 4)
        main_rel = round(max(lead_rel, min(kt_dur * 0.55, float(cl["main_onset_s"]) - at_s)), 4)
        acc_rel = round(max(main_rel + 0.12, min(kt_dur * 0.78, float(cl["accent_onset_s"]) - at_s)), 4)

        has_pill = False
        badge_text = ""
        if kt_meta["supports_pill"] and pills_used < max_pills and st == "ST01_HOOK_CLONE_STROBE":
            has_pill = True
            badge_text = "60fps studio"
            pills_used += 1

        # Template-specific optical & spatial parameters
        z_plane = kt_meta["default_z_plane"]
        blend_mode = "normal"
        font_size_px = 96
        y_px = cranial_upper_safe_y
        x_px = 540.0

        if chosen_kt == "kt13_zdepth_giant_editorial_sandwich":
            z_plane = "behind_subject"
            font_size_px = int(rng.choice((164, 178, 192, 206)))  # strictly 156..212px!
            y_px = float(max(340.0, min(740.0, zdepth_hero_y + rng.choice((-24.0, 0.0, 28.0)))))
        elif chosen_kt == "kt14_luminance_blend_invert_kinetic":
            blend_mode = blend_modes_cycle[(broll_cursor - 1) % len(blend_modes_cycle)]
            font_size_px = 112
            y_px = 520.0
        elif chosen_kt == "kt05_wall_spatial_counterpoint":
            x_off_cam = float((sh.get("camera") or {}).get("x_offset_px") or 110.0)
            x_px = 310.0 if x_off_cam > 0 else 770.0
            y_px = max(280.0, min(620.0, rig["eye_y"] - 180.0))
            font_size_px = 68
        elif chosen_kt == "kt12_whisper_or_directional_echo":
            font_size_px = 38
            y_px = 1460.0
        elif chosen_kt == "kt16_shutter_polaroid_flash_finisher":
            font_size_px = 88
            y_px = 1320.0

        typo_entry: dict[str, Any] = {
            "beat_id": f"kt_{len(typography_schedule)+1:02d}",
            "shot_id": sh["shot_id"],
            "state": st,
            "template": chosen_kt,
            "silhouette": sil_name,
            "entrance_style": kt_meta["entrance_style"],
            "render_format": "prores4444_mov_60fps",
            "at_s": at_s,
            "dur_s": kt_dur,
            "z_plane": z_plane,
            "blend_mode": blend_mode,
            "font_size_px": font_size_px,
            "anchor_xy": [round(x_px, 1), round(y_px, 1)],
            "lead_text": sanitize_no_all_caps_kicker(cl["lead_text"]),
            "main_text": sanitize_no_all_caps_kicker(cl["main_text"]) or "điểm nhấn",
            "accent_text": sanitize_no_all_caps_kicker(cl["accent_text"]),
            "lead_rel_s": lead_rel,
            "main_rel_s": main_rel,
            "accent_rel_s": acc_rel,
            "word_triggers": cl["word_triggers"],
            "has_pill_badge": has_pill,
            "badge_text": badge_text,
            "primary_hex": palette["pain_hex"] if st == "ST05_MOODY_MYTH_UNDERWATER_DROP" else palette["primary_hex"],
            "body_hex": palette["text_on_dark"],
        }
        typography_schedule.append(typo_entry)

    plan: dict[str, Any] = {
        "version": VERSION,
        "style_preset": style_preset,
        "color_world": world_key,
        "color_palette": palette,
        "seed": seed,
        "fps": fps,
        "duration_sec": dur_s,
        "rig_profile": rig,
        "anti_pattern_bans": {
            "use_boxed_speaker_card": False,
            "use_corner_pip": False,
            "use_neon_body_stroke": False,
            "forbid_all_caps_kicker": True,
            "forbid_whisper_sfx": True,
            "forbid_same_angle_breath_cut_sfx": True,
        },
        "shots": shots,
        "typography_schedule": typography_schedule,
        "studio_plates_3d": studio_plates_3d,
        "clean_breathing_windows": [],
        "sfx_cues": [],
        "audio_architecture": {
            "master_lufs": -14.0,
            "true_peak_dbtp": -1.5,
            "sample_rate_hz": 48000,
            "underwater_myth_drops": audio_drop_events,
            "bimodal_jcuts": jcut_bridges,
        },
        "metrics": {},
        "repair_history": [],
    }

    # 5. Calibrate clean breathing ratio strictly into [15%, 28%] & schedule 7-Category Organic SFX
    _calibrate_clean_breathing_budget(plan, target_min=0.165, target_max=0.255)
    plan["sfx_cues"] = _schedule_restrained_organic_sfx(
        plan["shots"],
        plan["typography_schedule"],
        plan["studio_plates_3d"],
        duration_sec=dur_s,
    )
    plan["metrics"] = compute_plan_metrics(plan)
    return plan


# ---------------------------------------------------------------------------
# Primary API 2: Stage 6 Closed-Loop Auto-Repair (`apply_discriminator_auto_repair`)
# ---------------------------------------------------------------------------

def apply_discriminator_auto_repair(
    plan_dict: dict[str, Any],
    repair_patch: dict[str, Any],
) -> dict[str, Any]:
    """
    Stage 6 Closed-Loop Discriminator Auto-Repair (`1`-call surgical plan mutator):
      Supports tuning:
        - `merge_short_shots_below_s` / `merge_shot_pairs`: merge adjacent micro-shots & re-sync schedule
        - `min_zdepth_beats` / `target_zdepth_share`: promote/demote `ST02` `kt13` `behind_subject` beats
        - `color_world` / `max_polarity_flips`: switch chroma world or convert excess light plates back to `ST02`
        - `max_sfx_per_40s` / `min_sfx_per_40s` / `sonic_mutex_ms`: re-budget 7-category SFX cues
        - `target_clean_breathing_ratio`: re-calibrate zero-overlay breathing frames (`[0.15, 0.28]`)
        - `enforce_anti_v73_bans` / `max_pill_share`: scrub any boxed card, PiP, neon stroke, ALL CAPS kicker, or excess pills
    Returns a deep-copied repaired `plan_dict` with updated `metrics` and `repair_history`.
    """
    repaired = copy.deepcopy(plan_dict)
    fps = int(repaired.get("fps") or 60)
    dur_s = float(repaired.get("duration_sec") or 40.0)
    applied_ops: list[str] = []

    # 1. Enforce strict v7.3 bans & ALL CAPS kicker / pill caps
    if repair_patch.get("enforce_anti_v73_bans", True):
        for sh in repaired["shots"]:
            sh["use_boxed_speaker_card"] = False
            if repaired.get("style_preset", "dviet_signature") == "dviet_signature":
                sh["use_corner_pip"] = False
            sh["use_neon_body_stroke"] = False
            if sh.get("state") == "ST03_FULL_CANVAS_LIGHT_EXPLAINER":
                sh["speaker_present"] = False
        for tp in repaired["typography_schedule"]:
            tp["lead_text"] = sanitize_no_all_caps_kicker(tp.get("lead_text", ""))
        applied_ops.append("enforce_anti_v73_bans")

    if "max_pill_share" in repair_patch:
        cap_share = float(repair_patch["max_pill_share"])
        max_p = int(math.floor(len(repaired["typography_schedule"]) * cap_share))
        seen = 0
        for tp in repaired["typography_schedule"]:
            if tp.get("has_pill_badge"):
                if seen < max_p:
                    seen += 1
                else:
                    tp["has_pill_badge"] = False
                    tp["badge_text"] = ""
        applied_ops.append(f"max_pill_share<={cap_share:.2f}")

    # 2. Chroma world & Polarity flip adjustments
    if "color_world" in repair_patch and repair_patch["color_world"] in COLOR_WORLDS_V80:
        new_w = str(repair_patch["color_world"])
        pal = copy.deepcopy(COLOR_WORLDS_V80[new_w])
        repaired["color_world"] = new_w
        repaired["color_palette"] = pal
        for tp in repaired["typography_schedule"]:
            tp["primary_hex"] = pal["pain_hex"] if tp.get("state") == "ST05_MOODY_MYTH_UNDERWATER_DROP" else pal["primary_hex"]
            tp["body_hex"] = pal["text_on_dark"]
        for pl in repaired["studio_plates_3d"]:
            pl["canvas_bg_hex"] = pal["light_canvas_hex"]
            pl["accent_hex"] = pal["primary_dark_ink"]
            pl["ink_hex"] = pal["text_on_light"]
        applied_ops.append(f"color_world={new_w}")

    if "max_polarity_flips" in repair_patch:
        max_flips = max(0, int(repair_patch["max_polarity_flips"]))
        while len(repaired["studio_plates_3d"]) > max_flips:
            dropped_pl = repaired["studio_plates_3d"].pop()
            sid = dropped_pl["shot_id"]
            for sh in repaired["shots"]:
                if sh["shot_id"] == sid:
                    sh["state"] = "ST02_ZDEPTH_GIANT_BEHIND_HERO"
                    sh["polarity"] = "dark"
                    sh["speaker_present"] = True
                    sh["camera"]["zoom_polarity"] = "zoom_out"
                    sh["camera"]["preset"] = "post_cut_velvet_settle_out"
                    repaired["typography_schedule"].append(
                        {
                            "beat_id": f"kt_rep_{len(repaired['typography_schedule'])+1:02d}",
                            "shot_id": sid,
                            "state": "ST02_ZDEPTH_GIANT_BEHIND_HERO",
                            "template": "kt04_ghost_to_focus_stack",
                            "silhouette": "SIL_GHOST_STACK",
                            "entrance_style": "ghost_defocus_rack_14f",
                            "render_format": "prores4444_mov_60fps",
                            "at_s": float(sh["start_s"]),
                            "dur_s": round(max(0.6, float(sh["dur_s"]) * 0.72), 4),
                            "z_plane": "foreground_over_subject",
                            "blend_mode": "normal",
                            "font_size_px": 92,
                            "anchor_xy": [540.0, 320.0],
                            "lead_text": "",
                            "main_text": sanitize_no_all_caps_kicker(dropped_pl.get("headline_text", "điểm nhấn")),
                            "accent_text": "",
                            "lead_rel_s": 0.0,
                            "main_rel_s": 0.06,
                            "accent_rel_s": 0.24,
                            "word_triggers": [],
                            "has_pill_badge": False,
                            "badge_text": "",
                            "primary_hex": repaired["color_palette"]["primary_hex"],
                            "body_hex": repaired["color_palette"]["text_on_dark"],
                        }
                    )
        repaired["typography_schedule"].sort(key=lambda t: float(t["at_s"]))
        applied_ops.append(f"max_polarity_flips={max_flips}")

    # 3. Shot merges (`merge_short_shots_below_s` or explicit `merge_shot_pairs`)
    min_shot_s = float(repair_patch.get("merge_short_shots_below_s") or 0.0)
    if min_shot_s > 0.0 and len(repaired["shots"]) > 4:
        shots_list = repaired["shots"]
        idx = 1
        while idx < len(shots_list) - 1:
            if float(shots_list[idx]["dur_s"]) < min_shot_s:
                target_neighbor = idx + 1 if idx + 1 < len(shots_list) - 1 else idx - 1
                lo_i, hi_i = min(idx, target_neighbor), max(idx, target_neighbor)
                keep_sh = shots_list[lo_i]
                drop_sh = shots_list[hi_i]
                # Prefer keeping Velvet Glide state if merging a micro-burst into a glide
                if drop_sh.get("pacing_role") == "velvet_glide" and keep_sh.get("pacing_role") != "velvet_glide":
                    keep_sh["state"] = drop_sh["state"]
                    keep_sh["pacing_role"] = "velvet_glide"
                    keep_sh["polarity"] = drop_sh["polarity"]
                    keep_sh["camera"] = drop_sh["camera"]
                keep_sh["end_s"] = drop_sh["end_s"]
                keep_sh["end_frame"] = drop_sh["end_frame"]
                keep_sh["dur_s"] = round(float(keep_sh["end_s"]) - float(keep_sh["start_s"]), 6)
                dropped_id = drop_sh["shot_id"]
                shots_list.pop(hi_i)
                repaired["typography_schedule"] = [t for t in repaired["typography_schedule"] if t["shot_id"] != dropped_id]
                repaired["studio_plates_3d"] = [p for p in repaired["studio_plates_3d"] if p["shot_id"] != dropped_id]
            else:
                idx += 1
        for new_i, sh in enumerate(shots_list):
            sh["shot_index"] = new_i
        applied_ops.append(f"merge_short_shots_below_s={min_shot_s:.2f}")

    # 4. Z-Depth `behind_subject` share / count tuning
    if "min_zdepth_beats" in repair_patch or "target_zdepth_share" in repair_patch:
        cur_z_cnt = sum(1 for t in repaired["typography_schedule"] if t.get("z_plane") == "behind_subject")
        want_z_cnt = int(repair_patch.get("min_zdepth_beats") or cur_z_cnt)
        if "target_zdepth_share" in repair_patch:
            want_share = float(repair_patch["target_zdepth_share"])
            want_z_cnt = max(want_z_cnt, int(math.ceil(want_share * dur_s / 2.6)))
        rig_y = float((repaired.get("rig_profile") or {}).get("hair_crown_y") or 790.0)
        hero_y = max(340.0, min(740.0, rig_y - 85.0))

        for idx_t, tp in enumerate(repaired["typography_schedule"]):
            if cur_z_cnt >= want_z_cnt:
                break
            if tp.get("z_plane") != "behind_subject" and tp["state"] == "ST02_ZDEPTH_GIANT_BEHIND_HERO":
                prev_s = repaired["typography_schedule"][idx_t - 1]["silhouette"] if idx_t > 0 else ""
                next_s = repaired["typography_schedule"][idx_t + 1]["silhouette"] if idx_t + 1 < len(repaired["typography_schedule"]) else ""
                if "SIL_ZDEPTH_GIANT" not in (prev_s, next_s):
                    tp["template"] = "kt13_zdepth_giant_editorial_sandwich"
                    tp["silhouette"] = "SIL_ZDEPTH_GIANT"
                    tp["layout_silhouette"] = "SIL_ZDEPTH_GIANT"
                    tp["entrance_style"] = "player3_aircushion_zdepth_settle"
                    tp["z_plane"] = "behind_subject"
                    tp["font_size_px"] = 184
                    tp["anchor_xy"] = [540.0, round(hero_y, 1)]
                    cur_z_cnt += 1
        applied_ops.append(f"zdepth_behind_subject_count={cur_z_cnt}")

    # 5. Camera Zoom-Out : Zoom-In ratio repair
    if "min_zoom_out_to_in_ratio" in repair_patch:
        req_ratio = float(repair_patch["min_zoom_out_to_in_ratio"])
        while True:
            zo = [s for s in repaired["shots"] if (s.get("camera") or {}).get("zoom_polarity") == "zoom_out"]
            zi = [s for s in repaired["shots"] if (s.get("camera") or {}).get("zoom_polarity") == "zoom_in"]
            cur_r = (len(zo) / float(len(zi))) if zi else float(len(zo))
            if cur_r >= req_ratio or len(zi) <= 1:
                break
            flip_sh = zi[-1]
            flip_sh["camera"] = {
                "preset": "post_cut_velvet_settle_out",
                "zoom_polarity": "zoom_out",
                "scale_start": 1.18,
                "scale_end": 1.02,
                "transition_dur_s": 0.68,
                "x_offset_px": 0.0,
                "y_offset_px": 0.0,
                "cubic_bezier": [0.13, 0.20, 0.35, 0.95],
            }
        applied_ops.append(f"min_zoom_out_to_in_ratio>={req_ratio:.2f}")

    # 6. Clean Breathing Ratio & Restrained SFX Budget re-calibration
    cb_target = repair_patch.get("target_clean_breathing_ratio")
    if cb_target is not None:
        cbt = max(0.155, min(0.275, float(cb_target)))
        _calibrate_clean_breathing_budget(repaired, target_min=max(0.152, cbt - 0.015), target_max=min(0.278, cbt + 0.015))
        applied_ops.append(f"target_clean_breathing_ratio={cbt:.3f}")
    else:
        _calibrate_clean_breathing_budget(repaired, target_min=0.160, target_max=0.265)

    if any(k in repair_patch for k in ("max_sfx_per_40s", "min_sfx_per_40s", "sonic_mutex_ms", "merge_short_shots_below_s")):
        min_s40 = float(repair_patch.get("min_sfx_per_40s", 10.0))
        max_s40 = float(repair_patch.get("max_sfx_per_40s", 16.0))
        mutex_ms = float(repair_patch.get("sonic_mutex_ms", 200.0))
        repaired["sfx_cues"] = _schedule_restrained_organic_sfx(
            repaired["shots"],
            repaired["typography_schedule"],
            repaired["studio_plates_3d"],
            duration_sec=dur_s,
            sonic_mutex_ms=mutex_ms,
            min_per_40s=min_s40,
            max_per_40s=max_s40,
        )
        applied_ops.append(f"sfx_budget=[{min_s40:.1f},{max_s40:.1f}]/40s@{mutex_ms:.0f}ms")

    if repair_patch.get("sanitize_dangling_vi_headlines") or repair_patch.get("enforce_anti_v73_bans", True):
        for tp in repaired["typography_schedule"]:
            if tp.get("main_text"):
                tp["main_text"] = trim_dangling_vi_phrase(str(tp["main_text"]), max_words=4) or "điểm nhấn"
            if tp.get("accent_text"):
                tp["accent_text"] = trim_dangling_vi_phrase(str(tp["accent_text"]), max_words=4)
            if tp.get("lead_text"):
                tp["lead_text"] = trim_dangling_vi_phrase(str(tp["lead_text"]), max_words=3)
        for pl in repaired["studio_plates_3d"]:
            if pl.get("headline_text"):
                pl["headline_text"] = trim_dangling_vi_phrase(str(pl["headline_text"]), max_words=4) or "hệ thống chuẩn"
            if pl.get("sub_text"):
                pl["sub_text"] = trim_dangling_vi_phrase(str(pl["sub_text"]), max_words=4)
        if repair_patch.get("sanitize_dangling_vi_headlines"):
            applied_ops.append("sanitize_dangling_vi_headlines=True")

    repaired["metrics"] = compute_plan_metrics(repaired)
    repaired.setdefault("repair_history", []).append(
        {"applied_ops": applied_ops, "patch_keys": sorted(repair_patch.keys()), "post_metrics": copy.deepcopy(repaired["metrics"])}
    )
    return repaired


# ---------------------------------------------------------------------------
# Self-Test Suite (`--self-test`)
# ---------------------------------------------------------------------------

def _build_synthetic_40s_words_tl() -> list[list[Any]]:
    """Build a realistic 40.0s Vietnamese `@__dviet` creator script with hook, pain myth, 3 steps, and CTA."""
    script_clauses = [
        (0.08, 2.55, "Ở phía trên đây là video sản phẩm vừa làm cho khách hàng"),
        (2.85, 5.65, "và ở phía dưới là ba tấm ảnh chụp vội trên bàn làm việc"),
        (5.95, 9.60, "mình là Thành hiện đang làm đạo diễn hình ảnh tại studio"),
        (9.95, 13.80, "rất nhiều bạn sử dụng AI mắc bệnh giả trân bóng bẩy nhựa không thật"),
        (14.15, 17.90, "nhưng không phải do công cụ dở mà do sai kết cấu ánh sáng"),
        (18.25, 22.10, "đây là 3 bước khóa ảnh sản phẩm chân thật ngay lập tức"),
        (22.40, 26.80, "bước 1 giữ nguyên vật liệu gốc để chi tiết không biến dạng"),
        (27.10, 31.60, "bước 2 khóa nguồn sáng mềm tự nhiên giúp đổ bóng sâu hơn"),
        (31.90, 35.80, "bước 3 dùng mẫu câu prompt điều khiển chuyển động camera mượt"),
        (36.10, 39.75, "bạn hãy bình luận từ khóa prompt bên dưới để nhận trọn bộ nhé"),
    ]
    words_out: list[list[Any]] = []
    for t_start, t_end, text in script_clauses:
        toks = text.split()
        step = (t_end - t_start) / float(len(toks))
        for idx, tk in enumerate(toks):
            w0 = round(t_start + idx * step, 4)
            w1 = round(w0 + step * 0.88, 4)
            words_out.append([tk, w0, w1])
    return words_out


def _assert_all_v80_laws(plan: dict[str, Any], label: str) -> None:
    m = plan["metrics"]
    shots = plan["shots"]
    typo = plan["typography_schedule"]
    sfx = plan["sfx_cues"]

    # 1. Strict v7.3 Anti-Pattern Bans
    assert m["boxed_speaker_card_count"] == 0, f"[{label}] Boxed speaker card leaked!"
    assert m["corner_pip_count"] == 0, f"[{label}] Corner PiP leaked in dviet_signature!"
    assert m["neon_body_stroke_count"] == 0, f"[{label}] 360 neon body stroke leaked!"
    assert m["overlapping_plate_text_collisions"] == 0, f"[{label}] Plate-text collision: {m['overlapping_plate_text_collisions']}"

    # 2. Wave pacing & Camera Zoom laws
    assert m["shot_dur_cv"] >= 0.42, f"[{label}] shot_dur_cv={m['shot_dur_cv']} < 0.42"
    assert m["wave_sign_flip_ratio"] >= 0.40, f"[{label}] wave_sign_flip_ratio={m['wave_sign_flip_ratio']} < 0.40"
    assert m["glide_screen_time_share"] >= 0.82, f"[{label}] glide_screen_time_share={m['glide_screen_time_share']} < 0.82"
    assert m["zoom_out_to_in_ratio"] >= 2.2, f"[{label}] zoom_out_to_in_ratio={m['zoom_out_to_in_ratio']} < 2.2"
    assert m["asymmetric_reframe_count"] >= 1, f"[{label}] Missing 1/3 asymmetric reframe!"

    # Verify asymmetric reframe offset strictly inside ±95..135px
    for sh in shots:
        x_off = float((sh.get("camera") or {}).get("x_offset_px") or 0.0)
        if abs(x_off) > 0.1:
            assert 95.0 <= abs(x_off) <= 135.0, f"[{label}] x_offset_px={x_off} outside ±95..135px"

    # 3. Verify all 6 Canonical `@__dviet` States present & well-formed
    for st_req in CANONICAL_DVIET_STATES:
        assert m["state_counts"].get(st_req, 0) >= 1, f"[{label}] Missing canonical state {st_req}: {m['state_counts']}"

    assert shots[0]["state"] == "ST01_HOOK_CLONE_STROBE" and m["first_visual_energy_at_s"] <= 0.10
    assert shots[-1]["state"] == "ST06_SHUTTER_POLAROID_FINISHER" and 1.60 - 1e-3 <= shots[-1]["dur_s"] <= 2.40 + 1e-3
    assert m["zdepth_behind_subject_count"] >= 2, f"[{label}] Need >=2 ST02 zdepth behind_subject beats, got {m['zdepth_behind_subject_count']}"

    # Verify kt13 geometry (`156..212px`, `z_plane="behind_subject"`, `Y in [340, 740]`)
    for tp in typo:
        if tp["template"] == "kt13_zdepth_giant_editorial_sandwich":
            assert tp["z_plane"] == "behind_subject"
            assert 156 <= int(tp["font_size_px"]) <= 212
            assert 340.0 <= float(tp["anchor_xy"][1]) <= 740.0
        if tp["template"] == "kt14_luminance_blend_invert_kinetic":
            assert tp["blend_mode"] in ("difference", "exclusion", "overlay_guarded")

    # Verify ST05 Underwater LPF 380Hz -> 0.18..0.48s Silence Vacuum -> Beat-Drop + kt09
    st05_shots = [s for s in shots if s["state"] == "ST05_MOODY_MYTH_UNDERWATER_DROP"]
    assert st05_shots
    dfx = st05_shots[0]["audio_drop_fx"]
    assert dfx["underwater_lpf_hz"] == 380.0 and 0.18 <= dfx["silence_vacuum_dur_s"] <= 0.48 and dfx["beat_drop_reentry"] is True

    # 4. Anti-Monotony Typography & Clean Breathing (`15%..28%`)
    assert m["all_caps_kicker_count"] == 0
    assert m["pill_badge_share"] <= 0.15 + 1e-6
    assert m["distinct_kt_silhouettes"] >= 5
    assert m["max_consecutive_same_silhouette"] == 1
    assert 0.15 <= m["clean_breathing_ratio"] <= 0.28, f"[{label}] clean_breathing_ratio={m['clean_breathing_ratio']} outside [0.15, 0.28]"

    # 5. Restrained 7-Category Organic SFX (`10..16` / 40s, `>=200ms` mutex, `0` whisper/breath SFX)
    assert 10.0 - 1e-3 <= m["sfx_cues_per_40s"] <= 16.0 + 1e-3, f"[{label}] sfx_cues_per_40s={m['sfx_cues_per_40s']} outside [10, 16]"
    assert m["min_sfx_gap_ms"] >= 200.0, f"[{label}] Sonic mutex violated: min_sfx_gap_ms={m['min_sfx_gap_ms']}ms"
    assert m["whisper_or_breath_cut_sfx_count"] == 0
    for c in sfx:
        assert c["category"] in ORGANIC_7_SFX_CATEGORIES


def _run_self_test() -> int:
    print(f"[SELF-TEST] dviet_state_machine_planner v{VERSION} starting...")

    # 1. Test synthetic 40.0s timeline
    synth_words = _build_synthetic_40s_words_tl()
    rig = {
        "hair_crown_y": 768.0,
        "eye_y": 918.0,
        "chin_y": 1120.0,
        "face_cx": 524.0,
        "shoulder_w": 752.0,
        "torso_bot_y": 1902.0,
        "wall_luma": 88.5,
        "is_daylight": False,
        "dy_flush": 18.0,
    }
    brolls = [{"id": "broll_01", "path": "macro_bottle.mp4"}, {"id": "broll_02", "path": "studio_light.mp4"}]
    plan_40 = plan_dviet_v80_autonomous_edit(
        synth_words,
        keep_spans=None,
        rig_profile=rig,
        broll_clips=brolls,
        duration_sec=40.0,
        color_world="emerald_cream_7707",
        style_preset="dviet_signature",
        seed=8001,
    )
    _assert_all_v80_laws(plan_40, "synth_40s")
    m40 = plan_40["metrics"]
    print(
        f"[PASS] Synthetic 40s Plan: shots={m40['shot_count']}, cv={m40['shot_dur_cv']:.3f}, "
        f"flips={m40['wave_sign_flip_ratio']:.2f}, glide={m40['glide_screen_time_share']*100:.1f}%, "
        f"zoom_out:in={m40['zoom_out_to_in_ratio']:.2f}, zdepth={m40['zdepth_behind_subject_count']}, "
        f"silhouettes={m40['distinct_kt_silhouettes']}, breath={m40['clean_breathing_ratio']*100:.1f}%, sfx={m40['sfx_cue_count']}"
    )

    # 2. Test Stage 6 Closed-Loop `apply_discriminator_auto_repair`
    repaired = apply_discriminator_auto_repair(
        plan_40,
        {
            "color_world": "amber_obsidian_7706",
            "min_zdepth_beats": 3,
            "max_polarity_flips": 1,
            "max_sfx_per_40s": 13.0,
            "min_sfx_per_40s": 11.0,
            "target_clean_breathing_ratio": 0.22,
            "max_pill_share": 0.0,
        },
    )
    _assert_all_v80_laws(repaired, "repaired_40s")
    assert repaired["color_world"] == "amber_obsidian_7706"
    assert repaired["metrics"]["light_polarity_flip_count"] == 1
    assert repaired["metrics"]["zdepth_behind_subject_count"] >= 3
    assert repaired["metrics"]["pill_badge_count"] == 0
    assert 11 <= repaired["metrics"]["sfx_cue_count"] <= 13
    assert len(repaired["repair_history"]) == 1
    print(
        f"[PASS] Stage-6 Auto-Repair: world={repaired['color_world']}, "
        f"zdepth={repaired['metrics']['zdepth_behind_subject_count']}, "
        f"light_flips={repaired['metrics']['light_polarity_flip_count']}, "
        f"sfx={repaired['metrics']['sfx_cue_count']}, breath={repaired['metrics']['clean_breathing_ratio']*100:.1f}%"
    )

    # 3. Test real workspace `words_tl.json` if present (portable discovery relative to workspace root)
    ws_root = SKILL_ROOT.parents[2] if len(SKILL_ROOT.parents) >= 3 else SKILL_ROOT.parent
    real_wtl_cands = sorted(ws_root.glob("**/words_tl.json")) if ws_root.is_dir() else []
    if real_wtl_cands:
        real_words = _parse_words_tl(real_wtl_cands[0])
        real_dur = max(20.0, float(real_words[-1]["t1"]) + 0.35)
        plan_real = plan_dviet_v80_autonomous_edit(
            real_wtl_cands[0],
            keep_spans=None,
            rig_profile=rig,
            broll_clips=[],
            duration_sec=real_dur,
            color_world="emerald_cream_7707",
            style_preset="dviet_signature",
            seed=8002,
        )
        _assert_all_v80_laws(plan_real, "real_words_tl")
        mr = plan_real["metrics"]
        print(
            f"[PASS] Real words_tl.json ({real_dur:.2f}s): shots={mr['shot_count']}, cv={mr['shot_dur_cv']:.3f}, "
            f"glide={mr['glide_screen_time_share']*100:.1f}%, sfx/40s={mr['sfx_cues_per_40s']:.1f}, breath={mr['clean_breathing_ratio']*100:.1f}%"
        )

    print("[ALL PASS] dviet_state_machine_planner v8.0.0 self-test succeeded!")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="v11.0.0 6-State @__dviet Autonomous Edit Planner")
    parser.add_argument("--words-tl", type=str, default=None, help="Path to words_tl.json")
    parser.add_argument("--duration-sec", type=float, default=None, help="Target timeline duration in seconds")
    parser.add_argument("--color-world", type=str, default="emerald_cream_7707")
    parser.add_argument("--style-preset", type=str, default="dviet_signature")
    parser.add_argument("--seed", type=int, default=8001)
    parser.add_argument("--out", type=str, default=None, help="Output JSON plan path")
    parser.add_argument("--self-test", action="store_true", help="Run automated self-tests")
    args = parser.parse_args(argv)

    if args.self_test:
        return _run_self_test()
    if not args.words_tl:
        parser.error("--words-tl is required unless --self-test is passed.")

    plan = plan_dviet_v80_autonomous_edit(
        args.words_tl,
        None,
        None,
        None,
        duration_sec=args.duration_sec,
        color_world=args.color_world,
        style_preset=args.style_preset,
        seed=args.seed,
    )
    if args.out:
        out_p = Path(args.out).expanduser().resolve()
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"status": "ok", "metrics": plan["metrics"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
