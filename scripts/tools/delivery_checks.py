#!/usr/bin/env python3
"""Delivery checks for master_gate (G3; SPEC 1.3 R3c / R3d, 1.8 R9a / R9c). Exports CHECKS: list[gate_api.Check].

Every check takes the master_gate GateContext and returns ledger findings (rules_ledger.report). Measurements are taken on
the delivered file itself; a missing input is a finding (fail closed), never a silent pass.

  R3c.master_loudness   decoded master audio (ebur128=peak=true): I = profile target +- tol, TP <= ceiling, |I - compile| <= 0.3
  R3d.look_s_profile_lock  compile_summary.inputs.audio_profile equals what the spec meta requires (Look S -> studio_14)
  R9a.audio_binding     master vs A-roll duration (0.15 s), audio vs video duration (0.1 s), NCC with work/mix.wav >= 0.98
                        (mono 16 kHz, lag +-50 ms), render.json audio_input_sha256 == sha256(mix.wav); Track A only: the A-roll
                        is bound by CONTENT (breach 6): NCC of the master's audio with the A-roll's audio >= AROLL_VOICE_NCC_MIN
                        and the master / A-roll thumbnails at AROLL_FRAME_SAMPLES times agree (SSIM >= AROLL_FRAME_SSIM_MIN on all
                        but one), so an unrelated clip of the same length fails. A white-card scene (white polarity flip: AROLL_PAPER_SHARE
                        of the frame at or above AROLL_PAPER_LUMA) shows no A-roll, so it is not a sample: the next informative
                        time of the AROLL_SAMPLE_POOL replaces it; with fewer than AROLL_FRAME_SAMPLES informative frames the
                        voice NCC alone binds the A-roll and an advisory finding says so
  Track A profile       (R3c, breach 5) a Track A master is always measured against TRACK_A_PROFILE (the SKILL's -14 LUFS broadcast
                        master); the profile the spec's own audio plan derives (`profile_for_target`, recomputed from the hashed spec
                        file, never from a field the producer wrote) and the compile summary's declared one must both equal it
  R9c.mirror_parity     (plate sha256, t_in, t_out) parity .fcproj <-> master render.json (+-1 frame); SSIM of compile qa_frames
                        vs master frames (270x480 gray, median >= 0.95, min >= 0.70); qa_frames / .fcproj fresher than the spec.
                        Missing qa_frames (FilmCraft offline) is an R9c error that `implicit_waivers` maps to the ledger waiver
                        filmcraft_cli.py --allow-offline, so master_gate returns WAIVED (exit 3) unless the user approved it;
                        a tuple-parity failure never gets that waiver.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np

_TOOLS = Path(__file__).resolve().parent
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

import rules_ledger  # noqa: E402
from gate_api import Check, Finding  # noqa: E402

SKILL_ROOT = _TOOLS.parent.parent
PROFILE_OVERRIDES = SKILL_ROOT / "presets" / "profile_overrides.json"
RULES_JSON = _TOOLS.parent / "vendor" / "ovs_core" / "rules.json"

MASTER_VS_COMPILE_LU = 0.3
AROLL_DUR_TOL_S = 0.15
AV_DUR_TOL_S = 0.1
MIX_XCORR_MIN = 0.98
XCORR_LAG_MS = 50
XCORR_RATE_HZ = 16000
MIRROR_SSIM_MEDIAN_MIN = 0.95
MIRROR_SSIM_MIN = 0.70
MIRROR_FRAME_TOL = 1
AROLL_VOICE_NCC_MIN = 0.85        # Track A: master audio vs the A-roll's own audio (BGM / SFX / loudnorm are mixed in)
AROLL_FRAME_SSIM_MIN = 0.5        # Track A: master vs A-roll thumbnails (graded, with overlays), all but one sample
AROLL_FRAME_SAMPLES = 5           # Track A: thumbnails compared, evenly spaced inside 10..90 % of the master
AROLL_PAPER_LUMA = 190            # Track A: a master pixel at or above this gray level (0..255) is paper (a white-card scene)
AROLL_PAPER_SHARE = 0.65          # Track A: a master frame with at least this share of paper pixels shows no A-roll (white polarity flip)
AROLL_SAMPLE_POOL = 25            # Track A: evenly spaced times in 10..90 % that replace the paper frames among the samples
MIRROR_SIZE = (270, 480)          # w, h (gray)
MASTER_FPS = 60
TICKS_PER_SECOND = 254_016_000_000
QA_PNG_RE = re.compile(r"^t(\d+(?:\.\d+)?)\.png$")
TRACK_A_PROFILE = "studio_14"
OFFLINE_WAIVER = {"rule": "R9c.mirror_parity", "flag": "--allow-offline", "tool": "filmcraft_cli.py"}
FFMPEG_TIMEOUT_S = 600
PROBE_TIMEOUT_S = 120


# ----------------------------------------------------------------------------- helpers
def _rep(rule: str, ok: bool, detail: str, **kw: Any) -> list[Finding]:
    f = rules_ledger.report(rule, bool(ok), detail, **kw)
    return [f] if f is not None else []


def _finite(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _run(cmd: list[str], timeout: float) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, timeout=timeout, check=False)


def _stderr(r: subprocess.CompletedProcess) -> str:
    return r.stderr.decode("utf-8", errors="replace") if isinstance(r.stderr, bytes) else str(r.stderr or "")


def measure_loudness(path: Path) -> dict[str, float]:
    """Integrated loudness and true peak of the first audio stream of `path` (ffmpeg ebur128=peak=true). RuntimeError if no
    summary (no audio stream / undecodable)."""
    r = _run(["ffmpeg", "-hide_banner", "-nostdin", "-i", str(path), "-map", "0:a:0", "-af", "ebur128=peak=true",
              "-f", "null", "-"], FFMPEG_TIMEOUT_S)
    err = _stderr(r)
    summ = err[err.rfind("Summary:"):] if "Summary:" in err else ""
    m_i = re.search(r"I:\s*(-?[\d.]+|-?inf)\s*LUFS", summ)
    m_p = re.search(r"True peak:\s*Peak:\s*(-?[\d.]+|-?inf)\s*dBFS", summ, re.S)
    if r.returncode != 0 or not m_i or not m_p:
        raise RuntimeError(f"no decodable audio loudness in {path.name}: {err.strip()[-200:]}")
    def _f(s: str) -> float:
        return -math.inf if "inf" in s else float(s)
    return {"lufs": _f(m_i.group(1)), "true_peak_dbtp": _f(m_p.group(1))}


def decode_mono(path: Path, rate: int = XCORR_RATE_HZ) -> np.ndarray:
    r = _run(["ffmpeg", "-hide_banner", "-nostdin", "-v", "error", "-i", str(path), "-map", "0:a:0", "-ac", "1", "-ar", str(rate),
              "-f", "f32le", "pipe:1"], FFMPEG_TIMEOUT_S)
    if r.returncode != 0:
        raise RuntimeError(f"cannot decode audio of {path.name}: {_stderr(r).strip()[-200:]}")
    return np.frombuffer(r.stdout, dtype=np.float32).astype(np.float64)


def probe_duration(path: Path) -> float:
    r = _run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)], PROBE_TIMEOUT_S)
    out = r.stdout.decode("utf-8", errors="replace").strip() if isinstance(r.stdout, bytes) else ""
    try:
        return float(out)
    except ValueError:
        return math.nan


def max_ncc_fast(a: np.ndarray, b: np.ndarray, max_lag: int) -> float:
    """Coarse-to-fine: FFT correlation picks the lag, the exact overlap NCC is taken there (+-2 samples)."""
    from scipy.signal import correlate  # noqa: PLC0415

    n = min(a.size, b.size)
    if n <= 2 * max_lag + 1:
        return 0.0
    c = correlate(a[:n], b[:n], mode="full", method="fft")
    mid = n - 1
    win = c[mid - max_lag: mid + max_lag + 1]
    lag0 = int(np.argmax(win)) - max_lag
    best = -1.0
    for lag in range(max(-max_lag, lag0 - 2), min(max_lag, lag0 + 2) + 1):
        x = a[max(0, lag): n + min(0, lag)]
        y = b[max(0, -lag): n - max(0, lag)]
        den = math.sqrt(float(np.dot(x, x)) * float(np.dot(y, y)))
        if den > 0:
            best = max(best, float(np.dot(x, y)) / den)
    return best


def ssim_gray(a: np.ndarray, b: np.ndarray) -> float:
    """Mean SSIM (Wang et al., 11x11 gaussian sigma 1.5) of two equal-size uint8 gray images."""
    import cv2  # noqa: PLC0415

    x, y = a.astype(np.float64), b.astype(np.float64)
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    blur = lambda z: cv2.GaussianBlur(z, (11, 11), 1.5)  # noqa: E731
    mx, my = blur(x), blur(y)
    sxx, syy, sxy = blur(x * x) - mx * mx, blur(y * y) - my * my, blur(x * y) - mx * my
    s = ((2 * mx * my + c1) * (2 * sxy + c2)) / ((mx * mx + my * my + c1) * (sxx + syy + c2))
    return float(s.mean())


def _profiles() -> dict:
    return json.loads(PROFILE_OVERRIDES.read_text(encoding="utf-8"))["audio_profiles"]


def profile_limits(name: str) -> tuple[float, float, float]:
    """(target LUFS, tolerance LU, true-peak ceiling dBTP) of an audio profile (tolerance: the profile override, else rules.json)."""
    prof = _profiles()[name]
    tol = ((prof.get("rules_override") or {}).get("master_lufs") or {}).get("tol_lu")
    if tol is None:
        tol = json.loads(RULES_JSON.read_text(encoding="utf-8"))["params"]["audio"]["master_lufs"]["tol_lu"]
    return float(prof["target_lufs"]), float(tol), float(prof["true_peak_dbtp"])


def profile_for_target(target_lufs: float) -> str | None:
    """The audio profile whose target the loudness `target_lufs` falls inside (|target - profile target| <= its tolerance); None
    when no profile matches. Recomputed from the spec by the gate (breach 5): a producer cannot choose it."""
    best: tuple[float, str] | None = None
    for name in _profiles():
        t, tol, _ = profile_limits(name)
        d = abs(float(target_lufs) - t)
        if d <= tol + 1e-9 and (best is None or d < best[0]):
            best = (d, name)
    return best[1] if best else None


def spec_audio_target(spec: Any) -> float:
    """The master loudness a spec asks for: scene_graph `audio_plan.target_lufs`, auto_dviet `audio_architecture.master_lufs`,
    else the -14.0 both Track A engines default to (the SKILL's broadcast master)."""
    spec = spec if isinstance(spec, dict) else {}
    for key, field in (("audio_plan", "target_lufs"), ("audio_architecture", "master_lufs")):
        v = (spec.get(key) or {}).get(field) if isinstance(spec.get(key), dict) else None
        if _finite(v):
            return float(v)
    return profile_limits(TRACK_A_PROFILE)[0]


def _audio_stream(ctx: Any) -> dict | None:
    return next((s for s in (ctx.probe or {}).get("streams", []) if s.get("codec_type") == "audio"), None)


def _cs(ctx: Any) -> dict:
    return ctx.compile_summary if isinstance(ctx.compile_summary, dict) else {}


# ----------------------------------------------------------------------------- R3c
def _track_a_profile(ctx: Any, cs: dict, declared: str) -> list[Finding]:
    """Breach 5: the Track A profile is recomputed from the spec file (its sha256 is bound by master_gate), not read from the
    producer's own summary; both it and the declared profile must be TRACK_A_PROFILE."""
    rule = "R3c.master_loudness"
    out = _rep(rule, declared == TRACK_A_PROFILE,
               f"compile summary declares audio profile {declared!r}, a Track A master is {TRACK_A_PROFILE} (-14 LUFS broadcast)")
    spec = (cs.get("inputs") or {}).get("spec")
    try:
        target = spec_audio_target(json.loads(Path(str(spec)).read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError) as exc:
        return out + _rep(rule, False, f"Track A spec {spec!r} unreadable, so its audio profile cannot be recomputed: {exc}")
    derived = profile_for_target(target)
    return out + _rep(rule, derived == TRACK_A_PROFILE,
                      f"the spec asks for {target:g} LUFS = profile {derived!r}, a Track A master is {TRACK_A_PROFILE}",
                      value=target, limit=profile_limits(TRACK_A_PROFILE)[0])


def check_master_loudness(ctx: Any) -> list[Finding]:
    rule = "R3c.master_loudness"
    cs = _cs(ctx)
    prof = (cs.get("inputs") or {}).get("audio_profile")
    if not cs or not prof:
        return _rep(rule, False, "compile_summary.json (inputs.audio_profile) is missing: the loudness profile is unknown")
    if prof not in _profiles():
        return _rep(rule, False, f"compile_summary audio_profile {prof!r} is not in presets/profile_overrides.json")
    pre: list[Finding] = []
    if getattr(ctx, "track", "B") == "A":
        pre = _track_a_profile(ctx, cs, prof)
        prof = TRACK_A_PROFILE        # whatever the producer declared, the master is measured against the broadcast profile
    target, tol, ceiling = profile_limits(prof)
    if _audio_stream(ctx) is None:
        return _rep(rule, False, f"{ctx.master.name} has no audio stream")
    try:
        m = measure_loudness(Path(ctx.master))
    except RuntimeError as exc:
        return _rep(rule, False, str(exc))
    lufs, tp = m["lufs"], m["true_peak_dbtp"]
    out = pre + _rep(rule, _finite(lufs) and abs(lufs - target) <= tol + 1e-9,
               f"master I={lufs} LUFS outside {target:g} +- {tol:g} LU ({prof})", value=lufs if _finite(lufs) else None,
               limit=target)
    out += _rep(rule, _finite(tp) and tp <= ceiling + 1e-9,
                f"master true peak {tp} dBTP > {ceiling:g} dBTP ({prof})", value=tp if _finite(tp) else None, limit=ceiling)
    comp = (cs.get("audio_mastering") or {}).get("measured_lufs")
    out += _rep(rule, _finite(comp) and _finite(lufs) and abs(lufs - float(comp)) <= MASTER_VS_COMPILE_LU + 1e-9,
                f"master I={lufs} LUFS vs compile measured_lufs={comp} (> {MASTER_VS_COMPILE_LU} LU apart, or not measured)",
                value=lufs if _finite(lufs) else None, limit=float(comp) if _finite(comp) else None)
    return out


# ----------------------------------------------------------------------------- R3d
def check_profile_lock(ctx: Any) -> list[Finding]:
    rule = "R3d.look_s_profile_lock"
    cs = _cs(ctx)
    if not cs:
        return _rep(rule, False, "compile_summary.json is missing: the compile audio profile cannot be re-checked")
    meta = cs.get("spec_meta") if isinstance(cs.get("spec_meta"), dict) else {}
    required = meta.get("audio_profile_required") or ("studio_14" if meta.get("look") == "S" else None)
    used = (cs.get("inputs") or {}).get("audio_profile")
    return _rep(rule, required is None or used == required,
                f"spec meta.look={meta.get('look')!r} requires audio profile {required} but compile used {used}")


# ----------------------------------------------------------------------------- R9a
def _mix_path(ctx: Any) -> Path:
    p = (_cs(ctx).get("outputs") or {}).get("mix_wav")
    return Path(p) if p else Path(ctx.work) / "mix.wav"


def _thumb_at(path: Path, t: float) -> np.ndarray | None:
    """54x96 gray thumbnail (MIRROR_SIZE / 5) of the frame at `t` seconds, None when it cannot be decoded."""
    w, h = MIRROR_SIZE[0] // 5, MIRROR_SIZE[1] // 5
    r = _run(["ffmpeg", "-hide_banner", "-nostdin", "-v", "error", "-ss", f"{t:.3f}", "-i", str(path), "-map", "0:v:0", "-frames:v", "1",
              "-vf", f"scale={w}:{h}:flags=area,format=gray", "-f", "rawvideo", "pipe:1"], FFMPEG_TIMEOUT_S)
    if r.returncode != 0 or len(r.stdout) != w * h:
        return None
    return np.frombuffer(r.stdout, np.uint8).reshape(h, w)


def aroll_content_findings(ctx: Any, aroll: Path) -> list[Finding]:
    """Track A, breach 6: the A-roll named to the gate is bound by CONTENT, not by a hash computed from the argument. (1) the
    master's decoded voice correlates with the A-roll's audio (NCC >= AROLL_VOICE_NCC_MIN, lag +-XCORR_LAG_MS over the whole
    length, so a partly replaced voice fails too); (2) the master and A-roll thumbnails at AROLL_FRAME_SAMPLES evenly spaced times
    agree (SSIM >= AROLL_FRAME_SSIM_MIN) on every sample but one. A clip of the same length but another content fails both."""
    rule = "R9a.audio_binding"
    out: list[Finding] = []
    try:
        ncc = max_ncc_fast(decode_mono(Path(ctx.master)), decode_mono(aroll), int(XCORR_RATE_HZ * XCORR_LAG_MS / 1000))
    except RuntimeError as exc:
        ncc = math.nan
        out += _rep(rule, False, f"A-roll {aroll.name} has no decodable voice to compare with the master: {exc}")
    if math.isfinite(ncc):
        out += _rep(rule, ncc >= AROLL_VOICE_NCC_MIN,
                    f"master audio vs A-roll {aroll.name} NCC {ncc:.4f} < {AROLL_VOICE_NCC_MIN}: the A-roll voice is not the master's voice",
                    value=ncc, limit=AROLL_VOICE_NCC_MIN)
    dur = float(ctx.duration) if getattr(ctx, "duration", None) else probe_duration(Path(ctx.master))
    out += _frame_findings(ctx, aroll, dur)
    return out


def _is_paper(gray: np.ndarray) -> bool:
    """A white-card frame: AROLL_PAPER_SHARE of its pixels at or above AROLL_PAPER_LUMA (a bright wall with a person does not reach it)."""
    return float((gray >= AROLL_PAPER_LUMA).mean()) >= AROLL_PAPER_SHARE


def _informative_samples(ctx: Any, dur: float) -> list[tuple[float, np.ndarray]]:
    """Up to AROLL_FRAME_SAMPLES (time, gray master frame) pairs, evenly spaced in 10..90 %; a white-card frame is replaced by the
    nearest unused time of the AROLL_SAMPLE_POOL grid that is not one. Fewer pairs come back when the master has no more."""
    import cv2  # noqa: PLC0415
    n = AROLL_FRAME_SAMPLES
    nominal = [dur * (0.1 + 0.8 * k / (n - 1)) for k in range(n)]
    pool = [dur * (0.1 + 0.8 * k / (AROLL_SAMPLE_POOL - 1)) for k in range(AROLL_SAMPLE_POOL)]

    def grab(times: list[float]) -> dict[float, np.ndarray]:
        idx = {t: int(round(t * MASTER_FPS)) for t in times}
        got = ctx.sample_frames(sorted(set(idx.values())), half=True) if hasattr(ctx, "sample_frames") else {}
        return {t: (cv2.cvtColor(got[i], cv2.COLOR_BGR2GRAY) if got[i].ndim == 3 else got[i]) for t, i in idx.items() if got.get(i) is not None}

    frames = grab(nominal)
    kept = [t for t in nominal if t not in frames or not _is_paper(frames[t])]
    need = [t for t in nominal if t not in kept]
    if need:
        extra = grab([t for t in pool if t not in frames])
        frames.update(extra)
        used = set(kept)
        for t in need:
            near = sorted((c for c in frames if c not in used and not _is_paper(frames[c])), key=lambda c: abs(c - t))
            if near:
                used.add(near[0])
        kept = sorted(used)
    return [(t, frames[t]) for t in kept if t in frames] + [(t, np.empty(0, np.uint8)) for t in kept if t not in frames]


def _frame_findings(ctx: Any, aroll: Path, dur: float) -> list[Finding]:
    """The picture half of the A-roll binding on the informative master frames (see aroll_content_findings)."""
    import cv2  # noqa: PLC0415
    rule = "R9a.audio_binding"
    samples = _informative_samples(ctx, dur)
    if len(samples) < AROLL_FRAME_SAMPLES:
        return _rep(rule, False, f"only {len(samples)} of {AROLL_FRAME_SAMPLES} informative master frames (the rest are white-card "
                    f"scenes): the A-roll is bound by its voice (NCC) alone; no picture comparison", severity="advisory")
    w, h = MIRROR_SIZE[0] // 5, MIRROR_SIZE[1] // 5
    misses, scores = 0, []
    for t, mg in samples:
        af = _thumb_at(aroll, t)
        if mg.size == 0 or af is None:
            misses += 1
            continue
        s = ssim_gray(cv2.resize(mg, (w, h), interpolation=cv2.INTER_AREA), af)
        scores.append(s)
        misses += 0 if s >= AROLL_FRAME_SSIM_MIN else 1
    return _rep(rule, misses <= 1,
                f"{misses} of {AROLL_FRAME_SAMPLES} master frames do not look like A-roll {aroll.name} (SSIM < {AROLL_FRAME_SSIM_MIN}; "
                f"scores {[round(x, 2) for x in scores]}): the master was not made from this A-roll",
                value=float(np.median(scores)) if scores else None, limit=AROLL_FRAME_SSIM_MIN)


def check_audio_binding(ctx: Any) -> list[Finding]:
    rule = "R9a.audio_binding"
    man = ctx.manifest or {}
    astream = _audio_stream(ctx)
    if astream is None:
        return _rep(rule, False, f"{ctx.master.name} has no audio stream (zero voice loss cannot hold)")
    out: list[Finding] = []
    fmt = (ctx.probe or {}).get("format") or {}
    vstream = next((s for s in (ctx.probe or {}).get("streams", []) if s.get("codec_type") == "video"), {})
    try:
        m_dur = float(fmt.get("duration"))
        v_dur = float(vstream.get("duration"))
        a_dur = float(astream.get("duration"))
    except (TypeError, ValueError):
        return _rep(rule, False, "ffprobe gives no format / video / audio duration for the master")
    out += _rep(rule, abs(a_dur - v_dur) <= AV_DUR_TOL_S + 1e-9,
                f"audio {a_dur:.3f} s vs video {v_dur:.3f} s (> {AV_DUR_TOL_S} s apart)", value=a_dur - v_dur, limit=AV_DUR_TOL_S)
    aroll = (ctx.summary or {}).get("aroll")
    if isinstance(aroll, dict):            # look_s_render summary: {"path", "width", ...}
        aroll = aroll.get("path")
    if not aroll or not Path(aroll).is_file():
        out += _rep(rule, False, f"the render summary names no readable A-roll ({aroll!r}): zero voice loss is unprovable")
    elif sha256_file(Path(aroll)) != man.get("aroll_sha256"):
        out += _rep(rule, False, f"A-roll {Path(aroll).name} sha256 differs from render.json aroll_sha256 (stale binding)")
    else:
        ar_dur = probe_duration(Path(aroll))
        out += _rep(rule, _finite(ar_dur) and abs(m_dur - ar_dur) <= AROLL_DUR_TOL_S + 1e-9,
                    f"master {m_dur:.3f} s vs A-roll {ar_dur:.3f} s (> {AROLL_DUR_TOL_S} s apart: voice lost or padded)",
                    value=m_dur - ar_dur if _finite(ar_dur) else None, limit=AROLL_DUR_TOL_S)
    if getattr(ctx, "track", "B") == "A" and aroll and Path(aroll).is_file():
        out += aroll_content_findings(ctx, Path(aroll))
    mix = _mix_path(ctx)
    if man.get("audio_src") != "mix":
        out += _rep(rule, False, f"render.json audio_src is {man.get('audio_src')!r}, the master must carry compile's mix.wav")
    if not mix.is_file():
        return out + _rep(rule, False, f"compile mix {mix} is missing")
    out += _rep(rule, sha256_file(mix) == man.get("audio_input_sha256"),
                f"render.json audio_input_sha256 != sha256({mix.name}): the mix was recompiled after the master render")
    try:
        ncc = max_ncc_fast(decode_mono(Path(ctx.master)), decode_mono(mix), int(XCORR_RATE_HZ * XCORR_LAG_MS / 1000))
    except RuntimeError as exc:
        return out + _rep(rule, False, str(exc))
    out += _rep(rule, ncc >= MIX_XCORR_MIN, f"master audio vs {mix.name} NCC {ncc:.4f} < {MIX_XCORR_MIN} (lag +-{XCORR_LAG_MS} ms)",
                value=ncc, limit=MIX_XCORR_MIN)
    return out


# ----------------------------------------------------------------------------- R9c
def fcproj_items(fcproj: Path) -> tuple[list[dict], float]:
    """Video-track items of the first sequence: [{name, path, t_in, t_out}], sequence fps. Path None for non-file media."""
    doc = json.loads(Path(fcproj).read_text(encoding="utf-8"))
    items = (doc.get("project") or {}).get("items") or {}
    seq = next((v["kind"]["Sequence"] for v in items.values() if "Sequence" in (v.get("kind") or {})), None)
    if seq is None:
        raise ValueError(f"{fcproj}: no Sequence")
    fr = (seq.get("settings") or {}).get("frame_rate") or {"num": 30, "den": 1}
    fps = float(fr["num"]) / float(fr["den"])
    rows = []
    for tr in seq.get("video_tracks", []):
        for it in tr.get("items", []):
            media = items.get(str(it.get("item"))) or {}
            f = (((media.get("kind") or {}).get("Media") or {}).get("media") or {}).get("File") or {}
            path = f.get("path")
            if path and not Path(path).is_absolute():
                path = str((Path(fcproj).parent / path).resolve())
            t0 = int(it.get("start", 0)) / TICKS_PER_SECOND
            rows.append({"name": it.get("name"), "path": path, "t_in": t0,
                         "t_out": t0 + int(it.get("duration", 0)) / TICKS_PER_SECOND})
    return rows, fps


def tuple_parity(ctx: Any) -> list[Finding]:
    """(plate sha256, t_in, t_out) multiset parity between the .fcproj and the master render.json (+-1 sequence frame)."""
    rule = "R9c.mirror_parity"
    fcproj = (_cs(ctx).get("outputs") or {}).get("fcproj")
    if not fcproj or not Path(fcproj).is_file():
        return _rep(rule, False, f"compile .fcproj {fcproj!r} is missing: the editable mirror cannot be compared")
    try:
        rows, fps = fcproj_items(Path(fcproj))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return _rep(rule, False, f"cannot read {fcproj}: {exc}")
    tol = MIRROR_FRAME_TOL / fps + 1e-6
    plates = list((ctx.manifest or {}).get("plates") or [])
    names = {Path(str(o.get("src", ""))).name for o in (ctx.overlays or [])} | {Path(str(p.get("id", ""))).name for p in plates}
    cands = []
    for r in rows:
        if r["path"] and Path(r["path"]).name in names and Path(r["path"]).is_file():
            cands.append({**r, "sha256": sha256_file(Path(r["path"]))})
    out: list[Finding] = []
    free = list(cands)
    for p in plates:
        at, end = float(p["at"]), float(p["at"]) + float(p["dur"])
        hit = next((c for c in free if c["sha256"] == p["sha256"] and abs(c["t_in"] - at) <= tol and abs(c["t_out"] - end) <= tol),
                   None)
        if hit is None:
            near = next((c for c in free if c["sha256"] == p["sha256"]), None)
            why = (f"is at {near['t_in']:.3f}-{near['t_out']:.3f} s in the .fcproj" if near
                   else "has no clip with the same plate sha256 in the .fcproj (swapped for text or another file)")
            out += _rep(rule, False, f"plate {p['id']} ({at:.3f}-{end:.3f} s in the master) {why}", t=at)
        else:
            free.remove(hit)
    for c in free:
        out += _rep(rule, False, f".fcproj clip '{c['name']}' ({c['t_in']:.3f}-{c['t_out']:.3f} s) has no matching master plate",
                    t=c["t_in"])
    return out


def _qa_frames(ctx: Any) -> list[tuple[float, Path]]:
    d = (_cs(ctx).get("outputs") or {}).get("qa_frames_dir")
    if not d or not Path(d).is_dir():
        return []
    out = []
    for p in sorted(Path(d).glob("t*.png")):
        m = QA_PNG_RE.match(p.name)
        if m:
            out.append((float(m.group(1)), p))
    return out


def _ssim_findings(ctx: Any, frames: list[tuple[float, Path]]) -> list[Finding]:
    import cv2  # noqa: PLC0415

    rule = "R9c.mirror_parity"
    cs = _cs(ctx)
    out: list[Finding] = []
    spec = (cs.get("inputs") or {}).get("spec")
    fcproj = (cs.get("outputs") or {}).get("fcproj")
    started = cs.get("started_at")
    spec_m = Path(spec).stat().st_mtime if spec and Path(spec).is_file() else math.inf
    try:
        import datetime as _dt  # noqa: PLC0415
        t_start = _dt.datetime.fromisoformat(str(started)).timestamp()
    except (TypeError, ValueError):
        t_start = math.inf
    stale = [p.name for _, p in frames if p.stat().st_mtime < max(spec_m if math.isfinite(spec_m) else -math.inf, t_start)]
    out += _rep(rule, not stale and math.isfinite(t_start),
                f"qa_frames older than the spec / this compile (started_at {started!r}): {stale[:4]}")
    idx = [int(round(t * MASTER_FPS)) for t, _ in frames]
    got = ctx.sample_frames(idx, half=True)
    scores = []
    for (t, png), i in zip(frames, idx):
        qa = cv2.imread(str(png), cv2.IMREAD_GRAYSCALE)
        mf = got.get(i)
        if qa is None or mf is None:
            out += _rep(rule, False, f"qa frame {png.name} or master frame {i} not readable", t=t)
            continue
        mg = cv2.cvtColor(mf, cv2.COLOR_BGR2GRAY) if mf.ndim == 3 else mf
        s = ssim_gray(cv2.resize(qa, MIRROR_SIZE, interpolation=cv2.INTER_AREA),
                      cv2.resize(mg, MIRROR_SIZE, interpolation=cv2.INTER_AREA))
        scores.append(s)
        out += _rep(rule, s >= MIRROR_SSIM_MIN, f"qa frame {png.name} vs master SSIM {s:.3f} < {MIRROR_SSIM_MIN}", t=t, value=s,
                    limit=MIRROR_SSIM_MIN)
    if scores:
        med = float(np.median(scores))
        out += _rep(rule, med >= MIRROR_SSIM_MEDIAN_MIN, f"median qa vs master SSIM {med:.3f} < {MIRROR_SSIM_MEDIAN_MIN}",
                    value=med, limit=MIRROR_SSIM_MEDIAN_MIN)
    return out


def stale_fcproj(ctx: Any) -> list[Finding]:
    """R9c: the .fcproj must be newer than (or as new as) the spec it was compiled from; runs with or without qa_frames."""
    rule = "R9c.mirror_parity"
    cs = _cs(ctx)
    spec = (cs.get("inputs") or {}).get("spec")
    fcproj = (cs.get("outputs") or {}).get("fcproj")
    spec_m = Path(spec).stat().st_mtime if spec and Path(spec).is_file() else math.inf
    fc_m = Path(fcproj).stat().st_mtime if fcproj and Path(fcproj).is_file() else -math.inf
    return _rep(rule, fc_m >= spec_m, f".fcproj {fcproj} is older than the spec {spec} (stale mirror)")


def check_mirror_parity(ctx: Any) -> list[Finding]:
    rule = "R9c.mirror_parity"
    out = stale_fcproj(ctx) + tuple_parity(ctx)
    frames = _qa_frames(ctx)
    if not frames:
        return out + _rep(rule, False, "compile qa_frames are missing (FilmCraft offline?): the mirror SSIM is unmeasured; "
                                       "WAIVED unless the user approved filmcraft_cli.py --allow-offline for R9c")
    return out + _ssim_findings(ctx, frames)


def implicit_waivers(ctx: Any) -> list[dict]:
    """Waivers master_gate must add to waivers_used: R9c `--allow-offline` when qa_frames are missing and tuple parity holds.
    R9c is a Track B rule (the .fcproj mirror of the 8-gate compile); Track A has no qa_frames and does not run R9c, so it never
    gets this waiver (it made every Track A master WAIVED, exit 3, although all five Track A rules were clean)."""
    if getattr(ctx, "track", "B") != "B":
        return []
    if _qa_frames(ctx) or tuple_parity(ctx) or stale_fcproj(ctx):
        return []
    return [dict(OFFLINE_WAIVER)]


CHECKS: list[Check] = [
    Check(("R3c.master_loudness",), check_master_loudness, ("A", "B")),
    Check(("R3d.look_s_profile_lock",), check_profile_lock, ("B",)),
    Check(("R9a.audio_binding",), check_audio_binding, ("A", "B")),
    Check(("R9c.mirror_parity",), check_mirror_parity, ("B",)),
]
