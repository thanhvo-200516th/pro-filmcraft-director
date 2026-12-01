#!/usr/bin/env python3
"""Rules ledger tests (SPEC 1.0). Phase 0: ledger schema, the frozen rules_ledger / gate_api interfaces, and M1 completeness.

M1 is red by design until Phase 2 fills every rule's enforced_by and controls. Phase 1 adds the static meta rules M3 / M4 / M5 /
M6 / M7 (scripts/tools/meta_checks.py): `test_*_ctrl_*` nodes are ledger controls on temp trees, `test_*_repo_*` nodes run the
same checks on this skill.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "tests"))
import _harness  # noqa: E402

import gate_api as ga  # noqa: E402
import meta_checks as mc  # noqa: E402
import rules_ledger as rl  # noqa: E402

# SPEC section 1: removing a rule needs a changelog line and a version bump, so the id set is pinned here
SPEC_RULE_IDS = (
    "M1.ledger_complete", "M2.verdict_severity", "M3.waivers", "M4.delivery_chokepoint", "M5.threshold_pin",
    "M6.no_silent_skip", "M7.runner", "M8.gate_fail_closed", "R6.hygiene_ratchet", "G0.binding", "G0.fidelity", "G0.budget",
    "R1a.text_clear_exact", "R1b.text_clear_measured", "R1c.behind_subject_occlusion", "R1d.text_safe_plan",
    "R2a.contrast_rendered", "R2b.polarity_derived", "R3a.voice_prep", "R3b.stem_gate_blocking", "R3c.master_loudness",
    "R3d.look_s_profile_lock", "R4a.hook_motion_master", "R4b.flash_master", "R5a.broll_plan_preflight", "R5b.broll_rendered",
    "R7a.skill_structure", "R7b.version_sync", "R7c.cli_doc_parity", "R7d.recipe_single_source", "R7e.render_manifest_contract",
    "R8a.fonts_manifest_resolves", "R8b.rendered_fonts_declared", "R9a.audio_binding", "R9b.ink_reconciliation",
    "R9c.mirror_parity", "R10a.matte_source_islands", "R10b.matte_edge_jitter", "R10c.card_edges_specks", "R11a.luma_legal",
    "R11b.source_spec",
)


def _raises(exc: type[BaseException], fn, *a, **k) -> bool:
    try:
        fn(*a, **k)
    except exc:
        return True
    return False


def _f(rule: str, sev: str = "error") -> ga.Finding:
    return ga.Finding(rule=rule, severity=sev, detail="x")


def test_ledger_schema_and_ids() -> None:
    doc = rl.load()
    ids = [r["id"] for r in doc["rules"]]
    assert sorted(ids) == sorted(SPEC_RULE_IDS), sorted(set(ids) ^ set(SPEC_RULE_IDS))
    assert len(doc["_sha256"]) == 64 and doc["sampling"]["product_hz"] == 4
    assert all(r["status"] != "waived" for r in doc["rules"])
    doc2 = rl.load()
    doc2["rules"].clear()
    assert rl.load()["rules"], "load() returns a private copy"
    with tempfile.TemporaryDirectory() as td:
        bad = json.loads(rl.LEDGER_PATH.read_text(encoding="utf-8"))
        bad["rules"][0]["status"] = "waived"
        bad["rules"][1]["id"] = bad["rules"][2]["id"]
        p = Path(td) / "ledger.json"
        p.write_text(json.dumps(bad), encoding="utf-8")
        raised = ""
        try:
            rl.load(p)
        except ga.InputError as exc:
            raised = str(exc)
        assert raised and "waived" in raised and "duplicate id" in raised, raised
    print(f"[PASS] ledger: {len(ids)} rules = SPEC section 1, sha256 attached, private copies, a 'waived' status / duplicate id "
          "is rejected")


def test_report_and_raise() -> None:
    assert _raises(KeyError, rl.report, "R99.nope", True, "x"), "unknown id must raise KeyError even when ok"
    assert rl.report("R1a.text_clear_exact", True, "ok") is None
    f = rl.report("R1a.text_clear_exact", False, "ink in PiP", t=1.5, bbox=[1, 2, 3, 4], value=12.0)
    assert f == ga.Finding("R1a.text_clear_exact", "error", "ink in PiP", t=1.5, value=12.0, bbox=(1, 2, 3, 4))
    assert rl.report("R2a.contrast_rendered", False, "small word 3.6", severity="advisory").severity == "advisory"
    for bad_kw in ({"severity": "advisory"}, {"colour": 1}):
        assert _raises((ValueError, TypeError), rl.report, "R1a.text_clear_exact", False, "x", **bad_kw), bad_kw
    assert rl.report("M8.internal_error", False, "check raised").rule == "M8.internal_error"
    rl.raise_if_error([None, _f("R2a.contrast_rendered", "advisory")])
    try:
        rl.raise_if_error([None, _f("R4b.flash_master"), _f("R11a.luma_legal")])
        raise AssertionError("an error finding must raise RuleViolation")
    except ga.RuleViolation as exc:
        assert exc.finding.rule == "R4b.flash_master" and len(exc.findings) == 2
    print("[PASS] report: unknown id -> KeyError, ok -> None, ledger severity, advisory only where advisory_when exists, "
          "M8.internal_error resolves; raise_if_error -> RuleViolation")


def test_verdict_matrix() -> None:
    w = [{"rule": "R5b.broll_rendered", "flag": "--allow-broll-reuse", "tool": "look_s_render.py"}]
    ok = [{"rule": "R5b.broll_rendered", "flag": "--allow-broll-reuse", "approved_by": "user", "date": "2026-11-30", "quote": "q"}]
    cases = [
        (([], [], []), ("VERIFIED", 0)),
        (([None], [], []), ("VERIFIED", 0)),
        (([_f("R2a.contrast_rendered", "advisory")], [], []), ("DONE_WITH_CONCERNS", 0)),
        (([_f("R1a.text_clear_exact")], [], []), ("REJECTED", 1)),
        (([_f("R1a.text_clear_exact", "warning")], [], []), ("REJECTED", 1)),
        (([_f("R5b.broll_rendered")], w, []), ("WAIVED", 3)),
        (([], w, []), ("WAIVED", 3)),
        (([_f("R5b.broll_rendered")], w, ok), ("DONE_WITH_CONCERNS", 0)),
        (([], w, ok), ("DONE_WITH_CONCERNS", 0)),
        (([_f("R5b.broll_rendered"), _f("R1a.text_clear_exact")], w, ok), ("REJECTED", 1)),
        (([_f("R5b.broll_rendered")], [], ok), ("REJECTED", 1)),
    ]
    for args, want in cases:
        assert rl.verdict(*args) == want, (args, rl.verdict(*args), want)
    assert (ga.EXIT_OK, ga.EXIT_REJECTED, ga.EXIT_INPUT, ga.EXIT_WAIVED) == (0, 1, 2, 3)
    print(f"[PASS] verdict: {len(cases)} cases (unwaived error -> REJECTED 1, unapproved waiver -> WAIVED 3, approved -> "
          "DONE_WITH_CONCERNS 0, unknown severity counts as error)")


def test_waivers() -> None:
    ns = argparse.Namespace(allow_broll_reuse=True, no_broll_artifact_scan=False, no_hook_motion=False,
                            no_product_safe_text=False, no_stage_fallback=False, no_voice_guard=False)
    got = rl.collect_waivers("scripts/tools/look_s_render.py", ns)
    assert got == [{"rule": "R5a.broll_plan_preflight", "flag": "--allow-broll-reuse", "tool": "look_s_render.py"},
                   {"rule": "R5b.broll_rendered", "flag": "--allow-broll-reuse", "tool": "look_s_render.py"}], got
    assert rl.collect_waivers("compile_and_verify", argparse.Namespace(c8_guard=False, tier="fast")) == []
    assert _raises(KeyError, rl.collect_waivers, "look_s_render.py", argparse.Namespace(allow_broll_reuse=False)), \
        "a ledger flag with no argparse dest must raise"
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "waivers.json"
        assert rl.load_approved_waivers(p) == []
        good = {"rule": "R5b.broll_rendered", "flag": "--allow-broll-reuse", "approved_by": "user", "date": "2026-11-30",
                "quote": "ok dùng lại"}
        p.write_text(json.dumps([good]), encoding="utf-8")
        assert rl.load_approved_waivers(p) == [good]
        for bad in ({"quote": ""}, {"approved_by": "agent"}, {"date": "30/11/2026"}, {"rule": "R1a.text_clear_exact"}):
            p.write_text(json.dumps([{**good, **bad}]), encoding="utf-8")
            assert _raises(ga.InputError, rl.load_approved_waivers, p), f"{bad} must raise InputError"
    print("[PASS] waivers: collect_waivers maps flags in use to ledger rules (non-waivers ignored, unknown dest -> KeyError); "
          "waivers.json without quote / user approval / ISO date / matching flag -> InputError")


# ----------------------------------------------------------------------------- M1
_M1_TOOL = """
LIMIT = 5


def check_x(v):
    return ["over"] if v > LIMIT else []
"""

_M1_TEST = """
import _pfd_m1_tool as tool


def test_neg():
    assert tool.check_x(9), "9 > LIMIT must be caught"
    print("[PASS] caught")


def test_pos():
    assert not tool.check_x(1)
    print("[PASS] clean")


def test_neg_unbound():
    assert 9 > 5
    print("[PASS] never calls the gate")
"""


def _m1_rule(rid: str, tool: Path, test: Path, sym: str = "check_x", neg: str = "test_neg", value: int = 5) -> dict:
    return {"id": rid, "statement": "s", "severity": "error", "measured_on": "static_code", "applies_to": ["B"],
            "owner_group": "G4", "status": "active",
            "thresholds": [{"name": f"LIMIT_{rid[:2]}", "value": value, "mirror": f"{tool}::LIMIT"}],
            "enforced_by": [f"{tool}::{sym}"], "negative_controls": [f"{test}::{neg}"],
            "positive_controls": [f"{test}::test_pos"], "waiver_flags": []}


def _m1_run(rules_fn) -> list[str]:
    with tempfile.TemporaryDirectory(prefix="pfd_m1_") as td:
        tool, test = Path(td) / "_pfd_m1_tool.py", Path(td) / "test_pfd_m1.py"
        tool.write_text(_M1_TOOL, encoding="utf-8")
        test.write_text(_M1_TEST, encoding="utf-8")
        try:
            return mc.m1_problems({"rules": rules_fn(tool, test)}, _harness)
        finally:
            sys.modules.pop("_pfd_m1_tool", None)
            sys.modules.pop("pfdtest_test_pfd_m1", None)
            _harness._TEST_MODULES.pop(str(test.resolve()), None)


def test_m1_ctrl_incomplete_rules_caught() -> None:
    """Negative control: a missing symbol, a control that passes with the gate disabled and a drifted mirror are reported."""
    probs = _m1_run(lambda tool, test: [
        _m1_rule("X1.complete", tool, test),
        _m1_rule("X2.missing_symbol", tool, test, sym="no_such_fn"),
        _m1_rule("X3.cannot_fail", tool, test, neg="test_neg_unbound"),
        _m1_rule("X4.mirror_drift", tool, test, value=6),
    ])
    joined = "\n".join(probs)
    assert not any(p.startswith("X1.") for p in probs), joined
    for needle in ("X2.missing_symbol: enforced_by", "X3.cannot_fail: negative control", "X4.mirror_drift: threshold LIMIT_X4 = 6"):
        assert needle in joined, f"M1 must report {needle!r}; got:\n{joined}"
    print(f"[PASS] M1 negative control: missing symbol, un-failable control and mirror drift reported ({len(probs)} problems)")


def test_m1_ctrl_complete_rule_passes() -> None:
    probs = _m1_run(lambda tool, test: [_m1_rule("X1.complete", tool, test)])
    assert probs == [], probs
    print("[PASS] M1 positive control: an enforced rule whose controls pass and can fail, mirror equal")


def test_m1_ledger_complete() -> None:
    """The static half of M1. The dynamic half (every control PASS in this run's log, every negative control FAILs with its
    enforced_by symbols disabled) is tests/run_all.py's final phase `M1.can_fail` (_harness.py --m1 RUN_LOG)."""
    probs = mc.m1_problems(rl.load(), _harness, run_controls=False)
    rules = {p.split(":", 1)[0] for p in probs}
    assert not probs, (f"M1 red: {len(rules)} of {len(rl.load()['rules'])} rules incomplete, {len(probs)} problems:\n  "
                       + "\n  ".join(probs))
    print("[PASS] M1 (static): every rule has importable enforced_by symbols, defined controls and mirrors equal to its thresholds")


# ----------------------------------------------------------------------------- M2
def _m2_root(td: Path, src: str) -> Path:
    (td / "scripts" / "tools").mkdir(parents=True)
    (td / "scripts" / "tools" / "render_checks.py").write_text(src, encoding="utf-8")
    return td


def test_m2_ctrl_bare_append_caught() -> None:
    """Negative control: concerns.append("x"), an unmarked warnings.append, _add_diag(..., 'WARN') and a report() with an id that
    is not in the ledger are all reported."""
    src = ('concerns, warnings = [], []\nconcerns.append("x")\nwarnings.append("hook text over the product")\n'
           '_add_diag(d, "R1", "WARN", "x")\nwarnings.append(report("R99.nope", False, "x"))\n'
           '# M2: diagnostic: a note cannot excuse concerns\nconcerns.append("y")\n')
    with tempfile.TemporaryDirectory() as td:
        probs = mc.bare_warning_problems(_m2_root(Path(td), src))
    joined = "\n".join(probs)
    assert len(probs) == 5 and joined.count("concerns.append") == 2 and "_add_diag" in joined, joined
    print(f"[PASS] M2 negative control: concerns.append, a bare warnings.append, _add_diag WARN and an unknown report id ({len(probs)})")


def test_m2_ctrl_reported_append_passes() -> None:
    src = ('import rules_ledger\nwarnings = []\nwarnings.append(rules_ledger.report("R1a.text_clear_exact", False, "ink in PiP"))\n'
           '# M2: diagnostic: B-roll file skipped, the pool check is R5a\nwarnings.append("b.mp4 skipped")\n')
    with tempfile.TemporaryDirectory() as td:
        probs = mc.bare_warning_problems(_m2_root(Path(td), src))
    assert probs == [], probs
    print("[PASS] M2 positive control: a ledger report and a marked render note pass")


def test_m2_repo_no_bare_warnings() -> None:
    probs = mc.bare_warning_problems()
    assert probs == [], "\n".join(probs)
    print("[PASS] M2: no gate file records a rule outcome as a bare warning")


# ----------------------------------------------------------------------------- M3
_FLAG_TOOL = ('import argparse\nimport os\nap = argparse.ArgumentParser()\nap.add_argument("--no-text-check", action="store_true")\n'
              'ap.add_argument("--keep", action=argparse.BooleanOptionalAction, default=True)\n'
              'ap.add_argument("--tier", choices=["auto", "fast", "full"])\nX = os.environ.get("PFD_FONT_DIR")\n')


def _flag_root(td: Path, src: str) -> Path:
    (td / "scripts" / "tools").mkdir(parents=True)
    (td / "scripts" / "tools" / "tool_m3.py").write_text(src, encoding="utf-8")
    return td


def test_m3_ctrl_unclassified_flag_caught() -> None:
    """Negative control: a tool with --no-text-check (and --no-keep, --tier fast) that the ledger does not classify fails."""
    with tempfile.TemporaryDirectory() as td:
        probs = mc.unclassified_flags(_flag_root(Path(td), _FLAG_TOOL), {"flags": []})
    joined = "\n".join(probs)
    for f in ("--no-text-check", "--no-keep", "--tier fast"):
        assert f"tool_m3.py {f} is not classified" in joined, joined
    print("[PASS] M3 negative control: --no-text-check, BooleanOptionalAction --no-keep and --tier fast must be classified")


def test_m3_ctrl_env_bypass_caught() -> None:
    src = 'import os\nif os.environ.get("PFD_DISABLE_R1A"):\n    pass\nY = os.getenv("PFD_BYPASS_FLASH", "")\nZ = "PFD_LENIENT" in os.environ\n'
    with tempfile.TemporaryDirectory() as td:
        probs = mc.env_bypass_reads(_flag_root(Path(td), src))
    assert len(probs) == 3 and all("rule switch" in p for p in probs), probs
    print("[PASS] M3 negative control: PFD_DISABLE_* / *BYPASS* / *LENIENT* env reads are reported")


def test_m3_ctrl_classified_tool_passes() -> None:
    led = {"flags": [{"tool": "tool_m3.py", "flag": f, "kind": "non_waiver", "reason": "r"}
                     for f in ("--no-text-check", "--no-keep", "--tier fast")]}
    with tempfile.TemporaryDirectory() as td:
        root = _flag_root(Path(td), _FLAG_TOOL)
        probs = mc.unclassified_flags(root, led) + mc.env_bypass_reads(root)
    assert probs == [], probs
    print("[PASS] M3 positive control: every escape-shaped flag classified, no switch-like env read")


def test_m3_repo_flags_classified_no_env_switch() -> None:
    probs = mc.unclassified_flags() + mc.env_bypass_reads()
    assert probs == [], "\n".join(probs)
    print(f"[PASS] M3: {len(mc.flag_definitions())} escape-shaped flag definitions all classified; no env read disables a rule")


# ----------------------------------------------------------------------------- M4
def _entry_root(td: Path, with_gate: bool) -> Path:
    (td / "scripts").mkdir()
    sh = "\n".join(ln for ln in (SKILL_ROOT / "scripts" / "run_director.sh").read_text(encoding="utf-8").splitlines()
                   if "master_gate.py" not in ln)
    if with_gate:
        sh += '\n"$PYTHON_BIN" "$SCRIPT_DIR/tools/master_gate.py" --track A --master "$OUT_DIR/Master_v95_60fps.mp4"\n'
    (td / "scripts" / "run_director.sh").write_text(sh, encoding="utf-8")
    return td


_ENTRY_LEDGER = {"entrypoints": ["scripts/run_director.sh"]}


def test_m4_ctrl_entrypoint_without_gate_caught() -> None:
    """Negative control: a copy of run_director.sh whose master_gate call was removed fails."""
    with tempfile.TemporaryDirectory() as td:
        probs = mc.entrypoint_problems(_entry_root(Path(td), with_gate=False), _ENTRY_LEDGER)
    assert len(probs) == 1 and "never reaches master_gate" in probs[0], probs
    print("[PASS] M4 negative control: an entrypoint without a master_gate call is reported")


def test_m4_ctrl_entrypoint_with_gate_passes() -> None:
    with tempfile.TemporaryDirectory() as td:
        probs = mc.entrypoint_problems(_entry_root(Path(td), with_gate=True), _ENTRY_LEDGER)
    assert probs == [], probs
    print("[PASS] M4 positive control: the same copy with the master_gate call passes")


def test_m4_repo_entrypoints_reach_master_gate() -> None:
    """Red until look_s_render --master calls master_gate.run (G1, Phase 2) and Track A is wired (G3, Phase 4)."""
    probs = mc.entrypoint_problems()
    assert probs == [], "\n".join(probs)
    print("[PASS] M4: every ledger entrypoint reaches master_gate")


# ----------------------------------------------------------------------------- M5
def _th_ledger(name: str, value, mirror: str) -> dict:
    return {"rules": [{"id": "R4b.flash_master", "thresholds": [{"name": name, "value": value, "mirror": mirror}]}]}


FLASH = ("FLASH_LUMA_CAP", 220, "scripts/tools/motion_gate.py::FLASH_LUMA_CAP")


def test_m5_ctrl_mirror_drift_caught() -> None:
    """Negative control: motion_gate.FLASH_LUMA_CAP monkeypatched to 250, and a temp studio_scene_recipe.json with
    min_contrast_ratio 2.0, both differ from the ledger."""
    with _harness.patched(FLASH[2], 250):
        probs = mc.threshold_mirror_problems(_th_ledger(*FLASH))
    assert len(probs) == 1 and "FLASH_LUMA_CAP = 220 but mirror" in probs[0] and "250" in probs[0], probs
    with tempfile.TemporaryDirectory() as td:
        (Path(td) / "presets").mkdir()
        rec = json.loads((SKILL_ROOT / "presets" / "studio_scene_recipe.json").read_text(encoding="utf-8"))
        rec["pacing"]["motion"]["min_contrast_ratio"] = 2.0
        (Path(td) / "presets" / "studio_scene_recipe.json").write_text(json.dumps(rec), encoding="utf-8")
        probs = mc.threshold_mirror_problems(_th_ledger(
            "MIN_CONTRAST_RATIO", 3.0, "presets/studio_scene_recipe.json::pacing.motion.min_contrast_ratio"), Path(td))
    assert len(probs) == 1 and "MIN_CONTRAST_RATIO = 3.0 but mirror" in probs[0], probs
    print("[PASS] M5 negative control: FLASH_LUMA_CAP 250 and min_contrast_ratio 2.0 differ from the ledger")


def test_m5_ctrl_preset_override_caught() -> None:
    with tempfile.TemporaryDirectory() as td:
        (Path(td) / "packs" / "industries").mkdir(parents=True)
        (Path(td) / "styles").mkdir()
        (Path(td) / "packs" / "industries" / "x.pack.json").write_text(json.dumps({"fx": {"flash_luma_cap": 250}}),
                                                                       encoding="utf-8")
        (Path(td) / "styles" / "y.dna.json").write_text("{not json", encoding="utf-8")
        probs = mc.threshold_override_problems(_th_ledger(*FLASH), Path(td))
    joined = "\n".join(probs)
    assert "x.pack.json::fx.flash_luma_cap = 250 overrides ledger threshold FLASH_LUMA_CAP" in joined, joined
    assert "y.dna.json: does not load as JSON" in joined, joined
    print("[PASS] M5 negative control: a pack overriding FLASH_LUMA_CAP and an unloadable cartridge are reported")


def test_m5_ctrl_pinned_passes() -> None:
    with tempfile.TemporaryDirectory() as td:
        (Path(td) / "packs" / "industries").mkdir(parents=True)
        (Path(td) / "packs" / "industries" / "x.pack.json").write_text(json.dumps({"fx": {"flash_luma_cap": 220}}),
                                                                       encoding="utf-8")
        probs = mc.threshold_mirror_problems(_th_ledger(*FLASH)) + mc.threshold_override_problems(_th_ledger(*FLASH), Path(td))
    assert probs == [], probs
    print("[PASS] M5 positive control: mirror equal, a pack repeating the ledger value is not an override")


def test_m5_repo_thresholds_pinned() -> None:
    probs = mc.threshold_mirror_problems() + mc.threshold_override_problems()
    assert probs == [], f"{len(probs)} M5 problems:\n  " + "\n  ".join(probs)
    n = sum(len(r["thresholds"]) for r in rl.load()["rules"])
    print(f"[PASS] M5: {n} ledger thresholds equal their mirrors; no preset / pack / cartridge overrides one")


# ----------------------------------------------------------------------------- M6
_SK = "[SK" "IP]"          # split so this file adds no literal skip marker to the M6 count


def _control_ledger(test: Path, name: str) -> dict:
    return {"rules": [{"id": "M6.no_silent_skip", "negative_controls": [f"{test}::{name}"], "positive_controls": []}]}


def test_m6_ctrl_skip_path_caught() -> None:
    """Negative control: a control (or a helper it calls) with a skip print then return, or a /home run folder, fails."""
    src = ("def _media():\n    print('" + _SK + " no media')\n    return None\n\n\n"
           "def test_ctrl():\n    if _media() is None:\n        return\n    assert True\n\n\n"
           "def test_home():\n    open('/ho" + "me/x/run/master.mp4')\n")
    with tempfile.TemporaryDirectory() as td:
        test = Path(td) / "test_m6_tmp.py"
        test.write_text(src, encoding="utf-8")
        probs = mc.control_source_problems(_control_ledger(test, "test_ctrl"))
        probs += mc.control_source_problems(_control_ledger(test, "test_home"))
        probs += mc.control_source_problems(_control_ledger(test, "test_missing"))
    joined = "\n".join(probs)
    assert "has a skip path" in joined and "reads a home folder" in joined and "not found" in joined, joined
    print("[PASS] M6 negative control: a skipping helper, a /home read and a missing control are reported")


def test_m6_ctrl_extra_skip_caught() -> None:
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        (d / "test_a.py").write_text(f"print('{_SK} a')\nprint('{_SK} b')\n", encoding="utf-8")
        (d / "skip_baseline.txt").write_text("# baseline\n1\n", encoding="utf-8")
        probs = mc.skip_ratchet_problems(d)
    assert len(probs) == 1 and "2 lines" in probs[0] and "baseline 1" in probs[0], probs
    print("[PASS] M6 negative control: one skip-marker line over the baseline fails the ratchet")


def test_m6_ctrl_clean_control_passes() -> None:
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        test = d / "test_m6_ok.py"
        test.write_text("def _h():\n    return 1\n\n\ndef test_ctrl():\n    assert _h() == 1\n", encoding="utf-8")
        (d / "skip_baseline.txt").write_text("0\n", encoding="utf-8")
        probs = mc.control_source_problems(_control_ledger(test, "test_ctrl")) + mc.skip_ratchet_problems(d)
    assert probs == [], probs
    print("[PASS] M6 positive control: a control without a skip path, at the skip baseline")


def test_m6_repo_controls_and_skips() -> None:
    probs = mc.control_source_problems() + mc.skip_ratchet_problems()
    assert probs == [], "\n".join(probs)
    print(f"[PASS] M6: no ledger control skips or reads /home; {mc.skip_line_count(SKILL_ROOT / 'tests')} skip lines "
          f"<= baseline {mc.skip_baseline(SKILL_ROOT / 'tests' / 'skip_baseline.txt')}")


# ----------------------------------------------------------------------------- M7
def _runner_root(td: Path) -> Path:
    (td / "tests").mkdir()
    (td / ".githooks").mkdir()
    shutil.copy2(SKILL_ROOT / "tests" / "run_all.py", td / "tests" / "run_all.py")
    for s in mc.FAST_SUITES:
        (td / "tests" / s).write_text("", encoding="utf-8")
    shutil.copy2(SKILL_ROOT / ".githooks" / "pre-push", td / ".githooks" / "pre-push")
    (td / ".githooks" / "pre-push").chmod(0o755)
    shutil.copy2(SKILL_ROOT / "install.sh", td / "install.sh")
    return td


def test_m7_ctrl_install_without_runner_caught() -> None:
    """Negative control: install.sh without run_all.py (hand-listed tests) fails."""
    with tempfile.TemporaryDirectory() as td:
        root = _runner_root(Path(td))
        inst = root / "install.sh"
        inst.write_text("\n".join(ln for ln in inst.read_text(encoding="utf-8").splitlines() if "run_all.py" not in ln)
                        + '\nfor t in "$SKILL_DIR"/tests/test_*.py; do "$VENV_PY" "$t"; done\n', encoding="utf-8")
        probs = mc.runner_problems(root)
    joined = "\n".join(probs)
    assert "install.sh does not run tests/run_all.py" in joined and "hand-lists tests" in joined, joined
    print("[PASS] M7 negative control: install.sh without run_all.py is reported")


def test_m7_ctrl_hook_without_call_caught() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = _runner_root(Path(td))
        (root / ".githooks" / "pre-push").write_text("#!/usr/bin/env bash\n# tests/run_all.py --fast\nexit 0\n", encoding="utf-8")
        probs = mc.runner_problems(root)
    assert probs == [".githooks/pre-push does not call tests/run_all.py --fast"], probs
    print("[PASS] M7 negative control: a pre-push hook that does not call run_all.py --fast is reported")


def test_m7_ctrl_hook_echo_or_unprobed_python_caught() -> None:
    """Negative control (breach 4): `exec echo .../run_all.py --fast`, `/bin/true` as the interpreter, and a hook that never probes
    its interpreter for numpy + cv2 are reported."""
    real = (SKILL_ROOT / ".githooks" / "pre-push").read_text(encoding="utf-8")
    call = 'exec "$PY" "$ROOT/tests/run_all.py" --fast </dev/null'
    assert real.count(call) == 1, real
    probe = re.search(r"^if \[ \"\$\(\"\$PY\" -c .*?^fi\n", real, re.M | re.S)
    assert probe, real
    for name, text in (("exec echo", real.replace(call, 'exec echo "$ROOT/tests/run_all.py" --fast </dev/null')),
                       ("bin true", real.replace(call, 'exec /bin/true "$ROOT/tests/run_all.py" --fast </dev/null')),
                       ("no probe", real.replace(probe.group(0), ""))):
        with tempfile.TemporaryDirectory() as td:
            root = _runner_root(Path(td))
            (root / ".githooks" / "pre-push").write_text(text, encoding="utf-8")
            probs = mc.runner_problems(root)
        assert any("pre-push" in p for p in probs), (name, probs)
    print("[PASS] breach 4: `exec echo run_all.py`, `/bin/true` as the interpreter and an unprobed interpreter are reported")


def test_m7_ctrl_wired_tree_passes() -> None:
    with tempfile.TemporaryDirectory() as td:
        probs = mc.runner_problems(_runner_root(Path(td)))
    assert probs == [], probs
    print("[PASS] M7 positive control: run_all.py, the pre-push hook and install.sh copied from this skill are wired")


def test_m7_repo_runner_wired() -> None:
    probs = mc.runner_problems()
    assert probs == [], "\n".join(probs)
    print("[PASS] M7: run_all.py runs the ledger test first, the pre-push hook and install.sh call run_all.py")


# ----------------------------------------------------------------------------- gate panel fixes (breaches 2, 3, 4, 5, 6, 11)
TR, TM, TO, TD = "tests/test_render_checks.py::", "tests/test_master_gate.py::", "tests/test_occupancy.py::", "tests/test_rules_ledger.py::"
# Frozen (breach 4): the controls the SPEC requires of the gate rules. Removing one from the ledger or deleting its test fails.
MANDATORY_CONTROLS = {
    "M8.gate_fail_closed": {"negative": [TM + "test_m8_check_raises_or_nan", TM + "test_m8_missing_check_module",
                                         TM + "test_m8_timeout_and_memory_not_swallowed"],
                            "positive": [TM + "test_positive_master_verified"]},
    "G0.binding": {"negative": [TM + "test_binding_base_mp4_exit2", TM + "test_binding_draft_encode_exit2",
                                TM + "test_binding_edited_byte_exit2", TM + "test_track_derived_from_manifest"],
                   "positive": [TM + "test_positive_master_verified"]},
    "G0.fidelity": {"negative": [TR + "test_fidelity_burned_text_outside", TR + "test_fidelity_plate_shift_8px",
                                 TR + "test_fidelity_double_bake", TR + "test_fidelity_plate_omitted",
                                 TM + "test_duplicate_overlay_ids_rejected"],
                    "positive": [TM + "test_positive_master_verified"]},
    "G0.budget": {"negative": [TM + "test_budget_overrun", TM + "test_budget_capped_by_constant"],
                  "positive": [TM + "test_positive_master_verified"]},
    "R1a.text_clear_exact": {"negative": [TR + "test_r1a_pip_one_pixel", TR + "test_r1a_unsafe_y130", TR + "test_r1a_numeral_collision",
                                          TO + "test_new_mode_without_coverage_fails",
                                          TR + "test_real_d2_numeral_collision_28p2_rejected_and_clean_passes"],
                             "positive": [TR + "test_r1a_clean_positive"]},
    "R1b.text_clear_measured": {"negative": [TR + "test_r1b_caption_over_product", TR + "test_r1b_u2netp_unavailable",
                                             TR + "test_r1b_plate_on_face",
                                             TR + "test_real_d3_text_over_cap_38p2_rejected_and_clean_passes"], "positive": []},
    "R1c.behind_subject_occlusion": {"negative": [TR + "test_r1c_word_half_behind_head"], "positive": []},
    "R2a.contrast_rendered": {"negative": [TR + "test_r2a_low_contrast_rejected",
                                                     TR + "test_real_d1_low_contrast_7p5_rejected_and_clean_passes"], "positive": [TR + "test_r2a_white_on_dark_world_passes"]},
    "R4a.hook_motion_master": {"negative": [TM + "test_r4a_motion_only_in_pip", TM + "test_r4a_frozen_segment_grain"], "positive": []},
    "R4b.flash_master": {"negative": [TM + "test_r4b_flash_controls", TM + "test_y_stats_every_frame"], "positive": []},
    "R5b.broll_rendered": {"negative": [TR + "test_r5b_blob_on_segment", TR + "test_r5b_overlapping_ss"],
                           "positive": [TR + "test_r5b_glint_excluded"]},
    "R9b.ink_reconciliation": {"negative": [TR + "test_r9b_transparent_plate", TR + "test_r9b_small_ink"], "positive": []},
    "R10a.matte_source_islands": {"negative": [TR + "test_r10a_island_rejected_and_clean_passes", TR + "test_r10a_backend_u2netp",
                                               TR + "test_r10a_no_rvm_env_exit2"], "positive": []},
    "R10b.matte_edge_jitter": {"negative": [TR + "test_r10b_crown_jitter"], "positive": []},
    "R10c.card_edges_specks": {"negative": [TR + "test_r10c_strip_and_speck"], "positive": []},
    "R11a.luma_legal": {"negative": [TM + "test_r11a_luma_patch_250", TM + "test_r11a_y237_and_pc_range", TM + "test_y_stats_every_frame"],
                        "positive": [TM + "test_r11a_clean_positive"]},
    "R3c.master_loudness": {"negative": [TM + "test_track_a_gate_positive_and_negatives"], "positive": []},
    "R9a.audio_binding": {"negative": [TM + "test_track_a_gate_positive_and_negatives"], "positive": []},
    "M4.delivery_chokepoint": {"negative": [TM + "test_publish_refused_and_verified", TD + "test_m4_ctrl_entrypoint_without_gate_caught",
                                            TD + "test_m4_ctrl_unlisted_producer_caught", TD + "test_m4_ctrl_env_switched_gate_caught"],
                               "positive": [TM + "test_run_director_gates_track_a"]},
    "M1.ledger_complete": {"negative": [TD + "test_m1_ctrl_incomplete_rules_caught", TD + "test_m1_ctrl_severity_edit_caught",
                                        TD + "test_m1_ctrl_dropped_check_caught", TD + "test_m1_ctrl_removed_control_caught"],
                           "positive": []},
    "M5.threshold_pin": {"negative": [TD + "test_m5_ctrl_mirror_drift_caught", TD + "test_m5_ctrl_preset_override_caught",
                                      TD + "test_m5_ctrl_unmirrored_constant_caught"], "positive": []},
}
TRACK_A_RULES = ["R11a.luma_legal", "R3c.master_loudness", "R4b.flash_master", "R9a.audio_binding"]    # + G0.binding (meta)
CANONICAL_CHECK_MODULES = ("render_checks", "plate_checks", "delivery_checks")
MANDATORY_ENTRYPOINTS = ("scripts/tools/look_s_render.py", "scripts/run_director.sh", "scripts/tools/scene_graph_compiler.py",
                         "scripts/tools/auto_dviet_director.py")
DEFERRED_ALLOWED: tuple[str, ...] = ()       # every Track A entrypoint ends with master_gate.finalize_track_a


def _ledger_copy(td: str, edit) -> Path:
    doc = json.loads(rl.LEDGER_PATH.read_text(encoding="utf-8"))
    edit(doc)
    p = Path(td) / "ledger.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    return p


def test_m1_ctrl_severity_edit_caught() -> None:
    """Negative control (breach 3): R4b / R1c / R10c / R5b set to advisory in the ledger alone fail load(); the pin is in code."""
    assert set(rl.SEVERITY_PIN) == set(SPEC_RULE_IDS) and set(rl.SEVERITY_PIN.values()) == {"error"}
    for rid in ("R4b.flash_master", "R1c.behind_subject_occlusion", "R10c.card_edges_specks", "R5b.broll_rendered"):
        with tempfile.TemporaryDirectory() as td:
            def edit(doc, rid=rid):
                next(r for r in doc["rules"] if r["id"] == rid)["severity"] = "advisory"
            p = _ledger_copy(td, edit)
            assert _raises(ga.InputError, rl.load, p), f"{rid} advisory in the ledger must be refused"
            try:
                rl.load(p)
            except ga.InputError as exc:
                assert "SEVERITY_PIN" in str(exc), str(exc)
    with tempfile.TemporaryDirectory() as td:
        p = _ledger_copy(td, lambda doc: doc["rules"].append({**doc["rules"][0], "id": "R99.extra"}))
        assert _raises(ga.InputError, rl.load, p), "a rule without a pinned severity must be refused"
    assert rl.load()["rules"], "the real ledger loads"
    print("[PASS] breach 3: severity edits in the ledger alone (R4b, R1c, R10c, R5b -> advisory) and an unpinned rule fail load()")


def test_m1_ctrl_removed_control_caught() -> None:
    """Negative control (breach 4): dropping a mandatory control from the ledger, or deleting its test function, is reported."""
    assert not rl.mandatory_control_problems(rl.load(), MANDATORY_CONTROLS), rl.mandatory_control_problems(rl.load(), MANDATORY_CONTROLS)
    with tempfile.TemporaryDirectory() as td:
        def edit(doc):
            r = next(x for x in doc["rules"] if x["id"] == "R1a.text_clear_exact")
            r["negative_controls"] = [c for c in r["negative_controls"] if not c.endswith("test_r1a_numeral_collision")]
        probs = rl.mandatory_control_problems(json.loads(_ledger_copy(td, edit).read_text(encoding="utf-8")), MANDATORY_CONTROLS)
    assert any("test_r1a_numeral_collision is not listed in the ledger" in p for p in probs), probs
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "tests").mkdir()
        (root / "tests" / "t.py").write_text("def test_other():\n    pass\n", encoding="utf-8")
        probs = rl.mandatory_control_problems({"rules": [{"id": "X1.a", "negative_controls": ["tests/t.py::test_gone"],
                                                           "positive_controls": []}]},
                                              {"X1.a": {"negative": ["tests/t.py::test_gone"]}}, root)
    assert probs and "has no test function" in probs[0], probs
    print("[PASS] breach 4: a mandatory control removed from the ledger, or whose test function was deleted, is reported")


def test_m1_repo_mandatory_controls_present() -> None:
    probs = rl.mandatory_control_problems(rl.load(), MANDATORY_CONTROLS)
    assert not probs, "\n".join(probs)
    print(f"[PASS] M1: {sum(len(v.get('negative', [])) + len(v.get('positive', [])) for v in MANDATORY_CONTROLS.values())} "
          f"mandatory controls of {len(MANDATORY_CONTROLS)} rules are in the ledger and exist")


def test_m1_ctrl_dropped_check_caught() -> None:
    """Negative control (breach 2): a ledger rule that master_gate names in `gate` but no Check runs is a coverage gap, for every
    track; dropping 'A' from R11a's tracks or deleting a Check entry leaves a gap / a different expected set."""
    import master_gate as mg
    import render_checks as rc
    led = rl.load()
    ran = {t: [r for c in mg.load_checks(t) for r in c.rules] for t in ("A", "B")}
    for t in ("A", "B"):
        assert mg.coverage_gap(led, t, ran[t]) == [], (t, mg.coverage_gap(led, t, ran[t]))
    with _harness.patched((rc, "CHECKS"), [c for c in rc.CHECKS if "R1c.behind_subject_occlusion" not in c.rules
                                           and "R10c.card_edges_specks" not in c.rules]):
        got = [r for c in mg.load_checks("B") for r in c.rules]
        gap = mg.coverage_gap(led, "B", got)
    assert gap == ["R10c.card_edges_specks", "R1c.behind_subject_occlusion"] or set(gap) == {"R1c.behind_subject_occlusion",
                                                                                              "R10c.card_edges_specks"}, gap
    with _harness.patched((rc, "CHECKS"), [c if "R11a.luma_legal" not in c.rules else ga.Check(c.rules, c.fn, ("B",)) for c in rc.CHECKS]):
        assert "R11a.luma_legal" in mg.coverage_gap(led, "A", [r for c in mg.load_checks("A") for r in c.rules])
    print("[PASS] breach 2 control: a deleted Check (R1c, R10c) or R11a dropped from Track A leaves a coverage gap")


def test_m1_repo_rendered_rules_covered() -> None:
    """Every ledger rule whose `gate` names master_gate.py has a Check for each track it applies to; the Track A set is frozen;
    the check modules are the canonical three (an edit of CHECK_MODULES disables the runtime coverage guard)."""
    import master_gate as mg
    led = rl.load()
    assert mg.CANONICAL_CHECK_MODULES == mg.CHECK_MODULES == CANONICAL_CHECK_MODULES, mg.CHECK_MODULES
    for t in ("A", "B"):
        got = sorted({r for c in mg.load_checks(t) for r in c.rules})
        assert got == mg.expected_rules(led, t), (t, set(got) ^ set(mg.expected_rules(led, t)))
    assert mg.expected_rules(led, "A") == TRACK_A_RULES, mg.expected_rules(led, "A")
    assert "R9b.ink_reconciliation" in mg.expected_rules(led, "B") and len(mg.expected_rules(led, "B")) >= 18
    print(f"[PASS] M1: {len(mg.expected_rules(led, 'B'))} Track B and {len(TRACK_A_RULES)} Track A ledger rules each have a master_gate Check")


def test_m5_ctrl_unmirrored_constant_caught() -> None:
    """Negative control (breaches 5 / 6): thresholds removed from the ledger (INNER_STRIP_DARK, MIX_XCORR_MIN, AROLL_DUR_TOL_S)
    and a new numeric constant in a gate module are both reported; a constant needs a mirror or a documented non-threshold entry."""
    with tempfile.TemporaryDirectory() as td:
        def edit(doc):
            gone = {"INNER_STRIP_DARK", "MIX_XCORR_MIN", "AROLL_DUR_TOL_S"}
            for r in doc["rules"]:
                r["thresholds"] = [t for t in r["thresholds"] if t["name"] not in gone]
        probs = rl.inventory_problems(json.loads(_ledger_copy(td, edit).read_text(encoding="utf-8")))
    joined = "\n".join(probs)
    for c in ("motion_gate.py::INNER_STRIP_DARK", "delivery_checks.py::MIX_XCORR_MIN", "delivery_checks.py::AROLL_DUR_TOL_S"):
        assert c in joined, (c, joined)
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "scripts" / "tools").mkdir(parents=True)
        src = (SKILL_ROOT / "scripts" / "tools" / "motion_gate.py").read_text(encoding="utf-8")
        (root / "scripts" / "tools" / "motion_gate.py").write_text(src + "\nNEW_GATE_LIMIT = 3\n", encoding="utf-8")
        probs = rl.inventory_problems(rl.load(), root, ("scripts/tools/motion_gate.py",), {})
    assert any("motion_gate.py::NEW_GATE_LIMIT" in p for p in probs), probs
    print("[PASS] breaches 5 / 6: removing a mirrored threshold or adding an unmirrored gate constant is reported")


def test_m5_repo_every_gate_constant_classified() -> None:
    probs = rl.inventory_problems()
    assert not probs, "\n".join(probs)
    import delivery_checks as dc
    import look_s_render as lsr
    import master_gate as mg
    import render_checks as rc
    assert dc.MASTER_FPS == mg.MASTER_FPS and lsr.HOOK_S == rc.HOOK_WINDOW_S, "duplicated constants drifted"
    n = sum(len(rl.numeric_constants(SKILL_ROOT / m)) for m in rl.GATE_THRESHOLD_MODULES)
    print(f"[PASS] M5: {n} numeric constants of {len(rl.GATE_THRESHOLD_MODULES)} gate modules are each a ledger threshold or a "
          f"documented non-threshold ({len(rl.NON_THRESHOLD_CONSTANTS)})")


def _record_copy(td: Path, base_edit=None, log_edit=None) -> tuple[Path, Path]:
    b, c = td / "threshold_baseline.json", td / "threshold_changelog.md"
    doc = json.loads((SKILL_ROOT / mc.THRESHOLD_BASELINE).read_text(encoding="utf-8"))
    if base_edit:
        base_edit(doc["thresholds"])
    b.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    log = (SKILL_ROOT / mc.THRESHOLD_CHANGELOG).read_text(encoding="utf-8")
    c.write_text(log_edit(log, hashlib.sha256(b.read_bytes()).hexdigest()) if log_edit else log, encoding="utf-8")
    return b, c


def _rehash(log: str, sha: str) -> str:
    return re.sub(r"^baseline_sha256 \S+$", f"baseline_sha256 {sha}", log, flags=re.M)


def test_m5_ctrl_threshold_change_needs_baseline_and_changelog() -> None:
    """Negative control (breach 7): FIDELITY_OUTSIDE_MAX 6 -> 12 edited consistently in code and ledger is red until the baseline,
    its hash and a 'threshold <name> <old> -> <new> <date> <reason>' line all record it; a baseline edit without that line, a
    line whose new value is not the baseline value and a stale baseline_sha256 are each red."""
    name, mirror = "FIDELITY_OUTSIDE_MAX", "scripts/tools/render_checks.py::FIDELITY_OUTSIDE_MAX"
    led = rl.load()
    for r in led["rules"]:
        for t in r["thresholds"]:
            if t["name"] == name:
                t["value"] = 12.0
    line = f"threshold {name} 6.0 -> 12.0 2026-12-01 control\n"
    with tempfile.TemporaryDirectory() as td, _harness.patched(mirror, 12.0):
        b, c = _record_copy(Path(td))
        probs = mc.threshold_record_problems(led, baseline=b, changelog=c)
        assert len(probs) == 1 and "update baseline and add a CHANGELOG line" in probs[0] and name in probs[0], probs
        edit = lambda th: th.__setitem__(name, 12.0)   # noqa: E731
        b, c = _record_copy(Path(td), edit)
        probs = mc.threshold_record_problems(led, baseline=b, changelog=c)
        assert any("baseline_sha256" in p and "update baseline and add a CHANGELOG line" in p for p in probs), probs
        b, c = _record_copy(Path(td), edit, _rehash)
        probs = mc.threshold_record_problems(led, baseline=b, changelog=c)
        assert len(probs) == 1 and "without its changelog line" in probs[0], probs
        b, c = _record_copy(Path(td), edit, lambda log, sha: _rehash(log, sha) + line.replace("-> 12.0", "-> 9.0"))
        assert any("FIDELITY_OUTSIDE_MAX -> 9.0" in p for p in mc.threshold_record_problems(led, baseline=b, changelog=c))
        b, c = _record_copy(Path(td), edit, lambda log, sha: _rehash(log, sha) + line)
        probs = mc.threshold_record_problems(led, baseline=b, changelog=c)
        assert probs == [], probs
    print("[PASS] breach 7: a threshold edited in code + ledger alone, a baseline edit without its changelog line, a wrong line "
          "and a stale baseline_sha256 are red; the full record (code, ledger, baseline, hash, line) is green")


def test_m5_repo_threshold_baseline_and_changelog() -> None:
    probs = mc.threshold_record_problems()
    assert probs == [], "\n".join(probs)
    n = len(json.loads((SKILL_ROOT / mc.THRESHOLD_BASELINE).read_text(encoding="utf-8"))["thresholds"])
    print(f"[PASS] M5: {n} thresholds agree in code, ledger and {mc.THRESHOLD_BASELINE}; {mc.THRESHOLD_CHANGELOG} replays to origin")


def _m4_root(td: Path, *, quick_master: bool = False, env_guard: bool = False, entrypoints: list[str] | None = None) -> tuple[Path, dict]:
    (td / "scripts" / "tools").mkdir(parents=True)
    shutil.copy2(SKILL_ROOT / "scripts" / "run_director.sh", td / "scripts" / "run_director.sh")
    shutil.copy2(SKILL_ROOT / "scripts" / "tools" / "scene_graph_compiler.py", td / "scripts" / "tools" / "scene_graph_compiler.py")
    shutil.copy2(SKILL_ROOT / "scripts" / "tools" / "auto_dviet_director.py", td / "scripts" / "tools" / "auto_dviet_director.py")
    lsr = (SKILL_ROOT / "scripts" / "tools" / "look_s_render.py").read_text(encoding="utf-8")
    if env_guard:
        lsr = lsr.replace("        gate_doc, gate_exit = master_gate.run(out_p, work)",
                          "        gate_doc, gate_exit = master_gate.run(out_p, work) if os.environ.get('PFD_FINAL', '1') != '0' else ({}, 0)")
        assert "PFD_FINAL" in lsr
    (td / "scripts" / "tools" / "look_s_render.py").write_text(lsr, encoding="utf-8")
    if quick_master:
        (td / "scripts" / "tools" / "quick_master.py").write_text(
            "import fast_studio_compositor as fsc\n\n\ndef go(a, b):\n    return fsc.compose_master_mp4_via_ffmpeg(a, b)\n", encoding="utf-8")
    led = rl.load()
    led["entrypoints"] = entrypoints if entrypoints is not None else list(MANDATORY_ENTRYPOINTS)
    led["entrypoints_deferred"] = [d for d in led["entrypoints_deferred"] if d["path"] not in led["entrypoints"]]
    return td, led


def test_m4_ctrl_unlisted_producer_caught() -> None:
    """Negative control (breach 11): a new script that calls the master composer (quick_master.py), and a ledger whose entrypoints
    were emptied with look_s_render moved to deferred, are reported (derived from code, not from the ledger)."""
    with tempfile.TemporaryDirectory() as td:
        root, led = _m4_root(Path(td), quick_master=True)
        probs = rl.producer_problems(led, root)
    assert any("quick_master.py: produces a master" in p for p in probs), probs
    with tempfile.TemporaryDirectory() as td:
        root, led = _m4_root(Path(td), entrypoints=[])
        led["entrypoints_deferred"].append({"path": "scripts/tools/look_s_render.py", "until": "x", "reason": "x"})
        probs = _frozen_entrypoint_problems(led)
    assert any("look_s_render.py" in p for p in probs), probs
    print("[PASS] breach 11: an unlisted master producer and look_s_render moved to deferred are reported")


def _frozen_entrypoint_problems(led: dict) -> list[str]:
    probs = [f"{p}: frozen mandatory entrypoint is not in ledger.entrypoints" for p in MANDATORY_ENTRYPOINTS if p not in led["entrypoints"]]
    probs += [f"{d['path']}: deferred but not in the frozen DEFERRED_ALLOWED" for d in led["entrypoints_deferred"]
              if d["path"] not in DEFERRED_ALLOWED]
    return probs


def test_m4_ctrl_env_switched_gate_caught() -> None:
    """Negative control (breach 11): master_gate.run wrapped in an os.environ test is reported; the real file is clean."""
    with tempfile.TemporaryDirectory() as td:
        root, _ = _m4_root(Path(td), env_guard=True)
        probs = rl.gate_call_guard_problems(root)
    assert len(probs) == 1 and "environment switch" in probs[0], probs
    with tempfile.TemporaryDirectory() as td:
        root, _ = _m4_root(Path(td))
        (root / "scripts" / "tools" / "look_s_render.py").write_text("import master_gate\n", encoding="utf-8")
        assert "no master_gate.run" in rl.gate_call_guard_problems(root)[0]
    print("[PASS] breach 11: an environment switch around master_gate.run, or no call at all, is reported")


GATE_EXIT_REWRITES = {   # breach 22: look_s_render rewriting master_gate's exit code after master_gate.run
    "rebind after run": ("        gate_doc, gate_exit = master_gate.run(out_p, work)\n",
                         "        gate_doc, gate_exit = master_gate.run(out_p, work)\n        gate_exit = 0 if gate_exit == 1 else gate_exit\n"),
    "augmented": ("        gate_doc, gate_exit = master_gate.run(out_p, work)\n",
                  "        gate_doc, gate_exit = master_gate.run(out_p, work)\n        gate_exit *= 0\n"),
    "out key rewritten": ('        out["gate_exit"] = gate_exit\n', '        out["gate_exit"] = 0 if gate_exit == 1 else gate_exit\n'),
    "out key via update": ('        out["gate_exit"] = gate_exit\n', '        out["gate_exit"] = gate_exit\n        out.update(gate_exit=0)\n'),
    "main rebinds code": ('        code = int(doc.get("gate_exit", EXIT_OK))\n',
                          '        code = int(doc.get("gate_exit", EXIT_OK))\n        code = min(code, 0)\n'),
    "main returns 0": ("    return code\n\n\nif __name__", "    return 0\n\n\nif __name__"),
    "exit dropped": ("    raise SystemExit(main())", "    main()"),
}


def test_m4_ctrl_rewritten_gate_exit_caught() -> None:
    """Negative control (breach 22): every rewrite of master_gate's exit code between master_gate.run and sys.exit in a temp copy
    of look_s_render.py is reported; the untouched copy is clean."""
    src = (SKILL_ROOT / "scripts" / "tools" / "look_s_render.py").read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as td:
        root, _ = _m4_root(Path(td))
        f = root / "scripts" / "tools" / "look_s_render.py"
        assert rl.gate_exit_flow_problems(root) == [], rl.gate_exit_flow_problems(root)
        for name, (old, new) in GATE_EXIT_REWRITES.items():
            assert src.count(old) == 1, (name, old)
            f.write_text(src.replace(old, new), encoding="utf-8")
            assert rl.gate_exit_flow_problems(root), f"{name}: a rewritten gate exit code was not reported"
    print(f"[PASS] breach 22: {len(GATE_EXIT_REWRITES)} rewrites of master_gate's exit code in look_s_render are reported")


def test_m4_repo_producers_derived_and_guarded() -> None:
    led = rl.load()
    probs = rl.producer_problems(led) + rl.gate_call_guard_problems() + _frozen_entrypoint_problems(led) + rl.gate_exit_flow_problems()
    assert not probs, "\n".join(probs)
    # auto_dviet_director gates through master_gate.finalize_track_a but composes no master itself (not a derived producer)
    assert set(MANDATORY_ENTRYPOINTS) - {"scripts/tools/auto_dviet_director.py"} <= set(rl.producer_files()), rl.producer_files()
    print(f"[PASS] M4: derived master producers {rl.producer_files()} are all ledger entrypoints / deferred; the gate call is unconditional")


if __name__ == "__main__":
    raise SystemExit(_harness.main(globals()))
