#!/usr/bin/env python3
"""kt22 (Dark Glass Highlight Box) fits its copy: the plate grows to the glass card, a long title wraps on measured width.

The Track A demo (podcast_amber_orbit, beat po_08) put a 4-line copy into the catalog's 1080x560 plate: the title 'BƯỚC THỨ 2 DỰA'
sat at y -38..53 of the plate (its first line cut by the plate's top edge) and the last body line ended at y 588. Fix: the plate height
is a minimum (web_plate_builder.KT_FIT_HEIGHT_TEMPLATES) and `fit_kt_plate_heights` grows it to the glass card
(`.kt-fit-box` in the engine's content-box probe) + KT_PLATE_MARGIN_PX; a title wider than the card wraps (ws_fit_lines).

  test_kt22_demo_copy_fits_the_glass_box        the demo's exact copy: card and text ink inside the plate with margin at 3 frames
  test_kt22_fit_off_cuts_the_plate_edge         negative control: without the fit the card is cut at the plate edges (the demo defect)
  test_kt22_long_title_wraps_and_stays_inside   a title wider than the card wraps on measured width, >= 64 px, ink inside the card
  test_kt22_short_copy_keeps_the_default_plate  a short copy does not grow the plate (no gratuitous height)
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "tests"))
import _harness  # noqa: E402

import web_plate_builder as wpb  # noqa: E402

TPL = "kt22_dark_glass_highlight_box"
DEMO = {  # director_plan_v81_podcast.json, typography_schedule beat po_08 (hero_text / body_text, verbatim)
    "hero_text": "BƯỚC THỨ 2 DỰA",
    "body_text": "nhất Bước 1 bọn mình luôn khóa chặt kết cố của sản phẩm và logo để AI không làm biến dạng Bước thứ 2 dựa ảnh sáng",
    "wipe_start_frame": 12, "wipe_end_frame": 34, "body_at_s": 0.28, "body_word_step_s": 0.085, "exit_dur_s": 0.14,
}
LONG_TITLE = dict(DEMO, hero_text="BƯỚC THỨ 2 DỰA TRÊN ÁNH SÁNG TỰ NHIÊN CỦA SẢN PHẨM", body_text="khóa chặt kết cấu")
FRAMES = (60, 200, 300)        # of the demo's 325-frame clip: entrance settling, body revealed, hold
CARD_ALPHA = 200               # the glass card is ~0.87-0.9 opaque, its shadow stays under 160
EDGE_ALPHA = 60                # as tests/test_text_legibility_v79.EDGE_ALPHA
MARGIN_PX = 24


def _render(props: dict, td: str, name: str, frame: int, height: int = 560) -> tuple[np.ndarray, dict]:
    job = {"template": TPL, "props": props, "out": f"{td}/{name}_{frame}.png", "mode": "still", "fps": 60, "total_frames": 325,
           "frame_idx": frame, "width": 1080, "height": height}
    res = wpb.render_web_plates_batch([job], concurrency=1, strip_meta=False, quiet=True)[0]
    return np.asarray(Image.open(job["out"]).convert("RGBA")), res


def _bbox(mask: np.ndarray) -> tuple[int, int, int, int]:
    ys, xs = np.nonzero(mask)
    assert xs.size, "empty mask"
    return int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())


def _inside(inner: tuple, outer: tuple, margin: int) -> bool:
    return inner[0] >= outer[0] + margin and inner[1] >= outer[1] + margin and inner[2] <= outer[2] - margin and inner[3] <= outer[3] - margin


def _measure(img: np.ndarray) -> tuple[tuple, tuple, dict]:
    """(plate box, glass card box, text ink box) of a kt22 still; text ink = bright opaque pixels on the card."""
    h, w = img.shape[:2]
    alpha = img[:, :, 3]
    card = _bbox(alpha >= CARD_ALPHA)
    bright = (alpha >= CARD_ALPHA) & (img[:, :, :3].max(axis=2) >= 150)
    edge = {"top": int((alpha[0] > EDGE_ALPHA).sum()), "bottom": int((alpha[-1] > EDGE_ALPHA).sum()),
            "left": int((alpha[:, 0] > EDGE_ALPHA).sum()), "right": int((alpha[:, -1] > EDGE_ALPHA).sum())}
    return (0, 0, w - 1, h - 1), card, {"ink": _bbox(bright), "edge": edge}


def test_kt22_demo_copy_fits_the_glass_box() -> None:
    with tempfile.TemporaryDirectory() as td:
        heights = []
        for f in FRAMES:
            img, res = _render(DEMO, td, "demo", f)
            plate, card, m = _measure(img)
            heights.append(int(res["plate_height"]))
            assert img.shape[0] == res["plate_height"] and res["plate_height"] > 560, ("the plate must grow for 4 lines", res["plate_height"])
            assert not any(m["edge"].values()), ("ink on the plate edge", f, m["edge"])
            assert _inside(card, plate, MARGIN_PX), ("glass card too close to the plate edge", f, card, plate)
            assert _inside(m["ink"], card, MARGIN_PX), ("text ink crosses the glass box", f, m["ink"], card)
            assert min(t["effPx"] for t in res["textSizes"]) >= wpb.MIN_OVERLAY_FONT_PX, "text under the 64 px floor"
        assert len(set(heights)) == 1, heights
    print(f"[PASS] kt22 demo copy (hero + 4 body lines): plate grown 560 -> {heights[0]} px, glass card and text ink inside with >= {MARGIN_PX} px "
          f"at frames {FRAMES}; no ink on the plate edge")


def test_kt22_fit_off_cuts_the_plate_edge() -> None:
    """Negative control: with the fit switched off the demo's copy overflows the fixed 560 px plate (the defect that was shipped)."""
    with _harness.patched("scripts/tools/web_plate_builder.py::KT_FIT_HEIGHT_TEMPLATES", frozenset()), tempfile.TemporaryDirectory() as td:
        img, res = _render(DEMO, td, "off", 300)
        plate, card, m = _measure(img)
    assert res["plate_height"] == 560, res["plate_height"]
    assert any(m["edge"].values()) or not _inside(m["ink"], plate, MARGIN_PX), ("the cut must be visible", m, card)
    print("[PASS] kt22 control: fit off -> the 560 px plate is overrun (ink on its edge / outside it), as in the demo")


def test_kt22_long_title_wraps_and_stays_inside() -> None:
    html = wpb.build_template_html(TPL, wpb.normalize_props_nfc(LONG_TITLE), width=1080, height=560)
    assert html.count("<br>") >= 2, "a title wider than the card must wrap (once per title span)"
    with tempfile.TemporaryDirectory() as td:
        img, res = _render(LONG_TITLE, td, "long", 300)
        plate, card, m = _measure(img)
    assert not any(m["edge"].values()), m["edge"]
    assert _inside(card, plate, MARGIN_PX) and _inside(m["ink"], card, MARGIN_PX), (card, m["ink"], plate)
    titles = [t for t in res["textSizes"] if t["label"] == ".kt22-title-base"]
    assert titles and min(t["effPx"] for t in res["textSizes"]) >= wpb.MIN_OVERLAY_FONT_PX, [t["effPx"] for t in res["textSizes"]]
    print(f"[PASS] kt22 long title wraps on measured width: plate {res['plate_height']} px, ink inside the card, every text >= "
          f"{wpb.MIN_OVERLAY_FONT_PX} px")


def test_kt22_short_copy_keeps_the_default_plate() -> None:
    short = {"hero_text": "Bước 1 · Khóa Kết Cấu Gốc", "body_text": "Luôn khóa chặt kết cấu sản phẩm và logo"}
    with tempfile.TemporaryDirectory() as td:
        img, res = _render(short, td, "short", 200)
        plate, card, m = _measure(img)
    assert res["plate_height"] == 560 and _inside(card, plate, 8) and _inside(m["ink"], card, MARGIN_PX), (res["plate_height"], card, m)
    print("[PASS] kt22 short copy keeps the 560 px catalog plate, card and ink inside")


if __name__ == "__main__":
    raise SystemExit(_harness.main(globals()))
