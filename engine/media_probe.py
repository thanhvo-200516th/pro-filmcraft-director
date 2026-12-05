#!/usr/bin/env python3
"""Measure-First media prober: exact float src_fps (never int), duration, luma/contrast, and face position."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any


def _parse_fps(rate_str: str) -> float:
    s = (rate_str or "").strip()
    if "/" in s:
        a, b = s.split("/", 1)
        den = float(b)
        return round(float(a) / den, 6) if den > 0 else 30.0
    return round(float(s), 6) if s else 30.0


def probe_media(video_path: Path) -> dict[str, Any]:
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration,bit_rate:stream=codec_type,codec_name,width,height,r_frame_rate,avg_frame_rate,color_range,sample_rate,channels,duration",
        "-of", "json", str(video_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed on {video_path}: {proc.stderr.strip()}")
    data = json.loads(proc.stdout)
    streams = data.get("streams") or []
    v = next((s for s in streams if s.get("codec_type") == "video"), {})
    a = next((s for s in streams if s.get("codec_type") == "audio"), {})

    src_fps = _parse_fps(v.get("avg_frame_rate") or v.get("r_frame_rate") or "30/1")
    v_dur = float(v.get("duration") or (data.get("format") or {}).get("duration") or 0.0)
    a_dur = float(a.get("duration") or 0.0) if a else 0.0
    width = int(v.get("width") or 1080)
    height = int(v.get("height") or 1920)

    mean_luma = 128.0
    fg_bg_contrast = 40.0
    face_box: dict[str, int] | None = None
    try:
        import cv2
        import numpy as np
        cap = cv2.VideoCapture(str(video_path))
        ok, frame = cap.read()
        cap.release()
        if ok and frame is not None:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            h0, w0 = gray.shape[:2]
            mean_luma = round(float(np.mean(gray)), 2)
            fg = float(np.mean(gray[int(h0 * 0.25):int(h0 * 0.75), int(w0 * 0.25):int(w0 * 0.75)]))
            bg = float(np.mean(gray[:int(h0 * 0.20), :]))
            fg_bg_contrast = round(abs(fg - bg), 2)
            xml = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
            if xml.is_file():
                cas = cv2.CascadeClassifier(str(xml))
                faces = cas.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=5, minSize=(48, 48))
                if len(faces) > 0:
                    fx, fy, fw, fh = [int(x) for x in sorted(faces, key=lambda r: r[2] * r[3], reverse=True)[0]]
                    face_box = {"x": fx, "y": fy, "w": fw, "h": fh, "crown_y": max(0, fy - int(fh * 0.35))}
    except Exception as exc:
        sys.stderr.write(f"[media_probe] visual probe fallback: {exc}\n")

    allow_behind_matte = bool(mean_luma >= 65.0 and fg_bg_contrast >= 25.0)
    return {
        "path": str(video_path.resolve()),
        "width": width,
        "height": height,
        "src_fps": src_fps,
        "video_duration_s": round(v_dur, 4),
        "audio_duration_s": round(a_dur, 4),
        "color_range": v.get("color_range"),
        "sample_rate": int(a.get("sample_rate") or 0) if a else 0,
        "channels": int(a.get("channels") or 0) if a else 0,
        "mean_luma": mean_luma,
        "fg_bg_contrast": fg_bg_contrast,
        "allow_behind_matte": allow_behind_matte,
        "face_box": face_box,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Measure-First media probe (float src_fps, duration, luma, face_box).")
    ap.add_argument("--input", required=True, help="Input video path")
    ap.add_argument("--out", help="Optional output JSON path")
    args = ap.parse_args()
    res = probe_media(Path(args.input))
    text = json.dumps(res, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
