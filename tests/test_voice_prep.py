#!/usr/bin/env python3
"""R3a.voice_prep (G3): voice_prep.py closed loop + spec_from_plan --voice.

Negative controls: a pure impulse train -> exit 1 and no WAV (a stale one is removed); an output peak of -3.0 dBFS (outside
[-4.92, -3.08]) is a finding; spec_from_plan without --voice (and without the --no-voice-track waiver) -> exit 2; a --voice WAV
that is not the one voice_prep verified -> exit 2. Positive: pink-noise speech with -0.5 dBFS transients lands in the window
(re-measured here, independently of the report); --no-voice-track writes its waiver into meta.waivers.
"""

from __future__ import annotations

import io
import json
import sys
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _harness  # noqa: E402
import synth_media as sm  # noqa: E402

import numpy as np  # noqa: E402

import spec_from_plan  # noqa: E402
import voice_prep  # noqa: E402


def _quiet(fn, *a):
    err = io.StringIO()
    with redirect_stdout(io.StringIO()), redirect_stderr(err):
        rc = fn(*a)
    return rc, err.getvalue()


def _prep(d: Path, src: Path) -> tuple[int, str, Path, Path]:
    out, rep = d / "voice_prep.wav", d / "voice_prep.json"
    rc, err = _quiet(voice_prep.main, ["--input", str(src), "--out", str(out), "--audio-profile", "studio_14", "--report", str(rep)])
    return rc, err, out, rep


def test_r3a_speech_lands_in_window() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_vp_") as td:
        d = Path(td)
        src = sm.audio(d / "raw.wav", "speech", lufs=-20.0, peak=-0.5, dur=12.0)
        rc, err, out, rep = _prep(d, src)
        assert rc == 0 and out.is_file(), (rc, err)
        m = voice_prep.measure_file(out)
        lo, hi = voice_prep.voice_window()
        assert (lo, hi) == (-4.92, -3.08), (lo, hi)
        assert lo <= m["sample_peak_dbfs"] <= hi, m
        assert abs(m["lufs"] - (-14.2)) <= voice_prep.VOICE_PREP_LUFS_TOL, m
        y = voice_prep.decode(out, None, 2)
        assert int(np.count_nonzero(np.abs(y) >= voice_prep.CLIP_LEVEL)) == 0
        doc = json.loads(rep.read_text(encoding="utf-8"))
        assert doc["ok"] and doc["out_sha256"] == voice_prep.sha256_file(out) and doc["metrics"]["gr_p99_db"] <= 6.0, doc
        assert len(doc["iterations"]) <= voice_prep.VOICE_PREP_MAX_ITERS
    print("[PASS] speech with -0.5 dBFS transients -> peak in [-4.92, -3.08], -14.2 +- 0.4 LUFS, 0 clipped, GR p99 <= 6 dB")


def test_r3a_impulse_train_rejected() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_vp_") as td:
        d = Path(td)
        src = sm.audio(d / "imp.wav", "impulse", peak=-1.0, dur=3.0)
        (d / "voice_prep.wav").write_bytes(b"stale")
        rc, err, out, rep = _prep(d, src)
        assert rc == 1 and not out.exists(), (rc, err)
        doc = json.loads(rep.read_text(encoding="utf-8"))
        assert not doc["ok"] and any(f["rule"] == "R3a.voice_prep" for f in doc["findings"]), doc
    print("[PASS] impulse train -> exit 1, no WAV (stale output removed)")


def test_r3a_check_output_window_edges() -> None:
    win, target = (-4.92, -3.08), -14.2
    ok = {"sample_peak_dbfs": -4.0, "lufs": -14.3, "gr_p99_db": 3.0, "clipped": 0}
    assert voice_prep.check_output(ok, win, target) == []
    for bad in ({"sample_peak_dbfs": -3.0}, {"sample_peak_dbfs": -5.0}, {"lufs": -14.7}, {"gr_p99_db": 6.1}, {"clipped": 1},
                {"lufs": float("-inf")}):
        f = voice_prep.check_output({**ok, **bad}, win, target)
        assert f and all(x.rule == "R3a.voice_prep" and x.severity == "error" for x in f), (bad, f)
    print("[PASS] peak -3.0 / -5.0, LUFS -14.7, GR 6.1 dB, 1 clipped sample, -inf LUFS -> R3a errors")


def test_r3a_missing_input_exit2() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_vp_") as td:
        rc, err, out, _rep = _prep(Path(td), Path(td) / "nope.wav")
        assert rc == 2 and not out.exists(), (rc, err)
    print("[PASS] missing input -> exit 2")


def _sfp_setup(d: Path) -> list[str]:
    aroll = sm.video(d / "media" / "a-roll.mp4", 0.5, 108, 192, 30, lambda i, t: np.full((192, 108), 80, np.uint8))
    (d / "plan.json").write_text(json.dumps({"craft_clips": []}), encoding="utf-8")
    (d / "words.json").write_text(json.dumps([["một", 0.1, 0.3]]), encoding="utf-8")
    return ["--plan", str(d / "plan.json"), "--words", str(d / "words.json"), "--media-dir", str(d / "media"),
            "--aroll", str(aroll), "--out", str(d / "x.craft.json")]


def test_r3a_spec_from_plan_requires_prepared_voice() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_vp_") as td:
        d = Path(td)
        common = _sfp_setup(d)
        rc, err = _quiet(spec_from_plan.main, common)
        assert rc == 2 and "R3a" in err, (rc, err)
        raw = sm.audio(d / "work" / "raw.wav", "speech", lufs=-20.0, peak=-0.5, dur=12.0)
        rc, err, out, rep = _prep(d / "work", raw)
        assert rc == 0, err
        rc, err = _quiet(spec_from_plan.main, common + ["--voice", str(raw)])        # not the verified WAV, no sibling report
        assert rc == 2, (rc, err)
        rc, err = _quiet(spec_from_plan.main, common + ["--voice", str(raw), "--voice-report", str(rep)])
        assert rc == 2 and "sha256" in err, (rc, err)
        rc, err = _quiet(spec_from_plan.main, common + ["--voice", str(out)])
        assert rc == 0, (rc, err)
        spec = json.loads((d / "x.craft.json").read_text(encoding="utf-8"))
        voice = [t for t in spec["tracks"] if t["type"] == "audio"]
        assert voice and Path(voice[0]["clips"][0]["src"]) == out.resolve(), spec["tracks"]
        assert spec["meta"]["voice_prep"]["sha256"] == voice_prep.sha256_file(out) and "waivers" not in spec["meta"], spec["meta"]
    print("[PASS] spec_from_plan: no --voice -> exit 2; unverified WAV -> exit 2; the voice_prep WAV is the VOICE clip")


def test_r3a_no_voice_track_is_a_recorded_waiver() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_vp_") as td:
        d = Path(td)
        rc, err = _quiet(spec_from_plan.main, _sfp_setup(d) + ["--no-voice-track"])
        assert rc == 0, (rc, err)
        w = json.loads((d / "x.craft.json").read_text(encoding="utf-8"))["meta"]["waivers"]
        assert {x["rule"] for x in w} == {"R3a.voice_prep", "R3b.stem_gate_blocking"}, w
        assert all(x["flag"] == "--no-voice-track" and x["tool"] == "spec_from_plan.py" for x in w), w
    print("[PASS] --no-voice-track -> meta.waivers [R3a, R3b] (compile / master_gate see it)")


if __name__ == "__main__":
    raise SystemExit(_harness.main(globals()))
