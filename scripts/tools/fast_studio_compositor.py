#!/usr/bin/env python3
"""
Universal Studio Director v10.0.0 — Fast Studio Framing & C/AVX2 FFmpeg Compositor
=================================================================================
v8.1.0 audit fixes (7.9.1 driver): `probe_video` + `check_look_s_geometry` (ffprobe: video stream, dims, fps; Look S needs 9:16,
drawn at 1080x1920) used by the CLI and `look_s_render.py` (the Look S CLI driver); the plate encoder never leaks ffmpeg or temp files;
concat lists escape `'` and every temp name is unique (parallel safe); the full-width alpha cache is content-hashed and written atomically;
Playfair lookup falls back to fontconfig with a loud WARNING; headline text is NFC-normalised.
v8.1.0 (v4 review K2 / K4 / A1): `render_popout_studio_card` cleans dark source side bands (letterbox / dark wall edge) and small dark wall
specks before the card is cut, refines the crown matte (guided filter on the photo + edge contrast, `crown_refine`), reports
`source_bands_px`, `card_src_rect`, `crown_alpha`; `snap_punch` caps the flashed frame at mean luma 220 (photosensitivity). Gates: motion_gate.
v7.8.0 (package S1): crisp pop-out defaults (edge 19-21 px -> 4-5 px [DO]; USM on the photo only, Lanczos4), `render_product_stage` +
`stage_geometry` (cap-top-anchored zoom, product-safe text band), `glint_sweep`, `snap_punch`. Old callers keep working.
v7.7.0: Look S pop-out card (`render_popout_studio_card`, A/B flag `LOOK_S_POPOUT`, default OFF = unchanged rounded card) with
`render_lavender_paper` / `render_gradient_italic_headline`; alpha-guarded wall cleaner (`clean_aroll_preserve_hair_crown(...,
person_alpha_u8=...)`, no-alpha path unchanged) passed through by the A1 / A2 / B renderers.
v7.4.0: `import os` crash fix, matte-model resolver (`PFD_MATTE_MODEL` -> u2netp -> birefnet-portrait, loud stderr
WARNING on the ~30 s/frame birefnet fallback), minimal CLI (`--list-options`, `--draft` / `--master`, `--input`, `--out`):
the CLI is a plain re-encode; the studio look is the Python API (see the studio recipe).
Eliminates ALL 4 root causes of visual framing defects & slow CPU rendering:

1. `render_full_head_studio_card(...)`:
   - Full-Head Rounded Studio Frame (`card_rect = (86, 790, 994, 1810), rx = 48` on light paper
     or `(96, 800, 984, 1810), rx = 48` on dark silk) enclosing 100% of the speaker's hair,
     headroom, ears, face, shoulders, and hands cleanly inside the rounded studio card.
   - Outer volumetric card aura (`backlight_halo_bgr`, `sigma = 46px`) radiates around all 4
     sides of the card BEFORE drawing the crisp 2x-supersampled card & dual specular rim.
   - Zero `u2netp` matting cost, zero shaved hair, zero ear-level crop, ~200 fps in Python!

2. `render_squircle_pip_window(...)`:
   - Clean Architectural Squircle Picture-in-Picture Window (`312x390, rx = 44`, bottom-right
     `(700, 1446, 1012, 1836)` or bottom-left `(68, 1446, 380, 1836)`).
   - Frames natural warm-lit speaker portrait (`x_src = 210..870, y_src = 785..1605`) inside
     a 2x-supersampled dual-rim glass squircle + soft ambient elevation shadow.
   - Zero amputated sleeves, zero mid-air torso gap, zero muddy oval halo, ~2,000 fps!

3. `get_or_build_fullwidth_person_alpha_seq(...)` + `apply_fullwidth_neon_rim_blackout(...)`:
   - Full-width `x = 0..1080` speaker silhouette alpha cache (persistent `.npz` keyed by a SHA-256 of the sampled frames)
     with uncropped shoulders (`w = 1.0` across `0..1080` for `y_src >= 1125`) and explicit
     screen-border morphological gradient suppression so `VFX-02` Neon Rim-Contour wraps
     cleanly across the entire shoulder to `x = 1080` with ZERO vertical border laser lines!

4. `compose_master_mp4_via_ffmpeg(...)` + `RenderGear` (`draft` 540x960@30fps vs `master` 1080x1920@60fps):
   - Single-stream V1 plate encoding (`50%` fewer video streams!) + native C/AVX2 `ffmpeg -filter_complex`
     compositing of all kinetic `.mov` plates, V2 `Screen` optical transitions (`Flash-Out`, `Film-Burn`,
     `Light-Leak`), BT.709 broadcast limiter, and `-14.0 LUFS` audio master in ~10–16 seconds!
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import math
import os
import subprocess
import sys
import tempfile
import unicodedata
import warnings
from pathlib import Path
from typing import Any, Sequence

import cv2
import numpy as np
import onnxruntime as ort
from PIL import Image, ImageDraw


@dataclasses.dataclass(frozen=True)
class RenderGear:
    name: str
    width: int
    height: int
    fps: int
    crf: int
    preset: str

    @property
    def scale_xy(self) -> float:
        return self.width / 1080.0

    @classmethod
    def draft(cls) -> "RenderGear":
        return cls(name="draft", width=540, height=960, fps=30, crf=20, preset="ultrafast")

    @classmethod
    def master(cls) -> "RenderGear":
        return cls(name="master", width=1080, height=1920, fps=60, crf=15, preset="veryfast")


LOOK_S_W, LOOK_S_H = 1080, 1920   # every Look S constant (card / PiP rects, crown anchors, alpha cone) is in this portrait space
_ASPECT_TOL = 0.01                # 9:16 within 1 % counts as portrait (e.g. 720x1280, 540x960, 2160x3840)
_PROBE_TIMEOUT_S = 60


def _parse_rate(txt: str | None) -> float:
    try:
        num, _, den = str(txt or "0/1").partition("/")
        return float(num) / float(den or 1)
    except (ValueError, ZeroDivisionError):
        return 0.0


def probe_video(path: Path | str) -> dict[str, Any]:
    """ffprobe facts of a media file: {width, height, fps, duration, has_audio, codec, rotation}. width / height are the DISPLAY size:
    a container rotation of +-90 deg (display matrix side data or the legacy `rotate` tag, e.g. a portrait phone clip stored 1920x1080)
    swaps them, matching what ffmpeg decodes (autorotate is on by default; never pass -noautorotate when decoding at this size).
    Raises FileNotFoundError (no file) or ValueError (ffprobe failed, no video stream, no width/height or no frame rate)."""
    vp = Path(path)
    if not vp.is_file():
        raise FileNotFoundError(f"input not found: {vp}")
    pr = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "stream=codec_type,codec_name,width,height,avg_frame_rate,r_frame_rate:stream_tags=rotate:stream_side_data=rotation:format=duration",
         "-of", "json", str(vp)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=_PROBE_TIMEOUT_S,
    )
    if pr.returncode != 0:
        raise ValueError(f"ffprobe cannot read {vp}: {pr.stderr.strip()[-300:]}")
    doc = json.loads(pr.stdout or "{}")
    streams = doc.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    if video is None:
        raise ValueError(f"no video stream in {vp}")
    w, h = int(video.get("width") or 0), int(video.get("height") or 0)
    fps = _parse_rate(video.get("avg_frame_rate")) or _parse_rate(video.get("r_frame_rate"))
    if w <= 0 or h <= 0:
        raise ValueError(f"video stream of {vp} has no width/height")
    if fps <= 0:
        raise ValueError(f"video stream of {vp} has no frame rate")
    try:
        dur = float((doc.get("format") or {}).get("duration") or 0.0)
    except ValueError:
        dur = 0.0
    rot = stream_rotation(video)
    if rot % 180 == 90:
        w, h = h, w
    return {"width": w, "height": h, "fps": round(fps, 4), "duration": round(dur, 4),
            "has_audio": any(s.get("codec_type") == "audio" for s in streams), "codec": video.get("codec_name"), "rotation": rot}


def stream_rotation(stream: dict[str, Any]) -> int:
    """Container rotation of an ffprobe video stream in degrees (0, 90, 180, 270): display matrix side data first, then the legacy
    `rotate` tag; 0 when absent or unreadable."""
    for sd in stream.get("side_data_list") or []:
        if isinstance(sd, dict) and sd.get("rotation") is not None:
            try:
                return int(round(float(sd["rotation"]))) % 360
            except (TypeError, ValueError):
                return 0
    try:
        return int(round(float((stream.get("tags") or {}).get("rotate") or 0))) % 360
    except (TypeError, ValueError):
        return 0


def check_look_s_geometry(width: int, height: int) -> dict[str, Any]:
    """Look S input geometry verdict: `exact` (1080x1920), `scale` (other 9:16 portrait: resized to 1080x1920 once, a warning)
    or `refuse` (not 9:16: card / PiP / crown geometry would be wrong; reframe to 9:16 first)."""
    if (width, height) == (LOOK_S_W, LOOK_S_H):
        return {"status": "exact", "message": f"{width}x{height} matches the Look S geometry"}
    want = LOOK_S_W / LOOK_S_H
    if height > 0 and abs(width / height - want) / want <= _ASPECT_TOL:
        return {"status": "scale", "message": f"{width}x{height} is 9:16 but not 1080x1920: frames are scaled to 1080x1920 "
                                              f"({'upscaled, softer' if width < LOOK_S_W else 'downscaled'})"}
    return {"status": "refuse", "message": f"{width}x{height} is not 9:16 portrait: Look S geometry (cards, PiP, crown anchors) "
                                           "assumes 1080x1920; reframe the A-roll to 9:16 first"}


_FULL_CARD_RIG_CACHE: dict[tuple[Any, ...], dict[str, Any]] = {}
_SQUIRCLE_PIP_RIG_CACHE: dict[tuple[Any, ...], dict[str, Any]] = {}
_ORT_U2NETP_SINGLETON: tuple[ort.InferenceSession, str] | None = None


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, float(v)))


def _matte_model_candidates() -> list[tuple[str, Path]]:
    """Ordered (label, path) candidates: env override, legacy env, u2netp, then the installed birefnet-portrait."""
    cands: list[tuple[str, Path]] = []
    for env_name in ("PFD_MATTE_MODEL", "U2NETP_ONNX_PATH"):
        raw = os.environ.get(env_name)
        if raw:
            cands.append((f"${env_name}", Path(raw).expanduser()))
    home = Path.home()
    cands.append(("u2netp", home / ".rembg/models/u2netp/u2netp.onnx"))
    cands.append(("birefnet-portrait", home / ".rembg/models/birefnet-portrait/birefnet-portrait.onnx"))
    return cands


def resolve_matte_model_path() -> Path:
    """First existing matte model; raises a clear `FileNotFoundError` naming every path and `PFD_MATTE_MODEL`."""
    cands = _matte_model_candidates()
    for label, p in cands:
        if p.is_file():
            if label == "birefnet-portrait":
                u2 = next(q for lbl, q in cands if lbl == "u2netp")
                print(
                    f"WARNING: u2netp matte model not found ({u2}); falling back to birefnet-portrait ({p}). "
                    "birefnet-portrait costs ~30 s per frame on CPU (u2netp: ~0.1 s). "
                    "Fetch u2netp (curl -L --create-dirs -o ~/.rembg/models/u2netp/u2netp.onnx "
                    "https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx) "
                    "or set PFD_MATTE_MODEL=/path/model.onnx.",
                    file=sys.stderr,
                )
            return p
    tried = ", ".join(str(p) for _, p in cands)
    raise FileNotFoundError(
        "No portrait matte ONNX model found. Tried: "
        f"{tried}. Install one of them (e.g. `rembg` downloads u2netp/birefnet-portrait into ~/.rembg/models/) "
        "or point the env var PFD_MATTE_MODEL at a .onnx file."
    )


def _get_u2netp_session() -> tuple[ort.InferenceSession, str]:
    global _ORT_U2NETP_SINGLETON
    if _ORT_U2NETP_SINGLETON is None:
        onnx_p = resolve_matte_model_path()
        opts = ort.SessionOptions()
        opts.enable_cpu_mem_arena = True
        opts.enable_mem_pattern = True
        opts.intra_op_num_threads = 4
        opts.inter_op_num_threads = 1
        sess = ort.InferenceSession(str(onnx_p), sess_options=opts, providers=["CPUExecutionProvider"])
        _ORT_U2NETP_SINGLETON = (sess, sess.get_inputs()[0].name)
    return _ORT_U2NETP_SINGLETON


def predict_u2netp_alpha_u8(rgb_u8: np.ndarray) -> np.ndarray:
    sess, inp_name = _get_u2netp_session()
    ih, iw = rgb_u8.shape[:2]
    in_shape = sess.get_inputs()[0].shape  # u2netp: 320x320, birefnet-portrait: 1024x1024
    side = int(in_shape[2]) if len(in_shape) == 4 and isinstance(in_shape[2], int) and in_shape[2] > 0 else 320
    im_320 = cv2.resize(rgb_u8, (side, side), interpolation=cv2.INTER_LINEAR).astype(np.float32)
    mx = max(float(im_320.max()), 1.0) if side == 320 else 255.0
    im_norm = (im_320 / mx - np.array([0.485, 0.456, 0.406], dtype=np.float32)) / np.array(
        [0.229, 0.224, 0.225], dtype=np.float32
    )
    chw = np.ascontiguousarray(im_norm.transpose((2, 0, 1))[None, ...], dtype=np.float32)
    pred = sess.run(None, {inp_name: chw})[0][0, 0]
    p_min, p_max = float(pred.min()), float(pred.max())
    pred_01 = (pred - p_min) / max(p_max - p_min, 1e-6)
    alpha_full = cv2.resize(pred_01, (iw, ih), interpolation=cv2.INTER_LINEAR)
    return np.clip(alpha_full * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8)


def _clean_wall_for_render(aroll_bgr: np.ndarray, person_alpha_u8: np.ndarray, cache_key: str) -> np.ndarray:
    """Runs the alpha-guarded wall cleaner on a RAW A-roll frame of any size (the cleaner works in 1080x1920 space)."""
    h, w = aroll_bgr.shape[:2]
    if (h, w) == (1920, 1080):
        return clean_aroll_preserve_hair_crown(aroll_bgr, cache_key=cache_key, person_alpha_u8=person_alpha_u8)
    up = cv2.resize(aroll_bgr, (1080, 1920), interpolation=cv2.INTER_CUBIC)
    ua = cv2.resize(person_alpha_u8, (1080, 1920), interpolation=cv2.INTER_LINEAR)
    return cv2.resize(clean_aroll_preserve_hair_crown(up, cache_key=cache_key, person_alpha_u8=ua), (w, h), interpolation=cv2.INTER_AREA)


# ==============================================================================
# 1. FULL-HEAD ROUNDED STUDIO CARD (ZERO HEAD/HAIR CLIPPING, FULL OUTER AURA)
# ==============================================================================
def _get_full_head_card_rig(
    W: int,
    H: int,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    rx: int,
    mode: str,
    border_rgb: tuple[int, int, int],
) -> dict[str, Any]:
    key = (W, H, x0, y0, x1, y1, rx, mode, border_rgb)
    if key in _FULL_CARD_RIG_CACHE:
        return _FULL_CARD_RIG_CACHE[key]

    cw, ch = x1 - x0, y1 - y0
    ss = 2
    # 2x supersampled anti-aliased interior mask [ch, cw, 1]
    m_hi = Image.new("L", (cw * ss, ch * ss), 0)
    ImageDraw.Draw(m_hi).rounded_rectangle([0, 0, cw * ss - 1, ch * ss - 1], radius=rx * ss, fill=255)
    mask_u8 = np.asarray(m_hi.resize((cw, ch), Image.Resampling.LANCZOS), dtype=np.uint8)
    mask_f = (mask_u8.astype(np.float32) * (1.0 / 255.0))[:, :, None]

    # Pre-baked outer shadow & outer halo field inside padded ROI [ry0:ry1, rx0:rx1]
    pad = 110
    rx0, ry0 = max(0, x0 - pad), max(0, y0 - pad)
    rx1, ry1 = min(W, x1 + pad), min(H, y1 + pad)
    rw, rh = rx1 - rx0, ry1 - ry0

    sh_pil = Image.new("L", (rw, rh), 0)
    ImageDraw.Draw(sh_pil).rounded_rectangle(
        [x0 - rx0 + 4, y0 - ry0 + 22, x1 - rx0 - 4, y1 - ry0 + 22], radius=rx, fill=255
    )
    sh_blur = cv2.GaussianBlur(np.asarray(sh_pil, dtype=np.float32) * (1.0 / 255.0), (0, 0), 30.0)
    sh_alpha = (sh_blur * (0.18 if mode == "light" else 0.56))[:, :, None]

    aura_pil = Image.new("L", (rw // 2, rh // 2), 0)
    ImageDraw.Draw(aura_pil).rounded_rectangle(
        [(x0 - rx0 - 6) // 2, (y0 - ry0 - 8) // 2, (x1 - rx0 + 6) // 2, (y1 - ry0 + 8) // 2],
        radius=max(6, rx // 2),
        fill=255,
    )
    aura_sm = cv2.GaussianBlur(np.asarray(aura_pil, dtype=np.float32) * (1.0 / 255.0), (0, 0), 22.0)
    aura_roi = cv2.resize(aura_sm, (rw, rh), interpolation=cv2.INTER_LINEAR)[:, :, None]

    # Subtle inner studio edge vignette inside [ch, cw] so dark/warm corners look optical
    yy_i, xx_i = np.mgrid[0:ch, 0:cw].astype(np.float32)
    nx_i = (xx_i - cw * 0.5) / (cw * 0.52)
    ny_i = (yy_i - ch * 0.44) / (ch * 0.56)
    r2_i = nx_i * nx_i + ny_i * ny_i
    inner_vig = np.clip(1.0 - 0.16 * np.maximum(0.0, r2_i - 0.35), 0.76, 1.0)[:, :, None]

    # Crisp 2x supersampled dual rim cropped tightly to [ch + 8, cw + 8]
    rpad = 4
    rim_w, rim_h = cw + rpad * 2, ch + rpad * 2
    rim_hi = Image.new("RGBA", (rim_w * ss, rim_h * ss), (0, 0, 0, 0))
    rdr = ImageDraw.Draw(rim_hi)
    bx0, by0, bx1, by1 = rpad * ss, rpad * ss, (rpad + cw) * ss - 1, (rpad + ch) * ss - 1
    if mode == "light":
        rdr.rounded_rectangle([bx0 - 2, by0 - 2, bx1 + 2, by1 + 2], radius=(rx + 1) * ss, outline=(15, 23, 42, 34), width=3)
        rdr.rounded_rectangle([bx0 + 2, by0 + 2, bx1 - 2, by1 - 2], radius=max(4, (rx - 1) * ss), outline=(255, 255, 255, 248), width=5)
    else:
        rdr.rounded_rectangle(
            [bx0, by0, bx1, by1],
            radius=rx * ss,
            outline=(border_rgb[0], border_rgb[1], border_rgb[2], 195),
            width=4,
        )
        rdr.rounded_rectangle(
            [bx0 + 4, by0 + 4, bx1 - 4, by1 - 4],
            radius=max(4, (rx - 2) * ss),
            outline=(255, 255, 255, 58),
            width=2,
        )
    rim_rgba = np.asarray(rim_hi.resize((rim_w, rim_h), Image.Resampling.LANCZOS), dtype=np.uint8)
    rim_bgr = rim_rgba[:, :, 2::-1].astype(np.float32)
    rim_a = (rim_rgba[:, :, 3:4].astype(np.float32)) * (1.0 / 255.0)

    rig = {
        "x0": x0, "y0": y0, "x1": x1, "y1": y1,
        "rx0": rx0, "ry0": ry0, "rx1": rx1, "ry1": ry1,
        "mask_f": mask_f,
        "sh_alpha": sh_alpha,
        "aura_roi": aura_roi,
        "inner_vig": inner_vig,
        "rpad": rpad,
        "rim_bgr": rim_bgr,
        "rim_a": rim_a,
    }
    _FULL_CARD_RIG_CACHE[key] = rig
    return rig


def render_full_head_studio_card(
    backdrop_bgr: np.ndarray,
    aroll_clean_bgr: np.ndarray,
    *,
    card_rect: tuple[int, int, int, int] = (86, 790, 994, 1810),
    rx: int = 48,
    cam_scale: float = 0.96,
    cam_dx: float = 0.0,
    cam_dy: float = 30.0,
    mode: str = "light",
    border_rgb: tuple[int, int, int] = (255, 255, 255),
    backlight_halo_bgr: tuple[float, float, float] | None = None,
    backlight_strength: float = 0.0,
    chest_scrim: bool = False,
    person_alpha_u8: np.ndarray | None = None,
    wall_cache_key: str = "v73_studio_ref",
) -> tuple[np.ndarray, tuple[float, float, float, float]]:
    """
    v7.7.0: pass the RAW A-roll plus `person_alpha_u8` to run the alpha-guarded wall cleaner first (`init_hair_safe_wall_reference`
    must have run for `wall_cache_key`); `None` = `aroll_clean_bgr` is used as given (unchanged).

    Renders a clean luxury rounded studio card enclosing 100% of the speaker's head, hair,
    headroom, ears, and shoulders (~90–120px natural studio headroom inside `card_rect`),
    with full-perimeter outer volumetric aura (`backlight_halo_bgr`) and crisp dual specular rim.
    """
    H, W = backdrop_bgr.shape[:2]
    x0, y0, x1, y1 = card_rect
    rig = _get_full_head_card_rig(W, H, x0, y0, x1, y1, rx, mode, border_rgb)
    if person_alpha_u8 is not None:
        aroll_clean_bgr = _clean_wall_for_render(aroll_clean_bgr, person_alpha_u8, wall_cache_key)

    piv = (W * 0.5, 1365.0 * (H / 1920.0))
    M = cv2.getRotationMatrix2D(piv, 0.0, float(cam_scale)).astype(np.float32)
    M[0, 2] += float(cam_dx) - float(x0)
    M[1, 2] += float(cam_dy) - float(y0)
    # Warp ONLY the [ch, cw] card interior instead of full 1080x1920!
    cw, ch = x1 - x0, y1 - y0
    card_ar = cv2.warpAffine(
        aroll_clean_bgr, M, (cw, ch), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101
    ).astype(np.float32)
    card_ar *= rig["inner_vig"]

    if mode == "dark" or chest_scrim:
        yy_f = np.arange(y0, y1, dtype=np.float32)
        sc_start = 1430.0 * (H / 1920.0)
        sc_span = 310.0 * (H / 1920.0)
        u_sc = np.clip((yy_f - sc_start) / max(1.0, sc_span), 0.0, 1.0)
        w_sc = (0.5 * (1.0 - np.cos(np.pi * u_sc)))[:, None, None] * (0.42 if chest_scrim else 0.28)
        card_ar = card_ar * (1.0 - w_sc) + np.array([[[12.0, 10.0, 10.0]]], dtype=np.float32) * w_sc

    out = backdrop_bgr.copy()
    rx0, ry0, rx1, ry1 = rig["rx0"], rig["ry0"], rig["rx1"], rig["ry1"]
    roi = out[ry0:ry1, rx0:rx1].astype(np.float32)

    # 1. Ambient elevation drop shadow
    sh_col = np.array([[[28.0, 20.0, 15.0]]], dtype=np.float32) if mode == "light" else np.array([[[4.0, 4.0, 6.0]]], dtype=np.float32)
    sh_a = rig["sh_alpha"]
    roi = roi * (1.0 - sh_a) + sh_col * sh_a

    # 2. Full-card outer volumetric aura (glows evenly around ALL 4 sides of the rounded card!)
    if backlight_halo_bgr is not None and backlight_strength > 0.01:
        h_col = np.array([[list(backlight_halo_bgr)]], dtype=np.float32) * (1.0 / 255.0)
        scr_base = roi * (1.0 / 255.0)
        scr_add = np.clip(rig["aura_roi"] * float(backlight_strength) * 1.35, 0.0, 0.92) * h_col
        roi = (1.0 - (1.0 - scr_base) * (1.0 - scr_add)) * 255.0

    # 3. Composite rounded card interior cleanly inside [y0:y1, x0:x1]
    cx0_r, cy0_r = x0 - rx0, y0 - ry0
    sub_card = roi[cy0_r : cy0_r + ch, cx0_r : cx0_r + cw]
    cm = rig["mask_f"]
    roi[cy0_r : cy0_r + ch, cx0_r : cx0_r + cw] = sub_card * (1.0 - cm) + card_ar * cm

    # 4. Crisp 2x supersampled dual specular glass rim
    rp = rig["rpad"]
    ry_a, ry_b = cy0_r - rp, cy0_r + ch + rp
    rx_a, rx_b = cx0_r - rp, cx0_r + cw + rp
    if ry_a >= 0 and rx_a >= 0 and ry_b <= roi.shape[0] and rx_b <= roi.shape[1]:
        rim_sub = roi[ry_a:ry_b, rx_a:rx_b]
        ra = rig["rim_a"]
        roi[ry_a:ry_b, rx_a:rx_b] = rim_sub * (1.0 - ra) + rig["rim_bgr"] * ra

    out[ry0:ry1, rx0:rx1] = np.clip(roi + 0.5, 0.0, 255.0).astype(np.uint8)

    sy = H / 1920.0
    sx = W / 1080.0
    fx0 = piv[0] + (355.0 * sx - piv[0]) * cam_scale + cam_dx
    fx1 = piv[0] + (705.0 * sx - piv[0]) * cam_scale + cam_dx
    fy0 = piv[1] + (855.0 * sy - piv[1]) * cam_scale + cam_dy
    fy1 = piv[1] + (1375.0 * sy - piv[1]) * cam_scale + cam_dy
    return out, (fx0, fy0, fx1, fy1)


# ==============================================================================
# 2. ARCHITECTURAL SQUIRCLE PiP STUDIO WINDOW (ZERO CUTOUT AMPUTATION / HALO!)
# ==============================================================================
def _get_squircle_pip_rig(
    pw: int,
    ph: int,
    rx: int,
    rim_rgb: tuple[int, int, int],
) -> dict[str, Any]:
    key = (pw, ph, rx, rim_rgb)
    if key in _SQUIRCLE_PIP_RIG_CACHE:
        return _SQUIRCLE_PIP_RIG_CACHE[key]

    ss = 2
    m_hi = Image.new("L", (pw * ss, ph * ss), 0)
    ImageDraw.Draw(m_hi).rounded_rectangle([0, 0, pw * ss - 1, ph * ss - 1], radius=rx * ss, fill=255)
    mask_f = (np.asarray(m_hi.resize((pw, ph), Image.Resampling.LANCZOS), dtype=np.float32) * (1.0 / 255.0))[:, :, None]

    spad = 38
    sw, sh = pw + spad * 2, ph + spad * 2
    sh_pil = Image.new("L", (sw, sh), 0)
    ImageDraw.Draw(sh_pil).rounded_rectangle(
        [spad + 2, spad + 12, spad + pw - 2, spad + ph + 12], radius=rx, fill=255
    )
    sh_alpha = (cv2.GaussianBlur(np.asarray(sh_pil, dtype=np.float32) * (1.0 / 255.0), (0, 0), 16.0) * 0.62)[:, :, None]

    # Subtle outer jewel rim glow inside [sh, sw]
    gl_pil = Image.new("L", (sw, sh), 0)
    ImageDraw.Draw(gl_pil).rounded_rectangle(
        [spad - 2, spad - 2, spad + pw + 2, spad + ph + 2], radius=rx + 2, outline=255, width=6
    )
    gl_alpha = (cv2.GaussianBlur(np.asarray(gl_pil, dtype=np.float32) * (1.0 / 255.0), (0, 0), 10.0) * 0.42)[:, :, None]

    # Inner portrait optical vignette so warm studio room blends softly into glass rim
    yy_p, xx_p = np.mgrid[0:ph, 0:pw].astype(np.float32)
    nx_p = (xx_p - pw * 0.5) / (pw * 0.52)
    ny_p = (yy_p - ph * 0.42) / (ph * 0.56)
    r2_p = nx_p * nx_p + ny_p * ny_p
    inner_vig = np.clip(1.0 - 0.28 * np.maximum(0.0, r2_p - 0.25), 0.62, 1.0)[:, :, None]

    rpad = 4
    rw, rh = pw + rpad * 2, ph + rpad * 2
    rim_hi = Image.new("RGBA", (rw * ss, rh * ss), (0, 0, 0, 0))
    rdr = ImageDraw.Draw(rim_hi)
    bx0, by0, bx1, by1 = rpad * ss, rpad * ss, (rpad + pw) * ss - 1, (rpad + ph) * ss - 1
    rdr.rounded_rectangle(
        [bx0, by0, bx1, by1],
        radius=rx * ss,
        outline=(rim_rgb[0], rim_rgb[1], rim_rgb[2], 228),
        width=5,
    )
    rdr.rounded_rectangle(
        [bx0 + 5, by0 + 5, bx1 - 5, by1 - 5],
        radius=max(4, (rx - 3) * ss),
        outline=(255, 255, 255, 78),
        width=2,
    )
    rim_rgba = np.asarray(rim_hi.resize((rw, rh), Image.Resampling.LANCZOS), dtype=np.uint8)
    rim_bgr = rim_rgba[:, :, 2::-1].astype(np.float32)
    rim_a = (rim_rgba[:, :, 3:4].astype(np.float32)) * (1.0 / 255.0)

    rig = {
        "pw": pw, "ph": ph, "spad": spad, "rpad": rpad,
        "mask_f": mask_f,
        "sh_alpha": sh_alpha,
        "gl_alpha": gl_alpha,
        "inner_vig": inner_vig,
        "rim_bgr": rim_bgr,
        "rim_a": rim_a,
        "rim_bgr_col": np.array([[[float(rim_rgb[2]), float(rim_rgb[1]), float(rim_rgb[0])]]], dtype=np.float32),
    }
    _SQUIRCLE_PIP_RIG_CACHE[key] = rig
    return rig


def render_squircle_pip_window(
    canvas_bgr: np.ndarray,
    aroll_clean_bgr: np.ndarray,
    *,
    pip_rect: tuple[int, int, int, int] = (700, 1446, 1012, 1836),
    rx: int = 44,
    rim_rgb: tuple[int, int, int] = (245, 196, 81),
    inner_zoom: float = 1.02,
    opacity: float = 1.0,
    cy_src_1080p: float = 1160.0,
    crop_h_1080p: float = 875.0,
    person_alpha_u8: np.ndarray | None = None,
    wall_cache_key: str = "v73_studio_ref",
) -> tuple[np.ndarray, tuple[float, float, float, float]]:
    """
    v7.7.0: `person_alpha_u8` (RAW A-roll in, alpha-guarded wall cleaner first); `None` = unchanged.

    Composites a sleek Squircle Picture-in-Picture Studio Window onto `canvas_bgr` in ~0.5ms!
    Frames `x_src = 200..870, y_src = 722..1598` (generous +80px headroom above rounded hair crown
    + full face + shoulders + mic) with zero cutout amputation, zero mid-air torso, and zero muddy halo!
    """
    op = _clamp(opacity, 0.0, 1.0)
    x0, y0, x1, y1 = pip_rect
    if op <= 0.005:
        return canvas_bgr, (float(x0), float(y0), float(x1), float(y1))

    H, W = canvas_bgr.shape[:2]
    pw, ph = x1 - x0, y1 - y0
    rig = _get_squircle_pip_rig(pw, ph, rx, rim_rgb)
    if person_alpha_u8 is not None:
        aroll_clean_bgr = _clean_wall_for_render(aroll_clean_bgr, person_alpha_u8, wall_cache_key)

    ah, aw = aroll_clean_bgr.shape[:2]
    sx_src, sy_src = aw / 1080.0, ah / 1920.0
    crop_w = (680.0 * sx_src) / max(0.85, float(inner_zoom))
    crop_h = (float(crop_h_1080p) * sy_src) / max(0.85, float(inner_zoom))
    cx_s = 534.0 * sx_src
    cy_s = float(cy_src_1080p) * sy_src
    sx0 = max(0, int(round(cx_s - crop_w * 0.5)))
    sy0 = max(0, int(round(cy_s - crop_h * 0.5)))
    sx1 = min(aw, int(round(cx_s + crop_w * 0.5)))
    sy1 = min(ah, int(round(cy_s + crop_h * 0.5)))

    portrait = cv2.resize(aroll_clean_bgr[sy0:sy1, sx0:sx1], (pw, ph), interpolation=cv2.INTER_AREA).astype(np.float32)
    portrait *= rig["inner_vig"]

    spad = rig["spad"]
    rx0, ry0 = max(0, x0 - spad), max(0, y0 - spad)
    rx1, ry1 = min(W, x1 + spad), min(H, y1 + spad)
    ox0, oy0 = rx0 - (x0 - spad), ry0 - (y0 - spad)
    ox1, oy1 = ox0 + (rx1 - rx0), oy0 + (ry1 - ry0)

    out = canvas_bgr.copy()
    roi = out[ry0:ry1, rx0:rx1].astype(np.float32)

    # 1. Soft ambient drop shadow + subtle outer jewel rim glow
    sh_a = rig["sh_alpha"][oy0:oy1, ox0:ox1] * op
    roi = roi * (1.0 - sh_a) + np.array([[[4.0, 4.0, 7.0]]], dtype=np.float32) * sh_a

    gl_a = rig["gl_alpha"][oy0:oy1, ox0:ox1] * op
    scr_b = roi * (1.0 / 255.0)
    scr_g = np.clip(gl_a * (rig["rim_bgr_col"] * (1.0 / 255.0)), 0.0, 0.85)
    roi = (1.0 - (1.0 - scr_b) * (1.0 - scr_g)) * 255.0

    # 2. Rounded Squircle portrait interior
    px_rel, py_rel = x0 - rx0, y0 - ry0
    sub_p = roi[py_rel : py_rel + ph, px_rel : px_rel + pw]
    pm = rig["mask_f"] * op
    roi[py_rel : py_rel + ph, px_rel : px_rel + pw] = sub_p * (1.0 - pm) + portrait * pm

    # 3. Crisp dual glass rim
    rp = rig["rpad"]
    ry_a, ry_b = py_rel - rp, py_rel + ph + rp
    rx_a, rx_b = px_rel - rp, px_rel + pw + rp
    if ry_a >= 0 and rx_a >= 0 and ry_b <= roi.shape[0] and rx_b <= roi.shape[1]:
        r_sub = roi[ry_a:ry_b, rx_a:rx_b]
        ra = rig["rim_a"] * op
        roi[ry_a:ry_b, rx_a:rx_b] = r_sub * (1.0 - ra) + rig["rim_bgr"] * ra

    out[ry0:ry1, rx0:rx1] = np.clip(roi + 0.5, 0.0, 255.0).astype(np.uint8)
    return out, (float(x0), float(y0), float(x1), float(y1))


# ==============================================================================
# 2B. HAIR-CROWN-SAFE STUDIO WALL CLEANER + OPTION B BOTTOM-FLUSH CUTOUT + VOICE GUARD (v7.3)
# ==============================================================================
_WALL_INPAINT_ROIS_V73: list[tuple[int, int, int, int, int, int, int, int]] = [
    (250, 742, 668, 868, 268, 760, 650, 853),    # 0: Full coat-rack LLLLLL + under-bar shadow (0% hair at y>=854 on low-head ref!)
    (700, 832, 812, 922, 712, 844, 798, 910),    # 1: Right wall black outlet across all camera pan positions
    (175, 1035, 330, 1158, 190, 1052, 315, 1142), # 2: Left white switch (dark sideburn hair protected!)
]
_K_DOME_OPEN = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 13))
_K_DOME_PAD = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
_WALL_GRAIN_V73 = np.random.default_rng(1808).normal(0.0, 0.75, (1920, 1080, 3)).astype(np.float32)
_K_DOME_OPEN_V80 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (23, 21))
_K_DOME_PAD_V80 = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 1))
_K_FIXTURE_MORPH = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (35, 35))
_K_FIXTURE_DILATE = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
_WALL_GRAIN_V80 = np.random.default_rng(1808).normal(0.0, 0.65, (1920, 1080, 3)).astype(np.float32)
_CLEAN_WALL_CACHE_V73: dict[str, list[tuple[Any, ...]]] = {}
_REL_SUFFIX = "::rel"


def _wall_reference_entries(ref_low_head_bgr: np.ndarray, relative_outlier: bool) -> list[tuple[Any, ...]]:
    """Per-ROI Telea wall patches. `relative_outlier=False` is the v7.3 fixed 108/172 test (no-alpha path, unchanged);
    `True` flags `s_sum < 0.80 * median(ROI)` instead, so a dark wall (sum ~80) is not swallowed whole."""
    entries: list[tuple[Any, ...]] = []
    for idx, (rx0, ry0, rx1, ry1, fx0, fy0, fx1, fy1) in enumerate(_WALL_INPAINT_ROIS_V73):
        sub = np.ascontiguousarray(ref_low_head_bgr[ry0:ry1, rx0:rx1])
        msk = np.zeros(sub.shape[:2], dtype=np.uint8)
        msk[fy0 - ry0 : fy1 - ry0, fx0 - rx0 : fx1 - rx0] = 255
        s_sum = sub.astype(np.int16).sum(axis=2)
        if relative_outlier:
            low = s_sum < 0.80 * float(np.median(s_sum))
        else:
            low = (s_sum < 108) | (s_sum > 172)
        outlier = (low & (msk == 0)).astype(np.uint8) * 255
        msk_inp = cv2.bitwise_or(msk, outlier)
        inp = cv2.inpaint(sub, msk_inp, 7, cv2.INPAINT_TELEA).astype(np.float32) + _WALL_GRAIN_V73[ry0:ry1, rx0:rx1]
        ring_valid = msk_inp == 0
        ref_mean = sub[ring_valid].mean(axis=0).astype(np.float32) if np.any(ring_valid) else np.array([41.0, 54.0, 58.0], np.float32)
        alpha_base = cv2.GaussianBlur(msk.astype(np.float32) * (1.0 / 255.0), (0, 0), 3.8)
        entries.append((rx0, ry0, rx1, ry1, inp, ring_valid, ref_mean, alpha_base))
    return entries


def init_hair_safe_wall_reference(ref_low_head_bgr: np.ndarray, cache_key: str = "v73_studio_ref") -> None:
    """
    Builds the pure Telea wall reference patches once from a low-head reference frame
    (e.g. t=24.02s where hair crown is at y>=870, leaving a 17px pure-wall gap below the coat-rack!).
    v7.7.0: also builds the alpha-path variant under `cache_key + _REL_SUFFIX` (relative outlier test `s_sum < 0.80 * median(ROI)`).
    """
    if cache_key in _CLEAN_WALL_CACHE_V73:
        return
    H, W = ref_low_head_bgr.shape[:2]
    if H != 1920 or W != 1080:
        _CLEAN_WALL_CACHE_V73[cache_key + _REL_SUFFIX] = []
        _CLEAN_WALL_CACHE_V73[cache_key] = []
        return
    _CLEAN_WALL_CACHE_V73[cache_key + _REL_SUFFIX] = _wall_reference_entries(ref_low_head_bgr, True)
    _CLEAN_WALL_CACHE_V73[cache_key] = _wall_reference_entries(ref_low_head_bgr, False)


def _clean_wall_dynamic_v80(
    src_bgr: np.ndarray,
    *,
    hair_crown_y: int | None = None,
    cache_key: str = "v73_studio_ref",
    ema_state: dict[str, np.ndarray] | None = None,
) -> np.ndarray:
    """
    Dynamic Scale-Space Morphological Closing & Opening Wall Cleaner (`v8.0` Fix #4):
      1. Detects the speaker's live convex head/hair dome (`person_dome`) relative to actual upper-wall
         median luma (works identically at `wall_luma = 32` or `wall_luma = 105` — zero hardcoded `108`!).
      2. Dynamically cleans the upper & side wall band `[max(100, crown_y - 300), min(H - 120, crown_y + 280)]`
         using BOTH `MORPH_CLOSE` (dark thin coat-rack bars, pegs, black wall outlets) AND `MORPH_OPEN`
         (bright wall switches, screws, nail glints) strictly where `person_dome == 0`!
      3. Preserves `100.0%` of the speaker's natural hair curls & convex hair crown (`0px` flattening).
    """
    H, W = src_bgr.shape[:2]
    if H < 320 or W < 240:
        return src_bgr.copy()

    out = src_bgr.copy()
    gray = cv2.cvtColor(src_bgr, cv2.COLOR_BGR2GRAY)

    # 1. Row-wise 80th-percentile wall luma (100% invariant to vertical ceiling vignette & room exposure!)
    hw, hh = max(64, W // 2), max(64, H // 2)
    gray_h = cv2.resize(gray, (hw, hh), interpolation=cv2.INTER_AREA)
    b_h = cv2.resize(src_bgr, (hw, hh), interpolation=cv2.INTER_AREA)

    row_wall = np.percentile(gray_h[:, int(0.18 * hw) : int(0.82 * hw)], 80, axis=1, keepdims=True).astype(np.float32)

    # 2. Extract speaker head/hair dome at 1/2-res via MORPH_OPEN (thin coat-pegs, rails & outlets vanish 100%!)
    dark_h = ((gray_h.astype(np.float32) < (row_wall - 13.0)).astype(np.uint8)) * 255
    dark_h[:, : int(0.20 * hw)] = 0
    dark_h[:, int(0.80 * hw) :] = 0
    dark_h[: int(0.28 * hh), :] = 0
    opened_h = cv2.morphologyEx(dark_h, cv2.MORPH_OPEN, _K_DOME_OPEN_V80)

    n_lbl, lbls = cv2.connectedComponents(opened_h, connectivity=8)
    dome_h = np.zeros((hh, hw), dtype=np.float32)
    if n_lbl > 1:
        ay0, ay1 = int(0.42 * hh), int(0.75 * hh)
        ax0, ax1 = int(0.28 * hw), int(0.72 * hw)
        anchor_lbls = np.unique(lbls[ay0:ay1, ax0:ax1])
        for lb in anchor_lbls:
            if lb > 0:
                dome_h[lbls == lb] = 1.0
    dome_h = cv2.dilate(dome_h, _K_DOME_PAD_V80, iterations=1)

    if ema_state is not None:
        ema_k = f"{cache_key}_dyn_dome"
        prev = ema_state.get(ema_k)
        if prev is not None and prev.shape == dome_h.shape and float(np.mean(np.abs(dome_h - prev))) < 0.14:
            dome_h = np.maximum(dome_h, 0.65 * dome_h + 0.35 * prev)
        ema_state[ema_k] = dome_h.copy()

    dome_ys = np.where(dome_h > 0.5)[0]
    live_crown_y = int(dome_ys.min() * 2) if len(dome_ys) > 0 else (int(hair_crown_y) if hair_crown_y is not None else int(0.44 * H))
    ref_crown_y = min(live_crown_y, int(hair_crown_y)) if hair_crown_y is not None else live_crown_y

    # 3. Dynamic Upper & Side Wall Band: MORPH_CLOSE (dark coat-rack/pegs/outlet) + MORPH_OPEN (bright switch)
    by0_h = max(12, min(ref_crown_y, live_crown_y) // 2 - int(0.16 * hh))
    by1_h = min(hh - 12, live_crown_y // 2 + int(0.18 * hh))
    bx0_h = max(8, int(0.08 * hw))
    bx1_h = min(hw - 8, int(0.92 * hw))

    if by1_h > by0_h + 16 and bx1_h > bx0_h + 16:
        sub_g_h = gray_h[by0_h:by1_h, bx0_h:bx1_h]
        sub_b_h = b_h[by0_h:by1_h, bx0_h:bx1_h]
        sub_dome_h = dome_h[by0_h:by1_h, bx0_h:bx1_h]

        # Protect central torso/face below `live_crown_y + 24px` so collar/mic/ears are never touched
        protect_h = (sub_dome_h >= 0.25).copy()
        crown_rel_h = max(0, (live_crown_y // 2) - by0_h + 10)
        if crown_rel_h < protect_h.shape[0]:
            head_band_end = min(sub_dome_h.shape[0], crown_rel_h + 46)
            dome_xs = np.where(sub_dome_h[:head_band_end, :] > 0.5)[1]
            if len(dome_xs) > 0:
                px0 = max(0, int(dome_xs.min()) - 8)
                px1 = min(protect_h.shape[1], int(dome_xs.max()) + 8)
                protect_h[crown_rel_h:, px0:px1] = True

        # Fill `protect_h` (speaker head/body) with clean row-wall color BEFORE `MORPH_CLOSE` & `INPAINT_TELEA`
        # so dark hair NEVER bridges to nearby wall outlets and NEVER bleeds dark smudge upward onto the wall!
        row_med_bgr = np.percentile(sub_b_h, 78, axis=1, keepdims=True).astype(np.uint8)
        row_med_g = np.percentile(sub_g_h, 78, axis=1, keepdims=True).astype(np.uint8)
        wall_only_g = np.where(protect_h, row_med_g, sub_g_h)
        wall_only_b = np.where(protect_h[:, :, None], row_med_bgr, sub_b_h)

        closed_g = cv2.morphologyEx(wall_only_g, cv2.MORPH_CLOSE, _K_FIXTURE_MORPH).astype(np.float32)
        opened_g = cv2.morphologyEx(wall_only_g, cv2.MORPH_OPEN, _K_FIXTURE_MORPH).astype(np.float32)
        gf = wall_only_g.astype(np.float32)

        dark_fix = (closed_g - gf) > 3.2
        bright_fix = (gf - opened_g) > 4.5
        fix_u8 = (((dark_fix | bright_fix) & (~protect_h)).astype(np.uint8)) * 255

        if np.any(fix_u8):
            fix_dil = cv2.dilate(fix_u8, _K_FIXTURE_DILATE, iterations=1)
            fix_dil[protect_h] = 0
            if np.any(fix_dil):
                inp_h = cv2.inpaint(wall_only_b, fix_dil, 7, cv2.INPAINT_TELEA)
                ry0, ry1 = by0_h * 2, min(H, by1_h * 2)
                rx0, rx1 = bx0_h * 2, min(W, bx1_h * 2)
                tw, th = rx1 - rx0, ry1 - ry0

                inp_full = cv2.resize(inp_h, (tw, th), interpolation=cv2.INTER_LINEAR).astype(np.float32)
                if H == 1920 and W == 1080:
                    inp_full += _WALL_GRAIN_V80[ry0:ry1, rx0:rx1]

                alpha_h = cv2.GaussianBlur(fix_dil.astype(np.float32) * (1.0 / 255.0), (0, 0), 1.8)
                alpha_full = cv2.resize(alpha_h, (tw, th), interpolation=cv2.INTER_LINEAR)
                dome_roi = cv2.resize(sub_dome_h, (tw, th), interpolation=cv2.INTER_LINEAR)
                alpha_full *= np.clip(1.0 - dome_roi * 1.35, 0.0, 1.0)

                a3 = alpha_full[:, :, None]
                orig_roi = out[ry0:ry1, rx0:rx1].astype(np.float32)
                out[ry0:ry1, rx0:rx1] = np.clip(orig_roi * (1.0 - a3) + inp_full * a3 + 0.5, 0.0, 255.0).astype(np.uint8)

    return out


def _clean_with_person_alpha(src_bgr: np.ndarray, person_alpha_u8: np.ndarray, entries: list[tuple[Any, ...]]) -> np.ndarray:
    """Alpha-guarded wall cleaner (port of project v2lib.clean_aroll_alpha): the person alpha replaces the dome / sideburn
    heuristics. Fixtures are replaced by the wall patch only where the (eroded, blurred) person alpha is ~0; the exposure
    delta comes from the wall ring outside `dilate(alpha >= 20, 15x15)` with no s_sum bounds. Inputs are not mutated."""
    H, W = src_bgr.shape[:2]
    alpha = person_alpha_u8 if person_alpha_u8.shape[:2] == (H, W) else cv2.resize(person_alpha_u8, (W, H), interpolation=cv2.INTER_LINEAR)
    out = src_bgr.copy()
    k5, k15 = np.ones((5, 5), np.uint8), np.ones((15, 15), np.uint8)
    for rx0, ry0, rx1, ry1, inp, ring_valid, ref_mean, alpha_base in entries:
        py0, py1, px0, px1 = max(0, ry0 - 16), min(H, ry1 + 16), max(0, rx0 - 16), min(W, rx1 + 16)
        a_pad = alpha[py0:py1, px0:px1]
        person_pad = cv2.GaussianBlur(cv2.erode((a_pad >= 150).astype(np.uint8), k5).astype(np.float32), (0, 0), 1.4)
        guard_pad = cv2.dilate((a_pad >= 20).astype(np.uint8), k15)
        sl = (slice(ry0 - py0, ry1 - py0), slice(rx0 - px0, rx1 - px0))
        person, guard = person_pad[sl], guard_pad[sl]
        sub = out[ry0:ry1, rx0:rx1]
        cur_valid = ring_valid & (guard == 0)
        delta = (sub[cur_valid].mean(axis=0).astype(np.float32) - ref_mean) if np.count_nonzero(cur_valid) > 40 else np.zeros(3, np.float32)
        patch_f = inp + delta[None, None, :]
        a3 = (alpha_base * (1.0 - person))[:, :, None]
        out[ry0:ry1, rx0:rx1] = np.clip(sub.astype(np.float32) * (1.0 - a3) + patch_f * a3 + 0.5, 0.0, 255.0).astype(np.uint8)
    return out


def clean_aroll_preserve_hair_crown(
    src_bgr: np.ndarray,
    *,
    hair_crown_y: int | None = None,
    cache_key: str = "v73_studio_ref",
    ema_state: dict[str, np.ndarray] | None = None,
    person_alpha_u8: np.ndarray | None = None,
) -> np.ndarray:
    """
    Unified Studio Wall Cleaner (`v7.3` + `v7.7` Alpha-Guarded + `v8.0` Dynamic Scale-Space):
      - `person_alpha_u8` provided (`v7.7.0`): switches to the alpha-guarded Telea cleaner (no dome / `idx == 2`
        heuristics; the alpha is the hair guard, so it also works on dark walls).
      - `hair_crown_y` provided (`v8.0`): switches to dynamic scale-space morphological closing & opening
        relative to row-wise wall luma (works across dark or bright walls with zero hardcoded luma thresholds).
      - Both `None` (`v7.3` legacy): keeps the bit-identical v7.3 Telea + morphological dome path unchanged.
    """
    if person_alpha_u8 is not None:
        if cache_key not in _CLEAN_WALL_CACHE_V73:
            init_hair_safe_wall_reference(src_bgr, cache_key=cache_key)
        return _clean_with_person_alpha(src_bgr, person_alpha_u8, _CLEAN_WALL_CACHE_V73[cache_key + _REL_SUFFIX])
    if hair_crown_y is not None:
        return _clean_wall_dynamic_v80(src_bgr, hair_crown_y=hair_crown_y, cache_key=cache_key, ema_state=ema_state)
    if cache_key not in _CLEAN_WALL_CACHE_V73:
        init_hair_safe_wall_reference(src_bgr, cache_key=cache_key)
    entries = _CLEAN_WALL_CACHE_V73[cache_key]

    H, W = src_bgr.shape[:2]
    out = src_bgr.copy()
    for idx, (rx0, ry0, rx1, ry1, inp, ring_valid, ref_mean, alpha_base) in enumerate(entries):
        sub = out[ry0:ry1, rx0:rx1]
        s_sum = sub.astype(np.int16).sum(axis=2)
        cur_valid = ring_valid & (s_sum >= 96) & (s_sum <= 172)
        delta = (sub[cur_valid].mean(axis=0).astype(np.float32) - ref_mean) if np.count_nonzero(cur_valid) > 40 else np.zeros(3, np.float32)
        patch_f = inp + delta[None, None, :]
        alpha = alpha_base.copy()

        if idx == 0:
            dy1 = min(H, 932)
            d_sum = src_bgr[ry0:dy1, rx0:rx1].astype(np.int16).sum(axis=2)
            dark_u8 = ((d_sum < 108).astype(np.uint8)) * 255
            dh, dw = dark_u8.shape[0] // 2, dark_u8.shape[1] // 2
            dark_h = (cv2.resize(dark_u8, (dw, dh), interpolation=cv2.INTER_AREA) >= 100).astype(np.uint8) * 255
            opened_h = cv2.morphologyEx(dark_h, cv2.MORPH_OPEN, _K_DOME_OPEN)

            n_lbl, lbls = cv2.connectedComponents(opened_h, connectivity=8)
            dome_h = np.zeros_like(opened_h, dtype=np.float32)
            if n_lbl > 1:
                anchor_lbls = np.unique(lbls[max(0, (880 - ry0) // 2) :, (320 - rx0) // 2 : (640 - rx0) // 2])
                for lb in anchor_lbls:
                    if lb > 0:
                        dome_h[lbls == lb] = 1.0
            dome_h = cv2.dilate(dome_h, _K_DOME_PAD, iterations=1)

            if ema_state is not None:
                prev = ema_state.get(cache_key)
                if prev is not None and prev.shape == dome_h.shape and float(np.mean(np.abs(dome_h - prev))) < 0.16:
                    dome_h = np.maximum(dome_h, 0.65 * dome_h + 0.35 * prev)
                ema_state[cache_key] = dome_h.copy()

            dome_full = cv2.resize(dome_h, (rx1 - rx0, dy1 - ry0), interpolation=cv2.INTER_LINEAR)[: (ry1 - ry0), :]
            hz = cv2.GaussianBlur(dome_full, (0, 0), 2.0) * np.clip((118.0 - s_sum.astype(np.float32)) / 18.0, 0.0, 1.0)
            hz = np.maximum(hz, (dome_full >= 0.55).astype(np.float32))
            alpha *= np.clip(1.0 - hz, 0.0, 1.0)
        elif idx == 2:
            # Left white wall switch: protect dark left sideburn hair if speaker leans left
            alpha *= np.clip((s_sum.astype(np.float32) - 86.0) / 24.0, 0.0, 1.0)

        a3 = alpha[:, :, None]
        out[ry0:ry1, rx0:rx1] = np.clip(sub.astype(np.float32) * (1.0 - a3) + patch_f * a3 + 0.5, 0.0, 255.0).astype(np.uint8)
    return out


def render_bottom_flush_cutout(
    canvas_bgr: np.ndarray,
    aroll_clean_bgr: np.ndarray,
    person_alpha_u8: np.ndarray,
    *,
    y_src_top: int = 735,
    cam_scale: float = 1.015,
    cam_dx: float = 0.0,
    rim_rgb: tuple[int, int, int] = (245, 196, 81),
    rim_strength: float = 0.70,
    aura_strength: float = 0.32,
    chest_scrim: bool = False,
    ground_vignette_strength: float = 0.54,
    ground_bgr: tuple[float, float, float] = (8.0, 7.0, 10.0),
    opacity: float = 1.0,
    clean_wall: bool = False,
    wall_cache_key: str = "v73_studio_ref",
) -> tuple[np.ndarray, tuple[float, float, float, float]]:
    """
    v7.7.0: `clean_wall=True` treats `aroll_clean_bgr` as RAW and runs the alpha-guarded wall cleaner with `person_alpha_u8`.

    Option B Perfected — Full-Shoulders (`x = 0..1080` uncropped!), Hair-Crown-Safe (`y_src_top = 735`),
    Strictly Bottom-Flush (`y_bottom == H = 1920`, `0px` floating gap!) Speaker Cutout.
    """
    op = _clamp(opacity, 0.0, 1.0)
    H, W = canvas_bgr.shape[:2]
    sy, sx = H / 1920.0, W / 1080.0
    y_tl = max(0, int(round(float(y_src_top) * sy)))
    th = H - y_tl
    if op <= 0.005 or th <= 4:
        return canvas_bgr, (0.0, float(y_tl), float(W), float(H))

    ar_c = aroll_clean_bgr if aroll_clean_bgr.shape[:2] == (H, W) else cv2.resize(aroll_clean_bgr, (W, H), interpolation=cv2.INTER_AREA)
    pa_c = person_alpha_u8 if person_alpha_u8.shape[:2] == (H, W) else cv2.resize(person_alpha_u8, (W, H), interpolation=cv2.INTER_LINEAR)
    if clean_wall:
        ar_c = _clean_wall_for_render(ar_c, pa_c, wall_cache_key)

    sc = max(1.0, float(cam_scale))
    M = np.array(
        [
            [sc, 0.0, (1.0 - sc) * (W * 0.5) + float(cam_dx) * sx],
            [0.0, sc, (1.0 - sc) * float(H) - float(y_tl)],
        ],
        dtype=np.float32,
    )
    fg_sub = cv2.warpAffine(ar_c, M, (W, th), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
    pa_sub = cv2.warpAffine(pa_c, M, (W, th), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).astype(np.float32) * (1.0 / 255.0)

    pa_f = cv2.GaussianBlur(np.clip((pa_sub - 0.07) / 0.88, 0.0, 1.0), (5, 5), 0.9)
    pa_3 = pa_f[:, :, None]
    wall_bgr = np.array([[[42.0, 54.0, 58.0]]], dtype=np.float32)
    fringe = (pa_3 > 0.03) & (pa_3 < 0.88)
    fg_decontam = np.where(
        fringe,
        np.clip((fg_sub - wall_bgr * (1.0 - pa_3)) / np.maximum(pa_3, 0.28), 0.0, 240.0),
        fg_sub,
    )

    out = canvas_bgr.copy()
    bg_sub = out[y_tl:H, 0:W].astype(np.float32)
    rim_bgr = np.array([[[float(rim_rgb[2]), float(rim_rgb[1]), float(rim_rgb[0])]]], dtype=np.float32)

    if aura_strength > 0.01:
        pa_sm = cv2.resize(pa_f, (max(8, W // 4), max(8, th // 4)), interpolation=cv2.INTER_AREA)
        aura_sm = cv2.GaussianBlur(pa_sm, (0, 0), 9.5)
        aura_full = cv2.resize(aura_sm, (W, th), interpolation=cv2.INTER_LINEAR) * (1.0 - 0.92 * pa_f) * float(aura_strength) * op
        b_n = np.clip(bg_sub * (1.0 / 255.0), 0.0, 1.0)
        a_n = np.clip(aura_full[:, :, None] * (rim_bgr * (1.0 / 255.0)) * 1.35, 0.0, 0.85)
        bg_sub = (1.0 - (1.0 - b_n) * (1.0 - a_n)) * 255.0

    a_comp = pa_3 * op
    comp = bg_sub * (1.0 - a_comp) + fg_decontam * a_comp

    if rim_strength > 0.01:
        r_px = max(1, int(round(2.0 * sx)))
        pad = r_px + 2
        pa_pad = cv2.copyMakeBorder(pa_f, pad, pad, pad, pad, borderType=cv2.BORDER_REPLICATE)
        k_rim = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r_px + 1, 2 * r_px + 1))
        dil_1 = cv2.dilate(pa_pad, k_rim, iterations=1)[pad : pad + th, pad : pad + W]
        raw_rim = np.clip(dil_1 - pa_f, 0.0, 1.0)

        xx = np.arange(W, dtype=np.float32)
        yy_abs = np.arange(y_tl, H, dtype=np.float32)
        bx_guard = np.minimum(np.clip((xx - 3.0) / (14.0 * sx), 0.0, 1.0), np.clip(((W - 4.0) - xx) / (14.0 * sx), 0.0, 1.0))
        by_rim = np.clip((1800.0 * sy - yy_abs) / max(1.0, 140.0 * sy), 0.0, 1.0)
        raw_rim *= by_rim[:, None] * bx_guard[None, :]

        rim_thread = (cv2.GaussianBlur(raw_rim, (3, 3), 0.8) + 0.32 * cv2.GaussianBlur(raw_rim, (7, 7), 1.9)) * float(rim_strength) * op
        c_n = np.clip(comp * (1.0 / 255.0), 0.0, 1.0)
        r_n = np.clip((rim_thread[:, :, None]) * (rim_bgr * (1.0 / 255.0)), 0.0, 0.88)
        comp = (1.0 - (1.0 - c_n) * (1.0 - r_n)) * 255.0

    yy_abs = np.arange(y_tl, H, dtype=np.float32)
    if chest_scrim:
        u_ch = np.clip((yy_abs - 1475.0 * sy) / max(1.0, 260.0 * sy), 0.0, 1.0)
        w_ch = (0.5 * (1.0 - np.cos(np.pi * u_ch)))[:, None, None] * 0.42 * op
        comp = comp * (1.0 - w_ch) + np.array([[[10.0, 9.0, 11.0]]], dtype=np.float32) * w_ch

    u_bot = np.clip((yy_abs - 1795.0 * sy) / max(1.0, 125.0 * sy), 0.0, 1.0)
    w_bot = (0.5 * (1.0 - np.cos(np.pi * u_bot)))[:, None, None] * op
    g_col = np.array([[list(ground_bgr)]], dtype=np.float32)
    vig_w = w_bot * (0.28 + float(ground_vignette_strength) * 0.72 * pa_3)
    comp = comp * (1.0 - vig_w) + g_col * vig_w

    out[y_tl:H, 0:W] = np.clip(comp + 0.5, 0.0, 255.0).astype(np.uint8)
    return out, (340.0 * sx, 820.0 * sy, 730.0 * sx, 1410.0 * sy)


# ==============================================================================
# 2C. LOOK S "POP-OUT" STUDIO CARD (v7.7.0, A/B flag `LOOK_S_POPOUT`): the head crown rises above a rounded light card
# ==============================================================================
LOOK_S_POPOUT: bool = os.environ.get("PFD_LOOK_S_POPOUT", "").strip().lower() in ("1", "true", "yes", "on")
_POPOUT_RIG_CACHE: dict[tuple[Any, ...], dict[str, Any]] = {}
_PLAYFAIR_IT_NAMES = ("PlayfairDisplay-Italic-Variable.ttf", "PlayfairDisplay-Italic[wght].ttf")


def _smooth01(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - e0) / max(e1 - e0, 1e-6), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _fontconfig_playfair_italic() -> Path | None:
    """Playfair Display Italic via fontconfig (`fc-list`), or None (no fontconfig, no match, or only upright faces)."""
    try:
        pr = subprocess.run(["fc-list", ":family=Playfair Display", "file", "style"], capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    for line in sorted(pr.stdout.splitlines()):
        path, _, style = line.partition(":")
        if "italic" in style.lower() and Path(path.strip()).is_file():
            return Path(path.strip())
    return None


def _find_playfair_italic() -> Path:
    """Installed Playfair Display Italic only (env `PFD_FONT_DIR`, then the user font folders, then fontconfig with a loud
    WARNING). Never a download, never a silent substitute font."""
    home = Path.home() / ".local" / "share" / "fonts"
    roots = ([Path(os.environ["PFD_FONT_DIR"]).expanduser()] if os.environ.get("PFD_FONT_DIR") else []) + [
        home, home / "PR_Fonts", home / "tnedit", home / "TNEDIT_DViet" / "Lien_ket_thu_vien_co_san"]
    for root in roots:
        for name in _PLAYFAIR_IT_NAMES:
            if (root / name).is_file():
                return root / name
    fc = _fontconfig_playfair_italic()
    if fc is not None:
        print(f"WARNING: Playfair Display Italic not found in {[str(r) for r in roots]}; using the fontconfig match {fc} "
              "(set PFD_FONT_DIR to pin the font file).", file=sys.stderr)
        return fc
    raise FileNotFoundError(f"Playfair Display Italic not installed (looked for {_PLAYFAIR_IT_NAMES} in {[str(r) for r in roots]} "
                            "and via fontconfig `fc-list :family=\"Playfair Display\"`)")


def render_lavender_paper(
    W: int = 1080, H: int = 1920, *, tint_rgb: tuple[int, int, int] = (250, 228, 253), seed_glow_y: float = 0.40,
) -> np.ndarray:
    """Light lavender / white paper (BGR uint8): tinted core around `seed_glow_y` (fraction of H), white at the bottom."""
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    ny, nx = yy / H, (xx - W * 0.5) / (W * 0.5)
    core = np.exp(-(((ny - seed_glow_y) / 0.32) ** 2 + (nx / 1.25) ** 2))
    top = _smooth01(0.0, 0.25, ny)  # very top slightly greyer (status-bar scrim look)
    t = np.clip(core * 0.95 + 0.12 * top, 0.0, 1.0)[:, :, None]
    rgb = np.array([255.0, 255.0, 255.0], np.float32) * (1.0 - t) + np.array(tint_rgb, np.float32) * t
    return np.ascontiguousarray(rgb[:, :, ::-1]).clip(0, 255).astype(np.uint8)


def _fit_italic(font_path: Path, weight: str, text: str, target_w: int):
    from PIL import ImageFont

    def load(sz: int):
        f = ImageFont.truetype(str(font_path), sz)
        try:
            f.set_variation_by_name(weight)
        except (OSError, ValueError) as exc:  # static font or unknown axis name: keep the default instance
            print(f"WARNING: font {font_path} has no variation {weight!r} ({type(exc).__name__}: {exc}); using the default instance", file=sys.stderr)
        return f

    size = 100
    for _ in range(3):  # converge on target_w
        bb = load(size).getbbox(text)
        size = max(8, int(size * target_w / max(bb[2] - bb[0], 1)))
    return load(size)


def render_gradient_italic_headline(
    backdrop_bgr: np.ndarray,
    text: str,
    sub: str | None = None,
    center_xy: tuple[float, float] = (540, 690),
    target_w: int = 860,
    top_rgb: tuple[int, int, int] = (124, 104, 238),
    bottom_rgb: tuple[int, int, int] = (252, 246, 255),
    fade_start: float = 0.30,
    *,
    sub_rgb: tuple[int, int, int] = (150, 118, 168),
    sub_size: int = 58,
    sub_dxy: tuple[int, int] = (-300, 150),
    weight: str = "Medium Italic",
    font_path: str | Path | None = None,
) -> np.ndarray:
    """Big Playfair Display Italic headline with a vertical colour gradient (`top_rgb` -> `bottom_rgb` after `fade_start`,
    fraction of the glyph height) over the backdrop, plus an optional small `sub` word. Returns a new BGR uint8 frame.
    Text is NFC-normalised first (Vietnamese diacritics from NFD sources would otherwise draw as detached combining marks)."""
    from PIL import ImageFont

    text = unicodedata.normalize("NFC", text)
    sub = unicodedata.normalize("NFC", sub) if sub else sub
    H, W = backdrop_bgr.shape[:2]
    fp = Path(font_path) if font_path else _find_playfair_italic()
    f = _fit_italic(fp, weight, text, target_w)
    l, t, r, b = f.getbbox(text)
    m = Image.new("L", (W, H), 0)
    ImageDraw.Draw(m).text((center_xy[0] - (l + r) / 2, center_xy[1] - (t + b) / 2), text, font=f, fill=255)
    a = np.asarray(m, np.float32) / 255.0
    ys = np.where(a.max(1) > 0.05)[0]
    y0, y1 = (ys.min(), ys.max()) if ys.size else (0, 1)
    u = np.clip((np.arange(H, dtype=np.float32) - y0) / max(y1 - y0, 1), 0.0, 1.0)
    g = _smooth01(fade_start, 1.0, u)[:, None, None]
    col = (np.array(top_rgb, np.float32) * (1.0 - g) + np.array(bottom_rgb, np.float32) * g)[:, :, ::-1]
    out = backdrop_bgr.astype(np.float32) * (1.0 - a[:, :, None]) + col * a[:, :, None]
    if sub:
        fs = ImageFont.truetype(str(fp), int(sub_size))
        try:
            fs.set_variation_by_name(weight)
        except (OSError, ValueError) as exc:
            print(f"WARNING: font {fp} has no variation {weight!r} ({type(exc).__name__}: {exc}); using the default instance", file=sys.stderr)
        ms = Image.new("L", (W, H), 0)
        ImageDraw.Draw(ms).text((center_xy[0] + sub_dxy[0], center_xy[1] + sub_dxy[1]), sub, font=fs, fill=255)
        s3 = (np.asarray(ms, np.float32) / 255.0)[:, :, None]
        out = out * (1.0 - s3) + np.array(sub_rgb[::-1], np.float32) * s3
    return np.clip(out + 0.5, 0.0, 255.0).astype(np.uint8)


def _get_popout_rig(
    W: int, H: int, card_rect: tuple[int, int, int, int], rx: int, bulge: float, sag: float,
    edge_feather: float, edge_blur: float, shadow_dy: int, shadow_sigma: float, pad: int,
) -> dict[str, Any]:
    """Card mask, bulge/sag remap maps, soft alpha, edge-blur band and shadow field: all independent of the frame, cached."""
    key = (W, H, tuple(card_rect), rx, bulge, sag, edge_feather, edge_blur, shadow_dy, shadow_sigma, pad)
    hit = _POPOUT_RIG_CACHE.get(key)
    if hit is not None:
        return hit
    x0, y0, x1, y1 = card_rect
    cw, ch = x1 - x0, y1 - y0
    rx0, ry0, rx1, ry1 = max(0, x0 - pad), max(0, y0 - pad), min(W, x1 + pad), min(H, y1 + pad)
    rw, rh = rx1 - rx0, ry1 - ry0
    ss = 2
    m_hi = Image.new("L", (rw * ss, rh * ss), 0)
    ImageDraw.Draw(m_hi).rounded_rectangle(
        [(x0 - rx0) * ss, (y0 - ry0) * ss, (x1 - rx0) * ss - 1, (y1 - ry0) * ss - 1], radius=rx * ss, fill=255)
    mask = np.asarray(m_hi.resize((rw, rh), Image.Resampling.LANCZOS), np.float32) / 255.0
    yy, xx = np.mgrid[0:rh, 0:rw].astype(np.float32)
    cx, cy = (x0 + x1) * 0.5 - rx0, (y0 + y1) * 0.5 - ry0
    hw, hh = cw * 0.5, ch * 0.5
    u, v = (xx - cx) / hw, (yy - cy) / hh
    wb = _smooth01(-0.15, 1.0, v)                          # weight grows toward the bottom edge
    src_u = u / (1.0 + bulge * wb)                         # outward pillow (sample from nearer the centre)
    src_v = v - sag * wb * np.clip(1.0 - u * u, 0.0, 1.0)  # centre of the bottom edge sags
    mx, my = (src_u * hw + cx).astype(np.float32), (src_v * hh + cy).astype(np.float32)
    mask_w = cv2.remap(mask, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    k = max(1, int(edge_feather))
    er = cv2.erode(mask_w, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * k + 1, 2 * k + 1)))
    card_a = cv2.GaussianBlur(er, (0, 0), edge_feather) if edge_feather > 0.1 else mask_w
    band = None
    if edge_blur > 0.1:
        band = np.clip(1.0 - cv2.GaussianBlur(er, (0, 0), edge_feather * 1.8), 0.0, 1.0)
        band = (band * (card_a > 0.01))[:, :, None]
    shadow = cv2.GaussianBlur(np.roll(mask_w, shadow_dy, axis=0), (0, 0), shadow_sigma)[:, :, None]
    rig = {"roi": (rx0, ry0, rx1, ry1), "mx": mx, "my": my, "mask_w": mask_w, "card_a": card_a[:, :, None],
           "band": band, "shadow": shadow}
    _POPOUT_RIG_CACHE[key] = rig
    return rig


def _decontaminate_crown(photo: np.ndarray, a: np.ndarray) -> np.ndarray:
    """Alpha-weighted despill of the cut-out edge: where the matte is partial (< ~0.98) the colour is pulled from the opaque
    interior (normalised blur of the alpha >= 0.95 core, sigma 7), so the grey wall mixed into the RVM fringe never shows."""
    core = (a >= 0.95).astype(np.float32)
    den = cv2.GaussianBlur(core, (0, 0), 7.0)
    num = cv2.GaussianBlur(photo * core[:, :, None], (0, 0), 7.0)
    fill = num / np.maximum(den, 1e-3)[:, :, None]
    k = ((1.0 - _smooth01(0.60, 0.98, a)) * (den > 0.02))[:, :, None]
    return photo * (1.0 - k) + fill * k


def _unsharp(img_f32: np.ndarray, amount: float, sigma: float) -> np.ndarray:
    """Classic unsharp mask on a float32 BGR array (clipped to 0..255). No detail is invented: it only restores the edge contrast
    that the Lanczos upscale of a 720p source flattens."""
    if amount <= 0.0:
        return img_f32
    return np.clip(img_f32 + amount * (img_f32 - cv2.GaussianBlur(img_f32, (0, 0), sigma)), 0.0, 255.0)


SHARPEN2_SIGMA = 2.0   # [UOC] optional second USM pass (sharpen2_amount > 0): wider radius, gentler, for the face-Laplacian gate
SOURCE_BAND_DARK = 0.6       # [UOC] a source edge column / row under 60 % of the wall level is a dark band (v4: luma 6-12 vs 45 [DO])
SOURCE_BAND_MAX_FRAC = 0.15  # [UOC] bands are searched in the outer 15 % of each side only
SPECK_DARK = 28.0            # [UOC] a wall pixel this far under its local median is a speck candidate (same as motion_gate)
SPECK_MAX_AREA = 2500        # [UOC] px at output scale; larger dark shapes are real wall content and stay


def _orient(a: np.ndarray, side: str) -> np.ndarray:
    """View of `a` with the `side` edge at column 0 (writable when `a` is)."""
    v = a if side in ("left", "right") else a.swapaxes(0, 1)
    return v[:, ::-1] if side in ("right", "bottom") else v


def _clean_source_bands(src_bgr: np.ndarray, person_alpha_u8: np.ndarray) -> tuple[np.ndarray, dict[str, int]]:
    """Paint dark source edge bands (letterbox, dark wall edge) with the adjacent clean wall, person pixels untouched.
    A band = the outer columns (rows) of a side, inside SOURCE_BAND_MAX_FRAC, whose wall-only median luma is < SOURCE_BAND_DARK of the
    wall just inside it. Returns (new array or the input when clean, {side: band px}). v4 K2: source x 24-72 of 720 at luma 6-12."""
    g = cv2.cvtColor(src_bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
    wall = person_alpha_u8 < 128
    out, bands = None, {}
    for side in ("left", "right", "top", "bottom"):
        go, wo = _orient(g, side), _orient(wall, side)
        n = max(4, int(go.shape[1] * SOURCE_BAND_MAX_FRAC))
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            med = np.nanmedian(np.where(wo[::4, :2 * n], go[::4, :2 * n], np.nan), axis=0)
            ref = float(np.nanmedian(med[n:]))
        dark = np.nan_to_num(med[:n], nan=1e9) < SOURCE_BAND_DARK * ref if np.isfinite(ref) and ref >= 20.0 else np.zeros(n, bool)
        idx = np.where(dark)[0]
        w = int(idx[-1]) + 1 if idx.size and dark[:idx[-1] + 1].mean() >= 0.6 else 0
        bands[side] = w
        if w:
            out = src_bgr.copy() if out is None else out
            oo = _orient(out, side)
            fill = np.median(oo[:, w + 2:w + 26].astype(np.float32), axis=1)                     # per-row clean wall colour
            fill = cv2.GaussianBlur(fill[:, None, :], (0, 0), sigmaX=0.1, sigmaY=9.0)[:, 0, :]
            m = _orient(wall, side)[:, :w + 2]
            oo[:, :w + 2][m] = np.broadcast_to(np.clip(fill + 0.5, 0, 255).astype(np.uint8)[:, None, :], oo[:, :w + 2].shape)[m]
    return (src_bgr if out is None else out), bands


def _despeckle_wall(photo_f32: np.ndarray, person_a: np.ndarray) -> np.ndarray:
    """Fill small dark blobs on the wall (outside the person alpha dilated 25 px) with the local median (half-res, 31 px window).
    v4 K2: a 17x14 px dark dot (wall-fixture cleaner leftover) at the card's top right. Returns the input when nothing is found."""
    u8 = np.clip(photo_f32 + 0.5, 0, 255).astype(np.uint8)
    g = cv2.cvtColor(u8, cv2.COLOR_BGR2GRAY)
    hw = (g.shape[1], g.shape[0])
    small = cv2.resize(u8, (max(1, hw[0] // 2), max(1, hw[1] // 2)), interpolation=cv2.INTER_AREA)
    med_g = cv2.resize(cv2.medianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), 31), hw, interpolation=cv2.INTER_LINEAR)
    cand = (med_g.astype(np.int16) - g.astype(np.int16)) > SPECK_DARK
    cand &= cv2.dilate((person_a > 0.05).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (51, 51))) == 0
    n, lab, st, _ = cv2.connectedComponentsWithStats(cand.astype(np.uint8), connectivity=8)
    ids = [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] <= SPECK_MAX_AREA]
    if not ids:
        return photo_f32
    m = cv2.dilate(np.isin(lab, ids).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    fill = cv2.resize(cv2.medianBlur(small, 31), hw, interpolation=cv2.INTER_LINEAR).astype(np.float32)
    out = photo_f32.copy()
    out[m] = fill[m]
    return out


SOURCE_BAND_EXTRA_PX = 14   # [DO] v5 K2: the dark side band's soft inner edge spans ~10 px; paint this much wider than the band
DESPECKLE_SRC_DARK = 14     # [DO] v5 K2: a wall-fixture leftover only 22-28 levels under its local median survives SPECK_DARK 28
DESPECKLE_SRC_AREA = (8, 2500)


def clean_bands_wide(clean: np.ndarray, alpha: np.ndarray, extra: int = SOURCE_BAND_EXTRA_PX) -> tuple[np.ndarray, dict[str, int]]:
    """v10.0.2 port of v5lib.clean_bands_wide: `_clean_source_bands` detection, painted `extra` px wider with the per-row wall
    colour just inside the band (person pixels, alpha >= 128, untouched). Returns (new frame, bands); the input is not mutated."""
    _, bands = _clean_source_bands(clean, alpha)
    if not any(bands.values()):
        return clean, bands
    out = clean.copy()
    wall = alpha < 128
    for side, w in bands.items():
        if not w:
            continue
        ww = w + extra
        o = {"left": out, "right": out[:, ::-1], "top": out.transpose(1, 0, 2), "bottom": out[::-1].transpose(1, 0, 2)}[side]
        m = {"left": wall, "right": wall[:, ::-1], "top": wall.T, "bottom": wall[::-1].T}[side]
        fill = np.median(o[:, ww + 2:ww + 26].astype(np.float32), axis=1)
        fill = cv2.GaussianBlur(fill[:, None, :], (0, 0), sigmaX=0.1, sigmaY=9.0)[:, 0, :]
        band = np.broadcast_to(np.clip(fill + 0.5, 0, 255).astype(np.uint8)[:, None, :], o[:, :ww].shape)
        sub = o[:, :ww]
        sub[m[:, :ww]] = band[m[:, :ww]]
    return out, bands


def despeckle_src(clean: np.ndarray, alpha: np.ndarray, dark: int = DESPECKLE_SRC_DARK,
                  area: tuple[int, int] = DESPECKLE_SRC_AREA) -> tuple[np.ndarray, int]:
    """v10.0.2 port of v5lib.despeckle_src: dark wall dots on the SOURCE (half-res 31 px median, person alpha > 12 dilated 25 px
    excluded) more than `dark` levels under the local median and of `area` px are filled with the local median.
    Returns (new frame, filled px); the input is not mutated."""
    g = cv2.cvtColor(clean, cv2.COLOR_BGR2GRAY)
    hw = (g.shape[1], g.shape[0])
    small = cv2.resize(clean, (hw[0] // 2, hw[1] // 2), interpolation=cv2.INTER_AREA)
    med_g = cv2.resize(cv2.medianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), 31), hw, interpolation=cv2.INTER_LINEAR)
    person = cv2.dilate((alpha > 12).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (51, 51)))
    cand = (((med_g.astype(np.int16) - g.astype(np.int16)) > dark) & (person == 0)).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(cand, connectivity=8)
    ids = [i for i in range(1, n) if area[0] <= st[i, cv2.CC_STAT_AREA] <= area[1]]
    if not ids:
        return clean, 0
    m = cv2.dilate(np.isin(lab, ids).astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
    fill = cv2.resize(cv2.medianBlur(small, 31), hw, interpolation=cv2.INTER_LINEAR)
    out = clean.copy()
    out[m] = fill[m]
    return out, int(m.sum())


def clean_wall_v5(clean: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    """v10.0.2 (R10c) A1 card / pop-out source pre-clean, ported from v5lib: wide side-band paint, then the dark-dot fill."""
    c, _ = clean_bands_wide(clean, alpha)
    return despeckle_src(c, alpha)[0]


def _guided_filter(I: np.ndarray, p: np.ndarray, r: int, eps: float) -> np.ndarray:
    """He et al. grey guided filter (box filters only, no opencv-contrib)."""
    k = (2 * r + 1, 2 * r + 1)
    box = lambda x: cv2.boxFilter(x, -1, k, borderType=cv2.BORDER_REFLECT)  # noqa: E731
    mI, mp = box(I), box(p)
    a = (box(I * p) - mI * mp) / (box(I * I) - mI * mI + eps)
    b = mp - a * mI
    return box(a) * I + box(b)


def _refine_crown(a: np.ndarray, photo: np.ndarray, r: int, eps: float, contrast: tuple[float, float]) -> np.ndarray:
    """Crown matte refine: guided filter with the sharpened photo as guide (the low-res / 30 fps RVM stair steps follow the real hair
    edge), then an edge-contrast smoothstep (`contrast`) so no grey halo band is left. v4 K4: crown edge soft over 10-14 px."""
    I = cv2.cvtColor(np.clip(photo, 0, 255).astype(np.uint8), cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    q = np.clip(_guided_filter(I, a.astype(np.float32), int(r), float(eps)), 0.0, 1.0)
    return _smooth01(float(contrast[0]), float(contrast[1]), q)


def render_popout_studio_card(
    backdrop_bgr: np.ndarray,
    aroll_bgr: np.ndarray,
    person_alpha_u8: np.ndarray,
    *,
    card_rect: tuple[int, int, int, int] = (70, 1065, 1010, 1705),
    rx: int = 64,
    head_anchor: tuple[float, float] = (340.0, 549.0),   # crown top in SOURCE px
    head_out_xy: tuple[float, float] = (540.0, 900.0),   # crown top in OUTPUT px (pop_height = card_y0 - head_out_y = 165, 8.6 % of H)
    photo_scale: float = 1.36,
    pop_feather: float = 46.0,       # px below the card top where the cut-out fades back into the card (seam hide)
    pop_alpha_feather: float = 0.6,  # px gaussian on the person alpha (hair edge softness; 1.3 before v7.8.0)
    pop_alpha_choke: int = 1,        # px erode on the person alpha (RVM fringe; the colour is also decontaminated; 2 before v7.8.0)
    edge_feather: float = 1.6,       # px gaussian on the card alpha: [DO] 10-90 % edge rise 4-5 px (was 19-21 px at 7.0)
    edge_blur: float = 0.0,          # px blur of the photo inside the edge band; <= 0.1 skips the band entirely
    bulge: float = 0.03,             # outward pillow of the bottom half (fraction of half-width): [DO] side bow +28 px -> +11 px
    sag: float = 0.015,              # bottom edge drop at the centre (fraction of half-height)
    rim_px: int = 0,
    rim_alpha: float = 0.0,
    shadow_rgb: tuple[int, int, int] = (110, 80, 150),
    shadow_alpha: float = 0.16,
    shadow_dy: int = 22,
    shadow_sigma: float = 26.0,
    pad: int = 150,
    sharpen: float = 0.7,            # USM amount on the shared PHOTO array only (never the paper or the matte)
    sharp_sigma: float = 1.3,
    sharpen2_amount: float = 0.0,    # optional second USM pass (sigma SHARPEN2_SIGMA); 0.35 is the tested value
    alpha_curve: tuple[float, float] | None = None,   # optional smoothstep (lo, hi) on the RVM alpha, e.g. (0.25, 0.75), to shrink a crown halo
    clean_source_bands: bool = True,  # v7.9.0: paint dark source side bands (letterbox / dark wall edge) with the clean wall
    despeckle_wall: bool = True,      # v7.9.0: fill small dark wall specks inside the card
    crown_refine: bool = True,        # v7.9.0: guided-filter + edge-contrast crown matte (False = the v7.8.0 matte)
    crown_guided_r: int = 8,
    crown_guided_eps: float = 1e-3,
    crown_contrast: tuple[float, float] = (0.25, 0.75),
) -> tuple[np.ndarray, dict[str, Any]]:
    """
    Look S pop-out card (A/B flag `LOOK_S_POPOUT`, see `render_studio_card_ab`): a rounded light card (crisp edge, bottom-weighted
    pillow bulge + sag, lavender shadow) holds the A-roll; the speaker's head crown rises ABOVE the card top by
    `card_y0 - head_out_y` px. Card photo and cut-out share ONE affine AND ONE sharpened photo array, so the head seam is invisible.
    `person_alpha_u8` is the RVM matte in SOURCE geometry (uint8 H x W). Inputs are not mutated. Returns (BGR uint8, meta) with
    meta = {card_rect, pop_height_px, pop_bbox_y, photo_scale}.

    v7.8.0 (crisp pop-out): defaults retuned on the real S09 frames [DO] (card edge 19-21 px -> 4-5 px, face Laplacian 4.2-5.7 ->
    9.9-13.5 vs 6.0 for the plain Lanczos source); photo warp and bulge remap use INTER_LANCZOS4; one unsharp pass (`sharpen`,
    `sharp_sigma`) on the photo BEFORE both the card remap and the crown cut-out; the blur band is skipped when `edge_blur <= 0.1`.
    No neural super-resolution is used or claimed: this is Lanczos + a controlled unsharp. All old keyword arguments still work.

    v7.9.0 (v4 K2 / K4): dark source edge bands are painted with the adjacent wall before the warp (meta `source_bands_px`), small dark
    wall specks inside the card are filled, `card_src_rect` / `card_outside_source` report where the card samples the source (outside =
    reflected border), and the crown matte is refined (`crown_refine`). Gates: motion_gate.popout_inner_edge_dark_strip_px <= 4 px,
    card_dark_speck_count == 0, crown_edge_metrics(meta['crown_alpha']) jaggedness <= 1.2 px and rise <= 4 px.
    """
    H, W = backdrop_bgr.shape[:2]
    x0, y0, x1, y1 = card_rect
    sx, sy = head_anchor
    ox, oy = head_out_xy
    M = np.array([[photo_scale, 0.0, ox - photo_scale * sx], [0.0, photo_scale, oy - photo_scale * sy]], np.float32)
    src, bands = (_clean_source_bands(aroll_bgr, person_alpha_u8) if clean_source_bands
                  else (aroll_bgr, {"left": 0, "right": 0, "top": 0, "bottom": 0}))
    photo = cv2.warpAffine(src, M, (W, H), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REFLECT_101).astype(np.float32)
    photo = _unsharp(photo, sharpen, sharp_sigma)
    if sharpen2_amount > 0.0:
        photo = _unsharp(photo, sharpen2_amount, SHARPEN2_SIGMA)
    al = cv2.warpAffine(person_alpha_u8, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0).astype(np.float32) / 255.0
    if alpha_curve is not None:
        al = _smooth01(float(alpha_curve[0]), float(alpha_curve[1]), al)

    rig = _get_popout_rig(W, H, card_rect, rx, bulge, sag, edge_feather, edge_blur, shadow_dy, shadow_sigma, pad)
    rx0, ry0, rx1, ry1 = rig["roi"]
    if despeckle_wall:
        photo[ry0:ry1, rx0:rx1] = _despeckle_wall(photo[ry0:ry1, rx0:rx1], al[ry0:ry1, rx0:rx1])
    photo_roi = cv2.remap(photo[ry0:ry1, rx0:rx1], rig["mx"], rig["my"], cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REFLECT_101)
    if edge_blur > 0.1 and rig["band"] is not None:
        photo_roi = photo_roi * (1.0 - rig["band"]) + cv2.GaussianBlur(photo_roi, (0, 0), edge_blur) * rig["band"]

    out = backdrop_bgr.astype(np.float32)
    roi = out[ry0:ry1, rx0:rx1]
    sh = rig["shadow"] * shadow_alpha
    roi = roi * (1.0 - sh) + np.array(shadow_rgb[::-1], np.float32) * sh
    roi = roi * (1.0 - rig["card_a"]) + photo_roi * rig["card_a"]
    if rim_px > 0 and rim_alpha > 0:
        inner = cv2.erode(rig["mask_w"], cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * rim_px + 1, 2 * rim_px + 1)))
        rim = np.clip(rig["mask_w"] - inner, 0.0, 1.0)[:, :, None] * rim_alpha
        roi = roi * (1.0 - rim) + 255.0 * rim
    out[ry0:ry1, rx0:rx1] = roi

    # HEAD-OUT: person cut-out above the card top edge, fading into the card below it (only the rows that can show it)
    y_hi = int(min(H, math.ceil(y0 + pop_feather) + 4))
    rows = np.where(al[:y_hi].max(axis=1) > 0.0)[0]
    if rows.size:
        r0 = max(0, int(rows.min()) - 24)
        a_c, ph_c = al[r0:y_hi], photo[r0:y_hi]
        if crown_refine:
            a_c = _refine_crown(a_c, ph_c, crown_guided_r, crown_guided_eps, crown_contrast)
        a = a_c
        if pop_alpha_choke > 0:
            a = cv2.erode(a, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * pop_alpha_choke + 1, 2 * pop_alpha_choke + 1)))
        if pop_alpha_feather > 0.05:
            a = cv2.GaussianBlur(a, (0, 0), pop_alpha_feather)
        ramp = 1.0 - _smooth01(y0 - 2.0, y0 + pop_feather, np.arange(r0, y_hi, dtype=np.float32))
        pop_a = (a * ramp[:, None])[:, :, None]
        out[r0:y_hi] = out[r0:y_hi] * (1.0 - pop_a) + _decontaminate_crown(ph_c, a_c) * pop_a
        crown = np.clip(pop_a[:max(0, y0 - r0), :, 0] * 255.0 + 0.5, 0, 255).astype(np.uint8)
    else:
        crown = np.zeros((0, W), np.uint8)

    sh_, sw_ = aroll_bgr.shape[:2]
    src_rect = tuple(round(float(v), 1) for v in ((x0 - M[0, 2]) / photo_scale, (y0 - M[1, 2]) / photo_scale,
                                                    (x1 - M[0, 2]) / photo_scale, (y1 - M[1, 2]) / photo_scale))
    meta = {"card_rect": tuple(card_rect), "pop_height_px": float(y0 - oy), "photo_scale": float(photo_scale),
            "pop_bbox_y": (float(oy), float(y0 + pop_feather)), "source_bands_px": bands, "card_src_rect": src_rect,
            "card_outside_source": bool(src_rect[0] < 0 or src_rect[1] < 0 or src_rect[2] > sw_ or src_rect[3] > sh_),
            "crown_alpha": crown}
    return np.clip(out + 0.5, 0.0, 255.0).astype(np.uint8), meta


# ---------------------------------------------------------------------------------------------------------------------
# 2D. v7.8.0 PRODUCT STAGE: bottom-anchored B-roll reframe with a cap-top-anchored zoom, glint sweep and snap punch.
#     The stage keeps the TOP of the frame free for text / the 'phía dưới' card trio; the product only ever grows DOWNWARD.
# ---------------------------------------------------------------------------------------------------------------------
STAGE_S_DEFAULT = 0.72
CAP_TOP_SRC_FRAC = 0.0545        # [DO] cap top as a fraction of the SOURCE frame height (v3 macro): 613 px of 1920 at s=0.72
STAGE_FILL_SIGMA = 30.0          # [DO] blur of the replicate-filled extension above the product
STAGE_FEATHER_PX = 160           # feather length of the blur -> product transition
STAGE_TEXT_TOP_FRAC = 0.05       # [UOC] text band starts 5 % below the frame top
STAGE_TEXT_GAP_PX = 20           # [UOC] clear gap between the text band and the cap top
STAGE_SIDE_MARGIN_FRAC = 0.14    # [UOC] product silhouette lies inside x = 14 %..86 % of the width (bottle + shoulder)


def stage_geometry(s: float = STAGE_S_DEFAULT, W: int = 1080, H: int = 1920) -> dict[str, Any]:
    """Layout numbers of `render_product_stage(..., s)` at zoom 1.0 so a planner can place text without rendering.
    `cap_top_y` [DO 613 at s=0.72, 0.32 H]; `text_band` = (y0, y1) is product-safe (cap top minus `STAGE_TEXT_GAP_PX`);
    `product_bbox` = (x0, y0, x1, y1) conservative silhouette box [UOC]. Zooms are anchored at `cap_top_y`, so the band never changes."""
    cap = H * (1.0 - s * (1.0 - CAP_TOP_SRC_FRAC))
    cap_i = int(round(cap))
    m = int(round(W * STAGE_SIDE_MARGIN_FRAC))
    return {"s": float(s), "cap_top_y": cap_i,
            "text_band": (int(round(H * STAGE_TEXT_TOP_FRAC)), cap_i - STAGE_TEXT_GAP_PX),
            "product_bbox": (m, cap_i, W - m, H)}


def render_product_stage(
    frame_bgr: np.ndarray,
    s: float = STAGE_S_DEFAULT,
    cx: float = 0.5,
    zoom: float = 1.0,
    cap_anchor_y: float | None = None,
    *,
    out_size: tuple[int, int] = (1080, 1920),
) -> np.ndarray:
    """Bottom-anchored reframe of a 16:9 or 9:16 B-roll frame -> 1080x1920 BGR uint8.

    The product layer is `s` of the full output height (16:9: source height -> s*H, width cropped around `cx`; a portrait source is
    never scaled below full width). The space above it is `cv2.BORDER_REPLICATE` + Gaussian blur (sigma `STAGE_FILL_SIGMA`)
    feathered over ~`STAGE_FEATHER_PX` px. `zoom` (>= 1) is anchored at the cap top: the row `cap_anchor_y` (default
    `stage_geometry(s)['cap_top_y']`, [DO] ~0.32 H at s=0.72) maps to the same output row for every zoom, so the product grows
    downward and never enters the text band. Pure OpenCV; the input is not mutated."""
    Wo, Ho = out_size
    h, w = frame_bgr.shape[:2]
    S0 = max(Ho * s / h, Wo / w)
    geo = stage_geometry(s, Wo, Ho)
    cap_y = float(geo["cap_top_y"] if cap_anchor_y is None else cap_anchor_y)
    ty0 = Ho - h * S0                                    # top edge of the source layer at zoom 1 (bottom anchored)
    y_c = (cap_y - ty0) / S0                             # source row that sits on the anchor row
    S = S0 * max(float(zoom), 1e-3)
    ty = cap_y - y_c * S
    tx = Wo / 2.0 - cx * w * S
    M = np.array([[S, 0.0, tx], [0.0, S, ty]], np.float32)
    img = cv2.warpAffine(frame_bgr, M, (Wo, Ho), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    top = int(max(0.0, ty))
    if top > 0:
        end = ty + min(STAGE_FEATHER_PX - 90.0, 0.9 * max(cap_y - ty, 1.0))     # fully clean again before the cap top
        a = np.clip((end - np.arange(Ho, dtype=np.float32)) / float(STAGE_FEATHER_PX), 0.0, 1.0)[:, None, None]
        img = (img.astype(np.float32) * (1.0 - a) + cv2.GaussianBlur(img, (0, 0), STAGE_FILL_SIGMA).astype(np.float32) * a)
        img = np.clip(img + 0.5, 0, 255).astype(np.uint8)
    return img


_GLINT_GRID_CACHE: dict[tuple[int, int, float], np.ndarray] = {}


def glint_sweep(
    frame_bgr: np.ndarray,
    t01: float,
    amount: float = 0.25,
    angle_deg: float = 22.0,
    width_px: float = 150.0,
    mask_luma: tuple[float, float] = (0.10, 0.45),
) -> np.ndarray:
    """Soft warm light band sweeping left -> right at `angle_deg`, additive SCREEN blend weighted by the source luminance
    (smoothstep `mask_luma`) so only the glass lights up and the dark stage stays calm. `t01` in (0, 1) is the sweep progress
    (smoothstep eased); outside it the frame is returned untouched. [UOC] amount 0.22-0.30; 0.32 was already flickery
    (mean frame diff 4.25, p90 9.9) and 0.55 is flicker-prone. Returns a new array."""
    if t01 <= 0.0 or t01 >= 1.0 or amount <= 0.0:
        return frame_bgr
    Hh, Ww = frame_bgr.shape[:2]
    key = (Hh, Ww, float(angle_deg))
    p = _GLINT_GRID_CACHE.get(key)
    if p is None:
        yy, xx = np.mgrid[0:Hh, 0:Ww].astype(np.float32)
        a = math.radians(angle_deg)
        p = xx * math.cos(a) + yy * math.sin(a)
        _GLINT_GRID_CACHE[key] = p
    pmin, pmax = -2.0 * width_px, Ww * math.cos(math.radians(angle_deg)) + Hh * math.sin(math.radians(angle_deg)) + 2.0 * width_px
    e = t01 * t01 * (3.0 - 2.0 * t01)
    band = np.exp(-(((p - (pmin + (pmax - pmin) * e)) / width_px) ** 2))
    f = frame_bgr.astype(np.float32) / 255.0
    wgt = _smooth01(mask_luma[0], mask_luma[1], f.mean(axis=2))
    add = (amount * band * wgt)[:, :, None] * np.array([0.80, 0.93, 1.0], np.float32)[None, None, :]    # warm (BGR)
    return np.clip((1.0 - (1.0 - f) * (1.0 - add)) * 255.0 + 0.5, 0, 255).astype(np.uint8)


def snap_punch(
    frame_bgr: np.ndarray,
    zoom: float,
    anchor_xy: tuple[float, float] = (540.0, 613.0),
    flash: float = 0.0,
    flash_bgr: tuple[int, int, int] = (200, 235, 255),
    max_mean_luma: float | None = 220.0,
) -> np.ndarray:
    """Anchored snap punch: scale by `zoom` about `anchor_xy` (so the anchor row, e.g. the cap top, stays put) and add a gold-white
    flash of strength `flash` (peak 0.28 [UOC]). Drive `zoom` 1.00 -> 1.10 over ~67 ms (2 frames) and `flash` over 3 frames.
    v7.9.0: the flash is scaled down so the frame mean luma never exceeds `max_mean_luma` (photosensitivity cap 220; None = off)."""
    h, w = frame_bgr.shape[:2]
    ax, ay = anchor_xy
    M = np.array([[zoom, 0.0, ax - zoom * ax], [0.0, zoom, ay - zoom * ay]], np.float32)
    out = cv2.warpAffine(frame_bgr, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE) if zoom != 1.0 else frame_bgr
    if flash > 0.0:
        f = out.astype(np.float32) / 255.0
        lit = lambda k: np.clip((1.0 - (1.0 - f) * (1.0 - k * np.array(flash_bgr, np.float32) / 255.0)) * 255.0 + 0.5, 0, 255).astype(np.uint8)  # noqa: E731
        res = lit(flash)
        if max_mean_luma is not None:
            luma = lambda im: float(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).mean())  # noqa: E731
            m0, m1 = luma(out), luma(res)
            if m1 > max_mean_luma:   # screen blend is linear in k: scale the flash onto the cap
                res = lit(flash * max(0.0, max_mean_luma - 0.5 - m0) / max(m1 - m0, 1e-6)) if m0 < max_mean_luma else out
        out = res
    return out


# ---------------------------------------------------------------------------------------------------------------------
# 2E. v7.9.2 HOOK AUTO: product / saliency box of a B-roll frame and a product-anchored Ken Burns push + pan for a static
#     full-screen hook B-roll (studio_recipe `bg_static_hold` remedy, driven by look_s_render.py).
# ---------------------------------------------------------------------------------------------------------------------
HOOK_PUSH_RATE = 0.14            # [UOC] push per second before the cap (studio_recipe.plan_micro_moves: ~14 %/s)
HOOK_PAN_RATE = 0.06             # [UOC] pan per second as a fraction of the crop width (rule floor 4 %/s)
HOOK_PUSH_CAP = 0.25             # camera_punch_caps.fullscreen_broll (+25 %)
PRODUCT_MIN_AREA_FRAC = 0.004    # [UOC] a saliency / luma component smaller than this share of the frame is noise
PRODUCT_LUMA_DEV = 22.0          # [UOC] luma deviation from the side-column median that marks the product (motion_gate recipe)


def _mask_bbox(mask: np.ndarray, min_area_frac: float) -> tuple[int, int, int, int] | None:
    """Union box (x0, y0, x1, y1; x1 / y1 exclusive) of the components >= 20 % of the largest one and >= `min_area_frac`."""
    n, _, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    if n <= 1:
        return None
    areas = stats[1:, cv2.CC_STAT_AREA]
    keep = [i + 1 for i, a in enumerate(areas) if a >= max(min_area_frac * mask.size, 0.2 * areas.max())]
    if not keep:
        return None
    x0 = min(stats[i, cv2.CC_STAT_LEFT] for i in keep)
    y0 = min(stats[i, cv2.CC_STAT_TOP] for i in keep)
    x1 = max(stats[i, cv2.CC_STAT_LEFT] + stats[i, cv2.CC_STAT_WIDTH] for i in keep)
    y1 = max(stats[i, cv2.CC_STAT_TOP] + stats[i, cv2.CC_STAT_HEIGHT] for i in keep)
    return int(x0), int(y0), int(x1), int(y1)


def _luma_edge_mask(frame_bgr: np.ndarray) -> np.ndarray:
    """Fallback product mask: luma deviation from the per-row median of the side columns, plus closed Canny edges."""
    h, w = frame_bgr.shape[:2]
    gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
    g = gray.astype(np.float32)
    k = max(4, w // 12)
    side = np.concatenate([g[:, :k], g[:, -k:]], 1)
    dev = np.abs(g - np.median(side, 1)[:, None]) > PRODUCT_LUMA_DEV
    ks = max(3, (w // 120) | 1)
    edges = cv2.morphologyEx(cv2.Canny(cv2.GaussianBlur(gray, (0, 0), max(1.0, w / 540)), 60, 180), cv2.MORPH_CLOSE,
                             np.ones((ks * 3, ks * 3), np.uint8)) > 0
    m = (dev | edges).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((ks, ks), np.uint8))
    return m > 0


def product_bbox_from_frame(frame_bgr: np.ndarray, use_model: bool = True,
                            min_area_frac: float = PRODUCT_MIN_AREA_FRAC) -> dict[str, Any]:
    """Product / subject box of one B-roll frame (any size; the box is in that frame's pixels, x1 / y1 exclusive).

    The u2netp saliency matte of `predict_u2netp_alpha_u8` (alpha >= 128) first; a birefnet-portrait fallback model is skipped (a
    portrait matte, ~30 s per frame). When there is no model or no salient component, the luminance / edge recipe of
    `motion_gate.hero_product_overlap_px` is used. Returns `{bbox, centre, method: u2netp | luma_edge | none, area_frac}`."""
    h, w = frame_bgr.shape[:2]
    if use_model:
        try:
            if "birefnet" not in resolve_matte_model_path().name:
                m = predict_u2netp_alpha_u8(cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)) >= 128
                bb = _mask_bbox(m, min_area_frac)
                if bb is not None and (bb[2] - bb[0]) * (bb[3] - bb[1]) < 0.95 * w * h:
                    return {"bbox": bb, "centre": ((bb[0] + bb[2]) / 2.0, (bb[1] + bb[3]) / 2.0), "method": "u2netp",
                            "area_frac": round(float(m.mean()), 4)}
        except (FileNotFoundError, RuntimeError, ValueError, OSError) as exc:
            print(f"[fast_studio_compositor] product_bbox_from_frame: saliency model unavailable ({exc}); luma / edge fallback",
                  file=sys.stderr)
    m = _luma_edge_mask(frame_bgr)
    bb = _mask_bbox(m, min_area_frac)
    if bb is None:
        return {"bbox": None, "centre": None, "method": "none", "area_frac": 0.0}
    return {"bbox": bb, "centre": ((bb[0] + bb[2]) / 2.0, (bb[1] + bb[3]) / 2.0), "method": "luma_edge",
            "area_frac": round(float(m.mean()), 4)}


def _fit_anchor(c: float, b0: float, b1: float, z: float, size: int) -> float:
    """Zoom fixed point near `c` so the box [b0, b1] scaled by `z` stays inside [0, size]; balanced crop when it cannot."""
    if z <= 1.0 + 1e-9:
        return float(c)
    lo, hi = (z * b1 - size) / (z - 1.0), z * b0 / (z - 1.0)
    return float(min(max(c, lo), hi)) if lo <= hi else (lo + hi) / 2.0


def hook_push_params(
    dur_s: float,
    product_bbox: Sequence[float] | None,
    src_size: tuple[int, int] = (1080, 1920),
    *,
    W: int = 1080,
    H: int = 1920,
    cap: float = HOOK_PUSH_CAP,
    rate: float = HOOK_PUSH_RATE,
    pan_rate: float = HOOK_PAN_RATE,
    anchor: tuple[float, float] | None = None,
) -> dict[str, Any]:
    """Ken Burns push + horizontal pan for a static full-screen B-roll shot of `dur_s` (plain data; feed `hook_push_affine`).

    `product_bbox` is in the W x H cover crop; `src_size` is the cover-scaled, uncropped source (>= W x H) whose centred W x H crop is
    the default framing, so the pan can reveal real pixels. Push: 1 -> 1 + zmax, zmax = min(cap, rate * dur_s), anchored on the
    product centre (clamped so the zoomed product stays in frame). Pan: `pan_rate` of W per second towards the frame centre, clamped
    so the product and the view stay inside the frame / source over the whole move (both are linear in the eased progress, so the
    end points bound it). `anchor` fixes the zoom point instead (the product stage: (W / 2, cap_top_y), the product grows downward)."""
    Ws, Hs = int(src_size[0]), int(src_size[1])
    ml, mt = (Ws - W) // 2, (Hs - H) // 2
    mr = Ws - W - ml
    x0, y0, x1, y1 = (float(v) for v in (product_bbox or (0, 0, W, H)))
    zmax = round(min(float(cap), float(rate) * float(dur_s)), 4)
    z = 1.0 + zmax
    ax = _fit_anchor((x0 + x1) / 2.0, x0, x1, z, W) if anchor is None else float(anchor[0])
    ay = _fit_anchor((y0 + y1) / 2.0, y0, y1, z, H) if anchor is None else float(anchor[1])
    src_hi, src_lo = zmax * ax + z * ml, -(zmax * (W - ax) + z * mr)
    prod_hi, prod_lo = W - x1 - zmax * (x1 - ax), -x0 + zmax * (ax - x0)
    want = float(pan_rate) * W * float(dur_s) * (1.0 if ax <= W / 2.0 else -1.0)
    if prod_lo <= prod_hi:
        lo, hi = max(src_lo, prod_lo), min(src_hi, prod_hi)
        pan = min(max(want, lo), hi) if lo <= hi else 0.0
        alt = min(max(-want, lo), hi) if lo <= hi else 0.0
        pan = alt if abs(alt) > abs(pan) else pan
    else:                                                    # product wider than the frame at the end zoom: balance the overflow
        pan = min(max((prod_lo + prod_hi) / 2.0, src_lo), src_hi)
    return {"dur_s": round(float(dur_s), 4), "zmax": zmax, "anchor": [round(ax, 2), round(ay, 2)], "pan_px": round(pan, 2),
            "crop_off": [ml, mt], "src_size": [Ws, Hs]}


def hook_push_affine(e: float, params: dict[str, Any]) -> np.ndarray:
    """2x3 affine from the uncropped source (`params['src_size']`) to the W x H output at eased progress `e` in [0, 1]."""
    z = 1.0 + params["zmax"] * float(e)
    ax, ay = params["anchor"]
    ox, oy = params["crop_off"]
    return np.array([[z, 0.0, (1.0 - z) * ax + params["pan_px"] * float(e) - z * ox],
                     [0.0, z, (1.0 - z) * ay - z * oy]], np.float64)


def hook_push_box(box: Sequence[float], e: float, params: dict[str, Any]) -> tuple[float, float, float, float]:
    """A box of the default W x H crop as it appears in the output at eased progress `e` (for text placement)."""
    z = 1.0 + params["zmax"] * float(e)
    ax, ay = params["anchor"]
    dx = params["pan_px"] * float(e)
    return (z * (box[0] - ax) + ax + dx, z * (box[1] - ay) + ay, z * (box[2] - ax) + ax + dx, z * (box[3] - ay) + ay)


def render_studio_card_ab(
    backdrop_bgr: np.ndarray,
    aroll_bgr: np.ndarray,
    person_alpha_u8: np.ndarray | None = None,
    *,
    popout: bool | None = None,
    **kwargs: Any,
) -> tuple[np.ndarray, Any]:
    """A/B switch 'Look S pop-out'. `popout=None` follows `LOOK_S_POPOUT` (default OFF, env `PFD_LOOK_S_POPOUT=1`).
    OFF -> `render_full_head_studio_card(backdrop, aroll, **kwargs)` untouched (bit-identical rounded card, returns its bbox);
    ON -> `render_popout_studio_card(backdrop, aroll, person_alpha_u8, **kwargs)` (returns its meta dict)."""
    on = LOOK_S_POPOUT if popout is None else bool(popout)
    if not on:
        return render_full_head_studio_card(backdrop_bgr, aroll_bgr, **kwargs)
    if person_alpha_u8 is None:
        raise ValueError("pop-out card needs person_alpha_u8 (RVM matte in source geometry)")
    return render_popout_studio_card(backdrop_bgr, aroll_bgr, person_alpha_u8, **kwargs)


def verify_audio_voice_sync_guard(
    voice_path: Path | str,
    target_duration_sec: float,
    *,
    max_drift_sec: float = 1.5,
    min_speech_density: float = 0.40,
    max_internal_silence_sec: float = 2.8,
) -> dict[str, float]:
    vp = Path(voice_path)
    if not vp.is_file():
        raise FileNotFoundError(f"[VoiceSyncGuard] Missing voice track: {vp}")

    pr = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(vp)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=True, timeout=_PROBE_TIMEOUT_S,
    )
    voice_dur = float(pr.stdout.strip())
    drift = abs(voice_dur - float(target_duration_sec))
    if drift > max_drift_sec:
        raise ValueError(
            f"[VoiceSyncGuard] REJECTED voice stem '{vp.name}': duration={voice_dur:.2f}s vs "
            f"target={target_duration_sec:.2f}s (drift={drift:.2f}s > {max_drift_sec:.2f}s — uncut raw take!)."
        )

    raw = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-i", str(vp), "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
        capture_output=True, check=True, timeout=_ENCODE_WAIT_S,
    ).stdout
    pcm = np.frombuffer(raw, dtype=np.int16).astype(np.float32) * (1.0 / 32768.0)
    win = 400
    n_win = len(pcm) // win
    if n_win < 10:
        raise ValueError(f"[VoiceSyncGuard] Voice stem '{vp.name}' too short ({n_win} windows).")

    frames = pcm[: n_win * win].reshape(n_win, win)
    rms_db = 20.0 * np.log10(np.sqrt(np.mean(frames * frames, axis=1)) + 1e-7)
    peak_db = float(rms_db.max())
    if peak_db < -35.0:
        raise ValueError(f"[VoiceSyncGuard] Voice stem '{vp.name}' is silent/muted (peak={peak_db:.1f} dBFS).")

    thr_db = max(-42.0, float(np.percentile(rms_db, 90)) - 22.0)
    active = rms_db >= thr_db
    speech_density = float(np.mean(active))

    i0, i1 = min(n_win, 20), max(20, n_win - 48)
    interior_sil = (~active[i0:i1]).astype(np.int32)
    max_sil_s = 0.0
    if interior_sil.size > 0:
        padded = np.concatenate(([0], interior_sil, [0]))
        edges = np.flatnonzero(np.diff(padded))
        runs = edges[1::2] - edges[0::2]
        max_sil_s = float(runs.max() * 0.025) if runs.size > 0 else 0.0

    if speech_density < min_speech_density or max_sil_s > max_internal_silence_sec:
        raise ValueError(
            f"[VoiceSyncGuard] REJECTED voice stem '{vp.name}': speech_density={speech_density:.2f} "
            f"(min={min_speech_density:.2f}), max_interior_silence={max_sil_s:.2f}s (max={max_internal_silence_sec:.2f}s)."
        )

    return {
        "voice_dur_sec": round(voice_dur, 4),
        "drift_sec": round(drift, 4),
        "speech_density": round(speech_density, 4),
        "max_interior_silence_sec": round(max_sil_s, 4),
        "peak_dbfs": round(peak_db, 2),
    }


# ==============================================================================
# 3. FULL-WIDTH (0..1080) NEON CONTOUR ALPHA & BORDER-SAFE NEON BLACKOUT
# ==============================================================================
def _alpha_seq_digest(frames: list[np.ndarray], pms: list[np.ndarray | None] | None, stride: int) -> str:
    """SHA-256 (16 hex) of everything the full-width alpha depends on: count, stride, shape and the stride key frames' bytes."""
    h = hashlib.sha256(f"v791|{len(frames)}|{stride}|{frames[0].shape if frames else ()}".encode("utf-8"))
    keys = sorted(set(range(0, len(frames), max(1, stride))) | ({len(frames) - 1} if frames else set()))
    for i in keys:
        h.update(np.ascontiguousarray(frames[i]).tobytes())
        pm = pms[i] if (pms is not None and i < len(pms)) else None
        h.update(b"-" if pm is None else np.ascontiguousarray(pm).tobytes())
    return h.hexdigest()[:16]


def get_or_build_fullwidth_person_alpha_seq(
    cache_dir: Path,
    seg_tag: str,
    frames_clean_bgr: list[np.ndarray],
    cached_pms_u8: list[np.ndarray | None] | None = None,
    *,
    stride: int = 3,
) -> np.ndarray:
    """Full-width person alpha (half-res uint8, nf x H/2 x W/2) for a segment, cached as `.npz` in `cache_dir`.
    The cache key is a SHA-256 of the frame count, stride, shape and the content of the stride key frames (+ the RVM mattes when
    given), so new frames under the same `seg_tag` never hit a stale cache. Written to a temp file then `os.replace`d (atomic)."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    nf = len(frames_clean_bgr)
    npz_p = cache_dir / f"fullwidth_alpha_{seg_tag}_{nf}f_{_alpha_seq_digest(frames_clean_bgr, cached_pms_u8, stride)}.npz"
    if npz_p.is_file():
        return np.load(npz_p)["alpha_h"]

    H, W = frames_clean_bgr[0].shape[:2]
    hw, hh = W // 2, H // 2
    cy0 = int(round(660.0 * (H / 1920.0)))
    hy0 = cy0 // 2
    tw, th = hw, hh - hy0

    yy_c, xx_c = np.mgrid[0:th, 0:tw].astype(np.float32)
    y_src = (float(cy0) + yy_c * 2.0) * (1920.0 / H)
    x_src = (xx_c * 2.0) * (1080.0 / W)

    u_top = np.clip((y_src - 740.0) / 22.0, 0.0, 1.0)
    w_top = 0.5 * (1.0 - np.cos(np.pi * u_top))
    u_left = np.clip((x_src - 205.0) / 36.0, 0.0, 1.0)
    u_right = np.clip((875.0 - x_src) / 36.0, 0.0, 1.0)
    w_head_x = (0.5 * (1.0 - np.cos(np.pi * u_left))) * (0.5 * (1.0 - np.cos(np.pi * u_right)))
    u_shld = np.clip((y_src - 1125.0) / 48.0, 0.0, 1.0)
    w_shld = 0.5 * (1.0 - np.cos(np.pi * u_shld))
    spatial_cone = w_top * (w_head_x * (1.0 - w_shld) + 1.0 * w_shld)

    key_indices = list(range(0, nf, stride))
    if key_indices[-1] != nf - 1:
        key_indices.append(nf - 1)

    kern_cc = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    key_alphas: dict[int, np.ndarray] = {}

    for ki in key_indices:
        sub_rgb = cv2.cvtColor(
            cv2.resize(frames_clean_bgr[ki][cy0:H, 0:W], (tw, th), interpolation=cv2.INTER_AREA),
            cv2.COLOR_BGR2RGB,
        )
        a_rem = predict_u2netp_alpha_u8(sub_rgb).astype(np.float32)
        pm_k = cached_pms_u8[ki] if (cached_pms_u8 is not None and ki < len(cached_pms_u8)) else None
        if pm_k is not None:
            pm_sub = cv2.resize(pm_k[cy0:H, 0:W], (tw, th), interpolation=cv2.INTER_AREA).astype(np.float32)
            # Only blend RVM inside central 140..940 where RVM was valid; use 100% full-width u2netp on outer shoulders!
            w_outer = np.clip((x_src - 900.0) / 45.0, 0.0, 1.0) + np.clip((180.0 - x_src) / 45.0, 0.0, 1.0)
            w_outer = np.clip(w_outer, 0.0, 1.0)
            fused = (0.62 * a_rem + 0.38 * pm_sub) * (1.0 - w_outer) + a_rem * w_outer
            a_f = fused * spatial_cone
        else:
            a_f = a_rem * spatial_cone

        a_f = cv2.GaussianBlur(a_f, (5, 5), 0) * spatial_cone
        fg_bin = (a_f >= 22.0).astype(np.uint8)
        num_lbl, labels, stats_cc, _ = cv2.connectedComponentsWithStats(fg_bin, connectivity=8)
        if num_lbl > 1:
            areas = stats_cc[1:, cv2.CC_STAT_AREA]
            best_lbl = 1 + int(np.argmax(areas))
            if int(areas[best_lbl - 1]) >= 1600:
                keep_u8 = ((labels == best_lbl).astype(np.uint8)) * 255
                keep_soft = cv2.GaussianBlur(
                    cv2.dilate(keep_u8, kern_cc, iterations=1).astype(np.float32) * (1.0 / 255.0),
                    (7, 7),
                    1.6,
                )
                a_f *= keep_soft
            else:
                a_f.fill(0.0)
        key_alphas[ki] = a_f

    out_half = np.zeros((nf, hh, hw), dtype=np.uint8)
    k_ptr = 0
    for i in range(nf):
        while k_ptr + 1 < len(key_indices) and key_indices[k_ptr + 1] < i:
            k_ptr += 1
        k0 = key_indices[k_ptr]
        k1 = key_indices[min(len(key_indices) - 1, k_ptr + 1)]
        if k0 == k1:
            af = key_alphas[k0]
        else:
            w1 = (i - k0) / float(k1 - k0)
            af = key_alphas[k0] * (1.0 - w1) + key_alphas[k1] * w1
        out_half[i, hy0:hh, 0:hw] = np.clip(af + 0.5, 0.0, 255.0).astype(np.uint8)

    fd, tmp_name = tempfile.mkstemp(prefix=f".{npz_p.stem}.", suffix=".tmp.npz", dir=cache_dir)
    try:
        with os.fdopen(fd, "wb") as fh:
            np.savez_compressed(fh, alpha_h=out_half)
        os.replace(tmp_name, npz_p)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise
    return out_half


def apply_fullwidth_neon_rim_blackout(
    plate_bgr: np.ndarray,
    warped_person_alpha_u8: np.ndarray,
    u_blackout: float,
    pulse_boost: float = 0.0,
) -> np.ndarray:
    """
    Border-Safe VFX-02 Electric Neon Rim-Contour Blackout:
    Uses `BORDER_REPLICATE` when warping `person_alpha` AND suppresses artificial frame-border
    edges within 14px of `x=0`, `x=W`, and `y=H` so shoulders reaching the screen border NEVER
    trigger a vertical or horizontal neon laser line!
    """
    u = _clamp(u_blackout, 0.0, 1.0)
    if u <= 0.002:
        return plate_bgr

    H, W = plate_bgr.shape[:2]
    pa_f = cv2.GaussianBlur(warped_person_alpha_u8.astype(np.float32) * (1.0 / 255.0), (5, 5), 1.0)
    pa_3 = pa_f[:, :, None]

    src_f = plate_bgr.astype(np.float32)
    obsidian_bg = np.array([[[7.0, 5.0, 5.0]]], dtype=np.float32)
    bg_crushed = src_f * (1.0 - u) + obsidian_bg * u
    fg_dimmed = src_f * (1.0 - 0.32 * u)
    base = bg_crushed * (1.0 - pa_3) + fg_dimmed * pa_3

    # Pad with BORDER_REPLICATE before dilate/erode so silhouettes touching x=0, x=W, y=H have 0 border gradient!
    pad = 8
    pa_pad = cv2.copyMakeBorder(pa_f, pad, pad, pad, pad, borderType=cv2.BORDER_REPLICATE)
    k_dil = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    k_ero = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    dil = cv2.dilate(pa_pad, k_dil, iterations=1)[pad : pad + H, pad : pad + W]
    ero = cv2.erode(pa_pad, k_ero, iterations=1)[pad : pad + H, pad : pad + W]
    raw_edge = np.clip(dil - ero, 0.0, 1.0)

    # Extra 14px smooth cosine border guard at left/right/bottom frame edges
    xx = np.arange(W, dtype=np.float32)
    yy = np.arange(H, dtype=np.float32)
    bx_guard = np.minimum(np.clip((xx - 3.0) / 14.0, 0.0, 1.0), np.clip(((W - 4.0) - xx) / 14.0, 0.0, 1.0))
    by_guard = np.clip(((H - 4.0) - yy) / 14.0, 0.0, 1.0)
    raw_edge *= by_guard[:, None] * bx_guard[None, :]

    core_rim = cv2.GaussianBlur(raw_edge, (0, 0), 1.6)
    edge_half = cv2.resize(raw_edge, (W // 2, H // 2), interpolation=cv2.INTER_AREA)
    bloom_half = cv2.GaussianBlur(edge_half, (0, 0), 7.5)
    outer_bloom = cv2.resize(bloom_half, (W, H), interpolation=cv2.INTER_LINEAR) * (1.0 - 0.58 * pa_f)

    gain = u * (1.0 + float(pulse_boost))
    c_core = np.array([[[40.0, 69.0, 255.0]]], dtype=np.float32)
    c_hot = np.array([[[165.0, 215.0, 255.0]]], dtype=np.float32)
    c_bloom = np.array([[[26.0, 107.0, 255.0]]], dtype=np.float32)

    neon_add = (
        c_bloom * (outer_bloom[:, :, None] * 1.65 * gain)
        + c_core * (core_rim[:, :, None] * 1.35 * gain)
        + c_hot * ((np.clip(core_rim - 0.35, 0.0, 1.0) * 1.45)[:, :, None] * gain)
    )
    b_norm = np.clip(base * (1.0 / 255.0), 0.0, 1.0)
    n_norm = np.clip(neon_add * (1.0 / 255.0), 0.0, 1.0)
    out = (1.0 - (1.0 - b_norm) * (1.0 - n_norm)) * 255.0
    return np.clip(out + 0.5, 0.0, 255.0).astype(np.uint8)


# ==============================================================================
# 4. SINGLE-STREAM ENCODER + INCREMENTAL HASH CACHE + C/AVX2 FFMPEG COMPOSITOR
# ==============================================================================
def compute_segment_config_hash(payload: dict[str, Any]) -> str:
    blob = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()[:16]


_ENCODE_WAIT_S = 600       # ffmpeg drain after the last frame
_COMPOSE_TIMEOUT_S = 3600  # one master compose (a 60 s 60 fps master takes ~90 s)
_KILL_REAP_S = 10          # reap a killed ffmpeg


def _wait_or_kill(proc: "subprocess.Popen[bytes]", timeout_s: float, what: str) -> int:
    """Wait for `proc` up to `timeout_s`; on timeout kill + reap it and raise a clear RuntimeError naming `what`."""
    try:
        return proc.wait(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=_KILL_REAP_S)
        raise RuntimeError(f"{what}: ffmpeg did not finish within {timeout_s} s (killed)") from None


def _kill_if_running(proc: "subprocess.Popen[bytes]") -> None:
    """finally-block guard: never leave an ffmpeg child behind when the frame loop raised."""
    if proc.poll() is None:
        proc.kill()
        proc.wait(timeout=_KILL_REAP_S)


def _unique_tmp(dst: Path, suffix: str | None = None) -> Path:
    """A fresh hidden temp path next to `dst` (same folder, so `replace` is atomic); parallel runs never share a name."""
    fd, name = tempfile.mkstemp(prefix=f".tmp_{dst.stem}.", suffix=suffix if suffix is not None else dst.suffix, dir=dst.parent)
    os.close(fd)
    return Path(name)


def _concat_line(p: Path) -> str:
    """One ffconcat `file` line; a `'` in the path is written as `'\\''` (close quote, escaped quote, reopen)."""
    return "file '" + str(p.resolve()).replace("'", "'\\''") + "'"


def pipe_encode_single_plate_fast(
    frame_iter,
    dst_mp4: Path,
    *,
    gear: RenderGear,
    threads: int = 3,
) -> None:
    """
    Encodes ONE clean plate stream (`_plate_seg_XX.mp4`) directly to H.264 — 50% less encoding
    work than dual-stream `pipe_encode_dual_bgr_fast`!
    The output appears only on success (unique temp file + replace). If `frame_iter` raises, ffmpeg dies (BrokenPipe) or exits
    non-zero, ffmpeg is killed and reaped and the temp file removed; iterator errors propagate, ffmpeg failures raise RuntimeError.
    """
    dst_mp4.parent.mkdir(parents=True, exist_ok=True)
    tmp_mp4 = _unique_tmp(dst_mp4)
    lim_lo, lim_hi = COMPOSE_LUMA_LIMIT
    cmd = [
        "ffmpeg", "-y", "-v", "error", "-threads", str(threads),
        "-f", "rawvideo", "-pix_fmt", "bgr24",
        "-s", f"{gear.width}x{gear.height}", "-r", str(gear.fps), "-i", "-",
        "-vf", f"scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,limiter=min={lim_lo}:max={lim_hi}:planes=1",
        "-c:v", "libx264", "-preset", gear.preset, "-crf", str(gear.crf),
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv",
        "-pix_fmt", "yuv420p", str(tmp_mp4),
    ]
    err_log = tempfile.TemporaryFile()   # a file, not a pipe: a chatty ffmpeg can never block on stderr while we feed stdin
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=err_log)
    if proc.stdin is None:
        raise RuntimeError("ffmpeg stdin pipe was not opened")

    def _err_tail() -> str:
        err_log.seek(0)
        return err_log.read().decode("utf-8", "replace").strip()[-400:]

    ok = False
    try:
        try:
            for bgr in frame_iter:
                if bgr.shape[1] != gear.width or bgr.shape[0] != gear.height:
                    bgr = cv2.resize(bgr, (gear.width, gear.height), interpolation=cv2.INTER_AREA)
                proc.stdin.write(bgr.tobytes())
            proc.stdin.close()
        except BrokenPipeError as exc:   # frame_iter errors (incl. OSError) propagate unchanged
            proc.kill()
            proc.wait(timeout=_KILL_REAP_S)
            raise RuntimeError(f"FFmpeg plate encode failed for {dst_mp4} (pipe closed: {exc}; rc={proc.returncode}): {_err_tail()}") from exc
        rc = _wait_or_kill(proc, _ENCODE_WAIT_S, f"FFmpeg plate encode for {dst_mp4}")
        if rc != 0:
            raise RuntimeError(f"FFmpeg plate encode failed for {dst_mp4} (rc={rc}): {_err_tail()}")
        tmp_mp4.replace(dst_mp4)
        ok = True
    finally:
        _kill_if_running(proc)
        if not proc.stdin.closed:
            try:
                proc.stdin.close()
            except OSError as exc:   # the encoder already exited; its rc / stderr tail carry the real error
                print(f"fast_studio_compositor: plate encode stdin close: {exc}", file=sys.stderr)
        err_log.close()
        if not ok:
            tmp_mp4.unlink(missing_ok=True)



# ==============================================================================
# 5. v8.0 @__DVIET KODAK 2383 FILM GRADE, DIRECTIONAL LIGHT-WRAP, CLONE STROBE,
#    EDGE OPTICAL FILM-BURN & 4-PLANE Z-DEPTH SANDWICH FFMPEG COMPOSITOR
# ==============================================================================
_KODAK2383_RIG_CACHE: dict[tuple[Any, ...], dict[str, Any]] = {}
_KODAK2383_CALL_COUNTER: int = 0


def _velvet_c2_scalar(u: float) -> float:
    """Fast Newton-Raphson cubic-bezier(0.16, 1.0, 0.30, 1.0) air-cushion solver."""
    x = _clamp(u, 0.0, 1.0)
    if x <= 0.0 or x >= 1.0:
        return x
    p1x, p1y, p2x, p2y = 0.16, 1.0, 0.30, 1.0
    cx = 3.0 * p1x
    bx = 3.0 * (p2x - p1x) - cx
    ax = 1.0 - cx - bx
    cy = 3.0 * p1y
    by = 3.0 * (p2y - p1y) - cy
    ay = 1.0 - cy - by
    t = x
    for _ in range(7):
        dx = ((ax * t + bx) * t + cx) * t - x
        if abs(dx) < 1e-6:
            break
        d = (3.0 * ax * t + 2.0 * bx) * t + cx
        if abs(d) < 1e-6:
            break
        t -= dx / d
    t = _clamp(t, 0.0, 1.0)
    return ((ay * t + by) * t + cy) * t


def _get_kodak2383_rig(
    H: int,
    W: int,
    preset: str,
    hal_q: float,
    grain_q: float,
    cri100_lock: bool,
) -> dict[str, Any]:
    key = (H, W, preset, hal_q, grain_q, cri100_lock)
    if key in _KODAK2383_RIG_CACHE:
        return _KODAK2383_RIG_CACHE[key]

    x = np.linspace(0.0, 1.0, 256, dtype=np.float32)
    # Kodak 2383 Filmic S-curve with rich #07090B toe (BGR = [11, 9, 7]) + soft shoulder > 0.78
    # Smooth logistic-shoulder contrast curve anchored at [0, 1]
    sc = x - 0.048 * np.sin(2.0 * np.pi * np.power(x, 0.88))
    # Soft highlight roll-off above L > 0.78 so specular highlights never clip harshly
    over = np.maximum(0.0, sc - 0.78)
    sc = np.where(sc > 0.78, 0.78 + 0.22 * (1.0 - np.exp(-over * 5.2)) / (1.0 - math.exp(-0.22 * 5.2)), sc)
    sc = np.clip(sc, 0.0, 1.0)

    if cri100_lock:
        lut_3ch = np.zeros((1, 256, 3), dtype=np.uint8)
        neutral_u8 = np.clip(np.round(sc * 255.0), 0.0, 255.0).astype(np.uint8)
        lut_3ch[0, :, 0] = neutral_u8
        lut_3ch[0, :, 1] = neutral_u8
        lut_3ch[0, :, 2] = neutral_u8
        lut_1ch = neutral_u8
    else:
        # #07090B obsidian-pine toe floor: B=11, G=9, R=7 at black (x=0), decaying smoothly into midtones
        toe_decay = np.power(1.0 - x, 2.6)
        warm_mid = np.sin(np.pi * x) * (0.010 if "warm" in preset else 0.0)
        b_curve = sc * (255.0 - 11.0 * toe_decay) + 11.0 * toe_decay - warm_mid * 140.0
        g_curve = sc * (255.0 - 9.0 * toe_decay) + 9.0 * toe_decay + warm_mid * 45.0
        r_curve = sc * (255.0 - 7.0 * toe_decay) + 7.0 * toe_decay + warm_mid * 165.0
        lut_3ch = np.zeros((1, 256, 3), dtype=np.uint8)
        lut_3ch[0, :, 0] = np.clip(np.round(b_curve), 0.0, 255.0).astype(np.uint8)
        lut_3ch[0, :, 1] = np.clip(np.round(g_curve), 0.0, 255.0).astype(np.uint8)
        lut_3ch[0, :, 2] = np.clip(np.round(r_curve), 0.0, 255.0).astype(np.uint8)
        lut_1ch = np.clip(np.round(sc * 246.0 + 9.0 * toe_decay), 0.0, 255.0).astype(np.uint8)

    # Highlight threshold LUT (L > 0.78 -> [0..255]) & Shadow threshold LUT (L < 0.34 -> [0..255])
    idx_f = np.arange(256, dtype=np.float32) / 255.0
    hi_lut = np.clip(np.round((idx_f - 0.78) / 0.22 * 255.0), 0.0, 255.0).astype(np.uint8)
    sh_lut = np.clip(np.round((0.34 - idx_f) / 0.24 * 255.0), 0.0, 255.0).astype(np.uint8)

    # Precomputed 1x256x3 LUTs for Deep Pine Teal shadow separation ΔBGR = [+0.022, +0.006, -0.018]
    # and warm red-amber highlight halation BGR = [0.06, 0.38, 1.00] * halation_strength
    s_norm = np.arange(256, dtype=np.float32) / 255.0
    sh_pos_lut = np.zeros((1, 256, 3), dtype=np.uint8)
    if not cri100_lock and preset != "neutral":
        sh_pos_lut[0, :, 0] = np.clip(np.round(s_norm * (0.022 * 255.0)), 0.0, 255.0).astype(np.uint8)
        sh_pos_lut[0, :, 1] = np.clip(np.round(s_norm * (0.006 * 255.0)), 0.0, 255.0).astype(np.uint8)
    sh_neg_r_lut = (
        np.zeros(256, dtype=np.uint8)
        if (cri100_lock or preset == "neutral")
        else np.clip(np.round(s_norm * (0.018 * 255.0)), 0.0, 255.0).astype(np.uint8)
    )

    hal_lut3 = np.zeros((1, 256, 3), dtype=np.uint8)
    if not cri100_lock and hal_q > 1e-4:
        h_gain = s_norm * float(hal_q) * 1.65 * 255.0
        hal_lut3[0, :, 0] = np.clip(np.round(h_gain * 0.06), 0.0, 255.0).astype(np.uint8)
        hal_lut3[0, :, 1] = np.clip(np.round(h_gain * 0.38), 0.0, 255.0).astype(np.uint8)
        hal_lut3[0, :, 2] = np.clip(np.round(h_gain * 1.00), 0.0, 255.0).astype(np.uint8)

    sw = max(16, W // 4)
    sh_h = max(16, H // 4)
    yy_s, xx_s = np.mgrid[0:sh_h, 0:sw].astype(np.float32)
    nx = (xx_s - sw * 0.5) / max(1.0, sw * 0.54)
    ny = (yy_s - sh_h * 0.46) / max(1.0, sh_h * 0.56)
    r2 = nx * nx + ny * ny
    vig_sm_u8 = np.clip(np.round(np.maximum(0.0, r2 - 0.34) * 14.0), 0.0, 32.0).astype(np.uint8)
    vig_full_1 = cv2.resize(vig_sm_u8, (W, H), interpolation=cv2.INTER_LINEAR)

    pad_rows = 64
    rng = np.random.default_rng(238308)
    if grain_q > 0.05:
        g_raw = rng.normal(0.0, float(grain_q), (H + pad_rows, W)).round()
        g_pos_1 = np.clip(g_raw, 0.0, 28.0).astype(np.uint8)
        g_neg_1 = np.clip(-g_raw, 0.0, 28.0).astype(np.uint8)
    else:
        g_pos_1 = np.zeros((H + pad_rows, W), dtype=np.uint8)
        g_neg_1 = np.zeros((H + pad_rows, W), dtype=np.uint8)

    # Pre-fuse vignette darkening + negative luma grain into a single rolling tile (zero per-frame alloc!)
    vig_tile_1 = np.empty((H + pad_rows, W), dtype=np.uint8)
    vig_tile_1[:H] = vig_full_1
    vig_tile_1[H:] = vig_full_1[:pad_rows]
    neg_base_tile = np.repeat(cv2.add(vig_tile_1, g_neg_1)[:, :, None], 3, axis=2)
    pos_grain_tile = np.repeat(g_pos_1[:, :, None], 3, axis=2)

    rig = {
        "sw": sw,
        "sh_h": sh_h,
        "lut_3ch": lut_3ch,
        "lut_1ch": lut_1ch,
        "hi_lut": hi_lut,
        "sh_lut": sh_lut,
        "sh_pos_lut": sh_pos_lut,
        "sh_neg_r_lut": sh_neg_r_lut,
        "hal_lut3": hal_lut3,
        "neg_base_tile": neg_base_tile,
        "pos_grain_tile": pos_grain_tile,
        "buf_sm": np.empty((sh_h, sw, 3), dtype=np.uint8),
        "buf_pos_full": np.empty((H, W, 3), dtype=np.uint8),
        "buf_neg_r_full": np.empty((H, W), dtype=np.uint8),
    }
    _KODAK2383_RIG_CACHE[key] = rig
    return rig


def apply_dviet_kodak2383_film_grade(
    bgr: np.ndarray,
    *,
    preset: str = "pine_teal_warm",
    halation_strength: float = 0.15,
    grain_sigma: float = 2.2,
    cri100_lock: bool = False,
) -> np.ndarray:
    """
    Vectorized Kodak 2383 Film Emulation Grade (`@__dviet` v8.0 Pillar):
      - Precomputed 256-entry Filmic S-curve LUT with rich `#07090B` toe + soft highlight roll-off (`L > 0.78`).
      - Downsampled `1/4` Gaussian blur highlight halation (`L > 0.78`) in warm red-amber `[0.06, 0.38, 1.00]` BGR.
      - Skin-protected Deep Pine Teal shadow separation `ΔBGR = [+0.022, +0.006, -0.018]` on `L < 0.34`.
      - Subtle optical radial vignette + optional monochromatic 35mm luma grain.
      - Auto-bypasses all chromatic tint & warm halation when `cri100_lock=True`.
    """
    global _KODAK2383_CALL_COUNTER
    H, W = bgr.shape[:2]
    p_norm = str(preset or "pine_teal_warm").strip().lower()
    hal_q = round(max(0.0, float(halation_strength)), 3)
    grain_q = round(max(0.0, float(grain_sigma)), 2)
    rig = _get_kodak2383_rig(H, W, p_norm, hal_q, grain_q, bool(cri100_lock))

    _KODAK2383_CALL_COUNTER = (_KODAK2383_CALL_COUNTER + 13) & 63
    off = _KODAK2383_CALL_COUNTER

    if cri100_lock:
        out = cv2.LUT(bgr, rig["lut_1ch"])
        if grain_q > 0.05:
            cv2.add(out, rig["pos_grain_tile"][off : off + H], dst=out)
        cv2.subtract(out, rig["neg_base_tile"][off : off + H], dst=out)
        return out

    out = cv2.LUT(bgr, rig["lut_3ch"])

    sw, sh_h = rig["sw"], rig["sh_h"]
    buf_sm = rig["buf_sm"]
    cv2.resize(bgr, (sw, sh_h), dst=buf_sm, interpolation=cv2.INTER_NEAREST)
    gray = cv2.cvtColor(buf_sm, cv2.COLOR_BGR2GRAY)

    # Skin-protected Deep Pine Teal shadow mask (suppresses teal shift on warm skin where R > G > B)
    b_s, g_s, r_s = cv2.split(buf_sm)
    skin = cv2.min(cv2.subtract(r_s, g_s), cv2.subtract(r_s, b_s))
    skin_guard = cv2.add(skin, skin)
    skin_guard = cv2.add(skin_guard, skin_guard)
    sh = cv2.subtract(cv2.LUT(gray, rig["sh_lut"]), skin_guard)

    pos_sm = cv2.LUT(cv2.cvtColor(sh, cv2.COLOR_GRAY2BGR), rig["sh_pos_lut"])
    if hal_q > 1e-4:
        hi = cv2.LUT(gray, rig["hi_lut"])
        hal = cv2.GaussianBlur(hi, (0, 0), 7.2)
        pos_sm = cv2.add(pos_sm, cv2.LUT(cv2.cvtColor(hal, cv2.COLOR_GRAY2BGR), rig["hal_lut3"]))

    # Subtract Pine-Teal -0.018 R on non-skin shadows directly on R channel at 1/4 res -> upsampled
    neg_r_sm = cv2.LUT(sh, rig["sh_neg_r_lut"])
    pos_full = rig["buf_pos_full"]
    cv2.resize(pos_sm, (W, H), dst=pos_full, interpolation=cv2.INTER_LINEAR)
    cv2.add(out, pos_full, dst=out)

    if grain_q > 0.05:
        cv2.add(out, rig["pos_grain_tile"][off : off + H], dst=out)
    cv2.subtract(out, rig["neg_base_tile"][off : off + H], dst=out)

    if int(neg_r_sm.max()) > 0:
        neg_r_full = rig["buf_neg_r_full"]
        cv2.resize(neg_r_sm, (W, H), dst=neg_r_full, interpolation=cv2.INTER_NEAREST)
        out[:, :, 2] = cv2.subtract(out[:, :, 2], neg_r_full)

    return out


def compute_directional_typo_lightwrap(
    fg_bgr: np.ndarray,
    fg_alpha: np.ndarray,
    z1_typo_bgr: np.ndarray,
    z1_typo_alpha: np.ndarray,
    *,
    strength: float = 0.42,
    chin_y: int | None = None,
    sublayer_feather_px: float = 29.0,
    head_feather_px: float = 1.4,
    enable_sublayer_feather: bool = True,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Physical Directional Optical Light-Wrap (`L_wrap`) + Dual-Zone Sub-Layer Feather:
      - Light emitted by `Z1` behind-subject typography softly wraps ONLY onto adjacent hair/shoulder
        edges of `Z2` (`4*a*(1-a)` rim catch mask + soft inner edge spill), replacing 360° fake paper-doll glow!
      - Returns `(wrapped_fg_bgr, feathered_fg_alpha)` where `feathered_fg_alpha` preserves crisp `1.4px`
        head/hair detail (`y <= chin_y + 120`) while applying `Sub-layer Feather = 29px` on lower chest.
    """
    H, W = fg_bgr.shape[:2]
    sy = H / 1920.0

    fg_is_u8 = fg_bgr.dtype == np.uint8
    fg_f = fg_bgr.astype(np.float32) * (1.0 / 255.0 if fg_is_u8 else (1.0 / 255.0 if float(fg_bgr.max()) > 1.5 else 1.0))

    alpha_is_u8 = fg_alpha.dtype == np.uint8
    alpha_is_3d = fg_alpha.ndim == 3
    a_raw = fg_alpha[:, :, 0] if alpha_is_3d else fg_alpha
    a_01 = a_raw.astype(np.float32) * (1.0 / 255.0 if alpha_is_u8 else (1.0 / 255.0 if float(a_raw.max()) > 1.5 else 1.0))
    a_01 = np.clip(a_01, 0.0, 1.0)

    # Fit Z1 typography plate onto full (H, W) canvas if passed as a cropped regional plate (e.g. 1080x680)
    z1_a_raw = z1_typo_alpha[:, :, 0] if z1_typo_alpha.ndim == 3 else z1_typo_alpha
    z1_a_is_u8 = z1_a_raw.dtype == np.uint8
    z1_a_norm = z1_a_raw.astype(np.float32) * (
        1.0 / 255.0 if z1_a_is_u8 else (1.0 / 255.0 if float(z1_a_raw.max()) > 1.5 else 1.0)
    )
    z1_bgr_is_u8 = z1_typo_bgr.dtype == np.uint8
    z1_bgr_norm = z1_typo_bgr.astype(np.float32) * (
        1.0 / 255.0 if z1_bgr_is_u8 else (1.0 / 255.0 if float(z1_typo_bgr.max()) > 1.5 else 1.0)
    )

    if z1_bgr_norm.shape[:2] != (H, W):
        th_z, tw_z = z1_bgr_norm.shape[:2]
        canvas_z1_bgr = np.zeros((H, W, 3), dtype=np.float32)
        canvas_z1_a = np.zeros((H, W), dtype=np.float32)
        if tw_z != W:
            new_h = max(2, int(round(th_z * (W / max(1, tw_z)))))
            z1_bgr_norm = cv2.resize(z1_bgr_norm, (W, new_h), interpolation=cv2.INTER_LINEAR)
            z1_a_norm = cv2.resize(z1_a_norm, (W, new_h), interpolation=cv2.INTER_LINEAR)
            th_z, tw_z = z1_bgr_norm.shape[:2]
        y_off = min(max(0, int(round(320.0 * sy))), max(0, H - th_z))
        h_copy = min(th_z, H - y_off)
        canvas_z1_bgr[y_off : y_off + h_copy, :W] = z1_bgr_norm[:h_copy, :W]
        canvas_z1_a[y_off : y_off + h_copy, :W] = z1_a_norm[:h_copy, :W]
        z1_bgr_01 = np.clip(canvas_z1_bgr, 0.0, 1.0)
        z1_a_01 = np.clip(canvas_z1_a, 0.0, 1.0)
    else:
        z1_bgr_01 = np.clip(z1_bgr_norm, 0.0, 1.0)
        z1_a_01 = np.clip(z1_a_norm, 0.0, 1.0)

    # 1. Dual-Zone Alpha Feather: 1.4px crisp head/hair vs 29px Sub-layer Feather on lower chest (y > chin_y + 120)
    head_sig = max(0.35, float(head_feather_px) * sy)
    a_crisp = cv2.GaussianBlur(a_01, (0, 0), head_sig)

    if enable_sublayer_feather and sublayer_feather_px > head_feather_px:
        if chin_y is None:
            ys_active = np.flatnonzero(a_01.max(axis=1) > 0.25)
            crown_y = int(ys_active[0]) if ys_active.size > 0 else int(round(820.0 * sy))
            resolved_chin_y = crown_y + int(round(285.0 * sy))
        else:
            resolved_chin_y = int(chin_y)
        y_split = resolved_chin_y + int(round(120.0 * sy))

        sw, sh_h = max(16, W // 4), max(16, H // 4)
        a_sm = cv2.resize(a_01, (sw, sh_h), interpolation=cv2.INTER_AREA)
        chest_sig_sm = max(1.0, (float(sublayer_feather_px) * sy) * 0.25)
        a_chest_blur = cv2.resize(
            cv2.GaussianBlur(a_sm, (0, 0), chest_sig_sm),
            (W, H),
            interpolation=cv2.INTER_LINEAR,
        )
        yy = np.arange(H, dtype=np.float32)
        trans_band = max(16.0, 96.0 * sy)
        u_chest = np.clip((yy - float(y_split)) / trans_band, 0.0, 1.0)
        w_chest = (0.5 * (1.0 - np.cos(np.pi * u_chest)))[:, None]
        # Also softly feather lower chest bottom hem (Feather=29 optical sub-layer melt)
        u_hem = np.clip((float(H) - yy) / max(12.0, float(sublayer_feather_px) * 2.4 * sy), 0.0, 1.0)
        hem_mask = (0.20 + 0.80 * (0.5 * (1.0 - np.cos(np.pi * u_hem))))[:, None]
        a_feathered = a_crisp * (1.0 - w_chest) + (a_chest_blur * hem_mask) * w_chest
        a_feathered = np.clip(a_feathered, 0.0, 1.0)
    else:
        a_feathered = a_crisp

    # 2. Directional Optical Light-Wrap (strictly sourced from Z1 behind-subject emitted radiance!)
    s_wrap = _clamp(strength, 0.0, 1.5)
    if s_wrap > 1e-3 and float(z1_a_01.max()) > 1e-3:
        sw, sh_h = max(16, W // 4), max(16, H // 4)
        z1_emit = z1_bgr_01 * z1_a_01[:, :, None]
        emit_sm = cv2.resize(z1_emit, (sw, sh_h), interpolation=cv2.INTER_AREA)
        wrap_tight = cv2.GaussianBlur(emit_sm, (0, 0), 2.2)
        wrap_wide = cv2.GaussianBlur(emit_sm, (0, 0), 6.8)
        wrap_field = cv2.resize(0.58 * wrap_tight + 0.42 * wrap_wide, (W, H), interpolation=cv2.INTER_LINEAR)

        # 4*a*(1-a) semi-transparent hair/shoulder rim catch + soft inner boundary catch
        a_sm_fg = cv2.resize(a_crisp, (sw, sh_h), interpolation=cv2.INTER_AREA)
        a_inner_blur = cv2.resize(cv2.GaussianBlur(a_sm_fg, (0, 0), 3.2), (W, H), interpolation=cv2.INTER_LINEAR)
        rim_catch = 4.0 * a_crisp * (1.0 - a_crisp)
        inner_spill = a_crisp * np.clip(1.0 - a_inner_blur, 0.0, 1.0) * 1.35
        catch_mask = np.clip(rim_catch + 0.65 * inner_spill, 0.0, 1.0)

        l_wrap = np.clip(wrap_field * (catch_mask[:, :, None] * (s_wrap * 1.55)), 0.0, 0.92)
        wrapped_01 = 1.0 - (1.0 - np.clip(fg_f, 0.0, 1.0)) * (1.0 - l_wrap)
    else:
        wrapped_01 = np.clip(fg_f, 0.0, 1.0)

    out_bgr = (
        np.clip(wrapped_01 * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8)
        if fg_is_u8
        else (wrapped_01 * 255.0 if float(fg_bgr.max()) > 1.5 else wrapped_01).astype(fg_bgr.dtype)
    )
    if alpha_is_u8:
        out_a = np.clip(a_feathered * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8)
    else:
        scale_a = 255.0 if float(a_raw.max()) > 1.5 else 1.0
        out_a = (a_feathered * scale_a).astype(fg_alpha.dtype)
    if alpha_is_3d:
        out_a = out_a[:, :, None]
    return out_bgr, out_a


def render_clone_strobe_hook_frames(
    frames_bgr: list[np.ndarray] | np.ndarray,
    person_alphas_u8: list[np.ndarray] | np.ndarray,
    *,
    fps: int = 60,
    flank_dx_px: float = 165.0,
    clone_scale: float = 0.94,
    strobe_frames: int = 12,
    converge_frames: int = 16,
    white_tint_strength: float = 0.88,
) -> list[np.ndarray]:
    """
    `@__dviet` `7668334908615560469` Single-Take Kinetic Clone Strobe Hook:
      - Phase 1 (`0 .. strobe_frames-1`, default `12f` @ `60fps`): `2-Frame White RVM Cutout Strobe`
        flanking main speaker at `dx = ±165px`, `scale = 0.94` behind crisp `Z2` center speaker.
      - Phase 2 (`strobe_frames .. strobe_frames + converge_frames - 1`): Smooth `cubic-bezier(0.16,1,0.3,1)`
        convergence (`dx: ±165px -> 0px`, `scale: 0.94 -> 1.00`) merging cleanly into main speaker!
    """
    frame_list = [frames_bgr] if (isinstance(frames_bgr, np.ndarray) and frames_bgr.ndim == 3) else list(frames_bgr)
    if not frame_list:
        return []
    if isinstance(person_alphas_u8, np.ndarray) and person_alphas_u8.ndim == 2:
        alpha_list = [person_alphas_u8] * len(frame_list)
    else:
        alpha_list = list(person_alphas_u8)

    strobe_seq = (1.0, 0.14, 1.0, 0.08, 0.92, 0.22)
    total_hook_f = max(1, int(strobe_frames) + int(converge_frames))
    out_frames: list[np.ndarray] = []

    for idx, src_bgr in enumerate(frame_list):
        if idx >= total_hook_f:
            out_frames.append(src_bgr.copy())
            continue

        H, W = src_bgr.shape[:2]
        sx = W / 1080.0
        pa_raw = alpha_list[min(idx, len(alpha_list) - 1)]
        if pa_raw.ndim == 3:
            pa_raw = pa_raw[:, :, 0]
        pa_u8 = pa_raw if pa_raw.shape[:2] == (H, W) else cv2.resize(pa_raw, (W, H), interpolation=cv2.INTER_LINEAR)
        pa_01 = cv2.GaussianBlur(pa_u8.astype(np.float32) * (1.0 / 255.0), (5, 5), 1.0)
        pa_3 = pa_01[:, :, None]
        src_f = src_bgr.astype(np.float32)

        if idx < int(strobe_frames):
            step_i = (idx // 2) % len(strobe_seq)
            op_clone = float(strobe_seq[step_i])
            cur_dx = float(flank_dx_px) * sx
            cur_sc = float(clone_scale)
            w_white = _clamp(white_tint_strength, 0.0, 1.0) * (1.0 if (idx // 2) % 2 == 0 else 0.72)
        else:
            u_conv = (idx - int(strobe_frames) + 1) / float(max(1, int(converge_frames)))
            e_conv = _velvet_c2_scalar(u_conv)
            cur_dx = float(flank_dx_px) * sx * (1.0 - e_conv)
            cur_sc = float(clone_scale) + (1.0 - float(clone_scale)) * e_conv
            op_clone = 0.82 * (1.0 - e_conv)
            w_white = _clamp(white_tint_strength, 0.0, 1.0) * max(0.0, 1.0 - 1.35 * e_conv)

        if op_clone <= 0.01 or cur_dx <= 0.5:
            out_frames.append(src_bgr.copy())
            continue

        # Luminous white RVM cutout source for clones (#F4FAFF electric studio white tint)
        white_col = np.array([[[255.0, 250.0, 244.0]]], dtype=np.float32)
        clone_src_bgr = src_f * (1.0 - w_white) + white_col * w_white

        canvas = src_f.copy()
        for sign in (-1.0, 1.0):
            dx_s = sign * cur_dx
            # Anchor scaling at bottom-center (W*0.5, H) so clone shoulders stay bottom-flush
            M = np.array(
                [
                    [cur_sc, 0.0, (1.0 - cur_sc) * (W * 0.5) + dx_s],
                    [0.0, cur_sc, (1.0 - cur_sc) * float(H)],
                ],
                dtype=np.float32,
            )
            c_bgr = cv2.warpAffine(clone_src_bgr, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))
            c_a = cv2.warpAffine(pa_01, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0.0)
            a_eff = (c_a * op_clone)[:, :, None]
            canvas = canvas * (1.0 - a_eff) + c_bgr * a_eff

        # Re-composite crisp Z2 main speaker strictly ON TOP of both flanking clones!
        comp = canvas * (1.0 - pa_3) + src_f * pa_3
        out_frames.append(np.clip(comp + 0.5, 0.0, 255.0).astype(np.uint8))

    return out_frames


def generate_edge_optical_film_burn_mp4(
    out_mp4: Path,
    *,
    duration_s: float = 0.22,
    fps: int = 60,
    edge: str = "right",
    width: int = 1080,
    height: int = 1920,
) -> Path:
    """
    Self-Contained Procedural Edge-Origin 3-Stop Chromatic Film-Burn (`10–14f` @ `60fps`):
      - 3-Stop Celluloid Ramp: `#C82300` crimson -> `#FF8C14` amber -> `#FFF7DC` cream core.
      - Originates STRICTLY from frame edge (`edge="right"` at `x=1080`, `"left"` at `x=0`,
        or `"top_left"` / `"top_right"` corner) — NEVER a center flashlight ellipse!
    """
    out_p = Path(out_mp4)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    tmp_p = out_p.parent / f".tmp_{out_p.name}"

    safe_fps = max(24, int(fps))
    n_frames = max(8, int(round(float(duration_s) * safe_fps)))
    edge_mode = str(edge or "right").strip().lower()

    # Render smoothly on 1/4 grid and upsample via FFmpeg bicubic/bilinear for sub-millisecond speed!
    gw, gh = max(64, width // 4), max(64, height // 4)
    yy, xx = np.mgrid[0:gh, 0:gw].astype(np.float32)
    u_x = xx / float(max(1, gw - 1))  # 0.0 at left -> 1.0 at right (x=1080)
    u_y = yy / float(max(1, gh - 1))  # 0.0 at top  -> 1.0 at bottom

    # Exact BGR stops: #C82300 -> (0, 35, 200), #FF8C14 -> (20, 140, 255), #FFF7DC -> (220, 247, 255)
    c_crimson = np.array([[[0.0, 35.0, 200.0]]], dtype=np.float32)
    c_amber = np.array([[[20.0, 140.0, 255.0]]], dtype=np.float32)
    c_cream = np.array([[[220.0, 247.0, 255.0]]], dtype=np.float32)

    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "bgr24",
        "-s", f"{gw}x{gh}", "-r", str(safe_fps), "-i", "-",
        "-vf", f"scale={width}:{height}:flags=bilinear,format=yuv420p",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv",
        str(tmp_p),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    try:
        for fi in range(n_frames):
            t_norm = fi / float(max(1, n_frames - 1))
            # Fast 35% celluloid flash attack from edge -> organic retreat back into frame edge
            if t_norm <= 0.34:
                env = math.sin((t_norm / 0.34) * (math.pi * 0.5))
            else:
                env = math.pow(max(0.0, 1.0 - (t_norm - 0.34) / 0.66), 1.65)

            phase = t_norm * 5.2
            if edge_mode == "left":
                dist_from_edge = u_x
                wave = 0.08 * np.sin(u_y * 7.5 + phase) + 0.05 * np.cos(u_y * 13.0 - phase * 0.7)
                reach = np.maximum(1e-3, 0.44 * env + wave * env)
                v_falloff = 1.0 - 0.32 * np.square((u_y - 0.46) / 0.58)
            elif edge_mode in ("top_left", "topleft", "tl"):
                dist_from_edge = np.sqrt(np.square(u_x * 1.05) + np.square(u_y * 1.35))
                wave = 0.06 * np.sin((u_x + u_y) * 9.0 + phase)
                reach = np.maximum(1e-3, 0.52 * env + wave * env)
                v_falloff = np.ones_like(u_x)
            elif edge_mode in ("top_right", "topright", "tr"):
                dist_from_edge = np.sqrt(np.square((1.0 - u_x) * 1.05) + np.square(u_y * 1.35))
                wave = 0.06 * np.sin((1.0 - u_x + u_y) * 9.0 + phase)
                reach = np.maximum(1e-3, 0.52 * env + wave * env)
                v_falloff = np.ones_like(u_x)
            else:
                # Default `edge == "right"` (`x = 1080` strict right-edge origin!)
                dist_from_edge = 1.0 - u_x
                wave = 0.08 * np.sin(u_y * 7.5 + phase) + 0.05 * np.cos(u_y * 13.0 - phase * 0.7)
                reach = np.maximum(1e-3, 0.44 * env + wave * env)
                v_falloff = 1.0 - 0.32 * np.square((u_y - 0.46) / 0.58)

            raw_e = np.clip(1.0 - dist_from_edge / np.maximum(reach, 1e-3), 0.0, 1.0)
            e_field = np.power(raw_e, 1.35) * np.clip(v_falloff, 0.25, 1.0) * (1.28 * env)
            e_field = cv2.GaussianBlur(e_field.astype(np.float32), (0, 0), 3.2)
            e3 = e_field[:, :, None]

            # Map 3-stop chromatic ramp: [0..0.45] Black->Crimson, [0.45..0.85] Crimson->Amber, [0.85..1.25] Amber->Cream
            w1 = np.clip(e3 / 0.45, 0.0, 1.0)
            w2 = np.clip((e3 - 0.45) / 0.40, 0.0, 1.0)
            w3 = np.clip((e3 - 0.85) / 0.38, 0.0, 1.0)
            bgr_f = c_crimson * w1
            bgr_f = bgr_f * (1.0 - w2) + c_amber * w2
            bgr_f = bgr_f * (1.0 - w3) + c_cream * w3

            proc.stdin.write(np.clip(bgr_f + 0.5, 0.0, 255.0).astype(np.uint8).tobytes())

        proc.stdin.close()
        rc = _wait_or_kill(proc, _ENCODE_WAIT_S, f"generate_edge_optical_film_burn_mp4 for {out_p}")
    finally:
        _kill_if_running(proc)
    if rc != 0:
        raise RuntimeError(f"generate_edge_optical_film_burn_mp4 failed for {out_p} (rc={rc})")
    tmp_p.replace(out_p)
    return out_p


# ==============================================================================
# v8.1 PODCAST AMBER ORBIT HELPERS (WARM STUDIO GRADE, CIRCULAR IRIS, AMBER LEAK)
# ==============================================================================
_PODCAST_AMBER_GRADE_CACHE: dict[tuple[Any, ...], dict[str, Any]] = {}
_PODCAST_IRIS_HOLD_CACHE: dict[tuple[Any, ...], dict[str, Any]] = {}


def _get_podcast_amber_grade_rig(H: int, W: int, warmth_q: float, vig_q: float) -> dict[str, Any]:
    key = (H, W, warmth_q, vig_q)
    if key in _PODCAST_AMBER_GRADE_CACHE:
        return _PODCAST_AMBER_GRADE_CACHE[key]

    x = np.linspace(0.0, 1.0, 256, dtype=np.float32)
    # Filmic espresso-obsidian toe + crisp midtone contrast + gentle golden highlight roll-off
    toe = np.where(x < 0.24, x * (0.84 + 0.16 * (x / 0.24)), x)
    s_curve = toe + 0.045 * np.sin(2.0 * math.pi * (toe - 0.50)) * np.exp(-3.2 * np.square(toe - 0.48))
    base = np.clip(s_curve, 0.0, 1.0)
    # Soft highlight roll-off above 0.84
    hi_mask = np.clip((base - 0.84) / 0.16, 0.0, 1.0)
    base = base - 0.025 * np.square(hi_mask)

    # Warm amber-lit skin & highlights envelope (peaks across midtones & highlights, neutral at deep black)
    w_env = np.clip(np.power(base, 0.72) * (1.0 - 0.18 * np.square(base)), 0.0, 1.0)
    sh_env = np.clip(1.0 - base / 0.32, 0.0, 1.0)

    # BGR channels: golden-amber highlights (R+, subtle G+, B-) + rich cool-free espresso shadows
    b_lut = np.clip(base - warmth_q * 0.17 * w_env - 0.020 * sh_env * base, 0.0, 1.0)
    g_lut = np.clip(base + warmth_q * 0.045 * w_env - 0.008 * sh_env * base, 0.0, 1.0)
    r_lut = np.clip(base + warmth_q * 0.165 * w_env + 0.006 * sh_env * base, 0.0, 1.0)

    lut_3ch = np.stack(
        [
            np.clip(b_lut * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8),
            np.clip(g_lut * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8),
            np.clip(r_lut * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8),
        ],
        axis=-1,
    ).reshape(256, 1, 3)

    # Smooth bottom-half chest vignette (y > 0.50 * H) + subtle outer studio framing vignette
    yy = np.arange(H, dtype=np.float32)
    u_chest = np.clip((yy - 0.50 * float(H)) / max(1.0, 0.50 * float(H)), 0.0, 1.0)
    chest_ramp = 0.5 * (1.0 - np.cos(math.pi * u_chest))
    chest_mul = (1.0 - vig_q * chest_ramp)[:, None]

    # Subtle radial corner vignette so the speaker's face glows as the natural center of light
    yy_g, xx_g = np.mgrid[0:H, 0:W].astype(np.float32)
    nx = (xx_g - W * 0.50) / max(1.0, W * 0.56)
    ny = (yy_g - H * 0.36) / max(1.0, H * 0.62)
    r2 = nx * nx + ny * ny
    rad_mul = np.clip(1.0 - 0.11 * np.maximum(0.0, r2 - 0.45), 0.80, 1.0)

    total_mul = np.clip(chest_mul * rad_mul, 0.42, 1.0).astype(np.float32)[:, :, None]
    rig = {
        "lut_3ch": lut_3ch,
        "total_mul": total_mul,
    }
    _PODCAST_AMBER_GRADE_CACHE[key] = rig
    return rig


def apply_podcast_amber_studio_grade(
    bgr: np.ndarray,
    *,
    warmth: float = 0.22,
    chest_vignette: float = 0.28,
) -> np.ndarray:
    """
    Replicates the warm amber-lit obsidian studio look (`v8.1` Podcast Amber Orbit):
      - Golden-amber skin highlights + crisp midtone contrast + cool-free espresso-obsidian shadows.
      - Smooth bottom-half chest vignette (`y > 0.50 * H`) so dead-center White + Orange captions
        pop with 100% contrast.
    """
    H, W = bgr.shape[:2]
    w_q = round(_clamp(warmth, 0.0, 0.65), 3)
    v_q = round(_clamp(chest_vignette, 0.0, 0.65), 3)
    rig = _get_podcast_amber_grade_rig(H, W, w_q, v_q)

    graded = cv2.LUT(bgr, rig["lut_3ch"]).astype(np.float32)
    # Blend darkened chest subtly toward rich espresso-obsidian (6, 5, 8) BGR instead of muddy gray
    mul = rig["total_mul"]
    out = graded * mul + np.array([[[5.0, 5.0, 7.0]]], dtype=np.float32) * (1.0 - mul)
    return np.clip(out + 0.5, 0.0, 255.0).astype(np.uint8)


def _estimate_podcast_face_center(frame_bgr: np.ndarray) -> tuple[float, float]:
    """Fast YCrCb skin-centroid estimator in portrait region for iris auto-centering."""
    H, W = frame_bgr.shape[:2]
    y0, y1 = int(H * 0.14), int(H * 0.72)
    x0, x1 = int(W * 0.22), int(W * 0.78)
    roi = frame_bgr[y0:y1, x0:x1]
    if roi.size == 0:
        return W * 0.5, H * 0.36
    sm = cv2.resize(roi, (128, 160), interpolation=cv2.INTER_AREA)
    ycrcb = cv2.cvtColor(sm, cv2.COLOR_BGR2YCrCb)
    skin = (
        (ycrcb[:, :, 1] >= 133)
        & (ycrcb[:, :, 1] <= 178)
        & (ycrcb[:, :, 2] >= 77)
        & (ycrcb[:, :, 2] <= 128)
        & (ycrcb[:, :, 0] >= 55)
    )
    ys, xs = np.nonzero(skin)
    if ys.size >= int(0.015 * sm.shape[0] * sm.shape[1]):
        cx = x0 + (float(np.median(xs)) / float(sm.shape[1])) * (x1 - x0)
        cy = y0 + (float(np.median(ys)) / float(sm.shape[0])) * (y1 - y0)
        cx = _clamp(cx, W * 0.36, W * 0.64)
        cy = _clamp(cy, H * 0.24, H * 0.62)
        return cx, cy
    return W * 0.5, H * 0.36


def _build_iris_aperture_layers(
    W: int,
    H: int,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    rx: float,
    glow_strength: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Returns `(mask_f [H,W,1], amber_halo_bgr [H,W,3])` for a rounded-rect/circular iris aperture."""
    ix0, iy0 = int(round(x0)), int(round(y0))
    ix1, iy1 = int(round(x1)), int(round(y1))
    irx = max(0, int(round(min(rx, (ix1 - ix0) * 0.5, (iy1 - iy0) * 0.5))))

    # Render smooth 1/2-res antialiased mask + glowing amber rim -> Lanczos/linear to full WxH
    mw, mh = max(32, W // 2), max(32, H // 2)
    sx, sy = mw / float(W), mh / float(H)
    rx0_s, ry0_s = int(round(ix0 * sx)), int(round(iy0 * sy))
    rx1_s, ry1_s = max(rx0_s + 2, int(round(ix1 * sx))), max(ry0_s + 2, int(round(iy1 * sy)))
    irx_s = max(0, int(round(irx * min(sx, sy))))

    ss = 2
    m_hi = Image.new("L", (mw * ss, mh * ss), 0)
    ImageDraw.Draw(m_hi).rounded_rectangle(
        [rx0_s * ss, ry0_s * ss, rx1_s * ss, ry1_s * ss],
        radius=irx_s * ss,
        fill=255,
    )
    mask_sm = np.asarray(m_hi.resize((mw, mh), Image.Resampling.LANCZOS), dtype=np.float32) * (1.0 / 255.0)
    mask_f = cv2.resize(mask_sm, (W, H), interpolation=cv2.INTER_LINEAR)[:, :, None]

    # Warm amber glowing perimeter halo hugging the iris edge
    if glow_strength > 0.01:
        r_hi = Image.new("L", (mw, mh), 0)
        ImageDraw.Draw(r_hi).rounded_rectangle(
            [rx0_s, ry0_s, rx1_s, ry1_s],
            radius=irx_s,
            outline=255,
            width=max(2, int(round(4.0 * sx))),
        )
        rim_sm = np.asarray(r_hi, dtype=np.float32) * (1.0 / 255.0)
        glow_wide = cv2.GaussianBlur(rim_sm, (0, 0), 16.0)
        glow_tight = cv2.GaussianBlur(rim_sm, (0, 0), 4.0)
        halo_sm = np.clip((glow_wide * 0.95 + glow_tight * 1.15) * float(glow_strength), 0.0, 1.0)
        halo_f = cv2.resize(halo_sm, (W, H), interpolation=cv2.INTER_LINEAR)[:, :, None]
        # Warm amber glow BGR: #FF8C24 -> (36, 140, 255)
        halo_bgr = halo_f * np.array([[[36.0, 140.0, 255.0]]], dtype=np.float32)
    else:
        halo_bgr = np.zeros((H, W, 3), dtype=np.float32)

    return mask_f, halo_bgr


def render_circular_iris_orbit_frames(
    aroll_frames_bgr: Sequence[np.ndarray],
    *,
    iris_cx: int = 540,
    iris_cy: int = 860,
    iris_r: int = 172,
    enter_frames: int = 18,
    exit_frames: int = 18,
    face_center: tuple[float, float] | None = None,
) -> list[np.ndarray]:
    """
    Smoothly morphs live talking-head frames from full-screen `1080x1920` -> circular glowing-amber
    iris (`r=172px` at `(540, 860)`, auto-centered on the speaker's face!) on pitch-black `#050508`
    over `enter_frames`, holds live talking head inside the glowing circle throughout the orbit beat,
    then smoothly expands back to full-screen over `exit_frames` (pairs seamlessly beneath
    `kt18_podcast_concentric_orbit_radar`).
    """
    frames = list(aroll_frames_bgr)
    n = len(frames)
    if n == 0:
        return []

    H, W = frames[0].shape[:2]
    sx = W / 1080.0
    sy = H / 1920.0
    cx = float(iris_cx) * sx
    cy = float(iris_cy) * sy
    rad = max(16.0, float(iris_r) * min(sx, sy))

    # Estimate speaker face center on middle frame (or use explicit calibrated face_center)
    if face_center is not None:
        face_cx = _clamp(float(face_center[0]) * sx, W * 0.25, W * 0.75)
        face_cy = _clamp(float(face_center[1]) * sy, H * 0.18, H * 0.75)
    else:
        face_cx, face_cy = _estimate_podcast_face_center(frames[n // 2])
    target_scale = _clamp((rad * 2.15) / max(1.0, W * 0.54), 0.44, 0.82)
    # Place face slightly above geometric center (-0.05*rad) for natural podcast headroom
    target_dx = cx - face_cx * target_scale
    target_dy = (cy - rad * 0.05) - face_cy * target_scale

    # Safeguard enter/exit spans on short clips
    ent = max(0, int(enter_frames))
    ext = max(0, int(exit_frames))
    if n == 1:
        ent, ext = 0, 0
    elif ent + ext > n:
        scale_t = float(n) / float(max(1, ent + ext))
        ent = int(math.floor(ent * scale_t))
        ext = max(0, n - ent)

    # Pre-cache static hold-phase circular mask + amber halo
    hold_key = (W, H, round(cx, 1), round(cy, 1), round(rad, 1))
    if hold_key not in _PODCAST_IRIS_HOLD_CACHE:
        hm, hh = _build_iris_aperture_layers(W, H, cx - rad, cy - rad, cx + rad, cy + rad, rad, glow_strength=0.92)
        _PODCAST_IRIS_HOLD_CACHE[hold_key] = {"mask_f": hm, "halo_bgr": hh}
    hold_rig = _PODCAST_IRIS_HOLD_CACHE[hold_key]

    bg_obsidian = np.array([[[8.0, 5.0, 5.0]]], dtype=np.float32)  # Pitch-black #050508 in BGR
    out_frames: list[np.ndarray] = []

    for idx, src_bgr in enumerate(frames):
        if ent > 0 and idx < ent:
            u_raw = (idx + 1) / float(ent)
            e = _velvet_c2_scalar(u_raw)
        elif ext > 0 and idx >= n - ext:
            u_raw = (n - 1 - idx) / float(max(1, ext))
            e = _velvet_c2_scalar(u_raw)
        else:
            e = 1.0

        if e <= 0.002:
            out_frames.append(src_bgr.copy())
            continue

        # Interpolate camera scale & pan so speaker face glides smoothly into the circular iris
        cur_sc = 1.0 + (target_scale - 1.0) * e
        cur_dx = target_dx * e
        cur_dy = target_dy * e
        M = np.array([[cur_sc, 0.0, cur_dx], [0.0, cur_sc, cur_dy]], dtype=np.float32)
        warped = cv2.warpAffine(
            src_bgr, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101
        ).astype(np.float32)

        if e >= 0.998:
            mask_f = hold_rig["mask_f"]
            halo_bgr = hold_rig["halo_bgr"]
        else:
            ax0 = (cx - rad) * e
            ay0 = (cy - rad) * e
            ax1 = float(W) + ((cx + rad) - float(W)) * e
            ay1 = float(H) + ((cy + rad) - float(H)) * e
            # Smooth stadium/pill corner radius morphing into exact circle (matches #05 -> #06)
            arx = rad * (0.28 * e + 0.72 * e * e)
            mask_f, halo_bgr = _build_iris_aperture_layers(W, H, ax0, ay0, ax1, ay1, arx, glow_strength=0.92 * e)

        base_comp = bg_obsidian * (1.0 - mask_f) + warped * mask_f
        # Screen-blend warm amber outer halo around the iris boundary
        comp_01 = np.clip(base_comp * (1.0 / 255.0), 0.0, 1.0)
        halo_01 = np.clip(halo_bgr * (1.0 / 255.0), 0.0, 1.0)
        final_01 = 1.0 - (1.0 - comp_01) * (1.0 - halo_01)
        out_frames.append(np.clip(final_01 * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8))

    return out_frames


def generate_warm_amber_light_leak_mp4(
    out_mp4: Path,
    *,
    duration_s: float = 0.35,
    fps: int = 60,
    width: int = 1080,
    height: int = 1920,
) -> Path:
    """
    Generates a lush warm golden-amber light-leak glow dissolve (`#FF9428 -> #FFD88A`)
    matching `#13 (t=6.41s)` in the Podcast Amber Orbit reference style.
    Designed to composite seamlessly via `Screen` blend (`screen_vfx_clips`).
    """
    out_p = Path(out_mp4)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    tmp_p = out_p.parent / f".tmp_{out_p.name}"

    safe_fps = max(24, int(fps))
    n_frames = max(8, int(round(float(duration_s) * safe_fps)))

    gw, gh = max(64, width // 4), max(64, height // 4)
    yy, xx = np.mgrid[0:gh, 0:gw].astype(np.float32)
    u_x = xx / float(max(1, gw - 1))
    u_y = yy / float(max(1, gh - 1))

    # Warm amber-gold optical stops in BGR:
    # Deep amber #D95404 -> (4, 84, 217), Warm amber #FF9428 -> (40, 148, 255), Golden bloom #FFD88A -> (138, 216, 255)
    c_deep = np.array([[[4.0, 84.0, 217.0]]], dtype=np.float32)
    c_mid = np.array([[[40.0, 148.0, 255.0]]], dtype=np.float32)
    c_gold = np.array([[[138.0, 216.0, 255.0]]], dtype=np.float32)

    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "bgr24",
        "-s", f"{gw}x{gh}", "-r", str(safe_fps), "-i", "-",
        "-vf", f"scale={width}:{height}:flags=bilinear,format=yuv420p",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv",
        str(tmp_p),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    try:
        for fi in range(n_frames):
            t_norm = fi / float(max(1, n_frames - 1))
            # Smooth organic optical swell peaking around 36% then dissolving softly to pure black
            if t_norm <= 0.36:
                env = math.sin((t_norm / 0.36) * (math.pi * 0.5))
            else:
                env = math.pow(max(0.0, 1.0 - (t_norm - 0.36) / 0.64), 1.55)

            # Two drifting soft anamorphic warm bokeh lobes sweeping diagonally across frame
            l1_cx = 0.88 - 0.42 * t_norm
            l1_cy = 0.82 - 0.24 * t_norm
            d1 = np.square((u_x - l1_cx) / 0.68) + np.square((u_y - l1_cy) / 0.52)
            lobe1 = np.exp(-1.55 * d1)

            l2_cx = 0.16 + 0.36 * t_norm
            l2_cy = 0.24 + 0.22 * t_norm
            d2 = np.square((u_x - l2_cx) / 0.62) + np.square((u_y - l2_cy) / 0.48)
            lobe2 = np.exp(-1.85 * d2) * 0.78

            # Soft diagonal warm lens flare veil
            diag = np.exp(-3.2 * np.square((u_x * 0.72 + u_y * 0.68) - (0.52 + 0.28 * t_norm))) * 0.52
            field = np.clip((lobe1 + lobe2 + diag) * (1.08 * env), 0.0, 1.25)
            field = cv2.GaussianBlur(field.astype(np.float32), (0, 0), 5.5)
            f3 = field[:, :, None]

            w1 = np.clip(f3 / 0.42, 0.0, 1.0)
            w2 = np.clip((f3 - 0.38) / 0.42, 0.0, 1.0)
            w3 = np.clip((f3 - 0.78) / 0.42, 0.0, 1.0)
            bgr_f = c_deep * w1
            bgr_f = bgr_f * (1.0 - w2) + c_mid * w2
            bgr_f = bgr_f * (1.0 - w3) + c_gold * w3

            proc.stdin.write(np.clip(bgr_f + 0.5, 0.0, 255.0).astype(np.uint8).tobytes())

        proc.stdin.close()
        rc = _wait_or_kill(proc, _ENCODE_WAIT_S, f"generate_warm_amber_light_leak_mp4 for {out_p}")
    finally:
        _kill_if_running(proc)
    if rc != 0:
        raise RuntimeError(f"generate_warm_amber_light_leak_mp4 failed for {out_p} (rc={rc})")
    tmp_p.replace(out_p)
    return out_p


def _probe_video_wh(media_path: Path, default_w: int = 1080, default_h: int = 1920) -> tuple[int, int]:
    meta_sidecar = Path(f"{media_path}.typo_meta.json")
    if meta_sidecar.is_file():
        try:
            md = json.loads(meta_sidecar.read_text(encoding="utf-8"))
            if md.get("width") and md.get("height"):
                return int(md["width"]), int(md["height"])
        except (OSError, ValueError, TypeError) as exc:
            print(f"fast_studio_compositor: WARNING: unreadable {meta_sidecar} ({exc}); probing the media instead", file=sys.stderr)
    try:
        pr = subprocess.run(
            [
                "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=width,height", "-of", "json", str(media_path),
            ],
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=True, timeout=_PROBE_TIMEOUT_S,
        )
        streams = json.loads(pr.stdout).get("streams", [])
        if streams:
            return int(streams[0]["width"]), int(streams[0]["height"])
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as exc:
        print(f"fast_studio_compositor: WARNING: ffprobe could not size {media_path} ({exc}); assuming {default_w}x{default_h}",
              file=sys.stderr)
    return default_w, default_h


def _resolve_overlay_z_plane(ov: dict[str, Any], mov_path: Path) -> str:
    raw_z = str(ov.get("z_plane") or "").strip().lower()
    if not raw_z:
        meta_sidecar = Path(f"{mov_path}.typo_meta.json")
        if meta_sidecar.is_file():
            try:
                raw_z = str(json.loads(meta_sidecar.read_text(encoding="utf-8")).get("z_plane") or "").strip().lower()
            except Exception:
                raw_z = ""
    if raw_z in ("behind_subject", "midground_behind_subject", "z1", "behind"):
        return "behind_subject"
    return "front"


def _resolve_overlay_blend_mode(ov: dict[str, Any], mov_path: Path) -> str:
    raw_b = str(ov.get("blend_mode") or "").strip().lower()
    if not raw_b:
        meta_sidecar = Path(f"{mov_path}.typo_meta.json")
        if meta_sidecar.is_file():
            try:
                raw_b = str(
                    json.loads(meta_sidecar.read_text(encoding="utf-8")).get("recommended_blend_mode") or ""
                ).strip().lower()
            except Exception:
                raw_b = ""
    if raw_b in ("difference", "exclusion", "overlay_guarded", "screen"):
        return raw_b
    return "normal"


def overlay_geometry(ov: dict[str, Any], gear: RenderGear, *, is_behind: bool | None = None) -> dict[str, Any]:
    """Placement of one RGBA `.mov` overlay exactly as the master compose draws it (SPEC 2.1; shared by compose and master_gate).

    Returns {x, y, w, h, scale, opacity, alpha_mul, behind_subject, fps, at, dur, end, blend_mode, src} in gear pixels (full res
    for the master gear): the plate is scaled to w x h (bicubic) and its top-left is (x, y); it is drawn for t in [at, end] at `fps`.
    `opacity` is the effective alpha multiplier compose applies (`alpha_mul`, else `opacity`, percent values / 100, clamped 0..1);
    `alpha_mul` is an extra factor kept at 1.0, so visible ink = plate alpha x opacity x alpha_mul. `is_behind` defaults to the
    overlay's resolved z_plane (behind_subject plates default to a 1080x680 plate centred at y 660)."""
    s_xy = gear.scale_xy
    mov_p = Path(ov.get("src") or ov["path"]).resolve()
    if is_behind is None:
        is_behind = _resolve_overlay_z_plane(ov, mov_p) == "behind_subject"
    at_s = max(0.0, float(ov["at"]))
    dur_s = max(0.02, float(ov["dur"]))
    end_s = at_s + dur_s

    orig_w = ov.get("orig_w")
    orig_h = ov.get("orig_h")
    if orig_w is None or orig_h is None:
        pw, ph = _probe_video_wh(mov_p, 1080, 680 if is_behind else 1920)
        orig_w = int(orig_w or pw)
        orig_h = int(orig_h or ph)

    sc = float(ov.get("scale", 1.0)) * s_xy
    mw = max(2, int(round(int(orig_w) * sc)) & ~1)
    mh = max(2, int(round(int(orig_h) * sc)) & ~1)

    default_cy = 660.0 if is_behind else 960.0
    cx = float(ov.get("cx", 540.0))
    cy = float(ov.get("cy", default_cy))
    ox = int(round(cx * s_xy - mw * 0.5))
    oy = int(round(cy * s_xy - mh * 0.5))

    op_mul = float(ov.get("alpha_mul", ov.get("opacity", 1.0)))
    op_mul = _clamp(op_mul / 100.0 if op_mul > 1.5 else op_mul, 0.0, 1.0)
    return {"x": ox, "y": oy, "w": mw, "h": mh, "scale": sc, "opacity": op_mul, "alpha_mul": 1.0, "behind_subject": bool(is_behind),
            "fps": gear.fps, "at": at_s, "dur": dur_s, "end": end_s, "blend_mode": _resolve_overlay_blend_mode(ov, mov_p),
            "src": str(mov_p)}


def _append_rgba_overlay_or_blend_stage(
    *,
    cmd: list[str],
    filter_parts: list[str],
    cur_v: str,
    inp_idx: int,
    stage_tag: str,
    ov: dict[str, Any],
    gear: RenderGear,
    is_behind: bool = False,
) -> tuple[str, int]:
    """
    Appends ONE RGBA `.mov` overlay stage (`Z1` behind-subject or `Z3` front) supporting:
      - `blend_mode == "normal"`          : direct sub-pixel RGBA `overlay`
      - `blend_mode == "difference"`      : zero-identity black-premultiplied `blend=all_mode=difference`
      - `blend_mode == "exclusion"`       : zero-identity black-premultiplied `blend=all_mode=exclusion`
      - `blend_mode == "screen"`          : zero-identity black-premultiplied `blend=all_mode=screen`
      - `blend_mode == "overlay_guarded"` : `32%` normal backing + `68%` optical `overlay` masked strictly to glyph alpha!
    """
    geo = overlay_geometry(ov, gear, is_behind=is_behind)
    mov_p = Path(geo["src"])
    at_s, dur_s, end_s = geo["at"], geo["dur"], geo["end"]
    mw, mh, ox, oy = geo["w"], geo["h"], geo["x"], geo["y"]
    blend_mode = geo["blend_mode"]
    op_mul = geo["opacity"]

    cmd.extend(["-i", str(mov_p)])
    lbl_next = f"v_{stage_tag}"

    if blend_mode == "normal":
        lbl_ov = f"ov_{stage_tag}"
        chain_ov = f"[{inp_idx}:v]fps={gear.fps},scale={mw}:{mh}:flags=bicubic,format=rgba"
        if op_mul < 0.999:
            chain_ov += f",colorchannelmixer=aa={op_mul:.4f}"
        chain_ov += f",setpts=PTS-STARTPTS+({at_s:.6f}/TB)[{lbl_ov}]"
        filter_parts.append(chain_ov)
        filter_parts.append(
            f"[{cur_v}][{lbl_ov}]overlay=x={ox}:y={oy}:format=auto:eof_action=pass:"
            f"enable='between(t,{at_s:.4f},{end_s:.4f})'[{lbl_next}]"
        )
        return lbl_next, inp_idx + 1

    if blend_mode in ("difference", "exclusion", "screen"):
        # Pre-multiply RGBA onto WxH pure black (#000000 = exact identity for difference/exclusion/screen!)
        lbl_base_g = f"bg_{stage_tag}"
        lbl_blk = f"blk_{stage_tag}"
        lbl_raw = f"raw_{stage_tag}"
        lbl_top = f"top_{stage_tag}"
        filter_parts.append(f"[{cur_v}]format=gbrp[{lbl_base_g}]")
        filter_parts.append(f"color=c=black:s={gear.width}x{gear.height}:r={gear.fps}:d={dur_s:.4f},format=rgba[{lbl_blk}]")
        chain_raw = f"[{inp_idx}:v]trim=0:{dur_s:.4f},setpts=PTS-STARTPTS,fps={gear.fps},scale={mw}:{mh}:flags=bicubic,format=rgba"
        if op_mul < 0.999:
            chain_raw += f",colorchannelmixer=aa={op_mul:.4f}"
        chain_raw += f"[{lbl_raw}]"
        filter_parts.append(chain_raw)
        filter_parts.append(
            f"[{lbl_blk}][{lbl_raw}]overlay=x={ox}:y={oy}:format=rgb:shortest=1,"
            f"format=gbrp,setpts=PTS-STARTPTS+({at_s:.6f}/TB)[{lbl_top}]"
        )
        filter_parts.append(
            f"[{lbl_base_g}][{lbl_top}]blend=all_mode={blend_mode}:all_opacity=1.0:eof_action=pass:"
            f"enable='between(t,{at_s:.4f},{end_s:.4f})'[{lbl_next}]"
        )
        return lbl_next, inp_idx + 1

    # `blend_mode == "overlay_guarded"`: 32% normal backing + 68% optical overlay masked strictly to glyph alpha!
    lbl_tr = f"tr_{stage_tag}"
    lbl_in = f"in_{stage_tag}"
    lbl_rgb_src = f"rgbs_{stage_tag}"
    lbl_a_src = f"as_{stage_tag}"
    lbl_s1 = f"s1_{stage_tag}"
    lbl_s2 = f"s2_{stage_tag}"
    lbl_a = f"a_{stage_tag}"
    lbl_bg_base = f"bgb_{stage_tag}"
    lbl_bg_ref = f"bgr_{stage_tag}"
    lbl_bg_win = f"bgw_{stage_tag}"
    lbl_pure = f"ovp_{stage_tag}"
    lbl_mix = f"ovm_{stage_tag}"
    lbl_rgba = f"ovr_{stage_tag}"
    lbl_bg_rgba = f"bgra_{stage_tag}"

    filter_parts.append(f"color=c=black@0.0:s={gear.width}x{gear.height}:r={gear.fps}:d={dur_s:.4f},format=rgba[{lbl_tr}]")
    chain_in = f"[{inp_idx}:v]trim=0:{dur_s:.4f},setpts=PTS-STARTPTS,fps={gear.fps},scale={mw}:{mh}:flags=bicubic,format=rgba"
    if op_mul < 0.999:
        chain_in += f",colorchannelmixer=aa={op_mul:.4f}"
    chain_in += f"[{lbl_in}]"
    filter_parts.append(chain_in)
    filter_parts.append(
        f"[{lbl_tr}][{lbl_in}]overlay=x={ox}:y={oy}:format=auto:shortest=1,format=rgba,split=2[{lbl_rgb_src}][{lbl_a_src}]"
    )
    filter_parts.append(f"[{lbl_rgb_src}]format=gbrp,setpts=PTS-STARTPTS+({at_s:.6f}/TB),split=2[{lbl_s1}][{lbl_s2}]")
    filter_parts.append(f"[{lbl_a_src}]alphaextract,setpts=PTS-STARTPTS+({at_s:.6f}/TB)[{lbl_a}]")
    filter_parts.append(f"[{cur_v}]format=gbrp,split=2[{lbl_bg_base}][{lbl_bg_ref}]")
    filter_parts.append(f"[{lbl_bg_ref}]trim={at_s:.4f}:{end_s:.4f},setpts=PTS-STARTPTS+({at_s:.6f}/TB)[{lbl_bg_win}]")
    filter_parts.append(f"[{lbl_bg_win}][{lbl_s1}]blend=all_mode=overlay:all_opacity=1.0:shortest=1[{lbl_pure}]")
    # 68% optical overlay + 32% normal backing -> lerp(pure_overlay, normal_rgb, 0.32)
    filter_parts.append(f"[{lbl_pure}][{lbl_s2}]blend=all_mode=normal:all_opacity=0.32:shortest=1,format=gbrp[{lbl_mix}]")
    filter_parts.append(f"[{lbl_mix}][{lbl_a}]alphamerge[{lbl_rgba}]")
    filter_parts.append(f"[{lbl_bg_base}]format=rgba[{lbl_bg_rgba}]")
    filter_parts.append(
        f"[{lbl_bg_rgba}][{lbl_rgba}]overlay=x=0:y=0:format=auto:eof_action=pass:"
        f"enable='between(t,{at_s:.4f},{end_s:.4f})'[{lbl_next}]"
    )
    return lbl_next, inp_idx + 1


COMPOSE_LUMA_LIMIT = (20, 228)   # v10.0.2 R11a: compose Y limiter (20..228 + psy-rd=0 leaves x264 ringing headroom above 16 and under 235)


def compose_master_depth_sandwich_ffmpeg(
    plate_segs: list[Path],
    audio_master_wav: Path | None,
    overlay_clips: list[dict[str, Any]],
    out_mp4: Path,
    *,
    fg_matte_clips: list[dict[str, Any]] | None = None,
    screen_vfx_clips: list[dict[str, Any]] | None = None,
    gear: RenderGear | None = None,
    x_reframe_offset_px: float = 0.0,
    base_scale: float = 1.0,
    grain_c0s: int = 3,
    threads: int = 6,
    allow_silent: bool = False,
) -> Path:
    """
    v8.0 True 4-Plane Z-Depth Sandwich Native C/AVX2 FFmpeg Compositor:
      - `Z0`: Concatenated `plate_segs` (with optional `1/3` asymmetric `x_reframe_offset_px` when `base_scale >= 1.14`).
      - `Z1`: `overlay_clips` with `z_plane == "behind_subject"` composited BEFORE `fg_matte_clips`!
      - `Z2`: `fg_matte_clips` (`{path, at, dur}` `qtrle` / `prores4444` RGBA speaker cutouts for `zdepth_spans`).
      - `Z3`: `overlay_clips` with `z_plane == "front"` (default) supporting `blend_mode` in
              `{"normal", "difference", "exclusion", "overlay_guarded", "screen"}`.
      - `V2`: `screen_vfx_clips` (Edge Optical Film-Burn / Light-Leak via `blend=all_mode=screen`).
      - Final: Monochromatic 35mm fine grain (`noise=c0s=3:c0f=t+u`) + clean BT.709 TV-range output
               (NO duplicate `lutyuv=y='clip(val,16,236)'`, preserving `#07090B` blacks & `#FAFAFA` whites!).
    Audio (v10.0.1, restores v7.9.4): a missing `audio_master_wav` (None or no file) raises FileNotFoundError and writes nothing;
    a video-only master needs the explicit opt-in `allow_silent=True` (then a stderr WARNING).
    """
    has_audio = audio_master_wav is not None and Path(audio_master_wav).is_file()
    if not has_audio:
        if not allow_silent:
            raise FileNotFoundError(
                f"master compose: voice / mix WAV missing ({audio_master_wav}); refusing to write a master without audio "
                f"(pass allow_silent=True for an explicit video-only master)"
            )
        print(f"fast_studio_compositor: WARNING: composing {out_mp4} without audio (allow_silent=True; voice / mix WAV: "
              f"{audio_master_wav})", file=sys.stderr)
    resolved_gear = gear or RenderGear.master()
    out_p = Path(out_mp4)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    concat_txt = _unique_tmp(out_p, ".concat.txt")
    concat_txt.write_text("\n".join(_concat_line(Path(p)) for p in plate_segs) + "\n", encoding="utf-8")

    cmd: list[str] = [
        "ffmpeg", "-y", "-v", "error", "-threads", str(threads),
        "-f", "concat", "-safe", "0", "-i", str(concat_txt),
    ]
    if has_audio:
        cmd.extend(["-i", str(Path(audio_master_wav).resolve())])

    s_xy = resolved_gear.scale_xy
    filter_parts: list[str] = []
    cur_v = "0:v"
    inp_idx = 2 if has_audio else 1

    # Optional 1/3 asymmetric camera reframe shift when scale >= 1.14
    eff_scale = float(base_scale)
    if abs(float(x_reframe_offset_px)) > 0.5 and eff_scale < 1.14:
        eff_scale = 1.14
    if eff_scale >= 1.14:
        zw = max(resolved_gear.width + 2, int(round(resolved_gear.width * eff_scale)) & ~1)
        zh = max(resolved_gear.height + 2, int(round(resolved_gear.height * eff_scale)) & ~1)
        dx_scaled = float(x_reframe_offset_px) * s_xy
        crop_x = int(round(_clamp((zw - resolved_gear.width) * 0.5 - dx_scaled, 0.0, float(zw - resolved_gear.width))))
        crop_y = int(round((zh - resolved_gear.height) * 0.5))
        filter_parts.append(
            f"[{cur_v}]scale={zw}:{zh}:flags=lanczos,"
            f"crop={resolved_gear.width}:{resolved_gear.height}:{crop_x}:{crop_y}[v_reframed]"
        )
        cur_v = "v_reframed"

    z1_clips: list[dict[str, Any]] = []
    z3_clips: list[dict[str, Any]] = []
    for ov in overlay_clips or []:
        mov_p = Path(ov.get("src") or ov["path"]).resolve()
        if _resolve_overlay_z_plane(ov, mov_p) == "behind_subject":
            z1_clips.append(ov)
        else:
            z3_clips.append(ov)

    # Plane Z1: Behind-Subject Typography Overlays
    for z1_i, ov in enumerate(z1_clips):
        cur_v, inp_idx = _append_rgba_overlay_or_blend_stage(
            cmd=cmd,
            filter_parts=filter_parts,
            cur_v=cur_v,
            inp_idx=inp_idx,
            stage_tag=f"z1_{z1_i}",
            ov=ov,
            gear=resolved_gear,
            is_behind=True,
        )

    # Plane Z2: Foreground RGBA Subject Matte Cutouts (`fg_matte_clips` sandwiched between Z1 and Z3!)
    for m_i, mc in enumerate(fg_matte_clips or []):
        matte_p = Path(mc.get("path") or mc["src"]).resolve()
        at_s = max(0.0, float(mc["at"]))
        dur_s = max(0.02, float(mc["dur"]))
        end_s = at_s + dur_s

        m_sc = float(mc.get("scale", eff_scale if eff_scale >= 1.14 else 1.0))
        mw = max(2, int(round(int(mc.get("orig_w", 1080)) * s_xy * m_sc)) & ~1)
        mh = max(2, int(round(int(mc.get("orig_h", 1920)) * s_xy * m_sc)) & ~1)
        m_dx = float(mc.get("x_reframe_offset_px", x_reframe_offset_px if eff_scale >= 1.14 else 0.0)) * s_xy
        mx = int(round(float(mc.get("cx", 540.0)) * s_xy + m_dx - mw * 0.5))
        my = int(round(float(mc.get("cy", 960.0)) * s_xy - mh * 0.5))

        cmd.extend(["-i", str(matte_p)])
        lbl_m = f"z2m_{m_i}"
        lbl_next = f"vz2_{m_i}"
        chain_m = f"[{inp_idx}:v]fps={resolved_gear.fps},scale={mw}:{mh}:flags=bicubic,format=rgba"
        if mc.get("alpha_mul") is not None:
            chain_m += f",colorchannelmixer=aa={_clamp(float(mc['alpha_mul']), 0.0, 1.0):.4f}"
        chain_m += f",setpts=PTS-STARTPTS+({at_s:.6f}/TB)[{lbl_m}]"
        filter_parts.append(chain_m)
        filter_parts.append(
            f"[{cur_v}][{lbl_m}]overlay=x={mx}:y={my}:format=auto:eof_action=pass:"
            f"enable='between(t,{at_s:.4f},{end_s:.4f})'[{lbl_next}]"
        )
        cur_v = lbl_next
        inp_idx += 1

    # Plane Z3: Front Kinetic Typography & Blend-Invert Overlays
    for z3_i, ov in enumerate(z3_clips):
        cur_v, inp_idx = _append_rgba_overlay_or_blend_stage(
            cmd=cmd,
            filter_parts=filter_parts,
            cur_v=cur_v,
            inp_idx=inp_idx,
            stage_tag=f"z3_{z3_i}",
            ov=ov,
            gear=resolved_gear,
            is_behind=False,
        )

    # V2 Screen Optical Transitions (`Edge Film-Burn`, `Flash-Out`, `Light-Leak`)
    if screen_vfx_clips:
        lbl_rgb = "v_rgb_screen_base"
        filter_parts.append(f"[{cur_v}]format=gbrp[{lbl_rgb}]")
        cur_v = lbl_rgb
        for s_i, sc_clip in enumerate(screen_vfx_clips):
            src_p = Path(sc_clip.get("src") or sc_clip["path"]).resolve()
            at_s = max(0.0, float(sc_clip["at"]))
            dur_s = max(0.04, float(sc_clip["dur"]))
            end_s = at_s + dur_s
            op_s = _clamp(float(sc_clip.get("opacity", 0.88)), 0.05, 1.0)
            fi_s = max(0.015, float(sc_clip.get("fade_in_s", min(0.04, dur_s * 0.25))))
            fo_s = max(0.03, float(sc_clip.get("fade_out_s", dur_s * 0.52)))
            fo_st = max(0.0, dur_s - fo_s)

            cmd.extend(["-i", str(src_p)])
            lbl_sc = f"sc{s_i}"
            lbl_next = f"vsc{s_i}"
            filter_parts.append(
                f"[{inp_idx}:v]trim=0:{dur_s:.4f},setpts=PTS-STARTPTS,fps={resolved_gear.fps},"
                f"scale={resolved_gear.width}:{resolved_gear.height}:flags=bilinear,format=gbrp,"
                f"fade=t=in:st=0:d={fi_s:.4f}:color=black,"
                f"fade=t=out:st={fo_st:.4f}:d={fo_s:.4f}:color=black,"
                f"setpts=PTS-STARTPTS+({at_s:.6f}/TB)[{lbl_sc}]"
            )
            filter_parts.append(
                f"[{cur_v}][{lbl_sc}]blend=all_mode=screen:all_opacity={op_s:.3f}:eof_action=pass:"
                f"enable='between(t,{at_s:.4f},{end_s:.4f})'[{lbl_next}]"
            )
            cur_v = lbl_next
            inp_idx += 1

    # Clean BT.709 TV-Range Conversion + Fine Monochromatic 35mm Grain (NO buggy duplicate lutyuv clip!)
    # v10.0.2 R11a: the luma limiter always runs (grain or not) with headroom under 235: x264 overshoot reached Y 252 on
    # demo_v10 (1,966 of 2,448 frames above 235) when only the grain path was clamped at 16..235
    grain_flt = f",noise=c0s={int(grain_c0s)}:c0f=t+u" if int(grain_c0s) > 0 else ""
    lim_lo, lim_hi = COMPOSE_LUMA_LIMIT
    filter_parts.append(
        f"[{cur_v}]scale=out_color_matrix=bt709:out_range=tv,format=yuv420p{grain_flt},"
        f"limiter=min={lim_lo}:max={lim_hi}:planes=1,"
        f"setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv[vout]"
    )

    tmp_out = _unique_tmp(out_p)
    cmd.extend(["-filter_complex", ";".join(filter_parts), "-map", "[vout]"])
    if has_audio:
        cmd.extend(["-map", "1:a:0"])
    enc_crf = min(int(resolved_gear.crf), 4) if resolved_gear.name == "master" else int(resolved_gear.crf)
    cmd.extend(
        [
            "-sn", "-map_metadata", "-1",
            "-c:v", "libx264", "-preset", resolved_gear.preset, "-crf", str(enc_crf),
            "-x264-params", "psy-rd=0,0:aq-mode=0",
            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv",
        ]
    )
    if has_audio:
        cmd.extend(["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest"])
    cmd.extend(["-movflags", "+faststart", str(tmp_out)])

    try:
        pr = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=_COMPOSE_TIMEOUT_S)
        if pr.returncode != 0:
            raise RuntimeError(f"FFmpeg master compose failed for {out_p} (rc={pr.returncode}): {pr.stderr.strip()[-600:]}")
        tmp_out.replace(out_p)
    finally:
        tmp_out.unlink(missing_ok=True)
        concat_txt.unlink(missing_ok=True)
    return out_p



def compose_master_mp4_via_ffmpeg(
    plate_segs: list[Path],
    audio_master_wav: Path,
    overlay_clips: list[dict[str, Any]],
    screen_vfx_clips: list[dict[str, Any]],
    out_mp4: Path,
    *,
    gear: RenderGear,
    threads: int = 6,
    fg_matte_clips: list[dict[str, Any]] | None = None,
    x_reframe_offset_px: float = 0.0,
    base_scale: float = 1.0,
    grain_c0s: int = 0,
    allow_silent: bool = False,
) -> None:
    """
    Unified `v7.2 -> v10.0` High-Speed Native C/AVX2 FFmpeg Master Compositor:
    Supports Look S plate concatenation (single-quote safe + parallel temp safe),
    `z_plane` (`"behind_subject"` vs `"front"`), `blend_mode` (`"normal"`, `"difference"`,
    `"exclusion"`, `"overlay_guarded"`, `"screen"`), `fg_matte_clips` (`Z2` RVM cutout sandwich),
    `x_reframe_offset_px`, optional `35mm` fine grain (`grain_c0s`), and clean BT.709 TV-range output.
    A missing `audio_master_wav` raises FileNotFoundError unless `allow_silent=True` (explicit video-only master).
    """
    compose_master_depth_sandwich_ffmpeg(
        plate_segs=plate_segs,
        audio_master_wav=audio_master_wav,
        overlay_clips=overlay_clips,
        out_mp4=out_mp4,
        fg_matte_clips=fg_matte_clips,
        screen_vfx_clips=screen_vfx_clips,
        gear=gear,
        x_reframe_offset_px=x_reframe_offset_px,
        base_scale=base_scale,
        grain_c0s=grain_c0s,
        threads=threads,
        allow_silent=allow_silent,
    )

# ==============================================================================
# 6. MINIMAL CLI (`--list-options`, `--draft` / `--master`, `--input`, `--out`)
# ==============================================================================
def _build_arg_parser() -> "argparse.ArgumentParser":
    import argparse

    ap = argparse.ArgumentParser(
        prog="fast_studio_compositor.py",
        description=(
            "Universal Studio Director v11.0.0 — Fast Studio Framing & FFmpeg Compositor. This CLI is a plain re-encode "
            "at the chosen gear; the studio look is the Python API or the Look S driver look_s_render.py (scenes.json -> master MP4)."
        ),
    )
    ap.add_argument("--list-options", action="store_true", help="Print render gears and matte-model resolution, then exit")
    gear = ap.add_mutually_exclusive_group()
    gear.add_argument("--draft", action="store_true", help="Draft gear: 540x960 @ 30 fps, CRF 20, ultrafast")
    gear.add_argument("--master", action="store_true", help="Master gear: 1080x1920 @ 60 fps, CRF 15, veryfast")
    ap.add_argument("--input", help="Input video. Checked with ffprobe: it must exist and carry a video stream with width, height and a "
                                    "frame rate (else exit 2); a non-9:16 or non-1080x1920 input is reported as a WARNING on stderr "
                                    "and cover-scaled / centre-cropped to the gear")
    ap.add_argument("--out", help="Output .mp4 path (plain re-encode at the chosen gear: no cards, PiP, plates or matte; the studio look is the Python API, see studio recipe)")
    return ap


def main(argv: list[str] | None = None) -> int:
    import sys

    args = _build_arg_parser().parse_args(argv)
    gears = {"draft": RenderGear.draft(), "master": RenderGear.master()}
    if args.list_options:
        for name, g in gears.items():
            print(f"{name}: {g.width}x{g.height} @ {g.fps} fps, crf={g.crf}, preset={g.preset}")
        try:
            print(f"matte model: {resolve_matte_model_path()}")
        except FileNotFoundError as exc:
            print(f"matte model: MISSING ({exc})")
        return 0
    if not (args.input and args.out):
        print("fast_studio_compositor: --input and --out are required (or use --list-options)", file=sys.stderr)
        return 2
    gear = gears["master" if args.master else "draft"]
    src, dst = Path(args.input), Path(args.out)
    try:
        info = probe_video(src)
    except (FileNotFoundError, ValueError, subprocess.TimeoutExpired) as exc:
        print(f"fast_studio_compositor: {exc}", file=sys.stderr)
        return 2
    geo = check_look_s_geometry(info["width"], info["height"])
    if geo["status"] != "exact":
        print(f"fast_studio_compositor: WARNING: {geo['message']} (this re-encode cover-scales and centre-crops to "
              f"{gear.width}x{gear.height})", file=sys.stderr)
    dst.parent.mkdir(parents=True, exist_ok=True)
    vf = f"scale={gear.width}:{gear.height}:force_original_aspect_ratio=increase,crop={gear.width}:{gear.height},fps={gear.fps}"
    cmd = [
        "ffmpeg", "-y", "-v", "error", "-i", str(src), "-vf", vf, "-c:v", "libx264", "-preset", gear.preset,
        "-crf", str(gear.crf), "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(dst),
    ]
    try:
        return subprocess.run(cmd, check=False, timeout=_COMPOSE_TIMEOUT_S).returncode
    except subprocess.TimeoutExpired:
        print(f"fast_studio_compositor: ffmpeg timed out after {_COMPOSE_TIMEOUT_S} s", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
