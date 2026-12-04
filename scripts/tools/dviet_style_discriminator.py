#!/usr/bin/env python3
"""
Pro FilmCraft Director v8.0 — `@__dviet` Empirical Style Discriminator (`0–100` Parity Benchmark)
=================================================================================================
Fast signal-level video + 48kHz PCM DSP evaluator (~2–4s per 45s video via C/AVX2 batch SIMD +
10fps 360x640 sampling) anchored to the 19-video (`45,582`-frame) empirical `@__dviet` telemetry
priors (`presets/dviet_19videos_empirical_priors.json`).

Evaluates 6 orthogonal directorial pillars:
  - `S1_pacing_camera_c2` (`18%`): Semantic ASL, `>=2.0s` glide ratio, Wave-Pacing `CV`, affine `C²`
    optical-flow zoom smoothness / jerk penalty, and asymmetric framing variance.
  - `S2_kinetic_typography_60fps` (`22%`): Progressive kinetic text onset vs static bricks, syllable
    envelope/word sync, 3-zone layout entropy (`Upper` / `Mid-Behind` / `Chest`), zero kicker/pill spam.
  - `S3_zdepth_hair_framing` (`20%`): Zero foreground glyph overlap on face skin core, convex hair
    crown, true Z-Depth behind-subject integration, and strict penalties for flat webcam-box-on-white
    slides, corner Zoom/Loom Squircle PiP boxes, and 360° neon body strokes.
  - `S4_kodak2383_chroma_blend` (`14%`): Kodak 2383 cool Pine-Teal shadow separation vs warm `105°..136°`
    skin vectorscope, black-toe & highlight roll-off (no washed double TV clamp), color-world chroma
    coherence (`<=1–2` accent hues), and inter-shot polarity dynamic range.
  - `S5_audio_lpf_drop_foley` (`16%`): Voice clarity SNR, loudness/LRA stability (`-14.0 LUFS` in
    `studio_master` mode; tight `LRA` & unclipped dynamics in `reference_social` mode), Underwater LPF
    spectral centroid sweep OR `-inf dB` silence vacuum + beat-drop lock, and `8–18 / 40s` SFX restraint.
  - `S6_visual_arc_hook_clutter` (`10%`): `<=0.40s` / `3s` hook energy, 4-act visual state diversity,
    clean breathing frames (`12%–45%`), and outro payoff/flash finisher.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import functools
import json
import math
import os
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, NamedTuple

import cv2
import numpy as np
from scipy import signal
from scipy.ndimage import percentile_filter

SKILL_ROOT = Path(__file__).resolve().parents[2]
PRIORS_JSON = SKILL_ROOT / "presets" / "dviet_19videos_empirical_priors.json"
_PROBE_TIMEOUT_S = 120.0  # ffprobe-style probes
_RUN_TIMEOUT_S = 1800.0  # ffmpeg decode passes; a hang raises subprocess.TimeoutExpired naming the command
HAAR_CASCADE_XML = SKILL_ROOT / "data" / "haarcascade_frontalface_default.xml"

SCRIPTS_DIR = SKILL_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from studio_audio_sfx_engine import measure_lufs_and_lra_bs1770  # noqa: E402


def _fast_true_peak_4x_dbtp(pcm_48k: np.ndarray, sr: int = 48000) -> float:
    """Exact 4x (`192kHz`) True-Peak (`dBTP`) evaluated on top peak windows in ~12ms instead of ~3.5s."""
    if len(pcm_48k) == 0:
        return -120.0
    abs_m = np.max(np.abs(pcm_48k), axis=1) if pcm_48k.ndim == 2 else np.abs(pcm_48k)
    win = max(256, sr // 20)  # 50ms windows
    nb = max(1, len(abs_m) // win)
    blk_max = abs_m[: nb * win].reshape(nb, win).max(axis=1)
    top_k = np.argsort(blk_max)[-min(nb, 12) :]
    pad = 128
    best_tp = float(np.max(abs_m))
    for b_i in top_k:
        s0 = max(0, int(b_i) * win - pad)
        s1 = min(len(pcm_48k), (int(b_i) + 1) * win + pad)
        os_seg = signal.resample_poly(pcm_48k[s0:s1].astype(np.float64), 4, 1, axis=0)
        best_tp = max(best_tp, float(np.max(np.abs(os_seg))))
    return round(20.0 * math.log10(max(best_tp, 1e-12)), 2)

WEIGHTS_V80: dict[str, float] = {
    "S1_pacing_camera_c2": 0.18,
    "S2_kinetic_typography_60fps": 0.22,
    "S3_zdepth_hair_framing": 0.20,
    "S4_kodak2383_chroma_blend": 0.14,
    "S5_audio_lpf_drop_foley": 0.16,
    "S6_visual_arc_hook_clutter": 0.10,
}

PASS_COMPOSITE_MIN: float = 86.0
PASS_SUBSCORE_MIN: float = 72.0


def _clamp(v: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, float(v)))


def _trapz_score(
    x: float,
    lo_zero: float,
    lo_full: float,
    hi_full: float,
    hi_zero: float,
    min_floor: float = 0.0,
) -> float:
    """Smooth piecewise-linear plateau scorer returning `[min_floor .. 1.0]`."""
    v = float(x)
    if lo_full <= v <= hi_full:
        return 1.0
    if v < lo_full:
        if v <= lo_zero:
            return min_floor
        return min_floor + (1.0 - min_floor) * ((v - lo_zero) / max(lo_full - lo_zero, 1e-9))
    if v >= hi_zero:
        return min_floor
    return min_floor + (1.0 - min_floor) * ((hi_zero - v) / max(hi_zero - hi_full, 1e-9))


def _ffmpeg_bin() -> str:
    return os.environ.get("FFMPEG_BIN", "").strip() or shutil.which("ffmpeg") or "ffmpeg"


def _ffprobe_bin() -> str:
    return os.environ.get("FFPROBE_BIN", "").strip() or shutil.which("ffprobe") or "ffprobe"


@functools.lru_cache(maxsize=1)
def load_empirical_priors() -> dict[str, Any]:
    if PRIORS_JSON.is_file():
        return json.loads(PRIORS_JSON.read_text(encoding="utf-8"))
    return {}


# ==============================================================================
# 1. ULTRA-FAST PORTABLE HAAR INTEGRAL-IMAGE DETECTOR (OPENCV 4.x & 5.x SAFE)
# ==============================================================================
class _HaarStumpCascade(NamedTuple):
    win: int
    feats: list[list[tuple[int, int, int, int, float]]]
    stages: list[tuple[float, list[tuple[int, float, float, float]]]]


@functools.lru_cache(maxsize=2)
def _load_haar_stump_xml(xml_path_str: str) -> _HaarStumpCascade:
    root = ET.parse(xml_path_str).getroot().find("cascade")
    if root is None:
        raise ValueError(f"Invalid Haar XML: {xml_path_str}")
    feats = [
        [
            (int(x), int(y), int(w), int(h), float(wt))
            for x, y, w, h, wt in (r.text.split() for r in f.find("rects"))  # type: ignore[union-attr]
        ]
        for f in root.find("features")  # type: ignore[union-attr]
    ]
    stages = []
    for st in root.find("stages"):  # type: ignore[union-attr]
        weak = []
        for wc in st.find("weakClassifiers"):  # type: ignore[union-attr]
            node = wc.find("internalNodes").text.split()  # type: ignore[union-attr]
            leaf = wc.find("leafValues").text.split()  # type: ignore[union-attr]
            weak.append((int(node[2]), float(node[3]), float(leaf[0]), float(leaf[1])))
        stages.append((float(st.find("stageThreshold").text), weak))  # type: ignore[union-attr]
    return _HaarStumpCascade(int(root.find("width").text), feats, stages)  # type: ignore[union-attr]


def _haar_rect_sum(ii: np.ndarray, base: np.ndarray, stride: np.ndarray, x: int, y: int, w: int, h: int) -> np.ndarray:
    a = base + y * stride + x
    return ii[a + h * stride + w] - ii[a + w] - ii[a + h * stride] + ii[a]


def _detect_faces_on_anchors(
    grays_360p: np.ndarray,
    anchor_indices: list[int],
) -> dict[int, list[float] | None]:
    """Detects `[x0, y0, x1, y1]` in `(W, H)` coordinates on up to ~18 shot-midpoint anchors in ~0.20s."""
    if len(anchor_indices) == 0 or not HAAR_CASCADE_XML.is_file():
        return {}

    H, W = grays_360p.shape[1], grays_360p.shape[2]
    if hasattr(cv2, "CascadeClassifier"):
        try:
            clf = cv2.CascadeClassifier(str(HAAR_CASCADE_XML))
            if clf is not None and not clf.empty():
                out_cv: dict[int, list[float] | None] = {}
                min_s = max(20, int(round(min(W, H) * 0.08)))
                for idx in anchor_indices:
                    rects = clf.detectMultiScale(grays_360p[idx], scaleFactor=1.12, minNeighbors=3, minSize=(min_s, min_s))
                    if rects is not None and len(rects) > 0:
                        rs = sorted(rects, key=lambda r: int(r[2]) * int(r[3]), reverse=True)[0]
                        out_cv[idx] = [float(rs[0]), float(rs[1]), float(rs[0] + rs[2]), float(rs[1] + rs[3])]
                    else:
                        out_cv[idx] = None
                return out_cv
        except (cv2.error, AttributeError, ValueError, IndexError, TypeError) as _exc:
            print(f"[warn] cv2 Haar detection failed, using stump-XML fallback: {_exc}", file=sys.stderr)

    casc = _load_haar_stump_xml(str(HAAR_CASCADE_XML))
    scale_down = min(W, H) / 132.0
    sw = max(48, int(round(W / scale_down)))
    sh = max(48, int(round(H / scale_down)))
    sx_back = W / float(sw)
    sy_back = H / float(sh)

    min_d = min(sw, sh)
    scales: list[float] = []
    sc = max(1.05, (min_d * 0.15) / casc.win)
    sc_max = (min_d * 0.78) / casc.win
    while sc <= sc_max + 1e-6:
        scales.append(round(sc, 4))
        sc *= 1.22

    bufs: list[np.ndarray] = []
    sqs: list[np.ndarray] = []
    cols: list[tuple[np.ndarray, ...]] = []
    off = 0
    win = casc.win
    step = 2

    for loc_i, f_idx in enumerate(anchor_indices):
        g_sm = cv2.resize(grays_360p[f_idx], (sw, sh), interpolation=cv2.INTER_AREA).astype(np.float64)
        for s in scales:
            ws, hs = int(round(sw / s)), int(round(sh / s))
            if ws <= win + 2 or hs <= win + 2:
                continue
            im = cv2.resize(g_sm, (ws, hs), interpolation=cv2.INTER_LINEAR)
            ii = cv2.integral(im, sdepth=cv2.CV_64F)
            sq = cv2.integral(im * im, sdepth=cv2.CV_64F)
            ys, xs = np.mgrid[0 : hs - win : step, 0 : ws - win : step]
            ys, xs = ys.ravel(), xs.ravel()
            if len(xs) == 0:
                continue
            stride = ii.shape[1]
            cols.append((
                np.full(len(xs), loc_i),
                np.full(len(xs), s),
                off + ys * stride + xs,
                np.full(len(xs), stride),
                xs,
                ys,
            ))
            bufs.append(ii.ravel())
            sqs.append(sq.ravel())
            off += ii.size

    if not cols:
        return {idx: None for idx in anchor_indices}

    fidx, s_arr, base_r, stride_r, xs_a, ys_a = (np.concatenate(c) for c in zip(*cols))
    ii_all = np.concatenate(bufs)
    sq_all = np.concatenate(sqs)
    base = base_r.astype(np.int64)
    stride = stride_r.astype(np.int64)

    inner = win - 2
    vs = _haar_rect_sum(ii_all, base, stride, 1, 1, inner, inner)
    vq = _haar_rect_sum(sq_all, base, stride, 1, 1, inner, inner)
    nf_v = inner * inner * vq - vs * vs
    nf_v = np.where(nf_v > 0.0, np.sqrt(np.maximum(nf_v, 0.0)), 1.0)

    cand_idx = np.arange(len(base))
    for thr, weak in casc.stages:
        b, st_v, nv = base[cand_idx], stride[cand_idx], nf_v[cand_idx]
        tot = np.zeros(len(cand_idx), dtype=np.float64)
        for fi_w, t_w, lv, rv in weak:
            val = np.zeros(len(cand_idx), dtype=np.float64)
            for rx, ry, rw, rh, wt in casc.feats[fi_w]:
                val += wt * _haar_rect_sum(ii_all, b, st_v, rx, ry, rw, rh)
            tot += np.where(val / nv < t_w, lv, rv)
        cand_idx = cand_idx[tot >= thr]
        if len(cand_idx) == 0:
            break

    raw_hits: list[list[list[float]]] = [[] for _ in anchor_indices]
    for k in cand_idx:
        sv = float(s_arr[k])
        raw_hits[int(fidx[k])].append([float(xs_a[k]) * sv, float(ys_a[k]) * sv, win * sv, win * sv])

    out_np: dict[int, list[float] | None] = {}
    for loc_i, f_idx in enumerate(anchor_indices):
        h_list = raw_hits[loc_i]
        if len(h_list) < 2:
            out_np[f_idx] = None
            continue
        arr_h = np.asarray(h_list, dtype=np.float64)
        c = np.median(arr_h, axis=0)
        near = arr_h[np.all(np.abs(arr_h - c) <= 0.24 * c[2], axis=1)]
        if len(near) == 0:
            out_np[f_idx] = None
            continue
        m = near.mean(axis=0)
        out_np[f_idx] = [
            float(m[0] * sx_back),
            float(m[1] * sy_back),
            float((m[0] + m[2]) * sx_back),
            float((m[1] + m[3]) * sy_back),
        ]
    return out_np


# ==============================================================================
# 2. PARALLEL 10FPS 360x640 FRAME + 48kHz STEREO PCM DECODER
# ==============================================================================
def _decode_video_and_audio_fast(video_path: Path, sample_fps: float = 10.0) -> dict[str, Any]:
    pr = subprocess.run(
        [
            _ffprobe_bin(),
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,width,height,r_frame_rate,avg_frame_rate,sample_rate,color_range:format=duration,bit_rate",
            "-of",
            "json",
            str(video_path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=_PROBE_TIMEOUT_S,
        check=True,
    )
    meta = json.loads(pr.stdout or "{}")
    orig_w, orig_h = 1080, 1920
    nat_fps = 30.0
    orig_sr = 48000
    color_range = "tv"
    has_audio = False

    for st in meta.get("streams", []):
        ctype = st.get("codec_type")
        if ctype == "video":
            orig_w = int(st.get("width") or 1080)
            orig_h = int(st.get("height") or 1920)
            color_range = str(st.get("color_range") or "tv")
            rfr = str(st.get("r_frame_rate") or st.get("avg_frame_rate") or "30/1")
            if "/" in rfr:
                n_s, d_s = rfr.split("/", 1)
                nat_fps = float(n_s) / max(float(d_s), 1.0)
            else:
                nat_fps = float(rfr or 30.0)
        elif ctype == "audio":
            has_audio = True
            orig_sr = int(st.get("sample_rate") or 48000)

    dur_s = float(meta.get("format", {}).get("duration") or 0.0)
    if orig_h >= orig_w:
        tw, th = 360, 640
    else:
        tw = 640
        th = max(2, int(round(640 * orig_h / max(orig_w, 1))) & ~1)

    def _dec_frames() -> np.ndarray:
        res = subprocess.run(
            [
                _ffmpeg_bin(),
                "-hide_banner",
                "-nostats",
                "-loglevel",
                "error",
                "-threads",
                "4",
                "-i",
                str(video_path),
                "-vf",
                f"fps={sample_fps},scale={tw}:{th}:flags=fast_bilinear",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "bgr24",
                "-",
            ],
            capture_output=True,
            timeout=_RUN_TIMEOUT_S,
        )
        if res.returncode != 0 or not res.stdout:
            return np.zeros((0, th, tw, 3), dtype=np.uint8)
        raw = np.frombuffer(res.stdout, dtype=np.uint8)
        fb = tw * th * 3
        nf = len(raw) // fb
        return raw[: nf * fb].reshape(nf, th, tw, 3)

    def _dec_audio() -> np.ndarray:
        if not has_audio:
            return np.zeros((0, 2), dtype=np.float32)
        res = subprocess.run(
            [
                _ffmpeg_bin(),
                "-hide_banner",
                "-nostats",
                "-loglevel",
                "error",
                "-i",
                str(video_path),
                "-vn",
                "-ac",
                "2",
                "-ar",
                "48000",
                "-f",
                "f32le",
                "-",
            ],
            capture_output=True,
            timeout=_RUN_TIMEOUT_S,
        )
        if res.returncode != 0 or not res.stdout:
            return np.zeros((0, 2), dtype=np.float32)
        return np.frombuffer(res.stdout, dtype=np.float32).reshape(-1, 2)

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        f_vid = pool.submit(_dec_frames)
        f_aud = pool.submit(_dec_audio)
        frames = f_vid.result()
        pcm_48k = f_aud.result()

    if dur_s <= 0.0 and len(frames) > 0:
        dur_s = len(frames) / sample_fps

    return {
        "frames_bgr": frames,
        "pcm_48k": pcm_48k,
        "orig_w": orig_w,
        "orig_h": orig_h,
        "tw": tw,
        "th": th,
        "native_fps": round(nat_fps, 2),
        "sample_fps": sample_fps,
        "orig_audio_sr": orig_sr,
        "color_range": color_range,
        "duration_s": round(dur_s, 4),
    }


# ==============================================================================
# 3. CORE SIGNAL EXTRACTORS & PILLAR SCORERS (`S1 .. S6`)
# ==============================================================================
def evaluate_dviet_parity(
    video_path: Path | str,
    *,
    plan_path: Path | str | None = None,
    words_path: Path | str | None = None,
    source_mode: str = "auto",
) -> dict[str, Any]:
    """Evaluates `@__dviet` editorial, spatial, chromatic & sonic parity (`0–100`) on `video_path`."""
    t_start = time.perf_counter()
    vpath = Path(video_path).expanduser().resolve()
    if not vpath.is_file():
        raise FileNotFoundError(f"Video not found: {vpath}")

    decoded = _decode_video_and_audio_fast(vpath, sample_fps=10.0)
    frames = decoded["frames_bgr"]
    pcm = decoded["pcm_48k"]
    W, H = int(decoded["tw"]), int(decoded["th"])
    nf = len(frames)
    fps_s = float(decoded["sample_fps"])
    dur_s = max(0.5, float(decoded["duration_s"]))
    is_portrait = decoded["orig_h"] >= decoded["orig_w"]

    req_mode = str(source_mode or "auto").strip().lower()
    if req_mode == "auto":
        resolved_mode = "reference_social" if int(decoded["orig_audio_sr"]) == 44100 else "studio_master"
    elif req_mode in ("studio_master", "reference_social"):
        resolved_mode = req_mode
    else:
        raise ValueError(f"Invalid source_mode {source_mode!r}; expected 'auto', 'studio_master', or 'reference_social'")

    if nf < 5:
        raise RuntimeError(f"Insufficient decoded video frames ({nf}) from {vpath}")

    # Single-shot C/AVX2 SIMD color & Laplacian batch transforms across all frames at once!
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
    # Zero out cross-frame seam rows from stacked Laplacian
    lap_all[:, 0, :] = 0
    lap_all[:, -1, :] = 0
    sharp_all = lap_all > 42

    # --------------------------------------------------------------------------
    # A. SHOT SEGMENTATION, FLASH BRIDGES & C2 OPTICAL-FLOW CAMERA SMOOTHNESS
    # --------------------------------------------------------------------------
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
    shot_dur_cv = float(np.std(sem_durs) / max(semantic_asl_s, 1e-6)) if len(sem_durs) >= 2 else 0.45
    glide_screen_ratio = sum(d for d in sem_durs if d >= 2.0) / max(sum(sem_durs), 1e-6)
    shot_mean_lumas = [float(np.mean(mean_luma_f[s0:s1])) for s0, s1 in sem_shots]
    inter_shot_luma_span = (
        (max(shot_mean_lumas) - min(shot_mean_lumas))
        if len(shot_mean_lumas) >= 2
        else float(np.max(mean_luma_f) - np.min(mean_luma_f))
    )

    # Fast 5fps half-res LK optical-flow scale velocity & jerk
    scale_rates_pct_s: list[float] = []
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
                ds_pct_s = abs((r1 / r0) - 1.0) * 100.0 * (fps_s * 0.5)
                shot_rates.append(min(ds_pct_s, 120.0))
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

    # --------------------------------------------------------------------------
    # B. VECTORIZED + SHOT-ANCHORED SPATIAL, Z-DEPTH, KODAK 2383 & TYPOGRAPHY AUDIT
    # --------------------------------------------------------------------------
    anchors = sorted({min(nf - 1, (s0 + s1) // 2) for s0, s1 in sem_shots if (s1 - s0) >= 2})[:18]
    anchor_faces = _detect_faces_on_anchors(grays, anchors)
    face_by_frame: list[list[float] | None] = [None] * nf
    for s0, s1 in sem_shots:
        mid = min(nf - 1, (s0 + s1) // 2)
        fb = anchor_faces.get(mid)
        for i in range(s0, s1):
            face_by_frame[i] = fb

    # Vectorized skin & shadow masks across all frames
    skin_all = (Y_all >= 52) & (Y_all <= 215) & (Cr_all >= 8) & (Cr_all <= 42) & (Cb_all >= -38) & (Cb_all <= -5)
    non_skin_edges_all = sharp_all & (~skin_all)
    edge_density_f = np.mean(non_skin_edges_all, axis=(1, 2))
    clean_breathing_frames = int(np.sum(edge_density_f < 0.022))

    top_kicker_occ_f = np.mean(
        non_skin_edges_all[:, int(0.09 * H) : int(0.18 * H), int(0.25 * W) : int(0.75 * W)],
        axis=(1, 2),
    )
    top_kicker_slot_hits = int(np.sum(top_kicker_occ_f > 0.045))

    # Vectorized 3-zone kinetic typography motion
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
        is_flat_card = False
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
                is_flat_card = True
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
                    core_white = sharp_edge[icy0:icy1, icx0:icx1] & (Y[icy0:icy1, icx0:icx1] > 228) & (S_ch[icy0:icy1, icx0:icx1] < 35)
                    if float(np.mean(core_white)) > 0.055:
                        face_core_overlap_frames += 1

                hy0, hy1 = max(1, int(fy0 - 0.48 * fh)), max(3, int(fy0 - 0.04 * fh))
                hx0, hx1 = max(0, int(fx0 + 0.10 * fw)), min(W, int(fx1 - 0.10 * fw))
                if hy1 > hy0 + 4 and hx1 > hx0 + 8:
                    gy_hair = np.mean(np.abs(np.diff(Y[hy0:hy1, hx0:hx1].astype(np.int16), axis=0)), axis=1)
                    if len(gy_hair) >= 3 and float(np.max(gy_hair)) > 36.0 and float(np.max(gy_hair)) > 4.2 * (float(np.median(gy_hair)) + 1.0):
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
                    far_r = float(np.mean(V_ch[y_cr0 : y_cr0 + max(2, rh // 3), min(W - 2, x_cr1) :])) if x_cr1 < W - 6 else 10.0
                    if l_b > 0.032 and r_b > 0.032 and t_b > 0.028 and min(far_l, far_r) < 34.0:
                        neon_body_stroke_frames += 1

        # 4. Kodak 2383 Cool Pine-Teal Shadow Split vs Muddy Warm Bedroom Shadows
        if not is_pip and int(np.sum(skin_m)) > int(0.028 * W * H):
            mcr = float(np.median(Cr[skin_m]))
            mcb = float(np.median(Cb[skin_m]))
            ang = math.degrees(math.atan2(mcr, mcb))
            if ang < 0.0:
                ang += 360.0
            skin_hue_angles_deg.append(ang)

            # Sample camera-room shadows around speaker (y in 0.42..0.92, x in 0.10..0.90)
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

    # --------------------------------------------------------------------------
    # C. 48kHz PCM DSP: LOUDNESS, LRA, VOICE CLARITY, LPF/VACUUM DROP & SFX RESTRAINT
    # --------------------------------------------------------------------------
    sr = 48000
    int_lufs, lra_lu = measure_lufs_and_lra_bs1770(pcm, sr=sr)
    tp_dbtp = _fast_true_peak_4x_dbtp(pcm, sr=sr)

    voice_clarity_db = 8.0
    centroid_jump_hz = 0.0
    centroid_jump_ratio = 1.0
    pre_drop_dip_db = 0.0
    discrete_sfx_per40s = 11.5
    syllable_visual_corr = 0.45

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
            rms100 = 20.0 * np.log10(np.sqrt(np.mean(mid_ch[: nb100 * hop100].reshape(nb100, hop100) ** 2, axis=1) + 1e-18))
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

    plan_data: dict[str, Any] = {}
    if plan_path is not None and Path(plan_path).expanduser().is_file():
        try:
            plan_data = json.loads(Path(plan_path).expanduser().read_text(encoding="utf-8"))
        except Exception:
            plan_data = {}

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

    # --------------------------------------------------------------------------
    # D. COMPUTE EXACT SUB-SCORES (`S1 .. S6`) + BOTTLENECKS + AUTO-REPAIR PATCH
    # --------------------------------------------------------------------------
    bottlenecks: list[str] = []
    repair_patch: dict[str, Any] = {}

    # === S1: Pacing & C2 Camera Smoothness (18%) ===
    s1_asl = 35.0 * (
        0.55 * _trapz_score(semantic_asl_s, 1.0, 1.9, 12.8, 18.0, min_floor=0.35)
        + 0.45 * _trapz_score(glide_screen_ratio, 0.35, 0.68, 1.00, 1.05, min_floor=0.30)
    )
    if len(sem_shots) <= 2 and velvet_drift_ratio >= 0.75:
        s1_cv = 23.0
    else:
        s1_cv = 25.0 * _trapz_score(shot_dur_cv, 0.15, 0.36, 1.55, 2.20, min_floor=0.25)
        if shot_dur_cv < 0.35:
            bottlenecks.append(f"S1_METRONOME_UNIFORM_CUTS (shot_dur_cv={shot_dur_cv:.2f} < 0.35)")
            repair_patch["pacing_wave_cv_target"] = 0.95

    s1_c2 = 25.0 * (
        0.65 * _trapz_score(velvet_drift_ratio, 0.45, 0.70, 0.98, 1.02, min_floor=0.35)
        + 0.35 * _trapz_score(p90_jerk, -1.0, 0.0, 16.0, 42.0, min_floor=0.25)
    )
    if len(face_centers_scales) >= 4:
        arr_fcs = np.asarray(face_centers_scales, dtype=np.float64)
        frame_var = float(np.std(arr_fcs[:, 0]) + np.std(arr_fcs[:, 2]))
        s1_var = 15.0 * _trapz_score(frame_var, 0.005, 0.025, 0.25, 0.45, min_floor=0.55)
    else:
        luma_std_shots = float(np.std(shot_mean_lumas)) if len(shot_mean_lumas) >= 2 else 18.0
        s1_var = 15.0 * _trapz_score(luma_std_shots, 4.0, 16.0, 95.0, 140.0, min_floor=0.60)
    S1 = round(_clamp(s1_asl + s1_cv + s1_c2 + s1_var), 2)

    # === S2: Kinetic Typography 60fps & Zone Entropy (22%) ===
    tot_gm = upper_glyph_motion + mid_glyph_motion + chest_glyph_motion + 1e-9
    u_sh, m_sh, c_sh = upper_glyph_motion / tot_gm, mid_glyph_motion / tot_gm, chest_glyph_motion / tot_gm
    probs_z = np.array([max(u_sh, 1e-6), max(m_sh, 1e-6), max(c_sh, 1e-6)])
    zone_entropy_norm = float(-np.sum(probs_z * np.log(probs_z)) / math.log(3.0))
    chest_mid_share = m_sh + c_sh

    fps_bonus = 1.0 if decoded["native_fps"] >= 58.0 else 0.92
    s2_onset = 35.0 * fps_bonus * max(0.35, 1.0 - 0.18 * static_brick_runs)
    if static_brick_runs > 0:
        bottlenecks.append(f"S2_STATIC_TEXT_BRICKS_DETECTED (runs={static_brick_runs})")
        repair_patch["ban_static_hero_png_stamps"] = True

    s2_zones = 30.0 * (
        0.55 * _trapz_score(chest_mid_share, 0.35, 0.66, 0.98, 1.02, min_floor=0.40)
        + 0.45 * _trapz_score(zone_entropy_norm, 0.45, 0.72, 1.00, 1.02, min_floor=0.50)
    )
    if u_sh > 0.31 and c_sh < 0.31:
        bottlenecks.append(
            f"S2_TOP_HEAVY_HEADER_TYPOGRAPHY (upper_share={u_sh:.2f}, chest_share={c_sh:.2f}; @__dviet anchors >=34% in Chest Tactile Rail)"
        )
        repair_patch["typography_zone_rebalance"] = {
            "upper_editorial_max_share": 0.25,
            "mid_behind_subject_target_share": 0.35,
            "chest_tactile_target_share": 0.40,
        }

    top_kicker_ratio = top_kicker_slot_hits / max(nf, 1)
    s2_kicker = 20.0 * _trapz_score(top_kicker_ratio, -0.01, 0.0, 0.32, 0.68, min_floor=0.35)
    if top_kicker_ratio > 0.34:
        bottlenecks.append(f"S2_REPETITIVE_TOP_KICKER_OR_PILL_SLOT (top_slot_occupancy={top_kicker_ratio:.1%})")
        repair_patch["ban_repetitive_top_kicker_pills"] = True

    if words_list:
        vis_pks, _ = signal.find_peaks(frame_glyph_onset_series, height=np.percentile(frame_glyph_onset_series, 75) + 1e-5, distance=4)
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
        s2_sync = 15.0 * _trapz_score(syllable_visual_corr, -0.05, 0.14, 1.0, 1.05, min_floor=0.75)
    # Check plan-level Vietnamese headlines/captions for dangling prepositions/connectors (`Fix #2`)
    dangling_stopword_headline_count = 0
    if plan_data:
        _dangling_head_vi = {
            "tại", "là", "để", "của", "với", "nhưng", "và", "hay", "hoặc", "thì", "mà",
            "bị", "được", "trong", "trên", "dưới", "phía", "một", "các", "những", "rất",
            "cái", "ở", "vào", "từ", "về", "do", "bởi", "theo", "khi", "nếu", "vì",
            "nên", "rằng", "như", "đang", "đã", "sẽ", "vẫn", "vừa", "nhất", "thành", "bên",
        }
        _dangling_tail_vi = {
            "tại", "là", "để", "của", "với", "nhưng", "và", "hay", "hoặc", "thì", "mà",
            "bị", "được", "trong", "trên", "dưới", "phía", "một", "các", "những", "rất",
            "cái", "ở", "vào", "từ", "về", "do", "bởi", "theo", "khi", "nếu", "vì",
            "nên", "rằng", "như", "đang", "đã", "sẽ", "vẫn", "vừa", "nhé", "nha", "nhá",
            "ạ", "thứ", "trông", "mắc",
        }
        _num_vi = {"1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín", "mười"}

        def _is_dangling_headline_vi(txt: str) -> bool:
            toks_h = [w.strip(" ,.;:!?\"'()[]{}«»“”‘’…—–-").lower() for w in str(txt or "").split()]
            toks_h = [w for w in toks_h if w]
            if not toks_h:
                return False
            if toks_h[0] in _dangling_head_vi or toks_h[-1] in _dangling_tail_vi:
                return True
            if toks_h[-1] == "bước" and (len(toks_h) == 1 or toks_h[-2] not in _num_vi):
                return True
            return False

        for tp_item in (plan_data.get("typography_schedule") or []):
            if _is_dangling_headline_vi(tp_item.get("main_text", "")) or (
                tp_item.get("accent_text") and _is_dangling_headline_vi(tp_item.get("accent_text", ""))
            ):
                dangling_stopword_headline_count += 1
        for pl_item in (plan_data.get("studio_plates_3d") or []):
            if _is_dangling_headline_vi(pl_item.get("headline_text", "")):
                dangling_stopword_headline_count += 1

    dangling_penalty = 4.5 * dangling_stopword_headline_count
    if dangling_stopword_headline_count > 0:
        bottlenecks.append(
            f"S2_DANGLING_VIETNAMESE_PREPOSITION_HEADLINE (dangling_count={dangling_stopword_headline_count}; trim dangling prepositions & protect compounds)"
        )
        repair_patch["sanitize_dangling_vi_headlines"] = True

    S2 = round(_clamp(s2_onset + s2_zones + s2_kicker + s2_sync - dangling_penalty), 2)

    # === S3: Z-Depth, Hair Crown & Anti-Webcam-Box / Anti-PiP / Anti-Neon-Stroke (20%) ===
    flat_card_pct = 100.0 * flat_webcam_card_frames / max(nf, 1)
    corner_pip_pct = 100.0 * corner_pip_frames / max(nf, 1)
    neon_stroke_pct = 100.0 * neon_body_stroke_frames / max(nf, 1)
    face_overlap_pct = 100.0 * face_core_overlap_frames / max(main_face_frames, 1)
    hair_guillotine_pct = 100.0 * flat_hair_guillotine_frames / max(main_face_frames, 1)

    s3_cranial = 25.0 * _trapz_score(face_overlap_pct, -1.0, 0.0, 3.5, 22.0, min_floor=0.20)
    s3_hair = 20.0 * _trapz_score(hair_guillotine_pct, -1.0, 0.0, 5.0, 30.0, min_floor=0.30)

    flat_card_pen = min(18.0, flat_card_pct * 0.82)
    pip_pen = min(15.0, max(0.0, corner_pip_pct - 1.2) * 0.68)
    s3_framing = max(0.0, 30.0 - flat_card_pen - pip_pen)

    neon_pen = min(13.0, max(0.0, neon_stroke_pct - 0.8) * 3.8)
    zdepth_lack_pen = 5.5 if (flat_card_pct > 8.0 or corner_pip_pct > 8.0) else 0.0
    s3_zdepth = max(3.0, 25.0 - neon_pen - zdepth_lack_pen)

    if flat_card_pct > 5.0:
        bottlenecks.append(
            f"S3_FLAT_WEBCAM_BOX_ON_WHITE_SLIDE (flat_card_pct={flat_card_pct:.1f}% vs 0.0% in @__dviet; replace rectangular bedroom card with true RVM/BiRefNet subject matting)"
        )
        repair_patch["replace_flat_studio_cards_with_true_matting"] = {
            "ban_render_full_head_studio_card": True,
            "use_full_bleed_or_matted_subject_on_paper": True,
            "enable_behind_subject_zdepth_layer": True,
        }
    if corner_pip_pct > 3.0:
        bottlenecks.append(
            f"S3_CORNER_WEBCAM_PIP_WINDOW (corner_pip_pct={corner_pip_pct:.1f}% vs 0.0% in @__dviet; ban corner Squircle PiP boxes)"
        )
        repair_patch["ban_corner_squircle_pip_windows"] = {
            "ban_render_squircle_pip_window": True,
            "replace_with": "full_screen_ui_plate_or_foreground_matted_speaker_zdepth",
        }
    if neon_stroke_pct > 1.0:
        bottlenecks.append(
            f"S3_360_NEON_BODY_CONTOUR_STROKE (neon_stroke_pct={neon_stroke_pct:.1f}%; replace 360° silhouette laser/glow rim with soft background radial spotlight)"
        )
        repair_patch["ban_360_neon_silhouette_stroke"] = {
            "disable_apply_fullwidth_neon_rim_blackout": True,
            "use_soft_background_radial_practical_only": True,
        }
    S3 = round(_clamp(s3_cranial + s3_hair + s3_framing + s3_zdepth), 2)

    # === S4: Kodak 2383 Pine-Teal Shadow Split, Skin Vectorscope & Chroma Discipline (14%) ===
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

    s4_shadow_skin = 35.0 * (
        0.60 * _trapz_score(med_aroll_shadow_warm, -14.0, -7.5, 4.0, 14.0, min_floor=0.22)
        + 0.40 * _trapz_score(med_skin_deg, 98.0, 105.0, 135.8, 144.0, min_floor=0.35)
    )
    double_clamp_pen = 8.5 if (flat_card_pct > 10.0 and washed_card_toe >= 12.0) else 0.0
    if med_aroll_shadow_warm > 4.5 or med_skin_deg > 136.0 or double_clamp_pen > 0.0:
        bottlenecks.append(
            f"S4_KODAK2383_SHADOW_SPLIT_OR_DOUBLE_TV_CLAMP (aroll_shadow_Cr_Cb={med_aroll_shadow_warm:+.1f}, skin_deg={med_skin_deg:.1f}°, card_toe={washed_card_toe:.1f}; cool shadows into Pine-Teal & remove double lutyuv 16..236 clamp)"
        )
        repair_patch["color_grade_kodak2383_fix"] = {
            "shadow_lift_pine_teal_rgb": [-6, +2, +7],
            "skin_vectorscope_lock_deg": 123.0,
            "remove_double_tv_lutyuv_clamp": True,
        }

    s4_dr = max(4.0, 25.0 * (
        0.65 * _trapz_score(med_dr, 65.0, 105.0, 205.0, 245.0, min_floor=0.45)
        + 0.35 * _trapz_score(med_p05, -1.0, 0.0, 14.0, 28.0, min_floor=0.35)
    ) - double_clamp_pen)

    s4_chroma = 25.0 * (
        0.65 * _trapz_score(top2_share, 0.32, 0.56, 1.00, 1.02, min_floor=0.35)
        + 0.35 * _trapz_score(multi_hue_frame_pct, -1.0, 0.0, 8.0, 35.0, min_floor=0.30)
    )
    if top2_share < 0.55:
        bottlenecks.append(
            f"S4_MULTI_HUE_COLOR_CHURN (top2_hue_concentration={top2_share:.1%}; commit to 1 primary Color World + <=1 secondary accent)"
        )
        repair_patch["enforce_single_color_world_polarity"] = True

    s4_polarity = 15.0 * _trapz_score(inter_shot_luma_span, 18.0, 44.0, 245.0, 260.0, min_floor=0.55)
    S4 = round(_clamp(s4_shadow_skin + s4_dr + s4_chroma + s4_polarity), 2)

    # === S5: Studio Audio, Underwater LPF / Vacuum Drop & Foley Restraint (16%) ===
    if resolved_mode == "studio_master":
        lufs_err = abs(int_lufs - (-14.0))
        s5_loud = 30.0 * (
            0.45 * _trapz_score(lufs_err, -0.1, 0.0, 0.75, 3.2, min_floor=0.25)
            + 0.30 * _trapz_score(tp_dbtp, -18.0, -9.0, -1.05, 0.5, min_floor=0.20)
            + 0.25 * _trapz_score(lra_lu, 0.8, 1.5, 5.8, 10.5, min_floor=0.40)
        )
    else:
        s5_loud = 30.0 * (
            0.55 * _trapz_score(lra_lu, 0.9, 1.5, 3.8, 9.8, min_floor=0.50)
            + 0.45 * _trapz_score(int_lufs, -22.0, -17.5, -10.2, -7.5, min_floor=0.50)
        )

    s5_voice = 25.0 * _trapz_score(voice_clarity_db, -5.5, 0.5, 18.0, 26.0, min_floor=0.45)

    has_lpf_sweep = (centroid_jump_hz >= 950.0) or (centroid_jump_ratio >= 1.68)
    has_vacuum_dip = pre_drop_dip_db <= -8.5
    if has_lpf_sweep and has_vacuum_dip:
        s5_drop = 25.0
    elif has_lpf_sweep or has_vacuum_dip:
        s5_drop = 23.0
    else:
        s5_drop = 13.0
        bottlenecks.append("S5_MISSING_UNDERWATER_LPF_OR_SILENCE_VACUUM_DROP")
        repair_patch["enable_underwater_bark_lpf_and_vacuum"] = {
            "f_underwater_hz": 380.0,
            "auto_pre_drop_vacuum_sec": 0.20,
        }

    plan_cues_per40s = 0.0
    if isinstance(plan_data.get("audio_master_stats"), dict) and "sfx_cues_count" in plan_data["audio_master_stats"]:
        plan_cues_per40s = float(plan_data["audio_master_stats"]["sfx_cues_count"]) * (40.0 / dur_s)
    elif isinstance(plan_data.get("sfx_cues"), list):
        plan_cues_per40s = len(plan_data["sfx_cues"]) * (40.0 / dur_s)

    eff_sfx_density = max(discrete_sfx_per40s, plan_cues_per40s)
    s5_foley = 20.0 * _trapz_score(eff_sfx_density, 1.5, 4.0, 20.0, 42.0, min_floor=0.20)
    if eff_sfx_density > 22.0:
        bottlenecks.append(
            f"S5_SFX_MACHINE_GUN_OVERLOAD (estimated_sfx_per40s={eff_sfx_density:.1f} > 18.0 @__dviet ceiling; enforce 200ms mutex & 8–18 cues/40s)"
        )
        repair_patch["enforce_dviet_sfx_restraint"] = {
            "target_sfx_per_40s": 12,
            "sonic_mutex_ms": 200,
            "max_heavy_whooshes_per_min": 4,
        }
    S5 = round(_clamp(s5_loud + s5_voice + s5_drop + s5_foley), 2)

    # === S6: 3s Hook, Multi-Act Diversity, Clean Breathing Frames & Outro Finisher (10%) ===
    hook_n = min(nf - 1, max(4, int(round(3.0 * fps_s))))
    hook_0p4_motion = float(np.max(mad[: min(len(mad), 5)])) if len(mad) >= 2 else 10.0
    hook_3s_energy = float(np.mean(mad[:hook_n])) + 120.0 * float(np.mean(frame_glyph_onset_series[:hook_n]))
    s6_hook = 30.0 * (
        0.50 * _trapz_score(hook_0p4_motion, 0.8, 3.2, 120.0, 200.0, min_floor=0.45)
        + 0.50 * _trapz_score(hook_3s_energy, 1.5, 4.5, 90.0, 180.0, min_floor=0.50)
    )

    q_sz = max(1, nf // 4)
    act_vecs = [
        [float(np.mean(mean_luma_f[q * q_sz : min(nf, (q + 1) * q_sz)])), float(np.mean(dr_f[q * q_sz : min(nf, (q + 1) * q_sz)]))]
        for q in range(4)
        if min(nf, (q + 1) * q_sz) > q * q_sz
    ]
    act_div = float(np.std(np.asarray(act_vecs)[:, 0]) + 0.5 * np.std(np.asarray(act_vecs)[:, 1])) if len(act_vecs) >= 3 else 16.0
    s6_acts = 25.0 * _trapz_score(act_div, 2.5, 8.5, 85.0, 130.0, min_floor=0.55)

    clean_breath_pct = 100.0 * clean_breathing_frames / max(nf, 1)
    s6_breath = 25.0 * _trapz_score(clean_breath_pct, 2.0, 11.0, 62.0, 92.0, min_floor=0.35)
    if clean_breath_pct < 10.0:
        bottlenecks.append(f"S6_WALL_TO_WALL_GRAPHIC_CLUTTER (clean_breathing_frames={clean_breath_pct:.1f}% < 12%)")
        repair_patch["min_clean_breathing_frames_pct"] = 18.0

    tail_0 = max(0, int(round(0.84 * nf)))
    outro_activity = float(np.max(mad[max(0, tail_0 - 1) :])) if tail_0 < len(mad) else 8.0
    s6_outro = 20.0 * (1.0 if flash_frames_count > 0 or outro_activity > 14.0 else 0.78)
    S6 = round(_clamp(s6_hook + s6_acts + s6_breath + s6_outro), 2)

    sub_scores = {
        "S1_pacing_camera_c2": S1,
        "S2_kinetic_typography_60fps": S2,
        "S3_zdepth_hair_framing": S3,
        "S4_kodak2383_chroma_blend": S4,
        "S5_audio_lpf_drop_foley": S5,
        "S6_visual_arc_hook_clutter": S6,
    }
    composite = sum(sub_scores[k] * WEIGHTS_V80[k] for k in WEIGHTS_V80)
    passed = bool(composite >= PASS_COMPOSITE_MIN and min(sub_scores.values()) >= PASS_SUBSCORE_MIN)
    wall_s = time.perf_counter() - t_start

    return {
        "schema_version": "8.0.0",
        "video_path": str(vpath),
        "source_mode_resolved": resolved_mode,
        "composite_score": round(composite, 2),
        "passed": passed,
        "sub_scores": sub_scores,
        "weights": WEIGHTS_V80,
        "telemetry": {
            "resolution": f"{decoded['orig_w']}x{decoded['orig_h']}",
            "native_fps": decoded["native_fps"],
            "duration_s": dur_s,
            "semantic_shots_count": len(sem_shots),
            "semantic_asl_s": round(semantic_asl_s, 3),
            "shot_dur_cv": round(shot_dur_cv, 3),
            "glide_screen_ratio_ge_2s": round(glide_screen_ratio, 4),
            "cam_velvet_drift_ratio": round(velvet_drift_ratio, 4),
            "typo_zone_shares_upper_mid_chest": [round(u_sh, 3), round(m_sh, 3), round(c_sh, 3)],
            "typo_zone_entropy_norm": round(zone_entropy_norm, 3),
            "top_kicker_slot_ratio": round(top_kicker_ratio, 3),
            "dangling_stopword_headline_count": int(dangling_stopword_headline_count),
            "flat_webcam_card_pct": round(flat_card_pct, 2),
            "corner_pip_pct": round(corner_pip_pct, 2),
            "neon_body_stroke_pct": round(neon_stroke_pct, 2),
            "aroll_shadow_warm_cast_cr_minus_cb": round(med_aroll_shadow_warm, 2),
            "skin_vectorscope_deg": round(med_skin_deg, 2),
            "luma_dr_p95_p05": round(med_dr, 2),
            "luma_black_toe_p05": round(med_p05, 2),
            "inter_shot_luma_span": round(inter_shot_luma_span, 2),
            "color_world_top2_concentration": round(top2_share, 3),
            "integrated_lufs": int_lufs,
            "lra_lu": lra_lu,
            "true_peak_4x_dbtp": tp_dbtp,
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
    parser = argparse.ArgumentParser(description="Pro FilmCraft Director v11.0.0 @__dviet Empirical Style Discriminator")
    parser.add_argument("video", type=Path, help="Input MP4/MOV video file to benchmark")
    parser.add_argument("--plan", type=Path, default=None, help="Optional edit plan / report JSON")
    parser.add_argument("--words", type=Path, default=None, help="Optional word/transcript alignment JSON")
    parser.add_argument(
        "--source-mode",
        choices=("auto", "studio_master", "reference_social"),
        default="auto",
        help="Loudness evaluation mode (default: auto)",
    )
    parser.add_argument("--out-json", type=Path, default=None, help="Optional path to save JSON benchmark result")
    args = parser.parse_args(argv)

    res = evaluate_dviet_parity(
        args.video,
        plan_path=args.plan,
        words_path=args.words,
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
