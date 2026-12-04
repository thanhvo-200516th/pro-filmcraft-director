#!/usr/bin/env python3
"""matte_rvm.py (v11.0.0) — RVM (Robust Video Matting, recurrent, people-only) person matte of the A-roll (rule R10a, SPEC 2.1).

    matte_rvm.py --aroll A.mp4 --out work/alpha.npy --report work/matte_report.json [--model PATH]
                 [--fps 30] [--long-side 1280] [--downsample-ratio 0.375] [--threads 4]

Port of the v5 `matte_rvm_v5.py`. The model is never copied into the repo: `--model` defaults to `$PFD_RVM_MODEL`
(RobustVideoMatting is GPL-3.0; the v3 `rvm_mobilenetv3_fp32.onnx` is the decided model); unset or not a file -> exit 2.
Output: uint8 N x h x w alpha (.npy, the `look_s_render.py --alpha-npy` contract) at `--fps` (default 30 = the default
`--alpha-fps`), long side `--long-side` (720x1280 for a 1080x1920 A-roll). Every frame runs in order with RVM's recurrent state.
Report: {"backend": "rvm", "model_path", "model_sha256", "frames", "h", "w", "downsample_ratio", "fps", "aroll", "aroll_sha256"}.
Why RVM and not u2netp / birefnet: birefnet-portrait ~30 s / frame on CPU; u2netp is salient-object only (blobby on a dark
sweater); RVM is built for talking heads. Exit: 0 ok, 1 inference failed, 2 input error (model / A-roll / ffmpeg).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

_TOOLS = Path(__file__).resolve().parent
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

from gate_api import EXIT_INPUT, EXIT_OK, EXIT_REJECTED, InputError  # noqa: E402

VERSION = "11.0.0"
MODEL_ENV = "PFD_RVM_MODEL"
BACKEND = "rvm"
DEFAULT_FPS = 30.0
DEFAULT_LONG_SIDE = 1280
DEFAULT_DOWNSAMPLE = 0.375
PROBE_TIMEOUT_S = 120
DECODE_TIMEOUT_S = 7200


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def resolve_model(model: str | os.PathLike | None = None) -> Path:
    """--model, else $PFD_RVM_MODEL. InputError (exit 2) when neither names an existing file."""
    raw = model if model is not None else os.environ.get(MODEL_ENV)
    if not raw:
        raise InputError(f"no RVM model: pass --model or set {MODEL_ENV} (rvm_mobilenetv3_fp32.onnx; the model stays out of the repo)")
    p = Path(raw).expanduser()
    if not p.is_file():
        raise InputError(f"RVM model not found: {p} ({MODEL_ENV} / --model)")
    return p.resolve()


def probe_video(path: Path) -> tuple[int, int, float]:
    """(width, height, duration s) of the first video stream, rotation applied."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height:stream_side_data=rotation:format=duration", "-of", "json", str(path)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=PROBE_TIMEOUT_S, check=False)
    try:
        doc = json.loads(r.stdout or "{}")
        st = doc["streams"][0]
        w, h = int(st["width"]), int(st["height"])
        dur = float(doc["format"]["duration"])
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise InputError(f"{path}: no readable video stream ({r.stderr.strip()[-200:]})") from exc
    rot = next((int(sd.get("rotation", 0)) for sd in st.get("side_data_list", []) if "rotation" in sd), 0)
    return (h, w, dur) if abs(rot) % 180 == 90 else (w, h, dur)


def target_size(w: int, h: int, long_side: int) -> tuple[int, int]:
    s = long_side / float(max(w, h))
    return max(2, int(round(w * s / 2)) * 2), max(2, int(round(h * s / 2)) * 2)


def make_session(model: Path, threads: int):
    import onnxruntime as ort  # noqa: PLC0415

    o = ort.SessionOptions()
    o.intra_op_num_threads = int(threads)
    return ort.InferenceSession(str(model), sess_options=o, providers=["CPUExecutionProvider"])


def _filter_alpha_islands(alpha_u8: np.ndarray, *, thresh: int = 16, pad_px: int = 4) -> np.ndarray:
    """Keep the largest connected person component (plus a soft pad_px feather halo) and zero detached background islands."""
    import cv2  # noqa: PLC0415

    mask = (alpha_u8 >= thresh).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    if n <= 2:
        return alpha_u8
    main_lbl = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    keep = (labels == main_lbl).astype(np.uint8)
    if pad_px > 0:
        k = pad_px * 2 + 1
        keep = cv2.dilate(keep, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    out = alpha_u8.copy()
    out[keep == 0] = 0
    return out


def run_matte(aroll: Path, out_npy: Path, session, *, fps: float, size: tuple[int, int], n_max: int,
              downsample_ratio: float) -> int:
    """Decode `aroll` at fps / size, run RVM frame by frame with its recurrent state, write uint8 alpha to out_npy.
    Returns the number of frames written (the array is trimmed to it)."""
    w, h = size
    tmp = out_npy.with_name(f".{out_npy.stem}.tmp.npy")
    alpha = np.lib.format.open_memmap(tmp, mode="w+", dtype=np.uint8, shape=(n_max, h, w))
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-v", "error", "-i", str(aroll), "-vf", f"fps={fps:g},scale={w}:{h}:flags=area",
           "-frames:v", str(n_max), "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"]
    rec = [np.zeros([1, 1, 1, 1], np.float32)] * 4
    dr = np.array([downsample_ratio], np.float32)
    frame_bytes = w * h * 3
    i = 0
    t0 = time.time()
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        assert proc.stdout is not None
        while i < n_max:
            buf = proc.stdout.read(frame_bytes)
            if len(buf) < frame_bytes:
                break
            if time.time() - t0 > DECODE_TIMEOUT_S:
                raise RuntimeError(f"RVM matte exceeded {DECODE_TIMEOUT_S} s at frame {i}")
            src = (np.frombuffer(buf, np.uint8).reshape(h, w, 3).astype(np.float32) / 255.0).transpose(2, 0, 1)[None]
            _fgr, pha, *rec = session.run(None, {"src": src, "r1i": rec[0], "r2i": rec[1], "r3i": rec[2], "r4i": rec[3],
                                                 "downsample_ratio": dr})
            a_u8 = np.clip(np.asarray(pha)[0, 0] * 255.0 + 0.5, 0, 255).astype(np.uint8)
            alpha[i] = _filter_alpha_islands(a_u8)
            i += 1
            if i % 100 == 0:
                print(f"matte_rvm {i}/{n_max} {i / max(1e-6, time.time() - t0):.1f} fps", flush=True)
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=30)
    alpha.flush()
    del alpha
    if i == 0:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"ffmpeg decoded no frame of {aroll}")
    full = np.load(tmp, mmap_mode="r")
    np.save(out_npy, np.ascontiguousarray(full[:i]))
    del full
    tmp.unlink(missing_ok=True)
    return i


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=f"matte_rvm v{VERSION}: RVM person matte of the A-roll -> uint8 N x h x w .npy "
                                             f"(model via --model or ${MODEL_ENV}; exit 0 ok, 1 inference failed, 2 input error).")
    ap.add_argument("--aroll", required=True, type=Path, help="A-roll video")
    ap.add_argument("--out", required=True, type=Path, help="alpha .npy (look_s_render.py --alpha-npy)")
    ap.add_argument("--report", required=True, type=Path, help="matte_report.json (backend, model sha256, frames, size)")
    ap.add_argument("--model", help=f"RVM .onnx (default ${MODEL_ENV})")
    ap.add_argument("--fps", type=float, default=DEFAULT_FPS, help="matte frame rate (= look_s_render --alpha-fps, default 30)")
    ap.add_argument("--long-side", type=int, default=DEFAULT_LONG_SIDE, help="matte long side in px (default 1280)")
    ap.add_argument("--downsample-ratio", type=float, default=DEFAULT_DOWNSAMPLE, help="RVM downsample_ratio (default 0.375)")
    ap.add_argument("--threads", type=int, default=4, help="onnxruntime intra-op threads (default 4)")
    args = ap.parse_args(argv)
    try:
        model = resolve_model(args.model)
        if not args.aroll.is_file():
            raise InputError(f"--aroll not found: {args.aroll}")
        w0, h0, dur = probe_video(args.aroll)
        size = target_size(w0, h0, args.long_side)
        n_max = int(dur * args.fps) + 2
        session = make_session(model, args.threads)
    except InputError as exc:
        print(f"[FAIL] matte_rvm: {exc}", file=sys.stderr)
        return EXIT_INPUT
    args.out.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    try:
        frames = run_matte(args.aroll, args.out, session, fps=args.fps, size=size, n_max=n_max,
                           downsample_ratio=args.downsample_ratio)
    except (RuntimeError, ValueError, OSError) as exc:
        print(f"[FAIL] matte_rvm: {type(exc).__name__}: {exc}", file=sys.stderr)
        args.out.unlink(missing_ok=True)
        return EXIT_REJECTED
    report = {"backend": BACKEND, "model_path": str(model), "model_sha256": sha256_file(model), "frames": frames,
              "h": size[1], "w": size[0], "downsample_ratio": args.downsample_ratio, "fps": args.fps,
              "aroll": str(args.aroll.resolve()), "aroll_sha256": sha256_file(args.aroll), "seconds": round(time.time() - t0, 2),
              "version": VERSION}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"[PASS] matte_rvm -> {args.out}: {frames} frames {size[0]}x{size[1]} @ {args.fps:g} fps, model sha256 "
          f"{report['model_sha256'][:12]}..")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
