#!/usr/bin/env python3
"""SPEC 2.1 frozen interfaces, checked across groups (Phase 2 integration).

Every v10.0.2 module is imported and every cross-group function is called once with synthetic data, so a signature or contract
drift between G1 / G2 / G3 / G4 fails here instead of inside a render:
  gate_api + rules_ledger (G4) <- every gate; render_manifest (G3) <- look_s_render / master_gate / look_s_glue;
  occupancy (G1) <- text_layout (G2); fast_studio_compositor.overlay_geometry (G1) <- compose + render_checks;
  font_manifest (G2) <- env_status (G3); matte_rvm (G3) <- look_s_render (G1); the three check modules <- master_gate (G1).
"""

from __future__ import annotations

import argparse
import inspect
import json
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _harness  # noqa: E402,F401  (puts scripts/ and scripts/tools/ on sys.path)
import synth_media as sm  # noqa: E402

NEW_MODULES = ("gate_api", "rules_ledger", "render_manifest", "occupancy", "text_layout", "font_manifest", "plate_checks",
               "render_checks", "delivery_checks", "master_gate", "matte_rvm", "voice_prep", "meta_checks", "hygiene_scan",
               "skill_structure", "sync_version", "pfd_recipe")


def _raises(exc, fn, *a, **k) -> str:
    try:
        fn(*a, **k)
    except exc as e:
        return str(e) or type(e).__name__
    raise AssertionError(f"{getattr(fn, '__name__', fn)} must raise {exc.__name__}")


def test_every_new_module_imports() -> None:
    import importlib
    mods = {m: importlib.import_module(m) for m in NEW_MODULES}
    ga = mods["gate_api"]
    assert (ga.EXIT_OK, ga.EXIT_REJECTED, ga.EXIT_INPUT, ga.EXIT_WAIVED) == (0, 1, 2, 3)
    assert issubclass(mods["font_manifest"].FontError, ga.InputError)
    print(f"[PASS] {len(mods)} v10.0.2 modules import; exit codes 0/1/2/3; FontError is an InputError")


def test_check_modules_contract() -> None:
    import importlib

    import gate_api as ga
    import master_gate as mg
    import rules_ledger as rl
    ids = {r["id"] for r in rl.load()["rules"]}
    assert mg.CHECK_MODULES == ("render_checks", "plate_checks", "delivery_checks"), mg.CHECK_MODULES
    n = 0
    for name in mg.CHECK_MODULES:
        checks = importlib.import_module(name).CHECKS
        assert isinstance(checks, list) and checks, name
        for c in checks:
            assert isinstance(c, ga.Check) and c.rules and set(c.rules) <= ids, (name, c)
            assert set(c.tracks) <= set(ga.TRACKS) and len(inspect.signature(c.fn).parameters) == 1, (name, c)
            n += 1
    track_a = {r for c in mg.load_checks("A") for r in c.rules}
    assert track_a <= {"G0.binding", "R3c.master_loudness", "R4b.flash_master", "R11a.luma_legal", "R9a.audio_binding"}, track_a
    print(f"[PASS] master_gate imports exactly the 3 check modules: {n} Check entries, ledger ids, fn(ctx), Track A subset {sorted(track_a)}")


def test_render_manifest_roundtrip_with_ledger_waivers() -> None:
    import render_manifest as rm
    import rules_ledger as rl
    from gate_api import InputError
    ns = argparse.Namespace(allow_broll_reuse=True, no_broll_artifact_scan=False, no_hook_motion=False, no_product_safe_text=False,
                            no_stage_fallback=False, no_voice_guard=False)
    waivers = rl.collect_waivers("look_s_render.py", ns)
    with tempfile.TemporaryDirectory(prefix="pfd_if_") as td:
        v = sm.video(Path(td) / "m.mp4", 0.2, 64, 64, 60, lambda i, t: np.full((64, 64), 100, np.uint8))
        sha = "c" * 64
        rm.write(v, kind="composite", width=64, height=64, fps="60/1", gear="draft", overlays_count=1, overlays_sha256=sha,
                 plates=[{"id": "P1", "at": 0.0, "dur": 0.1, "sha256": sha}], audio_src="mix", audio_input_sha256=sha,
                 aroll_sha256=sha, scenes_sha256=sha, matte={"backend": "rvm", "model_sha256": sha}, waivers=waivers)
        doc = rm.read_and_verify(v)
        assert doc["waivers"] == waivers and doc["video_sha256"] == rm.sha256_file(v)
        assert rl.verdict([], doc["waivers"], []) == ("WAIVED", 3)
        v.write_bytes(v.read_bytes() + b"x")
        _raises(InputError, rm.read_and_verify, v)
    print("[PASS] render_manifest.write / read_and_verify carry rules_ledger.collect_waivers rows; verdict WAIVED 3; edit -> InputError")


def test_occupancy_layers_drive_text_layout() -> None:
    import occupancy as occ
    import text_layout as tl
    from gate_api import InputError
    scenes = [{"id": "H", "mode": "H", "t0": 0.0, "t1": 1.0, "pip": "br"},
              {"id": "S", "mode": "S", "t0": 1.0, "t1": 2.0},
              {"id": "P", "mode": "P", "t0": 2.0, "t1": 3.0}]
    for sc in scenes:
        assert occ.scene_kind(sc) in occ.MODE_LAYERS
    anchor = tl.numeral_anchor(scenes[1], [tl.overlay_frame_box({"cx": 540, "cy": 300, "orig_w": 900, "orig_h": 120})])
    assert anchor != tl.NUMERAL_DEFAULT, "the numeral must leave the planned caption's band"
    nb = tl.numeral_box(*anchor)

    def layers(sc: dict) -> dict:
        return occ.predicted_layers(sc, nb if sc["mode"] == "S" else None)
    ovs = [{"id": "a", "src": "a.mov", "at": 0.1, "dur": 0.5, "cx": 856, "cy": 1640, "orig_w": 200, "orig_h": 80},
           {"id": "b", "src": "b.mov", "at": 1.1, "dur": 0.5, "cx": 540, "cy": 300, "orig_w": 900, "orig_h": 120}]
    new, rep = tl.place_text_safe(ovs, scenes, layers)
    assert {r["id"] for r in rep} == {"a"} and new[1] == ovs[1], (rep, new)
    assert not tl._overlap(tl.overlay_frame_box(new[0]), layers(scenes[0])["PIP"])
    _raises(InputError, tl.place_text_safe, [dict(ovs[0], orig_w=1100)], scenes, layers)
    assert tl.polarity_for("P") == "light" and tl.polarity_for("A1") == "dark" and tl.scene_polarity(scenes[2]) == "light"
    print(f"[PASS] occupancy.predicted_layers -> text_layout.place_text_safe / numeral_anchor {anchor}; no slot -> InputError")


def test_overlay_geometry_contract() -> None:
    import fast_studio_compositor as fsc
    g = fsc.overlay_geometry({"src": "p.mov", "at": 0.5, "dur": 1.0, "cx": 540, "cy": 400, "orig_w": 900, "orig_h": 300,
                              "scale": 0.5}, fsc.RenderGear.master())
    for k in ("x", "y", "w", "h", "scale", "opacity", "alpha_mul", "behind_subject", "fps"):
        assert k in g, (k, g)
    assert (g["w"], g["h"], g["fps"]) == (450, 150, 60) and abs(g["x"] - (540 - 225)) <= 1 and abs(g["y"] - (400 - 75)) <= 1, g
    print(f"[PASS] fast_studio_compositor.overlay_geometry (master gear): {({k: g[k] for k in ('x', 'y', 'w', 'h', 'fps')})}")


def test_font_manifest_for_env_status() -> None:
    import env_status
    import font_manifest as fm
    items = fm.resolve_all(strict=False)
    assert items and all({"family", "file", "license", "required", "fallback_used"} <= set(it) for it in items), items[:1]
    rows = env_status.fonts_manifest_check() if hasattr(env_status, "fonts_manifest_check") else None
    src = Path(env_status.__file__).read_text(encoding="utf-8")
    assert "resolve_all(strict=True)" in src, "env_status must call font_manifest.resolve_all (R8a)"
    print(f"[PASS] font_manifest.resolve_all: {len(items)} families with the SPEC 2.1 keys; env_status calls it"
          + (f" ({rows})" if rows is not None else ""))


def test_matte_rvm_contract() -> None:
    import os

    import matte_rvm
    from gate_api import InputError
    old = os.environ.pop("PFD_RVM_MODEL", None)
    try:
        msg = _raises(InputError, matte_rvm.resolve_model)
        assert "PFD_RVM_MODEL" in msg, msg
        with tempfile.TemporaryDirectory(prefix="pfd_if_") as td:
            m = Path(td) / "rvm.onnx"
            m.write_bytes(b"x")
            os.environ["PFD_RVM_MODEL"] = str(m)
            assert Path(matte_rvm.resolve_model()) == m
    finally:
        os.environ.pop("PFD_RVM_MODEL", None)
        if old is not None:
            os.environ["PFD_RVM_MODEL"] = old
    print("[PASS] matte_rvm.resolve_model: $PFD_RVM_MODEL or InputError (look_s_render R10a binds the same variable)")


def test_master_gate_waiver_sources() -> None:
    import delivery_checks as dc
    import master_gate as mg
    assert list(inspect.signature(dc.implicit_waivers).parameters) == ["ctx"]

    class Ctx:
        compile_summary = {"waivers_used": [{"rule": "R3b.stem_gate_blocking", "flag": "--allow-skip", "tool": "audio_levels.py"}]}
        overlays, manifest = [], {"plates": []}
    used = [{"rule": "R5a.broll_plan_preflight", "flag": "--allow-broll-reuse", "tool": "look_s_render.py"}]
    got = mg.gather_waivers(Ctx(), used + used)
    rules = [w["rule"] for w in got]
    assert rules[:2] == ["R5a.broll_plan_preflight", "R3b.stem_gate_blocking"] and len(got) == len({json.dumps(w) for w in got}), got
    print(f"[PASS] master_gate.gather_waivers: manifest + compile_summary.waivers_used + delivery_checks.implicit_waivers -> {rules}")


if __name__ == "__main__":
    raise SystemExit(_harness.main(globals()))
