#!/usr/bin/env python3
"""R2b.polarity_derived (SPEC 1.2): polarity comes from the scene (text_layout.polarity_for), never a silent default.

Negative controls (each must fail when the R2b enforcement is disabled):
  test_r2b_composer_raises_without_polarity       a beat with no polarity and no scenes -> RuleViolation (R2b)
  test_r2b_conflicting_polarity_raises            a beat saying "dark" over a P scene -> RuleViolation
  test_r2b_check_plan_p_scene_without_polarity_exit2   studio_recipe --check-plan on a P-scene beat with no polarity -> exit 2
  test_r2b_polarity_for_matrix                    P / pop-out / luma > 150 -> light, the rest dark, unknown mode -> InputError
Positive controls:
  test_r2b_beats_from_words_sets_polarity         beats_from_words(scenes=...) writes the derived polarity
  test_r2b_scene_derived_plan_passes_check        a composer plan built with scenes= passes check_plan (exit 0)
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "tests"))
import _harness  # noqa: E402

import gate_api as ga  # noqa: E402
import studio_recipe as sr  # noqa: E402
import text_layout as tl  # noqa: E402
import typography_composer as tc  # noqa: E402

SCENES = {"scenes": [{"id": "H01", "start": 0.0, "end": 2.0, "mode": "H"},
                     {"id": "P02", "start": 2.0, "end": 4.0, "mode": "P"},
                     {"id": "A103", "start": 4.0, "end": 6.0, "mode": "A1", "popout": True},
                     {"id": "B04", "start": 6.0, "end": 8.0, "mode": "B"}]}
EXPECT = {"H01": "dark", "P02": "light", "A103": "light", "B04": "dark"}


def _raises(exc: type[BaseException], fn, *a, **k) -> BaseException | None:
    try:
        fn(*a, **k)
    except exc as e:  # noqa: BLE001 - the expected exception is the result
        return e
    return None


def test_r2b_polarity_for_matrix() -> None:
    assert tl.polarity_for("P") == "light" and tl.polarity_for("A1", popout=True) == "light"
    assert tl.polarity_for("H", base_luma=151) == "light" and tl.polarity_for("H", base_luma=150) == "dark"
    assert [tl.polarity_for(m) for m in ("H", "A1", "A2", "B", "S", "N")] == ["dark"] * 6
    assert tl.POLARITY_LIGHT_LUMA == 150
    assert _raises(ga.InputError, tl.polarity_for, "Z9") is not None, "unknown mode must raise"
    assert _raises(ga.InputError, tl.polarity_for, "H", False, float("nan")) is not None, "NaN luma must raise"
    print("[PASS] R2b: polarity_for matrix (P / pop-out / luma > 150 light, rest dark, bad input raises)")


def test_r2b_luma_band_mutation_kill() -> None:
    """Every luma band for every scene mode (kills `luma > 255`, a raised / lowered threshold, `>=` for `>`, a dropped luma branch)."""
    t = tl.POLARITY_LIGHT_LUMA
    assert t == 150
    dark_bands = (0.0, 1.0, 64.0, 100.0, 127.5, 140.0, 149.0, 149.999, 150.0)
    light_bands = (150.001, 150.5, 151.0, 160.0, 180.0, 200.0, 235.0, 254.0, 255.0)
    for mode in tl.SCENE_MODES:
        base = "light" if mode in tl.LIGHT_MODES else "dark"
        for luma in dark_bands:
            assert tl.polarity_for(mode, base_luma=luma) == base, (mode, luma)
        for luma in light_bands:
            assert tl.polarity_for(mode, base_luma=luma) == "light", (mode, luma)
        assert tl.polarity_for(mode, base_luma=None) == base, mode
        assert tl.polarity_for(mode, popout=True, base_luma=0.0) == "light", mode
    for bad in (-0.001, 255.001, float("inf"), float("-inf"), float("nan"), "bright"):
        assert _raises(ga.InputError, tl.polarity_for, "H", False, bad) is not None, bad
    print("[PASS] R2b: every luma band (<= 150 dark, > 150 light) x every scene mode, pop-out always light, bad luma raises")


def test_r2b_composer_raises_without_polarity() -> None:
    err = _raises(ga.RuleViolation, tc.plan_color_world_for_video, [{"text": "giá trị thật", "role": "hero"}])
    assert err is not None and err.finding.rule == "R2b.polarity_derived", f"expected an R2b RuleViolation, got {err!r}"
    err = _raises(ga.RuleViolation, tc.plan_dviet_kinetic_beat_schedule, [{"main_text": "giá trị", "start_s": 2.5}], None)
    assert err is not None and err.finding.rule == "R2b.polarity_derived", err
    print("[PASS] R2b: composer raises on a beat with no polarity (no silent dark default)")


def test_r2b_conflicting_polarity_raises() -> None:
    beat = {"main_text": "giá trị", "start_s": 2.5, "polarity": "dark"}
    err = _raises(ga.RuleViolation, tc.plan_dviet_kinetic_beat_schedule, [beat], None, scenes=SCENES)
    assert err is not None and err.finding.rule == "R2b.polarity_derived" and err.finding.scene == "P02", err
    print("[PASS] R2b: a 'dark' beat over a P scene raises")


def _plan_cli(plan: dict) -> int:
    with tempfile.TemporaryDirectory(prefix="pfd_r2b_") as td:
        pp, sp = Path(td) / "plan.json", Path(td) / "scenes.json"
        pp.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
        sp.write_text(json.dumps(SCENES), encoding="utf-8")
        return sr.main(["--check-plan", str(pp), "--scenes", str(sp)])


def test_r2b_check_plan_p_scene_without_polarity_exit2() -> None:
    rc = _plan_cli({"beats": [{"beat_index": 0, "at": 2.4, "main_text": "giá trị"}]})
    assert rc == ga.EXIT_INPUT, f"a P-scene beat with no polarity must exit 2, got {rc}"
    rc = _plan_cli({"beats": [{"beat_index": 0, "at": 2.4, "polarity": "dark"}]})
    assert rc == ga.EXIT_INPUT, f"a 'dark' P-scene beat must exit 2, got {rc}"
    findings = sr.check_plan({"beats": [{"at": 6.5, "polarity": "light"}]}, SCENES)
    assert [f.rule for f in findings] == ["R2b.polarity_derived"] and findings[0].scene == "B04", findings
    print("[PASS] R2b: studio_recipe --check-plan exits 2 on a missing / wrong polarity")


def test_r2b_beats_from_words_sets_polarity() -> None:
    import beats_from_words as bfw

    words = [("mở", 0.5, 0.8), ("đầu", 0.8, 1.1), ("giá", 2.5, 2.8), ("trị", 2.8, 3.1), ("thật", 4.4, 4.7), ("sự", 4.7, 5.0),
             ("cuối", 6.5, 6.8), ("cùng", 6.8, 7.2)]
    specs = bfw.load_beat_specs([{"anchor": "mở đầu", "text": "mở đầu", "role": "lead"}, {"anchor": "giá trị", "text": "giá trị", "role": "hero"},
                                 {"anchor": "thật sự", "text": "thật sự", "role": "hero"}, {"anchor": "cuối cùng", "text": "cuối cùng", "role": "cta"}])
    beats = bfw.beats_from_words(words, specs, scenes=SCENES)["beats"]
    assert [(b["scene"], b["polarity"]) for b in beats] == [(k, v) for k, v in EXPECT.items()], beats
    assert "polarity" not in bfw.beats_from_words(words, specs)["beats"][0], "without scenes no polarity is invented"
    print("[PASS] R2b: beats_from_words --scenes writes the derived polarity per beat")


def test_r2b_scene_derived_plan_passes_check() -> None:
    beats = [{"main_text": "mở đầu", "start_s": 0.5}, {"main_text": "giá trị", "start_s": 2.5},
             {"main_text": "thật sự", "start_s": 4.4}, {"main_text": "cuối cùng", "start_s": 6.5}]
    plan = tc.plan_dviet_kinetic_beat_schedule(beats, None, scenes=SCENES)
    assert [b["polarity"] for b in plan["beats"]] == list(EXPECT.values()), [b["polarity"] for b in plan["beats"]]
    assert sr.check_plan(plan, SCENES) == [], sr.check_plan(plan, SCENES)
    assert _plan_cli(plan) == ga.EXIT_OK
    print("[PASS] R2b: a plan built with scenes= carries the derived polarity and passes check_plan (exit 0)")


if __name__ == "__main__":
    raise SystemExit(_harness.main(globals()))
