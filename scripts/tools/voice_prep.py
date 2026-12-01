#!/usr/bin/env python3
"""voice_prep.py (v10.0.0) — prepare the A-roll voice for the Look S mix (rule R3a.voice_prep, SPEC 1.3).

    voice_prep.py --input A.mp4|wav --out work/voice_prep.wav --audio-profile studio_14 --report work/voice_prep.json

Chain: HPF 70 Hz, then up to 6 closed-loop iterations of acompressor -> alimiter -> gain (ffmpeg filters). Every iteration
re-measures the rendered WAV itself (ebur128 integrated loudness, volumedetect sample peak, decoded clipped-sample count,
p99 gain reduction of the dynamics stage); nothing is trusted from the filter graph. The output must have:
  * sample peak in [voice_peak_dbfs.min + 0.08, voice_peak_dbfs.max - 0.08] = [-4.92, -3.08] dBFS (rules.json, compile margin)
  * integrated loudness (profile target - 0.2) +- 0.4 LU   (studio_14: -14.2 +- 0.4)
  * p99 gain reduction <= 6 dB (10 ms RMS blocks, signal blocks only)
  * 0 clipped samples
Otherwise exit 1 and no WAV is left at --out (a stale one is removed). The report is always written.
Exit: 0 ok, 1 R3a violated, 2 input error (missing / silent / no audio stream / ffmpeg failure).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

_TOOLS = Path(__file__).resolve().parent
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

import rules_ledger  # noqa: E402
from gate_api import EXIT_INPUT, EXIT_OK, EXIT_REJECTED, Finding, InputError  # noqa: E402

VERSION = "10.0.0"
RULES_JSON = _TOOLS.parent / "vendor" / "ovs_core" / "rules.json"
SR = 48000
VOICE_PREP_LUFS_OFFSET = -0.2      # loudness target = profile target_lufs + this
VOICE_PREP_LUFS_TOL = 0.4
VOICE_PREP_GR_P99_MAX_DB = 6.0
VOICE_PREP_CLIPPED_MAX = 0
VOICE_PREP_HPF_HZ = 70
VOICE_PREP_MAX_ITERS = 6
GR_BLOCK_S = 0.010
GR_SIGNAL_FLOOR_DB = -50.0         # blocks quieter than this (pre-dynamics) are not counted in the GR percentile
COMP = {"above_target_db": 6.0, "ratio": 2.5, "attack": 10, "release": 120, "knee": 4}  # threshold = target LUFS + 6 dB
LIMITER_ATTACK_MS, LIMITER_RELEASE_MS = 2, 40
FFMPEG_TIMEOUT_S = 1800
PROBE_TIMEOUT_S = 120
CLIP_LEVEL = 32767.0 / 32768.0     # pcm_s16le full scale


# ----------------------------------------------------------------------------- ffmpeg helpers
def _run(cmd: list[str], timeout: float, what: str) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(cmd, capture_output=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired as exc:
        raise InputError(f"{cmd[0]} timed out after {timeout} s ({what})") from exc
    except OSError as exc:
        raise InputError(f"{cmd[0]} not runnable ({exc}): install ffmpeg / ffprobe on PATH") from exc


def _err_text(r: subprocess.CompletedProcess) -> str:
    return r.stderr.decode("utf-8", errors="replace") if isinstance(r.stderr, bytes) else str(r.stderr or "")


def audio_channels(path: Path) -> int:
    r = _run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=channels", "-of", "csv=p=0", str(path)],
             PROBE_TIMEOUT_S, f"probe {path.name}")
    out = r.stdout.decode("utf-8", errors="replace").strip() if isinstance(r.stdout, bytes) else ""
    if r.returncode != 0 or not out:
        raise InputError(f"{path}: no audio stream ({_err_text(r).strip()[-200:]})")
    try:
        return max(1, min(2, int(out.splitlines()[0])))
    except ValueError as exc:
        raise InputError(f"{path}: unreadable channel count {out!r}") from exc


def decode(path: Path, af: str | None, channels: int) -> np.ndarray:
    """float32 samples (n x channels) at 48 kHz after the optional filter graph `af`."""
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-v", "error", "-i", str(path), "-vn"]
    if af:
        cmd += ["-af", af]
    cmd += ["-ac", str(channels), "-ar", str(SR), "-f", "f32le", "pipe:1"]
    r = _run(cmd, FFMPEG_TIMEOUT_S, f"decode {path.name}")
    if r.returncode != 0:
        raise InputError(f"ffmpeg could not decode {path}: {_err_text(r).strip()[-300:]}")
    x = np.frombuffer(r.stdout, dtype=np.float32)
    return x.reshape(-1, channels) if x.size else np.zeros((0, channels), np.float32)


def measure_file(path: Path, af: str | None = None) -> dict:
    """Integrated loudness (ebur128) and sample peak (volumedetect max_volume) measured by ffmpeg on the file."""
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-i", str(path), "-vn"]
    chain = ",".join(x for x in (af, "ebur128=peak=sample", "volumedetect") if x)
    r = _run(cmd + ["-af", chain, "-f", "null", "-"], FFMPEG_TIMEOUT_S, f"measure {path.name}")
    err = _err_text(r)
    if r.returncode != 0:
        raise InputError(f"ffmpeg could not measure {path}: {err.strip()[-300:]}")
    summ = err[err.rfind("Summary:"):] if "Summary:" in err else ""
    m_i = re.search(r"I:\s*(-?[\d.]+|-?inf)\s*LUFS", summ)
    m_p = re.search(r"max_volume:\s*(-?[\d.]+|-?inf)\s*dB", err)
    if not m_i or not m_p:
        raise InputError(f"ebur128 / volumedetect output not parsed for {path}")
    lufs = -math.inf if "inf" in m_i.group(1) else float(m_i.group(1))
    peak = -math.inf if "inf" in m_p.group(1) else float(m_p.group(1))
    return {"lufs": lufs, "sample_peak_dbfs": peak}


def _block_rms_db(x: np.ndarray) -> np.ndarray:
    n = int(round(GR_BLOCK_S * SR))
    k = x.shape[0] // n
    if k == 0:
        return np.zeros(0)
    blocks = x[: k * n].astype(np.float64).reshape(k, n, -1)
    rms = np.sqrt(np.mean(blocks ** 2, axis=(1, 2)))
    return 20.0 * np.log10(np.maximum(rms, 1e-12))


def gain_reduction_p99(pre: np.ndarray, post: np.ndarray) -> float:
    """p99 of the dynamics-stage gain reduction (dB) over 10 ms RMS blocks whose pre-dynamics level is above -50 dBFS."""
    n = min(pre.shape[0], post.shape[0])
    a, b = _block_rms_db(pre[:n]), _block_rms_db(post[:n])
    sel = a > GR_SIGNAL_FLOOR_DB
    if not np.any(sel):
        return math.inf
    return float(np.percentile(np.maximum(a[sel] - b[sel], 0.0), 99))


# ----------------------------------------------------------------------------- rule
def voice_window(rules_path: Path = RULES_JSON) -> tuple[float, float]:
    """[voice_peak_dbfs.min + margin, voice_peak_dbfs.max - margin] with compile's VOICE_PEAK_INNER_MARGIN_DB."""
    from compile_and_verify import VOICE_PEAK_INNER_MARGIN_DB  # noqa: PLC0415  (single source of the 0.08 dB margin)

    try:
        vp = json.loads(Path(rules_path).read_text(encoding="utf-8"))["params"]["audio"]["voice_peak_dbfs"]
    except (OSError, ValueError, KeyError) as exc:
        raise InputError(f"cannot read voice_peak_dbfs from {rules_path}: {exc}") from exc
    return float(vp["min"]) + VOICE_PEAK_INNER_MARGIN_DB, float(vp["max"]) - VOICE_PEAK_INNER_MARGIN_DB


def profile_target(audio_profile: str) -> float:
    from compile_and_verify import resolve_audio_profile  # noqa: PLC0415

    try:
        return float(resolve_audio_profile(audio_profile)["target_lufs"]) + VOICE_PREP_LUFS_OFFSET
    except ValueError as exc:
        raise InputError(str(exc)) from exc


def check_output(m: dict, window: tuple[float, float], target_lufs: float) -> list[Finding]:
    """R3a findings for the measured output `m` (lufs, sample_peak_dbfs, gr_p99_db, clipped)."""
    lo, hi = window
    peak, lufs, gr, clipped = m["sample_peak_dbfs"], m["lufs"], m["gr_p99_db"], m["clipped"]
    out = [
        rules_ledger.report("R3a.voice_prep", math.isfinite(peak) and lo <= peak <= hi,
                            f"sample peak {peak:.2f} dBFS outside [{lo:.2f}, {hi:.2f}]", value=peak if math.isfinite(peak) else None),
        rules_ledger.report("R3a.voice_prep", math.isfinite(lufs) and abs(lufs - target_lufs) <= VOICE_PREP_LUFS_TOL,
                            f"integrated loudness {lufs:.2f} LUFS outside {target_lufs:.1f} +- {VOICE_PREP_LUFS_TOL} LU",
                            value=lufs if math.isfinite(lufs) else None, limit=target_lufs),
        rules_ledger.report("R3a.voice_prep", math.isfinite(gr) and gr <= VOICE_PREP_GR_P99_MAX_DB,
                            f"p99 gain reduction {gr:.2f} dB > {VOICE_PREP_GR_P99_MAX_DB} dB (the voice needs more than "
                            "light dynamics to reach the window: fix the recording)",
                            value=gr if math.isfinite(gr) else None, limit=VOICE_PREP_GR_P99_MAX_DB),
        rules_ledger.report("R3a.voice_prep", clipped <= VOICE_PREP_CLIPPED_MAX, f"{clipped} clipped samples",
                            value=float(clipped), limit=float(VOICE_PREP_CLIPPED_MAX)),
    ]
    return [f for f in out if f is not None]


# ----------------------------------------------------------------------------- chain
def _db_to_lin(db: float) -> float:
    return 10.0 ** (db / 20.0)


def dynamics_chain(pre_gain_db: float, limit_db: float, target_lufs: float) -> tuple[str, str]:
    """(pre-dynamics graph, full graph without the final gain)."""
    pre = f"highpass=f={VOICE_PREP_HPF_HZ},volume={pre_gain_db:.3f}dB"
    thr = min(0.0, target_lufs + COMP["above_target_db"])
    comp = (f"acompressor=threshold={_db_to_lin(thr):.6f}:ratio={COMP['ratio']}:attack={COMP['attack']}:"
            f"release={COMP['release']}:knee={COMP['knee']}:makeup=1")
    lim = (f"alimiter=limit={_db_to_lin(limit_db):.6f}:level=disabled:attack={LIMITER_ATTACK_MS}:"
           f"release={LIMITER_RELEASE_MS}:latency=1")
    return pre, f"{pre},{comp},{lim}"


def render(src: Path, out: Path, graph: str, post_gain_db: float, channels: int) -> None:
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-v", "error", "-y", "-i", str(src), "-vn",
           "-af", f"{graph},volume={post_gain_db:.3f}dB", "-ac", str(channels), "-ar", str(SR), "-c:a", "pcm_s16le", str(out)]
    r = _run(cmd, FFMPEG_TIMEOUT_S, f"render {out.name}")
    if r.returncode != 0 or not out.is_file():
        raise InputError(f"ffmpeg could not render {out}: {_err_text(r).strip()[-300:]}")


def prepare(src: Path, out_tmp: Path, audio_profile: str) -> tuple[dict, list[dict], list[Finding]]:
    """Closed loop. Returns (final metrics, iteration rows, final R3a findings). The WAV is left at out_tmp."""
    channels = audio_channels(src)
    window = voice_window()
    target = profile_target(audio_profile)
    limit_db = (window[0] + window[1]) / 2.0
    hpf_m = measure_file(src, f"highpass=f={VOICE_PREP_HPF_HZ}")
    if not math.isfinite(hpf_m["lufs"]):
        raise InputError(f"{src}: the voice is silent (integrated loudness {hpf_m['lufs']})")
    pre_gain, post_gain = target - hpf_m["lufs"], 0.0
    prev: tuple[float, float] | None = None   # (pre_gain, lufs) of the previous iteration, for a secant step
    rows: list[dict] = []
    findings: list[Finding] = []
    metrics: dict = {}
    for it in range(1, VOICE_PREP_MAX_ITERS + 1):
        pre_graph, graph = dynamics_chain(pre_gain, limit_db, target)
        render(src, out_tmp, graph, post_gain, channels)
        m = measure_file(out_tmp)
        y = decode(out_tmp, None, channels)
        m["clipped"] = int(np.count_nonzero(np.abs(y) >= CLIP_LEVEL))
        m["gr_p99_db"] = gain_reduction_p99(decode(src, pre_graph, channels), decode(src, graph, channels))
        metrics = {k: (round(v, 3) if isinstance(v, float) and math.isfinite(v) else v) for k, v in m.items()}
        rows.append({"iter": it, "pre_gain_db": round(pre_gain, 3), "post_gain_db": round(post_gain, 3), **metrics})
        findings = check_output(m, window, target)
        if not findings:
            break
        if not math.isfinite(m["lufs"]):
            break
        d_lufs = target - m["lufs"]
        if abs(d_lufs) > VOICE_PREP_LUFS_TOL / 2:
            # the limiter holds the peak, so more drive raises the loudness by less than 1 dB / dB: secant step, 1x..4x
            slope = (m["lufs"] - prev[1]) / (pre_gain - prev[0]) if prev and abs(pre_gain - prev[0]) > 1e-6 else 1.0
            prev = (pre_gain, m["lufs"])
            pre_gain += d_lufs / min(1.0, max(0.25, slope))
        elif math.isfinite(m["sample_peak_dbfs"]) and not (window[0] <= m["sample_peak_dbfs"] <= window[1]):
            post_gain += limit_db - m["sample_peak_dbfs"]
        else:
            break                               # loudness and peak are in; only GR / clipping fail: more drive cannot help
    return metrics, rows, findings


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def verify_prepared(voice: Path, report: Path) -> dict:
    """For spec_from_plan --voice: the voice_prep report must say ok and hash the same WAV. InputError otherwise."""
    if not Path(voice).is_file():
        raise InputError(f"--voice file not found: {voice}")
    try:
        doc = json.loads(Path(report).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InputError(f"voice_prep report missing or unreadable ({report}): run voice_prep.py first (R3a): {exc}") from exc
    if not isinstance(doc, dict) or doc.get("ok") is not True or doc.get("tool") != "voice_prep":
        raise InputError(f"voice_prep report {report} is not a passing voice_prep report (R3a)")
    if doc.get("out_sha256") != sha256_file(Path(voice)):
        raise InputError(f"{voice} is not the WAV that voice_prep verified ({report}: sha256 differs; R3a)")
    return doc


# ----------------------------------------------------------------------------- CLI
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=f"voice_prep v{VERSION}: HPF + closed-loop compressor / limiter / gain so the voice "
                                             "lands in the R3a window (exit 0 ok, 1 R3a violated, 2 input error).")
    ap.add_argument("--input", required=True, type=Path, help="A-roll video or voice audio")
    ap.add_argument("--out", required=True, type=Path, help="prepared voice WAV (pcm_s16le 48 kHz), e.g. work/voice_prep.wav")
    ap.add_argument("--audio-profile", default="studio_14", help="presets/profile_overrides.json audio profile (default studio_14)")
    ap.add_argument("--report", required=True, type=Path, help="JSON report, e.g. work/voice_prep.json")
    args = ap.parse_args(argv)

    out: Path = args.out
    tmp = out.with_name(f".{out.stem}.tmp{out.suffix or '.wav'}")
    report = {"tool": "voice_prep", "version": VERSION, "ok": False, "input": str(args.input), "out": str(out),
              "audio_profile": args.audio_profile, "iterations": [], "findings": []}
    code = EXIT_REJECTED
    try:
        if not args.input.is_file():
            raise InputError(f"--input not found: {args.input}")
        out.parent.mkdir(parents=True, exist_ok=True)
        report["window_dbfs"] = list(voice_window())
        report["target_lufs"] = round(profile_target(args.audio_profile), 3)
        metrics, rows, findings = prepare(args.input, tmp, args.audio_profile)
        report.update({"metrics": metrics, "iterations": rows,
                       "findings": [{"rule": f.rule, "severity": f.severity, "detail": f.detail} for f in findings]})
        errors = [f for f in findings if f.severity == "error"]
        if errors:
            for f in errors:
                print(f"[FAIL] {f.rule}: {f.detail}", file=sys.stderr)
        else:
            os.replace(tmp, out)
            report["ok"] = True
            report["out_sha256"] = sha256_file(out)
            code = EXIT_OK
    except InputError as exc:
        report["error"] = str(exc)
        print(f"[FAIL] voice_prep: {exc}", file=sys.stderr)
        code = EXIT_INPUT
    finally:
        if code != EXIT_OK:
            for p in (tmp, out):
                if p.exists():
                    p.unlink()
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if code == EXIT_OK:
        m = report["metrics"]
        print(f"[PASS] voice_prep -> {out}: I={m['lufs']} LUFS, peak={m['sample_peak_dbfs']} dBFS, "
              f"GR p99={m['gr_p99_db']} dB, clipped={m['clipped']} ({len(report['iterations'])} iteration(s))")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
