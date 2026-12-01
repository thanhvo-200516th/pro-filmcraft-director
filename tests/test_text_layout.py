#!/usr/bin/env python3
"""R1d.text_safe_plan (SPEC 1.2): text_layout.place_text_safe and numeral_anchor against occupancy.predicted_layers.

Negative controls (each must fail when the R1d functions are disabled):
  test_r1d_caption_over_numeral_moved     the demo_v10 28.2 s case: a caption across the S-scene numeral is moved clear of it
  test_r1d_pip_ink_moved                  ink inside the H-scene PiP br rect moves out of the dilated PiP
  test_r1d_every_slot_blocked_input_error every slot blocked -> InputError naming the overlay (exit 2)
  test_r1d_numeral_anchor_avoids_text     the numeral leaves the default anchor when planned text covers it; no free band -> InputError
Positive control:
  test_r1d_clean_overlay_kept             a clear overlay is kept as is, the input is never mutated
"""

from __future__ import annotations

import copy
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "tests"))
import _harness  # noqa: E402

import gate_api as ga  # noqa: E402
import occupancy as oc  # noqa: E402
import text_layout as tl  # noqa: E402

NUMERAL_BOX = tl.numeral_box(*tl.NUMERAL_DEFAULT)


def _layers(scene: dict) -> dict:
    return oc.predicted_layers(scene, NUMERAL_BOX if scene["mode"] == "S" else None)


def _ov(name: str, cx: float, cy: float, w: int, h: int, at: float = 0.5, dur: float = 2.0) -> dict:
    return {"src": f"/plates/{name}.mov", "at": at, "dur": dur, "cx": cx, "cy": cy, "orig_w": w, "orig_h": h, "scale": 1.0}


def _overlaps(a, b) -> bool:
    return min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])


def _raises(exc: type[BaseException], fn, *a, **k) -> BaseException | None:
    try:
        fn(*a, **k)
    except exc as e:  # noqa: BLE001 - the expected exception is the result
        return e
    return None


def test_r1d_caption_over_numeral_moved() -> None:
    scene = {"id": "S12", "start": 28.0, "end": 31.0, "mode": "S"}
    ov = _ov("kt_caption", 540, 520, 900, 220, at=28.2)
    assert _overlaps(tl.overlay_frame_box(ov), NUMERAL_BOX), "control setup: the caption must start on the numeral"
    new, rows = tl.place_text_safe([ov], [scene], _layers)
    box = tl.overlay_frame_box(new[0])
    layers = _layers(scene)
    assert rows and rows[0]["id"] == "kt_caption.mov" and "NUMERAL" in rows[0]["layer"], rows
    assert not _overlaps(box, layers["NUMERAL"]) and not _overlaps(box, layers["FACE"]), (box, layers)
    assert tl._inside(box, oc.SAFE_ZONE), box
    assert tl.numeral_anchor(scene, [box]) == tl.NUMERAL_DEFAULT
    print(f"[PASS] R1d: caption across the numeral moved {rows[0]['moved_from']} -> {rows[0]['moved_to']}, numeral keeps its anchor")


def test_r1d_pip_ink_moved() -> None:
    scene = {"id": "H01", "start": 0.0, "end": 3.0, "mode": "H", "pip": "br"}
    ov = _ov("kt_hook", 700, 1600, 500, 160)
    new, rows = tl.place_text_safe([ov], [scene], _layers, ink_boxes={"kt_hook.mov": (0, 0, 500, 160)})
    box = tl.overlay_frame_box(new[0])
    assert rows and rows[0]["layer"] == ["PIP"], rows
    assert not _overlaps(box, _layers(scene)["PIP"]) and tl._inside(box, oc.SAFE_ZONE), box
    print(f"[PASS] R1d: ink in the PiP moved to {box}")


def test_r1d_every_slot_blocked_input_error() -> None:
    import numpy as np

    scene = {"id": "A1x", "start": 0.0, "end": 3.0, "mode": "A1"}
    wall = np.ones((960, 540), bool)
    err = _raises(ga.InputError, tl.place_text_safe, [_ov("kt_blocked", 540, 400, 600, 150)], [scene], lambda sc: {"FACE": wall})
    assert err is not None and "kt_blocked.mov" in str(err), f"no legal slot must raise InputError naming the overlay, got {err!r}"
    huge = _ov("kt_huge", 540, 960, 1000, 1700)
    err = _raises(ga.InputError, tl.place_text_safe, [huge], [scene], _layers)
    assert err is not None and "kt_huge.mov" in str(err), err
    print("[PASS] R1d: every slot blocked -> InputError (exit 2) naming the overlay")


def test_r1d_numeral_anchor_avoids_text() -> None:
    scene = {"id": "S2", "start": 0.0, "end": 3.0, "mode": "S"}
    text = (300, 400, 780, 600)
    cx, cy, size = tl.numeral_anchor(scene, [text])
    nb = tl.numeral_box(cx, cy, size)
    assert (cx, cy, size) != tl.NUMERAL_DEFAULT and not _overlaps(tl._grow(nb, tl.NUMERAL_MARGIN_PX), text), (cx, cy, size)
    assert tl._inside(nb, oc.SAFE_ZONE), nb
    err = _raises(ga.InputError, tl.numeral_anchor, scene, [(0, 0, 1080, 1920)])
    assert err is not None, "a fully covered frame must raise InputError"
    print(f"[PASS] R1d: numeral anchor {cx, cy, size} avoids planned text; no free band -> InputError")


def test_r1d_clean_overlay_kept() -> None:
    scenes = [{"id": "H01", "start": 0.0, "end": 3.0, "mode": "H", "pip": "br"}, {"id": "P02", "start": 3.0, "end": 6.0, "mode": "P"}]
    ovs = [_ov("kt_top", 540, 400, 800, 200, at=0.5, dur=2.0), _ov("kt_p", 540, 420, 800, 200, at=3.5, dur=2.0)]
    before = copy.deepcopy(ovs)
    new, rows = tl.place_text_safe(ovs, scenes, _layers)
    assert rows == [] and new == before and ovs == before and new[0] is not ovs[0], (rows, new)
    print("[PASS] R1d: clear overlays kept unchanged, input not mutated")


if __name__ == "__main__":
    raise SystemExit(_harness.main(globals()))
