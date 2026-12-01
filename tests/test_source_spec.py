#!/usr/bin/env python3
"""R11b.source_spec (G3): the A-roll and every B-roll need a short side >= 1080 px after rotation and >= 59.94 fps.

Negative controls: a 720x1280@30 A-roll -> probe_and_align exit 2; a project folder whose B-roll is 1280x720@30 -> exit 2;
1080x1920@30, 720x1280@60 and an unknown size are findings. Positive: 1080x1920@60 -> exit 0; 59.94 fps and a landscape
1920x1080 source pass; alpha plates are not sources.
"""

from __future__ import annotations

import io
import sys
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _harness  # noqa: E402
import synth_media as sm  # noqa: E402

import numpy as np  # noqa: E402

import probe_and_align as pa  # noqa: E402


def _clip(path: Path, w: int, h: int, fps: float, dur: float = 0.4) -> Path:
    return sm.video(path, dur, w, h, fps, lambda i, t: np.full((h, w), 40 + (i * 7) % 150, np.uint8))


def _main(argv: list[str]) -> tuple[int, str]:
    err = io.StringIO()
    with redirect_stdout(io.StringIO()), redirect_stderr(err):
        rc = pa.main(argv)
    return rc, err.getvalue()


def test_r11b_thresholds() -> None:
    assert (pa.SOURCE_MIN_SHORT_SIDE, pa.SOURCE_MIN_FPS) == (1080, 59.94)
    for w, h, fps in ((1080, 1920, 60.0), (1080, 1920, 60000 / 1001), (1920, 1080, 59.94), (2160, 3840, 60.0)):
        assert pa.source_spec_findings("ok", w, h, fps) == [], (w, h, fps)
    for w, h, fps in ((1080, 1920, 30.0), (720, 1280, 60.0), (1080, 1920, 59.9), (0, 0, 60.0), (1080, 1920, None)):
        f = pa.source_spec_findings("bad", w, h, fps)
        assert [x.rule for x in f] == ["R11b.source_spec"] and f[0].severity == "error", (w, h, fps, f)
    assert not pa._is_source_video("plates/kt_01.mov", {"has_video": True, "video_codec": "prores", "pix_fmt": "yuva444p10le"})
    print("[PASS] 1080p / 59.94 fps pass; 30 fps, 720p, 59.9 fps, unknown size / fps -> R11b error; alpha plates are not sources")


def test_r11b_low_spec_aroll_exit2() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_src_") as td:
        d = Path(td)
        v = _clip(d / "aroll.mp4", 720, 1280, 30)
        rc, err = _main(["--input", str(v), "--work", str(d / "work"), "--skip-whisper", "--tier", "fast"])
        assert rc == 2 and "R11b.source_spec" in err and "720x1280" in err, (rc, err[-500:])
    print("[PASS] 720x1280@30 A-roll -> probe_and_align exit 2")


def test_r11b_low_spec_broll_exit2() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_src_") as td:
        d = Path(td) / "bundle"
        _clip(d / "a-roll.mp4", 1080, 1920, 60)
        _clip(d / "b-roll_1.mp4", 1280, 720, 30)
        rc, err = _main(["--input", str(d), "--work", str(Path(td) / "work"), "--skip-whisper", "--tier", "fast"])
        assert rc == 2 and "b-roll_1.mp4" in err, (rc, err[-500:])
    print("[PASS] project folder with a 1280x720@30 B-roll -> exit 2")


def test_r11b_full_spec_aroll_ok() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_src_") as td:
        d = Path(td)
        v = _clip(d / "aroll.mp4", 1080, 1920, 60)
        rc, err = _main(["--input", str(v), "--work", str(d / "work"), "--skip-whisper", "--tier", "fast"])
        assert rc == 0, (rc, err[-500:])
    print("[PASS] 1080x1920@60 A-roll -> exit 0")


def _info(w: int, h: int, fps: float, pix_fmt: str, codec: str = "h264") -> dict:
    return {"has_video": True, "w": w, "h": h, "fps_num": fps, "pix_fmt": pix_fmt, "video_codec": codec}


def _raises_r11b(probed: dict) -> bool:
    try:
        pa.raise_on_source_spec(probed)
    except pa.ProbeMediaError as exc:
        return "R11b.source_spec" in str(exc)
    return False


def test_r11b_mutation_kill_alpha_and_paths() -> None:
    """Partial weakenings: an alpha pix_fmt hides a source, a 'broll' path is excluded, the plate exemption is widened."""
    low = (640, 360, 24.0)
    for pix in ("yuva420p", "yuva444p10le", "rgba", "argb", "gbrap", "ya8", "yuv420p"):
        assert _raises_r11b({"b-roll/clip.mp4": _info(*low, pix)}), pix
    for key in ("broll/clip.mp4", "b-roll_1.mp4", "assets/BROLL/x.mov", "b_roll/clip.webm", "B-Roll/y.mkv", "plates_b/clip.mov", "clip.mov"):
        assert _raises_r11b({key: _info(*low, "yuv420p")}), key
        assert _raises_r11b({key: _info(*low, "yuva420p")}), key
        assert _raises_r11b({key: _info(*low, "yuva444p10le", "prores")}), key   # plate codec outside a plates/ directory
    for codec in ("h264", "vp9", "hevc"):   # plates/ directory but not the plate codec
        assert _raises_r11b({"plates/x.mov": _info(*low, "yuva444p10le", codec)}), codec
    assert _raises_r11b({"plates/x.mov": _info(*low, "yuva420p", "prores")}), "plate dir + non-plate pix_fmt"
    assert _raises_r11b({"plates/x.mp4": _info(*low, "yuva444p10le", "prores")}), "plate dir + .mp4"
    assert not _raises_r11b({"plates/x.mov": _info(*low, "yuva444p10le", "prores")}), "a real ProRes 4444 plate is not a source"
    assert not _raises_r11b({"work/plates/x.mov": _info(900, 300, 60.0, "argb", "qtrle")}), "a qtrle plate is not a source"
    print("[PASS] R11b: any alpha pix_fmt / any path (broll, b-roll, plates_b) / non-plate codec is still a source; only a ProRes / qtrle "
          "plate under plates/ is exempt")


def test_r11b_alpha_pix_fmt_broll_exit2() -> None:
    """End to end: a 640x360@24 yuva444p10le .mov B-roll in a project folder -> probe_and_align exit 2."""
    with tempfile.TemporaryDirectory(prefix="pfd_src_") as td:
        d = Path(td) / "bundle"
        _clip(d / "a-roll.mp4", 1080, 1920, 60)
        al = d / "broll" / "alpha_clip.mov"
        al.parent.mkdir(parents=True)
        sm._ffmpeg(["-y", "-f", "lavfi", "-i", "color=c=gray:s=640x360:r=24:d=0.5,format=yuva444p10le", "-c:v", "prores_ks",
                    "-profile:v", "4444", "-pix_fmt", "yuva444p10le", "-an", str(al)])
        rc, err = _main(["--input", str(d), "--work", str(Path(td) / "work"), "--skip-whisper", "--tier", "fast"])
        assert rc == 2 and "alpha_clip.mov" in err, (rc, err[-500:])
    print("[PASS] 640x360@24 yuva444p10le B-roll in broll/ -> exit 2")


if __name__ == "__main__":
    raise SystemExit(_harness.main(globals()))
