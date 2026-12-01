# Pro FilmCraft Director (`pro-filmcraft-director` · v10.0.0)

Bộ Skill Đạo diễn & Biên dịch Hậu kỳ Video Dọc `9:16` (`1080×1920 @ 60fps`, hỗ trợ `16:9` opt-in khi có yêu cầu rõ) **Dual-Power Architecture** cho đa ngành phi-SaaS: hợp nhất trọn vẹn **Động cơ Composable 1-Lệnh (`v9.0`–`v9.5`)** và **Động cơ Universal Cinema Look S / Look D & TikTok L-Safe-Zone (`v8.0`–`v8.1`)** để xuất song song **MP4 master 60fps (`-14.0 LUFS`, `<= -1.2 dBTP`, xóa metadata)** và **Project FilmCraft gốc (`.fcproj`) chỉnh sửa trực tiếp trên timeline**.

- **Bàn giao kép Look S / v10.0 (Option A1 Full-Head Cards · Option A2 `squircle` PiP · Option B Bottom-Flush Cutout):** dựng **MP4 master** kèm **`.fcproj`** chuẩn profile âm thanh `studio_14` theo công thức [`references/24_studio_look_recipe.md`](references/24_studio_look_recipe.md) và bản lưu trữ toàn văn [`references/31_v81_universal_cinema_and_look_s_manual.md`](references/31_v81_universal_cinema_and_look_s_manual.md). Quy tắc bàn giao (Rule A1) nằm tại `SKILL.md` mục 3.8.1. Bàn giao master **chỉ** qua `scripts/tools/master_gate.py --publish <thư mục>` (compile VERIFIED một mình không phải là bàn giao); mọi luật, ngưỡng và cờ miễn trừ nằm trong [`presets/rules_ledger.json`](presets/rules_ledger.json), công thức Look S 13 bước trong [`presets/recipe_look_s.json`](presets/recipe_look_s.json) (sinh khối `SKILL.md` mục 3.5).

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
├── references/                                # Tài liệu 01..36 (31 = bản lưu v8.1, 32..36 = động cơ v10; chỉ mục SKILL.md mục 2.7) + dviet_19/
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
└── tests/                                     # 30 bộ kiểm thử tests/test_*.py (bảng ở mục 4)
```

---

## 3. Yêu Cầu Môi Trường, Cài Đặt & Kiểm Thử

- **Yêu cầu:** Python 3.10+ (`~/.venvs/video-skills`), Node.js `>= 22`, Chrome/Chromium headless, FFmpeg/ffprobe `6.1+` (`libx264`, `prores_ks`, `qtrle`), FilmCraft `>= 0.13.0` + Xvfb, matte `u2netp` (`~/.rembg/models/u2netp/u2netp.onnx`), font Việt NFC (`Be Vietnam Pro`, `Playfair Display`). Kiểm bằng `python3 scripts/env_status.py [--json] [--strict]` (`--strict` thoát `1` khi thiếu mục bắt buộc). Biến môi trường: mục 3.1.

```bash
# Cài đặt symlink, preflight env_status, hook pre-push (core.hooksPath = .githooks) & chạy tests/run_all.py --release
bash ./install.sh

# Chạy nhanh: tests/run_all.py --fast (mọi bộ trừ legibility / perf / recipe dry-run)
bash ./install.sh --fast

# Chạy thủ công từng bộ test
~/.venvs/video-skills/bin/python3 tests/test_dviet_docs.py
~/.venvs/video-skills/bin/python3 tests/test_skill_v80.py
~/.venvs/video-skills/bin/python3 tests/test_skill_v90.py
~/.venvs/video-skills/bin/python3 tests/test_skill_v95.py
```

### 3.1 Biến môi trường

Kiểm bằng grep `os.environ` / `os.getenv` / `process.env` trong `scripts/` và `install.sh` (cột "Đọc ở").

| Biến | Tác dụng | Đọc ở |
|---|---|---|
| `PFD_FONT_DIR` | thư mục font ưu tiên | `web_plate_builder.py`, `fast_studio_compositor.py`, `typography_composer.py`, `visual_blocks.py`, `dviet_motion_canvas_engine.py` |
| `PFD_CACHE_DIR` | gốc cache của skill (cache âm học SFX, bản sao lưu `.fcproj`), mặc định `~/.cache/pro-filmcraft-director` | `probe_and_align.py`, `compile_and_verify.py` |
| `CHROME_BIN` | đường dẫn Chrome / Chromium | `web_cinema_plate_engine.mjs`, `install.sh` |
| `NODE_BIN` | đường dẫn Node `>= 22` | `web_plate_builder.py` |
| `FFMPEG_BIN` | đường dẫn ffmpeg | `web_cinema_plate_engine.mjs`, `web_plate_builder.py`, `studio_audio_sfx_engine.py`, `dviet_style_discriminator.py` |
| `FFPROBE_BIN` | đường dẫn ffprobe | `dviet_style_discriminator.py` |
| `PFD_MATTE_MODEL` | file `.onnx` của matte người | `env_status.py`, `fast_studio_compositor.py`, `v8_compositor_fx.py`, `install.sh` |
| `U2NETP_ONNX_PATH` | đường dẫn `u2netp.onnx` | `fast_studio_compositor.py`, `v8_compositor_fx.py` |
| `PFD_RVM_PYTHON`, `PFD_RVM_DIR`, `PFD_RVM_CHECKPOINT` | Python, thư mục `RobustVideoMatting` và checkpoint của một bản RVM cài ngoài (mặc định `~/.venvs/rvm/bin/python`, `~/.local/share/video-ai/RobustVideoMatting`, `rvm_mobilenetv3.pth`); thiếu thì lùi về `u2netp` / GrabCut. Skill **không** kèm RVM | `v8_compositor_fx.py` |
| `PFD_LOOK_S_POPOUT` | `1` bật thẻ pop-out thay thẻ bo góc mặc định | `fast_studio_compositor.py` |
| `PFD_GLOW_SCALE` | hệ số quầng sáng chữ của plate | `web_plate_builder.py` |
| `PFD_CHROME_WORKERS` | số worker Chrome khi dựng plate | `web_plate_builder.py` |
| `PFD_ENGINE_TIMEOUT_S` | timeout (giây, tối thiểu 10) của một lượt động cơ plate Node/Chrome | `web_plate_builder.py` |
| `PFD_WHISPER_THREADS` | số luồng faster-whisper | `probe_and_align.py` |
| `PFD_DECODE_TIMEOUT_S` | timeout một lần giải mã ffmpeg 16 kHz (mặc định `900`) | `probe_and_align.py` |
| `PFD_PROBE_TIMEOUT_S` | timeout ASR video thô dài (mặc định `3600`) | `broll_from_video.py` |
| `TRANSCRIPT_MS_JSON` | transcript theo ms cho lịch chữ | `typography_composer.py` |
| `PFD_OVS_DIR` | thư mục `ovs_core` thay bản vendor | `compile_and_verify.py`, `fc_export.py`, `filmcraft_cli.py`, `env_status.py`, `scripts/vendor/fc_build_fast.py` |
| `OPA_VIDEO_STUDIO_DIR` | tên cũ của `PFD_OVS_DIR` (thư mục skill `opa-video-studio`) | `compile_and_verify.py`, `scripts/vendor/fc_build_fast.py` |
| `CRAFT_HANDOFF_TOOLS_DIR` | thư mục chứa `fc_build.py` thay bản vendor | `scripts/vendor/fc_build_fast.py` |
| `CRAFT_BIN_DIR` | thư mục chứa binary `filmcraft` (mặc định `~/.local/bin`) | `env_status.py`, `compile_and_verify.py`, `filmcraft_cli.py`, `v8_compositor_fx.py`, `craftctl.py` / `fc_export.py` (vendor), `install.sh` |
| `CRAFT_DISPLAY` | màn hình X cho FilmCraft (mặc định `:93`) | `env_status.py`, `filmcraft_cli.py`, `compile_and_verify.py`, `v8_compositor_fx.py`, `craftctl.py` / `fc_export.py` (vendor) |
| `CRAFT_X_SERVER` | X server sẽ khởi động (`Xvfb` / `Xephyr`; mặc định Xephyr nếu có, không thì Xvfb) | `filmcraft_cli.py`, `craftctl.py` (vendor) |
| `CRAFT_START_WAIT_S` | số giây chờ FilmCraft khởi động xong (mặc định `60`) | `craftctl.py` (vendor) |
| `FILMCRAFT_VENV_PYTHON` | Python của venv FilmCraft / skill | `compile_and_verify.py`, `run_director.sh`, `install.sh` |
| `PFD_VENV` | venv (hoặc file python) dự phòng khi không có `FILMCRAFT_VENV_PYTHON` | `compile_and_verify.py` |
| `PFD_VENV_PYTHON` | Python cho subprocess của động cơ canvas / visual blocks | `dviet_motion_canvas_engine.py`, `visual_blocks.py` |
| `PRO_FILMCRAFT_SFX_CACHE` | thư mục cache SFX thủ tục (mặc định `~/.cache/pro-filmcraft-director/sfx_v80`) | `studio_audio_sfx_engine.py` |
| `PRO_FILMCRAFT_POLICY_PRIORS` | file `.jsonl` lưu policy prior của `@__dviet` (mặc định `~/.cache/pro-filmcraft-director/dviet_policy_priors.jsonl`) | `auto_dviet_director.py` |
| `HF_HOME`, `HF_HUB_CACHE` | cache model Hugging Face (model whisper mặc định `small`; `HF_HUB_CACHE` được ưu tiên) | `env_status.py` (faster-whisper cũng đọc) |

```bash
# 1. Clone kho mã nguồn về thư mục skills của Antigravity / Claude
git clone https://github.com/thanhvo-200516th/pro-filmcraft-director.git \
  ~/.gemini/config/skills/pro-filmcraft-director

# 2. Cài đặt môi trường Python
python3 -m venv ~/.venvs/video-skills
~/.venvs/video-skills/bin/pip install -r ~/.gemini/config/skills/pro-filmcraft-director/requirements.txt

# 3. Chạy script liên kết, preflight (env_status) & kiểm tra tự động
bash ~/.gemini/config/skills/pro-filmcraft-director/install.sh
```

---

## 4. Kiểm Thử Tự Động

```bash
~/.venvs/video-skills/bin/python3 tests/run_all.py --fast      # test_rules_ledger.py trước, rồi mọi tests/test_*.py (timeout từng file), ghi tests/.run_log.json
~/.venvs/video-skills/bin/python3 tests/run_all.py --release   # thêm legibility / perf / recipe dry-run; thiếu FilmCraft, Chrome hoặc $PFD_RVM_MODEL là FAIL
~/.venvs/video-skills/bin/python3 scripts/tools/web_plate_builder.py --self-test
~/.venvs/video-skills/bin/python3 scripts/dviet_smooth_camera_engine.py --self-test
```

| Bộ test | Kiểm |
|---|---|
| `test_rules_ledger.py` | (chạy đầu tiên) sổ luật `presets/rules_ledger.json`: schema, `report` / `verdict` / waiver, M1 mọi luật có cưỡng chế + đối chứng âm / dương, M3 cờ miễn trừ đã phân loại và không biến môi trường nào tắt luật, M4 điểm vào tới `master_gate`, M5 ngưỡng = hằng gốc, M6 không đối chứng nào bỏ qua, M7 runner / hook / `install.sh` |
| `test_hygiene_ratchet.py` | R6: số lỗi vệ sinh (timeout, encoding, `except: pass`, `open()` không encoding) mỗi file chỉ được giảm so với `tests/hygiene_baseline.json`; file sửa sau mốc phải bằng 0 |
| `test_doc_invariants.py` | R7a cấu trúc `SKILL.md` (đánh số, tham chiếu chéo, tài liệu `01..36`, link, mô tả `<= 1024`), R7b phiên bản = `metadata.version`, R7c mọi cờ trong lệnh tài liệu có trong `--help`, R7d khối 3.5 sinh từ `recipe_look_s.json`, M4 câu chữ bàn giao |
| `test_recipe_dryrun.py` | (chỉ `--release`) mọi bước của `recipe_look_s.json` chạy được như đã viết |
| `test_harness.py` | bộ chạy nội bộ `tests/_harness.py` (pytest không được cài) |
| `test_skill_v73.py` | nền: cú pháp, đường dẫn di động, `>= 11` preset, tiền tố tài liệu duy nhất và đúng `01..36`, hàm lõi compositor, VoiceSyncGuard (không gắn phiên bản, `>= 7.6.0`) |
| `test_dviet_docs.py` | chỉ mục 17 video, nhãn phiên bản (đọc từ `SKILL.md`), link của `SKILL.md`, cấu trúc mục 3.1 / 3.5 / 3.8.1 / 4.3, token, preset, `dviet_text`, layout, zoom |
| `test_studio_recipe.py` | `studio_recipe` (+ hook 0-5 s, max hold, reset mỗi 5 s, nguồn B-roll, chữ-giọng, vùng an toàn, cỡ chữ, sàn chuyển động), preset, `studio_14` |
| `test_skill_v76_fixes.py` | hồi quy v7.6: rò chữ demo kt05/kt06, tràn kt05, `--words` dạng probe doc |
| `test_skill_v77.py` | gói S1: thẻ pop-out, bộ làm sạch tường có alpha, export, polling |
| `test_skill_v78.py` | gói S1 v7.8.0: thẻ pop-out nét, sân khấu sản phẩm, glint, `motion_gate`, cổng chữ tối thiểu, nhãn phiên bản `install.sh` / `requirements.txt` khớp `SKILL.md` |
| `test_skill_v79.py` | lỗi bản dựng v4 thành cổng: mép thẻ pop-out, đỉnh tóc, flash (kế hoạch + bản dựng), chữ đọc được |
| `test_text_legibility_v79.py` | khoảng cách từ khi blur-in / scale-in trên plate Chrome và FilmCraft (**chạy lâu, > 5 phút; chạy cuối**) |
| `test_audit_core_v791.py` | v7.9.1: Gate 3 FAIL / SKIPPED, video 0 byte / hỏng, không có tiếng, timeout giải mã, CLI `studio_recipe`, help `tiktok_loud`, `--display` |
| `test_look_s_driver_v791.py` | v7.9.1: đường compositor Look S (dọn ffmpeg con, ghép plate, kiểm hình học, cache matte, font fallback, NFD) |
| `test_hook_auto_v792.py` | v7.9.2: B-roll hook tĩnh tự có push + pan + glint (frame diff `>= 2.0`, trần `+25 %`), hộp sản phẩm u2netp / dự phòng luma, chữ hook dời khỏi sản phẩm, lùi về sân khấu sản phẩm khi không còn dải trống, bước zoom `snap_punch` khi dưới sàn `2.0`, cờ `--no-hook-motion` / `--no-product-safe-text` / `--no-stage-fallback` |
| `test_rootcause_broll_v793.py` | v7.9.3: vệt lạ ngắn trong B-roll (`transient_spans`, `scan_broll_transients`), `plan_broll` không dùng lại giây nguồn, giữ `broll` / `broll_ss` tường minh, CLI dùng lại -> exit `2` (`--allow-broll-reuse`), cảnh báo sớm nguồn Look S độ phân giải / fps thấp |
| `test_rootcause_compile_v793.py` | v7.9.3: limiter / đỉnh giọng `studio_14`, mực plate V2 theo alpha + motion, Gate 5 FACE_ROOM theo `--scenes`, tỉ lệ Gate 3B, cửa sổ cắt SFX |
| `test_rootcause_typo_v793.py` | v7.9.3: `workspace_context` -> dải sọ thật, `scenes` cấm ray ngực khi thấy mặt, chữ `kt12` / `kt10` đọc được, `allow_drop_accent` |
| `test_pipeline_v794.py` | v7.9.4: nguồn xoay `rotate 90` đọc theo kích thước hiển thị (A-roll điện thoại không bị từ chối, B-roll không vỡ khung), `--overlays-from-plan` / `overlays_from_plan`, `--emit-overlays` / `--emit-scenes`, `--alpha-fps` trong hash segment, ngân sách `plan_broll` mỗi lượt, cảnh báo hook vẫn dưới sàn `2.0` |
| `test_contracts_v794.py` | v7.9.4: hợp đồng `workspace_context` (dạng phẳng và dạng bundle chọn đúng A-roll) và khoá cảnh `t0` / `t1` trên dữ liệu thật e2e_v791 (planner, `_scene_spans`, `face_visibility_at`) |
| `test_portability_v791.py` | v7.9.1: chữ `G2` theo sàn `64 px`, trần flash và khoảng cách vacuum `20 s`, `tiktok_loud` `-1.0 dBTP` / `14 dB`, một hợp đồng lint B-roll, tìm Chrome, runner plate, xoá metadata, font, `rules.json` vendor |
| `test_loudness_v75.py` | bảng độ to `tiktok_loud`, hồi quy `platform`, verdict trên clip tổng hợp `<= 3 s` |
| `test_ducking.py` | `duck_keyframes`: đơn điệu, độ sâu, gộp khoảng nghỉ `< 1.5 s`, tất định |
| `test_flicker_schedule.py` | `flicker_schedule` và khoá `opener` của `spec_from_plan` |
| `test_filmcraft_cli.py` | shim `filmcraft_cli`: ticks, render flow, mã thoát |
| `test_effect_presets.py` | preset hiệu ứng gốc thử nghiệm và macro vanish / clone-appear; tài liệu 23 / 27 |
| `test_fonts_vi.py` | phủ glyph tiếng Việt của chuỗi font trong `dviet_style_tokens.json` |
| `test_ports.py` | `silence_cut`, `speed_media`, `sfx_auto`, `qa_sync`, `sfx_shift` |
| `test_stability.py` | lõi ổn định: banner và hằng phiên bản khớp `SKILL.md`, vendor, ví dụ tài liệu 21 |
| `test_skill_v80.py` | v8.0–v8.3: không đường dẫn cá nhân, tài liệu 32 / 33, `kt01..kt28`, shader kim loại 3D + thư viện icon 3D, 20 SFX 48 kHz + mix `-14.0 LUFS`, planner `@__dviet` 6 trạng thái, rough-cut tiếng Việt, discriminator |
| `test_skill_v90.py` | v9.0: tài liệu 34 + Progressive Disclosure (`SKILL.md` `<= 180` dòng), Style-DNA, 11 industry pack + HARD VETO, `6,720` tổ hợp 5 trục, sandbox Lane D, `learn_from_reference` / `style_match_critic` / `scene_graph_compiler` |
| `test_skill_v95.py` | v9.5: tài liệu 35, `run_director.sh`, `yunet.onnx` + `fc_build_fast.py` vendor, 7 Style-DNA + 10 pack phi-SaaS, guard font `134/134` NFC, 18 icon 3D, `kt01..kt34`, tracker YuNet + rough-cut Zero-Voice-Loss, khoá `9:16` |
| `test_pipeline_v10.py` | v10.0.0: `spec_from_plan` tìm media (không lấy plate / master làm A-roll, `--aroll` thắng), lỗi ffprobe / ffmpeg là `PlanError` exit `2`, `beats_from_words` khớp mốc bỏ dấu / mờ, `look_s_glue` (V1 = bản dựng gốc, plate theo `overlays_final`, SFX theo điểm cắt, một BGM, qua validator `fc_build`), `fc-list` timeout chỉ cảnh báo |
| `test_v10_regressions.py` | v10.0.1: master thiếu WAV giọng / mix báo `FileNotFoundError` (`allow_silent=True` mới cho master câm), `silence_cut` min-keep `0.10 s`, `v8_compositor_fx` xoá metadata bằng helper của skill, `fc_build_fast.py` không tìm trong thư mục home |
