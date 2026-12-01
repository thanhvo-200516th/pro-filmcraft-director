#!/usr/bin/env python3
"""Rendered-frame checks of master_gate (G1, SPEC 1.1-1.10). Exports CHECKS: list[gate_api.Check].

Every check takes the concrete master_gate.MasterContext and returns findings built by rules_ledger.report(); a check that
raises, times out or measures NaN becomes M8.internal_error in master_gate (fail closed). Measurements run on:
  the master Y plane   one sequential `extractplanes=y` decode (R11a luma legality, R4b flashes, R4a hook proxy)
  the plates           decoded exactly as compose draws them (fast_studio_compositor.overlay_geometry): R1a, R9b, R2a, R1c
  sampled master frames + cached grain-free segments + occupancy sidecars: G0.fidelity, R1b, R5b, R10a/b/c
Thresholds here are canonical code constants; presets/rules_ledger.json mirrors them (M1 / M5).
"""

from __future__ import annotations

import json
import math
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Iterator

import cv2
import numpy as np

_TOOLS = Path(__file__).resolve().parent
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

import fast_studio_compositor as fsc  # noqa: E402
import motion_gate as mg  # noqa: E402
import occupancy as occ  # noqa: E402
import rules_ledger  # noqa: E402
from gate_api import Check, Finding  # noqa: E402

SKILL_ROOT = _TOOLS.parent.parent
RECIPE_PRESET = SKILL_ROOT / "presets" / "studio_scene_recipe.json"
YUNET_MODEL = SKILL_ROOT / "data" / "face_detection_yunet_2023mar.onnx"
DECODE_TIMEOUT_S = 600

# ---- R1a / R1b / R1c
EXACT_OVERLAP_MAX_PX = 0
MEASURED_TOL_HALFRES_PX = 24          # [CAL]
GAP_EXTRA_PX = 8
FACE_DETECT_MIN_FRAC = 0.8
PRODUCT_NONE_AREA_FRAC_MAX = 0.02
CORE_ALPHA_MIN = 230
OCCLUSION_MAX_FRAC = 0.2
# ---- G0.fidelity
FIDELITY_BLUR_PX = 5
FIDELITY_DILATE_PX = 12
FIDELITY_BLOCK_PX = 16
FIDELITY_OUTSIDE_MAX = 6.0
FIDELITY_INK_P95_MAX = 10.0
DOUBLE_BAKE_NCC_MAX = 0.35
PRESENCE_MIN_LEVELS = 8
PRESENCE_MIN_FRAC = 0.6
VFX_MIN_CHECKED_SAMPLES = 2
# ---- R2a
CONTRAST_SETTLE_S = 0.3
CONTRAST_CUT_GUARD_S = 0.1
CONTRAST_RING_PX = (3, 9)
WORD_SPLIT_GAP_LH = 0.18
SMALL_TEXT_PX = 96
# ---- R4a
HOOK_WINDOW_S = 3.4
HOOK_MASK_MAX_FRAC = 0.30
HOOK_MASK_PAD_PX = 12
HOOK_PROXY_FPS = 30
HOOK_PROXY_SIZE = (270, 480)
# ---- R5b
BROLL_REUSE_TOL_S = 0
BROLL_SCAN_FPS = 30
BROLL_SCAN_LONG_SIDE = 480
# ---- R10a / R10c
ISLAND_LUMA_DIFF = 18
ISLAND_MIN_AREA_PX = 150
ISLAND_SCAN_HZ = 30
CARD_SPECK_MAX = 0
CARD_EDGE_SAMPLE_S = 0.2
# ---- R11a
LUMA_MIN = 16
LUMA_MAX = 235
LUMA_TOL_FRAC = 0.0

ALPHA_SCENES = tuple(sorted(occ.ALPHA_MODES)) + ("popout",)   # derived from SCENE_MODE_TABLE: a new alpha mode is scanned at once
MAX_FINDINGS_PER_RULE = 12


# ============================================================================================ decode helpers
def stream_raw(cmd: list[str], frame_bytes: int, timeout_s: float = DECODE_TIMEOUT_S) -> Iterator[bytes]:
    """Raw frames of an ffmpeg rawvideo pipe; ffmpeg is killed after timeout_s (TimeoutError, never a short decode that looks
    complete) and always reaped."""
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    fired = threading.Event()

    def _expire() -> None:
        fired.set()
        proc.kill()
    timer = threading.Timer(timeout_s, _expire)
    timer.start()
    err = b""
    try:
        while True:
            buf = proc.stdout.read(frame_bytes) if proc.stdout else b""
            if len(buf) < frame_bytes:
                break
            yield buf
    finally:
        timer.cancel()
        proc.kill()
        try:
            _, err = proc.communicate(timeout=10)
        except subprocess.TimeoutExpired as exc:
            raise TimeoutError(f"ffmpeg did not exit: {' '.join(cmd[:6])}") from exc
    if fired.is_set():
        raise TimeoutError(f"ffmpeg decode timed out after {timeout_s} s: {' '.join(cmd[:6])}")
    if proc.returncode not in (0, -9) and err:
        raise RuntimeError(f"ffmpeg failed ({proc.returncode}): {err.decode('utf-8', 'replace')[-300:]}")


def decode_rgba(src: str, w: int, h: int, fps: int) -> Iterator[np.ndarray]:
    """RGBA frames of a plate exactly as compose scales it (fps, bicubic scale to w x h)."""
    cmd = ["ffmpeg", "-v", "error", "-i", str(src), "-vf", f"fps={fps},scale={w}:{h}:flags=bicubic,format=rgba",
           "-f", "rawvideo", "-pix_fmt", "rgba", "-"]
    for buf in stream_raw(cmd, w * h * 4):
        yield np.frombuffer(buf, np.uint8).reshape(h, w, 4)


def _finite(name: str, v: float) -> float:
    if not math.isfinite(float(v)):
        raise ValueError(f"{name} is not finite ({v})")
    return float(v)


def _cap(findings: list[Finding]) -> list[Finding]:
    """At most MAX_FINDINGS_PER_RULE findings per rule (the first ones), plus one summary finding when cut."""
    out: list[Finding] = []
    seen: dict[str, int] = {}
    for f in findings:
        if f is None:
            continue
        seen[f.rule] = seen.get(f.rule, 0) + 1
        if seen[f.rule] <= MAX_FINDINGS_PER_RULE:
            out.append(f)
    for rule, n in seen.items():
        if n > MAX_FINDINGS_PER_RULE:
            out.append(rules_ledger.report(rule, False, f"... {n - MAX_FINDINGS_PER_RULE} more {rule} findings not listed"))
    return out


def _bbox(mask: np.ndarray, k: int = 1) -> tuple[int, int, int, int] | None:
    ys, xs = np.nonzero(mask)
    if not xs.size:
        return None
    return int(xs.min()) * k, int(ys.min()) * k, (int(xs.max()) + 1) * k, (int(ys.max()) + 1) * k


def to_full_range(y: np.ndarray) -> np.ndarray:
    """TV-range Y (16..235) -> full-range luma 0..255 float (motion_gate's units: its constants were set on full-range gray)."""
    return (np.asarray(y, np.float32) - 16.0) * (255.0 / 219.0)


# ============================================================================================ plate pass (shared)
def plate_schedule(n0: int, n1: int, fps: int, sampling: dict) -> list[int]:
    """Plate sample frames in [n0, n1]: plate_head_hz for the first plate_head_s, then plate_hz, plus first / last frame."""
    head_end = n0 + int(round(float(sampling["plate_head_s"]) * fps))
    s_head = max(1, int(round(fps / float(sampling["plate_head_hz"]))))
    s_body = max(1, int(round(fps / float(sampling["plate_hz"]))))
    out = set(range(n0, min(n1, head_end) + 1, s_head)) | set(range(head_end, n1 + 1, s_body)) | {n0, n1}
    return sorted(n for n in out if n0 <= n <= n1)


def plate_pass(ctx) -> list[dict]:
    """One decode per overlay (memoized on ctx.cache["plates"]): per drawn master frame n the half-res max-pooled visible-ink
    mask (packed), its pixel count and full-res ink bbox; plus the RGBA crops at the ledger sampling frames.
    Visible ink = plate alpha x opacity x alpha_mul > INK_ALPHA_MIN at plate frame k = floor(n - at * fps) (overlay framesync)."""
    if "plates" in ctx.cache:
        return ctx.cache["plates"]
    gear = fsc.RenderGear.master()
    fps, N = ctx.fps, ctx.n_frames
    out = []
    for i, ov in enumerate(ctx.overlays):
        geo = fsc.overlay_geometry(ov, gear)
        at, end = geo["at"], geo["end"]
        n0 = max(0, int(math.ceil(at * fps - 1e-6)))
        n1 = min(N - 1, int(math.floor(end * fps + 1e-6)))
        samples = set(plate_schedule(n0, n1, fps, ctx.sampling)) if n1 >= n0 else set()
        mul = float(geo["opacity"]) * float(geo["alpha_mul"])
        x, y, w, h = geo["x"], geo["y"], geo["w"], geo["h"]
        fx0, fy0, fx1, fy1 = max(0, x), max(0, y), min(occ.W, x + w), min(occ.H, y + h)
        rec: dict[str, Any] = {"i": i, "id": str(ov.get("id", Path(geo["src"]).name)), "geo": geo, "n0": n0, "n1": n1,
                               "masks": {}, "ink_px": {}, "ink_bbox": {}, "samples": {}, "frames_decoded": 0,
                               "clip": (fx0, fy0, fx1, fy1)}
        frames = {}
        if n1 >= n0 and fx1 > fx0 and fy1 > fy0:
            ks = {n: int(math.floor(n - at * fps + 1e-6)) for n in range(n0, n1 + 1)}
            for k, rgba in enumerate(decode_rgba(geo["src"], w, h, fps)):
                frames[k] = rgba
                if k >= max(ks.values()):
                    break
            rec["frames_decoded"] = len(frames)
            for n, k in ks.items():
                if k < 0 or k not in frames:   # eof_action=pass: no plate after its last frame
                    continue
                rgba = frames[k]
                crop = rgba[fy0 - y:fy1 - y, fx0 - x:fx1 - x]
                a_eff = crop[..., 3].astype(np.float32) * mul
                ink = a_eff > occ.INK_ALPHA_MIN
                full = np.zeros((occ.H, occ.W), bool)
                full[fy0:fy1, fx0:fx1] = ink
                pooled = occ.maxpool_half(full)
                rec["masks"][n] = np.packbits(pooled)
                rec["ink_px"][n] = int(ink.sum())
                bb = _bbox(ink)
                rec["ink_bbox"][n] = None if bb is None else (bb[0] + fx0, bb[1] + fy0, bb[2] + fx0, bb[3] + fy0)
                if n in samples:
                    rec["samples"][n] = {"rgb": crop[..., :3].copy(), "a": np.clip(a_eff, 0, 255).astype(np.uint8)}
        frames.clear()
        out.append(rec)
    ctx.cache["plates"] = out
    return out


def unpack_half(packed: np.ndarray) -> np.ndarray:
    return np.unpackbits(packed, count=occ.HALF_H * occ.HALF_W).astype(bool).reshape(occ.HALF_H, occ.HALF_W)


def _layer_names(bits: int) -> list[str]:
    return [k for k, v in occ.LAYERS.items() if bits & v]


# ============================================================================================ R11a / R4b / R4a (one Y decode)
def check_luma_legal(ctx) -> list[Finding]:
    """R11a: 0 px outside LUMA_MIN..LUMA_MAX on every decoded frame (Y plane, bit-exact) and color_range=tv."""
    st = ctx.y_stats()
    out = []
    v = ctx.video_stream()
    out.append(rules_ledger.report("R11a.luma_legal", v.get("color_range") == "tv",
                                   f"master color_range is {v.get('color_range')!r}, not 'tv'"))
    tol = int(math.floor(LUMA_TOL_FRAC * ctx.width * ctx.height))
    bad = np.nonzero((st["n_low"] + st["n_high"]) > tol)[0]
    for n in bad[:MAX_FINDINGS_PER_RULE]:
        out.append(rules_ledger.report(
            "R11a.luma_legal", False,
            f"frame {n}: {int(st['n_low'][n])} px below Y {LUMA_MIN}, {int(st['n_high'][n])} px above Y {LUMA_MAX} "
            f"(Y {int(st['ymin'][n])}..{int(st['ymax'][n])})", t=round(n / ctx.fps, 4),
            value=float(st["n_low"][n] + st["n_high"][n]), limit=float(tol)))
    if bad.size > MAX_FINDINGS_PER_RULE:
        out.append(rules_ledger.report("R11a.luma_legal", False, f"{bad.size} frames out of legal range in total"))
    return [f for f in out if f]


def flash_events(mean_full: np.ndarray, fps: int) -> dict[str, Any]:
    """R4b measurement on the per-frame mean luma (full-range units): max frame mean, the bright runs above the cap that are
    not held (< FLASH_HELD_MIN_S) and the max flashes per 1 s window."""
    series = [(i / fps, float(v)) for i, v in enumerate(mean_full)]
    above = mean_full > mg.FLASH_LUMA_CAP
    runs, i = [], 0
    while i < len(above):
        if above[i]:
            j = i
            while j + 1 < len(above) and above[j + 1]:
                j += 1
            runs.append((i, j))
            i = j + 1
        else:
            i += 1
    short = [(a, b) for a, b in runs if (b - a + 1) / fps < mg.FLASH_HELD_MIN_S]
    tr = mg._transitions(series, mg.FLASH_SWING)
    per_s = max((sum(1 for u, _, _ in tr if t <= u < t + 1.0 - 1e-9) // 2 for t, _, _ in tr), default=0)
    return {"max_frame_mean": float(mean_full.max()) if mean_full.size else 0.0, "short_bright_runs": short,
            "max_flashes_per_s": int(per_s)}


def check_flash_master(ctx) -> list[Finding]:
    """R4b: every frame mean luma <= FLASH_LUMA_CAP unless it belongs to a held bright scene (>= FLASH_HELD_MIN_S above the cap);
    <= MAX_FLASHES_PER_S flashes in any 1 s window."""
    st = ctx.y_stats()
    ev = flash_events(st["mean_full"], ctx.fps)
    out = []
    for a, b in ev["short_bright_runs"][:MAX_FINDINGS_PER_RULE]:
        peak = float(st["mean_full"][a:b + 1].max())
        out.append(rules_ledger.report(
            "R4b.flash_master", False, f"frames {a}-{b}: mean luma {peak:.1f} > {mg.FLASH_LUMA_CAP:.0f} for "
            f"{(b - a + 1) / ctx.fps:.3f} s (< {mg.FLASH_HELD_MIN_S} s held)", t=round(a / ctx.fps, 4), value=round(peak, 2),
            limit=float(mg.FLASH_LUMA_CAP)))
    out.append(rules_ledger.report("R4b.flash_master", ev["max_flashes_per_s"] <= mg.MAX_FLASHES_PER_S,
                                   f"{ev['max_flashes_per_s']} flashes in 1 s > {mg.MAX_FLASHES_PER_S} (WCAG 2.3.1)",
                                   value=float(ev["max_flashes_per_s"]), limit=float(mg.MAX_FLASHES_PER_S)))
    ctx.metrics["R4b"] = {"max_frame_mean": round(ev["max_frame_mean"], 2), "max_flashes_per_s": ev["max_flashes_per_s"]}
    return [f for f in out if f]


def hook_mask_rects(ctx) -> tuple[list[tuple[float, float, float, float]], float]:
    """R4a mask: the PiP rects of the H / A2 scenes inside the hook window, padded HOOK_MASK_PAD_PX, as frame fractions;
    plus the union's share of the frame."""
    rects = []
    for sc in ctx.scene_rows:
        if sc["t0"] < HOOK_WINDOW_S and occ.pip_rect(sc):
            x0, y0, x1, y1 = occ._clip(occ._grow(occ.pip_rect(sc), HOOK_MASK_PAD_PX))
            rects.append((x0 / occ.W, y0 / occ.H, x1 / occ.W, y1 / occ.H))
    rects = sorted(set(rects))
    m = np.zeros((occ.H, occ.W), bool)
    for x0, y0, x1, y1 in rects:
        m[int(round(y0 * occ.H)):int(round(y1 * occ.H)), int(round(x0 * occ.W)):int(round(x1 * occ.W))] = True
    return rects, float(m.mean())


def check_hook_motion(ctx) -> list[Finding]:
    """R4a: master 0..HOOK_WINDOW_S, 30 fps 270x480 proxy, derived PiP mask: masked mean diff >= MIN_MEAN_DIFF and no static run
    > STATIC_MAX_S; the grain-free segment frames of the same window must have no static run > STATIC_MAX_S either."""
    rects, frac = hook_mask_rects(ctx)
    out = [rules_ledger.report("R4a.hook_motion_master", frac <= HOOK_MASK_MAX_FRAC,
                               f"hook mask covers {frac:.1%} of the frame > {HOOK_MASK_MAX_FRAC:.0%}", value=round(frac, 4),
                               limit=HOOK_MASK_MAX_FRAC)]
    proxy = ctx.y_stats()["hook_proxy"]
    res = mg.check_motion([f for _, f in proxy], mask_rects=rects, t0=0.0, t1=HOOK_WINDOW_S, fps=HOOK_PROXY_FPS,
                          size=HOOK_PROXY_SIZE)
    ctx.metrics["R4a"] = {k: res.get(k) for k in ("mean", "max_static_run_s", "samples")}
    for e in res["errors"]:
        out.append(rules_ledger.report("R4a.hook_motion_master", False, f"master hook: {e}", value=res.get("mean"),
                                       limit=mg.MIN_MEAN_DIFF))
    seg = []
    step = max(1, ctx.fps // HOOK_PROXY_FPS)
    for sc in ctx.scene_rows:
        if sc["t0"] >= HOOK_WINDOW_S:
            continue
        idx = list(range(sc["f0"], min(sc["f1"], int(round(HOOK_WINDOW_S * ctx.fps)) + 1), step))
        fr = ctx.segment_frames(sc["id"], idx)
        seg += [cv2.resize(cv2.cvtColor(fr[n], cv2.COLOR_BGR2GRAY), HOOK_PROXY_SIZE, interpolation=cv2.INTER_AREA) for n in idx]
    if seg:
        series = mg.bg_diff_series(seg, fps=HOOK_PROXY_FPS, size=HOOK_PROXY_SIZE, mask_rects=rects)
        runs = mg.static_runs(series, mg.STATIC_DIFF, mg.STATIC_MAX_S, fps=HOOK_PROXY_FPS)
        for a, b in runs:
            out.append(rules_ledger.report("R4a.hook_motion_master", False,
                                           f"grain-free segment frames are static {a:.2f}-{b:.2f} s (> {mg.STATIC_MAX_S} s): "
                                           "compose grain must not hide a frozen hook background", t=round(a, 3),
                                           value=round(b - a, 3), limit=mg.STATIC_MAX_S))
    return [f for f in out if f]


# ============================================================================================ R1a exact clearance
def exact_hit(ink_half: np.ndarray, exact: np.ndarray) -> tuple[int, int, tuple[int, int, int, int] | None]:
    """R1a measurement of one frame: (half-res px of visible ink on any exact layer, the OR of the layer bits hit, bbox of the hit)."""
    hit = np.asarray(ink_half, bool) & (np.asarray(exact) != 0)
    c = int(hit.sum())
    return c, (int(np.bitwise_or.reduce(np.asarray(exact)[hit])) if c else 0), _bbox(hit, 2)


def check_text_clear_exact(ctx) -> list[Finding]:
    """R1a: visible plate ink has 0 px (EXACT_OVERLAP_MAX_PX) overlap with the exact layers (PiP + 24 px, numeral glyph + 16 px,
    card edge band, outside SAFE_ZONE) on every master frame at 60 Hz (half-res max-pooled ink AND the occupancy bitfield)."""
    out = []
    for rec in plate_pass(ctx):
        worst = None
        for n, packed in rec["masks"].items():
            sc = ctx.scene_at(n)
            exact = ctx.sidecar(sc["id"])["exact"]
            c, bits, bb = exact_hit(unpack_half(packed), exact)
            if c > EXACT_OVERLAP_MAX_PX and (worst is None or c > worst[1]):
                worst = (n, c, bits, bb, sc["id"])
        if worst:
            n, c, bits, bb, sid = worst
            out.append(rules_ledger.report(
                "R1a.text_clear_exact", False, f"plate {rec['id']} ink overlaps {'+'.join(_layer_names(bits))} by {c} half-res px "
                f"at frame {n} (scene {sid})", t=round(n / ctx.fps, 4), scene=sid, value=float(c),
                limit=float(EXACT_OVERLAP_MAX_PX), bbox=bb))
    return _cap(out)


# ============================================================================================ R9b ink reconciliation
def min_text_px() -> int:
    import web_plate_builder as wpb   # canonical MIN_OVERLAY_FONT_PX (G2)
    return int(wpb.MIN_OVERLAY_FONT_PX)


def check_ink_reconciliation(ctx) -> list[Finding]:
    """R9b: every plate in overlays_final has visible ink; every plan beat (summary `beats`, else every overlay window) has
    plate ink >= MIN_OVERLAY_FONT_PX tall inside its window."""
    lim = min_text_px()
    out = []
    recs = plate_pass(ctx)
    for rec in recs:
        total = sum(rec["ink_px"].values())
        out.append(rules_ledger.report("R9b.ink_reconciliation", total > 0,
                                       f"plate {rec['id']} has no visible ink on the master (fully transparent, off frame or past "
                                       "its last frame)", t=rec["geo"]["at"], value=float(total), limit=1.0))
    beats = ctx.summary.get("beats") or [{"id": r["id"], "t0": r["geo"]["at"], "t1": r["geo"]["end"]} for r in recs]
    for b in beats:
        f0, f1 = int(math.ceil(float(b["t0"]) * ctx.fps - 1e-6)), int(math.floor(float(b["t1"]) * ctx.fps + 1e-6))
        tall = max((bb[3] - bb[1] for rec in recs for n, bb in rec["ink_bbox"].items() if bb and f0 <= n <= f1), default=0)
        out.append(rules_ledger.report("R9b.ink_reconciliation", tall >= lim,
                                       f"beat {b.get('id')} ({float(b['t0']):.2f}-{float(b['t1']):.2f} s): tallest plate ink "
                                       f"{tall} px < {lim} px", t=float(b["t0"]), value=float(tall), limit=float(lim)))
    return _cap(out)


# ============================================================================================ G0.fidelity
def _luma(bgr: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)


def _block_means(diff: np.ndarray, valid: np.ndarray, block: int) -> np.ndarray:
    h, w = diff.shape
    hh, ww = h - h % block, w - w % block
    d = (diff * valid)[:hh, :ww].reshape(hh // block, block, ww // block, block).sum(axis=(1, 3))
    c = valid[:hh, :ww].reshape(hh // block, block, ww // block, block).sum(axis=(1, 3))
    return np.where(c > 0, d / np.maximum(c, 1), np.nan)


def sobel_ncc(a: np.ndarray, b: np.ndarray) -> float:
    """Normalized cross-correlation of the Sobel magnitudes of two same-size gray images (0 when either is flat)."""
    def mag(x):
        x = np.asarray(x, np.float32)
        return cv2.magnitude(cv2.Sobel(x, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(x, cv2.CV_32F, 0, 1, ksize=3))
    ma, mb = mag(a), mag(b)
    ma, mb = ma - ma.mean(), mb - mb.mean()
    den = float(np.sqrt((ma * ma).sum() * (mb * mb).sum()))
    return float((ma * mb).sum() / den) if den > 1e-6 else 0.0


def _vfx_windows(ctx) -> list[tuple[float, float]]:
    return [(float(v["at"]), float(v["at"]) + float(v["dur"])) for v in ctx.summary.get("screen_vfx") or []]


def fidelity_samples(ctx) -> list[int]:
    """Plate samples + 3 frames per scene + the cut offsets of every cut."""
    s = {n for rec in plate_pass(ctx) for n in rec["samples"]}
    for sc in ctx.scene_rows:
        s |= {sc["f0"] + 2, (sc["f0"] + sc["f1"]) // 2, sc["f1"] - 3}
        if sc["f0"] > 0:
            s |= {sc["f0"] + o for o in ctx.sampling["cut_offsets"]}
    return sorted(n for n in s if 0 <= n < ctx.n_frames)


def composite_plates(seg_bgr: np.ndarray, n: int, recs: list[dict]) -> tuple[np.ndarray, np.ndarray, list[dict]]:
    """Segment frame + every plate sampled at n (normal blend, behind plates first, list order) -> (recon BGR float, full-res ink
    mask, active plate records)."""
    out = seg_bgr.astype(np.float32)
    ink = np.zeros(seg_bgr.shape[:2], bool)
    active = [r for r in recs if n in r["samples"]]
    for r in sorted(active, key=lambda r: (not r["geo"]["behind_subject"], r["i"])):
        x0, y0, x1, y1 = r["clip"]
        s = r["samples"][n]
        a = s["a"].astype(np.float32)[..., None] / 255.0
        out[y0:y1, x0:x1] = out[y0:y1, x0:x1] * (1.0 - a) + s["rgb"][..., ::-1].astype(np.float32) * a
        ink[y0:y1, x0:x1] |= s["a"] > occ.INK_ALPHA_MIN
    return out, ink, active


def check_fidelity(ctx) -> list[Finding]:
    """G0.fidelity: master == cached segment + plates (overlay_geometry) at every sample: outside the dilated ink, max 16x16 block
    mean |dY| <= 6.0 after a 5x5 blur; inside settled ink cores block p95 <= 10.0; no double bake (Sobel NCC segment vs plate
    alpha <= 0.35); every plate present (>= 8 levels on >= 60 % of its core). Screen-VFX samples are skipped while their scene
    keeps >= 2 checked samples."""
    recs = plate_pass(ctx)
    vfx = _vfx_windows(ctx)
    checked: dict[str, int] = {}
    skipped: dict[str, int] = {}
    out = []
    worst_out = 0.0
    samples = fidelity_samples(ctx)
    for chunk in [samples[i:i + 24] for i in range(0, len(samples), 24)]:
        masters = ctx.sample_frames(chunk, half=False)
        by_scene: dict[str, list[int]] = {}
        for n in chunk:
            by_scene.setdefault(ctx.scene_at(n)["id"], []).append(n)
        segs = {}
        for sid, ns in by_scene.items():
            segs.update(ctx.segment_frames(sid, ns))
        for n in chunk:
            sid, t = ctx.scene_at(n)["id"], n / ctx.fps
            if any(a - 1e-9 <= t <= b + 1e-9 for a, b in vfx):
                skipped[sid] = skipped.get(sid, 0) + 1
                continue
            checked[sid] = checked.get(sid, 0) + 1
            recon, ink, active = composite_plates(segs[n], n, recs)
            ym, yr = _luma(masters[n]), _luma(np.clip(recon + 0.5, 0, 255).astype(np.uint8))
            k = (FIDELITY_BLUR_PX, FIDELITY_BLUR_PX)
            diff = np.abs(cv2.blur(ym, k) - cv2.blur(yr, k))
            outside = ~occ.dilate(ink, FIDELITY_DILATE_PX)
            bm = _block_means(diff, outside.astype(np.float32), FIDELITY_BLOCK_PX)
            mx = float(np.nanmax(bm)) if np.isfinite(bm).any() else 0.0
            worst_out = max(worst_out, mx)
            if mx > FIDELITY_OUTSIDE_MAX:
                yy, xx = np.unravel_index(int(np.nanargmax(bm)), bm.shape)
                B = FIDELITY_BLOCK_PX
                out.append(rules_ledger.report("G0.fidelity", False,
                                               f"frame {n}: master differs from segment + plates outside the ink (block mean |dY| "
                                               f"{mx:.1f} > {FIDELITY_OUTSIDE_MAX}): text burned in elsewhere, wrong segment or a "
                                               "missing stage", t=round(t, 4), scene=sid, value=round(mx, 2),
                                               limit=FIDELITY_OUTSIDE_MAX, bbox=(xx * B, yy * B, xx * B + B, yy * B + B)))
            seg_y = _luma(segs[n])
            for r in active:
                if t < r["geo"]["at"] + CONTRAST_SETTLE_S:
                    continue
                x0, y0, x1, y1 = r["clip"]
                core = r["samples"][n]["a"] >= CORE_ALPHA_MIN
                if core.sum() < 16:
                    continue
                full_core = np.zeros(ink.shape, bool)
                full_core[y0:y1, x0:x1] = core
                bi = _block_means(diff, full_core.astype(np.float32), FIDELITY_BLOCK_PX)
                vals = bi[np.isfinite(bi)]
                p95 = float(np.percentile(vals, 95)) if vals.size else 0.0
                if p95 > FIDELITY_INK_P95_MAX:
                    out.append(rules_ledger.report("G0.fidelity", False,
                                                   f"frame {n}: plate {r['id']} ink differs from its placed plate (block p95 |dY| "
                                                   f"{p95:.1f} > {FIDELITY_INK_P95_MAX}): moved / rescaled plate", t=round(t, 4),
                                                   scene=sid, value=round(p95, 2), limit=FIDELITY_INK_P95_MAX,
                                                   bbox=(x0, y0, x1, y1)))
                ncc = sobel_ncc(seg_y[y0:y1, x0:x1], r["samples"][n]["a"])
                if ncc > DOUBLE_BAKE_NCC_MAX:
                    out.append(rules_ledger.report("G0.fidelity", False,
                                                   f"frame {n}: plate {r['id']} is already baked into the segment (Sobel NCC "
                                                   f"{ncc:.2f} > {DOUBLE_BAKE_NCC_MAX})", t=round(t, 4), scene=sid,
                                                   value=round(ncc, 3), limit=DOUBLE_BAKE_NCC_MAX, bbox=(x0, y0, x1, y1)))
                res = np.abs(ym[y0:y1, x0:x1] - seg_y[y0:y1, x0:x1])[core]
                frac = float((res >= PRESENCE_MIN_LEVELS).mean())
                if frac < PRESENCE_MIN_FRAC:
                    out.append(rules_ledger.report("G0.fidelity", False,
                                                   f"frame {n}: plate {r['id']} is not visibly present ({frac:.0%} of its core "
                                                   f">= {PRESENCE_MIN_LEVELS} levels off the segment < {PRESENCE_MIN_FRAC:.0%})",
                                                   t=round(t, 4), scene=sid, value=round(frac, 3), limit=PRESENCE_MIN_FRAC,
                                                   bbox=(x0, y0, x1, y1)))
    for sid, k in skipped.items():
        out.append(rules_ledger.report("G0.fidelity", checked.get(sid, 0) >= VFX_MIN_CHECKED_SAMPLES,
                                       f"scene {sid}: {k} screen-VFX samples skipped and only {checked.get(sid, 0)} checked "
                                       f"(< {VFX_MIN_CHECKED_SAMPLES}): fidelity unmeasured", scene=sid))
    ctx.metrics["G0.fidelity"] = {"samples": len(samples), "max_outside_block": round(worst_out, 2)}
    return _cap(out)


# ============================================================================================ R2a contrast
def contrast_thresholds() -> tuple[float, float]:
    """(min, warn) contrast ratio: presets/studio_scene_recipe.json pacing.motion (studio_recipe.check_text_legibility defaults)."""
    doc = json.loads(RECIPE_PRESET.read_text(encoding="utf-8"))
    mo = doc.get("pacing", {}).get("motion", {})
    return float(mo.get("min_contrast_ratio", 3.0)), float(mo.get("warn_contrast_ratio", 4.5))


def rel_luminance(bgr: np.ndarray) -> np.ndarray:
    """WCAG relative luminance (sRGB -> linear, BT.709 weights) of BGR uint8 pixels (N x 3 or H x W x 3)."""
    c = np.asarray(bgr, np.float64) / 255.0
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return 0.0722 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.2126 * lin[..., 2]


def split_words(core: np.ndarray) -> list[tuple[np.ndarray, int]]:
    """Word masks of a plate core (alpha >= CORE_ALPHA_MIN, eroded 1 px): text lines from the row projection, words split at column
    gaps >= WORD_SPLIT_GAP_LH x line height. -> [(word mask, line height px)]."""
    core = cv2.erode(core.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    rows = core.any(axis=1)
    out = []
    y = 0
    while y < rows.size:
        if not rows[y]:
            y += 1
            continue
        y1 = y
        while y1 + 1 < rows.size and rows[y1 + 1]:
            y1 += 1
        band = core[y:y1 + 1]
        lh = y1 - y + 1
        cols = band.any(axis=0)
        gap_min = max(1, int(math.ceil(WORD_SPLIT_GAP_LH * lh)))
        xs = np.nonzero(cols)[0]
        start = prev = int(xs[0])
        for x in [*xs[1:].tolist(), None]:
            if x is None or x - prev - 1 >= gap_min:
                m = np.zeros_like(core)
                m[y:y1 + 1, start:prev + 1] = band[:, start:prev + 1]
                out.append((m, lh))
                if x is not None:
                    start = x
            if x is not None:
                prev = x
        y = y1 + 1
    return out


def word_contrast(master_crop: np.ndarray, word: np.ndarray, all_cores: np.ndarray) -> float:
    lo, hi = CONTRAST_RING_PX
    ring = occ.dilate(word, hi) & ~occ.dilate(word, lo) & ~all_cores
    if word.sum() == 0 or ring.sum() == 0:
        raise ValueError("word core or ring is empty")
    lt = float(np.median(rel_luminance(master_crop[word])))
    lb = float(np.median(rel_luminance(master_crop[ring])))
    return (max(lt, lb) + 0.05) / (min(lt, lb) + 0.05)


def word_contrasts(master_crop: np.ndarray, core: np.ndarray, all_cores: np.ndarray) -> list[tuple[int, float, int, tuple | None]]:
    """R2a measurement of one plate sample: [(word index, contrast ratio, line height px, word bbox)] for every word of the plate
    `core` (bool, same shape as the master crop); `all_cores` = every plate's core on that frame (excluded from the ring)."""
    out = []
    for wi, (word, lh) in enumerate(split_words(core)):
        if word.sum() < 4:
            continue
        out.append((wi, _finite("contrast ratio", word_contrast(master_crop, word, all_cores)), lh, _bbox(word)))
    return out


def _cut_times(ctx) -> list[float]:
    return [sc["t0"] for sc in ctx.scene_rows if sc["f0"] > 0]


def check_contrast(ctx) -> list[Finding]:
    """R2a: every word of every plate reaches CR >= min_contrast_ratio on every settled sample (>= 0.3 s after the plate starts,
    not within 0.1 s after a cut), text = median core luminance, background = median of the 3-9 px ring on the master; CR <
    warn_contrast_ratio for a word < SMALL_TEXT_PX tall is advisory."""
    cr_min, cr_warn = contrast_thresholds()
    cuts = _cut_times(ctx)
    recs = plate_pass(ctx)
    out = []
    worst = {}
    for rec in recs:
        ns = [n for n in sorted(rec["samples"]) if n / ctx.fps >= rec["geo"]["at"] + CONTRAST_SETTLE_S - 1e-9
              and not any(c - 1e-9 <= n / ctx.fps < c + CONTRAST_CUT_GUARD_S for c in cuts)]
        if not ns:
            continue
        masters = ctx.sample_frames(ns, half=False)
        x0, y0, x1, y1 = rec["clip"]
        for n in ns:
            crop = masters[n][y0:y1, x0:x1]
            all_cores = np.zeros((occ.H, occ.W), bool)
            for r in recs:
                if n in r["samples"]:
                    a, b, c, d = r["clip"]
                    all_cores[b:d, a:c] |= r["samples"][n]["a"] >= CORE_ALPHA_MIN
            cores = all_cores[y0:y1, x0:x1]
            for wi, cr, lh, bb in word_contrasts(crop, rec["samples"][n]["a"] >= CORE_ALPHA_MIN, cores):
                key = (rec["id"], wi)
                if key in worst and worst[key][0] <= cr:
                    continue
                worst[key] = (cr, n, lh, bb)
    for (pid, wi), (cr, n, lh, bb) in worst.items():
        box = (bb[0] + recs_by_id(recs, pid)["clip"][0], bb[1] + recs_by_id(recs, pid)["clip"][1],
               bb[2] + recs_by_id(recs, pid)["clip"][0], bb[3] + recs_by_id(recs, pid)["clip"][1]) if bb else None
        if cr < cr_min:
            out.append(rules_ledger.report("R2a.contrast_rendered", False,
                                           f"plate {pid} word {wi}: contrast {cr:.2f}:1 < {cr_min}:1 on the master at frame {n}",
                                           t=round(n / ctx.fps, 4), value=round(cr, 3), limit=cr_min, bbox=box))
        elif cr < cr_warn and lh < SMALL_TEXT_PX:
            out.append(rules_ledger.report("R2a.contrast_rendered", False,
                                           f"plate {pid} word {wi}: contrast {cr:.2f}:1 < {cr_warn}:1 for {lh} px text "
                                           f"(< {SMALL_TEXT_PX} px, advisory until Q6)", t=round(n / ctx.fps, 4), value=round(cr, 3),
                                           limit=cr_warn, bbox=box, severity="advisory"))
    ctx.metrics["R2a"] = {"words": len(worst), "min_cr": round(min((v[0] for v in worst.values()), default=0.0), 3)}
    return _cap(out)


def recs_by_id(recs: list[dict], pid: str) -> dict:
    return next(r for r in recs if r["id"] == pid)


# ============================================================================================ R1b measured clearance (detectors)
def detect_faces(bgr: np.ndarray) -> list[tuple[int, int, int, int]]:
    """YuNet face boxes (x0, y0, x1, y1) on a BGR frame. A missing model raises (fail closed)."""
    if not YUNET_MODEL.is_file() or not hasattr(cv2, "FaceDetectorYN"):
        raise FileNotFoundError(f"YuNet model / cv2.FaceDetectorYN unavailable: {YUNET_MODEL}")
    h, w = bgr.shape[:2]
    det = cv2.FaceDetectorYN.create(str(YUNET_MODEL), "", (w, h), 0.6, 0.3, 20)
    _, faces = det.detect(bgr)
    return [(int(f[0]), int(f[1]), int(f[0] + f[2]), int(f[1] + f[3])) for f in (faces if faces is not None else [])]


def product_alpha(bgr: np.ndarray) -> np.ndarray:
    """u2netp saliency alpha (uint8) of a BGR frame; raises when the model is missing (fail closed, no luma fallback)."""
    model = Path.home() / ".rembg/models/u2netp/u2netp.onnx"
    if not model.is_file():
        raise FileNotFoundError(f"u2netp model missing: {model}")
    return fsc.predict_u2netp_alpha_u8(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))


def paint_out(bgr: np.ndarray, rect) -> np.ndarray:
    """The frame with `rect` filled by the median colour of a 24 px ring around it (PiP painted out)."""
    out = bgr.copy()
    if rect is None:
        return out
    x0, y0, x1, y1 = rect
    ring = occ._box_mask(occ._grow(rect, 24)) & ~occ._box_mask(rect)
    out[y0:y1, x0:x1] = np.median(bgr[ring], axis=0).astype(np.uint8)
    return out


def _layer_at(samples: list[tuple[int, np.ndarray]], n: int, shift_px: dict, memo: dict | None = None) -> np.ndarray:
    """Layer mask at master frame n: the sample itself, or the union of the bracketing samples dilated by their displacement + 8
    (half-res masks: the full-res margin is halved). `memo` caches one mask per bracket."""
    exact = [m for k, m in samples if k == n]
    if exact:
        return exact[0]
    before = [(k, m) for k, m in samples if k < n]
    after = [(k, m) for k, m in samples if k > n]
    pair = [x for x in (before[-1] if before else None, after[0] if after else None) if x is not None]
    key = tuple(k for k, _ in pair)
    if memo is not None and key in memo:
        return memo[key]
    u = np.zeros_like(samples[0][1])
    for _, m in pair:
        u |= m
    gap = shift_px.get((pair[0][0], pair[-1][0]), 0)
    out = occ.dilate(u, int(math.ceil((gap + GAP_EXTRA_PX) / 2.0)))
    if memo is not None:
        memo[key] = out
    return out


def _displacement(a: np.ndarray, b: np.ndarray) -> float:
    ba, bb = _bbox(a, 2), _bbox(b, 2)
    if ba is None or bb is None:
        return 0.0
    return float(max(abs(p - q) for p, q in zip(ba, bb)))


def face_layer_at(frame: np.ndarray) -> tuple[np.ndarray, bool]:
    """FACE half-res mask of one segment frame (BGR, full res): every YuNet box expanded by occupancy.expand_face; and whether a
    face was found."""
    boxes = detect_faces(frame)
    m = np.zeros((occ.H, occ.W), bool)
    for b in boxes:
        m |= occ._box_mask(occ.expand_face(b))
    return occ.maxpool_half(m), bool(boxes)


def product_layers_at(frame: np.ndarray, sc: dict) -> tuple[np.ndarray, np.ndarray]:
    """PRODUCT / PRODUCT_TOP half-res masks of one segment frame (BGR, full res, no plates): u2netp saliency outside the PiP,
    the scene's declared product_box, the top PRODUCT_TOP_FRAC of the product, each dilated at half res. Fails closed
    (Unmeasurable) on a product:none scene that has a salient object, or product:true without a mask."""
    declared = sc.get("product_box")
    a = product_alpha(paint_out(frame, occ.pip_rect(sc)))
    m = a >= occ.PRODUCT_ALPHA_MIN
    area = float(m.mean())
    if sc.get("product") is False or sc.get("product") == "none":
        if area >= PRODUCT_NONE_AREA_FRAC_MAX:
            raise_unmeasurable(sc, f"product:none but u2netp finds {area:.1%} of the frame salient")
        m = np.zeros_like(m)
    if sc.get("product") is True and not m.any() and not declared:
        raise_unmeasurable(sc, "product:true but no product mask")
    if declared:
        m |= occ._box_mask([int(v) for v in declared])
    tm = np.zeros_like(m)
    ys = np.nonzero(m.any(axis=1))[0]
    if ys.size:
        y_cut = ys[0] + int(math.ceil(occ.PRODUCT_TOP_FRAC * (ys[-1] - ys[0] + 1)))
        tm[ys[0]:y_cut] = m[ys[0]:y_cut]
    # dilated at half res by ceil(px / 2) after the max-pool (a superset of pooling the full-res dilation)
    return (occ.dilate(occ.maxpool_half(m), int(math.ceil(occ.PRODUCT_DILATE_PX / 2))),
            occ.dilate(occ.maxpool_half(tm), int(math.ceil(occ.PRODUCT_TOP_DILATE_PX / 2))))


def measured_layers(ctx, sc: dict) -> dict[str, list[tuple[int, np.ndarray]]]:
    """FACE / PRODUCT / PRODUCT_TOP half-res masks of one scene at the ledger detector rates (memoized). Fails closed: < 80 % face
    detections in a face scene, u2netp missing, product:true without a mask."""
    key = ("layers", sc["id"])
    if key in ctx.cache:
        return ctx.cache[key]
    kind = occ.scene_kind(sc)
    dets = occ.MODE_LAYERS[kind]["detectors"]
    res: dict[str, list[tuple[int, np.ndarray]]] = {}
    if "FACE" in dets:
        step = max(1, int(round(ctx.fps / float(ctx.sampling["face_hz"]))))
        idx = list(range(sc["f0"], sc["f1"], step))
        fr = ctx.segment_frames(sc["id"], idx)
        masks, hit = [], 0
        for n in idx:
            m_n, found = face_layer_at(fr[n])
            hit += found
            masks.append((n, m_n))
        ctx.detectors.setdefault("yunet", str(YUNET_MODEL))
        if idx and hit / len(idx) < FACE_DETECT_MIN_FRAC:
            raise_unmeasurable(sc, f"YuNet found a face in {hit}/{len(idx)} samples (< {FACE_DETECT_MIN_FRAC:.0%})")
        res["FACE"] = masks
    if "PRODUCT" in dets:
        step = max(1, int(round(ctx.fps / float(ctx.sampling["product_hz"]))))
        idx = list(range(sc["f0"], sc["f1"], step))
        fr = ctx.segment_frames(sc["id"], idx)
        prod, top = [], []
        for n in idx:
            p_n, t_n = product_layers_at(fr[n], sc)
            prod.append((n, p_n))
            top.append((n, t_n))
        ctx.detectors.setdefault("u2netp", str(Path.home() / ".rembg/models/u2netp/u2netp.onnx"))
        res["PRODUCT"], res["PRODUCT_TOP"] = prod, top
    ctx.cache[key] = res
    return res


class Unmeasurable(Exception):
    """A protected layer cannot be measured (R1b fails closed)."""


def raise_unmeasurable(sc: dict, why: str) -> None:
    raise Unmeasurable(f"scene {sc['id']}: {why}")


def check_text_clear_measured(ctx) -> list[Finding]:
    """R1b: visible ink overlaps FACE / PRODUCT / PRODUCT_TOP by <= MEASURED_TOL_HALFRES_PX half-res px on any drawn frame
    (layers between detector samples = bracketing union dilated by the displacement + GAP_EXTRA_PX); unmeasurable -> error."""
    out = []
    recs = plate_pass(ctx)
    for sc in ctx.scene_rows:
        frames = [(rec, n) for rec in recs for n in rec["masks"] if sc["f0"] <= n < sc["f1"]]
        if not frames or not occ.MODE_LAYERS[occ.scene_kind(sc)]["detectors"]:
            continue
        try:
            layers = measured_layers(ctx, sc)
        except (Unmeasurable, FileNotFoundError) as exc:
            out.append(rules_ledger.report("R1b.text_clear_measured", False, f"protected layer unmeasurable: {exc}", scene=sc["id"],
                                           t=sc["t0"]))
            continue
        for name, samples in layers.items():
            if not samples:
                continue
            shifts = {(a[0], b[0]): _displacement(a[1], b[1]) for a, b in zip(samples, samples[1:])}
            worst = None
            memo: dict = {}
            for rec, n in frames:
                hit = unpack_half(rec["masks"][n]) & _layer_at(samples, n, shifts, memo)
                c = int(hit.sum())
                if c > MEASURED_TOL_HALFRES_PX and (worst is None or c > worst[2]):
                    worst = (rec, n, c, _bbox(hit, 2))
            if worst:
                rec, n, c, bb = worst
                out.append(rules_ledger.report("R1b.text_clear_measured", False,
                                               f"plate {rec['id']} ink overlaps {name} by {c} half-res px at frame {n} "
                                               f"(> {MEASURED_TOL_HALFRES_PX})", t=round(n / ctx.fps, 4), scene=sc["id"],
                                               value=float(c), limit=float(MEASURED_TOL_HALFRES_PX), bbox=bb))
    return _cap(out)


# ============================================================================================ R1c behind-subject occlusion
def fg_alpha_at(ctx, n: int) -> np.ndarray | None:
    """Union (max) of the foreground matte clips (summary fg_matte_clips, placed by overlay_geometry) at master frame n."""
    clips = [c for c in ctx.summary.get("fg_matte_clips") or [] if float(c["at"]) - 1e-9 <= n / ctx.fps <= float(c["at"]) + float(c["dur"])]
    if not clips:
        return None
    gear = fsc.RenderGear.master()
    acc = np.zeros((occ.H, occ.W), np.uint8)
    for c in clips:
        geo = fsc.overlay_geometry({**c, "z_plane": "front"}, gear)
        k = int(math.floor(n - geo["at"] * ctx.fps + 1e-6))
        key = ("fg", geo["src"], geo["w"], geo["h"])
        if key not in ctx.cache:
            ctx.cache[key] = [f[..., 3].copy() for f in decode_rgba(geo["src"], geo["w"], geo["h"], ctx.fps)]
        fr = ctx.cache[key]
        if not 0 <= k < len(fr):
            continue
        x, y = geo["x"], geo["y"]
        fx0, fy0, fx1, fy1 = max(0, x), max(0, y), min(occ.W, x + geo["w"]), min(occ.H, y + geo["h"])
        acc[fy0:fy1, fx0:fx1] = np.maximum(acc[fy0:fy1, fx0:fx1], fr[k][fy0 - y:fy1 - y, fx0 - x:fx1 - x])
    return acc


def check_behind_subject_occlusion(ctx) -> list[Finding]:
    """R1c: for behind_subject plates, the share of each word core (alpha >= 230) hidden by the fg matte (>= FG_MATTE_MIN) is
    <= OCCLUSION_MAX_FRAC on every settled sample."""
    out = []
    for rec in plate_pass(ctx):
        if not rec["geo"]["behind_subject"]:
            continue
        x0, y0, x1, y1 = rec["clip"]
        worst = None
        for n in sorted(rec["samples"]):
            if n / ctx.fps < rec["geo"]["at"] + CONTRAST_SETTLE_S - 1e-9:
                continue
            fg = fg_alpha_at(ctx, n)
            if fg is None:
                continue
            hidden = fg[y0:y1, x0:x1] >= occ.FG_MATTE_MIN
            for wi, (word, _lh) in enumerate(split_words(rec["samples"][n]["a"] >= CORE_ALPHA_MIN)):
                share = float((word & hidden).sum()) / max(1, int(word.sum()))
                if worst is None or share > worst[0]:
                    worst = (share, n, wi)
        if worst and worst[0] > OCCLUSION_MAX_FRAC:
            share, n, wi = worst
            out.append(rules_ledger.report("R1c.behind_subject_occlusion", False,
                                           f"plate {rec['id']} word {wi}: {share:.0%} of its core is hidden behind the subject "
                                           f"(> {OCCLUSION_MAX_FRAC:.0%})", t=round(n / ctx.fps, 4), value=round(share, 3),
                                           limit=OCCLUSION_MAX_FRAC))
    return _cap(out)


# ============================================================================================ R5b B-roll on segments
GLINT_EXCLUDE_WEIGHT = 0.05   # a pixel where the hook glint band weight exceeds this is the renderer's own effect, not B-roll


def glint_band_mask(sc: dict, t_rel: float, size: tuple[int, int]) -> np.ndarray | None:
    """Pixels (at `size`) lit by the scene's hook glint (fast_studio_compositor.glint_sweep geometry, 150 px band at 22 deg in
    1080x1920 output space) at scene time t_rel, or None when no glint is running."""
    hm = sc.get("hook_motion") or {}
    if not hm.get("glint"):
        return None
    _amount, g0, g1 = (float(v) for v in hm["glint"])
    u = t_rel / max(1e-6, float(hm["dur_s"]))
    t01 = (u - g0) / max(1e-6, g1 - g0)
    if t01 <= 0.0 or t01 >= 1.0:
        return None
    k = size[0] / occ.W
    yy, xx = np.mgrid[0:size[1], 0:size[0]].astype(np.float32) / k
    a = math.radians(22.0)
    width = 150.0
    pmin, pmax = -2.0 * width, occ.W * math.cos(a) + occ.H * math.sin(a) + 2.0 * width
    e = t01 * t01 * (3.0 - 2.0 * t01)
    band = np.exp(-(((xx * math.cos(a) + yy * math.sin(a)) - (pmin + (pmax - pmin) * e)) / width) ** 2)
    return band > GLINT_EXCLUDE_WEIGHT

def check_broll_rendered(ctx) -> list[Finding]:
    """R5b: the H / A2 segment frames (30 fps, 480 px long side, PiP painted out) have 0 transient spans
    (look_s_render.transient_spans) and no B-roll source second is used twice (summary src / ss / dur, tolerance 0 s)."""
    import look_s_render as lsr
    out = []
    used: list[tuple[str, float, float, str]] = []
    for sc in ctx.scene_rows:
        if sc["mode"] not in occ.BROLL_MODES:
            continue
        b = sc.get("broll")
        if b:
            used.append((str(b["src"]), float(b["ss"]), float(b["ss"]) + float(b["dur"]), sc["id"]))
        step = max(1, ctx.fps // BROLL_SCAN_FPS)
        idx = list(range(sc["f0"], sc["f1"], step))
        fr = ctx.segment_frames(sc["id"], idx)
        k = BROLL_SCAN_LONG_SIDE / max(occ.W, occ.H)
        size = (int(round(occ.W * k)), int(round(occ.H * k)))
        seq = [cv2.resize(paint_out(fr[n], occ.pip_rect(sc)), size, interpolation=cv2.INTER_AREA) for n in idx]
        ex = [glint_band_mask(sc, (n - sc["f0"]) / ctx.fps, size) for n in idx]
        for sp in lsr.transient_spans(seq, BROLL_SCAN_FPS, exclude=ex):
            out.append(rules_ledger.report("R5b.broll_rendered", False,
                                           f"scene {sc['id']}: transient artifact on the rendered B-roll at "
                                           f"{sc['t0'] + sp['t0']:.2f}-{sc['t0'] + sp['t1']:.2f} s (peak area {sp['peak_area']:.4f})",
                                           t=round(sc["t0"] + sp["t0"], 3), scene=sc["id"], value=sp["peak_area"]))
    for i, (src, a0, a1, sa) in enumerate(used):
        for src2, b0, b1, sb in used[i + 1:]:
            ov = min(a1, b1) - max(a0, b0)
            if src == src2 and ov > BROLL_REUSE_TOL_S + 1e-9:
                out.append(rules_ledger.report("R5b.broll_rendered", False,
                                               f"scenes {sa} and {sb} reuse {ov:.2f} s of {Path(src).name} ({max(a0, b0):.2f}-"
                                               f"{min(a1, b1):.2f} s)", scene=sb, value=round(ov, 3), limit=float(BROLL_REUSE_TOL_S)))
    return _cap(out)


# ============================================================================================ R10a / R10b / R10c (matte, cards)
def _fg_mask(seg_bgr: np.ndarray, backdrop: np.ndarray) -> np.ndarray:
    d = np.abs(_luma(seg_bgr) - _luma(backdrop))
    return cv2.morphologyEx((d > ISLAND_LUMA_DIFF).astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)) > 0


def detached_islands(fg: np.ndarray) -> list[int]:
    """Areas of the foreground components >= ISLAND_MIN_AREA_PX other than the largest (the person)."""
    n, _, st, _ = cv2.connectedComponentsWithStats(fg.astype(np.uint8), connectivity=8)
    areas = sorted((int(st[i, cv2.CC_STAT_AREA]) for i in range(1, n)), reverse=True)
    return [a for a in areas[1:] if a >= ISLAND_MIN_AREA_PX]


def _backdrop(ctx, sc: dict) -> np.ndarray:
    side = ctx.sidecar(sc["id"])
    return side["backdrop_numeral"] if side.get("backdrop_numeral") is not None else side["backdrop"]


def check_matte_source_islands(ctx) -> list[Finding]:
    """R10a: every B / S / N / pop-out scene comes from an RVM alpha (summary matte backend "rvm" with a model sha256), and its
    rendered foreground (|segment - clean backdrop| > 18 luma, 3x3 open) has no detached component >= 150 px at 30 Hz."""
    out = []
    matte = ctx.summary.get("matte") or {}
    for sc in ctx.scene_rows:
        if occ.scene_kind(sc) not in ALPHA_SCENES:
            continue
        ok = matte.get("backend") == "rvm" and bool(matte.get("model_sha256"))
        out.append(rules_ledger.report("R10a.matte_source_islands", ok,
                                       f"scene {sc['id']} ({occ.scene_kind(sc)}): matte backend {matte.get('backend')!r} is not an "
                                       "RVM alpha with a model sha256 (u2netp / birefnet / missing matte_report are refused)",
                                       scene=sc["id"]))
        bd = _backdrop(ctx, sc)
        step = max(1, int(round(ctx.fps / ISLAND_SCAN_HZ)))
        idx = list(range(sc["f0"], sc["f1"], step))
        fr = ctx.segment_frames(sc["id"], idx)
        for n in idx:
            isl = detached_islands(_fg_mask(fr[n], bd))
            if isl:
                out.append(rules_ledger.report("R10a.matte_source_islands", False,
                                               f"scene {sc['id']} frame {n}: {len(isl)} detached matte island(s) {isl[:4]} px "
                                               f"(>= {ISLAND_MIN_AREA_PX})", t=round(n / ctx.fps, 4), scene=sc["id"],
                                               value=float(max(isl)), limit=float(ISLAND_MIN_AREA_PX)))
                break
    return _cap(out)


def check_matte_edge_jitter(ctx) -> list[Finding]:
    """R10b: crown edge jitter p95 (motion_gate.crown_jitter_p95 on the 30 Hz foreground masks) <= CROWN_JITTER_P95_PX."""
    out = []
    for sc in ctx.scene_rows:
        if occ.scene_kind(sc) not in occ.ALPHA_MODES:   # R10b: every alpha person scene (B / S / N); pop-out is R10c
            continue
        bd = _backdrop(ctx, sc)
        step = max(1, int(round(ctx.fps / ISLAND_SCAN_HZ)))
        idx = list(range(sc["f0"], sc["f1"], step))
        fr = ctx.segment_frames(sc["id"], idx)
        p95 = mg.crown_jitter_p95([_fg_mask(fr[n], bd) for n in idx])
        if not math.isfinite(p95):
            continue   # no crown found in < 5 frames: nothing to measure (islands / face rules cover a missing person)
        out.append(rules_ledger.report("R10b.matte_edge_jitter", p95 <= mg.CROWN_JITTER_P95_PX,
                                       f"scene {sc['id']}: crown edge jitter p95 {p95:.1f} px > {mg.CROWN_JITTER_P95_PX} px",
                                       scene=sc["id"], t=sc["t0"], value=round(p95, 2), limit=float(mg.CROWN_JITTER_P95_PX)))
    return [f for f in out if f]


def check_card_edges_specks(ctx) -> list[Finding]:
    """R10c: A1 / P / pop-out cards on segment frames at start + 0.2 s, mid, end - 0.2 s: inner edge dark strip <= 4 px, 0 dark
    specks (person excluded: |segment - backdrop| foreground), pop-out crown jaggedness <= 1.2 px and 10-90 % rise <= 4 px."""
    out = []
    for sc in ctx.scene_rows:
        kind = occ.scene_kind(sc)
        if kind not in ("A1", "P", "popout"):
            continue
        rect = occ.card_rect(sc)
        g = int(round(CARD_EDGE_SAMPLE_S * ctx.fps))
        idx = sorted({min(sc["f1"] - 1, sc["f0"] + g), (sc["f0"] + sc["f1"]) // 2, max(sc["f0"], sc["f1"] - 1 - g)})
        fr = ctx.segment_frames(sc["id"], idx)
        bd = _backdrop(ctx, sc)
        for n in idx:
            strip = _finite("inner strip", mg.popout_inner_edge_dark_strip_px(fr[n], rect))
            out.append(rules_ledger.report("R10c.card_edges_specks", strip <= mg.INNER_STRIP_GATE_PX,
                                           f"scene {sc['id']} frame {n}: dark strip {strip:.0f} px along the card's inner edge "
                                           f"(> {mg.INNER_STRIP_GATE_PX})", t=round(n / ctx.fps, 4), scene=sc["id"], value=strip,
                                           limit=mg.INNER_STRIP_GATE_PX))
            person = _fg_mask(fr[n], bd) if kind == "popout" else ctx.person_mask(sc, n, fr[n])
            specks = mg.card_dark_speck_count(fr[n], rect, exclude_mask=person)
            out.append(rules_ledger.report("R10c.card_edges_specks", specks <= CARD_SPECK_MAX,
                                           f"scene {sc['id']} frame {n}: {specks} dark speck(s) on the card wall", t=round(n / ctx.fps, 4),
                                           scene=sc["id"], value=float(specks), limit=float(CARD_SPECK_MAX)))
            if kind == "popout":
                y0 = rect[1]
                d = np.abs(_luma(fr[n]) - _luma(bd))[:y0, rect[0]:rect[2]]
                alpha = np.clip(d * (255.0 / 40.0), 0, 255).astype(np.uint8)
                m = mg.crown_edge_metrics(alpha)
                if m["columns"] >= 15:
                    ok = m["jaggedness_px"] <= mg.CROWN_JAG_GATE_PX and m["rise_px"] <= mg.CROWN_RISE_GATE_PX
                    out.append(rules_ledger.report("R10c.card_edges_specks", ok,
                                                   f"scene {sc['id']} frame {n}: pop-out crown jaggedness {m['jaggedness_px']:.2f} px "
                                                   f"/ rise {m['rise_px']:.1f} px (gates {mg.CROWN_JAG_GATE_PX} / "
                                                   f"{mg.CROWN_RISE_GATE_PX})", t=round(n / ctx.fps, 4), scene=sc["id"]))
    return _cap(out)


CHECKS: list[Check] = [
    Check(("R11a.luma_legal",), check_luma_legal, ("A", "B")),
    Check(("R4b.flash_master",), check_flash_master, ("A", "B")),
    Check(("R4a.hook_motion_master",), check_hook_motion),
    Check(("R1a.text_clear_exact",), check_text_clear_exact),
    Check(("G0.fidelity",), check_fidelity),
    Check(("R9b.ink_reconciliation",), check_ink_reconciliation),
    Check(("R2a.contrast_rendered",), check_contrast),
    Check(("R1b.text_clear_measured",), check_text_clear_measured),
    Check(("R1c.behind_subject_occlusion",), check_behind_subject_occlusion),
    Check(("R5b.broll_rendered",), check_broll_rendered),
    Check(("R10a.matte_source_islands",), check_matte_source_islands),
    Check(("R10b.matte_edge_jitter",), check_matte_edge_jitter),
    Check(("R10c.card_edges_specks",), check_card_edges_specks),
]
