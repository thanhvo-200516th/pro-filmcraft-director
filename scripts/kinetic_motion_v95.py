#!/usr/bin/env python3
"""kinetic_motion_v95.py — Pro FilmCraft Director v9.5.0 Subject-Tracked Kinetic & Shape-Mask Templates (`kt29..kt34`).

6 Cinema-Grade 60fps Deterministic HTML5/SVG/Canvas Templates:
  - `kt29_curved_crown_arc_and_split_halo`: Curved SVG `<textPath>` above speaker crown + 3-frame directional
    motion-blur chest keyword + optional `back|front|both` glowing 3D elliptical halo ring.
  - `kt30_chromatic_flash_word_stagger`: 100% verbatim Word-by-Word (`từng từ`) full-sentence engine with
    automatic rolling 2-line pagination (<=7 words/window, ZERO dropped words) across 3 modes
    (`flash_ignition`, `crimson_tile_cascade`, `editorial_blur_pop`).
  - `kt31_grapheme_caret_and_kerning_collapse`: NFC-safe Char-by-Char (`từng chữ`) via `Intl.Segmenter('vi')`
    across 3 modes (`caret_typewriter_hud`, `kerning_collapse`, `crown_cylinder_ring`).
  - `kt32_liquid_glass_pill_and_bento_matrix`: Sentence-by-Sentence (`từng câu`) across 3 modes
    (`liquid_glass_pill` 5-layer 45deg frosted acrylic, `bento_word_matrix` 4x3 glowing tiles, `bottom_aperture_sentence`).
  - `kt33_framed_pip_chapter_and_bar_race`: Framed Chapter Halo HUD (`chapter_halo_hud`) & glowing
    horizontal progress bar race card (`bar_race_card`) paired with a verbatim bottom word rail.
  - `kt34_shape_mask_transitions`: Video entrance & shape-mask transitions (`tile_grid_3x3_unmask`,
    `square_aperture_hud_wipe`, `cream_gallery_collage_mat`, `curved_frame_peel_outro`).

Guarantees:
  - Deterministic `window.__setFrame(frameIdx, totalFrames, fps)` (ZERO `@keyframes`, ZERO `transition:`,
    ZERO `requestAnimationFrame`, ZERO external CDN URLs, ZERO hardcoded user home paths).
  - Native Subject-Tracking JS interpolator (`TRACK_SAMPLES`) smoothly driving `translate3d(dx*gainX, dy*gainY, 0)`.
  - Verified 134/134 Vietnamese NFC `@font-face` rules via `font_vietnamese_guard.py` + `0.32em/0.22em` diacritic safe padding.
"""
from __future__ import annotations

import argparse
import html as html_lib
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any, Sequence

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

# ==============================================================================
# CANONICAL CATALOG & METADATA
# ==============================================================================

V95_KINETIC_TEMPLATES: tuple[str, ...] = (
    "kt29_curved_crown_arc_and_split_halo",
    "kt30_chromatic_flash_word_stagger",
    "kt31_grapheme_caret_and_kerning_collapse",
    "kt32_liquid_glass_pill_and_bento_matrix",
    "kt33_framed_pip_chapter_and_bar_race",
    "kt34_shape_mask_transitions",
)

V95_TEMPLATE_META: dict[str, dict[str, Any]] = {
    "kt29_curved_crown_arc_and_split_halo": {
        "layout_silhouette": "SIL_CROWN_ARC_HALO",
        "default_entrance_style": "crown_arc_blur_pop_halo",
        "default_z_plane": "front",
        "default_rail": "full_canvas_crown_tracked",
        "default_blend_mode": "normal",
        "width": 1080,
        "height": 1920,
        "description": "v9.5 Curved SVG <textPath> crown arc + 3-frame directional horizontal blur chest keyword + optional back/front/both glowing 3D elliptical halo",
    },
    "kt30_chromatic_flash_word_stagger": {
        "layout_silhouette": "SIL_WORD_IGNITION_RAIL",
        "default_entrance_style": "chromatic_flash_word_stagger",
        "default_z_plane": "front",
        "default_rail": "lower_chest_rail",
        "default_blend_mode": "normal",
        "width": 1080,
        "height": 1920,
        "description": "v9.5 100% Verbatim Word-by-Word rolling 2-line caption engine (flash_ignition | crimson_tile_cascade | editorial_blur_pop) with zero word loss",
    },
    "kt31_grapheme_caret_and_kerning_collapse": {
        "layout_silhouette": "SIL_CHAR_HUD_COLLAPSE",
        "default_entrance_style": "grapheme_caret_or_kerning_collapse",
        "default_z_plane": "front",
        "default_rail": "center_chest_rail",
        "default_blend_mode": "normal",
        "width": 1080,
        "height": 1920,
        "description": "v9.5 NFC-safe Char-by-Char engine (caret_typewriter_hud | kerning_collapse | crown_cylinder_ring) using Intl.Segmenter('vi')",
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
        "description": "v9.5 Shape-Mask Video Transitions: tile_grid_3x3_unmask, square_aperture_hud_wipe, cream_gallery_collage_mat, or curved_frame_peel_outro",
    },
}


# ==============================================================================
# SHARED NFC, FONT GUARD & SUBJECT-TRACKING RUNTIME
# ==============================================================================

_CACHED_FONT_CSS: str | None = None


def _nfc(val: Any) -> str:
    if val is None:
        return ""
    return unicodedata.normalize("NFC", str(val).replace("\u200b", "").replace("\ufeff", ""))


def _esc(val: Any) -> str:
    return html_lib.escape(_nfc(val), quote=True)


def _get_offline_font_css() -> str:
    global _CACHED_FONT_CSS
    if _CACHED_FONT_CSS is not None:
        return _CACHED_FONT_CSS
    try:
        import font_vietnamese_guard as fvg

        _CACHED_FONT_CSS = fvg.build_offline_font_face_css()
    except Exception:
        _CACHED_FONT_CSS = ""
    return _CACHED_FONT_CSS


def _sanitize_track_samples(raw: Any) -> list[dict[str, float]]:
    if not isinstance(raw, list):
        return []
    out: list[dict[str, float]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        out.append(
            {
                "t_rel": float(item.get("t_rel", item.get("t", 0.0)) or 0.0),
                "dx": float(item.get("dx", 0.0) or 0.0),
                "dy": float(item.get("dy", 0.0) or 0.0),
                "head_cx": float(item.get("head_cx", 540.0) or 540.0),
                "crown_y": float(item.get("crown_y", 420.0) or 420.0),
            }
        )
    out.sort(key=lambda x: x["t_rel"])
    return out


def _normalize_timed_words(
    props: dict[str, Any],
    default_sentence: str,
    duration_sec: float,
) -> list[dict[str, Any]]:
    raw_words = props.get("words")
    out: list[dict[str, Any]] = []
    if isinstance(raw_words, list) and raw_words:
        n = len(raw_words)
        step = max(0.14, (max(0.6, duration_sec) - 0.16) / max(1, n))
        for idx, item in enumerate(raw_words):
            if isinstance(item, dict):
                w = _nfc(item.get("word") or item.get("text") or "").strip()
                if not w:
                    continue
                st = float(item.get("start", item.get("at_s", 0.06 + idx * step)))
                en = float(item.get("end", st + step * 0.92))
                out.append({"word": w, "start": round(st, 4), "end": round(max(st + 0.08, en), 4)})
            elif isinstance(item, (list, tuple)) and len(item) >= 3:
                w = _nfc(item[0]).strip()
                if w:
                    st, en = float(item[1]), float(item[2])
                    out.append({"word": w, "start": round(st, 4), "end": round(max(st + 0.08, en), 4)})
            elif isinstance(item, str) and item.strip():
                st = 0.06 + idx * step
                out.append({"word": _nfc(item).strip(), "start": round(st, 4), "end": round(st + step * 0.92, 4)})
    if not out:
        text = _nfc(
            props.get("sentence_text")
            or props.get("main_text")
            or props.get("hero_text")
            or props.get("caption_text")
            or default_sentence
        ).strip()
        toks = [tok for tok in text.split() if tok]
        if not toks:
            toks = default_sentence.split()
        usable = max(0.8, duration_sec - 0.24)
        step = usable / max(1, len(toks))
        for idx, tok in enumerate(toks):
            st = 0.08 + idx * step
            out.append({"word": tok, "start": round(st, 4), "end": round(st + step * 0.92, 4)})
    return out


def _resolve_accent_hex(props: dict[str, Any], default_hex: str = "#FACC15") -> str:
    raw = _nfc(props.get("accent_hex") or props.get("jewel_accent") or props.get("accent") or "").strip()
    if raw.startswith("#") and len(raw) in (4, 7):
        return raw
    aliases = {
        "gold": "#FACC15",
        "amber": "#F59E0B",
        "coral": "#FF7849",
        "crimson": "#FF4D5E",
        "red": "#FF4D5E",
        "emerald": "#34D399",
        "mint": "#34D399",
        "cyan": "#38BDF8",
        "ice_cyan": "#38BDF8",
        "lime": "#A3E635",
        "purple": "#A855F7",
    }
    return aliases.get(raw.lower(), default_hex)


_SHARED_JS_RUNTIME = r"""
const TAU = Math.PI * 2;
function clamp(v, lo, hi) { return v < lo ? lo : (v > hi ? hi : v); }
function lerp(a, b, t) { return a + (b - a) * t; }
function smoothstep(e0, e1, x) {
  const t = clamp((x - e0) / Math.max(1e-6, e1 - e0), 0, 1);
  return t * t * (3 - 2 * t);
}
function easeOutCubic(t) { t = clamp(t, 0, 1); return 1 - Math.pow(1 - t, 3); }
function easeInOutCubic(t) { t = clamp(t, 0, 1); return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2; }
function easeOutExpo(t) { t = clamp(t, 0, 1); return t >= 1 ? 1 : 1 - Math.pow(2, -10 * t); }
function easeOutBack(t, s = 1.5) {
  t = clamp(t, 0, 1);
  const c3 = s + 1;
  return 1 + c3 * Math.pow(t - 1, 3) + s * Math.pow(t - 1, 2);
}
function splitGraphemesVi(str) {
  const clean = String(str || '').normalize('NFC');
  if (typeof Intl !== 'undefined' && Intl.Segmenter) {
    return Array.from(new Intl.Segmenter('vi', { granularity: 'grapheme' }).segment(clean), s => s.segment);
  }
  return Array.from(clean);
}
function resolveTime(frameIdx, totalFrames, fps, heroTime) {
  const safeFps = Math.max(1, Number(fps) || 60);
  if (!totalFrames || totalFrames <= 1) return heroTime;
  return Math.max(0, Number(frameIdx) || 0) / safeFps;
}
function sampleTrack(samples, t, defaultCx, defaultCrownY, gainX = 0.78, gainY = 0.62, maxClamp = 120) {
  if (!Array.isArray(samples) || samples.length === 0) {
    return { tx: 0, ty: 0, head_cx: defaultCx, crown_y: defaultCrownY };
  }
  let s0 = samples[0], s1 = samples[samples.length - 1];
  if (t <= s0.t_rel) {
    return {
      tx: clamp(s0.dx * gainX, -maxClamp, maxClamp),
      ty: clamp(s0.dy * gainY, -maxClamp, maxClamp),
      head_cx: s0.head_cx,
      crown_y: s0.crown_y,
    };
  }
  if (t >= s1.t_rel) {
    return {
      tx: clamp(s1.dx * gainX, -maxClamp, maxClamp),
      ty: clamp(s1.dy * gainY, -maxClamp, maxClamp),
      head_cx: s1.head_cx,
      crown_y: s1.crown_y,
    };
  }
  for (let i = 0; i < samples.length - 1; i++) {
    const a = samples[i], b = samples[i + 1];
    if (t >= a.t_rel && t <= b.t_rel) {
      const u = smoothstep(a.t_rel, b.t_rel, t);
      return {
        tx: clamp(lerp(a.dx, b.dx, u) * gainX, -maxClamp, maxClamp),
        ty: clamp(lerp(a.dy, b.dy, u) * gainY, -maxClamp, maxClamp),
        head_cx: lerp(a.head_cx, b.head_cx, u),
        crown_y: lerp(a.crown_y, b.crown_y, u),
      };
    }
  }
  return { tx: 0, ty: 0, head_cx: defaultCx, crown_y: defaultCrownY };
}
"""


def _wrap_v95_doc(
    *,
    title: str,
    width: int,
    height: int,
    extra_css: str,
    body_html: str,
    script_body: str,
    hero_time_sec: float,
    track_samples: list[dict[str, float]],
    track_gain_x: float = 0.78,
    track_gain_y: float = 0.62,
    track_clamp_px: float = 120.0,
) -> str:
    font_css = _get_offline_font_css()
    track_json = json.dumps(track_samples, ensure_ascii=False)
    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width={width}, height={height}, initial-scale=1.0" />
<title>{_esc(title)}</title>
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
  .vn-safe {{
    padding-top: 0.32em;
    padding-bottom: 0.22em;
    -webkit-text-stroke: 0px transparent;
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
{_SHARED_JS_RUNTIME}
  const STAGE_W = {width};
  const STAGE_H = {height};
  const HERO_TIME = {hero_time_sec:.4f};
  const TRACK_SAMPLES = {track_json};
  const TRACK_GAIN_X = {track_gain_x:.3f};
  const TRACK_GAIN_Y = {track_gain_y:.3f};
  const TRACK_CLAMP = {track_clamp_px:.1f};
{script_body}
  window.__setFrame(0, 1, 60);
}})();
</script>
</body>
</html>
"""


# ==============================================================================
# KT29: Curved Crown Arc + Directional Blur Chest Hero + Optional 3D Split Halo
# ==============================================================================

def _build_kt29_curved_crown_arc_and_split_halo(
    props: dict[str, Any],
    width: int,
    height: int,
    duration_sec: float,
    fps: int,
) -> str:
    setup_text = _nfc(props.get("setup_text") or props.get("lead_text") or "KHÔNG CẦN PHỨC TẠP").strip()
    hero_text = _nfc(
        props.get("hero_keyword")
        or props.get("hero_text")
        or props.get("main_text")
        or "GIỮ NGUYÊN KẾT CẤU GỐC"
    ).strip()
    sub_text = _nfc(props.get("sub_text") or props.get("accent_text") or "").strip()
    halo_plane = _nfc(props.get("halo_plane") or "both").strip().lower()
    if halo_plane not in ("back", "front", "both", "none"):
        halo_plane = "both"
    accent_hex = _resolve_accent_hex(props, "#FACC15")
    secondary_hex = _nfc(props.get("secondary_hex") or "#38BDF8").strip()
    crown_y_default = float(props.get("crown_y", round(height * 0.24)))
    head_cx_default = float(props.get("head_cx", round(width * 0.50)))
    chest_y = int(props.get("chest_y", round(height * 0.72)))
    show_chest_hero = bool(props.get("show_chest_hero", True))
    hero_time = float(props.get("hero_time_sec", min(1.25, max(0.55, duration_sec * 0.45))))

    # Scale hero font cleanly to prevent horizontal overflow on long sentences
    hero_len = max(1, len(hero_text))
    hero_font_px = int(props.get("hero_font_px") or (92 if hero_len <= 14 else (74 if hero_len <= 24 else 60)))

    extra_css = f"""
  #trackLayer {{
    position: absolute;
    inset: 0;
    will-change: transform;
  }}
  .chest-wrap {{
    display: {'block' if show_chest_hero else 'none'};
    position: absolute;
    left: 54px;
    right: 54px;
    top: {chest_y}px;
    transform: translateY(-50%);
    text-align: center;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 14px;
  }}
  .hero-svg-wrap {{
    width: 100%;
    display: flex;
    justify-content: center;
  }}
  .hero-word {{
    font-family: 'Be Vietnam Pro', 'Montserrat', sans-serif;
    font-size: {hero_font_px}px;
    font-weight: 900;
    line-height: 1.16;
    letter-spacing: -0.015em;
    color: #FFFFFF;
    text-shadow:
      0 8px 34px rgba(0, 0, 0, 0.72),
      0 0 28px {accent_hex}88,
      0 0 62px {accent_hex}44;
    filter: url(#kt29HBlur);
    max-width: 960px;
    word-wrap: break-word;
  }}
  .hero-word .kw-accent {{
    background: linear-gradient(180deg, #FFFFFF 8%, {accent_hex} 62%, #F59E0B 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
  }}
  .sub-rail {{
    font-family: 'Be Vietnam Pro', 'Inter', sans-serif;
    font-size: 36px;
    font-weight: 700;
    color: rgba(248, 250, 252, 0.94);
    text-shadow: 0 4px 18px rgba(0, 0, 0, 0.78);
    max-width: 900px;
    line-height: 1.32;
  }}
"""
    # Split last 2 words of hero as luminous accent emphasis
    h_toks = hero_text.split()
    if len(h_toks) >= 3:
        split_idx = max(1, len(h_toks) - 2)
        hero_html = f'{_esc(" ".join(h_toks[:split_idx]))} <span class="kw-accent">{_esc(" ".join(h_toks[split_idx:]))}</span>'
    else:
        hero_html = f'<span class="kw-accent">{_esc(hero_text)}</span>'

    sub_markup = f'<div id="subRail" class="sub-rail vn-safe">{_esc(sub_text)}</div>' if sub_text else ""

    body_html = f"""
  <div id="trackLayer">
    <svg id="crownSvg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" style="position:absolute;inset:0;">
      <defs>
        <filter id="kt29HBlur" x="-30%" y="-30%" width="160%" height="160%">
          <feGaussianBlur id="kt29BlurNode" in="SourceGraphic" stdDeviation="0 0" />
        </filter>
        <filter id="haloGlow" x="-40%" y="-40%" width="180%" height="180%">
          <feGaussianBlur in="SourceGraphic" stdDeviation="10" result="b1" />
          <feMerge>
            <feMergeNode in="b1" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
        <linearGradient id="haloRingGrad" x1="0%" y1="0%" x2="100%" y2="0%">
          <stop offset="0%" stop-color="{secondary_hex}" stop-opacity="0.88" />
          <stop offset="50%" stop-color="{accent_hex}" stop-opacity="1.0" />
          <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0.92" />
        </linearGradient>
        <clipPath id="haloBackClip"><rect x="-600" y="-260" width="1200" height="260" /></clipPath>
        <clipPath id="haloFrontClip"><rect x="-600" y="0" width="1200" height="260" /></clipPath>
        <!-- Curved Crown Arc Path centered around origin (0, 0) -->
        <path id="crownArcPath" d="M -360,118 A 390,260 0 0,1 360,118" fill="none" />
      </defs>

      <!-- Crown-tracked SVG assembly -->
      <g id="crownGroup" transform="translate({head_cx_default:.1f}, {crown_y_default:.1f})">
        <!-- Optional Glowing 3D Elliptical Halo Ring -->
        <g id="haloGroup" filter="url(#haloGlow)" transform="rotate(-7)">
          <g id="haloBack" clip-path="url(#haloBackClip)">
            <ellipse cx="0" cy="48" rx="330" ry="74" fill="none" stroke="url(#haloRingGrad)" stroke-width="6.5" opacity="0.72" />
            <ellipse cx="0" cy="48" rx="330" ry="74" fill="none" stroke="#FFFFFF" stroke-width="1.8" opacity="0.65" />
          </g>
          <g id="haloFront" clip-path="url(#haloFrontClip)">
            <ellipse cx="0" cy="48" rx="330" ry="74" fill="none" stroke="url(#haloRingGrad)" stroke-width="7.5" opacity="0.96" />
            <ellipse cx="0" cy="48" rx="330" ry="74" fill="none" stroke="#FFFFFF" stroke-width="2.2" opacity="0.88" />
          </g>
          <circle id="haloOrb" cx="330" cy="48" r="10" fill="#FFFFFF" />
        </g>

        <!-- Curved Crown Arc Setup Text -->
        <text id="arcText" font-family="'Be Vietnam Pro', 'Montserrat', sans-serif" font-size="42"
          font-weight="800" letter-spacing="4.2" fill="#FFFFFF" text-anchor="middle"
          style="filter: drop-shadow(0 6px 18px rgba(0,0,0,0.78));">
          <textPath id="arcTextPath" href="#crownArcPath" startOffset="50%">{_esc(setup_text)}</textPath>
        </text>
      </g>
    </svg>

    <!-- Chest Keyword + Optional Subline -->
    <div id="chestWrap" class="chest-wrap"{'' if show_chest_hero else ' style="display:none !important;visibility:hidden !important;"'}>
      <div id="heroWord" class="hero-word vn-safe">{hero_html}</div>
      {sub_markup}
    </div>
  </div>
"""

    script_body = f"""
  const HALO_PLANE = {json.dumps(halo_plane)};
  const DEF_CX = {head_cx_default:.2f};
  const DEF_CROWN_Y = {crown_y_default:.2f};
  const crownGroup = document.getElementById('crownGroup');
  const haloGroup = document.getElementById('haloGroup');
  const haloBack = document.getElementById('haloBack');
  const haloFront = document.getElementById('haloFront');
  const haloOrb = document.getElementById('haloOrb');
  const arcText = document.getElementById('arcText');
  const arcTextPath = document.getElementById('arcTextPath');
  const heroWord = document.getElementById('heroWord');
  const blurNode = document.getElementById('kt29BlurNode');
  const subRail = document.getElementById('subRail');
  const trackLayer = document.getElementById('trackLayer');

  haloBack.style.display = (HALO_PLANE === 'back' || HALO_PLANE === 'both') ? '' : 'none';
  haloFront.style.display = (HALO_PLANE === 'front' || HALO_PLANE === 'both') ? '' : 'none';
  haloGroup.style.display = HALO_PLANE === 'none' ? 'none' : '';

  window.__setFrame = function(frameIdx, totalFrames, fps) {{
    const t = resolveTime(frameIdx, totalFrames, fps, HERO_TIME);
    const tr = sampleTrack(TRACK_SAMPLES, t, DEF_CX, DEF_CROWN_Y, TRACK_GAIN_X, TRACK_GAIN_Y, TRACK_CLAMP);

    // Subtle subject-tracked parallax on whole chest+crown stage
    trackLayer.style.transform = `translate3d(${{(tr.tx * 0.45).toFixed(2)}}px, ${{(tr.ty * 0.35).toFixed(2)}}px, 0)`;

    // Head-spring tracking for crown arc & halo
    const bob = Math.sin(t * 2.3) * 5.0;
    const cx = tr.head_cx + tr.tx * 0.35;
    const cy = tr.crown_y + tr.ty * 0.35 + bob;
    const pArc = easeOutCubic(clamp(t / 0.42, 0, 1));
    crownGroup.setAttribute('transform', `translate(${{cx.toFixed(2)}}, ${{cy.toFixed(2)}}) scale(${{lerp(0.92, 1.0, pArc).toFixed(4)}})`);
    arcText.setAttribute('opacity', pArc.toFixed(3));
    arcTextPath.setAttribute('startOffset', `${{lerp(42, 50, pArc).toFixed(2)}}%`);

    // Rotating luminous orb along elliptical halo
    const theta = t * 2.4;
    const ox = 330 * Math.cos(theta);
    const oy = 48 + 74 * Math.sin(theta);
    haloOrb.setAttribute('cx', ox.toFixed(2));
    haloOrb.setAttribute('cy', oy.toFixed(2));
    const showOrb = (HALO_PLANE === 'both') || (HALO_PLANE === 'back' && Math.sin(theta) < 0) || (HALO_PLANE === 'front' && Math.sin(theta) >= 0);
    haloOrb.setAttribute('opacity', showOrb ? (0.75 + 0.25 * Math.sin(t * 8)).toFixed(3) : '0');
    haloGroup.setAttribute('opacity', easeOutCubic(clamp(t / 0.38, 0, 1)).toFixed(3));

    // Chest keyword 3-frame directional horizontal motion-blur pop (0.12s .. 0.30s)
    const pHero = clamp((t - 0.10) / 0.22, 0, 1);
    const eHero = easeOutBack(pHero, 1.35);
    const dxHero = lerp(-56, 0, easeOutExpo(pHero));
    const blurX = pHero < 0.01 ? 0 : (pHero < 0.52 ? lerp(28, 0, pHero / 0.52) : 0);
    blurNode.setAttribute('stdDeviation', `${{blurX.toFixed(2)}} 0`);
    heroWord.style.transform = `translate3d(${{dxHero.toFixed(2)}}px, 0, 0) scale(${{lerp(0.86, 1.0, clamp(eHero, 0, 1.08)).toFixed(4)}})`;
    heroWord.style.opacity = clamp(pHero * 2.2, 0, 1).toFixed(3);

    if (subRail) {{
      const pSub = easeOutCubic(clamp((t - 0.30) / 0.32, 0, 1));
      subRail.style.transform = `translate3d(0, ${{lerp(18, 0, pSub).toFixed(2)}}px, 0)`;
      subRail.style.opacity = pSub.toFixed(3);
    }}
  }};
"""
    return _wrap_v95_doc(
        title="KT29 Curved Crown Arc & Split Halo",
        width=width,
        height=height,
        extra_css=extra_css,
        body_html=body_html,
        script_body=script_body,
        hero_time_sec=hero_time,
        track_samples=_sanitize_track_samples(props.get("track_samples")),
        track_gain_x=float(props.get("track_gain_x", 0.78)),
        track_gain_y=float(props.get("track_gain_y", 0.62)),
        track_clamp_px=float(props.get("track_clamp_px", 120.0)),
    )


# ==============================================================================
# KT30: Chromatic Flash Word Stagger (100% Verbatim Word-by-Word Full-Sentence)
# ==============================================================================

def _paginate_verbatim_words(words: list[dict[str, Any]], max_words: int = 7, max_chars: int = 38) -> list[list[dict[str, Any]]]:
    """Group 100% of spoken words into rolling 2-line windows (<=7 words) with ZERO dropped words."""
    windows: list[list[dict[str, Any]]] = []
    cur: list[dict[str, Any]] = []
    cur_chars = 0
    for w in words:
        wlen = len(w["word"]) + (1 if cur else 0)
        if cur and (len(cur) >= max_words or cur_chars + wlen > max_chars):
            windows.append(cur)
            cur = [w]
            cur_chars = len(w["word"])
        else:
            cur.append(w)
            cur_chars += wlen
    if cur:
        windows.append(cur)
    return windows or [[{"word": "Chuẩn", "start": 0.0, "end": 0.5}]]


def _build_kt30_chromatic_flash_word_stagger(
    props: dict[str, Any],
    width: int,
    height: int,
    duration_sec: float,
    fps: int,
) -> str:
    mode = _nfc(props.get("mode") or "flash_ignition").strip().lower()
    if mode not in ("flash_ignition", "crimson_tile_cascade", "editorial_blur_pop"):
        mode = "flash_ignition"
    default_acc = {"flash_ignition": "#FACC15", "crimson_tile_cascade": "#FF4D5E", "editorial_blur_pop": "#38BDF8"}[mode]
    accent_hex = _resolve_accent_hex(props, default_acc)

    default_sent = "Chỉ cần giữ nguyên ánh sáng thật là sản phẩm nổi bật ngay tức thì"
    words = _normalize_timed_words(props, default_sent, duration_sec)
    max_words_win = max(4, min(7, int(props.get("max_words_per_window", 7))))
    windows = _paginate_verbatim_words(words, max_words=max_words_win, max_chars=38)

    raw_kws = props.get("hero_keywords") or props.get("keywords") or []
    hero_kws = [_nfc(k).strip().lower() for k in raw_kws if _nfc(k).strip()]
    anchor_y = int(round(height * float(props.get("anchor_y_pct", 0.74))))
    hero_time = float(props.get("hero_time_sec", words[min(len(words) - 1, 2)]["start"] + 0.06))
    font_px = int(props.get("font_size_px") or (64 if mode != "crimson_tile_cascade" else 56))

    extra_css = f"""
  #trackLayer {{
    position: absolute;
    inset: 0;
  }}
  .word-stage {{
    position: absolute;
    left: 56px;
    right: 56px;
    top: {anchor_y}px;
    transform: translateY(-50%);
    display: flex;
    flex-wrap: wrap;
    justify-content: center;
    align-items: center;
    column-gap: 18px;
    row-gap: 10px;
    text-align: center;
  }}
  .w-tok {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-family: 'Be Vietnam Pro', 'Montserrat', sans-serif;
    font-size: {font_px}px;
    font-weight: 900;
    line-height: 1.18;
    color: #FFFFFF;
    text-shadow: 0 6px 26px rgba(0, 0, 0, 0.84), 0 2px 6px rgba(0, 0, 0, 0.9);
    will-change: transform, opacity, filter;
    border-radius: 16px;
  }}
  .w-tok.tile-mode {{
    padding: 0.24em 0.42em 0.18em 0.42em;
    background: linear-gradient(145deg, rgba(15, 23, 42, 0.84), rgba(9, 13, 22, 0.92));
    border: 1.8px solid rgba(255, 255, 255, 0.16);
    box-shadow: 0 12px 26px rgba(0, 0, 0, 0.45);
  }}
  .w-tok.tile-mode.is-active {{
    background: linear-gradient(145deg, #E11D48, #9F1239);
    border-color: rgba(254, 205, 211, 0.82);
    box-shadow: 0 12px 32px rgba(225, 29, 72, 0.56);
  }}
  .w-tok.tile-mode.is-kw {{
    border-color: {accent_hex}aa;
  }}
"""
    body_html = """
  <div id="trackLayer">
    <div id="wordStage" class="word-stage"></div>
  </div>
"""
    script_body = f"""
  const MODE = {json.dumps(mode)};
  const ACCENT = {json.dumps(accent_hex)};
  const WINDOWS = {json.dumps(windows, ensure_ascii=False)};
  const HERO_KWS = {json.dumps(hero_kws, ensure_ascii=False)};
  const wordStage = document.getElementById('wordStage');
  const trackLayer = document.getElementById('trackLayer');

  function isHeroKeyword(wordStr) {{
    const low = wordStr.toLowerCase().replace(/[.,!?;:"'()]/g, '');
    if (!low) return false;
    return HERO_KWS.some(kw => kw === low || kw.split(/\\s+/).includes(low));
  }}

  // Pre-build DOM pools for each window so zero DOM churn during frames
  const winEls = WINDOWS.map((win, wi) => {{
    const container = document.createElement('div');
    container.style.display = 'none';
    container.style.flexWrap = 'wrap';
    container.style.justifyContent = 'center';
    container.style.alignItems = 'center';
    container.style.columnGap = MODE === 'crimson_tile_cascade' ? '14px' : '18px';
    container.style.rowGap = MODE === 'crimson_tile_cascade' ? '14px' : '8px';
    container.style.width = '100%';
    const spans = win.map((item, idx) => {{
      const sp = document.createElement('span');
      sp.className = 'w-tok vn-safe' + (MODE === 'crimson_tile_cascade' ? ' tile-mode' : '');
      sp.textContent = item.word;
      container.appendChild(sp);
      return {{ el: sp, item, kw: isHeroKeyword(item.word), idx }};
    }});
    wordStage.appendChild(container);
    const winStart = wi === 0 ? 0.0 : win[0].start;
    const winEnd = wi < WINDOWS.length - 1 ? WINDOWS[wi + 1][0].start : (win[win.length - 1].end + 10.0);
    return {{ container, spans, winStart, winEnd }};
  }});

  window.__setFrame = function(frameIdx, totalFrames, fps) {{
    const t = resolveTime(frameIdx, totalFrames, fps, HERO_TIME);
    const tr = sampleTrack(TRACK_SAMPLES, t, 540, 420, TRACK_GAIN_X, TRACK_GAIN_Y, TRACK_CLAMP);
    trackLayer.style.transform = `translate3d(${{(tr.tx * 0.55).toFixed(2)}}px, ${{(tr.ty * 0.45).toFixed(2)}}px, 0)`;

    let activeWi = 0;
    for (let wi = 0; wi < winEls.length; wi++) {{
      if (t >= winEls[wi].winStart) activeWi = wi;
    }}

    for (let wi = 0; wi < winEls.length; wi++) {{
      const wObj = winEls[wi];
      if (wi !== activeWi) {{
        wObj.container.style.display = 'none';
        continue;
      }}
      wObj.container.style.display = 'flex';

      for (const s of wObj.spans) {{
        const dt = t - s.item.start;
        const isSpoken = dt >= 0;
        const isActive = t >= s.item.start && t <= (s.item.end + 0.06);
        const flashP = isSpoken ? clamp(dt / 0.14, 0, 1) : 0;
        const popScale = isActive
          ? lerp(1.16, 1.05, easeOutCubic(clamp(dt / 0.14, 0, 1)))
          : (isSpoken ? lerp(1.06, 1.0, easeOutCubic(clamp((t - s.item.end) / 0.16, 0, 1))) : 0.90);

        if (MODE === 'crimson_tile_cascade') {{
          const enter = isSpoken ? easeOutBack(clamp(dt / 0.16, 0, 1), 1.4) : 0;
          const rot = isActive ? ((s.idx % 2 === 0 ? -2.2 : 2.2)) : 0;
          s.el.classList.toggle('is-active', isActive);
          s.el.classList.toggle('is-kw', s.kw);
          s.el.style.opacity = isSpoken ? clamp(enter * 1.4, 0, 1).toFixed(3) : '0.0';
          s.el.style.transform = `translate3d(0, ${{lerp(20, 0, clamp(enter, 0, 1)).toFixed(2)}}px, 0) scale(${{popScale.toFixed(4)}}) rotate(${{rot.toFixed(2)}}deg)`;
          s.el.style.color = isActive ? '#FFFFFF' : (s.kw ? ACCENT : '#F8FAFC');
          s.el.style.filter = 'none';
        }} else if (MODE === 'editorial_blur_pop') {{
          const blurPx = isSpoken ? lerp(11.0, 0.0, easeOutExpo(flashP)) : 12.0;
          const op = isSpoken ? clamp(flashP * 1.6, 0, 1) : 0.0;
          s.el.style.opacity = op.toFixed(3);
          s.el.style.transform = `translate3d(0, ${{lerp(14, 0, easeOutCubic(flashP)).toFixed(2)}}px, 0) scale(${{popScale.toFixed(4)}})`;
          s.el.style.color = isActive ? ACCENT : (s.kw ? ACCENT : '#FFFFFF');
          s.el.style.filter = blurPx > 0.15 ? `blur(${{blurPx.toFixed(2)}}px)` : 'none';
          s.el.style.textShadow = isActive
            ? `0 0 28px ${{ACCENT}}aa, -3px 0 10px rgba(56,189,248,0.55), 3px 0 10px rgba(250,204,21,0.55), 0 6px 24px rgba(0,0,0,0.85)`
            : (s.kw ? `0 0 22px ${{ACCENT}}66, 0 6px 24px rgba(0,0,0,0.85)` : '0 6px 24px rgba(0,0,0,0.85)');
        }} else {{
          // Default: flash_ignition
          const op = isSpoken ? clamp(flashP * 2.2, 0, 1) : 0.24;
          s.el.style.opacity = op.toFixed(3);
          s.el.style.transform = `translate3d(0, ${{isActive ? -4 : 0}}px, 0) scale(${{popScale.toFixed(4)}})`;
          s.el.style.color = isActive ? ACCENT : (s.kw && isSpoken ? ACCENT : '#FFFFFF');
          s.el.style.textShadow = isActive
            ? `0 0 26px ${{ACCENT}}cc, 0 0 54px ${{ACCENT}}55, 0 6px 22px rgba(0,0,0,0.88)`
            : (s.kw && isSpoken ? `0 0 18px ${{ACCENT}}66, 0 6px 22px rgba(0,0,0,0.86)` : '0 6px 22px rgba(0,0,0,0.86)');
        }}
      }}
    }}
  }};
"""
    return _wrap_v95_doc(
        title=f"KT30 Chromatic Flash Word Stagger ({mode})",
        width=width,
        height=height,
        extra_css=extra_css,
        body_html=body_html,
        script_body=script_body,
        hero_time_sec=hero_time,
        track_samples=_sanitize_track_samples(props.get("track_samples")),
        track_gain_x=float(props.get("track_gain_x", 0.78)),
        track_gain_y=float(props.get("track_gain_y", 0.62)),
        track_clamp_px=float(props.get("track_clamp_px", 120.0)),
    )


# ==============================================================================
# KT31: Grapheme Caret Typewriter HUD / Kerning Collapse / Crown Cylinder Ring
# ==============================================================================

def _build_kt31_grapheme_caret_and_kerning_collapse(
    props: dict[str, Any],
    width: int,
    height: int,
    duration_sec: float,
    fps: int,
) -> str:
    mode = _nfc(props.get("mode") or "caret_typewriter_hud").strip().lower()
    if mode not in ("caret_typewriter_hud", "kerning_collapse", "crown_cylinder_ring"):
        mode = "caret_typewriter_hud"
    main_text = _nfc(
        props.get("main_text")
        or props.get("hero_text")
        or props.get("sentence_text")
        or ("Chạm đúng cảm xúc từng khung hình" if mode == "caret_typewriter_hud" else "ĐỘ SÂU ĐIỆN ẢNH")
    ).strip()
    sub_text = _nfc(props.get("sub_text") or props.get("tag_text") or "REC • 60FPS • STUDIO").strip()
    accent_hex = _resolve_accent_hex(props, "#38BDF8" if mode == "caret_typewriter_hud" else "#FACC15")
    crown_y_default = float(props.get("crown_y", round(height * 0.25)))
    head_cx_default = float(props.get("head_cx", round(width * 0.50)))
    hero_time = float(props.get("hero_time_sec", min(1.35, max(0.65, duration_sec * 0.52))))

    extra_css = f"""
  #trackLayer {{
    position: absolute;
    inset: 0;
  }}
  .hud-card {{
    position: absolute;
    left: 68px;
    right: 68px;
    top: 72%;
    transform: translateY(-50%);
    padding: 40px 44px 36px 44px;
    background: linear-gradient(155deg, rgba(12, 18, 30, 0.72), rgba(7, 11, 20, 0.84));
    border-radius: 24px;
    box-shadow: 0 24px 56px rgba(0, 0, 0, 0.52);
  }}
  .hud-bracket {{
    position: absolute;
    width: 30px;
    height: 30px;
    border-color: {accent_hex};
    border-style: solid;
    border-width: 0;
  }}
  .hb-tl {{ top: 14px; left: 14px; border-top-width: 3.5px; border-left-width: 3.5px; border-top-left-radius: 6px; }}
  .hb-tr {{ top: 14px; right: 14px; border-top-width: 3.5px; border-right-width: 3.5px; border-top-right-radius: 6px; }}
  .hb-bl {{ bottom: 14px; left: 14px; border-bottom-width: 3.5px; border-left-width: 3.5px; border-bottom-left-radius: 6px; }}
  .hb-br {{ bottom: 14px; right: 14px; border-bottom-width: 3.5px; border-right-width: 3.5px; border-bottom-right-radius: 6px; }}
  .hud-top-bar {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 18px;
    font-family: 'JetBrains Mono', 'Liga SFMono Nerd Font', monospace;
    font-size: 20px;
    font-weight: 700;
    letter-spacing: 1.6px;
    color: rgba(226, 232, 240, 0.86);
  }}
  .rec-dot {{
    display: inline-block;
    width: 12px;
    height: 12px;
    border-radius: 50%;
    background: #FF3B5C;
    margin-right: 10px;
    box-shadow: 0 0 14px #FF3B5C;
  }}
  .type-line {{
    font-family: 'Be Vietnam Pro', 'Montserrat', sans-serif;
    font-size: 56px;
    font-weight: 800;
    line-height: 1.24;
    color: #FFFFFF;
    text-shadow: 0 4px 20px rgba(0, 0, 0, 0.72);
    min-height: 1.5em;
  }}
  .caret-bar {{
    display: inline-block;
    width: 5px;
    height: 1.05em;
    vertical-align: -0.14em;
    margin-left: 6px;
    border-radius: 3px;
    background: {accent_hex};
    box-shadow: 0 0 18px {accent_hex};
  }}
  .kern-stage {{
    position: absolute;
    left: 40px;
    right: 40px;
    top: 72%;
    transform: translateY(-50%);
    text-align: center;
  }}
  .kern-ghost, .kern-main {{
    font-family: 'Be Vietnam Pro', 'Montserrat', sans-serif;
    font-size: 82px;
    font-weight: 900;
    line-height: 1.16;
    white-space: nowrap;
  }}
  .kern-ghost {{
    position: absolute;
    left: 0;
    right: 0;
    top: 0;
    color: {accent_hex};
    pointer-events: none;
  }}
  .kern-main {{
    position: relative;
    color: #FFFFFF;
    text-shadow: 0 8px 34px rgba(0, 0, 0, 0.82), 0 0 28px {accent_hex}66;
  }}
  .kern-rule {{
    height: 3px;
    margin: 14px auto 0 auto;
    border-radius: 2px;
    background: linear-gradient(90deg, transparent, {accent_hex}, transparent);
  }}
  .cyl-stage {{
    position: absolute;
    left: 0;
    top: 0;
    width: {width}px;
    height: {height}px;
  }}
  .cyl-glyph {{
    position: absolute;
    font-family: 'Be Vietnam Pro', 'Montserrat', sans-serif;
    font-size: 46px;
    font-weight: 900;
    color: #FFFFFF;
    transform-origin: center center;
    white-space: pre;
    text-shadow: 0 0 22px {accent_hex}88, 0 4px 14px rgba(0,0,0,0.8);
  }}
"""
    if mode == "caret_typewriter_hud":
        body_html = f"""
  <div id="trackLayer">
    <div id="hudCard" class="hud-card">
      <div class="hud-bracket hb-tl"></div>
      <div class="hud-bracket hb-tr"></div>
      <div class="hud-bracket hb-bl"></div>
      <div class="hud-bracket hb-br"></div>
      <div class="hud-top-bar">
        <div><span id="recDot" class="rec-dot"></span>{_esc(sub_text)}</div>
        <div id="tcClock">00:00:00:00</div>
      </div>
      <div class="type-line vn-safe"><span id="typedOut"></span><span id="caretBar" class="caret-bar"></span></div>
    </div>
  </div>
"""
    elif mode == "kerning_collapse":
        body_html = f"""
  <div id="trackLayer">
    <div id="kernStage" class="kern-stage">
      <div id="kernGhost" class="kern-ghost vn-safe">{_esc(main_text)}</div>
      <div id="kernMain" class="kern-main vn-safe">{_esc(main_text)}</div>
      <div id="kernRule" class="kern-rule"></div>
    </div>
  </div>
"""
    else:
        body_html = f"""
  <div id="trackLayer">
    <div id="cylStage" class="cyl-stage"></div>
    <div class="kern-stage" style="top: 76%;">
      <div id="cylSub" class="kern-main vn-safe" style="font-size: 62px; white-space: normal;">{_esc(main_text)}</div>
    </div>
  </div>
"""

    script_body = f"""
  const MODE = {json.dumps(mode)};
  const MAIN_TXT = {json.dumps(main_text, ensure_ascii=False)};
  const DUR = {max(0.8, duration_sec):.3f};
  const DEF_CX = {head_cx_default:.2f};
  const DEF_CROWN_Y = {crown_y_default:.2f};
  const trackLayer = document.getElementById('trackLayer');

  let cylNodes = [];
  if (MODE === 'crown_cylinder_ring') {{
    const cylStage = document.getElementById('cylStage');
    const ringStr = (MAIN_TXT.toUpperCase() + '  •  ');
    const glyphs = splitGraphemesVi(ringStr);
    cylNodes = glyphs.map((ch, idx) => {{
      const el = document.createElement('span');
      el.className = 'cyl-glyph vn-safe';
      el.textContent = ch;
      cylStage.appendChild(el);
      return {{ el, idx, total: glyphs.length }};
    }});
  }}
  const typedGraphemes = splitGraphemesVi(MAIN_TXT);

  window.__setFrame = function(frameIdx, totalFrames, fps) {{
    const t = resolveTime(frameIdx, totalFrames, fps, HERO_TIME);
    const tr = sampleTrack(TRACK_SAMPLES, t, DEF_CX, DEF_CROWN_Y, TRACK_GAIN_X, TRACK_GAIN_Y, TRACK_CLAMP);
    trackLayer.style.transform = `translate3d(${{(tr.tx * 0.55).toFixed(2)}}px, ${{(tr.ty * 0.45).toFixed(2)}}px, 0)`;

    if (MODE === 'caret_typewriter_hud') {{
      const hudCard = document.getElementById('hudCard');
      const typedOut = document.getElementById('typedOut');
      const caretBar = document.getElementById('caretBar');
      const recDot = document.getElementById('recDot');
      const tcClock = document.getElementById('tcClock');

      const pIn = easeOutBack(clamp(t / 0.32, 0, 1), 1.25);
      hudCard.style.opacity = clamp(pIn * 1.4, 0, 1).toFixed(3);
      hudCard.style.transform = `translateY(-50%) scale(${{lerp(0.90, 1.0, clamp(pIn, 0, 1.05)).toFixed(4)}})`;

      const typeDur = Math.max(0.65, Math.min(1.65, DUR * 0.62));
      const pType = clamp((t - 0.14) / typeDur, 0, 1);
      const count = Math.round(pType * typedGraphemes.length);
      typedOut.textContent = typedGraphemes.slice(0, count).join('');

      caretBar.style.opacity = (Math.sin(t * 11.5) > -0.2 ? 1.0 : 0.12).toFixed(2);
      recDot.style.opacity = (0.45 + 0.55 * (0.5 + 0.5 * Math.sin(t * 7.2))).toFixed(2);

      const sec = Math.floor(t);
      const fr = Math.floor((t - sec) * (fps || 60));
      tcClock.textContent = `00:00:${{String(sec).padStart(2, '0')}}:${{String(fr).padStart(2, '0')}}`;
    }} else if (MODE === 'kerning_collapse') {{
      const kernMain = document.getElementById('kernMain');
      const kernGhost = document.getElementById('kernGhost');
      const kernRule = document.getElementById('kernRule');
      const p = easeOutExpo(clamp(t / 0.62, 0, 1));
      const ls = lerp(0.48, -0.02, p);
      kernMain.style.letterSpacing = `${{ls.toFixed(4)}}em`;
      kernMain.style.opacity = clamp(p * 1.6, 0, 1).toFixed(3);
      kernMain.style.filter = `blur(${{lerp(9.0, 0.0, p).toFixed(2)}}px)`;

      const gOp = (1 - p) * 0.42;
      kernGhost.style.letterSpacing = `${{(ls + 0.14 * (1 - p)).toFixed(4)}}em`;
      kernGhost.style.opacity = gOp.toFixed(3);
      kernGhost.style.transform = `translate3d(0, ${{lerp(-18, 0, p).toFixed(2)}}px, 0)`;

      kernRule.style.width = `${{lerp(0, 680, p).toFixed(1)}}px`;
      kernRule.style.opacity = clamp(p * 1.4, 0, 0.92).toFixed(3);
    }} else {{
      const rx = 340, ry = 76;
      const cx = tr.head_cx;
      const cy = tr.crown_y + 20;
      const baseAngle = t * 1.25;
      const pIn = easeOutCubic(clamp(t / 0.36, 0, 1));
      for (const n of cylNodes) {{
        const theta = baseAngle + (n.idx / n.total) * TAU;
        const x = cx + rx * Math.sin(theta);
        const y = cy + ry * Math.cos(theta);
        const depth = Math.cos(theta); // +1 front, -1 back
        const sc = lerp(0.62, 1.12, (depth + 1) * 0.5);
        const op = lerp(0.20, 1.0, (depth + 1) * 0.5) * pIn;
        n.el.style.left = `${{x.toFixed(1)}}px`;
        n.el.style.top = `${{y.toFixed(1)}}px`;
        n.el.style.opacity = op.toFixed(3);
        n.el.style.zIndex = depth >= 0 ? '4' : '1';
        n.el.style.transform = `translate(-50%, -50%) scale(${{sc.toFixed(3)}})`;
        n.el.style.filter = depth < -0.1 ? `blur(${{((-depth) * 2.2).toFixed(2)}}px)` : 'none';
      }}
      const cylSub = document.getElementById('cylSub');
      const pSub = easeOutCubic(clamp((t - 0.18) / 0.38, 0, 1));
      cylSub.style.opacity = pSub.toFixed(3);
      cylSub.style.transform = `translate3d(0, ${{lerp(20, 0, pSub).toFixed(2)}}px, 0)`;
    }}
  }};
"""
    return _wrap_v95_doc(
        title=f"KT31 Grapheme & Kerning Engine ({mode})",
        width=width,
        height=height,
        extra_css=extra_css,
        body_html=body_html,
        script_body=script_body,
        hero_time_sec=hero_time,
        track_samples=_sanitize_track_samples(props.get("track_samples")),
        track_gain_x=float(props.get("track_gain_x", 0.78)),
        track_gain_y=float(props.get("track_gain_y", 0.62)),
        track_clamp_px=float(props.get("track_clamp_px", 120.0)),
    )


# ==============================================================================
# KT32: Liquid Glass Pill (5-Layer 45deg Acrylic) / 4x3 Bento Matrix / Aperture
# ==============================================================================

def _build_kt32_liquid_glass_pill_and_bento_matrix(
    props: dict[str, Any],
    width: int,
    height: int,
    duration_sec: float,
    fps: int,
) -> str:
    mode = _nfc(props.get("mode") or "liquid_glass_pill").strip().lower()
    if mode not in ("liquid_glass_pill", "bento_word_matrix", "bottom_aperture_sentence"):
        mode = "liquid_glass_pill"
    accent_hex = _resolve_accent_hex(props, "#34D399")
    index_badge = _nfc(props.get("index_badge") or "01").strip()
    headline = _nfc(props.get("headline_text") or props.get("main_text") or "KHÓA ÁNH SÁNG STUDIO").strip()
    sentence = _nfc(
        props.get("sentence_text")
        or props.get("sub_text")
        or "Giữ nguyên kết cấu sản phẩm và màu da tự nhiên"
    ).strip()
    line1 = _nfc(props.get("line1_text") or headline).strip()
    line2 = _nfc(props.get("line2_text") or sentence).strip()

    default_bento = "Ánh sáng thật tách khối rõ màu da mượt nét căng chuẩn điện ảnh"
    bento_words = _normalize_timed_words(props, default_bento, duration_sec)[:12]
    while len(bento_words) < 12:
        last_end = bento_words[-1]["end"] if bento_words else 0.2
        bento_words.append({"word": "•", "start": round(last_end + 0.12, 3), "end": round(last_end + 0.28, 3)})

    hero_time = float(props.get("hero_time_sec", min(1.30, max(0.60, duration_sec * 0.48))))

    extra_css = f"""
  #trackLayer {{
    position: absolute;
    inset: 0;
  }}
  .lg-wrap {{
    position: absolute;
    left: 56px;
    right: 56px;
    top: 74%;
    transform: translateY(-50%);
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 20px;
  }}
  .lg-pill {{
    position: relative;
    display: inline-flex;
    align-items: center;
    gap: 22px;
    padding: 20px 40px 20px 22px;
    border-radius: 999px;
    background: linear-gradient(135deg, rgba(255, 255, 255, 0.22) 0%, rgba(18, 26, 38, 0.74) 42%, rgba(9, 14, 22, 0.88) 100%);
    border: 2px solid rgba(255, 255, 255, 0.34);
    box-shadow:
      0 26px 56px rgba(0, 0, 0, 0.56),
      0 0 38px {accent_hex}33,
      inset 0 2px 3px rgba(255, 255, 255, 0.55),
      inset 0 -3px 8px rgba(0, 0, 0, 0.45);
    overflow: hidden;
    max-width: 960px;
  }}
  .lg-spec-top {{
    position: absolute;
    top: 2px;
    left: 26px;
    right: 26px;
    height: 36%;
    border-radius: 999px;
    background: linear-gradient(180deg, rgba(255,255,255,0.28), rgba(255,255,255,0.0));
    pointer-events: none;
  }}
  .lg-sheen {{
    position: absolute;
    top: -40px;
    left: -180px;
    width: 150px;
    height: 220px;
    background: linear-gradient(90deg, transparent, rgba(255,255,255,0.52), transparent);
    transform: rotate(45deg);
    pointer-events: none;
  }}
  .lg-badge {{
    width: 66px;
    height: 66px;
    flex: 0 0 66px;
    border-radius: 50%;
    background: linear-gradient(135deg, #FFFFFF 0%, {accent_hex} 58%, #047857 100%);
    color: #06131A;
    font-size: 28px;
    font-weight: 900;
    display: flex;
    align-items: center;
    justify-content: center;
    box-shadow: 0 6px 20px {accent_hex}77, inset 0 2px 3px rgba(255,255,255,0.85);
    position: relative;
    z-index: 2;
  }}
  .lg-title {{
    font-family: 'Be Vietnam Pro', 'Montserrat', sans-serif;
    font-size: 46px;
    font-weight: 900;
    color: #FFFFFF;
    letter-spacing: 0.4px;
    text-shadow: 0 4px 16px rgba(0, 0, 0, 0.62);
    position: relative;
    z-index: 2;
    line-height: 1.16;
  }}
  .lg-sub {{
    font-family: 'Be Vietnam Pro', 'Inter', sans-serif;
    font-size: 38px;
    font-weight: 700;
    color: #F8FAFC;
    text-align: center;
    text-shadow: 0 6px 24px rgba(0, 0, 0, 0.88);
    max-width: 920px;
    line-height: 1.3;
  }}
  .bento-grid {{
    position: absolute;
    left: 64px;
    right: 64px;
    top: 72%;
    transform: translateY(-50%);
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 14px;
  }}
  .bento-tile {{
    height: 112px;
    border-radius: 20px;
    background: rgba(12, 18, 28, 0.82);
    border: 1.6px solid rgba(255, 255, 255, 0.14);
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 30px;
    font-weight: 800;
    color: rgba(148, 163, 184, 0.65);
    text-align: center;
    padding: 0 10px;
    box-shadow: 0 12px 26px rgba(0, 0, 0, 0.42);
  }}
  .ap-wrap {{
    position: absolute;
    left: 60px;
    right: 60px;
    top: 74%;
    transform: translateY(-50%);
    text-align: center;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 8px;
  }}
  .ap-line1 {{
    font-size: 46px;
    font-weight: 800;
    color: rgba(241, 245, 249, 0.92);
    text-shadow: 0 6px 22px rgba(0, 0, 0, 0.84);
  }}
  .ap-bar {{
    width: 140px;
    height: 4px;
    border-radius: 2px;
    background: {accent_hex};
    box-shadow: 0 0 16px {accent_hex};
  }}
  .ap-line2 {{
    font-size: 62px;
    font-weight: 900;
    color: #FFFFFF;
    text-shadow: 0 8px 30px rgba(0, 0, 0, 0.86), 0 0 28px {accent_hex}66;
    line-height: 1.22;
  }}
"""
    if mode == "liquid_glass_pill":
        body_html = f"""
  <div id="trackLayer">
    <div id="lgWrap" class="lg-wrap">
      <div id="lgPill" class="lg-pill">
        <div class="lg-spec-top"></div>
        <div id="lgSheen" class="lg-sheen"></div>
        <div class="lg-badge">{_esc(index_badge)}</div>
        <div class="lg-title vn-safe">{_esc(headline)}</div>
      </div>
      <div id="lgSub" class="lg-sub vn-safe">{_esc(sentence)}</div>
    </div>
  </div>
"""
    elif mode == "bento_word_matrix":
        tiles_html = "\n".join(
            f'<div class="bento-tile vn-safe" id="bt_{i}">{_esc(w["word"])}</div>'
            for i, w in enumerate(bento_words)
        )
        body_html = f"""
  <div id="trackLayer">
    <div id="bentoGrid" class="bento-grid">
      {tiles_html}
    </div>
  </div>
"""
    else:
        body_html = f"""
  <div id="trackLayer">
    <div class="ap-wrap">
      <div id="apLine1" class="ap-line1 vn-safe">{_esc(line1)}</div>
      <div id="apBar" class="ap-bar"></div>
      <div id="apLine2" class="ap-line2 vn-safe">{_esc(line2)}</div>
    </div>
  </div>
"""

    script_body = f"""
  const MODE = {json.dumps(mode)};
  const ACCENT = {json.dumps(accent_hex)};
  const DUR = {max(0.8, duration_sec):.3f};
  const BENTO_WORDS = {json.dumps(bento_words, ensure_ascii=False)};
  const trackLayer = document.getElementById('trackLayer');

  window.__setFrame = function(frameIdx, totalFrames, fps) {{
    const t = resolveTime(frameIdx, totalFrames, fps, HERO_TIME);
    const tr = sampleTrack(TRACK_SAMPLES, t, 540, 420, TRACK_GAIN_X, TRACK_GAIN_Y, TRACK_CLAMP);
    trackLayer.style.transform = `translate3d(${{(tr.tx * 0.55).toFixed(2)}}px, ${{(tr.ty * 0.45).toFixed(2)}}px, 0)`;

    if (MODE === 'liquid_glass_pill') {{
      const lgPill = document.getElementById('lgPill');
      const lgSheen = document.getElementById('lgSheen');
      const lgSub = document.getElementById('lgSub');

      const enterP = easeOutCubic(clamp(t / 0.42, 0, 1));
      const exitP = clamp((t - (DUR - 0.34)) / 0.34, 0, 1);
      const wipePct = lerp(-14, 114, enterP * (1 - exitP));
      const maskVal = `linear-gradient(90deg, #000 0%, #000 ${{Math.max(0, wipePct - 14).toFixed(1)}}%, transparent ${{Math.min(115, wipePct).toFixed(1)}}%)`;
      lgPill.style.webkitMaskImage = maskVal;
      lgPill.style.maskImage = maskVal;
      lgPill.style.transform = `translate3d(0, ${{lerp(18, 0, enterP).toFixed(2)}}px, 0) scale(${{lerp(0.94, 1.0, enterP).toFixed(4)}})`;

      const sheenX = lerp(-180, 1080, ((t * 0.48) % 1.0));
      lgSheen.style.left = `${{sheenX.toFixed(1)}}px`;

      const pSub = easeOutCubic(clamp((t - 0.24) / 0.36, 0, 1)) * (1 - exitP);
      lgSub.style.opacity = pSub.toFixed(3);
      lgSub.style.transform = `translate3d(0, ${{lerp(16, 0, pSub).toFixed(2)}}px, 0)`;
    }} else if (MODE === 'bento_word_matrix') {{
      for (let i = 0; i < BENTO_WORDS.length; i++) {{
        const el = document.getElementById(`bt_${{i}}`);
        if (!el) continue;
        const w = BENTO_WORDS[i];
        const lit = t >= w.start;
        const isNow = t >= w.start && t <= (w.end + 0.08);
        const pLit = lit ? easeOutBack(clamp((t - w.start) / 0.18, 0, 1), 1.35) : 0;
        if (lit) {{
          el.style.background = isNow
            ? `linear-gradient(145deg, ${{ACCENT}}, #0F172A)`
            : `linear-gradient(145deg, rgba(30, 41, 59, 0.92), rgba(15, 23, 42, 0.95))`;
          el.style.borderColor = isNow ? '#FFFFFF' : `${{ACCENT}}99`;
          el.style.color = '#FFFFFF';
          el.style.boxShadow = isNow ? `0 0 32px ${{ACCENT}}99, 0 12px 26px rgba(0,0,0,0.5)` : `0 0 16px ${{ACCENT}}33`;
          el.style.transform = `scale(${{lerp(0.94, isNow ? 1.07 : 1.0, clamp(pLit, 0, 1.08)).toFixed(4)}})`;
        }} else {{
          el.style.background = 'rgba(12, 18, 28, 0.78)';
          el.style.borderColor = 'rgba(255, 255, 255, 0.12)';
          el.style.color = 'rgba(148, 163, 184, 0.52)';
          el.style.boxShadow = '0 10px 22px rgba(0,0,0,0.36)';
          el.style.transform = 'scale(0.96)';
        }}
      }}
    }} else {{
      const l1 = document.getElementById('apLine1');
      const bar = document.getElementById('apBar');
      const l2 = document.getElementById('apLine2');
      const p1 = easeOutCubic(clamp(t / 0.34, 0, 1));
      const p2 = easeOutExpo(clamp((t - 0.24) / 0.40, 0, 1));
      l1.style.opacity = p1.toFixed(3);
      l1.style.transform = `translate3d(0, ${{lerp(18, -6 * p2, p1).toFixed(2)}}px, 0)`;
      bar.style.width = `${{lerp(0, 220, p2).toFixed(1)}}px`;
      bar.style.opacity = clamp(p2 * 1.4, 0, 1).toFixed(3);
      const insetBottom = lerp(100, 0, p2);
      l2.style.clipPath = `inset(0% 0% ${{insetBottom.toFixed(1)}}% 0%)`;
      l2.style.transform = `translate3d(0, ${{lerp(28, 0, p2).toFixed(2)}}px, 0)`;
      l2.style.opacity = clamp(p2 * 1.5, 0, 1).toFixed(3);
    }}
  }};
"""
    return _wrap_v95_doc(
        title=f"KT32 Liquid Glass & Bento Matrix ({mode})",
        width=width,
        height=height,
        extra_css=extra_css,
        body_html=body_html,
        script_body=script_body,
        hero_time_sec=hero_time,
        track_samples=_sanitize_track_samples(props.get("track_samples")),
        track_gain_x=float(props.get("track_gain_x", 0.78)),
        track_gain_y=float(props.get("track_gain_y", 0.62)),
        track_clamp_px=float(props.get("track_clamp_px", 120.0)),
    )


# ==============================================================================
# KT33: Framed PiP Chapter Halo HUD & Glowing Bar Race Card + Verbatim Word Rail
# ==============================================================================

def _build_kt33_framed_pip_chapter_and_bar_race(
    props: dict[str, Any],
    width: int,
    height: int,
    duration_sec: float,
    fps: int,
) -> str:
    mode = _nfc(props.get("mode") or "chapter_halo_hud").strip().lower()
    if mode not in ("chapter_halo_hud", "bar_race_card"):
        mode = "chapter_halo_hud"
    accent_hex = _resolve_accent_hex(props, "#F5C451" if mode == "chapter_halo_hud" else "#34D399")
    chapter_num = _nfc(props.get("chapter_num") or "1").strip()
    chapter_title = _nfc(props.get("chapter_title") or props.get("main_text") or "KHÓA KẾT CẤU").strip()
    giant_outline = _nfc(props.get("giant_outline_text") or f"BƯỚC 0{chapter_num}" if len(chapter_num) == 1 else f"BƯỚC {chapter_num}").strip()
    hud_tag = _nfc(props.get("hud_tag") or "[STUDIO • LOCK]").strip()
    callout_text = _nfc(props.get("callout_text") or "Tăng 3.2x giữ chân").strip()

    default_bars = [
        {"label": "Ánh sáng thật", "value": 96, "display": "96%", "highlight": True},
        {"label": "Khóa kết cấu", "value": 88, "display": "88%", "highlight": False},
        {"label": "Tốc độ dựng", "value": 82, "display": "82%", "highlight": False},
    ]
    raw_bars = props.get("bars")
    bars: list[dict[str, Any]] = []
    if isinstance(raw_bars, list) and raw_bars:
        for idx, b in enumerate(raw_bars[:4]):
            if isinstance(b, dict):
                val = max(5.0, min(100.0, float(b.get("value", 80))))
                bars.append(
                    {
                        "label": _nfc(b.get("label") or f"Mục {idx + 1}"),
                        "value": val,
                        "display": _nfc(b.get("display") or f"{int(round(val))}%"),
                        "highlight": bool(b.get("highlight", idx == 0)),
                    }
                )
    if not bars:
        bars = default_bars

    words = _normalize_timed_words(
        props,
        "Bước một luôn khóa chặt kết cấu ánh sáng và logo sản phẩm",
        duration_sec,
    )
    windows = _paginate_verbatim_words(words, max_words=7, max_chars=38)
    hero_time = float(props.get("hero_time_sec", min(1.35, max(0.65, duration_sec * 0.50))))

    extra_css = f"""
  #trackLayer {{
    position: absolute;
    inset: 0;
  }}
  .hud-corner-tag {{
    position: absolute;
    top: 132px;
    right: 64px;
    font-family: 'JetBrains Mono', 'Liga SFMono Nerd Font', monospace;
    font-size: 24px;
    font-weight: 800;
    color: {accent_hex};
    padding: 10px 20px;
    border-radius: 12px;
    background: rgba(10, 14, 24, 0.72);
    border: 1.8px solid {accent_hex}77;
    letter-spacing: 1.2px;
  }}
  .chapter-pill {{
    position: absolute;
    left: 50%;
    top: 29%;
    transform: translate(-50%, -50%);
    display: inline-flex;
    align-items: center;
    gap: 18px;
    padding: 16px 36px 16px 20px;
    border-radius: 999px;
    background: linear-gradient(135deg, rgba(16, 22, 34, 0.90), rgba(8, 12, 20, 0.95));
    border: 2.2px solid {accent_hex}cc;
    box-shadow: 0 18px 46px rgba(0, 0, 0, 0.58), 0 0 34px {accent_hex}44;
  }}
  .chapter-num {{
    width: 56px;
    height: 56px;
    border-radius: 50%;
    background: {accent_hex};
    color: #090D16;
    font-size: 30px;
    font-weight: 900;
    display: flex;
    align-items: center;
    justify-content: center;
  }}
  .chapter-lbl {{
    font-size: 40px;
    font-weight: 900;
    color: #FFFFFF;
    letter-spacing: 0.6px;
    white-space: nowrap;
  }}
  .bar-card {{
    position: absolute;
    left: 72px;
    right: 72px;
    top: 56%;
    transform: translateY(-50%);
    padding: 36px 40px 38px 40px;
    border-radius: 30px;
    background: linear-gradient(155deg, rgba(18, 25, 39, 0.88), rgba(9, 13, 22, 0.94));
    border: 2px solid rgba(255, 255, 255, 0.20);
    box-shadow: 0 28px 64px rgba(0, 0, 0, 0.62), 0 0 42px {accent_hex}22;
  }}
  .bar-header {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 26px;
  }}
  .bar-title {{
    font-size: 36px;
    font-weight: 900;
    color: #FFFFFF;
  }}
  .bar-callout {{
    font-size: 24px;
    font-weight: 800;
    color: {accent_hex};
    padding: 8px 18px;
    border-radius: 999px;
    background: {accent_hex}22;
    border: 1.5px solid {accent_hex}88;
  }}
  .bar-row {{
    margin-bottom: 22px;
  }}
  .bar-row:last-child {{ margin-bottom: 0; }}
  .bar-row-meta {{
    display: flex;
    justify-content: space-between;
    font-size: 27px;
    font-weight: 700;
    color: #E2E8F0;
    margin-bottom: 8px;
  }}
  .bar-track {{
    width: 100%;
    height: 30px;
    border-radius: 15px;
    background: rgba(255, 255, 255, 0.08);
    overflow: hidden;
    border: 1px solid rgba(255, 255, 255, 0.12);
  }}
  .bar-fill {{
    height: 100%;
    width: 0%;
    border-radius: 15px;
  }}
  .bottom-word-rail {{
    position: absolute;
    left: 60px;
    right: 60px;
    top: 80%;
    transform: translateY(-50%);
    display: flex;
    flex-wrap: wrap;
    justify-content: center;
    column-gap: 16px;
    row-gap: 6px;
    text-align: center;
  }}
  .rail-w {{
    font-size: 50px;
    font-weight: 900;
    color: #FFFFFF;
    text-shadow: 0 6px 24px rgba(0, 0, 0, 0.88);
    line-height: 1.22;
  }}
"""
    if mode == "chapter_halo_hud":
        outline_fs = max(72, min(164, int(round((width * 0.86) / max(4.5, len(giant_outline) * 0.64)))))
        mode_markup = f"""
    <svg id="giantOutlineSvg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" style="position:absolute;inset:0;">
      <defs>
        <filter id="neonOutlineGlow" x="-30%" y="-30%" width="160%" height="160%">
          <feGaussianBlur in="SourceGraphic" stdDeviation="8" result="b" />
          <feMerge><feMergeNode in="b" /><feMergeNode in="SourceGraphic" /></feMerge>
        </filter>
      </defs>
      <text id="giantOutlineTxt" x="{width // 2}" y="{int(height * 0.21)}" text-anchor="middle"
        font-family="'Be Vietnam Pro', 'Montserrat', sans-serif" font-size="{outline_fs}" font-weight="900"
        fill="none" stroke="{accent_hex}" stroke-width="4.2" opacity="0.88" filter="url(#neonOutlineGlow)">{_esc(giant_outline)}</text>
    </svg>
    <div id="hudTag" class="hud-corner-tag">{_esc(hud_tag)}</div>
    <div id="chapterPill" class="chapter-pill">
      <div class="chapter-num">{_esc(chapter_num)}</div>
      <div class="chapter-lbl vn-safe">{_esc(chapter_title)}</div>
    </div>
"""
    else:
        rows_markup = []
        for idx, b in enumerate(bars):
            fill_bg = (
                f"linear-gradient(90deg, {accent_hex}, #FFFFFF)"
                if b["highlight"]
                else "linear-gradient(90deg, #38BDF8, #6366F1)"
            )
            rows_markup.append(
                f"""
      <div class="bar-row">
        <div class="bar-row-meta">
          <span class="vn-safe">{_esc(b["label"])}</span>
          <span style="color:{accent_hex if b['highlight'] else '#93C5FD'};font-weight:900;">{_esc(b["display"])}</span>
        </div>
        <div class="bar-track">
          <div id="barFill_{idx}" class="bar-fill" style="background:{fill_bg};box-shadow:0 0 22px {accent_hex if b['highlight'] else '#38BDF8'}88;"></div>
        </div>
      </div>"""
            )
        mode_markup = f"""
    <div id="barCard" class="bar-card">
      <div class="bar-header">
        <div class="bar-title vn-safe">{_esc(chapter_title)}</div>
        <div class="bar-callout vn-safe">{_esc(callout_text)}</div>
      </div>
      {''.join(rows_markup)}
      <svg viewBox="0 0 860 54" width="100%" height="54" style="margin-top:8px;">
        <path id="calloutCurve" d="M 120,42 Q 440,6 760,26" fill="none" stroke="{accent_hex}" stroke-width="3.2"
          stroke-linecap="round" pathLength="100" stroke-dasharray="100" stroke-dashoffset="100" />
        <polygon id="calloutArrow" points="760,26 742,16 746,35" fill="{accent_hex}" opacity="0" />
      </svg>
    </div>
"""

    body_html = f"""
  <div id="trackLayer">
    {mode_markup}
    <div id="wordRail" class="bottom-word-rail"></div>
  </div>
"""

    script_body = f"""
  const MODE = {json.dumps(mode)};
  const ACCENT = {json.dumps(accent_hex)};
  const BARS = {json.dumps(bars, ensure_ascii=False)};
  const WINDOWS = {json.dumps(windows, ensure_ascii=False)};
  const trackLayer = document.getElementById('trackLayer');
  const wordRail = document.getElementById('wordRail');

  const railWins = WINDOWS.map((win, wi) => {{
    const div = document.createElement('div');
    div.style.display = 'none';
    div.style.flexWrap = 'wrap';
    div.style.justifyContent = 'center';
    div.style.columnGap = '16px';
    div.style.rowGap = '4px';
    const spans = win.map(item => {{
      const sp = document.createElement('span');
      sp.className = 'rail-w vn-safe';
      sp.textContent = item.word;
      div.appendChild(sp);
      return {{ el: sp, item }};
    }});
    wordRail.appendChild(div);
    const winStart = wi === 0 ? 0.0 : win[0].start;
    return {{ div, spans, winStart }};
  }});

  window.__setFrame = function(frameIdx, totalFrames, fps) {{
    const t = resolveTime(frameIdx, totalFrames, fps, HERO_TIME);
    const tr = sampleTrack(TRACK_SAMPLES, t, 540, 420, TRACK_GAIN_X, TRACK_GAIN_Y, TRACK_CLAMP);
    trackLayer.style.transform = `translate3d(${{(tr.tx * 0.50).toFixed(2)}}px, ${{(tr.ty * 0.40).toFixed(2)}}px, 0)`;

    if (MODE === 'chapter_halo_hud') {{
      const gTxt = document.getElementById('giantOutlineTxt');
      const pill = document.getElementById('chapterPill');
      const tag = document.getElementById('hudTag');
      const pG = easeOutExpo(clamp(t / 0.45, 0, 1));
      gTxt.setAttribute('opacity', (pG * 0.88).toFixed(3));
      const pPill = easeOutBack(clamp((t - 0.12) / 0.42, 0, 1), 1.45);
      pill.style.opacity = clamp(pPill * 1.4, 0, 1).toFixed(3);
      pill.style.transform = `translate(-50%, -50%) scale(${{lerp(0.76, 1.0, clamp(pPill, 0, 1.08)).toFixed(4)}})`;
      const pTag = easeOutCubic(clamp((t - 0.22) / 0.30, 0, 1));
      tag.style.opacity = pTag.toFixed(3);
      tag.style.transform = `translate3d(${{lerp(24, 0, pTag).toFixed(1)}}px, 0, 0)`;
    }} else {{
      const card = document.getElementById('barCard');
      const pCard = easeOutBack(clamp(t / 0.40, 0, 1), 1.2);
      card.style.opacity = clamp(pCard * 1.5, 0, 1).toFixed(3);
      card.style.transform = `translateY(-50%) scale(${{lerp(0.90, 1.0, clamp(pCard, 0, 1.06)).toFixed(4)}})`;
      for (let i = 0; i < BARS.length; i++) {{
        const fill = document.getElementById(`barFill_${{i}}`);
        if (!fill) continue;
        const pBar = easeOutExpo(clamp((t - 0.18 - i * 0.12) / 0.72, 0, 1));
        fill.style.width = `${{(BARS[i].value * pBar).toFixed(2)}}%`;
      }}
      const curve = document.getElementById('calloutCurve');
      const arrow = document.getElementById('calloutArrow');
      const pCurve = easeOutCubic(clamp((t - 0.55) / 0.45, 0, 1));
      curve.setAttribute('stroke-dashoffset', ((1 - pCurve) * 100).toFixed(2));
      arrow.setAttribute('opacity', pCurve > 0.82 ? ((pCurve - 0.82) / 0.18).toFixed(3) : '0');
    }}

    // Bottom verbatim word rail
    let activeWi = 0;
    for (let wi = 0; wi < railWins.length; wi++) {{
      if (t >= railWins[wi].winStart) activeWi = wi;
    }}
    for (let wi = 0; wi < railWins.length; wi++) {{
      const rw = railWins[wi];
      if (wi !== activeWi) {{ rw.div.style.display = 'none'; continue; }}
      rw.div.style.display = 'flex';
      for (const s of rw.spans) {{
        const isSpoken = t >= s.item.start;
        const isNow = t >= s.item.start && t <= (s.item.end + 0.06);
        s.el.style.opacity = isSpoken ? '1' : '0.32';
        s.el.style.color = isNow ? ACCENT : '#FFFFFF';
        s.el.style.transform = `scale(${{isNow ? '1.08' : '1.0'}})`;
      }}
    }}
  }};
"""
    return _wrap_v95_doc(
        title=f"KT33 Chapter Halo & Bar Race ({mode})",
        width=width,
        height=height,
        extra_css=extra_css,
        body_html=body_html,
        script_body=script_body,
        hero_time_sec=hero_time,
        track_samples=_sanitize_track_samples(props.get("track_samples")),
        track_gain_x=float(props.get("track_gain_x", 0.78)),
        track_gain_y=float(props.get("track_gain_y", 0.62)),
        track_clamp_px=float(props.get("track_clamp_px", 120.0)),
    )


# ==============================================================================
# KT34: Shape-Mask Video Transitions (Canvas destination-out + Vector HUD)
# ==============================================================================

def _build_kt34_shape_mask_transitions(
    props: dict[str, Any],
    width: int,
    height: int,
    duration_sec: float,
    fps: int,
) -> str:
    mode = _nfc(props.get("mode") or "tile_grid_3x3_unmask").strip().lower()
    if mode not in (
        "tile_grid_3x3_unmask",
        "square_aperture_hud_wipe",
        "cream_gallery_collage_mat",
        "curved_frame_peel_outro",
    ):
        mode = "tile_grid_3x3_unmask"
    default_acc = {
        "tile_grid_3x3_unmask": "#38BDF8",
        "square_aperture_hud_wipe": "#A3E635",
        "cream_gallery_collage_mat": "#C5A059",
        "curved_frame_peel_outro": "#F5C451",
    }[mode]
    accent_hex = _resolve_accent_hex(props, default_acc)
    label_text = _nfc(props.get("label_text") or props.get("tag_text") or "STUDIO • EDITION").strip()
    hero_time = float(props.get("hero_time_sec", 0.22 if mode == "tile_grid_3x3_unmask" else 0.45))

    extra_css = """
  #maskCanvas {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    display: block;
  }
"""
    body_html = f"""
  <canvas id="maskCanvas" width="{width}" height="{height}"></canvas>
"""
    script_body = f"""
  const MODE = {json.dumps(mode)};
  const ACCENT = {json.dumps(accent_hex)};
  const LABEL = {json.dumps(label_text, ensure_ascii=False)};
  const DUR = {max(0.4, duration_sec):.3f};
  const canvas = document.getElementById('maskCanvas');
  const ctx = canvas.getContext('2d');

  function roundRectPath(c, x, y, w, h, r) {{
    const rr = Math.min(r, w / 2, h / 2);
    c.beginPath();
    c.moveTo(x + rr, y);
    c.arcTo(x + w, y, x + w, y + h, rr);
    c.arcTo(x + w, y + h, x, y + h, rr);
    c.arcTo(x, y + h, x, y, rr);
    c.arcTo(x, y, x + w, y, rr);
    c.closePath();
  }}

  function drawCrosshairX(c, x, y, sz, col) {{
    c.save();
    c.strokeStyle = col;
    c.lineWidth = 4.2;
    c.lineCap = 'round';
    c.beginPath();
    c.moveTo(x - sz, y - sz); c.lineTo(x + sz, y + sz);
    c.moveTo(x + sz, y - sz); c.lineTo(x - sz, y + sz);
    c.stroke();
    c.restore();
  }}

  window.__setFrame = function(frameIdx, totalFrames, fps) {{
    const t = resolveTime(frameIdx, totalFrames, fps, HERO_TIME);
    const tr = sampleTrack(TRACK_SAMPLES, t, STAGE_W / 2, STAGE_H * 0.25, TRACK_GAIN_X, TRACK_GAIN_Y, TRACK_CLAMP);
    ctx.clearRect(0, 0, STAGE_W, STAGE_H);

    if (MODE === 'tile_grid_3x3_unmask') {{
      const cols = 3, rows = 3;
      const cw = STAGE_W / cols, ch = STAGE_H / rows;
      for (let r = 0; r < rows; r++) {{
        for (let c = 0; c < cols; c++) {{
          const diag = (r + c) / 4.0;
          const start = diag * 0.16;
          const p = easeOutExpo(clamp((t - start) / 0.24, 0, 1));
          const remain = 1 - p;
          if (remain <= 0.004) continue;
          const x = c * cw, y = r * ch;
          const sw = cw * remain, sh = ch * remain;
          const ox = x + (cw - sw) * 0.5, oy = y + (ch - sh) * 0.5;
          ctx.save();
          ctx.fillStyle = '#090D16';
          ctx.fillRect(ox, oy, sw, sh);
          ctx.strokeStyle = ACCENT;
          ctx.globalAlpha = 0.72 * remain;
          ctx.lineWidth = 2.5;
          ctx.strokeRect(ox + 2, oy + 2, Math.max(0, sw - 4), Math.max(0, sh - 4));
          ctx.restore();
        }}
      }}
    }} else if (MODE === 'square_aperture_hud_wipe') {{
      const p = easeOutExpo(clamp(t / 0.48, 0, 1));
      const apSize = lerp(90, Math.max(STAGE_W, STAGE_H) * 1.15, p);
      const cx = STAGE_W * 0.5 + tr.tx * 0.25;
      const cy = STAGE_H * 0.5 + tr.ty * 0.25;
      const x0 = cx - apSize * 0.5, y0 = cy - apSize * 0.5;

      // Dark outer veil with crisp transparent aperture punched via destination-out
      ctx.save();
      ctx.fillStyle = 'rgba(8, 11, 18, 0.94)';
      ctx.fillRect(0, 0, STAGE_W, STAGE_H);
      ctx.globalCompositeOperation = 'destination-out';
      ctx.fillRect(x0, y0, apSize, apSize);
      ctx.restore();

      // Razor aperture frame + neon-lime X HUD crosshairs
      if (apSize < STAGE_H * 1.08) {{
        ctx.save();
        ctx.strokeStyle = ACCENT;
        ctx.lineWidth = 3.5;
        ctx.strokeRect(x0, y0, apSize, apSize);
        const pad = 26;
        drawCrosshairX(ctx, x0 + pad, y0 + pad, 14, ACCENT);
        drawCrosshairX(ctx, x0 + apSize - pad, y0 + pad, 14, ACCENT);
        drawCrosshairX(ctx, x0 + pad, y0 + apSize - pad, 14, ACCENT);
        drawCrosshairX(ctx, x0 + apSize - pad, y0 + apSize - pad, 14, ACCENT);
        ctx.restore();
      }}
      // Deterministic 2-frame white flash peak on entrance (frame 0..1)
      if (frameIdx <= 1 && totalFrames > 1) {{
        ctx.fillStyle = `rgba(255, 255, 255, ${{frameIdx === 0 ? 0.65 : 0.28}})`;
        ctx.fillRect(0, 0, STAGE_W, STAGE_H);
      }}
    }} else if (MODE === 'cream_gallery_collage_mat') {{
      // #F4F2EB Luxury Editorial Gallery Mat with 1->3 transparent apertures via destination-out
      ctx.save();
      ctx.fillStyle = '#F4F2EB';
      ctx.fillRect(0, 0, STAGE_W, STAGE_H);

      const pSplit = easeInOutCubic(clamp((t - 0.18) / 0.55, 0, 1));
      const padX = 76;
      const wBox = STAGE_W - padX * 2;
      const rects = [];
      if (pSplit < 0.25) {{
        rects.push([padX, 220, wBox, STAGE_H - 440]);
      }} else {{
        const gap = lerp(0, 26, smoothstep(0.25, 1.0, pSplit));
        const topH = 660;
        const botY = 220 + topH + gap;
        const botH = STAGE_H - 440 - topH - gap;
        const halfW = (wBox - gap) * 0.5;
        rects.push([padX, 220, wBox, topH]);
        rects.push([padX, botY, halfW, botH]);
        rects.push([padX + halfW + gap, botY, halfW, botH]);
      }}

      ctx.globalCompositeOperation = 'destination-out';
      for (const [rx, ry, rw, rh] of rects) {{
        roundRectPath(ctx, rx, ry, rw, rh, 18);
        ctx.fill();
      }}
      ctx.restore();

      // 1.5px warm-gold gallery inner border + header caption
      ctx.save();
      ctx.strokeStyle = ACCENT;
      ctx.lineWidth = 2.0;
      for (const [rx, ry, rw, rh] of rects) {{
        roundRectPath(ctx, rx, ry, rw, rh, 18);
        ctx.stroke();
      }}
      ctx.fillStyle = '#27231E';
      ctx.font = "800 28px 'Be Vietnam Pro', 'Montserrat', sans-serif";
      ctx.textAlign = 'center';
      ctx.fillText(LABEL, STAGE_W * 0.5, 154);
      ctx.restore();
    }} else {{
      // curved_frame_peel_outro: superellipse rounded floating border overlay
      const p = easeOutExpo(clamp(t / 0.55, 0, 1));
      const insetX = lerp(12, 62, p);
      const insetY = lerp(18, 128, p);
      const rad = lerp(8, 64, p);
      const bw = STAGE_W - insetX * 2;
      const bh = STAGE_H - insetY * 2;

      ctx.save();
      ctx.fillStyle = 'rgba(9, 12, 18, 0.88)';
      ctx.fillRect(0, 0, STAGE_W, STAGE_H);
      ctx.globalCompositeOperation = 'destination-out';
      roundRectPath(ctx, insetX, insetY, bw, bh, rad);
      ctx.fill();
      ctx.restore();

      ctx.save();
      ctx.strokeStyle = ACCENT;
      ctx.lineWidth = 4.5;
      roundRectPath(ctx, insetX, insetY, bw, bh, rad);
      ctx.stroke();
      ctx.fillStyle = '#F8FAFC';
      ctx.font = "700 24px 'JetBrains Mono', 'Be Vietnam Pro', monospace";
      ctx.textAlign = 'center';
      ctx.fillText(LABEL, STAGE_W * 0.5, STAGE_H - 58);
      ctx.restore();
    }}
  }};
"""
    return _wrap_v95_doc(
        title=f"KT34 Shape Mask Transitions ({mode})",
        width=width,
        height=height,
        extra_css=extra_css,
        body_html=body_html,
        script_body=script_body,
        hero_time_sec=hero_time,
        track_samples=_sanitize_track_samples(props.get("track_samples")),
        track_gain_x=float(props.get("track_gain_x", 0.78)),
        track_gain_y=float(props.get("track_gain_y", 0.62)),
        track_clamp_px=float(props.get("track_clamp_px", 120.0)),
    )


# ==============================================================================
# PUBLIC DISPATCHER & SELF-TEST
# ==============================================================================

_V95_BUILDERS = {
    "kt29_curved_crown_arc_and_split_halo": _build_kt29_curved_crown_arc_and_split_halo,
    "kt30_chromatic_flash_word_stagger": _build_kt30_chromatic_flash_word_stagger,
    "kt31_grapheme_caret_and_kerning_collapse": _build_kt31_grapheme_caret_and_kerning_collapse,
    "kt32_liquid_glass_pill_and_bento_matrix": _build_kt32_liquid_glass_pill_and_bento_matrix,
    "kt33_framed_pip_chapter_and_bar_race": _build_kt33_framed_pip_chapter_and_bar_race,
    "kt34_shape_mask_transitions": _build_kt34_shape_mask_transitions,
}


def build_v95_template_html(
    template_id: str,
    props: dict[str, Any] | None = None,
    *,
    width: int = 1080,
    height: int = 1920,
    duration_sec: float = 3.0,
    fps: int = 60,
) -> str:
    """Build deterministic, subject-tracked, 134/134 Vietnamese NFC HTML for `kt29..kt34`."""
    tid = _nfc(template_id).strip()
    if tid not in _V95_BUILDERS:
        raise ValueError(
            f"Unknown v9.5 kinetic template '{tid}'. Expected one of: {', '.join(V95_KINETIC_TEMPLATES)}"
        )
    return _V95_BUILDERS[tid](dict(props or {}), int(width), int(height), float(duration_sec), int(fps))


def run_self_test() -> dict[str, Any]:
    errors: list[str] = []
    src = Path(__file__).resolve().read_text(encoding="utf-8")
    home_probe = "/" + "home" + "/" + "thanh"
    if home_probe in src:
        errors.append("Hardcoded user home path detected in kinetic_motion_v95.py")

    if len(V95_KINETIC_TEMPLATES) != 6:
        errors.append(f"Expected 6 templates, got {len(V95_KINETIC_TEMPLATES)}")

    sample_track = [
        {"t_rel": 0.0, "dx": -12.0, "dy": 4.0, "head_cx": 528.0, "crown_y": 410.0},
        {"t_rel": 1.2, "dx": 18.0, "dy": -6.0, "head_cx": 558.0, "crown_y": 398.0},
    ]
    cases: list[tuple[str, dict[str, Any]]] = [
        ("kt29_curved_crown_arc_and_split_halo", {"setup_text": "CHUẨN ÁNH SÁNG", "hero_keyword": "GIỮ NGUYÊN KẾT CẤU GỐC", "halo_plane": "both", "track_samples": sample_track}),
        ("kt30_chromatic_flash_word_stagger", {"mode": "flash_ignition", "sentence_text": "Chỉ cần giữ nguyên ánh sáng thật và từng chữ Việt có dấu rõ nét hoàn hảo", "hero_keywords": ["ánh", "sáng", "Việt"], "track_samples": sample_track}),
        ("kt30_chromatic_flash_word_stagger", {"mode": "crimson_tile_cascade"}),
        ("kt30_chromatic_flash_word_stagger", {"mode": "editorial_blur_pop"}),
        ("kt31_grapheme_caret_and_kerning_collapse", {"mode": "caret_typewriter_hud", "main_text": "Chữ Việt Ộ Ệ Ữ Ắ Ẳ siêu nét", "track_samples": sample_track}),
        ("kt31_grapheme_caret_and_kerning_collapse", {"mode": "kerning_collapse"}),
        ("kt31_grapheme_caret_and_kerning_collapse", {"mode": "crown_cylinder_ring", "track_samples": sample_track}),
        ("kt32_liquid_glass_pill_and_bento_matrix", {"mode": "liquid_glass_pill", "track_samples": sample_track}),
        ("kt32_liquid_glass_pill_and_bento_matrix", {"mode": "bento_word_matrix"}),
        ("kt32_liquid_glass_pill_and_bento_matrix", {"mode": "bottom_aperture_sentence"}),
        ("kt33_framed_pip_chapter_and_bar_race", {"mode": "chapter_halo_hud", "track_samples": sample_track}),
        ("kt33_framed_pip_chapter_and_bar_race", {"mode": "bar_race_card"}),
        ("kt34_shape_mask_transitions", {"mode": "tile_grid_3x3_unmask"}),
        ("kt34_shape_mask_transitions", {"mode": "square_aperture_hud_wipe"}),
        ("kt34_shape_mask_transitions", {"mode": "cream_gallery_collage_mat"}),
        ("kt34_shape_mask_transitions", {"mode": "curved_frame_peel_outro"}),
    ]
    verified: list[dict[str, Any]] = []
    for tid, props in cases:
        doc = build_v95_template_html(tid, props)
        tag = f"{tid}({props.get('mode', 'default')})"
        if "window.__setFrame" not in doc:
            errors.append(f"{tag}: missing window.__setFrame")
        if "@keyframes" in doc:
            errors.append(f"{tag}: forbidden @keyframes")
        if re.search(r"\btransition\s*:", doc):
            errors.append(f"{tag}: forbidden CSS transition")
        if "requestAnimationFrame" in doc:
            errors.append(f"{tag}: forbidden requestAnimationFrame")
        if re.search(r"https?://", doc, re.I):
            errors.append(f"{tag}: forbidden external URL")
        if "TRACK_SAMPLES" not in doc:
            errors.append(f"{tag}: missing TRACK_SAMPLES")
        verified.append({"template_id": tid, "mode": props.get("mode", "default"), "bytes": len(doc.encode("utf-8"))})

    return {"ok": len(errors) == 0, "templates": len(V95_KINETIC_TEMPLATES), "cases_verified": len(verified), "errors": errors}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pro FilmCraft Director v11.0.0 — Subject-Tracked Kinetic & Mask Templates (kt29..kt34)")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        rep = run_self_test()
        print(json.dumps(rep, indent=2, ensure_ascii=False))
        return 0 if rep["ok"] else 1
    print(json.dumps({"templates": list(V95_KINETIC_TEMPLATES)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
