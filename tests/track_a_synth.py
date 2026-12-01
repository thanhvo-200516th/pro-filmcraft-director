"""Synthetic Track A out dirs (a master as scene_graph_compiler / auto_dviet_director leave it) for test_master_gate and
test_track_a_provenance. Every file is made at runtime; the provenance is written by the real writer
(render_manifest.write_track_a), so a test tampers with the same files master_gate re-hashes.

build(name, ...) -> (master, work, aroll). `aroll` is the clip the compile used; `mode` says what that clip is:
  same        the master's own picture (ungraded) and voice
  black       an unrelated black clip of the same length (breach 6)
  other_audio the master's picture with another voice
  other_video another picture with the master's voice
  cut_<s>     the master's picture for the first <s> seconds, black afterwards (cut_0.4: a first-sample-only check would pass it;
              cut_1.1: exactly two of the five sampled frames are black, a doubled tolerance would pass it)
  half_audio  the master's voice for the first half, another voice for the second half (a whole-length NCC check rejects it)
`paper=((t0, t1), ...)` replaces the MASTER's picture inside each window by a white-card scene (the compiler's white polarity flip:
paper at gray 212 with ink bands over 12.5 % of the rows), so those frames carry no A-roll picture; the A-roll clip is unchanged.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _harness  # noqa: E402,F401  (puts scripts/ and scripts/tools/ on sys.path)
import synth_media as sm  # noqa: E402

import render_manifest  # noqa: E402

W, H, FPS, DUR = 1080, 1920, 60, 2.0
_GRID = np.mgrid[0:H, 0:W].astype(np.float32)
_IMG: dict[tuple, np.ndarray] = {}


def pattern(i: int, kind: str = "a", grade: int = 0) -> np.ndarray:
    """A textured gray picture that changes every 6 frames (10 distinct images per second); kind b is another picture."""
    key = (i // 6, kind, grade)
    if key not in _IMG:
        yy, xx = _GRID
        k = i // 6
        if kind == "a":
            f = 90 + 50 * np.sin((xx + 40 * k) / 70.0) * np.cos(yy / 160.0) + 40 * (((xx - 540) / 260) ** 2 + ((yy - 820) / 330) ** 2 < 1)
        else:
            f = 90 + 60 * np.sin((yy + 70 * k) / 33.0) + 30 * np.sign(np.sin(xx / 25.0))
        _IMG[key] = np.clip(f + grade, 16, 235).astype(np.uint8)
    return _IMG[key]


_SHARED: dict[float, tuple[Path, Path]] = {}


def paper_card() -> np.ndarray:
    """A white-card scene frame: paper (gray 212) with 12.5 % of its rows covered by ink bands (gray 70; darker ink rings below Y 16 after x264), as flash_presets.WHITE_CARD_BASE_LEVEL."""
    if "paper" not in _IMG:
        f = np.full((H, W), 212, np.uint8)
        f[((np.arange(H) // 64) % 8 == 3)[:, None].repeat(W, 1)] = 70      # ink bands: 12.5 % of the rows
        _IMG["paper"] = f
    return _IMG["paper"]


def build(name: str = "ok", lufs: float = -14.0, level_fn=None, spec_lufs: float | None = -14.0, mode: str = "same",
          aroll_seed: int = 7, input_is_aroll: bool = True, paper: tuple = ()) -> tuple[Path, Path, Path]:
    """level_fn(i) -> flat luma for frame i (flash / legal-range controls) or None for the textured picture."""
    d = Path(tempfile.mkdtemp(prefix=f"pfd_ta_{name}_"))
    if level_fn is None and paper:
        mframes = lambda i, t: paper_card() if any(a <= i / FPS < b for a, b in paper) else pattern(i, "a", grade=8)   # noqa: E731
    elif level_fn is None:
        mframes = lambda i, t: pattern(i, "a", grade=8)   # noqa: E731  (graded like the compile's V1)
    else:
        mframes = lambda i, t: np.full((H, W), int(level_fn(i)), np.uint8)   # noqa: E731
    master, wav = d / "Master_v95_60fps.mp4", d / "mix_src.wav"
    if level_fn is None and not paper and lufs in _SHARED:    # the textured master is the same for every A-roll variant: encode it once
        shutil.copy2(_SHARED[lufs][0], master)
        shutil.copy2(_SHARED[lufs][1], wav)
    else:
        v = sm.video(d / "v.mp4", DUR, W, H, FPS, mframes)
        sm.audio(wav, "pink", lufs=lufs, dur=DUR, seed=7)
        sm.mux(v, wav, master)
        if level_fn is None and not paper:
            _SHARED[lufs] = (d / "Master_shared.mp4", d / "mix_shared.wav")
            shutil.copy2(master, _SHARED[lufs][0])
            shutil.copy2(wav, _SHARED[lufs][1])
    cut = float(mode[4:]) if mode.startswith("cut_") else None
    if cut is not None:
        mode = "same"
    if level_fn is None:
        picture = {"same": lambda i, t: pattern(int(round(t * FPS)), "a"), "other_audio": lambda i, t: pattern(int(round(t * FPS)), "a"),
                   "other_video": lambda i, t: pattern(int(round(t * FPS)), "b"), "black": lambda i, t: np.full((H, W), 16, np.uint8),
                   "half_audio": lambda i, t: pattern(int(round(t * FPS)), "a")}[mode]
        if cut is not None:
            same = picture
            picture = lambda i, t: same(i, t) if t < cut else np.full((H, W), 16, np.uint8)   # noqa: E731
    else:
        picture = {"black": lambda i, t: np.full((H, W), 16, np.uint8)}.get(mode, mframes)
    av = sm.video(d / "av.mp4", DUR, W, H, 30, picture)
    voice = sm.audio(d / "voice.wav", "pink", lufs=lufs, dur=DUR, seed=aroll_seed if mode == "other_audio" else 7)
    if mode == "half_audio":
        other = sm.audio(d / "voice_b.wav", "pink", lufs=lufs, dur=DUR, seed=aroll_seed)
        sm._ffmpeg(["-y", "-i", str(voice), "-i", str(other), "-filter_complex",
                    f"[0:a]atrim=0:{DUR / 2},asetpts=PTS-STARTPTS[a];[1:a]atrim={DUR / 2}:{DUR},asetpts=PTS-STARTPTS[b];[a][b]concat=n=2:v=0:a=1",
                    str(d / "voice_half.wav")])
        voice = d / "voice_half.wav"
    aroll = sm.mux(av, voice, d / "aroll.mp4")
    spec = d / "scene_graph.v9.json"
    spec.write_text(json.dumps({"audio_plan": {"target_lufs": spec_lufs, "true_peak_dbtp": -1.2}} if spec_lufs is not None else {}),
                    encoding="utf-8")
    render_manifest.write_track_a(master, d, tool="scene_graph_compiler.py", spec=spec, mix_wav=wav, aroll=aroll,
                                  input_path=aroll if input_is_aroll else None, gear="master", width=W, height=H, fps=FPS, waivers=[])
    return master, d, aroll

