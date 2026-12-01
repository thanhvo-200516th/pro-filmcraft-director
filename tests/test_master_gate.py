#!/usr/bin/env python3
"""master_gate core (G1): G0.binding, M8, G0.budget, R11a, R4b, R4a, waivers (M3 gate side) and --publish (M4 gate side).

All media is synthesized at runtime (tests/synth_media.py). One small master-gear Look S render (`build_master`, H + A2 scenes,
2.4 s, two plates) is the positive fixture; negative controls tamper with it and re-sign the render manifest so only the rule
under test can fire. Controls call master_gate.main / render_checks functions in-process (the harness can disable them).
"""

from __future__ import annotations

import contextlib
import io
import json
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _harness  # noqa: E402,F401  (puts scripts/ and scripts/tools/ on sys.path)
import synth_media as sm  # noqa: E402

import look_s_render as lsr  # noqa: E402
import master_gate  # noqa: E402
import render_checks as rc  # noqa: E402
import render_manifest  # noqa: E402

W, H, FPS = 1080, 1920, 60
DUR = 2.4
_CACHE: dict[str, Path] = {}


# ============================================================================================ fixture
_GRID = np.mgrid[0:H, 0:W].astype(np.float32)
_PRODUCT = None


def _soft(mask: np.ndarray, sigma: float = 2.0) -> np.ndarray:
    import cv2
    return cv2.GaussianBlur(mask.astype(np.float32), (0, 0), sigma)


def _broll_frame(i: int, t: float) -> np.ndarray:
    """Mid-dark gradient with soft stripes panning at 600 px/s (steady motion, no transient) and a soft bright product block.
    Soft edges like real footage (hard synthetic edges make x264 ring past the legal luma range)."""
    global _PRODUCT
    yy, xx = _GRID
    if _PRODUCT is None:
        m = np.zeros((H, W), np.float32)
        m[1150:1420, 420:660] = 1.0
        _PRODUCT = _soft(m, 6.0)
    f = 60 + 22 * np.sin((xx + 600 * t) / 47.0 + yy / 211.0) + 10 * (yy / H)
    f = f * (1 - _PRODUCT) + 190 * _PRODUCT
    g = np.clip(f, 0, 255).astype(np.uint8)
    return np.dstack([g, (g * 0.92).astype(np.uint8), (g * 0.85).astype(np.uint8)])


def _aroll_frame(i: int, t: float) -> np.ndarray:
    yy, xx = _GRID
    base = 70 + 20 * np.sin(xx / 90.0 + t * 3.0)
    head = _soft(((xx - 540 - 40 * np.sin(t * 2)) / 260) ** 2 + ((yy - 820) / 330) ** 2 < 1.0, 3.0)
    g = (base * (1 - head) + 150.0 * head).astype(np.uint8)
    return np.dstack([g, g, (g * 0.95).astype(np.uint8)])


def words_mask(boxes, w: int = 900, h: int = 300, soft: float = 1.2):
    """Anti-aliased word blocks (alpha 255 inside, soft edges like rendered glyphs)."""
    a = np.zeros((h, w), np.float32)
    for x0, y0, x1, y1 in boxes:
        a[y0:y1, x0:x1] = 1.0
    a = np.clip(_soft(a, soft) * 255.0 + 0.5, 0, 255).astype(np.uint8) if soft > 0 else (a * 255).astype(np.uint8)

    def fn(i: int, t: float) -> np.ndarray:
        return a
    return fn


_MEMO: dict[str, tuple[str, tuple[Path, Path, dict]]] = {}


def _memo_key(d: Path, overlays, scenes, extra, plate_color, name: str, gear: str) -> str:
    """Everything a render variant depends on: its arguments, the bytes of every file argument (e.g. a synthetic alpha.npy),
    $PFD_RVM_MODEL and the symbols the harness has disabled right now (M1 can-fail runs never reuse a normal render or vice versa)."""
    import os
    files = {a: render_manifest.sha256_file(Path(a)) for a in extra if Path(str(a)).is_file()}
    return json.dumps([str(d), overlays, scenes, list(extra), list(plate_color), name, gear, files,
                       os.environ.get(lsr.RVM_ENV), list(_harness.DISABLED_NOW)], sort_keys=True, default=str)


def build_master(d: Path, overlays: list[dict] | None = None, scenes: list[dict] | None = None, extra: list[str] = (),
                 plate_color=(235, 235, 235), name: str = "master", gear: str = "--master") -> tuple[Path, Path, dict]:
    """Render a 2.4 s Look S master with look_s_render.main (master_gate patched to render_checks only). Variants share `d`
    (A-roll, B-roll, segment cache d/segs) and differ by `name` (their own scenes / overlays / output files and work folder
    d/work_<name>, whose gate/ holds that variant's gate inputs). A variant rendered earlier in this process with identical inputs
    (and an unchanged master) is returned from the memo: callers never modify a variant in place (they clone() first).
    -> (master, work, look_s_render summary with "exit")."""
    key = _memo_key(d, overlays, scenes, extra, plate_color, name, gear)
    hit = _MEMO.get(f"{d}::{name}")
    if hit and hit[0] == key:
        out, work, doc = hit[1]
        if out.is_file() and render_manifest.sidecar_path(out).is_file() and \
                json.loads(render_manifest.sidecar_path(out).read_text(encoding="utf-8")).get("video_sha256") == \
                render_manifest.sha256_file(out):
            return out, work, json.loads(json.dumps(doc))
    res = _build_master(d, overlays, scenes, extra, plate_color, name, gear)
    _MEMO[f"{d}::{name}"] = (key, res)
    return res[0], res[1], json.loads(json.dumps(res[2]))


def _build_master(d: Path, overlays, scenes, extra, plate_color, name: str, gear: str) -> tuple[Path, Path, dict]:
    d.mkdir(parents=True, exist_ok=True)
    aroll = d / "aroll.mp4"
    if not aroll.is_file():
        v = sm.video(d / "aroll_v.mp4", DUR, W, H, FPS, _aroll_frame)
        sm.mux(v, sm.audio(d / "voice.wav", "speech", lufs=-18.0, dur=DUR), aroll)
    broll = d / "broll"
    if not (broll / "b1.mp4").is_file():
        sm.video(broll / "b1.mp4", 6.0, W, H, 30, _broll_frame)
    plate = d / "plate.mov"
    if not plate.is_file():
        sm.alpha_plate_mov(plate, words_mask([(40, 100, 300, 196), (340, 100, 620, 196), (660, 100, 860, 196)]), 1.0, w=900, h=300,
                           color=plate_color)
    sc = scenes or [{"id": "S01", "mode": "H", "start": 0.0, "end": 1.2, "pip": "br", "broll": "b1.mp4", "broll_ss": 0.0},
                    {"id": "S02", "mode": "A2", "start": 1.2, "end": DUR, "pip": "bl", "broll": "b1.mp4", "broll_ss": 2.0}]
    (d / f"{name}_scenes.json").write_text(json.dumps({"look": "S", "duration": DUR, "scenes": sc}), encoding="utf-8")
    (d / "words.json").write_text(json.dumps([["mot", 0.1, 0.5], ["hai", 0.6, 1.0], ["ba", 1.3, 1.8]]), encoding="utf-8")
    ovs = overlays if overlays is not None else [
        {"src": str(plate), "at": 0.1, "dur": 0.9, "cx": 540, "cy": 420, "orig_w": 900, "orig_h": 300, "id": "P1"},
        {"src": str(plate), "at": 1.3, "dur": 0.9, "cx": 540, "cy": 520, "orig_w": 900, "orig_h": 300, "id": "P2"}]
    (d / f"{name}_overlays.json").write_text(json.dumps(ovs), encoding="utf-8")
    work, out = d / f"work_{name}", d / f"{name}.mp4"
    (d / "segs").mkdir(exist_ok=True)
    work.mkdir(exist_ok=True)
    if not (work / "segs").exists():
        (work / "segs").symlink_to(d / "segs", target_is_directory=True)   # one segment cache for every variant
    argv = ["--scenes", str(d / f"{name}_scenes.json"), "--words", str(d / "words.json"), "--aroll", str(aroll), "--work", str(work),
            "--out", str(out), gear, "--broll-dir", str(broll), "--overlays", str(d / f"{name}_overlays.json"), "--jobs", "1",
            *extra]
    with _harness.patched("scripts/tools/master_gate.py::CHECK_MODULES", ("render_checks",)):
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            code = lsr.main(argv)
    doc = json.loads(buf.getvalue())
    doc["exit"] = code
    return out, work, doc


def good_master() -> tuple[Path, Path, dict]:
    """The positive fixture of this process (one folder; build_master's memo returns the render of the current state)."""
    if "good" not in _CACHE:
        _CACHE["good"] = Path(tempfile.mkdtemp(prefix="pfd_mg_"))
    return build_master(_CACHE["good"])


def clone(src_work: Path, src_master: Path, d: Path) -> tuple[Path, Path]:
    """Copy master + work gate inputs (segments are shared by absolute path) into d."""
    d.mkdir(parents=True, exist_ok=True)
    m = d / "master.mp4"
    shutil.copy2(src_master, m)
    shutil.copy2(render_manifest.sidecar_path(src_master), render_manifest.sidecar_path(m))
    shutil.copytree(src_work / "gate", d / "work" / "gate")
    return m, d / "work"


def resign(master: Path, work: Path, **manifest_changes) -> None:
    """Re-sign a tampered master: manifest video sha + summary master sha (so only content rules can fire)."""
    man = json.loads(render_manifest.sidecar_path(master).read_text(encoding="utf-8"))
    man.update(manifest_changes)
    fields = {k: v for k, v in man.items() if k != "video_sha256"}
    render_manifest.write(master, **fields)
    p = work / "gate" / "render_summary.json"
    s = json.loads(p.read_text(encoding="utf-8"))
    s["master_sha256"] = render_manifest.sha256_file(master)
    p.write_text(json.dumps(s), encoding="utf-8")


def reencode(master: Path, frame_fn, out: Path, dur: float = DUR, fps: int = FPS, w: int = W, h: int = H,
             color_range: str = "tv") -> Path:
    """A master-shaped file (h264 yuv420p, AAC 48 kHz stereo) whose frames come from frame_fn(i, t, original BGR or None)."""
    import cv2
    cap = cv2.VideoCapture(str(master))
    frames = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        frames.append(f)
    cap.release()

    def fn(i, t):
        src = frames[min(i, len(frames) - 1)] if frames else None
        return frame_fn(i, t, src)
    tmp = out.with_name(out.stem + "_v.mp4")
    sm.video(tmp, dur, w, h, fps, fn, crf=12, color_range=color_range)
    wav = out.with_name(out.stem + "_a.wav")
    sm.audio(wav, "speech", lufs=-14.0, dur=dur)
    sm.mux(tmp, wav, out)
    return out


def gate(master: Path, work: Path, *extra: str) -> tuple[int, dict]:
    with _harness.patched("scripts/tools/master_gate.py::CHECK_MODULES", ("render_checks",)):
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            code = master_gate.main(["--master", str(master), "--work", str(work), *extra])
    return code, json.loads(buf.getvalue())


def rules_of(doc: dict) -> set[str]:
    return {f["rule"] for f in doc.get("findings", []) if f.get("severity") != "advisory"}


def _ctx(master: Path, work: Path) -> master_gate.MasterContext:
    import rules_ledger
    man = render_manifest.read_and_verify(master)
    return master_gate.MasterContext(master, work, "B", man, master_gate.ffprobe(master), rules_ledger.load())


# ============================================================================================ tests
def test_positive_master_verified() -> None:
    out, work, doc = good_master()
    assert doc["exit"] == 0, json.dumps(doc.get("master_gate"))[:800] + json.dumps(
        json.loads((work / "master_gate.json").read_text(encoding="utf-8"))["findings"])[:3000]
    rep = json.loads((work / "master_gate.json").read_text(encoding="utf-8"))
    assert rep["verdict"] == "VERIFIED", rep["findings"]
    for r in ("G0.binding", "R11a.luma_legal", "R4b.flash_master", "R4a.hook_motion_master", "R1a.text_clear_exact", "G0.fidelity",
              "R2a.contrast_rendered", "R9b.ink_reconciliation", "R5b.broll_rendered"):
        assert r in rep["rules_run"], (r, rep["rules_run"])
    assert render_manifest.read_and_verify(out)["kind"] == "composite"
    print(f"[PASS] positive: synthetic master VERIFIED, {len(rep['rules_run'])} rules run, timings {rep['timings_s'].get('total')} s")


def test_binding_base_mp4_exit2() -> None:
    out, work, _ = good_master()
    seg = Path(json.loads((work / "gate" / "render_summary.json").read_text(encoding="utf-8"))["scenes"][0]["segment"])
    code, doc = gate(seg, work)
    assert code == 2 and "render manifest" in doc.get("error", ""), (code, doc.get("error"))
    print("[PASS] G0.binding: a segment / base file without a composite master manifest -> exit 2")


def test_binding_draft_encode_exit2() -> None:
    out, work, _ = good_master()
    d = Path(tempfile.mkdtemp(prefix="pfd_mg_draft_"))
    m, w = clone(work, out, d)
    reencode(out, lambda i, t, f: np.full((960, 540, 3), 80, np.uint8), m, fps=30, w=540, h=960)
    resign(m, w)
    code, doc = gate(m, w)
    assert code == 2 and "G0.binding" in doc.get("error", ""), (code, doc.get("error"))
    print(f"[PASS] G0.binding: a 540x960@30 encode of the timeline -> exit 2 ({doc['error'][:90]})")


def test_binding_edited_byte_exit2() -> None:
    out, work, _ = good_master()
    d = Path(tempfile.mkdtemp(prefix="pfd_mg_byte_"))
    m, w = clone(work, out, d)
    b = bytearray(m.read_bytes())
    b[len(b) // 2] ^= 0xFF
    m.write_bytes(bytes(b))
    code, doc = gate(m, w)
    assert code == 2 and "sha256 mismatch" in doc.get("error", ""), (code, doc.get("error"))
    print("[PASS] G0.binding: one byte edited after render -> exit 2")


def test_m8_check_raises_or_nan() -> None:
    out, work, _ = good_master()
    import gate_api
    import rules_ledger

    def boom(ctx):
        raise RuntimeError("detector exploded")

    def nan(ctx):
        return [rules_ledger.report("R11a.luma_legal", False, "nan", value=float("nan"))]
    for fn, what in ((boom, "raises"), (nan, "NaN")):
        with _harness.patched("scripts/tools/master_gate.py::load_checks", lambda track, fn=fn: [gate_api.Check(("R11a.luma_legal",), fn)]):
            with contextlib.redirect_stdout(io.StringIO()) as buf:
                code = master_gate.main(["--master", str(out), "--work", str(work)])
        doc = json.loads(buf.getvalue())
        assert code == 1 and "M8.internal_error" in rules_of(doc), (what, code, doc["findings"])
    print("[PASS] M8: a check that raises -> exit 1 M8.internal_error; a NaN measurement -> exit 1")


def test_m8_missing_check_module() -> None:
    out, work, _ = good_master()
    with _harness.patched("scripts/tools/master_gate.py::CHECK_MODULES", ("render_checks", "no_such_checks_module")):
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            code = master_gate.main(["--master", str(out), "--work", str(work)])
    doc = json.loads(buf.getvalue())
    assert code == 1 and "M8.internal_error" in rules_of(doc), (code, doc["findings"])
    print("[PASS] M8: a missing check module fails closed (exit 1)")


def test_budget_overrun() -> None:
    out, work, _ = good_master()
    with _harness.patched("scripts/tools/master_gate.py::BUDGET_S", 0.001):
        code, doc = gate(out, work)
    assert code == 1 and "G0.budget" in rules_of(doc), (code, doc["findings"])
    print("[PASS] G0.budget: budget 0.001 s -> exit 1 G0.budget")


def _tampered(name: str, frame_fn, **kw) -> tuple[Path, Path]:
    out, work, _ = good_master()
    d = Path(tempfile.mkdtemp(prefix=f"pfd_mg_{name}_"))
    m, w = clone(work, out, d)
    reencode(out, frame_fn, m, **kw)
    resign(m, w)
    return m, w


def _y_plane(f: np.ndarray) -> np.ndarray:
    """BGR frame -> TV-range Y plane (synth_media writes a 2-D frame as the exact Y plane)."""
    import cv2
    return (16 + cv2.cvtColor(f, cv2.COLOR_BGR2GRAY).astype(np.float32) * 219.0 / 255.0 + 0.5).astype(np.uint8)


def test_r11a_luma_patch_250() -> None:
    def fn(i, t, f):
        g = _y_plane(f)
        if i == 30:
            g[100:164, 100:164] = 250
        return g
    m, w = _tampered("r11a", fn)
    found = [f for f in rc.check_luma_legal(_ctx(m, w)) if f.rule == "R11a.luma_legal"]
    assert found and any("frame 30" in f.detail for f in found), found
    code, doc = gate(m, w)
    assert code == 1 and "R11a.luma_legal" in rules_of(doc), code
    print(f"[PASS] R11a: a 64x64 Y~250 patch on one frame -> REJECTED ({found[0].detail[:70]})")


def test_r11a_y237_and_pc_range() -> None:
    def fn(i, t, f):
        g = np.full((H, W), 120, np.uint8)
        if i == 10:
            g[500:515, 500:520] = 237
        return g
    m, w = _tampered("r11a237", fn)
    f1 = rc.check_luma_legal(_ctx(m, w))
    assert any("frame 10" in f.detail and f.value >= 300 for f in f1), f1
    m2, w2 = _tampered("r11apc", lambda i, t, f: np.full((H, W), 120, np.uint8), color_range="pc")
    code, doc = gate(m2, w2)
    assert code == 2 and "color_range" in doc.get("error", ""), (code, doc.get("error"))
    print("[PASS] R11a: 300 px at Y 237 -> REJECTED; -color_range pc -> exit 2 (binding) / R11a range check")


def test_r11a_clean_positive() -> None:
    m, w = _tampered("r11ok", lambda i, t, f: np.full((H, W), 120, np.uint8))
    assert rc.check_luma_legal(_ctx(m, w)) == []
    print("[PASS] R11a positive: a flat Y 120 master has 0 px outside 16..235")


def _flat(level_fn):
    return lambda i, t, f: np.full((H, W), int(level_fn(i, t)), np.uint8)


def test_r4b_flash_controls() -> None:
    # Y plane levels; 16 + 219 * L / 255: L 250 -> Y 231, L 240 -> Y 222
    pulse = _tampered("r4b_pulse", _flat(lambda i, t: 231 if 60 <= i < 66 else 60))
    held = _tampered("r4b_held", _flat(lambda i, t: 222 if 120 <= i < 138 else 190))
    four = _tampered("r4b_four", _flat(lambda i, t: 186 if (i % 12) in (6, 7, 8) and i < 50 else 152))
    paper = _tampered("r4b_paper", _flat(lambda i, t: 231 if i >= 40 else 60))
    for (m, w), what in ((pulse, "0.1 s pulse at 250"), (held, "0.3 s sustained 240"), (four, "4 pulses / s")):
        f = rc.check_flash_master(_ctx(m, w))
        assert any(x.rule == "R4b.flash_master" for x in f), (what, f)
    assert rc.check_flash_master(_ctx(*paper)) == [], "held cut to #FAFAFA paper must pass"
    print("[PASS] R4b: 0.1 s pulse at 250, 0.3 s sustained 240 and 4 flashes in 1 s -> REJECTED; a held cut to paper passes")


def test_r4a_motion_only_in_pip() -> None:
    def fn(i, t, f):
        g = np.full((H, W), 90, np.uint8)
        g[1500:1800, 760:980] = (i * 37) % 200 + 20    # motion only inside the br PiP
        return g
    m, w = _tampered("r4a", fn, dur=DUR)
    f = rc.check_hook_motion(_ctx(m, w))
    assert any("masked mean frame diff" in x.detail for x in f), f
    print("[PASS] R4a: motion only inside the PiP -> masked mean < 2 -> REJECTED")


def test_r4a_frozen_segment_grain() -> None:
    import cv2
    out, work, _ = good_master()
    d = Path(tempfile.mkdtemp(prefix="pfd_mg_r4a_seg_"))
    m, w = clone(work, out, d)
    rows = json.loads((w / "gate" / "render_summary.json").read_text(encoding="utf-8"))
    ctx = _ctx(m, w)
    frozen = {n: np.full((H, W, 3), 80, np.uint8) for n in range(0, ctx.n_frames)}
    with _harness.patched((ctx, "segment_frames"), lambda sid, idx: {n: frozen[n] for n in idx}):
        f = rc.check_hook_motion(ctx)
    assert any("grain-free segment frames are static" in x.detail for x in f), (f, rows["scenes"][0]["id"])
    assert cv2 is not None
    print("[PASS] R4a grain guard: a frozen segment under compose grain -> segment static run -> REJECTED")


def test_waiver_draft_exit3_and_missing_quote_exit2() -> None:
    out, work, _ = good_master()
    d = Path(tempfile.mkdtemp(prefix="pfd_mg_waive_"))
    m, w = clone(work, out, d)
    resign(m, w, gear="draft", waivers=[{"rule": "R5a.broll_plan_preflight", "flag": "--allow-broll-reuse", "tool": "look_s_render.py"}])
    code, doc = gate(m, w)
    assert code == 3 and doc["verdict"] == "WAIVED", (code, doc)
    (w / "waivers.json").write_text(json.dumps([{"rule": "R5a.broll_plan_preflight", "flag": "--allow-broll-reuse",
                                                 "approved_by": "user", "date": "2026-11-30"}]), encoding="utf-8")
    code, doc = gate(m, w)
    assert code == 2 and "quote" in doc.get("error", ""), (code, doc.get("error"))
    print("[PASS] M3 gate side: a draft render with --allow-broll-reuse -> WAIVED exit 3; waivers.json without quote -> exit 2")


def test_publish_refused_and_verified() -> None:
    m, w = _tampered("pub", _flat(lambda i, t: 231 if 60 <= i < 66 else 60))
    dest = Path(tempfile.mkdtemp(prefix="pfd_pub_")) / "out"
    code, _ = gate(m, w, "--publish", str(dest))
    assert code == 1 and not dest.exists(), (code, list(dest.iterdir()) if dest.exists() else None)
    out, work, _ = good_master()
    dest2 = Path(tempfile.mkdtemp(prefix="pfd_pub2_"))
    code, doc = gate(out, work, "--publish", str(dest2))
    assert code == 0 and doc["published"]["sha256"], (code, doc.get("findings"))
    pub = Path(doc["published"]["path"])
    vj = pub.with_name(pub.name + ".verdict.json")
    real = json.loads(vj.read_text(encoding="utf-8"))
    with _harness.patched("scripts/tools/master_gate.py::CHECK_MODULES", ("render_checks",)), \
            contextlib.redirect_stdout(io.StringIO()):
        assert master_gate.main(["--verify-published", str(pub)]) == 0
        # breach 3: the verdict is recomputed from the gated master, never read from the JSON
        junk_dir = Path(tempfile.mkdtemp(prefix="pfd_pub_junk_"))
        junk = junk_dir / "junk.mp4"
        sm.mux(sm.video(junk_dir / "v.mp4", 0.5, 64, 64, 30, lambda i, t: np.full((64, 64), 81, np.uint8)),
               sm.audio(junk_dir / "a.wav", "pink", lufs=-14.0, dur=0.5, seed=3), junk)
        forged = {"verdict": "VERIFIED", "exit": 0, "published_sha256": master_gate.sha256_file(junk)}
        (junk_dir / "junk.mp4.verdict.json").write_text(json.dumps(forged), encoding="utf-8")
        assert master_gate.main(["--verify-published", str(junk)]) == 2, "a hand-written verdict.json must not verify a junk mp4"
        (junk_dir / "junk.mp4.verdict.json").write_text(json.dumps({**real, "published_sha256": forged["published_sha256"]}),
                                                         encoding="utf-8")
        assert master_gate.main(["--verify-published", str(junk)]) == 2, "a junk mp4 is not a stream copy of the gated master"
        vj.write_text(json.dumps({**real, "rules_run": real["rules_run"][:-1]}), encoding="utf-8")
        assert master_gate.main(["--verify-published", str(pub)]) == 2, "a verdict.json that disagrees with the recomputed one"
        vj.write_text(json.dumps(real), encoding="utf-8")
        b = bytearray(pub.read_bytes())
        b[-10] ^= 0x01
        pub.write_bytes(bytes(b))
        assert master_gate.main(["--verify-published", str(pub)]) == 2
    print("[PASS] M4 gate side: a REJECTED master with --publish -> exit 1, DIR left empty; a VERIFIED master publishes with "
          "verdict.json and re-verifies by re-gating; a junk mp4 with a forged verdict.json, a verdict.json that disagrees with "
          "the recomputed one and an edited published file -> exit 2")


def test_cli_subprocess_positive() -> None:
    import subprocess
    out, work, _ = good_master()
    script = Path(master_gate.__file__)
    pr = subprocess.run([sys.executable, str(script), "--help"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                        timeout=60)
    assert pr.returncode == 0 and "--publish" in pr.stdout, pr.stderr[-300:]
    print("[PASS] CLI: master_gate.py --help answers with exit 0")


# ============================================================================================ gate panel fixes (breaches 1-19)
def test_track_derived_from_manifest() -> None:
    """Breach 1: the track comes from provenance. A Look S master gated with --track A is exit 2 (it would otherwise run only the
    4 Track A rules and publish); the same call without --track and with --track B reaches the full gate."""
    import contextlib
    m, w = _tampered("trk", _flat(lambda i, t: 231 if 60 <= i < 66 else 60))
    dest = Path(tempfile.mkdtemp(prefix="pfd_trk_")) / "out"
    code, doc = gate(m, w, "--track", "A", "--publish", str(dest))
    assert code == 2 and "Track B master" in doc.get("error", "") and not dest.exists(), (code, doc.get("error"))
    assert master_gate.derive_track(m, w) == "B"
    code, doc = gate(m, w, "--track", "B")
    assert code == 1 and doc["track"] == "B" and "R4b.flash_master" in rules_of(doc), (code, doc.get("findings"))
    with contextlib.redirect_stdout(io.StringIO()):
        assert master_gate.main(["--master", str(m), "--work", str(w), "--track", "A"]) == 2
    print("[PASS] breach 1: --track A on a Look S master -> exit 2, nothing published; the derived track B runs every rule")


def test_budget_capped_by_constant() -> None:
    """Breach 8: a caller's budget_s above BUDGET_S is ignored (look_s_render calling run(..., budget_s=3600) gets BUDGET_S)."""
    out, work, _ = good_master()
    with _harness.patched("scripts/tools/master_gate.py::BUDGET_S", 0.001):
        with _harness.patched("scripts/tools/master_gate.py::CHECK_MODULES", ("render_checks",)):
            doc, code = master_gate.run(out, work, budget_s=3600)
    assert code == 1 and any(f["rule"] == "G0.budget" for f in doc["findings"]), (code, doc["findings"])
    print("[PASS] G0.budget: run(budget_s=3600) with BUDGET_S 0.001 -> exit 1 G0.budget (the caller cannot raise the cap)")


def _raiser(exc: BaseException):
    def fn(ctx):
        raise exc
    return fn


def test_m8_timeout_and_memory_not_swallowed() -> None:
    """Breach 9: TimeoutExpired / TimeoutError / MemoryError raised inside a check are M8.internal_error, exit 1."""
    import subprocess
    import gate_api
    out, work, _ = good_master()
    for exc in (subprocess.TimeoutExpired("ffmpeg", 5), TimeoutError("decode"), MemoryError("oom")):
        chk = gate_api.Check(("R11a.luma_legal",), _raiser(exc))
        with _harness.patched("scripts/tools/master_gate.py::load_checks", lambda track, chk=chk: [chk]):
            with contextlib.redirect_stdout(io.StringIO()) as buf:
                code = master_gate.main(["--master", str(out), "--work", str(work)])
        doc = json.loads(buf.getvalue())
        assert code == 1 and any(f["rule"] == "M8.internal_error" and type(exc).__name__ in f["detail"] for f in doc["findings"]), \
            (type(exc).__name__, code, doc["findings"])
    print("[PASS] M8: TimeoutExpired, TimeoutError and MemoryError in a check -> exit 1 M8.internal_error (nothing is skipped)")


def test_stream_raw_timeout_is_an_error() -> None:
    """Breach 9: a decode killed by its timeout raises TimeoutError instead of returning a short, complete-looking stream."""
    try:
        list(rc.stream_raw(["sleep", "5"], 1000, timeout_s=0.3))
    except TimeoutError:
        print("[PASS] stream_raw: a decode that outlives its timeout raises TimeoutError")
        return
    raise AssertionError("a timed-out decode must raise TimeoutError")


def test_gate_modules_swallow_nothing() -> None:
    """Breach 9: no except handler of the gate modules may end in pass / continue / return-nothing (a swallowed error is a pass)."""
    import ast
    bad = []
    for rel in ("master_gate.py", "render_checks.py", "occupancy.py"):
        p = Path(master_gate.__file__).with_name(rel)
        for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ExceptHandler):
                body = node.body
                if len(body) == 1 and (isinstance(body[0], (ast.Pass, ast.Continue)) or
                                       (isinstance(body[0], ast.Return) and body[0].value is None)):
                    bad.append(f"{rel}:{node.lineno}")
                names = {n.id if isinstance(n, ast.Name) else n.attr for n in ast.walk(node.type)
                         if isinstance(n, (ast.Name, ast.Attribute))} if node.type is not None else set()
                if {"TimeoutExpired", "TimeoutError", "MemoryError"} & names and not any(
                        isinstance(b, (ast.Raise, ast.Assign, ast.Expr)) for b in body):
                    bad.append(f"{rel}:{node.lineno} (timeout / memory handler without an outcome)")
    assert not bad, bad
    print("[PASS] master_gate / render_checks / occupancy: no except handler swallows an error")


def test_y_stats_every_frame() -> None:
    """Breach 7: R11a / R4b decode and measure EVERY frame. y_stats equals an independent full decode on a master whose every
    frame differs, a one-frame luma patch on odd frame 31 is an R11a finding and a one-frame flash on odd frame 61 is an R4b one."""
    import subprocess

    def levels(i, t, f):
        g = np.full((H, W), 40 + (i * 13) % 120, np.uint8)
        if i == 31:
            g[100:164, 100:164] = 250
        return g
    m, w = _tampered("every", levels)
    ctx = _ctx(m, w)
    st = ctx.y_stats()
    cmd = ["ffmpeg", "-v", "error", "-i", str(m), "-map", "0:v:0", "-vf", "extractplanes=y", "-f", "rawvideo", "-pix_fmt", "gray", "-"]
    raw = subprocess.run(cmd, capture_output=True, timeout=300, check=True).stdout
    frames = np.frombuffer(raw, np.uint8).reshape(-1, H, W)
    assert len(frames) == ctx.n_frames == len(st["n_low"]), (len(frames), ctx.n_frames)
    want_hi = (frames > rc.LUMA_MAX).reshape(len(frames), -1).sum(1)
    want_lo = (frames < rc.LUMA_MIN).reshape(len(frames), -1).sum(1)
    assert (st["n_high"] == want_hi).all() and (st["n_low"] == want_lo).all(), "y_stats differs from an independent decode"
    assert (st["ymin"] == frames.reshape(len(frames), -1).min(1)).all() and (st["ymax"] == frames.reshape(len(frames), -1).max(1)).all()
    assert np.allclose(st["mean_full"], rc.to_full_range(frames.reshape(len(frames), -1).mean(1)), atol=0.02)
    assert any("frame 31" in f.detail for f in rc.check_luma_legal(ctx)), "the odd-frame luma patch was missed"
    m2, w2 = _tampered("everyflash", lambda i, t, f: np.full((H, W), 231 if i == 61 else 60, np.uint8))
    assert any(x.rule == "R4b.flash_master" for x in rc.check_flash_master(_ctx(m2, w2))), "the odd-frame flash was missed"
    print(f"[PASS] breach 7: y_stats == independent decode on {len(frames)} frames; a one-frame defect on odd frames 31 / 61 is caught")


def test_duplicate_overlay_ids_rejected() -> None:
    """Breach 18: the same plate twice (same id / same plate at the same time) is exit 2 at render and exit 2 at the gate."""
    d = Path(tempfile.mkdtemp(prefix="pfd_dup_"))
    plate = d / "plate.mov"
    ov = {"src": str(plate), "at": 0.1, "dur": 0.9, "cx": 540, "cy": 420, "orig_w": 900, "orig_h": 300, "id": "P1"}
    _, _, doc = build_master(d, overlays=[ov, dict(ov)], name="dup")
    assert doc["exit"] == 2 and "overlay #1 repeats id 'P1'" in json.dumps(doc), doc
    out, work, _ = good_master()
    d2 = Path(tempfile.mkdtemp(prefix="pfd_dup2_"))
    m, w = clone(work, out, d2)
    p = w / "gate" / "overlays_final.json"
    doc2 = json.loads(p.read_text(encoding="utf-8"))
    ovs = doc2["overlays"] if isinstance(doc2, dict) else doc2
    ovs[1]["id"] = ovs[0]["id"]
    p.write_text(json.dumps(doc2), encoding="utf-8")
    man = json.loads(render_manifest.sidecar_path(m).read_text(encoding="utf-8"))
    resign(m, w, overlays_sha256=render_manifest.sha256_file(p), plates=man["plates"])
    code, rep = gate(m, w)
    assert code == 2 and "repeats id" in rep.get("error", ""), (code, rep.get("error"))
    print("[PASS] breach 18: a duplicate overlay id -> look_s_render exit 2 and master_gate exit 2")


def test_expected_rules_run_or_rejected() -> None:
    """Breach 2: with the canonical check modules a ledger rule whose Check is missing is an M8.internal_error finding (exit 1), and
    rules_expected / rules_run are recorded."""
    import gate_api
    import rules_ledger
    out, work, _ = good_master()
    allchecks = [c for c in rc.CHECKS if "R1c.behind_subject_occlusion" not in c.rules]
    with _harness.patched("scripts/tools/master_gate.py::load_checks", lambda track: list(allchecks)):
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            code = master_gate.main(["--master", str(out), "--work", str(work)])
    doc = json.loads(buf.getvalue())
    missing = [f for f in doc["findings"] if f["rule"] == "M8.internal_error" and "R1c.behind_subject_occlusion" in f["detail"]]
    assert code == 1 and missing, (code, doc["findings"][:3])
    assert doc["rules_expected"] == master_gate.expected_rules(rules_ledger.load(), "B") and "R1c.behind_subject_occlusion" not in doc["rules_run"]
    assert gate_api.Check  # the Check type the modules export
    print("[PASS] breach 2: a dropped Check (R1c) is an M8.internal_error 'did not run' -> exit 1, rules_expected / rules_run recorded")


# ============================================================================================ Track A (run_director.sh -> master_gate --track A)
_TRACK_A = {}


def _track_a_fixture(name: str = "ok", lufs: float = -14.0, level_fn=None, **kw) -> tuple[Path, Path, Path]:
    """A Track A out dir as the compiler leaves it (tests/track_a_synth.py: Master_v95_60fps.mp4 1080x1920@60, pink noise at `lufs`,
    AAC 48 k stereo, mix.wav, compile_summary.json, the render manifest and compile report written by write_track_a, an A-roll
    of the same length that is the master's own picture and voice)."""
    import track_a_synth as ta
    return ta.build(name, lufs=lufs, level_fn=level_fn, **kw)


def _gate_a(master: Path, work: Path, aroll: Path | None, *extra: str) -> tuple[int, dict]:
    argv = ["--master", str(master), "--work", str(work), *extra] + (["--aroll", str(aroll)] if aroll else [])
    with contextlib.redirect_stdout(io.StringIO()) as buf:
        code = master_gate.main(argv)
    return code, json.loads(buf.getvalue())


def test_track_a_gate_positive_and_negatives() -> None:
    """Track A: a compiled master VERIFIES with exactly G0.binding, R3c, R4b, R11a, R9a; a flash (R4b), a -20 LUFS master (R3c),
    an A-roll with another voice (R9a), a missing compile report (cannot derive the track) and a Look S manifest with --track A are rejected."""
    master, work, aroll = _track_a_fixture("ok")
    code, doc = _gate_a(master, work, aroll, "--track", "A")
    assert code == 0 and doc["verdict"] == "VERIFIED" and doc["track"] == "A", (code, doc.get("error"), doc["findings"])
    assert set(doc["rules_run"]) == {"G0.binding", "G0.budget", "M8.gate_fail_closed", "R3c.master_loudness", "R4b.flash_master",
                                     "R11a.luma_legal", "R9a.audio_binding"}, doc["rules_run"]
    fm, fw, fa = _track_a_fixture("flash", level_fn=lambda i: 231 if 60 <= i < 66 else 120)
    code, doc = _gate_a(fm, fw, fa)
    assert code == 1 and "R4b.flash_master" in rules_of(doc), (code, doc["findings"])
    qm, qw, qa = _track_a_fixture("quiet", lufs=-20.0)
    code, doc = _gate_a(qm, qw, qa)
    assert code == 1 and "R3c.master_loudness" in rules_of(doc), (code, doc["findings"])
    vm, vw, va = _track_a_fixture("othervoice", mode="other_audio", aroll_seed=99)   # R9a on the Track A path (check_audio_binding)
    code, doc = _gate_a(vm, vw, va)
    assert code == 1 and "R9a.audio_binding" in rules_of(doc), (code, doc["findings"])
    code, doc = _gate_a(master, work, None)
    assert code == 0 and doc["verdict"] == "VERIFIED", "no --aroll: the compile's own (hash-verified) A-roll is bound"
    (work / "compile_report_v95.json").unlink()
    code, doc = _gate_a(master, work, aroll, "--track", "A")
    assert code == 2 and "Track A compile report" in doc.get("error", ""), (code, doc.get("error"))
    print("[PASS] Track A: VERIFIED with G0.binding / R3c / R4b / R11a / R9a only; flash, -20 LUFS, another A-roll voice, no compile "
          "report -> rejected")


def test_run_director_gates_track_a() -> None:
    """run_director.sh ends with master_gate --track A and fails the run on REJECTED (exit 1) / input (2) / WAIVED (3); a failing
    compiler never reaches the gate; a run without --out-dir cannot be gated and is exit 2. A stub interpreter stands in for python."""
    import os
    import subprocess
    sh = Path(master_gate.__file__).resolve().parents[1] / "run_director.sh"
    d = Path(tempfile.mkdtemp(prefix="pfd_rd_"))
    stub = d / "pybin"
    stub.write_text('#!/usr/bin/env bash\ncase "$1" in\n  *scene_graph_compiler.py) mkdir -p "$STUB_OUT"; : > "$STUB_OUT/Master_v95_60fps.mp4"; '
                    'exit "${STUB_COMPILER_RC:-0}" ;;\n  *master_gate.py) echo "$@" > "$STUB_LOG"; exit "${STUB_GATE_RC:-0}" ;;\nesac\nexit 99\n',
                    encoding="utf-8")
    stub.chmod(0o755)
    (d / "in.mp4").write_bytes(b"x")

    def run(rc_gate=0, rc_comp=0, with_out=True):
        env = {**os.environ, "FILMCRAFT_VENV_PYTHON": str(stub), "STUB_OUT": str(d / "out"), "STUB_LOG": str(d / "gate.args"),
               "STUB_GATE_RC": str(rc_gate), "STUB_COMPILER_RC": str(rc_comp)}
        (d / "gate.args").unlink(missing_ok=True)
        args = ["bash", str(sh), "--input", str(d / "in.mp4")] + (["--out-dir", str(d / "out")] if with_out else [])
        return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, env=env)
    ok = run()
    gate_args = (d / "gate.args").read_text(encoding="utf-8")
    assert ok.returncode == 0 and "--track A" in gate_args and f"--master {d / 'out'}/Master_v95_60fps.mp4" in gate_args, (ok, gate_args)
    assert f"--aroll {d / 'in.mp4'}" in gate_args, gate_args
    for rc in (1, 2, 3):
        r = run(rc_gate=rc)
        assert r.returncode == rc and "NOT deliverable" in r.stderr, (rc, r.returncode, r.stderr)
    r = run(rc_comp=3)
    assert r.returncode == 3 and not (d / "gate.args").exists(), "a failed compile must not reach (or pass) the gate"
    r = run(with_out=False)
    assert r.returncode == 2 and "NOT deliverable" in r.stderr and not (d / "gate.args").exists(), (r.returncode, r.stderr)
    print("[PASS] run_director.sh: ends with master_gate --track A --master OUT/Master_v95_60fps.mp4; gate exit 1 / 2 / 3 fails the run")


if __name__ == "__main__":
    raise SystemExit(_harness.main(globals()))
