#!/usr/bin/env python3
"""
Universal Studio Director v7.9.1 — Web-Cinema Studio Plate & Kinetic Typography Builder (`web_plate_builder.py`)
================================================================================================================
Replaces legacy PIL/OpenCV raster cards and static PNG hero stamps with:
  - 8 Studio UI / 3D Card Templates (upgraded with continuous 3D parallax breathing, sweeping specular
    glass sheen, real-second syllable triggers, and full-duration live typing)
  - 12 `@__dviet` + `@vietanh` Kinetic Typography Templates (`kt01`..`kt12`, `0px` black stroke,
    `0.32em 0.25em` Vietnamese NFC diacritic safe padding, zero forced `— ALL CAPS KICKER`, zero
    forced pill badge, `player3Snap` / `velvetC2` / `halationPulse` / `splitGraphemesVi` / Swash-Hybrid)
rendered into 60fps ProRes 4444 (`yuva444p10le`) / `qtrle` `.mov` overlays and RGBA `.png` stills via
`web_cinema_plate_engine.mjs` (Node v22 Multi-Tab Parallel CDP Pool, 0 external npm dependencies).

8 Studio Templates (`v7.0` -> `v7.1` Continuous-Motion Upgraded):
  1. `dviet_overlapping_feather_cluster`  — Video #10/#08/#14 @__dviet Feather=29 + Swash + Glow 2
  2. `frosted_glass_bento_steps`          — 01•02•03 Glassmorphism Bento Steps + Continuous Sheen
  3. `clinical_before_after_1_to_28`      — Video #02 Asymmetric 1:2.8 Before/After + Live Process Bar
  4. `course_3d_matte_asset_box`          — Video #06 3D Matte-Black Vault Box + 3 Fan-Out Cards
  5. `tactile_review_glass_scorecard`     — 9.4/10 Glass Review Scorecard + Pros (#4ADE80) / Cons (#FF4D5E)
  6. `isometric_3d_prompt_browser`        — Video #12/#16/#18 3D Prompt Studio + Continuous Typing & Locks
  7. `skewed_3d_polaroid_trio`            — V14 -7deg / 0deg / +8deg 3D Polaroid Trio + Bottom Note Wipe
  8. `doctor_authority_lower_third`       — International Hospital / Specialist Executive Lower-Third

12 Kinetic Typography Templates (`v7.1` `@60fps` `.mov`):
  - `kt01_kiss_editorial_2line`           (`SIL_KISS_2L`)
  - `kt02_feather_swash_overlap`          (`SIL_FEATHER_SWASH`)
  - `kt03_per_word_nonlinear_bloom`       (`SIL_WORD_STAGGER`)
  - `kt04_ghost_to_focus_stack`           (`SIL_GHOST_STACK`)
  - `kt05_wall_spatial_counterpoint`      (`SIL_WALL_HOP`)
  - `kt06_bridge_anchor_live_swap`        (`SIL_BRIDGE_SWAP`)
  - `kt07_telescoping_char_rollout`       (`SIL_CHAR_ACCORDION`)
  - `kt08_mist_evaporation_reveal`        (`SIL_MIST_GRADIENT`)
  - `kt09_strike_myth_laser_2phase`       (`SIL_MYTH_STRIKE`)
  - `kt10_cursor_bars_pillar_gate`        (`SIL_CURSOR_HUD`)
  - `kt11_cranial_svg_arc_or_tilt`        (`SIL_TILT_OR_ARC`)
  - `kt12_whisper_or_directional_echo`    (`SIL_WHISPER_ECHO`)

Python API:
  - `KINETIC_TYPO_TEMPLATES`
  - `render_kinetic_typo_mov(template, props, out_path, ...)`
  - `render_kinetic_typo_batch(jobs, concurrency=None, workspace_context=None, work_dir=None, ...)`
  - `render_web_plate(template, props, out_path, ...)`
  - `render_web_plates_batch(jobs, concurrency=None, workspace_context=None, work_dir=None, ...)`
    (v7.9.1: Chrome tabs = `resolve_chrome_workers`: <= 4, env `PFD_CHROME_WORKERS`, workspace_context `max_chrome_workers`)
  - `strip_media_metadata(path)` (v7.9.1 shared helper: strip-media-metadata skill, else ffmpeg / PIL, loud warning)
  - `render_studio_card_mov(template, props, out_path, ...)`
  - `render_dviet_typo_cluster_png(..., allow_static_thumbnail=False)`
  - `build_template_html(template, props, width=..., height=...)`
"""
from __future__ import annotations

import argparse
import base64
import functools
import html
import json
import math
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import warnings
from pathlib import Path
from typing import Any, Sequence

THIS_FILE = Path(__file__).resolve()
SCRIPTS_DIR = THIS_FILE.parent.parent
if str(THIS_FILE.parent) not in sys.path:
    sys.path.insert(0, str(THIS_FILE.parent))

import flash_presets as _flash_presets  # noqa: E402

# R4b: the full-canvas white-polarity plates (kt19 / kt21) open on their bare canvas, before any text or card is drawn, so the canvas
# must already sit under the gate's mean-luma cap: the same paper level as the director's white-card segment (flash_presets).
PAPER_CSS = "rgb({0}, {0}, {0})".format(_flash_presets.WHITE_CARD_BASE_LEVEL)
import font_manifest as _fm  # noqa: E402  (v10.0.2 R8a / R8b: presets/fonts_manifest.json)
from font_manifest import FontError  # noqa: E402,F401  (re-exported: render_web_plates_batch raises it)
ENGINE_MJS = SCRIPTS_DIR / "web_cinema_plate_engine.mjs"

NODE_CANDIDATES = [
    os.environ.get("NODE_BIN", ""),
    str(Path.home() / ".local/bin/node"),
    shutil.which("node") or "",
    "/usr/bin/node",
]

STRIP_METADATA_Candidates = [
    Path.home() / ".gemini/config/skills/strip-media-metadata/scripts/strip_metadata.py",
    Path.home() / ".claude/skills/strip-media-metadata/scripts/strip_metadata.py",
    Path.home() / ".agents/skills/strip-media-metadata/scripts/strip_metadata.py",
]

# v7.7.0: the TNEDIT font folder is a SEARCH LIST (first hit wins); env `PFD_FONT_DIR` is tried before it.
# v7.9.1: these user folders are OPTIONAL extra search dirs: `PFD_FONT_DIR` (os.pathsep list) comes first and fontconfig
# (`fc-list`, any installed file with the same name) is the last resort; a face that still resolves nowhere warns loudly.
FONT_ROOTS_TNEDIT: tuple[Path, ...] = (
    Path.home() / ".local/share/fonts/tnedit",
    Path.home() / ".local/share/fonts/TNEDIT_DViet/Lien_ket_thu_vien_co_san",
)
FONT_ROOT_TNEDIT = FONT_ROOTS_TNEDIT[0]  # back-compat alias: the primary folder
FONT_ROOT_BASE = Path.home() / ".local/share/fonts"

# 4-Act Jewel Palette (plus semantic studio aliases)
JEWEL_PALETTES: dict[str, dict[str, str]] = {
    "gold": {
        "name": "Act Gold",
        "hex": "#F5C451",
        "bright": "#FEF08A",
        "deep": "#92400E",
        "glow_inner": "rgba(254, 240, 138, 0.62)",
        "glow_outer": "rgba(245, 196, 81, 0.44)",
        "glow_ambient": "rgba(245, 196, 81, 0.20)",
        "pill_bg": "rgba(245, 196, 81, 0.14)",
        "pill_border": "rgba(245, 196, 81, 0.42)",
    },
    "crimson": {
        "name": "Act Crimson",
        "hex": "#FF4D5E",
        "bright": "#FECDD3",
        "deep": "#881337",
        "glow_inner": "rgba(254, 205, 211, 0.60)",
        "glow_outer": "rgba(255, 77, 94, 0.46)",
        "glow_ambient": "rgba(255, 77, 94, 0.20)",
        "pill_bg": "rgba(255, 77, 94, 0.14)",
        "pill_border": "rgba(255, 77, 94, 0.44)",
    },
    "emerald": {
        "name": "Act Emerald",
        "hex": "#34D399",
        "bright": "#A7F3D0",
        "deep": "#065F46",
        "glow_inner": "rgba(167, 243, 208, 0.58)",
        "glow_outer": "rgba(52, 211, 153, 0.44)",
        "glow_ambient": "rgba(52, 211, 153, 0.20)",
        "pill_bg": "rgba(52, 211, 153, 0.14)",
        "pill_border": "rgba(52, 211, 153, 0.42)",
    },
    "ice_cyan": {
        "name": "Act Ice-Cyan",
        "hex": "#7DD3FC",
        "bright": "#E0F2FE",
        "deep": "#075985",
        "glow_inner": "rgba(224, 242, 254, 0.62)",
        "glow_outer": "rgba(125, 211, 252, 0.46)",
        "glow_ambient": "rgba(125, 211, 252, 0.20)",
        "pill_bg": "rgba(125, 211, 252, 0.14)",
        "pill_border": "rgba(125, 211, 252, 0.44)",
    },
}

# Light-Canvas Polarity Jewel Palettes (rich deep ink on #F6F6F8 / #F3F8F5 / #FAF7F2 studio paper)
JEWEL_PALETTES_LIGHT: dict[str, dict[str, str]] = {
    "gold": {
        "name": "Act Gold Light",
        "hex": "#B45309",
        "bright": "#92400E",
        "deep": "#78350F",
        "glow_inner": "rgba(180, 83, 9, 0.22)",
        "glow_outer": "rgba(180, 83, 9, 0.12)",
        "glow_ambient": "rgba(180, 83, 9, 0.08)",
        "pill_bg": "rgba(255, 255, 255, 0.90)",
        "pill_border": "rgba(180, 83, 9, 0.38)",
    },
    "crimson": {
        "name": "Act Crimson Light",
        "hex": "#BE123C",
        "bright": "#9F1239",
        "deep": "#881337",
        "glow_inner": "rgba(190, 18, 60, 0.22)",
        "glow_outer": "rgba(190, 18, 60, 0.12)",
        "glow_ambient": "rgba(190, 18, 60, 0.08)",
        "pill_bg": "rgba(255, 255, 255, 0.90)",
        "pill_border": "rgba(190, 18, 60, 0.38)",
    },
    "emerald": {
        "name": "Act Emerald Light",
        "hex": "#047857",
        "bright": "#065F46",
        "deep": "#064E3B",
        "glow_inner": "rgba(4, 120, 87, 0.22)",
        "glow_outer": "rgba(4, 120, 87, 0.12)",
        "glow_ambient": "rgba(4, 120, 87, 0.08)",
        "pill_bg": "rgba(255, 255, 255, 0.90)",
        "pill_border": "rgba(4, 120, 87, 0.38)",
    },
    "ice_cyan": {
        "name": "Act Ice-Cyan Light",
        "hex": "#0369A1",
        "bright": "#075985",
        "deep": "#0C4A6E",
        "glow_inner": "rgba(3, 105, 161, 0.22)",
        "glow_outer": "rgba(3, 105, 161, 0.12)",
        "glow_ambient": "rgba(3, 105, 161, 0.08)",
        "pill_bg": "rgba(255, 255, 255, 0.90)",
        "pill_border": "rgba(3, 105, 161, 0.38)",
    },
}

PALETTE_ALIASES: dict[str, str] = {
    "gold": "gold",
    "amber": "gold",
    "prestige_gold": "gold",
    "amber_7706": "gold",
    "crimson": "crimson",
    "coral": "crimson",
    "red": "crimson",
    "pain_coral": "crimson",
    "alert_coral": "crimson",
    "emerald": "emerald",
    "mint": "emerald",
    "green": "emerald",
    "lock_mint": "emerald",
    "emerald_7707": "emerald",
    "ice_cyan": "ice_cyan",
    "ice-cyan": "ice_cyan",
    "cyan": "ice_cyan",
    "blue": "ice_cyan",
    "cinema_cyan": "ice_cyan",
    "cyan_7688": "ice_cyan",
}

KINETIC_TYPO_TEMPLATES: dict[str, dict[str, Any]] = {
    "kt01_kiss_editorial_2line": {
        "layout_silhouette": "SIL_KISS_2L",
        "default_entrance_style": "player3_kiss_rise",
        "width": 1080,
        "height": 460,
        "description": "@__dviet #01/#18/#19 lowercase negative-leading kiss (line-height 0.82) + player3Snap vertical blur 5px->0 + micro-float",
    },
    "kt02_feather_swash_overlap": {
        "layout_silhouette": "SIL_FEATHER_SWASH",
        "default_entrance_style": "feather29_swash_wipe",
        "width": 1080,
        "height": 560,
        "description": "@__dviet #08/#10 staggered 3-beat Feather=29 ExtraBold + Swash-Initial Hybrid feather=28 horizontal wipe + Glow-2 halation",
    },
    "kt03_per_word_nonlinear_bloom": {
        "layout_silhouette": "SIL_WORD_STAGGER",
        "default_entrance_style": "syllable_nonlinear_unblur",
        "width": 1080,
        "height": 460,
        "description": "@__dviet #03/#10/#19 word-by-word syllable bloom (sequential [0,1,2] or gap-bridge [0,2,1]) with 12px->0 unblur + halationPulse",
    },
    "kt04_ghost_to_focus_stack": {
        "layout_silhouette": "SIL_GHOST_STACK",
        "default_entrance_style": "bokeh_condense_recede",
        "width": 1080,
        "height": 520,
        "description": "@__dviet #12/#18 + dviet_7706 Style 1: setup line recedes (opacity 0.28, blur 4.5px) as Hero condenses out of 16px optical bokeh",
    },
    "kt05_wall_spatial_counterpoint": {
        "layout_silhouette": "SIL_WALL_HOP",
        "default_entrance_style": "spatial_counterpoint_hop",
        "width": 1080,
        "height": 540,
        "description": "@__dviet #18 EV#3 & #19 f_01320 Negative-Space Wall Hop or Left(28%) vs Right(72%) Spatial Counterpoint",
    },
    "kt06_bridge_anchor_live_swap": {
        "layout_silhouette": "SIL_BRIDGE_SWAP",
        "default_entrance_style": "anchor_slot_blur_reel",
        "width": 1080,
        "height": 440,
        "description": "@__dviet #01/#06/#11 (S16): persistent locked anchor phrase + crisp 8f vertical Gaussian blur-push live swap reel",
    },
    "kt07_telescoping_char_rollout": {
        "layout_silhouette": "SIL_CHAR_ACCORDION",
        "default_entrance_style": "grapheme_telescope_rollout",
        "width": 1080,
        "height": 440,
        "description": "@vietanh fam06 + #09: splitGraphemesVi per-grapheme rollout (-32px->0, 26ms/char, early opacity u=0.38) + moving specular sheen",
    },
    "kt08_mist_evaporation_reveal": {
        "layout_silhouette": "SIL_MIST_GRADIENT",
        "default_entrance_style": "gaussian_mist_evaporation",
        "width": 1080,
        "height": 480,
        "description": "@__dviet #12 'chữ mờ ảo' & EV#4 'vùng sáng': crisp anchor + horizontal feathered Gaussian-mist evaporation (18px->0 or 1.8px tail)",
    },
    "kt09_strike_myth_laser_2phase": {
        "layout_silhouette": "SIL_MYTH_STRIKE",
        "default_entrance_style": "slam_then_laser_slash",
        "width": 1080,
        "height": 500,
        "description": "V14/V15 + va_fam09 'giả trân': Phase 1 Hero slam/condense + Phase 2 glowing #FF4D5E SVG razor laser slash across 56% x-height",
    },
    "kt10_cursor_bars_pillar_gate": {
        "layout_silhouette": "SIL_CURSOR_HUD",
        "default_entrance_style": "center_pillar_gate_wipe",
        "width": 1080,
        "height": 460,
        "description": "va_fam03 '| 3 bước khóa ảnh |' + #19 hairline viewfinder: two glowing jewel pillars with micro-pin circles parting outward",
    },
    "kt11_cranial_svg_arc_or_tilt": {
        "layout_silhouette": "SIL_TILT_OR_ARC",
        "default_entrance_style": "cranial_arc_or_countertilt",
        "width": 1080,
        "height": 620,
        "description": "@__dviet #17/#18/#19: mode='svg_arc' true SVG <textPath> halo arch clockwise sweep OR mode='tilted_chest' -5.5deg counter-tilt",
    },
    "kt12_whisper_or_directional_echo": {
        "layout_silhouette": "SIL_WHISPER_ECHO",
        "default_entrance_style": "whisper_rail_or_ghost_echo",
        "width": 1080,
        "height": 440,
        "description": "Dual-mode @__dviet contrast: mode='whisper' ultra-clean 36-40px lowercase rail OR mode='directional_echo' #19 f_01362 stepped ghost echoes",
    },
    "kt13_zdepth_giant_editorial_sandwich": {
        "layout_silhouette": "SIL_ZDEPTH_GIANT",
        "default_entrance_style": "player3_aircushion_zdepth_settle",
        "default_z_plane": "behind_subject",
        "default_rail": "zdepth_behind_subject_rail",
        "default_blend_mode": "normal",
        "width": 1080,
        "height": 680,
        "description": "v8.0 @__dviet 4-Plane Z-Depth Giant Editorial Sandwich (152-212px behind-subject Y in [320,1000] + bottom linear mask + optional temple_gap_px + -5.5deg Swash-Hybrid + 18f 22px->0 SVG vertical blur settle)",
    },
    "kt14_luminance_blend_invert_kinetic": {
        "layout_silhouette": "SIL_BLEND_INVERT",
        "default_entrance_style": "horiz_motion_blur_invert_glide",
        "default_z_plane": "front",
        "default_rail": "upper_editorial_stage",
        "default_blend_mode": "difference",
        "width": 1080,
        "height": 560,
        "description": "v8.0 @__dviet Pure #FAFAFA Luminance Blend Invert Kinetic (0px shadow on difference/exclusion, 96-156px Be Vietnam Pro 900 + 34px mono/sans tag, 15f dx -44px->0 SVG 36px->0 horizontal blur glide)",
    },
    "kt15_clone_wall_3d_strobe_hook": {
        "layout_silhouette": "SIL_3D_WALL_STROBE",
        "default_entrance_style": "wall_3d_2frame_strobe_rgb",
        "default_z_plane": "front",
        "default_rail": "wall_3d_perspective_rail",
        "default_blend_mode": "normal",
        "width": 1080,
        "height": 680,
        "description": "v8.0 @__dviet 7668334908615560469 CLONE Wall-Perspective 3D Strobe Hook (perspective 850px rotateY +-22deg + 128-164px #FFFFFF wonder glow r=28 + 72px Swash sub + 12f 2-frame strobe & +-5px->0 RGB split)",
    },
    "kt16_shutter_polaroid_flash_finisher": {
        "layout_silhouette": "SIL_POLAROID_FINISHER",
        "default_entrance_style": "shutter_flash_xray_polaroid_settle",
        "default_z_plane": "front",
        "default_rail": "full_canvas_polaroid_finisher",
        "default_blend_mode": "normal",
        "width": 1080,
        "height": 1920,
        "description": "v8.0 @__dviet 7672413018575146261 Shutter Flash (f0..f3) -> X-Ray Cyan Invert (f4..f7) -> -3.5deg #F5F2EB 760x960 Polaroid Finisher (f8..f24) with 46px #18181B Swash-Initial ink caption",
    },
    "kt17_podcast_amber_dual_caption": {
        "layout_silhouette": "SIL_PODCAST_AMBER_DUAL",
        "default_entrance_style": "podcast_amber_word_spring",
        "default_z_plane": "front",
        "default_rail": "center_chest_rail",
        "default_blend_mode": "normal",
        "width": 1080,
        "height": 540,
        "description": "v8.1 Podcast Amber Orbit Dual-Line Caption (@2x DPR 60fps): White Bold Italic lead + Heavy Gradient Amber-Orange ALL-CAPS Italic hero + optional docked micro-props (avatar_pill_3, ghost_question_marks, corner_badge, side_icons)",
    },
    "kt18_podcast_concentric_orbit_radar": {
        "layout_silhouette": "SIL_PODCAST_ORBIT_RADAR",
        "default_entrance_style": "concentric_orbit_expand",
        "default_z_plane": "front",
        "default_rail": "full_canvas_orbit_radar",
        "default_blend_mode": "normal",
        "width": 1080,
        "height": 1920,
        "description": "v8.1 Podcast Concentric Amber Orbit Radar (@2x DPR 60fps): transparent r=172px center speaker iris at (540,860), 3 glowing amber orbit rings (r=250/355/465), 4 staggered dark-glass orbital node pills, and chest dual-line caption",
    },
    "kt19_white_card_behind_orange_title": {
        "layout_silhouette": "SIL_WHITE_CARD_ORANGE_BG",
        "default_entrance_style": "white_polarity_title_rise",
        "default_z_plane": "front",
        "default_rail": "full_canvas_white_polarity",
        "default_blend_mode": "normal",
        "width": 1080,
        "height": 1920,
        "description": "v8.1 White Polarity Flip (@2x DPR 60fps): Pure #FFFFFF canvas, orange lead line, giant heavy condensed gradient-orange display headline rising behind a -1.5deg tilted 3D showcase card (860x470)",
    },
    "kt20_ar_floating_orange_nodes": {
        "layout_silhouette": "SIL_AR_ORANGE_NODES",
        "default_entrance_style": "ar_nodes_svg_connect",
        "default_z_plane": "front",
        "default_rail": "full_canvas_ar_overlay",
        "default_blend_mode": "normal",
        "width": 1080,
        "height": 1920,
        "description": "v8.1 AR Floating Glowing Orange Nodes (@2x DPR 60fps): 4 glowing radial-amber circular icon nodes strictly on outer flanks (0% face occlusion), animated SVG stroke-dashoffset connection web, and chest dual-line caption",
    },
    "kt21_white_dual_card_ribbon_swap": {
        "layout_silhouette": "SIL_WHITE_DUAL_RIBBON",
        "default_entrance_style": "ribbon_dual_card_swap",
        "default_z_plane": "front",
        "default_rail": "full_canvas_white_polarity",
        "default_blend_mode": "normal",
        "width": 1080,
        "height": 1920,
        "description": "v8.1 White Polarity Dual-Card Ribbon Swap (@2x DPR 60fps): Pure #FFFFFF canvas, diagonal curved #FF9436 ribbon arc, giant metallic-dark headline rising behind -5deg/+5deg 3D square cards + spinning 360deg sync icon",
    },
    "kt22_dark_glass_highlight_box": {
        "layout_silhouette": "SIL_DARK_GLASS_HIGHLIGHT",
        "default_entrance_style": "dark_glass_amber_wipe",
        "default_z_plane": "front",
        "default_rail": "center_chest_rail",
        "default_blend_mode": "normal",
        "width": 1080,
        "height": 560,
        "description": "v8.1 Frosted Dark-Glass Rounded Box (@2x DPR 60fps): 820px dark-glass card scaling cleanly open, white Bold Italic title swept left-to-right by warm golden-orange highlight (f12..f34) + word-by-word body reveal",
    },
    "kt23_3d_orbit_pills_dual_plane": {
        "layout_silhouette": "SIL_3D_ORBIT_PILLS",
        "default_entrance_style": "cylinder_orbit_dual_plane",
        "default_z_plane": "front",
        "default_rail": "full_canvas_3d_orbit",
        "default_blend_mode": "normal",
        "width": 1080,
        "height": 1920,
        "description": "v8.2 Real-Estate 3D Cylinder Orbit Pills Dual-Plane (@2x DPR 60fps): Replicates AE CC Cylinder pill carousel split cleanly across plane='back' (cos<0 behind V5 matte, dimmed/blurred, mirrored backface) and plane='front' (cos>=0 in front of V5 matte, #F5C451 gold rim, velvetC2 pauses)",
    },
    "kt24_realestate_progress_and_checklist": {
        "layout_silhouette": "SIL_RE_PROGRESS_CHECKLIST",
        "default_entrance_style": "realestate_progress_or_checklist",
        "default_z_plane": "front",
        "default_rail": "lower_chest_rail",
        "default_blend_mode": "normal",
        "width": 1080,
        "height": 1920,
        "description": "v8.2 Real-Estate Progress Bar & Dual Metallic Checklist (@2x DPR 60fps): mode='progress_bar' (680x92 pearlescent track, burgundy 54%->100% sweep, floating red counter tooltip, metallic kicker & pop-in CTA) or mode='dual_checklist' (800x106 obsidian-metallic cards, gold SVG house/banknote icons, player3Snap stagger + specular sheen)",
    },
    "kt25_25d_spatial_backdrop_elements": {
        "layout_silhouette": "SIL_25D_SPATIAL_BACKDROP",
        "default_entrance_style": "spatial_25d_backdrop_z1",
        "default_z_plane": "behind_subject",
        "default_rail": "full_canvas_behind_subject",
        "default_blend_mode": "normal",
        "width": 1080,
        "height": 1920,
        "description": "v8.2 Behind-Subject 2.5D Spatial Backdrop (@2x DPR 60fps, Z1): 4 offline inline-SVG modes — floating_bills (14 USD bills), isometric_houses (32 teal/gold houses + scarcity highlight), shoulder_scales (2 tilted frosted-glass cards), and spinning_clocks (4 accelerating analog clocks)",
    },
    "kt26_3d_barchart_pill_shift": {
        "layout_silhouette": "SIL_3D_BARCHART_SHIFT",
        "default_entrance_style": "barchart_3d_parabolic_shift",
        "default_z_plane": "front",
        "default_rail": "lower_chest_rail",
        "default_blend_mode": "normal",
        "width": 1080,
        "height": 1920,
        "description": "v8.2 Interactive 3D BarChart Pill Shift (@2x DPR 60fps): 2 isometric extruded columns (HÔM NAY 115px slate-blue vs NĂM SAU 215px morphing crimson #D11D3B + halo) + 2 stacked pills gliding across 3 C² parabolic phases into crimson #B91C2E with glowing X alert badge",
    },
    "kt27_luxury_metallic_3d_hero": {
        "layout_silhouette": "SIL_LUXURY_METALLIC_3D",
        "default_entrance_style": "luxury_metallic_sweep_3d",
        "default_z_plane": "behind_subject",
        "default_rail": "upper_editorial_stage",
        "default_blend_mode": "normal",
        "width": 1080,
        "height": 560,
        "description": "v8.3 Luxury Vietnamese Metallic & 3D Glossy Typography Shaders (@2x DPR 60fps): delegates to luxury_typo_3d_shaders.build_luxury_typo_html supporting all 8 optical shaders (horizon_gold_chrome, frosted_ice_chrome, crimson_velvet_sweep, candy_red_3d_bevel with auto-perched hourglass, champagne_titanium_gold, liquid_mercury_silver, architectural_teal_ivory, ruby_silver_script_lockup)",
    },
    "kt28_3d_icon_showcase_callout": {
        "layout_silhouette": "SIL_3D_ICON_CALLOUT",
        "default_entrance_style": "volumetric_3d_icon_showcase",
        "default_z_plane": "front",
        "default_rail": "lower_chest_rail",
        "default_blend_mode": "normal",
        "width": 640,
        "height": 560,
        "description": "v8.3/v9.5 Volumetric 3D Assets & Icons Library Callout (@2x DPR 60fps): delegates to assets_3d_icon_library.build_3d_asset_html supporting all 18 offline procedural 3-Point Studio Lit 3D assets/icons with dynamic ASSET_META native dimensions",
    },
    "kt29_curved_crown_arc_and_split_halo": {
        "layout_silhouette": "SIL_CROWN_ARC_HALO",
        "default_entrance_style": "crown_arc_blur_pop_halo",
        "default_z_plane": "front",
        "default_rail": "full_canvas_crown_tracked",
        "default_blend_mode": "normal",
        "width": 1080,
        "height": 1920,
        "description": "v9.5 Subject-Tracked Curved SVG <textPath> crown arc + 3-frame directional horizontal blur chest keyword + optional back/front/both glowing 3D elliptical halo",
    },
    "kt30_chromatic_flash_word_stagger": {
        "layout_silhouette": "SIL_WORD_IGNITION_RAIL",
        "default_entrance_style": "chromatic_flash_word_stagger",
        "default_z_plane": "front",
        "default_rail": "lower_chest_rail",
        "default_blend_mode": "normal",
        "width": 1080,
        "height": 1920,
        "description": "v9.5 100% Verbatim Word-by-Word rolling 2-line caption engine (flash_ignition | crimson_tile_cascade | editorial_blur_pop) with zero dropped words",
    },
    "kt31_grapheme_caret_and_kerning_collapse": {
        "layout_silhouette": "SIL_CHAR_HUD_COLLAPSE",
        "default_entrance_style": "grapheme_caret_or_kerning_collapse",
        "default_z_plane": "front",
        "default_rail": "center_chest_rail",
        "default_blend_mode": "normal",
        "width": 1080,
        "height": 1920,
        "description": "v9.5 NFC-safe Char-by-Char engine (caret_typewriter_hud | kerning_collapse | crown_cylinder_ring) via Intl.Segmenter('vi')",
    },
    "kt32_liquid_glass_pill_and_bento_matrix": {
        "layout_silhouette": "SIL_LIQUID_GLASS_BENTO",
        "default_entrance_style": "liquid_glass_wipe_or_bento_matrix",
        "default_z_plane": "front",
        "default_rail": "lower_chest_rail",
        "default_blend_mode": "normal",
        "width": 1080,
        "height": 1920,
        "description": "v9.5 Sentence-by-Sentence engine: 5-layer 45deg frosted liquid_glass_pill, 4x3 bento_word_matrix, or bottom_aperture_sentence",
    },
    "kt33_framed_pip_chapter_and_bar_race": {
        "layout_silhouette": "SIL_CHAPTER_HALO_BARRACE",
        "default_entrance_style": "chapter_halo_hud_or_bar_race",
        "default_z_plane": "front",
        "default_rail": "full_canvas_editorial_hud",
        "default_blend_mode": "normal",
        "width": 1080,
        "height": 1920,
        "description": "v9.5 Hollow neon chapter_halo_hud step pill + corner HUD brackets OR dark-glass bar_race_card infographic + bottom verbatim word rail",
    },
    "kt34_shape_mask_transitions": {
        "layout_silhouette": "SIL_SHAPE_MASK_WIPE",
        "default_entrance_style": "geometric_shape_mask_transition",
        "default_z_plane": "front",
        "default_rail": "full_canvas_shape_mask",
        "default_blend_mode": "normal",
        "width": 1080,
        "height": 1920,
        "description": "v9.5 Video Entrance & Shape-Mask Transitions: tile_grid_3x3_unmask, square_aperture_hud_wipe, cream_gallery_collage_mat, or curved_frame_peel_outro",
    },
}

_V80_PLUS_KT_TEMPLATES: frozenset[str] = frozenset(
    k for k in KINETIC_TYPO_TEMPLATES
    if not k.startswith((
        "kt01_", "kt02_", "kt03_", "kt04_", "kt05_", "kt06_",
        "kt07_", "kt08_", "kt09_", "kt10_", "kt11_", "kt12_",
    ))
)

# v10.0.3: v80+ templates whose copy length is open-ended: the plate height is a MINIMUM, grown to the glass card (+ KT_PLATE_MARGIN_PX)
# by fit_kt_plate_heights even when the caller names a height (the director passes the catalog's 560).
KT_FIT_HEIGHT_TEMPLATES: frozenset[str] = frozenset({"kt22_dark_glass_highlight_box"})

TEMPLATE_DEFAULTS: dict[str, dict[str, Any]] = {
    "dviet_overlapping_feather_cluster": {
        "width": 1080,
        "height": 760,
        "description": "Video #10/#08/#14 @__dviet Feather=29 ExtraBold + Playfair/Aaron Swash Drop-Cap + Glow 2",
    },
    "frosted_glass_bento_steps": {
        "width": 1080,
        "height": 1920,
        "description": "Dark/Light Glassmorphism 01•02•03 Bento Steps with Continuous Sheen & 3D Breathing",
    },
    "clinical_before_after_1_to_28": {
        "width": 1080,
        "height": 1920,
        "description": "Video #02 Asymmetric 1:2.8 Before/After Z-Depth Comparison + Live Process Bar",
    },
    "course_3d_matte_asset_box": {
        "width": 1080,
        "height": 1920,
        "description": "Video #06 3D Matte-Black Folder/Vault Box + 3 Fan-Out Rounded Asset Cards",
    },
    "tactile_review_glass_scorecard": {
        "width": 1080,
        "height": 1920,
        "description": "Modern Glass Review Scorecard (9.4/10 + Pros #4ADE80 vs Cons #FF4D5E)",
    },
    "isometric_3d_prompt_browser": {
        "width": 1080,
        "height": 1920,
        "description": "Video #12/#16/#18 Isometric 3D Prompt Studio Browser + Continuous Typewriter + Lock Badges",
    },
    "skewed_3d_polaroid_trio": {
        "width": 1080,
        "height": 1920,
        "description": "V14 Upgrade: -7deg / 0deg / +8deg 3D Fanned Cream Polaroids + Bottom Note Wipe & Continuous Sheen",
    },
    "doctor_authority_lower_third": {
        "width": 1080,
        "height": 1920,
        "description": "International Hospital / Specialist Executive Lower-Third Credential Plate",
    },
    "screen_strip": {
        "width": 1080,
        "height": 1920,
        "description": "v7.4 @__dviet tutorial layout: 1080x~600 screen strip centred on a 3x-zoomed, blurred, darkened A-roll plate; caption y 67%",
    },
    "card_916": {
        "width": 1080,
        "height": 1920,
        "description": "v7.4 @__dviet 9:16 card with white border + rounded corners and a yellow label on a spotlight-grey stage",
    },
    "profile_card": {
        "width": 1080,
        "height": 1920,
        "description": "v7.4 @__dviet fake profile card: avatar, handle, three counts, bio",
    },
    **KINETIC_TYPO_TEMPLATES,
}


# ---------------------------------------------------------------------------
# NFC & Safe Escaping Utilities
# ---------------------------------------------------------------------------

def nfc(val: Any) -> str:
    """Guarantees 134/134 Vietnamese NFC precomposed Unicode normalization."""
    if val is None:
        return ""
    return unicodedata.normalize("NFC", str(val))


def esc(val: Any) -> str:
    """NFC-normalizes and HTML-escapes text safely."""
    return html.escape(nfc(val), quote=True)


def normalize_props_nfc(obj: Any) -> Any:
    """Recursively normalizes all strings inside dicts/lists to Unicode NFC."""
    if isinstance(obj, str):
        return unicodedata.normalize("NFC", obj)
    if isinstance(obj, dict):
        return {k: normalize_props_nfc(v) for k, v in obj.items() if v is not None}
    if isinstance(obj, (list, tuple)):
        return [normalize_props_nfc(x) for x in obj]
    return obj


def _prop_or_demo(template: str, props: dict[str, Any], keys: str | tuple[str, ...], demo_value: str = "", *, required: bool = True) -> str:
    """Text prop (first non-empty of `keys`) without silent demo copy: a missing value is omitted (`required=False`)
    or raises `ValueError`. `props["demo"]` (CLI `--demo`, self-tests) is the only way to get `demo_value`."""
    key_t = (keys,) if isinstance(keys, str) else keys
    for k in key_t:
        val = nfc(props.get(k) or "").strip()
        if val:
            return val
    if props.get("demo"):
        return nfc(demo_value)
    if required:
        raise ValueError(
            f"{template}: required prop '{key_t[0]}' is missing (pass it, or demo=true / --demo for self-test text)"
        )
    return ""


def resolve_jewel_palette(accent: str | None, *, theme: str = "dark") -> dict[str, str]:
    """Resolves a named jewel palette or constructs one from a custom #RRGGBB hex (supports theme='light')."""
    is_light = nfc(theme).strip().lower() == "light"
    pal_table = JEWEL_PALETTES_LIGHT if is_light else JEWEL_PALETTES
    if not accent:
        return dict(pal_table["gold"])
    raw = nfc(accent).strip()
    key = raw.lower()
    if key in PALETTE_ALIASES:
        return dict(pal_table[PALETTE_ALIASES[key]])
    if is_light and key in ("#facc15", "#f5c451", "#fef08a", "#fde047", "#fbbf24"):
        return dict(JEWEL_PALETTES_LIGHT["gold"])
    if is_light and key in ("#34d399", "#10b981", "#a7f3d0", "#4ade80"):
        return dict(JEWEL_PALETTES_LIGHT["emerald"])
    if is_light and key in ("#ff4d5e", "#f43f5e", "#fecdd3"):
        return dict(JEWEL_PALETTES_LIGHT["crimson"])
    if is_light and key in ("#7dd3fc", "#38bdf8", "#e0f2fe"):
        return dict(JEWEL_PALETTES_LIGHT["ice_cyan"])
    if raw.startswith("#") and len(raw) == 7:
        try:
            r = int(raw[1:3], 16)
            g = int(raw[3:5], 16)
            b = int(raw[5:7], 16)
            if is_light:
                # Ensure deep editorial ink legibility on light paper
                luma = 0.299 * r + 0.587 * g + 0.114 * b
                if luma > 135:
                    r = max(0, int(r * 0.52))
                    g = max(0, int(g * 0.45))
                    b = max(0, int(b * 0.45))
                dr = max(0, r - 28)
                dg = max(0, g - 28)
                db = max(0, b - 28)
                return {
                    "name": f"Custom Light {raw}",
                    "hex": f"#{r:02X}{g:02X}{b:02X}",
                    "bright": f"#{dr:02X}{dg:02X}{db:02X}",
                    "deep": f"rgba({max(0, r - 60)}, {max(0, g - 60)}, {max(0, b - 60)}, 1)",
                    "glow_inner": f"rgba({r}, {g}, {b}, 0.22)",
                    "glow_outer": f"rgba({r}, {g}, {b}, 0.12)",
                    "glow_ambient": f"rgba({r}, {g}, {b}, 0.08)",
                    "pill_bg": "rgba(255, 255, 255, 0.90)",
                    "pill_border": f"rgba({r}, {g}, {b}, 0.38)",
                }
            br = min(255, r + 55)
            bg = min(255, g + 55)
            bb = min(255, b + 55)
            return {
                "name": f"Custom {raw}",
                "hex": raw,
                "bright": f"#{br:02X}{bg:02X}{bb:02X}",
                "deep": f"rgba({max(0, r - 90)}, {max(0, g - 90)}, {max(0, b - 90)}, 1)",
                "glow_inner": f"rgba({br}, {bg}, {bb}, 0.60)",
                "glow_outer": f"rgba({r}, {g}, {b}, 0.45)",
                "glow_ambient": f"rgba({r}, {g}, {b}, 0.20)",
                "pill_bg": f"rgba({r}, {g}, {b}, 0.14)",
                "pill_border": f"rgba({r}, {g}, {b}, 0.44)",
            }
        except ValueError:
            return dict(pal_table["gold"])  # not a hex colour: the gold palette (same as an unknown name)
    return dict(pal_table["gold"])


def resolve_node_binary() -> str:
    for cand in NODE_CANDIDATES:
        if cand and os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    raise FileNotFoundError(
        f"Node v22+ binary not found. Checked: {NODE_CANDIDATES}"
    )


IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff")
METADATA_STRIP_TIMEOUT_S = 300.0


def _resolve_ffmpeg_bin() -> str | None:
    for cand in (os.environ.get("FFMPEG_BIN", ""), str(Path.home() / ".local/bin/ffmpeg"), shutil.which("ffmpeg") or ""):
        if cand and os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    return None


def _strip_image_with_pil(path: Path, keep_icc: bool) -> None:
    """Re-save the pixels without EXIF / XMP / text chunks (JPEG keeps its quantisation tables, quality="keep")."""
    from PIL import Image  # lazy: the HTML builders never need PIL

    tmp = path.with_name(f".{path.name}.strip{path.suffix}")
    with Image.open(path) as im:
        im.load()
        fmt = im.format
        keep = {k: im.info[k] for k in ("transparency",) if k in im.info}
        if keep_icc and im.info.get("icc_profile"):
            keep["icc_profile"] = im.info["icc_profile"]
        im.info = keep
        im.save(tmp, format=fmt, **({"quality": "keep"} if fmt == "JPEG" else {}), **keep)
    os.replace(tmp, path)


def _strip_video_with_ffmpeg(path: Path) -> bool:
    ff = _resolve_ffmpeg_bin()
    if not ff:
        return False
    tmp = path.with_name(f".{path.stem}.strip{path.suffix}")
    cmd = [ff, "-y", "-v", "error", "-i", str(path), "-map", "0:v?", "-map", "0:a?", "-map_metadata", "-1", "-map_chapters", "-1",
           "-c", "copy", "-fflags", "+bitexact", "-flags:v", "+bitexact", "-flags:a", "+bitexact", str(tmp)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=METADATA_STRIP_TIMEOUT_S,
                           check=False)
    except (OSError, subprocess.SubprocessError):
        tmp.unlink(missing_ok=True)
        return False
    if r.returncode != 0 or not tmp.is_file() or tmp.stat().st_size == 0:
        tmp.unlink(missing_ok=True)
        return False
    os.replace(tmp, path)
    return True


def strip_media_metadata(file_path: str | Path, *, keep_icc: bool = True) -> str:
    """v7.9.1 shared metadata strip for every deliverable (web_plate_builder, typography_composer, dviet_motion_canvas_engine,
    visual_blocks). Order: the sibling skill strip-media-metadata (`STRIP_METADATA_Candidates`, lossless) -> built-in fallback
    (images: PIL re-save without EXIF / text chunks; video: `ffmpeg -map_metadata -1 -c copy`). Returns the method that worked
    ("strip-media-metadata", "pil", "ffmpeg") or "" after a LOUD warning when nothing could strip the file. Missing file -> ""."""
    p = Path(file_path)
    if not p.is_file():
        return ""
    for script in STRIP_METADATA_Candidates:
        if script.is_file():
            try:
                r = subprocess.run([sys.executable, str(script), *(["--keep-icc"] if keep_icc else []), str(p)], capture_output=True,
                                   text=True, encoding="utf-8", errors="replace", timeout=METADATA_STRIP_TIMEOUT_S, check=False)
                if r.returncode == 0:
                    return "strip-media-metadata"
            except (OSError, subprocess.SubprocessError) as exc:
                print(f"[WARN] strip-media-metadata failed on {p.name} ({type(exc).__name__}: {exc}); using the built-in strip",
                      file=sys.stderr)
            break
    if p.suffix.lower() in IMAGE_SUFFIXES:
        try:
            _strip_image_with_pil(p, keep_icc)
            return "pil"
        except Exception as exc:  # noqa: BLE001 - reported below, never silent
            err = f"PIL re-save failed: {exc}"
    else:
        err = "ffmpeg -map_metadata -1 failed" if _resolve_ffmpeg_bin() else "ffmpeg not found"
        if _strip_video_with_ffmpeg(p):
            return "ffmpeg"
    warnings.warn(f"METADATA NOT STRIPPED: {p} (strip-media-metadata skill not installed / failed; {err}). The file may still carry "
                  "EXIF / XMP / C2PA / generator tags: strip it before delivery.", stacklevel=2)
    return ""


def strip_media_metadata_if_available(file_path: Path) -> None:
    """Back-compat alias of `strip_media_metadata` (v7.9.1: never skips silently any more)."""
    strip_media_metadata(file_path)


# ---------------------------------------------------------------------------
# Safe Image -> Data-URL Loader + Studio Procedural Fallbacks
# ---------------------------------------------------------------------------

def _procedural_studio_svg_data_url(variant: str = "after", label: str = "") -> str:
    """Generates an ultra-clean studio artwork SVG data-URL when no external image is passed."""
    lbl = esc(label or variant.upper())
    if variant == "before":
        svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 720">
          <defs>
            <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stop-color="#292524"/>
              <stop offset="55%" stop-color="#1C1917"/>
              <stop offset="100%" stop-color="#0C0A09"/>
            </linearGradient>
            <radialGradient id="warm" cx="50%" cy="42%" r="55%">
              <stop offset="0%" stop-color="#78716C" stop-opacity="0.45"/>
              <stop offset="100%" stop-color="#1C1917" stop-opacity="0"/>
            </radialGradient>
          </defs>
          <rect width="600" height="720" fill="url(#bg)"/>
          <rect width="600" height="720" fill="url(#warm)"/>
          <g stroke="rgba(255,255,255,0.10)" stroke-width="1.5" fill="none">
            <line x1="0" y1="240" x2="600" y2="240" stroke-dasharray="6 6"/>
            <line x1="0" y1="480" x2="600" y2="480" stroke-dasharray="6 6"/>
            <line x1="300" y1="0" x2="300" y2="720" stroke-dasharray="6 6"/>
            <circle cx="300" cy="340" r="142"/>
          </g>
          <path d="M168 355 Q300 412 432 350 Q300 448 168 355 Z" fill="#A8A29E" fill-opacity="0.34" stroke="#D6D3D1" stroke-width="2.5"/>
          <text x="300" y="655" text-anchor="middle" fill="rgba(255,255,255,0.52)" font-family="sans-serif" font-size="22" letter-spacing="3">{lbl}</text>
        </svg>"""
    elif variant in ("raw1", "raw2", "raw3"):
        palettes = {
            "raw1": ("#1E293B", "#0F172A", "#F5C451", "#38BDF8"),
            "raw2": ("#1F242D", "#111318", "#34D399", "#FDE68A"),
            "raw3": ("#271A24", "#130D14", "#FF4D5E", "#F5C451"),
        }
        c1, c2, acc1, acc2 = palettes.get(variant, palettes["raw1"])
        svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 640">
          <defs>
            <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stop-color="{c1}"/>
              <stop offset="100%" stop-color="{c2}"/>
            </linearGradient>
            <radialGradient id="orb" cx="62%" cy="34%" r="54%">
              <stop offset="0%" stop-color="{acc1}" stop-opacity="0.52"/>
              <stop offset="55%" stop-color="{acc2}" stop-opacity="0.16"/>
              <stop offset="100%" stop-color="{c2}" stop-opacity="0"/>
            </radialGradient>
          </defs>
          <rect width="640" height="640" fill="url(#g)"/>
          <rect width="640" height="640" fill="url(#orb)"/>
          <circle cx="320" cy="276" r="118" fill="rgba(255,255,255,0.06)" stroke="rgba(255,255,255,0.22)" stroke-width="2"/>
          <path d="M110 520 C210 410, 340 430, 530 340 L530 560 L110 560 Z" fill="rgba(255,255,255,0.08)"/>
          <g stroke="rgba(255,255,255,0.34)" stroke-width="2" fill="none">
            <path d="M44 84 L44 44 L84 44"/>
            <path d="M596 84 L596 44 L556 44"/>
            <path d="M44 556 L44 596 L84 596"/>
            <path d="M596 556 L596 596 L556 596"/>
          </g>
        </svg>"""
    else:
        svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 920">
          <defs>
            <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stop-color="#0F2942"/>
              <stop offset="48%" stop-color="#0B192C"/>
              <stop offset="100%" stop-color="#060D18"/>
            </linearGradient>
            <radialGradient id="glow" cx="54%" cy="38%" r="58%">
              <stop offset="0%" stop-color="#7DD3FC" stop-opacity="0.46"/>
              <stop offset="52%" stop-color="#34D399" stop-opacity="0.18"/>
              <stop offset="100%" stop-color="#060D18" stop-opacity="0"/>
            </radialGradient>
            <linearGradient id="pearl" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stop-color="#FFFFFF"/>
              <stop offset="100%" stop-color="#E0F2FE"/>
            </linearGradient>
          </defs>
          <rect width="800" height="920" fill="url(#bg)"/>
          <rect width="800" height="920" fill="url(#glow)"/>
          <g stroke="rgba(125,211,252,0.20)" stroke-width="1.5" fill="none">
            <circle cx="400" cy="410" r="220"/>
            <circle cx="400" cy="410" r="168" stroke-dasharray="8 8"/>
            <line x1="120" y1="410" x2="680" y2="410"/>
            <line x1="400" y1="140" x2="400" y2="680"/>
          </g>
          <path d="M210 402 Q400 508 590 402 Q400 562 210 402 Z" fill="url(#pearl)" fill-opacity="0.92"/>
          <circle cx="515" cy="340" r="8" fill="#FFFFFF"/>
          <path d="M515 316 L515 364 M491 340 L539 340" stroke="#FFFFFF" stroke-width="2.5" stroke-linecap="round"/>
        </svg>"""
    b64 = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{b64}"


def image_to_safe_data_url(
    img_source: str | Path | None,
    *,
    fallback_variant: str = "after",
    fallback_label: str = "",
) -> str:
    """
    Converts a local path, `file://` URI, or `data:` URL into an inline base64 data-URL
    so Headless Chrome loads images 100% deterministically with zero path/CORS errors.
    """
    if not img_source:
        return _procedural_studio_svg_data_url(fallback_variant, fallback_label)
    raw = str(img_source).strip()
    if raw.startswith("data:image/"):
        return raw
    if raw.startswith(("http://", "https://")):
        return raw
    if raw.startswith("file://"):
        from urllib.parse import unquote, urlparse
        parsed = urlparse(raw)
        candidate = Path(unquote(parsed.path))
    else:
        candidate = Path(raw).expanduser()

    if candidate.is_file():
        mime, _ = mimetypes.guess_type(str(candidate))
        if not mime:
            ext = candidate.suffix.lower()
            mime = {
                ".png": "image/png",
                ".jpg": "image/jpeg",
                ".jpeg": "image/jpeg",
                ".webp": "image/webp",
                ".svg": "image/svg+xml",
            }.get(ext, "image/png")
        b64 = base64.b64encode(candidate.read_bytes()).decode("ascii")
        return f"data:{mime};base64,{b64}"

    return _procedural_studio_svg_data_url(fallback_variant, fallback_label)


# ---------------------------------------------------------------------------
# Deterministic Local @font-face CSS + Common Studio Motion Shell
# ---------------------------------------------------------------------------

def env_font_dirs() -> list[Path]:
    """v7.9.1: `$PFD_FONT_DIR` as a list of dirs (os.pathsep-separated), read at call time; [] when unset."""
    return [Path(d).expanduser() for d in os.environ.get("PFD_FONT_DIR", "").split(os.pathsep) if d.strip()]


# v10.0.2 R8a: basename -> path of every fontconfig font; a fc-list timeout or failure raises FontError (no silent empty map)
_fc_list_files = _fm.fc_list_files


def find_font_file(name: str, extra_dirs: Sequence[Path] = ()) -> Path | None:
    """First existing `name` in `$PFD_FONT_DIR`, then `FONT_ROOTS_TNEDIT`, then `extra_dirs`, then any fontconfig file with that
    name (`fc-list`); None when not installed (never a download)."""
    for root in [*env_font_dirs(), *FONT_ROOTS_TNEDIT, *extra_dirs]:
        cand = root / name
        if cand.is_file():
            return cand
    hit = _fc_list_files().get(name)
    return Path(hit) if hit and Path(hit).is_file() else None


def _tnedit_font(name: str) -> Path:
    """v7.9.0: a TNEDIT file that is not installed falls back to the same file in FONT_ROOT_BASE. Before, a missing folder left only the
    500 face (Inter-Medium) registered for 'Be Vietnam Pro', so every 600-800 line rendered as faux-bold Inter."""
    return find_font_file(name, (FONT_ROOT_BASE,)) or FONT_ROOTS_TNEDIT[0] / name


def _font_file(root: Path, name: str) -> Path:
    """v7.9.1: `name` in `$PFD_FONT_DIR`, then the optional user folder `root`, then `find_font_file` (TNEDIT dirs, fontconfig)."""
    for d in (*env_font_dirs(), root):
        if (d / name).is_file():
            return d / name
    return find_font_file(name) or root / name


_WARNED_FONTS: set[str] = set()


def _font_uri(path: Path) -> str:
    """file:// URI of an installed font; "" plus a loud (once per file) warning when it is missing."""
    if path.is_file():
        return path.as_uri()
    if str(path) not in _WARNED_FONTS:
        _WARNED_FONTS.add(str(path))
        warnings.warn(f"FONT NOT FOUND: {path.name} (looked in $PFD_FONT_DIR, {path.parent} and fontconfig): its @font-face is "
                      "skipped and Chrome falls back to another face. Install it or set PFD_FONT_DIR.", stacklevel=2)
    return ""


def build_font_face_css() -> str:
    """
    Maps verified local `.ttf`/`.otf` font files directly via `file://` URIs so Chrome
    never falls back to wrong fontconfig aliases (such as SVN-Helvetica masquerading as Be Vietnam Pro).
    v10.0.2 R8a: the faces come from presets/fonts_manifest.json (`font_manifest.resolve_all`): a missing required family raises
    FontError; a missing proprietary family (SF Mono, DFVN) is registered under its own name with its declared Vietnamese-complete
    fallback's files, so the substitution is the declared one and the plate engine reports it (R8b).
    """
    rules: list[str] = []

    def add_face(family: str, file_path: Path, weight: str = "400", style: str = "normal") -> None:
        ext = file_path.suffix.lower()
        fmt = "opentype" if ext == ".otf" else "truetype"
        rules.append(
            f"@font-face {{ font-family: '{family}'; src: url('{file_path.as_uri()}') format('{fmt}'); "
            f"font-weight: {weight}; font-style: {style}; font-display: block; }}"
        )

    for family, path, weight, style in _fm.css_faces(_fm.resolve_all_cached()):
        add_face(family, Path(path), weight, style)
    return "\n".join(rules)


def render_swash_hybrid_html_py(
    text: str,
    rest_font_family: str = "'Playfair Display', 'Be Vietnam Pro', Georgia, serif",
) -> str:
    """
    `@__dviet` Swash-Initial Hybrid Trick (#05/#06/#07/#08):
    If `text[0]` is an ASCII letter, wraps `text[0]` in ornate 'SVN-Aaron Script' / 'Playfair Display'
    italic 1.48em swash span and `text[1:]` in 'Playfair Display' Bold Italic / 'Be Vietnam Pro' Bold Italic
    so stacked Vietnamese NFC diacritics remain 100% legible.
    """
    clean = nfc(text)
    if not clean:
        return ""
    first = clean[0]
    rest = clean[1:]
    if first.isascii() and first.isalpha():
        return (
            f'<span class="swash-hybrid-init" style="display:inline-block;'
            f"font-family:'SVN-Aaron Script','Playfair Display',serif;font-style:italic;"
            f'font-weight:400;font-size:1.48em;line-height:0.84;margin-right:0.018em;'
            f'transform:translateY(0.03em) rotate(-1.5deg);">{esc(first)}</span>'
            f'<span class="swash-hybrid-rest" style="font-family:{rest_font_family};'
            f'font-style:italic;font-weight:700;">{esc(rest)}</span>'
        )
    return (
        f'<span class="swash-hybrid-rest" style="font-family:{rest_font_family};'
        f'font-style:italic;font-weight:700;">{esc(clean)}</span>'
    )


# v7.7.0 glow scale token: multiplies every `halationPulse` (hence every glow text-shadow blur). 1.0 = existing output.
# Override per process with env `PFD_GLOW_SCALE` or by assigning this module constant before building plates.
GLOW_SCALE: float = float(os.environ.get("PFD_GLOW_SCALE", "1.0"))
PAGE_LINE_GUARD = True  # v7.9.0 repair: the page-wide word-gap guard on every text line (False only for the tests' control renders)

COMMON_STUDIO_JS = r"""
// Cubic-Bezier solver (Newton-Raphson)
function solveCubicBezier(p1x, p1y, p2x, p2y, x) {
  if (x <= 0) return 0;
  if (x >= 1) return 1;
  const cx = 3 * p1x;
  const bx = 3 * (p2x - p1x) - cx;
  const ax = 1 - cx - bx;
  const cy = 3 * p1y;
  const by = 3 * (p2y - p1y) - cy;
  const ay = 1 - cy - by;
  const sampleX = (t) => ((ax * t + bx) * t + cx) * t;
  const sampleDerivX = (t) => (3 * ax * t + 2 * bx) * t + cx;
  const sampleY = (t) => ((ay * t + by) * t + cy) * t;

  let t = x;
  for (let i = 0; i < 8; i++) {
    const dx = sampleX(t) - x;
    if (Math.abs(dx) < 1e-6) break;
    const d = sampleDerivX(t);
    if (Math.abs(d) < 1e-6) break;
    t -= dx / d;
  }
  t = Math.max(0, Math.min(1, t));
  return sampleY(t);
}

// @__dviet Video #08 `Máy phát nhạc 3` exact snap curve: cubic-bezier(0.05, 0.92, 0.12, 1.00)
function player3Snap(u) {
  return solveCubicBezier(0.05, 0.92, 0.12, 1.00, Math.max(0, Math.min(1, u)));
}

// Velvet C2 Air-Cushion curve: cubic-bezier(0.16, 1.0, 0.30, 1.0)
function velvetC2(u) {
  return solveCubicBezier(0.16, 1.0, 0.30, 1.0, Math.max(0, Math.min(1, u)));
}

function airCushion(t) {
  return velvetC2(t);
}

function easeOutBack(u, s = 1.12) {
  if (u <= 0) return 0;
  if (u >= 1) return 1;
  const t = u - 1;
  return 1 + (s + 1) * t * t * t + s * t * t;
}

// Glow-2 optical halation envelope: 4f attack -> 1.45x peak, 28f decay -> 0.85x steady.
// v7.7.0: one global glow scale (default 1 = unchanged); a page can set window.__GLOW_SCALE (e.g. 0.5 = tight V21-style halo).
function halationPulse(u) {
  return (window.__GLOW_SCALE ?? __GLOW_SCALE_DEFAULT__) * halationPulse0(u);
}
function halationPulse0(u) {
  if (u <= 0) return 0;
  const attackEnd = 4 / 32;
  if (u <= attackEnd) {
    return 1.45 * (u / attackEnd);
  }
  if (u >= 1) return 0.85;
  return 1.45 + (0.85 - 1.45) * velvetC2((u - attackEnd) / (1 - attackEnd));
}

// Vietnamese NFC Grapheme Segmenter so stacked diacritics (ộ, ệ, ữ, ắ, ẳ) NEVER split
const __viSegmenter =
  typeof Intl !== "undefined" && typeof Intl.Segmenter === "function"
    ? new Intl.Segmenter("vi", { granularity: "grapheme" })
    : null;

function splitGraphemesVi(str) {
  const s = String(str ?? "").normalize("NFC");
  if (__viSegmenter) {
    return Array.from(__viSegmenter.segment(s), (item) => item.segment);
  }
  return Array.from(s);
}

function escapeHtmlJs(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

// @__dviet Swash-Initial Hybrid Trick (#05/#06/#07/#08)
function renderSwashHybridHtml(
  text,
  restFontFamily = "'Playfair Display', 'Be Vietnam Pro', Georgia, serif"
) {
  const graphemes = splitGraphemesVi(text);
  if (graphemes.length === 0) return "";
  const first = graphemes[0];
  const rest = graphemes.slice(1).join("");
  if (/^[A-Za-z]$/.test(first)) {
    return (
      `<span class="swash-hybrid-init" style="display:inline-block;font-family:'SVN-Aaron Script','Playfair Display',serif;font-style:italic;font-weight:400;font-size:1.48em;line-height:0.84;margin-right:0.018em;transform:translateY(0.03em) rotate(-1.5deg);">${escapeHtmlJs(first)}</span>` +
      `<span class="swash-hybrid-rest" style="font-family:${restFontFamily};font-style:italic;font-weight:700;">${escapeHtmlJs(rest)}</span>`
    );
  }
  return `<span class="swash-hybrid-rest" style="font-family:${restFontFamily};font-style:italic;font-weight:700;">${escapeHtmlJs(graphemes.join(""))}</span>`;
}

// Universal real-second timestamp progress (`tSec = frameIdx / fps`, NOT clip-percentage)
function resolveSceneTimeSec(frameIdx, totalFrames, fps, stillHeroSec = 2.4) {
  const safeFps = Math.max(1, Number(fps) || 60);
  if (totalFrames <= 1) return stillHeroSec;
  return Number(frameIdx) / safeFps;
}

function timeProgress(tSec, startSec, durSec = 0.26, easeFn = player3Snap) {
  const dur = Number(durSec);
  if (!(dur > 1e-6)) return tSec >= Number(startSec) ? 1 : 0;
  const raw = (tSec - Number(startSec)) / dur;
  if (raw <= 0) return 0;
  if (raw >= 1) return 1;
  return typeof easeFn === "function" ? easeFn(raw) : raw;
}

// Settled text gentle micro-float + scale creep so plates NEVER freeze dead
function applyHoldMicroFloat(el, tSec, birthSec, ampY = 4.5, scaleCreep = 0.024) {
  if (!el) return { dy: 0, scale: 1 };
  const age = Math.max(0, tSec - Number(birthSec || 0));
  if (age <= 0) return { dy: 0, scale: 1 };
  const ramp = Math.min(1, age / 0.32);
  const dy = -Math.sin(age * 2.45) * ampY * ramp;
  const sc = 1 + (Math.min(1, age / 3.0) * scaleCreep + 0.0035 * Math.sin(age * 1.85)) * ramp;
  const tx = `translate3d(0, ${dy.toFixed(2)}px, 0) scale(${sc.toFixed(4)})`;
  el.style.transform = el.style.transform ? `${el.style.transform} ${tx}` : tx;
  return { dy, scale: sc };
}

// Smooth optical blur + upward/fade cushion exit at end of clip
function applyCleanExit(el, tSec, clipDurSec, exitDurSec = 0.14) {
  if (!el || !(clipDurSec > exitDurSec * 1.6) || !(exitDurSec > 0)) return 1;
  const exitStart = clipDurSec - exitDurSec;
  if (tSec <= exitStart) return 1;
  const u = Math.max(0, Math.min(1, (tSec - exitStart) / exitDurSec));
  const e = solveCubicBezier(0.38, 0.0, 1.0, 1.0, u);
  const remain = Math.max(0, 1 - e);
  const curOp = Number.parseFloat(el.style.opacity || "1");
  el.style.opacity = String(((Number.isFinite(curOp) ? curOp : 1) * remain).toFixed(4));
  const tx = `translate3d(0, ${(-16 * e).toFixed(2)}px, 0) scale(${(1 - 0.028 * e).toFixed(4)})`;
  el.style.transform = el.style.transform ? `${el.style.transform} ${tx}` : tx;
  const blurStr = `blur(${(5.5 * e).toFixed(2)}px)`;
  el.style.filter = el.style.filter && el.style.filter !== "none"
    ? `${el.style.filter} ${blurStr}`
    : blurStr;
  return remain;
}

function segProgress(normT, start, end) {
  if (end <= start) return normT >= start ? 1 : 0;
  return airCushion((normT - start) / (end - start));
}

// v7.9.0 entrance word-spacing guard. `entranceWordSpacingEm` is the JS mirror of motion_gate.entrance_word_spacing_em (the tests
// compare both): extra word spacing (em of the unscaled font) = max(0, MIN_EM + 2 blur / (s font) + shift / font - natural gap).
// Every [data-ws-nat0] line (resting ink gap at letter-spacing 0, measured in Python) gets it on every frame from its current
// screen-space blur (own + ancestor `filter: blur()`, each times that element's screen scale), screen scale and letter-spacing, so
// the gap stays >= 0.25 em while blurred and eases back to the natural spacing exactly as the blur reaches 0.
const __WORD_GAP_MIN_EM = __WORD_GAP_MIN_EM_VALUE__;
function entranceWordSpacingEm(blurPx, scale, fontPx, naturalGapEm, shiftPx = 0) {
  const s = Math.max(Number(scale) || 1, 1e-3);
  const f = Math.max(Number(fontPx) || 1, 1e-3);
  const need = __WORD_GAP_MIN_EM + 2 * Math.max(0, Number(blurPx) || 0) / (s * f) + Math.max(0, Number(shiftPx) || 0) / f;
  return Math.max(0, Math.ceil((need - Number(naturalGapEm)) * 1e4 - 1e-6) / 1e4);
}
function __screenScale(el) {
  let m = new DOMMatrix();
  for (let n = el; n && n.nodeType === 1; n = n.parentElement) {
    const t = getComputedStyle(n).transform;
    if (t && t !== "none") m = new DOMMatrix(t).multiply(m);
  }
  let s = Math.sqrt(Math.abs(m.a * m.d - m.b * m.c));
  const r = el.getBoundingClientRect();
  if (el.offsetWidth > 0 && el.offsetHeight > 0) s = Math.min(s, r.width / el.offsetWidth, r.height / el.offsetHeight);
  return s;
}
function __filterBlurPx(el) {
  const f = getComputedStyle(el).filter;
  if (!f || f === "none") return 0;
  let s = 0;
  for (const m of f.matchAll(/blur\(\s*([\d.]+)px\s*\)/g)) s += Number(m[1]);
  return s;
}
function wordGapGuardLine(el) {
  const nat0 = Number(el.dataset.wsNat0);
  if (!Number.isFinite(nat0)) return 0;
  const cs = getComputedStyle(el);
  const f = parseFloat(cs.fontSize) || 1;
  const ls = cs.letterSpacing === "normal" ? 0 : (parseFloat(cs.letterSpacing) || 0) / f;
  let blur = 0;
  for (let n = el; n && n.nodeType === 1; n = n.parentElement) {
    const b = __filterBlurPx(n);
    if (b) blur += b * __screenScale(n);
  }
  const ws = entranceWordSpacingEm(blur, __screenScale(el), f, nat0 + 2 * ls);
  el.style.wordSpacing = `${ws.toFixed(4)}em`;
  document.querySelectorAll(`[data-ws-follow="${el.id}"]`).forEach((g) => { g.style.wordSpacing = el.style.wordSpacing; });
  return ws;
}
function applyWordGapGuard() {
  document.querySelectorAll("[data-ws-nat0]").forEach((el) => wordGapGuardLine(el));
  if (__PFD_LINE_GUARD) __pfdLineRoots().forEach((el) => __pfdLineGapGuard(el));
}

// v7.9.0 repair (2026-11-26): EVERY other drawn text line of EVERY template is guarded too (entrance, hold and the applyCleanExit
// blur): a line = the nearest non-inline ancestor of a non-empty text node (SVG: its <text>), minus the [data-ws-nat0] /
// [data-pfd-line] lines (own guards above), [data-pfd-glow] bloom copies and [data-ws-follow] copies (they take their leader's
// spacing; the leader counts their blur). Each frame the line goes back to its template word-spacing, its narrowest adjacent-word
// INK gap is measured in the DOM (same metric as the engine probe: range boxes + canvas ink bounds, along the path for text on a
// path), and the spaces widen by `entranceWordSpacingEm(blur per neighbour, screen scale, font, measured gap)` - so the gap is
// >= 0.25 em at rest too and eases back to that resting value as the blur reaches 0.
const __PFD_LINE_GUARD = __PFD_LINE_GUARD_VALUE__;
let __pfdGuardCtx = null;  // created on first use (the script is also evaluated outside a page, in node)
function __pfdLineRootOf(node) {
  let n = node.parentElement;
  if (!n || !node.textContent.trim() || n.closest("script, style, title, defs, noscript, template")) return null;
  if (n instanceof SVGElement) return n.closest("text") || n;
  while (n.parentElement && n !== document.body && getComputedStyle(n).display.startsWith("inline")) n = n.parentElement;
  return n;
}
function __pfdLineRoots() {
  const set = new Set();
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const r = __pfdLineRootOf(node);
    if (r && !r.closest("[data-pfd-glow], [data-ws-nat0], [data-pfd-line], [data-ws-follow]")) set.add(r);
  }
  return Array.from(set);
}
// screen scale of an element: its transform chain, capped by its drawn box / FRACTIONAL layout box (offsetWidth is rounded)
function __pfdGuardScale(el) {
  let m = new DOMMatrix();
  for (let n = el; n && n.nodeType === 1; n = n.parentElement) {
    const t = getComputedStyle(n).transform;
    if (t && t !== "none") m = new DOMMatrix(t).multiply(m);
  }
  const ms = el instanceof SVGElement ? null : Math.sqrt(Math.abs(m.a * m.d - m.b * m.c));
  let bs = null;
  if (el instanceof SVGElement) {
    let bb = null;
    try { bb = el.getBBox(); } catch (e) { bb = null; }
    const r = el.getBoundingClientRect();
    if (bb && bb.width > 0 && bb.height > 0) bs = Math.min(r.width / bb.width, r.height / bb.height);
  } else {
    for (let n = el; n && n.nodeType === 1 && !(n instanceof SVGElement); n = n.parentElement) {
      const cs = getComputedStyle(n);
      if (!cs.width.endsWith("px") || !cs.height.endsWith("px")) continue;
      let w = parseFloat(cs.width), h = parseFloat(cs.height);
      if (cs.boxSizing !== "border-box") {
        const px = (k) => parseFloat(cs[k]) || 0;
        w += px("paddingLeft") + px("paddingRight") + px("borderLeftWidth") + px("borderRightWidth");
        h += px("paddingTop") + px("paddingBottom") + px("borderTopWidth") + px("borderBottomWidth");
      }
      if (!(w > 0) || !(h > 0) || Math.abs(w - n.offsetWidth) > 1 || Math.abs(h - n.offsetHeight) > 1) break;
      const rr = n.getBoundingClientRect();
      bs = Math.min(rr.width / w, rr.height / h);
      break;
    }
  }
  if (ms == null) return bs == null ? 1 : bs;
  return bs == null ? ms : Math.min(ms, bs);
}
function __pfdChainBlurPx(el) {
  let b = 0;
  for (let n = el; n && n.nodeType === 1; n = n.parentElement) { const v = __filterBlurPx(n); if (v) b += v * __pfdGuardScale(n); }
  return b;
}
function __pfdInk(el, ch) {
  if (!__pfdGuardCtx) __pfdGuardCtx = document.createElement("canvas").getContext("2d");
  const cs = getComputedStyle(el);
  __pfdGuardCtx.font = cs.fontStyle + " " + cs.fontWeight + " " + cs.fontSize + " " + cs.fontFamily;
  if ("letterSpacing" in __pfdGuardCtx) __pfdGuardCtx.letterSpacing = "0px";
  const m = __pfdGuardCtx.measureText(ch);
  return { l: m.actualBoundingBoxLeft, r: m.actualBoundingBoxRight };
}
function __pfdLineDeficitPx(root, chars, copyBlur) {
  // widest extra word spacing (px of the space's own CSS box) any adjacent-word pair of `root` still needs on this frame
  const rect = (c) => { const r = document.createRange(); r.setStart(c.node, c.i); r.setEnd(c.node, c.i + c.g.length); return r.getBoundingClientRect(); };
  let addPx = 0;
  for (let k = 1; k < chars.length - 1; k++) {
    if (!chars[k].space || chars[k - 1].space) continue;
    let j = k; while (j < chars.length && chars[j].space) j++;
    if (j >= chars.length) break;
    const a = chars[k - 1], b = chars[j], sp = chars[k];
    const ra = rect(a), rb = rect(b);
    if (Math.min(ra.bottom, rb.bottom) - Math.max(ra.top, rb.top) < 0.5 * Math.min(ra.height, rb.height)) continue;  // line break
    let sa = __pfdGuardScale(a.host), sb = __pfdGuardScale(b.host), ss = __pfdGuardScale(sp.host);
    const ia = __pfdInk(a.host, a.g), ib = __pfdInk(b.host, b.g);
    let gap = (rb.left - ib.l * sb) - (ra.left + ia.r * sa);
    if (a.host === b.host && a.node === b.node && a.host instanceof SVGTextContentElement && typeof a.host.getSubStringLength === "function") {
      const ctm = a.host.getScreenCTM();
      sa = sb = ss = ctm ? Math.sqrt(Math.abs(ctm.a * ctm.d - ctm.b * ctm.c)) : 1;
      gap = ((a.host.getSubStringLength(0, b.i) - ib.l) - (a.host.getSubStringLength(0, a.i) + ia.r)) * sa;
    }
    const blur = Math.max(__pfdChainBlurPx(a.host) + __pfdChainBlurPx(b.host), 2 * copyBlur);
    const fa = parseFloat(getComputedStyle(a.host).fontSize) || 1, fb = parseFloat(getComputedStyle(b.host).fontSize) || 1;
    const f = Math.max(fa, fb), s = Math.max(sa * fa, sb * fb) / f;
    const em = entranceWordSpacingEm(blur / 2, s, f, gap / (s * f));  // the ONE helper: extra em of the unscaled font
    if (em > 0 && ss > 0) addPx = Math.max(addPx, em * f * s / ss);
  }
  return addPx;
}
function __pfdLineGapGuard(root) {
  const follow = root.id ? Array.from(document.querySelectorAll(`[data-ws-follow="${root.id}"]`)) : [];
  if (root.dataset.wsBase === undefined) root.dataset.wsBase = root.style.wordSpacing || "";
  const set = (px) => {
    const ws = px > 0 ? `calc(${root.dataset.wsBase || "0px"} + ${px.toFixed(3)}px)` : root.dataset.wsBase;
    root.style.wordSpacing = ws;
    follow.forEach((g) => { g.style.wordSpacing = ws; });
  };
  set(0);
  const copyBlur = follow.reduce((m, g) => Math.max(m, __pfdChainBlurPx(g)), 0);  // an echo copy is blurred on its own
  const chars = [];
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (__pfdLineRootOf(node) !== root) continue;
    const seg = typeof Intl !== "undefined" && Intl.Segmenter ? Array.from(new Intl.Segmenter("vi", { granularity: "grapheme" }).segment(node.textContent), (x) => [x.index, x.segment]) : Array.from(node.textContent).map((c, i) => [i, c]);
    for (const [i, g] of seg) chars.push({ node, i, g, host: node.parentElement, space: /^\s+$/.test(g) });
  }
  // a rotated / skewed ancestor is measured as its pure scale (as the probe does): the gap runs along the line, not the screen x
  const derot = [];
  for (let n = root; n && n.nodeType === 1; n = n.parentElement) {
    const t = getComputedStyle(n).transform;
    if (!t || t === "none") continue;
    const m = new DOMMatrix(t);
    if (Math.abs(m.b) < 1e-6 && Math.abs(m.c) < 1e-6) continue;
    const k = Math.sqrt(Math.abs(m.a * m.d - m.b * m.c));
    derot.push([n, n.style.transform]);
    n.style.transform = "matrix(" + k + ",0,0," + k + "," + m.e + "," + m.f + ")";
  }
  let addPx = 0;
  try {
    for (let it = 0; it < 4; it++) {  // the gap is re-measured after each widening (sub-pixel layout, scale read from the box)
      const d = __pfdLineDeficitPx(root, chars, copyBlur);
      if (!(d > 0.004)) break;
      addPx += d + 0.01;
      set(addPx);
    }
  } finally {
    for (const [n, t] of derot.reverse()) n.style.transform = t;
  }
  return addPx;
}

function applyOptionalPillEntrance(tSec, badgeAtSec, durSec = 0.22) {
  const pill = document.getElementById("ktOptPill");
  if (!pill) return;
  const pP = timeProgress(tSec, badgeAtSec, durSec, velvetC2);
  pill.style.opacity = String(pP.toFixed(4));
  pill.style.visibility = pP > 0.002 ? "visible" : "hidden";
  pill.style.transform = `translate3d(0, ${((1 - pP) * 14).toFixed(2)}px, 0)`;
}
"""


def studio_common_js() -> str:
    """`COMMON_STUDIO_JS` with the module constant `GLOW_SCALE` substituted as the `window.__GLOW_SCALE ?? <default>` fallback."""
    return (COMMON_STUDIO_JS.replace("__GLOW_SCALE_DEFAULT__", f"{float(GLOW_SCALE):g}")
            .replace("__WORD_GAP_MIN_EM_VALUE__", f"{float(WORD_GAP_MIN_EM):g}")
            .replace("__PFD_LINE_GUARD_VALUE__", "true" if PAGE_LINE_GUARD else "false"))


def wrap_studio_document(
    *,
    width: int,
    height: int,
    extra_css: str,
    body_html: str,
    frame_js: str,
    theme: str = "dark",
) -> str:
    font_css = build_font_face_css()
    body_color = "#14171F" if nfc(theme).strip().lower() == "light" else "#FAFAFA"
    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8" />
<style>
{font_css}

*, *::before, *::after {{
  box-sizing: border-box;
  margin: 0;
  padding: 0;
  -webkit-font-smoothing: antialiased;
  text-rendering: geometricPrecision;
}}

html, body {{
  width: {width}px;
  height: {height}px;
  overflow: hidden;
  background: rgba(0, 0, 0, 0) !important;
  font-family: 'Be Vietnam Pro', 'Inter', sans-serif;
  color: {body_color};
}}

.stage-root {{
  position: relative;
  width: {width}px;
  height: {height}px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: transparent;
}}

{extra_css}
</style>
</head>
<body>
<div class="stage-root" id="stageRoot">
{body_html}
</div>
<script>
{studio_common_js()}
{frame_js}
// v7.9.0: every frame ends with the entrance word-spacing guard (no-op without [data-ws-nat0] lines)
if (typeof window.__setFrame === "function") {{
  const __pfdSetFrame = window.__setFrame;
  window.__setFrame = function(...args) {{
    const r = __pfdSetFrame.apply(this, args);
    applyWordGapGuard();
    return r;
  }};
  applyWordGapGuard();
}}
</script>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# Template 1: `dviet_overlapping_feather_cluster` (Video #10 + #08 + #14)
# ---------------------------------------------------------------------------

def _build_dviet_overlapping_feather_cluster(props: dict[str, Any], width: int, height: int) -> str:
    pal = resolve_jewel_palette(props.get("jewel_accent") or props.get("accent") or "gold")
    kicker = nfc(props.get("kicker", "BÍ MẬT DỰNG PHIM TRIỆU VIEW"))
    main_text = nfc(props.get("main_text", "CHUYỂN ĐỘNG MƯỢT"))
    accent_text = nfc(props.get("accent_text", "Chuẩn Điện Ảnh"))
    badge_text = nfc(props.get("badge_text", ""))
    accent_font_key = nfc(props.get("accent_font", "playfair")).lower()
    swash_dropcap = bool(props.get("swash_dropcap", True))
    align = nfc(props.get("align", "center")).lower()

    main_len = max(1, len(main_text))
    auto_main = min(118, max(68, int((width * 0.84) / max(7.2, main_len * 0.58))))
    main_size = int(props.get("main_size") or auto_main)
    # Strict 1 : 3.2 scale between parasitic kicker and main ExtraBold hero block
    kicker_size = int(props.get("kicker_size") or secondary_text_px(props))  # v7.9.0: 70 px secondary (was main / 3.2, 21-37 px)
    acc_len = max(1, len(accent_text))
    auto_acc = min(round(main_size * 0.88), int((width * 0.86) / max(7.0, acc_len * 0.48)))
    accent_size = int(props.get("accent_size") or max(secondary_text_px(props), auto_acc))
    nowrap_hero = "nowrap" if main_len <= 24 and "\n" not in main_text else "normal"
    nowrap_acc = "nowrap" if acc_len <= 26 and "\n" not in accent_text else "normal"

    is_script = accent_font_key in ("aaron", "script", "svn-aaron", "svn-aaron script")
    accent_font_family = (
        "'SVN-Aaron Script', 'Playfair Display', serif"
        if is_script
        else "'Playfair Display', Georgia, serif"
    )
    accent_font_style = "normal" if is_script else "italic"
    accent_font_weight = "400" if is_script else "700"

    if accent_text and swash_dropcap:
        first_ch = esc(accent_text[0])
        rest_ch = esc(accent_text[1:])
        accent_inner_html = (
            f'<span class="swash-cap">{first_ch}</span><span class="accent-rest">{rest_ch}</span>'
        )
    else:
        accent_inner_html = f'<span class="accent-rest">{esc(accent_text)}</span>'

    flex_align = {"left": "flex-start", "right": "flex-end"}.get(align, "center")
    text_align = {"left": "left", "right": "right"}.get(align, "center")

    badge_html = ""
    if badge_text:
        badge_html = f"""
        <div class="glass-pill-badge" id="dvBadge">
          <span class="pill-dot"></span>
          <span class="pill-text">{esc(badge_text)}</span>
        </div>
        """

    kicker_html = ""
    if kicker:
        kicker_html = f"""
        <div class="kicker-row" id="dvKicker">
          <span class="kicker-bar"></span>
          <span class="kicker-label">{esc(kicker)}</span>
        </div>
        """

    css = f"""
    .dviet-cluster {{
      position: relative;
      display: flex;
      flex-direction: column;
      align-items: {flex_align};
      justify-content: center;
      text-align: {text_align};
      max-width: {int(width * 0.94)}px;
      padding: 28px 36px;
    }}

    /* Parasitic Kicker: exact 1 : 3.2 scale, #FAFAFA, anchored < 8px from Main Hero */
    .kicker-row {{
      position: relative;
      z-index: 4;
      display: inline-flex;
      align-items: center;
      gap: 0.22em;
      font-family: 'Be Vietnam Pro', 'Inter', sans-serif;
      font-weight: 500;
      font-size: {kicker_size}px;
      line-height: 1.25;
      letter-spacing: 0.04em;
      text-transform: uppercase;
      color: #FAFAFA;
      padding: 0.32em 0.25em;
      margin-bottom: calc(-0.32em - 0.26em + 5px); /* Tight parasitic gap = 5px (< 8px) */
      text-shadow: 0 4px 18px rgba(0, 0, 0, 0.42);
      will-change: transform, opacity;
    }}

    .kicker-bar {{
      width: 0.42em;
      height: 0.07em;
      border-radius: 99px;
      background: {pal["hex"]};
      box-shadow: 0 0 12px {pal["glow_outer"]};
      flex-shrink: 0;
    }}

    /* Main Hero Block: Be Vietnam Pro ExtraBold, -0.038em, Feather=29 bottom mask, 0px stroke */
    .hero-feather-wrap {{
      position: relative;
      z-index: 2;
      filter: drop-shadow(0 8px 24px rgba(0, 0, 0, 0.55));
    }}

    .hero-feather-line {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 800;
      font-size: {main_size}px;
      line-height: 1.12;
      letter-spacing: -0.038em;
      white-space: {nowrap_hero};
      color: #FAFAFA;
      -webkit-text-stroke: 0px transparent;
      /* Generous 0.32em x 0.25em padding protects 134/134 NFC diacritics (ộ, ệ, ữ, ắ, ẳ) */
      padding: 0.32em 0.25em;
      -webkit-mask-image: linear-gradient(
        to bottom,
        rgba(0, 0, 0, 1) 0%,
        rgba(0, 0, 0, 1) 54%,
        rgba(0, 0, 0, 0.06) 96%
      );
      mask-image: linear-gradient(
        to bottom,
        rgba(0, 0, 0, 1) 0%,
        rgba(0, 0, 0, 1) 54%,
        rgba(0, 0, 0, 0.06) 96%
      );
      will-change: transform, opacity;
    }}

    /* Overlapping Script / Serif Jewel Accent with Swash Drop-Cap + Glow 2 Halation */
    .accent-overlap-line {{
      position: relative;
      z-index: 5;
      font-family: {accent_font_family};
      font-style: {accent_font_style};
      font-weight: {accent_font_weight};
      font-size: {accent_size}px;
      line-height: 1.16;
      white-space: {nowrap_acc};
      letter-spacing: {"0.01em" if is_script else "-0.015em"};
      color: {pal["hex"]};
      padding: 0.32em 0.25em;
      margin-top: calc(-0.66em - 0.22em);
      /* Glow 2 soft optical halation — zero black stroke */
      text-shadow:
        0 0 14px {pal["glow_inner"]},
        0 0 38px {pal["glow_outer"]},
        0 0 74px {pal["glow_ambient"]},
        0 10px 26px rgba(0, 0, 0, 0.56);
      will-change: transform, opacity;
    }}

    .swash-cap {{
      display: inline-block;
      font-family: {accent_font_family};
      font-style: italic;
      font-weight: 700;
      font-size: 1.26em;
      line-height: 1;
      color: {pal["bright"]};
      margin-right: 0.015em;
      transform: translateY(0.02em) rotate(-2deg);
      text-shadow:
        0 0 18px {pal["glow_inner"]},
        0 0 44px {pal["glow_outer"]};
    }}

    .glass-pill-badge {{
      position: relative;
      z-index: 6;
      margin-top: 0;
      display: inline-flex;
      align-items: center;
      gap: 0.2em;
      padding: 0.04em 0.4em;
      border-radius: 999px;
      background: rgba(18, 20, 26, 0.78);
      backdrop-filter: blur(20px) saturate(160%);
      -webkit-backdrop-filter: blur(20px) saturate(160%);
      border: 1px solid rgba(255, 255, 255, 0.16);
      box-shadow:
        inset 0 1px 0 rgba(255, 255, 255, 0.36),
        0 16px 38px rgba(0, 0, 0, 0.50),
        0 0 24px {pal["glow_ambient"]};
      font-size: {secondary_text_px(props)}px;
      max-width: {width - 80}px;
    }}

    .pill-dot {{
      width: 0.2em;
      height: 0.2em;
      border-radius: 50%;
      background: {pal["hex"]};
      box-shadow: 0 0 12px {pal["hex"]};
      flex-shrink: 0;
    }}

    .pill-text {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 600;
      font-size: {secondary_text_px(props)}px;
      letter-spacing: 0.03em;
      text-transform: uppercase;
      color: #F8FAFC;
      padding: 0.12em 0.08em;
      line-height: 1.15;
    }}
    """

    body = f"""
    <div class="dviet-cluster" id="dvCluster">
      {kicker_html}
      <div class="hero-feather-wrap">
        <div class="hero-feather-line" id="dvHero">{esc(main_text)}</div>
      </div>
      <div class="accent-overlap-line" id="dvAccent">{accent_inner_html}</div>
      {badge_html}
    </div>
    """

    js = r"""
    window.__setFrame = function(frameIdx, totalFrames, fps) {
      const norm = totalFrames <= 1 ? 1 : frameIdx / (totalFrames - 1);
      const pKick = segProgress(norm, 0.00, 0.34);
      const pHero = segProgress(norm, 0.06, 0.48);
      const pAcc  = segProgress(norm, 0.16, 0.64);
      const pBdg  = segProgress(norm, 0.28, 0.76);

      const kick = document.getElementById("dvKicker");
      if (kick) {
        kick.style.opacity = String(pKick);
        kick.style.transform = `translate3d(0, ${(1 - pKick) * 18}px, 0)`;
      }
      const hero = document.getElementById("dvHero");
      if (hero) {
        hero.style.opacity = String(pHero);
        hero.style.transform = `translate3d(0, ${(1 - pHero) * 32}px, 0) scale(${0.94 + 0.06 * pHero})`;
      }
      const acc = document.getElementById("dvAccent");
      if (acc) {
        acc.style.opacity = String(pAcc);
        acc.style.transform = `translate3d(${(1 - pAcc) * -22}px, ${(1 - pAcc) * 20}px, 0) scale(${0.92 + 0.08 * pAcc})`;
      }
      const bdg = document.getElementById("dvBadge");
      if (bdg) {
        bdg.style.opacity = String(pBdg);
        bdg.style.transform = `translate3d(0, ${(1 - pBdg) * 16}px, 0)`;
      }
    };
    window.__setFrame(1, 1, 30);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js)


# ---------------------------------------------------------------------------
# Template 2: `frosted_glass_bento_steps` (01 • 02 • 03 Glassmorphism Bento)
# ---------------------------------------------------------------------------

_BENTO_DEMO_STEPS: list[dict[str, str]] = [
    {
        "num": "01",
        "title": "Chẩn Đoán Gốc",
        "desc": "Khóa tỷ lệ & ánh sáng",
        "tag": "NỀN TẢNG",
    },
    {
        "num": "02",
        "title": "Tinh Chỉnh Đa Lớp",
        "desc": "Tách nền, cân sáng",
        "tag": "CỐT LÕI",
    },
    {
        "num": "03",
        "title": "Xuất Bản 4K",
        "desc": "Âm chuẩn -14 LUFS",
        "tag": "HOÀN THIỆN",
    },
]


def _build_frosted_glass_bento_steps(props: dict[str, Any], width: int, height: int) -> str:
    pal = resolve_jewel_palette(props.get("jewel_accent") or props.get("accent") or "emerald")
    theme = nfc(props.get("theme", "dark")).lower()
    is_light = theme == "light"

    kicker = _prop_or_demo("frosted_glass_bento_steps", props, "kicker", "LỘ TRÌNH 3 BƯỚC", required=False)
    title = _prop_or_demo("frosted_glass_bento_steps", props, "title", "Quy Trình Thực Chiến", required=False)
    # v7.9.0: every text >= 66 px on the canvas (secondary 70, titles 84) -> one-column cards, number + tag share the meta row
    sec = secondary_text_px(props)
    ttl = round(sec * 1.2)
    bottom_note = nfc(props.get("bottom_note", ""))
    bottom_note_at_s = float(props.get("bottom_note_at_s", 1.25))
    raw_triggers = props.get("card_triggers_s") or [0.04, 0.30, 0.54]
    card_triggers_s = [float(raw_triggers[i]) if i < len(raw_triggers) else 0.04 + i * 0.26 for i in range(3)]
    exit_dur_s = float(props.get("exit_dur_s", 0.14))

    raw_steps = props.get("steps") or (_BENTO_DEMO_STEPS if props.get("demo") else None)
    if not raw_steps:
        raise ValueError("frosted_glass_bento_steps: required prop 'steps' is missing (pass it, or demo=true / --demo for self-test text)")

    steps = list(raw_steps)[:3]
    while len(steps) < 3:
        idx = len(steps) + 1
        steps.append({"num": f"0{idx}", "title": f"Bước 0{idx}", "desc": "", "tag": "CHUẨN"})

    shell_bg = "rgba(248, 250, 252, 0.84)" if is_light else "rgba(18, 20, 26, 0.78)"
    card_bg = "rgba(255, 255, 255, 0.72)" if is_light else "rgba(24, 27, 36, 0.72)"
    border_col = "rgba(15, 23, 42, 0.12)" if is_light else "rgba(255, 255, 255, 0.14)"
    text_main = "#0F172A" if is_light else "#FAFAFA"
    text_sub = "rgba(15, 23, 42, 0.70)" if is_light else "rgba(226, 232, 240, 0.76)"
    muted_num = "rgba(15, 23, 42, 0.24)" if is_light else "rgba(255, 255, 255, 0.22)"

    svg_icons = [
        """<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2"/></svg>""",
        """<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>""",
        """<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/></svg>""",
    ]

    cards_html_parts = []
    for idx, st in enumerate(steps):
        num = esc(st.get("num") or f"0{idx + 1}")
        st_title = esc(st.get("title", ""))
        st_desc = esc(st.get("desc", ""))
        st_tag = esc(st.get("tag", f"BƯỚC 0{idx + 1}"))
        cards_html_parts.append(f"""
        <div class="bento-step-card" id="bentoCard{idx}">
          <div class="card-specular-top"></div>
          <div class="step-meta-row">
            <div class="step-num-ring" id="stepRing{idx}">
              <span class="step-num" id="stepNum{idx}">{num}</span>
            </div>
            <span class="step-tag-pill" id="stepTag{idx}">
              <span class="step-icon">{svg_icons[idx % 3]}</span>
              {st_tag}
            </span>
            <span class="step-status-dot" id="stepDot{idx}"></span>
          </div>
          <div class="step-title">{st_title}</div>
          {f'<div class="step-desc">{st_desc}</div>' if st_desc else ""}
        </div>
        """)

    bottom_note_html = ""
    if bottom_note:
        bottom_note_html = f"""
        <div class="bento-bottom-note" id="bentoBottomNote">{render_swash_hybrid_html_py(bottom_note)}</div>
        """

    css = f"""
    .bento-perspective-stage {{
      perspective: 1300px;
      display: flex;
      align-items: center;
      justify-content: center;
    }}

    .bento-wrapper {{
      position: relative;
      width: {width - 56}px;
      padding: 40px 36px 42px;
      border-radius: 38px;
      background: {shell_bg};
      backdrop-filter: blur(24px) saturate(165%);
      -webkit-backdrop-filter: blur(24px) saturate(165%);
      border: 1px solid {border_col};
      box-shadow: 0 24px 60px rgba(0, 0, 0, 0.55);
      overflow: hidden;
      transform-style: preserve-3d;
      will-change: transform, opacity;
    }}

    /* Continuous sweeping specular glass sheen */
    .shell-sheen-sweep {{
      position: absolute;
      top: -35%;
      bottom: -35%;
      width: 38%;
      background: linear-gradient(
        105deg,
        rgba(255, 255, 255, 0.0) 0%,
        rgba(255, 255, 255, 0.09) 48%,
        rgba(255, 255, 255, 0.16) 52%,
        rgba(255, 255, 255, 0.0) 100%
      );
      transform: skewX(-18deg);
      pointer-events: none;
      z-index: 6;
    }}

    /* 1px luminous top specular edge */
    .shell-specular-top {{
      position: absolute;
      top: 0;
      left: 6%;
      right: 6%;
      height: 1px;
      background: linear-gradient(90deg, transparent, rgba(255,255,255,0.68), transparent);
      pointer-events: none;
    }}

    /* Contained ambient jewel orb refracting inside frosted shell */
    .ambient-orb-1 {{
      position: absolute;
      width: 360px;
      height: 360px;
      right: -90px;
      top: -90px;
      border-radius: 50%;
      background: radial-gradient(circle, {pal["glow_outer"]} 0%, transparent 70%);
      filter: blur(26px);
      pointer-events: none;
      z-index: 0;
    }}

    .bento-header {{
      position: relative;
      z-index: 2;
      display: flex;
      flex-direction: column;
      gap: 12px;
      margin-bottom: 26px;
    }}

    .header-top-rail {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px 20px;
    }}

    .bento-kicker {{
      font-size: {sec}px;
      line-height: 1.15;
      font-weight: 600;
      letter-spacing: 0.03em;
      text-transform: uppercase;
      color: {pal["hex"]};
      padding: 0.20em 0.10em;
    }}

    .rail-steps-indicator {{
      display: inline-flex;
      align-items: center;
      gap: 0.18em;
      padding: 0.04em 0.36em;
      border-radius: 999px;
      background: rgba(255, 255, 255, 0.06);
      border: 1px solid {border_col};
      font-family: 'Studio Mono', monospace;
      font-size: {sec}px;
      font-weight: 700;
      color: {text_main};
    }}

    .rail-node {{
      transition: color 0.1s linear;
    }}

    .rail-sep {{
      opacity: 0.36;
    }}

    .bento-main-title {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 800;
      font-size: {ttl}px;
      line-height: 1.12;
      letter-spacing: -0.028em;
      color: {text_main};
      padding: 0.18em 0.06em;
    }}

    .bento-grid {{
      position: relative;
      z-index: 2;
      display: flex;
      flex-direction: column;
      gap: 18px;
    }}

    .bento-step-card {{
      position: relative;
      display: flex;
      flex-direction: column;
      align-items: stretch;
      gap: 4px;
      padding: 20px 28px 22px;
      border-radius: 26px;
      background: {card_bg};
      backdrop-filter: blur(24px);
      -webkit-backdrop-filter: blur(24px);
      border: 1px solid {border_col};
      box-shadow: 0 14px 34px rgba(0, 0, 0, 0.28);
      overflow: hidden;
      will-change: transform, opacity, border-color, box-shadow;
    }}

    .card-specular-top {{
      position: absolute;
      top: 0;
      left: 8%;
      right: 8%;
      height: 1px;
      background: linear-gradient(90deg, transparent, rgba(255,255,255,0.42), transparent);
    }}

    .step-num-ring {{
      width: {round(sec * 1.3)}px;
      height: {round(sec * 1.3)}px;
      border-radius: 26px;
      display: flex;
      align-items: center;
      justify-content: center;
      background: rgba(255, 255, 255, 0.04);
      border: 1.5px solid {border_col};
      flex-shrink: 0;
    }}

    .step-num {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 800;
      font-size: {sec}px;
      letter-spacing: -0.03em;
      color: {muted_num};
    }}

    .step-body-col {{
      flex: 1;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }}

    .step-meta-row {{
      display: flex;
      align-items: center;
      gap: 22px;
    }}

    .step-meta-row .step-status-dot {{
      margin-left: auto;
    }}

    .step-tag-pill {{
      display: inline-flex;
      align-items: center;
      gap: 0.2em;
      padding: 0.02em 0.36em;
      border-radius: 999px;
      font-size: {sec}px;
      font-weight: 700;
      letter-spacing: 0.04em;
      text-transform: uppercase;
      background: {pal["pill_bg"]};
      border: 1px solid {pal["pill_border"]};
      color: {pal["hex"]};
    }}

    .step-icon {{
      width: 0.7em;
      height: 0.7em;
      display: inline-flex;
    }}

    .step-icon svg {{
      width: 0.7em;
      height: 0.7em;
    }}

    .step-status-dot {{
      width: 11px;
      height: 11px;
      border-radius: 50%;
      background: rgba(255,255,255,0.18);
    }}

    .step-title {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 800;
      font-size: {sec}px;
      line-height: 1.16;
      letter-spacing: -0.02em;
      color: {text_main};
      padding: 0.10em 0.04em;
    }}

    .step-desc {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 400;
      font-size: {sec}px;
      line-height: 1.22;
      color: {text_sub};
      padding: 0.06em 0.04em;
    }}

    .bento-bottom-note {{
      position: relative;
      z-index: 3;
      margin-top: 20px;
      text-align: center;
      font-size: {sec}px;
      line-height: 1.28;
      color: {pal["bright"] if not is_light else pal["deep"]};
      padding: 0.32em 0.25em;
      text-shadow: 0 4px 20px {pal["glow_ambient"]};
    }}
    """

    body = f"""
    <div class="bento-perspective-stage">
      <div class="bento-wrapper" id="bentoShell">
        <div class="shell-specular-top"></div>
        <div class="shell-sheen-sweep" id="bentoSheen"></div>
        <div class="ambient-orb-1" id="bentoOrb"></div>
        <div class="bento-header">
          <div class="header-top-rail">
            <div class="bento-kicker">{esc(kicker)}</div>
          </div>
          <div class="bento-main-title">{esc(title)}</div>
        </div>
        <div class="bento-grid">
          {"".join(cards_html_parts)}
        </div>
        {bottom_note_html}
      </div>
    </div>
    """

    js = f"""
    const ACCENT_HEX = {json.dumps(pal["hex"])};
    const ACCENT_GLOW = {json.dumps(pal["glow_outer"])};
    const ACCENT_BG = {json.dumps(pal["pill_bg"])};
    const ACCENT_BORDER = {json.dumps(pal["pill_border"])};
    const BASE_BORDER = {json.dumps(border_col)};
    const MUTED_NUM = {json.dumps(muted_num)};
    const CARD_TRIGGERS_S = {json.dumps(card_triggers_s)};
    const BOTTOM_NOTE_AT_S = {bottom_note_at_s};
    const EXIT_DUR_S = {exit_dur_s};

    window.__setFrame = function(frameIdx, totalFrames, fps) {{
      const safeFps = Math.max(1, Number(fps) || 60);
      const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, 2.6);
      const clipDurSec = totalFrames <= 1 ? 0 : totalFrames / safeFps;

      const shellP = timeProgress(tSec, 0.0, 0.34, velvetC2);
      const shell = document.getElementById("bentoShell");
      if (shell) {{
        shell.style.filter = "none";
        const breathRx = Math.sin(tSec * 1.65) * 1.45 * shellP;
        const breathRy = Math.cos(tSec * 1.35) * 1.85 * shellP;
        const breathDy = -Math.sin(tSec * 2.05) * 5.0 * shellP;
        shell.style.opacity = String(shellP);
        shell.style.transform =
          `perspective(1300px) rotateX(${{breathRx.toFixed(2)}}deg) rotateY(${{breathRy.toFixed(2)}}deg) ` +
          `translate3d(0, ${{((1 - shellP) * 34 + breathDy).toFixed(2)}}px, 0) scale(${{(0.96 + 0.04 * shellP).toFixed(4)}})`;
      }}

      const sheen = document.getElementById("bentoSheen");
      if (sheen) {{
        const cyc = (tSec * 0.42) % 1.0;
        const leftPct = -45 + cyc * 190;
        sheen.style.left = `${{leftPct.toFixed(1)}}%`;
      }}

      const orb = document.getElementById("bentoOrb");
      if (orb) {{
        orb.style.transform = `translate3d(${{(Math.sin(tSec * 1.4) * 28).toFixed(1)}}px, ${{(Math.cos(tSec * 1.1) * 22).toFixed(1)}}px, 0)`;
      }}

      for (let i = 0; i < 3; i++) {{
        const trig = CARD_TRIGGERS_S[i] ?? (0.04 + i * 0.26);
        const p = timeProgress(tSec, trig, 0.38, player3Snap);
        const card = document.getElementById("bentoCard" + i);
        const ring = document.getElementById("stepRing" + i);
        const num = document.getElementById("stepNum" + i);
        const dot = document.getElementById("stepDot" + i);
        const rail = document.getElementById("rail" + i);

        if (card) {{
          const floatCardY = p >= 1 ? Math.sin(tSec * 2.2 + i * 0.9) * 2.2 : 0;
          card.style.opacity = String((0.18 + 0.82 * p).toFixed(4));
          card.style.transform = `translate3d(${{((1 - p) * 28).toFixed(2)}}px, ${{((1 - p) * 16 + floatCardY).toFixed(2)}}px, 0)`;
          if (p > 0.30) {{
            card.style.borderColor = ACCENT_BORDER;
            card.style.boxShadow = `0 18px 42px rgba(0,0,0,0.40), 0 0 ${{(28 * p).toFixed(1)}}px ${{ACCENT_BG}}`;
          }} else {{
            card.style.borderColor = BASE_BORDER;
            card.style.boxShadow = "0 14px 34px rgba(0, 0, 0, 0.28)";
          }}
        }}
        if (ring) {{
          ring.style.background = p > 0.2 ? ACCENT_BG : "rgba(255, 255, 255, 0.04)";
          ring.style.borderColor = p > 0.2 ? ACCENT_HEX : BASE_BORDER;
          ring.style.boxShadow = p > 0.2 ? `0 0 ${{(22 * p).toFixed(1)}}px ${{ACCENT_GLOW}}` : "none";
        }}
        if (num) {{
          num.style.color = p > 0.2 ? ACCENT_HEX : MUTED_NUM;
        }}
        if (dot) {{
          dot.style.background = p > 0.35 ? ACCENT_HEX : "rgba(255,255,255,0.18)";
          dot.style.boxShadow = p > 0.35 ? `0 0 12px ${{ACCENT_HEX}}` : "none";
        }}
        if (rail) {{
          rail.style.color = p > 0.25 ? ACCENT_HEX : "inherit";
        }}
      }}

      const noteEl = document.getElementById("bentoBottomNote");
      if (noteEl) {{
        const pNote = timeProgress(tSec, BOTTOM_NOTE_AT_S, 0.34, velvetC2);
        const stop1 = Math.max(0, pNote * 124 - 24);
        const stop2 = Math.min(100, pNote * 124);
        const mask = `linear-gradient(90deg, rgba(0,0,0,1) ${{stop1.toFixed(1)}}%, rgba(0,0,0,0) ${{stop2.toFixed(1)}}%)`;
        noteEl.style.opacity = String(pNote.toFixed(4));
        noteEl.style.webkitMaskImage = mask;
        noteEl.style.maskImage = mask;
        noteEl.style.transform = `translate3d(0, ${{((1 - pNote) * 14).toFixed(2)}}px, 0)`;
      }}

      if (shell && totalFrames > 1) {{
        applyCleanExit(shell, tSec, clipDurSec, EXIT_DUR_S);
      }}
    }};
    window.__setFrame(1, 1, 60);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js)


# ---------------------------------------------------------------------------
# Template 3: `clinical_before_after_1_to_28` (Video #02 Asymmetric 1:2.8)
# ---------------------------------------------------------------------------

def _build_clinical_before_after_1_to_28(props: dict[str, Any], width: int, height: int) -> str:
    pal = resolve_jewel_palette(props.get("jewel_accent") or props.get("accent") or "ice_cyan")
    kicker = nfc(props.get("kicker", "ĐỐI CHIẾU LÂM SÀNG"))
    title = nfc(props.get("title", "Kết Quả Phục Hình"))
    before_label = nfc(props.get("before_label", "TRƯỚC"))
    after_label = nfc(props.get("after_label", "SAU"))
    process_label = nfc(props.get("process_label", "TÁI TẠO ĐỘ BÓNG"))
    process_metric = nfc(props.get("process_metric", "99.4%"))
    phases = props.get("phases") or ["QUÉT 3D", "CĂN TỶ LỆ", "HOÀN THIỆN"]
    ratio_text = nfc(props.get("ratio_text", "TỶ LỆ 1 : 2.8"))
    # v7.9.0: every text >= 66 px (secondary 70, title 84); labels sit in the card corners, away from the centred subject
    sec = secondary_text_px(props)
    ttl = round(sec * 1.2)

    before_url = image_to_safe_data_url(
        props.get("before_img"), fallback_variant="before", fallback_label="BEFORE / RAW"
    )
    after_url = image_to_safe_data_url(
        props.get("after_img"), fallback_variant="after", fallback_label="AFTER / STUDIO"
    )

    # Exact 1 : 2.8 visual area hierarchy:
    # After Hero Card: 740 x 800 = 592,000 px^2
    # Before Compact Card: 420 x 504 = 211,680 px^2 -> 592,000 / 211,680 = 2.797 (~1 : 2.80!)
    phases_html = "".join(
        f'<span class="proc-phase">{esc(ph)}</span>' for ph in list(phases)[:3]
    )

    css = f"""
    .clinical-stage {{
      position: relative;
      width: {width - 40}px;
      display: flex;
      flex-direction: column;
      gap: 24px;
      padding: 20px;
    }}

    .clinical-header {{
      display: flex;
      flex-direction: column;
      gap: 8px;
      padding-left: 8px;
    }}

    .clinical-kicker {{
      font-size: {sec}px;
      line-height: 1.15;
      font-weight: 700;
      letter-spacing: 0.03em;
      text-transform: uppercase;
      color: {pal["hex"]};
      text-shadow: 0 2px 14px rgba(0,0,0,0.45);
      padding: 0.16em 0.08em;
    }}

    .clinical-title {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 800;
      font-size: {ttl}px;
      line-height: 1.1;
      letter-spacing: -0.03em;
      color: #FAFAFA;
      text-shadow: 0 8px 28px rgba(0,0,0,0.52);
      padding: 0.16em 0.06em;
    }}

    .asymmetric-deck {{
      position: relative;
      width: {width - 80}px;
      height: 856px;
    }}

    /* AFTER / KẾT QUẢ Hero Card (2.8x area dominance) */
    .after-hero-card {{
      position: absolute;
      right: 0;
      bottom: 0;
      width: 740px;
      height: 800px;
      border-radius: 34px;
      overflow: hidden;
      background: #0D131F;
      border: 1.5px solid {pal["pill_border"]};
      box-shadow:
        0 30px 72px rgba(0, 0, 0, 0.65),
        0 0 42px {pal["glow_ambient"]};
      z-index: 2;
      will-change: transform, opacity;
    }}

    .after-hero-card img, .before-raw-card img {{
      width: 100%;
      height: 100%;
      object-fit: cover;
      display: block;
    }}

    .card-vignette {{
      position: absolute;
      inset: 0;
      background: linear-gradient(
        180deg,
        rgba(8, 12, 20, 0.34) 0%,
        rgba(8, 12, 20, 0.0) 30%,
        rgba(8, 12, 20, 0.0) 68%,
        rgba(8, 12, 20, 0.68) 100%
      );
      pointer-events: none;
    }}

    .after-badge {{
      position: absolute;
      top: 22px;
      right: 22px;
      display: inline-flex;
      align-items: center;
      gap: 0.18em;
      padding: 0.04em 0.4em;
      border-radius: 999px;
      background: rgba(12, 16, 24, 0.80);
      backdrop-filter: blur(18px);
      -webkit-backdrop-filter: blur(18px);
      border: 1px solid {pal["hex"]};
      box-shadow: 0 10px 26px rgba(0,0,0,0.45), 0 0 20px {pal["glow_outer"]};
      font-size: {sec}px;
      font-weight: 700;
      letter-spacing: 0.04em;
      color: {pal["bright"]};
    }}

    .after-badge-dot {{
      width: 0.22em;
      height: 0.22em;
      border-radius: 50%;
      background: {pal["hex"]};
      box-shadow: 0 0 12px {pal["hex"]};
    }}

    /* BEFORE / RAW Compact 1.0x Floating Z-Depth Reference Card */
    .before-raw-card {{
      position: absolute;
      left: 0;
      top: 0;
      width: 420px;
      height: 504px;
      border-radius: 28px;
      overflow: hidden;
      background: #18181B;
      border: 2px solid rgba(255, 255, 255, 0.78);
      box-shadow:
        0 26px 58px rgba(0, 0, 0, 0.72),
        0 0 0 1px rgba(0, 0, 0, 0.35);
      z-index: 4;
      will-change: transform, opacity;
    }}

    .before-badge {{
      position: absolute;
      bottom: 18px;
      left: 18px;
      display: inline-flex;
      align-items: center;
      gap: 0.18em;
      padding: 0.04em 0.4em;
      border-radius: 999px;
      background: rgba(15, 17, 22, 0.84);
      backdrop-filter: blur(14px);
      -webkit-backdrop-filter: blur(14px);
      border: 1px solid rgba(255, 255, 255, 0.28);
      font-size: {sec}px;
      font-weight: 700;
      letter-spacing: 0.04em;
      color: #E2E8F0;
    }}

    /* Ratio Telemetry Pill */
    .ratio-stamp {{
      position: absolute;
      right: 22px;
      bottom: 22px;
      z-index: 5;
      padding: 0.06em 0.36em;
      border-radius: 18px;
      background: rgba(18, 20, 26, 0.80);
      backdrop-filter: blur(20px);
      border: 1px solid rgba(255, 255, 255, 0.16);
      font-family: 'Studio Mono', monospace;
      font-size: {sec}px;
      color: rgba(248, 250, 252, 0.85);
      box-shadow: 0 16px 36px rgba(0,0,0,0.48);
    }}

    /* Live Process Bar Dock */
    .live-process-dock {{
      position: relative;
      width: {width - 80}px;
      padding: 22px 32px 26px;
      border-radius: 26px;
      background: rgba(18, 20, 26, 0.82);
      backdrop-filter: blur(24px) saturate(160%);
      -webkit-backdrop-filter: blur(24px) saturate(160%);
      border: 1px solid rgba(255, 255, 255, 0.15);
      box-shadow:
        inset 0 1px 0 rgba(255, 255, 255, 0.36),
        0 24px 56px rgba(0, 0, 0, 0.56);
      display: flex;
      flex-direction: column;
      gap: 14px;
    }}

    .proc-top-row {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 4px 24px;
    }}

    .proc-label {{
      font-size: {sec}px;
      line-height: 1.15;
      font-weight: 700;
      letter-spacing: 0.03em;
      color: #F8FAFC;
      padding: 0.10em 0.04em;
    }}

    .proc-metric {{
      font-family: 'Studio Mono', monospace;
      font-size: {sec}px;
      font-weight: 700;
      color: {pal["hex"]};
    }}

    .proc-track {{
      position: relative;
      width: 100%;
      height: 14px;
      border-radius: 999px;
      background: rgba(255, 255, 255, 0.10);
      overflow: hidden;
    }}

    .proc-fill {{
      height: 100%;
      width: 100%;
      border-radius: 999px;
      background: linear-gradient(90deg, {pal["hex"]} 0%, {pal["bright"]} 100%);
      box-shadow: 0 0 20px {pal["glow_outer"]};
      transform-origin: left center;
    }}

    .proc-phases-row {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 0 28px;
      font-size: {sec}px;
      line-height: 1.2;
      font-weight: 600;
      letter-spacing: 0.02em;
      color: rgba(226, 232, 240, 0.68);
    }}
    """

    body = f"""
    <div class="clinical-stage">
      <div class="clinical-header" id="clinHdr">
        <div class="clinical-kicker">{esc(kicker)}</div>
        <div class="clinical-title">{esc(title)}</div>
      </div>

      <div class="asymmetric-deck">
        <div class="after-hero-card" id="afterCard">
          <img src="{after_url}" alt="After Result" />
          <div class="card-vignette"></div>
          <div class="after-badge">
            <span class="after-badge-dot"></span>
            <span>{esc(after_label)}</span>
          </div>
        </div>

        <div class="before-raw-card" id="beforeCard">
          <img src="{before_url}" alt="Before Raw" />
          <div class="card-vignette"></div>
          <div class="before-badge">{esc(before_label)}</div>
        </div>

        <div class="ratio-stamp" id="ratioStamp">{esc(ratio_text)}</div>
      </div>

      <div class="live-process-dock" id="procDock">
        <div class="proc-top-row">
          <span class="proc-label">{esc(process_label)}</span>
          <span class="proc-metric" id="procPct">{esc(process_metric)}</span>
        </div>
        <div class="proc-track">
          <div class="proc-fill" id="procFill"></div>
        </div>
        <div class="proc-phases-row">{phases_html}</div>
      </div>
    </div>
    """

    js = f"""
    const FINAL_METRIC = {json.dumps(process_metric)};
    window.__setFrame = function(frameIdx, totalFrames, fps) {{
      const norm = totalFrames <= 1 ? 1 : frameIdx / (totalFrames - 1);
      const pBefore = segProgress(norm, 0.00, 0.36);
      const pAfter  = segProgress(norm, 0.14, 0.58);
      const pDock   = segProgress(norm, 0.28, 0.72);
      const pBar    = segProgress(norm, 0.22, 0.92);

      const bCard = document.getElementById("beforeCard");
      if (bCard) {{
        bCard.style.opacity = String(pBefore);
        bCard.style.transform = `translate3d(${{(1 - pBefore) * -32}}px, ${{(1 - pBefore) * 20}}px, 0) scale(${{0.94 + 0.06 * pBefore}})`;
      }}
      const aCard = document.getElementById("afterCard");
      if (aCard) {{
        aCard.style.opacity = String(pAfter);
        aCard.style.transform = `translate3d(${{(1 - pAfter) * 34}}px, ${{(1 - pAfter) * 26}}px, 0) scale(${{0.94 + 0.06 * pAfter}})`;
      }}
      const dock = document.getElementById("procDock");
      if (dock) {{
        dock.style.opacity = String(pDock);
        dock.style.transform = `translate3d(0, ${{(1 - pDock) * 24}}px, 0)`;
      }}
      const fill = document.getElementById("procFill");
      if (fill) {{
        fill.style.transform = `scaleX(${{Math.max(0.04, pBar)}})`;
      }}
      const pct = document.getElementById("procPct");
      if (pct) {{
        pct.textContent = norm >= 0.94 ? FINAL_METRIC : `${{Math.round(pBar * 99.4)}}%`;
      }}
    }};
    window.__setFrame(1, 1, 30);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js)


# ---------------------------------------------------------------------------
# Template 4: `course_3d_matte_asset_box` (Video #06 3D Matte-Black Vault Box)
# ---------------------------------------------------------------------------

def _build_course_3d_matte_asset_box(props: dict[str, Any], width: int, height: int) -> str:
    pal = resolve_jewel_palette(props.get("jewel_accent") or props.get("accent") or "gold")
    vault_title = nfc(props.get("vault_title", "BỘ TÀI NGUYÊN STUDIO"))
    vault_sub = nfc(props.get("vault_sub", "35+ PRESET • MỞ KHÓA NGAY"))
    show_gobo = bool(props.get("gobo_shadow", True))

    cards = props.get("cards") or [
        {
            "tag": "MODULE 01",
            "title": "Masterclass Nhịp Dựng",
            "meta": "18 VIDEO 4K",
            "accent": "#7DD3FC",
        },
        {
            "tag": "FONT PACK",
            "title": "Chữ Việt Hóa",
            "meta": "42 FONT • CHUẨN DẤU",
            "accent": "#F5C451",
        },
        {
            "tag": "EBOOK PRO",
            "title": "Sổ Tay Ánh Sáng",
            "meta": "PDF 128 TRANG",
            "accent": "#34D399",
        },
    ]
    cards = list(cards)[:3]
    while len(cards) < 3:
        cards.append({"tag": "ASSET", "title": "Tài Nguyên Studio", "meta": "PRO PACK", "accent": pal["hex"]})

    card_icons = [
        """<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="2" y="4" width="20" height="16" rx="4"/><polygon points="10 9 15 12 10 15 10 9" fill="currentColor"/></svg>""",
        """<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M4 7V4h16v3M9 20h6M12 4v16"/></svg>""",
        """<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>""",
    ]

    fan_cards_html = []
    for idx, item in enumerate(cards):
        c_acc = nfc(item.get("accent") or pal["hex"])
        fan_cards_html.append(f"""
        <div class="asset-fan-card card-slot-{idx}" id="assetCard{idx}">
          <div class="asset-card-rim"></div>
          <div class="asset-card-top">
            <span class="asset-icon" style="color:{c_acc}; border-color:{c_acc}44; background:{c_acc}1C;">
              {card_icons[idx % 3]}
            </span>
            <span class="asset-tag" style="color:{c_acc};">{esc(item.get("tag", ""))}</span>
          </div>
          <div class="asset-title">{esc(item.get("title", ""))}</div>
          <div class="asset-meta">{esc(item.get("meta", ""))}</div>
        </div>
        """)

    gobo_html = ""
    if show_gobo:
        gobo_html = """
        <svg class="gobo-shadow-svg" viewBox="0 0 900 900" aria-hidden="true">
          <defs>
            <filter id="goboBlur" x="-30%" y="-30%" width="160%" height="160%">
              <feGaussianBlur stdDeviation="24" />
            </filter>
          </defs>
          <g filter="url(#goboBlur)" fill="rgba(0, 0, 0, 0.34)">
            <ellipse cx="450" cy="690" rx="340" ry="72" />
            <path d="M180 280 C310 240, 420 330, 520 260 C430 370, 290 380, 180 280 Z" opacity="0.45"/>
            <path d="M510 220 C640 190, 740 290, 790 240 C700 340, 580 330, 510 220 Z" opacity="0.38"/>
          </g>
        </svg>
        """

    # v7.9.0: every text >= 66 px on the canvas (70 px secondary). The three asset cards no longer fan behind each other (their text
    # overlapped); they stack in one column and rise out of the vault, alternating a 2 deg tilt.
    sec = secondary_text_px(props)
    vault_badge = nfc(props.get("vault_badge", "STUDIO VAULT"))
    css = f"""
    .vault-scene {{
      position: relative;
      width: {width - 40}px;
      display: flex;
      align-items: center;
      justify-content: center;
      perspective: 1100px;
      padding: 40px 0 30px;
    }}

    .gobo-shadow-svg {{
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
      pointer-events: none;
      z-index: 0;
    }}

    .gobo-shadow-svg g {{
      fill: rgba(0, 0, 0, 0.34);
    }}

    .vault-assembly {{
      position: relative;
      width: {width - 80}px;
      display: flex;
      flex-direction: column;
      align-items: center;
      z-index: 2;
    }}

    .asset-stack {{
      position: relative;
      width: 100%;
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 20px;
      padding-bottom: 44px;
      z-index: 3;
    }}

    .asset-fan-card {{
      position: relative;
      width: {width - 200}px;
      padding: 22px 34px 26px;
      border-radius: 30px;
      background: linear-gradient(160deg, rgba(32, 36, 48, 0.98) 0%, rgba(16, 18, 26, 0.98) 100%);
      border: 1.5px solid rgba(255, 255, 255, 0.22);
      box-shadow: 0 24px 54px rgba(0, 0, 0, 0.62), inset 0 1px 0 rgba(255, 255, 255, 0.22);
      display: flex;
      flex-direction: column;
      gap: 6px;
      will-change: transform, opacity;
    }}

    .asset-card-top {{
      display: flex;
      align-items: center;
      gap: 22px;
    }}

    .asset-icon {{
      width: {round(sec * 1.1)}px;
      height: {round(sec * 1.1)}px;
      flex-shrink: 0;
      border-radius: 20px;
      border: 1px solid;
      display: flex;
      align-items: center;
      justify-content: center;
    }}

    .asset-icon svg {{
      width: {round(sec * 0.56)}px;
      height: {round(sec * 0.56)}px;
    }}

    .asset-tag {{
      font-family: 'Studio Mono', monospace;
      font-size: {sec}px;
      font-weight: 700;
      letter-spacing: 0.02em;
    }}

    .asset-title {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 800;
      font-size: {sec}px;
      line-height: 1.14;
      letter-spacing: -0.02em;
      color: #FAFAFA;
      padding: 0.06em 0.02em;
    }}

    .asset-meta {{
      font-size: {sec}px;
      line-height: 1.16;
      font-weight: 600;
      letter-spacing: 0.02em;
      color: rgba(226, 232, 240, 0.72);
    }}

    .matte-box-lid {{
      position: absolute;
      left: 50%;
      bottom: calc(100% - 26px);
      width: 62%;
      height: 70px;
      margin-left: -31%;
      border-radius: 26px 26px 8px 8px;
      background: linear-gradient(180deg, #2B303E 0%, #171A22 100%);
      border: 1px solid rgba(255, 255, 255, 0.18);
      box-shadow: inset 0 1px 0 rgba(255,255,255,0.32);
      transform-origin: bottom center;
      z-index: -1;
    }}

    .matte-box-front {{
      position: relative;
      width: 100%;
      margin-top: -24px;
      border-radius: 26px 26px 38px 38px;
      background: linear-gradient(175deg, #272C38 0%, #141720 46%, #0B0D12 100%);
      border: 1.5px solid rgba(255, 255, 255, 0.20);
      box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.30), 0 30px 70px rgba(0, 0, 0, 0.70);
      z-index: 8;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      gap: 12px;
      padding: 30px 36px 34px;
      text-align: center;
    }}

    .clasp-jewel-pill {{
      display: inline-flex;
      align-items: center;
      padding: 0.04em 0.4em;
      border-radius: 999px;
      background: {pal["pill_bg"]};
      border: 1px solid {pal["pill_border"]};
      color: {pal["hex"]};
      font-family: 'Studio Mono', monospace;
      font-size: {sec}px;
      font-weight: 700;
      letter-spacing: 0.02em;
      box-shadow: 0 0 22px {pal["glow_ambient"]};
    }}

    .vault-front-title {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 800;
      font-size: {round(sec * 1.2)}px;
      line-height: 1.1;
      letter-spacing: -0.02em;
      color: #FAFAFA;
      padding: 0.08em 0.04em;
    }}

    .vault-front-sub {{
      font-size: {sec}px;
      line-height: 1.16;
      font-weight: 600;
      letter-spacing: 0.02em;
      color: rgba(226, 232, 240, 0.72);
    }}
    """

    body = f"""
    <div class="vault-scene">
      {gobo_html}
      <div class="vault-assembly" id="vaultAssembly">
        <div class="asset-stack">
          {"".join(fan_cards_html)}
        </div>
        <div class="matte-box-front">
          <div class="matte-box-lid" id="boxLid"></div>
          <div class="clasp-jewel-pill">{esc(vault_badge)}</div>
          <div class="vault-front-title">{esc(vault_title)}</div>
          <div class="vault-front-sub">{esc(vault_sub)}</div>
        </div>
      </div>
    </div>
    """

    js = r"""
    window.__setFrame = function(frameIdx, totalFrames, fps) {
      const norm = totalFrames <= 1 ? 1 : frameIdx / (totalFrames - 1);
      const pBox = segProgress(norm, 0.00, 0.34);
      const pLid = segProgress(norm, 0.08, 0.45);
      const pCard = [segProgress(norm, 0.34, 0.88), segProgress(norm, 0.26, 0.78), segProgress(norm, 0.18, 0.68)];
      const tilt = [-2, 2, -2];
      const asm = document.getElementById("vaultAssembly");
      if (asm) {
        asm.style.opacity = String(pBox);
        asm.style.transform = `perspective(1100px) rotateX(${3 - 3 * pBox}deg) scale(${0.92 + 0.08 * pBox})`;
      }
      const lid = document.getElementById("boxLid");
      if (lid) {
        lid.style.transform = `perspective(900px) rotateX(${-12 - 22 * pLid}deg)`;
      }
      for (let i = 0; i < 3; i++) {
        const c = document.getElementById("assetCard" + i);
        if (!c) continue;
        const p = pCard[i];
        // rises out of the vault: starts (3 - i) card slots lower, behind the front lip
        c.style.transform = `translate3d(0, ${((1 - p) * (3 - i) * 240).toFixed(1)}px, 0) rotateZ(${(tilt[i] * p).toFixed(2)}deg)`;
        c.style.opacity = String((0.15 + 0.85 * p).toFixed(4));
      }
    };
    window.__setFrame(1, 1, 30);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js)


# ---------------------------------------------------------------------------
# Template 5: `tactile_review_glass_scorecard` (Review Đa Ngành 9.4/10)
# ---------------------------------------------------------------------------

def _build_tactile_review_glass_scorecard(props: dict[str, Any], width: int, height: int) -> str:
    pal = resolve_jewel_palette(props.get("jewel_accent") or props.get("accent") or "gold")
    category = nfc(props.get("category", "ĐÁNH GIÁ ĐỘC LẬP"))
    product_name = nfc(props.get("product_name", "Bộ Đèn Studio"))
    score = float(props.get("score", 9.4))
    score_max = nfc(props.get("score_max", "/10"))
    verdict = nfc(props.get("verdict", "ĐÁNG XUỐNG TIỀN"))
    verdict_label = nfc(props.get("verdict_label", "KẾT LUẬN"))
    pros_label = nfc(props.get("pros_label", "Điểm cộng"))
    cons_label = nfc(props.get("cons_label", "Điểm trừ"))
    pros = props.get("pros") or ["Hoàn màu CRI 98+", "Tản sáng mịn", "Lắp đặt 45 giây"]
    cons = props.get("cons") or ["Quạt hơi ồn", "Túi đựng hơi khít"]
    # v7.9.0: every text >= 66 px (secondary 70, product name 84): one column, pros above cons, score badge beside the meter
    sec = secondary_text_px(props)
    ttl = round(sec * 1.2)

    pros_html = "".join(
        f"""<li class="review-item pro-item">
              <span class="item-icon pro-icon">
                <svg viewBox="0 0 20 20" fill="none" stroke="#4ADE80" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><polyline points="4 10.5 8.2 14.5 16 6"/></svg>
              </span>
              <span>{esc(item.strip())}</span>
            </li>"""
        for item in pros
    )
    cons_html = "".join(
        f"""<li class="review-item con-item">
              <span class="item-icon con-icon">
                <svg viewBox="0 0 20 20" fill="none" stroke="#FF4D5E" stroke-width="2.6" stroke-linecap="round"><line x1="5" y1="10" x2="15" y2="10"/></svg>
              </span>
              <span>{esc(item.strip())}</span>
            </li>"""
        for item in cons
    )

    score_ratio = max(0.05, min(1.0, score / 10.0))

    css = f"""
    .scorecard-shell {{
      position: relative;
      width: {width - 56}px;
      padding: 38px 40px 40px;
      border-radius: 38px;
      background: rgba(18, 20, 26, 0.80);
      backdrop-filter: blur(26px) saturate(165%);
      -webkit-backdrop-filter: blur(26px) saturate(165%);
      border: 1px solid rgba(255, 255, 255, 0.15);
      box-shadow:
        inset 0 1px 0 rgba(255, 255, 255, 0.44),
        0 28px 68px rgba(0, 0, 0, 0.60);
      display: flex;
      flex-direction: column;
      gap: 22px;
      overflow: hidden;
    }}

    .score-orb {{
      position: absolute;
      top: -80px;
      right: -60px;
      width: 320px;
      height: 320px;
      border-radius: 50%;
      background: radial-gradient(circle, {pal["glow_outer"]} 0%, transparent 70%);
      filter: blur(24px);
      pointer-events: none;
    }}

    .score-top-row {{
      position: relative;
      z-index: 2;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 22px;
    }}

    .score-title-block {{
      flex: 1;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }}

    .score-cat {{
      font-size: {sec}px;
      font-weight: 700;
      letter-spacing: 0.03em;
      text-transform: uppercase;
      color: {pal["hex"]};
      line-height: 1.15;
    }}

    .score-prod-name {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 800;
      font-size: {ttl}px;
      line-height: 1.1;
      letter-spacing: -0.025em;
      color: #FAFAFA;
      padding: 0.12em 0.04em;
    }}

    .hero-score-badge {{
      padding: 14px 26px;
      border-radius: 28px;
      background: rgba(255, 255, 255, 0.05);
      border: 1.5px solid {pal["pill_border"]};
      box-shadow: 0 0 34px {pal["glow_ambient"]};
      display: flex;
      align-items: baseline;
      justify-content: center;
      gap: 4px;
      flex-shrink: 0;
    }}

    .hero-score-num {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 900;
      font-size: {round(sec * 1.6)}px;
      line-height: 1;
      letter-spacing: -0.04em;
      color: {pal["hex"]};
      text-shadow: 0 0 24px {pal["glow_outer"]};
    }}

    .hero-score-max {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 600;
      font-size: {sec}px;
      color: rgba(226, 232, 240, 0.62);
    }}

    .meter-block {{
      position: relative;
      z-index: 2;
      display: flex;
      gap: 26px;
      align-items: center;
    }}

    .meter-track {{
      width: 100%;
      height: 14px;
      border-radius: 999px;
      background: rgba(255, 255, 255, 0.09);
      overflow: hidden;
      flex: 1;
    }}

    .meter-fill {{
      height: 100%;
      width: {score_ratio * 100:.1f}%;
      border-radius: 999px;
      background: linear-gradient(90deg, #4ADE80 0%, {pal["hex"]} 100%);
      box-shadow: 0 0 20px {pal["glow_outer"]};
      transform-origin: left center;
    }}

    .pros-cons-grid {{
      position: relative;
      z-index: 2;
      display: grid;
      grid-template-columns: 1fr;
      gap: 18px;
    }}

    .pc-col {{
      padding: 18px 30px 24px;
      border-radius: 26px;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }}

    .pros-col {{
      background: rgba(74, 222, 128, 0.07);
      border: 1px solid rgba(74, 222, 128, 0.28);
    }}

    .cons-col {{
      background: rgba(255, 77, 94, 0.07);
      border: 1px solid rgba(255, 77, 94, 0.28);
    }}

    .pc-header {{
      display: flex;
      align-items: center;
      gap: 0.2em;
      font-size: {sec}px;
      font-weight: 800;
      letter-spacing: 0.02em;
      text-transform: uppercase;
    }}

    .pros-header {{ color: #4ADE80; }}
    .cons-header {{ color: #FF4D5E; }}

    .pc-dot {{
      width: 0.22em;
      height: 0.22em;
      border-radius: 50%;
    }}

    .review-list {{
      list-style: none;
      display: flex;
      flex-direction: column;
      gap: 6px;
    }}

    .review-item {{
      display: flex;
      align-items: flex-start;
      gap: 0.3em;
      font-size: {sec}px;
      line-height: 1.2;
      color: #F1F5F9;
      padding: 0.06em 0.02em;
    }}

    .item-icon {{
      width: 0.7em;
      height: 0.7em;
      border-radius: 0.16em;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
      margin-top: 0.26em;
    }}

    .pro-icon {{ background: rgba(74, 222, 128, 0.16); }}
    .con-icon {{ background: rgba(255, 77, 94, 0.16); }}
    .item-icon svg {{ width: 0.48em; height: 0.48em; }}

    .verdict-ribbon {{
      position: relative;
      z-index: 2;
      padding: 12px 28px 14px;
      border-radius: 20px;
      background: rgba(255, 255, 255, 0.05);
      border: 1px solid rgba(255, 255, 255, 0.12);
      display: flex;
      align-items: center;
      justify-content: space-between;
      font-size: {sec}px;
      font-weight: 700;
      letter-spacing: 0.02em;
      color: {pal["bright"]};
      flex-wrap: wrap;
      gap: 0 24px;
      line-height: 1.18;
    }}
    """

    body = f"""
    <div class="scorecard-shell" id="scoreShell">
      <div class="score-orb"></div>
      <div class="score-top-row">
        <div class="score-title-block">
          <div class="score-cat">{esc(category)}</div>
          <div class="score-prod-name">{esc(product_name)}</div>
        </div>
      </div>

      <div class="meter-block">
        <div class="hero-score-badge">
          <span class="hero-score-num" id="scoreNum">{score:.1f}</span>
          <span class="hero-score-max">{esc(score_max)}</span>
        </div>
        <div class="meter-track">
          <div class="meter-fill" id="meterFill"></div>
        </div>
      </div>

      <div class="pros-cons-grid">
        <div class="pc-col pros-col" id="prosCol">
          <div class="pc-header pros-header">
            <span class="pc-dot" style="background:#4ADE80; box-shadow:0 0 10px #4ADE80;"></span>
            <span>{esc(pros_label)}</span>
          </div>
          <ul class="review-list">{pros_html}</ul>
        </div>

        <div class="pc-col cons-col" id="consCol">
          <div class="pc-header cons-header">
            <span class="pc-dot" style="background:#FF4D5E; box-shadow:0 0 10px #FF4D5E;"></span>
            <span>{esc(cons_label)}</span>
          </div>
          <ul class="review-list">{cons_html}</ul>
        </div>
      </div>

      <div class="verdict-ribbon">
        <span>{esc(verdict_label)}</span>
        <span>{esc(verdict)}</span>
      </div>
    </div>
    """

    js = f"""
    const TARGET_SCORE = {score:.2f};
    window.__setFrame = function(frameIdx, totalFrames, fps) {{
      const norm = totalFrames <= 1 ? 1 : frameIdx / (totalFrames - 1);
      const pShell = segProgress(norm, 0.00, 0.34);
      const pScore = segProgress(norm, 0.10, 0.72);
      const pPros  = segProgress(norm, 0.22, 0.68);
      const pCons  = segProgress(norm, 0.34, 0.82);

      const shell = document.getElementById("scoreShell");
      if (shell) {{
        shell.style.opacity = String(pShell);
        shell.style.transform = `translate3d(0, ${{(1 - pShell) * 32}}px, 0) scale(${{0.95 + 0.05 * pShell}})`;
      }}
      const numEl = document.getElementById("scoreNum");
      if (numEl) {{
        numEl.textContent = (TARGET_SCORE * pScore).toFixed(1);
      }}
      const fillEl = document.getElementById("meterFill");
      if (fillEl) {{
        fillEl.style.transform = `scaleX(${{Math.max(0.03, pScore)}})`;
      }}
      const prosEl = document.getElementById("prosCol");
      if (prosEl) {{
        prosEl.style.opacity = String(pPros);
        prosEl.style.transform = `translate3d(${{(1 - pPros) * -20}}px, 0, 0)`;
      }}
      const consEl = document.getElementById("consCol");
      if (consEl) {{
        consEl.style.opacity = String(pCons);
        consEl.style.transform = `translate3d(${{(1 - pCons) * 20}}px, 0, 0)`;
      }}
    }};
    window.__setFrame(1, 1, 30);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js)


# ---------------------------------------------------------------------------
# Template 6: `isometric_3d_prompt_browser` (Video #12/#16/#18 3D Prompt Studio)
# ---------------------------------------------------------------------------

def _build_isometric_3d_prompt_browser(props: dict[str, Any], width: int, height: int) -> str:
    pal = resolve_jewel_palette(props.get("jewel_accent") or props.get("accent") or "emerald")
    window_title = nfc(props.get("window_title", "prompt.studio"))
    prompt_kicker = nfc(props.get("prompt_kicker", "CÂU LỆNH KHÓA ÁNH SÁNG"))
    status_done = nfc(props.get("status_done", "LOCKED"))
    status_typing = nfc(props.get("status_typing", "TYPING…"))
    # v7.9.0: every text >= 66 px on the canvas. The window turns at most ~6 deg in perspective (was 14 deg) so its near and far
    # sides stay inside the 66-74 px band around 70 px
    sec = secondary_text_px(props)
    prompt_text = nfc(
        props.get(
            "prompt_text",
            "Chân dung điện ảnh, ánh sáng Rembrandt 45 độ, ống kính 85mm f/1.4 --ar 9:16",
        )
    )
    locks = list(
        props.get("locks")
        or [
            "9:16",
            "85MM",
            "REMBRANDT",
            "KHÓA SEED",
        ]
    )[:4]
    type_start_s = float(props.get("type_start_s", 0.08))
    type_end_s_raw = props.get("type_end_s")
    type_end_s_js = "null" if type_end_s_raw is None else str(float(type_end_s_raw))
    raw_triggers = props.get("card_triggers_s")
    triggers_js = json.dumps([float(x) for x in raw_triggers]) if raw_triggers else "null"
    bottom_note = nfc(props.get("bottom_note", ""))
    bottom_note_at_s = float(props.get("bottom_note_at_s", 1.30))
    exit_dur_s = float(props.get("exit_dur_s", 0.14))

    lock_badges_html = "".join(
        f"""<div class="lock-pill" id="lockPill{idx}">
              <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><rect x="4" y="9" width="12" height="9" rx="2.5"/><path d="M6.5 9V6a3.5 3.5 0 0 1 7 0v3"/></svg>
              <span>{esc(lk)}</span>
            </div>"""
        for idx, lk in enumerate(locks)
    )

    bottom_note_html = ""
    if bottom_note:
        bottom_note_html = f"""
        <div class="iso-bottom-note" id="isoBottomNote">{render_swash_hybrid_html_py(bottom_note)}</div>
        """

    css = f"""
    .iso-scene {{
      position: relative;
      width: {width - 40}px;
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 28px;
      padding: 30px 20px;
      will-change: transform, opacity;
    }}

    .iso-browser-window {{
      position: relative;
      width: {width - 200}px;
      border-radius: 30px;
      padding: 1.5px;
      background: linear-gradient(
        135deg,
        {pal["hex"]}CC 0%,
        #F5C45199 42%,
        rgba(255, 255, 255, 0.14) 100%
      );
      transform: perspective(1150px) rotateY(-4deg) rotateX(3deg);
      transform-style: preserve-3d;
      box-shadow:
        -28px 36px 74px rgba(0, 0, 0, 0.66),
        0 0 46px {pal["glow_ambient"]};
      will-change: transform, opacity;
    }}

    .iso-browser-inner {{
      position: relative;
      border-radius: 28.5px;
      background: rgba(14, 17, 24, 0.92);
      backdrop-filter: blur(26px);
      -webkit-backdrop-filter: blur(26px);
      overflow: hidden;
    }}

    .iso-sheen-sweep {{
      position: absolute;
      top: -35%;
      bottom: -35%;
      width: 36%;
      background: linear-gradient(
        108deg,
        rgba(255, 255, 255, 0.0) 0%,
        rgba(255, 255, 255, 0.08) 48%,
        rgba(255, 255, 255, 0.16) 52%,
        rgba(255, 255, 255, 0.0) 100%
      );
      transform: skewX(-18deg);
      pointer-events: none;
      z-index: 5;
    }}

    .browser-chrome-bar {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 18px 26px;
      background: rgba(255, 255, 255, 0.04);
      border-bottom: 1px solid rgba(255, 255, 255, 0.10);
      flex-wrap: wrap;
      gap: 12px 18px;
    }}

    .traffic-dots {{
      display: flex;
      align-items: center;
      gap: 10px;
    }}

    .tdot {{
      width: 18px;
      height: 18px;
      border-radius: 50%;
    }}

    .address-pill {{
      padding: 0.02em 0.36em;
      border-radius: 999px;
      background: rgba(255, 255, 255, 0.06);
      border: 1px solid rgba(255, 255, 255, 0.12);
      font-family: 'Studio Mono', monospace;
      font-size: {sec}px;
      color: rgba(226, 232, 240, 0.85);
    }}

    .status-ready-pill {{
      padding: 0.02em 0.36em;
      border-radius: 999px;
      background: {pal["pill_bg"]};
      border: 1px solid {pal["pill_border"]};
      font-family: 'Studio Mono', monospace;
      font-size: {sec}px;
      font-weight: 700;
      color: {pal["hex"]};
    }}

    .prompt-editor-body {{
      padding: 26px 36px 34px;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }}

    .prompt-kicker-line {{
      font-size: {sec}px;
      font-weight: 700;
      letter-spacing: 0.03em;
      text-transform: uppercase;
      color: #F5C451;
      line-height: 1.15;
    }}

    .prompt-text-box {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 500;
      font-size: {sec}px;
      line-height: 1.28;
      color: #F8FAFC;
      padding: 0.12em 0.06em;
    }}

    .typing-caret {{
      display: inline-block;
      width: 6px;
      height: 1.05em;
      vertical-align: text-bottom;
      margin-left: 4px;
      border-radius: 2px;
      background: {pal["hex"]};
      box-shadow: 0 0 14px {pal["hex"]};
    }}

    .lock-badges-row {{
      display: flex;
      flex-wrap: wrap;
      justify-content: center;
      gap: 16px 18px;
      max-width: {width - 140}px;
      transform: perspective(1150px) rotateY(-4deg) rotateX(2deg);
    }}

    .lock-pill {{
      display: inline-flex;
      align-items: center;
      gap: 0.2em;
      padding: 0.04em 0.4em;
      border-radius: 999px;
      background: rgba(18, 20, 26, 0.82);
      backdrop-filter: blur(20px);
      -webkit-backdrop-filter: blur(20px);
      border: 1px solid rgba(255, 255, 255, 0.16);
      box-shadow:
        inset 0 1px 0 rgba(255, 255, 255, 0.24),
        0 18px 40px rgba(0, 0, 0, 0.50);
      color: rgba(226, 232, 240, 0.72);
      font-size: {sec}px;
      font-weight: 700;
      letter-spacing: 0.03em;
      will-change: transform, opacity, border-color, box-shadow;
    }}

    .lock-pill svg {{
      width: 0.62em;
      height: 0.62em;
      color: {pal["hex"]};
    }}

    .iso-bottom-note {{
      font-size: {sec}px;
      color: {pal["bright"]};
      padding: 0.32em 0.25em;
      text-align: center;
      text-shadow: 0 4px 22px {pal["glow_outer"]};
    }}
    """

    body = f"""
    <div class="iso-scene" id="isoScene">
      <div class="iso-browser-window" id="isoWin">
        <div class="iso-browser-inner">
          <div class="iso-sheen-sweep" id="isoSheen"></div>
          <div class="browser-chrome-bar">
            <div class="traffic-dots">
              <span class="tdot" style="background:#FF5F56;"></span>
              <span class="tdot" style="background:#FFBD2E;"></span>
              <span class="tdot" style="background:#27C93F;"></span>
            </div>
            <div class="address-pill">{esc(window_title)}</div>
            <div class="status-ready-pill" id="isoStatusPill">{esc(status_done)}</div>
          </div>

          <div class="prompt-editor-body">
            <div class="prompt-kicker-line">{esc(prompt_kicker)}</div>
            <div class="prompt-text-box">
              <span id="typedPrompt">{esc(prompt_text)}</span><span class="typing-caret" id="promptCaret"></span>
            </div>
          </div>
        </div>
      </div>

      <div class="lock-badges-row" id="isoLocksRow">
        {lock_badges_html}
      </div>
      {bottom_note_html}
    </div>
    """

    js = f"""
    const FULL_PROMPT = {json.dumps(prompt_text)};
    const GRAPHEMES = splitGraphemesVi(FULL_PROMPT);
    const LOCK_COUNT = {len(locks)};
    const STATUS_DONE = {json.dumps(status_done, ensure_ascii=False)};
    const STATUS_TYPING = {json.dumps(status_typing, ensure_ascii=False)};
    const TYPE_START_S = {type_start_s};
    const EXPLICIT_TYPE_END_S = {type_end_s_js};
    const EXPLICIT_TRIGGERS_S = {triggers_js};
    const ACCENT_BORDER = {json.dumps(pal["pill_border"])};
    const ACCENT_BRIGHT = {json.dumps(pal["bright"])};
    const ACCENT_AMBIENT = {json.dumps(pal["glow_ambient"])};
    const ACCENT_OUTER = {json.dumps(pal["glow_outer"])};
    const BOTTOM_NOTE_AT_S = {bottom_note_at_s};
    const EXIT_DUR_S = {exit_dur_s};

    window.__setFrame = function(frameIdx, totalFrames, fps) {{
      const safeFps = Math.max(1, Number(fps) || 60);
      const clipDurSec = totalFrames <= 1 ? 2.6 : totalFrames / safeFps;
      const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, Math.max(2.6, (EXPLICIT_TYPE_END_S || 1.8) + 0.5));
      const typeEndSec = EXPLICIT_TYPE_END_S != null
        ? EXPLICIT_TYPE_END_S
        : Math.max(TYPE_START_S + 0.55, clipDurSec * 0.80);

      const scene = document.getElementById("isoScene");
      if (scene) {{
        scene.style.opacity = "1";
        scene.style.transform = "";
        scene.style.filter = "none";
      }}

      const pWin = timeProgress(tSec, 0.0, 0.34, player3Snap);
      const win = document.getElementById("isoWin");
      if (win) {{
        const breathRy = Math.sin(tSec * 1.45) * 1.7 * pWin;
        const breathRx = Math.cos(tSec * 1.2) * 1.3 * pWin;
        const breathDy = -Math.sin(tSec * 2.0) * 5.0 * pWin;
        const ry = -8 + 4 * pWin + breathRy;
        const rx = 6 - 3 * pWin + breathRx;
        win.style.opacity = String(pWin);
        win.style.transform =
          `perspective(1150px) rotateY(${{ry.toFixed(2)}}deg) rotateX(${{rx.toFixed(2)}}deg) ` +
          `translate3d(0, ${{((1 - pWin) * 28 + breathDy).toFixed(2)}}px, 0)`;
      }}

      const sheen = document.getElementById("isoSheen");
      if (sheen) {{
        const cyc = (tSec * 0.38) % 1.0;
        sheen.style.left = `${{(-42 + cyc * 186).toFixed(1)}}%`;
      }}

      const pType = totalFrames <= 1
        ? 1
        : Math.max(0, Math.min(1, (tSec - TYPE_START_S) / Math.max(0.12, typeEndSec - TYPE_START_S)));
      const typed = document.getElementById("typedPrompt");
      if (typed) {{
        const count = pType >= 0.995
          ? GRAPHEMES.length
          : Math.max(1, Math.round(GRAPHEMES.length * pType));
        typed.textContent = GRAPHEMES.slice(0, count).join("");
      }}

      const caret = document.getElementById("promptCaret");
      if (caret) {{
        const isTyping = pType > 0 && pType < 0.995 && totalFrames > 1;
        const blink = isTyping ? 1.0 : (0.22 + 0.78 * (0.5 + 0.5 * Math.sin(tSec * Math.PI * 4.4)));
        caret.style.opacity = String(blink.toFixed(3));
      }}

      const statusEl = document.getElementById("isoStatusPill");
      if (statusEl) {{
        statusEl.textContent = (totalFrames > 1 && pType < 0.98) ? STATUS_TYPING : STATUS_DONE;
      }}

      const lockSpan = Math.max(0.4, typeEndSec - TYPE_START_S);
      for (let i = 0; i < LOCK_COUNT; i++) {{
        const pill = document.getElementById("lockPill" + i);
        if (!pill) continue;
        const trig = EXPLICIT_TRIGGERS_S && EXPLICIT_TRIGGERS_S[i] != null
          ? EXPLICIT_TRIGGERS_S[i]
          : TYPE_START_S + 0.14 + (i / Math.max(1, LOCK_COUNT)) * (lockSpan * 0.78);
        const pp = timeProgress(tSec, trig, 0.32, player3Snap);
        const lit = timeProgress(tSec, trig + 0.08, 0.28, velvetC2);
        const floatY = pp >= 1 ? Math.sin(tSec * 2.3 + i * 0.85) * 2.5 : 0;
        pill.style.opacity = String((0.15 + 0.85 * pp).toFixed(4));
        pill.style.transform = `translate3d(0, ${{((1 - pp) * 22 + floatY).toFixed(2)}}px, 0) scale(${{(0.94 + 0.06 * pp).toFixed(4)}})`;
        if (lit > 0.15) {{
          pill.style.borderColor = ACCENT_BORDER;
          pill.style.color = ACCENT_BRIGHT;
          pill.style.boxShadow = `inset 0 1px 0 rgba(255,255,255,0.36), 0 18px 40px rgba(0,0,0,0.50), 0 0 ${{(26 * lit).toFixed(1)}}px ${{ACCENT_OUTER}}`;
        }} else {{
          pill.style.borderColor = "rgba(255, 255, 255, 0.16)";
          pill.style.color = "rgba(226, 232, 240, 0.65)";
          pill.style.boxShadow = "0 14px 30px rgba(0, 0, 0, 0.40)";
        }}
      }}

      const noteEl = document.getElementById("isoBottomNote");
      if (noteEl) {{
        const pNote = timeProgress(tSec, BOTTOM_NOTE_AT_S, 0.34, velvetC2);
        const s1 = Math.max(0, pNote * 124 - 24);
        const s2 = Math.min(100, pNote * 124);
        const mask = `linear-gradient(90deg, rgba(0,0,0,1) ${{s1.toFixed(1)}}%, rgba(0,0,0,0) ${{s2.toFixed(1)}}%)`;
        noteEl.style.opacity = String(pNote.toFixed(4));
        noteEl.style.webkitMaskImage = mask;
        noteEl.style.maskImage = mask;
        noteEl.style.transform = `translate3d(0, ${{((1 - pNote) * 14).toFixed(2)}}px, 0)`;
      }}

      if (scene && totalFrames > 1) {{
        applyCleanExit(scene, tSec, clipDurSec, EXIT_DUR_S);
      }}
    }};
    window.__setFrame(1, 1, 60);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js)


# ---------------------------------------------------------------------------
# Template 7: `skewed_3d_polaroid_trio` (V14 Upgrade: -7deg / 0deg / +8deg)
# ---------------------------------------------------------------------------

def _build_skewed_3d_polaroid_trio(props: dict[str, Any], width: int, height: int) -> str:
    pal = resolve_jewel_palette(props.get("jewel_accent") or props.get("accent") or "gold")
    kicker = _prop_or_demo("skewed_3d_polaroid_trio", props, "kicker", "BẢN QUAY THÔ GỐC", required=False)
    raw_imgs = props.get("images") or [
        props.get("img_01"),
        props.get("img_02"),
        props.get("img_03"),
    ]
    captions = props.get("captions") or (
        ["Góc rộng", "85mm", "Cận cảnh"] if props.get("demo") else None
    )
    if not captions:
        raise ValueError("skewed_3d_polaroid_trio: required prop 'captions' is missing (pass it, or demo=true / --demo for self-test text)")
    stamps = props.get("stamps") or (["CAM A", "CAM B", "MACRO"] if props.get("demo") else [])
    raw_triggers = props.get("card_triggers_s") or [0.04, 0.30, 0.54]
    card_triggers_s = [float(raw_triggers[i]) if i < len(raw_triggers) else 0.04 + i * 0.25 for i in range(3)]
    bottom_note = nfc(props.get("bottom_note", ""))
    bottom_note_at_s = float(props.get("bottom_note_at_s", 1.35))
    exit_dur_s = float(props.get("exit_dur_s", 0.14))
    # v7.9.0 (v4 K1 + user decision 2026-11-26): every text lands ~70 px (66-74) on the canvas after the plate is scaled by
    # `plate_scale` (v4: 24 / 13 / 36 px CSS x 0.76 = 18 / 10 / 27 px). The cards spread so the side cards no longer slide under the
    # centre one (their captions overlapped it), the stamp moves from the photo corner into the footer (it covered the photo) and the
    # deck grows with the caption lines instead of squeezing the photo.
    kick_px = stamp_px = cap_px = note_px = secondary_text_px(props)
    card_w = 300
    well_h = int(props.get("well_h", 300))
    cap_lines = 2
    deck_h = int(40 + 16 + well_h + 10 + (stamp_px * 1.15 + 6 if stamps else 0) + cap_lines * cap_px * 1.04 + 0.12 * cap_px + 20 + 70)

    urls = [
        image_to_safe_data_url(raw_imgs[i] if i < len(raw_imgs) else None, fallback_variant=f"raw{i + 1}")
        for i in range(3)
    ]

    polaroids_html = []
    for i in range(3):
        cap = esc(captions[i] if i < len(captions) else f"RAW 0{i + 1}")
        st = f'<span class="raw-corner-tag">{esc(stamps[i])}</span>' if i < len(stamps) and stamps[i] else ""   # v7.9.0: no default stamp
        polaroids_html.append(f"""
        <div class="polaroid-card pol-{i}" id="polCard{i}">
          <div class="polaroid-photo-well">
            <img src="{urls[i]}" alt="Polaroid {i + 1}" />
            <div class="polaroid-gloss-sheen" id="polSheen{i}"></div>
          </div>
          <div class="polaroid-footer">
            {st}
            <span class="polaroid-caption">{cap}</span>
          </div>
        </div>
        """)

    kicker_html = f'<div class="polaroid-kicker-pill" id="polKicker">{esc(kicker)}</div>' if kicker else ""
    bottom_note_html = ""
    if bottom_note:
        bottom_note_html = f"""
        <div class="polaroid-bottom-note" id="polBottomNote">{render_swash_hybrid_html_py(bottom_note)}</div>
        """

    css = f"""
    .polaroid-stage {{
      position: relative;
      width: {width - 60}px;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      gap: 24px;
      perspective: 1250px;
      will-change: transform, opacity;
    }}

    .polaroid-kicker-pill {{
      padding: 0.04em 0.4em;
      border-radius: 999px;
      background: rgba(18, 20, 26, 0.80);
      backdrop-filter: blur(18px);
      border: 1px solid rgba(255, 255, 255, 0.16);
      font-size: {kick_px}px;
      font-weight: 700;
      letter-spacing: 0.04em;
      text-align: center;
      max-width: {width - 80}px;
      color: {pal["hex"]};
      box-shadow: 0 14px 34px rgba(0,0,0,0.46);
      z-index: 10;
      line-height: 1.15;
    }}

    .polaroid-fan-deck {{
      position: relative;
      width: {width - 60}px;
      height: {deck_h}px;
      transform-style: preserve-3d;
    }}

    /* Warm Cream Archival Stock Polaroid (#FAF6EE) + Multi-Layer Physical Shadows */
    .polaroid-card {{
      position: absolute;
      top: 40px;
      left: calc(50% - {card_w // 2}px);
      width: {card_w}px;
      padding: 16px 16px 20px;
      border-radius: 14px;
      background: linear-gradient(165deg, #FCF9F2 0%, #F4EFE4 100%);
      border: 1px solid rgba(255, 255, 255, 0.92);
      box-shadow:
        0 4px 10px rgba(0, 0, 0, 0.24),
        0 18px 36px rgba(0, 0, 0, 0.38),
        0 38px 74px rgba(0, 0, 0, 0.56);
      display: flex;
      flex-direction: column;
      gap: 10px;
      will-change: transform, opacity;
    }}

    .polaroid-photo-well {{
      position: relative;
      width: 100%;
      height: {well_h}px;
      border-radius: 6px;
      overflow: hidden;
      background: #14171F;
      box-shadow: inset 0 2px 6px rgba(0, 0, 0, 0.38);
    }}

    .polaroid-photo-well img {{
      width: 100%;
      height: 100%;
      object-fit: cover;
      display: block;
    }}

    .polaroid-gloss-sheen {{
      position: absolute;
      top: -30%;
      bottom: -30%;
      width: 44%;
      background: linear-gradient(
        105deg,
        rgba(255, 255, 255, 0.0) 0%,
        rgba(255, 255, 255, 0.18) 50%,
        rgba(255, 255, 255, 0.0) 100%
      );
      transform: skewX(-20deg);
      pointer-events: none;
    }}

    .raw-corner-tag {{
      position: static;
      padding: 0 0.24em;
      border-radius: 6px;
      background: rgba(20, 23, 31, 0.88);
      font-family: 'Studio Mono', monospace;
      font-size: {stamp_px}px;
      font-weight: 700;
      letter-spacing: 0.02em;
      color: #F8FAFC;
      border: 1px solid rgba(255,255,255,0.20);
      align-self: center;
      line-height: 1.15;
    }}

    .polaroid-footer {{
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 0 2px;
      flex-direction: column;
      gap: 6px;
    }}

    .polaroid-caption {{
      font-family: 'Playfair Display', Georgia, serif;
      font-style: italic;
      font-weight: 700;
      font-size: {cap_px}px;
      line-height: 1.04;
      color: #1E293B;
      padding: 0.06em 0.04em;
      text-align: center;
    }}

    .polaroid-bottom-note {{
      z-index: 12;
      font-size: {note_px}px;
      line-height: 1.12;
      color: {pal["hex"]};
      padding: 0.32em 0.25em;
      margin-top: -4px;
      text-align: center;
      text-shadow:
        0 0 18px {pal["glow_inner"]},
        0 0 40px {pal["glow_outer"]},
        0 8px 24px rgba(0, 0, 0, 0.62);
    }}
    """

    body = f"""
    <div class="polaroid-stage" id="polStage">
      {kicker_html}
      <div class="polaroid-fan-deck" id="polDeck">
        {"".join(polaroids_html)}
      </div>
      {bottom_note_html}
    </div>
    """

    # Exact -7deg / 0deg / +8deg 3D fanned choreography + continuous 3D parallax & sheen + bottom_note wipe
    js = f"""
    const CARD_TRIGGERS_S = {json.dumps(card_triggers_s)};
    const SPREAD = {card_w + 12};
    const BOTTOM_NOTE_AT_S = {bottom_note_at_s};
    const EXIT_DUR_S = {exit_dur_s};

    window.__setFrame = function(frameIdx, totalFrames, fps) {{
      const safeFps = Math.max(1, Number(fps) || 60);
      const clipDurSec = totalFrames <= 1 ? 0 : totalFrames / safeFps;
      const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, Math.max(2.4, BOTTOM_NOTE_AT_S + 0.6));

      const stage = document.getElementById("polStage");
      if (stage) {{
        stage.style.opacity = "1";
        stage.style.transform = "";
        stage.style.filter = "none";
      }}

      const pKick = timeProgress(tSec, 0.0, 0.26, velvetC2);
      const kick = document.getElementById("polKicker");
      if (kick) {{
        kick.style.opacity = String(pKick.toFixed(4));
        kick.style.transform = `translate3d(0, ${{((1 - pKick) * -18).toFixed(2)}}px, 0)`;
      }}

      const deck = document.getElementById("polDeck");
      if (deck) {{
        const rx = Math.sin(tSec * 1.55) * 1.8;
        const ry = Math.cos(tSec * 1.25) * 2.4;
        deck.style.transform = `rotateX(${{rx.toFixed(2)}}deg) rotateY(${{ry.toFixed(2)}}deg)`;
      }}

      const p0 = timeProgress(tSec, CARD_TRIGGERS_S[0], 0.40, player3Snap);
      const p1 = timeProgress(tSec, CARD_TRIGGERS_S[1], 0.40, player3Snap);
      const p2 = timeProgress(tSec, CARD_TRIGGERS_S[2], 0.40, player3Snap);

      const f0 = p0 >= 1 ? Math.sin(tSec * 2.1 + 0.0) * 5.0 : 0;
      const f1 = p1 >= 1 ? Math.sin(tSec * 2.1 + 1.1) * 5.5 : 0;
      const f2 = p2 >= 1 ? Math.sin(tSec * 2.1 + 2.2) * 5.0 : 0;

      const c0 = document.getElementById("polCard0");
      if (c0) {{
        c0.style.zIndex = "2";
        c0.style.opacity = String(p0.toFixed(4));
        c0.style.transform =
          `perspective(1250px) translate3d(${{(-SPREAD * p0).toFixed(2)}}px, ${{(28 * p0 + (1 - p0) * 44 + f0).toFixed(2)}}px, 0) ` +
          `rotateZ(${{(-7 * p0).toFixed(2)}}deg) rotateY(${{(7 * p0).toFixed(2)}}deg)`;
      }}
      const c1 = document.getElementById("polCard1");
      if (c1) {{
        c1.style.zIndex = "4";
        c1.style.opacity = String(p1.toFixed(4));
        c1.style.transform =
          `perspective(1250px) translate3d(0px, ${{-22 * p1 + (1 - p1) * 44 + f1}}px, 0) ` +
          `rotateZ(0deg) scale(${{(0.95 + 0.05 * p1).toFixed(4)}})`;
      }}
      const c2 = document.getElementById("polCard2");
      if (c2) {{
        c2.style.zIndex = "3";
        c2.style.opacity = String(p2.toFixed(4));
        c2.style.transform =
          `perspective(1250px) translate3d(${{(SPREAD * p2).toFixed(2)}}px, ${{(32 * p2 + (1 - p2) * 44 + f2).toFixed(2)}}px, 0) ` +
          `rotateZ(${{(8 * p2).toFixed(2)}}deg) rotateY(${{(-7 * p2).toFixed(2)}}deg)`;
      }}

      for (let i = 0; i < 3; i++) {{
        const sh = document.getElementById("polSheen" + i);
        if (sh) {{
          const cyc = ((tSec * 0.44) + i * 0.22) % 1.0;
          sh.style.left = `${{(-50 + cyc * 200).toFixed(1)}}%`;
        }}
      }}

      const noteEl = document.getElementById("polBottomNote");
      if (noteEl) {{
        const pNote = timeProgress(tSec, BOTTOM_NOTE_AT_S, 0.36, velvetC2);
        const s1 = Math.max(0, pNote * 126 - 26);
        const s2 = Math.min(100, pNote * 126);
        const mask = `linear-gradient(90deg, rgba(0,0,0,1) ${{s1.toFixed(1)}}%, rgba(0,0,0,0) ${{s2.toFixed(1)}}%)`;
        noteEl.style.opacity = String(pNote.toFixed(4));
        noteEl.style.webkitMaskImage = mask;
        noteEl.style.maskImage = mask;
        noteEl.style.transform = `translate3d(0, ${{((1 - pNote) * 14).toFixed(2)}}px, 0)`;
      }}

      if (stage && totalFrames > 1) {{
        applyCleanExit(stage, tSec, clipDurSec, EXIT_DUR_S);
      }}
    }};
    window.__setFrame(1, 1, 60);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js)


# ---------------------------------------------------------------------------
# Template 8: `doctor_authority_lower_third` (Hospital / Specialist Credential)
# ---------------------------------------------------------------------------

def _build_doctor_authority_lower_third(props: dict[str, Any], width: int, height: int) -> str:
    pal = resolve_jewel_palette(props.get("jewel_accent") or props.get("accent") or "ice_cyan")
    degree_kicker = nfc(props.get("degree", "THẠC SĨ • BS CKI"))
    doctor_name = nfc(props.get("name", "BS. NGUYỄN MINH KHÔI"))
    specialty = nfc(props.get("specialty", "Trưởng Khoa Phục Hình"))
    credential = nfc(props.get("credential", "15+ NĂM LÂM SÀNG"))
    # v7.9.0: every text >= 66 px (secondary 70, name 84); the crest moves into the degree row so the copy gets the full width.
    # A 1080x1920 frame keeps the card in the lower third (bottom 330 px clear, its top stays below the face band y <= 960).
    sec = secondary_text_px(props)
    theme = nfc(props.get("theme", "dark")).lower()
    is_light = theme == "light"

    # Position in 9:16 lower-third safe zone if full tall frame, else center cleanly
    is_tall_frame = height >= 1200
    align_css = "align-items: flex-end; padding-bottom: 330px;" if is_tall_frame else "align-items: center;"

    shell_bg = "rgba(250, 252, 255, 0.88)" if is_light else "rgba(14, 18, 26, 0.84)"
    name_col = "#0F172A" if is_light else "#FAFAFA"
    spec_col = "rgba(15, 23, 42, 0.76)" if is_light else "rgba(226, 232, 240, 0.84)"
    border_col = "rgba(15, 23, 42, 0.12)" if is_light else "rgba(255, 255, 255, 0.16)"

    css = f"""
    .stage-root {{
      {align_css}
    }}

    .authority-card {{
      position: relative;
      width: {width - 56}px;
      display: flex;
      align-items: stretch;
      border-radius: 28px;
      background: {shell_bg};
      backdrop-filter: blur(26px) saturate(170%);
      -webkit-backdrop-filter: blur(26px) saturate(170%);
      border: 1px solid {border_col};
      box-shadow:
        inset 0 1px 0 rgba(255, 255, 255, 0.42),
        0 26px 62px rgba(0, 0, 0, 0.56);
      overflow: hidden;
      will-change: transform, opacity;
    }}

    .authority-jewel-spine {{
      width: 9px;
      background: linear-gradient(180deg, {pal["bright"]} 0%, {pal["hex"]} 100%);
      box-shadow: 0 0 22px {pal["glow_outer"]};
      flex-shrink: 0;
    }}

    .authority-inner {{
      flex: 1;
      display: flex;
      align-items: center;
      gap: 0;
      padding: 22px 34px 26px;
    }}

    .crest-medallion {{
      width: {round(sec * 1.1)}px;
      height: {round(sec * 1.1)}px;
      border-radius: 20px;
      background: {pal["pill_bg"]};
      border: 1.5px solid {pal["pill_border"]};
      box-shadow: 0 0 28px {pal["glow_ambient"]};
      display: flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
      color: {pal["hex"]};
    }}

    .crest-medallion svg {{
      width: {round(sec * 0.6)}px;
      height: {round(sec * 0.6)}px;
    }}

    .authority-copy {{
      flex: 1;
      display: flex;
      flex-direction: column;
      gap: 4px;
    }}

    .degree-row {{
      display: flex;
      align-items: center;
      gap: 0.22em;
      font-size: {sec}px;
      font-weight: 700;
      letter-spacing: 0.03em;
      text-transform: uppercase;
      color: {pal["hex"]};
      flex-wrap: wrap;
      line-height: 1.15;
    }}

    .verified-seal {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 0.62em;
      height: 0.62em;
      border-radius: 50%;
      background: {pal["hex"]};
      color: #0B1120;
    }}

    .verified-seal svg {{
      width: 0.4em;
      height: 0.4em;
    }}

    .doctor-name {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 800;
      font-size: {round(sec * 1.2)}px;
      line-height: 1.1;
      letter-spacing: -0.024em;
      color: {name_col};
      padding: 0.10em 0.04em;
    }}

    .doctor-specialty {{
      font-family: 'Playfair Display', Georgia, serif;
      font-style: italic;
      font-weight: 600;
      font-size: {sec}px;
      line-height: 1.18;
      color: {spec_col};
      padding: 0.08em 0.04em;
    }}

    .credential-bar {{
      margin-top: 4px;
      padding-top: 8px;
      border-top: 1px solid {border_col};
      font-size: {sec}px;
      font-weight: 700;
      letter-spacing: 0.03em;
      color: {pal["bright"] if not is_light else pal["deep"]};
      line-height: 1.15;
    }}
    """

    body = f"""
    <div class="authority-card" id="authCard">
      <div class="authority-jewel-spine" id="authSpine"></div>
      <div class="authority-inner">
        <div class="authority-copy">
          <div class="degree-row">
            <span class="crest-medallion">
              <svg viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                <path d="M16 3L5 7.5v8.2C5 23 9.7 27.9 16 30c6.3-2.1 11-7 11-14.3V7.5L16 3z"/>
                <path d="M16 10.5v11M10.5 16h11"/>
              </svg>
            </span>
            <span>{esc(degree_kicker)}</span>
            <span class="verified-seal">
              <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="3.5 8.5 6.5 11.5 12.5 5"/></svg>
            </span>
          </div>
          <div class="doctor-name">{esc(doctor_name)}</div>
          <div class="doctor-specialty">{esc(specialty)}</div>
          <div class="credential-bar">{esc(credential)}</div>
        </div>
      </div>
    </div>
    """

    js = r"""
    window.__setFrame = function(frameIdx, totalFrames, fps) {
      const norm = totalFrames <= 1 ? 1 : frameIdx / (totalFrames - 1);
      const pCard = segProgress(norm, 0.00, 0.56);
      const card = document.getElementById("authCard");
      if (card) {
        card.style.opacity = String(pCard);
        card.style.transform = `translate3d(${(1 - pCard) * -42}px, ${(1 - pCard) * 18}px, 0) scale(${0.96 + 0.04 * pCard})`;
      }
    };
    window.__setFrame(1, 1, 30);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js)


# ---------------------------------------------------------------------------
# v7.1: 12 `@__dviet` + `@vietanh` Kinetic Typography Templates (`kt01`..`kt12`)
# ---------------------------------------------------------------------------

def _auto_typo_px(
    text: str,
    width: int,
    *,
    min_px: int = 62,
    max_px: int = 104,
    char_factor: float = 0.56,
    usable_ratio: float = 0.86,
) -> int:
    clean_len = max(1, max((len(line.strip()) for line in nfc(text).splitlines()), default=1))
    est = int((width * usable_ratio) / max(5.2, clean_len * char_factor))
    return max(min_px, min(max_px, est))


def _kt_optional_pill_html(props: dict[str, Any]) -> str:
    badge = nfc(props.get("badge_text") or props.get("pill_text") or "").strip()
    if not badge:
        return ""
    return f"""
    <div class="kt-opt-pill" id="ktOptPill">
      <span class="kt-opt-pill-dot"></span>
      <span class="kt-opt-pill-label">{esc(badge)}</span>
    </div>
    """


def _kt_theme_tokens(props: dict[str, Any]) -> tuple[str, bool, str, str, str]:
    """Returns `(theme_mode, is_light, primary_ink, hero_shadow, helper_shadow)`."""
    is_light = nfc(props.get("theme", "dark")).strip().lower() == "light"
    theme_mode = "light" if is_light else "dark"
    primary_ink = "#14171F" if is_light else "#FAFAFA"
    hero_shadow = "0 6px 20px rgba(15, 23, 42, 0.14)" if is_light else "0 8px 24px rgba(0, 0, 0, 0.54)"
    helper_shadow = "0 4px 14px rgba(15, 23, 42, 0.12)" if is_light else "0 4px 18px rgba(0, 0, 0, 0.50)"
    return theme_mode, is_light, primary_ink, hero_shadow, helper_shadow


KT_DIACRITIC_PAD_X_EM = 0.25  # horizontal padding of `.kt-diacritic-safe` (part of the kt03 word gap)
SECONDARY_TEXT_PX = 70        # [UOC] user decision 2026-11-26: secondary plate text (pills, helpers, labels) lands 66-74 px on the canvas


def secondary_text_px(props: Any = None, element_scale: float = 1.0) -> int:
    """v7.9.0: CSS px for a secondary text (pill label, helper, card label) so it is drawn at SECONDARY_TEXT_PX (~70, inside 66-74)
    on the 1080x1920 canvas after the plate scale (`props["plate_scale"]` or a number) and a static `element_scale` (a card scaled
    by its own transform)."""
    ps = float(props.get("plate_scale", 1.0)) if isinstance(props, dict) else float(props if props is not None else 1.0)
    return int(round(SECONDARY_TEXT_PX / max(ps * float(element_scale), 1e-3)))


def _legible_px(base_px: Any, sx: float = 1.0) -> int:
    """v10.0.0: CSS px of a kt13+ text: the template's 1080-wide `base_px` raised to the 64 px canvas floor (MIN_OVERLAY_FONT_PX),
    then scaled with the plate width (`sx` = width / 1080)."""
    return int(round(max(float(base_px), float(MIN_OVERLAY_FONT_PX)) * sx))


def _est_label_w(text: str, px: float, extra: float = 0.0) -> float:
    """Generous width estimate (0.62 em per character) of a one-line label, for keeping anchored pills inside the canvas."""
    return len(text) * 0.62 * px + extra
KT_ENTRANCE_P = tuple(i / 40 for i in range(41))  # entrance progress samples for the word-spacing fit (`ws_fit_px`)


def _kt_shared_css(pal: dict[str, str], width: int, align: str = "center", *, theme: str = "dark", sec_px: int = SECONDARY_TEXT_PX) -> str:
    flex_align = {"left": "flex-start", "right": "flex-end"}.get(align, "center")
    text_align = {"left": "left", "right": "right"}.get(align, "center")
    is_light = nfc(theme).strip().lower() == "light"
    pill_bg = "rgba(255, 255, 255, 0.92)" if is_light else "rgba(16, 19, 26, 0.80)"
    pill_shadow = (
        f"0 8px 22px rgba(15, 23, 42, 0.12), 0 0 14px {pal['glow_ambient']}"
        if is_light
        else f"0 12px 30px rgba(0, 0, 0, 0.46), 0 0 20px {pal['glow_ambient']}"
    )
    pill_ink = "#14171F" if is_light else "#F8FAFC"
    return f"""
    .kt-rig {{
      position: relative;
      display: flex;
      flex-direction: column;
      align-items: {flex_align};
      justify-content: center;
      text-align: {text_align};
      max-width: {int(width * 0.95)}px;
      padding: 18px 28px;
      will-change: transform, opacity, filter;
    }}

    .kt-diacritic-safe {{
      -webkit-text-stroke: 0px transparent !important;
      padding: 0.32em {KT_DIACRITIC_PAD_X_EM}em;
    }}

    .kt-opt-pill {{
      margin-top: 0.16em;
      font-size: {sec_px}px;
      display: inline-flex;
      align-items: center;
      gap: 0.2em;
      padding: 0.08em 0.4em;
      border-radius: 999px;
      background: {pill_bg};
      backdrop-filter: blur(18px);
      -webkit-backdrop-filter: blur(18px);
      border: 1px solid {pal["pill_border"]};
      box-shadow: {pill_shadow};
      opacity: 0;
      visibility: hidden;
      will-change: transform, opacity;
    }}

    .kt-opt-pill-dot {{
      width: 0.22em;
      height: 0.22em;
      border-radius: 50%;
      background: {pal["hex"]};
      box-shadow: 0 0 10px {pal["hex"]};
    }}

    .kt-opt-pill-label {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 600;
      font-size: {sec_px}px;
      letter-spacing: 0.06em;
      color: {pill_ink};
      padding: 0.14em 0.08em;
    }}
    """


# 1. `kt01_kiss_editorial_2line` (`SIL_KISS_2L`, default 1080x460)
def _build_kt01_kiss_editorial_2line(props: dict[str, Any], width: int, height: int) -> str:
    theme_mode, is_light, primary_ink, hero_shadow, helper_shadow = _kt_theme_tokens(props)
    pal = resolve_jewel_palette(props.get("jewel_accent") or props.get("accent") or "gold", theme=theme_mode)
    align = nfc(props.get("align", "center")).lower()
    kicker = nfc(props.get("kicker") or props.get("helper_text") or "").strip()
    raw_main = _prop_or_demo("kt01_kiss_editorial_2line", props, "main_text", "chạm đúng nhịp thở")
    line2_text = nfc(props.get("line2_text") or props.get("accent_text") or "").strip()
    if "\n" in raw_main and not line2_text:
        parts = [ln.strip() for ln in raw_main.splitlines() if ln.strip()]
        main_text = parts[0] if parts else raw_main
        line2_text = " ".join(parts[1:]) if len(parts) > 1 else ""
    else:
        main_text = raw_main

    hero_tone = nfc(props.get("hero_tone", "jewel")).lower()
    hero_color = primary_ink if hero_tone == "white" else pal["hex"]
    line2_color = pal["hex"] if hero_tone == "white" else primary_ink

    hero_size = int(props.get("main_size") or _auto_typo_px(main_text, width, min_px=86, max_px=108, char_factor=0.55))
    helper_size = int(props.get("kicker_size") or secondary_text_px(props))
    line2_size = int(props.get("accent_size") or max(76, round(hero_size * 0.92)))

    kicker_at_s = float(props.get("kicker_at_s", 0.02))
    main_at_s = float(props.get("main_at_s", 0.10 if kicker else 0.02))
    line2_at_s = float(props.get("accent_at_s", main_at_s + 0.12))
    badge_at_s = float(props.get("badge_at_s", (line2_at_s if line2_text else main_at_s) + 0.18))
    exit_dur_s = float(props.get("exit_dur_s", 0.14))
    pill_html = _kt_optional_pill_html(props)

    helper_html = ""
    if kicker:
        helper_html = f"""
        <div class="kt01-helper-mask">
          <div class="kt01-helper kt-diacritic-safe" id="kt01Helper">{esc(kicker)}</div>
        </div>
        """

    # v7.7.0: the accent line gets the Swash-Initial Hybrid (SVN-Aaron Script first letter) unless `accent_swash=False`
    swash = bool(props.get("accent_swash", True))
    line2_html = ""
    if line2_text:
        line2_inner = render_swash_hybrid_html_py(line2_text) if swash else esc(line2_text)
        line2_html = f"""
        <div class="kt01-hero-line2 kt-diacritic-safe" id="kt01Line2">{line2_inner}</div>
        """

    css = _kt_shared_css(pal, width, align, theme=theme_mode, sec_px=secondary_text_px(props)) + f"""
    .kt01-helper-mask {{
      overflow: hidden;
      margin-bottom: -0.34em;
      z-index: 3;
    }}

    .kt01-helper {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: {"600" if is_light else "500"};
      font-size: {helper_size}px;
      line-height: 1.05;
      letter-spacing: -0.015em;
      color: {primary_ink};
      text-shadow: {helper_shadow};
      will-change: transform, opacity;
    }}

    /* Negative-leading kiss (`line-height: 0.82` optical equivalence with safe diacritic box) */
    .kt01-hero, .kt01-hero-line2 {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 800;
      line-height: 0.82;
      letter-spacing: -0.04em;
      white-space: {"nowrap" if len(main_text) <= 22 else "normal"};
      will-change: transform, opacity, filter;
    }}

    .kt01-hero {{
      font-size: {hero_size}px;
      color: {hero_color};
      margin: -0.18em 0;
      filter: url(#kt01VertBlur);
    }}

    .kt01-hero-line2 {{
      font-size: {line2_size}px;
      color: {line2_color};
      margin-top: -0.44em;
      filter: url(#kt01VertBlur2);
    }}
    """

    body = f"""
    <svg width="0" height="0" style="position:absolute;pointer-events:none;" aria-hidden="true">
      <defs>
        <filter id="kt01VertBlur" x="-20%" y="-35%" width="140%" height="170%">
          <feGaussianBlur id="kt01BlurNode" in="SourceGraphic" stdDeviation="0 0" />
        </filter>
        <filter id="kt01VertBlur2" x="-20%" y="-35%" width="140%" height="170%">
          <feGaussianBlur id="kt01BlurNode2" in="SourceGraphic" stdDeviation="0 0" />
        </filter>
      </defs>
    </svg>
    <div class="kt-rig" id="ktRig">
      {helper_html}
      <div class="kt01-hero kt-diacritic-safe" id="kt01Hero">{esc(main_text)}</div>
      {line2_html}
      {pill_html}
    </div>
    """

    js = f"""
    const KICK_AT = {kicker_at_s};
    const MAIN_AT = {main_at_s};
    const LINE2_AT = {line2_at_s};
    const EXIT_DUR = {exit_dur_s};
    const GLOW_INNER = {json.dumps(pal["glow_inner"])};
    const GLOW_OUTER = {json.dumps(pal["glow_outer"])};
    const HERO_IS_JEWEL = {json.dumps(hero_tone != "white")};
    const IS_LIGHT = {json.dumps(is_light)};
    const BASE_SH = {json.dumps(hero_shadow)};

    window.__setFrame = function(frameIdx, totalFrames, fps) {{
      const safeFps = Math.max(1, Number(fps) || 60);
      const clipDurSec = totalFrames <= 1 ? 0 : totalFrames / safeFps;
      const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, MAIN_AT + 0.9);

      const rig = document.getElementById("ktRig");
      if (rig) {{
        rig.style.opacity = "1";
        rig.style.transform = "";
        rig.style.filter = "none";
      }}

      const helper = document.getElementById("kt01Helper");
      if (helper) {{
        const pH = timeProgress(tSec, KICK_AT, 0.22, velvetC2);
        helper.style.opacity = String(pH.toFixed(4));
        helper.style.transform = `translate3d(0, ${{((1 - pH) * 105).toFixed(2)}}%, 0)`;
      }}

      const hero = document.getElementById("kt01Hero");
      const blur1 = document.getElementById("kt01BlurNode");
      if (hero) {{
        const pM = timeProgress(tSec, MAIN_AT, 0.26, player3Snap);
        const uGlow = Math.max(0, (tSec - MAIN_AT) / 0.54);
        const hPulse = HERO_IS_JEWEL ? halationPulse(uGlow) : 0.35;
        hero.style.opacity = String(Math.min(1, pM * 1.35).toFixed(4));
        hero.style.transform = `translate3d(0, ${{((1 - pM) * 42).toFixed(2)}}px, 0)`;
        hero.style.textShadow = IS_LIGHT
          ? BASE_SH
          : (HERO_IS_JEWEL
              ? `0 0 ${{(14 * hPulse).toFixed(1)}}px ${{GLOW_INNER}}, 0 0 ${{(34 * hPulse).toFixed(1)}}px ${{GLOW_OUTER}}, ${{BASE_SH}}`
              : BASE_SH);
        if (blur1) {{
          blur1.setAttribute("stdDeviation", `0 ${{(5.0 * (1 - pM)).toFixed(2)}}`);
        }}
      }}

      const line2 = document.getElementById("kt01Line2");
      const blur2 = document.getElementById("kt01BlurNode2");
      if (line2) {{
        const p2 = timeProgress(tSec, LINE2_AT, 0.26, player3Snap);
        line2.style.opacity = String(Math.min(1, p2 * 1.35).toFixed(4));
        line2.style.transform = `translate3d(0, ${{((1 - p2) * 42).toFixed(2)}}px, 0)`;
        line2.style.textShadow = BASE_SH;
        if (blur2) {{
          blur2.setAttribute("stdDeviation", `0 ${{(5.0 * (1 - p2)).toFixed(2)}}`);
        }}
      }}

      applyOptionalPillEntrance(tSec, {badge_at_s}, 0.22);

      if (rig) {{
        applyHoldMicroFloat(rig, tSec, MAIN_AT + 0.26, 4.5, 0.024);
        if (totalFrames > 1) applyCleanExit(rig, tSec, clipDurSec, EXIT_DUR);
      }}
    }};
    window.__setFrame(1, 1, 60);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme=theme_mode)


# 2. `kt02_feather_swash_overlap` (`SIL_FEATHER_SWASH`, default 1080x560)
def _build_kt02_feather_swash_overlap(props: dict[str, Any], width: int, height: int) -> str:
    theme_mode, is_light, primary_ink, hero_shadow, helper_shadow = _kt_theme_tokens(props)
    pal = resolve_jewel_palette(props.get("jewel_accent") or props.get("accent") or "gold", theme=theme_mode)
    align = nfc(props.get("align", "center")).lower()
    kicker = nfc(props.get("kicker", "")).strip()
    main_text = _prop_or_demo("kt02_feather_swash_overlap", props, "main_text", "chuyển động mượt")
    accent_text = _prop_or_demo("kt02_feather_swash_overlap", props, "accent_text", "Chuẩn Điện Ảnh", required=False)

    main_size = int(props.get("main_size") or _auto_typo_px(main_text, width, min_px=74, max_px=106, char_factor=0.56))
    if len(main_text) <= 22:  # v7.9.0: the widest blur-in frame (word-spacing guard) must still fit on the nowrap line
        main_size = ws_fit_px(main_text, main_size, [((1 - p) * 7.5, 0.95 + 0.05 * p, -0.038) for p in KT_ENTRANCE_P if p >= 0.15],
                              kt_line_max_w(width, main_size))
    helper_size = int(props.get("kicker_size") or secondary_text_px(props))
    accent_size = int(props.get("accent_size") or max(secondary_text_px(props), min(round(main_size * 0.90), _auto_typo_px(accent_text, width, min_px=58, max_px=96, char_factor=0.50))))
    accent_lines = [accent_text]
    if accent_text and not props.get("accent_size"):  # v7.9.0 repair: the accent line is refitted to the plate like the hero
        accent_size, accent_lines = ws_fit_lines(accent_text, accent_size, [(0.0, 1.0, 0.0)], kt_line_max_w(width, accent_size),
                                                 family="Playfair Display", weight=700, italic=True, swash=True, guarded=False,
                                                 min_px=secondary_text_px(props),
                                                 one_line_min_px=secondary_text_px(props) if len(accent_text) <= 25 else None)
    accent_nowrap = len(accent_lines) > 1 or len(accent_text) <= 25

    kicker_at_s = float(props.get("kicker_at_s", 0.02))
    main_at_s = float(props.get("main_at_s", 0.08 if kicker else 0.02))
    accent_at_s = float(props.get("accent_at_s", main_at_s + 0.20))
    badge_at_s = float(props.get("badge_at_s", accent_at_s + 0.18))
    exit_dur_s = float(props.get("exit_dur_s", 0.14))

    swash_html = kt_lines_html(accent_lines, swash=True)
    pill_html = _kt_optional_pill_html(props)
    helper_html = (
        f'<div class="kt02-helper kt-diacritic-safe" id="kt02Helper">{esc(kicker)}</div>'
        if kicker
        else ""
    )
    wrap_drop = "drop-shadow(0 6px 20px rgba(15, 23, 42, 0.14))" if is_light else "drop-shadow(0 8px 24px rgba(0, 0, 0, 0.55))"
    feather_end = "0.22" if is_light else "0.05"

    css = _kt_shared_css(pal, width, align, theme=theme_mode, sec_px=secondary_text_px(props)) + f"""
    .kt02-helper {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: {"600" if is_light else "500"};
      font-size: {helper_size}px;
      line-height: 1.15;
      letter-spacing: -0.01em;
      color: {primary_ink};
      margin-bottom: -0.44em;
      z-index: 4;
      text-shadow: {helper_shadow};
      will-change: transform, opacity;
    }}

    .kt02-hero-wrap {{
      position: relative;
      z-index: 2;
      filter: {wrap_drop};
    }}

    /* Feather=29 bottom alpha gradient mask */
    .kt02-hero {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 800;
      font-size: {main_size}px;
      line-height: 1.10;
      letter-spacing: -0.038em;
      color: {primary_ink};
      white-space: {"nowrap" if len(main_text) <= 22 else "normal"};
      -webkit-mask-image: linear-gradient(
        to bottom,
        rgba(0, 0, 0, 1) 0%,
        rgba(0, 0, 0, 1) 52%,
        rgba(0, 0, 0, {feather_end}) 95%
      );
      mask-image: linear-gradient(
        to bottom,
        rgba(0, 0, 0, 1) 0%,
        rgba(0, 0, 0, 1) 52%,
        rgba(0, 0, 0, {feather_end}) 95%
      );
      will-change: transform, opacity, filter;
    }}

    .kt02-accent {{
      position: relative;
      z-index: 5;
      font-size: {accent_size}px;
      line-height: 1.14;
      color: {pal["hex"]};
      white-space: {"nowrap" if accent_nowrap else "normal"};
      margin-top: -0.76em;
      will-change: transform, opacity, -webkit-mask-image;
    }}

    .kt02-accent .swash-hybrid-init {{
      color: {pal["bright"]};
    }}
    """

    body = f"""
    <div class="kt-rig" id="ktRig">
      {helper_html}
      <div class="kt02-hero-wrap">
        <div class="kt02-hero kt-diacritic-safe" id="kt02Hero"{ws_nat0_attr(main_text, weight=800)}>{esc(main_text)}</div>
      </div>
      <div class="kt02-accent kt-diacritic-safe" id="kt02Accent">{swash_html}</div>
      {pill_html}
    </div>
    """

    js = f"""
    const KICK_AT = {kicker_at_s};
    const MAIN_AT = {main_at_s};
    const ACC_AT = {accent_at_s};
    const EXIT_DUR = {exit_dur_s};
    const GLOW_IN = {json.dumps(pal["glow_inner"])};
    const GLOW_OUT = {json.dumps(pal["glow_outer"])};
    const GLOW_AMB = {json.dumps(pal["glow_ambient"])};
    const IS_LIGHT = {json.dumps(is_light)};
    const BASE_SH = {json.dumps(hero_shadow)};

    window.__setFrame = function(frameIdx, totalFrames, fps) {{
      const safeFps = Math.max(1, Number(fps) || 60);
      const clipDurSec = totalFrames <= 1 ? 0 : totalFrames / safeFps;
      const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, ACC_AT + 0.9);

      const rig = document.getElementById("ktRig");
      if (rig) {{
        rig.style.opacity = "1";
        rig.style.transform = "";
        rig.style.filter = "none";
      }}

      const helper = document.getElementById("kt02Helper");
      if (helper) {{
        const pK = timeProgress(tSec, KICK_AT, 0.22, velvetC2);
        helper.style.opacity = String(pK.toFixed(4));
        helper.style.transform = `translate3d(0, ${{((1 - pK) * 18).toFixed(2)}}px, 0)`;
      }}

      const hero = document.getElementById("kt02Hero");
      if (hero) {{
        const pM = timeProgress(tSec, MAIN_AT, 0.28, player3Snap);
        hero.style.opacity = String(pM.toFixed(4));
        hero.style.transform = `translate3d(0, ${{((1 - pM) * 34).toFixed(2)}}px, 0) scale(${{(0.95 + 0.05 * pM).toFixed(4)}})`;
        hero.style.filter = pM < 0.99 ? `blur(${{((1 - pM) * 7.5).toFixed(2)}}px)` : "none";
      }}

      const acc = document.getElementById("kt02Accent");
      if (acc) {{
        const pA = timeProgress(tSec, ACC_AT, 0.34, velvetC2);
        const uGlow = Math.max(0, (tSec - ACC_AT) / 0.54);
        const hPulse = halationPulse(uGlow);
        // Feather=28 horizontal linear-gradient wipe
        const stopSolid = Math.max(0, pA * 128 - 28);
        const stopFade = Math.min(100, pA * 128);
        const hMask = `linear-gradient(90deg, rgba(0,0,0,1) ${{stopSolid.toFixed(1)}}%, rgba(0,0,0,0) ${{stopFade.toFixed(1)}}%)`;
        acc.style.opacity = String((pA > 0 ? Math.min(1, pA * 1.4) : 0).toFixed(4));
        acc.style.webkitMaskImage = hMask;
        acc.style.maskImage = hMask;
        acc.style.transform = `translate3d(${{((1 - pA) * -14).toFixed(2)}}px, ${{((1 - pA) * 10).toFixed(2)}}px, 0)`;
        acc.style.textShadow = IS_LIGHT
          ? BASE_SH
          : (`0 0 ${{(16 * hPulse).toFixed(1)}}px ${{GLOW_IN}}, ` +
             `0 0 ${{(40 * hPulse).toFixed(1)}}px ${{GLOW_OUT}}, ` +
             `0 0 ${{(74 * hPulse).toFixed(1)}}px ${{GLOW_AMB}}, ` +
             BASE_SH);
      }}

      applyOptionalPillEntrance(tSec, {badge_at_s}, 0.22);

      if (rig) {{
        applyHoldMicroFloat(rig, tSec, ACC_AT + 0.28, 4.5, 0.024);
        if (totalFrames > 1) applyCleanExit(rig, tSec, clipDurSec, EXIT_DUR);
      }}
    }};
    window.__setFrame(1, 1, 60);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme=theme_mode)


# v7.9.0: the kt03 word gap is column-gap + 2 x (diacritic padding - negative word margin) = 0.34 em of ink-box gap.
KT03_COLUMN_GAP_EM = 0.24
KT03_WORD_MARGIN_X_EM = 0.20
KT03_WORD_GAP_EM = round(KT03_COLUMN_GAP_EM + 2 * (KT_DIACRITIC_PAD_X_EM - KT03_WORD_MARGIN_X_EM), 4)


# 3. `kt03_per_word_nonlinear_bloom` (`SIL_WORD_STAGGER`, default 1080x460)
def _normalize_kt03_word_triggers(props: dict[str, Any], default_accent: str, *, theme: str = "dark") -> list[dict[str, Any]]:
    is_light = nfc(theme).strip().lower() == "light"
    primary_ink = "#14171F" if is_light else "#FAFAFA"
    neutral_glow = "rgba(15, 23, 42, 0.10)" if is_light else "rgba(255, 255, 255, 0.28)"
    raw_wt = props.get("word_triggers")
    if isinstance(raw_wt, list) and raw_wt:
        items: list[dict[str, Any]] = []
        for idx, entry in enumerate(raw_wt):
            if isinstance(entry, dict):
                w_txt = nfc(entry.get("word") or entry.get("text") or "").strip()
                if not w_txt:
                    continue
                hue_key = entry.get("hue")
                hue_low = nfc(hue_key or "").strip().lower()
                is_neutral = (not hue_low) or hue_low in ("white", "#fafafa", "#ffffff", "#f8fafc")
                col_pal = None if is_neutral else resolve_jewel_palette(hue_key, theme=theme)
                items.append(
                    {
                        "word": w_txt,
                        "at_s": float(entry.get("at_s", 0.03 + idx * 0.14)),
                        "color": col_pal["hex"] if col_pal else primary_ink,
                        "glow": col_pal["glow_outer"] if col_pal else neutral_glow,
                        "is_jewel": bool(col_pal),
                        "italic": bool(entry.get("italic", False)),
                        "scale": float(entry.get("scale", 1.0)),
                    }
                )
        if items:
            return items

    raw_words = props.get("words")
    if isinstance(raw_words, list) and raw_words:
        words = [nfc(w).strip() for w in raw_words if nfc(w).strip()]
    else:
        main_text = _prop_or_demo("kt03_per_word_nonlinear_bloom", props, "main_text", "cứ Camera bật")
        words = [w for w in main_text.split() if w]

    n = len(words)
    order = props.get("order")
    if not isinstance(order, list) or len(order) != n:
        if bool(props.get("gap_bridge", False)) and n == 3:
            order = [0, 2, 1]
        else:
            order = list(range(n))

    stagger_s = float(props.get("stagger_s", 0.14))
    start_s = float(props.get("main_at_s", 0.03))
    highlight_idx = props.get("highlight_idx")
    if highlight_idx is None:
        highlight_idx = order[-1] if n > 1 else 0

    pal = resolve_jewel_palette(default_accent, theme=theme)
    rank_of = {word_i: step_i for step_i, word_i in enumerate(order)}
    result: list[dict[str, Any]] = []
    for i, w_txt in enumerate(words):
        is_hi = i == int(highlight_idx)
        result.append(
            {
                "word": w_txt,
                "at_s": round(start_s + rank_of.get(i, i) * stagger_s, 4),
                "color": pal["hex"] if is_hi else primary_ink,
                "glow": pal["glow_outer"] if is_hi else neutral_glow,
                "is_jewel": is_hi,
                "italic": bool(props.get("highlight_italic", False) and is_hi),
                "scale": 1.06 if is_hi else 1.0,
            }
        )
    return result


def _build_kt03_per_word_nonlinear_bloom(props: dict[str, Any], width: int, height: int) -> str:
    theme_mode, is_light, primary_ink, hero_shadow, helper_shadow = _kt_theme_tokens(props)
    default_accent = nfc(props.get("jewel_accent") or props.get("accent") or "gold")
    pal = resolve_jewel_palette(default_accent, theme=theme_mode)
    align = nfc(props.get("align", "center")).lower()
    kicker = nfc(props.get("kicker", "")).strip()
    kicker_at_s = float(props.get("kicker_at_s", 0.02))
    exit_dur_s = float(props.get("exit_dur_s", 0.14))

    wt_list = _normalize_kt03_word_triggers(props, default_accent, theme=theme_mode)
    joined = " ".join(item["word"] for item in wt_list)
    word_px = int(props.get("main_size") or _auto_typo_px(joined, width, min_px=68, max_px=102, char_factor=0.58))
    wt_list = kt03_gap_safe_entrance(wt_list, word_px)  # v7.9.0: no word-gap collision during the bloom (motion_gate.check_word_gaps)
    helper_px = int(props.get("kicker_size") or secondary_text_px(props))

    words_spans = []
    for idx, item in enumerate(wt_list):
        fam = "'Playfair Display', 'Be Vietnam Pro', serif" if item["italic"] else "'Be Vietnam Pro', sans-serif"
        fst = "italic" if item["italic"] else "normal"
        fw = "700" if item["italic"] else "800"
        words_spans.append(
            f'<span class="kt03-word kt-diacritic-safe" id="kt03Word{idx}" '
            f'style="font-family:{fam};font-style:{fst};font-weight:{fw};color:{item["color"]};">'
            f'{esc(item["word"])}</span>'
        )

    helper_html = (
        f'<div class="kt03-helper kt-diacritic-safe" id="kt03Helper">{esc(kicker)}</div>'
        if kicker
        else ""
    )
    pill_html = _kt_optional_pill_html(props)

    css = _kt_shared_css(pal, width, align, theme=theme_mode, sec_px=secondary_text_px(props)) + f"""
    .kt03-helper {{
      font-size: {helper_px}px;
      font-weight: {"600" if is_light else "500"};
      color: {primary_ink};
      margin-bottom: -0.28em;
      text-shadow: {helper_shadow};
    }}

    .kt03-row {{
      display: flex;
      flex-wrap: wrap;
      align-items: baseline;
      justify-content: {"flex-start" if align == "left" else ("flex-end" if align == "right" else "center")};
      column-gap: {KT03_COLUMN_GAP_EM}em;
      row-gap: 0.06em;
      font-size: {word_px}px;
      line-height: 1.08;
      letter-spacing: -0.036em;
    }}

    .kt03-word {{
      display: inline-block;
      margin: -0.26em -{KT03_WORD_MARGIN_X_EM}em;
      will-change: transform, opacity, filter;
    }}
    """

    body = f"""
    <div class="kt-rig" id="ktRig">
      {helper_html}
      <div class="kt03-row">{"".join(words_spans)}</div>
      {pill_html}
    </div>
    """

    last_trig = max((x["at_s"] for x in wt_list), default=0.3)
    js = f"""
    const WORDS_META = {json.dumps(wt_list, ensure_ascii=False)};
    const KICK_AT = {kicker_at_s};
    const LAST_TRIG = {last_trig};
    const EXIT_DUR = {exit_dur_s};
    const IS_LIGHT = {json.dumps(is_light)};
    const BASE_SH = {json.dumps(hero_shadow)};

    window.__setFrame = function(frameIdx, totalFrames, fps) {{
      const safeFps = Math.max(1, Number(fps) || 60);
      const clipDurSec = totalFrames <= 1 ? 0 : totalFrames / safeFps;
      const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, LAST_TRIG + 0.8);

      const rig = document.getElementById("ktRig");
      if (rig) {{
        rig.style.opacity = "1";
        rig.style.transform = "";
        rig.style.filter = "none";
      }}

      const helper = document.getElementById("kt03Helper");
      if (helper) {{
        const pK = timeProgress(tSec, KICK_AT, 0.22, velvetC2);
        helper.style.opacity = String(pK.toFixed(4));
        helper.style.transform = `translate3d(0, ${{((1 - pK) * 16).toFixed(2)}}px, 0)`;
      }}

      for (let i = 0; i < WORDS_META.length; i++) {{
        const m = WORDS_META[i];
        const el = document.getElementById("kt03Word" + i);
        if (!el) continue;
        const p = timeProgress(tSec, m.at_s, 0.26, player3Snap);
        const uGlow = Math.max(0, (tSec - m.at_s) / 0.54);
        const hPulse = halationPulse(uGlow);
        const blurPx = (1 - p) * m.blur_px;
        const dx = (i - (WORDS_META.length - 1) / 2) * -10 * (1 - p);
        const dy = (1 - p) * 24;
        const sc = (0.88 + 0.12 * p) * (m.scale || 1.0);
        el.style.opacity = String((p > 0 ? Math.min(1, p * 1.35) : 0).toFixed(4));
        el.style.transform = `translate3d(${{dx.toFixed(2)}}px, ${{dy.toFixed(2)}}px, 0) scale(${{sc.toFixed(4)}})`;
        el.style.filter = blurPx > 0.08 ? `blur(${{blurPx.toFixed(2)}}px)` : "none";
        el.style.textShadow = IS_LIGHT
          ? BASE_SH
          : (m.is_jewel
              ? `0 0 ${{(18 * hPulse).toFixed(1)}}px ${{m.glow}}, 0 0 ${{(42 * hPulse).toFixed(1)}}px ${{m.glow}}, ${{BASE_SH}}`
              : `0 0 ${{(10 * hPulse).toFixed(1)}}px rgba(255,255,255,0.22), ${{BASE_SH}}`);
      }}

      applyOptionalPillEntrance(tSec, {float(props.get("badge_at_s", last_trig + 0.18))}, 0.22);

      if (rig) {{
        applyHoldMicroFloat(rig, tSec, LAST_TRIG + 0.26, 4.5, 0.024);
        if (totalFrames > 1) applyCleanExit(rig, tSec, clipDurSec, EXIT_DUR);
      }}
    }};
    window.__setFrame(1, 1, 60);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme=theme_mode)


# 4. `kt04_ghost_to_focus_stack` (`SIL_GHOST_STACK`, default 1080x520)
def _build_kt04_ghost_to_focus_stack(props: dict[str, Any], width: int, height: int) -> str:
    theme_mode, is_light, primary_ink, hero_shadow, helper_shadow = _kt_theme_tokens(props)
    pal = resolve_jewel_palette(props.get("jewel_accent") or props.get("accent") or "ice_cyan", theme=theme_mode)
    align = nfc(props.get("align", "center")).lower()
    setup_text = _prop_or_demo("kt04_ghost_to_focus_stack", props, ("setup_text", "kicker"), "tưởng chỉ cần nét căng", required=False)
    main_text = _prop_or_demo("kt04_ghost_to_focus_stack", props, "main_text", "chiều sâu quang học")
    accent_text = nfc(props.get("accent_text", "")).strip()

    hero_size = int(props.get("main_size") or _auto_typo_px(main_text, width, min_px=72, max_px=98, char_factor=0.57))
    if len(main_text) <= 22:  # v7.9.0: widest bokeh frame (blur 16, scale 1.08, letter-spacing 0.08 em) + word-spacing guard fits
        hero_size = ws_fit_px(main_text, hero_size, [((1 - p) * 16.0, 1.08 - 0.08 * p, 0.08 * (1 - p) - 0.038 * p)
                                                     for p in KT_ENTRANCE_P if min(1.0, 1.25 * p) >= 0.15], kt_line_max_w(width, hero_size))
    setup_size = int(props.get("setup_size") or secondary_text_px(props))
    acc_size = int(props.get("accent_size") or max(secondary_text_px(props), round(hero_size * 0.76)))

    kicker_at_s = float(props.get("kicker_at_s", 0.02))
    main_at_s = float(props.get("main_at_s", 0.34))
    accent_at_s = float(props.get("accent_at_s", main_at_s + 0.24))
    exit_dur_s = float(props.get("exit_dur_s", 0.14))

    accent_html = ""
    if accent_text:
        accent_html = (
            f'<div class="kt04-accent kt-diacritic-safe" id="kt04Accent">'
            f'{render_swash_hybrid_html_py(accent_text)}</div>'
        )
    pill_html = _kt_optional_pill_html(props)

    css = _kt_shared_css(pal, width, align, theme=theme_mode, sec_px=secondary_text_px(props)) + f"""
    .kt04-setup {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 600;
      font-size: {setup_size}px;
      line-height: 1.16;
      letter-spacing: -0.015em;
      color: {primary_ink};
      margin-bottom: -0.34em;
      text-shadow: {helper_shadow};
      will-change: transform, opacity, filter;
    }}

    .kt04-hero {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 800;
      font-size: {hero_size}px;
      line-height: 1.08;
      color: {pal["hex"]};
      white-space: {"nowrap" if len(main_text) <= 22 else "normal"};
      will-change: transform, opacity, filter, letter-spacing;
    }}

    .kt04-accent {{
      font-size: {acc_size}px;
      line-height: 1.14;
      color: {primary_ink};
      margin-top: -0.46em;
      text-shadow: {hero_shadow};
      will-change: transform, opacity, -webkit-mask-image;
    }}
    """

    body = f"""
    <div class="kt-rig" id="ktRig">
      <div class="kt04-setup kt-diacritic-safe" id="kt04Setup"{ws_nat0_attr(setup_text, weight=600)}>{esc(setup_text)}</div>
      <div class="kt04-hero kt-diacritic-safe" id="kt04Hero"{ws_nat0_attr(main_text, weight=800)}>{esc(main_text)}</div>
      {accent_html}
      {pill_html}
    </div>
    """

    js = f"""
    const KICK_AT = {kicker_at_s};
    const MAIN_AT = {main_at_s};
    const ACC_AT = {accent_at_s};
    const EXIT_DUR = {exit_dur_s};
    const GLOW_IN = {json.dumps(pal["glow_inner"])};
    const GLOW_OUT = {json.dumps(pal["glow_outer"])};
    const IS_LIGHT = {json.dumps(is_light)};
    const BASE_SH = {json.dumps(hero_shadow)};

    window.__setFrame = function(frameIdx, totalFrames, fps) {{
      const safeFps = Math.max(1, Number(fps) || 60);
      const clipDurSec = totalFrames <= 1 ? 0 : totalFrames / safeFps;
      const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, ACC_AT + 0.8);

      const rig = document.getElementById("ktRig");
      if (rig) {{
        rig.style.opacity = "1";
        rig.style.transform = "";
        rig.style.filter = "none";
      }}

      const pInSetup = timeProgress(tSec, KICK_AT, 0.22, velvetC2);
      const pRecede = timeProgress(tSec, MAIN_AT, 0.30, velvetC2);

      const setup = document.getElementById("kt04Setup");
      if (setup) {{
        const op = pInSetup * (1.0 - (IS_LIGHT ? 0.48 : 0.72) * pRecede);
        const bl = (IS_LIGHT ? 2.4 : 4.5) * pRecede;
        const sc = (0.96 + 0.04 * pInSetup) * (1.0 - 0.06 * pRecede); // -> 0.94
        const dy = (1 - pInSetup) * 18 - 10 * pRecede;
        setup.style.opacity = String(op.toFixed(4));
        setup.style.transform = `translate3d(0, ${{dy.toFixed(2)}}px, 0) scale(${{sc.toFixed(4)}})`;
        setup.style.filter = bl > 0.05 ? `blur(${{bl.toFixed(2)}}px)` : "none";
      }}

      const hero = document.getElementById("kt04Hero");
      if (hero) {{
        const pH = timeProgress(tSec, MAIN_AT, 0.34, velvetC2);
        const uGlow = Math.max(0, (tSec - MAIN_AT) / 0.54);
        const hPulse = halationPulse(uGlow);
        const bokehBlur = (1 - pH) * 16.0;
        const lsEm = 0.08 * (1 - pH) + (-0.038) * pH;
        const scH = 1.08 - 0.08 * pH;
        hero.style.opacity = String((pH > 0 ? Math.min(1, pH * 1.25) : 0).toFixed(4));
        hero.style.letterSpacing = `${{lsEm.toFixed(4)}}em`;
        hero.style.transform = `scale(${{scH.toFixed(4)}})`;
        hero.style.filter = bokehBlur > 0.08 ? `blur(${{bokehBlur.toFixed(2)}}px)` : "none";
        hero.style.textShadow = IS_LIGHT
          ? BASE_SH
          : (`0 0 ${{(16 * hPulse).toFixed(1)}}px ${{GLOW_IN}}, ` +
             `0 0 ${{(38 * hPulse).toFixed(1)}}px ${{GLOW_OUT}}, ` +
             BASE_SH);
      }}

      const acc = document.getElementById("kt04Accent");
      if (acc) {{
        const pA = timeProgress(tSec, ACC_AT, 0.30, velvetC2);
        const s1 = Math.max(0, pA * 126 - 26);
        const s2 = Math.min(100, pA * 126);
        const msk = `linear-gradient(90deg, rgba(0,0,0,1) ${{s1.toFixed(1)}}%, rgba(0,0,0,0) ${{s2.toFixed(1)}}%)`;
        acc.style.opacity = String(pA.toFixed(4));
        acc.style.webkitMaskImage = msk;
        acc.style.maskImage = msk;
        acc.style.transform = `translate3d(0, ${{((1 - pA) * 12).toFixed(2)}}px, 0)`;
      }}

      applyOptionalPillEntrance(tSec, {float(props.get("badge_at_s", (accent_at_s if accent_text else main_at_s) + 0.16))}, 0.22);

      if (rig) {{
        applyHoldMicroFloat(rig, tSec, MAIN_AT + 0.34, 4.5, 0.024);
        if (totalFrames > 1) applyCleanExit(rig, tSec, clipDurSec, EXIT_DUR);
      }}
    }};
    window.__setFrame(1, 1, 60);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme=theme_mode)


# 5. `kt05_wall_spatial_counterpoint` (`SIL_WALL_HOP`, default 1080x540)
def _normalize_kt05_left_clauses(
    props: dict[str, Any],
    left_text: str,
    kicker_at_s: float,
    turn_at_s: float,
) -> tuple[list[dict[str, Any]], float]:
    """
    Normalizes left-side setup clauses + right-sub accent timestamp so `kt05` NEVER flashes
    a long multi-word sentence as a single simultaneous lump.
    """
    raw_trigs = props.get("left_clauses") or props.get("syllable_triggers")
    clauses: list[dict[str, Any]] = []
    inferred_acc_at: float | None = None

    if isinstance(raw_trigs, list) and raw_trigs:
        for item in raw_trigs:
            if not isinstance(item, dict):
                continue
            tok = nfc(item.get("token") or item.get("text") or item.get("word") or "").strip()
            if not tok:
                continue
            t_at = float(item.get("at_s", kicker_at_s))
            if t_at < turn_at_s - 0.05:
                clauses.append({"text": tok, "at_s": round(t_at, 4)})
            elif t_at > turn_at_s + 0.08 and inferred_acc_at is None:
                inferred_acc_at = round(t_at, 4)

    if not clauses:
        words = left_text.split()
        if len(words) >= 4:
            # Auto-chunk into 2–3 natural spoken phrases staggered before `turn_at_s`
            n_chunks = 3 if len(words) >= 7 else 2
            chunk_sz = max(2, (len(words) + n_chunks - 1) // n_chunks)
            chunks = [" ".join(words[i : i + chunk_sz]) for i in range(0, len(words), chunk_sz)]
            span = max(0.24, (turn_at_s - 0.34) - kicker_at_s)
            step = span / max(1, len(chunks) - 1) if len(chunks) > 1 else 0.0
            for idx_c, ch_txt in enumerate(chunks):
                clauses.append({"text": ch_txt, "at_s": round(kicker_at_s + idx_c * step, 4)})
        elif left_text:
            clauses.append({"text": left_text, "at_s": round(kicker_at_s, 4)})

    acc_at_s = float(
        props.get(
            "accent_at_s",
            inferred_acc_at if inferred_acc_at is not None else (turn_at_s + 0.32),
        )
    )
    return clauses, acc_at_s


def _resolve_kt05_texts(props: dict[str, Any]) -> dict[str, Any]:
    """Single source of the `kt05` texts and clause timing, shared by the builder and `_extract_plain_hero_text`."""
    tpl = "kt05_wall_spatial_counterpoint"
    is_wall_hop = nfc(props.get("mode", "left_right_counter")).lower() == "wall_hop"
    left_text = _prop_or_demo(tpl, props, ("left_text", "setup_text", "kicker"), "chỉ một" if is_wall_hop else "ánh sáng phẳng", required=False)
    right_text = _prop_or_demo(tpl, props, ("right_text", "main_text"), "điểm chạm sáng" if is_wall_hop else "tách khối thật")
    accent_text = nfc(props.get("accent_text", "")).strip()
    kicker_at_s = float(props.get("kicker_at_s", 0.02))
    turn_at_s = float(props.get("turn_at_s", props.get("main_at_s", 0.34 if not is_wall_hop else 0.24)))
    left_clauses, accent_at_s = _normalize_kt05_left_clauses(props, left_text, kicker_at_s, turn_at_s)
    return {
        "is_wall_hop": is_wall_hop, "left_text": left_text, "right_text": right_text, "accent_text": accent_text,
        "kicker_at_s": kicker_at_s, "turn_at_s": turn_at_s, "left_clauses": left_clauses, "accent_at_s": accent_at_s,
    }


def _build_kt05_wall_spatial_counterpoint(props: dict[str, Any], width: int, height: int) -> str:
    theme_mode, is_light, primary_ink, hero_shadow, _helper_shadow = _kt_theme_tokens(props)
    pal = resolve_jewel_palette(props.get("jewel_accent") or props.get("accent") or "crimson", theme=theme_mode)
    k5 = _resolve_kt05_texts(props)
    is_wall_hop, right_text, accent_text = k5["is_wall_hop"], k5["right_text"], k5["accent_text"]
    kicker_at_s, turn_at_s, left_clauses, accent_at_s = k5["kicker_at_s"], k5["turn_at_s"], k5["left_clauses"], k5["accent_at_s"]
    exit_dur_s = float(props.get("exit_dur_s", 0.14))

    left_px = int(props.get("left_size") or secondary_text_px(props))
    right_px = int(props.get("main_size") or 84)  # v7.9.0: the counterpoint hero stays above the 70 px secondary side (was 64)

    left_w = 500 if is_wall_hop else 700
    left_clauses_html = "\n".join(
        f'<div class="kt05-left-clause kt-diacritic-safe" id="kt05LeftClause_{idx_c}"{ws_nat0_attr(c_item["text"], weight=left_w)}>'
        f'{esc(c_item["text"])}</div>'
        for idx_c, c_item in enumerate(left_clauses)
    )
    accent_sub_html = (
        f'<div class="kt05-right-sub kt-diacritic-safe" id="kt05RightSub">{render_swash_hybrid_html_py(accent_text)}</div>'
        if accent_text
        else ""
    )

    css = _kt_shared_css(pal, width, "center", theme=theme_mode, sec_px=secondary_text_px(props)) + f"""
    .kt05-canvas {{
      position: relative;
      width: {width}px;
      height: {height}px;
    }}

    .kt05-left-node {{
      position: absolute;
      left: {"24%" if is_wall_hop else "28%"};
      top: {"33%" if is_wall_hop else "48%"};
      transform: translate(-50%, -50%);
      max-width: {int(width * 0.45)}px;
      width: max-content;
      display: flex;
      flex-direction: column;
      align-items: {"flex-start" if is_wall_hop else "center"};
      gap: 4px;
      text-align: {"left" if is_wall_hop else "center"};
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: {"500" if is_wall_hop else "700"};
      font-size: {left_px}px;
      line-height: 1.15;
      letter-spacing: -0.02em;
      color: {primary_ink};
      text-shadow: {hero_shadow};
      will-change: transform, opacity, filter;
    }}

    .kt05-left-clause {{
      opacity: 0;
      white-space: nowrap;
      will-change: transform, opacity, filter;
    }}

    .kt05-right-node {{
      position: absolute;
      left: {"64%" if is_wall_hop else "72%"};
      top: {"62%" if is_wall_hop else "50%"};
      transform: translate(-50%, -50%);
      max-width: {int(width * 0.54 if is_wall_hop else width * 0.46)}px;
      width: max-content;
      text-align: {"left" if is_wall_hop else "center"};
      display: flex;
      flex-direction: column;
      align-items: {"flex-start" if is_wall_hop else "center"};
      will-change: transform, opacity, filter;
    }}

    .kt05-right-main {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 800;
      font-size: {right_px}px;
      line-height: 1.06;
      letter-spacing: -0.038em;
      color: {pal["hex"]};
      will-change: transform, opacity, filter;
    }}

    .kt05-right-sub {{
      font-size: {secondary_text_px(props)}px;
      color: {primary_ink};
      text-shadow: {hero_shadow};
      margin-top: -0.42em;
      will-change: transform, opacity, -webkit-mask-image;
    }}
    """

    body = f"""
    <div class="kt05-canvas" id="ktRig">
      <div class="kt05-left-node" id="kt05Left">
        {left_clauses_html}
      </div>
      <div class="kt05-right-node" id="kt05Right">
        <div class="kt05-right-main kt-diacritic-safe" id="kt05RightMain"{ws_nat0_attr(right_text, weight=800)}>{esc(right_text)}</div>
        {accent_sub_html}
      </div>
    </div>
    """

    js = f"""
    const IS_WALL_HOP = {json.dumps(is_wall_hop)};
    const LEFT_CLAUSES = {json.dumps(left_clauses, ensure_ascii=False)};
    const KICK_AT = {kicker_at_s};
    const TURN_AT = {turn_at_s};
    const ACC_AT = {accent_at_s};
    const EXIT_DUR = {exit_dur_s};
    const GLOW_IN = {json.dumps(pal["glow_inner"])};
    const GLOW_OUT = {json.dumps(pal["glow_outer"])};
    const IS_LIGHT = {json.dumps(is_light)};
    const BASE_SH = {json.dumps(hero_shadow)};

    window.__setFrame = function(frameIdx, totalFrames, fps) {{
      const safeFps = Math.max(1, Number(fps) || 60);
      const clipDurSec = totalFrames <= 1 ? 0 : totalFrames / safeFps;
      const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, Math.max(TURN_AT, ACC_AT) + 0.55);

      const rig = document.getElementById("ktRig");
      if (rig) {{
        rig.style.opacity = "1";
        rig.style.transform = "";
        rig.style.filter = "none";
      }}

      const pTurn = timeProgress(tSec, TURN_AT, 0.28, player3Snap);
      const dimFactor = IS_WALL_HOP ? (1.0 - 0.22 * pTurn) : (1.0 - 0.52 * pTurn);

      const leftEl = document.getElementById("kt05Left");
      if (leftEl) {{
        const scRecede = 1.0 - 0.04 * pTurn;
        leftEl.style.opacity = String(dimFactor.toFixed(4));
        leftEl.style.transform = `translate(-50%, -50%) scale(${{scRecede.toFixed(4)}})`;
        leftEl.style.filter = (!IS_WALL_HOP && pTurn > 0.05) ? `blur(${{(1.2 * pTurn).toFixed(2)}}px)` : "none";
      }}

      for (let i = 0; i < LEFT_CLAUSES.length; i++) {{
        const cEl = document.getElementById("kt05LeftClause_" + i);
        if (!cEl) continue;
        const pC = timeProgress(tSec, LEFT_CLAUSES[i].at_s, 0.22, player3Snap);
        const blC = (1.0 - pC) * 7.5;
        const scC = 0.91 + 0.09 * pC;
        const dxC = (1.0 - pC) * -18.0;
        const dyC = (1.0 - pC) * 14.0;
        cEl.style.opacity = String((pC > 0 ? Math.min(1.0, pC * 1.25) : 0.0).toFixed(4));
        cEl.style.transform = `translate3d(${{dxC.toFixed(2)}}px, ${{dyC.toFixed(2)}}px, 0) scale(${{scC.toFixed(4)}})`;
        cEl.style.filter = blC > 0.08 ? `blur(${{blC.toFixed(2)}}px)` : "none";
      }}

      const rightEl = document.getElementById("kt05Right");
      const rightMain = document.getElementById("kt05RightMain");
      const rightSub = document.getElementById("kt05RightSub");
      if (rightEl) {{
        rightEl.style.opacity = String((pTurn > 0 ? 1.0 : 0.0).toFixed(4));
        rightEl.style.transform = "translate(-50%, -50%)";
      }}
      if (rightMain) {{
        const uGlow = Math.max(0, (tSec - TURN_AT) / 0.54);
        const hPulse = halationPulse(uGlow);
        const blurR = (1 - pTurn) * 10.0;
        rightMain.style.opacity = String((pTurn > 0 ? Math.min(1, pTurn * 1.35) : 0).toFixed(4));
        rightMain.style.transform =
          `translate3d(${{((1 - pTurn) * 24).toFixed(2)}}px, ${{((1 - pTurn) * 20).toFixed(2)}}px, 0) scale(${{(0.90 + 0.10 * pTurn).toFixed(4)}})`;
        rightMain.style.filter = blurR > 0.08 ? `blur(${{blurR.toFixed(2)}}px)` : "none";
        rightMain.style.textShadow = IS_LIGHT
          ? BASE_SH
          : (`0 0 ${{(16 * hPulse).toFixed(1)}}px ${{GLOW_IN}}, ` +
             `0 0 ${{(40 * hPulse).toFixed(1)}}px ${{GLOW_OUT}}, ` +
             BASE_SH);
      }}
      if (rightSub) {{
        const pSub = timeProgress(tSec, ACC_AT, 0.26, velvetC2);
        const s1 = Math.max(0, pSub * 126 - 26);
        const s2 = Math.min(100, pSub * 126);
        const msk = `linear-gradient(90deg, rgba(0,0,0,1) ${{s1.toFixed(1)}}%, rgba(0,0,0,0) ${{s2.toFixed(1)}}%)`;
        rightSub.style.opacity = String(pSub.toFixed(4));
        rightSub.style.webkitMaskImage = msk;
        rightSub.style.maskImage = msk;
        rightSub.style.transform = `translate3d(0, ${{((1 - pSub) * 12).toFixed(2)}}px, 0)`;
      }}

      if (rig) {{
        applyHoldMicroFloat(rig, tSec, Math.max(TURN_AT, ACC_AT) + 0.28, 4.5, 0.024);
        if (totalFrames > 1) applyCleanExit(rig, tSec, clipDurSec, EXIT_DUR);
      }}
    }};
    window.__setFrame(1, 1, 60);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme=theme_mode)


# 6. `kt06_bridge_anchor_live_swap` (`SIL_BRIDGE_SWAP`, default 1080x440)
def _normalize_kt06_swaps(props: dict[str, Any], default_accent: str, *, theme: str = "dark") -> list[dict[str, Any]]:
    is_light = nfc(theme).strip().lower() == "light"
    primary_ink = "#14171F" if is_light else "#FAFAFA"
    raw_swaps = props.get("swap_words")
    if not isinstance(raw_swaps, list) or not raw_swaps:
        tpl6 = "kt06_bridge_anchor_live_swap"
        w1 = _prop_or_demo(tpl6, props, "main_text", "màu da thật")
        w2 = _prop_or_demo(tpl6, props, "accent_text", "ánh mắt sống", required=False)
        raw_swaps = [{"text": w1, "at_s": float(props.get("main_at_s", 0.05)), "hue": default_accent, "italic": False}]
        if w2:
            raw_swaps.append({"text": w2, "at_s": float(props.get("swap_at_s", 0.42)), "hue": "emerald", "italic": True})

    out: list[dict[str, Any]] = []
    for idx, raw_item in enumerate(raw_swaps):
        item = {"text": raw_item} if isinstance(raw_item, str) else raw_item
        if isinstance(item, dict):
            txt = nfc(item.get("text") or item.get("word") or "").strip()
            if not txt:
                continue
            hue_raw = nfc(item.get("hue") or default_accent).strip()
            if hue_raw.lower() in ("white", "#fafafa", "#ffffff", "#f8fafc"):
                out.append(
                    {
                        "text": txt,
                        "at_s": float(item.get("at_s", 0.05 + idx * 0.38)),
                        "hex": primary_ink,
                        "glow": "rgba(15, 23, 42, 0.12)" if is_light else "rgba(255, 255, 255, 0.26)",
                        "italic": bool(item.get("italic", False)),
                    }
                )
            else:
                pal = resolve_jewel_palette(hue_raw, theme=theme)
                out.append(
                    {
                        "text": txt,
                        "at_s": float(item.get("at_s", 0.05 + idx * 0.38)),
                        "hex": pal["hex"],
                        "glow": pal["glow_outer"],
                        "italic": bool(item.get("italic", False)),
                    }
                )
    if not out:
        raise ValueError("kt06_bridge_anchor_live_swap: swap_words has no usable text")
    return out


def _build_kt06_bridge_anchor_live_swap(props: dict[str, Any], width: int, height: int) -> str:
    theme_mode, is_light, primary_ink, hero_shadow, _helper_shadow = _kt_theme_tokens(props)
    default_accent = nfc(props.get("jewel_accent") or props.get("accent") or "gold")
    pal = resolve_jewel_palette(default_accent, theme=theme_mode)
    anchor_text = _prop_or_demo("kt06_bridge_anchor_live_swap", props, ("anchor_text", "kicker"), "giữ trọn", required=False)
    swaps = _normalize_kt06_swaps(props, default_accent, theme=theme_mode)
    anchor_at_s = float(props.get("anchor_at_s", 0.02))
    exit_dur_s = float(props.get("exit_dur_s", 0.14))

    longest_swap = max((s["text"] for s in swaps), key=len)
    combined = f"{anchor_text} {longest_swap}"
    font_px = int(props.get("main_size") or _auto_typo_px(combined, width, min_px=MIN_OVERLAY_FONT_PX, max_px=90, char_factor=0.58))

    swap_nodes_html = []
    svg_filters_html = []
    for idx, sw in enumerate(swaps):
        fam = "'Playfair Display', 'Be Vietnam Pro', serif" if sw["italic"] else "'Be Vietnam Pro', sans-serif"
        fst = "italic" if sw["italic"] else "normal"
        fw = "700" if sw["italic"] else "800"
        svg_filters_html.append(
            f'<filter id="kt06VBlur{idx}" x="-20%" y="-45%" width="140%" height="190%">'
            f'<feGaussianBlur id="kt06BlurNode{idx}" in="SourceGraphic" stdDeviation="0 0" /></filter>'
        )
        swap_nodes_html.append(
            f'<div class="kt06-swap-item kt-diacritic-safe" id="kt06Swap{idx}"'
            f'{ws_nat0_attr(sw["text"], family="Playfair Display" if sw["italic"] else "Be Vietnam Pro", weight=int(fw), italic=sw["italic"])} '
            f'style="font-family:{fam};font-style:{fst};font-weight:{fw};color:{sw["hex"]};filter:url(#kt06VBlur{idx});">'
            f'{esc(sw["text"])}</div>'
        )

    # Reserve exact slot width in ch/px based on longest swap word
    slot_min_w = max(180, int(len(longest_swap) * font_px * 0.56))

    css = _kt_shared_css(pal, width, "center", theme=theme_mode, sec_px=secondary_text_px(props)) + f"""
    .kt06-bridge-line {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 0.24em;
      font-size: {font_px}px;
      line-height: 1.12;
      letter-spacing: -0.035em;
    }}

    .kt06-anchor {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 800;
      color: {primary_ink};
      margin: -0.24em -0.18em;
      text-shadow: {hero_shadow};
      will-change: transform, opacity;
    }}

    .kt06-reel-slot {{
      position: relative;
      display: inline-grid;
      align-items: center;
      justify-items: start;
      min-width: {slot_min_w}px;
    }}

    .kt06-swap-item {{
      grid-area: 1 / 1;
      white-space: nowrap;
      margin: -0.24em -0.18em;
      will-change: transform, opacity;
    }}
    """

    body = f"""
    <svg width="0" height="0" style="position:absolute;pointer-events:none;" aria-hidden="true">
      <defs>{"".join(svg_filters_html)}</defs>
    </svg>
    <div class="kt-rig" id="ktRig">
      <div class="kt06-bridge-line">
        <span class="kt06-anchor kt-diacritic-safe" id="kt06Anchor"{ws_nat0_attr(anchor_text, weight=800)}>{esc(anchor_text)}</span>
        <span class="kt06-reel-slot">{"".join(swap_nodes_html)}</span>
      </div>
      {_kt_optional_pill_html(props)}
    </div>
    """

    last_swap_s = max((s["at_s"] for s in swaps), default=0.4)
    js = f"""
    const SWAPS = {json.dumps(swaps, ensure_ascii=False)};
    const ANCHOR_AT = {anchor_at_s};
    const LAST_SWAP_AT = {last_swap_s};
    const EXIT_DUR = {exit_dur_s};
    const IS_LIGHT = {json.dumps(is_light)};
    const BASE_SH = {json.dumps(hero_shadow)};

    window.__setFrame = function(frameIdx, totalFrames, fps) {{
      const safeFps = Math.max(1, Number(fps) || 60);
      const clipDurSec = totalFrames <= 1 ? 0 : totalFrames / safeFps;
      const reelDurSec = 8 / safeFps; // Exact 8f vertical Gaussian blur-push reel!
      const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, LAST_SWAP_AT + 0.6);

      const rig = document.getElementById("ktRig");
      if (rig) {{
        rig.style.opacity = "1";
        rig.style.transform = "";
        rig.style.filter = "none";
      }}

      const anchor = document.getElementById("kt06Anchor");
      if (anchor) {{
        const pA = timeProgress(tSec, ANCHOR_AT, 0.22, player3Snap);
        anchor.style.opacity = String(pA.toFixed(4));
        anchor.style.transform = `translate3d(${{((1 - pA) * -18).toFixed(2)}}px, 0, 0)`;
      }}

      for (let i = 0; i < SWAPS.length; i++) {{
        const cur = SWAPS[i];
        const next = i + 1 < SWAPS.length ? SWAPS[i + 1] : null;
        const el = document.getElementById("kt06Swap" + i);
        const blurNode = document.getElementById("kt06BlurNode" + i);
        if (!el) continue;

        const pIn = timeProgress(tSec, cur.at_s, reelDurSec, player3Snap);
        const rawOut = next ? Math.max(0, Math.min(1, (tSec - next.at_s) / reelDurSec)) : 0;
        const pOut = next ? (rawOut >= 0.92 ? 1.0 : Math.min(1.0, velvetC2(rawOut / 0.92))) : 0;

        const op = pIn * (1 - pOut);
        const dy = (1 - pIn) * 46 - pOut * 46;
        const vBlur = (1 - pIn) * 9.5 + pOut * 9.5;
        const uGlow = Math.max(0, (tSec - cur.at_s) / 0.52);
        const hPulse = halationPulse(uGlow);

        if (op <= 0.004) {{
          el.style.opacity = "0";
          el.style.visibility = "hidden";
          el.style.textShadow = "none";
          if (blurNode) blurNode.setAttribute("stdDeviation", "0 0");
        }} else {{
          el.style.opacity = String(op.toFixed(4));
          el.style.visibility = "visible";
          el.style.transform = `translate3d(0, ${{dy.toFixed(2)}}px, 0)`;
          el.style.textShadow = IS_LIGHT
            ? BASE_SH
            : (`0 0 ${{(16 * hPulse).toFixed(1)}}px ${{cur.glow}}, ` +
               `0 0 ${{(36 * hPulse).toFixed(1)}}px ${{cur.glow}}, ` +
               BASE_SH);
          if (blurNode) {{
            blurNode.setAttribute("stdDeviation", `0 ${{vBlur.toFixed(2)}}`);
          }}
        }}
      }}

      applyOptionalPillEntrance(tSec, {float(props.get("badge_at_s", last_swap_s + 0.16))}, 0.22);

      if (rig) {{
        applyHoldMicroFloat(rig, tSec, LAST_SWAP_AT + 0.16, 4.5, 0.024);
        if (totalFrames > 1) applyCleanExit(rig, tSec, clipDurSec, EXIT_DUR);
      }}
    }};
    window.__setFrame(1, 1, 60);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme=theme_mode)


# 7. `kt07_telescoping_char_rollout` (`SIL_CHAR_ACCORDION`, default 1080x440)
def _build_kt07_telescoping_char_rollout(props: dict[str, Any], width: int, height: int) -> str:
    theme_mode, is_light, primary_ink, hero_shadow, helper_shadow = _kt_theme_tokens(props)
    pal = resolve_jewel_palette(props.get("jewel_accent") or props.get("accent") or "gold", theme=theme_mode)
    align = nfc(props.get("align", "center")).lower()
    kicker = nfc(props.get("kicker", "")).strip()
    main_text = _prop_or_demo("kt07_telescoping_char_rollout", props, "main_text", "độ nét điện ảnh")
    accent_text = nfc(props.get("accent_text", "")).strip()

    hero_px = int(props.get("main_size") or _auto_typo_px(main_text, width, min_px=68, max_px=98, char_factor=0.56))
    # v7.9.0 word-spacing guard: a space widens by the slide (<= KT07_SLIDE_PX) its next character still travels; the widest frame
    # (one space at its peak) must fit the plate, and the resting gap is measured with the fixed space box.
    face07 = css_face_file("Be Vietnam Pro", 800)
    kt07_nat = (_mg().natural_word_gap_em(main_text, face07, -0.034, space_em=KT07_SPACE_EM) if face07 else None)
    hero_lines = [main_text]
    if kt07_nat is not None and not props.get("main_size"):
        from PIL import ImageFont

        def _kt07_w(line: str, px: int, _first: bool) -> float:
            rest_w = ImageFont.truetype(str(face07), px).getlength(line.replace(" ", "")) + px * (
                line.count(" ") * KT07_SPACE_EM - 0.034 * len(line.replace(" ", "")) + 0.5)
            return rest_w + (_mg().entrance_word_spacing_em(0.0, 1.0, px, kt07_nat, shift_px=KT07_SLIDE_PX) * px if " " in line else 0.0)
        # one line down to the 64 px floor; v7.9.0 repair: a line that still does not fit wraps into fixed balanced lines
        hero_px, hero_lines = ws_fit_lines(main_text, hero_px, [(0.0, 1.0, 0.0)], width - 2 * KT_PLATE_MARGIN_PX,
                                           one_line_min_px=MIN_OVERLAY_FONT_PX, measure=_kt07_w)
    acc_px = int(props.get("accent_size") or max(secondary_text_px(props), round(hero_px * 0.72)))
    helper_px = int(props.get("kicker_size") or secondary_text_px(props))

    kicker_at_s = float(props.get("kicker_at_s", 0.02))
    main_at_s = float(props.get("main_at_s", 0.06 if kicker else 0.02))
    stagger_char_s = float(props.get("char_stagger_s", 0.026))  # Exact 26ms/char!
    est_roll_end = main_at_s + max(1, len(main_text)) * stagger_char_s
    accent_at_s = float(props.get("accent_at_s", est_roll_end + 0.10))
    badge_at_s = float(props.get("badge_at_s", (accent_at_s if accent_text else est_roll_end) + 0.12))
    exit_dur_s = float(props.get("exit_dur_s", 0.14))

    helper_html = f'<div class="kt07-helper kt-diacritic-safe" id="kt07Helper">{esc(kicker)}</div>' if kicker else ""
    accent_html = (
        f'<div class="kt07-accent kt-diacritic-safe" id="kt07Accent">{render_swash_hybrid_html_py(accent_text)}</div>'
        if accent_text
        else ""
    )
    acc_sh = hero_shadow if is_light else f"0 0 18px {pal['glow_inner']}, 0 0 38px {pal['glow_outer']}, {hero_shadow}"
    kt07_nat_attr = (' data-ws-space-nat="%.3f"' % (math.floor((kt07_nat - WS_NAT_MARGIN_EM) * 1000) / 1000)) if kt07_nat is not None else ""

    css = _kt_shared_css(pal, width, align, theme=theme_mode, sec_px=secondary_text_px(props)) + f"""
    .kt07-helper {{
      font-size: {helper_px}px;
      font-weight: {"600" if is_light else "500"};
      color: {primary_ink};
      text-shadow: {helper_shadow};
      margin-bottom: -0.32em;
    }}

    .kt07-line {{
      display: inline-flex;
      flex-wrap: nowrap;
      align-items: baseline;
      justify-content: center;
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 800;
      font-size: {hero_px}px;
      line-height: 1.12;
      letter-spacing: -0.034em;
      padding: 0.32em 0.25em;
    }}

    .kt07-line + .kt07-line {{
      margin-top: -0.56em;
    }}

    .kt07-char {{
      display: inline-block;
      padding: 0.32em 0.16em;
      margin: -0.32em -0.16em;
      -webkit-text-stroke: 0px transparent;
      will-change: transform, opacity, color, text-shadow;
    }}

    .kt07-space {{
      display: inline-block;
      width: {KT07_SPACE_EM}em;
      flex-shrink: 0;
    }}

    .kt07-char {{
      flex-shrink: 0;
    }}

    .kt07-accent {{
      font-size: {acc_px}px;
      color: {pal["hex"]};
      margin-top: -0.52em;
      text-shadow: {acc_sh};
    }}
    """

    body = f"""
    <div class="kt-rig" id="ktRig">
      {helper_html}
      {"".join(f'<div class="kt07-line" id="kt07Line{i or ""}" data-pfd-line{kt07_nat_attr}></div>' for i in range(len(hero_lines)))}
      {accent_html}
      {_kt_optional_pill_html(props)}
    </div>
    """

    js = f"""
    const HERO_LINES = {json.dumps(hero_lines, ensure_ascii=False)};
    const KICK_AT = {kicker_at_s};
    const MAIN_AT = {main_at_s};
    const CHAR_STAGGER = {stagger_char_s};
    const ACC_AT = {accent_at_s};
    const EXIT_DUR = {exit_dur_s};
    const PAL_BRIGHT = {json.dumps(pal["bright"])};
    const PAL_HEX = {json.dumps(pal["hex"])};
    const PAL_GLOW = {json.dumps(pal["glow_outer"])};
    const PRIMARY_INK = {json.dumps(primary_ink)};
    const IS_LIGHT = {json.dumps(is_light)};
    const BASE_SH = {json.dumps(hero_shadow)};

    // Build grapheme spans once (100% Vietnamese NFC diacritic safe via Intl.Segmenter); one `.kt07-line` per fixed hero line,
    // the per-character stagger runs on across the lines
    const lineHosts = Array.from(document.querySelectorAll(".kt07-line"));
    const charNodes = [];
    const SPACE_EM = {KT07_SPACE_EM};
    lineHosts.forEach((lineHost, li) => {{
      lineHost.__spaces = [];
      splitGraphemesVi(HERO_LINES[li] || "").forEach((g) => {{
        if (/^\\s+$/.test(g)) {{
          const sp = document.createElement("span");
          sp.className = "kt07-space";
          sp.textContent = " ";
          lineHost.appendChild(sp);
          lineHost.__spaces.push(sp);
        }} else {{
          const ch = document.createElement("span");
          ch.className = "kt07-char";
          ch.textContent = g;
          lineHost.appendChild(ch);
          charNodes.push(ch);
          lineHost.__spaces.forEach((sp) => {{ if (!sp.__next) sp.__next = ch; }});
        }}
      }});
    }});

    // v7.9.0 word-spacing guard for the telescoping slide: each line keeps its resting width (left-anchored, so settled letters never
    // move) and each space widens by entranceWordSpacingEm(blur, scale, font, resting gap, slide still to travel by the next letter).
    function guardKt07Spaces() {{
      lineHosts.forEach((lineHost) => {{
        const SPACE_NAT = Number(lineHost.dataset.wsSpaceNat);
        if (!Number.isFinite(SPACE_NAT)) return;
        const spaceNodes = lineHost.__spaces;
        if (!lineHost.dataset.restW && (!document.fonts || document.fonts.status === "loaded")) {{
          spaceNodes.forEach((sp) => {{ sp.style.width = `${{SPACE_EM}}em`; }});
          lineHost.style.width = "";
          lineHost.dataset.restW = String(lineHost.offsetWidth);
        }}
        if (lineHost.dataset.restW) {{
          lineHost.style.width = `${{lineHost.dataset.restW}}px`;
          lineHost.style.justifyContent = "flex-start";
        }}
        const f = parseFloat(getComputedStyle(lineHost).fontSize) || 1;
        let blur = 0;
        for (let n = lineHost; n && n.nodeType === 1; n = n.parentElement) {{
          const b = __filterBlurPx(n);
          if (b) blur += b * __screenScale(n);
        }}
        const sc = __screenScale(lineHost);
        spaceNodes.forEach((sp) => {{
          const shift = sp.__next ? Math.max(0, -(sp.__next.__dx || 0)) : 0;
          const extra = entranceWordSpacingEm(blur, sc, f, SPACE_NAT, shift);
          sp.style.width = `${{(SPACE_EM + extra).toFixed(4)}}em`;
        }});
      }});
    }}

    window.__setFrame = function(frameIdx, totalFrames, fps) {{
      const safeFps = Math.max(1, Number(fps) || 60);
      const clipDurSec = totalFrames <= 1 ? 0 : totalFrames / safeFps;
      const rollDoneAt = MAIN_AT + charNodes.length * CHAR_STAGGER + 0.24;
      const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, rollDoneAt + 0.6);

      const rig = document.getElementById("ktRig");
      if (rig) {{
        rig.style.opacity = "1";
        rig.style.transform = "";
        rig.style.filter = "none";
      }}

      const helper = document.getElementById("kt07Helper");
      if (helper) {{
        const pK = timeProgress(tSec, KICK_AT, 0.22, velvetC2);
        helper.style.opacity = String(pK.toFixed(4));
        helper.style.transform = `translate3d(0, ${{((1 - pK) * 16).toFixed(2)}}px, 0)`;
      }}

      // Moving optical specular sheen center across graphemes
      const sheenCenter = ((tSec - MAIN_AT) * 0.85) % 1.6 - 0.3;
      const nChars = Math.max(1, charNodes.length);

      for (let i = 0; i < charNodes.length; i++) {{
        const ch = charNodes[i];
        const birth = MAIN_AT + i * CHAR_STAGGER;
        const uRaw = Math.max(0, Math.min(1, (tSec - birth) / 0.24));
        const pMove = velvetC2(uRaw);
        // Hits opacity: 1 early at u=0.38 for telescoping overlap!
        const op = uRaw <= 0 ? 0 : Math.min(1, uRaw / 0.38);
        const dx = -{KT07_SLIDE_PX:g} * (1 - pMove);

        const posNorm = i / nChars;
        const sheenDist = Math.abs(posNorm - sheenCenter);
        const sheenHit = Math.max(0, 1 - sheenDist / 0.20) * pMove;

        ch.style.opacity = String(op.toFixed(4));
        ch.style.transform = `translate3d(${{dx.toFixed(2)}}px, 0, 0)`;
        ch.__dx = dx;
        ch.style.color = sheenHit > 0.35 ? PAL_BRIGHT : PRIMARY_INK;
        ch.style.textShadow = IS_LIGHT
          ? BASE_SH
          : (sheenHit > 0.08
              ? `0 0 ${{(24 * sheenHit).toFixed(1)}}px ${{PAL_HEX}}, 0 0 ${{(42 * sheenHit).toFixed(1)}}px ${{PAL_GLOW}}, ${{BASE_SH}}`
              : BASE_SH);
      }}

      const acc = document.getElementById("kt07Accent");
      if (acc) {{
        const pA = timeProgress(tSec, ACC_AT, 0.30, velvetC2);
        const s1 = Math.max(0, pA * 126 - 26);
        const s2 = Math.min(100, pA * 126);
        const mask = `linear-gradient(90deg, rgba(0,0,0,1) ${{s1.toFixed(1)}}%, rgba(0,0,0,0) ${{s2.toFixed(1)}}%)`;
        acc.style.opacity = String(pA.toFixed(4));
        acc.style.webkitMaskImage = mask;
        acc.style.maskImage = mask;
        acc.style.transform = `translate3d(0, ${{((1 - pA) * 12).toFixed(2)}}px, 0)`;
      }}

      applyOptionalPillEntrance(tSec, {badge_at_s}, 0.22);

      if (rig) {{
        applyHoldMicroFloat(rig, tSec, rollDoneAt, 4.5, 0.024);
        if (totalFrames > 1) applyCleanExit(rig, tSec, clipDurSec, EXIT_DUR);
      }}
      guardKt07Spaces();
    }};
    window.__setFrame(1, 1, 60);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme=theme_mode)


KT07_SPACE_EM = 0.28   # resting `.kt07-space` box
KT07_SLIDE_PX = 32.0   # per-grapheme slide-in distance (-32 px -> 0)


# 8. `kt08_mist_evaporation_reveal` (`SIL_MIST_GRADIENT`, default 1080x480)
def _build_kt08_mist_evaporation_reveal(props: dict[str, Any], width: int, height: int) -> str:
    theme_mode, is_light, primary_ink, hero_shadow, helper_shadow = _kt_theme_tokens(props)
    pal = resolve_jewel_palette(props.get("jewel_accent") or props.get("accent") or "ice_cyan", theme=theme_mode)
    align = nfc(props.get("align", "center")).lower()
    kicker = nfc(props.get("kicker", "")).strip()
    main_text = _prop_or_demo("kt08_mist_evaporation_reveal", props, "main_text", "vùng sáng dịu")
    accent_text = _prop_or_demo("kt08_mist_evaporation_reveal", props, "accent_text", "Tan Nhẹ Như Sương", required=False)
    keep_mist_tail = bool(props.get("keep_mist_tail", False))

    hero_px = int(props.get("main_size") or _auto_typo_px(main_text, width, min_px=68, max_px=96, char_factor=0.56))
    acc_px = int(props.get("accent_size") or max(secondary_text_px(props), min(round(hero_px * 0.88), _auto_typo_px(accent_text, width, min_px=54, max_px=88, char_factor=0.50))))

    kicker_at_s = float(props.get("kicker_at_s", 0.02))
    main_at_s = float(props.get("main_at_s", 0.06 if kicker else 0.03))
    accent_at_s = float(props.get("accent_at_s", main_at_s + 0.22))
    exit_dur_s = float(props.get("exit_dur_s", 0.14))

    helper_html = f'<div class="kt08-helper kt-diacritic-safe" id="kt08Helper">{esc(kicker)}</div>' if kicker else ""
    mist_inner = render_swash_hybrid_html_py(accent_text)

    css = _kt_shared_css(pal, width, align, theme=theme_mode, sec_px=secondary_text_px(props)) + f"""
    .kt08-helper {{
      font-size: {secondary_text_px(props)}px;
      font-weight: {"600" if is_light else "500"};
      color: {primary_ink};
      text-shadow: {helper_shadow};
      margin-bottom: -0.34em;
    }}

    .kt08-anchor {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 800;
      font-size: {hero_px}px;
      line-height: 1.08;
      letter-spacing: -0.036em;
      color: {primary_ink};
      text-shadow: {hero_shadow};
      will-change: transform, opacity;
    }}

    .kt08-mist-stack {{
      position: relative;
      display: inline-grid;
      margin-top: -0.52em;
    }}

    .kt08-mist-core, .kt08-mist-halo {{
      grid-area: 1 / 1;
      font-size: {acc_px}px;
      line-height: 1.14;
      color: {pal["hex"]};
      white-space: {"nowrap" if len(accent_text) <= 25 else "normal"};
      will-change: transform, opacity, filter, -webkit-mask-image;
    }}
    """

    body = f"""
    <div class="kt-rig" id="ktRig">
      {helper_html}
      <div class="kt08-anchor kt-diacritic-safe" id="kt08Anchor">{esc(main_text)}</div>
      <div class="kt08-mist-stack">
        <div class="kt08-mist-halo kt-diacritic-safe" id="kt08MistHalo" data-pfd-glow data-ws-follow="kt08MistCore" aria-hidden="true">{mist_inner}</div>
        <div class="kt08-mist-core kt-diacritic-safe" id="kt08MistCore"{ws_nat0_attr(accent_text, family="Playfair Display", weight=700, italic=True)}>{mist_inner}</div>
      </div>
      {_kt_optional_pill_html(props)}
    </div>
    """

    js = f"""
    const KICK_AT = {kicker_at_s};
    const MAIN_AT = {main_at_s};
    const ACC_AT = {accent_at_s};
    const KEEP_TAIL = {json.dumps(keep_mist_tail)};
    const EXIT_DUR = {exit_dur_s};
    const GLOW_IN = {json.dumps(pal["glow_inner"])};
    const GLOW_OUT = {json.dumps(pal["glow_outer"])};
    const IS_LIGHT = {json.dumps(is_light)};
    const BASE_SH = {json.dumps(hero_shadow)};

    window.__setFrame = function(frameIdx, totalFrames, fps) {{
      const safeFps = Math.max(1, Number(fps) || 60);
      const clipDurSec = totalFrames <= 1 ? 0 : totalFrames / safeFps;
      const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, ACC_AT + 0.9);

      const rig = document.getElementById("ktRig");
      if (rig) {{
        rig.style.opacity = "1";
        rig.style.transform = "";
        rig.style.filter = "none";
      }}

      const helper = document.getElementById("kt08Helper");
      if (helper) {{
        const pK = timeProgress(tSec, KICK_AT, 0.22, velvetC2);
        helper.style.opacity = String(pK.toFixed(4));
      }}

      const anchor = document.getElementById("kt08Anchor");
      if (anchor) {{
        const pM = timeProgress(tSec, MAIN_AT, 0.26, player3Snap);
        anchor.style.opacity = String(pM.toFixed(4));
        anchor.style.transform = `translate3d(0, ${{((1 - pM) * 28).toFixed(2)}}px, 0)`;
      }}

      const core = document.getElementById("kt08MistCore");
      const halo = document.getElementById("kt08MistHalo");
      if (core && halo) {{
        const pMist = timeProgress(tSec, ACC_AT, 0.44, velvetC2);
        const s1 = Math.max(0, pMist * 136 - 36);
        const s2 = Math.min(100, pMist * 136);
        const mistMask = `linear-gradient(90deg, rgba(0,0,0,1) ${{s1.toFixed(1)}}%, rgba(0,0,0,0) ${{s2.toFixed(1)}}%)`;
        const endBlur = KEEP_TAIL ? 1.8 : 0.0;
        const curBlur = 18.0 * (1 - pMist) + endBlur * pMist;
        const dy = (1 - pMist) * 14;

        core.style.opacity = String((pMist > 0 ? Math.min(1, pMist * 1.25) : 0).toFixed(4));
        core.style.webkitMaskImage = mistMask;
        core.style.maskImage = mistMask;
        core.style.transform = `translate3d(0, ${{dy.toFixed(2)}}px, 0)`;
        core.style.filter = curBlur > 0.06 ? `blur(${{curBlur.toFixed(2)}}px)` : "none";
        core.style.textShadow = IS_LIGHT
          ? BASE_SH
          : `0 0 18px ${{GLOW_IN}}, 0 0 42px ${{GLOW_OUT}}, ${{BASE_SH}}`;

        halo.style.opacity = String((KEEP_TAIL ? 0.56 * pMist : 0.42 * (1 - pMist) * (pMist > 0 ? 1 : 0)).toFixed(4));
        halo.style.webkitMaskImage = mistMask;
        halo.style.maskImage = mistMask;
        halo.style.filter = `blur(${{(KEEP_TAIL ? 6.5 : 12.0).toFixed(1)}}px)`;
      }}

      applyOptionalPillEntrance(tSec, {float(props.get("badge_at_s", accent_at_s + 0.16))}, 0.22);

      if (rig) {{
        applyHoldMicroFloat(rig, tSec, ACC_AT + 0.42, 4.5, 0.024);
        if (totalFrames > 1) applyCleanExit(rig, tSec, clipDurSec, EXIT_DUR);
      }}
    }};
    window.__setFrame(1, 1, 60);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme=theme_mode)


# 9. `kt09_strike_myth_laser_2phase` (`SIL_MYTH_STRIKE`, default 1080x500)
def _build_kt09_strike_myth_laser_2phase(props: dict[str, Any], width: int, height: int) -> str:
    theme_mode, is_light, primary_ink, hero_shadow, helper_shadow = _kt_theme_tokens(props)
    pal = resolve_jewel_palette(props.get("jewel_accent") or props.get("accent") or "emerald", theme=theme_mode)
    align = nfc(props.get("align", "center")).lower()
    kicker = nfc(props.get("kicker", "")).strip()
    main_text = _prop_or_demo("kt09_strike_myth_laser_2phase", props, "main_text", "nhìn giả trân")
    accent_text = nfc(props.get("accent_text", "")).strip()

    hero_px = int(props.get("main_size") or _auto_typo_px(main_text, width, min_px=74, max_px=104, char_factor=0.56))
    # v7.9.0: widest slam frame (scale 1.15, blur 10) + word-spacing guard fits every line; the line breaks are fixed (a short line
    # shrinks to stay one line, a long one wraps into balanced lines) so the widening never reflows the hero mid-entrance
    hero_px, hero_lines = ws_fit_lines(main_text, hero_px, [((1 - p) * 10.0, 1.15 - 0.15 * p, -0.038) for p in KT_ENTRANCE_P
                                                            if min(1.0, 1.2 * p) >= 0.15], kt_line_max_w(width, hero_px),
                                       one_line_min_px=MIN_OVERLAY_FONT_PX if len(main_text) <= 22 else None)
    laser_spans = _kt_line_spans(hero_lines, hero_px)
    acc_px = int(props.get("accent_size") or max(secondary_text_px(props), round(hero_px * 0.62)))

    kicker_at_s = float(props.get("kicker_at_s", 0.02))
    main_at_s = float(props.get("main_at_s", 0.04))
    slash_at_s = float(props.get("slash_at_s", main_at_s + 0.24))
    accent_at_s = float(props.get("accent_at_s", slash_at_s + 0.14))
    badge_at_s = float(props.get("badge_at_s", slash_at_s + 0.06))
    exit_dur_s = float(props.get("exit_dur_s", 0.14))

    helper_html = f'<div class="kt09-helper kt-diacritic-safe" id="kt09Helper">{esc(kicker)}</div>' if kicker else ""
    accent_html = (
        f'<div class="kt09-truth kt-diacritic-safe" id="kt09Truth">{esc(accent_text)}</div>'
        if accent_text
        else ""
    )
    truth_sh = hero_shadow if is_light else f"0 0 18px {pal['glow_inner']}, 0 0 38px {pal['glow_outer']}, {hero_shadow}"

    css = _kt_shared_css(pal, width, align, theme=theme_mode, sec_px=secondary_text_px(props)) + f"""
    .kt09-helper {{
      font-size: {secondary_text_px(props)}px;
      font-weight: {"600" if is_light else "500"};
      color: {primary_ink};
      text-shadow: {helper_shadow};
      margin-bottom: -0.32em;
    }}

    .kt09-myth-box {{
      position: relative;
      display: inline-flex;
      align-items: center;
      justify-content: center;
    }}

    .kt09-myth-hero {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 800;
      font-size: {hero_px}px;
      line-height: 1.08;
      letter-spacing: -0.038em;
      color: {primary_ink};
      white-space: nowrap;
      text-shadow: {hero_shadow};
      will-change: transform, opacity, filter;
    }}

    /* Glowing SVG #FF4D5E razor laser slash across 56% x-height of every hero line */
    .kt09-laser-svg {{
      position: absolute;
      height: 36px;
      transform: translateY(-50%) scaleX(0);
      transform-origin: left center;
      pointer-events: none;
      overflow: visible;
      z-index: 6;
      will-change: transform, opacity;
    }}

    .kt09-truth {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 800;
      font-size: {acc_px}px;
      line-height: 1.16;
      letter-spacing: -0.025em;
      color: {pal["hex"]};
      margin-top: -0.34em;
      text-shadow: {truth_sh};
      will-change: transform, opacity, -webkit-mask-image;
    }}
    """

    body = f"""
    <div class="kt-rig" id="ktRig">
      {helper_html}
      <div class="kt09-myth-box">
        <div class="kt09-myth-hero kt-diacritic-safe" id="kt09Hero"{ws_nat0_attr(main_text, weight=800)}>{kt_lines_html(hero_lines)}</div>
        {"".join(_kt09_laser_svg(i, n_lines=len(hero_lines), span=sp) for i, sp in enumerate(laser_spans))}
      </div>
      {accent_html}
      {_kt_optional_pill_html(props)}
    </div>
    """

    js = f"""
    const KICK_AT = {kicker_at_s};
    const MAIN_AT = {main_at_s};
    const SLASH_AT = {slash_at_s};
    const ACC_AT = {accent_at_s};
    const EXIT_DUR = {exit_dur_s};

    window.__setFrame = function(frameIdx, totalFrames, fps) {{
      const safeFps = Math.max(1, Number(fps) || 60);
      const clipDurSec = totalFrames <= 1 ? 0 : totalFrames / safeFps;
      const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, ACC_AT + 0.8);

      const rig = document.getElementById("ktRig");
      if (rig) {{
        rig.style.opacity = "1";
        rig.style.transform = "";
        rig.style.filter = "none";
      }}

      const helper = document.getElementById("kt09Helper");
      if (helper) {{
        const pK = timeProgress(tSec, KICK_AT, 0.20, velvetC2);
        helper.style.opacity = String(pK.toFixed(4));
      }}

      const pSlam = timeProgress(tSec, MAIN_AT, 0.22, player3Snap);
      const pSlash = timeProgress(tSec, SLASH_AT, 0.18, player3Snap);

      const hero = document.getElementById("kt09Hero");
      if (hero) {{
        const sc = 1.15 - 0.15 * pSlam;
        const bl = (1 - pSlam) * 10.0;
        const struckOp = pSlam * (1.0 - 0.22 * pSlash);
        hero.style.opacity = String((pSlam > 0 ? Math.min(1, struckOp * 1.2) : 0).toFixed(4));
        hero.style.transform = `scale(${{sc.toFixed(4)}})`;
        hero.style.filter = bl > 0.08 ? `blur(${{bl.toFixed(2)}}px)` : "none";
      }}

      document.querySelectorAll(".kt09-laser-svg").forEach((laser) => {{
        laser.style.opacity = String((pSlash > 0 ? 1 : 0).toFixed(4));
        laser.style.transform = `translateY(-50%) scaleX(${{pSlash.toFixed(4)}})`;
      }});

      const truth = document.getElementById("kt09Truth");
      if (truth) {{
        const pT = timeProgress(tSec, ACC_AT, 0.28, velvetC2);
        const s1 = Math.max(0, pT * 126 - 26);
        const s2 = Math.min(100, pT * 126);
        const mask = `linear-gradient(90deg, rgba(0,0,0,1) ${{s1.toFixed(1)}}%, rgba(0,0,0,0) ${{s2.toFixed(1)}}%)`;
        truth.style.opacity = String(pT.toFixed(4));
        truth.style.webkitMaskImage = mask;
        truth.style.maskImage = mask;
        truth.style.transform = `translate3d(0, ${{((1 - pT) * 14).toFixed(2)}}px, 0)`;
      }}

      applyOptionalPillEntrance(tSec, {badge_at_s}, 0.22);

      if (rig) {{
        applyHoldMicroFloat(rig, tSec, SLASH_AT + 0.24, 4.5, 0.024);
        if (totalFrames > 1) applyCleanExit(rig, tSec, clipDurSec, EXIT_DUR);
      }}
    }};
    window.__setFrame(1, 1, 60);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme=theme_mode)


def _kt_line_spans(lines: Sequence[str], font_px: int, weight: int = 800) -> list[float]:
    """Each fixed line's resting width as a fraction of the widest line (centred lines; PIL metrics of the drawn face)."""
    face = css_face_file("Be Vietnam Pro", weight)
    if face is None or len(lines) < 2:
        return [1.0] * len(lines)
    from PIL import ImageFont
    ft = ImageFont.truetype(str(face), font_px)
    ws = [ft.getlength(ln) for ln in lines]
    return [w / max(max(ws), 1e-6) for w in ws]


KT09_LINE_H = 1.08       # `.kt09-myth-hero` line-height
KT09_PAD_Y_EM = 0.32     # `.kt-diacritic-safe` vertical padding
KT09_SLASH_Y = 0.5955    # the slash crosses this fraction of a line box (56 % of the one-line myth box, x-height)


def _kt09_laser_svg(i: int, *, n_lines: int, span: float) -> str:
    """v7.9.0 repair: one laser slash per hero line (a wrapped myth line is struck on every line, not just the first)."""
    top = (KT09_PAD_Y_EM + (i + KT09_SLASH_Y) * KT09_LINE_H) / (2 * KT09_PAD_Y_EM + n_lines * KT09_LINE_H) * 100
    w = 96.0 * span
    lid = "kt09Laser" if i == 0 else f"kt09Laser{i}"
    return f"""<svg class="kt09-laser-svg" id="{lid}" viewBox="0 0 600 36" preserveAspectRatio="none"
             style="left:{(100 - w) / 2:.2f}%;width:{w:.2f}%;top:{top:.2f}%;">
          <defs>
            <filter id="laserBloom{i}" x="-15%" y="-180%" width="130%" height="460%">
              <feGaussianBlur stdDeviation="5.5" result="b1"/>
              <feMerge>
                <feMergeNode in="b1"/>
                <feMergeNode in="SourceGraphic"/>
              </feMerge>
            </filter>
          </defs>
          <line x1="0" y1="18" x2="600" y2="18" stroke="#FF4D5E" stroke-width="11" stroke-linecap="round" opacity="0.58" filter="url(#laserBloom{i})"/>
          <line x1="0" y1="18" x2="600" y2="18" stroke="#FF4D5E" stroke-width="6.5" stroke-linecap="round"/>
          <line x1="4" y1="18" x2="596" y2="18" stroke="#FFE4E6" stroke-width="2.4" stroke-linecap="round"/>
        </svg>
"""


# 10. `kt10_cursor_bars_pillar_gate` (`SIL_CURSOR_HUD`, default 1080x460)
def _build_kt10_cursor_bars_pillar_gate(props: dict[str, Any], width: int, height: int) -> str:
    theme_mode, is_light, primary_ink, hero_shadow, helper_shadow = _kt_theme_tokens(props)
    pal = resolve_jewel_palette(props.get("jewel_accent") or props.get("accent") or "emerald", theme=theme_mode)
    kicker = nfc(props.get("kicker", "")).strip()
    main_text = _prop_or_demo("kt10_cursor_bars_pillar_gate", props, "main_text", "3 bước khóa ảnh")

    hero_px = int(props.get("main_size") or _auto_typo_px(main_text, width, min_px=64, max_px=88, char_factor=0.58, usable_ratio=0.78))
    helper_px = int(props.get("kicker_size") or secondary_text_px(props))

    kicker_at_s = float(props.get("kicker_at_s", 0.02))
    main_at_s = float(props.get("main_at_s", 0.08 if kicker else 0.03))
    exit_dur_s = float(props.get("exit_dur_s", 0.14))
    # v7.9.3: accent_text was silently dropped; it now lands under the gate as a secondary line on its spoken onset
    accent_text = nfc(props.get("accent_text", "")).strip()
    acc_raw = props.get("accent_at_s")
    accent_at_s = float(acc_raw) if acc_raw is not None else main_at_s + 0.30

    helper_html = f'<div class="kt10-helper kt-diacritic-safe" id="kt10Helper">{esc(kicker)}</div>' if kicker else ""
    accent_html = f'<div class="kt10-accent kt-diacritic-safe" id="kt10Accent">{esc(accent_text)}</div>' if accent_text else ""
    pillar_h = max(84, round(hero_px * 1.24))

    css = _kt_shared_css(pal, width, "center", theme=theme_mode, sec_px=secondary_text_px(props)) + f"""
    .kt10-helper {{
      font-size: {helper_px}px;
      font-weight: {"600" if is_light else "500"};
      color: {primary_ink};
      margin-bottom: -0.18em;
      text-shadow: {helper_shadow};
    }}

    .kt10-accent {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-size: {helper_px}px;
      font-weight: 600;
      color: {primary_ink};
      margin-top: -0.12em;
      text-shadow: {helper_shadow};
      opacity: 0;
    }}

    .kt10-gate-wrap {{
      position: relative;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      padding: 0 28px;
    }}

    .kt10-hero {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 800;
      font-size: {hero_px}px;
      line-height: 1.10;
      letter-spacing: -0.034em;
      color: {primary_ink};
      white-space: {"nowrap" if len(main_text) <= 24 else "normal"};
      text-shadow: {hero_shadow};
      will-change: clip-path, opacity, transform;
    }}

    .kt10-pillar {{
      position: absolute;
      top: 50%;
      width: 3.5px;
      height: {pillar_h}px;
      border-radius: 99px;
      background: {pal["hex"]};
      box-shadow: 0 0 16px {pal["glow_inner"]}, 0 0 34px {pal["glow_outer"]};
      transform: translate(-50%, -50%);
      pointer-events: none;
    }}

    .kt10-pin {{
      position: absolute;
      left: 50%;
      width: 9px;
      height: 9px;
      border-radius: 50%;
      background: {"#FFFFFF" if is_light else pal["bright"]};
      border: 1.5px solid {pal["hex"]};
      box-shadow: 0 0 10px {pal["glow_inner"]};
      transform: translateX(-50%);
    }}

    .kt10-pin-top {{ top: -6px; }}
    .kt10-pin-bot {{ bottom: -6px; }}
    """

    body = f"""
    <div class="kt-rig" id="ktRig">
      {helper_html}
      <div class="kt10-gate-wrap">
        <div class="kt10-hero kt-diacritic-safe" id="kt10Hero">{esc(main_text)}</div>
        <div class="kt10-pillar" id="kt10PillarL">
          <span class="kt10-pin kt10-pin-top"></span>
          <span class="kt10-pin kt10-pin-bot"></span>
        </div>
        <div class="kt10-pillar" id="kt10PillarR">
          <span class="kt10-pin kt10-pin-top"></span>
          <span class="kt10-pin kt10-pin-bot"></span>
        </div>
      </div>
      {accent_html}
      {_kt_optional_pill_html(props)}
    </div>
    """

    js = f"""
    const KICK_AT = {kicker_at_s};
    const MAIN_AT = {main_at_s};
    const ACC_AT = {accent_at_s};
    const EXIT_DUR = {exit_dur_s};
    const GLOW_IN = {json.dumps(pal["glow_inner"])};
    const GLOW_OUT = {json.dumps(pal["glow_outer"])};
    const IS_LIGHT = {json.dumps(is_light)};

    window.__setFrame = function(frameIdx, totalFrames, fps) {{
      const safeFps = Math.max(1, Number(fps) || 60);
      const clipDurSec = totalFrames <= 1 ? 0 : totalFrames / safeFps;
      const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, Math.max(MAIN_AT + 0.9, ACC_AT + 0.4));

      const rig = document.getElementById("ktRig");
      if (rig) {{
        rig.style.opacity = "1";
        rig.style.transform = "";
        rig.style.filter = "none";
      }}

      const helper = document.getElementById("kt10Helper");
      if (helper) {{
        const pK = timeProgress(tSec, KICK_AT, 0.22, velvetC2);
        helper.style.opacity = String(pK.toFixed(4));
        helper.style.transform = `translate3d(0, ${{((1 - pK) * 14).toFixed(2)}}px, 0)`;
      }}

      const accEl = document.getElementById("kt10Accent");
      if (accEl) {{
        const pA = timeProgress(tSec, ACC_AT, 0.22, velvetC2);
        accEl.style.opacity = String(pA.toFixed(4));
        accEl.style.transform = `translate3d(0, ${{((1 - pA) * 12).toFixed(2)}}px, 0)`;
      }}

      const pGate = timeProgress(tSec, MAIN_AT, 0.34, velvetC2);
      const pIgnite = timeProgress(tSec, Math.max(0, MAIN_AT - 0.04), 0.12, player3Snap);
      const uGlow = Math.max(0, (tSec - MAIN_AT) / 0.54);
      const hPulse = halationPulse(uGlow);

      const hero = document.getElementById("kt10Hero");
      if (hero) {{
        const insetPct = 50 * (1 - pGate);
        // -30% vertical inset headroom protects stacked Vietnamese diacritics 100%!
        const cp = `inset(-30% ${{insetPct.toFixed(2)}}% -30% ${{insetPct.toFixed(2)}}%)`;
        hero.style.opacity = String((pGate > 0.01 ? 1 : 0).toFixed(4));
        hero.style.clipPath = cp;
        hero.style.webkitClipPath = cp;
        hero.style.transform = `scale(${{(0.97 + 0.03 * pGate).toFixed(4)}})`;
      }}

      const pL = document.getElementById("kt10PillarL");
      const pR = document.getElementById("kt10PillarR");
      const leftPct = 50 - 48.5 * pGate;
      const rightPct = 50 + 48.5 * pGate;
      const glowCss = IS_LIGHT
        ? `0 4px 14px rgba(15, 23, 42, 0.14), 0 0 ${{(10 * hPulse).toFixed(1)}}px ${{GLOW_IN}}`
        : `0 0 ${{(18 * hPulse).toFixed(1)}}px ${{GLOW_IN}}, 0 0 ${{(38 * hPulse).toFixed(1)}}px ${{GLOW_OUT}}`;
      if (pL) {{
        pL.style.opacity = String(pIgnite.toFixed(4));
        pL.style.left = `${{leftPct.toFixed(2)}}%`;
        pL.style.boxShadow = glowCss;
      }}
      if (pR) {{
        pR.style.opacity = String(pIgnite.toFixed(4));
        pR.style.left = `${{rightPct.toFixed(2)}}%`;
        pL && (pR.style.boxShadow = glowCss);
      }}

      applyOptionalPillEntrance(tSec, {float(props.get("badge_at_s", main_at_s + 0.18))}, 0.22);

      if (rig) {{
        applyHoldMicroFloat(rig, tSec, MAIN_AT + 0.34, 4.5, 0.024);
        if (totalFrames > 1) applyCleanExit(rig, tSec, clipDurSec, EXIT_DUR);
      }}
    }};
    window.__setFrame(1, 1, 60);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme=theme_mode)


# v7.9.0 repair: kt11 svg_arc copy fit. A <textPath> silently drops every glyph whose midpoint falls off its path, so the arc copy is
# laid out in Python against the real path length (PIL advance ~= Chrome getComputedTextLength), widened / raised inside the plate
# margin, wrapped onto two concentric arcs, or handed to the tilt mode -- never dropped, never below MIN_OVERLAY_FONT_PX. The browser
# audit (`textPaths`, TextPathOverflowError) is the hard check.
KT11_ARC_DY_PX = 8              # the arc text baseline sits this far outside its path (<text dy="-8">)
KT11_ARC_LINE_GAP_EM = 1.38     # radial step between two concentric arcs (Be Vietnam Pro cell 1.27 em + air)
KT11_ARC_FIT_SAFETY = 1.02      # PIL advance vs Chrome getComputedTextLength (measured within 0.1 %)
KT11_ARC_RX0, KT11_ARC_RY0 = 390, 145
KT11_ARC_HOLD_SCALE = 1.0275   # applyHoldMicroFloat peak scale (1 + 0.024 creep + 0.0035 wobble) about the plate centre
KT_EXIT_BLUR_PX = 5.5          # applyCleanExit peak CSS blur (COMMON_STUDIO_JS): the page word-gap guard widens the spaces for it
KT_EXIT_MIN_SCALE = 0.972      # applyCleanExit end scale (1 - 0.028)
KT11_ARC_SUB_H_EM = 1.5        # accent INK height under the arc in secondary px (the 1.5x swash initial; its line box is ~0.6 em taller)


@functools.lru_cache(maxsize=4096)
def _kt11_half_ellipse(rx: float, ry: float, n: int = 360) -> tuple[tuple[float, ...], ...]:
    """Samples of the clockwise top half-ellipse from (-rx, 0) to (rx, 0) around (cx, base_y): (x, y, s, ux, uy) per sample, s =
    arc length so far, (ux, uy) = the glyph 'up' normal (outward)."""
    out, s, prev = [], 0.0, None
    for i in range(n + 1):
        t = math.pi * i / n
        x, y = -rx * math.cos(t), -ry * math.sin(t)
        if prev is not None:
            s += math.hypot(x - prev[0], y - prev[1])
        nx, ny = -ry * math.cos(t), -rx * math.sin(t)
        nn = math.hypot(nx, ny) or 1.0
        out.append((x, y, s, nx / nn, ny / nn))
        prev = (x, y)
    return tuple(out)


def kt11_arc_ink_box(rx: float, ry: float, s0: float, s1: float, asc: float, desc: float, pad: float = 0.0) -> tuple[float, float, float, float]:
    """Box (relative to the arc centre on the baseline) of the glyph cells drawn on path length [s0, s1] of the half-ellipse:
    each cell spans dy - desc .. dy + asc along the outward normal; `pad` grows it on every side."""
    pts = _kt11_half_ellipse(float(rx), float(ry))
    xs, ys = [], []
    for x, y, s, ux, uy in pts:
        if s0 - 1.0 <= s <= s1 + 1.0:
            for hh in (KT11_ARC_DY_PX - desc, KT11_ARC_DY_PX + asc):
                xs.append(x + ux * hh)
                ys.append(y + uy * hh)
    if not xs:
        return (0.0, 0.0, 0.0, 0.0)
    return (min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad)


def kt11_arc_path_d(cx: float, base_y: float, rx: float, ry: float, ext: float = 0.0) -> str:
    """SVG path of the kt11 arc: the clockwise top half-ellipse, run on past both ends (down the ellipse) by `ext` px of path length
    (the exit's word-gap widening; `startOffset="50%"` keeps the text centred on the top)."""
    if ext <= 0:
        return f"M {cx - rx},{base_y} A {rx},{ry} 0 0,1 {cx + rx},{base_y}"
    t, s, prev = 0.0, 0.0, (rx, 0.0)
    while s < ext and t < 0.45 * math.pi:
        t += 0.002
        cur = (rx * math.cos(t), ry * math.sin(t))
        s += math.hypot(cur[0] - prev[0], cur[1] - prev[1])
        prev = cur
    x0, y0 = cx - rx * math.cos(t), base_y + ry * math.sin(t)
    x1 = cx + rx * math.cos(t)
    return f"M {x0:.2f},{y0:.2f} A {rx},{ry} 0 1,1 {x1:.2f},{y0:.2f}"


def _kt11_arc_candidates(width: int) -> list[tuple[int, int]]:
    """(rx, ry) in order of preference: the historical flat arc widened first (ry = 0.42 rx), then raised towards a semicircle."""
    rxs = range(KT11_ARC_RX0, int(width / 2 - KT_PLATE_MARGIN_PX) + 1, 5)
    out = [(rx, max(KT11_ARC_RY0, int(rx * 0.42))) for rx in rxs]
    for k in range(46, 101, 4):
        out += [(rx, max(KT11_ARC_RY0, int(rx * k / 100))) for rx in rxs]
    return out


def kt11_arc_plan(text: str, start_px: int, width: int, height: int, *, floor_px: int | None = None, sub_px: int = 0,
                  rx: int | None = None, ry: int | None = None) -> dict[str, Any] | None:
    """Fit the kt11 arc copy: one arc (font `start_px` down to `floor_px`), else two concentric arcs split at a word boundary. Every
    line must fit its path (x KT11_ARC_FIT_SAFETY) and every glyph cell stay KT_PLATE_MARGIN_PX inside the plate sides; plans that
    also fit the plate height (with the `sub_px` accent under the arc) win. Returns {px, lines, arcs, box} (box relative to the arc
    centre on the baseline) or None (no arc fits: use the tilt mode). Explicit `rx` / `ry` = no fit, one line, as given."""
    from PIL import ImageFont

    face = css_face_file("Be Vietnam Pro", 800)
    floor_px = MIN_OVERLAY_FONT_PX if floor_px is None else floor_px
    words = text.split()
    sub_h = (KT11_ARC_SUB_H_EM + 0.25) * sub_px if sub_px else 0.0  # + the gap above it

    def metrics(px):
        if face is None:
            return (lambda t, widest=False: 0.56 * px * len(t)), 1.0 * px, 0.27 * px
        ft = ImageFont.truetype(str(face), px)
        asc, desc = ft.getmetrics()
        mg = _mg()

        def guarded(t, widest):  # v7.9.0 repair: the page word-gap guard widens every space at rest and through the exit blur
            nat = mg.natural_word_gap_em(t, face, -0.02)  # PIL vs Chrome metrics: covered by KT11_ARC_FIT_SAFETY on the fit
            if nat is None:
                return 0.0
            em = mg.entrance_word_spacing_em(0.0, 1.0, px, nat)
            if widest:  # the fit needs the widest frame (exit blur); the ink box / centring the resting text
                em = max(em, mg.entrance_word_spacing_em(KT_EXIT_BLUR_PX * KT11_ARC_HOLD_SCALE, KT_EXIT_MIN_SCALE, px, nat))
            return t.count(" ") * em * px
        return (lambda t, widest=False: ft.getlength(t) - 0.02 * px * len(t) + guarded(t, widest)), float(asc), float(desc)

    def plan_for(px, lines, arcs, meas, asc, desc):
        pad = 0.1 * px + 4
        box = None
        for (a, b), ln in zip(arcs, lines):
            total = _kt11_half_ellipse(float(a), float(b))[-1][2]
            need = meas(ln)
            s0 = max(0.0, (total - need) / 2)
            bx = kt11_arc_ink_box(a, b, s0, min(total, s0 + need), asc, desc, pad)
            box = bx if box is None else (min(box[0], bx[0]), min(box[1], bx[1]), max(box[2], bx[2]), max(box[3], bx[3]))
        # v7.9.0 repair: the exit blur widens the spaces (page word-gap guard): each path runs on past both ends of the half-ellipse
        # by half that extra length, so the centred text never drops a glyph on the exit (the resting text keeps the half-ellipse)
        ext = [max(0.0, (meas(ln, widest=True) - meas(ln)) * KT11_ARC_FIT_SAFETY / 2) + (4.0 if " " in ln else 0.0) for ln in lines]
        return {"px": px, "lines": list(lines), "arcs": [(int(a), int(b)) for a, b in arcs], "box": box, "ext": ext,
                "content_h": box[3] - box[1] + sub_h}

    if rx is not None or ry is not None or face is None:
        meas, asc, desc = metrics(start_px)
        return plan_for(start_px, [text], [(rx or KT11_ARC_RX0, ry or KT11_ARC_RY0)], meas, asc, desc)

    lim = (width / 2 - KT_PLATE_MARGIN_PX) / KT11_ARC_HOLD_SCALE  # the hold creep scales the ink about the plate centre
    cands = _kt11_arc_candidates(width)
    loose = []  # plans that fit the arcs but not the plate height: the plate grows to the shortest one
    for n_lines in (1, 2):
        splits = [[text]] if n_lines == 1 else [[" ".join(words[:k]), " ".join(words[k:])] for k in range(1, len(words))]
        if not splits:
            continue
        for px in range(int(start_px), int(floor_px) - 1, -1):
            meas, asc, desc = metrics(px)
            needs = [[meas(t) * KT11_ARC_FIT_SAFETY for t in sp] for sp in splits]
            gap = KT11_ARC_LINE_GAP_EM * px
            for a0, b0 in cands:
                arcs = [(a0 - k * gap, b0 - k * gap) for k in range(n_lines)]
                if arcs[-1][0] < 0.5 * a0 or arcs[-1][1] < 0.3 * arcs[-1][0]:
                    continue
                lens = [_kt11_half_ellipse(float(a), float(b))[-1][2] for a, b in arcs]
                fits = [(max(n / L for n, L in zip(nd, lens)), sp) for sp, nd in zip(splits, needs) if all(n <= L for n, L in zip(nd, lens))]
                if not fits:
                    continue
                plan = plan_for(px, min(fits)[1], arcs, meas, asc, desc)
                b = plan["box"]
                if b[0] < -lim or b[2] > lim:
                    continue
                if plan["content_h"] <= height - 2 * KT_PLATE_MARGIN_PX:
                    return plan
                loose.append(plan)
                break  # larger arcs at this size are only taller
    return min(loose, key=lambda q: q["content_h"]) if loose else None


# 11. `kt11_cranial_svg_arc_or_tilt` (`SIL_TILT_OR_ARC`, default 1080x620)
def _build_kt11_cranial_svg_arc_or_tilt(props: dict[str, Any], width: int, height: int) -> str:
    theme_mode, is_light, primary_ink, hero_shadow, _helper_shadow = _kt_theme_tokens(props)
    pal = resolve_jewel_palette(props.get("jewel_accent") or props.get("accent") or "gold", theme=theme_mode)
    mode = nfc(props.get("mode", "svg_arc")).lower()
    is_tilt = mode in ("tilted_chest", "tilt")
    exit_dur_s = float(props.get("exit_dur_s", 0.14))

    plan = None
    if not is_tilt:
        main_text = _prop_or_demo("kt11_cranial_svg_arc_or_tilt", props, "main_text", "vòng sáng điện ảnh tự nhiên")
        accent_text = nfc(props.get("accent_text", "")).strip()
        arc_px = int(props.get("main_size") or max(secondary_text_px(props), min(84, int(760 / max(9.0, len(main_text) * 0.54)))))
        sec_px = secondary_text_px(props)
        # v7.9.0 repair: fit the copy to the arc (widen / raise inside the plate margin, two arcs, else the tilt mode below)
        plan_h = min(height, int(TEMPLATE_DEFAULTS["kt11_cranial_svg_arc_or_tilt"]["height"]))  # stable while the plate fit grows it
        plan = kt11_arc_plan(main_text, arc_px, width, plan_h, floor_px=arc_px if props.get("main_size") else MIN_OVERLAY_FONT_PX,
                             sub_px=sec_px if accent_text else 0, rx=int(props["arc_rx"]) if "arc_rx" in props else None,
                             ry=int(props["arc_ry"]) if "arc_ry" in props else None)
        if plan is None:
            is_tilt = True
            props = dict(props, sub_text=props.get("sub_text") or accent_text)
    if not is_tilt:
        main_at_s = float(props.get("main_at_s", 0.04))
        accent_at_s = float(props.get("accent_at_s", main_at_s + 0.28))
        arc_px = plan["px"]
        cx = width // 2
        box = plan["box"]
        sub_gap = 0.25 * sec_px
        content_bottom = box[3] + (sub_gap + KT11_ARC_SUB_H_EM * sec_px if accent_text else 0.0)
        base_y = int(round(height / 2 - (box[1] + content_bottom) / 2))  # the arc (+ accent) is centred in the plate
        sub_top = base_y + box[3] + sub_gap - 0.32 * sec_px  # minus the .kt-diacritic-safe top padding
        arc_paths = "\n              ".join(
            f'<path id="kt11HaloPath{k or ""}" d="{kt11_arc_path_d(cx, base_y, a, b, ext)}" fill="none" />'
            for k, ((a, b), ext) in enumerate(zip(plan["arcs"], plan.get("ext") or [0.0] * len(plan["arcs"]))))
        arc_texts = "\n              ".join(
            f'<text class="kt11-arc-text" dy="-{KT11_ARC_DY_PX}">\n                <textPath href="#kt11HaloPath{k or ""}" startOffset="50%" '
            f'text-anchor="middle">{esc(ln)}</textPath>\n              </text>' for k, ln in enumerate(plan["lines"]))

        sub_html = (
            f'<div class="kt11-arc-sub kt-diacritic-safe" id="kt11ArcSub">{render_swash_hybrid_html_py(accent_text)}</div>'
            if accent_text
            else ""
        )
        halo_filter_xml = (
            """
              <filter id="kt11WarmHalo" x="-25%" y="-35%" width="150%" height="170%">
                <feDropShadow dx="0" dy="6" stdDeviation="7" flood-color="#0F172A" flood-opacity="0.14" result="drop" />
                <feMerge>
                  <feMergeNode in="drop" />
                  <feMergeNode in="SourceGraphic" />
                </feMerge>
              </filter>
            """
            if is_light
            else """
              <filter id="kt11WarmHalo" x="-25%" y="-35%" width="150%" height="170%">
                <feGaussianBlur stdDeviation="8" result="haloBlur" />
                <feDropShadow dx="0" dy="6" stdDeviation="8" flood-color="#000000" flood-opacity="0.52" result="drop" />
                <feMerge>
                  <feMergeNode in="haloBlur" />
                  <feMergeNode in="drop" />
                  <feMergeNode in="SourceGraphic" />
                </feMerge>
              </filter>
            """
        )

        css = _kt_shared_css(pal, width, "center", theme=theme_mode, sec_px=secondary_text_px(props)) + f"""
        .kt11-arc-stage {{
          position: relative;
          width: {width}px;
          height: {height}px;
          display: flex;
          flex-direction: column;
          align-items: center;
          justify-content: center;
        }}

        .kt11-arc-svg {{
          width: {width}px;
          height: {height}px;
          overflow: visible;
        }}

        .kt11-arc-text {{
          font-family: 'Be Vietnam Pro', sans-serif;
          font-weight: 800;
          font-size: {arc_px}px;
          letter-spacing: -0.02em;
          fill: {pal["hex"]};
        }}

        .kt11-arc-sub {{
          position: absolute;
          top: {sub_top:.1f}px;
          font-size: {sec_px}px;
          color: {primary_ink};
          text-shadow: {hero_shadow};
        }}
        """

        body = f"""
        <div class="kt11-arc-stage" id="ktRig">
          <svg class="kt11-arc-svg" viewBox="0 0 {width} {height}">
            <defs>
              {arc_paths}
              <linearGradient id="kt11ClockSweep" x1="0%" y1="0%" x2="100%" y2="0%">
                <stop id="kt11StopSolid" offset="0%" stop-color="#FFFFFF" stop-opacity="1" />
                <stop id="kt11StopFade" offset="0%" stop-color="#FFFFFF" stop-opacity="0" />
              </linearGradient>
              <mask id="kt11ArcMask">
                <rect x="0" y="0" width="{width}" height="{height}" fill="url(#kt11ClockSweep)" />
              </mask>
              {halo_filter_xml}
            </defs>
            <g mask="url(#kt11ArcMask)" filter="url(#kt11WarmHalo)">
              {arc_texts}
            </g>
          </svg>
          {sub_html}
        </div>
        """

        js = f"""
        const MAIN_AT = {main_at_s};
        const ACC_AT = {accent_at_s};
        const EXIT_DUR = {exit_dur_s};

        window.__setFrame = function(frameIdx, totalFrames, fps) {{
          const safeFps = Math.max(1, Number(fps) || 60);
          const clipDurSec = totalFrames <= 1 ? 0 : totalFrames / safeFps;
          const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, ACC_AT + 0.9);

          const rig = document.getElementById("ktRig");
          if (rig) {{
            rig.style.opacity = "1";
            rig.style.transform = "";
            rig.style.filter = "none";
          }}

          const pSweep = timeProgress(tSec, MAIN_AT, 0.42, velvetC2);
          const sSolid = Math.max(0, pSweep * 128 - 28);
          const sFade = Math.min(100, pSweep * 128);
          const st1 = document.getElementById("kt11StopSolid");
          const st2 = document.getElementById("kt11StopFade");
          if (st1) st1.setAttribute("offset", `${{sSolid.toFixed(1)}}%`);
          if (st2) st2.setAttribute("offset", `${{sFade.toFixed(1)}}%`);

          const sub = document.getElementById("kt11ArcSub");
          if (sub) {{
            const pSub = timeProgress(tSec, ACC_AT, 0.28, velvetC2);
            sub.style.opacity = String(pSub.toFixed(4));
            sub.style.transform = `translate3d(0, ${{((1 - pSub) * 16).toFixed(2)}}px, 0)`;
          }}

          if (rig) {{
            applyHoldMicroFloat(rig, tSec, MAIN_AT + 0.42, 4.5, 0.024);
            if (totalFrames > 1) applyCleanExit(rig, tSec, clipDurSec, EXIT_DUR);
          }}
        }};
        window.__setFrame(1, 1, 60);
        """
        return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme=theme_mode)

    # `mode == "tilted_chest"`: -5.5deg counter-tilted 2-part signature cluster (`sub` enters -0.10s before `hero`)
    sub_text = _prop_or_demo("kt11_cranial_svg_arc_or_tilt", props, ("sub_text", "kicker"), "chạm cảm xúc", required=False)
    main_text = _prop_or_demo("kt11_cranial_svg_arc_or_tilt", props, "main_text", "Đúng Nhịp Thật")
    hero_px = int(props.get("main_size") or _auto_typo_px(main_text, width, min_px=72, max_px=100, char_factor=0.56))
    # v7.9.0 repair: fixed line breaks + nowrap (the blurred, widened hero no longer wraps mid-entrance and snaps back)
    hero_px, hero_lines = ws_fit_lines(main_text, hero_px, [((1 - p) * 7.0, 0.92 + 0.08 * p, 0.0) for p in KT_ENTRANCE_P
                                                            if min(1.0, 1.35 * p) >= 0.15], kt_line_max_w(width, hero_px),
                                       family="Playfair Display", weight=700, italic=True, swash=True,
                                       one_line_min_px=MIN_OVERLAY_FONT_PX if len(main_text) <= 22 else None)
    sub_px = int(props.get("sub_size") or secondary_text_px(props))

    main_at_s = max(0.12, float(props.get("main_at_s", 0.14)))
    sub_at_s = float(props.get("sub_at_s", max(0.0, main_at_s - 0.10)))  # Exact -0.10s before hero!
    tilt_deg = float(props.get("tilt_deg", -5.5))

    css = _kt_shared_css(pal, width, "center", theme=theme_mode, sec_px=secondary_text_px(props)) + f"""
    .kt11-tilt-cluster {{
      display: flex;
      flex-direction: column;
      align-items: center;
      transform: rotate({tilt_deg}deg);
    }}

    .kt11-tilt-sub {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 600;
      font-size: {sub_px}px;
      line-height: 1.12;
      color: {primary_ink};
      margin-bottom: -0.38em;
      text-shadow: {hero_shadow};
      will-change: transform, opacity;
    }}

    .kt11-tilt-hero {{
      font-size: {hero_px}px;
      line-height: 1.10;
      white-space: nowrap;
      color: {pal["hex"]};
      will-change: transform, opacity, filter;
    }}
    """

    body = f"""
    <div class="kt-rig" id="ktRig">
      <div class="kt11-tilt-cluster">
        <div class="kt11-tilt-sub kt-diacritic-safe" id="kt11TiltSub">{esc(sub_text)}</div>
        <div class="kt11-tilt-hero kt-diacritic-safe" id="kt11TiltHero"{ws_nat0_attr(main_text, family="Playfair Display", weight=700, italic=True)}>{kt_lines_html(hero_lines, swash=True)}</div>
      </div>
      {_kt_optional_pill_html(props)}
    </div>
    """

    js = f"""
    const SUB_AT = {sub_at_s};
    const MAIN_AT = {main_at_s};
    const EXIT_DUR = {exit_dur_s};
    const GLOW_IN = {json.dumps(pal["glow_inner"])};
    const GLOW_OUT = {json.dumps(pal["glow_outer"])};
    const IS_LIGHT = {json.dumps(is_light)};
    const BASE_SH = {json.dumps(hero_shadow)};

    window.__setFrame = function(frameIdx, totalFrames, fps) {{
      const safeFps = Math.max(1, Number(fps) || 60);
      const clipDurSec = totalFrames <= 1 ? 0 : totalFrames / safeFps;
      const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, MAIN_AT + 0.9);

      const rig = document.getElementById("ktRig");
      if (rig) {{
        rig.style.opacity = "1";
        rig.style.transform = "";
        rig.style.filter = "none";
      }}

      const sub = document.getElementById("kt11TiltSub");
      if (sub) {{
        const pS = timeProgress(tSec, SUB_AT, 0.22, player3Snap);
        sub.style.opacity = String(pS.toFixed(4));
        sub.style.transform = `translate3d(0, ${{((1 - pS) * 24).toFixed(2)}}px, 0)`;
      }}

      const hero = document.getElementById("kt11TiltHero");
      if (hero) {{
        const pH = timeProgress(tSec, MAIN_AT, 0.26, player3Snap);
        const uGlow = Math.max(0, (tSec - MAIN_AT) / 0.54);
        const hPulse = halationPulse(uGlow);
        hero.style.opacity = String((pH > 0 ? Math.min(1, pH * 1.35) : 0).toFixed(4));
        hero.style.transform = `translate3d(0, ${{((1 - pH) * 36).toFixed(2)}}px, 0) scale(${{(0.92 + 0.08 * pH).toFixed(4)}})`;
        hero.style.filter = pH < 0.99 ? `blur(${{((1 - pH) * 7.0).toFixed(2)}}px)` : "none";
        hero.style.textShadow = IS_LIGHT
          ? BASE_SH
          : (`0 0 ${{(16 * hPulse).toFixed(1)}}px ${{GLOW_IN}}, ` +
             `0 0 ${{(38 * hPulse).toFixed(1)}}px ${{GLOW_OUT}}, ` +
             BASE_SH);
      }}

      applyOptionalPillEntrance(tSec, {float(props.get("badge_at_s", main_at_s + 0.18))}, 0.22);

      if (rig) {{
        applyHoldMicroFloat(rig, tSec, MAIN_AT + 0.26, 4.5, 0.024);
        if (totalFrames > 1) applyCleanExit(rig, tSec, clipDurSec, EXIT_DUR);
      }}
    }};
    window.__setFrame(1, 1, 60);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme=theme_mode)


# 12. `kt12_whisper_or_directional_echo` (`SIL_WHISPER_ECHO`, default 1080x440)
KT12_WHISPER_DARK_WEIGHT = 600  # v7.9.3: >= 600 over A-roll / busy dark footage (400 was illegible in e2e_v791)
KT12_WHISPER_DARK_HALO = "0 0 2px rgba(0, 0, 0, 0.85), 0 0 12px rgba(0, 0, 0, 0.72), 0 4px 18px rgba(0, 0, 0, 0.55)"


def _build_kt12_whisper_or_directional_echo(props: dict[str, Any], width: int, height: int) -> str:
    theme_mode, is_light, primary_ink, hero_shadow, helper_shadow = _kt_theme_tokens(props)
    mode = nfc(props.get("mode", "whisper")).lower()
    is_echo = mode in ("directional_echo", "echo")
    pal = resolve_jewel_palette(props.get("jewel_accent") or props.get("accent") or "gold", theme=theme_mode)
    exit_dur_s = float(props.get("exit_dur_s", 0.14))

    if not is_echo:
        # `mode="whisper"`: ultra-clean 36–40px lowercase geometric sans (#FAFAFA dark / #14171F light), 0 pill, 0 heavy glow
        main_text = _prop_or_demo("kt12_whisper_or_directional_echo", props, "main_text", "nhưng điều ít ai để ý là...")
        # v7.8.0: the whisper no longer renders at 31-40 px (illegible on a phone); floor MIN_OVERLAY_FONT_PX. An explicit `main_size`
        # below the floor raises ValueError (v7.9.0; it was honoured with a warning before).
        if props.get("main_size"):
            whisper_px = enforce_min_text_px(int(props["main_size"]), forced=True, label="kt12 whisper")
        else:
            fit_text = max(main_text, nfc(props.get("accent_text", "")).strip(), key=len)  # v7.9.3: both whisper lines fit
            whisper_px = enforce_min_text_px(_auto_typo_px(fit_text, width, min_px=MIN_OVERLAY_FONT_PX, max_px=80, char_factor=0.52))
        main_at_s = float(props.get("main_at_s", 0.02))
        reveal_style = nfc(props.get("reveal", "feather_wipe")).lower()
        # v7.9.3: the whisper drew its first clause only (accent_text dropped) at weight 400 with a 0.5-alpha shadow -- illegible over
        # A-roll. The accent is a second whisper line; the dark theme (A-roll / busy footage) gets weight 600 and a tight dark halo.
        accent_text = nfc(props.get("accent_text", "")).strip()
        acc_raw = props.get("accent_at_s")
        accent_at_s = (float(acc_raw) if acc_raw is not None else main_at_s + 0.28) if accent_text else main_at_s
        whisper_shadow = helper_shadow if is_light else KT12_WHISPER_DARK_HALO
        sub_html = f'<div class="kt12-whisper-line" id="kt12WhisperSub">{esc(accent_text)}</div>' if accent_text else ""

        css = f"""
        .kt12-whisper-rig {{
          display: flex;
          flex-direction: column;
          align-items: center;
          justify-content: center;
          max-width: {int(width * 0.90)}px;
          padding: 16px 24px;
          will-change: transform, opacity, filter;
        }}

        .kt12-whisper-line {{
          font-family: 'Be Vietnam Pro', sans-serif;
          font-weight: {"500" if is_light else str(KT12_WHISPER_DARK_WEIGHT)};
          font-size: {whisper_px}px;
          line-height: 1.32;
          letter-spacing: -0.01em;
          color: {primary_ink};
          -webkit-text-stroke: 0px transparent !important;
          padding: 0.32em 0.25em;
          text-align: center;
          /* Dark halo for legibility (no glow, no pill, no stroke) */
          text-shadow: {whisper_shadow};
          will-change: opacity, transform, -webkit-mask-image;
        }}
        """

        body = f"""
        <div class="kt12-whisper-rig" id="ktRig">
          <div class="kt12-whisper-line" id="kt12Whisper">{esc(main_text)}</div>
          {sub_html}
        </div>
        """

        js = f"""
        const MAIN_AT = {main_at_s};
        const ACC_AT = {accent_at_s};
        const REVEAL_STYLE = {json.dumps(reveal_style)};
        const EXIT_DUR = {exit_dur_s};

        window.__setFrame = function(frameIdx, totalFrames, fps) {{
          const safeFps = Math.max(1, Number(fps) || 60);
          const clipDurSec = totalFrames <= 1 ? 0 : totalFrames / safeFps;
          const fade4fSec = 4 / safeFps;
          const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, Math.max(MAIN_AT, ACC_AT) + 0.7);

          const rig = document.getElementById("ktRig");
          if (rig) {{
            rig.style.opacity = "1";
            rig.style.transform = "";
            rig.style.filter = "none";
          }}

          for (const [elId, AT] of [["kt12Whisper", MAIN_AT], ["kt12WhisperSub", ACC_AT]]) {{
            const el = document.getElementById(elId);
            if (!el) continue;
            if (REVEAL_STYLE === "fade") {{
              const pF = timeProgress(tSec, AT, fade4fSec, velvetC2);
              el.style.opacity = String(pF.toFixed(4));
              el.style.transform = `translate3d(0, ${{((1 - pF) * 8).toFixed(2)}}px, 0)`;
            }} else {{
              const pW = timeProgress(tSec, AT, 0.22, velvetC2);
              const s1 = Math.max(0, pW * 124 - 24);
              const s2 = Math.min(100, pW * 124);
              const mask = `linear-gradient(90deg, rgba(0,0,0,1) ${{s1.toFixed(1)}}%, rgba(0,0,0,0) ${{s2.toFixed(1)}}%)`;
              el.style.opacity = String(Math.min(1, pW * 1.6).toFixed(4));
              el.style.webkitMaskImage = mask;
              el.style.maskImage = mask;
              el.style.transform = `translate3d(0, ${{((1 - pW) * 6).toFixed(2)}}px, 0)`;
            }}
          }}

          if (rig) {{
            applyHoldMicroFloat(rig, tSec, MAIN_AT + 0.22, 2.8, 0.012);
            if (totalFrames > 1) applyCleanExit(rig, tSec, clipDurSec, EXIT_DUR);
          }}
        }};
        window.__setFrame(1, 1, 60);
        """
        return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme=theme_mode)

    # `mode="directional_echo"` (`#19 f_01362` `"lặp lại"`):
    # Sharp front accent keyword + 2 stepped upward-right blurred ghost echoes (+10px,-12px)@0.42 & (+20px,-24px)@0.18 + tight negative-leading bottom phrase
    main_text = _prop_or_demo("kt12_whisper_or_directional_echo", props, "main_text", "lặp lại")
    bottom_text = _prop_or_demo("kt12_whisper_or_directional_echo", props, ("accent_text", "sub_text"), "đúng cấu trúc nhịp", required=False)

    hero_px = int(props.get("main_size") or _auto_typo_px(main_text, width, min_px=78, max_px=102, char_factor=0.56))
    bot_px = int(props.get("accent_size") or secondary_text_px(props))

    main_at_s = float(props.get("main_at_s", 0.03))
    echo_at_s = float(props.get("echo_at_s", main_at_s + 0.12))
    accent_at_s = float(props.get("accent_at_s", echo_at_s + 0.10))

    echo_op1 = float(props.get("echo_opacity", 0.42))  # front ghost; the far ghost keeps the 0.18 / 0.42 ratio
    echo_op2 = echo_op1 * (0.18 / 0.42)

    css = _kt_shared_css(pal, width, "center", theme=theme_mode, sec_px=secondary_text_px(props)) + f"""
    .kt12-echo-stack {{
      position: relative;
      display: inline-grid;
      place-items: center;
    }}

    .kt12-echo-layer {{
      grid-area: 1 / 1;
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 800;
      font-size: {hero_px}px;
      line-height: 1.04;
      letter-spacing: -0.04em;
      color: {pal["hex"]};
      white-space: nowrap;
      will-change: transform, opacity, filter;
    }}

    .kt12-echo-front {{
      z-index: 4;
    }}

    .kt12-echo-g1 {{
      z-index: 2;
      filter: blur(2.2px);
    }}

    .kt12-echo-g2 {{
      z-index: 1;
      filter: blur(4.6px);
    }}

    .kt12-echo-bottom {{
      position: relative;
      z-index: 5;
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 700;
      font-size: {bot_px}px;
      line-height: 0.92;
      letter-spacing: -0.025em;
      color: {primary_ink};
      margin-top: -0.46em;
      text-shadow: {hero_shadow};
      will-change: transform, opacity;
    }}
    """

    body = f"""
    <div class="kt-rig" id="ktRig">
      <div class="kt12-echo-stack">
        <div class="kt12-echo-layer kt12-echo-g2 kt-diacritic-safe" id="kt12Echo2" data-ws-follow="kt12Front">{esc(main_text)}</div>
        <div class="kt12-echo-layer kt12-echo-g1 kt-diacritic-safe" id="kt12Echo1" data-ws-follow="kt12Front">{esc(main_text)}</div>
        <div class="kt12-echo-layer kt12-echo-front kt-diacritic-safe" id="kt12Front">{esc(main_text)}</div>
      </div>
      <div class="kt12-echo-bottom kt-diacritic-safe" id="kt12Bottom">{esc(bottom_text)}</div>
      {_kt_optional_pill_html(props)}
    </div>
    """

    js = f"""
    const MAIN_AT = {main_at_s};
    const ECHO_AT = {echo_at_s};
    const ACC_AT = {accent_at_s};
    const EXIT_DUR = {exit_dur_s};
    const GLOW_IN = {json.dumps(pal["glow_inner"])};
    const GLOW_OUT = {json.dumps(pal["glow_outer"])};
    const IS_LIGHT = {json.dumps(is_light)};
    const BASE_SH = {json.dumps(hero_shadow)};

    window.__setFrame = function(frameIdx, totalFrames, fps) {{
      const safeFps = Math.max(1, Number(fps) || 60);
      const clipDurSec = totalFrames <= 1 ? 0 : totalFrames / safeFps;
      const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, ACC_AT + 0.85);

      const rig = document.getElementById("ktRig");
      if (rig) {{
        rig.style.opacity = "1";
        rig.style.transform = "";
        rig.style.filter = "none";
      }}

      const pMain = timeProgress(tSec, MAIN_AT, 0.22, player3Snap);
      const pEcho = timeProgress(tSec, ECHO_AT, 0.24, player3Snap);
      const uGlow = Math.max(0, (tSec - MAIN_AT) / 0.54);
      const hPulse = halationPulse(uGlow);

      const front = document.getElementById("kt12Front");
      if (front) {{
        front.style.opacity = String(pMain.toFixed(4));
        front.style.transform = `translate3d(0, ${{((1 - pMain) * 32).toFixed(2)}}px, 0)`;
        front.style.textShadow = IS_LIGHT
          ? BASE_SH
          : (`0 0 ${{(14 * hPulse).toFixed(1)}}px ${{GLOW_IN}}, ` +
             `0 0 ${{(34 * hPulse).toFixed(1)}}px ${{GLOW_OUT}}, ` +
             BASE_SH);
      }}

      const e1 = document.getElementById("kt12Echo1");
      if (e1) {{
        e1.style.opacity = String(({echo_op1:g} * pEcho).toFixed(4));
        e1.style.transform = `translate3d(${{(10 * pEcho).toFixed(2)}}px, ${{-12 * pEcho}}px, 0)`;
      }}

      const e2 = document.getElementById("kt12Echo2");
      if (e2) {{
        e2.style.opacity = String(({echo_op2:.4g} * pEcho).toFixed(4));
        e2.style.transform = `translate3d(${{(20 * pEcho).toFixed(2)}}px, ${{-24 * pEcho}}px, 0)`;
      }}

      const bot = document.getElementById("kt12Bottom");
      if (bot) {{
        const pB = timeProgress(tSec, ACC_AT, 0.24, player3Snap);
        bot.style.opacity = String(pB.toFixed(4));
        bot.style.transform = `translate3d(0, ${{((1 - pB) * 24).toFixed(2)}}px, 0)`;
      }}

      applyOptionalPillEntrance(tSec, {float(props.get("badge_at_s", accent_at_s + 0.14))}, 0.22);

      if (rig) {{
        applyHoldMicroFloat(rig, tSec, ACC_AT + 0.24, 4.5, 0.024);
        if (totalFrames > 1) applyCleanExit(rig, tSec, clipDurSec, EXIT_DUR);
      }}
    }};
    window.__setFrame(1, 1, 60);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme=theme_mode)


# 13. `kt13_zdepth_giant_editorial_sandwich` (`SIL_ZDEPTH_GIANT`, default 1080x680, z_plane="behind_subject")
def _split_temple_phrase(main_text: str, props: dict[str, Any]) -> tuple[str, str]:
    l_explicit = nfc(props.get("left_text") or "").strip()
    r_explicit = nfc(props.get("right_text") or "").strip()
    if l_explicit and r_explicit:
        return l_explicit, r_explicit
    words = [w for w in nfc(main_text).strip().split() if w]
    if len(words) >= 2:
        mid = max(1, len(words) // 2)
        return " ".join(words[:mid]), " ".join(words[mid:])
    clean = nfc(main_text).strip()
    if len(clean) >= 2:
        mid_c = max(1, len(clean) // 2)
        return clean[:mid_c], clean[mid_c:]
    return clean, ""


def _build_kt13_zdepth_giant_editorial_sandwich(props: dict[str, Any], width: int, height: int) -> str:
    theme_mode, is_light, primary_ink, hero_shadow, _helper_shadow = _kt_theme_tokens(props)
    pal = resolve_jewel_palette(props.get("jewel_accent") or props.get("accent") or "gold", theme=theme_mode)
    align = nfc(props.get("align", "center")).lower()

    main_text = nfc(props.get("main_text", "CHIỀU SÂU")).strip()
    raw_acc = props.get("accent_text")
    accent_text = nfc("Chuẩn Điện Ảnh" if raw_acc is None else raw_acc).strip()
    temple_gap_px = max(0, int(round(float(props.get("temple_gap_px", 0)))))

    font_choice = nfc(props.get("hero_font", "Be Vietnam Pro")).strip().lower()
    hero_font_family = (
        "'Montserrat', 'Be Vietnam Pro', sans-serif"
        if "mont" in font_choice
        else "'Be Vietnam Pro', 'Montserrat', sans-serif"
    )

    def _glyph_units(s: str) -> float:
        total = 0.0
        for ch in s:
            if ch.isspace():
                total += 0.40
            elif ch in "MWĐƯƠỔỖỘỞỠỢỬỮỰẲẴẶẦẤẨẪẬ":
                total += 0.78
            else:
                total += 0.67
        return max(1.0, total)

    pad_side_px = max(24, int(round(54.0 * (width / 1080.0))))
    usable_w = max(420, width - temple_gap_px)
    safe_inner_w = max(300, usable_w - 2 * pad_side_px)  # 972px on 1080px canvas -> x in [54, 1026]

    hero_lines: list[str] = [ln.strip() for ln in main_text.split("\n") if ln.strip()] or [main_text]
    if (
        temple_gap_px == 0
        and len(hero_lines) == 1
        and len(main_text) > 10
        and " " in main_text
        and (_glyph_units(main_text) * 142.0 > safe_inner_w)
    ):
        words_m = main_text.split()
        if len(words_m) >= 2:
            best_split = 1
            best_diff = 1e9
            for sp_i in range(1, len(words_m)):
                l_cand = " ".join(words_m[:sp_i])
                r_cand = " ".join(words_m[sp_i:])
                diff_u = abs(_glyph_units(l_cand) - _glyph_units(r_cand))
                if diff_u < best_diff:
                    best_diff = diff_u
                    best_split = sp_i
            hero_lines = [" ".join(words_m[:best_split]), " ".join(words_m[best_split:])]

    max_line_units = max(_glyph_units(ln) for ln in hero_lines)
    max_safe_px = int((safe_inner_w - 16) / max(max_line_units, 1.0))
    auto_hero = _auto_typo_px(main_text, safe_inner_w, min_px=88, max_px=212, char_factor=0.67, usable_ratio=0.96)
    req_hero = int(props.get("main_size") or auto_hero)
    hero_px = max(84, min(212, req_hero, max_safe_px))
    max_swash_px = int((safe_inner_w - 24) / max(len(accent_text) * 0.54, 1.0)) if accent_text else 102
    swash_px = max(54, min(102, max_swash_px, int(props.get("accent_size") or round(max(136, hero_px) * 0.50))))
    swash_rot_deg = float(props.get("swash_rot_deg", -5.5))

    main_at_s = float(props.get("main_at_s", 0.02))
    # Exact +9f @ 60fps (+0.15s) delayed syllable onset for Swash-Initial Hybrid counterpoint
    accent_at_s = float(props.get("accent_at_s", main_at_s + (9.0 / 60.0)))
    badge_at_s = float(props.get("badge_at_s", accent_at_s + 0.18))
    exit_dur_s = float(props.get("exit_dur_s", 0.14))

    hero_tone = nfc(props.get("hero_tone", "white")).lower()
    hero_color = pal["hex"] if hero_tone == "jewel" else primary_ink

    if temple_gap_px > 0:
        l_part, r_part = _split_temple_phrase(main_text, props)
        hero_inner_html = (
            f'<div class="kt13-temple-row">'
            f'<span class="kt13-temple-half">{esc(l_part)}</span>'
            f'<span class="kt13-temple-half">{esc(r_part)}</span>'
            f'</div>'
        )
    else:
        hero_inner_html = "<br/>".join(esc(ln) for ln in hero_lines)

    swash_html = (
        f'<div class="kt13-swash-counterpoint" id="kt13Swash">{render_swash_hybrid_html_py(accent_text)}</div>'
        if accent_text
        else ""
    )
    pill_html = _kt_optional_pill_html(props)

    css = _kt_shared_css(pal, width, align, theme=theme_mode) + f"""
    .kt13-stage {{
      position: relative;
      width: {width}px;
      height: {height}px;
      padding: 0 {pad_side_px}px;
      box-sizing: border-box;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      will-change: transform, opacity, filter;
    }}

    .kt13-hero-blur-wrap {{
      position: relative;
      z-index: 2;
      max-width: {safe_inner_w}px;
      filter: url(#kt13VertBlur);
      will-change: transform, opacity, filter;
    }}

    /* Giant Z1 Behind-Subject Editorial Line: Safe-margin auto-fit <= 972px, lh 0.80, padding-top 0.28em NFC-safe, 0px stroke */
    .kt13-hero {{
      font-family: {hero_font_family};
      font-weight: 900;
      font-size: {hero_px}px;
      line-height: 0.82;
      letter-spacing: -0.045em;
      color: {hero_color};
      max-width: {safe_inner_w}px;
      box-sizing: border-box;
      padding: 0.28em 8px 0.18em 8px;
      -webkit-text-stroke: 0px transparent !important;
      white-space: nowrap;
      text-align: center;
      -webkit-mask-image: linear-gradient(180deg, #000 0%, #000 66%, rgba(0,0,0,0.12) 100%);
      mask-image: linear-gradient(180deg, #000 0%, #000 66%, rgba(0,0,0,0.12) 100%);
    }}

    .kt13-temple-row {{
      display: inline-flex;
      align-items: baseline;
      justify-content: center;
      column-gap: {temple_gap_px}px;
    }}

    .kt13-temple-half {{
      display: inline-block;
      white-space: nowrap;
    }}

    .kt13-swash-counterpoint {{
      position: relative;
      z-index: 5;
      font-size: {swash_px}px;
      line-height: 1.08;
      color: {pal["hex"]};
      padding: 0.30em 0.24em;
      margin-top: -0.58em;
      -webkit-text-stroke: 0px transparent !important;
      white-space: nowrap;
      will-change: transform, opacity, -webkit-mask-image;
    }}

    .kt13-swash-counterpoint .swash-hybrid-init {{
      color: {pal["bright"]};
    }}
    """

    body = f"""
    <svg width="0" height="0" style="position:absolute;pointer-events:none;" aria-hidden="true">
      <defs>
        <filter id="kt13VertBlur" x="-20%" y="-45%" width="140%" height="190%">
          <feGaussianBlur id="kt13BlurNode" in="SourceGraphic" stdDeviation="0 22" />
        </filter>
      </defs>
    </svg>
    <div class="kt13-stage" id="ktRig">
      <div class="kt13-hero-blur-wrap" id="kt13HeroWrap">
        <div class="kt13-hero" id="kt13Hero">{hero_inner_html}</div>
      </div>
      {swash_html}
      {pill_html}
    </div>
    """

    js = f"""
    const MAIN_AT = {main_at_s};
    const ACC_AT = {accent_at_s};
    const SWASH_ROT = {swash_rot_deg};
    const EXIT_DUR = {exit_dur_s};
    const GLOW_IN = {json.dumps(pal["glow_inner"])};
    const GLOW_OUT = {json.dumps(pal["glow_outer"])};
    const GLOW_AMB = {json.dumps(pal["glow_ambient"])};
    const IS_LIGHT = {json.dumps(is_light)};
    const BASE_SH = {json.dumps(hero_shadow)};

    window.__setFrame = function(frameIdx, totalFrames, fps) {{
      const safeFps = Math.max(1, Number(fps) || 60);
      const settleDurSec = 18.0 / safeFps; // Exact 18f @ 60fps Player-3 Air-Cushion settle
      const clipDurSec = totalFrames <= 1 ? 0 : totalFrames / safeFps;
      const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, ACC_AT + 0.85);

      const rig = document.getElementById("ktRig");
      if (rig) {{
        rig.style.opacity = "1";
        rig.style.transform = "";
        rig.style.filter = "none";
      }}

      const wrap = document.getElementById("kt13HeroWrap");
      const heroEl = document.getElementById("kt13Hero");
      const blurNode = document.getElementById("kt13BlurNode");
      const SAFE_MAX_W = {safe_inner_w};
      if (heroEl) {{
        heroEl.style.transform = "";
        const sw = heroEl.scrollWidth || 0;
        if (sw > SAFE_MAX_W) {{
          heroEl.style.transform = `scale(${{(SAFE_MAX_W / sw).toFixed(4)}})`;
          heroEl.style.transformOrigin = "center center";
        }}
      }}
      if (wrap) {{
        const pM = timeProgress(tSec, MAIN_AT, settleDurSec, player3Snap);
        const blurY = 22.0 * (1.0 - pM);
        wrap.style.opacity = String((pM > 0 ? Math.min(1.0, pM * 1.35) : 0).toFixed(4));
        wrap.style.transform = `translate3d(0, ${{((1.0 - pM) * 48.0).toFixed(2)}}px, 0) scale(${{(0.94 + 0.06 * pM).toFixed(4)}})`;
        if (blurNode) {{
          blurNode.setAttribute("stdDeviation", `0 ${{blurY.toFixed(2)}}`);
        }}
      }}

      const swash = document.getElementById("kt13Swash");
      if (swash) {{
        const pS = timeProgress(tSec, ACC_AT, 0.30, velvetC2);
        const uGlow = Math.max(0, (tSec - ACC_AT) / 0.54);
        const hPulse = halationPulse(uGlow);
        const stopSolid = Math.max(0, pS * 128 - 28);
        const stopFade = Math.min(100, pS * 128);
        const hMask = `linear-gradient(90deg, rgba(0,0,0,1) ${{stopSolid.toFixed(1)}}%, rgba(0,0,0,0) ${{stopFade.toFixed(1)}}%)`;
        swash.style.opacity = String((pS > 0 ? Math.min(1.0, pS * 1.4) : 0).toFixed(4));
        swash.style.webkitMaskImage = hMask;
        swash.style.maskImage = hMask;
        swash.style.transform = `rotate(${{SWASH_ROT.toFixed(2)}}deg) translate3d(${{((1.0 - pS) * -18.0).toFixed(2)}}px, ${{((1.0 - pS) * 12.0).toFixed(2)}}px, 0)`;
        swash.style.textShadow = IS_LIGHT
          ? BASE_SH
          : (`0 0 ${{(14 * hPulse).toFixed(1)}}px ${{GLOW_IN}}, ` +
             `0 0 ${{(36 * hPulse).toFixed(1)}}px ${{GLOW_OUT}}, ` +
             `0 0 ${{(68 * hPulse).toFixed(1)}}px ${{GLOW_AMB}}, ` +
             BASE_SH);
      }}

      applyOptionalPillEntrance(tSec, {badge_at_s}, 0.22);

      if (rig) {{
        applyHoldMicroFloat(rig, tSec, ACC_AT + 0.26, 4.0, 0.020);
        if (totalFrames > 1) applyCleanExit(rig, tSec, clipDurSec, EXIT_DUR);
      }}
    }};
    window.__setFrame(1, 1, 60);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme=theme_mode)


# 14. `kt14_luminance_blend_invert_kinetic` (`SIL_BLEND_INVERT`, default 1080x560)
def _build_kt14_luminance_blend_invert_kinetic(props: dict[str, Any], width: int, height: int) -> str:
    blend_mode = nfc(props.get("blend_mode", "difference")).strip().lower()
    if blend_mode not in ("difference", "exclusion", "overlay_guarded"):
        blend_mode = "difference"
    is_pure_invert = blend_mode in ("difference", "exclusion")

    align = nfc(props.get("align", "center")).lower()
    flex_align = {"left": "flex-start", "right": "flex-end"}.get(align, "center")
    text_align = {"left": "left", "right": "right"}.get(align, "center")

    main_text = nfc(props.get("main_text", "TÁCH KHỐI THẬT")).strip()
    raw_tag = props.get("tag_text")
    if raw_tag is None:
        raw_tag = props.get("sub_text") if "sub_text" in props else props.get("kicker", "01 // TƯƠNG PHẢN QUANG HỌC")
    tag_text = nfc(raw_tag).strip()

    hero_px = max(
        96,
        min(
            156,
            int(props.get("main_size") or _auto_typo_px(main_text, width, min_px=96, max_px=156, char_factor=0.56, usable_ratio=0.88)),
        ),
    )
    tag_px = _legible_px(props.get("tag_size") or secondary_text_px(props))

    tag_at_s = float(props.get("tag_at_s", props.get("kicker_at_s", 0.01)))
    main_at_s = float(props.get("main_at_s", 0.04 if tag_text else 0.02))
    exit_dur_s = float(props.get("exit_dur_s", 0.14))

    pal = resolve_jewel_palette(props.get("jewel_accent") or props.get("accent") or "gold", theme="dark")
    # Pure #FAFAFA with ZERO shadow/glow when difference/exclusion so |B - S| math is razor-clean!
    tag_color = "#FAFAFA" if is_pure_invert else pal["hex"]
    hero_shadow_css = "none" if is_pure_invert else "0 6px 18px rgba(0, 0, 0, 0.36)"

    tag_html = f'<div class="kt14-tag" id="kt14Tag">{esc(tag_text)}</div>' if tag_text else ""

    css = f"""
    .kt14-rig {{
      position: relative;
      width: {int(width * 0.94)}px;
      display: flex;
      flex-direction: column;
      align-items: {flex_align};
      justify-content: center;
      text-align: {text_align};
      padding: 18px 28px;
      will-change: transform, opacity;
    }}

    .kt14-tag {{
      font-family: 'Studio Mono', 'Be Vietnam Pro', monospace;
      font-weight: 600;
      font-size: {tag_px}px;
      line-height: 1.15;
      letter-spacing: 0.04em;
      color: {tag_color};
      padding: 0.24em 0.18em;
      margin-bottom: -0.18em;
      -webkit-text-stroke: 0px transparent !important;
      text-shadow: none !important;
      box-shadow: none !important;
      filter: url(#kt14TagBlur);
      will-change: transform, opacity, filter;
    }}

    .kt14-hero {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 900;
      font-size: {hero_px}px;
      line-height: 0.90;
      letter-spacing: -0.035em;
      color: #FAFAFA;
      padding: 0.30em 0.24em;
      -webkit-text-stroke: 0px transparent !important;
      text-shadow: {hero_shadow_css} !important;
      box-shadow: none !important;
      white-space: {"nowrap" if len(main_text) <= 18 and "\\n" not in main_text else "normal"};
      filter: url(#kt14HeroBlur);
      will-change: transform, opacity, filter;
    }}
    """

    body = f"""
    <svg width="0" height="0" style="position:absolute;pointer-events:none;" aria-hidden="true">
      <defs>
        <filter id="kt14HeroBlur" x="-35%" y="-25%" width="170%" height="150%">
          <feGaussianBlur id="kt14BlurNode" in="SourceGraphic" stdDeviation="36 0" />
        </filter>
        <filter id="kt14TagBlur" x="-35%" y="-25%" width="170%" height="150%">
          <feGaussianBlur id="kt14TagBlurNode" in="SourceGraphic" stdDeviation="24 0" />
        </filter>
      </defs>
    </svg>
    <div class="kt14-rig" id="ktRig">
      {tag_html}
      <div class="kt14-hero" id="kt14Hero">{esc(main_text)}</div>
    </div>
    """

    js = f"""
    const TAG_AT = {tag_at_s};
    const MAIN_AT = {main_at_s};
    const EXIT_DUR = {exit_dur_s};

    window.__setFrame = function(frameIdx, totalFrames, fps) {{
      const safeFps = Math.max(1, Number(fps) || 60);
      const glideDurSec = 15.0 / safeFps; // Exact 15f @ 60fps cubic-bezier(0.16, 1, 0.3, 1)
      const clipDurSec = totalFrames <= 1 ? 0 : totalFrames / safeFps;
      const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, MAIN_AT + 0.75);

      const rig = document.getElementById("ktRig");
      if (rig) {{
        rig.style.opacity = "1";
        rig.style.transform = "";
      }}

      const tag = document.getElementById("kt14Tag");
      const tagBlur = document.getElementById("kt14TagBlurNode");
      if (tag) {{
        const pT = timeProgress(tSec, TAG_AT, glideDurSec, velvetC2);
        tag.style.opacity = String((pT > 0 ? Math.min(0.94, pT * 1.35) : 0).toFixed(4));
        tag.style.transform = `translate3d(${{((1.0 - pT) * -32.0).toFixed(2)}}px, 0, 0)`;
        if (tagBlur) {{
          tagBlur.setAttribute("stdDeviation", `${{(24.0 * (1.0 - pT)).toFixed(2)}} 0`);
        }}
      }}

      const hero = document.getElementById("kt14Hero");
      const heroBlur = document.getElementById("kt14BlurNode");
      if (hero) {{
        const pM = timeProgress(tSec, MAIN_AT, glideDurSec, velvetC2);
        const dx = (1.0 - pM) * -44.0;
        const stdX = 36.0 * (1.0 - pM);
        hero.style.opacity = String((pM > 0 ? Math.min(1.0, pM * 1.45) : 0).toFixed(4));
        hero.style.transform = `translate3d(${{dx.toFixed(2)}}px, 0, 0)`;
        if (heroBlur) {{
          heroBlur.setAttribute("stdDeviation", `${{stdX.toFixed(2)}} 0`);
        }}
      }}

      if (rig) {{
        applyHoldMicroFloat(rig, tSec, MAIN_AT + glideDurSec, 3.2, 0.016);
        if (totalFrames > 1 && clipDurSec > EXIT_DUR * 1.6 && tSec > clipDurSec - EXIT_DUR) {{
          const uEx = Math.max(0, Math.min(1, (tSec - (clipDurSec - EXIT_DUR)) / EXIT_DUR));
          const eEx = solveCubicBezier(0.38, 0.0, 1.0, 1.0, uEx);
          rig.style.opacity = String(Math.max(0, 1.0 - eEx).toFixed(4));
          rig.style.transform = `${{rig.style.transform || ""}} translate3d(${{(28.0 * eEx).toFixed(2)}}px, 0, 0)`;
          if (heroBlur) {{
            heroBlur.setAttribute("stdDeviation", `${{(24.0 * eEx).toFixed(2)}} 0`);
          }}
        }}
      }}
    }};
    window.__setFrame(1, 1, 60);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme="dark")


# 15. `kt15_clone_wall_3d_strobe_hook` (`SIL_3D_WALL_STROBE`, default 1080x680)
def _build_kt15_clone_wall_3d_strobe_hook(props: dict[str, Any], width: int, height: int) -> str:
    theme_mode, is_light, _primary_ink, hero_shadow, _helper_shadow = _kt_theme_tokens(props)
    pal = resolve_jewel_palette(props.get("jewel_accent") or props.get("accent") or "ice_cyan", theme=theme_mode)

    wall_side = nfc(props.get("wall_side", "right")).strip().lower()
    is_left_wall = wall_side == "left"
    rot_y = float(props.get("rot_y_deg", 22.0 if is_left_wall else -22.0))
    rot_x = float(props.get("rot_x_deg", 10.0))
    skew_y = float(props.get("skew_y_deg", 7.0 if is_left_wall else -7.0))

    main_text = nfc(props.get("main_text", "PHÂN THÂN")).strip()
    raw_acc = props.get("accent_text")
    accent_text = nfc("Chuẩn Nhịp Điện Ảnh" if raw_acc is None else raw_acc).strip()

    hero_px = max(  # v10.0.0: max 164 -> 146: the wall tilt pushed a 164 px "PHÂN THÂN" past the plate's right edge
        128,
        min(
            146,
            int(props.get("main_size") or _auto_typo_px(main_text, width, min_px=128, max_px=146, char_factor=0.58, usable_ratio=0.84)),
        ),
    )
    sub_px = _legible_px(props.get("accent_size", 72))
    uppercase_css = "uppercase" if bool(props.get("uppercase", True)) else "none"

    main_at_s = float(props.get("main_at_s", 0.0))
    accent_at_s = float(props.get("accent_at_s", main_at_s + 0.14))
    exit_dur_s = float(props.get("exit_dur_s", 0.14))

    swash_sub_html = (
        f'<div class="kt15-sub kt-diacritic-safe" id="kt15Sub">{render_swash_hybrid_html_py(accent_text)}</div>'
        if accent_text
        else ""
    )

    css = _kt_shared_css(pal, width, "center", theme=theme_mode) + f"""
    .kt15-stage {{
      position: relative;
      width: {width}px;
      height: {height}px;
      display: flex;
      align-items: center;
      justify-content: center;
      will-change: transform, opacity, filter;
    }}

    .kt15-wall-plane {{
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      transform-style: preserve-3d;
      transform: perspective(850px) rotateY({rot_y:.2f}deg) rotateX({rot_x:.2f}deg) skewY({skew_y:.2f}deg);
      will-change: transform, opacity;
    }}

    .kt15-hero {{
      font-family: 'Be Vietnam Pro', 'Montserrat', sans-serif;
      font-weight: 900;
      font-size: {hero_px}px;
      line-height: 0.88;
      letter-spacing: -0.035em;
      text-transform: {uppercase_css};
      color: #FFFFFF;
      padding: 0.30em 0.24em;
      -webkit-text-stroke: 0px transparent !important;
      white-space: {"nowrap" if len(main_text) <= 16 and "\\n" not in main_text else "normal"};
      will-change: opacity, text-shadow, transform;
    }}

    .kt15-sub {{
      font-size: {sub_px}px;
      line-height: 1.08;
      color: {pal["hex"]};
      margin-top: -0.44em;
      white-space: nowrap;
      will-change: opacity, transform, -webkit-mask-image;
    }}

    .kt15-sub .swash-hybrid-init {{
      color: {pal["bright"]};
    }}
    """

    body = f"""
    <div class="kt15-stage" id="ktRig">
      <div class="kt15-wall-plane" id="kt15Plane">
        <div class="kt15-hero" id="kt15Hero">{esc(main_text)}</div>
        {swash_sub_html}
      </div>
    </div>
    """

    js = f"""
    const MAIN_AT = {main_at_s};
    const ACC_AT = {accent_at_s};
    const EXIT_DUR = {exit_dur_s};
    const ROT_Y = {rot_y};
    const ROT_X = {rot_x};
    const SKEW_Y = {skew_y};
    const GLOW_IN = {json.dumps(pal["glow_inner"])};
    const GLOW_OUT = {json.dumps(pal["glow_outer"])};
    const BASE_SH = {json.dumps(hero_shadow)};
    // Authentic @__dviet 7668334908615560469 2-Frame Strobe (12f @ 60fps -> lock at 1.0)
    const STROBE_SEQ = [1.0, 0.12, 1.0, 0.05, 0.88, 0.25, 1.0];

    window.__setFrame = function(frameIdx, totalFrames, fps) {{
      const safeFps = Math.max(1, Number(fps) || 60);
      const clipDurSec = totalFrames <= 1 ? 0 : totalFrames / safeFps;
      const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, ACC_AT + 0.75);

      const rig = document.getElementById("ktRig");
      if (rig) {{
        rig.style.opacity = "1";
        rig.style.transform = "";
        rig.style.filter = "none";
      }}

      const relFrames = (tSec - MAIN_AT) * safeFps;
      const hero = document.getElementById("kt15Hero");
      if (hero) {{
        if (relFrames < -0.01) {{
          hero.style.opacity = "0";
        }} else {{
          const fInt = Math.max(0, Math.floor(relFrames + 1e-4));
          const stepIdx = fInt < 12 ? Math.min(5, Math.floor(fInt / 2)) : 6;
          const strobeOp = STROBE_SEQ[stepIdx];
          // +-5px -> 0px RGB split damped cleanly across 12f
          const rgbSplit = fInt < 12 ? (5.0 * (1.0 - fInt / 12.0) * (fInt % 2 === 0 ? 1.0 : -1.0)) : 0.0;
          hero.style.opacity = String(strobeOp.toFixed(4));
          const wonderGlow = `0 0 14px rgba(255, 255, 255, 0.72), 0 0 28px ${{GLOW_IN}}, 0 0 56px ${{GLOW_OUT}}, ${{BASE_SH}}`;
          if (Math.abs(rgbSplit) > 0.05) {{
            hero.style.textShadow = `${{(-rgbSplit).toFixed(2)}}px 0 0 rgba(0, 240, 255, 0.90), ${{rgbSplit.toFixed(2)}}px 0 0 rgba(255, 42, 84, 0.90), ${{wonderGlow}}`;
          }} else {{
            hero.style.textShadow = wonderGlow;
          }}
        }}
      }}

      const sub = document.getElementById("kt15Sub");
      if (sub) {{
        const pSub = timeProgress(tSec, ACC_AT, 0.28, velvetC2);
        const s1 = Math.max(0, pSub * 128 - 28);
        const s2 = Math.min(100, pSub * 128);
        const mask = `linear-gradient(90deg, rgba(0,0,0,1) ${{s1.toFixed(1)}}%, rgba(0,0,0,0) ${{s2.toFixed(1)}}%)`;
        sub.style.opacity = String((pSub > 0 ? Math.min(1.0, pSub * 1.35) : 0).toFixed(4));
        sub.style.webkitMaskImage = mask;
        sub.style.maskImage = mask;
        sub.style.transform = `translate3d(0, ${{((1.0 - pSub) * 16.0).toFixed(2)}}px, 0)`;
        sub.style.textShadow = `0 0 16px ${{GLOW_IN}}, 0 0 34px ${{GLOW_OUT}}, ${{BASE_SH}}`;
      }}

      const plane = document.getElementById("kt15Plane");
      if (plane && relFrames >= 0) {{
        const pSettle = Math.min(1.0, Math.max(0.0, relFrames / 14.0));
        const eS = velvetC2(pSettle);
        const breathe = relFrames > 14 ? Math.sin((relFrames - 14) / safeFps * 2.4) * 1.2 : 0.0;
        const sc = 1.08 - 0.08 * eS;
        plane.style.transform = `perspective(850px) rotateY(${{(ROT_Y + breathe).toFixed(2)}}deg) rotateX(${{ROT_X.toFixed(2)}}deg) skewY(${{SKEW_Y.toFixed(2)}}deg) scale(${{sc.toFixed(4)}})`;
      }}

      if (rig && totalFrames > 1) {{
        applyCleanExit(rig, tSec, clipDurSec, EXIT_DUR);
      }}
    }};
    window.__setFrame(1, 1, 60);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme=theme_mode)


# 16. `kt16_shutter_polaroid_flash_finisher` (`SIL_POLAROID_FINISHER`, default 1080x1920)
def _build_kt16_shutter_polaroid_flash_finisher(props: dict[str, Any], width: int, height: int) -> str:
    pal = resolve_jewel_palette(props.get("jewel_accent") or props.get("accent") or "gold", theme="light")
    caption_text = nfc(
        props.get("caption_text") or props.get("main_text") or props.get("accent_text") or "Khoảnh Khắc Thật"
    ).strip()
    meta_stamp = nfc(props.get("meta_stamp", "REC • 60FPS")).strip()

    raw_snap = props.get("snapshot_data_uri") or props.get("snapshot_path") or props.get("image_src")
    has_snapshot = bool(raw_snap and str(raw_snap).strip())
    snap_uri = image_to_safe_data_url(raw_snap, fallback_variant="after", fallback_label="POLAROID") if has_snapshot else ""

    tilt_deg = float(props.get("tilt_deg", -3.5))
    center_x = float(props.get("center_x", 540.0)) * (width / 1080.0)
    center_y = float(props.get("center_y", 930.0)) * (height / 1920.0)
    card_w = int(round(760 * (width / 1080.0)))
    card_h = int(round(960 * (height / 1920.0)))
    pad_top = int(round(34 * (height / 1920.0)))
    pad_side = int(round(34 * (width / 1080.0)))
    pad_bot = int(round(148 * (height / 1920.0)))
    cap_px = _legible_px(props.get("caption_size") or secondary_text_px(props), width / 1080.0)
    stamp_px = _legible_px(secondary_text_px(props), width / 1080.0)

    start_at_s = float(props.get("start_at_s", props.get("main_at_s", 0.0)))
    exit_dur_s = float(props.get("exit_dur_s", 0.14))

    swash_caption_html = render_swash_hybrid_html_py(
        caption_text, rest_font_family="'Playfair Display', 'Be Vietnam Pro', Georgia, serif"
    )

    if has_snapshot:
        aperture_inner_html = f'<img class="kt16-snap-img" id="kt16SnapImg" src="{snap_uri}" alt="" />'
    else:
        aperture_inner_html = f"""
        <div class="kt16-studio-window" id="kt16StudioWin">
          <span class="kt16-vf-corner kt16-vf-tl"></span>
          <span class="kt16-vf-corner kt16-vf-tr"></span>
          <span class="kt16-vf-corner kt16-vf-bl"></span>
          <span class="kt16-vf-corner kt16-vf-br"></span>
          <div class="kt16-sheen"></div>
          <div class="kt16-stamp">{esc(meta_stamp)}</div>
        </div>
        """

    css = f"""
    .kt16-root {{
      position: relative;
      width: {width}px;
      height: {height}px;
      background: transparent;
      overflow: hidden;
    }}

    .kt16-shutter-flash {{
      position: absolute;
      inset: 0;
      z-index: 20;
      pointer-events: none;
      opacity: 0;
      background: radial-gradient(circle at 50% 48%, #FFFFFF 0%, rgba(255, 255, 255, 0.94) 62%, rgba(224, 242, 254, 0.78) 100%);
      will-change: opacity, background;
    }}

    .kt16-polaroid {{
      position: absolute;
      left: {center_x:.1f}px;
      top: {center_y:.1f}px;
      width: {card_w}px;
      height: {card_h}px;
      padding: {pad_top}px {pad_side}px {pad_bot}px {pad_side}px;
      background: #F5F2EB;
      border-radius: 8px;
      box-shadow:
        0 38px 86px rgba(0, 0, 0, 0.62),
        0 14px 30px rgba(0, 0, 0, 0.36),
        inset 0 1px 0 rgba(255, 255, 255, 0.88);
      transform: translate(-50%, -50%) rotate({tilt_deg:.2f}deg);
      z-index: 10;
      will-change: transform, opacity, filter, background-color, box-shadow;
    }}

    .kt16-aperture {{
      position: relative;
      width: 100%;
      height: 100%;
      border-radius: 4px;
      overflow: hidden;
      background: {"#0C1017" if has_snapshot else "rgba(12, 18, 26, 0.14)"};
      box-shadow: inset 0 0 0 1.5px rgba(24, 24, 27, 0.14), inset 0 10px 26px rgba(0, 0, 0, 0.24);
    }}

    .kt16-snap-img {{
      width: 100%;
      height: 100%;
      object-fit: cover;
      display: block;
      will-change: filter, transform;
    }}

    .kt16-studio-window {{
      position: relative;
      width: 100%;
      height: 100%;
    }}

    .kt16-vf-corner {{
      position: absolute;
      width: 26px;
      height: 26px;
      border-color: rgba(255, 255, 255, 0.76);
      border-style: solid;
    }}
    .kt16-vf-tl {{ top: 22px; left: 22px; border-width: 2.5px 0 0 2.5px; }}
    .kt16-vf-tr {{ top: 22px; right: 22px; border-width: 2.5px 2.5px 0 0; }}
    .kt16-vf-bl {{ bottom: 22px; left: 22px; border-width: 0 0 2.5px 2.5px; }}
    .kt16-vf-br {{ bottom: 22px; right: 22px; border-width: 0 2.5px 2.5px 0; }}

    .kt16-sheen {{
      position: absolute;
      inset: -20%;
      background: linear-gradient(125deg, rgba(255,255,255,0) 36%, rgba(255,255,255,0.16) 49%, rgba(255,255,255,0) 62%);
      pointer-events: none;
    }}

    .kt16-stamp {{
      position: absolute;
      top: 24px;
      left: 60px;
      font-family: 'Studio Mono', 'Be Vietnam Pro', monospace;
      font-weight: 700;
      font-size: {stamp_px}px;
      letter-spacing: 0.12em;
      color: rgba(255, 255, 255, 0.86);
      text-shadow: 0 2px 8px rgba(0, 0, 0, 0.45);
    }}

    .kt16-footer {{
      position: absolute;
      left: {pad_side}px;
      right: {pad_side}px;
      bottom: 0;
      height: {pad_bot}px;
      display: flex;
      align-items: center;
      justify-content: center;
    }}

    .kt16-caption {{
      font-size: {cap_px}px;
      line-height: 1.08;
      color: #18181B;
      padding: 0.24em 0.20em;
      -webkit-text-stroke: 0px transparent !important;
      white-space: nowrap;
      will-change: opacity, -webkit-mask-image, transform;
    }}

    .kt16-caption .swash-hybrid-init {{
      color: {pal["hex"]};
    }}
    """

    body = f"""
    <div class="kt16-root" id="ktRig">
      <div class="kt16-polaroid" id="kt16Card">
        <div class="kt16-aperture" id="kt16Aperture">
          {aperture_inner_html}
        </div>
        <div class="kt16-footer">
          <div class="kt16-caption" id="kt16Caption">{swash_caption_html}</div>
        </div>
      </div>
      <div class="kt16-shutter-flash" id="kt16Flash"></div>
    </div>
    """

    js = f"""
    const START_AT = {start_at_s};
    const TILT_DEG = {tilt_deg};
    const EXIT_DUR = {exit_dur_s};

    window.__setFrame = function(frameIdx, totalFrames, fps) {{
      const safeFps = Math.max(1, Number(fps) || 60);
      const clipDurSec = totalFrames <= 1 ? 0 : totalFrames / safeFps;
      const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, START_AT + 0.85);
      const relF = (tSec - START_AT) * safeFps;

      const rig = document.getElementById("ktRig");
      const flash = document.getElementById("kt16Flash");
      const card = document.getElementById("kt16Card");
      const snap = document.getElementById("kt16SnapImg");
      const aperture = document.getElementById("kt16Aperture");
      const cap = document.getElementById("kt16Caption");

      if (rig) {{
        rig.style.opacity = "1";
        rig.style.transform = "";
        rig.style.filter = "none";
      }}

      if (relF < -0.01) {{
        if (flash) flash.style.opacity = "0";
        if (card) card.style.opacity = "0";
        return;
      }}

      // Phase 1 (f0..f3): Camera shutter white flash
      if (relF < 4.0) {{
        const uFl = Math.max(0, Math.min(1, relF / 4.0));
        if (flash) {{
          flash.style.background = "radial-gradient(circle at 50% 48%, #FFFFFF 0%, rgba(255,255,255,0.96) 65%, rgba(240,249,255,0.82) 100%)";
          flash.style.opacity = String((0.96 - 0.18 * uFl).toFixed(4));
        }}
        if (card) {{
          card.style.opacity = "1";
          card.style.backgroundColor = "#FFFFFF";
          card.style.transform = `translate(-50%, -50%) rotate(1.80deg) scale(1.20)`;
          card.style.filter = "brightness(1.65)";
        }}
        if (cap) cap.style.opacity = "0";
      }}
      // Phase 2 (f4..f7): X-ray cyan-black negative invert
      else if (relF < 8.0) {{
        const uXr = (relF - 4.0) / 4.0;
        if (flash) {{
          flash.style.background = "radial-gradient(circle at 50% 48%, rgba(34, 211, 238, 0.34) 0%, rgba(3, 19, 26, 0.72) 100%)";
          flash.style.opacity = String((0.68 * (1.0 - 0.55 * uXr)).toFixed(4));
        }}
        if (card) {{
          card.style.opacity = "1";
          card.style.backgroundColor = "#06131A";
          card.style.boxShadow = "0 0 46px rgba(34, 211, 238, 0.65), inset 0 0 0 2.5px #38F6FF";
          card.style.transform = `translate(-50%, -50%) rotate(${{(1.2 - 2.0 * uXr).toFixed(2)}}deg) scale(${{(1.18 - 0.04 * uXr).toFixed(4)}})`;
          card.style.filter = "none";
        }}
        if (snap) {{
          snap.style.filter = "invert(1) hue-rotate(172deg) saturate(1.85) contrast(1.32)";
        }} else if (aperture) {{
          aperture.style.background = "rgba(4, 26, 36, 0.78)";
        }}
        if (cap) cap.style.opacity = "0";
      }}
      // Phase 3 (f8..f24+): cubic-bezier(0.16, 1, 0.3, 1) settle into -3.5deg #F5F2EB Polaroid + ink signature
      else {{
        const uSettle = Math.max(0.0, Math.min(1.0, (relF - 8.0) / 16.0));
        const eS = velvetC2(uSettle); // exact cubic-bezier(0.16, 1.0, 0.30, 1.0)
        if (flash) {{
          flash.style.opacity = String(Math.max(0.0, 0.22 * (1.0 - eS * 2.2)).toFixed(4));
        }}
        const rotNow = 1.2 * (1.0 - eS) + TILT_DEG * eS;
        const scNow = 1.14 * (1.0 - eS) + 1.00 * eS;
        const dyNow = -22.0 * (1.0 - eS);
        const holdFloat = relF > 24.0 ? Math.sin((relF - 24.0) / safeFps * 2.1) * 3.0 : 0.0;
        if (card) {{
          card.style.opacity = "1";
          card.style.backgroundColor = "#F5F2EB";
          card.style.boxShadow = "0 38px 86px rgba(0, 0, 0, 0.62), 0 14px 30px rgba(0, 0, 0, 0.36), inset 0 1px 0 rgba(255, 255, 255, 0.88)";
          card.style.filter = "none";
          card.style.transform = `translate(-50%, calc(-50% + ${{(dyNow + holdFloat).toFixed(2)}}px)) rotate(${{rotNow.toFixed(2)}}deg) scale(${{scNow.toFixed(4)}})`;
        }}
        if (snap) {{
          snap.style.filter = "none";
        }} else if (aperture) {{
          aperture.style.background = "rgba(12, 18, 26, 0.14)";
        }}
        if (cap) {{
          const uInk = Math.max(0.0, Math.min(1.0, (relF - 12.0) / 18.0));
          const eInk = velvetC2(uInk);
          const s1 = Math.max(0.0, eInk * 126.0 - 26.0);
          const s2 = Math.min(100.0, eInk * 126.0);
          const inkMask = `linear-gradient(90deg, rgba(0,0,0,1) ${{s1.toFixed(1)}}%, rgba(0,0,0,0) ${{s2.toFixed(1)}}%)`;
          cap.style.opacity = String((eInk > 0 ? Math.min(1.0, eInk * 1.5) : 0).toFixed(4));
          cap.style.webkitMaskImage = inkMask;
          cap.style.maskImage = inkMask;
          cap.style.transform = `translate3d(${{((1.0 - eInk) * -10.0).toFixed(2)}}px, 0, 0)`;
        }}
      }}

      if (rig && totalFrames > 1) {{
        applyCleanExit(rig, tSec, clipDurSec, EXIT_DUR);
      }}
    }};
    window.__setFrame(1, 1, 60);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme="light")


# ---------------------------------------------------------------------------
# v8.1: 6 High-Retention Podcast Amber Orbit Templates (`kt17`..`kt22`, @2x DPR 60fps)
# ---------------------------------------------------------------------------

def _podcast_warm_amber_svg_fallback(variant: str = "showcase_card", label: str = "") -> str:
    """Warm-obsidian & golden-amber / metallic-silver SVG artwork fallbacks for kt17..kt22."""
    lbl = esc(label)
    if variant == "avatar_1":
        svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120">
          <defs>
            <radialGradient id="a1" cx="35%" cy="28%" r="72%">
              <stop offset="0%" stop-color="#FFD466"/>
              <stop offset="58%" stop-color="#FF8418"/>
              <stop offset="100%" stop-color="#2B1406"/>
            </radialGradient>
          </defs>
          <rect width="120" height="120" rx="60" fill="url(#a1)"/>
          <circle cx="60" cy="46" r="19" fill="#FFF7EB"/>
          <path d="M28 104 C28 80 42 70 60 70 C78 70 92 80 92 104 Z" fill="#FFF7EB" fill-opacity="0.92"/>
        </svg>"""
    elif variant == "avatar_2":
        svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120">
          <defs>
            <radialGradient id="a2" cx="40%" cy="30%" r="72%">
              <stop offset="0%" stop-color="#3B2414"/>
              <stop offset="65%" stop-color="#191310"/>
              <stop offset="100%" stop-color="#0A090C"/>
            </radialGradient>
            <linearGradient id="mic" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stop-color="#FFD466"/>
              <stop offset="100%" stop-color="#FF6B08"/>
            </linearGradient>
          </defs>
          <rect width="120" height="120" rx="60" fill="url(#a2)"/>
          <rect x="46" y="26" width="28" height="44" rx="14" fill="url(#mic)"/>
          <path d="M34 58 C34 74 45 84 60 84 C75 84 86 74 86 58" fill="none" stroke="#FFB43B" stroke-width="5.5" stroke-linecap="round"/>
          <line x1="60" y1="84" x2="60" y2="98" stroke="#FFB43B" stroke-width="5.5" stroke-linecap="round"/>
          <line x1="46" y1="98" x2="74" y2="98" stroke="#FFB43B" stroke-width="5.5" stroke-linecap="round"/>
        </svg>"""
    elif variant == "avatar_3":
        svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120">
          <defs>
            <linearGradient id="a3" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stop-color="#FF9A2E"/>
              <stop offset="55%" stop-color="#C84604"/>
              <stop offset="100%" stop-color="#1B0E08"/>
            </linearGradient>
          </defs>
          <rect width="120" height="120" rx="60" fill="url(#a3)"/>
          <path d="M60 22 L68 48 L95 54 L68 62 L60 88 L52 62 L25 54 L52 48 Z" fill="#FFFDF7"/>
          <circle cx="88" cy="30" r="5" fill="#FFE299"/>
        </svg>"""
    elif variant == "collab_left":
        svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 420">
          <defs>
            <linearGradient id="clbg" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stop-color="#3A2212"/>
              <stop offset="52%" stop-color="#1C1310"/>
              <stop offset="100%" stop-color="#0B090C"/>
            </linearGradient>
            <radialGradient id="clglow" cx="68%" cy="28%" r="62%">
              <stop offset="0%" stop-color="#FFB43B" stop-opacity="0.62"/>
              <stop offset="55%" stop-color="#FF6B08" stop-opacity="0.24"/>
              <stop offset="100%" stop-color="#0B090C" stop-opacity="0"/>
            </radialGradient>
          </defs>
          <rect width="420" height="420" fill="url(#clbg)"/>
          <rect width="420" height="420" fill="url(#clglow)"/>
          <circle cx="210" cy="158" r="64" fill="#FDE6C4" fill-opacity="0.92"/>
          <path d="M98 395 C106 292 148 256 210 256 C272 256 314 292 322 395 Z" fill="#2A1C16"/>
          <rect x="192" y="252" width="36" height="62" rx="18" fill="#141418" stroke="#FFB43B" stroke-width="3"/>
          <text x="210" y="392" text-anchor="middle" fill="rgba(255,220,170,0.68)" font-family="sans-serif" font-weight="700" font-size="18" letter-spacing="3">{lbl or "CREATOR"}</text>
        </svg>"""
    elif variant == "collab_right":
        svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 420">
          <defs>
            <linearGradient id="crbg" x1="0" y1="0" x2="0.8" y2="1">
              <stop offset="0%" stop-color="#F1F3F6"/>
              <stop offset="48%" stop-color="#CFD5DE"/>
              <stop offset="100%" stop-color="#8C939F"/>
            </linearGradient>
            <linearGradient id="crfig" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stop-color="#4A505A"/>
              <stop offset="100%" stop-color="#1E2026"/>
            </linearGradient>
          </defs>
          <rect width="420" height="420" fill="url(#crbg)"/>
          <circle cx="210" cy="154" r="68" fill="url(#crfig)"/>
          <path d="M68 420 C76 294 134 252 210 252 C286 252 344 294 352 420 Z" fill="url(#crfig)"/>
        </svg>"""
    else:
        # Warm editorial golden-peach studio showcase card fallback (matches #11-#12)
        svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 860 470">
          <defs>
            <linearGradient id="scbg" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stop-color="#FFE0BC"/>
              <stop offset="48%" stop-color="#F3B882"/>
              <stop offset="100%" stop-color="#9A4918"/>
            </linearGradient>
            <radialGradient id="scsun" cx="28%" cy="22%" r="68%">
              <stop offset="0%" stop-color="#FFF5E1" stop-opacity="0.85"/>
              <stop offset="60%" stop-color="#FF9A36" stop-opacity="0.22"/>
              <stop offset="100%" stop-color="#2A1205" stop-opacity="0"/>
            </radialGradient>
            <linearGradient id="couch" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stop-color="#D95D16"/>
              <stop offset="100%" stop-color="#6B2506"/>
            </linearGradient>
          </defs>
          <rect width="860" height="470" fill="url(#scbg)"/>
          <rect width="860" height="470" fill="url(#scsun)"/>
          <rect x="64" y="286" width="732" height="148" rx="34" fill="url(#couch)"/>
          <circle cx="330" cy="196" r="44" fill="#2A1B14"/>
          <path d="M254 345 C262 264 292 246 330 246 C368 246 398 264 406 345 Z" fill="#1D222B"/>
          <circle cx="520" cy="192" r="42" fill="#2F1F17"/>
          <path d="M448 345 C456 262 486 244 520 244 C554 244 584 262 592 345 Z" fill="#2A2F3A"/>
          <rect x="348" y="294" width="164" height="16" rx="8" fill="#F8FAFC" fill-opacity="0.88"/>
          <text x="430" y="446" text-anchor="middle" fill="rgba(255,244,228,0.72)" font-family="sans-serif" font-weight="700" font-size="18" letter-spacing="4">{lbl or "STUDIO SESSION"}</text>
        </svg>"""
    b64 = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{b64}"


def _normalize_podcast_word_onsets(
    lead_words: list[str],
    hero_words: list[str],
    raw_onsets: Any,
    *,
    lead_start_s: float = 0.02,
    lead_step_s: float = 0.065,
    hero_gap_s: float = 0.06,
    hero_step_s: float = 0.085,
) -> tuple[list[float], list[float]]:
    """Normalizes optional `syllable_onsets` (floats or dicts) onto `(lead_times, hero_times)`."""
    parsed: list[float] = []
    if isinstance(raw_onsets, (list, tuple)):
        for item in raw_onsets:
            if isinstance(item, dict):
                v = item.get("at_s", item.get("start", item.get("t")))
                if v is not None:
                    parsed.append(max(0.0, float(v)))
            else:
                try:
                    parsed.append(max(0.0, float(item)))
                except (TypeError, ValueError):
                    continue  # not a number: that onset is ignored

    n_lead = len(lead_words)
    n_hero = len(hero_words)
    total = n_lead + n_hero

    if len(parsed) >= total and total > 0:
        return parsed[:n_lead], parsed[n_lead : n_lead + n_hero]
    if n_hero > 0 and len(parsed) == n_hero:
        h_times = list(parsed)
        first_h = h_times[0]
        l_start = max(0.0, first_h - max(0.06, n_lead * lead_step_s + hero_gap_s))
        l_times = [round(l_start + i * lead_step_s, 4) for i in range(n_lead)]
        return l_times, h_times

    l_times = [round(lead_start_s + i * lead_step_s, 4) for i in range(n_lead)]
    h_base = (l_times[-1] + lead_step_s + hero_gap_s) if l_times else lead_start_s
    if parsed and n_lead > 0:
        for i in range(min(len(parsed), n_lead)):
            l_times[i] = parsed[i]
        h_base = l_times[-1] + lead_step_s + hero_gap_s
    h_times = [round(h_base + i * hero_step_s, 4) for i in range(n_hero)]
    if parsed and len(parsed) > n_lead:
        for i in range(min(len(parsed) - n_lead, n_hero)):
            h_times[i] = parsed[n_lead + i]
    return l_times, h_times


# 17. `kt17_podcast_amber_dual_caption` (`SIL_PODCAST_AMBER_DUAL`, default 1080x540)
def _build_kt17_podcast_amber_dual_caption(props: dict[str, Any], width: int, height: int) -> str:
    raw_lead = props.get("lead_text")
    raw_hero = props.get("hero_text")
    if raw_lead is None and raw_hero is None and not props.get("main_text"):
        lead_text = "Điều ít ai nói"
        hero_text = "THÁCH THỨC LỚN NHẤT"
    else:
        lead_text = nfc(raw_lead if raw_lead is not None else (props.get("setup_text") or props.get("sub_text") or "")).strip()
        hero_text = nfc(raw_hero if raw_hero is not None else (props.get("main_text") or "")).strip()

    dock_prop = nfc(props.get("dock_prop") or "").strip().lower()
    badge_label = nfc(props.get("badge_label") or "60").strip()
    invert_lines = bool(props.get("invert_lines", False))
    exit_dur_s = float(props.get("exit_dur_s", 0.12))

    lead_words = lead_text.split() if lead_text else []
    hero_words = hero_text.split() if hero_text else []
    lead_times, hero_times = _normalize_podcast_word_onsets(
        lead_words,
        hero_words,
        props.get("syllable_onsets"),
        lead_start_s=float(props.get("lead_at_s", 0.02)),
    )

    sx = width / 1080.0
    max_text_w = int(round(960 * sx))
    lead_px = int(
        round(
            (
                max(int(props["lead_size"]), MIN_OVERLAY_FONT_PX)
                if props.get("lead_size")
                else _auto_typo_px(lead_text or "A", 1080, min_px=MIN_OVERLAY_FONT_PX, max_px=72, char_factor=0.52, usable_ratio=0.86)
            )
            * sx
        )
    )
    hero_px = int(
        round(
            (
                int(props["hero_size"])
                if props.get("hero_size")
                else _auto_typo_px(hero_text or "A", 1080, min_px=60, max_px=82, char_factor=0.66, usable_ratio=0.88)
            )
            * sx
        )
    )
    hero_wrap = "wrap" if len(hero_text) > 20 or "\n" in hero_text else "nowrap"

    # Build lead words HTML
    lead_spans = " ".join(
        f'<span class="kt17-lead-word" data-idx="{i}" data-at="{lead_times[i]:.4f}">{esc(w)}</span>'
        for i, w in enumerate(lead_words)
    )
    hero_spans = " ".join(
        f'<span class="kt17-hero-word-wrap" data-idx="{i}" data-at="{hero_times[i]:.4f}">'
        f'<span class="kt17-hero-word">{esc(w)}</span></span>'
        for i, w in enumerate(hero_words)
    )

    # Optional docked micro-props
    side_left_html = ""
    side_right_html = ""
    if dock_prop == "side_icons":
        side_left_html = """
        <div class="kt17-side-icon kt17-side-left" id="kt17SideL">
          <svg viewBox="0 0 36 36" width="32" height="32" fill="none">
            <circle cx="18" cy="18" r="10.5" stroke="#1E1004" stroke-width="2.4" fill="rgba(255,255,255,0.28)"/>
            <circle cx="14.5" cy="15.5" r="1.7" fill="#1E1004"/>
            <circle cx="21.5" cy="15.5" r="1.7" fill="#1E1004"/>
            <path d="M14 21.8 Q18 19.2 22 21.8" stroke="#1E1004" stroke-width="2.2" stroke-linecap="round"/>
          </svg>
        </div>"""
        side_right_html = """
        <div class="kt17-side-icon kt17-side-right" id="kt17SideR">
          <svg viewBox="0 0 36 36" width="32" height="32" fill="none">
            <path d="M18 6 L21.2 14.2 L29.8 16.5 L21.2 19.2 L18 28 L14.8 19.2 L6.2 16.5 L14.8 14.2 Z" fill="#1E1004"/>
          </svg>
        </div>"""

    ghost_q_html = ""
    if dock_prop == "ghost_question_marks":
        ghost_q_html = '<div class="kt17-ghost-q" id="kt17GhostQ">???</div>'

    corner_badge_html = ""
    if dock_prop == "corner_badge":
        corner_badge_html = f'<div class="kt17-corner-badge" id="kt17CornerBadge"><span>{esc(badge_label)}</span></div>'

    avatar_pill_html = ""
    if dock_prop == "avatar_pill_3":
        raw_thumbs = props.get("thumb_data_uris") or props.get("thumbs") or []
        thumb_uris: list[str] = []
        for idx_t in range(3):
            if idx_t < len(raw_thumbs) and raw_thumbs[idx_t]:
                thumb_uris.append(
                    image_to_safe_data_url(raw_thumbs[idx_t], fallback_variant="raw1")
                )
            else:
                thumb_uris.append(_podcast_warm_amber_svg_fallback(f"avatar_{idx_t + 1}"))
        avatars_markup = "".join(
            f'<div class="kt17-avatar-ring"><img src="{u}" alt="" /></div>'
            for u in thumb_uris
        )
        avatar_pill_html = f'<div class="kt17-avatar-pill" id="kt17AvatarPill">{avatars_markup}</div>'

    if dock_prop == "side_icons":
        default_dock_at = (lead_times[0] + 0.04) if lead_times else 0.06
    else:
        default_dock_at = (hero_times[0] + 0.08) if hero_times else ((lead_times[0] + 0.08) if lead_times else 0.14)
    dock_at_s = round(float(props.get("dock_at_s", default_dock_at)), 4)

    lead_row_html = (
        f'<div class="kt17-lead-row">{side_left_html}<div class="kt17-lead-line">{lead_spans}</div>{side_right_html}</div>'
        if lead_words
        else ""
    )
    hero_row_html = (
        f'<div class="kt17-hero-row">{ghost_q_html}<div class="kt17-hero-line">{hero_spans}{corner_badge_html}</div></div>'
        if hero_words
        else ""
    )
    ordered_lines = (hero_row_html + lead_row_html) if invert_lines else (lead_row_html + hero_row_html)

    css = f"""
    .kt17-stage {{
      position: relative;
      width: {width}px;
      height: {height}px;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      background: transparent;
      will-change: transform, opacity, filter;
    }}

    .kt17-stack {{
      position: relative;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      max-width: {max_text_w}px;
      padding: 16px 24px;
    }}

    .kt17-lead-row {{
      position: relative;
      z-index: 4;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 16px;
      margin-bottom: 4px;
    }}

    .kt17-lead-line {{
      display: flex;
      flex-wrap: wrap;
      align-items: baseline;
      justify-content: center;
      gap: 0.24em;
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 700;
      font-style: italic;
      font-size: {lead_px}px;
      line-height: 1.18;
      letter-spacing: -0.015em;
      color: #FFFFFF;
      padding: 0.24em 0.14em 0.08em 0.10em;
      text-shadow: 0 4px 16px rgba(0, 0, 0, 0.92), 0 2px 6px rgba(0, 0, 0, 0.85);
    }}

    .kt17-lead-word {{
      display: inline-block;
      opacity: 0;
      will-change: transform, opacity;
    }}

    .kt17-hero-row {{
      position: relative;
      z-index: 3;
      display: flex;
      align-items: center;
      justify-content: center;
      max-width: {max_text_w}px;
    }}

    .kt17-ghost-q {{
      position: absolute;
      left: 50%;
      top: 50%;
      transform: translate(-50%, -52%);
      z-index: 1;
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 900;
      font-style: italic;
      font-size: {int(round(164 * sx))}px;
      line-height: 1.0;
      letter-spacing: 0.04em;
      color: transparent;
      -webkit-text-stroke: 2.5px rgba(255, 138, 40, 0.58);
      filter: drop-shadow(0 0 22px rgba(255, 122, 24, 0.48));
      pointer-events: none;
      white-space: nowrap;
      opacity: 0;
      will-change: transform, opacity;
    }}

    .kt17-hero-line {{
      position: relative;
      z-index: 3;
      display: flex;
      flex-wrap: {hero_wrap};
      align-items: baseline;
      justify-content: center;
      column-gap: 0.22em;
      row-gap: 0.08em;
      max-width: {max_text_w}px;
      padding: 0.10em 0.14em;
    }}

    .kt17-hero-word-wrap {{
      display: inline-block;
      opacity: 0;
      filter: drop-shadow(0 0 18px rgba(255, 122, 24, 0.55)) drop-shadow(0 6px 14px rgba(0, 0, 0, 0.90));
      will-change: transform, opacity;
    }}

    .kt17-hero-word {{
      display: inline-block;
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 900;
      font-style: italic;
      font-size: {hero_px}px;
      line-height: 1.06;
      letter-spacing: -0.03em;
      text-transform: uppercase;
      padding: 0.26em 0.16em 0.14em 0.10em;
      margin: -0.22em -0.06em -0.10em -0.04em;
      background: linear-gradient(180deg, #FFC44D 0%, #FF8418 55%, #E85200 100%);
      -webkit-background-clip: text;
      background-clip: text;
      color: transparent;
      -webkit-text-fill-color: transparent;
    }}

    .kt17-corner-badge {{
      position: absolute;
      top: -{int(round(44 * sx))}px;
      right: -{int(round(60 * sx))}px;
      width: {int(round(104 * sx))}px;
      height: {int(round(104 * sx))}px;
      border-radius: 50%;
      background: radial-gradient(circle at 34% 28%, #FFE082 0%, #FFB43B 36%, #FF7A18 76%, #D94E00 100%);
      border: 2px solid rgba(255, 240, 200, 0.88);
      box-shadow: 0 0 24px rgba(255, 128, 24, 0.78), 0 6px 14px rgba(0, 0, 0, 0.75);
      display: flex;
      align-items: center;
      justify-content: center;
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 900;
      font-size: {_legible_px(22, sx)}px;
      color: #160A02;
      opacity: 0;
      z-index: 6;
      will-change: transform, opacity;
    }}

    .kt17-side-icon {{
      width: {int(round(58 * sx))}px;
      height: {int(round(58 * sx))}px;
      border-radius: 50%;
      background: radial-gradient(circle at 32% 28%, #FFE082 0%, #FFB43B 42%, #FF7A18 85%, #E05800 100%);
      border: 2px solid rgba(255, 236, 186, 0.82);
      box-shadow: 0 0 24px rgba(255, 130, 24, 0.65), 0 6px 16px rgba(0, 0, 0, 0.68);
      display: flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
      opacity: 0;
      will-change: transform, opacity;
    }}

    .kt17-avatar-pill {{
      position: relative;
      z-index: 5;
      margin-top: 18px;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 12px;
      padding: 10px 18px;
      border-radius: 999px;
      background: rgba(15, 15, 20, 0.88);
      border: 2px solid #FF8A2B;
      box-shadow: 0 0 24px rgba(255, 122, 24, 0.45), 0 12px 28px rgba(0, 0, 0, 0.75);
      opacity: 0;
      will-change: transform, opacity;
    }}

    .kt17-avatar-ring {{
      width: {int(round(68 * sx))}px;
      height: {int(round(68 * sx))}px;
      border-radius: 50%;
      overflow: hidden;
      border: 2px solid rgba(255, 186, 86, 0.82);
      box-shadow: 0 4px 12px rgba(0, 0, 0, 0.60);
      background: #181414;
    }}

    .kt17-avatar-ring img {{
      width: 100%;
      height: 100%;
      object-fit: cover;
      display: block;
    }}
    """

    body = f"""
    <div class="kt17-stage" id="ktRig">
      <div class="kt17-stack" id="kt17Stack">
        {ordered_lines}
        {avatar_pill_html}
      </div>
    </div>
    """

    js = f"""
    const DOCK_AT = {dock_at_s};
    const EXIT_DUR = {exit_dur_s};

    window.__setFrame = function(frameIdx, totalFrames, fps) {{
      const safeFps = Math.max(1, Number(fps) || 60);
      const clipDurSec = totalFrames <= 1 ? 0 : totalFrames / safeFps;
      const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, Math.max(0.85, DOCK_AT + 0.55));

      const rig = document.getElementById("ktRig");
      const stack = document.getElementById("kt17Stack");
      if (rig) {{
        rig.style.opacity = "1";
        rig.style.transform = "";
        rig.style.filter = "none";
      }}
      if (stack) {{
        stack.style.transform = "";
      }}

      const leadEls = document.querySelectorAll(".kt17-lead-word");
      let lastBirth = 0.05;
      leadEls.forEach((el) => {{
        const at = Number(el.dataset.at || 0);
        lastBirth = Math.max(lastBirth, at + 0.16);
        const p = timeProgress(tSec, at, 0.16, velvetC2);
        const sc = 0.88 + 0.12 * p;
        const dy = (1.0 - p) * 10.0;
        el.style.opacity = String(Math.min(1.0, p * 1.45).toFixed(4));
        el.style.transform = `translate3d(0, ${{dy.toFixed(2)}}px, 0) scale(${{sc.toFixed(4)}})`;
      }});

      const heroEls = document.querySelectorAll(".kt17-hero-word-wrap");
      heroEls.forEach((el) => {{
        const at = Number(el.dataset.at || 0);
        lastBirth = Math.max(lastBirth, at + 0.18);
        const rawU = Math.max(0, Math.min(1, (tSec - at) / 0.18));
        if (rawU <= 0) {{
          el.style.opacity = "0";
          el.style.transform = "scale(0.84)";
        }} else {{
          // Snappy spring pop: 0.84 -> 1.05 -> 1.00
          const sp = easeOutBack(rawU, 1.55);
          const sc = 0.84 + 0.16 * sp;
          const dy = (1.0 - velvetC2(rawU)) * 12.0;
          el.style.opacity = String(Math.min(1.0, rawU * 2.4).toFixed(4));
          el.style.transform = `translate3d(0, ${{dy.toFixed(2)}}px, 0) scale(${{sc.toFixed(4)}})`;
        }}
      }});

      const pill = document.getElementById("kt17AvatarPill");
      if (pill) {{
        const rawP = Math.max(0, Math.min(1, (tSec - DOCK_AT) / 0.22));
        const sp = easeOutBack(rawP, 1.35);
        pill.style.opacity = String(Math.min(1.0, rawP * 2.2).toFixed(4));
        pill.style.transform = `translate3d(0, ${{(18.0 * (1.0 - velvetC2(rawP))).toFixed(2)}}px, 0) scale(${{(0.76 + 0.24 * sp).toFixed(4)}})`;
      }}

      const ghostQ = document.getElementById("kt17GhostQ");
      if (ghostQ) {{
        const pQ = timeProgress(tSec, Math.max(0, DOCK_AT - 0.10), 0.24, velvetC2);
        const pulse = 1.0 + 0.045 * Math.sin(Math.max(0, tSec - DOCK_AT) * 4.2);
        ghostQ.style.opacity = String((0.92 * pQ).toFixed(4));
        ghostQ.style.transform = `translate(-50%, -52%) scale(${{((0.84 + 0.16 * pQ) * pulse).toFixed(4)}})`;
      }}

      const badge = document.getElementById("kt17CornerBadge");
      if (badge) {{
        const rawB = Math.max(0, Math.min(1, (tSec - DOCK_AT) / 0.20));
        const spB = easeOutBack(rawB, 1.85);
        const rot = -16.0 + 20.0 * velvetC2(rawB);
        badge.style.opacity = String(Math.min(1.0, rawB * 2.5).toFixed(4));
        badge.style.transform = `scale(${{(0.40 + 0.60 * spB).toFixed(4)}}) rotate(${{rot.toFixed(2)}}deg)`;
      }}

      const sideL = document.getElementById("kt17SideL");
      const sideR = document.getElementById("kt17SideR");
      if (sideL && sideR) {{
        const rawS = Math.max(0, Math.min(1, (tSec - Math.max(0.02, DOCK_AT - 0.06)) / 0.22));
        const spS = easeOutBack(rawS, 1.45);
        const bob = Math.sin(tSec * 4.0) * 3.5 * velvetC2(rawS);
        sideL.style.opacity = String(Math.min(1.0, rawS * 2.4).toFixed(4));
        sideR.style.opacity = String(Math.min(1.0, rawS * 2.4).toFixed(4));
        sideL.style.transform = `translate3d(${{(-14.0 * (1.0 - velvetC2(rawS))).toFixed(2)}}px, ${{bob.toFixed(2)}}px, 0) scale(${{(0.68 + 0.32 * spS).toFixed(4)}}) rotate(-8deg)`;
        sideR.style.transform = `translate3d(${{(14.0 * (1.0 - velvetC2(rawS))).toFixed(2)}}px, ${{(-bob).toFixed(2)}}px, 0) scale(${{(0.68 + 0.32 * spS).toFixed(4)}}) rotate(8deg)`;
      }}

      if (stack) {{
        applyHoldMicroFloat(stack, tSec, lastBirth, 2.8, 0.014);
      }}
      if (rig && totalFrames > 1) {{
        applyCleanExit(rig, tSec, clipDurSec, EXIT_DUR);
      }}
    }};
    window.__setFrame(1, 1, 60);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme="dark")


# 18. `kt18_podcast_concentric_orbit_radar` (`SIL_PODCAST_ORBIT_RADAR`, default 1080x1920)
def _build_kt18_podcast_concentric_orbit_radar(props: dict[str, Any], width: int, height: int) -> str:
    sx = width / 1080.0
    sy = height / 1920.0
    iris_cx = float(props.get("iris_cx", 540.0)) * sx
    iris_cy = float(props.get("iris_cy", 860.0)) * sy
    iris_r = float(props.get("iris_r", 172.0)) * sx
    r1 = 250.0 * sx
    r2 = 355.0 * sx
    r3 = 465.0 * sx

    raw_nodes = props.get("nodes")
    if isinstance(raw_nodes, (list, tuple)) and len(raw_nodes) > 0:
        nodes = [nfc(x).strip() for x in raw_nodes[:4] if nfc(x).strip()]
    else:
        nodes = ["Góc rộng", "Ánh sáng", "Khóa Logo", "60fps"]
    while len(nodes) < 4:
        nodes.append(["Góc rộng", "Ánh sáng", "Khóa Logo", "60fps"][len(nodes)])

    lead_text = nfc(
        props.get("lead_text") if props.get("lead_text") is not None else "xây dựng hệ"
    ).strip()
    hero_text = nfc(
        props.get("hero_text") or props.get("main_text") or "CỘNG ĐỒNG SÁNG TẠO"
    ).strip()

    lead_px = _legible_px(48, sx)
    node_px = _legible_px(25, sx)
    hero_px = int(
        round(
            _auto_typo_px(hero_text or "A", 1080, min_px=MIN_OVERLAY_FONT_PX, max_px=78, char_factor=0.66, usable_ratio=0.86) * sx
        )
    )
    cap_y = float(props.get("caption_y", 1230.0)) * sy
    exit_dur_s = float(props.get("exit_dur_s", 0.16))

    # 4 balanced orbital pill anchors on rings (never overlapping center iris r=172 or caption Y=1230)
    node_anchors = [
        (338.0 * sx, 442.0 * sy, 0.14),   # Top-left on outer/mid orbit
        (782.0 * sx, 558.0 * sy, 0.273),  # Top-right (+8f)
        (196.0 * sx, 790.0 * sy, 0.406),  # Mid-left (+16f)
        (816.0 * sx, 1088.0 * sy, 0.540), # Bottom-right (+24f)
    ]

    node_icon_svgs = [
        '<circle cx="12" cy="9" r="3.4" fill="#FFF8EC"/><path d="M6.2 19.2 C6.6 15.6 8.8 14.2 12 14.2 C15.2 14.2 17.4 15.6 17.8 19.2 Z" fill="#FFF8EC"/>',
        '<path d="M12 4.5 L13.9 9.8 L19.4 11.4 L13.9 13.2 L12 18.6 L10.1 13.2 L4.6 11.4 L10.1 9.8 Z" fill="#FFF8EC"/>',
        '<circle cx="12" cy="9" r="3.4" fill="#FFF8EC"/><path d="M6.2 19.2 C6.6 15.6 8.8 14.2 12 14.2 C15.2 14.2 17.4 15.6 17.8 19.2 Z" fill="#FFF8EC"/>',
        '<circle cx="12" cy="12" r="4.2" fill="#FFF8EC"/><circle cx="12" cy="12" r="7.5" fill="none" stroke="#FFF8EC" stroke-width="1.6" stroke-dasharray="3 3"/>',
    ]

    pills_html = []
    for idx, label in enumerate(nodes[:4]):
        nx, ny, at_s = node_anchors[idx]
        half = _est_label_w(label, node_px, (30 + 11 + 35) * sx) / 2.0  # dot + gap + padding
        nx = min(max(nx, half + 24 * sx), width - half - 24 * sx)  # v10.0.0: the 64 px label pill stays on the canvas
        pills_html.append(
            f"""
            <div class="kt18-node-pill" id="kt18Node{idx}" data-at="{at_s:.4f}" data-idx="{idx}" style="left:{nx:.1f}px;top:{ny:.1f}px;">
              <span class="kt18-node-dot"><svg viewBox="0 0 24 24" width="18" height="18">{node_icon_svgs[idx]}</svg></span>
              <span class="kt18-node-label">{esc(label)}</span>
            </div>
            """
        )

    lead_words = lead_text.split() if lead_text else []
    hero_words = hero_text.split() if hero_text else []
    lead_times, hero_times = _normalize_podcast_word_onsets(
        lead_words,
        hero_words,
        props.get("syllable_onsets"),
        lead_start_s=float(props.get("caption_at_s", 0.24)),
    )
    lead_spans = " ".join(
        f'<span class="kt18-lead-w" data-at="{lead_times[i]:.4f}">{esc(w)}</span>'
        for i, w in enumerate(lead_words)
    )
    hero_spans = " ".join(
        f'<span class="kt18-hero-w-wrap" data-at="{hero_times[i]:.4f}"><span class="kt18-hero-w">{esc(w)}</span></span>'
        for i, w in enumerate(hero_words)
    )

    css = f"""
    .kt18-root {{
      position: relative;
      width: {width}px;
      height: {height}px;
      background: transparent;
      overflow: hidden;
      will-change: opacity, transform, filter;
    }}

    .kt18-svg {{
      position: absolute;
      inset: 0;
      width: {width}px;
      height: {height}px;
      pointer-events: none;
    }}

    .kt18-node-pill {{
      position: absolute;
      transform: translate(-50%, -50%) scale(0.72);
      display: inline-flex;
      align-items: center;
      gap: 11px;
      padding: 11px 22px 11px 13px;
      border-radius: 999px;
      background: rgba(14, 14, 18, 0.90);
      border: 1.6px solid rgba(255, 138, 40, 0.62);
      box-shadow: 0 0 24px rgba(255, 122, 24, 0.30), 0 10px 26px rgba(0, 0, 0, 0.78);
      opacity: 0;
      white-space: nowrap;
      z-index: 6;
      will-change: transform, opacity;
    }}

    .kt18-node-dot {{
      width: {int(round(30 * sx))}px;
      height: {int(round(30 * sx))}px;
      border-radius: 50%;
      background: radial-gradient(circle at 35% 30%, #FFD466 0%, #FF8418 65%, #D94E00 100%);
      box-shadow: 0 0 14px rgba(255, 138, 40, 0.72);
      display: inline-flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }}

    .kt18-node-label {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 600;
      font-size: {node_px}px;
      line-height: 1.15;
      color: #F8FAFC;
      padding: 0.16em 0.04em 0.06em 0;
    }}

    .kt18-caption {{
      position: absolute;
      left: 50%;
      top: {cap_y:.1f}px;
      transform: translateX(-50%);
      width: {int(round(960 * sx))}px;
      display: flex;
      flex-direction: column;
      align-items: center;
      text-align: center;
      z-index: 8;
    }}

    .kt18-lead-line {{
      display: flex;
      flex-wrap: wrap;
      justify-content: center;
      gap: 0.24em;
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 700;
      font-style: italic;
      font-size: {lead_px}px;
      line-height: 1.18;
      color: #FFFFFF;
      padding: 0.24em 0.12em 0.04em 0.12em;
      text-shadow: 0 4px 16px rgba(0, 0, 0, 0.92);
    }}

    .kt18-lead-w {{
      display: inline-block;
      opacity: 0;
      will-change: transform, opacity;
    }}

    .kt18-hero-line {{
      display: flex;
      flex-wrap: wrap;
      justify-content: center;
      column-gap: 0.22em;
      row-gap: 0.08em;
      margin-top: 2px;
    }}

    .kt18-hero-w-wrap {{
      display: inline-block;
      opacity: 0;
      filter: drop-shadow(0 0 18px rgba(255, 122, 24, 0.58)) drop-shadow(0 6px 14px rgba(0, 0, 0, 0.92));
      will-change: transform, opacity;
    }}

    .kt18-hero-w {{
      display: inline-block;
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 900;
      font-style: italic;
      font-size: {hero_px}px;
      line-height: 1.06;
      letter-spacing: -0.03em;
      text-transform: uppercase;
      padding: 0.26em 0.16em 0.14em 0.10em;
      margin: -0.22em -0.06em -0.10em -0.04em;
      background: linear-gradient(180deg, #FFC44D 0%, #FF8418 55%, #E85200 100%);
      -webkit-background-clip: text;
      background-clip: text;
      color: transparent;
      -webkit-text-fill-color: transparent;
    }}
    """

    body = f"""
    <div class="kt18-root" id="ktRig">
      <svg class="kt18-svg" viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg">
        <defs>
          <filter id="kt18CoreGlow" x="-40%" y="-40%" width="180%" height="180%">
            <feGaussianBlur stdDeviation="11" result="b1"/>
            <feMerge>
              <feMergeNode in="b1"/>
              <feMergeNode in="SourceGraphic"/>
            </feMerge>
          </filter>
          <filter id="kt18RingGlow" x="-30%" y="-30%" width="160%" height="160%">
            <feGaussianBlur stdDeviation="4.5" result="b2"/>
            <feMerge>
              <feMergeNode in="b2"/>
              <feMergeNode in="SourceGraphic"/>
            </feMerge>
          </filter>
        </defs>
        <g id="kt18OrbitGroup" transform="translate({iris_cx:.1f} {iris_cy:.1f})">
          <!-- Outer 3 concentric glowing amber orbit rings -->
          <g id="kt18Ring3">
            <circle cx="0" cy="0" r="{r3:.1f}" fill="none" stroke="rgba(255,138,40,0.34)" stroke-width="1.8" filter="url(#kt18RingGlow)"/>
            <circle cx="0" cy="{-r3:.1f}" r="5.5" fill="#FFB43B" filter="url(#kt18RingGlow)"/>
            <circle cx="{r3:.1f}" cy="0" r="4.0" fill="#FF7A18" opacity="0.85"/>
          </g>
          <g id="kt18Ring2">
            <circle cx="0" cy="0" r="{r2:.1f}" fill="none" stroke="rgba(255,138,40,0.52)" stroke-width="2.1" filter="url(#kt18RingGlow)"/>
            <circle cx="0" cy="0" r="{r2:.1f}" fill="none" stroke="rgba(255,204,110,0.45)" stroke-width="1.5" stroke-dasharray="14 26"/>
            <circle cx="{-r2 * 0.707:.1f}" cy="{r2 * 0.707:.1f}" r="5.0" fill="#FFD26A" filter="url(#kt18RingGlow)"/>
          </g>
          <g id="kt18Ring1">
            <circle cx="0" cy="0" r="{r1:.1f}" fill="none" stroke="rgba(255,148,54,0.66)" stroke-width="2.4" filter="url(#kt18RingGlow)"/>
            <circle cx="{r1 * 0.866:.1f}" cy="{-r1 * 0.5:.1f}" r="4.8" fill="#FFE099" filter="url(#kt18RingGlow)"/>
          </g>
          <!-- Glowing orange core ring hugging transparent r=172px speaker iris -->
          <g id="kt18CoreRing">
            <circle cx="0" cy="0" r="{iris_r + 3.0:.1f}" fill="none" stroke="rgba(255,122,24,0.65)" stroke-width="10" filter="url(#kt18CoreGlow)"/>
            <circle cx="0" cy="0" r="{iris_r + 2.0:.1f}" fill="none" stroke="#FFC44D" stroke-width="3.2"/>
          </g>
        </g>
      </svg>
      {"".join(pills_html)}
      <div class="kt18-caption" id="kt18Caption">
        <div class="kt18-lead-line">{lead_spans}</div>
        <div class="kt18-hero-line">{hero_spans}</div>
      </div>
    </div>
    """

    js = f"""
    const CX = {iris_cx:.2f};
    const CY = {iris_cy:.2f};
    const EXIT_DUR = {exit_dur_s};

    window.__setFrame = function(frameIdx, totalFrames, fps) {{
      const safeFps = Math.max(1, Number(fps) || 60);
      const clipDurSec = totalFrames <= 1 ? 0 : totalFrames / safeFps;
      const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, 1.15);

      const rig = document.getElementById("ktRig");
      if (rig) {{
        rig.style.opacity = "1";
        rig.style.transform = "";
        rig.style.filter = "none";
      }}

      const pCore = timeProgress(tSec, 0.0, 0.24, velvetC2);
      const pR1 = timeProgress(tSec, 0.04, 0.30, velvetC2);
      const pR2 = timeProgress(tSec, 0.10, 0.34, velvetC2);
      const pR3 = timeProgress(tSec, 0.16, 0.38, velvetC2);

      const coreEl = document.getElementById("kt18CoreRing");
      if (coreEl) {{
        const pulse = 1.0 + 0.014 * Math.sin(tSec * 3.6);
        coreEl.setAttribute("opacity", String(pCore.toFixed(4)));
        coreEl.setAttribute("transform", `scale(${{((0.86 + 0.14 * pCore) * pulse).toFixed(4)}})`);
      }}
      const r1El = document.getElementById("kt18Ring1");
      if (r1El) {{
        r1El.setAttribute("opacity", String(pR1.toFixed(4)));
        r1El.setAttribute("transform", `rotate(${{(tSec * 9.5).toFixed(2)}}) scale(${{(0.58 + 0.42 * pR1).toFixed(4)}})`);
      }}
      const r2El = document.getElementById("kt18Ring2");
      if (r2El) {{
        r2El.setAttribute("opacity", String(pR2.toFixed(4)));
        r2El.setAttribute("transform", `rotate(${{(-tSec * 7.2).toFixed(2)}}) scale(${{(0.54 + 0.46 * pR2).toFixed(4)}})`);
      }}
      const r3El = document.getElementById("kt18Ring3");
      if (r3El) {{
        r3El.setAttribute("opacity", String(pR3.toFixed(4)));
        r3El.setAttribute("transform", `rotate(${{(tSec * 5.4).toFixed(2)}}) scale(${{(0.50 + 0.50 * pR3).toFixed(4)}})`);
      }}

      for (let i = 0; i < 4; i++) {{
        const pill = document.getElementById(`kt18Node${{i}}`);
        if (!pill) continue;
        const at = Number(pill.dataset.at || (0.14 + i * (8.0 / 60.0)));
        const rawU = Math.max(0, Math.min(1, (tSec - at) / 0.22));
        if (rawU <= 0) {{
          pill.style.opacity = "0";
          pill.style.transform = "translate(-50%, -50%) scale(0.70)";
        }} else {{
          const sp = easeOutBack(rawU, 1.45);
          const sc = 0.72 + 0.28 * sp;
          const age = Math.max(0, tSec - at);
          const floatX = Math.cos(age * 2.1 + i * 1.6) * 5.0 * velvetC2(rawU);
          const floatY = Math.sin(age * 2.5 + i * 1.4) * 6.5 * velvetC2(rawU);
          pill.style.opacity = String(Math.min(1.0, rawU * 2.4).toFixed(4));
          pill.style.transform = `translate(calc(-50% + ${{floatX.toFixed(2)}}px), calc(-50% + ${{floatY.toFixed(2)}}px)) scale(${{sc.toFixed(4)}})`;
        }}
      }}

      document.querySelectorAll(".kt18-lead-w").forEach((el) => {{
        const at = Number(el.dataset.at || 0.24);
        const p = timeProgress(tSec, at, 0.16, velvetC2);
        el.style.opacity = String(Math.min(1.0, p * 1.45).toFixed(4));
        el.style.transform = `translate3d(0, ${{(10.0 * (1.0 - p)).toFixed(2)}}px, 0) scale(${{(0.88 + 0.12 * p).toFixed(4)}})`;
      }});
      document.querySelectorAll(".kt18-hero-w-wrap").forEach((el) => {{
        const at = Number(el.dataset.at || 0.34);
        const rawU = Math.max(0, Math.min(1, (tSec - at) / 0.18));
        if (rawU <= 0) {{
          el.style.opacity = "0";
        }} else {{
          const sp = easeOutBack(rawU, 1.55);
          el.style.opacity = String(Math.min(1.0, rawU * 2.4).toFixed(4));
          el.style.transform = `translate3d(0, ${{(12.0 * (1.0 - velvetC2(rawU))).toFixed(2)}}px, 0) scale(${{(0.84 + 0.16 * sp).toFixed(4)}})`;
        }}
      }});

      if (rig && totalFrames > 1) {{
        applyCleanExit(rig, tSec, clipDurSec, EXIT_DUR);
      }}
    }};
    window.__setFrame(1, 1, 60);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme="dark")


# 19. `kt19_white_card_behind_orange_title` (`SIL_WHITE_CARD_ORANGE_BG`, default 1080x1920)
def _build_kt19_white_card_behind_orange_title(props: dict[str, Any], width: int, height: int) -> str:
    sx = width / 1080.0
    sy = height / 1920.0
    lead_text = nfc(
        props.get("lead_text") if props.get("lead_text") is not None else "Như bạn và tôi"
    ).strip()
    hero_text = nfc(
        props.get("hero_text") or props.get("main_text") or "ĐÃ LÀM ĐIỀU NÀY"
    ).strip()

    raw_card = props.get("card_image_data_uri") or props.get("card_image_path") or props.get("image_src")
    if raw_card and str(raw_card).strip():
        card_uri = image_to_safe_data_url(raw_card, fallback_variant="raw1")
    else:
        card_uri = _podcast_warm_amber_svg_fallback("showcase_card", props.get("card_label", "STUDIO SESSION"))

    # Condensed optical scaleX(0.84) gives authentic tall poster condensed proportions with 100% NFC Be Vietnam Pro glyphs
    scale_x = 0.84
    raw_len = max(1, len(hero_text))
    # Visual width ≈ raw_len * 0.65 * scale_x * font_px <= 940px
    auto_hero_px = int(min(136, max(78, (940.0 / max(5.0, raw_len * 0.65 * scale_x)))))
    hero_px = int(round(int(props.get("hero_size") or auto_hero_px) * sx))
    lead_px = _legible_px(props.get("lead_size") or 44, sx)

    lead_y = int(round(620 * sy))
    card_w = int(round(860 * sx))
    card_h = int(round(470 * sy))
    card_x = int(round((width - card_w) * 0.5))
    card_y = int(round(785 * sy))
    # Headline bottom sits tucked cleanly behind the top edge of the card (card_y = 785)
    hero_top = int(round((785 - auto_hero_px * 1.05) * sy))
    lead_top = int(round(min(lead_y - 46 * sy, hero_top - lead_px * 1.5 - 3 * sy)))  # v10.0.0: the 64 px lead ends above the hero

    lead_at_s = float(props.get("lead_at_s", 0.04))
    hero_at_s = float(props.get("hero_at_s", props.get("main_at_s", 0.14)))
    exit_dur_s = float(props.get("exit_dur_s", 0.14))

    css = f"""
    .kt19-root {{
      position: relative;
      width: {width}px;
      height: {height}px;
      background: {PAPER_CSS};
      overflow: hidden;
      will-change: opacity;
    }}

    .kt19-lead {{
      position: absolute;
      left: {card_x + int(round(6 * sx))}px;
      top: {lead_top}px;
      max-width: {card_w}px;
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 700;
      font-size: {lead_px}px;
      line-height: 1.2;
      letter-spacing: -0.02em;
      color: #FF7A18;
      padding: 0.24em 0.08em 0.06em 0;
      z-index: 6;
      opacity: 0;
      will-change: transform, opacity;
    }}

    .kt19-hero-wrap {{
      position: absolute;
      left: 50%;
      top: {hero_top}px;
      width: {int(round(1120 * sx))}px;
      transform: translateX(-50%);
      display: flex;
      justify-content: center;
      z-index: 4;
      pointer-events: none;
    }}

    .kt19-hero {{
      display: inline-block;
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 900;
      font-size: {hero_px}px;
      line-height: 1.02;
      letter-spacing: -0.04em;
      text-transform: uppercase;
      white-space: nowrap;
      padding: 0.26em 0.14em 0.14em 0.14em;
      background: linear-gradient(180deg, #FF9933 0%, #FF7812 52%, #E55200 100%);
      -webkit-background-clip: text;
      background-clip: text;
      color: transparent;
      -webkit-text-fill-color: transparent;
      transform-origin: center bottom;
      opacity: 0;
      will-change: transform, opacity;
    }}

    .kt19-card-wrap {{
      position: absolute;
      left: {card_x}px;
      top: {card_y}px;
      width: {card_w}px;
      height: {card_h}px;
      z-index: 8;
      perspective: 1200px;
    }}

    .kt19-card {{
      width: 100%;
      height: 100%;
      border-radius: {int(round(18 * sx))}px;
      overflow: hidden;
      background: #1C1410;
      box-shadow:
        0 30px 65px rgba(0, 0, 0, 0.34),
        0 12px 24px rgba(0, 0, 0, 0.18),
        inset 0 0 0 1.5px rgba(255, 255, 255, 0.24);
      transform: rotate(-1.5deg);
      opacity: 0;
      will-change: transform, opacity;
    }}

    .kt19-card img {{
      width: 100%;
      height: 100%;
      object-fit: cover;
      display: block;
    }}
    """

    body = f"""
    <div class="kt19-root" id="ktRig">
      <div class="kt19-lead" id="kt19Lead">{esc(lead_text)}</div>
      <div class="kt19-hero-wrap">
        <div class="kt19-hero" id="kt19Hero">{esc(hero_text)}</div>
      </div>
      <div class="kt19-card-wrap">
        <div class="kt19-card" id="kt19Card">
          <img src="{card_uri}" alt="" />
        </div>
      </div>
    </div>
    """

    js = f"""
    const LEAD_AT = {lead_at_s};
    const HERO_AT = {hero_at_s};
    const SCALE_X = {scale_x};
    const EXIT_DUR = {exit_dur_s};

    window.__setFrame = function(frameIdx, totalFrames, fps) {{
      const safeFps = Math.max(1, Number(fps) || 60);
      const clipDurSec = totalFrames <= 1 ? 0 : totalFrames / safeFps;
      const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, HERO_AT + 0.65);

      const lead = document.getElementById("kt19Lead");
      if (lead) {{
        const pL = timeProgress(tSec, LEAD_AT, 0.22, velvetC2);
        lead.style.opacity = String(pL.toFixed(4));
        lead.style.transform = `translate3d(0, ${{(16.0 * (1.0 - pL)).toFixed(2)}}px, 0)`;
      }}

      const card = document.getElementById("kt19Card");
      if (card) {{
        const pC = timeProgress(tSec, 0.0, 0.26, velvetC2);
        const breathe = tSec > 0.26 ? Math.sin((tSec - 0.26) * 2.2) * 0.45 : 0.0;
        const rot = -3.2 * (1.0 - pC) + (-1.5 + breathe) * pC;
        const sc = 0.93 + 0.07 * pC;
        const dy = 24.0 * (1.0 - pC);
        card.style.opacity = String(Math.min(1.0, pC * 1.6).toFixed(4));
        card.style.transform = `translate3d(0, ${{dy.toFixed(2)}}px, 0) rotate(${{rot.toFixed(2)}}deg) scale(${{sc.toFixed(4)}})`;
      }}

      const hero = document.getElementById("kt19Hero");
      if (hero) {{
        const pH = timeProgress(tSec, HERO_AT, 0.34, velvetC2);
        // Rises smoothly upward (+90px -> 0) from BEHIND the top edge of the tilted 3D card!
        const dy = 90.0 * (1.0 - pH);
        const holdLift = tSec > HERO_AT + 0.34 ? -Math.sin((tSec - HERO_AT - 0.34) * 2.0) * 3.0 : 0.0;
        hero.style.opacity = String(Math.min(1.0, pH * 1.8).toFixed(4));
        hero.style.transform = `translate3d(0, ${{(dy + holdLift).toFixed(2)}}px, 0) scaleX(${{SCALE_X}})`;
      }}

      const rig = document.getElementById("ktRig");
      if (rig && totalFrames > 1 && clipDurSec > EXIT_DUR * 1.6 && tSec > clipDurSec - EXIT_DUR) {{
        const uEx = Math.max(0, Math.min(1, (tSec - (clipDurSec - EXIT_DUR)) / EXIT_DUR));
        rig.style.opacity = String(Math.max(0, 1.0 - velvetC2(uEx)).toFixed(4));
      }} else if (rig) {{
        rig.style.opacity = "1";
      }}
    }};
    window.__setFrame(1, 1, 60);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme="light")


# 20. `kt20_ar_floating_orange_nodes` (`SIL_AR_ORANGE_NODES`, default 1080x1920)
def _build_kt20_ar_floating_orange_nodes(props: dict[str, Any], width: int, height: int) -> str:
    sx = width / 1080.0
    sy = height / 1920.0
    lead_text = nfc(
        props.get("lead_text") if props.get("lead_text") is not None else "Kết nối trực tiếp"
    ).strip()
    hero_text = nfc(
        props.get("hero_text") or props.get("main_text") or "CÙNG ĐỘI NGŨ"
    ).strip()

    raw_labels = props.get("node_labels")
    node_labels: list[str] = []
    if isinstance(raw_labels, (list, tuple)):
        node_labels = [nfc(x).strip() for x in raw_labels[:4]]
    while len(node_labels) < 4:
        node_labels.append("")

    # Strict outer left/right flank coordinates -> 0% face occlusion!
    node_y_off = float(props.get("node_y_offset", 0.0))
    cap_y = float(props.get("caption_y", 1090.0)) * sy
    lbl_px = _legible_px(20, sx)
    node_coords = [  # v10.0.0: y 580/920/720/1080 -> 580/860/660/920 so the 64 px labels clear the next orb and the caption
        (165.0 * sx, (580.0 + node_y_off) * sy, 0.06),
        (135.0 * sx, (860.0 + node_y_off) * sy, 0.16),
        (925.0 * sx, (660.0 + node_y_off) * sy, 0.26),
        (905.0 * sx, (920.0 + node_y_off) * sy, 0.36),
    ]
    node_coords = [  # and their label pills stay on the canvas
        (min(max(nx, _est_label_w(node_labels[i], lbl_px, 30 * sx) / 2.0 + 24 * sx),
             width - _est_label_w(node_labels[i], lbl_px, 30 * sx) / 2.0 - 24 * sx), ny, at_s)
        for i, (nx, ny, at_s) in enumerate(node_coords)
    ]
    node_r = 44.0 * sx
    node_d = int(round(node_r * 2.0))

    # Minimal crisp white vector icons inside each radial-amber orb
    orb_svgs = [
        '<circle cx="24" cy="18" r="6.2" fill="#FFFFFF"/><path d="M12.5 36 C13.2 29.2 17.6 26.5 24 26.5 C30.4 26.5 34.8 29.2 35.5 36 Z" fill="#FFFFFF"/>',
        '<circle cx="24" cy="18" r="6.2" fill="#FFFFFF"/><path d="M12.5 36 C13.2 29.2 17.6 26.5 24 26.5 C30.4 26.5 34.8 29.2 35.5 36 Z" fill="#FFFFFF"/>',
        '<circle cx="24" cy="18" r="6.2" fill="#FFFFFF"/><path d="M12.5 36 C13.2 29.2 17.6 26.5 24 26.5 C30.4 26.5 34.8 29.2 35.5 36 Z" fill="#FFFFFF"/>',
        '<circle cx="24" cy="18" r="6.2" fill="#FFFFFF"/><path d="M12.5 36 C13.2 29.2 17.6 26.5 24 26.5 C30.4 26.5 34.8 29.2 35.5 36 Z" fill="#FFFFFF"/>',
    ]

    orbs_html = []
    for idx, (nx, ny, at_s) in enumerate(node_coords):
        lbl_html = f'<div class="kt20-orb-lbl">{esc(node_labels[idx])}</div>' if node_labels[idx] else ""
        orbs_html.append(
            f"""
            <div class="kt20-node-wrap" id="kt20Node{idx}" data-at="{at_s:.4f}" data-idx="{idx}" style="left:{nx:.1f}px;top:{ny:.1f}px;">
              <div class="kt20-orb">
                <svg viewBox="0 0 48 48" width="{int(round(46 * sx))}" height="{int(round(46 * sx))}">{orb_svgs[idx]}</svg>
              </div>
              {lbl_html}
            </div>
            """
        )

    # SVG connections routed strictly around flanks & lower shoulder/chest arc (NEVER crossing the face!)
    p0x, p0y = node_coords[0][0], node_coords[0][1]
    p1x, p1y = node_coords[1][0], node_coords[1][1]
    p2x, p2y = node_coords[2][0], node_coords[2][1]
    p3x, p3y = node_coords[3][0], node_coords[3][1]
    hub_x = 540.0 * sx
    hub_y = float(props.get("hub_y", (cap_y / max(1e-6, sy)) - 70.0)) * sy
    arc_l_y = hub_y - 2.0 * sy
    arc_r_y = hub_y - 35.0 * sy

    svg_paths = [
        (f"M {p0x:.1f} {p0y:.1f} L {p1x:.1f} {p1y:.1f}", 0.14),
        (f"M {p1x:.1f} {p1y:.1f} Q {330 * sx:.1f} {arc_l_y:.1f} {hub_x:.1f} {hub_y:.1f} T {p3x:.1f} {p3y:.1f}", 0.24),
        (f"M {p2x:.1f} {p2y:.1f} L {p3x:.1f} {p3y:.1f}", 0.32),
        (f"M {p2x:.1f} {p2y:.1f} Q {760 * sx:.1f} {arc_r_y:.1f} {hub_x:.1f} {hub_y:.1f}", 0.36),
    ]
    lines_markup = "".join(
        f'<path class="kt20-conn" id="kt20Conn{i}" data-at="{at_s:.4f}" d="{d}" fill="none" '
        f'stroke="url(#kt20LineGrad)" stroke-width="{2.8 * sx:.2f}" stroke-linecap="round" filter="url(#kt20LineGlow)" />'
        for i, (d, at_s) in enumerate(svg_paths)
    )

    lead_words = lead_text.split() if lead_text else []
    hero_words = hero_text.split() if hero_text else []
    lead_times, hero_times = _normalize_podcast_word_onsets(
        lead_words,
        hero_words,
        props.get("syllable_onsets"),
        lead_start_s=float(props.get("caption_at_s", 0.12)),
    )
    lead_px = _legible_px(48, sx)
    hero_px = int(
        round(_auto_typo_px(hero_text or "A", 1080, min_px=MIN_OVERLAY_FONT_PX, max_px=74, char_factor=0.66, usable_ratio=0.72) * sx)
    )
    exit_dur_s = float(props.get("exit_dur_s", 0.14))

    lead_spans = " ".join(
        f'<span class="kt20-lead-w" data-at="{lead_times[i]:.4f}">{esc(w)}</span>'
        for i, w in enumerate(lead_words)
    )
    hero_spans = " ".join(
        f'<span class="kt20-hero-w-wrap" data-at="{hero_times[i]:.4f}"><span class="kt20-hero-w">{esc(w)}</span></span>'
        for i, w in enumerate(hero_words)
    )

    css = f"""
    .kt20-root {{
      position: relative;
      width: {width}px;
      height: {height}px;
      background: transparent;
      overflow: hidden;
      will-change: opacity, transform, filter;
    }}

    .kt20-svg {{
      position: absolute;
      inset: 0;
      width: {width}px;
      height: {height}px;
      z-index: 2;
      pointer-events: none;
    }}

    .kt20-node-wrap {{
      position: absolute;
      transform: translate(-50%, -50%) scale(0.45);
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 10px;
      opacity: 0;
      z-index: 6;
      will-change: transform, opacity;
    }}

    .kt20-orb {{
      width: {node_d}px;
      height: {node_d}px;
      border-radius: 50%;
      background: radial-gradient(circle at 32% 28%, #FFE082 0%, #FFD25A 28%, #FF9428 65%, #FF7A18 86%, #D94E00 100%);
      border: 2px solid rgba(255, 240, 200, 0.78);
      box-shadow:
        0 0 36px rgba(255, 138, 40, 0.75),
        0 0 68px rgba(255, 110, 12, 0.36),
        0 10px 22px rgba(0, 0, 0, 0.52);
      display: flex;
      align-items: center;
      justify-content: center;
    }}

    .kt20-orb-lbl {{
      padding: 6px 14px;
      border-radius: 999px;
      background: rgba(14, 14, 18, 0.86);
      border: 1px solid rgba(255, 152, 56, 0.52);
      box-shadow: 0 4px 14px rgba(0, 0, 0, 0.62);
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 600;
      font-size: {lbl_px}px;
      line-height: 1.15;
      color: #FFF7EB;
      white-space: nowrap;
      padding-top: 0.22em;
    }}

    .kt20-caption {{
      position: absolute;
      left: 50%;
      top: {cap_y:.1f}px;
      transform: translateX(-50%);
      width: {int(round(780 * sx))}px;
      display: flex;
      flex-direction: column;
      align-items: center;
      text-align: center;
      z-index: 8;
    }}

    .kt20-lead-line {{
      display: flex;
      flex-wrap: wrap;
      justify-content: center;
      gap: 0.24em;
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 700;
      font-style: italic;
      font-size: {lead_px}px;
      line-height: 1.18;
      color: #FFFFFF;
      padding: 0.24em 0.12em 0.04em 0.12em;
      text-shadow: 0 4px 16px rgba(0, 0, 0, 0.92);
    }}

    .kt20-lead-w {{
      display: inline-block;
      opacity: 0;
      will-change: transform, opacity;
    }}

    .kt20-hero-line {{
      display: flex;
      flex-wrap: wrap;
      justify-content: center;
      column-gap: 0.22em;
      row-gap: 0.06em;
    }}

    .kt20-hero-w-wrap {{
      display: inline-block;
      opacity: 0;
      filter: drop-shadow(0 0 18px rgba(255, 122, 24, 0.56)) drop-shadow(0 6px 14px rgba(0, 0, 0, 0.92));
      will-change: transform, opacity;
    }}

    .kt20-hero-w {{
      display: inline-block;
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 900;
      font-style: italic;
      font-size: {hero_px}px;
      line-height: 1.06;
      letter-spacing: -0.03em;
      text-transform: uppercase;
      padding: 0.26em 0.16em 0.14em 0.10em;
      margin: -0.22em -0.06em -0.10em -0.04em;
      background: linear-gradient(180deg, #FFC44D 0%, #FF8418 55%, #E85200 100%);
      -webkit-background-clip: text;
      background-clip: text;
      color: transparent;
      -webkit-text-fill-color: transparent;
    }}
    """

    body = f"""
    <div class="kt20-root" id="ktRig">
      <svg class="kt20-svg" viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg">
        <defs>
          <linearGradient id="kt20LineGrad" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stop-color="#FFD466" stop-opacity="0.95"/>
            <stop offset="50%" stop-color="#FF9428" stop-opacity="0.88"/>
            <stop offset="100%" stop-color="#FF6B08" stop-opacity="0.92"/>
          </linearGradient>
          <filter id="kt20LineGlow" x="-25%" y="-25%" width="150%" height="150%">
            <feGaussianBlur stdDeviation="5" result="gl"/>
            <feMerge>
              <feMergeNode in="gl"/>
              <feMergeNode in="SourceGraphic"/>
            </feMerge>
          </filter>
        </defs>
        {lines_markup}
      </svg>
      {"".join(orbs_html)}
      <div class="kt20-caption">
        <div class="kt20-lead-line">{lead_spans}</div>
        <div class="kt20-hero-line">{hero_spans}</div>
      </div>
    </div>
    """

    js = f"""
    const EXIT_DUR = {exit_dur_s};

    const connLens = [];
    document.querySelectorAll(".kt20-conn").forEach((p, idx) => {{
      const L = Math.max(1, p.getTotalLength());
      connLens[idx] = L;
      p.style.strokeDasharray = `${{L.toFixed(1)}}`;
      p.style.strokeDashoffset = `${{L.toFixed(1)}}`;
    }});

    window.__setFrame = function(frameIdx, totalFrames, fps) {{
      const safeFps = Math.max(1, Number(fps) || 60);
      const clipDurSec = totalFrames <= 1 ? 0 : totalFrames / safeFps;
      const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, 1.05);

      const rig = document.getElementById("ktRig");
      if (rig) {{
        rig.style.opacity = "1";
        rig.style.transform = "";
        rig.style.filter = "none";
      }}

      for (let i = 0; i < 4; i++) {{
        const el = document.getElementById(`kt20Node${{i}}`);
        if (!el) continue;
        const at = Number(el.dataset.at || (0.06 + i * 0.10));
        const rawU = Math.max(0, Math.min(1, (tSec - at) / 0.22));
        if (rawU <= 0) {{
          el.style.opacity = "0";
          el.style.transform = "translate(-50%, -50%) scale(0.45)";
        }} else {{
          const sp = easeOutBack(rawU, 1.55);
          const sc = 0.50 + 0.50 * sp;
          const age = Math.max(0, tSec - at);
          const bobY = Math.sin(age * 2.6 + i * 1.5) * 7.5 * velvetC2(rawU);
          const bobX = Math.cos(age * 1.9 + i * 1.1) * 4.0 * velvetC2(rawU);
          el.style.opacity = String(Math.min(1.0, rawU * 2.5).toFixed(4));
          el.style.transform = `translate(calc(-50% + ${{bobX.toFixed(2)}}px), calc(-50% + ${{bobY.toFixed(2)}}px)) scale(${{sc.toFixed(4)}})`;
        }}
      }}

      document.querySelectorAll(".kt20-conn").forEach((p, idx) => {{
        const at = Number(p.dataset.at || 0.14);
        const L = connLens[idx] || 600;
        const pr = timeProgress(tSec, at, 0.34, velvetC2);
        p.style.strokeDashoffset = `${{(L * (1.0 - pr)).toFixed(1)}}`;
        p.style.opacity = String((pr > 0.005 ? Math.min(0.95, pr * 1.6) : 0).toFixed(4));
      }});

      document.querySelectorAll(".kt20-lead-w").forEach((el) => {{
        const at = Number(el.dataset.at || 0.12);
        const p = timeProgress(tSec, at, 0.16, velvetC2);
        el.style.opacity = String(Math.min(1.0, p * 1.45).toFixed(4));
        el.style.transform = `translate3d(0, ${{(10.0 * (1.0 - p)).toFixed(2)}}px, 0) scale(${{(0.88 + 0.12 * p).toFixed(4)}})`;
      }});
      document.querySelectorAll(".kt20-hero-w-wrap").forEach((el) => {{
        const at = Number(el.dataset.at || 0.24);
        const rawU = Math.max(0, Math.min(1, (tSec - at) / 0.18));
        if (rawU <= 0) {{
          el.style.opacity = "0";
        }} else {{
          const sp = easeOutBack(rawU, 1.55);
          el.style.opacity = String(Math.min(1.0, rawU * 2.4).toFixed(4));
          el.style.transform = `translate3d(0, ${{(12.0 * (1.0 - velvetC2(rawU))).toFixed(2)}}px, 0) scale(${{(0.84 + 0.16 * sp).toFixed(4)}})`;
        }}
      }});

      if (rig && totalFrames > 1) {{
        applyCleanExit(rig, tSec, clipDurSec, EXIT_DUR);
      }}
    }};
    window.__setFrame(1, 1, 60);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme="dark")


# 21. `kt21_white_dual_card_ribbon_swap` (`SIL_WHITE_DUAL_RIBBON`, default 1080x1920)
def _build_kt21_white_dual_card_ribbon_swap(props: dict[str, Any], width: int, height: int) -> str:
    sx = width / 1080.0
    sy = height / 1920.0
    lead_text = nfc(
        props.get("lead_text") if props.get("lead_text") is not None else "cùng các nhà sáng tạo"
    ).strip()
    hero_text = nfc(
        props.get("hero_text") or props.get("main_text") or "HỢP TÁC ĐỒNG BỘ"
    ).strip()

    raw_left = props.get("card_left_data_uri") or props.get("card_left_path")
    raw_right = props.get("card_right_data_uri") or props.get("card_right_path")
    left_uri = (
        image_to_safe_data_url(raw_left, fallback_variant="raw1")
        if (raw_left and str(raw_left).strip())
        else _podcast_warm_amber_svg_fallback("collab_left", props.get("card_left_label", "CREATOR"))
    )
    right_uri = (
        image_to_safe_data_url(raw_right, fallback_variant="raw2")
        if (raw_right and str(raw_right).strip())
        else _podcast_warm_amber_svg_fallback("collab_right")
    )

    scale_x = 0.85
    raw_len = max(1, len(hero_text))
    auto_hero_px = int(min(142, max(82, (940.0 / max(5.0, raw_len * 0.64 * scale_x)))))
    hero_px = int(round(int(props.get("hero_size") or auto_hero_px) * sx))
    lead_px = _legible_px(props.get("lead_size") or 44, sx)

    card_sz = int(round(390 * sx))
    card_r = int(round(34 * sx))
    cards_cy = int(round(1015 * sy))
    left_cx = int(round(335 * sx))
    right_cx = int(round(745 * sx))
    hero_top = int(round((820 - auto_hero_px * 1.02) * sy))
    lead_top = int(round(hero_top - lead_px * 1.48 - 9 * sy))  # v10.0.0: was a fixed 74 px for the 44 px lead

    lead_at_s = float(props.get("lead_at_s", 0.14))
    hero_at_s = float(props.get("hero_at_s", props.get("main_at_s", 0.08)))
    exit_dur_s = float(props.get("exit_dur_s", 0.14))

    css = f"""
    .kt21-root {{
      position: relative;
      width: {width}px;
      height: {height}px;
      background: {PAPER_CSS};
      overflow: hidden;
      will-change: opacity;
    }}

    .kt21-ribbon-svg {{
      position: absolute;
      inset: 0;
      width: {width}px;
      height: {height}px;
      z-index: 2;
      pointer-events: none;
    }}

    .kt21-lead {{
      position: absolute;
      left: 50%;
      top: {lead_top}px;
      transform: translateX(-50%);
      width: {int(round(920 * sx))}px;
      text-align: center;
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 700;
      font-size: {lead_px}px;
      line-height: 1.2;
      letter-spacing: -0.02em;
      color: #141418;
      padding: 0.24em 0.12em 0.04em 0.12em;
      z-index: 6;
      opacity: 0;
      will-change: transform, opacity;
    }}

    .kt21-hero-wrap {{
      position: absolute;
      left: 50%;
      top: {hero_top}px;
      width: {int(round(1120 * sx))}px;
      transform: translateX(-50%);
      display: flex;
      justify-content: center;
      z-index: 4;
      pointer-events: none;
    }}

    .kt21-hero {{
      display: inline-block;
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 900;
      font-size: {hero_px}px;
      line-height: 1.02;
      letter-spacing: -0.038em;
      text-transform: uppercase;
      white-space: nowrap;
      padding: 0.26em 0.14em 0.14em 0.14em;
      background: linear-gradient(180deg, #16181D 0%, #2B2E38 56%, #4A4E59 100%);
      -webkit-background-clip: text;
      background-clip: text;
      color: transparent;
      -webkit-text-fill-color: transparent;
      transform-origin: center bottom;
      opacity: 0;
      will-change: transform, opacity;
    }}

    .kt21-card {{
      position: absolute;
      width: {card_sz}px;
      height: {card_sz}px;
      border-radius: {card_r}px;
      overflow: hidden;
      background: #E2E6EC;
      border: 2.5px solid rgba(255, 255, 255, 0.92);
      box-shadow:
        0 26px 56px rgba(0, 0, 0, 0.28),
        0 8px 18px rgba(0, 0, 0, 0.14);
      z-index: 8;
      opacity: 0;
      will-change: transform, opacity;
    }}

    .kt21-card img {{
      width: 100%;
      height: 100%;
      object-fit: cover;
      display: block;
    }}

    .kt21-card-left {{
      left: {left_cx}px;
      top: {cards_cy}px;
    }}

    .kt21-card-right {{
      left: {right_cx}px;
      top: {cards_cy}px;
    }}

    .kt21-sync-badge {{
      position: absolute;
      left: {width * 0.5:.1f}px;
      top: {cards_cy}px;
      width: {int(round(86 * sx))}px;
      height: {int(round(86 * sx))}px;
      transform: translate(-50%, -50%);
      border-radius: 50%;
      background: rgba(255, 255, 255, 0.96);
      border: 3px solid rgba(20, 20, 24, 0.12);
      box-shadow:
        0 12px 30px rgba(0, 0, 0, 0.28),
        0 0 24px rgba(255, 148, 54, 0.40);
      display: flex;
      align-items: center;
      justify-content: center;
      z-index: 12;
      opacity: 0;
      will-change: transform, opacity;
    }}

    .kt21-sync-svg {{
      width: {int(round(48 * sx))}px;
      height: {int(round(48 * sx))}px;
      will-change: transform;
    }}
    """

    body = f"""
    <div class="kt21-root" id="ktRig">
      <svg class="kt21-ribbon-svg" viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg">
        <defs>
          <linearGradient id="kt21RibGrad" x1="1" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#FFA94D"/>
            <stop offset="52%" stop-color="#FF9436"/>
            <stop offset="100%" stop-color="#FF7812"/>
          </linearGradient>
        </defs>
        <!-- Bold sweeping diagonal curved Orange Ribbon Arc from top-right down across center-left -->
        <path id="kt21RibbonPath"
          d="M {width + 90 * sx:.1f} {420 * sy:.1f} C {920 * sx:.1f} {910 * sy:.1f}, {560 * sx:.1f} {1240 * sy:.1f}, {-90 * sx:.1f} {1265 * sy:.1f}"
          fill="none" stroke="url(#kt21RibGrad)" stroke-width="{118 * sx:.1f}" stroke-linecap="round" />
      </svg>

      <div class="kt21-lead" id="kt21Lead">{esc(lead_text)}</div>
      <div class="kt21-hero-wrap">
        <div class="kt21-hero" id="kt21Hero">{esc(hero_text)}</div>
      </div>

      <div class="kt21-card kt21-card-left" id="kt21CardL">
        <img src="{left_uri}" alt="" />
      </div>
      <div class="kt21-card kt21-card-right" id="kt21CardR">
        <img src="{right_uri}" alt="" />
      </div>

      <div class="kt21-sync-badge" id="kt21SyncBadge">
        <svg class="kt21-sync-svg" id="kt21SyncSvg" viewBox="0 0 48 48" fill="none">
          <path d="M36.5 20.5 A13.5 13.5 0 0 0 13.8 14.2" stroke="#1D1F24" stroke-width="4.2" stroke-linecap="round"/>
          <path d="M12.2 8.2 L12.8 15.8 L20.4 15.0" stroke="#1D1F24" stroke-width="4.2" stroke-linecap="round" stroke-linejoin="round"/>
          <path d="M11.5 27.5 A13.5 13.5 0 0 0 34.2 33.8" stroke="#FF7A18" stroke-width="4.2" stroke-linecap="round"/>
          <path d="M35.8 39.8 L35.2 32.2 L27.6 33.0" stroke="#FF7A18" stroke-width="4.2" stroke-linecap="round" stroke-linejoin="round"/>
        </svg>
      </div>
    </div>
    """

    js = f"""
    const LEAD_AT = {lead_at_s};
    const HERO_AT = {hero_at_s};
    const SCALE_X = {scale_x};
    const EXIT_DUR = {exit_dur_s};

    const ribPath = document.getElementById("kt21RibbonPath");
    const ribLen = ribPath ? Math.max(1, ribPath.getTotalLength()) : 1800;
    if (ribPath) {{
      ribPath.style.strokeDasharray = `${{ribLen.toFixed(1)}}`;
      ribPath.style.strokeDashoffset = `${{ribLen.toFixed(1)}}`;
    }}

    window.__setFrame = function(frameIdx, totalFrames, fps) {{
      const safeFps = Math.max(1, Number(fps) || 60);
      const clipDurSec = totalFrames <= 1 ? 0 : totalFrames / safeFps;
      const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, 0.95);

      if (ribPath) {{
        const pRib = timeProgress(tSec, 0.0, 0.34, velvetC2);
        ribPath.style.strokeDashoffset = `${{(ribLen * (1.0 - pRib)).toFixed(1)}}`;
      }}

      const cardL = document.getElementById("kt21CardL");
      const cardR = document.getElementById("kt21CardR");
      const pCards = timeProgress(tSec, 0.02, 0.28, velvetC2);
      const holdOsc = tSec > 0.30 ? Math.sin((tSec - 0.30) * 2.2) : 0.0;
      if (cardL) {{
        const dxL = -68.0 * (1.0 - pCards);
        const rotL = -10.0 * (1.0 - pCards) + (-5.0 + holdOsc * 0.7) * pCards;
        cardL.style.opacity = String(Math.min(1.0, pCards * 1.7).toFixed(4));
        cardL.style.transform = `translate(calc(-50% + ${{dxL.toFixed(2)}}px), -50%) rotate(${{rotL.toFixed(2)}}deg) scale(${{(0.90 + 0.10 * pCards).toFixed(4)}})`;
      }}
      if (cardR) {{
        const dxR = 68.0 * (1.0 - pCards);
        const rotR = 10.0 * (1.0 - pCards) + (5.0 - holdOsc * 0.7) * pCards;
        cardR.style.opacity = String(Math.min(1.0, pCards * 1.7).toFixed(4));
        cardR.style.transform = `translate(calc(-50% + ${{dxR.toFixed(2)}}px), -50%) rotate(${{rotR.toFixed(2)}}deg) scale(${{(0.90 + 0.10 * pCards).toFixed(4)}})`;
      }}

      const hero = document.getElementById("kt21Hero");
      if (hero) {{
        const pH = timeProgress(tSec, HERO_AT, 0.32, velvetC2);
        const dyH = 85.0 * (1.0 - pH);
        hero.style.opacity = String(Math.min(1.0, pH * 1.8).toFixed(4));
        hero.style.transform = `translate3d(0, ${{dyH.toFixed(2)}}px, 0) scaleX(${{SCALE_X}})`;
      }}

      const lead = document.getElementById("kt21Lead");
      if (lead) {{
        const pL = timeProgress(tSec, LEAD_AT, 0.24, velvetC2);
        lead.style.opacity = String(pL.toFixed(4));
        lead.style.transform = `translate(calc(-50%), ${{(16.0 * (1.0 - pL)).toFixed(2)}}px)`;
      }}

      const syncBadge = document.getElementById("kt21SyncBadge");
      const syncSvg = document.getElementById("kt21SyncSvg");
      if (syncBadge) {{
        const rawS = Math.max(0, Math.min(1, (tSec - 0.16) / 0.24));
        const spS = easeOutBack(rawS, 1.55);
        syncBadge.style.opacity = String(Math.min(1.0, rawS * 2.4).toFixed(4));
        syncBadge.style.transform = `translate(-50%, -50%) scale(${{(0.55 + 0.45 * spS).toFixed(4)}})`;
      }}
      if (syncSvg) {{
        const spinDur = Math.max(0.65, clipDurSec > 0.2 ? clipDurSec - 0.16 : 1.15);
        const uSpin = Math.max(0, Math.min(1, (tSec - 0.16) / spinDur));
        const deg = 360.0 * velvetC2(uSpin);
        syncSvg.style.transform = `rotate(${{deg.toFixed(2)}}deg)`;
      }}

      const rig = document.getElementById("ktRig");
      if (rig && totalFrames > 1 && clipDurSec > EXIT_DUR * 1.6 && tSec > clipDurSec - EXIT_DUR) {{
        const uEx = Math.max(0, Math.min(1, (tSec - (clipDurSec - EXIT_DUR)) / EXIT_DUR));
        rig.style.opacity = String(Math.max(0, 1.0 - velvetC2(uEx)).toFixed(4));
      }} else if (rig) {{
        rig.style.opacity = "1";
      }}
    }};
    window.__setFrame(1, 1, 60);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme="light")


# 22. `kt22_dark_glass_highlight_box` (`SIL_DARK_GLASS_HIGHLIGHT`, default 1080x560)
def _build_kt22_dark_glass_highlight_box(props: dict[str, Any], width: int, height: int) -> str:
    sx = width / 1080.0
    hero_text = nfc(
        props.get("hero_text") or props.get("main_text") or "Hiệu ứng giữ chân"
    ).strip()
    body_text = nfc(
        props.get("body_text") if props.get("body_text") is not None else (props.get("sub_text") or "thực sự tạo khác biệt lớn ở ba giây đầu tiên")
    ).strip()

    card_w = int(round(1000 * sx))  # v10.0.0: 820 -> 1000 so the 64 px title fits on one line
    inner_w = int(round(900 * sx))
    hero_px = _legible_px(
        int(props["hero_size"]) if props.get("hero_size")
        else _auto_typo_px(hero_text or "A", 900, min_px=MIN_OVERLAY_FONT_PX, max_px=72, char_factor=0.56, usable_ratio=0.94),
        sx,
    )
    body_px = _legible_px(props.get("body_size") or 36, sx)
    # v10.0.3: a title wider than the card's inner width wraps on measured width (font px never below the legibility floor) instead
    # of running over the card edge; the plate then grows to the card (KT_FIT_HEIGHT_TEMPLATES)
    hero_px, hero_lines = ws_fit_lines(hero_text, hero_px, [(0.0, 1.0, -0.02)], inner_w - 2 * 0.16 * hero_px, weight=700, italic=True,
                                       guarded=False, one_line_min_px=MIN_OVERLAY_FONT_PX, max_lines=3)
    hero_html = kt_lines_html(hero_lines)

    body_words = body_text.split() if body_text else []
    raw_body_onsets = props.get("body_onsets") or props.get("syllable_onsets")
    _, body_times = _normalize_podcast_word_onsets(
        [],
        body_words,
        raw_body_onsets,
        lead_start_s=float(props.get("body_at_s", 0.28)),
        hero_step_s=float(props.get("body_word_step_s", 0.085)),
    )
    body_spans = " ".join(
        f'<span class="kt22-body-w" data-at="{body_times[i]:.4f}">{esc(w)}</span>'
        for i, w in enumerate(body_words)
    )

    wipe_start_f = float(props.get("wipe_start_frame", 12.0))
    wipe_end_f = float(props.get("wipe_end_frame", 34.0))
    exit_dur_s = float(props.get("exit_dur_s", 0.14))

    css = f"""
    .kt22-stage {{
      position: relative;
      width: {width}px;
      height: {height}px;
      display: flex;
      align-items: center;
      justify-content: center;
      background: transparent;
      will-change: transform, opacity, filter;
    }}

    .kt22-card {{
      position: relative;
      width: {card_w}px;
      padding: {int(round(38 * sx))}px {int(round(48 * sx))}px {int(round(42 * sx))}px {int(round(48 * sx))}px;
      border-radius: {int(round(26 * sx))}px;
      background: linear-gradient(180deg, rgba(16, 17, 22, 0.90) 0%, rgba(12, 13, 18, 0.87) 100%);
      border: 1.5px solid rgba(255, 255, 255, 0.14);
      box-shadow:
        0 16px 40px rgba(0, 0, 0, 0.60),
        inset 0 1px 0 rgba(255, 255, 255, 0.12);
      display: flex;
      flex-direction: column;
      align-items: center;
      text-align: center;
      opacity: 0;
      will-change: transform, opacity;
    }}

    .kt22-title-wrap {{
      position: relative;
      display: inline-block;
      max-width: {inner_w}px;
      margin-bottom: {int(round(16 * sx))}px;
    }}

    .kt22-title-base,
    .kt22-title-amber {{
      display: inline-block;
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 700;
      font-style: italic;
      font-size: {hero_px}px;
      line-height: 1.18;
      letter-spacing: -0.02em;
      padding: 0.24em 0.16em 0.12em 0.10em;
      margin: -0.20em -0.08em -0.08em -0.04em;
      white-space: nowrap;
    }}

    .kt22-title-base {{
      color: #FFFFFF;
      text-shadow: 0 3px 12px rgba(0, 0, 0, 0.65);
    }}

    .kt22-title-amber {{
      position: absolute;
      left: 0;
      top: 0;
      background: linear-gradient(180deg, #FFD25A 0%, #FFB43B 42%, #FF7A18 100%);
      -webkit-background-clip: text;
      background-clip: text;
      color: transparent;
      -webkit-text-fill-color: transparent;
      filter: drop-shadow(0 0 14px rgba(255, 138, 36, 0.68));
      pointer-events: none;
      will-change: -webkit-mask-image, mask-image, opacity;
    }}

    .kt22-divider {{
      width: 100%;
      height: 2px;
      margin-bottom: {int(round(18 * sx))}px;
      background: linear-gradient(90deg, rgba(255,180,59,0) 0%, rgba(255,152,48,0.55) 50%, rgba(255,122,24,0) 100%);
      transform-origin: left center;
      transform: scaleX(0);
      opacity: 0;
      will-change: transform, opacity;
    }}

    .kt22-body {{
      display: flex;
      flex-wrap: wrap;
      justify-content: center;
      column-gap: 0.24em;
      row-gap: 0.10em;
      max-width: {inner_w}px;
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 400;
      font-style: italic;
      font-size: {body_px}px;
      line-height: 1.42;
      color: #E5E7EB;
      padding: 0.16em 0.08em 0.08em 0.08em;
    }}

    .kt22-body-w {{
      display: inline-block;
      opacity: 0;
      will-change: transform, opacity;
    }}
    """

    body = f"""
    <div class="kt22-stage" id="ktRig">
      <div class="kt22-card kt-fit-box" id="kt22Card" data-fit-pad="16">
        <div class="kt22-title-wrap">
          <span class="kt22-title-base">{hero_html}</span>
          <span class="kt22-title-amber" id="kt22TitleAmber">{hero_html}</span>
        </div>
        <div class="kt22-divider" id="kt22Divider"></div>
        <div class="kt22-body">{body_spans}</div>
      </div>
    </div>
    """

    js = f"""
    const WIPE_F0 = {wipe_start_f};
    const WIPE_F1 = {wipe_end_f};
    const EXIT_DUR = {exit_dur_s};

    window.__setFrame = function(frameIdx, totalFrames, fps) {{
      const safeFps = Math.max(1, Number(fps) || 60);
      const clipDurSec = totalFrames <= 1 ? 0 : totalFrames / safeFps;
      const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, 1.15);
      const fNow = tSec * safeFps;

      const rig = document.getElementById("ktRig");
      const card = document.getElementById("kt22Card");
      if (rig) {{
        rig.style.opacity = "1";
        rig.style.transform = "";
        rig.style.filter = "none";
      }}

      if (card) {{
        const pCard = timeProgress(tSec, 0.0, 12.0 / 60.0, velvetC2);
        const sc = 0.86 + 0.14 * pCard;
        const dy = 16.0 * (1.0 - pCard);
        card.style.opacity = String(Math.min(1.0, pCard * 1.4).toFixed(4));
        card.style.transform = `translate3d(0, ${{dy.toFixed(2)}}px, 0) scale(${{sc.toFixed(4)}})`;
        applyHoldMicroFloat(card, tSec, 0.24, 2.4, 0.010);
      }}

      // Smooth warm golden-orange light sweep across title over frames 12..34!
      const amber = document.getElementById("kt22TitleAmber");
      const divEl = document.getElementById("kt22Divider");
      const uWipe = Math.max(0.0, Math.min(1.0, (fNow - WIPE_F0) / Math.max(1.0, WIPE_F1 - WIPE_F0)));
      const eWipe = velvetC2(uWipe);
      if (amber) {{
        if (eWipe <= 0.002) {{
          amber.style.opacity = "0";
        }} else {{
          const s1 = Math.max(0.0, eWipe * 116.0 - 16.0);
          const s2 = Math.min(100.0, eWipe * 116.0);
          const mask = `linear-gradient(90deg, rgba(0,0,0,1) ${{s1.toFixed(1)}}%, rgba(0,0,0,0) ${{s2.toFixed(1)}}%)`;
          amber.style.opacity = "1";
          amber.style.webkitMaskImage = mask;
          amber.style.maskImage = mask;
        }}
      }}
      if (divEl) {{
        divEl.style.opacity = String((0.85 * eWipe).toFixed(4));
        divEl.style.transform = `scaleX(${{eWipe.toFixed(4)}})`;
      }}

      document.querySelectorAll(".kt22-body-w").forEach((el) => {{
        const at = Number(el.dataset.at || 0.28);
        const p = timeProgress(tSec, at, 0.15, velvetC2);
        el.style.opacity = String(Math.min(1.0, p * 1.5).toFixed(4));
        el.style.transform = `translate3d(0, ${{(10.0 * (1.0 - p)).toFixed(2)}}px, 0)`;
      }});

      if (rig && totalFrames > 1) {{
        applyCleanExit(rig, tSec, clipDurSec, EXIT_DUR);
      }}
    }};
    window.__setFrame(1, 1, 60);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme="dark")


# 23. `kt23_3d_orbit_pills_dual_plane` (`SIL_3D_ORBIT_PILLS`, default 1080x1920)
def _build_kt23_3d_orbit_pills_dual_plane(props: dict[str, Any], width: int, height: int) -> str:
    sx = width / 1080.0
    sy = height / 1920.0
    raw_items = props.get("items") or ["Vị trí", "Diện tích", "mức giá"]
    if isinstance(raw_items, str):
        items = [nfc(x).strip() for x in raw_items.split(",") if nfc(x).strip()]
    else:
        items = [nfc(x).strip() for x in raw_items if nfc(x).strip()]
    if not items:
        items = ["Vị trí", "Diện tích", "mức giá"]

    plane = nfc(props.get("plane") or "front").strip().lower()
    if plane not in ("front", "back", "both"):
        plane = "front"

    orbit_rx = float(props.get("orbit_radius_x", 395.0)) * sx
    orbit_rz = float(props.get("orbit_radius_z", 280.0)) * sx
    tilt_x_deg = float(props.get("orbit_tilt_x_deg", -7.5))
    center_x = float(props.get("center_x", 540.0)) * sx
    center_y = float(props.get("center_y", 1075.0)) * sy
    pause_sec = float(props.get("pause_sec", 0.35))
    exit_dur_s = float(props.get("exit_dur_s", 0.16))
    font_px = _legible_px(props.get("font_size") or 72, sx)  # v10.0.0: 60 -> 72: the orbit depth scale (~0.92) kept 60 px at 55
    border_w = round(3.4 * sx, 2)

    pills_html = "\n".join(
        f'''      <div class="kt23-pill" id="kt23Pill{i}" data-idx="{i}">
        <span class="kt23-pill-label">{esc(lbl)}</span>
      </div>'''
        for i, lbl in enumerate(items)
    )

    css = f"""
    .kt23-stage {{
      position: relative;
      width: {width}px;
      height: {height}px;
      overflow: hidden;
      background: transparent;
      will-change: opacity;
    }}

    .kt23-pill {{
      position: absolute;
      left: 0;
      top: 0;
      min-width: {int(round(344 * sx))}px;
      padding: {int(round(22 * sy))}px {int(round(56 * sx))}px {int(round(24 * sy))}px {int(round(56 * sx))}px;
      border-radius: 999px;
      background: linear-gradient(155deg, rgba(24, 28, 38, 0.94) 0%, rgba(20, 23, 30, 0.92) 55%, rgba(12, 14, 20, 0.95) 100%);
      border: {border_w}px solid #F5C451;
      box-shadow:
        0 0 {int(round(26 * sx))}px rgba(245, 196, 81, 0.44),
        0 {int(round(16 * sy))}px {int(round(36 * sy))}px rgba(0, 0, 0, 0.58),
        inset 0 1.5px 0 rgba(255, 244, 204, 0.34),
        inset 0 -2px 10px rgba(245, 196, 81, 0.16);
      display: flex;
      align-items: center;
      justify-content: center;
      transform-style: preserve-3d;
      backface-visibility: visible;
      -webkit-backface-visibility: visible;
      opacity: 0;
      will-change: transform, opacity, filter;
    }}

    .kt23-pill-label {{
      display: inline-block;
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 800;
      font-size: {font_px}px;
      line-height: 1.15;
      letter-spacing: -0.015em;
      color: #FFFFFF;
      padding-top: 0.24em;
      padding-bottom: 0.08em;
      margin-top: -0.18em;
      white-space: nowrap;
      text-shadow: 0 3px 12px rgba(0, 0, 0, 0.72);
      backface-visibility: visible;
      -webkit-backface-visibility: visible;
    }}
    """

    body = f"""
    <div class="kt23-stage" id="ktRig">
{pills_html}
    </div>
    """

    js = f"""
    const ITEMS_COUNT = {len(items)};
    const PLANE_MODE = {json.dumps(plane)};
    const ORBIT_RX = {orbit_rx:.3f};
    const ORBIT_RZ = {orbit_rz:.3f};
    const TILT_X_DEG = {tilt_x_deg:.3f};
    const TILT_X_RAD = TILT_X_DEG * Math.PI / 180.0;
    const CENTER_X = {center_x:.3f};
    const CENTER_Y = {center_y:.3f};
    const PAUSE_SEC = {pause_sec:.4f};
    const EXIT_DUR = {exit_dur_s:.4f};

    function _normAngle(rad) {{
      let a = rad % (Math.PI * 2.0);
      if (a > Math.PI) a -= Math.PI * 2.0;
      if (a < -Math.PI) a += Math.PI * 2.0;
      return a;
    }}

    function _computeOrbitAngle(tSec, clipDurSec) {{
      const N = Math.max(1, ITEMS_COUNT);
      const stepRad = (Math.PI * 2.0) / N;
      const tIn = Math.min(0.24, clipDurSec * 0.08);
      const tEnd = Math.max(tIn + 0.6, clipDurSec - Math.min(0.22, clipDurSec * 0.08));
      const win = Math.max(0.4, tEnd - tIn);
      const effPause = Math.min(PAUSE_SEC, (win * 0.55) / N);
      const transCount = Math.max(1, N - 1);
      const glideDur = Math.max(0.18, (win - N * effPause) / transCount);

      if (tSec < tIn) {{
        const u = Math.max(0.0, Math.min(1.0, tSec / Math.max(0.001, tIn)));
        return 0.42 * (1.0 - velvetC2(u));
      }}

      let cursor = tIn;
      for (let k = 0; k < N; k++) {{
        const pauseEnd = cursor + effPause;
        if (tSec <= pauseEnd || k === N - 1) {{
          const breathe = 0.018 * Math.sin(tSec * 2.6);
          return -k * stepRad + breathe;
        }}
        const glideEnd = pauseEnd + glideDur;
        if (tSec <= glideEnd) {{
          const u = Math.max(0.0, Math.min(1.0, (tSec - pauseEnd) / Math.max(0.001, glideDur)));
          return -(k + velvetC2(u)) * stepRad;
        }}
        cursor = glideEnd;
      }}
      return -(N - 1) * stepRad;
    }}

    window.__setFrame = function(frameIdx, totalFrames, fps) {{
      const safeFps = Math.max(1, Number(fps) || 60);
      const clipDurSec = totalFrames <= 1 ? 3.6 : totalFrames / safeFps;
      const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, 2.95);

      const rig = document.getElementById("ktRig");
      if (rig) {{
        rig.style.opacity = "1";
        rig.style.transform = "";
        rig.style.filter = "none";
      }}

      const pEnter = timeProgress(tSec, 0.0, 0.24, velvetC2);
      const baseAngle = _computeOrbitAngle(tSec, clipDurSec);
      const stepRad = (Math.PI * 2.0) / Math.max(1, ITEMS_COUNT);
      const persp = 1120.0;

      for (let i = 0; i < ITEMS_COUNT; i++) {{
        const el = document.getElementById("kt23Pill" + i);
        if (!el) continue;
        const theta = _normAngle(baseAngle + i * stepRad);
        const cosT = Math.cos(theta);
        const sinT = Math.sin(theta);

        const isBack = cosT < 0.0;
        if ((PLANE_MODE === "back" && !isBack) || (PLANE_MODE === "front" && isBack)) {{
          el.style.opacity = "0";
          el.style.visibility = "hidden";
          continue;
        }}
        el.style.visibility = "visible";

        const x3d = ORBIT_RX * sinT;
        const z3d = ORBIT_RZ * cosT;
        const y3d = -z3d * Math.sin(TILT_X_RAD);
        const depthScale = ((persp - ORBIT_RZ * 0.42) / Math.max(260.0, persp - z3d)) * (0.86 + 0.18 * pEnter);
        const rotYDeg = (theta * 180.0) / Math.PI;
        const px = CENTER_X + x3d;
        const py = CENTER_Y + y3d;

        el.style.zIndex = String(Math.round(1000 + z3d));
        el.style.transform =
          `translate3d(${{px.toFixed(2)}}px, ${{py.toFixed(2)}}px, 0) ` +
          `translate(-50%, -50%) perspective(1120px) ` +
          `rotateX(${{TILT_X_DEG.toFixed(2)}}deg) rotateY(${{rotYDeg.toFixed(2)}}deg) ` +
          `scale(${{depthScale.toFixed(4)}})`;

        if (isBack) {{
          el.style.filter = "brightness(0.58) blur(1.4px)";
          el.style.opacity = String((Math.min(1.0, pEnter * 1.25) * 0.88).toFixed(4));
        }} else {{
          el.style.filter = "none";
          const frontAlpha = Math.min(1.0, pEnter * 1.35) * (0.86 + 0.14 * cosT);
          el.style.opacity = String(frontAlpha.toFixed(4));
        }}
      }}

      if (rig && totalFrames > 1) {{
        applyCleanExit(rig, tSec, clipDurSec, EXIT_DUR);
      }}
    }};
    window.__setFrame(1, 1, 60);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme="dark")


# 24. `kt24_realestate_progress_and_checklist` (`SIL_RE_PROGRESS_CHECKLIST`, default 1080x1920)
def _build_kt24_realestate_progress_and_checklist(props: dict[str, Any], width: int, height: int) -> str:
    sx = width / 1080.0
    sy = height / 1920.0
    mode = nfc(props.get("mode") or "progress_bar").strip().lower()
    if mode not in ("progress_bar", "dual_checklist"):
        mode = "progress_bar"
    exit_dur_s = float(props.get("exit_dur_s", 0.14))

    if mode == "progress_bar":
        kicker_text = nfc(props.get("kicker_text") or props.get("kicker") or "Gần").strip()
        bar_label = nfc(props.get("bar_label") or props.get("main_text") or "BÀN GIAO").strip()
        bottom_text = nfc(props.get("bottom_text") or props.get("accent_text") or "Quay lại mua").strip()
        start_pct = float(props.get("start_pct", 54.0))
        end_pct = float(props.get("end_pct", 100.0))
        sweep_start_s = float(props.get("sweep_start_s", 0.14))
        sweep_end_s = float(props.get("sweep_end_s", 1.26))
        bottom_at_s = float(props.get("bottom_at_s", 1.08))
        center_y = float(props.get("center_y", 1060.0)) * sy

        track_w = int(round(680 * sx))
        track_h = int(round(92 * sy))
        kicker_px = _legible_px(props.get("kicker_size") or secondary_text_px(props), sx)
        label_px = _legible_px(props.get("label_size") or 38, sx)
        bottom_px = _legible_px(props.get("bottom_size") or 66, sx)
        tip_px = _legible_px(28, sx)

        css = f"""
        .kt24-stage {{
          position: relative;
          width: {width}px;
          height: {height}px;
          overflow: hidden;
          background: transparent;
          will-change: transform, opacity;
        }}

        .kt24-pb-rig {{
          position: absolute;
          left: 50%;
          top: {center_y:.1f}px;
          width: {track_w}px;
          transform: translate(-50%, -50%);
          display: flex;
          flex-direction: column;
          align-items: center;
        }}

        .kt24-pb-header {{
          position: relative;
          width: 100%;
          height: {int(round(max(74 * sy, kicker_px * 1.42, tip_px * 1.6)))}px;
          margin-bottom: {int(round(12 * sy))}px;
        }}

        .kt24-kicker {{
          position: absolute;
          left: {int(round(8 * sx))}px;
          bottom: {int(round(2 * sy))}px;
          font-family: 'Be Vietnam Pro', sans-serif;
          font-weight: 800;
          font-size: {kicker_px}px;
          line-height: 1.1;
          padding-top: 0.24em;
          padding-bottom: 0.06em;
          background: linear-gradient(180deg, #FFFFFF 0%, #E2E8F0 52%, #94A3B8 100%);
          -webkit-background-clip: text;
          background-clip: text;
          color: transparent;
          -webkit-text-fill-color: transparent;
          filter: drop-shadow(0 5px 14px rgba(0, 0, 0, 0.72));
          opacity: 0;
          will-change: transform, opacity;
        }}

        .kt24-tooltip {{
          position: absolute;
          bottom: {int(round(4 * sy))}px;
          left: 0px;
          transform: translateX(-50%);
          padding: {int(round(8 * sy))}px {int(round(18 * sx))}px;
          border-radius: {int(round(12 * sx))}px;
          background: linear-gradient(180deg, #EF4444 0%, #DC2626 52%, #991B1B 100%);
          border: 1.6px solid rgba(254, 202, 202, 0.75);
          box-shadow: 0 8px 22px rgba(220, 38, 38, 0.55), 0 4px 10px rgba(0, 0, 0, 0.48);
          font-family: 'Be Vietnam Pro', sans-serif;
          font-weight: 800;
          font-size: {tip_px}px;
          color: #FFFFFF;
          white-space: nowrap;
          opacity: 0;
          will-change: transform, left, opacity;
        }}

        .kt24-tooltip::after {{
          content: '';
          position: absolute;
          left: 50%;
          bottom: -{int(round(9 * sy))}px;
          transform: translateX(-50%);
          border-left: {int(round(9 * sx))}px solid transparent;
          border-right: {int(round(9 * sx))}px solid transparent;
          border-top: {int(round(10 * sy))}px solid #991B1B;
        }}

        .kt24-track {{
          position: relative;
          width: {track_w}px;
          height: {track_h}px;
          border-radius: {int(round(22 * sx))}px;
          overflow: hidden;
          background: linear-gradient(180deg, #F8FAFC 0%, #E2E8F0 52%, #CBD5E1 100%);
          border: 2.4px solid rgba(255, 255, 255, 0.90);
          box-shadow:
            0 {int(round(18 * sy))}px {int(round(42 * sy))}px rgba(0, 0, 0, 0.56),
            inset 0 2px 6px rgba(255, 255, 255, 0.85),
            inset 0 -3px 8px rgba(15, 23, 42, 0.18);
          opacity: 0;
          will-change: transform, opacity;
        }}

        .kt24-fill {{
          position: absolute;
          left: 0;
          top: 0;
          bottom: 0;
          width: 54%;
          background: linear-gradient(90deg, #4C1324 0%, #881D3B 54%, #B8254B 100%);
          box-shadow: inset 0 2px 0 rgba(255, 200, 215, 0.35), 4px 0 18px rgba(184, 37, 75, 0.55);
          will-change: width;
        }}

        .kt24-fill::after {{
          content: '';
          position: absolute;
          left: 0;
          right: 0;
          top: 0;
          height: 44%;
          background: linear-gradient(180deg, rgba(255, 255, 255, 0.24) 0%, rgba(255, 255, 255, 0.0) 100%);
        }}

        .kt24-bar-label {{
          position: absolute;
          inset: 0;
          display: flex;
          align-items: center;
          justify-content: center;
          font-family: 'Be Vietnam Pro', sans-serif;
          font-weight: 800;
          font-size: {label_px}px;
          letter-spacing: 0.08em;
          color: #FFFFFF;
          padding-top: 0.24em;
          margin-top: -0.14em;
          text-shadow: 0 3px 12px rgba(20, 6, 12, 0.82), 0 0 2px rgba(0, 0, 0, 0.65);
          z-index: 3;
        }}

        .kt24-bottom-cta {{
          margin-top: {int(round(20 * sy))}px;
          font-family: 'Be Vietnam Pro', sans-serif;
          font-weight: 900;
          font-size: {bottom_px}px;
          line-height: 1.12;
          letter-spacing: -0.02em;
          padding: 0.24em 0.14em 0.10em 0.14em;
          background: linear-gradient(180deg, #FB7185 0%, #BE123C 44%, #6B1028 100%);
          -webkit-background-clip: text;
          background-clip: text;
          color: transparent;
          -webkit-text-fill-color: transparent;
          -webkit-text-stroke: {round(1.6 * sx, 2)}px rgba(255, 240, 245, 0.88);
          filter: drop-shadow(0 8px 22px rgba(76, 19, 36, 0.78));
          opacity: 0;
          will-change: transform, opacity;
        }}
        """

        body = f"""
        <div class="kt24-stage" id="ktRig">
          <div class="kt24-pb-rig">
            <div class="kt24-pb-header">
              <div class="kt24-kicker" id="kt24Kicker">{esc(kicker_text)}</div>
              <div class="kt24-tooltip" id="kt24Tooltip">{int(round(start_pct))}%</div>
            </div>
            <div class="kt24-track" id="kt24Track">
              <div class="kt24-fill" id="kt24Fill"></div>
              <div class="kt24-bar-label">{esc(bar_label)}</div>
            </div>
            <div class="kt24-bottom-cta" id="kt24Bottom">{esc(bottom_text)}</div>
          </div>
        </div>
        """

        js = f"""
        const START_PCT = {start_pct:.3f};
        const END_PCT = {end_pct:.3f};
        const SWEEP_S0 = {sweep_start_s:.4f};
        const SWEEP_S1 = {sweep_end_s:.4f};
        const BOTTOM_AT = {bottom_at_s:.4f};
        const TRACK_W = {track_w};
        const EXIT_DUR = {exit_dur_s:.4f};

        window.__setFrame = function(frameIdx, totalFrames, fps) {{
          const safeFps = Math.max(1, Number(fps) || 60);
          const clipDurSec = totalFrames <= 1 ? 2.0 : totalFrames / safeFps;
          const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, 1.45);

          const rig = document.getElementById("ktRig");
          if (rig) {{
            rig.style.opacity = "1";
            rig.style.transform = "";
            rig.style.filter = "none";
          }}

          const pTrack = timeProgress(tSec, 0.0, 0.22, player3Snap);
          const pKick = timeProgress(tSec, 0.05, 0.22, velvetC2);
          const uSweep = Math.max(0.0, Math.min(1.0, (tSec - SWEEP_S0) / Math.max(0.05, SWEEP_S1 - SWEEP_S0)));
          const eSweep = uSweep * uSweep * uSweep * (uSweep * (uSweep * 6.0 - 15.0) + 10.0);
          const pct = START_PCT + (END_PCT - START_PCT) * eSweep;

          const track = document.getElementById("kt24Track");
          const fill = document.getElementById("kt24Fill");
          const tip = document.getElementById("kt24Tooltip");
          const kick = document.getElementById("kt24Kicker");
          const bot = document.getElementById("kt24Bottom");

          if (track) {{
            track.style.opacity = String(Math.min(1.0, pTrack * 1.4).toFixed(4));
            track.style.transform = `translate3d(0, ${{(18.0 * (1.0 - pTrack)).toFixed(2)}}px, 0) scale(${{(0.92 + 0.08 * pTrack).toFixed(4)}})`;
          }}
          if (fill) {{
            fill.style.width = `${{pct.toFixed(2)}}%`;
          }}
          if (tip) {{
            const edgeX = Math.max(46, Math.min(TRACK_W - 44, (pct / 100.0) * TRACK_W));
            tip.style.left = `${{edgeX.toFixed(1)}}px`;
            tip.textContent = `${{Math.round(pct)}}%`;
            tip.style.opacity = String(Math.min(1.0, pTrack * 1.4).toFixed(4));
            const bobY = -2.5 * Math.sin(tSec * 5.2) * (1.0 - uSweep);
            tip.style.transform = `translateX(-50%) translate3d(0, ${{(12.0 * (1.0 - pTrack) + bobY).toFixed(2)}}px, 0)`;
          }}
          if (kick) {{
            kick.style.opacity = String(Math.min(1.0, pKick * 1.4).toFixed(4));
            kick.style.transform = `translate3d(${{(-16.0 * (1.0 - pKick)).toFixed(2)}}px, 0, 0)`;
          }}
          if (bot) {{
            const pBot = timeProgress(tSec, BOTTOM_AT, 0.24, player3Snap);
            bot.style.opacity = String(Math.min(1.0, pBot * 1.45).toFixed(4));
            bot.style.transform = `translate3d(0, ${{(26.0 * (1.0 - pBot)).toFixed(2)}}px, 0) scale(${{(0.84 + 0.16 * pBot).toFixed(4)}})`;
          }}

          if (rig && totalFrames > 1) {{
            applyCleanExit(rig, tSec, clipDurSec, EXIT_DUR);
          }}
        }};
        window.__setFrame(1, 1, 60);
        """
        return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme="dark")

    # mode == "dual_checklist"
    default_items = [
        {"icon": "house", "text": "LÀ NHÀ XÂY XONG"},
        {"icon": "banknote", "text": "TIỀN CHUẨN BỊ ĐỦ"},
    ]
    raw_items = props.get("items") or default_items
    cards: list[dict[str, str]] = []
    for idx_c, it in enumerate(list(raw_items)[:3]):
        if isinstance(it, dict):
            cards.append({
                "icon": nfc(it.get("icon") or ("house" if idx_c == 0 else "banknote")).strip().lower(),
                "text": nfc(it.get("text") or it.get("label") or "").strip(),
            })
        else:
            cards.append({
                "icon": "house" if idx_c == 0 else "banknote",
                "text": nfc(it).strip(),
            })
    if not cards:
        cards = default_items

    lead_text = nfc(props.get("lead_text") if props.get("lead_text") is not None else "Và Quyết định").strip()
    raw_triggers = props.get("card_triggers_s")
    if isinstance(raw_triggers, list) and len(raw_triggers) >= len(cards):
        card_triggers = [float(x) for x in raw_triggers[: len(cards)]]
    else:
        stagger_s = float(props.get("stagger_s", 0.85))
        card_triggers = [round(0.14 + i * stagger_s, 4) for i in range(len(cards))]
    lead_at_s = float(props.get("lead_at_s", card_triggers[-1] + 0.78))
    center_y = float(props.get("center_y", 1415.0)) * sy

    card_w = int(round(800 * sx))
    card_h = int(round(106 * sy))
    icon_box = int(round(68 * sx))
    card_px = _legible_px(props.get("font_size") or 34, sx)
    lead_px = _legible_px(props.get("lead_size") or 54, sx)

    def _svg_icon(kind: str) -> str:
        if kind == "banknote":
            return (
                '<svg viewBox="0 0 48 48" width="38" height="38" fill="none" stroke="#F3D48B" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">'
                '<rect x="5" y="11" width="38" height="26" rx="4"/>'
                '<circle cx="24" cy="24" r="6.5"/>'
                '<path d="M10 16h2M36 16h2M10 32h2M36 32h2"/>'
                '<path d="M24 20.5v7M22 22.3c0-1 4-1 4 0s-4 1.6-4 2.8 4 1.2 4 0"/>'
                '</svg>'
            )
        if kind == "check":
            return (
                '<svg viewBox="0 0 48 48" width="38" height="38" fill="none" stroke="#F3D48B" stroke-width="3" stroke-linecap="round" stroke-linejoin="round">'
                '<circle cx="24" cy="24" r="16"/>'
                '<path d="M16 24.5l5.5 5.5L33 18.5"/>'
                '</svg>'
            )
        return (
            '<svg viewBox="0 0 48 48" width="38" height="38" fill="none" stroke="#F3D48B" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">'
            '<path d="M7 22.5L24 8l17 14.5"/>'
            '<path d="M12 19v20h24V19"/>'
            '<rect x="20" y="27" width="8" height="12" rx="1"/>'
            '<rect x="16" y="20" width="5" height="5" rx="0.8"/>'
            '<rect x="27" y="20" width="5" height="5" rx="0.8"/>'
            '</svg>'
        )

    cards_html = "\n".join(
        f'''        <div class="kt24-card" id="kt24Card{i}" data-at="{card_triggers[i]:.4f}">
          <div class="kt24-sheen" id="kt24Sheen{i}"></div>
          <div class="kt24-icon-box">{_svg_icon(c["icon"])}</div>
          <div class="kt24-card-text">{esc(c["text"])}</div>
        </div>'''
        for i, c in enumerate(cards)
    )
    lead_html = f'<div class="kt24-lead" id="kt24Lead">{esc(lead_text)}</div>' if lead_text else ""

    css = f"""
    .kt24-stage {{
      position: relative;
      width: {width}px;
      height: {height}px;
      overflow: hidden;
      background: transparent;
      will-change: opacity;
    }}

    .kt24-cl-rig {{
      position: absolute;
      left: 50%;
      top: {center_y:.1f}px;
      width: {card_w}px;
      transform: translate(-50%, -50%);
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: {int(round(18 * sy))}px;
    }}

    .kt24-lead {{
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 800;
      font-size: {lead_px}px;
      line-height: 1.15;
      letter-spacing: -0.02em;
      color: #FFFFFF;
      padding-top: 0.24em;
      padding-bottom: 0.04em;
      margin-bottom: {int(round(4 * sy))}px;
      text-shadow: 0 6px 22px rgba(0, 0, 0, 0.85), 0 2px 6px rgba(0, 0, 0, 0.72);
      opacity: 0;
      will-change: transform, opacity;
    }}

    .kt24-card {{
      position: relative;
      width: {card_w}px;
      height: {card_h}px;
      padding: 0 {int(round(26 * sx))}px;
      border-radius: {int(round(22 * sx))}px;
      overflow: hidden;
      background: linear-gradient(135deg, rgba(24, 28, 36, 0.96) 0%, rgba(12, 14, 20, 0.97) 52%, rgba(28, 32, 42, 0.95) 100%);
      border: 2.2px solid rgba(235, 202, 128, 0.84);
      box-shadow:
        0 {int(round(18 * sy))}px {int(round(42 * sy))}px rgba(0, 0, 0, 0.65),
        0 0 {int(round(18 * sx))}px rgba(235, 202, 128, 0.22),
        inset 0 1.5px 0 rgba(255, 245, 214, 0.36),
        inset 0 -2px 8px rgba(0, 0, 0, 0.45);
      display: flex;
      align-items: center;
      gap: {int(round(28 * sx))}px;
      opacity: 0;
      will-change: transform, opacity;
    }}

    .kt24-sheen {{
      position: absolute;
      top: -40%;
      left: -45%;
      width: 38%;
      height: 180%;
      background: linear-gradient(115deg, rgba(255,244,210,0) 0%, rgba(255,244,210,0.34) 50%, rgba(255,244,210,0) 100%);
      transform: skewX(-22deg) translateX(0px);
      pointer-events: none;
      opacity: 0;
      will-change: transform, opacity;
    }}

    .kt24-icon-box {{
      flex: 0 0 {icon_box}px;
      width: {icon_box}px;
      height: {icon_box}px;
      border-radius: {int(round(14 * sx))}px;
      background: linear-gradient(160deg, rgba(44, 38, 26, 0.92) 0%, rgba(18, 17, 20, 0.96) 100%);
      border: 1.8px solid rgba(235, 202, 128, 0.78);
      box-shadow: inset 0 1px 0 rgba(255, 244, 210, 0.30), 0 4px 12px rgba(0, 0, 0, 0.42);
      display: flex;
      align-items: center;
      justify-content: center;
    }}

    .kt24-card-text {{
      flex: 1;
      text-align: center;
      padding-right: {int(round(42 * sx))}px;
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 800;
      font-size: {card_px}px;
      letter-spacing: 0.04em;
      color: #F8FAFC;
      padding-top: 0.24em;
      padding-bottom: 0.06em;
      margin-top: -0.14em;
      text-shadow: 0 2px 10px rgba(0, 0, 0, 0.72);
      white-space: nowrap;
    }}
    """

    body = f"""
    <div class="kt24-stage" id="ktRig">
      <div class="kt24-cl-rig">
        {lead_html}
{cards_html}
      </div>
    </div>
    """

    js = f"""
    const CARD_COUNT = {len(cards)};
    const LEAD_AT = {lead_at_s:.4f};
    const CARD_W = {card_w};
    const EXIT_DUR = {exit_dur_s:.4f};

    window.__setFrame = function(frameIdx, totalFrames, fps) {{
      const safeFps = Math.max(1, Number(fps) || 60);
      const clipDurSec = totalFrames <= 1 ? 3.4 : totalFrames / safeFps;
      const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, 2.65);

      const rig = document.getElementById("ktRig");
      if (rig) {{
        rig.style.opacity = "1";
        rig.style.transform = "";
        rig.style.filter = "none";
      }}

      for (let i = 0; i < CARD_COUNT; i++) {{
        const card = document.getElementById("kt24Card" + i);
        const sheen = document.getElementById("kt24Sheen" + i);
        if (!card) continue;
        const at = Number(card.dataset.at || 0.14);
        const p = timeProgress(tSec, at, 0.26, player3Snap);
        const dy = 46.0 * (1.0 - p);
        const sc = 0.92 + 0.08 * p;
        card.style.opacity = String(Math.min(1.0, p * 1.45).toFixed(4));
        card.style.transform = `translate3d(0, ${{dy.toFixed(2)}}px, 0) scale(${{sc.toFixed(4)}})`;

        if (sheen) {{
          const sStart = at + 0.22;
          const sDur = 0.68;
          const uS = (tSec - sStart) / sDur;
          if (uS > 0.0 && uS < 1.0) {{
            const eS = velvetC2(uS);
            sheen.style.opacity = String(Math.sin(Math.PI * uS).toFixed(4));
            sheen.style.transform = `skewX(-22deg) translateX(${{(eS * CARD_W * 1.85).toFixed(1)}}px)`;
          }} else {{
            sheen.style.opacity = "0";
          }}
        }}
      }}

      const lead = document.getElementById("kt24Lead");
      if (lead) {{
        const pL = timeProgress(tSec, LEAD_AT, 0.24, player3Snap);
        lead.style.opacity = String(Math.min(1.0, pL * 1.45).toFixed(4));
        lead.style.transform = `translate3d(0, ${{(22.0 * (1.0 - pL)).toFixed(2)}}px, 0) scale(${{(0.90 + 0.10 * pL).toFixed(4)}})`;
      }}

      if (rig && totalFrames > 1) {{
        applyCleanExit(rig, tSec, clipDurSec, EXIT_DUR);
      }}
    }};
    window.__setFrame(1, 1, 60);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme="dark")


# 25. `kt25_25d_spatial_backdrop_elements` (`SIL_25D_SPATIAL_BACKDROP`, default 1080x1920, Z1 behind_subject)
def _build_kt25_25d_spatial_backdrop_elements(props: dict[str, Any], width: int, height: int) -> str:
    sx = width / 1080.0
    sy = height / 1920.0
    mode = nfc(props.get("mode") or "floating_bills").strip().lower()
    if mode not in ("floating_bills", "isometric_houses", "shoulder_scales", "spinning_clocks"):
        mode = "floating_bills"
    exit_dur_s = float(props.get("exit_dur_s", 0.14))

    if mode == "floating_bills":
        # 14 deterministic seeded gold-olive vector USD bills distributed strictly on flanks/corners avoiding face core
        bill_specs = [
            # (x, y, scale, rotZ, near, phase, vx, vy)
            (135, 310, 1.14, -22, True,  0.1,  18, -32),
            (265, 520, 0.72,  16, False, 0.8, -12, -24),
            (115, 740, 1.22,  28, True,  1.5,  22, -38),
            (240, 995, 0.78, -34, False, 2.2, -16, -26),
            (130, 1240, 1.18, 19, True,  2.9,  20, -40),
            (255, 1455, 0.68, -15, False, 3.6, -10, -22),
            (165, 1620, 1.05, 31, True,  4.2,  16, -34),
            (945, 290, 1.16,  24, True,  0.5, -20, -34),
            (825, 505, 0.74, -18, False, 1.2,  14, -22),
            (960, 735, 1.24, -27, True,  1.9, -24, -40),
            (840, 980, 0.76,  33, False, 2.6,  16, -26),
            (945, 1225, 1.15, -21, True,  3.3, -18, -36),
            (820, 1445, 0.66, 17, False, 4.0,  12, -20),
            (915, 1615, 1.08, -29, True,  4.7, -18, -32),
        ]
        bill_svg = (
            '<svg viewBox="0 0 210 100" width="210" height="100" xmlns="http://www.w3.org/2000/svg">'
            '<defs><linearGradient id="billG" x1="0" y1="0" x2="1" y2="1">'
            '<stop offset="0%" stop-color="#D4C97A"/><stop offset="48%" stop-color="#8B9E55"/><stop offset="100%" stop-color="#4A5A2B"/>'
            '</linearGradient></defs>'
            '<rect x="3" y="3" width="204" height="94" rx="8" fill="url(#billG)" stroke="#F3E5A0" stroke-width="3"/>'
            '<rect x="11" y="11" width="188" height="78" rx="4" fill="none" stroke="#2D3919" stroke-width="2" stroke-dasharray="5 3"/>'
            '<ellipse cx="105" cy="50" rx="34" ry="26" fill="#3B4922" stroke="#E8DB8E" stroke-width="2.4"/>'
            '<text x="105" y="61" text-anchor="middle" font-family="Be Vietnam Pro, sans-serif" font-weight="900" font-size="36" fill="#F8EFAF">$</text>'
            '<text x="27" y="30" font-family="Be Vietnam Pro, sans-serif" font-weight="800" font-size="14" fill="#232D12">100</text>'
            '<text x="163" y="81" font-family="Be Vietnam Pro, sans-serif" font-weight="800" font-size="14" fill="#232D12">100</text>'
            '<circle cx="48" cy="64" r="10" fill="none" stroke="#E8DB8E" stroke-width="1.8"/>'
            '<circle cx="162" cy="36" r="10" fill="none" stroke="#E8DB8E" stroke-width="1.8"/>'
            '</svg>'
        )
        bills_html = "\n".join(
            f'      <div class="kt25-bill {"kt25-bill-near" if b[4] else "kt25-bill-far"}" id="kt25Bill{i}">{bill_svg}</div>'
            for i, b in enumerate(bill_specs)
        )
        js_specs = json.dumps([
            {
                "x": round(b[0] * sx, 2),
                "y": round(b[1] * sy, 2),
                "sc": b[2] * sx,
                "rz": b[3],
                "near": b[4],
                "ph": b[5],
                "vx": round(b[6] * sx, 2),
                "vy": round(b[7] * sy, 2),
            }
            for b in bill_specs
        ])
        css = f"""
        .kt25-stage {{
          position: relative;
          width: {width}px;
          height: {height}px;
          overflow: hidden;
          background: transparent;
          perspective: 960px;
          will-change: opacity;
        }}
        .kt25-bill {{
          position: absolute;
          left: 0;
          top: 0;
          transform-origin: center center;
          opacity: 0;
          will-change: transform, opacity;
        }}
        .kt25-bill-near {{
          filter: drop-shadow(0 14px 22px rgba(0, 0, 0, 0.52));
        }}
        .kt25-bill-far {{
          filter: blur(2.6px) brightness(0.84) drop-shadow(0 8px 14px rgba(0, 0, 0, 0.36));
        }}
        """
        body = f"""
        <div class="kt25-stage" id="ktRig">
{bills_html}
        </div>
        """
        js = f"""
        const BILLS = {js_specs};
        const EXIT_DUR = {exit_dur_s:.4f};
        window.__setFrame = function(frameIdx, totalFrames, fps) {{
          const safeFps = Math.max(1, Number(fps) || 60);
          const clipDurSec = totalFrames <= 1 ? 1.8 : totalFrames / safeFps;
          const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, 1.0);
          const rig = document.getElementById("ktRig");
          if (rig) {{ rig.style.opacity = "1"; rig.style.filter = "none"; }}
          for (let i = 0; i < BILLS.length; i++) {{
            const b = BILLS[i];
            const el = document.getElementById("kt25Bill" + i);
            if (!el) continue;
            const at = 0.03 * (i % 6);
            const p = timeProgress(tSec, at, 0.28, velvetC2);
            const x = b.x + b.vx * Math.sin(tSec * 1.45 + b.ph);
            const y = b.y + b.vy * tSec + 18.0 * Math.cos(tSec * 1.7 + b.ph);
            const rotZ = b.rz + 28.0 * Math.sin(tSec * 1.3 + b.ph);
            const rotX = 32.0 * Math.sin(tSec * 2.1 + b.ph);
            const rotY = 38.0 * Math.cos(tSec * 1.8 + b.ph);
            const sc = b.sc * (0.45 + 0.55 * p);
            const alpha = (b.near ? 0.96 : 0.78) * Math.min(1.0, p * 1.4);
            el.style.opacity = String(alpha.toFixed(4));
            el.style.transform =
              `translate3d(${{x.toFixed(1)}}px, ${{y.toFixed(1)}}px, 0) ` +
              `translate(-50%, -50%) rotateZ(${{rotZ.toFixed(1)}}deg) ` +
              `rotateX(${{rotX.toFixed(1)}}deg) rotateY(${{rotY.toFixed(1)}}deg) scale(${{sc.toFixed(4)}})`;
          }}
          if (rig && totalFrames > 1) {{ applyCleanExit(rig, tSec, clipDurSec, EXIT_DUR); }}
        }};
        window.__setFrame(1, 1, 60);
        """
        return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme="dark")

    if mode == "isometric_houses":
        scarcity_dim_at_s = float(props.get("scarcity_dim_at_s", 0.95))
        # 32 isometric teal & warm-gold houses (4 golden scarce units prominently placed on visible flanks!)
        # (x, y, scale, is_gold, is_scarce)
        house_specs = [
            # Row 0 (bottom)
            (110, 1610, 0.98, False, False), (255, 1645, 0.92, True,  False), (405, 1620, 0.90, False, False),
            (675, 1625, 0.90, False, False), (825, 1640, 0.94, True,  False), (970, 1605, 0.98, False, False),
            # Row 1
            (130, 1410, 0.96, True,  False), (275, 1440, 0.88, False, False), (420, 1420, 0.86, False, False),
            (660, 1425, 0.86, True,  False), (805, 1445, 0.90, False, False), (955, 1405, 0.96, False, False),
            # Row 2 (lower-mid flanks — 2 SCARCE GOLDEN UNITS)
            (145, 1210, 1.00, True,  True),  (290, 1245, 0.86, False, False), (790, 1245, 0.86, False, False),
            (935, 1205, 1.00, True,  True),
            # Row 3 (mid flanks)
            (115, 1015, 0.92, False, False), (255, 1045, 0.84, True,  False), (825, 1045, 0.84, False, False),
            (965, 1015, 0.92, True,  False),
            # Row 4 (upper-mid flanks — 2 SCARCE GOLDEN UNITS)
            (155, 815,  0.98, True,  True),  (295, 850,  0.84, False, False), (785, 850,  0.84, False, False),
            (925, 815,  0.98, True,  True),
            # Row 5 (shoulder level)
            (125, 625,  0.90, False, False), (275, 650,  0.82, True,  False), (805, 650,  0.82, False, False),
            (955, 625,  0.90, False, False),
            # Row 6 (top crown flanks)
            (175, 445,  0.86, True,  False), (345, 470,  0.80, False, False), (735, 470,  0.80, False, False),
            (905, 445,  0.86, True,  False),
        ]
        def _iso_house_svg(is_gold: bool) -> str:
            if is_gold:
                roof_l, roof_r, wall_l, wall_r, win = "#FEF08A", "#EAB308", "#CA8A04", "#854D0E", "#FEF9C3"
            else:
                roof_l, roof_r, wall_l, wall_r, win = "#2DD4BF", "#0D9488", "#0F766E", "#115E59", "#CCFBF1"
            return (
                '<svg viewBox="0 0 120 120" width="120" height="120" xmlns="http://www.w3.org/2000/svg">'
                f'<polygon points="60,12 106,38 60,64 14,38" fill="{roof_l}" stroke="#FFFFFF" stroke-opacity="0.55" stroke-width="1.6"/>'
                f'<polygon points="60,12 106,38 106,46 60,22" fill="{roof_r}"/>'
                f'<polygon points="18,40 60,64 60,106 18,82" fill="{wall_l}" stroke="#FFFFFF" stroke-opacity="0.35" stroke-width="1.4"/>'
                f'<polygon points="60,64 102,40 102,82 60,106" fill="{wall_r}" stroke="#FFFFFF" stroke-opacity="0.35" stroke-width="1.4"/>'
                f'<polygon points="28,56 42,64 42,78 28,70" fill="{win}" fill-opacity="0.92"/>'
                f'<polygon points="74,66 88,58 88,72 74,80" fill="{win}" fill-opacity="0.82"/>'
                f'<polygon points="46,72 54,77 54,96 46,91" fill="{win}" fill-opacity="0.72"/>'
                '</svg>'
            )

        houses_html = "\n".join(
            f'      <div class="kt25-house" id="kt25House{i}">{_iso_house_svg(h[3])}</div>'
            for i, h in enumerate(house_specs)
        )
        js_houses = json.dumps([
            {
                "x": round(h[0] * sx, 2),
                "y": round(h[1] * sy, 2),
                "sc": round(h[2] * sx, 3),
                "gold": h[3],
                "scarce": h[4],
                "at": round(0.03 + max(0.0, (1660.0 - h[1]) / 1250.0) * 0.44 + (i % 3) * 0.02, 4),
            }
            for i, h in enumerate(house_specs)
        ])
        css = f"""
        .kt25-stage {{
          position: relative;
          width: {width}px;
          height: {height}px;
          overflow: hidden;
          background: transparent;
          will-change: opacity;
        }}
        .kt25-house {{
          position: absolute;
          left: 0;
          top: 0;
          transform-origin: center bottom;
          opacity: 0;
          will-change: transform, opacity, filter;
        }}
        """
        body = f"""
        <div class="kt25-stage" id="ktRig">
{houses_html}
        </div>
        """
        js = f"""
        const HOUSES = {js_houses};
        const DIM_AT = {scarcity_dim_at_s:.4f};
        const EXIT_DUR = {exit_dur_s:.4f};
        window.__setFrame = function(frameIdx, totalFrames, fps) {{
          const safeFps = Math.max(1, Number(fps) || 60);
          const clipDurSec = totalFrames <= 1 ? 1.8 : totalFrames / safeFps;
          const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, 1.35);
          const rig = document.getElementById("ktRig");
          if (rig) {{ rig.style.opacity = "1"; rig.style.filter = "none"; }}

          const pDim = timeProgress(tSec, DIM_AT, 0.34, velvetC2);

          for (let i = 0; i < HOUSES.length; i++) {{
            const h = HOUSES[i];
            const el = document.getElementById("kt25House" + i);
            if (!el) continue;
            const pIn = timeProgress(tSec, h.at, 0.24, player3Snap);
            const dy = 48.0 * (1.0 - pIn);
            let sc = h.sc * (0.45 + 0.55 * pIn);
            let op = Math.min(1.0, pIn * 1.45) * 0.94;
            let filt = "drop-shadow(0 8px 16px rgba(0,0,0,0.45))";

            if (pDim > 0.001) {{
              if (h.scarce) {{
                const pulse = 1.0 + 0.05 * Math.sin((tSec - DIM_AT) * 7.5 + i);
                sc *= (1.0 + 0.20 * pDim) * pulse;
                op = Math.min(1.0, pIn * 1.5);
                const glow = (22.0 * pDim).toFixed(1);
                filt = `drop-shadow(0 0 ${{glow}}px rgba(254, 240, 138, 0.96)) drop-shadow(0 0 8px rgba(234, 179, 8, 0.92))`;
              }} else {{
                op *= (1.0 - 0.78 * pDim);
                const br = (1.0 - 0.52 * pDim).toFixed(3);
                const sat = (1.0 - 0.72 * pDim).toFixed(3);
                filt = `brightness(${{br}}) saturate(${{sat}})`;
              }}
            }}
            el.style.opacity = String(op.toFixed(4));
            el.style.filter = filt;
            el.style.transform = `translate3d(${{h.x.toFixed(1)}}px, ${{(h.y + dy).toFixed(1)}}px, 0) translate(-50%, -50%) scale(${{sc.toFixed(4)}})`;
          }}
          if (rig && totalFrames > 1) {{ applyCleanExit(rig, tSec, clipDurSec, EXIT_DUR); }}
        }};
        window.__setFrame(1, 1, 60);
        """
        return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme="dark")

    if mode == "shoulder_scales":
        card_w = int(round(326 * sx))
        card_h = int(round(216 * sy))
        left_x = int(round(210 * sx))
        right_x = int(round(870 * sx))
        cards_y = int(round(680 * sy))

        css = f"""
        .kt25-stage {{
          position: relative;
          width: {width}px;
          height: {height}px;
          overflow: hidden;
          background: transparent;
          perspective: 1100px;
          will-change: opacity;
        }}
        .kt25-sc-card {{
          position: absolute;
          top: {cards_y}px;
          width: {card_w}px;
          height: {card_h}px;
          border-radius: {int(round(28 * sx))}px;
          overflow: hidden;
          display: flex;
          align-items: center;
          justify-content: center;
          opacity: 0;
          will-change: transform, opacity;
        }}
        .kt25-sc-left {{
          left: {left_x}px;
          background: linear-gradient(145deg, rgba(30, 41, 59, 0.84) 0%, rgba(15, 23, 42, 0.88) 100%);
          border: 2.4px solid rgba(148, 163, 184, 0.78);
          box-shadow: 0 20px 44px rgba(0, 0, 0, 0.56), inset 0 1.5px 0 rgba(226, 232, 240, 0.36);
        }}
        .kt25-sc-right {{
          left: {right_x}px;
          background: linear-gradient(145deg, rgba(88, 18, 34, 0.86) 0%, rgba(42, 10, 18, 0.90) 100%);
          border: 2.4px solid rgba(248, 113, 113, 0.86);
          box-shadow: 0 20px 44px rgba(153, 27, 27, 0.42), inset 0 1.5px 0 rgba(254, 202, 202, 0.38);
        }}
        .kt25-sc-sheen {{
          position: absolute;
          top: -35%;
          left: -55%;
          width: 44%;
          height: 170%;
          background: linear-gradient(115deg, rgba(255,255,255,0) 0%, rgba(255,255,255,0.30) 50%, rgba(255,255,255,0) 100%);
          transform: skewX(-20deg);
          pointer-events: none;
          opacity: 0;
        }}
        """
        body = """
        <div class="kt25-stage" id="ktRig">
          <div class="kt25-sc-card kt25-sc-left" id="kt25ScL">
            <div class="kt25-sc-sheen" id="kt25SheenL"></div>
            <svg viewBox="0 0 260 170" width="246" height="160" fill="none" stroke="#E2E8F0" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round">
              <path d="M130 34v98M94 138h72M112 132h36" stroke="#CBD5E1"/>
              <circle cx="130" cy="34" r="7" fill="#94A3B8" stroke="#F8FAFC"/>
              <line x1="56" y1="48" x2="204" y2="48" stroke="#F8FAFC" stroke-width="4"/>
              <path d="M56 48L36 96h40L56 48z" stroke="#94A3B8" stroke-width="2.2"/>
              <path d="M30 96c0 14 52 14 52 0z" fill="rgba(148,163,184,0.28)" stroke="#E2E8F0"/>
              <path d="M204 48L184 96h40L204 48z" stroke="#94A3B8" stroke-width="2.2"/>
              <path d="M178 96c0 14 52 14 52 0z" fill="rgba(148,163,184,0.28)" stroke="#E2E8F0"/>
              <path d="M46 84l10-9 10 9v9H46z" fill="#38BDF8" stroke="#E0F2FE" stroke-width="1.8"/>
              <circle cx="204" cy="84" r="9" fill="#FACC15" stroke="#FEF9C3" stroke-width="1.8"/>
            </svg>
          </div>
          <div class="kt25-sc-card kt25-sc-right" id="kt25ScR">
            <div class="kt25-sc-sheen" id="kt25SheenR"></div>
            <svg viewBox="0 0 260 170" width="246" height="160" fill="none" stroke="#FECACA" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round">
              <path d="M130 34v98M94 138h72M112 132h36" stroke="#FCA5A5"/>
              <circle cx="130" cy="34" r="7" fill="#EF4444" stroke="#FEE2E2"/>
              <g id="kt25BeamR" transform="rotate(-10 130 48)">
                <line x1="56" y1="48" x2="204" y2="48" stroke="#FEE2E2" stroke-width="4"/>
              </g>
              <g id="kt25PanRL">
                <path d="M56 48L36 96h40L56 48z" stroke="#FCA5A5" stroke-width="2.2"/>
                <path d="M30 96c0 14 52 14 52 0z" fill="rgba(248,113,113,0.30)" stroke="#FECACA"/>
                <path d="M46 84l10-9 10 9v9H46z" fill="#F87171" stroke="#FEE2E2" stroke-width="1.8"/>
              </g>
              <g id="kt25PanRR">
                <path d="M204 48L184 96h40L204 48z" stroke="#FCA5A5" stroke-width="2.2"/>
                <path d="M178 96c0 14 52 14 52 0z" fill="rgba(248,113,113,0.30)" stroke="#FECACA"/>
                <circle cx="204" cy="84" r="9" fill="#FB923C" stroke="#FFEDD5" stroke-width="1.8"/>
              </g>
            </svg>
          </div>
        </div>
        """
        js = f"""
        const CARD_W = {card_w};
        const EXIT_DUR = {exit_dur_s:.4f};
        window.__setFrame = function(frameIdx, totalFrames, fps) {{
          const safeFps = Math.max(1, Number(fps) || 60);
          const clipDurSec = totalFrames <= 1 ? 1.8 : totalFrames / safeFps;
          const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, 1.05);
          const rig = document.getElementById("ktRig");
          if (rig) {{ rig.style.opacity = "1"; rig.style.filter = "none"; }}

          const pL = timeProgress(tSec, 0.04, 0.28, player3Snap);
          const pR = timeProgress(tSec, 0.20, 0.28, player3Snap);
          const bobL = 5.0 * Math.sin(tSec * 2.4);
          const bobR = 5.0 * Math.cos(tSec * 2.4);

          const cL = document.getElementById("kt25ScL");
          const cR = document.getElementById("kt25ScR");
          if (cL) {{
            cL.style.opacity = String(Math.min(1.0, pL * 1.4).toFixed(4));
            cL.style.transform = `translate(-50%, -50%) translate3d(${{(-24*(1-pL)).toFixed(1)}}px, ${{bobL.toFixed(1)}}px, 0) rotateY(12deg) scale(${{(0.84 + 0.16 * pL).toFixed(4)}})`;
          }}
          if (cR) {{
            cR.style.opacity = String(Math.min(1.0, pR * 1.4).toFixed(4));
            cR.style.transform = `translate(-50%, -50%) translate3d(${{(24*(1-pR)).toFixed(1)}}px, ${{bobR.toFixed(1)}}px, 0) rotateY(-12deg) scale(${{(0.84 + 0.16 * pR).toFixed(4)}})`;
          }}

          // Warning crimson scale tilts dynamically between -10deg and +4deg while pans stay plumb!
          const tiltDeg = -3.0 - 7.0 * Math.cos(tSec * 3.4);
          const tiltRad = tiltDeg * Math.PI / 180.0;
          const dxL = 74.0 * (1.0 - Math.cos(tiltRad));
          const dyL = -74.0 * Math.sin(tiltRad);
          const dxR = -74.0 * (1.0 - Math.cos(tiltRad));
          const dyR = 74.0 * Math.sin(tiltRad);
          const beamR = document.getElementById("kt25BeamR");
          const panRL = document.getElementById("kt25PanRL");
          const panRR = document.getElementById("kt25PanRR");
          if (beamR) beamR.setAttribute("transform", `rotate(${{tiltDeg.toFixed(2)}} 130 48)`);
          if (panRL) panRL.setAttribute("transform", `translate(${{dxL.toFixed(2)}} ${{dyL.toFixed(2)}})`);
          if (panRR) panRR.setAttribute("transform", `translate(${{dxR.toFixed(2)}} ${{dyR.toFixed(2)}})`);

          // Diagonal sheen sweeps across both frosted cards
          [ ["kt25SheenL", 0.34], ["kt25SheenR", 0.56] ].forEach(([sid, s0]) => {{
            const sh = document.getElementById(sid);
            if (!sh) return;
            const u = (tSec - s0) / 0.72;
            if (u > 0.0 && u < 1.0) {{
              sh.style.opacity = String(Math.sin(Math.PI * u).toFixed(4));
              sh.style.transform = `skewX(-20deg) translateX(${{(velvetC2(u) * CARD_W * 2.1).toFixed(1)}}px)`;
            }} else {{
              sh.style.opacity = "0";
            }}
          }});

          if (rig && totalFrames > 1) {{ applyCleanExit(rig, tSec, clipDurSec, EXIT_DUR); }}
        }};
        window.__setFrame(1, 1, 60);
        """
        return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme="dark")

    # mode == "spinning_clocks"
    clock_specs = [
        (215, 575, 122,  18, 220, 0.04),
        (875, 545, 108, 110,  40, 0.12),
        (185, 925, 138, 240, 145, 0.20),
        (895, 895, 118, 315, 285, 0.28),
    ]
    ticks_svg = "".join(
        f'<line x1="100" y1="16" x2="100" y2="{28 if h % 3 == 0 else 23}" stroke="rgba(255,255,255,{"0.90" if h % 3 == 0 else "0.52"})" stroke-width="{3.2 if h % 3 == 0 else 1.8}" transform="rotate({h * 30} 100 100)"/>'
        for h in range(12)
    )
    clocks_html = "\n".join(
        f'''      <div class="kt25-clock" id="kt25Clock{i}" style="width:{int(round(c[2]*2*sx))}px;height:{int(round(c[2]*2*sx))}px;">
        <svg viewBox="0 0 200 200" width="100%" height="100%">
          <circle cx="100" cy="100" r="92" fill="rgba(226,232,240,0.18)" stroke="rgba(255,255,255,0.76)" stroke-width="4"/>
          <circle cx="100" cy="100" r="82" fill="none" stroke="rgba(245,196,81,0.32)" stroke-width="1.5"/>
          {ticks_svg}
          <line id="kt25Hr{i}" x1="100" y1="100" x2="100" y2="54" stroke="#F8FAFC" stroke-width="6.5" stroke-linecap="round"/>
          <line id="kt25Min{i}" x1="100" y1="100" x2="100" y2="32" stroke="#FDE047" stroke-width="4.2" stroke-linecap="round"/>
          <circle cx="100" cy="100" r="6.5" fill="#FDE047" stroke="#0F172A" stroke-width="2"/>
        </svg>
      </div>'''
        for i, c in enumerate(clock_specs)
    )
    js_clocks = json.dumps([
        {"x": round(c[0] * sx, 2), "y": round(c[1] * sy, 2), "bMin": c[3], "bHr": c[4], "at": c[5]}
        for c in clock_specs
    ])
    css = f"""
    .kt25-stage {{
      position: relative;
      width: {width}px;
      height: {height}px;
      overflow: hidden;
      background: transparent;
      will-change: opacity;
    }}
    .kt25-clock {{
      position: absolute;
      left: 0;
      top: 0;
      border-radius: 50%;
      filter: drop-shadow(0 14px 26px rgba(0, 0, 0, 0.48));
      opacity: 0;
      will-change: transform, opacity;
    }}
    """
    body = f"""
    <div class="kt25-stage" id="ktRig">
{clocks_html}
    </div>
    """
    js = f"""
    const CLOCKS = {js_clocks};
    const EXIT_DUR = {exit_dur_s:.4f};
    window.__setFrame = function(frameIdx, totalFrames, fps) {{
      const safeFps = Math.max(1, Number(fps) || 60);
      const clipDurSec = totalFrames <= 1 ? 1.8 : totalFrames / safeFps;
      const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, 1.15);
      const rig = document.getElementById("ktRig");
      if (rig) {{ rig.style.opacity = "1"; rig.style.filter = "none"; }}

      for (let i = 0; i < CLOCKS.length; i++) {{
        const c = CLOCKS[i];
        const el = document.getElementById("kt25Clock" + i);
        if (!el) continue;
        const p = timeProgress(tSec, c.at, 0.26, player3Snap);
        const bob = 7.0 * Math.sin(tSec * 2.3 + i * 1.4);
        el.style.opacity = String((Math.min(1.0, p * 1.4) * 0.90).toFixed(4));
        el.style.transform = `translate3d(${{c.x.toFixed(1)}}px, ${{(c.y + bob).toFixed(1)}}px, 0) translate(-50%, -50%) scale(${{(0.68 + 0.32 * p).toFixed(4)}})`;

        // Smoothly accelerating clock hands: 380*t + 95*t^2
        const sweepDeg = 380.0 * tSec + 95.0 * tSec * tSec;
        const minDeg = c.bMin + sweepDeg;
        const hrDeg = c.bHr + sweepDeg / 12.0;
        const minEl = document.getElementById("kt25Min" + i);
        const hrEl = document.getElementById("kt25Hr" + i);
        if (minEl) minEl.setAttribute("transform", `rotate(${{minDeg.toFixed(2)}} 100 100)`);
        if (hrEl) hrEl.setAttribute("transform", `rotate(${{hrDeg.toFixed(2)}} 100 100)`);
      }}
      if (rig && totalFrames > 1) {{ applyCleanExit(rig, tSec, clipDurSec, EXIT_DUR); }}
    }};
    window.__setFrame(1, 1, 60);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme="dark")


# 26. `kt26_3d_barchart_pill_shift` (`SIL_3D_BARCHART_SHIFT`, default 1080x1920)
def _build_kt26_3d_barchart_pill_shift(props: dict[str, Any], width: int, height: int) -> str:
    sx = width / 1080.0
    sy = height / 1920.0
    left_label = nfc(props.get("left_label") or "HÔM NAY").strip()
    right_label = nfc(props.get("right_label") or "NĂM SAU").strip()
    pill_top = nfc(props.get("pill_top") or "Mong muốn").strip()
    pill_bottom = nfc(props.get("pill_bottom") or "Ngân sách").strip()
    left_h = int(round(float(props.get("left_height_px", 115.0)) * sy))
    right_h = int(round(float(props.get("right_height_px", 215.0)) * sy))
    phase2_at_s = float(props.get("phase2_at_s", 1.12))
    phase3_at_s = float(props.get("phase3_at_s", 2.28))
    exit_dur_s = float(props.get("exit_dur_s", 0.16))

    base_y = float(props.get("base_y", 1560.0)) * sy
    left_cx = float(props.get("left_cx", 335.0)) * sx
    right_cx = float(props.get("right_cx", 745.0)) * sx
    col_w = int(round(170 * sx))
    depth_dx = int(round(32 * sx))
    depth_dy = int(round(20 * sy))
    pill_px = _legible_px(26, sx)  # v10.0.0: pills / labels at the 64 px floor; the pills grow to hold them
    col_lbl_px = _legible_px(28, sx)
    pill_w = int(round(max(236 * sx, _est_label_w(max(pill_top, pill_bottom, key=len), pill_px, 40 * sx))))
    pill_w = min(pill_w, int(round(right_cx - left_cx - 10 * sx)))
    pill_h = int(round(max(54 * sy, pill_px * 1.5)))
    pill_step = pill_h + 10 * sy

    # Pill landing centers above left and right columns
    left_pill_bot_y = base_y - left_h - depth_dy - pill_h * 0.5 - 17 * sy
    left_pill_top_y = left_pill_bot_y - pill_step
    right_pill_bot_y = base_y - right_h - depth_dy - pill_h * 0.5 - 17 * sy
    right_pill_top_y = right_pill_bot_y - pill_step

    css = f"""
    .kt26-stage {{
      position: relative;
      width: {width}px;
      height: {height}px;
      overflow: hidden;
      background: transparent;
      will-change: opacity;
    }}

    .kt26-halo {{
      position: absolute;
      left: {right_cx:.1f}px;
      top: {(base_y - right_h * 0.55):.1f}px;
      width: {int(round(460 * sx))}px;
      height: {int(round(460 * sy))}px;
      transform: translate(-50%, -50%);
      border-radius: 50%;
      background: radial-gradient(circle, rgba(209, 29, 59, 0.62) 0%, rgba(185, 28, 46, 0.28) 44%, rgba(185, 28, 46, 0.0) 72%);
      opacity: 0;
      pointer-events: none;
      will-change: opacity, transform;
    }}

    .kt26-col-svg {{
      position: absolute;
      left: 0;
      top: 0;
      width: {width}px;
      height: {height}px;
      pointer-events: none;
    }}

    .kt26-col-lbl {{
      position: absolute;
      top: {(base_y + 22 * sy):.1f}px;
      transform: translateX(-50%);
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 800;
      font-size: {col_lbl_px}px;
      letter-spacing: 0.06em;
      color: #F8FAFC;
      padding-top: 0.22em;
      text-shadow: 0 4px 14px rgba(0, 0, 0, 0.86);
      white-space: nowrap;
      opacity: 0;
      will-change: opacity, color, transform;
    }}

    .kt26-pill {{
      position: absolute;
      left: 0;
      top: 0;
      width: {pill_w}px;
      height: {pill_h}px;
      border-radius: {int(round(15 * sx))}px;
      background: #FFFFFF;
      border: 2px solid rgba(226, 232, 240, 0.92);
      box-shadow: 0 12px 28px rgba(0, 0, 0, 0.48), inset 0 1px 0 rgba(255, 255, 255, 0.9);
      display: flex;
      align-items: center;
      justify-content: center;
      font-family: 'Be Vietnam Pro', sans-serif;
      font-weight: 800;
      font-size: {pill_px}px;
      color: #0F172A;
      padding-top: 0.22em;
      padding-bottom: 0.06em;
      opacity: 0;
      will-change: transform, opacity, background, color, border-color;
    }}

    .kt26-alert-x {{
      position: absolute;
      left: 0;
      top: 0;
      width: {int(round(56 * sx))}px;
      height: {int(round(56 * sx))}px;
      border-radius: 50%;
      background: linear-gradient(160deg, #FB7185 0%, #E11D48 52%, #9F1239 100%);
      border: 2.5px solid #FFE4E6;
      box-shadow: 0 0 28px rgba(239, 68, 68, 0.88), 0 8px 20px rgba(0, 0, 0, 0.55);
      display: flex;
      align-items: center;
      justify-content: center;
      opacity: 0;
      will-change: transform, opacity;
    }}
    """

    lx0 = left_cx - col_w * 0.5
    lx1 = left_cx + col_w * 0.5
    rx0 = right_cx - col_w * 0.5
    rx1 = right_cx + col_w * 0.5

    body = f"""
    <div class="kt26-stage" id="ktRig">
      <div class="kt26-halo" id="kt26Halo"></div>
      <svg class="kt26-col-svg" viewBox="0 0 {width} {height}">
        <defs>
          <linearGradient id="kt26SlateF" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#475569"/><stop offset="100%" stop-color="#1E293B"/>
          </linearGradient>
          <linearGradient id="kt26SlateS" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#334155"/><stop offset="100%" stop-color="#0F172A"/>
          </linearGradient>
          <linearGradient id="kt26CrimF" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#F43F5E"/><stop offset="52%" stop-color="#D11D3B"/><stop offset="100%" stop-color="#7F1D1D"/>
          </linearGradient>
          <linearGradient id="kt26CrimS" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#BE123C"/><stop offset="100%" stop-color="#4C0519"/>
          </linearGradient>
        </defs>
        <!-- Floor shadows -->
        <ellipse cx="{left_cx + 14:.1f}" cy="{base_y + 6:.1f}" rx="{col_w * 0.64:.1f}" ry="{20 * sy:.1f}" fill="rgba(0,0,0,0.44)" id="kt26ShL"/>
        <ellipse cx="{right_cx + 14:.1f}" cy="{base_y + 6:.1f}" rx="{col_w * 0.64:.1f}" ry="{20 * sy:.1f}" fill="rgba(0,0,0,0.48)" id="kt26ShR"/>
        <!-- Left 3D extruded column (HÔM NAY) -->
        <g id="kt26ColL">
          <polygon id="kt26LFront" fill="url(#kt26SlateF)" stroke="rgba(226,232,240,0.28)" stroke-width="1.5"/>
          <polygon id="kt26LSide" fill="url(#kt26SlateS)" stroke="rgba(148,163,184,0.22)" stroke-width="1.5"/>
          <polygon id="kt26LTop" fill="#64748B" stroke="rgba(241,245,249,0.45)" stroke-width="1.5"/>
        </g>
        <!-- Right 3D extruded column (NĂM SAU — slate base + crimson morph overlay) -->
        <g id="kt26ColR">
          <polygon id="kt26RFront" fill="url(#kt26SlateF)" stroke="rgba(226,232,240,0.28)" stroke-width="1.5"/>
          <polygon id="kt26RSide" fill="url(#kt26SlateS)" stroke="rgba(148,163,184,0.22)" stroke-width="1.5"/>
          <polygon id="kt26RTop" fill="#64748B" stroke="rgba(241,245,249,0.45)" stroke-width="1.5"/>
          <g id="kt26RCrimson" opacity="0">
            <polygon id="kt26RCFront" fill="url(#kt26CrimF)" stroke="rgba(254,205,211,0.52)" stroke-width="1.6"/>
            <polygon id="kt26RCSide" fill="url(#kt26CrimS)" stroke="rgba(251,113,133,0.38)" stroke-width="1.5"/>
            <polygon id="kt26RCTop" fill="#FB7185" stroke="rgba(255,228,230,0.68)" stroke-width="1.6"/>
          </g>
        </g>
      </svg>
      <div class="kt26-col-lbl" id="kt26LblL" style="left:{left_cx:.1f}px;">{esc(left_label)}</div>
      <div class="kt26-col-lbl" id="kt26LblR" style="left:{right_cx:.1f}px;">{esc(right_label)}</div>
      <div class="kt26-pill" id="kt26PillBot">{esc(pill_bottom)}</div>
      <div class="kt26-pill" id="kt26PillTop">{esc(pill_top)}</div>
      <div class="kt26-alert-x" id="kt26AlertX">
        <svg viewBox="0 0 32 32" width="28" height="28" fill="none" stroke="#FFFFFF" stroke-width="4.2" stroke-linecap="round">
          <line x1="8" y1="8" x2="24" y2="24"/><line x1="24" y1="8" x2="8" y2="24"/>
        </svg>
      </div>
    </div>
    """

    js = f"""
    const BASE_Y = {base_y:.2f};
    const LX0 = {lx0:.2f}, LX1 = {lx1:.2f}, RX0 = {rx0:.2f}, RX1 = {rx1:.2f};
    const LCX = {left_cx:.2f}, RCX = {right_cx:.2f};
    const LH = {left_h:.2f}, RH = {right_h:.2f};
    const DX = {depth_dx:.2f}, DY = {depth_dy:.2f};
    const LP_TOP_Y = {left_pill_top_y:.2f}, LP_BOT_Y = {left_pill_bot_y:.2f};
    const RP_TOP_Y = {right_pill_top_y:.2f}, RP_BOT_Y = {right_pill_bot_y:.2f};
    const P2_AT = {phase2_at_s:.4f};
    const P3_AT = {phase3_at_s:.4f};
    const EXIT_DUR = {exit_dur_s:.4f};

    function _setColPolys(fId, sId, tId, x0, x1, h) {{
      const yTop = BASE_Y - h;
      const f = document.getElementById(fId);
      const s = document.getElementById(sId);
      const t = document.getElementById(tId);
      if (f) f.setAttribute("points", `${{x0}},${{yTop}} ${{x1}},${{yTop}} ${{x1}},${{BASE_Y}} ${{x0}},${{BASE_Y}}`);
      if (s) s.setAttribute("points", `${{x1}},${{yTop}} ${{x1+DX}},${{yTop-DY}} ${{x1+DX}},${{BASE_Y-DY}} ${{x1}},${{BASE_Y}}`);
      if (t) t.setAttribute("points", `${{x0}},${{yTop}} ${{x0+DX}},${{yTop-DY}} ${{x1+DX}},${{yTop-DY}} ${{x1}},${{yTop}}`);
    }}

    function _lerp(a, b, u) {{ return a + (b - a) * u; }}
    function _mixRgb(c0, c1, u) {{
      const r = Math.round(_lerp(c0[0], c1[0], u));
      const g = Math.round(_lerp(c0[1], c1[1], u));
      const b = Math.round(_lerp(c0[2], c1[2], u));
      return `rgb(${{r}},${{g}},${{b}})`;
    }}

    window.__setFrame = function(frameIdx, totalFrames, fps) {{
      const safeFps = Math.max(1, Number(fps) || 60);
      const clipDurSec = totalFrames <= 1 ? 3.6 : totalFrames / safeFps;
      const tSec = resolveSceneTimeSec(frameIdx, totalFrames, safeFps, 2.85);

      const rig = document.getElementById("ktRig");
      if (rig) {{ rig.style.opacity = "1"; rig.style.filter = "none"; }}

      // Rise columns smoothly on Phase 1
      const pColL = timeProgress(tSec, 0.0, 0.34, player3Snap);
      const pColR = timeProgress(tSec, 0.10, 0.38, player3Snap);
      const curLH = Math.max(2.0, LH * pColL);
      const curRH = Math.max(2.0, RH * pColR);
      _setColPolys("kt26LFront", "kt26LSide", "kt26LTop", LX0, LX1, curLH);
      _setColPolys("kt26RFront", "kt26RSide", "kt26RTop", RX0, RX1, curRH);
      _setColPolys("kt26RCFront", "kt26RCSide", "kt26RCTop", RX0, RX1, curRH);

      const lblL = document.getElementById("kt26LblL");
      const lblR = document.getElementById("kt26LblR");
      if (lblL) lblL.style.opacity = String(Math.min(1.0, pColL * 1.4).toFixed(4));
      if (lblR) lblR.style.opacity = String(Math.min(1.0, pColR * 1.4).toFixed(4));

      // Phase 3 crimson morph on Right column & halo
      const pCrim = timeProgress(tSec, P3_AT - 0.12, 0.34, velvetC2);
      const crimG = document.getElementById("kt26RCrimson");
      const halo = document.getElementById("kt26Halo");
      if (crimG) crimG.setAttribute("opacity", pCrim.toFixed(4));
      if (halo) {{
        const pulse = 1.0 + 0.06 * Math.sin(Math.max(0, tSec - P3_AT) * 5.2);
        halo.style.opacity = String((pCrim * 0.96).toFixed(4));
        halo.style.transform = `translate(-50%, -50%) scale(${{pulse.toFixed(4)}})`;
      }}
      if (lblR) {{
        lblR.style.color = _mixRgb([248, 250, 252], [254, 205, 211], pCrim);
      }}

      // Two stacked pills gliding in 3 smooth C² parabolic phases
      const glideDur = Math.max(0.35, P3_AT - P2_AT);
      const pillConfigs = [
        {{ id: "kt26PillBot", y0: LP_BOT_Y, y1: RP_BOT_Y, enterAt: 0.22, stagger: 0.05 }},
        {{ id: "kt26PillTop", y0: LP_TOP_Y, y1: RP_TOP_Y, enterAt: 0.32, stagger: 0.00 }},
      ];
      const arcLift = {175.0 * sy:.2f};

      pillConfigs.forEach((cfg) => {{
        const el = document.getElementById(cfg.id);
        if (!el) return;
        const pIn = timeProgress(tSec, cfg.enterAt, 0.26, player3Snap);
        const uRaw = Math.max(0.0, Math.min(1.0, (tSec - (P2_AT + cfg.stagger)) / glideDur));
        const uArc = uRaw * uRaw * uRaw * (uRaw * (uRaw * 6.0 - 15.0) + 10.0);

        const px = _lerp(LCX + DX * 0.5, RCX + DX * 0.5, uArc);
        const yLin = _lerp(cfg.y0, cfg.y1, uArc);
        const parabola = 4.0 * uArc * (1.0 - uArc);
        const py = yLin - arcLift * parabola + 24.0 * (1.0 - pIn);
        const tilt = Math.sin(Math.PI * uArc) * (uArc < 0.5 ? -5.5 : 4.5);
        const sc = (0.86 + 0.14 * pIn) * (1.0 + 0.06 * parabola);

        el.style.opacity = String(Math.min(1.0, pIn * 1.45).toFixed(4));
        el.style.transform = `translate3d(${{px.toFixed(1)}}px, ${{py.toFixed(1)}}px, 0) translate(-50%, -50%) rotate(${{tilt.toFixed(2)}}deg) scale(${{sc.toFixed(4)}})`;
        el.style.background = _mixRgb([255, 255, 255], [185, 28, 46], pCrim);
        el.style.color = _mixRgb([15, 23, 42], [255, 255, 255], pCrim);
        el.style.borderColor = _mixRgb([226, 232, 240], [253, 164, 175], pCrim);
        el.style.boxShadow = pCrim > 0.25
          ? `0 12px 30px rgba(185, 28, 46, ${{(0.55 * pCrim).toFixed(2)}}), 0 0 18px rgba(244, 63, 94, ${{(0.42 * pCrim).toFixed(2)}})`
          : "0 12px 28px rgba(0, 0, 0, 0.48), inset 0 1px 0 rgba(255, 255, 255, 0.9)";
      }});

      // Glowing red X alert badge snaps atop stacked pills in Phase 3
      const alertX = document.getElementById("kt26AlertX");
      if (alertX) {{
        const pX = timeProgress(tSec, P3_AT + 0.06, 0.22, player3Snap);
        const ax = RCX + DX * 0.5;
        const ay = RP_TOP_Y - {74.0 * sy:.2f};
        const scX = 0.2 + 0.8 * pX;
        alertX.style.opacity = String(Math.min(1.0, pX * 1.5).toFixed(4));
        alertX.style.transform = `translate3d(${{ax.toFixed(1)}}px, ${{ay.toFixed(1)}}px, 0) translate(-50%, -50%) scale(${{scX.toFixed(4)}})`;
      }}

      if (rig && totalFrames > 1) {{
        applyCleanExit(rig, tSec, clipDurSec, EXIT_DUR);
      }}
    }};
    window.__setFrame(1, 1, 60);
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=js, theme="dark")


# ---------------------------------------------------------------------------
# v8.3.0 Luxury Metallic & 3D Glossy Typography (`kt27`) + Volumetric 3D Icons (`kt28`)
# ---------------------------------------------------------------------------

_KT27_DEFAULT_HERO_BY_SHADER: dict[str, tuple[str, str, str]] = {
    "horizon_gold_chrome": ("Thích", "", ""),
    "frosted_ice_chrome": ("Rồi Nghĩ", "", ""),
    "crimson_velvet_sweep": ("MUA NHÀ", "", ""),
    "candy_red_3d_bevel": ("Chờ", "", ""),
    "champagne_titanium_gold": ("THIẾU", "Nhất", ""),
    "liquid_mercury_silver": ("Sẵn sàng hơn", "", ""),
    "architectural_teal_ivory": ("NHÀ", "Rất nhiều", ""),
    "ruby_silver_script_lockup": ("Khác nhau", "", "Hoàn toàn"),
}

_KT28_WRAPPER_ONLY_KEYS = frozenset(
    {
        "asset_id",
        "icon_id",
        "asset",
        "asset_params",
        "params",
        "width",
        "height",
        "z_plane",
        "placement_rail",
        "layout_silhouette",
        "entrance_style",
        "blend_mode",
        "theme",
        "syllable_triggers",
        "jewel_accent",
        "accent",
        "kicker",
        "badge_text",
        "pill_text",
        "duration_sec",
        "duration",
        "fps",
        "total_frames",
        "frames",
    }
)


def _import_luxury_typo_shaders():
    if str(SCRIPTS_DIR) not in sys.path:
        sys.path.insert(0, str(SCRIPTS_DIR))
    import luxury_typo_3d_shaders as _lts

    return _lts


def _import_3d_assets_library():
    if str(SCRIPTS_DIR) not in sys.path:
        sys.path.insert(0, str(SCRIPTS_DIR))
    import assets_3d_icon_library as _a3d

    return _a3d


def _extract_kt28_asset_and_params(props: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    asset_id = nfc(
        props.get("asset_id")
        or props.get("icon_id")
        or props.get("asset")
        or "extruded_3d_pillar_chart"
    ).strip()
    nested = props.get("asset_params") or props.get("params") or {}
    merged: dict[str, Any] = dict(nested) if isinstance(nested, dict) else {}
    for k, v in props.items():
        if k not in _KT28_WRAPPER_ONLY_KEYS and k not in merged:
            merged[k] = v
    return asset_id, merged


def _resolve_template_dimensions(
    tpl: str,
    props: dict[str, Any],
    width: int | None = None,
    height: int | None = None,
) -> tuple[int, int]:
    defaults = TEMPLATE_DEFAULTS[tpl]
    explicit_w = width if width is not None else props.get("width")
    explicit_h = height if height is not None else props.get("height")
    if tpl == "kt28_3d_icon_showcase_callout" and (explicit_w is None or explicit_h is None):
        a3d = _import_3d_assets_library()
        asset_id, asset_params = _extract_kt28_asset_and_params(props)
        if asset_id in a3d.ASSET_META:
            return a3d._resolve_dimensions(
                asset_id,
                int(explicit_w) if explicit_w is not None else None,
                int(explicit_h) if explicit_h is not None else None,
                asset_params,
            )
    return (
        int(explicit_w or defaults["width"]),
        int(explicit_h or default_plate_height(tpl, props)),
    )


def _build_kt27_luxury_metallic_3d_hero(props: dict[str, Any], width: int, height: int) -> str:
    lts = _import_luxury_typo_shaders()
    shader_id = nfc(props.get("shader_id") or props.get("shader") or "horizon_gold_chrome").strip().lower()
    if shader_id not in lts.SHADER_META:
        raise ValueError(
            f"Unknown kt27 shader_id '{shader_id}'. Available: {', '.join(lts.LUXURY_TYPO_SHADERS)}"
        )

    def_hero, def_sub, def_script = _KT27_DEFAULT_HERO_BY_SHADER.get(shader_id, ("Thích", "", ""))
    hero_text = nfc(props.get("hero_text") or props.get("main_text") or def_hero).strip()
    sub_text = nfc(props.get("sub_text") if props.get("sub_text") is not None else (props.get("lead_text") or def_sub)).strip()
    script_text = nfc(props.get("script_text") if props.get("script_text") is not None else (props.get("accent_text") or def_script)).strip()
    variant = nfc(props.get("variant") or "default").strip().lower()
    font_size_px = int(props.get("font_size_px") or props.get("font_size") or 164)
    duration_sec = float(
        props.get("duration_sec")
        or props.get("duration")
        or lts.SHADER_META[shader_id]["default_duration_sec"]
    )
    perched_data_uri = nfc(props.get("perched_data_uri") or "").strip()
    bg_preview = nfc(props.get("bg_preview") or "").strip()

    perched_svg = ""
    if "perched_svg" in props:
        raw_p = props.get("perched_svg")
        if raw_p is False or (isinstance(raw_p, str) and raw_p.strip().lower() in ("", "none", "off", "false")):
            perched_svg = ""
        elif raw_p is True or (
            isinstance(raw_p, str)
            and raw_p.strip().lower() in ("default", "glossy_red_hourglass_3d", "hourglass", "wait_icon")
        ):
            perched_svg = lts.DEFAULT_PERCHED_WAIT_ICON_SVG
        else:
            perched_svg = str(raw_p)
    elif shader_id == "candy_red_3d_bevel" and not perched_data_uri:
        if props.get("with_perched_icon", True):
            perched_svg = lts.DEFAULT_PERCHED_WAIT_ICON_SVG

    return lts.build_luxury_typo_html(
        shader_id,
        hero_text,
        sub_text=sub_text,
        script_text=script_text,
        variant=variant,
        font_size_px=font_size_px,
        width=width,
        height=height,
        duration_sec=duration_sec,
        perched_svg=perched_svg,
        perched_data_uri=perched_data_uri,
        bg_preview=bg_preview,
    )


def _build_kt28_3d_icon_showcase_callout(props: dict[str, Any], width: int, height: int) -> str:
    a3d = _import_3d_assets_library()
    asset_id, asset_params = _extract_kt28_asset_and_params(props)
    if asset_id not in a3d.ASSET_REGISTRY:
        avail = getattr(a3d, "ASSETS_3D_CATALOG_V95", a3d.ASSETS_3D_CATALOG)
        raise ValueError(
            f"Unknown kt28 asset_id '{asset_id}'. Available: {', '.join(avail)}"
        )
    return a3d.build_3d_asset_html(asset_id, width=width, height=height, **asset_params)


def _import_kinetic_motion_v95():
    if str(SCRIPTS_DIR) not in sys.path:
        sys.path.insert(0, str(SCRIPTS_DIR))
    import kinetic_motion_v95 as _km95

    return _km95


# v10.0.0 legibility floor for the kt29..kt34 pages (kinetic_motion_v95.py): every CSS / SVG / canvas font size under the 64 px
# floor is raised to it, the word tokens of kt30 settle from a 0.9 pop scale (72 px -> 64.8 px on the canvas), and the few boxes
# sized for the old small text grow with it. Word gaps the probe measured under 0.25 em at rest get extra word spacing.
_V95_FONT_PX_RE = re.compile(r"(font-size:\s*)(\d+(?:\.\d+)?)(px)|(font-size=\")(\d+(?:\.\d+)?)(\")|(ctx\.font\s*=\s*\"\d+\s+)(\d+(?:\.\d+)?)(px)")
_V95_LEGIBLE_PROPS: dict[str, dict[str, Any]] = {"kt30_chromatic_flash_word_stagger": {"font_size_px": 72}}
_V95_LEGIBLE_CSS: dict[str, str] = {
    "kt29_curved_crown_arc_and_split_halo": ".hero-word, .sub-rail { word-spacing: 0.1em; } #arcText { letter-spacing: 1px; }",
    "kt31_grapheme_caret_and_kerning_collapse": ".hud-top-bar { flex-wrap: wrap; row-gap: 6px; column-gap: 24px; letter-spacing: 0; }",
    "kt32_liquid_glass_pill_and_bento_matrix": (  # bento tiles settle from a 0.96 pop scale: 68 px; 2 columns hold the 64 px words
        ".lg-badge { width: 100px; height: 100px; flex: 0 0 100px; } .lg-sub { word-spacing: 0.1em; } "
        ".bento-grid { grid-template-columns: repeat(2, 1fr); } .bento-tile { height: 124px; font-size: 68px; }"),
    "kt33_framed_pip_chapter_and_bar_race": ".chapter-num { width: 92px; height: 92px; } .bar-header { flex-wrap: wrap; gap: 12px; }",
}

_V95_LEGIBLE_SUBS: dict[str, list[tuple[str, str]]] = {  # exact markup swaps (a no-op when kinetic_motion_v95 changes the markup)
    # the 64 px crown arc (~800 px of text) needs a longer path: the entrance slides startOffset 42% -> 50%, so half the text must
    # fit in 42% of the path or the first glyphs are dropped
    "kt29_curved_crown_arc_and_split_halo": [('d="M -360,118 A 390,260 0 0,1 360,118"', 'd="M -470,150 A 500,330 0 0,1 470,150"')],
}


def _v95_legible_html(template_id: str, html_doc: str) -> str:
    for old, new in _V95_LEGIBLE_SUBS.get(template_id, ()):
        html_doc = html_doc.replace(old, new, 1)
    def lift(m: re.Match) -> str:
        pre, num, post = (m.group(1), m.group(2), m.group(3)) if m.group(1) else (
            (m.group(4), m.group(5), m.group(6)) if m.group(4) else (m.group(7), m.group(8), m.group(9)))
        px = float(num)
        return f"{pre}{MIN_OVERLAY_FONT_PX if 0 < px < MIN_OVERLAY_FONT_PX else px:g}{post}"  # 0 = a deliberately hidden glyph

    html_doc = _V95_FONT_PX_RE.sub(lift, html_doc)
    extra = _V95_LEGIBLE_CSS.get(template_id)
    return html_doc.replace("</head>", f"<style data-pfd-legibility>{extra}</style>\n</head>", 1) if extra else html_doc


def _make_v95_kinetic_builder(template_id: str):
    def _builder(props: dict[str, Any], width: int, height: int) -> str:
        km95 = _import_kinetic_motion_v95()
        dur = float(props.get("duration_sec") or props.get("duration") or 3.0)
        fps = int(props.get("fps") or 60)
        return _v95_legible_html(template_id, km95.build_v95_template_html(
            template_id,
            {**_V95_LEGIBLE_PROPS.get(template_id, {}), **props},
            width=width,
            height=height,
            duration_sec=dur,
            fps=fps,
        ))

    return _builder


# ---------------------------------------------------------------------------
# v7.4: 3 @__dviet layout templates (`screen_strip`, `card_916`, `profile_card`)
# Role-named slots (`data-slot="..."`): see LAYOUT_TEMPLATE_SLOTS. Geometry is an ESTIMATE from the 17-video
# corpus (references/dviet_19/INDEX.md): strip 1080x~600 at y 660-1260, caption y ~67 %, card border ~8 px.
# ---------------------------------------------------------------------------

LAYOUT_TEMPLATES = ("screen_strip", "card_916", "profile_card")

LAYOUT_TEMPLATE_SLOTS: dict[str, list[str]] = {
    "screen_strip": ["aroll_plate", "title", "screen_content", "caption", "caption_keyword"],
    "card_916": ["stage", "card_media", "card_label"],
    "profile_card": ["avatar", "display_name", "handle", "stat_posts", "stat_followers", "stat_following", "bio"],
}

LAYOUT_FALLBACK_SANS = "Be Vietnam Pro"
LAYOUT_FALLBACK_SERIF = "Playfair Display"
_DVIET_TOKENS_PATH = THIS_FILE.parents[2] / "presets" / "dviet_style_tokens.json"
_FONT_WARNED: set[str] = set()


# ---------------------------------------------------------------------------
# v7.8.0: minimum legible overlay text + product-safe hero lock-up
# ---------------------------------------------------------------------------
MIN_OVERLAY_FONT_PX = 64      # [UOC] no overlay text below a 64 px font on the 1080x1920 canvas (the v3 whisper rendered at 31 px)
MIN_OVERLAY_CAP_PX = 46       # [UOC] cap height floor in px
MIN_GLYPH_FRAC = 0.033        # [UOC] glyph box >= 3.3 % of the 1920 frame height
WORD_GAP_MIN_EM = 0.25        # [UOC] = motion_gate.WORD_GAP_MIN_EM: adjacent-word gap floor on every visible entrance frame
WS_NAT_MARGIN_EM = 0.02       # [ĐO] PIL vs Chrome ink metrics differ by up to ~0.011 em (Playfair italic): the guard assumes a gap this much tighter
KT03_BLUR_PX = 12.0           # kt03 bloom blur before the gap cap (the v7.1 look)
KT03_WORD_W_EM = 0.72         # [UOC] per-character width over-estimate for the per-word scale cap (Be Vietnam Pro ExtraBold ~0.6)
FRAME_H_DEFAULT = 1920
HERO_GOLD = "#F5C451"
HERO_PLATE_W, HERO_PLATE_H = 1080, 640                 # legacy v3 hero plate
HERO_LEGACY_BASELINE_Y, HERO_LEGACY_NUM_H, HERO_LEGACY_W, HERO_LEGACY_GAP = 475, 285, 780, 40
DEFAULT_HERO_LINES: list[tuple[str, str, int]] = [("3", HERO_GOLD, HERO_LEGACY_BASELINE_Y), ("BƯỚC", HERO_GOLD, HERO_LEGACY_BASELINE_Y)]


class UndersizedTextError(ValueError):
    """v7.9.0 hard block: a non-decorative plate text renders below MIN_OVERLAY_FONT_PX on the canvas. `.audits` = the failed jobs."""

    def __init__(self, message: str, audits: Sequence[dict[str, Any]] = ()) -> None:
        super().__init__(message)
        self.audits = list(audits)


class TextPathOverflowError(ValueError):
    """v7.9.0 repair hard block: an SVG <textPath> text is longer than its path, so Chrome silently drops the glyphs whose midpoint
    falls off the path (the long kt11 arc lost its first / last words while every size audit passed). Raised after rendering for
    every job, decorative included (dropped words are never decorative). `.audits` = the failed jobs (`textpath_overflow` =
    the engine's `textPaths` records: chars, rendered, textLen, pathLen, start, end)."""

    def __init__(self, message: str, audits: Sequence[dict[str, Any]] = ()) -> None:
        super().__init__(message)
        self.audits = list(audits)


def enforce_min_text_px(font_px: int | float, *, forced: bool = False, label: str = "text") -> int:
    """Raise `font_px` to MIN_OVERLAY_FONT_PX. `forced=True` (the caller named the size explicitly) raises ValueError below the floor
    (v7.9.0; it only warned before): an explicit illegible size is an error, not something to keep silently."""
    px = int(round(font_px))
    if px >= MIN_OVERLAY_FONT_PX:
        return px
    if forced:
        raise ValueError(f"{label}: font {px}px is below the {MIN_OVERLAY_FONT_PX}px legibility floor")
    return MIN_OVERLAY_FONT_PX


def gap_safe_blur_px(font_px: float, gap_px: float, blur_px: float, *, scale: float = 1.0, word_w_px: float = 0.0,
                     min_em: float = WORD_GAP_MIN_EM) -> float:
    """v7.9.0: `blur_px` capped so a per-word entrance keeps the adjacent-word gap >= `min_em` em (the motion_gate.word_gap_series
    model: a Gaussian sigma b eats 2 b of the gap, a per-word scale s eats (s - 1) x `word_w_px`, the em grows with s)."""
    room = gap_px - max(0.0, scale - 1.0) * word_w_px - min_em * font_px * scale
    return max(0.0, min(float(blur_px), math.floor(room / 2.0 * 100) / 100))


def gap_safe_word_scale(font_px: float, gap_px: float, scale: float, word_w_px: float, min_em: float = WORD_GAP_MIN_EM) -> float:
    """v7.9.0: a per-word resting scale `scale` capped so gap - (s - 1) x word_w >= `min_em` x font x s (never below 1.0)."""
    if scale <= 1.0:
        return float(scale)
    return max(1.0, min(float(scale), math.floor((gap_px + word_w_px) / (word_w_px + min_em * font_px) * 1e4) / 1e4))


def kt03_gap_safe_entrance(words: list[dict[str, Any]], word_px: float) -> list[dict[str, Any]]:
    """kt03 words with `scale` capped and a per-word `blur_px` (<= KT03_BLUR_PX) that keep the 0.25 em gap on every frame
    (v4 K3: a 12 px bloom over a tight gap read 'MÌNHVỪA'). Word width is over-estimated (KT03_WORD_W_EM per char) on purpose."""
    gap_px = KT03_WORD_GAP_EM * word_px
    out = []
    for m in words:
        w_px = KT03_WORD_W_EM * word_px * max(1, len(m["word"]))
        sc = gap_safe_word_scale(word_px, gap_px, float(m.get("scale", 1.0)), w_px)
        out.append({**m, "scale": sc, "blur_px": gap_safe_blur_px(word_px, gap_px, KT03_BLUR_PX, scale=sc, word_w_px=w_px)})
    return out


def _mg() -> Any:
    """motion_gate (same folder): the word-gap model shared by the plates, FilmCraft keys and the gate."""
    try:
        import motion_gate as mod
    except ImportError:  # pragma: no cover - imported from another working directory
        sys.path.insert(0, str(THIS_FILE.parent))
        import motion_gate as mod
    return mod


def css_face_file(family: str = "Be Vietnam Pro", weight: int = 800, italic: bool = False) -> Path | None:
    """The font file `build_font_face_css` registers for (family, weight, style): the metrics the plate is drawn with."""
    fam = nfc(family).strip().strip("'\"").lower()
    w = int(weight)
    if fam.startswith("playfair"):
        cands = ["PlayfairDisplay-Italic[wght].ttf", "PlayfairDisplay-BoldItalic.ttf"] if italic else ["PlayfairDisplay[wght].ttf", "PlayfairDisplay-Variable.ttf"]
    elif italic:
        cands = ["BeVietnamPro-ExtraBoldItalic.ttf" if w >= 800 else ("BeVietnamPro-BoldItalic.ttf" if w >= 600 else "BeVietnamPro-Italic.ttf"),
                 "BeVietnamPro-Italic.ttf"]
    elif w >= 800:
        cands = ["BeVietnamPro-ExtraBold.ttf"] if w == 800 else ["BeVietnamPro-Black.ttf", "BeVietnamPro-ExtraBold.ttf"]
    elif w >= 600:
        cands = ["BeVietnamPro-Bold.ttf"]
    elif w == 500:
        cands = ["BeVietnamPro-Medium.ttf"]  # v10.0.2: the 500 face is Be Vietnam Pro Medium (was Inter-Medium, an undeclared substitute)
    else:
        cands = ["BeVietnamPro-Light.ttf", "BeVietnamPro-Regular.ttf"]
    for name in cands:
        f = _tnedit_font(name)
        if f.is_file():
            return f
    return None


def ws_nat0_attr(text: str, *, family: str = "Be Vietnam Pro", weight: int = 800, italic: bool = False,
                 space_em: float | None = None, letter_spacing_em: float = 0.0) -> str:
    """v7.9.0: ` data-ws-nat0="<em>"` for a line with a blur / slide entrance: its narrowest resting ink gap at letter-spacing 0
    (`motion_gate.natural_word_gap_em`, floored to 1e-3 em); the page guard `applyWordGapGuard` widens the word spacing from it.
    Empty for a one-word line (nothing to collide)."""
    face = css_face_file(family, weight, italic)
    if face is None:
        return ' data-ws-nat0="%.3f"' % (_mg().SPACE_EM - 0.03)  # [UOC] unknown face: assume tight bearings
    nat = _mg().natural_word_gap_em(text, face, letter_spacing_em, space_em=space_em)
    return "" if nat is None else ' data-ws-nat0="%.3f"' % (math.floor((nat - WS_NAT_MARGIN_EM) * 1000) / 1000)


def ws_fit_px(text: str, font_px: int, states: Sequence[tuple[float, float, float]], max_w: float, *, family: str = "Be Vietnam Pro",
              weight: int = 800, italic: bool = False, min_px: int = MIN_OVERLAY_FONT_PX) -> int:
    """v7.9.0: largest font px <= `font_px` whose widest entrance frame still fits `max_w` px on one line. `states` = the visible
    entrance frames as (blur px, scale, letter-spacing em); each is widened by `motion_gate.entrance_word_spacing_em` in every gap."""
    if len(nfc(text).split()) < 2:
        return int(font_px)
    return ws_fit_lines(text, font_px, states, max_w, family=family, weight=weight, italic=italic, min_px=min_px,
                        one_line_min_px=min_px, max_lines=1)[0]


def ws_fit_lines(text: str, font_px: int, states: Sequence[tuple[float, float, float]], max_w: float, *,
                 family: str = "Be Vietnam Pro", weight: int = 800, italic: bool = False, swash: bool = False, guarded: bool = True,
                 min_px: int = MIN_OVERLAY_FONT_PX, one_line_min_px: int | None = None, max_lines: int = 4,
                 measure: Any = None) -> tuple[int, list[str]]:
    """v7.9.0 repair: font px and FIXED line breaks for a kt line so its widest entrance frame fits `max_w` px on every line. One
    line first, shrinking down to `one_line_min_px` (None = no shrink for one line); else 2..`max_lines` balanced lines at `font_px`;
    the size drops (to `min_px`) only when even `max_lines` lines do not fit. The caller renders the lines with `<br>` + nowrap, so the
    word-spacing guard can widen a line without it reflowing mid-entrance. `swash` = the first line starts with the 1.48 em swash
    initial (`render_swash_hybrid_html_py`); `guarded=False` = the line has no entrance word-spacing guard (no widening).
    `measure(line, px, first_line) -> px` replaces the built-in widest-frame width (a template with its own spacing model, kt07)."""
    words = nfc(text).split()
    face = css_face_file(family, weight, italic)
    if measure is None and (face is None or not states) or not words:
        return int(font_px), [" ".join(words)]
    from PIL import ImageFont
    mg = _mg()
    nat0 = (mg.natural_word_gap_em(text, face, 0.0) or mg.SPACE_EM) if measure is None else 0.0
    fonts: dict[int, Any] = {}

    def ft(px: int) -> Any:
        if px not in fonts:
            fonts[px] = ImageFont.truetype(str(face), px)
        return fonts[px]

    def widest(line: str, px: int, first: bool) -> float:
        if measure is not None:
            return float(measure(line, px, first))
        if swash and first and line[:1].isascii() and line[:1].isalpha():
            base = ft(round(px * 1.48)).getlength(line[0]) + 0.018 * px + ft(px).getlength(line[1:])
        else:
            base = ft(px).getlength(line)
        n_gaps = line.count(" ")
        return max((base + len(line) * ls * px + (n_gaps * mg.entrance_word_spacing_em(b, sc, px, nat0 + 2 * ls) * px if guarded else 0)) * sc
                   for b, sc, ls in states)

    def split(k: int, px: int) -> tuple[float, list[str]]:  # contiguous k-line split minimising the widest line
        n = len(words)
        best: dict[tuple[int, int], tuple[float, list[str]]] = {}

        def go(i: int, left: int) -> tuple[float, list[str]]:
            if (i, left) in best:
                return best[(i, left)]
            if left == 1:
                ln = " ".join(words[i:])
                r = (widest(ln, px, i == 0), [ln])
            else:
                r = (math.inf, [])
                for j in range(i + 1, n - left + 2):
                    ln = " ".join(words[i:j])
                    rest_w, rest = go(j, left - 1)
                    cand = (max(widest(ln, px, i == 0), rest_w), [ln] + rest)
                    if cand[0] < r[0]:
                        r = cand
            best[(i, left)] = r
            return r
        return go(0, k)

    px = int(font_px)
    floor1 = max(int(min_px), int(font_px if one_line_min_px is None else one_line_min_px))
    while True:
        w1, lines = split(1, px)
        if w1 <= max_w or px <= floor1:
            break
        px -= 1
    if w1 <= max_w:
        return px, lines
    k_max = max(1, min(int(max_lines), len(words)))
    for k in range(2, k_max + 1):
        wk, lines = split(k, int(font_px))
        if wk <= max_w:
            return int(font_px), lines
    px = int(font_px)
    wk, lines = split(k_max, px)
    while wk > max_w and px > min_px:
        px -= 1
        wk, lines = split(k_max, px)
    return px, lines


def kt_lines_html(lines: Sequence[str], *, swash: bool = False) -> str:
    """The fixed lines of `ws_fit_lines` as HTML (escaped, `<br>`-joined; `swash` = swash-hybrid initial on the first line)."""
    if swash:
        return render_swash_hybrid_html_py("\n".join(lines)).replace("\n", "<br>")
    return "<br>".join(esc(ln) for ln in lines)


KT_PLATE_MARGIN_PX = 40  # [UOC] a widened entrance frame keeps its ink this far inside the plate edges


def kt_line_max_w(width: int, font_px: float) -> float:
    """Room for one nowrap kt line on its widest entrance frame: the plate width minus KT_PLATE_MARGIN_PX each side (a centred nowrap
    line overflows the rig symmetrically) minus the 0.25 em diacritic-safe padding each side."""
    return width - 2 * KT_PLATE_MARGIN_PX - 2 * KT_DIACRITIC_PAD_X_EM * font_px


def plate_text_px(nominal_px: float, plate_scale: float = 1.0) -> int:
    """v7.9.0: CSS px for a plate text so it lands >= MIN_OVERLAY_FONT_PX on the 1080x1920 canvas after the plate is scaled by
    `plate_scale` (effective px = CSS px x plate scale). Never smaller than `nominal_px`."""
    return max(int(round(nominal_px)), int(math.ceil(MIN_OVERLAY_FONT_PX / max(float(plate_scale), 1e-3) - 1e-9)))


def audit_plate_text_px(html_text: str, plate_scale: float = 1.0, floor: float = MIN_OVERLAY_FONT_PX) -> list[tuple[str, float]]:
    """v7.9.0: every CSS rule `selector { font-size: Npx }` whose canvas size N x `plate_scale` is under `floor` px ->
    [(selector, effective px)]. Empty list = every styled text clears the legibility floor (v4 K1 polaroid labels: 10-27 px)."""
    out = []
    for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", html_text):
        for px in re.findall(r"font-size:\s*(\d+(?:\.\d+)?)px", m.group(2)):
            eff = float(px) * float(plate_scale)
            if eff < floor - 1e-6:
                out.append((m.group(1).strip().splitlines()[-1].strip(), round(eff, 1)))
    return out


def _hex_to_rgb(c: Any) -> tuple[int, int, int]:
    if isinstance(c, str):
        h = c.lstrip("#")
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return int(c[0]), int(c[1]), int(c[2])


def _hero_font(font_path: Path | None) -> Path:
    cand = [font_path] if font_path else []
    cand += [_font_file(FONT_ROOT_BASE, "BeVietnamPro-ExtraBold.ttf"), _font_file(Path("/usr/share/fonts/truetype/dejavu"), "DejaVuSans-Bold.ttf")]
    for c in cand:
        if c and Path(c).is_file():
            return Path(c)
    raise FileNotFoundError("no hero font found (BeVietnamPro-ExtraBold.ttf)")


def _hero_masks(lines: Sequence[tuple[str, Any, int]], size: tuple[int, int], target_w: float, font_path: Path, dy: int,
                gap: int, num_h: float) -> list[Any]:
    """One PIL mask per line / row -> [(mask uint8 HxW, rgb, ink bbox, (text, baseline))]. Lines sharing a baseline form one row (a leading
    digit string is sized by `num_h`, the rest fill `target_w`); every other row is width-fitted to `target_w`."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont

    pw, ph = size
    rows: dict[int, list[tuple[str, Any]]] = {}
    for text, col, base in lines:
        rows.setdefault(int(base), []).append((nfc(text), col))
    out = []
    for base, items in rows.items():
        def fitted(txt: str, w: float) -> Any:
            f = ImageFont.truetype(str(font_path), 200)
            return ImageFont.truetype(str(font_path), max(8, int(round(200 * w / max(f.getlength(txt), 1.0)))))
        fonts: list[Any] = []
        remaining = target_w - gap * (len(items) - 1)
        for i, (txt, _) in enumerate(items):
            if len(items) > 1 and i == 0 and txt.isdigit():
                f0 = ImageFont.truetype(str(font_path), 200)
                bb = f0.getbbox(txt, anchor="ls")
                f = ImageFont.truetype(str(font_path), int(round(200 * num_h / max(1, bb[3] - bb[1]))))
                remaining -= f.getlength(txt)
                fonts.append(f)
            else:
                fonts.append(None)
        flex = [i for i, f in enumerate(fonts) if f is None]
        for i in flex:
            fonts[i] = fitted(items[i][0], remaining / len(flex))
        widths = [f.getlength(t) for f, (t, _) in zip(fonts, items)]
        x = (pw - (sum(widths) + gap * (len(items) - 1))) / 2.0
        for (txt, col), f, w in zip(items, fonts, widths):
            im = Image.new("L", (pw, ph), 0)
            ImageDraw.Draw(im).text((x, base + dy), txt, font=f, fill=255, anchor="ls")
            m = np.asarray(im, np.uint8)
            ys, xs = np.where(m >= 128)
            if ys.size:
                out.append((m, _hex_to_rgb(col), (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())), (txt, base)))
            x += w + gap
    return out


def render_hero_lockup(
    lines: Sequence[tuple[str, Any, int]] | None = None,
    *,
    plate_size: tuple[int, int] = (HERO_PLATE_W, HERO_PLATE_H),
    target_w: float = HERO_LEGACY_W,
    text_band: tuple[int, int] | None = None,
    font_path: Path | None = None,
    gap: int = HERO_LEGACY_GAP,
    num_h: float = HERO_LEGACY_NUM_H,
    frame_h: int = FRAME_H_DEFAULT,
) -> dict[str, Any]:
    """Static hero tier lock-up as straight-alpha RGBA, from `lines=[(text, color, baseline_y), ...]`.
    `lines=None` -> `DEFAULT_HERO_LINES` ('3' + 'BƯỚC' on one baseline in a 1080x640 plate, 780 px wide): the pre-v7.8.0 output.
    Lines with the same baseline share a row (numeral + word); other rows are fitted to `target_w` (VIDEO / SẢN PHẨM: same width).
    `text_band=(y0, y1)` is the product-safe y range: when the ink would cross it the baselines are shifted (clamped) to fit; a block
    taller than the band raises ValueError. Returns {rgba, alpha, bbox (x0,y0,x1,y1 inclusive), lines (as drawn), hero_frac, dy}.
    The animation (pop / exit) is the caller's job; this only lays out the glyphs."""
    import numpy as np

    use = list(lines) if lines is not None else list(DEFAULT_HERO_LINES)
    if not use:
        raise ValueError("lines must not be empty")
    fp = _hero_font(font_path)
    size = (int(plate_size[0]), int(plate_size[1]))
    dy = 0
    masks = _hero_masks(use, size, target_w, fp, dy, gap, num_h)
    if not masks:
        raise ValueError("hero lines rendered no ink")

    def block(ms: list[Any]) -> tuple[int, int]:
        return min(m[2][1] for m in ms), max(m[2][3] for m in ms)

    if text_band is not None:
        top, bot = block(masks)
        b0, b1 = int(text_band[0]), int(text_band[1])
        if (bot - top + 1) > (b1 - b0 + 1):
            raise ValueError(f"hero block {bot - top + 1}px tall does not fit the product-safe band {b0}..{b1} ({b1 - b0 + 1}px)")
        if top < b0:
            dy = b0 - top
        elif bot > b1:
            dy = b1 - bot
        if dy:
            masks = _hero_masks(use, size, target_w, fp, dy, gap, num_h)
    pw, ph = size
    rgb = np.zeros((ph, pw, 3), np.float32)
    alpha = np.zeros((ph, pw), np.float32)
    for m, col, _bb, _lab in masks:
        a = m.astype(np.float32) / 255.0
        rgb = rgb * (1 - a)[:, :, None] + np.array(col, np.float32)[None, None, :] * a[:, :, None]
        alpha = np.clip(alpha + a * (1 - alpha), 0, 1)
    top, bot = block(masks)
    x0, x1 = min(m[2][0] for m in masks), max(m[2][2] for m in masks)
    rgba = np.dstack([np.clip(rgb + 0.5, 0, 255), alpha * 255.0 + 0.5]).clip(0, 255).astype(np.uint8)
    return {"rgba": rgba, "alpha": alpha, "bbox": (x0, top, x1, bot), "dy": dy,
            "lines": [(t, c, b + dy) for (t, c, b) in use] if dy else list(use),
            "hero_frac": (bot - top + 1) / float(frame_h)}



def _dviet_accent_hex(name: str = "yellow_bright", default: str = "#F1C711") -> str:
    """Accent colour from presets/dviet_style_tokens.json (single token file), constant fallback when absent."""
    try:
        return str(json.loads(_DVIET_TOKENS_PATH.read_text(encoding="utf-8"))["palette"]["accents"][name])
    except (OSError, ValueError, KeyError):
        return default


def _registered_font_families() -> set[str]:
    return {m.lower() for m in re.findall(r"font-family:\s*'([^']+)'", build_font_face_css())}


def resolve_layout_font(requested: str | None, default: str = LAYOUT_FALLBACK_SANS, *, serif: bool = False) -> str:
    """
    CSS `font-family` stack for a layout template. If the requested family is not registered by
    `build_font_face_css()` (presets/fonts_manifest.json), falls back to Be Vietnam Pro (sans) / Playfair Display (serif)
    and PRINTS a warning (once per family) to stderr. v10.0.2 R8b: an installed system font outside the manifest is no longer
    used (the plate engine would report it as an undeclared family).
    """
    fallback = LAYOUT_FALLBACK_SERIF if serif else LAYOUT_FALLBACK_SANS
    family = nfc(requested or default).strip() or default
    if family.lower() in _registered_font_families():
        base = family
    else:
        base = fallback
        if family not in _FONT_WARNED:
            _FONT_WARNED.add(family)
            print(f"[WARN] web_plate_builder: font '{family}' not available; falling back to '{fallback}'", file=sys.stderr)
    tail = "Georgia, serif" if serif else "'Inter', sans-serif"
    stack = [f"'{base}'"] + ([f"'{fallback}'"] if base != fallback else []) + [tail]
    return ", ".join(stack)


def _procedural_aroll_plate_data_url() -> str:
    """Stand-in A-roll: warm wall + head-and-shoulders silhouette (used when no `aroll_image` is given)."""
    svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 540 960">
      <defs>
        <linearGradient id="w" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#8d7b68"/><stop offset="100%" stop-color="#4a4036"/></linearGradient>
        <radialGradient id="k" cx="30%" cy="30%" r="70%"><stop offset="0%" stop-color="#f3d9b4" stop-opacity="0.55"/><stop offset="100%" stop-color="#000" stop-opacity="0"/></radialGradient>
      </defs>
      <rect width="540" height="960" fill="url(#w)"/><rect width="540" height="960" fill="url(#k)"/>
      <ellipse cx="270" cy="330" rx="86" ry="104" fill="#2b2420"/>
      <path d="M60 960 C70 700 170 560 270 560 C370 560 470 700 480 960 Z" fill="#1d1a18"/>
    </svg>"""
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")


_LAYOUT_JS_FINAL_STATE = r"""
    window.__setFrame = function(frameIdx, totalFrames, fps) {
      const norm = totalFrames <= 1 ? 1 : frameIdx / (totalFrames - 1);
      const p = segProgress(norm, 0.00, 0.5);
      const root = document.getElementById("layoutRoot");
      if (root) {
        root.style.opacity = String(p);
        root.style.transform = `translate3d(0, ${((1 - p) * 18).toFixed(2)}px, 0)`;
      }
    };
    window.__setFrame(1, 1, 30);
"""


def _build_screen_strip(props: dict[str, Any], width: int, height: int) -> str:
    """Tutorial layout: ~1080x600 screen strip centred on the A-roll plate zoomed 3x, blurred and darkened."""
    sans = resolve_layout_font(props.get("font_family"))
    accent = nfc(props.get("accent_hex") or _dviet_accent_hex())
    strip_h = int(props.get("strip_height") or 600)
    strip_cy = float(props.get("strip_center_y_pct", 50.0)) / 100.0 * height
    strip_top = int(round(strip_cy - strip_h / 2.0))
    caption_y = float(props.get("caption_y_pct", 67.0)) / 100.0 * height
    title_y = float(props.get("title_y_pct", 23.0)) / 100.0 * height
    plate = image_to_safe_data_url(props.get("aroll_image")) if props.get("aroll_image") else _procedural_aroll_plate_data_url()
    screen = image_to_safe_data_url(props.get("screen_image"), fallback_variant="after", fallback_label="screen")
    title = nfc(props.get("title", "bước một"))
    caption = nfc(props.get("caption", "tạo clip ghép bằng phím tắt"))
    keyword = nfc(props.get("caption_keyword", ""))
    zoom = float(props.get("plate_zoom", 3.0))
    blur_px = int(props.get("plate_blur_px", 48))
    dark = float(props.get("plate_brightness", 0.45))
    kw_html = f'<span class="ss-kw" data-slot="caption_keyword">{esc(keyword)}</span> ' if keyword else ""
    # v7.9.0: caption and keyword at the 70 px secondary size (were 44 / 27 px). The caption keeps its measured y (67 %) for its first
    # line but never starts above the strip bottom + 24 px, so a 2-3 line caption grows downwards instead of onto the screen content.
    sec = secondary_text_px(props)
    cap_top = max(caption_y - 0.5 * 1.2 * sec - 0.2 * sec, strip_top + strip_h + 24)
    title_html = f'<div class="ss-title" data-slot="title">{esc(title)}</div>' if title else ""
    css = """
    .stage-root { background: #0b0b0c; }
    #layoutRoot { position: absolute; inset: 0; will-change: transform, opacity; }
    .ss-plate { position: absolute; inset: 0; overflow: hidden; }
    .ss-plate-img { position: absolute; inset: 0; background-size: cover; background-position: 50% 30%;
      transform: scale(__ZOOM__); filter: blur(__BLUR__px) brightness(__DARK__) saturate(0.85); }
    .ss-strip { position: absolute; left: 0; width: __W__px; top: __STRIP_TOP__px; height: __STRIP_H__px; overflow: hidden;
      background: #101114; box-shadow: 0 18px 60px rgba(0,0,0,0.55); }
    .ss-strip img { width: 100%; height: 100%; object-fit: cover; display: block; }
    .ss-title { position: absolute; left: 0; width: __W__px; top: __TITLE_Y__px; transform: translateY(-50%); text-align: center;
      font-family: __SANS__; font-weight: 800; font-size: 112px; letter-spacing: -0.05em; line-height: 1.08; color: #FFFFFF;
      padding: 0.30em 0.25em 0.10em; text-shadow: 0 0 18px rgba(255,255,255,0.35); }
    .ss-caption { position: absolute; left: 60px; width: __CAPW__px; top: __CAP_TOP__px; text-align: center;
      font-family: __SANS__; font-weight: 600; font-size: __SEC__px; letter-spacing: -0.02em; line-height: 1.2; color: #FFFFFF;
      padding: 0.2em 0; text-shadow: 0 2px 10px rgba(0,0,0,0.5); }
    .ss-kw { font-weight: 800; font-size: 1em; letter-spacing: 0.01em; text-transform: uppercase; color: __ACCENT__; }
    """
    css = (css.replace("__ZOOM__", f"{zoom:g}").replace("__BLUR__", str(blur_px)).replace("__DARK__", f"{dark:g}")
              .replace("__W__", str(width)).replace("__STRIP_TOP__", str(strip_top)).replace("__STRIP_H__", str(strip_h))
              .replace("__TITLE_Y__", f"{title_y:.0f}").replace("__CAP_TOP__", f"{cap_top:.0f}").replace("__CAPW__", str(width - 120))
              .replace("__SEC__", str(sec))
              .replace("__SANS__", sans).replace("__ACCENT__", accent))
    body = f"""
    <div id="layoutRoot">
      <div class="ss-plate" data-slot="aroll_plate"><div class="ss-plate-img" style="background-image:url('{plate}')"></div></div>
      {title_html}
      <div class="ss-strip" data-slot="screen_content"><img alt="" src="{screen}" /></div>
      <div class="ss-caption" data-slot="caption">{kw_html}{esc(caption)}</div>
    </div>
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=_LAYOUT_JS_FINAL_STATE)


def _build_card_916(props: dict[str, Any], width: int, height: int) -> str:
    """9:16 card with a solid white border on a spotlight-grey stage; yellow label overlapping the lower-left edge."""
    sans = resolve_layout_font(props.get("font_family"))
    accent = nfc(props.get("accent_hex") or _dviet_accent_hex("yellow_bright"))
    card_w = int(props.get("card_width") or 540)
    card_h = int(round(card_w * 16 / 9))
    border = int(props.get("border_px") or 8)
    radius = int(props.get("radius_px") or 30)
    cy = float(props.get("card_center_y_pct", 47.0)) / 100.0 * height
    label = nfc(props.get("label", "edited"))
    media = image_to_safe_data_url(props.get("card_image"), fallback_variant="raw1")
    transparent = nfc(props.get("stage", "spotlight_grey")).lower() == "transparent"
    stage_bg = "transparent" if transparent else "radial-gradient(ellipse 70% 55% at 50% 38%, #8e8e93 0%, #55555a 38%, #1d1d20 100%)"
    css = """
    #layoutRoot { position: absolute; inset: 0; will-change: transform, opacity; }
    .cd-stage { position: absolute; inset: 0; background: __STAGE__; }
    .cd-card { position: absolute; left: __CARD_X__px; top: __CARD_TOP__px; width: __CARD_W__px; height: __CARD_H__px;
      border: __BORDER__px solid #FFFFFF; border-radius: __RADIUS__px; background: #000; box-shadow: 0 24px 70px rgba(0,0,0,0.5); }
    .cd-media { position: absolute; inset: 0; border-radius: calc(__RADIUS__px - __BORDER__px); overflow: hidden; }
    .cd-media img { width: 100%; height: 100%; object-fit: cover; display: block; }
    .cd-label { position: absolute; left: 22px; bottom: -34px; font-family: __SANS__; font-weight: 800; font-size: __SEC__px;
      letter-spacing: -0.04em; line-height: 1.1; padding: 0.30em 0.25em 0.10em; color: __ACCENT__;
      text-shadow: 0 6px 18px rgba(0,0,0,0.55); }
    """
    css = (css.replace("__STAGE__", stage_bg).replace("__CARD_X__", str(int(round((width - card_w) / 2))))
              .replace("__CARD_TOP__", str(int(round(cy - card_h / 2)))).replace("__CARD_W__", str(card_w))
              .replace("__CARD_H__", str(card_h)).replace("__BORDER__", str(border)).replace("__RADIUS__", str(radius))
              .replace("__SANS__", sans).replace("__ACCENT__", accent).replace("__SEC__", str(secondary_text_px(props))))
    body = f"""
    <div id="layoutRoot">
      <div class="cd-stage" data-slot="stage"></div>
      <div class="cd-card">
        <div class="cd-media" data-slot="card_media"><img alt="" src="{media}" /></div>
        <div class="cd-label" data-slot="card_label">{esc(label)}</div>
      </div>
    </div>
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=_LAYOUT_JS_FINAL_STATE)


def _build_profile_card(props: dict[str, Any], width: int, height: int) -> str:
    """Fake profile card (avatar, handle, three counts, bio): ~70 % wide, centred at y ~43 %, semi-transparent dark grey."""
    sans = resolve_layout_font(props.get("font_family"))
    card_w = int(width * float(props.get("card_width_pct", 92.0)) / 100.0)  # v7.9.0: 92 % (was 70 %) for the 70 px text
    sec = secondary_text_px(props)
    cy = float(props.get("card_center_y_pct", 43.0)) / 100.0 * height
    name = nfc(props.get("display_name", "Minh Anh | Video Editor"))
    handle = nfc(props.get("handle", "@minhanh.edit"))
    bio = nfc(props.get("bio", "đang học dựng video mỗi ngày"))
    stats = props.get("stats") or [
        {"value": "0", "label": "bài viết"},
        {"value": "0", "label": "người theo dõi"},
        {"value": "1", "label": "đang theo dõi"},
    ]
    stats = [{"value": nfc(s.get("value", "0")), "label": nfc(s.get("label", ""))} for s in list(stats)[:3]]
    while len(stats) < 3:
        stats.append({"value": "0", "label": ""})
    slot_names = ("stat_posts", "stat_followers", "stat_following")
    stat_html = "".join(
        f'<div class="pc-stat" data-slot="{slot_names[i]}"><div class="pc-num">{esc(s["value"])}</div><div class="pc-lbl">{esc(s["label"])}</div></div>'
        for i, s in enumerate(stats)
    )
    if props.get("avatar_image"):
        avatar_inner = f'<img alt="" src="{image_to_safe_data_url(props["avatar_image"])}" />'
    else:
        initial = esc((nfc(props.get("avatar_text") or name).strip()[:1] or "?").upper())
        avatar_inner = f'<span class="pc-initial">{initial}</span>'
    css = """
    #layoutRoot { position: absolute; inset: 0; will-change: transform, opacity; }
    .pc-card { position: absolute; left: __CARD_X__px; top: __CARD_CY__px; transform: translateY(-50%); width: __CARD_W__px; padding: 36px 40px 38px;
      border-radius: 28px; background: rgba(34,34,38,0.62); backdrop-filter: blur(22px); -webkit-backdrop-filter: blur(22px);
      border: 1px solid rgba(255,255,255,0.14); color: #FFFFFF; font-family: __SANS__; }
    .pc-head { display: flex; align-items: center; gap: 26px; }
    .pc-avatar { width: 150px; height: 150px; border-radius: 50%; overflow: hidden; flex: 0 0 auto;
      background: linear-gradient(135deg, #f4c40c, #d79e00); display: flex; align-items: center; justify-content: center; }
    .pc-avatar img { width: 100%; height: 100%; object-fit: cover; }
    .pc-initial { font-size: __TTL__px; font-weight: 800; color: #111111; padding-top: 0.12em; }
    .pc-name { font-size: __SEC__px; font-weight: 800; letter-spacing: -0.02em; line-height: 1.12; padding-top: 0.1em; }
    .pc-handle { font-size: __SEC__px; font-weight: 500; color: rgba(255,255,255,0.68); line-height: 1.2; }
    .pc-stats { display: flex; flex-direction: column; gap: 2px; margin-top: 26px; padding-top: 18px; border-top: 1px solid rgba(255,255,255,0.14); }
    .pc-stat { display: flex; align-items: baseline; gap: 0.3em; }
    .pc-num { font-size: __SEC__px; font-weight: 800; line-height: 1.2; min-width: 1.2em; }
    .pc-lbl { font-size: __SEC__px; font-weight: 500; color: rgba(255,255,255,0.68); line-height: 1.2; }
    .pc-bio { margin-top: 18px; font-size: __SEC__px; font-weight: 500; line-height: 1.2; color: rgba(255,255,255,0.88); padding-top: 0.1em; }
    """
    css = (css.replace("__CARD_X__", str(int(round((width - card_w) / 2)))).replace("__CARD_CY__", str(int(round(cy))))
              .replace("__CARD_W__", str(card_w)).replace("__SANS__", sans).replace("__SEC__", str(sec))
              .replace("__TTL__", str(round(sec * 1.2))))
    body = f"""
    <div id="layoutRoot">
      <div class="pc-card">
        <div class="pc-head">
          <div class="pc-avatar" data-slot="avatar">{avatar_inner}</div>
          <div>
            <div class="pc-name" data-slot="display_name">{esc(name)}</div>
            <div class="pc-handle" data-slot="handle">{esc(handle)}</div>
          </div>
        </div>
        <div class="pc-stats">{stat_html}</div>
        <div class="pc-bio" data-slot="bio">{esc(bio)}</div>
      </div>
    </div>
    """
    return wrap_studio_document(width=width, height=height, extra_css=css, body_html=body, frame_js=_LAYOUT_JS_FINAL_STATE)


FEATHER_CLUSTER_SELFTEST_PROPS: dict[str, Any] = {
    # No kicker: ALL-CAPS kickers contradict the SKILL.md anti-pattern (0.0 % of @__dviet frames).
    "kicker": "",
    "main_text": "độ sâu điện ảnh",
    "accent_text": "Chạm Cảm Xúc Thật",
    "badge_text": "NFC: Ộ • Ệ • Ữ • Ắ • Ẳ",
    "jewel_accent": "gold",
}

LAYOUT_SELFTEST_PROPS: dict[str, dict[str, Any]] = {
    "screen_strip": {"title": "bước một", "caption": "tạo clip ghép bằng phím tắt", "caption_keyword": "MÁY PHÁT NHẠC 3"},
    "card_916": {"label": "edited"},
    "profile_card": {},
}


# v7.9.0: one sample per template / mode WITH the optional secondary texts (kicker, pill, sub lines) so the size and word-gap
# checks (tests/test_text_legibility_v79.py) and the acceptance renders see every text a template can draw.
TEXT_ACCEPTANCE_SAMPLES: list[dict[str, Any]] = [
    {"name": "feather_cluster", "template": "dviet_overlapping_feather_cluster", "props": dict(FEATHER_CLUSTER_SELFTEST_PROPS, kicker="mẹo dựng nhanh")},
    {"name": "bento_steps", "template": "frosted_glass_bento_steps", "props": {"demo": True, "jewel_accent": "emerald", "bottom_note": "Chuẩn hóa ánh sáng & độ nét tự nhiên"}},
    {"name": "clinical", "template": "clinical_before_after_1_to_28", "props": {"jewel_accent": "ice_cyan"}},
    {"name": "course_box", "template": "course_3d_matte_asset_box", "props": {"jewel_accent": "gold", "gobo_shadow": True}},
    {"name": "scorecard", "template": "tactile_review_glass_scorecard", "props": {"jewel_accent": "gold", "score": 9.4}},
    {"name": "prompt_browser", "template": "isometric_3d_prompt_browser", "props": {"jewel_accent": "emerald", "type_start_s": 0.08, "type_end_s": 1.6}},
    {"name": "polaroid", "template": "skewed_3d_polaroid_trio", "props": {"demo": True, "jewel_accent": "gold", "bottom_note": "Giữ trọn kết cấu ánh sáng thật"}},
    {"name": "polaroid_s076", "template": "skewed_3d_polaroid_trio", "plate_scale": 0.76,
     "props": {"captions": ["Ảnh thô 01", "Ảnh thô 02", "Ảnh thô 03"], "bottom_note": "chụp vội trên bàn làm việc", "plate_scale": 0.76}},
    {"name": "doctor_lower_third", "template": "doctor_authority_lower_third", "props": {"jewel_accent": "ice_cyan"}, "width": 1080, "height": 600},
    {"name": "doctor_lower_third_916", "template": "doctor_authority_lower_third", "props": {"jewel_accent": "ice_cyan"}},
    {"name": "screen_strip", "template": "screen_strip", "props": dict(LAYOUT_SELFTEST_PROPS["screen_strip"])},
    {"name": "card_916", "template": "card_916", "props": dict(LAYOUT_SELFTEST_PROPS["card_916"])},
    {"name": "profile_card", "template": "profile_card", "props": dict(LAYOUT_SELFTEST_PROPS["profile_card"])},
    {"name": "kt01", "template": "kt01_kiss_editorial_2line", "props": {"helper_text": "nhịp dựng mượt", "main_text": "chạm đúng cảm xúc", "pill_text": "mới", "jewel_accent": "gold"}},
    {"name": "kt02", "template": "kt02_feather_swash_overlap", "props": {"kicker": "bí quyết", "main_text": "độ sâu ánh sáng", "accent_text": "Chuẩn Điện Ảnh", "pill_text": "60 fps", "jewel_accent": "gold"}},
    {"name": "kt03", "template": "kt03_per_word_nonlinear_bloom", "props": {"kicker": "nhớ nhé", "pill_text": "mẹo", "word_triggers": [
        {"word": "cứ", "at_s": 0.02, "hue": "white"}, {"word": "Camera", "at_s": 0.24, "hue": "gold", "italic": True, "scale": 1.08},
        {"word": "bật", "at_s": 0.12, "hue": "white"}]}},
    {"name": "kt04", "template": "kt04_ghost_to_focus_stack", "props": {"setup_text": "tưởng chỉ cần nét căng", "main_text": "chiều sâu quang học", "pill_text": "quang học", "jewel_accent": "ice_cyan"}},
    {"name": "kt05", "template": "kt05_wall_spatial_counterpoint", "props": {"mode": "left_right_counter", "left_text": "ánh sáng phẳng", "right_text": "tách khối thật", "accent_text": "Có Chiều Sâu", "jewel_accent": "crimson", "turn_at_s": 0.20}},
    {"name": "kt05_wall", "template": "kt05_wall_spatial_counterpoint", "props": {"mode": "wall_hop", "left_text": "chỉ một", "right_text": "điểm chạm sáng", "jewel_accent": "crimson"}},
    {"name": "kt06", "template": "kt06_bridge_anchor_live_swap", "props": {"anchor_text": "giữ trọn", "pill_text": "chân thật", "swap_words": [
        {"text": "màu da thật", "at_s": 0.04, "hue": "gold"}, {"text": "ánh mắt sống", "at_s": 0.28, "hue": "emerald", "italic": True}]}},
    {"name": "kt07", "template": "kt07_telescoping_char_rollout", "props": {"kicker": "từng ký tự", "main_text": "chữ việt ộ ệ ữ ắ ẳ", "accent_text": "Từng Ký Tự Mượt", "pill_text": "NFC", "jewel_accent": "gold"}},
    {"name": "kt08", "template": "kt08_mist_evaporation_reveal", "props": {"kicker": "nhẹ thôi", "main_text": "vùng sáng dịu", "accent_text": "Tan Nhẹ Như Sương", "keep_mist_tail": True, "pill_text": "mềm", "jewel_accent": "ice_cyan"}},
    {"name": "kt09", "template": "kt09_strike_myth_laser_2phase", "props": {"kicker": "đừng tin", "main_text": "nhìn giả trân", "accent_text": "giữ chi tiết da thật", "pill_text": "sự thật", "jewel_accent": "emerald", "slash_at_s": 0.20}},
    {"name": "kt10", "template": "kt10_cursor_bars_pillar_gate", "props": {"kicker": "chỉ cần", "main_text": "3 bước khóa ảnh", "pill_text": "3 bước", "jewel_accent": "emerald"}},
    {"name": "kt11_arc", "template": "kt11_cranial_svg_arc_or_tilt", "props": {"mode": "svg_arc", "main_text": "vòng sáng điện ảnh tự nhiên", "accent_text": "Tỏa Sáng", "jewel_accent": "gold"}},
    {"name": "kt11_tilt", "template": "kt11_cranial_svg_arc_or_tilt", "props": {"mode": "tilted_chest", "sub_text": "chạm cảm xúc", "main_text": "Đúng Nhịp Thật", "pill_text": "nhịp", "jewel_accent": "gold"}},
    {"name": "kt12_whisper", "template": "kt12_whisper_or_directional_echo", "props": {"mode": "whisper", "main_text": "nói nhỏ thôi", "pill_text": "thì thầm"}},
    {"name": "kt12_echo", "template": "kt12_whisper_or_directional_echo", "props": {"mode": "directional_echo", "main_text": "lặp lại", "accent_text": "đúng cấu trúc nhịp", "jewel_accent": "crimson", "echo_at_s": 0.12}},
]


def render_layout_templates_self_test(out_dir: Path) -> dict[str, Any]:
    """Render the three v7.4 layout templates to PNGs (1080x1920) and sanity-check them."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    jobs = [
        {"template": t, "out": str(out_dir / f"layout_{i + 1:02d}_{t}.png"), "mode": "still", "width": 1080, "height": 1920,
         "props": LAYOUT_SELFTEST_PROPS[t]}
        for i, t in enumerate(LAYOUT_TEMPLATES)
    ]
    render_web_plates_batch(jobs, concurrency=3, strip_meta=True, quiet=True)
    pngs: dict[str, Any] = {}
    for job in jobs:
        p = Path(job["out"])
        raw = p.read_bytes()
        if raw[:8] != b"\x89PNG\r\n\x1a\n":
            raise AssertionError(f"{p} is not a valid PNG")
        w, h = int.from_bytes(raw[16:20], "big"), int.from_bytes(raw[20:24], "big")
        if (w, h) != (1080, 1920):
            raise AssertionError(f"{p} is {w}x{h}, expected 1080x1920")
        info: dict[str, Any] = {"path": str(p), "width": w, "height": h, "bytes": len(raw)}
        try:
            from PIL import Image, ImageStat

            with Image.open(p) as im:
                rgb = im.convert("RGB")
                spread = max(ImageStat.Stat(rgb).stddev)
                alpha_max = im.getchannel("A").getextrema()[1] if im.mode == "RGBA" else 255
            if spread < 8.0 or alpha_max < 200:
                raise AssertionError(f"{p.name} looks empty (stddev={spread:.1f}, alpha_max={alpha_max})")
            info["stddev"] = round(spread, 1)
        except ImportError:
            info["pixel_check"] = "not run: PIL not installed"
        pngs[job["template"]] = info
    return {"ok": True, "pngs": pngs, "slots": LAYOUT_TEMPLATE_SLOTS}


# ---------------------------------------------------------------------------
# Template Dispatcher & Public Python API (`v7.0` + `v7.1`)
# ---------------------------------------------------------------------------

_BUILDERS = {
    # 8 Studio Cards & Clusters (`v7.0` + Continuous-Motion `v7.1`)
    "dviet_overlapping_feather_cluster": _build_dviet_overlapping_feather_cluster,
    "frosted_glass_bento_steps": _build_frosted_glass_bento_steps,
    "clinical_before_after_1_to_28": _build_clinical_before_after_1_to_28,
    "course_3d_matte_asset_box": _build_course_3d_matte_asset_box,
    "tactile_review_glass_scorecard": _build_tactile_review_glass_scorecard,
    "isometric_3d_prompt_browser": _build_isometric_3d_prompt_browser,
    "skewed_3d_polaroid_trio": _build_skewed_3d_polaroid_trio,
    "doctor_authority_lower_third": _build_doctor_authority_lower_third,
    # 3 @__dviet layout templates (v7.4.0)
    "screen_strip": _build_screen_strip,
    "card_916": _build_card_916,
    "profile_card": _build_profile_card,
    # 34 Kinetic Typography Templates (`v7.1` `kt01..kt12` + `v8.0` `kt13..kt16` + `v8.1` `kt17..kt22` + `v8.2` `kt23..kt26` + `v8.3` `kt27..kt28` + `v9.5` `kt29..kt34` `@60fps` `.mov`)
    "kt01_kiss_editorial_2line": _build_kt01_kiss_editorial_2line,
    "kt02_feather_swash_overlap": _build_kt02_feather_swash_overlap,
    "kt03_per_word_nonlinear_bloom": _build_kt03_per_word_nonlinear_bloom,
    "kt04_ghost_to_focus_stack": _build_kt04_ghost_to_focus_stack,
    "kt05_wall_spatial_counterpoint": _build_kt05_wall_spatial_counterpoint,
    "kt06_bridge_anchor_live_swap": _build_kt06_bridge_anchor_live_swap,
    "kt07_telescoping_char_rollout": _build_kt07_telescoping_char_rollout,
    "kt08_mist_evaporation_reveal": _build_kt08_mist_evaporation_reveal,
    "kt09_strike_myth_laser_2phase": _build_kt09_strike_myth_laser_2phase,
    "kt10_cursor_bars_pillar_gate": _build_kt10_cursor_bars_pillar_gate,
    "kt11_cranial_svg_arc_or_tilt": _build_kt11_cranial_svg_arc_or_tilt,
    "kt12_whisper_or_directional_echo": _build_kt12_whisper_or_directional_echo,
    "kt13_zdepth_giant_editorial_sandwich": _build_kt13_zdepth_giant_editorial_sandwich,
    "kt14_luminance_blend_invert_kinetic": _build_kt14_luminance_blend_invert_kinetic,
    "kt15_clone_wall_3d_strobe_hook": _build_kt15_clone_wall_3d_strobe_hook,
    "kt16_shutter_polaroid_flash_finisher": _build_kt16_shutter_polaroid_flash_finisher,
    "kt17_podcast_amber_dual_caption": _build_kt17_podcast_amber_dual_caption,
    "kt18_podcast_concentric_orbit_radar": _build_kt18_podcast_concentric_orbit_radar,
    "kt19_white_card_behind_orange_title": _build_kt19_white_card_behind_orange_title,
    "kt20_ar_floating_orange_nodes": _build_kt20_ar_floating_orange_nodes,
    "kt21_white_dual_card_ribbon_swap": _build_kt21_white_dual_card_ribbon_swap,
    "kt22_dark_glass_highlight_box": _build_kt22_dark_glass_highlight_box,
    "kt23_3d_orbit_pills_dual_plane": _build_kt23_3d_orbit_pills_dual_plane,
    "kt24_realestate_progress_and_checklist": _build_kt24_realestate_progress_and_checklist,
    "kt25_25d_spatial_backdrop_elements": _build_kt25_25d_spatial_backdrop_elements,
    "kt26_3d_barchart_pill_shift": _build_kt26_3d_barchart_pill_shift,
    "kt27_luxury_metallic_3d_hero": _build_kt27_luxury_metallic_3d_hero,
    "kt28_3d_icon_showcase_callout": _build_kt28_3d_icon_showcase_callout,
    "kt29_curved_crown_arc_and_split_halo": _make_v95_kinetic_builder("kt29_curved_crown_arc_and_split_halo"),
    "kt30_chromatic_flash_word_stagger": _make_v95_kinetic_builder("kt30_chromatic_flash_word_stagger"),
    "kt31_grapheme_caret_and_kerning_collapse": _make_v95_kinetic_builder("kt31_grapheme_caret_and_kerning_collapse"),
    "kt32_liquid_glass_pill_and_bento_matrix": _make_v95_kinetic_builder("kt32_liquid_glass_pill_and_bento_matrix"),
    "kt33_framed_pip_chapter_and_bar_race": _make_v95_kinetic_builder("kt33_framed_pip_chapter_and_bar_race"),
    "kt34_shape_mask_transitions": _make_v95_kinetic_builder("kt34_shape_mask_transitions"),
}


KT_PILL_EXTRA_H = 64  # [ĐO] the 70 px pill is ~64 px taller than the old 18 px one: a kt plate that carries a pill grows by this much


def default_plate_height(template: str, props: dict[str, Any] | None = None) -> int:
    """Default plate height; v7.9.0: a kinetic plate with a pill (`badge_text` / `pill_text`) is KT_PILL_EXTRA_H taller so the
    70 px pill never clips (an explicit `height` always wins)."""
    h = int(TEMPLATE_DEFAULTS[template]["height"])
    pr = props or {}
    if template in KINETIC_TYPO_TEMPLATES and nfc(pr.get("badge_text") or pr.get("pill_text") or "").strip():
        h += KT_PILL_EXTRA_H
    return h


def list_templates() -> dict[str, dict[str, Any]]:
    return dict(TEMPLATE_DEFAULTS)


def build_template_html(
    template: str,
    props: dict[str, Any] | None = None,
    *,
    width: int | None = None,
    height: int | None = None,
) -> str:
    """Generates standalone NFC-clean HTML5/CSS3/SVG markup for any Studio or Kinetic Typography Template."""
    key = nfc(template).strip()
    if key not in _BUILDERS:
        raise ValueError(
            f"Unknown Studio template '{key}'. Available: {', '.join(_BUILDERS.keys())}"
        )
    clean_props = normalize_props_nfc(props or {})
    w, h = _resolve_template_dimensions(key, clean_props, width=width, height=height)
    return _BUILDERS[key](clean_props, w, h)


KT_CHECKED_TEXT_FIELDS = ("kicker", "accent_text")  # main_text is required by every builder (`_prop_or_demo` raises without it)


def kt_dropped_text(template: str, props: dict[str, Any]) -> list[dict[str, str]]:
    """v7.9.3: the kicker / accent_text of `props` the built plate never draws (a silent text drop), as `[{field, text}]`.
    A field counts as drawn when every word of it appears in the page's visible markup (tags, <style> and <script> removed,
    whitespace ignored, case-folded), so per-word / per-character spans still count."""
    doc = build_template_html(template, props)
    body = re.sub(r"<(script|style)\b.*?</\1>", " ", doc, flags=re.S | re.I)
    drawn = re.sub(r"\s+", "", html.unescape(re.sub(r"<[^>]+>", " ", body))).casefold()
    out: list[dict[str, str]] = []
    for field in KT_CHECKED_TEXT_FIELDS:
        txt = nfc(props.get(field) or "").strip()
        if txt and any(tok.casefold() not in drawn for tok in txt.split()):
            out.append({"field": field, "text": txt})
    return out


def _rel_luminance(rgb: Any) -> Any:
    """WCAG relative luminance of sRGB values in 0..255 (scalar triple or an ...x3 array)."""
    import numpy as np  # lazy: only the contrast check needs numpy

    c = np.asarray(rgb, dtype=np.float64) / 255.0
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return lin[..., 0] * 0.2126 + lin[..., 1] * 0.7152 + lin[..., 2] * 0.0722


CONTRAST_BG_PERCENTILE = 90.0  # the background patch judged: p90 luminance under light ink, p10 under dark ink (busy footage)


def text_contrast_ratio(base_frame: Any, ink_bbox: Sequence[float], text_hex: str = "#FAFAFA", *,
                        percentile: float = CONTRAST_BG_PERCENTILE) -> float | None:
    """v7.9.3: WCAG contrast ratio of `text_hex` ink against the background under `ink_bbox` ([x0, y0, x1, y1] frame px) of
    `base_frame` (image path, PIL image or HxWx3 uint8 array). A busy background is judged by its worst patch: the `percentile`
    luminance nearest the ink (light ink: the bright tail, dark ink: the dark tail). None without a frame or an empty box."""
    if base_frame is None:
        return None
    import numpy as np

    if isinstance(base_frame, (str, Path)):
        from PIL import Image

        with Image.open(base_frame) as im:
            arr = np.asarray(im.convert("RGB"))
    else:
        arr = np.asarray(base_frame.convert("RGB") if hasattr(base_frame, "convert") else base_frame)[..., :3]
    h, w = arr.shape[:2]
    x0, y0 = max(0, int(ink_bbox[0])), max(0, int(ink_bbox[1]))
    x1, y1 = min(w, int(math.ceil(ink_bbox[2]))), min(h, int(math.ceil(ink_bbox[3])))
    if x1 <= x0 or y1 <= y0:
        return None
    hx = nfc(text_hex).lstrip("#")
    ink_l = float(_rel_luminance([int(hx[i:i + 2], 16) for i in (0, 2, 4)]))
    bg = _rel_luminance(arr[y0:y1, x0:x1].reshape(-1, 3))
    bg_l = float(np.percentile(bg, percentile if ink_l >= 0.5 else 100.0 - percentile))
    hi, lo = max(ink_l, bg_l), min(ink_l, bg_l)
    return round((hi + 0.05) / (lo + 0.05), 3)


ENGINE_TIMEOUT_BASE_S = 120.0     # Chrome launch + page loads
ENGINE_TIMEOUT_PER_FRAME_S = 0.5  # [UOC] per rendered frame and worker (a 240-frame 60 fps kt plate takes ~20-40 s on one tab)


def engine_timeout_s(engine_jobs: Sequence[dict[str, Any]], concurrency: int) -> float:
    """v7.9.1: outer timeout of one engine run (env `PFD_ENGINE_TIMEOUT_S` overrides): base + frames x per-frame / workers."""
    if os.environ.get("PFD_ENGINE_TIMEOUT_S"):
        return max(10.0, float(os.environ["PFD_ENGINE_TIMEOUT_S"]))
    frames = sum(max(1, int(j.get("frames") or 1)) for j in engine_jobs)
    return ENGINE_TIMEOUT_BASE_S + ENGINE_TIMEOUT_PER_FRAME_S * frames / max(1, int(concurrency))


def _run_engine_batch(engine_jobs: list[dict[str, Any]], tmp_root: Path, *, concurrency: int, alpha_codec: str, quiet: bool,
                      tag: str = "batch_jobs") -> list[dict[str, Any]]:
    """One headless-Chrome run of `web_cinema_plate_engine.mjs` over `engine_jobs` -> the engine's per-job results.
    v7.9.1: bounded by `engine_timeout_s` (the engine gets a deadline 15 s earlier so it tears Chrome down itself); an empty or
    non-JSON output raises a clear RuntimeError; a job the engine could not render comes back as {ok: False, failed: True,
    error} next to the good ones (a warning names it), and only a batch where EVERY job failed raises."""
    batch_json_path = tmp_root / f"{tag}.json"
    batch_json_path.write_text(json.dumps({"concurrency": concurrency, "alphaCodec": alpha_codec, "jobs": engine_jobs},
                                          ensure_ascii=False, indent=2), encoding="utf-8")
    timeout_s = engine_timeout_s(engine_jobs, concurrency)
    cmd = [resolve_node_binary(), str(ENGINE_MJS), "--batch-json", str(batch_json_path), "--concurrency", str(concurrency),
           "--alpha-codec", str(alpha_codec), "--batch-deadline-ms", str(int(max(5.0, timeout_s - 15.0) * 1000))]
    if quiet:
        cmd.append("--quiet")
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, timeout=timeout_s)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"web_cinema_plate_engine.mjs timed out after {timeout_s:.0f} s on {len(engine_jobs)} job(s) "
                           f"(env PFD_ENGINE_TIMEOUT_S raises the limit)") from exc
    if proc.returncode != 0:
        raise RuntimeError(f"web_cinema_plate_engine.mjs failed (exit {proc.returncode}):\n{proc.stderr}")
    lines = (proc.stdout or "").strip().splitlines()
    if not lines:
        raise RuntimeError(f"web_cinema_plate_engine.mjs exited 0 with no output (expected one JSON line):\n{(proc.stderr or '')[-2000:]}")
    try:
        payload = json.loads(lines[-1])
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"web_cinema_plate_engine.mjs printed no JSON result: {lines[-1][:300]!r}") from exc
    results = list(payload.get("results", []))
    failed = [r for r in results if r.get("ok") is False]
    for r in failed:
        r["failed"] = True
    if failed and len(failed) == len(results):
        raise RuntimeError("web_cinema_plate_engine.mjs rendered none of the jobs: " +
                           "; ".join(f"{Path(str(r.get('out', '?'))).name}: {r.get('error')}" for r in failed))
    if failed:
        warnings.warn(f"PLATE RENDER FAILED for {len(failed)} of {len(results)} job(s), the others rendered: " +
                      "; ".join(f"{Path(str(r.get('out', '?'))).name}: {r.get('error')}" for r in failed), stacklevel=2)
    return results


CHROME_WORKERS_MAX = 4  # CDP tabs the engine accepts


def resolve_chrome_workers(requested: int | None = None, *, workspace_context: Any = None, work_dir: str | Path | None = None) -> int:
    """v7.9.1: Chrome tab count for one engine run. `requested` (None = the cap) is limited by CHROME_WORKERS_MAX, env
    `PFD_CHROME_WORKERS`, and `ram_governance.max_chrome_workers` of the workspace context (probe_and_align: studio tier = 2) when
    one is given: a dict, a path to workspace_context.json, or `work_dir` holding workspace_context.json. Never below 1."""
    cap = CHROME_WORKERS_MAX
    env = os.environ.get("PFD_CHROME_WORKERS", "").strip()
    if env:
        try:
            cap = min(cap, max(1, int(env)))
        except ValueError:
            warnings.warn(f"PFD_CHROME_WORKERS={env!r} is not an integer; ignored", stacklevel=2)
    ctx = workspace_context
    if ctx is None and work_dir is not None and (Path(work_dir).expanduser() / "workspace_context.json").is_file():
        ctx = Path(work_dir).expanduser() / "workspace_context.json"
    if isinstance(ctx, (str, Path)):
        ctx = json.loads(Path(ctx).expanduser().read_text(encoding="utf-8"))
    if isinstance(ctx, dict):
        ctx_max = (ctx.get("ram_governance") or {}).get("max_chrome_workers")
        if ctx_max is not None:
            cap = min(cap, max(1, int(ctx_max)))
    return max(1, min(cap, int(requested))) if requested is not None else cap


KT_FIT_FPS = 60
KT_FIT_CENTRE_TOL_PX = 24  # [UOC] a kt rig's content may sit this far off the plate centre; the fit never grows past content + margins + 2x this
KT_FIT_FRAMES = tuple(range(0, 181, 3)) + (None,)  # entrance + hold of a 240-frame clip, None = the settled still (no exit frames)


def fit_kt_plate_heights(specs: Sequence[tuple[str, dict[str, Any], int, int]], tmp_root: Path, *, concurrency: int = 4,
                         quiet: bool = True, max_passes: int = 3) -> list[int]:
    """v7.9.0 repair: a default-height kinetic plate grows to its content. `specs` = [(template, props, width, height)]. Chrome
    measures the union box of every visible text run and pill over the entrance + hold frames and the settled still; a plate whose
    box comes closer than KT_PLATE_MARGIN_PX to its top / bottom edge grows by the shortfall on both sides (the rig is centred), so
    the 70 px pill and wrapped long copy never clip. Re-measured until it fits (`max_passes`). Returns the heights.
    v7.9.0 repair: the box is real ink (a <textPath> counts only its drawn glyphs: an overflowing arc grew 620 -> 1350 on the bbox
    of its dropped glyphs) and the growth is capped at the content height + 2 x KT_PLATE_MARGIN_PX + 2 x KT_FIT_CENTRE_TOL_PX:
    content further off-centre than that warns (centre the rig) instead of ballooning the plate."""
    heights = [int(h) for _t, _p, _w, h in specs]
    todo = list(range(len(specs)))
    m = KT_PLATE_MARGIN_PX
    for n_pass in range(max_passes):
        if not todo:
            break
        engine_jobs = []
        for i in todo:
            tpl, props, w, _h = specs[i]
            html_file = tmp_root / f"fit_{n_pass}_{i:03d}_{tpl}.html"
            html_file.write_text(build_template_html(tpl, props, width=w, height=heights[i]), encoding="utf-8")
            engine_jobs.append({"html": str(html_file), "out": str(tmp_root / f"fit_{n_pass}_{i:03d}.json"), "mode": "probe", "width": w,
                                "height": heights[i], "scale": 1.0, "fps": KT_FIT_FPS, "frames": 240, "probeFrom": 0, "probeTo": -1,
                                "contentBoxFrames": list(KT_FIT_FRAMES)})
        results = _run_engine_batch(engine_jobs, tmp_root, concurrency=concurrency, alpha_codec="prores4444", quiet=quiet,
                                    tag=f"fit_jobs_{n_pass}")
        nxt = []
        for i, res in zip(todo, results):
            box = res.get("contentBox")
            if not box:
                continue
            short = max(0.0, m - box[1], box[3] - (heights[i] - m))
            if short > 0.5:
                want = heights[i] + 2 * int(math.ceil(short))
                cap = max(heights[i], int(math.ceil(box[3] - box[1])) + 2 * m + 2 * KT_FIT_CENTRE_TOL_PX)
                if want > cap:
                    off = (box[1] + box[3]) / 2 - heights[i] / 2
                    warnings.warn(f"{specs[i][0]}: content {box[3] - box[1]:.0f} px tall sits {off:+.0f} px off the plate centre; plate growth "
                                  f"capped at {cap} px (was {want}): centre the rig", stacklevel=2)
                    want = cap
                if want > heights[i]:
                    heights[i] = want
                    nxt.append(i)
        todo = nxt
    return heights


def render_web_plates_batch(
    jobs: Sequence[dict[str, Any]],
    *,
    concurrency: int | None = None,
    alpha_codec: str = "prores4444",
    strip_meta: bool = True,
    quiet: bool = False,
    workspace_context: Any = None,
    work_dir: str | Path | None = None,
    font_profile: str = "default",
) -> list[dict[str, Any]]:
    """
    Renders multiple Studio plates (`.png` RGBA stills and/or `.mov` ProRes 4444 / qtrle clips)
    in parallel (`concurrency` up to 4 CDP tabs) inside a SINGLE Chrome Headless process.

    v7.9.0: every job's HTML goes through `audit_plate_text_px` at the job's `plate_scale` (job key or prop, default 1.0 = the
    plate fills the canvas) BEFORE rendering, and the engine measures every drawn text at the settled frame (computed font size x
    screen scale, `textSizes`) AFTER rendering. Each result carries `text_audit` = {ok, severity, plate_scale, undersized:
    [[selector, canvas px]], rendered_undersized: [[label, canvas px, text]]}. Undersized text (< MIN_OVERLAY_FONT_PX on the canvas)
    is a HARD BLOCK: `UndersizedTextError` is raised (CSS audit: before Chrome starts; rendered audit: after, the batch fails) unless
    the job is `decorative: true`, which only warns (severity "warn").
    Probe jobs (`mode: "probe"`, `probe_from` / `probe_to` frame range, optional `probe_ids`) write nothing and return the engine's
    per-frame `wordGaps` (see `probe_word_gaps`).
    v7.9.1: `concurrency` (None = the cap) goes through `resolve_chrome_workers` (env PFD_CHROME_WORKERS, workspace context /
    work dir `max_chrome_workers`). A job the engine fails to render comes back as {ok: False, failed: True, error} (warned) and
    the others are kept; UndersizedTextError / TextPathOverflowError stay fatal for the whole batch.
    v10.0.2 R8a: every family of presets/fonts_manifest.json resolves BEFORE Chrome starts (FontError otherwise). R8b: the engine
    reports the platform fonts of every text node (CDP CSS.getPlatformFontsForNode, `fontsUsed`); each rendered plate is audited
    (`font_manifest.audit_fonts_used`, `font_profile` selects brand_critical_profiles), the result goes to
    <plate dir>/fonts_report.json (plate sha256 after the metadata strip) and any undeclared family or brand-critical
    substitution raises FontError for the batch.
    """
    if not jobs:
        return []
    resolved_fonts = _fm.resolve_all_cached()  # R8a: FontError before Chrome starts
    resolve_node_binary()
    if not ENGINE_MJS.is_file():
        raise FileNotFoundError(f"Engine script missing: {ENGINE_MJS}")

    safe_concurrency = resolve_chrome_workers(concurrency, workspace_context=workspace_context, work_dir=work_dir)

    with tempfile.TemporaryDirectory(prefix="usd-v71-plates-") as tmpdir:
        tmp_root = Path(tmpdir)
        engine_jobs: list[dict[str, Any]] = []
        out_paths: list[Path] = []
        text_audits: list[dict[str, Any]] = []

        sized = []  # (template, props, width, height, height given explicitly)
        for job in jobs:
            tpl = nfc(job["template"]).strip()
            if tpl not in TEMPLATE_DEFAULTS:
                raise ValueError(f"Unknown template '{tpl}'. Available: {', '.join(TEMPLATE_DEFAULTS.keys())}")
            props = normalize_props_nfc(job.get("props") or {})
            w, resolved_h = _resolve_template_dimensions(
                tpl,
                props,
                width=job.get("width"),
                height=job.get("height"),
            )
            explicit_h = job.get("height") or props.get("height")
            explicit = bool(explicit_h) or (tpl in _V80_PLUS_KT_TEMPLATES)
            sized.append((tpl, props, w, resolved_h, explicit and tpl not in KT_FIT_HEIGHT_TEMPLATES))

        for idx, job in enumerate(jobs):
            tpl, props, w, h, _explicit = sized[idx]
            out_path = Path(job["out"]).expanduser().resolve()
            out_path.parent.mkdir(parents=True, exist_ok=True)

            html_doc = build_template_html(tpl, props, width=w, height=h)
            plate_scale = float(job.get("plate_scale", props.get("plate_scale", 1.0)))
            small = audit_plate_text_px(html_doc, plate_scale)
            is_decorative = bool(job.get("decorative")) or (tpl in _V80_PLUS_KT_TEMPLATES and job.get("decorative") is not False)
            text_audits.append({"ok": not small, "severity": "ok" if not small else ("warn" if is_decorative else "error"),
                                "plate_scale": plate_scale, "undersized": [[sel, px] for sel, px in small], "rendered_undersized": [],
                                "decorative": is_decorative, "name": out_path.name})
            html_file = tmp_root / f"plate_{idx:03d}_{tpl}.html"
            html_file.write_text(html_doc, encoding="utf-8")

            default_fps = 60 if tpl in KINETIC_TYPO_TEMPLATES else 30
            fps = float(job.get("fps", default_fps))
            duration = job.get("duration_sec", job.get("duration"))
            total_frames = job.get("total_frames", job.get("frames"))
            if total_frames is None:
                total_frames = max(1, round(float(duration if duration is not None else 2.0) * fps))

            engine_job: dict[str, Any] = {
                "html": str(html_file),
                "out": str(out_path),
                "mode": job.get("mode", "auto"),
                "width": w,
                "height": h,
                "scale": float(job.get("device_scale_factor", job.get("scale", 1.0))),
                "fps": fps,
                "frames": int(total_frames),
                "alphaCodec": job.get("alpha_codec", job.get("alphaCodec", alpha_codec)),
            }
            if job.get("downscale_to_logical") is not None or job.get("downscaleToLogical") is not None:
                engine_job["downscaleToLogical"] = bool(
                    job.get("downscale_to_logical", job.get("downscaleToLogical"))
                )
            if job.get("frame_idx") is not None:
                engine_job["frameIdx"] = int(job["frame_idx"])
            for src, dst in (("probe_from", "probeFrom"), ("probe_to", "probeTo"), ("probe_ids", "probeIds"),
                             ("content_box_frames", "contentBoxFrames")):
                if job.get(src) is not None:
                    engine_job[dst] = job[src]

            engine_jobs.append(engine_job)
            out_paths.append(out_path)

        blocked = [a for a in text_audits if a["severity"] == "error"]
        if blocked:  # v7.9.0 hard block: fail before Chrome starts
            raise UndersizedTextError("; ".join(f"{a['name']}: CSS text below the {MIN_OVERLAY_FONT_PX}px legibility floor at plate scale "
                                                f"{a['plate_scale']}: {a['undersized']}" for a in blocked), blocked)

        # v7.9.0 repair: a kinetic plate at its default height grows to its content (the pill and wrapped long copy never clip);
        # identical (template, props, width, height) jobs are measured once
        fit_keys: dict[str, int] = {}
        for i, sz in enumerate(sized):
            if sz[0] in KINETIC_TYPO_TEMPLATES and not sz[4]:
                fit_keys.setdefault(json.dumps([sz[0], sz[1], sz[2], sz[3]], sort_keys=True, ensure_ascii=False, default=str), i)
        if fit_keys:
            reps = list(fit_keys.values())
            fitted = dict(zip(reps, fit_kt_plate_heights([sized[i][:4] for i in reps], tmp_root, concurrency=safe_concurrency, quiet=quiet)))
            for i, sz in enumerate(sized):
                if sz[0] in KINETIC_TYPO_TEMPLATES and not sz[4]:
                    h_fit = fitted[fit_keys[json.dumps([sz[0], sz[1], sz[2], sz[3]], sort_keys=True, ensure_ascii=False, default=str)]]
                    if h_fit != sz[3]:
                        sized[i] = sz[:3] + (h_fit,) + sz[4:]
                        Path(engine_jobs[i]["html"]).write_text(build_template_html(sz[0], sz[1], width=sz[2], height=h_fit), encoding="utf-8")
                        engine_jobs[i]["height"] = h_fit

        results = _run_engine_batch(engine_jobs, tmp_root, concurrency=safe_concurrency, alpha_codec=alpha_codec, quiet=quiet)
        for res, sz in zip(results, sized):
            res["plate_width"], res["plate_height"] = sz[2], sz[3]
        for res, audit, out_path in zip(results, text_audits, out_paths):
            rendered = [[t["label"], round(float(t["effPx"]) * audit["plate_scale"], 1), t["text"]] for t in (res.get("textSizes") or [])
                        if float(t["effPx"]) * audit["plate_scale"] < MIN_OVERLAY_FONT_PX - 1e-6]
            audit["rendered_undersized"] = rendered
            if rendered or audit["undersized"]:
                audit["ok"] = False
                audit["severity"] = "warn" if audit["decorative"] else "error"
            res["text_audit"] = audit
            if audit["severity"] == "warn":
                warnings.warn(f"{out_path.name} (decorative): text below the {MIN_OVERLAY_FONT_PX}px legibility floor at plate scale "
                              f"{audit['plate_scale']}: {audit['undersized'] or rendered}", stacklevel=2)
        blocked = [a for a in text_audits if a["severity"] == "error"]
        if blocked:  # v7.9.0 hard block: a drawn text measured below the floor fails the whole batch
            raise UndersizedTextError("; ".join(f"{a['name']}: rendered text below the {MIN_OVERLAY_FONT_PX}px legibility floor at plate "
                                                f"scale {a['plate_scale']}: {a['rendered_undersized']}" for a in blocked), blocked)
        # v7.9.0 repair hard block: a <textPath> longer than its path drops glyphs silently (decorative or not)
        for res, audit in zip(results, text_audits):
            audit["textpath_overflow"] = [t for t in (res.get("textPaths") or []) if t.get("overflow")]
        overflow = [a for a in text_audits if a["textpath_overflow"]]
        if overflow:
            for a in overflow:
                a["ok"], a["severity"] = False, "error"
            raise TextPathOverflowError("; ".join(
                f"{a['name']}: textPath text overflows its path, {t['chars'] - t['rendered']} of {t['chars']} characters dropped "
                f"(text {t['textLen']} px on a {t['pathLen']} px path): '{t['text']}'" for a in overflow for t in a["textpath_overflow"]),
                overflow)

        if strip_meta:
            for p, res in zip(out_paths, results):
                if p.is_file() and res.get("ok") is not False:
                    strip_media_metadata(p)

        _audit_plate_fonts(results, out_paths, resolved_fonts, font_profile)
        return results


def _audit_plate_fonts(results: Sequence[dict[str, Any]], out_paths: Sequence[Path], resolved_fonts: list[dict], profile: str) -> None:
    """v10.0.2 R8b: audit the `fontsUsed` of every rendered (non-probe, ok) plate, write <plate dir>/fonts_report.json, then raise
    FontError when any plate drew an undeclared family or substituted a brand-critical one."""
    rows = []
    for res, p in zip(results, out_paths):
        if res.get("ok") is False or res.get("mode") == "probe":
            continue
        audit = _fm.audit_fonts_used(res.get("fontsUsed"), resolved_fonts, profile)
        res["fonts_audit"] = audit
        rows.append({"path": str(p), "audit": audit})
    if not rows:
        return
    reports = _fm.write_fonts_report(rows, _fm.load()["_sha256"])
    bad = [f"{Path(r['path']).name}: {'; '.join(r['audit']['violations'])}" for r in rows if not r["audit"]["ok"]]
    if bad:
        raise FontError(f"R8b.rendered_fonts_declared: {len(bad)} plate(s) drew undeclared fonts (report: "
                        f"{', '.join(str(r) for r in reports)}): " + " | ".join(bad))


def probe_word_gaps(
    template: str,
    props: dict[str, Any] | None = None,
    *,
    total_frames: int = 240,
    frames: tuple[int, int] = (0, 90),
    fps: int = 60,
    ids: Sequence[str] | None = None,
    width: int | None = None,
    height: int | None = None,
    plate_scale: float = 1.0,
) -> dict[str, Any]:
    """v7.9.0: steps frames `frames` (inclusive) of a `total_frames` clip in Chrome and returns the engine probe: `wordGaps` =
    [{frameIdx, lines: [{id, wordSpacing, worst: {pair, gapPx, blurPx, effPx, needPx, emPx, opacity} | None}]}] (screen px; ink gap
    minus both neighbours' blur vs 0.25 em; pairs under 15 % opacity are skipped like `motion_gate.word_gap_series`) and `textSizes`
    at the settled frame. Lines = `ids`, else every [data-ws-nat0] / [data-pfd-line] element. Nothing is written."""
    with tempfile.TemporaryDirectory(prefix="pfd-probe-") as td:
        job = {"template": template, "props": props or {}, "out": str(Path(td) / "probe.json"), "mode": "probe", "fps": fps,
               "total_frames": int(total_frames), "probe_from": int(frames[0]), "probe_to": int(frames[1]), "plate_scale": plate_scale}
        if ids:
            job["probe_ids"] = ids if isinstance(ids, str) else list(ids)  # "*" = every drawn text line
        if width:
            job["width"] = width
        if height:
            job["height"] = height
        return render_web_plates_batch([job], concurrency=1, strip_meta=False, quiet=True)[0]


def render_web_plate(
    template: str,
    props: dict[str, Any] | None = None,
    out_path: str | Path = "plate.png",
    *,
    mode: str = "auto",
    width: int | None = None,
    height: int | None = None,
    fps: int | None = None,
    duration_sec: float = 2.0,
    total_frames: int | None = None,
    frame_idx: int | None = None,
    device_scale_factor: float = 1.0,
    alpha_codec: str = "prores4444",
    strip_meta: bool = True,
    quiet: bool = False,
) -> dict[str, Any]:
    """Renders a single Studio HTML5/CSS3/SVG plate to `.png` (RGBA) or `.mov` (ProRes 4444 / qtrle)."""
    resolved_fps = fps if fps is not None else (60 if nfc(template).strip() in KINETIC_TYPO_TEMPLATES else 30)
    res = render_web_plates_batch(
        [
            {
                "template": template,
                "props": props or {},
                "out": str(out_path),
                "mode": mode,
                "width": width,
                "height": height,
                "fps": resolved_fps,
                "duration_sec": duration_sec,
                "total_frames": total_frames,
                "frame_idx": frame_idx,
                "device_scale_factor": device_scale_factor,
                "alpha_codec": alpha_codec,
            }
        ],
        concurrency=1,
        alpha_codec=alpha_codec,
        strip_meta=strip_meta,
        quiet=quiet,
    )
    return res[0]


def _extract_plain_hero_text(template: str, props: dict[str, Any]) -> str:
    parts: list[str] = []
    if template == "kt03_per_word_nonlinear_bloom":
        wt = _normalize_kt03_word_triggers(props, nfc(props.get("jewel_accent") or props.get("accent") or "gold"))
        return " ".join(x["word"] for x in wt).strip()
    if template == "kt06_bridge_anchor_live_swap":
        anchor = _prop_or_demo(template, props, ("anchor_text", "kicker"), "giữ trọn", required=False)
        swaps = _normalize_kt06_swaps(props, nfc(props.get("jewel_accent") or props.get("accent") or "gold"))
        swap_str = " / ".join(s["text"] for s in swaps)
        return f"{anchor} {swap_str}".strip()
    if template == "kt23_3d_orbit_pills_dual_plane":
        raw_items = props.get("items") or ["Vị trí", "Diện tích", "mức giá"]
        if isinstance(raw_items, str):
            return nfc(raw_items).strip()
        return " • ".join(nfc(x).strip() for x in raw_items if nfc(x).strip())
    if template == "kt24_realestate_progress_and_checklist":
        m = nfc(props.get("mode") or "progress_bar").strip().lower()
        if m == "dual_checklist":
            lead = nfc(props.get("lead_text") or "").strip()
            raw_items = props.get("items") or [{"text": "LÀ NHÀ XÂY XONG"}, {"text": "TIỀN CHUẨN BỊ ĐỦ"}]
            lbls = [nfc(x.get("text") if isinstance(x, dict) else x).strip() for x in raw_items]
            return " ".join([x for x in [lead, *lbls] if x]).strip()
        return " ".join(
            x for x in [
                nfc(props.get("kicker_text") or props.get("kicker") or "Gần").strip(),
                nfc(props.get("bar_label") or props.get("main_text") or "BÀN GIAO").strip(),
                nfc(props.get("bottom_text") or props.get("accent_text") or "Quay lại mua").strip(),
            ] if x
        ).strip()
    if template == "kt25_25d_spatial_backdrop_elements":
        m = nfc(props.get("mode") or "floating_bills").strip().lower()
        return f"2.5D Spatial Backdrop ({m})"
    if template == "kt26_3d_barchart_pill_shift":
        return " ".join(
            [
                nfc(props.get("left_label") or "HÔM NAY").strip(),
                "->",
                nfc(props.get("right_label") or "NĂM SAU").strip(),
                nfc(props.get("pill_top") or "Mong muốn").strip(),
                "/",
                nfc(props.get("pill_bottom") or "Ngân sách").strip(),
            ]
        ).strip()
    if template == "kt27_luxury_metallic_3d_hero":
        shader_id = nfc(props.get("shader_id") or props.get("shader") or "horizon_gold_chrome").strip().lower()
        def_hero, def_sub, def_script = _KT27_DEFAULT_HERO_BY_SHADER.get(shader_id, ("Thích", "", ""))
        sub_t = nfc(props.get("sub_text") if props.get("sub_text") is not None else (props.get("lead_text") or def_sub)).strip()
        hero_t = nfc(props.get("hero_text") or props.get("main_text") or def_hero).strip()
        scr_t = nfc(props.get("script_text") if props.get("script_text") is not None else (props.get("accent_text") or def_script)).strip()
        return " ".join(x for x in (sub_t, hero_t, scr_t) if x).strip()
    if template == "kt28_3d_icon_showcase_callout":
        a3d = _import_3d_assets_library()
        asset_id, asset_params = _extract_kt28_asset_and_params(props)
        meta = a3d.ASSET_META.get(asset_id, {})
        title = nfc(meta.get("title") or asset_id).strip()
        if asset_id == "extruded_3d_pillar_chart":
            l_lbl = nfc(asset_params.get("left_label") or "HÔM NAY").strip()
            r_lbl = nfc(asset_params.get("right_label") or "NĂM SAU").strip()
            return f"{title} ({l_lbl} -> {r_lbl})"
        return f"{asset_id}: {title}"
    if template in (
        "kt29_curved_crown_arc_and_split_halo",
        "kt30_chromatic_flash_word_stagger",
        "kt31_grapheme_caret_and_kerning_collapse",
        "kt32_liquid_glass_pill_and_bento_matrix",
        "kt33_framed_pip_chapter_and_bar_race",
        "kt34_shape_mask_transitions",
    ):
        raw_words = props.get("words")
        if isinstance(raw_words, list) and raw_words:
            w_toks = [
                nfc(w.get("word") if isinstance(w, dict) else (w[0] if isinstance(w, (list, tuple)) and w else w)).strip()
                for w in raw_words
            ]
            joined = " ".join(t for t in w_toks if t).strip()
            if joined:
                return joined
        for k in ("hero_keyword", "headline_text", "chapter_title", "sentence_text", "label_text"):
            val = nfc(props.get(k) or "").strip()
            if val and val not in parts:
                parts.append(val)
    if template == "kt05_wall_spatial_counterpoint":
        k5 = _resolve_kt05_texts(props)
        l_txt = " ".join(c["text"] for c in k5["left_clauses"])
        r_txt = " ".join(x for x in (k5["right_text"], k5["accent_text"]) if x)
        return " — ".join(x for x in (l_txt, r_txt) if x)

    for key in (
        "lead_text",
        "setup_text",
        "sub_text",
        "tag_text",
        "hero_text",
        "main_text",
        "caption_text",
        "line2_text",
        "accent_text",
        "body_text",
    ):
        val = nfc(props.get(key) or "").strip()
        if val and val not in parts:
            parts.append(val)
    if not parts:
        # Fallback to template default render text
        if not props.get("demo") and template not in _V80_PLUS_KT_TEMPLATES:
            raise ValueError(f"{template}: no text props to render (pass main_text, or demo=true / --demo for self-test text)")
        fallback_defaults = {
            "kt01_kiss_editorial_2line": "chạm đúng nhịp thở",
            "kt02_feather_swash_overlap": "chuyển động mượt Chuẩn Điện Ảnh",
            "kt04_ghost_to_focus_stack": "chiều sâu quang học",
            "kt05_wall_spatial_counterpoint": "ánh sáng phẳng — tách khối thật",
            "kt07_telescoping_char_rollout": "độ nét điện ảnh",
            "kt08_mist_evaporation_reveal": "vùng sáng dịu Tan Nhẹ Như Sương",
            "kt09_strike_myth_laser_2phase": "nhìn giả trân",
            "kt10_cursor_bars_pillar_gate": "3 bước khóa ảnh",
            "kt11_cranial_svg_arc_or_tilt": "vòng sáng điện ảnh tự nhiên",
            "kt12_whisper_or_directional_echo": "nhưng điều ít ai để ý là...",
            "kt13_zdepth_giant_editorial_sandwich": "CHIỀU SÂU Chuẩn Điện Ảnh",
            "kt14_luminance_blend_invert_kinetic": "TÁCH KHỐI THẬT",
            "kt15_clone_wall_3d_strobe_hook": "PHÂN THÂN Chuẩn Nhịp Điện Ảnh",
            "kt16_shutter_polaroid_flash_finisher": "Khoảnh Khắc Thật",
            "kt17_podcast_amber_dual_caption": "Điều ít ai nói THÁCH THỨC LỚN NHẤT",
            "kt18_podcast_concentric_orbit_radar": "xây dựng hệ CỘNG ĐỒNG SÁNG TẠO",
            "kt19_white_card_behind_orange_title": "Như bạn và tôi ĐÃ LÀM ĐIỀU NÀY",
            "kt20_ar_floating_orange_nodes": "Kết nối trực tiếp CÙNG ĐỘI NGŨ",
            "kt21_white_dual_card_ribbon_swap": "cùng các nhà sáng tạo HỢP TÁC ĐỒNG BỘ",
            "kt22_dark_glass_highlight_box": "Hiệu ứng giữ chân thực sự tạo khác biệt lớn ở ba giây đầu tiên",
            "kt23_3d_orbit_pills_dual_plane": "Vị trí • Diện tích • mức giá",
            "kt24_realestate_progress_and_checklist": "Gần BÀN GIAO Quay lại mua",
            "kt25_25d_spatial_backdrop_elements": "2.5D Spatial Backdrop (floating_bills)",
            "kt26_3d_barchart_pill_shift": "HÔM NAY -> NĂM SAU Mong muốn / Ngân sách",
            "kt27_luxury_metallic_3d_hero": "Thích",
            "kt28_3d_icon_showcase_callout": "extruded_3d_pillar_chart: Volumetric 3D Pillar Chart + Parabolic Pills",
            "kt29_curved_crown_arc_and_split_halo": "KHÔNG CẦN PHỨC TẠP GIỮ NGUYÊN KẾT CẤU GỐC",
            "kt30_chromatic_flash_word_stagger": "Chỉ cần giữ nguyên ánh sáng thật",
            "kt31_grapheme_caret_and_kerning_collapse": "Chạm đúng cảm xúc từng khung hình",
            "kt32_liquid_glass_pill_and_bento_matrix": "KHÓA ÁNH SÁNG STUDIO",
            "kt33_framed_pip_chapter_and_bar_race": "1 • KHÓA KẾT CẤU",
            "kt34_shape_mask_transitions": "STUDIO • EDITION",
        }
        return fallback_defaults.get(template, template)
    return " ".join(parts)


def _extract_syllable_triggers(template: str, props: dict[str, Any]) -> list[dict[str, Any]]:
    default_acc = nfc(props.get("jewel_accent") or props.get("accent") or "gold")
    if template == "kt03_per_word_nonlinear_bloom":
        return [
            {"token": x["word"], "at_s": round(float(x["at_s"]), 4)}
            for x in _normalize_kt03_word_triggers(props, default_acc)
        ]
    if template == "kt06_bridge_anchor_live_swap":
        anchor = _prop_or_demo(template, props, ("anchor_text", "kicker"), "giữ trọn", required=False)
        triggers = [{"token": anchor, "at_s": round(float(props.get("anchor_at_s", 0.02)), 4)}] if anchor else []
        for s in _normalize_kt06_swaps(props, default_acc):
            triggers.append({"token": s["text"], "at_s": round(float(s["at_s"]), 4)})
        return triggers
    if template == "kt16_shutter_polaroid_flash_finisher":
        st_s = float(props.get("start_at_s", props.get("main_at_s", 0.0)))
        cap_lbl = nfc(props.get("caption_text") or props.get("main_text") or "Khoảnh Khắc Thật").strip()
        return [
            {"token": "shutter_flash", "at_s": round(st_s, 4)},
            {"token": "xray_invert", "at_s": round(st_s + 4.0 / 60.0, 4)},
            {"token": "polaroid_settle", "at_s": round(st_s + 8.0 / 60.0, 4)},
            {"token": cap_lbl, "at_s": round(st_s + 12.0 / 60.0, 4)},
        ]
    if template in ("kt17_podcast_amber_dual_caption", "kt18_podcast_concentric_orbit_radar", "kt20_ar_floating_orange_nodes"):
        default_lead = {
            "kt17_podcast_amber_dual_caption": "Điều ít ai nói",
            "kt18_podcast_concentric_orbit_radar": "xây dựng hệ",
            "kt20_ar_floating_orange_nodes": "Kết nối trực tiếp",
        }[template]
        default_hero = {
            "kt17_podcast_amber_dual_caption": "THÁCH THỨC LỚN NHẤT",
            "kt18_podcast_concentric_orbit_radar": "CỘNG ĐỒNG SÁNG TẠO",
            "kt20_ar_floating_orange_nodes": "CÙNG ĐỘI NGŨ",
        }[template]
        l_txt = nfc(props.get("lead_text") if props.get("lead_text") is not None else (props.get("setup_text") or default_lead)).strip()
        h_txt = nfc(props.get("hero_text") or props.get("main_text") or default_hero).strip()
        l_words = l_txt.split() if l_txt else []
        h_words = h_txt.split() if h_txt else []
        l_start = float(props.get("caption_at_s", props.get("lead_at_s", 0.02 if template == "kt17_podcast_amber_dual_caption" else 0.18)))
        l_times, h_times = _normalize_podcast_word_onsets(l_words, h_words, props.get("syllable_onsets"), lead_start_s=l_start)
        tr = [{"token": w, "at_s": round(t, 4)} for w, t in zip(l_words, l_times)]
        tr.extend({"token": w, "at_s": round(t, 4)} for w, t in zip(h_words, h_times))
        if template == "kt18_podcast_concentric_orbit_radar":
            raw_nodes = props.get("nodes") or ["Góc rộng", "Ánh sáng", "Khóa Logo", "60fps"]
            for idx_n, nd in enumerate(list(raw_nodes)[:4]):
                tr.append({"token": f"node:{nfc(nd).strip()}", "at_s": round(0.14 + idx_n * (8.0 / 60.0), 4)})
        elif template == "kt20_ar_floating_orange_nodes":
            for idx_n in range(4):
                tr.append({"token": f"ar_node_{idx_n + 1}", "at_s": round(0.06 + idx_n * 0.10, 4)})
        return tr
    if template in ("kt19_white_card_behind_orange_title", "kt21_white_dual_card_ribbon_swap"):
        l_lbl = nfc(props.get("lead_text") or ("Như bạn và tôi" if template == "kt19_white_card_behind_orange_title" else "cùng các nhà sáng tạo")).strip()
        h_lbl = nfc(props.get("hero_text") or props.get("main_text") or ("ĐÃ LÀM ĐIỀU NÀY" if template == "kt19_white_card_behind_orange_title" else "HỢP TÁC ĐỒNG BỘ")).strip()
        out_tr = [
            {"token": l_lbl, "at_s": round(float(props.get("lead_at_s", 0.04 if template == "kt19_white_card_behind_orange_title" else 0.14)), 4)},
            {"token": h_lbl, "at_s": round(float(props.get("hero_at_s", props.get("main_at_s", 0.14 if template == "kt19_white_card_behind_orange_title" else 0.08))), 4)},
        ]
        if template == "kt21_white_dual_card_ribbon_swap":
            out_tr.append({"token": "sync_icon_spin", "at_s": 0.16})
        return out_tr
    if template == "kt22_dark_glass_highlight_box":
        h_lbl = nfc(props.get("hero_text") or props.get("main_text") or "Hiệu ứng giữ chân").strip()
        b_txt = nfc(props.get("body_text") or props.get("sub_text") or "thực sự tạo khác biệt lớn ở ba giây đầu tiên").strip()
        b_words = b_txt.split() if b_txt else []
        _, b_times = _normalize_podcast_word_onsets(
            [],
            b_words,
            props.get("body_onsets") or props.get("syllable_onsets"),
            lead_start_s=float(props.get("body_at_s", 0.28)),
        )
        tr = [
            {"token": h_lbl, "at_s": 0.0},
            {"token": "amber_title_wipe", "at_s": round(float(props.get("wipe_start_frame", 12.0)) / 60.0, 4)},
        ]
        tr.extend({"token": w, "at_s": round(t, 4)} for w, t in zip(b_words, b_times))
        return tr
    if template == "kt23_3d_orbit_pills_dual_plane":
        raw_items = props.get("items") or ["Vị trí", "Diện tích", "mức giá"]
        items = [nfc(x).strip() for x in (raw_items.split(",") if isinstance(raw_items, str) else raw_items) if nfc(x).strip()] or ["Vị trí", "Diện tích", "mức giá"]
        step = 1.05
        return [{"token": lbl, "at_s": round(0.24 + idx_i * step, 4)} for idx_i, lbl in enumerate(items)]
    if template == "kt24_realestate_progress_and_checklist":
        m = nfc(props.get("mode") or "progress_bar").strip().lower()
        if m == "dual_checklist":
            raw_items = props.get("items") or [{"text": "LÀ NHÀ XÂY XONG"}, {"text": "TIỀN CHUẨN BỊ ĐỦ"}]
            tr = []
            for idx_c, it in enumerate(raw_items):
                lbl = nfc(it.get("text") if isinstance(it, dict) else it).strip()
                tr.append({"token": lbl, "at_s": round(0.14 + idx_c * float(props.get("stagger_s", 0.85)), 4)})
            lead = nfc(props.get("lead_text") or "").strip()
            if lead:
                tr.append({"token": lead, "at_s": round(float(props.get("lead_at_s", 1.85)), 4)})
            return tr
        return [
            {"token": nfc(props.get("kicker_text") or "Gần").strip(), "at_s": 0.05},
            {"token": nfc(props.get("bar_label") or "BÀN GIAO").strip(), "at_s": round(float(props.get("sweep_start_s", 0.14)), 4)},
            {"token": nfc(props.get("bottom_text") or "Quay lại mua").strip(), "at_s": round(float(props.get("bottom_at_s", 1.08)), 4)},
        ]
    if template == "kt25_25d_spatial_backdrop_elements":
        m = nfc(props.get("mode") or "floating_bills").strip().lower()
        tr = [{"token": f"backdrop:{m}", "at_s": 0.04}]
        if m == "isometric_houses":
            tr.append({"token": "scarcity_dim", "at_s": round(float(props.get("scarcity_dim_at_s", 0.95)), 4)})
        return tr
    if template == "kt26_3d_barchart_pill_shift":
        return [
            {"token": nfc(props.get("left_label") or "HÔM NAY").strip(), "at_s": 0.04},
            {"token": "pill_arc_shift", "at_s": round(float(props.get("phase2_at_s", 1.12)), 4)},
            {"token": f"{nfc(props.get('right_label') or 'NĂM SAU').strip()}_alert_x", "at_s": round(float(props.get("phase3_at_s", 2.28)), 4)},
        ]
    if template == "kt27_luxury_metallic_3d_hero":
        lts = _import_luxury_typo_shaders()
        shader_id = nfc(props.get("shader_id") or props.get("shader") or "horizon_gold_chrome").strip().lower()
        meta = lts.SHADER_META.get(shader_id, lts.SHADER_META["horizon_gold_chrome"])
        def_hero, def_sub, def_script = _KT27_DEFAULT_HERO_BY_SHADER.get(shader_id, ("Thích", "", ""))
        hero_lbl = nfc(props.get("hero_text") or props.get("main_text") or def_hero).strip()
        sub_lbl = nfc(props.get("sub_text") if props.get("sub_text") is not None else (props.get("lead_text") or def_sub)).strip()
        scr_lbl = nfc(props.get("script_text") if props.get("script_text") is not None else (props.get("accent_text") or def_script)).strip()
        sweep_start = float(meta["sweep_window_sec"][0])
        tr = [{"token": hero_lbl, "at_s": 0.04}]
        if sub_lbl:
            tr.append({"token": sub_lbl, "at_s": 0.12 if shader_id == "champagne_titanium_gold" else 0.06})
        tr.append({"token": f"shader_sweep:{shader_id}", "at_s": round(sweep_start, 4)})
        if scr_lbl:
            tr.append({"token": scr_lbl, "at_s": 0.26 if shader_id == "ruby_silver_script_lockup" else 0.14})
        return tr
    if template == "kt28_3d_icon_showcase_callout":
        a3d = _import_3d_assets_library()
        asset_id, _ = _extract_kt28_asset_and_params(props)
        meta = a3d.ASSET_META.get(asset_id, {})
        hero_t = float(meta.get("hero_time_sec", 1.25))
        return [
            {"token": f"3d_asset:{asset_id}", "at_s": 0.04},
            {"token": "hero_peak", "at_s": round(hero_t, 4)},
        ]
    if template in (
        "kt29_curved_crown_arc_and_split_halo",
        "kt30_chromatic_flash_word_stagger",
        "kt31_grapheme_caret_and_kerning_collapse",
        "kt32_liquid_glass_pill_and_bento_matrix",
        "kt33_framed_pip_chapter_and_bar_race",
        "kt34_shape_mask_transitions",
    ):
        raw_words = props.get("words")
        if isinstance(raw_words, list) and raw_words:
            tr: list[dict[str, Any]] = []
            for idx_w, w in enumerate(raw_words):
                if isinstance(w, dict) and nfc(w.get("word") or "").strip():
                    tr.append({"token": nfc(w["word"]).strip(), "at_s": round(float(w.get("start", idx_w * 0.18)), 4)})
            if tr:
                return tr
        return [{"token": f"{template}:{nfc(props.get('mode') or 'default').strip()}", "at_s": 0.04}]

    triggers: list[dict[str, Any]] = []
    if nfc(props.get("kicker") or props.get("setup_text") or props.get("left_text") or props.get("tag_text") or "").strip():
        lbl = nfc(props.get("kicker") or props.get("setup_text") or props.get("left_text") or props.get("tag_text")).strip()
        triggers.append({"token": lbl, "at_s": round(float(props.get("tag_at_s", props.get("kicker_at_s", 0.02))), 4)})

    main_lbl = nfc(props.get("right_text") or props.get("main_text") or "hero").strip()
    default_main_at = 0.0 if template == "kt15_clone_wall_3d_strobe_hook" else (0.06 if triggers else 0.03)
    main_at = float(props.get("turn_at_s", props.get("main_at_s", default_main_at)))
    triggers.append({"token": main_lbl, "at_s": round(main_at, 4)})

    if template == "kt09_strike_myth_laser_2phase":
        triggers.append({"token": "laser_slash", "at_s": round(float(props.get("slash_at_s", main_at + 0.24)), 4)})
    if template == "kt12_whisper_or_directional_echo" and nfc(props.get("mode", "whisper")).lower() in ("directional_echo", "echo"):
        triggers.append({"token": "ghost_echo", "at_s": round(float(props.get("echo_at_s", main_at + 0.12)), 4)})
    if nfc(props.get("accent_text") or props.get("line2_text") or "").strip():
        acc_lbl = nfc(props.get("accent_text") or props.get("line2_text")).strip()
        default_acc_delay = (9.0 / 60.0) if template == "kt13_zdepth_giant_editorial_sandwich" else 0.22
        triggers.append({"token": acc_lbl, "at_s": round(float(props.get("accent_at_s", main_at + default_acc_delay)), 4)})
    return triggers


def render_kinetic_typo_batch(
    jobs: Sequence[dict[str, Any]],
    *,
    concurrency: int | None = None,
    fps: int = 60,
    alpha_codec: str = "prores4444",
    device_scale_factor: float = 1.0,
    strip_meta: bool = True,
    quiet: bool = False,
    workspace_context: Any = None,
    work_dir: str | Path | None = None,
) -> list[dict[str, Any]]:
    """
    High-throughput `v7.1` parallel kinetic typography `.mov` renderer (`@60fps`).
    Renders `kt01..kt12` jobs in parallel across up to 4 Chrome Headless CDP tabs (v7.9.1: capped by `resolve_chrome_workers`),
    writes `<out_path>.typo_meta.json` sidecars, and returns full metadata/clip dicts (a job the engine failed: `ok: False`, `error`).
    """
    if not jobs:
        return []

    batch_specs: list[dict[str, Any]] = []
    meta_records: list[tuple[Path, dict[str, Any]]] = []

    for job in jobs:
        tpl = nfc(job["template"]).strip()
        if tpl not in TEMPLATE_DEFAULTS:
            raise ValueError(
                f"Unknown kinetic typography template '{tpl}'. Available: {', '.join(KINETIC_TYPO_TEMPLATES.keys())}"
            )
        props = normalize_props_nfc(job.get("props") or {})
        dropped = kt_dropped_text(tpl, props)  # v7.9.3: fail before Chrome instead of shipping a plate without its accent
        if any(d["field"] == "accent_text" for d in dropped) and not (job.get("allow_drop_accent") or props.get("allow_drop_accent")):
            raise ValueError(
                f"[v7.9.3 DROPPED_ACCENT_TEXT] '{tpl}' would not draw accent_text "
                f"{[d['text'] for d in dropped if d['field'] == 'accent_text']} ({job.get('out')}); pick a template that draws it "
                "or set allow_drop_accent: true on the job"
            )
        kt_spec = KINETIC_TYPO_TEMPLATES.get(
            tpl,
            {
                "layout_silhouette": "SIL_FEATHER_SWASH",
                "default_entrance_style": "player3_kiss_rise",
                "width": TEMPLATE_DEFAULTS[tpl]["width"],
                "height": TEMPLATE_DEFAULTS[tpl]["height"],
            },
        )
        out_path = Path(job["out"]).expanduser().resolve()
        if out_path.suffix.lower() != ".mov":
            raise ValueError(
                f"[v7.1 KINETIC_MOV_ONLY] Expected `.mov` output path for '{tpl}', got '{out_path}'."
            )

        job_fps = int(round(float(job.get("fps", fps or 60))))
        job_dur = job.get("duration_sec", job.get("duration", 1.8))
        job_frames = job.get("total_frames", job.get("frames"))
        if job_frames is None:
            job_frames = max(1, round(float(job_dur) * job_fps))

        explicit_h = job.get("height") or props.get("height")  # None = default height, grown to the content by the batch (kt01..kt12)
        w, h = _resolve_template_dimensions(
            tpl,
            props,
            width=job.get("width"),
            height=job.get("height"),
        )
        job_codec = nfc(job.get("alpha_codec") or job.get("alphaCodec") or alpha_codec)
        job_scale = float(job.get("device_scale_factor", job.get("scale", device_scale_factor)))

        batch_specs.append(
            {
                "template": tpl,
                "props": props,
                "out": str(out_path),
                "mode": "mov",
                "width": w,
                "height": int(explicit_h) if explicit_h else (h if tpl in _V80_PLUS_KT_TEMPLATES else None),
                "fps": job_fps,
                "total_frames": int(job_frames),
                "device_scale_factor": job_scale,
                "alpha_codec": job_codec,
            }
        )

        is_white_podcast_tpl = tpl in ("kt19_white_card_behind_orange_title", "kt21_white_dual_card_ribbon_swap")
        is_podcast_amber_tpl = tpl in (
            "kt17_podcast_amber_dual_caption",
            "kt18_podcast_concentric_orbit_radar",
            "kt19_white_card_behind_orange_title",
            "kt20_ar_floating_orange_nodes",
            "kt21_white_dual_card_ribbon_swap",
            "kt22_dark_glass_highlight_box",
        )
        theme_mode = (
            "light"
            if (is_white_podcast_tpl or nfc(props.get("theme", "dark")).strip().lower() == "light")
            else "dark"
        )
        raw_blend = nfc(
            job.get("blend_mode")
            or props.get("blend_mode")
            or kt_spec.get("default_blend_mode")
            or "normal"
        ).strip().lower()
        if raw_blend not in ("normal", "difference", "exclusion", "overlay_guarded", "screen"):
            raw_blend = "difference" if tpl == "kt14_luminance_blend_invert_kinetic" else "normal"

        is_whisper_clean = (
            tpl == "kt12_whisper_or_directional_echo"
            and nfc(props.get("mode", "whisper")).lower() == "whisper"
            and not (props.get("jewel_accent") or props.get("accent"))
        )
        is_pure_invert_kt14 = tpl == "kt14_luminance_blend_invert_kinetic" and raw_blend in ("difference", "exclusion")
        accent_hex = (
            "#FAFAFA"
            if is_pure_invert_kt14
            else (
                "#FF8418"
                if (is_podcast_amber_tpl and not (props.get("jewel_accent") or props.get("accent")))
                else (
                    ("#14171F" if theme_mode == "light" else "#FAFAFA")
                    if is_whisper_clean
                    else resolve_jewel_palette(props.get("jewel_accent") or props.get("accent") or "gold", theme=theme_mode)["hex"]
                )
            )
        )
        is_svg_arc = (
            tpl == "kt11_cranial_svg_arc_or_tilt"
            and nfc(props.get("mode", "svg_arc")).lower() == "svg_arc"
        )
        is_kt23_back = (
            tpl == "kt23_3d_orbit_pills_dual_plane"
            and nfc(props.get("plane", "front")).strip().lower() == "back"
        )
        is_kt28_backdrop = False
        if tpl == "kt28_3d_icon_showcase_callout":
            _a28_id, _a28_params = _extract_kt28_asset_and_params(props)
            if _a28_id == "isometric_villa_cube_3d" and nfc(_a28_params.get("mode", "single")).strip().lower() == "matrix_cascade":
                is_kt28_backdrop = True
        if tpl == "kt27_luxury_metallic_3d_hero" and not (props.get("jewel_accent") or props.get("accent")):
            _lts = _import_luxury_typo_shaders()
            _sid = nfc(props.get("shader_id") or props.get("shader") or "horizon_gold_chrome").strip().lower()
            _smeta = _lts.SHADER_META.get(_sid, {})
            _spal = _smeta.get("palette") or []
            if _spal:
                accent_hex = str(_spal[-1])
        default_rail = kt_spec.get("default_rail") or ("cranial_halo_rail" if is_svg_arc else "lower_chest_rail")
        default_z = (
            "behind_subject"
            if (is_kt23_back or is_kt28_backdrop)
            else (kt_spec.get("default_z_plane") or ("midground_behind_subject" if is_svg_arc else "foreground_over_subject"))
        )

        typo_meta = {
            "engine": "web_cinema_plate_engine_v8.0",
            "mode": "mov",
            "theme": theme_mode,
            "out": str(out_path),
            "fps": job_fps,
            "frames": int(job_frames),
            "duration_sec": round(int(job_frames) / max(1, job_fps), 4),
            "width": w,
            "height": h,
            "template": tpl,
            "layout_silhouette": nfc(
                job.get("layout_silhouette") or props.get("layout_silhouette") or kt_spec["layout_silhouette"]
            ),
            "entrance_style": nfc(
                job.get("entrance_style") or props.get("entrance_style") or kt_spec["default_entrance_style"]
            ),
            "recommended_blend_mode": raw_blend,
            "has_pill_badge": bool(nfc(props.get("badge_text") or props.get("pill_text") or "").strip()),
            "has_kicker": bool(nfc(props.get("kicker") or "").strip()),
            "plain_hero_text": _extract_plain_hero_text(tpl, props),
            "accent_hue_hex": accent_hex,
            "placement_rail": nfc(job.get("placement_rail") or props.get("placement_rail") or default_rail),
            "z_plane": nfc(job.get("z_plane") or props.get("z_plane") or default_z),
            "syllable_triggers": props.get("syllable_triggers") or _extract_syllable_triggers(tpl, props),
            "dropped_text": dropped,
        }
        if job.get("base_frame") and job.get("ink_bbox_screen"):  # v7.9.3: measured contrast for check_text_legibility
            typo_meta["contrast"] = text_contrast_ratio(job["base_frame"], job["ink_bbox_screen"],
                                                        "#14171F" if theme_mode == "light" else "#FAFAFA")
        meta_records.append((out_path, typo_meta))

    engine_results = render_web_plates_batch(
        batch_specs,
        concurrency=concurrency,
        alpha_codec=alpha_codec,
        strip_meta=strip_meta,
        quiet=quiet,
        workspace_context=workspace_context,
        work_dir=work_dir,
    )

    final_items: list[dict[str, Any]] = []
    for (out_path, typo_meta), eng_res in zip(meta_records, engine_results):
        meta_path = Path(f"{out_path}.typo_meta.json")
        combined = {
            **typo_meta,
            "height": int(eng_res.get("plate_height") or typo_meta["height"]),
            "codec": eng_res.get("codec", "prores_ks_4444_yuva444p10le"),
            "bytes": eng_res.get("bytes", 0),
            "elapsedMs": eng_res.get("elapsedMs", 0),
            "meta_path": str(meta_path),
            "ok": eng_res.get("ok", True) is not False,
        }
        if eng_res.get("ok") is False:
            combined["error"] = str(eng_res.get("error", ""))
        meta_path.write_text(json.dumps(combined, ensure_ascii=False, indent=2), encoding="utf-8")
        final_items.append(combined)

    return final_items


def render_kinetic_typo_mov(
    template: str,
    props: dict[str, Any] | None,
    out_path: str | Path,
    *,
    width: int | None = None,
    height: int | None = None,
    fps: int = 60,
    duration_sec: float = 1.8,
    total_frames: int | None = None,
    device_scale_factor: float = 1.0,
    alpha_codec: str = "prores4444",
    placement_rail: str | None = None,
    z_plane: str | None = None,
    entrance_style: str | None = None,
    strip_meta: bool = True,
    quiet: bool = False,
) -> dict[str, Any]:
    """Renders a single `60fps` kinetic typography `.mov` clip and writes `<out_path>.typo_meta.json`."""
    job: dict[str, Any] = {
        "template": template,
        "props": props or {},
        "out": str(out_path),
        "width": width,
        "height": height,
        "fps": fps,
        "duration_sec": duration_sec,
        "total_frames": total_frames,
        "device_scale_factor": device_scale_factor,
        "alpha_codec": alpha_codec,
    }
    if placement_rail is not None:
        job["placement_rail"] = placement_rail
    if z_plane is not None:
        job["z_plane"] = z_plane
    if entrance_style is not None:
        job["entrance_style"] = entrance_style

    return render_kinetic_typo_batch(
        [job],
        concurrency=1,
        fps=fps,
        alpha_codec=alpha_codec,
        device_scale_factor=device_scale_factor,
        strip_meta=strip_meta,
        quiet=quiet,
    )[0]


def render_dviet_typo_cluster_png(
    main_text: str,
    accent_text: str,
    out_path: str | Path,
    *,
    kicker: str = "",
    jewel_accent: str = "gold",
    accent_font: str = "playfair",
    swash_dropcap: bool = True,
    badge_text: str = "",
    width: int = 1080,
    height: int = 760,
    strip_meta: bool = True,
    allow_static_thumbnail: bool = False,
    **extra_props: Any,
) -> Path:
    """
    High-level helper for Video #10/#08/#14 @__dviet Feather=29 + Swash + Glow 2 PNG plate.
    Guarded in `v7.1`: only permitted when `allow_static_thumbnail=True` (for cover thumbnails).
    Timeline hero typography MUST use `render_kinetic_typo_mov` / `render_kinetic_typo_batch` (@60fps .mov).
    """
    if not allow_static_thumbnail:
        raise ValueError(
            "[v7.1 STATIC_HERO_PNG_STAMP VETO] Use render_kinetic_typo_mov / render_kinetic_typo_batch (@60fps .mov) instead of static PNG stamps."
        )
    props = {
        "kicker": kicker,
        "main_text": main_text,
        "accent_text": accent_text,
        "jewel_accent": jewel_accent,
        "accent_font": accent_font,
        "swash_dropcap": swash_dropcap,
        "badge_text": badge_text,
        **extra_props,
    }
    out = Path(out_path).expanduser().resolve()
    render_web_plate(
        "dviet_overlapping_feather_cluster",
        props,
        out,
        mode="still",
        width=width,
        height=height,
        strip_meta=strip_meta,
    )
    return out


def render_studio_card_mov(
    template: str,
    props: dict[str, Any] | None,
    out_path: str | Path,
    *,
    width: int = 1080,
    height: int = 1920,
    fps: int = 60,
    duration_sec: float = 2.0,
    total_frames: int | None = None,
    alpha_codec: str = "prores4444",
    strip_meta: bool = True,
) -> Path:
    """High-level helper rendering an animated transparent ProRes 4444 / qtrle `.mov` studio card."""
    out = Path(out_path).expanduser().resolve()
    render_web_plate(
        template,
        props or {},
        out,
        mode="mov",
        width=width,
        height=height,
        fps=fps,
        duration_sec=duration_sec,
        total_frames=total_frames,
        alpha_codec=alpha_codec,
        strip_meta=strip_meta,
    )
    return out


# ---------------------------------------------------------------------------
# Comprehensive `v7.1` `--self-test` Suite
# ---------------------------------------------------------------------------

def _verify_png_rgba(png_path: Path) -> dict[str, Any]:
    """Verifies PNG header/mode is RGBA and contains both transparent background & crisp opaque pixels."""
    raw = png_path.read_bytes()
    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        raise AssertionError(f"{png_path} is not a valid PNG")
    w = int.from_bytes(raw[16:20], "big")
    h = int.from_bytes(raw[20:24], "big")
    color_type = raw[25]
    if color_type != 6:
        raise AssertionError(f"{png_path} PNG color_type={color_type}, expected 6 (RGBA)")

    info: dict[str, Any] = {"width": w, "height": h, "color_type": "RGBA", "bytes": len(raw)}
    try:
        from PIL import Image
        with Image.open(png_path) as im:
            alpha = im.getchannel("A")
            amin, amax = alpha.getextrema()
            if amin > 5 or amax < 200:
                raise AssertionError(
                    f"{png_path} failed RGBA transparency check: alpha extrema=({amin}, {amax})"
                )
            info["alpha_extrema"] = [amin, amax]
    except ImportError:
        info["alpha_check"] = "not run: PIL not installed"
    return info


def _verify_prores4444_mov(mov_path: Path) -> dict[str, Any]:
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=codec_name,profile,pix_fmt,width,height,nb_frames,r_frame_rate",
            "-of",
            "json",
            str(mov_path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
        timeout=120,
    )
    streams = json.loads(proc.stdout).get("streams", [])
    if not streams:
        raise AssertionError(f"No video stream in {mov_path}")
    st = streams[0]
    if st.get("pix_fmt") not in ("yuva444p10le", "yuva444p12le", "argb"):
        raise AssertionError(
            f"Expected alpha pix_fmt yuva444p10le/12le/argb, got {st.get('pix_fmt')}"
        )
    return st


def run_self_test(out_dir: Path, concurrency: int | None = None) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Verify v7.1 STATIC_HERO_PNG_STAMP VETO guard + thumbnail opt-in
    veto_triggered = False
    try:
        render_dviet_typo_cluster_png(
            "CHUYỂN ĐỘNG",
            "Chuẩn Điện Ảnh",
            out_dir / "should_not_exist.png",
        )
    except ValueError as exc:
        if "STATIC_HERO_PNG_STAMP VETO" in str(exc):
            veto_triggered = True
        else:
            raise
    if not veto_triggered:
        raise AssertionError("render_dviet_typo_cluster_png failed to enforce STATIC_HERO_PNG_STAMP VETO!")

    thumb_png = render_dviet_typo_cluster_png(
        "ĐỘ SÂU ĐIỆN ẢNH",
        "Chạm Cảm Xúc Thật",
        out_dir / "00_thumbnail_dviet_cluster.png",
        badge_text="134/134 NFC: Ộ Ệ Ữ Ắ Ẳ",
        jewel_accent="gold",
        allow_static_thumbnail=True,
    )
    verified_pngs: dict[str, Any] = {thumb_png.name: _verify_png_rgba(thumb_png)}
    verified_movs: dict[str, Any] = {}

    # 2. Verify all 8 Studio Templates (including upgraded Polaroid bottom_note, Bento triggers, Isometric browser)
    batch_jobs: list[dict[str, Any]] = [
        {
            "template": "dviet_overlapping_feather_cluster",
            "out": str(out_dir / "01_dviet_overlapping_feather_cluster.png"),
            "mode": "still",
            "props": dict(FEATHER_CLUSTER_SELFTEST_PROPS),
        },
        {
            "template": "frosted_glass_bento_steps",
            "out": str(out_dir / "02_frosted_glass_bento_steps.png"),
            "mode": "still",
            "props": {
                "demo": True,
                "jewel_accent": "emerald",
                "card_triggers_s": [0.04, 0.30, 0.54],
                "bottom_note": "Chuẩn hóa ánh sáng & độ nét tự nhiên",
                "bottom_note_at_s": 1.15,
            },
        },
        {
            "template": "clinical_before_after_1_to_28",
            "out": str(out_dir / "03_clinical_before_after_1_to_28.png"),
            "mode": "still",
            "props": {"jewel_accent": "ice_cyan"},
        },
        {
            "template": "course_3d_matte_asset_box",
            "out": str(out_dir / "04_course_3d_matte_asset_box.png"),
            "mode": "still",
            "props": {"jewel_accent": "gold", "gobo_shadow": True},
        },
        {
            "template": "tactile_review_glass_scorecard",
            "out": str(out_dir / "05_tactile_review_glass_scorecard.png"),
            "mode": "still",
            "props": {"jewel_accent": "gold", "score": 9.4},
        },
        {
            "template": "isometric_3d_prompt_browser",
            "out": str(out_dir / "06_isometric_3d_prompt_browser.png"),
            "mode": "still",
            "props": {"jewel_accent": "emerald", "type_start_s": 0.08, "type_end_s": 1.6},
        },
        {
            "template": "skewed_3d_polaroid_trio",
            "out": str(out_dir / "07_skewed_3d_polaroid_trio.png"),
            "mode": "still",
            "props": {
                "demo": True,
                "jewel_accent": "gold",
                "card_triggers_s": [0.04, 0.30, 0.54],
                "bottom_note": "Giữ trọn kết cấu ánh sáng thật",
                "bottom_note_at_s": 1.35,
            },
        },
        {
            "template": "doctor_authority_lower_third",
            "out": str(out_dir / "08_doctor_authority_lower_third.png"),
            "mode": "still",
            "width": 1080,
            "height": 600,
            "props": {"jewel_accent": "ice_cyan"},
        },
        {
            "template": "frosted_glass_bento_steps",
            "out": str(out_dir / "09_frosted_glass_bento_steps_alpha.mov"),
            "mode": "mov",
            "width": 1080,
            "height": 1920,
            "fps": 60,
            "total_frames": 24,
            "props": {"demo": True, "jewel_accent": "emerald"},
        },
    ]

    render_results = render_web_plates_batch(batch_jobs, concurrency=concurrency, strip_meta=True)
    for res in render_results:
        p = Path(res["out"])
        if p.suffix.lower() == ".png":
            verified_pngs[p.name] = _verify_png_rgba(p)
        elif p.suffix.lower() == ".mov":
            verified_movs[p.name] = _verify_prores4444_mov(p)

    # 3. Verify ALL 12 v7.1 Kinetic Typography Templates (`kt01..kt12`) via `render_kinetic_typo_batch` @60fps concurrency=4
    kt_samples: list[tuple[str, dict[str, Any]]] = [
        ("kt01_kiss_editorial_2line", {"helper_text": "nhịp dựng mượt", "main_text": "chạm đúng cảm xúc", "jewel_accent": "gold"}),
        ("kt02_feather_swash_overlap", {"main_text": "độ sâu ánh sáng", "accent_text": "Chuẩn Điện Ảnh", "jewel_accent": "gold"}),
        ("kt03_per_word_nonlinear_bloom", {
            "word_triggers": [
                {"word": "cứ", "at_s": 0.02, "hue": "white"},
                {"word": "Camera", "at_s": 0.24, "hue": "gold", "italic": True, "scale": 1.08},
                {"word": "bật", "at_s": 0.12, "hue": "white"},
            ]
        }),
        ("kt04_ghost_to_focus_stack", {"setup_text": "tưởng chỉ cần nét căng", "main_text": "chiều sâu quang học", "jewel_accent": "ice_cyan"}),
        ("kt05_wall_spatial_counterpoint", {"mode": "left_right_counter", "left_text": "ánh sáng phẳng", "right_text": "tách khối thật", "jewel_accent": "crimson", "turn_at_s": 0.20}),
        ("kt06_bridge_anchor_live_swap", {
            "anchor_text": "giữ trọn",
            "swap_words": [
                {"text": "màu da thật", "at_s": 0.04, "hue": "gold"},
                {"text": "ánh mắt sống", "at_s": 0.28, "hue": "emerald", "italic": True},
            ],
        }),
        ("kt07_telescoping_char_rollout", {"main_text": "chữ việt ộ ệ ữ ắ ẳ", "accent_text": "Từng Ký Tự Mượt", "jewel_accent": "gold"}),
        ("kt08_mist_evaporation_reveal", {"main_text": "vùng sáng dịu", "accent_text": "Tan Nhẹ Như Sương", "keep_mist_tail": True, "jewel_accent": "ice_cyan"}),
        ("kt09_strike_myth_laser_2phase", {"main_text": "nhìn giả trân", "accent_text": "giữ chi tiết da thật", "jewel_accent": "emerald", "slash_at_s": 0.20}),
        ("kt10_cursor_bars_pillar_gate", {"main_text": "3 bước khóa ảnh", "jewel_accent": "emerald"}),
        ("kt11_cranial_svg_arc_or_tilt", {"mode": "svg_arc", "main_text": "vòng sáng điện ảnh tự nhiên", "jewel_accent": "gold"}),
        ("kt12_whisper_or_directional_echo", {"mode": "directional_echo", "main_text": "lặp lại", "accent_text": "đúng cấu trúc nhịp", "jewel_accent": "crimson", "echo_at_s": 0.12}),
        ("kt13_zdepth_giant_editorial_sandwich", {"main_text": "CHIỀU SÂU", "accent_text": "Chuẩn Điện Ảnh", "temple_gap_px": 160, "jewel_accent": "gold"}),
        ("kt14_luminance_blend_invert_kinetic", {"main_text": "TÁCH KHỐI THẬT", "tag_text": "01 // TƯƠNG PHẢN", "blend_mode": "difference"}),
        ("kt15_clone_wall_3d_strobe_hook", {"main_text": "PHÂN THÂN", "accent_text": "Nhịp Điện Ảnh", "wall_side": "right", "jewel_accent": "ice_cyan"}),
        ("kt16_shutter_polaroid_flash_finisher", {"caption_text": "Khoảnh Khắc Thật", "jewel_accent": "gold"}),
        ("kt23_3d_orbit_pills_dual_plane", {"items": ["Vị trí", "Diện tích", "mức giá"], "plane": "front"}),
        ("kt24_realestate_progress_and_checklist", {"mode": "progress_bar", "kicker_text": "Gần", "bar_label": "BÀN GIAO", "bottom_text": "Quay lại mua"}),
        ("kt25_25d_spatial_backdrop_elements", {"mode": "isometric_houses", "scarcity_dim_at_s": 0.95}),
        ("kt26_3d_barchart_pill_shift", {"left_label": "HÔM NAY", "right_label": "NĂM SAU", "pill_top": "Mong muốn", "pill_bottom": "Ngân sách"}),
        ("kt27_luxury_metallic_3d_hero", {"shader_id": "candy_red_3d_bevel", "hero_text": "Chờ", "z_plane": "front"}),
        ("kt28_3d_icon_showcase_callout", {"asset_id": "glossy_red_hourglass_3d", "z_plane": "front"}),
    ]

    kt_jobs = [
        {
            "template": tpl,
            "out": str(out_dir / f"kt_{idx + 1:02d}_{tpl}.mov"),
            "fps": 60,
            "total_frames": 36,
            "props": props,
        }
        for idx, (tpl, props) in enumerate(kt_samples)
    ]

    kt_results = render_kinetic_typo_batch(kt_jobs, concurrency=concurrency, fps=60, strip_meta=True)
    verified_kt_meta: dict[str, Any] = {}
    required_meta_keys = {
        "engine",
        "mode",
        "fps",
        "template",
        "layout_silhouette",
        "entrance_style",
        "has_pill_badge",
        "has_kicker",
        "plain_hero_text",
        "accent_hue_hex",
        "placement_rail",
        "z_plane",
        "syllable_triggers",
    }

    for item in kt_results:
        mov_p = Path(item["out"])
        meta_p = Path(item["meta_path"])
        if not meta_p.is_file():
            raise AssertionError(f"Missing sidecar metadata file: {meta_p}")
        loaded_meta = json.loads(meta_p.read_text(encoding="utf-8"))
        missing = required_meta_keys - set(loaded_meta.keys())
        if missing:
            raise AssertionError(f"{meta_p} missing required keys: {missing}")
        if loaded_meta["fps"] != 60 or loaded_meta["mode"] != "mov":
            raise AssertionError(f"Expected 60fps mov in {meta_p}, got {loaded_meta}")
        if loaded_meta["has_pill_badge"] is not False or loaded_meta["has_kicker"] is not False:
            raise AssertionError(f"Unexpected default pill/kicker on {meta_p}: {loaded_meta}")
        st_info = _verify_prores4444_mov(mov_p)
        verified_movs[mov_p.name] = st_info
        verified_kt_meta[mov_p.name] = {
            "layout_silhouette": loaded_meta["layout_silhouette"],
            "entrance_style": loaded_meta["entrance_style"],
            "plain_hero_text": loaded_meta["plain_hero_text"],
            "fps": loaded_meta["fps"],
        }

    # 4. v7.4.0 layout templates: screen_strip, card_916, profile_card (one PNG each)
    layout_report = render_layout_templates_self_test(out_dir)

    report = {
        "ok": True,
        "version": "7.4.0",
        "layout_templates_tested": sorted(layout_report["pngs"]),
        "layout_pngs": layout_report["pngs"],
        "static_png_veto_verified": True,
        "out_dir": str(out_dir),
        "png_count": len(verified_pngs),
        "mov_count": len(verified_movs),
        "kinetic_templates_tested": len(verified_kt_meta),
        "verified_pngs": verified_pngs,
        "verified_kinetic_typo": verified_kt_meta,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------

def _load_props_arg(raw_props: str | None) -> dict[str, Any]:
    if not raw_props:
        return {}
    s = raw_props.strip()
    if s.startswith("{"):
        return json.loads(s)
    cand = Path(s).expanduser()
    if cand.is_file():
        return json.loads(cand.read_text(encoding="utf-8"))
    return json.loads(s)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Universal Studio Director v11.0.0 — Web-Cinema Studio RGBA Plate & 60fps Kinetic Typography Builder"
    )
    parser.add_argument("--list", action="store_true",
                        help=f"List all {len(TEMPLATE_DEFAULTS)} built-in Studio & Kinetic Typography templates "
                             f"({len(TEMPLATE_DEFAULTS) - len(KINETIC_TYPO_TEMPLATES)} studio + {len(KINETIC_TYPO_TEMPLATES)} kinetic)")
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Verify static PNG veto, the Studio templates, and all 12 60fps Kinetic Typography templates",
    )
    parser.add_argument(
        "--out-dir",
        default=None,
        help="Target directory for --self-test (default: a new temp dir, printed at the end)",
    )
    parser.add_argument("--template", "-t", help="Template name (Studio card or kt01..kt12)")
    parser.add_argument("--props-json", "-p", help="JSON string or path to JSON props file")
    parser.add_argument("--out", "-o", help="Output .png or .mov file path")
    parser.add_argument("--mode", default="auto", choices=["auto", "still", "mov", "sequence"])
    parser.add_argument("--width", "-w", type=int, default=None)
    parser.add_argument("--height", type=int, default=None)
    parser.add_argument("--fps", type=int, default=None, help="FPS (defaults to 60 for kt01..kt12, 30/60 for studio plates)")
    parser.add_argument("--duration", type=float, default=1.8)
    parser.add_argument("--frames", type=int, default=None)
    parser.add_argument("--frame-idx", type=int, default=None)
    parser.add_argument("--scale", type=float, default=1.0)
    parser.add_argument("--alpha-codec", default="prores4444", choices=["prores4444", "qtrle"])
    parser.add_argument("--concurrency", "-c", type=int, default=None,
                        help="Chrome tabs for --self-test (default: 4, capped by env PFD_CHROME_WORKERS)")
    parser.add_argument("--no-strip", action="store_true", help="Skip strip_metadata pass")
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Self-test only: fill MISSING text props with built-in demo copy (otherwise a missing required prop raises ValueError)",
    )

    args = parser.parse_args(argv)

    if args.list:
        print(
            json.dumps(
                {
                    "templates": TEMPLATE_DEFAULTS,
                    "kinetic_typo_templates": KINETIC_TYPO_TEMPLATES,
                    "palettes": list(JEWEL_PALETTES.keys()),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    if args.self_test:
        out_dir = Path(args.out_dir) if args.out_dir else Path(tempfile.mkdtemp(prefix="pfd_web_plates_selftest_"))
        run_self_test(out_dir, concurrency=args.concurrency)
        print(f"self-test output: {out_dir}")
        return 0

    if not args.template or not args.out:
        parser.error("Provide --template and --out (or use --list / --self-test).")

    props = _load_props_arg(args.props_json)
    if args.demo:
        props = {**props, "demo": True}
    tpl_key = nfc(args.template).strip()
    out_ext = Path(args.out).suffix.lower()

    if tpl_key in KINETIC_TYPO_TEMPLATES and out_ext == ".mov" and args.mode in ("auto", "mov"):
        res = render_kinetic_typo_mov(
            template=tpl_key,
            props=props,
            out_path=args.out,
            width=args.width,
            height=args.height,
            fps=args.fps or 60,
            duration_sec=args.duration,
            total_frames=args.frames,
            device_scale_factor=args.scale,
            alpha_codec=args.alpha_codec,
            strip_meta=not args.no_strip,
        )
    else:
        res = render_web_plate(
            template=tpl_key,
            props=props,
            out_path=args.out,
            mode=args.mode,
            width=args.width,
            height=args.height,
            fps=args.fps,
            duration_sec=args.duration,
            total_frames=args.frames,
            frame_idx=args.frame_idx,
            device_scale_factor=args.scale,
            alpha_codec=args.alpha_codec,
            strip_meta=not args.no_strip,
        )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
