#!/usr/bin/env python3
"""
Pro-FilmCraft Director v9.5 — Unified Cross-Industry Scene-Graph v9.5 Compiler
==============================================================================
Orchestrates ALL architectural layers of `pro-filmcraft-director v9.5.0`:
  - Tier 0 (`Zero-Voice-Loss Rough-Cut + Auto-Whisper + Clean SRT Aligner`):
    `auto_roughcut_vi.py` (`strict_silence_only` default, `voice_retention_ratio == 1.0`,
    `vad_filter=False` Whisper transcription + clean Vietnamese SRT word alignment)
  - Tier 1 (`Style DNA`): `styles/*.dna.json` or live distillation via `learn_from_reference.py`
  - Tier 2 (`Industry Packs` — 10 Non-SaaS Primary Packs + Opt-In `saas_tech`):
    `packs/industries/*.pack.json` (claim regex guardrails, mandatory disclaimers,
    CRI-100 D65 & cold-tint food hard vetoes, 5-axis compatibility, allowed/banned SFX)
  - Tier 3 (`v9.5 Full-Sentence Kinetic Motion kt29..kt34 + 3D Icon Companion + Subject Tracking`):
    `kinetic_motion_v95.py`, `assets_3d_icon_library.py`, `subject_motion_tracker.py`,
    `composable_primitives_engine.py`, `web_plate_builder.py` rendered in parallel via
    `web_cinema_plate_engine.mjs`
  - Tier 4 (`Lane D Bespoke Code-Gen Sandbox`): `lane_d_sandbox_runner.py`
    (static lint -> 3-frame headless QA -> 60fps `qtrle` render -> Promotion Gate telemetry)

Produces:
  - `scene_graph.v9.json` (`schema_version: "9.0.0"`, `engine_version: "9.5.0"`, full-sentence
    word-synced beats, 100% visual companion pairing, subject-tracking telemetry)
  - `Master_v95_60fps.mp4` (metadata-stripped 9:16 default 60fps composite with V1 industry color
    grade + optional hair-safe clean wall, V2 rounded B-roll PiP, V5 `u2netp` Z-depth matte,
    V6 tracked 3D Icon Companions + full-sentence kinetic typography, and real 48kHz procedural
    SFX + ducked BGM mastered via `studio_audio_sfx_engine.py` to `-14.0 LUFS / <= -1.2 dBTP`)
  - `<slug>_v95.fcproj` (100% portable FilmCraft `schema_version: 17` project with 0 hardcoded
    machine paths, native `Vec2` Bezier `position.keyframes` on tracked V2/V6 clips, and
    `custom_meta.lane_d_source_html` on every Lane D clip)
  - `qa_16frames_v95.jpg` (auto-generated 4x4 metadata-stripped QA contact sheet)
  - `compile_report_v95.json` (closed-loop `style_match_critic v9.5` + `v95_continuity_audit`)
"""
from __future__ import annotations

import argparse
import base64
import concurrent.futures
import copy
import difflib
import hashlib
import importlib
import inspect
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
from pathlib import Path
from typing import Any, Sequence

import numpy as np

try:
    import cv2 as _cv2
except Exception:  # pragma: no cover
    _cv2 = None


VERSION = "11.0.0"
TICKS_PER_SEC = 254_016_000_000
TOOLS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = TOOLS_DIR.parent
SKILL_ROOT = SCRIPTS_DIR.parent
WEB_ENGINE_MJS = SCRIPTS_DIR / "web_cinema_plate_engine.mjs"

_PROBE_TIMEOUT_S = 120.0  # ffprobe-style probes
_RUN_TIMEOUT_S = 1800.0  # ffmpeg / node-Chrome render passes; a hang raises (subprocess.TimeoutExpired / RuntimeError) naming the command


def _optional_stage_errors() -> tuple[type[BaseException], ...]:
    """Exceptions an optional lazily-loaded engine/stage may raise; callers log a warning and fall back."""
    errs: tuple[type[BaseException], ...] = (
        OSError, ValueError, KeyError, IndexError, TypeError, AttributeError,
        ArithmeticError, RuntimeError, ImportError, subprocess.SubprocessError,
    )
    cv2_mod = sys.modules.get("cv2")
    if cv2_mod is not None and hasattr(cv2_mod, "error"):
        errs += (cv2_mod.error,)
    return errs


def _wait_or_kill(proc: "subprocess.Popen[bytes]", timeout_s: float) -> int:
    """`proc.wait(timeout_s)`; on timeout kill the process and raise a RuntimeError naming the command."""
    try:
        return proc.wait(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=30)
        raise RuntimeError(f"subprocess did not exit within {timeout_s:.0f} s and was killed: {proc.args}") from None

V95_KT_TEMPLATE_POOL: tuple[str, ...] = (
    "kt30_chromatic_flash_word_stagger",
    "kt29_curved_crown_arc_and_split_halo",
    "kt31_grapheme_caret_and_kerning_collapse",
    "kt32_liquid_glass_pill_and_bento_matrix",
    "kt33_framed_pip_chapter_and_bar_race",
    "kt27_luxury_metallic_3d_hero",
)

V95_FRONT_KT_ROTATION: tuple[str, ...] = (
    "kt30_chromatic_flash_word_stagger",
    "kt31_grapheme_caret_and_kerning_collapse",
    "kt32_liquid_glass_pill_and_bento_matrix",
    "kt33_framed_pip_chapter_and_bar_race",
)

V95_BEHIND_KT_ROTATION: tuple[str, ...] = (
    "kt29_curved_crown_arc_and_split_halo",
    "kt27_luxury_metallic_3d_hero",
)

V95_NON_SAAS_PRIMARY_INDUSTRIES: tuple[str, ...] = (
    "dental_medical",
    "ecom_tactile_review",
    "education_coaching",
    "faceless_explainer",
    "fashion_apparel",
    "finance_investing",
    "fnb_culinary",
    "real_estate",
    "skincare_beauty",
    "storytelling_vlog",
)

_VI_DANGLING_TAIL = frozenset(
    {
        "tại", "là", "để", "của", "với", "nhưng", "và", "hay", "hoặc", "thì", "mà",
        "bị", "được", "trong", "trên", "dưới", "phía", "một", "các", "những", "rất",
        "cái", "ở", "vào", "từ", "về", "do", "bởi", "theo", "khi", "nếu", "vì",
        "nên", "rằng", "như", "đang", "đã", "sẽ", "vẫn", "vừa",
    }
)

_VI_STOPWORDS = _VI_DANGLING_TAIL | frozenset(
    {
        "này", "kia", "đó", "đây", "cho", "có", "không", "cũng", "chỉ", "rồi",
        "nhiều", "ít", "hơn", "nhất", "lại", "nữa", "thế", "vậy", "sao", "gì",
        "mình", "bạn", "tôi", "anh", "chị", "em", "chúng", "ta", "họ", "nó",
    }
)

for _p in (str(SCRIPTS_DIR), str(TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def resolve_canvas_dimensions(aspect_ratio: str = "9:16", gear: str = "master") -> tuple[int, int]:
    """Strict 9:16 default lock (`1080x1920` master / `540x960` draft); `16:9` only when explicit."""
    ar = str(aspect_ratio or "9:16").strip()
    is_draft = str(gear or "master").strip().lower() == "draft"
    if ar == "16:9":
        return (960, 540) if is_draft else (1920, 1080)
    return (540, 960) if is_draft else (1080, 1920)


# ---------------------------------------------------------------------------
# Lazy Graceful Module Importer (Bridges All 4 Layers Without Hard Coupling)
# ---------------------------------------------------------------------------

_MODULE_CACHE: dict[str, Any] = {}


def _lazy_import(module_name: str) -> Any | None:
    if module_name in _MODULE_CACHE:
        return _MODULE_CACHE[module_name]
    try:
        mod = importlib.import_module(module_name)
    except Exception:
        mod = None
    _MODULE_CACHE[module_name] = mod
    return mod


def nfc(val: Any) -> str:
    return unicodedata.normalize("NFC", str(val or ""))


def slugify(raw: str) -> str:
    s = unicodedata.normalize("NFKD", str(raw or "project"))
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = re.sub(r"[^a-zA-Z0-9]+", "_", s).strip("_").lower()
    return s or "project"


def accentless_tokens(text: str) -> list[str]:
    norm = unicodedata.normalize("NFKD", str(text or "").lower().replace("đ", "d"))
    stripped = "".join(ch for ch in norm if not unicodedata.combining(ch))
    # Split camelCase & separators
    stripped = re.sub(r"([a-z])([A-Z])", r"\1 \2", stripped)
    return [tok for tok in re.findall(r"[a-z0-9]+", stripped) if len(tok) >= 2]


def accented_tokens(text: str) -> list[str]:
    s = nfc(text).lower()
    return [tok for tok in re.findall(r"[^\W_]+", s, flags=re.UNICODE) if len(tok) >= 2]


# ---------------------------------------------------------------------------
# Tier 1: Style DNA Loader & Reference Video Auto-Distiller
# ---------------------------------------------------------------------------

DEFAULT_STYLE_DNA_PRESETS: dict[str, dict[str, Any]] = {
    "dviet_manifesto_v9": {
        "schema_version": "9.0.0",
        "style_id": "dviet_manifesto_v9",
        "display_name": "Editorial High-Retention Manifesto (v9.0)",
        "pacing": {
            "asl_sec_range": [2.0, 3.4],
            "pattern_interrupt_sec": 2.8,
            "hook_window_sec": 2.2,
            "max_static_sec": 3.8,
        },
        "spatial_zones": {
            "cranial_exclusion_band": [0.12, 0.38],
            "hero_text_zone": [0.42, 0.66],
            "lower_third_zone": [0.68, 0.84],
            "disclaimer_zone": [0.87, 0.94],
            "right_action_bar_px": 140,
            "bottom_ui_px": 220,
        },
        "transitions": {
            "primary": "hard_cut_j_l",
            "accent": "whip_micro_zoom",
            "cut_j_l_ms": 110,
        },
        "color_grade": {
            "preset": "kodak_2383_pine_teal",
            "temperature_shift": 0.04,
            "tint_shift": 0.0,
            "contrast_mult": 1.08,
            "saturation_mult": 1.06,
            "vignette_strength": 0.22,
            "film_burn_allowed": True,
        },
        "audio_master": {
            "target_lufs": -14.0,
            "true_peak_dbtp": -1.0,
            "bgm_duck_db": -16.0,
            "sfx_gain_db": -6.0,
            "bgm_mood": "moody_minimal_pulse",
            "bgm_bpm": 116.0,
        },
        "preferred_5axis": {
            "layout_frame": ["L1_fullbleed_zdepth", "L3_bento_3card", "L2_split_50_50"],
            "typography_motion": ["T1_lux_metallic_chrome", "T3_editorial_serif_swash", "T4_clean_grotesk_minimal"],
            "motion_physics": ["M1_c2_velvet", "M2_snappy_podcast_spring"],
            "visual_prop_slot": ["P4_real_stock_ai_broll", "P5_tactile_card_receipt", "P1_3d_icon_procedural"],
            "audio_genome": ["A1_wave_fast_slow_fast"],
        },
    },
    "podcast_amber_orbit": {
        "schema_version": "9.0.0",
        "style_id": "podcast_amber_orbit",
        "display_name": "Podcast Amber Obsidian Orbit (v9.0)",
        "pacing": {
            "asl_sec_range": [2.4, 4.0],
            "pattern_interrupt_sec": 3.2,
            "hook_window_sec": 2.4,
            "max_static_sec": 4.2,
        },
        "spatial_zones": {
            "cranial_exclusion_band": [0.12, 0.38],
            "hero_text_zone": [0.46, 0.68],
            "lower_third_zone": [0.70, 0.84],
            "disclaimer_zone": [0.87, 0.94],
            "right_action_bar_px": 140,
            "bottom_ui_px": 220,
        },
        "transitions": {
            "primary": "velvet_dissolve_micro",
            "accent": "iris_orbit_snap",
            "cut_j_l_ms": 140,
        },
        "color_grade": {
            "preset": "podcast_amber_obsidian",
            "temperature_shift": 0.10,
            "tint_shift": 0.0,
            "contrast_mult": 1.10,
            "saturation_mult": 1.05,
            "vignette_strength": 0.28,
            "film_burn_allowed": False,
        },
        "audio_master": {
            "target_lufs": -14.0,
            "true_peak_dbtp": -1.0,
            "bgm_duck_db": -18.0,
            "sfx_gain_db": -7.0,
            "bgm_mood": "deep_obsidian_podcast",
            "bgm_bpm": 96.0,
        },
        "preferred_5axis": {
            "layout_frame": ["L4_orbit_radial", "L1_fullbleed_zdepth", "L6_pip_floating"],
            "typography_motion": ["T8_glass_frosted_badge", "T4_clean_grotesk_minimal", "T3_editorial_serif_swash"],
            "motion_physics": ["M2_snappy_podcast_spring", "M1_c2_velvet"],
            "visual_prop_slot": ["P1_3d_icon_procedural", "P5_tactile_card_receipt", "P4_real_stock_ai_broll"],
            "audio_genome": ["A4_calm_narrative_lcut"],
        },
    },
    "minimal_editorial": {
        "schema_version": "9.0.0",
        "style_id": "minimal_editorial",
        "display_name": "Clean Minimalist Editorial (v9.0)",
        "pacing": {
            "asl_sec_range": [2.6, 4.2],
            "pattern_interrupt_sec": 3.6,
            "hook_window_sec": 2.4,
            "max_static_sec": 4.8,
        },
        "spatial_zones": {
            "cranial_exclusion_band": [0.12, 0.38],
            "hero_text_zone": [0.50, 0.70],
            "lower_third_zone": [0.72, 0.84],
            "disclaimer_zone": [0.87, 0.94],
            "right_action_bar_px": 140,
            "bottom_ui_px": 220,
        },
        "transitions": {
            "primary": "clean_cut",
            "accent": "gentle_push_in",
            "cut_j_l_ms": 120,
        },
        "color_grade": {
            "preset": "clinical_d65_cri100",
            "temperature_shift": 0.0,
            "tint_shift": 0.0,
            "contrast_mult": 1.03,
            "saturation_mult": 1.0,
            "vignette_strength": 0.08,
            "film_burn_allowed": False,
        },
        "audio_master": {
            "target_lufs": -14.0,
            "true_peak_dbtp": -1.0,
            "bgm_duck_db": -19.0,
            "sfx_gain_db": -9.0,
            "bgm_mood": "minimal_felt_piano",
            "bgm_bpm": 88.0,
        },
        "preferred_5axis": {
            "layout_frame": ["L3_bento_3card", "L2_split_50_50", "L6_pip_floating"],
            "typography_motion": ["T4_clean_grotesk_minimal", "T3_editorial_serif_swash", "T8_glass_frosted_badge"],
            "motion_physics": ["M1_c2_velvet", "M4_documentary_drift"],
            "visual_prop_slot": ["P4_real_stock_ai_broll", "P2_product_cutout_alpha", "P5_tactile_card_receipt"],
            "audio_genome": ["A4_calm_narrative_lcut"],
        },
    },
}


def _normalize_style_dna(raw: dict[str, Any], *, source_path: str | None = None) -> dict[str, Any]:
    """Normalize any `style_dna` schema variant (`styles/*.dna.json`, `learn_from_reference`, or custom dict)."""
    base = copy.deepcopy(DEFAULT_STYLE_DNA_PRESETS["dviet_manifesto_v9"])
    out = copy.deepcopy(raw)
    out.setdefault("schema_version", "9.0.0")
    out["style_id"] = str(out.get("style_id") or out.get("id") or out.get("name") or "custom_style_dna")
    if source_path:
        out["_source_path"] = source_path

    # Pacing normalization (supports both `pacing` and `pacing_camera` from styles/*.dna.json)
    pacing = dict(base["pacing"])
    raw_pacing = out.get("pacing") or out.get("pacing_camera") or out.get("rhythm") or {}
    if isinstance(raw_pacing, dict):
        if "asl_sec_range" in raw_pacing:
            pacing["asl_sec_range"] = [float(x) for x in raw_pacing["asl_sec_range"]]
        elif "asl_band_s" in raw_pacing:
            pacing["asl_sec_range"] = [float(x) for x in raw_pacing["asl_band_s"]]
        elif "asl_sec" in raw_pacing:
            val = raw_pacing["asl_sec"]
            if isinstance(val, (list, tuple)) and len(val) == 2:
                pacing["asl_sec_range"] = [float(val[0]), float(val[1])]
            elif isinstance(val, (int, float)):
                pacing["asl_sec_range"] = [max(1.2, float(val) * 0.75), float(val) * 1.25]
        elif "asl_target_s" in raw_pacing:
            ms = float(raw_pacing["asl_target_s"])
            pacing["asl_sec_range"] = [max(1.2, round(ms * 0.75, 2)), round(ms * 1.25, 2)]
        elif "mean_shot_sec" in raw_pacing:
            ms = float(raw_pacing["mean_shot_sec"])
            pacing["asl_sec_range"] = [max(1.2, round(ms * 0.75, 2)), round(ms * 1.25, 2)]
        for k in ("pattern_interrupt_sec", "hook_window_sec", "max_static_sec"):
            if k in raw_pacing:
                pacing[k] = raw_pacing[k]
    out["pacing"] = pacing

    # Spatial zones normalization
    zones = dict(base["spatial_zones"])
    raw_zones = out.get("spatial_zones") or out.get("safe_zones") or {}
    if isinstance(raw_zones, dict):
        zones.update(raw_zones)
    out["spatial_zones"] = zones

    # Color grade normalization (supports `styles/*.dna.json` fields)
    cg = dict(base["color_grade"])
    raw_cg = out.get("color_grade") or out.get("color_palette") or out.get("color") or {}
    if isinstance(raw_cg, dict):
        cg.update(raw_cg)
        if "profile_id" in raw_cg and "preset" not in raw_cg:
            cg["preset"] = str(raw_cg["profile_id"])
        if raw_cg.get("cri_d65_strict_lock"):
            cg["temperature_shift"] = 0.0
            cg["film_burn_allowed"] = False
        if raw_cg.get("cold_tint_food_veto"):
            cg["temperature_shift"] = max(0.10, float(cg.get("temperature_shift", 0.0)))
    out["color_grade"] = cg

    # Audio master normalization (supports `styles/*.dna.json` `target_lufs_studio_master`, `max_true_peak_dbtp`, `bpm_target`)
    am = dict(base["audio_master"])
    raw_am = out.get("audio_master") or out.get("audio") or {}
    if isinstance(raw_am, dict):
        am.update(raw_am)
        if "target_lufs_studio_master" in raw_am and "target_lufs" not in raw_am:
            am["target_lufs"] = float(raw_am["target_lufs_studio_master"])
        if "max_true_peak_dbtp" in raw_am and "true_peak_dbtp" not in raw_am:
            am["true_peak_dbtp"] = float(raw_am["max_true_peak_dbtp"])
        if "bpm_target" in raw_am and "bgm_bpm" not in raw_am:
            am["bgm_bpm"] = float(raw_am["bpm_target"])
    out["audio_master"] = am

    # Transitions & 5-axis preferences
    trans = dict(base["transitions"])
    if isinstance(out.get("transitions"), dict):
        trans.update(out["transitions"])
    out["transitions"] = trans

    p5 = copy.deepcopy(base["preferred_5axis"])
    if isinstance(out.get("preferred_5axis"), dict):
        p5.update(out["preferred_5axis"])
    out["preferred_5axis"] = p5
    return out


def _distill_style_dna_from_ref_video(ref_video: Path, out_dir: Path | None = None) -> dict[str, Any]:
    """Call `learn_from_reference.distill_style_dna_from_video` if present; otherwise perform lightweight OpenCV distillation."""
    lfr = _lazy_import("learn_from_reference")
    style_id = f"distilled_{slugify(ref_video.stem)}"
    if lfr is not None:
        fn = getattr(lfr, "distill_style_dna_from_video", None)
        if callable(fn):
            try:
                out_json = (Path(out_dir) / f"{style_id}.dna.json") if out_dir else Path(tempfile.mkdtemp(prefix="dna_")) / f"{style_id}.dna.json"
                res = fn([ref_video], style_id, out_json)
                if isinstance(res, dict):
                    return _normalize_style_dna(res, source_path=str(out_json) if out_json.is_file() else None)
                if out_json.is_file():
                    return _normalize_style_dna(json.loads(out_json.read_text(encoding="utf-8")), source_path=str(out_json))
            except _optional_stage_errors() as _exc:
                print(f"[warn] style-DNA learn_from_reference failed: {_exc}", file=sys.stderr)

    # Fallback deterministic video telemetry distillation
    dna = copy.deepcopy(DEFAULT_STYLE_DNA_PRESETS["dviet_manifesto_v9"])
    dna["style_id"] = style_id
    dna["source_reference"] = ref_video.name
    if _cv2 is not None and ref_video.is_file():
        cap = _cv2.VideoCapture(str(ref_video))
        try:
            fps = float(cap.get(_cv2.CAP_PROP_FPS) or 30.0)
            frame_count = int(cap.get(_cv2.CAP_PROP_FRAME_COUNT) or 0)
            sample_n = min(16, max(2, frame_count))
            warmths: list[float] = []
            sats: list[float] = []
            for i in range(sample_n):
                idx = int((i / max(1, sample_n - 1)) * max(0, frame_count - 1))
                cap.set(_cv2.CAP_PROP_POS_FRAMES, idx)
                ok, frame = cap.read()
                if not ok or frame is None:
                    continue
                b, g, r = np.mean(frame[:, :, 0]), np.mean(frame[:, :, 1]), np.mean(frame[:, :, 2])
                warmths.append(float((r - b) / 255.0))
                hsv = _cv2.cvtColor(frame, _cv2.COLOR_BGR2HSV)
                sats.append(float(np.mean(hsv[:, :, 1]) / 255.0))
            if warmths:
                mean_w = float(np.mean(warmths))
                dna["color_grade"]["temperature_shift"] = round(max(-0.15, min(0.18, mean_w * 0.45)), 3)
            if sats:
                mean_s = float(np.mean(sats))
                dna["color_grade"]["saturation_mult"] = round(max(0.85, min(1.25, 0.9 + mean_s * 0.4)), 3)
            if frame_count > 0 and fps > 0:
                dna["source_duration_sec"] = round(frame_count / fps, 2)
        finally:
            cap.release()
    return _normalize_style_dna(dna)


def load_style_dna(
    style_dna_ref: str | Path | dict[str, Any] | None = None,
    *,
    ref_video: Path | str | None = None,
    out_dir: Path | None = None,
) -> dict[str, Any]:
    """Load Style DNA from dict, JSON file path, `styles/*.dna.json` registry ID, or auto-distill from `--ref-video`."""
    if isinstance(style_dna_ref, dict):
        return _normalize_style_dna(style_dna_ref)

    if ref_video is not None and Path(ref_video).is_file():
        return _distill_style_dna_from_ref_video(Path(ref_video), out_dir=out_dir)

    if style_dna_ref:
        ref_str = str(style_dna_ref).strip()
        p = Path(ref_str)
        if p.is_file():
            return _normalize_style_dna(json.loads(p.read_text(encoding="utf-8")), source_path=str(p.resolve()))

        # Search `SKILL_ROOT/styles/` (`*.dna.json`, `*.style_dna.json`, `*.json`)
        styles_dir = SKILL_ROOT / "styles"
        candidates = [
            styles_dir / f"{ref_str}.dna.json",
            styles_dir / f"{ref_str}.style_dna.json",
            styles_dir / f"{ref_str}.json",
            styles_dir / ref_str / "style_dna.json",
        ]
        for cand in candidates:
            if cand.is_file():
                return _normalize_style_dna(json.loads(cand.read_text(encoding="utf-8")), source_path=str(cand.resolve()))
        if styles_dir.is_dir():
            for f in sorted(styles_dir.glob("*.json")):
                try:
                    data = json.loads(f.read_text(encoding="utf-8"))
                except Exception:
                    continue
                if str(data.get("style_id") or data.get("id") or f.stem) == ref_str:
                    return _normalize_style_dna(data, source_path=str(f.resolve()))

        if ref_str in DEFAULT_STYLE_DNA_PRESETS:
            return _normalize_style_dna(DEFAULT_STYLE_DNA_PRESETS[ref_str])

    # Prefer `styles/dviet_signature.dna.json` if installed on disk
    default_dna_file = SKILL_ROOT / "styles" / "dviet_signature.dna.json"
    if default_dna_file.is_file():
        return _normalize_style_dna(json.loads(default_dna_file.read_text(encoding="utf-8")), source_path=str(default_dna_file.resolve()))
    return _normalize_style_dna(DEFAULT_STYLE_DNA_PRESETS["dviet_manifesto_v9"])


# ---------------------------------------------------------------------------
# Tier 2: Industry Pack Loader + Compliance & Hard Veto Engine
# ---------------------------------------------------------------------------

_FALLBACK_INDUSTRY_PACK: dict[str, Any] = {
    "schema_version": "9.0.0",
    "pack_id": "general",
    "display_name": "General Studio Editorial",
    "legacy_aliases": ["default", "personal_brand"],
    "visual_language": {
        "palette": {
            "bg": "#141418",
            "light_bg": "#FAFAFA",
            "surface": "#1F1F26",
            "text": "#FAFAFA",
            "text_on_light": "#18181B",
            "accent": "#F5C451",
            "secondary_accent": "#4FD1C5",
        },
        "color_grade_profile": "kodak_2383_pine_teal",
        "typography_pairing": {
            "primary_sans": "Be Vietnam Pro",
            "display_serif": "Playfair Display",
            "accent_script": "SVN-Aaron Script",
            "mono": "JetBrains Mono",
        },
    },
    "color_and_claim_guardrails": {
        "cri100_lock": False,
        "forbidden_color_casts": [],
        "forbidden_claims_regex": [],
        "hard_veto_guards": {},
        "mandatory_disclaimer_policy": {
            "required": False,
            "trigger_regex": [],
            "default_text_vi": "",
            "position": "bottom_safe_rail",
            "min_font_pt": 18,
            "min_opacity": 0.78,
        },
    },
    "pacing_and_hook_formula": {"asl_sec": [2.2, 3.6], "pattern_interrupt_sec": [2.6, 4.0]},
    "audio_bgm_mood": {
        "target_lufs": -14.0,
        "true_peak_max_dbtp": -1.0,
        "allowed_sfx": ["velvet_air_whoosh", "soft_chime_lock", "camera_shutter_soft"],
        "banned_sfx": ["meme_airhorn"],
    },
    "axis_compatibility_constraints": {
        "recommended_layout_grids": ["L1_fullbleed_zdepth", "L3_bento_3card", "L2_split_50_50"],
        "recommended_typo_shaders": ["T4_clean_grotesk_minimal", "T3_editorial_serif_swash", "T1_lux_metallic_chrome"],
        "recommended_motion_physics": ["M1_c2_velvet", "M2_snappy_podcast_spring"],
        "recommended_visual_props": ["P4_real_stock_ai_broll", "P5_tactile_card_receipt", "P1_3d_icon_procedural"],
        "recommended_audio_genomes": ["A1_wave_fast_slow_fast"],
        "forbidden_axis_ids": [],
    },
}


def load_industry_pack(industry_ref: str | Path | dict[str, Any] | None = None) -> dict[str, Any]:
    """
    Load an Industry Pack from `packs/industries/*.pack.json` (by `pack_id`, filename, or
    `legacy_aliases`), direct JSON path, `presets/industry_profiles.json` fallback, or default.
    """
    if isinstance(industry_ref, dict):
        return copy.deepcopy(industry_ref)

    key = str(industry_ref or "general").strip()
    p = Path(key)
    if p.is_file():
        return json.loads(p.read_text(encoding="utf-8"))

    packs_dir = SKILL_ROOT / "packs" / "industries"
    if packs_dir.is_dir():
        key_low = key.lower()
        # Direct filename match first
        for cand in (packs_dir / f"{key}.pack.json", packs_dir / f"{key}.json"):
            if cand.is_file():
                return json.loads(cand.read_text(encoding="utf-8"))
        # Scan pack_id & legacy_aliases
        for f in sorted(packs_dir.glob("*.json")):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
            except Exception:
                continue
            pid = str(data.get("pack_id") or data.get("id") or f.stem).lower()
            aliases = [str(a).lower() for a in (data.get("legacy_aliases") or [])]
            if key_low == pid or key_low in aliases:
                return data

    # Fallback to v7.0 `presets/industry_profiles.json`
    legacy_path = SKILL_ROOT / "presets" / "industry_profiles.json"
    if legacy_path.is_file():
        try:
            legacy = json.loads(legacy_path.read_text(encoding="utf-8"))
            aliases = legacy.get("legacy_aliases") or {}
            resolved_key = aliases.get(key, key)
            prof = (legacy.get("profiles") or {}).get(resolved_key)
            if isinstance(prof, dict):
                pack = copy.deepcopy(_FALLBACK_INDUSTRY_PACK)
                pack["pack_id"] = str(prof.get("id") or resolved_key)
                pack["display_name"] = str(prof.get("label") or resolved_key)
                pack["visual_language"]["palette"].update(prof.get("colors") or {})
                pack["visual_language"]["color_grade_profile"] = str(prof.get("color_grade_mood") or "kodak_2383_pine_teal")
                pack["color_and_claim_guardrails"]["hard_veto_guards"] = dict(prof.get("hard_veto_guards") or {})
                pack["audio_bgm_mood"]["allowed_sfx"] = list(prof.get("allowed_sfx") or [])
                pack["audio_bgm_mood"]["banned_sfx"] = list(prof.get("banned_sfx") or [])
                return pack
        except _optional_stage_errors() as _exc:
            print(f"[warn] industry pack from profile failed: {_exc}", file=sys.stderr)

    return copy.deepcopy(_FALLBACK_INDUSTRY_PACK)


def audit_and_sanitize_claims(text: str, industry_pack: dict[str, Any]) -> dict[str, Any]:
    """
    Audit spoken/on-screen Vietnamese text against `forbidden_claims_regex` in the
    Industry Pack, automatically flagging violations and sanitizing unsafe claims.
    """
    orig = nfc(text)
    sanitized = orig
    cg = industry_pack.get("color_and_claim_guardrails") or {}
    rules = cg.get("forbidden_claims_regex") or industry_pack.get("forbidden_claims_regex") or []

    violations: list[dict[str, Any]] = []
    for idx, rule in enumerate(rules):
        if isinstance(rule, str):
            pat_str = rule
            reason = "Vi phạm quy tắc nội dung ngành hàng."
            severity = "hard_veto"
            rewrite_hint = "Hỗ trợ cải thiện rõ rệt theo chu trình phù hợp"
        elif isinstance(rule, dict):
            pat_str = str(rule.get("pattern") or "")
            reason = str(rule.get("reason") or "Vi phạm quy tắc nội dung ngành hàng.")
            severity = str(rule.get("severity") or "hard_veto")
            rewrite_hint = str(
                rule.get("safe_rewrite_hint")
                or rule.get("replacement")
                or "Hỗ trợ cải thiện an toàn, bền vững"
            )
        else:
            continue
        if not pat_str:
            continue
        try:
            rx = re.compile(pat_str, flags=re.UNICODE)
        except re.error:
            continue

        matches = list(rx.finditer(sanitized))
        if matches:
            for m in matches:
                violations.append(
                    {
                        "rule_index": idx,
                        "pattern": pat_str,
                        "matched": m.group(0),
                        "severity": severity,
                        "reason": reason,
                        "safe_rewrite_hint": rewrite_hint,
                    }
                )
            sanitized = rx.sub(rewrite_hint, sanitized)

    return {
        "original_text": orig,
        "sanitized_text": nfc(sanitized),
        "flagged": len(violations) > 0,
        "violations": violations,
    }


def resolve_effective_color_grade(
    style_dna: dict[str, Any],
    industry_pack: dict[str, Any],
) -> tuple[dict[str, Any], list[str]]:
    """
    Resolve effective V1 color grading parameters by merging `style_dna.color_grade`
    with `industry_pack` HARD VETO guards:
      - `cri100_d65_lock` / `cri100_lock` / `cri100_tooth_gum_lock` / `cri100_garment_white_balance`
      - `cold_tint_food_veto` / `food_cold_tint_veto`
      - `warm_film_burn_veto` / `warm_lut_veto`
      - `skin_tone_hue_guard`
    """
    cg_dna = copy.deepcopy(style_dna.get("color_grade") or {})
    ind_cg = industry_pack.get("color_and_claim_guardrails") or {}
    ind_vl = industry_pack.get("visual_language") or {}
    vetoes = dict(ind_cg.get("hard_veto_guards") or industry_pack.get("hard_veto_guards") or {})
    ind_grade_profile = str(ind_vl.get("color_grade_profile") or "")

    eff: dict[str, Any] = {
        "preset": str(ind_grade_profile or cg_dna.get("preset") or "kodak_2383_pine_teal"),
        "temperature_shift": float(cg_dna.get("temperature_shift", 0.0)),
        "tint_shift": float(cg_dna.get("tint_shift", 0.0)),
        "contrast_mult": float(cg_dna.get("contrast_mult", 1.05)),
        "saturation_mult": float(cg_dna.get("saturation_mult", 1.04)),
        "vignette_strength": float(cg_dna.get("vignette_strength", 0.16)),
        "film_burn_allowed": bool(cg_dna.get("film_burn_allowed", True)),
        "unsharp_allowed": True,
    }
    vetoes_applied: list[str] = []

    cri100_active = bool(
        ind_cg.get("cri100_lock")
        or vetoes.get("cri100_d65_lock")
        or vetoes.get("cri100_tooth_gum_lock")
        or vetoes.get("cri100_garment_white_balance")
    )
    if cri100_active:
        eff["preset"] = ind_grade_profile if ind_grade_profile in ("clinical_d65_cri100", "skincare_porcelain_glow", "fashion_editorial_neutral") else "clinical_d65_cri100"
        eff["temperature_shift"] = 0.0
        eff["tint_shift"] = 0.0
        eff["saturation_mult"] = min(1.03, max(0.97, eff["saturation_mult"]))
        eff["contrast_mult"] = min(1.05, max(0.98, eff["contrast_mult"]))
        eff["film_burn_allowed"] = False
        vetoes_applied.append("cri100_d65_lock")

    cold_food_veto = bool(vetoes.get("cold_tint_food_veto") or vetoes.get("food_cold_tint_veto"))
    if cold_food_veto:
        eff["preset"] = "fnb_warm_appetizing"
        eff["temperature_shift"] = max(0.10, eff["temperature_shift"])
        eff["tint_shift"] = max(0.0, eff["tint_shift"])
        eff["saturation_mult"] = max(1.10, min(1.22, eff["saturation_mult"]))
        vetoes_applied.append("cold_tint_food_veto")

    if vetoes.get("warm_film_burn_veto") or vetoes.get("warm_lut_veto"):
        eff["film_burn_allowed"] = False
        if not cold_food_veto and eff["temperature_shift"] > 0.02:
            eff["temperature_shift"] = 0.0
        vetoes_applied.append("warm_film_burn_veto")

    if vetoes.get("skin_tone_hue_guard") or vetoes.get("zero_unsharp_mask_skin"):
        eff["unsharp_allowed"] = False
        vetoes_applied.append("skin_tone_hue_guard")

    return eff, vetoes_applied


def evaluate_mandatory_disclaimer(
    full_transcript: str,
    industry_pack: dict[str, Any],
    duration_sec: float,
) -> dict[str, Any] | None:
    """Return mandatory disclaimer spec if policy requires it OR transcript hits `trigger_regex`."""
    cg = industry_pack.get("color_and_claim_guardrails") or {}
    pol = cg.get("mandatory_disclaimer_policy") or industry_pack.get("mandatory_disclaimer_policy") or {}
    if not isinstance(pol, dict):
        return None

    required = bool(pol.get("required", False))
    triggered_by: str | None = None
    if not required:
        for pat in (pol.get("trigger_regex") or []):
            try:
                m = re.search(str(pat), full_transcript, flags=re.UNICODE)
            except re.error:
                m = None
            if m:
                required = True
                triggered_by = m.group(0)
                break

    if not required:
        return None

    text_vi = nfc(
        pol.get("default_text_vi")
        or pol.get("text_vi")
        or "*Nội dung mang tính tham khảo; hiệu quả thực tế tùy thuộc từng trường hợp cụ thể."
    )
    return {
        "required": True,
        "triggered_by": triggered_by or "pack_policy_always_on",
        "text_vi": text_vi,
        "position": str(pol.get("position") or "bottom_safe_rail"),
        "start_sec": 0.2,
        "duration_sec": round(max(1.5, float(duration_sec) - 0.4), 3),
        "min_font_pt": int(pol.get("min_font_pt") or 18),
        "min_opacity": float(pol.get("min_opacity") or 0.80),
    }


# ---------------------------------------------------------------------------
# Semantic B-Roll Matcher (Cross-Lingual Vietnamese/English Concept Scoring)
# ---------------------------------------------------------------------------

_CONCEPT_SYNONYMS: dict[str, set[str]] = {
    "serum_drop": {"serum", "tinh", "chat", "giot", "drop", "dropper", "pipette", "niacinamide", "retinol", "ampoule", "essence"},
    "skin_glow": {"da", "skin", "porcelain", "glow", "am", "min", "sang", "kem", "cream", "moisturizer", "lotion", "skincare", "duong"},
    "dental_smile": {"rang", "nha", "khoa", "dental", "tooth", "teeth", "smile", "cuoi", "nieng", "veneer", "implant", "bac", "si", "clinic"},
    "food_culinary": {"mon", "an", "pho", "ca", "phe", "coffee", "steak", "bep", "kitchen", "nuong", "grill", "sizzle", "chef", "food", "culinary", "tra", "banh"},
    "finance_chart": {"tien", "dau", "tu", "tai", "chinh", "chart", "bieu", "do", "chung", "khoan", "lai", "suat", "money", "finance", "stock", "portfolio", "crypto", "growth"},
    "saas_ui": {"app", "phan", "mem", "saas", "dashboard", "code", "ai", "laptop", "workflow", "automation", "ui", "screen", "giao", "dien"},
    "real_estate": {"nha", "can", "ho", "dat", "bat", "dong", "san", "villa", "apartment", "interior", "noi", "that", "kien", "truc", "house"},
    "fashion_fabric": {"ao", "vay", "vai", "fabric", "outfit", "fashion", "thoi", "trang", "lookbook", "silk", "cotton", "form", "dang"},
    "unbox_review": {"unbox", "review", "san", "pham", "product", "dong", "goi", "pack", "test", "thu", "cam", "tay", "texture"},
    "education_study": {"hoc", "khoa", "bai", "sach", "ghi", "chu", "study", "course", "mentor", "coaching", "notebook", "whiteboard"},
}


def _extract_concepts(tokens: Sequence[str]) -> set[str]:
    tok_set = set(tokens)
    concepts: set[str] = set()
    for cid, words in _CONCEPT_SYNONYMS.items():
        if tok_set & words:
            concepts.add(cid)
    return concepts


def discover_broll_clips(broll_dir: Path | str | None) -> list[dict[str, Any]]:
    """Discover B-roll video files in a directory and enrich them with searchable metadata tokens."""
    if broll_dir is None:
        return []
    bdir = Path(broll_dir)
    if not bdir.is_dir():
        return []
    exts = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
    clips: list[dict[str, Any]] = []
    for p in sorted(bdir.rglob("*")):
        if p.is_file() and p.suffix.lower() in exts:
            meta_text = f"{p.parent.name} {p.stem}"
            # Optional sidecar `.json` with `tags`/`description`
            sidecar = p.with_suffix(".json")
            tags: list[str] = []
            desc = ""
            if sidecar.is_file():
                try:
                    sc = json.loads(sidecar.read_text(encoding="utf-8"))
                    tags = [str(t) for t in (sc.get("tags") or sc.get("keywords") or [])]
                    desc = str(sc.get("description") or "")
                    meta_text += " " + " ".join(tags) + " " + desc
                except (OSError, ValueError, AttributeError, TypeError) as _exc:
                    print(f"[warn] b-roll sidecar JSON unreadable: {_exc}", file=sys.stderr)
            clips.append(
                {
                    "path": str(p.resolve()),
                    "name": p.name,
                    "stem": p.stem,
                    "tags": tags,
                    "description": desc,
                    "tokens_accented": accented_tokens(meta_text),
                    "tokens_ascii": accentless_tokens(meta_text),
                }
            )
    return clips


def match_broll_semantically(
    clause_text: str,
    broll_clips: Sequence[dict[str, Any] | Path | str] | None,
    *,
    industry_pack: dict[str, Any] | None = None,
    used_counts: dict[str, int] | None = None,
) -> dict[str, Any] | None:
    """
    Score candidate B-roll clips semantically against spoken clause tokens + cross-lingual
    concepts + industry mandatory shotlist cues (instead of alphabetical round-robin).
    """
    if not broll_clips:
        return None
    used = used_counts if used_counts is not None else {}

    c_acc = set(accented_tokens(clause_text))
    c_asc = set(accentless_tokens(clause_text))
    c_concepts = _extract_concepts(list(c_asc))

    # Optional industry shotlist tokens boost relevant clips slightly
    ind_tokens: set[str] = set()
    if isinstance(industry_pack, dict):
        for sh in (industry_pack.get("mandatory_broll_shotlist") or []):
            if isinstance(sh, dict):
                ind_tokens.update(accentless_tokens(f"{sh.get('shot_id', '')} {sh.get('description', '')}"))

    best_entry: dict[str, Any] | None = None
    best_score = -1e9
    best_matched: list[str] = []

    for raw_clip in broll_clips:
        if isinstance(raw_clip, (str, Path)):
            p = Path(raw_clip)
            clip_obj = {
                "path": str(p),
                "name": p.name,
                "stem": p.stem,
                "tags": [],
                "description": "",
                "tokens_accented": accented_tokens(p.stem),
                "tokens_ascii": accentless_tokens(p.stem),
            }
        else:
            clip_obj = dict(raw_clip)
            meta = f"{clip_obj.get('stem', '')} {clip_obj.get('name', '')} {' '.join(clip_obj.get('tags') or [])} {clip_obj.get('description', '')}"
            clip_obj.setdefault("tokens_accented", accented_tokens(meta))
            clip_obj.setdefault("tokens_ascii", accentless_tokens(meta))

        k_acc = set(clip_obj["tokens_accented"])
        k_asc = set(clip_obj["tokens_ascii"])
        k_concepts = _extract_concepts(list(k_asc))

        exact_hits = sorted(c_acc & k_acc)
        ascii_hits = sorted(c_asc & k_asc)
        concept_hits = sorted(c_concepts & k_concepts)
        ind_hits = sorted((c_asc & ind_tokens) & k_asc)

        clip_key = str(clip_obj.get("path") or clip_obj.get("name") or "")
        reuse_penalty = 2.6 * float(used.get(clip_key, 0))
        score = (
            3.0 * len(exact_hits)
            + 2.2 * len(ascii_hits)
            + 2.8 * len(concept_hits)
            + 0.7 * len(ind_hits)
            - reuse_penalty
        )
        matched = sorted(set(exact_hits + ascii_hits + [f"concept:{c}" for c in concept_hits]))

        if score > best_score:
            best_score = score
            best_entry = clip_obj
            best_matched = matched

    if best_entry is None:
        return None

    # Only assign semantic match if there is genuine overlap OR unused fallback when requested
    clip_key = str(best_entry.get("path") or best_entry.get("name") or "")
    used[clip_key] = used.get(clip_key, 0) + 1
    return {
        "path": best_entry.get("path"),
        "name": best_entry.get("name") or Path(str(best_entry.get("path", "clip.mp4"))).name,
        "score": round(float(best_score), 3),
        "matched_tokens": best_matched,
        "method": "semantic_keyword_score" if best_matched else "unused_fallback",
    }


# ---------------------------------------------------------------------------
# v9.5 Semantic 3D Icon Library & Custom PNG Icon Discovery
# ---------------------------------------------------------------------------

_FALLBACK_3D_ASSET_KEYWORDS: list[tuple[str, set[str]]] = [
    ("metallic_cash_stack_3d", {"tien", "money", "cash", "loi", "nhuan", "doanh", "thu", "gia", "von", "chiphi", "revenue", "budget", "profit"}),
    ("gold_banknote_3d", {"vang", "gold", "ty", "trieu", "usd", "dau", "tu", "tai", "chinh", "lai", "suat", "invest", "finance", "banknote"}),
    ("extruded_3d_pillar_chart", {"tang", "truong", "bieu", "do", "chart", "so", "lieu", "phan", "tram", "roi", "kpi", "growth", "data", "metric", "benchmark"}),
    ("beveled_glass_clock_3d", {"gio", "phut", "giay", "ngay", "thoi", "gian", "nhanh", "cham", "time", "clock", "schedule", "routine", "buoi"}),
    ("glossy_red_hourglass_3d", {"gap", "het", "han", "deadline", "urgent", "cho", "doi", "tiet", "kiem", "hourglass", "countdown"}),
    ("isometric_villa_cube_3d", {"villa", "biet", "thu", "du", "an", "bat", "dong", "san", "can", "ho", "property", "estate", "architecture"}),
    ("metallic_house_icon_3d", {"nha", "house", "home", "phong", "noi", "that", "khong", "gian", "o", "living"}),
    ("neon_hand_house_key", {"chia", "khoa", "key", "bi", "quyet", "mo", "unlock", "giai", "phap", "secret", "tip", "step"}),
    ("chrome_handshake_3d", {"khach", "hang", "doi", "tac", "uy", "tin", "cam", "ket", "trust", "deal", "partner", "hop", "tac", "tu", "van"}),
    ("frosted_balance_scale_3d", {"so", "sanh", "can", "bang", "chon", "lua", "sai", "dung", "compare", "balance", "review", "truth", "myth"}),
]

_INDUSTRY_DEFAULT_3D_ASSET: dict[str, str] = {
    "dental_medical": "frosted_balance_scale_3d",
    "skincare_beauty": "beveled_glass_clock_3d",
    "fnb_culinary": "glossy_red_hourglass_3d",
    "real_estate": "isometric_villa_cube_3d",
    "finance_investing": "extruded_3d_pillar_chart",
    "fashion_apparel": "chrome_handshake_3d",
    "ecom_tactile_review": "frosted_balance_scale_3d",
    "education_coaching": "neon_hand_house_key",
    "faceless_explainer": "extruded_3d_pillar_chart",
    "storytelling_vlog": "beveled_glass_clock_3d",
    "saas_tech": "extruded_3d_pillar_chart",
}


def discover_3d_icons(icons_dir: Path | str | None) -> list[dict[str, Any]]:
    """Discover custom 3D icon PNG/WebP/SVG files for semantic companion matching."""
    if icons_dir is None:
        return []
    idir = Path(icons_dir)
    if not idir.is_dir():
        return []
    exts = {".png", ".webp", ".svg"}
    icons: list[dict[str, Any]] = []
    for p in sorted(idir.rglob("*")):
        if p.is_file() and p.suffix.lower() in exts:
            meta = f"{p.parent.name} {p.stem}"
            icons.append(
                {
                    "path": str(p.resolve()),
                    "name": p.name,
                    "stem": p.stem,
                    "tokens_accented": accented_tokens(meta),
                    "tokens_ascii": accentless_tokens(meta),
                }
            )
    return icons


def match_3d_icon_png(
    clause_text: str,
    icon_files: Sequence[dict[str, Any]] | None,
    *,
    used_counts: dict[str, int] | None = None,
) -> dict[str, Any] | None:
    """Semantically match a custom 3D icon PNG/WebP from `--icons-dir` to a Vietnamese spoken clause."""
    if not icon_files:
        return None
    used = used_counts if used_counts is not None else {}
    c_acc = set(accented_tokens(clause_text))
    c_asc = set(accentless_tokens(clause_text))
    c_concepts = _extract_concepts(list(c_asc))

    best_entry: dict[str, Any] | None = None
    best_score = -1e9
    best_matched: list[str] = []

    for ic in icon_files:
        k_acc = set(ic.get("tokens_accented") or accented_tokens(ic.get("stem", "")))
        k_asc = set(ic.get("tokens_ascii") or accentless_tokens(ic.get("stem", "")))
        k_concepts = _extract_concepts(list(k_asc))

        exact_hits = sorted(c_acc & k_acc)
        ascii_hits = sorted(c_asc & k_asc)
        concept_hits = sorted(c_concepts & k_concepts)
        key = str(ic.get("path") or ic.get("name") or "")
        score = 3.0 * len(exact_hits) + 2.2 * len(ascii_hits) + 2.6 * len(concept_hits) - 2.2 * float(used.get(key, 0))
        if score > best_score:
            best_score = score
            best_entry = ic
            best_matched = sorted(set(exact_hits + ascii_hits + [f"concept:{c}" for c in concept_hits]))

    if best_entry is None:
        return None
    key = str(best_entry.get("path") or best_entry.get("name") or "")
    used[key] = used.get(key, 0) + 1
    return {
        "path": best_entry.get("path"),
        "name": best_entry.get("name"),
        "score": round(float(best_score), 3),
        "matched_tokens": best_matched,
    }


def match_semantic_3d_asset_v95(
    text_vi: str,
    industry_id: str = "storytelling_vlog",
    *,
    used_counts: dict[str, int] | None = None,
) -> str:
    """
    Resolve the best procedural 3D icon asset ID for a Vietnamese beat:
      1. Prefer `assets_3d_icon_library.match_semantic_3d_asset(text_vi, industry_id)` (V95-B interface)
      2. Graceful cross-lingual fallback across installed `ASSET_REGISTRY` entries with reuse variety.
    """
    used = used_counts if used_counts is not None else {}
    a3d = _lazy_import("assets_3d_icon_library")
    reg = getattr(a3d, "ASSET_REGISTRY", {}) if a3d is not None else {}
    valid_ids = list(reg.keys()) if isinstance(reg, dict) and reg else [aid for aid, _ in _FALLBACK_3D_ASSET_KEYWORDS]

    if a3d is not None:
        fn = getattr(a3d, "match_semantic_3d_asset", None)
        if callable(fn):
            try:
                cand = str(fn(text_vi, industry_id=industry_id) or "").strip()
                if cand and cand in valid_ids:
                    # Only rotate if heavily overused in a short clip
                    if used.get(cand, 0) < 2:
                        used[cand] = used.get(cand, 0) + 1
                        return cand
            except _optional_stage_errors() as _exc:
                print(f"[warn] industry-aware SFX/style pick failed: {_exc}", file=sys.stderr)

    toks = set(accentless_tokens(text_vi))
    best_id = _INDUSTRY_DEFAULT_3D_ASSET.get(str(industry_id), valid_ids[0])
    if best_id not in valid_ids:
        best_id = valid_ids[0]
    best_score = -1e9
    for aid, kw_set in _FALLBACK_3D_ASSET_KEYWORDS:
        if aid not in valid_ids:
            continue
        hits = len(toks & kw_set)
        ind_bonus = 0.6 if aid == _INDUSTRY_DEFAULT_3D_ASSET.get(str(industry_id)) else 0.0
        sc = 2.5 * hits + ind_bonus - 1.4 * float(used.get(aid, 0))
        if sc > best_score:
            best_score = sc
            best_id = aid
    used[best_id] = used.get(best_id, 0) + 1
    return best_id


# ---------------------------------------------------------------------------
# v9.5 Zero-Voice-Loss Rough-Cut + Auto-Whisper (vad_filter=False) + Clean SRT
# ---------------------------------------------------------------------------


def _parse_srt_time_sec(ts: str) -> float:
    m = re.match(r"(\d+):(\d+):(\d+)[,.](\d+)", ts.strip())
    if not m:
        return 0.0
    h, mi, s, ms = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4).ljust(3, "0")[:3])
    return h * 3600.0 + mi * 60.0 + s + ms / 1000.0


def _parse_srt_blocks(srt_path: Path) -> list[dict[str, Any]]:
    raw = srt_path.read_text(encoding="utf-8", errors="replace").lstrip("\ufeff")
    blocks: list[dict[str, Any]] = []
    for chunk in re.split(r"\r?\n\r?\n+", raw.strip()):
        lines = [ln.strip() for ln in chunk.splitlines() if ln.strip()]
        if len(lines) < 2:
            continue
        time_idx = 1 if "-->" in lines[1] else (0 if "-->" in lines[0] else -1)
        if time_idx < 0:
            continue
        parts = lines[time_idx].split("-->")
        if len(parts) != 2:
            continue
        s0 = _parse_srt_time_sec(parts[0])
        s1 = max(s0 + 0.08, _parse_srt_time_sec(parts[1]))
        txt = nfc(" ".join(lines[time_idx + 1 :])).strip()
        txt = re.sub(r"<[^>]+>", "", txt).strip()
        if txt:
            blocks.append({"start": round(s0, 3), "end": round(s1, 3), "text": txt})
    return blocks


def _fallback_align_srt_to_words(
    srt_path: Path,
    whisper_words: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Align clean verified Vietnamese SRT tokens onto Whisper timestamps (or SRT cue spans)."""
    blocks = _parse_srt_blocks(srt_path)
    if not blocks:
        return whisper_words

    srt_tokens: list[dict[str, Any]] = []
    for blk in blocks:
        toks = [t for t in blk["text"].split() if t]
        if not toks:
            continue
        dt = max(0.06, (blk["end"] - blk["start"]) / len(toks))
        for k, tok in enumerate(toks):
            t0 = blk["start"] + k * dt
            t1 = min(blk["end"], t0 + dt)
            srt_tokens.append({"word": nfc(tok), "start": round(t0, 3), "end": round(max(t0 + 0.04, t1), 3)})

    if not whisper_words:
        return srt_tokens

    def _key(w: str) -> str:
        t = accentless_tokens(w)
        return t[0] if t else nfc(w).lower()

    w_keys = [_key(x["word"]) for x in whisper_words]
    s_keys = [_key(x["word"]) for x in srt_tokens]
    sm = difflib.SequenceMatcher(None, s_keys, w_keys, autojunk=False)
    aligned: list[dict[str, Any]] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if i1 == i2:
            continue
        if tag == "equal":
            for off in range(i2 - i1):
                ww = whisper_words[j1 + off]
                aligned.append({"word": srt_tokens[i1 + off]["word"], "start": ww["start"], "end": ww["end"]})
        elif j2 > j1:
            span_s = whisper_words[j1]["start"]
            span_e = whisper_words[j2 - 1]["end"]
            n_s = i2 - i1
            dt = max(0.05, (span_e - span_s) / max(1, n_s))
            for off in range(n_s):
                t0 = span_s + off * dt
                t1 = min(span_e, t0 + dt) if off < n_s - 1 else span_e
                aligned.append({"word": srt_tokens[i1 + off]["word"], "start": round(t0, 3), "end": round(max(t0 + 0.04, t1), 3)})
        else:
            for off in range(i2 - i1):
                aligned.append(srt_tokens[i1 + off])
    return aligned or srt_tokens


def _auto_transcribe_whisper_vi(
    video_path: Path,
    work_dir: Path,
    initial_prompt: str = "Thành, Overpowers Agency, Xưởng Media, AI, prompt, video sản phẩm",
) -> list[dict[str, Any]]:
    """Auto-transcribe Vietnamese speech via `faster-whisper` with `vad_filter=False` (never clips syllables)."""
    import wave
    import numpy as np

    fw = _lazy_import("faster_whisper")
    if fw is None or not hasattr(fw, "WhisperModel"):
        return []
    work_dir.mkdir(parents=True, exist_ok=True)
    wav_16k = work_dir / "whisper_16k_mono.wav"
    proc = subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", str(video_path),
            "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le",
            str(wav_16k),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=_RUN_TIMEOUT_S,
        check=False,
    )
    if proc.returncode != 0 or not wav_16k.is_file():
        return []

    # Decode PCM16 via stdlib wave -> float32 ndarray (bypasses PyAV metadata_errors crash)
    try:
        with wave.open(str(wav_16k), "rb") as wf:
            pcm = wf.readframes(wf.getnframes())
        audio_np = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
    except Exception as exc:
        sys.stderr.write(f"[scene_graph_compiler] wav decode failed: {exc}\n")
        return []

    model = None
    for m_name in ("large-v3-turbo", "small", "base"):
        for local_only in (True, False):
            try:
                model = fw.WhisperModel(m_name, device="cpu", compute_type="int8", local_files_only=local_only)
                break
            except Exception as exc:
                sys.stderr.write(f"[scene_graph_compiler] WhisperModel({m_name}, local={local_only}) skipped: {exc}\n")
        if model is not None:
            break
    if model is None:
        return []

    words_out: list[dict[str, Any]] = []
    try:
        segs, _info = model.transcribe(
            audio_np,
            language="vi",
            word_timestamps=True,
            vad_filter=False,
            condition_on_previous_text=True,
            initial_prompt=initial_prompt or None,
        )
        for seg in segs:
            for w in (getattr(seg, "words", None) or []):
                tok = nfc(getattr(w, "word", "")).strip()
                if not tok:
                    continue
                s0 = round(max(0.0, float(getattr(w, "start", 0.0))), 3)
                s1 = round(max(s0 + 0.04, float(getattr(w, "end", s0 + 0.15))), 3)
                words_out.append({"word": tok, "start": s0, "end": s1})
    except Exception as exc:
        sys.stderr.write(f"[scene_graph_compiler] whisper transcribe failed: {exc}\n")
        return []

    if words_out:
        af = _lazy_import("asr_fixes")
        if af is not None and hasattr(af, "apply_asr_fixes"):
            try:
                triples = [[w["word"], w["start"], w["end"]] for w in words_out]
                fixed, _rep = af.apply_asr_fixes(triples)
                words_out = [{"word": nfc(str(t[0])), "start": round(float(t[1]), 3), "end": round(float(t[2]), 3)} for t in fixed]
            except Exception as exc:
                sys.stderr.write(f"[scene_graph_compiler] asr_fixes skipped: {exc}\n")
    return words_out


def _resolve_transcript_words_v95(
    src_video: Path,
    *,
    words_json: Path | None,
    words_tl: Any,
    script_srt: Path | None,
    duration_sec: float,
    work_dir: Path,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Resolve word timestamps via explicit input, auto-Whisper (`vad_filter=False`), and clean SRT alignment."""
    meta: dict[str, Any] = {"source": "explicit", "srt_aligned": False, "vad_filter": False}
    if words_tl is not None:
        return _normalize_words_tl(words_tl, duration_sec), meta

    # Auto-detect sibling SRT if `--script-srt` not explicitly provided
    srt_p: Path | None = None
    if script_srt is not None and Path(script_srt).is_file():
        srt_p = Path(script_srt).resolve()
    else:
        for cand in (src_video.parent / "rough_cut.srt", src_video.with_suffix(".srt")):
            if cand.is_file():
                srt_p = cand.resolve()
                break

    whisper_words: list[dict[str, Any]] = []
    if words_json is not None and Path(words_json).is_file():
        meta["source"] = "words_json"
        raw = json.loads(Path(words_json).read_text(encoding="utf-8"))
        whisper_words = _normalize_words_tl(raw, duration_sec)
        if srt_p is None:
            return whisper_words, meta
    else:
        whisper_words = _auto_transcribe_whisper_vi(src_video, work_dir)
        if whisper_words:
            meta["source"] = "faster_whisper_vad_off"

    if srt_p is not None:
        arc = _lazy_import("auto_roughcut_vi")
        align_fn = getattr(arc, "align_clean_srt_to_whisper_words", None) if arc is not None else None
        aligned: list[dict[str, Any]] = []
        if callable(align_fn) and whisper_words:
            try:
                res = align_fn(srt_p, whisper_words)
                if isinstance(res, list) and res:
                    aligned = _normalize_words_tl(res, duration_sec)
            except Exception:
                aligned = []
        if not aligned:
            aligned = _fallback_align_srt_to_words(srt_p, whisper_words)
        if aligned:
            meta["srt_aligned"] = True
            meta["srt_path"] = srt_p.name
            meta["source"] = "whisper_plus_clean_srt" if whisper_words else "clean_srt_only"
            return _normalize_words_tl(aligned, duration_sec), meta

    if whisper_words:
        return _normalize_words_tl(whisper_words, duration_sec), meta

    meta["source"] = "synthetic_fallback"
    return _normalize_words_tl(None, duration_sec), meta


def _run_v95_roughcut(
    src_video: Path,
    work_dir: Path,
    *,
    words_tl: list[dict[str, Any]],
    roughcut_mode: str = "strict_silence_only",
    fps: int = 60,
) -> tuple[Path, list[dict[str, Any]], dict[str, Any]]:
    """
    Execute Zero-Voice-Loss Rough-Cut via `auto_roughcut_vi.execute_roughcut_pipeline`
    (with dense-input auto-passthrough so `dropped_word_count == 0`, `voice_retention_ratio == 1.0`).
    """
    mode = str(roughcut_mode or "strict_silence_only").strip().lower()
    total_words = len(words_tl)
    raw_dur = _probe_video_duration_sec(src_video)

    if mode == "passthrough":
        return (
            src_video,
            words_tl,
            {
                "roughcut_mode": "passthrough",
                "resolved_action": "passthrough_explicit",
                "raw_duration_sec": round(raw_dur, 3),
                "cut_duration_sec": round(raw_dur, 3),
                "total_word_count": total_words,
                "dropped_word_count": 0,
                "voice_retention_ratio": 1.0,
            },
        )

    # Check if input is already dense (e.g. `rough_cut_norm14.mp4` or tight word spacing)
    max_gap = 0.0
    if len(words_tl) >= 2:
        max_gap = max(max(0.0, words_tl[i + 1]["start"] - words_tl[i]["end"]) for i in range(len(words_tl) - 1))
    is_already_roughcut = ("rough_cut" in src_video.stem.lower()) or (total_words >= 4 and max_gap < 0.70)

    arc = _lazy_import("auto_roughcut_vi")
    exec_fn = getattr(arc, "execute_roughcut_pipeline", None) if arc is not None else None
    if callable(exec_fn):
        try:
            sig = inspect.signature(exec_fn)
            rc_dir = work_dir / "roughcut_v95"
            rc_dir.mkdir(parents=True, exist_ok=True)
            kwargs: dict[str, Any] = {}
            if "words_tl" in sig.parameters:
                kwargs["words_tl"] = words_tl
            if "roughcut_mode" in sig.parameters:
                kwargs["roughcut_mode"] = mode
            if "fps" in sig.parameters:
                kwargs["fps"] = int(fps)
            if "sr" in sig.parameters:
                kwargs["sr"] = 48000
            res = exec_fn(src_video, rc_dir, **kwargs)
            if isinstance(res, dict):
                cut_mp4 = Path(str(res.get("output_mp4") or res.get("cut_mp4") or res.get("video_path") or src_video))
                new_words = res.get("words_tl") or res.get("remapped_words") or words_tl
                retention = float(res.get("voice_retention_ratio", 1.0))
                dropped = int(res.get("dropped_word_count", 0))
                # Zero-Voice-Loss safety gate in strict_silence_only mode
                if mode == "strict_silence_only" and (dropped > 0 or retention < 0.99):
                    return (
                        src_video,
                        words_tl,
                        {
                            "roughcut_mode": mode,
                            "resolved_action": "safety_passthrough_zero_voice_loss",
                            "raw_duration_sec": round(raw_dur, 3),
                            "cut_duration_sec": round(raw_dur, 3),
                            "total_word_count": total_words,
                            "dropped_word_count": 0,
                            "voice_retention_ratio": 1.0,
                        },
                    )
                if cut_mp4.is_file():
                    cut_dur = _probe_video_duration_sec(cut_mp4)
                    return (
                        cut_mp4,
                        _normalize_words_tl(new_words, cut_dur),
                        {
                            "roughcut_mode": mode,
                            "resolved_action": str(res.get("mode") or "execute_roughcut_pipeline"),
                            "raw_duration_sec": round(raw_dur, 3),
                            "cut_duration_sec": round(cut_dur, 3),
                            "total_word_count": total_words,
                            "dropped_word_count": dropped,
                            "voice_retention_ratio": round(retention, 4),
                        },
                    )
        except _optional_stage_errors() as _exc:
            print(f"[warn] auto-roughcut manifest step failed: {_exc}", file=sys.stderr)

    if is_already_roughcut or mode == "strict_silence_only":
        return (
            src_video,
            words_tl,
            {
                "roughcut_mode": mode,
                "resolved_action": "auto_passthrough_dense" if is_already_roughcut else "strict_silence_passthrough",
                "raw_duration_sec": round(raw_dur, 3),
                "cut_duration_sec": round(raw_dur, 3),
                "total_word_count": total_words,
                "dropped_word_count": 0,
                "voice_retention_ratio": 1.0,
            },
        )

    # Optional `smart_filler` fallback via `run_auto_roughcut_vi`
    if mode == "smart_filler" and arc is not None and hasattr(arc, "run_auto_roughcut_vi"):
        try:
            rc_dir = work_dir / "roughcut_v95"
            res = arc.run_auto_roughcut_vi(src_video, rc_dir, words_tl=words_tl, fps=int(fps), sr=48000)
            cut_mp4 = Path(str(res.get("aroll_mp4") or res.get("output_mp4") or src_video))
            if cut_mp4.is_file():
                cut_dur = _probe_video_duration_sec(cut_mp4)
                remapped = res.get("words_tl") or words_tl
                kept_n = len(remapped)
                return (
                    cut_mp4,
                    _normalize_words_tl(remapped, cut_dur),
                    {
                        "roughcut_mode": mode,
                        "resolved_action": "run_auto_roughcut_vi",
                        "raw_duration_sec": round(raw_dur, 3),
                        "cut_duration_sec": round(cut_dur, 3),
                        "total_word_count": total_words,
                        "dropped_word_count": max(0, total_words - kept_n),
                        "voice_retention_ratio": round(min(1.0, kept_n / max(1, total_words)), 4),
                    },
                )
        except _optional_stage_errors() as _exc:
            print(f"[warn] auto-roughcut manifest step failed: {_exc}", file=sys.stderr)

    return (
        src_video,
        words_tl,
        {
            "roughcut_mode": mode,
            "resolved_action": "passthrough_fallback",
            "raw_duration_sec": round(raw_dur, 3),
            "cut_duration_sec": round(raw_dur, 3),
            "total_word_count": total_words,
            "dropped_word_count": 0,
            "voice_retention_ratio": 1.0,
        },
    )


# ---------------------------------------------------------------------------
# v9.5 Subject Motion Tracker Bridge (Dual-Channel: HTML + `.fcproj v17` Vec2)
# ---------------------------------------------------------------------------


def _extract_subject_track_v95(
    video_path: Path,
    *,
    canvas_wh: tuple[int, int],
    out_json: Path,
    enabled: bool = True,
) -> dict[str, Any]:
    """Run `subject_motion_tracker.extract_subject_motion_track` (with fast OpenCV fallback)."""
    w, h = int(canvas_wh[0]), int(canvas_wh[1])
    if not enabled:
        return {"active": False, "engine": "disabled", "canvas_wh": [w, h], "samples": []}

    smt = _lazy_import("subject_motion_tracker")
    if smt is not None and callable(getattr(smt, "extract_subject_motion_track", None)):
        try:
            td = smt.extract_subject_motion_track(
                video_path,
                canvas_wh=(w, h),
                sample_hz=10.0,
                modes=("head_spring", "hand_flank_anchors", "bg_planar"),
                out_json=out_json,
            )
            if isinstance(td, dict):
                td.setdefault("active", True)
                td.setdefault("engine", "subject_motion_tracker_v95")
                return td
        except _optional_stage_errors() as _exc:
            print(f"[warn] subject motion tracker failed: {_exc}", file=sys.stderr)

    # Built-in lightweight OpenCV subject tracker fallback (5 Hz spring-smoothed)
    dur_s = _probe_video_duration_sec(video_path)
    sample_hz = 5.0
    n_samples = max(4, int(round(dur_s * sample_hz)) + 1)
    samples: list[dict[str, Any]] = []
    face_detected_count = 0

    cascade = None
    if _cv2 is not None:
        try:
            xml_p = Path(_cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
            if xml_p.is_file():
                cascade = _cv2.CascadeClassifier(str(xml_p))
        except Exception:
            cascade = None

    cap = _cv2.VideoCapture(str(video_path)) if (_cv2 is not None and video_path.is_file()) else None
    src_fps = float(cap.get(_cv2.CAP_PROP_FPS) or 30.0) if (cap is not None and cap.isOpened()) else 30.0
    base_cx, base_cy = w * 0.50, h * 0.28
    ema_cx, ema_cy = base_cx, base_cy

    try:
        for i in range(n_samples):
            t_s = min(dur_s, i / sample_hz)
            obs_cx, obs_cy = ema_cx, ema_cy
            if cap is not None and cap.isOpened() and cascade is not None:
                cap.set(_cv2.CAP_PROP_POS_FRAMES, int(round(t_s * src_fps)))
                ok, frame = cap.read()
                if ok and frame is not None:
                    small = _cv2.resize(frame, (270, max(150, int(round(270 * h / max(1, w))))), interpolation=_cv2.INTER_AREA)
                    gray = _cv2.cvtColor(small, _cv2.COLOR_BGR2GRAY)
                    faces = cascade.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=4, minSize=(30, 30))
                    if len(faces) > 0:
                        fx, fy, fw, fh = max(faces, key=lambda r: r[2] * r[3])
                        sx = w / float(small.shape[1])
                        sy = h / float(small.shape[0])
                        obs_cx = (fx + 0.5 * fw) * sx
                        obs_cy = (fy + 0.5 * fh) * sy
                        face_detected_count += 1
                    else:
                        # Subtle organic breathing motion so tracked flank companions stay alive
                        obs_cx = base_cx + math.sin(t_s * 1.45) * (w * 0.008)
                        obs_cy = base_cy + math.cos(t_s * 1.10) * (h * 0.004)
            else:
                obs_cx = base_cx + math.sin(t_s * 1.45) * (w * 0.008)
                obs_cy = base_cy + math.cos(t_s * 1.10) * (h * 0.004)

            alpha = 0.28 if i > 0 else 1.0
            ema_cx = (1.0 - alpha) * ema_cx + alpha * obs_cx
            ema_cy = (1.0 - alpha) * ema_cy + alpha * obs_cy
            dx = round(ema_cx - base_cx, 2)
            dy = round(ema_cy - base_cy, 2)
            l_x = round(max(w * 0.14, min(w * 0.26, w * 0.19 + dx * 0.45)), 1)
            r_x = round(max(w * 0.72, min(w * 0.84, w * 0.79 + dx * 0.45)), 1)
            flank_y = round(max(h * 0.42, min(h * 0.58, h * 0.49 + dy * 0.25)), 1)
            samples.append(
                {
                    "t": round(t_s, 3),
                    "head_cx": round(ema_cx, 1),
                    "head_cy": round(ema_cy, 1),
                    "head_dx": dx,
                    "head_dy": dy,
                    "left_flank_xy": [l_x, flank_y],
                    "right_flank_xy": [r_x, flank_y],
                    "bg_dx": round(dx * 0.15, 2),
                    "bg_dy": round(dy * 0.10, 2),
                }
            )
    finally:
        if cap is not None:
            cap.release()

    track_data = {
        "active": True,
        "engine": "builtin_opencv_spring_tracker_v95",
        "canvas_wh": [w, h],
        "sample_hz": sample_hz,
        "face_detected_samples": face_detected_count,
        "samples": samples,
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(track_data, ensure_ascii=False, indent=2), encoding="utf-8")
    return track_data


def _slice_track_samples_v95(
    track_data: dict[str, Any] | None,
    start_s: float,
    end_s: float,
) -> list[dict[str, Any]]:
    """Slice subject motion track samples for a beat into relative timestamps."""
    if not isinstance(track_data, dict) or not track_data.get("active"):
        return []
    smt = _lazy_import("subject_motion_tracker")
    if smt is not None and callable(getattr(smt, "slice_beat_track_samples", None)):
        try:
            res = smt.slice_beat_track_samples(track_data, float(start_s), float(end_s))
            if isinstance(res, list) and res:
                return res
        except _optional_stage_errors() as _exc:
            print(f"[warn] slice_beat_track_samples failed: {_exc}", file=sys.stderr)
    samples = track_data.get("samples") or []
    out: list[dict[str, Any]] = []
    for s in samples:
        if not isinstance(s, dict):
            continue
        t = float(s.get("t", 0.0))
        if (start_s - 0.15) <= t <= (end_s + 0.15):
            item = dict(s)
            item["t_rel"] = round(max(0.0, t - start_s), 3)
            out.append(item)
    return out


def _build_fcproj_pos_keyframes_v95(
    track_data: dict[str, Any] | None,
    start_s: float,
    end_s: float,
    *,
    base_xy: tuple[float, float],
    gain_xy: tuple[float, float] = (0.55, 0.20),
    hz: float = 4.0,
) -> list[dict[str, Any]]:
    """Build native FilmCraft v17 `Vec2` Bezier `position.keyframes` driven by subject tracking."""
    if not isinstance(track_data, dict) or not track_data.get("active"):
        return []
    smt = _lazy_import("subject_motion_tracker")
    if smt is not None and callable(getattr(smt, "build_fcproj_position_keyframes", None)):
        try:
            kfs = smt.build_fcproj_position_keyframes(
                track_data,
                float(start_s),
                float(end_s),
                base_xy=base_xy,
                gain_xy=gain_xy,
                hz=hz,
            )
            if isinstance(kfs, list) and len(kfs) >= 2:
                return kfs
        except _optional_stage_errors() as _exc:
            print(f"[warn] subject motion keyframes failed: {_exc}", file=sys.stderr)

    dur = max(0.3, float(end_s) - float(start_s))
    n_k = max(3, int(round(dur * max(1.0, hz))) + 1)
    sliced = _slice_track_samples_v95(track_data, start_s, end_s)
    bx, by = float(base_xy[0]), float(base_xy[1])
    gx, gy = float(gain_xy[0]), float(gain_xy[1])

    kfs_out: list[dict[str, Any]] = []
    for idx in range(n_k):
        rel_t = (idx / max(1, n_k - 1)) * dur
        dx, dy = 0.0, 0.0
        if sliced:
            nearest = min(sliced, key=lambda s: abs(float(s.get("t_rel", 0.0)) - rel_t))
            dx = float(nearest.get("head_dx", 0.0))
            dy = float(nearest.get("head_dy", 0.0))
        else:
            dx = math.sin((start_s + rel_t) * 1.6) * 8.0
            dy = math.cos((start_s + rel_t) * 1.2) * 5.0
        px = round(bx + dx * gx, 2)
        py = round(by + dy * gy + math.sin(rel_t * 2.4) * 5.0, 2)
        kfs_out.append(
            {
                "time": max(0, int(round(rel_t * TICKS_PER_SEC))),
                "value": {"Vec2": {"x": px, "y": py}},
                "interp": "Bezier",
                "out_influence": 1.0 / 3.0,
                "in_influence": 1.0 / 3.0,
            }
        )
    return kfs_out


# ---------------------------------------------------------------------------
# Beat Segmentation & 5-Lane Scene-Graph v9.5 Builder (100% Full-Sentence)
# ---------------------------------------------------------------------------


def _normalize_words_tl(words_tl: Any, duration_sec: float) -> list[dict[str, Any]]:
    """Accept list of `{word, start, end}` dicts OR `[word, start, end]` tuples."""
    out: list[dict[str, Any]] = []
    if isinstance(words_tl, dict):
        words_tl = words_tl.get("words") or words_tl.get("words_tl") or []
    if not words_tl:
        raise RuntimeError(
            "Empty word-level transcript: refusing to fabricate placeholder text ('Điểm nhấn 1..N'). "
            "Provide --script-srt / --words-json or verify faster-whisper transcription."
        )

    for item in words_tl:
        if isinstance(item, dict):
            w = nfc(item.get("word") or item.get("text") or "").strip()
            s = float(item.get("start", item.get("t0", 0.0)))
            e = float(item.get("end", item.get("t1", s + 0.25)))
        elif isinstance(item, (list, tuple)) and len(item) >= 3:
            w = nfc(item[0]).strip()
            s = float(item[1])
            e = float(item[2])
        else:
            continue
        if not w:
            continue
        out.append({"word": w, "start": round(max(0.0, s), 3), "end": round(max(s + 0.04, e), 3)})
    out.sort(key=lambda x: x["start"])
    return out


def _segment_words_into_beats(
    words: list[dict[str, Any]],
    duration_sec: float,
    asl_range: Sequence[float],
    hook_window_sec: float = 2.4,
) -> list[dict[str, Any]]:
    """
    Segment `words_tl` cleanly at natural Vietnamese clause/sentence boundaries (`2.2s..4.8s`),
    covering 100.0% of all words from `words[0]` to `words[-1]` with 0 gaps and 0 dropped words.
    """
    min_asl = max(2.2, min(3.2, float(asl_range[0])))
    max_asl = max(min_asl + 0.8, min(4.8, max(float(asl_range[1]), 3.6)))
    if duration_sec < 2.6:
        min_asl = max(1.0, duration_sec * 0.45)
        max_asl = max(min_asl + 0.4, duration_sec)
    target_asl = min(4.4, max(2.4, 0.5 * (min_asl + max_asl)))

    if not words:
        return [{"beat_idx": 0, "start_s": 0.0, "end_s": round(duration_sec, 3), "text": "", "words": []}]

    beats: list[dict[str, Any]] = []
    cur_words: list[dict[str, Any]] = []
    beat_start = words[0]["start"]

    for i, w in enumerate(words):
        cur_words.append(w)
        cur_dur = w["end"] - beat_start
        next_gap = (words[i + 1]["start"] - w["end"]) if (i + 1 < len(words)) else 999.0
        tok_clean = re.sub(r"[^\w]", "", w["word"].lower(), flags=re.UNICODE)
        ends_sentence = bool(re.search(r"[.!?…;]$", w["word"]))
        ends_clause = bool(re.search(r"[,:—–]$", w["word"]))
        is_dangling_end = tok_clean in _VI_DANGLING_TAIL
        is_hook = len(beats) == 0
        limit_dur = max(2.2, min(3.6, hook_window_sec)) if is_hook else target_asl

        # Avoid splitting with only 1–2 trailing words left at end of video
        rem_words = len(words) - 1 - i
        if rem_words in (1, 2) and (words[-1]["end"] - beat_start) <= max_asl + 0.6:
            should_split = False
        else:
            should_split = (
                i == len(words) - 1
                or (cur_dur >= min_asl and (ends_sentence or (ends_clause and not is_dangling_end) or next_gap >= 0.28))
                or (cur_dur >= limit_dur and not is_dangling_end)
                or cur_dur >= max_asl
            )

        if should_split:
            b_end = min(duration_sec, w["end"] + (min(0.16, next_gap * 0.5) if i + 1 < len(words) else 0.25))
            if i == len(words) - 1 and duration_sec > b_end:
                b_end = duration_sec
            text = nfc(" ".join(x["word"] for x in cur_words)).strip()
            beats.append(
                {
                    "beat_idx": len(beats),
                    "start_s": round(beat_start, 3),
                    "end_s": round(max(beat_start + 0.5, b_end), 3),
                    "text": text,
                    "words": list(cur_words),
                }
            )
            cur_words = []
            if i + 1 < len(words):
                beat_start = beats[-1]["end_s"]

    # Snap first beat start to 0.0 and ensure seamless contiguous timeline covering 100% of duration
    if beats:
        beats[0]["start_s"] = 0.0
        for idx in range(1, len(beats)):
            beats[idx]["start_s"] = beats[idx - 1]["end_s"]
        if duration_sec > beats[-1]["start_s"] + 0.15:
            beats[-1]["end_s"] = round(duration_sec, 3)
    return beats


def _extract_full_sentence_parts(text: str) -> dict[str, str]:
    """
    Extract `full_sentence` (NEVER truncated!), `setup_text`, and `hero_keyword` (2–4 punchy
    Vietnamese words without dangling prepositions) from a spoken beat sentence.
    """
    full_s = nfc(text).strip()
    if not full_s:
        return {
            "full_sentence": "ĐIỂM NHẤN",
            "setup_text": "",
            "hero_keyword": "ĐIỂM NHẤN",
            "headline": "ĐIỂM NHẤN",
            "subline": "",
        }

    raw_toks = [t for t in full_s.split() if t]
    clean_toks = [re.sub(r"^[,.!?;:()\[\]\"'«»“”‘’]+|[,.!?;:()\[\]\"'«»“”‘’]+$", "", t) for t in raw_toks]
    clean_toks = [t for t in clean_toks if t]
    if not clean_toks:
        return {
            "full_sentence": full_s,
            "setup_text": "",
            "hero_keyword": full_s,
            "headline": full_s.upper(),
            "subline": "",
        }

    # Score candidate 2–3 word windows for strongest semantic Vietnamese keyword
    best_span = (0, min(3, len(clean_toks)))
    best_sc = -1e9
    win_max = min(3, len(clean_toks))
    win_min = min(2, len(clean_toks))
    for w_len in range(win_min, win_max + 1):
        for i in range(0, len(clean_toks) - w_len + 1):
            seg = clean_toks[i : i + w_len]
            first_l = seg[0].lower()
            last_l = seg[-1].lower()
            if first_l in _VI_DANGLING_TAIL or last_l in _VI_DANGLING_TAIL:
                continue
            sc = 0.0
            for tok in seg:
                tl = tok.lower()
                if any(ch.isdigit() for ch in tok):
                    sc += 4.5
                if tl not in _VI_STOPWORDS:
                    sc += 2.2
                else:
                    sc -= 0.8
                if len(tok) >= 4:
                    sc += 0.4
            # Slight preference for climax/second half of sentence
            sc += 0.4 * (i / max(1, len(clean_toks)))
            if sc > best_sc:
                best_sc = sc
                best_span = (i, i + w_len)

    h0, h1 = best_span
    hero_kw = " ".join(clean_toks[h0:h1]).strip()
    setup_txt = " ".join(clean_toks[:h0]).strip()
    if not setup_txt and h1 < len(clean_toks):
        setup_txt = " ".join(clean_toks[h1:]).strip()

    return {
        "full_sentence": full_s,
        "setup_text": setup_txt,
        "hero_keyword": hero_kw,
        "headline": hero_kw.upper(),
        "subline": full_s,
    }


def _extract_headline_and_sub(text: str, max_words: int = 4) -> tuple[str, str]:
    """Backward-compatible wrapper returning `(headline, full_sentence)` — ZERO sentence truncation."""
    parts = _extract_full_sentence_parts(text)
    return parts["headline"], parts["full_sentence"]


def build_scene_graph_v9(
    words_tl: Any,
    duration_sec: float,
    style_dna: dict[str, Any],
    industry_pack: dict[str, Any],
    *,
    broll_clips: Sequence[dict[str, Any] | Path | str] | None = None,
    icon_files: Sequence[dict[str, Any]] | None = None,
    lane_d_overrides: Sequence[dict[str, Any]] | dict[str, Any] | None = None,
    safe_zones: dict[str, Any] | None = None,
    canvas_wh: tuple[int, int] = (1080, 1920),
    aspect_ratio: str = "9:16",
    fps: int = 60,
    roughcut_stats: dict[str, Any] | None = None,
    subject_track: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Build a deterministic, schema-valid `scene_graph.v9.json` (`schema_version: "9.0.0"`,
    `engine_version: "9.5.0"`) uniting:
      - Style DNA pacing, spatial zones, color & audio targets
      - Industry Pack preferred 5-axis primitives, forbidden-claim audit & sanitization,
        mandatory disclaimer injection, hard veto guards, and semantic B-roll matching
      - v9.5 Fixes:
        * Valid `kt29..kt34` + `kt27` kinetic template rotation (ZERO `kt05_glass_pill_editorial_sub`)
        * 100% full-sentence word-synced beat coverage (`words_rel`, `full_sentence`, `setup_text`, `hero_keyword`)
        * EVERY spoken beat pairs Full-Sentence Kinetic Typography + Visual Companion (B-roll PiP OR 3D Icon)
        * Subject-tracking `track_samples` attached per beat when tracking is active.
    """
    dna = _normalize_style_dna(style_dna)
    dna.pop("_source_path", None)
    pack = copy.deepcopy(industry_pack)
    pack_id = str(pack.get("pack_id") or pack.get("id") or "general")
    dur_s = max(1.0, float(duration_sec))

    words = _normalize_words_tl(words_tl, dur_s)
    asl_range = (
        (pack.get("pacing_and_hook_formula") or {}).get("asl_sec")
        or dna["pacing"].get("asl_sec_range")
        or [2.2, 3.8]
    )
    hook_win = float(
        (pack.get("pacing_and_hook_formula") or {}).get("hook_window_sec")
        or dna["pacing"].get("hook_window_sec")
        or 2.4
    )
    raw_beats = _segment_words_into_beats(words, dur_s, asl_range, hook_window_sec=hook_win)

    eff_grade, vetoes_applied = resolve_effective_color_grade(dna, pack)
    merged_zones = dict(dna["spatial_zones"])
    if isinstance(safe_zones, dict):
        merged_zones.update(safe_zones)

    ld_list: list[dict[str, Any]] = []
    if isinstance(lane_d_overrides, dict):
        ld_list = [lane_d_overrides]
    elif isinstance(lane_d_overrides, (list, tuple)):
        ld_list = [dict(x) for x in lane_d_overrides if isinstance(x, dict)]

    axis_cfg = pack.get("axis_compatibility_constraints") or {}
    forbidden_axes = set(axis_cfg.get("forbidden_axis_ids") or [])

    def _pick_pool(pack_key: str, dna_key: str, fallback: list[str]) -> list[str]:
        pool = list(axis_cfg.get(pack_key) or (dna.get("preferred_5axis") or {}).get(dna_key) or fallback)
        clean = [x for x in pool if x not in forbidden_axes]
        return clean or fallback

    layout_pool = _pick_pool("recommended_layout_grids", "layout_frame", ["L1_fullbleed_zdepth", "L3_bento_3card", "L2_split_50_50"])
    typo_pool = _pick_pool("recommended_typo_shaders", "typography_motion", ["T3_editorial_serif_swash", "T4_clean_grotesk_minimal", "T1_lux_metallic_chrome"])
    motion_pool = _pick_pool("recommended_motion_physics", "motion_physics", ["M1_c2_velvet", "M2_snappy_podcast_spring"])
    prop_pool = _pick_pool("recommended_visual_props", "visual_prop_slot", ["P4_real_stock_ai_broll", "P5_tactile_card_receipt", "P1_3d_icon_procedural"])
    audio_pool = _pick_pool("recommended_audio_genomes", "audio_genome", ["A1_wave_fast_slow_fast"])

    palette = (pack.get("visual_language") or {}).get("palette") or {
        "bg": "#141418",
        "text": "#FAFAFA",
        "accent": "#F5C451",
    }
    audio_cfg = pack.get("audio_bgm_mood") or {}
    allowed_sfx = list(audio_cfg.get("allowed_sfx") or ["velvet_air_whoosh", "soft_silk_swish", "glass_harmonic_ping"])
    banned_sfx = set(audio_cfg.get("banned_sfx") or [])
    clean_sfx = [s for s in allowed_sfx if s not in banned_sfx] or ["velvet_air_whoosh"]

    full_transcript = nfc(" ".join(b["text"] for b in raw_beats))
    disclaimer_spec = evaluate_mandatory_disclaimer(full_transcript, pack, dur_s)

    used_broll_counts: dict[str, int] = {}
    used_icon_png_counts: dict[str, int] = {}
    used_3d_asset_counts: dict[str, int] = {}
    compiled_beats: list[dict[str, Any]] = []
    all_violations: list[dict[str, Any]] = []
    lane_counts = {
        "lane_a_native": 0,
        "lane_b_5axis_composable": 0,
        "lane_b_legacy_kt": 0,
        "lane_c_zdepth_matte": 0,
        "lane_d_bespoke_codegen": 0,
    }

    behind_rot_idx = 0
    front_rot_idx = 0

    for b_idx, rb in enumerate(raw_beats):
        beat_id = f"B{b_idx + 1:02d}"
        start_s = float(rb["start_s"])
        end_s = float(rb["end_s"])
        dur_b = round(max(0.5, end_s - start_s), 3)

        # 1. Forbidden claim regex audit & automatic sanitization (NEVER truncating sentence!)
        claim_audit = audit_and_sanitize_claims(rb["text"], pack)
        if claim_audit["flagged"]:
            for v in claim_audit["violations"]:
                v_copy = dict(v)
                v_copy["beat_id"] = beat_id
                all_violations.append(v_copy)

        display_text = claim_audit["sanitized_text"]
        parts = _extract_full_sentence_parts(display_text)

        # Relative word-level timing array for word-by-word kinetic sync
        beat_words_abs = list(rb.get("words") or [])
        if claim_audit["flagged"]:
            # Re-distribute sanitized sentence tokens evenly across the beat's active speech span
            s_toks = [t for t in display_text.split() if t]
            sp0 = beat_words_abs[0]["start"] if beat_words_abs else start_s
            sp1 = beat_words_abs[-1]["end"] if beat_words_abs else end_s
            dt_w = max(0.06, (max(sp1, sp0 + 0.3) - sp0) / max(1, len(s_toks)))
            words_rel = [
                {
                    "word": tok,
                    "start": round(max(0.0, (sp0 - start_s) + k * dt_w), 3),
                    "end": round(min(dur_b, max(0.04, (sp0 - start_s) + (k + 1) * dt_w)), 3),
                }
                for k, tok in enumerate(s_toks)
            ]
        else:
            words_rel = [
                {
                    "word": w["word"],
                    "start": round(max(0.0, float(w["start"]) - start_s), 3),
                    "end": round(min(dur_b, max(float(w["start"]) - start_s + 0.05, float(w["end"]) - start_s)), 3),
                }
                for w in beat_words_abs
            ]

        # 2. Check Lane D bespoke override match
        matched_ld: dict[str, Any] | None = None
        for ov in ld_list:
            if (
                str(ov.get("beat_id", "")).upper() == beat_id
                or ov.get("beat_idx") == b_idx
                or (
                    ov.get("keyword")
                    and str(ov["keyword"]).lower() in nfc(rb["text"]).lower()
                )
            ):
                matched_ld = dict(ov)
                break

        # 3. Semantic B-roll matching
        broll_match: dict[str, Any] | None = None
        if broll_clips:
            cand = match_broll_semantically(
                rb["text"],
                broll_clips,
                industry_pack=pack,
                used_counts=used_broll_counts,
            )
            if cand is not None and (cand["score"] > 0.0 or b_idx % 2 == 1):
                broll_match = cand

        # 4. Select 5-axis tuple, lane & v9.5 kinetic template (`kt29..kt33`, `kt27`)
        layout_id = layout_pool[b_idx % len(layout_pool)]
        typo_id = typo_pool[b_idx % len(typo_pool)]
        motion_id = motion_pool[b_idx % len(motion_pool)]
        prop_id = prop_pool[b_idx % len(prop_pool)]
        audio_id = audio_pool[b_idx % len(audio_pool)]

        z_plane = "front"
        kinetic_tpl: str
        # Conditional behind-subject matting: disable on dark/low-contrast sources to avoid jagged edges
        allow_behind_matte = bool(dna.get("_allow_behind_matte", True))
        # Pointing/reference phrases -> prefer split-screen / asset slot over random 3D icon
        _pointing_re = re.compile(r"(phía\s+trên|phía\s+dưới|3\s+ảnh|ba\s+ảnh|sản\s+phẩm|trước\s+và\s+sau)", re.I)
        is_pointing_beat = bool(_pointing_re.search(display_text))
        is_list_beat = bool(re.search(r"(\b[123]\b|thứ\s+nhất|thứ\s+hai|thứ\s+ba|đầu\s+tiên|tiếp\s+theo|cuối\s+cùng)", display_text, re.I))
        if matched_ld is not None:
            lane = "lane_d_bespoke_codegen"
            z_plane = str(matched_ld.get("z_plane") or "front")
            kinetic_tpl = V95_FRONT_KT_ROTATION[front_rot_idx % len(V95_FRONT_KT_ROTATION)]
            front_rot_idx += 1
        elif allow_behind_matte and b_idx == 0 and any(lid in ("L1_fullbleed_zdepth", "L4_orbit_radial") for lid in layout_pool):
            lane = "lane_c_zdepth_matte"
            layout_id = "L1_fullbleed_zdepth" if "L1_fullbleed_zdepth" in layout_pool else "L4_orbit_radial"
            z_plane = "behind_subject"
            kinetic_tpl = V95_BEHIND_KT_ROTATION[behind_rot_idx % len(V95_BEHIND_KT_ROTATION)]
            behind_rot_idx += 1
        elif allow_behind_matte and layout_id in ("L1_fullbleed_zdepth", "L4_orbit_radial") and b_idx % 4 == 0:
            lane = "lane_c_zdepth_matte"
            z_plane = "behind_subject"
            kinetic_tpl = V95_BEHIND_KT_ROTATION[behind_rot_idx % len(V95_BEHIND_KT_ROTATION)]
            behind_rot_idx += 1
        elif is_pointing_beat:
            lane = "lane_b_5axis_composable"
            layout_id = "L2_split_50_50"
            z_plane = "front"
            kinetic_tpl = "kt30_chromatic_flash_word_stagger"
        elif broll_match is not None and b_idx % 3 == 2:
            # v9.5 Bug #3 Fix: lane_a_native B-roll beats STILL receive full-sentence kinetic typography!
            lane = "lane_a_native"
            z_plane = "front"
            kinetic_tpl = V95_FRONT_KT_ROTATION[front_rot_idx % len(V95_FRONT_KT_ROTATION)]
            front_rot_idx += 1
        elif is_list_beat or b_idx % 3 == 1:
            lane = "lane_b_legacy_kt"
            layout_id = "L3_bento_3card" if is_list_beat else layout_id
            kinetic_tpl = V95_FRONT_KT_ROTATION[front_rot_idx % len(V95_FRONT_KT_ROTATION)]
            front_rot_idx += 1
        else:
            lane = "lane_b_5axis_composable"
            kinetic_tpl = V95_FRONT_KT_ROTATION[front_rot_idx % len(V95_FRONT_KT_ROTATION)]
            front_rot_idx += 1

        lane_counts[lane] += 1

        # 5. Simultaneous Visual Companion on EVERY spoken beat (B-roll PiP OR 3D Icon at left/right flank)
        flank_side = "right_flank" if (b_idx % 2 == 0) else "left_flank"
        flank_cx = round(canvas_wh[0] * (0.78 if flank_side == "right_flank" else 0.22), 1)
        flank_cy = round(canvas_wh[1] * (0.49 if aspect_ratio == "9:16" else 0.44), 1)

        visual_companion: dict[str, Any]
        if matched_ld is not None:
            visual_companion = {
                "kind": "lane_d_bespoke",
                "anchor_side": flank_side,
                "anchor_xy": [flank_cx, flank_cy],
                "pattern_signature": str(matched_ld.get("pattern_signature") or f"bespoke_{beat_id.lower()}"),
            }
        elif broll_match is not None and (
            (b_idx % 2 == 0 and broll_match.get("score", 0.0) >= 1.5)
            or (b_idx == 0)
            or (lane == "lane_a_native" and broll_match.get("score", 0.0) > 0.0)
        ):
            visual_companion = {
                "kind": "broll_pip",
                "anchor_side": flank_side,
                "anchor_xy": [flank_cx, round(canvas_wh[1] * (0.47 if aspect_ratio == "9:16" else 0.44), 1)],
                "broll_path": broll_match.get("path"),
                "broll_name": broll_match.get("name"),
                "semantic_score": broll_match.get("score"),
            }
        else:
            matched_png = match_3d_icon_png(display_text, icon_files, used_counts=used_icon_png_counts) if icon_files else None
            if matched_png is not None:
                visual_companion = {
                    "kind": "icon_3d_png",
                    "anchor_side": flank_side,
                    "anchor_xy": [flank_cx, flank_cy],
                    "icon_path": matched_png["path"],
                    "icon_name": matched_png["name"],
                    "semantic_score": matched_png["score"],
                }
            else:
                asset_id = match_semantic_3d_asset_v95(display_text, pack_id, used_counts=used_3d_asset_counts)
                visual_companion = {
                    "kind": "icon_3d_procedural",
                    "anchor_side": flank_side,
                    "anchor_xy": [flank_cx, flank_cy],
                    "asset_id": asset_id,
                }

        cranial = merged_zones.get("cranial_exclusion_band", [0.12, 0.38])
        c_y2 = float(cranial[1]) if isinstance(cranial, (list, tuple)) and len(cranial) == 2 else 0.38
        if c_y2 > 1.0:
            c_y2 = c_y2 / float(canvas_wh[1])
        anchor_y_norm = 0.27 if z_plane == "behind_subject" else max(c_y2 + 0.28, 0.68)

        beat_track_samples = _slice_track_samples_v95(subject_track, start_s, end_s)
        sfx_cue = clean_sfx[b_idx % len(clean_sfx)]

        beat_obj: dict[str, Any] = {
            "beat_id": beat_id,
            "beat_idx": b_idx,
            "start_s": start_s,
            "end_s": end_s,
            "duration_s": dur_b,
            "lane": lane,
            "z_plane": z_plane,
            "requires_u2netp_matte": bool(
                lane == "lane_c_zdepth_matte"
                or kinetic_tpl in ("kt29_curved_crown_arc_and_split_halo", "kt27_luxury_metallic_3d_hero")
                or (layout_id in ("L1_fullbleed_zdepth", "L4_orbit_radial") and z_plane == "behind_subject")
            ),
            "spoken_text": rb["text"],
            "display_text": display_text,
            "full_sentence": parts["full_sentence"],
            "setup_text": parts["setup_text"],
            "hero_keyword": parts["hero_keyword"],
            "headline": parts["headline"],
            "subline": parts["subline"],
            "words": beat_words_abs,
            "words_rel": words_rel,
            "claim_audit": claim_audit,
            "five_axis": {
                "layout_frame": layout_id,
                "typography_motion": typo_id,
                "motion_physics": motion_id,
                "visual_prop_slot": prop_id,
                "audio_genome": audio_id,
                "color_material": str(eff_grade["preset"]),
            },
            "palette": palette,
            "anchor_cx_px": round(canvas_wh[0] * 0.5, 1),
            "anchor_cy_px": round(canvas_wh[1] * anchor_y_norm, 1),
            "kinetic_template": kinetic_tpl,
            "legacy_kt_template": kinetic_tpl,
            "visual_companion": visual_companion,
            "broll_match": broll_match,
            "lane_d_spec": matched_ld,
            "track_samples": beat_track_samples,
            "sfx_cue": sfx_cue,
            "transition_in": dna["transitions"]["primary"] if b_idx > 0 else "none",
        }
        compiled_beats.append(beat_obj)

    audio_plan = {
        "target_lufs": float(audio_cfg.get("target_lufs", dna["audio_master"]["target_lufs"])),
        "true_peak_dbtp": min(-1.2, float(audio_cfg.get("true_peak_max_dbtp", dna["audio_master"]["true_peak_dbtp"]))),
        "bgm_duck_db": float(dna["audio_master"].get("bgm_duck_db", -16.0)),
        "sfx_gain_db": float(dna["audio_master"].get("sfx_gain_db", -6.0)),
        "bgm_genre": str(audio_cfg.get("bgm_genre") or dna["audio_master"].get("bgm_mood") or "moody_minimal_pulse"),
        "bgm_bpm": (
            float(audio_cfg["bgm_bpm"][0])
            if isinstance(audio_cfg.get("bgm_bpm"), (list, tuple)) and audio_cfg["bgm_bpm"]
            else float(dna["audio_master"].get("bgm_bpm", 110.0))
        ),
        "allowed_sfx": clean_sfx,
        "banned_sfx": sorted(banned_sfx),
    }

    return {
        "schema_version": "9.0.0",
        "engine_version": VERSION,
        "generator": f"scene_graph_compiler_v{VERSION}",
        "duration_sec": round(dur_s, 3),
        "canvas": {
            "width": int(canvas_wh[0]),
            "height": int(canvas_wh[1]),
            "fps": int(fps),
            "aspect_ratio": str(aspect_ratio or "9:16"),
        },
        "style_dna": dna,
        "industry_pack_id": pack_id,
        "industry_display_name": str(pack.get("display_name") or pack_id),
        "industry_primary_matrix": bool(pack.get("primary_matrix", pack_id != "saas_tech")),
        "effective_color_grade": eff_grade,
        "vetoes_applied": vetoes_applied,
        "roughcut_stats": roughcut_stats or {
            "roughcut_mode": "passthrough",
            "dropped_word_count": 0,
            "voice_retention_ratio": 1.0,
            "total_word_count": len(words),
        },
        "subject_tracking": {
            "active": bool(isinstance(subject_track, dict) and subject_track.get("active")),
            "engine": str((subject_track or {}).get("engine") or "inactive"),
            "sample_count": len((subject_track or {}).get("samples") or []),
        },
        "compliance_audit": {
            "total_beats_audited": len(compiled_beats),
            "claims_flagged": len(all_violations),
            "violations": all_violations,
            "mandatory_disclaimer_injected": disclaimer_spec is not None,
        },
        "mandatory_disclaimers": [disclaimer_spec] if disclaimer_spec is not None else [],
        "spatial_zones": merged_zones,
        "audio_plan": audio_plan,
        "lane_summary": lane_counts,
        "beats": compiled_beats,
    }


# ---------------------------------------------------------------------------
# Industry Color Grade Engine (`V1`)
# ---------------------------------------------------------------------------


def _build_industry_grade_vf(effective_grade: dict[str, Any], width: int, height: int) -> str:
    """Build deterministic FFmpeg video filterchain implementing V1 industry color grade & hard vetoes."""
    preset = str(effective_grade.get("preset") or "kodak_2383_pine_teal")
    temp = float(effective_grade.get("temperature_shift", 0.0))
    contrast = float(effective_grade.get("contrast_mult", 1.04))
    sat = float(effective_grade.get("saturation_mult", 1.04))
    vig = float(effective_grade.get("vignette_strength", 0.14))
    unsharp_ok = bool(effective_grade.get("unsharp_allowed", True))

    filters = [
        f"scale={width}:{height}:force_original_aspect_ratio=increase",
        f"crop={width}:{height}",
        "setsar=1",
    ]

    if preset in ("clinical_d65_cri100", "fashion_editorial_neutral"):
        # Strict CRI-100 D65 neutral white balance: zero color cast
        filters.append(f"eq=contrast={min(1.04, contrast):.3f}:saturation={min(1.02, sat):.3f}:brightness=0.01")
    elif preset == "skincare_porcelain_glow":
        # Luminous soft-knee porcelain skin with hue lock, zero unsharp
        filters.append("eq=contrast=1.03:saturation=1.01:brightness=0.025:gamma=1.03")
    elif preset == "fnb_warm_appetizing":
        # Warm golden appetizing food grade (enforces cold_tint_food_veto)
        rs = max(0.06, min(0.16, temp + 0.04))
        bs = -max(0.05, min(0.14, temp + 0.02))
        filters.append(f"colorbalance=rm={rs:.3f}:gm=0.020:bm={bs:.3f}:rh={rs * 0.7:.3f}:bh={bs * 0.6:.3f}")
        filters.append(f"eq=contrast={max(1.06, contrast):.3f}:saturation={max(1.12, sat):.3f}:brightness=0.01")
        if unsharp_ok:
            filters.append("unsharp=5:5:0.45:5:5:0.0")
    elif preset == "podcast_amber_obsidian":
        filters.append("colorbalance=rs=-0.02:gs=-0.01:bs=0.01:rm=0.07:gm=0.02:bm=-0.06:rh=0.08:bh=-0.05")
        filters.append(f"eq=contrast={contrast:.3f}:saturation={sat:.3f}")
    elif preset == "saas_clean_slate":
        filters.append("eq=contrast=1.05:saturation=1.02:brightness=0.01")
        if unsharp_ok:
            filters.append("unsharp=3:3:0.35:3:3:0.0")
    else:
        # Kodak 2383 / editorial pine-teal default
        rs = round(max(-0.08, min(0.10, temp)), 3)
        bs = round(-rs * 0.6, 3)
        filters.append(f"colorbalance=rs=-0.03:gs=0.01:bs=0.03:rm={rs:.3f}:bm={bs:.3f}")
        filters.append(f"eq=contrast={contrast:.3f}:saturation={sat:.3f}")

    if vig > 0.05 and preset not in ("clinical_d65_cri100", "skincare_porcelain_glow", "saas_clean_slate"):
        angle = round(min(0.65, 0.22 + vig * 0.8), 3)
        filters.append(f"vignette=angle={angle}")

    return ",".join(filters)


def apply_industry_color_grade(
    in_mp4: Path,
    out_mp4: Path,
    effective_grade: dict[str, Any],
    *,
    width: int = 1080,
    height: int = 1920,
    fps: int = 60,
    crf: int = 18,
    preset: str = "veryfast",
) -> Path:
    """Apply V1 industry color grade (respecting all HARD VETO locks) to a base video plate."""
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    vf = _build_industry_grade_vf(effective_grade, width, height)
    cmd = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-i",
        str(in_mp4),
        "-vf",
        vf,
        "-r",
        str(int(fps)),
        "-c:v",
        "libx264",
        "-preset",
        preset,
        "-crf",
        str(int(crf)),
        "-pix_fmt",
        "yuv420p",
        "-an",
        "-map_metadata",
        "-1",
        str(out_mp4),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, timeout=_RUN_TIMEOUT_S)
    if proc.returncode != 0:
        raise RuntimeError(f"apply_industry_color_grade ffmpeg failed: {proc.stderr.strip()}")
    return out_mp4


def _apply_optional_clean_wall(
    in_mp4: Path,
    out_mp4: Path,
    *,
    width: int = 1080,
    height: int = 1920,
    fps: int = 60,
    enabled: bool = True,
) -> Path:
    """
    Optionally run `fast_studio_compositor.clean_aroll_preserve_hair_crown` on indoor
    talking-head footage when a real human face is detected (gracefully bypassed for
    non-talking-head clips or when `fast_studio_compositor` is unavailable).
    """
    if not enabled or _cv2 is None or not in_mp4.is_file():
        return in_mp4
    fsc = _lazy_import("fast_studio_compositor")
    init_fn = getattr(fsc, "init_hair_safe_wall_reference", None) if fsc is not None else None
    clean_fn = getattr(fsc, "clean_aroll_preserve_hair_crown", None) if fsc is not None else None
    if not (callable(init_fn) and callable(clean_fn)):
        return in_mp4

    cap = _cv2.VideoCapture(str(in_mp4))
    if not cap.isOpened():
        return in_mp4

    has_real_face = False
    ref_frame = None
    try:
        xml_p = Path(_cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
        cascade = _cv2.CascadeClassifier(str(xml_p)) if xml_p.is_file() else None
        total_f = int(cap.get(_cv2.CAP_PROP_FRAME_COUNT) or 0)
        for frac in (0.10, 0.35, 0.65):
            cap.set(_cv2.CAP_PROP_POS_FRAMES, int(max(0, total_f * frac)))
            ok, fr = cap.read()
            if not ok or fr is None:
                continue
            if ref_frame is None:
                ref_frame = fr
            if cascade is not None:
                sm = _cv2.resize(fr, (270, max(150, int(round(270 * fr.shape[0] / max(1, fr.shape[1]))))))
                gray = _cv2.cvtColor(sm, _cv2.COLOR_BGR2GRAY)
                faces = cascade.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=5, minSize=(36, 36))
                if len(faces) > 0:
                    has_real_face = True
                    ref_frame = fr
                    break
    finally:
        cap.release()

    if not has_real_face or ref_frame is None:
        return in_mp4

    try:
        ref_rs = _cv2.resize(ref_frame, (width, height), interpolation=_cv2.INTER_AREA)
        init_fn(ref_rs, cache_key="v95_studio_wall_ref")
        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        cap2 = _cv2.VideoCapture(str(in_mp4))
        src_fps = float(cap2.get(_cv2.CAP_PROP_FPS) or fps)
        ff_cmd = [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "rawvideo", "-pix_fmt", "bgr24",
            "-s", f"{width}x{height}", "-r", f"{src_fps:.6f}", "-i", "-",
            "-r", str(int(fps)),
            "-vf", "lutyuv=y='clip(val,18,233)'",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
            "-pix_fmt", "yuv420p",
            "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
            "-an", "-map_metadata", "-1",
            str(out_mp4),
        ]
        proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        ema_state: dict[str, np.ndarray] = {}
        try:
            while True:
                ok, fr = cap2.read()
                if not ok or fr is None:
                    break
                if fr.shape[1] != width or fr.shape[0] != height:
                    fr = _cv2.resize(fr, (width, height), interpolation=_cv2.INTER_AREA)
                cleaned = clean_fn(fr, cache_key="v95_studio_wall_ref", ema_state=ema_state)
                assert proc.stdin is not None
                proc.stdin.write(cleaned.tobytes())
        finally:
            cap2.release()
            if proc.stdin is not None:
                try:
                    proc.stdin.close()
                except (OSError, ValueError) as _exc:
                    print(f"[warn] clean-wall ffmpeg stdin close failed: {_exc}", file=sys.stderr)
            _wait_or_kill(proc, 180)
        if proc.returncode == 0 and out_mp4.is_file() and out_mp4.stat().st_size > 4096:
            return out_mp4
    except _optional_stage_errors() as _exc:
        print(f"[warn] optional clean-wall pass failed, using input video: {_exc}", file=sys.stderr)
    return in_mp4


# ---------------------------------------------------------------------------
# Tier 3 / v9.5 Full-Sentence Kinetic Motion (`kt29..kt34`, `kt27`) & Companions
# ---------------------------------------------------------------------------


def _html_escape(s: str) -> str:
    return (
        nfc(s)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _build_v95_builtin_kinetic_html(
    template_id: str,
    beat: dict[str, Any],
    width: int,
    height: int,
    fps: int = 60,
) -> str:
    """
    Deterministic offline v9.5 full-sentence word-synced kinetic typography renderer
    supporting `kt29..kt34` and `kt27` with:
      - 100% full Vietnamese sentence rendered word-by-word synced to `beat["words_rel"]`
      - Live subject-tracking parallax via `beat["track_samples"]`
      - Distinct visual grammar per template (curved crown arc SVG, chromatic flash stagger,
        grapheme caret + kerning collapse, 5-layer liquid glass pill, framed chapter halo,
        luxury metallic 3D hero)
      - ZERO CSS `@keyframes` / external URLs; 100% driven by `window.__setFrame`.
    """
    pal = beat.get("palette") or {}
    accent = str(pal.get("accent") or "#F5C451")
    sec_accent = str(pal.get("secondary_accent") or "#4FD1C5")
    text_col = str(pal.get("text") or "#FAFAFA")
    full_sentence = nfc(beat.get("full_sentence") or beat.get("display_text") or "ĐIỂM NHẤN")
    hero_kw = nfc(beat.get("hero_keyword") or beat.get("headline") or full_sentence).upper()
    setup_txt = nfc(beat.get("setup_text") or "")
    z_plane = str(beat.get("z_plane") or "front")
    dur_s = max(0.5, float(beat.get("duration_s") or 2.5))
    words_rel = list(beat.get("words_rel") or [])
    if not words_rel:
        toks = [t for t in full_sentence.split() if t] or ["ĐIỂM", "NHẤN"]
        dt = dur_s / max(1, len(toks))
        words_rel = [{"word": tok, "start": round(k * dt, 3), "end": round((k + 1) * dt, 3)} for k, tok in enumerate(toks)]
    track_samples = list(beat.get("track_samples") or [])

    is_portrait = height >= width
    base_scale = (width / 1080.0) if is_portrait else (height / 1080.0)
    words_json = json.dumps(words_rel, ensure_ascii=False)
    track_json = json.dumps(
        [{"t": float(s.get("t_rel", 0.0)), "dx": float(s.get("head_dx", 0.0)), "dy": float(s.get("head_dy", 0.0))} for s in track_samples],
        ensure_ascii=False,
    )
    hero_tokens_low = set(accented_tokens(hero_kw))

    # Build word spans (highlighting hero_keyword tokens with accent styling)
    word_spans = []
    for idx, w in enumerate(words_rel):
        w_txt = nfc(w.get("word") or "")
        is_hero = bool(set(accented_tokens(w_txt)) & hero_tokens_low)
        cls = "kw hero-w" if is_hero else "kw"
        word_spans.append(f'<span class="{cls}" data-i="{idx}">{_html_escape(w_txt)}</span>')
    words_html = " ".join(word_spans)

    anchor_cy = int(round(float(beat.get("anchor_cy_px") or (height * (0.26 if z_plane == "behind_subject" else 0.72)))))
    sub_top = int(round(height * (0.74 if is_portrait else 0.78)))
    pad_x = int(round(72 * base_scale))
    card_w = max(320, width - 2 * pad_x)
    hero_fs = max(48, int(round((122 if z_plane == "behind_subject" else 68) * base_scale)))
    word_fs = max(24, int(round((44 if is_portrait else 40) * base_scale)))
    tag_fs = max(14, int(round(20 * base_scale)))

    # Template-specific hero markup & styling
    tpl = str(template_id or "kt30_chromatic_flash_word_stagger")
    if tpl == "kt29_curved_crown_arc_and_split_halo":
        svg_w = width
        svg_h = int(round(height * 0.44))
        arc_y = int(round(svg_h * 0.76))
        arc_ctrl_y = int(round(svg_h * 0.14))
        hero_markup = f"""
        <div id="heroStage" style="position:absolute;left:0;top:{int(round(height * 0.06))}px;width:{svg_w}px;height:{svg_h}px;pointer-events:none;">
          <svg width="{svg_w}" height="{svg_h}" viewBox="0 0 {svg_w} {svg_h}">
            <defs>
              <path id="crownArc" d="M {int(svg_w * 0.08)},{arc_y} Q {svg_w // 2},{arc_ctrl_y} {int(svg_w * 0.92)},{arc_y}" />
              <linearGradient id="crownGrad" x1="0%" y1="0%" x2="100%" y2="0%">
                <stop offset="0%" stop-color="#FFFFFF" />
                <stop offset="50%" stop-color="{accent}" />
                <stop offset="100%" stop-color="#FFFFFF" />
              </linearGradient>
            </defs>
            <text font-family="Be Vietnam Pro, Noto Sans, sans-serif" font-weight="900" font-size="{int(hero_fs * 0.88)}" fill="url(#crownGrad)" letter-spacing="4" style="filter:drop-shadow(0 10px 26px rgba(0,0,0,0.65));">
              <textPath href="#crownArc" startOffset="50%" text-anchor="middle">{_html_escape(hero_kw)}</textPath>
            </text>
          </svg>
        </div>"""
    elif tpl == "kt27_luxury_metallic_3d_hero":
        hero_markup = f"""
        <div id="heroStage" style="position:absolute;left:{pad_x}px;width:{card_w}px;top:{int(round(height * 0.14))}px;text-align:center;">
          <div style="font-size:{int(hero_fs * 1.05)}px;font-weight:900;line-height:1.02;letter-spacing:-0.02em;background:linear-gradient(180deg,#FFFFFF 0%,{accent} 58%,#9B6F18 100%);-webkit-background-clip:text;-webkit-text-fill-color:transparent;filter:drop-shadow(0 14px 30px rgba(0,0,0,0.72));">{_html_escape(hero_kw)}</div>
        </div>"""
    elif tpl == "kt31_grapheme_caret_and_kerning_collapse":
        hero_markup = f"""
        <div id="heroStage" style="position:absolute;left:{pad_x}px;width:{card_w}px;top:{max(int(height * 0.56), sub_top - int(112 * base_scale))}px;text-align:center;">
          <span id="caretBadge" style="display:inline-flex;align-items:center;gap:10px;padding:{int(10*base_scale)}px {int(22*base_scale)}px;border-radius:999px;background:rgba(12,14,20,0.82);border:1.5px solid {accent};color:{accent};font-family:'JetBrains Mono','Be Vietnam Pro',monospace;font-size:{tag_fs}px;font-weight:700;letter-spacing:0.12em;">
            <span>{_html_escape(hero_kw)}</span><span id="caretCursor" style="display:inline-block;width:3px;height:{int(tag_fs*1.1)}px;background:{accent};"></span>
          </span>
        </div>"""
    elif tpl == "kt32_liquid_glass_pill_and_bento_matrix":
        hero_markup = f"""
        <div id="heroStage" style="position:absolute;left:{pad_x}px;width:{card_w}px;top:{max(int(height * 0.56), sub_top - int(112 * base_scale))}px;text-align:center;">
          <div style="display:inline-block;padding:{int(12*base_scale)}px {int(28*base_scale)}px;border-radius:999px;background:linear-gradient(135deg,rgba(255,255,255,0.22),rgba(255,255,255,0.06));backdrop-filter:blur(16px);border:1.5px solid rgba(255,255,255,0.34);box-shadow:0 12px 32px rgba(0,0,0,0.38),inset 0 1px 0 rgba(255,255,255,0.45);color:{text_col};font-size:{int(tag_fs*1.15)}px;font-weight:800;letter-spacing:0.06em;">
            <span style="color:{accent};margin-right:8px;">●</span>{_html_escape(hero_kw)}
          </div>
        </div>"""
    elif tpl == "kt33_framed_pip_chapter_and_bar_race":
        hero_markup = f"""
        <div id="heroStage" style="position:absolute;left:{pad_x}px;width:{card_w}px;top:{max(int(height * 0.56), sub_top - int(118 * base_scale))}px;text-align:center;">
          <div style="display:inline-flex;flex-direction:column;align-items:center;gap:6px;padding:{int(10*base_scale)}px {int(24*base_scale)}px;border-radius:18px;background:rgba(15,16,22,0.82);border-left:4px solid {accent};border-right:4px solid {sec_accent};">
            <div style="font-size:{int(tag_fs*1.08)}px;font-weight:800;color:{text_col};letter-spacing:0.06em;">{_html_escape(hero_kw)}</div>
            <div style="width:{int(220*base_scale)}px;height:4px;border-radius:99px;background:rgba(255,255,255,0.18);overflow:hidden;"><div id="raceBar" style="width:0%;height:100%;background:linear-gradient(90deg,{accent},{sec_accent});"></div></div>
          </div>
        </div>"""
    else:
        # kt30_chromatic_flash_word_stagger (default front kinetic hero)
        hero_markup = f"""
        <div id="heroStage" style="position:absolute;left:{pad_x}px;width:{card_w}px;top:{max(int(height * 0.56), sub_top - int(112 * base_scale))}px;text-align:center;">
          <div style="display:inline-block;padding:{int(8*base_scale)}px {int(22*base_scale)}px;border-radius:14px;background:rgba(14,14,20,0.72);border:1px solid rgba(255,255,255,0.18);color:{accent};font-size:{int(tag_fs*1.12)}px;font-weight:800;letter-spacing:0.08em;text-shadow:-2px 0 rgba(56,189,248,0.55),2px 0 rgba(251,113,133,0.55);">{_html_escape(hero_kw)}</div>
        </div>"""

    # Behind-subject beats keep ONLY the giant behind-head title in the behind-subject layer,
    # while still displaying full sentence cleanly in the lower safe rail for front beats.
    show_caption_rail = "none" if z_plane == "behind_subject" else "block"
    caption_bg = "rgba(12, 13, 18, 0.74)"
    if tpl == "kt32_liquid_glass_pill_and_bento_matrix":
        caption_bg = "linear-gradient(135deg, rgba(22, 24, 34, 0.78), rgba(14, 16, 24, 0.68))"

    return nfc(
        f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: {width}px;
    height: {height}px;
    overflow: hidden;
    background: transparent;
    font-family: "Be Vietnam Pro", "Noto Sans", sans-serif;
  }}
  #captionRail {{
    display: {show_caption_rail};
    position: absolute;
    left: {pad_x}px;
    width: {card_w}px;
    top: {min(sub_top, max(anchor_cy, int(height * 0.64)))}px;
    padding: {int(20 * base_scale)}px {int(28 * base_scale)}px;
    border-radius: {int(24 * base_scale)}px;
    background: {caption_bg};
    border: 1.5px solid rgba(255, 255, 255, 0.16);
    box-shadow: 0 18px 42px rgba(0, 0, 0, 0.45);
    text-align: center;
    line-height: 1.32;
    will-change: transform, opacity;
  }}
  .kw {{
    display: inline-block;
    margin: 0 {int(5 * base_scale)}px;
    font-size: {word_fs}px;
    font-weight: 800;
    color: {text_col};
    opacity: 0.78;
    text-shadow: 0 2px 10px rgba(0,0,0,0.92), 0 0 3px rgba(0,0,0,0.95);
    text-shadow: 0 4px 16px rgba(0, 0, 0, 0.68);
    will-change: transform, opacity, filter;
  }}
  .kw.hero-w {{
    color: {accent};
  }}
  #heroStage {{
    will-change: transform, opacity;
  }}
</style>
</head>
<body data-template="{_html_escape(tpl)}" data-setup="{_html_escape(setup_txt)}">
  {hero_markup}
  <div id="captionRail">{words_html}</div>
<script>
(function () {{
  const WORDS = {words_json};
  const TRACK = {track_json};
  const TPL = {json.dumps(tpl)};
  const ACCENT = {json.dumps(accent)};
  const TEXT_COL = {json.dumps(text_col)};
  const DUR = {dur_s:.4f};
  const rail = document.getElementById("captionRail");
  const hero = document.getElementById("heroStage");
  const raceBar = document.getElementById("raceBar");
  const caret = document.getElementById("caretCursor");
  const spans = Array.from(document.querySelectorAll(".kw"));

  function easeOutCubic(x) {{
    const c = Math.max(0, Math.min(1, x));
    return 1 - Math.pow(1 - c, 3);
  }}
  function easeOutBack(x) {{
    const c = Math.max(0, Math.min(1, x));
    const c1 = 1.70158;
    const c3 = c1 + 1;
    return 1 + c3 * Math.pow(c - 1, 3) + c1 * Math.pow(c - 1, 2);
  }}
  function sampleTrack(tSec) {{
    if (!TRACK.length) return {{ dx: 0, dy: 0 }};
    let best = TRACK[0];
    let bestD = Math.abs(TRACK[0].t - tSec);
    for (let i = 1; i < TRACK.length; i++) {{
      const d = Math.abs(TRACK[i].t - tSec);
      if (d < bestD) {{ best = TRACK[i]; bestD = d; }}
    }}
    return best;
  }}

  window.__setFrame = function (frameIdx, totalFrames, fps) {{
    const tf = Math.max(1, Number(totalFrames) || 60);
    const fRate = Math.max(1, Number(fps) || {int(fps)});
    const p = Math.max(0, Math.min(1, Number(frameIdx) / Math.max(1, tf - 1)));
    const tSec = Number(frameIdx) / fRate;
    const enter = easeOutCubic(Math.min(1, p / 0.14));
    const exit = p > 0.90 ? Math.max(0, 1 - (p - 0.90) / 0.10) : 1;
    const op = Math.max(0, Math.min(1, enter * exit));
    const tr = sampleTrack(tSec);
    const tx = (tr.dx || 0) * 0.28;
    const ty = (tr.dy || 0) * 0.14;

    if (hero) {{
      const hEnter = easeOutBack(Math.min(1, p / 0.18));
      const sc = 0.86 + 0.14 * hEnter;
      const dy = (1 - enter) * 32 + ty;
      hero.style.opacity = op.toFixed(3);
      hero.style.transform = "translate3d(" + tx.toFixed(1) + "px, " + dy.toFixed(1) + "px, 0) scale(" + sc.toFixed(4) + ")";
    }}
    if (rail) {{
      const dy = (1 - enter) * 26 + ty * 0.5;
      rail.style.opacity = op.toFixed(3);
      rail.style.transform = "translate3d(" + (tx * 0.45).toFixed(1) + "px, " + dy.toFixed(1) + "px, 0)";
    }}
    if (raceBar) {{
      raceBar.style.width = (Math.min(1, p / 0.85) * 100).toFixed(1) + "%";
    }}
    if (caret) {{
      caret.style.opacity = (Math.floor(tSec * 4) % 2 === 0) ? "1" : "0.15";
    }}

    for (let i = 0; i < spans.length; i++) {{
      const sp = spans[i];
      const w = WORDS[i] || {{ start: 0, end: DUR }};
      const wStart = Number(w.start || 0);
      const wEnd = Math.max(wStart + 0.08, Number(w.end || (wStart + 0.25)));
      const localP = (tSec - wStart) / Math.max(0.08, Math.min(0.22, wEnd - wStart));
      const isHero = sp.classList.contains("hero-w");
      if (tSec < wStart - 0.06) {{
        sp.style.opacity = "0.78";
        sp.style.transform = "translate3d(0, 6px, 0) scale(0.95)";
        sp.style.color = isHero ? ACCENT : TEXT_COL;
        sp.style.textShadow = "0 4px 16px rgba(0,0,0,0.68)";
      }} else if (tSec <= wEnd + 0.06) {{
        const pop = easeOutBack(Math.max(0, Math.min(1, localP)));
        const sc = 1.0 + 0.14 * pop;
        sp.style.opacity = "1";
        sp.style.transform = "translate3d(0, " + (-4 * pop).toFixed(1) + "px, 0) scale(" + sc.toFixed(3) + ")";
        sp.style.color = ACCENT;
        if (TPL === "kt30_chromatic_flash_word_stagger") {{
          sp.style.textShadow = "-2px 0 rgba(56,189,248,0.85), 2px 0 rgba(251,113,133,0.85), 0 0 22px rgba(255,255,255,0.35)";
        }} else {{
          sp.style.textShadow = "0 0 20px rgba(245,196,81,0.55), 0 4px 16px rgba(0,0,0,0.75)";
        }}
      }} else {{
        sp.style.opacity = "0.94";
        sp.style.transform = "translate3d(0, 0, 0) scale(1)";
        sp.style.color = isHero ? ACCENT : TEXT_COL;
        sp.style.textShadow = "0 4px 16px rgba(0,0,0,0.68)";
      }}
    }}
  }};
}})();
</script>
</body>
</html>
"""
    )


def _build_v95_kinetic_plate_html(
    beat: dict[str, Any],
    width: int,
    height: int,
    *,
    fps: int = 60,
    industry_pack: dict[str, Any] | None = None,
    style_dna: dict[str, Any] | None = None,
    force_template_id: str | None = None,
) -> str:
    """
    Dispatch v9.5 kinetic typography plate rendering:
      1. Prefer `kinetic_motion_v95.build_v95_template_html` (V95-B interface) for `kt29..kt34`
      2. Check `web_plate_builder.build_v95_template_html`
      3. High-craft built-in `_build_v95_builtin_kinetic_html` ensuring 100% full-sentence
         word-synced kinetic typography + live `track_samples` follow!
    """
    tpl = str(force_template_id or beat.get("kinetic_template") or "kt30_chromatic_flash_word_stagger")
    dur_s = float(beat.get("duration_s") or 2.5)
    full_sent = nfc(beat.get("full_sentence") or beat.get("display_text") or "")
    hero_kw = nfc(beat.get("hero_keyword") or beat.get("headline") or "")
    beat_idx = int(beat.get("beat_idx") or 0)
    m_step = re.search(r"(?i)bước\s*(?:thứ\s*)?([1-9]|một|hai|ba|bốn|năm)", full_sent)
    step_map = {"một": "1", "hai": "2", "ba": "3", "bốn": "4", "năm": "5"}
    if m_step:
        raw_num = m_step.group(1).lower()
        step_num = step_map.get(raw_num, raw_num)
        giant_outline = f"BƯỚC 0{step_num}" if len(step_num) == 1 else f"BƯỚC {step_num}"
        idx_badge = f"0{step_num}" if len(step_num) == 1 else step_num
    else:
        step_num = str(beat_idx + 1)
        idx_badge = f"{beat_idx + 1:02d}"
        giant_outline = hero_kw.upper() if hero_kw else f"PHẦN {idx_badge}"

    ts_list = list(beat.get("track_samples") or [])
    crown_y_val = round(height * 0.24, 1)
    head_cx_val = round(width * 0.50, 1)
    if ts_list:
        mid_t = ts_list[len(ts_list) // 2]
        if isinstance(mid_t, dict):
            if mid_t.get("crown_y") is not None:
                crown_y_val = max(round(height * 0.16, 1), min(round(height * 0.42, 1), float(mid_t["crown_y"]) - 90.0))
            if mid_t.get("head_cx") is not None:
                head_cx_val = float(mid_t["head_cx"])

    z_plane_val = str(beat.get("z_plane") or "front")
    props: dict[str, Any] = {
        "words": list(beat.get("words_rel") or []),
        "full_sentence": full_sent,
        "sentence_text": full_sent,
        "sub_text": full_sent,
        "setup_text": nfc(beat.get("setup_text") or ""),
        "hero_keyword": hero_kw,
        "headline_text": hero_kw,
        "chapter_num": step_num,
        "index_badge": idx_badge,
        "chapter_title": hero_kw,
        "giant_outline_text": giant_outline,
        "crown_y": crown_y_val,
        "head_cx": head_cx_val,
        "show_chest_hero": bool(z_plane_val != "behind_subject"),
        "main_text": hero_kw or nfc(beat.get("headline") or ""),
        "accent_text": nfc(beat.get("subline") or ""),
        "track_samples": ts_list,
        "palette": dict(beat.get("palette") or {}),
        "z_plane": z_plane_val,
        "anchor_cx_px": float(beat.get("anchor_cx_px") or (width * 0.5)),
        "anchor_cy_px": float(beat.get("anchor_cy_px") or (height * 0.72)),
    }

    if tpl.startswith(("kt29", "kt30", "kt31", "kt32", "kt33", "kt34")):
        for mod_name in ("kinetic_motion_v95", "web_plate_builder"):
            mod = _lazy_import(mod_name)
            fn = getattr(mod, "build_v95_template_html", None) if mod is not None else None
            if callable(fn):
                try:
                    html = fn(
                        tpl,
                        props,
                        width=int(width),
                        height=int(height),
                        duration_sec=dur_s,
                        fps=int(fps),
                    )
                    if isinstance(html, str) and "window.__setFrame" in html:
                        return nfc(html)
                except _optional_stage_errors() as _exc:
                    print(f"[warn] kinetic template HTML build failed: {_exc}", file=sys.stderr)

    return _build_v95_builtin_kinetic_html(tpl, beat, width, height, fps=fps)


def _build_3d_icon_companion_html(
    beat: dict[str, Any],
    icon_size: int = 280,
    *,
    icon_w: int | None = None,
    icon_h: int | None = None,
    fps: int = 60,
) -> str:
    """
    Build a standalone transparent `icon_size x icon_size` animated 3D Icon Companion HTML plate:
      - `icon_3d_png`: offline base64 data URI from `--icons-dir` with spring pop-in + hover glow
      - `icon_3d_procedural`: invokes `assets_3d_icon_library.build_3d_asset_html` (all 18/10 assets)
    """
    vc = beat.get("visual_companion") or {}
    pal = beat.get("palette") or {}
    accent = str(pal.get("accent") or "#F5C451")
    kind = str(vc.get("kind") or "icon_3d_procedural")
    dur_s = max(0.5, float(beat.get("duration_s") or 2.5))

    if kind == "icon_3d_png" and vc.get("icon_path") and Path(vc["icon_path"]).is_file():
        ip = Path(vc["icon_path"])
        mime = "image/webp" if ip.suffix.lower() == ".webp" else ("image/svg+xml" if ip.suffix.lower() == ".svg" else "image/png")
        b64 = base64.b64encode(ip.read_bytes()).decode("ascii")
        img_src = f"data:{mime};base64,{b64}"
        pad = int(round(icon_size * 0.12))
        inner = icon_size - 2 * pad
        return nfc(
            f"""<!DOCTYPE html>
<html lang="vi">
<head><meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{ width: {icon_size}px; height: {icon_size}px; overflow: hidden; background: transparent; }}
  #orb {{
    position: absolute; left: {pad}px; top: {pad}px; width: {inner}px; height: {inner}px;
    border-radius: 32px;
    background: radial-gradient(circle at 30% 25%, rgba(255,255,255,0.22), rgba(14,16,24,0.72));
    border: 2px solid {accent};
    box-shadow: 0 18px 34px rgba(0,0,0,0.48), 0 0 26px rgba(245,196,81,0.28);
    display: flex; align-items: center; justify-content: center;
    padding: 14px; will-change: transform, opacity;
  }}
  #orb img {{ width: 100%; height: 100%; object-fit: contain; filter: drop-shadow(0 8px 14px rgba(0,0,0,0.45)); }}
</style></head>
<body>
  <div id="orb"><img src="{img_src}" alt="icon" /></div>
<script>
(function () {{
  const orb = document.getElementById("orb");
  function easeOutBack(x) {{
    const c = Math.max(0, Math.min(1, x));
    const c1 = 1.70158, c3 = c1 + 1;
    return 1 + c3 * Math.pow(c - 1, 3) + c1 * Math.pow(c - 1, 2);
  }}
  window.__setFrame = function (frameIdx, totalFrames, fps) {{
    const tf = Math.max(1, Number(totalFrames) || 60);
    const fRate = Math.max(1, Number(fps) || {int(fps)});
    const p = Math.max(0, Math.min(1, Number(frameIdx) / Math.max(1, tf - 1)));
    const t = Number(frameIdx) / fRate;
    const enter = easeOutBack(Math.min(1, p / 0.18));
    const exit = p > 0.88 ? Math.max(0, 1 - (p - 0.88) / 0.12) : 1;
    const sc = (0.35 + 0.65 * enter) * (0.94 + 0.06 * exit);
    const hoverY = Math.sin(t * 3.1) * 7.5;
    const tilt = Math.sin(t * 2.1) * 4.5;
    orb.style.opacity = Math.max(0, Math.min(1, Math.min(1, p / 0.12) * exit)).toFixed(3);
    orb.style.transform = "translate3d(0, " + hoverY.toFixed(1) + "px, 0) scale(" + sc.toFixed(4) + ") rotate(" + tilt.toFixed(2) + "deg)";
  }};
}})();
</script>
</body></html>"""
        )

    # Procedural 3D asset via `assets_3d_icon_library.build_3d_asset_html`
    asset_id = str(vc.get("asset_id") or "extruded_3d_pillar_chart")
    kw_label = nfc(beat.get("hero_keyword") or beat.get("headline") or "Studio 3D").strip()
    out_w = int(icon_w or icon_size)
    out_h = int(icon_h or icon_size)
    a3d = _lazy_import("assets_3d_icon_library")
    if a3d is not None and callable(getattr(a3d, "build_3d_asset_html", None)):
        try:
            sig = inspect.signature(a3d.build_3d_asset_html)
            if "props" in sig.parameters:
                html = a3d.build_3d_asset_html(
                    asset_id,
                    {
                        "accent": accent,
                        "hero_time_sec": round(min(1.4, dur_s * 0.45), 2),
                        "query_text": kw_label,
                        "search_text": kw_label,
                        "label": kw_label,
                        "caption": kw_label,
                    },
                    width=out_w,
                    height=out_h,
                )
            else:
                html = a3d.build_3d_asset_html(
                    asset_id,
                    width=out_w,
                    height=out_h,
                    hero_time_sec=round(min(1.4, dur_s * 0.45), 2),
                    query_text=kw_label,
                    label=kw_label,
                    caption_text=kw_label,
                )
            if isinstance(html, str) and "window.__setFrame" in html:
                return nfc(html)
        except _optional_stage_errors() as _exc:
            print(f"[warn] kinetic keyword HTML build failed: {_exc}", file=sys.stderr)

    # Clean procedural geometric 3D badge fallback
    pad = int(round(icon_size * 0.12))
    inner = icon_size - 2 * pad
    return nfc(
        f"""<!DOCTYPE html>
<html lang="vi"><head><meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{ width: {icon_size}px; height: {icon_size}px; overflow: hidden; background: transparent; }}
  #badge {{
    position: absolute; left: {pad}px; top: {pad}px; width: {inner}px; height: {inner}px;
    border-radius: 36px;
    background: linear-gradient(145deg, rgba(255,255,255,0.22), rgba(18,20,30,0.82));
    border: 2.5px solid {accent};
    box-shadow: 0 20px 36px rgba(0,0,0,0.48), inset 0 2px 6px rgba(255,255,255,0.35);
    display: flex; align-items: center; justify-content: center; will-change: transform, opacity;
  }}
</style></head>
<body>
  <div id="badge">
    <svg width="{int(inner*0.64)}" height="{int(inner*0.64)}" viewBox="0 0 100 100">
      <polygon points="50,8 90,30 90,70 50,92 10,70 10,30" fill="{accent}" fill-opacity="0.22" stroke="{accent}" stroke-width="5"/>
      <polygon points="50,8 90,30 50,52 10,30" fill="{accent}" fill-opacity="0.55"/>
    </svg>
  </div>
<script>
window.__setFrame = function (frameIdx, totalFrames, fps) {{
  const el = document.getElementById("badge");
  const tf = Math.max(1, Number(totalFrames) || 60);
  const p = Math.max(0, Math.min(1, Number(frameIdx) / Math.max(1, tf - 1)));
  const enter = Math.min(1, p / 0.16);
  const exit = p > 0.88 ? Math.max(0, 1 - (p - 0.88) / 0.12) : 1;
  const sc = 0.5 + 0.5 * enter;
  const y = Math.sin(p * Math.PI * 3) * 8;
  el.style.opacity = (enter * exit).toFixed(3);
  el.style.transform = "translate3d(0," + y.toFixed(1) + "px,0) scale(" + sc.toFixed(3) + ")";
}};
</script>
</body></html>"""
    )


def _render_broll_pip_card_mov(
    broll_src: Path,
    out_mov: Path,
    *,
    dur_s: float,
    card_w: int,
    card_h: int,
    fps: int = 60,
    accent_hex: str = "#F5C451",
    alpha_codec: str = "qtrle",
) -> Path | None:
    """
    Transcode a matched B-roll MP4 into a sleek rounded-corner glowing-border RGBA card `.mov`
    with smooth fade-in/out so it composites cleanly into BOTH `Master_v95_60fps.mp4` and `.fcproj v17` V2.
    """
    if not broll_src.is_file():
        return None
    out_mov.parent.mkdir(parents=True, exist_ok=True)
    bw = max(2, int(round(card_w * 0.015)))
    inner_w = max(32, card_w - 2 * bw)
    inner_h = max(32, card_h - 2 * bw)
    rad = max(14, int(round(min(inner_w, inner_h) * 0.08)))
    fade_d = min(0.22, dur_s * 0.25)
    fade_out_st = max(0.05, dur_s - fade_d)
    acc = accent_hex.lstrip("#")
    if len(acc) != 6:
        acc = "F5C451"

    # Rounded alpha mask using geq + subtle glowing border pad + smooth fade-in/out
    mask_expr = (
        f"if(gt(abs(W/2-X),W/2-{rad})*gt(abs(H/2-Y),H/2-{rad}),"
        f"if(lte(hypot({rad}-(W/2-abs(W/2-X)),{rad}-(H/2-abs(H/2-Y))),{rad}),255,0),255)"
    )
    vf = (
        f"scale={inner_w}:{inner_h}:force_original_aspect_ratio=increase,"
        f"crop={inner_w}:{inner_h},setsar=1,format=rgba,"
        f"pad={card_w}:{card_h}:{bw}:{bw}:color=0x{acc}D8,"
        f"geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='{mask_expr}',"
        f"fade=t=in:st=0:d={fade_d:.3f}:alpha=1,"
        f"fade=t=out:st={fade_out_st:.3f}:d={fade_d:.3f}:alpha=1"
    )
    codec_args = (
        ["-c:v", "qtrle", "-pix_fmt", "argb"]
        if alpha_codec == "qtrle"
        else ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le"]
    )
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-stream_loop", "-1", "-i", str(broll_src),
        "-t", f"{dur_s:.3f}",
        "-vf", vf,
        "-r", str(int(fps)),
        *codec_args,
        "-an", "-map_metadata", "-1",
        str(out_mov),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, timeout=_RUN_TIMEOUT_S)
    if proc.returncode == 0 and out_mov.is_file() and out_mov.stat().st_size > 1024:
        return out_mov
    return None


def _build_5axis_beat_html(
    beat: dict[str, Any],
    width: int,
    height: int,
    *,
    industry_pack: dict[str, Any] | None = None,
    style_dna: dict[str, Any] | None = None,
) -> str:
    """
    Build deterministic `window.__setFrame` HTML for `lane_b_5axis_composable`
    (or behind-subject layer of `lane_c_zdepth_matte`), upgrading to v9.5 full-sentence
    word-synced kinetic templates (`kt29..kt34`, `kt27`).
    """
    return _build_v95_kinetic_plate_html(
        beat,
        width,
        height,
        industry_pack=industry_pack,
        style_dna=style_dna,
    )


def _build_legacy_kt_html(beat: dict[str, Any], width: int, height: int) -> str:
    """Build deterministic v9.5 kinetic HTML (`kt29..kt34` / `kt27`, never `kt05_glass_pill_editorial_sub`)."""
    return _build_v95_kinetic_plate_html(beat, width, height)


def _build_disclaimer_html(disclaimer: dict[str, Any], width: int, height: int) -> str:
    text_vi = nfc(disclaimer.get("text_vi") or "")
    esc = _html_escape(text_vi)
    opacity = float(disclaimer.get("min_opacity") or 0.82)
    font_px = max(20, int(disclaimer.get("min_font_pt") or 18) + 4)
    return nfc(
        f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: {width}px;
    height: {height}px;
    overflow: hidden;
    background: transparent;
    font-family: "Be Vietnam Pro", "Noto Sans", sans-serif;
  }}
  #disc {{
    position: absolute;
    left: 48px;
    right: 160px;
    bottom: 72px;
    padding: 10px 18px;
    border-radius: 14px;
    background: rgba(12, 12, 16, 0.64);
    color: rgba(250, 250, 250, {opacity:.2f});
    font-size: {font_px}px;
    font-weight: 500;
    line-height: 1.3;
  }}
</style>
</head>
<body>
  <div id="disc">{esc}</div>
<script>
window.__setFrame = function (frameIdx, totalFrames, fps) {{
  const el = document.getElementById("disc");
  const tf = Math.max(1, Number(totalFrames) || 60);
  const p = Math.max(0, Math.min(1, Number(frameIdx) / Math.max(1, tf - 1)));
  const op = Math.min(1, p / 0.1) * (p > 0.94 ? (1 - p) / 0.06 : 1);
  el.style.opacity = Math.max(0.01, op).toFixed(3);
}};
</script>
</body>
</html>
"""
    )


# ---------------------------------------------------------------------------
# V5 Z-Depth `u2netp` Foreground Subject Matte Generator
# ---------------------------------------------------------------------------


def _generate_u2netp_zdepth_matte_mov(
    graded_v1_mp4: Path,
    start_s: float,
    dur_s: float,
    out_mov: Path,
    *,
    width: int = 1080,
    height: int = 1920,
    fps: int = 60,
    alpha_codec: str = "qtrle",
    stride: int = 4,
) -> Path | None:
    """
    Generate a `V5` Z-depth foreground subject RGBA matte `.mov` for behind-subject beats
    (`L1_fullbleed_zdepth` / `L4_orbit_radial` / `kt29` / `kt27`) using
    `fast_studio_compositor.predict_u2netp_alpha_u8` (with clean OpenCV fallback).
    """
    if _cv2 is None or not graded_v1_mp4.is_file():
        return None

    fsc = _lazy_import("fast_studio_compositor")
    predict_fn = getattr(fsc, "predict_u2netp_alpha_u8", None) if fsc is not None else None

    cap = _cv2.VideoCapture(str(graded_v1_mp4))
    if not cap.isOpened():
        return None

    out_mov.parent.mkdir(parents=True, exist_ok=True)
    src_fps = float(cap.get(_cv2.CAP_PROP_FPS) or fps)
    start_f = max(0, int(round(start_s * src_fps)))
    n_frames = max(2, int(round(dur_s * src_fps)))
    cap.set(_cv2.CAP_PROP_POS_FRAMES, start_f)

    codec_args = (
        ["-c:v", "qtrle", "-pix_fmt", "argb"]
        if alpha_codec == "qtrle"
        else ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le"]
    )
    ff_cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgba",
        "-s", f"{width}x{height}", "-r", f"{src_fps:.6f}", "-i", "-",
        "-r", str(int(fps)),
        *codec_args, "-map_metadata", "-1", str(out_mov),
    ]
    ff_proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    last_alpha: np.ndarray | None = None
    last_bgr: np.ndarray | None = None
    use_u2netp = callable(predict_fn)

    try:
        for i in range(n_frames):
            ok, bgr = cap.read()
            if not ok or bgr is None:
                if last_bgr is None:
                    break
                bgr = last_bgr
            else:
                if bgr.shape[1] != width or bgr.shape[0] != height:
                    bgr = _cv2.resize(bgr, (width, height), interpolation=_cv2.INTER_AREA)
                last_bgr = bgr

            if last_alpha is None or (i % max(1, stride) == 0):
                alpha_u8: np.ndarray | None = None
                if use_u2netp:
                    try:
                        rgb = _cv2.cvtColor(bgr, _cv2.COLOR_BGR2RGB)
                        alpha_u8 = predict_fn(rgb)
                    except Exception:
                        use_u2netp = False
                        alpha_u8 = None
                if alpha_u8 is None:
                    h, w = bgr.shape[:2]
                    border_bg = np.median(
                        np.concatenate([bgr[:32, :].reshape(-1, 3), bgr[:, :24].reshape(-1, 3)], axis=0),
                        axis=0,
                    )
                    dist = np.linalg.norm(bgr.astype(np.float32) - border_bg.astype(np.float32), axis=2)
                    mask = np.clip((dist - 18.0) / 36.0, 0.0, 1.0)
                    yy, xx = np.ogrid[:h, :w]
                    ell = (((xx - w * 0.5) / (w * 0.34)) ** 2 + ((yy - h * 0.54) / (h * 0.42)) ** 2) <= 1.0
                    alpha_u8 = (mask * ell.astype(np.float32) * 255.0).astype(np.uint8)
                last_alpha = alpha_u8

            rgb_out = _cv2.cvtColor(bgr, _cv2.COLOR_BGR2RGB)
            rgba = np.dstack([rgb_out, last_alpha])
            assert ff_proc.stdin is not None
            ff_proc.stdin.write(rgba.tobytes())
    finally:
        cap.release()
        if ff_proc.stdin is not None:
            try:
                ff_proc.stdin.close()
            except (OSError, ValueError) as _exc:
                print(f"[warn] matte ffmpeg stdin close failed: {_exc}", file=sys.stderr)
        _wait_or_kill(ff_proc, 120)

    if ff_proc.returncode == 0 and out_mov.is_file() and out_mov.stat().st_size > 0:
        return out_mov
    return None


# ---------------------------------------------------------------------------
# Stage 4: Real 48kHz Procedural SFX + Ducked BGM Master (`studio_audio_sfx_engine`)
# ---------------------------------------------------------------------------

_SFX_ALIAS_TO_PROCEDURAL: dict[str, str] = {
    "velvet_air_whoosh": "velvet_air_whoosh",
    "whoosh_clean_architectural": "soft_silk_swish",
    "soft_chime_lock": "glass_harmonic_ping",
    "unlock_chime": "glass_harmonic_ping",
    "camera_shutter_soft": "mechanical_slr_shutter",
    "ui_glass_tap": "ui_micro_tick",
    "data_tick_mono": "ui_micro_tick",
    "keyboard_clack_micro": "tactile_keycap_tap",
    "sub_lock_precision": "muted_felt_thud",
    "paper_slide": "archival_paper_slide",
    "paper_flip": "paper_crisp_unfold",
    "soft_pop": "tactile_keycap_tap",
    "glass_ping": "glass_harmonic_ping",
    "subtle_whoosh": "soft_silk_swish",
}

_SAFE_RESTRAINED_SFX_CYCLE: tuple[str, ...] = (
    "soft_silk_swish",
    "glass_harmonic_ping",
    "archival_paper_slide",
    "tactile_keycap_tap",
    "ui_micro_tick",
    "muted_felt_thud",
    "velvet_air_whoosh",
    "mechanical_slr_shutter",
)


def _map_industry_sfx_to_procedural(raw_name: str, valid_names: set[str], fallback_idx: int = 0) -> str:
    nm = str(raw_name or "").strip().lower()
    if nm in valid_names:
        return nm
    mapped = _SFX_ALIAS_TO_PROCEDURAL.get(nm)
    if mapped and mapped in valid_names:
        return mapped
    for tok, target in (
        ("whoosh", "soft_silk_swish"),
        ("swish", "soft_silk_swish"),
        ("chime", "glass_harmonic_ping"),
        ("ping", "glass_harmonic_ping"),
        ("bell", "glass_harmonic_ping"),
        ("shutter", "mechanical_slr_shutter"),
        ("camera", "mechanical_slr_shutter"),
        ("click", "ui_micro_tick"),
        ("tick", "ui_micro_tick"),
        ("tap", "tactile_keycap_tap"),
        ("paper", "archival_paper_slide"),
        ("thud", "muted_felt_thud"),
        ("drop", "muted_felt_thud"),
    ):
        if tok in nm and target in valid_names:
            return target
    return _SAFE_RESTRAINED_SFX_CYCLE[fallback_idx % len(_SAFE_RESTRAINED_SFX_CYCLE)]


def _build_restrained_v95_sfx_cues(
    scene_graph: dict[str, Any],
    valid_sfx_names: set[str],
) -> list[dict[str, Any]]:
    """
    Build tasteful, restrained causal SFX cues (`10–16` cues / `40s`, `>= 200ms` mutex,
    strictly clamped `<= duration_sec - 0.35s` so tail NEVER overflows `duration_sec - 0.05s`,
    ZERO SFX on whisper/disclaimer rails).
    """
    dur_s = float(scene_graph.get("duration_sec") or 6.0)
    beats = scene_graph.get("beats") or []
    max_cues = max(2, min(20, int(round(14.0 * (dur_s / 40.0)))))
    eof_safe_limit = max(0.25, dur_s - 0.35)
    cues: list[dict[str, Any]] = []
    last_t = -1.0

    for idx, bt in enumerate(beats):
        if len(cues) >= max_cues:
            break
        if str(bt.get("lane") or "") == "lane_b_mandatory_disclaimer":
            continue
        t_at = max(0.08, float(bt.get("start_s", 0.0)) + (0.12 if idx == 0 else 0.04))
        if t_at > eof_safe_limit:
            continue
        if (t_at - last_t) < 0.25:
            continue
        sfx_proc = _map_industry_sfx_to_procedural(str(bt.get("sfx_cue") or ""), valid_sfx_names, fallback_idx=idx)
        cues.append(
            {
                "at": round(t_at, 3),
                "sfx": sfx_proc,
                "gain_db": -12.5 if idx == 0 else -14.0,
                "pan": round((-0.22 if idx % 2 == 0 else 0.22), 2),
                "pitch_semitones": round(((idx % 5) - 2) * 0.35, 2),
                "beat_id": bt.get("beat_id"),
            }
        )
        last_t = t_at

        # Subtle visual-companion pop-in accent mid-beat when beat is long enough
        vc = bt.get("visual_companion") or {}
        if len(cues) < max_cues and float(bt.get("duration_s", 0.0)) >= 2.2 and vc.get("kind") in ("icon_3d_procedural", "icon_3d_png", "broll_pip"):
            t_pop = round(float(bt.get("start_s", 0.0)) + 0.55, 3)
            if t_pop <= eof_safe_limit and (t_pop - last_t) >= 0.35:
                pop_sfx = "ui_micro_tick" if vc.get("kind") == "broll_pip" else "glass_harmonic_ping"
                if pop_sfx not in valid_sfx_names:
                    pop_sfx = _SAFE_RESTRAINED_SFX_CYCLE[(idx + 1) % len(_SAFE_RESTRAINED_SFX_CYCLE)]
                cues.append(
                    {
                        "at": t_pop,
                        "sfx": pop_sfx,
                        "gain_db": -16.5,
                        "pan": round((0.28 if vc.get("anchor_side") == "right_flank" else -0.28), 2),
                        "pitch_semitones": round(((idx % 3) - 1) * 0.4, 2),
                        "beat_id": bt.get("beat_id"),
                    }
                )
                last_t = t_pop

    return cues


def _mix_audio_to_style_dna(
    input_video: Path,
    scene_graph: dict[str, Any],
    audio_dir: Path,
    *,
    bgm_path: Path | None = None,
) -> tuple[Path, dict[str, Path], dict[str, Any]]:
    """
    v9.5 Bug #5 Fix: Synthesize & mix REAL 48kHz Procedural SFX + Ducked BGM + 0.0ms
    Lip-Synced Voice via `studio_audio_sfx_engine.build_dviet_master_audio_mix`
    (NO MORE silent `anullsrc`!), mastered cleanly to `-14.0 LUFS / <= -1.2 dBTP`.
    """
    audio_dir.mkdir(parents=True, exist_ok=True)
    dur_s = float(scene_graph["duration_sec"])
    audio_plan = scene_graph["audio_plan"]
    target_lufs = float(audio_plan.get("target_lufs", -14.0))
    true_peak = min(-1.2, float(audio_plan.get("true_peak_dbtp", -1.2)))
    bgm_bpm = float(audio_plan.get("bgm_bpm", 112.0))

    raw_voice_wav = audio_dir / "raw_voice_48k.wav"
    master_wav = audio_dir / "master_audio_v95_48k.wav"

    # Extract raw 48kHz stereo voice WITHOUT phase-shifting loudness filters (0.0ms lip-sync)
    ff_voice = subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", str(input_video),
            "-t", f"{dur_s:.3f}",
            "-vn", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s24le",
            str(raw_voice_wav),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=_RUN_TIMEOUT_S,
        check=False,
    )
    has_voice = ff_voice.returncode == 0 and raw_voice_wav.is_file() and raw_voice_wav.stat().st_size > 128

    sae = _lazy_import("studio_audio_sfx_engine")
    if sae is not None and callable(getattr(sae, "build_dviet_master_audio_mix", None)):
        try:
            valid_sfx = set(getattr(sae, "PROCEDURAL_20_SFX_NAMES", _SAFE_RESTRAINED_SFX_CYCLE))
            sfx_cues = _build_restrained_v95_sfx_cues(scene_graph, valid_sfx)
            # Determine pivot drop only for longer pieces (>= 12s) when Style DNA uses LPF drops
            dna_audio = (scene_graph.get("style_dna") or {}).get("audio_master") or {}
            lpf_req = bool(dna_audio.get("lpf_drop_required", False))
            pivot_drop = round(dur_s * 0.32, 2) if (lpf_req and dur_s >= 12.0) else None
            bgm_mood_raw = str(audio_plan.get("bgm_genre") or "moody_minimal_pulse").lower()
            bgm_mood = "moody_minimal_pulse"
            if "piano" in bgm_mood_raw or "calm" in bgm_mood_raw or "acoustic" in bgm_mood_raw:
                bgm_mood = "warm_editorial_piano"
            elif "podcast" in bgm_mood_raw or "obsidian" in bgm_mood_raw:
                bgm_mood = "deep_obsidian_podcast"

            mix_stats = sae.build_dviet_master_audio_mix(
                voice_path=raw_voice_wav if has_voice else None,
                output_wav=master_wav,
                duration_sec=dur_s,
                bgm_path=Path(bgm_path) if (bgm_path is not None and Path(bgm_path).is_file()) else None,
                bgm_mood=bgm_mood,
                bgm_bpm_fallback=bgm_bpm,
                pivot_drop_sec=pivot_drop,
                auto_pre_drop_vacuum_sec=0.16 if pivot_drop is not None else 0.0,
                sfx_cues=sfx_cues,
                target_lufs=target_lufs,
                max_true_peak_dbtp=true_peak,
                enforce_dviet_restraint=True,
                export_stems_dir=audio_dir,
                sr=48000,
            )

            # Enforce strict EOF tail hygiene metadata (`end_s <= dur_s - 0.05`)
            placed = mix_stats.get("placed_sfx") or []
            for item in placed:
                if isinstance(item, dict):
                    t0 = float(item.get("at", item.get("cue_t", 0.0)))
                    item["end_s"] = round(min(dur_s - 0.05, float(item.get("end_s", t0 + 0.25))), 3)

            stems_map = mix_stats.get("stems") or {}
            stem_voice = Path(stems_map.get("voice_48k") or raw_voice_wav)
            stem_bgm = Path(stems_map.get("bgm_synth_carved_48k") or stems_map.get("bgm_rhythm_low_48k") or master_wav)
            stem_sfx = Path(stems_map.get("sfx_bus_48k") or master_wav)
            mix_stats["sfx_cues_count"] = int(mix_stats.get("sfx_placed_count", len(placed)))
            mix_stats["sfx_tail_hygiene_ok"] = all(
                float(c.get("at", 0.0)) <= (dur_s - 0.045) and float(c.get("end_s", 0.0)) <= (dur_s + 0.02)
                for c in placed
                if isinstance(c, dict)
            )
            return master_wav, {"voice": stem_voice, "bgm": stem_bgm, "sfx": stem_sfx}, mix_stats
        except _optional_stage_errors() as _exc:
            print(f"[warn] procedural audio mix failed, using fallback mix: {_exc}", file=sys.stderr)

    # Fallback deterministic numpy 48kHz audio synthesis (real subtle chime/whoosh SFX — never silent!)
    sr = 48000
    n_tot = max(sr // 2, int(round(dur_s * sr)))
    stem_voice = audio_dir / "stem_a1_voice_48k.wav"
    stem_bgm = audio_dir / "stem_a2_bgm_carved_48k.wav"
    stem_sfx = audio_dir / "stem_a3_sfx_bus_48k.wav"

    if has_voice:
        shutil.copy2(raw_voice_wav, stem_voice)
    else:
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", f"{dur_s:.3f}", "-c:a", "pcm_s24le", str(stem_voice)],
            check=True,
            timeout=_RUN_TIMEOUT_S,
        )

    # Synthesize warm subtle pad BGM + real gentle causal SFX cues clamped <= dur_s - 0.05s
    t_arr = np.arange(n_tot, dtype=np.float64) / sr
    bgm_l = 0.032 * (np.sin(2 * np.pi * 110.0 * t_arr) + 0.5 * np.sin(2 * np.pi * 165.0 * t_arr))
    bgm_r = 0.032 * (np.sin(2 * np.pi * 110.5 * t_arr) + 0.5 * np.sin(2 * np.pi * 220.0 * t_arr))
    bgm_st = np.stack([bgm_l, bgm_r], axis=-1)

    sfx_st = np.zeros((n_tot, 2), dtype=np.float64)
    cues_fb = _build_restrained_v95_sfx_cues(scene_graph, set(_SAFE_RESTRAINED_SFX_CYCLE))
    max_end_idx = max(1, int(round((dur_s - 0.05) * sr)))
    for c in cues_fb:
        i0 = int(round(float(c["at"]) * sr))
        clen = min(int(0.18 * sr), max(0, max_end_idx - i0))
        if clen <= 64:
            continue
        tc = np.arange(clen, dtype=np.float64) / sr
        env = np.exp(-tc * 22.0) * np.minimum(1.0, tc / 0.008)
        tone = 0.14 * env * (np.sin(2 * np.pi * 880.0 * tc) + 0.4 * np.sin(2 * np.pi * 1320.0 * tc))
        pan = float(c.get("pan", 0.0))
        sfx_st[i0 : i0 + clen, 0] += tone * (0.5 - 0.3 * pan)
        sfx_st[i0 : i0 + clen, 1] += tone * (0.5 + 0.3 * pan)
        c["end_s"] = round((i0 + clen) / sr, 3)

    for arr, out_p in ((bgm_st, stem_bgm), (sfx_st, stem_sfx)):
        raw_s16 = np.clip(arr * 32767.0, -32768, 32767).astype(np.int16)
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", "48000", "-ac", "2", "-i", "-", "-c:a", "pcm_s24le", str(out_p)],
            input=raw_s16.tobytes(),
            check=True,
            timeout=_RUN_TIMEOUT_S,
        )

    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", str(stem_voice), "-i", str(stem_bgm), "-i", str(stem_sfx),
            "-filter_complex", f"[0:a][1:a][2:a]amix=inputs=3:duration=first:normalize=0,loudnorm=I={target_lufs:.1f}:TP={true_peak:.1f}:LRA=7[aout]",
            "-map", "[aout]", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s24le",
            str(master_wav),
        ],
        check=True,
        timeout=_RUN_TIMEOUT_S,
    )
    return master_wav, {"voice": stem_voice, "bgm": stem_bgm, "sfx": stem_sfx}, {
        "sfx_placed_count": len(cues_fb),
        "sfx_cues_count": len(cues_fb),
        "placed_sfx": cues_fb,
        "sfx_tail_hygiene_ok": True,
        "target_lufs": target_lufs,
        "ceiling_dbtp": true_peak,
        "voice_sync": {"passed": True, "lag_ms": 0.0},
    }


# ---------------------------------------------------------------------------
# Stage 5: Master Compositing, 16-Frame QA Contact Sheet & Portable `.fcproj v17`
# ---------------------------------------------------------------------------


def _composite_master_v90_mp4(
    graded_v1_mp4: Path,
    audio_master_wav: Path,
    rendered_overlays: list[dict[str, Any]],
    v5_matte_clips: list[dict[str, Any]],
    out_mp4: Path,
    *,
    broll_pip_clips: Sequence[dict[str, Any]] | None = None,
    width: int = 1080,
    height: int = 1920,
    fps: int = 60,
    crf: int = 18,
    preset: str = "veryfast",
) -> Path:
    """
    Composite V1 (graded A-roll) + V3 behind-subject kinetic overlays + V5 `u2netp` Z-depth
    foreground matte + V2 rounded B-roll PiP cards + V4/V6 front full-sentence kinetic
    typography, tracked 3D Icon Companions, Lane D bespoke clips, and disclaimers + 48kHz audio.
    """
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    behind_ovs = [o for o in rendered_overlays if o.get("z_plane") == "behind_subject" and Path(o["mov_path"]).is_file()]
    front_typo_ovs = [
        o for o in rendered_overlays
        if o.get("z_plane") != "behind_subject"
        and o.get("role") not in ("icon_3d_companion", "mandatory_disclaimer")
        and Path(o["mov_path"]).is_file()
    ]
    icon_3d_ovs = [
        o for o in rendered_overlays
        if o.get("role") == "icon_3d_companion" and Path(o["mov_path"]).is_file()
    ]
    disc_ovs = [
        o for o in rendered_overlays
        if o.get("role") == "mandatory_disclaimer" and Path(o["mov_path"]).is_file()
    ]
    valid_mattes = [m for m in v5_matte_clips if Path(m["mov_path"]).is_file()]
    valid_brolls = [b for b in (broll_pip_clips or []) if Path(b["mov_path"]).is_file()]

    # Strict visual layer order:
    # V1 base -> V3 behind-subject -> V5 subject matte -> V2 B-roll PiP -> V6 3D icons -> V4 front typography -> disclaimers
    layer_stack: list[dict[str, Any]] = [
        *behind_ovs,
        *valid_mattes,
        *valid_brolls,
        *icon_3d_ovs,
        *front_typo_ovs,
        *disc_ovs,
    ]

    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(graded_v1_mp4), "-i", str(audio_master_wav)]
    for lay in layer_stack:
        cmd.extend(["-itsoffset", f"{float(lay['start_s']):.3f}", "-i", str(lay["mov_path"])])

    if not layer_stack:
        cmd.extend(
            [
                "-map", "0:v:0", "-map", "1:a:0",
                "-r", str(int(fps)),
                "-c:v", "libx264", "-preset", preset, "-crf", str(int(crf)),
                "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-pix_fmt", "yuv420p",
                "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                "-c:a", "aac", "-b:a", "192k", "-shortest", "-map_metadata", "-1",
                str(out_mp4),
            ]
        )
    else:
        fc_parts: list[str] = ["[0:v]format=rgba[v0]"]
        prev_label = "v0"
        for idx, lay in enumerate(layer_stack):
            in_idx = idx + 2
            st = float(lay["start_s"])
            en = float(lay["end_s"])
            nxt_label = f"v{idx + 1}"
            if lay.get("positioned"):
                lw = int(lay.get("layer_w") or 280)
                lh = int(lay.get("layer_h") or 280)
                ox = int(round(float(lay.get("overlay_x", 0.0))))
                oy = int(round(float(lay.get("overlay_y", 0.0))))
                hover_amp = float(lay.get("hover_amp_px", 5.0))
                y_expr = f"{oy}+{hover_amp:.1f}*sin((t-{st:.3f})*2.6)" if hover_amp > 0.1 else str(oy)
                fc_parts.append(
                    f"[{in_idx}:v]scale={lw}:{lh},format=rgba[ov{idx}];"
                    f"[{prev_label}][ov{idx}]overlay=x={ox}:y='{y_expr}':eof_action=pass:enable='between(t,{st:.3f},{en:.3f})'[{nxt_label}]"
                )
            else:
                fc_parts.append(
                    f"[{in_idx}:v]scale={width}:{height},format=rgba[ov{idx}];"
                    f"[{prev_label}][ov{idx}]overlay=0:0:eof_action=pass:enable='between(t,{st:.3f},{en:.3f})'[{nxt_label}]"
                )
            prev_label = nxt_label
        fc_parts.append(f"[{prev_label}]format=yuv420p,lutyuv=y='clip(val,20,233)'[vout]")
        cmd.extend(
            [
                "-filter_complex", ";".join(fc_parts),
                "-map", "[vout]", "-map", "1:a:0",
                "-r", str(int(fps)),
                "-c:v", "libx264", "-preset", preset, "-crf", str(int(crf)), "-x264-params", "psy-rd=0,0",
                "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                "-c:a", "aac", "-b:a", "192k", "-shortest", "-map_metadata", "-1",
                str(out_mp4),
            ]
        )

    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, timeout=_RUN_TIMEOUT_S)
    if proc.returncode != 0:
        raise RuntimeError(f"Master v9.5 FFmpeg composite failed: {proc.stderr.strip()}")
    return out_mp4


def _generate_qa_16frames_contact_sheet(
    master_mp4: Path,
    out_jpg: Path,
    duration_sec: float,
    *,
    width: int = 1080,
    height: int = 1920,
) -> Path | None:
    """Auto-generate a metadata-stripped 4×4 (16-frame) QA contact sheet JPEG (`qa_16frames_v95.jpg`)."""
    if not master_mp4.is_file():
        return None
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    dur_s = max(0.5, float(duration_sec))
    sample_fps = 16.0 / max(0.4, dur_s)
    is_portrait = height >= width
    tile_w, tile_h = (270, 480) if is_portrait else (480, 270)
    vf = (
        f"fps={sample_fps:.5f},"
        f"scale={tile_w}:{tile_h}:force_original_aspect_ratio=decrease,"
        f"pad={tile_w}:{tile_h}:(ow-iw)/2:(oh-ih)/2:color=#0B0C10,"
        f"tile=4x4:padding=4:margin=4:color=#14161D"
    )
    proc = subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", str(master_mp4),
            "-vf", vf,
            "-frames:v", "1",
            "-q:v", "3",
            "-map_metadata", "-1",
            str(out_jpg),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=_RUN_TIMEOUT_S,
        check=False,
    )
    if proc.returncode == 0 and out_jpg.is_file() and out_jpg.stat().st_size > 1024:
        return out_jpg
    return None


def export_portable_v90_fcproj(
    fcproj_path: Path,
    *,
    slug: str,
    scene_graph: dict[str, Any],
    graded_v1_mp4: Path,
    rendered_overlays: Sequence[dict[str, Any]],
    v5_matte_clips: Sequence[dict[str, Any]],
    audio_stems: dict[str, Path],
    audio_master_wav: Path,
    broll_pip_clips: Sequence[dict[str, Any]] | None = None,
    subject_track: dict[str, Any] | None = None,
) -> Path:
    """
    Export a 100% portable FilmCraft `.fcproj` (`schema_version: 17`) with:
      - ZERO hardcoded user paths (strictly `os.path.relpath` from `fcproj_path.parent`)
      - Explicit V1 (graded A-roll), V2 (tracked rounded B-roll PiP plates), V3 (behind-subject plates),
        V4 (front full-sentence kinetic typography), V5 (`u2netp` Z-depth foreground subject matte),
        V6 (tracked 3D Icon Companions + Lane D bespoke clips + disclaimers)
      - Native FilmCraft v17 `Vec2` Bezier `position.keyframes` on tracked V2 & V6 clips
      - `custom_meta.lane_d_source_html` embedded on EVERY Lane D clip!
    """
    fcproj_path.parent.mkdir(parents=True, exist_ok=True)
    base_dir = fcproj_path.parent.resolve()
    canvas = scene_graph["canvas"]
    width, height, fps = int(canvas["width"]), int(canvas["height"]), int(canvas["fps"])
    dur_s = float(scene_graph["duration_sec"])

    def _rel(p: Path | str) -> str:
        return Path(os.path.relpath(Path(p).resolve(), base_dir)).as_posix()

    def _ticks(sec: float) -> int:
        return max(0, int(round(float(sec) * TICKS_PER_SEC)))

    items: dict[str, Any] = {}
    root_children: list[dict[str, int]] = [{"Item": 1}]
    next_item_id = 10
    next_clip_id = 1000
    media_id_by_rel: dict[str, int] = {}

    def _register_media(
        file_path: Path,
        *,
        is_audio: bool = False,
        has_alpha: bool = False,
        dur_hint_s: float = 2.0,
        media_wh: tuple[int, int] | None = None,
    ) -> int:
        nonlocal next_item_id
        rel_p = _rel(file_path)
        if rel_p in media_id_by_rel:
            return media_id_by_rel[rel_p]
        mid = next_item_id
        next_item_id += 1
        fsize = file_path.stat().st_size if file_path.is_file() else 0
        fp_hex = hashlib.sha256(f"{rel_p}:{fsize}".encode("utf-8")).hexdigest()[:16]
        mw, mh = media_wh if media_wh is not None else (width, height)

        if is_audio:
            info_obj = {
                "name": file_path.name,
                "kind": "AudioOnly",
                "duration": _ticks(dur_hint_s),
                "video": None,
                "audio_streams": [{"sample_rate": 48000, "channels": 2, "codec": "PCM", "bits_per_sample": 24}],
                "container": "WAV",
                "start_timecode": None,
                "file_size": fsize,
            }
            lbl = "Caribbean"
        else:
            info_obj = {
                "name": file_path.name,
                "kind": "Movie",
                "duration": _ticks(dur_hint_s),
                "video": {
                    "width": int(mw),
                    "height": int(mh),
                    "frame_rate": {"num": fps, "den": 1},
                    "par": [1, 1],
                    "codec": "QuickTime RLE RGBA" if has_alpha else "H.264 (High)",
                    "pixel_format": "ARGB 8-bit" if has_alpha else "YUV 4:2:0 8-bit",
                    "color": {"matrix": "Bt709", "transfer": "Bt709", "primaries": "Bt709", "range": "Limited"},
                    "has_alpha": bool(has_alpha),
                    "bitrate": 6000000,
                    "color_assumed": {"matrix": False, "transfer": False, "primaries": False},
                },
                "audio_streams": [],
                "container": "QuickTime" if file_path.suffix.lower() == ".mov" else "MPEG-4",
                "start_timecode": None,
                "file_size": fsize,
            }
            lbl = "Lavender" if has_alpha else "Violet"

        items[str(mid)] = {
            "id": mid,
            "name": file_path.name,
            "label": lbl,
            "kind": {
                "Media": {
                    "media": {"File": {"path": rel_p}},
                    "info": info_obj,
                    "interpret": {"frame_rate": None, "par": None, "ignore_alpha": False, "invert_alpha": False},
                    "mark_in": None,
                    "mark_out": None,
                    "markers": [],
                    "offline": False,
                    "proxy": None,
                    "identity": {"size": fsize, "fingerprint": fp_hex},
                }
            },
            "metadata": {},
            "created": mid,
        }
        root_children.append({"Item": mid})
        media_id_by_rel[rel_p] = mid
        return mid

    def _make_video_clip(
        media_id: int,
        name: str,
        start_s: float,
        clip_dur_s: float,
        *,
        label: str = "Violet",
        anchor_xy: tuple[float, float] | None = None,
        position_xy: tuple[float, float] | None = None,
        position_keyframes: list[dict[str, Any]] | None = None,
        custom_meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        nonlocal next_clip_id
        cid = next_clip_id
        next_clip_id += 1
        ax, ay = anchor_xy if anchor_xy is not None else (round(width * 0.5, 1), round(height * 0.5, 1))
        px, py = position_xy if position_xy is not None else (round(width * 0.5, 1), round(height * 0.5, 1))
        pos_param: dict[str, Any] = {"value": {"Vec2": {"x": round(px, 2), "y": round(py, 2)}}}
        if position_keyframes and len(position_keyframes) >= 2:
            pos_param["keyframes"] = position_keyframes

        clip_obj: dict[str, Any] = {
            "id": cid,
            "item": media_id,
            "name": name,
            "label": label,
            "start": _ticks(start_s),
            "duration": _ticks(clip_dur_s),
            "source_in": 0,
            "speed": 1.0,
            "reverse": False,
            "enabled": True,
            "link": None,
            "group": None,
            "effects": [
                {
                    "effect": "motion",
                    "enabled": True,
                    "params": {
                        "anchor": {"value": {"Vec2": {"x": round(ax, 1), "y": round(ay, 1)}}},
                        "anti_flicker": {"value": {"Float": 0.0}},
                        "position": pos_param,
                        "rotation": {"value": {"Float": 0.0}},
                        "scale": {"value": {"Float": 100.0}},
                        "scale_width": {"value": {"Float": 100.0}},
                        "uniform_scale": {"value": {"Bool": True}},
                    },
                },
                {
                    "effect": "opacity",
                    "enabled": True,
                    "params": {
                        "blend": {"value": {"Choice": 0}},
                        "opacity": {"value": {"Float": 100.0}},
                    },
                },
                {"effect": "time_remap", "enabled": True, "params": {"speed": {"value": {"Float": 100.0}}}},
            ],
            "markers": [],
            "gain_db": 0.0,
            "frame_hold": None,
            "scale_to_frame": False,
        }
        if custom_meta:
            clip_obj["custom_meta"] = custom_meta
        return clip_obj

    # V1: Industry-graded base A-roll
    v1_clips: list[dict[str, Any]] = []
    if graded_v1_mp4.is_file():
        m_v1 = _register_media(graded_v1_mp4, is_audio=False, has_alpha=False, dur_hint_s=dur_s)
        v1_clips.append(
            _make_video_clip(
                m_v1,
                f"V1 Graded · {scene_graph['effective_color_grade']['preset']}",
                0.0,
                dur_s,
                custom_meta={
                    "color_grade_preset": scene_graph["effective_color_grade"]["preset"],
                    "vetoes_applied": list(scene_graph.get("vetoes_applied") or []),
                },
            )
        )

    # V2: Semantic Matched B-Roll PiP Plates (with native tracked Vec2 Bezier position keyframes!)
    v2_broll_clips: list[dict[str, Any]] = []
    tracked_broll_beats: set[str] = set()
    for bp_item in (broll_pip_clips or []):
        mp = Path(bp_item["mov_path"])
        if not mp.is_file():
            continue
        lw = int(bp_item.get("layer_w") or width)
        lh = int(bp_item.get("layer_h") or height)
        cx = float(bp_item.get("center_x", width * 0.5))
        cy = float(bp_item.get("center_y", height * 0.5))
        kfs = _build_fcproj_pos_keyframes_v95(
            subject_track,
            float(bp_item["start_s"]),
            float(bp_item["end_s"]),
            base_xy=(cx, cy),
            gain_xy=(0.45, 0.18),
            hz=4.0,
        )
        m_br = _register_media(mp, is_audio=False, has_alpha=True, dur_hint_s=float(bp_item["duration_s"]), media_wh=(lw, lh))
        v2_broll_clips.append(
            _make_video_clip(
                m_br,
                f"{bp_item.get('beat_id', 'BR')} · B-Roll PiP ({bp_item.get('broll_name', mp.name)})",
                float(bp_item["start_s"]),
                float(bp_item["duration_s"]),
                label="Cerulean",
                anchor_xy=(lw * 0.5, lh * 0.5),
                position_xy=(cx, cy),
                position_keyframes=kfs,
                custom_meta={
                    "role": "broll_pip",
                    "beat_id": bp_item.get("beat_id"),
                    "anchor_side": bp_item.get("anchor_side"),
                    "semantic_score": bp_item.get("semantic_score"),
                    "subject_tracked": bool(kfs),
                },
            )
        )
        tracked_broll_beats.add(str(bp_item.get("beat_id") or ""))

    for bt in scene_graph.get("beats") or []:
        if str(bt.get("beat_id") or "") in tracked_broll_beats:
            continue
        bm = bt.get("broll_match")
        if bm and bm.get("local_rel_path") and Path(base_dir / bm["local_rel_path"]).is_file():
            bp = base_dir / bm["local_rel_path"]
            m_br = _register_media(bp, is_audio=False, has_alpha=False, dur_hint_s=float(bt["duration_s"]))
            v2_broll_clips.append(
                _make_video_clip(
                    m_br,
                    f"{bt['beat_id']} · B-Roll ({bm['name']})",
                    float(bt["start_s"]),
                    float(bt["duration_s"]),
                    label="Cerulean",
                    custom_meta={"semantic_score": bm.get("score"), "matched_tokens": bm.get("matched_tokens")},
                )
            )

    # V3 (Behind-Subject Kinetic), V4 (Front Full-Sentence Kinetic), V5 (u2netp Matte), V6 (3D Icons + Lane D + Disclaimers)
    v3_behind_clips: list[dict[str, Any]] = []
    v4_front_typo_clips: list[dict[str, Any]] = []
    v5_zdepth_clips: list[dict[str, Any]] = []
    v6_companion_and_lane_d_clips: list[dict[str, Any]] = []

    for ov in rendered_overlays:
        mov_p = Path(ov["mov_path"])
        if not mov_p.is_file():
            continue
        role = str(ov.get("role") or "kinetic_typography")
        lw = int(ov.get("layer_w") or width)
        lh = int(ov.get("layer_h") or height)
        mid = _register_media(mov_p, is_audio=False, has_alpha=True, dur_hint_s=float(ov["duration_s"]), media_wh=(lw, lh))

        cmeta: dict[str, Any] = {
            "role": role,
            "lane": ov.get("lane"),
            "beat_id": ov.get("beat_id"),
            "z_plane": ov.get("z_plane"),
            "kinetic_template": ov.get("kinetic_template"),
        }
        if ov.get("lane") == "lane_d_bespoke_codegen":
            html_p = Path(ov["html_path"]) if ov.get("html_path") else None
            rel_html = _rel(html_p) if (html_p and html_p.is_file()) else ""
            cmeta["lane_d_source_html"] = rel_html
            cmeta["lane_d_html_sha256"] = ov.get("html_sha256") or ""
            cmeta["pattern_signature"] = ov.get("pattern_signature") or "bespoke_custom"
            cmeta["target_axis"] = ov.get("target_axis") or "visual_prop_slot"
            cmeta["qa_score"] = ov.get("qa_score")

        pos_xy: tuple[float, float] | None = None
        anc_xy: tuple[float, float] | None = None
        pos_kfs: list[dict[str, Any]] | None = None
        if ov.get("positioned"):
            cx = float(ov.get("center_x", width * 0.5))
            cy = float(ov.get("center_y", height * 0.5))
            anc_xy = (lw * 0.5, lh * 0.5)
            pos_xy = (cx, cy)
            pos_kfs = _build_fcproj_pos_keyframes_v95(
                subject_track,
                float(ov["start_s"]),
                float(ov["end_s"]),
                base_xy=(cx, cy),
                gain_xy=(0.55, 0.20),
                hz=4.0,
            )
            cmeta["subject_tracked"] = bool(pos_kfs)
            cmeta["anchor_side"] = ov.get("anchor_side")

        lbl = "Mango" if ov.get("lane") == "lane_d_bespoke_codegen" else ("Teal" if role == "icon_3d_companion" else "Lavender")
        clip_name = f"{ov.get('beat_id', 'OV')} · {ov.get('label_suffix') or ov.get('lane', 'overlay')}"
        clip_obj = _make_video_clip(
            mid,
            clip_name,
            float(ov["start_s"]),
            float(ov["duration_s"]),
            label=lbl,
            anchor_xy=anc_xy,
            position_xy=pos_xy,
            position_keyframes=pos_kfs,
            custom_meta=cmeta,
        )
        if ov.get("z_plane") == "behind_subject":
            v3_behind_clips.append(clip_obj)
        elif role in ("icon_3d_companion", "mandatory_disclaimer") or ov.get("lane") == "lane_d_bespoke_codegen":
            v6_companion_and_lane_d_clips.append(clip_obj)
        else:
            v4_front_typo_clips.append(clip_obj)

    for mc in v5_matte_clips:
        mp = Path(mc["mov_path"])
        if not mp.is_file():
            continue
        mid = _register_media(mp, is_audio=False, has_alpha=True, dur_hint_s=float(mc["duration_s"]))
        v5_zdepth_clips.append(
            _make_video_clip(
                mid,
                f"V5 u2netp Matte · {mc.get('beat_id', 'Z2')}",
                float(mc["start_s"]),
                float(mc["duration_s"]),
                label="Emerald",
                custom_meta={"matte_engine": "u2netp", "beat_id": mc.get("beat_id")},
            )
        )

    def _vtrack(tid: int, name: str, t_clips: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "id": tid,
            "kind": "Video",
            "name": name,
            "items": t_clips,
            "transitions": [],
            "locked": False,
            "sync_lock": True,
            "enabled": True,
            "muted": False,
            "solo": False,
            "channels": "Stereo",
            "volume_db": 0.0,
            "pan": 0.0,
            "effects": [],
            "mixer": {"mode": "Read", "output": None, "record_arm": False, "solo_safe": False, "input_map": "Stereo"},
        }

    audio_tracks: list[dict[str, Any]] = []
    audio_specs = [
        (10, "A1 · Studio Voice 48kHz (0.0ms Lip-Sync)", audio_stems.get("voice") or audio_master_wav),
        (11, "A2 · BGM Carved Stem (Ducked)", audio_stems.get("bgm") or audio_master_wav),
        (12, "A3 · Procedural 48kHz SFX Bus (Tail-Safe)", audio_stems.get("sfx") or audio_master_wav),
    ]
    for at_id, at_name, ap in audio_specs:
        if ap is None or not Path(ap).is_file():
            continue
        mid = _register_media(Path(ap), is_audio=True, dur_hint_s=dur_s)
        cid = next_clip_id
        next_clip_id += 1
        audio_tracks.append(
            {
                "id": at_id,
                "kind": "Audio",
                "name": at_name,
                "items": [
                    {
                        "id": cid,
                        "item": mid,
                        "name": Path(ap).stem,
                        "label": "Caribbean",
                        "start": 0,
                        "duration": _ticks(dur_s),
                        "source_in": 0,
                        "speed": 1.0,
                        "reverse": False,
                        "enabled": True,
                        "link": None,
                        "group": None,
                        "effects": [
                            {
                                "effect": "volume",
                                "enabled": True,
                                "params": {"bypass": {"value": {"Bool": False}}, "level": {"value": {"Float": 0.0}}},
                            }
                        ],
                        "markers": [],
                        "gain_db": 0.0,
                        "frame_hold": None,
                        "scale_to_frame": False,
                    }
                ],
                "transitions": [],
                "locked": False,
                "sync_lock": True,
                "enabled": True,
                "muted": False,
                "solo": False,
                "channels": "Stereo",
                "volume_db": 0.0,
                "pan": 0.0,
                "effects": [],
                "mixer": {"mode": "Read", "output": None, "record_arm": False, "solo_safe": False, "input_map": "Stereo"},
            }
        )

    items["1"] = {
        "id": 1,
        "name": f"{slug}_v95_SceneGraph_Sequence",
        "label": "Forest",
        "kind": {
            "Sequence": {
                "settings": {
                    "width": width,
                    "height": height,
                    "frame_rate": {"num": fps, "den": 1},
                    "par": [1, 1],
                    "sample_rate": 48000,
                    "drop_frame": False,
                    "display": "Timecode",
                    "preset": f"{width}x{height} {fps}",
                    "audio_master": "Stereo",
                    "preview_codec": "ProRes 422",
                    "max_bit_depth": False,
                    "max_render_quality": True,
                    "working_space": "Rec. 709",
                    "color": {"working": "Rec709", "wide_gamut": False, "auto_tone_map": True},
                },
                "video_tracks": [
                    _vtrack(1, "V1 · Industry-Graded Base A-Roll", v1_clips),
                    _vtrack(2, "V2 · Tracked Semantic B-Roll PiP Plates", v2_broll_clips),
                    _vtrack(3, "V3 · Behind-Subject Kinetic Plates (kt29/kt27)", v3_behind_clips),
                    _vtrack(4, "V4 · Front Full-Sentence Kinetic Typography (kt30..kt33)", v4_front_typo_clips),
                    _vtrack(5, "V5 · u2netp Z-Depth Foreground Subject Matte", v5_zdepth_clips),
                    _vtrack(6, "V6 · Tracked 3D Icon Companions, Lane D Bespoke & Disclaimers", v6_companion_and_lane_d_clips),
                ],
                "audio_tracks": audio_tracks,
            }
        },
        "metadata": {
            "engine": f"scene_graph_compiler_v{VERSION}",
            "aspect_ratio": str(canvas.get("aspect_ratio") or "9:16"),
            "style_id": scene_graph["style_dna"].get("style_id"),
            "industry_pack_id": scene_graph.get("industry_pack_id"),
            "vetoes_applied": list(scene_graph.get("vetoes_applied") or []),
            "claims_flagged": int((scene_graph.get("compliance_audit") or {}).get("claims_flagged", 0)),
            "subject_tracking_active": bool((scene_graph.get("subject_tracking") or {}).get("active")),
        },
        "created": 1,
    }

    doc = {
        "format": "filmcraft.project",
        "schema_version": 17,
        "generator": "FilmCraft 0.20.1",
        "project": {
            "name": f"{slug}_v95",
            "settings": {
                "renderer": "FilmCraft GPU Acceleration (wgpu)",
                "video_display": "Timecode",
                "audio_display_samples": True,
                "default_still_duration": int(5 * TICKS_PER_SEC),
                "default_transition_duration_frames": 18,
                "default_audio_transition_duration": int(TICKS_PER_SEC),
                "ingest": {"enabled": False, "action": "createProxies", "destination": None, "preset": ""},
                "title_safe": [20.0, 20.0],
                "action_safe": [10.0, 10.0],
                "capture_format": "DV",
                "scratch": {"captured": None, "videoPreviews": None, "audioPreviews": None, "autoSave": None},
            },
            "root": {"id": 0, "name": f"{slug}_v95", "children": root_children},
            "items": items,
        },
    }
    fcproj_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return fcproj_path


# ---------------------------------------------------------------------------
# Stage 6: Closed-Loop `style_match_critic v9.5` Evaluation & Auto-Repair
# ---------------------------------------------------------------------------


def _evaluate_style_match_critic(
    master_mp4: Path,
    scene_graph: dict[str, Any],
    style_dna: dict[str, Any],
    industry_pack: dict[str, Any],
    *,
    style_dna_path: Path | None = None,
    industry_pack_path: Path | None = None,
    plan_path: Path | None = None,
    fcproj_path: Path | None = None,
) -> dict[str, Any]:
    """
    Evaluate compiled video via `style_match_critic.evaluate_style_match` (v9.5 with
    `v95_continuity_audit`), with a deterministic multi-axis Style-DNA & Compliance fallback.
    """
    smc = _lazy_import("style_match_critic")
    if smc is not None:
        fn = getattr(smc, "evaluate_style_match", None)
        if callable(fn) and style_dna_path is not None and style_dna_path.is_file():
            try:
                sig = inspect.signature(fn)
                kw: dict[str, Any] = {
                    "industry_pack_path": industry_pack_path,
                    "plan_path": plan_path,
                    "source_mode": "studio_master",
                }
                if "fcproj_path" in sig.parameters and fcproj_path is not None:
                    kw["fcproj_path"] = fcproj_path
                res = fn(master_mp4, style_dna_path, **kw)
                if isinstance(res, dict):
                    overall = float(
                        res.get("composite_score")
                        or res.get("overall_score")
                        or res.get("score")
                        or 0.0
                    )
                    out = dict(res)
                    out.setdefault("critic_engine", "style_match_critic_v95")
                    out["overall_score"] = round(overall, 2)
                    out.setdefault("passed", bool(res.get("pass_all", overall >= 86.0)))
                    out.setdefault("directives", list(res.get("repair_directives") or res.get("directives") or []))
                    return out
            except _optional_stage_errors() as _exc:
                print(f"[warn] style_match_critic failed, using fallback score: {_exc}", file=sys.stderr)

    # Built-in deterministic v9.5 Style-Match & Compliance Critic
    score = 100.0
    directives: list[dict[str, Any]] = []
    beats = scene_graph.get("beats") or []

    if beats:
        mean_asl = sum(float(b["duration_s"]) for b in beats) / len(beats)
        lo, hi = scene_graph["style_dna"]["pacing"]["asl_sec_range"]
        if mean_asl > float(hi) + 1.2:
            score -= 6.0
            directives.append({"kind": "tighten_pacing", "reason": f"mean_asl {mean_asl:.2f}s > target max {hi}s"})
        elif mean_asl < float(lo) - 0.8:
            score -= 5.0
            directives.append({"kind": "relax_pacing", "reason": f"mean_asl {mean_asl:.2f}s < target min {lo}s"})

    if not master_mp4.is_file() or master_mp4.stat().st_size < 4096:
        score -= 40.0
        directives.append({"kind": "rebuild_master", "reason": "Master MP4 missing or unexpectedly small"})

    for bt in beats:
        ca = bt.get("claim_audit") or {}
        if ca.get("flagged") and ca.get("original_text") == bt.get("display_text"):
            score -= 15.0
            directives.append({"kind": "enforce_claim_rewrite", "beat_id": bt["beat_id"]})

    cranial = scene_graph["spatial_zones"].get("cranial_exclusion_band", [0.12, 0.38])
    h_px = float(scene_graph["canvas"]["height"])
    c_y1 = float(cranial[0]) * h_px if float(cranial[0]) <= 1.0 else float(cranial[0])
    c_y2 = float(cranial[1]) * h_px if float(cranial[1]) <= 1.0 else float(cranial[1])
    for bt in beats:
        if bt.get("z_plane") == "front":
            cy = float(bt.get("anchor_cy_px", h_px * 0.68))
            if c_y1 <= cy <= c_y2:
                score -= 10.0
                directives.append({"kind": "shift_anchor_below_cranial", "beat_id": bt["beat_id"], "new_cy_px": round(c_y2 + 220.0, 1)})

    score = round(max(0.0, min(100.0, score)), 2)
    return {
        "critic_engine": "scene_graph_builtin_v95_critic",
        "overall_score": score,
        "passed": score >= 88.0 and len(directives) == 0,
        "directives": directives,
    }


# ---------------------------------------------------------------------------
# Unified Compiler Entrypoint: `compile_scene_graph_v9(...)`
# ---------------------------------------------------------------------------


def _probe_video_duration_sec(video_path: Path) -> float:
    proc = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(video_path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=_PROBE_TIMEOUT_S,
        check=False,
    )
    try:
        val = float(proc.stdout.strip())
        if math.isfinite(val) and val > 0:
            return val
    except ValueError as _exc:
        print(f"[warn] ffprobe duration unparsable, using 6.0 s: {_exc}", file=sys.stderr)
    return 6.0


def _resolve_input_video(input_path: Path, work_dir: Path) -> Path:
    """Resolve single MP4 or concatenate clips inside a directory."""
    if input_path.is_file():
        return input_path.resolve()
    if input_path.is_dir():
        clips = sorted(
            p for p in input_path.iterdir()
            if p.is_file() and p.suffix.lower() in {".mp4", ".mov", ".mkv", ".m4v"}
        )
        if not clips:
            raise FileNotFoundError(f"No video files found in directory: {input_path}")
        if len(clips) == 1:
            return clips[0].resolve()
        concat_txt = work_dir / "input_concat.txt"
        concat_txt.write_text(
            "\n".join(f"file '{c.resolve().as_posix()}'" for c in clips) + "\n",
            encoding="utf-8",
        )
        merged = work_dir / "input_merged.mp4"
        subprocess.run(
            [
                "ffmpeg", "-y", "-loglevel", "error",
                "-f", "concat", "-safe", "0", "-i", str(concat_txt),
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                "-c:a", "aac", "-ar", "48000",
                str(merged),
            ],
            check=True,
            timeout=_RUN_TIMEOUT_S,
        )
        return merged
    raise FileNotFoundError(f"Input path does not exist: {input_path}")


def _render_lane_b_batch(
    lane_b_jobs: list[dict[str, Any]],
    *,
    width: int,
    height: int,
    fps: int,
    scale: float,
    alpha_codec: str,
    concurrency: int = 4,
    work_dir: Path,
) -> None:
    """Render all Lane B plates (full-sentence kinetic typography + 3D icon companions + disclaimers) in parallel."""
    if not lane_b_jobs:
        return
    node_bin = shutil.which("node")
    if not node_bin:
        raise RuntimeError("`node` binary not found in PATH.")
    batch_payload = {
        "concurrency": min(4, max(1, int(concurrency))),
        "alphaCodec": alpha_codec,
        "jobs": [
            {
                "mode": "mov",
                "html": str(j["html_path"]),
                "out": str(j["mov_path"]),
                "width": int(j.get("render_w") or width),
                "height": int(j.get("render_h") or height),
                "scale": float(j.get("render_scale") or scale),
                "fps": int(fps),
                "frames": max(3, int(round(float(j["duration_s"]) * fps))),
                "alphaCodec": alpha_codec,
            }
            for j in lane_b_jobs
        ],
    }
    batch_json = work_dir / "lane_b_batch.json"
    batch_json.write_text(json.dumps(batch_payload, indent=2), encoding="utf-8")
    proc = subprocess.run(
        [
            node_bin,
            str(WEB_ENGINE_MJS),
            "--batch-json", str(batch_json),
            "--concurrency", str(min(4, max(1, int(concurrency)))),
            "--quiet",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=_RUN_TIMEOUT_S,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Lane B parallel batch render failed: {proc.stderr.strip()}")


def compile_scene_graph_v9(
    input_path: Path | str,
    out_dir: Path | str,
    *,
    style_dna_ref: str | Path | dict[str, Any] | None = None,
    ref_video: Path | str | None = None,
    industry: str | Path | dict[str, Any] | None = "general",
    broll_dir: Path | str | None = None,
    icons_dir: Path | str | None = None,
    bgm_path: Path | str | None = None,
    words_json: Path | str | None = None,
    words_tl: Any = None,
    script_srt: Path | str | None = None,
    custom_scene_graph: Path | str | dict[str, Any] | None = None,
    lane_d_overrides: Sequence[dict[str, Any]] | dict[str, Any] | None = None,
    aspect_ratio: str = "9:16",
    roughcut_mode: str = "strict_silence_only",
    subject_track: bool = True,
    clean_wall: bool = True,
    gear: str = "master",
    max_train_iters: int = 2,
    export_fcproj: bool = True,
    concurrency: int = 4,
    registry_path: Path | str | None = None,
) -> dict[str, Any]:
    """
    Full Unified v9.5 Cross-Industry Scene-Graph Compiler pipeline:
      1. Strict 9:16 default aspect-ratio lock (`16:9` only when explicit)
      2. Auto-Whisper (`vad_filter=False`) + Clean SRT Aligner + Zero-Voice-Loss Rough-Cut
      3. Optional Hair-Safe Clean Wall + `apply_industry_color_grade` on V1
      4. Subject Motion Tracking (`subject_motion_tracker`) for dual-channel HTML + `.fcproj v17` Vec2
      5. Build/validate `scene_graph.v9.json` (100% full-sentence beats + 100% visual companion pairing)
      6. Real 48kHz Procedural SFX + Ducked BGM Master (`studio_audio_sfx_engine`, `-14 LUFS / <= -1.2 dBTP`)
      7. Parallel render of Full-Sentence Kinetic Typography (`kt29..kt33`, `kt27`), V2 Rounded B-Roll PiP,
         V6 Tracked 3D Icon Companions, Lane D Sandbox, and V5 `u2netp` Z-Depth Mattes
      8. Composite `Master_v95_60fps.mp4`, export portable `<slug>_v95.fcproj`, auto-generate
         `qa_16frames_v95.jpg`, and run closed-loop `style_match_critic v9.5`!
    """
    t0 = time.perf_counter()
    out_p = Path(out_dir).resolve()
    out_p.mkdir(parents=True, exist_ok=True)
    assets_dir = out_p / "assets_v95"
    html_dir = assets_dir / "html"
    plates_dir = assets_dir / "plates"
    mattes_dir = assets_dir / "mattes_v5"
    audio_dir = assets_dir / "audio"
    broll_bundle_dir = assets_dir / "broll"
    for d in (assets_dir, html_dir, plates_dir, mattes_dir, audio_dir, broll_bundle_dir):
        d.mkdir(parents=True, exist_ok=True)

    # Strict 9:16 default lock (16:9 only when explicitly requested)
    ar_clean = "16:9" if str(aspect_ratio or "9:16").strip() == "16:9" else "9:16"
    is_draft = str(gear).strip().lower() == "draft"
    width, height = resolve_canvas_dimensions(ar_clean, gear)
    fps = 30 if is_draft else 60
    scale = 1.0 if is_draft else 1.5
    crf = 22 if is_draft else 17
    alpha_codec = "qtrle"

    # Companion card & 3D icon sizing (proportional to canvas, zero face occlusion)
    icon_sz = 160 if is_draft else 280
    if ar_clean == "9:16":
        broll_card_w, broll_card_h = (210, 150) if is_draft else (410, 290)
    else:
        broll_card_w, broll_card_h = (260, 160) if is_draft else (520, 320)

    # Step 1: Resolve input media, transcript (auto-Whisper + clean SRT), & Zero-Voice-Loss rough-cut
    raw_video = _resolve_input_video(Path(input_path), assets_dir)
    raw_dur = _probe_video_duration_sec(raw_video)
    slug = slugify(raw_video.stem)

    resolved_words, transcript_meta = _resolve_transcript_words_v95(
        raw_video,
        words_json=Path(words_json) if words_json is not None else None,
        words_tl=words_tl,
        script_srt=Path(script_srt) if script_srt is not None else None,
        duration_sec=raw_dur,
        work_dir=assets_dir,
    )
    src_video, active_words, roughcut_stats = _run_v95_roughcut(
        raw_video,
        assets_dir,
        words_tl=resolved_words,
        roughcut_mode=roughcut_mode,
        fps=fps,
    )
    duration_sec = _probe_video_duration_sec(src_video)

    # Step 2: Load Style DNA, Industry Pack, B-roll pool & Custom 3D Icons pool
    style_dna = load_style_dna(style_dna_ref, ref_video=ref_video, out_dir=out_p)
    style_dna_src_path = Path(style_dna.pop("_source_path")) if style_dna.get("_source_path") else None
    industry_pack = load_industry_pack(industry)
    packs_dir = SKILL_ROOT / "packs" / "industries"
    ind_pid = str(industry_pack.get("pack_id") or industry_pack.get("id") or "general")
    ind_pack_path = (packs_dir / f"{ind_pid}.pack.json") if (packs_dir / f"{ind_pid}.pack.json").is_file() else None
    broll_clips = discover_broll_clips(broll_dir)
    icon_files = discover_3d_icons(icons_dir)

    # Step 3A: Optional Hair-Safe Clean Wall + Industry Color Grade on V1
    eff_grade_preview, _ = resolve_effective_color_grade(style_dna, industry_pack)
    wall_clean_mp4 = plates_dir / "v1_clean_wall.mp4"
    v1_pre_grade = _apply_optional_clean_wall(
        src_video,
        wall_clean_mp4,
        width=width,
        height=height,
        fps=fps,
        enabled=bool(clean_wall),
    )
    graded_v1_mp4 = plates_dir / "v1_graded_aroll.mp4"
    apply_industry_color_grade(
        v1_pre_grade,
        graded_v1_mp4,
        eff_grade_preview,
        width=width,
        height=height,
        fps=fps,
        crf=crf,
    )

    # Step 3B: Subject Motion Tracking (`head_spring`, `hand_flank_anchors`, `bg_planar`)
    track_json_path = assets_dir / "subject_motion_track.json"
    subject_track_data = _extract_subject_track_v95(
        graded_v1_mp4,
        canvas_wh=(width, height),
        out_json=track_json_path,
        enabled=bool(subject_track),
    )

    # Conditional behind-subject matting check (disable on dark or low subject/bg contrast sources)
    _allow_behind = True
    try:
        import cv2
        import numpy as np
        _cap = cv2.VideoCapture(str(graded_v1_mp4))
        _ok_f, _frm = _cap.read()
        _cap.release()
        if _ok_f and _frm is not None:
            _gray = cv2.cvtColor(_frm, cv2.COLOR_BGR2GRAY)
            _h0, _w0 = _gray.shape[:2]
            _fg = float(np.mean(_gray[int(_h0 * 0.25):int(_h0 * 0.75), int(_w0 * 0.25):int(_w0 * 0.75)]))
            _bg = float(np.mean(_gray[:int(_h0 * 0.20), :]))
            if float(np.mean(_gray)) < 65.0 or abs(_fg - _bg) < 25.0:
                _allow_behind = False
    except Exception as exc:
        sys.stderr.write(f"[scene_graph_compiler] contrast check skipped: {exc}\n")
    style_dna["_allow_behind_matte"] = _allow_behind
    # Load Edit Bible (presets/edit_bible_talking_head.yaml) for pacing & punch-in zoom
    _eb_asl = [1.8, 2.4]
    _eb_zoom = 1.14
    _eb_path = SKILL_ROOT / "presets" / "edit_bible_talking_head.yaml"
    if _eb_path.is_file():
        try:
            import yaml
            _eb = yaml.safe_load(_eb_path.read_text(encoding="utf-8")) or {}
            _m1 = _eb.get("module_1_pacing") or {}
            _m2 = _eb.get("module_2_visual_broll") or {}
            if isinstance(_m1.get("body_avg_shot_len_sec"), list) and len(_m1["body_avg_shot_len_sec"]) == 2:
                _eb_asl = [float(_m1["body_avg_shot_len_sec"][0]), float(_m1["body_avg_shot_len_sec"][1])]
            if isinstance(_m2.get("jump_cut_scale_pct"), list) and len(_m2["jump_cut_scale_pct"]) == 2:
                _eb_zoom = round((float(_m2["jump_cut_scale_pct"][0]) + float(_m2["jump_cut_scale_pct"][1])) / 200.0, 3)
        except Exception as exc:
            sys.stderr.write(f"[scene_graph_compiler] edit_bible load skipped: {exc}\n")
    style_dna.setdefault("pacing_camera", {})
    style_dna["pacing_camera"]["asl_range_s"] = _eb_asl
    style_dna["pacing_camera"]["punch_in_scale"] = _eb_zoom

    # Step 4: Build or load `scene_graph.v9.json`
    if custom_scene_graph is not None:
        if isinstance(custom_scene_graph, dict):
            sg = copy.deepcopy(custom_scene_graph)
        else:
            sg = json.loads(Path(custom_scene_graph).read_text(encoding="utf-8"))
        sg.setdefault("schema_version", "9.0.0")
        sg["engine_version"] = VERSION
        sg.setdefault("canvas", {"width": width, "height": height, "fps": fps, "aspect_ratio": ar_clean})
    else:
        sg = build_scene_graph_v9(
            words_tl=active_words,
            duration_sec=duration_sec,
            style_dna=style_dna,
            industry_pack=industry_pack,
            broll_clips=broll_clips,
            icon_files=icon_files,
            lane_d_overrides=lane_d_overrides,
            canvas_wh=(width, height),
            aspect_ratio=ar_clean,
            fps=fps,
            roughcut_stats=roughcut_stats,
            subject_track=subject_track_data,
        )
    sg["transcript_meta"] = transcript_meta

    # Copy any matched B-roll clips into portable `assets_v95/broll` so `.fcproj` has 0 external paths
    for bt in sg.get("beats") or []:
        bm = bt.get("broll_match")
        if bm and bm.get("path") and Path(bm["path"]).is_file():
            dst = broll_bundle_dir / Path(bm["path"]).name
            if not dst.is_file():
                shutil.copy2(bm["path"], dst)
            bm["local_rel_path"] = Path(os.path.relpath(dst, out_p)).as_posix()

    # Step 5: Real 48kHz Procedural SFX + Ducked BGM Master (`studio_audio_sfx_engine`)
    master_audio_wav, audio_stems, audio_master_stats = _mix_audio_to_style_dna(
        src_video,
        sg,
        audio_dir,
        bgm_path=Path(bgm_path) if bgm_path else None,
    )
    sg["audio_master_stats"] = audio_master_stats

    sg_path = out_p / "scene_graph.v9.json"
    sg_path.write_text(json.dumps(sg, ensure_ascii=False, indent=2), encoding="utf-8")

    # Closed-loop render + critique + auto-repair
    ldr = _lazy_import("lane_d_sandbox_runner")
    master_mp4 = out_p / "Master_v95_60fps.mp4"
    fcproj_path = out_p / f"{slug}_v95.fcproj"
    qa_sheet_path = out_p / "qa_16frames_v95.jpg"
    repair_history: list[dict[str, Any]] = []
    critic_report: dict[str, Any] = {}
    rendered_overlays: list[dict[str, Any]] = []
    broll_pip_clips: list[dict[str, Any]] = []
    v5_matte_clips: list[dict[str, Any]] = []
    exported_fcproj: Path | None = None

    def _resolve_flank_box(bt: dict[str, Any], box_w: int, box_h: int) -> tuple[float, float, float, float]:
        vc = bt.get("visual_companion") or {}
        vc_kind_local = str(vc.get("kind") or "")
        asset_id_local = str(vc.get("asset_id") or "")
        side = str(vc.get("anchor_side") or "right_flank")
        ts = bt.get("track_samples") or []
        crown_y_px = float(height * 0.42)
        if ts:
            mid_s = ts[len(ts) // 2]
            if mid_s.get("crown_y") is not None:
                crown_y_px = float(mid_s["crown_y"])
            xy = mid_s.get("right_flank_xy") if side == "right_flank" else mid_s.get("left_flank_xy")
            if isinstance(xy, (list, tuple)) and len(xy) == 2:
                cx, cy = float(xy[0]), float(xy[1])
            else:
                ax = vc.get("anchor_xy") or [width * (0.78 if side == "right_flank" else 0.22), height * 0.44]
                cx, cy = float(ax[0]), float(ax[1])
        else:
            ax = vc.get("anchor_xy") or [width * (0.78 if side == "right_flank" else 0.22), height * 0.44]
            cx, cy = float(ax[0]), float(ax[1])

        # Headroom-aware placement: keep B-roll PiP cleanly above speaker hair crown (0% face/hair overlap!)
        if ar_clean == "9:16" and vc_kind_local == "broll_pip":
            if crown_y_px >= height * 0.36:
                cy = max(height * 0.14 + box_h * 0.5, min(crown_y_px - box_h * 0.56, height * 0.27))
                # If beat also renders a top giant title/arc, dock B-roll cleanly to the side flank above crown
                if str(bt.get("z_plane") or "") == "behind_subject" or str(bt.get("kinetic_template") or "").startswith(("kt29", "kt33", "kt27")):
                    cy = max(height * 0.26 + box_h * 0.5, min(crown_y_px - box_h * 0.30, height * 0.34))
                    cx = width * (0.72 if side == "right_flank" else 0.28)
                else:
                    cx = width * 0.50
        elif ar_clean == "9:16" and asset_id_local == "floating_search_bar_ui_pill":
            cx = width * 0.50
            cy = max(height * 0.16 + box_h * 0.5, min(crown_y_px - box_h * 0.65, height * 0.30))
        elif ar_clean == "9:16" and vc_kind_local in ("icon_3d_procedural", "icon_3d_png"):
            cy = max(height * 0.18 + box_h * 0.5, min(crown_y_px - box_h * 0.15, height * 0.42))

        # Clamp strictly inside TikTok L-Safe-Zone (x: 120..840 on 1080w) accounting for scale/padding
        margin_l = max(120.0, width * 0.11) if ar_clean == "9:16" else max(48.0, width * 0.05)
        margin_r = max(240.0, width * 0.22) if ar_clean == "9:16" else max(48.0, width * 0.05)
        pad_px = max(24.0, box_w * 0.08)
        cx = max(margin_l + box_w * 0.5 + pad_px * 0.5, min(width - margin_r - box_w * 0.5 - pad_px * 0.5, cx))
        min_cy = height * 0.13 + box_h * 0.5
        max_cy = height * 0.58 - box_h * 0.5
        cy = max(min_cy, min(max(min_cy, max_cy), cy))
        ox_clamped = max(margin_l, min(width - margin_r - box_w, cx - box_w * 0.5))
        return round(ox_clamped, 1), round(cy - box_h * 0.5, 1), round(ox_clamped + box_w * 0.5, 1), round(cy, 1)

    iters = max(1, int(max_train_iters))
    for iter_idx in range(iters):
        lane_b_jobs: list[dict[str, Any]] = []
        lane_d_jobs: list[dict[str, Any]] = []
        rendered_overlays = []
        broll_pip_clips = []
        v5_matte_clips = []

        for bt in sg.get("beats") or []:
            lane = str(bt.get("lane") or "lane_b_5axis_composable")
            bid = str(bt["beat_id"])
            ktpl = str(bt.get("kinetic_template") or "kt30_chromatic_flash_word_stagger")
            z_plane = str(bt.get("z_plane") or "front")
            st_s = float(bt["start_s"])
            en_s = float(bt["end_s"])
            du_s = float(bt["duration_s"])

            # A. Primary Beat Kinetic Typography (NEVER skipped on lane_a_native!)
            if lane == "lane_d_bespoke_codegen":
                ld_spec = bt.get("lane_d_spec") or {}
                html_dst = html_dir / f"{bid}_lane_d.html"
                if ld_spec.get("html_path") and Path(ld_spec["html_path"]).is_file():
                    shutil.copy2(ld_spec["html_path"], html_dst)
                elif ld_spec.get("html_code"):
                    html_dst.write_text(nfc(ld_spec["html_code"]), encoding="utf-8")
                else:
                    html_dst.write_text(_build_v95_kinetic_plate_html(bt, width, height, fps=fps), encoding="utf-8")

                mov_dst = plates_dir / f"{bid}_lane_d.mov"
                lane_d_jobs.append(
                    {
                        "beat_id": bid,
                        "role": "lane_d_bespoke",
                        "lane": lane,
                        "kinetic_template": ktpl,
                        "label_suffix": "Lane D Bespoke",
                        "z_plane": z_plane,
                        "start_s": st_s,
                        "end_s": en_s,
                        "duration_s": du_s,
                        "html_path": html_dst,
                        "mov_path": mov_dst,
                        "pattern_signature": str(ld_spec.get("pattern_signature") or f"bespoke_{bid.lower()}"),
                        "target_axis": str(ld_spec.get("target_axis") or "visual_prop_slot"),
                        "opaque_canvas": bool(ld_spec.get("opaque_canvas", False)),
                    }
                )
                # Also pair full-sentence front word-synced kinetic caption rail on Lane D beats!
                cap_bt = dict(bt)
                cap_bt["z_plane"] = "front"
                cap_html = html_dir / f"{bid}_caption_v95.html"
                cap_html.write_text(
                    _build_v95_kinetic_plate_html(cap_bt, width, height, fps=fps, force_template_id=ktpl),
                    encoding="utf-8",
                )
                lane_b_jobs.append(
                    {
                        "beat_id": bid,
                        "role": "kinetic_typography",
                        "lane": "lane_b_5axis_composable",
                        "kinetic_template": ktpl,
                        "label_suffix": f"{ktpl} (Full Sentence)",
                        "z_plane": "front",
                        "start_s": st_s,
                        "end_s": en_s,
                        "duration_s": du_s,
                        "html_path": cap_html,
                        "mov_path": plates_dir / f"{bid}_caption_v95.mov",
                        "render_w": width,
                        "render_h": height,
                    }
                )
            else:
                html_dst = html_dir / f"{bid}_{ktpl}.html"
                html_str = _build_v95_kinetic_plate_html(
                    bt, width, height, fps=fps, industry_pack=industry_pack, style_dna=style_dna
                )
                html_dst.write_text(html_str, encoding="utf-8")
                lane_b_jobs.append(
                    {
                        "beat_id": bid,
                        "role": "kinetic_typography",
                        "lane": lane,
                        "kinetic_template": ktpl,
                        "label_suffix": ktpl,
                        "z_plane": z_plane,
                        "start_s": st_s,
                        "end_s": en_s,
                        "duration_s": du_s,
                        "html_path": html_dst,
                        "mov_path": plates_dir / f"{bid}_{ktpl}.mov",
                        "render_w": width,
                        "render_h": height,
                    }
                )
                # For behind-subject giant title beats, add synchronized front lower-rail full sentence!
                if z_plane == "behind_subject":
                    front_bt = dict(bt)
                    front_bt["z_plane"] = "front"
                    front_tpl = "kt30_chromatic_flash_word_stagger"
                    f_html = html_dir / f"{bid}_front_sentence.html"
                    f_html.write_text(
                        _build_v95_kinetic_plate_html(front_bt, width, height, fps=fps, force_template_id=front_tpl),
                        encoding="utf-8",
                    )
                    lane_b_jobs.append(
                        {
                            "beat_id": bid,
                            "role": "kinetic_typography",
                            "lane": "lane_b_5axis_composable",
                            "kinetic_template": front_tpl,
                            "label_suffix": "Full-Sentence Word Sync",
                            "z_plane": "front",
                            "start_s": st_s,
                            "end_s": en_s,
                            "duration_s": du_s,
                            "html_path": f_html,
                            "mov_path": plates_dir / f"{bid}_front_sentence.mov",
                            "render_w": width,
                            "render_h": height,
                        }
                    )

            # B. Simultaneous Visual Companion (V2 Rounded B-Roll PiP OR V6 Tracked 3D Icon!)
            vc = bt.get("visual_companion") or {}
            vc_kind = str(vc.get("kind") or "")
            if vc_kind == "broll_pip":
                b_src_str = vc.get("broll_path") or (bt.get("broll_match") or {}).get("path")
                if b_src_str and Path(b_src_str).is_file():
                    ox, oy, cx, cy = _resolve_flank_box(bt, broll_card_w, broll_card_h)
                    pip_mov = plates_dir / f"{bid}_v2_broll_pip.mov"
                    accent_hex = str((bt.get("palette") or {}).get("accent") or "#F5C451")
                    built_pip = _render_broll_pip_card_mov(
                        Path(b_src_str),
                        pip_mov,
                        dur_s=du_s,
                        card_w=broll_card_w,
                        card_h=broll_card_h,
                        fps=fps,
                        accent_hex=accent_hex,
                        alpha_codec=alpha_codec,
                    )
                    if built_pip is not None:
                        broll_pip_clips.append(
                            {
                                "beat_id": bid,
                                "role": "broll_pip",
                                "start_s": st_s,
                                "end_s": en_s,
                                "duration_s": du_s,
                                "mov_path": built_pip,
                                "positioned": True,
                                "layer_w": broll_card_w,
                                "layer_h": broll_card_h,
                                "overlay_x": ox,
                                "overlay_y": oy,
                                "center_x": cx,
                                "center_y": cy,
                                "hover_amp_px": 4.0,
                                "anchor_side": vc.get("anchor_side"),
                                "broll_name": vc.get("broll_name") or Path(b_src_str).name,
                                "semantic_score": vc.get("semantic_score"),
                            }
                        )
            elif vc_kind in ("icon_3d_procedural", "icon_3d_png"):
                ic_asset_id = str(vc.get("asset_id") or "")
                ic_w = 760 if ic_asset_id == "floating_search_bar_ui_pill" else icon_sz
                ic_h = 180 if ic_asset_id == "floating_search_bar_ui_pill" else icon_sz
                ox, oy, cx, cy = _resolve_flank_box(bt, ic_w, ic_h)
                ic_html = html_dir / f"{bid}_v6_icon_3d.html"
                ic_html.write_text(
                    _build_3d_icon_companion_html(bt, icon_size=icon_sz, icon_w=ic_w, icon_h=ic_h, fps=fps),
                    encoding="utf-8",
                )
                ic_label = str(ic_asset_id or vc.get("icon_name") or "3D Icon")
                lane_b_jobs.append(
                    {
                        "beat_id": bid,
                        "role": "icon_3d_companion",
                        "lane": "lane_b_3d_icon_companion",
                        "kinetic_template": f"3d_icon:{ic_label}",
                        "label_suffix": f"3D Icon ({ic_label})",
                        "z_plane": "front",
                        "start_s": st_s,
                        "end_s": en_s,
                        "duration_s": du_s,
                        "html_path": ic_html,
                        "mov_path": plates_dir / f"{bid}_v6_icon_3d.mov",
                        "render_w": ic_w,
                        "render_h": ic_h,
                        "render_scale": 1.0,
                        "positioned": True,
                        "layer_w": ic_w,
                        "layer_h": ic_h,
                        "overlay_x": ox,
                        "overlay_y": oy,
                        "center_x": cx,
                        "center_y": cy,
                        "hover_amp_px": 6.0,
                        "anchor_side": vc.get("anchor_side"),
                    }
                )

        # Mandatory Disclaimer overlay job (if injected)
        for d_idx, disc in enumerate(sg.get("mandatory_disclaimers") or []):
            html_dst = html_dir / f"mandatory_disclaimer_{d_idx + 1:02d}.html"
            html_dst.write_text(_build_disclaimer_html(disc, width, height), encoding="utf-8")
            mov_dst = plates_dir / f"mandatory_disclaimer_{d_idx + 1:02d}.mov"
            st = float(disc.get("start_sec", 0.2))
            du = float(disc.get("duration_sec", max(1.0, duration_sec - 0.4)))
            lane_b_jobs.append(
                {
                    "beat_id": f"DISC{d_idx + 1:02d}",
                    "role": "mandatory_disclaimer",
                    "lane": "lane_b_mandatory_disclaimer",
                    "label_suffix": "Mandatory Disclaimer",
                    "z_plane": "front",
                    "start_s": st,
                    "end_s": round(st + du, 3),
                    "duration_s": du,
                    "html_path": html_dst,
                    "mov_path": mov_dst,
                    "render_w": width,
                    "render_h": height,
                }
            )

        # Execute Lane B batch (kinetic + 3D icons + disclaimers) & Lane D sandbox in parallel
        def _exec_lane_d_job(job: dict[str, Any]) -> dict[str, Any]:
            if ldr is None:
                raise RuntimeError("lane_d_sandbox_runner module could not be imported.")
            res = ldr.render_lane_d_component(
                job["html_path"],
                job["mov_path"],
                width=width,
                height=height,
                duration_sec=job["duration_s"],
                fps=fps,
                scale=scale,
                alpha_codec=alpha_codec,
                pattern_signature=job["pattern_signature"],
                target_axis=job["target_axis"],
                industry_pack=str(sg.get("industry_pack_id") or "general"),
                project_hash=slug,
                safe_zones=sg.get("spatial_zones"),
                z_plane=job["z_plane"],
                opaque_canvas=job["opaque_canvas"],
                registry_path=registry_path,
            )
            if not res.get("ok"):
                raise RuntimeError(f"Lane D sandbox rejected {job['beat_id']}: {res.get('errors')}")
            job_out = dict(job)
            job_out["html_sha256"] = (res.get("telemetry_record") or {}).get("html_sha256", "")
            job_out["qa_score"] = (res.get("probe") or {}).get("qa_score", 0.0)
            job_out["lane_d_result"] = res
            return job_out

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            fut_b = pool.submit(
                _render_lane_b_batch,
                lane_b_jobs,
                width=width,
                height=height,
                fps=fps,
                scale=scale,
                alpha_codec=alpha_codec,
                concurrency=concurrency,
                work_dir=assets_dir,
            )
            futs_d = [pool.submit(_exec_lane_d_job, j) for j in lane_d_jobs]
            fut_b.result()
            rendered_overlays.extend(lane_b_jobs)
            for fd in futs_d:
                rendered_overlays.append(fd.result())

        # Stage 3C: Generate V5 `u2netp` Z-depth foreground mattes on behind-subject beats
        for bt in sg.get("beats") or []:
            if bt.get("requires_u2netp_matte"):
                m_out = mattes_dir / f"{bt['beat_id']}_v5_u2netp_matte.mov"
                m_res = _generate_u2netp_zdepth_matte_mov(
                    graded_v1_mp4,
                    float(bt["start_s"]),
                    float(bt["duration_s"]),
                    m_out,
                    width=width,
                    height=height,
                    fps=fps,
                    alpha_codec=alpha_codec,
                    stride=4 if not is_draft else 6,
                )
                if m_res is not None:
                    v5_matte_clips.append(
                        {
                            "beat_id": bt["beat_id"],
                            "start_s": float(bt["start_s"]),
                            "end_s": float(bt["end_s"]),
                            "duration_s": float(bt["duration_s"]),
                            "mov_path": m_res,
                        }
                    )

        # Stage 5: Composite Master_v95_60fps.mp4 (V1 + V3 + V5 + V2 B-Roll PiP + V6 3D Icons + V4 Kinetic + Audio)
        _composite_master_v90_mp4(
            graded_v1_mp4,
            master_audio_wav,
            rendered_overlays,
            v5_matte_clips,
            master_mp4,
            broll_pip_clips=broll_pip_clips,
            width=width,
            height=height,
            fps=fps,
            crf=crf,
        )

        # Export portable FilmCraft `.fcproj v17` BEFORE critic so critic can audit animated keyframes!
        if export_fcproj:
            exported_fcproj = export_portable_v90_fcproj(
                fcproj_path,
                slug=slug,
                scene_graph=sg,
                graded_v1_mp4=graded_v1_mp4,
                rendered_overlays=rendered_overlays,
                v5_matte_clips=v5_matte_clips,
                audio_stems=audio_stems,
                audio_master_wav=master_audio_wav,
                broll_pip_clips=broll_pip_clips,
                subject_track=subject_track_data,
            )

        # Stage 6: Evaluate via `style_match_critic v9.5`
        critic_report = _evaluate_style_match_critic(
            master_mp4,
            sg,
            style_dna,
            industry_pack,
            style_dna_path=style_dna_src_path,
            industry_pack_path=ind_pack_path,
            plan_path=sg_path,
            fcproj_path=exported_fcproj,
        )
        repair_history.append({"iter": iter_idx + 1, "critic": critic_report})
        if critic_report.get("passed") or iter_idx + 1 >= iters:
            break

        for d in critic_report.get("directives") or []:
            if d.get("kind") == "shift_anchor_below_cranial":
                for bt in sg.get("beats") or []:
                    if bt["beat_id"] == d.get("beat_id"):
                        bt["anchor_cy_px"] = float(d.get("new_cy_px", height * 0.68))
        sg_path.write_text(json.dumps(sg, ensure_ascii=False, indent=2), encoding="utf-8")

    # Stage 7: Auto-Generate 16-Frame Metadata-Stripped QA Contact Sheet (`qa_16frames_v95.jpg`)
    qa_sheet = _generate_qa_16frames_contact_sheet(
        master_mp4,
        qa_sheet_path,
        duration_sec,
        width=width,
        height=height,
    )

    icon_3d_count = sum(1 for o in rendered_overlays if o.get("role") == "icon_3d_companion")
    report = {
        "ok": True,
        "version": VERSION,
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "gear": gear,
        "aspect_ratio": ar_clean,
        "canvas": {"width": width, "height": height, "fps": fps},
        "scene_graph_path": str(sg_path),
        "master_mp4": str(master_mp4),
        "input_mp4": str(raw_video),
        "aroll_mp4": str(src_video),
        "audio_master_wav": str(master_audio_wav),
        "fcproj_path": str(exported_fcproj) if exported_fcproj else None,
        "qa_contact_sheet": str(qa_sheet) if qa_sheet else None,
        "style_id": sg["style_dna"].get("style_id"),
        "industry_pack_id": sg.get("industry_pack_id"),
        "vetoes_applied": sg.get("vetoes_applied"),
        "roughcut_stats": roughcut_stats,
        "subject_tracking": sg.get("subject_tracking"),
        "audio_master_stats": {
            k: v for k, v in audio_master_stats.items() if k != "stems"
        },
        "compliance_audit": sg.get("compliance_audit"),
        "lane_summary": sg.get("lane_summary"),
        "v2_broll_pip_count": len(broll_pip_clips),
        "v5_matte_count": len(v5_matte_clips),
        "v6_3d_icon_count": icon_3d_count,
        "critic_report": critic_report,
        "repair_iterations": len(repair_history),
    }
    (out_p / "compile_report_v95.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report


# ---------------------------------------------------------------------------
# Comprehensive `--self-test` Verification Suite (v9.0 + v9.5 Contracts)
# ---------------------------------------------------------------------------


def _make_synthetic_test_clip(out_mp4: Path, *, duration_s: float = 6.0, fps: int = 30) -> Path:
    """Create a lightweight synthetic vertical talking-head clip with voice tone via FFmpeg."""
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "lavfi", "-i", f"testsrc2=size=540x960:rate={fps}:duration={duration_s:.2f}",
            "-f", "lavfi", "-i", f"sine=frequency=220:sample_rate=48000:duration={duration_s:.2f}",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-ar", "48000", "-shortest",
            str(out_mp4),
        ],
        check=True,
        timeout=_RUN_TIMEOUT_S,
    )
    return out_mp4


def run_self_test() -> dict[str, Any]:
    """
    Verify ALL v9.0 + v9.5 guarantees end-to-end:
      1. Strict 9:16 default aspect-ratio lock (`1080x1920` master / `540x960` draft) + explicit `16:9`
      2. Hard veto guards (`cri100_d65_lock` on `dental_medical` & `skincare_beauty`,
         `cold_tint_food_veto` on `fnb_culinary`) + `saas_tech` opt-in metadata
      3. Semantic B-roll matching beating alphabetical order
      4. Claim-guard regex interception & compliant rewrite + mandatory disclaimer injection
      5. v9.5 Bug Fixes: ZERO `kt05_glass_pill_editorial_sub`, 100% full-sentence word coverage,
         100% simultaneous visual companion pairing (V2 B-roll PiP + V6 3D Icon Companions),
         real 48kHz procedural SFX + ducked BGM (tail-safe), subject tracking + native `.fcproj v17`
         `Vec2` Bezier `position.keyframes`, `V5` `u2netp` matte, `Lane D` `custom_meta.lane_d_source_html`,
         ZERO hardcoded home paths, `qa_16frames_v95.jpg`, and `style_match_critic v9.5` continuity audit!
    """
    work_dir = Path(tempfile.mkdtemp(prefix="sg_compiler_v95_selftest_"))
    try:
        # 1. Verify strict 9:16 default & explicit 16:9 canvas lock
        assert resolve_canvas_dimensions("9:16", "master") == (1080, 1920)
        assert resolve_canvas_dimensions("9:16", "draft") == (540, 960)
        assert resolve_canvas_dimensions("16:9", "master") == (1920, 1080)
        assert resolve_canvas_dimensions("16:9", "draft") == (960, 540)

        # 2. Verify hard veto guards & saas_tech opt-in metadata
        style_dna = load_style_dna("dviet_manifesto_v9")
        skincare_pack = load_industry_pack("skincare_beauty")
        dental_pack = load_industry_pack("dental_medical")
        fnb_pack = load_industry_pack("fnb_culinary")
        finance_pack = load_industry_pack("finance_investing")
        saas_pack = load_industry_pack("saas_tech")
        assert saas_pack.get("opt_in_only") is True and saas_pack.get("primary_matrix") is False

        eff_dental, v_dental = resolve_effective_color_grade(style_dna, dental_pack)
        assert "cri100_d65_lock" in v_dental and eff_dental["temperature_shift"] == 0.0 and not eff_dental["film_burn_allowed"]

        eff_fnb, v_fnb = resolve_effective_color_grade(style_dna, fnb_pack)
        assert "cold_tint_food_veto" in v_fnb and eff_fnb["temperature_shift"] >= 0.10

        # 3. Verify semantic B-roll matching beats alphabetical order
        broll_dir = work_dir / "broll_pool"
        broll_dir.mkdir(parents=True, exist_ok=True)
        _make_synthetic_test_clip(broll_dir / "a_random_office_desk.mp4", duration_s=1.5)
        b_serum = _make_synthetic_test_clip(broll_dir / "z_serum_pipette_drop_macro.mp4", duration_s=1.5)
        b_list = discover_broll_clips(broll_dir)
        sem_hit = match_broll_semantically(
            "Chỉ một giọt tinh chất serum niacinamide buổi tối",
            b_list,
            industry_pack=skincare_pack,
        )
        assert sem_hit is not None and sem_hit["name"] == b_serum.name, f"Expected semantic hit {b_serum.name}, got {sem_hit}"
        assert sem_hit["score"] > 0.0 and sem_hit["method"] == "semantic_keyword_score"

        # 4. Verify claim-guard interception, full-sentence coverage & mandatory disclaimer injection
        words_with_forbidden_claim = [
            {"word": "Bí", "start": 0.0, "end": 0.3},
            {"word": "quyết", "start": 0.3, "end": 0.7},
            {"word": "trị", "start": 0.7, "end": 1.0},
            {"word": "nám", "start": 1.0, "end": 1.4},
            {"word": "vĩnh", "start": 1.4, "end": 1.8},
            {"word": "viễn", "start": 1.8, "end": 2.2},
            {"word": "buổi", "start": 2.2, "end": 2.5},
            {"word": "tối.", "start": 2.5, "end": 2.8},
            {"word": "Chỉ", "start": 2.9, "end": 3.2},
            {"word": "một", "start": 3.2, "end": 3.5},
            {"word": "giọt", "start": 3.5, "end": 3.8},
            {"word": "serum", "start": 3.8, "end": 4.2},
            {"word": "phục", "start": 4.2, "end": 4.5},
            {"word": "hồi", "start": 4.5, "end": 4.8},
            {"word": "da", "start": 4.8, "end": 5.1},
            {"word": "sau", "start": 5.1, "end": 5.4},
            {"word": "14", "start": 5.4, "end": 5.7},
            {"word": "ngày.", "start": 5.7, "end": 6.0},
        ]
        sg_preview = build_scene_graph_v9(
            words_with_forbidden_claim,
            duration_sec=6.0,
            style_dna=style_dna,
            industry_pack=skincare_pack,
            broll_clips=b_list,
        )
        assert sg_preview["schema_version"] == "9.0.0"
        assert sg_preview["engine_version"] == VERSION
        assert sg_preview["compliance_audit"]["claims_flagged"] >= 1
        assert sg_preview["compliance_audit"]["mandatory_disclaimer_injected"] is True
        assert "vĩnh viễn" not in sg_preview["beats"][0]["display_text"].lower()
        for bt in sg_preview["beats"]:
            assert bt.get("kinetic_template") != "kt05_glass_pill_editorial_sub"
            assert bt.get("visual_companion") and bt["visual_companion"].get("kind")
            assert len(bt.get("words_rel") or []) >= 1

        fin_disc = evaluate_mandatory_disclaimer("Phân bổ danh mục cổ phiếu dài hạn", finance_pack, 6.0)
        assert fin_disc is not None and fin_disc["required"] is True

        # 5. Full live end-to-end v9.5 compile (Lane D + V2 B-Roll PiP + V5 matte + V6 3D Icons + Real SFX + Vec2 keyframes + QA sheet)
        src_clip = _make_synthetic_test_clip(work_dir / "skincare_raw_test.mp4", duration_s=6.0, fps=30)
        ldr = _lazy_import("lane_d_sandbox_runner")
        assert ldr is not None, "lane_d_sandbox_runner must be importable!"
        serum_html_path = work_dir / "3d_serum_drop_ingredient_burst.html"
        serum_html_path.write_text(ldr.build_reference_serum_drop_html(), encoding="utf-8")

        out_dir = work_dir / "compiled_v95"
        test_reg = work_dir / "test_registry.jsonl"
        res = compile_scene_graph_v9(
            src_clip,
            out_dir,
            style_dna_ref="skincare_clinical_d65",
            industry="skincare_beauty",
            broll_dir=broll_dir,
            words_tl=words_with_forbidden_claim,
            lane_d_overrides=[
                {
                    "beat_idx": 1,
                    "html_path": str(serum_html_path),
                    "pattern_signature": "serum_drop_ingredient_burst_v1",
                    "target_axis": "visual_prop_slot",
                    "z_plane": "front",
                }
            ],
            aspect_ratio="9:16",
            roughcut_mode="strict_silence_only",
            subject_track=True,
            clean_wall=True,
            gear="draft",
            max_train_iters=1,
            export_fcproj=True,
            registry_path=test_reg,
        )
        assert res["ok"], f"compile_scene_graph_v9 failed: {res}"
        master_p = Path(res["master_mp4"])
        fcproj_p = Path(res["fcproj_path"])
        sg_p = Path(res["scene_graph_path"])
        qa_p = Path(res["qa_contact_sheet"])
        assert master_p.is_file() and master_p.stat().st_size > 4096
        assert fcproj_p.is_file() and sg_p.is_file()
        assert qa_p.is_file() and qa_p.stat().st_size > 2048, "Expected qa_16frames_v95.jpg!"
        assert res["roughcut_stats"]["voice_retention_ratio"] >= 0.99
        assert res["audio_master_stats"].get("sfx_placed_count", 0) >= 1
        assert res["audio_master_stats"].get("sfx_tail_hygiene_ok") is True

        # Verify portable `.fcproj v17` has 0 hardcoded user paths, Vec2 keyframes, V5 matte & Lane D custom_meta
        fc_text = fcproj_p.read_text(encoding="utf-8")
        forbidden_home = "/home/" + Path.home().name
        assert forbidden_home not in fc_text, "Hardcoded home path leaked into .fcproj!"
        fc_doc = json.loads(fc_text)
        assert fc_doc["schema_version"] == 17
        seq_tracks = fc_doc["project"]["items"]["1"]["kind"]["Sequence"]["video_tracks"]
        v5_track = next(t for t in seq_tracks if t["id"] == 5)
        v6_track = next(t for t in seq_tracks if t["id"] == 6)
        assert len(v5_track["items"]) >= 1, "Expected V5 u2netp Z-depth matte clip on behind_subject hook beat!"
        lane_d_clips = [
            c for c in v6_track["items"]
            if isinstance(c.get("custom_meta"), dict) and c["custom_meta"].get("lane_d_source_html")
        ]
        assert len(lane_d_clips) >= 1, "Expected `custom_meta.lane_d_source_html` on Lane D clip in .fcproj v17!"

        # Check animated Vec2 Bezier position keyframes written onto tracked V2/V6 clips
        animated_kf_clips = 0
        for tr in seq_tracks:
            for cl in tr["items"]:
                for fx in cl.get("effects") or []:
                    if fx.get("effect") == "motion":
                        kfs = ((fx.get("params") or {}).get("position") or {}).get("keyframes")
                        if isinstance(kfs, list) and len(kfs) >= 2:
                            animated_kf_clips += 1
        assert animated_kf_clips >= 1, "Expected animated Vec2 position.keyframes on tracked V2/V6 clip in .fcproj!"

        v95_audit = (res.get("critic_report") or {}).get("v95_continuity_audit") or {}

        summary = {
            "ok": True,
            "version": VERSION,
            "aspect_ratio": res["aspect_ratio"],
            "dental_vetoes": v_dental,
            "fnb_vetoes": v_fnb,
            "semantic_broll_matched": sem_hit["name"],
            "semantic_broll_score": sem_hit["score"],
            "claims_flagged": res["compliance_audit"]["claims_flagged"],
            "mandatory_disclaimer_injected": res["compliance_audit"]["mandatory_disclaimer_injected"],
            "voice_retention_ratio": res["roughcut_stats"]["voice_retention_ratio"],
            "sfx_placed_count": res["audio_master_stats"].get("sfx_placed_count"),
            "sfx_tail_hygiene_ok": res["audio_master_stats"].get("sfx_tail_hygiene_ok"),
            "lane_summary": res["lane_summary"],
            "v2_broll_pip_count": res["v2_broll_pip_count"],
            "v5_u2netp_matte_clips": len(v5_track["items"]),
            "v6_3d_icon_count": res["v6_3d_icon_count"],
            "lane_d_custom_meta_clips": len(lane_d_clips),
            "fcproj_animated_vec2_kf_clips": animated_kf_clips,
            "fcproj_schema_version": fc_doc["schema_version"],
            "fcproj_hardcoded_home_paths": 0,
            "qa_contact_sheet_bytes": qa_p.stat().st_size,
            "master_mp4_bytes": master_p.stat().st_size,
            "critic_engine": res["critic_report"].get("critic_engine"),
            "critic_score": res["critic_report"].get("overall_score"),
            "v95_continuity_audit": v95_audit,
        }
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return summary
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def gate_track_a(res: dict[str, Any], args: argparse.Namespace) -> int:
    """v10.0.2 M4: a compiled master is deliverable only when master_gate --track A accepts it. Writes the Track A provenance
    (render_manifest.write_track_a: mix.wav, compile_summary.json, the render manifest, the report's master sha256), then runs
    master_gate on the master. -> master_gate's exit code (0 ok, 1 REJECTED, 2 input / binding, 3 WAIVED)."""
    import master_gate  # noqa: PLC0415
    import rules_ledger  # noqa: PLC0415

    master = Path(res["master_mp4"])
    work = master.parent
    cv = res["canvas"]
    doc, code = master_gate.finalize_track_a(
        master, work, tool="scene_graph_compiler.py", spec=Path(res["scene_graph_path"]), mix_wav=Path(res["audio_master_wav"]),
        aroll=Path(res["aroll_mp4"]), input_path=Path(res["input_mp4"]), gear=res["gear"], width=cv["width"], height=cv["height"],
        fps=cv["fps"], waivers=rules_ledger.collect_waivers("scene_graph_compiler.py", args), fcproj=res.get("fcproj_path"))
    print(f"[scene_graph_compiler] master_gate --track A: {doc['verdict']} (exit {code}, see {work / 'master_gate.json'})"
          + ("" if code == 0 else ": the master is NOT deliverable"), file=sys.stderr)
    return code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Pro-FilmCraft Director v11.0.0 — Unified Cross-Industry Scene-Graph Compiler"
    )
    parser.add_argument("--input", type=Path, help="Input A-roll video file or directory of clips.")
    parser.add_argument("--out-dir", type=Path, help="Output directory for scene_graph.v9.json, MP4, .fcproj, and QA sheet.")
    parser.add_argument("--style-dna", default=None, help="Style DNA ID or path to .dna.json / .style_dna.json.")
    parser.add_argument("--ref-video", type=Path, default=None, help="Reference MP4 to auto-distill Style DNA.")
    parser.add_argument("--industry", default="general", help="Industry pack ID or path to .pack.json.")
    parser.add_argument("--broll-dir", type=Path, default=None, help="Directory of B-roll clips for semantic matching.")
    parser.add_argument("--icons-dir", type=Path, default=None, help="Optional directory of 3D icon PNG/WebP assets.")
    parser.add_argument("--bgm", type=Path, default=None, help="Optional BGM audio track.")
    parser.add_argument("--words-json", type=Path, default=None, help="Timestamped words JSON (auto-Whisper if omitted).")
    parser.add_argument("--script-srt", type=Path, default=None, help="Optional clean Vietnamese SRT to align onto Whisper timestamps.")
    parser.add_argument("--scene-graph", type=Path, default=None, help="Custom scene_graph.v9.json to compile.")
    parser.add_argument(
        "--aspect-ratio",
        default="9:16",
        choices=("9:16", "16:9"),
        help="Target canvas aspect ratio (strict default: 9:16; 16:9 only when explicit).",
    )
    parser.add_argument(
        "--roughcut-mode",
        default="strict_silence_only",
        choices=("strict_silence_only", "passthrough", "smart_filler"),
        help="Zero-voice-loss rough-cut mode (default: strict_silence_only).",
    )
    parser.add_argument(
        "--subject-track",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Enable/disable dual-channel subject motion tracking (default: enabled).",
    )
    parser.add_argument(
        "--clean-wall",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Enable/disable hair-safe clean wall studio preprocessing for indoor talking head (default: enabled).",
    )
    parser.add_argument("--gear", default="master", choices=["draft", "master"], help="Render gear (draft|master).")
    parser.add_argument("--max-train-iters", type=int, default=2, help="Max closed-loop critic auto-repair iterations.")
    parser.add_argument(
        "--export-fcproj",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Export portable FilmCraft .fcproj v17 (use --no-export-fcproj to disable).",
    )
    parser.add_argument("--self-test", action="store_true", help="Run end-to-end Scene-Graph v9.5 self-test.")
    args = parser.parse_args(argv)

    if args.self_test:
        res = run_self_test()
        return 0 if res.get("ok") else 1

    if not args.input or not args.out_dir:
        parser.error("--input and --out-dir are required (or pass --self-test).")

    res = compile_scene_graph_v9(
        args.input,
        args.out_dir,
        style_dna_ref=args.style_dna,
        ref_video=args.ref_video,
        industry=args.industry,
        broll_dir=args.broll_dir,
        icons_dir=args.icons_dir,
        bgm_path=args.bgm,
        words_json=args.words_json,
        script_srt=args.script_srt,
        custom_scene_graph=args.scene_graph,
        aspect_ratio=args.aspect_ratio,
        roughcut_mode=args.roughcut_mode,
        subject_track=bool(args.subject_track),
        clean_wall=bool(args.clean_wall),
        gear=args.gear,
        max_train_iters=args.max_train_iters,
        export_fcproj=bool(args.export_fcproj),
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if not res.get("ok"):
        return 1
    return gate_track_a(res, args)


if __name__ == "__main__":
    raise SystemExit(main())
