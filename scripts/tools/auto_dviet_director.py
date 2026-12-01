#!/usr/bin/env python3
"""
auto_dviet_director.py (v8.0.0) — 1-Command Autonomous `@__dviet` Video Editor Orchestrator,
4-Plane Z-Depth Light-Wrap Renderer, Portable `.fcproj` Exporter & Closed-Loop Style Trainer.

Orchestrates all 6 `v8.0` Studio Sub-Engines with ZERO hardcoded machine paths:
  - Stage 1: Ingest & Zero-Drift Rough-Cut (`probe_and_align` / `faster-whisper` +
             `auto_roughcut_vi.run_auto_roughcut_vi` + `calibrate_aroll_rig_geometry`)
  - Stage 2: 6-State `@__dviet` Wave-Pacing & Anti-Monotony Plan
             (`dviet_state_machine_planner.plan_dviet_v80_autonomous_edit`)
  - Stage 3: Parallel `60fps` Kinetic Typography (`kt01..kt16`, including `kt13` behind-subject,
             `kt14` luminance blend, `kt15` 3D clone strobe, `kt16` Polaroid flash finisher with
             captured hero `snapshot_data_uri`) + Full-Canvas 3D Studio Web Plates (`ST03`,
             `0` boxed speaker cards, `0` corner Squircle PiP!)
  - Stage 4: 100% Self-Contained Studio Audio Mix (`-14.0 LUFS / <= -1.2 dBTP`,
             `380Hz -> 18kHz` Bark Underwater LPF sweep, `-inf dB` `bgm_stops` silence vacuum,
             `10–16 / 40s` causal organic foley SFX, `verify_voice_envelope_sync`)
  - Stage 5: 4-Plane Z-Depth Sandwich (`Z0 -> Z1 -> Z2 -> Z3 -> ScreenVFX`), Kodak 2383 Film
             Grade, `u2netp` Decontaminated Subject Alpha + `compute_directional_typo_lightwrap`,
             `SmoothCameraTrack` `C²` Zoom + `1/3` Asymmetric Reframe, Edge Optical Film-Burn,
             and Portable FilmCraft `.fcproj` (`schema_version: 17`)
  - Stage 6: Closed-Loop `@__dviet` Style Discriminator Training & Auto-Repair
             (`dviet_style_discriminator.evaluate_dviet_parity` in BOTH blind & plan/words modes
             -> `apply_discriminator_auto_repair` + dirty-component re-render until `>= 88.0` PASS!)

CLI Usage:
  python3 scripts/tools/auto_dviet_director.py \
    --input <video_or_dir_or_fcproj> \
    --out-dir <dir> \
    [--broll-dir <dir>] \
    [--bgm <audio_path>] \
    [--words-json <cached_words.json>] \
    [--style dviet_signature] \
    [--color-world emerald_cream_7707] \
    [--max-train-iters 2] \
    [--gear master|draft] \
    [--export-fcproj]
"""
from __future__ import annotations

import argparse
import base64
from collections.abc import Sequence
import hashlib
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
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

VERSION = "10.0.0"
SKILL_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = SKILL_ROOT / "scripts"
TOOLS_DIR = SCRIPTS_DIR / "tools"

for _p in (str(SCRIPTS_DIR), str(TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import asr_fixes as _asr  # noqa: E402
import auto_roughcut_vi as _arc  # noqa: E402
import dviet_smooth_camera_engine as _cam  # noqa: E402
import dviet_state_machine_planner as _pln  # noqa: E402
import dviet_style_discriminator as _dsc  # noqa: E402
import fast_studio_compositor as _fsc  # noqa: E402
import flash_presets as _flash  # noqa: E402
import probe_and_align as _paa  # noqa: E402
import studio_audio_sfx_engine as _aud  # noqa: E402
import web_plate_builder as _wpb  # noqa: E402

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
TICKS_PER_SEC = 254016000000.0

_RUN_TIMEOUT_S = 1800.0  # ffmpeg passes; a hang raises (subprocess.TimeoutExpired / RuntimeError) naming the command

COLOR_WORLD_TO_JEWEL: dict[str, str] = {
    "podcast_amber_orbit": "gold",
    "emerald_cream_7707": "emerald",
    "amber_obsidian_7706": "gold",
    "sapphire_porcelain_7688": "ice_cyan",
    "violet_studio_7677": "#8C6CFF",
}

COLOR_WORLD_TO_KODAK_PRESET: dict[str, str] = {
    "podcast_amber_orbit": "pine_teal_warm",
    "emerald_cream_7707": "emerald_cream",
    "amber_obsidian_7706": "pine_teal_warm",
    "sapphire_porcelain_7688": "pine_teal_warm",
    "violet_studio_7677": "pine_teal_warm",
}


# ---------------------------------------------------------------------------
# General Helpers & Text Formatting
# ---------------------------------------------------------------------------

def nfc(val: Any) -> str:
    if val is None:
        return ""
    return " ".join(unicodedata.normalize("NFC", str(val)).split())


def slugify_name(raw: str) -> str:
    s = unicodedata.normalize("NFD", str(raw).replace("đ", "d").replace("Đ", "D"))
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    s = re.sub(r"[^A-Za-z0-9_-]+", "_", s).strip("_")
    return s or "dviet_project_v80"


_VI_ASR_LOANWORD_FIXES: dict[str, str] = {
    "prom": "Prompt",
    "promt": "Prompt",
}


def _clean_asr_tok(w: str) -> str:
    stripped = w.strip(" ,.;:!?\"'()[]{}…—–-")
    low = stripped.lower()
    if low in _VI_ASR_LOANWORD_FIXES:
        return _VI_ASR_LOANWORD_FIXES[low]
    return stripped


def title_case_vi(text: str, max_words: int = 5) -> str:
    trimmed = _pln.trim_dangling_vi_phrase(nfc(text), max_words=max_words, preserve_compounds=True)
    toks = [_clean_asr_tok(w) for w in trimmed.split() if _clean_asr_tok(w)]
    if not toks:
        return "Chuẩn Điện Ảnh"
    return " ".join(w[:1].upper() + w[1:] for w in toks)


def compact_words(text: str, max_words: int = 3, uppercase: bool = False) -> str:
    trimmed = _pln.trim_dangling_vi_phrase(nfc(text), max_words=max_words, preserve_compounds=True)
    toks = [_clean_asr_tok(w) for w in trimmed.split() if _clean_asr_tok(w)]
    joined = " ".join(toks) if toks else "điểm nhấn"
    return joined.upper() if uppercase else joined


def hex_to_bgr(hex_str: str, default: tuple[int, int, int] = (234, 244, 238)) -> tuple[int, int, int]:
    s = str(hex_str or "").strip().lstrip("#")
    if len(s) == 6:
        try:
            r = int(s[0:2], 16)
            g = int(s[2:4], 16)
            b = int(s[4:6], 16)
            return (b, g, r)
        except ValueError:   # not a hex colour: the default (same result as before, no bare `pass`)
            return default
    return default


def policy_priors_cache_path() -> Path:
    env_p = os.environ.get("PRO_FILMCRAFT_POLICY_PRIORS", "").strip()
    if env_p:
        return Path(env_p).expanduser().resolve()
    return (Path.home() / ".cache" / "pro-filmcraft-director" / "dviet_policy_priors.jsonl").resolve()


def strip_deliverable_metadata(file_path: Path) -> None:
    """Losslessly strip creator/tool metadata via local `strip_metadata.py` when present."""
    _wpb.strip_media_metadata_if_available(file_path)


# ---------------------------------------------------------------------------
# Stage 1 Helpers: Whisper Raw Alignment & B-Roll Discovery
# ---------------------------------------------------------------------------

def discover_external_broll_clips(broll_dir: Path | None) -> list[dict[str, Any]]:
    if broll_dir is None:
        return []
    bd = Path(broll_dir).expanduser().resolve()
    if not bd.is_dir():
        return []
    clips: list[dict[str, Any]] = []
    candidates = sorted(
        p for p in bd.iterdir()
        if p.is_file() and p.suffix.lower() in VIDEO_EXTS and not p.name.startswith((".", "_"))
    )
    if not candidates:
        candidates = sorted(
            p for p in bd.rglob("*")
            if p.is_file()
            and p.suffix.lower() in VIDEO_EXTS
            and not any(part.startswith((".", "_frames")) for part in p.relative_to(bd).parts)
        )
    for idx, vf in enumerate(candidates):
        try:
            info = _arc.probe_media_info(vf)
            dur = float(info["duration_s"])
            if dur >= 0.4:
                clips.append(
                    {
                        "id": f"broll_{idx+1:02d}_{vf.stem[:24]}",
                        "path": str(vf.resolve()),
                        "dur_s": round(dur, 4),
                        "width": info["width"],
                        "height": info["height"],
                    }
                )
        except Exception:
            continue
    return clips


def transcribe_raw_video_words_if_needed(
    input_path: Path,
    work_dir: Path,
    *,
    words_json: Path | None = None,
    whisper_model: str = "small",
) -> Any:
    """
    If `--words-json` is provided, return it directly.
    Otherwise, when `input_path` is a raw video/audio file without pre-existing `words_tl`,
    run `probe_and_align.run_single_pass_whisper` (`faster-whisper` `int8` + `S04` 20ms RMS onset
    tightening) and cache `<work_dir>/words_raw_whisper.json`.
    """
    if words_json is not None:
        wj = Path(words_json).expanduser().resolve()
        if not wj.is_file():
            raise FileNotFoundError(f"--words-json file not found: {wj}")
        return wj

    mode = _arc.detect_roughcut_input_mode(input_path)
    if mode != "raw_video":
        return None

    work_dir.mkdir(parents=True, exist_ok=True)
    cached_whisper = work_dir / "words_raw_whisper.json"
    if cached_whisper.is_file():
        return cached_whisper

    cmd = [
        "ffmpeg", "-v", "error",
        "-i", str(input_path),
        "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, timeout=_RUN_TIMEOUT_S)
    if proc.returncode != 0 or not proc.stdout:
        return None

    pcm_16k = np.frombuffer(proc.stdout, dtype=np.float32).copy()
    try:
        raw_words, speech_segments = _paa.run_single_pass_whisper(
            pcm_16k,
            whisper_model_name=whisper_model,
            language="vi",
            has_ground_truth_script=False,
            use_vad=True,
        )
        pauses = _paa.find_pauses(pcm_16k, sr=16000)
        if raw_words and pauses:
            raw_words, _ = _paa.tighten_raw_words_onsets(raw_words, speech_segments, pauses)
        if raw_words:
            payload = {
                "source_path": str(input_path.resolve()),
                "whisper_model": whisper_model,
                "word_count": len(raw_words),
                "words": raw_words,
                "segments": speech_segments,
            }
            cached_whisper.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            return cached_whisper
    except Exception as exc:
        print(f"[WARN] Whisper alignment fallback triggered ({exc}); using acoustic VAD.")
    return None


def write_cut_words_aligned_json(words_tl_cut: Sequence[Sequence[Any]], out_json: Path) -> Path:
    """Write normalized dict-list format consumed by both `dviet_style_discriminator` and planners."""
    records = [
        {
            "word": nfc(item[0]),
            "start": round(float(item[1]), 4),
            "end": round(float(item[2]), 4),
            "tl_start_ms": round(float(item[1]) * 1000.0, 1),
            "tl_end_ms": round(float(item[2]) * 1000.0, 1),
        }
        for item in words_tl_cut
        if len(item) >= 3
    ]
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps({"words": records}, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_json


# ---------------------------------------------------------------------------
# Stage 2 Helpers: 3-Zone Spatial Harmony Refinement (`Upper` / `Mid-Behind` / `Chest`)
# ---------------------------------------------------------------------------

_BROLL_SAFE_ZONE_CACHE: dict[tuple[str, int], dict[str, Any]] = {}


def detect_broll_text_safe_zone(
    broll_path: str | Path | None,
    *,
    play_dur_s: float = 1.2,
    window_h: int = 380,
) -> dict[str, Any]:
    """
    Fix #3 — B-Roll Pre-Baked Text Safe-Zone Detector:
      - Samples `3` frames across the played portion `[0, play_dur_s]` of `broll_path` at `1080x1920`.
      - Computes morphological `19x19` Top-Hat + horizontal Sobel/Canny text-edge row profile `E(y)`
        across `y in [140, 1780]`.
      - Finds the lowest-density `380px`-tall vertical window `y_clean` (`best_cy`), OR suppresses
        front typography (`suppress_overlay = True`) if the B-roll is already a dense full-screen
        graphic card (`card_occupancy > 0.65` or `min_window_glyph_density > 0.0025`).
    """
    if not broll_path:
        return {"best_cy": 1340.0, "card_occupancy": 0.0, "glyph_density": 0.0, "suppress_overlay": False}
    bp = Path(str(broll_path))
    if not bp.is_file():
        return {"best_cy": 1340.0, "card_occupancy": 0.0, "glyph_density": 0.0, "suppress_overlay": False}

    dur_bucket = max(1, int(round(play_dur_s * 4.0)))
    cache_k = (str(bp.resolve()), dur_bucket)
    if cache_k in _BROLL_SAFE_ZONE_CACHE:
        return _BROLL_SAFE_ZONE_CACHE[cache_k]

    try:
        info = _arc.probe_media_info(bp)
        clip_dur = max(0.3, float(info.get("duration_s") or play_dur_s))
    except Exception:
        clip_dur = max(0.3, float(play_dur_s))

    eff_span = min(clip_dur, max(0.45, float(play_dur_s)))
    sample_ts = [round(eff_span * frac, 3) for frac in (0.18, 0.50, 0.82)]
    k_tophat = cv2.getStructuringElement(cv2.MORPH_RECT, (19, 19))
    k_close_1d = np.ones((280, 1), dtype=np.uint8)

    E = np.zeros(1920, dtype=np.float64)
    G = np.zeros(1920, dtype=np.float64)
    valid_samples = 0
    for t_s in sample_ts:
        cmd = [
            "ffmpeg", "-v", "error",
            "-ss", f"{max(0.0, min(clip_dur - 0.04, t_s)):.3f}",
            "-i", str(bp),
            "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920",
            "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "bgr24", "-",
        ]
        pr = subprocess.run(cmd, capture_output=True, timeout=_RUN_TIMEOUT_S)
        if pr.returncode != 0 or len(pr.stdout) != 1080 * 1920 * 3:
            continue
        bgr = np.frombuffer(pr.stdout, dtype=np.uint8).reshape(1920, 1080, 3)
        g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        th = cv2.morphologyEx(g, cv2.MORPH_TOPHAT, k_tophat)
        gx = np.abs(cv2.Sobel(th, cv2.CV_32F, 1, 0, ksize=3))
        can = (cv2.Canny(th, 50, 130) > 0).astype(np.float64)
        glyph_px = ((th > 52) & (gx > 85.0)).astype(np.float64)
        row_g = glyph_px[:, 80:1000].mean(axis=1)
        row_e = 0.75 * row_g + 0.25 * can[:, 80:1000].mean(axis=1)
        G += row_g
        E += row_e
        valid_samples += 1

    if valid_samples == 0:
        res = {"best_cy": 1340.0, "card_occupancy": 0.0, "glyph_density": 0.0, "suppress_overlay": False}
        _BROLL_SAFE_ZONE_CACHE[cache_k] = res
        return res

    G /= float(valid_samples)
    E /= float(valid_samples)

    active_u8 = ((G > 0.0035).astype(np.uint8).reshape(1920, 1)) * 255
    card_band = (cv2.morphologyEx(active_u8, cv2.MORPH_CLOSE, k_close_1d).ravel() > 0).astype(np.float64)
    card_occ = float(card_band[140:1780].mean())

    win = max(240, int(window_h))
    cs_cost = np.cumsum(np.insert(E + 0.025 * card_band, 0, 0.0))
    cs_g = np.cumsum(np.insert(G, 0, 0.0))
    best_y0 = min(
        range(140, 1780 - win + 1),
        key=lambda y0: (cs_cost[y0 + win] - cs_cost[y0]) / win + 1e-5 * abs((y0 + win // 2) - 1380),
    )
    best_cy = float(best_y0 + win // 2)
    best_g = float((cs_g[best_y0 + win] - cs_g[best_y0]) / win)
    suppress = bool((card_occ > 0.65) or (best_g > 0.0025))

    res = {
        "best_cy": round(best_cy, 1),
        "window_y": [int(best_y0), int(best_y0 + win)],
        "card_occupancy": round(card_occ, 4),
        "glyph_density": round(best_g, 6),
        "suppress_overlay": suppress,
    }
    _BROLL_SAFE_ZONE_CACHE[cache_k] = res
    return res


def harmonize_plan_spatial_zones(
    plan: dict[str, Any],
    rig_profile: dict[str, Any],
    *,
    chest_bias: float = 0.0,
) -> dict[str, Any]:
    """
    Harmonize `anchor_xy` across `Upper Editorial` (`Y in [410, 520]`), `Mid Behind-Subject`
    (`Y in [660, 740]` intersecting `Z2` hair crown for authentic 3D depth occlusion + light-wrap),
    `Chest Tactile Rail` (`Y in [1330, 1470]` below `chin_y`, `0%` face contact!), and B-Roll
    safe-zone `E(y)` windows (`0%` text-on-text collision on graphic B-rolls!).
    For `podcast_amber_orbit`, preserves the 6-piece Podcast Amber Orbit coordinates (`kt17..kt22`).
    """
    if str(plan.get("style_preset") or "").strip().lower() == "podcast_amber_orbit":
        plan["metrics"] = _pln.compute_plan_metrics(plan)
        return plan
    crown_y = float(rig_profile.get("hair_crown_y") or 800.0)
    chin_y = float(rig_profile.get("chin_y") or 1140.0)
    shots_by_id = {sh["shot_id"]: sh for sh in plan.get("shots", [])}

    # Ensure ST03 Light Explainer flips showcase distinct 3D Studio Web Plates (`frosted_glass_bento_steps` & `isometric_3d_prompt_browser`)
    plate_cycle = ("frosted_glass_bento_steps", "isometric_3d_prompt_browser", "skewed_3d_polaroid_trio")
    used_plate_tpls: set[str] = set()
    for p_idx, pl in enumerate(plan.get("studio_plates_3d", [])):
        if p_idx == 0 or pl["template"] in used_plate_tpls:
            new_tpl = plate_cycle[p_idx % len(plate_cycle)]
            pl["template"] = new_tpl
            sh_p = shots_by_id.get(pl["shot_id"])
            if sh_p is not None:
                sh_p["studio_plate_template"] = new_tpl
        used_plate_tpls.add(pl["template"])

    zdepth_y = round(max(660.0, min(740.0, crown_y - 95.0)), 1)
    chest_y_base = round(max(1335.0, min(1455.0, chin_y + 155.0)), 1)
    upper_safe_y = round(max(420.0, min(515.0, crown_y - 340.0)), 1)

    upper_wall_used = 0
    fg_aroll_counter = 0
    kept_typo_sched: list[dict[str, Any]] = []
    for tp in plan.get("typography_schedule", []):
        tpl = tp["template"]
        sh = shots_by_id.get(tp["shot_id"], {})
        cam_x = float((sh.get("camera") or {}).get("x_offset_px") or 0.0)

        tp["has_pill_badge"] = False
        tp["badge_text"] = ""

        if sh.get("state") == "ST04_LUMINANCE_BLEND_BROLL" or tpl == "kt14_luminance_blend_invert_kinetic":
            b_src_p = ((sh.get("broll_source") or {}).get("path")) if sh else None
            safe_z = detect_broll_text_safe_zone(b_src_p, play_dur_s=float(sh.get("dur_s") or 1.2), window_h=380)
            if sh:
                sh["broll_text_safe_zone"] = safe_z
            if safe_z["suppress_overlay"]:
                # Dense graphic B-roll (>65% occupied) — suppress redundant front text (`0%` collision!)
                continue
            tp["anchor_xy"] = [540.0, float(safe_z["best_cy"])]
            fg_aroll_counter += 1
            kept_typo_sched.append(tp)
            continue

        if tpl == "kt13_zdepth_giant_editorial_sandwich" or tp.get("z_plane") == "behind_subject":
            tp["z_plane"] = "behind_subject"
            tp["anchor_xy"] = [540.0, zdepth_y]
        elif tpl == "kt15_clone_wall_3d_strobe_hook":
            tp["anchor_xy"] = [540.0, 465.0]
        elif tpl == "kt16_shutter_polaroid_flash_finisher":
            tp["anchor_xy"] = [540.0, 960.0]
        elif tpl == "kt05_wall_spatial_counterpoint" and abs(cam_x) >= 95.0 and upper_wall_used < (0 if chest_bias > 0.05 else 1):
            tp["anchor_xy"] = [540.0, upper_safe_y]
            upper_wall_used += 1
        else:
            jitter_y = (-24.0, 0.0, 26.0)[fg_aroll_counter % 3]
            tp["anchor_xy"] = [540.0, round(max(1315.0, min(1475.0, chest_y_base + jitter_y)), 1)]
            if tpl == "kt11_cranial_svg_arc_or_tilt":
                tp["z_plane"] = "foreground_over_subject"
            fg_aroll_counter += 1
        kept_typo_sched.append(tp)

    plan["typography_schedule"] = kept_typo_sched

    # On flagship `ST02` `kt13` behind-subject shots, lift speaker subtly (`y_offset_px` in [-90, -40])
    # while keeping `scale >= 1.11` so bottom shoulders stay 100% flush at `y=1920` and head occludes `kt13`!
    target_crown_lift = -max(42.0, min(90.0, crown_y - 758.0))
    kt13_shot_ids = {
        tp["shot_id"]
        for tp in plan.get("typography_schedule", [])
        if tp.get("z_plane") == "behind_subject"
    }
    for sh in plan.get("shots", []):
        if sh["shot_id"] in kt13_shot_ids:
            cam = sh.setdefault("camera", {})
            if cam.get("zoom_polarity") == "zoom_out":
                cam["scale_start"] = max(1.23, float(cam.get("scale_start", 1.23)))
                cam["scale_end"] = max(1.11, float(cam.get("scale_end", 1.11)))
                cam["y_offset_px"] = round(target_crown_lift, 1)
            elif cam.get("zoom_polarity") == "zoom_in":
                cam["scale_start"] = max(1.10, float(cam.get("scale_start", 1.10)))
                cam["scale_end"] = max(1.25, float(cam.get("scale_end", 1.25)))
                cam["y_offset_px"] = round(target_crown_lift, 1)

    plan["metrics"] = _pln.compute_plan_metrics(plan)
    return plan


# ---------------------------------------------------------------------------
# Stage 3 Helpers: Hero Snapshot Capture + Cached Parallel Web-Cinema Rendering
# ---------------------------------------------------------------------------

def capture_polaroid_hero_snapshot_data_uri(
    aroll_mp4: Path,
    plan: dict[str, Any],
    rig_profile: dict[str, Any],
    color_world: str,
    cache_key: str,
) -> str:
    """
    Capture a genuine speaker hero frame from `ST06` (or final A-roll glide), clean wall fixtures,
    apply Kodak-2383 film grade, crop a flattering `760x812` portrait around `[face_cx, eye_y..chest]`,
    and encode as an inline `data:image/jpeg;base64,...` URI for `kt16_shutter_polaroid_flash_finisher`.
    """
    shots = plan.get("shots") or []
    st06_shots = [s for s in shots if s.get("state") == "ST06_SHUTTER_POLAROID_FINISHER"]
    target_t = (
        float(st06_shots[0]["start_s"]) + 0.35 * float(st06_shots[0]["dur_s"])
        if st06_shots
        else max(0.2, float(plan.get("duration_sec", 4.0)) - 1.2)
    )

    cmd = [
        "ffmpeg", "-v", "error",
        "-ss", f"{max(0.0, target_t):.3f}",
        "-i", str(aroll_mp4),
        "-vf", "scale=1080:1920:flags=lanczos",
        "-frames:v", "1",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, timeout=_RUN_TIMEOUT_S)
    if proc.returncode == 0 and len(proc.stdout) == 1080 * 1920 * 3:
        bgr = np.frombuffer(proc.stdout, dtype=np.uint8).reshape(1920, 1080, 3).copy()
    else:
        bgr = np.full((1920, 1080, 3), (28, 32, 36), dtype=np.uint8)

    crown_y_int = int(round(float(rig_profile.get("hair_crown_y") or 790.0)))
    if float(rig_profile.get("wall_luma", 90.0)) < 115.0:
        bgr = _fsc.clean_aroll_preserve_hair_crown(bgr, hair_crown_y=crown_y_int, cache_key=cache_key)
    preset = COLOR_WORLD_TO_KODAK_PRESET.get(color_world, "emerald_cream")
    graded = _fsc.apply_dviet_kodak2383_film_grade(bgr, preset=preset, halation_strength=0.14, grain_sigma=0.4)

    fcx = float(rig_profile.get("face_cx") or 540.0)
    crown_y = float(rig_profile.get("hair_crown_y") or 790.0)
    cw, ch = 820, 920
    x0 = int(round(max(0.0, min(1080.0 - cw, fcx - cw * 0.5))))
    y0 = int(round(max(0.0, min(1920.0 - ch, crown_y - 130.0))))
    crop = graded[y0 : y0 + ch, x0 : x0 + cw]
    ok, jpg_buf = cv2.imencode(".jpg", crop, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
    if not ok:
        return ""
    b64 = base64.b64encode(jpg_buf.tobytes()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def capture_podcast_speaker_portrait_data_uri(
    aroll_mp4: Path,
    rig_profile: dict[str, Any],
    cache_key: str,
    *,
    target_t: float = 8.0,
) -> str:
    """Capture a wall-cleaned, warm-amber graded square portrait (`560x560`) of the live speaker for `kt21`."""
    cmd = [
        "ffmpeg", "-v", "error",
        "-ss", f"{max(0.1, float(target_t)):.3f}",
        "-i", str(aroll_mp4),
        "-vf", "scale=1080:1920:flags=lanczos",
        "-frames:v", "1",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, timeout=_RUN_TIMEOUT_S)
    if proc.returncode != 0 or len(proc.stdout) != 1080 * 1920 * 3:
        return ""
    bgr = np.frombuffer(proc.stdout, dtype=np.uint8).reshape(1920, 1080, 3).copy()
    crown_y_int = int(round(float(rig_profile.get("hair_crown_y") or 810.0)))
    if float(rig_profile.get("wall_luma", 90.0)) < 115.0:
        bgr = _fsc.clean_aroll_preserve_hair_crown(bgr, hair_crown_y=crown_y_int, cache_key=cache_key)
    graded = _fsc.apply_podcast_amber_studio_grade(bgr, warmth=0.22, chest_vignette=0.12)

    fcx = float(rig_profile.get("face_cx") or 540.0)
    eye_y = float(rig_profile.get("eye_y") or 980.0)
    side = 660
    x0 = int(round(max(0.0, min(1080.0 - side, fcx - side * 0.5))))
    y0 = int(round(max(0.0, min(1920.0 - side, eye_y - side * 0.44))))
    crop = cv2.resize(graded[y0 : y0 + side, x0 : x0 + side], (560, 560), interpolation=cv2.INTER_AREA)
    ok, jpg_buf = cv2.imencode(".jpg", crop, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
    if not ok:
        return ""
    return f"data:image/jpeg;base64,{base64.b64encode(jpg_buf.tobytes()).decode('ascii')}"


def _extract_broll_crop_data_uri(
    broll_path: Path,
    *,
    seek_s: float = 0.8,
    crop_box_norm: tuple[float, float, float, float] | None = None,
    out_wh: tuple[int, int] = (480, 480),
) -> str:
    """Extract a crisp cropped frame from a B-roll clip and encode as inline JPEG data URI."""
    if not broll_path.is_file():
        return ""
    cmd = [
        "ffmpeg", "-v", "error", "-ss", f"{max(0.0, seek_s):.3f}", "-i", str(broll_path),
        "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920",
        "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "bgr24", "-",
    ]
    pr = subprocess.run(cmd, capture_output=True, timeout=_RUN_TIMEOUT_S)
    if pr.returncode != 0 or len(pr.stdout) != 1080 * 1920 * 3:
        return ""
    bgr = np.frombuffer(pr.stdout, dtype=np.uint8).reshape(1920, 1080, 3)
    H, W = bgr.shape[:2]
    if crop_box_norm is not None:
        nx0, ny0, nx1, ny1 = crop_box_norm
        x0 = max(0, min(W - 4, int(round(nx0 * W))))
        y0 = max(0, min(H - 4, int(round(ny0 * H))))
        x1 = max(x0 + 4, min(W, int(round(nx1 * W))))
        y1 = max(y0 + 4, min(H, int(round(ny1 * H))))
        roi = bgr[y0:y1, x0:x1]
    else:
        roi = bgr
    # Aspect-fill crop to out_wh
    tw, th = int(out_wh[0]), int(out_wh[1])
    rh, rw = roi.shape[:2]
    target_ar = tw / float(max(1, th))
    cur_ar = rw / float(max(1, rh))
    if cur_ar > target_ar:
        new_w = max(2, int(round(rh * target_ar)))
        sx0 = (rw - new_w) // 2
        roi = roi[:, sx0 : sx0 + new_w]
    else:
        new_h = max(2, int(round(rw / target_ar)))
        sy0 = (rh - new_h) // 2
        roi = roi[sy0 : sy0 + new_h, :]
    resized = cv2.resize(roi, (tw, th), interpolation=cv2.INTER_AREA)
    ok, jpg_buf = cv2.imencode(".jpg", resized, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
    if not ok:
        return ""
    return f"data:image/jpeg;base64,{base64.b64encode(jpg_buf.tobytes()).decode('ascii')}"


def _extract_podcast_media_uris(
    broll_clips: Sequence[dict[str, Any]],
    *,
    speaker_portrait_uri: str = "",
) -> dict[str, Any]:
    """Build real studio media data URIs for `kt17` (`avatar_pill_3`), `kt19` (compare card), and `kt21` (dual cards)."""
    paths = [Path(str(bc["path"])) for bc in broll_clips if bc.get("path") and Path(str(bc["path"])).is_file()]
    b01 = next((p for p in paths if "01" in p.stem or "product" in p.stem.lower()), paths[0] if paths else None)
    b02 = next((p for p in paths if "02" in p.stem or "plastic" in p.stem.lower() or "fail" in p.stem.lower()), paths[1] if len(paths) > 1 else b01)
    b04 = next((p for p in paths if "04" in p.stem or "light" in p.stem.lower()), paths[2] if len(paths) > 2 else b01)
    b05 = next((p for p in paths if "05" in p.stem or "camera" in p.stem.lower()), paths[-1] if paths else b01)

    avatar_uris: list[str] = []
    # Crop centered hero visuals from 3 distinct studio product B-rolls
    avatar_specs = [
        (b01, (0.14, 0.14, 0.86, 0.44)),
        (b04, (0.16, 0.24, 0.84, 0.72)),
        (b05, (0.16, 0.34, 0.84, 0.72)),
    ]
    for bp, cbox in avatar_specs:
        if bp is not None:
            u = _extract_broll_crop_data_uri(bp, seek_s=0.85, crop_box_norm=cbox, out_wh=(256, 256))
            if u:
                avatar_uris.append(u)

    card_compare_uri = (
        _extract_broll_crop_data_uri(b02, seek_s=0.85, crop_box_norm=(0.06, 0.14, 0.94, 0.78), out_wh=(860, 470))
        if b02 is not None
        else ""
    )
    card_product_uri = (
        _extract_broll_crop_data_uri(b01, seek_s=0.85, crop_box_norm=(0.07, 0.09, 0.93, 0.45), out_wh=(480, 480))
        if b01 is not None
        else ""
    )
    return {
        "avatar_thumbs_3": avatar_uris,
        "card_compare_uri": card_compare_uri,
        "card_product_uri": card_product_uri,
        "speaker_portrait_uri": speaker_portrait_uri,
    }


def _build_kt_props_for_beat(
    tp: dict[str, Any],
    *,
    beat_idx: int,
    color_world: str,
    rig_profile: dict[str, Any],
    snapshot_data_uri: str,
    podcast_media: dict[str, Any] | None = None,
) -> dict[str, Any]:
    tpl = tp["template"]
    st = tp.get("state", "")
    j_acc = "crimson" if st == "ST05_MOODY_MYTH_UNDERWATER_DROP" else COLOR_WORLD_TO_JEWEL.get(color_world, "emerald")

    lead_txt = nfc(tp.get("lead_text") or "")
    main_txt = nfc(tp.get("main_text") or "điểm nhấn")
    acc_txt = nfc(tp.get("accent_text") or "")
    main_rel = max(0.01, float(tp.get("main_rel_s") or 0.04))
    acc_rel = max(main_rel + 0.12, float(tp.get("accent_rel_s") or (main_rel + 0.20)))
    at_s = float(tp.get("at_s") or 0.0)

    if tpl == "kt01_kiss_editorial_2line":
        return {
            "helper_text": compact_words(lead_txt, 4) if lead_txt else "",
            "main_text": compact_words(main_txt, 4),
            "main_at_s": round(main_rel, 4),
            "jewel_accent": j_acc,
        }
    if tpl == "kt02_feather_swash_overlap":
        return {
            "main_text": compact_words(main_txt, 4),
            "accent_text": title_case_vi(acc_txt or lead_txt or "Chuẩn Studio", 4),
            "main_at_s": round(main_rel, 4),
            "accent_at_s": round(acc_rel, 4),
            "jewel_accent": j_acc,
        }
    if tpl == "kt03_per_word_nonlinear_bloom":
        raw_wt = tp.get("word_triggers") or []
        toks = [w["word"] for w in raw_wt[:4]] if raw_wt else compact_words(main_txt, 3).split()
        wt_out: list[dict[str, Any]] = []
        for w_i, tok_str in enumerate(toks[:4]):
            rel_t = (
                max(0.01, float(raw_wt[w_i]["onset_s"]) - at_s)
                if w_i < len(raw_wt)
                else round(0.02 + w_i * 0.11, 4)
            )
            is_hero_w = (w_i == len(toks[:4]) - 1)
            wt_out.append(
                {
                    "word": tok_str,
                    "at_s": round(min(float(tp["dur_s"]) * 0.65, rel_t), 4),
                    "hue": j_acc if is_hero_w else "white",
                    "italic": is_hero_w,
                    "scale": 1.08 if is_hero_w else 1.0,
                }
            )
        return {"word_triggers": wt_out, "jewel_accent": j_acc}
    if tpl == "kt04_ghost_to_focus_stack":
        return {
            "setup_text": compact_words(lead_txt or "điểm cốt lõi", 4),
            "main_text": compact_words(main_txt, 4),
            "main_at_s": round(main_rel, 4),
            "jewel_accent": j_acc,
        }
    if tpl == "kt05_wall_spatial_counterpoint":
        l_src = lead_txt if len(lead_txt.split()) >= 2 else main_txt
        r_src = acc_txt if (acc_txt and acc_txt != l_src) else main_txt
        l_short = compact_words(l_src, 3)
        if len(l_short) > 16:
            l_short = compact_words(l_src, 2)
        r_short = compact_words(r_src, 3)
        if len(r_short) > 16:
            r_short = compact_words(r_src, 2)
        return {
            "mode": "left_right_counter",
            "left_text": l_short,
            "right_text": r_short,
            "turn_at_s": round(max(0.08, main_rel), 4),
            "jewel_accent": j_acc,
        }
    if tpl == "kt06_bridge_anchor_live_swap":
        return {
            "anchor_text": compact_words(lead_txt or "giữ trọn", 2),
            "swap_words": [
                {"text": compact_words(main_txt, 3), "at_s": round(max(0.03, main_rel), 4), "hue": j_acc},
                {
                    "text": compact_words(acc_txt or "ánh sáng thật", 3),
                    "at_s": round(max(main_rel + 0.24, acc_rel), 4),
                    "hue": "white",
                    "italic": True,
                },
            ],
            "jewel_accent": j_acc,
        }
    if tpl == "kt07_telescoping_char_rollout":
        return {
            "main_text": compact_words(main_txt, 4),
            "accent_text": title_case_vi(acc_txt or lead_txt, 3) if (acc_txt or lead_txt) else "",
            "main_at_s": round(main_rel, 4),
            "jewel_accent": j_acc,
        }
    if tpl == "kt08_mist_evaporation_reveal":
        return {
            "main_text": compact_words(main_txt, 4),
            "accent_text": title_case_vi(acc_txt or lead_txt or "Tự Nhiên Sắc Nét", 4),
            "keep_mist_tail": True,
            "main_at_s": round(main_rel, 4),
            "jewel_accent": j_acc,
        }
    if tpl == "kt09_strike_myth_laser_2phase":
        return {
            "main_text": compact_words(main_txt, 4),
            "accent_text": compact_words(acc_txt or lead_txt or "khóa kết cấu thật", 4),
            "main_at_s": round(main_rel, 4),
            "slash_at_s": round(max(main_rel + 0.22, min(float(tp["dur_s"]) * 0.62, acc_rel)), 4),
            "jewel_accent": "crimson",
        }
    if tpl == "kt10_cursor_bars_pillar_gate":
        return {
            "main_text": compact_words(main_txt, 4),
            "main_at_s": round(main_rel, 4),
            "jewel_accent": j_acc,
        }
    if tpl == "kt11_cranial_svg_arc_or_tilt":
        is_chest = float((tp.get("anchor_xy") or [540.0, 1380.0])[1]) >= 1000.0
        return {
            "mode": "tilted_chest" if is_chest else "svg_arc",
            "main_text": compact_words(main_txt, 4),
            "accent_text": title_case_vi(acc_txt, 3) if acc_txt else "",
            "main_at_s": round(main_rel, 4),
            "jewel_accent": j_acc,
        }
    if tpl == "kt12_whisper_or_directional_echo":
        return {
            "mode": "whisper",
            "main_text": compact_words( f"{lead_txt} {main_txt}".strip(), 6),
        }
    if tpl == "kt13_zdepth_giant_editorial_sandwich":
        hero_short = compact_words(main_txt, 3, uppercase=True)
        if len(hero_short) > 17:
            hero_short = compact_words(main_txt, 2, uppercase=True)
        safe_main_size = min(
            int(tp.get("font_size_px") or 172),
            max(114, int(890.0 / max(len(hero_short) * 0.69, 1.0))),
        )
        swash_line = title_case_vi(acc_txt or lead_txt or main_txt, 4)
        return {
            "main_text": hero_short,
            "accent_text": swash_line,
            "main_size": safe_main_size,
            "main_at_s": round(min(0.08, main_rel), 4),
            "accent_at_s": round(min(0.24, max(0.15, acc_rel)), 4),
            "jewel_accent": j_acc,
        }
    if tpl == "kt14_luminance_blend_invert_kinetic":
        bmode = str(tp.get("blend_mode") or "difference")
        tag_lbl = f"0{(beat_idx % 9) + 1} // {compact_words(lead_txt or 'TƯƠNG PHẢN', 2, uppercase=True)}"
        broll_hero = compact_words(main_txt, 3, uppercase=True)
        if len(broll_hero) > 13:
            broll_hero = compact_words(main_txt, 2, uppercase=True)
        return {
            "main_text": broll_hero,
            "tag_text": tag_lbl,
            "blend_mode": bmode,
            "main_at_s": round(min(0.06, main_rel), 4),
            "jewel_accent": j_acc,
        }
    if tpl == "kt15_clone_wall_3d_strobe_hook":
        wall_side = "right" if float(rig_profile.get("face_cx") or 540.0) <= 555.0 else "left"
        return {
            "main_text": compact_words(main_txt, 2, uppercase=True),
            "accent_text": title_case_vi(acc_txt or lead_txt or "Chuẩn Studio", 4),
            "wall_side": wall_side,
            "main_at_s": 0.0,
            "accent_at_s": 0.16,
            "jewel_accent": j_acc,
        }
    if tpl == "kt16_shutter_polaroid_flash_finisher":
        combined_cta = (
            f"{lead_txt} {main_txt}".strip()
            if (lead_txt and any(v in lead_txt.lower() for v in ("bình luận", "comment", "nhắn", "gõ")))
            else (main_txt or acc_txt or "Nhận Trọn Bộ Ngay")
        )
        cap_txt = title_case_vi(combined_cta, 4)
        return {
            "caption_text": cap_txt,
            "snapshot_data_uri": snapshot_data_uri,
            "meta_stamp": "STUDIO • 60FPS",
            "tilt_deg": -3.5,
            "start_at_s": 0.0,
            "jewel_accent": j_acc,
        }
    pmed = podcast_media or {}
    if tpl == "kt17_podcast_amber_dual_caption":
        dk = str(tp.get("dock_prop") or "").strip().lower()
        out_p: dict[str, Any] = {
            "lead_text": nfc(tp.get("lead_text") or ""),
            "hero_text": nfc(tp.get("hero_text") or tp.get("main_text") or "").upper(),
            "dock_prop": dk,
            "badge_label": nfc(tp.get("badge_label") or "3x"),
            "lead_at_s": 0.02,
            "exit_dur_s": 0.10,
        }
        if dk == "avatar_pill_3" and pmed.get("avatar_thumbs_3"):
            out_p["thumb_data_uris"] = list(pmed["avatar_thumbs_3"][:3])
        return out_p
    if tpl == "kt18_podcast_concentric_orbit_radar":
        return {
            "iris_cx": 540,
            "iris_cy": 860,
            "iris_r": 172,
            "nodes": list(tp.get("nodes") or ["Góc rộng", "Ánh sáng", "Khóa Logo", "60fps"]),
            "lead_text": nfc(tp.get("lead_text") or "hiện làm media tại"),
            "hero_text": nfc(tp.get("hero_text") or tp.get("main_text") or "OVERPOWER AGENCY").upper(),
            "caption_y": float(tp.get("caption_y", 1230.0)),
            "caption_at_s": 0.24,
            "exit_dur_s": 0.18,
        }
    if tpl == "kt19_white_card_behind_orange_title":
        out_19: dict[str, Any] = {
            "lead_text": nfc(tp.get("lead_text") or "nhưng hay mắc phải lỗi"),
            "hero_text": nfc(tp.get("hero_text") or tp.get("main_text") or "GIẢ TRÂN BÓNG NHỰA").upper(),
            "lead_at_s": 0.04,
            "hero_at_s": 0.14,
            "exit_dur_s": 0.10,
        }
        if pmed.get("card_compare_uri"):
            out_19["card_image_data_uri"] = pmed["card_compare_uri"]
        return out_19
    if tpl == "kt20_ar_floating_orange_nodes":
        cap_y_20 = float(tp.get("caption_y", 1360.0))
        return {
            "lead_text": nfc(tp.get("lead_text") or "tại phòng ban media"),
            "hero_text": nfc(tp.get("hero_text") or tp.get("main_text") or "OVERPOWER AGENCY").upper(),
            "node_labels": list(tp.get("node_labels") or ["Kết cấu", "Ánh sáng", "Logo", "Camera"]),
            "caption_y": cap_y_20,
            "hub_y": cap_y_20 - 70.0,
            "node_y_offset": 75.0 if cap_y_20 >= 1220.0 else 0.0,
            "caption_at_s": 0.10,
            "exit_dur_s": 0.08,
        }
    if tpl == "kt21_white_dual_card_ribbon_swap":
        out_21: dict[str, Any] = {
            "lead_text": nfc(tp.get("lead_text") or "xử lý bằng hệ thống"),
            "hero_text": nfc(tp.get("hero_text") or tp.get("main_text") or "XƯỞNG MEDIA").upper(),
            "lead_at_s": 0.14,
            "hero_at_s": 0.08,
            "exit_dur_s": 0.12,
        }
        if pmed.get("speaker_portrait_uri"):
            out_21["card_left_data_uri"] = pmed["speaker_portrait_uri"]
        if pmed.get("card_product_uri"):
            out_21["card_right_data_uri"] = pmed["card_product_uri"]
        return out_21
    if tpl == "kt22_dark_glass_highlight_box":
        return {
            "hero_text": nfc(tp.get("hero_text") or tp.get("main_text") or "Bước 1 · Khóa Kết Cấu Gốc"),
            "body_text": nfc(tp.get("body_text") or tp.get("lead_text") or ""),
            "wipe_start_frame": 12,
            "wipe_end_frame": 34,
            "body_at_s": 0.28,
            "body_word_step_s": 0.085,
            "exit_dur_s": 0.14,
        }
    return {"main_text": compact_words(main_txt, 4), "jewel_accent": j_acc}


def _build_3d_plate_props(
    pl: dict[str, Any],
    *,
    color_world: str,
    broll_thumbs_uris: Sequence[str],
) -> dict[str, Any]:
    tpl = pl["template"]
    j_acc = COLOR_WORLD_TO_JEWEL.get(color_world, "emerald")
    head = title_case_vi(pl.get("headline_text") or "Quy Trình 3 Bước Studio", 5)
    sub = nfc(pl.get("sub_text") or "Giữ trọn chi tiết & ánh sáng tự nhiên")
    dur = float(pl.get("dur_s") or 3.0)

    if tpl == "isometric_3d_prompt_browser":
        return {
            "jewel_accent": j_acc,
            "window_title": "studio://prompt-architect-v8.0 • Cinema Lock",
            "prompt_kicker": "CẤU TRÚC KHÓA KẾT CẤU & ÁNH SÁNG",
            "prompt_text": f"{head} — {sub}, ánh sáng mềm 45 độ, giữ nguyên vật liệu gốc sắc nét --ar 9:16",
            "type_start_s": 0.06,
            "type_end_s": round(max(0.8, dur * 0.72), 3),
            "bottom_note": head,
            "bottom_note_at_s": round(min(dur * 0.55, 1.10), 3),
        }
    if tpl == "skewed_3d_polaroid_trio":
        imgs = list(broll_thumbs_uris[:3])
        return {
            "jewel_accent": j_acc,
            "kicker": "ĐỐI CHIẾU KẾT CẤU ÁNH SÁNG THẬT",
            "images": imgs if len(imgs) == 3 else None,
            "card_triggers_s": [0.04, 0.28, 0.52],
            "bottom_note": head,
            "bottom_note_at_s": round(min(dur * 0.58, 1.15), 3),
        }
    # Default: `frosted_glass_bento_steps` (`theme="light"`, zero speaker box!)
    return {
        "theme": "light",
        "jewel_accent": j_acc,
        "kicker": "HỆ THỐNG HÓA • FULL-CANVAS STUDIO",
        "title": head,
        "card_triggers_s": [0.04, 0.28, 0.52],
        "bottom_note": title_case_vi(sub, 5) if sub else "",
        "bottom_note_at_s": round(min(dur * 0.62, 1.20), 3),
    }


def _extract_broll_thumb_data_uris(broll_clips: Sequence[dict[str, Any]]) -> list[str]:
    uris: list[str] = []
    # Prefer cleaner photographic studio B-rolls over dense text-heavy infographic cards for Polaroid thumbnails
    ranked = sorted(
        broll_clips,
        key=lambda bc: detect_broll_text_safe_zone(bc.get("path"), play_dur_s=1.0).get("card_occupancy", 0.5),
    )
    for bc in ranked[:3]:
        bp = Path(bc["path"])
        if not bp.is_file():
            continue
        cmd = [
            "ffmpeg", "-v", "error", "-ss", "0.35", "-i", str(bp),
            "-vf", "scale=640:640:force_original_aspect_ratio=increase,crop=640:640",
            "-frames:v", "1", "-f", "image2pipe", "-vcodec", "mjpeg", "-",
        ]
        pr = subprocess.run(cmd, capture_output=True, timeout=_RUN_TIMEOUT_S)
        if pr.returncode == 0 and pr.stdout:
            uris.append(f"data:image/jpeg;base64,{base64.b64encode(pr.stdout).decode('ascii')}")
    return uris


def render_stage3_plates_cached(
    plan: dict[str, Any],
    *,
    assets_dir: Path,
    rig_profile: dict[str, Any],
    broll_clips: Sequence[dict[str, Any]],
    snapshot_data_uri: str,
    gear: _fsc.RenderGear,
    concurrency: int = 4,
    alpha_codec: str = "qtrle",
    podcast_media: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Path]]:
    """
    Render all `kt01..kt22` kinetic typography `.mov` beats + `ST03` Full-Canvas 3D Studio `.mov`
    plates in parallel via `web_plate_builder`, caching by SHA256 spec hash so unchanged plates
    in Stage 6 Closed-Loop Auto-Repair reuse in `0.00s`!
    """
    kt_dir = assets_dir / "kinetic_plates_v80"
    st_dir = assets_dir / "studio_plates_3d_v80"
    kt_dir.mkdir(parents=True, exist_ok=True)
    st_dir.mkdir(parents=True, exist_ok=True)

    color_world = str(plan.get("color_world") or "emerald_cream_7707")
    fps_render = int(gear.fps)
    dpr_scale = 1.0 if gear.name == "master" else 0.5

    # 1. Kinetic Typography Jobs (`kt01..kt22`)
    pending_kt_jobs: list[dict[str, Any]] = []
    overlay_clips: list[dict[str, Any]] = []

    for idx, tp in enumerate(plan.get("typography_schedule") or []):
        tpl = tp["template"]
        dur_s = max(0.25, float(tp["dur_s"]))
        n_frames = max(6, int(round(dur_s * fps_render)))
        props = _build_kt_props_for_beat(
            tp,
            beat_idx=idx,
            color_world=color_world,
            rig_profile=rig_profile,
            snapshot_data_uri=snapshot_data_uri,
            podcast_media=podcast_media,
        )
        spec_sig = json.dumps(
            {"v": "811_podcast_orbit_fit", "tpl": tpl, "props": props, "fps": fps_render, "frames": n_frames, "codec": alpha_codec, "dpr": dpr_scale},
            sort_keys=True,
            ensure_ascii=False,
        )
        h_short = hashlib.sha256(spec_sig.encode("utf-8")).hexdigest()[:12]
        out_mov = kt_dir / f"{tp['beat_id']}_{tpl}_{h_short}.mov"

        kt_def = _wpb.KINETIC_TYPO_TEMPLATES[tpl]
        w_log, h_log = int(kt_def["width"]), int(kt_def["height"])

        if not out_mov.is_file():
            pending_kt_jobs.append(
                {
                    "template": tpl,
                    "props": props,
                    "out": str(out_mov),
                    "width": w_log,
                    "height": h_log,
                    "fps": fps_render,
                    "total_frames": n_frames,
                    "device_scale_factor": dpr_scale,
                    "alpha_codec": alpha_codec,
                    "z_plane": tp["z_plane"],
                    "blend_mode": tp.get("blend_mode", "normal"),
                    "layout_silhouette": tp.get("silhouette"),
                    "entrance_style": tp.get("entrance_style"),
                }
            )

        cx, cy = float(tp["anchor_xy"][0]), float(tp["anchor_xy"][1])
        overlay_clips.append(
            {
                "beat_id": tp["beat_id"],
                "shot_id": tp["shot_id"],
                "template": tpl,
                "path": str(out_mov.resolve()),
                "src": str(out_mov.resolve()),
                "at": round(float(tp["at_s"]), 6),
                "dur": round(dur_s, 6),
                "cx": cx,
                "cy": cy,
                "orig_w": w_log,
                "orig_h": h_log,
                "scale": (1.0 / dpr_scale) if dpr_scale < 1.0 else 1.0,
                "z_plane": "behind_subject" if tp["z_plane"] == "behind_subject" else "front",
                "blend_mode": str(tp.get("blend_mode") or "normal"),
            }
        )

    if pending_kt_jobs:
        _wpb.render_kinetic_typo_batch(
            pending_kt_jobs,
            concurrency=concurrency,
            fps=fps_render,
            alpha_codec=alpha_codec,
            device_scale_factor=dpr_scale,
            strip_meta=False,
            quiet=True,
        )

    # v10.0.3: a plate that grew to its content (kt22 glass card) is placed at its real height
    for clip in overlay_clips:
        if clip["template"] in _wpb.KT_FIT_HEIGHT_TEMPLATES:
            clip["orig_h"] = _plate_height_from_meta(Path(clip["path"]), int(clip["orig_h"]))

    # 2. Full-Canvas 3D Studio Web Plates (`ST03`, ZERO speaker box!)
    broll_uris = _extract_broll_thumb_data_uris(broll_clips)
    pending_st_jobs: list[dict[str, Any]] = []
    plate_mov_by_shot: dict[str, Path] = {}

    for pl in plan.get("studio_plates_3d") or []:
        tpl = pl["template"]
        dur_s = max(0.5, float(pl["dur_s"]))
        n_frames = max(10, int(round(dur_s * fps_render)))
        props = _build_3d_plate_props(pl, color_world=color_world, broll_thumbs_uris=broll_uris)
        spec_sig = json.dumps(
            {"v": "801_safefit", "tpl": tpl, "props": props, "fps": fps_render, "frames": n_frames, "codec": alpha_codec, "dpr": dpr_scale},
            sort_keys=True,
            ensure_ascii=False,
        )
        h_short = hashlib.sha256(spec_sig.encode("utf-8")).hexdigest()[:12]
        out_mov = st_dir / f"{pl['plate_id']}_{tpl}_{h_short}.mov"
        plate_mov_by_shot[pl["shot_id"]] = out_mov

        if not out_mov.is_file():
            pending_st_jobs.append(
                {
                    "template": tpl,
                    "props": props,
                    "out": str(out_mov),
                    "mode": "mov",
                    "width": 1080,
                    "height": 1920,
                    "fps": fps_render,
                    "total_frames": n_frames,
                    "device_scale_factor": dpr_scale,
                    "alpha_codec": alpha_codec,
                }
            )

    if pending_st_jobs:
        _wpb.render_web_plates_batch(
            pending_st_jobs,
            concurrency=concurrency,
            alpha_codec=alpha_codec,
            strip_meta=False,
            quiet=True,
        )

    return overlay_clips, plate_mov_by_shot


# ---------------------------------------------------------------------------
# Stage 4: Self-Contained Studio Audio Mix (`-14.0 LUFS / <= -1.2 dBTP`)
# ---------------------------------------------------------------------------

def render_stage4_master_audio(
    plan: dict[str, Any],
    *,
    roughcut_voice_wav: Path,
    assets_dir: Path,
    bgm_path: Path | None = None,
    extra_pre_drop_vacuum_s: float = 0.0,
    mute_voice_during_vacuum: bool = True,
) -> dict[str, Any]:
    """
    Build `-14.0 LUFS / <= -1.2 dBTP` master audio + 4 stems using `studio_audio_sfx_engine`:
      - Ensures 20 procedural 48kHz/24-bit SFX pack
      - Uses `--bgm` if supplied, else `synthesize_procedural_dviet_bgm`
      - Applies `380Hz -> 18kHz` Bark Underwater LPF sweep + `-inf dB` `bgm_stops` silence vacuum
      - Places `10–16 / 40s` causal organic SFX with stereo humanization (`pan != 0`)
      - Verifies `verify_voice_envelope_sync` (`r >= 0.99`)
    """
    _aud.ensure_procedural_sfx_pack()
    dur_s = float(plan["duration_sec"])
    audio_arch = plan.get("audio_architecture") or {}
    is_podcast_orbit = str(plan.get("style_preset") or "").strip().lower() == "podcast_amber_orbit"
    bgm_bpm = float(audio_arch.get("bgm_bpm") or (129.0 if is_podcast_orbit else 124.0))
    bgm_mood = str(audio_arch.get("bgm_mood") or "moody_minimal_pulse")
    target_lufs = float(audio_arch.get("master_lufs") or (-14.2 if is_podcast_orbit else -14.0))
    max_tp_dbtp = float(audio_arch.get("true_peak_dbtp") or -1.2)

    stems_dir = assets_dir / "audio_stems_v80"
    stems_dir.mkdir(parents=True, exist_ok=True)
    master_wav = assets_dir / ("master_audio_v81_podcast_48k.wav" if is_podcast_orbit else "master_audio_v80_48k.wav")

    resolved_bgm: Path
    if bgm_path is not None and Path(bgm_path).expanduser().is_file():
        resolved_bgm = Path(bgm_path).expanduser().resolve()
    else:
        proc_bgm_wav = assets_dir / f"procedural_bgm_{int(round(bgm_bpm))}bpm_48k.wav"
        if not proc_bgm_wav.is_file():
            bgm_arr = _aud.synthesize_procedural_dviet_bgm(
                duration_sec=dur_s + 4.0,
                mood=bgm_mood,
                bpm=bgm_bpm,
            )
            _aud.write_wav_24bit_atomic(proc_bgm_wav, bgm_arr)
        resolved_bgm = proc_bgm_wav

    drops = (plan.get("audio_architecture") or {}).get("underwater_myth_drops") or []
    pivot_drop_s: float | None = None
    lpf_windows: list[tuple[float, float]] = []
    bgm_stops: list[tuple[float, float]] = []

    if drops:
        d0 = drops[0]
        vac_s = max(0.20, float(d0.get("silence_vacuum_dur_s", 0.32)) + float(extra_pre_drop_vacuum_s))
        drop_at = float(d0.get("beat_drop_at_s", max(2.8, dur_s * 0.38)))
        vac_t0 = max(0.4, drop_at - vac_s)
        pivot_drop_s = drop_at
        # Keep BGM muffled under 380Hz from intro all the way up to the silence vacuum -> crisp 18kHz drop!
        lpf_windows.append((0.0, vac_t0))
        bgm_stops.append((vac_t0, drop_at))

    # Optionally attenuate room bleed inside the dramatic pre-drop vacuum without altering speech sync
    voice_input: Path | np.ndarray = roughcut_voice_wav
    if mute_voice_during_vacuum and bgm_stops:
        v_arr = _aud.read_audio_48k_stereo(roughcut_voice_wav)
        # Only dip if voice energy in vacuum window is relatively quiet pause/breath, or gentle 14dB dip
        for st0, st1 in bgm_stops:
            i0 = max(0, int(round(st0 * _aud.SR)))
            i1 = min(len(v_arr), int(round(st1 * _aud.SR)))
            if i1 - i0 > 480:
                rms_win = float(np.sqrt(np.mean(v_arr[i0:i1] ** 2) + 1e-12))
                rms_all = float(np.sqrt(np.mean(v_arr ** 2) + 1e-12))
                if rms_win < 0.55 * rms_all:
                    v_arr = _aud.apply_bgm_silence_vacuums(v_arr, [(st0, st1)], fade_ms=25.0)
        voice_input = v_arr

    # Format SFX cues with subtle alternating stereo pans so side-channel foley telemetry is crisp & natural
    pan_cycle = (-0.26, 0.26, -0.18, 0.18, -0.32, 0.32)
    formatted_cues: list[dict[str, Any]] = []
    for idx_c, c in enumerate(plan.get("sfx_cues") or []):
        formatted_cues.append(
            {
                "at": float(c.get("at_s", c.get("at", 0.0))),
                "sfx": str(c.get("sfx") or "archival_paper_slide"),
                "pan": pan_cycle[idx_c % len(pan_cycle)],
                "pitch_semitones": round(((idx_c % 5) - 2) * 0.35, 2),
            }
        )

    segment_bounds = [(float(s["start_s"]), float(s["end_s"])) for s in (plan.get("shots") or [])]
    mix_res = _aud.build_dviet_master_audio_mix(
        voice_path=voice_input,
        output_wav=master_wav,
        duration_sec=dur_s,
        bgm_path=resolved_bgm,
        pivot_drop_sec=pivot_drop_s,
        intro_lpf_windows=lpf_windows,
        lpf_cutoff_hz=380.0,
        bgm_stops=bgm_stops,
        auto_pre_drop_vacuum_sec=0.0,
        sfx_cues=formatted_cues,
        segment_bounds_sec=segment_bounds,
        target_lufs=target_lufs,
        max_true_peak_dbtp=max_tp_dbtp,
        enforce_dviet_restraint=True,
        export_stems_dir=stems_dir,
    )
    return {
        "master_wav": master_wav,
        "bgm_path": resolved_bgm,
        "stems_dir": stems_dir,
        "mix_report": mix_res,
    }


# ---------------------------------------------------------------------------
# Stage 5: 4-Plane Z-Depth + Kodak 2383 + Light-Wrap Segment Renderer & `.fcproj`
# ---------------------------------------------------------------------------

def _build_shot_camera_track(sh: dict[str, Any], fps: int) -> _cam.SmoothCameraTrack:
    cam = sh.get("camera") or {}
    sdur = max(0.2, float(sh["dur_s"]))
    pol = str(cam.get("zoom_polarity") or "zoom_out")
    sc_s = float(cam.get("scale_start", 1.18))
    sc_e = float(cam.get("scale_end", 1.02))
    x_off = float(cam.get("x_offset_px", 0.0))
    y_off = float(cam.get("y_offset_px", 0.0))
    tr_dur = min(sdur * 0.62, float(cam.get("transition_dur_s", 0.64)))

    # Convert screen shift (`x_offset_px`, `y_offset_px`) to `camera_state_to_affine` (`dx_px`, `dy_px`)
    dx_target = -x_off / max(1.0, sc_e)
    dy_target = -y_off / max(1.0, sc_e)

    if pol == "zoom_in":
        kfs = [
            _cam.CameraKeyframe(0.0, sc_s, 0.0, dy_target * 0.35, 0.0, "hold"),
            _cam.CameraKeyframe(max(0.22, tr_dur), sc_e, dx_target, dy_target, 0.0, "dviet_zoom_in"),
            _cam.CameraKeyframe(sdur, sc_e + 0.010 * max(0.0, sdur - tr_dur), dx_target, dy_target, 0.0, "drift"),
        ]
        return _cam.SmoothCameraTrack(kfs, fps=float(fps), hard_cut_at_t0=False)

    if pol == "neutral_parallax":
        kfs = [
            _cam.CameraKeyframe(0.0, 1.04, 0.0, 0.0, 0.0, "hold"),
            _cam.CameraKeyframe(sdur, 1.00, 0.0, 0.0, 0.0, "dviet_zoom_out"),
        ]
        return _cam.SmoothCameraTrack(kfs, fps=float(fps), breath_amp_xy=(0.0, 0.0), hard_cut_at_t0=True)

    # Default: `zoom_out` (`post_cut_velvet_settle_out` / `velvet_mid_shot_zoom_out`)
    kfs = [
        _cam.CameraKeyframe(0.0, sc_s, 0.0, dy_target, 0.0, "hold"),
        _cam.CameraKeyframe(max(0.24, tr_dur), sc_e, 0.0, dy_target, 0.0, "dviet_zoom_out"),
        _cam.CameraKeyframe(sdur, sc_e + 0.010 * max(0.0, sdur - tr_dur), 0.0, dy_target, 0.0, "drift"),
    ]
    return _cam.SmoothCameraTrack(kfs, fps=float(fps), hard_cut_at_t0=True)


def _wait_proc(proc: "subprocess.Popen[bytes]", timeout_s: float = _RUN_TIMEOUT_S) -> int:
    """`proc.wait()` bounded by `timeout_s`; on timeout kills the process and raises a RuntimeError naming the command."""
    try:
        return proc.wait(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=30)
        raise RuntimeError(f"subprocess did not exit within {timeout_s:.0f} s and was killed: {proc.args}") from None


class _StreamingRgbaMovReader:
    """Zero-accumulation streaming BGRA `.mov` frame reader (`< 9 MB` RAM regardless of duration)."""

    def __init__(self, mov_path: Path | None, width: int, height: int, n_frames: int, fps: int) -> None:
        self.width = int(width)
        self.height = int(height)
        self.frame_bytes = self.width * self.height * 4
        self.last_frame = np.zeros((self.height, self.width, 4), dtype=np.uint8)
        self.proc: subprocess.Popen[bytes] | None = None
        if mov_path is not None and mov_path.is_file():
            cmd = [
                "ffmpeg", "-v", "error",
                "-i", str(mov_path),
                "-vf", f"fps={fps},scale={self.width}:{self.height}:flags=bilinear,format=bgra",
                "-frames:v", str(n_frames),
                "-f", "rawvideo", "-pix_fmt", "bgra", "-",
            ]
            self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)

    def read_frame(self) -> np.ndarray:
        if self.proc is not None and self.proc.stdout is not None:
            buf = self.proc.stdout.read(self.frame_bytes)
            if len(buf) == self.frame_bytes:
                self.last_frame = np.frombuffer(buf, dtype=np.uint8).reshape(self.height, self.width, 4).copy()
        return self.last_frame

    def close(self) -> None:
        if self.proc is not None:
            if self.proc.stdout is not None:
                self.proc.stdout.close()
            _wait_proc(self.proc)
            self.proc = None


class _StreamingBrollBgrReader:
    """Zero-accumulation streaming `1080x1920` B-Roll BGR frame reader (`< 7 MB` RAM)."""

    def __init__(self, broll_path: Path | None, n_frames: int, fps: int) -> None:
        self.n_frames = max(1, int(n_frames))
        self.idx = 0
        self.frame_bytes = 1080 * 1920 * 3
        self.last_frame = np.zeros((1920, 1080, 3), dtype=np.uint8)
        self.proc: subprocess.Popen[bytes] | None = None
        self._yy: np.ndarray | None = None
        self._xx: np.ndarray | None = None
        if broll_path is not None and broll_path.is_file():
            cmd = [
                "ffmpeg", "-v", "error",
                "-stream_loop", "-1",
                "-i", str(broll_path),
                "-vf", f"fps={fps},scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,format=bgr24",
                "-frames:v", str(self.n_frames),
                "-f", "rawvideo", "-pix_fmt", "bgr24", "-",
            ]
            self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
        else:
            self._yy, self._xx = np.mgrid[0:1920, 0:1080].astype(np.float32)

    def read_frame(self) -> np.ndarray:
        i = self.idx
        self.idx += 1
        if self.proc is not None and self.proc.stdout is not None:
            buf = self.proc.stdout.read(self.frame_bytes)
            if len(buf) == self.frame_bytes:
                self.last_frame = np.frombuffer(buf, dtype=np.uint8).reshape(1920, 1080, 3).copy()
            return self.last_frame
        assert self._xx is not None and self._yy is not None
        u = i / float(max(1, self.n_frames - 1))
        cx = 540.0 + 220.0 * math.sin(2.0 * math.pi * u)
        cy = 920.0 + 140.0 * math.cos(2.0 * math.pi * u)
        r2 = ((self._xx - cx) / 420.0) ** 2 + ((self._yy - cy) / 560.0) ** 2
        beam = np.exp(-r2 * 1.4)
        b_ch = np.clip(18.0 + 185.0 * beam, 0.0, 255.0)
        g_ch = np.clip(22.0 + 215.0 * beam, 0.0, 255.0)
        r_ch = np.clip(16.0 + 165.0 * beam, 0.0, 255.0)
        return np.stack([b_ch, g_ch, r_ch], axis=-1).astype(np.uint8)

    def close(self) -> None:
        if self.proc is not None:
            if self.proc.stdout is not None:
                self.proc.stdout.close()
            _wait_proc(self.proc)
            self.proc = None


class _StreamingMp4Writer:
    """Streaming H.264 segment encoder accepting 1 BGR frame at a time (`< 10 MB` RAM)."""

    def __init__(self, out_mp4: Path, in_w: int, in_h: int, gear: _fsc.RenderGear) -> None:
        self.out_mp4 = out_mp4
        self.out_mp4.parent.mkdir(parents=True, exist_ok=True)
        self.tmp_p = self.out_mp4.parent / f".tmp_{os.getpid()}_{self.out_mp4.name}"
        vf = (
            f"scale={gear.width}:{gear.height}:flags=bicubic,format=yuv420p"
            if (in_w != gear.width or in_h != gear.height)
            else "format=yuv420p"
        )
        cmd = [
            "ffmpeg", "-y", "-v", "error",
            "-f", "rawvideo", "-pix_fmt", "bgr24",
            "-s", f"{in_w}x{in_h}", "-r", str(gear.fps), "-i", "-",
            "-vf", vf,
            "-c:v", "libx264", "-preset", gear.preset, "-crf", str(max(13, gear.crf - 1)),
            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv",
            str(self.tmp_p),
        ]
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    def write_frame(self, bgr: np.ndarray) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(np.ascontiguousarray(bgr).tobytes())

    def close(self) -> Path:
        if self.proc.stdin is not None:
            self.proc.stdin.close()
        rc = _wait_proc(self.proc)
        if rc != 0:
            self.tmp_p.unlink(missing_ok=True)
            raise RuntimeError(f"Failed encoding plate segment {self.out_mp4} (rc={rc})")
        self.tmp_p.replace(self.out_mp4)
        return self.out_mp4


class _StreamingQtrleRgbaWriter:
    """Streaming `qtrle` RGBA `.mov` encoder accepting 1 `(bgr, alpha)` frame at a time (`< 12 MB` RAM)."""

    def __init__(self, out_mov: Path, in_w: int, in_h: int, gear: _fsc.RenderGear) -> None:
        self.out_mov = out_mov
        self.out_mov.parent.mkdir(parents=True, exist_ok=True)
        self.tmp_p = self.out_mov.parent / f".tmp_{os.getpid()}_{self.out_mov.name}"
        self.bgra = np.empty((in_h, in_w, 4), dtype=np.uint8)
        vf = (
            f"scale={gear.width}:{gear.height}:flags=bicubic,format=argb"
            if (in_w != gear.width or in_h != gear.height)
            else "format=argb"
        )
        cmd = [
            "ffmpeg", "-y", "-v", "error",
            "-f", "rawvideo", "-pix_fmt", "bgra",
            "-s", f"{in_w}x{in_h}", "-r", str(gear.fps), "-i", "-",
            "-vf", vf,
            "-c:v", "qtrle", "-pix_fmt", "argb", "-threads", "2",
            str(self.tmp_p),
        ]
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    def write_frame(self, bgr: np.ndarray, alpha_u8: np.ndarray) -> None:
        assert self.proc.stdin is not None
        self.bgra[:, :, :3] = bgr
        self.bgra[:, :, 3] = alpha_u8[:, :, 0] if alpha_u8.ndim == 3 else alpha_u8
        self.proc.stdin.write(self.bgra.tobytes())

    def close(self) -> Path:
        if self.proc.stdin is not None:
            self.proc.stdin.close()
        rc = _wait_proc(self.proc)
        if rc != 0:
            self.tmp_p.unlink(missing_ok=True)
            raise RuntimeError(f"Failed encoding Z2 foreground matte {self.out_mov} (rc={rc})")
        self.tmp_p.replace(self.out_mov)
        return self.out_mov


def _predict_single_u2netp_alpha_clean(bgr: np.ndarray, kern: np.ndarray) -> np.ndarray:
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    a_u8 = _fsc.predict_u2netp_alpha_u8(rgb)
    fg_bin = (a_u8 >= 28).astype(np.uint8)
    n_lbl, lbls, stats, _ = cv2.connectedComponentsWithStats(fg_bin, connectivity=8)
    if n_lbl > 1:
        best = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        mask_keep = cv2.dilate(((lbls == best).astype(np.uint8)) * 255, kern, iterations=1)
        a_u8 = np.where(mask_keep > 0, a_u8, 0).astype(np.uint8)
    return a_u8


def _predict_strided_u2netp_alphas(frames_bgr: Sequence[np.ndarray], stride: int = 4) -> list[np.ndarray]:
    """Compute crisp `u2netp` human silhouette alphas across a small `frames_bgr` chunk."""
    nf = len(frames_bgr)
    if nf == 0:
        return []
    keys = list(range(0, nf, max(1, stride)))
    if keys[-1] != nf - 1:
        keys.append(nf - 1)
    kern = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    key_map = {ki: _predict_single_u2netp_alpha_clean(frames_bgr[ki], kern) for ki in keys}
    out: list[np.ndarray] = []
    ptr = 0
    for i in range(nf):
        while ptr + 1 < len(keys) and keys[ptr + 1] < i:
            ptr += 1
        k0 = keys[ptr]
        k1 = keys[min(len(keys) - 1, ptr + 1)]
        if k0 == k1 or i == k0:
            out.append(key_map[k0])
        else:
            w = (i - k0) / float(k1 - k0)
            out.append(cv2.addWeighted(key_map[k0], 1.0 - w, key_map[k1], w, 0.0))
    return out


def _blend_overlay_guarded_inplace(base_bgr: np.ndarray, ov_bgra: np.ndarray, ox: int, oy: int) -> None:
    """Composite `32%` normal backing + `68%` optical `overlay` masked strictly to glyph alpha (`0 MB` FIFO!)."""
    H, W = base_bgr.shape[:2]
    oh, ow = ov_bgra.shape[:2]
    yd0, yd1 = max(0, oy), min(H, oy + oh)
    xd0, xd1 = max(0, ox), min(W, ox + ow)
    if yd1 <= yd0 or xd1 <= xd0:
        return
    ys0, xs0 = yd0 - oy, xd0 - ox
    ch_h, ch_w = yd1 - yd0, xd1 - xd0
    sub_ov = ov_bgra[ys0 : ys0 + ch_h, xs0 : xs0 + ch_w]
    a_f = (sub_ov[:, :, 3:4].astype(np.float32)) * (1.0 / 255.0)
    if float(a_f.max()) <= 1e-3:
        return
    b_01 = base_bgr[yd0:yd1, xd0:xd1].astype(np.float32) * (1.0 / 255.0)
    s_01 = sub_ov[:, :, :3].astype(np.float32) * (1.0 / 255.0)
    ov_pure = np.where(b_01 < 0.5, 2.0 * b_01 * s_01, 1.0 - 2.0 * (1.0 - b_01) * (1.0 - s_01))
    mixed_01 = 0.68 * ov_pure + 0.32 * s_01
    comp_01 = b_01 * (1.0 - a_f) + mixed_01 * a_f
    base_bgr[yd0:yd1, xd0:xd1] = np.clip(comp_01 * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8)


def _decontaminate_hair_fringe_bgr(fg_bgr: np.ndarray, alpha_u8: np.ndarray) -> np.ndarray:
    """Suppress warm/dark room fringe on semi-transparent hair edges (`0.05 < a < 0.86`)."""
    a_f = (alpha_u8.astype(np.float32) * (1.0 / 255.0))[:, :, None]
    bg_mask = alpha_u8 < 16
    if int(bg_mask.sum()) >= 200:
        bg_med = np.median(fg_bgr[bg_mask], axis=0).astype(np.float32).reshape(1, 1, 3)
    else:
        bg_med = np.array([[[28.0, 30.0, 28.0]]], dtype=np.float32)
    fg_f = fg_bgr.astype(np.float32)
    fringe = (a_f > 0.05) & (a_f < 0.86)
    unmixed = np.clip((fg_f - bg_med * (1.0 - a_f)) / np.maximum(a_f, 0.30), 0.0, 248.0)
    return np.where(fringe, unmixed, fg_f).astype(np.uint8)


def _apply_chest_scrim_inplace(bgr: np.ndarray, strength: float = 0.34) -> None:
    """Apply subtle optical lower-chest silk scrim (`y >= 1260`) so Chest Tactile Rail text pops."""
    H = bgr.shape[0]
    y0 = int(round(1260.0 * (H / 1920.0)))
    span = max(1.0, float(H - y0))
    yy = np.arange(y0, H, dtype=np.float32)
    u = np.clip((yy - float(y0)) / span, 0.0, 1.0)
    w = (0.5 * (1.0 - np.cos(np.pi * u)))[:, None, None] * float(strength)
    sub = bgr[y0:H].astype(np.float32)
    bgr[y0:H] = np.clip(sub * (1.0 - w) + np.array([[[10.0, 10.0, 8.0]]], dtype=np.float32) * w + 0.5, 0.0, 255.0).astype(np.uint8)


def _plate_height_from_meta(mov: Path, default: int) -> int:
    """Rendered plate height from the `.typo_meta.json` sidecar of a kinetic `.mov` (the plate may have grown to its content)."""
    try:
        meta = json.loads(Path(f"{mov}.typo_meta.json").read_text(encoding="utf-8"))
        return int(meta.get("height") or default)
    except (OSError, ValueError, TypeError):
        return int(default)


def _build_light_studio_paper_canvas(bg_hex: str, width: int = 1080, height: int = 1920) -> np.ndarray:
    """Create a full-canvas `#EEF4EA` / `#FAFAFA` architectural studio paper plate (`0` speaker box!)."""
    b0, g0, r0 = hex_to_bgr(bg_hex, (234, 244, 238))
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    nx = (xx - width * 0.5) / (width * 0.65)
    ny = (yy - height * 0.46) / (height * 0.65)
    vig = np.clip(1.0 - 0.055 * (nx * nx + ny * ny), 0.90, 1.0)
    canvas = np.empty((height, width, 3), dtype=np.uint8)
    canvas[:, :, 0] = np.clip(b0 * vig, 0.0, 255.0).astype(np.uint8)
    canvas[:, :, 1] = np.clip(g0 * vig, 0.0, 255.0).astype(np.uint8)
    canvas[:, :, 2] = np.clip(r0 * vig, 0.0, 255.0).astype(np.uint8)
    canvas[::96, :, :] = np.maximum(0, canvas[::96, :, :].astype(np.int16) - 6).astype(np.uint8)
    canvas[:, ::96, :] = np.maximum(0, canvas[:, ::96, :].astype(np.int16) - 6).astype(np.uint8)
    return canvas


def render_stage5_segments_and_master(
    plan: dict[str, Any],
    *,
    roughcut_aroll_mp4: Path,
    audio_master_wav: Path,
    overlay_clips: list[dict[str, Any]],
    plate_mov_by_shot: dict[str, Path],
    rig_profile: dict[str, Any],
    assets_dir: Path,
    out_mp4: Path,
    gear: _fsc.RenderGear,
    cache_key: str,
    kodak_preset_override: str | None = None,
) -> dict[str, Any]:
    """
    Ultra-low-RAM (`< 90 MB` peak!) streaming Stage-5 renderer:
      - Streams `roughcut_aroll_60fps.mp4` frame-by-frame with `0`-frame lip-sync accuracy
      - Renders SHA-cached `Z0` plate segments + `Z2` light-wrapped `fg_matte_seg.mov` cutouts
      - Pre-bakes `overlay_guarded` onto `ST04` B-Roll streams (`0 MB` FFmpeg `split` FIFO!)
      - Composites `Z0 -> Z1 -> Z2 -> Z3 -> ScreenVFX` via `compose_master_depth_sandwich_ffmpeg`
    """
    _cam.configure_worker_simd_threads(2)
    seg_dir = assets_dir / f"segments_{gear.name}_v80"
    seg_dir.mkdir(parents=True, exist_ok=True)

    shots = plan.get("shots") or []
    fps = int(gear.fps)
    dur_s = float(plan["duration_sec"])
    total_frames = max(1, int(round(dur_s * fps)))
    is_podcast_orbit = str(plan.get("style_preset") or "").strip().lower() == "podcast_amber_orbit"
    color_world = str(plan.get("color_world") or ("podcast_amber_orbit" if is_podcast_orbit else "emerald_cream_7707"))
    kodak_preset = kodak_preset_override or COLOR_WORLD_TO_KODAK_PRESET.get(color_world, "emerald_cream")
    should_clean_wall = float(rig_profile.get("wall_luma", 90.0)) < 115.0

    if should_clean_wall:
        cmd_ref = [
            "ffmpeg", "-v", "error", "-ss", f"{min(max(0.2, dur_s * 0.52), dur_s - 0.1):.3f}",
            "-i", str(roughcut_aroll_mp4), "-vf", "scale=1080:1920:flags=lanczos",
            "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "bgr24", "-",
        ]
        pr_ref = subprocess.run(cmd_ref, capture_output=True, timeout=_RUN_TIMEOUT_S)
        if pr_ref.returncode == 0 and len(pr_ref.stdout) == 1080 * 1920 * 3:
            ref_bgr = np.frombuffer(pr_ref.stdout, dtype=np.uint8).reshape(1920, 1080, 3).copy()
            _fsc.init_hair_safe_wall_reference(ref_bgr, cache_key=cache_key)

    ovs_by_shot: dict[str, list[dict[str, Any]]] = {}
    for ov in overlay_clips:
        ovs_by_shot.setdefault(ov["shot_id"], []).append(ov)

    stream_cmd = [
        "ffmpeg", "-v", "error",
        "-i", str(roughcut_aroll_mp4),
        "-vf", f"fps={fps},scale=1080:1920:flags=bicubic",
        "-frames:v", str(total_frames + 8),
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-",
    ]
    reader = subprocess.Popen(stream_cmd, stdout=subprocess.PIPE)
    assert reader.stdout is not None
    frame_bytes = 1080 * 1920 * 3
    last_good_aroll = np.zeros((1920, 1080, 3), dtype=np.uint8)

    def _read_one_aroll() -> np.ndarray:
        nonlocal last_good_aroll
        buf = reader.stdout.read(frame_bytes)  # type: ignore[union-attr]
        if len(buf) == frame_bytes:
            last_good_aroll = np.frombuffer(buf, dtype=np.uint8).reshape(1920, 1080, 3).copy()
        return last_good_aroll

    def _skip_aroll(count: int) -> None:
        nonlocal last_good_aroll
        for _ in range(count):
            buf = reader.stdout.read(frame_bytes)  # type: ignore[union-attr]
            if len(buf) == frame_bytes:
                last_good_aroll = np.frombuffer(buf, dtype=np.uint8).reshape(1920, 1080, 3).copy()

    plate_segs: list[Path] = []
    fg_matte_clips: list[dict[str, Any]] = []
    prebaked_beat_ids: set[str] = set()
    ema_wall_state: dict[str, np.ndarray] = {}
    chin_y_px = int(round(float(rig_profile.get("chin_y") or 1140.0)))
    crown_y_px = int(round(float(rig_profile.get("hair_crown_y") or 810.0)))
    kern_cc = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))

    try:
        for sh in shots:
            sid = sh["shot_id"]
            st = sh["state"]
            s0 = float(sh["start_s"])
            s1 = float(sh["end_s"])
            f0 = int(round(s0 * fps))
            f1 = max(f0 + 1, int(round(s1 * fps)))
            nf_shot = f1 - f0

            shot_ovs = ovs_by_shot.get(sid, [])
            z1_ovs = [o for o in shot_ovs if o["z_plane"] == "behind_subject"]
            guarded_ovs = (
                [o for o in shot_ovs if o.get("blend_mode") == "overlay_guarded"]
                if st == "ST04_LUMINANCE_BLEND_BROLL"
                else []
            )
            for go in guarded_ovs:
                prebaked_beat_ids.add(go["beat_id"])

            has_chest_ov = any(o["z_plane"] == "front" and float(o["cy"]) >= 1200.0 for o in shot_ovs)

            seg_sig = json.dumps(
                {
                    "sid": sid,
                    "st": st,
                    "style": "podcast_amber_orbit" if is_podcast_orbit else "dviet",
                    "f0": f0,
                    "f1": f1,
                    "cam": sh.get("camera"),
                    "vfx": sh.get("vfx") if is_podcast_orbit else None,
                    "bg": sh.get("canvas_bg_hex"),
                    "broll": sh.get("broll_source"),
                    "kodak": kodak_preset,
                    "wall_cleaner": "v81_podcast_amber" if is_podcast_orbit else "v80_dyn_morph_v4",
                    "chest_scrim": has_chest_ov,
                    "plate_mov": str(plate_mov_by_shot.get(sid, "")),
                    "z1": [(z["path"], z["at"], z["dur"], z["cx"], z["cy"]) for z in z1_ovs],
                    "guarded": [(g["path"], g["at"], g["dur"], g["cx"], g["cy"]) for g in guarded_ovs],
                },
                sort_keys=True,
                ensure_ascii=False,
            )
            seg_hash = hashlib.sha256(seg_sig.encode("utf-8")).hexdigest()[:12]
            seg_mp4 = seg_dir / f"plate_{sid}_{seg_hash}.mp4"
            matte_mov = seg_dir / f"fg_matte_{sid}_{seg_hash}.mov"

            need_matte = bool(z1_ovs)
            if seg_mp4.is_file() and (not need_matte or matte_mov.is_file()):
                _skip_aroll(nf_shot)
                plate_segs.append(seg_mp4)
                if need_matte:
                    z0_ov = z1_ovs[0]
                    rel_f0_c = max(0, min(nf_shot - 1, int(round((float(z0_ov["at"]) - s0) * fps))))
                    n_ov_c = max(1, min(nf_shot - rel_f0_c, int(round(float(z0_ov["dur"]) * fps))))
                    fg_matte_clips.append(
                        {
                            "shot_id": sid,
                            "path": str(matte_mov.resolve()),
                            "at": round(s0 + rel_f0_c / float(fps), 6),
                            "dur": round(n_ov_c / float(fps), 6),
                            "orig_w": 1080,
                            "orig_h": 1920,
                            "scale": 1.0,
                            "cx": 540.0,
                            "cy": 960.0,
                            "x_reframe_offset_px": 0.0,
                        }
                    )
                continue

            track = _build_shot_camera_track(sh, fps=fps)
            samples = track.bake_frames(nf_shot)

            if st in _flash.WHITE_CARD_STATES:
                _skip_aroll(nf_shot)
                white_frame = _flash.white_card_frame()
                mp4_writer = _StreamingMp4Writer(seg_mp4, 1080, 1920, gear)
                for _ in range(nf_shot):
                    mp4_writer.write_frame(white_frame)
                mp4_writer.close()
                plate_segs.append(seg_mp4)
                continue

            if st == "PO02_CONCENTRIC_ORBIT_RADAR":
                vfx_sh = sh.get("vfx") or {}
                iris_buf: list[np.ndarray] = []
                for _ in range(nf_shot):
                    raw_f = _read_one_aroll()
                    clean_f = (
                        _fsc.clean_aroll_preserve_hair_crown(
                            raw_f, hair_crown_y=crown_y_px, cache_key=cache_key, ema_state=ema_wall_state
                        )
                        if should_clean_wall
                        else raw_f
                    )
                    iris_buf.append(_fsc.apply_podcast_amber_studio_grade(clean_f, warmth=0.22, chest_vignette=0.14))
                fcx_rig = float(rig_profile.get("face_cx") or 540.0)
                fcy_rig = float(rig_profile.get("eye_y") or 980.0) + 32.0
                ent_f = max(4, int(round(int(vfx_sh.get("enter_frames", 18)) * (fps / 60.0))))
                ext_f = max(4, int(round(int(vfx_sh.get("exit_frames", 18)) * (fps / 60.0))))
                iris_comp = _fsc.render_circular_iris_orbit_frames(
                    iris_buf,
                    iris_cx=int(vfx_sh.get("iris_cx", 540)),
                    iris_cy=int(vfx_sh.get("iris_cy", 860)),
                    iris_r=int(vfx_sh.get("iris_r", 172)),
                    enter_frames=ent_f,
                    exit_frames=ext_f,
                    face_center=(fcx_rig, fcy_rig),
                )
                mp4_writer = _StreamingMp4Writer(seg_mp4, 1080, 1920, gear)
                for fr_i in iris_comp:
                    mp4_writer.write_frame(fr_i)
                mp4_writer.close()
                del iris_buf, iris_comp
                plate_segs.append(seg_mp4)
                continue

            if st == "ST03_FULL_CANVAS_LIGHT_EXPLAINER":
                _skip_aroll(nf_shot)
                paper_base = _build_light_studio_paper_canvas(str(sh.get("canvas_bg_hex") or "#EEF4EA"))
                p_mov = plate_mov_by_shot.get(sid)
                ov_reader = _StreamingRgbaMovReader(p_mov, 1080, 1920, nf_shot, fps)
                mp4_writer = _StreamingMp4Writer(seg_mp4, 1080, 1920, gear)
                try:
                    for idx_f in range(nf_shot):
                        ov_f = ov_reader.read_frame()
                        a_f = (ov_f[:, :, 3:4].astype(np.float32)) * (1.0 / 255.0)
                        comp = (
                            paper_base.astype(np.float32) * (1.0 - a_f)
                            + ov_f[:, :, :3].astype(np.float32) * a_f
                            + 0.5
                        ).astype(np.uint8)
                        warped = _cam.render_camera_plate_60fps(
                            comp, track, samples[idx_f].t_sec, sample=samples[idx_f], shutter_angle_deg=90.0
                        )
                        mp4_writer.write_frame(warped)
                finally:
                    ov_reader.close()
                mp4_writer.close()
                plate_segs.append(seg_mp4)
                continue

            if st == "ST04_LUMINANCE_BLEND_BROLL":
                _skip_aroll(nf_shot)
                b_info = sh.get("broll_source") or {}
                b_path = Path(str(b_info.get("path", ""))) if b_info.get("path") else None
                b_reader = _StreamingBrollBgrReader(b_path, nf_shot, fps)
                g_ov_info = guarded_ovs[0] if guarded_ovs else None
                g_rel_f0 = max(0, int(round((float(g_ov_info["at"]) - s0) * fps))) if g_ov_info else -1
                g_n_f = max(1, int(round(float(g_ov_info["dur"]) * fps))) if g_ov_info else 0
                g_reader = (
                    _StreamingRgbaMovReader(
                        Path(g_ov_info["path"]), int(g_ov_info["orig_w"]), int(g_ov_info["orig_h"]), g_n_f, fps
                    )
                    if g_ov_info
                    else None
                )
                g_ox = int(round(float(g_ov_info["cx"]) - int(g_ov_info["orig_w"]) * 0.5)) if g_ov_info else 0
                g_oy = int(round(float(g_ov_info["cy"]) - int(g_ov_info["orig_h"]) * 0.5)) if g_ov_info else 0
                mp4_writer = _StreamingMp4Writer(seg_mp4, 1080, 1920, gear)
                try:
                    for idx_f in range(nf_shot):
                        raw_b = b_reader.read_frame()
                        w_bgr = _cam.render_camera_plate_60fps(raw_b, track, samples[idx_f].t_sec, sample=samples[idx_f])
                        g_bgr = _fsc.apply_dviet_kodak2383_film_grade(
                            w_bgr, preset=kodak_preset, halation_strength=0.16, grain_sigma=0.35
                        )
                        if g_reader is not None and g_rel_f0 <= idx_f < (g_rel_f0 + g_n_f):
                            _blend_overlay_guarded_inplace(g_bgr, g_reader.read_frame(), g_ox, g_oy)
                        mp4_writer.write_frame(g_bgr)
                finally:
                    b_reader.close()
                    if g_reader is not None:
                        g_reader.close()
                mp4_writer.close()
                plate_segs.append(seg_mp4)
                continue

            # Camera A-Roll States: ST01, ST02, ST05, ST06 (streamed in small chunks!)
            hal_str = 0.18 if st == "ST05_MOODY_MYTH_UNDERWATER_DROP" else 0.14
            mp4_writer = _StreamingMp4Writer(seg_mp4, 1080, 1920, gear)

            def _grade_one_aroll(idx_local: int) -> np.ndarray:
                raw_f = _read_one_aroll()
                clean_f = (
                    _fsc.clean_aroll_preserve_hair_crown(
                        raw_f, hair_crown_y=crown_y_px, cache_key=cache_key, ema_state=ema_wall_state
                    )
                    if should_clean_wall
                    else raw_f
                )
                cam_f = _cam.render_camera_plate_60fps(clean_f, track, samples[idx_local].t_sec, sample=samples[idx_local])
                if is_podcast_orbit:
                    vfx_s = sh.get("vfx") or {}
                    graded_f = _fsc.apply_podcast_amber_studio_grade(cam_f, warmth=0.22, chest_vignette=0.28)
                    n_flash = _flash.flash_frame_count("white_flash_2f", fps)
                    if vfx_s.get("white_flash_2f_exit") and idx_local >= max(0, nf_shot - n_flash):
                        curve = _flash.flash_alpha_curve("white_flash_2f", fps)
                        return _flash.apply_white_flash(graded_f, curve[min(len(curve) - 1, idx_local - (nf_shot - n_flash))])
                    return graded_f
                grd_f = _fsc.apply_dviet_kodak2383_film_grade(
                    cam_f, preset=kodak_preset, halation_strength=hal_str, grain_sigma=0.35
                )
                if has_chest_ov and st != "ST06_SHUTTER_POLAROID_FINISHER":
                    _apply_chest_scrim_inplace(grd_f, strength=0.32)
                if st == "ST06_SHUTTER_POLAROID_FINISHER" and idx_local >= min(nf_shot - 1, max(4, int(round(0.13 * fps)))):
                    sm_b = cv2.GaussianBlur(cv2.resize(grd_f, (270, 480), interpolation=cv2.INTER_AREA), (0, 0), 4.5)
                    grd_f = (cv2.resize(sm_b, (1080, 1920), interpolation=cv2.INTER_LINEAR).astype(np.float32) * 0.44).astype(np.uint8)
                return grd_f

            if st == "ST01_HOOK_CLONE_STROBE":
                hook_len = min(nf_shot, max(10, int(round(28.0 * (fps / 60.0)))))
                st_f = max(4, int(round(12.0 * (fps / 60.0))))
                cv_f = max(6, hook_len - st_f)
                hook_buf = [_grade_one_aroll(idx_f) for idx_f in range(hook_len)]
                hook_alphas = _predict_strided_u2netp_alphas(hook_buf, stride=max(1, fps // 20))
                hook_comp = _fsc.render_clone_strobe_hook_frames(
                    hook_buf,
                    hook_alphas,
                    fps=fps,
                    flank_dx_px=165.0,
                    clone_scale=0.94,
                    strobe_frames=st_f,
                    converge_frames=cv_f,
                )
                for hc_f in hook_comp:
                    mp4_writer.write_frame(hc_f)
                del hook_buf, hook_alphas, hook_comp
                for idx_f in range(hook_len, nf_shot):
                    mp4_writer.write_frame(_grade_one_aroll(idx_f))
                mp4_writer.close()
                plate_segs.append(seg_mp4)
                continue

            if not need_matte:
                for idx_f in range(nf_shot):
                    mp4_writer.write_frame(_grade_one_aroll(idx_f))
                mp4_writer.close()
                plate_segs.append(seg_mp4)
                continue

            # `ST02` with `kt13` Behind-Subject Z-Depth + Directional Optical Light-Wrap (4-frame sliding window!)
            z0_ov = z1_ovs[0]
            rel_f0 = max(0, min(nf_shot - 1, int(round((float(z0_ov["at"]) - s0) * fps))))
            n_ov_f = max(1, min(nf_shot - rel_f0, int(round(float(z0_ov["dur"]) * fps))))
            zw, zh = int(z0_ov["orig_w"]), int(z0_ov["orig_h"])
            ox = int(round(float(z0_ov["cx"]) - zw * 0.5))
            oy = int(round(float(z0_ov["cy"]) - zh * 0.5))

            y_dst0, y_dst1 = max(0, oy), min(1920, oy + zh)
            x_dst0, x_dst1 = max(0, ox), min(1080, ox + zw)
            y_src0, x_src0 = y_dst0 - oy, x_dst0 - ox
            cp_h, cp_w = y_dst1 - y_dst0, x_dst1 - x_dst0

            # Stream pre-overlay frames
            for idx_f in range(rel_f0):
                mp4_writer.write_frame(_grade_one_aroll(idx_f))

            z1_reader = _StreamingRgbaMovReader(Path(z0_ov["path"]), zw, zh, n_ov_f, fps)
            matte_writer = _StreamingQtrleRgbaWriter(matte_mov, 1080, 1920, gear)
            z1_canvas_bgr = np.zeros((1920, 1080, 3), dtype=np.uint8)
            z1_canvas_a = np.zeros((1920, 1080), dtype=np.uint8)
            u2_stride = max(1, fps // 15)  # 4 frames @ 60fps -> only 24 MB buffer!

            try:
                pos = 0
                prev_end_alpha: np.ndarray | None = None
                while pos < n_ov_f:
                    chunk_len = min(u2_stride, n_ov_f - pos)
                    chunk_frames = [_grade_one_aroll(rel_f0 + pos + k) for k in range(chunk_len)]
                    a_start = (
                        prev_end_alpha
                        if prev_end_alpha is not None
                        else _predict_single_u2netp_alpha_clean(chunk_frames[0], kern_cc)
                    )
                    a_end = (
                        a_start
                        if chunk_len == 1
                        else _predict_single_u2netp_alpha_clean(chunk_frames[-1], kern_cc)
                    )
                    prev_end_alpha = a_end

                    for k in range(chunk_len):
                        f_cur = chunk_frames[k]
                        mp4_writer.write_frame(f_cur)
                        w_interp = (k / float(max(1, chunk_len - 1))) if chunk_len > 1 else 0.0
                        a_cur = (
                            a_start
                            if chunk_len == 1 or k == 0
                            else cv2.addWeighted(a_start, 1.0 - w_interp, a_end, w_interp, 0.0)
                        )

                        z1_frame = z1_reader.read_frame()
                        z1_canvas_bgr.fill(0)
                        z1_canvas_a.fill(0)
                        if cp_h > 0 and cp_w > 0:
                            z1_canvas_bgr[y_dst0:y_dst1, x_dst0:x_dst1] = z1_frame[y_src0 : y_src0 + cp_h, x_src0 : x_src0 + cp_w, :3]
                            z1_canvas_a[y_dst0:y_dst1, x_dst0:x_dst1] = z1_frame[y_src0 : y_src0 + cp_h, x_src0 : x_src0 + cp_w, 3]

                        decontam_fg = _decontaminate_hair_fringe_bgr(f_cur, a_cur)
                        w_fg, f_a = _fsc.compute_directional_typo_lightwrap(
                            decontam_fg,
                            a_cur,
                            z1_canvas_bgr,
                            z1_canvas_a,
                            strength=0.45,
                            chin_y=chin_y_px,
                            sublayer_feather_px=29.0,
                            head_feather_px=1.4,
                        )
                        matte_writer.write_frame(w_fg, f_a)
                    pos += chunk_len
            finally:
                z1_reader.close()

            matte_writer.close()
            fg_matte_clips.append(
                {
                    "shot_id": sid,
                    "path": str(matte_mov.resolve()),
                    "at": round(s0 + rel_f0 / float(fps), 6),
                    "dur": round(n_ov_f / float(fps), 6),
                    "orig_w": 1080,
                    "orig_h": 1920,
                    "scale": 1.0,
                    "cx": 540.0,
                    "cy": 960.0,
                    "x_reframe_offset_px": 0.0,
                }
            )

            # Stream post-overlay tail frames
            for idx_f in range(rel_f0 + n_ov_f, nf_shot):
                mp4_writer.write_frame(_grade_one_aroll(idx_f))
            mp4_writer.close()
            plate_segs.append(seg_mp4)
    finally:
        reader.stdout.close()
        _wait_proc(reader)

    # Optical Screen VFX (`screen_vfx_clips`: Warm Amber Light-Leak in podcast_amber_orbit, Edge Film-Burn in dviet)
    vfx_dir = assets_dir / "optical_vfx_v80"
    vfx_dir.mkdir(parents=True, exist_ok=True)
    screen_vfx_clips: list[dict[str, Any]] = []
    if is_podcast_orbit:
        amber_leak_mp4 = vfx_dir / f"warm_amber_light_leak_{fps}fps.mp4"
        if not amber_leak_mp4.is_file():
            _fsc.generate_warm_amber_light_leak_mp4(
                amber_leak_mp4, duration_s=0.35, fps=fps, width=gear.width, height=gear.height
            )
        for i_sh, sh in enumerate(shots):
            if (sh.get("vfx") or {}).get("warm_amber_light_leak_exit") and _flash.leak_allowed(shots, i_sh):
                leak_at = max(0.0, round(float(sh["end_s"]) - 0.14, 4))
                screen_vfx_clips.append(
                    {"path": str(amber_leak_mp4.resolve()), "at": leak_at, "dur": 0.35,
                     "opacity": _flash.FLASH_PRESETS["warm_amber_light_leak"]["opacity"]}
                )
    else:
        burn_right = vfx_dir / f"edge_film_burn_right_{fps}fps.mp4"
        burn_left = vfx_dir / f"edge_film_burn_topleft_{fps}fps.mp4"
        if not burn_right.is_file():
            _fsc.generate_edge_optical_film_burn_mp4(burn_right, duration_s=0.26, fps=fps, edge="right", width=gear.width, height=gear.height)
        if not burn_left.is_file():
            _fsc.generate_edge_optical_film_burn_mp4(burn_left, duration_s=0.22, fps=fps, edge="top_left", width=gear.width, height=gear.height)

        for sh in shots:
            if sh["state"] == "ST05_MOODY_MYTH_UNDERWATER_DROP":
                dfx = sh.get("audio_drop_fx") or {}
                drop_t = float(dfx.get("beat_drop_at_s") or sh["start_s"])
                screen_vfx_clips.append(
                    {"path": str(burn_right.resolve()), "at": max(0.0, round(drop_t - 0.05, 4)), "dur": 0.26, "opacity": 0.78}
                )
            elif sh["state"] == "ST04_LUMINANCE_BLEND_BROLL" and float(sh["start_s"]) > 1.0:
                screen_vfx_clips.append(
                    {"path": str(burn_left.resolve()), "at": max(0.0, round(float(sh["start_s"]) - 0.04, 4)), "dur": 0.22, "opacity": 0.64}
                )

    ffmpeg_overlays = [ov for ov in overlay_clips if ov["beat_id"] not in prebaked_beat_ids]

    # Master 4-Plane Z-Depth Sandwich FFmpeg Render (`grain_c0s=0` keeps white polarity cards crisp `#FFFFFF`!)
    _fsc.compose_master_depth_sandwich_ffmpeg(
        plate_segs=plate_segs,
        audio_master_wav=audio_master_wav,
        overlay_clips=ffmpeg_overlays,
        out_mp4=out_mp4,
        fg_matte_clips=fg_matte_clips,
        screen_vfx_clips=screen_vfx_clips,
        gear=gear,
        x_reframe_offset_px=0.0,
        base_scale=1.0,
        grain_c0s=0 if is_podcast_orbit else 1,
        threads=4,
    )
    strip_deliverable_metadata(out_mp4)
    return {
        "master_mp4": out_mp4,
        "plate_segs": plate_segs,
        "fg_matte_clips": fg_matte_clips,
        "screen_vfx_clips": screen_vfx_clips,
    }


def export_portable_v80_fcproj(
    fcproj_path: Path,
    *,
    slug: str,
    plan: dict[str, Any],
    plate_segs: Sequence[Path],
    overlay_clips: Sequence[dict[str, Any]],
    fg_matte_clips: Sequence[dict[str, Any]],
    screen_vfx_clips: Sequence[dict[str, Any]],
    audio_stems_dir: Path,
    audio_master_wav: Path,
    gear: _fsc.RenderGear,
) -> Path:
    """
    Export a 100% portable, editable FilmCraft `schema_version: 17` `.fcproj` manifest
    storing strictly relative paths (`os.path.relpath` from `fcproj_path.parent` -> `0` hardcoded user paths!).
    """
    base_dir = fcproj_path.parent.resolve()
    fps = int(gear.fps)
    dur_s = float(plan["duration_sec"])

    def _rel(p: Path | str) -> str:
        return Path(os.path.relpath(Path(p).resolve(), base_dir)).as_posix()

    def _ticks(sec: float) -> int:
        return max(0, int(round(float(sec) * TICKS_PER_SEC)))

    blend_choice_map = {
        "normal": 0,
        "screen": 8,
        "overlay_guarded": 13,
        "difference": 18,
        "exclusion": 19,
    }

    items: dict[str, Any] = {}
    root_children: list[dict[str, int]] = [{"Item": 1}]
    next_item_id = 10
    next_clip_id = 1000
    media_id_by_rel: dict[str, int] = {}

    def _register_media(file_path: Path, is_audio: bool = False, has_alpha: bool = False, dur_hint_s: float = 2.0) -> int:
        nonlocal next_item_id
        rel_p = _rel(file_path)
        if rel_p in media_id_by_rel:
            return media_id_by_rel[rel_p]
        mid = next_item_id
        next_item_id += 1
        fsize = file_path.stat().st_size if file_path.is_file() else 0
        fp_hex = hashlib.sha256(f"{rel_p}:{fsize}".encode("utf-8")).hexdigest()[:16]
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
                    "width": gear.width,
                    "height": gear.height,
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
        cx: float = 540.0,
        cy: float = 960.0,
        blend_choice: int = 0,
        opacity_pct: float = 100.0,
    ) -> dict[str, Any]:
        nonlocal next_clip_id
        cid = next_clip_id
        next_clip_id += 1
        sx = gear.scale_xy
        return {
            "id": cid,
            "item": media_id,
            "name": name,
            "label": "Violet",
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
                        "anchor": {"value": {"Vec2": {"x": round(gear.width * 0.5, 1), "y": round(gear.height * 0.5, 1)}}},
                        "anti_flicker": {"value": {"Float": 0.0}},
                        "position": {"value": {"Vec2": {"x": round(cx * sx, 1), "y": round(cy * sx, 1)}}},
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
                        "blend": {"value": {"Choice": int(blend_choice)}},
                        "opacity": {"value": {"Float": float(opacity_pct)}},
                    },
                },
                {"effect": "time_remap", "enabled": True, "params": {"speed": {"value": {"Float": 100.0}}}},
            ],
            "markers": [],
            "gain_db": 0.0,
            "frame_hold": None,
            "scale_to_frame": False,
        }

    # Build V1..V5 video tracks
    shots = plan.get("shots") or []
    v1_clips: list[dict[str, Any]] = []
    for sh, seg_p in zip(shots, plate_segs):
        mid = _register_media(seg_p, is_audio=False, has_alpha=False, dur_hint_s=float(sh["dur_s"]))
        v1_clips.append(_make_video_clip(mid, f"{sh['shot_id']} · {sh['state']}", float(sh["start_s"]), float(sh["dur_s"])))

    v2_z1_clips: list[dict[str, Any]] = []
    v4_z3_clips: list[dict[str, Any]] = []
    for ov in overlay_clips:
        ov_p = Path(ov["path"])
        mid = _register_media(ov_p, is_audio=False, has_alpha=True, dur_hint_s=float(ov["dur"]))
        b_choice = blend_choice_map.get(str(ov.get("blend_mode") or "normal"), 0)
        clip_obj = _make_video_clip(
            mid,
            f"{ov['beat_id']} · {ov['template']}",
            float(ov["at"]),
            float(ov["dur"]),
            cx=float(ov["cx"]),
            cy=float(ov["cy"]),
            blend_choice=b_choice,
        )
        if ov["z_plane"] == "behind_subject":
            v2_z1_clips.append(clip_obj)
        else:
            v4_z3_clips.append(clip_obj)

    v3_z2_clips: list[dict[str, Any]] = []
    for mc in fg_matte_clips:
        mc_p = Path(mc["path"])
        mid = _register_media(mc_p, is_audio=False, has_alpha=True, dur_hint_s=float(mc["dur"]))
        v3_z2_clips.append(_make_video_clip(mid, f"Z2 LightWrap · {mc['shot_id']}", float(mc["at"]), float(mc["dur"])))

    v5_screen_clips: list[dict[str, Any]] = []
    for s_i, sc in enumerate(screen_vfx_clips):
        sc_p = Path(sc["path"])
        mid = _register_media(sc_p, is_audio=False, has_alpha=False, dur_hint_s=float(sc["dur"]))
        v5_screen_clips.append(
            _make_video_clip(
                mid,
                f"Edge Film Burn {s_i + 1:02d}",
                float(sc["at"]),
                float(sc["dur"]),
                blend_choice=8,
                opacity_pct=round(float(sc.get("opacity", 0.75)) * 100.0, 1),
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

    # Build A1..A4 audio tracks from exported 24-bit stems (or master wav fallback)
    stem_specs = [
        (8, "A1 · Studio Voice 48kHz (Zero-Drift Lip-Sync)", audio_stems_dir / "stem_a1_voice_48k.wav"),
        (9, "A2 · BGM Sub/Rhythm <=180Hz (Phase-Locked)", audio_stems_dir / "stem_a6_bgm_rhythm_180hz_48k.wav"),
        (10, "A3 · BGM Mid/High (380Hz Underwater LPF + Carve)", audio_stems_dir / "stem_a7_bgm_synth_carved_48k.wav"),
        (11, "A4 · Organic Foley SFX Bus (R217 Peak-Aligned)", audio_stems_dir / "stem_a2_sfx_bus_48k.wav"),
    ]
    audio_tracks: list[dict[str, Any]] = []
    for at_id, at_name, stem_p in stem_specs:
        use_p = stem_p if stem_p.is_file() else audio_master_wav
        if not use_p.is_file():
            continue
        mid = _register_media(use_p, is_audio=True, dur_hint_s=dur_s)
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
                        "name": use_p.stem,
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
        "name": f"{slug}_v80_Autonomous_Sequence",
        "label": "Forest",
        "kind": {
            "Sequence": {
                "settings": {
                    "width": gear.width,
                    "height": gear.height,
                    "frame_rate": {"num": fps, "den": 1},
                    "par": [1, 1],
                    "sample_rate": 48000,
                    "drop_frame": False,
                    "display": "Timecode",
                    "preset": f"{gear.width}x{gear.height} {fps}",
                    "audio_master": "Stereo",
                    "preview_codec": "ProRes 422",
                    "max_bit_depth": False,
                    "max_render_quality": True,
                    "working_space": "Rec. 709",
                    "color": {"working": "Rec709", "wide_gamut": False, "auto_tone_map": True},
                },
                "video_tracks": [
                    _vtrack(1, "V1 · Z0 Kodak-2383 Studio & 3D Light Plates", v1_clips),
                    _vtrack(2, "V2 · Z1 Behind-Subject Giant Kinetic Typography", v2_z1_clips),
                    _vtrack(3, "V3 · Z2 Light-Wrapped Subject Foreground Matte", v3_z2_clips),
                    _vtrack(4, "V4 · Z3 Front Kinetic & Luminance Blend Overlays", v4_z3_clips),
                    _vtrack(5, "V5 · Edge Optical Film-Burn Screen VFX", v5_screen_clips),
                ],
                "audio_tracks": audio_tracks,
            }
        },
        "metadata": {
            "engine": f"auto_dviet_director_v{VERSION}",
            "color_world": plan.get("color_world"),
            "style_preset": plan.get("style_preset"),
        },
        "created": 1,
    }

    doc = {
        "format": "filmcraft.project",
        "schema_version": 17,
        "generator": "FilmCraft 0.20.1",
        "project": {
            "name": f"{slug}_v80",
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
            "root": {"id": 0, "name": f"{slug}_v80", "children": root_children},
            "items": items,
        },
    }
    fcproj_path.parent.mkdir(parents=True, exist_ok=True)
    fcproj_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return fcproj_path


# ---------------------------------------------------------------------------
# Visual Contact Sheet Generator (16 Frames)
# ---------------------------------------------------------------------------

def render_16frame_contact_sheet(
    video_path: Path,
    plan: dict[str, Any],
    out_jpg: Path,
    *,
    title_banner: str = "",
) -> Path:
    """Render a high-clarity `4x4` (`16`-frame) QA contact sheet covering all 6 `@__dviet` states."""
    dur_s = max(1.0, float(plan.get("duration_sec") or 40.0))
    shots = plan.get("shots") or []

    # Sample timestamps ensuring every shot state (especially ST01, ST02 kt13, ST03, ST04, ST05, ST06) is represented
    landmark_ts: list[tuple[float, str]] = []
    for sh in shots:
        st_short = str(sh.get("state") or "SHOT").replace("ST0", "S").split("_")[0]
        tpl_short = str(sh.get("kt_template") or sh.get("studio_plate_template") or "")[:12]
        mid_t = float(sh["start_s"]) + 0.42 * float(sh["dur_s"])
        if sh.get("state") == "ST01_HOOK_CLONE_STROBE":
            mid_t = float(sh["start_s"]) + 0.14
        elif sh.get("state") == "ST06_SHUTTER_POLAROID_FINISHER":
            mid_t = float(sh["start_s"]) + min(float(sh["dur_s"]) - 0.15, 0.55)
        landmark_ts.append((min(dur_s - 0.08, max(0.03, mid_t)), f"{st_short}:{tpl_short}"))

    while len(landmark_ts) < 16:
        t_fill = (len(landmark_ts) + 0.5) * dur_s / 16.0
        landmark_ts.append((min(dur_s - 0.08, t_fill), f"t={t_fill:.1f}s"))
    if len(landmark_ts) > 16:
        idxs = [int(round(i * (len(landmark_ts) - 1) / 15.0)) for i in range(16)]
        landmark_ts = [landmark_ts[i] for i in idxs]
    landmark_ts.sort(key=lambda x: x[0])

    tw, th = 324, 576
    pad = 16
    hdr_h = 68 if title_banner else 20
    sheet_w = pad + 4 * (tw + pad)
    sheet_h = hdr_h + 4 * (th + pad) + pad
    sheet = Image.new("RGB", (sheet_w, sheet_h), (12, 14, 18))
    draw = ImageDraw.Draw(sheet)

    try:
        font_hdr = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 24)
        font_lbl = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 15)
    except Exception:
        font_hdr = ImageFont.load_default()
        font_lbl = ImageFont.load_default()

    if title_banner:
        draw.text((pad, 20), title_banner, fill=(244, 246, 250), font=font_hdr)

    for idx, (ts, tag) in enumerate(landmark_ts[:16]):
        cmd = [
            "ffmpeg", "-v", "error", "-ss", f"{ts:.3f}", "-i", str(video_path),
            "-vf", f"scale={tw}:{th}:flags=lanczos", "-frames:v", "1",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
        ]
        pr = subprocess.run(cmd, capture_output=True, timeout=_RUN_TIMEOUT_S)
        if pr.returncode == 0 and len(pr.stdout) == tw * th * 3:
            im = Image.frombytes("RGB", (tw, th), pr.stdout)
        else:
            im = Image.new("RGB", (tw, th), (24, 26, 32))

        r_i, c_i = divmod(idx, 4)
        x0 = pad + c_i * (tw + pad)
        y0 = hdr_h + r_i * (th + pad)
        sheet.paste(im, (x0, y0))
        draw.rectangle([x0 + 8, y0 + 8, x0 + tw - 8, y0 + 34], fill=(10, 12, 16))
        draw.text((x0 + 14, y0 + 12), f"#{idx+1:02d} {ts:05.2f}s · {tag}", fill=(167, 243, 208), font=font_lbl)

    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_jpg, format="JPEG", quality=92, optimize=True)
    strip_deliverable_metadata(out_jpg)
    return out_jpg


# ---------------------------------------------------------------------------
# Stage 6: Closed-Loop `@__dviet` Discriminator Training & Auto-Repair
# ---------------------------------------------------------------------------

def _derive_closed_loop_repair_directives(
    blind_res: dict[str, Any],
    plan_res: dict[str, Any],
    cur_plan: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """
    Translate `evaluate_dviet_parity` bottlenecks + telemetry from BOTH blind and plan-aware
    passes into surgical `apply_discriminator_auto_repair` patches + stage render overrides.
    """
    planner_patch: dict[str, Any] = {"enforce_anti_v73_bans": True, "max_pill_share": 0.0}
    render_overrides: dict[str, Any] = {}

    tel = plan_res.get("telemetry") or blind_res.get("telemetry") or {}
    s_min = {
        k: min(float(blind_res["sub_scores"][k]), float(plan_res["sub_scores"][k]))
        for k in blind_res["sub_scores"]
    }

    # S1: Pacing & C2 Camera
    if s_min["S1_pacing_camera_c2"] < 84.0 or float(tel.get("shot_dur_cv", 0.5)) < 0.38:
        planner_patch["merge_short_shots_below_s"] = 0.92
        planner_patch["min_zoom_out_to_in_ratio"] = 2.4

    # S2: 3-Zone Typography Balance & Top-Slot Guard
    zones = tel.get("typo_zone_shares_upper_mid_chest") or [0.25, 0.38, 0.37]
    u_sh, _m_sh, c_sh = float(zones[0]), float(zones[1]), float(zones[2])
    if s_min["S2_kinetic_typography_60fps"] < 85.0 or (u_sh > 0.30 and c_sh < 0.32):
        render_overrides["chest_bias"] = 0.25

    # S3: Z-Depth, Hair Crown & Framing
    if s_min["S3_zdepth_hair_framing"] < 86.0 or float(tel.get("flat_webcam_card_pct", 0.0)) > 2.0:
        planner_patch["min_zdepth_beats"] = max(3, int(cur_plan.get("metrics", {}).get("zdepth_behind_subject_count", 2)) + 1)

    # S4: Kodak 2383 Pine-Teal Shadow Split & Chroma Concentration
    if s_min["S4_kodak2383_chroma_blend"] < 86.0 or float(tel.get("aroll_shadow_warm_cast_cr_minus_cb", 0.0)) > 4.0:
        render_overrides["kodak_preset_override"] = "emerald_cream"

    # S5: Loudness, Underwater LPF / Vacuum Drop & Foley Restraint
    if (
        s_min["S5_audio_lpf_drop_foley"] < 85.0
        or float(tel.get("discrete_sfx_per40s", 12.0)) > 18.5
        or any("S5_SFX_MACHINE_GUN" in b for b in (plan_res.get("bottlenecks") or []))
    ):
        planner_patch["min_sfx_per_40s"] = 10.0
        planner_patch["max_sfx_per_40s"] = 13.5
        planner_patch["sonic_mutex_ms"] = 240.0
    if float(tel.get("pre_drop_dip_db", -10.0)) > -8.5:
        render_overrides["extra_pre_drop_vacuum_s"] = 0.16

    # S6: Clean Zero-Overlay Breathing Frames
    if s_min["S6_visual_arc_hook_clutter"] < 85.0 or float(tel.get("clean_breathing_frames_pct", 20.0)) < 12.0:
        planner_patch["target_clean_breathing_ratio"] = 0.235

    return planner_patch, render_overrides


# ---------------------------------------------------------------------------
# Unified Top-Level 1-Command Autonomous Orchestrator (`run_autonomous_dviet_director`)
# ---------------------------------------------------------------------------

def run_autonomous_dviet_director(
    input_path: Path | str,
    out_dir: Path | str,
    *,
    broll_dir: Path | str | None = None,
    bgm_path: Path | str | None = None,
    words_json: Path | str | None = None,
    style_preset: str = "dviet_signature",
    color_world: str = "emerald_cream_7707",
    max_train_iters: int = 2,
    gear_name: str = "master",
    export_fcproj: bool = True,
    slug: str | None = None,
    whisper_model: str = "small",
    concurrency: int = 4,
    seed: int = 8001,
    beats_json: Path | str | None = None,
    skip_roughcut: bool = False,
    voice_wav: Path | str | None = None,
    output_mp4: Path | str | None = None,
) -> dict[str, Any]:
    t_pipeline_start = time.perf_counter()
    in_p = Path(input_path).expanduser().resolve()
    out_p = Path(out_dir).expanduser().resolve()
    out_p.mkdir(parents=True, exist_ok=True)
    work_dir = out_p / "work"
    assets_dir = out_p / "assets_v80"
    work_dir.mkdir(parents=True, exist_ok=True)
    assets_dir.mkdir(parents=True, exist_ok=True)

    is_podcast_orbit = str(style_preset or "").strip().lower() == "podcast_amber_orbit"
    eff_color_world = "podcast_amber_orbit" if is_podcast_orbit else color_world
    resolved_slug = slugify_name(slug or in_p.stem)
    gear = _fsc.RenderGear.draft() if str(gear_name).strip().lower() == "draft" else _fsc.RenderGear.master()
    cache_key = f"wall_{resolved_slug}_{gear.name}"

    # ---- STAGE 1: Ingest, Whisper Alignment & Zero-Drift Rough-Cut (or Pre-Cut Direct Ingest) ----
    t_s1 = time.perf_counter()
    ext_brolls = discover_external_broll_clips(Path(broll_dir) if broll_dir else None)
    if skip_roughcut and in_p.is_file():
        roughcut_aroll_mp4 = in_p
        info_in = _arc.probe_media_info(roughcut_aroll_mp4)
        cut_dur_s = float(info_in["duration_s"])
        if voice_wav is not None and Path(voice_wav).expanduser().is_file():
            roughcut_voice_wav = Path(voice_wav).expanduser().resolve()
        else:
            extracted_v = work_dir / "extracted_voice_48k.wav"
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-i", str(roughcut_aroll_mp4), "-vn", "-ac", "2", "-ar", "48000", "-c:a", "pcm_s24le", str(extracted_v)],
                check=True,
                timeout=_RUN_TIMEOUT_S,
            )
            roughcut_voice_wav = extracted_v
        rig_profile = _arc.calibrate_aroll_rig_geometry(roughcut_aroll_mp4)
        words_src = transcribe_raw_video_words_if_needed(
            in_p, work_dir, words_json=Path(words_json) if words_json else None, whisper_model=whisper_model
        )
        parsed_w = _pln._parse_words_tl(words_src)
        words_tl_cut = [[w["word"], w["t0"], w["t1"]] for w in parsed_w]
        broll_clips = ext_brolls
        rc_manifest = {
            "input_mode": "precut_direct",
            "words_tl_cut": words_tl_cut,
            "keep_spans": [{"dst_in_s": 0.0, "dst_out_s": cut_dur_s}],
            "pruned_events": [],
            "zero_drift_verification": {"passed": True, "mode": "precut_direct"},
        }
    else:
        aligned_words_src = transcribe_raw_video_words_if_needed(
            in_p,
            work_dir,
            words_json=Path(words_json) if words_json else None,
            whisper_model=whisper_model,
        )
        roughcut_dir = work_dir / "roughcut"
        rc_manifest = _arc.run_auto_roughcut_vi(
            in_p,
            roughcut_dir,
            words_tl=aligned_words_src,
            fps=60,
            sr=48000,
            render_media=True,
            calibrate_rig=True,
        )
        roughcut_aroll_mp4 = Path(rc_manifest["roughcut_aroll_60fps_mp4"])
        roughcut_voice_wav = Path(rc_manifest["roughcut_voice_48k_wav"])
        rig_profile = rc_manifest["rig_profile"] or _arc.calibrate_aroll_rig_geometry(roughcut_aroll_mp4)
        broll_clips = ext_brolls if ext_brolls else (rc_manifest.get("broll_clips") or [])
        cut_dur_s = float(rc_manifest["time_map"]["total_cut_duration_s"])

    # Verify strict VoiceSyncGuard on cut voice stem
    voice_guard_stats = _fsc.verify_audio_voice_sync_guard(
        roughcut_voice_wav,
        cut_dur_s,
        max_drift_sec=0.5,
        min_speech_density=0.25,
        max_internal_silence_sec=4.5,
    )
    # v10.0.3: the ONE place the word timeline gets its ASR spelling fixes (presets/asr_fixes_vi.json), before the plan, the
    # typography and the aligned words file read it
    fixed_words, asr_applied = _asr.apply_asr_fixes(rc_manifest["words_tl_cut"])
    rc_manifest = {**rc_manifest, "words_tl_cut": fixed_words, "asr_fixes_applied": asr_applied}
    words_aligned_json = write_cut_words_aligned_json(
        rc_manifest["words_tl_cut"], work_dir / "words_tl_cut_aligned.json"
    )
    s1_sec = round(time.perf_counter() - t_s1, 3)

    # ---- STAGE 2: 6-State `@__dviet` or `podcast_amber_orbit` Autonomous Edit Plan ----
    t_s2 = time.perf_counter()
    beats_override_data: list[dict[str, Any]] | None = None
    if beats_json is not None:
        bp_j = Path(beats_json).expanduser().resolve()
        if bp_j.is_file():
            raw_bj = json.loads(bp_j.read_text(encoding="utf-8"))
            beats_override_data = raw_bj.get("beats") if isinstance(raw_bj, dict) else (raw_bj if isinstance(raw_bj, list) else None)

    plan = _pln.plan_dviet_v80_autonomous_edit(
        rc_manifest["words_tl_cut"],
        keep_spans=rc_manifest["keep_spans"],
        rig_profile=rig_profile,
        broll_clips=broll_clips,
        duration_sec=cut_dur_s,
        color_world=eff_color_world,
        style_preset=style_preset,
        seed=seed,
        fps=60,
        beats_override=beats_override_data,
    )
    plan = harmonize_plan_spatial_zones(plan, rig_profile)
    plan_path = out_p / ("director_plan_v81_podcast.json" if is_podcast_orbit else "director_plan_v80.json")
    plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    s2_sec = round(time.perf_counter() - t_s2, 3)

    # Capture hero snapshot (`kt16`) & podcast studio media (`kt17`/`kt19`/`kt21`)
    snapshot_uri = capture_polaroid_hero_snapshot_data_uri(
        roughcut_aroll_mp4, plan, rig_profile, color_world=eff_color_world, cache_key=cache_key
    )
    podcast_media: dict[str, Any] | None = None
    if is_podcast_orbit:
        sp_uri = capture_podcast_speaker_portrait_data_uri(
            roughcut_aroll_mp4, rig_profile, cache_key=cache_key, target_t=min(8.2, max(0.5, cut_dur_s * 0.2))
        )
        podcast_media = _extract_podcast_media_uris(broll_clips, speaker_portrait_uri=sp_uri)

    # ---- STAGES 3, 4, 5 & STAGE 6 CLOSED-LOOP DISCRIMINATOR AUTO-REPAIR ----
    fps_tag = f"{gear.fps}fps"
    master_mp4 = (
        Path(output_mp4).expanduser().resolve()
        if output_mp4 is not None
        else (out_p / (f"{resolved_slug}_Master_{fps_tag}.mp4" if is_podcast_orbit else f"{resolved_slug}_Master_v80_{fps_tag}.mp4"))
    )
    fcproj_out = out_p / f"{resolved_slug}.fcproj"
    contact_sheet_jpg = out_p / f"{resolved_slug}_{'v81' if is_podcast_orbit else 'v80'}_16frames_sheet.jpg"
    training_log_json = out_p / f"{resolved_slug}_discriminator_training_log.json"

    training_iterations: list[dict[str, Any]] = []
    render_overrides: dict[str, Any] = {}
    max_iters_clamped = 0 if is_podcast_orbit else max(0, int(max_train_iters))

    final_blind_eval: dict[str, Any] = {}
    final_plan_eval: dict[str, Any] = {}
    stage_timings: dict[str, float] = {"stage1_roughcut_sec": s1_sec, "stage2_plan_sec": s2_sec}
    last_s5_res: dict[str, Any] = {}
    last_s4_res: dict[str, Any] = {}
    last_overlays: list[dict[str, Any]] = []

    for train_iter in range(max_iters_clamped + 1):
        t_iter = time.perf_counter()

        # Stage 3: Parallel `60fps` `kt01..kt22` & 3D Studio Plates
        t_s3 = time.perf_counter()
        overlay_clips, plate_mov_by_shot = render_stage3_plates_cached(
            plan,
            assets_dir=assets_dir,
            rig_profile=rig_profile,
            broll_clips=broll_clips,
            snapshot_data_uri=snapshot_uri,
            gear=gear,
            concurrency=concurrency,
            alpha_codec="qtrle",
            podcast_media=podcast_media,
        )
        s3_sec = round(time.perf_counter() - t_s3, 3)

        # Stage 4: Self-Contained Studio Audio Mix (-14.0 LUFS)
        t_s4 = time.perf_counter()
        s4_res = render_stage4_master_audio(
            plan,
            roughcut_voice_wav=roughcut_voice_wav,
            assets_dir=assets_dir,
            bgm_path=Path(bgm_path) if bgm_path else None,
            extra_pre_drop_vacuum_s=float(render_overrides.get("extra_pre_drop_vacuum_s", 0.0)),
        )
        s4_sec = round(time.perf_counter() - t_s4, 3)

        # Stage 5: 4-Plane Z-Depth + Kodak 2383 + Light-Wrap Master Render
        t_s5 = time.perf_counter()
        s5_res = render_stage5_segments_and_master(
            plan,
            roughcut_aroll_mp4=roughcut_aroll_mp4,
            audio_master_wav=s4_res["master_wav"],
            overlay_clips=overlay_clips,
            plate_mov_by_shot=plate_mov_by_shot,
            rig_profile=rig_profile,
            assets_dir=assets_dir,
            out_mp4=master_mp4,
            gear=gear,
            cache_key=cache_key,
            kodak_preset_override=render_overrides.get("kodak_preset_override"),
        )
        s5_sec = round(time.perf_counter() - t_s5, 3)

        last_s4_res = s4_res
        last_s5_res = s5_res
        last_overlays = overlay_clips

        # Stage 6: Evaluate BOTH Blind Mode and Plan+Words Mode!
        t_s6 = time.perf_counter()
        plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
        blind_eval = _dsc.evaluate_dviet_parity(master_mp4, source_mode="studio_master")
        plan_eval = _dsc.evaluate_dviet_parity(
            master_mp4,
            plan_path=plan_path,
            words_path=words_aligned_json,
            source_mode="studio_master",
        )
        s6_sec = round(time.perf_counter() - t_s6, 3)

        final_blind_eval = blind_eval
        final_plan_eval = plan_eval
        if train_iter == 0:
            stage_timings["stage3_plates_sec"] = s3_sec
            stage_timings["stage4_audio_sec"] = s4_sec
            stage_timings["stage5_compositor_sec"] = s5_sec
            stage_timings["stage6_discriminator_sec"] = s6_sec

        min_comp = min(float(blind_eval["composite_score"]), float(plan_eval["composite_score"]))
        min_sub = min(
            min(float(v) for v in blind_eval["sub_scores"].values()),
            min(float(v) for v in plan_eval["sub_scores"].values()),
        )
        strict_v80_pass = (min_comp >= 88.0) and (min_sub >= 80.0)

        iter_record: dict[str, Any] = {
            "iteration": train_iter,
            "strict_v80_pass": strict_v80_pass,
            "blind_composite_score": blind_eval["composite_score"],
            "plan_aware_composite_score": plan_eval["composite_score"],
            "blind_sub_scores": blind_eval["sub_scores"],
            "plan_aware_sub_scores": plan_eval["sub_scores"],
            "bottlenecks": sorted(set((blind_eval.get("bottlenecks") or []) + (plan_eval.get("bottlenecks") or []))),
            "telemetry": plan_eval["telemetry"],
            "iter_wall_sec": round(time.perf_counter() - t_iter, 3),
        }

        if strict_v80_pass or train_iter >= max_iters_clamped:
            training_iterations.append(iter_record)
            break

        planner_patch, new_overrides = _derive_closed_loop_repair_directives(blind_eval, plan_eval, plan)
        render_overrides.update(new_overrides)
        plan = _pln.apply_discriminator_auto_repair(plan, planner_patch)
        plan = harmonize_plan_spatial_zones(
            plan, rig_profile, chest_bias=float(render_overrides.get("chest_bias", 0.0))
        )
        iter_record["applied_planner_patch"] = planner_patch
        iter_record["applied_render_overrides"] = dict(render_overrides)
        training_iterations.append(iter_record)

    # Export portable `.fcproj` & 16-frame contact sheet
    if export_fcproj:
        export_portable_v80_fcproj(
            fcproj_out,
            slug=resolved_slug,
            plan=plan,
            plate_segs=last_s5_res["plate_segs"],
            overlay_clips=last_overlays,
            fg_matte_clips=last_s5_res["fg_matte_clips"],
            screen_vfx_clips=last_s5_res["screen_vfx_clips"],
            audio_stems_dir=last_s4_res["stems_dir"],
            audio_master_wav=last_s4_res["master_wav"],
            gear=gear,
        )

    render_16frame_contact_sheet(
        master_mp4,
        plan,
        contact_sheet_jpg,
        title_banner=(
            f"{resolved_slug} · v8.0 Autonomous @__dviet · "
            f"Blind={final_blind_eval['composite_score']:.2f} | Plan={final_plan_eval['composite_score']:.2f}"
        ),
    )

    total_wall_sec = round(time.perf_counter() - t_pipeline_start, 3)
    winning_priors_path = policy_priors_cache_path()
    min_final_comp = min(float(final_blind_eval["composite_score"]), float(final_plan_eval["composite_score"]))
    if min_final_comp >= 88.0:
        winning_priors_path.parent.mkdir(parents=True, exist_ok=True)
        prior_entry = {
            "timestamp_epoch": round(time.time(), 3),
            "version": VERSION,
            "slug": resolved_slug,
            "gear": gear.name,
            "color_world": plan.get("color_world"),
            "style_preset": plan.get("style_preset"),
            "blind_composite_score": final_blind_eval["composite_score"],
            "plan_aware_composite_score": final_plan_eval["composite_score"],
            "sub_scores": final_plan_eval["sub_scores"],
            "plan_metrics": plan.get("metrics"),
        }
        with winning_priors_path.open("a", encoding="utf-8") as pf:
            pf.write(json.dumps(prior_entry, ensure_ascii=False) + "\n")

    training_summary = {
        "schema_version": VERSION,
        "slug": resolved_slug,
        "gear": gear.name,
        "input_mode": rc_manifest["input_mode"],
        "raw_duration_sec": round(float(_arc.probe_media_info(in_p)["duration_s"]), 4) if in_p.is_file() and in_p.suffix.lower() in VIDEO_EXTS else cut_dur_s,
        "cut_duration_sec": round(cut_dur_s, 4),
        "pruned_events_count": len(rc_manifest.get("pruned_events") or []),
        "zero_drift_sync": rc_manifest.get("zero_drift_verification"),
        "voice_sync_guard": voice_guard_stats,
        "audio_mix_telemetry": {
            "integrated_lufs": last_s4_res["mix_report"]["integrated_lufs"],
            "lra_lu": last_s4_res["mix_report"]["lra_lu"],
            "true_peak_dbtp": last_s4_res["mix_report"]["true_peak_4x_dbtp"],
            "sfx_placed_count": last_s4_res["mix_report"]["sfx_placed_count"],
            "voice_sync_r": last_s4_res["mix_report"]["voice_sync"]["pearson_r"],
        },
        "master_mp4": str(master_mp4),
        "out_dir": str(out_p),
        "audio_master_wav": str(last_s4_res["master_wav"]),
        "aroll_mp4": str(roughcut_aroll_mp4),
        "input_mp4": str(in_p) if in_p.is_file() else None,
        "canvas": {"width": gear.width, "height": gear.height, "fps": gear.fps},
        "fcproj_path": str(fcproj_out) if export_fcproj else None,
        "director_plan_json": str(plan_path),
        "contact_sheet_16frames_jpg": str(contact_sheet_jpg),
        "policy_priors_jsonl": str(winning_priors_path),
        "final_blind_eval": final_blind_eval,
        "final_plan_aware_eval": final_plan_eval,
        "iterations": training_iterations,
        "stage_timings_sec": stage_timings,
        "total_wall_sec": total_wall_sec,
    }
    training_log_json.write_text(json.dumps(training_summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return training_summary


# ---------------------------------------------------------------------------
# Self-Test & CLI Entrypoint
# ---------------------------------------------------------------------------

def _run_self_test() -> int:
    print(f"[SELF-TEST] auto_dviet_director v{VERSION} starting...")
    with tempfile.TemporaryDirectory(prefix="auto_dviet_v80_selftest_") as td:
        td_p = Path(td)
        synth_mp4 = td_p / "raw_synth_take.mp4"
        speech_wins = [
            (0.15, 2.25, 190.0),
            (2.80, 5.10, 205.0),
            (6.10, 8.60, 180.0),
            (9.10, 11.70, 215.0),
            (12.20, 14.70, 195.0),
        ]
        _arc._make_synthetic_raw_talking_video(synth_mp4, duration_s=15.0, speech_windows=speech_wins, daylight_wall=False)
        words_json = td_p / "synth_words.json"
        synth_words = _pln._build_synthetic_40s_words_tl()[:28]
        # Scale synthetic timestamps into 0.15..14.6s
        scaled_words = [[w[0], round(float(w[1]) * 0.36, 4), round(float(w[2]) * 0.36, 4)] for w in synth_words]
        words_json.write_text(json.dumps(scaled_words, ensure_ascii=False), encoding="utf-8")

        res = run_autonomous_dviet_director(
            synth_mp4,
            td_p / "out_v80",
            words_json=words_json,
            gear_name="draft",
            max_train_iters=1,
            export_fcproj=True,
            slug="SelfTest_V80",
        )
        assert Path(res["master_mp4"]).is_file(), "Missing master MP4"
        assert Path(res["fcproj_path"]).is_file(), "Missing portable .fcproj"
        assert Path(res["contact_sheet_16frames_jpg"]).is_file(), "Missing 16-frame contact sheet"
        fc_txt = Path(res["fcproj_path"]).read_text(encoding="utf-8")
        assert str(td_p) not in fc_txt, "Expected strictly relative paths inside .fcproj!"
        print(
            f"[ALL PASS] auto_dviet_director self-test: blind={res['final_blind_eval']['composite_score']}, "
            f"plan={res['final_plan_aware_eval']['composite_score']}, wall={res['total_wall_sec']}s"
        )
    return 0


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Pro FilmCraft Director v10.0.0 — 1-Command Autonomous @__dviet & Podcast Amber Orbit Video Editor"
    )
    parser.add_argument("--input", type=Path, help="Input raw video (.mp4/.mov), multi-clip directory, or .fcproj seed")
    parser.add_argument("--out-dir", type=Path, help="Output directory for Master MP4, .fcproj, plan, and discriminator logs")
    parser.add_argument("--broll-dir", type=Path, default=None, help="Optional directory of B-Roll video clips")
    parser.add_argument("--bgm", type=Path, default=None, help="Optional BGM audio track (synthesizes procedural groove if omitted)")
    parser.add_argument("--words-json", type=Path, default=None, help="Optional cached words_tl / transcript JSON (runs faster-whisper if omitted)")
    parser.add_argument(
        "--style",
        default="dviet_signature",
        choices=("dviet_signature", "podcast_amber_orbit"),
        help="Directorial style preset: dviet_signature (default) or podcast_amber_orbit (v8.1)",
    )
    parser.add_argument(
        "--color-world",
        default="emerald_cream_7707",
        choices=tuple(_pln.COLOR_WORLDS_V80.keys()),
        help="Chromatic world preset (default: emerald_cream_7707; auto-switches to podcast_amber_orbit when --style podcast_amber_orbit)",
    )
    parser.add_argument("--max-train-iters", type=int, default=2, help="Max Stage-6 closed-loop discriminator repair iterations (default: 2)")
    parser.add_argument("--gear", choices=("master", "draft"), default="master", help="Render gear: master (1080x1920@60fps) or draft (540x960@30fps)")
    parser.add_argument("--export-fcproj", dest="export_fcproj", action="store_true", default=True, help="Export portable FilmCraft .fcproj alongside Master MP4 (default: enabled)")
    parser.add_argument("--no-export-fcproj", dest="export_fcproj", action="store_false", help="Disable .fcproj export")
    parser.add_argument("--slug", default=None, help="Optional project slug prefix for output filenames")
    parser.add_argument("--output-mp4", type=Path, default=None, help="Optional explicit output Master MP4 path")
    parser.add_argument("--beats-json", type=Path, default=None, help="Optional structured beat-sheet JSON for bespoke podcast_amber_orbit copy")
    parser.add_argument("--skip-roughcut", action="store_true", help="Use --input directly as pre-cut zero-drift A-roll without re-running rough-cut")
    parser.add_argument("--voice-wav", type=Path, default=None, help="Optional synced 48kHz voice WAV paired with --skip-roughcut")
    parser.add_argument("--whisper-model", default="small", help="Faster-Whisper model name when --words-json is omitted (default: small)")
    parser.add_argument("--concurrency", type=int, default=4, help="Parallel Chrome Headless CDP tab concurrency (1..4, default: 4)")
    parser.add_argument("--seed", type=int, default=8001, help="Deterministic choreography seed (default: 8001)")
    parser.add_argument("--self-test", action="store_true", help="Run synthetic 6-stage autonomous self-test")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.self_test:
        return _run_self_test()

    if args.input is None or args.out_dir is None:
        parser.error("--input and --out-dir are required unless --self-test is passed.")

    summary = run_autonomous_dviet_director(
        args.input,
        args.out_dir,
        broll_dir=args.broll_dir,
        bgm_path=args.bgm,
        words_json=args.words_json,
        style_preset=args.style,
        color_world=args.color_world,
        max_train_iters=args.max_train_iters,
        gear_name=args.gear,
        export_fcproj=args.export_fcproj,
        slug=args.slug,
        whisper_model=args.whisper_model,
        concurrency=args.concurrency,
        seed=args.seed,
        beats_json=args.beats_json,
        skip_roughcut=args.skip_roughcut,
        voice_wav=args.voice_wav,
        output_mp4=args.output_mp4,
    )
    # v10.0.2 M4: a master is deliverable only when master_gate --track A accepts it (provenance written first)
    import master_gate  # noqa: PLC0415
    import rules_ledger  # noqa: PLC0415

    master = Path(summary["master_mp4"])
    cv = summary["canvas"]
    gate_doc, gate_rc = master_gate.finalize_track_a(
        master, Path(summary["out_dir"]), tool="auto_dviet_director.py", spec=Path(summary["director_plan_json"]),
        mix_wav=Path(summary["audio_master_wav"]), aroll=Path(summary["aroll_mp4"]),
        input_path=Path(summary["input_mp4"]) if summary.get("input_mp4") else None, gear=args.gear, width=cv["width"],
        height=cv["height"], fps=cv["fps"], waivers=rules_ledger.collect_waivers("auto_dviet_director.py", args),
        fcproj=summary.get("fcproj_path"))
    print(f"[auto_dviet_director] master_gate --track A: {gate_doc['verdict']} (exit {gate_rc})"
          + ("" if gate_rc == 0 else ": the master is NOT deliverable"), file=sys.stderr)
    print(
        json.dumps(
            {
                "ok": gate_rc == 0,
                "master_gate": {"verdict": gate_doc["verdict"], "exit": gate_rc},
                "slug": summary["slug"],
                "master_mp4": summary["master_mp4"],
                "fcproj_path": summary["fcproj_path"],
                "blind_composite_score": summary["final_blind_eval"]["composite_score"],
                "plan_aware_composite_score": summary["final_plan_aware_eval"]["composite_score"],
                "blind_sub_scores": summary["final_blind_eval"]["sub_scores"],
                "plan_aware_sub_scores": summary["final_plan_aware_eval"]["sub_scores"],
                "total_wall_sec": summary["total_wall_sec"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return gate_rc


if __name__ == "__main__":
    raise SystemExit(main())
