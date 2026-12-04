#!/usr/bin/env python3
"""tts_sync.py — Voiceover TTS generator & timeline synchronizer for EffectCraft SaaS Motion v3.0.

Generates Vietnamese/multilingual voiceover clips from a scene script JSON (or a single text
string), caches synthesized clips by SHA256, measures exact audio durations with ffprobe,
optionally transcodes to 48kHz stereo WAV for 100% glitch-free EffectCraft playback, and
exports both `timeline.json` and ES3-safe `timeline.jsx` (`var VO_TIMELINE = { ... };`).

Python 3 stdlib only. Invokes `edge-tts` directly or via `uvx --from edge-tts edge-tts`.

CLI Usage:
  # 1. Batch mode from scenes.json -> MP3 (default) or 48kHz stereo WAV (--wav)
  python3 tts_sync.py --script scenes.json --out-dir /path/to/vo --wav
  python3 tts_sync.py --script scenes.json --out-dir /path/to/vo --wav --no-cache
  python3 tts_sync.py --script scenes.json --out-dir /path/to/vo --voice vi-VN-NamMinhNeural

  # 2. Single text clip mode
  python3 tts_sync.py --text "Xin chào từ OPA Agent" --out /path/to/clip.wav
  python3 tts_sync.py --text "Xin chào" --out /path/to/clip.mp3 --voice vi-VN-HoaiMyNeural

  # 3. Other providers
  OPENAI_API_KEY=sk-... python3 tts_sync.py --provider openai --voice alloy --text "Hello" --out clip.wav
  ELEVENLABS_API_KEY=... ELEVENLABS_VOICE_ID=... python3 tts_sync.py --provider elevenlabs --script scenes.json --out-dir /tmp/vo --wav
  python3 tts_sync.py --provider cmd --provider-cmd 'my-tts {text} {out}' --script scenes.json --out-dir /tmp/vo --wav
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

# ---------------------------------------------------------------------------
# Defaults & Constants
# ---------------------------------------------------------------------------

PROVIDERS = ("edge", "openai", "elevenlabs", "cmd")

DEFAULT_PROVIDER = "edge"
DEFAULT_VOICE_EDGE = "vi-VN-HoaiMyNeural"
DEFAULT_VOICE_OPENAI = "alloy"
DEFAULT_RATE = "+0%"
DEFAULT_PITCH = "+0Hz"
DEFAULT_VOLUME = "+0%"
DEFAULT_PAD_BEFORE = 0.25
DEFAULT_PAD_AFTER = 0.45
DEFAULT_MIN_DUR = 2.0

DEFAULT_OPENAI_BASE_URL = "https://api.openai.com/v1"
DEFAULT_OPENAI_MODEL = "tts-1"
DEFAULT_ELEVENLABS_MODEL = "eleven_multilingual_v2"

_SAFE_ID_RE = re.compile(r"[^A-Za-z0-9_.-]+")
_PCT_RE = re.compile(r"^\s*([+-]?\d+(?:\.\d+)?)\s*%\s*$")


class TTSSyncError(RuntimeError):
    """Raised when synthesis, probing, or transcoding fails."""


# ---------------------------------------------------------------------------
# Binary discovery & low-level audio helpers
# ---------------------------------------------------------------------------

def _find_bin(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    candidate = Path.home() / ".local" / "bin" / name
    if candidate.is_file() and os.access(candidate, os.X_OK):
        return str(candidate)
    raise TTSSyncError(f"Required executable '{name}' not found in PATH or ~/.local/bin.")


def _find_edge_tts_cmd() -> list[str]:
    direct = shutil.which("edge-tts")
    if direct:
        return [direct]
    local_direct = Path.home() / ".local" / "bin" / "edge-tts"
    if local_direct.is_file() and os.access(local_direct, os.X_OK):
        return [str(local_direct)]
    uvx = _find_bin("uvx")
    return [uvx, "--from", "edge-tts", "edge-tts"]


def normalize_nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text).strip()


def sanitize_scene_id(scene_id: str, fallback_idx: int) -> str:
    cleaned = _SAFE_ID_RE.sub("_", scene_id.strip()).strip("_.")
    return cleaned or f"SC{fallback_idx:02d}"


def probe_duration(media_path: Path) -> float:
    """Read exact duration (seconds) of an audio file using ffprobe."""
    ffprobe = _find_bin("ffprobe")
    cmd = [
        ffprobe,
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(media_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=600, encoding="utf-8", errors="replace")
    raw = proc.stdout.strip()
    if proc.returncode == 0 and raw and raw.upper() != "N/A":
        try:
            dur = float(raw)
            if dur > 0.0:
                return dur
        except ValueError:
            sys.stderr.write("[tts_sync] ignored exception at line 125\n")

    # Fallback: read stream duration
    cmd_stream = [
        ffprobe,
        "-v", "error",
        "-select_streams", "a:0",
        "-show_entries", "stream=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(media_path),
    ]
    proc2 = subprocess.run(cmd_stream, capture_output=True, text=True, check=False, timeout=600, encoding="utf-8", errors="replace")
    raw2 = proc2.stdout.strip()
    if proc2.returncode == 0 and raw2 and raw2.upper() != "N/A":
        try:
            dur = float(raw2)
            if dur > 0.0:
                return dur
        except ValueError:
            sys.stderr.write("[tts_sync] ignored exception at line 144\n")

    err_msg = (proc.stderr or proc2.stderr or "empty duration").strip()
    raise TTSSyncError(f"ffprobe failed to read duration for '{media_path}': {err_msg}")


def transcode_to_wav(src: Path, dst: Path) -> Path:
    """Convert any audio file to 48kHz stereo PCM WAV (ideal for EffectCraft)."""
    ffmpeg = _find_bin("ffmpeg")
    dst.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp_vo_", suffix=".wav", dir=str(dst.parent))
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        cmd = [
            ffmpeg,
            "-y",
            "-v", "error",
            "-i", str(src),
            "-ar", "48000",
            "-ac", "2",
            "-c:a", "pcm_s16le",
            str(tmp_path),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=600, encoding="utf-8", errors="replace")
        if proc.returncode != 0 or not tmp_path.is_file() or tmp_path.stat().st_size == 0:
            raise TTSSyncError(
                f"ffmpeg WAV conversion failed for '{src}': {proc.stderr.strip()}"
            )
        os.chmod(tmp_path, 0o644)
        os.replace(tmp_path, dst)
        return dst
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                sys.stderr.write("[tts_sync] ignored exception at line 181\n")


def transcode_to_mp3(src: Path, dst: Path) -> Path:
    """Convert non-MP3 audio to clean 48kHz stereo MP3 if needed."""
    ffmpeg = _find_bin("ffmpeg")
    dst.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp_vo_", suffix=".mp3", dir=str(dst.parent))
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        cmd = [
            ffmpeg,
            "-y",
            "-v", "error",
            "-i", str(src),
            "-ar", "48000",
            "-ac", "2",
            "-c:a", "libmp3lame",
            "-b:a", "192k",
            str(tmp_path),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=600, encoding="utf-8", errors="replace")
        if proc.returncode != 0 or not tmp_path.is_file() or tmp_path.stat().st_size == 0:
            raise TTSSyncError(
                f"ffmpeg MP3 conversion failed for '{src}': {proc.stderr.strip()}"
            )
        os.chmod(tmp_path, 0o644)
        os.replace(tmp_path, dst)
        return dst
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                sys.stderr.write("[tts_sync] ignored exception at line 216\n")


def _rate_to_speed(rate: str) -> float:
    """Convert edge-tts rate string (e.g. '+10%', '-15%') to multiplier (0.25..4.0)."""
    m = _PCT_RE.match(rate or "+0%")
    if not m:
        return 1.0
    pct = float(m.group(1))
    speed = 1.0 + (pct / 100.0)
    return max(0.25, min(4.0, round(speed, 3)))


def default_voice_for_provider(provider: str) -> str:
    if provider == "edge":
        return DEFAULT_VOICE_EDGE
    if provider == "openai":
        return DEFAULT_VOICE_OPENAI
    if provider == "elevenlabs":
        return os.environ.get("ELEVENLABS_VOICE_ID", "").strip()
    return ""


# ---------------------------------------------------------------------------
# SHA256 Cache
# ---------------------------------------------------------------------------

def compute_cache_key(
    *,
    text: str,
    voice: str,
    rate: str,
    pitch: str,
    provider: str,
    extra: dict[str, Any] | None = None,
) -> str:
    """Compute stable SHA256 key from text + voice + rate + pitch + provider (+ provider options)."""
    payload: dict[str, Any] = {
        "text": text,
        "voice": voice,
        "rate": rate,
        "pitch": pitch,
        "provider": provider,
    }
    if extra:
        filtered = {k: v for k, v in extra.items() if v not in (None, "")}
        if filtered:
            payload["extra"] = filtered
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


# ---------------------------------------------------------------------------
# Pluggable TTS Providers
# ---------------------------------------------------------------------------

ProviderFn = Callable[..., Path]


def _synth_edge(
    *,
    text: str,
    out_path: Path,
    voice: str,
    rate: str,
    pitch: str,
    want_wav: bool,
    options: dict[str, Any],
) -> Path:
    del want_wav  # edge-tts always produces mp3; caller transcodes to WAV if requested
    base_cmd = _find_edge_tts_cmd()
    use_voice = voice or DEFAULT_VOICE_EDGE
    volume = options.get("volume") or DEFAULT_VOLUME
    proxy = options.get("proxy") or ""
    retries = int(options.get("retries", 5))

    raw_mp3 = out_path.with_suffix(".mp3")
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", suffix=".txt", prefix=".edge_tts_", delete=False
    ) as tf:
        tf.write(text)
        text_file = Path(tf.name)

    try:
        cmd = [
            *base_cmd,
            "-f", str(text_file),
            "-v", use_voice,
            f"--rate={rate}",
            f"--pitch={pitch}",
            f"--volume={volume}",
            "--no-progress",
            "--write-media", str(raw_mp3),
        ]
        if proxy:
            cmd.extend(["--proxy", proxy])

        last_err = ""
        for attempt in range(retries + 1):
            if raw_mp3.exists():
                try:
                    raw_mp3.unlink()
                except OSError:
                    sys.stderr.write("[tts_sync] ignored exception at line 319\n")
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=600, encoding="utf-8", errors="replace")
            if proc.returncode == 0 and raw_mp3.is_file() and raw_mp3.stat().st_size > 0:
                return raw_mp3
            last_err = (proc.stderr or proc.stdout or f"exit code {proc.returncode}").strip()
            if attempt < retries:
                time.sleep(min(3.5, 0.7 * (attempt + 1)))

        raise TTSSyncError(f"edge-tts failed after {retries + 1} attempts (voice={use_voice}): {last_err}")
    finally:
        try:
            text_file.unlink()
        except OSError:
            sys.stderr.write("[tts_sync] ignored exception at line 332\n")


def _synth_openai(
    *,
    text: str,
    out_path: Path,
    voice: str,
    rate: str,
    pitch: str,
    want_wav: bool,
    options: dict[str, Any],
) -> Path:
    del pitch  # OpenAI TTS API does not take pitch
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise TTSSyncError("OPENAI_API_KEY environment variable is required for --provider openai.")

    base_url = (
        options.get("openai_base_url")
        or os.environ.get("OPENAI_BASE_URL")
        or DEFAULT_OPENAI_BASE_URL
    ).rstrip("/")
    model = (
        options.get("openai_model")
        or os.environ.get("OPENAI_TTS_MODEL")
        or DEFAULT_OPENAI_MODEL
    )
    use_voice = voice or DEFAULT_VOICE_OPENAI
    fmt = "wav" if want_wav else "mp3"
    speed = _rate_to_speed(rate)

    body = json.dumps({
        "model": model,
        "input": text,
        "voice": use_voice,
        "speed": speed,
        "response_format": fmt,
    }).encode("utf-8")

    req = urllib.request.Request(
        url=f"{base_url}/audio/speech",
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "effectcraft-tts-sync/3.0",
        },
    )
    target = out_path.with_suffix(f".{fmt}")
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            audio_bytes = resp.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace").strip()
        raise TTSSyncError(f"OpenAI TTS HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise TTSSyncError(f"OpenAI TTS request failed: {exc.reason}") from exc

    if not audio_bytes:
        raise TTSSyncError("OpenAI TTS returned empty audio payload.")
    target.write_bytes(audio_bytes)
    return target


def _synth_elevenlabs(
    *,
    text: str,
    out_path: Path,
    voice: str,
    rate: str,
    pitch: str,
    want_wav: bool,
    options: dict[str, Any],
) -> Path:
    del rate, pitch, want_wav
    api_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not api_key:
        raise TTSSyncError(
            "ELEVENLABS_API_KEY environment variable is required for --provider elevenlabs."
        )
    voice_id = (voice or os.environ.get("ELEVENLABS_VOICE_ID", "")).strip()
    if not voice_id:
        raise TTSSyncError(
            "ElevenLabs voice ID is required via --voice, scene 'voice', or ELEVENLABS_VOICE_ID."
        )
    model_id = (
        options.get("elevenlabs_model")
        or os.environ.get("ELEVENLABS_MODEL_ID")
        or DEFAULT_ELEVENLABS_MODEL
    )

    body = json.dumps({
        "text": text,
        "model_id": model_id,
    }).encode("utf-8")

    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    req = urllib.request.Request(
        url=url,
        data=body,
        method="POST",
        headers={
            "xi-api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
            "User-Agent": "effectcraft-tts-sync/3.0",
        },
    )
    target = out_path.with_suffix(".mp3")
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            audio_bytes = resp.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace").strip()
        raise TTSSyncError(f"ElevenLabs TTS HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise TTSSyncError(f"ElevenLabs TTS request failed: {exc.reason}") from exc

    if not audio_bytes:
        raise TTSSyncError("ElevenLabs TTS returned empty audio payload.")
    target.write_bytes(audio_bytes)
    return target


def _synth_cmd(
    *,
    text: str,
    out_path: Path,
    voice: str,
    rate: str,
    pitch: str,
    want_wav: bool,
    options: dict[str, Any],
) -> Path:
    template = (
        options.get("provider_cmd")
        or os.environ.get("TTS_PROVIDER_CMD")
        or ""
    ).strip()
    if not template:
        raise TTSSyncError(
            "--provider-cmd (or TTS_PROVIDER_CMD env) is required when using --provider cmd."
        )

    target = out_path.with_suffix(".wav" if want_wav else ".mp3")
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", suffix=".txt", prefix=".cmd_tts_", delete=False
    ) as tf:
        tf.write(text)
        text_file = Path(tf.name)

    try:
        replacements = {
            "{text}": shlex.quote(text),
            "{out}": shlex.quote(str(target)),
            "{voice}": shlex.quote(voice),
            "{rate}": shlex.quote(rate),
            "{pitch}": shlex.quote(pitch),
            "{text_file}": shlex.quote(str(text_file)),
        }
        rendered = template
        for placeholder, value in replacements.items():
            rendered = rendered.replace(placeholder, value)

        proc = subprocess.run(rendered, shell=True, capture_output=True, text=True, check=False, timeout=600, encoding="utf-8", errors="replace")
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or f"exit code {proc.returncode}").strip()
            raise TTSSyncError(f"Custom TTS command failed: {detail}")
        if not target.is_file() or target.stat().st_size == 0:
            raise TTSSyncError(
                f"Custom TTS command completed but did not produce non-empty file '{target}'."
            )
        return target
    finally:
        try:
            text_file.unlink()
        except OSError:
            sys.stderr.write("[tts_sync] ignored exception at line 511\n")


PROVIDER_REGISTRY: dict[str, ProviderFn] = {
    "edge": _synth_edge,
    "openai": _synth_openai,
    "elevenlabs": _synth_elevenlabs,
    "cmd": _synth_cmd,
}


# ---------------------------------------------------------------------------
# Unified synthesis + caching + format normalization
# ---------------------------------------------------------------------------

def synthesize_clip(
    *,
    text: str,
    target_path: Path,
    provider: str,
    voice: str,
    rate: str,
    pitch: str,
    want_wav: bool,
    cache_dir: Path,
    use_cache: bool,
    options: dict[str, Any],
) -> dict[str, Any]:
    """Synthesize a single clip (with SHA256 cache & optional 48kHz stereo WAV conversion)."""
    if provider not in PROVIDER_REGISTRY:
        raise TTSSyncError(f"Unsupported provider '{provider}'. Choose from: {', '.join(PROVIDERS)}")

    norm_text = normalize_nfc(text)
    if not norm_text:
        raise TTSSyncError("Text for TTS synthesis cannot be empty.")

    effective_voice = voice or default_voice_for_provider(provider)
    ext = "wav" if want_wav else "mp3"

    extra_cache: dict[str, Any] = {}
    if provider == "openai":
        extra_cache["openai_model"] = (
            options.get("openai_model")
            or os.environ.get("OPENAI_TTS_MODEL")
            or DEFAULT_OPENAI_MODEL
        )
    elif provider == "elevenlabs":
        extra_cache["elevenlabs_model"] = (
            options.get("elevenlabs_model")
            or os.environ.get("ELEVENLABS_MODEL_ID")
            or DEFAULT_ELEVENLABS_MODEL
        )
    elif provider == "cmd":
        extra_cache["provider_cmd"] = (
            options.get("provider_cmd") or os.environ.get("TTS_PROVIDER_CMD") or ""
        )
    elif provider == "edge":
        vol = options.get("volume") or DEFAULT_VOLUME
        if vol != DEFAULT_VOLUME:
            extra_cache["volume"] = vol

    sha = compute_cache_key(
        text=norm_text,
        voice=effective_voice,
        rate=rate,
        pitch=pitch,
        provider=provider,
        extra=extra_cache,
    )

    target_path = target_path.resolve()
    target_path.parent.mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)
    cached_file = cache_dir / f"{sha}.{ext}"

    if use_cache and cached_file.is_file() and cached_file.stat().st_size > 0:
        if cached_file.resolve() != target_path:
            shutil.copy2(cached_file, target_path)
        dur = probe_duration(target_path)
        return {
            "path": str(target_path),
            "duration": round(dur, 3),
            "voice": effective_voice,
            "rate": rate,
            "pitch": pitch,
            "provider": provider,
            "sha256": sha,
            "cached": True,
        }

    synth_fn = PROVIDER_REGISTRY[provider]
    with tempfile.TemporaryDirectory(prefix=".tts_work_", dir=str(target_path.parent)) as tmp_dir:
        tmp_base = Path(tmp_dir) / "raw_clip"
        raw_out = synth_fn(
            text=norm_text,
            out_path=tmp_base,
            voice=effective_voice,
            rate=rate,
            pitch=pitch,
            want_wav=want_wav,
            options=options,
        )

        # Normalize output format: always 48kHz stereo PCM WAV when want_wav=True
        if want_wav:
            transcode_to_wav(raw_out, target_path)
        else:
            if raw_out.suffix.lower() == ".mp3":
                shutil.copy2(raw_out, target_path)
            else:
                transcode_to_mp3(raw_out, target_path)

    # Save/update cache entry
    try:
        if cached_file.resolve() != target_path:
            shutil.copy2(target_path, cached_file)
    except OSError:
        sys.stderr.write("[tts_sync] ignored exception at line 628\n")

    dur = probe_duration(target_path)
    return {
        "path": str(target_path),
        "duration": round(dur, 3),
        "voice": effective_voice,
        "rate": rate,
        "pitch": pitch,
        "provider": provider,
        "sha256": sha,
        "cached": False,
    }


# ---------------------------------------------------------------------------
# Timeline Exporters (JSON + ES3 JSX)
# ---------------------------------------------------------------------------

def _es3_safe_json(data: Any) -> str:
    """Serialize data as JSON safe for embedding directly in ES3 ExtendScript."""
    raw = json.dumps(data, ensure_ascii=False, indent=2)
    # U+2028 and U+2029 are valid in JSON but terminate string literals in ES3 JS
    return raw.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def write_timeline_files(out_dir: Path, timeline: dict[str, Any]) -> tuple[Path, Path]:
    json_path = (out_dir / "timeline.json").resolve()
    jsx_path = (out_dir / "timeline.jsx").resolve()

    json_text = json.dumps(timeline, ensure_ascii=False, indent=2) + "\n"
    json_path.write_text(json_text, encoding="utf-8")

    jsx_text = (
        "// Auto-generated by tts_sync.py — 100% ES3 / EffectCraft ExtendScript compatible\n"
        "// Load in EffectCraft JSX via: $.evalFile(new File('" + str(jsx_path).replace("\\", "\\\\").replace("'", "\\'") + "'));\n"
        "var VO_TIMELINE = " + _es3_safe_json(timeline) + ";\n"
    )
    jsx_path.write_text(jsx_text, encoding="utf-8")
    return json_path, jsx_path


# ---------------------------------------------------------------------------
# Batch & Single Execution Modes
# ---------------------------------------------------------------------------

def run_batch(args: argparse.Namespace) -> dict[str, Any]:
    script_path = Path(args.script).resolve()
    if not script_path.is_file():
        raise TTSSyncError(f"Script JSON not found: '{script_path}'")

    try:
        spec = json.loads(script_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise TTSSyncError(f"Invalid JSON in '{script_path}': {exc}") from exc

    if not isinstance(spec, dict) or not isinstance(spec.get("scenes"), list):
        raise TTSSyncError("Script JSON must be an object containing a 'scenes' array.")

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_dir = Path(args.cache_dir).resolve() if args.cache_dir else (out_dir / ".tts_cache")

    base_provider = args.provider or str(spec.get("provider") or DEFAULT_PROVIDER)
    base_voice = (
        args.voice
        if args.voice is not None
        else str(spec.get("voice") or default_voice_for_provider(base_provider))
    )
    base_rate = args.rate if args.rate is not None else str(spec.get("rate") or DEFAULT_RATE)
    base_pitch = args.pitch if args.pitch is not None else str(spec.get("pitch") or DEFAULT_PITCH)
    base_pad_before = (
        args.pad_before
        if args.pad_before is not None
        else float(spec.get("pad_before", DEFAULT_PAD_BEFORE))
    )
    base_pad_after = (
        args.pad_after
        if args.pad_after is not None
        else float(spec.get("pad_after", DEFAULT_PAD_AFTER))
    )
    base_min_dur = (
        args.min_dur
        if args.min_dur is not None
        else float(spec.get("min_dur", DEFAULT_MIN_DUR))
    )

    want_wav = bool(args.wav)
    ext = "wav" if want_wav else "mp3"
    use_cache = not bool(args.no_cache)

    options: dict[str, Any] = {
        "volume": args.volume or str(spec.get("volume") or DEFAULT_VOLUME),
        "proxy": args.proxy or str(spec.get("proxy") or ""),
        "retries": args.retries if args.retries is not None else int(spec.get("retries", 5)),
        "provider_cmd": args.provider_cmd or str(spec.get("provider_cmd") or ""),
        "openai_model": args.openai_model or str(spec.get("openai_model") or ""),
        "openai_base_url": args.openai_base_url or str(spec.get("openai_base_url") or ""),
        "elevenlabs_model": args.elevenlabs_model or str(spec.get("elevenlabs_model") or ""),
    }

    scenes_out: list[dict[str, Any]] = []
    by_id: dict[str, dict[str, Any]] = {}
    used_stems: set[str] = set()
    cursor = 0.0
    uncached_edge_calls = 0

    for idx, raw_scene in enumerate(spec["scenes"], start=1):
        if not isinstance(raw_scene, dict):
            raise TTSSyncError(f"Scene #{idx} must be a JSON object.")

        scene_id = str(raw_scene.get("id") or f"SC{idx:02d}")
        stem = sanitize_scene_id(scene_id, idx)
        if stem in used_stems:
            stem = f"{stem}_{idx:02d}"
        used_stems.add(stem)

        scene_provider = str(raw_scene.get("provider") or base_provider)
        scene_voice = str(
            raw_scene.get("voice")
            if raw_scene.get("voice") is not None
            else (base_voice if scene_provider == base_provider else default_voice_for_provider(scene_provider))
        )
        scene_rate = str(raw_scene.get("rate") if raw_scene.get("rate") is not None else base_rate)
        scene_pitch = str(raw_scene.get("pitch") if raw_scene.get("pitch") is not None else base_pitch)
        pad_before = float(
            raw_scene.get("pad_before") if raw_scene.get("pad_before") is not None else base_pad_before
        )
        pad_after = float(
            raw_scene.get("pad_after") if raw_scene.get("pad_after") is not None else base_pad_after
        )
        min_dur = float(
            raw_scene.get("min_dur") if raw_scene.get("min_dur") is not None else base_min_dur
        )

        text = normalize_nfc(str(raw_scene.get("text") or ""))
        start = round(cursor, 3)

        if text:
            if scene_provider == "edge" and uncached_edge_calls > 0:
                time.sleep(0.15)
            clip_path = out_dir / f"{stem}.{ext}"
            clip_info = synthesize_clip(
                text=text,
                target_path=clip_path,
                provider=scene_provider,
                voice=scene_voice,
                rate=scene_rate,
                pitch=scene_pitch,
                want_wav=want_wav,
                cache_dir=cache_dir,
                use_cache=use_cache,
                options=options,
            )
            audio_duration = float(clip_info["duration"])
            audio_path = clip_info["path"]
            audio_file = Path(audio_path).name
            sha = clip_info["sha256"]
            cached = bool(clip_info["cached"])
            actual_voice = clip_info["voice"]
            if scene_provider == "edge" and not cached:
                uncached_edge_calls += 1
        else:
            audio_duration = 0.0
            audio_path = ""
            audio_file = ""
            sha = ""
            cached = False
            actual_voice = scene_voice

        audio_start = round(start + pad_before, 3)
        duration = round(max(min_dur, pad_before + audio_duration + pad_after), 3)
        end = round(start + duration, 3)
        audio_end = round(audio_start + audio_duration, 3)
        cursor = end

        entry: dict[str, Any] = {
            "id": scene_id,
            "text": text,
            "path": audio_path,
            "file": audio_file,
            "voice": actual_voice,
            "rate": scene_rate,
            "pitch": scene_pitch,
            "provider": scene_provider,
            "sha256": sha,
            "cached": cached,
            "start": start,
            "end": end,
            "duration": duration,
            "audio_start": audio_start,
            "audio_end": audio_end,
            "audio_duration": round(audio_duration, 3),
            "pad_before": pad_before,
            "pad_after": pad_after,
            "min_dur": min_dur,
        }
        scenes_out.append(entry)
        by_id[scene_id] = entry

    total_duration = round(cursor, 3)

    timeline: dict[str, Any] = {
        "ok": True,
        "provider": base_provider,
        "voice": base_voice,
        "rate": base_rate,
        "pitch": base_pitch,
        "format": ext,
        "pad_before": base_pad_before,
        "pad_after": base_pad_after,
        "min_dur": base_min_dur,
        "out_dir": str(out_dir),
        "total_duration": total_duration,
        "scene_count": len(scenes_out),
        "scenes": scenes_out,
        "by_id": by_id,
    }

    json_path, jsx_path = write_timeline_files(out_dir, timeline)
    timeline["timeline_json"] = str(json_path)
    timeline["timeline_jsx"] = str(jsx_path)
    return timeline


def run_single(args: argparse.Namespace) -> dict[str, Any]:
    out_path = Path(args.out).resolve()
    provider = args.provider or DEFAULT_PROVIDER
    voice = args.voice if args.voice is not None else default_voice_for_provider(provider)
    rate = args.rate if args.rate is not None else DEFAULT_RATE
    pitch = args.pitch if args.pitch is not None else DEFAULT_PITCH

    # Infer WAV if --wav flag set OR output path ends with .wav
    want_wav = bool(args.wav) or out_path.suffix.lower() == ".wav"
    if want_wav and out_path.suffix.lower() != ".wav":
        out_path = out_path.with_suffix(".wav")
    elif not want_wav and not out_path.suffix:
        out_path = out_path.with_suffix(".mp3")

    cache_dir = Path(args.cache_dir).resolve() if args.cache_dir else (out_path.parent / ".tts_cache")
    options: dict[str, Any] = {
        "volume": args.volume or DEFAULT_VOLUME,
        "proxy": args.proxy or "",
        "retries": args.retries if args.retries is not None else 5,
        "provider_cmd": args.provider_cmd or "",
        "openai_model": args.openai_model or "",
        "openai_base_url": args.openai_base_url or "",
        "elevenlabs_model": args.elevenlabs_model or "",
    }

    info = synthesize_clip(
        text=args.text,
        target_path=out_path,
        provider=provider,
        voice=voice,
        rate=rate,
        pitch=pitch,
        want_wav=want_wav,
        cache_dir=cache_dir,
        use_cache=not bool(args.no_cache),
        options=options,
    )
    return {
        "ok": True,
        "path": info["path"],
        "duration": info["duration"],
        "voice": info["voice"],
        "provider": info["provider"],
        "cached": info["cached"],
        "sha256": info["sha256"],
    }


def list_edge_voices(locale_filter: str) -> int:
    cmd = [*_find_edge_tts_cmd(), "--list-voices"]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=600, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise TTSSyncError(f"Failed to list edge-tts voices: {proc.stderr.strip()}")
    needle = locale_filter.strip().lower()
    lines = proc.stdout.splitlines()
    if not needle or needle == "all":
        print(proc.stdout)
        return 0
    matched = [line for line in lines if needle in line.lower()]
    if matched:
        print("\n".join(matched))
    else:
        print(f"No edge-tts voices matched '{locale_filter}'.", file=sys.stderr)
    return 0


# ---------------------------------------------------------------------------
# CLI Argument Parser
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="tts_sync.py",
        description="Voiceover TTS generator & EffectCraft ES3 timeline synchronizer.",
    )

    mode = p.add_argument_group("Modes (choose --script + --out-dir, OR --text + --out)")
    mode.add_argument("--script", help="Path to scenes.json for batch synthesis + timeline export.")
    mode.add_argument("--out-dir", help="Output directory for batch audio files, timeline.json & timeline.jsx.")
    mode.add_argument("--text", help="Single text string to synthesize quickly.")
    mode.add_argument("--out", help="Output audio file path for --text mode (e.g. /path/clip.wav).")
    mode.add_argument(
        "--list-voices",
        nargs="?",
        const="vi-VN",
        default=None,
        help="List available edge-tts voices (optional filter, default 'vi-VN', or 'all').",
    )

    tts = p.add_argument_group("TTS & Audio Options")
    tts.add_argument(
        "--provider",
        choices=PROVIDERS,
        default=None,
        help=f"TTS provider (default: {DEFAULT_PROVIDER}).",
    )
    tts.add_argument(
        "--voice",
        default=None,
        help=f"Voice ID (edge default: {DEFAULT_VOICE_EDGE}; alt VN male: vi-VN-NamMinhNeural).",
    )
    tts.add_argument("--rate", default=None, help=f"Speech rate (default: {DEFAULT_RATE.replace('%', '%%')}, e.g. +10%%, -5%%).")
    tts.add_argument("--pitch", default=None, help=f"Speech pitch (default: {DEFAULT_PITCH}, e.g. +2Hz, -2Hz).")
    tts.add_argument("--volume", default=None, help=f"Speech volume for edge-tts (default: {DEFAULT_VOLUME.replace('%', '%%')}).")
    tts.add_argument(
        "--wav",
        action="store_true",
        help="Convert output audio to 48kHz stereo PCM WAV via ffmpeg (recommended for EffectCraft).",
    )
    tts.add_argument(
        "--no-cache",
        action="store_true",
        help="Bypass SHA256 cache and force re-synthesis.",
    )
    tts.add_argument(
        "--cache-dir",
        default=None,
        help="Custom cache directory (default: <out-dir>/.tts_cache).",
    )

    timing = p.add_argument_group("Batch Timing Overrides (optional, override scenes.json)")
    timing.add_argument("--pad-before", type=float, default=None, help="Lead-in silence before VO (seconds).")
    timing.add_argument("--pad-after", type=float, default=None, help="Tail silence after VO (seconds).")
    timing.add_argument("--min-dur", type=float, default=None, help="Minimum scene duration (seconds).")

    prov = p.add_argument_group("Provider-Specific Options")
    prov.add_argument(
        "--provider-cmd",
        default=None,
        help="Shell command template for --provider cmd, e.g. 'my-tts {text} {out}'.",
    )
    prov.add_argument("--proxy", default=None, help="HTTP/SOCKS proxy URL for edge-tts.")
    prov.add_argument("--retries", type=int, default=None, help="Retry count for transient edge-tts errors (default: 5).")
    prov.add_argument("--openai-model", default=None, help=f"OpenAI TTS model (default: {DEFAULT_OPENAI_MODEL}).")
    prov.add_argument("--openai-base-url", default=None, help=f"OpenAI API base URL (default: {DEFAULT_OPENAI_BASE_URL}).")
    prov.add_argument(
        "--elevenlabs-model",
        default=None,
        help=f"ElevenLabs model_id (default: {DEFAULT_ELEVENLABS_MODEL}).",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.list_voices is not None:
            return list_edge_voices(args.list_voices)

        is_batch = args.script is not None
        is_single = args.text is not None

        if is_batch and is_single:
            parser.error("Cannot combine --script (batch mode) and --text (single mode).")
        if not is_batch and not is_single:
            parser.error("Specify either (--script + --out-dir) or (--text + --out).")

        if is_batch:
            if not args.out_dir:
                parser.error("--out-dir is required with --script.")
            result = run_batch(args)
        else:
            if not args.out:
                parser.error("--out is required with --text.")
            result = run_single(args)

        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except TTSSyncError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print(json.dumps({"ok": False, "error": "Interrupted by user"}), file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
