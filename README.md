# Pro FilmCraft Director (`v13.2.0` — Plug & Play Multi-Style Hub + FilmCraft/HyperFrames Hybrid)

**AI Video Editing Director chuẩn Senior Editor** cho video talking-head, agency, SaaS tutorial & podcast điện ảnh 9:16 — tổ chức theo kiến trúc **Multi-Style Hub Plug & Play** (`styles/registry.json` + `engine/style_hub.py`): tách biệt hoàn toàn **Bộ não Biên tập toàn cục (`brain/`)**, **Kho Style Pack độc lập (`styles/<style_id>/`)**, và **Lõi dựng 4 chế độ `--mode` (`engine/` + `engine/adapters/`)** kết hợp **FilmCraft `0.21.0` `.fcproj`** + **HyperFrames `v0.10.15` ProRes 4444** kèm cơ chế tự fallback an toàn về **Playwright `v12.5`** và **Upper-HUD / Upper-Clear** khi thiếu `rvm-matte`.

> **3 Style Pack Production độc lập đã đăng ký trong [`styles/registry.json`](styles/registry.json) (`--list-styles`):**
> 1. **`editorial_pinterest`** *(mặc định, `v13.0.0`)* — Tạp chí/Agency 12 kiểu chữ WAAPI, Polarity Paper 3-punch, Polaroid Fan-3, CLIP B-roll, phụ đề 2 tầng động.
> 2. **`neon_hud_tutorial`** *(`v13.1.0` V5.1)* — SaaS/AI Tutorial Acid-Lime `#D8FA04`, 5 sắc thái chuyển cảnh `nh_transitions`, bumper `1.0s` wipe-up, CTA SVG sau đầu + fallback `rvm-matte`.
> 3. **`cinema_podcast_coral`** *(`v13.2.0`)* — Podcast/Storytelling điện ảnh A24/DaVinci, chữ `Playfair Display Italic` đỏ san hô `#E0634D` sau đầu + fallback, micro-caption `1–3` từ không hộp, tấm chuyển cảnh đỏ san hô, chùm B-roll `0.8s` & Optical Rack-Focus.
>
> **Kiểm định toàn hệ thống:** `1080×1920 @ 60fps` · `bt709/tv` · `-14.0 LUFS / <= -1.2 dBTP` · **`master_gate.py` PASS** · **`filmcraft_cli.py open`: `missingMedia: 0`** · **`7/7` bộ test PASS 100%** (gồm ma trận `3 styles × 4 modes = 12` tổ hợp).

---

## 1. Kiến trúc 5 Khối (Editor-Brain Architecture)

```text
pro-filmcraft-director/
├── SKILL.md                          # Hợp đồng điều phối gọn (38 dòng) cho AI Agent
├── README.md                         # Tài liệu vận hành & thư viện trực quan
├── docs/
│   ├── BUILD_PLAYBOOK.md             # Nhật ký tiến hóa v11 -> v13.0.0 & 10 luật chống thoái hóa
│   ├── SESSION_HANDOFF_v13.md        # Tài liệu bàn giao 1-file (kiến trúc, gotchas & Bootstrap Prompt cho New Chat)
│   ├── ENV_SNAPSHOT_v13.md           # Khóa phiên bản hệ thống, venv & chuỗi lệnh cài máy mới
│   └── assets/                       # 7 ảnh kiểm chứng trực quan (Specimen, Motion Strip, QA v8 & đối chiếu v13 HyperFrames)
├── scripts/
│   └── setup_new_machine.sh          # Script cài đặt 1 chạm trên máy Linux mới (2 venv + TNEDIT_ROOT + HyperFrames cache + tests)
├── brain/                            # Khối 1: Bộ não Video Editor
│   ├── 01_story_emotion_arc.md       # 6 vai cảm xúc: HOOK -> BUILDUP -> TENSION -> PROOF -> PAYOFF -> CTA
│   ├── 02_rhythm_pacing_flow.md      # Nhịp cắt không đều máy, micro-pause 150-300ms, J/L-cut, Polarity 3-punch
│   ├── 03_visual_motivation.md       # Cắt có động cơ, chống tường trống, scrim mềm nền sáng, cấm lặp B-roll
│   ├── 04_ai_editing_patterns.md     # 5 pattern: Design System, Approve-First, Partial Re-render, Notes->Rules, Alpha
│   └── 05_emotional_editing_dna.md   # DNA dựng giàu cảm xúc đo từ mẫu thực tế (mật độ biến đổi, subtitle 2 tầng, soundscape)
├── styles/                           # Khối 2: Video Design System tách biệt
│   ├── _shared/typography_layout_bible.md   # Kinh thánh tọa độ 9:16 & 12 kiểu Text Animation chuẩn WAAPI
│   ├── _fonts/                       # Font tiếng Việt NFC offline (Be Vietnam Pro, Playfair Display, Dancing Script, Great Vibes)
│   ├── editorial_pinterest/          # Style Pack chính (FRAME.md + editor_dna.yaml + refs/)
│   ├── dviet_dark_tutorial/          # Style Pack tutorial tối 9:16
│   ├── cinematic_essay_43/           # Style Pack 4:3 ngang
│   └── dark_agency_bento/            # Style Pack bento tối giản
├── engine/                           # Khối 3: 7 CLI kỹ thuật xác định (Deterministic Pipeline)
│   ├── media_probe.py                # Measure-First: float src_fps, duration, luma, contrast, face_box
│   ├── transcribe_and_beat.py        # Whisper word-level + asr_fixes -> 14 beat xoay vòng 12 kiểu không trùng kề
│   ├── broll_director.py             # CLIP 256-clip + --assets / --demo-fill (product_video_card, polaroid_fan_3, before_after, CTA mockup)
│   ├── overlay_renderer.py           # Playwright/Chrome WAAPI -> .mov alpha nền trong suốt + visual_events.json
│   ├── audio_designer.py             # Event-Driven 3-Tier SFX + BGM ducking/swell + 300ms resolve -> -14.0 LUFS
│   ├── composer.py                   # Điều phối 4 chế độ --mode (fast-mp4 | filmcraft-only | filmcraft+playwright | filmcraft+hyperframes)
│   ├── adapters/                     # Lớp kết nối NLE & Motion Engine (v13.0.0)
│   │   ├── filmcraft_adapter.py      # Xuất *.craft.json & .fcproj chuẩn FilmCraft 0.21.0 (native_text hoặc alpha_mov)
│   │   └── hyperframes_adapter.py    # Render ~30-35% beat hero qua HyperFrames v0.10.15 ProRes 4444 + tự fallback Playwright v12.5
│   └── master_gate.py                # Cổng chặn cứng: lệch A/V > 0.25s, sai color_range, placeholder rác, lỗi Safe Zone
├── presets/                          # Khối 4: Tham số & danh mục tài sản
│   ├── sfx_catalog.json              # Kho SFX phân nhóm (whoosh, flash_hit, pop, shutter, riser, paper, foley)
│   ├── sfx_micro_sync_rules.json     # Quy tắc đồng bộ 3 tầng & chống lặp 6s
│   ├── asr_fixes_vi.json             # Từ điển hiệu đính tiếng Việt chuyên ngành
│   └── platform_safe_zones.json      # Vùng an toàn TikTok / Reels / Shorts
├── training/                         # Khối 5: Học gu dựng trực tiếp từ Editor
│   ├── deconstruct_editor_ref.py     # Giải phẫu video mẫu -> editor_dna.yaml + contact sheet
│   └── notes_to_rules.py             # Khóa ghi chú theo mốc giây (MM:SS [TAG] ...) vào brain/ & FRAME.md
└── tests/                            # Bộ kiểm thử tự động (test_structure.py, test_engine.py, test_training.py, test_modes.py)
```

---

## 2. Thư viện 12 Phong cách Typography & Motion (`#1 → #12`)

Toàn bộ 12 phong cách đều chạy bằng **deterministic WAAPI** (seek từng frame `window.__setTimeMs(tMs)`), hỗ trợ chuẩn tiếng Việt NFC không rớt dấu, tự động tránh mặt (`face_box`), có **continuous breathing drift** (`scale 1.0 → 1.038`) và **exit `140ms`** mượt mà.

### Nhóm lõi `#1 → #8` (Editorial Core)
![Typography Specimen 1-8](docs/assets/typo_specimen_1_to_8.jpg)

### Nhóm mở rộng `#9 → #12` (Pinterest Editorial Expand)
![Typography Specimen 9-12](docs/assets/typo_specimen_9_to_12.jpg)

| # | Mã `text_anim_style` | Đặc trưng chuyển động & Timing | Ứng dụng tốt nhất trong kịch bản |
| :-: | :--- | :--- | :--- |
| **1** | `blur_in_glow` | Từng từ mờ→nét + trượt lên (`320ms`, stagger `+140ms`), từ giữa `Playfair Display` Italic | Mở ý, giới thiệu sản phẩm / bộ công cụ (`Bộ Câu Prompt`) |
| **2** | `multi_size_editorial_stack` | Cụm 3 tầng lệch cỡ (số vàng + Sans đậm + `Dancing Script` phát sáng), kèm `polaroid_fan_3` | Hook liệt kê số lượng (`3 Ảnh Chụp Vội`) |
| **3** | `vertical_kinetic_stack` | Tách từng từ trượt đứng biên độ rõ `62px` + blur-snap (`340ms`, stagger `+125ms`) | Hook đầu video kết hợp `product_video_card` (`Video Sản Phẩm`) |
| **4** | `polarity_rapid_font_swap` | Nền giấy động `Paper 1.mp4` + **đấm 3 nhịp nối tiếp đúng word-timestamp** + phụ đề mực tối `#4338CA` gạch chân | Cao trào nỗi đau / lật vấn đề (`Giả Trân → Bóng Bẩy → Nhựa`) |
| **5** | `clip_path_mask_reveal` | Quét mặt nạ `clip-path` từng từ trái→phải (`360ms`, stagger `+150ms`) | Giới thiệu thương hiệu / tác giả (`Overpowers Agency`) |
| **6** | `tactile_paper_card_slide` | Thẻ giấy nghiêng `-2° / +1.5°` trượt chéo + sub-pill bật giữa beat (`+1.6s`) | Bước 1 quy trình dài (`01 · Khóa kết cấu` + 2 pill check) |
| **7** | `handwritten_script_glow` | Chữ viết tay vàng kem `#FDE68A` quét mở + **Social Comment Mockup CTA** typing + Send pop | Chốt CTA kêu gọi bình luận (`Bình luận Prompt`) |
| **8** | `clean_minimal_caption` | Tắt tiêu đề để thở thị giác; phụ đề đáy 2 tầng động (`y=72%–76%`, spring pop + 1 từ nhấn Serif Italic) | Nhịp nghỉ cảm xúc & cảnh B-roll cutaway |
| **9** | `brush_highlight_3font` | Dòng dẫn mảnh → vệt đỏ rượu (`#B91C1C→#DC2626`) quét `140ms` → chữ ký `Dancing Script` chồng mép dưới-phải | Bước quy trình / nhấn giá trị (`Bước 02 · Ánh sáng · Studio`) |
| **10** | `vector_bbox_masked_rise` | 2 đường gióng đứng `1px` lavender + khung 8 chấm neo trắng; Serif Italic trồi từ mép đáy (`200ms`) | Giới thiệu hệ thống / phòng ban (`Phòng ban Media · Overpowers`) |
| **11** | `before_after_odometer` | Bộ đếm số `Rolling Odometer` (`ease-out` `750ms`) + thẻ kép **Before (B&W)** & **After (Color)** | So sánh kết quả & giới thiệu khung số bước (`3 Bước · Xưởng Media`) |
| **12** | `smoky_halo_ink_sweep` | Tiêu đề lộ từng ký tự phát sáng (`~35ms/ký tự`, giữ nguyên dấu NFC) + Bottom Gradient Scrim mềm `32%` | Bước cuối quy trình & phụ đề trên cảnh B-roll sáng (`03 · Camera Điện ảnh`) |

---

## 3. Minh chứng thực tế (Visual QA & Motion Proof)

### 3.1. Xác thực chuyển động Headline từng `100ms` (`0ms → 400ms`)
Chứng minh chữ `Video Sản Phẩm` (`B01`) và `Overpowers Agency` (`B03`) chạy animation WAAPI mượt từ trạng thái ẩn qua 5 khung hình liên tiếp (không đứng yên từ frame đầu) và transition viền vàng ấm không ám tím mặt:
![Headline Motion Strip](docs/assets/headline_motion_strip.jpg)

### 3.2. Polarity Cut 3 nhịp đấm chuẩn Word-Timestamp (`B05`)
Trên nền giấy thật `Paper 1.mp4`, chữ trung tâm nhảy khớp đúng từng từ khóa miệng nói kèm 3 sắc thái SFX khác nhau (`Giả Trân` boom `-9 dB` + micro-shake → `Bóng Bẩy` sharp tick `-15 dB` → `Nhựa` hit `-12 dB` + micro-shake):
![Polarity 3-Punch Strip](docs/assets/polarity_3punch_strip.jpg)

### 3.3. Kiểm chứng 4 điểm Final Polish trên bản v8 (`B05 · B09 · B13 · B14`)
Từ trái sang phải: (1) `B05 @ 13.30s` nhảy đúng `Bóng Bẩy`; (2) `B09 @ 23.50s` bật sub-pill `✓ Kết cấu gốc` lấp điểm trũng `4.2s`; (3) `B13 @ 35.00s` thay dải đen bằng Bottom/Top Gradient Scrim mềm + từ vàng `#FDE047` nổi sắc trên nền laptop sáng; (4) `B14 @ 39.00s` CTA mockup ô bình luận `Prompt` typing + nút `Gửi ↗` phát sáng:
![v8 Polish Check](docs/assets/v8_polish_check.jpg)

### 3.4. Contact Sheet 12 khung hình trải đều toàn bài Full Master 40.8s (`v8`)
Đủ 14 beat xoay vòng cả 12 phong cách (0 lặp liền kề), `10/10` nguồn B-roll độc lập, an toàn tuyệt đối ngoài vùng mặt và vùng mô tả TikTok:
![v8 Full 40s Contact Sheet](docs/assets/v8_full_40s_contact_12f.jpg)

### 3.5. Kiểm chứng `v13.0.0`: Đối chiếu 5/5 beat HyperFrames ProRes 4444 (`v13`) vs Playwright (`v8`)
Toàn bộ 5 beat đồ họa/motion chủ lực (`B05` Polarity, `B06` Vector BBox, `B10` Brush 3Font, `B12` Ink Sweep, `B14` Script Glow — `35.7%` của bản Full Master 40.8s) được render trực tiếp bằng **HyperFrames `v0.10.15` (`ProRes 4444 yuva444p12le`)** và ghép lên timeline FilmCraft `.fcproj` (`missingMedia: 0`): dấu tiếng Việt NFC, viền alpha 12-bit, màu glow và tọa độ khớp 1:1 với bản chuẩn `v8`:
![v8 vs v13 HyperFrames 5-Beat Compare](docs/assets/v8_vs_v13_full5_compare.jpg)

### 3.6. Style Pack mới `v13.1.0`: `--style neon_hud_tutorial` (Calibrated V5.1 Spec)
Gói phong cách **SaaS / AI Tutorial Acid-Lime HUD** (`#D8FA04` / `#14130D`, `Be Vietnam Pro` NFC, **Transcript-First Component Routing** không ép khuôn câm, không phụ đề đáy liên tục, khóa trần headroom `crown_y - 16px`), tích hợp trọn bộ **5 sắc thái chuyển cảnh `nh_transitions`** (`260–300ms expoOut` slide-swap, `T1` RGB aberration `5–8px / 220ms`, 3 bumper `NO.1/2/3` nhịp thở `1.00–1.02s` thoát wipe-up 0% bóng ma, `T5` asymmetric flash `70+225ms`, camera scale-kick `+3.0% / 340ms`) và **CTA chữ SVG sau đầu (`rvm-matte` tự động fallback sang Upper-HUD CTA nếu máy thiếu GPU/matte)**:
![Neon HUD Tutorial V5.1 Timing Check](docs/assets/neon_hud_v5_1_check.jpg)

| Thông số khóa (`presets/neon_hud_tutorial.json`) | Giá trị chuẩn `V5.1` |
| :--- | :--- |
| **Multi-Style Router** | `--style neon_hud_tutorial` (mặc định vẫn là `editorial_pinterest` — 0% thoái hóa `v13.0.0`) |
| **Bảng màu & Grade** | `#D8FA04` (Acid-Lime) · `#14130D` (Dark Olive Glass) · `#070802` (Bumper Canvas) · Unified A-roll/Matte Grade |
| **Chuyển cảnh & Camera** | HUD `260–300ms expoOut` · Bumper `1.00–1.02s` wipe-up · `T1` `5–8px` RGB `220ms` · `T5` `70+225ms` · Scale-kick `+3.0% / 340ms` |
| **Graceful Fallback** | Thiếu `hyperframes` → tự về Playwright `v12.5`; thiếu `rvm-matte`/GPU → tự về `nh_cta_upper_fallback` trên `crown_y - 16px` |
| **Đầu ra hỗ trợ** | Cả `--mode fast-mp4` (60fps `bt709/tv`) lẫn `--mode filmcraft+hyperframes` (`.fcproj` 8-track, `missingMedia: 0`) |

### 3.7. Style Pack mới `v13.2.0`: `--style cinema_podcast_coral` (A24 / DaVinci Dark Podcast Storytelling)
Gói phong cách **Podcast & Storytelling điện ảnh** (`#E0634D` Coral-Terracotta `Playfair Display Bold Italic` + `#FAFAFA` `Be Vietnam Pro` SemiBold, bóc tách từ mẫu DaVinci Resolve `pin.it/3CqqDPyDJ`): **Transcript-First Component Routing**, chữ Serif khổng lồ lồng sau đầu bằng **inline `<svg>` + `rvm-matte`** (tự fallback sang `cp_upper_clear_dual_font` nếu thiếu GPU/matte), micro-caption `1–3` từ không hộp nền, **Tension Breath Card** nền than ấm có texture (xóa 100% khung đen chết), **Full-Frame Coral Statement Plate** (`#F85A41 → #DA4939`) kèm `cp_coral_whip_wipe`, chùm **Rapid `0.80s` B-Roll Montage**, và **Optical Rack-Focus (`blur 12→0`, `300ms`)** luân phiên góc Medium (`1.00×`) ↔ Tight Close-Up (`1.24×`):
![Cinema Podcast Coral QA Sheet](docs/assets/cinema_podcast_coral_qa.jpg)

| Style ID (`--style`) | Gu thị giác & Bảng màu | Phụ đề / Chữ | Chuyển cảnh & Chiều sâu | Mặc định |
| :--- | :--- | :--- | :--- | :---: |
| **`editorial_pinterest`** *(Default)* | Tạp chí sáng/tối (`#FAFAFA` / `#C4B5FD` / `#FDE68A` / `#B91C1C`) | 12 kiểu WAAPI + phụ đề 2 tầng dưới cằm | Polarity Paper 3-punch, Polaroid Fan-3, Warm Amber edge-leak | `fast-mp4` |
| **`neon_hud_tutorial`** | SaaS Acid-Lime HUD (`#D8FA04` / `#14130D` / `#070802`) | Không phụ đề đáy; Upper HUD `crown_y - 16px`, Active Line Focus | 5 sắc thái `nh_transitions`, Bumper `1.0s` wipe-up, SVG CTA sau đầu (`rvm-matte` fallback) | `filmcraft+hyperframes` |
| **`cinema_podcast_coral`** | Podcast điện ảnh A24 ấm tối (`#E0634D` / `#F85A41` / `#251D1C`) | Micro-caption `1–3` từ không hộp + Serif đối trọng 2 tầng | Optical Rack-Focus `300ms`, Coral Plate, Tension Breath, B-roll `0.8s`, SVG Serif sau đầu (`rvm-matte` fallback) | `filmcraft+hyperframes` |

### 3.8. Kiến trúc Plug & Play Multi-Style Hub (`styles/registry.json`)
Mỗi đợt train style mới chạy 100% trong sandbox `/tmp/ag_session_<id>/` rồi mới đóng gói chuẩn hóa vào `styles/<style_id>/`:
```text
styles/
├── registry.json                      # Mục lục trung tâm (--list-styles đọc trực tiếp từ đây)
└── <style_id>/
    ├── manifest.json                  # style_id, display_name, aliases ngôn ngữ tự nhiên, components, fallback
    ├── style_dna.md                   # DNA nhịp cắt, màu hex, typography, chuyển cảnh & âm thanh
    ├── preset.json                    # Thông số định lượng máy đọc được + ngưỡng master_gate riêng
    ├── rules.md                       # Luật riêng cách ly của style (notes_to_rules.py --style <id> --style-only)
    └── adapter.py                     # (Tùy chọn) Chuẩn hóa run_style_pipeline(), composer.py nạp động không cần if/elif
```

---

## 4. Hướng dẫn 4 Chế độ `--mode` & Vận hành (`v13.0.0`)

Cả 4 chế độ đều dùng chung 100% `brain/`, `styles/`, `presets/` và cổng kiểm định `master_gate.py`:

| Chế độ `--mode` | Đầu ra chính | Trục Timeline / Đồ họa | Khi nào nên chọn? |
| :--- | :--- | :--- | :--- |
| **`fast-mp4`** *(mặc định, tương thích `v12.5`)* | `.mp4` (FFmpeg 60fps) | FFmpeg + 12 kiểu alpha Playwright `.mov` | Cần xuất MP4 nhanh, tự động 100% không cần mở NLE. |
| **`filmcraft-only`** | `.fcproj` (+ `--fc-export-mp4`) | **100% FilmCraft** (`V1`, `V2`, `T1_Headlines_Native`, `T2_Subtitles_Native`, `A1`) | Muốn mở project trên FilmCraft GUI để sửa trực tiếp từng chữ, font, vị trí. |
| **`filmcraft+playwright`** | `.fcproj` (+ `--fc-export-mp4`) | **70% FilmCraft** timeline + **30% Playwright `v12.5`** 12 kiểu alpha `.mov` trên `V3` | Muốn giữ nguyên đồ họa 12 kiểu Pinterest `v8` nhưng vẫn chỉnh cắt/nhạc/B-roll trên FilmCraft. |
| **`filmcraft+hyperframes`** | `.fcproj` (+ `--fc-export-mp4`) | **70% FilmCraft** timeline + **~30–35% HyperFrames `v0.10.15`** `ProRes 4444` (`B05, B06, B10, B12, B14`) + Playwright cho beat thường | Muốn chất lượng alpha 12-bit ProRes 4444 & khả năng mở từng scene trong HyperFrames Desktop App. |

> **Cơ chế Fallback An Toàn (`hyperframes_adapter.py`):** Khi chạy `--mode filmcraft+hyperframes` trên máy **chưa cài HyperFrames CLI** hoặc gặp lỗi render ở bất kỳ beat nào, adapter tự động chuyển mượt beat đó về **Playwright `v12.5`**, ghi log `[hyperframes_adapter] FALLBACK -> playwright_v12.5 | reason: ...` và lưu báo cáo chi tiết vào `hyperframes_adapter_report.json` — pipeline không bao giờ gãy và vẫn xuất `.fcproj` hoàn chỉnh.

Đặt biến môi trường nhanh:
```bash
export PFD="/home/vmiz/opa-software/pro-filmcraft-director"
export PY="$HOME/.venvs/video-skills/bin/python"
export IN="/đường/dẫn/video_tho.mp4"
export WORK="$PFD/training/job_01"
mkdir -p "$WORK"
```

### Trạm 1 — Đo nguồn & Duyệt kịch bản `beat_plan.md` (30 giây)
```bash
"$PY" "$PFD/engine/media_probe.py" --input "$IN" --out "$WORK/probe.json"
"$PY" "$PFD/engine/transcribe_and_beat.py" --input "$IN" --work-dir "$WORK" --style editorial_pinterest
# Mở $WORK/beat_plan.md kiểm tra 14 beat, headline & nhịp nghỉ trước khi render
```

### Trạm 2 — Dựng bản duyệt nhanh 15 giây đầu (`--preview-sample`)
```bash
# Dùng --assets <thư_mục_ảnh_video_thật> hoặc --demo-fill để tự điền slot minh họa từ kho CLIP
"$PY" "$PFD/engine/broll_director.py" --beats "$WORK/beats.json" --out "$WORK/broll_plan.json" --demo-fill --preview-sample
"$PY" "$PFD/engine/overlay_renderer.py" --beats "$WORK/beats.json" --probe "$WORK/probe.json" --broll-plan "$WORK/broll_plan.json" --events-out "$WORK/visual_events.json" --style editorial_pinterest --overlay-dir "$WORK/overlays" --preview-sample --use-real-paper-bg --fps 30
"$PY" "$PFD/engine/audio_designer.py" --input "$IN" --beats "$WORK/beats.json" --broll-plan "$WORK/broll_plan.json" --visual-events "$WORK/visual_events.json" --out-wav "$WORK/audio_mix.wav" --cue-sheet "$WORK/audio_cue_sheet.json" --preview-sample
"$PY" "$PFD/engine/composer.py" --input "$IN" --beats "$WORK/beats.json" --broll-plan "$WORK/broll_plan.json" --audio-mix "$WORK/audio_mix.wav" --overlay-dir "$WORK/overlays" --out "$WORK/preview_15s.mp4" --preview-sample --fps 60 --punch-zoom 1.08
"$PY" "$PFD/engine/master_gate.py" --master "$WORK/preview_15s.mp4" --work "$WORK"
```

### Xuất bản Full Master (hoặc thay ảnh/video sản phẩm thật bằng `--assets`)
Chỉ cần **bỏ cờ `--preview-sample`** ở 5 lệnh trên (khi có ảnh/video sản phẩm thật, đặt `B01.mp4`, `B02_1.jpg..B02_3.jpg`, `B07_before.jpg`, `B07_after.jpg` vào thư mục rồi truyền `--assets <dir>` thay cho `--demo-fill`):
```bash
"$PY" "$PFD/engine/broll_director.py" --beats "$WORK/beats.json" --out "$WORK/broll_plan.json" --assets /đường/dẫn/client_assets
# ... chạy overlay_renderer.py -> audio_designer.py -> composer.py -> master_gate.py (không gắn --preview-sample)
```

### Xuất Project FilmCraft `.fcproj` & Chạy chế độ Hybrid HyperFrames (`v13.0.0`)
```bash
# A) 100% FilmCraft native (chữ sửa trực tiếp trên FilmCraft GUI):
"$PY" "$PFD/engine/composer.py" --mode filmcraft-only --input "$IN" --beats "$WORK/beats.json" --broll-plan "$WORK/broll_plan.json" --audio-mix "$WORK/audio_mix.wav" --out "$WORK/master_fc_only.mp4" --fcproj-out "$WORK/master_fc_only.fcproj"

# B) FilmCraft (70%) + HyperFrames v0.10.15 ProRes 4444 (30-35%, tự fallback Playwright nếu thiếu CLI):
"$PY" "$PFD/engine/composer.py" --mode filmcraft+hyperframes --input "$IN" --probe "$WORK/probe.json" --beats "$WORK/beats.json" --broll-plan "$WORK/broll_plan.json" --audio-mix "$WORK/audio_mix.wav" --overlay-dir "$WORK/overlays" --out "$WORK/master_v13_hf.mp4" --fcproj-out "$WORK/master_v13_hf.fcproj"

# Kiểm chứng mở project trên FilmCraft 0.21.0 (phải đạt ok: true, missingMedia: 0):
"$PY" "$PFD/scripts/tools/filmcraft_cli.py" --project "$WORK/master_v13_hf.fcproj" open
# Mở giao diện FilmCraft GUI để chỉnh sửa thủ công:
/home/vmiz/.local/bin/filmcraft "$WORK/master_v13_hf.fcproj"
```

### Partial Re-render (Sửa cục bộ 1–2 beat) & Nạp luật Editor mới
```bash
# Chỉ render lại riêng overlay beat B05 & B09 trong vài giây:
"$PY" "$PFD/engine/overlay_renderer.py" --beats "$WORK/beats.json" --probe "$WORK/probe.json" --broll-plan "$WORK/broll_plan.json" --overlay-dir "$WORK/overlays" --only-beats B05,B09 --use-real-paper-bg --fps 30

# Khóa góp ý theo mốc giây thành luật vĩnh viễn:
"$PY" "$PFD/training/notes_to_rules.py" --notes review_notes.txt --style editorial_pinterest

# Giải phẫu video mẫu mới:
"$PY" "$PFD/training/deconstruct_editor_ref.py" --input ref.mp4 --out-dir training/ref_new

# Xem toàn bộ Style Pack hiện có trong Multi-Style Hub:
"$PY" "$PFD/engine/composer.py" --list-styles

# C) Chạy Style Pack `neon_hud_tutorial` (v13.1.0 — SaaS Acid-Lime HUD + 8-track .fcproj hoặc fast-mp4):
"$PY" "$PFD/engine/transcribe_and_beat.py" --input "$IN" --work-dir "$WORK" --style neon_hud_tutorial
"$PY" "$PFD/engine/audio_designer.py" --input "$IN" --beats "$WORK/beats.json" --out-wav "$WORK/audio_mix.wav" --cue-sheet "$WORK/audio_cue_sheet.json"
"$PY" "$PFD/engine/composer.py" --style neon_hud_tutorial --mode filmcraft+hyperframes --input "$IN" --probe "$WORK/probe.json" --beats "$WORK/beats.json" --audio-mix "$WORK/audio_mix.wav" --assets /đường/dẫn/client_assets --out "$WORK/master_neon_hud.mp4" --fcproj-out "$WORK/master_neon_hud.fcproj"

# D) Chạy Style Pack `cinema_podcast_coral` (v13.2.0 — A24 Podcast Coral + 7-track .fcproj hoặc fast-mp4):
"$PY" "$PFD/engine/composer.py" --style cinema_podcast_coral --mode filmcraft+hyperframes --input "$IN" --probe "$WORK/probe.json" --beats "$WORK/beats.json" --audio-mix "$WORK/audio_mix.wav" --assets /đường/dẫn/broll_assets --out "$WORK/master_podcast.mp4" --fcproj-out "$WORK/master_podcast.fcproj"
# (Đổi --mode fast-mp4 nếu muốn xuất thẳng MP4 60fps; thêm --no-rvm-matte nếu muốn ép fallback không dùng GPU matte)

# Chạy toàn bộ 7 bộ kiểm thử tự động (100% PASS — gồm ma trận 3 styles × 4 modes):
"$PY" "$PFD/tests/test_structure.py" && "$PY" "$PFD/tests/test_engine.py" && "$PY" "$PFD/tests/test_training.py" && "$PY" "$PFD/tests/test_modes.py" && "$PY" "$PFD/tests/test_neon_hud_style.py" && "$PY" "$PFD/tests/test_cinema_podcast_style.py" && "$PY" "$PFD/tests/test_style_hub.py"
```

---

## 5. Yêu cầu Môi trường, HyperFrames `v0.10.15` & Tài sản Media

| Thành phần | Yêu cầu | Ghi chú |
| :--- | :--- | :--- |
| **Python Main Venv** | `~/.venvs/video-skills` (`Python 3.12`) | `playwright`, `faster-whisper`, `opencv-python`, `pillow`, `pyyaml`, `numpy` |
| **Python CLIP Venv** | `~/.venvs/footage` (`FOOTAGE_VENV_PY`) | `torch`, `open_clip` (chạy tách biệt qua subprocess trong `broll_director.py`) |
| **FilmCraft NLE** | `/home/vmiz/.local/bin/filmcraft` (`0.21.0`) + `Xvfb` | Dựng & kiểm chứng `.fcproj` tự động qua `fc_build_fast.py` + `filmcraft_cli.py open` |
| **HyperFrames CLI** | `hyperframes` (`v0.10.15`, tùy chọn) | Render ProRes 4444 alpha (`--format mov --quality looks`); nếu chưa cài sẽ tự fallback sang Playwright `v12.5` |
| **Browser & Video** | `/usr/bin/google-chrome` + `ffmpeg` / `ffprobe` | Hỗ trợ `libx264`, `qtrle` (argb), `prores_ks`, `loudnorm`, `sidechaincompress` |
| **Kho Media Local** | `TNEDIT_ROOT` (`/home/vmiz/Thanh/Media/TNEDIT`) | Gồm `02_SFX/`, `06_B-Roll/.footage_index/index.json`, `07_Assets/` (`Paper 1.mp4`, Vignette), `08_Nhac_Nen/` |
| **Font Offline NFC** | `styles/_fonts/` (đã đóng gói sẵn trong repo) | `Be Vietnam Pro`, `Playfair Display` (Regular + Italic), `Dancing Script`, `Great Vibes` |

### Cài trên máy mới trong 1 lệnh (`setup_new_machine.sh`)

Để đạt **100% chất lượng** như bản `v13.0.0` chuẩn trên máy mới, cần có mã nguồn từ Git (GitLab hoặc GitHub) + 2 gói tài sản media nội bộ (`TNEDIT_Core_Pack.zip` `632 MB` gồm `02_SFX` + `07_Assets` + `08_Nhac_Nen`, và `TNEDIT_BRoll_Pack.zip` `2.2 GB` gồm `06_B-Roll` + `.footage_index`, kèm `SHA256SUMS.txt`):

```bash
# 1. Đối chiếu checksum & giải nén gói Media vào ~/TNEDIT
sha256sum -c SHA256SUMS.txt
mkdir -p ~/TNEDIT && unzip -q TNEDIT_Core_Pack.zip -d ~/TNEDIT && unzip -q TNEDIT_BRoll_Pack.zip -d ~/TNEDIT

# 2. Clone mã nguồn (chọn GitLab nội bộ hoặc GitHub)
git clone https://gitlab.com/over-powers/pro-filmcraft-director.git && cd pro-filmcraft-director
# (Hoặc GitHub mirror: git clone https://github.com/thanhvo-200516th/pro-filmcraft-director.git && cd pro-filmcraft-director)

# 3. Chạy script cài đặt 1 chạm & kích hoạt biến môi trường
bash scripts/setup_new_machine.sh ~/TNEDIT && source ~/.bashrc
```
*(Script tự động kiểm tra `python3.12`/`ffmpeg`/`google-chrome`, tạo đủ 2 venv `~/.venvs/video-skills` & `~/.venvs/footage` theo [`docs/ENV_SNAPSHOT_v13.md`](docs/ENV_SNAPSHOT_v13.md), ghi sạch `TNEDIT_ROOT` + `AUTO_FOOTAGE_ROOT` + `FOOTAGE_VENV_PY` vào `~/.bashrc`, mở khóa `chmod go-w ~/.cache` nếu có HyperFrames, và chạy `test_structure.py` + `test_modes.py` xác nhận sẵn sàng.)*

### Cài đặt & Mở khóa HyperFrames `v0.10.15` trên Linux
```bash
# 1. Kiểm tra cài đặt (nếu chưa có, cài qua npm global: npm i -g hyperframes@0.10.15)
which hyperframes && hyperframes --version

# 2. Mở khóa quyền thư mục cache (HyperFrames chặn chạy Chrome nếu ~/.cache mở quyền ghi cho group/other)
chmod go-w ~/.cache

# 3. Kiểm tra toàn bộ phụ thuộc (Chrome, FFmpeg, Node.js):
hyperframes doctor
```

---

## 6. Tài liệu Bàn giao & Đồng bộ Dual-Remote (GitHub + GitLab)

| Tài liệu | Mục đích sử dụng |
| :--- | :--- |
| [`docs/SESSION_HANDOFF_v13.md`](docs/SESSION_HANDOFF_v13.md) | Nạp 1 file cho New Chat (lịch sử quyết định, gotchas, bản đồ máy `vmiz`, **Bootstrap Prompt** & backlog) |
| [`docs/ENV_SNAPSHOT_v13.md`](docs/ENV_SNAPSHOT_v13.md) | Bảng khóa phiên bản chính xác (`Python 3.12.3`, `FilmCraft 0.21.0`, `HyperFrames 0.10.15`, `FFmpeg n8.1.3`, 2 venv) |
| [`docs/BUILD_PLAYBOOK.md`](docs/BUILD_PLAYBOOK.md) | Lịch sử tiến hóa `v11 → v13.0.0`, 10 lỗi thực tế đã khóa chống thoái hóa & quy trình train mẫu mới |

**Đồng bộ code giữa GitHub (`origin`) và GitLab (`gitlab`):**
```bash
git push origin main --tags
git -c credential.helper='!glab auth git-credential' push gitlab main --tags
```
