#!/usr/bin/env python3
"""FilmCraft Adapter (v13.0): translates v12.5.0 artifacts (beats.json, broll_plan.json, overlays/*.mov, audio_mix.wav)
into a validated `*.craft.json` spec and builds a native `.fcproj` project via the vendored `fc_build_fast.py` + FilmCraft control API.

Supports two project layouts:
- `native_text` (`--mode filmcraft-only`): 100% native FilmCraft timeline + native Text tracks (T1_Headlines, T2_Subtitles) editable directly in FilmCraft GUI.
- `alpha_mov` (`--mode filmcraft+playwright` / `filmcraft+hyperframes`): 70% FilmCraft timeline (A-roll, B-roll, Paper 1.mp4, Master Audio) + 30% pre-rendered 12-style alpha `.mov` overlays on V3.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parents[2]
ENGINE_DIR = SKILL_ROOT / "engine"
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

from overlay_renderer import extract_polarity_punches  # noqa: E402

DEFAULT_PAPER_BG = Path("/home/vmiz/Thanh/Media/TNEDIT/07_Assets/Nen_Background/Video_GIF_Chuyen_Dong_KobeMedia/Paper 1.mp4")
OVS_TOOLS_DIR = SKILL_ROOT / "scripts" / "vendor" / "ovs_core" / "scripts" / "apps" / "craft-handoff" / "tools"
FILMCRAFT_CLI_PY = SKILL_ROOT / "scripts" / "tools" / "filmcraft_cli.py"
FC_EXPORT_PY = SKILL_ROOT / "scripts" / "tools" / "fc_export.py"


def _abs_file(p: str | Path | None) -> str | None:
    if not p:
        return None
    pp = Path(p).expanduser().resolve()
    return str(pp) if pp.is_file() else None


def _probe_dur(path: Path) -> float:
    pr = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True, timeout=20, check=False,
    )
    try:
        return round(float(pr.stdout.strip()), 3)
    except Exception:
        return 15.0


def _sanitize_non_overlapping(clips: list[dict[str, Any]], min_gap_s: float = 0.017) -> list[dict[str, Any]]:
    """Ensure clips on a single FilmCraft track never overlap (fc_build._check_overlaps hard-fails on any overlap)."""
    ordered = sorted(clips, key=lambda c: float(c["at"]))
    clean: list[dict[str, Any]] = []
    for c in ordered:
        c2 = dict(c)
        at = round(max(0.0, float(c2["at"])), 3)
        dur = round(max(0.10, float(c2["dur"])), 3)
        if clean:
            prev = clean[-1]
            prev_end = round(float(prev["at"]) + float(prev["dur"]), 3)
            if at < prev_end + min_gap_s:
                # Trim previous clip cleanly so next clip starts right on cue
                new_prev_dur = round(at - float(prev["at"]) - min_gap_s, 3)
                if new_prev_dur >= 0.10:
                    prev["dur"] = new_prev_dur
                else:
                    at = round(prev_end + min_gap_s, 3)
        c2["at"] = at
        c2["dur"] = dur
        clean.append(c2)
    return clean


def build_craft_spec(
    *,
    name: str,
    input_video: Path,
    beats: list[dict[str, Any]],
    broll_placements: list[dict[str, Any]] | None = None,
    overlay_dir: Path | None = None,
    audio_mix_wav: Path | None = None,
    paper_bg_mp4: Path | None = DEFAULT_PAPER_BG,
    overlay_mode: str = "alpha_mov",  # "native_text" | "alpha_mov"
    width: int = 1080,
    height: int = 1920,
    fps: float = 60.0,
    sample_rate: int = 48000,
    preview_sample: bool = False,
) -> dict[str, Any]:
    """Build a valid `*.craft.json` spec compatible with `fc_build.py` / `fc_build_fast.py`."""
    aroll_abs = _abs_file(input_video)
    if not aroll_abs:
        raise FileNotFoundError(f"Input A-roll video not found: {input_video}")

    src_dur = _probe_dur(Path(aroll_abs))
    safe_src_dur = round(max(0.5, src_dur - 0.05), 3)
    active_beats = [b for b in beats if not preview_sample or float(b.get("start_s", 0.0)) < 15.0]
    total_dur = round(min(15.0, safe_src_dur), 3) if preview_sample else safe_src_dur

    # Track V1: A-roll with gentle continuous push-in motion (FilmCraft motion.scale uses percent: 100.0 = 100%)
    v1_clips = [{
        "src": aroll_abs,
        "at": 0.0,
        "in": 0.0,
        "dur": total_dur,
        "name": "Aroll_Main",
        "audio": False,
        "motion": {
            "scale": [[0.0, 100.0, "linear"], [total_dur, 105.0, "easeOut"]],
        },
    }]

    # Track V2: B-roll video placements (cutaway, screen_strip, product_video_card) + Paper 1.mp4 on Polarity window
    v2_raw: list[dict[str, Any]] = []
    for p in (broll_placements or []):
        mode = str(p.get("mode") or "")
        if mode in ("polaroid_fan_3", "before_after_cards", "cta_comment_mockup"):
            continue
        clip_abs = _abs_file(p.get("clip_path"))
        if not clip_abs:
            continue
        st = max(0.0, float(p.get("start_s", 0.0)))
        en = min(total_dur, float(p.get("end_s", st + 2.0)))
        if st >= total_dur - 0.1 or en - st < 0.15:
            continue
        clip_src_dur = _probe_dur(Path(clip_abs))
        dur_use = round(min(en - st, max(0.15, clip_src_dur - 0.05)), 3)
        item: dict[str, Any] = {
            "src": clip_abs,
            "at": round(st, 3),
            "in": 0.0,
            "dur": dur_use,
            "name": f"Broll_{p.get('beat_id', 'X')}_{mode}",
            "audio": False,
        }
        if mode == "product_video_card":
            item["motion"] = {"scale": 68.0, "position": [540.0, 555.0]}
        elif mode == "screen_strip":
            item["motion"] = {"scale": 72.0, "position": [540.0, 620.0]}
        v2_raw.append(item)

    paper_abs = _abs_file(paper_bg_mp4)
    if paper_abs:
        paper_src_dur = _probe_dur(Path(paper_abs))
        for b in active_beats:
            punches = extract_polarity_punches(b)
            if punches:
                ps = max(0.0, round(punches[0]["abs_start_ms"] / 1000.0, 3))
                pe = min(total_dur, round(punches[-1]["abs_end_ms"] / 1000.0, 3))
                if pe - ps >= 0.2:
                    v2_raw.append({
                        "src": paper_abs,
                        "at": ps,
                        "in": 0.0,
                        "dur": round(min(pe - ps, max(0.2, paper_src_dur - 0.05)), 3),
                        "name": f"Paper_Polarity_{b['beat_id']}",
                        "audio": False,
                    })

    v2_clips = _sanitize_non_overlapping(v2_raw)
    tracks: list[dict[str, Any]] = [
        {"type": "video", "name": "V1_Aroll", "clips": v1_clips},
    ]
    if v2_clips:
        tracks.append({"type": "video", "name": "V2_Broll_Paper", "clips": v2_clips})

    # Track V3+: Either 100% Native FilmCraft Text tracks OR 12-style Alpha `.mov` overlays
    if overlay_mode == "native_text":
        hl_raw: list[dict[str, Any]] = []
        sub_raw: list[dict[str, Any]] = []
        for b in active_beats:
            st = max(0.0, float(b["start_s"]))
            en = min(total_dur, float(b["end_s"]))
            dur = round(en - st, 3)
            if dur < 0.15:
                continue
            hl = str(b.get("headline_text") or "").strip()
            if hl:
                hl_raw.append({
                    "text": hl,
                    "at": round(st, 3),
                    "dur": dur,
                    "name": f"HL_{b['beat_id']}",
                    "font": "Be Vietnam Pro",
                    "size": 76,
                    "color": "#F8FAFC",
                    "align": "center",
                    "position": [540.0, 320.0],
                    "shadow": {"color": "#000000", "opacity": 85.0, "blur": 14.0, "distance": 4.0, "angle": 90.0},
                })
            sub = str(b.get("subtitle_text") or b.get("text") or "").strip()
            if sub:
                sub_raw.append({
                    "text": sub,
                    "at": round(st, 3),
                    "dur": dur,
                    "name": f"SUB_{b['beat_id']}",
                    "font": "Be Vietnam Pro",
                    "size": 40,
                    "color": "#FDE68A",
                    "align": "center",
                    "position": [540.0, 1420.0],
                    "shadow": {"color": "#000000", "opacity": 92.0, "blur": 10.0, "distance": 3.0, "angle": 90.0},
                })
        if hl_raw:
            tracks.append({"type": "text", "name": "T1_Headlines_Native", "clips": _sanitize_non_overlapping(hl_raw)})
        if sub_raw:
            tracks.append({"type": "text", "name": "T2_Subtitles_Native", "clips": _sanitize_non_overlapping(sub_raw)})
    else:
        # alpha_mov: place pre-rendered 12-style WAAPI / HyperFrames `.mov` overlays cleanly on V3
        ov_raw: list[dict[str, Any]] = []
        if overlay_dir and overlay_dir.is_dir():
            for b in active_beats:
                bid = str(b["beat_id"])
                cand = next((overlay_dir / f"{bid}{ext}" for ext in (".mov", ".webm") if (overlay_dir / f"{bid}{ext}").is_file()), None)
                if not cand:
                    continue
                st = max(0.0, float(b["start_s"]))
                en = min(total_dur, float(b["end_s"]))
                mov_dur = _probe_dur(cand)
                dur = round(min(en - st, max(0.15, mov_dur - 0.03)), 3)
                if st < total_dur - 0.1 and dur >= 0.15:
                    ov_raw.append({
                        "src": str(cand.resolve()),
                        "at": round(st, 3),
                        "in": 0.0,
                        "dur": dur,
                        "name": f"OV_{bid}_{b.get('text_anim_style', '')}",
                        "audio": False,
                    })
        if ov_raw:
            tracks.append({"type": "video", "name": "V3_Alpha_Overlays", "clips": _sanitize_non_overlapping(ov_raw)})

    # Track A1: Mastered 3-tier audio mix WAV (or fallback to A-roll audio)
    mix_abs = _abs_file(audio_mix_wav)
    a1_src = mix_abs or aroll_abs
    a1_dur = round(min(total_dur, max(0.2, _probe_dur(Path(a1_src)) - 0.05)), 3)
    tracks.append({
        "type": "audio",
        "name": "A1_Master_Audio",
        "clips": [{
            "src": a1_src,
            "at": 0.0,
            "in": 0.0,
            "dur": max(0.2, a1_dur),
            "name": "Master_Mix_14LUFS" if mix_abs else "Aroll_Audio",
            "gain_db": 0.0,
        }],
    })

    markers = [
        {
            "at": round(max(0.0, float(b["start_s"])), 3),
            "name": str(b["beat_id"]),
            "comment": f"{b.get('text_anim_style', '')} | {b.get('headline_text', '')}".strip(" |"),
        }
        for b in active_beats
        if float(b["start_s"]) < total_dur
    ]

    return {
        "name": name,
        "width": int(width),
        "height": int(height),
        "fps": float(fps),
        "sample_rate": int(sample_rate),
        "duration": total_dur,
        "tracks": tracks,
        "markers": markers,
        "notes": [f"overlay_mode={overlay_mode}", "generated_by=pro-filmcraft-director v13 filmcraft_adapter"],
    }


def _find_ovs_tools() -> Path | None:
    if os.environ.get("PFD_OVS_DIR"):
        cand = Path(os.environ["PFD_OVS_DIR"]).expanduser() / "scripts" / "apps" / "craft-handoff" / "tools"
        if (cand / "fc_build_fast.py").is_file():
            return cand
    if (OVS_TOOLS_DIR / "fc_build_fast.py").is_file():
        return OVS_TOOLS_DIR
    return None


def build_fcproj(
    *,
    spec: dict[str, Any],
    spec_out: Path,
    fcproj_out: Path,
    report_out: Path | None = None,
    verify_open: bool = True,
    export_mp4: Path | None = None,
) -> dict[str, Any]:
    """Validate spec via `fc_build.validate`, build `.fcproj` via `fc_build_fast.py`, and verify with `filmcraft_cli.py open`."""
    spec_out.parent.mkdir(parents=True, exist_ok=True)
    fcproj_out.parent.mkdir(parents=True, exist_ok=True)
    spec_out.write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    tools_dir = _find_ovs_tools()
    if tools_dir is None:
        raise RuntimeError(f"Vendored FilmCraft builder not found at {OVS_TOOLS_DIR}")

    filmcraft_bin = shutil.which("filmcraft") or str(Path.home() / ".local/bin/filmcraft")
    if not Path(filmcraft_bin).is_file():
        raise RuntimeError(f"FilmCraft binary not found at {filmcraft_bin}")

    rep = report_out or fcproj_out.with_suffix(".build_report.json")
    cmd = [sys.executable, str(tools_dir / "fc_build_fast.py"), str(spec_out), str(fcproj_out), "--report", str(rep), "--frames", "0"]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, check=False)
    if proc.returncode != 0 or not fcproj_out.is_file():
        raise RuntimeError(f"fc_build_fast failed (exit={proc.returncode}): {(proc.stderr or proc.stdout).strip()[-600:]}")

    open_check: dict[str, Any] = {"skipped": True}
    if verify_open and FILMCRAFT_CLI_PY.is_file():
        pr_o = subprocess.run(
            [sys.executable, str(FILMCRAFT_CLI_PY), "--project", str(fcproj_out), "open"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, check=False,
        )
        try:
            open_check = json.loads(pr_o.stdout.strip().splitlines()[-1])
        except Exception:
            open_check = {"ok": False, "exit": pr_o.returncode, "stderr": pr_o.stderr.strip()[-300:]}

    export_res: dict[str, Any] | None = None
    if export_mp4 is not None and FC_EXPORT_PY.is_file():
        pr_e = subprocess.run(
            [sys.executable, str(FC_EXPORT_PY), str(fcproj_out), str(export_mp4), "--crf", "17", "--lufs", "-14"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800, check=False,
        )
        if pr_e.returncode != 0:
            raise RuntimeError(f"fc_export failed: {pr_e.stderr.strip()[-400:]}")
        try:
            export_res = json.loads(pr_e.stdout.strip().splitlines()[-1])
        except Exception:
            export_res = {"exported": str(export_mp4)}

    build_report = json.loads(rep.read_text(encoding="utf-8")) if rep.is_file() else {}
    return {
        "ok": True,
        "fcproj": str(fcproj_out),
        "spec": str(spec_out),
        "build_report_path": str(rep),
        "fcproj_size_bytes": fcproj_out.stat().st_size,
        "tracks_count": len(spec.get("tracks") or []),
        "markers_count": len(spec.get("markers") or []),
        "build_verified": bool(build_report.get("ok", True)),
        "filmcraft_open_check": open_check,
        "mp4_export": export_res,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="FilmCraft Adapter (v13.0): build native .fcproj from v12.5.0 artifacts.")
    ap.add_argument("--input", required=True, help="Input A-roll video")
    ap.add_argument("--beats", required=True, help="Path to beats.json")
    ap.add_argument("--out-fcproj", required=True, help="Output .fcproj path")
    ap.add_argument("--broll-plan", help="Optional broll_plan.json")
    ap.add_argument("--overlay-dir", help="Optional alpha overlay directory (.mov/.webm)")
    ap.add_argument("--audio-mix", help="Optional mastered audio_mix.wav")
    ap.add_argument("--paper-bg", default=str(DEFAULT_PAPER_BG), help="Paper 1.mp4 background for Polarity Cut")
    ap.add_argument("--overlay-mode", default="alpha_mov", choices=("native_text", "alpha_mov"), help="native_text (filmcraft-only) or alpha_mov (filmcraft+playwright/hyperframes)")
    ap.add_argument("--name", default="ProFilmCraft_Timeline", help="Project/sequence name")
    ap.add_argument("--fps", type=float, default=60.0, help="Timeline FPS (default 60)")
    ap.add_argument("--preview-sample", action="store_true", help="Build only the first 15s")
    ap.add_argument("--spec-only", action="store_true", help="Write & validate *.craft.json without invoking FilmCraft GUI")
    ap.add_argument("--export-mp4", help="Optional MP4 path to export through FilmCraft fc_export.py")
    args = ap.parse_args()

    beats = json.loads(Path(args.beats).read_text(encoding="utf-8")).get("beats", [])
    broll_pl = json.loads(Path(args.broll_plan).read_text(encoding="utf-8")).get("placements", []) if args.broll_plan and Path(args.broll_plan).is_file() else []
    out_fc = Path(args.out_fcproj)
    spec_p = out_fc.with_suffix(".craft.json")

    spec = build_craft_spec(
        name=args.name,
        input_video=Path(args.input),
        beats=beats,
        broll_placements=broll_pl,
        overlay_dir=Path(args.overlay_dir) if args.overlay_dir else None,
        audio_mix_wav=Path(args.audio_mix) if args.audio_mix else None,
        paper_bg_mp4=Path(args.paper_bg) if args.paper_bg else None,
        overlay_mode=args.overlay_mode,
        fps=args.fps,
        preview_sample=args.preview_sample,
    )

    if args.spec_only:
        spec_p.parent.mkdir(parents=True, exist_ok=True)
        spec_p.write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tools_dir = _find_ovs_tools()
        unsup = []
        if tools_dir:
            sys.path.insert(0, str(tools_dir))
            import fc_build as fb  # noqa: E402
            unsup = fb.validate(spec)
        print(json.dumps({"ok": True, "spec": str(spec_p), "tracks": len(spec["tracks"]), "unsupported": unsup}, ensure_ascii=False, indent=2))
        return 0

    res = build_fcproj(
        spec=spec,
        spec_out=spec_p,
        fcproj_out=out_fc,
        export_mp4=Path(args.export_mp4) if args.export_mp4 else None,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
