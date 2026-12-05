#!/usr/bin/env python3
"""Hard-fail QA gate: video/audio drift <= 0.25s, color_range == 'tv', zero placeholders, Safe Zone compliance."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ENGINE_DIR = Path(__file__).resolve().parent
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

from media_probe import probe_media  # noqa: E402

FORBIDDEN_TEXT_RES = (
    re.compile(r"Điểm\s+nhấn\s*\d+", re.I),
    re.compile(r"\bMong\s+muốn\b", re.I),
    re.compile(r"\bNgân\s+sách\b", re.I),
)
SAFE_ZONE_916 = {"x_min": 120, "x_max": 840, "y_min": 252, "y_max": 1216}


def check_placeholders(spec_paths: list[Path]) -> list[str]:
    errors: list[str] = []
    for p in spec_paths:
        if not p.is_file():
            continue
        raw = p.read_text(encoding="utf-8", errors="replace")
        for pat in FORBIDDEN_TEXT_RES:
            hits = pat.findall(raw)
            if hits:
                errors.append(f"placeholder_forbidden in {p.name}: {hits[:3]}")
    return errors


def check_safe_zone(beats_doc: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for b in beats_doc.get("beats") or []:
        box = b.get("overlay_box")
        if not isinstance(box, dict):
            continue
        x0, y0 = float(box.get("x", 120)), float(box.get("y", 252))
        x1, y1 = x0 + float(box.get("w", 0)), y0 + float(box.get("h", 0))
        if x0 < SAFE_ZONE_916["x_min"] or x1 > SAFE_ZONE_916["x_max"] or y0 < SAFE_ZONE_916["y_min"] or y1 > SAFE_ZONE_916["y_max"]:
            errors.append(f"safe_zone_violation in {b.get('beat_id')}: box=({x0},{y0},{x1},{y1}) outside {SAFE_ZONE_916}")
    return errors


def run_gate(master_mp4: Path, work_dir: Path | None = None) -> tuple[dict[str, Any], int]:
    findings: list[str] = []
    probe = probe_media(master_mp4)

    v_dur = probe["video_duration_s"]
    a_dur = probe["audio_duration_s"]
    if a_dur > 0 and abs(v_dur - a_dur) > 0.25:
        findings.append(f"av_duration_drift: video={v_dur:.3f}s vs audio={a_dur:.3f}s (> 0.25s)")
    if probe.get("color_range") != "tv":
        findings.append(f"color_range_invalid: got {probe.get('color_range')!r}, expected 'tv'")

    if work_dir and work_dir.is_dir():
        spec_files = [work_dir / n for n in ("beats.json", "beat_plan.md", "scene_graph.v9.json") if (work_dir / n).is_file()]
        findings.extend(check_placeholders(spec_files))
        if (work_dir / "beats.json").is_file():
            bdoc = json.loads((work_dir / "beats.json").read_text(encoding="utf-8"))
            findings.extend(check_safe_zone(bdoc))

    verdict = "PASS" if not findings else "REJECTED"
    code = 0 if not findings else 1
    report = {"verdict": verdict, "exit": code, "master": str(master_mp4), "probe": probe, "findings": findings}
    if work_dir and work_dir.is_dir():
        (work_dir / "master_gate.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report, code


def main() -> int:
    ap = argparse.ArgumentParser(description="Hard-fail QA gate for pro-filmcraft-director.")
    ap.add_argument("--master", required=True, help="Master MP4 to verify")
    ap.add_argument("--work", help="Working directory containing beats.json / beat_plan.md")
    args = ap.parse_args()
    report, code = run_gate(Path(args.master), Path(args.work) if args.work else None)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
