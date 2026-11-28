# Reference 23 — `v9.0.0` Composable Cross-Industry Engine, Style-DNA Cartridges, 11 Industry Packs & Lane D Sandbox

> **Core Modules (`v9.0.0`):**
> - `scripts/tools/learn_from_reference.py` — Universal Reference Video -> `styles/<id>.dna.json` (`~4 KB`) Style-DNA Distiller
> - `scripts/tools/style_match_critic.py` — Universal Style-DNA + Industry Pack `0–100` Critic (`S1..S6` + `HARD VETO` + `auto_repair_patch`)
> - `scripts/composable_primitives_engine.py` — 5 Orthogonal Composable Axes (`7×8×5×6×4 = 6,720` styles) + 8 Industry Color Grades + Claim/Veto Guard
> - `scripts/lane_d_sandbox_runner.py` — Isolated HTML5/SVG/Canvas `window.__setFrame` Sandbox Linter, 3-Frame QA Probe & Promotion Gate
> - `scripts/tools/scene_graph_compiler.py` — Unified 4-Lane Scene-Graph Compiler (`.mp4` + portable `.fcproj v17` + Closed-Loop Auto-Repair)

---

## 1. The 4-Layer Composable Architecture

`pro-filmcraft-director v9.0.0` eliminates hardcoded single-creator rules (`@__dviet`-only iron laws) by separating universal engine mechanics from pluggable **Style-DNA** and **Industry Knowledge Packs**:

```text
User Input (Raw Video / Multi-Clip + Optional Reference Video + Industry ID)
   │
   ├─► Layer 1: Style-DNA Cartridge (`styles/<id>.dna.json`, ~4 KB)
   │     └─ Distilled from any reference video by `learn_from_reference.py`
   │        (pacing CV, zoom ratio, typography distribution, color signature, audio LUFS/SFX)
   │
   ├─► Layer 2: Industry Knowledge Pack (`packs/industries/<id>.pack.json`, 11 industries)
   │     └─ Visual language, mandatory B-roll shotlist, forbidden claims regex,
   │        HARD VETO guards (CRI-100 D65, Cold-Food Veto), disclaimer & CTA mechanics
   │
   ├─► Layer 3: 5 Orthogonal Composable Axes (`composable_primitives_engine.py`, 6,720 styles)
   │     └─ 7 Layout Grids × 8 Typo Shaders × 5 Motion Physics × 6 Visual Prop Slots × 4 Audio Genomes
   │        + 8 Industry Color Grades + 28 legacy `kt01..kt28` & 8/10 Luxury 3D libraries
   │
   └─► Layer 4: 4-Lane Compiler + Lane D Sandbox + Universal Critic (`scene_graph_compiler.py`)
         ├─ Lane A: Native FFmpeg / FilmCraft (rough-cut, color grade, B-roll, audio mix)
         ├─ Lane B: Deterministic 5-Axis / `kt01..kt28` 60fps RGBA `.mov` plates
         ├─ Lane C: `u2netp` Z-Depth Foreground Matte + Directional Optical Light-Wrap (`V5`)
         └─ Lane D: Bespoke HTML5/SVG/Canvas Sandbox (`lane_d_sandbox_runner.py`)
         └─ Closed-Loop Verification: `style_match_critic.py` -> surgical `auto_repair_patch`
```

---

## 2. Distilling Any Reference Video (`learn_from_reference.py`)

When you find a reference video whose visual style is not yet in `styles/`:

```bash
python3 ./scripts/tools/learn_from_reference.py \
  --ref-video <path_to_reference.mp4> \
  --style-id <my_new_style> \
  --industry <industry_pack_id> \
  [--out ./styles/<my_new_style>.dna.json]
```

**What gets extracted automatically (offline, OpenCV + NumPy + SciPy + FFmpeg):**
1. **Pacing & Camera Genome:** scene cuts, shot duration CV (`shot_dur_cv`), zoom ratio, velvet glide ratio, and recommended `A1..A4` pacing genome.
2. **Chromatic & Lighting Signature:** Lab/YCrCb chromatic balance, highlight warmth, skin-safe bounds, and matched `grade_profile`.
3. **Typography & Layout Mapping:** upper/mid/lower text zone density, contrast profile, and primary 5-axis tuple (`layout_id`, `typo_shader_id`, `motion_physics_id`, `prop_slot_id`, `audio_genome_id`).
4. **Audio Master Spec:** measured integrated LUFS, true peak ceiling, RMS dynamic range, and SFX density budget.

**Built-in Style-DNA Cartridges (`./styles/`):**
- `dviet_signature.dna.json` — `@__dviet` 4-Plane Z-Depth + Kodak 2383 Pine-Teal
- `podcast_amber_orbit.dna.json` — Dark Obsidian + Warm Amber Orbit Radar (`129 BPM`)
- `vinhomes_3d_spatial.dna.json` — Real-Estate 3D Spatial-Walkthrough + Metallic Luxury 3D
- `fnb_asmr_macro.dna.json` — High-Energy Warm Appetizing F&B + ASMR Macro Cuts
- `skincare_clinical_d65.dna.json` — Clean Porcelain / Clinical D65 Skincare & Aesthetics

---

## 3. The 11 Plug-in Industry Knowledge Packs (`./packs/industries/`)

| # | `pack_id` | Default Color Grade | Hard Veto Guards & Compliance |
|---|---|---|---|
| 1 | `skincare_beauty` | `skincare_porcelain_glow` | Skin hue guard, blocks `"trị nám vĩnh viễn"` / `"trắng sau 1 đêm"`, auto disclaimer |
| 2 | `fnb_culinary` | `fnb_warm_appetizing` | `cold_tint_food_veto` (blocks blue/cyan/Kodak-teal on food), warm amber bias |
| 3 | `real_estate` | `architectural_neutral_warm` | Blocks `"cam kết x2 / chắc chắn sinh lời"`, supports 3D Spatial & Metallic Luxury |
| 4 | `dental_medical` | `clinical_d65_cri100` | `cri100_d65_lock` + `warm_film_burn_veto` (strict neutral D65 white enamel lock) |
| 5 | `fashion_apparel` | `fashion_editorial_neutral` | Fabric true-color lock, zero gaudy neon borders covering garment silhouette |
| 6 | `ecom_tactile_review` | `architectural_neutral_warm` | Product hero safe-box, proof-before-price structure, tactile receipt/spec overlays |
| 7 | `saas_tech` | `saas_clean_slate` | Crisp UI legibility, screen/code safe zones, blocks vague hype claims |
| 8 | `finance_investing` | `saas_clean_slate` | Mandatory non-financial-advice disclaimer, blocks guaranteed-ROI regexes |
| 9 | `education_coaching` | `architectural_neutral_warm` | High-retention whiteboard/framework readability, structured chapter anchors |
| 10 | `storytelling_vlog` | `kodak_2383_pine_teal` | Wave pacing, clean breathing frames, emotional rhythm protection |
| 11 | `faceless_explainer` | `saas_clean_slate` | Full-canvas `L7_fullcanvas_explainer` visuals (`0` talking-head requirement) |

---

## 4. The 5 Orthogonal Composable Axes (`7 × 8 × 5 × 6 × 4 = 6,720` Styles)

- **Axis 1 — Layout Grids (`7`):** `L1_fullbleed_zdepth`, `L2_split_50_50`, `L3_bento_3card`, `L4_orbit_radial`, `L5_lower_third_doc`, `L6_pip_floating`, `L7_fullcanvas_explainer`
- **Axis 2 — Typo Shaders (`8`):** `T1_lux_metallic_chrome`, `T2_lux_3d_lacquer`, `T3_editorial_serif_swash`, `T4_clean_grotesk_minimal`, `T5_kinetic_pop_sub`, `T6_handwritten_organic`, `T7_news_doc_ticker`, `T8_glass_frosted_badge`
- **Axis 3 — Motion Physics (`5`):** `M1_c2_velvet`, `M2_snappy_podcast_spring`, `M3_ugc_high_energy_punch`, `M4_documentary_drift`, `M5_stopmotion_strobe`
- **Axis 4 — Visual Prop Slots (`6`):** `P1_3d_icon_procedural`, `P2_product_cutout_alpha`, `P3_live_screen_map_ui`, `P4_real_stock_ai_broll`, `P5_tactile_card_receipt`, `P6_data_chart_morph`
- **Axis 5 — Audio & Pacing Genomes (`4`):** `A1_wave_fast_slow_fast`, `A2_metronome_beat_cut`, `A3_asmr_foley_heavy`, `A4_calm_narrative_lcut`

---

## 5. Lane D Bespoke Codegen Sandbox & Promotion Gate (`lane_d_sandbox_runner.py`)

When a reference video contains a bespoke visual motif not covered by the 6,720 5-axis combinations or `kt01..kt28`, author an isolated deterministic HTML5/SVG/Canvas plate and pass it through `lane_d_sandbox_runner.py`:

1. **Static Linter (`lint_lane_d_html`):** Rejects external network/CDN URLs, `fetch`/`XMLHttpRequest`/`WebSocket`, `requestAnimationFrame`/`setInterval`/`setTimeout`/`Date.now()`, unseeded `Math.random()`, and free-running CSS `@keyframes`/`transition:`. Enforces `window.__setFrame(frameIdx, totalFrames, fps)` and valid NFC Vietnamese text.
2. **3-Frame Sandbox QA Probe (`probe_3frame_sandbox_qa`):** Renders `f=0`, `f=mid`, `f=end` via `web_cinema_plate_engine.mjs` to guarantee Non-Blank Alpha (`0.5%..85%`), actual Motion Delta (`> 1.2`), and `<= 2.5%` Cranial Safe-Zone overlap on foreground overlays.
3. **Promotion Gate (`check_promotion_eligibility`):** Every Lane D render logs telemetry to `~/.cache/pro-filmcraft-director/lane_d_registry.jsonl`. Patterns reused across `>= 3` distinct projects with `mean_qa_score >= 88.0`, `0` sandbox errors, and single-axis decomposability are flagged `PROMOTE_TO_TIER3_PRIMITIVE`.

---

## 6. Unified 1-Command Cross-Industry Compilation (`scene_graph_compiler.py`)

```bash
python3 ./scripts/tools/scene_graph_compiler.py \
  --input <raw_video.mp4> \
  --out-dir <output_dir> \
  --industry <skincare_beauty|fnb_culinary|dental_medical|real_estate|finance_investing|...> \
  [--style-dna ./styles/<style>.dna.json] \
  [--ref-video <optional_reference_to_learn.mp4>] \
  [--broll-dir <optional_broll_dir>] \
  [--export-fcproj] \
  [--max-repair-iters 2]
```

Evaluating any rendered video against any `(Style-DNA, Industry Pack)` pair:

```bash
python3 ./scripts/tools/style_match_critic.py \
  --video <rendered_video.mp4> \
  --style-dna ./styles/<style>.dna.json \
  --industry-pack ./packs/industries/<industry>.pack.json
```
