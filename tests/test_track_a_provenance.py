#!/usr/bin/env python3
"""Track A provenance and content binding (G1 / G3; breaches 2 - 7 of the second attack): the compiler authenticates the master it
made (manifest `track`, compile_summary.json with the master / spec / A-roll / mix sha256s, report), master_gate re-hashes every
link, R3c recomputes the audio profile from the hashed spec, R9a binds the A-roll by content, and look_s_render has no path that
skips the R1d placement or records a bare warning.

Mutation-kill style: each content layer is proven to be the one that rejects its case (the case turns REJECT -> PASS when only that
layer is weakened by patching its internals), so a partial weakening (one layer dropped, one sample, a doubled tolerance) fails a
test, not only the removal of the whole check. All media is synthesized (tests/track_a_synth.py).
"""

from __future__ import annotations

import ast
import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _harness  # noqa: E402
import track_a_synth as ta  # noqa: E402

import delivery_checks as dc  # noqa: E402
import master_gate  # noqa: E402
import render_manifest  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "scripts" / "tools"


def _gate(master: Path, work: Path, aroll: Path | None = None, *extra: str) -> tuple[int, dict]:
    argv = ["--master", str(master), "--work", str(work), *extra] + (["--aroll", str(aroll)] if aroll else [])
    with contextlib.redirect_stdout(io.StringIO()) as buf:
        code = master_gate.main(argv)
    return code, json.loads(buf.getvalue())


def _rules(doc: dict) -> set[str]:
    return {f["rule"] for f in doc.get("findings", []) if f.get("severity") != "advisory"}


def _edit(path: Path, **changes) -> None:
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc.update(changes)
    path.write_text(json.dumps(doc), encoding="utf-8")


# ============================================================================================ provenance (breach 2, 3, 4)
def test_forged_track_a_provenance_exit2() -> None:
    """Breach 2: a master copied next to a hand-written compile report (no manifest sidecar, no summary hash chain) is exit 2, and a
    summary / report / spec / mix that does not belong to this exact master is exit 2; the genuine out dir verifies."""
    master, work, aroll = ta.build("prov")
    code, doc = _gate(master, work, aroll)
    assert code == 0 and doc["verdict"] == "VERIFIED", (code, doc.get("error"), doc.get("findings"))
    sidecar = render_manifest.sidecar_path(master)
    side_txt, cs_txt = sidecar.read_text(encoding="utf-8"), (work / "compile_summary.json").read_text(encoding="utf-8")
    sidecar.unlink()
    (work / "compile_summary.json").unlink()
    code, doc = _gate(master, work, aroll)
    assert code == 2 and "no render manifest" in doc.get("error", ""), (code, doc.get("error"))
    sidecar.write_text(side_txt, encoding="utf-8")
    (work / "compile_summary.json").write_text(cs_txt, encoding="utf-8")
    cs = json.loads(cs_txt)
    spec_p, mix_p = Path(cs["inputs"]["spec"]), Path(cs["outputs"]["mix_wav"])
    spec_b, mix_b = spec_p.read_bytes(), mix_p.read_bytes()
    for what, edit in (("summary of another master", lambda: _edit(work / "compile_summary.json", master_sha256="0" * 64)),
                       ("spec edited after the compile", lambda: Path(cs["inputs"]["spec"]).write_text("{}", encoding="utf-8")),
                       ("mix.wav recompiled", lambda: Path(cs["outputs"]["mix_wav"]).write_bytes(b"x"))):
        edit()
        code, doc = _gate(master, work, aroll)
        assert code == 2, (what, code, doc.get("error"), doc.get("findings"))
        (work / "compile_summary.json").write_text(cs_txt, encoding="utf-8")
        spec_p.write_bytes(spec_b)
        mix_p.write_bytes(mix_b)
    with open(master, "ab") as fh:
        fh.write(b"\0")
    code, doc = _gate(master, work, aroll)
    assert code == 2 and "sha256 mismatch" in doc.get("error", ""), (code, doc.get("error"))
    print("[PASS] breach 2: report-only forgery, another master's summary, edited spec, recompiled mix, edited master -> exit 2")


def test_report_must_be_ok_and_name_the_master() -> None:
    """Breach 4: the compile report must be ok, name this master and carry its sha256; each missing condition alone is exit 2."""
    master, work, aroll = ta.build("rep")
    rp = work / "compile_report_v95.json"
    good = rp.read_text(encoding="utf-8")
    for what, change in (("ok false", {"ok": False}), ("another master", {"master_mp4": str(work / "Other.mp4")}),
                         ("another sha256", {"master_sha256": "1" * 64}), ("ok missing", {"ok": None})):
        _edit(rp, **change)
        code, doc = _gate(master, work, aroll)
        assert code == 2 and "report" in doc.get("error", ""), (what, code, doc.get("error"))
        rp.write_text(good, encoding="utf-8")
    code, _ = _gate(master, work, aroll)
    assert code == 0
    print("[PASS] breach 4: report ok=false / other master / other sha256 / no ok -> exit 2 each")


def test_track_derivation_conflicts_exit2() -> None:
    """Breach 3: the track is derived manifest > summary > report and every record must agree. A Look S master (manifest B) with a
    stray Track A report, a Track A master with a Look S render_summary, a report alone and an unknown track are all errors; neither
    the order of the sources nor a leftover file can pick the lighter Track A rule set."""
    with tempfile.TemporaryDirectory(prefix="pfd_trk_") as td:
        d = Path(td)
        m = d / "m.mp4"
        m.write_bytes(b"video")
        (d / "gate").mkdir()
        side = render_manifest.sidecar_path(m)

        def manifest(track):
            side.write_text(json.dumps({"track": track} if track else {}), encoding="utf-8")

        def attempt():
            try:
                return master_gate.derive_track(m, d)
            except master_gate.InputError as exc:
                return f"ERR {exc}"
        report = d / "compile_report_v95.json"
        summary = d / "gate" / "render_summary.json"
        manifest("B")
        assert attempt() == "B"
        report.write_text(json.dumps({"ok": True, "track": "A"}), encoding="utf-8")
        assert attempt().startswith("ERR") and "disagree" in attempt(), "Look S master + stray Track A report"
        report.write_text(json.dumps({"ok": True}), encoding="utf-8")        # a legacy report (no track) means A
        assert "disagree" in attempt(), "legacy report is Track A"
        report.unlink()
        manifest("A")
        summary.write_text("{}", encoding="utf-8")
        assert "disagree" in attempt(), "Track A manifest + Look S render_summary"
        summary.unlink()
        assert attempt() == "A"
        manifest(None)                                                            # a legacy manifest without track is B
        assert attempt() == "B"
        manifest("C")
        assert attempt().startswith("ERR"), "unknown track"
        side.unlink()
        report.write_text(json.dumps({"ok": True, "track": "A"}), encoding="utf-8")
        assert attempt().startswith("ERR") and "no render manifest" in attempt(), "a report alone derives nothing"
    print("[PASS] breach 3: B + stray A report, A + B summary, report alone, unknown track -> InputError; legacy manifest = B")


def test_track_a_master_gated_as_b_is_exit2() -> None:
    """--track B on a Track A master is exit 2 (the track is an assertion, never a choice)."""
    master, work, aroll = ta.build("asrt")
    code, doc = _gate(master, work, aroll, "--track", "B")
    assert code == 2 and "Track A master" in doc.get("error", ""), (code, doc.get("error"))
    print("[PASS] --track B on a Track A master -> exit 2")


# ============================================================================================ profile (breach 5)
def test_track_a_profile_recomputed_from_spec() -> None:
    """Breach 5: a Track A master is a -14 LUFS broadcast master. A producer-chosen tiktok_loud (-12 LUFS) or platform (-16 LUFS)
    profile, or a studio_14 declaration over a spec whose audio plan asks for -16, is rejected with R3c."""
    for lufs, spec_lufs in ((-12.0, -12.0), (-16.0, -16.0)):
        master, work, aroll = ta.build(f"prof{int(lufs)}", lufs=lufs, spec_lufs=spec_lufs)
        declared = json.loads((work / "compile_summary.json").read_text(encoding="utf-8"))["inputs"]["audio_profile"]
        assert declared != "studio_14", declared
        code, doc = _gate(master, work, aroll)
        assert code == 1 and "R3c.master_loudness" in _rules(doc), (lufs, code, doc.get("error"), doc.get("findings"))
    master, work, aroll = ta.build("profdecl", lufs=-14.0, spec_lufs=-16.0)   # a -14 master whose spec asks for -16, summary lies
    _edit(work / "compile_summary.json", inputs={**json.loads((work / "compile_summary.json").read_text(encoding="utf-8"))["inputs"],
                                                 "audio_profile": "studio_14"})
    code, doc = _gate(master, work, aroll)
    f = [x for x in doc["findings"] if x["rule"] == "R3c.master_loudness"]
    assert code == 1 and any("spec asks for" in x["detail"] for x in f), (code, doc.get("findings"))
    print("[PASS] breach 5: -12 / -16 LUFS profiles and a studio_14 declaration over a -16 spec -> R3c exit 1")


# ============================================================================================ A-roll by content (breach 6)
def _verdict_with(master, work, aroll) -> tuple[int, set[str]]:
    code, doc = _gate(master, work, aroll)
    return code, _rules(doc)


def test_aroll_bound_by_content() -> None:
    """Breach 6: an unrelated clip of the same length cannot stand in for the A-roll. (a) named at the gate: exit 2 (it is not what the
    compile used); (b) written into a consistent compile record: R3 / R9a exit 1 because the voice and the frames are not the master's.
    Each layer is proven to be the rejecting one by weakening only that layer (the case then passes), and the partial cases (the
    voice replaced for half the length, the picture right for the first sample / for all but two samples) are rejected too."""
    master, work, aroll = ta.build("cnt_ok")
    assert _verdict_with(master, work, aroll) == (0, set())
    black_m, black_w, black = ta.build("cnt_black", mode="black")
    code, doc = _gate(master, work, black)
    assert code == 2 and "neither the A-roll nor the input" in doc.get("error", ""), (code, doc.get("error"))
    code, rules = _verdict_with(black_m, black_w, black)
    assert code == 1 and rules == {"R9a.audio_binding"}, (code, rules)
    with _harness.patched("scripts/tools/delivery_checks.py::ssim_gray", lambda a, b: 1.0):
        assert _verdict_with(black_m, black_w, black) == (0, set()), "frames layer weakened: the black clip must pass (it is the only layer)"
    # voice layer
    ov_m, ov_w, _ = ta.build("cnt_otherv", mode="other_video")
    code, rules = _verdict_with(ov_m, ov_w, ov_w / "aroll.mp4")
    assert code == 1 and rules == {"R9a.audio_binding"}, ("another picture, same voice", code, rules)
    oa_m, oa_w, oa = ta.build("cnt_othera", mode="other_audio", aroll_seed=99)
    code, rules = _verdict_with(oa_m, oa_w, oa)
    assert code == 1 and rules == {"R9a.audio_binding"}, ("same picture, another voice", code, rules)
    with _harness.patched("scripts/tools/delivery_checks.py::max_ncc_fast", lambda a, b, lag: 1.0):
        assert _verdict_with(oa_m, oa_w, oa) == (0, set()), "voice layer weakened: the other-voice clip must pass (it is the only layer)"
    ha_m, ha_w, ha = ta.build("cnt_halfa", mode="half_audio", aroll_seed=99)
    code, rules = _verdict_with(ha_m, ha_w, ha)
    assert code == 1 and rules == {"R9a.audio_binding"}, ("voice replaced for the second half", code, rules)
    # picture partially right
    for mode, n_black in (("cut_0.4", 4), ("cut_1.1", 2)):
        pm, pw, pa = ta.build(f"cnt_{mode}", mode=mode)
        code, rules = _verdict_with(pm, pw, pa)
        assert code == 1 and rules == {"R9a.audio_binding"}, (mode, code, rules)
        doc = _gate(pm, pw, pa)[1]
        assert f"{n_black} of {dc.AROLL_FRAME_SAMPLES} master frames" in " ".join(f["detail"] for f in doc["findings"]), doc["findings"]
    print("[PASS] breach 6: black / other picture / other voice / half voice / first-sample-only / two-black-samples A-roll -> R9a")


def test_aroll_content_thresholds_not_loosened() -> None:
    """The Track A content thresholds are new (no ledger entry yet): pin them here so a loosened value (a half-correlated voice, a
    nearly black picture passing) is red; the half-replaced voice and the black clip sit between the loosened and the pinned value."""
    assert dc.AROLL_VOICE_NCC_MIN >= 0.85 and dc.AROLL_FRAME_SSIM_MIN >= 0.5 and dc.AROLL_FRAME_SAMPLES >= 5, \
        (dc.AROLL_VOICE_NCC_MIN, dc.AROLL_FRAME_SSIM_MIN, dc.AROLL_FRAME_SAMPLES)
    print("[PASS] AROLL_VOICE_NCC_MIN >= 0.85, AROLL_FRAME_SSIM_MIN >= 0.5, AROLL_FRAME_SAMPLES >= 5")


PAPER = ((0.5, 1.2),)     # white-card scene over the master's 2nd and 3rd sample times (0.6 s, 1.0 s of 0.2 / 0.6 / 1.0 / 1.4 / 1.8 s)


def test_aroll_binding_survives_white_card_scenes() -> None:
    """Positive control (demo REJECT R9a: 2 of 5 samples fell on white polarity-flip scenes, SSIM 0.10 / 0.09 although the master is
    made from that A-roll). The white-card frames are not samples: two informative times of the pool replace them, so the master
    VERIFIES. Mutation-kill: with the paper test disabled the same master is REJECTED by R9a alone (the exclusion is the layer that
    passes it, not a loosened SSIM); a master that is paper in 3 of 5 sample times still gets 5 informative samples."""
    master, work, aroll = ta.build("pap_ok", paper=PAPER)
    assert _verdict_with(master, work, aroll) == (0, set()), _gate(master, work, aroll)[1].get("findings")
    with _harness.patched("scripts/tools/delivery_checks.py::_is_paper", lambda g: False):
        code, rules = _verdict_with(master, work, aroll)
        assert code == 1 and rules == {"R9a.audio_binding"}, ("paper test disabled: the demo failure must come back", code, rules)
    got = dc._informative_samples(type("C", (), {"sample_frames": lambda self, idx, half=True: {
        i: (__import__("numpy").full((96, 54, 3), 246, "uint8") if 30 <= i < 100 else ta.pattern(i, "a")[::20, ::20][:96, :54, None].repeat(3, 2))
        for i in idx}})(), 2.0)
    assert len(got) == dc.AROLL_FRAME_SAMPLES and all(not (0.5 <= t < 1.2) for t, _ in got), [t for t, _ in got]
    print("[PASS] R9a: a master with white-card scenes at 2 of 5 sample times is VERIFIED (paper frames replaced from other times); "
          "with the paper test disabled it is REJECTED")


def test_aroll_paper_frames_do_not_hide_another_picture() -> None:
    """Negative controls: white-card scenes never excuse another A-roll. An unrelated black clip named as the A-roll, another
    picture with the master's voice, and the master's picture over another voice all still REJECT when the master has white-card
    scenes. Mutation-kill: with no replacement pool (AROLL_SAMPLE_POOL = 5, the paper frames are merely dropped) the other-picture
    master falls to 'voice only' and PASSES, so the pool is the layer that rejects it; a master that is paper nearly everywhere
    is bound by its voice alone, reported as an advisory finding, and rejected when the voice is not the A-roll's."""
    bm, bw, black = ta.build("pap_black", paper=PAPER, mode="black")
    code, rules = _verdict_with(bm, bw, black)
    assert code == 1 and rules == {"R9a.audio_binding"}, ("black A-roll", code, rules)
    ov_m, ov_w, ov_a = ta.build("pap_otherv", paper=PAPER, mode="other_video")
    code, rules = _verdict_with(ov_m, ov_w, ov_a)
    assert code == 1 and rules == {"R9a.audio_binding"}, ("another picture, same voice", code, rules)
    doc = _gate(ov_m, ov_w, ov_a)[1]
    assert f"{dc.AROLL_FRAME_SAMPLES} of {dc.AROLL_FRAME_SAMPLES} master frames" in " ".join(f["detail"] for f in doc["findings"]), doc["findings"]
    with _harness.patched("scripts/tools/delivery_checks.py::AROLL_SAMPLE_POOL", dc.AROLL_FRAME_SAMPLES):
        assert _verdict_with(ov_m, ov_w, ov_a) == (0, set()), "no replacement pool: the other picture must pass (the pool is the layer)"
    oa_m, oa_w, oa = ta.build("pap_othera", paper=PAPER, mode="other_audio", aroll_seed=99)
    code, rules = _verdict_with(oa_m, oa_w, oa)
    assert code == 1 and rules == {"R9a.audio_binding"}, ("same picture, another voice", code, rules)
    am, aw, aa = ta.build("pap_all", paper=((0.1, 2.0),))
    code, doc = _gate(am, aw, aa)
    adv = [f for f in doc["findings"] if f["rule"] == "R9a.audio_binding" and f["severity"] == "advisory"]
    assert code == 0 and len(adv) == 1 and "voice (NCC) alone" in adv[0]["detail"], (code, doc["findings"])
    am2, aw2, aa2 = ta.build("pap_all_av", paper=((0.1, 2.0),), mode="other_audio", aroll_seed=99)
    assert _verdict_with(am2, aw2, aa2) == (1, {"R9a.audio_binding"}), "paper everywhere does not excuse another voice"
    print("[PASS] R9a: black clip / other picture / other voice still REJECT with white-card scenes; no pool -> the other picture "
          "passes (mutation-kill); an all-paper master is voice-bound with an advisory finding")


def test_aroll_paper_measure_not_loosened() -> None:
    """The paper measure is a threshold: a frame is paper only when most of it is bright; an A-roll frame (dark studio, or a person
    on a bright wall) is never paper, and a frame is not excused by a few bright pixels."""
    import numpy as np
    assert dc.AROLL_PAPER_LUMA >= 180 and dc.AROLL_PAPER_SHARE >= 0.6 and dc.AROLL_SAMPLE_POOL >= 3 * dc.AROLL_FRAME_SAMPLES, \
        (dc.AROLL_PAPER_LUMA, dc.AROLL_PAPER_SHARE, dc.AROLL_SAMPLE_POOL)
    card = ta.paper_card()[::20, ::20]
    assert dc._is_paper(card), "the white-card scene of the compiler is paper"
    wall = np.full((96, 54), 215, np.uint8)
    wall[20:90, 10:44] = 60                                  # a person covering ~40 % of a bright wall
    assert not dc._is_paper(wall) and not dc._is_paper(np.full((96, 54), 20, np.uint8)) and not dc._is_paper(ta.pattern(0, "a")[::20, ::20])
    print("[PASS] R9a paper measure: the white card is paper; a person on a bright wall, a dark studio and a black frame are not")


def test_aroll_arg_must_be_the_compile_input() -> None:
    """The A-roll the caller names must be what the compile used: its own post-roughcut A-roll or the raw input; a recompiled
    summary pointing at another file fails the sha256 chain."""
    master, work, aroll = ta.build("argchk", input_is_aroll=False)
    code, _ = _gate(master, work, aroll)
    assert code == 0, "the compile's own A-roll is accepted by hash"
    other = ta.sm.mux(ta.sm.video(work / "o.mp4", ta.DUR, 64, 64, 30, lambda i, t: ta.np.full((64, 64), 90, ta.np.uint8)), None, work / "other.mp4")
    code, doc = _gate(master, work, other)
    assert code == 2, (code, doc.get("error"))
    print("[PASS] --aroll must be the compile's A-roll or input (sha256), else exit 2")


# ============================================================================================ entrypoints / look_s_render (breach 7)
def _env_reads(tree: ast.AST) -> list[int]:
    out = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Attribute) and n.attr in ("environ", "getenv") and isinstance(n.value, ast.Name) and n.value.id == "os":
            out.append(n.lineno)
        if isinstance(n, ast.Name) and n.id in ("environ", "getenv"):
            out.append(n.lineno)
    return out


def place_text_problems(src: str) -> list[str]:
    """R1d placement of look_s_render may never be skipped: `_place_text` is called, and no condition, loop, try or conditional
    expression around the call, and no environment read anywhere but the declared RVM model path, can skip it."""
    tree = ast.parse(src)
    parent = {id(c): n for n in ast.walk(tree) for c in ast.iter_child_nodes(n)}
    probs: list[str] = []
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "_place_text"]
    if not calls:
        probs.append("no _place_text(...) call: overlays are no longer placed against occupancy (R1d)")
    for call in calls:
        n = parent.get(id(call))
        while n is not None and not isinstance(n, (ast.FunctionDef, ast.Module)):
            test = getattr(n, "test", None)
            if isinstance(n, (ast.If, ast.While, ast.IfExp)):
                names = {x.id for x in ast.walk(test) if isinstance(x, ast.Name)} | {x.attr for x in ast.walk(test) if isinstance(x, ast.Attribute)}
                if _env_reads(test) or names - {"no_text"}:
                    probs.append(f"line {call.lineno}: _place_text is guarded by {sorted(names)} (line {n.lineno})")
            n = parent.get(id(n))
    for ln in _env_reads(tree):
        seg = src.splitlines()[ln - 1]
        if "RVM_ENV" not in seg:
            probs.append(f"line {ln}: environment read `{seg.strip()}` (only the RVM model path may be read from the environment)")
    return probs


def test_place_text_unskippable_and_no_env_switch() -> None:
    """Breach 7: no environment variable (PFD_DRAFT-style, any name) can skip the R1d placement of look_s_render, and the only
    guard on the call is the `no_text` parameter (a plan-only analysis helper, never the master path)."""
    src = (TOOLS / "look_s_render.py").read_text(encoding="utf-8")
    assert place_text_problems(src) == [], place_text_problems(src)
    mutated = src.replace("overlays, moved, staged = _place_text(", "overlays, moved, staged = (overlays, [], []) if os.environ.get('PFD_DRAFT') "
                          "else _place_text(")
    assert mutated != src and place_text_problems(mutated), "an env skip of _place_text must be reported"
    mutated = src.replace("    if not no_text:", "    if not no_text and not os.environ.get('PFD_DRAFT'):")
    assert mutated != src and place_text_problems(mutated), "an env guard on the placement block must be reported"
    mutated = src.replace("overlays, moved, staged = _place_text(scenes, overlays, hooks, None if no_stage else refit)", "pass")
    assert place_text_problems(mutated), "dropping the call must be reported"
    print("[PASS] breach 7: _place_text is unconditional (no env / flag guard), the only env read is the RVM model path")


def test_gate_modules_read_no_environment() -> None:
    """M3: the gate and its Track A provenance writer read nothing from the environment (no os.environ / getenv at all), so no
    variable of any name can change a rule outcome in master_gate / delivery_checks / render_manifest."""
    for rel in ("master_gate.py", "delivery_checks.py", "render_manifest.py"):
        tree = ast.parse((TOOLS / rel).read_text(encoding="utf-8"))
        assert _env_reads(tree) == [], f"{rel}: environment read at line(s) {_env_reads(tree)}"
    mutated = ast.parse((TOOLS / "master_gate.py").read_text(encoding="utf-8") + "\nimport os\nX = os.environ.get('PFD_DRAFT')\n")
    assert _env_reads(mutated), "the scan must see an os.environ read"
    print("[PASS] master_gate / delivery_checks / render_manifest read no environment variable")


def bare_warning_problems(src: str) -> list[str]:
    """Every append / extend on a `warnings` list (a name, an attribute or a ["warnings"] subscript) is either built by
    rules_ledger.report or carries an `# M2: diagnostic <reason>` mark on its line or the line above."""
    lines = src.splitlines()
    probs: list[str] = []
    for n in ast.walk(ast.parse(src)):
        if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("append", "extend")):
            continue
        v = n.func.value
        sink = (v.id if isinstance(v, ast.Name) else v.attr if isinstance(v, ast.Attribute) else
                v.slice.value if isinstance(v, ast.Subscript) and isinstance(v.slice, ast.Constant) else "")
        if not str(sink).endswith("warnings"):
            continue
        text = "\n".join(lines[max(0, n.lineno - 2):n.end_lineno])
        if "# M2: diagnostic" in text or "rules_ledger.report(" in text:
            continue
        probs.append(f"look_s_render.py:{n.lineno}: bare warning on `{sink}` (route through rules_ledger.report or mark `# M2: diagnostic <reason>`)")
    return probs


def test_look_s_render_no_bare_warnings() -> None:
    """The 4 bare warnings of look_s_render (subscript / extend sinks the name-based M2 scan misses) are routed through
    rules_ledger.report or marked as diagnostics; a new bare one is reported."""
    src = (TOOLS / "look_s_render.py").read_text(encoding="utf-8")
    assert bare_warning_problems(src) == [], bare_warning_problems(src)
    marks = ("        # M2: diagnostic: the reuse is waived by --allow-broll-reuse", "        # M2: diagnostic: --no-voice-guard is a ledger waiver",
             "        # M2: diagnostic: merges the segment workers' own render notes", "        # M2: diagnostic: render note only; master_gate")
    for a, b in ((m, "        # ") for m in marks):
        assert a in src, a[:60]
        assert bare_warning_problems(src.replace(a, b)), f"reverting {a[:50]!r} must be reported"
    print("[PASS] look_s_render: its 4 warnings go through rules_ledger.report or are marked diagnostics; a bare one is reported")


def _calls_unconditionally(src: str, attr: str) -> bool:
    """`master_gate.<attr>(...)` is called, and no if / while / try / conditional expression around the call reads a name that is
    not a plain parsed argument (an env switch)."""
    tree = ast.parse(src)
    parent = {id(c): n for n in ast.walk(tree) for c in ast.iter_child_nodes(n)}
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == attr
             and isinstance(n.func.value, ast.Name) and n.func.value.id == "master_gate"]
    for call in calls:
        n = parent.get(id(call))
        while n is not None:
            if isinstance(n, (ast.If, ast.While, ast.IfExp)) and _env_reads(n.test):
                return False
            n = parent.get(id(n))
    return bool(calls)


def test_track_a_entrypoints_reach_master_gate() -> None:
    """Breach 2 / M4: scene_graph_compiler.main and auto_dviet_director.main write the Track A provenance and gate the master
    (master_gate.finalize_track_a), unconditionally, and return the gate's exit code; run_director.sh runs master_gate too."""
    for rel, via in (("scene_graph_compiler.py", "gate_track_a"), ("auto_dviet_director.py", "main")):
        src = (TOOLS / rel).read_text(encoding="utf-8")
        assert _calls_unconditionally(src, "finalize_track_a"), f"{rel}: master_gate.finalize_track_a is missing or behind an env switch"
        assert not _calls_unconditionally(src.replace("master_gate.finalize_track_a(", "print("), "finalize_track_a")
        assert "return gate_track_a(res, args)" in src or "return gate_rc" in src, f"{rel}: main must return the gate's exit code"
    sh = (ROOT / "scripts" / "run_director.sh").read_text(encoding="utf-8")
    assert "master_gate.py" in sh and "--track A" in sh
    print("[PASS] scene_graph_compiler / auto_dviet_director gate their master (finalize_track_a) and return its exit code")


if __name__ == "__main__":
    raise SystemExit(_harness.main(globals()))
