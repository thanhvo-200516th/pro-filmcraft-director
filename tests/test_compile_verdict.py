#!/usr/bin/env python3
"""compile_and_verify verdict (G3): M2 compile side, R3b.stem_gate_blocking, R3d.look_s_profile_lock, M3 compile side.

Negative controls: voice_peak FAIL under studio_14 -> REJECTED exit 1; post-AAC TP -0.8 / -0.9 dBTP -> exit 1; LUFS -inf ->
exit 1; an audio_levels SKIP of a present role -> exit 1; no stem verdicts / no classified role -> exit 1; a real voice stem at
-1.5 dBFS through audio_levels check -> exit 1; FACE_ROOM / PLATE_TEXT_PROXY -> exit 1; a Look S spec compiled with
--audio-profile platform -> exit 2; --hook-gates / --preview / --hook-mask -> exit 2. Positive: clean audio -> VERIFIED exit 0;
the same voice_peak under platform -> advisory only (exit 0); a spec waiver -> WAIVED 3, approved by the user -> exit 0.
"""

from __future__ import annotations

import io
import json
import math
import re
import subprocess
import sys
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _harness  # noqa: E402
import synth_media as sm  # noqa: E402

import compile_and_verify as cv  # noqa: E402
import master_gate  # noqa: E402
import rules_ledger  # noqa: E402

PASS_ITEMS = [{"id": k, "status": "PASS", "value": -4.0, "rule": "x"}
              for k in ("master_lufs", "true_peak", "voice_peak", "sfx_peak", "bgm_below_voice", "speech_floor")]
GOOD_EBUR = {"lufs": -14.0, "true_peak_dbtp": -1.5}
ROLES = {"voice", "bgm", "sfx"}


def _items(**status) -> list[dict]:
    return [{**it, **({"status": status[it["id"]][0], "value": status[it["id"]][1]} if it["id"] in status else {})}
            for it in PASS_ITEMS]


def _gate(items=None, ebur=None, aac=-1.6, profile="studio_14", strict=False, roles=None, track=True):
    return cv.evaluate_audio_gate(PASS_ITEMS if items is None else items, GOOD_EBUR if ebur is None else ebur, aac, profile,
                                  strict, audio_roles=ROLES if roles is None else roles, audio_track_present=track)


def _exit(findings, waivers=()) -> int:
    return cv.compile_verdict(list(findings), list(waivers))[1]


def test_r3b_clean_audio_verified() -> None:
    f = _gate()
    assert f == [] and cv.compile_verdict(f, []) == ("VERIFIED", 0), f
    print("[PASS] clean stems / LUFS / TP / post-AAC -> VERIFIED exit 0")


def test_r3b_voice_peak_studio14_rejected() -> None:
    f = _gate(_items(voice_peak=("FAIL", -1.5)))
    assert [x.rule for x in f] == ["R3b.stem_gate_blocking"] and f[0].severity == "error" and "voice_prep.py" in f[0].detail, f
    assert _exit(f) == 1
    print("[PASS] voice_peak FAIL -1.5 dBFS under studio_14 -> REJECTED exit 1 (Fix names voice_prep.py)")


def test_r3b_voice_peak_platform_advisory() -> None:
    f = _gate(_items(voice_peak=("FAIL", -1.5)), ebur={"lufs": -16.0, "true_peak_dbtp": -1.6}, profile="platform")
    assert f and all(x.severity == "advisory" for x in f), f
    assert cv.compile_verdict(f, []) == ("DONE_WITH_CONCERNS", 0)
    f = _gate(_items(voice_peak=("FAIL", -1.5)), ebur={"lufs": -16.0, "true_peak_dbtp": -1.6}, profile="platform", strict=True)
    assert _exit(f) == 1, f
    print("[PASS] the same voice_peak under platform -> advisory only (exit 0); with --strict-rules -> exit 1")


def test_r3b_post_aac_true_peak_rejected() -> None:
    for tp in (-0.9, -0.8):
        f = _gate(aac=tp)
        assert f and f[0].rule == "R3b.stem_gate_blocking" and "post-AAC" in f[0].detail and _exit(f) == 1, (tp, f)
    f = _gate(aac=None)
    assert _exit(f) == 1, f
    print("[PASS] post-AAC TP -0.9 / -0.8 dBTP (ceiling -1.2) or unmeasured -> exit 1")


def test_r3b_non_finite_lufs_rejected() -> None:
    f = _gate(ebur={"lufs": -math.inf, "true_peak_dbtp": -math.inf})
    assert _exit(f) == 1 and any("not finite" in x.detail for x in f), f
    print("[PASS] LUFS -inf -> exit 1 (v10.0.1 passed it with dev=0.0)")


def test_r3b_skip_and_empty_roles_rejected() -> None:
    f = _gate(_items(voice_peak=("SKIP", None)))
    assert _exit(f) == 1 and "SKIP" in f[0].detail, f
    assert _gate(_items(bgm_below_voice=("SKIP", None), speech_floor=("SKIP", None)), roles={"voice", "sfx"}) == []
    assert _exit(_gate(items=[])) == 1
    assert _exit(_gate(roles=set(), items=[])) == 1
    assert _exit(_gate(ebur={"lufs": -14.0, "true_peak_dbtp": -0.5})) == 1
    print("[PASS] SKIP of a present role, no verdicts, empty audio_roles with an audio track, PCM TP over -> exit 1; "
          "SKIP of an absent role is not applicable")


def test_r3b_real_hot_voice_stem_rejected() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_cv_") as td:
        d = Path(td)
        voice = sm.audio(d / "voice.wav", "speech", lufs=-16.0, peak=-1.5, dur=4.0)
        rules = cv.build_effective_rules(d, -14.0, "studio_14")
        r = subprocess.run([sys.executable, str(cv.AUDIO_LEVELS_PY), "check", str(voice), "--voice", str(voice), "--rules", str(rules)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, check=False)
        items = json.loads(re.search(r"(\[\s*\{.*\}\s*\])\s*$", r.stdout, re.S).group(1))
        vp = next(i for i in items if i["id"] == "voice_peak")
        assert vp["status"] == "FAIL", vp
        f = _gate(items, roles={"voice"})
        assert any(x.rule == "R3b.stem_gate_blocking" and "voice_peak" in x.detail for x in f) and _exit(f) == 1, f
    print("[PASS] a real voice stem at -1.5 dBFS peak -> audio_levels voice_peak FAIL -> exit 1")


def test_m2_visual_text_findings_rejected() -> None:
    vis = {"face_room_warnings": [{"clip": "t1", "at": 3.0, "band": "eyes", "overlap_px": 40, "fix": "move"}],
           "plate_text_proxies": [{"clip": "t2", "at": 5.0, "plate": "/x/kt_02.mov"}],
           "safe_zone_warnings": [{"clip": "t3", "at": 7.0, "violation": "y0=120", "fix": "move"}]}
    rows = cv.visual_rigor_findings(vis)
    assert [(f.rule, code) for f, code, _ in rows] == [("R1a.text_clear_exact", "SAFE_ZONE"), ("R1b.text_clear_measured", "FACE_ROOM"),
                                                        ("R9b.ink_reconciliation", "PLATE_TEXT_PROXY")], rows
    for f, _code, _fix in rows:
        assert f.severity == "error" and _exit([f]) == 1, f
    assert cv.visual_rigor_findings({}) == []
    print("[PASS] FACE_ROOM -> R1b, PLATE_TEXT_PROXY -> R9b, SAFE_ZONE -> R1a: each REJECTED exit 1 (v10.0.1: exit 0)")


def test_m3_waiver_outcomes() -> None:
    w = [{"rule": "R3b.stem_gate_blocking", "flag": "--no-voice-track", "tool": "spec_from_plan.py"}]
    f = _gate(_items(voice_peak=("FAIL", -1.5)))
    assert cv.compile_verdict(f, w) == ("WAIVED", 3)
    with tempfile.TemporaryDirectory(prefix="pfd_cv_") as td:
        (Path(td) / "waivers.json").write_text(json.dumps([{**w[0], "approved_by": "user", "date": "2026-11-30",
                                                            "quote": "ok, no voice track for this cut"}]), encoding="utf-8")
        assert cv.compile_verdict(f, w, Path(td)) == ("DONE_WITH_CONCERNS", 0)
    src = Path(cv.__file__).read_text(encoding="utf-8")
    assert "--allow-skip" not in src and "concerns.append" not in src
    print("[PASS] waiver in use -> WAIVED 3; user-approved -> DONE_WITH_CONCERNS 0; no hardcoded audio_levels --allow-skip")


def _main(argv: list[str]) -> tuple[int, str]:
    err = io.StringIO()
    with redirect_stdout(io.StringIO()), redirect_stderr(err):
        try:
            rc = cv.main(argv)
        except SystemExit as exc:
            rc = int(exc.code or 0)
    return rc, err.getvalue()


def test_r3d_look_s_platform_exit2() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_cv_") as td:
        d = Path(td)
        spec = d / "x.craft.json"
        spec.write_text(json.dumps({"name": "x", "fps": 60, "duration": 1.0, "width": 1080, "height": 1920, "tracks": [],
                                    "meta": {"look": "S", "audio_profile_required": "studio_14"}}), encoding="utf-8")
        rc, err = _main(["--spec", str(spec), "--out", str(d / "x.fcproj"), "--work", str(d / "work"), "--audio-profile", "platform"])
        assert rc == 2 and "R3d" in err, (rc, err[-600:])
        summ = json.loads((d / "work" / "compile_summary.json").read_text(encoding="utf-8"))
        assert summ["compile_verdict"] == "REJECTED" and summ["exit"] == 2 and summ["pending_master_gate"] is True, summ
    assert cv.check_profile_lock({"look": "S"}, "studio_14") == [] and cv.check_profile_lock({}, "platform") == []
    print("[PASS] Look S spec with --audio-profile platform -> exit 2; studio_14 / non-Look-S pass the lock")


def test_r4a_hook_flags_moved_to_master_gate() -> None:
    base = ["--spec", "a.json", "--out", "b.fcproj", "--work", "w"]
    for extra in (["--hook-gates"], ["--preview", "p.mp4"], ["--hook-mask=0,0,1,1"]):
        rc, err = _main(base + extra)
        assert rc == 2 and "moved to master_gate (R4a)" in err, (extra, rc, err[-300:])
    print("[PASS] --hook-gates / --preview / --hook-mask -> exit 2 'moved to master_gate (R4a)'")


def _real_main(d: Path, tracks: list[dict], *extra: str, dur: float = 6.0) -> tuple[int, dict]:
    """The real compile main, in-process, on a synthetic Look S spec: (exit code, compile_summary.json)."""
    spec = {"name": "x", "fps": 30, "duration": dur, "width": 1080, "height": 1920,
            "meta": {"look": "S", "audio_profile_required": "studio_14"}, "tracks": tracks}
    (d / "x.craft.json").write_text(json.dumps(spec), encoding="utf-8")
    rc, _err = _main(["--spec", str(d / "x.craft.json"), "--out", str(d / "x.fcproj"), "--work", str(d / "work"),
                      "--audio-profile", "studio_14", *extra])
    return rc, json.loads((d / "work" / "compile_summary.json").read_text(encoding="utf-8"))


def _a_roll(d: Path, dur: float) -> dict:
    import numpy as np
    vid = sm.video(d / "a.mp4", dur, 270, 480, 30, lambda i, t: np.full((480, 270, 3), 90, "uint8"))
    return {"type": "video", "name": "V1", "clips": [{"at": 0, "dur": dur, "name": "a", "src": str(vid)}]}


def test_main_hot_voice_stem_rejected() -> None:
    """R3b through the real main: a hot voice stem must make compile exit 1 with an R3b finding (mutation `[] and
    evaluate_audio_gate(...)` at the call site turns this red)."""
    with tempfile.TemporaryDirectory(prefix="pfd_cvm_") as td:
        d = Path(td)
        voice = sm.audio(d / "voice.wav", "speech", lufs=-16.0, peak=-1.5, dur=2.0)
        rc, summ = _real_main(d, [_a_roll(d, 2.0), {"type": "audio", "name": "Giong",
                                                    "clips": [{"name": "voice", "src": str(voice), "at": 0, "dur": 2.0}]}],
                              dur=2.0)
        rules = {f["rule"] for f in summ["findings"]}
        assert rc == 1 and summ["compile_verdict"] == "REJECTED" and "R3b.stem_gate_blocking" in rules, (rc, summ["compile_verdict"], rules)
    print("[PASS] real main: hot voice stem -> R3b finding aggregated through rules_ledger -> REJECTED exit 1")


def test_main_plate_text_outside_safe_zone_rejected() -> None:
    """R1a Gate 5 through the real main (tier full): a text clip whose ink is above SAFE_ZONE y0=140 must exit 1 with R1a (mutation
    `vis_findings = []` turns this red). The audio gate is stubbed to [] so only the visual path decides."""
    with tempfile.TemporaryDirectory(prefix="pfd_cvm_") as td:
        d = Path(td)
        text = {"type": "text", "name": "V3 - Text", "clips": [
            {"name": "T", "text": "xin chao", "font": "Be Vietnam Pro", "size": 60, "position": [540, 60], "at": 0.2, "dur": 1.0}]}
        with _harness.patched("scripts/tools/compile_and_verify.py::evaluate_audio_gate", lambda *a, **k: []):
            rc, summ = _real_main(d, [_a_roll(d, 6.0), text], "--tier", "full")
        rows = [f for f in summ["findings"] if f["rule"] == "R1a.text_clear_exact"]
        assert rc == 1 and rows and "SAFE_ZONE" in rows[0]["detail"] and summ["compile_verdict"] == "REJECTED", (rc, summ["findings"])
    print("[PASS] real main: text outside SAFE_ZONE -> R1a finding through rules_ledger -> REJECTED exit 1")


def test_r9b_fast_tier_deferral_covered_by_master_gate() -> None:
    """Breach 22: the fast tier skips Gate 5, so the three rules it defers must be enforced, and provably can fail, in master_gate."""
    vis = {"safe_zone_warnings": [{"clip": "a", "at": 1.0, "violation": "y0=1"}],
           "face_room_warnings": [{"clip": "b", "at": 1.0, "band": "eyes", "overlap_px": 1}],
           "plate_text_proxies": [{"clip": "c", "at": 1.0, "plate": "/x/kt.mov"}]}
    gate5 = {f.rule for f, _c, _x in cv.visual_rigor_findings(vis)}
    assert gate5 == set(cv.VISUAL_RIGOR_DEFERRED_RULES), (gate5, cv.VISUAL_RIGOR_DEFERRED_RULES)
    master_rules = {r for c in master_gate.load_checks("B") for r in c.rules}
    assert gate5 <= master_rules, gate5 - master_rules
    fast = next(f for f in rules_ledger.load()["flags"] if f["tool"] == "compile_and_verify.py" and f["flag"] == "--tier fast")
    assert fast["kind"] == "non_waiver" and "master_gate" in fast["reason"], fast
    for rid in sorted(gate5):
        rule = rules_ledger.rule(rid)
        node = next(n for n in rule["negative_controls"] if n.startswith("tests/test_render_checks.py::"))
        syms = [s for s in rule["enforced_by"] if "render_checks.py" in s]
        assert _harness.run(node)["status"] == "PASS", (rid, node)
        assert _harness.run_disabled(node, syms)["status"] == "FAIL", (rid, node, "control passes with the master check disabled")
    print("[PASS] fast tier defers R1a / R1b / R9b: master_gate loads them for track B and their controls fail when disabled")


def test_fast_tier_summary_declares_deferral() -> None:
    src = Path(cv.__file__).read_text(encoding="utf-8")
    assert '"deferred_to_master_gate": list(VISUAL_RIGOR_DEFERRED_RULES)' in src
    print("[PASS] compile summary names the rules the fast tier hands to master_gate")


if __name__ == "__main__":
    raise SystemExit(_harness.main(globals()))
