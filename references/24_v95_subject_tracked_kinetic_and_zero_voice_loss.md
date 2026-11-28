# Reference 24 — `v9.5.0` Subject-Tracked Motion Text, 3-Granularity Kinetic Typography (`kt29..kt34`), 18 Cross-Industry 3D Icons & Zero-Voice-Loss Guarantee

> **Core New Modules (`v9.5.0`):**
> - `scripts/subject_motion_tracker.py` — OpenCV 5.0 Native 3-Mode Spatial Tracker (`YuNet ONNX` + `PyrLK` + Critically-Damped Spring -> `motion_track.json` + FilmCraft v17 `Vec2 Bezier` keyframes)
> - `scripts/kinetic_motion_v95.py` — 6 Subject-Tracked, 3-Granularity `60fps @2x` RGBA Templates (`kt29..kt34`, total `34` templates `kt01..kt34`)
> - `scripts/font_vietnamese_guard.py` — Pure-Python `134/134` Vietnamese NFC binary SFNT `cmap` verifier & dynamic offline `@font-face` resolver
> - `scripts/assets_3d_icon_library.py` — Expanded `10 -> 18` Volumetric 3D Assets (`ASSETS_3D_CATALOG_V95`) + `match_semantic_3d_asset()` across all 10 non-SaaS industries
> - `scripts/run_director.sh` — 1-Command Portable Runner for both **Antigravity** and **Claude Code** (`~/.claude/skills/pro-filmcraft-director`)
> - `scripts/vendor/fc_build_fast.py` & `data/yunet.onnx` — 100% self-contained `.fcproj` builder & neural face tracker (zero external skill dependency)

---

## 1. The 4 Reference Channels Distilled into `v9.5.0`

| Reference Channel | Key Visual & Pacing Mechanics Distilled | Implemented In `v9.5.0` |
|---|---|---|
| **`@tng.vinhomes8`** | 3-mode subject-tracked text (`bg_planar` wall-pinned, `head_spring` parallax follow, `hand_flank_anchors` beside shoulders/hands), 3D map pins/amenity badges/search bars, neon-rim B-roll Polaroid cards beside walking speaker | `subject_motion_tracker.py`, `assets_3d_icon_library.py` (`#11..#15`), `scene_graph_compiler.py` (`V2` PiP + `V6` 3D flank) |
| **`@vuotaiai`** | Curved SVG `<textPath>` crown arc text over head, split-depth glowing 3D halo ring (`back` behind matte + `front` over matte), framed PiP chapter cards with HUD tags, glowing horizontal bar-race infographics, `100%` uncut speech (`267–280 WPM`) | `kt29_curved_crown_arc_and_split_halo`, `kt33_framed_pip_chapter_and_bar_race`, `styles/vuotaiai_kinetic_hud.dna.json`, `auto_roughcut_vi.py` `strict_silence_only` |
| **`@xuanart.visual`** | Chromatic flash-ignition word stagger, crimson tile-stamp cascade -> defocus punchline, kinetic kerning collapse, **5-layer 45°-specular Liquid-Glass callout pills** with 14% feathered wipe, 3×3 tile unmask / square aperture HUD / cream gallery mat | `kt30`, `kt31`, `kt32`, `kt34_shape_mask_transitions`, `styles/xuanart_motion_glass.dna.json` |
| **`@__dviet`** (DELTA) | 3D cylindrical rotating crown ring, NFC grapheme live-caret typewriter with `[ ] • rec` viewfinder brackets, 4×3 Bento word-ignition matrix, steep curved arc + tilted punchline | `kt31_grapheme_caret_and_kerning_collapse`, `kt32_liquid_glass_pill_and_bento_matrix` |

---

## 2. Zero-Voice-Loss & Full-Sentence Dual-Layer Guarantee

1. **Strict Silence-Only Rough-Cut (`--roughcut-mode strict_silence_only`, default):**
   - **Auto-Passthrough Pre-Check:** Pre-cut dense videos (`leading_silence < 0.25s`, `trailing_silence < 0.25s`, `max_pure_silence_gap < 0.45s`) automatically run in lossless passthrough (`dropped_word_count == 0`, `voice_retention_ratio == 1.0`, zero edge fade clipping).
   - **Raw Unedited Video:** Only trims pure acoustic dead air `>= 0.45s` below `P90 - 20dB` with `0` overlapping Whisper words in `[t - 90ms, t + 110ms]` down to natural `175ms` breaths — **NEVER deletes spoken words or clauses**.
   - **Clean SRT Alignment (`--script-srt`):** Automatically aligns verified Vietnamese `.srt` spelling onto Whisper word timestamps (`align_clean_srt_to_whisper_words`) so ASR typos never reach on-screen typography.
2. **100% Verbatim Full-Sentence Typography + Mandatory Simultaneous Visual Companion:**
   - Every spoken sentence/clause (`100%` of words from `0.0s` to `EOF`) is rendered via word-synced `kt29..kt33` (`<=7` words per rolling 2-line window, zero truncation).
   - Every spoken beat simultaneously pairs its kinetic typography with **either** a real composited **B-roll clip** (`V2` glowing framed insert or split) **or** a semantically matched **3D Icon / Asset** (`V6`, from `18` procedural 3D assets or `--icons-dir`) anchored cleanly to the speaker's tracked flank!

---

## 3. Aspect Ratio Lock & 10 Primary Non-SaaS Industries

- **`9:16` (`1080×1920 @ 60fps`) is strictly enforced by default.** `16:9` (`1920×1080`) ONLY activates when `--aspect-ratio 16:9` is explicitly passed in the command/prompt.
- **10 Primary Non-SaaS Industries:** `skincare_beauty`, `fnb_culinary`, `real_estate`, `dental_medical`, `fashion_apparel`, `ecom_tactile_review`, `finance_investing`, `education_coaching`, `storytelling_vlog`, `faceless_explainer` (`saas_tech` is kept `opt_in_only: true` so SaaS chrome never leaks into non-SaaS videos).

---

## 4. 1-Command Execution (Antigravity & Claude Code)

```bash
# Works identically in Antigravity & Claude Code (auto-resolves ~/.venvs/video-skills/bin/python3)
bash ~/.claude/skills/pro-filmcraft-director/scripts/run_director.sh \
  --input <raw_or_roughcut.mp4> \
  --out-dir <out_dir> \
  --industry <storytelling_vlog|real_estate|skincare_beauty|fnb_culinary|dental_medical|...> \
  --style-dna ~/.claude/skills/pro-filmcraft-director/styles/vuotaiai_kinetic_hud.dna.json \
  [--script-srt <verified_clean.srt>] \
  [--broll-dir <broll_folder>] \
  [--icons-dir <optional_3d_icons_folder>] \
  [--gear master|draft]
```
