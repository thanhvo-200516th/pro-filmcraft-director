#!/usr/bin/env python3
"""render_checks negative / positive controls (G1): R1a, G0.fidelity, R2a, R1b, R1c, R5a, R5b, R9b, R10a, R10b, R10c.

Synthetic media only (tests/synth_media.py). Variants of the test_master_gate fixture are rendered in-process with
look_s_render.main (which runs master_gate) or tampered and re-signed, then the check under test is called in-process so the
harness can disable it (M1 can-fail). RVM is stood in by a synthetic alpha .npy + matte_report.json whose model file is a
dummy blob named by $PFD_RVM_MODEL (look_s_render only checks the report binds to that file; no inference runs here).
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _harness  # noqa: E402
import synth_media as sm  # noqa: E402
import test_master_gate as tmg  # noqa: E402

import look_s_render as lsr  # noqa: E402
import motion_gate as mg  # noqa: E402
import render_checks as rc  # noqa: E402
import render_manifest  # noqa: E402

W, H, FPS, DUR = tmg.W, tmg.H, tmg.FPS, tmg.DUR
_BASE: dict[str, Path] = {}


def base_dir() -> Path:
    if "d" not in _BASE:
        _BASE["d"] = Path(tempfile.mkdtemp(prefix="pfd_rc_"))
    return _BASE["d"]


def findings(work: Path, rule: str) -> list[dict]:
    rep = json.loads((work / "master_gate.json").read_text(encoding="utf-8"))
    return [f for f in rep["findings"] if f["rule"] == rule]


def plate(name: str, boxes, color=(235, 235, 235), w: int = 900, h: int = 300, soft: float = 1.2) -> Path:
    p = base_dir() / f"{name}.mov"
    if not p.is_file():
        sm.alpha_plate_mov(p, tmg.words_mask(boxes, w, h, soft), 1.0, w=w, h=h, color=color)
    return p


WORDS = [(40, 100, 300, 196), (340, 100, 620, 196), (660, 100, 860, 196)]


def ov(src: Path, at: float, cy: float, cx: float = 540, w: int = 900, h: int = 300, **kw) -> dict:
    return {"src": str(src), "at": at, "dur": 0.9, "cx": cx, "cy": cy, "orig_w": w, "orig_h": h, **kw}


@contextlib.contextmanager
def fake_rvm(d: Path, alpha_fn, n: int = int(DUR * 30)):
    """Synthetic RVM output: alpha.npy (uint8 n x 480 x 270 at 30 fps) + matte_report.json bound to a dummy $PFD_RVM_MODEL."""
    model = d / "rvm_dummy.onnx"
    model.write_bytes(b"synthetic stand-in for the RVM model (no inference in tests)")
    arr = np.stack([alpha_fn(i) for i in range(n)]).astype(np.uint8)
    np.save(d / "alpha.npy", arr)
    (d / "matte_report.json").write_text(json.dumps({"backend": "rvm", "model_path": str(model),
                                                     "model_sha256": render_manifest.sha256_file(model), "frames": n,
                                                     "h": 480, "w": 270, "downsample_ratio": 0.25}), encoding="utf-8")
    old = os.environ.get(lsr.RVM_ENV)
    os.environ[lsr.RVM_ENV] = str(model)
    try:
        yield ["--alpha-npy", str(d / "alpha.npy")]
    finally:
        if old is None:
            os.environ.pop(lsr.RVM_ENV, None)
        else:
            os.environ[lsr.RVM_ENV] = old


def head_alpha(blob: bool = False, jitter: float = 0.0, seed: int = 3):
    rng = np.random.default_rng(seed)

    def fn(i: int) -> np.ndarray:
        yy, xx = np.mgrid[0:480, 0:270].astype(np.float32)
        a = (((xx - 135) / 60) ** 2 + ((yy - 230) / 75) ** 2 < 1.0) | ((yy > 290) & (np.abs(xx - 135) < 95))
        if jitter:
            top = (230 - 75 + rng.uniform(-jitter, jitter, 270) / 4).astype(int)
            a &= yy >= top[None, :]
        if blob:
            a[300:310, 252:260] = True   # 32x40 px at full res, ~120 px right of the shoulder
        return (a * 255).astype(np.uint8)
    return fn


def run_variant(name: str, overlays=None, scenes=None, extra=(), gear: str = "--master"):
    return tmg.build_master(base_dir(), overlays=overlays, scenes=scenes, extra=list(extra), name=name, gear=gear)


def ctx_of(master: Path, work: Path):
    return tmg._ctx(master, work)


H_SCENES = None   # test_master_gate default (H 0-1.2 br, A2 1.2-2.4 bl)
# R1a / R1b negative controls keep their text where the plan put it: look_s_render's R1d placement (text_layout.place_text_safe /
# numeral_anchor) would otherwise move it. The rendered gate must catch it on its own; the flag is a recorded R1d waiver only.
R1D_WAIVED = ["--no-product-safe-text"]


# ============================================================================================ R1a
def test_r1a_clean_positive() -> None:
    m, w, doc = run_variant("good")
    assert doc["exit"] == 0, findings(w, "R1a.text_clear_exact")
    assert rc.check_text_clear_exact(ctx_of(m, w)) == []
    print("[PASS] R1a positive: plates inside the safe zone, off the PiP -> 0 px overlap")


def test_r1a_pip_one_pixel() -> None:
    dot = plate("dot", [(31, 31, 33, 33)], w=64, h=64, soft=0)
    m, w, doc = run_variant("pipdot", overlays=[ov(dot, 0.2, 1600, cx=800, w=64, h=64)], extra=R1D_WAIVED)
    f = rc.check_text_clear_exact(ctx_of(m, w))
    assert f and "PIP" in f[0].detail and doc["exit"] == 1, (f, doc["exit"])
    print(f"[PASS] R1a: 1 ink px inside PiP br -> REJECTED ({f[0].detail[:80]})")


def test_r1a_unsafe_y130() -> None:
    p = plate("tall", [(40, 0, 860, 96)], w=900, h=300)
    m, w, doc = run_variant("unsafe", overlays=[ov(p, 0.2, 130 + 150)], extra=R1D_WAIVED)   # ink top row at y 130
    f = rc.check_text_clear_exact(ctx_of(m, w))
    assert f and "UNSAFE" in f[0].detail and doc["exit"] == 1, f
    print("[PASS] R1a: an ink bbox reaching y=130 -> REJECTED (outside SAFE_ZONE)")


def test_r1a_numeral_collision() -> None:
    d = base_dir()
    sc = [{"id": "S01", "mode": "H", "start": 0.0, "end": 1.2, "pip": "br", "broll": "b1.mp4", "broll_ss": 0.0},
          {"id": "S02", "mode": "S", "start": 1.2, "end": DUR, "numeral": "2"}]
    p = plate("cap", WORDS)
    with fake_rvm(d, head_alpha()) as rvm:
        m, w, doc = run_variant("numeral", overlays=[ov(p, 1.3, 520)], scenes=sc, extra=[*rvm, *R1D_WAIVED])
    f = rc.check_text_clear_exact(ctx_of(m, w))
    assert f and "NUMERAL" in f[0].detail, f
    print(f"[PASS] R1a: a caption across the S numeral '2' at (540, 520) size 300 -> REJECTED ({f[0].detail[:90]})")


def test_r1d_render_places_text_and_numeral() -> None:
    """R1d call site: look_s_render (no waiver) anchors the S numeral clear of the caption planned across (540, 520) and keeps every
    overlay inside SAFE_ZONE, off the PiP; the emitted scenes / overlays are what the renderer draws."""
    import text_layout as tl
    d = base_dir()
    run_variant("good")   # A-roll / words / B-roll of base_dir()
    sc = [{"id": "S01", "mode": "H", "start": 0.0, "end": 1.2, "pip": "br", "broll": "b1.mp4", "broll_ss": 0.0},
          {"id": "S02", "mode": "S", "start": 1.2, "end": DUR, "numeral": "2"}]
    (d / "r1d_scenes.json").write_text(json.dumps({"look": "S", "duration": DUR, "scenes": sc}), encoding="utf-8")
    cap = plate("cap", WORDS)
    dot = plate("dot", [(31, 31, 33, 33)], w=64, h=64, soft=0)
    ovs = [ov(cap, 1.3, 520, id="CAP"), ov(dot, 0.2, 1600, cx=800, w=64, h=64, id="DOT")]
    (d / "r1d_overlays.json").write_text(json.dumps(ovs), encoding="utf-8")
    with fake_rvm(d, head_alpha()) as rvm:
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            code = lsr.main(["--scenes", str(d / "r1d_scenes.json"), "--words", str(d / "words.json"), "--aroll", str(d / "aroll.mp4"),
                             "--work", str(d / "work_r1d"), "--out", str(d / "r1d.mp4"), "--draft", "--dry-run", "--jobs", "1",
                             "--broll-dir", str(d / "broll"), "--overlays", str(d / "r1d_overlays.json"),
                             "--emit-overlays", str(d / "r1d_emit_ov.json"), "--emit-scenes", str(d / "r1d_emit_sc.json"), *rvm])
    doc = json.loads(buf.getvalue())
    assert code == 0, (code, doc.get("error"))
    placed = json.loads((d / "r1d_emit_ov.json").read_text(encoding="utf-8"))["overlays"]
    s02 = next(x for x in json.loads((d / "r1d_emit_sc.json").read_text(encoding="utf-8"))["scenes"] if x["id"] == "S02")
    nb = tl.numeral_box(*s02["numeral_anchor"])
    grown = (nb[0] - 16, nb[1] - 16, nb[2] + 16, nb[3] + 16)
    cap_box = tl.overlay_frame_box(next(o for o in placed if o["id"] == "CAP"), (40, 100, 860, 196))   # union of WORDS
    assert not tl._overlap(grown, cap_box), (s02["numeral_anchor"], cap_box)
    dot_box = tl.overlay_frame_box(next(o for o in placed if o["id"] == "DOT"), (31, 31, 33, 33))
    pip = (700 - 24, 1446 - 24, 1012 + 24, 1836 + 24)
    assert not tl._overlap(dot_box, pip) and tl._inside(dot_box, rc.occ.SAFE_ZONE), dot_box
    print(f"[PASS] R1d call site: numeral anchored at {s02['numeral_anchor']} clear of the caption, the PiP dot moved to "
          f"{[round(v) for v in dot_box]}")


# ============================================================================================ G0.fidelity
def test_fidelity_burned_text_outside() -> None:
    m0, w0, _ = run_variant("good")
    d = Path(tempfile.mkdtemp(prefix="pfd_rc_fid_"))
    m, w = tmg.clone(w0, m0, d)

    def fn(i, t, f):
        g = f.copy()
        g[1000:1080, 150:500] = 230   # text burned in outside every declared plate
        return tmg._y_plane(g)
    tmg.reencode(m0, fn, m)
    tmg.resign(m, w)
    f = rc.check_fidelity(ctx_of(m, w))
    assert any("outside the ink" in x.detail for x in f), f
    print("[PASS] G0.fidelity (a): pixels burned in outside the plates -> REJECTED")


def _edit_overlays(m: Path, w: Path, fn) -> None:
    p = w / "gate" / "overlays_final.json"
    doc = json.loads(p.read_text(encoding="utf-8"))
    doc["overlays"] = fn(doc["overlays"])
    p.write_text(json.dumps(doc), encoding="utf-8")
    man = json.loads(render_manifest.sidecar_path(m).read_text(encoding="utf-8"))
    plates = [{"id": str(o.get("id", i)), "at": float(o["at"]), "dur": float(o["dur"]), "sha256": render_manifest.sha256_file(Path(o["src"]))}
              for i, o in enumerate(doc["overlays"])]
    tmg.resign(m, w, overlays_count=len(doc["overlays"]), plates=plates, overlays_sha256=render_manifest.sha256_file(p))


def test_fidelity_plate_shift_8px() -> None:
    m0, w0, _ = run_variant("good")
    m, w = tmg.clone(w0, m0, Path(tempfile.mkdtemp(prefix="pfd_rc_shift_")))
    _edit_overlays(m, w, lambda ovs: [{**o, "cy": float(o["cy"]) + 8} for o in ovs])
    f = rc.check_fidelity(ctx_of(m, w))
    assert any("differs from its placed plate" in x.detail for x in f), f
    print("[PASS] G0.fidelity (b): compositor plate 8 px off its declared place -> inside-ink residual REJECTED")


def test_fidelity_double_bake() -> None:
    m, w, _ = run_variant("good")
    ctx = ctx_of(m, w)
    with _harness.patched((ctx, "segment_frames"), lambda sid, idx: ctx.sample_frames(idx, half=False)):
        f = rc.check_fidelity(ctx)
    assert any("already baked" in x.detail for x in f), f
    print("[PASS] G0.fidelity (c): plates already in the base, composited again -> Sobel NCC REJECTED")


def test_fidelity_plate_omitted() -> None:
    p = plate("cap", WORDS)
    m0, w0, _ = run_variant("onlyP1", overlays=[ov(p, 0.1, 420, id="P1")])
    m, w = tmg.clone(w0, m0, Path(tempfile.mkdtemp(prefix="pfd_rc_omit_")))
    _edit_overlays(m, w, lambda ovs: ovs + [ov(p, 1.3, 520, id="P2")])
    f = rc.check_fidelity(ctx_of(m, w))
    assert any("not visibly present" in x.detail and "P2" in x.detail for x in f), f
    print("[PASS] G0.fidelity (d): a plate in overlays_final missing from the master -> presence REJECTED")


# ============================================================================================ R2a
PAPER = [{"id": "S01", "mode": "H", "start": 0.0, "end": 1.2, "pip": "br", "broll": "b1.mp4", "broll_ss": 0.0},
         {"id": "S02", "mode": "P", "start": 1.2, "end": DUR, "hue": "#FAFAFA"}]
DARK = [{"id": "S01", "mode": "H", "start": 0.0, "end": 1.2, "pip": "br", "broll": "b1.mp4", "broll_ss": 0.0},
        {"id": "S02", "mode": "A1", "start": 1.2, "end": DUR}]


def _contrast_case(name: str, color, scenes) -> list:
    p = plate(f"c_{name}", WORDS, color=color)
    m, w, _ = run_variant(f"r2a_{name}", overlays=[ov(p, 1.3, 420)], scenes=scenes)
    return [f for f in rc.check_contrast(ctx_of(m, w)) if f.severity == "error"]


def test_r2a_low_contrast_rejected() -> None:
    for name, col in (("white", (255, 255, 255)), ("gold", (245, 196, 81)), ("cr28", (151, 151, 151))):
        f = _contrast_case(name, col, PAPER)
        assert f and all(x.value < 3.0 for x in f), (name, f)
        print(f"[PASS] R2a: {name} text on #FAFAFA paper -> REJECTED (CR {min(x.value for x in f):.2f})")


def test_r2a_white_on_dark_world_passes() -> None:
    assert _contrast_case("white", (255, 255, 255), DARK) == []
    print("[PASS] R2a positive: the same white plate on the A1 dark jewel world passes")


# ============================================================================================ R1b
def test_r1b_caption_over_product() -> None:
    p = plate("cap", WORDS)
    m, w, doc = run_variant("overprod", overlays=[ov(p, 0.2, 1280)], extra=["--no-product-safe-text"])
    f = rc.check_text_clear_measured(ctx_of(m, w))
    assert any("PRODUCT" in x.detail for x in f) and doc["exit"] == 1, (f, doc["exit"])
    print(f"[PASS] R1b: caption over the bright product block -> REJECTED ({f[0].detail[:80]})")


def test_r1b_u2netp_unavailable() -> None:
    m, w, _ = run_variant("good")

    def missing(_bgr):
        raise FileNotFoundError("u2netp model missing (forced)")
    with _harness.patched("scripts/tools/render_checks.py::product_alpha", missing):
        f = rc.check_text_clear_measured(ctx_of(m, w))
    assert any("unmeasurable" in x.detail for x in f), f
    print("[PASS] R1b: u2netp unavailable -> REJECTED 'product unmeasurable'")


def test_r1b_plate_on_face() -> None:
    p = plate("cap", WORDS)
    m, w, _ = run_variant("r2a_white_dark", overlays=[ov(p, 1.3, 420)], scenes=DARK)
    with _harness.patched("scripts/tools/render_checks.py::detect_faces", lambda bgr: [(380, 340, 700, 560)]):
        f = rc.check_text_clear_measured(ctx_of(m, w))
    assert any("FACE" in x.detail for x in f), f
    with _harness.patched("scripts/tools/render_checks.py::detect_faces", lambda bgr: [(380, 900, 700, 1200)]):
        ok = [x for x in rc.check_text_clear_measured(ctx_of(m, w)) if x.scene == "S02"]
    assert ok == [], ok
    print("[PASS] R1b: a plate on a detected face in an A1 card -> REJECTED; the face elsewhere -> clear")


# ============================================================================================ R1c
def test_r1c_word_half_behind_head() -> None:
    m0, w0, _ = run_variant("good")
    m, w = tmg.clone(w0, m0, Path(tempfile.mkdtemp(prefix="pfd_rc_r1c_")))
    _edit_overlays(m, w, lambda ovs: [{**o, "z_plane": "behind_subject"} for o in ovs])
    fg = base_dir() / "fg.mov"
    if not fg.is_file():
        a = np.zeros((1920, 1080), np.uint8)
        a[:, :540] = 255   # the head covers the left half of the frame
        sm.alpha_plate_mov(fg, lambda i, t: a, 1.0, color=(90, 90, 90))
    sp = w / "gate" / "render_summary.json"
    s = json.loads(sp.read_text(encoding="utf-8"))
    s["fg_matte_clips"] = [{"src": str(fg), "at": 0.0, "dur": 1.2, "cx": 540, "cy": 960, "orig_w": 1080, "orig_h": 1920}]
    sp.write_text(json.dumps(s), encoding="utf-8")
    f = rc.check_behind_subject_occlusion(ctx_of(m, w))
    assert f and f[0].value >= 0.5, f
    s["fg_matte_clips"] = []
    sp.write_text(json.dumps(s), encoding="utf-8")
    assert rc.check_behind_subject_occlusion(ctx_of(m, w)) == []
    print(f"[PASS] R1c: a behind_subject word >= 50 % behind the head -> REJECTED ({f[0].detail[:70]}); no fg matte -> clear")


# ============================================================================================ R5a / R5b
def _blob_broll(path: Path, dur: float, blob_t: tuple[float, float]) -> Path:
    def fn(i, t):
        f = tmg._broll_frame(i, t)
        if blob_t[0] <= t < blob_t[1]:
            f = f.copy()
            f[600:700, 600:700] = 250
        return f
    return sm.video(path, dur, W, H, 30, fn)


def test_r5a_preflight_shortfall_exit2() -> None:
    d = Path(tempfile.mkdtemp(prefix="pfd_r5a_"))
    _blob_broll(d / "broll" / "one.mp4", 3.0, (1.0, 1.3))
    run_variant("good")   # the A-roll / words of base_dir() exist
    sc = [{"id": "S01", "mode": "H", "start": 0.0, "end": 1.2, "pip": "br"}, {"id": "S02", "mode": "H", "start": 1.2, "end": DUR, "pip": "br"}]
    (d / "scenes.json").write_text(json.dumps({"look": "S", "duration": DUR, "scenes": sc}), encoding="utf-8")
    base = ["--scenes", str(d / "scenes.json"), "--words", str(base_dir() / "words.json"), "--aroll", str(base_dir() / "aroll.mp4"),
            "--work", str(d / "work"), "--out", str(d / "m.mp4"), "--broll-dir", str(d / "broll"), "--jobs", "1"]
    with contextlib.redirect_stdout(io.StringIO()) as buf:
        code = lsr.main([*base, "--draft", "--dry-run"])
    doc = json.loads(buf.getvalue())
    assert code == 2 and "required" in doc["error"] and "available" in doc["error"], (code, doc)
    with contextlib.redirect_stdout(io.StringIO()) as buf:
        code2 = lsr.main([*base, "--master", "--dry-run", "--allow-broll-reuse"])
    assert code2 == 2 and "refused with --master" in json.loads(buf.getvalue())["error"]
    with contextlib.redirect_stdout(io.StringIO()) as buf:
        code3 = lsr.main([*base, "--draft", "--allow-broll-reuse"])
    assert code3 == 0, buf.getvalue()[-800:]
    gcode, gdoc = tmg.gate(d / "m.mp4", d / "work")
    assert gcode == 3 and gdoc["verdict"] == "WAIVED", (gcode, gdoc)
    print(f"[PASS] R5a: no clean window -> exit 2 ({doc['error'][-90:]}); --allow-broll-reuse on master gear -> exit 2; on draft "
          "gear -> rendered, master_gate WAIVED exit 3")


def test_r5a_clean_pool_positive() -> None:
    d = base_dir()
    m, w, doc = run_variant("good")
    assert doc["exit"] == 0 and doc["broll_artifacts"]["unavoided"] == []
    print("[PASS] R5a positive: a clean pool places every H / A2 scene reuse-free")
    assert d.is_dir()


def test_r5b_blob_on_segment() -> None:
    m, w, _ = run_variant("good")
    ctx = ctx_of(m, w)
    real = ctx.segment_frames

    def blobbed(sid, idx):
        fr = real(sid, idx)
        out = {}
        for n, f in fr.items():
            g = f.copy()
            if sid == "S01" and 24 <= n < 42:    # 0.3 s at 0.4-0.7 s
                g[300:420, 300:420] = 252   # 0.7 % of the frame (TRANSIENT peak_area..max_area)
            out[n] = g
        return out
    with _harness.patched((ctx, "segment_frames"), blobbed):
        f = rc.check_broll_rendered(ctx)
    assert any("transient artifact" in x.detail and x.scene == "S01" for x in f), f
    print(f"[PASS] R5b: a 0.3 s bright blob on the rendered segment -> REJECTED ({f[0].detail[:80]})")


def test_r5b_overlapping_ss() -> None:
    m0, w0, _ = run_variant("good")
    m, w = tmg.clone(w0, m0, Path(tempfile.mkdtemp(prefix="pfd_rc_r5b_")))
    sp = w / "gate" / "render_summary.json"
    s = json.loads(sp.read_text(encoding="utf-8"))
    s["scenes"][1]["broll"]["ss"] = 0.5
    sp.write_text(json.dumps(s), encoding="utf-8")
    f = rc.check_broll_rendered(ctx_of(m, w))
    assert any("reuse" in x.detail for x in f), f
    print("[PASS] R5b: two scenes with overlapping source seconds -> REJECTED")


def test_r5b_glint_excluded() -> None:
    sc = {"hook_motion": {"glint": [0.22, 0.15, 0.85], "dur_s": 1.0}}
    assert rc.glint_band_mask(sc, 0.5, (270, 480)).any() and rc.glint_band_mask(sc, 0.05, (270, 480)) is None
    frames = [np.full((480, 270), 60, np.uint8) for _ in range(30)]
    for k in range(12, 18):
        frames[k] = frames[k].copy()
        frames[k][100:140, 100:140] = 200
    ex = [None] * 30
    assert lsr.transient_spans(frames, 30)
    ex = [np.ones((480, 270), bool) if 12 <= k < 18 else None for k in range(30)]
    assert lsr.transient_spans(frames, 30, exclude=ex) == []
    print("[PASS] R5b: the hook glint band is excluded from the transient scan (a blob outside it is still caught)")


# ============================================================================================ R9b
def test_r9b_transparent_plate() -> None:
    p = plate("cap", WORDS)
    empty = plate("empty", [], w=900, h=300)
    m, w, doc = run_variant("r9b", overlays=[ov(p, 0.1, 420, id="P1"), ov(empty, 1.3, 520, id="P2")])
    f = rc.check_ink_reconciliation(ctx_of(m, w))
    assert any("no visible ink" in x.detail for x in f) and doc["exit"] == 1, f
    print("[PASS] R9b: an overlay whose plate is fully transparent -> REJECTED")


def test_r9b_small_ink() -> None:
    small = plate("small", [(40, 100, 860, 150)], w=900, h=300)
    m, w, _ = run_variant("r9b_small", overlays=[ov(small, 0.1, 420, id="P1")])
    f = rc.check_ink_reconciliation(ctx_of(m, w))
    assert any("tallest plate ink" in x.detail for x in f), f
    print("[PASS] R9b: a beat whose ink is 50 px tall (< 64) -> REJECTED")


# ============================================================================================ R10a / R10b / R10c
BSC = [{"id": "S01", "mode": "H", "start": 0.0, "end": 1.2, "pip": "br", "broll": "b1.mp4", "broll_ss": 0.0},
       {"id": "S02", "mode": "B", "start": 1.2, "end": DUR}]


def test_r10a_island_rejected_and_clean_passes() -> None:
    p = plate("cap", WORDS)
    with fake_rvm(base_dir(), head_alpha(blob=True)) as rvm:
        m, w, _ = run_variant("r10a_blob", overlays=[ov(p, 0.1, 420)], scenes=BSC, extra=rvm)
        f = [x for x in rc.check_matte_source_islands(ctx_of(m, w)) if "island" in x.detail]
    assert f, rc.check_matte_source_islands(ctx_of(m, w))
    with fake_rvm(base_dir(), head_alpha()) as rvm:
        m2, w2, _ = run_variant("r10a_clean", overlays=[ov(p, 0.1, 420)], scenes=BSC, extra=rvm)
    f2 = rc.check_matte_source_islands(ctx_of(m2, w2))
    assert f2 == [], f2
    print(f"[PASS] R10a: a 30x40 px alpha blob 120 px from the head -> REJECTED ({f[0].detail[:70]}); a clean RVM alpha passes")


def test_r10a_backend_u2netp() -> None:
    p = plate("cap", WORDS)
    with fake_rvm(base_dir(), head_alpha()) as rvm:
        m0, w0, _ = run_variant("r10a_clean", overlays=[ov(p, 0.1, 420)], scenes=BSC, extra=rvm)
    m, w = tmg.clone(w0, m0, Path(tempfile.mkdtemp(prefix="pfd_rc_u2_")))
    sp = w / "gate" / "render_summary.json"
    s = json.loads(sp.read_text(encoding="utf-8"))
    s["matte"]["backend"] = "u2netp"
    sp.write_text(json.dumps(s), encoding="utf-8")
    f = rc.check_matte_source_islands(ctx_of(m, w))
    assert any("not an RVM alpha" in x.detail for x in f), f
    print("[PASS] R10a: matte backend u2netp -> REJECTED")


def test_r10a_no_rvm_env_exit2() -> None:
    d = base_dir()
    run_variant("good")
    old = os.environ.pop(lsr.RVM_ENV, None)
    try:
        (d / "b_scenes.json").write_text(json.dumps({"look": "S", "duration": DUR, "scenes": BSC}), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            code = lsr.main(["--scenes", str(d / "b_scenes.json"), "--words", str(d / "words.json"), "--aroll", str(d / "aroll.mp4"),
                             "--work", str(d / "work_env"), "--out", str(d / "env.mp4"), "--draft", "--broll-dir", str(d / "broll")])
        err = json.loads(buf.getvalue())["error"]
    finally:
        if old is not None:
            os.environ[lsr.RVM_ENV] = old
    assert code == 2 and "alpha-npy" in err, (code, err)
    print(f"[PASS] R10a: a B scene without the RVM matte -> look_s_render exit 2 ({err[:80]})")


def _jitter_masks(amp: float, shift_px: float, n: int = 30) -> list[np.ndarray]:
    rng = np.random.default_rng(5)
    out = []
    for i in range(n):
        yy, xx = np.mgrid[0:480, 0:300]
        dx = shift_px * i / n
        top = 120 + ((xx - 150 - dx) / 70.0) ** 2 * 30 + rng.uniform(-amp, amp, 300)[None, :]
        out.append((yy >= top) & (np.abs(xx - 150 - dx) < 90))
    return out


def test_r10b_crown_jitter() -> None:
    assert mg.crown_jitter_p95(_jitter_masks(20, 0)) > mg.CROWN_JITTER_P95_PX
    assert mg.crown_jitter_p95(_jitter_masks(2, 60)) <= mg.CROWN_JITTER_P95_PX
    p = plate("cap", WORDS)
    with fake_rvm(base_dir(), head_alpha()) as rvm:
        m, w, _ = run_variant("r10a_clean", overlays=[ov(p, 0.1, 420)], scenes=BSC, extra=rvm)
    ctx = ctx_of(m, w)
    bd = rc._backdrop(ctx, ctx.scene_rows[1])
    masks = _jitter_masks(20, 0, 80)

    def noisy(sid, idx):
        out = {}
        for k, n in enumerate(idx):
            f = bd.copy()
            mk = cv2.resize(masks[k % len(masks)].astype(np.uint8), (W, H), interpolation=cv2.INTER_NEAREST) > 0
            f[mk] = 200
            out[n] = f
        return out
    with _harness.patched((ctx, "segment_frames"), noisy):
        f = rc.check_matte_edge_jitter(ctx)
    assert f and f[0].value > mg.CROWN_JITTER_P95_PX, f
    print(f"[PASS] R10b: +-20 px crown noise on a still head -> REJECTED (p95 {f[0].value} px); +-2 px noise + 60 px smooth "
          "translation passes")


def test_r10c_strip_and_speck() -> None:
    p = plate("cap", WORDS)
    m, w, _ = run_variant("r2a_white_dark", overlays=[ov(p, 1.3, 420)], scenes=DARK)
    ctx = ctx_of(m, w)
    x0, y0, x1, y1 = (96, 800, 984, 1810)

    def card(strip: bool, dot: bool):
        def fn(sid, idx):
            f = np.full((H, W, 3), 45, np.uint8)
            if strip:
                f[y0:y1, x0 + 4:x0 + 22] = 15
            if dot:
                f[1000:1014, 700:717] = 16   # 29 levels under the wall (SPECK_DARK 28 is exclusive)
            return {n: f for n in idx}
        return fn
    zero = lambda sc, n, fr: np.zeros((H, W), bool)   # noqa: E731
    with _harness.patched((ctx, "person_mask"), zero):
        for strip, dot, what in ((True, False, "strip"), (False, True, "speck")):
            with _harness.patched((ctx, "segment_frames"), card(strip, dot)):
                f = [x for x in rc.check_card_edges_specks(ctx) if x.scene == "S02"]
            assert f and (("strip" in f[0].detail) if strip else ("speck" in f[0].detail)), (what, f)
        with _harness.patched((ctx, "segment_frames"), card(False, False)):
            assert [x for x in rc.check_card_edges_specks(ctx) if x.scene == "S02"] == []
    print("[PASS] R10c: an 18 px dark strip (15 vs 45) and a 17x14 dot 28 levels down -> REJECTED; a clean card wall passes")


# ============================================================================================ real-run fixtures (demo_v10 crops)
REAL = Path(__file__).resolve().parent / "fixtures_render_gate"
import rules_ledger as _rl  # noqa: E402


def rl_report(rule: str, ok: bool, detail: str):
    return _rl.report(rule, bool(ok), detail)


def rl_exit(findings) -> int:
    return _rl.verdict([f for f in findings if f is not None], [], [])[1]


def _real_meta() -> dict:
    return json.loads((REAL / "meta.json").read_text(encoding="utf-8"))


def _real_frame(path: Path, idx: int) -> np.ndarray:
    """Frame `idx` of a fixture crop, upscaled from 540x960 to the master's 1080x1920 (BGR)."""
    import cv2
    cap = cv2.VideoCapture(str(path))
    cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
    ok, f = cap.read()
    cap.release()
    assert ok, f"{path.name}: frame {idx} unreadable"
    return cv2.resize(f, (rc.occ.W, rc.occ.H), interpolation=cv2.INTER_LINEAR)


def _real_ink(name: str, meta: dict) -> tuple[np.ndarray, tuple[int, int, int, int], np.ndarray]:
    """(plate alpha as placed in the 1080x1920 frame > INK_ALPHA_MIN, (x, y, w, h) of the plate, plate alpha) of a real case."""
    import cv2
    import fast_studio_compositor as fsc
    a = cv2.imread(str(REAL / f"{name}_plate_alpha.png"), cv2.IMREAD_GRAYSCALE)
    assert a is not None, f"{name}_plate_alpha.png unreadable"
    geo = fsc.overlay_geometry({**meta[name]["overlay"], "src": "plate.mov"}, fsc.RenderGear.master())
    x, y, w, h = geo["x"], geo["y"], geo["w"], geo["h"]
    full = np.zeros((rc.occ.H, rc.occ.W), bool)
    full[max(0, y):y + h, max(0, x):x + w] = (a.astype(np.float32) * float(geo["opacity"]) * float(geo["alpha_mul"]))[
        :min(h, rc.occ.H - y), :w] > rc.occ.INK_ALPHA_MIN
    return full, (x, y, w, h), a


def _real_contrast(name: str) -> list[float]:
    meta = _real_meta()
    _, (x, y, w, h), a = _real_ink(name, meta)
    crop = _real_frame(REAL / f"{name}_master.mp4", meta[name]["frame_in_crop"])[max(0, y):y + h, max(0, x):x + w]
    core = a >= rc.CORE_ALPHA_MIN
    return [cr for _, cr, _, _ in rc.word_contrasts(crop, core, core)]


def _real_numeral_glyph() -> np.ndarray:
    """The S numeral '2' at the planner default anchor exactly as look_s_render draws it (occupancy NUMERAL layer source)."""
    import fast_studio_compositor as fsc
    import text_layout as tl
    jewel = (40, 170, 140)
    bg = lsr._dark_world(jewel, 0.30)
    cx, cy, size = tl.NUMERAL_DEFAULT
    return rc.occ.numeral_glyph_mask(bg, fsc.render_gradient_italic_headline(bg.copy(), "2", None, (cx, cy), size, jewel,
                                                                              (255, 255, 255), 0.30))


def test_real_d1_low_contrast_7p5_rejected_and_clean_passes() -> None:
    """Real 7.5 s master crop: white caption on near-white paper (R2a) is REJECTED; the clean 5.4 s caption is not."""
    cr_min, _ = rc.contrast_thresholds()
    bad = _real_contrast("d1_low_contrast_7p5")
    assert bad and min(bad) < cr_min, bad
    f = rl_report("R2a.contrast_rendered", min(bad) >= cr_min, f"real 7.5 s caption contrast {min(bad):.2f}:1 < {cr_min}:1")
    assert f is not None and rl_exit([f]) == 1
    good = _real_contrast("clean_5p4")
    assert good and min(good) >= cr_min, good
    assert rl_exit([rl_report("R2a.contrast_rendered", min(good) >= cr_min, "x")]) == 0
    print(f"[PASS] real 7.5 s: caption contrast {min(bad):.2f}:1 < {cr_min}:1 -> REJECTED; clean 5.4 s caption {min(good):.1f}:1 passes")


def test_real_d2_numeral_collision_28p2_rejected_and_clean_passes() -> None:
    """Real 28.2 s caption over the S numeral at the default anchor (R1a) is REJECTED; the clean caption in a B scene is not."""
    meta = _real_meta()
    glyph = _real_numeral_glyph()
    ink, _, _ = _real_ink("d2_numeral_collision_28p2", meta)
    c, bits, _ = rc.exact_hit(rc.occ.maxpool_half(ink), rc.occ.exact_bitfield({"id": "S09", "mode": "S"}, glyph))
    assert c > rc.EXACT_OVERLAP_MAX_PX and bits & rc.occ.LAYERS["NUMERAL"], (c, bits)
    assert rl_exit([rl_report("R1a.text_clear_exact", c <= rc.EXACT_OVERLAP_MAX_PX, f"real 28.2 s caption on the numeral by {c} px")]) == 1
    ink2, _, _ = _real_ink("clean_5p4", meta)
    c2, bits2, _ = rc.exact_hit(rc.occ.maxpool_half(ink2), rc.occ.exact_bitfield({"id": "S02", "mode": "B"}))
    assert c2 == 0 and bits2 == 0, (c2, bits2)
    print(f"[PASS] real 28.2 s: caption ink overlaps the numeral by {c} half-res px -> REJECTED; clean 5.4 s caption 0 px")


def test_real_d3_text_over_cap_38p2_rejected_and_clean_passes() -> None:
    """Real 38.2 s caption over the dropper cap (R1b PRODUCT / PRODUCT_TOP) is REJECTED; the clean caption keeps off the face."""
    meta = _real_meta()
    ink, _, _ = _real_ink("d3_text_over_cap_38p2", meta)
    seg = _real_frame(REAL / "d3_text_over_cap_38p2_segment.mp4", meta["d3_text_over_cap_38p2"]["frame_in_crop"])
    prod, top = rc.product_layers_at(seg, {"id": "S12B", "mode": "A2", "pip": "br"})
    ih = rc.occ.maxpool_half(ink)
    over = int((ih & prod).sum()), int((ih & top).sum())
    assert max(over) > rc.MEASURED_TOL_HALFRES_PX, over
    assert rl_exit([rl_report("R1b.text_clear_measured", max(over) <= rc.MEASURED_TOL_HALFRES_PX,
                              f"real 38.2 s caption over the cap by {max(over)} px")]) == 1
    ink2, _, _ = _real_ink("clean_5p4", meta)
    face, found = rc.face_layer_at(_real_frame(REAL / "clean_5p4_segment.mp4", meta["clean_5p4"]["frame_in_crop"]))
    n2 = int((rc.occ.maxpool_half(ink2) & face).sum())
    assert found and n2 <= rc.MEASURED_TOL_HALFRES_PX, (found, n2)
    print(f"[PASS] real 38.2 s: caption ink over the product by {over} half-res px (limit {rc.MEASURED_TOL_HALFRES_PX}) -> REJECTED; "
          f"clean 5.4 s: face found, {n2} px overlap")


# ============================================================================================ mutation-kill: R1b / R10a / R10b
# Synthetic-context controls (no render): the real check functions run on a fake gate context whose plate ink, segment frames and
# detectors are scripted, so PARTIAL weakenings (one scene kind skipped, first sample only, first seconds only, one layer dropped,
# the fail-closed branch, a narrower head band, a dropped sha requirement) turn a REJECT into a PASS and the test goes red.
import types  # noqa: E402

import occupancy as _occ  # noqa: E402

_LEDGER_SAMPLING = json.loads((_harness.SKILL_ROOT / "presets" / "rules_ledger.json").read_text(encoding="utf-8"))["sampling"]
_SCENE_F = 480   # 8 s at 60 fps


class _Frames(dict):
    """Segment frames made on demand (a 6 MB frame per sample would not fit in memory): frame[0, 0] encodes n, nothing else is set."""
    def __init__(self, make):
        super().__init__()
        self._make = make

    def __missing__(self, n):
        return self._make(n)


def _blank(n: int) -> np.ndarray:
    f = np.zeros((_occ.H, _occ.W, 3), np.uint8)
    f[0, 0, 0], f[0, 0, 1] = n % 256, n // 256
    return f


def _n_of(f: np.ndarray) -> int:
    return int(f[0, 0, 0]) + 256 * int(f[0, 0, 1])


def _fake_ctx(kind: str, ink: dict | None = None, frames=None, summary: dict | None = None, f1: int = _SCENE_F):
    """Fake master context with one scene of `kind`; `ink` maps master frame n -> (x0, y0, x1, y1) full-res ink box."""
    sc = {"id": "T01", "mode": "A1" if kind == "popout" else kind, "f0": 0, "f1": f1, "t0": 0.0, "t1": f1 / 60.0}
    if kind == "popout":
        sc["popout"] = True
    masks = {}
    for n, (x0, y0, x1, y1) in (ink or {}).items():
        m = np.zeros((_occ.HALF_H, _occ.HALF_W), bool)
        m[y0 // 2:y1 // 2, x0 // 2:x1 // 2] = True
        masks[n] = np.packbits(m)
    ctx = types.SimpleNamespace(fps=60, sampling=_LEDGER_SAMPLING, scene_rows=[sc], cache={"plates": [{"id": "P1", "masks": masks}]},
                                detectors={}, summary=summary or {}, overlays=[])
    ctx.segment_frames = lambda sid, idx: frames if frames is not None else _Frames(_blank)
    ctx.sidecar = lambda sid: {"backdrop": np.zeros((_occ.H, _occ.W, 3), np.uint8), "backdrop_numeral": None}
    return ctx


def _alpha_of(box):
    a = np.zeros((_occ.H, _occ.W), np.uint8)
    x0, y0, x1, y1 = box
    a[y0:y1, x0:x1] = 255
    return a


def _face_kinds() -> list[str]:
    return [k for k, v in _occ.MODE_LAYERS.items() if "FACE" in v["detectors"]]


def _product_kinds() -> list[str]:
    return [k for k, v in _occ.MODE_LAYERS.items() if "PRODUCT" in v["detectors"]]


PROD_BOX = (300, 1000, 780, 1500)   # product 480 x 500 px; PRODUCT dilated 24 px, PRODUCT_TOP (top 20 %) dilated 40 px
LATE = range(396, 432, 2)
LATE_EXACT = (390, 420, 450)   # master frames that are exact YuNet (every 6th) AND u2netp (every 15th) sample frames: no bracketing slack
ALL_N = range(0, _SCENE_F, 2)


def _measured(kind, ink, face_fn=None, prod_fn=None):
    ctx = _fake_ctx(kind, ink)
    ff = face_fn or (lambda bgr: [(380, 700, 700, 1000)])
    pf = prod_fn or (lambda bgr: np.zeros((_occ.H, _occ.W), np.uint8))
    with _harness.patched("scripts/tools/render_checks.py::detect_faces", ff), \
            _harness.patched("scripts/tools/render_checks.py::product_alpha", pf):
        return rc.check_text_clear_measured(ctx)


def test_r1b_mutation_kill_every_scene_kind_face() -> None:
    """Late-only ink on the face of EVERY face scene kind (A1 / P / B / S / N / pop-out): kills skipping a kind, first-frame-only,
    first-3-s-only. The face moves after 4 s: kills first-layer-sample-only. Ink on the OLD face position stays clear."""
    kinds = _face_kinds()
    assert set(kinds) >= {"A1", "P", "B", "S", "N", "popout"}, kinds

    def face_at(bgr):
        return [(380, 700, 700, 1000)] if _n_of(bgr) < 240 else [(380, 1100, 700, 1400)]
    early = {n: (0, 0, 40, 40) for n in ALL_N}   # clean ink on every frame, so the first ink frame is clean
    for kind in kinds:
        new_pos = {**early, **{n: (400, 1150, 680, 1350) for n in LATE}}
        old_pos = {**early, **{n: (400, 750, 680, 950) for n in LATE}}
        f = _measured(kind, new_pos, face_fn=face_at)
        assert any("overlaps FACE" in x.detail for x in f), (kind, f)
        assert _measured(kind, old_pos, face_fn=face_at) == [], kind
        assert _measured(kind, early, face_fn=face_at) == [], kind
    print(f"[PASS] R1b: late ink on a moved face is REJECTED for every face kind {kinds}; ink on the old position / far away is clear")


def test_r1b_mutation_kill_product_layers() -> None:
    """PRODUCT and PRODUCT_TOP are each measured: ink only inside the TOP margin, only inside the PRODUCT margin, late only, for
    every product kind (H / A2); the product moves after 4 s (kills first-layer-sample-only)."""
    kinds = _product_kinds()
    assert set(kinds) >= {"H", "A2"}, kinds

    def prod_at(bgr):
        return _alpha_of(PROD_BOX if _n_of(bgr) < 240 else (PROD_BOX[0], PROD_BOX[1] + 300, PROD_BOX[2], PROD_BOX[3] + 300))
    y0 = PROD_BOX[1] + 300
    early = {n: (0, 0, 40, 40) for n in ALL_N}
    for kind in kinds:
        top_only = {**early, **{n: (320, y0 - 38, 700, y0 - 28) for n in LATE_EXACT}}   # 28..38 px above the top: inside TOP's 40, outside PRODUCT's 24
        f = _measured(kind, top_only, prod_fn=prod_at)
        assert [x for x in f if "overlaps PRODUCT_TOP" in x.detail] and not [x for x in f if "overlaps PRODUCT " in x.detail], (kind, f)
        prod_only = {**early, **{n: (320, PROD_BOX[3] + 300 - 40, 700, PROD_BOX[3] + 300 + 10) for n in LATE_EXACT}}   # bottom edge: PRODUCT only
        f = _measured(kind, prod_only, prod_fn=prod_at)
        assert [x for x in f if "overlaps PRODUCT " in x.detail] and not [x for x in f if "overlaps PRODUCT_TOP" in x.detail], (kind, f)
        assert _measured(kind, {**early, **{n: (320, PROD_BOX[1] - 38, 700, PROD_BOX[1] - 28) for n in LATE_EXACT}}, prod_fn=prod_at) == [], kind
    print(f"[PASS] R1b: PRODUCT_TOP-only and PRODUCT-only late ink REJECTED for {kinds}; the product's old position is clear")


def test_r1b_mutation_kill_fail_closed_face_fraction() -> None:
    """YuNet finds a face in < 80 % of the samples of a face scene -> 'unmeasurable' error for every face kind (the fail-closed
    branch); 85 % passes; a missing model fails closed too."""
    for kind in _face_kinds():
        ink = {n: (0, 0, 40, 40) for n in LATE}

        def seen(frac):
            return lambda bgr: [(380, 700, 700, 1000)] if (_n_of(bgr) // 6) % 100 < frac * 100 else []
        f = _measured(kind, ink, face_fn=seen(0.5))
        assert any("unmeasurable" in x.detail and "YuNet" in x.detail for x in f), (kind, f)
        assert _measured(kind, ink, face_fn=seen(0.85)) == [], kind

        def no_model(bgr):
            raise FileNotFoundError("YuNet model unavailable (forced)")
        assert any("unmeasurable" in x.detail for x in _measured(kind, ink, face_fn=no_model)), kind
    print("[PASS] R1b: a face seen in 50 % of the samples / a missing YuNet model -> REJECTED for every face kind; 85 % passes")


def _head_masks(rng, n: int, amp_flank: float, amp_centre: float = 0.0):
    """Full-res person masks: clean flat crown in x 490..590, flanks 10..90 px lower with +-amp jitter (inside the 120 px head band
    but beyond a 5 px band)."""
    x = np.arange(_occ.W)
    d = np.abs(x - 540)
    base = np.where(d <= 50, 600, 600 + 10 + 0.4 * np.minimum(d - 50, 200)).astype(float)
    jit = np.where(d <= 50, amp_centre, amp_flank)
    out = []
    for _ in range(n):
        top = np.clip(base + rng.uniform(-1, 1, _occ.W) * jit, 0, _occ.H - 800).astype(int)
        yy = np.arange(_occ.H)[:, None]
        out.append((yy >= top[None, :]) & (yy < top[None, :] + 700) & (d[None, :] < 300))
    return out


def _mask_frames(masks, f0: int = 0):
    def make(n):
        f = np.zeros((_occ.H, _occ.W, 3), np.uint8)
        f[masks[min((n - f0) // 2, len(masks) - 1)]] = 200
        return f
    return _Frames(make)


def test_r10b_mutation_kill_every_alpha_kind_and_head_band() -> None:
    """Crown jitter on the flanks of the head (6..90 px under the crown): REJECTED for B, S and N (kills skipping a kind, a 5 px head
    band, p95 -> median); small jitter passes. The amplitude is more than twice the p95 limit (kills a doubled tolerance)."""
    assert set(("B", "S", "N")) == set(_occ.ALPHA_MODES) and set(rc.ALPHA_SCENES) == set(_occ.ALPHA_MODES) | {"popout"}
    n = 90
    noisy = _head_masks(np.random.default_rng(11), n, amp_flank=60.0)
    calm = _head_masks(np.random.default_rng(12), n, amp_flank=2.0)
    p_noisy = mg.crown_jitter_p95(noisy)
    assert p_noisy > 2 * mg.CROWN_JITTER_P95_PX, p_noisy
    mid = _head_masks(np.random.default_rng(13), n, amp_flank=18.0)
    p_mid = mg.crown_jitter_p95(mid)
    assert mg.CROWN_JITTER_P95_PX < p_mid < 2 * mg.CROWN_JITTER_P95_PX, p_mid   # rejected at the limit, accepted at a doubled limit
    for kind in sorted(_occ.ALPHA_MODES):
        f = rc.check_matte_edge_jitter(_fake_ctx(kind, frames=_mask_frames(noisy), f1=180))
        assert f and f[0].rule == "R10b.matte_edge_jitter" and f[0].value > 2 * mg.CROWN_JITTER_P95_PX, (kind, f)
        f_mid = rc.check_matte_edge_jitter(_fake_ctx(kind, frames=_mask_frames(mid), f1=180))
        assert f_mid and f_mid[0].value > mg.CROWN_JITTER_P95_PX, (kind, p_mid, f_mid)
        assert rc.check_matte_edge_jitter(_fake_ctx(kind, frames=_mask_frames(calm), f1=180)) == [], kind
    print(f"[PASS] R10b: flank jitter p95 {p_noisy:.0f} px (> 2 x {mg.CROWN_JITTER_P95_PX}) REJECTED for every alpha kind; +-2 px passes")


def _island_frames(n_from: int):
    """Person block always; a 24 x 24 detached island only from master frame n_from on."""
    def make(n):
        f = np.zeros((_occ.H, _occ.W, 3), np.uint8)
        f[800:1700, 300:800] = 130
        if n >= n_from:
            f[1000:1024, 950:974] = 130
        return f
    return _Frames(make)


RVM_OK = {"matte": {"backend": "rvm", "model_sha256": "a" * 64}}


def test_r10a_mutation_kill_every_alpha_kind_late_island() -> None:
    """A late-only island in EVERY alpha scene kind (B / S / N / pop-out): kills first-2-samples-only, first-3-s-only and skipping
    S / N / pop-out; the same scenes without the island are clean."""
    kinds = sorted(_occ.ALPHA_MODES) + ["popout"]
    for kind in kinds:
        f = rc.check_matte_source_islands(_fake_ctx(kind, frames=_island_frames(_SCENE_F - 6), summary=RVM_OK))
        assert any("island" in x.detail for x in f), (kind, f)
        assert rc.check_matte_source_islands(_fake_ctx(kind, frames=_island_frames(10 ** 6), summary=RVM_OK)) == [], kind
    print(f"[PASS] R10a: an island in the last 0.1 s of the scene is REJECTED for {kinds}; no island is clean")


def test_r10a_mutation_kill_model_sha_required() -> None:
    """The matte report must say backend rvm AND carry a model sha256, for every alpha kind."""
    for kind in sorted(_occ.ALPHA_MODES) + ["popout"]:
        clean = _island_frames(10 ** 6)
        small = 30   # frames; the sha / backend verdict does not depend on the length
        for bad in ({"backend": "rvm"}, {"backend": "rvm", "model_sha256": ""}, {"backend": "rvm", "model_sha256": None},
                    {"backend": "u2netp", "model_sha256": "a" * 64}, {"backend": "birefnet", "model_sha256": "a" * 64}, {}):
            f = rc.check_matte_source_islands(_fake_ctx(kind, frames=clean, summary={"matte": bad}, f1=small))
            assert any("not an RVM alpha" in x.detail for x in f), (kind, bad, f)
        assert rc.check_matte_source_islands(_fake_ctx(kind, frames=clean, summary={}, f1=small)) != []
        assert rc.check_matte_source_islands(_fake_ctx(kind, frames=clean, summary=RVM_OK, f1=small)) == [], kind
    print("[PASS] R10a: rvm without a model sha256 / u2netp / birefnet / no matte report is REJECTED for every alpha kind")


if __name__ == "__main__":
    raise SystemExit(_harness.main(globals()))
