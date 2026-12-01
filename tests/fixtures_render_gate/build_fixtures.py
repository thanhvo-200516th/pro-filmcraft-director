#!/usr/bin/env python3
"""Rebuilds the real-run fixtures of this folder from the v10.0.0 demo run (see README.md). Not a test; run by hand:

  python3 build_fixtures.py /path/to/pfd_work/demo_v10

Needs ffmpeg. The demo master is NOT copied; only <= 0.5 s, 540x960, 30 fps crops and the plate alpha of the frame under test.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
FPS_MASTER = 60
# case -> (master time s, scene id, mode, overlay index in work/overlays_final.json, crop source: "master" | "segment")
CASES = {
    "d1_low_contrast_7p5": {"t": 7.5, "scene": "S03", "mode": "P", "overlay": 6, "src": "master", "expect": "R2a.contrast_rendered"},
    "d2_numeral_collision_28p2": {"t": 28.2, "scene": "S09", "mode": "S", "overlay": 12, "src": "master",
                                  "expect": "R1a.text_clear_exact"},
    "d3_text_over_cap_38p2": {"t": 38.2, "scene": "S12B", "mode": "A2", "overlay": 15, "src": "segment",
                              "expect": "R1b.text_clear_measured"},
    "clean_5p4": {"t": 5.4, "scene": "S02", "mode": "B", "overlay": 5, "src": "segment", "expect": None},
}
# the clean case also needs a master crop (R2a contrast is measured on master pixels)
EXTRA_MASTER = ("clean_5p4",)


def ff(args: list[str]) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True, timeout=300)


def crop(src: Path, t0: float, out: Path) -> None:
    ff(["-ss", f"{t0:.3f}", "-i", str(src), "-t", "0.5", "-an", "-vf", "scale=540:960:flags=area,fps=30", "-c:v", "libx264",
        "-preset", "veryslow", "-crf", "30", "-pix_fmt", "yuv420p", str(out)])


def main(demo: Path) -> int:
    master = demo / "demo_v10_master.mp4"
    ov_doc = json.loads((demo / "work" / "overlays_final.json").read_text(encoding="utf-8"))
    overlays = ov_doc["overlays"] if isinstance(ov_doc, dict) else ov_doc
    scenes = {s["id"]: s for s in json.loads((demo / "work" / "scenes_final.json").read_text(encoding="utf-8"))["scenes"]}
    meta = {}
    for name, c in CASES.items():
        t = c["t"]
        ov = overlays[c["overlay"]]
        n = int(round(t * FPS_MASTER))
        k = int(np.floor(n - ov["at"] * FPS_MASTER + 1e-6))
        plate = Path(ov["src"]) if Path(ov["src"]).is_file() else demo / "work" / "plates" / Path(ov["src"]).name
        a_png = HERE / f"{name}_plate_alpha.png"
        ff(["-i", str(plate), "-vf", f"select=eq(n\\,{k}),extractplanes=a", "-frames:v", "1", "-vsync", "0", str(a_png)])
        t0 = t - 0.25
        if c["src"] == "master":
            crop(master, t0, HERE / f"{name}_master.mp4")
        else:
            seg_dir = demo / "work" / "segs"
            seg = sorted(seg_dir.glob(f"{c['scene']}_*.mp4"), key=lambda p: p.stat().st_mtime)[-1]
            sc = scenes[c["scene"]]
            crop(seg, t0 - sc["start"], HERE / f"{name}_segment.mp4")
        if name in EXTRA_MASTER:
            crop(master, t0, HERE / f"{name}_master.mp4")
        meta[name] = {"t": t, "frame_in_crop": int(round(0.25 * 30)), "scene": c["scene"], "mode": c["mode"], "source": c["src"],
                      "expect_rule": c["expect"], "plate_frame": k,
                      "overlay": {key: ov[key] for key in ("at", "dur", "cx", "cy", "orig_w", "orig_h") if key in ov},
                      "scene_row": {key: scenes[c["scene"]].get(key) for key in ("id", "mode", "start", "end", "pip")}}
    (HERE / "meta.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for f in sorted(HERE.glob("*")):
        print(f"{f.stat().st_size:>9}  {f.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1])))
