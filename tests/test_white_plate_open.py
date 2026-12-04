#!/usr/bin/env python3
"""The full-canvas white plates (kt19 / kt21) open under the R4b mean-luma cap.

Real defect (Track A demo, 18.43 s): kt21 is an opaque 1080x1920 plate whose canvas was `#FFFFFF`. Before the first card / text is drawn the
frame IS the bare canvas, so frames 0..3 of the plate measured 255, 253, 240, 227 (mean luma) and the master gate rejected the cut
(R4b: 245.6 > 220 for 3 frames; the held-run exemption needs >= 1 s). Fix at the source: the canvas is `web_plate_builder.PAPER_CSS`, the
same paper level as the director's white-card segment (`flash_presets.WHITE_CARD_BASE_LEVEL`).

  test_open_frames_stay_under_the_cap            kt19 and kt21, frames 0..8 rendered in Chrome: every frame mean <= flash_presets.PEAK_MEAN_LUMA_MAX
  test_bare_white_canvas_is_caught               negative control: with the canvas put back to #FFFFFF frame 0 measures 255 and the test's measure flags it
  test_no_full_canvas_plate_declares_pure_white  static: no `.ktNN-root` block of web_plate_builder paints a #FFF / #FFFFFF canvas
"""

from __future__ import annotations

import re
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "tests"))
import _harness  # noqa: E402

import flash_presets as fp  # noqa: E402
import web_plate_builder as wpb  # noqa: E402

TEMPLATES = ("kt19_white_card_behind_orange_title", "kt21_white_dual_card_ribbon_swap")
FRAMES = tuple(range(9))
CAP = fp.PEAK_MEAN_LUMA_MAX


def _frame_means(tpl: str, td: str, frames=FRAMES) -> list[float]:
    """Mean luma (the gate's BT.601 units) of each plate frame composited over the director's white-card segment level."""
    out = []
    for fr in frames:
        job = {"template": tpl, "props": {}, "out": f"{td}/{tpl}_{fr}.png", "mode": "still", "fps": 60, "total_frames": 185,
               "frame_idx": fr, "width": 1080, "height": 1920}
        wpb.render_web_plates_batch([job], concurrency=1, strip_meta=False, quiet=True)
        im = np.asarray(Image.open(job["out"]).convert("RGBA")).astype(np.float32)
        a = im[..., 3:4] / 255.0
        comp = im[..., :3] * a + fp.WHITE_CARD_BASE_LEVEL * (1.0 - a)
        out.append(float((0.299 * comp[..., 0] + 0.587 * comp[..., 1] + 0.114 * comp[..., 2]).mean()))
    return out


def test_open_frames_stay_under_the_cap() -> None:
    with tempfile.TemporaryDirectory() as td:
        for tpl in TEMPLATES:
            means = _frame_means(tpl, td)
            assert max(means) <= CAP, f"{tpl}: opening frames {[round(m, 1) for m in means]} pass the {CAP} cap"
            print(f"[PASS] R4b: {tpl[:4]} opening frames 0..8 peak at {max(means):.1f} <= {CAP}")


def test_bare_white_canvas_is_caught() -> None:
    saved = wpb.PAPER_CSS
    wpb.PAPER_CSS = "#FFFFFF"
    try:
        with tempfile.TemporaryDirectory() as td:
            first = _frame_means(TEMPLATES[1], td, frames=(0,))[0]
    finally:
        wpb.PAPER_CSS = saved
    assert first > CAP, f"the v10.0.1 pure-white canvas must measure above the cap, got {first:.1f}"
    print(f"[PASS] R4b control: a #FFFFFF canvas measures {first:.0f} > {CAP} (the demo defect)")


def test_no_full_canvas_plate_declares_pure_white() -> None:
    src = (SKILL_ROOT / "scripts" / "tools" / "web_plate_builder.py").read_text(encoding="utf-8")
    bad = []
    for m in re.finditer(r"\.(kt[0-9a-z_]+)-root \{\{(.*?)\}\}", src, re.S):
        if re.search(r"background:\s*(#F{3}\b|#F{6}\b|white\b)", m.group(2), re.I):
            bad.append(m.group(1))
    assert not bad, f"full-canvas plates with a pure white canvas (R4b): {bad}; use PAPER_CSS"
    assert "{PAPER_CSS}" in src and "flash_presets" in src
    print("[PASS] R4b: no ktNN-root canvas is pure white; kt19 / kt21 use PAPER_CSS from flash_presets")


if __name__ == "__main__":
    raise SystemExit(_harness.main(globals()))
