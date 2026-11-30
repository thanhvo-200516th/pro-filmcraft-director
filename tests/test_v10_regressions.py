#!/usr/bin/env python3
"""
v10.0.1 regression tests (synthetic media only: ffmpeg testsrc2 / sine in a temp dir).

  01 `compose_master_mp4_via_ffmpeg` / `compose_master_depth_sandwich_ffmpeg`: a missing voice / mix WAV is a clear
     FileNotFoundError (v7.9.4 behaviour; v10.0.0 silently wrote a master WITHOUT audio); `allow_silent=True` is the explicit
     opt-in for a video-only master; a present WAV still muxes audio
  02 `silence_cut`: the min-keep default is 0.10 s again (DEFAULTS, keep_segments, --min-keep help); a 0.07 s click is dropped by
     default, `--protect-short-words` (floor 0.03 s) still keeps it
  03 `v8_compositor_fx`: no hardcoded home strip script; `strip_output_metadata` uses the skill's own helper and warns LOUDLY on
     stderr when nothing could strip the file
  04 `scripts/vendor/fc_build_fast.py`: no home-folder search (`~/.gemini`, `~/.claude`, `~/.agents`); it resolves the vendored
     `fc_build.py` skill-relatively, honours `CRAFT_HANDOFF_TOOLS_DIR` and warns on a bad env path

Plain asserts with a `__main__` runner: `python3 tests/test_v10_regressions.py`.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

SKILL_ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = SKILL_ROOT / "scripts" / "tools"
VENDOR_DIR = SKILL_ROOT / "scripts" / "vendor"
for _p in (str(SKILL_ROOT / "scripts"), str(TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

PY = sys.executable


def _ff(*args: str) -> None:
    subprocess.run(["ffmpeg", "-y", "-v", "error", *args], check=True, timeout=180, capture_output=True)


def _make_wav(path: Path, dur: float) -> Path:
    _ff("-f", "lavfi", "-i", f"sine=frequency=330:sample_rate=48000:duration={dur}", "-ac", "2", str(path))
    return path


def _tiny_segments(fsc, folder: Path):
    gear = fsc.RenderGear("t", 64, 64, 10, 30, "ultrafast")
    seg = folder / "seg.mp4"
    fsc.pipe_encode_single_plate_fast((np.full((64, 64, 3), 90, np.uint8) for _ in range(20)), seg, gear=gear, threads=1)
    return gear, [seg]


# ---------------------------------------------------------------------------------------------- (1) master needs audio
def test_01_compose_master_refuses_missing_audio() -> None:
    import fast_studio_compositor as fsc

    with tempfile.TemporaryDirectory(prefix="pfd_v10_aud_") as td:
        d = Path(td)
        gear, segs = _tiny_segments(fsc, d)
        missing = d / "no_such_voice.wav"
        for fn in (lambda out: fsc.compose_master_mp4_via_ffmpeg(segs, missing, [], [], out, gear=gear, threads=1),
                   lambda out: fsc.compose_master_depth_sandwich_ffmpeg(segs, missing, [], out, gear=gear, threads=1),
                   lambda out: fsc.compose_master_depth_sandwich_ffmpeg(segs, None, [], out, gear=gear, threads=1)):
            out = d / "master.mp4"
            try:
                fn(out)
            except FileNotFoundError as exc:
                assert "allow_silent" in str(exc), exc
            else:
                raise AssertionError("a missing voice / mix WAV must raise, not write a silent master")
            assert not out.exists(), "no master may be written when the audio is missing"

        silent = d / "silent.mp4"
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            fsc.compose_master_mp4_via_ffmpeg(segs, missing, [], [], silent, gear=gear, threads=1, allow_silent=True)
        assert silent.is_file() and not fsc.probe_video(silent)["has_audio"]
        assert "WARNING" in err.getvalue() and "without audio" in err.getvalue(), err.getvalue()

        wav = _make_wav(d / "voice.wav", 2.0)
        voiced = d / "voiced.mp4"
        fsc.compose_master_mp4_via_ffmpeg(segs, wav, [], [], voiced, gear=gear, threads=1)
        assert fsc.probe_video(voiced)["has_audio"]
    print("[PASS] 01 compose master: missing WAV -> FileNotFoundError (no file); allow_silent=True -> video-only + WARNING; WAV -> audio")


# ---------------------------------------------------------------------------------------------- (2) silence_cut min-keep 0.10
def test_02_silence_cut_min_keep_default() -> None:
    import inspect

    import silence_cut as sc

    assert sc.DEFAULTS["min_keep"] == 0.10, sc.DEFAULTS
    assert inspect.signature(sc.keep_segments).parameters["min_keep"].default == 0.10
    # 0.0-1.0 speech, 1.0-2.0 silence, 2.0-2.07 click (70 ms), 2.07-3.0 silence, 3.0-4.0 speech
    silences = [(1.0, 2.0), (2.07, 3.0)]
    default_segs = sc.keep_segments(silences, 4.0)
    assert not any(a < 2.035 < b for a, b in default_segs), f"a 70 ms click must be dropped at the 0.10 default: {default_segs}"
    floor_segs = sc.keep_segments(silences, 4.0, min_keep=0.03)
    assert any(a < 2.035 < b for a, b in floor_segs), f"--protect-short-words floor (0.03) keeps it: {floor_segs}"
    r = subprocess.run([PY, str(TOOLS_DIR / "silence_cut.py"), "plan", "--help"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=120)
    r_top = subprocess.run([PY, str(TOOLS_DIR / "silence_cut.py"), "--help"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=120)
    text = r.stdout + r_top.stdout
    assert "(default 0.10)" in text and "--protect-short-words" in text and "--whisper-guard" in text, text[-1500:]
    print("[PASS] 02 silence_cut: min-keep default 0.10 s (70 ms click dropped), --protect-short-words / --whisper-guard kept")


# ---------------------------------------------------------------------------------------------- (3) v8 metadata strip
def test_03_v8_strip_metadata_no_home_path_and_loud() -> None:
    import v8_compositor_fx as v8

    src = (TOOLS_DIR / "v8_compositor_fx.py").read_text(encoding="utf-8")
    assert ".gemini" not in src and not hasattr(v8, "DEFAULT_STRIP_SCRIPT"), "no hardcoded ~/.gemini strip script"
    with tempfile.TemporaryDirectory(prefix="pfd_v10_strip_") as td:
        d = Path(td)
        clip = d / "c.mp4"
        _ff("-f", "lavfi", "-i", "testsrc2=size=64x64:rate=10:duration=1", "-c:v", "libx264", "-preset", "ultrafast",
            "-pix_fmt", "yuv420p", "-metadata", "title=SECRET_PROMPT", str(clip))
        method = v8.strip_output_metadata(clip)
        assert method and method != "skipped", method
        tags = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format_tags", "-of", "json", str(clip)],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120).stdout
        assert "SECRET_PROMPT" not in tags, tags

        bad = d / "not_media.mp4"
        bad.write_bytes(b"not a video")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            method = v8.strip_output_metadata(bad)
        assert method == "skipped" and "METADATA NOT STRIPPED" in err.getvalue(), (method, err.getvalue())
    print("[PASS] 03 v8_compositor_fx: shared strip helper (no ~/.gemini path), failure is a LOUD stderr warning")


# ---------------------------------------------------------------------------------------------- (4) fc_build_fast portability
def test_04_fc_build_fast_no_home_fallback() -> None:
    src = (VENDOR_DIR / "fc_build_fast.py").read_text(encoding="utf-8")
    for bad in ("Path.home()", ".gemini", '".claude"', '".agents"'):
        assert bad not in src, f"fc_build_fast.py still searches {bad}"
    env = {k: v for k, v in os.environ.items() if k not in ("CRAFT_HANDOFF_TOOLS_DIR", "PFD_OVS_DIR", "OPA_VIDEO_STUDIO_DIR")}
    with tempfile.TemporaryDirectory(prefix="pfd_v10_fcb_") as td:
        env_home = {**env, "HOME": td}   # an empty home: only skill-relative resolution can work
        r = subprocess.run([PY, str(VENDOR_DIR / "fc_build_fast.py"), "--help"], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=120, env=env_home, cwd=td)
        assert r.returncode == 0 and "--report" in r.stdout, (r.returncode, r.stderr[-800:])
        r2 = subprocess.run([PY, str(VENDOR_DIR / "fc_build_fast.py"), "--help"], capture_output=True, text=True, encoding="utf-8",
                            errors="replace", timeout=120, env={**env_home, "CRAFT_HANDOFF_TOOLS_DIR": str(Path(td) / "nope")}, cwd=td)
        assert r2.returncode == 0 and "CRAFT_HANDOFF_TOOLS_DIR" in r2.stderr and "WARNING" in r2.stderr, r2.stderr[-800:]
    prov = (VENDOR_DIR / "ovs_core" / "PROVENANCE.md").read_text(encoding="utf-8")
    assert "scripts/vendor/fc_build_fast.py" in prov, "the local fork must be recorded in PROVENANCE.md"
    print("[PASS] 04 fc_build_fast: skill-relative fc_build.py, env override warns when wrong, no home fallback, in PROVENANCE")


# ---------------------------------------------------------------------------------------------- (5) vendored hashes
def test_05_provenance_hashes_match() -> None:
    import hashlib
    import re

    root = VENDOR_DIR / "ovs_core"
    rows = re.findall(r"^\| `([^`]+)` \| ([0-9a-f]{64}) \|", (root / "PROVENANCE.md").read_text(encoding="utf-8"), re.M)
    assert rows, "PROVENANCE table not found"
    bad = [rel for rel, digest in rows if hashlib.sha256((root / rel).read_bytes()).hexdigest() != digest]
    assert not bad, f"PROVENANCE sha256 out of date: {bad}"
    print(f"[PASS] 05 PROVENANCE: {len(rows)} vendored sha256 match")


if __name__ == "__main__":
    test_01_compose_master_refuses_missing_audio()
    test_02_silence_cut_min_keep_default()
    test_03_v8_strip_metadata_no_home_path_and_loud()
    test_04_fc_build_fast_no_home_fallback()
    test_05_provenance_hashes_match()
    print("TẤT CẢ ĐẠT (v10.0.1 regressions)")
