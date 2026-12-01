#!/usr/bin/env python3
"""
subject_motion_tracker.py (v9.5.0) — OpenCV 5.0 Native 3-Mode Spatial Motion Tracker.

Harvested & unified from `@tng.vinhomes8`, `@vuotaiai`, and `facecammaxxing` for
`pro-filmcraft-director v9.5.0`:
  - Mode A (`bg_planar`): Background Shi-Tomasi corners outside the face/torso box
    tracked via `cv2.calcOpticalFlowPyrLK` + `cv2.estimateAffinePartial2D(RANSAC)`
    -> smoothed `(bg_dx, bg_dy)` for world-pinned behind-subject headers.
  - Mode B (`head_spring`): YuNet (`cv2.FaceDetectorYN` + `data/yunet.onnx`, fallback
    to `probe_and_align._detect_faces_haar` — NEVER calls `cv2.CascadeClassifier`) at
    `sample_hz` -> gap interpolation -> zero-lag bidirectional exponential smooth
    (`tau=0.18`) -> 2nd-Order Critically-Damped Spring (`zeta=1.0, omega_n=14.0`,
    decoupled `gain_x=0.55, gain_y=0.20`, safe excursion clamp) -> `(dx, dy, head_cx, head_cy, crown_y)`.
  - Mode C (`hand_flank_anchors`): Safe left & right shoulder/hand flank anchor points
    `(left_flank, right_flank)` clamped strictly inside 9:16 safe margins
    (`x in [145, W-165]`, `y in [crown_y+120, H-320]`) so 3D icons & floating B-roll
    cards NEVER occlude the speaker's face.

CLI Usage:
  ~/.venvs/video-skills/bin/python3 scripts/subject_motion_tracker.py --self-test
  ~/.venvs/video-skills/bin/python3 scripts/subject_motion_tracker.py --video input.mp4 --out track.json
"""
from __future__ import annotations

import argparse
from collections.abc import Sequence
import json
import math
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np

VERSION = "10.0.0"
PROBE_TIMEOUT_S = 120  # ffprobe
FFMPEG_TIMEOUT_S = 1800  # decode / encode passes
SCHEMA_VERSION = "9.5.0"
TICKS_PER_SEC = 254016000000
BEZIER_INFLUENCE = 1.0 / 3.0

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_ROOT / "scripts"
TOOLS_DIR = SCRIPTS_DIR / "tools"
DATA_DIR = SKILL_ROOT / "data"
YUNET_ONNX = DATA_DIR / "yunet.onnx"
HAAR_CASCADE_XML = DATA_DIR / "haarcascade_frontalface_default.xml"

DEFAULT_SPRING_ZETA = 1.0
DEFAULT_SPRING_OMEGA_N = 14.0
DEFAULT_SPRING_GAIN_XY = (0.55, 0.20)
DEFAULT_EXP_TAU = 0.18
DEFAULT_MODES = ("head_spring", "hand_flank_anchors", "bg_planar")

for _p in (str(SCRIPTS_DIR), str(TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


# ---------------------------------------------------------------------------
# Media Probing & Fast Subsampled Frame Decoding
# ---------------------------------------------------------------------------

def _probe_video_meta(video_path: Path) -> dict[str, Any]:
    """Probe duration, resolution, and fps via ffprobe with OpenCV fallback."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=width,height,r_frame_rate,avg_frame_rate,duration:format=duration",
        "-of",
        "json",
        str(video_path),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
                              timeout=PROBE_TIMEOUT_S)
        data = json.loads(proc.stdout or "{}")
        streams = data.get("streams") or []
        s0 = streams[0] if streams else {}
        fmt = data.get("format") or {}
        w = int(s0.get("width") or 0)
        h = int(s0.get("height") or 0)
        dur = float(fmt.get("duration") or s0.get("duration") or 0.0)
        fps = 30.0
        for fk in ("avg_frame_rate", "r_frame_rate"):
            raw_r = str(s0.get(fk) or "")
            if "/" in raw_r:
                n_s, d_s = raw_r.split("/", 1)
                num, den = float(n_s), float(d_s)
                if den > 0 and num > 0:
                    fps = num / den
                    break
            elif raw_r and raw_r != "0":
                fps = float(raw_r)
                break
        if w > 0 and h > 0 and dur > 0:
            return {"width": w, "height": h, "duration_s": dur, "fps": fps}
    except (OSError, subprocess.SubprocessError, ValueError, TypeError) as exc:
        print(f"subject_motion_tracker: WARNING: ffprobe failed on {video_path} ({exc}); using OpenCV metadata", file=sys.stderr)

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise FileNotFoundError(f"Unable to open video: {video_path}")
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 1080)
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 1920)
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    n_frames = float(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0)
    cap.release()
    dur = (n_frames / fps) if (fps > 0 and n_frames > 0) else 0.0
    return {"width": w, "height": h, "duration_s": max(0.0, dur), "fps": max(1.0, fps)}


def _decode_analysis_frames(
    video_path: Path,
    *,
    sample_hz: float,
    analysis_w: int = 360,
) -> tuple[list[tuple[float, np.ndarray]], int, int, float]:
    """
    Decode BGR frames at `sample_hz` scaled to `analysis_w` wide using a fast single-pass
    FFmpeg rawvideo pipe (typically ~0.8–1.5s for a 41s 1080p clip), with OpenCV grab/retrieve fallback.
    """
    meta = _probe_video_meta(video_path)
    src_w = max(2, int(meta["width"]))
    src_h = max(2, int(meta["height"]))
    dur_s = float(meta["duration_s"])
    hz = max(1.0, float(sample_hz))

    aw = min(src_w, max(160, int(analysis_w))) & ~1
    ah = max(160, int(round(aw * src_h / float(src_w)))) & ~1
    frame_bytes = aw * ah * 3

    frames: list[tuple[float, np.ndarray]] = []
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-i",
        str(video_path),
        "-an",
        "-sn",
        "-vf",
        f"fps={hz:.6f},scale={aw}:{ah}:flags=bilinear",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-",
    ]
    proc = None
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        assert proc.stdout is not None
        idx = 0
        while True:
            buf = proc.stdout.read(frame_bytes)
            if len(buf) < frame_bytes:
                break
            bgr = np.frombuffer(buf, dtype=np.uint8).reshape((ah, aw, 3)).copy()
            t = round(idx / hz, 4)
            frames.append((t, bgr))
            idx += 1
        proc.stdout.close()
        proc.wait(timeout=FFMPEG_TIMEOUT_S)
        if frames:
            if dur_s <= 0.0:
                dur_s = len(frames) / hz
            return frames, aw, ah, dur_s
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        print(f"subject_motion_tracker: WARNING: ffmpeg frame pipe failed on {video_path} ({exc}); using OpenCV decode",
              file=sys.stderr)
        frames = []
    finally:
        if proc is not None and proc.poll() is None:
            proc.kill()
            proc.wait(timeout=10)

    # Fallback: OpenCV sequential grab/retrieve
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Failed to decode frames from {video_path}")
    src_fps = max(1.0, float(cap.get(cv2.CAP_PROP_FPS) or meta["fps"] or 30.0))
    step = max(1, int(round(src_fps / hz)))
    f_idx = 0
    while True:
        if f_idx % step == 0:
            ok, bgr = cap.read()
            if not ok or bgr is None:
                break
            small = cv2.resize(bgr, (aw, ah), interpolation=cv2.INTER_AREA)
            frames.append((round(f_idx / src_fps, 4), small))
        else:
            if not cap.grab():
                break
        f_idx += 1
    cap.release()
    if dur_s <= 0.0 and frames:
        dur_s = frames[-1][0] + (1.0 / hz)
    return frames, aw, ah, dur_s


# ---------------------------------------------------------------------------
# Signal Filtering: Zero-Lag Bidirectional Exponential + 2nd-Order Spring
# ---------------------------------------------------------------------------

def bidirectional_exp_smooth(
    values: Sequence[Sequence[float] | None],
    sample_hz: float,
    *,
    tau: float = DEFAULT_EXP_TAU,
) -> np.ndarray | None:
    """
    Fill missing frames by linear interpolation, then run forward & backward exponential
    smoothing (`alpha = 1 - exp(-1 / (sample_hz * tau))`) for zero phase lag.
    Harvested from `facecammaxxing/scripts/track.py`.
    """
    valid_idxs = [i for i, v in enumerate(values) if v is not None]
    if not valid_idxs:
        return None
    n = len(values)
    k = len(values[valid_idxs[0]])  # type: ignore[arg-type]
    arr = np.full((n, k), np.nan, dtype=np.float64)
    for i in valid_idxs:
        arr[i] = np.asarray(values[i], dtype=np.float64)

    for c in range(k):
        col = arr[:, c]
        good = ~np.isnan(col)
        if not np.all(good):
            col[~good] = np.interp(np.where(~good)[0], np.where(good)[0], col[good])
        arr[:, c] = col

    if n <= 1 or tau <= 1e-6:
        return arr

    alpha = 1.0 - math.exp(-1.0 / max(1e-6, float(sample_hz) * float(tau)))
    for i in range(1, n):
        arr[i] = arr[i - 1] + alpha * (arr[i] - arr[i - 1])
    for i in range(n - 2, -1, -1):
        arr[i] = arr[i + 1] + alpha * (arr[i] - arr[i + 1])
    return arr


def second_order_spring_filter(
    targets: np.ndarray,
    sample_hz: float,
    *,
    zeta: float = DEFAULT_SPRING_ZETA,
    omega_n: float = DEFAULT_SPRING_OMEGA_N,
) -> np.ndarray:
    """
    Unconditionally stable 2nd-order damped spring-mass filter (`x'' + 2*zeta*w*x' + w^2*(x - u) = 0`).
    Uses the exact analytical step for critically damped springs (`zeta == 1.0`) and sub-stepped
    semi-implicit Euler for general `zeta`.
    """
    arr = np.asarray(targets, dtype=np.float64)
    n = len(arr)
    if n == 0:
        return arr.copy()

    out = np.empty_like(arr, dtype=np.float64)
    x = arr[0].copy()
    v = np.zeros_like(x, dtype=np.float64)
    out[0] = x
    dt = 1.0 / max(1e-6, float(sample_hz))
    w = max(1e-3, float(omega_n))
    z = max(0.05, float(zeta))

    if abs(z - 1.0) < 1e-6:
        decay = math.exp(-w * dt)
        for i in range(1, n):
            u = arr[i]
            e = x - u
            v_plus_we = v + w * e
            x = u + decay * (e + v_plus_we * dt)
            v = decay * (v - w * v_plus_we * dt)
            out[i] = x
    else:
        n_sub = max(4, int(math.ceil(dt * w * 8.0)))
        h = dt / float(n_sub)
        for i in range(1, n):
            u = arr[i]
            for _ in range(n_sub):
                a = -(w * w) * (x - u) - (2.0 * z * w) * v
                v = v + a * h
                x = x + v * h
            out[i] = x
    return out


# ---------------------------------------------------------------------------
# Face Detection (OpenCV 5.0 YuNet primary, probe_and_align Haar fallback)
# ---------------------------------------------------------------------------

def _detect_faces_yunet(
    frames_bgr: Sequence[np.ndarray],
    aw: int,
    ah: int,
    model_path: Path = YUNET_ONNX,
) -> tuple[str | None, list[tuple[float, float, float, float] | None]]:
    """
    Run OpenCV 5.0 `cv2.FaceDetectorYN` with `yunet.onnx` across analysis frames.
    Returns `(method_name, list_of_(cx, cy, fw, fh)_or_None)` in analysis-frame pixels.
    """
    if not hasattr(cv2, "FaceDetectorYN") or not model_path.is_file():
        return None, [None] * len(frames_bgr)

    try:
        detector = cv2.FaceDetectorYN.create(
            str(model_path),
            "",
            (int(aw), int(ah)),
            0.6,
            0.3,
            20,
        )
    except Exception:
        return None, [None] * len(frames_bgr)

    results: list[tuple[float, float, float, float] | None] = []
    prev_center: tuple[float, float] | None = None

    for bgr in frames_bgr:
        try:
            _, faces = detector.detect(bgr)
        except Exception:
            faces = None
        if faces is None or len(faces) == 0:
            results.append(None)
            continue

        best_row = None
        best_score = -1.0
        for row in faces:
            x, y, fw, fh = float(row[0]), float(row[1]), float(row[2]), float(row[3])
            conf = float(row[-1])
            if fw <= 4.0 or fh <= 4.0:
                continue
            cx = x + 0.5 * fw
            cy = y + 0.5 * fh
            area_score = fw * fh * max(0.1, conf)
            if prev_center is not None:
                dist = math.hypot(cx - prev_center[0], cy - prev_center[1])
                continuity = 1.0 / (1.0 + (dist / max(40.0, 0.35 * aw)) ** 2)
                score = area_score * (0.45 + 0.55 * continuity)
            else:
                score = area_score
            if score > best_score:
                best_score = score
                best_row = (cx, cy, fw, fh)

        if best_row is not None:
            prev_center = (best_row[0], best_row[1])
        results.append(best_row)

    return "yunet_onnx", results


def _detect_faces_fallback_haar(
    frames_bgr: Sequence[np.ndarray],
) -> tuple[str | None, list[tuple[float, float, float, float] | None]]:
    """
    Fallback face detector using `probe_and_align._detect_faces_haar` (pure-NumPy
    Viola-Jones on OpenCV 5.0). NEVER calls `cv2.CascadeClassifier` directly.
    """
    n = len(frames_bgr)
    if n == 0 or not HAAR_CASCADE_XML.is_file():
        return None, [None] * n
    try:
        import probe_and_align as _paa  # type: ignore

        stride = max(1, n // 24)
        sample_idxs = list(range(0, n, stride))
        gray_samples = [cv2.cvtColor(frames_bgr[i], cv2.COLOR_BGR2GRAY) for i in sample_idxs]
        method, boxes = _paa._detect_faces_haar(gray_samples, HAAR_CASCADE_XML)
        if not boxes:
            return None, [None] * n

        out: list[tuple[float, float, float, float] | None] = [None] * n
        for k, box in enumerate(boxes):
            if k >= len(sample_idxs):
                break
            x0, y0, x1, y1 = (float(v) for v in box)
            fw = max(4.0, x1 - x0)
            fh = max(4.0, y1 - y0)
            out[sample_idxs[k]] = (x0 + 0.5 * fw, y0 + 0.5 * fh, fw, fh)
        return (method or "haar_fallback"), out
    except Exception:
        return None, [None] * n


# ---------------------------------------------------------------------------
# Mode A: Background Planar Camera Motion (`bg_planar`)
# ---------------------------------------------------------------------------

def _track_bg_planar_motion(
    frames_bgr: Sequence[np.ndarray],
    face_boxes_analysis: np.ndarray,
    *,
    aw: int,
    ah: int,
    canvas_w: int,
    canvas_h: int,
    sample_hz: float,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Track Shi-Tomasi corners strictly outside the central face/torso box using
    `cv2.calcOpticalFlowPyrLK` + `cv2.estimateAffinePartial2D(RANSAC)` -> smoothed
    world-pinned `(bg_dx, bg_dy)` in canvas pixels.
    """
    n = len(frames_bgr)
    if n <= 1:
        return np.zeros(n, dtype=np.float64), np.zeros(n, dtype=np.float64)

    # Downscale grayscale slightly for ultra-fast LK flow (~0.4ms/frame)
    lk_scale = 0.5 if aw >= 320 else 1.0
    lw = max(80, int(round(aw * lk_scale)))
    lh = max(80, int(round(ah * lk_scale)))
    sx_to_canvas = float(canvas_w) / float(lw)
    sy_to_canvas = float(canvas_h) / float(lh)

    def _make_bg_mask(idx: int) -> np.ndarray:
        mask = np.full((lh, lw), 255, dtype=np.uint8)
        cx, cy, fw, fh = face_boxes_analysis[idx]
        cx_l, cy_l = cx * lk_scale, cy * lk_scale
        fw_l, fh_l = max(12.0, fw * lk_scale), max(12.0, fh * lk_scale)
        # Exclude head + torso column so subject body motion never leaks into bg_planar
        ex0 = max(0, int(math.floor(cx_l - 1.65 * fw_l)))
        ex1 = min(lw, int(math.ceil(cx_l + 1.65 * fw_l)))
        ey0 = max(0, int(math.floor(cy_l - 1.15 * fh_l)))
        ey1 = lh
        mask[ey0:ey1, ex0:ex1] = 0
        # Keep small outer border clean of codec edge artifacts
        b = 4
        mask[:b, :] = 0
        mask[-b:, :] = 0
        mask[:, :b] = 0
        mask[:, -b:] = 0
        return mask

    def _to_lk_gray(bgr: np.ndarray) -> np.ndarray:
        g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        if lw != aw or lh != ah:
            g = cv2.resize(g, (lw, lh), interpolation=cv2.INTER_AREA)
        return g

    def _seed_corners(gray_img: np.ndarray, mask: np.ndarray) -> np.ndarray | None:
        pts = cv2.goodFeaturesToTrack(
            gray_img,
            maxCorners=90,
            qualityLevel=0.015,
            minDistance=8,
            mask=mask,
            blockSize=5,
        )
        return pts

    lk_params = dict(
        winSize=(15, 15),
        maxLevel=3,
        criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 20, 0.03),
    )

    prev_gray = _to_lk_gray(frames_bgr[0])
    prev_pts = _seed_corners(prev_gray, _make_bg_mask(0))
    cum_dx = np.zeros(n, dtype=np.float64)
    cum_dy = np.zeros(n, dtype=np.float64)

    for i in range(1, n):
        cur_gray = _to_lk_gray(frames_bgr[i])
        cur_mask = _make_bg_mask(i)
        step_tx, step_ty = 0.0, 0.0

        if prev_pts is None or len(prev_pts) < 12:
            prev_pts = _seed_corners(prev_gray, _make_bg_mask(i - 1))

        if prev_pts is not None and len(prev_pts) >= 6:
            next_pts, status, _ = cv2.calcOpticalFlowPyrLK(prev_gray, cur_gray, prev_pts, None, **lk_params)
            if next_pts is not None and status is not None:
                st = status.reshape(-1) == 1
                good_prev = prev_pts[st].reshape(-1, 2)
                good_next = next_pts[st].reshape(-1, 2)
                # Keep only points staying inside valid background mask
                keep_bg = []
                for k_pt in range(len(good_next)):
                    px, py = int(round(good_next[k_pt, 0])), int(round(good_next[k_pt, 1]))
                    if 0 <= px < lw and 0 <= py < lh and cur_mask[py, px] > 0:
                        keep_bg.append(k_pt)
                if len(keep_bg) >= 5:
                    gp = good_prev[keep_bg]
                    gn = good_next[keep_bg]
                    mat, inliers = cv2.estimateAffinePartial2D(
                        gp,
                        gn,
                        method=cv2.RANSAC,
                        ransacReprojThreshold=2.5,
                        maxIters=200,
                        confidence=0.98,
                    )
                    if mat is not None and (inliers is None or int(inliers.sum()) >= 4):
                        tx = float(mat[0, 2])
                        ty = float(mat[1, 2])
                        # Reject micro subpixel noise on static tripod shots & extreme cut jumps
                        if abs(tx) < 0.22:
                            tx = 0.0
                        if abs(ty) < 0.22:
                            ty = 0.0
                        if abs(tx) <= 0.12 * lw and abs(ty) <= 0.12 * lh:
                            step_tx, step_ty = tx, ty
                    prev_pts = gn.reshape(-1, 1, 2).astype(np.float32)
                else:
                    prev_pts = None

        cum_dx[i] = cum_dx[i - 1] + step_tx * sx_to_canvas
        cum_dy[i] = cum_dy[i - 1] + step_ty * sy_to_canvas
        prev_gray = cur_gray
        if prev_pts is None or len(prev_pts) < 24:
            prev_pts = _seed_corners(cur_gray, cur_mask)

    # Zero-center around clip median & gently smooth
    cum_dx -= float(np.median(cum_dx))
    cum_dy -= float(np.median(cum_dy))
    sm = bidirectional_exp_smooth(
        [(float(cum_dx[i]), float(cum_dy[i])) for i in range(n)],
        sample_hz,
        tau=0.22,
    )
    if sm is not None:
        bg_dx = np.clip(sm[:, 0], -0.12 * canvas_w, 0.12 * canvas_w)
        bg_dy = np.clip(sm[:, 1], -0.06 * canvas_h, 0.06 * canvas_h)
    else:
        bg_dx = np.zeros(n, dtype=np.float64)
        bg_dy = np.zeros(n, dtype=np.float64)
    return bg_dx, bg_dy


# ---------------------------------------------------------------------------
# Public API: 3-Mode Spatial Motion Tracker + Slicer + FilmCraft Keyframe Builder
# ---------------------------------------------------------------------------

def extract_subject_motion_track(
    video_path: str | Path,
    *,
    canvas_wh: tuple[int, int] = (1080, 1920),
    sample_hz: float = 10.0,
    modes: Sequence[str] = DEFAULT_MODES,
    out_json: str | Path | None = None,
) -> dict[str, Any]:
    """
    Extract 3-mode spatial motion tracking telemetry from `video_path`:
      - `head_spring`: YuNet face detection + bidirectional exp smooth (tau=0.18) +
        2nd-order critically-damped spring (zeta=1.0, omega_n=14.0, gain_x=0.55, gain_y=0.20)
      - `hand_flank_anchors`: face-safe left/right flank anchors clamped inside 9:16 safe margins
      - `bg_planar`: Shi-Tomasi + PyrLK + RANSAC affine background drift `(bg_dx, bg_dy)`
    """
    t_start = time.perf_counter()
    vpath = Path(video_path).expanduser().resolve()
    if not vpath.is_file():
        raise FileNotFoundError(f"Video file not found: {vpath}")

    W, H = int(canvas_wh[0]), int(canvas_wh[1])
    hz = max(1.0, float(sample_hz))
    mode_set = {str(m).strip().lower() for m in modes}

    decoded, aw, ah, dur_s = _decode_analysis_frames(vpath, sample_hz=hz, analysis_w=288)
    if not decoded:
        raise RuntimeError(f"No video frames decoded from {vpath}")

    timestamps = [t for t, _ in decoded]
    frames_bgr = [bgr for _, bgr in decoded]
    n = len(frames_bgr)

    # 1. Face detection: OpenCV 5.0 YuNet primary, probe_and_align Haar fallback
    detector_name, raw_faces_a = _detect_faces_yunet(frames_bgr, aw, ah, YUNET_ONNX)
    valid_count = sum(1 for f in raw_faces_a if f is not None)
    if detector_name is None or valid_count == 0:
        fb_name, fb_faces = _detect_faces_fallback_haar(frames_bgr)
        fb_valid = sum(1 for f in fb_faces if f is not None)
        if fb_valid > valid_count:
            detector_name, raw_faces_a, valid_count = fb_name, fb_faces, fb_valid

    sx = float(W) / float(aw)
    sy = float(H) / float(ah)

    if valid_count > 0:
        sm_a = bidirectional_exp_smooth(raw_faces_a, hz, tau=DEFAULT_EXP_TAU)
        assert sm_a is not None
    else:
        detector_name = "default_center"
        sm_a = np.tile(np.array([0.50 * aw, 0.38 * ah, 0.22 * aw, 0.16 * ah], dtype=np.float64), (n, 1))

    # Map smoothed face track to canvas coordinates
    head_cx = sm_a[:, 0] * sx
    head_cy = sm_a[:, 1] * sy
    face_w = np.clip(sm_a[:, 2] * sx, 0.08 * W, 0.65 * W)
    face_h = np.clip(sm_a[:, 3] * sy, 0.06 * H, 0.48 * H)

    crown_y_arr = np.clip(head_cy - 0.85 * face_h, 0.04 * H, 0.75 * H)

    med_cx = float(np.median(head_cx))
    med_cy = float(np.median(head_cy))
    med_crown = float(np.median(crown_y_arr))
    med_fw = float(np.median(face_w))
    med_fh = float(np.median(face_h))

    # 2. Mode B (`head_spring`): 2nd-order critically damped spring with decoupled gains & safe clamp
    max_dx = 0.14 * float(W)
    max_dy = 0.05 * float(H)
    if "head_spring" in mode_set:
        raw_disp = np.column_stack(
            [
                DEFAULT_SPRING_GAIN_XY[0] * (head_cx - med_cx),
                DEFAULT_SPRING_GAIN_XY[1] * (head_cy - med_cy),
            ]
        )
        spring_disp = second_order_spring_filter(
            raw_disp,
            hz,
            zeta=DEFAULT_SPRING_ZETA,
            omega_n=DEFAULT_SPRING_OMEGA_N,
        )
        dx_arr = np.clip(spring_disp[:, 0], -max_dx, max_dx)
        dy_arr = np.clip(spring_disp[:, 1], -max_dy, max_dy)
    else:
        dx_arr = np.zeros(n, dtype=np.float64)
        dy_arr = np.zeros(n, dtype=np.float64)

    # 3. Mode A (`bg_planar`): Shi-Tomasi + PyrLK + RANSAC outside face/torso box
    if "bg_planar" in mode_set:
        bg_dx_arr, bg_dy_arr = _track_bg_planar_motion(
            frames_bgr,
            sm_a,
            aw=aw,
            ah=ah,
            canvas_w=W,
            canvas_h=H,
            sample_hz=hz,
        )
    else:
        bg_dx_arr = np.zeros(n, dtype=np.float64)
        bg_dy_arr = np.zeros(n, dtype=np.float64)

    # 4. Mode C (`hand_flank_anchors`): Safe left & right flank anchor points clamped to 9:16 safe margins
    x_min_safe = min(145.0, 0.14 * W)
    x_max_safe = max(x_min_safe, float(W) - min(165.0, 0.16 * W))
    y_max_safe = max(120.0, float(H) - min(320.0, 0.17 * H))

    samples: list[dict[str, Any]] = []
    for i in range(n):
        hcx = float(head_cx[i])
        hcy = float(head_cy[i])
        fw = float(face_w[i])
        fh = float(face_h[i])
        cr_y = float(crown_y_arr[i])

        if "hand_flank_anchors" in mode_set:
            y_min_safe = min(cr_y + min(120.0, 0.08 * H), y_max_safe)
            flank_y = float(np.clip(hcy + 0.95 * fh, y_min_safe, y_max_safe))
            lx = float(np.clip(hcx - 1.35 * fw, x_min_safe, x_max_safe))
            rx = float(np.clip(hcx + 1.35 * fw, x_min_safe, x_max_safe))
            # Enforce strict non-overlap with speaker face core
            face_left_guard = hcx - 0.82 * fw
            face_right_guard = hcx + 0.82 * fw
            if lx > face_left_guard:
                lx = max(x_min_safe, min(x_max_safe, face_left_guard))
            if rx < face_right_guard:
                rx = min(x_max_safe, max(x_min_safe, face_right_guard))
        else:
            flank_y = float(np.clip(med_cy + 0.95 * med_fh, med_crown + 120.0, y_max_safe))
            lx, rx = x_min_safe, x_max_safe

        samples.append(
            {
                "t": round(float(timestamps[i]), 4),
                "dx": round(float(dx_arr[i]), 2),
                "dy": round(float(dy_arr[i]), 2),
                "head_cx": round(hcx, 2),
                "head_cy": round(hcy, 2),
                "crown_y": round(cr_y, 2),
                "left_flank": [round(lx, 2), round(flank_y, 2)],
                "right_flank": [round(rx, 2), round(flank_y, 2)],
                "bg_dx": round(float(bg_dx_arr[i]), 2),
                "bg_dy": round(float(bg_dy_arr[i]), 2),
            }
        )

    elapsed_s = round(time.perf_counter() - t_start, 3)
    result: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "canvas": [W, H],
        "sample_hz": round(hz, 4),
        "duration_s": round(float(dur_s), 4),
        "detector": detector_name or "default_center",
        "modes": list(modes),
        "anchor_median": {
            "cx": round(med_cx, 2),
            "cy": round(med_cy, 2),
            "crown_y": round(med_crown, 2),
            "face_w": round(med_fw, 2),
            "face_h": round(med_fh, 2),
        },
        "stats": {
            "sample_count": n,
            "face_detect_ratio": round(valid_count / float(max(1, n)), 4),
            "dx_min": round(float(np.min(dx_arr)), 2),
            "dx_max": round(float(np.max(dx_arr)), 2),
            "dy_min": round(float(np.min(dy_arr)), 2),
            "dy_max": round(float(np.max(dy_arr)), 2),
            "bg_dx_min": round(float(np.min(bg_dx_arr)), 2),
            "bg_dx_max": round(float(np.max(bg_dx_arr)), 2),
            "bg_dy_min": round(float(np.min(bg_dy_arr)), 2),
            "bg_dy_max": round(float(np.max(bg_dy_arr)), 2),
            "elapsed_s": elapsed_s,
        },
        "samples": samples,
    }

    if out_json is not None:
        out_p = Path(out_json).expanduser().resolve()
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    return result


def slice_beat_track_samples(
    track_data: dict[str, Any],
    start_s: float,
    end_s: float,
) -> list[dict[str, Any]]:
    """
    Slice motion track samples inside `[start_s, end_s]` with `t_rel = round(t - start_s, 4)`.
    Falls back to nearest interpolated anchor if the beat falls between sample timestamps.
    """
    samples = track_data.get("samples") or []
    if not samples:
        return []

    s0 = float(start_s)
    s1 = max(s0, float(end_s))
    sliced: list[dict[str, Any]] = []
    for item in samples:
        t = float(item.get("t", 0.0))
        if s0 - 1e-6 <= t <= s1 + 1e-6:
            row = dict(item)
            row["t_rel"] = round(max(0.0, t - s0), 4)
            sliced.append(row)

    if not sliced:
        nearest = min(samples, key=lambda x: abs(float(x.get("t", 0.0)) - s0))
        row = dict(nearest)
        row["t"] = round(s0, 4)
        row["t_rel"] = 0.0
        sliced.append(row)

    return sliced


def build_fcproj_position_keyframes(
    track_data: dict[str, Any],
    start_s: float,
    end_s: float,
    *,
    base_xy: tuple[float, float] = (540.0, 960.0),
    gain_xy: tuple[float, float] = (0.55, 0.20),
    hz: float = 4.0,
) -> list[dict[str, Any]]:
    """
    Emit FilmCraft v17 `Vec2` Bezier position keyframes over `[start_s, end_s]`
    at `hz` (always anchored at exact `t_rel = 0` and `t_rel = end_s - start_s`).
    """
    s0 = float(start_s)
    s1 = max(s0, float(end_s))
    dur = max(0.0, s1 - s0)
    bx, by = float(base_xy[0]), float(base_xy[1])

    samples = track_data.get("samples") or []
    canvas = track_data.get("canvas") or [1080, 1920]
    W, H = float(canvas[0]), float(canvas[1])
    max_dx = 0.14 * W
    max_dy = 0.05 * H

    # Scale relative to the default spring gain baked into track `dx`/`dy` so default gain_xy=(0.55, 0.20) is 1:1
    scale_x = float(gain_xy[0]) / DEFAULT_SPRING_GAIN_XY[0] if DEFAULT_SPRING_GAIN_XY[0] > 0 else 1.0
    scale_y = float(gain_xy[1]) / DEFAULT_SPRING_GAIN_XY[1] if DEFAULT_SPRING_GAIN_XY[1] > 0 else 1.0

    # Build monotonic target relative timestamps at `hz`
    rate = max(0.5, float(hz))
    if dur <= 1e-4:
        rel_times = [0.0]
    else:
        n_steps = max(1, int(round(dur * rate)))
        rel_times = [round(dur * i / float(n_steps), 6) for i in range(n_steps + 1)]

    if not samples:
        return [
            {
                "time": int(round(tr * TICKS_PER_SEC)),
                "value": {"Vec2": {"x": round(bx, 2), "y": round(by, 2)}},
                "interp": "Bezier",
                "out_influence": BEZIER_INFLUENCE,
                "in_influence": BEZIER_INFLUENCE,
            }
            for tr in rel_times
        ]

    t_arr = np.array([float(s["t"]) for s in samples], dtype=np.float64)
    dx_arr = np.array([float(s.get("dx", 0.0)) for s in samples], dtype=np.float64)
    dy_arr = np.array([float(s.get("dy", 0.0)) for s in samples], dtype=np.float64)

    keyframes: list[dict[str, Any]] = []
    seen_ticks: set[int] = set()
    for tr in rel_times:
        ticks = max(0, int(round(tr * TICKS_PER_SEC)))
        if ticks in seen_ticks:
            continue
        seen_ticks.add(ticks)
        tq = s0 + tr
        dx_i = float(np.clip(np.interp(tq, t_arr, dx_arr) * scale_x, -max_dx, max_dx))
        dy_i = float(np.clip(np.interp(tq, t_arr, dy_arr) * scale_y, -max_dy, max_dy))
        keyframes.append(
            {
                "time": ticks,
                "value": {"Vec2": {"x": round(bx + dx_i, 2), "y": round(by + dy_i, 2)}},
                "interp": "Bezier",
                "out_influence": BEZIER_INFLUENCE,
                "in_influence": BEZIER_INFLUENCE,
            }
        )
    return keyframes


# ---------------------------------------------------------------------------
# Self-Test & CLI
# ---------------------------------------------------------------------------

def _make_synthetic_moving_subject_mp4(out_mp4: Path, *, duration_s: float = 2.0, fps: int = 20) -> Path:
    """Create a short synthetic vertical video with moving background texture + moving head/torso."""
    w, h = 360, 640
    n_frames = int(round(duration_s * fps))
    tmp_raw = out_mp4.with_suffix(".raw.bgr")
    rng = np.random.default_rng(9501)
    # Textured studio background with distinct corners for bg_planar LK tracking
    base_bg = np.full((h, w, 3), (42, 46, 54), dtype=np.uint8)
    for gy in range(28, h - 28, 36):
        for gx in range(20, w - 20, 36):
            shade = int(rng.integers(70, 145))
            cv2.rectangle(base_bg, (gx, gy), (gx + 10, gy + 10), (shade, shade + 6, shade + 12), -1)

    with tmp_raw.open("wb") as fh:
        for i in range(n_frames):
            u = i / float(max(1, n_frames - 1))
            bg_shift_x = int(round(8.0 * math.sin(2.0 * math.pi * u)))
            bg_shift_y = int(round(3.0 * math.cos(2.0 * math.pi * u)))
            frame = np.roll(np.roll(base_bg, bg_shift_x, axis=1), bg_shift_y, axis=0)
            cx = int(round(w * 0.50 + 28.0 * math.sin(2.0 * math.pi * u)))
            cy = int(round(h * 0.38 + 8.0 * math.sin(4.0 * math.pi * u)))
            cv2.ellipse(frame, (cx, h - 80), (95, 190), 0, 180, 360, (25, 28, 34), -1)
            cv2.ellipse(frame, (cx, cy), (40, 50), 0, 0, 360, (150, 175, 210), -1)
            # Facial features for detector clarity
            cv2.circle(frame, (cx - 14, cy - 8), 4, (30, 30, 35), -1)
            cv2.circle(frame, (cx + 14, cy - 8), 4, (30, 30, 35), -1)
            cv2.ellipse(frame, (cx, cy + 16), (12, 5), 0, 0, 180, (90, 80, 140), 2)
            fh.write(frame.tobytes())

    cmd = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-s",
        f"{w}x{h}",
        "-r",
        str(fps),
        "-i",
        str(tmp_raw),
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-pix_fmt",
        "yuv420p",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True, timeout=FFMPEG_TIMEOUT_S)
    tmp_raw.unlink(missing_ok=True)
    return out_mp4


def _run_self_test() -> int:
    print(f"[SELF-TEST] subject_motion_tracker v{VERSION} (cv2={cv2.__version__})...")
    assert hasattr(cv2, "FaceDetectorYN"), "OpenCV build missing cv2.FaceDetectorYN"
    assert YUNET_ONNX.is_file(), f"Missing vendored YuNet model: {YUNET_ONNX}"

    # 1. Verify bidirectional exp smooth & critically-damped spring math
    vals = [(0.0, 0.0), None, (10.0, 4.0), (20.0, 8.0), None, (0.0, 0.0)]
    sm = bidirectional_exp_smooth(vals, 10.0, tau=0.18)
    assert sm is not None and sm.shape == (6, 2) and not np.isnan(sm).any()
    sp = second_order_spring_filter(np.array([[0.0, 0.0], [100.0, 20.0], [100.0, 20.0], [100.0, 20.0]]), 10.0)
    assert sp.shape == (4, 2) and 0.0 < sp[1, 0] < 100.0 and sp[3, 0] > sp[1, 0]

    # 2. Verify full 3-mode extraction, slicing, and FilmCraft v17 Vec2 Bezier keyframes
    with tempfile.TemporaryDirectory(prefix="smt_v95_") as td:
        td_p = Path(td)
        mp4 = _make_synthetic_moving_subject_mp4(td_p / "synth.mp4", duration_s=2.0, fps=20)
        out_j = td_p / "track.json"
        track = extract_subject_motion_track(mp4, canvas_wh=(1080, 1920), sample_hz=10.0, out_json=out_j)
        assert out_j.is_file()
        assert track["schema_version"] == "9.5.0"
        assert track["canvas"] == [1080, 1920]
        assert len(track["samples"]) >= 15
        for k in ("cx", "cy", "crown_y", "face_w", "face_h"):
            assert k in track["anchor_median"]

        for s in track["samples"]:
            assert -0.14 * 1080 - 0.1 <= s["dx"] <= 0.14 * 1080 + 0.1
            assert -0.05 * 1920 - 0.1 <= s["dy"] <= 0.05 * 1920 + 0.1
            lx, ly = s["left_flank"]
            rx, ry = s["right_flank"]
            assert 145.0 - 0.1 <= lx <= 1080 - 165.0 + 0.1
            assert 145.0 - 0.1 <= rx <= 1080 - 165.0 + 0.1
            assert s["crown_y"] + 120.0 - 0.1 <= ly <= 1920 - 320.0 + 0.1
            assert ly == ry

        sl = slice_beat_track_samples(track, 0.4, 1.4)
        assert len(sl) >= 8 and abs(sl[0]["t_rel"]) <= 0.15

        kfs = build_fcproj_position_keyframes(track, 0.4, 1.4, base_xy=(540.0, 960.0), gain_xy=(0.55, 0.20), hz=4.0)
        assert len(kfs) == 5
        assert kfs[0]["time"] == 0
        assert kfs[-1]["time"] == int(round(1.0 * TICKS_PER_SEC))
        assert kfs[0]["interp"] == "Bezier"
        assert abs(kfs[0]["out_influence"] - BEZIER_INFLUENCE) < 1e-12
        assert "Vec2" in kfs[0]["value"] and "x" in kfs[0]["value"]["Vec2"] and "y" in kfs[0]["value"]["Vec2"]
        print(
            f"[PASS] Synthetic 3-mode track verified: samples={len(track['samples'])}, "
            f"bg_dx=[{track['stats']['bg_dx_min']}, {track['stats']['bg_dx_max']}], "
            f"kfs={len(kfs)}, elapsed={track['stats']['elapsed_s']}s"
        )

    print("[ALL PASS] subject_motion_tracker v9.5.0 self-test succeeded!")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="v10.0.0 OpenCV 5.0 Native 3-Mode Subject Motion Tracker")
    parser.add_argument("--video", type=str, help="Input video file (.mp4/.mov)")
    parser.add_argument("--out", type=str, default=None, help="Output track JSON path")
    parser.add_argument("--hz", type=float, default=10.0, help="Sampling frequency in Hz (default: 10.0)")
    parser.add_argument("--canvas-w", type=int, default=1080, help="Target canvas width (default: 1080)")
    parser.add_argument("--canvas-h", type=int, default=1920, help="Target canvas height (default: 1920)")
    parser.add_argument(
        "--modes",
        type=str,
        default="head_spring,hand_flank_anchors,bg_planar",
        help="Comma-separated tracking modes",
    )
    parser.add_argument("--self-test", action="store_true", help="Run automated self-tests")
    args = parser.parse_args(argv)

    if args.self_test:
        return _run_self_test()
    if not args.video:
        parser.error("--video is required unless --self-test is passed.")

    modes = tuple(m.strip() for m in args.modes.split(",") if m.strip())
    res = extract_subject_motion_track(
        args.video,
        canvas_wh=(args.canvas_w, args.canvas_h),
        sample_hz=args.hz,
        modes=modes,
        out_json=args.out,
    )
    summary = {
        "status": "ok",
        "schema_version": res["schema_version"],
        "detector": res["detector"],
        "duration_s": res["duration_s"],
        "anchor_median": res["anchor_median"],
        "stats": res["stats"],
        "out": args.out,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
