#!/usr/bin/env python3
"""Photosensitivity-safe flash transitions of the Podcast Amber Orbit style (R4b.flash_master).

R4b rejects any master frame whose mean luma is above motion_gate.FLASH_LUMA_CAP (220) unless it sits inside a bright run held
for >= 1 s. The v10.0.0 flash was a pure-white frame (mean 246 after encode) and the white-card scenes began and ended on a bare
white frame, so every `white_flash_2f` cut and every white-card fade was a REJECT. Each preset below is capped at
PEAK_MEAN_LUMA_MAX (215, 5 below the gate): the flash is still a flash (2 frames, a bright pulse at 60 fps), it just stops short
of white.

  white_flash_2f          the last 2 frames of a shot are blended toward white; `apply_white_flash` clamps the blend so the
                          frame mean never exceeds PEAK_MEAN_LUMA_MAX whatever the shot's own brightness
  warm_amber_light_leak   the amber leak clip is screen-blended at `opacity` (fast_studio_compositor.screen_vfx_clips)
  WHITE_CARD_BASE_LEVEL   the "white" paper under the white-card scenes (kt19 / kt21); a bare frame of it must stay <= the cap

The flash cap is a design margin under the gate cap, not a gate threshold: the gate keeps its own constant (motion_gate).
"""

from __future__ import annotations

from typing import Any

import numpy as np

PEAK_MEAN_LUMA_MAX = 215.0
ROUNDING_MARGIN = 0.5          # uint8 rounding of the blended frame
WHITE_CARD_BASE_LEVEL = 212
WHITE_CARD_STATES = ("PO03_WHITE_CARD_ORANGE_BEHIND", "PO05_WHITE_DUAL_CARD_RIBBON")   # shots whose base frame is the white paper

FLASH_PRESETS: dict[str, dict[str, Any]] = {
    "white_flash_2f": {"kind": "white_pulse", "frames_at_60fps": 2, "alpha": (0.60, 0.70)},
    "warm_amber_light_leak": {"kind": "screen_leak", "opacity": 0.45, "dur_s": 0.35},
}


def mean_luma(bgr: np.ndarray) -> float:
    """Mean Y (0..255, BT.601 weights, the gate's units) of a BGR frame."""
    f = bgr.astype(np.float32)
    return float((0.114 * f[..., 0] + 0.587 * f[..., 1] + 0.299 * f[..., 2]).mean())


def flash_frame_count(preset: str, fps: float) -> int:
    return max(1, int(round(FLASH_PRESETS[preset]["frames_at_60fps"] * (fps / 60.0))))


def flash_alpha_curve(preset: str, fps: float) -> list[float]:
    """White-blend weight of each flash frame (last = the peak) of a `white_pulse` preset at `fps`."""
    spec = FLASH_PRESETS[preset]
    if spec["kind"] != "white_pulse":
        raise ValueError(f"{preset} is not a white pulse")
    n = flash_frame_count(preset, fps)
    pts = spec["alpha"]
    if n <= len(pts):
        return [float(a) for a in pts[len(pts) - n:]]
    return [float(a) for a in np.interp(np.linspace(0, len(pts) - 1, n), range(len(pts)), pts)]


def apply_white_flash(frame_bgr: np.ndarray, alpha: float) -> np.ndarray:
    """New frame = `frame_bgr` screened toward white by `alpha`, with `alpha` lowered when the result's mean luma would pass
    PEAK_MEAN_LUMA_MAX (mean luma is linear in alpha: base + alpha * (255 - base))."""
    base, cap = mean_luma(frame_bgr), PEAK_MEAN_LUMA_MAX - ROUNDING_MARGIN
    a = 0.0 if base >= cap else min(float(alpha), (cap - base) / max(1e-6, 255.0 - base))
    f = frame_bgr.astype(np.float32)
    return np.clip(f + a * (255.0 - f) + 0.5, 0.0, 255.0).astype(np.uint8)


def white_card_frame(width: int = 1080, height: int = 1920) -> np.ndarray:
    return np.full((height, width, 3), WHITE_CARD_BASE_LEVEL, dtype=np.uint8)


def leak_allowed(shots: list[dict[str, Any]], i: int) -> bool:
    """A screen-blended light leak at the cut after shot `i` (it spans 0.14 s before to 0.21 s after the cut) is legal only over dark
    footage: screened onto the white paper (base ~198) it lifts the frame mean to ~245 and R4b rejects it. So no leak when the
    outgoing or the incoming shot is a white card (the white-card cut already carries its own capped flash)."""
    near = [shots[j].get("state", "") for j in (i, i + 1) if 0 <= j < len(shots)]
    return not any(st in WHITE_CARD_STATES for st in near)
