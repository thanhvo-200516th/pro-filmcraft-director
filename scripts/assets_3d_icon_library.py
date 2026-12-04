#!/usr/bin/env python3
"""
Pro FilmCraft Director v8.3.0 — Volumetric 3D Assets & 3D Icons Procedural Library
==================================================================================
100% self-contained, 100% offline procedural HTML5/SVG/CSS-3D asset library
implementing the 3-Point Studio Lighting Rig (Key 315deg warm-white softbox,
Fill 135deg cool slate lift, Rim/Edge kick + Contact AO) and 10 cinema-grade
volumetric 3D assets/icons driven deterministically at @2x 60fps via:

    window.__setFrame(frameIdx, totalFrames, fps)

Zero CSS @keyframes / transitions, zero external CDN/URLs, zero hardcoded user
home paths, and zero raw Unicode emoji. Drives `web_cinema_plate_engine.mjs`
in the same directory for transparent RGBA MOV (`qtrle` / `prores4444`) and
`@2x` PNG still captures.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path
from typing import Any, Callable

PROBE_TIMEOUT_S = 120  # fc-match / short probes
RENDER_TIMEOUT_S = 1800  # node / Playwright plate renders


# ==============================================================================
# CANONICAL CATALOG & METADATA
# ==============================================================================

ASSETS_3D_CATALOG: tuple[str, ...] = (
    "neon_hand_house_key",
    "gold_banknote_3d",
    "glossy_red_hourglass_3d",
    "metallic_house_icon_3d",
    "metallic_cash_stack_3d",
    "chrome_handshake_3d",
    "isometric_villa_cube_3d",
    "frosted_balance_scale_3d",
    "beveled_glass_clock_3d",
    "extruded_3d_pillar_chart",
)

ASSETS_3D_V95_NEW: tuple[str, ...] = (
    "neon_3d_map_pin_capsule",
    "neon_3d_amenity_badge_capsule",
    "floating_search_bar_ui_pill",
    "neon_rim_broll_polaroid_card",
    "glossy_gold_coin_orb",
    "studio_cinema_camera_3d",
    "skincare_serum_dropper_3d",
    "culinary_flame_cloche_3d",
)

ASSETS_3D_CATALOG_V95: tuple[str, ...] = ASSETS_3D_CATALOG + ASSETS_3D_V95_NEW

ASSET_META: dict[str, dict[str, Any]] = {
    "neon_hand_house_key": {
        "title": "Neon Hand + House & Key Charms",
        "width": 540,
        "height": 540,
        "default_duration_sec": 3.0,
        "hero_time_sec": 0.92,
        "category": "neon_lineart_3d",
        "description": (
            "Dual-layer neon bloom white hand holding a split ring with "
            "crimson-glass dangling key and house charms, Trim Paths draw-on, "
            "and multi-phase damped pendulum physics."
        ),
    },
    "gold_banknote_3d": {
        "title": "Extruded 3D Gold Bullion Banknote",
        "width": 600,
        "height": 400,
        "default_duration_sec": 3.0,
        "hero_time_sec": 1.15,
        "modes": ("single", "cascade"),
        "category": "metallic_bullion_3d",
        "description": (
            "CSS 3D perspective:920px 4-layer extruded gold-olive bullion USD "
            "banknote with guilloche border, baroque $ / 100 corners, sculpted "
            "portrait oval, 12-ray seals, and ry-coupled Lambert + foil sheen."
        ),
    },
    "glossy_red_hourglass_3d": {
        "title": "Glossy Candy-Red 3D Hourglass",
        "width": 480,
        "height": 560,
        "default_duration_sec": 3.0,
        "hero_time_sec": 1.15,
        "category": "sculpted_glass_3d",
        "description": (
            "Candy-red cylindrical glossy endcaps with white bevel rim, chrome "
            "side rods, blown-glass Fresnel bulbs, glowing falling sand stream "
            "and grains (0..2.2s), plus anticipation + 180deg easeOutBack flip."
        ),
    },
    "metallic_house_icon_3d": {
        "title": "Metallic Champagne-Gold House Socket",
        "width": 256,
        "height": 256,
        "default_duration_sec": 3.0,
        "hero_time_sec": 1.35,
        "category": "cad_socket_icon_3d",
        "description": (
            "Recessed dark metallic socket with 135deg champagne-gold rim catch, "
            "3-layer CAD beveled architectural house, -1.2px CNC edge catch, and "
            "sweeping diagonal specular sheen."
        ),
    },
    "metallic_cash_stack_3d": {
        "title": "Metallic Gold-Silver Cash Stack Socket",
        "width": 256,
        "height": 256,
        "default_duration_sec": 3.0,
        "hero_time_sec": 1.40,
        "category": "cad_socket_icon_3d",
        "description": (
            "Matching recessed dark metallic socket with 3-layer receding "
            "gold-silver banknote stack, notched corners, embossed oval medallion, "
            "staggered unfold, and dual-beam 45deg razor glint."
        ),
    },
    "chrome_handshake_3d": {
        "title": "7-Layer Sculpted Chrome Handshake",
        "width": 440,
        "height": 340,
        "default_duration_sec": 3.0,
        "hero_time_sec": 1.25,
        "category": "volumetric_sculpt_3d",
        "description": (
            "7-layer sculpted volumetric metallic/clay handshake with dark charcoal "
            "suit cuffs, white shirt peeks, silver cufflinks, crevice AO shadow, "
            "4 individually shaded knuckles, clasp entrance, and 3D rotateY bob."
        ),
    },
    "isometric_villa_cube_3d": {
        "title": "Isometric Emerald-Teal Luxury Villa",
        "width": 360,
        "height": 380,
        "matrix_width": 1080,
        "matrix_height": 1920,
        "default_duration_sec": 3.0,
        "hero_time_sec": 1.35,
        "modes": ("single", "matrix_cascade"),
        "category": "architectural_iso_3d",
        "description": (
            "True 30deg isometric 3-face shaded emerald-teal villa with gold "
            "architectural trim, warm-lit skewed windows, and velocity-driven "
            "vertical motion blur filter for cascade rush-in."
        ),
    },
    "frosted_balance_scale_3d": {
        "title": "Frosted Glass 3D Balance Scale Card",
        "width": 440,
        "height": 320,
        "default_duration_sec": 3.0,
        "hero_time_sec": 1.75,
        "variants": ("balanced_slate", "tilted_crimson"),
        "category": "frosted_glass_physics_3d",
        "description": (
            "Frosted glass card with feTurbulence grain, beveled border, center "
            "glow, diagonal reflection sweep, and rigid-body gravity-locked pans "
            "holding mini cash stack & mini house (0deg slate vs +12.5deg crimson)."
        ),
    },
    "beveled_glass_clock_3d": {
        "title": "Beveled Brushed-Metal Glass Clock",
        "width": 420,
        "height": 420,
        "default_duration_sec": 3.0,
        "hero_time_sec": 1.55,
        "category": "horology_glass_3d",
        "description": (
            "Brushed metallic 135deg outer bezel, 315deg inverted inner chamfer, "
            "recessed frosted dial, domed crystal crescent, 12 markers, 3D 2-tone "
            "tapered hands, accelerating time-lapse spin, and 4 ghost trails."
        ),
    },
    "extruded_3d_pillar_chart": {
        "title": "Volumetric 3D Pillar Chart + Parabolic Pills",
        "width": 640,
        "height": 560,
        "default_duration_sec": 3.0,
        "hero_time_sec": 2.35,
        "category": "dataviz_3d",
        "description": (
            "Two volumetric cylindrical 3D shaded columns (HOM NAY steel_blue vs "
            "NAM SAU zero-flicker crimson_alert), glossy 3D pills gliding in a "
            "parabolic arc & morphing to crimson, plus glowing 3D red X badge."
        ),
    },
    "neon_3d_map_pin_capsule": {
        "title": "Neon 3D Map Pin + Glass Gradient Capsule",
        "width": 460,
        "height": 480,
        "default_duration_sec": 3.0,
        "hero_time_sec": 1.25,
        "category": "location_neon_3d",
        "description": (
            "Glossy violet-purple 3D tear-drop map pin with 315deg studio specular "
            "crescent, pulsing ground ripple rings, and frosted glass gradient pill."
        ),
    },
    "neon_3d_amenity_badge_capsule": {
        "title": "Neon Emerald 3D Amenity Landmark Badge",
        "width": 460,
        "height": 480,
        "default_duration_sec": 3.0,
        "hero_time_sec": 1.25,
        "category": "amenity_neon_3d",
        "description": (
            "Emerald-green glowing 3D faceted landmark star shield medallion with "
            "orbiting sparkles and frosted glass caption capsule."
        ),
    },
    "floating_search_bar_ui_pill": {
        "title": "3D Floating iOS/Google Search Bar Pill",
        "width": 760,
        "height": 180,
        "default_duration_sec": 3.0,
        "hero_time_sec": 1.55,
        "category": "ui_pill_3d",
        "description": (
            "Crisp white 3D sculpted floating search pill with procedural vector "
            "magnifier & mic icons and deterministic Vietnamese grapheme typewriter."
        ),
    },
    "neon_rim_broll_polaroid_card": {
        "title": "Neon Rim-Lit 3D B-Roll Polaroid Frame",
        "width": 520,
        "height": 620,
        "default_duration_sec": 3.0,
        "hero_time_sec": 1.30,
        "category": "media_frame_3d",
        "description": (
            "Floating 3D tilted rounded Polaroid/media frame with animated dual-tone "
            "red-cyan or amber neon rim light and embedded image or studio art preview."
        ),
    },
    "glossy_gold_coin_orb": {
        "title": "Spinning 3D Glossy Metallic Gold Coin Orb",
        "width": 400,
        "height": 400,
        "default_duration_sec": 3.0,
        "hero_time_sec": 1.15,
        "category": "metallic_bullion_3d",
        "description": (
            "Spinning 3D extruded metallic gold coin orb with embossed star & currency "
            "relief, reeded edge depth, and angle-coupled specular foil sheen."
        ),
    },
    "studio_cinema_camera_3d": {
        "title": "Volumetric 3D Studio Cinema Camera & Optical Lens",
        "width": 520,
        "height": 440,
        "default_duration_sec": 3.0,
        "hero_time_sec": 1.35,
        "category": "media_studio_3d",
        "description": (
            "Volumetric anodized cinema camera with multi-coated optical glass lens "
            "rings, rotating focus barrel markings, and pulsing crimson REC tally."
        ),
    },
    "skincare_serum_dropper_3d": {
        "title": "Translucent Frosted-Glass Skincare Serum Dropper 3D",
        "width": 420,
        "height": 520,
        "default_duration_sec": 3.0,
        "hero_time_sec": 1.40,
        "category": "beauty_clinical_3d",
        "description": (
            "Frosted-glass apothecary pipette dropper with champagne-gold collar "
            "releasing a glowing amber-gold serum droplet with caustic highlight."
        ),
    },
    "culinary_flame_cloche_3d": {
        "title": "Warm-Copper Culinary Dining Cloche + Ember Steam 3D",
        "width": 480,
        "height": 460,
        "default_duration_sec": 3.0,
        "hero_time_sec": 1.50,
        "category": "culinary_fnb_3d",
        "description": (
            "Polished warm-copper fine-dining cloche lifting to reveal golden ember "
            "glow, translucent rising steam ribbons, and warm ambient sparks."
        ),
    },
}


# ==============================================================================
# SHARED 3-POINT STUDIO LIGHTING RIG & DETERMINISTIC MATH RUNTIME
# ==============================================================================

_SHARED_JS_MATH = r"""
const TAU = Math.PI * 2;
const DEG = Math.PI / 180;
function clamp(v, lo, hi) { return v < lo ? lo : (v > hi ? hi : v); }
function lerp(a, b, t) { return a + (b - a) * t; }
function smoothstep(e0, e1, x) {
  const t = clamp((x - e0) / Math.max(1e-6, e1 - e0), 0, 1);
  return t * t * (3 - 2 * t);
}
function easeOutCubic(t) {
  t = clamp(t, 0, 1);
  return 1 - Math.pow(1 - t, 3);
}
function easeInOutCubic(t) {
  t = clamp(t, 0, 1);
  return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
}
function easeOutExpo(t) {
  t = clamp(t, 0, 1);
  return t >= 1 ? 1 : 1 - Math.pow(2, -10 * t);
}
function easeOutBack(t, s = 1.55) {
  t = clamp(t, 0, 1);
  const c3 = s + 1;
  return 1 + c3 * Math.pow(t - 1, 3) + s * Math.pow(t - 1, 2);
}
function dampedPendulum(tau, amp, damp, omega, phase = 0) {
  if (tau <= 0) return 0;
  return amp * Math.exp(-damp * tau) * Math.sin(omega * tau + phase);
}
function resolveTime(frameIdx, totalFrames, fps, heroTime) {
  const safeFps = Math.max(1, Number(fps) || 60);
  if (!totalFrames || totalFrames <= 1) {
    return heroTime;
  }
  return Math.max(0, Number(frameIdx) || 0) / safeFps;
}
"""


_CACHED_FONT_CSS: str | None = None


def _get_offline_font_css() -> str:
    global _CACHED_FONT_CSS
    if _CACHED_FONT_CSS is not None:
        return _CACHED_FONT_CSS
    try:
        scripts_dir = str(Path(__file__).resolve().parent)
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        import font_vietnamese_guard as fvg

        _CACHED_FONT_CSS = fvg.build_offline_font_face_css()
    except Exception:
        _CACHED_FONT_CSS = ""
    return _CACHED_FONT_CSS


def _wrap_html_doc(
    *,
    title: str,
    width: int,
    height: int,
    body_html: str,
    extra_css: str,
    script_body: str,
    hero_time_sec: float,
) -> str:
    """Wrap an asset into a deterministic, 100% offline, transparent HTML plate."""
    font_css = _get_offline_font_css()
    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width={width}, height={height}, initial-scale=1.0" />
<title>{title}</title>
<style>
{font_css}
  * {{
    box-sizing: border-box;
    margin: 0;
    padding: 0;
    -webkit-font-smoothing: antialiased;
  }}
  html, body {{
    width: {width}px;
    height: {height}px;
    overflow: hidden;
    background: transparent;
    font-family: 'Be Vietnam Pro', 'Montserrat', 'Inter', 'DejaVu Sans', sans-serif;
  }}
  #stage {{
    position: relative;
    width: {width}px;
    height: {height}px;
    overflow: hidden;
    background: transparent;
  }}
  svg {{
    display: block;
    overflow: visible;
  }}
{extra_css}
</style>
</head>
<body>
<div id="stage">
{body_html}
</div>
<script>
(() => {{
{_SHARED_JS_MATH}
  const HERO_TIME = {hero_time_sec:.4f};
{script_body}
  window.__setFrame(0, 1, 60);
}})();
</script>
</body>
</html>
"""


def _esc_html(text: str) -> str:
    return (
        unicodedata.normalize("NFC", str(text))
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _star_polygon_points(
    cx: float,
    cy: float,
    outer_r: float,
    inner_r: float,
    rays: int = 12,
    start_deg: float = -90.0,
) -> str:
    pts: list[str] = []
    step = 360.0 / (rays * 2)
    for i in range(rays * 2):
        ang = math.radians(start_deg + i * step)
        r = outer_r if i % 2 == 0 else inner_r
        pts.append(f"{cx + r * math.cos(ang):.2f},{cy + r * math.sin(ang):.2f}")
    return " ".join(pts)


# ==============================================================================
# ASSET 1: neon_hand_house_key (540x540)
# ==============================================================================

def build_neon_hand_house_key(
    width: int = 540,
    height: int = 540,
    hero_time_sec: float = 0.92,
    **_kwargs: Any,
) -> str:
    """
    Dual-layer neon bloom (#FFFFFF hand + #FF8590->#FF2A3C->#D90429 dangling key
    & house charms with #FFE4E8 inner glass filament), Trim Paths stroke-dashoffset
    draw-on (0..0.55s), and damped pendulum swing physics (theta_ring, theta_key
    phase -0.35, theta_house phase +0.45).
    """
    body_html = """
  <svg id="scene" viewBox="0 0 540 540" width="540" height="540">
    <defs>
      <!-- Dual-layer White Neon Bloom -->
      <filter id="whiteBloom" x="-45%" y="-45%" width="190%" height="190%">
        <feGaussianBlur in="SourceGraphic" stdDeviation="10" result="bWide" />
        <feGaussianBlur in="SourceGraphic" stdDeviation="3.2" result="bTight" />
        <feColorMatrix in="bWide" type="matrix"
          values="1 0 0 0 0.15  0 1 0 0 0.25  0 0 1 0 0.45  0 0 0 0.65 0" result="bWideTint" />
        <feMerge>
          <feMergeNode in="bWideTint" />
          <feMergeNode in="bTight" />
          <feMergeNode in="SourceGraphic" />
        </feMerge>
      </filter>

      <!-- Dual-layer Crimson Neon Bloom -->
      <filter id="redBloom" x="-60%" y="-60%" width="220%" height="220%">
        <feGaussianBlur in="SourceGraphic" stdDeviation="15" result="rFar" />
        <feColorMatrix in="rFar" type="matrix"
          values="1.2 0 0 0 0.15  0 0.08 0 0 0  0 0 0.16 0 0  0 0 0 0.92 0" result="rFarCol" />
        <feGaussianBlur in="SourceGraphic" stdDeviation="5.5" result="rMid" />
        <feColorMatrix in="rMid" type="matrix"
          values="1.2 0 0 0 0.1  0 0.22 0 0 0  0 0 0.28 0 0  0 0 0 0.95 0" result="rMidCol" />
        <feMerge>
          <feMergeNode in="rFarCol" />
          <feMergeNode in="rMidCol" />
          <feMergeNode in="SourceGraphic" />
        </feMerge>
      </filter>

      <!-- Crimson Glass Tube Gradient (#FF8590 -> #FF2A3C -> #D90429) -->
      <linearGradient id="neonRedGrad" x1="15%" y1="5%" x2="85%" y2="95%">
        <stop offset="0%" stop-color="#FF8590" />
        <stop offset="48%" stop-color="#FF2A3C" />
        <stop offset="100%" stop-color="#D90429" />
      </linearGradient>

      <!-- Brushed Split-Ring Metallic Gradient -->
      <linearGradient id="ringChrome" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stop-color="#FFFFFF" />
        <stop offset="38%" stop-color="#CBD5E1" />
        <stop offset="72%" stop-color="#64748B" />
        <stop offset="100%" stop-color="#F8FAFC" />
      </linearGradient>

      <!-- Ambient Crimson Halo Behind Charms -->
      <radialGradient id="charmAmbientHalo" cx="50%" cy="52%" r="48%">
        <stop offset="0%" stop-color="#FF2A3C" stop-opacity="0.34" />
        <stop offset="55%" stop-color="#D90429" stop-opacity="0.14" />
        <stop offset="100%" stop-color="#D90429" stop-opacity="0" />
      </radialGradient>

      <!-- Subtle White Hand Ambient Halo -->
      <radialGradient id="handAmbientHalo" cx="52%" cy="46%" r="46%">
        <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.14" />
        <stop offset="65%" stop-color="#93C5FD" stop-opacity="0.04" />
        <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0" />
      </radialGradient>
    </defs>

    <!-- Soft ambient light pools -->
    <ellipse id="handGlowPool" cx="318" cy="140" rx="165" ry="110" fill="url(#handAmbientHalo)" />
    <ellipse id="redGlowPool" cx="212" cy="352" rx="158" ry="142" fill="url(#charmAmbientHalo)" />

    <!-- KEYCHAIN PENDULUM ASSEMBLY (Pivots from pinch point 212, 184) -->
    <g id="ringAssembly" transform="translate(212, 184)">
      <!-- Split Keyring -->
      <g id="ringGroup" filter="url(#whiteBloom)">
        <circle class="trim-ring" cx="0" cy="22" r="22" fill="none"
          stroke="url(#ringChrome)" stroke-width="5.2" pathLength="100"
          stroke-dasharray="100" stroke-dashoffset="0" stroke-linecap="round" />
        <circle class="trim-ring" cx="0" cy="22" r="18.2" fill="none"
          stroke="#FFFFFF" stroke-width="1.4" opacity="0.72" pathLength="100"
          stroke-dasharray="100" stroke-dashoffset="0" />
      </g>

      <!-- DANGLING KEY CHARM (phase -0.35, left-angled hang from -14, 40) -->
      <g id="keyPivot" transform="translate(-14, 40)">
        <g id="keyGroup" filter="url(#redBloom)">
          <!-- Jump link -->
          <path class="trim-key" d="M 0,0 L -14,22" fill="none"
            stroke="url(#neonRedGrad)" stroke-width="4.4" stroke-linecap="round"
            pathLength="100" stroke-dasharray="100" stroke-dashoffset="0" />
          <!-- Ornate Key Bow (outer circle + trefoil top) -->
          <path class="trim-key"
            d="M -14,22 C -34,15 -56,28 -61,48 C -66,68 -53,88 -33,93 C -13,98 7,85 12,65 C 17,45 6,28 -14,22 Z"
            fill="none" stroke="url(#neonRedGrad)" stroke-width="6.2"
            stroke-linecap="round" stroke-linejoin="round"
            pathLength="100" stroke-dasharray="100" stroke-dashoffset="0" />
          <!-- Key Bow Inner Cutout -->
          <circle class="trim-key" cx="-25" cy="57" r="14.5" fill="none"
            stroke="url(#neonRedGrad)" stroke-width="4.4"
            pathLength="100" stroke-dasharray="100" stroke-dashoffset="0" />
          <!-- Key Shaft + Collar + Two Precision Teeth -->
          <path class="trim-key"
            d="M -38,93 L -66,204 C -68,212 -62,218 -54,218 L -48,215 L -42,193 L -22,198 L -18,182 L -38,177 L -33,159 L -11,164 L -7,147 L -29,142 L -19,98"
            fill="none" stroke="url(#neonRedGrad)" stroke-width="6.0"
            stroke-linecap="round" stroke-linejoin="round"
            pathLength="100" stroke-dasharray="100" stroke-dashoffset="0" />
          <!-- Key Collar Accent -->
          <path class="trim-key" d="M -46,104 L -16,112" fill="none"
            stroke="url(#neonRedGrad)" stroke-width="4.6" stroke-linecap="round"
            pathLength="100" stroke-dasharray="100" stroke-dashoffset="0" />

          <!-- Inner Hot Glass Filament (#FFE4E8) -->
          <path class="trim-key"
            d="M -14,22 C -34,15 -56,28 -61,48 C -66,68 -53,88 -33,93 C -13,98 7,85 12,65 C 17,45 6,28 -14,22 Z"
            fill="none" stroke="#FFE4E8" stroke-width="1.9"
            stroke-linecap="round" stroke-linejoin="round"
            pathLength="100" stroke-dasharray="100" stroke-dashoffset="0" />
          <circle class="trim-key" cx="-25" cy="57" r="14.5" fill="none"
            stroke="#FFE4E8" stroke-width="1.4"
            pathLength="100" stroke-dasharray="100" stroke-dashoffset="0" />
          <path class="trim-key"
            d="M -38,93 L -66,204 C -68,212 -62,218 -54,218 L -48,215 L -42,193 L -22,198 L -18,182 L -38,177 L -33,159 L -11,164 L -7,147 L -29,142 L -19,98"
            fill="none" stroke="#FFE4E8" stroke-width="1.8"
            stroke-linecap="round" stroke-linejoin="round"
            pathLength="100" stroke-dasharray="100" stroke-dashoffset="0" />
        </g>
      </g>

      <!-- DANGLING HOUSE CHARM (phase +0.45, right-angled hang from +16, 40) -->
      <g id="housePivot" transform="translate(16, 40)">
        <g id="houseGroup" filter="url(#redBloom)">
          <!-- Chain link + Eyelet -->
          <path class="trim-house" d="M 0,0 L 22,26" fill="none"
            stroke="url(#neonRedGrad)" stroke-width="4.4" stroke-linecap="round"
            pathLength="100" stroke-dasharray="100" stroke-dashoffset="0" />
          <circle class="trim-house" cx="28" cy="34" r="9.5" fill="none"
            stroke="url(#neonRedGrad)" stroke-width="4.5"
            pathLength="100" stroke-dasharray="100" stroke-dashoffset="0" />
          <!-- Pitched Roof + Chimney -->
          <path class="trim-house"
            d="M -28,116 L 44,50 L 76,78 L 76,60 L 96,60 L 96,95 L 116,116"
            fill="none" stroke="url(#neonRedGrad)" stroke-width="6.4"
            stroke-linecap="round" stroke-linejoin="round"
            pathLength="100" stroke-dasharray="100" stroke-dashoffset="0" />
          <!-- House Walls & Floor -->
          <path class="trim-house"
            d="M -12,108 L -12,204 C -12,210 -7,215 -1,215 L 89,215 C 95,215 100,210 100,204 L 100,108"
            fill="none" stroke="url(#neonRedGrad)" stroke-width="6.2"
            stroke-linecap="round" stroke-linejoin="round"
            pathLength="100" stroke-dasharray="100" stroke-dashoffset="0" />
          <!-- Arched Front Door -->
          <path class="trim-house"
            d="M 27,214 L 27,165 C 27,154 36,146 44,146 C 52,146 61,154 61,165 L 61,214"
            fill="none" stroke="url(#neonRedGrad)" stroke-width="5.2"
            stroke-linecap="round" stroke-linejoin="round"
            pathLength="100" stroke-dasharray="100" stroke-dashoffset="0" />
          <!-- Upper Circular Attic Window + Twin Panes -->
          <circle class="trim-house" cx="44" cy="108" r="14" fill="none"
            stroke="url(#neonRedGrad)" stroke-width="4.6"
            pathLength="100" stroke-dasharray="100" stroke-dashoffset="0" />
          <path class="trim-house" d="M 32,108 L 56,108 M 44,96 L 44,120" fill="none"
            stroke="url(#neonRedGrad)" stroke-width="3.2" stroke-linecap="round"
            pathLength="100" stroke-dasharray="100" stroke-dashoffset="0" />

          <!-- Inner Hot Glass Filament (#FFE4E8) -->
          <path class="trim-house"
            d="M -28,116 L 44,50 L 76,78 L 76,60 L 96,60 L 96,95 L 116,116"
            fill="none" stroke="#FFE4E8" stroke-width="2.0"
            stroke-linecap="round" stroke-linejoin="round"
            pathLength="100" stroke-dasharray="100" stroke-dashoffset="0" />
          <path class="trim-house"
            d="M -12,108 L -12,204 C -12,210 -7,215 -1,215 L 89,215 C 95,215 100,210 100,204 L 100,108"
            fill="none" stroke="#FFE4E8" stroke-width="1.9"
            stroke-linecap="round" stroke-linejoin="round"
            pathLength="100" stroke-dasharray="100" stroke-dashoffset="0" />
          <path class="trim-house"
            d="M 27,214 L 27,165 C 27,154 36,146 44,146 C 52,146 61,154 61,165 L 61,214"
            fill="none" stroke="#FFE4E8" stroke-width="1.6"
            stroke-linecap="round" stroke-linejoin="round"
            pathLength="100" stroke-dasharray="100" stroke-dashoffset="0" />
          <circle class="trim-house" cx="44" cy="108" r="14" fill="none"
            stroke="#FFE4E8" stroke-width="1.5"
            pathLength="100" stroke-dasharray="100" stroke-dashoffset="0" />
        </g>
      </g>
    </g>

    <!-- STYLIZED NEON WHITE HAND (Pinching the keyring from right/top-right) -->
    <g id="handGroup" filter="url(#whiteBloom)">
      <!-- Sleeve / Wrist + Back of Hand + Index Finger reaching to pinch point -->
      <path class="trim-hand"
        d="M 488,108 L 402,90 C 370,83 336,80 302,88 L 238,108 C 216,116 196,136 189,158 C 185,172 195,186 211,184 L 254,168 C 274,160 296,154 316,156"
        fill="none" stroke="#FFFFFF" stroke-width="5.6"
        stroke-linecap="round" stroke-linejoin="round"
        pathLength="100" stroke-dasharray="100" stroke-dashoffset="0" />
      <!-- Thumb pinching cleanly beneath the ring -->
      <path class="trim-hand"
        d="M 212,184 C 216,197 232,202 248,195 L 288,176 C 306,168 328,167 348,176"
        fill="none" stroke="#FFFFFF" stroke-width="5.4"
        stroke-linecap="round" stroke-linejoin="round"
        pathLength="100" stroke-dasharray="100" stroke-dashoffset="0" />
      <!-- Curled Middle, Ring & Pinky Fingers + Lower Palm & Wrist -->
      <path class="trim-hand"
        d="M 282,181 C 282,204 298,215 316,208 C 325,204 333,195 339,185"
        fill="none" stroke="#FFFFFF" stroke-width="5.0"
        stroke-linecap="round" stroke-linejoin="round"
        pathLength="100" stroke-dasharray="100" stroke-dashoffset="0" />
      <path class="trim-hand"
        d="M 312,208 C 316,225 333,231 350,222 C 362,216 371,203 376,191"
        fill="none" stroke="#FFFFFF" stroke-width="4.8"
        stroke-linecap="round" stroke-linejoin="round"
        pathLength="100" stroke-dasharray="100" stroke-dashoffset="0" />
      <path class="trim-hand"
        d="M 346,223 C 354,238 374,240 392,229 L 424,209 C 446,196 468,193 492,198"
        fill="none" stroke="#FFFFFF" stroke-width="5.4"
        stroke-linecap="round" stroke-linejoin="round"
        pathLength="100" stroke-dasharray="100" stroke-dashoffset="0" />
      <!-- Subtle Cuff Bar -->
      <path class="trim-hand" d="M 480,96 L 484,210" fill="none"
        stroke="#E2F1FF" stroke-width="4.2" stroke-linecap="round" opacity="0.88"
        pathLength="100" stroke-dasharray="100" stroke-dashoffset="0" />
    </g>
  </svg>
"""

    script_body = """
  const handPaths = Array.from(document.querySelectorAll('.trim-hand'));
  const ringPaths = Array.from(document.querySelectorAll('.trim-ring'));
  const keyPaths = Array.from(document.querySelectorAll('.trim-key'));
  const housePaths = Array.from(document.querySelectorAll('.trim-house'));

  const handGroup = document.getElementById('handGroup');
  const ringAssembly = document.getElementById('ringAssembly');
  const keyPivot = document.getElementById('keyPivot');
  const housePivot = document.getElementById('housePivot');
  const redGlowPool = document.getElementById('redGlowPool');
  const handGlowPool = document.getElementById('handGlowPool');

  function setTrim(nodes, progress) {
    const p = clamp(progress, 0, 1);
    const offset = (1 - p) * 100;
    for (const n of nodes) {
      n.setAttribute('stroke-dashoffset', offset.toFixed(3));
      n.setAttribute('opacity', p < 0.02 ? '0' : '1');
    }
  }

  window.__setFrame = function(frameIdx, totalFrames, fps) {
    const t = resolveTime(frameIdx, totalFrames, fps, HERO_TIME);

    // 1. Trim Paths draw-on (0 .. 0.55s)
    const pHand = easeOutCubic(clamp(t / 0.34, 0, 1));
    const pRing = easeOutCubic(clamp((t - 0.16) / 0.18, 0, 1));
    const pCharms = easeOutCubic(clamp((t - 0.22) / 0.33, 0, 1));
    setTrim(handPaths, pHand);
    setTrim(ringPaths, pRing);
    setTrim(keyPaths, pCharms);
    setTrim(housePaths, pCharms);

    // Subtle hand float settle
    const handY = Math.sin(t * 2.4) * 3.2 + (1 - easeOutCubic(clamp(t / 0.4, 0, 1))) * -10;
    handGroup.setAttribute('transform', `translate(0, ${handY.toFixed(2)})`);

    // 2. Damped pendulum swing physics (tau starts at charm launch 0.22s)
    const tau = Math.max(0, t - 0.22);
    const thetaRing = dampedPendulum(tau, 12.0, 0.72, 4.6, 0.0) + Math.sin(t * 2.1) * 1.6;
    const thetaKey = 18.0 + dampedPendulum(tau, 20.0, 0.62, 5.1, -0.35) + Math.sin(t * 2.5 - 0.35) * 3.0;
    const thetaHouse = -12.0 + dampedPendulum(tau, 18.0, 0.66, 4.85, 0.45) + Math.sin(t * 2.3 + 0.45) * 2.6;

    ringAssembly.setAttribute(
      'transform',
      `translate(212, ${(184 + handY).toFixed(2)}) rotate(${thetaRing.toFixed(3)})`
    );
    keyPivot.setAttribute('transform', `translate(-14, 40) rotate(${thetaKey.toFixed(3)})`);
    housePivot.setAttribute('transform', `translate(16, 40) rotate(${thetaHouse.toFixed(3)})`);

    // 3. Subtle neon tube voltage shimmer
    const pulse = 0.90 + 0.10 * Math.sin(t * 7.8);
    redGlowPool.setAttribute('opacity', (pCharms * pulse).toFixed(3));
    handGlowPool.setAttribute('opacity', (pHand * (0.88 + 0.12 * pulse)).toFixed(3));
  };
"""

    return _wrap_html_doc(
        title="Neon Hand House Key 3D",
        width=width,
        height=height,
        body_html=body_html,
        extra_css="",
        script_body=script_body,
        hero_time_sec=hero_time_sec,
    )


# ==============================================================================
# ASSET 2: gold_banknote_3d (600x400, mode="single" | "cascade")
# ==============================================================================

def _banknote_svg_markup(uid: str, denomination: str = "100") -> str:
    seal_left = _star_polygon_points(96, 110, 26, 17, rays=12)
    seal_right = _star_polygon_points(364, 110, 26, 17, rays=12)
    # Guilloche wave path along top & bottom edges
    waves_top = " ".join(
        f"Q {36 + i * 16},{22 if i % 2 == 0 else 30} {44 + i * 16},26"
        for i in range(24)
    )
    waves_bot = " ".join(
        f"Q {36 + i * 16},{190 if i % 2 == 0 else 198} {44 + i * 16},194"
        for i in range(24)
    )
    denom_safe = _esc_html(denomination)
    return f"""
<svg viewBox="0 0 460 220" width="460" height="220">
  <defs>
    <linearGradient id="bg_{uid}" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#5C5124" />
      <stop offset="22%" stop-color="#9A883D" />
      <stop offset="48%" stop-color="#CBB75A" />
      <stop offset="62%" stop-color="#E4D27B" />
      <stop offset="82%" stop-color="#877631" />
      <stop offset="100%" stop-color="#443B18" />
    </linearGradient>
    <linearGradient id="frame_{uid}" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#FFF5C3" />
      <stop offset="35%" stop-color="#D4BE62" />
      <stop offset="70%" stop-color="#6B5C24" />
      <stop offset="100%" stop-color="#F2E295" />
    </linearGradient>
    <radialGradient id="oval_{uid}" cx="44%" cy="38%" r="58%">
      <stop offset="0%" stop-color="#F2E18E" />
      <stop offset="52%" stop-color="#9E8B3E" />
      <stop offset="100%" stop-color="#3E3514" />
    </radialGradient>
    <linearGradient id="bust_{uid}" x1="25%" y1="15%" x2="80%" y2="95%">
      <stop offset="0%" stop-color="#FFF7CE" />
      <stop offset="45%" stop-color="#C5AF52" />
      <stop offset="100%" stop-color="#382F11" />
    </linearGradient>
    <linearGradient id="seal_{uid}" x1="15%" y1="15%" x2="85%" y2="85%">
      <stop offset="0%" stop-color="#FFF3B8" />
      <stop offset="50%" stop-color="#B8A248" />
      <stop offset="100%" stop-color="#4A3F17" />
    </linearGradient>
  </defs>

  <!-- Bullion Plate Base -->
  <rect x="2" y="2" width="456" height="216" rx="14" fill="url(#bg_{uid})"
    stroke="url(#frame_{uid})" stroke-width="3.2" />

  <!-- Engraved Fine Guilloche Lattice Background -->
  <g stroke="#FFF3B8" stroke-opacity="0.16" stroke-width="0.9" fill="none">
    <ellipse cx="230" cy="110" rx="204" ry="86" />
    <ellipse cx="230" cy="110" rx="188" ry="76" />
    <ellipse cx="230" cy="110" rx="172" ry="66" />
    <ellipse cx="230" cy="110" rx="156" ry="56" />
    <line x1="24" y1="68" x2="436" y2="68" />
    <line x1="24" y1="152" x2="436" y2="152" />
  </g>

  <!-- Inner Double Guilloche Frame -->
  <rect x="14" y="14" width="432" height="192" rx="9" fill="none"
    stroke="#3B3212" stroke-width="4.5" opacity="0.65" />
  <rect x="14" y="14" width="432" height="192" rx="9" fill="none"
    stroke="url(#frame_{uid})" stroke-width="2.0" />
  <rect x="22" y="22" width="416" height="176" rx="6" fill="none"
    stroke="#F6E69D" stroke-width="1.0" stroke-dasharray="5 3" opacity="0.7" />

  <!-- Top & Bottom Guilloche Lace Waves -->
  <path d="M 28,26 {waves_top}" fill="none" stroke="#FFF4BE" stroke-width="1.2" opacity="0.55" />
  <path d="M 28,194 {waves_bot}" fill="none" stroke="#FFF4BE" stroke-width="1.2" opacity="0.55" />

  <!-- Baroque Corner Medallions ($ and 100) -->
  <g font-family="'Instrument Serif', 'DejaVu Serif', Georgia, serif" font-weight="700" text-anchor="middle">
    <!-- Top-Left 100 -->
    <rect x="24" y="24" width="76" height="36" rx="8" fill="#3B3212" fill-opacity="0.65"
      stroke="#F5E599" stroke-width="1.3" />
    <text x="62" y="50" font-size="27" fill="#332B0F" dx="1.5" dy="1.5">{denom_safe}</text>
    <text x="62" y="50" font-size="27" fill="#FFF4BF">{denom_safe}</text>

    <!-- Bottom-Right 100 -->
    <rect x="360" y="160" width="76" height="36" rx="8" fill="#3B3212" fill-opacity="0.65"
      stroke="#F5E599" stroke-width="1.3" />
    <text x="398" y="186" font-size="27" fill="#332B0F" dx="1.5" dy="1.5">{denom_safe}</text>
    <text x="398" y="186" font-size="27" fill="#FFF4BF">{denom_safe}</text>

    <!-- Top-Right $ -->
    <circle cx="412" cy="46" r="20" fill="#3B3212" fill-opacity="0.68"
      stroke="#F5E599" stroke-width="1.5" />
    <text x="412" y="55" font-size="28" fill="#FFF4BF">$</text>

    <!-- Bottom-Left $ -->
    <circle cx="48" cy="174" r="20" fill="#3B3212" fill-opacity="0.68"
      stroke="#F5E599" stroke-width="1.5" />
    <text x="48" y="183" font-size="28" fill="#FFF4BF">$</text>
  </g>

  <!-- Left & Right 12-Ray Treasury Seals -->
  <g>
    <polygon points="{seal_left}" fill="url(#seal_{uid})" stroke="#FFF3B8" stroke-width="1.0" />
    <circle cx="96" cy="110" r="14" fill="#3E3514" stroke="#F4E396" stroke-width="1.2" />
    <text x="96" y="117" text-anchor="middle" font-size="18" font-weight="700"
      font-family="'Instrument Serif', 'DejaVu Serif', Georgia, serif" fill="#FFF4BF">$</text>

    <polygon points="{seal_right}" fill="url(#seal_{uid})" stroke="#FFF3B8" stroke-width="1.0" />
    <circle cx="364" cy="110" r="14" fill="#3E3514" stroke="#F4E396" stroke-width="1.2" />
    <text x="364" y="116" text-anchor="middle" font-size="13" font-weight="800"
      font-family="'Montserrat', 'DejaVu Sans', sans-serif" fill="#FFF4BF">AU</text>
  </g>

  <!-- Sculpted Central Portrait Oval Medallion -->
  <g>
    <ellipse cx="230" cy="110" rx="68" ry="82" fill="#2F280E" opacity="0.65" />
    <ellipse cx="230" cy="110" rx="64" ry="77" fill="url(#oval_{uid})"
      stroke="url(#frame_{uid})" stroke-width="3.2" />
    <ellipse cx="230" cy="110" rx="56" ry="69" fill="none"
      stroke="#3B3212" stroke-width="1.6" stroke-dasharray="3 2" />
    <!-- Sculpted Classical Relief Bust Silhouette -->
    <path d="M 230,58 C 245,58 255,70 254,87 C 253,99 246,108 242,113
             L 246,122 C 263,128 274,142 277,162 C 263,173 247,178 230,178
             C 213,178 197,173 183,162 C 186,142 197,128 214,122
             L 218,113 C 214,108 207,99 206,87 C 205,70 215,58 230,58 Z"
      fill="url(#bust_{uid})" stroke="#FFF6CA" stroke-width="1.1" stroke-opacity="0.6" />
    <!-- Engraved Collar & Sculpted Cheekbone Highlight -->
    <path d="M 214,122 L 230,145 L 246,122" fill="none" stroke="#3D3413" stroke-width="2.2" />
    <path d="M 218,74 C 222,68 230,66 236,70" fill="none" stroke="#FFF9D6" stroke-width="1.8"
      stroke-linecap="round" opacity="0.72" />
  </g>

  <!-- Engraved Bullion Micro Banners -->
  <g font-family="'Montserrat', 'DejaVu Sans', sans-serif" font-weight="700"
     letter-spacing="2.4" text-anchor="middle" fill="#FFF3B8" opacity="0.88">
    <text x="230" y="38" font-size="9.2">RESERVE GOLD NOTE</text>
    <text x="230" y="188" font-size="9.2">ONE HUNDRED DOLLARS</text>
  </g>
</svg>
"""


def build_gold_banknote_3d(
    width: int = 600,
    height: int = 400,
    mode: str = "single",
    denomination: str = "100",
    hero_time_sec: float = 1.15,
    **_kwargs: Any,
) -> str:
    """
    CSS 3D perspective:920px 4-layer extruded gold-olive bullion USD banknote
    (#5C5124->#CBB75A->#443B18), guilloche border, $/100 baroque corners,
    sculpted portrait oval, 12-ray seals, Lambert diffuse + moving specular
    foil sheen coupled to ry rotation! Supports mode="single" | "cascade".
    """
    mode_norm = str(mode or "single").strip().lower()
    if mode_norm not in ("single", "cascade"):
        mode_norm = "single"

    count = 1 if mode_norm == "single" else 5
    bills_html_parts: list[str] = []
    for i in range(count):
        svg_front = _banknote_svg_markup(f"b{i}", denomination=denomination)
        bills_html_parts.append(
            f"""
    <div class="bill-shadow" id="shadow_{i}"></div>
    <div class="bill-rig" id="bill_{i}">
      <div class="bill-layer l3"></div>
      <div class="bill-layer l2"></div>
      <div class="bill-layer l1"></div>
      <div class="bill-layer l0" id="front_{i}">
        {svg_front}
        <div class="foil-sheen" id="sheen_{i}"></div>
      </div>
    </div>
"""
        )

    extra_css = f"""
  #scene3d {{
    position: relative;
    width: {width}px;
    height: {height}px;
    perspective: 920px;
    perspective-origin: 50% 48%;
  }}
  .bill-rig {{
    position: absolute;
    left: 50%;
    top: 50%;
    width: 460px;
    height: 220px;
    margin-left: -230px;
    margin-top: -110px;
    transform-style: preserve-3d;
    will-change: transform;
  }}
  .bill-layer {{
    position: absolute;
    inset: 0;
    border-radius: 14px;
    backface-visibility: visible;
  }}
  .bill-layer.l3 {{
    transform: translateZ(-9px);
    background: linear-gradient(135deg, #2D260F, #594D20, #251F0B);
    border: 2px solid #75652C;
  }}
  .bill-layer.l2 {{
    transform: translateZ(-6px);
    background: linear-gradient(135deg, #433917, #7B6B2E, #322B11);
    border: 2px solid #96833A;
  }}
  .bill-layer.l1 {{
    transform: translateZ(-3px);
    background: linear-gradient(135deg, #5C5124, #A69244, #443B18);
    border: 2px solid #CBB75A;
  }}
  .bill-layer.l0 {{
    transform: translateZ(0px);
    overflow: hidden;
    box-shadow:
      0 0 0 1px rgba(255, 245, 195, 0.55) inset,
      0 18px 34px rgba(0, 0, 0, 0.45);
  }}
  .foil-sheen {{
    position: absolute;
    inset: -35% -60%;
    pointer-events: none;
    background: linear-gradient(
      112deg,
      rgba(255, 255, 255, 0) 32%,
      rgba(255, 246, 195, 0.22) 45%,
      rgba(255, 255, 240, 0.54) 50%,
      rgba(255, 236, 158, 0.22) 55%,
      rgba(255, 255, 255, 0) 68%
    );
    mix-blend-mode: screen;
  }}
  .bill-shadow {{
    position: absolute;
    left: 50%;
    top: 50%;
    width: 390px;
    height: 76px;
    margin-left: -195px;
    margin-top: 98px;
    border-radius: 50%;
    background: radial-gradient(ellipse at center, rgba(10, 8, 2, 0.58) 0%, rgba(10, 8, 2, 0) 72%);
    filter: blur(10px);
  }}
"""

    body_html = f"""
  <div id="scene3d">
    {''.join(bills_html_parts)}
  </div>
"""

    script_body = f"""
  const MODE = {json.dumps(mode_norm)};
  const COUNT = {count};
  const bills = [];
  for (let i = 0; i < COUNT; i++) {{
    bills.push({{
      rig: document.getElementById(`bill_${{i}}`),
      front: document.getElementById(`front_${{i}}`),
      sheen: document.getElementById(`sheen_${{i}}`),
      shadow: document.getElementById(`shadow_${{i}}`),
    }});
  }}

  const CASCADE_SPECS = [
    {{ x0: -175, y0: -92, z0: -130, sc: 0.48, rx0: 26, ry0: -34, rz0: -22, ph: 0.0, spd: 1.5, blur: 1.1 }},
    {{ x0:  178, y0: -78, z0:  -95, sc: 0.54, rx0: -18, ry0:  32, rz0:  18, ph: 1.2, spd: 1.8, blur: 0.7 }},
    {{ x0: -158, y0:  88, z0:  -55, sc: 0.60, rx0:  16, ry0:  24, rz0:  14, ph: 2.3, spd: 1.6, blur: 0.4 }},
    {{ x0:  155, y0:  84, z0:  -30, sc: 0.64, rx0: -14, ry0: -26, rz0: -15, ph: 3.1, spd: 1.4, blur: 0.2 }},
    {{ x0:    0, y0:   2, z0:   45, sc: 0.78, rx0:  15, ry0: -22, rz0:  -7, ph: 0.6, spd: 1.2, blur: 0.0 }},
  ];

  function applyBillTransform(item, tx, ty, tz, sc, rx, ry, rz, extraBlur, opacity) {{
    item.rig.style.opacity = opacity.toFixed(3);
    item.rig.style.transform =
      `translate3d(${{tx.toFixed(2)}}px, ${{ty.toFixed(2)}}px, ${{tz.toFixed(2)}}px) ` +
      `scale(${{sc.toFixed(4)}}) ` +
      `rotateX(${{rx.toFixed(2)}}deg) rotateY(${{ry.toFixed(2)}}deg) rotateZ(${{rz.toFixed(2)}}deg)`;

    // Lambert diffuse term coupled to surface normal vs studio key light (315deg)
    const ryRad = ry * DEG;
    const rxRad = rx * DEG;
    const diffuse = clamp(
      0.74 + 0.36 * Math.cos(ryRad - 0.32) * Math.cos(rxRad * 0.6),
      0.58,
      1.18
    );
    const blurCss = extraBlur > 0.05 ? ` blur(${{extraBlur.toFixed(2)}}px)` : '';
    item.front.style.filter = `brightness(${{diffuse.toFixed(3)}}) contrast(1.06)${{blurCss}}`;

    // Specular foil sheen position mathematically coupled to ry rotation
    const sheenX = clamp(ry * 5.2 + rx * 1.4, -220, 220);
    const sheenOp = clamp(0.42 + 0.52 * Math.cos(ryRad * 1.6), 0.22, 0.96);
    item.sheen.style.transform = `translateX(${{sheenX.toFixed(2)}}px)`;
    item.sheen.style.opacity = sheenOp.toFixed(3);

    if (item.shadow) {{
      if (MODE === 'single') {{
        item.shadow.style.opacity = (0.72 * opacity).toFixed(3);
        item.shadow.style.transform =
          `translateX(${{(tx * 0.6).toFixed(2)}}px) scaleX(${{(0.92 + 0.08 * Math.cos(ryRad)).toFixed(3)}})`;
      }} else {{
        item.shadow.style.opacity = '0';
      }}
    }}
  }}

  window.__setFrame = function(frameIdx, totalFrames, fps) {{
    const t = resolveTime(frameIdx, totalFrames, fps, HERO_TIME);
    const pIn = easeOutBack(clamp(t / 0.48, 0, 1), 1.2);

    if (MODE === 'single') {{
      const rx = 14 + Math.sin(t * 1.9 + 0.4) * 7.5;
      const ry = Math.sin(t * 2.15 - 0.35) * 28.0;
      const rz = -7.5 + Math.cos(t * 1.5) * 5.0;
      const ty = Math.sin(t * 2.4) * 9.0 + (1 - pIn) * 32;
      const sc = lerp(0.84, 0.94, clamp(pIn, 0, 1.15));
      applyBillTransform(bills[0], 0, ty, 20, sc, rx, ry, rz, 0, clamp(t / 0.2, 0, 1));
    }} else {{
      for (let i = 0; i < COUNT; i++) {{
        const s = CASCADE_SPECS[i];
        const stagger = easeOutCubic(clamp((t - i * 0.07) / 0.45, 0, 1));
        const tx = s.x0 + Math.sin(t * s.spd + s.ph) * 14;
        const ty = s.y0 + Math.cos(t * (s.spd * 0.85) + s.ph) * 12 + (1 - stagger) * -45;
        const rx = s.rx0 + Math.sin(t * 2.0 + s.ph) * 10;
        const ry = s.ry0 + Math.sin(t * 2.25 + s.ph) * 26;
        const rz = s.rz0 + Math.cos(t * 1.6 + s.ph) * 7;
        applyBillTransform(bills[i], tx, ty, s.z0, s.sc * lerp(0.85, 1.0, stagger), rx, ry, rz, s.blur, stagger);
      }}
    }}
  }};
"""

    return _wrap_html_doc(
        title=f"Gold Banknote 3D ({mode_norm})",
        width=width,
        height=height,
        body_html=body_html,
        extra_css=extra_css,
        script_body=script_body,
        hero_time_sec=hero_time_sec,
    )


# ==============================================================================
# ASSET 3: glossy_red_hourglass_3d (480x560)
# ==============================================================================

def build_glossy_red_hourglass_3d(
    width: int = 480,
    height: int = 560,
    hero_time_sec: float = 1.15,
    **_kwargs: Any,
) -> str:
    """
    Candy-red cylindrical glossy endcaps (#52040C->#F82839->#FF7A85->#3D0208) +
    white top bevel highlights, chrome side rods, blown-glass Fresnel bulbs with
    curved white specular highlights, glowing falling sand stream + grains
    (0..2.2s), and anticipation + 180deg easeOutBack smooth flip (2.2..3.0s).
    """
    grains_markup = "\n".join(
        f'          <circle id="grain_{i}" cx="240" cy="290" r="{1.5 + (i % 3) * 0.65:.2f}" '
        f'fill="#FFFBEB" opacity="0.95" />'
        for i in range(18)
    )

    body_html = f"""
  <svg id="scene" viewBox="0 0 480 560" width="480" height="560">
    <defs>
      <!-- Studio Soft Drop Shadow -->
      <filter id="hgShadow" x="-25%" y="-25%" width="150%" height="150%">
        <feDropShadow dx="0" dy="18" stdDeviation="16" flood-color="#1A0205" flood-opacity="0.58" />
      </filter>

      <!-- Sand Glow -->
      <filter id="sandGlow" x="-40%" y="-40%" width="180%" height="180%">
        <feGaussianBlur stdDeviation="4.5" result="sg" />
        <feMerge>
          <feMergeNode in="sg" />
          <feMergeNode in="SourceGraphic" />
        </feMerge>
      </filter>

      <!-- Candy-Red Cylindrical Glossy Endcap Gradient (#52040C -> #F82839 -> #FF7A85 -> #3D0208) -->
      <linearGradient id="candyRedCyl" x1="0%" y1="50%" x2="100%" y2="50%">
        <stop offset="0%" stop-color="#52040C" />
        <stop offset="16%" stop-color="#C40D1E" />
        <stop offset="32%" stop-color="#F82839" />
        <stop offset="44%" stop-color="#FF7A85" />
        <stop offset="52%" stop-color="#FFB3BA" />
        <stop offset="62%" stop-color="#F82839" />
        <stop offset="84%" stop-color="#9E0816" />
        <stop offset="100%" stop-color="#3D0208" />
      </linearGradient>

      <!-- Red Cap Top Elliptical Bevel -->
      <linearGradient id="candyRedTop" x1="15%" y1="0%" x2="85%" y2="100%">
        <stop offset="0%" stop-color="#FF9EA7" />
        <stop offset="35%" stop-color="#F82839" />
        <stop offset="78%" stop-color="#A60A19" />
        <stop offset="100%" stop-color="#4A030A" />
      </linearGradient>

      <!-- Turned Chrome Side Rod Gradient -->
      <linearGradient id="chromeRod" x1="0%" y1="50%" x2="100%" y2="50%">
        <stop offset="0%" stop-color="#1E293B" />
        <stop offset="28%" stop-color="#94A3B8" />
        <stop offset="48%" stop-color="#FFFFFF" />
        <stop offset="68%" stop-color="#CBD5E1" />
        <stop offset="100%" stop-color="#1E293B" />
      </linearGradient>

      <!-- Blown-Glass Fresnel Fill -->
      <linearGradient id="glassFresnel" x1="0%" y1="50%" x2="100%" y2="50%">
        <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.46" />
        <stop offset="14%" stop-color="#E2E8F0" stop-opacity="0.18" />
        <stop offset="50%" stop-color="#0F172A" stop-opacity="0.16" />
        <stop offset="84%" stop-color="#FFE4E8" stop-opacity="0.22" />
        <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0.52" />
      </linearGradient>

      <!-- Golden Luminous Sand Gradient -->
      <linearGradient id="sandGold" x1="18%" y1="0%" x2="82%" y2="100%">
        <stop offset="0%" stop-color="#FFFBEB" />
        <stop offset="32%" stop-color="#FDE047" />
        <stop offset="70%" stop-color="#F59E0B" />
        <stop offset="100%" stop-color="#B45309" />
      </linearGradient>

      <!-- Curved Glass Specular Ribbon -->
      <linearGradient id="glassSpec" x1="0%" y1="0%" x2="0%" y2="100%">
        <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.92" />
        <stop offset="55%" stop-color="#FFFFFF" stop-opacity="0.38" />
        <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0.06" />
      </linearGradient>

      <!-- Clip Paths for Top & Bottom Glass Bulbs -->
      <clipPath id="clipTopBulb">
        <path d="M 164,126 L 316,126 C 316,204 268,246 247,276 L 233,276 C 212,246 164,204 164,126 Z" />
      </clipPath>
      <clipPath id="clipBotBulb">
        <path d="M 233,284 L 247,284 C 268,314 316,356 316,434 L 164,434 C 164,356 212,314 233,284 Z" />
      </clipPath>

      <!-- Ambient Crimson Glow behind Hourglass -->
      <radialGradient id="hgHalo" cx="50%" cy="50%" r="48%">
        <stop offset="0%" stop-color="#F82839" stop-opacity="0.28" />
        <stop offset="60%" stop-color="#9E0816" stop-opacity="0.08" />
        <stop offset="100%" stop-color="#3D0208" stop-opacity="0" />
      </radialGradient>
    </defs>

    <ellipse cx="240" cy="285" rx="165" ry="210" fill="url(#hgHalo)" />

    <g id="hgRoot" transform="translate(240, 280)" filter="url(#hgShadow)">
      <g transform="translate(-240, -280)">

        <!-- CHROME SIDE RODS (Left & Right) -->
        <g>
          <rect x="134" y="114" width="12" height="332" rx="5" fill="url(#chromeRod)" />
          <rect x="334" y="114" width="12" height="332" rx="5" fill="url(#chromeRod)" />
          <!-- Chrome Rod Collars -->
          <rect x="130" y="118" width="20" height="10" rx="4" fill="url(#chromeRod)" />
          <rect x="330" y="118" width="20" height="10" rx="4" fill="url(#chromeRod)" />
          <rect x="130" y="432" width="20" height="10" rx="4" fill="url(#chromeRod)" />
          <rect x="330" y="432" width="20" height="10" rx="4" fill="url(#chromeRod)" />
        </g>

        <!-- BLOWN-GLASS BULB INTERIOR BASE -->
        <path d="M 160,122 L 320,122 C 320,206 270,248 249,280 C 270,312 320,354 320,438
                 L 160,438 C 160,354 210,312 231,280 C 210,248 160,206 160,122 Z"
          fill="url(#glassFresnel)" stroke="rgba(255,255,255,0.45)" stroke-width="2.2" />

        <!-- TOP SAND VOLUME (clipped to upper bulb) -->
        <g clip-path="url(#clipTopBulb)">
          <path id="topSandPath" d="M 150,170 Q 240,185 330,170 L 330,285 L 150,285 Z"
            fill="url(#sandGold)" />
          <!-- Top Sand Concave Surface Specular -->
          <ellipse id="topSandRim" cx="240" cy="176" rx="68" ry="8"
            fill="#FFFBEB" opacity="0.65" />
        </g>

        <!-- FALLING LUMINOUS SAND STREAM & GRAINS -->
        <g id="sandStreamGroup" filter="url(#sandGlow)">
          <line id="sandCore" x1="240" y1="276" x2="240" y2="395"
            stroke="#FFFBEB" stroke-width="3.4" stroke-linecap="round" opacity="0.92" />
          <line id="sandAura" x1="240" y1="276" x2="240" y2="395"
            stroke="#FDE047" stroke-width="6.5" stroke-linecap="round" opacity="0.48" />
{grains_markup}
        </g>

        <!-- BOTTOM SAND MOUND (clipped to lower bulb) -->
        <g clip-path="url(#clipBotBulb)">
          <path id="botSandPath" d="M 150,436 L 240,382 L 330,436 Z"
            fill="url(#sandGold)" />
          <ellipse id="botSandGlow" cx="240" cy="390" rx="22" ry="7"
            fill="#FFFBEB" opacity="0.72" />
        </g>

        <!-- BLOWN-GLASS FRESNEL RIM & CURVED SPECULAR HIGHLIGHTS -->
        <g pointer-events="none">
          <!-- Outer Glass Fresnel Edge Highlight -->
          <path d="M 162,124 L 318,124 C 318,205 269,247 248,280 C 269,313 318,355 318,436
                   L 162,436 C 162,355 211,313 232,280 C 211,247 162,205 162,124 Z"
            fill="none" stroke="rgba(255,255,255,0.68)" stroke-width="2.4" />
          <!-- Left Upper Curved Specular Glass Ribbon -->
          <path d="M 176,138 C 178,192 204,228 228,258 C 214,228 194,192 191,138 Z"
            fill="url(#glassSpec)" opacity="0.88" />
          <!-- Left Lower Curved Specular Glass Ribbon -->
          <path d="M 225,302 C 202,332 178,368 176,422 L 191,422 C 194,370 214,334 228,304 Z"
            fill="url(#glassSpec)" opacity="0.76" />
          <!-- Right Rim Counter-Highlight -->
          <path d="M 304,142 C 302,190 282,224 258,255"
            fill="none" stroke="#FFE4E8" stroke-width="3.2" stroke-linecap="round" opacity="0.52" />
          <path d="M 258,305 C 282,336 302,370 304,418"
            fill="none" stroke="#FFE4E8" stroke-width="3.2" stroke-linecap="round" opacity="0.46" />
          <!-- Waist Pinch Glass Spark -->
          <ellipse cx="236" cy="280" rx="3.2" ry="7.5" fill="#FFFFFF" opacity="0.78" />
        </g>

        <!-- TOP CANDY-RED CYLINDRICAL GLOSSY ENDCAP -->
        <g>
          <!-- Chrome Seating Collar -->
          <rect x="150" y="114" width="180" height="12" rx="6" fill="url(#chromeRod)" />
          <!-- Cylindrical Glossy Red Body -->
          <path d="M 114,82 L 366,82 L 366,112 C 366,120 310,126 240,126 C 170,126 114,120 114,112 Z"
            fill="url(#candyRedCyl)" />
          <!-- Sculpted Top Cap Elliptical Face -->
          <ellipse cx="240" cy="82" rx="126" ry="15" fill="url(#candyRedTop)"
            stroke="#FFC2C8" stroke-width="2.0" />
          <!-- Crisp White Top Bevel Highlight Arc -->
          <path d="M 126,80 C 158,69 242,67 328,74" fill="none"
            stroke="#FFFFFF" stroke-width="3.4" stroke-linecap="round" opacity="0.88" />
          <!-- Glossy Vertical Specular Catch on Red Rim -->
          <rect x="218" y="92" width="22" height="28" rx="9" fill="#FFFFFF" opacity="0.34" />
        </g>

        <!-- BOTTOM CANDY-RED CYLINDRICAL GLOSSY ENDCAP -->
        <g>
          <!-- Chrome Seating Collar -->
          <rect x="150" y="434" width="180" height="12" rx="6" fill="url(#chromeRod)" />
          <!-- Cylindrical Glossy Red Body -->
          <path d="M 114,444 L 366,444 L 366,474 C 366,483 310,490 240,490 C 170,490 114,483 114,474 Z"
            fill="url(#candyRedCyl)" />
          <!-- Top Surface of Bottom Endcap -->
          <ellipse cx="240" cy="444" rx="126" ry="14" fill="url(#candyRedTop)"
            stroke="#FFB5BC" stroke-width="1.8" />
          <!-- Crisp White Top Bevel Rim Highlight -->
          <path d="M 128,442 C 166,433 248,432 322,438" fill="none"
            stroke="#FFFFFF" stroke-width="3.0" stroke-linecap="round" opacity="0.82" />
          <!-- Glossy Vertical Specular Catch on Bottom Red Rim -->
          <rect x="218" y="454" width="22" height="28" rx="9" fill="#FFFFFF" opacity="0.30" />
        </g>

      </g>
    </g>
  </svg>
"""

    script_body = """
  const hgRoot = document.getElementById('hgRoot');
  const topSandPath = document.getElementById('topSandPath');
  const topSandRim = document.getElementById('topSandRim');
  const botSandPath = document.getElementById('botSandPath');
  const botSandGlow = document.getElementById('botSandGlow');
  const sandStreamGroup = document.getElementById('sandStreamGroup');
  const sandCore = document.getElementById('sandCore');
  const sandAura = document.getElementById('sandAura');
  const grains = Array.from({ length: 18 }, (_, i) => document.getElementById(`grain_${i}`));

  window.__setFrame = function(frameIdx, totalFrames, fps) {
    const t = resolveTime(frameIdx, totalFrames, fps, HERO_TIME);

    // Sand progress over 0 .. 2.2s
    const sandP = clamp(t / 2.2, 0, 1);

    // Top sand drains from y=148 down to y=274 with concave funnel dimple
    const topY = lerp(146, 272, Math.pow(sandP, 0.88));
    const funnelDepth = lerp(12, 24, Math.sin(sandP * Math.PI));
    const halfSpan = lerp(76, 10, Math.pow(sandP, 0.92));
    topSandPath.setAttribute(
      'd',
      `M 150,${topY.toFixed(1)} Q 240,${(topY + funnelDepth).toFixed(1)} 330,${topY.toFixed(1)} L 330,285 L 150,285 Z`
    );
    topSandRim.setAttribute('cy', (topY + funnelDepth * 0.45).toFixed(1));
    topSandRim.setAttribute('rx', Math.max(4, halfSpan).toFixed(1));
    topSandRim.setAttribute('opacity', (0.68 * (1 - sandP * 0.7)).toFixed(3));

    // Bottom sand mound rises smoothly from y=434 up to y=354
    const peakY = lerp(432, 354, Math.pow(sandP, 0.82));
    const shoulderY = lerp(436, 404, sandP);
    botSandPath.setAttribute(
      'd',
      `M 150,438 L 150,${shoulderY.toFixed(1)} Q 204,${lerp(shoulderY, peakY, 0.55).toFixed(1)} 240,${peakY.toFixed(1)} ` +
      `Q 276,${lerp(shoulderY, peakY, 0.55).toFixed(1)} 330,${shoulderY.toFixed(1)} L 330,438 Z`
    );
    botSandGlow.setAttribute('cy', (peakY + 4).toFixed(1));
    botSandGlow.setAttribute('opacity', (sandP > 0.04 ? 0.75 : 0.0).toFixed(3));

    // Sand stream + falling grains active during 0 .. 2.2s, tapering cleanly before flip
    const streamOp = t < 2.2 ? clamp(1 - smoothstep(2.05, 2.20, t), 0, 1) : 0;
    sandStreamGroup.setAttribute('opacity', streamOp.toFixed(3));
    const streamEndY = Math.max(284, peakY + 4);
    sandCore.setAttribute('y2', streamEndY.toFixed(1));
    sandAura.setAttribute('y2', streamEndY.toFixed(1));

    const spanY = Math.max(12, streamEndY - 278);
    for (let i = 0; i < grains.length; i++) {
      const speed = 1.65 + (i % 4) * 0.35;
      const phase = (t * speed + i * 0.173) % 1.0;
      const gy = 278 + phase * spanY;
      const spread = (i % 5 === 0 ? 7.5 : 3.2) * Math.sin(phase * Math.PI);
      const gx = 240 + Math.sin(i * 2.4 + t * 9.0) * spread;
      grains[i].setAttribute('cx', gx.toFixed(2));
      grains[i].setAttribute('cy', gy.toFixed(2));
      grains[i].setAttribute('opacity', (Math.sin(phase * Math.PI) * 0.95).toFixed(3));
    }

    // Rotation & float choreography:
    // 0 .. 2.2s: gentle floating cant (-13deg)
    // 2.2 .. 2.38s: anticipation recoil (-13deg -> -27deg)
    // 2.38 .. 3.0s: 180deg easeOutBack smooth flip (-27deg -> +167deg)
    const baseCant = -13.0;
    let rotDeg = baseCant + Math.sin(t * 2.1) * 2.2;
    let floatY = Math.sin(t * 2.6) * 6.5;
    let scale = 1.0;

    if (t >= 2.2 && t < 2.38) {
      const pAnt = easeInOutCubic((t - 2.2) / 0.18);
      rotDeg = lerp(baseCant, baseCant - 16.0, pAnt);
      scale = lerp(1.0, 0.96, pAnt);
    } else if (t >= 2.38) {
      const pFlip = clamp((t - 2.38) / 0.62, 0, 1);
      const eFlip = easeOutBack(pFlip, 1.35);
      rotDeg = lerp(baseCant - 16.0, baseCant + 180.0, eFlip);
      scale = 1.0 + Math.sin(pFlip * Math.PI) * 0.06;
      floatY = -Math.sin(pFlip * Math.PI) * 14.0;
    }

    hgRoot.setAttribute(
      'transform',
      `translate(240, ${(280 + floatY).toFixed(2)}) rotate(${rotDeg.toFixed(3)}) scale(${scale.toFixed(4)})`
    );
  };
"""

    return _wrap_html_doc(
        title="Glossy Red Hourglass 3D",
        width=width,
        height=height,
        body_html=body_html,
        extra_css="",
        script_body=script_body,
        hero_time_sec=hero_time_sec,
    )


# ==============================================================================
# ASSET 4: metallic_house_icon_3d (256x256)
# ==============================================================================

def build_metallic_house_icon_3d(
    width: int = 256,
    height: int = 256,
    hero_time_sec: float = 1.35,
    **_kwargs: Any,
) -> str:
    """
    Recessed dark metallic socket (135deg champagne-gold rim catch) + 3-layer
    CAD beveled champagne-gold architectural house (#FFF7DF->#DFC78E->#A88D56)
    with -1.2px white top-left CNC edge catch + sweeping diagonal specular sheen!
    """
    body_html = """
  <svg id="scene" viewBox="0 0 256 256" width="256" height="256">
    <defs>
      <filter id="sockDrop" x="-20%" y="-20%" width="140%" height="140%">
        <feDropShadow dx="0" dy="10" stdDeviation="10" flood-color="#000000" flood-opacity="0.62" />
      </filter>
      <filter id="cadShadow" x="-25%" y="-25%" width="150%" height="150%">
        <feDropShadow dx="3" dy="5" stdDeviation="4" flood-color="#05070B" flood-opacity="0.72" />
      </filter>

      <!-- 135deg Champagne-Gold Socket Bevel Rim -->
      <linearGradient id="rimGold135" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stop-color="#FFF7DF" />
        <stop offset="28%" stop-color="#DFC78E" />
        <stop offset="56%" stop-color="#4A3E24" />
        <stop offset="82%" stop-color="#8A7342" />
        <stop offset="100%" stop-color="#DFC78E" />
      </linearGradient>

      <!-- Recessed Dark Metallic Well -->
      <linearGradient id="wellDark" x1="10%" y1="5%" x2="90%" y2="95%">
        <stop offset="0%" stop-color="#0B0F16" />
        <stop offset="52%" stop-color="#151C26" />
        <stop offset="100%" stop-color="#222C3B" />
      </linearGradient>

      <!-- CAD Champagne-Gold Architectural Fill (#FFF7DF -> #DFC78E -> #A88D56) -->
      <linearGradient id="houseGold" x1="12%" y1="8%" x2="88%" y2="92%">
        <stop offset="0%" stop-color="#FFF7DF" />
        <stop offset="46%" stop-color="#DFC78E" />
        <stop offset="100%" stop-color="#A88D56" />
      </linearGradient>

      <!-- Warm Window Glow -->
      <linearGradient id="winWarm" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stop-color="#FFFBE6" />
        <stop offset="100%" stop-color="#EAB308" />
      </linearGradient>

      <!-- Sweeping Diagonal Specular Sheen -->
      <linearGradient id="diagSheen" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0" />
        <stop offset="42%" stop-color="#FFF7DF" stop-opacity="0.18" />
        <stop offset="50%" stop-color="#FFFFFF" stop-opacity="0.72" />
        <stop offset="58%" stop-color="#FFF7DF" stop-opacity="0.18" />
        <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0" />
      </linearGradient>

      <clipPath id="socketClip">
        <rect x="20" y="20" width="216" height="216" rx="44" />
      </clipPath>
    </defs>

    <g id="iconRoot" transform="translate(128, 128)">
      <g transform="translate(-128, -128)">
        <!-- RECESSED DARK METALLIC SOCKET -->
        <g filter="url(#sockDrop)">
          <rect x="20" y="20" width="216" height="216" rx="44"
            fill="url(#rimGold135)" />
          <rect x="27" y="27" width="202" height="202" rx="38"
            fill="url(#wellDark)" stroke="#090C11" stroke-width="2.2" />
          <!-- Inner Bottom-Right Catch Light -->
          <rect x="29" y="29" width="198" height="198" rx="36" fill="none"
            stroke="url(#rimGold135)" stroke-width="1.2" opacity="0.32" />
        </g>

        <!-- 3-LAYER CAD BEVELED CHAMPAGNE-GOLD ARCHITECTURAL HOUSE -->
        <g id="houseRig" transform="translate(128, 130)">
          <g transform="translate(-128, -130)">
            <!-- Layer 1: Deep Extruded Bronze Base (+2.6, +3.6) -->
            <g transform="translate(2.6, 3.6)" opacity="0.88" filter="url(#cadShadow)">
              <path d="M 60,126 L 128,66 L 160,94 L 160,76 L 178,76 L 178,110 L 196,126 L 184,126 L 184,186 L 72,186 L 72,126 Z"
                fill="#4D3E1E" stroke="#362B14" stroke-width="2" stroke-linejoin="round" />
            </g>

            <!-- Layer 2: Main Sculpted Champagne-Gold CAD Body -->
            <g>
              <!-- Main Walls -->
              <path d="M 76,122 L 128,76 L 180,122 L 180,184 L 76,184 Z"
                fill="url(#houseGold)" stroke="#756036" stroke-width="1.4" stroke-linejoin="round" />
              <!-- Recessed Dark Architectural Door -->
              <path d="M 114,184 L 114,142 C 114,137 118,133 123,133 L 133,133 C 138,133 142,137 142,142 L 142,184 Z"
                fill="#111722" stroke="#FFF7DF" stroke-width="1.3" stroke-opacity="0.72" />
              <circle cx="136" cy="161" r="2.2" fill="#FFF7DF" />
              <!-- Left & Right Beveled Windows -->
              <rect x="86" y="136" width="20" height="20" rx="3"
                fill="#101620" stroke="#FFF7DF" stroke-width="1.2" />
              <rect x="89" y="139" width="14" height="14" rx="1.5" fill="url(#winWarm)" opacity="0.88" />
              <line x1="96" y1="139" x2="96" y2="153" stroke="#5C4924" stroke-width="1.1" />
              <line x1="89" y1="146" x2="103" y2="146" stroke="#5C4924" stroke-width="1.1" />

              <rect x="150" y="136" width="20" height="20" rx="3"
                fill="#101620" stroke="#FFF7DF" stroke-width="1.2" />
              <rect x="153" y="139" width="14" height="14" rx="1.5" fill="url(#winWarm)" opacity="0.88" />
              <line x1="160" y1="139" x2="160" y2="153" stroke="#5C4924" stroke-width="1.1" />
              <line x1="153" y1="146" x2="167" y2="146" stroke="#5C4924" stroke-width="1.1" />

              <!-- Overhanging Pitched Gable Roof + Chimney -->
              <path d="M 58,125 L 128,63 L 158,90 L 158,74 L 177,74 L 177,107 L 198,125 L 186,133 L 128,81 L 70,133 Z"
                fill="url(#houseGold)" stroke="#6B5832" stroke-width="1.4" stroke-linejoin="round" />
              <!-- Roof Base Plinth Step -->
              <rect x="68" y="182" width="120" height="6" rx="3" fill="url(#houseGold)" />
            </g>

            <!-- Layer 3: -1.2px White Top-Left CNC Machined Edge Catch -->
            <g transform="translate(-1.2, -1.2)" fill="none" stroke="#FFFFFF" stroke-linecap="round" stroke-linejoin="round">
              <path d="M 60,124 L 128,64 L 156,88" stroke-width="2.1" opacity="0.92" />
              <path d="M 159,75 L 176,75" stroke-width="1.7" opacity="0.85" />
              <path d="M 77,128 L 77,181" stroke-width="1.5" opacity="0.65" />
            </g>
          </g>
        </g>

        <!-- Sweeping Diagonal Specular Sheen Clipped to Socket -->
        <g clip-path="url(#socketClip)" pointer-events="none">
          <rect id="sheenSweep" x="-160" y="-40" width="130" height="340"
            fill="url(#diagSheen)" transform="rotate(28 128 128)" />
        </g>
      </g>
    </g>
  </svg>
"""

    script_body = """
  const iconRoot = document.getElementById('iconRoot');
  const houseRig = document.getElementById('houseRig');
  const sheenSweep = document.getElementById('sheenSweep');

  window.__setFrame = function(frameIdx, totalFrames, fps) {
    const t = resolveTime(frameIdx, totalFrames, fps, HERO_TIME);

    const pIn = easeOutBack(clamp(t / 0.42, 0, 1), 1.35);
    const scale = lerp(0.84, 1.0, pIn);
    const floatY = Math.sin(t * 2.4) * 2.6;
    iconRoot.setAttribute(
      'transform',
      `translate(128, ${(128 + floatY).toFixed(2)}) scale(${scale.toFixed(4)})`
    );

    const hScale = 1.0 + Math.sin(t * 2.4 + 0.6) * 0.015;
    houseRig.setAttribute('transform', `translate(128, 130) scale(${hScale.toFixed(4)})`);

    // Sweeping diagonal CNC metallic sheen (cycles smoothly across socket)
    const sweepPhase = (t * 0.42 + 0.88) % 1.0;
    const sheenX = lerp(-150, 310, easeInOutCubic(sweepPhase));
    sheenSweep.setAttribute('x', sheenX.toFixed(2));
  };
"""

    return _wrap_html_doc(
        title="Metallic House Icon 3D",
        width=width,
        height=height,
        body_html=body_html,
        extra_css="",
        script_body=script_body,
        hero_time_sec=hero_time_sec,
    )


# ==============================================================================
# ASSET 5: metallic_cash_stack_3d (256x256)
# ==============================================================================

def build_metallic_cash_stack_3d(
    width: int = 256,
    height: int = 256,
    hero_time_sec: float = 1.40,
    **_kwargs: Any,
) -> str:
    """
    Matching metallic socket + 3-layer receding gold-silver banknote stack
    (#FFF8E6->#DFCA97->#B2BAC6) with notched corners, central embossed oval
    medallion, staggered stack unfold, and dual-beam 45deg razor glint!
    """
    body_html = """
  <svg id="scene" viewBox="0 0 256 256" width="256" height="256">
    <defs>
      <filter id="sockDrop" x="-20%" y="-20%" width="140%" height="140%">
        <feDropShadow dx="0" dy="10" stdDeviation="10" flood-color="#000000" flood-opacity="0.62" />
      </filter>
      <filter id="billShadow" x="-25%" y="-25%" width="150%" height="150%">
        <feDropShadow dx="2" dy="4" stdDeviation="3.5" flood-color="#04070B" flood-opacity="0.72" />
      </filter>

      <linearGradient id="rimGold135" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stop-color="#FFF7DF" />
        <stop offset="28%" stop-color="#DFC78E" />
        <stop offset="56%" stop-color="#4A3E24" />
        <stop offset="82%" stop-color="#8A7342" />
        <stop offset="100%" stop-color="#DFC78E" />
      </linearGradient>

      <linearGradient id="wellDark" x1="10%" y1="5%" x2="90%" y2="95%">
        <stop offset="0%" stop-color="#0B0F16" />
        <stop offset="52%" stop-color="#151C26" />
        <stop offset="100%" stop-color="#222C3B" />
      </linearGradient>

      <!-- Receding Gold-Silver Banknote Gradients (#FFF8E6 -> #DFCA97 -> #B2BAC6) -->
      <linearGradient id="cashFront" x1="8%" y1="8%" x2="92%" y2="92%">
        <stop offset="0%" stop-color="#FFF8E6" />
        <stop offset="48%" stop-color="#DFCA97" />
        <stop offset="100%" stop-color="#B2BAC6" />
      </linearGradient>
      <linearGradient id="cashMid" x1="8%" y1="8%" x2="92%" y2="92%">
        <stop offset="0%" stop-color="#E3D2A6" />
        <stop offset="52%" stop-color="#A8A18B" />
        <stop offset="100%" stop-color="#6F7A8A" />
      </linearGradient>
      <linearGradient id="cashBack" x1="8%" y1="8%" x2="92%" y2="92%">
        <stop offset="0%" stop-color="#B5A47A" />
        <stop offset="52%" stop-color="#76746A" />
        <stop offset="100%" stop-color="#475161" />
      </linearGradient>

      <!-- Dual-Beam 45deg Razor Glint -->
      <linearGradient id="razorBeam" x1="0%" y1="0%" x2="100%" y2="0%">
        <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0" />
        <stop offset="26%" stop-color="#FFFFFF" stop-opacity="0" />
        <stop offset="36%" stop-color="#FFF8E6" stop-opacity="0.86" />
        <stop offset="44%" stop-color="#FFFFFF" stop-opacity="0" />
        <stop offset="56%" stop-color="#FFFFFF" stop-opacity="0" />
        <stop offset="62%" stop-color="#FFFFFF" stop-opacity="0.62" />
        <stop offset="68%" stop-color="#FFFFFF" stop-opacity="0" />
        <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0" />
      </linearGradient>

      <clipPath id="socketClip">
        <rect x="20" y="20" width="216" height="216" rx="44" />
      </clipPath>
    </defs>

    <g id="iconRoot" transform="translate(128, 128)">
      <g transform="translate(-128, -128)">
        <!-- MATCHING RECESSED DARK METALLIC SOCKET -->
        <g filter="url(#sockDrop)">
          <rect x="20" y="20" width="216" height="216" rx="44" fill="url(#rimGold135)" />
          <rect x="27" y="27" width="202" height="202" rx="38"
            fill="url(#wellDark)" stroke="#090C11" stroke-width="2.2" />
          <rect x="29" y="29" width="198" height="198" rx="36" fill="none"
            stroke="url(#rimGold135)" stroke-width="1.2" opacity="0.32" />
        </g>

        <!-- 3-LAYER RECEDING GOLD-SILVER BANKNOTE STACK -->
        <!-- Bill 3 (Back / Bottom) -->
        <g id="billBack" filter="url(#billShadow)">
          <rect x="64" y="92" width="126" height="76" rx="10"
            fill="url(#cashBack)" stroke="#484232" stroke-width="1.5" />
          <rect x="71" y="99" width="112" height="62" rx="6" fill="none"
            stroke="#FFF8E6" stroke-width="1.0" opacity="0.32" />
        </g>

        <!-- Bill 2 (Middle) -->
        <g id="billMid" filter="url(#billShadow)">
          <rect x="64" y="92" width="126" height="76" rx="10"
            fill="url(#cashMid)" stroke="#5B533C" stroke-width="1.5" />
          <rect x="71" y="99" width="112" height="62" rx="6" fill="none"
            stroke="#FFF8E6" stroke-width="1.1" opacity="0.45" />
        </g>

        <!-- Bill 1 (Hero Front) -->
        <g id="billFront" filter="url(#billShadow)">
          <!-- Outer Sculpted Plate -->
          <rect x="64" y="92" width="126" height="76" rx="10"
            fill="url(#cashFront)" stroke="#6B5E3F" stroke-width="1.6" />
          <!-- Recessed Notched Inner Frame -->
          <path d="M 81,100 L 173,100 A 9,9 0 0 0 182,109 L 182,151 A 9,9 0 0 0 173,160
                   L 81,160 A 9,9 0 0 0 72,151 L 72,109 A 9,9 0 0 0 81,100 Z"
            fill="#141A24" fill-opacity="0.88" stroke="#FFF8E6" stroke-width="1.5" />
          <!-- Subtle Guilloche Micro Lines -->
          <line x1="78" y1="130" x2="103" y2="130" stroke="#DFCA97" stroke-width="1.2" opacity="0.45" />
          <line x1="151" y1="130" x2="176" y2="130" stroke="#DFCA97" stroke-width="1.2" opacity="0.45" />
          <circle cx="88" cy="130" r="3.4" fill="#DFCA97" opacity="0.78" />
          <circle cx="166" cy="130" r="3.4" fill="#DFCA97" opacity="0.78" />

          <!-- Central Embossed Oval Medallion -->
          <ellipse cx="127" cy="130" rx="19" ry="24"
            fill="url(#cashFront)" stroke="#FFF8E6" stroke-width="1.6" />
          <ellipse cx="127" cy="130" rx="13" ry="18"
            fill="#141A24" stroke="#DFCA97" stroke-width="1.1" />
          <text x="127" y="137" text-anchor="middle" font-size="22" font-weight="800"
            font-family="'Instrument Serif', 'DejaVu Serif', Georgia, serif" fill="#FFF8E6">$</text>

          <!-- -1.2px CNC Top-Left Edge Catch -->
          <path d="M 66,158 L 66,102 C 66,96 70,93 75,93 L 181,93"
            fill="none" stroke="#FFFFFF" stroke-width="1.8" stroke-linecap="round" opacity="0.88" />
        </g>

        <!-- Dual-Beam 45deg Razor Glint Clipped to Socket -->
        <g clip-path="url(#socketClip)" pointer-events="none">
          <g id="glintGroup" transform="rotate(45 128 128)">
            <rect id="glintRect" x="-160" y="-80" width="210" height="420" fill="url(#razorBeam)" />
          </g>
        </g>
      </g>
    </g>
  </svg>
"""

    script_body = """
  const iconRoot = document.getElementById('iconRoot');
  const billBack = document.getElementById('billBack');
  const billMid = document.getElementById('billMid');
  const billFront = document.getElementById('billFront');
  const glintRect = document.getElementById('glintRect');

  window.__setFrame = function(frameIdx, totalFrames, fps) {
    const t = resolveTime(frameIdx, totalFrames, fps, HERO_TIME);

    const pIn = easeOutBack(clamp(t / 0.42, 0, 1), 1.3);
    const floatY = Math.sin(t * 2.4 + 0.5) * 2.6;
    iconRoot.setAttribute(
      'transform',
      `translate(128, ${(128 + floatY).toFixed(2)}) scale(${lerp(0.84, 1.0, pIn).toFixed(4)})`
    );

    // Staggered stack unfold (0 .. 0.55s)
    const pB = easeOutBack(clamp((t - 0.05) / 0.42, 0, 1), 1.25);
    const pM = easeOutBack(clamp((t - 0.11) / 0.42, 0, 1), 1.25);
    const pF = easeOutBack(clamp((t - 0.17) / 0.42, 0, 1), 1.25);

    billBack.setAttribute(
      'transform',
      `translate(${(12 * pB).toFixed(2)}, ${(17 * pB).toFixed(2)})`
    );
    billMid.setAttribute(
      'transform',
      `translate(${(4 * pM).toFixed(2)}, ${(6 * pM).toFixed(2)})`
    );
    billFront.setAttribute(
      'transform',
      `translate(${(-6 * pF).toFixed(2)}, ${(-8 * pF).toFixed(2)})`
    );

    // Dual-beam 45deg razor glint
    const gPhase = (t * 0.42 + 0.90) % 1.0;
    const gx = lerp(-175, 290, easeInOutCubic(gPhase));
    glintRect.setAttribute('x', gx.toFixed(2));
  };
"""

    return _wrap_html_doc(
        title="Metallic Cash Stack 3D",
        width=width,
        height=height,
        body_html=body_html,
        extra_css="",
        script_body=script_body,
        hero_time_sec=hero_time_sec,
    )


# ==============================================================================
# ASSET 6: chrome_handshake_3d (440x340)
# ==============================================================================

def build_chrome_handshake_3d(
    width: int = 440,
    height: int = 340,
    hero_time_sec: float = 1.25,
    **_kwargs: Any,
) -> str:
    """
    7-layer sculpted volumetric metallic/clay handshake (0 raw emoji!):
    1. Contact shadow
    2. Dark charcoal suit cuffs (#526075->#0B0E14)
    3. White shirt peeks + turned silver cufflinks
    4. Back hand (#E2E8F0->#2E3744)
    5. Crevice AO shadow
    6. Front hand + opposing thumb (#FFFFFF->#36404D)
    7. 4 individually shaded interlocking cylindrical knuckles with speculars
    Smooth entrance clasp + gentle 3D rotateY handshake bob!
    """
    extra_css = f"""
  #hsPersp {{
    width: {width}px;
    height: {height}px;
    perspective: 820px;
    perspective-origin: 50% 48%;
    display: flex;
    align-items: center;
    justify-content: center;
  }}
  #hsStage {{
    width: {width}px;
    height: {height}px;
    transform-style: preserve-3d;
    will-change: transform;
  }}
"""

    body_html = """
  <div id="hsPersp">
    <div id="hsStage">
      <svg id="scene" viewBox="0 0 440 340" width="440" height="340">
        <defs>
          <filter id="softAO" x="-30%" y="-30%" width="160%" height="160%">
            <feGaussianBlur stdDeviation="5.5" />
          </filter>
          <filter id="hsDrop" x="-25%" y="-25%" width="150%" height="150%">
            <feDropShadow dx="0" dy="14" stdDeviation="12" flood-color="#05080F" flood-opacity="0.58" />
          </filter>

          <!-- Dark Charcoal Tailored Suit Cuffs (#526075 -> #0B0E14) -->
          <linearGradient id="suitLeft" x1="20%" y1="0%" x2="80%" y2="100%">
            <stop offset="0%" stop-color="#526075" />
            <stop offset="32%" stop-color="#28313F" />
            <stop offset="72%" stop-color="#141922" />
            <stop offset="100%" stop-color="#0B0E14" />
          </linearGradient>
          <linearGradient id="suitRight" x1="80%" y1="0%" x2="20%" y2="100%">
            <stop offset="0%" stop-color="#526075" />
            <stop offset="34%" stop-color="#26303E" />
            <stop offset="74%" stop-color="#121720" />
            <stop offset="100%" stop-color="#0B0E14" />
          </linearGradient>

          <!-- Crisp White Dress Shirt Peek -->
          <linearGradient id="shirtCuff" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stop-color="#FFFFFF" />
            <stop offset="55%" stop-color="#DCE4EE" />
            <stop offset="100%" stop-color="#8B98A9" />
          </linearGradient>

          <!-- Turned Silver Cufflink -->
          <radialGradient id="cufflink" cx="35%" cy="32%" r="65%">
            <stop offset="0%" stop-color="#FFFFFF" />
            <stop offset="45%" stop-color="#CBD5E1" />
            <stop offset="85%" stop-color="#475569" />
            <stop offset="100%" stop-color="#1E293B" />
          </radialGradient>

          <!-- Back Hand Sculpted Metallic/Clay (#E2E8F0 -> #2E3744) -->
          <linearGradient id="backHandGrad" x1="28%" y1="8%" x2="72%" y2="95%">
            <stop offset="0%" stop-color="#E2E8F0" />
            <stop offset="36%" stop-color="#9BA8BA" />
            <stop offset="72%" stop-color="#525F71" />
            <stop offset="100%" stop-color="#2E3744" />
          </linearGradient>

          <!-- Front Hand + Thumb High-Key Chrome/Clay (#FFFFFF -> #36404D) -->
          <linearGradient id="frontHandGrad" x1="20%" y1="6%" x2="78%" y2="94%">
            <stop offset="0%" stop-color="#FFFFFF" />
            <stop offset="28%" stop-color="#E5ECF4" />
            <stop offset="62%" stop-color="#8D9BAE" />
            <stop offset="100%" stop-color="#36404D" />
          </linearGradient>

          <!-- Individual Interlocking Cylindrical Knuckle Shading -->
          <linearGradient id="knuckleGrad" x1="25%" y1="5%" x2="78%" y2="95%">
            <stop offset="0%" stop-color="#FFFFFF" />
            <stop offset="26%" stop-color="#DCE5F0" />
            <stop offset="64%" stop-color="#768497" />
            <stop offset="100%" stop-color="#2A3340" />
          </linearGradient>

          <!-- Ambient Rim Specular Halo -->
          <radialGradient id="hsAmbient" cx="50%" cy="48%" r="45%">
            <stop offset="0%" stop-color="#E2E8F0" stop-opacity="0.20" />
            <stop offset="65%" stop-color="#64748B" stop-opacity="0.06" />
            <stop offset="100%" stop-color="#0F172A" stop-opacity="0" />
          </radialGradient>
        </defs>

        <!-- Layer 1: Ambient & Ground Contact Shadow -->
        <ellipse cx="220" cy="175" rx="168" ry="118" fill="url(#hsAmbient)" />
        <ellipse id="groundShadow" cx="220" cy="284" rx="135" ry="22"
          fill="rgba(4, 7, 13, 0.56)" filter="url(#softAO)" />

        <g id="claspAssembly" filter="url(#hsDrop)">
          <!-- RIGHT SIDE ARM GROUP (Back Hand + Right Cuff) -->
          <g id="rightHandGroup">
            <!-- Layer 4: Back Hand Palm & Wrist -->
            <path d="M 332,124 L 266,108 C 244,102 216,105 198,118 L 154,152
                     C 142,162 146,182 162,186 L 198,194 C 218,218 256,232 288,220
                     L 336,192 Z"
              fill="url(#backHandGrad)" stroke="#CBD5E1" stroke-width="1.2" stroke-opacity="0.45" />
            <!-- Back Hand Subtle Dorsal Specular -->
            <path d="M 318,128 C 284,116 244,114 214,124" fill="none"
              stroke="#FFFFFF" stroke-width="4.2" stroke-linecap="round" opacity="0.42" />

            <!-- Layer 3 (Right): White Shirt Peek + Silver Cufflink -->
            <path d="M 334,115 L 355,103 L 386,181 L 360,196 Z"
              fill="url(#shirtCuff)" stroke="#FFFFFF" stroke-width="1.1" />
            <!-- Layer 2 (Right): Dark Charcoal Tailored Suit Cuff -->
            <path d="M 348,96 L 424,62 L 434,158 L 378,196 Z"
              fill="url(#suitRight)" stroke="#64748B" stroke-width="1.4" stroke-opacity="0.55" />
            <path d="M 351,98 L 422,66" stroke="#94A3B8" stroke-width="2.2" stroke-linecap="round" opacity="0.55" />
            <!-- Right Silver Cufflink -->
            <circle cx="378" cy="158" r="8.5" fill="url(#cufflink)" stroke="#0F172A" stroke-width="1.4" />
            <circle cx="375.5" cy="155.5" r="2.4" fill="#FFFFFF" opacity="0.92" />
          </g>

          <!-- Layer 5: Deep Crevice Ambient Occlusion Shadow between Interlocking Palms -->
          <g id="creviceAO">
            <path d="M 164,174 C 194,188 238,200 278,184 C 288,196 274,224 244,232
                     C 208,240 166,226 154,200 Z"
              fill="#070A10" opacity="0.62" filter="url(#softAO)" />
            <ellipse cx="218" cy="176" rx="46" ry="18" transform="rotate(-12 218 176)"
              fill="#090D14" opacity="0.52" filter="url(#softAO)" />
          </g>

          <!-- LEFT SIDE ARM GROUP (Front Hand + Thumb + Left Cuff) -->
          <g id="leftHandGroup">
            <!-- Layer 6: Front Hand Sculpted Palm & Back -->
            <path d="M 104,126 L 166,106 C 190,99 218,103 240,116 L 284,144
                     C 298,154 294,176 276,184 L 224,204 C 190,214 152,208 124,192 L 98,184 Z"
              fill="url(#frontHandGrad)" stroke="#FFFFFF" stroke-width="1.3" stroke-opacity="0.65" />
            <!-- Front Hand Curved Top Specular Ridge -->
            <path d="M 118,126 C 154,112 194,108 232,120" fill="none"
              stroke="#FFFFFF" stroke-width="5.5" stroke-linecap="round" opacity="0.78" />

            <!-- Sculpted Opposing Thumb Clasping Across Top-Center -->
            <path d="M 158,156 C 174,140 202,132 224,138 C 242,143 248,158 238,170
                     C 228,182 204,186 182,184 C 166,182 152,172 158,156 Z"
              fill="url(#frontHandGrad)" stroke="#475569" stroke-width="1.4" />
            <!-- Thumb Specular Crest & Thumbnail Bevel -->
            <path d="M 172,152 C 190,142 212,140 226,147" fill="none"
              stroke="#FFFFFF" stroke-width="4.2" stroke-linecap="round" opacity="0.88" />
            <ellipse cx="226" cy="154" rx="8.5" ry="5.5" transform="rotate(14 226 154)"
              fill="#FFFFFF" opacity="0.38" />

            <!-- Layer 3 (Left): White Shirt Peek + Silver Cufflink -->
            <path d="M 106,115 L 85,103 L 54,181 L 80,196 Z"
              fill="url(#shirtCuff)" stroke="#FFFFFF" stroke-width="1.1" />
            <!-- Layer 2 (Left): Dark Charcoal Tailored Suit Cuff -->
            <path d="M 92,96 L 16,62 L 6,158 L 62,196 Z"
              fill="url(#suitLeft)" stroke="#64748B" stroke-width="1.4" stroke-opacity="0.55" />
            <path d="M 89,98 L 18,66" stroke="#94A3B8" stroke-width="2.2" stroke-linecap="round" opacity="0.62" />
            <!-- Left Silver Cufflink -->
            <circle cx="62" cy="158" r="8.5" fill="url(#cufflink)" stroke="#0F172A" stroke-width="1.4" />
            <circle cx="59.5" cy="155.5" r="2.4" fill="#FFFFFF" opacity="0.92" />
          </g>

          <!-- Layer 7: 4 Individually Shaded Interlocking Cylindrical Knuckles -->
          <g id="knucklesGroup">
            <!-- Knuckle 1 (Index - upper right) -->
            <g transform="translate(274, 178) rotate(32)">
              <rect x="-15" y="-27" width="30" height="54" rx="15"
                fill="url(#knuckleGrad)" stroke="#334155" stroke-width="1.3" />
              <rect x="-8" y="-20" width="8" height="32" rx="4" fill="#FFFFFF" opacity="0.72" />
            </g>
            <!-- Knuckle 2 (Middle) -->
            <g transform="translate(251, 198) rotate(34)">
              <rect x="-15.5" y="-28" width="31" height="56" rx="15.5"
                fill="url(#knuckleGrad)" stroke="#334155" stroke-width="1.3" />
              <rect x="-8.5" y="-21" width="8.5" height="34" rx="4.2" fill="#FFFFFF" opacity="0.76" />
            </g>
            <!-- Knuckle 3 (Ring) -->
            <g transform="translate(226, 215) rotate(35)">
              <rect x="-14.5" y="-26" width="29" height="52" rx="14.5"
                fill="url(#knuckleGrad)" stroke="#334155" stroke-width="1.3" />
              <rect x="-7.5" y="-19" width="8" height="30" rx="4" fill="#FFFFFF" opacity="0.74" />
            </g>
            <!-- Knuckle 4 (Pinky - lower left) -->
            <g transform="translate(201, 228) rotate(37)">
              <rect x="-13" y="-22" width="26" height="44" rx="13"
                fill="url(#knuckleGrad)" stroke="#334155" stroke-width="1.3" />
              <rect x="-6.5" y="-16" width="7" height="24" rx="3.5" fill="#FFFFFF" opacity="0.70" />
            </g>
          </g>
        </g>
      </svg>
    </div>
  </div>
"""

    script_body = """
  const hsStage = document.getElementById('hsStage');
  const leftHandGroup = document.getElementById('leftHandGroup');
  const rightHandGroup = document.getElementById('rightHandGroup');
  const knucklesGroup = document.getElementById('knucklesGroup');
  const creviceAO = document.getElementById('creviceAO');
  const groundShadow = document.getElementById('groundShadow');

  window.__setFrame = function(frameIdx, totalFrames, fps) {
    const t = resolveTime(frameIdx, totalFrames, fps, HERO_TIME);

    // 1. Smooth entrance clasp (0 .. 0.52s)
    const pClasp = easeOutBack(clamp(t / 0.52, 0, 1), 1.15);
    const sep = (1 - clamp(pClasp, 0, 1.06)) * 42;
    leftHandGroup.setAttribute('transform', `translate(${(-sep).toFixed(2)}, ${(-sep * 0.25).toFixed(2)})`);
    rightHandGroup.setAttribute('transform', `translate(${sep.toFixed(2)}, ${(-sep * 0.25).toFixed(2)})`);

    const kOp = smoothstep(0.22, 0.48, t);
    knucklesGroup.setAttribute('opacity', kOp.toFixed(3));
    creviceAO.setAttribute('opacity', kOp.toFixed(3));

    // 2. Gentle 3D rotateY perspective sweep + realistic vertical handshake bob
    const tau = Math.max(0, t - 0.35);
    const bobY = Math.sin(tau * 5.2) * 8.5 * Math.exp(-0.32 * tau) + Math.sin(t * 2.2) * 3.5;
    const rotY = Math.sin(t * 1.9 - 0.4) * 11.5;
    const rotX = 5.0 + Math.cos(t * 2.2) * 3.5;
    const rotZ = Math.sin(tau * 5.2 - 0.4) * 3.2 * Math.exp(-0.35 * tau);

    hsStage.style.transform =
      `translateY(${bobY.toFixed(2)}px) scale(0.93) rotateX(${rotX.toFixed(2)}deg) ` +
      `rotateY(${rotY.toFixed(2)}deg) rotateZ(${rotZ.toFixed(2)}deg)`;

    const shScale = clamp(1.0 - bobY * 0.008, 0.85, 1.15);
    groundShadow.setAttribute('transform', `translate(220, 284) scale(${shScale.toFixed(3)}, 1) translate(-220, -284)`);
  };
"""

    return _wrap_html_doc(
        title="Chrome Handshake 3D",
        width=width,
        height=height,
        body_html=body_html,
        extra_css=extra_css,
        script_body=script_body,
        hero_time_sec=hero_time_sec,
    )


# ==============================================================================
# ASSET 7: isometric_villa_cube_3d (360x380 single | 1080x1920 matrix_cascade)
# ==============================================================================

def _isometric_villa_unit_defs() -> str:
    """True 30deg isometric 3-face emerald-teal villa with gold trim & warm windows."""
    return """
      <!-- Top Emerald-Teal Roof (#5EEAD4 -> #0D8C85) -->
      <linearGradient id="isoTop" x1="15%" y1="5%" x2="85%" y2="95%">
        <stop offset="0%" stop-color="#5EEAD4" />
        <stop offset="52%" stop-color="#1FB5A8" />
        <stop offset="100%" stop-color="#0D8C85" />
      </linearGradient>
      <!-- Left Mid-Teal Facade (#17A398 -> #09585D) -->
      <linearGradient id="isoLeft" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stop-color="#17A398" />
        <stop offset="100%" stop-color="#09585D" />
      </linearGradient>
      <!-- Right Deep Shadow Facade (#0B5560 -> #04252E) -->
      <linearGradient id="isoRight" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stop-color="#0B5560" />
        <stop offset="100%" stop-color="#04252E" />
      </linearGradient>
      <!-- Warm Lit Skewed Windows (#FFFBE6 -> #D97706) -->
      <linearGradient id="isoWin" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stop-color="#FFFBE6" />
        <stop offset="45%" stop-color="#FCD34D" />
        <stop offset="100%" stop-color="#D97706" />
      </linearGradient>
      <filter id="winGlow" x="-40%" y="-40%" width="180%" height="180%">
        <feGaussianBlur stdDeviation="3.2" result="wb" />
        <feMerge>
          <feMergeNode in="wb" />
          <feMergeNode in="SourceGraphic" />
        </feMerge>
      </filter>

      <!-- Reusable True 30deg Isometric Luxury Villa Cube (centered at 0,0) -->
      <g id="villaUnit">
        <!-- Ground Isometric Plinth Shadow -->
        <polygon points="0,126 122,56 0,-14 -122,56" fill="#02141A" opacity="0.52" />

        <!-- MAIN VILLA BODY (True 30deg isometric: dx=110, dy=63.5, h=116) -->
        <!-- Left Facade -->
        <polygon points="-110,-46 0,17.5 0,133.5 -110,70" fill="url(#isoLeft)" />
        <!-- Right Facade -->
        <polygon points="0,17.5 110,-46 110,70 0,133.5" fill="url(#isoRight)" />
        <!-- Main Terrace Roof -->
        <polygon points="0,-109.5 110,-46 0,17.5 -110,-46" fill="url(#isoTop)" />

        <!-- Recessed Rooftop Courtyard Pool / Skylight -->
        <polygon points="0,-96 86,-46 0,4 -86,-46" fill="#084C54" stroke="#F8DF95" stroke-width="1.3" opacity="0.85" />

        <!-- STEPPED PENTHOUSE PAVILION (30deg isometric upper tier) -->
        <polygon points="-64,-54 0,-17 0,-60 -64,-97" fill="url(#isoLeft)" />
        <polygon points="0,-17 64,-54 64,-97 0,-60" fill="url(#isoRight)" />
        <polygon points="0,-134 64,-97 0,-60 -64,-97" fill="url(#isoTop)" />

        <!-- Architectural Gold Floor-Slab Dividers & Cornice Trim (#F8DF95) -->
        <g fill="none" stroke="#F8DF95" stroke-linejoin="round" stroke-linecap="round">
          <!-- Main Roof Perimeter Gold Rim -->
          <polygon points="0,-109.5 110,-46 0,17.5 -110,-46" stroke-width="2.4" />
          <!-- Mid Floor Slab Belt -->
          <polyline points="-110,12 0,75.5 110,12" stroke-width="2.1" opacity="0.92" />
          <!-- Base Plinth Gold Trim -->
          <polyline points="-110,70 0,133.5 110,70" stroke-width="2.2" />
          <!-- Vertical Corner Mullions -->
          <line x1="-110" y1="-46" x2="-110" y2="70" stroke-width="2.0" />
          <line x1="0" y1="17.5" x2="0" y2="133.5" stroke-width="2.5" />
          <line x1="110" y1="-46" x2="110" y2="70" stroke-width="2.0" />
          <!-- Penthouse Gold Cornice -->
          <polygon points="0,-134 64,-97 0,-60 -64,-97" stroke-width="2.0" />
          <line x1="0" y1="-60" x2="0" y2="-17" stroke-width="1.8" />
        </g>

        <!-- WARM LIT ISOMETRIC-SKEWED WINDOWS WITH GLOW -->
        <g filter="url(#winGlow)">
          <!-- Left Facade Upper Floor (skewed +30deg) -->
          <polygon points="-92,-22 -58,-2.4 -58,28 -92,8.4" fill="url(#isoWin)" stroke="#F8DF95" stroke-width="1.5" />
          <polygon points="-46,4.6 -14,23 -14,53.4 -46,35" fill="url(#isoWin)" stroke="#F8DF95" stroke-width="1.5" />
          <!-- Left Facade Ground Floor Portico + Window -->
          <polygon points="-92,34 -58,53.6 -58,84 -92,64.4" fill="url(#isoWin)" stroke="#F8DF95" stroke-width="1.5" />
          <polygon points="-44,61 -16,77 -16,118 -44,102" fill="url(#isoWin)" stroke="#F8DF95" stroke-width="1.6" />

          <!-- Right Facade Windows (skewed -30deg) -->
          <polygon points="16,22 48,3.6 48,34 16,52.4" fill="url(#isoWin)" stroke="#F8DF95" stroke-width="1.4" opacity="0.92" />
          <polygon points="60,-3.4 92,-22 92,8.4 60,27" fill="url(#isoWin)" stroke="#F8DF95" stroke-width="1.4" opacity="0.88" />
          <polygon points="18,76 50,57.6 50,94 18,112.4" fill="url(#isoWin)" stroke="#F8DF95" stroke-width="1.4" opacity="0.86" />
          <polygon points="62,50.6 92,33.4 92,64 62,81.4" fill="url(#isoWin)" stroke="#F8DF95" stroke-width="1.4" opacity="0.82" />

          <!-- Penthouse Panoramic Window Strip -->
          <polygon points="-48,-76 -12,-55 -12,-35 -48,-56" fill="url(#isoWin)" stroke="#F8DF95" stroke-width="1.2" />
          <polygon points="12,-55 48,-76 48,-56 12,-35" fill="url(#isoWin)" stroke="#F8DF95" stroke-width="1.2" opacity="0.85" />
        </g>

        <!-- Fine Window Mullion Bars -->
        <g stroke="#083A42" stroke-width="1.3" opacity="0.72">
          <line x1="-75" y1="-12" x2="-75" y2="18" />
          <line x1="-30" y1="14" x2="-30" y2="44" />
          <line x1="32" y1="13" x2="32" y2="43" />
          <line x1="76" y1="-13" x2="76" y2="17" />
        </g>
      </g>
"""


def build_isometric_villa_cube_3d(
    width: int | None = None,
    height: int | None = None,
    mode: str = "single",
    hero_time_sec: float = 1.35,
    **_kwargs: Any,
) -> str:
    """
    True 30deg isometric 3-face directional shaded emerald-teal villa
    (top #5EEAD4->#0D8C85, left #17A398->#09585D, right #0B5560->#04252E) +
    architectural gold trim #F8DF95, warm lit skewed windows (#FFFBE6->#D97706)
    with soft glow, and directional vertical motion-blur filter
    (stdDeviation="0 blurY") for cascade rush-in!
    """
    mode_norm = str(mode or "single").strip().lower()
    if mode_norm not in ("single", "matrix_cascade"):
        mode_norm = "single"

    if width is None:
        width = 360 if mode_norm == "single" else 1080
    if height is None:
        height = 380 if mode_norm == "single" else 1920

    villa_defs = _isometric_villa_unit_defs()

    if mode_norm == "single":
        filters_markup = """
      <filter id="vBlur_0" x="-25%" y="-45%" width="150%" height="190%">
        <feGaussianBlur id="vBlurNode_0" stdDeviation="0 0" />
      </filter>
"""
        instances_markup = """
    <g id="villaWrap_0" filter="url(#vBlur_0)" transform="translate(180, 200) scale(1.18)">
      <use href="#villaUnit" />
    </g>
"""
        specs_js = "[{ cx: 180, cy: 202, sc: 1.18, delay: 0.0, phase: 0.0 }]"
    else:
        # 4 cols x 5 rows staggered honeycomb matrix in 1080x1920
        specs: list[dict[str, Any]] = []
        idx = 0
        for row in range(5):
            for col in range(4):
                cx = 165 + col * 250 + (55 if row % 2 == 1 else -35)
                cy = 240 + row * 345 + (col % 2) * 45
                delay = (4 - row) * 0.08 + col * 0.055
                specs.append(
                    {
                        "cx": cx,
                        "cy": cy,
                        "sc": 0.84 if (row + col) % 2 == 0 else 0.76,
                        "delay": round(delay, 3),
                        "phase": round(idx * 0.65, 2),
                    }
                )
                idx += 1
        filters_markup = "\n".join(
            f"""      <filter id="vBlur_{i}" x="-25%" y="-60%" width="150%" height="220%">
        <feGaussianBlur id="vBlurNode_{i}" stdDeviation="0 0" />
      </filter>"""
            for i in range(len(specs))
        )
        instances_markup = "\n".join(
            f"""    <g id="villaWrap_{i}" filter="url(#vBlur_{i})" transform="translate({s['cx']}, {s['cy']}) scale({s['sc']})">
      <use href="#villaUnit" />
    </g>"""
            for i, s in enumerate(specs)
        )
        specs_js = json.dumps(specs)

    body_html = f"""
  <svg id="scene" viewBox="0 0 {width} {height}" width="{width}" height="{height}">
    <defs>
{villa_defs}
{filters_markup}
    </defs>
{instances_markup}
  </svg>
"""

    script_body = f"""
  const SPECS = {specs_js};
  const wraps = SPECS.map((_, i) => document.getElementById(`villaWrap_${{i}}`));
  const blurs = SPECS.map((_, i) => document.getElementById(`vBlurNode_${{i}}`));

  window.__setFrame = function(frameIdx, totalFrames, fps) {{
    const t = resolveTime(frameIdx, totalFrames, fps, HERO_TIME);
    const rushDur = 0.46;

    for (let i = 0; i < SPECS.length; i++) {{
      const s = SPECS[i];
      const localT = t - s.delay;
      if (localT < 0) {{
        wraps[i].setAttribute('opacity', '0');
        blurs[i].setAttribute('stdDeviation', '0 0');
        continue;
      }}
      const p = clamp(localT / rushDur, 0, 1);
      const e = easeOutExpo(p);
      // Rush up from below (+240px) with velocity-proportional directional vertical blur
      const rushOffsetY = (1 - e) * 240;
      const velNorm = p < 1 ? Math.pow(1 - p, 2.2) : 0;
      const blurY = velNorm * 18.0;

      const floatY = p >= 1 ? Math.sin((localT - rushDur) * 2.1 + s.phase) * 6.5 : 0;
      const op = smoothstep(0.0, 0.14, p);

      wraps[i].setAttribute('opacity', op.toFixed(3));
      wraps[i].setAttribute(
        'transform',
        `translate(${{s.cx}}, ${{(s.cy + rushOffsetY + floatY).toFixed(2)}}) scale(${{s.sc}})`
      );
      blurs[i].setAttribute('stdDeviation', `0 ${{blurY.toFixed(2)}}`);
    }}
  }};
"""

    return _wrap_html_doc(
        title=f"Isometric Villa Cube 3D ({mode_norm})",
        width=width,
        height=height,
        body_html=body_html,
        extra_css="",
        script_body=script_body,
        hero_time_sec=hero_time_sec,
    )


# ==============================================================================
# ASSET 8: frosted_balance_scale_3d (440x320, balanced_slate | tilted_crimson)
# ==============================================================================

def build_frosted_balance_scale_3d(
    width: int = 440,
    height: int = 320,
    variant: str = "balanced_slate",
    hero_time_sec: float = 1.75,
    **_kwargs: Any,
) -> str:
    """
    Frosted glass card (feTurbulence fine grain + bevel border + ambient center
    glow + diagonal glass reflection sweep) with rigid-body gravity-locked balance
    pans holding mini cash stack (left) & mini house (right) — smooth damped
    leveling (0deg) for balanced_slate vs heavy house tilt (+12.5deg) for
    tilted_crimson!
    """
    v_norm = str(variant or "balanced_slate").strip().lower()
    if v_norm not in ("balanced_slate", "tilted_crimson"):
        v_norm = "balanced_slate"
    is_crimson = v_norm == "tilted_crimson"

    card_bg_top = "#2E1219" if is_crimson else "#1A2738"
    card_bg_bot = "#14080C" if is_crimson else "#0D1521"
    glow_core = "#FF3B4E" if is_crimson else "#93C5FD"
    glow_mid = "#9F1239" if is_crimson else "#38BDF8"
    rim_hi = "#FFE4E8" if is_crimson else "#F8FAFC"
    rim_mid = "#FB7185" if is_crimson else "#94A3B8"
    rim_lo = "#4C0519" if is_crimson else "#334155"
    metal_hi = "#FFE7EA" if is_crimson else "#F8FAFC"
    metal_mid = "#FCA5A5" if is_crimson else "#CBD5E1"
    metal_lo = "#9F1239" if is_crimson else "#475569"
    house_accent = "#FF6B7B" if is_crimson else "#E2E8F0"

    body_html = f"""
  <svg id="scene" viewBox="0 0 440 320" width="440" height="320">
    <defs>
      <filter id="cardDrop" x="-15%" y="-15%" width="130%" height="135%">
        <feDropShadow dx="0" dy="12" stdDeviation="12" flood-color="#04070D" flood-opacity="0.62" />
      </filter>

      <!-- Fine Frosted Acrylic Grain (feTurbulence) -->
      <filter id="frostedGrain" x="0%" y="0%" width="100%" height="100%">
        <feTurbulence type="fractalNoise" baseFrequency="0.86" numOctaves="3" seed="7" stitchTiles="stitch" result="noise" />
        <feColorMatrix in="noise" type="saturate" values="0" result="monoNoise" />
        <feComponentTransfer in="monoNoise">
          <feFuncA type="linear" slope="0.11" />
        </feComponentTransfer>
      </filter>

      <!-- Card Glass Base -->
      <linearGradient id="cardGlass" x1="12%" y1="0%" x2="88%" y2="100%">
        <stop offset="0%" stop-color="{card_bg_top}" stop-opacity="0.90" />
        <stop offset="100%" stop-color="{card_bg_bot}" stop-opacity="0.86" />
      </linearGradient>

      <!-- Card 135deg Bevel Border -->
      <linearGradient id="cardRim" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stop-color="{rim_hi}" stop-opacity="0.95" />
        <stop offset="36%" stop-color="{rim_mid}" stop-opacity="0.68" />
        <stop offset="68%" stop-color="{rim_lo}" stop-opacity="0.72" />
        <stop offset="100%" stop-color="{rim_hi}" stop-opacity="0.78" />
      </linearGradient>

      <!-- Ambient Center Glow -->
      <radialGradient id="centerGlow" cx="50%" cy="54%" r="54%">
        <stop offset="0%" stop-color="{glow_core}" stop-opacity="0.36" />
        <stop offset="52%" stop-color="{glow_mid}" stop-opacity="0.12" />
        <stop offset="100%" stop-color="{glow_mid}" stop-opacity="0" />
      </radialGradient>

      <!-- Diagonal Glass Reflection Sweep -->
      <linearGradient id="glassSweep" x1="0%" y1="0%" x2="100%" y2="0%">
        <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0" />
        <stop offset="38%" stop-color="#FFFFFF" stop-opacity="0.10" />
        <stop offset="50%" stop-color="#FFFFFF" stop-opacity="0.30" />
        <stop offset="62%" stop-color="#FFFFFF" stop-opacity="0.08" />
        <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0" />
      </linearGradient>

      <!-- 3D Scale Metallic Gradient -->
      <linearGradient id="scaleMetal" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stop-color="{metal_hi}" />
        <stop offset="48%" stop-color="{metal_mid}" />
        <stop offset="100%" stop-color="{metal_lo}" />
      </linearGradient>

      <!-- Mini Gold Cash Stack Gradient -->
      <linearGradient id="miniCash" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stop-color="#FFF7DF" />
        <stop offset="52%" stop-color="#DFC78E" />
        <stop offset="100%" stop-color="#9A824B" />
      </linearGradient>

      <!-- Mini Architectural House Gradient -->
      <linearGradient id="miniHouse" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stop-color="#FFFFFF" />
        <stop offset="45%" stop-color="{house_accent}" />
        <stop offset="100%" stop-color="{metal_lo}" />
      </linearGradient>

      <clipPath id="cardClip">
        <rect x="20" y="18" width="400" height="284" rx="28" />
      </clipPath>
    </defs>

    <!-- FROSTED GLASS CARD -->
    <g filter="url(#cardDrop)">
      <rect x="20" y="18" width="400" height="284" rx="28" fill="url(#cardGlass)" />
      <!-- Ambient Center Glow inside card -->
      <rect x="20" y="18" width="400" height="284" rx="28" fill="url(#centerGlow)" />
      <!-- Fine Frosted Crystalline Grain -->
      <g clip-path="url(#cardClip)">
        <rect x="20" y="18" width="400" height="284" filter="url(#frostedGrain)" opacity="0.85" />
        <!-- Top Gloss Glass Lip -->
        <path d="M 38,24 L 402,24" stroke="#FFFFFF" stroke-width="2.2" stroke-linecap="round" opacity="0.42" />
      </g>
      <!-- Bevel Luminous Border -->
      <rect x="20" y="18" width="400" height="284" rx="28" fill="none"
        stroke="url(#cardRim)" stroke-width="2.6" />
    </g>

    <!-- 3D METALLIC BALANCE SCALE -->
    <g id="scaleAssembly">
      <!-- Pedestal Base -->
      <ellipse cx="220" cy="264" rx="56" ry="8.5" fill="rgba(0,0,0,0.45)" />
      <path d="M 176,262 C 180,248 198,244 220,244 C 242,244 260,248 264,262 Z"
        fill="url(#scaleMetal)" stroke="{rim_hi}" stroke-width="1.2" stroke-opacity="0.7" />
      <rect x="192" y="238" width="56" height="8" rx="4" fill="url(#scaleMetal)" />

      <!-- Central Turned Pillar -->
      <rect x="214.5" y="88" width="11" height="154" rx="4.5" fill="url(#scaleMetal)" />
      <rect x="216.5" y="92" width="3" height="146" rx="1.5" fill="#FFFFFF" opacity="0.52" />

      <!-- PIVOTING BALANCE BEAM (Fulcrum at 220, 96) -->
      <g id="scaleBeam" transform="translate(220, 96)">
        <path d="M -112,-3 L -10,-6 L 10,-6 L 112,-3 L 112,3 L 10,5 L -10,5 L -112,3 Z"
          fill="url(#scaleMetal)" stroke="{rim_hi}" stroke-width="1.0" />
        <line x1="-106" y1="-2" x2="106" y2="-2" stroke="#FFFFFF" stroke-width="1.4" opacity="0.72" />
        <!-- End Pivot Rings -->
        <circle cx="-106" cy="0" r="5.5" fill="url(#scaleMetal)" stroke="#FFFFFF" stroke-width="1.2" />
        <circle cx="106" cy="0" r="5.5" fill="url(#scaleMetal)" stroke="#FFFFFF" stroke-width="1.2" />
      </g>

      <!-- Fulcrum Cap Jewel -->
      <circle cx="220" cy="96" r="10.5" fill="url(#scaleMetal)" stroke="#FFFFFF" stroke-width="1.5" />
      <circle cx="217" cy="93" r="3.2" fill="#FFFFFF" opacity="0.88" />
      <polygon points="220,74 225,85 215,85" fill="url(#scaleMetal)" />

      <!-- RIGID-BODY GRAVITY-LOCKED LEFT PAN (MINI CASH STACK) -->
      <g id="leftPan" transform="translate(114, 96)">
        <!-- Twin Vertical Suspension Chains -->
        <line x1="0" y1="0" x2="-36" y2="86" stroke="url(#scaleMetal)" stroke-width="2.0" opacity="0.88" />
        <line x1="0" y1="0" x2="36" y2="86" stroke="url(#scaleMetal)" stroke-width="2.0" opacity="0.88" />
        <line x1="0" y1="0" x2="0" y2="86" stroke="url(#scaleMetal)" stroke-width="1.1" opacity="0.45" />
        <!-- Sculpted Mini Cash Stack resting on Tray -->
        <g transform="translate(0, 56)">
          <rect x="-27" y="13" width="54" height="17" rx="3.5" fill="#9E8B5B" stroke="#4D4226" stroke-width="1" />
          <rect x="-29" y="6" width="58" height="18" rx="3.5" fill="url(#miniCash)" stroke="#6D5C34" stroke-width="1.1" />
          <rect x="-31" y="-1" width="62" height="19" rx="3.5" fill="url(#miniCash)" stroke="#FFF7DF" stroke-width="1.2" />
          <rect x="-25" y="3" width="50" height="11" rx="2" fill="#18212E" stroke="#DFC78E" stroke-width="0.9" />
          <ellipse cx="0" cy="8.5" rx="7" ry="4.5" fill="#FFF7DF" />
          <text x="0" y="11.5" text-anchor="middle" font-size="8.5" font-weight="800" fill="#18212E">$</text>
        </g>
        <!-- Balance Saucer Tray -->
        <path d="M -44,85 L 44,85 C 39,98 22,102 0,102 C -22,102 -39,98 -44,85 Z"
          fill="url(#scaleMetal)" stroke="#FFFFFF" stroke-width="1.3" />
        <line x1="-38" y1="87" x2="38" y2="87" stroke="#FFFFFF" stroke-width="1.6" opacity="0.72" />
      </g>

      <!-- RIGID-BODY GRAVITY-LOCKED RIGHT PAN (MINI ARCHITECTURAL HOUSE) -->
      <g id="rightPan" transform="translate(326, 96)">
        <!-- Twin Vertical Suspension Chains -->
        <line x1="0" y1="0" x2="-36" y2="86" stroke="url(#scaleMetal)" stroke-width="2.0" opacity="0.88" />
        <line x1="0" y1="0" x2="36" y2="86" stroke="url(#scaleMetal)" stroke-width="2.0" opacity="0.88" />
        <line x1="0" y1="0" x2="0" y2="86" stroke="url(#scaleMetal)" stroke-width="1.1" opacity="0.45" />
        <!-- Sculpted Mini Architectural House resting on Tray -->
        <g transform="translate(0, 44)">
          <rect x="-24" y="14" width="48" height="27" rx="2" fill="url(#miniHouse)" stroke="#FFFFFF" stroke-width="1.1" />
          <polygon points="-31,16 0,-8 31,16 25,20 0,0 -25,20" fill="url(#miniHouse)" stroke="#FFFFFF" stroke-width="1.2" />
          <!-- Door & Warm Windows -->
          <rect x="-6" y="24" width="12" height="17" rx="1.5" fill="#111827" />
          <rect x="-19" y="21" width="9" height="9" rx="1.2" fill="#FDE047" />
          <rect x="10" y="21" width="9" height="9" rx="1.2" fill="#FDE047" />
        </g>
        <!-- Balance Saucer Tray -->
        <path d="M -44,85 L 44,85 C 39,98 22,102 0,102 C -22,102 -39,98 -44,85 Z"
          fill="url(#scaleMetal)" stroke="#FFFFFF" stroke-width="1.3" />
        <line x1="-38" y1="87" x2="38" y2="87" stroke="#FFFFFF" stroke-width="1.6" opacity="0.72" />
      </g>
    </g>

    <!-- DIAGONAL GLASS REFLECTION SWEEP (Clipped to Card) -->
    <g clip-path="url(#cardClip)" pointer-events="none">
      <g transform="rotate(24 220 160)">
        <rect id="glassSweepRect" x="-180" y="-90" width="170" height="500" fill="url(#glassSweep)" />
      </g>
    </g>
  </svg>
"""

    script_body = f"""
  const VARIANT = {json.dumps(v_norm)};
  const scaleBeam = document.getElementById('scaleBeam');
  const leftPan = document.getElementById('leftPan');
  const rightPan = document.getElementById('rightPan');
  const glassSweepRect = document.getElementById('glassSweepRect');

  const CX = 220;
  const CY = 96;
  const ARM_L = 106;

  window.__setFrame = function(frameIdx, totalFrames, fps) {{
    const t = resolveTime(frameIdx, totalFrames, fps, HERO_TIME);

    let thetaDeg = 0.0;
    let swayDeg = 0.0;

    if (VARIANT === 'balanced_slate') {{
      // Smooth damped leveling to exact 0deg equilibrium
      thetaDeg = -7.5 * Math.exp(-2.8 * t) * Math.cos(5.4 * t);
      swayDeg = 2.4 * Math.exp(-3.0 * t) * Math.sin(5.4 * t);
    }} else {{
      // Heavy house tilt (+12.5deg) with easeOutBack settle + tiny pan pendulum damping
      const pTilt = clamp(t / 0.85, 0, 1);
      const eTilt = easeOutBack(pTilt, 1.3);
      thetaDeg = 12.5 * eTilt + Math.sin(t * 2.2) * 0.35;
      swayDeg = -3.8 * Math.exp(-2.4 * Math.max(0, t - 0.15)) * Math.sin(6.2 * t);
    }}

    const rad = thetaDeg * DEG;
    const xL = CX - ARM_L * Math.cos(rad);
    const yL = CY - ARM_L * Math.sin(rad);
    const xR = CX + ARM_L * Math.cos(rad);
    const yR = CY + ARM_L * Math.sin(rad);

    scaleBeam.setAttribute('transform', `translate(${{CX}}, ${{CY}}) rotate(${{thetaDeg.toFixed(3)}})`);
    // Gravity-locked rigid-body pans: translation tracks beam tips, rotation stays near 0deg!
    leftPan.setAttribute('transform', `translate(${{xL.toFixed(2)}}, ${{yL.toFixed(2)}}) rotate(${{swayDeg.toFixed(3)}})`);
    rightPan.setAttribute('transform', `translate(${{xR.toFixed(2)}}, ${{yR.toFixed(2)}}) rotate(${{swayDeg.toFixed(3)}})`);

    // Smooth diagonal glass reflection sweep
    const swPhase = (t * 0.36 + 0.82) % 1.0;
    const swX = lerp(-180, 480, easeInOutCubic(swPhase));
    glassSweepRect.setAttribute('x', swX.toFixed(2));
  }};
"""

    return _wrap_html_doc(
        title=f"Frosted Balance Scale 3D ({v_norm})",
        width=width,
        height=height,
        body_html=body_html,
        extra_css="",
        script_body=script_body,
        hero_time_sec=hero_time_sec,
    )


# ==============================================================================
# ASSET 9: beveled_glass_clock_3d (420x420)
# ==============================================================================

def build_beveled_glass_clock_3d(
    width: int = 420,
    height: int = 420,
    hero_time_sec: float = 1.55,
    **_kwargs: Any,
) -> str:
    """
    Brushed metallic outer bezel (135deg) + inverted inner chamfer (315deg) +
    recessed frosted dial with inner depth shadow + domed crystal top-left
    specular crescent + 12 crisp hour markers + 3D 2-tone tapered hands with
    drop shadow + accelerating time-lapse spin (w0*t + a*t^2.25) + 4 motion-blur
    ghost trails!
    """
    # Generate 12 hour markers + 48 minute ticks
    ticks_parts: list[str] = []
    for i in range(60):
        ang = i * 6.0
        if i % 5 == 0:
            is_cardinal = i % 15 == 0
            w = 7.4 if is_cardinal else 4.4
            h = 22.0 if is_cardinal else 14.5
            y = 76.0
            ticks_parts.append(
                f'      <g transform="rotate({ang:.1f} 210 210)">'
                f'<rect x="{210 - w/2 + 1.2:.2f}" y="{y + 1.8:.2f}" width="{w:.2f}" height="{h:.2f}" rx="2" fill="#070B12" opacity="0.55" />'
                f'<rect x="{210 - w/2:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" rx="2" fill="url(#markerMetal)" stroke="#FFFFFF" stroke-width="0.6" />'
                f'</g>'
            )
        else:
            ticks_parts.append(
                f'      <line x1="210" y1="77" x2="210" y2="83.5" stroke="#CBD5E1" stroke-width="1.4" opacity="0.45" transform="rotate({ang:.1f} 210 210)" />'
            )
    ticks_markup = "\n".join(ticks_parts)

    ghosts_markup = "\n".join(
        f"""      <g id="minGhost_{i}" opacity="0">
        <polygon points="205.5,222 214.5,222 211.6,96 208.4,96" fill="#E2F1FF" />
      </g>"""
        for i in range(4)
    )

    body_html = f"""
  <svg id="scene" viewBox="0 0 420 420" width="420" height="420">
    <defs>
      <filter id="clockDrop" x="-18%" y="-18%" width="136%" height="136%">
        <feDropShadow dx="0" dy="16" stdDeviation="14" flood-color="#030712" flood-opacity="0.68" />
      </filter>
      <filter id="handShadow" x="-30%" y="-30%" width="160%" height="160%">
        <feDropShadow dx="5" dy="7" stdDeviation="3.2" flood-color="#020617" flood-opacity="0.62" />
      </filter>
      <filter id="dialGrain">
        <feTurbulence type="fractalNoise" baseFrequency="0.92" numOctaves="2" seed="11" result="n" />
        <feColorMatrix in="n" type="saturate" values="0" result="mn" />
        <feComponentTransfer in="mn"><feFuncA type="linear" slope="0.08" /></feComponentTransfer>
      </filter>

      <!-- Brushed Metallic Outer Bezel (135deg) -->
      <linearGradient id="bezel135" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stop-color="#FFFFFF" />
        <stop offset="22%" stop-color="#CBD5E1" />
        <stop offset="48%" stop-color="#475569" />
        <stop offset="68%" stop-color="#94A3B8" />
        <stop offset="86%" stop-color="#1E293B" />
        <stop offset="100%" stop-color="#E2E8F0" />
      </linearGradient>

      <!-- Inverted Inner Chamfer (315deg) -->
      <linearGradient id="chamfer315" x1="100%" y1="100%" x2="0%" y2="0%">
        <stop offset="0%" stop-color="#FFFFFF" />
        <stop offset="26%" stop-color="#CBD5E1" />
        <stop offset="56%" stop-color="#334155" />
        <stop offset="84%" stop-color="#0F172A" />
        <stop offset="100%" stop-color="#475569" />
      </linearGradient>

      <!-- Recessed Frosted Glass Dial -->
      <radialGradient id="dialFrosted" cx="44%" cy="38%" r="62%">
        <stop offset="0%" stop-color="#475569" stop-opacity="0.58" />
        <stop offset="58%" stop-color="#1E293B" stop-opacity="0.78" />
        <stop offset="88%" stop-color="#0F172A" stop-opacity="0.90" />
        <stop offset="100%" stop-color="#020617" stop-opacity="0.96" />
      </radialGradient>

      <!-- Recessed Dial Inner Depth Shadow Ring -->
      <radialGradient id="dialInnerShadow" cx="50%" cy="50%" r="50%">
        <stop offset="76%" stop-color="#000000" stop-opacity="0" />
        <stop offset="93%" stop-color="#020617" stop-opacity="0.55" />
        <stop offset="100%" stop-color="#000000" stop-opacity="0.85" />
      </radialGradient>

      <!-- Marker Metallic Bevel -->
      <linearGradient id="markerMetal" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stop-color="#FFFFFF" />
        <stop offset="55%" stop-color="#CBD5E1" />
        <stop offset="100%" stop-color="#64748B" />
      </linearGradient>

      <!-- Domed Crystal Top-Left Specular Crescent -->
      <linearGradient id="crystalDome" x1="12%" y1="6%" x2="72%" y2="76%">
        <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.56" />
        <stop offset="42%" stop-color="#E2F1FF" stop-opacity="0.18" />
        <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0" />
      </linearGradient>

      <!-- Turned Chrome Pinion Cap -->
      <radialGradient id="pinionCap" cx="34%" cy="30%" r="68%">
        <stop offset="0%" stop-color="#FFFFFF" />
        <stop offset="44%" stop-color="#CBD5E1" />
        <stop offset="82%" stop-color="#475569" />
        <stop offset="100%" stop-color="#0F172A" />
      </radialGradient>

      <clipPath id="dialClip">
        <circle cx="210" cy="210" r="142" />
      </clipPath>
    </defs>

    <g id="clockRoot" transform="translate(210, 210)" filter="url(#clockDrop)">
      <g transform="translate(-210, -210)">
        <!-- Outer Brushed Metallic Bezel (135deg) -->
        <circle cx="210" cy="210" r="178" fill="url(#bezel135)" stroke="#F8FAFC" stroke-width="1.6" stroke-opacity="0.65" />
        <circle cx="210" cy="210" r="171" fill="none" stroke="#1E293B" stroke-width="1.2" opacity="0.48" />

        <!-- Inverted Inner Chamfer (315deg) -->
        <circle cx="210" cy="210" r="156" fill="url(#chamfer315)" />

        <!-- Recessed Frosted Glass Dial -->
        <circle cx="210" cy="210" r="142" fill="url(#dialFrosted)" />
        <g clip-path="url(#dialClip)">
          <rect x="66" y="66" width="288" height="288" filter="url(#dialGrain)" />
          <!-- Subtle Concentric Horology Chapter Ring -->
          <circle cx="210" cy="210" r="126" fill="none" stroke="#E2E8F0" stroke-width="0.9" opacity="0.22" />
          <circle cx="210" cy="210" r="76" fill="none" stroke="#E2E8F0" stroke-width="0.7" opacity="0.16" />
        </g>
        <!-- Inner Depth Shadow -->
        <circle cx="210" cy="210" r="142" fill="url(#dialInnerShadow)" />

        <!-- 12 Crisp Hour Markers + Minute Track -->
{ticks_markup}

        <!-- 4 Motion-Blur Ghost Trails behind Minute Hand -->
{ghosts_markup}

        <!-- 3D 2-TONE TAPERED HOUR HAND (with drop shadow) -->
        <g id="hourHand" filter="url(#handShadow)">
          <!-- Left Bright Facet -->
          <polygon points="210,224 203.5,220 207.2,126 210,121" fill="#FFFFFF" />
          <!-- Right Shaded Facet -->
          <polygon points="210,224 216.5,220 212.8,126 210,121" fill="#64748B" />
        </g>

        <!-- 3D 2-TONE TAPERED MINUTE HAND (with drop shadow) -->
        <g id="minuteHand" filter="url(#handShadow)">
          <!-- Left Bright Facet -->
          <polygon points="210,232 204.8,228 208.2,94 210,88" fill="#FFFFFF" />
          <!-- Right Shaded Facet -->
          <polygon points="210,232 215.2,228 211.8,94 210,88" fill="#526075" />
        </g>

        <!-- Center Turned Chrome Pinion Cap -->
        <circle cx="210" cy="210" r="12" fill="url(#pinionCap)" stroke="#0F172A" stroke-width="1.2" />
        <circle cx="206.5" cy="206.5" r="3.4" fill="#FFFFFF" opacity="0.92" />

        <!-- Domed Crystal Top-Left Specular Crescent (above hands!) -->
        <g clip-path="url(#dialClip)" pointer-events="none">
          <path d="M 78,200 C 82,116 144,74 226,76 C 276,78 312,102 332,134
                   C 278,122 218,128 168,158 C 126,182 96,210 80,234 Z"
            fill="url(#crystalDome)" />
          <!-- Crisp Curved Top-Left Crystal Highlight Edge -->
          <path d="M 94,168 C 108,116 154,84 216,83" fill="none"
            stroke="#FFFFFF" stroke-width="3.0" stroke-linecap="round" opacity="0.62" />
          <!-- Bottom-Right Internal Glass Refraction Rim -->
          <path d="M 276,326 C 314,306 338,266 340,220" fill="none"
            stroke="#93C5FD" stroke-width="2.4" stroke-linecap="round" opacity="0.28" />
        </g>
      </g>
    </g>
  </svg>
"""

    script_body = """
  const clockRoot = document.getElementById('clockRoot');
  const hourHand = document.getElementById('hourHand');
  const minuteHand = document.getElementById('minuteHand');
  const ghosts = Array.from({ length: 4 }, (_, i) => document.getElementById(`minGhost_${i}`));
  const GHOST_OPS = [0.34, 0.22, 0.13, 0.06];

  const W0 = 95.0;     // initial deg/sec
  const ALPHA = 215.0; // accelerating time-lapse factor (t^2.25)

  function minAngleAt(t) {
    return 32.0 + W0 * t + ALPHA * Math.pow(Math.max(0, t), 2.25);
  }
  function minOmegaAt(t) {
    return W0 + 2.25 * ALPHA * Math.pow(Math.max(0.01, t), 1.25);
  }

  window.__setFrame = function(frameIdx, totalFrames, fps) {
    const t = resolveTime(frameIdx, totalFrames, fps, HERO_TIME);

    const pIn = easeOutBack(clamp(t / 0.42, 0, 1), 1.25);
    const floatY = Math.sin(t * 2.3) * 4.5;
    clockRoot.setAttribute(
      'transform',
      `translate(210, ${(210 + floatY).toFixed(2)}) scale(${lerp(0.84, 1.0, pIn).toFixed(4)})`
    );

    const thetaMin = minAngleAt(t);
    const thetaHr = 292.0 + (thetaMin - 32.0) / 12.0;
    const omega = minOmegaAt(t);

    minuteHand.setAttribute('transform', `rotate(${thetaMin.toFixed(3)} 210 210)`);
    hourHand.setAttribute('transform', `rotate(${thetaHr.toFixed(3)} 210 210)`);

    // 4 motion-blur ghost trails spaced proportionally to instantaneous angular speed
    const stepDeg = clamp(omega * 0.017, 4.0, 22.0);
    const trailGain = clamp((omega - 75.0) / 160.0, 0.25, 1.0);
    for (let i = 0; i < 4; i++) {
      const lagAngle = thetaMin - stepDeg * (i + 1);
      ghosts[i].setAttribute('transform', `rotate(${lagAngle.toFixed(3)} 210 210)`);
      ghosts[i].setAttribute('opacity', (GHOST_OPS[i] * trailGain).toFixed(3));
    }
  };
"""

    return _wrap_html_doc(
        title="Beveled Glass Clock 3D",
        width=width,
        height=height,
        body_html=body_html,
        extra_css="",
        script_body=script_body,
        hero_time_sec=hero_time_sec,
    )


# ==============================================================================
# ASSET 10: extruded_3d_pillar_chart (640x560)
# ==============================================================================

def build_extruded_3d_pillar_chart(
    width: int = 640,
    height: int = 560,
    left_label: str = "HÔM NAY",
    right_label: str = "NĂM SAU",
    pill_top: str = "Mong muốn",
    pill_bottom: str = "Ngân sách",
    hero_time_sec: float = 2.35,
    **_kwargs: Any,
) -> str:
    """
    Two volumetric cylindrical 3D shaded columns (HOM NAY steel_blue curved
    vertical specular #122332->#8BC0E6->#0C1824 vs NAM SAU zero-flicker
    cross-fading to crimson_alert #36060C->#FF7A87->#260307), glossy 3D floating
    pills ("Mong muon" & "Ngan sach") gliding in a parabolic arc from Left ->
    Right & morphing to glossy crimson, plus glowing 3D sculpted red X badge
    popping at apex!
    """
    l_lbl = _esc_html(left_label)
    r_lbl = _esc_html(right_label)
    p_top = _esc_html(pill_top)
    p_bot = _esc_html(pill_bottom)

    body_html = f"""
  <svg id="scene" viewBox="0 0 640 560" width="640" height="560">
    <defs>
      <filter id="colShadow" x="-25%" y="-20%" width="150%" height="150%">
        <feGaussianBlur stdDeviation="11" />
      </filter>
      <filter id="pillDrop" x="-20%" y="-30%" width="140%" height="180%">
        <feDropShadow dx="0" dy="8" stdDeviation="7" flood-color="#040812" flood-opacity="0.56" />
      </filter>
      <filter id="xBloom" x="-55%" y="-55%" width="210%" height="210%">
        <feGaussianBlur in="SourceGraphic" stdDeviation="10" result="xb" />
        <feColorMatrix in="xb" type="matrix"
          values="1.3 0 0 0 0.1  0 0.1 0 0 0  0 0 0.16 0 0  0 0 0 0.92 0" result="xRed" />
        <feMerge>
          <feMergeNode in="xRed" />
          <feMergeNode in="SourceGraphic" />
        </feMerge>
      </filter>

      <!-- Steel-Blue Cylindrical Column Gradient (#122332 -> #8BC0E6 -> #0C1824) -->
      <linearGradient id="steelCol" x1="0%" y1="50%" x2="100%" y2="50%">
        <stop offset="0%" stop-color="#122332" />
        <stop offset="20%" stop-color="#274E6E" />
        <stop offset="38%" stop-color="#8BC0E6" />
        <stop offset="50%" stop-color="#BCE0F8" />
        <stop offset="65%" stop-color="#37678E" />
        <stop offset="88%" stop-color="#152B3E" />
        <stop offset="100%" stop-color="#0C1824" />
      </linearGradient>
      <linearGradient id="steelCap" x1="18%" y1="0%" x2="82%" y2="100%">
        <stop offset="0%" stop-color="#A8D5F2" />
        <stop offset="48%" stop-color="#3B6E96" />
        <stop offset="100%" stop-color="#122332" />
      </linearGradient>

      <!-- Crimson-Alert Cylindrical Column Gradient (#36060C -> #FF7A87 -> #260307) -->
      <linearGradient id="crimsonCol" x1="0%" y1="50%" x2="100%" y2="50%">
        <stop offset="0%" stop-color="#36060C" />
        <stop offset="20%" stop-color="#9B0E1E" />
        <stop offset="38%" stop-color="#FF7A87" />
        <stop offset="50%" stop-color="#FFB4BC" />
        <stop offset="65%" stop-color="#D41429" />
        <stop offset="88%" stop-color="#5C0711" />
        <stop offset="100%" stop-color="#260307" />
      </linearGradient>
      <linearGradient id="crimsonCap" x1="18%" y1="0%" x2="82%" y2="100%">
        <stop offset="0%" stop-color="#FFA5AE" />
        <stop offset="48%" stop-color="#D9152B" />
        <stop offset="100%" stop-color="#36060C" />
      </linearGradient>

      <!-- Glossy White-Silver 3D Pill Surface -->
      <linearGradient id="pillWhiteGrad" x1="0%" y1="0%" x2="0%" y2="100%">
        <stop offset="0%" stop-color="#FFFFFF" />
        <stop offset="52%" stop-color="#E5ECF5" />
        <stop offset="100%" stop-color="#B8C5D6" />
      </linearGradient>
      <!-- Glossy Crimson 3D Pill Surface -->
      <linearGradient id="pillRedGrad" x1="0%" y1="0%" x2="0%" y2="100%">
        <stop offset="0%" stop-color="#FF6A79" />
        <stop offset="48%" stop-color="#DC142B" />
        <stop offset="100%" stop-color="#750714" />
      </linearGradient>
      <!-- Pill Top Gloss Dome -->
      <linearGradient id="pillGloss" x1="0%" y1="0%" x2="0%" y2="100%">
        <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.78" />
        <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0.04" />
      </linearGradient>

      <!-- 3D Sculpted Crimson X Badge -->
      <linearGradient id="xBadgeGrad" x1="15%" y1="5%" x2="85%" y2="95%">
        <stop offset="0%" stop-color="#FFB3BC" />
        <stop offset="36%" stop-color="#FF2A3E" />
        <stop offset="78%" stop-color="#C80C22" />
        <stop offset="100%" stop-color="#5E040F" />
      </linearGradient>

      <!-- Crimson Base Ambient Glow -->
      <radialGradient id="crimsonAmbient" cx="50%" cy="55%" r="50%">
        <stop offset="0%" stop-color="#FF2A3E" stop-opacity="0.34" />
        <stop offset="60%" stop-color="#9E0B1C" stop-opacity="0.10" />
        <stop offset="100%" stop-color="#36060C" stop-opacity="0" />
      </radialGradient>
    </defs>

    <!-- Crimson Alert Ambient Aura behind Right Pillar -->
    <ellipse id="crimsonAura" cx="452" cy="335" rx="155" ry="175" fill="url(#crimsonAmbient)" opacity="0" />

    <!-- Studio Contact Shadows under Columns -->
    <ellipse cx="188" cy="468" rx="92" ry="18" fill="#030710" opacity="0.68" filter="url(#colShadow)" />
    <ellipse cx="452" cy="468" rx="96" ry="18" fill="#090205" opacity="0.72" filter="url(#colShadow)" />

    <!-- Subtle Luminous Parabolic Flight Trail Arc -->
    <path id="flightArc" d="M 188,242 Q 320,90 452,190" fill="none"
      stroke="#FFD0D6" stroke-width="2.6" stroke-dasharray="7 6" stroke-linecap="round" opacity="0" />

    <!-- LEFT COLUMN: HOM NAY (Volumetric Steel Blue) -->
    <g id="leftColGroup">
      <path d="M 114,306 L 262,306 L 262,456 C 262,469 229,478 188,478 C 147,478 114,469 114,456 Z"
        fill="url(#steelCol)" />
      <!-- Curved Top Elliptical 3D Cap -->
      <ellipse cx="188" cy="306" rx="74" ry="17" fill="url(#steelCap)"
        stroke="#BCE0F8" stroke-width="1.6" stroke-opacity="0.85" />
      <path d="M 124,303 C 152,292 214,291 248,300" fill="none"
        stroke="#FFFFFF" stroke-width="2.6" stroke-linecap="round" opacity="0.72" />
      <!-- Vertical Specular Ribbon -->
      <rect x="164" y="324" width="16" height="142" rx="8" fill="#FFFFFF" opacity="0.18" />
    </g>

    <!-- RIGHT COLUMN: NAM SAU (Zero-Flicker Dual-Layer Cross-Fade: Steel Blue -> Crimson Alert) -->
    <g id="rightColGroup">
      <!-- Base Layer: Steel Blue -->
      <g id="rightColSteel">
        <path d="M 378,258 L 526,258 L 526,456 C 526,469 493,478 452,478 C 411,478 378,469 378,456 Z"
          fill="url(#steelCol)" />
        <ellipse cx="452" cy="258" rx="74" ry="17" fill="url(#steelCap)"
          stroke="#BCE0F8" stroke-width="1.6" stroke-opacity="0.85" />
        <path d="M 388,255 C 416,244 478,243 512,252" fill="none"
          stroke="#FFFFFF" stroke-width="2.6" stroke-linecap="round" opacity="0.72" />
      </g>

      <!-- Overlay Layer: Crimson Alert (opacity cross-fade 0 -> 1, zero flicker) -->
      <g id="rightColCrimson" opacity="0">
        <path d="M 378,258 L 526,258 L 526,456 C 526,469 493,478 452,478 C 411,478 378,469 378,456 Z"
          fill="url(#crimsonCol)" />
        <ellipse cx="452" cy="258" rx="74" ry="17" fill="url(#crimsonCap)"
          stroke="#FFC2C8" stroke-width="1.8" stroke-opacity="0.92" />
        <path d="M 388,255 C 416,244 478,243 512,252" fill="none"
          stroke="#FFFFFF" stroke-width="2.8" stroke-linecap="round" opacity="0.84" />
        <rect x="428" y="276" width="16" height="190" rx="8" fill="#FFFFFF" opacity="0.22" />
      </g>
    </g>

    <!-- COLUMN LABELS -->
    <g font-family="'Be Vietnam Pro', 'Montserrat', 'DejaVu Sans', sans-serif" font-weight="800"
       font-size="22" letter-spacing="1.8" text-anchor="middle">
      <text x="188" y="518" fill="#050911" dx="0" dy="2">{l_lbl}</text>
      <text x="188" y="518" fill="#E2EEFA">{l_lbl}</text>
      <text x="452" y="518" fill="#050911" dx="0" dy="2">{r_lbl}</text>
      <text id="rightLabelTxt" x="452" y="518" fill="#E2EEFA">{r_lbl}</text>
    </g>

    <!-- FLOATING GLOSSY 3D PILL 1: "Mong muon" (Zero-flicker white -> crimson cross-fade) -->
    <g id="pillTopGroup" transform="translate(188, 212)" filter="url(#pillDrop)">
      <!-- White Glossy State -->
      <g id="pillTopWhite">
        <rect x="-92" y="-22" width="184" height="44" rx="22"
          fill="url(#pillWhiteGrad)" stroke="#FFFFFF" stroke-width="1.6" />
        <rect x="-82" y="-19" width="164" height="17" rx="8.5" fill="url(#pillGloss)" />
        <text x="0" y="7" text-anchor="middle" font-size="18.5" font-weight="800"
          font-family="'Be Vietnam Pro', 'Montserrat', 'DejaVu Sans', sans-serif" fill="#132234">{p_top}</text>
      </g>
      <!-- Crimson Glossy State -->
      <g id="pillTopRed" opacity="0">
        <rect x="-92" y="-22" width="184" height="44" rx="22"
          fill="url(#pillRedGrad)" stroke="#FFB5BC" stroke-width="1.8" />
        <rect x="-82" y="-19" width="164" height="17" rx="8.5" fill="url(#pillGloss)" />
        <text x="0" y="7" text-anchor="middle" font-size="18.5" font-weight="800"
          font-family="'Be Vietnam Pro', 'Montserrat', 'DejaVu Sans', sans-serif" fill="#FFFFFF">{p_top}</text>
      </g>
    </g>

    <!-- FLOATING GLOSSY 3D PILL 2: "Ngan sach" -->
    <g id="pillBotGroup" transform="translate(188, 264)" filter="url(#pillDrop)">
      <!-- White Glossy State -->
      <g id="pillBotWhite">
        <rect x="-92" y="-22" width="184" height="44" rx="22"
          fill="url(#pillWhiteGrad)" stroke="#FFFFFF" stroke-width="1.6" />
        <rect x="-82" y="-19" width="164" height="17" rx="8.5" fill="url(#pillGloss)" />
        <text x="0" y="7" text-anchor="middle" font-size="18.5" font-weight="800"
          font-family="'Be Vietnam Pro', 'Montserrat', 'DejaVu Sans', sans-serif" fill="#132234">{p_bot}</text>
      </g>
      <!-- Crimson Glossy State -->
      <g id="pillBotRed" opacity="0">
        <rect x="-92" y="-22" width="184" height="44" rx="22"
          fill="url(#pillRedGrad)" stroke="#FFB5BC" stroke-width="1.8" />
        <rect x="-82" y="-19" width="164" height="17" rx="8.5" fill="url(#pillGloss)" />
        <text x="0" y="7" text-anchor="middle" font-size="18.5" font-weight="800"
          font-family="'Be Vietnam Pro', 'Montserrat', 'DejaVu Sans', sans-serif" fill="#FFFFFF">{p_bot}</text>
      </g>
    </g>

    <!-- GLOWING 3D SCULPTED RED X BADGE AT APEX -->
    <g id="xBadgeGroup" transform="translate(452, 86) scale(0)" filter="url(#xBloom)">
      <!-- Extruded Dark Crimson Depth Backing -->
      <g transform="translate(2.5, 4.0)" opacity="0.85">
        <rect x="-34" y="-9.5" width="68" height="19" rx="9.5" transform="rotate(45)" fill="#4A040C" />
        <rect x="-34" y="-9.5" width="68" height="19" rx="9.5" transform="rotate(-45)" fill="#4A040C" />
      </g>
      <!-- Sculpted Glossy Red Cross -->
      <rect x="-34" y="-9.5" width="68" height="19" rx="9.5" transform="rotate(45)"
        fill="url(#xBadgeGrad)" stroke="#FFC4CB" stroke-width="1.5" />
      <rect x="-34" y="-9.5" width="68" height="19" rx="9.5" transform="rotate(-45)"
        fill="url(#xBadgeGrad)" stroke="#FFC4CB" stroke-width="1.5" />
      <!-- Top-Left CNC White Specular Highlights -->
      <line x1="-22" y1="-22" x2="-4" y2="-4" stroke="#FFFFFF" stroke-width="3.2" stroke-linecap="round" opacity="0.88" />
      <line x1="22" y1="-22" x2="6" y2="-6" stroke="#FFFFFF" stroke-width="2.6" stroke-linecap="round" opacity="0.72" />
    </g>
  </svg>
"""

    script_body = """
  const leftColGroup = document.getElementById('leftColGroup');
  const rightColGroup = document.getElementById('rightColGroup');
  const rightColCrimson = document.getElementById('rightColCrimson');
  const crimsonAura = document.getElementById('crimsonAura');
  const rightLabelTxt = document.getElementById('rightLabelTxt');
  const flightArc = document.getElementById('flightArc');

  const pillTopGroup = document.getElementById('pillTopGroup');
  const pillTopRed = document.getElementById('pillTopRed');
  const pillBotGroup = document.getElementById('pillBotGroup');
  const pillBotRed = document.getElementById('pillBotRed');
  const xBadgeGroup = document.getElementById('xBadgeGroup');

  function parabolicPos(t, t0, t1, x0, y0, x1, y1, arcH) {
    const p = clamp((t - t0) / Math.max(1e-4, t1 - t0), 0, 1);
    const e = easeInOutCubic(p);
    const x = lerp(x0, x1, e);
    const y = lerp(y0, y1, e) - arcH * 4.0 * e * (1.0 - e);
    const tilt = Math.sin(e * Math.PI) * -5.5;
    return { x, y, p, e, tilt };
  }

  window.__setFrame = function(frameIdx, totalFrames, fps) {
    const t = resolveTime(frameIdx, totalFrames, fps, HERO_TIME);

    // 1. Columns rise smoothly from base y=468 (0 .. 0.48s)
    const pColL = easeOutCubic(clamp(t / 0.44, 0, 1));
    const pColR = easeOutCubic(clamp((t - 0.08) / 0.44, 0, 1));
    leftColGroup.setAttribute('transform', `translate(0, 468) scale(1, ${pColL.toFixed(4)}) translate(0, -468)`);
    rightColGroup.setAttribute('transform', `translate(0, 468) scale(1, ${pColR.toFixed(4)}) translate(0, -468)`);

    // 2. Glossy pills glide in parabolic arc Left (188) -> Right (452)
    // "Mong muon" leads slightly (-0.08s) over "Ngan sach"
    const topPos = parabolicPos(t, 0.56, 1.66, 188, 212, 452, 162, 110);
    const botPos = parabolicPos(t, 0.64, 1.74, 188, 264, 452, 214, 96);

    const pillIn = easeOutBack(clamp((t - 0.16) / 0.34, 0, 1), 1.25);
    const hoverTop = t > 1.7 ? Math.sin((t - 1.7) * 3.0) * 2.8 : 0;
    const hoverBot = t > 1.75 ? Math.sin((t - 1.75) * 3.0 + 0.5) * 2.8 : 0;

    pillTopGroup.setAttribute(
      'transform',
      `translate(${topPos.x.toFixed(2)}, ${(topPos.y + hoverTop).toFixed(2)}) rotate(${topPos.tilt.toFixed(2)}) scale(${pillIn.toFixed(4)})`
    );
    pillBotGroup.setAttribute(
      'transform',
      `translate(${botPos.x.toFixed(2)}, ${(botPos.y + hoverBot).toFixed(2)}) rotate(${botPos.tilt.toFixed(2)}) scale(${pillIn.toFixed(4)})`
    );

    // 3. Zero-flicker opacity cross-fade to crimson_alert (1.30 .. 1.92s)
    const redBlendTop = smoothstep(1.22, 1.72, t);
    const redBlendBot = smoothstep(1.30, 1.80, t);
    const redBlendCol = smoothstep(1.35, 1.92, t);

    pillTopRed.setAttribute('opacity', redBlendTop.toFixed(3));
    pillBotRed.setAttribute('opacity', redBlendBot.toFixed(3));
    rightColCrimson.setAttribute('opacity', redBlendCol.toFixed(3));
    crimsonAura.setAttribute('opacity', (redBlendCol * (0.88 + 0.12 * Math.sin(t * 4.5))).toFixed(3));
    rightLabelTxt.setAttribute('fill', redBlendCol > 0.55 ? '#FFD4D9' : '#E2EEFA');

    // Subtle dashed parabolic trajectory guide arc
    const arcOp = smoothstep(0.65, 1.15, t) * 0.62;
    flightArc.setAttribute('opacity', arcOp.toFixed(3));

    // 4. Glowing 3D sculpted red X badge pops at apex (1.72 .. 2.14s)
    const pX = clamp((t - 1.72) / 0.42, 0, 1);
    const scX = pX <= 0 ? 0 : easeOutBack(pX, 1.75) * (1.0 + 0.04 * Math.sin(Math.max(0, t - 2.14) * 5.2));
    xBadgeGroup.setAttribute('transform', `translate(452, 86) scale(${scX.toFixed(4)})`);
  };
"""

    return _wrap_html_doc(
        title="Extruded 3D Pillar Chart",
        width=width,
        height=height,
        body_html=body_html,
        extra_css="",
        script_body=script_body,
        hero_time_sec=hero_time_sec,
    )


# ==============================================================================
# ASSET 11: neon_3d_map_pin_capsule (460x480)
# ==============================================================================

def build_neon_3d_map_pin_capsule(
    width: int = 460,
    height: int = 480,
    label_text: str = "VỊ TRÍ TRUNG TÂM",
    accent_hex: str = "#A855F7",
    hero_time_sec: float = 1.25,
    **_kwargs: Any,
) -> str:
    """Glossy purple 3D tear-drop map pin + pulsing ground ripple + glass gradient pill."""
    lbl = _esc_html(label_text or "VỊ TRÍ TRUNG TÂM")
    acc = _esc_html(accent_hex or "#A855F7")
    body_html = f"""
  <svg id="scene" viewBox="0 0 460 480" width="{width}" height="{height}">
    <defs>
      <radialGradient id="pinBody" cx="34%" cy="28%" r="72%">
        <stop offset="0%" stop-color="#F3E8FF" />
        <stop offset="22%" stop-color="#C084FC" />
        <stop offset="56%" stop-color="{acc}" />
        <stop offset="86%" stop-color="#6B21A8" />
        <stop offset="100%" stop-color="#2E1065" />
      </radialGradient>
      <linearGradient id="pinRim" x1="15%" y1="5%" x2="85%" y2="95%">
        <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.92" />
        <stop offset="45%" stop-color="#D8B4FE" stop-opacity="0.45" />
        <stop offset="100%" stop-color="#581C87" stop-opacity="0.85" />
      </linearGradient>
      <radialGradient id="pinHole" cx="42%" cy="38%" r="60%">
        <stop offset="0%" stop-color="#1E1B4B" />
        <stop offset="70%" stop-color="#0F0B24" />
        <stop offset="100%" stop-color="#3B0764" />
      </radialGradient>
      <radialGradient id="pinCoreOrb" cx="35%" cy="30%" r="65%">
        <stop offset="0%" stop-color="#FFFFFF" />
        <stop offset="45%" stop-color="#E9D5FF" />
        <stop offset="100%" stop-color="#9333EA" />
      </radialGradient>
      <radialGradient id="ambientGlow" cx="50%" cy="46%" r="48%">
        <stop offset="0%" stop-color="{acc}" stop-opacity="0.46" />
        <stop offset="60%" stop-color="#7C3AED" stop-opacity="0.16" />
        <stop offset="100%" stop-color="#7C3AED" stop-opacity="0" />
      </radialGradient>
      <linearGradient id="pillGlass" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stop-color="#3B1D6E" stop-opacity="0.88" />
        <stop offset="55%" stop-color="#1A1033" stop-opacity="0.92" />
        <stop offset="100%" stop-color="#0E091F" stop-opacity="0.95" />
      </linearGradient>
      <linearGradient id="pillBorder" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stop-color="#F5D0FE" stop-opacity="0.88" />
        <stop offset="50%" stop-color="{acc}" stop-opacity="0.65" />
        <stop offset="100%" stop-color="#38BDF8" stop-opacity="0.55" />
      </linearGradient>
      <linearGradient id="sheenGrad" x1="0%" y1="0%" x2="100%" y2="0%">
        <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0" />
        <stop offset="50%" stop-color="#FFFFFF" stop-opacity="0.46" />
        <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0" />
      </linearGradient>
      <clipPath id="pillClip">
        <rect x="42" y="366" width="376" height="72" rx="36" />
      </clipPath>
      <filter id="pinBloom" x="-30%" y="-30%" width="160%" height="160%">
        <feDropShadow dx="0" dy="16" stdDeviation="16" flood-color="#7C3AED" flood-opacity="0.48" />
      </filter>
    </defs>

    <!-- Ambient backdrop halo -->
    <ellipse id="halo" cx="230" cy="196" rx="164" ry="150" fill="url(#ambientGlow)" />

    <!-- Ground contact AO + radar ripples -->
    <ellipse id="aoShadow" cx="230" cy="330" rx="68" ry="16" fill="#090514" opacity="0.68" />
    <ellipse id="ripple1" cx="230" cy="330" rx="52" ry="14" fill="none" stroke="#D8B4FE" stroke-width="2.6" opacity="0.7" />
    <ellipse id="ripple2" cx="230" cy="330" rx="92" ry="23" fill="none" stroke="{acc}" stroke-width="2.0" opacity="0.4" />

    <!-- Sculpted 3D Teardrop Map Pin -->
    <g id="pinRig" filter="url(#pinBloom)">
      <!-- Depth extrusion rim -->
      <path d="M 230,52 C 160,52 108,106 108,174 C 108,246 212,318 227,334 C 229,336 231,336 233,334 C 248,318 352,246 352,174 C 352,106 300,52 230,52 Z"
        fill="#3B0764" transform="translate(0, 7)" opacity="0.88" />
      <!-- Main volumetric shell -->
      <path d="M 230,48 C 160,48 108,102 108,170 C 108,242 212,314 227,330 C 229,332 231,332 233,330 C 248,314 352,242 352,170 C 352,102 300,48 230,48 Z"
        fill="url(#pinBody)" stroke="url(#pinRim)" stroke-width="3.2" />
      <!-- 315deg studio softbox specular crescent -->
      <path d="M 142,158 C 142,110 176,74 224,68 C 194,82 168,112 162,154 C 158,174 142,172 142,158 Z"
        fill="#FFFFFF" opacity="0.48" />
      <!-- Recessed dark-glass inner socket -->
      <circle cx="230" cy="166" r="56" fill="url(#pinHole)" stroke="#E9D5FF" stroke-opacity="0.55" stroke-width="3.0" />
      <!-- Glowing pearl inner core orb -->
      <circle id="coreOrb" cx="230" cy="166" r="30" fill="url(#pinCoreOrb)" />
      <ellipse cx="220" cy="154" rx="10" ry="6" fill="#FFFFFF" opacity="0.85" transform="rotate(-28 220 154)" />
    </g>

    <!-- Floating Frosted-Glass Gradient Pill Label -->
    <g id="pillRig">
      <rect x="42" y="366" width="376" height="72" rx="36" fill="url(#pillGlass)"
        stroke="url(#pillBorder)" stroke-width="2.4" />
      <rect x="46" y="370" width="368" height="24" rx="12" fill="#FFFFFF" opacity="0.08" />
      <g clip-path="url(#pillClip)">
        <rect id="pillSheen" x="-120" y="356" width="110" height="96" fill="url(#sheenGrad)" transform="skewX(-22)" />
      </g>
      <circle cx="80" cy="402" r="8" fill="#E879F9" />
      <text x="240" y="411" text-anchor="middle" font-size="25" font-weight="800"
        letter-spacing="0.8" fill="#FFFFFF">{lbl}</text>
    </g>
  </svg>
"""
    script_body = """
  const pinRig = document.getElementById('pinRig');
  const pillRig = document.getElementById('pillRig');
  const pillSheen = document.getElementById('pillSheen');
  const ripple1 = document.getElementById('ripple1');
  const ripple2 = document.getElementById('ripple2');
  const aoShadow = document.getElementById('aoShadow');
  const coreOrb = document.getElementById('coreOrb');

  window.__setFrame = function(frameIdx, totalFrames, fps) {
    const t = resolveTime(frameIdx, totalFrames, fps, HERO_TIME);
    const enterPin = easeOutBack(clamp(t / 0.55, 0, 1), 1.45);
    const bob = Math.sin(t * 2.8) * 7.5;
    const dropY = lerp(-46, 0, enterPin) + bob;
    const sc = lerp(0.55, 1.0, clamp(enterPin, 0, 1.15));
    pinRig.setAttribute('transform', `translate(230, ${(190 + dropY).toFixed(2)}) scale(${sc.toFixed(4)}) translate(-230, -190)`);

    const aoScale = 1.0 - bob * 0.012;
    aoShadow.setAttribute('rx', (64 * aoScale).toFixed(2));
    aoShadow.setAttribute('opacity', (0.52 + 0.18 * (1 - clamp(bob / 10, -1, 1))).toFixed(3));

    const r1 = (t * 0.85) % 1.0;
    const r2 = ((t * 0.85) + 0.5) % 1.0;
    ripple1.setAttribute('rx', lerp(36, 128, r1).toFixed(2));
    ripple1.setAttribute('ry', lerp(10, 32, r1).toFixed(2));
    ripple1.setAttribute('opacity', ((1 - r1) * 0.78).toFixed(3));
    ripple2.setAttribute('rx', lerp(36, 128, r2).toFixed(2));
    ripple2.setAttribute('ry', lerp(10, 32, r2).toFixed(2));
    ripple2.setAttribute('opacity', ((1 - r2) * 0.78).toFixed(3));

    const coreR = 28 + 3.2 * Math.sin(t * 4.4);
    coreOrb.setAttribute('r', coreR.toFixed(2));

    const enterPill = easeOutCubic(clamp((t - 0.20) / 0.42, 0, 1));
    pillRig.setAttribute('transform', `translate(0, ${(lerp(24, 0, enterPill)).toFixed(2)})`);
    pillRig.setAttribute('opacity', enterPill.toFixed(3));

    const sheenX = lerp(-120, 560, ((t * 0.52) % 1.0));
    pillSheen.setAttribute('x', sheenX.toFixed(2));
  };
"""
    return _wrap_html_doc(
        title="Neon 3D Map Pin Capsule",
        width=width,
        height=height,
        body_html=body_html,
        extra_css="",
        script_body=script_body,
        hero_time_sec=hero_time_sec,
    )


# ==============================================================================
# ASSET 12: neon_3d_amenity_badge_capsule (460x480)
# ==============================================================================

def build_neon_3d_amenity_badge_capsule(
    width: int = 460,
    height: int = 480,
    label_text: str = "TIỆN ÍCH 5 SAO",
    accent_hex: str = "#10B981",
    hero_time_sec: float = 1.25,
    **_kwargs: Any,
) -> str:
    """Emerald-green glowing 3D landmark star shield badge + frosted glass capsule."""
    lbl = _esc_html(label_text or "TIỆN ÍCH 5 SAO")
    acc = _esc_html(accent_hex or "#10B981")
    star_outer = _star_polygon_points(230, 178, 66, 30, rays=5, start_deg=-90.0)
    star_inner = _star_polygon_points(230, 178, 46, 20, rays=5, start_deg=-90.0)
    body_html = f"""
  <svg id="scene" viewBox="0 0 460 480" width="{width}" height="{height}">
    <defs>
      <radialGradient id="emHalo" cx="50%" cy="44%" r="48%">
        <stop offset="0%" stop-color="{acc}" stop-opacity="0.45" />
        <stop offset="58%" stop-color="#059669" stop-opacity="0.16" />
        <stop offset="100%" stop-color="#059669" stop-opacity="0" />
      </radialGradient>
      <linearGradient id="shieldFace" x1="18%" y1="8%" x2="86%" y2="94%">
        <stop offset="0%" stop-color="#A7F3D0" />
        <stop offset="28%" stop-color="#34D399" />
        <stop offset="68%" stop-color="{acc}" />
        <stop offset="100%" stop-color="#064E3B" />
      </linearGradient>
      <linearGradient id="shieldRim" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.95" />
        <stop offset="50%" stop-color="#6EE7B7" stop-opacity="0.55" />
        <stop offset="100%" stop-color="#065F46" stop-opacity="0.9" />
      </linearGradient>
      <linearGradient id="starGold" x1="20%" y1="10%" x2="80%" y2="90%">
        <stop offset="0%" stop-color="#FFFFFF" />
        <stop offset="42%" stop-color="#ECFDF5" />
        <stop offset="100%" stop-color="#6EE7B7" />
      </linearGradient>
      <linearGradient id="emPillBg" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stop-color="#0B3B2E" stop-opacity="0.90" />
        <stop offset="60%" stop-color="#07221B" stop-opacity="0.94" />
        <stop offset="100%" stop-color="#041410" stop-opacity="0.96" />
      </linearGradient>
      <linearGradient id="emSheen" x1="0%" y1="0%" x2="100%" y2="0%">
        <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0" />
        <stop offset="50%" stop-color="#FFFFFF" stop-opacity="0.44" />
        <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0" />
      </linearGradient>
      <clipPath id="emPillClip">
        <rect x="44" y="366" width="372" height="72" rx="36" />
      </clipPath>
      <filter id="emDrop" x="-30%" y="-30%" width="160%" height="160%">
        <feDropShadow dx="0" dy="16" stdDeviation="16" flood-color="#10B981" flood-opacity="0.45" />
      </filter>
    </defs>

    <ellipse cx="230" cy="186" rx="168" ry="154" fill="url(#emHalo)" />
    <ellipse id="aoBase" cx="230" cy="332" rx="76" ry="15" fill="#041410" opacity="0.65" />

    <!-- Orbiting diamond sparkles -->
    <g id="sparkleOrbit">
      <polygon points="92,130 98,116 104,130 98,144" fill="#A7F3D0" opacity="0.9" />
      <polygon points="356,118 361,106 366,118 361,130" fill="#FFFFFF" opacity="0.92" />
      <polygon points="348,256 353,246 358,256 353,266" fill="#6EE7B7" opacity="0.85" />
    </g>

    <!-- 3D Extruded Faceted Landmark Shield -->
    <g id="badgeRig" filter="url(#emDrop)">
      <!-- Extruded back bevel -->
      <path d="M 230,44 L 336,88 C 344,92 348,100 348,109 L 348,196 C 348,266 296,312 230,338 C 164,312 112,266 112,196 L 112,109 C 112,100 116,92 124,88 Z"
        fill="#064E3B" transform="translate(0, 8)" />
      <!-- Primary volumetric emerald shield -->
      <path d="M 230,38 L 336,82 C 344,86 348,94 348,103 L 348,190 C 348,260 296,306 230,332 C 164,306 112,260 112,190 L 112,103 C 112,94 116,86 124,82 Z"
        fill="url(#shieldFace)" stroke="url(#shieldRim)" stroke-width="3.2" />
      <!-- Recessed dark-emerald inner plate -->
      <path d="M 230,62 L 316,98 L 316,186 C 316,242 276,280 230,302 C 184,280 144,242 144,186 L 144,98 Z"
        fill="#052E24" fill-opacity="0.62" stroke="#A7F3D0" stroke-opacity="0.45" stroke-width="2.0" />
      <!-- 315deg top-left softbox sheen -->
      <path d="M 126,102 L 228,58 L 228,178 L 126,178 Z" fill="#FFFFFF" opacity="0.14" />
      <!-- Sculpted 3D 5-Point Star Emblem -->
      <polygon points="{star_outer}" fill="#064E3B" transform="translate(0, 5)" opacity="0.65" />
      <polygon id="heroStar" points="{star_outer}" fill="url(#starGold)" stroke="#FFFFFF" stroke-width="2.0" />
      <polygon points="{star_inner}" fill="#10B981" opacity="0.28" />
    </g>

    <!-- Frosted Glass Caption Pill -->
    <g id="pillRig">
      <rect x="44" y="366" width="372" height="72" rx="36" fill="url(#emPillBg)"
        stroke="#6EE7B7" stroke-opacity="0.72" stroke-width="2.4" />
      <g clip-path="url(#emPillClip)">
        <rect id="emSheenBar" x="-120" y="356" width="110" height="96" fill="url(#emSheen)" transform="skewX(-22)" />
      </g>
      <circle cx="82" cy="402" r="8" fill="#34D399" />
      <text x="240" y="411" text-anchor="middle" font-size="25" font-weight="800"
        letter-spacing="0.8" fill="#FFFFFF">{lbl}</text>
    </g>
  </svg>
"""
    script_body = """
  const badgeRig = document.getElementById('badgeRig');
  const heroStar = document.getElementById('heroStar');
  const sparkleOrbit = document.getElementById('sparkleOrbit');
  const pillRig = document.getElementById('pillRig');
  const emSheenBar = document.getElementById('emSheenBar');
  const aoBase = document.getElementById('aoBase');

  window.__setFrame = function(frameIdx, totalFrames, fps) {
    const t = resolveTime(frameIdx, totalFrames, fps, HERO_TIME);
    const pIn = easeOutBack(clamp(t / 0.52, 0, 1), 1.5);
    const floatY = Math.sin(t * 2.6) * 6.5;
    const tilt = Math.sin(t * 1.9) * 3.2;
    const sc = lerp(0.5, 1.0, clamp(pIn, 0, 1.15));
    badgeRig.setAttribute(
      'transform',
      `translate(230, ${(188 + floatY).toFixed(2)}) rotate(${tilt.toFixed(2)}) scale(${sc.toFixed(4)}) translate(-230, -188)`
    );
    const starSc = 1.0 + 0.05 * Math.sin(t * 4.2);
    heroStar.setAttribute('transform', `translate(230, 178) scale(${starSc.toFixed(4)}) translate(-230, -178)`);
    sparkleOrbit.setAttribute('transform', `translate(230, 184) rotate(${(t * 18).toFixed(2)}) translate(-230, -184)`);
    aoBase.setAttribute('rx', (76 - floatY * 1.1).toFixed(2));

    const pPill = easeOutCubic(clamp((t - 0.18) / 0.42, 0, 1));
    pillRig.setAttribute('transform', `translate(0, ${lerp(22, 0, pPill).toFixed(2)})`);
    pillRig.setAttribute('opacity', pPill.toFixed(3));
    emSheenBar.setAttribute('x', lerp(-120, 560, ((t * 0.55) % 1.0)).toFixed(2));
  };
"""
    return _wrap_html_doc(
        title="Neon 3D Amenity Badge Capsule",
        width=width,
        height=height,
        body_html=body_html,
        extra_css="",
        script_body=script_body,
        hero_time_sec=hero_time_sec,
    )


# ==============================================================================
# ASSET 13: floating_search_bar_ui_pill (760x180)
# ==============================================================================

def build_floating_search_bar_ui_pill(
    width: int = 760,
    height: int = 180,
    query_text: str = "giữ nguyên kết cấu sản phẩm",
    accent_hex: str = "#2563EB",
    hero_time_sec: float = 1.55,
    **_kwargs: Any,
) -> str:
    """Crisp white 3D floating iOS/Google search pill with deterministic grapheme typewriter."""
    q_nfc = unicodedata.normalize("NFC", str(query_text or "giữ nguyên kết cấu sản phẩm"))
    q_json = json.dumps(q_nfc, ensure_ascii=False)
    acc = _esc_html(accent_hex or "#2563EB")
    extra_css = f"""
  .pill-wrap {{
    position: absolute;
    left: 28px;
    top: 34px;
    width: 704px;
    height: 108px;
    border-radius: 54px;
    background: linear-gradient(180deg, #FFFFFF 0%, #F8FAFC 68%, #E2E8F0 100%);
    box-shadow:
      0 22px 44px rgba(15, 23, 42, 0.42),
      0 6px 14px rgba(15, 23, 42, 0.24),
      inset 0 2px 2px rgba(255, 255, 255, 0.96),
      inset 0 -3px 6px rgba(148, 163, 184, 0.34);
    border: 2px solid rgba(255, 255, 255, 0.92);
    display: flex;
    align-items: center;
    padding: 0 28px 0 30px;
    gap: 20px;
    overflow: hidden;
  }}
  .pill-sheen {{
    position: absolute;
    top: -12px;
    left: -140px;
    width: 120px;
    height: 136px;
    background: linear-gradient(90deg, transparent, rgba(255,255,255,0.75), transparent);
    transform: skewX(-22deg);
    pointer-events: none;
  }}
  .icon-slot {{
    width: 44px;
    height: 44px;
    flex: 0 0 44px;
    display: flex;
    align-items: center;
    justify-content: center;
  }}
  .query-box {{
    flex: 1;
    min-width: 0;
    font-family: 'Be Vietnam Pro', 'Inter', 'DejaVu Sans', sans-serif;
    font-size: 31px;
    font-weight: 700;
    color: #0F172A;
    line-height: 1.25;
    padding-top: 0.16em;
    padding-bottom: 0.14em;
    white-space: nowrap;
    overflow: hidden;
    display: flex;
    align-items: center;
  }}
  .caret {{
    display: inline-block;
    width: 3.5px;
    height: 36px;
    margin-left: 4px;
    border-radius: 2px;
    background: {acc};
  }}
  .mic-pill {{
    width: 52px;
    height: 52px;
    border-radius: 26px;
    background: linear-gradient(145deg, #EFF6FF, #DBEAFE);
    border: 1.5px solid rgba(37, 99, 235, 0.25);
    display: flex;
    align-items: center;
    justify-content: center;
    flex: 0 0 52px;
  }}
"""
    body_html = f"""
  <div id="pillWrap" class="pill-wrap">
    <div id="sheenBar" class="pill-sheen"></div>
    <div class="icon-slot">
      <svg viewBox="0 0 40 40" width="36" height="36">
        <circle cx="17" cy="17" r="11" fill="none" stroke="{acc}" stroke-width="4.2" />
        <line x1="25.5" y1="25.5" x2="34.5" y2="34.5" stroke="{acc}" stroke-width="4.6" stroke-linecap="round" />
      </svg>
    </div>
    <div class="query-box"><span id="typedTxt"></span><span id="caret" class="caret"></span></div>
    <div id="micBtn" class="mic-pill">
      <svg viewBox="0 0 36 36" width="28" height="28">
        <rect x="13" y="5" width="10" height="16" rx="5" fill="{acc}" />
        <path d="M 9,17 C 9,22.2 13,26 18,26 C 23,26 27,22.2 27,17" fill="none" stroke="#1E293B" stroke-width="2.8" stroke-linecap="round" />
        <line x1="18" y1="26" x2="18" y2="31" stroke="#1E293B" stroke-width="2.8" stroke-linecap="round" />
        <line x1="13" y1="31" x2="23" y2="31" stroke="#1E293B" stroke-width="2.8" stroke-linecap="round" />
      </svg>
    </div>
  </div>
"""
    script_body = f"""
  const QUERY_FULL = {q_json};
  const seg = (typeof Intl !== 'undefined' && Intl.Segmenter)
    ? Array.from(new Intl.Segmenter('vi', {{ granularity: 'grapheme' }}).segment(QUERY_FULL), s => s.segment)
    : Array.from(QUERY_FULL);

  const pillWrap = document.getElementById('pillWrap');
  const typedTxt = document.getElementById('typedTxt');
  const caret = document.getElementById('caret');
  const sheenBar = document.getElementById('sheenBar');
  const micBtn = document.getElementById('micBtn');

  window.__setFrame = function(frameIdx, totalFrames, fps) {{
    const t = resolveTime(frameIdx, totalFrames, fps, HERO_TIME);
    const pIn = easeOutBack(clamp(t / 0.36, 0, 1), 1.35);
    const sc = lerp(0.84, 1.0, clamp(pIn, 0, 1.08));
    const floatY = Math.sin(t * 2.5) * 3.2;
    pillWrap.style.transform = `translate3d(0, ${{(lerp(18, 0, pIn) + floatY).toFixed(2)}}px, 0) scale(${{sc.toFixed(4)}})`;
    pillWrap.style.opacity = clamp(pIn * 1.4, 0, 1).toFixed(3);

    const typeProg = clamp((t - 0.16) / 1.18, 0, 1);
    const count = Math.round(typeProg * seg.length);
    typedTxt.textContent = seg.slice(0, count).join('');

    const blink = Math.sin(t * 11.0) > -0.15 ? 1 : 0.12;
    caret.style.opacity = blink.toFixed(2);

    const sheenX = lerp(-140, 820, ((t * 0.45) % 1.0));
    sheenBar.style.left = `${{sheenX.toFixed(1)}}px`;

    const micPulse = 1.0 + 0.045 * Math.sin(t * 5.0);
    micBtn.style.transform = `scale(${{micPulse.toFixed(4)}})`;
  }};
"""
    return _wrap_html_doc(
        title="Floating Search Bar UI Pill 3D",
        width=width,
        height=height,
        body_html=body_html,
        extra_css=extra_css,
        script_body=script_body,
        hero_time_sec=hero_time_sec,
    )


# ==============================================================================
# ASSET 14: neon_rim_broll_polaroid_card (520x620)
# ==============================================================================

def build_neon_rim_broll_polaroid_card(
    width: int = 520,
    height: int = 620,
    caption_text: str = "KHUNG HÌNH CHUẨN STUDIO",
    badge_text: str = "RAW • 4K",
    image_data_uri: str = "",
    rim_mode: str = "red_cyan",
    hero_time_sec: float = 1.30,
    **_kwargs: Any,
) -> str:
    """Floating 3D Polaroid/media frame with animated dual-tone neon rim light & embedded media."""
    cap = _esc_html(caption_text or "KHUNG HÌNH CHUẨN STUDIO")
    bdg = _esc_html(badge_text or "RAW • 4K")
    is_amber = str(rim_mode or "red_cyan").strip().lower() in ("amber_gold", "amber", "gold")
    c_a = "#F59E0B" if is_amber else "#FF3B5C"
    c_b = "#38BDF8" if is_amber else "#22D3EE"
    img_uri = str(image_data_uri or "").strip()
    if img_uri.startswith("data:image/"):
        media_markup = (
            f'<image href="{_esc_html(img_uri)}" x="58" y="64" width="404" height="398" '
            f'preserveAspectRatio="xMidYMid slice" clip-path="url(#photoClip)" />'
        )
    else:
        media_markup = f"""
      <g clip-path="url(#photoClip)">
        <rect x="58" y="64" width="404" height="398" fill="url(#studioArtBg)" />
        <ellipse cx="290" cy="212" rx="170" ry="145" fill="url(#studioArtOrb)" />
        <circle cx="260" cy="252" r="108" fill="none" stroke="rgba(255,255,255,0.22)" stroke-width="2" />
        <circle cx="260" cy="252" r="68" fill="none" stroke="{c_b}" stroke-opacity="0.48" stroke-width="2.5" stroke-dasharray="10 8" />
        <path d="M 58,412 Q 190,326 300,364 T 462,318 L 462,462 L 58,462 Z" fill="rgba(15,23,42,0.58)" />
        <path d="M 86,104 L 86,86 L 104,86 M 434,104 L 434,86 L 416,86 M 86,422 L 86,440 L 104,440 M 434,422 L 434,440 L 416,440"
          fill="none" stroke="rgba(255,255,255,0.65)" stroke-width="2.4" stroke-linecap="round" />
      </g>
"""
    body_html = f"""
  <svg id="scene" viewBox="0 0 520 620" width="{width}" height="{height}">
    <defs>
      <linearGradient id="rimGrad" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stop-color="{c_a}" />
        <stop offset="50%" stop-color="#FFFFFF" />
        <stop offset="100%" stop-color="{c_b}" />
      </linearGradient>
      <linearGradient id="cardFrameBg" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stop-color="#1E2433" />
        <stop offset="55%" stop-color="#111622" />
        <stop offset="100%" stop-color="#090D16" />
      </linearGradient>
      <linearGradient id="studioArtBg" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stop-color="#1E293B" />
        <stop offset="55%" stop-color="#0F172A" />
        <stop offset="100%" stop-color="#090D18" />
      </linearGradient>
      <radialGradient id="studioArtOrb" cx="50%" cy="50%" r="55%">
        <stop offset="0%" stop-color="{c_a}" stop-opacity="0.55" />
        <stop offset="55%" stop-color="{c_b}" stop-opacity="0.22" />
        <stop offset="100%" stop-color="#0F172A" stop-opacity="0" />
      </radialGradient>
      <clipPath id="photoClip">
        <rect x="58" y="64" width="404" height="398" rx="22" />
      </clipPath>
      <filter id="rimBloom" x="-25%" y="-25%" width="150%" height="150%">
        <feGaussianBlur in="SourceGraphic" stdDeviation="10" result="blur" />
        <feMerge>
          <feMergeNode in="blur" />
          <feMergeNode in="SourceGraphic" />
        </feMerge>
      </filter>
    </defs>

    <g id="cardRig">
      <!-- Outer neon rim aura -->
      <rect id="neonRim" x="38" y="42" width="444" height="534" rx="34" fill="none"
        stroke="url(#rimGrad)" stroke-width="5.5" filter="url(#rimBloom)" />
      <!-- Dark anodized Polaroid shell -->
      <rect x="40" y="44" width="440" height="530" rx="32" fill="url(#cardFrameBg)"
        stroke="rgba(255,255,255,0.22)" stroke-width="1.8" />
      <!-- Embedded media / procedural studio plate -->
      {media_markup}
      <!-- Top-left studio badge pill -->
      <rect x="76" y="82" width="124" height="34" rx="17" fill="rgba(9,13,22,0.78)" stroke="rgba(255,255,255,0.28)" stroke-width="1.2" />
      <circle cx="96" cy="99" r="5" fill="{c_a}" />
      <text x="148" y="105" text-anchor="middle" font-size="14" font-weight="800" letter-spacing="1.0" fill="#F8FAFC">{bdg}</text>
      <!-- Bottom frosted caption strip -->
      <rect x="58" y="478" width="404" height="74" rx="18" fill="rgba(255,255,255,0.06)" stroke="rgba(255,255,255,0.14)" stroke-width="1.2" />
      <text x="260" y="523" text-anchor="middle" font-size="24" font-weight="800" letter-spacing="0.4" fill="#FFFFFF">{cap}</text>
    </g>
  </svg>
"""
    script_body = """
  const cardRig = document.getElementById('cardRig');
  const rimGrad = document.getElementById('rimGrad');

  window.__setFrame = function(frameIdx, totalFrames, fps) {
    const t = resolveTime(frameIdx, totalFrames, fps, HERO_TIME);
    const pIn = easeOutBack(clamp(t / 0.48, 0, 1), 1.3);
    const tilt = -3.8 + Math.sin(t * 2.1) * 2.4;
    const fy = lerp(34, 0, pIn) + Math.sin(t * 2.4) * 6.0;
    const sc = lerp(0.76, 1.0, clamp(pIn, 0, 1.08));
    cardRig.setAttribute(
      'transform',
      `translate(260, ${(310 + fy).toFixed(2)}) rotate(${tilt.toFixed(2)}) scale(${sc.toFixed(4)}) translate(-260, -310)`
    );
    cardRig.setAttribute('opacity', clamp(pIn * 1.35, 0, 1).toFixed(3));

    const ang = t * 1.8;
    const x1 = 50 + 50 * Math.cos(ang);
    const y1 = 50 + 50 * Math.sin(ang);
    rimGrad.setAttribute('x1', `${x1.toFixed(1)}%`);
    rimGrad.setAttribute('y1', `${y1.toFixed(1)}%`);
    rimGrad.setAttribute('x2', `${(100 - x1).toFixed(1)}%`);
    rimGrad.setAttribute('y2', `${(100 - y1).toFixed(1)}%`);
  };
"""
    return _wrap_html_doc(
        title="Neon Rim B-Roll Polaroid Card 3D",
        width=width,
        height=height,
        body_html=body_html,
        extra_css="",
        script_body=script_body,
        hero_time_sec=hero_time_sec,
    )


# ==============================================================================
# ASSET 15: glossy_gold_coin_orb (400x400)
# ==============================================================================

def build_glossy_gold_coin_orb(
    width: int = 400,
    height: int = 400,
    symbol_text: str = "$",
    hero_time_sec: float = 1.15,
    **_kwargs: Any,
) -> str:
    """Spinning 3D metallic gold coin orb with star/currency relief + specular sheen."""
    sym = _esc_html(symbol_text or "$")
    star_pts = _star_polygon_points(150, 150, 96, 78, rays=16, start_deg=-90.0)
    extra_css = """
  .coin-stage {
    position: absolute;
    inset: 0;
    display: flex;
    align-items: center;
    justify-content: center;
    perspective: 920px;
  }
  .coin-shadow {
    position: absolute;
    bottom: 24px;
    width: 196px;
    height: 30px;
    border-radius: 50%;
    background: radial-gradient(ellipse at center, rgba(12, 8, 2, 0.72), transparent 72%);
  }
  .coin-rig {
    position: relative;
    width: 300px;
    height: 300px;
    transform-style: preserve-3d;
  }
  .coin-layer {
    position: absolute;
    inset: 0;
    border-radius: 50%;
  }
  .c-edge-4 { transform: translateZ(-18px); background: #6B3F06; }
  .c-edge-3 { transform: translateZ(-13px); background: #8F580B; }
  .c-edge-2 { transform: translateZ(-8px);  background: #B97812; }
  .c-edge-1 { transform: translateZ(-3px);  background: #E0A82E; }
  .c-front {
    transform: translateZ(2px);
    overflow: hidden;
    box-shadow: 0 0 38px rgba(245, 196, 81, 0.42);
  }
  .coin-sheen {
    position: absolute;
    top: -40px;
    left: -120px;
    width: 110px;
    height: 380px;
    background: linear-gradient(90deg, transparent, rgba(255, 252, 232, 0.72), transparent);
    transform: rotate(24deg);
    pointer-events: none;
  }
"""
    body_html = f"""
  <div class="coin-stage">
    <div id="coinShadow" class="coin-shadow"></div>
    <div id="coinRig" class="coin-rig">
      <div class="coin-layer c-edge-4"></div>
      <div class="coin-layer c-edge-3"></div>
      <div class="coin-layer c-edge-2"></div>
      <div class="coin-layer c-edge-1"></div>
      <div id="coinFront" class="coin-layer c-front">
        <svg viewBox="0 0 300 300" width="300" height="300">
          <defs>
            <radialGradient id="goldFace" cx="34%" cy="28%" r="74%">
              <stop offset="0%" stop-color="#FFFCE0" />
              <stop offset="28%" stop-color="#FDE047" />
              <stop offset="62%" stop-color="#D9941A" />
              <stop offset="100%" stop-color="#784208" />
            </radialGradient>
            <linearGradient id="goldRim" x1="12%" y1="10%" x2="88%" y2="90%">
              <stop offset="0%" stop-color="#FFFFFF" />
              <stop offset="35%" stop-color="#FACC15" />
              <stop offset="72%" stop-color="#78350F" />
              <stop offset="100%" stop-color="#FEF08A" />
            </linearGradient>
            <radialGradient id="goldInner" cx="42%" cy="34%" r="68%">
              <stop offset="0%" stop-color="#FEF08A" />
              <stop offset="55%" stop-color="#CA8A04" />
              <stop offset="100%" stop-color="#6B3A07" />
            </radialGradient>
          </defs>
          <circle cx="150" cy="150" r="146" fill="url(#goldFace)" stroke="url(#goldRim)" stroke-width="7" />
          <circle cx="150" cy="150" r="126" fill="none" stroke="#FFFBEB" stroke-opacity="0.72" stroke-width="2.2" stroke-dasharray="6 5" />
          <circle cx="150" cy="150" r="112" fill="url(#goldInner)" stroke="#78350F" stroke-width="3.5" />
          <polygon points="{star_pts}" fill="#FEF08A" fill-opacity="0.22" stroke="#FFFBEB" stroke-opacity="0.35" stroke-width="1.2" />
          <!-- Embossed shadow + metallic highlight symbol -->
          <text x="153" y="198" text-anchor="middle" font-size="136" font-weight="900" fill="#5C2D05" opacity="0.62">{sym}</text>
          <text x="150" y="194" text-anchor="middle" font-size="136" font-weight="900" fill="#FFFCE6" stroke="#B45309" stroke-width="2.5">{sym}</text>
          <!-- Softbox upper-left glossy highlight arc -->
          <path d="M 52,118 C 68,62 122,30 184,36 C 138,48 94,76 74,122 Z" fill="#FFFFFF" opacity="0.45" />
        </svg>
        <div id="coinSheen" class="coin-sheen"></div>
      </div>
    </div>
  </div>
"""
    script_body = """
  const coinRig = document.getElementById('coinRig');
  const coinFront = document.getElementById('coinFront');
  const coinSheen = document.getElementById('coinSheen');
  const coinShadow = document.getElementById('coinShadow');

  window.__setFrame = function(frameIdx, totalFrames, fps) {
    const t = resolveTime(frameIdx, totalFrames, fps, HERO_TIME);
    const pIn = easeOutBack(clamp(t / 0.45, 0, 1), 1.45);
    const ry = Math.sin(t * 2.2) * 34.0;
    const rx = 8.0 + Math.cos(t * 1.7) * 5.0;
    const floatY = Math.sin(t * 2.9) * 8.0;
    const sc = lerp(0.55, 1.0, clamp(pIn, 0, 1.12));

    coinRig.style.transform = `translate3d(0, ${floatY.toFixed(2)}px, 0) scale(${sc.toFixed(4)}) rotateX(${rx.toFixed(2)}deg) rotateY(${ry.toFixed(2)}deg)`;
    const lambert = 0.88 + 0.16 * Math.cos(ry * DEG);
    coinFront.style.filter = `brightness(${lambert.toFixed(3)})`;
    coinSheen.style.left = `${lerp(-120, 340, (0.5 + ry / 74.0)).toFixed(1)}px`;
    coinShadow.style.transform = `scaleX(${(0.92 + 0.12 * Math.cos(ry * DEG)).toFixed(3)})`;
  };
"""
    return _wrap_html_doc(
        title="Glossy Gold Coin Orb 3D",
        width=width,
        height=height,
        body_html=body_html,
        extra_css=extra_css,
        script_body=script_body,
        hero_time_sec=hero_time_sec,
    )


# ==============================================================================
# ASSET 16: studio_cinema_camera_3d (520x440)
# ==============================================================================

def build_studio_cinema_camera_3d(
    width: int = 520,
    height: int = 440,
    lens_label: str = "35MM T1.4",
    hero_time_sec: float = 1.35,
    **_kwargs: Any,
) -> str:
    """Volumetric cinema camera with multi-coated optical glass rings, rotating focus barrel & REC tally."""
    lbl = _esc_html(lens_label or "35MM T1.4")
    # Build 24 precision focus ring ticks around (296, 240) radius 86..96
    tick_lines: list[str] = []
    for i in range(24):
        ang = math.radians(i * 15.0)
        r0 = 84.0 if i % 3 == 0 else 88.0
        r1 = 97.0
        x0, y0 = 296.0 + r0 * math.cos(ang), 240.0 + r0 * math.sin(ang)
        x1, y1 = 296.0 + r1 * math.cos(ang), 240.0 + r1 * math.sin(ang)
        col = "#F59E0B" if i % 6 == 0 else "#CBD5E1"
        tick_lines.append(
            f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" '
            f'stroke="{col}" stroke-width="{2.2 if i % 3 == 0 else 1.2}" stroke-linecap="round" />'
        )
    ticks_svg = "\n        ".join(tick_lines)
    body_html = f"""
  <svg id="scene" viewBox="0 0 520 440" width="{width}" height="{height}">
    <defs>
      <linearGradient id="camBody" x1="10%" y1="5%" x2="90%" y2="95%">
        <stop offset="0%" stop-color="#3A4252" />
        <stop offset="35%" stop-color="#1E2430" />
        <stop offset="78%" stop-color="#10141C" />
        <stop offset="100%" stop-color="#07090E" />
      </linearGradient>
      <linearGradient id="camRim" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stop-color="#94A3B8" stop-opacity="0.88" />
        <stop offset="48%" stop-color="#334155" stop-opacity="0.45" />
        <stop offset="100%" stop-color="#64748B" stop-opacity="0.72" />
      </linearGradient>
      <linearGradient id="lensMetal" x1="15%" y1="10%" x2="85%" y2="90%">
        <stop offset="0%" stop-color="#64748B" />
        <stop offset="30%" stop-color="#1E293B" />
        <stop offset="70%" stop-color="#0B0F17" />
        <stop offset="100%" stop-color="#475569" />
      </linearGradient>
      <radialGradient id="opticalGlass" cx="38%" cy="34%" r="64%">
        <stop offset="0%" stop-color="#38BDF8" stop-opacity="0.90" />
        <stop offset="32%" stop-color="#1D4ED8" stop-opacity="0.85" />
        <stop offset="66%" stop-color="#311068" stop-opacity="0.94" />
        <stop offset="100%" stop-color="#040711" />
      </radialGradient>
      <radialGradient id="lensFlare" cx="32%" cy="28%" r="42%">
        <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.92" />
        <stop offset="40%" stop-color="#7DD3FC" stop-opacity="0.42" />
        <stop offset="100%" stop-color="#7DD3FC" stop-opacity="0" />
      </radialGradient>
      <radialGradient id="recHalo" cx="50%" cy="50%" r="50%">
        <stop offset="0%" stop-color="#FF2A44" stop-opacity="0.95" />
        <stop offset="55%" stop-color="#FF2A44" stop-opacity="0.32" />
        <stop offset="100%" stop-color="#FF2A44" stop-opacity="0" />
      </radialGradient>
      <filter id="camShadow" x="-25%" y="-25%" width="150%" height="150%">
        <feDropShadow dx="0" dy="18" stdDeviation="16" flood-color="#020617" flood-opacity="0.65" />
      </filter>
    </defs>

    <ellipse id="groundAO" cx="260" cy="392" rx="166" ry="20" fill="#020617" opacity="0.62" />

    <g id="camRig" filter="url(#camShadow)">
      <!-- Top anodized cinema handle & cold shoe -->
      <path d="M 156,116 L 174,64 C 178,54 188,48 200,48 L 326,48 C 338,48 348,54 352,64 L 368,116"
        fill="none" stroke="url(#lensMetal)" stroke-width="22" stroke-linecap="round" stroke-linejoin="round" />
      <path d="M 188,48 L 336,48" stroke="#CBD5E1" stroke-opacity="0.55" stroke-width="2.5" stroke-linecap="round" />

      <!-- Side EVF viewfinder module -->
      <rect x="64" y="156" width="56" height="82" rx="14" fill="url(#camBody)" stroke="url(#camRim)" stroke-width="2" />
      <rect x="48" y="172" width="22" height="50" rx="8" fill="#0F172A" stroke="#64748B" stroke-width="1.8" />

      <!-- Main volumetric cinema chassis -->
      <rect x="108" y="114" width="328" height="248" rx="34" fill="url(#camBody)" stroke="url(#camRim)" stroke-width="3.0" />
      <!-- Top chamfered highlight strip -->
      <rect x="130" y="122" width="284" height="10" rx="5" fill="#FFFFFF" opacity="0.14" />

      <!-- Left telemetry accent panel + REC tally LED -->
      <rect x="122" y="138" width="66" height="32" rx="10" fill="#090D16" stroke="#334155" stroke-width="1.4" />
      <circle id="recGlow" cx="140" cy="154" r="14" fill="url(#recHalo)" />
      <circle id="recDot" cx="140" cy="154" r="5.5" fill="#FF3B5C" />
      <text x="166" y="159" text-anchor="middle" font-size="12" font-weight="800" fill="#FCA5A5" letter-spacing="0.8">REC</text>

      <!-- Bottom titanium matte rail badge -->
      <rect x="122" y="318" width="90" height="28" rx="8" fill="#0B1120" stroke="#475569" stroke-width="1.2" />
      <text x="167" y="337" text-anchor="middle" font-size="11.5" font-weight="800" letter-spacing="0.6" fill="#E2E8F0">{lbl}</text>

      <!-- Multi-stage volumetric cinema lens barrel centered at (296, 240) -->
      <circle cx="296" cy="240" r="105" fill="#070A12" stroke="#475569" stroke-width="3.5" />
      <circle cx="296" cy="240" r="99" fill="url(#lensMetal)" stroke="#94A3B8" stroke-opacity="0.45" stroke-width="2.0" />

      <!-- Rotating focus distance scale ring -->
      <g id="focusRing">
        {ticks_svg}
      </g>

      <!-- Recessed optical multi-coated glass elements -->
      <circle cx="296" cy="240" r="78" fill="#090D18" stroke="#38BDF8" stroke-opacity="0.52" stroke-width="2.6" />
      <circle cx="296" cy="240" r="68" fill="url(#opticalGlass)" stroke="#1E3A8A" stroke-width="3.0" />
      <circle cx="296" cy="240" r="45" fill="none" stroke="#34D399" stroke-opacity="0.42" stroke-width="2.2" />
      <circle cx="296" cy="240" r="28" fill="#020617" stroke="#A855F7" stroke-opacity="0.55" stroke-width="2.4" />
      <!-- Dynamic specular reflection dome -->
      <g id="lensGlint">
        <circle cx="272" cy="216" r="22" fill="url(#lensFlare)" />
        <ellipse cx="316" cy="262" rx="13" ry="7" fill="#34D399" opacity="0.34" transform="rotate(-34 316 262)" />
      </g>
    </g>
  </svg>
"""
    script_body = """
  const camRig = document.getElementById('camRig');
  const focusRing = document.getElementById('focusRing');
  const lensGlint = document.getElementById('lensGlint');
  const recGlow = document.getElementById('recGlow');
  const recDot = document.getElementById('recDot');
  const groundAO = document.getElementById('groundAO');

  window.__setFrame = function(frameIdx, totalFrames, fps) {
    const t = resolveTime(frameIdx, totalFrames, fps, HERO_TIME);
    const pIn = easeOutBack(clamp(t / 0.50, 0, 1), 1.38);
    const floatY = Math.sin(t * 2.3) * 6.0;
    const tilt = Math.sin(t * 1.6) * 2.4;
    const sc = lerp(0.68, 1.0, clamp(pIn, 0, 1.1));
    camRig.setAttribute(
      'transform',
      `translate(260, ${(228 + floatY).toFixed(2)}) rotate(${tilt.toFixed(2)}) scale(${sc.toFixed(4)}) translate(-260, -228)`
    );
    groundAO.setAttribute('rx', (166 - floatY * 1.6).toFixed(2));

    const ringDeg = Math.sin(t * 1.9) * 32.0 + t * 14.0;
    focusRing.setAttribute('transform', `rotate(${ringDeg.toFixed(2)} 296 240)`);

    const glintShift = Math.sin(t * 2.4) * 7.0;
    lensGlint.setAttribute('transform', `translate(${glintShift.toFixed(2)}, ${(-glintShift * 0.5).toFixed(2)})`);

    const recPulse = 0.45 + 0.55 * (0.5 + 0.5 * Math.sin(t * 7.5));
    recGlow.setAttribute('opacity', recPulse.toFixed(3));
    recDot.setAttribute('opacity', (0.65 + 0.35 * recPulse).toFixed(3));
  };
"""
    return _wrap_html_doc(
        title="Studio Cinema Camera 3D",
        width=width,
        height=height,
        body_html=body_html,
        extra_css="",
        script_body=script_body,
        hero_time_sec=hero_time_sec,
    )


# ==============================================================================
# ASSET 17: skincare_serum_dropper_3d (420x520)
# ==============================================================================

def build_skincare_serum_dropper_3d(
    width: int = 420,
    height: int = 520,
    label_text: str = "SERUM TINH CHẤT",
    hero_time_sec: float = 1.40,
    **_kwargs: Any,
) -> str:
    """Translucent frosted-glass pipette dropper releasing a glowing amber-gold serum droplet."""
    lbl = _esc_html(label_text or "SERUM TINH CHẤT")
    body_html = f"""
  <svg id="scene" viewBox="0 0 420 520" width="{width}" height="{height}">
    <defs>
      <radialGradient id="amberHalo" cx="50%" cy="62%" r="46%">
        <stop offset="0%" stop-color="#F59E0B" stop-opacity="0.44" />
        <stop offset="56%" stop-color="#FDE68A" stop-opacity="0.16" />
        <stop offset="100%" stop-color="#F59E0B" stop-opacity="0" />
      </radialGradient>
      <linearGradient id="bulbMatte" x1="15%" y1="10%" x2="85%" y2="90%">
        <stop offset="0%" stop-color="#475569" />
        <stop offset="35%" stop-color="#1E293B" />
        <stop offset="80%" stop-color="#0F172A" />
        <stop offset="100%" stop-color="#334155" />
      </linearGradient>
      <linearGradient id="goldCollar" x1="0%" y1="0%" x2="100%" y2="0%">
        <stop offset="0%" stop-color="#92400E" />
        <stop offset="28%" stop-color="#FEF3C7" />
        <stop offset="55%" stop-color="#F59E0B" />
        <stop offset="82%" stop-color="#FDE68A" />
        <stop offset="100%" stop-color="#78350F" />
      </linearGradient>
      <linearGradient id="glassTube" x1="0%" y1="0%" x2="100%" y2="0%">
        <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.62" />
        <stop offset="22%" stop-color="#E2E8F0" stop-opacity="0.18" />
        <stop offset="72%" stop-color="#F8FAFC" stop-opacity="0.14" />
        <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0.58" />
      </linearGradient>
      <linearGradient id="amberLiquid" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stop-color="#FEF3C7" stop-opacity="0.92" />
        <stop offset="45%" stop-color="#F59E0B" stop-opacity="0.88" />
        <stop offset="100%" stop-color="#B45309" stop-opacity="0.95" />
      </linearGradient>
      <radialGradient id="dropGrad" cx="34%" cy="38%" r="68%">
        <stop offset="0%" stop-color="#FFFBEB" />
        <stop offset="30%" stop-color="#FDE047" />
        <stop offset="68%" stop-color="#F59E0B" />
        <stop offset="100%" stop-color="#92400E" />
      </radialGradient>
      <filter id="dropGlow" x="-40%" y="-40%" width="180%" height="180%">
        <feDropShadow dx="0" dy="8" stdDeviation="12" flood-color="#F59E0B" flood-opacity="0.62" />
      </filter>
    </defs>

    <ellipse cx="210" cy="340" rx="156" ry="136" fill="url(#amberHalo)" />

    <!-- Concentric golden skin-glow ripples at bottom impact plane -->
    <ellipse id="rippleA" cx="210" cy="422" rx="44" ry="12" fill="none" stroke="#FDE68A" stroke-width="2.4" opacity="0.7" />
    <ellipse id="rippleB" cx="210" cy="422" rx="88" ry="22" fill="none" stroke="#F59E0B" stroke-width="1.8" opacity="0.38" />

    <!-- Pipette Dropper Assembly -->
    <g id="pipetteRig">
      <!-- Matte silicone squeeze bulb -->
      <path d="M 180,108 L 180,68 C 180,42 240,42 240,68 L 240,108 Z"
        fill="url(#bulbMatte)" stroke="#64748B" stroke-opacity="0.45" stroke-width="1.8" />
      <path d="M 192,66 C 194,54 204,50 212,50" fill="none" stroke="#FFFFFF" stroke-opacity="0.35" stroke-width="3.2" stroke-linecap="round" />

      <!-- Champagne-gold ribbed collar -->
      <rect x="166" y="106" width="88" height="44" rx="10" fill="url(#goldCollar)" stroke="#FFFBEB" stroke-opacity="0.65" stroke-width="1.6" />
      <g stroke="#78350F" stroke-opacity="0.38" stroke-width="2">
        <line x1="178" y1="112" x2="178" y2="144" />
        <line x1="190" y1="112" x2="190" y2="144" />
        <line x1="202" y1="112" x2="202" y2="144" />
        <line x1="218" y1="112" x2="218" y2="144" />
        <line x1="230" y1="112" x2="230" y2="144" />
        <line x1="242" y1="112" x2="242" y2="144" />
      </g>

      <!-- Amber serum liquid inside glass tube -->
      <path d="M 188,204 L 232,204 L 232,272 C 232,284 218,296 215,316 L 205,316 C 202,296 188,284 188,272 Z"
        fill="url(#amberLiquid)" />
      <ellipse cx="210" cy="204" rx="22" ry="5" fill="#FFFBEB" opacity="0.78" />

      <!-- Frosted borosilicate glass pipette barrel -->
      <path d="M 184,150 L 236,150 L 236,272 C 236,288 220,298 216,324 L 204,324 C 200,298 184,288 184,272 Z"
        fill="url(#glassTube)" stroke="#FFFFFF" stroke-opacity="0.72" stroke-width="2.2" />
      <!-- Fresnel glass highlight streak -->
      <line x1="193" y1="158" x2="193" y2="270" stroke="#FFFFFF" stroke-opacity="0.78" stroke-width="3.2" stroke-linecap="round" />
    </g>

    <!-- Glowing Amber Serum Droplet with Caustic Highlight -->
    <g id="dropletRig" filter="url(#dropGlow)">
      <path d="M 210,334 C 210,334 236,368 236,386 C 236,401 224,412 210,412 C 196,412 184,401 184,386 C 184,368 210,334 210,334 Z"
        fill="url(#dropGrad)" stroke="#FFFBEB" stroke-opacity="0.75" stroke-width="1.6" />
      <ellipse cx="201" cy="380" rx="6.5" ry="11" fill="#FFFFFF" opacity="0.72" transform="rotate(-16 201 380)" />
      <circle cx="218" cy="396" r="4.5" fill="#FEF08A" opacity="0.88" />
    </g>

    <!-- Editorial pill label -->
    <g id="serumPill">
      <rect x="66" y="446" width="288" height="54" rx="27" fill="rgba(28, 20, 10, 0.86)"
        stroke="#FDE68A" stroke-opacity="0.62" stroke-width="1.8" />
      <text x="210" y="481" text-anchor="middle" font-size="21" font-weight="800" letter-spacing="1.0" fill="#FEF3C7">{lbl}</text>
    </g>
  </svg>
"""
    script_body = """
  const pipetteRig = document.getElementById('pipetteRig');
  const dropletRig = document.getElementById('dropletRig');
  const rippleA = document.getElementById('rippleA');
  const rippleB = document.getElementById('rippleB');
  const serumPill = document.getElementById('serumPill');

  window.__setFrame = function(frameIdx, totalFrames, fps) {
    const t = resolveTime(frameIdx, totalFrames, fps, HERO_TIME);
    const pIn = easeOutCubic(clamp(t / 0.45, 0, 1));
    const floatY = Math.sin(t * 2.4) * 5.0;
    pipetteRig.setAttribute('transform', `translate(0, ${(lerp(-28, 0, pIn) + floatY).toFixed(2)})`);
    pipetteRig.setAttribute('opacity', pIn.toFixed(3));

    // Repeating droplet swell & glossy descent (cycle 1.8s)
    const cyc = (t % 1.8) / 1.8;
    const swell = clamp(cyc / 0.45, 0, 1);
    const fall = easeInOutCubic(clamp((cyc - 0.45) / 0.42, 0, 1));
    const dropY = lerp(-14, 34, fall) + floatY * (1 - fall);
    const dropSc = lerp(0.45, 1.0, easeOutCubic(swell)) * (cyc > 0.88 ? lerp(1, 0.2, (cyc - 0.88) / 0.12) : 1);
    dropletRig.setAttribute(
      'transform',
      `translate(210, ${(372 + dropY).toFixed(2)}) scale(${dropSc.toFixed(4)}) translate(-210, -372)`
    );

    const r1 = (t * 0.72) % 1.0;
    const r2 = ((t * 0.72) + 0.5) % 1.0;
    rippleA.setAttribute('rx', lerp(24, 118, r1).toFixed(1));
    rippleA.setAttribute('ry', lerp(7, 26, r1).toFixed(1));
    rippleA.setAttribute('opacity', ((1 - r1) * 0.72).toFixed(3));
    rippleB.setAttribute('rx', lerp(24, 118, r2).toFixed(1));
    rippleB.setAttribute('ry', lerp(7, 26, r2).toFixed(1));
    rippleB.setAttribute('opacity', ((1 - r2) * 0.72).toFixed(3));

    serumPill.setAttribute('opacity', easeOutCubic(clamp((t - 0.2) / 0.35, 0, 1)).toFixed(3));
  };
"""
    return _wrap_html_doc(
        title="Skincare Serum Dropper 3D",
        width=width,
        height=height,
        body_html=body_html,
        extra_css="",
        script_body=script_body,
        hero_time_sec=hero_time_sec,
    )


# ==============================================================================
# ASSET 18: culinary_flame_cloche_3d (480x460)
# ==============================================================================

def build_culinary_flame_cloche_3d(
    width: int = 480,
    height: int = 460,
    label_text: str = "CHUẨN VỊ BẾP TRƯỞNG",
    hero_time_sec: float = 1.50,
    **_kwargs: Any,
) -> str:
    """Polished warm-copper dining cloche lifting to reveal golden ember glow & rising steam ribbons."""
    lbl = _esc_html(label_text or "CHUẨN VỊ BẾP TRƯỞNG")
    body_html = f"""
  <svg id="scene" viewBox="0 0 480 460" width="{width}" height="{height}">
    <defs>
      <radialGradient id="emberCore" cx="50%" cy="62%" r="48%">
        <stop offset="0%" stop-color="#FFFBEB" stop-opacity="0.95" />
        <stop offset="32%" stop-color="#F59E0B" stop-opacity="0.72" />
        <stop offset="68%" stop-color="#EA580C" stop-opacity="0.28" />
        <stop offset="100%" stop-color="#EA580C" stop-opacity="0" />
      </radialGradient>
      <radialGradient id="copperDome" cx="34%" cy="30%" r="72%">
        <stop offset="0%" stop-color="#FFF7ED" />
        <stop offset="22%" stop-color="#FDBA74" />
        <stop offset="56%" stop-color="#D97706" />
        <stop offset="86%" stop-color="#9A3412" />
        <stop offset="100%" stop-color="#431407" />
      </radialGradient>
      <linearGradient id="platterSilver" x1="0%" y1="0%" x2="100%" y2="0%">
        <stop offset="0%" stop-color="#475569" />
        <stop offset="24%" stop-color="#F8FAFC" />
        <stop offset="52%" stop-color="#94A3B8" />
        <stop offset="78%" stop-color="#E2E8F0" />
        <stop offset="100%" stop-color="#334155" />
      </linearGradient>
      <linearGradient id="steamGrad" x1="0%" y1="100%" x2="0%" y2="0%">
        <stop offset="0%" stop-color="#FEF3C7" stop-opacity="0.75" />
        <stop offset="65%" stop-color="#FFFFFF" stop-opacity="0.34" />
        <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0" />
      </linearGradient>
      <filter id="copperDrop" x="-25%" y="-25%" width="150%" height="150%">
        <feDropShadow dx="0" dy="14" stdDeviation="14" flood-color="#431407" flood-opacity="0.55" />
      </filter>
    </defs>

    <!-- Ground contact AO -->
    <ellipse cx="240" cy="364" rx="184" ry="20" fill="#0C0602" opacity="0.62" />

    <!-- Golden ember aroma aura revealed under cloche -->
    <ellipse id="emberAura" cx="240" cy="308" rx="160" ry="74" fill="url(#emberCore)" />

    <!-- Rising stylized steam ribbons -->
    <g id="steamGroup" fill="none" stroke="url(#steamGrad)" stroke-linecap="round">
      <path id="steam1" d="M 186,320 C 170,278 202,248 184,206 C 172,178 192,154 186,132" stroke-width="6.5" />
      <path id="steam2" d="M 240,322 C 258,274 224,242 244,196 C 256,166 236,142 242,116" stroke-width="7.5" />
      <path id="steam3" d="M 294,320 C 310,278 278,248 296,208 C 308,180 288,158 294,136" stroke-width="6.0" />
    </g>

    <!-- Brushed metallic serving platter -->
    <g id="platterRig">
      <ellipse cx="240" cy="346" rx="188" ry="26" fill="url(#platterSilver)" stroke="#FFFFFF" stroke-opacity="0.65" stroke-width="2" />
      <ellipse cx="240" cy="342" rx="146" ry="16" fill="#1C1917" opacity="0.62" />
      <ellipse cx="240" cy="340" rx="112" ry="12" fill="url(#emberCore)" opacity="0.88" />
    </g>

    <!-- Floating warm ember sparks -->
    <g id="sparks">
      <circle cx="164" cy="292" r="4" fill="#FDE047" />
      <circle cx="316" cy="284" r="3.5" fill="#FDBA74" />
      <circle cx="222" cy="264" r="3" fill="#FFFBEB" />
      <circle cx="274" cy="252" r="4.2" fill="#F59E0B" />
    </g>

    <!-- Lifting Warm-Copper Fine-Dining Cloche Dome -->
    <g id="clocheRig" filter="url(#copperDrop)">
      <!-- Top sculpted finial knob -->
      <circle cx="240" cy="116" r="18" fill="url(#copperDome)" stroke="#FED7AA" stroke-width="2" />
      <rect x="231" y="130" width="18" height="14" rx="4" fill="#9A3412" />
      <!-- Volumetric copper dome -->
      <path d="M 88,312 C 88,204 152,140 240,140 C 328,140 392,204 392,312 Z"
        fill="url(#copperDome)" stroke="#FED7AA" stroke-opacity="0.72" stroke-width="2.6" />
      <!-- Studio softbox curved highlight on dome -->
      <path d="M 122,286 C 128,214 170,166 226,158 C 188,176 156,222 148,284 Z"
        fill="#FFFFFF" opacity="0.38" />
      <!-- Rolled copper rim lip -->
      <rect x="78" y="304" width="324" height="18" rx="9" fill="url(#copperDome)" stroke="#FFEDD5" stroke-opacity="0.78" stroke-width="1.8" />
    </g>

    <!-- Bottom culinary caption capsule -->
    <g id="culinaryPill">
      <rect x="52" y="388" width="376" height="56" rx="28" fill="rgba(28, 12, 6, 0.88)"
        stroke="#FDBA74" stroke-opacity="0.68" stroke-width="2.0" />
      <text x="240" y="424" text-anchor="middle" font-size="22" font-weight="800" letter-spacing="0.8" fill="#FFF7ED">{lbl}</text>
    </g>
  </svg>
"""
    script_body = """
  const clocheRig = document.getElementById('clocheRig');
  const emberAura = document.getElementById('emberAura');
  const steamGroup = document.getElementById('steamGroup');
  const sparks = document.getElementById('sparks');
  const culinaryPill = document.getElementById('culinaryPill');

  window.__setFrame = function(frameIdx, totalFrames, fps) {
    const t = resolveTime(frameIdx, totalFrames, fps, HERO_TIME);
    const liftP = easeInOutCubic(clamp((t - 0.24) / 0.96, 0, 1));
    const hover = Math.sin(t * 2.5) * 4.5 * liftP;
    const liftY = lerp(22, -72, liftP) + hover;
    const tilt = lerp(0, -10.5, liftP) + Math.sin(t * 1.8) * 1.8 * liftP;
    clocheRig.setAttribute(
      'transform',
      `translate(240, ${(230 + liftY).toFixed(2)}) rotate(${tilt.toFixed(2)}) translate(-240, -230)`
    );

    const auraOp = clamp(0.18 + 0.82 * liftP, 0, 1) * (0.90 + 0.10 * Math.sin(t * 5.2));
    emberAura.setAttribute('opacity', auraOp.toFixed(3));

    const steamShift = -((t * 28) % 34);
    steamGroup.setAttribute('transform', `translate(0, ${steamShift.toFixed(2)})`);
    steamGroup.setAttribute('opacity', (liftP * 0.92).toFixed(3));

    sparks.setAttribute('transform', `translate(0, ${(-liftP * 18 + Math.sin(t * 4.2) * 5).toFixed(2)})`);
    sparks.setAttribute('opacity', liftP.toFixed(3));

    culinaryPill.setAttribute('opacity', easeOutCubic(clamp((t - 0.16) / 0.38, 0, 1)).toFixed(3));
  };
"""
    return _wrap_html_doc(
        title="Culinary Flame Cloche 3D",
        width=width,
        height=height,
        body_html=body_html,
        extra_css="",
        script_body=script_body,
        hero_time_sec=hero_time_sec,
    )


# ==============================================================================
# SEMANTIC CROSS-INDUSTRY 3D ASSET MATCHER (18 ASSETS, ALL NON-SAAS INDUSTRIES)
# ==============================================================================

_SEMANTIC_3D_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "studio_cinema_camera_3d",
        ("camera", "ống kính", "điện ảnh", "ánh sáng", "studio", "quay phim", "góc máy", "lens", "sản phẩm", "logo", "dựng phim", "video"),
    ),
    (
        "floating_search_bar_ui_pill",
        ("tìm kiếm", "search", "prompt", "câu lệnh", "gõ", "tra cứu", "nhập", "từ khóa", "hỏi ai", "công cụ"),
    ),
    (
        "skincare_serum_dropper_3d",
        ("serum", "da", "skincare", "dưỡng", "tinh chất", "mỹ phẩm", "làm đẹp", "chăm sóc", "nha khoa", "collagen", "spa", "thẩm mỹ", "bác sĩ"),
    ),
    (
        "culinary_flame_cloche_3d",
        ("nướng", "món ăn", "ẩm thực", "bếp", "ngon", "hương vị", "nhà hàng", "cà phê", "trà", "thực đơn", "nấu", "đầu bếp"),
    ),
    (
        "neon_3d_map_pin_capsule",
        ("vị trí", "bản đồ", "địa điểm", "trung tâm", "tọa độ", "khu vực", "map", "quận", "địa chỉ"),
    ),
    (
        "neon_3d_amenity_badge_capsule",
        ("tiện ích", "công viên", "hồ bơi", "5 sao", "đẳng cấp", "chất lượng", "chứng nhận", "uy tín", "tiêu chuẩn"),
    ),
    (
        "neon_rim_broll_polaroid_card",
        ("khung hình", "hình ảnh", "bức ảnh", "polaroid", "chụp", "b-roll", "gallery", "bộ sưu tập", "thời trang"),
    ),
    (
        "glossy_gold_coin_orb",
        ("đồng tiền", "tiền xu", "lãi suất", "lợi nhuận", "đầu tư", "vàng", "giá trị", "doanh thu", "thưởng", "sinh lời"),
    ),
    (
        "neon_hand_house_key",
        ("chìa khóa", "bàn giao", "khóa", "sở hữu", "mở khóa", "trao tay"),
    ),
    (
        "isometric_villa_cube_3d",
        ("biệt thự", "villa", "dự án", "tòa nhà", "căn hộ", "nhà phố", "nhà"),
    ),
    (
        "metallic_house_icon_3d",
        ("mái nhà", "tổ ấm", "an cư", "mua nhà"),
    ),
    (
        "gold_banknote_3d",
        ("tiền", "tỷ", "triệu", "ngân sách", "tài chính", "chi phí", "dòng tiền", "đô la"),
    ),
    (
        "metallic_cash_stack_3d",
        ("tiết kiệm", "vốn", "tích lũy", "thanh toán", "trả góp"),
    ),
    (
        "chrome_handshake_3d",
        ("hợp tác", "chốt đơn", "ký kết", "đối tác", "cam kết", "đồng hành", "thỏa thuận", "khách hàng"),
    ),
    (
        "frosted_balance_scale_3d",
        ("cân bằng", "so sánh", "đánh đổi", "cân nhắc", "rủi ro", "công bằng", "pháp lý"),
    ),
    (
        "glossy_red_hourglass_3d",
        ("chờ", "đợi", "trì hoãn", "cơ hội", "trôi qua", "gấp", "chậm"),
    ),
    (
        "beveled_glass_clock_3d",
        ("thời gian", "đồng hồ", "nhanh", "phút", "giờ", "năm sau", "tốc độ", "lịch trình"),
    ),
    (
        "extruded_3d_pillar_chart",
        ("tăng trưởng", "biểu đồ", "thống kê", "phần trăm", "số liệu", "vượt trội", "doanh số"),
    ),
)

_INDUSTRY_DEFAULT_3D_ASSET: dict[str, str] = {
    "storytelling_vlog": "studio_cinema_camera_3d",
    "media_creative": "studio_cinema_camera_3d",
    "media_production": "studio_cinema_camera_3d",
    "product_studio": "studio_cinema_camera_3d",
    "real_estate": "neon_3d_map_pin_capsule",
    "real_estate_luxury": "neon_3d_map_pin_capsule",
    "skincare_beauty": "skincare_serum_dropper_3d",
    "beauty_skincare": "skincare_serum_dropper_3d",
    "cosmetics": "skincare_serum_dropper_3d",
    "dental_clinic": "skincare_serum_dropper_3d",
    "healthcare_medical": "skincare_serum_dropper_3d",
    "fnb_culinary": "culinary_flame_cloche_3d",
    "food_beverage": "culinary_flame_cloche_3d",
    "restaurant": "culinary_flame_cloche_3d",
    "finance_wealth": "glossy_gold_coin_orb",
    "personal_finance": "glossy_gold_coin_orb",
    "business_coaching": "glossy_gold_coin_orb",
    "education_edtech": "floating_search_bar_ui_pill",
    "ai_creative_tutorial": "floating_search_bar_ui_pill",
    "course_creator": "floating_search_bar_ui_pill",
    "fashion_lifestyle": "neon_rim_broll_polaroid_card",
    "luxury_retail": "neon_rim_broll_polaroid_card",
    "ecommerce_product": "neon_rim_broll_polaroid_card",
    "travel_hospitality": "neon_3d_amenity_badge_capsule",
    "resort_hotel": "neon_3d_amenity_badge_capsule",
    "fitness_wellness": "beveled_glass_clock_3d",
    "legal_consulting": "chrome_handshake_3d",
    "b2b_services": "chrome_handshake_3d",
}


def match_semantic_3d_asset(text_vi: str, industry_id: str = "storytelling_vlog") -> str:
    """Semantically map Vietnamese transcript/callout text + industry to one of the 18 3D assets."""
    clean = unicodedata.normalize("NFC", str(text_vi or "")).lower().strip()
    if clean:
        best_asset = ""
        best_score = 0
        for asset_id, keywords in _SEMANTIC_3D_RULES:
            score = 0
            for kw in keywords:
                if kw in clean:
                    # Longer multi-word phrases carry higher semantic specificity
                    score += 2 if " " in kw else 1
            if score > best_score:
                best_score = score
                best_asset = asset_id
        if best_asset:
            return best_asset

    ind_key = unicodedata.normalize("NFC", str(industry_id or "storytelling_vlog")).lower().strip()
    if ind_key in _INDUSTRY_DEFAULT_3D_ASSET:
        return _INDUSTRY_DEFAULT_3D_ASSET[ind_key]
    for k, aid in _INDUSTRY_DEFAULT_3D_ASSET.items():
        if k in ind_key or ind_key in k:
            return aid
    return "studio_cinema_camera_3d"


# ==============================================================================
# PUBLIC REGISTRY & BUILDER API
# ==============================================================================

ASSET_REGISTRY: dict[str, Callable[..., str]] = {
    "neon_hand_house_key": build_neon_hand_house_key,
    "gold_banknote_3d": build_gold_banknote_3d,
    "glossy_red_hourglass_3d": build_glossy_red_hourglass_3d,
    "metallic_house_icon_3d": build_metallic_house_icon_3d,
    "metallic_cash_stack_3d": build_metallic_cash_stack_3d,
    "chrome_handshake_3d": build_chrome_handshake_3d,
    "isometric_villa_cube_3d": build_isometric_villa_cube_3d,
    "frosted_balance_scale_3d": build_frosted_balance_scale_3d,
    "beveled_glass_clock_3d": build_beveled_glass_clock_3d,
    "extruded_3d_pillar_chart": build_extruded_3d_pillar_chart,
    "neon_3d_map_pin_capsule": build_neon_3d_map_pin_capsule,
    "neon_3d_amenity_badge_capsule": build_neon_3d_amenity_badge_capsule,
    "floating_search_bar_ui_pill": build_floating_search_bar_ui_pill,
    "neon_rim_broll_polaroid_card": build_neon_rim_broll_polaroid_card,
    "glossy_gold_coin_orb": build_glossy_gold_coin_orb,
    "studio_cinema_camera_3d": build_studio_cinema_camera_3d,
    "skincare_serum_dropper_3d": build_skincare_serum_dropper_3d,
    "culinary_flame_cloche_3d": build_culinary_flame_cloche_3d,
}


def _resolve_dimensions(
    asset_id: str,
    width: int | None,
    height: int | None,
    params: dict[str, Any],
) -> tuple[int, int]:
    meta = ASSET_META[asset_id]
    if asset_id == "isometric_villa_cube_3d" and str(params.get("mode", "single")).lower() == "matrix_cascade":
        default_w = int(meta["matrix_width"])
        default_h = int(meta["matrix_height"])
    else:
        default_w = int(meta["width"])
        default_h = int(meta["height"])
    return (
        int(width) if width is not None else default_w,
        int(height) if height is not None else default_h,
    )


def _engine_script_path() -> Path:
    engine = Path(__file__).resolve().parent / "web_cinema_plate_engine.mjs"
    if not engine.is_file():
        raise FileNotFoundError(f"web_cinema_plate_engine.mjs not found at {engine}")
    return engine


def build_3d_asset_html(asset_id: str, **params: Any) -> str:
    """Build deterministic self-contained HTML for any catalog 3D asset/icon."""
    if asset_id not in ASSET_REGISTRY:
        valid = ", ".join(ASSETS_3D_CATALOG_V95)
        raise KeyError(f"Unknown 3D asset_id '{asset_id}'. Expected one of: {valid}")
    builder = ASSET_REGISTRY[asset_id]
    return builder(**params)


def render_3d_asset_mov(
    asset_id: str,
    out_mov: Path | str,
    *,
    width: int | None = None,
    height: int | None = None,
    duration_sec: float = 3.0,
    fps: int = 60,
    scale: float = 2.0,
    alpha_codec: str = "qtrle",
    **params: Any,
) -> Path:
    """
    Render a volumetric 3D asset to a transparent RGBA MOV via
    `web_cinema_plate_engine.mjs` at @2x supersampled crispness.
    """
    if asset_id not in ASSET_REGISTRY:
        valid = ", ".join(ASSETS_3D_CATALOG_V95)
        raise KeyError(f"Unknown 3D asset_id '{asset_id}'. Expected one of: {valid}")

    w, h = _resolve_dimensions(asset_id, width, height, params)
    html_text = build_3d_asset_html(asset_id, width=w, height=h, **params)
    out_path = Path(out_mov).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    engine = _engine_script_path()
    with tempfile.TemporaryDirectory(prefix="v83_3d_mov_") as tmp_dir:
        html_file = Path(tmp_dir) / f"{asset_id}.html"
        html_file.write_text(html_text, encoding="utf-8")

        cmd = [
            "node",
            str(engine),
            "--html",
            str(html_file),
            "--out",
            str(out_path),
            "--mode",
            "mov",
            "--width",
            str(w),
            "--height",
            str(h),
            "--duration",
            f"{float(duration_sec):.4f}",
            "--fps",
            str(int(fps)),
            "--scale",
            f"{float(scale):.3f}",
            "--alpha-codec",
            str(alpha_codec),
            "--quiet",
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
                                  timeout=RENDER_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"web_cinema_plate_engine.mjs timed out after {RENDER_TIMEOUT_S} s for '{asset_id}'") from None
        if proc.returncode != 0:
            raise RuntimeError(
                f"web_cinema_plate_engine.mjs failed for '{asset_id}' (code {proc.returncode}):\n"
                f"STDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
            )

    if not out_path.is_file() or out_path.stat().st_size == 0:
        raise RuntimeError(f"Expected rendered MOV missing or empty: {out_path}")
    return out_path


def render_3d_assets_batch(
    jobs: list[dict[str, Any]],
    *,
    concurrency: int = 4,
) -> list[Path]:
    """
    Render multiple 3D assets (MOV or still PNG) in ONE shared headless Chrome
    session via `web_cinema_plate_engine.mjs --batch-json`.

    Each job dict accepts:
      - asset_id (str, required)
      - out (Path | str, required)
      - mode ("mov" | "still" | "auto", optional)
      - width, height (int, optional)
      - duration_sec / duration (float, default 3.0)
      - fps (int, default 60)
      - scale (float, default 2.0)
      - alpha_codec ("qtrle" | "prores4444", default "qtrle")
      - frame_idx / frameIdx (int, optional for still mode)
      - frames (int, optional for still mode)
      - params (dict, optional kwargs passed to build_3d_asset_html)
    """
    if not jobs:
        return []

    engine = _engine_script_path()
    out_paths: list[Path] = []

    with tempfile.TemporaryDirectory(prefix="v83_3d_batch_") as tmp_dir:
        tmp_root = Path(tmp_dir)
        engine_jobs: list[dict[str, Any]] = []

        for idx, job in enumerate(jobs):
            asset_id = str(job["asset_id"])
            if asset_id not in ASSET_REGISTRY:
                raise KeyError(f"Unknown 3D asset_id '{asset_id}' in batch job #{idx}")

            params = dict(job.get("params") or {})
            for extra_k in ("mode", "variant", "denomination", "left_label", "right_label", "pill_top", "pill_bottom", "hero_time_sec"):
                if extra_k in job and extra_k not in params and extra_k != "mode":
                    params[extra_k] = job[extra_k]
            if "asset_mode" in job and "mode" not in params:
                params["mode"] = job["asset_mode"]

            w, h = _resolve_dimensions(
                asset_id,
                job.get("width"),
                job.get("height"),
                params,
            )
            html_text = build_3d_asset_html(asset_id, width=w, height=h, **params)
            html_file = tmp_root / f"job_{idx:03d}_{asset_id}.html"
            html_file.write_text(html_text, encoding="utf-8")

            out_path = Path(job["out"]).resolve()
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_paths.append(out_path)

            render_mode = str(job.get("render_mode") or job.get("mode_render") or "auto")
            if render_mode == "auto" and job.get("mode") in ("mov", "still", "sequence"):
                render_mode = str(job["mode"])

            e_job: dict[str, Any] = {
                "html": str(html_file),
                "out": str(out_path),
                "mode": render_mode,
                "width": w,
                "height": h,
                "scale": float(job.get("scale", 2.0)),
                "fps": int(job.get("fps", 60)),
                "alphaCodec": str(job.get("alpha_codec", job.get("alphaCodec", "qtrle"))),
            }
            if job.get("frame_idx") is not None or job.get("frameIdx") is not None:
                e_job["frameIdx"] = int(
                    job["frame_idx"] if job.get("frame_idx") is not None else job["frameIdx"]
                )
                e_job["frames"] = int(job.get("frames", 180))
            elif render_mode != "still" and out_path.suffix.lower() != ".png":
                e_job["duration"] = float(
                    job.get("duration_sec", job.get("duration", ASSET_META[asset_id]["default_duration_sec"]))
                )
            engine_jobs.append(e_job)

        batch_json_path = tmp_root / "batch_jobs.json"
        batch_payload = {
            "concurrency": max(1, min(4, int(concurrency))),
            "jobs": engine_jobs,
        }
        batch_json_path.write_text(json.dumps(batch_payload, indent=2), encoding="utf-8")

        cmd = [
            "node",
            str(engine),
            "--batch-json",
            str(batch_json_path),
            "--concurrency",
            str(max(1, min(4, int(concurrency)))),
            "--quiet",
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
                                  timeout=RENDER_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"Batch render timed out after {RENDER_TIMEOUT_S} s") from None
        if proc.returncode != 0:
            raise RuntimeError(
                f"Batch render failed (code {proc.returncode}):\n"
                f"STDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
            )

    for p in out_paths:
        if not p.is_file() or p.stat().st_size == 0:
            raise RuntimeError(f"Expected batch output missing or empty: {p}")
    return out_paths


# ==============================================================================
# SELF-TEST & DARK STUDIO SHOWCASE GRID GENERATOR
# ==============================================================================

_FORBIDDEN_EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001FAFF"
    "\U00002600-\U000026FF"
    "\U00002700-\U000027BF"
    "]"
)


def run_self_test() -> dict[str, Any]:
    """Validate catalog completeness (10 legacy + 8 v9.5 = 18), purity constraints, and semantic matcher."""
    source_text = Path(__file__).resolve().read_text(encoding="utf-8")
    errors: list[str] = []

    if len(ASSETS_3D_CATALOG) != 10:
        errors.append(f"Expected 10 legacy catalog entries, got {len(ASSETS_3D_CATALOG)}")
    if len(ASSETS_3D_CATALOG_V95) != 18:
        errors.append(f"Expected 18 v9.5 catalog entries, got {len(ASSETS_3D_CATALOG_V95)}")
    if set(ASSETS_3D_CATALOG_V95) != set(ASSET_REGISTRY.keys()):
        errors.append("ASSETS_3D_CATALOG_V95 and ASSET_REGISTRY keys mismatch")
    if set(ASSETS_3D_CATALOG_V95) != set(ASSET_META.keys()):
        errors.append("ASSETS_3D_CATALOG_V95 and ASSET_META keys mismatch")

    # Source hygiene checks (avoid literal forbidden strings in check)
    home_probe = "/" + "home" + "/" + "thanh"
    if home_probe in source_text:
        errors.append("Hardcoded user home path detected in module source")
    if _FORBIDDEN_EMOJI_RE.search(source_text):
        errors.append("Raw Unicode emoji detected in module source")

    test_cases: list[tuple[str, dict[str, Any]]] = [
        ("neon_hand_house_key", {}),
        ("gold_banknote_3d", {"mode": "single"}),
        ("gold_banknote_3d", {"mode": "cascade"}),
        ("glossy_red_hourglass_3d", {}),
        ("metallic_house_icon_3d", {}),
        ("metallic_cash_stack_3d", {}),
        ("chrome_handshake_3d", {}),
        ("isometric_villa_cube_3d", {"mode": "single"}),
        ("isometric_villa_cube_3d", {"mode": "matrix_cascade"}),
        ("frosted_balance_scale_3d", {"variant": "balanced_slate"}),
        ("frosted_balance_scale_3d", {"variant": "tilted_crimson"}),
        ("beveled_glass_clock_3d", {}),
        ("extruded_3d_pillar_chart", {}),
        # v9.5.0 8 new cross-industry procedural 3D assets
        ("neon_3d_map_pin_capsule", {"label_text": "VỊ TRÍ TRUNG TÂM"}),
        ("neon_3d_amenity_badge_capsule", {"label_text": "TIỆN ÍCH 5 SAO"}),
        ("floating_search_bar_ui_pill", {"query_text": "khóa chặt ánh sáng & logo"}),
        ("neon_rim_broll_polaroid_card", {"caption_text": "KHUNG HÌNH ĐIỆN ẢNH"}),
        ("glossy_gold_coin_orb", {"symbol_text": "$"}),
        ("studio_cinema_camera_3d", {"lens_label": "35MM T1.4"}),
        ("skincare_serum_dropper_3d", {"label_text": "SERUM PHỤC HỒI DA"}),
        ("culinary_flame_cloche_3d", {"label_text": "MÓN NƯỚNG BẾP TRƯỞNG"}),
    ]

    checked: list[dict[str, Any]] = []
    for asset_id, params in test_cases:
        html = build_3d_asset_html(asset_id, **params)
        tag = f"{asset_id}({params})"
        if "window.__setFrame" not in html:
            errors.append(f"{tag}: missing window.__setFrame")
        if "@keyframes" in html:
            errors.append(f"{tag}: forbidden CSS @keyframes detected")
        if re.search(r"\btransition\s*:", html):
            errors.append(f"{tag}: forbidden CSS transition detected")
        if re.search(r"https?://", html, flags=re.IGNORECASE):
            errors.append(f"{tag}: forbidden external URL detected")
        if _FORBIDDEN_EMOJI_RE.search(html):
            errors.append(f"{tag}: raw Unicode emoji detected in HTML")
        checked.append({"asset_id": asset_id, "params": params, "html_bytes": len(html.encode("utf-8"))})

    # Verify semantic matcher across keywords and non-SaaS industries
    sem_probes = [
        ("cầm camera quay ánh sáng studio", "storytelling_vlog", "studio_cinema_camera_3d"),
        ("nhập câu lệnh prompt tìm kiếm", "education_edtech", "floating_search_bar_ui_pill"),
        ("serum dưỡng phục hồi làn da", "skincare_beauty", "skincare_serum_dropper_3d"),
        ("món nướng hương vị bếp trưởng", "fnb_culinary", "culinary_flame_cloche_3d"),
        ("vị trí trung tâm trên bản đồ", "real_estate", "neon_3d_map_pin_capsule"),
        ("đầu tư sinh lời lãi suất cao", "finance_wealth", "glossy_gold_coin_orb"),
        ("", "fnb_culinary", "culinary_flame_cloche_3d"),
        ("", "skincare_beauty", "skincare_serum_dropper_3d"),
        ("", "storytelling_vlog", "studio_cinema_camera_3d"),
    ]
    for txt, ind, expected in sem_probes:
        got = match_semantic_3d_asset(txt, ind)
        if got != expected:
            errors.append(f"match_semantic_3d_asset({txt!r}, {ind!r}) -> {got!r}, expected {expected!r}")

    report = {
        "ok": len(errors) == 0,
        "catalog_count": len(ASSETS_3D_CATALOG),
        "catalog_v95_count": len(ASSETS_3D_CATALOG_V95),
        "cases_verified": len(checked),
        "errors": errors,
        "cases": checked,
    }
    return report


def _load_pil_font(size: int, bold: bool = True) -> Any:
    from PIL import ImageFont

    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    # Also scan system fonts via fc-match if available
    try:
        pattern = "Be Vietnam Pro:bold" if bold else "Be Vietnam Pro:regular"
        res = subprocess.run(
            ["fc-match", "-f", "%{file}\n", pattern],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=PROBE_TIMEOUT_S,
        )
        matched = res.stdout.strip()
        if matched and os.path.isfile(matched):
            candidates.insert(0, matched)
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"assets_3d_icon_library: WARNING: fc-match failed ({exc}); using the bundled font list", file=sys.stderr)

    for path_str in candidates:
        if os.path.isfile(path_str):
            try:
                return ImageFont.truetype(path_str, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def render_smoke_showcase(out_jpg: Path | str, *, concurrency: int = 4) -> Path:
    """
    Render hero mid-motion frames of ALL 10 volumetric 3D assets (12 crisp tiles
    including both single & cascade gold banknotes and both balanced_slate &
    tilted_crimson balance scales) on a sleek dark studio 4x3 presentation grid.
    """
    from PIL import Image, ImageDraw

    showcase_tiles: list[dict[str, Any]] = [
        {
            "num": "01",
            "label": "neon_hand_house_key",
            "spec": "540x540 | Dual Neon Bloom + Pendulum",
            "asset_id": "neon_hand_house_key",
            "params": {"hero_time_sec": 0.92},
        },
        {
            "num": "02",
            "label": "gold_banknote_3d [single]",
            "spec": "600x400 | 4-Layer Extruded Bullion",
            "asset_id": "gold_banknote_3d",
            "params": {"mode": "single", "hero_time_sec": 1.15},
        },
        {
            "num": "03",
            "label": "gold_banknote_3d [cascade]",
            "spec": "600x400 | 5-Bill 3D Cascade",
            "asset_id": "gold_banknote_3d",
            "params": {"mode": "cascade", "hero_time_sec": 1.25},
        },
        {
            "num": "04",
            "label": "glossy_red_hourglass_3d",
            "spec": "480x560 | Candy-Red Fresnel + Sand",
            "asset_id": "glossy_red_hourglass_3d",
            "params": {"hero_time_sec": 1.15},
        },
        {
            "num": "05",
            "label": "metallic_house_icon_3d",
            "spec": "256x256 | CAD Champagne Socket",
            "asset_id": "metallic_house_icon_3d",
            "params": {"hero_time_sec": 1.35},
        },
        {
            "num": "06",
            "label": "metallic_cash_stack_3d",
            "spec": "256x256 | 3-Layer Stack + 45deg Glint",
            "asset_id": "metallic_cash_stack_3d",
            "params": {"hero_time_sec": 1.40},
        },
        {
            "num": "07",
            "label": "chrome_handshake_3d",
            "spec": "440x340 | 7-Layer Volumetric Sculpt",
            "asset_id": "chrome_handshake_3d",
            "params": {"hero_time_sec": 1.25},
        },
        {
            "num": "08",
            "label": "isometric_villa_cube_3d",
            "spec": "360x380 | 30deg Teal + Gold Trim",
            "asset_id": "isometric_villa_cube_3d",
            "params": {"mode": "single", "hero_time_sec": 1.35},
        },
        {
            "num": "09",
            "label": "frosted_balance_scale_3d [slate]",
            "spec": "440x320 | 0.0deg Gravity-Locked",
            "asset_id": "frosted_balance_scale_3d",
            "params": {"variant": "balanced_slate", "hero_time_sec": 1.75},
        },
        {
            "num": "10",
            "label": "frosted_balance_scale_3d [crimson]",
            "spec": "440x320 | +12.5deg Heavy House Tilt",
            "asset_id": "frosted_balance_scale_3d",
            "params": {"variant": "tilted_crimson", "hero_time_sec": 1.75},
        },
        {
            "num": "11",
            "label": "beveled_glass_clock_3d",
            "spec": "420x420 | 135/315 Bevel + 4 Trails",
            "asset_id": "beveled_glass_clock_3d",
            "params": {"hero_time_sec": 1.55},
        },
        {
            "num": "12",
            "label": "extruded_3d_pillar_chart",
            "spec": "640x560 | 3D Columns + Parabolic Pills",
            "asset_id": "extruded_3d_pillar_chart",
            "params": {"hero_time_sec": 2.35},
        },
    ]

    out_path = Path(out_jpg).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="v83_3d_showcase_") as tmp_dir:
        tmp_root = Path(tmp_dir)
        batch_jobs: list[dict[str, Any]] = []
        png_files: list[Path] = []
        for idx, tile in enumerate(showcase_tiles):
            png_path = tmp_root / f"tile_{idx:02d}_{tile['asset_id']}.png"
            png_files.append(png_path)
            batch_jobs.append(
                {
                    "asset_id": tile["asset_id"],
                    "out": png_path,
                    "render_mode": "still",
                    "scale": 2.0,
                    "params": tile["params"],
                }
            )

        render_3d_assets_batch(batch_jobs, concurrency=concurrency)

        # Compose 4x3 dark studio contact sheet (2560 x 1980)
        cols, rows = 4, 3
        tile_w, tile_h = 600, 560
        pad_x, pad_y = 28, 28
        header_h = 112
        margin = 36

        sheet_w = margin * 2 + cols * tile_w + (cols - 1) * pad_x
        sheet_h = margin * 2 + header_h + rows * tile_h + (rows - 1) * pad_y

        sheet = Image.new("RGBA", (sheet_w, sheet_h), (8, 11, 17, 255))
        draw = ImageDraw.Draw(sheet)

        # Subtle architectural studio grid background (solid dark slate RGB so alpha stays opaque)
        for gx in range(0, sheet_w, 48):
            draw.line([(gx, 0), (gx, sheet_h)], fill=(15, 20, 30, 255), width=1)
        for gy in range(0, sheet_h, 48):
            draw.line([(0, gy), (sheet_w, gy)], fill=(15, 20, 30, 255), width=1)

        # Clean studio header band
        draw.rectangle([0, 0, sheet_w, margin + header_h - 14], fill=(10, 14, 22, 255))

        f_title = _load_pil_font(34, bold=True)
        f_sub = _load_pil_font(18, bold=False)
        f_badge = _load_pil_font(18, bold=True)
        f_spec = _load_pil_font(15, bold=False)

        draw.text(
            (margin, margin + 6),
            "PRO FILMCRAFT DIRECTOR v8.3.0  |  10 VOLUMETRIC 3D ASSETS & ICONS LIBRARY",
            font=f_title,
            fill=(248, 250, 252, 255),
        )
        draw.text(
            (margin, margin + 54),
            "3-Point Studio Lighting Rig (Key 315deg / Fill 135deg / Rim + AO)  |  100% Offline Procedural @2x 60fps Deterministic RGBA",
            font=f_sub,
            fill=(165, 180, 200, 255),
        )
        draw.line(
            [(margin, margin + header_h - 14), (sheet_w - margin, margin + header_h - 14)],
            fill=(198, 168, 102, 255),
            width=2,
        )

        for idx, tile in enumerate(showcase_tiles):
            r = idx // cols
            c = idx % cols
            x0 = margin + c * (tile_w + pad_x)
            y0 = margin + header_h + r * (tile_h + pad_y)
            x1 = x0 + tile_w
            y1 = y0 + tile_h

            # Sleek dark obsidian studio tile card
            draw.rounded_rectangle(
                [x0, y0, x1, y1],
                radius=22,
                fill=(15, 20, 30, 255),
                outline=(48, 60, 80, 255),
                width=2,
            )

            # Inner subtle stage pedestal
            stage_y0 = y0 + 54
            stage_y1 = y1 - 46
            stage_h = stage_y1 - stage_y0
            stage_w = tile_w - 32
            draw.rounded_rectangle(
                [x0 + 16, stage_y0, x1 - 16, stage_y1],
                radius=14,
                fill=(10, 14, 21, 255),
                outline=(28, 37, 52, 255),
                width=1,
            )
            # Subtle studio center crosshairs
            scx = x0 + tile_w // 2
            scy = stage_y0 + stage_h // 2
            draw.line([(x0 + 28, scy), (x1 - 28, scy)], fill=(20, 27, 39, 255), width=1)
            draw.line([(scx, stage_y0 + 14), (scx, stage_y1 - 14)], fill=(20, 27, 39, 255), width=1)

            # Top header bar inside tile
            draw.rounded_rectangle(
                [x0 + 16, y0 + 14, x0 + 54, y0 + 42],
                radius=8,
                fill=(217, 185, 118, 255),
            )
            draw.text((x0 + 24, y0 + 17), tile["num"], font=f_badge, fill=(14, 18, 26, 255))
            draw.text((x0 + 66, y0 + 17), tile["label"], font=f_badge, fill=(241, 245, 249, 255))

            # Fit rendered transparent RGBA asset inside stage box preserving aspect ratio
            asset_img = Image.open(png_files[idx]).convert("RGBA")
            max_w = stage_w - 28
            max_h = stage_h - 24
            scale_ratio = min(max_w / asset_img.width, max_h / asset_img.height)
            # Upscale tiny 256x256 sockets gracefully for crisp inspection (up to 1.45x)
            scale_ratio = min(scale_ratio, 1.45)
            new_w = max(1, int(round(asset_img.width * scale_ratio)))
            new_h = max(1, int(round(asset_img.height * scale_ratio)))
            resized = asset_img.resize((new_w, new_h), Image.Resampling.LANCZOS)

            paste_x = scx - new_w // 2
            paste_y = scy - new_h // 2
            sheet.alpha_composite(resized, (paste_x, paste_y))

            # Bottom technical spec strip
            draw.text(
                (x0 + 20, y1 - 34),
                tile["spec"],
                font=f_spec,
                fill=(148, 163, 184, 255),
            )

        rgb = sheet.convert("RGB")
        rgb.save(out_path, format="JPEG", quality=94, optimize=True)

    return out_path


# ==============================================================================
# CLI ENTRYPOINT
# ==============================================================================

def _parse_cli(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Pro FilmCraft Director v11.0.0 — Volumetric 3D Assets & Icons Procedural Library"
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Validate all 10 procedural 3D assets, determinism, offline purity, and zero emoji.",
    )
    parser.add_argument(
        "--smoke-showcase",
        type=str,
        default=None,
        metavar="OUT_JPG",
        help="Render a 4x3 dark studio presentation sheet of all 10 volumetric 3D assets.",
    )
    parser.add_argument(
        "--render-mov",
        type=str,
        default=None,
        metavar="ASSET_ID",
        help="Render a single 3D asset ID to transparent RGBA MOV.",
    )
    parser.add_argument(
        "--out",
        type=str,
        default=None,
        help="Output path for --render-mov.",
    )
    parser.add_argument(
        "--duration",
        type=float,
        default=3.0,
        help="Duration in seconds for --render-mov (default: 3.0).",
    )
    parser.add_argument(
        "--fps",
        type=int,
        default=60,
        help="FPS for --render-mov (default: 60).",
    )
    parser.add_argument(
        "--scale",
        type=float,
        default=2.0,
        help="Supersampling DPR scale (default: 2.0).",
    )
    parser.add_argument(
        "--alpha-codec",
        type=str,
        default="qtrle",
        choices=("qtrle", "prores4444"),
        help="Alpha codec for --render-mov (default: qtrle).",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=4,
        help="Parallel CDP tabs for --smoke-showcase (1..4, default: 4).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_cli(sys.argv[1:] if argv is None else argv)
    did_action = False

    if args.self_test:
        did_action = True
        report = run_self_test()
        print(json.dumps(report, indent=2, ensure_ascii=False))
        if not report["ok"]:
            return 1

    if args.smoke_showcase:
        did_action = True
        out_jpg = render_smoke_showcase(args.smoke_showcase, concurrency=args.concurrency)
        print(json.dumps({"ok": True, "smoke_showcase": str(out_jpg)}, ensure_ascii=False))

    if args.render_mov:
        did_action = True
        if not args.out:
            raise SystemExit("--render-mov requires --out <path.mov>")
        out_mov = render_3d_asset_mov(
            args.render_mov,
            args.out,
            duration_sec=args.duration,
            fps=args.fps,
            scale=args.scale,
            alpha_codec=args.alpha_codec,
        )
        print(json.dumps({"ok": True, "mov": str(out_mov)}, ensure_ascii=False))

    if not did_action:
        print(
            json.dumps(
                {
                    "catalog": list(ASSETS_3D_CATALOG),
                    "usage": "Run with --self-test, --smoke-showcase <out.jpg>, or --render-mov <asset_id> --out <file.mov>",
                },
                indent=2,
                ensure_ascii=False,
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
