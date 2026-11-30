#!/usr/bin/env python3
"""
Smoke tests for the 8 v8 modules that had no test (v10.0.0): each one imports, answers --help (exit 0) and does one tiny synthetic run
that needs no network, no Google Flow credits and no Chrome.

  01 cinema_widgets_v8      --list-templates; clamp_to_l_safe_zone keeps a box inside 1080x1920; build_stage_html is one page
  02 flow_3d_assets         extract-alpha of a green-screen PNG -> RGBA, transparent corner, cropped to the subject
  03 local_3d_props         match "ống kính quay phim" -> the camera-lens prop first (catalog only, no render)
  04 v8_compositor_fx       --dry-run of a one-overlay plan on a 1 s A-roll -> the plan summary
  05 v8_to_craft_spec       one-overlay plan -> a .craft.json that passes the vendored fc_build validator (missing plate = warning)
  06 vector_shape_plates    a 4-frame 64x64 underline -> an alpha (argb) qtrle .mov with 4 frames
  07 verbatim_caption_rail  4 words -> 100 % word coverage, NFC
  08 subject_tracker        a 1 s face-less clip -> one frame per source frame, detected_ratio 0, anchors from the fallback face

Plain asserts with a `__main__` runner: `python3 tests/test_v8_modules_smoke.py`.
"""

from __future__ import annotations

import importlib
import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = SKILL_ROOT / "scripts" / "tools"
FC_BUILD = SKILL_ROOT / "scripts" / "vendor" / "ovs_core" / "scripts" / "apps" / "craft-handoff" / "tools" / "fc_build.py"
for _p in (str(SKILL_ROOT / "scripts"), str(TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

PY = sys.executable
MODULES = ("cinema_widgets_v8", "flow_3d_assets", "local_3d_props", "v8_compositor_fx", "v8_to_craft_spec", "vector_shape_plates",
           "verbatim_caption_rail", "subject_tracker")


def _run(tool: str, *args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([PY, str(TOOLS_DIR / f"{tool}.py"), *args], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=180, cwd=cwd)


def _ok(tool: str, *args: str, cwd: Path | None = None) -> str:
    r = _run(tool, *args, cwd=cwd)
    assert r.returncode == 0, (tool, args, r.returncode, (r.stderr or r.stdout)[-800:])
    return r.stdout


def _aroll(path: Path, dur: float = 1.0) -> Path:
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc=size=108x192:rate=30:duration={dur}", "-f", "lavfi",
                    "-i", f"sine=frequency=220:sample_rate=48000:duration={dur}", "-c:a", "aac", "-shortest", "-c:v", "libx264",
                    "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(path)], check=True, capture_output=True, timeout=120)
    return path


def test_00_import_and_help() -> None:
    for m in MODULES:
        importlib.import_module(m)
        out = _ok(m, "--help")
        assert "usage" in out.lower(), (m, out[:200])
    print(f"[PASS] 00 {len(MODULES)} v8 modules import and answer --help")


def test_01_cinema_widgets_v8() -> None:
    import cinema_widgets_v8 as cw
    names = _ok("cinema_widgets_v8", "--list-templates").split()
    assert set(cw.SUPPORTED_TEMPLATES) <= set(names) and "w01_glass_numbered_pill" in names, names
    x, y, w, h = cw.clamp_to_l_safe_zone(-200, 1800, 600, 400)
    assert 0 <= x and 0 <= y and x + w <= 1080 and y + h <= 1920, (x, y, w, h)
    html = cw.build_stage_html(1080, 1920)
    assert html.lstrip().startswith("<!DOCTYPE html>") and html.count("<html") == 1
    print(f"[PASS] 01 cinema_widgets_v8: {len(names)} templates listed, L-safe-zone clamp, stage HTML")


def test_02_flow_3d_assets_extract_alpha() -> None:
    from PIL import Image
    with tempfile.TemporaryDirectory(prefix="pfd_v8s_") as td:
        src, out = Path(td) / "g.png", Path(td) / "a.png"
        im = Image.new("RGB", (64, 64), (0, 255, 0))
        im.paste((200, 30, 30), (20, 20, 44, 44))
        im.save(src)
        _ok("flow_3d_assets", "extract-alpha", str(src), str(out), "--bg", "green", "--pad", "2", "--max-size", "0")
        res = Image.open(out)
        assert res.mode == "RGBA" and res.getpixel((0, 0))[3] == 0 and max(res.size) < 64, (res.mode, res.size)
        cx, cy = res.size[0] // 2, res.size[1] // 2
        assert res.getpixel((cx, cy))[3] == 255, res.getpixel((cx, cy))
    print("[PASS] 02 flow_3d_assets extract-alpha: green screen -> RGBA, transparent corner, cropped")


def test_03_local_3d_props_match() -> None:
    hits = json.loads(_ok("local_3d_props", "match", "--text", "Ống kính quay phim sắc nét", "--top", "2"))
    assert hits and hits[0]["prop_id"] == "3d_camera_lens_glass" and len(hits) <= 2, hits[:1]
    print("[PASS] 03 local_3d_props match: camera-lens prop first (catalog only)")


def test_04_v8_compositor_fx_dry_run() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_v8s_") as td:
        d = Path(td)
        _aroll(d / "a.mp4")
        (d / "p.json").write_text(json.dumps({"aroll": str(d / "a.mp4"), "overlays": [{"src": "x.mov", "at": 0.1, "dur": 0.5}]}),
                                  encoding="utf-8")
        rep = json.loads(_ok("v8_compositor_fx", "--plan", str(d / "p.json"), "--out", str(d / "m.mp4"), "--dry-run", "--work", str(d / "w")))
        assert rep["dry_run"] is True and rep["resolution"] == [1080, 1920] and rep["overlays_count"] == 1, rep
        assert abs(rep["duration"] - 1.0) < 0.05 and rep["total_frames"] == round(rep["duration"] * 60) and not rep["needs_matte"], rep
        assert not (d / "m.mp4").exists()
    print("[PASS] 04 v8_compositor_fx --dry-run: plan summary, nothing rendered")


def test_05_v8_to_craft_spec() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_v8s_") as td:
        d = Path(td)
        _aroll(d / "a.mp4")
        (d / "p.json").write_text(json.dumps({"aroll": "a.mp4", "overlays": [{"src": "missing.mov", "at": 0.1, "dur": 0.5}]}),
                                  encoding="utf-8")
        r = _run("v8_to_craft_spec", "--plan", str(d / "p.json"), "--out", str(d / "c.craft.json"), "--work", str(d / "w"))
        assert r.returncode == 0 and "missing.mov" in r.stderr, (r.returncode, r.stderr[-500:])
        spec = json.loads((d / "c.craft.json").read_text(encoding="utf-8"))
        names = [t["name"] for t in spec["tracks"]]
        assert names[0].startswith("V1") and any("VOICE" in n for n in names), names
        assert spec["tracks"][0]["clips"][0]["audio"] is False
        sp = importlib.util.spec_from_file_location("pfd_fc_build_v8s", FC_BUILD)
        fcb = importlib.util.module_from_spec(sp)
        assert sp.loader is not None
        sp.loader.exec_module(fcb)
        fcb.validate(spec)
        r = _run("v8_to_craft_spec", "--plan", str(d / "nope.json"), "--out", str(d / "x.craft.json"))
        assert r.returncode == 2, r.returncode
    print("[PASS] 05 v8_to_craft_spec: fc_build-valid spec (V1 audio:false + VOICE), missing plate warned, bad plan exit 2")


def test_06_vector_shape_plates() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_v8s_") as td:
        out = Path(td) / "ul.mov"
        _ok("vector_shape_plates", "underline", "--out", str(out), "--width", "64", "--height", "64", "--p0", "4,32", "--p1", "60,32",
            "--frames", "4", "--codec", "qtrle")
        r = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-show_entries", "stream=pix_fmt,width,nb_read_frames", "-of",
                            "json", str(out)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, check=True)
        st = json.loads(r.stdout)["streams"][0]
        assert st["pix_fmt"] == "argb" and st["width"] == 64 and int(st["nb_read_frames"]) == 4, st
    print("[PASS] 06 vector_shape_plates: 4-frame 64x64 alpha qtrle underline")


def test_07_verbatim_caption_rail() -> None:
    import unicodedata
    with tempfile.TemporaryDirectory(prefix="pfd_v8s_") as td:
        d = Path(td)
        words = [["một", 0.1, 0.3], ["hai", 0.35, 0.6], ["ba.", 0.7, 0.9], [unicodedata.normalize("NFD", "bốn"), 1.5, 1.8]]
        (d / "w.json").write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")
        rep = json.loads(_ok("verbatim_caption_rail", "--words", str(d / "w.json"), "--out", str(d / "rail.json")).strip().splitlines()[-1])
        assert rep["word_coverage_pct"] == "100.0%" and rep["total_words"] == 4 and rep["nfc_verified"] is True, rep
        text = (d / "rail.json").read_text(encoding="utf-8")
        assert unicodedata.normalize("NFC", "bốn") in text and unicodedata.normalize("NFD", "bốn") not in text
    print("[PASS] 07 verbatim_caption_rail: 100 % word coverage, NFC output")


def test_08_subject_tracker() -> None:
    import subject_tracker as st
    with tempfile.TemporaryDirectory(prefix="pfd_v8s_") as td:
        d = Path(td)
        _aroll(d / "a.mp4")
        rep = json.loads(_ok("subject_tracker", "--input", str(d / "a.mp4"), "--out", str(d / "t.json"), "--sample-fps", "5"))
        assert rep["frame_count"] == 30 and rep["detected_ratio"] == 0.0 and (rep["width"], rep["height"]) == (108, 192), rep
        track = json.loads((d / "t.json").read_text(encoding="utf-8"))
        fd = st.sample_track_at(track, 0.5)
        for anchor in st.SUPPORTED_ANCHORS:
            x, y = st.compute_anchor_xy(fd, anchor, 1080, 1920)
            assert -1080 <= x <= 2160 and -1920 <= y <= 3840, (anchor, x, y)
        assert _run("subject_tracker", "--input", str(d / "nope.mp4"), "--out", str(d / "x.json")).returncode == 2
    print("[PASS] 08 subject_tracker: face-less clip -> fallback track, every anchor computable, missing input exit 2")


if __name__ == "__main__":
    test_00_import_and_help()
    test_01_cinema_widgets_v8()
    test_02_flow_3d_assets_extract_alpha()
    test_03_local_3d_props_match()
    test_04_v8_compositor_fx_dry_run()
    test_05_v8_to_craft_spec()
    test_06_vector_shape_plates()
    test_07_verbatim_caption_rail()
    test_08_subject_tracker()
    print("TẤT CẢ ĐẠT (v8 modules smoke)")
