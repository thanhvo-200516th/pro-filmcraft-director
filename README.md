# Pro FilmCraft Director (`pro-filmcraft-director` · v10.0.0)

Bộ Skill Đạo diễn & Biên dịch Hậu kỳ Video Dọc `9:16` (`1080×1920 @ 60fps`, hỗ trợ `16:9` opt-in khi có yêu cầu rõ) **Dual-Power Architecture** cho đa ngành phi-SaaS: hợp nhất trọn vẹn **Động cơ Composable 1-Lệnh (`v9.0`–`v9.5`)** và **Động cơ Universal Cinema Look S / Look D & TikTok L-Safe-Zone (`v8.0`–`v8.1`)** để xuất song song **MP4 master 60fps (`-14.0 LUFS`, `<= -1.2 dBTP`, xóa metadata)** và **Project FilmCraft gốc (`.fcproj`) chỉnh sửa trực tiếp trên timeline**.

- **Bàn giao kép Look S / v10.0 (Option A1 Full-Head Cards · Option A2 `squircle` PiP · Option B Bottom-Flush Cutout):** dựng **MP4 master** kèm **`.fcproj`** chuẩn profile âm thanh `studio_14` theo công thức [`references/24_studio_look_recipe.md`](references/24_studio_look_recipe.md) và bản lưu trữ toàn văn [`references/31_v81_universal_cinema_and_look_s_manual.md`](references/31_v81_universal_cinema_and_look_s_manual.md). Quy tắc bàn giao (Rule A1) nằm tại `SKILL.md` mục 3.8.1.

---

## 0. Điểm Nổi Bật Phiên Bản `v10.0.0` (Hợp Nhất Dual-Power `v9.5.0` + `v8.1.0`)

### A. Động cơ Composable Cross-Industry 1-Lệnh (`run_director.sh` · `scene_graph_compiler.py`)
1. **Chạy 1 lệnh duy nhất trên Antigravity & Claude Code (`scripts/run_director.sh`):**
   - Tự động nhận diện `~/.venvs/video-skills/bin/python3`, khóa mặc định `9:16`, bật `--roughcut-mode strict_silence_only` (Zero-Voice-Loss: chỉ cắt khoảng lặng thuần `>= 0.45s`, `0` từ bị cắt, tự passthrough file đã rough-cut và khớp `--script-srt` chuẩn chính tả), bật `--subject-track` và `--export-fcproj`.
2. **7 Hộp Style-DNA (`styles/*.dna.json`) + 10 Industry Packs Phi-SaaS (`packs/industries/*.pack.json`) + `6,720` Phong Cách 5 Trục:**
   - 7 Style-DNA: `vuotaiai_kinetic_hud`, `xuanart_motion_glass`, `vinhomes_3d_spatial`, `dviet_signature`, `podcast_amber_orbit`, `fnb_asmr_macro`, `skincare_clinical_d65` + bộ học tự động từ video mẫu [`scripts/tools/learn_from_reference.py`](scripts/tools/learn_from_reference.py).
   - 10 ngành chính phi-SaaS (`skincare_beauty`, `fnb_culinary`, `real_estate`, `dental_medical`, `fashion_apparel`, `ecom_tactile_review`, `finance_investing`, `education_coaching`, `storytelling_vlog`, `faceless_explainer`; `saas_tech` đánh dấu `opt_in_only: true`).
   - [`scripts/composable_primitives_engine.py`](scripts/composable_primitives_engine.py) (`7×8×5×6×4 = 6,720` tổ hợp + 8 LUT/grade ngành + Claim/CRI-100 Guard), [`scripts/lane_d_sandbox_runner.py`](scripts/lane_d_sandbox_runner.py) (hộp cát HTML5 tùy biến + cổng thăng hạng), [`scripts/tools/style_match_critic.py`](scripts/tools/style_match_critic.py) (giám khảo `0–100` + `v95_continuity_audit`).
3. **34 Khuôn Chữ Động (`kt01..kt34`), 3-Mode Bám Chủ Thể & 18 Icon 3D Ngoại Tuyến:**
   - [`scripts/kinetic_motion_v95.py`](scripts/kinetic_motion_v95.py) (`kt29..kt34`: char/word/sentence reveals, vòng cung đỉnh đầu `<textPath>`, Liquid-Glass 5 lớp 45°, HUD tìm khung, shape-mask entrances) + [`scripts/subject_motion_tracker.py`](scripts/subject_motion_tracker.py) (OpenCV 5.0 `YuNet` 3 chế độ `bg_planar`, `head_spring`, `hand_flank_anchors` xuất `Vec2 Bezier` `.fcproj v17`).
   - [`scripts/assets_3d_icon_library.py`](scripts/assets_3d_icon_library.py) (18 icon 3D ngoại tuyến `kt28_3d_icon_showcase_callout`), 8 shader kim loại 3D (`kt27_luxury_metallic_3d_hero`), gói BĐS 3D (`kt23..kt26`, gồm `kt26_3d_barchart_pill_shift`), di sản `@__dviet` / `podcast_amber_orbit` (`auto_dviet_director.py`, `dviet_style_discriminator.py`), và bộ kiểm tra `134/134` dấu Việt NFC (`scripts/font_vietnamese_guard.py`).

### B. Động cơ Universal Multi-Industry Cinema & Look S / Look D (`v8.1.0`)
1. **Vùng An Toàn chữ L chuẩn TikTok (`presets/platform_safe_zones.json`):** khóa `x: 120..840, y: 360..1216` và góc trên `x: 120..960, y: 252..360` + `clamp_to_l_safe_zone()` tránh hoàn toàn thanh icon phải & caption đáy TikTok.
2. **Typography v8.1 (`presets/typography_v81_presets.json`, `verbatim_caption_rail.py`, `cinema_widgets_v8.py`):** 6 cặp font Việt NFC (`FP1..FP6`), 8 bảng màu Gradient + Optical Glow (`PAL_*`, 0px viền đen), 10 chế độ Text Phụ luân phiên (`sub_01..sub_10`, `max_consecutive = 1`, phủ 100% lời thoại).
3. **46 Vật Thể 3D Theo 17 Ngành (`presets/assets_3d_catalog.json`):** 28 prop WebGL2 Cook-Torrance PBR ngoại tuyến (`scripts/tools/local_3d_props.py`) + 18 prop photoreal Google Flow (`scripts/tools/flow_3d_assets.py`) + hình khối vector động (`scripts/tools/vector_shape_plates.py`).
4. **Look S Compositor, YuNet Tracking & Cầu Nối FilmCraft 8 Cổng:** `subject_tracker.py`, `look_s_render.py`, `fast_studio_compositor.py`, `v8_compositor_fx.py --export-fcproj`, `v8_to_craft_spec.py`, và `compile_and_verify.py` (8 cổng kiểm định `Gates 1–8` + vendored `scripts/vendor/ovs_core/`).

### Chạy Nhanh `v10.0.0`
```bash
# 1. Luồng 1-Lệnh Composable Cross-Industry (mặc định 9:16, 0% cắt voice, bám chủ thể, xuất MP4 + .fcproj)
bash ./scripts/run_director.sh \
  --input <raw_or_roughcut.mp4> --out-dir <out_dir> \
  --industry <storytelling_vlog|real_estate|skincare_beauty|fnb_culinary|dental_medical|fashion_apparel|ecom_tactile_review|finance_investing|education_coaching|faceless_explainer> \
  --style-dna ./styles/vuotaiai_kinetic_hud.dna.json \
  [--script-srt <clean.srt>] [--broll-dir <dir>] [--icons-dir <dir>] [--gear master]

# 2. Luồng Modular Universal Cinema v8.1 / Look S (MP4 60fps + FilmCraft .fcproj)
PY=~/.venvs/video-skills/bin/python3
$PY scripts/tools/subject_tracker.py --input raw.mp4 --out work/subject_track.json --sample-fps 15 --out-fps 60
$PY scripts/tools/verbatim_caption_rail.py --words work/words_tl.json --out work/caption_rail_v81.json --style-rotate
$PY scripts/tools/local_3d_props.py render --manifest work/props_manifest.json --out-dir work/props3d
$PY scripts/tools/v8_compositor_fx.py --plan work/v81_edit_plan.json --out out/master_60fps.mp4 --export-fcproj out/project.fcproj --aspect 9:16 --fps 60
```

---

## 1. Lịch Sử Phiên Bản (Tóm Lược)

- **`v9.5.0` → `v10.0.0`:** Hợp nhất nhánh Composable Cross-Industry (`v9.0`–`v9.5`: `run_director.sh`, 7 Style-DNA, 10 non-SaaS packs, 6,720 styles, `kt01..kt34`, 18 3D icons, OpenCV 5.0 YuNet 3-mode tracker, Zero-Voice-Loss `strict_silence_only`) với nhánh Universal Cinema (`v8.0`–`v8.1`: TikTok L-Safe-Zone, Typography `FP1..FP6`/`PAL_*`/`sub_01..sub_10`, 46 PBR/Flow 3D props, Look S/Look D 8-Gate Compiler); lưu trữ toàn văn đặc tả `v8.1.0` tại [`references/31_v81_universal_cinema_and_look_s_manual.md`](references/31_v81_universal_cinema_and_look_s_manual.md).
- **`v8.0.0` → `v8.1.0`:** Hợp nhất 4 kênh mẫu (`@tng.vinhomes8`, `@vuotaiai`, `@__dviet`, `@xuanart.visual`), Vùng An Toàn chữ L TikTok, Typography v8.1, kho 46 vật thể 3D 17 ngành (`local_3d_props.py`, `flow_3d_assets.py`), cầu nối `v8_to_craft_spec.py` + `v8_compositor_fx.py --export-fcproj`.
- **`v7.6.0` → `v7.9.4`:** Look S (`Option A1/A2/B`, `studio_14`, [`references/24_studio_look_recipe.md`](references/24_studio_look_recipe.md)), `look_s_render.py`, `studio_recipe.py`, `motion_gate.py`, hook `0–3.4 s` tự đẩy/lia/glint + product-safe text, ngưỡng chữ `64 px`, trần flash WCAG (`<= 220` luma, `<= 3/s`), một hợp đồng lint B-roll (`presets/broll_lint_contract.json`).

## 1a. Phiên Bản `v7.5.0` & Nền Tảng Cốt Lõi (Giữ Nguyên)

- **Độ to TikTok & NLE ([`references/25_loudness_tiktok_vs_nle.md`](references/25_loudness_tiktok_vs_nle.md)):** `--audio-profile platform | studio_14 | tiktok_loud` (`tiktok_loud` = `-12 LUFS`, `-1.0 dBTP`, BGM dưới giọng `14 dB`; `studio_14` = `-14.0 LUFS`, `-1.2 dBTP`).
- **Keyframes Ducking & Flicker & Control Bridge:** [`scripts/tools/duck_keyframes.py`](scripts/tools/duck_keyframes.py) (4-point ducking + vacuum `-32 dB` cách nhau `>= 20 s`), [`scripts/tools/flicker_schedule.py`](scripts/tools/flicker_schedule.py), [`scripts/tools/filmcraft_cli.py`](scripts/tools/filmcraft_cli.py) ([`references/30_filmcraft_control_bridge.md`](references/30_filmcraft_control_bridge.md)).
- **Chuỗi Font Việt & Bảng Trung Thực A/B/C:** [`references/26_dviet_fonts.md`](references/26_dviet_fonts.md) và [`references/27_premiere_recipes_to_filmcraft.md`](references/27_premiere_recipes_to_filmcraft.md) cùng [`references/23_dviet_profile_decisions_and_backlog.md`](references/23_dviet_profile_decisions_and_backlog.md) + [`references/dviet_19/INDEX.md`](references/dviet_19/INDEX.md).

---

## 2. Cấu Trúc Thư Mục

```text
pro-filmcraft-director/
├── SKILL.md                                   # Hợp đồng Progressive Disclosure v10.0.0 (< 20 KB)
├── README.md                                  # Tổng quan Dual-Power v10.0.0, hướng dẫn cài đặt & kiểm thử
├── install.sh                                 # Symlink ~/.gemini & ~/.claude, preflight env_status, chạy test suite
├── requirements.txt                           # Gói Python & ghi chú hệ thống (Node >=22, Chrome, FFmpeg, FilmCraft, Xvfb)
├── data/                                      # text_vi.json (1199 cặp glue NFC), yunet.onnx (OpenCV 5.0), Haar Cascade
├── styles/                                    # 7 hộp Style-DNA (*.dna.json)
├── packs/industries/                          # 10 Industry Packs phi-SaaS chính + saas_tech (opt_in_only: true)
├── presets/                                   # 20 catalog JSON (Typography v8.1, 46 3D Assets, TikTok L-Safe-Zone, Luxury 3D...)
├── references/                                # Tài liệu 01..31 (gồm 31_v81_universal_cinema_and_look_s_manual.md) + dviet_19/
├── scripts/
│   ├── run_director.sh                        # Điểm chạy 1-Lệnh cho Antigravity & Claude Code
│   ├── env_status.py                          # Preflight môi trường (Node >=22, Chrome, FFmpeg, FilmCraft, Xvfb, matte, fonts)
│   ├── web_cinema_plate_engine.mjs            # Động cơ HTML5/CSS3/SVG/WebGL2 60fps @2x (Node >=22 + Chrome CDP)
│   ├── composable_primitives_engine.py        # 5 trục trực giao (6,720 styles) + 8 color grades + claim/CRI-100 guard
│   ├── kinetic_motion_v95.py                  # Khuôn chữ động bám chủ thể kt29..kt34
│   ├── subject_motion_tracker.py              # OpenCV 5.0 YuNet 3-mode tracker (bg_planar, head_spring, hand_flank_anchors)
│   ├── assets_3d_icon_library.py              # 18 icon 3D ngoại tuyến cho 10 ngành phi-SaaS
│   ├── luxury_typo_3d_shaders.py              # 8 shader chữ kim loại/kính 3D (kt27)
│   ├── font_vietnamese_guard.py               # Kiểm duyệt binary cmap 134/134 dấu tiếng Việt NFC
│   ├── auto_roughcut_vi.py                    # Cắt khoảng lặng strict_silence_only (0% cắt voice) + khớp .srt
│   ├── lane_d_sandbox_runner.py               # Hộp cát HTML5 tùy biến + Promotion Gate
│   ├── studio_audio_sfx_engine.py             # 20 SFX 48kHz + BGM tổng hợp + mix -14.0 LUFS
│   ├── dviet_smooth_camera_engine.py          # Camera Bezier mượt, zoom preset, C4, radial blur, LayeredFrameCompositor
│   ├── vendor/                                # ovs_core/ (PROVENANCE.md, rules.json) + fc_build_fast.py nội bộ
│   └── tools/                                 # Bộ CLI đầy đủ: scene_graph_compiler, learn_from_reference, style_match_critic,
│                                              #   auto_dviet_director, dviet_style_discriminator, v8_compositor_fx, v8_to_craft_spec,
│                                              #   local_3d_props, flow_3d_assets, cinema_widgets_v8, verbatim_caption_rail,
│                                              #   vector_shape_plates, subject_tracker, probe_and_align, web_plate_builder,
│                                              #   typography_composer, visual_blocks, fast_studio_compositor, compile_and_verify,
│                                              #   look_s_render, studio_recipe, motion_gate, dviet_text, silence_cut, speed_media,
│                                              #   sfx_auto, qa_sync, sfx_shift, spec_from_plan, broll_from_video, filmcraft_cli,
│                                              #   flicker_schedule, duck_keyframes, fc_export
├── templates/edit_plan_viewer.html            # Trình duyệt xem & duyệt Edit Plan
└── tests/                                     # 28 bộ kiểm thử (v7.3 → v7.9.4 + v8.0 + v9.0 + v9.5)
```

---

## 3. Yêu Cầu Môi Trường, Cài Đặt & Kiểm Thử

- **Yêu cầu:** Python 3.10+ (`~/.venvs/video-skills`), Node.js `>= 22`, Chrome/Chromium headless, FFmpeg/ffprobe `6.1+` (`libx264`, `prores_ks`, `qtrle`), FilmCraft `>= 0.13.0` + Xvfb, matte `u2netp` (`~/.rembg/models/u2netp/u2netp.onnx`), font Việt NFC (`Be Vietnam Pro`, `Playfair Display`). Biến môi trường chính: `PFD_FONT_DIR`, `PFD_CACHE_DIR`, `CHROME_BIN`, `NODE_BIN`, `FFMPEG_BIN`, `PFD_MATTE_MODEL`, `CRAFT_DISPLAY`, `FILMCRAFT_VENV_PYTHON`, `HF_HOME`.

```bash
# Cài đặt symlink, preflight env_status & chạy toàn bộ bộ kiểm thử (timeout 900s/test)
bash ./install.sh

# Chạy nhanh 4 bộ kiểm thử lõi (v7.3 + v8.0 + v9.0 + v9.5)
bash ./install.sh --fast

# Chạy thủ công từng bộ test
~/.venvs/video-skills/bin/python3 tests/test_dviet_docs.py
~/.venvs/video-skills/bin/python3 tests/test_skill_v80.py
~/.venvs/video-skills/bin/python3 tests/test_skill_v90.py
~/.venvs/video-skills/bin/python3 tests/test_skill_v95.py
```
