#!/usr/bin/env python3
"""Standardized Plug & Play Style Adapter for `neon_hud_tutorial` (v13.1.0).

Loaded dynamically by `engine/style_hub.py` -> `engine/composer.py` without any hardcoded
`if style == ...` branching in core engine files.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parents[2]
ENGINE_DIR = SKILL_ROOT / "engine"
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

from media_probe import probe_media  # noqa: E402
from neon_hud_engine import run_neon_hud_pipeline  # noqa: E402


def run_style_pipeline(
    args: argparse.Namespace,
    *,
    in_p: Path,
    out_p: Path,
    beats: list[dict[str, Any]],
    broll_pl: list[dict[str, Any]],
    audio_p: Path | None,
    paper_p: Path | None,
    style_pack: dict[str, Any],
) -> int:
    """Standard adapter entrypoint invoked by `engine/composer.py`."""
    del broll_pl, paper_p  # neon_hud_tutorial uses Transcript-First visual routing + client --assets
    probe_doc = (
        json.loads(Path(args.probe).read_text(encoding="utf-8"))
        if getattr(args, "probe", None) and Path(args.probe).is_file()
        else (probe_media(in_p) if in_p.is_file() else None)
    )
    preset_path = Path(style_pack["preset_path"]) if style_pack.get("preset_path") else None
    res = run_neon_hud_pipeline(
        mode=str(args.mode),
        input_mp4=in_p,
        out_mp4=out_p,
        beats=beats,
        probe=probe_doc,
        audio_mix_wav=audio_p,
        overlay_dir=Path(args.overlay_dir) if getattr(args, "overlay_dir", None) else None,
        assets_dir=Path(args.assets) if getattr(args, "assets", None) else None,
        fcproj_out=Path(args.fcproj_out) if getattr(args, "fcproj_out", None) else None,
        fc_export_mp4=bool(getattr(args, "fc_export_mp4", False)),
        fps=int(getattr(args, "fps", 60)),
        preview_sample=bool(getattr(args, "preview_sample", False)),
        dry_run=bool(getattr(args, "dry_run", False)),
        force_no_matte=bool(getattr(args, "no_rvm_matte", False)),
        preset_path=preset_path,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0
