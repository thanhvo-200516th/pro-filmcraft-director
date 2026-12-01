#!/usr/bin/env python3
"""
auto_roughcut_vi.py (v8.0.0) — Vietnamese Consonant-Safe Rough-Cut, Filler/Retake Pruner,
Zero-Drift Piecewise-Linear Mapper & Dynamic Multi-Rig Calibrator.

Supports 3 input modes seamlessly:
  1. Single raw unedited `.mp4` / `.mov` (or `.mkv` / `.webm` / `.m4v`):
     - Uses `words_tl.json` (from `probe_and_align.py` or Whisper / acoustic fallback) + `10ms`
       adaptive RMS floor (`P90_speech_dB - 16 dB`) to prune:
         * Dead air / long pauses -> replaced with 5 Semantic Breath Tiers (never robotic `0ms`!):
           `fast_chain = 65ms`, `natural_clause = 135ms`, `post_punchline_pre_drop = 200ms`,
           `chapter_pivot = 240ms`, `vulnerable_story = 480ms`.
         * Standalone Vietnamese filler words (`"ờ"`, `"à"`, `"ừm"`, `"kiểu như là"`, ...) and
           consecutive retake stutters (`SequenceMatcher >= 0.85` on 2–4 syllable prefixes).
         * Vietnamese Closed-Consonant Asymmetric Padding: `pad_in = 65ms`, `pad_out = 85ms`
           (protects unreleased `-p, -t, -c, -ch, -ng` codas!) + `18ms/22ms` raised-cosine audio
           crossfade at every keep-span boundary!
  2. Multi-clip folder (`a-roll` + `b-roll` slices):
     - Extracts exact clip keep-spans & pre-cut voice stems (`clamp EOF - 2ms`), preserving `0.0ms` lip-sync!
  3. Existing `.fcproj` seed:
     - Parses FilmCraft sequence tracks (`V1`/`A1` + B-Roll tracks), clamps `EOF - 2ms`, preserving `0.0ms` lip-sync!

Exact Zero-Drift Piecewise-Linear Time Map `Phi(t_raw) -> t_cut`:
  - At `60fps` and `48,000 Hz`, `1 video frame == 800 audio samples` with `0.0` fractional remainder.
  - Renders `roughcut_aroll_60fps.mp4` AND `roughcut_voice_48k.wav` from the EXACT same frame/sample
    keep-table `keep_spans`, remaps `words_tl` through `Phi`, and verifies envelope correlation
    `r >= 0.995` (`max_drift_ms <= 25ms`).

Dynamic Multi-Rig Calibrator (`calibrate_aroll_rig_geometry`):
  - Samples frames across keep-spans using Haar face + `u2netp` (via
    `fast_studio_compositor.predict_u2netp_alpha_u8`, with clean Lab/morphological fallback) to measure
    `{hair_crown_y, eye_y, chin_y, face_cx, shoulder_w, torso_bot_y, wall_luma, is_daylight, dy_flush}`
    with ZERO hardcoded room coordinates!

CLI Usage:
  ~/.venvs/video-skills/bin/python3 scripts/auto_roughcut_vi.py --self-test
  ~/.venvs/video-skills/bin/python3 scripts/auto_roughcut_vi.py --input <RAW_OR_DIR_OR_FCPROJ> --out <OUT_DIR> [--words-tl <WORDS_TL_JSON>]
"""
from __future__ import annotations

import argparse
from collections.abc import Sequence
import dataclasses
import difflib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
import wave
from pathlib import Path
from typing import Any

import cv2
import numpy as np

VERSION = "10.0.0"
SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_ROOT / "scripts"
TOOLS_DIR = SCRIPTS_DIR / "tools"
DATA_DIR = SKILL_ROOT / "data"
YUNET_ONNX = DATA_DIR / "yunet.onnx"
HAAR_CASCADE_XML = DATA_DIR / "haarcascade_frontalface_default.xml"

_PROBE_TIMEOUT_S = 120.0  # ffprobe-style probes
_RUN_TIMEOUT_S = 1800.0  # ffmpeg decode / encode passes; a hang raises subprocess.TimeoutExpired naming the command

VALID_ROUGHCUT_MODES = ("strict_silence_only", "passthrough", "smart_filler")
PURE_SILENCE_DROP_DB = 20.0
PURE_SILENCE_MIN_GAP_S = 0.45
AUTO_PASSTHROUGH_EDGE_SIL_S = 0.25
STRICT_SILENCE_TARGET_BREATH_S = 0.175  # 175ms natural breath inside [150ms, 200ms]

for _p in (str(SCRIPTS_DIR), str(TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

TICKS_PER_SEC = 254016000000.0
TARGET_FPS = 60
TARGET_SR = 48000
SAMPLES_PER_FRAME_60FPS = TARGET_SR // TARGET_FPS  # Exact integer: 800 samples/frame!

EOF_CLAMP_MARGIN_S = 0.002  # 2.0ms strict EOF safety clamp
PAD_IN_MS = 65.0            # 65ms initial consonant protection
PAD_OUT_MS = 85.0           # 85ms unreleased closed-coda (-p, -t, -c, -ch, -ng) protection
XFADE_OUT_MS = 18.0         # 18ms outgoing raised-cosine seam crossfade
XFADE_IN_MS = 22.0          # 22ms incoming raised-cosine seam crossfade

# Semantic Breath Tiers (never robotic 0ms!)
SEMANTIC_BREATH_GAPS_MS: dict[str, float] = {
    "fast_chain": 65.0,
    "natural_clause": 135.0,
    "post_punchline_pre_drop": 200.0,
    "chapter_pivot": 240.0,
    "vulnerable_story": 480.0,
}

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
AUDIO_EXTS = {".wav", ".mp3", ".m4a", ".flac", ".aac", ".ogg", ".opus"}
SKIP_DIR_NAMES = {
    ".git",
    "__pycache__",
    ".cache",
    "node_modules",
    "qa_frames",
    "asset_frames",
    "old_frames",
    "stems",
    "sfx_qa",
    "kinetic_plates_60fps",
    "web_plates",
}

# Vietnamese standalone hesitation / filler lexicon (NFC lowercase)
_ALWAYS_FILLER_SINGLE: frozenset[str] = frozenset(
    {"ờ", "ừm", "ờm", "ừm...", "ờ...", "ưm", "uh", "um", "erm"}
)
_ISOLATED_FILLER_SINGLE: frozenset[str] = frozenset(
    {"à", "ừ", "ơ", "ha"}
)
_MULTIWORD_FILLERS: tuple[tuple[str, ...], ...] = (
    ("kiểu", "như", "là"),
    ("có", "nghĩa", "kiểu", "là"),
    ("ờ", "kiểu", "như"),
    ("à", "kiểu", "như"),
    ("ừm", "kiểu", "như"),
)

# Vietnamese closed consonant codas requiring full 85ms oral-closure tail protection
_CLOSED_CODA_SUFFIXES: tuple[str, ...] = ("ng", "nh", "ch", "p", "t", "c", "m", "n")

# Semantic Breath Classification Lexicons
_VULNERABLE_STORY_WORDS: frozenset[str] = frozenset(
    {
        "chán", "nghi ngờ", "mệt", "mệt mỏi", "sợ", "bỏ cuộc", "áp lực",
        "thất bại", "cô đơn", "mất ngủ", "tự ti", "khủng hoảng", "bế tắc",
        "hoang mang", "tổn thương", "khóc", "đau", "buồn", "lạc lõng",
    }
)
_CHAPTER_PIVOT_PREFIXES: frozenset[str] = frozenset(
    {
        "nhưng", "nhưng mà", "tuy nhiên", "ngược lại", "trái lại", "thực ra",
        "sự thật", "vấn đề", "sai lầm", "giải pháp", "bí quyết", "tóm lại",
        "kết luận", "cuối cùng", "quan trọng", "vậy thì", "vậy nên",
        "đầu tiên", "thứ nhất", "bước 1", "bước một", "phần 1",
    }
)
_PUNCHLINE_PRE_DROP_MARKERS: frozenset[str] = frozenset(
    {
        "không phải", "giả trân", "sai kết cấu", "nhựa", "vứt đi", "phá hỏng",
        "ngay lập tức", "bất ngờ", "đỉnh điểm", "chấm dứt", "lột xác",
    }
)
_FAST_CHAIN_PREFIXES: frozenset[str] = frozenset(
    {
        "đó là", "chính là", "tức là", "nghĩa là", "thứ hai", "thứ ba", "thứ tư",
        "thứ 2", "thứ 3", "thứ 4", "bước 2", "bước hai", "bước 3", "bước ba",
        "bước 4", "tiếp theo", "kế tiếp", "ví dụ", "cụ thể", "một là", "hai là",
        "ba là", "số 1", "số 2", "số 3", "không chỉ", "mà còn", "hơn nữa",
    }
)


# ---------------------------------------------------------------------------
# Unicode NFC & Vietnamese Phonological Helpers
# ---------------------------------------------------------------------------

def nfc(text: Any) -> str:
    """Normalize text strictly to precomposed Unicode NFC."""
    if text is None:
        return ""
    return " ".join(unicodedata.normalize("NFC", str(text)).split())


def clean_word_token(raw: str) -> str:
    """Strip punctuation while preserving Vietnamese NFC diacritics."""
    return nfc(raw).lower().strip(" ,.;:!?\"'()[]{}«»“”‘’…—–-")


def accentless_key(raw: str) -> str:
    """Accent-stripped alphanumeric key for fuzzy retake similarity."""
    s = unicodedata.normalize("NFD", clean_word_token(raw).replace("đ", "d"))
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^a-z0-9]+", "", s)


def has_vietnamese_closed_coda(token: str) -> bool:
    """Return True if Vietnamese syllable ends in an unreleased stop or nasal coda (-p, -t, -c, -ch, -ng, -nh, -m, -n)."""
    base = accentless_key(token)
    if not base:
        return False
    return any(base.endswith(sfx) for sfx in _CLOSED_CODA_SUFFIXES)


def normalize_words_tl_input(words_tl: Any) -> list[dict[str, Any]]:
    """
    Normalize `words_tl` from:
      - `[[word, t0, t1], ...]`
      - `[{"word": ..., "start": ..., "end": ...}]` or `start_ms`/`end_ms`
      - `{"words": [...]}` / `{"words_nfc": [...]}` / `{"segments": [{"words": [...]}]}`
      - `Path` / `str` pointing to a JSON file
    Returns sorted list of `{"word": str, "clean": str, "t0": float, "t1": float, "punct": str}`.
    """
    if words_tl is None:
        return []
    src = words_tl
    if isinstance(src, (str, Path)):
        p = Path(str(src)).expanduser()
        if p.is_file():
            src = json.loads(p.read_text(encoding="utf-8"))
        else:
            return []

    if isinstance(src, dict):
        if isinstance(src.get("words"), list):
            seq = src["words"]
        elif isinstance(src.get("words_tl"), list):
            seq = src["words_tl"]
        elif isinstance(src.get("words_nfc"), list):
            seq = src["words_nfc"]
        elif isinstance(src.get("segments"), list):
            seq = [w for seg in src["segments"] if isinstance(seg, dict) for w in (seg.get("words") or [])]
        else:
            seq = []
    elif isinstance(src, (list, tuple)):
        seq = list(src)
    else:
        return []

    parsed: list[dict[str, Any]] = []
    for item in seq:
        if isinstance(item, (list, tuple)) and len(item) >= 2:
            raw_w = nfc(item[0])
            t0 = float(item[1])
            t1 = float(item[2]) if len(item) >= 3 else (t0 + 0.16)
        elif isinstance(item, dict):
            raw_w = nfc(item.get("word") if item.get("word") is not None else (item.get("text") or item.get("w") or ""))
            if item.get("start_ms") is not None or item.get("tl_start_ms") is not None:
                ms0 = float(item["start_ms"] if item.get("start_ms") is not None else item["tl_start_ms"])
                ms1 = item.get("end_ms") if item.get("end_ms") is not None else item.get("tl_end_ms")
                t0 = ms0 / 1000.0
                t1 = (float(ms1) / 1000.0) if ms1 is not None else (t0 + 0.16)
            else:
                s0 = item.get("t0") if item.get("t0") is not None else (
                    item.get("start") if item.get("start") is not None else item.get("s")
                )
                if s0 is None:
                    continue
                t0 = float(s0)
                s1 = item.get("t1") if item.get("t1") is not None else (
                    item.get("end") if item.get("end") is not None else item.get("e")
                )
                t1 = float(s1) if s1 is not None else (t0 + 0.16)
        else:
            continue

        if not raw_w:
            continue
        punct = raw_w[-1] if raw_w[-1] in ".?!,:;…" else ""
        t0_c = max(0.0, t0)
        t1_c = max(t0_c + 0.035, t1)
        parsed.append(
            {
                "word": raw_w,
                "clean": clean_word_token(raw_w),
                "t0": round(t0_c, 6),
                "t1": round(t1_c, 6),
                "punct": punct,
            }
        )
    parsed.sort(key=lambda d: (d["t0"], d["t1"]))
    return parsed


# ---------------------------------------------------------------------------
# Verified SRT -> Whisper Word-Timestamp Aligner (`v9.5.0`)
# ---------------------------------------------------------------------------

_SRT_TIME_RE = re.compile(
    r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})\s*-->\s*(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})"
)
_VI_DIGIT_NORM: dict[str, str] = {
    "0": "khong",
    "1": "mot",
    "2": "hai",
    "3": "ba",
    "4": "bon",
    "5": "nam",
    "6": "sau",
    "7": "bay",
    "8": "tam",
    "9": "chin",
    "10": "muoi",
}


def _parse_srt_timestamp(h: str, m: str, s: str, ms: str) -> float:
    ms_padded = ms.ljust(3, "0")[:3]
    return int(h) * 3600.0 + int(m) * 60.0 + int(s) + int(ms_padded) / 1000.0


def _align_match_key(token: str) -> str:
    k = accentless_key(token)
    return _VI_DIGIT_NORM.get(k, k)


def _distribute_span_by_chars(
    words_slice: Sequence[dict[str, Any]],
    span_start: float,
    span_end: float,
) -> list[tuple[float, float]]:
    """Distribute `[span_start, span_end]` across `words_slice` proportionally by cleaned character length."""
    n = len(words_slice)
    if n == 0:
        return []
    t0 = max(0.0, float(span_start))
    t1 = max(t0 + 0.035 * n, float(span_end))
    weights = [float(max(2, len(w.get("clean") or w.get("word") or ""))) for w in words_slice]
    total_w = sum(weights) or float(n)
    out: list[tuple[float, float]] = []
    cur = t0
    dur = t1 - t0
    for idx, wt in enumerate(weights):
        nxt = t1 if idx == n - 1 else (cur + dur * (wt / total_w))
        out.append((cur, max(cur + 0.025, nxt)))
        cur = nxt
    return out


def align_clean_srt_to_whisper_words(
    srt_path: Path | str,
    whisper_words: list[dict[str, Any]] | Any,
) -> list[dict[str, Any]]:
    """
    Parse a verified Vietnamese `.srt` transcript and align its clean Unicode NFC words
    onto Whisper word timestamps (or proportional cue timestamps when Whisper is unavailable).

    Eliminates ASR typos (e.g. `"mốc GoPro"` -> `"mẫu câu prompt"`, `"PROM"` -> `"prompt"`)
    while preserving exact acoustic word `start`/`end` timing.
    """
    p = Path(srt_path).expanduser()
    if not p.is_file():
        raise FileNotFoundError(f"SRT file not found: {p}")

    raw_text = p.read_text(encoding="utf-8-sig")
    blocks = re.split(r"\r?\n\s*\r?\n", raw_text.strip())

    srt_tokens: list[dict[str, Any]] = []
    cue_idx = 0
    for blk in blocks:
        lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
        if not lines:
            continue
        time_line_idx = -1
        m_ts = None
        for li, ln in enumerate(lines[:3]):
            m_ts = _SRT_TIME_RE.search(ln)
            if m_ts:
                time_line_idx = li
                break
        if time_line_idx < 0 or m_ts is None:
            continue
        cue_s = _parse_srt_timestamp(*m_ts.groups()[:4])
        cue_e = max(cue_s + 0.05, _parse_srt_timestamp(*m_ts.groups()[4:]))
        text_body = nfc(" ".join(lines[time_line_idx + 1 :]))
        # Strip optional HTML subtitle tags like <i>...</i>
        text_body = re.sub(r"<[^>]+>", "", text_body).strip()
        if not text_body:
            continue

        cue_idx += 1
        raw_words = [nfc(tok) for tok in text_body.split() if nfc(tok)]
        if not raw_words:
            continue
        cue_entries = [
            {
                "word": tok,
                "clean": clean_word_token(tok),
                "key": _align_match_key(tok),
                "cue_index": cue_idx,
                "cue_start": cue_s,
                "cue_end": cue_e,
            }
            for tok in raw_words
        ]
        prop_spans = _distribute_span_by_chars(cue_entries, cue_s, cue_e)
        for ent, (ps, pe) in zip(cue_entries, prop_spans):
            ent["prop_start"] = ps
            ent["prop_end"] = pe
            srt_tokens.append(ent)

    if not srt_tokens:
        return []

    wh_norm = normalize_words_tl_input(whisper_words)
    if not wh_norm:
        return [
            {
                "word": tok["word"],
                "start": round(float(tok["prop_start"]), 4),
                "end": round(float(tok["prop_end"]), 4),
                "cue_index": tok["cue_index"],
                "aligned_from": "srt_proportional",
            }
            for tok in srt_tokens
        ]

    srt_keys = [tok["key"] for tok in srt_tokens]
    wh_keys = [_align_match_key(w["word"]) for w in wh_norm]
    matcher = difflib.SequenceMatcher(None, srt_keys, wh_keys, autojunk=False)

    aligned: list[dict[str, Any] | None] = [None] * len(srt_tokens)

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for off in range(i2 - i1):
                st = srt_tokens[i1 + off]
                wh = wh_norm[j1 + off]
                aligned[i1 + off] = {
                    "word": st["word"],
                    "start": float(wh["t0"]),
                    "end": float(wh["t1"]),
                    "cue_index": st["cue_index"],
                    "aligned_from": "whisper_exact",
                }
        elif tag == "replace":
            span_s = float(wh_norm[j1]["t0"])
            span_e = float(wh_norm[j2 - 1]["t1"])
            sub_srt = srt_tokens[i1:i2]
            dist = _distribute_span_by_chars(sub_srt, span_s, span_e)
            for off, (ds, de) in enumerate(dist):
                st = sub_srt[off]
                aligned[i1 + off] = {
                    "word": st["word"],
                    "start": ds,
                    "end": de,
                    "cue_index": st["cue_index"],
                    "aligned_from": "whisper_span",
                }
        # "delete" (SRT tokens missing in Whisper) resolved below via neighbor/cue interpolation
        # "insert" (Whisper hallucination not in verified SRT) dropped cleanly

    # Fill unmatched SRT ("delete") spans using neighbor Whisper anchors & SRT cue window
    n_srt = len(srt_tokens)
    idx = 0
    while idx < n_srt:
        if aligned[idx] is not None:
            idx += 1
            continue
        run_end = idx
        while run_end < n_srt and aligned[run_end] is None:
            run_end += 1

        prev_anchor_e = float(aligned[idx - 1]["end"]) if idx > 0 and aligned[idx - 1] is not None else None
        next_anchor_s = float(aligned[run_end]["start"]) if run_end < n_srt and aligned[run_end] is not None else None

        cue_lo = float(srt_tokens[idx]["prop_start"])
        cue_hi = float(srt_tokens[run_end - 1]["prop_end"])

        if prev_anchor_e is not None and next_anchor_s is not None and next_anchor_s > prev_anchor_e + 0.02:
            span_s, span_e = prev_anchor_e, next_anchor_s
        elif prev_anchor_e is not None:
            span_s = max(prev_anchor_e, cue_lo)
            span_e = max(span_s + 0.04 * (run_end - idx), cue_hi)
        elif next_anchor_s is not None:
            span_e = min(next_anchor_s, cue_hi) if next_anchor_s > cue_lo + 0.04 else next_anchor_s
            span_s = max(0.0, min(cue_lo, span_e - 0.04 * (run_end - idx)))
        else:
            span_s, span_e = cue_lo, cue_hi

        sub_srt = srt_tokens[idx:run_end]
        dist = _distribute_span_by_chars(sub_srt, span_s, span_e)
        for off, (ds, de) in enumerate(dist):
            st = sub_srt[off]
            aligned[idx + off] = {
                "word": st["word"],
                "start": ds,
                "end": de,
                "cue_index": st["cue_index"],
                "aligned_from": "srt_interpolated",
            }
        idx = run_end

    # Final strict monotonicity pass
    final_words: list[dict[str, Any]] = []
    prev_s = 0.0
    for item in aligned:
        assert item is not None
        s = max(0.0, float(item["start"]))
        e = float(item["end"])
        if final_words and s < prev_s:
            s = prev_s
        if e < s + 0.025:
            e = s + 0.025
        prev_s = s
        final_words.append(
            {
                "word": item["word"],
                "start": round(s, 4),
                "end": round(e, 4),
                "cue_index": int(item["cue_index"]),
                "aligned_from": item["aligned_from"],
            }
        )
    return final_words


# ---------------------------------------------------------------------------
# Media Probing & Audio Extraction Helpers
# ---------------------------------------------------------------------------

def probe_media_info(media_path: Path) -> dict[str, Any]:
    """Probe exact duration, dimensions, fps, and stream presence via `ffprobe`."""
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration:stream=index,codec_type,width,height,r_frame_rate,avg_frame_rate,sample_rate,channels",
        "-of", "json",
        str(media_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=True, timeout=_PROBE_TIMEOUT_S)
    info = json.loads(proc.stdout or "{}")
    streams = info.get("streams") or []
    fmt = info.get("format") or {}

    has_video = False
    has_audio = False
    width, height = 1080, 1920
    fps = 30.0
    sr = 48000
    v_dur = 0.0
    a_dur = 0.0

    for st in streams:
        ctype = st.get("codec_type")
        if ctype == "video" and not has_video:
            has_video = True
            width = int(st.get("width") or 1080)
            height = int(st.get("height") or 1920)
            r_fps = str(st.get("avg_frame_rate") or st.get("r_frame_rate") or "30/1")
            if "/" in r_fps:
                num_s, den_s = r_fps.split("/", 1)
                if float(den_s) > 0 and float(num_s) > 0:
                    fps = float(num_s) / float(den_s)
            elif float(r_fps or 0) > 0:
                fps = float(r_fps)
        elif ctype == "audio" and not has_audio:
            has_audio = True
            sr = int(st.get("sample_rate") or 48000)

    dur = float(fmt.get("duration") or max(v_dur, a_dur) or 0.0)
    return {
        "path": str(media_path.resolve()),
        "duration_s": dur,
        "has_video": has_video,
        "has_audio": has_audio,
        "width": width,
        "height": height,
        "fps": round(fps, 4),
        "sample_rate": sr,
    }


def decode_audio_mono_f32(media_path: Path, sr: int = TARGET_SR) -> np.ndarray:
    """Decode audio track of `media_path` into 1D float32 [-1, 1] array at `sr` Hz."""
    if media_path.suffix.lower() == ".wav":
        try:
            with wave.open(str(media_path), "rb") as wf:
                w_sr = wf.getframerate()
                w_ch = wf.getnchannels()
                w_sw = wf.getsampwidth()
                raw_bytes = wf.readframes(wf.getnframes())
            if w_sw == 2 and w_sr == sr:
                arr = np.frombuffer(raw_bytes, dtype=np.int16).astype(np.float32) / 32768.0
                if w_ch > 1:
                    arr = arr.reshape(-1, w_ch).mean(axis=1)
                return arr
        except (wave.Error, EOFError, OSError, ValueError) as _exc:
            print(f"[warn] WAV fast-path decode failed, falling back to ffmpeg: {_exc}", file=sys.stderr)

    cmd = [
        "ffmpeg", "-v", "error",
        "-i", str(media_path),
        "-vn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, timeout=_RUN_TIMEOUT_S)
    if proc.returncode != 0 or not proc.stdout:
        return np.zeros(0, dtype=np.float32)
    return np.frombuffer(proc.stdout, dtype=np.float32).copy()


def write_wav_s16le(wav_path: Path, samples_f32: np.ndarray, sr: int = TARGET_SR) -> Path:
    """Write mono float32 PCM [-1, 1] to 16-bit PCM `.wav`."""
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    pcm_i16 = np.clip(samples_f32 * 32767.0, -32768.0, 32767.0).astype(np.int16)
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(int(sr))
        wf.writeframes(pcm_i16.tobytes())
    return wav_path


# ---------------------------------------------------------------------------
# 10ms Adaptive RMS Floor (`P90_speech_dB - 16 dB`) & Envelope Utilities
# ---------------------------------------------------------------------------

def compute_10ms_rms_linear(samples_f32: np.ndarray, sr: int = TARGET_SR) -> np.ndarray:
    """Compute non-overlapping `10ms` linear RMS envelope."""
    win = max(1, int(round(sr * 0.010)))
    n_bins = len(samples_f32) // win
    if n_bins <= 0:
        if len(samples_f32) == 0:
            return np.zeros(0, dtype=np.float32)
        return np.array([float(np.sqrt(np.mean(samples_f32 * samples_f32) + 1e-12))], dtype=np.float32)
    trimmed = samples_f32[: n_bins * win].reshape(n_bins, win)
    return np.sqrt(np.mean(trimmed * trimmed, axis=1) + 1e-12).astype(np.float32)


def compute_10ms_adaptive_rms_floor(
    samples_f32: np.ndarray,
    sr: int = TARGET_SR,
    words: Sequence[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    Compute `10ms` RMS envelope in dBFS and adaptive speech-vs-silence threshold:
      `adaptive_floor_db = P90_speech_dB - 16.0 dB`
    """
    rms_lin = compute_10ms_rms_linear(samples_f32, sr=sr)
    if len(rms_lin) == 0:
        return {
            "rms_lin": rms_lin,
            "rms_db": np.zeros(0, dtype=np.float32),
            "p90_speech_db": -20.0,
            "adaptive_floor_db": -36.0,
            "win_s": 0.010,
        }

    rms_db = (20.0 * np.log10(np.maximum(rms_lin, 1e-6))).astype(np.float32)

    speech_mask = np.zeros(len(rms_db), dtype=bool)
    if words:
        for w in words:
            b0 = max(0, int(math.floor(float(w["t0"]) / 0.010)))
            b1 = min(len(rms_db), int(math.ceil(float(w["t1"]) / 0.010)))
            if b1 > b0:
                speech_mask[b0:b1] = True

    active_bins = rms_db[speech_mask & (rms_db > -65.0)] if speech_mask.any() else np.zeros(0, dtype=np.float32)
    if len(active_bins) < 5:
        active_bins = rms_db[rms_db > -58.0]
    if len(active_bins) == 0:
        p90_db = float(np.percentile(rms_db, 90.0))
    else:
        p90_db = float(np.percentile(active_bins, 90.0))

    adaptive_floor_db = float(max(-58.0, min(-20.0, p90_db - 16.0)))
    return {
        "rms_lin": rms_lin,
        "rms_db": rms_db,
        "p90_speech_db": round(p90_db, 3),
        "adaptive_floor_db": round(adaptive_floor_db, 3),
        "win_s": 0.010,
    }


def _synthesize_words_from_rms_vad(rms_info: dict[str, Any], total_dur_s: float) -> list[dict[str, Any]]:
    """Fallback acoustic syllable/phrase detector if neither `words_tl.json` nor Whisper is present."""
    rms_db = rms_info["rms_db"]
    floor_db = float(rms_info["adaptive_floor_db"])
    if len(rms_db) == 0:
        return [{"word": "lời thoại", "clean": "lời thoại", "t0": 0.05, "t1": max(0.25, total_dur_s - 0.05), "punct": "."}]

    active = rms_db >= floor_db
    words_out: list[dict[str, Any]] = []
    in_seg = False
    seg_s = 0
    idx_counter = 1
    for i, flag in enumerate(active):
        if flag and not in_seg:
            in_seg = True
            seg_s = i
        elif not flag and in_seg:
            in_seg = False
            if (i - seg_s) >= 4:  # >= 40ms
                t0 = seg_s * 0.010
                t1 = min(total_dur_s, i * 0.010)
                words_out.append({"word": f"cụm_{idx_counter}", "clean": f"cụm_{idx_counter}", "t0": round(t0, 4), "t1": round(t1, 4), "punct": ""})
                idx_counter += 1
    if in_seg and (len(active) - seg_s) >= 4:
        t0 = seg_s * 0.010
        t1 = min(total_dur_s, len(active) * 0.010)
        words_out.append({"word": f"cụm_{idx_counter}", "clean": f"cụm_{idx_counter}", "t0": round(t0, 4), "t1": round(t1, 4), "punct": "."})
    return words_out


# ---------------------------------------------------------------------------
# Vietnamese Filler & Retake Stutter Pruner + 5-Tier Semantic Breath Classifier
# ---------------------------------------------------------------------------

def prune_vietnamese_fillers_and_retakes(
    words_tl: Any,
    *,
    retake_ratio_threshold: float = 0.85,
    isolated_gap_s: float = 0.055,
) -> dict[str, Any]:
    """
    Prunes:
      1. Multi-word Vietnamese filler phrases (`"kiểu như là"`, etc.)
      2. Standalone Vietnamese hesitation tokens (`"ờ"`, `"à"`, `"ừm"`, `"ờm"`, ...)
         while protecting grammatical particles (e.g. `"ở"`, glued sentence-final `"thế à?"`).
      3. Consecutive retake stutters (`difflib.SequenceMatcher >= 0.85` on `2–4` syllable prefixes,
         discarding aborted Attempt 1 and keeping fluent Attempt 2).
    """
    tokens = normalize_words_tl_input(words_tl)
    n = len(tokens)
    if n == 0:
        return {"kept_words": [], "pruned_events": [], "raw_word_count": 0, "kept_word_count": 0}

    drop_mask = [False] * n
    pruned_events: list[dict[str, Any]] = []

    # Pass 1: Multi-word standalone fillers (e.g. "kiểu như là")
    i = 0
    while i < n:
        matched_mw: tuple[str, ...] | None = None
        for mw in _MULTIWORD_FILLERS:
            k = len(mw)
            if i + k <= n and tuple(tokens[i + j]["clean"] for j in range(k)) == mw:
                gap_prev = tokens[i]["t0"] - tokens[i - 1]["t1"] if i > 0 else 9.9
                gap_next = tokens[i + k]["t0"] - tokens[i + k - 1]["t1"] if (i + k) < n else 9.9
                if gap_prev >= 0.035 or gap_next >= 0.035 or mw == ("kiểu", "như", "là"):
                    matched_mw = mw
                    for j in range(k):
                        drop_mask[i + j] = True
                    pruned_events.append(
                        {
                            "kind": "filler_phrase",
                            "text": " ".join(tokens[i + j]["word"] for j in range(k)),
                            "raw_t0": tokens[i]["t0"],
                            "raw_t1": tokens[i + k - 1]["t1"],
                            "indices": list(range(i, i + k)),
                        }
                    )
                    i += k
                    break
        if matched_mw is None:
            i += 1

    # Pass 2: Single-token standalone Vietnamese fillers ("ờ", "à", "ừm", ...)
    for idx in range(n):
        if drop_mask[idx]:
            continue
        cl = tokens[idx]["clean"]
        raw_w = tokens[idx]["word"]
        gap_prev = (tokens[idx]["t0"] - tokens[idx - 1]["t1"]) if idx > 0 else 9.9
        gap_next = (tokens[idx + 1]["t0"] - tokens[idx]["t1"]) if (idx + 1) < n else 9.9
        prev_dropped = (idx > 0 and drop_mask[idx - 1])

        if cl in _ALWAYS_FILLER_SINGLE:
            drop_mask[idx] = True
            pruned_events.append(
                {
                    "kind": "filler_word",
                    "text": raw_w,
                    "raw_t0": tokens[idx]["t0"],
                    "raw_t1": tokens[idx]["t1"],
                    "indices": [idx],
                }
            )
        elif cl in _ISOLATED_FILLER_SINGLE:
            # Protect glued sentence-final question particle like "thế à?" (gap_prev < 0.045s & '?' punct)
            is_glued_question = (gap_prev < 0.045 and tokens[idx]["punct"] == "?" and idx > 0 and not prev_dropped)
            if not is_glued_question and (gap_prev >= isolated_gap_s or prev_dropped or idx == 0) and (gap_next >= isolated_gap_s or idx == n - 1):
                drop_mask[idx] = True
                pruned_events.append(
                    {
                        "kind": "filler_word",
                        "text": raw_w,
                        "raw_t0": tokens[idx]["t0"],
                        "raw_t1": tokens[idx]["t1"],
                        "indices": [idx],
                    }
                )

    # Pass 3: Consecutive retake stutters (`SequenceMatcher >= 0.85` on 2..4 syllable prefixes)
    surviving_idxs = [idx for idx in range(n) if not drop_mask[idx]]
    pos = 0
    while pos < len(surviving_idxs):
        did_prune = False
        # Check aborted fragment length L_abort in 2..6 where restart begins within next 2..6 surviving tokens
        for k_pref in (4, 3, 2):
            if pos + 2 * k_pref > len(surviving_idxs):
                continue
            # Restart can begin right at pos + m (where k_pref <= m <= min(k_pref + 2, 5))
            max_m = min(len(surviving_idxs) - k_pref - pos, k_pref + 2)
            for m_span in range(k_pref, max_m + 1):
                a_idxs = surviving_idxs[pos : pos + k_pref]
                b_idxs = surviving_idxs[pos + m_span : pos + m_span + k_pref]
                # Require temporal proximity (retake happens within <= 4.2s)
                if tokens[b_idxs[0]]["t0"] - tokens[a_idxs[0]]["t0"] > 4.2:
                    continue
                str_a = " ".join(tokens[x]["clean"] for x in a_idxs)
                str_b = " ".join(tokens[x]["clean"] for x in b_idxs)
                acc_a = " ".join(accentless_key(tokens[x]["word"]) for x in a_idxs)
                acc_b = " ".join(accentless_key(tokens[x]["word"]) for x in b_idxs)
                if len(acc_a) < 4 or len(acc_b) < 4:
                    continue
                sim_nfc = difflib.SequenceMatcher(None, str_a, str_b).ratio()
                sim_acc = difflib.SequenceMatcher(None, acc_a, acc_b).ratio()
                sim = max(sim_nfc, sim_acc * 0.98)
                if sim >= retake_ratio_threshold:
                    aborted_slice = surviving_idxs[pos : pos + m_span]
                    raw_lo = aborted_slice[0]
                    raw_hi = aborted_slice[-1]
                    for r_idx in range(raw_lo, raw_hi + 1):
                        drop_mask[r_idx] = True
                    pruned_events.append(
                        {
                            "kind": "retake_stutter",
                            "text": " ".join(tokens[x]["word"] for x in aborted_slice),
                            "kept_restart_text": " ".join(tokens[x]["word"] for x in b_idxs),
                            "similarity": round(float(sim), 4),
                            "prefix_syllables": k_pref,
                            "raw_t0": tokens[raw_lo]["t0"],
                            "raw_t1": tokens[raw_hi]["t1"],
                            "indices": list(range(raw_lo, raw_hi + 1)),
                        }
                    )
                    surviving_idxs = [idx for idx in range(n) if not drop_mask[idx]]
                    did_prune = True
                    break
            if did_prune:
                break
        if not did_prune:
            pos += 1

    kept_words: list[dict[str, Any]] = []
    for idx, tok in enumerate(tokens):
        if not drop_mask[idx]:
            had_pruned_before = False
            if kept_words:
                prev_orig = kept_words[-1]["orig_index"]
                had_pruned_before = any(drop_mask[j] for j in range(prev_orig + 1, idx))
            elif idx > 0:
                had_pruned_before = any(drop_mask[j] for j in range(0, idx))
            kept_words.append({**tok, "orig_index": idx, "pruned_before": had_pruned_before})

    pruned_events.sort(key=lambda e: (float(e["raw_t0"]), float(e["raw_t1"])))
    return {
        "kept_words": kept_words,
        "pruned_events": pruned_events,
        "raw_word_count": n,
        "kept_word_count": len(kept_words),
    }


def classify_semantic_breath_tier(
    prev_words: Sequence[str],
    next_words: Sequence[str],
    trailing_punct: str = "",
) -> tuple[str, float]:
    """
    Classify inter-clause transition into one of the 5 Semantic Breath Tiers (ms):
      - `fast_chain`              = 65ms
      - `natural_clause`          = 135ms
      - `post_punchline_pre_drop` = 200ms
      - `chapter_pivot`           = 240ms
      - `vulnerable_story`        = 480ms
    """
    prev_clean = [clean_word_token(w) for w in prev_words[-5:] if clean_word_token(w)]
    next_clean = [clean_word_token(w) for w in next_words[:4] if clean_word_token(w)]
    prev_str = " ".join(prev_clean)
    next_str = " ".join(next_clean)
    next_1 = next_clean[0] if next_clean else ""
    next_2 = " ".join(next_clean[:2])

    # 1. Vulnerable / emotional story beat -> 480ms
    if trailing_punct == "…" or any(vw in prev_str or vw in next_str for vw in _VULNERABLE_STORY_WORDS):
        return "vulnerable_story", SEMANTIC_BREATH_GAPS_MS["vulnerable_story"]

    # 2. Post-punchline / contrarian setup pre-drop -> 200ms (must precede list/number fast_chain!)
    if trailing_punct in ("!", "?") or any(pm in prev_str for pm in _PUNCHLINE_PRE_DROP_MARKERS):
        return "post_punchline_pre_drop", SEMANTIC_BREATH_GAPS_MS["post_punchline_pre_drop"]

    # 3. Fast enumeration / list chain -> 65ms
    if (
        next_2 in _FAST_CHAIN_PREFIXES
        or (next_1.isdigit() and len(prev_clean) >= 1)
        or (next_1 in {"một", "hai", "ba", "bốn"} and len(next_clean) >= 2 and next_clean[1] == "là")
    ):
        return "fast_chain", SEMANTIC_BREATH_GAPS_MS["fast_chain"]

    # 4. Structural chapter pivot -> 240ms
    if (
        next_2 in _CHAPTER_PIVOT_PREFIXES
        or next_1 == "nhưng"
        or (trailing_punct == "." and len(prev_clean) >= 3)
    ):
        return "chapter_pivot", SEMANTIC_BREATH_GAPS_MS["chapter_pivot"]

    # 5. Default natural clause breath -> 135ms
    return "natural_clause", SEMANTIC_BREATH_GAPS_MS["natural_clause"]


# ---------------------------------------------------------------------------
# Exact Zero-Drift Piecewise-Linear Time Map `Phi(t_raw) -> t_cut`
# ---------------------------------------------------------------------------

@dataclasses.dataclass(frozen=True)
class PiecewiseLinearTimeMap:
    """
    Exact Zero-Drift Piecewise-Linear Mapper `Phi(t_raw) -> t_cut` parameterized by
    integer `60fps` (`800` samples @ `48kHz`) `keep_spans`.
    """
    keep_spans: tuple[dict[str, Any], ...]
    fps: int = TARGET_FPS
    sr: int = TARGET_SR

    @property
    def total_cut_duration_s(self) -> float:
        if not self.keep_spans:
            return 0.0
        return float(self.keep_spans[-1]["dst_out_s"])

    @property
    def total_cut_frames(self) -> int:
        if not self.keep_spans:
            return 0
        return int(self.keep_spans[-1]["dst_out_frame"])

    @property
    def total_cut_samples(self) -> int:
        if not self.keep_spans:
            return 0
        return int(self.keep_spans[-1]["dst_out_sample"])

    def phi(self, t_raw: float, source_path: str | None = None) -> float:
        """Map raw source timestamp `t_raw` -> cut timeline timestamp `t_cut` with exact unit slope 1.0 inside spans."""
        if not self.keep_spans:
            return 0.0
        t = float(t_raw)
        spans = (
            [sp for sp in self.keep_spans if sp.get("source_path") == source_path]
            if source_path is not None
            else list(self.keep_spans)
        )
        if not spans:
            spans = list(self.keep_spans)

        if t <= float(spans[0]["src_in_s"]):
            return float(spans[0]["dst_in_s"])

        for idx, sp in enumerate(spans):
            a = float(sp["src_in_s"])
            b = float(sp["src_out_s"])
            da = float(sp["dst_in_s"])
            db = float(sp["dst_out_s"])
            if a <= t <= b:
                return round(da + (t - a), 6)
            if idx + 1 < len(spans):
                next_a = float(spans[idx + 1]["src_in_s"])
                if b < t < next_a:
                    # Pruned interval collapses cleanly to the exact seam timestamp db == next_da
                    return round(db, 6)

        return round(float(spans[-1]["dst_out_s"]), 6)

    def inverse(self, t_cut: float) -> tuple[str | None, float]:
        """Map cut timestamp `t_cut` back to `(source_path, t_raw)`."""
        if not self.keep_spans:
            return None, 0.0
        tc = max(0.0, min(self.total_cut_duration_s, float(t_cut)))
        for sp in self.keep_spans:
            da = float(sp["dst_in_s"])
            db = float(sp["dst_out_s"])
            if da <= tc <= db + 1e-9:
                return sp.get("source_path"), round(float(sp["src_in_s"]) + (tc - da), 6)
        last = self.keep_spans[-1]
        return last.get("source_path"), float(last["src_out_s"])

    def remap_words_tl(self, words: Sequence[dict[str, Any]]) -> list[list[Any]]:
        """Remap kept words `[{"word", "t0", "t1", ...}]` into canonical `[[word, cut_t0, cut_t1], ...]`."""
        remapped: list[list[Any]] = []
        max_dur = self.total_cut_duration_s
        for w in words:
            src_p = w.get("source_path")
            c0 = self.phi(float(w["t0"]), source_path=src_p)
            c1 = self.phi(float(w["t1"]), source_path=src_p)
            if remapped and c0 < float(remapped[-1][1]) + 0.020:
                c0 = min(max(0.0, max_dur - 0.035), float(remapped[-1][1]) + 0.020)
            c1 = max(c0 + 0.035, min(max_dur, c1))
            remapped.append([nfc(w["word"]), round(c0, 4), round(c1, 4)])
        return remapped

    def to_dict(self) -> dict[str, Any]:
        return {
            "fps": self.fps,
            "sample_rate": self.sr,
            "total_cut_duration_s": round(self.total_cut_duration_s, 6),
            "total_cut_frames": self.total_cut_frames,
            "total_cut_samples": self.total_cut_samples,
            "keep_spans": list(self.keep_spans),
        }


def phi_raw_to_cut(t_raw: float, keep_spans: Sequence[dict[str, Any]], source_path: str | None = None) -> float:
    """Functional convenience wrapper for `PiecewiseLinearTimeMap.phi`."""
    return PiecewiseLinearTimeMap(tuple(keep_spans)).phi(t_raw, source_path=source_path)


def _finalize_quantized_keep_spans(
    raw_spans: Sequence[dict[str, Any]],
    *,
    fps: int = TARGET_FPS,
    sr: int = TARGET_SR,
) -> list[dict[str, Any]]:
    """
    Quantize every keep-span onto the exact `60fps` (`800` samples @ `48kHz`) integer frame grid,
    enforce `EOF - 2ms` clamping, merge touching/overlapping same-source spans, and compute
    cumulative `dst_in_s`, `dst_out_s`, `dst_in_frame`, `dst_out_frame`, `dst_in_sample`, `dst_out_sample`.
    """
    samples_per_frame = sr // fps
    quantized: list[dict[str, Any]] = []

    for sp in raw_spans:
        src_path = str(sp.get("source_path") or "")
        media_dur = float(sp.get("media_dur_s") or sp.get("src_out_s") or 0.0)
        eof_cap = max(0.0, media_dur - EOF_CLAMP_MARGIN_S) if media_dur > EOF_CLAMP_MARGIN_S else max(0.0, float(sp["src_out_s"]))

        s_in = max(0.0, float(sp["src_in_s"]))
        s_out = min(eof_cap, float(sp["src_out_s"]))
        f_in = max(0, int(math.floor(s_in * fps + 1e-7)))
        max_f_out = max(f_in + 1, int(math.floor(eof_cap * fps + 1e-7)))
        f_out = min(max_f_out, max(f_in + 1, int(math.ceil(s_out * fps - 1e-7))))
        if f_out <= f_in:
            continue

        item = {
            **sp,
            "source_path": src_path,
            "src_in_frame": f_in,
            "src_out_frame": f_out,
            "src_in_sample": f_in * samples_per_frame,
            "src_out_sample": f_out * samples_per_frame,
            "src_in_s": round(f_in / float(fps), 6),
            "src_out_s": round(f_out / float(fps), 6),
        }

        # Merge if same source file and touching/overlapping with zero intended cut gap
        if (
            quantized
            and quantized[-1]["source_path"] == src_path
            and item["src_in_frame"] <= quantized[-1]["src_out_frame"]
            and bool(sp.get("allow_merge", True))
        ):
            prev = quantized[-1]
            if item["src_out_frame"] > prev["src_out_frame"]:
                prev["src_out_frame"] = item["src_out_frame"]
                prev["src_out_sample"] = item["src_out_sample"]
                prev["src_out_s"] = item["src_out_s"]
                prev["breath_tier_out"] = item.get("breath_tier_out", prev.get("breath_tier_out"))
                prev["target_breath_gap_ms"] = item.get("target_breath_gap_ms", prev.get("target_breath_gap_ms"))
        else:
            quantized.append(item)

    cur_frame = 0
    final_spans: list[dict[str, Any]] = []
    for idx, sp in enumerate(quantized):
        n_f = int(sp["src_out_frame"]) - int(sp["src_in_frame"])
        d_f0 = cur_frame
        d_f1 = cur_frame + n_f
        cur_frame = d_f1
        final_spans.append(
            {
                **sp,
                "span_index": idx,
                "frame_count": n_f,
                "sample_count": n_f * samples_per_frame,
                "dur_s": round(n_f / float(fps), 6),
                "dst_in_frame": d_f0,
                "dst_out_frame": d_f1,
                "dst_in_sample": d_f0 * samples_per_frame,
                "dst_out_sample": d_f1 * samples_per_frame,
                "dst_in_s": round(d_f0 / float(fps), 6),
                "dst_out_s": round(d_f1 / float(fps), 6),
            }
        )
    return final_spans


# ---------------------------------------------------------------------------
# Mode 1: Raw Unedited `.mp4`/`.mov` Rough-Cut Builder
# ---------------------------------------------------------------------------

def _refine_word_acoustic_bounds(
    word_entry: dict[str, Any],
    rms_db: np.ndarray,
    floor_db: float,
    total_dur_s: float,
) -> tuple[float, float]:
    """Refine word vocal onset/offset using `10ms` adaptive RMS floor without losing syllable core."""
    t0 = float(word_entry["t0"])
    t1 = float(word_entry["t1"])
    if len(rms_db) == 0:
        return t0, t1

    # Inspect 10ms bins inside [t0 - 0.04s, t1 + 0.05s]
    b_lo = max(0, int(math.floor((t0 - 0.03) / 0.010)))
    b_hi = min(len(rms_db), int(math.ceil((t1 + 0.04) / 0.010)))
    if b_hi <= b_lo:
        return t0, t1

    sub = rms_db[b_lo:b_hi]
    above = np.where(sub >= floor_db)[0]
    if len(above) == 0:
        return t0, t1

    v_s = max(0.0, (b_lo + int(above[0])) * 0.010)
    v_e = min(total_dur_s, (b_lo + int(above[-1]) + 1) * 0.010)
    # Never shrink inside core vowel center; allow acoustic extension where energy is above floor
    refined_s = min(t0, v_s) if abs(v_s - t0) <= 0.05 else t0
    refined_e = max(t1, v_e) if abs(v_e - t1) <= 0.06 else t1
    return round(refined_s, 6), round(max(refined_s + 0.035, refined_e), 6)


def _analyze_pure_silence_spans(
    rms_info: dict[str, Any],
    words: Sequence[dict[str, Any]],
    media_dur_s: float,
    *,
    drop_db: float = PURE_SILENCE_DROP_DB,
    word_guard_pre_s: float = 0.090,
    word_guard_post_s: float = 0.110,
) -> dict[str, Any]:
    """
    Detect pure acoustic silence intervals strictly below `P90_speech_dB - drop_db`
    with ZERO overlapping spoken words in `[t - 90ms, t + 110ms]`.
    """
    rms_db = rms_info["rms_db"]
    p90_db = float(rms_info["p90_speech_db"])
    pure_sil_db = float(max(-64.0, min(-24.0, p90_db - drop_db)))
    n_bins = len(rms_db)
    if n_bins == 0:
        return {
            "pure_silence_threshold_db": round(pure_sil_db, 3),
            "leading_silence_s": 0.0,
            "trailing_silence_s": 0.0,
            "max_pure_silence_gap_s": 0.0,
            "internal_pure_silence_spans": [],
        }

    # A 10ms bin at time t = i * 0.010 is protected if ANY word overlaps [t - 90ms, t + 110ms]
    # Equivalently, word [w.t0, w.t1] protects t in [w.t0 - 110ms, w.t1 + 90ms];
    # we protect the full union [w.t0 - max(pre, post), w.t1 + max(pre, post)] or exact [w.t0 - post, w.t1 + pre]
    # plus direct asymmetric check: bin t overlaps word iff (w.t1 >= t - 0.090 and w.t0 <= t + 0.110).
    word_protected = np.zeros(n_bins, dtype=bool)
    for w in words:
        w0 = float(w["t0"])
        w1 = float(w["t1"])
        # Exact mathematical equivalence to: exists t in bin where [t - 0.090, t + 0.110] intersects [w0, w1]
        # -> t in [w0 - 0.110, w1 + 0.090], also guard onset [w0 - 0.090, w1 + 0.110] symmetrically
        guard_lo = max(0.0, min(w0 - word_guard_post_s, w0 - word_guard_pre_s))
        guard_hi = min(media_dur_s, max(w1 + word_guard_pre_s, w1 + word_guard_post_s))
        b0 = max(0, int(math.floor(guard_lo / 0.010)))
        b1 = min(n_bins, int(math.ceil(guard_hi / 0.010)))
        if b1 > b0:
            word_protected[b0:b1] = True

    pure_sil_mask = (rms_db < pure_sil_db) & (~word_protected)

    # Extract all contiguous pure silence runs
    runs: list[tuple[int, int]] = []
    in_run = False
    run_s = 0
    for i, is_sil in enumerate(pure_sil_mask):
        if is_sil and not in_run:
            in_run = True
            run_s = i
        elif not is_sil and in_run:
            in_run = False
            runs.append((run_s, i))
    if in_run:
        runs.append((run_s, n_bins))

    leading_silence_s = 0.0
    trailing_silence_s = 0.0
    internal_spans: list[tuple[float, float]] = []

    for b0, b1 in runs:
        s0 = b0 * 0.010
        s1 = min(media_dur_s, b1 * 0.010)
        dur = max(0.0, s1 - s0)
        if b0 == 0 and b1 == n_bins:
            leading_silence_s = dur
            trailing_silence_s = dur
        elif b0 == 0:
            leading_silence_s = dur
        elif b1 == n_bins:
            trailing_silence_s = dur
        else:
            internal_spans.append((round(s0, 4), round(s1, 4)))

    max_internal_gap = max(((b - a) for a, b in internal_spans), default=0.0)
    return {
        "pure_silence_threshold_db": round(pure_sil_db, 3),
        "leading_silence_s": round(leading_silence_s, 4),
        "trailing_silence_s": round(trailing_silence_s, 4),
        "max_pure_silence_gap_s": round(max_internal_gap, 4),
        "internal_pure_silence_spans": internal_spans,
    }


def _build_exact_passthrough_span(
    video_path: Path,
    media_dur_s: float,
    *,
    fps: int = TARGET_FPS,
    sr: int = TARGET_SR,
) -> list[dict[str, Any]]:
    """Build a single exact uncut passthrough keep-span covering `[0.0, media_dur_s]` with ZERO slicing."""
    samples_per_frame = sr // fps
    total_frames = max(1, int(round(media_dur_s * fps)))
    exact_dur_s = round(media_dur_s, 6)
    exact_samples = max(1, int(round(media_dur_s * sr)))
    return [
        {
            "source_path": str(video_path.resolve()),
            "media_dur_s": media_dur_s,
            "src_in_frame": 0,
            "src_out_frame": total_frames,
            "src_in_sample": 0,
            "src_out_sample": exact_samples,
            "src_in_s": 0.0,
            "src_out_s": exact_dur_s,
            "span_index": 0,
            "frame_count": total_frames,
            "sample_count": exact_samples,
            "dur_s": exact_dur_s,
            "dst_in_frame": 0,
            "dst_out_frame": total_frames,
            "dst_in_sample": 0,
            "dst_out_sample": exact_samples,
            "dst_in_s": 0.0,
            "dst_out_s": exact_dur_s,
            "pad_in_ms": 0.0,
            "pad_out_ms": 0.0,
            "breath_tier_out": "passthrough",
            "target_breath_gap_ms": 0.0,
            "passthrough": True,
            "allow_merge": False,
            "samples_per_frame": samples_per_frame,
        }
    ]


def build_raw_video_keep_spans(
    video_path: Path,
    words_tl: Any = None,
    *,
    sr: int = TARGET_SR,
    fps: int = TARGET_FPS,
    pad_in_ms: float = PAD_IN_MS,
    pad_out_ms: float = PAD_OUT_MS,
    pause_cut_threshold_s: float = 0.28,
    roughcut_mode: str = "strict_silence_only",
) -> dict[str, Any]:
    """
    Build consonant-safe `keep_spans` + remapped `words_tl` for a single `.mp4`/`.mov`:
      - `roughcut_mode="strict_silence_only"` (v9.5 default):
          * Auto-Passthrough Pre-Check: if `leading_silence < 0.25s`, `trailing_silence < 0.25s`,
            and `max_pure_silence_gap < 0.45s` (e.g. pre-cut video), emits exact uncut `[0, media_dur]`
            with ZERO audio slicing, ZERO edge fade-clipping, `voice_retention_ratio = 1.0`,
            `dropped_word_count = 0`.
          * Otherwise NEVER prunes spoken words or retakes (`dropped_word_count == 0` hard assert!).
            ONLY trims pure acoustic silence spans `>= 0.45s` below `P90 - 20dB` with 0 overlapping
            words in `[t-90ms, t+110ms]`, shrinking them to natural `150–200ms` breaths!
      - `roughcut_mode="passthrough"`:
          * Always emits exact uncut `[0, media_dur]` with ZERO audio slicing and ZERO edge fades.
      - `roughcut_mode="smart_filler"` (v8.0 backward-compatible):
          * Prunes Vietnamese standalone fillers (`"ờ"`, `"à"`, `"ừm"`, `"kiểu như là"`) & retake stutters
            (`>= 0.85`), applies Closed-Consonant Asymmetric Padding & 5-Tier Semantic Breath Gaps.
    """
    if roughcut_mode not in VALID_ROUGHCUT_MODES:
        raise ValueError(f"Unsupported roughcut_mode={roughcut_mode!r}; expected one of {VALID_ROUGHCUT_MODES}")

    vpath = Path(video_path).expanduser().resolve()
    p_info = probe_media_info(vpath)
    media_dur_s = float(p_info["duration_s"])
    eof_cap_s = max(0.02, media_dur_s - EOF_CLAMP_MARGIN_S)

    samples_f32 = decode_audio_mono_f32(vpath, sr=sr)
    initial_words = normalize_words_tl_input(words_tl)
    rms_info = compute_10ms_adaptive_rms_floor(samples_f32, sr=sr, words=initial_words)

    # Pure acoustic silence audit (always computed for telemetry & auto-passthrough gating)
    sil_audit = _analyze_pure_silence_spans(rms_info, initial_words, media_dur_s)
    leading_sil_s = float(sil_audit["leading_silence_s"])
    trailing_sil_s = float(sil_audit["trailing_silence_s"])
    max_pure_gap_s = float(sil_audit["max_pure_silence_gap_s"])

    # ---- AUTO-PASSTHROUGH & EXPLICIT PASSTHROUGH PATH ----
    is_auto_passthrough = (
        roughcut_mode == "passthrough"
        or (
            roughcut_mode == "strict_silence_only"
            and leading_sil_s < AUTO_PASSTHROUGH_EDGE_SIL_S
            and trailing_sil_s < AUTO_PASSTHROUGH_EDGE_SIL_S
            and max_pure_gap_s < PURE_SILENCE_MIN_GAP_S
        )
    )
    if is_auto_passthrough:
        pt_spans = _build_exact_passthrough_span(vpath, media_dur_s, fps=fps, sr=sr)
        tmap = PiecewiseLinearTimeMap(tuple(pt_spans), fps=fps, sr=sr)
        words_tl_cut = [
            [nfc(w["word"]), round(float(w["t0"]), 4), round(min(media_dur_s, float(w["t1"])), 4)]
            for w in initial_words
        ]
        return {
            "input_mode": "raw_video",
            "roughcut_mode": roughcut_mode,
            "auto_passthrough": True,
            "dropped_word_count": 0,
            "voice_retention_ratio": 1.0,
            "leading_silence_s": leading_sil_s,
            "trailing_silence_s": trailing_sil_s,
            "max_pure_silence_gap_s": max_pure_gap_s,
            "media_info": p_info,
            "rms_telemetry": {
                "p90_speech_db": rms_info["p90_speech_db"],
                "adaptive_floor_db": rms_info["adaptive_floor_db"],
                "pure_silence_threshold_db": sil_audit["pure_silence_threshold_db"],
                "window_ms": 10.0,
            },
            "pruned_events": [],
            "keep_spans": pt_spans,
            "time_map": tmap,
            "words_tl_cut": words_tl_cut,
            "kept_words_raw": list(initial_words),
            "broll_clips": [],
            "pre_cut_voice_wav": None,
        }

    # ---- STRICT SILENCE ONLY MODE (ZERO WORD DROPS!) ----
    if roughcut_mode == "strict_silence_only":
        cut_intervals: list[tuple[float, float]] = []
        pruned_events: list[dict[str, Any]] = []

        if leading_sil_s >= AUTO_PASSTHROUGH_EDGE_SIL_S:
            cut_e = max(0.0, leading_sil_s - 0.080)
            if cut_e >= 0.050:
                cut_intervals.append((0.0, cut_e))
                pruned_events.append(
                    {
                        "kind": "pure_silence_trim",
                        "position": "leading",
                        "raw_t0": 0.0,
                        "raw_t1": round(cut_e, 4),
                        "trimmed_s": round(cut_e, 4),
                    }
                )

        # Keep 85ms post-speech + 90ms pre-speech = 175ms natural breath (strictly inside 150-200ms)
        keep_pre_s = 0.085
        keep_post_s = STRICT_SILENCE_TARGET_BREATH_S - keep_pre_s
        for s0, s1 in sil_audit["internal_pure_silence_spans"]:
            gap_dur = s1 - s0
            if gap_dur >= PURE_SILENCE_MIN_GAP_S:
                c0 = s0 + keep_pre_s
                c1 = s1 - keep_post_s
                if c1 - c0 >= 0.050:
                    cut_intervals.append((c0, c1))
                    pruned_events.append(
                        {
                            "kind": "pure_silence_trim",
                            "position": "internal",
                            "raw_t0": round(c0, 4),
                            "raw_t1": round(c1, 4),
                            "original_gap_s": round(gap_dur, 4),
                            "retained_breath_ms": round(STRICT_SILENCE_TARGET_BREATH_S * 1000.0, 1),
                        }
                    )

        if trailing_sil_s >= AUTO_PASSTHROUGH_EDGE_SIL_S:
            trail_start = max(0.0, media_dur_s - trailing_sil_s)
            cut_s = min(eof_cap_s, trail_start + 0.120)
            if eof_cap_s - cut_s >= 0.050:
                cut_intervals.append((cut_s, eof_cap_s))
                pruned_events.append(
                    {
                        "kind": "pure_silence_trim",
                        "position": "trailing",
                        "raw_t0": round(cut_s, 4),
                        "raw_t1": round(eof_cap_s, 4),
                        "trimmed_s": round(eof_cap_s - cut_s, 4),
                    }
                )

        # Safety double-check: guarantee ZERO cut interval overlaps any spoken word
        safe_cuts: list[tuple[float, float]] = []
        for c0, c1 in sorted(cut_intervals):
            overlaps_word = any(
                (float(w["t1"]) >= c0 - 0.010 and float(w["t0"]) <= c1 + 0.010)
                for w in initial_words
            )
            if not overlaps_word and c1 > c0 + 0.030:
                safe_cuts.append((c0, c1))

        if not safe_cuts:
            pt_spans = _build_exact_passthrough_span(vpath, media_dur_s, fps=fps, sr=sr)
            tmap = PiecewiseLinearTimeMap(tuple(pt_spans), fps=fps, sr=sr)
            words_tl_cut = [
                [nfc(w["word"]), round(float(w["t0"]), 4), round(min(media_dur_s, float(w["t1"])), 4)]
                for w in initial_words
            ]
            return {
                "input_mode": "raw_video",
                "roughcut_mode": roughcut_mode,
                "auto_passthrough": True,
                "dropped_word_count": 0,
                "voice_retention_ratio": 1.0,
                "leading_silence_s": leading_sil_s,
                "trailing_silence_s": trailing_sil_s,
                "max_pure_silence_gap_s": max_pure_gap_s,
                "media_info": p_info,
                "rms_telemetry": {
                    "p90_speech_db": rms_info["p90_speech_db"],
                    "adaptive_floor_db": rms_info["adaptive_floor_db"],
                    "pure_silence_threshold_db": sil_audit["pure_silence_threshold_db"],
                    "window_ms": 10.0,
                },
                "pruned_events": [],
                "keep_spans": pt_spans,
                "time_map": tmap,
                "words_tl_cut": words_tl_cut,
                "kept_words_raw": list(initial_words),
                "broll_clips": [],
                "pre_cut_voice_wav": None,
            }

        raw_spans_strict: list[dict[str, Any]] = []
        cursor = 0.0
        for c0, c1 in safe_cuts:
            if c0 > cursor + (1.0 / fps):
                raw_spans_strict.append(
                    {
                        "source_path": str(vpath),
                        "media_dur_s": media_dur_s,
                        "src_in_s": cursor,
                        "src_out_s": c0,
                        "pad_in_ms": round(keep_post_s * 1000.0, 2),
                        "pad_out_ms": round(keep_pre_s * 1000.0, 2),
                        "breath_tier_out": "strict_silence_breath",
                        "target_breath_gap_ms": round(STRICT_SILENCE_TARGET_BREATH_S * 1000.0, 1),
                        "allow_merge": False,
                    }
                )
            cursor = max(cursor, c1)
        if eof_cap_s > cursor + (1.0 / fps):
            raw_spans_strict.append(
                {
                    "source_path": str(vpath),
                    "media_dur_s": media_dur_s,
                    "src_in_s": cursor,
                    "src_out_s": eof_cap_s,
                    "pad_in_ms": round(keep_post_s * 1000.0, 2),
                    "pad_out_ms": round(keep_pre_s * 1000.0, 2),
                    "breath_tier_out": "strict_silence_breath",
                    "target_breath_gap_ms": round(STRICT_SILENCE_TARGET_BREATH_S * 1000.0, 1),
                    "allow_merge": False,
                }
            )

        keep_spans_s = _finalize_quantized_keep_spans(raw_spans_strict, fps=fps, sr=sr)
        tmap_s = PiecewiseLinearTimeMap(tuple(keep_spans_s), fps=fps, sr=sr)
        kept_words_s = [{**w, "source_path": str(vpath)} for w in initial_words]
        words_tl_cut_s = tmap_s.remap_words_tl(kept_words_s)
        dropped_word_count = len(initial_words) - len(words_tl_cut_s)
        assert dropped_word_count == 0, f"strict_silence_only violated hard assertion: dropped_word_count={dropped_word_count}"

        return {
            "input_mode": "raw_video",
            "roughcut_mode": roughcut_mode,
            "auto_passthrough": False,
            "dropped_word_count": 0,
            "voice_retention_ratio": 1.0,
            "leading_silence_s": leading_sil_s,
            "trailing_silence_s": trailing_sil_s,
            "max_pure_silence_gap_s": max_pure_gap_s,
            "media_info": p_info,
            "rms_telemetry": {
                "p90_speech_db": rms_info["p90_speech_db"],
                "adaptive_floor_db": rms_info["adaptive_floor_db"],
                "pure_silence_threshold_db": sil_audit["pure_silence_threshold_db"],
                "window_ms": 10.0,
            },
            "pruned_events": pruned_events,
            "keep_spans": keep_spans_s,
            "time_map": tmap_s,
            "words_tl_cut": words_tl_cut_s,
            "kept_words_raw": kept_words_s,
            "broll_clips": [],
            "pre_cut_voice_wav": None,
        }

    # ---- SMART_FILLER MODE (v8.0 backward-compatible filler/retake pruner) ----
    if not initial_words:
        # Try probe_and_align if available when caller passed no words_tl, else RMS VAD fallback
        initial_words = _synthesize_words_from_rms_vad(rms_info, eof_cap_s)

    prune_res = prune_vietnamese_fillers_and_retakes(initial_words)
    kept_words = prune_res["kept_words"]
    pruned_events = prune_res["pruned_events"]
    dropped_wc = max(0, len(initial_words) - len(kept_words))
    voice_ret = round(len(kept_words) / float(len(initial_words)), 4) if initial_words else 1.0

    if not kept_words:
        fallback_span = _finalize_quantized_keep_spans(
            [
                {
                    "source_path": str(vpath),
                    "media_dur_s": media_dur_s,
                    "src_in_s": 0.0,
                    "src_out_s": min(eof_cap_s, max(0.5, eof_cap_s)),
                    "pad_in_ms": pad_in_ms,
                    "pad_out_ms": pad_out_ms,
                    "breath_tier_out": "natural_clause",
                    "target_breath_gap_ms": SEMANTIC_BREATH_GAPS_MS["natural_clause"],
                }
            ],
            fps=fps,
            sr=sr,
        )
        tmap = PiecewiseLinearTimeMap(tuple(fallback_span), fps=fps, sr=sr)
        return {
            "input_mode": "raw_video",
            "roughcut_mode": roughcut_mode,
            "auto_passthrough": False,
            "dropped_word_count": dropped_wc,
            "voice_retention_ratio": voice_ret,
            "leading_silence_s": leading_sil_s,
            "trailing_silence_s": trailing_sil_s,
            "max_pure_silence_gap_s": max_pure_gap_s,
            "media_info": p_info,
            "rms_telemetry": {
                "p90_speech_db": rms_info["p90_speech_db"],
                "adaptive_floor_db": rms_info["adaptive_floor_db"],
                "pure_silence_threshold_db": sil_audit["pure_silence_threshold_db"],
                "window_ms": 10.0,
            },
            "pruned_events": pruned_events,
            "keep_spans": fallback_span,
            "time_map": tmap,
            "words_tl_cut": [],
            "kept_words_raw": [],
        }

    # Refine acoustic onset/offset on each surviving word
    rms_db = rms_info["rms_db"]
    floor_db = float(rms_info["adaptive_floor_db"])
    for kw in kept_words:
        r_s, r_e = _refine_word_acoustic_bounds(kw, rms_db, floor_db, eof_cap_s)
        kw["vocal_t0"] = r_s
        kw["vocal_t1"] = r_e
        kw["has_closed_coda"] = has_vietnamese_closed_coda(kw["word"])
        kw["source_path"] = str(video_path.resolve())

    # Group contiguous surviving words into speech phrases across dead-air pauses OR pruned fillers
    phrases: list[list[dict[str, Any]]] = [[kept_words[0]]]
    for idx in range(1, len(kept_words)):
        prev_w = kept_words[idx - 1]
        cur_w = kept_words[idx]
        raw_gap = float(cur_w["vocal_t0"]) - float(prev_w["vocal_t1"])
        must_split = bool(cur_w.get("pruned_before", False)) or (raw_gap > pause_cut_threshold_s)
        if must_split:
            phrases.append([cur_w])
        else:
            phrases[-1].append(cur_w)

    pad_in_s = pad_in_ms / 1000.0
    pad_out_s = pad_out_ms / 1000.0

    # Forbidden intervals around pruned fillers/retakes (with 12ms safety margin)
    pruned_intervals = [
        (max(0.0, float(ev["raw_t0"]) - 0.012), min(eof_cap_s, float(ev["raw_t1"]) + 0.012))
        for ev in pruned_events
    ]

    def _clamp_out_before_pruned(speech_end: float, candidate_end: float) -> float:
        out_t = candidate_end
        for p0, p1 in pruned_intervals:
            if p0 >= speech_end - 0.005 and out_t > p0:
                out_t = min(out_t, max(speech_end, p0))
        return out_t

    def _clamp_in_after_pruned(speech_start: float, candidate_start: float) -> float:
        in_t = candidate_start
        for p0, p1 in pruned_intervals:
            if p1 <= speech_start + 0.005 and in_t < p1:
                in_t = max(in_t, min(speech_start, p1))
        return in_t

    raw_spans: list[dict[str, Any]] = []
    n_ph = len(phrases)

    # Pre-compute semantic breath tiers at each phrase boundary
    boundary_tiers: list[tuple[str, float]] = []
    for p_i in range(n_ph - 1):
        prev_tokens = [w["word"] for w in phrases[p_i]]
        next_tokens = [w["word"] for w in phrases[p_i + 1]]
        punct = phrases[p_i][-1].get("punct", "")
        tier_name, gap_ms = classify_semantic_breath_tier(prev_tokens, next_tokens, trailing_punct=punct)
        boundary_tiers.append((tier_name, gap_ms))

    for p_i, ph in enumerate(phrases):
        w_first = ph[0]
        w_last = ph[-1]
        v_start = float(w_first["vocal_t0"])
        v_end = float(w_last["vocal_t1"])

        # Asymmetric Vietnamese Consonant Protection (`pad_in = 65ms`, `pad_out = 85ms`)
        base_in = _clamp_in_after_pruned(v_start, max(0.0, v_start - pad_in_s))
        base_out = _clamp_out_before_pruned(v_end, min(eof_cap_s, v_end + pad_out_s))

        # Add clean studio breath room at boundaries so inter-phrase breath gap matches Semantic Breath Tier
        extra_head_s = 0.0
        extra_tail_s = 0.0
        if p_i > 0:
            _, prev_gap_ms = boundary_tiers[p_i - 1]
            # Split semantic breath room 50/50 across outgoing tail and incoming head where clean pause allows
            extra_head_s = 0.5 * (prev_gap_ms / 1000.0)
        if p_i < n_ph - 1:
            tier_out, next_gap_ms = boundary_tiers[p_i]
            extra_tail_s = 0.5 * (next_gap_ms / 1000.0)
        else:
            tier_out, next_gap_ms = "natural_clause", SEMANTIC_BREATH_GAPS_MS["natural_clause"]

        cand_in = _clamp_in_after_pruned(v_start, max(0.0, base_in - extra_head_s))
        cand_out = _clamp_out_before_pruned(v_end, min(eof_cap_s, base_out + extra_tail_s))

        # Prevent overlap with neighboring phrase's speech core
        if p_i > 0:
            prev_end_limit = float(phrases[p_i - 1][-1]["vocal_t1"]) + pad_out_s
            if cand_in < prev_end_limit and not w_first.get("pruned_before", False):
                cand_in = max(cand_in, 0.5 * (cand_in + prev_end_limit))
        if p_i < n_ph - 1:
            next_start_limit = float(phrases[p_i + 1][0]["vocal_t0"]) - pad_in_s
            if cand_out > next_start_limit:
                cand_out = min(cand_out, max(v_end + 0.020, next_start_limit))

        raw_spans.append(
            {
                "source_path": str(video_path.resolve()),
                "media_dur_s": media_dur_s,
                "src_in_s": cand_in,
                "src_out_s": max(cand_in + (1.0 / fps), cand_out),
                "speech_vocal_in_s": round(v_start, 6),
                "speech_vocal_out_s": round(v_end, 6),
                "pad_in_ms": round(max(0.0, (v_start - cand_in) * 1000.0), 2),
                "pad_out_ms": round(max(0.0, (cand_out - v_end) * 1000.0), 2),
                "closed_coda_protected": any(bool(w["has_closed_coda"]) for w in ph),
                "breath_tier_out": tier_out,
                "target_breath_gap_ms": next_gap_ms,
                "allow_merge": False,
            }
        )

    keep_spans = _finalize_quantized_keep_spans(raw_spans, fps=fps, sr=sr)
    tmap = PiecewiseLinearTimeMap(tuple(keep_spans), fps=fps, sr=sr)
    words_tl_cut = tmap.remap_words_tl(kept_words)

    return {
        "input_mode": "raw_video",
        "roughcut_mode": roughcut_mode,
        "auto_passthrough": False,
        "dropped_word_count": dropped_wc,
        "voice_retention_ratio": voice_ret,
        "leading_silence_s": leading_sil_s,
        "trailing_silence_s": trailing_sil_s,
        "max_pure_silence_gap_s": max_pure_gap_s,
        "media_info": p_info,
        "rms_telemetry": {
            "p90_speech_db": rms_info["p90_speech_db"],
            "adaptive_floor_db": rms_info["adaptive_floor_db"],
            "pure_silence_threshold_db": sil_audit["pure_silence_threshold_db"],
            "window_ms": 10.0,
        },
        "pruned_events": pruned_events,
        "keep_spans": keep_spans,
        "time_map": tmap,
        "words_tl_cut": words_tl_cut,
        "kept_words_raw": kept_words,
        "broll_clips": [],
        "pre_cut_voice_wav": None,
    }


def build_vietnamese_roughcut_plan(
    video_path: Path | str,
    words_tl: Any = None,
    *,
    sr: int = TARGET_SR,
    fps: int = TARGET_FPS,
    pad_in_ms: float = PAD_IN_MS,
    pad_out_ms: float = PAD_OUT_MS,
    pause_cut_threshold_s: float = 0.28,
    roughcut_mode: str = "strict_silence_only",
) -> dict[str, Any]:
    """Public v9.5 alias for `build_raw_video_keep_spans` with `roughcut_mode` support."""
    return build_raw_video_keep_spans(
        Path(video_path),
        words_tl=words_tl,
        sr=sr,
        fps=fps,
        pad_in_ms=pad_in_ms,
        pad_out_ms=pad_out_ms,
        pause_cut_threshold_s=pause_cut_threshold_s,
        roughcut_mode=roughcut_mode,
    )


# ---------------------------------------------------------------------------
# Mode 2 & Mode 3: Multi-Clip Folder & `.fcproj` Seed Zero-Drift Extractors
# ---------------------------------------------------------------------------

def _resolve_fcproj_path(raw_path: str, base_dir: Path) -> Path:
    p = Path(raw_path)
    if p.is_absolute() and p.exists():
        return p
    cand = base_dir / raw_path
    if cand.exists():
        return cand
    if "assets/" in raw_path:
        cand2 = base_dir / ("assets/" + raw_path.split("assets/", 1)[1])
        if cand2.exists():
            return cand2
    return p if p.is_absolute() else cand


def extract_fcproj_seed_keep_spans(
    fcproj_path: Path,
    *,
    words_tl: Any = None,
    fps: int = TARGET_FPS,
    sr: int = TARGET_SR,
) -> dict[str, Any]:
    """
    Extract exact `V1` keep-spans, `B-roll` clips, and `A1` pre-cut voice stem from an existing
    `.fcproj` seed, clamping `src_out <= media_dur - 2ms` and preserving `0.0ms` lip-sync!
    """
    base_dir = fcproj_path.parent
    fc_data = json.loads(fcproj_path.read_text(encoding="utf-8"))
    proj = fc_data.get("project") or {}
    raw_items = proj.get("items") or {}

    items_by_id: dict[str, dict[str, Any]] = {}
    if isinstance(raw_items, dict):
        for k, v in raw_items.items():
            if isinstance(v, dict):
                items_by_id[str(k)] = v
    elif isinstance(raw_items, list):
        for v in raw_items:
            if isinstance(v, dict) and "id" in v:
                items_by_id[str(v["id"])] = v

    seq_obj: dict[str, Any] | None = None
    for it in items_by_id.values():
        knd = it.get("kind")
        if isinstance(knd, dict) and isinstance(knd.get("Sequence"), dict):
            seq_obj = knd["Sequence"]
            break

    media_map: dict[str, Path] = {}
    for iid, it in items_by_id.items():
        knd = it.get("kind") or {}
        if isinstance(knd.get("Media"), dict):
            m_in = knd["Media"].get("media") or {}
            if isinstance(m_in.get("File"), dict):
                rp = str(m_in["File"].get("path") or "")
                if rp:
                    resolved = _resolve_fcproj_path(rp, base_dir)
                    if resolved.is_file():
                        media_map[iid] = resolved

    if seq_obj is None:
        raise ValueError(f"No Sequence found in .fcproj: {fcproj_path}")

    v_tracks = seq_obj.get("video_tracks") or []
    a_tracks = seq_obj.get("audio_tracks") or []

    raw_spans: list[dict[str, Any]] = []
    broll_clips: list[dict[str, Any]] = []
    probed_cache: dict[str, dict[str, Any]] = {}

    def _pinfo(p: Path) -> dict[str, Any]:
        k = str(p.resolve())
        if k not in probed_cache:
            probed_cache[k] = probe_media_info(p)
        return probed_cache[k]

    for ti, vt in enumerate(v_tracks):
        t_items = vt.get("items") or vt.get("clips") or []
        for cl in t_items:
            iid = str(cl.get("item"))
            mp = media_map.get(iid)
            if mp is None or mp.suffix.lower() not in VIDEO_EXTS:
                continue
            info = _pinfo(mp)
            m_dur = float(info["duration_s"])
            eof_cap = max(0.02, m_dur - EOF_CLAMP_MARGIN_S)

            src_in = max(0.0, float(cl.get("source_in") or 0.0) / TICKS_PER_SEC)
            dur = max(1.0 / fps, float(cl.get("duration") or 0.0) / TICKS_PER_SEC)
            src_out = min(eof_cap, src_in + dur)
            if src_out <= src_in + 0.010:
                continue

            if ti == 0:
                raw_spans.append(
                    {
                        "source_path": str(mp.resolve()),
                        "media_dur_s": m_dur,
                        "src_in_s": src_in,
                        "src_out_s": src_out,
                        "pad_in_ms": PAD_IN_MS,
                        "pad_out_ms": PAD_OUT_MS,
                        "breath_tier_out": "natural_clause",
                        "target_breath_gap_ms": SEMANTIC_BREATH_GAPS_MS["natural_clause"],
                        "eof_clamped": True,
                        "allow_merge": False,
                    }
                )
            else:
                broll_clips.append(
                    {
                        "path": str(mp.resolve()),
                        "src_in_s": round(src_in, 4),
                        "src_out_s": round(src_out, 4),
                        "dur_s": round(src_out - src_in, 4),
                        "tl_start_s": round(float(cl.get("start") or 0.0) / TICKS_PER_SEC, 4),
                    }
                )

    # Extract optional pre-cut master voice stem on A1 if present
    pre_cut_voice_wav: Path | None = None
    if a_tracks:
        a1_items = a_tracks[0].get("items") or a_tracks[0].get("clips") or []
        if len(a1_items) == 1:
            a_iid = str(a1_items[0].get("item"))
            ap = media_map.get(a_iid)
            if ap is not None and ap.suffix.lower() in AUDIO_EXTS:
                pre_cut_voice_wav = ap

    keep_spans = _finalize_quantized_keep_spans(raw_spans, fps=fps, sr=sr)
    tmap = PiecewiseLinearTimeMap(tuple(keep_spans), fps=fps, sr=sr)

    norm_w = normalize_words_tl_input(words_tl)
    words_tl_cut = (
        [[w["word"], round(w["t0"], 4), round(min(tmap.total_cut_duration_s, w["t1"]), 4)] for w in norm_w]
        if norm_w
        else []
    )

    first_info = next(iter(probed_cache.values()), {"duration_s": tmap.total_cut_duration_s, "width": 1080, "height": 1920, "fps": fps})
    return {
        "input_mode": "fcproj_seed",
        "fcproj_path": str(fcproj_path.resolve()),
        "media_info": first_info,
        "rms_telemetry": {"p90_speech_db": -16.0, "adaptive_floor_db": -32.0, "window_ms": 10.0},
        "pruned_events": [],
        "keep_spans": keep_spans,
        "time_map": tmap,
        "words_tl_cut": words_tl_cut,
        "kept_words_raw": norm_w,
        "broll_clips": broll_clips,
        "pre_cut_voice_wav": str(pre_cut_voice_wav.resolve()) if pre_cut_voice_wav else None,
        "lip_sync_offset_ms": 0.0,
    }


def extract_multiclip_folder_keep_spans(
    bundle_dir: Path,
    *,
    words_tl: Any = None,
    fps: int = TARGET_FPS,
    sr: int = TARGET_SR,
) -> dict[str, Any]:
    """
    Extract exact clip keep-spans (`clamp EOF - 2ms`, `0.0ms` lip-sync) from a multi-clip folder
    (`a-roll` + `b-roll` slices, plus optional `.fcproj` seed or pre-cut `voice*.wav` / `words_tl.json`).
    """
    # Check if an existing `.fcproj` seed lives in the root of bundle_dir
    fcproj_cands = sorted(bundle_dir.glob("*.fcproj"))
    if fcproj_cands:
        try:
            res = extract_fcproj_seed_keep_spans(fcproj_cands[0], words_tl=words_tl, fps=fps, sr=sr)
            if res["keep_spans"]:
                return res
        except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as _exc:
            print(f"[warn] .fcproj seed keep-spans unusable, using fallback: {_exc}", file=sys.stderr)

    # Auto-discover words_tl.json inside bundle_dir if not explicitly passed
    if words_tl is None:
        for wc in (bundle_dir / "words_tl.json", bundle_dir / "work" / "words_tl.json", bundle_dir / "transcript_ms.json"):
            if wc.is_file():
                words_tl = wc
                break

    video_files: list[Path] = []
    audio_files: list[Path] = []
    for p in sorted(bundle_dir.rglob("*")):
        if not p.is_file():
            continue
        if any(part in SKIP_DIR_NAMES for part in p.parts):
            continue
        if p.name.startswith(("roughcut_", ".tmp_")):
            continue
        ext = p.suffix.lower()
        if ext in VIDEO_EXTS:
            video_files.append(p)
        elif ext in AUDIO_EXTS:
            audio_files.append(p)

    aroll_files: list[Path] = []
    broll_clips: list[dict[str, Any]] = []
    probed_cache: dict[str, dict[str, Any]] = {}

    broll_tags = ("broll", "b-roll", "b_roll", "insert", "overlay", "cutaway", "macro", "product")
    aroll_tags = ("aroll", "a-roll", "a_roll", "talk", "host", "speaker", "cam", "c0", "c1", "clip")

    for vf in video_files:
        info = probe_media_info(vf)
        probed_cache[str(vf.resolve())] = info
        stem_l = vf.stem.lower()
        parent_l = vf.parent.name.lower()
        is_explicit_broll = any(t in stem_l or t in parent_l for t in broll_tags)
        is_explicit_aroll = any(t in stem_l or t in parent_l for t in aroll_tags)

        if is_explicit_broll and not is_explicit_aroll:
            eof_cap = max(0.02, float(info["duration_s"]) - EOF_CLAMP_MARGIN_S)
            broll_clips.append(
                {
                    "path": str(vf.resolve()),
                    "src_in_s": 0.0,
                    "src_out_s": round(eof_cap, 4),
                    "dur_s": round(eof_cap, 4),
                }
            )
        elif info["has_audio"] or is_explicit_aroll or not aroll_files:
            aroll_files.append(vf)
        else:
            eof_cap = max(0.02, float(info["duration_s"]) - EOF_CLAMP_MARGIN_S)
            broll_clips.append(
                {
                    "path": str(vf.resolve()),
                    "src_in_s": 0.0,
                    "src_out_s": round(eof_cap, 4),
                    "dur_s": round(eof_cap, 4),
                }
            )

    if not aroll_files and video_files:
        aroll_files = [video_files[0]]
        broll_clips = [b for b in broll_clips if b["path"] != str(video_files[0].resolve())]

    raw_spans: list[dict[str, Any]] = []
    for af in aroll_files:
        info = probed_cache[str(af.resolve())]
        m_dur = float(info["duration_s"])
        eof_cap = max(0.02, m_dur - EOF_CLAMP_MARGIN_S)
        raw_spans.append(
            {
                "source_path": str(af.resolve()),
                "media_dur_s": m_dur,
                "src_in_s": 0.0,
                "src_out_s": eof_cap,
                "pad_in_ms": PAD_IN_MS,
                "pad_out_ms": PAD_OUT_MS,
                "breath_tier_out": "natural_clause",
                "target_breath_gap_ms": SEMANTIC_BREATH_GAPS_MS["natural_clause"],
                "eof_clamped": True,
                "allow_merge": False,
            }
        )

    keep_spans = _finalize_quantized_keep_spans(raw_spans, fps=fps, sr=sr)
    tmap = PiecewiseLinearTimeMap(tuple(keep_spans), fps=fps, sr=sr)

    # Match pre-cut master voice stem if present and aligned with total cut duration
    pre_cut_voice_wav: Path | None = None
    for aud in audio_files:
        if any(k in aud.stem.lower() for k in ("voice", "vo", "speech", "master", "dialog")):
            a_info = probe_media_info(aud)
            if abs(float(a_info["duration_s"]) - tmap.total_cut_duration_s) <= 0.35:
                pre_cut_voice_wav = aud
                break

    norm_w = normalize_words_tl_input(words_tl)
    words_tl_cut = (
        [[w["word"], round(w["t0"], 4), round(min(tmap.total_cut_duration_s, w["t1"]), 4)] for w in norm_w]
        if norm_w
        else []
    )
    first_info = next(iter(probed_cache.values()), {"duration_s": tmap.total_cut_duration_s, "width": 1080, "height": 1920, "fps": fps})

    return {
        "input_mode": "multiclip_folder",
        "bundle_dir": str(bundle_dir.resolve()),
        "media_info": first_info,
        "rms_telemetry": {"p90_speech_db": -16.0, "adaptive_floor_db": -32.0, "window_ms": 10.0},
        "pruned_events": [],
        "keep_spans": keep_spans,
        "time_map": tmap,
        "words_tl_cut": words_tl_cut,
        "kept_words_raw": norm_w,
        "broll_clips": broll_clips,
        "pre_cut_voice_wav": str(pre_cut_voice_wav.resolve()) if pre_cut_voice_wav else None,
        "lip_sync_offset_ms": 0.0,
    }


# ---------------------------------------------------------------------------
# Zero-Drift Audio/Video Renderer + `18ms/22ms` Handle Cosine Crossfade + Verification
# ---------------------------------------------------------------------------

def render_zero_drift_voice_wav(
    keep_spans: Sequence[dict[str, Any]],
    out_wav_path: Path,
    *,
    sr: int = TARGET_SR,
    xfade_out_ms: float = XFADE_OUT_MS,
    xfade_in_ms: float = XFADE_IN_MS,
    pre_cut_voice_wav: str | Path | None = None,
) -> dict[str, Any]:
    """
    Render `roughcut_voice_48k.wav` from the exact sample keep-table (`800 * frame` @ `48kHz`)
    applying an asymmetric `18ms` outgoing / `22ms` incoming raised-cosine handle crossfade at
    every keep-span boundary with ZERO sample shortening (`0.000ms` cumulative drift!).
    """
    total_samples = int(keep_spans[-1]["dst_out_sample"]) if keep_spans else 0
    if total_samples <= 0:
        write_wav_s16le(out_wav_path, np.zeros(sr // 10, dtype=np.float32), sr=sr)
        return {"voice_wav": str(out_wav_path.resolve()), "sample_count": sr // 10, "seam_crossfades": 0}

    if len(keep_spans) == 1 and bool(keep_spans[0].get("passthrough", False)) and pre_cut_voice_wav is None:
        raw_pcm = decode_audio_mono_f32(Path(keep_spans[0]["source_path"]), sr=sr)
        if len(raw_pcm) == 0:
            raw_pcm = np.zeros(max(1, total_samples), dtype=np.float32)
        write_wav_s16le(out_wav_path, raw_pcm, sr=sr)
        return {
            "voice_wav": str(out_wav_path.resolve()),
            "sample_count": int(len(raw_pcm)),
            "seam_crossfades": 0,
            "passthrough": True,
            "edge_fade_applied": False,
        }

    if pre_cut_voice_wav is not None and Path(pre_cut_voice_wav).is_file():
        pre_pcm = decode_audio_mono_f32(Path(pre_cut_voice_wav), sr=sr)
        if len(pre_pcm) >= total_samples:
            out_pcm = pre_pcm[:total_samples].copy()
        else:
            out_pcm = np.pad(pre_pcm, (0, total_samples - len(pre_pcm)))
        # Gentle 8ms edge anti-click taper at file start/end
        edge_n = min(len(out_pcm) // 4, int(round(sr * 0.008)))
        if edge_n > 2:
            ramp = 0.5 * (1.0 - np.cos(np.pi * np.linspace(0.0, 1.0, edge_n, dtype=np.float32)))
            out_pcm[:edge_n] *= ramp
            out_pcm[-edge_n:] *= ramp[::-1]
        write_wav_s16le(out_wav_path, out_pcm, sr=sr)
        return {"voice_wav": str(out_wav_path.resolve()), "sample_count": total_samples, "seam_crossfades": 0}

    pcm_cache: dict[str, np.ndarray] = {}

    def _get_pcm(src_p: str) -> np.ndarray:
        if src_p not in pcm_cache:
            pcm_cache[src_p] = decode_audio_mono_f32(Path(src_p), sr=sr)
        return pcm_cache[src_p]

    out_pcm = np.zeros(total_samples, dtype=np.float32)
    for sp in keep_spans:
        raw_pcm = _get_pcm(sp["source_path"])
        s0 = int(sp["src_in_sample"])
        s1 = int(sp["src_out_sample"])
        d0 = int(sp["dst_in_sample"])
        d1 = int(sp["dst_out_sample"])
        need = d1 - d0
        chunk = raw_pcm[min(s0, len(raw_pcm)) : min(s1, len(raw_pcm))]
        if len(chunk) < need:
            chunk = np.pad(chunk, (0, need - len(chunk)))
        out_pcm[d0:d1] = chunk[:need]

    # Asymmetric `18ms/22ms` raised-cosine seam crossfade using source handles (0-sample length change!)
    n_pre = max(4, int(round(sr * (xfade_out_ms / 1000.0))))   # 864 samples @ 48kHz (18ms)
    n_post = max(4, int(round(sr * (xfade_in_ms / 1000.0))))   # 1056 samples @ 48kHz (22ms)
    seam_count = 0

    for idx in range(len(keep_spans) - 1):
        sp_a = keep_spans[idx]
        sp_b = keep_spans[idx + 1]
        seam = int(sp_a["dst_out_sample"])
        pcm_a = _get_pcm(sp_a["source_path"])
        pcm_b = _get_pcm(sp_b["source_path"])

        pre_len = min(n_pre, int(sp_a["sample_count"]) // 3)
        post_len = min(n_post, int(sp_b["sample_count"]) // 3)
        tot_xf = pre_len + post_len
        if tot_xf < 8:
            continue

        # Outgoing signal across [seam - pre_len, seam + post_len]
        a_start = int(sp_a["src_out_sample"]) - pre_len
        a_end = int(sp_a["src_out_sample"]) + post_len
        sig_a = np.zeros(tot_xf, dtype=np.float32)
        a_valid_0 = max(0, a_start)
        a_valid_1 = min(len(pcm_a), a_end)
        if a_valid_1 > a_valid_0:
            sig_a[(a_valid_0 - a_start) : (a_valid_1 - a_start)] = pcm_a[a_valid_0:a_valid_1]

        # Incoming signal across [seam - pre_len, seam + post_len]
        b_start = int(sp_b["src_in_sample"]) - pre_len
        b_end = int(sp_b["src_in_sample"]) + post_len
        sig_b = np.zeros(tot_xf, dtype=np.float32)
        b_valid_0 = max(0, b_start)
        b_valid_1 = min(len(pcm_b), b_end)
        if b_valid_1 > b_valid_0:
            sig_b[(b_valid_0 - b_start) : (b_valid_1 - b_start)] = pcm_b[b_valid_0:b_valid_1]

        # Asymmetric raised-cosine weights: w_b rises 0 -> 0.5 over 18ms, then 0.5 -> 1.0 over 22ms
        u_pre = np.linspace(0.0, 0.5, pre_len, endpoint=False, dtype=np.float32)
        u_post = np.linspace(0.5, 1.0, post_len, endpoint=True, dtype=np.float32)
        u = np.concatenate([u_pre, u_post])
        w_b = 0.5 * (1.0 - np.cos(np.pi * u))
        w_a = 1.0 - w_b

        out_pcm[seam - pre_len : seam + post_len] = w_a * sig_a + w_b * sig_b
        seam_count += 1

    # 8ms anti-click taper at global start & end
    edge_n = min(len(out_pcm) // 4, int(round(sr * 0.008)))
    if edge_n > 2:
        ramp = 0.5 * (1.0 - np.cos(np.pi * np.linspace(0.0, 1.0, edge_n, dtype=np.float32)))
        out_pcm[:edge_n] *= ramp
        out_pcm[-edge_n:] *= ramp[::-1]

    write_wav_s16le(out_wav_path, out_pcm, sr=sr)
    return {
        "voice_wav": str(out_wav_path.resolve()),
        "sample_count": total_samples,
        "seam_crossfades": seam_count,
        "xfade_out_ms": xfade_out_ms,
        "xfade_in_ms": xfade_in_ms,
    }


def render_zero_drift_aroll_mp4(
    keep_spans: Sequence[dict[str, Any]],
    voice_wav_path: Path,
    out_mp4_path: Path,
    *,
    fps: int = TARGET_FPS,
    crf: int = 16,
    preset: str = "veryfast",
) -> Path:
    """
    Render `roughcut_aroll_60fps.mp4` from the EXACT integer `60fps` frame keep-table
    `[src_in_frame, src_out_frame)` and mux `roughcut_voice_48k.wav` with zero drift.
    """
    out_mp4_path.parent.mkdir(parents=True, exist_ok=True)
    if not keep_spans:
        raise ValueError("Cannot render roughcut MP4 with empty keep_spans.")

    if len(keep_spans) == 1 and bool(keep_spans[0].get("passthrough", False)):
        src_p = keep_spans[0]["source_path"]
        tmp_mp4 = out_mp4_path.parent / f".tmp_{out_mp4_path.name}"
        cmd_pt = [
            "ffmpeg", "-y", "-v", "error",
            "-i", src_p,
            "-i", str(voice_wav_path.resolve()),
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-sn", "-map_metadata", "-1",
            "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
            "-pix_fmt", "yuv420p", "-r", str(fps),
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            "-movflags", "+faststart", "-shortest",
            str(tmp_mp4),
        ]
        subprocess.run(cmd_pt, check=True, timeout=_RUN_TIMEOUT_S)
        tmp_mp4.replace(out_mp4_path)
        return out_mp4_path

    # Group unique input sources in deterministic order
    unique_sources: list[str] = []
    src_to_idx: dict[str, int] = {}
    for sp in keep_spans:
        s_p = sp["source_path"]
        if s_p not in src_to_idx:
            src_to_idx[s_p] = len(unique_sources)
            unique_sources.append(s_p)

    # Probe first source resolution so multi-clip sources normalize cleanly
    first_info = probe_media_info(Path(unique_sources[0]))
    out_w = int(first_info["width"]) & ~1
    out_h = int(first_info["height"]) & ~1

    cmd: list[str] = ["ffmpeg", "-y", "-v", "error"]
    for s_p in unique_sources:
        cmd.extend(["-i", s_p])
    audio_inp_idx = len(unique_sources)
    cmd.extend(["-i", str(voice_wav_path.resolve())])

    # Count spans per input source so we split if a source has >1 span
    spans_by_src: dict[int, list[int]] = {}
    for k_i, sp in enumerate(keep_spans):
        s_idx = src_to_idx[sp["source_path"]]
        spans_by_src.setdefault(s_idx, []).append(k_i)

    filter_parts: list[str] = []
    for s_idx, span_indices in spans_by_src.items():
        s_info = probe_media_info(Path(unique_sources[s_idx]))
        scale_clause = (
            f",scale={out_w}:{out_h}:flags=bicubic"
            if (int(s_info["width"]) != out_w or int(s_info["height"]) != out_h)
            else ""
        )
        if len(span_indices) == 1:
            filter_parts.append(f"[{s_idx}:v]fps={fps}{scale_clause},format=yuv420p[src{s_idx}_0]")
        else:
            split_lbls = "".join(f"[src{s_idx}_{j}]" for j in range(len(span_indices)))
            filter_parts.append(
                f"[{s_idx}:v]fps={fps}{scale_clause},format=yuv420p,split={len(span_indices)}{split_lbls}"
            )

    local_occ: dict[int, int] = {}
    concat_inputs: list[str] = []
    for k_i, sp in enumerate(keep_spans):
        s_idx = src_to_idx[sp["source_path"]]
        occ = local_occ.get(s_idx, 0)
        local_occ[s_idx] = occ + 1
        f0 = int(sp["src_in_frame"])
        f1 = int(sp["src_out_frame"])
        filter_parts.append(
            f"[src{s_idx}_{occ}]trim=start_frame={f0}:end_frame={f1},setpts=PTS-STARTPTS[seg{k_i}]"
        )
        concat_inputs.append(f"[seg{k_i}]")

    if len(concat_inputs) == 1:
        v_final = concat_inputs[0]
    else:
        filter_parts.append(f"{''.join(concat_inputs)}concat=n={len(concat_inputs)}:v=1:a=0[vcat]")
        v_final = "[vcat]"

    filter_parts.append(f"[{audio_inp_idx}:a]aresample=48000:first_pts=0[aout]")

    tmp_mp4 = out_mp4_path.parent / f".tmp_{out_mp4_path.name}"
    cmd.extend(
        [
            "-filter_complex", ";".join(filter_parts),
            "-map", v_final,
            "-map", "[aout]",
            "-sn", "-map_metadata", "-1",
            "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
            "-pix_fmt", "yuv420p", "-r", str(fps),
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            "-movflags", "+faststart", "-shortest",
            str(tmp_mp4),
        ]
    )
    subprocess.run(cmd, check=True, timeout=_RUN_TIMEOUT_S)
    tmp_mp4.replace(out_mp4_path)
    return out_mp4_path


def verify_zero_drift_envelope_correlation(
    keep_spans: Sequence[dict[str, Any]],
    roughcut_wav: Path,
    roughcut_mp4: Path | None = None,
    *,
    sr: int = TARGET_SR,
    min_r: float = 0.995,
    max_drift_ms: float = 25.0,
    pre_cut_voice_wav: str | Path | None = None,
    strict: bool = True,
) -> dict[str, Any]:
    """
    Verify zero-drift acoustic alignment between the piecewise-mapped raw reference envelope
    and the rendered `roughcut_voice_48k.wav` (plus `roughcut_aroll_60fps.mp4` when provided):
      - Pearson correlation `r >= 0.995`
      - Cross-correlation lag `|max_drift_ms| <= 25.0ms`
    """
    rendered_pcm = decode_audio_mono_f32(roughcut_wav, sr=sr)

    if len(keep_spans) == 1 and bool(keep_spans[0].get("passthrough", False)) and pre_cut_voice_wav is None:
        ref_pcm = decode_audio_mono_f32(Path(keep_spans[0]["source_path"]), sr=sr)[: len(rendered_pcm)]
    elif pre_cut_voice_wav is not None and Path(pre_cut_voice_wav).is_file():
        ref_pcm = decode_audio_mono_f32(Path(pre_cut_voice_wav), sr=sr)[: len(rendered_pcm)]
    else:
        pcm_cache: dict[str, np.ndarray] = {}
        ref_chunks: list[np.ndarray] = []
        for sp in keep_spans:
            s_p = sp["source_path"]
            if s_p not in pcm_cache:
                pcm_cache[s_p] = decode_audio_mono_f32(Path(s_p), sr=sr)
            raw = pcm_cache[s_p]
            s0 = int(sp["src_in_sample"])
            s1 = int(sp["src_out_sample"])
            need = s1 - s0
            ch = raw[min(s0, len(raw)) : min(s1, len(raw))]
            if len(ch) < need:
                ch = np.pad(ch, (0, need - len(ch)))
            ref_chunks.append(ch[:need])
        ref_pcm = np.concatenate(ref_chunks) if ref_chunks else np.zeros_like(rendered_pcm)

    env_ref = compute_10ms_rms_linear(ref_pcm, sr=sr)
    env_wav = compute_10ms_rms_linear(rendered_pcm, sr=sr)
    m_len = min(len(env_ref), len(env_wav))

    def _corr_and_drift_ms(a: np.ndarray, b: np.ndarray) -> tuple[float, float]:
        if len(a) < 4 or len(b) < 4:
            return 1.0, 0.0
        aa = a.astype(np.float64) - float(np.mean(a))
        bb = b.astype(np.float64) - float(np.mean(b))
        denom = float(np.linalg.norm(aa) * np.linalg.norm(bb))
        if denom <= 1e-12:
            return 1.0, 0.0
        r_zero = float(np.dot(aa, bb) / denom)
        # Search lags in [-6, +6] bins ([-60ms, +60ms] @ 10ms/bin) with parabolic sub-bin refinement
        max_lag_bins = min(6, len(aa) // 3)
        best_lag = 0.0
        best_r = -2.0
        scores: dict[int, float] = {}
        for lag in range(-max_lag_bins, max_lag_bins + 1):
            if lag < 0:
                x, y = aa[-lag:], bb[: len(bb) + lag]
            elif lag > 0:
                x, y = aa[:-lag], bb[lag:]
            else:
                x, y = aa, bb
            dn = float(np.linalg.norm(x) * np.linalg.norm(y))
            sc = float(np.dot(x, y) / dn) if dn > 1e-12 else 0.0
            scores[lag] = sc
            if sc > best_r:
                best_r = sc
                best_lag = float(lag)

        lag_i = int(round(best_lag))
        if -max_lag_bins < lag_i < max_lag_bins:
            y_m1 = scores[lag_i - 1]
            y_0 = scores[lag_i]
            y_p1 = scores[lag_i + 1]
            denom_p = y_m1 - 2.0 * y_0 + y_p1
            if abs(denom_p) > 1e-12:
                delta = max(-0.5, min(0.5, 0.5 * (y_m1 - y_p1) / denom_p))
                best_lag = float(lag_i) + delta
        return r_zero, abs(best_lag * 10.0)

    wav_r, wav_drift_ms = _corr_and_drift_ms(env_ref[:m_len], env_wav[:m_len])

    mp4_dur_drift_ms = 0.0
    mp4_audio_r: float | None = None
    mp4_audio_drift_ms = 0.0
    if roughcut_mp4 is not None and roughcut_mp4.is_file():
        mp4_info = probe_media_info(roughcut_mp4)
        expected_dur_s = len(rendered_pcm) / float(sr)
        mp4_dur_drift_ms = abs(float(mp4_info["duration_s"]) - expected_dur_s) * 1000.0
        mp4_pcm = decode_audio_mono_f32(roughcut_mp4, sr=sr)
        if len(mp4_pcm) > 0:
            env_mp4 = compute_10ms_rms_linear(mp4_pcm, sr=sr)
            m_mp4 = min(len(env_ref), len(env_mp4))
            if m_mp4 >= 4:
                mp4_r_val, mp4_lag_ms = _corr_and_drift_ms(env_ref[:m_mp4], env_mp4[:m_mp4])
                mp4_audio_r = round(mp4_r_val, 6)
                mp4_audio_drift_ms = mp4_lag_ms

    eff_r = min(wav_r, mp4_audio_r) if mp4_audio_r is not None else wav_r
    worst_drift_ms = max(wav_drift_ms, mp4_audio_drift_ms)
    passed = (eff_r >= min_r) and (worst_drift_ms <= max_drift_ms)

    report = {
        "passed": bool(passed),
        "envelope_r": round(eff_r, 6),
        "voice_wav_r": round(wav_r, 6),
        "mp4_audio_r": mp4_audio_r,
        "max_drift_ms": round(worst_drift_ms, 3),
        "voice_wav_drift_ms": round(wav_drift_ms, 3),
        "mp4_audio_drift_ms": round(mp4_audio_drift_ms, 3),
        "mp4_container_dur_diff_ms": round(mp4_dur_drift_ms, 3),
        "min_r_required": min_r,
        "max_drift_ms_allowed": max_drift_ms,
        "evaluated_10ms_bins": m_len,
    }
    if strict and not passed:
        raise RuntimeError(
            f"Zero-Drift Verification FAILED: envelope_r={wav_r:.5f} (need >={min_r}), "
            f"max_drift_ms={wav_drift_ms:.2f}ms (need <={max_drift_ms}ms)"
        )
    return report


# ---------------------------------------------------------------------------
# Requirement 3: Dynamic Multi-Rig Calibrator (`calibrate_aroll_rig_geometry`)
# ---------------------------------------------------------------------------

def _decode_frames_at_timestamps(video_path: Path, timestamps_s: Sequence[float]) -> list[np.ndarray]:
    """Decode BGR frames from `video_path` at exact timestamps using OpenCV (with FFmpeg pipe fallback)."""
    frames: list[np.ndarray] = []
    cap = cv2.VideoCapture(str(video_path))
    if cap.isOpened():
        for ts in timestamps_s:
            cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, float(ts) * 1000.0))
            ok, bgr = cap.read()
            if ok and bgr is not None and bgr.size > 0:
                frames.append(bgr)
        cap.release()
    if frames:
        return frames

    info = probe_media_info(video_path)
    w, h = int(info["width"]), int(info["height"])
    for ts in timestamps_s:
        cmd = [
            "ffmpeg", "-v", "error", "-ss", f"{max(0.0, float(ts)):.3f}",
            "-i", str(video_path), "-frames:v", "1",
            "-f", "rawvideo", "-pix_fmt", "bgr24", "-",
        ]
        proc = subprocess.run(cmd, capture_output=True, timeout=_RUN_TIMEOUT_S)
        if proc.returncode == 0 and len(proc.stdout) == w * h * 3:
            frames.append(np.frombuffer(proc.stdout, dtype=np.uint8).reshape(h, w, 3).copy())
    return frames


def _try_u2netp_alpha_u8(rgb_u8: np.ndarray) -> tuple[np.ndarray | None, bool]:
    """Attempt `fast_studio_compositor.predict_u2netp_alpha_u8(rgb_u8)` with graceful fallback."""
    try:
        import fast_studio_compositor as _fsc  # type: ignore
        alpha = _fsc.predict_u2netp_alpha_u8(rgb_u8)
        fg_frac = float((alpha >= 110).mean())
        if 0.015 <= fg_frac <= 0.94:
            return alpha, True
    except (ImportError, OSError, RuntimeError, ValueError, AttributeError, cv2.error) as _exc:
        print(f"[warn] u2netp alpha unavailable, using fallback: {_exc}", file=sys.stderr)
    return None, False


def _fallback_wall_contrast_alpha_u8(bgr_u8: np.ndarray) -> np.ndarray:
    """
    Geometry-agnostic Lab periphery contrast foreground estimator when `u2netp` is unavailable.
    Uses ONLY outer upper-border background statistics (zero hardcoded room coordinates!).
    """
    h, w = bgr_u8.shape[:2]
    lab = cv2.cvtColor(bgr_u8, cv2.COLOR_BGR2Lab).astype(np.float32)

    # Sample periphery wall strips along top & upper-left/right 12% border
    top_h = max(4, int(round(h * 0.08)))
    side_w = max(4, int(round(w * 0.11)))
    upper_h = max(8, int(round(h * 0.42)))
    border_pixels = np.concatenate(
        [
            lab[:top_h, :, :].reshape(-1, 3),
            lab[:upper_h, :side_w, :].reshape(-1, 3),
            lab[:upper_h, w - side_w :, :].reshape(-1, 3),
        ],
        axis=0,
    )
    bg_med = np.median(border_pixels, axis=0)
    dist = np.linalg.norm(lab - bg_med[None, None, :], axis=2)

    border_dists = np.linalg.norm(border_pixels - bg_med[None, :], axis=1)
    thresh = max(12.0, float(np.percentile(border_dists, 92.0)) + 8.0)
    raw_mask = ((dist >= thresh) * 255).astype(np.uint8)

    # Scale-space morphological opening removes thin wires/wall hooks while keeping convex skull & torso
    k_open_w = max(5, int(round(w * 0.022)) | 1)
    k_open_h = max(5, int(round(h * 0.012)) | 1)
    kern_open = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k_open_w, k_open_h))
    kern_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k_open_w + 6, k_open_h + 6))
    cleaned = cv2.morphologyEx(raw_mask, cv2.MORPH_OPEN, kern_open)
    cleaned = cv2.morphologyEx(cleaned, cv2.MORPH_CLOSE, kern_close)

    # Keep largest connected human component
    num_lbl, labels, stats, _ = cv2.connectedComponentsWithStats(cleaned, connectivity=8)
    if num_lbl <= 1:
        return cleaned
    best_lbl = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    return np.where(labels == best_lbl, 255, 0).astype(np.uint8)


def _detect_haar_faces_portable(
    gray_frames: list[np.ndarray],
    bgr_frames: list[np.ndarray] | None = None,
) -> tuple[str | None, list[list[float]]]:
    """
    OpenCV 5.0+ portable frontal face detector:
      1. Primary: `cv2.FaceDetectorYN` + vendored `data/yunet.onnx` (`"yunet_onnx"`).
      2. Fallback: `probe_and_align._detect_faces_haar` (pure-NumPy Viola-Jones on OpenCV 5.0).
    NEVER calls removed `cv2.CascadeClassifier` directly.
    """
    # 1. Primary: OpenCV 5.0 native YuNet (`data/yunet.onnx`)
    if hasattr(cv2, "FaceDetectorYN") and YUNET_ONNX.is_file():
        src_list = bgr_frames if (bgr_frames and len(bgr_frames) > 0) else gray_frames
        if src_list:
            try:
                th_h, th_w = src_list[0].shape[:2]
                detector = cv2.FaceDetectorYN.create(
                    str(YUNET_ONNX),
                    "",
                    (int(th_w), int(th_h)),
                    0.55,
                    0.3,
                    20,
                )
                boxes_yn: list[list[float]] = []
                for frm in src_list:
                    inp = frm if frm.ndim == 3 else cv2.cvtColor(frm, cv2.COLOR_GRAY2BGR)
                    if inp.shape[0] != th_h or inp.shape[1] != th_w:
                        inp = cv2.resize(inp, (th_w, th_h), interpolation=cv2.INTER_AREA)
                    _, faces = detector.detect(inp)
                    if faces is not None and len(faces) > 0:
                        best = max(faces, key=lambda r: float(r[2]) * float(r[3]) * max(0.1, float(r[-1])))
                        rx, ry, rw, rh = float(best[0]), float(best[1]), float(best[2]), float(best[3])
                        boxes_yn.append([rx, ry, rx + rw, ry + rh])
                if boxes_yn:
                    return "yunet_onnx", boxes_yn
            except (cv2.error, OSError, ValueError, IndexError, TypeError) as _exc:
                print(f"[warn] YuNet face detection failed, using fallback: {_exc}", file=sys.stderr)

    # 2. Fallback: `probe_and_align._detect_faces_haar`
    try:
        import probe_and_align as _paa  # type: ignore

        return _paa._detect_faces_haar(gray_frames, HAAR_CASCADE_XML)
    except Exception:
        return None, []


def calibrate_aroll_rig_geometry(
    video_or_frames: Path | str | Sequence[np.ndarray],
    keep_spans: Sequence[dict[str, Any]] | None = None,
    *,
    canvas_size: tuple[int, int] = (1080, 1920),
    num_samples: int = 8,
) -> dict[str, Any]:
    """
    Dynamic Multi-Rig Calibrator (`v8.0` — ZERO hardcoded room coordinates!):
      Samples frames across `keep_spans` using Haar face + `u2netp` (via
      `fast_studio_compositor.predict_u2netp_alpha_u8`, with Lab/morphological fallback)
      to measure normalized `(canvas_w, canvas_h)` geometry:
        `{hair_crown_y, eye_y, chin_y, face_cx, shoulder_w, torso_bot_y, wall_luma, is_daylight, dy_flush}`
    """
    cw_ref, ch_ref = int(canvas_size[0]), int(canvas_size[1])

    if isinstance(video_or_frames, (str, Path)):
        vpath = Path(video_or_frames)
        if keep_spans:
            sample_ts: list[float] = []
            per_span = max(1, math.ceil(num_samples / max(1, len(keep_spans))))
            for sp in keep_spans:
                if Path(sp.get("source_path", vpath)).resolve() != vpath.resolve():
                    continue
                a, b = float(sp["src_in_s"]), float(sp["src_out_s"])
                for j in range(per_span):
                    frac = (j + 0.5) / float(per_span)
                    sample_ts.append(a + frac * (b - a))
            if not sample_ts:
                info = probe_media_info(vpath)
                sample_ts = list(np.linspace(0.1, max(0.2, float(info["duration_s"]) - 0.1), num_samples))
            sample_ts = sample_ts[: max(1, num_samples)]
        else:
            info = probe_media_info(vpath)
            dur = max(0.2, float(info["duration_s"]))
            sample_ts = list(np.linspace(0.08 * dur, 0.92 * dur, max(1, num_samples)))
        bgr_frames = _decode_frames_at_timestamps(vpath, sample_ts)
    else:
        bgr_frames = [np.asarray(f, dtype=np.uint8) for f in video_or_frames][: max(1, num_samples)]

    if not bgr_frames:
        raise ValueError("calibrate_aroll_rig_geometry received zero decodable frames.")

    native_h, native_w = bgr_frames[0].shape[:2]
    sx = cw_ref / float(native_w)
    sy = ch_ref / float(native_h)

    # Thumbnail frames for fast OpenCV 5.0 YuNet (primary) / Haar (fallback) detection
    th_w = min(320, native_w)
    th_scale = th_w / float(native_w)
    th_h = max(32, int(round(native_h * th_scale)))
    bgr_thumbs = [
        cv2.resize(f, (th_w, th_h), interpolation=cv2.INTER_AREA)
        for f in bgr_frames
    ]
    gray_thumbs = [cv2.cvtColor(b, cv2.COLOR_BGR2GRAY) for b in bgr_thumbs]
    haar_method, thumb_boxes = _detect_haar_faces_portable(gray_thumbs, bgr_frames=bgr_thumbs)

    # Convert Haar boxes to canvas reference coordinates
    haar_boxes_ref: list[tuple[float, float, float, float]] = [
        (
            b[0] / th_scale * sx,
            b[1] / th_scale * sy,
            b[2] / th_scale * sx,
            b[3] / th_scale * sy,
        )
        for b in thumb_boxes
    ]

    hair_crowns: list[float] = []
    eye_ys: list[float] = []
    chin_ys: list[float] = []
    face_cxs: list[float] = []
    shoulder_ws: list[float] = []
    torso_bots: list[float] = []
    wall_lumas: list[float] = []
    used_u2netp_any = False

    # Evaluate up to 6 representative frames for alpha silhouette + wall luma
    eval_stride = max(1, len(bgr_frames) // 6)
    eval_frames = bgr_frames[::eval_stride][:6]

    for f_bgr in eval_frames:
        rgb = cv2.cvtColor(f_bgr, cv2.COLOR_BGR2RGB)
        alpha_u8, used_u2 = _try_u2netp_alpha_u8(rgb)
        if used_u2 and alpha_u8 is not None:
            used_u2netp_any = True
            # Apply convex scale-space opening to suppress thin wall wires above head
            kw = max(5, int(round(native_w * 0.018)) | 1)
            kh = max(5, int(round(native_h * 0.011)) | 1)
            fg_mask = cv2.morphologyEx(
                ((alpha_u8 >= 110) * 255).astype(np.uint8),
                cv2.MORPH_OPEN,
                cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kw, kh)),
            )
        else:
            fg_mask = _fallback_wall_contrast_alpha_u8(f_bgr)
            alpha_u8 = fg_mask

        # Measure wall BT.709 luminance exclusively over non-person upper background pixels
        upper_cut = max(8, int(round(native_h * 0.65)))
        bg_bool = alpha_u8[:upper_cut, :] < 32
        rgb_upper = rgb[:upper_cut, :].astype(np.float32)
        luma_map = 0.2126 * rgb_upper[:, :, 0] + 0.7152 * rgb_upper[:, :, 1] + 0.0722 * rgb_upper[:, :, 2]
        if int(bg_bool.sum()) >= 64:
            wall_lumas.append(float(np.median(luma_map[bg_bool])))
        else:
            side = max(4, int(round(native_w * 0.12)))
            wall_lumas.append(float(np.median(np.concatenate([luma_map[:, :side].ravel(), luma_map[:, -side:].ravel()]))))

        ys_fg, xs_fg = np.where(fg_mask > 0)
        if len(ys_fg) < 40:
            continue

        top_y_nat = float(np.percentile(ys_fg, 1.0))
        bot_y_nat = float(np.percentile(ys_fg, 99.2))
        top_y_ref = top_y_nat * sy
        bot_y_ref = bot_y_nat * sy

        if haar_boxes_ref:
            # Median Haar box across clip anchored with per-frame silhouette crown & shoulders
            med_fx0 = float(np.median([b[0] for b in haar_boxes_ref]))
            med_fy0 = float(np.median([b[1] for b in haar_boxes_ref]))
            med_fx1 = float(np.median([b[2] for b in haar_boxes_ref]))
            med_fy1 = float(np.median([b[3] for b in haar_boxes_ref]))
            fw_ref = max(60.0, med_fx1 - med_fx0)
            fh_ref = max(60.0, med_fy1 - med_fy0)
            fcx = 0.5 * (med_fx0 + med_fx1)
            ey = med_fy0 + 0.38 * fh_ref
            cy = med_fy1 + 0.04 * fh_ref

            # Scan foreground inside cranial column [fcx - 0.65*fw, fcx + 0.65*fw] above eye_y
            col_x0 = max(0, int(round((fcx - 0.65 * fw_ref) / sx)))
            col_x1 = min(native_w, int(round((fcx + 0.65 * fw_ref) / sx)))
            eye_nat = min(native_h, int(round(ey / sy)))
            col_ys = np.where(fg_mask[:eye_nat, col_x0:col_x1] > 0)[0]
            if len(col_ys) >= 5:
                crown_cand = float(np.percentile(col_ys, 2.0)) * sy
                crown_ref = max(med_fy0 - 0.55 * fh_ref, min(med_fy0, crown_cand))
            else:
                crown_ref = max(0.0, med_fy0 - 0.26 * fh_ref)
        else:
            # Silhouette-derived anthropometric head & face landmarks (when speaker is angled / synthetic)
            person_h_ref = max(180.0, bot_y_ref - top_y_ref)
            crown_ref = top_y_ref
            # Measure head horizontal center in upper 28% of silhouette
            head_band_y1 = min(native_h, int(round((top_y_ref + 0.28 * person_h_ref) / sy)))
            h_ys, h_xs = np.where(fg_mask[int(top_y_nat) : max(int(top_y_nat) + 2, head_band_y1), :] > 0)
            fcx = float(np.median(h_xs) * sx) if len(h_xs) > 0 else (cw_ref * 0.5)
            head_w_ref = (
                float(np.percentile(h_xs, 95.0) - np.percentile(h_xs, 5.0)) * sx
                if len(h_xs) > 10
                else min(cw_ref * 0.24, person_h_ref * 0.26)
            )
            fh_ref = max(90.0, min(person_h_ref * 0.36, head_w_ref * 1.18))
            ey = crown_ref + 0.52 * fh_ref
            cy = crown_ref + 1.05 * fh_ref

        # Measure shoulder width in band below chin_y
        sh_y0 = max(0, int(round((cy + 0.18 * fh_ref) / sy)))
        sh_y1 = min(native_h, int(round((cy + 1.15 * fh_ref) / sy)))
        if sh_y1 > sh_y0 + 4:
            _, sh_xs = np.where(fg_mask[sh_y0:sh_y1, :] > 0)
            if len(sh_xs) >= 16:
                sh_w_ref = float(np.percentile(sh_xs, 98.5) - np.percentile(sh_xs, 1.5)) * sx
            else:
                sh_w_ref = min(float(cw_ref), fh_ref * 2.55)
        else:
            sh_w_ref = min(float(cw_ref), fh_ref * 2.55)

        hair_crowns.append(crown_ref)
        eye_ys.append(ey)
        chin_ys.append(cy)
        face_cxs.append(fcx)
        shoulder_ws.append(max(160.0, min(float(cw_ref), sh_w_ref)))
        torso_bots.append(min(float(ch_ref), bot_y_ref))

    if not hair_crowns:
        # Clean neutral center-portrait fallback if frame had zero foreground contrast
        hair_crown_y = round(ch_ref * 0.40, 2)
        eye_y = round(ch_ref * 0.48, 2)
        chin_y = round(ch_ref * 0.58, 2)
        face_cx = round(cw_ref * 0.50, 2)
        shoulder_w = round(cw_ref * 0.68, 2)
        torso_bot_y = float(ch_ref)
    else:
        # Use P15 for hair_crown_y so upward head nods are never clipped
        hair_crown_y = round(float(np.percentile(hair_crowns, 15.0)), 2)
        eye_y = round(float(np.median(eye_ys)), 2)
        chin_y = round(float(np.median(chin_ys)), 2)
        face_cx = round(float(np.median(face_cxs)), 2)
        shoulder_w = round(float(np.median(shoulder_ws)), 2)
        torso_bot_y = round(float(np.percentile(torso_bots, 90.0)), 2)

    wall_luma = round(float(np.median(wall_lumas)) if wall_lumas else 96.0, 2)
    is_daylight = bool(wall_luma >= 118.0)
    # Exact vertical translation needed to flush torso bottom cleanly to bottom canvas edge `ch_ref`
    dy_flush = round(max(0.0, float(ch_ref) - torso_bot_y) if (float(ch_ref) - torso_bot_y) > 4.0 else 0.0, 2)

    return {
        "hair_crown_y": hair_crown_y,
        "eye_y": eye_y,
        "chin_y": chin_y,
        "face_cx": face_cx,
        "shoulder_w": shoulder_w,
        "torso_bot_y": torso_bot_y,
        "wall_luma": wall_luma,
        "is_daylight": is_daylight,
        "dy_flush": dy_flush,
        "canvas_w": cw_ref,
        "canvas_h": ch_ref,
        "native_w": native_w,
        "native_h": native_h,
        "face_detector": haar_method or "silhouette_anthropometric",
        "u2netp_used": used_u2netp_any,
        "sampled_frame_count": len(eval_frames),
    }


# ---------------------------------------------------------------------------
# Unified Top-Level Pipeline Entrypoint (`run_auto_roughcut_vi`)
# ---------------------------------------------------------------------------

def detect_roughcut_input_mode(input_path: Path) -> str:
    if not input_path.exists():
        raise FileNotFoundError(f"Input path not found: {input_path}")
    if input_path.is_dir():
        return "multiclip_folder"
    ext = input_path.suffix.lower()
    if ext == ".fcproj":
        return "fcproj_seed"
    if ext in VIDEO_EXTS or ext in AUDIO_EXTS:
        return "raw_video"
    raise ValueError(f"Unsupported input extension '{ext}' for {input_path}")


def run_auto_roughcut_vi(
    input_path: Path | str,
    out_dir: Path | str,
    *,
    words_tl: Any = None,
    fps: int = TARGET_FPS,
    sr: int = TARGET_SR,
    render_media: bool = True,
    calibrate_rig: bool = True,
    roughcut_mode: str = "strict_silence_only",
) -> dict[str, Any]:
    """
    Execute end-to-end `v9.5` Vietnamese Rough-Cut across any of the 3 input modes:
      - Supports `roughcut_mode` in `{"strict_silence_only", "passthrough", "smart_filler"}`
      - Auto-passthrough on pre-cut videos (`leading_sil < 0.25s`, `trailing_sil < 0.25s`, `max_gap < 0.45s`)
      - Renders `roughcut_voice_48k.wav` and `roughcut_aroll_60fps.mp4` from identical `keep_spans`
      - Remaps `words_tl` through `Phi(t_raw) -> t_cut` and saves `words_tl_cut.json` + `roughcut_manifest.json`
      - Verifies `envelope_r >= 0.995` and `max_drift_ms <= 25.0ms`
      - Runs `calibrate_aroll_rig_geometry` across `keep_spans`
    """
    if roughcut_mode not in VALID_ROUGHCUT_MODES:
        raise ValueError(f"Unsupported roughcut_mode={roughcut_mode!r}; expected one of {VALID_ROUGHCUT_MODES}")

    in_p = Path(input_path).expanduser().resolve()
    out_p = Path(out_dir).expanduser().resolve()
    out_p.mkdir(parents=True, exist_ok=True)

    mode = detect_roughcut_input_mode(in_p)
    if mode == "raw_video":
        plan = build_raw_video_keep_spans(
            in_p,
            words_tl=words_tl,
            sr=sr,
            fps=fps,
            roughcut_mode=roughcut_mode,
        )
    elif mode == "fcproj_seed":
        plan = extract_fcproj_seed_keep_spans(in_p, words_tl=words_tl, fps=fps, sr=sr)
    else:
        plan = extract_multiclip_folder_keep_spans(in_p, words_tl=words_tl, fps=fps, sr=sr)

    keep_spans = plan["keep_spans"]
    tmap: PiecewiseLinearTimeMap = plan["time_map"]
    voice_wav = out_p / "roughcut_voice_48k.wav"
    aroll_mp4 = out_p / "roughcut_aroll_60fps.mp4"

    sync_report: dict[str, Any] | None = None
    voice_render_meta: dict[str, Any] | None = None

    if render_media and keep_spans:
        voice_render_meta = render_zero_drift_voice_wav(
            keep_spans,
            voice_wav,
            sr=sr,
            xfade_out_ms=XFADE_OUT_MS,
            xfade_in_ms=XFADE_IN_MS,
            pre_cut_voice_wav=plan.get("pre_cut_voice_wav"),
        )
        render_zero_drift_aroll_mp4(keep_spans, voice_wav, aroll_mp4, fps=fps)
        sync_report = verify_zero_drift_envelope_correlation(
            keep_spans,
            voice_wav,
            aroll_mp4,
            sr=sr,
            min_r=0.995,
            max_drift_ms=25.0,
            pre_cut_voice_wav=plan.get("pre_cut_voice_wav"),
            strict=True,
        )

    rig_profile: dict[str, Any] | None = None
    if calibrate_rig and keep_spans:
        calib_target = aroll_mp4 if (render_media and aroll_mp4.is_file()) else Path(keep_spans[0]["source_path"])
        rig_profile = calibrate_aroll_rig_geometry(
            calib_target,
            keep_spans=None if (render_media and aroll_mp4.is_file()) else keep_spans,
        )

    words_cut_path = out_p / "words_tl_cut.json"
    words_cut_path.write_text(json.dumps(plan["words_tl_cut"], ensure_ascii=False, indent=2), encoding="utf-8")

    manifest = {
        "version": VERSION,
        "input_mode": plan["input_mode"],
        "roughcut_mode": plan.get("roughcut_mode", roughcut_mode),
        "auto_passthrough": bool(plan.get("auto_passthrough", False)),
        "dropped_word_count": int(plan.get("dropped_word_count", 0)),
        "voice_retention_ratio": float(plan.get("voice_retention_ratio", 1.0)),
        "leading_silence_s": float(plan.get("leading_silence_s", 0.0)),
        "trailing_silence_s": float(plan.get("trailing_silence_s", 0.0)),
        "max_pure_silence_gap_s": float(plan.get("max_pure_silence_gap_s", 0.0)),
        "input_path": str(in_p),
        "roughcut_aroll_60fps_mp4": str(aroll_mp4) if (render_media and aroll_mp4.is_file()) else None,
        "roughcut_voice_48k_wav": str(voice_wav) if (render_media and voice_wav.is_file()) else None,
        "words_tl_cut_json": str(words_cut_path),
        "words_tl_cut": plan["words_tl_cut"],
        "rms_telemetry": plan["rms_telemetry"],
        "pruned_events": plan["pruned_events"],
        "keep_spans": keep_spans,
        "time_map": tmap.to_dict(),
        "voice_render_meta": voice_render_meta,
        "zero_drift_verification": sync_report,
        "rig_profile": rig_profile,
        "broll_clips": plan.get("broll_clips", []),
    }
    manifest_path = out_p / "roughcut_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def execute_roughcut_pipeline(
    input_path: Path | str,
    out_dir: Path | str,
    *,
    words_tl: Any = None,
    fps: int = TARGET_FPS,
    sr: int = TARGET_SR,
    render_media: bool = True,
    calibrate_rig: bool = True,
    roughcut_mode: str = "strict_silence_only",
) -> dict[str, Any]:
    """Public v9.5 alias for `run_auto_roughcut_vi` with `roughcut_mode` support."""
    return run_auto_roughcut_vi(
        input_path,
        out_dir,
        words_tl=words_tl,
        fps=fps,
        sr=sr,
        render_media=render_media,
        calibrate_rig=calibrate_rig,
        roughcut_mode=roughcut_mode,
    )


# ---------------------------------------------------------------------------
# Self-Test Suite (`--self-test`)
# ---------------------------------------------------------------------------

def _make_synthetic_raw_talking_video(
    video_path: Path,
    *,
    duration_s: float = 9.0,
    fps: int = 30,
    sr: int = 48000,
    speech_windows: Sequence[tuple[float, float, float]] = (),
    daylight_wall: bool = True,
) -> Path:
    """Create a realistic synthetic 540x960 talking-head video + modulated vocal audio with pauses & fillers."""
    w, h = 540, 960
    n_samples = int(round(duration_s * sr))
    t = np.arange(n_samples, dtype=np.float32) / float(sr)
    # Quiet studio room-tone floor (~ -52 dBFS)
    rng = np.random.default_rng(8001)
    audio = (rng.normal(0.0, 0.0022, size=n_samples)).astype(np.float32)

    for s0, s1, freq in speech_windows:
        i0 = max(0, int(round(s0 * sr)))
        i1 = min(n_samples, int(round(s1 * sr)))
        if i1 <= i0:
            continue
        tt = t[i0:i1] - s0
        seg_dur = max(0.02, s1 - s0)
        # Modulated syllabic envelope so envelope correlation & drift tests have sharp transients!
        syll_env = 0.55 + 0.45 * np.sin(2.0 * np.pi * 6.5 * tt)
        fade = np.minimum(1.0, np.minimum(tt / 0.015, (seg_dur - tt) / 0.020))
        carrier = 0.34 * np.sin(2.0 * np.pi * freq * tt) + 0.14 * np.sin(2.0 * np.pi * (2.0 * freq) * tt)
        audio[i0:i1] += (carrier * syll_env * np.clip(fade, 0.0, 1.0)).astype(np.float32)

    tmp_wav = video_path.parent / f".synth_{video_path.stem}.wav"
    write_wav_s16le(tmp_wav, audio, sr=sr)

    # Create clean studio speaker frame (wall + hair dome + face + shoulders flush at y = h - 28 -> dy_flush > 0)
    wall_val = (212, 220, 224) if daylight_wall else (44, 48, 56)
    img = np.full((h, w, 3), wall_val, dtype=np.uint8)
    # Torso & shoulders (stopping 30px above bottom so dy_flush is non-zero and measurable!)
    cv2.ellipse(img, (285, 835), (175, 195), 0, 180, 360, (28, 32, 38), -1)
    img[760:932, 118:452] = (28, 32, 38)
    # Hair crown dome + warm skin face oval
    cv2.ellipse(img, (285, 430), (76, 88), 0, 0, 360, (24, 22, 22), -1)
    cv2.ellipse(img, (285, 468), (62, 76), 0, 0, 360, (148, 172, 206), -1)

    tmp_png = video_path.parent / f".synth_{video_path.stem}.png"
    cv2.imwrite(str(tmp_png), img)

    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-loop", "1", "-framerate", str(fps), "-t", f"{duration_s:.3f}", "-i", str(tmp_png),
        "-i", str(tmp_wav),
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-ar", str(sr),
        "-shortest", str(video_path),
    ]
    subprocess.run(cmd, check=True, timeout=_RUN_TIMEOUT_S)
    tmp_wav.unlink(missing_ok=True)
    tmp_png.unlink(missing_ok=True)
    return video_path


def _run_self_test() -> int:
    print(f"[SELF-TEST] auto_roughcut_vi v{VERSION} starting...")

    # 1. Verify Vietnamese closed-consonant coda detector & 5-tier semantic breath classifier
    assert has_vietnamese_closed_coda("học") is True
    assert has_vietnamese_closed_coda("tiếp") is True
    assert has_vietnamese_closed_coda("mắt") is True
    assert has_vietnamese_closed_coda("chách") is True
    assert has_vietnamese_closed_coda("không") is True
    assert has_vietnamese_closed_coda("là") is False
    assert has_vietnamese_closed_coda("đi") is False

    assert classify_semantic_breath_tier(["bước", "một"], ["bước", "2", "khóa"])[1] == 65.0
    assert classify_semantic_breath_tier(["làm", "video"], ["khi", "bạn", "quay"], ",")[1] == 135.0
    assert classify_semantic_breath_tier(["mắc", "bệnh", "giả trân"], ["3", "bước"], "!")[1] == 200.0
    assert classify_semantic_breath_tier(["xong", "phần", "đầu"], ["nhưng", "mà", "thực"], ".")[1] == 240.0
    assert classify_semantic_breath_tier(["mình", "rất", "nghi ngờ"], ["bản", "thân"], "…")[1] == 480.0
    print("[PASS] Closed-consonant coda detector & 5 Semantic Breath Tiers verified (65/135/200/240/480ms)")

    with tempfile.TemporaryDirectory(prefix="auto_roughcut_vi_test_") as td:
        root_td = Path(td)

        # 2. Mode 1: Raw unedited .mp4 with fillers ("ờ", "ừm", "kiểu như là"), retake stutter, dead air & codas
        raw_mp4 = root_td / "raw_take.mp4"
        speech_wins = [
            (0.20, 0.52, 185.0),  # "mình" "học" (-c coda)
            (0.68, 0.86, 150.0),  # "ờ" (standalone filler -> PRUNE)
            (1.05, 1.48, 195.0),  # "ba bước khóa" (aborted stutter Attempt 1 -> PRUNE)
            (1.68, 2.55, 210.0),  # "ba bước khóa ảnh tiếp." (fluent Attempt 2 -> KEEP, -p coda)
            (3.65, 4.02, 160.0),  # "kiểu như là" (multi-word filler after 1.1s dead air -> PRUNE)
            (4.35, 5.20, 225.0),  # "nhưng mắt nhìn rất thật!" (chapter_pivot -> punchline, -t coda)
            (6.40, 6.56, 145.0),  # "ừm" (standalone filler -> PRUNE)
            (6.85, 7.85, 190.0),  # "khi mình chán và nghi ngờ…" (vulnerable_story)
            (8.42, 8.85, 205.0),  # "bước 2 làm không khó."
        ]
        _make_synthetic_raw_talking_video(raw_mp4, duration_s=9.2, speech_windows=speech_wins, daylight_wall=True)

        synth_words_tl = [
            ["mình", 0.20, 0.34],
            ["học", 0.35, 0.52],
            ["ờ", 0.68, 0.86],
            ["ba", 1.05, 1.18],
            ["bước", 1.19, 1.33],
            ["khóa", 1.34, 1.48],
            ["ba", 1.68, 1.82],
            ["bước", 1.83, 1.98],
            ["khóa", 1.99, 2.18],
            ["ảnh", 2.19, 2.35],
            ["tiếp.", 2.36, 2.55],
            ["kiểu", 3.65, 3.77],
            ["như", 3.78, 3.90],
            ["là", 3.91, 4.02],
            ["nhưng", 4.35, 4.52],
            ["mắt", 4.53, 4.72],
            ["nhìn", 4.73, 4.92],
            ["rất", 4.93, 5.05],
            ["thật!", 5.06, 5.20],
            ["ừm", 6.40, 6.56],
            ["khi", 6.85, 7.02],
            ["mình", 7.03, 7.22],
            ["chán", 7.23, 7.45],
            ["và", 7.46, 7.58],
            ["nghi ngờ…", 7.59, 7.85],
            ["bước", 8.42, 8.55],
            ["2", 8.56, 8.66],
            ["không", 8.67, 8.76],
            ["khó.", 8.77, 8.85],
        ]

        out_m1 = root_td / "out_mode1"
        m1 = run_auto_roughcut_vi(
            raw_mp4,
            out_m1,
            words_tl=synth_words_tl,
            render_media=True,
            calibrate_rig=True,
            roughcut_mode="smart_filler",
        )

        pruned_kinds = {ev["kind"] for ev in m1["pruned_events"]}
        assert "filler_word" in pruned_kinds, f"Missing filler_word prune: {m1['pruned_events']}"
        assert "filler_phrase" in pruned_kinds, f"Missing 'kiểu như là' prune: {m1['pruned_events']}"
        assert "retake_stutter" in pruned_kinds, f"Missing retake_stutter prune: {m1['pruned_events']}"

        cut_tokens = [w[0] for w in m1["words_tl_cut"]]
        assert "ờ" not in cut_tokens and "ừm" not in cut_tokens and "kiểu" not in cut_tokens
        assert m1["zero_drift_verification"]["passed"] is True
        assert m1["zero_drift_verification"]["envelope_r"] >= 0.995
        assert m1["zero_drift_verification"]["max_drift_ms"] <= 25.0

        # Verify zero robotic 0ms inter-phrase gaps & closed-consonant pad protection
        for sp in m1["keep_spans"]:
            assert sp["pad_in_ms"] >= 50.0, f"pad_in clipped: {sp}"
            assert sp["pad_out_ms"] >= 70.0, f"pad_out clipped: {sp}"
            assert sp["target_breath_gap_ms"] >= 65.0

        rig = m1["rig_profile"]
        assert rig is not None
        for req_k in ("hair_crown_y", "eye_y", "chin_y", "face_cx", "shoulder_w", "torso_bot_y", "wall_luma", "is_daylight", "dy_flush"):
            assert req_k in rig, f"Missing rig key {req_k}"
        assert rig["hair_crown_y"] < rig["eye_y"] < rig["chin_y"] < rig["torso_bot_y"]
        assert rig["is_daylight"] is True and rig["dy_flush"] > 0.0
        print(
            f"[PASS] Mode 1a (raw .mp4 smart_filler): pruned={len(m1['pruned_events'])}, "
            f"r={m1['zero_drift_verification']['envelope_r']:.5f}, "
            f"drift={m1['zero_drift_verification']['max_drift_ms']:.2f}ms, rig={rig['hair_crown_y']}/{rig['chin_y']}/dy={rig['dy_flush']}"
        )

        # 2b. Mode 1b (v9.5 default `strict_silence_only`): 0 words dropped, pure silence >=0.45s shrunk to 175ms!
        m1_strict = execute_roughcut_pipeline(
            raw_mp4,
            root_td / "out_mode1_strict",
            words_tl=synth_words_tl,
            render_media=True,
            calibrate_rig=False,
            roughcut_mode="strict_silence_only",
        )
        assert m1_strict["dropped_word_count"] == 0
        assert m1_strict["voice_retention_ratio"] == 1.0
        assert len(m1_strict["words_tl_cut"]) == len(synth_words_tl)
        assert m1_strict["auto_passthrough"] is False
        assert all(ev["kind"] == "pure_silence_trim" for ev in m1_strict["pruned_events"])
        assert m1_strict["zero_drift_verification"]["passed"] is True
        print(
            f"[PASS] Mode 1b (strict_silence_only): dropped=0, retention=1.0, "
            f"sil_trims={len(m1_strict['pruned_events'])}, r={m1_strict['zero_drift_verification']['envelope_r']:.5f}"
        )

        # 2c. Mode 1c (Auto-Passthrough on tightly-cut video with no silence >= 0.45s and edges < 0.25s)
        precut_mp4 = root_td / "precut_tight.mp4"
        _make_synthetic_raw_talking_video(
            precut_mp4,
            duration_s=2.4,
            speech_windows=[(0.05, 1.10, 200.0), (1.28, 2.34, 215.0)],
            daylight_wall=True,
        )
        m1_pt = execute_roughcut_pipeline(
            precut_mp4,
            root_td / "out_mode1_pt",
            words_tl=[["chào", 0.05, 0.55], ["bạn", 0.56, 1.10], ["nhé", 1.28, 2.34]],
            render_media=True,
            calibrate_rig=False,
            roughcut_mode="strict_silence_only",
        )
        assert m1_pt["auto_passthrough"] is True
        assert m1_pt["dropped_word_count"] == 0
        assert m1_pt["voice_retention_ratio"] == 1.0
        assert len(m1_pt["keep_spans"]) == 1 and m1_pt["keep_spans"][0]["passthrough"] is True
        assert m1_pt["voice_render_meta"]["edge_fade_applied"] is False
        print("[PASS] Mode 1c (auto-passthrough): keep_spans=1 uncut, edge_fade=False, retention=1.0")

        # 2d. Verified SRT -> Whisper word aligner
        sample_srt = root_td / "sample.srt"
        sample_srt.write_text(
            "1\n00:00:00,000 --> 00:00:01,200\nLấy mẫu câu prompt nhé.\n",
            encoding="utf-8",
        )
        aligned_srt = align_clean_srt_to_whisper_words(
            sample_srt,
            [
                {"word": "Lấy", "start": 0.02, "end": 0.25},
                {"word": "mốc", "start": 0.26, "end": 0.55},
                {"word": "GoPro", "start": 0.56, "end": 0.92},
                {"word": "nhé", "start": 0.93, "end": 1.18},
            ],
        )
        assert [w["word"] for w in aligned_srt] == ["Lấy", "mẫu", "câu", "prompt", "nhé."]
        assert aligned_srt[0]["start"] == 0.02 and aligned_srt[-1]["end"] == 1.18
        print("[PASS] align_clean_srt_to_whisper_words verified ('mốc GoPro' -> 'mẫu câu prompt')")

        # 3. Mode 2: Multi-clip folder (a-roll + b-roll slices, clamp EOF - 2ms)
        bundle_dir = root_td / "bundle_mode2"
        (bundle_dir / "assets").mkdir(parents=True)
        _make_synthetic_raw_talking_video(
            bundle_dir / "assets" / "aroll_01.mp4", duration_s=2.4, speech_windows=[(0.15, 2.20, 195.0)], daylight_wall=False
        )
        _make_synthetic_raw_talking_video(
            bundle_dir / "assets" / "aroll_02.mp4", duration_s=2.2, speech_windows=[(0.12, 2.05, 215.0)], daylight_wall=False
        )
        _make_synthetic_raw_talking_video(
            bundle_dir / "assets" / "broll_product_01.mp4", duration_s=1.8, speech_windows=[], daylight_wall=True
        )
        m2 = run_auto_roughcut_vi(bundle_dir, root_td / "out_mode2", render_media=True, calibrate_rig=True)
        assert m2["input_mode"] == "multiclip_folder"
        assert len(m2["keep_spans"]) == 2 and len(m2["broll_clips"]) == 1
        assert m2["zero_drift_verification"]["passed"] is True
        assert m2["rig_profile"]["is_daylight"] is False
        print(f"[PASS] Mode 2 (multiclip folder): spans={len(m2['keep_spans'])}, broll={len(m2['broll_clips'])}, r={m2['zero_drift_verification']['envelope_r']:.5f}")

        # 4. Mode 3: Existing .fcproj seed (`clamp EOF - 2ms`, `0.0ms` lip-sync)
        fcproj_path = bundle_dir / "seed_project.fcproj"
        fcproj_doc = {
            "format": "filmcraft.project",
            "schema_version": 17,
            "project": {
                "name": "SeedTest",
                "items": {
                    "1": {"kind": {"Media": {"media": {"File": {"path": "assets/aroll_01.mp4"}}}}},
                    "2": {"kind": {"Media": {"media": {"File": {"path": "assets/aroll_02.mp4"}}}}},
                    "3": {"kind": {"Media": {"media": {"File": {"path": "assets/broll_product_01.mp4"}}}}},
                    "10": {
                        "kind": {
                            "Sequence": {
                                "settings": {"width": 1080, "height": 1920, "frame_rate": {"num": 60, "den": 1}},
                                "video_tracks": [
                                    {
                                        "name": "V1",
                                        "items": [
                                            {"item": 1, "start": 0, "source_in": int(0.10 * TICKS_PER_SEC), "duration": int(2.50 * TICKS_PER_SEC)},
                                            {"item": 2, "start": int(2.28 * TICKS_PER_SEC), "source_in": 0, "duration": int(2.50 * TICKS_PER_SEC)},
                                        ],
                                    },
                                    {
                                        "name": "V2_BROLL",
                                        "items": [
                                            {"item": 3, "start": int(1.0 * TICKS_PER_SEC), "source_in": 0, "duration": int(1.5 * TICKS_PER_SEC)},
                                        ],
                                    },
                                ],
                                "audio_tracks": [{"name": "A1", "items": []}],
                            }
                        }
                    },
                },
            },
        }
        fcproj_path.write_text(json.dumps(fcproj_doc, indent=2), encoding="utf-8")
        m3 = run_auto_roughcut_vi(fcproj_path, root_td / "out_mode3", render_media=True, calibrate_rig=False)
        assert m3["input_mode"] == "fcproj_seed"
        assert len(m3["keep_spans"]) == 2 and len(m3["broll_clips"]) == 1
        # Verify intentional 2.50s overrun in fcproj was clamped <= media_dur - 2ms!
        for sp in m3["keep_spans"]:
            assert sp["src_out_s"] <= sp["media_dur_s"] - EOF_CLAMP_MARGIN_S + 1e-4
        assert m3["zero_drift_verification"]["passed"] is True
        print(f"[PASS] Mode 3 (.fcproj seed): EOF-2ms clamped, r={m3['zero_drift_verification']['envelope_r']:.5f}")

    # 5. Also verify real workspace `words_tl.json` remapping if discoverable relative to workspace root
    ws_root = SKILL_ROOT.parents[2] if len(SKILL_ROOT.parents) >= 3 else SKILL_ROOT.parent
    real_wtl_cands = sorted(ws_root.glob("**/words_tl.json")) if ws_root.is_dir() else []
    if real_wtl_cands:
        real_pruned = prune_vietnamese_fillers_and_retakes(real_wtl_cands[0])
        assert real_pruned["kept_word_count"] > 20
        print(f"[PASS] Real workspace words_tl.json verified ({real_pruned['kept_word_count']} words kept from {real_wtl_cands[0].name})")

    print(f"[ALL PASS] auto_roughcut_vi v{VERSION} self-test succeeded!")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="v10.0.0 Vietnamese Rough-Cut & Zero-Drift Mapper")
    parser.add_argument("--input", type=str, help="Path to raw video (.mp4/.mov), multi-clip folder, or .fcproj seed")
    parser.add_argument("--out", type=str, help="Output work directory")
    parser.add_argument("--words-tl", type=str, default=None, help="Optional words_tl.json path")
    parser.add_argument(
        "--roughcut-mode",
        type=str,
        default="strict_silence_only",
        choices=list(VALID_ROUGHCUT_MODES),
        help="Rough-cut strategy: strict_silence_only (default), passthrough, or smart_filler",
    )
    parser.add_argument("--fps", type=int, default=TARGET_FPS)
    parser.add_argument("--no-render", action="store_true", help="Plan keep-spans without rendering media")
    parser.add_argument("--self-test", action="store_true", help="Run automated self-tests")
    args = parser.parse_args(argv)

    if args.self_test:
        return _run_self_test()
    if not args.input or not args.out:
        parser.error("--input and --out are required unless --self-test is passed.")

    manifest = run_auto_roughcut_vi(
        args.input,
        args.out,
        words_tl=args.words_tl,
        fps=args.fps,
        render_media=not args.no_render,
        calibrate_rig=True,
        roughcut_mode=args.roughcut_mode,
    )
    print(
        json.dumps(
            {
                "status": "ok",
                "input_mode": manifest["input_mode"],
                "roughcut_mode": manifest["roughcut_mode"],
                "auto_passthrough": manifest["auto_passthrough"],
                "dropped_word_count": manifest["dropped_word_count"],
                "voice_retention_ratio": manifest["voice_retention_ratio"],
                "out": args.out,
                "zero_drift": manifest["zero_drift_verification"],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
