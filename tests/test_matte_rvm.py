#!/usr/bin/env python3
"""matte_rvm.py (G3 tool for R10a.matte_source_islands): the RVM model comes only from --model / $PFD_RVM_MODEL.

Negative controls: PFD_RVM_MODEL unset -> exit 2 and no alpha; --model naming a missing file -> exit 2; env_status reports
rvm_model MISSING (required) without the model. Positive: with a model file and an in-process stub session (the real RVM
inference runs under run_all --release), the output is uint8 N x h x w at 30 fps / 720x1280 and matte_report.json names
backend "rvm" with the model sha256.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Iterator

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _harness  # noqa: E402
import synth_media as sm  # noqa: E402

import numpy as np  # noqa: E402

import matte_rvm  # noqa: E402

sys.path.insert(0, str(_harness.SKILL_ROOT / "scripts"))
import env_status  # noqa: E402


@contextlib.contextmanager
def _env(value: str | None) -> Iterator[None]:
    old = os.environ.get(matte_rvm.MODEL_ENV)
    if value is None:
        os.environ.pop(matte_rvm.MODEL_ENV, None)
    else:
        os.environ[matte_rvm.MODEL_ENV] = value
    try:
        yield
    finally:
        if old is None:
            os.environ.pop(matte_rvm.MODEL_ENV, None)
        else:
            os.environ[matte_rvm.MODEL_ENV] = old


class _StubSession:
    """Stands in for the onnxruntime RVM session: checks the input contract, returns alpha 0.5 and the recurrent state."""

    def __init__(self) -> None:
        self.calls = 0

    def run(self, _names, feeds):
        src = feeds["src"]
        assert src.dtype == np.float32 and src.shape[:2] == (1, 3) and 0.0 <= float(src.min()) and float(src.max()) <= 1.0
        assert feeds["downsample_ratio"].tolist() == [np.float32(0.375)]
        self.calls += 1
        h, w = src.shape[2:]
        return [np.zeros((1, 3, h, w), np.float32), np.full((1, 1, h, w), 0.5, np.float32), *[np.zeros((1, 1, 1, 1), np.float32)] * 4]


def _run(argv: list[str]) -> tuple[int, str]:
    err = io.StringIO()
    with redirect_stdout(io.StringIO()), redirect_stderr(err):
        rc = matte_rvm.main(argv)
    return rc, err.getvalue()


def _aroll(d: Path) -> Path:
    return sm.video(d / "aroll.mp4", 0.3, 1080, 1920, 30, lambda i, t: np.full((1920, 1080), 70, np.uint8))


def test_r10a_model_unset_exit2() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_rvm_") as td, _env(None):
        d = Path(td)
        rc, err = _run(["--aroll", str(_aroll(d)), "--out", str(d / "alpha.npy"), "--report", str(d / "r.json")])
        assert rc == 2 and "PFD_RVM_MODEL" in err and not (d / "alpha.npy").exists(), (rc, err)
        rc, err = _run(["--aroll", str(d / "aroll.mp4"), "--out", str(d / "alpha.npy"), "--report", str(d / "r.json"),
                        "--model", str(d / "nope.onnx")])
        assert rc == 2 and "not found" in err, (rc, err)
    print("[PASS] PFD_RVM_MODEL unset / --model missing -> exit 2, no alpha written")


def test_r10a_env_status_requires_model() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_rvm_") as td:
        with _env(None):
            c = env_status.rvm_check()
            assert c["status"] == "MISSING" and c["required"] is True, c
        model = Path(td) / "rvm.onnx"
        model.write_bytes(b"onnx")
        with _env(str(model)):
            c = env_status.rvm_check()
            assert c["status"] == "OK" and c["detail"] == str(model.resolve()), c
    print("[PASS] env_status rvm_model: MISSING (required) without the model, OK with $PFD_RVM_MODEL")


def test_matte_contract_with_stub_session() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_rvm_") as td, _env(None):
        d = Path(td)
        model = d / "rvm.onnx"
        model.write_bytes(b"not-a-real-model")
        stub = _StubSession()
        with _harness.patched((matte_rvm, "make_session"), lambda m, t: stub):
            with _env(str(model)):
                rc, err = _run(["--aroll", str(_aroll(d)), "--out", str(d / "alpha.npy"), "--report", str(d / "r.json")])
        assert rc == 0, (rc, err)
        a = np.load(d / "alpha.npy")
        assert a.dtype == np.uint8 and a.shape == (stub.calls, 1280, 720) and 8 <= a.shape[0] <= 10, a.shape
        assert int(a.min()) == int(a.max()) == 128
        rep = json.loads((d / "r.json").read_text(encoding="utf-8"))
        assert rep["backend"] == "rvm" and rep["model_sha256"] == matte_rvm.sha256_file(model), rep
        assert (rep["frames"], rep["h"], rep["w"], rep["fps"]) == (a.shape[0], 1280, 720, 30.0), rep
    print("[PASS] stub RVM session: uint8 N x 1280 x 720 alpha at 30 fps; report backend rvm + model sha256")


if __name__ == "__main__":
    raise SystemExit(_harness.main(globals()))
