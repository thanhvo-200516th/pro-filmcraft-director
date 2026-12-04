#!/usr/bin/env python3
"""delivery_checks (G3): R3c.master_loudness, R3d (master re-check), R9a.audio_binding, R9c.mirror_parity on synthetic masters.

The checks are called in-process with a minimal GateContext (the attributes master_gate provides) and the verdict comes from
rules_ledger.verdict, so a disabled check makes every negative control fail.

Negative controls: masters at -20 LUFS / at -14 LUFS with +0.1 dBTP overs / silent / without audio / without a compile summary
(R3c); compile with platform on a Look S spec (R3d); audio from another signal, an older mix.wav, a master 0.4 s short, no audio
(R9a); a .fcproj with one plate swapped for text and one shifted 5 frames, qa_frames of two times swapped, stale qa_frames, and
missing qa_frames (WAIVED, never REJECTED-free) (R9c). Positive: a correct master passes each rule.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _harness  # noqa: E402
import synth_media as sm  # noqa: E402

import cv2  # noqa: E402
import numpy as np  # noqa: E402

import delivery_checks as dc  # noqa: E402
import rules_ledger  # noqa: E402

DUR = 3.0


def _probe(path: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, check=True)
    return json.loads(r.stdout)


def _video(path: Path, dur: float = DUR) -> Path:
    return sm.video(path, dur, 64, 64, 60, lambda i, t: np.full((64, 64), 60 + (i % 50), np.uint8))


def _ctx(d: Path, master: Path, *, mix: Path | None, aroll: Path | None, profile: str = "studio_14", comp_lufs: float | None = None,
         spec_meta: dict | None = None, man: dict | None = None, cs_extra: dict | None = None, frames=None) -> SimpleNamespace:
    cs = {"inputs": {"audio_profile": profile, "spec": str(d / "spec.json")}, "audio_mastering": {"measured_lufs": comp_lufs},
          "outputs": {"mix_wav": str(mix) if mix else str(d / "mix.wav")}, "spec_meta": spec_meta or {}, **(cs_extra or {})}
    manifest = {"audio_src": "mix", "audio_input_sha256": dc.sha256_file(mix) if mix and mix.is_file() else None,
                "aroll_sha256": dc.sha256_file(aroll) if aroll else None, "plates": [], **(man or {})}
    return SimpleNamespace(master=master, master_sha256=dc.sha256_file(master), work=d, track="B", probe=_probe(master),
                           manifest=manifest, summary={"aroll": str(aroll) if aroll else None}, overlays=[], scenes=[],
                           compile_summary=cs, sample_frames=frames or (lambda idx, half=True: {}))


def _exit(findings, waivers=()) -> int:
    return rules_ledger.verdict(list(findings), list(waivers), [])[1]


def _rules(findings) -> set[str]:
    return {f.rule for f in findings}


# ----------------------------------------------------------------------------- R3c
def _overs_wav(path: Path, burst_db: float = 0.1) -> Path:
    """Pink at -14 LUFS plus five 5 ms 1 kHz bursts at `burst_db` dBFS (+0.1: true-peak overs that survive AAC)."""
    base = sm.audio(path.with_name(path.stem + "_body.wav"), "pink", lufs=-14.0, dur=DUR)
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(base), "-f", "f32le", "-ac", "2", "-ar", "48000", "pipe:1"],
                       capture_output=True, timeout=120, check=True)
    x = np.frombuffer(r.stdout, np.float32).reshape(-1, 2).copy()
    n = int(0.005 * 48000)
    burst = (10 ** (burst_db / 20)) * np.sin(2 * np.pi * 1000 * np.arange(n) / 48000)
    for k in range(5):
        i0 = int((k + 0.5) / 5 * x.shape[0])
        x[i0:i0 + n] = burst[:, None]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", "48000", "-ac", "2", "-i", "pipe:0", "-c:a", "pcm_f32le",
                    str(path)], input=x.tobytes(), capture_output=True, timeout=120, check=True)
    return path


def _master_with(d: Path, name: str, **audio_kw) -> tuple[Path, Path]:
    v = _video(d / f"{name}_v.mp4")
    wav = (_overs_wav(d / f"{name}.wav") if audio_kw.pop("overs", False) else
           sm.audio(d / f"{name}.wav", **audio_kw) if audio_kw else None)
    return sm.mux(v, wav, d / f"{name}.mp4"), wav


def test_r3c_correct_master_passes() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_dc_") as td:
        d = Path(td)
        m, wav = _master_with(d, "ok", kind="pink", lufs=-14.0, dur=DUR)
        ctx = _ctx(d, m, mix=wav, aroll=None, comp_lufs=dc.measure_loudness(wav)["lufs"])
        f = dc.check_master_loudness(ctx)
        assert f == [], f
    print("[PASS] -14 LUFS master, TP under -1.2 dBTP, equal to compile's measured_lufs -> no R3c finding")


def test_r3c_loudness_violations_rejected() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_dc_") as td:
        d = Path(td)
        cases = {"quiet": {"kind": "pink", "lufs": -20.0, "dur": DUR}, "overs": {"overs": True},
                 "silent": {"kind": "silence", "dur": DUR}}
        for name, kw in cases.items():
            m, wav = _master_with(d, name, **kw)
            f = dc.check_master_loudness(_ctx(d, m, mix=wav, aroll=None, comp_lufs=-14.0))
            assert "R3c.master_loudness" in _rules(f) and _exit(f) == 1, (name, f)
        m, _ = _master_with(d, "noaudio")
        f = dc.check_master_loudness(_ctx(d, m, mix=None, aroll=None, comp_lufs=-14.0))
        assert _exit(f) == 1 and "no audio stream" in f[0].detail, f
        m, wav = _master_with(d, "nocs", kind="pink", lufs=-14.0, dur=DUR)
        ctx = _ctx(d, m, mix=wav, aroll=None, comp_lufs=-14.0)
        ctx.compile_summary = None
        assert _exit(dc.check_master_loudness(ctx)) == 1
        ctx = _ctx(d, m, mix=wav, aroll=None, comp_lufs=-14.9)
        assert any("compile measured_lufs" in x.detail for x in dc.check_master_loudness(ctx))
    print("[PASS] -20 LUFS, +0.1 dBTP overs, silent, no audio stream, no compile summary, 0.9 LU off compile -> exit 1")


def _measured(master: Path) -> dict:
    return dc.measure_loudness(master)


def test_r3c_true_peak_alone_and_tolerance_edges() -> None:
    """Breach 16 (R3c): the partial weakenings of the loudness check. (a) a master that is exactly on loudness and over the -1.2 dBTP
    ceiling only by its true peak is rejected by the TRUE-PEAK finding alone (a comparison replaced by True turns it into a pass);
    (b) a master 0.7 LU off target (tolerance 0.5) is rejected, a master 0.35 LU off passes, and doubling the tolerance (1.0) would
    pass the first: the proof patches profile_limits and watches the rejection disappear."""
    with tempfile.TemporaryDirectory(prefix="pfd_dc_") as td:
        d = Path(td)
        v = _video(d / "tp_v.mp4")
        wav = _overs_wav(d / "tp.wav", burst_db=-0.9)
        m = sm.mux(v, wav, d / "tp.mp4")
        got = _measured(m)
        assert -1.2 < got["true_peak_dbtp"] < -0.3 and abs(got["lufs"] + 14.0) < 0.45, got      # premise: only the peak is wrong
        f = dc.check_master_loudness(_ctx(d, m, mix=wav, aroll=None, comp_lufs=got["lufs"]))
        assert f and _exit(f) == 1 and all("true peak" in x.detail for x in f), f
        t, tol, ceil = dc.profile_limits("studio_14")
        with _harness.patched("scripts/tools/delivery_checks.py::profile_limits", lambda n: (t, tol, ceil + 1.0)):
            assert dc.check_master_loudness(_ctx(d, m, mix=wav, aroll=None, comp_lufs=got["lufs"])) == [], \
                "premise: a ceiling raised by 1 dB would pass this master"
        for name, lufs, bad in (("off7", -14.4, True), ("off35", -14.05, False), ("hot6", -13.1, True)):
            v = _video(d / f"{name}_v.mp4")
            wav = sm.audio(d / f"{name}.wav", "pink", lufs=lufs, dur=DUR)
            m = sm.mux(v, wav, d / f"{name}.mp4")
            got = _measured(m)
            dev = abs(got["lufs"] - t)
            assert (tol < dev < 2 * tol) if bad else dev < tol - 0.05, (name, got)
            f = dc.check_master_loudness(_ctx(d, m, mix=wav, aroll=None, comp_lufs=got["lufs"]))
            assert bool(f) == bad and (not bad or all("outside" in x.detail for x in f)), (name, got, f)
            if bad:
                with _harness.patched("scripts/tools/delivery_checks.py::profile_limits", lambda n: (t, 2 * tol, ceil)):
                    assert dc.check_master_loudness(_ctx(d, m, mix=wav, aroll=None, comp_lufs=got["lufs"])) == [], \
                        "premise: a doubled tolerance would pass this master"
    print("[PASS] R3c: true peak -0.9 dBTP alone, 0.7 LU low and 0.6 LU high are rejected (a ceiling +1 dB / a doubled tolerance would pass them); 0.35 LU off passes")


def _track_a_ctx(d: Path, master: Path, wav: Path, *, declared: str, spec_lufs: float | None) -> SimpleNamespace:
    ctx = _ctx(d, master, mix=wav, aroll=None, profile=declared, comp_lufs=_measured(master)["lufs"])
    ctx.track = "A"
    (d / "spec.json").write_text(json.dumps({"audio_plan": {"target_lufs": spec_lufs}} if spec_lufs is not None else {}), encoding="utf-8")
    return ctx


def test_r3c_track_a_profile_is_recomputed() -> None:
    """Breach 5: on Track A the loudness profile is studio_14 whatever the producer declares: a -12 LUFS master declared tiktok_loud,
    a -16 LUFS master declared platform, and a -14 LUFS master whose spec asks for -16 (declared studio_14) are all R3c errors; a
    -14.2 spec (podcast preset) and a spec without an audio plan (default -14) pass. Patching the profile back to the declared one
    (the old behaviour) turns the first two into passes."""
    with tempfile.TemporaryDirectory(prefix="pfd_dc_") as td:
        d = Path(td)
        for name, lufs, declared, spec_lufs, bad in (("loud", -12.0, "tiktok_loud", -12.0, True), ("plat", -16.0, "platform", -16.0, True),
                                                      ("lie", -14.0, "studio_14", -16.0, True), ("decl", -14.0, "tiktok_loud", -14.0, True), ("pod", -14.0, "studio_14", -14.2, False),
                                                      ("noplan", -14.0, "studio_14", None, False)):
            m, wav = _master_with(d, name, kind="pink", lufs=lufs, dur=DUR)
            f = dc.check_master_loudness(_track_a_ctx(d, m, wav, declared=declared, spec_lufs=spec_lufs))
            assert bool(f) == bad and (not bad or _exit(f) == 1), (name, f)
            if name in ("loud", "plat"):
                ctx = _track_a_ctx(d, m, wav, declared=declared, spec_lufs=spec_lufs)
                with _harness.patched("scripts/tools/delivery_checks.py::TRACK_A_PROFILE", declared):
                    ctx.track = "A"
                    only = [x for x in dc.check_master_loudness(ctx) if "outside" in x.detail or "compile measured" in x.detail]
                    assert only == [], (name, only)   # premise: the loudness is right for the profile the producer chose
        assert dc.profile_for_target(-14.2) == "studio_14" and dc.profile_for_target(-16.0) == "platform" and dc.profile_for_target(-20) is None
    print("[PASS] R3c Track A: tiktok_loud / platform declarations and a -16 spec behind a studio_14 declaration -> exit 1; -14.2 / no plan pass")


# ----------------------------------------------------------------------------- R3d
def test_r3d_master_recheck() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_dc_") as td:
        d = Path(td)
        m, wav = _master_with(d, "p", kind="pink", lufs=-14.0, dur=1.0)
        bad = dc.check_profile_lock(_ctx(d, m, mix=wav, aroll=None, profile="platform", spec_meta={"look": "S"}))
        assert _rules(bad) == {"R3d.look_s_profile_lock"} and _exit(bad) == 1, bad
        assert dc.check_profile_lock(_ctx(d, m, mix=wav, aroll=None, profile="studio_14", spec_meta={"look": "S"})) == []
    print("[PASS] compile_summary audio_profile platform on a Look S spec -> exit 1; studio_14 -> pass")


# ----------------------------------------------------------------------------- R9a
def _binding_case(d: Path, *, master_audio_seed: int = 7, short: float = 0.0, stale_mix: bool = False,
                  audio: bool = True) -> SimpleNamespace:
    aroll = _video(d / "aroll.mp4")
    mix = sm.audio(d / "mix.wav", "pink", lufs=-14.0, peak=-4.0, dur=DUR, seed=7)
    src = mix if master_audio_seed == 7 else sm.audio(d / "other.wav", "pink", lufs=-14.0, peak=-4.0, dur=DUR, seed=master_audio_seed)
    v = _video(d / "mv.mp4", DUR - short)
    if short:
        src = sm.audio(d / "short.wav", "pink", lufs=-14.0, peak=-4.0, dur=DUR - short, seed=7)
    master = sm.mux(v, src if audio else None, d / "master.mp4")
    ctx = _ctx(d, master, mix=mix, aroll=aroll)
    if stale_mix:
        sm.audio(mix, "pink", lufs=-14.0, peak=-4.0, dur=DUR, seed=8)    # recompiled after the master render
    return ctx


def test_r9a_correct_binding_passes() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_dc_") as td:
        f = dc.check_audio_binding(_binding_case(Path(td)))
        assert f == [], f
    print("[PASS] master from mix.wav, same length as the A-roll -> no R9a finding")


def test_r9a_binding_violations_rejected() -> None:
    for kw, needle in (({"master_audio_seed": 99}, "NCC"), ({"stale_mix": True}, "recompiled"), ({"short": 0.4}, "A-roll"),
                       ({"audio": False}, "no audio stream")):
        with tempfile.TemporaryDirectory(prefix="pfd_dc_") as td:
            f = dc.check_audio_binding(_binding_case(Path(td), **kw))
            assert _exit(f) == 1 and any(needle in x.detail for x in f), (kw, f)
    print("[PASS] other signal (NCC), older mix.wav (sha), 0.4 s short (A-roll), no audio -> exit 1")


# ----------------------------------------------------------------------------- R9c
def _frame(i: int) -> np.ndarray:
    rng = np.random.default_rng(i)
    small = rng.integers(0, 255, (24, 14, 3), dtype=np.uint8)
    return cv2.resize(small, (540, 960), interpolation=cv2.INTER_NEAREST)


def _mirror_case(d: Path, *, swap_text: bool = False, shift_frames: int = 0, swap_qa: bool = False, qa: bool = True,
                 stale_qa: bool = False, stale_fcproj: bool = False) -> SimpleNamespace:
    spec = d / "spec.json"
    spec.write_text("{}", encoding="utf-8")
    t_spec = time.time() - 100
    os.utime(spec, (t_spec, t_spec))
    plates, media, items = [], {}, []
    for k in range(3):
        p = d / "plates" / f"kt_0{k}.mov"
        p.parent.mkdir(exist_ok=True)
        p.write_bytes(f"plate-{k}".encode())
        at, dur = 0.5 + k, 0.6
        plates.append({"id": p.name, "at": at, "dur": dur, "sha256": dc.sha256_file(p)})
        mid = str(10 + k)
        media[mid] = {"id": int(mid), "name": p.name, "kind": {"Media": {"media": {"File": {"path": f"plates/{p.name}"}}}}}
        if swap_text and k == 0:
            media[mid] = {"id": int(mid), "name": "text proxy", "kind": {"Text": {"text": "chữ"}}}
        sh = shift_frames / 30.0 if k == 1 else 0.0
        items.append({"id": 100 + k, "item": int(mid), "name": f"Kinetic {k}", "start": round((at + sh) * dc.TICKS_PER_SECOND),
                      "duration": round(dur * dc.TICKS_PER_SECOND)})
    seq = {"settings": {"frame_rate": {"num": 30, "den": 1}}, "video_tracks": [{"name": "V2", "items": items}], "audio_tracks": []}
    doc = {"project": {"items": {"1": {"id": 1, "name": "seq", "kind": {"Sequence": seq}}, **media}}}
    fc = d / "x.fcproj"
    fc.write_text(json.dumps(doc), encoding="utf-8")
    if stale_fcproj:  # the spec was edited after the .fcproj was written
        os.utime(fc, (t_spec - 30, t_spec - 30))
    started = time.time() - 50
    qa_dir = d / "qa_frames"
    times = [0.8, 1.8, 2.8]
    if qa:
        qa_dir.mkdir()
        for j, t in enumerate(times):
            src_t = times[1 - j] if swap_qa and j < 2 else t
            png = qa_dir / f"t{t:07.2f}.png"
            cv2.imwrite(str(png), cv2.resize(_frame(int(round(src_t * 60))), (1080, 1920), interpolation=cv2.INTER_NEAREST))
            if stale_qa:
                os.utime(png, (t_spec - 10, t_spec - 10))
    import datetime as _dt
    cs = {"inputs": {"audio_profile": "studio_14", "spec": str(spec)},
          "outputs": {"fcproj": str(fc), "qa_frames_dir": str(qa_dir), "mix_wav": str(d / "mix.wav")},
          "started_at": _dt.datetime.fromtimestamp(started, _dt.timezone.utc).isoformat()}
    return SimpleNamespace(master=d / "master.mp4", work=d, track="B", probe={}, manifest={"plates": plates}, summary={},
                           overlays=[{"src": str(d / "plates" / p["id"])} for p in plates], scenes=[], compile_summary=cs,
                           sample_frames=lambda idx, half=True: {i: _frame(i) for i in idx})


def test_r9c_matching_mirror_passes() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_dc_") as td:
        ctx = _mirror_case(Path(td))
        assert dc.check_mirror_parity(ctx) == [] and dc.implicit_waivers(ctx) == []
    print("[PASS] equal (plate sha, t_in, t_out) tuples and qa_frames == master frames -> no R9c finding")


def test_r9c_tuple_parity_rejected() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_dc_") as td:
        f = dc.check_mirror_parity(_mirror_case(Path(td), swap_text=True, shift_frames=5))
        details = " | ".join(x.detail for x in f)
        assert _exit(f) == 1 and "kt_00.mov" in details and "kt_01.mov" in details, details
    print("[PASS] one plate swapped for text + one shifted 5 frames in the .fcproj -> exit 1")


def test_r9c_swapped_qa_frames_rejected() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_dc_") as td:
        f = dc.check_mirror_parity(_mirror_case(Path(td), swap_qa=True))
        assert _exit(f) == 1 and any("SSIM" in x.detail for x in f), f
    with tempfile.TemporaryDirectory(prefix="pfd_dc_") as td:
        f = dc.check_mirror_parity(_mirror_case(Path(td), stale_qa=True))
        assert _exit(f) == 1 and any("older" in x.detail for x in f), f
    print("[PASS] qa_frames of two times swapped (SSIM) / older than the spec -> exit 1")


def test_r9c_fcproj_older_than_spec_rejected() -> None:
    for qa in (True, False):
        with tempfile.TemporaryDirectory(prefix="pfd_dc_") as td:
            ctx = _mirror_case(Path(td), stale_fcproj=True, qa=qa)
            f, w = dc.check_mirror_parity(ctx), dc.implicit_waivers(ctx)
            assert _exit(f) == 1 and any("older than the spec" in x.detail for x in f), (qa, f)
            assert rules_ledger.verdict(f, w, []) == ("REJECTED", 1), (qa, f, w)
    print("[PASS] .fcproj older than the spec -> exit 1 with and without qa_frames (stale mirror)")


def test_r9c_missing_qa_frames_waived_not_verified() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_dc_") as td:
        ctx = _mirror_case(Path(td), qa=False)
        f, w = dc.check_mirror_parity(ctx), dc.implicit_waivers(ctx)
        assert w == [dc.OFFLINE_WAIVER] and rules_ledger.verdict(f, w, []) == ("WAIVED", 3), (f, w)
        approved = [{**dc.OFFLINE_WAIVER, "approved_by": "user", "date": "2026-11-30", "quote": "ok"}]
        assert rules_ledger.verdict(f, w, approved) == ("DONE_WITH_CONCERNS", 0)
    with tempfile.TemporaryDirectory(prefix="pfd_dc_") as td:
        ctx = _mirror_case(Path(td), qa=False, shift_frames=5)
        f, w = dc.check_mirror_parity(ctx), dc.implicit_waivers(ctx)
        assert w == [] and rules_ledger.verdict(f, w, []) == ("REJECTED", 1), (f, w)
    print("[PASS] no qa_frames -> WAIVED 3 (user approval -> exit 0); no qa_frames + tuple mismatch -> REJECTED 1")


def test_r9c_offline_waiver_is_track_b_only() -> None:
    """Real defect (Track A demo): no qa_frames -> the implicit R9c waiver turned a clean Track A master into WAIVED (exit 3), although
    R9c is not a Track A rule. Track A: no implicit waiver. Track B keeps it (negative control: the same ctx as Track B is WAIVED)."""
    with tempfile.TemporaryDirectory(prefix="pfd_dc_") as td:
        ctx = _mirror_case(Path(td), qa=False)
        assert dc.implicit_waivers(ctx) == [dc.OFFLINE_WAIVER], "Track B must keep the offline waiver"
        ctx.track = "A"
        assert dc.implicit_waivers(ctx) == [], "Track A must not get the R9c offline waiver"
        assert rules_ledger.verdict([], dc.implicit_waivers(ctx), []) == ("VERIFIED", 0)
    print("[PASS] R9c offline waiver: Track B only; a clean Track A master is VERIFIED, not WAIVED")


def test_checks_registry() -> None:
    rules = {r for c in dc.CHECKS for r in c.rules}
    assert rules == {"R3c.master_loudness", "R3d.look_s_profile_lock", "R9a.audio_binding", "R9c.mirror_parity"}, rules
    for c in dc.CHECKS:
        for r in c.rules:
            assert set(c.tracks) <= set(rules_ledger.rule(r)["applies_to"]), (r, c.tracks)
    print("[PASS] delivery_checks.CHECKS covers R3c / R3d / R9a / R9c within each rule's applies_to")


if __name__ == "__main__":
    raise SystemExit(_harness.main(globals()))
