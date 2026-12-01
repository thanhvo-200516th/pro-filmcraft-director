#!/usr/bin/env python3
"""Runtime-synthesized media for negative / positive controls (SPEC 1.0 M6: never read real run folders).

  video(path, dur, w, h, fps, frames_fn)        frames_fn(i, t) -> HxWx3 uint8 BGR, or HxW uint8 = the exact Y plane
                                                (written as yuv420p with neutral chroma, so luma values are bit-exact
                                                with crf=0 / qp 0)
  alpha_plate_mov(path, text_mask_fn, dur)      text_mask_fn(i, t) -> HxW uint8 alpha; RGBA qtrle .mov (lossless alpha)
                                                or ProRes 4444 like the real plates (codec="prores4444")
  audio(path, kind, lufs, peak)                 kind: sine | pink | speech | impulse | silence; integrated loudness set
                                                with ffmpeg ebur128 (closed loop), sample peak set by transients
  mux(video, audio, out)                        h264 copy + AAC 48 kHz stereo; audio=None -> no audio stream

Every ffmpeg call has a timeout; failures raise RuntimeError with the ffmpeg stderr tail. Keep media tiny (CPU light).
"""

from __future__ import annotations

import math
import re
import shutil
import subprocess
from pathlib import Path
from typing import Callable

import numpy as np

FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
TIMEOUT_S = 120
SR = 48000


def _ffmpeg(args: list[str], stdin: bytes | None = None, timeout: float = TIMEOUT_S) -> str:
    cmd = [FFMPEG, "-hide_banner", *(["-nostdin"] if stdin is None else []), *args]
    try:
        r = subprocess.run(cmd, input=stdin, capture_output=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"ffmpeg timed out after {timeout} s: {' '.join(cmd[:12])}") from exc
    err = r.stderr.decode("utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg exit {r.returncode}: {' '.join(cmd[:12])}\n{err[-1500:]}")
    return err


def _fps_str(fps: float | str) -> str:
    if isinstance(fps, str):
        return fps
    return f"{int(fps)}/1" if float(fps).is_integer() else f"{fps}"


def _fps_float(fps: float | str) -> float:
    if isinstance(fps, str) and "/" in fps:
        a, b = fps.split("/")
        return float(a) / float(b)
    return float(fps)


# ----------------------------------------------------------------------------- video
def video(path: Path, dur: float, w: int, h: int, fps: float | str, frames_fn: Callable[[int, float], np.ndarray],
          crf: int = 18, color_range: str = "tv", preset: str = "ultrafast") -> Path:
    """H.264 yuv420p MP4 (or any container by suffix) of round(dur * fps) frames from frames_fn."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if w % 2 or h % 2:
        raise ValueError(f"yuv420p needs even dimensions, got {w}x{h}")
    rate = _fps_float(fps)
    n = int(round(dur * rate))
    if n < 1:
        raise ValueError(f"dur {dur} at {fps} fps gives no frame")
    first = np.asarray(frames_fn(0, 0.0))
    gray = first.ndim == 2
    chroma = np.full((h // 2) * (w // 2) * 2, 128, np.uint8).tobytes() if gray else b""
    chunks = []
    for i in range(n):
        f = first if i == 0 else np.asarray(frames_fn(i, i / rate))
        want = (h, w) if gray else (h, w, 3)
        if f.shape != want or f.dtype != np.uint8:
            raise ValueError(f"frame {i}: expected uint8 {want}, got {f.dtype} {f.shape}")
        chunks.append(f.tobytes() + chroma)
    pix_in = "yuv420p" if gray else "bgr24"
    # ffmpeg 8.x leaves `-color_range tv` as "unknown" in the stream; the h264_metadata bsf writes the VUI flag for real
    rng = {"tv": ["-bsf:v", "h264_metadata=video_full_range_flag=0"],
           "pc": ["-color_range", "pc", "-bsf:v", "h264_metadata=video_full_range_flag=1"], "unknown": []}.get(color_range)
    if rng is None:
        raise ValueError(f"color_range {color_range!r} not in tv / pc / unknown")
    _ffmpeg(["-y", "-f", "rawvideo", "-pix_fmt", pix_in, "-s", f"{w}x{h}", "-r", _fps_str(fps), "-i", "pipe:0",
             "-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-pix_fmt", "yuv420p", *rng,
             "-r", _fps_str(fps), "-an", str(path)], stdin=b"".join(chunks))
    return path


def alpha_plate_mov(path: Path, text_mask_fn: Callable[[int, float], np.ndarray], dur: float, fps: float = 60,
                    w: int = 1080, h: int = 1920, color: tuple[int, int, int] = (255, 255, 255),
                    codec: str = "qtrle") -> Path:
    """RGBA plate: `color` where text_mask_fn's alpha > 0, alpha = the mask. qtrle keeps alpha exact."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    n = int(round(dur * fps))
    rgb = np.empty((h, w, 3), np.uint8)
    rgb[:] = color
    chunks = []
    for i in range(n):
        a = np.asarray(text_mask_fn(i, i / fps))
        if a.shape != (h, w) or a.dtype != np.uint8:
            raise ValueError(f"mask {i}: expected uint8 {(h, w)}, got {a.dtype} {a.shape}")
        chunks.append(np.dstack([rgb, a]).tobytes())
    enc = (["-c:v", "qtrle", "-pix_fmt", "argb"] if codec == "qtrle" else
           ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le"] if codec == "prores4444" else None)
    if enc is None:
        raise ValueError(f"codec {codec!r} not in qtrle / prores4444")
    _ffmpeg(["-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{w}x{h}", "-r", _fps_str(fps), "-i", "pipe:0", *enc,
             "-an", str(path)], stdin=b"".join(chunks))
    return path


# ----------------------------------------------------------------------------- audio
def _pink(n: int, rng: np.random.Generator) -> np.ndarray:
    spec = np.fft.rfft(rng.standard_normal(n))
    f = np.arange(spec.size, dtype=np.float64)
    f[0] = 1.0
    x = np.fft.irfft(spec / np.sqrt(f), n)
    return x / (np.max(np.abs(x)) or 1.0)


def _shape(kind: str, n: int, ch: int, rng: np.random.Generator) -> np.ndarray:
    t = np.arange(n) / SR
    if kind == "sine":
        x = np.sin(2 * math.pi * 1000.0 * t)
    elif kind == "pink":
        x = _pink(n, rng)
    elif kind == "speech":      # pink noise gated into ~4 syllables / s with short pauses
        env = np.clip(np.sin(2 * math.pi * 2.0 * t), 0, None) ** 0.5
        x = _pink(n, rng) * env
    elif kind == "impulse":     # 10 single-sample impulses per second
        x = np.zeros(n)
        x[:: SR // 10] = 1.0
    elif kind == "silence":
        x = np.zeros(n)
    else:
        raise ValueError(f"audio kind {kind!r} not in sine / pink / speech / impulse / silence")
    return np.repeat(x[:, None], ch, axis=1)


def measure_lufs(x: np.ndarray) -> tuple[float, float]:
    """(integrated LUFS, true peak dBTP) of float samples (n x ch) at 48 kHz via ffmpeg ebur128."""
    err = _ffmpeg(["-f", "f32le", "-ar", str(SR), "-ac", str(x.shape[1]), "-i", "pipe:0",
                   "-af", "ebur128=peak=true", "-f", "null", "-"], stdin=np.ascontiguousarray(x, np.float32).tobytes())
    summ = err[err.rfind("Summary:"):]
    i = re.search(r"I:\s*(-?[\d.]+|-inf)\s*LUFS", summ)
    p = re.search(r"Peak:\s*(-?[\d.]+|-inf)\s*dBFS", summ)
    if not i or not p:
        raise RuntimeError(f"ebur128 summary not parsed:\n{summ[-600:]}")
    return float(i.group(1)), float(p.group(1))


def audio(path: Path, kind: str, lufs: float | None = None, peak: float | None = None, dur: float = 3.0,
          channels: int = 2, seed: int = 7) -> Path:
    """WAV (pcm_s16le, or pcm_f32le when peak > 0 dBFS) or any ffmpeg audio container by suffix, 48 kHz.

    lufs: integrated loudness target (two closed-loop passes, +-0.1 LU). peak: sample peak in dBFS; for non-impulse kinds it
    is set by inserting 4 one-sample transients (an over-the-target transient is what voice_prep / stem checks must catch)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    n = int(round(dur * SR))
    x = _shape(kind, n, channels, np.random.default_rng(seed)).astype(np.float64)
    if kind != "silence":
        if lufs is not None:
            for _ in range(3):
                cur, _tp = measure_lufs(x)
                if not math.isfinite(cur):
                    raise RuntimeError(f"{kind}: loudness not measurable ({cur})")
                if abs(cur - lufs) <= 0.1:
                    break
                x *= 10 ** ((lufs - cur) / 20)
        if peak is not None:
            amp = 10 ** (peak / 20)
            body = np.max(np.abs(x)) or 1.0
            if kind == "impulse" or body > amp:
                x *= amp / body
            if kind != "impulse":
                for k in range(4):
                    x[int(n * (k + 0.5) / 4)] = amp * (1 if k % 2 == 0 else -1)
    over = float(np.max(np.abs(x))) > 1.0
    codec = ["-c:a", "pcm_f32le"] if (over or (peak is not None and peak > 0)) and path.suffix == ".wav" else []
    _ffmpeg(["-y", "-f", "f32le", "-ar", str(SR), "-ac", str(channels), "-i", "pipe:0", *codec, "-ar", str(SR),
             str(path)], stdin=np.ascontiguousarray(x, np.float32).tobytes())
    return path


# ----------------------------------------------------------------------------- mux
def mux(video_path: Path, audio_path: Path | None, out: Path, aac_bitrate: str = "192k") -> Path:
    """Video stream copied, audio AAC 48 kHz stereo (no -shortest: duration mismatches are kept for the controls)."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if audio_path is None:
        _ffmpeg(["-y", "-i", str(video_path), "-map", "0:v:0", "-c:v", "copy", "-an", str(out)])
    else:
        _ffmpeg(["-y", "-i", str(video_path), "-i", str(audio_path), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
                 "-c:a", "aac", "-b:a", aac_bitrate, "-ar", str(SR), "-ac", "2", str(out)])
    return out
