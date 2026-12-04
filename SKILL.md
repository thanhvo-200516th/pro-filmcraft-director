---
name: pro-filmcraft-director
description: >-
  Unified video editing director for FilmCraft (.fcproj) and EffectCraft (.ecproj): turns raw talking-head video, rough-cuts, multi-clip folders, scripts (A-Roll HeyGen / B-Roll Flow & Muse + CLIP auto-footage), or existing projects into 9:16 60fps Broadcast Master MP4 (-14 LUFS; 16:9 opt-in) with verbatim Vietnamese kinetic typography, 3D icons, SFX, clean metadata, and style learning. Pro FilmCraft Director v11.0.0 unifies Track A (1-command Composable Cross-Industry Engine: run_director.sh, 7 Style-DNA, 10 industry packs, YuNet tracking, zero-voice-loss), Track B (Universal Cinema Look S / Look D: TikTok L-safe zone, Typography v8.1, Full-Head Cards, 8-gate compile_and_verify.py), Track C (EffectCraft 60fps SaaS/OPA Motion Graphics), plus A-Roll/B-Roll batch production, CLIP auto-footage, and 5-phase style training.
metadata:
  version: "11.0.0"
---

# Pro FilmCraft Director (`v11.0.0`) — Unified Composable Cross-Industry & Universal Cinema Director

Turn **1 raw video**, a **pre-cut rough-cut (`rough_cut_norm14.mp4`)**, a **multi-clip folder**, or an **existing `.fcproj`** into a **`1080×1920 @ 60fps` (`9:16` strict default; `16:9` opt-in only)** Broadcast Master `.mp4` (`-14.0 LUFS`, `<= -1.2 dBTP`, `0.0ms` lip-sync) AND an **editable, portable FilmCraft project (`.fcproj`)** with **0% voice loss**, **100% verbatim full-sentence typography**, **simultaneous 3D icons or B-roll**, and **subject-tracked motion**.

> **Progressive Disclosure:** this file is the contract; a section marked *Full text* is a stub whose complete `v8.1.0` text (tables, gate checklists, compositor specs) lives in the same-numbered section of [`references/31_v81_universal_cinema_and_look_s_manual.md`](./references/31_v81_universal_cinema_and_look_s_manual.md) (ref 31). Deep architecture manuals: [`32_v80`](./references/32_v80_autonomous_dviet_engine_and_discriminator.md), [`33_v83`](./references/33_v83_luxury_3d_typography_shaders_and_3d_icon_library.md), [`34_v90`](./references/34_v90_composable_cross_industry_and_style_dna.md), [`35_v95`](./references/35_v95_subject_tracked_kinetic_and_zero_voice_loss.md). Full index: 2.7.

## 1. Overview
### 1.1. Purpose, inputs and outputs
- **Purpose:** a bespoke studio-grade vertical video plus an editable FilmCraft project. The agent (the brain) makes every creative decision; the tools are stateless and only build, render and measure. A tool result is a measurement, not a decision: when a gate fails, fix the cause (never loosen the limit) or tell the user.
- **Inputs:** raw video, rough-cut, multi-clip folder or `.fcproj`; optional script / `--script-srt`, B-roll, icons, SFX folder, `<workspace>/feedback_log.jsonl`.
- **Outputs:** the `.fcproj`, the `60fps` MP4 master where 3.8.1 allows it, QA contact sheet, and on Track B `EDITOR-REPORT.md` with the gate verdicts (5.1).
- **Release history:** [`README.md`](./README.md) section 1 and [`docs/TIEN_DO_SKILL.md`](./docs/TIEN_DO_SKILL.md). *Full text:* ref 31 §1.1.

### 1.2. Look S and Look D (the one canonical statement)
Choose the look first (3.4) and say it to the user.

| Mode | **Look S (Studio) — Default** | **Look D (`@__dviet` channel, explicit request only)** |
|---|---|---|
| Reference | V19..V21 masters, [`references/24_studio_look_recipe.md`](./references/24_studio_look_recipe.md) | [`references/dviet_19/INDEX.md`](./references/dviet_19/INDEX.md), [`references/23_dviet_profile_decisions_and_backlog.md`](./references/23_dviet_profile_decisions_and_backlog.md) |
| Visual Grammar | Full-Head Cards (A1), Squircle PiP (A2), Bottom-Flush Cutout (B), Polarity Paper, Neon Blackout, Silk Numeral, B-Roll Hook (sec 3.5) | `screen_strip` / `card_916` / `profile_card`, condensed sans, one token accent (`#F1C711`) |
| Safe Zone & Typo | TikTok L-Safe-Zone ([`platform_safe_zones.json`](./presets/platform_safe_zones.json): `x:120..840, y:252..1216`; notch `x:120..960, y:252..360`) + [`typography_v81_presets.json`](./presets/typography_v81_presets.json) (`FP1..FP6`, `PAL_*`, `sub_01..sub_10`) | `--profile dviet`, [`dviet_text.py`](./scripts/tools/dviet_text.py), `dviet_style_tokens.json` |
| Audio & Deliverable | `--audio-profile studio_14` (`-14.0 LUFS`, `-1.2 dBTP`, <= 72 SFX) · **MP4 master + `.fcproj` mirror** (sec 3.8.1) | `--audio-profile tiktok_loud` (`-12 LUFS`, `-1.0 dBTP`, unvalidated on speech) · `.fcproj` (Rule A1) |

### 1.3. Architecture (two tracks)
**Track A — 1-Command Composable Cross-Industry Engine (`run_director.sh` / `scene_graph_compiler.py`).** Invoke [`./scripts/run_director.sh`](./scripts/run_director.sh) (auto-resolves `$HOME/.venvs/video-skills/bin/python3`, enforces `--aspect-ratio 9:16 --roughcut-mode strict_silence_only --subject-track --export-fcproj`):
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
- **Track A is NOT gated by the 8-gate compiler; it ends with `master_gate.py --track A`.** `scene_graph_compiler.py` (via `run_director.sh`) and `auto_dviet_director.py` write `Master_v95_60fps.mp4` and `<slug>_v95.fcproj`, then `master_gate.finalize_track_a` writes the Track A provenance and gates the master with the Track A rules of [`rules_ledger.json`](./presets/rules_ledger.json): G0.binding, R3c.master_loudness, R4b.flash_master, R11a.luma_legal and R9a.audio_binding (the A-roll bound by content); any exit other than `0` means not deliverable. The `style_match_critic` score (`compile_report_v95.json`) and `qa_16frames_v95.jpg` stay diagnostics. Compile VERIFIED alone is not delivery: a master is delivered only by `master_gate.py --publish` (3.8.1).

**Track B — Universal Cinema Look S / Look D & TikTok L-Safe-Zone Engine (`v8.1`).** Modular CLIs (2.2, 2.3) driven step by step (section 3): Lane A NLE-native FilmCraft clips, Lane B `60fps` HTML5 `@2x` plates, Lane C full-screen motion canvases, plus the Look S single-stream compositor; every `.fcproj` goes through the 8-gate compiler (3.7). *Full text:* ref 31 §1.3.

## 2. Requirements and resources
### 2.1. Environment
Python 3.10+ venv `~/.venvs/video-skills` ([`requirements.txt`](./requirements.txt)), Node `>= 22`, headless Chrome, FFmpeg/ffprobe 6.1+, FilmCraft `>= 0.13.0` + Xvfb (never `:0`), `u2netp` matte (A1/A2/H scenes) plus an RVM model via `PFD_RVM_MODEL` for B/S/N/pop-out scenes (never shipped), Be Vietnam Pro / Playfair Display. Check with `env_status.py` (3.1). Environment variables: [`README.md`](./README.md) section 3.1. *Full text:* ref 31 §2.1.

### 2.2. Six stateless core tools
[`probe_and_align.py`](./scripts/tools/probe_and_align.py) (`--tier fast|studio|full|auto`, `--whisper-threads`, `--music-only`) · [`web_plate_builder.py`](./scripts/tools/web_plate_builder.py) + [`web_cinema_plate_engine.mjs`](./scripts/web_cinema_plate_engine.mjs) (Node `>= 22`, headless Chrome `@2x 60fps`) · [`dviet_motion_canvas_engine.py`](./scripts/dviet_motion_canvas_engine.py) + [`visual_blocks.py`](./scripts/tools/visual_blocks.py) · [`typography_composer.py`](./scripts/tools/typography_composer.py) + [`dviet_text.py`](./scripts/tools/dviet_text.py) · [`compile_and_verify.py`](./scripts/tools/compile_and_verify.py) (8-gate `.craft.json -> .fcproj`, `--profile`, `--audio-profile`, `AUTO:` + `--auto-sfx-dir`, `--context`, `--strict-rules`) · [`fast_studio_compositor.py`](./scripts/tools/fast_studio_compositor.py) (CLI `--draft`/`--master` is **only a plain re-encode**; studio renders use `look_s_render.py`). *Full text:* ref 31 §2.2.

### 2.3. Helper CLIs
[`env_status.py`](./scripts/env_status.py) · [`silence_cut.py`](./scripts/tools/silence_cut.py) · [`speed_media.py`](./scripts/tools/speed_media.py) · [`studio_recipe.py`](./scripts/tools/studio_recipe.py) · [`look_s_render.py`](./scripts/tools/look_s_render.py) · [`motion_gate.py`](./scripts/tools/motion_gate.py) · [`spec_from_plan.py`](./scripts/tools/spec_from_plan.py) · [`sfx_auto.py`](./scripts/tools/sfx_auto.py) · [`duck_keyframes.py`](./scripts/tools/duck_keyframes.py) · [`flicker_schedule.py`](./scripts/tools/flicker_schedule.py) · [`qa_sync.py`](./scripts/tools/qa_sync.py) · [`sfx_shift.py`](./scripts/tools/sfx_shift.py) · [`broll_from_video.py`](./scripts/tools/broll_from_video.py) · [`fc_export.py`](./scripts/tools/fc_export.py) · [`filmcraft_cli.py`](./scripts/tools/filmcraft_cli.py) · [`subject_tracker.py`](./scripts/tools/subject_tracker.py) · [`verbatim_caption_rail.py`](./scripts/tools/verbatim_caption_rail.py) · [`cinema_widgets_v8.py`](./scripts/tools/cinema_widgets_v8.py) · [`vector_shape_plates.py`](./scripts/tools/vector_shape_plates.py) · [`local_3d_props.py`](./scripts/tools/local_3d_props.py) · [`flow_3d_assets.py`](./scripts/tools/flow_3d_assets.py) · [`v8_to_craft_spec.py`](./scripts/tools/v8_to_craft_spec.py) · [`v8_compositor_fx.py`](./scripts/tools/v8_compositor_fx.py) · rules system: [`master_gate.py`](./scripts/tools/master_gate.py) (final gate and delivery, 3.8.1), [`voice_prep.py`](./scripts/tools/voice_prep.py), [`matte_rvm.py`](./scripts/tools/matte_rvm.py), [`sync_version.py`](./scripts/tools/sync_version.py), [`skill_structure.py`](./scripts/tools/skill_structure.py), [`pfd_recipe.py`](./scripts/tools/pfd_recipe.py), [`rules_ledger.py`](./scripts/tools/rules_ledger.py) ([`rules_ledger.json`](./presets/rules_ledger.json)). What each does and at which step: ref 31 §2.3.

### 2.4. CLI cheat-sheet (numbers match section 3; run `--help` before the first call)
- **3.1 Preflight:** `python3 ./scripts/env_status.py --strict`
- **3.2 Pre-ingest (optional):** `python3 ./scripts/tools/silence_cut.py plan --input <a_roll.mp4> --fps 60` · `python3 ./scripts/tools/speed_media.py plan --input <media> --fps 60` (`--fps 60` for Look S; default `30`)
- **3.3 Probe:** `python3 ./scripts/tools/probe_and_align.py --input <video_or_dir> --work <work> --tier auto` (`--tier studio` for P0+P1)
- **3.5 Look S:** the 13 steps of the 3.5 recipe block (generated from [`recipe_look_s.json`](./presets/recipe_look_s.json))
- **3.6 Beats and spec glue:** `python3 ./scripts/tools/beats_from_words.py --words <work>/words_tl.json --beats beats.yaml --out <work>/beats.json` (fuzzy, diacritic-insensitive anchors) · `python3 ./scripts/tools/spec_from_plan.py --plan <work>/plan.json --aroll <a_roll.mp4> --fps 60 ...` · `python3 ./scripts/tools/look_s_glue.py --spec IN.craft.json --overlays <work>/overlays_final.json --base <work>/base.mp4 --scenes <work>/scenes_final.json --sfx-root <sfx_dir> --bgm <bgm.wav> --bgm-gain -21 --out OUT.craft.json`
- **3.7 Compile (Look S):** `python3 ./scripts/tools/compile_and_verify.py --spec <p>.craft.json --out <p>.fcproj --work <work> --words <work>/words_tl.json --context <work>/workspace_context.json --scenes <work>/scenes.json --tier full --audio-profile studio_14 --strict-rules [--auto-sfx-dir <sfx_dir>]`
- **3.7 Compile (Look D):** same with `--profile dviet --audio-profile tiktok_loud` and without `--scenes`
- **3.8 Delivery:** `python3 ./scripts/tools/master_gate.py --master <out>/master.mp4 --work <work> --publish <deliver_dir>` (the only delivery path) · `python3 ./scripts/tools/fc_export.py IN.fcproj OUT.mp4` · `python3 ./scripts/tools/qa_sync.py --video EXPORTED.mp4 --spec X.craft.json` · `python3 ./scripts/tools/broll_from_video.py analyze --transcript words_tl.json --out broll_plan.json`

### 2.5. Execution tiers
`--tier fast | studio | full | auto` (timings and RAM in [`execution_tiers.json`](./presets/execution_tiers.json)); `auto` never picks `studio`; `studio` compiles with `--tier full`. *Full text:* ref 31 §2.5.

### 2.6. Presets and data
`./presets/` (format modes, archetypes, industry profiles, typography v8.1, 3D asset catalog, canvas & safe zones, motion, Look S recipe, audio/SFX, B-roll lint contract), `./data/` (`text_vi.json`, `yunet.onnx`, Haar cascade), `./styles/`, `./packs/industries/`, `./templates/`. *Full text:* ref 31 §2.6.

### 2.7. Reference manuals (`./references/`, read on demand)
- **Core:** [01 director & retention](./references/01_director_and_retention.md) · [02 Premiere ↔ FilmCraft](./references/02_nle_premiere_filmcraft.md) · [03 micro-timing](./references/03_micro_timing_recipes.md) · [14 anti-cookie-cutter matrix](./references/14_anti_cookiecutter_visual_director_matrix.md)
- **Look S:** [24 studio look recipe](./references/24_studio_look_recipe.md) · [20 hybrid A×B & hair-safe compositor](./references/20_v73_hybrid_ab_voicesync_and_hairsafe_compositor.md) · [28 hook-first 5 s & pacing](./references/28_hook_first_5s_and_pacing.md) · [29 pop-out card](./references/29_popout_card_premiere_to_filmcraft.md) · [25 loudness](./references/25_loudness_tiktok_vs_nle.md)
- **Typography:** [04 `@__dviet` & VN NFC](./references/04_dviet_and_vi_typography.md) · [26 fonts](./references/26_dviet_fonts.md) · [05 masterclass](./references/05_typography_masterclass.md) · [10 35 text presets](./references/10_vietanh_35_text_animation_presets_premiere_filmcraft.md) · [09 blueprint 7706](./references/09_dviet_7706_typography_zoom_sfx_mastery.md) · [19 kinetic bible](./references/19_v71_dviet_19videos_kinetic_typography_bible.md)
- **Motion:** [11 fluid rhythm & Z-depth](./references/11_talking_head_fluid_rhythm_and_signature_style.md) · [13 smooth zoom & pacing](./references/13_dviet_19_videos_smooth_zoom_and_pacing_mastery.md)
- **Spec & pipeline:** [21 minimal `.craft.json` spec (current)](./references/21_craft_json_minimal_spec.md) · [22 Flow B-roll](./references/22_flow_broll.md) · [12 `ffmpeg-skill`](./references/12_ffmpeg_skill_42_tools_integration.md) · [30 FilmCraft control bridge](./references/30_filmcraft_control_bridge.md) · [27 Premiere recipes A/B/C](./references/27_premiere_recipes_to_filmcraft.md) · [23 `dviet` decisions & BACKLOG](./references/23_dviet_profile_decisions_and_backlog.md)
- **Evidence (read-only):** [06 frame forensics](./references/06_dviet_frame_by_frame_forensics.md) · [07 dual-channel forensics](./references/07_xuanart_and_dual_channel_forensics.md) · [08 `@haihoang` catalog](./references/08_haihoang_pattern_catalog_dviet.md) · [`dviet_19/INDEX.md`](./references/dviet_19/INDEX.md) (17 videos)
- **Historical:** [15 tiers & epistemic QA (v5.1)](./references/15_adaptive_tiers_and_epistemic_qa_v51.md) · [16 multicolour `S01..S18` (v5.2)](./references/16_v52_multicolor_4group_subtext_and_seamless_flow.md) · [17 Era-2 manifesto (v6.0)](./references/17_v60_dviet_era2_manifesto_architecture.md) · [18 `10×8` matrix (v7.0)](./references/18_v70_universal_studio_10x8_and_45582_microbridges.md)
- **v8.1 archive:** [31 Universal Cinema & Look S manual](./references/31_v81_universal_cinema_and_look_s_manual.md) (full text of every stub here)
- **v10 engines (Track A):** [32 autonomous `@__dviet` engine & discriminator (v8.0)](./references/32_v80_autonomous_dviet_engine_and_discriminator.md) · [33 luxury 3D typography shaders & icons (v8.3)](./references/33_v83_luxury_3d_typography_shaders_and_3d_icon_library.md) · [34 composable cross-industry & Style-DNA (v9.0)](./references/34_v90_composable_cross_industry_and_style_dna.md) · [35 subject-tracked kinetic & zero-voice-loss (v9.5)](./references/35_v95_subject_tracked_kinetic_and_zero_voice_loss.md) · [36 Google Flow 3D assets](./references/36_flow_3d_assets.md)
- **v11 unified modules:** [37 A-Roll/B-Roll, batch & studio helpers](./references/37_aroll_broll_and_batch.md) · [38 Auto-Footage CLIP B-roll](./references/38_auto_footage_clip.md) · [39 Video Style Trainer & metadata strip](./references/39_style_trainer.md) · [40 Track C EffectCraft SaaS/OPA Studio](./references/40_effectcraft_track_c.md)

### 2.8. Scripts index
Core tools: 2.2 · helpers: 2.3 · Track A engines: 1.3 · v11 unified modules: `scripts/production/` (A-Roll/B-Roll, batch, chroma, `open_in_app.py`, `fc_fast_patch.py`), `scripts/footage/` (`footage.py` CLIP B-roll), `scripts/effectcraft/` (Track C `.ecproj`), `scripts/tools/style_trainer.py`, `scripts/tools/strip_metadata.py` · vendored core `scripts/vendor/ovs_core/` (`edit_rules.py`, `spec_lint.py`, `audio_levels.py`, `audit_sfx.py`, `fc_build.py`, `fc_build_fast.py`, `fc_export.py`, `craftctl.py`; [`PROVENANCE.md`](./scripts/vendor/ovs_core/PROVENANCE.md)) + `scripts/vendor/fc_build_fast.py` + `data/yunet.onnx`. *Full text:* ref 31 §2.8.

## 3. Process
### 3.1. Preflight
Run `python3 ./scripts/env_status.py --strict` (verifies Node `>= 22`, headless Chrome, FFmpeg `libx264`/`prores_ks`/`qtrle`, FilmCraft `>= 0.13.0` + Xvfb driven via the `filmcraft_cli.py` control-bridge shim, venv imports, Whisper `small` cache, fonts, and `u2netp` matte). `install.sh` executes this check automatically. On a failure, follow 5.4.

### 3.2. Pre-ingest, Zero-Voice-Loss rough-cut
- **Track A:** `run_director.sh` / `auto_roughcut_vi.py --roughcut-mode strict_silence_only` trims ONLY pure dead air (`>= 0.45s`, `0` overlapping words, `voice_retention_ratio >= 0.995`, auto-passthrough on already-roughcut inputs) and aligns verified `--script-srt` onto Whisper word timings.
- **Track B:** optionally `silence_cut.py` / `speed_media.py` (`--fps 60` for Look S), never after a spec exists. *Full text:* ref 31 §3.2.

### 3.3. Probe and inspect the visual context
`probe_and_align.py --input <video_or_dir> --work <work> --tier auto` (or `--tier studio`), then open `assets_contact_sheet.jpg` and read `words_tl.json` (empty = no audio: stop and ask). Look S needs a 9:16 portrait A-roll (`look_s_render.py` refuses others, exit `2`). *Full text:* ref 31 §3.3.

### 3.4. Choose the look and lock the `10×8` cell
Look S unless the user explicitly asks for the `@__dviet` look (1.2); pick `F1..F10` × `S1..S8` + archetype, profile `default` / `dviet`, domain `HARD VETO` guards, Dual-Rail + Cranial Lock inside the L-Safe-Zone, chromatic policy, micro-bridges; plan SFX with `sfx_auto.py plan` (or `AUTO:<keyword>` + `--auto-sfx-dir`), BGM ducks with `duck_keyframes.py`, opener flicker with `flicker_schedule.py`. *Full text:* ref 31 §3.4.

### 3.5. Look S recipe
1. **Plan (`studio_recipe.py`):** lay the V21 12-scene pattern ([`24_studio_look_recipe.md`](./references/24_studio_look_recipe.md)) on `words_tl.json`: modes **A1** (Full-Head Studio Card), **A2** (Squircle PiP), **B** (Bottom-Flush Cutout), **P** (`#FAFAFA` polarity paper, `>= 2` scenes / `~14%`), **N** (Neon blackout), **S** (Silk numeral), **H** (B-roll hook + PiP). Template map: `skewed_3d_polaroid_trio`, `frosted_glass_bento_steps`, `isometric_3d_prompt_browser`, `kt11` (arc text around head).
2. **Render (`look_s_render.py --master`):** drives `init_hair_safe_wall_reference` -> `clean_aroll_preserve_hair_crown` -> scene cards/cutouts -> `pipe_encode_single_plate_fast` -> `compose_master_mp4_via_ffmpeg` (`1080×1920 @ 60fps`), with `md5`-deduped B-roll, automatic hook push/pan/glint & product-safe text placement, `--overlays-from-plan`, `--emit-overlays`, `--emit-scenes`.
3. **Framing & Compile:** pre-upscale `720p` inside the card (never FilmCraft `150-168%` scale); reject Left-Third `136%` crop unless source `>= 1080p` and head scale `<= 1.18x`. Compile the `.fcproj` mirror with `--audio-profile studio_14 --context --scenes --strict-rules` (2.4). Look S is **mp4-first** (see 3.8.1); the plates are composited once, by the master step (no overlay flag on the 4b base render).
**Look S full run (in this order; scene matrix, hook auto, pop-out, deliverables: ref 31 §3.5):**
<!-- RECIPE:look_s -->
*Generated from [`presets/recipe_look_s.json`](./presets/recipe_look_s.json) by `pfd_recipe.py --write`; do not edit by hand.*
1. **Probe:** `python3 ./scripts/tools/probe_and_align.py --input <aroll.mp4> --work <work> --tier auto` -> exit 0 (open assets_contact_sheet.jpg; empty words = no audio: stop and ask)
2. **Scene plan:** `python3 ./scripts/tools/studio_recipe.py --words <work>/words_tl.json --duration <duration_s> --out <work>/scenes.json` -> exit 0
3. **Beats:** `python3 ./scripts/tools/beats_from_words.py --words <work>/words_tl.json --beats beats.yaml --out <work>/beats.json` -> exit 0
4. **Plan + plates (fonts audited here):** `plan_dviet_kinetic_beat_schedule(beats, words, workspace_context=, scenes=)` saved as `<work>/plan.json`, then `render_kinetic_typo_batch(plan["batch_jobs"])` (3.6) -> exit 0
5. **4a Emit overlays (no video):** `python3 ./scripts/tools/look_s_render.py --scenes <work>/scenes.json --words <work>/words_tl.json --aroll <aroll.mp4> --work <work> --out <work>/base.mp4 --master --dry-run --overlays-from-plan <work>/plan.json --emit-overlays <work>/overlays_final.json --emit-scenes <work>/scenes_final.json [--broll-dir <broll_dir>]` -> exit 0
6. **RVM matte:** `python3 ./scripts/tools/matte_rvm.py --aroll <aroll.mp4> --out <work>/alpha.npy --report <work>/matte_report.json` -> exit 0 (only when scenes_final.json has a B, S, N or pop-out scene (model: $PFD_RVM_MODEL))
7. **4b Base render (no overlay flag):** `python3 ./scripts/tools/look_s_render.py --scenes <work>/scenes.json --words <work>/words_tl.json --aroll <aroll.mp4> --work <work> --out <work>/base.mp4 --master [--broll-dir <broll_dir>] [--alpha-npy <work>/alpha.npy]` -> exit 0
8. **Voice prep:** `python3 ./scripts/tools/voice_prep.py --input <aroll.mp4> --out <work>/voice_prep.wav --audio-profile studio_14 --report <work>/voice_prep.json` -> exit 0
9. **Spec:** `python3 ./scripts/tools/spec_from_plan.py --plan <work>/plan.json --words <work>/words_tl.json --media-dir <media_dir> --aroll <aroll.mp4> --voice <work>/voice_prep.wav --fps 60 --out <work>/spec.craft.json` -> exit 0
10. **Glue:** `python3 ./scripts/tools/look_s_glue.py --spec <work>/spec.craft.json --overlays <work>/overlays_final.json --base <work>/base.mp4 --scenes <work>/scenes_final.json --sfx-root <sfx_dir> [--bgm <bgm.wav> --bgm-gain -21] --out <work>/look_s.craft.json` -> exit 0
11. **Compile the .fcproj mirror:** `python3 ./scripts/tools/compile_and_verify.py --spec <work>/look_s.craft.json --out <out>/project.fcproj --work <work> --words <work>/words_tl.json --context <work>/workspace_context.json --scenes <work>/scenes.json --tier full --audio-profile studio_14 --strict-rules [--auto-sfx-dir <sfx_dir>]` -> exit 0
12. **Master (auto-runs master_gate):** `python3 ./scripts/tools/look_s_render.py --scenes <work>/scenes.json --words <work>/words_tl.json --aroll <aroll.mp4> --work <work> --out <out>/master.mp4 --master --overlays <work>/overlays_final.json --audio <work>/mix.wav [--broll-dir <broll_dir>] [--alpha-npy <work>/alpha.npy]` -> exit 0
13. **Deliver:** `python3 ./scripts/tools/master_gate.py --master <out>/master.mp4 --work <work> --publish <deliver_dir>` -> exit 0 (the only delivery path; exit 1 REJECTED / 2 input / 3 WAIVED copies nothing)
<!-- /RECIPE:look_s -->

### 3.6. Typography and web-cinema plates
Schedule with `typography_composer.plan_dviet_kinetic_beat_schedule(...)`, render `web_plate_builder.render_kinetic_typo_batch(...)` (`60fps` RGBA `.mov`, never `mode="still"` `.png`, `>= 64 px`), Typography v8.1 rotation (`FP1..FP6` × `PAL_*`, `sub_01..sub_10`, `max_consecutive = 1`), 3D props, then assemble `<project>.craft.json` with `spec_from_plan.py` or `v8_to_craft_spec.py` ([reference 21](./references/21_craft_json_minimal_spec.md)). *Full text:* ref 31 §3.6.

### 3.7. Compile and verify
Run the 2.4 compile command. Look S must pass `--audio-profile studio_14` (the default `platform` masters to `-16 LUFS`); pass `--words` (else Gate 3 is SKIPPED, not PASS), and `--strict-rules`; compile has no hook gate (`--hook-gates` / `--preview` / `--hook-mask` exit `2`: the hook motion rule R4a runs in `master_gate.py` on the master). Compile measures `base.mp4` and `mix.wav`, never the master: compile VERIFIED alone is not delivery. Read `EDITOR-REPORT.md` and open `qa_contact_sheet.jpg`. Track A output never passes through this step (1.3). *Full text:* ref 31 §3.7.

### 3.8. Hand-off
#### 3.8.1. Rule A1
- **Rule A1:** deliver the editable `.fcproj`; export an `.mp4` only when the user asks or in draft mode via `python3 ./scripts/tools/fc_export.py IN.fcproj OUT.mp4` (`-sn`, metadata stripped).
- **Look S, v8.1 & v10.0 Dual-Deliverable Bridge (declared Rule A1 exception):** deliver BOTH the `60fps` Broadcast Master `.mp4` (`-14.0 LUFS`, metadata stripped) AND the editable `.fcproj` mirror (`run_director.sh --export-fcproj`, `v8_compositor_fx.py --export-fcproj`, or `look_s_render.py --master` + `compile_and_verify.py`). Look D follows strict Rule A1. A failed gate means no delivery (5.4).
- **Delivery = `master_gate.py --publish <deliver_dir>`, nothing else:** it re-checks the master against every rendered rule of [`rules_ledger.json`](./presets/rules_ledger.json), strips metadata, re-hashes, writes `<master>.verdict.json` and copies only on `VERIFIED` or `DONE_WITH_CONCERNS`. Compile VERIFIED alone is not delivery; never hand over `base.mp4`, a preview or a re-encode.

#### 3.8.2. Gate 7b (brain-triggered, shift once)
On an exported MP4: `qa_sync.py --video EXPORTED.mp4 --spec X.craft.json` -> `sfx_shifts.json`; if you agree, `sfx_shift.py` **once** to a NEW spec, recompile, measure again. *Full text:* ref 31 §3.8.2.

#### 3.8.3. B-roll
`broll_from_video.py analyze` -> English prompts -> `check-prompts` against the one lint contract [`broll_lint_contract.json`](./presets/broll_lint_contract.json); AI B-roll is never proof (`R200`). Google Flow: [22](./references/22_flow_broll.md) (B-roll), [36](./references/36_flow_3d_assets.md) (3D assets). *Full text:* ref 31 §3.8.3.

## 4. Rules and guardrails
### 4.1. Iron laws
1. **Strict `9:16` Default & Zero-Voice-Loss:** Always render `1080×1920 @ 60fps` (`16:9` only on explicit prompt); never drop spoken words (`abs(out_dur - in_dur) <= 0.15s` / `dropped_word_count == 0`).
2. **100% Verbatim Typography + Simultaneous 3D/B-Roll Companion:** Every spoken sentence renders verbatim (`kt01..kt34` or `sub_01..sub_10`, `>= 64px`, `0px` ugly black strokes, `134/134` VN NFC, `padding-top >= 0.30em`) paired with a contextual 3D icon/prop or composited B-roll (`0%` face/hair occlusion, TikTok L-Safe-Zone + Cranial Lock).
3. **Domain `HARD VETO` & Honesty:** Enforce `CRI-100 Tooth Lock`, `Skin-Tone Guard`, `Hand Safe-Box`, `R200 Claim-Gate`, `warm_film_burn_veto`, FilmCraft `wgpu` guard (`opacity.blend != 0` -> disable `drop_shadow`), and strip EXIF/XMP/C2PA metadata on every exported `.mp4`/`.jpg`/`.png`. *Full text (all 7 laws of v8.1):* ref 31 §4.1.

### 4.2. Gates and where each is enforced
An error blocks delivery until the cause is fixed; never loosen a limit. **Enforced by** says who stops the run: **compile** = `compile_and_verify.py` gate (FAIL stops the build) · **library** = a function the brain must call on the plan and act on (nothing calls it for you: `studio_recipe.check_hook` / `check_pacing` / `check_source_reuse`, `motion_gate` metric functions) · **qa_sync** = `qa_sync.py` exits `1` · **master_gate** = `master_gate.py` exits `1` (REJECTED), `2` (input / binding) or `3` (WAIVED) on the master itself; `look_s_render.py --master` runs it and propagates the code · **plate block** = `web_plate_builder.render_web_plates_batch` raises and renders nothing. Hook, pacing, pop-out and text tables: ref 31 §4.2 and [28](./references/28_hook_first_5s_and_pacing.md).

### 4.3. Promise classes A / B / C (what the director may promise)
| Class | May promise | Examples (see [`references/27_premiere_recipes_to_filmcraft.md`](./references/27_premiere_recipes_to_filmcraft.md) & [`references/23_dviet_profile_decisions_and_backlog.md`](./references/23_dviet_profile_decisions_and_backlog.md)) |
|---|---|---|
| **A (Native)** | Yes, in `.fcproj` spec | RGB fringe, vertical flip, warp, static wall text (`corner_pin`), native transitions, `Vec2 Bezier` tracked clips |
| **B (Pre-rendered Plate)** | Yes, state as RGBA plate | `kt01..kt34` 60fps HTML5 plates, silhouette flicker (`flicker_schedule.py`), clone on static camera, pop-out card, 3D PBR/icon overlays |
| **C (Not Feasible)** | **No** — offer Class B approx | Arbitrary Object Mask quality (only `u2netp`/RVM matte), Mocha-class occluded planar tracking, native Time Displacement |

### 4.4. `@__dviet` evidence rules
The truth source is **17 measured videos** in [`references/dviet_19/INDEX.md`](./references/dviet_19/INDEX.md) (folder name kept); decisions and BACKLOG in reference 23. Numbers flagged *estimate* / `[ƯỚC]` are not standards and one channel is never a platform rule. *Full text:* ref 31 §4.4.

## 5. QA and error handling
### 5.1. Gate catalogue
`compile_and_verify.py` Gates 1–8: mechanical sanitizer · spec lint · editorial rules (3B Cranial, 3C anti-template, CRI-100) · FilmCraft compile · post-FX + contact sheet · loudness · SFX integrity (7b via `qa_sync.py`) · epistemic verdict (`compile_verdict`; the deliverable verdict is `master_gate.py`'s, 5.2). Plus `style_match_critic.py` (`0–100` + `v95_continuity_audit`, Track A's only built-in check). Plan-level gates of 4.2 are not in this list. *Full text:* ref 31 §5.1.

### 5.2. Rendered gates (`master_gate.py`)
`look_s_render.py --master` runs `master_gate.py` on the delivered file itself (every `rendered_*` rule of [`rules_ledger.json`](./presets/rules_ledger.json): binding, text clearance, contrast, hook motion, flash, luma legal, B-roll, matte, loudness, audio binding, mirror parity); exit `0` VERIFIED / DONE_WITH_CONCERNS, `1` REJECTED, `2` input or binding error, `3` WAIVED. `python3 ./scripts/tools/motion_gate.py VIDEO [--mask x0,y0,x1,y1] [--t0 0 --t1 3.4] [--fps 30] [--flash]` stays a diagnostic (Track A, 1.3). *Full text:* ref 31 §5.2.

### 5.3. Sync QA (Gate 7b)
A `qa_sync.py` row with `block: true` (sound `> 0.1 s` before the picture) never passes; shift once (3.8.2). *Full text:* ref 31 §5.3.

### 5.4. Error handling and escalation
- **Mandatory Visual QA:** always visually inspect `qa_16frames_*.jpg` / `qa_contact_sheet.jpg` via image reader before delivery.
- **Waivers (the agent never writes `work/waivers.json`; only the user does):** an escape flag makes the build WAIVED (exit `3`, `--publish` refused) unless the user wrote a matching `{rule, flag, approved_by: "user", date, quote}` entry in `work/waivers.json`; it then delivers as DONE_WITH_CONCERNS, never VERIFIED. Ask the user and quote their words. Waiver flags (rules): `look_s_render.py --allow-broll-reuse` (R5a, R5b) · `look_s_render.py --no-broll-artifact-scan` (R5a, R5b) · `look_s_render.py --no-hook-motion` (R4a) · `look_s_render.py --no-product-safe-text` (R1d) · `look_s_render.py --no-stage-fallback` (R1d) · `look_s_render.py --no-voice-guard` (R9a) · `spec_from_plan.py --no-voice-track` (R3a, R3b) · `audio_levels.py check --allow-skip` (R3b) · `filmcraft_cli.py --allow-offline` (R9c) · `auto_dviet_director.py --no-export-fcproj` (R9c) · `run_director.sh --no-export-fcproj` (R9c).
- **A failed gate blocks delivery** until the root cause is fixed; never deliver a `REJECTED` or unverified build without saying so. Escalate to the user when the footage cannot meet a veto. *Full text (preflight, Chrome/Node, FilmCraft, ffmpeg):* ref 31 §5.4.
