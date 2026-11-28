# Reference 22 — `v8.3.0` Luxury Vietnamese 3D Typography Shaders (`kt27`) & Volumetric 3D Icon Library (`kt28`)

> **Modules:** `scripts/luxury_typo_3d_shaders.py` (`8` Shaders) · `scripts/assets_3d_icon_library.py` (`10` Volumetric 3D Assets) · `scripts/tools/web_plate_builder.py` (`kt27` & `kt28`, total `28` kinetic templates `kt01..kt28`)  
> **Catalog:** `presets/luxury_typo_and_3d_assets_catalog.json`  
> **Rendering Engine:** `scripts/web_cinema_plate_engine.mjs` (`@2x` DPR, `60fps`, deterministic `window.__setFrame(frameIdx, totalFrames, fps)`, transparent RGBA `qtrle` `argb` or `prores4444` `yuva444p10le`, 100% offline, `0` CSS `@keyframes`, `0` hardcoded paths).

---

## 1. Architecture & Optical Standards

1. **Alpha-Safe 4-Layer `.lux-stack` Isolation (`luxury_typo_3d_shaders.py`):**
   - Never combine `text-shadow` and `background-clip: text` on the same DOM node (causes Chromium alpha-clip halos). Every CSS metallic shader isolates 4 stacked `grid-area: 1 / 1` planes (`lux-shadow` → `lux-extrude` → `lux-fill` → `lux-sweep`) inside `isolation: isolate` with `0.34em–0.36em` vertical padding so tall stacked Vietnamese NFC diacritics (`Ế`, `Ồ`, `Ờ`, `Ĩ`, `Ẵ`, `Ở`) never clip.
   - `candy_red_3d_bevel` switches to a native 11-layer SVG 3D extrusion (`data-layer-idx="1..11"`) + `<feSpecularLighting>` liquid-glass bevel + white specular crescent + moving `candySweepBar` + perched miniature hourglass icon anchor (`candyPerchedAnchor`).
2. **3-Point Studio Lighting Rig (`assets_3d_icon_library.py`):**
   - All 10 procedural 3D assets obey a consistent optical rig: **Key Light `315°` warm-white softbox**, **Fill Light `135°` cool slate lift**, **Rim/Edge CNC specular kick**, and **Contact Ambient Occlusion**.
   - Zero raw Unicode emoji, zero external CDN URLs, zero CSS `transition:` or `@keyframes`.

---

## 2. The 8 Luxury Vietnamese Metallic & 3D Glossy Shaders (`kt27_luxury_metallic_3d_hero`)

Default canvas: **`1080×560`**, `SIL_LUXURY_METALLIC_3D`, `z_plane="behind_subject"` (`V2`) or `"front"` (`V6`).

| # | `shader_id` | Optical Signature | Recommended Lane | Best Narrative Beat |
|---|---|---|---|---|
| 1 | `horizon_gold_chrome` | Dual-axis Obsidian → Platinum → Champagne `53%` horizon + warm gold right flare | `V2` (`behind_subject`) | Desire / prestige emotional hooks (`"Thích"`) |
| 2 | `frosted_ice_chrome` | Deep navy-slate sweeping sharply to frosted ice-silver top (`0.36em` NFC safe) | `V2` (`behind_subject`) | Calm realization / analytical pivots (`"Rồi Nghĩ"`) |
| 3 | `crimson_velvet_sweep` | Vivid crimson `#E51919 -> #8E0910` + wide `126°` silver-white CC Light Sweep + red bloom | `V6` (`front`) | High-stakes financial decisions (`"MUA NHÀ"`) |
| 4 | `candy_red_3d_bevel` | 11-layer SVG 3D extrusion + `<feSpecularLighting>` + auto-perched `glossy_red_hourglass_3d` | `V6` (`front`) | Pause/warning punch-words (`"Chờ"`) |
| 5 | `champagne_titanium_gold` | Anisotropic CNC brushed champagne-gold & dark titanium (`champagne_left` / `titanium_split`) + Playfair italic accent (`sub_text`) | `V2` (`behind_subject`) | Luxury capability / scarcity headers (`"THIẾU Nhất"`) |
| 6 | `liquid_mercury_silver` | High-contrast chrome horizon band (`48%–54%`) + rapid `easeOutQuint` mercury sweep | `V6` (`front`) | Crisp confidence sub-headlines (`"Sẵn sàng hơn"`) |
| 7 | `architectural_teal_ivory` | Deep emerald-teal `#0D535B -> #2A9D9E` rising to ivory `#FFFDF7` + crisp white lead (`sub_text`) | `V2` (`behind_subject`) | Real-estate / architecture statements (`"Rất nhiều NHÀ"`) |
| 8 | `ruby_silver_script_lockup` | Platinum-silver to ruby chrome backing + `-3.5°` glowing `Dancing Script` ink-wipe (`script_text`) | `V6` (`front`) | Editorial contrast lockups (`"Khác nhau / Hoàn toàn"`) |

---

## 3. The 10 Volumetric 3D Assets & Icons (`kt28_3d_icon_showcase_callout`)

`kt28` automatically resolves each asset's exact native canvas from `ASSET_META[asset_id]` (or `1080×1920` for `isometric_villa_cube_3d` in `matrix_cascade` mode) when `width`/`height` are omitted.

| # | `asset_id` | Native Size | Modes / Variants | Recommended Lane | Hero Motion Physics |
|---|---|---|---|---|---|
| 1 | `neon_hand_house_key` | `540×540` | — | `V6` (`front`) | Trim-Paths draw-on (`0..0.55s`) + 3-phase damped pendulum swing |
| 2 | `gold_banknote_3d` | `600×400` | `mode="single"\|"cascade"` | `V3` (`behind_subject`) | CSS 3D `perspective:920px` 4-layer bullion + `ry`-coupled foil sheen |
| 3 | `glossy_red_hourglass_3d` | `480×560` | — | `V6` (`front`) | Falling sand stream (`0..2.2s`) + anticipation & `180°` `easeOutBack` flip |
| 4 | `metallic_house_icon_3d` | `256×256` | — | `V6` (`front`) | Recessed dark metallic socket + 3-layer CAD bevel + diagonal specular glint |
| 5 | `metallic_cash_stack_3d` | `256×256` | — | `V6` (`front`) | Matching socket + 3-layer staggered banknote unfold + dual `45°` razor glint |
| 6 | `chrome_handshake_3d` | `440×340` | — | `V6` (`front`) | 7-layer sculpted chrome clasp entrance + subtle `rotateY` float |
| 7 | `isometric_villa_cube_3d` | `360×380` (`1080×1920` matrix) | `mode="single"\|"matrix_cascade"` | `V3` (`behind_subject`) | `30°` isometric teal/gold villa + velocity-coupled vertical motion blur |
| 8 | `frosted_balance_scale_3d` | `440×320` | `variant="balanced_slate"\|"tilted_crimson"` | `V3` (`behind_subject`) | Frosted glass `feTurbulence` + gravity-locked pans (`0°` vs `+12.5°`) |
| 9 | `beveled_glass_clock_3d` | `420×420` | — | `V3` (`behind_subject`) | `135°/315°` chamfered bezel + accelerating time-lapse spin + 4 ghost trails |
| 10 | `extruded_3d_pillar_chart` | `640×560` | `left_label`, `right_label`, `pill_top`, `pill_bottom` | `V6` (`front`) | Zero-flicker steel→crimson 3D columns + parabolic pill flight + red `X` badge |

---

## 4. Premiere Pro ↔ FilmCraft `.fcproj` 3-Lane Z-Depth Placement (`V1..V7`)

```text
V7  [ Micro-Captions / Whisper Rail ]        <- Clean NFC lower captions (0 SFX)
V6  [ Foreground Hero & 3D Callouts ]        <- kt27 (front: candy_red/crimson/ruby) + kt28 (front icons/charts)
V5  [ Subject Foreground Matte (u2netp) ]    <- Decontaminated speaker + Directional Optical Light-Wrap
V4  [ Transition Light-Leaks / Film Burns ]  <- Screen/Add optical bridges
V3  [ Behind-Subject 3D Spatial Layer ]      <- kt28 (behind_subject: matrix_cascade, banknote cascade, clocks, scales)
V2  [ Behind-Subject Luxury Hero Typo ]      <- kt27 (behind_subject: horizon_gold, frosted_ice, champagne_titanium, teal_ivory)
V1  [ Graded A-Roll / B-Roll Baseplate ]     <- Kodak 2383 / Podcast Amber Studio Grade
```

**Premiere Pro Parity Tips:**
- Import `.mov` plates rendered with `alpha_codec="qtrle"` (`argb`, lossless & fast scrub) or `"prores4444"` (`yuva444p10le`, 10-bit broadcast). Both decode natively with straight alpha in Premiere Pro, After Effects, DaVinci Resolve, and FilmCraft `.fcproj`.
- Place `V2` / `V3` tracks **below** the `V5` matte track so the speaker naturally occludes metallic headlines and floating 3D objects; keep `V6` callouts strictly in flank/chest safe zones (`0%` face occlusion).

---

## 5. Batch Rendering via `render_kinetic_typo_batch`

```python
from pathlib import Path
import sys
sys.path.insert(0, "scripts/tools")
import web_plate_builder as wpb

results = wpb.render_kinetic_typo_batch(
    [
        {
            "template": "kt27_luxury_metallic_3d_hero",
            "out": "/tmp/v83_batch/01_cho_candy_red.mov",
            "duration_sec": 2.4,
            "fps": 60,
            "alpha_codec": "qtrle",
            "device_scale_factor": 1.5,
            "props": {
                "shader_id": "candy_red_3d_bevel",
                "hero_text": "Chờ",
                "z_plane": "front",
            },
        },
        {
            "template": "kt28_3d_icon_showcase_callout",
            "out": "/tmp/v83_batch/02_hourglass_3d.mov",
            "duration_sec": 3.0,
            "fps": 60,
            "alpha_codec": "qtrle",
            "device_scale_factor": 2.0,
            "props": {
                "asset_id": "glossy_red_hourglass_3d",
                "z_plane": "front",
            },
        },
    ],
    concurrency=4,
    alpha_codec="qtrle",
)
```

For standalone CLI rendering or visual contact sheets:
- `python3 scripts/luxury_typo_3d_shaders.py --self-test` / `--render-showcase out.jpg`
- `python3 scripts/assets_3d_icon_library.py --self-test` / `--smoke-showcase out.jpg`
