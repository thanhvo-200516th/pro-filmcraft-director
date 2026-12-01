#!/usr/bin/env python3
"""
Pro FilmCraft Director v9.5 — Universal Reference-Conditioned Style-Match Critic (`0–100`)
===========================================================================================
Evaluates ANY rendered video against ANY distilled Style DNA Cartridge (`styles/*.dna.json`)
plus an optional Industry Pack (`packs/industries/*.pack.json`) using the fast C/AVX2 SIMD
10fps 360x640 + 48kHz PCM DSP signal extractor (~3–5s per 45s video).

Key Architectural Upgrades over `v8.0` (`dviet_style_discriminator.py`) & `v9.0`:
  1. All 6 axes (`S1..S6`) are 100% dynamically parameterized from `style_dna_path` — never
     hardcoded to `@__dviet` priors (preserving all v9.0 benchmarks & CRI-100 / Cold-Food vetoes).
  2. `lpf_drop_required` is ONLY enforced when `dna.audio_master.lpf_drop_required == True`.
  3. Framing vetoes (`webcam_box_on_white`, `corner_pip`, `neon_body_stroke`,
     `face_core_overlap`, `hair_crown_guillotine`) are ONLY penalized when present in
     `dna.typography_zdepth.hard_vetoes`.
  4. `S4_color_grade` scores directly against `dna.color_grade` (Kodak 2383 Pine-Teal,
     Podcast Warm Amber, Luxury 3D Neutral Architectural, F&B Warm Appetizing, or Clinical
     CRI-100 D65) and enforces `HARD VETO` caps on `cold_tint_food_veto` and
     `cri_d65_strict_lock` violations (from either Style DNA or Industry Pack).
  5. `auto_repair_patch` is targeted strictly to `style_dna` + `industry_pack` (never
     pulling Podcast, Real Estate, F&B, or Skincare back toward `@__dviet`).
  6. v9.5 Non-Breaking `v95_continuity_audit` block verifying `voice_retention_ratio` (`>= 0.99`),
     `full_sentence_coverage_ratio` (`>= 0.98`), `visual_companion_coverage_ratio` (`>= 0.95`),
     `subject_tracking_active`, and `sfx_tail_hygiene_ok`.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from scipy import signal
from scipy.ndimage import percentile_filter

SKILL_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = SKILL_ROOT / "scripts"
TOOLS_DIR = SCRIPTS_DIR / "tools"

for _p in (str(SCRIPTS_DIR), str(TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from dviet_style_discriminator import (  # noqa: E402
    _clamp,
    _decode_video_and_audio_fast,
    _detect_faces_on_anchors,
    _fast_true_peak_4x_dbtp,
    _trapz_score,
)
from studio_audio_sfx_engine import (  # noqa: E402
    detect_bgm_beats_and_downbeats,
    measure_lufs_and_lra_bs1770,
)

DEFAULT_WEIGHTS_V90: dict[str, float] = {
    "S1_pacing_camera": 0.18,
    "S2_kinetic_typography": 0.22,
    "S3_zdepth_framing": 0.20,
    "S4_color_grade": 0.14,
    "S5_audio_master": 0.16,
    "S6_visual_arc_clutter": 0.10,
}

_DANGLING_HEAD_VI = frozenset(
    {
        "tại", "là", "để", "của", "với", "nhưng", "và", "hay", "hoặc", "thì", "mà",
        "bị", "được", "trong", "trên", "dưới", "phía", "một", "các", "những", "rất",
        "cái", "ở", "vào", "từ", "về", "do", "bởi", "theo", "khi", "nếu", "vì",
        "nên", "rằng", "như", "đang", "đã", "sẽ", "vẫn", "vừa", "nhất", "thành", "bên",
    }
)
_DANGLING_TAIL_VI = frozenset(
    {
        "tại", "là", "để", "của", "với", "nhưng", "và", "hay", "hoặc", "thì", "mà",
        "bị", "được", "trong", "trên", "dưới", "phía", "một", "các", "những", "rất",
        "cái", "ở", "vào", "từ", "về", "do", "bởi", "theo", "khi", "nếu", "vì",
        "nên", "rằng", "như", "đang", "đã", "sẽ", "vẫn", "vừa", "nhé", "nha", "nhá",
        "ạ", "thứ", "trông", "mắc",
    }
)
_NUM_VI = frozenset(
    {
        "1", "2", "3", "4", "5", "6", "7", "8", "9", "10",
        "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín", "mười",
    }
)


def _bgr_to_hex(bgr: np.ndarray | tuple[float, float, float]) -> str:
    b, g, r = [int(max(0, min(255, round(float(c))))) for c in bgr]
    return f"#{r:02X}{g:02X}{b:02X}"


def _is_dangling_headline_vi(txt: str) -> bool:
    toks = [w.strip(" ,.;:!?\"'()[]{}«»“”‘’…—–-").lower() for w in str(txt or "").split()]
    toks = [w for w in toks if w]
    if not toks:
        return False
    if toks[0] in _DANGLING_HEAD_VI or toks[-1] in _DANGLING_TAIL_VI:
        return True
    if toks[-1] == "bước" and (len(toks) == 1 or toks[-2] not in _NUM_VI):
        return True
    return False


# ==============================================================================
# 1. UNIFIED SIMD VIDEO + 48kHz PCM SIGNAL EXTRACTOR (SHARED WITH DISTILLER)
# ==============================================================================
def extract_reference_signals(
    video_path: Path | str,
    *,
    sample_fps: float = 10.0,
    include_bpm: bool = False,
) -> dict[str, Any]:
    """Extracts complete pacing, optical-flow, framing, color, typography & 48kHz audio signals."""
    t_start = time.perf_counter()
    vpath = Path(video_path).expanduser().resolve()
    if not vpath.is_file():
        raise FileNotFoundError(f"Video not found: {vpath}")

    decoded = _decode_video_and_audio_fast(vpath, sample_fps=sample_fps)
    frames = decoded["frames_bgr"]
    pcm = decoded["pcm_48k"]
    W, H = int(decoded["tw"]), int(decoded["th"])
    nf = len(frames)
    fps_s = float(decoded["sample_fps"])
    dur_s = max(0.5, float(decoded["duration_s"]))
    is_portrait = decoded["orig_h"] >= decoded["orig_w"]

    if nf < 5:
        raise RuntimeError(f"Insufficient decoded video frames ({nf}) from {vpath}")

    # Single-shot C/AVX2 SIMD color & Laplacian batch transforms
    flat_bgr = frames.reshape(nf * H, W, 3)
    ycrcb_all = cv2.cvtColor(flat_bgr, cv2.COLOR_BGR2YCrCb).reshape(nf, H, W, 3)
    hsv_all = cv2.cvtColor(flat_bgr, cv2.COLOR_BGR2HSV).reshape(nf, H, W, 3)

    Y_all = ycrcb_all[:, :, :, 0]
    grays = Y_all
    Cr_all = ycrcb_all[:, :, :, 1].astype(np.int16) - 128
    Cb_all = ycrcb_all[:, :, :, 2].astype(np.int16) - 128
    H_all = hsv_all[:, :, :, 0]
    S_all = hsv_all[:, :, :, 1]
    V_all = hsv_all[:, :, :, 2]

    lap_all = np.abs(cv2.Laplacian(Y_all.reshape(nf * H, W), cv2.CV_16S, ksize=3)).reshape(nf, H, W)
    lap_all[:, 0, :] = 0
    lap_all[:, -1, :] = 0
    sharp_all = lap_all > 42

    # ------------------------------------------------------------------
    # A. SHOT SEGMENTATION, FLASH BRIDGES & LK OPTICAL FLOW (SPEED + BIAS)
    # ------------------------------------------------------------------
    mad = np.mean(np.abs(Y_all[1:].astype(np.int16) - Y_all[:-1].astype(np.int16)), axis=(1, 2)).astype(np.float64)
    mean_luma_f = np.mean(Y_all, axis=(1, 2)).astype(np.float64)
    p05_f = np.percentile(Y_all, 5, axis=(1, 2)).astype(np.float64)
    p95_f = np.percentile(Y_all, 95, axis=(1, 2)).astype(np.float64)
    dr_f = p95_f - p05_f

    raw_cut_idxs = [0]
    flash_frames_count = int(
        np.sum((mean_luma_f[1:] > 188.0) & ((mean_luma_f[1:] - mean_luma_f[:-1]) > 50.0))
    )
    for i in range(len(mad)):
        if mad[i] > 23.5:
            raw_cut_idxs.append(i + 1)
    if raw_cut_idxs[-1] != nf:
        raw_cut_idxs.append(nf)

    raw_shots = [(raw_cut_idxs[k], raw_cut_idxs[k + 1]) for k in range(len(raw_cut_idxs) - 1)]
    sem_shots: list[tuple[int, int]] = []
    for s0, s1 in raw_shots:
        if (s1 - s0) <= 4 and sem_shots:
            sem_shots[-1] = (sem_shots[-1][0], s1)
        else:
            sem_shots.append((s0, s1))
    if not sem_shots:
        sem_shots = [(0, nf)]

    sem_durs = [max(0.1, (s1 - s0) / fps_s) for s0, s1 in sem_shots]
    semantic_asl_s = float(np.mean(sem_durs))
    semantic_asl_median_s = float(np.median(sem_durs))
    shot_dur_cv = float(np.std(sem_durs) / max(semantic_asl_s, 1e-6)) if len(sem_durs) >= 2 else 0.45
    glide_screen_ratio = sum(d for d in sem_durs if d >= 2.0) / max(sum(sem_durs), 1e-6)
    shot_mean_lumas = [float(np.mean(mean_luma_f[s0:s1])) for s0, s1 in sem_shots]
    inter_shot_luma_span = (
        (max(shot_mean_lumas) - min(shot_mean_lumas))
        if len(shot_mean_lumas) >= 2
        else float(np.max(mean_luma_f) - np.min(mean_luma_f))
    )

    scale_rates_pct_s: list[float] = []
    signed_scale_rates_pct_s: list[float] = []
    scale_jerks: list[float] = []
    hw_lk, hh_lk = W // 2, H // 2
    for s0, s1 in sem_shots:
        if s1 - s0 < 6:
            continue
        shot_rates: list[float] = []
        for i in range(s0, s1 - 2, 2):
            if mad[i] > 20.0 or mad[i + 1] > 20.0:
                continue
            g0 = cv2.resize(grays[i], (hw_lk, hh_lk), interpolation=cv2.INTER_AREA)
            g1 = cv2.resize(grays[i + 2], (hw_lk, hh_lk), interpolation=cv2.INTER_AREA)
            pts0 = cv2.goodFeaturesToTrack(g0, maxCorners=36, qualityLevel=0.05, minDistance=10)
            if pts0 is None or len(pts0) < 8:
                shot_rates.append(0.0)
                continue
            pts1, st_ok, _ = cv2.calcOpticalFlowPyrLK(g0, g1, pts0, None, winSize=(13, 13), maxLevel=2)
            if pts1 is None or st_ok is None:
                shot_rates.append(0.0)
                continue
            good0 = pts0[st_ok.ravel() == 1].reshape(-1, 2)
            good1 = pts1[st_ok.ravel() == 1].reshape(-1, 2)
            if len(good0) < 6:
                shot_rates.append(0.0)
                continue
            r0 = float(np.median(np.linalg.norm(good0 - np.median(good0, axis=0), axis=1)))
            r1 = float(np.median(np.linalg.norm(good1 - np.median(good1, axis=0), axis=1)))
            if r0 > 8.0:
                signed_ds = max(-120.0, min(120.0, ((r1 / r0) - 1.0) * 100.0 * (fps_s * 0.5)))
                signed_scale_rates_pct_s.append(signed_ds)
                shot_rates.append(abs(signed_ds))
            else:
                shot_rates.append(0.0)
        scale_rates_pct_s.extend(shot_rates)
        if len(shot_rates) >= 4:
            scale_jerks.extend(np.abs(np.diff(np.diff(shot_rates))).tolist())

    velvet_drift_ratio = (
        float(np.mean([1.0 if r < 6.5 else 0.0 for r in scale_rates_pct_s]))
        if scale_rates_pct_s
        else 0.88
    )
    p90_jerk = float(np.percentile(scale_jerks, 90)) if scale_jerks else 2.0
    nontrivial_signed = [s for s in signed_scale_rates_pct_s if abs(s) >= 0.8]
    if nontrivial_signed:
        zoom_signed_median = float(np.median(nontrivial_signed))
        zoom_in_share = float(np.mean([1.0 if s > 0.0 else 0.0 for s in nontrivial_signed]))
    else:
        zoom_signed_median = 0.0
        zoom_in_share = 0.5
    if zoom_in_share >= 0.60 and zoom_signed_median > 0.6:
        zoom_direction_bias = "zoom_in"
    elif zoom_in_share <= 0.40 and zoom_signed_median < -0.6:
        zoom_direction_bias = "zoom_out"
    else:
        zoom_direction_bias = "balanced"

    # ------------------------------------------------------------------
    # B. FACE ANCHORS, Z-DEPTH, FRAMING, COLOR & 3-ZONE TYPOGRAPHY
    # ------------------------------------------------------------------
    anchors = sorted({min(nf - 1, (s0 + s1) // 2) for s0, s1 in sem_shots if (s1 - s0) >= 2})[:18]
    anchor_faces = _detect_faces_on_anchors(grays, anchors)
    face_by_frame: list[list[float] | None] = [None] * nf
    for s0, s1 in sem_shots:
        mid = min(nf - 1, (s0 + s1) // 2)
        fb = anchor_faces.get(mid)
        for i in range(s0, s1):
            face_by_frame[i] = fb

    skin_all = (Y_all >= 52) & (Y_all <= 215) & (Cr_all >= 8) & (Cr_all <= 42) & (Cb_all >= -38) & (Cb_all <= -5)
    non_skin_edges_all = sharp_all & (~skin_all)
    edge_density_f = np.mean(non_skin_edges_all, axis=(1, 2))
    clean_breathing_frames = int(np.sum(edge_density_f < 0.022))

    top_kicker_occ_f = np.mean(
        non_skin_edges_all[:, int(0.09 * H) : int(0.18 * H), int(0.25 * W) : int(0.75 * W)],
        axis=(1, 2),
    )
    top_kicker_slot_hits = int(np.sum(top_kicker_occ_f > 0.045))

    fdiffs = np.abs(Y_all[1:].astype(np.int16) - Y_all[:-1].astype(np.int16))
    non_cut_mask = mad < 22.0
    mov_g_all = (fdiffs > 15) & non_skin_edges_all[1:]
    um_arr = np.mean(mov_g_all[:, int(0.06 * H) : int(0.30 * H), :], axis=(1, 2)) * non_cut_mask
    mm_arr = np.mean(mov_g_all[:, int(0.30 * H) : int(0.54 * H), :], axis=(1, 2)) * non_cut_mask
    cm_arr = np.mean(mov_g_all[:, int(0.54 * H) : int(0.84 * H), :], axis=(1, 2)) * non_cut_mask

    upper_glyph_motion = float(np.sum(um_arr))
    mid_glyph_motion = float(np.sum(mm_arr))
    chest_glyph_motion = float(np.sum(cm_arr))
    frame_glyph_onset_series = np.concatenate([[0.0], um_arr + mm_arr + cm_arr])

    upper_edge_f = np.mean(non_skin_edges_all[1:, int(0.08 * H) : int(0.42 * H), :], axis=(1, 2))
    static_flags = non_cut_mask & (upper_edge_f > 0.055) & ((um_arr + mm_arr + cm_arr) < 0.0004)
    static_brick_runs = 0
    cur_run = 0
    for fl in static_flags:
        if fl:
            cur_run += 1
            if cur_run == 28:
                static_brick_runs += 1
        else:
            cur_run = 0

    flat_webcam_card_frames = 0
    corner_pip_frames = 0
    neon_body_stroke_frames = 0
    face_core_overlap_frames = 0
    flat_hair_guillotine_frames = 0
    main_face_frames = 0
    face_centers_scales: list[tuple[float, float, float]] = []

    aroll_shadow_warm_casts: list[float] = []
    all_shadow_warm_casts: list[float] = []
    card_interior_washed_toes: list[float] = []
    skin_hue_angles_deg: list[float] = []
    frame_accent_hist_12 = np.zeros(12, dtype=np.float64)
    multi_hue_clutter_frames = 0

    for i in range(nf):
        Y = Y_all[i]
        Cr = Cr_all[i]
        Cb = Cb_all[i]
        H_ch, S_ch, V_ch = H_all[i], S_all[i], V_all[i]
        skin_m = skin_all[i]
        sharp_edge = sharp_all[i]

        # 1. Flat Dark-Webcam-Box-on-White-Slide Detector
        if is_portrait:
            top_s = Y[int(0.02 * H) : int(0.10 * H), :]
            left_s = Y[int(0.45 * H) : int(0.88 * H), : max(2, int(0.065 * W))]
            right_s = Y[int(0.45 * H) : int(0.88 * H), min(W - 2, int(0.935 * W)) :]
            core_s = Y[int(0.48 * H) : int(0.88 * H), int(0.18 * W) : int(0.82 * W)]
            if (
                float(np.mean(top_s)) > 222.0
                and float(np.mean(left_s)) > 222.0
                and float(np.mean(right_s)) > 222.0
                and float(np.std(left_s)) < 22.0
                and float(np.std(right_s)) < 22.0
                and float(np.mean(core_s)) < 78.0
            ):
                flat_webcam_card_frames += 1
                card_interior_washed_toes.append(float(np.percentile(core_s, 15)))

        # 2. Corner Webcam Squircle PiP Window Detector
        fb = face_by_frame[i]
        is_pip = False
        if fb is not None:
            fx0, fy0, fx1, fy1 = fb
            fw, fh = fx1 - fx0, fy1 - fy0
            fcx, fcy, fwr = (fx0 + fx1) * 0.5 / W, (fy0 + fy1) * 0.5 / H, fw / W
            if is_portrait and fwr < 0.25 and fcy > 0.68 and (fcx > 0.62 or fcx < 0.38):
                is_pip = True

        if not is_pip and is_portrait:
            center_skin = float(np.mean(skin_m[int(0.28 * H) : int(0.68 * H), int(0.28 * W) : int(0.72 * W)]))
            if center_skin < 0.045:
                for cx0, cx1 in ((int(0.62 * W), int(0.97 * W)), (int(0.03 * W), int(0.38 * W))):
                    cy0, cy1 = int(0.69 * H), int(0.97 * H)
                    sk_sh = float(np.mean(skin_m[cy0:cy1, cx0:cx1]))
                    if 0.045 <= sk_sh <= 0.35:
                        sy_p = Y[cy0:cy1, cx0:cx1].astype(np.int16)
                        gx_col = np.mean(np.abs(np.diff(sy_p, axis=1)), axis=0)
                        if len(gx_col) >= 36 and float(np.max(gx_col[:18])) > 10.5 and float(np.max(gx_col[-18:])) > 10.5:
                            is_pip = True
                            break
        if is_pip:
            corner_pip_frames += 1

        # 3. Main Speaker Cranial Core, Hair Crown & 360° Neon Stroke
        if fb is not None and not is_pip:
            fx0, fy0, fx1, fy1 = fb
            fw, fh = max(8.0, fx1 - fx0), max(8.0, fy1 - fy0)
            if (fw / W) >= 0.12:
                main_face_frames += 1
                face_centers_scales.append(((fx0 + fx1) * 0.5 / W, (fy0 + fy1) * 0.5 / H, fw / W))

                icx0, icx1 = max(0, int(fx0 + 0.22 * fw)), min(W, int(fx1 - 0.22 * fw))
                icy0, icy1 = max(0, int(fy0 + 0.25 * fh)), min(H, int(fy1 - 0.20 * fh))
                if icx1 > icx0 + 4 and icy1 > icy0 + 4:
                    core_white = (
                        sharp_edge[icy0:icy1, icx0:icx1]
                        & (Y[icy0:icy1, icx0:icx1] > 228)
                        & (S_ch[icy0:icy1, icx0:icx1] < 35)
                    )
                    if float(np.mean(core_white)) > 0.055:
                        face_core_overlap_frames += 1

                hy0, hy1 = max(1, int(fy0 - 0.48 * fh)), max(3, int(fy0 - 0.04 * fh))
                hx0, hx1 = max(0, int(fx0 + 0.10 * fw)), min(W, int(fx1 - 0.10 * fw))
                if hy1 > hy0 + 4 and hx1 > hx0 + 8:
                    gy_hair = np.mean(np.abs(np.diff(Y[hy0:hy1, hx0:hx1].astype(np.int16), axis=0)), axis=1)
                    if (
                        len(gy_hair) >= 3
                        and float(np.max(gy_hair)) > 36.0
                        and float(np.max(gy_hair)) > 4.2 * (float(np.median(gy_hair)) + 1.0)
                    ):
                        flat_hair_guillotine_frames += 1

                y_cr0, y_cr1 = max(0, int(fy0 - 0.60 * fh)), min(H, int(fy1 + 0.35 * fh))
                x_cr0, x_cr1 = max(0, int(fx0 - 0.55 * fw)), min(W, int(fx1 + 0.55 * fw))
                roi_s = S_ch[y_cr0:y_cr1, x_cr0:x_cr1]
                roi_v = V_ch[y_cr0:y_cr1, x_cr0:x_cr1]
                roi_y = Y[y_cr0:y_cr1, x_cr0:x_cr1]
                if roi_s.size > 80 and float(np.percentile(roi_y, 20)) < 36.0:
                    rh, rw = roi_s.shape
                    roi_h = H_ch[y_cr0:y_cr1, x_cr0:x_cr1]
                    non_skin_hue = (roi_h < 5) | (roi_h > 22)
                    rim_m = ((roi_s >= 92) & (roi_v >= 82) & non_skin_hue) | ((roi_s >= 150) & (roi_v >= 140))
                    l_b = float(np.mean(rim_m[rh // 3 :, : max(1, rw // 4)]))
                    r_b = float(np.mean(rim_m[rh // 3 :, min(rw - 1, 3 * rw // 4) :]))
                    t_b = float(np.mean(rim_m[: max(1, rh // 2), rw // 4 : 3 * rw // 4]))
                    far_l = float(np.mean(V_ch[y_cr0 : y_cr0 + max(2, rh // 3), : max(2, x_cr0)])) if x_cr0 > 6 else 10.0
                    far_r = (
                        float(np.mean(V_ch[y_cr0 : y_cr0 + max(2, rh // 3), min(W - 2, x_cr1) :]))
                        if x_cr1 < W - 6
                        else 10.0
                    )
                    if l_b > 0.032 and r_b > 0.032 and t_b > 0.028 and min(far_l, far_r) < 34.0:
                        neon_body_stroke_frames += 1

        # 4. Shadow Cr-Cb Split & Skin Vectorscope
        if not is_pip and int(np.sum(skin_m)) > int(0.028 * W * H):
            mcr = float(np.median(Cr[skin_m]))
            mcb = float(np.median(Cb[skin_m]))
            ang = math.degrees(math.atan2(mcr, mcb))
            if ang < 0.0:
                ang += 360.0
            skin_hue_angles_deg.append(ang)

            ry0, ry1 = int(0.42 * H), int(0.92 * H)
            rx0, rx1 = int(0.10 * W), int(0.90 * W)
            sub_y = Y[ry0:ry1, rx0:rx1]
            sh_ar = (sub_y >= 14) & (sub_y <= 52) & (~skin_m[ry0:ry1, rx0:rx1])
            if int(np.sum(sh_ar)) > 140:
                aroll_shadow_warm_casts.append(
                    float(np.median(Cr[ry0:ry1, rx0:rx1][sh_ar] - Cb[ry0:ry1, rx0:rx1][sh_ar]))
                )
        elif int(np.sum(skin_m)) > 110:
            sh_g = (Y >= 12) & (Y <= 48)
            if int(np.sum(sh_g)) > 180:
                all_shadow_warm_casts.append(float(np.median(Cr[sh_g] - Cb[sh_g])))

        sat_m = (S_ch >= 72) & (V_ch >= 60) & (~skin_m)
        if int(np.sum(sat_m)) > int(0.008 * W * H):
            h_bins, _ = np.histogram(H_ch[sat_m], bins=12, range=(0, 180))
            frame_accent_hist_12 += h_bins
            if int(np.sum(h_bins > 0.14 * np.sum(h_bins))) >= 4:
                multi_hue_clutter_frames += 1

    # Dominant palette distillation (stride-sampled across frames in ~4ms)
    step_p = max(1, nf // 24)
    sub_bgr = frames[::step_p]
    sub_y = Y_all[::step_p]
    sub_h = H_all[::step_p]
    sub_s = S_all[::step_p]
    sub_v = V_all[::step_p]
    sub_sk = skin_all[::step_p]

    dark_px = sub_bgr[sub_y < 36]
    bg_hex = _bgr_to_hex(np.median(dark_px, axis=0)) if len(dark_px) > 100 else "#0E1014"
    light_px = sub_bgr[sub_y > 210]
    light_hex = _bgr_to_hex(np.median(light_px, axis=0)) if len(light_px) > 100 else "#F4F4F0"

    sat_idx = (sub_s >= 85) & (sub_v >= 72) & (~sub_sk)
    if int(np.sum(sat_idx)) > 80:
        top_bin = int(np.argmax(frame_accent_hist_12))
        h_lo, h_hi = top_bin * 15, (top_bin + 1) * 15
        acc_px = sub_bgr[sat_idx & (sub_h >= h_lo) & (sub_h < h_hi)]
        accent_hex = _bgr_to_hex(np.median(acc_px, axis=0)) if len(acc_px) > 20 else "#F5C451"
        h_bins_copy = frame_accent_hist_12.copy()
        h_bins_copy[top_bin] = 0.0
        sec_bin = int(np.argmax(h_bins_copy))
        sh_lo, sh_hi = sec_bin * 15, (sec_bin + 1) * 15
        sec_px = sub_bgr[sat_idx & (sub_h >= sh_lo) & (sub_h < sh_hi)]
        secondary_hex = _bgr_to_hex(np.median(sec_px, axis=0)) if len(sec_px) > 20 else "#38BDF8"
    else:
        accent_hex = "#F5C451"
        secondary_hex = "#38BDF8"

    # ------------------------------------------------------------------
    # C. 48kHz PCM DSP: LOUDNESS, LRA, VOICE CLARITY, LPF/VACUUM, SFX & BPM
    # ------------------------------------------------------------------
    sr = 48000
    int_lufs, lra_lu = measure_lufs_and_lra_bs1770(pcm, sr=sr)
    tp_dbtp = _fast_true_peak_4x_dbtp(pcm, sr=sr)

    voice_clarity_db = 8.0
    centroid_jump_hz = 0.0
    centroid_jump_ratio = 1.0
    pre_drop_dip_db = 0.0
    discrete_sfx_per40s = 11.5
    syllable_visual_corr = 0.45
    detected_bpm = 120.0

    if len(pcm) >= sr:
        mid_ch = 0.5 * (pcm[:, 0].astype(np.float64) + pcm[:, 1].astype(np.float64))
        side_ch = 0.5 * (pcm[:, 0].astype(np.float64) - pcm[:, 1].astype(np.float64))

        pres = signal.sosfilt(signal.butter(2, [800.0, 4000.0], btype="band", fs=sr, output="sos"), mid_ch)
        mud = signal.sosfilt(signal.butter(2, [120.0, 300.0], btype="band", fs=sr, output="sos"), mid_ch)
        voice_clarity_db = 10.0 * math.log10((float(np.mean(pres ** 2)) + 1e-12) / (float(np.mean(mud ** 2)) + 1e-12))

        hop100 = 4800
        nb100 = len(mid_ch) // hop100
        if nb100 >= 20:
            _, _, zxx = signal.stft(mid_ch, fs=sr, nperseg=4096, noverlap=4096 - hop100)
            mag = np.abs(zxx) + 1e-12
            freqs = np.linspace(0.0, sr * 0.5, mag.shape[0])
            cent = np.sum(mag * freqs[:, None], axis=0) / np.sum(mag, axis=0)
            rms100 = 20.0 * np.log10(
                np.sqrt(np.mean(mid_ch[: nb100 * hop100].reshape(nb100, hop100) ** 2, axis=1) + 1e-18)
            )
            pre_drop_dip_db = float(np.percentile(rms100, 5) - np.percentile(rms100, 65))

            med_r = float(np.median(rms100))
            w_w = min(12, nb100 // 4)
            for ti in range(w_w, min(len(cent), nb100) - w_w):
                if float(np.mean(rms100[ti : ti + w_w])) < med_r - 6.0:
                    continue
                c_pre = float(np.mean(cent[ti - w_w : ti]))
                c_post = float(np.mean(cent[ti : ti + w_w]))
                if c_post - c_pre > centroid_jump_hz:
                    centroid_jump_hz = c_post - c_pre
                    centroid_jump_ratio = c_post / max(c_pre, 120.0)

            m_len = min(len(rms100), len(frame_glyph_onset_series))
            if m_len >= 16:
                aud_on = np.maximum(0.0, np.diff(rms100[:m_len], prepend=rms100[0]))
                vis_on = frame_glyph_onset_series[:m_len]
                k3 = np.array([0.25, 0.5, 0.25])
                aud_s = np.convolve(aud_on, k3, mode="same")
                vis_s = np.convolve(vis_on, k3, mode="same")
                if np.std(vis_s) > 1e-6 and np.std(aud_s) > 1e-6:
                    syllable_visual_corr = float(np.corrcoef(aud_s, vis_s)[0, 1])

        hop25 = 1200
        nb25 = len(side_ch) // hop25
        if nb25 >= 24:
            side_bp = signal.sosfilt(
                signal.butter(3, [450.0, 11000.0], btype="band", fs=sr, output="sos"),
                side_ch[: nb25 * hop25],
            )
            side_db = 20.0 * np.log10(np.sqrt(np.mean(side_bp.reshape(nb25, hop25) ** 2, axis=1) + 1e-18))
            loc_p75 = percentile_filter(side_db, percentile=75, size=min(nb25, 140), mode="nearest")
            prom = side_db - np.maximum(loc_p75, -46.0)
            pks_prom, _ = signal.find_peaks(prom, height=6.2, distance=12)
            discrete_sfx_per40s = len(pks_prom) * (40.0 / dur_s)

        if include_bpm:
            beat_info = detect_bgm_beats_and_downbeats(pcm, sr=sr)
            detected_bpm = float(beat_info.get("bpm") or 120.0)

    # Aggregate 3-zone typography & 4-act visual progression metrics
    tot_gm = upper_glyph_motion + mid_glyph_motion + chest_glyph_motion + 1e-9
    u_sh = upper_glyph_motion / tot_gm
    m_sh = mid_glyph_motion / tot_gm
    c_sh = chest_glyph_motion / tot_gm
    probs_z = np.array([max(u_sh, 1e-6), max(m_sh, 1e-6), max(c_sh, 1e-6)])
    zone_entropy_norm = float(-np.sum(probs_z * np.log(probs_z)) / math.log(3.0))

    med_aroll_shadow_warm = (
        float(np.median(aroll_shadow_warm_casts))
        if aroll_shadow_warm_casts
        else (float(np.median(all_shadow_warm_casts)) if all_shadow_warm_casts else 0.0)
    )
    med_skin_deg = float(np.median(skin_hue_angles_deg)) if skin_hue_angles_deg else 124.0
    med_dr = float(np.median(dr_f))
    med_p05 = float(np.median(p05_f))
    washed_card_toe = float(np.median(card_interior_washed_toes)) if card_interior_washed_toes else 0.0

    tot_acc = float(np.sum(frame_accent_hist_12))
    top2_share = (float(np.sum(np.sort(frame_accent_hist_12)[-2:])) / tot_acc) if tot_acc > 50.0 else 0.78
    multi_hue_frame_pct = 100.0 * multi_hue_clutter_frames / max(nf, 1)

    hook_n = min(nf - 1, max(4, int(round(3.0 * fps_s))))
    hook_0p4_motion = float(np.max(mad[: min(len(mad), 5)])) if len(mad) >= 2 else 10.0
    hook_3s_energy = float(np.mean(mad[:hook_n])) + 120.0 * float(np.mean(frame_glyph_onset_series[:hook_n]))

    q_sz = max(1, nf // 4)
    act_vecs = [
        [
            float(np.mean(mean_luma_f[q * q_sz : min(nf, (q + 1) * q_sz)])),
            float(np.mean(dr_f[q * q_sz : min(nf, (q + 1) * q_sz)])),
        ]
        for q in range(4)
        if min(nf, (q + 1) * q_sz) > q * q_sz
    ]
    act_div = (
        float(np.std(np.asarray(act_vecs)[:, 0]) + 0.5 * np.std(np.asarray(act_vecs)[:, 1]))
        if len(act_vecs) >= 3
        else 16.0
    )
    act_edge_means = [
        float(np.mean(edge_density_f[q * q_sz : min(nf, (q + 1) * q_sz)]))
        for q in range(4)
        if min(nf, (q + 1) * q_sz) > q * q_sz
    ]
    act_onset_means = [
        float(np.mean(frame_glyph_onset_series[q * q_sz : min(nf, (q + 1) * q_sz)]))
        for q in range(4)
        if min(nf, (q + 1) * q_sz) > q * q_sz
    ]
    act_active_quarters = sum(1 for v in act_onset_means if v > 0.002)
    act_visual_layer_div = float(np.std(act_edge_means) * 420.0 + np.std(act_onset_means) * 1400.0)

    tail_0 = max(0, int(round(0.84 * nf)))
    outro_activity = float(np.max(mad[max(0, tail_0 - 1) :])) if tail_0 < len(mad) else 8.0

    return {
        "video_path": str(vpath),
        "video_basename": vpath.name,
        "orig_w": int(decoded["orig_w"]),
        "orig_h": int(decoded["orig_h"]),
        "native_fps": float(decoded["native_fps"]),
        "sample_fps": fps_s,
        "orig_audio_sr": int(decoded["orig_audio_sr"]),
        "duration_s": dur_s,
        "nf": nf,
        "semantic_shots_count": len(sem_shots),
        "semantic_asl_s": semantic_asl_s,
        "semantic_asl_median_s": semantic_asl_median_s,
        "shot_dur_cv": shot_dur_cv,
        "glide_screen_ratio_ge_2s": glide_screen_ratio,
        "cam_velvet_drift_ratio": velvet_drift_ratio,
        "p90_jerk": p90_jerk,
        "zoom_direction_bias": zoom_direction_bias,
        "zoom_signed_median_pct_s": round(zoom_signed_median, 3),
        "zoom_in_share": round(zoom_in_share, 3),
        "face_centers_scales": face_centers_scales,
        "shot_mean_lumas": shot_mean_lumas,
        "typo_zone_shares": [u_sh, m_sh, c_sh],
        "typo_zone_entropy_norm": zone_entropy_norm,
        "top_kicker_slot_ratio": top_kicker_slot_hits / max(nf, 1),
        "static_brick_runs": static_brick_runs,
        "frame_glyph_onset_series": frame_glyph_onset_series,
        "flat_webcam_card_pct": 100.0 * flat_webcam_card_frames / max(nf, 1),
        "corner_pip_pct": 100.0 * corner_pip_frames / max(nf, 1),
        "neon_body_stroke_pct": 100.0 * neon_body_stroke_frames / max(nf, 1),
        "face_overlap_pct": 100.0 * face_core_overlap_frames / max(main_face_frames, 1),
        "hair_guillotine_pct": 100.0 * flat_hair_guillotine_frames / max(main_face_frames, 1),
        "aroll_shadow_warm_cast_cr_minus_cb": med_aroll_shadow_warm,
        "skin_vectorscope_deg": med_skin_deg,
        "luma_dr_p95_p05": med_dr,
        "luma_black_toe_p05": med_p05,
        "mean_luma_overall": float(np.mean(mean_luma_f)),
        "light_frame_ratio": float(np.mean(mean_luma_f > 155.0)),
        "washed_card_toe": washed_card_toe,
        "inter_shot_luma_span": inter_shot_luma_span,
        "color_world_top2_concentration": top2_share,
        "multi_hue_frame_pct": multi_hue_frame_pct,
        "dominant_palette_hex": {
            "bg": bg_hex,
            "accent": accent_hex,
            "secondary": secondary_hex,
            "light_polarity": light_hex,
        },
        "integrated_lufs": float(int_lufs),
        "lra_lu": float(lra_lu),
        "true_peak_4x_dbtp": float(tp_dbtp),
        "voice_clarity_db": float(voice_clarity_db),
        "beat_drop_centroid_jump_hz": float(centroid_jump_hz),
        "beat_drop_centroid_jump_ratio": float(centroid_jump_ratio),
        "pre_drop_dip_db": float(pre_drop_dip_db),
        "discrete_sfx_per40s": float(discrete_sfx_per40s),
        "syllable_visual_corr": float(syllable_visual_corr),
        "detected_bpm": round(detected_bpm, 2),
        "clean_breathing_frames_pct": 100.0 * clean_breathing_frames / max(nf, 1),
        "hook_0p4_motion": hook_0p4_motion,
        "hook_3s_energy": hook_3s_energy,
        "act_div": act_div,
        "act_visual_layer_div": act_visual_layer_div,
        "act_active_quarters": act_active_quarters,
        "flash_frames_count": flash_frames_count,
        "outro_activity": outro_activity,
        "extract_wall_sec": round(time.perf_counter() - t_start, 3),
    }


# ==============================================================================
# 2. INDUSTRY PACK MERGE HELPER (v9.0.0 `packs/industries/*.pack.json`)
# ==============================================================================
def _load_json_safe(path: Path | str | None) -> dict[str, Any]:
    if path is None:
        return {}
    p = Path(path).expanduser()
    if not p.is_file():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _resolve_effective_constraints(
    dna: dict[str, Any],
    industry_pack: dict[str, Any],
) -> dict[str, Any]:
    """Merges Style DNA parameters with optional Industry Pack hard guardrails."""
    color_cfg = dict(dna.get("color_grade") or {})
    audio_cfg = dict(dna.get("audio_master") or {})
    pacing_cfg = dict(dna.get("pacing_camera") or {})
    typo_cfg = dict(dna.get("typography_zdepth") or {})

    cri_lock = bool(color_cfg.get("cri_d65_strict_lock", False))
    food_cold_veto = bool(color_cfg.get("cold_tint_food_veto", False))
    forbidden_claims: list[dict[str, Any]] = []

    if industry_pack:
        ccg = industry_pack.get("color_and_claim_guardrails") or {}
        hvg = ccg.get("hard_veto_guards") or industry_pack.get("hard_veto_guards") or {}
        if ccg.get("cri100_lock") or hvg.get("cri100_tooth_gum_lock") or hvg.get("cri100_d65_lock"):
            cri_lock = True
        if hvg.get("food_cold_tint_veto") or hvg.get("cold_tint_food_veto"):
            food_cold_veto = True
        if hvg.get("warm_lut_veto") or hvg.get("warm_film_burn_veto"):
            band = list(color_cfg.get("shadow_cr_minus_cb_band") or [-5.0, 4.0])
            band[1] = min(float(band[1]), 4.0)
            color_cfg["shadow_cr_minus_cb_band"] = band
        for item in ccg.get("forbidden_claims_regex") or []:
            if isinstance(item, dict) and item.get("pattern"):
                forbidden_claims.append(item)

        aud_pack = industry_pack.get("audio_bgm_mood") or {}
        if "target_lufs" in aud_pack:
            audio_cfg["target_lufs_studio_master"] = float(aud_pack["target_lufs"])
        if "true_peak_max_dbtp" in aud_pack:
            audio_cfg["max_true_peak_dbtp"] = float(aud_pack["true_peak_max_dbtp"])

    color_cfg["cri_d65_strict_lock"] = cri_lock
    color_cfg["cold_tint_food_veto"] = food_cold_veto

    return {
        "color_grade": color_cfg,
        "audio_master": audio_cfg,
        "pacing_camera": pacing_cfg,
        "typography_zdepth": typo_cfg,
        "forbidden_claims_regex": forbidden_claims,
        "industry_pack_id": str(industry_pack.get("pack_id") or industry_pack.get("id") or ""),
    }


# ==============================================================================
# 2B. v9.5 NON-BREAKING CONTINUITY & COMPANION AUDIT
# ==============================================================================
def _norm_vi_tokens(text: str) -> list[str]:
    return [
        tok
        for tok in re.findall(r"[^\W_]+", str(text or "").lower(), flags=re.UNICODE)
        if tok
    ]


def _fcproj_has_animated_position_keyframes(fcproj_data: dict[str, Any]) -> bool:
    """Inspect a FilmCraft v17 `.fcproj` dict for animated `motion.position.keyframes`."""
    if not isinstance(fcproj_data, dict):
        return False
    items = ((fcproj_data.get("project") or {}).get("items") or {})
    if not isinstance(items, dict):
        return False
    for it in items.values():
        if not isinstance(it, dict):
            continue
        seq = (it.get("kind") or {}).get("Sequence")
        if not isinstance(seq, dict):
            continue
        for tr in seq.get("video_tracks") or []:
            for cl in tr.get("items") or []:
                for fx in cl.get("effects") or []:
                    if fx.get("effect") != "motion":
                        continue
                    pos_param = (fx.get("params") or {}).get("position")
                    if isinstance(pos_param, dict):
                        kfs = pos_param.get("keyframes")
                        if isinstance(kfs, list) and len(kfs) >= 2:
                            return True
    return False


def _compute_v95_continuity_audit(
    *,
    plan_data: dict[str, Any],
    words_list: list[dict[str, Any]],
    duration_s: float,
    fcproj_data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Compute non-breaking v9.5 continuity telemetry:
      - `voice_retention_ratio` (target >= 0.99)
      - `full_sentence_coverage_ratio` (target >= 0.98)
      - `visual_companion_coverage_ratio` (target >= 0.95)
      - `subject_tracking_active` (bool)
      - `sfx_tail_hygiene_ok` (bool — no SFX overflows video EOF)
    """
    beats = plan_data.get("beats") if isinstance(plan_data.get("beats"), list) else []
    roughcut = plan_data.get("roughcut_stats") if isinstance(plan_data.get("roughcut_stats"), dict) else {}

    # 1. Voice retention ratio
    voice_retention_ratio: float = 1.0
    if "voice_retention_ratio" in roughcut:
        voice_retention_ratio = float(roughcut["voice_retention_ratio"])
    elif "voice_retention_ratio" in plan_data:
        voice_retention_ratio = float(plan_data["voice_retention_ratio"])
    elif "dropped_word_count" in roughcut and "total_word_count" in roughcut:
        tot_w = max(1, int(roughcut["total_word_count"]))
        dropped_w = max(0, int(roughcut["dropped_word_count"]))
        voice_retention_ratio = max(0.0, min(1.0, (tot_w - dropped_w) / tot_w))
    elif "raw_duration_sec" in roughcut and float(roughcut.get("raw_duration_sec") or 0.0) > 0.0:
        voice_retention_ratio = min(1.0, float(duration_s) / float(roughcut["raw_duration_sec"]))
    voice_retention_ratio = round(max(0.0, min(1.0, voice_retention_ratio)), 4)

    # 2. Full-sentence word coverage ratio
    full_sentence_coverage_ratio: float = 1.0
    ref_tokens: list[str] = []
    if words_list:
        for w in words_list:
            if isinstance(w, dict):
                ref_tokens.extend(_norm_vi_tokens(str(w.get("word") or w.get("text") or "")))
            elif isinstance(w, (list, tuple)) and w:
                ref_tokens.extend(_norm_vi_tokens(str(w[0])))
    elif beats:
        for bt in beats:
            if isinstance(bt, dict):
                if isinstance(bt.get("words"), list) and bt["words"]:
                    for w in bt["words"]:
                        if isinstance(w, dict):
                            ref_tokens.extend(_norm_vi_tokens(str(w.get("word") or w.get("text") or "")))
                else:
                    ref_tokens.extend(_norm_vi_tokens(str(bt.get("spoken_text") or "")))

    rendered_tokens: list[str] = []
    if beats:
        for bt in beats:
            if not isinstance(bt, dict):
                continue
            txt = str(bt.get("full_sentence") or bt.get("display_text") or "").strip()
            if not txt:
                txt = f"{bt.get('headline', '')} {bt.get('subline', '')}".strip()
            rendered_tokens.extend(_norm_vi_tokens(txt))
    elif isinstance(plan_data.get("typography_schedule"), list):
        for tp in plan_data["typography_schedule"]:
            if isinstance(tp, dict):
                for fld in ("full_sentence", "main_text", "accent_text", "hero_text", "lead_text"):
                    rendered_tokens.extend(_norm_vi_tokens(str(tp.get(fld) or "")))

    if ref_tokens and rendered_tokens:
        # Count multiset intersection so repeated words are fairly accounted for
        from collections import Counter

        ref_c = Counter(ref_tokens)
        ren_c = Counter(rendered_tokens)
        # Also credit sanitized beats whose claim rewrite intentionally replaced forbidden tokens
        sanitized_extra = 0
        for bt in beats:
            if isinstance(bt, dict) and (bt.get("claim_audit") or {}).get("flagged"):
                orig_t = _norm_vi_tokens(str((bt.get("claim_audit") or {}).get("original_text") or ""))
                disp_t = _norm_vi_tokens(str(bt.get("full_sentence") or bt.get("display_text") or ""))
                if len(disp_t) >= max(1, int(0.8 * len(orig_t))):
                    sanitized_extra += max(0, len(orig_t) - sum((Counter(orig_t) & Counter(disp_t)).values()))
        matched_count = sum((ref_c & ren_c).values()) + sanitized_extra
        full_sentence_coverage_ratio = round(min(1.0, matched_count / max(1, len(ref_tokens))), 4)
    elif ref_tokens and not rendered_tokens:
        full_sentence_coverage_ratio = 0.0

    # 3. Visual companion coverage ratio (spoken beats pairing typography + 3D icon or B-roll)
    visual_companion_coverage_ratio: float = 1.0
    if beats:
        spoken_beats = [
            bt for bt in beats
            if isinstance(bt, dict) and str(bt.get("spoken_text") or bt.get("display_text") or "").strip()
        ]
        if spoken_beats:
            paired = 0
            for bt in spoken_beats:
                has_typo = bool(
                    bt.get("kinetic_template")
                    or bt.get("full_sentence")
                    or bt.get("display_text")
                    or bt.get("headline")
                )
                vc = bt.get("visual_companion")
                has_comp = bool(
                    (isinstance(vc, dict) and vc.get("kind") and vc.get("kind") != "none")
                    or bt.get("broll_match")
                    or bt.get("icon_3d")
                    or bt.get("lane_d_spec")
                )
                if has_typo and has_comp:
                    paired += 1
            visual_companion_coverage_ratio = round(paired / len(spoken_beats), 4)

    # 4. Subject tracking active check
    subj_meta = plan_data.get("subject_tracking") if isinstance(plan_data.get("subject_tracking"), dict) else {}
    has_track_samples = any(
        isinstance(bt, dict) and isinstance(bt.get("track_samples"), list) and len(bt["track_samples"]) > 0
        for bt in beats
    )
    has_fcproj_kf = _fcproj_has_animated_position_keyframes(fcproj_data) if fcproj_data else False
    subject_tracking_active = bool(
        subj_meta.get("active")
        or plan_data.get("motion_track")
        or has_track_samples
        or has_fcproj_kf
    )

    # 5. SFX tail hygiene check (no placed SFX overflows EOF)
    sfx_tail_hygiene_ok = True
    sfx_overflow_cues: list[dict[str, Any]] = []
    audio_stats = plan_data.get("audio_master_stats") if isinstance(plan_data.get("audio_master_stats"), dict) else {}
    placed_sfx = audio_stats.get("placed_sfx")
    if not isinstance(placed_sfx, list):
        placed_sfx = plan_data.get("sfx_cues") if isinstance(plan_data.get("sfx_cues"), list) else []

    for cue in placed_sfx:
        if not isinstance(cue, dict):
            continue
        t_at = float(cue.get("at", cue.get("cue_t", cue.get("start_s", 0.0))))
        t_end = float(cue.get("end_s", cue.get("tail_end_s", t_at)))
        if t_at > max(0.0, duration_s - 0.045) or t_end > (duration_s + 0.025):
            sfx_tail_hygiene_ok = False
            sfx_overflow_cues.append(
                {
                    "sfx": cue.get("sfx") or cue.get("name") or "unknown",
                    "at": round(t_at, 3),
                    "end_s": round(t_end, 3),
                    "duration_s": round(duration_s, 3),
                }
            )

    checks = {
        "voice_retention_ok": voice_retention_ratio >= 0.99,
        "full_sentence_coverage_ok": full_sentence_coverage_ratio >= 0.98,
        "visual_companion_coverage_ok": visual_companion_coverage_ratio >= 0.95,
        "subject_tracking_active": subject_tracking_active,
        "sfx_tail_hygiene_ok": sfx_tail_hygiene_ok,
    }
    return {
        "voice_retention_ratio": voice_retention_ratio,
        "full_sentence_coverage_ratio": full_sentence_coverage_ratio,
        "visual_companion_coverage_ratio": visual_companion_coverage_ratio,
        "subject_tracking_active": subject_tracking_active,
        "sfx_tail_hygiene_ok": sfx_tail_hygiene_ok,
        "sfx_overflow_cues": sfx_overflow_cues,
        "fcproj_animated_keyframes_detected": has_fcproj_kf,
        "targets": {
            "voice_retention_ratio_min": 0.99,
            "full_sentence_coverage_ratio_min": 0.98,
            "visual_companion_coverage_ratio_min": 0.95,
            "subject_tracking_active": True,
            "sfx_tail_hygiene_ok": True,
        },
        "checks": checks,
        "passed": all(checks.values()),
    }


# ==============================================================================
# 3. UNIVERSAL REFERENCE-CONDITIONED CRITIC (`S1 .. S6`)
# ==============================================================================
def evaluate_style_match(
    video_path: Path | str,
    style_dna_path: Path | str,
    *,
    industry_pack_path: Path | str | None = None,
    plan_path: Path | str | None = None,
    words_path: Path | str | None = None,
    fcproj_path: Path | str | None = None,
    source_mode: str = "studio_master",
) -> dict[str, Any]:
    """Evaluates `video_path` against `style_dna_path` (+ optional `industry_pack_path`) on `0–100`."""
    t0 = time.perf_counter()
    vpath = Path(video_path).expanduser().resolve()
    dna_p = Path(style_dna_path).expanduser().resolve()
    if not dna_p.is_file():
        raise FileNotFoundError(f"Style DNA cartridge not found: {dna_p}")
    dna = json.loads(dna_p.read_text(encoding="utf-8"))
    industry_pack = _load_json_safe(industry_pack_path)
    plan_data = _load_json_safe(plan_path)
    fcproj_data = _load_json_safe(fcproj_path)

    words_list: list[dict[str, Any]] = []
    if words_path is not None and Path(words_path).expanduser().is_file():
        try:
            w_raw = json.loads(Path(words_path).expanduser().read_text(encoding="utf-8"))
            if isinstance(w_raw, list):
                words_list = w_raw
            elif isinstance(w_raw, dict):
                words_list = w_raw.get("words") or w_raw.get("sentence_groups") or []
        except Exception:
            words_list = []

    sig = extract_reference_signals(vpath, sample_fps=10.0, include_bpm=False)
    eff = _resolve_effective_constraints(dna, industry_pack)

    style_id = str(dna.get("style_id") or dna_p.stem)
    pacing_cfg = eff["pacing_camera"]
    color_cfg = eff["color_grade"]
    typo_cfg = eff["typography_zdepth"]
    audio_cfg = eff["audio_master"]

    req_mode = str(source_mode or "studio_master").strip().lower()
    if req_mode == "auto":
        resolved_mode = "reference_social" if int(sig["orig_audio_sr"]) == 44100 else "studio_master"
    elif req_mode in ("studio_master", "reference_social"):
        resolved_mode = req_mode
    else:
        raise ValueError(f"Invalid source_mode {source_mode!r}; expected 'auto', 'studio_master', or 'reference_social'")

    bottlenecks: list[str] = []
    hard_veto_violations: list[str] = []
    repair_patch: dict[str, Any] = {}

    dur_s = float(sig["duration_s"])
    fps_s = float(sig["sample_fps"])
    nf = int(sig["nf"])

    # ------------------------------------------------------------------
    # S1: PACING & CAMERA MOTION (PARAMETERIZED BY `dna.pacing_camera`)
    # ------------------------------------------------------------------
    asl_band = pacing_cfg.get("asl_band_s") or [1.9, 12.8]
    asl_lo, asl_hi = float(asl_band[0]), float(asl_band[1])
    cv_band = pacing_cfg.get("shot_dur_cv_band") or [0.36, 1.55]
    cv_lo, cv_hi = float(cv_band[0]), float(cv_band[1])
    glide_min = float(pacing_cfg.get("glide_ratio_min", 0.68))
    velvet_min = float(pacing_cfg.get("velvet_drift_min", 0.55))
    jerk_max = float(pacing_cfg.get("p90_jerk_max", 18.0))
    allow_cont_spatial = bool(pacing_cfg.get("allow_continuous_spatial_walkthrough", False))

    sem_shots_n = int(sig["semantic_shots_count"])
    sem_asl = float(sig["semantic_asl_s"])
    shot_cv = float(sig["shot_dur_cv"])
    glide_ratio = float(sig["glide_screen_ratio_ge_2s"])
    velvet_ratio = float(sig["cam_velvet_drift_ratio"])
    p90_jerk = float(sig["p90_jerk"])
    is_valid_continuous_spatial = (
        allow_cont_spatial
        and sem_shots_n <= 2
        and velvet_ratio >= max(0.55, velvet_min)
        and int(sig["act_active_quarters"]) >= 3
    )

    if is_valid_continuous_spatial:
        s1_asl = 34.0
        s1_cv = 23.5
    else:
        s1_asl = 35.0 * (
            0.55 * _trapz_score(sem_asl, max(0.35, asl_lo * 0.55), asl_lo, asl_hi, asl_hi * 1.55, min_floor=0.35)
            + 0.45 * _trapz_score(glide_ratio, max(0.05, glide_min * 0.5), glide_min, 1.00, 1.05, min_floor=0.35)
        )
        if sem_shots_n <= 2 and velvet_ratio >= 0.75:
            s1_cv = 23.0
        else:
            s1_cv = 25.0 * _trapz_score(shot_cv, max(0.08, cv_lo * 0.45), cv_lo, cv_hi, cv_hi * 1.55, min_floor=0.25)
            if shot_cv < cv_lo:
                bottlenecks.append(
                    f"S1_PACING_CV_BELOW_STYLE (shot_dur_cv={shot_cv:.2f} < {cv_lo:.2f} for {style_id})"
                )
                repair_patch["pacing_wave_cv_target"] = round(0.5 * (cv_lo + min(cv_hi, 1.1)), 2)

    s1_c2 = 25.0 * (
        0.65 * _trapz_score(velvet_ratio, max(0.15, velvet_min * 0.6), velvet_min, 0.99, 1.02, min_floor=0.40)
        + 0.35 * _trapz_score(p90_jerk, -1.0, 0.0, jerk_max, jerk_max * 2.5, min_floor=0.25)
    )
    fcs = sig["face_centers_scales"]
    if len(fcs) >= 4:
        arr_fcs = np.asarray(fcs, dtype=np.float64)
        frame_var = float(np.std(arr_fcs[:, 0]) + np.std(arr_fcs[:, 2]))
        if is_valid_continuous_spatial:
            s1_var = 14.5
        else:
            s1_var = 15.0 * _trapz_score(frame_var, 0.004, 0.022, 0.28, 0.48, min_floor=0.58)
    else:
        luma_std_shots = float(np.std(sig["shot_mean_lumas"])) if len(sig["shot_mean_lumas"]) >= 2 else 18.0
        s1_var = 15.0 * _trapz_score(luma_std_shots, 3.0, 14.0, 95.0, 140.0, min_floor=0.62)
    S1 = round(_clamp(s1_asl + s1_cv + s1_c2 + s1_var), 2)

    # ------------------------------------------------------------------
    # S2: KINETIC TYPOGRAPHY & ZONE ARCHITECTURE (`dna.typography_zdepth`)
    # ------------------------------------------------------------------
    u_sh, m_sh, c_sh = [float(x) for x in sig["typo_zone_shares"]]
    zone_entropy = float(sig["typo_zone_entropy_norm"])
    chest_mid_share = m_sh + c_sh
    top_kicker_ratio = float(sig["top_kicker_slot_ratio"])
    static_brick_runs = int(sig["static_brick_runs"])

    target_fps = float(pacing_cfg.get("target_fps", 60))
    fps_bonus = 1.0 if float(sig["native_fps"]) >= (target_fps - 2.0) else 0.92
    s2_onset = 35.0 * fps_bonus * max(0.35, 1.0 - 0.18 * static_brick_runs)
    if static_brick_runs > 0:
        bottlenecks.append(f"S2_STATIC_TEXT_BRICKS_DETECTED (runs={static_brick_runs})")
        repair_patch["ban_static_hero_png_stamps"] = True

    upper_max = float(typo_cfg.get("upper_share_max", 0.34))
    chest_mid_min = float(typo_cfg.get("chest_mid_share_min", 0.64))
    entropy_min = float(typo_cfg.get("zone_entropy_min", 0.70))
    kicker_max = float(typo_cfg.get("top_kicker_ratio_max", 0.34))
    zone_targets = typo_cfg.get("zone_shares_target") or {"upper": 0.22, "mid_behind": 0.38, "chest": 0.40}

    s2_zones = 30.0 * (
        0.55 * _trapz_score(chest_mid_share, max(0.20, chest_mid_min - 0.28), chest_mid_min, 0.99, 1.02, min_floor=0.40)
        + 0.45 * _trapz_score(zone_entropy, max(0.25, entropy_min - 0.25), entropy_min, 1.00, 1.02, min_floor=0.50)
    )
    if u_sh > upper_max and c_sh < max(0.22, float(zone_targets.get("chest", 0.35)) - 0.10):
        bottlenecks.append(
            f"S2_ZONE_DRIFT_VS_STYLE (upper={u_sh:.2f} > {upper_max:.2f}, chest={c_sh:.2f}; target={zone_targets} for {style_id})"
        )
        repair_patch["typography_zone_rebalance"] = {
            "style_id": style_id,
            "target_zone_shares": zone_targets,
            "preferred_templates": typo_cfg.get("preferred_templates") or [],
        }

    s2_kicker = 20.0 * _trapz_score(top_kicker_ratio, -0.01, 0.0, kicker_max, min(0.98, kicker_max + 0.34), min_floor=0.35)
    if top_kicker_ratio > kicker_max + 0.02:
        bottlenecks.append(
            f"S2_TOP_SLOT_OCCUPANCY_EXCEEDED (top_slot={top_kicker_ratio:.1%} > {kicker_max:.0%} for {style_id})"
        )
        repair_patch["ban_repetitive_top_kicker_pills"] = True

    onset_series = sig["frame_glyph_onset_series"]
    if words_list:
        vis_pks, _ = signal.find_peaks(onset_series, height=np.percentile(onset_series, 75) + 1e-5, distance=4)
        w_times = [
            float(w_i["start"]) if "start" in w_i else float(w_i.get("tl_start_ms", 0.0)) * 0.001
            for w_i in words_list
            if ("start" in w_i or "tl_start_ms" in w_i)
        ]
        if vis_pks.size > 0 and w_times:
            wt_arr = np.asarray(w_times, dtype=np.float64)
            lags = [float(np.min(np.abs(wt_arr - (pk / fps_s)))) for pk in vis_pks]
            sync_hit_ratio = float(np.mean([1.0 if lg <= 0.22 else 0.0 for lg in lags]))
            s2_sync = 15.0 * _trapz_score(sync_hit_ratio, 0.30, 0.72, 1.0, 1.05, min_floor=0.50)
        else:
            s2_sync = 13.5
    else:
        s2_sync = 15.0 * _trapz_score(float(sig["syllable_visual_corr"]), -0.05, 0.14, 1.0, 1.05, min_floor=0.78)

    dangling_count = 0
    forbidden_claim_hits: list[str] = []
    if plan_data:
        plan_texts: list[str] = []
        for tp_item in plan_data.get("typography_schedule") or []:
            for fld in ("main_text", "accent_text", "hero_text", "lead_text"):
                val = str(tp_item.get(fld) or "").strip()
                if val:
                    plan_texts.append(val)
                    if fld in ("main_text", "accent_text") and _is_dangling_headline_vi(val):
                        dangling_count += 1
        for pl_item in plan_data.get("studio_plates_3d") or []:
            val = str(pl_item.get("headline_text") or "").strip()
            if val:
                plan_texts.append(val)
                if _is_dangling_headline_vi(val):
                    dangling_count += 1
        for claim_rule in eff["forbidden_claims_regex"]:
            pat = str(claim_rule.get("pattern") or "")
            if not pat:
                continue
            try:
                rx = re.compile(pat)
            except re.error:
                continue
            for txt in plan_texts:
                if rx.search(txt):
                    sev = str(claim_rule.get("severity") or "warn")
                    forbidden_claim_hits.append(f"{txt!r} ({claim_rule.get('reason', sev)})")
                    if sev == "hard_veto":
                        hard_veto_violations.append(f"HARD_VETO_INDUSTRY_FORBIDDEN_CLAIM: {txt!r}")

    if dangling_count > 0:
        bottlenecks.append(f"S2_DANGLING_VIETNAMESE_PREPOSITION_HEADLINE (dangling_count={dangling_count})")
        repair_patch["sanitize_dangling_vi_headlines"] = True
    if forbidden_claim_hits:
        bottlenecks.append(f"S2_INDUSTRY_FORBIDDEN_CLAIM ({len(forbidden_claim_hits)} hit(s))")
        repair_patch["rewrite_forbidden_industry_claims"] = forbidden_claim_hits

    S2 = round(_clamp(s2_onset + s2_zones + s2_kicker + s2_sync - 4.5 * dangling_count), 2)

    # ------------------------------------------------------------------
    # S3: Z-DEPTH, HAIR CROWN & STYLE-CONDITIONED HARD VETOES
    # ------------------------------------------------------------------
    hard_vetoes = set(typo_cfg.get("hard_vetoes") or [])
    flat_card_pct = float(sig["flat_webcam_card_pct"])
    corner_pip_pct = float(sig["corner_pip_pct"])
    neon_stroke_pct = float(sig["neon_body_stroke_pct"])
    face_overlap_pct = float(sig["face_overlap_pct"])
    hair_guillotine_pct = float(sig["hair_guillotine_pct"])

    if "face_core_overlap" in hard_vetoes:
        s3_cranial = 25.0 * _trapz_score(face_overlap_pct, -1.0, 0.0, 3.5, 22.0, min_floor=0.20)
        if face_overlap_pct > 5.0:
            bottlenecks.append(f"S3_FACE_CORE_GLYPH_OVERLAP (face_overlap_pct={face_overlap_pct:.1f}%)")
            repair_patch["enforce_cranial_safebox"] = True
    else:
        s3_cranial = 25.0

    if "hair_crown_guillotine" in hard_vetoes:
        s3_hair = 20.0 * _trapz_score(hair_guillotine_pct, -1.0, 0.0, 5.0, 30.0, min_floor=0.30)
        if hair_guillotine_pct > 8.0:
            bottlenecks.append(f"S3_HAIR_CROWN_GUILLOTINE (hair_guillotine_pct={hair_guillotine_pct:.1f}%)")
            repair_patch["preserve_convex_hair_crown"] = True
    else:
        s3_hair = 20.0

    flat_card_pen = 0.0
    if "webcam_box_on_white" in hard_vetoes:
        flat_card_pen = min(18.0, flat_card_pct * 0.82)
        if flat_card_pct > 5.0:
            bottlenecks.append(
                f"S3_FLAT_WEBCAM_BOX_ON_WHITE_SLIDE (flat_card_pct={flat_card_pct:.1f}%; banned by {style_id})"
            )
            repair_patch["replace_flat_studio_cards_with_true_matting"] = {
                "style_id": style_id,
                "ban_render_full_head_studio_card": True,
                "zdepth_mode": typo_cfg.get("zdepth_mode", "behind_subject_matte"),
            }

    pip_pen = 0.0
    if "corner_pip" in hard_vetoes:
        pip_pen = min(15.0, max(0.0, corner_pip_pct - 1.2) * 0.68)
        if corner_pip_pct > 3.0:
            bottlenecks.append(
                f"S3_CORNER_WEBCAM_PIP_WINDOW (corner_pip_pct={corner_pip_pct:.1f}%; banned by {style_id})"
            )
            repair_patch["ban_corner_squircle_pip_windows"] = {
                "style_id": style_id,
                "ban_render_squircle_pip_window": True,
            }

    s3_framing = max(0.0, 30.0 - flat_card_pen - pip_pen)

    neon_pen = 0.0
    if "neon_body_stroke" in hard_vetoes:
        neon_pen = min(13.0, max(0.0, neon_stroke_pct - 0.8) * 3.8)
        if neon_stroke_pct > 1.0:
            bottlenecks.append(
                f"S3_360_NEON_BODY_CONTOUR_STROKE (neon_stroke_pct={neon_stroke_pct:.1f}%; banned by {style_id})"
            )
            repair_patch["ban_360_neon_silhouette_stroke"] = {
                "style_id": style_id,
                "disable_apply_fullwidth_neon_rim_blackout": True,
            }

    zdepth_lack_pen = 5.5 if (
        ("webcam_box_on_white" in hard_vetoes and flat_card_pct > 8.0)
        or ("corner_pip" in hard_vetoes and corner_pip_pct > 8.0)
    ) else 0.0
    s3_zdepth = max(3.0, 25.0 - neon_pen - zdepth_lack_pen)
    S3 = round(_clamp(s3_cranial + s3_hair + s3_framing + s3_zdepth), 2)

    # ------------------------------------------------------------------
    # S4: STYLE-SPECIFIC COLOR GRADE + CRI-100 D65 & FOOD COLD-TINT VETOES
    # ------------------------------------------------------------------
    med_shadow = float(sig["aroll_shadow_warm_cast_cr_minus_cb"])
    med_skin_deg = float(sig["skin_vectorscope_deg"])
    med_dr = float(sig["luma_dr_p95_p05"])
    med_p05 = float(sig["luma_black_toe_p05"])
    washed_card_toe = float(sig["washed_card_toe"])
    top2_share = float(sig["color_world_top2_concentration"])
    multi_hue_pct = float(sig["multi_hue_frame_pct"])
    inter_span = float(sig["inter_shot_luma_span"])

    sh_band = color_cfg.get("shadow_cr_minus_cb_band") or [-7.5, 4.0]
    sh_outer = color_cfg.get("shadow_cr_minus_cb_outer") or [float(sh_band[0]) - 6.5, float(sh_band[1]) + 10.0]
    sk_band = color_cfg.get("skin_hue_deg_band") or [105.0, 136.0]
    dr_band = color_cfg.get("luma_dr_p95_p05_band") or [85.0, 210.0]
    p05_max = float(color_cfg.get("black_toe_p05_max", 14.0))
    top2_min = float(color_cfg.get("top2_hue_concentration_min", 0.54))
    multi_hue_max = float(color_cfg.get("multi_hue_clutter_max_pct", 10.0))
    span_min = float(color_cfg.get("inter_shot_luma_span_min", 40.0))
    polarity_req = bool(color_cfg.get("polarity_flip_required", False))
    cri_d65_lock = bool(color_cfg.get("cri_d65_strict_lock", False))
    cold_food_veto = bool(color_cfg.get("cold_tint_food_veto", False))
    grade_profile = str(color_cfg.get("profile_id") or style_id)

    s4_shadow_skin = 35.0 * (
        0.60 * _trapz_score(
            med_shadow, float(sh_outer[0]), float(sh_band[0]), float(sh_band[1]), float(sh_outer[1]), min_floor=0.20
        )
        + 0.40 * _trapz_score(
            med_skin_deg, float(sk_band[0]) - 7.0, float(sk_band[0]), float(sk_band[1]), float(sk_band[1]) + 8.0, min_floor=0.35
        )
    )

    double_clamp_pen = (
        8.5 if ("webcam_box_on_white" in hard_vetoes and flat_card_pct > 10.0 and washed_card_toe >= 12.0) else 0.0
    )

    # Hard Veto Check A: Food Cold-Tint Veto (`fnb_asmr_macro` or `fnb_culinary.pack.json`)
    s4_veto_cap = 100.0
    if cold_food_veto and med_shadow < -1.5:
        msg = (
            f"HARD_VETO_COLD_TINT_FOOD (shadow_Cr_Cb={med_shadow:+.1f} < -1.5; "
            f"cold blue/cyan cast ruins food appetite under {grade_profile})"
        )
        hard_veto_violations.append(msg)
        bottlenecks.append(msg)
        repair_patch["color_grade_style_fix"] = color_cfg.get("repair_grade_hint") or {
            "profile_id": grade_profile,
            "target_shadow_cr_minus_cb": float(color_cfg.get("shadow_cr_minus_cb_target", 6.0)),
            "remove_cold_blue_cyan_cast": True,
        }
        s4_veto_cap = min(s4_veto_cap, 48.0)

    # Hard Veto Check B: Strict CRI-100 D65 Lock (`skincare_clinical_d65` / `skincare_beauty` / `dental_medical`)
    if cri_d65_lock and (abs(med_shadow) > 4.5 or med_skin_deg < 110.0 or med_skin_deg > 135.0):
        msg = (
            f"HARD_VETO_CRI100_D65_COLOR_LOCK (shadow_Cr_Cb={med_shadow:+.1f}, skin_deg={med_skin_deg:.1f}°; "
            f"strict D65 neutral CRI-100 required by {grade_profile})"
        )
        hard_veto_violations.append(msg)
        bottlenecks.append(msg)
        repair_patch["color_grade_style_fix"] = color_cfg.get("repair_grade_hint") or {
            "profile_id": grade_profile,
            "enforce_cri100_d65_neutral": True,
            "target_shadow_cr_minus_cb": 0.0,
            "skin_vectorscope_lock_deg": 124.0,
        }
        s4_veto_cap = min(s4_veto_cap, 52.0)

    # Soft Style-Specific Color Drift Check (strictly targets THIS style DNA!)
    if not hard_veto_violations and (
        med_shadow < float(sh_band[0]) - 0.5
        or med_shadow > float(sh_band[1]) + 0.5
        or med_skin_deg < float(sk_band[0]) - 1.0
        or med_skin_deg > float(sk_band[1]) + 1.0
        or double_clamp_pen > 0.0
    ):
        bottlenecks.append(
            f"S4_COLOR_GRADE_DRIFT_VS_{style_id.upper()} (shadow_Cr_Cb={med_shadow:+.1f} vs band {sh_band}, "
            f"skin_deg={med_skin_deg:.1f}° vs {sk_band})"
        )
        repair_patch["color_grade_style_fix"] = color_cfg.get("repair_grade_hint") or {
            "style_id": style_id,
            "profile_id": grade_profile,
            "target_shadow_cr_minus_cb": float(color_cfg.get("shadow_cr_minus_cb_target", 0.0)),
            "skin_vectorscope_band_deg": sk_band,
        }

    s4_dr = max(
        4.0,
        25.0 * (
            0.65 * _trapz_score(
                med_dr, max(35.0, float(dr_band[0]) - 30.0), float(dr_band[0]), float(dr_band[1]), float(dr_band[1]) + 40.0, min_floor=0.45
            )
            + 0.35 * _trapz_score(med_p05, -1.0, 0.0, p05_max, p05_max + 16.0, min_floor=0.35)
        )
        - double_clamp_pen,
    )

    s4_chroma = 25.0 * (
        0.65 * _trapz_score(top2_share, max(0.20, top2_min - 0.20), top2_min, 1.00, 1.02, min_floor=0.40)
        + 0.35 * _trapz_score(multi_hue_pct, -1.0, 0.0, multi_hue_max, multi_hue_max + 28.0, min_floor=0.35)
    )
    if top2_share < top2_min - 0.02:
        bottlenecks.append(
            f"S4_CHROMA_COHERENCE_BELOW_STYLE (top2_hue={top2_share:.1%} < {top2_min:.0%} for {style_id})"
        )
        repair_patch["enforce_style_palette_coherence"] = {
            "style_id": style_id,
            "palette_hex": color_cfg.get("palette_hex") or {},
        }

    if polarity_req:
        s4_polarity = 15.0 * _trapz_score(inter_span, max(10.0, span_min * 0.4), span_min, 248.0, 260.0, min_floor=0.50)
    else:
        s4_polarity = 15.0 * _trapz_score(inter_span, -1.0, max(0.0, span_min), 248.0, 260.0, min_floor=0.82)

    S4 = round(min(s4_veto_cap, _clamp(s4_shadow_skin + s4_dr + s4_chroma + s4_polarity)), 2)

    # ------------------------------------------------------------------
    # S5: AUDIO MASTER, STYLE-GATED LPF DROP & FOLEY RESTRAINT
    # ------------------------------------------------------------------
    int_lufs = float(sig["integrated_lufs"])
    lra_lu = float(sig["lra_lu"])
    tp_dbtp = float(sig["true_peak_4x_dbtp"])
    voice_clarity_db = float(sig["voice_clarity_db"])
    centroid_jump_hz = float(sig["beat_drop_centroid_jump_hz"])
    centroid_jump_ratio = float(sig["beat_drop_centroid_jump_ratio"])
    pre_drop_dip_db = float(sig["pre_drop_dip_db"])
    discrete_sfx_per40s = float(sig["discrete_sfx_per40s"])

    target_lufs = float(audio_cfg.get("target_lufs_studio_master", -14.0))
    lufs_tol = float(audio_cfg.get("lufs_tolerance_lu", 0.75))
    max_tp = float(audio_cfg.get("max_true_peak_dbtp", -1.05))
    lra_band = audio_cfg.get("lra_band_lu") or [1.5, 5.8]
    lpf_required = bool(audio_cfg.get("lpf_drop_required", False))
    lpf_jump_min = float(audio_cfg.get("lpf_centroid_jump_min_hz", 950.0))
    lpf_ratio_min = float(audio_cfg.get("lpf_centroid_ratio_min", 1.68))
    dip_max_db = float(audio_cfg.get("pre_drop_dip_max_db", -8.5))
    sfx_band = audio_cfg.get("sfx_density_per40s_band") or [4.0, 20.0]

    if resolved_mode == "studio_master":
        lufs_err = abs(int_lufs - target_lufs)
        s5_loud = 30.0 * (
            0.45 * _trapz_score(lufs_err, -0.1, 0.0, lufs_tol, lufs_tol + 2.5, min_floor=0.25)
            + 0.30 * _trapz_score(tp_dbtp, -18.0, -9.0, max_tp, max_tp + 1.5, min_floor=0.20)
            + 0.25 * _trapz_score(lra_lu, 0.7, float(lra_band[0]), float(lra_band[1]), float(lra_band[1]) + 4.8, min_floor=0.40)
        )
        if lufs_err > lufs_tol + 0.4:
            bottlenecks.append(
                f"S5_LOUDNESS_OFF_TARGET (integrated_lufs={int_lufs:.2f} vs {target_lufs:.1f}±{lufs_tol:.2f} LUFS)"
            )
            repair_patch["audio_loudness_master_target"] = {
                "target_lufs": target_lufs,
                "max_true_peak_dbtp": max_tp,
            }
    else:
        s5_loud = 30.0 * (
            0.55 * _trapz_score(lra_lu, 0.8, 1.4, 4.5, 10.0, min_floor=0.50)
            + 0.45 * _trapz_score(int_lufs, -22.0, -17.5, -8.5, -6.0, min_floor=0.50)
        )

    s5_voice = 25.0 * _trapz_score(voice_clarity_db, -5.5, 0.0, 18.0, 26.0, min_floor=0.45)

    # KEY FIX OVER v8.0: ONLY enforce LPF/Vacuum beat-drop when `dna.audio_master.lpf_drop_required == True`!
    if lpf_required:
        has_lpf_sweep = (centroid_jump_hz >= lpf_jump_min) or (centroid_jump_ratio >= lpf_ratio_min)
        has_vacuum_dip = pre_drop_dip_db <= dip_max_db
        if has_lpf_sweep and has_vacuum_dip:
            s5_drop = 25.0
        elif has_lpf_sweep or has_vacuum_dip:
            s5_drop = 23.0
        else:
            s5_drop = 13.0
            bottlenecks.append(f"S5_MISSING_UNDERWATER_LPF_OR_SILENCE_VACUUM_DROP (required by {style_id})")
            repair_patch["enable_underwater_bark_lpf_and_vacuum"] = {
                "style_id": style_id,
                "f_underwater_hz": 380.0,
                "auto_pre_drop_vacuum_sec": 0.20,
            }
    else:
        # Diegetic / clinical / ASMR styles: reward natural acoustic headroom & dynamic breathing
        s5_drop = 25.0 * _trapz_score(lra_lu, 0.5, 1.2, 7.5, 13.0, min_floor=0.72)

    plan_cues_per40s = 0.0
    if isinstance(plan_data.get("audio_master_stats"), dict) and "sfx_cues_count" in plan_data["audio_master_stats"]:
        plan_cues_per40s = float(plan_data["audio_master_stats"]["sfx_cues_count"]) * (40.0 / dur_s)
    elif isinstance(plan_data.get("sfx_cues"), list):
        plan_cues_per40s = len(plan_data["sfx_cues"]) * (40.0 / dur_s)

    eff_sfx = max(discrete_sfx_per40s, plan_cues_per40s)
    sfx_lo, sfx_hi = float(sfx_band[0]), float(sfx_band[1])
    s5_foley = 20.0 * _trapz_score(eff_sfx, max(0.5, sfx_lo * 0.35), sfx_lo, sfx_hi, sfx_hi + 22.0, min_floor=0.25)
    if eff_sfx > sfx_hi + 2.0:
        bottlenecks.append(
            f"S5_SFX_DENSITY_ABOVE_STYLE (sfx_per40s={eff_sfx:.1f} > {sfx_hi:.1f} ceiling for {style_id})"
        )
        repair_patch["enforce_style_sfx_density"] = {
            "style_id": style_id,
            "target_sfx_per_40s": round(0.5 * (sfx_lo + sfx_hi), 1),
            "sonic_mutex_ms": 200,
        }
    S5 = round(_clamp(s5_loud + s5_voice + s5_drop + s5_foley), 2)

    # ------------------------------------------------------------------
    # S6: 3S HOOK, MULTI-ACT DIVERSITY, CLEAN BREATHING & OUTRO
    # ------------------------------------------------------------------
    s6_hook = 30.0 * (
        0.50 * _trapz_score(float(sig["hook_0p4_motion"]), 0.8, 3.0, 120.0, 200.0, min_floor=0.48)
        + 0.50 * _trapz_score(float(sig["hook_3s_energy"]), 1.5, 4.2, 95.0, 180.0, min_floor=0.52)
    )

    eff_act_div = (
        max(float(sig["act_div"]), float(sig["act_visual_layer_div"]))
        if allow_cont_spatial
        else float(sig["act_div"])
    )
    s6_acts = 25.0 * _trapz_score(eff_act_div, 2.2, 8.0, 90.0, 140.0, min_floor=0.58)

    breath_min = float(typo_cfg.get("clean_breathing_min_pct", 11.0))
    breath_max = float(typo_cfg.get("clean_breathing_max_pct", 65.0))
    clean_breath_pct = float(sig["clean_breathing_frames_pct"])
    s6_breath = 25.0 * _trapz_score(
        clean_breath_pct, max(0.0, breath_min * 0.2), breath_min, breath_max, min(99.0, breath_max + 25.0), min_floor=0.35
    )
    if clean_breath_pct < max(0.5, breath_min - 1.0):
        bottlenecks.append(
            f"S6_WALL_TO_WALL_GRAPHIC_CLUTTER (clean_breathing={clean_breath_pct:.1f}% < {breath_min:.1f}% for {style_id})"
        )
        repair_patch["min_clean_breathing_frames_pct"] = round(breath_min + 3.0, 1)

    outro_flash_exp = bool(typo_cfg.get("outro_flash_expected", True))
    if not outro_flash_exp:
        s6_outro = 20.0 * (1.0 if float(sig["outro_activity"]) > 4.0 or int(sig["flash_frames_count"]) > 0 else 0.88)
    else:
        s6_outro = 20.0 * (1.0 if int(sig["flash_frames_count"]) > 0 or float(sig["outro_activity"]) > 14.0 else 0.78)
    S6 = round(_clamp(s6_hook + s6_acts + s6_breath + s6_outro), 2)

    # ------------------------------------------------------------------
    # COMPOSITE SCORE & PASS GATES (`dna.critic_weights` + `dna.pass_gates`)
    # ------------------------------------------------------------------
    sub_scores = {
        "S1_pacing_camera": S1,
        "S2_kinetic_typography": S2,
        "S3_zdepth_framing": S3,
        "S4_color_grade": S4,
        "S5_audio_master": S5,
        "S6_visual_arc_clutter": S6,
    }
    raw_weights = dict(dna.get("critic_weights") or DEFAULT_WEIGHTS_V90)
    w_sum = sum(float(raw_weights.get(k, DEFAULT_WEIGHTS_V90[k])) for k in sub_scores)
    norm_weights = {
        k: round(float(raw_weights.get(k, DEFAULT_WEIGHTS_V90[k])) / max(w_sum, 1e-9), 4)
        for k in sub_scores
    }
    composite = sum(sub_scores[k] * norm_weights[k] for k in sub_scores)

    gates = dna.get("pass_gates") or {}
    comp_min = float(gates.get("composite_min", 86.0))
    sub_min = float(gates.get("subscore_min", 72.0))
    passed = bool(
        composite >= comp_min
        and min(sub_scores.values()) >= sub_min
        and len(hard_veto_violations) == 0
    )

    v95_continuity_audit = _compute_v95_continuity_audit(
        plan_data=plan_data,
        words_list=words_list,
        duration_s=dur_s,
        fcproj_data=fcproj_data,
    )

    wall_s = time.perf_counter() - t0
    return {
        "schema_version": "9.0.0",
        "engine_version": "9.5.0",
        "style_id": style_id,
        "style_display_name": str(dna.get("display_name") or style_id),
        "industry_pack_id": eff["industry_pack_id"] or None,
        "video_basename": vpath.name,
        "source_mode_resolved": resolved_mode,
        "composite_score": round(composite, 2),
        "passed": passed,
        "pass_gates": {
            "composite_min": comp_min,
            "subscore_min": sub_min,
            "zero_hard_veto_failures": True,
        },
        "sub_scores": sub_scores,
        "weights": norm_weights,
        "hard_veto_violations": hard_veto_violations,
        "v95_continuity_audit": v95_continuity_audit,
        "telemetry": {
            "resolution": f"{sig['orig_w']}x{sig['orig_h']}",
            "native_fps": sig["native_fps"],
            "duration_s": round(dur_s, 4),
            "semantic_shots_count": sem_shots_n,
            "semantic_asl_s": round(sem_asl, 3),
            "semantic_asl_median_s": round(float(sig["semantic_asl_median_s"]), 3),
            "shot_dur_cv": round(shot_cv, 3),
            "glide_screen_ratio_ge_2s": round(glide_ratio, 4),
            "cam_velvet_drift_ratio": round(velvet_ratio, 4),
            "zoom_direction_bias": sig["zoom_direction_bias"],
            "typo_zone_shares_upper_mid_chest": [round(u_sh, 3), round(m_sh, 3), round(c_sh, 3)],
            "typo_zone_entropy_norm": round(zone_entropy, 3),
            "top_kicker_slot_ratio": round(top_kicker_ratio, 3),
            "dangling_stopword_headline_count": int(dangling_count),
            "flat_webcam_card_pct": round(flat_card_pct, 2),
            "corner_pip_pct": round(corner_pip_pct, 2),
            "neon_body_stroke_pct": round(neon_stroke_pct, 2),
            "aroll_shadow_warm_cast_cr_minus_cb": round(med_shadow, 2),
            "skin_vectorscope_deg": round(med_skin_deg, 2),
            "luma_dr_p95_p05": round(med_dr, 2),
            "luma_black_toe_p05": round(med_p05, 2),
            "inter_shot_luma_span": round(inter_span, 2),
            "color_world_top2_concentration": round(top2_share, 3),
            "integrated_lufs": round(int_lufs, 2),
            "lra_lu": round(lra_lu, 2),
            "true_peak_4x_dbtp": round(tp_dbtp, 2),
            "voice_clarity_db": round(voice_clarity_db, 2),
            "beat_drop_centroid_jump_hz": round(centroid_jump_hz, 1),
            "beat_drop_centroid_jump_ratio": round(centroid_jump_ratio, 3),
            "pre_drop_dip_db": round(pre_drop_dip_db, 2),
            "discrete_sfx_per40s": round(discrete_sfx_per40s, 2),
            "clean_breathing_frames_pct": round(clean_breath_pct, 2),
        },
        "bottlenecks": bottlenecks,
        "auto_repair_patch": repair_patch,
        "analysis_wall_sec": round(wall_s, 3),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Pro FilmCraft Director v10.0.0 Universal Reference-Conditioned Style-Match Critic"
    )
    parser.add_argument("video", type=Path, help="Input MP4/MOV video file to evaluate")
    parser.add_argument("--style-dna", required=True, type=Path, help="Path to styles/<style_id>.dna.json")
    parser.add_argument("--industry-pack", type=Path, default=None, help="Optional packs/industries/<id>.pack.json")
    parser.add_argument("--plan", type=Path, default=None, help="Optional director plan / scene_graph.v9.json")
    parser.add_argument("--words", type=Path, default=None, help="Optional word alignment JSON")
    parser.add_argument("--fcproj", type=Path, default=None, help="Optional FilmCraft v17 .fcproj for keyframe audit")
    parser.add_argument(
        "--source-mode",
        choices=("auto", "studio_master", "reference_social"),
        default="studio_master",
        help="Loudness evaluation mode (default: studio_master)",
    )
    parser.add_argument("--out-json", type=Path, default=None, help="Optional path to save JSON report")
    args = parser.parse_args(argv)

    res = evaluate_style_match(
        args.video,
        args.style_dna,
        industry_pack_path=args.industry_pack,
        plan_path=args.plan,
        words_path=args.words,
        fcproj_path=args.fcproj,
        source_mode=args.source_mode,
    )
    txt = json.dumps(res, indent=2, ensure_ascii=False)
    if args.out_json is not None:
        args.out_json.expanduser().parent.mkdir(parents=True, exist_ok=True)
        args.out_json.expanduser().write_text(txt + "\n", encoding="utf-8")
    print(txt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
