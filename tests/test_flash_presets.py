#!/usr/bin/env python3
"""R4b.flash_master, the producer side: every flash transition of the catalog peaks at a frame mean luma <= 215 (5 under the gate's
FLASH_LUMA_CAP), so a master made with them has no short run above the cap.

The Track A demo (podcast_amber_orbit) was REJECTED by R4b at 18.38 s and 21.40 s: the `white_flash_2f` exit painted 2 pure-white
frames (mean 246) and the white-card scenes (kt19 / kt21) began and ended on a bare white frame. Here the transition curves are
rendered on synthetic frames and the curve of a whole shot sequence goes through render_checks.flash_events, the gate's own R4b
measurement.

  test_every_flash_preset_peaks_under_the_cap        every preset of flash_presets.FLASH_PRESETS, at 60 and 30 fps, on dark to bright shots
  test_catalog_flash_atoms_peak_under_the_cap        every flash atom of presets/atomic_motion_library.json (caps_v791 opacity)
  test_every_planner_flash_exit_has_a_preset         every flash / leak exit_transition the planner can emit is a capped preset
  test_demo_sequence_has_no_short_bright_run         dark shot -> flash -> white card -> dark: no R4b run; the v10.0.0 curve has them
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path

import numpy as np

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "tests"))
import _harness  # noqa: E402

import flash_presets as fp  # noqa: E402
import motion_gate as mg  # noqa: E402
import render_checks as rc  # noqa: E402

CAP = 215.0
W, H = 136, 240


def _shot(level: float, seed: int = 0) -> np.ndarray:
    """A shot frame of mean luma `level` with texture (a dark / bright mix, not a flat fill)."""
    rng = np.random.default_rng(seed)
    f = np.clip(rng.normal(level, 25.0, (H, W, 1)), 0, 255)
    f = np.repeat(f, 3, axis=2)
    return np.clip(f + (level - fp.mean_luma(f.astype(np.uint8))), 0, 255).astype(np.uint8)


def _card_frame(dark_share: float = 0.12) -> np.ndarray:
    """The white-card scene: the paper base with `dark_share` of its pixels covered by dark ink / cards."""
    f = np.full((H, W, 3), fp.WHITE_CARD_BASE_LEVEL, np.uint8)
    f[np.random.default_rng(3).random((H, W)) < dark_share] = 27
    return f


def _leak_frames(td: Path) -> list[np.ndarray]:
    import cv2
    import fast_studio_compositor as fsc
    clip = fsc.generate_warm_amber_light_leak_mp4(td / "leak.mp4", duration_s=fp.FLASH_PRESETS["warm_amber_light_leak"]["dur_s"],
                                                   fps=60, width=W, height=H)
    cap, out = cv2.VideoCapture(str(clip)), []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        out.append(f)
    cap.release()
    return out


def _screen_peak(base: np.ndarray, leak: list[np.ndarray], opacity: float, dur_s: float) -> float:
    """Peak frame mean luma of `base` under the leak clip screen-blended at `opacity` with compose's fade in / out
    (fast_studio_compositor: fade_in 0.04 s, fade_out 0.52 * dur)."""
    fo = dur_s * 0.52
    peak = 0.0
    b = base.astype(np.float32)
    for i, frame in enumerate(leak):
        t = i / 60.0
        k = min(1.0, t / 0.04) * (max(0.0, 1.0 - (t - (dur_s - fo)) / fo) if t > dur_s - fo else 1.0)
        out = b + opacity * (frame.astype(np.float32) * k * (255.0 - b) / 255.0)
        peak = max(peak, fp.mean_luma(np.clip(out, 0, 255).astype(np.uint8)))
    return peak


def test_every_flash_preset_peaks_under_the_cap() -> None:
    assert fp.PEAK_MEAN_LUMA_MAX == CAP and CAP < mg.FLASH_LUMA_CAP, "the producer cap sits under the gate cap"
    assert set(fp.FLASH_PRESETS) >= {"white_flash_2f", "warm_amber_light_leak"}, fp.FLASH_PRESETS
    worst = {}
    with tempfile.TemporaryDirectory() as td:
        leak = _leak_frames(Path(td))
        for name, spec in fp.FLASH_PRESETS.items():
            if spec["kind"] == "white_pulse":
                for fps in (60, 30):
                    curve = fp.flash_alpha_curve(name, fps)
                    assert len(curve) == fp.flash_frame_count(name, fps) >= 1 and max(curve) > 0.3, (name, fps, curve)
                    for level in (0, 20, 33, 80, 120, 180, 214):
                        base = _shot(level)
                        for a in curve:
                            peak = fp.mean_luma(fp.apply_white_flash(base, a))
                            worst[name] = max(worst.get(name, 0.0), peak)
                            assert peak <= CAP, (name, fps, level, a, peak)
                    # still a flash: on a typical dark shot the pulse lifts the mean by >= 100 luma
                    assert fp.mean_luma(fp.apply_white_flash(_shot(33), max(curve))) - 33 >= 100, (name, curve)
            elif spec["kind"] == "screen_leak":
                for label, base in (("white card", _card_frame()), ("dark shot", _shot(33)), ("mid shot", _shot(120))):
                    peak = _screen_peak(base, leak, spec["opacity"], spec["dur_s"])
                    worst[name] = max(worst.get(name, 0.0), peak)
                    assert peak <= CAP, (name, label, peak)
                    assert _screen_peak(base, leak, 0.92, spec["dur_s"]) > _screen_peak(base, leak, spec["opacity"], spec["dur_s"]), name
            else:
                raise AssertionError(f"{name}: flash kind {spec['kind']!r} has no peak analysis in this test")
    assert fp.mean_luma(fp.white_card_frame(W, H)) <= CAP, "a bare white-card frame must stay under the cap"
    print(f"[PASS] R4b producer: every flash preset peaks <= {CAP:.0f} " + ", ".join(f"{k} {v:.1f}" for k, v in sorted(worst.items())))


def test_catalog_flash_atoms_peak_under_the_cap() -> None:
    atoms = json.loads((SKILL_ROOT / "presets" / "atomic_motion_library.json").read_text(encoding="utf-8"))["atomics"]
    flashes = {k: v for k, v in atoms.items() if v.get("category") == "transition" and "flash" in k and "caps_v791" in v}
    assert "white_flash_0p25s" in flashes, sorted(atoms)
    for k, v in flashes.items():
        pct = v["caps_v791"]["max_white_opacity_pct"]
        for base in (0, 33, 80, 120):
            peak = mg.flash_peak_luma(pct / 100.0, base_luma=base)
            assert peak <= CAP, (k, base, peak)
    print(f"[PASS] R4b producer: catalog flash atoms {sorted(flashes)} peak <= {CAP:.0f} up to a shot mean luma of 120")


def test_every_planner_flash_exit_has_a_preset() -> None:
    src = (SKILL_ROOT / "scripts" / "dviet_state_machine_planner.py").read_text(encoding="utf-8")
    exits = set(re.findall(r'"exit_transition":\s*"([A-Za-z0-9_]+)"', src))
    flashy = {e for e in exits if "flash" in e or "leak" in e}
    assert flashy >= {"white_flash_2f", "warm_amber_light_leak"}, exits
    assert flashy <= set(fp.FLASH_PRESETS), f"flash exits without a capped preset: {sorted(flashy - set(fp.FLASH_PRESETS))}"
    director = (SKILL_ROOT / "scripts" / "tools" / "auto_dviet_director.py").read_text(encoding="utf-8")
    assert "flash_presets" in director and "np.full((1920, 1080, 3), 255" not in director, "the director paints a bare white frame"
    print(f"[PASS] R4b producer: planner exits {sorted(flashy)} are capped presets; the director paints no 255-white frame")


def _series(blocks: list[tuple[float, int]]) -> np.ndarray:
    return np.array([m for m, n in blocks for _ in range(n)], dtype=np.float64)


def _runs(series: np.ndarray) -> list[tuple[int, int]]:
    return rc.flash_events(series, 60)["short_bright_runs"]


def test_demo_sequence_has_no_short_bright_run() -> None:
    """The demo's frame means (dark A-roll 33 -> 2 flash frames -> white card -> dark), measured by the gate's own R4b analysis.
    Negative control: the v10.0.0 curve (pure-white flash 246, bare white-card frames 246, plateau 209) has 2 short bright runs."""
    old = _series([(33, 60), (246, 2), (246, 4), (209, 170), (246, 6), (28, 60)])
    assert len(_runs(old)) == 2, _runs(old)
    curve = fp.flash_alpha_curve("white_flash_2f", 60)
    shot = _shot(33)
    flash = [fp.mean_luma(fp.apply_white_flash(shot, a)) for a in curve]
    card = fp.mean_luma(_card_frame())
    blank = fp.mean_luma(fp.white_card_frame(W, H))
    new = _series([(33, 60)] + [(m, 1) for m in flash] + [(blank, 4), (card, 170), (blank, 6), (28, 60)])
    assert _runs(new) == [] and rc.flash_events(new, 60)["max_frame_mean"] <= CAP, (_runs(new), flash, blank, card)
    assert rc.flash_events(new, 60)["max_flashes_per_s"] <= mg.MAX_FLASHES_PER_S
    print(f"[PASS] R4b: flash {[round(m) for m in flash]} -> white card {blank:.0f} / {card:.0f} -> dark has no short bright run; "
          "the v10.0.0 curve has 2")


def test_no_screen_leak_next_to_a_white_card() -> None:
    """Real defect (demo, 18.43 s): the amber leak screened onto the white card (base ~198) lifted the frame mean to ~245.6 (R4b).
    A leak is legal only over dark footage. Negative control: the same dark->white-card cut WITHOUT the guard would place a leak;
    the director must route every leak through leak_allowed."""
    dark = {"state": "PO02_CONCENTRIC_ORBIT_RADAR"}
    for white in fp.WHITE_CARD_STATES:
        card = {"state": white}
        assert fp.leak_allowed([dark, card], 0) is False, "leak into a white card must be refused"
        assert fp.leak_allowed([card, dark], 0) is False, "leak out of a white card must be refused"
    assert fp.leak_allowed([dark, dark], 0) is True and fp.leak_allowed([dark], 0) is True
    src = (SKILL_ROOT / "scripts" / "tools" / "auto_dviet_director.py").read_text(encoding="utf-8")
    assert "_flash.leak_allowed(shots, i_sh)" in src, "the director must guard the leak with leak_allowed"
    assert "_flash.WHITE_CARD_STATES" in src, "the director must use the shared white-card state list"
    print("[PASS] R4b: no light leak is placed at a cut next to a white card (leak_allowed) and the director calls it")


if __name__ == "__main__":
    raise SystemExit(_harness.main(globals()))
