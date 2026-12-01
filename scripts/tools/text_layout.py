#!/usr/bin/env python3
"""text_layout.py (v10.0.2): plan-time text placement for Look S. Pure functions, no I/O (SPEC 2.1, rules R1d and R2b).

  polarity_for(scene_mode, popout, base_luma)   R2b: "light" for P, pop-out and any scene whose base luma under the text box is
                                                > POLARITY_LIGHT_LUMA; "dark" otherwise. An unknown mode or a non-finite luma raises.
  scene_polarity(scene) / scene_at(scenes, t)   the same from a scenes.json row; the scene a beat starting at t lands in
  numeral_box(cx, cy, size)                     predicted frame box of the S-scene numeral (render_gradient_italic_headline)
  numeral_anchor(scene, text_boxes)             R1d: (cx, cy, size) of the numeral in a free band that never collides with planned
                                                text; InputError when no position is free
  place_text_safe(overlays, scenes, layers_for, ink_boxes)
                                                R1d: every overlay is kept inside SAFE_ZONE and clear of every predicted layer of
                                                the scenes it spans (`layers_for(scene)` -> {name: box | [boxes] | mask}, e.g.
                                                occupancy.predicted_layers); a blocked overlay moves to the nearest legal slot
                                                (size never changes); InputError naming the overlay when none exists

Layer values (occupancy.predicted_layers, already dilated by their margins): a box (x0, y0, x1, y1) in 1080x1920 frame px (x1 / y1
exclusive), a list of boxes, or a 2-D mask (1920x1080 or any size with the same aspect). Every layer is an obstacle except two,
whose meaning comes from occupancy: UNSAFE is the zone text must lie inside (SAFE_ZONE), CARD is the card rect whose frame edge
band (+-occupancy.CARD_EDGE_BAND_PX) text may not cross (fully on the card or fully off it is fine). Layer definitions and margins
live in occupancy (shared with the rendered gates R1a / R1b, which measure independently).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Any, Callable, Sequence

_TOOLS = Path(__file__).resolve().parent
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

import occupancy  # noqa: E402  (layer definitions shared with the render gates)
from gate_api import InputError  # noqa: E402

FRAME_W, FRAME_H = occupancy.W, occupancy.H
SAFE_ZONE = occupancy.SAFE_ZONE            # platform safe zone x0, y0, x1, y1
CONTAIN_LAYERS = ("UNSAFE",)               # value = the zone text must lie inside
EDGE_BAND_LAYERS = ("CARD",)               # value = a rect whose edge band text may not cross
POLARITY_LIGHT_LUMA = 150                  # mean base luma under the text box above this -> light polarity (R2b)
SCENE_MODES = ("H", "A1", "A2", "A0", "P", "B", "S", "N", "D")
LIGHT_MODES = ("P",)
NUMERAL_DEFAULT = (540, 520, 300)          # look_s_render S scene: render_gradient_italic_headline centre (540, 520), target width 300
NUMERAL_HALF_W, NUMERAL_HALF_H = 0.5, 0.8  # numeral box half extents as a fraction of its size (Playfair italic digits measured
                                           # at 300: widest 288 px, tallest "1" 450 px)
NUMERAL_MARGIN_PX = occupancy.NUMERAL_MARGIN_PX   # clearance between the numeral box and planned text
NUMERAL_CY_MAX = 960                       # [UOC] the numeral stays in the upper half (behind the head, above the cutout's chest)
NUMERAL_STEP_PX = 20
SLOT_STEP_PX = 4
TOL_S = 1e-3


# ----------------------------------------------------------------------------- polarity (R2b)
def polarity_for(scene_mode: str, popout: bool = False, base_luma: float | None = None) -> str:
    """"light" | "dark" for text over a scene. P, pop-out, or a mean base luma > POLARITY_LIGHT_LUMA under the box -> "light"."""
    mode = str(scene_mode or "").strip().upper()
    if mode not in SCENE_MODES:
        raise InputError(f"polarity_for: unknown scene mode {scene_mode!r} (known: {', '.join(SCENE_MODES)})")
    luma = None
    if base_luma is not None:
        try:
            luma = float(base_luma)
        except (TypeError, ValueError) as exc:
            raise InputError(f"polarity_for: base_luma {base_luma!r} is not a number") from exc
        if not math.isfinite(luma) or not 0.0 <= luma <= 255.0:
            raise InputError(f"polarity_for: base_luma {base_luma!r} must be a finite 0..255 value")
    if mode in LIGHT_MODES or bool(popout) or (luma is not None and luma > POLARITY_LIGHT_LUMA):
        return "light"
    return "dark"


def _span(scene: dict) -> tuple[float, float]:
    try:
        a = float(scene["start"] if "start" in scene else scene["t0"])
        b = float(scene["end"] if "end" in scene else scene["t1"])
    except (KeyError, TypeError, ValueError) as exc:
        raise InputError(f"scene {scene.get('id')!r} needs start / end (or t0 / t1) seconds") from exc
    if not (math.isfinite(a) and math.isfinite(b) and b > a):
        raise InputError(f"scene {scene.get('id')!r}: bad span {a}..{b}")
    return a, b


def scene_rows(scenes: Any) -> list[dict]:
    """The scene list of a scenes.json document ({"scenes": [...]}) or a bare list."""
    rows = scenes.get("scenes") if isinstance(scenes, dict) else scenes
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise InputError("scenes must be a list of scene objects or {\"scenes\": [...]}")
    return rows


def scene_at(scenes: Any, t: float) -> dict | None:
    """The scene whose [start, end) holds t (the last scene also owns its end); None outside every scene."""
    rows = scene_rows(scenes)
    t = float(t)
    for r in rows:
        a, b = _span(r)
        if a - TOL_S <= t < b - TOL_S:
            return r
    if rows:
        a, b = _span(rows[-1])
        if abs(t - b) <= TOL_S:
            return rows[-1]
    return None


def scene_polarity(scene: dict) -> str:
    """polarity_for() of a scenes.json row (mode, popout, optional measured base_luma)."""
    return polarity_for(scene.get("mode"), bool(scene.get("popout")), scene.get("base_luma"))


# ----------------------------------------------------------------------------- geometry helpers
def _box(v: Sequence[float]) -> tuple[float, float, float, float]:
    x0, y0, x1, y1 = (float(c) for c in v)
    return x0, y0, x1, y1


def _overlap(a: Sequence[float], b: Sequence[float]) -> bool:
    return min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])


def _inside(box: Sequence[float], zone: Sequence[float]) -> bool:
    return box[0] >= zone[0] - 1e-6 and box[1] >= zone[1] - 1e-6 and box[2] <= zone[2] + 1e-6 and box[3] <= zone[3] + 1e-6


def _grow(box: Sequence[float], m: float) -> tuple[float, float, float, float]:
    return box[0] - m, box[1] - m, box[2] + m, box[3] + m


def _is_box(v: Any) -> bool:
    return isinstance(v, (list, tuple)) and len(v) == 4 and all(isinstance(c, (int, float)) and not isinstance(c, bool) for c in v)


def _shapes(name: str, value: Any) -> list[tuple[str, Any]]:
    """Normalise one layer value to [(kind, shape)]: ("box" | "contain" | "edge", (x0, y0, x1, y1)) or ("mask", 2-D array)."""
    if value is None:
        return []
    if name in CONTAIN_LAYERS or name in EDGE_BAND_LAYERS:
        if not _is_box(value):
            raise InputError(f"layer {name}: expected one box (x0, y0, x1, y1), got {value!r}")
        return [("contain" if name in CONTAIN_LAYERS else "edge", _box(value))]
    if hasattr(value, "shape") and hasattr(value, "any"):
        if len(value.shape) != 2 or value.shape[0] <= 0 or value.shape[1] <= 0:
            raise InputError(f"layer {name}: mask must be 2-D, got shape {tuple(value.shape)}")
        return [("mask", value)]
    if _is_box(value):
        return [("box", _box(value))]
    if isinstance(value, (list, tuple)) and all(_is_box(v) for v in value):
        return [("box", _box(v)) for v in value]
    raise InputError(f"layer {name}: expected a box (x0, y0, x1, y1), a list of boxes or a 2-D mask, got {type(value).__name__}")


def _hits_shape(box: Sequence[float], kind: str, shape: Any) -> bool:
    if kind == "box":
        return _overlap(box, shape)
    if kind == "contain":
        return not _inside(box, shape)
    if kind == "edge":
        band = occupancy.CARD_EDGE_BAND_PX
        return _overlap(box, _grow(shape, band)) and not _inside(box, _grow(shape, -band))
    h, w = shape.shape
    sx, sy = w / FRAME_W, h / FRAME_H
    x0, y0 = max(0, int(math.floor(box[0] * sx))), max(0, int(math.floor(box[1] * sy)))
    x1, y1 = min(w, int(math.ceil(box[2] * sx))), min(h, int(math.ceil(box[3] * sy)))
    return x1 > x0 and y1 > y0 and bool(shape[y0:y1, x0:x1].any())


def _blocking(box: Sequence[float], obstacles: list[tuple[str, str, Any]]) -> list[str]:
    return sorted({name for name, kind, shape in obstacles if _hits_shape(box, kind, shape)})


# ----------------------------------------------------------------------------- numeral (R1d)
def numeral_box(cx: float, cy: float, size: float) -> tuple[int, int, int, int]:
    """Predicted frame box of the numeral drawn at centre (cx, cy) with target width `size` (covers every digit)."""
    hw, hh = NUMERAL_HALF_W * float(size), NUMERAL_HALF_H * float(size)
    return (int(math.floor(cx - hw)), int(math.floor(cy - hh)), int(math.ceil(cx + hw)), int(math.ceil(cy + hh)))


def numeral_anchor(scene: dict, text_boxes: list[tuple[int, int, int, int]]) -> tuple[int, int, int]:
    """(cx, cy, size) for the S-scene numeral: the default (540, 520, 300) when free, else the nearest free position in the upper
    band (inside SAFE_ZONE, centre y <= NUMERAL_CY_MAX) whose box keeps NUMERAL_MARGIN_PX from every planned text box.
    InputError when no position is free (the plan must move its text; there is no silent overlap)."""
    cx0, cy0, size = NUMERAL_DEFAULT
    boxes = [_box(b) for b in text_boxes]
    hh = NUMERAL_HALF_H * size
    lo = int(math.ceil(SAFE_ZONE[1] + hh))
    hi = int(min(NUMERAL_CY_MAX, SAFE_ZONE[3] - hh))
    xs = sorted({cx0, int(SAFE_ZONE[0] + NUMERAL_HALF_W * size), int(SAFE_ZONE[2] - NUMERAL_HALF_W * size)}, key=lambda x: abs(x - cx0))
    ys = sorted(range(lo, hi + 1, NUMERAL_STEP_PX), key=lambda y: (abs(y - cy0), y))
    if lo <= cy0 <= hi:
        ys = [cy0] + [y for y in ys if y != cy0]
    for cy in ys:
        for cx in xs:
            nb = numeral_box(cx, cy, size)
            if _inside(nb, SAFE_ZONE) and not any(_overlap(_grow(nb, NUMERAL_MARGIN_PX), b) for b in boxes):
                return int(cx), int(cy), int(size)
    raise InputError(f"scene {scene.get('id')!r}: no free band for the numeral (size {size}) clear of {len(boxes)} planned text "
                     f"box(es) by {NUMERAL_MARGIN_PX} px; move the text or shorten it")


# ----------------------------------------------------------------------------- overlays (R1d)
def overlay_id(ov: dict, index: int) -> str:
    """Stable id of an overlay row: its `id`, else its plate file name, else '#index'."""
    if ov.get("id"):
        return str(ov["id"])
    if ov.get("src"):
        return Path(str(ov["src"])).name
    return f"#{index}"


def overlay_frame_box(ov: dict, ink: Sequence[float] | None = None) -> tuple[float, float, float, float]:
    """Frame box of the ink box `ink` (plate px; None = the whole plate) of an overlay placed at cx / cy / scale."""
    try:
        s, w, h = float(ov.get("scale", 1.0)), float(ov["orig_w"]), float(ov["orig_h"])
        cx, cy = float(ov["cx"]), float(ov["cy"])
    except (KeyError, TypeError, ValueError) as exc:
        raise InputError(f"overlay {ov.get('id') or ov.get('src')!r} needs cx, cy, orig_w, orig_h (and scale)") from exc
    ink = _box(ink) if ink is not None else (0.0, 0.0, w, h)
    left, top = cx - w * s / 2.0, cy - h * s / 2.0
    return left + ink[0] * s, top + ink[1] * s, left + ink[2] * s, top + ink[3] * s


def _find_slot(box: tuple[float, float, float, float], obstacles: list[tuple[str, str, Any]]) -> tuple[float, float] | None:
    """(dx, dy) of the nearest position inside SAFE_ZONE with no obstacle hit; None when there is none."""
    sx0, sy0, sx1, sy1 = SAFE_ZONE
    bw, bh = box[2] - box[0], box[3] - box[1]
    if bw > sx1 - sx0 + 1e-6 or bh > sy1 - sy0 + 1e-6:
        return None
    clamp = max(sx0 - box[0], 0.0) + min(sx1 - box[2], 0.0)
    dxs = sorted({round(clamp, 3), round((FRAME_W - bw) / 2.0 - box[0], 3), round(sx0 - box[0], 3), round(sx1 - box[2], 3)},
                 key=abs)
    ys = {float(box[1]), float(sy0), float(sy1 - bh)} | {float(y) for y in range(int(math.ceil(sy0)), int(sy1 - bh) + 1, SLOT_STEP_PX)}
    band = occupancy.CARD_EDGE_BAND_PX
    for _n, k, s in obstacles:
        if k == "box":
            ys |= {s[3], s[1] - bh}
        elif k == "edge":
            ys |= {s[1] - band - bh, s[1] + band, s[3] + band, s[3] - band - bh}
    best: tuple[float, float, float] | None = None
    for y in sorted(ys):
        if not sy0 - 1e-6 <= y <= sy1 - bh + 1e-6:
            continue
        for dx in dxs:
            cand = (box[0] + dx, y, box[2] + dx, y + bh)
            cost = abs(dx) + abs(y - box[1])
            if (best is None or cost < best[0]) and _inside(cand, SAFE_ZONE) and not _blocking(cand, obstacles):
                best = (cost, dx, y - box[1])
    return None if best is None else (best[1], best[2])


def place_text_safe(overlays: list[dict], scenes: list[dict], layers_for: Callable[[dict], dict],
                    ink_boxes: dict[str, tuple] | None = None) -> tuple[list[dict], list[dict]]:
    """(new overlays, report rows {id, at, moved_from, moved_to, layer}). Every overlay is checked against the predicted layers of
    every scene its window [at, at + dur) overlaps and against SAFE_ZONE; a blocked one moves (cx / cy only, size unchanged) to the
    nearest legal slot. The input is never mutated. InputError (exit 2) names the overlay when no legal slot exists."""
    if not isinstance(overlays, list) or not callable(layers_for):
        raise InputError("place_text_safe: overlays must be a list and layers_for a callable")
    rows = scene_rows(scenes)
    spans = [(_span(sc), sc) for sc in rows]
    out: list[dict] = []
    report: list[dict] = []
    for i, ov in enumerate(overlays):
        oid = overlay_id(ov, i)
        try:
            a = float(ov["at"])
            b = a + float(ov["dur"])
        except (KeyError, TypeError, ValueError) as exc:
            raise InputError(f"overlay {oid}: needs at and dur seconds") from exc
        obstacles: list[tuple[str, str, Any]] = []
        for (s0, s1), sc in spans:
            if min(b, s1) - max(a, s0) > TOL_S:
                layers = layers_for(sc)
                if not isinstance(layers, dict):
                    raise InputError(f"layers_for(scene {sc.get('id')!r}) must return a dict of layers")
                for name, val in layers.items():
                    obstacles += [(str(name), kind, shape) for kind, shape in _shapes(str(name), val)]
        ink = (ink_boxes or {}).get(oid)
        box = overlay_frame_box(ov, ink)
        hit = sorted(set(_blocking(box, obstacles)) | (set() if _inside(box, SAFE_ZONE) else {"UNSAFE"}))
        if not hit:
            out.append(dict(ov))
            continue
        shift = _find_slot(box, obstacles)
        if shift is None:
            raise InputError(f"overlay {oid} at {a:.2f}-{b:.2f} s: no legal position inside the safe zone {SAFE_ZONE} clear of "
                             f"{sorted({n for n, _k, _s in obstacles}) or ['(no layers)']} (blocked by {hit}); shorten or rewrap "
                             "the text, or change the scene")
        nov = {**ov, "cx": round(float(ov["cx"]) + shift[0], 2), "cy": round(float(ov["cy"]) + shift[1], 2)}
        report.append({"id": oid, "at": a, "moved_from": [float(ov["cx"]), float(ov["cy"])], "moved_to": [nov["cx"], nov["cy"]],
                       "layer": hit})
        out.append(nov)
    return out, report
