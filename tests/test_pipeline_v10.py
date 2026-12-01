#!/usr/bin/env python3
"""
Tests for the v10.0.0 pipeline gaps (synthetic media only, fast, no Chrome, no network).

  01 spec_from_plan media discovery: with --media-dir = the work dir, base.mp4, segs/ clips, plates/ plates, *_master* renders and
     alpha .mov plates are never taken as the A-roll; `--aroll FILE` wins over discovery; a missing --aroll file is exit 2
  02 spec_from_plan hygiene: an ffprobe timeout or a missing binary is a clear PlanError (exit 2), not a traceback
  03 beats_from_words: anchors match diacritic-insensitively and fuzzily (ASR drops a letter, splits / merges a word), in order
     (a repeated phrase is matched after the previous beat), start / end follow the plan_text.py rules; YAML and JSON beat lists;
     every missing anchor is reported at once (exit 2); bad input is exit 2; --help
  04 look_s_glue: V1 = the base render (video only, its own duration), plates placed / timed from overlays_final (anchor = plate centre,
     position = cx, cy, scale x 100), SFX cues on scene cuts packed into non-overlapping lanes, one BGM track (gain, length capped),
     meta; the result passes the vendored fc_build validator; bad input is exit 2; --help
  05 web_plate_builder hygiene: an `fc-list` timeout raises FontError (v10.0.2 R8a; no hang, no silent pass)

Plain asserts with a `__main__` runner: `python3 tests/test_pipeline_v10.py`.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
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


def _ff(*args: str) -> None:
    subprocess.run(["ffmpeg", "-y", "-v", "error", *args], check=True, timeout=120, capture_output=True)


def _clip(path: Path, dur: float = 1.0, audio: bool = True, size: str = "108x192") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    args = ["-f", "lavfi", "-i", f"testsrc=size={size}:rate=30:duration={dur}"]
    if audio:
        args += ["-f", "lavfi", "-i", f"sine=frequency=220:sample_rate=48000:duration={dur}", "-c:a", "aac", "-shortest"]
    _ff(*args, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(path))
    return path


def _alpha_mov(path: Path, dur: float = 1.0) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    _ff("-f", "lavfi", "-i", f"color=c=red@0.5:size=64x64:rate=30:duration={dur},format=argb", "-c:v", "qtrle", str(path))
    return path


def _wav(path: Path, dur: float = 1.0) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    _ff("-f", "lavfi", "-i", f"sine=frequency=330:sample_rate=48000:duration={dur}", "-c:a", "pcm_s16le", str(path))
    return path


def _run(tool: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([PY, str(TOOLS_DIR / tool), *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=300)


def _fc_validate(spec: dict) -> None:
    sp = importlib.util.spec_from_file_location("pfd_fc_build_v10", FC_BUILD)
    fcb = importlib.util.module_from_spec(sp)
    assert sp.loader is not None
    sp.loader.exec_module(fcb)
    fcb.validate(spec)


def _plan(plate: Path) -> dict:
    return {"craft_clips": [{"name": "Kinetic 1", "src": str(plate), "at": 0.2, "dur": 0.6,
                             "motion": {"position": [540, 400], "anchor": [32, 32], "scale": 100}}]}


def _words(text: str, t0: float = 0.1, step: float = 0.3) -> list[list]:
    return [[w, round(t0 + i * step, 3), round(t0 + i * step + step * 0.9, 3)] for i, w in enumerate(text.split())]


# ------------------------------------------------------------------------------------------------- 01 spec_from_plan discovery
def test_01_spec_from_plan_discovery_and_aroll() -> None:
    import spec_from_plan as sfp
    with tempfile.TemporaryDirectory(prefix="pfd10_") as td:
        w = Path(td) / "work"
        # every derived file sorts BEFORE the real A-roll (rglob order picked base.mp4 before)
        _clip(w / "base.mp4", audio=False)
        _clip(w / "aa_master.mp4")
        _clip(w / "segs" / "s001.mp4")
        _alpha_mov(w / "plates" / "kt_01_kt01.mov")
        _alpha_mov(w / "ab_alpha_plate.mov")
        real = _clip(w / "talk.mp4", dur=1.5)
        media = sfp.discover_media(w)
        assert [p.name for p in media["video"]] == ["talk.mp4"], media["video"]
        assert sfp.pick_aroll(media["video"]) == real

        (w / "plan.json").write_text(json.dumps(_plan(w / "plates" / "kt_01_kt01.mov")), encoding="utf-8")
        (w / "words.json").write_text(json.dumps(_words("một hai ba")), encoding="utf-8")
        common = ["--plan", str(w / "plan.json"), "--words", str(w / "words.json"), "--media-dir", str(w), "--no-voice-track"]
        r = _run("spec_from_plan.py", *common, "--out", str(Path(td) / "a.craft.json"))
        assert r.returncode == 0, r.stderr[-800:]
        v1 = json.loads((Path(td) / "a.craft.json").read_text(encoding="utf-8"))["tracks"][0]["clips"][0]
        assert Path(v1["src"]).name == "talk.mp4" and abs(v1["dur"] - 1.5) < 0.05, v1

        other = _clip(Path(td) / "elsewhere" / "explicit.mp4", dur=1.2)
        r = _run("spec_from_plan.py", *common, "--aroll", str(other), "--out", str(Path(td) / "b.craft.json"))
        assert r.returncode == 0, r.stderr[-800:]
        v1 = json.loads((Path(td) / "b.craft.json").read_text(encoding="utf-8"))["tracks"][0]["clips"][0]
        assert Path(v1["src"]) == other.resolve() and abs(v1["dur"] - 1.2) < 0.05, v1

        r = _run("spec_from_plan.py", *common, "--aroll", str(Path(td) / "nope.mp4"), "--out", str(Path(td) / "c.craft.json"))
        assert r.returncode == 2 and "--aroll" in r.stderr, (r.returncode, r.stderr[-400:])
        assert "--aroll" in _run("spec_from_plan.py", "--help").stdout
    print("[PASS] 01 spec_from_plan ignores base.mp4 / segs / plates / *_master* / alpha .mov; --aroll wins; missing --aroll exit 2")


# ------------------------------------------------------------------------------------------------- 02 spec_from_plan hygiene
def test_02_spec_from_plan_timeouts_are_plan_errors() -> None:
    import spec_from_plan as sfp

    def boom_timeout(cmd, **kw):
        assert kw.get("timeout") == 120, kw.get("timeout")
        raise subprocess.TimeoutExpired(cmd, kw["timeout"])

    def boom_missing(cmd, **kw):
        raise FileNotFoundError(cmd[0])

    real = sfp.subprocess.run
    try:
        for fn, needle in ((boom_timeout, "timed out"), (boom_missing, "not found")):
            sfp.subprocess.run = fn
            for call in (lambda: sfp._probe(Path("x.mp4")),):   # v10.0.2 R3a: no voice extraction (voice_prep.py --voice)
                try:
                    call()
                except sfp.PlanError as exc:
                    assert needle in str(exc), exc
                else:
                    raise AssertionError("expected PlanError")
    finally:
        sfp.subprocess.run = real
    print("[PASS] 02 spec_from_plan: an ffprobe (120 s) timeout or missing binary -> PlanError (exit 2)")


# ------------------------------------------------------------------------------------------------- 03 beats_from_words
ASR = ("vì trên đây là video sản phẩm mà bọn mình vừa làm và phía dưới là 3 sản phẩm các hàng chụp vộ trên bàn "
       "làm việc hiện làm media tại over power agency")


def test_03_beats_from_words() -> None:
    import beats_from_words as bfw
    words = _words(ASR)
    beats = [
        (["trên", "đây", "là"], "trên|đây là", "lead"),
        (["video", "sản", "phẩm"], "video|sản phẩm", "hero"),
        (["3", "sản", "phẩm"], "3|sản phẩm", "hero"),        # 'sản phẩm' repeats: matched after the previous beat
        (["chụp", "vội"], "chụp vội|trên bàn làm việc", "whisper"),   # ASR dropped a letter: 'vộ'
        (["Media", "tai"], "Media|tại Overpower Agency", "support"),  # case / missing diacritic
        (["overpower"], "Overpower", "hero"),                  # ASR split the word: 'over power'
    ]
    out = bfw.beats_from_words(words, bfw.load_beat_specs([{"anchor": a, "text": t, "role": r} for a, t, r in beats]))
    got, matches = out["beats"], out["matches"]
    assert [m["word_index"] for m in matches] == [1, 4, 16, 21, 29, 31], matches
    assert [m["exact"] for m in matches] == [True, True, True, False, True, False], matches
    for k, (b, m) in enumerate(zip(got, matches)):  # the plan_text.py rules
        start = max(0.0, words[m["word_index"]][1] - 0.02)
        end = (words[matches[k + 1]["word_index"]][1] - 0.05) if k + 1 < len(matches) else min(words[-1][2], start + 2.6)
        end = min(end, start + 2.6)
        assert b["start_s"] == round(start, 3) and b["end_s"] == round(max(end, start + 0.6), 3), (k, b)
    assert got[0] == {"text": "trên đây là", "main_text": "trên", "accent_text": "đây là", "start_s": 0.38, "end_s": 1.25,
                      "role": "lead", "preserve_case": True}, got[0]
    assert got[-1]["accent_text"] == " " and got[-1]["text"] == "Overpower", got[-1]

    with tempfile.TemporaryDirectory(prefix="pfd10_") as td:
        d = Path(td)
        (d / "w.json").write_text(json.dumps({"words": words, "words_tl": words}, ensure_ascii=False), encoding="utf-8")
        (d / "b.yaml").write_text("- [[trên, đây, là], 'trên|đây là', lead]\n- anchor: video sản phẩm\n  text: 'video|sản phẩm'\n"
                                  "  role: hero\n", encoding="utf-8")
        r = _run("beats_from_words.py", "--words", str(d / "w.json"), "--beats", str(d / "b.yaml"), "--out", str(d / "beats.json"))
        assert r.returncode == 0, r.stderr[-600:]
        summary = json.loads(r.stdout)
        assert summary["ok"] and summary["beats"] == 2 and summary["fuzzy"] == 0, summary
        assert [b["main_text"] for b in json.loads((d / "beats.json").read_text(encoding="utf-8"))] == ["trên", "video"]

        (d / "bad.json").write_text(json.dumps([[["không", "có"], "x", "hero"], [["video"], "video", "hero"],
                                                [["cũng", "không", "có"], "y", "hero"]]), encoding="utf-8")
        r = _run("beats_from_words.py", "--words", str(d / "w.json"), "--beats", str(d / "bad.json"), "--out", str(d / "x.json"))
        assert r.returncode == 2 and "không có" in r.stderr and "cũng không có" in r.stderr, (r.returncode, r.stderr[-600:])
        assert not (d / "x.json").exists()
        (d / "broken.json").write_text("{", encoding="utf-8")
        for bad in ([str(d / "broken.json"), str(d / "b.yaml")], [str(d / "w.json"), str(d / "broken.json")],
                    [str(d / "w.json"), str(d / "missing.json")]):
            r = _run("beats_from_words.py", "--words", bad[0], "--beats", bad[1], "--out", str(d / "x.json"))
            assert r.returncode == 2, (bad, r.returncode, r.stderr[-300:])
        (d / "norole.json").write_text(json.dumps([{"anchor": "video", "text": "video"}]), encoding="utf-8")
        r = _run("beats_from_words.py", "--words", str(d / "w.json"), "--beats", str(d / "norole.json"), "--out", str(d / "x.json"))
        assert r.returncode == 2 and "role" in r.stderr, r.stderr[-300:]
        assert "--beats" in _run("beats_from_words.py", "--help").stdout
    print("[PASS] 03 beats_from_words: diacritic-insensitive + fuzzy anchors in order, plan_text timing, YAML/JSON, exit 2 lists misses")


# ------------------------------------------------------------------------------------------------- 04 look_s_glue
def _glue_inputs(d: Path) -> dict[str, Path]:
    base = _clip(d / "work" / "base.mp4", dur=2.0, audio=False)
    import render_manifest   # v10.0.2 R7e: look_s_glue binds --base to the manifest look_s_render writes for every output
    sha0 = "0" * 64
    render_manifest.write(base, kind="base", width=1080, height=1920, fps="60/1", gear="master", overlays_count=0,
                          overlays_sha256=None, plates=[], audio_src="none", audio_input_sha256=None, aroll_sha256=sha0,
                          scenes_sha256=sha0, matte={"backend": "none", "model_sha256": None}, waivers=[])
    plate_a, plate_b = _alpha_mov(d / "work" / "plates" / "kt_01.mov"), _alpha_mov(d / "work" / "plates" / "kt_02.mov")
    bgm = _wav(d / "bgm.wav", dur=1.5)
    spec = {"name": "t10", "width": 1080, "height": 1920, "fps": 60, "duration": 2.0, "meta": {"generator": "spec_from_plan 10.0.0"},
            "tracks": [
                {"type": "video", "name": "V1 · A-roll", "clips": [{"name": "A-roll", "src": str(d / "talk.mp4"), "in": 0.0, "at": 0.0,
                                                                     "dur": 2.0, "audio": False}]},
                {"type": "video", "name": "V2 · Kinetic", "clips": [
                    {"name": "K1", "src": str(plate_a), "at": 0.1, "dur": 0.5, "motion": {"position": [540, 300]}},
                    {"name": "K2", "src": str(plate_b), "at": 0.9, "dur": 0.5}]},
                {"type": "audio", "name": "A1 · Giọng (VOICE)", "clips": [{"name": "VO", "src": str(bgm), "at": 0.0, "in": 0.0, "dur": 1.5}]},
                {"type": "audio", "name": "A3 · Nhạc nền (BGM)", "clips": [{"name": "old", "src": str(bgm), "at": 0.0, "in": 0.0, "dur": 1.0}]},
            ]}
    (d / "in.craft.json").write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
    ov = {"overlays": [{"src": f"/elsewhere/plates/{plate_a.name}", "at": 0.15, "dur": 0.6, "cx": 540.0, "cy": 319.0, "orig_w": 64,
                        "orig_h": 40, "scale": 0.85},
                       {"src": str(plate_b), "at": 1.0, "dur": 0.4, "cx": 500.0, "cy": 900.0, "orig_w": 64, "orig_h": 64}],
          "screen_vfx": []}
    (d / "overlays_final.json").write_text(json.dumps(ov), encoding="utf-8")
    scenes = {"look": "S", "duration": 2.0, "scenes": [{"id": "S1", "start": 0.0, "end": 0.8}, {"id": "S2", "start": 0.8, "end": 1.4},
                                                       {"id": "S3", "start": 1.4, "end": 2.0}]}
    (d / "scenes_final.json").write_text(json.dumps(scenes), encoding="utf-8")
    for name in ("whoosh", "ting"):  # the files the sfx_auto stand-in of test 04 picks
        _wav(d / "sfx" / "02_SFX" / f"{name}.wav", dur=0.5)
    return {"base": base, "bgm": bgm, "spec": d / "in.craft.json", "ov": d / "overlays_final.json", "scenes": d / "scenes_final.json",
            "sfx": d / "sfx"}


def test_04_look_s_glue() -> None:
    import look_s_glue as lsg
    import sfx_auto
    seen = {}

    def fake_plan(events, catalog, rules, root, opening_seed):  # sfx_auto.plan stand-in: 2 overlapping sounds per cut
        seen["events"] = events
        clips = []
        for c in events["cues"]:
            clips += [{"name": f"SFX {c['t']}", "src": "02_SFX/whoosh.wav", "at": c["t"] - 0.1, "in": 0.0, "dur": 0.5, "gain_db": -6.0},
                      {"name": f"SFX b {c['t']}", "src": "02_SFX/ting.wav", "at": c["t"], "in": 0.0, "dur": 0.3, "gain_db": -9.0}]
        return {"clips": clips, "skipped": [{"cue": "transition", "t": 9.9}], "downgraded": []}

    with tempfile.TemporaryDirectory(prefix="pfd10_") as td:
        d = Path(td)
        f = _glue_inputs(d)
        out = d / "out.craft.json"
        real_plan = sfx_auto.plan
        sfx_auto.plan = fake_plan
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                rc = lsg.main(["--spec", str(f["spec"]), "--overlays", str(f["ov"]), "--base", str(f["base"]), "--scenes", str(f["scenes"]),
                               "--sfx-root", str(f["sfx"]), "--bgm", str(f["bgm"]), "--meta", "format_mode=F1", "--meta", "sub_layer_feather_px=29",
                               "--out", str(out)])
        finally:
            sfx_auto.plan = real_plan
        assert rc == 0, buf.getvalue()
        summary = json.loads(buf.getvalue())
        spec = json.loads(out.read_text(encoding="utf-8"))
        v1 = spec["tracks"][0]
        assert v1["clips"] == [{"name": "Look S base", "src": str(f["base"].resolve()), "in": 0.0, "at": 0.0, "dur": 2.0, "audio": False}], v1
        k1, k2 = spec["tracks"][1]["clips"]
        assert (k1["at"], k1["dur"]) == (0.15, 0.6) and k1["motion"] == {"position": [540.0, 319.0], "anchor": [32.0, 20.0], "scale": 85.0}, k1
        assert (k2["at"], k2["dur"]) == (1.0, 0.4) and k2["motion"] == {"position": [500.0, 900.0], "anchor": [32.0, 32.0], "scale": 100.0}, k2
        assert [c["t"] for c in seen["events"]["cues"]] == [0.8, 1.4] and seen["events"]["fps"] == 60, seen
        sfx_tracks = [t for t in spec["tracks"] if "SFX" in t["name"]]
        assert [t["name"] for t in sfx_tracks] == ["A2 · SFX 1", "A3 · SFX 2"], [t["name"] for t in spec["tracks"]]
        for t in sfx_tracks:
            assert t["type"] == "audio"
            for a, b in zip(t["clips"], t["clips"][1:]):
                assert a["at"] + a["dur"] <= b["at"] - 0.01 + 1e-9, (t["name"], a, b)
            assert all(c["src"].startswith(str(f["sfx"].resolve())) for c in t["clips"]), t["clips"]
        assert sum(len(t["clips"]) for t in sfx_tracks) == 4
        bgm_tracks = [t for t in spec["tracks"] if "BGM" in t["name"]]
        assert len(bgm_tracks) == 1 and bgm_tracks[0]["name"] == "A4 · Nhạc nền (BGM)", [t["name"] for t in spec["tracks"]]
        bc = bgm_tracks[0]["clips"][0]
        assert bc["gain_db"] == -21.0 and bc["dur"] == 1.5 and bc["src"] == str(f["bgm"].resolve()), bc
        assert spec["meta"]["look"] == "S" and spec["meta"]["format_mode"] == "F1" and spec["meta"]["sub_layer_feather_px"] == 29
        assert spec["meta"]["generator"] == "spec_from_plan 10.0.0" and spec["meta"]["glue"].startswith("look_s_glue")
        assert summary["ok"] and summary["plates_placed"] == 2 and summary["sfx_clips"] == 4 and summary["sfx_lanes"] == 2, summary
        assert any("skipped" in w for w in summary["warnings"]), summary
        _fc_validate(spec)

        # without SFX / BGM: only V1 + plates change; the input spec is not modified
        r = _run("look_s_glue.py", "--spec", str(f["spec"]), "--overlays", str(f["ov"]), "--base", str(f["base"]), "--out", str(d / "o2.craft.json"))
        assert r.returncode == 0, r.stderr[-600:]
        s2 = json.loads((d / "o2.craft.json").read_text(encoding="utf-8"))
        assert [t["name"] for t in s2["tracks"]] == ["V1 · Studio base (video only)", "V2 · Kinetic", "A1 · Giọng (VOICE)", "A3 · Nhạc nền (BGM)"]
        assert json.loads(f["spec"].read_text(encoding="utf-8"))["tracks"][0]["name"] == "V1 · A-roll"

        bad_ov = d / "bad_ov.json"
        bad_ov.write_text(json.dumps({"overlays": [{"src": "a.mov", "at": 0.1}]}), encoding="utf-8")
        for args in (["--overlays", str(bad_ov), "--base", str(f["base"])],
                     ["--overlays", str(d / "missing.json"), "--base", str(f["base"])],
                     ["--overlays", str(f["ov"]), "--base", str(d / "missing.mp4")],
                     ["--overlays", str(f["ov"]), "--base", str(f["base"]), "--sfx-root", str(f["sfx"])],   # SFX need --scenes
                     ["--overlays", str(f["ov"]), "--base", str(f["base"]), "--meta", "novalue"]):
            r = _run("look_s_glue.py", "--spec", str(f["spec"]), *args, "--out", str(d / "o3.craft.json"))
            assert r.returncode == 2, (args, r.returncode, r.stderr[-300:])
        assert "--overlays" in _run("look_s_glue.py", "--help").stdout

    lanes = lsg.pack_lanes([{"at": 0.0, "dur": 0.5}, {"at": 0.2, "dur": 0.2}, {"at": 0.5, "dur": 0.1}, {"at": 0.51, "dur": 0.1}])
    assert [[c["at"] for c in ln] for ln in lanes] == [[0.0, 0.51], [0.2, 0.5]], lanes
    print("[PASS] 04 look_s_glue: base V1 video-only, plates from overlays_final, SFX lanes on cuts, one BGM, meta; fc_build-valid; exit 2")


# ------------------------------------------------------------------------------------------------- 05 web_plate_builder hygiene
def test_05_fc_list_timeout_warns() -> None:
    import web_plate_builder as wpb

    class SlowProc:
        def __init__(self, *a, **kw):
            assert kw.get("encoding") == "utf-8" and kw.get("errors") == "replace", kw

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def communicate(self, timeout=None):
            assert timeout == 30, timeout
            raise subprocess.TimeoutExpired("fc-list", timeout)

        def kill(self):
            pass

    real = wpb.subprocess.Popen
    wpb._fc_list_files.cache_clear()
    try:
        wpb.subprocess.Popen = SlowProc
        import font_manifest
        try:   # v10.0.2 R8a: an fc-list timeout is an error (FontError), not a warning with an empty font map
            wpb._fc_list_files()
        except font_manifest.FontError as exc:
            assert "fc-list" in str(exc) and "30" in str(exc), exc
        else:
            raise AssertionError("an fc-list timeout must raise FontError (R8a)")
    finally:
        wpb.subprocess.Popen = real
        wpb._fc_list_files.cache_clear()
    print("[PASS] 05 web_plate_builder: fc-list timeout (30 s) -> FontError (R8a), no hang")


if __name__ == "__main__":
    test_01_spec_from_plan_discovery_and_aroll()
    test_02_spec_from_plan_timeouts_are_plan_errors()
    test_03_beats_from_words()
    test_04_look_s_glue()
    test_05_fc_list_timeout_warns()
    print("TẤT CẢ ĐẠT (pipeline v10.0.0)")
