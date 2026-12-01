#!/usr/bin/env python3
"""Protected-layer definitions shared by the Look S planner (G2 text_layout) and the render gates (master_gate, SPEC 2.1).

Layer *definitions* live here; measurements never do. The planner predicts layers from constants and scene fields
(`predicted_layers`), look_s_render writes the exact layers of every rendered segment into an occupancy sidecar
(`write_sidecar`, `<segment>.occ.npz`) and master_gate reads it back (`read_sidecar`).

Exact layers (bit flags, half resolution 540x960, max-pooled so one full-res pixel sets its half-res cell):
  PIP      the squircle PiP rect of an H / A2 scene, dilated PIP_MARGIN_PX
  NUMERAL  the rendered S-scene numeral glyph, dilated NUMERAL_MARGIN_PX
  UNSAFE   the complement of SAFE_ZONE
  CARD     the frame edge band (+-CARD_EDGE_BAND_PX) of an A1 / P / pop-out card
Detector layers (FACE, PRODUCT, PRODUCT_TOP, PERSON) are measured by master_gate on the rendered segments.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import cv2
import numpy as np

_TOOLS = Path(__file__).resolve().parent
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

from gate_api import InputError  # noqa: E402

GATE_VERSION = 1                       # bump when a sidecar field or a layer definition changes (stale sidecars are refused)
W, H = 1080, 1920                      # Look S portrait space
HALF_W, HALF_H = W // 2, H // 2

INK_ALPHA_MIN = 24                     # plate alpha x opacity above this is visible ink
SAFE_ZONE = (50, 140, 1030, 1760)      # platform safe zone x0, y0, x1, y1 (TikTok L-safe)
PIP_RECTS = {"br": (700, 1446, 1012, 1836), "bl": (68, 1446, 380, 1836)}
PIP_MARGIN_PX = 24
NUMERAL_MARGIN_PX = 16
NUMERAL_GLYPH_DIFF = 8                 # a backdrop pixel whose max channel changes by more than this is numeral glyph
FG_MATTE_MIN = 128                     # behind_subject ink under a foreground matte >= this is hidden
CARD_RECTS = {"dark": (96, 800, 984, 1810), "light": (86, 790, 994, 1810), "popout": (70, 1065, 1010, 1705)}
CARD_EDGE_BAND_PX = 16                 # [UOC] half-width of the card frame edge band text may not cross
FACE_EXPAND = {"side": 0.15, "up": 0.45, "down": 0.1}
PRODUCT_ALPHA_MIN = 128
PRODUCT_DILATE_PX = 24
PRODUCT_TOP_FRAC = 0.2
PRODUCT_TOP_DILATE_PX = 40
# [UOC] plan-time face band (no detector): the head region of a card / cutout scene, before FACE_EXPAND
PLAN_FACE_BOX = {"card": (300, 860, 780, 1300), "cutout": (300, 760, 780, 1240)}

LAYERS = {"PIP": 1, "NUMERAL": 2, "UNSAFE": 4, "CARD": 8, "FACE": 16, "PRODUCT": 32, "PRODUCT_TOP": 64, "PERSON": 128}
EXACT_LAYERS = ("PIP", "NUMERAL", "UNSAFE", "CARD")
# SCENE_MODE_TABLE is the ONE place a scene mode is defined (v10.0.2 breach 19). look_s_render.RENDERERS / BROLL_MODES /
# ALPHA_MODES / CAM_DEFAULTS, occupancy.MODE_LAYERS / pip_rect / card_rect and render_checks (R1a, R4a, R5b) all derive from it, so a
# new mode cannot exist without exact layers, detector layers, a PiP / card geometry and a B-roll flag. _validate_mode_table() runs
# at import and tests/test_occupancy.py pins the cross-module equalities.
#   renderer   fsc function that draws the mode        pip   the mode draws a PiP window (PIP exact layer, pip_rect)
#   card       CARD_RECTS key (A1 / P / popout)        broll the mode plays B-roll (R5b scan, hook motion, plan_broll)
#   alpha      needs a foreground matte                dark_world  background is the dark jewel world
#   face       the speaker's face is shown             popout_ok   the mode may turn into a pop-out card
#   cam        default camera zoom [from, to]          exact / detectors  the layers master_gate measures
SCENE_MODE_TABLE: dict[str, dict] = {
    "H": {"renderer": "render_squircle_pip_window", "pip": True, "card": None, "broll": True, "alpha": False, "dark_world": True,
          "face": False, "popout_ok": False, "cam": (1.0, 1.06), "exact": ["PIP", "UNSAFE"], "detectors": ["PRODUCT", "PRODUCT_TOP"]},
    "A2": {"renderer": "render_squircle_pip_window", "pip": True, "card": None, "broll": True, "alpha": False, "dark_world": True,
           "face": False, "popout_ok": False, "cam": (1.0, 1.06), "exact": ["PIP", "UNSAFE"], "detectors": ["PRODUCT", "PRODUCT_TOP"]},
    "A1": {"renderer": "render_full_head_studio_card", "pip": False, "card": "dark", "broll": False, "alpha": False,
           "dark_world": True, "face": True, "popout_ok": True, "cam": (0.96, 0.99), "exact": ["CARD", "UNSAFE"],
           "detectors": ["FACE"]},
    "P": {"renderer": "render_full_head_studio_card", "pip": False, "card": "light", "broll": False, "alpha": False,
          "dark_world": False, "face": True, "popout_ok": True, "cam": (0.96, 0.99), "exact": ["CARD", "UNSAFE"],
          "detectors": ["FACE"]},
    "B": {"renderer": "render_bottom_flush_cutout", "pip": False, "card": None, "broll": False, "alpha": True, "dark_world": True,
          "face": True, "popout_ok": False, "cam": (1.015, 1.04), "exact": ["UNSAFE"], "detectors": ["FACE", "PERSON"]},
    "S": {"renderer": "render_bottom_flush_cutout", "pip": False, "card": None, "broll": False, "alpha": True, "dark_world": True,
          "face": True, "popout_ok": False, "cam": (1.015, 1.04), "exact": ["NUMERAL", "UNSAFE"], "detectors": ["FACE", "PERSON"]},
    "N": {"renderer": "apply_fullwidth_neon_rim_blackout", "pip": False, "card": None, "broll": False, "alpha": True,
          "dark_world": False, "face": True, "popout_ok": False, "cam": (1.0, 1.03), "exact": ["UNSAFE"],
          "detectors": ["FACE", "PERSON"]},
}
POPOUT_MODE = {"renderer": "render_popout_studio_card", "pip": False, "card": "popout", "broll": False, "alpha": True,
               "dark_world": False, "face": True, "popout_ok": False, "cam": (1.0, 1.02), "exact": ["CARD", "UNSAFE"],
               "detectors": ["FACE", "PERSON"]}
_MODE_KEYS = ("renderer", "pip", "card", "broll", "alpha", "dark_world", "face", "popout_ok", "cam", "exact", "detectors")


def _validate_mode_table() -> None:
    for name, row in {**SCENE_MODE_TABLE, "popout": POPOUT_MODE}.items():
        miss = [k for k in _MODE_KEYS if k not in row]
        extra = [k for k in row if k not in _MODE_KEYS]
        if miss or extra:
            raise InputError(f"occupancy.SCENE_MODE_TABLE[{name!r}]: missing {miss}, unknown {extra}")
        if row["card"] is not None and row["card"] not in CARD_RECTS:
            raise InputError(f"mode {name!r}: card {row['card']!r} is not in CARD_RECTS")
        if bool(row["pip"]) != ("PIP" in row["exact"]):
            raise InputError(f"mode {name!r}: pip={row['pip']} but exact layers {row['exact']}")
        if bool(row["card"]) != ("CARD" in row["exact"]):
            raise InputError(f"mode {name!r}: card={row['card']!r} but exact layers {row['exact']}")
        if "UNSAFE" not in row["exact"] or not row["detectors"]:
            raise InputError(f"mode {name!r}: every mode needs the UNSAFE exact layer and >= 1 detector layer")
        if row["broll"] and not (row["pip"] and "PRODUCT" in row["detectors"]):
            raise InputError(f"mode {name!r}: a B-roll mode needs a PiP window and the PRODUCT detector (R1a / R1b / R5b / R4a)")
        bad = [x for x in row["exact"] + row["detectors"] if x not in LAYERS]
        if bad:
            raise InputError(f"mode {name!r}: unknown layers {bad}")


_validate_mode_table()
MODE_LAYERS_CARD = {m: r["card"] for m, r in {**SCENE_MODE_TABLE, "popout": POPOUT_MODE}.items() if r["card"]}
RENDERERS: dict[str, str] = {m: r["renderer"] for m, r in SCENE_MODE_TABLE.items()}
PIP_MODES = frozenset(m for m, r in SCENE_MODE_TABLE.items() if r["pip"])
BROLL_MODES = frozenset(m for m, r in SCENE_MODE_TABLE.items() if r["broll"])
ALPHA_MODES = frozenset(m for m, r in SCENE_MODE_TABLE.items() if r["alpha"])
FACE_MODES = frozenset(m for m, r in SCENE_MODE_TABLE.items() if r["face"])
DARK_WORLD_MODES = frozenset(m for m, r in SCENE_MODE_TABLE.items() if r["dark_world"])
POPOUT_MODES = frozenset(m for m, r in SCENE_MODE_TABLE.items() if r["popout_ok"])
CAM_DEFAULTS = {m: r["cam"] for m, r in {**SCENE_MODE_TABLE, "popout": POPOUT_MODE}.items()}
# every look_s_render.RENDERERS mode (+ "popout") -> its exact layers and the detector layers master_gate measures
MODE_LAYERS: dict[str, dict] = {m: {"exact": list(r["exact"]), "detectors": list(r["detectors"])}
                                for m, r in {**SCENE_MODE_TABLE, "popout": POPOUT_MODE}.items()}


def overlay_duplicate_problems(overlays: list[dict]) -> list[str]:
    """Breach 18: an explicit overlay `id` may appear once, and one plate may not be listed twice at the same time (a double
    bake of the same text). Empty list = ok. Used by look_s_render (input) and master_gate (gate inputs)."""
    seen_ids: dict[str, int] = {}
    seen_at: dict[tuple[str, float], int] = {}
    out: list[str] = []
    for i, ov in enumerate(overlays):
        oid = ov.get("id")
        if oid is not None and str(oid) != "":
            if str(oid) in seen_ids:
                out.append(f"overlay #{i} repeats id {str(oid)!r} of overlay #{seen_ids[str(oid)]}")
            seen_ids.setdefault(str(oid), i)
        key = (str(ov.get("src")), round(float(ov.get("at", 0.0)), 6))
        if key in seen_at:
            out.append(f"overlay #{i} lists plate {Path(key[0]).name} at {key[1]} s again (overlay #{seen_at[key]}): double bake")
        seen_at.setdefault(key, i)
    return out


def scene_kind(scene: dict) -> str:
    """MODE_LAYERS key of a scene: "popout" for a pop-out card, else its mode."""
    return "popout" if scene.get("popout") else str(scene["mode"])


def card_rect(scene: dict) -> tuple[int, int, int, int] | None:
    key = MODE_LAYERS_CARD.get(scene_kind(scene))
    return CARD_RECTS[key] if key else None


def pip_rect(scene: dict) -> tuple[int, int, int, int] | None:
    if scene_kind(scene) not in PIP_MODES:
        return None
    return PIP_RECTS.get(str(scene.get("pip", "br")), PIP_RECTS["br"])


def _grow(box, px: float) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = box
    return (int(np.floor(x0 - px)), int(np.floor(y0 - px)), int(np.ceil(x1 + px)), int(np.ceil(y1 + px)))


def _clip(box) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = box
    return (max(0, x0), max(0, y0), min(W, x1), min(H, y1))


def expand_face(box) -> tuple[int, int, int, int]:
    """FACE layer of a detected / planned face box: +15 % on the sides, +45 % up, +10 % down."""
    x0, y0, x1, y1 = (float(v) for v in box)
    w, h = x1 - x0, y1 - y0
    return _clip((int(np.floor(x0 - FACE_EXPAND["side"] * w)), int(np.floor(y0 - FACE_EXPAND["up"] * h)),
                  int(np.ceil(x1 + FACE_EXPAND["side"] * w)), int(np.ceil(y1 + FACE_EXPAND["down"] * h))))


def predicted_layers(scene: dict, numeral_box: tuple | None = None) -> dict[str, Any]:
    """Plan-time layers of one scene from constants and scene fields only (no detector). Values are full-res boxes
    (x0, y0, x1, y1, x1 / y1 exclusive), already dilated by the layer margin:
      PIP, NUMERAL (needs numeral_box), CARD (the card rect: text may not cross its edge band), FACE (planned face band),
      PRODUCT (the scene's declared product_box), and UNSAFE = SAFE_ZONE itself (text must lie inside it)."""
    out: dict[str, Any] = {"UNSAFE": SAFE_ZONE}
    kind = scene_kind(scene)
    if kind not in MODE_LAYERS:
        raise InputError(f"scene {scene.get('id')}: unknown mode {kind!r} (occupancy.MODE_LAYERS)")
    pr = pip_rect(scene)
    if pr:
        out["PIP"] = _clip(_grow(pr, PIP_MARGIN_PX))
    if "NUMERAL" in MODE_LAYERS[kind]["exact"] and numeral_box is not None:
        out["NUMERAL"] = _clip(_grow(numeral_box, NUMERAL_MARGIN_PX))
    cr = card_rect(scene)
    if cr:
        out["CARD"] = cr
    if cr and "FACE" in MODE_LAYERS[kind]["detectors"]:
        out["FACE"] = expand_face(PLAN_FACE_BOX["card"])
    elif "FACE" in MODE_LAYERS[kind]["detectors"]:
        out["FACE"] = expand_face(PLAN_FACE_BOX["cutout"])
    if scene.get("product_box"):
        out["PRODUCT"] = _clip(_grow([float(v) for v in scene["product_box"]], PRODUCT_DILATE_PX))
    return out


# ----------------------------------------------------------------------------- exact bitfield
def maxpool_half(mask_full: np.ndarray) -> np.ndarray:
    """bool H x W -> bool H/2 x W/2 (a half-res cell is set when any of its 4 full-res pixels is)."""
    m = np.asarray(mask_full, bool)
    h, w = m.shape
    return m[:h - h % 2, :w - w % 2].reshape(h // 2, 2, w // 2, 2).any(axis=(1, 3))


def _box_mask(box, shape=(H, W)) -> np.ndarray:
    m = np.zeros(shape, bool)
    x0, y0, x1, y1 = _clip(box)
    if x1 > x0 and y1 > y0:
        m[y0:y1, x0:x1] = True
    return m


def dilate(mask: np.ndarray, px: int) -> np.ndarray:
    if px <= 0:
        return np.asarray(mask, bool)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * px + 1, 2 * px + 1))
    return cv2.dilate(np.asarray(mask, np.uint8), k) > 0


def numeral_glyph_mask(backdrop: np.ndarray, backdrop_numeral: np.ndarray) -> np.ndarray:
    """Full-res bool glyph of the S numeral: pixels the numeral changed by > NUMERAL_GLYPH_DIFF in any channel."""
    a, b = np.asarray(backdrop, np.int16), np.asarray(backdrop_numeral, np.int16)
    d = np.abs(a - b)
    return (d.max(axis=2) if d.ndim == 3 else d) > NUMERAL_GLYPH_DIFF


def exact_bitfield(scene: dict, numeral_glyph: np.ndarray | None = None) -> np.ndarray:
    """uint8 960x540 bitfield of the exact layers of one scene (LAYERS bits; max-pooled from full res)."""
    out = np.zeros((HALF_H, HALF_W), np.uint8)
    out[maxpool_half(~_box_mask(SAFE_ZONE))] |= LAYERS["UNSAFE"]
    pr = pip_rect(scene)
    if pr:
        out[maxpool_half(_box_mask(_grow(pr, PIP_MARGIN_PX)))] |= LAYERS["PIP"]
    cr = card_rect(scene)
    if cr:
        band = _box_mask(_grow(cr, CARD_EDGE_BAND_PX)) & ~_box_mask(_grow(cr, -CARD_EDGE_BAND_PX))
        out[maxpool_half(band)] |= LAYERS["CARD"]
    if numeral_glyph is not None and np.any(numeral_glyph):
        out[maxpool_half(dilate(numeral_glyph, NUMERAL_MARGIN_PX))] |= LAYERS["NUMERAL"]
    return out


# ----------------------------------------------------------------------------- sidecar
def sidecar_path(segment: Path) -> Path:
    s = Path(segment)
    return s.with_name(s.name + ".occ.npz")


def write_sidecar(path: Path, exact: np.ndarray, backdrop: np.ndarray, backdrop_numeral: np.ndarray | None, meta: dict) -> None:
    """Occupancy sidecar of one segment: the exact bitfield (uint8 960x540), the clean backdrop (BGR, full res, no person / PiP /
    text) and the S backdrop with its numeral; meta must carry `segment_hash`. GATE_VERSION is stamped in."""
    if "segment_hash" not in meta:
        raise ValueError("occupancy sidecar meta needs segment_hash")
    exact = np.asarray(exact, np.uint8)
    if exact.shape != (HALF_H, HALF_W):
        raise ValueError(f"exact bitfield must be {(HALF_H, HALF_W)}, got {exact.shape}")
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp.npz")
    arrays = {"exact": exact, "backdrop": np.asarray(backdrop, np.uint8)}
    if backdrop_numeral is not None:
        arrays["backdrop_numeral"] = np.asarray(backdrop_numeral, np.uint8)
    np.savez_compressed(tmp, meta=np.array(json.dumps({**meta, "gate_version": GATE_VERSION}, sort_keys=True)), **arrays)
    tmp.replace(p)


def read_sidecar(path: Path, segment_hash: str | None = None) -> dict:
    """{exact, backdrop, backdrop_numeral (or None), meta}. InputError on a missing / unreadable / stale sidecar (other
    GATE_VERSION, or a segment_hash other than the expected one)."""
    p = Path(path)
    if not p.is_file():
        raise InputError(f"occupancy sidecar missing: {p} (look_s_render writes one per segment)")
    try:
        with np.load(p, allow_pickle=False) as z:
            meta = json.loads(str(z["meta"]))
            doc = {"exact": z["exact"].copy(), "backdrop": z["backdrop"].copy(),
                   "backdrop_numeral": z["backdrop_numeral"].copy() if "backdrop_numeral" in z.files else None, "meta": meta}
    except (OSError, ValueError, KeyError) as exc:
        raise InputError(f"occupancy sidecar unreadable: {p}: {exc}") from exc
    if meta.get("gate_version") != GATE_VERSION:
        raise InputError(f"occupancy sidecar {p.name}: gate_version {meta.get('gate_version')} != {GATE_VERSION} (re-render)")
    if segment_hash is not None and meta.get("segment_hash") != segment_hash:
        raise InputError(f"occupancy sidecar {p.name}: segment_hash {meta.get('segment_hash')} != {segment_hash}")
    if doc["exact"].shape != (HALF_H, HALF_W):
        raise InputError(f"occupancy sidecar {p.name}: exact bitfield shape {doc['exact'].shape}")
    return doc
