#!/usr/bin/env python3
"""sfx_cue_engine.py — Peak-Aligned SFX Cue Engine for EffectCraft SaaS Motion.

Resolves SFX cue sheets (short asset names via asset_resolver.py or direct paths),
measures the exact acoustic apex (peak_sec) via FFmpeg PCM decoding (with wave fallback),
aligns whooshes/impacts so their apex hits the target cut frame 100% accurately,
trims & applies clean fade-out to 48kHz stereo WAVs, and emits:
  - <out-dir>/trimmed/<id>.wav      (trimmed/faded 48kHz stereo WAVs)
  - <out-dir>/sfx_timeline.json     (machine-readable SFX cue timeline)
  - <out-dir>/sfx_timeline.jsx      (pure ES3 ExtendScript SFX_TIMELINE + SAAS.placeSfxTimeline)
  - <out-dir>/AUDIO-CREDITS.md      (human-readable cue sheet & attribution table)

CLI Usage:
    python3 sfx_cue_engine.py --cues cues.json --out-dir ./sfx_mix
    python3 sfx_cue_engine.py --cues cues.json --out-dir ./sfx_mix --project-dir ./my_project
"""

from __future__ import annotations

import argparse
import array
import json
import math
import os
import re
import shutil
import subprocess
import sys
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
DEFAULT_SAMPLE_RATE = 48000
DEFAULT_MAX_DUR = 2.5
DEFAULT_FADE_OUT = 0.15
DEFAULT_GAIN_DB = -12.0

_SAFE_ID_RE = re.compile(r"[^A-Za-z0-9_-]+")


class SfxEngineError(RuntimeError):
    """Raised on fatal SFX cue engine configuration or processing failures."""


def sanitize_id(raw_id: str, index: int) -> str:
    cleaned = _SAFE_ID_RE.sub("_", str(raw_id or "").strip()).strip("_")
    return cleaned or f"sfx_{index:02d}"


def _find_binary(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    candidate = Path.home() / ".local" / "bin" / name
    if candidate.is_file() and os.access(candidate, os.X_OK):
        return str(candidate)
    return None


def _import_sibling(module_name: str) -> Any | None:
    import importlib
    if str(SCRIPT_DIR) not in sys.path:
        sys.path.insert(0, str(SCRIPT_DIR))
    try:
        mod = importlib.import_module(module_name)
        return mod
    except Exception as exc:
        sys.stderr.write(f"[sfx_cue_engine] sibling import {module_name!r} failed: {exc}\n")
        return None


def resolve_sfx_source(
    sfx_ref: str,
    cues_dir: Path | None = None,
    project_dir: Path | None = None,
) -> dict[str, Any]:
    """Resolve an SFX reference (absolute/relative path, asset name, or category)."""
    raw = str(sfx_ref or "").strip()
    if not raw:
        return {"found": False, "query": raw, "error": "empty sfx reference"}

    # Strip optional namespace prefix like "sfx:ui-whoosh"
    lookup = raw[4:].strip() if raw.lower().startswith("sfx:") else raw

    # 1. Direct filesystem path check (absolute, ~, cues-relative, project-relative)
    expanded = Path(lookup).expanduser()
    direct_candidates: list[Path] = []
    if expanded.is_absolute():
        direct_candidates.append(expanded)
    else:
        if cues_dir is not None:
            direct_candidates.append((cues_dir / expanded).resolve())
        if project_dir is not None:
            direct_candidates.append((project_dir / expanded).resolve())
        direct_candidates.append(expanded.resolve())

    for cand in direct_candidates:
        if cand.is_file():
            return {
                "found": True,
                "path": str(cand.resolve()),
                "source": "direct_path",
                "matched_by": "path",
                "asset_id": cand.stem,
                "query": raw,
            }

    # 2. Resolve via asset_resolver.py (Tier 1 resources -> Tier 2 project -> Tier 3 library)
    resolver = _import_sibling("asset_resolver")
    if resolver is not None and hasattr(resolver, "resolve_asset"):
        try:
            res = resolver.resolve_asset(
                lookup,
                category="sfx",
                project_dir=project_dir,
            )
            if isinstance(res, dict) and res.get("found") and res.get("path"):
                p = Path(str(res["path"])).resolve()
                if p.is_file():
                    return {
                        "found": True,
                        "path": str(p),
                        "source": str(res.get("source") or "asset_resolver"),
                        "matched_by": str(res.get("matched_by") or "resolver"),
                        "asset_id": str(res.get("id") or p.stem),
                        "query": raw,
                    }
        except Exception:
            sys.stderr.write("[sfx_cue_engine] ignored exception at line 131\n")

    # 3. Fallback to sfx_picker.py if lookup matches a category (e.g. "whoosh", "click")
    picker = _import_sibling("sfx_picker")
    if picker is not None and hasattr(picker, "pick_sfx"):
        cats = tuple(getattr(picker, "CATEGORIES", ()))
        key = lookup.lower().strip()
        if key in cats:
            try:
                files = picker.pick_sfx(key, limit=1)
                if files:
                    p = Path(files[0]).resolve()
                    if p.is_file():
                        return {
                            "found": True,
                            "path": str(p),
                            "source": "sfx_picker",
                            "matched_by": "category",
                            "asset_id": p.stem,
                            "query": raw,
                        }
            except Exception:
                sys.stderr.write("[sfx_cue_engine] ignored exception at line 153\n")

    return {"found": False, "query": raw, "error": f"could not resolve SFX: {raw!r}"}


def _decode_pcm_mono_s16le(audio_path: Path, sample_rate: int = DEFAULT_SAMPLE_RATE) -> tuple[array.array, int]:
    """Decode audio to mono signed 16-bit PCM array via ffmpeg, falling back to wave stdlib."""
    ffmpeg = _find_binary("ffmpeg")
    if ffmpeg:
        cmd = [
            ffmpeg,
            "-v",
            "error",
            "-i",
            str(audio_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            str(sample_rate),
            "-f",
            "s16le",
            "pipe:1",
        ]
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=600)
        if proc.returncode == 0 and proc.stdout:
            buf = proc.stdout
            if len(buf) % 2 == 1:
                buf = buf[:-1]
            samples = array.array("h")
            samples.frombytes(buf)
            if sys.byteorder != "little":
                samples.byteswap()
            return samples, sample_rate

    # Stdlib wave fallback for uncompressed PCM WAV
    if audio_path.suffix.lower() == ".wav":
        with wave.open(str(audio_path), "rb") as wf:
            nch = wf.getnchannels()
            sw = wf.getsampwidth()
            sr = wf.getframerate()
            raw = wf.readframes(wf.getnframes())
            if sw != 2:
                raise SfxEngineError(
                    f"wave fallback requires 16-bit PCM WAV (got {sw * 8}-bit) and ffmpeg is unavailable"
                )
            arr = array.array("h")
            arr.frombytes(raw)
            if sys.byteorder != "little":
                arr.byteswap()
            if nch == 1:
                return arr, sr
            mono = array.array("h")
            for i in range(0, len(arr) - (nch - 1), nch):
                total = 0
                for c in range(nch):
                    total += arr[i + c]
                mono.append(int(total / nch))
            return mono, sr

    raise SfxEngineError(f"failed to decode audio {audio_path}: ffmpeg unavailable or decode error")


def detect_audio_peak(audio_path: Path, sample_rate: int = DEFAULT_SAMPLE_RATE) -> dict[str, Any]:
    """Measure duration, raw sample peak, and smoothed perceptual apex (peak_sec)."""
    samples, sr = _decode_pcm_mono_s16le(audio_path, sample_rate=sample_rate)
    n = len(samples)
    if n == 0 or sr <= 0:
        return {
            "duration_sec": 0.0,
            "peak_sec": 0.0,
            "sample_peak_sec": 0.0,
            "peak_dbfs": -96.0,
            "sample_rate": sr or sample_rate,
            "samples": 0,
        }

    duration_sec = n / float(sr)

    # 1. Raw sample peak & prefix sum of squared amplitudes for O(N) RMS envelope
    max_abs = 0
    max_abs_idx = 0
    prefix_sq: list[int] = [0] * (n + 1)
    acc = 0
    for i, s in enumerate(samples):
        a = -s if s < 0 else s
        if a > max_abs:
            max_abs = a
            max_abs_idx = i
        acc += s * s
        prefix_sq[i + 1] = acc

    sample_peak_sec = max_abs_idx / float(sr)
    if max_abs > 0:
        peak_dbfs = round(20.0 * math.log10(max_abs / 32768.0), 2)
    else:
        peak_dbfs = -96.0

    # 2. Short sliding RMS window to locate true perceptual energy apex
    #    - 4ms window for crisp short transients (<= 0.20s, e.g. click/switch)
    #    - 12ms window for swells/whooshes/impacts (> 0.20s)
    win_sec = 0.004 if duration_sec <= 0.20 else 0.012
    win_samples = max(1, min(n, int(round(sr * win_sec))))
    hop_samples = max(1, int(round(sr * 0.001)))  # 1ms resolution

    best_energy = -1
    best_start = 0
    last_start = n - win_samples
    pos = 0
    while pos <= last_start:
        energy = prefix_sq[pos + win_samples] - prefix_sq[pos]
        if energy > best_energy:
            best_energy = energy
            best_start = pos
        pos += hop_samples
    if last_start >= 0:
        tail_energy = prefix_sq[n] - prefix_sq[last_start]
        if tail_energy > best_energy:
            best_energy = tail_energy
            best_start = last_start

    # Center of the peak-energy window
    rms_peak_sec = (best_start + (win_samples * 0.5)) / float(sr)
    rms_peak_sec = min(duration_sec, max(0.0, rms_peak_sec))

    return {
        "duration_sec": round(duration_sec, 4),
        "peak_sec": round(rms_peak_sec, 4),
        "sample_peak_sec": round(sample_peak_sec, 4),
        "peak_dbfs": peak_dbfs,
        "sample_rate": sr,
        "samples": n,
    }


def trim_and_fade_audio(
    src_path: Path,
    out_wav: Path,
    trim_start: float,
    target_dur: float,
    fade_in: float = 0.0,
    fade_out: float = 0.0,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
) -> Path:
    """Trim and fade audio using FFmpeg into a 48kHz stereo PCM s16le WAV."""
    ffmpeg = _find_binary("ffmpeg")
    if not ffmpeg:
        raise SfxEngineError("ffmpeg is required for trimming/fading SFX clips")

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    filters: list[str] = []

    dur = max(0.02, float(target_dur))
    if fade_in > 0.0:
        fi = min(fade_in, dur * 0.45)
        filters.append(f"afade=t=in:st=0:d={fi:.4f}")
    if fade_out > 0.0:
        fo = min(fade_out, dur * 0.85)
        fo_st = max(0.0, dur - fo)
        filters.append(f"afade=t=out:st={fo_st:.4f}:d={fo:.4f}")

    cmd = [ffmpeg, "-y", "-v", "error"]
    if trim_start > 0.0:
        cmd += ["-ss", f"{trim_start:.4f}"]
    cmd += ["-i", str(src_path), "-vn", "-t", f"{dur:.4f}"]
    if filters:
        cmd += ["-af", ",".join(filters)]
    cmd += [
        "-ar",
        str(sample_rate),
        "-ac",
        "2",
        "-c:a",
        "pcm_s16le",
        str(out_wav),
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=600, encoding="utf-8", errors="replace")
    if proc.returncode != 0 or not out_wav.is_file():
        raise SfxEngineError(f"ffmpeg trim/fade failed for {src_path}: {proc.stderr.strip()}")
    return out_wav.resolve()


def _es3_escape_str(s: str) -> str:
    out: list[str] = []
    for ch in s:
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def _to_es3_literal(val: Any, indent: int = 0) -> str:
    pad = "  " * indent
    inner_pad = "  " * (indent + 1)
    if val is None:
        return "null"
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, (int, float)):
        if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
            return "0"
        return repr(val)
    if isinstance(val, str):
        return _es3_escape_str(val)
    if isinstance(val, list):
        if not val:
            return "[]"
        items = [f"{inner_pad}{_to_es3_literal(v, indent + 1)}" for v in val]
        return "[\n" + ",\n".join(items) + "\n" + pad + "]"
    if isinstance(val, dict):
        if not val:
            return "{}"
        pairs = [
            f"{inner_pad}{_es3_escape_str(str(k))}: {_to_es3_literal(v, indent + 1)}"
            for k, v in val.items()
        ]
        return "{\n" + ",\n".join(pairs) + "\n" + pad + "}"
    return _es3_escape_str(str(val))


def build_sfx_timeline_jsx(timeline: dict[str, Any]) -> str:
    """Emit pure ES3 ExtendScript defining var SFX_TIMELINE and SAAS.placeSfxTimeline."""
    jsx_payload = {
        "schema_version": timeline["schema_version"],
        "out_dir": timeline["out_dir"],
        "cue_count": timeline["cue_count"],
        "cues": [
            {
                "id": c["id"],
                "scene": c.get("scene") or "",
                "sfx": c["sfx"],
                "align": c["align"],
                "target_time": c["target_time"],
                "start_time": c["start_time"],
                "end_time": c["end_time"],
                "peak_sec": c["peak_sec"],
                "duration": c["duration"],
                "gain_db": c["gain_db"],
                "file": c["placed_path"],
                "source_file": c["source_path"],
                "trimmed": c["trimmed"],
                "note": c.get("note") or "",
            }
            for c in timeline["cues"]
            if c.get("ok") and c.get("placed_path")
        ],
    }
    by_id: dict[str, Any] = {}
    for entry in jsx_payload["cues"]:
        by_id[entry["id"]] = entry
    jsx_payload["by_id"] = by_id

    lines = [
        "// Auto-generated by sfx_cue_engine.py (Pure ExtendScript ES3)",
        "// Usage: SAAS.placeSfxTimeline(mainComp, SFX_TIMELINE);",
        "var SFX_TIMELINE = " + _to_es3_literal(jsx_payload, 0) + ";",
        "",
        "function _placeSfxTimelineImpl(comp, timeline, opts) {",
        "  opts = opts || {};",
        "  var tl = timeline || SFX_TIMELINE;",
        "  var placed = [];",
        "  if (!comp || !tl || !tl.cues || !tl.cues.length) return placed;",
        "  var gainOffset = (opts.gainOffsetDb !== undefined) ? opts.gainOffsetDb : 0;",
        "  var timeOffset = (opts.timeOffsetSec !== undefined) ? opts.timeOffsetSec : 0;",
        "  var filterScene = opts.scene || null;",
        "  for (var i = 0; i < tl.cues.length; i++) {",
        "    var cue = tl.cues[i];",
        "    if (!cue || !cue.file) continue;",
        "    if (filterScene && cue.scene !== filterScene) continue;",
        "    var tStart = (cue.start_time !== undefined ? cue.start_time : (cue.target_time || 0)) + timeOffset;",
        "    if (tStart < 0) tStart = 0;",
        "    var gDb = (cue.gain_db !== undefined ? cue.gain_db : -12) + gainOffset;",
        "    var L = null;",
        "    if (typeof SAAS !== 'undefined' && SAAS && typeof SAAS.addSfx === 'function') {",
        "      L = SAAS.addSfx(comp, cue.file, tStart, gDb);",
        "    } else {",
        "      try {",
        "        var item = app.project.importFile(new ImportOptions(new File(cue.file)));",
        "        if (item) {",
        "          L = comp.layers.add(item);",
        "          L.startTime = tStart;",
        "          try {",
        "            L.property('ADBE Audio Group').property('ADBE Audio Levels').setValue([gDb, gDb]);",
        "          } catch (eG) { }",
        "        }",
        "      } catch (eImp) { }",
        "    }",
        "    if (L) {",
        "      L.name = 'SFX_' + (cue.id || (i + 1));",
        "      placed.push({ id: cue.id, layer: L, start_time: tStart, target_time: cue.target_time, gain_db: gDb });",
        "    }",
        "  }",
        "  return placed;",
        "}",
        "",
        "if (typeof SAAS !== 'undefined' && SAAS && typeof SAAS.placeSfxTimeline !== 'function') {",
        "  SAAS.placeSfxTimeline = _placeSfxTimelineImpl;",
        "}",
        "",
    ]
    return "\n".join(lines)


def build_audio_credits_md(timeline: dict[str, Any]) -> str:
    """Generate AUDIO-CREDITS.md detailing every SFX cue, peak alignment, and source."""
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        "# Audio Credits & Peak-Aligned SFX Cue Sheet",
        "",
        f"- **Generated:** {ts}",
        f"- **Engine:** `sfx_cue_engine.py` (48kHz Stereo PCM s16le)",
        f"- **Total Cues:** {timeline['cue_count']} (Placed: {timeline['placed_count']}, Failed: {timeline['failed_count']})",
        "",
        "## SFX Timeline Table",
        "",
        "| Cue ID | Target (s) | Align | Peak Offset (s) | Placed Start (s) | Duration (s) | Gain (dB) | Trim / Fade | Source |",
        "| --- | ---: | :---: | ---: | ---: | ---: | ---: | --- | --- |",
    ]

    for cue in timeline["cues"]:
        cid = cue["id"]
        if not cue.get("ok"):
            lines.append(
                f"| `{cid}` | {cue['target_time']:.3f} | {cue['align']} | — | — | — | {cue['gain_db']:+.1f} | ERROR | {cue.get('error', 'unresolved')} |"
            )
            continue

        trim_note = "original"
        if cue["trimmed"]:
            parts = []
            if cue.get("trim_start", 0.0) > 0:
                parts.append(f"ss={cue['trim_start']:.2f}s")
            parts.append(f"dur={cue['duration']:.2f}s")
            if cue.get("fade_in", 0.0) > 0:
                parts.append(f"in={cue['fade_in']:.2f}s")
            if cue.get("fade_out", 0.0) > 0:
                parts.append(f"out={cue['fade_out']:.2f}s")
            trim_note = ", ".join(parts)

        src_name = Path(cue["source_path"]).name
        src_origin = cue.get("resolved_source") or "local"
        clamp_tag = " (clamped 0s)" if cue.get("clamped_to_zero") else ""
        lines.append(
            f"| `{cid}` | {cue['target_time']:.3f} | `{cue['align']}` | {cue['peak_sec']:.4f} | "
            f"{cue['start_time']:.4f}{clamp_tag} | {cue['duration']:.3f} | {cue['gain_db']:+.1f} | "
            f"{trim_note} | `{src_name}` ({src_origin}) |"
        )

    lines.extend(["", "## Source File Attribution", ""])
    seen_sources: dict[str, str] = {}
    for cue in timeline["cues"]:
        if cue.get("ok") and cue.get("source_path"):
            seen_sources[cue["source_path"]] = cue.get("resolved_source") or "local"

    if seen_sources:
        for sp, origin in sorted(seen_sources.items()):
            lines.append(f"- `{Path(sp).name}` — origin: `{origin}` (`{sp}`)")
    else:
        lines.append("- *(No resolved audio files)*")

    if timeline.get("warnings"):
        lines.extend(["", "## Warnings", ""])
        for w in timeline["warnings"]:
            lines.append(f"- {w}")

    lines.append("")
    return "\n".join(lines)


def process_cues(
    cues_spec: dict[str, Any] | list[dict[str, Any]],
    out_dir: Path,
    cues_dir: Path | None = None,
    project_dir: Path | None = None,
    default_max_dur: float = DEFAULT_MAX_DUR,
    default_fade_out: float = DEFAULT_FADE_OUT,
    default_gain_db: float = DEFAULT_GAIN_DB,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
    always_wav: bool = False,
    strict: bool = False,
) -> dict[str, Any]:
    """Resolve, peak-align, trim/fade, and export all cues."""
    if isinstance(cues_spec, list):
        raw_cues = cues_spec
        meta: dict[str, Any] = {}
    elif isinstance(cues_spec, dict):
        raw_cues = cues_spec.get("cues") or cues_spec.get("items") or []
        meta = {k: v for k, v in cues_spec.items() if k not in ("cues", "items")}
    else:
        raise SfxEngineError("cues JSON must be an object with 'cues' array or a JSON array")

    if not isinstance(raw_cues, list):
        raise SfxEngineError("'cues' must be a list of cue objects")

    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    trimmed_dir = out_dir / "trimmed"

    cues_out: list[dict[str, Any]] = []
    by_id: dict[str, dict[str, Any]] = {}
    warnings: list[str] = []
    used_ids: set[str] = set()
    placed_count = 0
    failed_count = 0

    for idx, raw_cue in enumerate(raw_cues, start=1):
        if not isinstance(raw_cue, dict):
            msg = f"Cue #{idx} is not a JSON object"
            if strict:
                raise SfxEngineError(msg)
            warnings.append(msg)
            failed_count += 1
            continue

        raw_id = str(raw_cue.get("id") or f"sfx_{idx:02d}")
        safe_id = sanitize_id(raw_id, idx)
        if safe_id in used_ids:
            safe_id = f"{safe_id}_{idx:02d}"
        used_ids.add(safe_id)

        target_time = float(raw_cue.get("time") if raw_cue.get("time") is not None else raw_cue.get("t", 0.0))
        align = str(raw_cue.get("align") or "start").strip().lower()
        if align == "apex":
            align = "peak"
        if align not in ("start", "peak", "end"):
            warnings.append(f"Cue '{raw_id}': unknown align '{align}', falling back to 'start'")
            align = "start"

        gain_db = float(
            raw_cue.get("gain_db")
            if raw_cue.get("gain_db") is not None
            else meta.get("default_gain_db", default_gain_db)
        )
        max_dur_val = raw_cue.get("max_dur")
        max_dur = float(max_dur_val) if max_dur_val is not None else float(meta.get("default_max_dur", default_max_dur))
        has_explicit_fade_out = raw_cue.get("fade_out") is not None
        fade_out = float(raw_cue["fade_out"]) if has_explicit_fade_out else default_fade_out
        fade_in = float(raw_cue.get("fade_in") or 0.0)
        explicit_trim_start = raw_cue.get("trim_start")
        explicit_trim_end = raw_cue.get("trim_end")
        force_trim = bool(raw_cue.get("trim"))
        sfx_ref = str(raw_cue.get("sfx") or raw_cue.get("file") or raw_cue.get("asset") or "")
        scene_id = str(raw_cue.get("scene") or "")
        note = str(raw_cue.get("note") or "")

        resolved = resolve_sfx_source(sfx_ref, cues_dir=cues_dir, project_dir=project_dir)
        if not resolved.get("found"):
            err = resolved.get("error") or f"unresolved SFX {sfx_ref!r}"
            if strict:
                raise SfxEngineError(f"Cue '{raw_id}': {err}")
            warnings.append(f"Cue '{raw_id}': {err}")
            failed_count += 1
            entry_err = {
                "ok": False,
                "id": raw_id,
                "safe_id": safe_id,
                "scene": scene_id,
                "sfx": sfx_ref,
                "align": align,
                "target_time": round(target_time, 4),
                "gain_db": round(gain_db, 2),
                "error": err,
                "note": note,
            }
            cues_out.append(entry_err)
            by_id[raw_id] = entry_err
            continue

        src_path = Path(resolved["path"])
        src_stats = detect_audio_peak(src_path, sample_rate=sample_rate)
        src_dur = float(src_stats["duration_sec"])
        src_peak_sec = float(src_stats["peak_sec"])

        # Decide whether trimming/fading is needed
        trim_start = float(explicit_trim_start) if explicit_trim_start is not None else 0.0
        if explicit_trim_end is not None:
            requested_dur = max(0.02, float(explicit_trim_end) - trim_start)
            if max_dur > 0:
                requested_dur = min(requested_dur, max_dur)
        else:
            requested_dur = max(0.02, src_dur - trim_start)
            if max_dur > 0 and requested_dur > max_dur:
                requested_dur = max_dur

        exceeds_max_dur = max_dur > 0 and (src_dur - trim_start) > (max_dur + 1e-4)
        needs_ffmpeg = (
            always_wav
            or force_trim
            or exceeds_max_dur
            or trim_start > 0.0
            or explicit_trim_end is not None
            or (has_explicit_fade_out and fade_out > 0.0)
            or fade_in > 0.0
        )

        # Smart peak-preserving trim window when cutting a long clip in peak mode
        if needs_ffmpeg and explicit_trim_start is None and exceeds_max_dur and align == "peak":
            if src_peak_sec > requested_dur * 0.85:
                trim_start = max(0.0, min(src_dur - requested_dur, src_peak_sec - requested_dur * 0.65))

        applied_fade_out = fade_out if needs_ffmpeg else 0.0
        applied_fade_in = fade_in if needs_ffmpeg else 0.0

        if needs_ffmpeg:
            out_wav = trimmed_dir / f"{safe_id}.wav"
            placed_path = trim_and_fade_audio(
                src_path=src_path,
                out_wav=out_wav,
                trim_start=trim_start,
                target_dur=requested_dur,
                fade_in=applied_fade_in,
                fade_out=applied_fade_out,
                sample_rate=sample_rate,
            )
            final_stats = detect_audio_peak(placed_path, sample_rate=sample_rate)
        else:
            placed_path = src_path
            final_stats = src_stats

        final_dur = float(final_stats["duration_sec"])
        final_peak_sec = float(final_stats["peak_sec"])

        # Compute aligned start_time
        clamped_to_zero = False
        if align == "peak":
            raw_start = target_time - final_peak_sec
            if raw_start < 0.0:
                clamped_to_zero = True
                warnings.append(
                    f"Cue '{raw_id}': target_time ({target_time:.3f}s) < peak_sec ({final_peak_sec:.4f}s); clamped start_time to 0.0s"
                )
            start_time = max(0.0, raw_start)
        elif align == "end":
            raw_start = target_time - final_dur
            if raw_start < 0.0:
                clamped_to_zero = True
            start_time = max(0.0, raw_start)
        else:
            start_time = max(0.0, target_time)

        start_time = round(start_time, 4)
        end_time = round(start_time + final_dur, 4)
        placed_count += 1

        entry: dict[str, Any] = {
            "ok": True,
            "id": raw_id,
            "safe_id": safe_id,
            "scene": scene_id,
            "sfx": sfx_ref,
            "asset_id": resolved.get("asset_id") or src_path.stem,
            "resolved_source": resolved.get("source") or "local",
            "matched_by": resolved.get("matched_by") or "direct",
            "source_path": str(src_path),
            "placed_path": str(placed_path),
            "align": align,
            "target_time": round(target_time, 4),
            "start_time": start_time,
            "end_time": end_time,
            "peak_sec": round(final_peak_sec, 4),
            "sample_peak_sec": round(float(final_stats["sample_peak_sec"]), 4),
            "peak_dbfs": final_stats["peak_dbfs"],
            "source_duration": round(src_dur, 4),
            "duration": round(final_dur, 4),
            "gain_db": round(gain_db, 2),
            "trimmed": bool(needs_ffmpeg),
            "trim_start": round(trim_start, 4),
            "fade_in": round(applied_fade_in, 4),
            "fade_out": round(applied_fade_out, 4),
            "clamped_to_zero": clamped_to_zero,
            "note": note,
        }
        cues_out.append(entry)
        by_id[raw_id] = entry

    timeline: dict[str, Any] = {
        "ok": failed_count == 0 or not strict,
        "schema_version": "4.0",
        "out_dir": str(out_dir),
        "sample_rate": sample_rate,
        "cue_count": len(cues_out),
        "placed_count": placed_count,
        "failed_count": failed_count,
        "cues": cues_out,
        "by_id": by_id,
        "warnings": warnings,
    }

    json_path = out_dir / "sfx_timeline.json"
    jsx_path = out_dir / "sfx_timeline.jsx"
    credits_path = out_dir / "AUDIO-CREDITS.md"

    timeline["timeline_json"] = str(json_path)
    timeline["timeline_jsx"] = str(jsx_path)
    timeline["credits_md"] = str(credits_path)

    json_path.write_text(json.dumps(timeline, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    jsx_path.write_text(build_sfx_timeline_jsx(timeline), encoding="utf-8")
    credits_path.write_text(build_audio_credits_md(timeline), encoding="utf-8")

    return timeline


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Peak-aligned SFX Cue Engine for EffectCraft SaaS motion projects."
    )
    ap.add_argument(
        "--cues",
        required=True,
        help="Path to input cues JSON file",
    )
    ap.add_argument(
        "--out-dir",
        required=True,
        help="Output directory for trimmed/ WAVs, sfx_timeline.json, sfx_timeline.jsx, AUDIO-CREDITS.md",
    )
    ap.add_argument(
        "--project-dir",
        default=None,
        help="Optional project directory for Tier-2 asset_resolver lookups",
    )
    ap.add_argument(
        "--default-max-dur",
        type=float,
        default=DEFAULT_MAX_DUR,
        help=f"Default maximum duration (seconds) before auto-trimming short SFX (default: {DEFAULT_MAX_DUR})",
    )
    ap.add_argument(
        "--default-fade-out",
        type=float,
        default=DEFAULT_FADE_OUT,
        help=f"Default fade-out duration (seconds) when trimming (default: {DEFAULT_FADE_OUT})",
    )
    ap.add_argument(
        "--default-gain-db",
        type=float,
        default=DEFAULT_GAIN_DB,
        help=f"Default gain in dB if omitted per cue (default: {DEFAULT_GAIN_DB})",
    )
    ap.add_argument(
        "--sample-rate",
        type=int,
        default=DEFAULT_SAMPLE_RATE,
        help=f"Output WAV sample rate (default: {DEFAULT_SAMPLE_RATE})",
    )
    ap.add_argument(
        "--always-wav",
        action="store_true",
        help="Always export every cue as 48kHz stereo WAV into <out-dir>/trimmed/",
    )
    ap.add_argument(
        "--strict",
        action="store_true",
        help="Exit non-zero if any cue fails to resolve or process",
    )
    args = ap.parse_args(argv)

    cues_path = Path(args.cues).expanduser().resolve()
    if not cues_path.is_file():
        print(
            json.dumps({"ok": False, "error": f"cues file not found: {cues_path}"}, ensure_ascii=False, indent=2)
        )
        return 2

    try:
        cues_spec = json.loads(cues_path.read_text(encoding="utf-8"))
        project_dir = Path(args.project_dir).expanduser().resolve() if args.project_dir else None
        result = process_cues(
            cues_spec=cues_spec,
            out_dir=Path(args.out_dir).expanduser(),
            cues_dir=cues_path.parent,
            project_dir=project_dir,
            default_max_dur=args.default_max_dur,
            default_fade_out=args.default_fade_out,
            default_gain_db=args.default_gain_db,
            sample_rate=args.sample_rate,
            always_wav=args.always_wav,
            strict=args.strict,
        )
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
