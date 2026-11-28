# v8.0 Reference — 1-Command Autonomous `@__dviet` Engine, 4-Plane Z-Depth Light-Wrap, Kodak 2383 & Closed-Loop Style Discriminator

Official technical manual for **`pro-filmcraft-director` v8.0.0**, upgrading the skill from a manual multi-step toolkit (`v7.3`, `79.31/100` parity) into a **100% portable, self-contained, 1-command autonomous `@__dviet` video director & closed-loop style trainer (`>= 90/100` `@__dviet` parity)**.

---

## 1. Root-Cause Resolution: `v7.3` (`79.31/100`) vs. `v8.0` (`>= 90/100`)

Empirical calibration across `@__dviet`'s 19-video (`45,582`-frame) corpus exposed 6 structural bottlenecks in `v7.3`:
1. **Eliminated Flat Webcam Boxes on White Slides (`0.0%` in `@__dviet`):** `ST03_FULL_CANVAS_LIGHT_EXPLAINER` renders 100% full-canvas 3D Studio Web Plates (`frosted_glass_bento_steps`, `isometric_3d_prompt_browser`, `skewed_3d_polaroid_trio`) over `#EEF4EA` / `#FAFAFA` architectural paper with **zero** rectangular bedroom speaker cards.
2. **Eliminated Corner Squircle PiP Windows & 360° Neon Silhouette Strokes (`0.0%` in `@__dviet`):** Replaced Zoom/Loom corner webcam boxes and artificial 360° laser strokes with **4-Plane Z-Depth Sandwiching (`Z0 -> Z1 -> Z2 -> Z3`)** and **Physical Directional Optical Light-Wrap (`compute_directional_typo_lightwrap`)**.
3. **True Kodak 2383 Cool Pine-Teal Shadow Split & Single-Pass BT.709 Range:** `apply_dviet_kodak2383_film_grade` cools non-skin shadows into Pine-Teal (`Cr - Cb` in `[-7.5, +4.0]`) while locking warm natural skin tones (`105°..135.8°` vectorscope) and removing duplicate `lutyuv 16..236` black-toe clamping.
4. **Expanded `60fps` Kinetic Catalog (`kt01..kt16`):** Added `kt13_zdepth_giant_editorial_sandwich` (`152–212px` behind-subject `Z1`), `kt14_luminance_blend_invert_kinetic` (`difference` / `exclusion` / `overlay_guarded`), `kt15_clone_wall_3d_strobe_hook` (perspective `850px` 2-frame RGB strobe), and `kt16_shutter_polaroid_flash_finisher` (`4f` flash -> `4f` X-Ray negative invert -> `-3.5°` `#F5F2EB` Polaroid freeze with hero `snapshot_data_uri`).
5. **100% Self-Contained Studio Audio & Foley (`studio_audio_sfx_engine.py`):** Synthesizes 20 deterministic `48kHz / 24-bit` organic SFX + procedural Rhodes/sub-bass BGM fallback, phase-locks chorus downbeats (`0.0ms`), sweeps `-24 dB/oct` Bark Underwater LPF (`380Hz -> 18kHz`) into `-inf dB` `bgm_stops` silence vacuums, enforces `10–16 / 40s` SFX restraint (`200ms` sonic mutex), and masters to `-14.0 LUFS / <= -1.2 dBTP`.
6. **Closed-Loop Style Discriminator (`dviet_style_discriminator.py`):** Evaluates 6 orthogonal pillars (`S1..S6`) in both **Blind Signal Mode** and **Plan+Words Mode**, emitting surgical `auto_repair_patch` directives for `apply_discriminator_auto_repair` until both modes score `>= 88.0/100` (`PASS`).

---

## 2. 6-Stage Autonomous Pipeline (`scripts/tools/auto_dviet_director.py`)

```bash
python3 scripts/tools/auto_dviet_director.py \
  --input <raw_video_or_dir_or_fcproj> \
  --out-dir <output_directory> \
  [--broll-dir <broll_directory>] \
  [--bgm <optional_bgm_audio>] \
  [--words-json <optional_cached_words.json>] \
  [--style dviet_signature] \
  [--color-world emerald_cream_7707] \
  [--max-train-iters 2] \
  [--gear master|draft] \
  [--export-fcproj]
```

| Stage | Engine Module | Key Mathematical & Optical Invariants |
|---|---|---|
| **Stage 1 · Ingest & Zero-Drift Rough-Cut** | `auto_roughcut_vi.py` + `probe_and_align.py` | Runs `faster-whisper` (`int8` + `S04` `20ms` RMS tightening) when `--words-json` is omitted; prunes standalone Vietnamese fillers (`"ờ"`, `"à"`, `"ừm"`, `"kiểu như là"`) & retake stutters (`>=0.85`); protects unreleased `-p/-t/-c/-ch/-ng` codas (`pad_in=65ms, pad_out=85ms`); maps `800 samples/frame @ 60fps/48kHz` (`envelope_r >= 0.995`, `drift <= 25ms`); calibrates dynamic rig (`calibrate_aroll_rig_geometry`). |
| **Stage 2 · 6-State Wave-Pacing Plan** | `dviet_state_machine_planner.py` | Schedules `ST01..ST06` with `shot_dur_cv >= 0.42`, `>=82%` Velvet Glides (`2.6–5.2s`), `Zoom-Out : Zoom-In >= 2.2 : 1`, `1/3` Asymmetric Reframe (`±95..135px`), grammar-aware Vietnamese `extract_semantic_hero_phrase_vi` (`text_vi.json` `1,199+` compound protection + `0` dangling prepositions), `detect_broll_text_safe_zone` (`19×19` Top-Hat + Sobel/Canny `380px` safe window & `>65%` graphic-card suppression), `15–28%` clean breathing frames, and `10–16 / 40s` organic SFX (`>=200ms` mutex). |
| **Stage 3 · Parallel `60fps` Web-Cinema Plates** | `web_plate_builder.py` + `web_cinema_plate_engine.mjs` | Multi-tab CDP parallel render of `kt01..kt16` (`kt13` `972px` horizontal safe-margin auto-fit / 2-line wrap so `0` glyphs touch `x < 44` or `x > 1036`) + Full-Canvas `ST03` 3D Studio Plates (`0` speaker box, `0` corner PiP, `0` `ALL CAPS KICKER`), capturing a graded speaker hero portrait (`snapshot_data_uri`) for `kt16`. |
| **Stage 4 · Self-Contained `-14 LUFS` Audio** | `studio_audio_sfx_engine.py` | 20 cached procedural `48kHz/24-bit` SFX (`~/.cache/pro-filmcraft-director/sfx_v80/`), procedural `@__dviet` groove BGM fallback, `380Hz -> 18kHz` Bark LPF sweep, `-inf dB` `bgm_stops` vacuum, `180Hz` LR4 2-stem voiceover carve, `R217` `5ms` crest-lag alignment, `verify_voice_envelope_sync` (`r >= 0.99`). |
| **Stage 5 · 4-Plane Z-Depth + Light-Wrap** | `fast_studio_compositor.py` + `dviet_smooth_camera_engine.py` | Dynamic `clean_aroll_preserve_hair_crown` (row-percentile head dome + `MORPH_CLOSE` dark coat-rack/outlet & `MORPH_OPEN` bright switch Telea inpaint strictly above/outside `person_dome`) -> `SmoothCameraTrack` `C²` zoom -> `apply_dviet_kodak2383_film_grade` -> `ST01` 2-frame Clone Strobe -> `u2netp` decontaminated `Z2` matte + `compute_directional_typo_lightwrap` (`1.4px` head / `29px` chest feather) -> `generate_edge_optical_film_burn_mp4` -> `compose_master_depth_sandwich_ffmpeg` (`-sn`, stripped metadata) + relative-path portable `.fcproj` (`schema_version: 17`). |
| **Stage 6 · Closed-Loop Style Training** | `dviet_style_discriminator.py` | Scores Master `.mp4` in both Blind & Plan+Words modes across `S1..S6`. If `composite < 88.0` or `min(S1..S6) < 80.0`, applies `apply_discriminator_auto_repair`, re-renders dirty SHA-cached components, and logs winning priors to `~/.cache/pro-filmcraft-director/dviet_policy_priors.jsonl`. |

---

## 3. 6-Pillar `@__dviet` Style Discriminator (`S1..S6` Weights & Targets)

- **`S1_pacing_camera_c2` (`18%`):** Semantic ASL (`1.9–12.8s`), Velvet Glide share (`>=68%`), Wave-Pacing `CV >= 0.36`, LK optical-flow `C²` smoothness, framing variance.
- **`S2_kinetic_typography_60fps` (`22%`):** `60fps` progressive glyph onset (`0` static PNG bricks), 3-zone entropy (`Upper` / `Mid` / `Chest >= 34%`), top-slot occupancy `<= 32%`, syllable sync (`<= 220ms`).
- **`S3_zdepth_hair_framing` (`20%`):** `0%` face-core glyph overlap, preserved convex hair crown, `0%` flat webcam box on white slide, `0%` corner Squircle PiP, `0%` 360° neon contour stroke.
- **`S4_kodak2383_chroma_blend` (`14%`):** Pine-Teal cool shadow cast (`Cr - Cb` in `[-7.5, +4.0]`), natural skin vectorscope (`105°..135.8°`), unclipped black toe (`P05` in `[0, 14]`), top-2 hue concentration `>= 56%`, polarity luma span `>= 44`.
- **`S5_audio_lpf_drop_foley` (`16%`):** Studio loudness (`-14.0 ± 0.75 LUFS`, `<= -1.05 dBTP`), vocal clarity SNR, Bark LPF centroid jump (`>= 950 Hz` or `1.68x`) + pre-drop vacuum dip (`<= -8.5 dB`), restrained foley (`4–20 / 40s`).
- **`S6_visual_arc_hook_clutter` (`10%`):** `<= 0.40s` hook motion energy, 4-act luma/DR progression, clean zero-overlay breathing frames (`11%–62%`), shutter flash / Polaroid finisher.
