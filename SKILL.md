---
name: pro-filmcraft-director
description: >-
  Pro FilmCraft Director v10.0.0 — Unified Composable Cross-Industry & Universal Multi-Industry Cinema Director for 9:16 default (16:9 explicit opt-in) talking-head & brand videos into Broadcast Master MP4 (-14 LUFS) + editable FilmCraft (.fcproj v17). Unifies two production engines: (1) 1-Command Composable Cross-Industry Engine (`scripts/run_director.sh`, `scene_graph_compiler.py`, 7 Style-DNA cartridges `styles/*.dna.json`, `learn_from_reference.py`, 10 primary non-SaaS Industry Packs `packs/industries/*.pack.json`, 6,720 5-axis styles, `kt01..kt34` 60fps `@2x` kinetic templates, 18 procedural 3D icons + 46 WebGL2 PBR / Google Flow 3D props, 3-mode OpenCV 5.0 YuNet subject tracking, `strict_silence_only` Zero-Voice-Loss + `.srt` alignment, `Lane D` Sandbox, `style_match_critic.py`); and (2) Universal Cinema Look S / Look D & TikTok L-Safe-Zone Engine (`platform_safe_zones.json`, Typography v8.1 `FP1..FP6`/`PAL_*`/`sub_01..sub_10`, `verbatim_caption_rail.py`, `cinema_widgets_v8.py`, `vector_shape_plates.py`, `v8_compositor_fx.py`, `v8_to_craft_spec.py`, `look_s_render.py`, Full-Head Studio Rounded Cards & Squircle PiP, and 8-gate FilmCraft compiler).
---

# Pro FilmCraft Director (`v10.0.0`) — Unified Composable Cross-Industry & Universal Cinema Director

Turn **1 raw video**, a **pre-cut rough-cut (`rough_cut_norm14.mp4`)**, a **multi-clip folder**, or an **existing `.fcproj`** into a **`1080×1920 @ 60fps` (`9:16` strict default; `16:9` opt-in only)** Broadcast Master `.mp4` (`-14.0 LUFS`, `<= -1.2 dBTP`, `0.0ms` lip-sync) AND an **editable, portable FilmCraft project (`.fcproj`)** with **0% voice loss**, **100% verbatim full-sentence typography**, **simultaneous 3D icons or B-roll**, and **subject-tracked motion**.

> **Progressive Disclosure:** Full verbatim `v8.1.0` Look S / Look D tables, gate checklists, and compositor specs live in [`references/31_v81_universal_cinema_and_look_s_manual.md`](./references/31_v81_universal_cinema_and_look_s_manual.md). Deep architecture manuals: [`21_v80`](./references/21_v80_autonomous_dviet_engine_and_discriminator.md), [`22_v83`](./references/22_v83_luxury_3d_typography_shaders_and_3d_icon_library.md), [`23_v90`](./references/23_v90_composable_cross_industry_and_style_dna.md), [`24_v95`](./references/24_v95_subject_tracked_kinetic_and_zero_voice_loss.md).

---

## 1. Dual-Power `v10.0.0` Architecture & 1-Command Quick-Run

### 1.1. Track A — 1-Command Composable Cross-Industry Engine (`run_director.sh` / `scene_graph_compiler.py`)
Invoke [`./scripts/run_director.sh`](./scripts/run_director.sh) (auto-resolves `$HOME/.venvs/video-skills/bin/python3`, enforces `--aspect-ratio 9:16 --roughcut-mode strict_silence_only --subject-track --export-fcproj`):
```bash
bash ./scripts/run_director.sh \
  --input <raw_or_roughcut.mp4> --out-dir <out_dir> \
  --industry <storytelling_vlog|real_estate|skincare_beauty|fnb_culinary|dental_medical|fashion_apparel|ecom_tactile_review|finance_investing|education_coaching|faceless_explainer> \
  [--style-dna ./styles/<vuotaiai_kinetic_hud|xuanart_motion_glass|vinhomes_3d_spatial|dviet_signature|podcast_amber_orbit|fnb_asmr_macro|skincare_clinical_d65>.dna.json] \
  [--ref-video <ref.mp4>] [--script-srt <clean.srt>] [--broll-dir <dir>] [--icons-dir <dir>] [--gear master|draft] [--aspect-ratio 16:9]
```
- **7 Style-DNA Cartridges (`./styles/*.dna.json`) & Distiller ([`learn_from_reference.py`](./scripts/tools/learn_from_reference.py)):** distills any reference video into a `~4 KB` `.dna.json` unifying `@tng.vinhomes8`, `@vuotaiai`, `@__dviet`, `@xuanart.visual`.
- **10 Primary Non-SaaS Industry Packs (`./packs/industries/*.pack.json`):** `skincare_beauty`, `fnb_culinary`, `real_estate`, `dental_medical`, `fashion_apparel`, `ecom_tactile_review`, `finance_investing`, `education_coaching`, `storytelling_vlog`, `faceless_explainer` (`saas_tech` is `opt_in_only: true`).
- **5 Orthogonal Composable Axes ([`composable_primitives_engine.py`](./scripts/composable_primitives_engine.py)):** `7×8×5×6×4 = 6,720` styles + 8 industry color grades + Vietnamese claim/CRI-100 vetoes.
- **34 Kinetic Templates (`kt01..kt34`) & Dual 3D Asset Engines:** [`kinetic_motion_v95.py`](./scripts/kinetic_motion_v95.py) (`kt29..kt34` char/word/sentence, crown arc, 5-layer liquid glass, shape masks) + [`web_plate_builder.py`](./scripts/tools/web_plate_builder.py) + [`assets_3d_icon_library.py`](./scripts/assets_3d_icon_library.py) (18 offline 3D icons) + [`local_3d_props.py`](./scripts/tools/local_3d_props.py) / [`flow_3d_assets.py`](./scripts/tools/flow_3d_assets.py) (46 WebGL2 PBR + Google Flow 3D props).
- **3-Mode Subject Tracking, Sandbox & Critic:** [`subject_motion_tracker.py`](./scripts/subject_motion_tracker.py) (OpenCV 5.0 `YuNet` `bg_planar`/`head_spring`/`hand_flank_anchors` -> `window.__setFrame` & `.fcproj v17` `Vec2 Bezier`) · [`lane_d_sandbox_runner.py`](./scripts/lane_d_sandbox_runner.py) (isolated custom HTML5 linter + promotion gate) · [`style_match_critic.py`](./scripts/tools/style_match_critic.py) (`0–100` closed-loop audit) · [`font_vietnamese_guard.py`](./scripts/font_vietnamese_guard.py) (`134/134` VN NFC).
- **Heritage `v8.0`–`v8.3` Presets:** [`auto_dviet_director.py`](./scripts/tools/auto_dviet_director.py), [`dviet_style_discriminator.py`](./scripts/tools/dviet_style_discriminator.py), `podcast_amber_orbit`, `kt23_3d_orbit_pills_dual_plane`, `kt27_luxury_metallic_3d_hero`, `kt28_3d_icon_showcase_callout`.

### 1.2. Track B — Universal Cinema Look S / Look D & TikTok L-Safe-Zone Engine (`v8.1`)
| Mode | **Look S (Studio) — Default** | **Look D (`@__dviet` channel, explicit request only)** |
|---|---|---|
| Reference | V19..V21 masters, [`references/24_studio_look_recipe.md`](./references/24_studio_look_recipe.md) | [`references/dviet_19/INDEX.md`](./references/dviet_19/INDEX.md), [`references/23_dviet_profile_decisions_and_backlog.md`](./references/23_dviet_profile_decisions_and_backlog.md) |
| Visual Grammar | Full-Head Cards (A1), Squircle PiP (A2), Bottom-Flush Cutout (B), Polarity Paper, Neon Blackout, Silk Numeral, B-Roll Hook (sec 3.5) | `screen_strip` / `card_916` / `profile_card`, condensed sans, one token accent (`#F1C711`) |
| Safe Zone & Typo | TikTok L-Safe-Zone ([`platform_safe_zones.json`](./presets/platform_safe_zones.json): `x:120..840, y:252..1216`; notch `x:120..960, y:252..360`) + [`typography_v81_presets.json`](./presets/typography_v81_presets.json) (`FP1..FP6`, `PAL_*`, `sub_01..sub_10`) | `--profile dviet`, [`dviet_text.py`](./scripts/tools/dviet_text.py), `dviet_style_tokens.json` |
| Audio & Deliverable | `--audio-profile studio_14` (`-14.0 LUFS`, `-1.2 dBTP`, <= 72 SFX) · **MP4 master + `.fcproj` mirror** (sec 3.8.1) | `--audio-profile tiktok_loud` (`-12 LUFS`, `-1.0 dBTP`, unvalidated on speech) · `.fcproj` (Rule A1) |

---

## 2. Core Tools, Helpers & Reference Manuals

- **Stateless Core Tools (6):** [`probe_and_align.py`](./scripts/tools/probe_and_align.py) (`--tier fast|studio|full|auto`, `--whisper-threads`, `--music-only`) · [`web_plate_builder.py`](./scripts/tools/web_plate_builder.py) + [`web_cinema_plate_engine.mjs`](./scripts/web_cinema_plate_engine.mjs) (Node `>= 22`, headless Chrome `@2x 60fps`) · [`dviet_motion_canvas_engine.py`](./scripts/dviet_motion_canvas_engine.py) + [`visual_blocks.py`](./scripts/tools/visual_blocks.py) · [`typography_composer.py`](./scripts/tools/typography_composer.py) + [`dviet_text.py`](./scripts/tools/dviet_text.py) · [`compile_and_verify.py`](./scripts/tools/compile_and_verify.py) (8-gate `.craft.json -> .fcproj`, `--profile`, `--audio-profile`, `AUTO:` + `--auto-sfx-dir`, `--context`, `--strict-rules`, `--hook-gates`) · [`fast_studio_compositor.py`](./scripts/tools/fast_studio_compositor.py) (CLI `--draft`/`--master` is **only a plain re-encode**; studio renders use `look_s_render.py`).
- **v8.1 Cinema & Helper CLIs:** [`env_status.py`](./scripts/env_status.py) · [`silence_cut.py`](./scripts/tools/silence_cut.py) · [`speed_media.py`](./scripts/tools/speed_media.py) · [`studio_recipe.py`](./scripts/tools/studio_recipe.py) · [`look_s_render.py`](./scripts/tools/look_s_render.py) · [`motion_gate.py`](./scripts/tools/motion_gate.py) · [`spec_from_plan.py`](./scripts/tools/spec_from_plan.py) · [`sfx_auto.py`](./scripts/tools/sfx_auto.py) · [`duck_keyframes.py`](./scripts/tools/duck_keyframes.py) · [`flicker_schedule.py`](./scripts/tools/flicker_schedule.py) · [`qa_sync.py`](./scripts/tools/qa_sync.py) · [`sfx_shift.py`](./scripts/tools/sfx_shift.py) · [`broll_from_video.py`](./scripts/tools/broll_from_video.py) · [`fc_export.py`](./scripts/tools/fc_export.py) · [`filmcraft_cli.py`](./scripts/tools/filmcraft_cli.py) · [`subject_tracker.py`](./scripts/tools/subject_tracker.py) · [`verbatim_caption_rail.py`](./scripts/tools/verbatim_caption_rail.py) · [`cinema_widgets_v8.py`](./scripts/tools/cinema_widgets_v8.py) · [`vector_shape_plates.py`](./scripts/tools/vector_shape_plates.py) · [`local_3d_props.py`](./scripts/tools/local_3d_props.py) · [`flow_3d_assets.py`](./scripts/tools/flow_3d_assets.py) · [`v8_to_craft_spec.py`](./scripts/tools/v8_to_craft_spec.py) · [`v8_compositor_fx.py`](./scripts/tools/v8_compositor_fx.py).
- **Vendored Core:** `scripts/vendor/ovs_core/` (`edit_rules.py`, `spec_lint.py`, `audio_levels.py`, `audit_sfx.py`, `fc_build.py`, `fc_build_fast.py`, `fc_export.py`, `craftctl.py`) + `scripts/vendor/fc_build_fast.py` + `data/yunet.onnx`.
- **Key Manuals:** [`references/31_v81_universal_cinema_and_look_s_manual.md`](./references/31_v81_universal_cinema_and_look_s_manual.md) (full Look S/v8.1 reference) · [`references/24_studio_look_recipe.md`](./references/24_studio_look_recipe.md) · [`references/25_loudness_tiktok_vs_nle.md`](./references/25_loudness_tiktok_vs_nle.md) · [`references/26_dviet_fonts.md`](./references/26_dviet_fonts.md) · [`references/27_premiere_recipes_to_filmcraft.md`](./references/27_premiere_recipes_to_filmcraft.md) · [`references/30_filmcraft_control_bridge.md`](./references/30_filmcraft_control_bridge.md) · [`references/23_dviet_profile_decisions_and_backlog.md`](./references/23_dviet_profile_decisions_and_backlog.md) · [`references/dviet_19/INDEX.md`](./references/dviet_19/INDEX.md) · [`references/flow-3d-assets.md`](./references/flow-3d-assets.md).

---

## 3. Step-by-Step Execution Workflow

### 3.1. Preflight
Run `python3 ./scripts/env_status.py --strict` (verifies Node `>= 22`, headless Chrome, FFmpeg `libx264`/`prores_ks`/`qtrle`, FilmCraft `>= 0.13.0` + Xvfb driven via the `filmcraft_cli.py` control-bridge shim, venv imports, Whisper `small` cache, fonts, and `u2netp` matte). `install.sh` executes this check automatically.

### 3.2. Pre-Ingest, Zero-Voice-Loss Rough-Cut & Probe
- **Composable Track:** `run_director.sh` / `auto_roughcut_vi.py --roughcut-mode strict_silence_only` trims ONLY pure dead air (`>= 0.45s`, `0` overlapping words, `voice_retention_ratio >= 0.995`, auto-passthrough on already-roughcut inputs) and aligns verified `--script-srt` onto Whisper word timings.
- **Modular Look S / Look D Track:** optionally run `silence_cut.py` / `speed_media.py` (`--fps 60` for Look S), then `probe_and_align.py --input <video_or_dir> --work <work> --tier auto` (or `--tier studio`), inspect `assets_contact_sheet.jpg` and `words_tl.json`.

### 3.5. Look S recipe
1. **Plan (`studio_recipe.py`):** lay the V21 12-scene pattern ([`24_studio_look_recipe.md`](./references/24_studio_look_recipe.md)) on `words_tl.json`: modes **A1** (Full-Head Studio Card), **A2** (Squircle PiP), **B** (Bottom-Flush Cutout), **P** (`#FAFAFA` polarity paper, `>= 2` scenes / `~14%`), **N** (Neon blackout), **S** (Silk numeral), **H** (B-roll hook + PiP). Template map: `skewed_3d_polaroid_trio`, `frosted_glass_bento_steps`, `isometric_3d_prompt_browser`, `kt11` (arc text around head).
2. **Render (`look_s_render.py --master`):** drives `init_hair_safe_wall_reference` -> `clean_aroll_preserve_hair_crown` -> scene cards/cutouts -> `pipe_encode_single_plate_fast` -> `compose_master_mp4_via_ffmpeg` (`1080×1920 @ 60fps`), with `md5`-deduped B-roll, automatic hook push/pan/glint & product-safe text placement, `--overlays-from-plan`, `--emit-overlays`, `--emit-scenes`.
3. **Framing & Compile:** pre-upscale `720p` inside the card (never FilmCraft `150-168%` scale); reject Left-Third `136%` crop unless source `>= 1080p` and head scale `<= 1.18x`. Compile `.fcproj` mirror with `compile_and_verify.py --audio-profile studio_14 --context <work>/workspace_context.json --scenes <work>/scenes.json --strict-rules --hook-gates`. Look S is **mp4-first** (see 3.8.1 and [`references/31_v81_universal_cinema_and_look_s_manual.md`](./references/31_v81_universal_cinema_and_look_s_manual.md) sec 3.5).

#### 3.8.1. Rule A1
- **Rule A1:** deliver the editable `.fcproj`; export an `.mp4` only when the user asks or in draft mode via `python3 ./scripts/tools/fc_export.py IN.fcproj OUT.mp4` (`-sn`, metadata stripped).
- **Look S, v8.1 & v10.0 Dual-Deliverable Bridge (declared Rule A1 exception):** deliver BOTH the `60fps` Broadcast Master `.mp4` (`-14.0 LUFS`, metadata stripped) AND the editable `.fcproj` mirror (`run_director.sh --export-fcproj`, `v8_compositor_fx.py --export-fcproj`, or `look_s_render.py --master` + `compile_and_verify.py`). Look D follows strict Rule A1.

---

## 4. Iron Laws & Promise Classes

1. **Strict `9:16` Default & Zero-Voice-Loss:** Always render `1080×1920 @ 60fps` (`16:9` only on explicit prompt); never drop spoken words (`abs(out_dur - in_dur) <= 0.15s` / `dropped_word_count == 0`).
2. **100% Verbatim Typography + Simultaneous 3D/B-Roll Companion:** Every spoken sentence renders verbatim (`kt01..kt34` or `sub_01..sub_10`, `>= 64px`, `0px` ugly black strokes, `134/134` VN NFC, `padding-top >= 0.30em`) paired with a contextual 3D icon/prop or composited B-roll (`0%` face/hair occlusion, TikTok L-Safe-Zone + Cranial Lock).
3. **Domain `HARD VETO` & Honesty:** Enforce `CRI-100 Tooth Lock`, `Skin-Tone Guard`, `Hand Safe-Box`, `R200 Claim-Gate`, `warm_film_burn_veto`, FilmCraft `wgpu` guard (`opacity.blend != 0` -> disable `drop_shadow`), and strip EXIF/XMP/C2PA metadata on every exported `.mp4`/`.jpg`/`.png`.

### 4.3. Promise classes A / B / C (what the director may promise)
| Class | May promise | Examples (see [`references/27_premiere_recipes_to_filmcraft.md`](./references/27_premiere_recipes_to_filmcraft.md) & [`references/23_dviet_profile_decisions_and_backlog.md`](./references/23_dviet_profile_decisions_and_backlog.md)) |
|---|---|---|
| **A (Native)** | Yes, in `.fcproj` spec | RGB fringe, vertical flip, warp, static wall text (`corner_pin`), native transitions, `Vec2 Bezier` tracked clips |
| **B (Pre-rendered Plate)** | Yes, state as RGBA plate | `kt01..kt34` 60fps HTML5 plates, silhouette flicker (`flicker_schedule.py`), clone on static camera, pop-out card, 3D PBR/icon overlays |
| **C (Not Feasible)** | **No** — offer Class B approx | Arbitrary Object Mask quality (only `u2netp`/RVM matte), Mocha-class occluded planar tracking, native Time Displacement |

---

## 5. QA Gates & Escalation

- **Automated Verification:** 8-Gate Compiler (`compile_and_verify.py` Gates 1–8) + `style_match_critic.py` (`0–100` + `v95_continuity_audit`) + `motion_gate.py` (hook motion/flash/pop-out) + `qa_sync.py` / `sfx_shift.py` (Gate 7b, shift once; `block: true` rows never pass).
- **Mandatory Visual QA:** Always visually inspect `qa_16frames_*.jpg` / `qa_contact_sheet.jpg` via image reader before delivery; a failed gate blocks delivery until root cause is fixed (full error handling in [`references/31_v81_universal_cinema_and_look_s_manual.md`](./references/31_v81_universal_cinema_and_look_s_manual.md) sec 5).
