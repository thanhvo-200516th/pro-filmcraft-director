#!/usr/bin/env python3
"""R7e.render_manifest_contract (G3): render_manifest.write / read_and_verify and look_s_glue's --base binding.

Negative controls (each must be caught): a base render with overlays -> glue exit 2; one byte of the base edited after render ->
glue exit 2; the sidecar deleted -> glue exit 2; a schema violation -> write raises. Positive: a bound base -> glue exit 0 with
meta.look "S" + audio_profile_required "studio_14" (R3d) and the base waivers carried into meta.waivers (M3).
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

import look_s_glue  # noqa: E402
import render_manifest as rm  # noqa: E402
from gate_api import InputError  # noqa: E402

SHA = "ab" * 32


def _fields(**over) -> dict:
    base = {"kind": "base", "width": 108, "height": 192, "fps": "60/1", "gear": "draft", "overlays_count": 0,
            "overlays_sha256": None, "plates": [], "audio_src": "none", "audio_input_sha256": None, "aroll_sha256": SHA,
            "scenes_sha256": SHA, "matte": {"backend": "rvm", "model_sha256": SHA},
            "waivers": [{"rule": "R5a.broll_plan_preflight", "flag": "--allow-broll-reuse", "tool": "look_s_render.py"}]}
    base.update(over)
    return base


def _video(path: Path) -> Path:
    return sm.video(path, 0.5, 108, 192, 60, lambda i, t: np.full((192, 108), 90 + i, np.uint8))


def _glue_files(d: Path, base: Path) -> list[str]:
    plate = d / "kt_01.mov"
    plate.write_bytes(b"plate")
    spec = {"name": "t", "fps": 60, "duration": 0.5, "width": 108, "height": 192,
            "tracks": [{"type": "video", "name": "V1 · A-roll", "clips": [{"name": "a", "src": str(base), "at": 0, "dur": 0.5}]},
                       {"type": "video", "name": "V2 · Kinetic", "clips": [{"name": "k", "src": str(plate), "at": 0.1, "dur": 0.2}]}]}
    (d / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
    ov = [{"src": str(plate), "at": 0.1, "dur": 0.2, "cx": 54, "cy": 96, "orig_w": 50, "orig_h": 20}]
    (d / "ov.json").write_text(json.dumps(ov), encoding="utf-8")
    return ["--spec", str(d / "spec.json"), "--overlays", str(d / "ov.json"), "--base", str(base), "--out", str(d / "out.json")]


def _glue(argv: list[str]) -> tuple[int, str]:
    err = io.StringIO()
    with redirect_stdout(io.StringIO()), redirect_stderr(err):
        rc = look_s_glue.main(argv)
    return rc, err.getvalue()


def test_write_read_roundtrip() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_rm_") as td:
        v = _video(Path(td) / "base.mp4")
        side = rm.write(v, **_fields())
        assert side == Path(str(v) + ".render.json") and side.is_file()
        doc = rm.read_and_verify(v)
        assert doc["video_sha256"] == rm.sha256_file(v) and doc["kind"] == "base" and doc["version"] == rm.VERSION
    print("[PASS] write computes video_sha256; read_and_verify returns the manifest")


def test_write_rejects_bad_fields() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_rm_") as td:
        v = _video(Path(td) / "base.mp4")
        bad = [dict(_fields(), kind="preview"), dict(_fields(), overlays_count=2), dict(_fields(), fps=60),
               {k: x for k, x in _fields().items() if k != "matte"}, dict(_fields(), extra=1),
               dict(_fields(), audio_src="mix", audio_input_sha256=None), dict(_fields(), video_sha256=SHA)]
        for b in bad:
            try:
                rm.write(v, **b)
            except InputError:
                continue
            raise AssertionError(f"write accepted {b}")
    print("[PASS] schema violations raise InputError")


def test_read_and_verify_catches_tampering() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_rm_") as td:
        v = _video(Path(td) / "base.mp4")
        rm.write(v, **_fields())
        with open(v, "r+b") as fh:
            fh.seek(-1, 2)
            last = fh.read(1)
            fh.seek(-1, 2)
            fh.write(bytes([last[0] ^ 0xFF]))
        for setup in ("edited", "deleted"):
            if setup == "deleted":
                rm.sidecar_path(v).unlink()
            try:
                rm.read_and_verify(v)
            except InputError:
                continue
            raise AssertionError(f"read_and_verify accepted a {setup} binding")
    print("[PASS] edited video / deleted sidecar -> InputError")


def test_r7e_glue_rejects_overlays_base() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_rm_") as td:
        d = Path(td)
        v = _video(d / "comp.mp4")
        rm.write(v, **_fields(kind="composite", overlays_count=1, overlays_sha256=SHA,
                              plates=[{"id": "kt_01", "at": 0.1, "dur": 0.2, "sha256": SHA}]))
        rc, err = _glue(_glue_files(d, v))
        assert rc == 2 and "R7e" in err, (rc, err)
    print("[PASS] glue on a render with overlays -> exit 2")


def test_r7e_glue_rejects_edited_base() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_rm_") as td:
        d = Path(td)
        v = _video(d / "base.mp4")
        rm.write(v, **_fields())
        with open(v, "ab") as fh:
            fh.write(b"\0")
        rc, err = _glue(_glue_files(d, v))
        assert rc == 2 and "sha256 mismatch" in err, (rc, err)
    print("[PASS] glue on a base edited after render -> exit 2")


def test_r7e_glue_rejects_missing_sidecar() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_rm_") as td:
        d = Path(td)
        v = _video(d / "base.mp4")
        rc, err = _glue(_glue_files(d, v))
        assert rc == 2 and "manifest missing" in err, (rc, err)
    print("[PASS] glue on a base without sidecar -> exit 2")


def test_r7e_glue_bound_base_ok() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_rm_") as td:
        d = Path(td)
        v = _video(d / "base.mp4")
        rm.write(v, **_fields())
        rc, err = _glue(_glue_files(d, v))
        assert rc == 0, (rc, err)
        meta = json.loads((d / "out.json").read_text(encoding="utf-8"))["meta"]
        assert meta["look"] == "S" and meta["audio_profile_required"] == "studio_14", meta
        assert meta["waivers"] == _fields()["waivers"] and meta["base_render_sha256"] == rm.sha256_file(v), meta
        rc, err = _glue(_glue_files(d, v) + ["--meta", "audio_profile_required=platform"])
        assert rc == 2 and "R3d" in err, (rc, err)
    print("[PASS] bound base -> exit 0, Look S profile lock + base waivers in meta; --meta cannot unlock the profile")


if __name__ == "__main__":
    raise SystemExit(_harness.main(globals()))
