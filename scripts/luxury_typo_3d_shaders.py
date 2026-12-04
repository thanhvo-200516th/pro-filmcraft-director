#!/usr/bin/env python3
"""
Universal Studio Director v8.3.0 — Luxury Vietnamese Metallic & 3D Glossy Typography Shader Library
====================================================================================================

Self-contained, alpha-safe, 134/134 Vietnamese NFC deterministic typography shader library
built for `web_cinema_plate_engine.mjs` (ProRes 4444 / QuickTime RLE RGBA) and reusable
inside `web_plate_builder.py` (`kt27`).

8 Verified Optical Physics Shaders:
  1. horizon_gold_chrome      — Dual-axis Obsidian->Platinum->Champagne 53% split + gold right flare
  2. frosted_ice_chrome       — Deep navy-slate base sweeping sharply to frosted ice-silver top
  3. crimson_velvet_sweep     — Vivid crimson velvet + wide 126deg silver-white CC Light Sweep + red bloom
  4. candy_red_3d_bevel       — True SVG 11-layer 3D extrusion + feSpecularLighting + white crescent + perched icon
  5. champagne_titanium_gold  — Anisotropic CNC brushed champagne-gold & dark titanium + italic serif accent
  6. liquid_mercury_silver    — High-contrast chrome horizon band (48%-54%) + fast easeOutQuint mercury sweep
  7. architectural_teal_ivory — Deep emerald-teal rising to luminous ivory cream + tight white lead line
  8. ruby_silver_script_lockup— Split platinum-silver to ruby chrome backing + -3.5deg white calligraphy ink wipe

Zero CSS `@keyframes` / `transition`: 100% driven by deterministic `window.__setFrame(frameIdx, totalFrames, fps)`.
Zero hardcoded user home paths: fonts resolved dynamically from `Path.home()` and system font dirs.
"""

from __future__ import annotations

import argparse
import html as html_lib
import json
import os
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path
from typing import Any

PROBE_TIMEOUT_S = 120  # one-image ffmpeg calls
RENDER_TIMEOUT_S = 1800  # node / Playwright plate renders


LUXURY_TYPO_SHADERS: tuple[str, ...] = (
    "horizon_gold_chrome",
    "frosted_ice_chrome",
    "crimson_velvet_sweep",
    "candy_red_3d_bevel",
    "champagne_titanium_gold",
    "liquid_mercury_silver",
    "architectural_teal_ivory",
    "ruby_silver_script_lockup",
)


SHADER_META: dict[str, dict[str, Any]] = {
    "horizon_gold_chrome": {
        "display_name": "Horizon Gold Chrome",
        "reference_crop": "Crop 02 (Thích)",
        "palette": ["#0B0D12", "#CFD7E3", "#F5DDA4", "#FFD882"],
        "best_use_case": "Luxury emotional hooks, high-value desire keywords, prestige personal-brand statements.",
        "default_duration_sec": 2.4,
        "sweep_window_sec": (0.24, 1.58),
        "variants": ("default",),
        "engine": "css_lux_stack",
    },
    "frosted_ice_chrome": {
        "display_name": "Frosted Ice Chrome",
        "reference_crop": "Crop 04 (Rồi Nghĩ)",
        "palette": ["#0C182B", "#26466D", "#CBE0F5", "#FFFFFF"],
        "best_use_case": "Analytical realizations, calm contrast moments, stacked Vietnamese diacritics (Ồ, Ĩ, Ế).",
        "default_duration_sec": 2.4,
        "sweep_window_sec": (0.22, 1.54),
        "variants": ("default",),
        "engine": "css_lux_stack",
    },
    "crimson_velvet_sweep": {
        "display_name": "Crimson Velvet Sweep",
        "reference_crop": "Crop 01 (MUA NHÀ)",
        "palette": ["#FF4B50", "#E51919", "#8E0910", "#FFFFFF"],
        "best_use_case": "High-stakes financial decisions, bold uppercase hero hooks, urgent cinema callouts.",
        "default_duration_sec": 2.4,
        "sweep_window_sec": (0.18, 1.48),
        "variants": ("default",),
        "engine": "css_lux_stack",
    },
    "candy_red_3d_bevel": {
        "display_name": "Candy Red 3D Bevel",
        "reference_crop": "Crop 06 (Chờ)",
        "palette": ["#FF626E", "#EE1826", "#9E0614", "#420107"],
        "best_use_case": "Tactile 3D lacquer punch-words, warning/pause emphasis, perched miniature icon anchors.",
        "default_duration_sec": 2.6,
        "sweep_window_sec": (0.20, 1.65),
        "variants": ("default",),
        "engine": "svg_3d_extrude",
    },
    "champagne_titanium_gold": {
        "display_name": "Champagne Titanium Gold",
        "reference_crop": "Crop 08 (KHẢ NĂNG) & Crop 12 (THIẾU)",
        "palette": ["#FFF2CE", "#F7E4B6", "#E8C67D", "#3D3833", "#1F1D1C"],
        "best_use_case": "CNC machined luxury wealth/capability headers, paired with italic serif accent words.",
        "default_duration_sec": 2.5,
        "sweep_window_sec": (0.24, 1.62),
        "variants": ("champagne_left", "titanium_split", "default"),
        "engine": "css_lux_stack",
    },
    "liquid_mercury_silver": {
        "display_name": "Liquid Mercury Silver",
        "reference_crop": "Crop 01 (Là của mình) & Crop 08 (Sẵn sàng hơn)",
        "palette": ["#FFFFFF", "#D8E2EE", "#181E29", "#94A3B8"],
        "best_use_case": "Sleek modern confidence phrases, crisp chrome sub-headlines with rapid easeOutQuint sheen.",
        "default_duration_sec": 2.2,
        "sweep_window_sec": (0.16, 1.24),
        "variants": ("default",),
        "engine": "css_lux_stack",
    },
    "architectural_teal_ivory": {
        "display_name": "Architectural Teal Ivory",
        "reference_crop": "Crop 09 (Rất nhiều NHÀ)",
        "palette": ["#0D535B", "#2A9D9E", "#F6F1E3", "#FFFDF7"],
        "best_use_case": "Real-estate & architecture statements combining a crisp white lead line over monumental metallic type.",
        "default_duration_sec": 2.5,
        "sweep_window_sec": (0.24, 1.60),
        "variants": ("default",),
        "engine": "css_lux_stack",
    },
    "ruby_silver_script_lockup": {
        "display_name": "Ruby Silver Script Lockup",
        "reference_crop": "Crop 11 (Khác nhau / Hoàn toàn)",
        "palette": ["#FFFFFF", "#C6CFDE", "#B52234", "#7F0E1D"],
        "best_use_case": "Editorial contrast lockups pairing metallic backing with luminous calligraphy ink-wipe reveal.",
        "default_duration_sec": 2.6,
        "sweep_window_sec": (0.18, 1.56),
        "variants": ("default",),
        "engine": "css_lux_stack_lockup",
    },
}


# Sleek glossy 3D miniature gold-and-ivory hourglass icon for optional perched anchor demos
DEFAULT_PERCHED_WAIT_ICON_SVG: str = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 96 96" width="96" height="96">
  <defs>
    <linearGradient id="pGoldFrame" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#FFF7DC"/>
      <stop offset="38%" stop-color="#F2CC79"/>
      <stop offset="72%" stop-color="#B9832F"/>
      <stop offset="100%" stop-color="#6B4412"/>
    </linearGradient>
    <linearGradient id="pGlass" x1="12%" y1="0%" x2="88%" y2="100%">
      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.92"/>
      <stop offset="45%" stop-color="#FFE6E9" stop-opacity="0.45"/>
      <stop offset="100%" stop-color="#C91D2C" stop-opacity="0.28"/>
    </linearGradient>
    <linearGradient id="pSand" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#FFF0B8"/>
      <stop offset="55%" stop-color="#F2B84B"/>
      <stop offset="100%" stop-color="#BA6E1A"/>
    </linearGradient>
  </defs>
  <rect x="20" y="10" width="56" height="9" rx="4.5" fill="url(#pGoldFrame)" stroke="#FFF5D6" stroke-width="1.2"/>
  <rect x="20" y="77" width="56" height="9" rx="4.5" fill="url(#pGoldFrame)" stroke="#FFF5D6" stroke-width="1.2"/>
  <path d="M27 19 H69 C69 36 56 44 51 48 C56 52 69 60 69 77 H27 C27 60 40 52 45 48 C40 44 27 36 27 19 Z"
        fill="url(#pGlass)" stroke="url(#pGoldFrame)" stroke-width="3.2" stroke-linejoin="round"/>
  <path d="M35 28 H61 C59 36 52 42 48 44 C44 42 37 36 35 28 Z" fill="url(#pSand)"/>
  <path d="M47 47 H49 L50 66 H46 Z" fill="#FFE7A3" opacity="0.92"/>
  <path d="M33 74 C36 66 43 62 48 62 C53 62 60 66 63 74 Z" fill="url(#pSand)"/>
  <path d="M32 23 C33 32 39 39 44 43" fill="none" stroke="#FFFFFF" stroke-width="2.6" stroke-linecap="round" opacity="0.82"/>
</svg>"""


def _nfc(text: str) -> str:
    """Enforce 134/134 Vietnamese NFC Unicode normalization."""
    return unicodedata.normalize("NFC", str(text or "")).strip()


def _esc(text: str) -> str:
    """Escape HTML while preserving normalized Vietnamese NFC characters."""
    return html_lib.escape(_nfc(text), quote=True)


def _discover_font_file(candidates: list[str]) -> Path | None:
    """
    Locate a local font file dynamically without hardcoding any username or home directory.
    Searches standard user and system font directories plus common studio subdirectories.
    """
    home_fonts = Path.home() / ".local" / "share" / "fonts"
    search_roots = [
        home_fonts / "tnedit",
        home_fonts / "Montserrat_Static",
        home_fonts / "motion-fx",
        home_fonts / "opa_fonts",
        home_fonts,
        Path("/usr/local/share/fonts"),
        Path("/usr/share/fonts"),
    ]
    for root in search_roots:
        if not root.is_dir():
            continue
        for name in candidates:
            direct = root / name
            if direct.is_file():
                return direct
    return None


def _build_local_font_face_css() -> str:
    """
    Emit verified local `@font-face` rules via `file://` URIs so Headless Chrome renders
    134/134 Vietnamese diacritics crisply and deterministically with zero network dependency.
    """
    specs: list[tuple[str, list[str], str, str]] = [
        ("Be Vietnam Pro", ["BeVietnamPro-Light.ttf"], "300 400", "normal"),
        ("Be Vietnam Pro", ["BeVietnamPro-Bold.ttf"], "600 700", "normal"),
        ("Be Vietnam Pro", ["BeVietnamPro-BoldItalic.ttf"], "600 700", "italic"),
        ("Be Vietnam Pro", ["BeVietnamPro-ExtraBold.ttf"], "800", "normal"),
        ("Be Vietnam Pro", ["BeVietnamPro-ExtraBoldItalic.ttf"], "800", "italic"),
        ("Be Vietnam Pro", ["BeVietnamPro-Black.ttf"], "900", "normal"),
        ("Be Vietnam Pro", ["BeVietnamPro-BlackItalic.ttf"], "900", "italic"),
        ("Montserrat", ["Montserrat-Medium.ttf"], "500", "normal"),
        ("Montserrat", ["Montserrat-ExtraBold.ttf"], "700 800", "normal"),
        ("Montserrat", ["Montserrat-Black.otf", "Montserrat-Black.ttf"], "900", "normal"),
        ("Playfair Display", ["PlayfairDisplay[wght].ttf", "PlayfairDisplay-Variable.ttf"], "400 900", "normal"),
        (
            "Playfair Display",
            ["PlayfairDisplay-Italic[wght].ttf", "PlayfairDisplay-BoldItalic.ttf"],
            "400 900",
            "italic",
        ),
        ("Dancing Script", ["SVN-Dancing script.ttf", "SVN-DancingScript.ttf"], "400 700", "normal"),
        ("SVN-Dancing Script", ["SVN-Dancing script.ttf", "SVN-DancingScript.ttf"], "400 700", "normal"),
        ("Poppins", ["Poppins-Black.ttf"], "900", "normal"),
        ("Inter", ["Inter[opsz,wght].ttf"], "300 900", "normal"),
    ]

    rules: list[str] = []
    for family, filenames, weight, style in specs:
        font_path = _discover_font_file(filenames)
        if font_path is None:
            continue
        fmt = "opentype" if font_path.suffix.lower() == ".otf" else "truetype"
        rules.append(
            f"@font-face {{ font-family: '{family}'; src: url('{font_path.as_uri()}') format('{fmt}'); "
            f"font-weight: {weight}; font-style: {style}; font-display: block; }}"
        )
    return "\n".join(rules)


def _luxury_shader_core_css() -> str:
    """Core CSS for all 8 luxury metallic & 3D glossy shaders (zero @keyframes / transition)."""
    return r"""
/* === v8.3.0 Luxury Vietnamese Metallic & 3D Glossy Typography Shaders === */
.lux-root {
  position: relative;
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  background: transparent;
  overflow: visible;
  font-synthesis: none;
  text-rendering: geometricPrecision;
  -webkit-font-smoothing: antialiased;
}

.lux-unit {
  position: relative;
  display: inline-flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  transform-origin: 50% 50%;
  will-change: transform, opacity;
  overflow: visible;
}

/* Alpha-Safe 4-Layer Isolated Stack (Zero text-shadow / background-clip conflict) */
.lux-stack {
  position: relative;
  display: inline-grid;
  place-items: center;
  isolation: isolate;
  line-height: 1.04;
  letter-spacing: -0.025em;
  padding: 0.34em 0.18em 0.34em 0.18em;
  overflow: visible;
}

.lux-layer {
  grid-area: 1 / 1;
  display: inline-block;
  white-space: nowrap;
  padding: 0.34em 0.18em 0.34em 0.18em;
  margin: -0.34em -0.18em -0.34em -0.18em;
  pointer-events: none;
  user-select: none;
}

.lux-shadow {
  z-index: 1;
  color: transparent;
  -webkit-text-fill-color: transparent;
}

.lux-extrude {
  z-index: 2;
  color: transparent;
  -webkit-text-fill-color: transparent;
}

.lux-fill {
  z-index: 3;
  color: transparent;
  -webkit-text-fill-color: transparent;
  -webkit-background-clip: text;
  background-clip: text;
}

.lux-sweep {
  z-index: 4;
  color: transparent;
  -webkit-text-fill-color: transparent;
  -webkit-background-clip: text;
  background-clip: text;
  mix-blend-mode: screen;
  opacity: var(--lux-sweep-opacity, 0.92);
  background-repeat: no-repeat;
  background-size: 320% 100%;
  background-position: var(--lux-sweep-pos, 50%) 0%;
}

/* -------------------------------------------------------------------------
   1. HORIZON GOLD CHROME (Crop 02: "Thích")
   Dual-axis Obsidian -> Platinum -> Champagne split horizon at 53% + warm gold right flare
   ------------------------------------------------------------------------- */
.lux-shader-horizon_gold_chrome .lux-stack {
  font-family: 'Be Vietnam Pro', 'Montserrat', sans-serif;
  font-weight: 900;
  letter-spacing: -0.028em;
}

.lux-shader-horizon_gold_chrome .lux-shadow {
  text-shadow:
    0 14px 30px rgba(0, 0, 0, 0.78),
    18px 2px 38px rgba(246, 198, 102, 0.36),
    -8px -4px 20px rgba(220, 230, 245, 0.12);
}

.lux-shader-horizon_gold_chrome .lux-extrude {
  text-shadow:
    0 1px 0 rgba(78, 62, 34, 0.96),
    0 2px 0 rgba(44, 34, 20, 0.96),
    0 3px 0 rgba(22, 18, 12, 0.96),
    0 4px 0 rgba(10, 9, 8, 0.95);
}

.lux-shader-horizon_gold_chrome .lux-fill {
  background-image:
    radial-gradient(
      ellipse 56% 74% at 84% 46%,
      rgba(255, 232, 166, 0.94) 0%,
      rgba(244, 192, 92, 0.56) 34%,
      rgba(204, 140, 48, 0.14) 64%,
      rgba(255, 218, 130, 0) 84%
    ),
    linear-gradient(
      104deg,
      rgba(255, 255, 255, 0) 44%,
      rgba(255, 234, 174, 0.44) 76%,
      rgba(255, 246, 212, 0.86) 100%
    ),
    linear-gradient(
      180deg,
      #FFF8E2 10%,
      #F6DFA8 22%,
      #FFFFFF 34%,
      #D2DAE6 47%,
      #8E98A8 51.8%,
      #0E1017 53.0%,
      #1D222E 60%,
      #52493C 72%,
      #C99D52 86%,
      #FAE5AD 98%
    );
}

.lux-shader-horizon_gold_chrome .lux-sweep {
  background-image: linear-gradient(
    118deg,
    rgba(255, 245, 218, 0) 36%,
    rgba(255, 224, 152, 0.42) 45%,
    rgba(255, 252, 240, 0.98) 50%,
    rgba(255, 212, 122, 0.46) 55%,
    rgba(255, 245, 218, 0) 64%
  );
}

/* -------------------------------------------------------------------------
   2. FROSTED ICE CHROME (Crop 04: "Rồi Nghĩ")
   Deep navy-slate base sweeping sharply to frosted ice-silver top + 0.34em top padding
   ------------------------------------------------------------------------- */
.lux-shader-frosted_ice_chrome .lux-stack {
  font-family: 'Be Vietnam Pro', 'Montserrat', sans-serif;
  font-weight: 900;
  letter-spacing: -0.024em;
  padding-top: 0.36em;
  padding-bottom: 0.34em;
}

.lux-shader-frosted_ice_chrome .lux-layer {
  padding-top: 0.36em;
  margin-top: -0.36em;
}

.lux-shader-frosted_ice_chrome .lux-shadow {
  text-shadow:
    0 15px 30px rgba(4, 10, 22, 0.82),
    0 -4px 26px rgba(182, 222, 255, 0.28),
    0 2px 14px rgba(110, 168, 224, 0.22);
}

.lux-shader-frosted_ice_chrome .lux-extrude {
  text-shadow:
    0 1px 0 rgba(40, 68, 104, 0.96),
    0 2px 0 rgba(22, 41, 66, 0.96),
    0 3px 0 rgba(12, 24, 42, 0.96),
    0 4px 0 rgba(6, 13, 24, 0.96);
}

.lux-shader-frosted_ice_chrome .lux-fill {
  background-image:
    repeating-linear-gradient(
      138deg,
      rgba(255, 255, 255, 0.08) 0px,
      rgba(255, 255, 255, 0.08) 1px,
      rgba(140, 185, 230, 0.03) 1px,
      rgba(140, 185, 230, 0.03) 3px
    ),
    radial-gradient(
      ellipse 70% 44% at 50% 24%,
      rgba(255, 255, 255, 0.62) 0%,
      rgba(216, 238, 255, 0.18) 58%,
      rgba(216, 238, 255, 0) 86%
    ),
    linear-gradient(
      180deg,
      #FFFFFF 12%,
      #EEF6FF 26%,
      #D2E4F7 42%,
      #9AB6D4 51.5%,
      #274163 54.0%,
      #102038 64%,
      #0B1628 75%,
      #28466B 88%,
      #89AECB 98%
    );
}

.lux-shader-frosted_ice_chrome .lux-sweep {
  background-image: linear-gradient(
    122deg,
    rgba(220, 242, 255, 0) 35%,
    rgba(196, 232, 255, 0.44) 44%,
    rgba(255, 255, 255, 0.98) 50%,
    rgba(196, 232, 255, 0.42) 56%,
    rgba(220, 242, 255, 0) 65%
  );
}

/* -------------------------------------------------------------------------
   3. CRIMSON VELVET SWEEP (Crop 01: "MUA NHÀ")
   Vivid crimson #E51919 -> #8E0910 + wide diagonal 126deg silver-white CC Light Sweep + red bloom
   ------------------------------------------------------------------------- */
.lux-shader-crimson_velvet_sweep .lux-stack {
  font-family: 'Be Vietnam Pro', 'Montserrat', sans-serif;
  font-weight: 900;
  letter-spacing: -0.015em;
}

.lux-shader-crimson_velvet_sweep .lux-shadow {
  text-shadow:
    0 0 18px rgba(255, 42, 42, 0.62),
    0 0 46px rgba(229, 25, 25, 0.42),
    0 14px 32px rgba(22, 0, 4, 0.84);
}

.lux-shader-crimson_velvet_sweep .lux-extrude {
  text-shadow:
    0 1px 0 #7E0810,
    0 2px 0 #63050C,
    0 3px 0 #4A0308,
    0 4px 0 #310104;
}

.lux-shader-crimson_velvet_sweep .lux-fill {
  background-image:
    radial-gradient(
      ellipse 78% 48% at 50% 28%,
      rgba(255, 138, 138, 0.44) 0%,
      rgba(255, 62, 66, 0.14) 55%,
      rgba(255, 62, 66, 0) 82%
    ),
    linear-gradient(
      180deg,
      #FF5459 12%,
      #E51919 34%,
      #CA1118 58%,
      #8E0910 82%,
      #B5121B 98%
    );
}

.lux-shader-crimson_velvet_sweep .lux-sweep {
  background-image: linear-gradient(
    126deg,
    rgba(255, 255, 255, 0) 31%,
    rgba(255, 224, 228, 0.34) 41%,
    rgba(255, 255, 255, 0.98) 50%,
    rgba(255, 224, 228, 0.34) 59%,
    rgba(255, 255, 255, 0) 69%
  );
  background-size: 300% 100%;
}

/* -------------------------------------------------------------------------
   4. CANDY RED 3D BEVEL (Crop 06: "Chờ")
   True SVG 11-layer extrusion + feSpecularLighting + white crescent + perched icon anchor
   ------------------------------------------------------------------------- */
.lux-shader-candy_red_3d_bevel {
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
}

.lux-candy-svg {
  width: 100%;
  height: 100%;
  overflow: visible;
  display: block;
}

/* -------------------------------------------------------------------------
   5. CHAMPAGNE TITANIUM GOLD (Crop 08: "KHẢ NĂNG" & Crop 12: "THIẾU Nhất")
   Anisotropic CNC brushed micro-texture + champagne gold & dark titanium + italic serif accent
   ------------------------------------------------------------------------- */
.lux-champagne-row {
  display: inline-flex;
  align-items: baseline;
  justify-content: center;
  gap: 0;
  overflow: visible;
}

.lux-shader-champagne_titanium_gold .lux-stack {
  font-family: 'Be Vietnam Pro', 'Montserrat', sans-serif;
  font-weight: 900;
  letter-spacing: -0.018em;
}

.lux-shader-champagne_titanium_gold .lux-shadow {
  text-shadow:
    0 15px 32px rgba(0, 0, 0, 0.82),
    -12px 0 32px rgba(247, 228, 182, 0.24),
    12px 6px 26px rgba(0, 0, 0, 0.52);
}

.lux-shader-champagne_titanium_gold .lux-extrude {
  text-shadow:
    0 1px 0 #4B4337,
    0 2px 0 #332E27,
    0 3px 0 #211E1B,
    0 4px 0 #131110;
}

.lux-shader-champagne_titanium_gold .lux-fill {
  /* Default / champagne_left: brushed champagne gold sweeping diagonally into dark titanium */
  background-image:
    repeating-linear-gradient(
      0deg,
      rgba(255, 250, 236, 0.085) 0px,
      rgba(255, 250, 236, 0.085) 1px,
      rgba(12, 10, 8, 0.09) 1px,
      rgba(12, 10, 8, 0.09) 2.2px
    ),
    linear-gradient(
      108deg,
      #FFF4D4 0%,
      #F7E4B6 22%,
      #E8C67D 42%,
      #9E865B 55%,
      #4A443E 67%,
      #2A2724 80%,
      #1F1D1C 90%,
      #5B5247 100%
    );
}

.lux-shader-champagne_titanium_gold.lux-variant-titanium_split .lux-fill {
  /* titanium_split: architectural horizon split between CNC champagne gold & dark brushed titanium */
  background-image:
    repeating-linear-gradient(
      0deg,
      rgba(255, 250, 236, 0.09) 0px,
      rgba(255, 250, 236, 0.09) 1px,
      rgba(10, 9, 8, 0.10) 1px,
      rgba(10, 9, 8, 0.10) 2.2px
    ),
    radial-gradient(
      ellipse 65% 58% at 24% 38%,
      rgba(255, 244, 210, 0.56) 0%,
      rgba(232, 198, 125, 0.14) 56%,
      rgba(232, 198, 125, 0) 82%
    ),
    linear-gradient(
      180deg,
      #FFF6DB 12%,
      #F7E4B6 28%,
      #E8C67D 46%,
      #B59454 51.5%,
      #3D3833 53.5%,
      #1F1D1C 66%,
      #34302C 80%,
      #B7975A 94%,
      #F4DCA5 100%
    );
}

.lux-shader-champagne_titanium_gold .lux-sweep {
  background-image: linear-gradient(
    116deg,
    rgba(255, 245, 215, 0) 36%,
    rgba(247, 228, 182, 0.45) 45%,
    rgba(255, 253, 245, 0.96) 50%,
    rgba(232, 198, 125, 0.42) 55%,
    rgba(255, 245, 215, 0) 64%
  );
}

.lux-champagne-accent-stack {
  font-family: 'Playfair Display', Georgia, serif !important;
  font-style: italic !important;
  font-weight: 800 !important;
  font-size: 0.94em;
  letter-spacing: -0.01em !important;
  margin-left: -0.14em;
  transform: translateY(0.03em);
}

.lux-champagne-accent-stack .lux-fill {
  background-image:
    linear-gradient(
      180deg,
      #FFFBF0 12%,
      #FAF0CE 32%,
      #EBD08F 54%,
      #C29A4E 76%,
      #F7E4B6 98%
    ) !important;
}

.lux-champagne-accent-stack .lux-shadow {
  text-shadow:
    0 12px 26px rgba(0, 0, 0, 0.78),
    0 0 26px rgba(247, 228, 182, 0.34) !important;
}

/* -------------------------------------------------------------------------
   6. LIQUID MERCURY SILVER (Crop 01: "Là của mình" & Crop 08: "Sẵn sàng hơn")
   High-contrast chrome horizon band 48%-54% + fast easeOutQuint mercury sweep
   ------------------------------------------------------------------------- */
.lux-shader-liquid_mercury_silver .lux-stack {
  font-family: 'Be Vietnam Pro', 'Montserrat', sans-serif;
  font-weight: 900;
  letter-spacing: -0.025em;
}

.lux-shader-liquid_mercury_silver .lux-shadow {
  text-shadow:
    0 14px 28px rgba(0, 0, 0, 0.80),
    0 0 24px rgba(214, 228, 246, 0.24);
}

.lux-shader-liquid_mercury_silver .lux-extrude {
  text-shadow:
    0 1px 0 #4B5565,
    0 2px 0 #2C3340,
    0 3px 0 #171C24,
    0 4px 0 #0B0E14;
}

.lux-shader-liquid_mercury_silver .lux-fill {
  background-image: linear-gradient(
    180deg,
    #FFFFFF 12%,
    #E6EDF7 28%,
    #A2B0C4 43%,
    #F8FBFF 48.0%,
    #161C26 50.8%,
    #354052 54.0%,
    #DCE5F2 57.5%,
    #8E9CB2 76%,
    #EFF4FB 92%,
    #FFFFFF 100%
  );
}

.lux-shader-liquid_mercury_silver .lux-sweep {
  background-image: linear-gradient(
    114deg,
    rgba(255, 255, 255, 0) 37%,
    rgba(220, 234, 255, 0.55) 45%,
    rgba(255, 255, 255, 1.0) 50%,
    rgba(220, 234, 255, 0.55) 55%,
    rgba(255, 255, 255, 0) 63%
  );
}

/* -------------------------------------------------------------------------
   7. ARCHITECTURAL TEAL IVORY (Crop 09: "Rất nhiều NHÀ")
   Deep emerald-teal #0D535B -> #2A9D9E rising to luminous ivory cream #FFFDF7 + crisp white lead line
   ------------------------------------------------------------------------- */
.lux-arch-column {
  display: inline-flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  overflow: visible;
}

.lux-arch-lead {
  font-family: 'Be Vietnam Pro', 'Inter', sans-serif;
  font-weight: 700;
  font-size: 0.34em;
  line-height: 1.16;
  letter-spacing: 0.04em;
  color: #FFFFFF;
  text-shadow:
    0 6px 18px rgba(0, 0, 0, 0.72),
    0 0 18px rgba(255, 253, 247, 0.30);
  margin-bottom: -0.44em;
  padding: 0.16em 0.12em 0.06em 0.12em;
  z-index: 5;
  white-space: nowrap;
}

.lux-shader-architectural_teal_ivory .lux-stack {
  font-family: 'Be Vietnam Pro', 'Montserrat', sans-serif;
  font-weight: 900;
  letter-spacing: -0.018em;
}

.lux-shader-architectural_teal_ivory .lux-shadow {
  text-shadow:
    0 16px 34px rgba(2, 18, 20, 0.84),
    0 4px 26px rgba(42, 157, 158, 0.30),
    0 -4px 22px rgba(255, 253, 247, 0.18);
}

.lux-shader-architectural_teal_ivory .lux-extrude {
  text-shadow:
    0 1px 0 #155B60,
    0 2px 0 #0D4248,
    0 3px 0 #072B30,
    0 4px 0 #041A1D;
}

.lux-shader-architectural_teal_ivory .lux-fill {
  background-image:
    radial-gradient(
      ellipse 78% 44% at 50% 24%,
      rgba(255, 253, 247, 0.72) 0%,
      rgba(255, 253, 247, 0.16) 58%,
      rgba(255, 253, 247, 0) 84%
    ),
    linear-gradient(
      180deg,
      #FFFDF7 12%,
      #F8F3E4 28%,
      #E4E5D8 43%,
      #6CB8B6 54%,
      #2A9D9E 65%,
      #16737A 78%,
      #0D535B 90%,
      #083940 100%
    );
}

.lux-shader-architectural_teal_ivory .lux-sweep {
  background-image: linear-gradient(
    120deg,
    rgba(255, 253, 247, 0) 35%,
    rgba(225, 252, 248, 0.42) 44%,
    rgba(255, 253, 247, 0.96) 50%,
    rgba(195, 245, 242, 0.40) 56%,
    rgba(255, 253, 247, 0) 65%
  );
}

/* -------------------------------------------------------------------------
   8. RUBY SILVER SCRIPT LOCKUP (Crop 11: "Khác nhau / Hoàn toàn")
   Split platinum-silver to ruby #B52234 -> #7F0E1D backing + glowing -3.5deg Dancing Script ink wipe
   ------------------------------------------------------------------------- */
.lux-ruby-lockup {
  position: relative;
  display: inline-flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  overflow: visible;
}

.lux-shader-ruby_silver_script_lockup .lux-stack {
  font-family: 'Be Vietnam Pro', 'Montserrat', sans-serif;
  font-weight: 900;
  letter-spacing: -0.025em;
}

.lux-shader-ruby_silver_script_lockup .lux-shadow {
  text-shadow:
    0 15px 32px rgba(14, 2, 6, 0.84),
    0 4px 28px rgba(181, 34, 52, 0.34);
}

.lux-shader-ruby_silver_script_lockup .lux-extrude {
  text-shadow:
    0 1px 0 #6A0B18,
    0 2px 0 #500711,
    0 3px 0 #38040B,
    0 4px 0 #210206;
}

.lux-shader-ruby_silver_script_lockup .lux-fill {
  background-image: linear-gradient(
    180deg,
    #FFFFFF 12%,
    #E4EAF4 28%,
    #A9B4C6 46%,
    #CFD7E4 50.2%,
    #B52234 52.8%,
    #971426 68%,
    #7F0E1D 84%,
    #CA3347 98%
  );
}

.lux-shader-ruby_silver_script_lockup .lux-sweep {
  background-image: linear-gradient(
    120deg,
    rgba(255, 255, 255, 0) 35%,
    rgba(255, 224, 230, 0.42) 44%,
    rgba(255, 255, 255, 0.98) 50%,
    rgba(255, 210, 220, 0.38) 56%,
    rgba(255, 255, 255, 0) 65%
  );
}

.lux-ruby-script-wrap {
  position: relative;
  z-index: 8;
  margin-top: -1.04em;
  margin-left: 0.48em;
  transform: rotate(-3.5deg);
  transform-origin: 50% 50%;
  overflow: visible;
  pointer-events: none;
}

.lux-ruby-script-ink {
  display: inline-block;
  font-family: 'Dancing Script', 'SVN-Dancing Script', cursive;
  font-weight: 700;
  font-size: 0.78em;
  line-height: 1.12;
  letter-spacing: 0.01em;
  color: #FFFFFF;
  white-space: nowrap;
  padding: 0.32em 0.24em 0.28em 0.20em;
  text-shadow:
    0 0 10px rgba(255, 255, 255, 0.92),
    0 0 24px rgba(255, 184, 198, 0.72),
    0 4px 16px rgba(48, 4, 12, 0.88),
    0 10px 26px rgba(18, 0, 5, 0.75);
  clip-path: inset(-35% var(--lux-script-wipe-right, 0%) -35% -12%);
}
""".strip()


def _luxury_shader_core_js() -> str:
    """Deterministic frame controller for all 8 luxury typography shaders (zero timers / CSS animations)."""
    return r"""
(function () {
  function clamp01(v) {
    return Math.max(0, Math.min(1, Number(v) || 0));
  }
  function easeOutQuint(t) {
    const u = clamp01(t);
    return 1 - Math.pow(1 - u, 5);
  }
  function easeOutCubic(t) {
    const u = clamp01(t);
    return 1 - Math.pow(1 - u, 3);
  }
  function easeInOutCubic(t) {
    const u = clamp01(t);
    return u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2;
  }

  function fitLuxuryRoot(rootEl) {
    if (!rootEl) return;
    const shaderId = rootEl.dataset.shader || "";
    const vw = Number(rootEl.dataset.width) || rootEl.clientWidth || 1080;
    const vh = Number(rootEl.dataset.height) || rootEl.clientHeight || 560;
    const maxW = Math.max(240, vw - 96);
    const maxH = Math.max(160, vh - 72);

    if (shaderId === "candy_red_3d_bevel") {
      fitCandySvg(rootEl, vw, vh, maxW, maxH);
      return;
    }

    const unit = rootEl.querySelector(".lux-unit");
    if (!unit) return;
    const basePx = Number(rootEl.dataset.baseFontPx) || 164;
    let curPx = basePx;
    unit.style.fontSize = curPx + "px";

    for (let pass = 0; pass < 4; pass++) {
      const rect = unit.getBoundingClientRect();
      if (rect.width <= 1 || rect.height <= 1) break;
      const ratioW = rect.width > maxW ? maxW / rect.width : 1.0;
      const ratioH = rect.height > maxH ? maxH / rect.height : 1.0;
      const ratio = Math.min(ratioW, ratioH);
      if (ratio >= 0.995) break;
      curPx = Math.max(36, Math.floor(curPx * ratio * 0.985));
      unit.style.fontSize = curPx + "px";
    }
    rootEl.dataset.fittedFontPx = String(curPx);
  }

  function fitCandySvg(rootEl, vw, vh, maxW, maxH) {
    const svg = rootEl.querySelector("svg.lux-candy-svg");
    if (!svg) return;
    const faceText = svg.querySelector("#candyFaceText");
    if (!faceText) return;

    const basePx = Number(rootEl.dataset.baseFontPx) || 184;
    let curPx = basePx;
    const allTexts = svg.querySelectorAll("text.candy-glyph");

    const applySize = (px) => {
      const scaleRatio = px / 184;
      allTexts.forEach((el) => {
        el.setAttribute("font-size", String(px));
      });
      const extrudeTexts = svg.querySelectorAll("text.candy-extrude-layer");
      extrudeTexts.forEach((el) => {
        const idx = Number(el.dataset.layerIdx) || 1;
        const dx = (idx * 0.62 * scaleRatio).toFixed(2);
        const dy = (idx * 1.55 * scaleRatio).toFixed(2);
        el.setAttribute("x", String((vw * 0.5 + Number(dx)).toFixed(2)));
        el.setAttribute("y", String((vh * 0.58 + Number(dy)).toFixed(2)));
      });
      const frontTexts = svg.querySelectorAll("text.candy-front-layer");
      frontTexts.forEach((el) => {
        el.setAttribute("x", String((vw * 0.5).toFixed(2)));
        el.setAttribute("y", String((vh * 0.58).toFixed(2)));
      });
    };

    applySize(curPx);
    for (let pass = 0; pass < 4; pass++) {
      let bbox;
      try {
        bbox = faceText.getBBox();
      } catch (_e) {
        break;
      }
      if (!bbox || bbox.width <= 1) break;
      const ratioW = bbox.width > maxW ? maxW / bbox.width : 1.0;
      const ratioH = bbox.height > maxH * 0.72 ? (maxH * 0.72) / bbox.height : 1.0;
      const ratio = Math.min(ratioW, ratioH);
      if (ratio >= 0.995) break;
      curPx = Math.max(48, Math.floor(curPx * ratio * 0.98));
      applySize(curPx);
    }

    // Vertically center the true rendered glyph bounding box (including stacked diacritics)
    let bbox;
    try {
      bbox = faceText.getBBox();
    } catch (_e) {
      return;
    }
    const targetCenterY = vh * 0.52;
    const currentCenterY = bbox.y + bbox.height * 0.5;
    const shiftY = targetCenterY - currentCenterY;
    const candyStage = svg.querySelector("#candyStageGroup");
    if (candyStage) {
      candyStage.dataset.baseShiftY = String(shiftY.toFixed(2));
      candyStage.setAttribute("transform", `translate(0, ${shiftY.toFixed(2)})`);
    }

    // Position the top glossy white specular crescent tightly across upper 46% of glyphs
    const crescentEllipse = svg.querySelector("#candyCrescentEllipse");
    if (crescentEllipse) {
      crescentEllipse.setAttribute("cx", String((bbox.x + bbox.width * 0.5).toFixed(2)));
      crescentEllipse.setAttribute("cy", String((bbox.y + bbox.height * 0.12).toFixed(2)));
      crescentEllipse.setAttribute("rx", String((bbox.width * 0.74).toFixed(2)));
      crescentEllipse.setAttribute("ry", String((bbox.height * 0.42).toFixed(2)));
    }
    const crescentRect = svg.querySelector("#candyCrescentRect");
    if (crescentRect) {
      crescentRect.setAttribute("x", String((bbox.x - 40).toFixed(2)));
      crescentRect.setAttribute("y", String((bbox.y - 30).toFixed(2)));
      crescentRect.setAttribute("width", String((bbox.width + 80).toFixed(2)));
      crescentRect.setAttribute("height", String((bbox.height + 60).toFixed(2)));
    }

    // Store geometry for deterministic sweep bar & perched icon anchor
    rootEl.dataset.candyBboxX = String(bbox.x.toFixed(2));
    rootEl.dataset.candyBboxY = String(bbox.y.toFixed(2));
    rootEl.dataset.candyBboxW = String(bbox.width.toFixed(2));
    rootEl.dataset.candyBboxH = String(bbox.height.toFixed(2));

    // Anchor optional perched icon cleanly on tall glyph crown away from trailing diacritics
    const perchAnchor = svg.querySelector("#candyPerchedAnchor");
    if (perchAnchor) {
      const iconSize = Math.max(54, Math.min(106, curPx * 0.46));
      const anchorX = bbox.x + bbox.width * 0.455;
      const anchorY = bbox.y + bbox.height * 0.145;
      perchAnchor.dataset.anchorX = String(anchorX.toFixed(2));
      perchAnchor.dataset.anchorY = String(anchorY.toFixed(2));
      perchAnchor.dataset.iconSize = String(iconSize.toFixed(2));

      const aoShadow = svg.querySelector("#candyPerchedAo");
      if (aoShadow) {
        aoShadow.setAttribute("cx", String(anchorX.toFixed(2)));
        aoShadow.setAttribute("cy", String((anchorY + 4).toFixed(2)));
        aoShadow.setAttribute("rx", String((iconSize * 0.36).toFixed(2)));
        aoShadow.setAttribute("ry", String((iconSize * 0.11).toFixed(2)));
      }
      const perchFo = svg.querySelector("#candyPerchedIconBox");
      if (perchFo) {
        perchFo.setAttribute("x", String((-iconSize * 0.5).toFixed(2)));
        perchFo.setAttribute("y", String((-iconSize * 0.94).toFixed(2)));
        perchFo.setAttribute("width", String(iconSize.toFixed(2)));
        perchFo.setAttribute("height", String(iconSize.toFixed(2)));
      }
    }
  }

  function applyLuxuryFrame(rootEl, tSec, durationSec, isStill) {
    if (!rootEl) return;
    if (!rootEl.dataset.luxFitted) {
      fitLuxuryRoot(rootEl);
      rootEl.dataset.luxFitted = "1";
    }

    const shaderId = rootEl.dataset.shader || "";
    const dur = Math.max(0.4, Number(durationSec) || Number(rootEl.dataset.durationSec) || 2.4);
    const t = Math.max(0, Number(tSec) || 0);

    // Deterministic cinema entrance + gentle editorial drift + clean exit (video only)
    const enterP = isStill ? 1.0 : easeOutQuint(clamp01(t / 0.34));
    const exitStart = Math.max(dur - 0.24, 0.8);
    const exitP = isStill || dur < 1.0 ? 0.0 : clamp01((t - exitStart) / 0.24);
    const driftScale = isStill ? 1.0 : 1.0 + 0.016 * clamp01((t - 0.30) / Math.max(0.5, dur - 0.30));
    const scale = (0.93 + 0.07 * enterP) * driftScale * (1.0 - 0.03 * exitP);
    const translateY = (1.0 - enterP) * 18.0 - exitP * 10.0;
    const opacity = clamp01(enterP * (1.0 - exitP));

    if (shaderId === "candy_red_3d_bevel") {
      const svg = rootEl.querySelector("svg.lux-candy-svg");
      const stage = svg ? svg.querySelector("#candyStageGroup") : null;
      if (svg && stage) {
        const vw = Number(rootEl.dataset.width) || 1080;
        const vh = Number(rootEl.dataset.height) || 560;
        const baseShiftY = Number(stage.dataset.baseShiftY) || 0;
        const cx = vw * 0.5;
        const cy = vh * 0.5;
        stage.setAttribute(
          "transform",
          `translate(${cx.toFixed(2)}, ${(cy + translateY).toFixed(2)}) scale(${scale.toFixed(5)}) translate(${(-cx).toFixed(2)}, ${(baseShiftY - cy).toFixed(2)})`
        );
        svg.style.opacity = opacity.toFixed(4);

        const bx = Number(rootEl.dataset.candyBboxX) || 120;
        const by = Number(rootEl.dataset.candyBboxY) || 120;
        const bw = Number(rootEl.dataset.candyBboxW) || 720;
        const bh = Number(rootEl.dataset.candyBboxH) || 260;

        // Sweep bar moves smoothly across the glossy lacquer face
        const sweepU = isStill ? 0.48 : easeInOutCubic(clamp01((t - 0.18) / 1.45));
        const barW = Math.max(84, bw * 0.28);
        const barX = bx - barW * 1.4 + (bw + barW * 2.8) * sweepU;
        const sweepBar = svg.querySelector("#candySweepBar");
        if (sweepBar) {
          sweepBar.setAttribute("x", barX.toFixed(2));
          sweepBar.setAttribute("y", (by - 60).toFixed(2));
          sweepBar.setAttribute("width", barW.toFixed(2));
          sweepBar.setAttribute("height", (bh + 140).toFixed(2));
          sweepBar.setAttribute("transform", `skewX(-22)`);
        }

        // Dynamic specular point light for feSpecularLighting bevel glint
        const light = svg.querySelector("#candySpecLight");
        if (light) {
          const lx = bx + bw * (0.18 + 0.64 * sweepU);
          const ly = by - bh * 0.42;
          light.setAttribute("x", lx.toFixed(1));
          light.setAttribute("y", ly.toFixed(1));
        }

        // Optional perched icon deterministic +-2.5deg sinusoidal micro-float
        const perchAnchor = svg.querySelector("#candyPerchedAnchor");
        if (perchAnchor) {
          const ax = Number(perchAnchor.dataset.anchorX) || bx + bw * 0.78;
          const ay = Number(perchAnchor.dataset.anchorY) || by + bh * 0.2;
          const phase = isStill ? 0.85 : t * 2.55;
          const rotDeg = Math.sin(phase) * 2.5;
          const floatY = Math.sin(phase - 0.7) * 3.2;
          perchAnchor.setAttribute(
            "transform",
            `translate(${ax.toFixed(2)}, ${(ay + floatY).toFixed(2)}) rotate(${rotDeg.toFixed(3)})`
          );
          const aoShadow = svg.querySelector("#candyPerchedAo");
          if (aoShadow) {
            const aoOp = 0.62 - (floatY / 3.2) * 0.12;
            aoShadow.setAttribute("opacity", Math.max(0.35, Math.min(0.75, aoOp)).toFixed(3));
          }
        }
      }
      return;
    }

    const unit = rootEl.querySelector(".lux-unit");
    if (!unit) return;
    unit.style.transform = `translate3d(0, ${translateY.toFixed(2)}px, 0) scale(${scale.toFixed(5)})`;
    unit.style.opacity = opacity.toFixed(4);

    // Shader-specific specular sweep physics
    let sweepProgress;
    if (shaderId === "liquid_mercury_silver") {
      // Fast easeOutQuint mercury sweep
      sweepProgress = isStill ? 0.50 : easeOutQuint(clamp01((t - 0.14) / 1.08));
    } else if (shaderId === "crimson_velvet_sweep") {
      // Wide 126deg silver-white CC Light Sweep
      sweepProgress = isStill ? 0.50 : easeInOutCubic(clamp01((t - 0.16) / 1.34));
    } else {
      sweepProgress = isStill ? 0.50 : easeInOutCubic(clamp01((t - 0.20) / 1.38));
    }

    // Map 0..1 -> background-position X from 118% (left edge off) to -18% (right edge off)
    const sweepPosPct = 118 - sweepProgress * 136;
    const sweepEdgeFade = isStill
      ? 0.96
      : Math.sin(Math.PI * clamp01(sweepProgress)) * 0.92 + 0.12;
    unit.style.setProperty("--lux-sweep-pos", sweepPosPct.toFixed(2) + "%");
    unit.style.setProperty("--lux-sweep-opacity", Math.min(1, sweepEdgeFade).toFixed(3));

    // Champagne titanium italic serif accent staggered reveal
    const accentEl = unit.querySelector(".lux-champagne-accent-stack");
    if (accentEl) {
      const accP = isStill ? 1.0 : easeOutQuint(clamp01((t - 0.12) / 0.36));
      accentEl.style.opacity = accP.toFixed(4);
      accentEl.style.transform = `translate3d(${((1 - accP) * 14).toFixed(2)}px, ${(0.03 * 100).toFixed(1)}%, 0)`;
    }

    // Architectural teal ivory crisp white lead line staggered settle
    const leadEl = unit.querySelector(".lux-arch-lead");
    if (leadEl) {
      const leadP = isStill ? 1.0 : easeOutCubic(clamp01((t - 0.04) / 0.32));
      leadEl.style.opacity = leadP.toFixed(4);
      leadEl.style.transform = `translate3d(0, ${((1 - leadP) * 10).toFixed(2)}px, 0)`;
    }

    // Ruby silver script lockup deterministic left-to-right ink wipe reveal
    const scriptInk = unit.querySelector(".lux-ruby-script-ink");
    if (scriptInk) {
      const wipeP = isStill ? 1.0 : easeOutCubic(clamp01((t - 0.26) / 0.82));
      const rightPct = (1.0 - wipeP) * 108.0;
      scriptInk.style.setProperty("--lux-script-wipe-right", rightPct.toFixed(2) + "%");
      scriptInk.style.opacity = clamp01(wipeP * 2.2).toFixed(4);
    }
  }

  window.LuxuryTypoShaders = {
    SHADERS: [
      "horizon_gold_chrome",
      "frosted_ice_chrome",
      "crimson_velvet_sweep",
      "candy_red_3d_bevel",
      "champagne_titanium_gold",
      "liquid_mercury_silver",
      "architectural_teal_ivory",
      "ruby_silver_script_lockup",
    ],
    fitRoot: fitLuxuryRoot,
    fitAll: function () {
      document.querySelectorAll(".lux-root[data-shader]").forEach(fitLuxuryRoot);
    },
    applyRootFrame: applyLuxuryFrame,
    applyFrame: function (tSec, durationSec, isStill) {
      document.querySelectorAll(".lux-root[data-shader]").forEach((el) => {
        applyLuxuryFrame(el, tSec, durationSec, Boolean(isStill));
      });
    },
  };
})();
""".strip()


def get_luxury_typo_shader_css_and_js() -> tuple[str, str]:
    """
    Return `(css_str, js_str)` for embedding directly inside `web_plate_builder.py` (`kt27`)
    or any standalone HTML composition.
    """
    font_css = _build_local_font_face_css()
    core_css = _luxury_shader_core_css()
    combined_css = f"{font_css}\n\n{core_css}".strip()
    return combined_css, _luxury_shader_core_js()


def _lux_stack_html(text: str, extra_classes: str = "") -> str:
    """Build an alpha-safe 4-layer `.lux-stack` (`shadow`, `extrude`, `fill`, `sweep`)."""
    safe = _esc(text)
    cls = f"lux-stack {extra_classes}".strip()
    return (
        f'<span class="{cls}">'
        f'<span class="lux-layer lux-shadow" aria-hidden="true">{safe}</span>'
        f'<span class="lux-layer lux-extrude" aria-hidden="true">{safe}</span>'
        f'<span class="lux-layer lux-fill">{safe}</span>'
        f'<span class="lux-layer lux-sweep" aria-hidden="true">{safe}</span>'
        f"</span>"
    )


def _render_candy_red_svg_markup(
    hero_text: str,
    *,
    width: int,
    height: int,
    font_size_px: int,
    perched_svg: str = "",
) -> str:
    """
    Build the true 11-layer SVG 3D extrusion + `<feSpecularLighting>` liquid-glass bevel
    + top specular white crescent + animated `candySweepBar` + optional perched icon anchor.
    """
    safe = _esc(hero_text)
    cx = width * 0.5
    cy = height * 0.58
    scale_ratio = font_size_px / 184.0

    # 11 discrete 3D depth slices stepping dark burgundy -> bright candy ruby
    wall_palette = (
        "#3A0106",
        "#480209",
        "#56030C",
        "#65040F",
        "#740612",
        "#840815",
        "#940A19",
        "#A50C1D",
        "#B60F21",
        "#C61326",
        "#D5182B",
    )
    extrude_layers: list[str] = []
    for idx in range(11, 0, -1):
        color = wall_palette[11 - idx]
        dx = idx * 0.62 * scale_ratio
        dy = idx * 1.55 * scale_ratio
        flt = ' filter="url(#candyDropShadowFilter)"' if idx == 11 else ""
        extrude_layers.append(
            f'<text class="candy-glyph candy-extrude-layer" data-layer-idx="{idx}" '
            f'x="{cx + dx:.2f}" y="{cy + dy:.2f}" text-anchor="middle" '
            f'font-family="\'Be Vietnam Pro\', \'Montserrat\', sans-serif" font-weight="900" '
            f'font-size="{font_size_px}" letter-spacing="-0.02em" fill="{color}"{flt}>{safe}</text>'
        )
    extrude_svg = "\n      ".join(extrude_layers)

    perched_markup = ""
    perched_clean = (perched_svg or "").strip()
    if perched_clean:
        if perched_clean.startswith("data:"):
            inner_icon = (
                f'<img src="{html_lib.escape(perched_clean, quote=True)}" '
                f'style="width:100%;height:100%;object-fit:contain;display:block;'
                f'filter:drop-shadow(0 5px 10px rgba(24,0,4,0.55));" alt=""/>'
            )
        elif perched_clean.startswith("<svg"):
            inner_icon = (
                f'<div style="width:100%;height:100%;display:flex;align-items:center;'
                f'justify-content:center;filter:drop-shadow(0 5px 10px rgba(24,0,4,0.55));">'
                f"{perched_clean}</div>"
            )
        else:
            inner_icon = ""

        if inner_icon:
            perched_markup = f"""
      <ellipse id="candyPerchedAo" cx="{cx:.1f}" cy="{cy - 80:.1f}" rx="34" ry="10"
               fill="url(#candyAoGrad)" opacity="0.62"/>
      <g id="candyPerchedAnchor" transform="translate({cx:.1f}, {cy - 82:.1f})">
        <foreignObject id="candyPerchedIconBox" x="-44" y="-82" width="88" height="88" overflow="visible">
          <div xmlns="http://www.w3.org/1999/xhtml" style="width:100%;height:100%;">{inner_icon}</div>
        </foreignObject>
      </g>"""

    return f"""<svg class="lux-candy-svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="candyFaceGrad" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#FF7680"/>
      <stop offset="16%" stop-color="#F72534"/>
      <stop offset="48%" stop-color="#DF0E1E"/>
      <stop offset="82%" stop-color="#A80614"/>
      <stop offset="100%" stop-color="#840410"/>
    </linearGradient>

    <linearGradient id="candyRimGrad" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#FFF0F2"/>
      <stop offset="32%" stop-color="#FF7D87"/>
      <stop offset="72%" stop-color="#B90A1A"/>
      <stop offset="100%" stop-color="#FF9CA4"/>
    </linearGradient>

    <linearGradient id="candyCrescentGrad" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.88"/>
      <stop offset="38%" stop-color="#FFE6E9" stop-opacity="0.46"/>
      <stop offset="76%" stop-color="#FFFFFF" stop-opacity="0.10"/>
      <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0"/>
    </linearGradient>

    <linearGradient id="candySweepGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0"/>
      <stop offset="32%" stop-color="#FFE4E8" stop-opacity="0.28"/>
      <stop offset="50%" stop-color="#FFFFFF" stop-opacity="0.94"/>
      <stop offset="68%" stop-color="#FFE4E8" stop-opacity="0.28"/>
      <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0"/>
    </linearGradient>

    <radialGradient id="candyAoGrad" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#1E0104" stop-opacity="0.78"/>
      <stop offset="62%" stop-color="#2E0207" stop-opacity="0.34"/>
      <stop offset="100%" stop-color="#2E0207" stop-opacity="0"/>
    </radialGradient>

    <filter id="candyDropShadowFilter" x="-30%" y="-30%" width="160%" height="180%">
      <feDropShadow dx="2" dy="14" stdDeviation="12" flood-color="#0C0002" flood-opacity="0.78"/>
      <feDropShadow dx="0" dy="4" stdDeviation="18" flood-color="#E51224" flood-opacity="0.32"/>
    </filter>

    <filter id="candyBevelFilter" x="-20%" y="-20%" width="140%" height="140%" color-interpolation-filters="sRGB">
      <feGaussianBlur in="SourceAlpha" stdDeviation="3.4" result="alphaBlur"/>
      <feSpecularLighting in="alphaBlur" surfaceScale="7.5" specularConstant="1.15"
                          specularExponent="26" lighting-color="#FFF5F6" result="specRaw">
        <fePointLight id="candySpecLight" x="{cx:.1f}" y="{cy - 220:.1f}" z="240"/>
      </feSpecularLighting>
      <feComposite in="specRaw" in2="SourceAlpha" operator="in" result="specClipped"/>
      <feComposite in="SourceGraphic" in2="specClipped" operator="arithmetic"
                   k1="0" k2="1" k3="0.86" k4="0" result="beveledFace"/>
    </filter>

    <clipPath id="candyCrescentClip">
      <ellipse id="candyCrescentEllipse" cx="{cx:.1f}" cy="{cy - 80:.1f}" rx="340" ry="96"/>
    </clipPath>

    <mask id="candyTextMask">
      <rect x="0" y="0" width="{width}" height="{height}" fill="black"/>
      <text class="candy-glyph candy-front-layer" x="{cx:.2f}" y="{cy:.2f}" text-anchor="middle"
            font-family="'Be Vietnam Pro', 'Montserrat', sans-serif" font-weight="900"
            font-size="{font_size_px}" letter-spacing="-0.02em" fill="white">{safe}</text>
    </mask>
  </defs>

  <g id="candyStageGroup">
    <g id="candyExtrudeGroup">
      {extrude_svg}
    </g>

    <text id="candyFaceText" class="candy-glyph candy-front-layer" x="{cx:.2f}" y="{cy:.2f}" text-anchor="middle"
          font-family="'Be Vietnam Pro', 'Montserrat', sans-serif" font-weight="900"
          font-size="{font_size_px}" letter-spacing="-0.02em"
          fill="url(#candyFaceGrad)" filter="url(#candyBevelFilter)">{safe}</text>

    <text class="candy-glyph candy-front-layer" x="{cx:.2f}" y="{cy:.2f}" text-anchor="middle"
          font-family="'Be Vietnam Pro', 'Montserrat', sans-serif" font-weight="900"
          font-size="{font_size_px}" letter-spacing="-0.02em"
          fill="none" stroke="url(#candyRimGrad)" stroke-width="1.8" stroke-linejoin="round" opacity="0.68">{safe}</text>

    <g mask="url(#candyTextMask)">
      <g clip-path="url(#candyCrescentClip)">
        <rect id="candyCrescentRect" x="80" y="40" width="{width - 160}" height="{height - 80}"
              fill="url(#candyCrescentGrad)"/>
      </g>
      <rect id="candySweepBar" x="{cx - 70:.1f}" y="20" width="140" height="{height}"
            fill="url(#candySweepGrad)" opacity="0.88" transform="skewX(-22)"/>
    </g>
    {perched_markup}
  </g>
</svg>"""


def _build_shader_inner_markup(
    shader_id: str,
    hero_text: str,
    *,
    sub_text: str = "",
    script_text: str = "",
    variant: str = "default",
    font_size_px: int = 164,
    width: int = 1080,
    height: int = 560,
    perched_svg: str = "",
) -> str:
    """Generate the inner DOM fragment for a given shader."""
    hero_nfc = _nfc(hero_text)
    sub_nfc = _nfc(sub_text)
    script_nfc = _nfc(script_text)

    if shader_id == "candy_red_3d_bevel":
        return _render_candy_red_svg_markup(
            hero_nfc,
            width=width,
            height=height,
            font_size_px=font_size_px,
            perched_svg=perched_svg,
        )

    if shader_id == "champagne_titanium_gold":
        accent = script_nfc or sub_nfc
        if accent:
            return (
                '<div class="lux-unit">'
                '<div class="lux-champagne-row">'
                f"{_lux_stack_html(hero_nfc)}"
                f"{_lux_stack_html(accent, extra_classes='lux-champagne-accent-stack')}"
                "</div>"
                "</div>"
            )
        return f'<div class="lux-unit">{_lux_stack_html(hero_nfc)}</div>'

    if shader_id == "architectural_teal_ivory":
        lead = sub_nfc or script_nfc
        lead_html = f'<div class="lux-arch-lead">{_esc(lead)}</div>' if lead else ""
        return (
            '<div class="lux-unit">'
            '<div class="lux-arch-column">'
            f"{lead_html}"
            f"{_lux_stack_html(hero_nfc)}"
            "</div>"
            "</div>"
        )

    if shader_id == "ruby_silver_script_lockup":
        backing = hero_nfc
        overlay_script = script_nfc or sub_nfc
        if not overlay_script and " / " in backing:
            parts = [p.strip() for p in backing.split(" / ", 1)]
            backing, overlay_script = parts[0], parts[1]
        script_html = (
            '<div class="lux-ruby-script-wrap">'
            f'<span class="lux-ruby-script-ink">{_esc(overlay_script)}</span>'
            "</div>"
            if overlay_script
            else ""
        )
        return (
            '<div class="lux-unit">'
            '<div class="lux-ruby-lockup">'
            f"{_lux_stack_html(backing)}"
            f"{script_html}"
            "</div>"
            "</div>"
        )

    # horizon_gold_chrome, frosted_ice_chrome, crimson_velvet_sweep, liquid_mercury_silver
    return f'<div class="lux-unit">{_lux_stack_html(hero_nfc)}</div>'


def _preview_background_css(bg_preview: str) -> str:
    """
    Optional non-transparent preview backdrop (strictly transparent when `bg_preview == ""`).
    """
    bg = (bg_preview or "").strip()
    if not bg:
        return "background: transparent;"
    if bg in ("studio", "checker", "architectural"):
        return (
            "background-color: #090B10;"
            "background-image: "
            "radial-gradient(ellipse 74% 66% at 50% 48%, rgba(44, 54, 74, 0.42) 0%, rgba(12, 15, 22, 0.88) 68%, rgba(7, 8, 12, 1) 100%), "
            "linear-gradient(45deg, rgba(255,255,255,0.028) 25%, transparent 25%), "
            "linear-gradient(-45deg, rgba(255,255,255,0.028) 25%, transparent 25%), "
            "linear-gradient(45deg, transparent 75%, rgba(255,255,255,0.028) 75%), "
            "linear-gradient(-45deg, transparent 75%, rgba(255,255,255,0.028) 75%);"
            "background-size: 100% 100%, 28px 28px, 28px 28px, 28px 28px, 28px 28px;"
            "background-position: 0 0, 0 0, 0 14px, 14px -14px, -14px 0;"
        )
    return f"background: {bg};"


def build_luxury_typo_html(
    shader_id: str,
    hero_text: str,
    *,
    sub_text: str = "",
    script_text: str = "",
    variant: str = "default",
    font_size_px: int = 164,
    width: int = 1080,
    height: int = 560,
    duration_sec: float = 2.4,
    perched_svg: str = "",
    perched_data_uri: str = "",
    bg_preview: str = "",
) -> str:
    """
    Build a complete, self-contained, alpha-safe HTML5 document for one of the 8 luxury
    Vietnamese metallic / 3D glossy typography shaders with deterministic `window.__setFrame`.
    """
    sid = str(shader_id or "").strip().lower()
    if sid not in SHADER_META:
        raise ValueError(
            f"Unknown shader_id {shader_id!r}. Valid shaders: {', '.join(LUXURY_TYPO_SHADERS)}"
        )

    var_clean = str(variant or "default").strip().lower()
    if sid == "champagne_titanium_gold" and var_clean not in ("default", "champagne_left", "titanium_split"):
        var_clean = "default"

    perched_payload = (perched_svg or perched_data_uri or "").strip()
    css_str, js_str = get_luxury_typo_shader_css_and_js()
    inner_html = _build_shader_inner_markup(
        sid,
        hero_text,
        sub_text=sub_text,
        script_text=script_text,
        variant=var_clean,
        font_size_px=int(font_size_px),
        width=int(width),
        height=int(height),
        perched_svg=perched_payload,
    )
    bg_css = _preview_background_css(bg_preview)
    variant_cls = f"lux-variant-{var_clean}" if var_clean else "lux-variant-default"

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width={int(width)}, initial-scale=1.0"/>
<title>{_esc(SHADER_META[sid]['display_name'])} — {_esc(hero_text)}</title>
<style>
* {{
  box-sizing: border-box;
  margin: 0;
  padding: 0;
}}
html, body {{
  width: {int(width)}px;
  height: {int(height)}px;
  overflow: hidden;
  {bg_css}
}}
{css_str}
</style>
</head>
<body>
  <div id="luxRoot"
       class="lux-root lux-shader-{sid} {variant_cls}"
       data-shader="{sid}"
       data-variant="{var_clean}"
       data-width="{int(width)}"
       data-height="{int(height)}"
       data-base-font-px="{int(font_size_px)}"
       data-duration-sec="{float(duration_sec):.3f}">
    {inner_html}
  </div>
<script>
{js_str}

(function () {{
  const root = document.getElementById("luxRoot");
  const defaultDuration = {float(duration_sec):.3f};

  function ensureReadyAndRender(frameIdx, totalFrames, fps) {{
    const safeFps = Math.max(1, Number(fps) || 60);
    const tot = Math.max(1, Number(totalFrames) || 1);
    const idx = Math.max(0, Number(frameIdx) || 0);
    const isStill = tot <= 1;
    const tSec = isStill ? defaultDuration * 0.48 : idx / safeFps;
    window.LuxuryTypoShaders.applyRootFrame(root, tSec, defaultDuration, isStill);
  }}

  window.__setFrame = async function (frameIdx, totalFrames, fps) {{
    if (document.fonts && document.fonts.ready) {{
      await document.fonts.ready;
    }}
    ensureReadyAndRender(frameIdx, totalFrames, fps);
  }};

  if (document.fonts && document.fonts.ready) {{
    document.fonts.ready.then(() => {{
      window.LuxuryTypoShaders.fitRoot(root);
      ensureReadyAndRender(0, 1, 60);
    }});
  }} else {{
    window.LuxuryTypoShaders.fitRoot(root);
    ensureReadyAndRender(0, 1, 60);
  }}
}})();
</script>
</body>
</html>
"""


def _resolve_plate_engine() -> Path:
    """Resolve `web_cinema_plate_engine.mjs` strictly via relative path next to this module."""
    engine = Path(__file__).resolve().parent / "web_cinema_plate_engine.mjs"
    if not engine.is_file():
        raise FileNotFoundError(f"web_cinema_plate_engine.mjs not found at {engine}")
    return engine


def render_luxury_typo_shader_mov(
    shader_id: str,
    hero_text: str,
    out_mov: str | Path,
    *,
    sub_text: str = "",
    script_text: str = "",
    variant: str = "default",
    font_size_px: int = 164,
    width: int = 1080,
    height: int = 560,
    duration_sec: float = 2.4,
    fps: int = 60,
    scale: float = 1.5,
    alpha_codec: str = "qtrle",
    perched_svg: str = "",
    perched_data_uri: str = "",
    bg_preview: str = "",
    quiet: bool = False,
) -> Path:
    """
    Render a 60fps transparent RGBA `.mov` (`qtrle` `argb` or `prores4444` `yuva444p10le`)
    by invoking `web_cinema_plate_engine.mjs` directly via relative module path.
    """
    engine = _resolve_plate_engine()
    out_path = Path(out_mov).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    html_doc = build_luxury_typo_html(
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

    with tempfile.TemporaryDirectory(prefix="lux_typo_mov_") as tmp_dir:
        html_path = Path(tmp_dir) / f"{shader_id}.html"
        html_path.write_text(html_doc, encoding="utf-8")

        cmd = [
            "node",
            str(engine),
            "--html",
            str(html_path),
            "--out",
            str(out_path),
            "--mode",
            "mov",
            "--width",
            str(int(width)),
            "--height",
            str(int(height)),
            "--scale",
            str(float(scale)),
            "--fps",
            str(int(fps)),
            "--duration",
            f"{float(duration_sec):.3f}",
            "--alpha-codec",
            str(alpha_codec),
        ]
        if quiet:
            cmd.append("--quiet")

        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
                                  timeout=RENDER_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"web_cinema_plate_engine.mjs timed out after {RENDER_TIMEOUT_S} s") from None
        if proc.returncode != 0:
            raise RuntimeError(
                f"web_cinema_plate_engine.mjs failed (rc={proc.returncode}):\n"
                f"STDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
            )

    return out_path


def render_showcase_sheet(
    out_jpg: str | Path,
    *,
    card_width: int = 1080,
    card_height: int = 560,
    scale: float = 2.0,
    concurrency: int = 4,
) -> Path:
    """
    Render all 8 Luxury Typography Shaders at `@2x` DPR mid-sweep frames in parallel via
    `web_cinema_plate_engine.mjs --batch-json`, composite into a crisp 4x2 studio showcase
    sheet JPEG, and strip all metadata cleanly via ffmpeg `-map_metadata -1`.
    """
    from PIL import Image, ImageDraw, ImageFont

    engine = _resolve_plate_engine()
    out_path = Path(out_jpg).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    showcase_specs: list[dict[str, Any]] = [
        {
            "shader_id": "horizon_gold_chrome",
            "hero_text": "Thích",
            "font_size_px": 196,
            "caption": "01 · HORIZON GOLD CHROME · Crop 02 (53% Obsidian/Platinum/Champagne + Gold Flare)",
        },
        {
            "shader_id": "frosted_ice_chrome",
            "hero_text": "Rồi Nghĩ",
            "font_size_px": 176,
            "caption": "02 · FROSTED ICE CHROME · Crop 04 (Navy-Slate -> Ice Silver · 0.36em NFC Safe)",
        },
        {
            "shader_id": "crimson_velvet_sweep",
            "hero_text": "MUA NHÀ",
            "font_size_px": 170,
            "caption": "03 · CRIMSON VELVET SWEEP · Crop 01 (#E51919->#8E0910 + 126deg CC Light Sweep)",
        },
        {
            "shader_id": "candy_red_3d_bevel",
            "hero_text": "Chờ",
            "font_size_px": 205,
            "perched_svg": DEFAULT_PERCHED_WAIT_ICON_SVG,
            "caption": "04 · CANDY RED 3D BEVEL · Crop 06 (11-Layer SVG 3D + feSpecularLighting + Perched Icon)",
        },
        {
            "shader_id": "champagne_titanium_gold",
            "hero_text": "THIẾU",
            "sub_text": "Nhất",
            "variant": "titanium_split",
            "font_size_px": 168,
            "caption": "05 · CHAMPAGNE TITANIUM GOLD · Crop 08/12 (CNC Brushed Grain + Italic Serif Accent)",
        },
        {
            "shader_id": "liquid_mercury_silver",
            "hero_text": "Sẵn sàng hơn",
            "font_size_px": 146,
            "caption": "06 · LIQUID MERCURY SILVER · Crop 01/08 (48%-54% Mirror Horizon + easeOutQuint Sweep)",
        },
        {
            "shader_id": "architectural_teal_ivory",
            "hero_text": "NHÀ",
            "sub_text": "Rất nhiều",
            "font_size_px": 178,
            "caption": "07 · ARCHITECTURAL TEAL IVORY · Crop 09 (#0D535B->#2A9D9E->#FFFDF7 + White Lead)",
        },
        {
            "shader_id": "ruby_silver_script_lockup",
            "hero_text": "Khác nhau",
            "script_text": "Hoàn toàn",
            "font_size_px": 152,
            "caption": "08 · RUBY SILVER SCRIPT LOCKUP · Crop 11 (Platinum/Ruby + -3.5deg Dancing Script Wipe)",
        },
    ]

    with tempfile.TemporaryDirectory(prefix="lux_typo_showcase_") as tmp_dir:
        tmp_root = Path(tmp_dir)
        jobs: list[dict[str, Any]] = []
        png_paths: list[Path] = []

        for idx, spec in enumerate(showcase_specs):
            sid = spec["shader_id"]
            html_doc = build_luxury_typo_html(
                sid,
                spec["hero_text"],
                sub_text=spec.get("sub_text", ""),
                script_text=spec.get("script_text", ""),
                variant=spec.get("variant", "default"),
                font_size_px=spec.get("font_size_px", 164),
                width=card_width,
                height=card_height,
                duration_sec=2.4,
                perched_svg=spec.get("perched_svg", ""),
                bg_preview="studio",
            )
            html_file = tmp_root / f"{idx:02d}_{sid}.html"
            png_file = tmp_root / f"{idx:02d}_{sid}.png"
            html_file.write_text(html_doc, encoding="utf-8")
            png_paths.append(png_file)
            jobs.append(
                {
                    "html": str(html_file),
                    "out": str(png_file),
                    "mode": "still",
                    "width": card_width,
                    "height": card_height,
                    "scale": scale,
                    "downscaleToLogical": False,
                    "frames": 1,
                }
            )

        batch_path = tmp_root / "batch.json"
        batch_path.write_text(
            json.dumps({"concurrency": concurrency, "jobs": jobs}, indent=2),
            encoding="utf-8",
        )

        try:
            proc = subprocess.run(
                ["node", str(engine), "--batch-json", str(batch_path), "--concurrency", str(concurrency)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
                timeout=RENDER_TIMEOUT_S,
            )
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"Showcase batch render timed out after {RENDER_TIMEOUT_S} s") from None
        if proc.returncode != 0:
            raise RuntimeError(
                f"Showcase batch render failed (rc={proc.returncode}):\n"
                f"STDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
            )

        # Composite 4 columns x 2 rows high-resolution contact sheet
        cols, rows = 4, 2
        tile_w, tile_h = 840, 436
        pad = 26
        header_h = 92
        footer_h = 46
        sheet_w = pad + cols * (tile_w + pad)
        sheet_h = header_h + rows * (tile_h + footer_h + pad) + pad

        sheet = Image.new("RGB", (sheet_w, sheet_h), (8, 10, 15))
        draw = ImageDraw.Draw(sheet)

        title_font_path = _discover_font_file(["BeVietnamPro-Bold.ttf", "Inter[opsz,wght].ttf"])
        mono_font_path = _discover_font_file(["BeVietnamPro-Light.ttf", "Inter[opsz,wght].ttf"])
        if title_font_path:
            title_font = ImageFont.truetype(str(title_font_path), 34)
            sub_font = ImageFont.truetype(str(title_font_path), 19)
            label_font = ImageFont.truetype(str(mono_font_path or title_font_path), 17)
        else:
            title_font = ImageFont.load_default()
            sub_font = ImageFont.load_default()
            label_font = ImageFont.load_default()

        draw.text(
            (pad, 22),
            "v8.3.0 LUXURY VIETNAMESE METALLIC & 3D GLOSSY TYPOGRAPHY SHADERS (8/8 @2x DPR)",
            fill=(244, 236, 214),
            font=title_font,
        )
        draw.text(
            (pad, 62),
            "Alpha-Safe .lux-stack Isolation  |  134/134 NFC Diacritics (Ế Ồ Ờ Ĩ Ẵ Ơ)  |  Deterministic window.__setFrame  |  Zero CSS @keyframes",
            fill=(152, 166, 188),
            font=sub_font,
        )

        for idx, (spec, png_file) in enumerate(zip(showcase_specs, png_paths)):
            col = idx % cols
            row = idx // cols
            x0 = pad + col * (tile_w + pad)
            y0 = header_h + row * (tile_h + footer_h + pad)

            card_img = Image.open(png_file).convert("RGB")
            card_resized = card_img.resize((tile_w, tile_h), Image.Resampling.LANCZOS)
            sheet.paste(card_resized, (x0, y0))

            # Hairline architectural card border
            draw.rectangle(
                [x0, y0, x0 + tile_w - 1, y0 + tile_h + footer_h - 1],
                outline=(48, 56, 72),
                width=2,
            )
            draw.rectangle(
                [x0 + 1, y0 + tile_h, x0 + tile_w - 2, y0 + tile_h + footer_h - 2],
                fill=(14, 17, 24),
            )
            draw.text(
                (x0 + 14, y0 + tile_h + 13),
                _nfc(spec["caption"]),
                fill=(224, 230, 242),
                font=label_font,
            )

        raw_jpg = tmp_root / "showcase_raw.jpg"
        sheet.save(raw_jpg, format="JPEG", quality=95, subsampling=0)

        # Strip all EXIF/JFIF/comment metadata cleanly with ffmpeg
        try:
            strip_proc = subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-loglevel",
                    "error",
                    "-i",
                    str(raw_jpg),
                    "-map_metadata",
                    "-1",
                    "-q:v",
                    "2",
                    str(out_path),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
                timeout=PROBE_TIMEOUT_S,
            )
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"ffmpeg metadata strip timed out after {PROBE_TIMEOUT_S} s for {raw_jpg}") from None
        if strip_proc.returncode != 0:
            raise RuntimeError(f"ffmpeg metadata strip failed: {strip_proc.stderr}")

    return out_path


def run_self_test() -> dict[str, Any]:
    """
    Verify all 8 shaders, NFC Vietnamese diacritics, CSS/JS export integrity,
    zero CSS @keyframes / transition, and zero hardcoded user paths.
    """
    assert len(LUXURY_TYPO_SHADERS) == 8, f"Expected 8 shaders, got {len(LUXURY_TYPO_SHADERS)}"
    assert set(LUXURY_TYPO_SHADERS) == set(SHADER_META.keys()), "SHADER_META mismatch"

    css_str, js_str = get_luxury_typo_shader_css_and_js()
    assert "@keyframes" not in css_str, "Forbidden @keyframes detected in CSS!"
    assert "transition:" not in css_str, "Forbidden CSS transition detected!"
    assert "window.LuxuryTypoShaders" in js_str, "Missing LuxuryTypoShaders export in JS!"

    # Verify zero hardcoded /home/<user> paths in this module source
    src_text = Path(__file__).resolve().read_text(encoding="utf-8")
    forbidden_marker = "/home/" + "thanh"
    assert forbidden_marker not in src_text, "Hardcoded user home path found in source!"

    # Verify all 8 shaders generate valid NFC HTML containing window.__setFrame
    diacritic_samples = {
        "horizon_gold_chrome": ("Thích", "", ""),
        "frosted_ice_chrome": ("Rồi Nghĩ", "", ""),
        "crimson_velvet_sweep": ("MUA NHÀ", "", ""),
        "candy_red_3d_bevel": ("Chờ", "", ""),
        "champagne_titanium_gold": ("THIẾU", "Nhất", ""),
        "liquid_mercury_silver": ("Sẵn sàng hơn", "", ""),
        "architectural_teal_ivory": ("NHÀ", "Rất nhiều", ""),
        "ruby_silver_script_lockup": ("Khác nhau", "", "Hoàn toàn"),
    }

    # Test NFD -> NFC normalization explicitly (e.g. decomposed "Chờ" & "THIẾU")
    nfd_test = unicodedata.normalize("NFD", "THIẾU Rồi Nghĩ Chờ Sẵn")
    assert _nfc(nfd_test) == unicodedata.normalize("NFC", "THIẾU Rồi Nghĩ Chờ Sẵn")

    sizes: dict[str, int] = {}
    for sid in LUXURY_TYPO_SHADERS:
        hero, sub, script = diacritic_samples[sid]
        doc = build_luxury_typo_html(
            sid,
            unicodedata.normalize("NFD", hero),
            sub_text=unicodedata.normalize("NFD", sub),
            script_text=unicodedata.normalize("NFD", script),
            variant="titanium_split" if sid == "champagne_titanium_gold" else "default",
            perched_svg=DEFAULT_PERCHED_WAIT_ICON_SVG if sid == "candy_red_3d_bevel" else "",
        )
        assert "window.__setFrame" in doc, f"Missing __setFrame in {sid}"
        assert "@keyframes" not in doc, f"@keyframes leaked into {sid}"
        assert unicodedata.normalize("NFC", hero) in doc, f"NFC text missing in {sid}"
        if sid == "candy_red_3d_bevel":
            assert "feSpecularLighting" in doc and "candySweepBar" in doc and "candyPerchedAnchor" in doc
            assert doc.count('data-layer-idx="') == 11, "Expected 11 3D extrusion layers"
        else:
            assert "lux-shadow" in doc and "lux-extrude" in doc and "lux-fill" in doc and "lux-sweep" in doc
        sizes[sid] = len(doc)

    return {
        "ok": True,
        "shader_count": len(LUXURY_TYPO_SHADERS),
        "shaders": list(LUXURY_TYPO_SHADERS),
        "css_bytes": len(css_str),
        "js_bytes": len(js_str),
        "html_sizes": sizes,
        "engine_path": str(_resolve_plate_engine()),
    }


def _build_cli() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="v11.0.0 Luxury Vietnamese Metallic & 3D Glossy Typography Shader Library"
    )
    parser.add_argument("--self-test", action="store_true", help="Run full shader library self-test")
    parser.add_argument(
        "--render-showcase",
        metavar="OUT_JPG",
        help="Render 4x2 @2x DPR visual proof showcase sheet of all 8 shaders",
    )
    parser.add_argument(
        "--render-mov",
        metavar="OUT_MOV",
        help="Render a single shader alpha MOV clip (requires --shader and --text)",
    )
    parser.add_argument("--shader", default="candy_red_3d_bevel", choices=LUXURY_TYPO_SHADERS)
    parser.add_argument("--text", default="Chờ")
    parser.add_argument("--sub-text", default="")
    parser.add_argument("--script-text", default="")
    parser.add_argument("--variant", default="default")
    parser.add_argument("--font-size", type=int, default=184)
    parser.add_argument("--width", type=int, default=1080)
    parser.add_argument("--height", type=int, default=560)
    parser.add_argument("--duration", type=float, default=2.4)
    parser.add_argument("--fps", type=int, default=60)
    parser.add_argument("--scale", type=float, default=1.5)
    parser.add_argument("--alpha-codec", default="qtrle", choices=("qtrle", "prores4444"))
    parser.add_argument("--with-perched-icon", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_cli().parse_args(argv)
    ran = False

    if args.self_test:
        res = run_self_test()
        print(json.dumps(res, ensure_ascii=False, indent=2))
        ran = True

    if args.render_showcase:
        out_jpg = render_showcase_sheet(args.render_showcase)
        print(f"[luxury_typo_3d_shaders] Showcase rendered -> {out_jpg}")
        ran = True

    if args.render_mov:
        perched = DEFAULT_PERCHED_WAIT_ICON_SVG if args.with_perched_icon else ""
        out_mov = render_luxury_typo_shader_mov(
            args.shader,
            args.text,
            args.render_mov,
            sub_text=args.sub_text,
            script_text=args.script_text,
            variant=args.variant,
            font_size_px=args.font_size,
            width=args.width,
            height=args.height,
            duration_sec=args.duration,
            fps=args.fps,
            scale=args.scale,
            alpha_codec=args.alpha_codec,
            perched_svg=perched,
        )
        print(f"[luxury_typo_3d_shaders] Alpha MOV rendered -> {out_mov}")
        ran = True

    if not ran:
        _build_cli().print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
