#!/usr/bin/env python3
"""occupancy layer definitions + sidecar, overlay_geometry <-> compose parity, the 16..232 compose limiter (G1)."""

from __future__ import annotations

import re
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _harness  # noqa: E402

import fast_studio_compositor as fsc  # noqa: E402
import look_s_render as lsr  # noqa: E402
import occupancy as occ  # noqa: E402
from gate_api import InputError  # noqa: E402


def test_mode_layers_cover_renderers() -> None:
    assert set(lsr.RENDERERS) | {"popout"} == set(occ.MODE_LAYERS), (sorted(lsr.RENDERERS), sorted(occ.MODE_LAYERS))
    for kind, v in occ.MODE_LAYERS.items():
        assert set(v["exact"]) <= set(occ.EXACT_LAYERS) and "UNSAFE" in v["exact"], kind
        assert set(v["detectors"]) <= set(occ.LAYERS), kind
    assert lsr.PIP_RECTS is occ.PIP_RECTS and lsr.SAFE_ZONE == occ.SAFE_ZONE and lsr.INK_ALPHA_MIN == occ.INK_ALPHA_MIN
    print("[PASS] occupancy: MODE_LAYERS covers every look_s_render mode + pop-out; look_s_render uses the shared definitions")


def test_predicted_layers() -> None:
    lay = occ.predicted_layers({"id": "x", "mode": "H", "pip": "br"})
    assert lay["PIP"] == (676, 1422, 1036, 1860) and lay["UNSAFE"] == occ.SAFE_ZONE, lay
    lay_s = occ.predicted_layers({"id": "s", "mode": "S"}, numeral_box=(400, 380, 680, 660))
    assert lay_s["NUMERAL"] == (384, 364, 696, 676) and "PIP" not in lay_s, lay_s
    lay_p = occ.predicted_layers({"id": "p", "mode": "P", "product_box": [100, 200, 300, 400]})
    assert lay_p["CARD"] == occ.CARD_RECTS["light"] and lay_p["PRODUCT"] == (76, 176, 324, 424) and "FACE" in lay_p, lay_p
    try:
        occ.predicted_layers({"id": "z", "mode": "Z"})
    except InputError:
        pass_ok = True
    else:
        pass_ok = False
    assert pass_ok, "unknown mode must raise InputError"
    print("[PASS] occupancy.predicted_layers: PiP +24, numeral +16, card, declared product +24, unknown mode -> InputError")


def test_exact_bitfield() -> None:
    bf = occ.exact_bitfield({"id": "x", "mode": "H", "pip": "br"})
    L = occ.LAYERS
    assert bf.shape == (960, 540)
    assert bf[1446 // 2 + 5, 700 // 2 + 5] & L["PIP"] and bf[(1422 - 2) // 2, 800 // 2] & L["PIP"] == 0
    assert bf[(1422) // 2, 800 // 2] & L["PIP"]
    assert bf[60, 270] & L["UNSAFE"] and not bf[70, 270] & L["UNSAFE"] and bf[480, 10] & L["UNSAFE"]
    glyph = np.zeros((1920, 1080), bool)
    glyph[500:540, 520:560] = True
    bs = occ.exact_bitfield({"id": "s", "mode": "S"}, glyph)
    assert bs[(500 - 16) // 2, 540 // 2] & L["NUMERAL"] and not bs[(500 - 20) // 2, 540 // 2] & L["NUMERAL"]
    card = occ.exact_bitfield({"id": "a", "mode": "A1"})
    assert card[800 // 2, 500 // 2] & L["CARD"] and not card[1200 // 2, 540 // 2] & L["CARD"]
    print("[PASS] occupancy.exact_bitfield: PiP + 24 px, SAFE_ZONE complement, numeral glyph + 16 px, card edge band (half-res max-pool)")


def test_sidecar_roundtrip_and_stale() -> None:
    d = Path(tempfile.mkdtemp(prefix="pfd_occ_"))
    seg = d / "S01_abc.mp4"
    side = occ.sidecar_path(seg)
    bf = occ.exact_bitfield({"id": "x", "mode": "H"})
    bd = np.full((1920, 1080, 3), 7, np.uint8)
    occ.write_sidecar(side, bf, bd, None, {"segment_hash": "abc"})
    doc = occ.read_sidecar(side, "abc")
    assert np.array_equal(doc["exact"], bf) and doc["backdrop_numeral"] is None and doc["meta"]["gate_version"] == occ.GATE_VERSION
    for bad in ("other",):
        try:
            occ.read_sidecar(side, bad)
        except InputError:
            continue
        raise AssertionError("a sidecar of another segment hash must be refused")
    with _harness.patched("scripts/tools/occupancy.py::GATE_VERSION", occ.GATE_VERSION + 1):
        try:
            occ.read_sidecar(side)
        except InputError:
            pass_ok = True
        else:
            pass_ok = False
    assert pass_ok, "a stale GATE_VERSION sidecar must be refused"
    try:
        occ.read_sidecar(d / "missing.occ.npz")
    except InputError:
        print("[PASS] occupancy sidecar: round trip; other segment hash, stale GATE_VERSION and a missing sidecar -> InputError")
        return
    raise AssertionError("missing sidecar must raise")


def _compose_cmd(ovs: list[dict], grain: int = 0) -> list[str]:
    seen: list[list[str]] = []

    class _Done(Exception):
        pass

    def fake_run(cmd, *a, **k):
        seen.append(list(cmd))
        raise _Done()
    d = Path(tempfile.mkdtemp(prefix="pfd_cmp_"))
    wav = d / "a.wav"
    wav.write_bytes(b"RIFF")
    with _harness.patched("scripts/tools/fast_studio_compositor.py::subprocess", type("S", (), {"run": staticmethod(fake_run),
                                                                                                 "TimeoutExpired": TimeoutError})):
        try:
            fsc.compose_master_mp4_via_ffmpeg([d / "seg.mp4"], wav, ovs, [], d / "o.mp4", gear=fsc.RenderGear.master(),
                                              grain_c0s=grain)
        except _Done:
            pass_ok = True
        else:
            pass_ok = False
    assert pass_ok and seen
    return seen[0]


def test_overlay_geometry_matches_compose() -> None:
    d = Path(tempfile.mkdtemp(prefix="pfd_geo_"))
    src = d / "p.mov"
    src.write_bytes(b"x")
    ovs = [{"src": str(src), "at": 0.25, "dur": 1.0, "cx": 540, "cy": 700, "orig_w": 800, "orig_h": 401, "scale": 0.9},
           {"src": str(src), "at": 1.1, "dur": 0.6, "cx": 500.5, "cy": 1300, "orig_w": 800, "orig_h": 400, "opacity": 70}]
    cmd = _compose_cmd(ovs)
    fc = cmd[cmd.index("-filter_complex") + 1]
    for i, ov in enumerate(ovs):
        g = fsc.overlay_geometry(ov, fsc.RenderGear.master())
        assert f"scale={g['w']}:{g['h']}:flags=bicubic" in fc, (g, fc)
        assert f"overlay=x={g['x']}:y={g['y']}" in fc, (g, fc)
        assert f"between(t,{g['at']:.4f},{g['end']:.4f})" in fc
    g2 = fsc.overlay_geometry(ovs[1], fsc.RenderGear.master())
    assert abs(g2["opacity"] - 0.70) < 1e-9 and "colorchannelmixer=aa=0.7000" in fc and g2["alpha_mul"] == 1.0
    print("[PASS] overlay_geometry: x / y / w / h / window / opacity are exactly the ones compose writes into the filter graph")


def test_compose_limiter_16_232() -> None:
    for grain in (0, 12):
        fc = _compose_cmd([], grain)
        graph = fc[fc.index("-filter_complex") + 1]
        assert re.search(r"limiter=min=20:max=228:planes=1", graph), graph
    assert fsc.COMPOSE_LUMA_LIMIT == (20, 228)
    print("[PASS] compose: the Y limiter 20..228 runs with and without grain (R11a headroom)")


def test_clean_wall_v5_port() -> None:
    img = np.full((400, 300, 3), 45, np.uint8)
    img[200:214, 150:167] = 17
    alpha = np.zeros((400, 300), np.uint8)
    out, n = fsc.despeckle_src(img, alpha)
    assert n > 0 and int(out[207, 158, 0]) >= 40 and int(img[207, 158, 0]) == 17
    person = alpha.copy()
    person[150:260, 100:220] = 255
    same, n2 = fsc.despeckle_src(img, person)
    assert n2 == 0 and same is img
    assert fsc.clean_wall_v5(img, alpha).shape == img.shape
    print("[PASS] clean_wall_v5 / despeckle_src port: a 17x14 dark dot is filled, a dot under the person is kept, input not mutated")


# ----------------------------------------------------------------------------- scene modes: one table (breach 19)
PLAN_ONLY_MODES = {"A0", "D"}      # text_layout.SCENE_MODES entries the renderer does not draw (plan-time names)


def _full_row(**over) -> dict:
    row = dict(occ.SCENE_MODE_TABLE["H"])
    row.update(over)
    return row


def test_scene_modes_single_table() -> None:
    """Every mode-specific table in the gate and the renderer derives from occupancy.SCENE_MODE_TABLE; the planner's mode lists
    (text_layout, typography_composer) equal it. A new mode that is added in one place only fails here."""
    import text_layout as tl
    import typography_composer as tc
    tab = set(occ.SCENE_MODE_TABLE)
    assert set(lsr.RENDERERS) == tab and set(lsr.CAM_DEFAULTS) == tab | {"popout"} and set(occ.MODE_LAYERS) == tab | {"popout"}
    assert lsr.BROLL_MODES == set(occ.BROLL_MODES) == {m for m, r in occ.SCENE_MODE_TABLE.items() if r["broll"]}
    assert lsr.ALPHA_MODES == set(occ.ALPHA_MODES)
    assert set(tl.SCENE_MODES) - PLAN_ONLY_MODES == tab, (sorted(tl.SCENE_MODES), sorted(tab))
    assert set(tc.PIP_SCENE_MODES) == set(occ.PIP_MODES) and set(tc.FACE_SCENE_MODES) == set(occ.FACE_MODES), "typography modes drifted"
    for m, row in occ.SCENE_MODE_TABLE.items():
        assert lsr.RENDERERS[m] == row["renderer"] and tuple(lsr.CAM_DEFAULTS[m]) == tuple(row["cam"]), m
    print(f"[PASS] scene modes: {len(tab)} modes (+ pop-out) come from one table; renderer, gate, text_layout and typography agree")


def test_every_mode_has_layers_and_gate_coverage() -> None:
    """R1a (exact layers), R5b (B-roll scan) and R4a (hook mask) coverage follows the table for every mode."""
    import render_checks as rc
    for m, row in occ.SCENE_MODE_TABLE.items():
        sc = {"id": "x", "mode": m, "pip": "br", "t0": 0.0}
        bf, lay = occ.exact_bitfield(sc), occ.predicted_layers(sc)
        assert (occ.pip_rect(sc) is not None) == row["pip"] == bool(bf.max() & occ.LAYERS["PIP"]) == ("PIP" in lay), m
        assert (occ.card_rect(sc) is not None) == bool(row["card"]) == ("CARD" in lay), m
        assert "UNSAFE" in lay and set(occ.MODE_LAYERS[m]["exact"]) == set(row["exact"]), m
        rects, _ = rc.hook_mask_rects(type("C", (), {"scene_rows": [sc]})())
        assert bool(rects) == row["pip"], (m, rects)               # R4a masks exactly the PiP modes
        assert (m in occ.BROLL_MODES) == row["broll"] and (not row["broll"] or "PRODUCT" in row["detectors"]), m
    print("[PASS] every mode: pip_rect / card_rect / predicted_layers / exact bits / R4a mask / R5b flag follow the table")


def test_new_mode_without_coverage_fails() -> None:
    """Negative control (breach 19): a mode added to the table with a PiP flag but no PIP layer, one without detectors and one
    missing a field are refused at import / by _validate_mode_table; a complete H2 is accepted and shows up in every derived set."""
    tab = occ.SCENE_MODE_TABLE
    for bad, why in ((_full_row(exact=["UNSAFE"]), "pip without PIP layer"), (_full_row(detectors=[]), "no detectors"),
                     ({k: v for k, v in _full_row().items() if k != "cam"}, "missing field"),
                     (_full_row(broll=True, detectors=["FACE"]), "broll without PRODUCT")):
        with _harness.patched((occ, "SCENE_MODE_TABLE"), {**tab, "H2": bad}):
            try:
                occ._validate_mode_table()
            except InputError:
                continue
        raise AssertionError(f"a mode with {why} must be refused")
    with _harness.patched((occ, "SCENE_MODE_TABLE"), {**tab, "H2": _full_row()}):
        occ._validate_mode_table()
    print("[PASS] a new mode without PIP / detector / cam / PRODUCT coverage is refused; a complete one is accepted")


if __name__ == "__main__":
    raise SystemExit(_harness.main(globals()))
