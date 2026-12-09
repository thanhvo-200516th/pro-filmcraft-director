# Pro FilmCraft Director — Build Playbook & Anti-Regression Ledger (`v13.2.0`)

> Tài liệu đóng băng toàn bộ quá trình tái cấu trúc từ bản cũ `v11` → `v12.5.0` → `v13.0.0` → `v13.1.0` → **Release `v13.2.0`** (kiến trúc 5 khối Editor-Brain, **Plug & Play Multi-Style Hub** `styles/registry.json` với 3 Style Pack Production độc lập `editorial_pinterest`, `neon_hud_tutorial`, `cinema_podcast_coral`, 4 chế độ `--mode`, trục NLE **FilmCraft `0.21.0` `.fcproj`**, lớp đồ họa/motion **HyperFrames `v0.10.15` ProRes 4444** tự fallback về Playwright `v12.5` & `rvm-matte` graceful fallback, và kiểm định tự động 100%).

---

## 1. Hành trình tiến hóa (`v11 → v13.0.0`)

| Mốc | Vấn đề cốt lõi cần giải quyết | Thay đổi kiến trúc / kỹ thuật chính | Kết quả đo được |
| :--- | :--- | :--- | :--- |
| **`v11` (Legacy)** | Phình to (~20.000 dòng vẽ 3D cũ), lọt placeholder (`Mong muốn`, `Điểm nhấn 1`), đặt sai `-r 60` trước `-i -` gây tua 2x, gọi nhầm Whisper `base`. | Lưu kho toàn bộ file cũ sang `_archive_legacy/`; thiết kế lại kiến trúc 5 khối (`brain/`, `styles/`, `engine/`, `presets/`, `training/`). | `SKILL.md` rút gọn còn **38 dòng**; tách hoàn toàn Design System khỏi Engine. |
| **`v12.0` (`v1–v2`)** | Dựng được khung cơ bản nhưng cắt beat cứng ~2.3s làm chặt đôi mệnh đề, Double Text (lặp câu phụ đề làm tiêu đề), phụ đề đè trán/mặt, lọt nhãn kỹ thuật (`TENSION`, `SPLIT VIEW`). | Xây `typography_layout_bible.md` (8 kiểu chuẩn), khóa font tiếng Việt NFC local tại `styles/_fonts/`, xây `engine/overlay_renderer.py` (Playwright/Chrome WAAPI alpha `.mov`). | Xóa 100% Double Text & badge nội bộ; khóa phụ đề ở `y = 72%–76%` dưới cằm. |
| **`v12.1` (`v3–v4`)** | Video mới chỉ có A-roll + chữ; Polarity Cut nổ sớm `1.2s` so với miệng nói; chữ trắng chìm trên nền `Paper 1.mp4`; `screen_strip` cắt sớm `0.5s`; A-roll phòng tối bị xám phẳng. | Đấu nối CLIP B-roll (`broll_director.py`), kho SFX + BGM (`audio_designer.py`), `Paper 1.mp4`, neo `keyword_start_ms` theo Whisper word-level, đổi phụ đề nền sáng sang `#141418`, grade màu phòng tối + grain. | Master `-14.17 LUFS / -1.20 dBTP`; `master_gate.py` PASS; Polarity khớp miệng `±25ms`. |
| **`v12.3` (`v5`)** | Hook `0–5.7s` vẫn trống tường đen (chưa có video mẫu & 3 ảnh chụp vội); phụ đề 1 cấp phẳng đều; âm thanh ít chiều sâu (`3.3 SFX/10s`). | Giải phẫu `@xuanart.visual` → viết `brain/05_emotional_editing_dna.md`; thêm `--demo-fill` (`product_video_card` + `polaroid_fan_3` `-6°/0°/+6°`), Dynamic 2-Tier Subtitle (spring pop + nhấn Playfair Italic), continuous zoom + micro-shake, BGM giàu cảm xúc + riser + 3× shutter + paper bed. | Tỷ lệ phủ minh họa nhảy từ `35.1% → 73.7%`; chuyển sang inline base64 + `page.goto(file://)` nạp sạch font/ảnh local. |
| **`v12.4` (`v6`)** | Text chính `B01`/`B03` nhìn bị tĩnh do animation `200ms` quá dốc đầu (xong `90%` ngay tại `66ms`); light-leak làm ám tím mặt ở `00:05.5s`; SFX mới bám theo beat. | Biên đạo lại WAAPI entrance `320–360ms` + stagger `+125–150ms`/từ + continuous drift + exit `140ms`; thay light-leak tím bằng warm amber edge-only (`opacity <= 0.30`); nâng `audio_designer.py` lên **Event-Driven 3-Tier SFX**; biến `B05` thành chuỗi **Polarity 3 nhịp đấm** (`Giả Trân → Bóng Bẩy → Nhựa`). | Chứng minh chuyển động từng `100ms` (`headline_motion_strip.jpg`); `17 SFX / 15s` (`11.3/10s`) 3 tầng rõ ràng. |
| **`v12.5.0` (`v7 → v8` Golden Release)** | Mở rộng đa dạng cho bản full `40.8s`; vá 6 điểm polish cuối (sync Punch #2 `Bóng Bẩy`, ranh giới `B08→B09` & `B13→B14`, vệt đen scrim nền sáng, trùng nguồn B-roll, điểm trũng `4.2s` ở `B09`, CTA mockup + BGM fade-out `300ms`). | Giải phẫu 4 video Pinterest → nạp 4 chiêu mới **`#9 → #12`** vào Bible & `overlay_renderer.py`; cấm lặp animation 2 beat liền kề; cấm lặp nguồn B-roll (`10/10` nguồn duy nhất); thay CTA bằng **Social Comment Mockup**; khóa `-t` chuẩn theo `video_duration_s`. | **Full Master `40.767s`**: `1080×1920 @ 60fps`, `bt709/tv`, **`-14.06 LUFS / -1.2 dBTP`**, **`43` SFX 3 tầng**, **`100%` tests & `master_gate.py` PASS**. |
| **`v13.0.0` (FilmCraft + HyperFrames Hybrid)** | Cần vừa xuất được file project `.fcproj` mở chỉnh sửa trực tiếp trên FilmCraft `0.21.0`, vừa khai thác render đồ họa/motion 12-bit ProRes 4444 của HyperFrames `v0.10.15` mà không phá vỡ cấu trúc 5 khối hay giảm chất lượng trên máy chưa cài HyperFrames. | Bổ sung 4 chế độ `--mode` trong `composer.py` (`fast-mp4`, `filmcraft-only`, `filmcraft+playwright`, `filmcraft+hyperframes`), xây `engine/adapters/filmcraft_adapter.py` (tọa độ `motion.scale` hệ `%`, chống overlap track, auto-verify `filmcraft_cli.py open`) & `engine/adapters/hyperframes_adapter.py` (bọc `data-composition-id`/`data-duration`/`data-fps`, rewrite `file://` → `assets/local/`, zero-CDN `window.__timelines` bridge, tự fallback Playwright theo từng beat). | **Full 40.8s (`14` beat):** `5/14` beat (`35.7%`) render thật bằng HyperFrames `v0.10.15` ProRes 4444 (`0` lỗi fallback), `master_40s_v13_hf.fcproj` mở `ok: true, missingMedia: 0`, đối chiếu 5/5 beat khớp 1:1 `v8`, `master_gate.py` & `4/4` test PASS. |
| **`v13.1.0` (`neon_hud_tutorial` Multi-Style Pack)** | Mở rộng sang gu SaaS/AI Talking-Head Tutorial (học từ `pin.it/3YoDxn9DJ`) mà không làm thoái hóa `editorial_pinterest`, tránh lỗi "ép khuôn câm", rác pixel Chromium text-clip, tường trống chuyển cảnh và gãy render trên máy thiếu `rvm-matte`. | Thêm Multi-Style Router `--style {editorial_pinterest,neon_hud_tutorial}` (mặc định giữ nguyên `editorial_pinterest`), đóng gói `styles/neon_hud_tutorial/style_dna.md` + `presets/neon_hud_tutorial.json` + động cơ tham số hóa `engine/neon_hud_engine.py` (**Transcript-First Routing**, 5 sắc thái `nh_transitions` chuẩn V5.1, bumper `1.0s` wipe-up 0% bóng ma, scale-kick `+3.0%/340ms`, CTA SVG depth + graceful `rvm-matte`/HyperFrames fallback, hỗ trợ cả `fast-mp4` và `.fcproj` 8-track). | Bản nghiệm thu `V5.1` (`40.67s @ 60fps`) đạt `9.0/10`, `master_gate.py` PASS, `.fcproj` `missingMedia: 0`; tích hợp động 100% không hardcode, **`5/5` bộ test PASS**. |
| **`v13.2.0` (Plug & Play Multi-Style Hub + `cinema_podcast_coral`)** | Chuẩn hóa 1 skill duy nhất chứa nhiều Style Edit độc lập không cần viết `if/elif` rải rác trong lõi engine, đồng thời bổ sung Style #3 học từ mẫu Podcast DaVinci Resolve (`pin.it/3CqqDPyDJ`). | Tạo `styles/registry.json`, `engine/style_hub.py`, hợp đồng Style Pack (`manifest.json`, `style_dna.md`, `preset.json`, `rules.md`, `adapter.py`), cờ `--list-styles`, Protocol A & B trong `SKILL.md`, `notes_to_rules.py --style-only`, và đóng gói **`cinema_podcast_coral`** (`engine/cinema_podcast_engine.py` + `styles/cinema_podcast_coral/adapter.py`: chữ Coral Serif inline SVG sau đầu + GPU `rvm-matte` fallback, Tension Breath chống khung đen chết, Coral Statement Plate, chùm B-roll `0.8s`, Optical Rack-Focus). | **3 Style Pack Production độc lập** (`editorial_pinterest`, `neon_hud_tutorial`, `cinema_podcast_coral`); kiểm chứng thực tế Phương án 1 (`MP4` + `.fcproj` `missingMedia: 0` + `master_gate.py` PASS); **`7/7` bộ test PASS 100%** (gồm ma trận `3×4 = 12` tổ hợp). |

---

## 2. Pipeline Sản Xuất 7 Bước Xác Định (Deterministic Engine)

```mermaid
flowchart LR
    A["1. media_probe.py<br/>float src_fps · face_box · luma"] --> B["2. transcribe_and_beat.py<br/>Whisper word-ms · 12 styles · beat_plan.md"]
    B --> C["3. broll_director.py<br/>CLIP 256-clip · --assets / --demo-fill"]
    C --> D["4. overlay_renderer.py<br/>Playwright WAAPI alpha .mov + visual_events.json"]
    D --> E["5. audio_designer.py<br/>3-Tier SFX · BGM ducking/swell · -14 LUFS"]
    E --> F["6. composer.py<br/>60fps push-in · micro-shake · Paper/Scrim · bt709/tv"]
    F --> G["7. master_gate.py<br/>A/V drift · color_range · placeholder · safe zone"]
```

- **Trạm khóa 1 (Approve-First Script — 30 giây):** Người dùng duyệt `beat_plan.md` trước khi tốn GPU/CPU render.
- **Trạm khóa 2 (Approve-First 15s Sample):** Chạy `--preview-sample` để chốt gu chữ, nhịp cắt, màu sắc và mix tiếng trước khi chạy bản Full.
- **Second Pass (Partial Re-render):** Khi chỉ cần sửa 1–2 beat, dùng `--only-beats B05,B09` để chỉ dựng lại đúng beat đó thay vì render lại toàn bộ.

### 2.1. Khung 4 Chế độ `--mode`, Thiết lập HyperFrames `v0.10.15` & Quy trình Mở `.fcproj` (`v13.0.0`)
1. **4 chế độ `--mode` dùng chung `brain/`, `styles/`, `presets/` & `master_gate.py`:**
   - `fast-mp4` *(mặc định)*: giữ nguyên 100% luồng FFmpeg 60fps của `v12.5.0`.
   - `filmcraft-only`: xuất `.fcproj` thuần (`V1_Aroll`, `V2_Broll_Paper`, `T1_Headlines_Native`, `T2_Subtitles_Native`, `A1_Master_Audio`) để biên tập trực tiếp mọi lớp chữ trên FilmCraft GUI.
   - `filmcraft+playwright`: xuất `.fcproj` với 12 kiểu alpha `.mov` (`qtrle`) của Playwright đặt lên `V3_Alpha_Overlays`.
   - `filmcraft+hyperframes`: phân bổ ~30–35% beat hero/motion (`polarity_rapid_font_swap`, `vector_bbox_masked_rise`, `brush_highlight_3font`, `smoky_halo_ink_sweep`, `handwritten_script_glow`) cho **HyperFrames `v0.10.15`** (`--format mov --quality looks` → ProRes 4444 `yuva444p12le`), các beat thường qua Playwright `v12.5`, và **tự động fallback từng beat về Playwright** nếu máy chưa cài HyperFrames hoặc gặp lỗi render (ghi rõ log stderr + `hyperframes_adapter_report.json`).
2. **Mở khóa HyperFrames `v0.10.15` trên Linux:**
   ```bash
   chmod go-w ~/.cache
   which hyperframes && hyperframes --version
   hyperframes doctor
   ```
   *(Lưu ý: nếu `~/.cache` có quyền ghi cho `group/other`, HyperFrames sẽ từ chối khởi chạy Chrome; lệnh `chmod go-w ~/.cache` khắc phục triệt để.)*
3. **Kiểm chứng & mở `.fcproj` trên FilmCraft `0.21.0`:**
   ```bash
   ~/.venvs/video-skills/bin/python scripts/tools/filmcraft_cli.py --project <out.fcproj> open
   # Xác nhận: {"ok": true, "missingMedia": 0}
   /home/vmiz/.local/bin/filmcraft <out.fcproj>
   ```

---

## 3. Bảng 10 Lỗi Thực Tế Đã Khắc Phục & Khóa Chống Thoái Hóa

| # | Lỗi thực tế gặp phải | Nguyên nhân gốc | Cách vá dứt điểm trong Engine | Cổng chống tái phát |
| :-: | :--- | :--- | :--- | :--- |
| **1** | **Chặt đôi mệnh đề / từ cụt cuối nhịp** (`"ảnh sản"`, `"hiện"`, `"như thế này"`) | Chia beat cố định theo số giây (`~2.3s`) và để `"này"` chặn mốc tách `"Hãy bình luận"`. | Ngắt theo mệnh đề + `COMPOUND_PHRASES` + `DANGLING_END_WORDS` + ưu tiên ngắt sau dấu phẩy/chấm; bảo vệ cụm từ ghép tiếng Việt. | `tests/test_engine.py` + `brain/02_rhythm_pacing_flow.md` |
| **2** | **Double Text & lọt nhãn nội bộ** (`TENSION`, `SPLIT VIEW`, `Mong muốn`) | Nhét thẳng câu phụ đề làm tiêu đề và in tên `arc_role`/`layout` lên badge UI. | Tách cứng `headline_text` (1–4 từ khóa, `>= 21%` nhịp thở để `""`) khỏi `subtitle_text`; xóa sạch badge kỹ thuật. | `master_gate.check_placeholders()` + `test_overlay_renderer_html_and_fonts` |
| **3** | **Phụ đề đè mặt / cằm** | Đặt phụ đề ở giữa khung hoặc cố định `y` không đọc `face_box`. | Khóa `sub-rail` tại `y = 72.5%–76%` (`top: 1392px`, luôn `>= chin_y + 28px`) và mọi Hero/Card nằm trên `crown_y`. | `test_overlay_renderer_html_and_fonts` + `styles/editorial_pinterest/FRAME.md` |
| **4** | **Text chính nhìn bị tĩnh dù đã viết CSS animation** (`v5`) | `duration = 200ms` + easing quá dốc đầu khiến `t = 66ms` (frame 2) đã đạt `opacity = 0.90`; không có drift/exit. | Tách từng từ `320–360ms`, stagger `+125–150ms`, thêm `heroDrift` (`scale 1.0 → 1.038`) và `heroExit` `140ms`. | Bắt buộc cắt `headline_motion_strip.jpg` (`0 → 400ms`) kiểm chứng bằng mắt |
| **5** | **Polarity Cut nổ sớm `1.2s` hoặc ló chữ trước nền giấy** | Kích hoạt Polarity từ `beat.start_s` thay vì từ khóa nói; dùng CSS `animation-fill-mode: both` làm `opacity: 1` trước delay; trùng `const POL_START` khi render nhiều beat trên 1 tab. | Neo vào `keyword_start_ms` + trích chuỗi 3 cú đấm theo Whisper word-timestamp (`Giả Trân` → `Bóng Bẩy` → `Nhựa`); bọc JS trong IIFE và điều khiển `opacity` deterministic trong `window.__setTimeMs`. | `docs/assets/polarity_3punch_strip.jpg` + `brain/02_rhythm_pacing_flow.md` |
| **6** | **Trắng ruột 3 ảnh Polaroid & rơi về font hệ thống** | `page.set_content()` chạy ở origin `about:blank` bị Chrome chặn tài nguyên `file://`. | Nạp mỗi beat qua file HTML tạm bằng `page.goto(tmp.as_uri())` và nhúng ảnh thẻ bằng `data:image/jpeg;base64,...`. | Kiểm tra trực quan `typo_specimen_9_to_12.jpg` & `v8_polish_check.jpg` |
| **7** | **Vệt đen hẹp thô trên B-roll sáng (`B13`) & ánh tím ám mặt (`00:05.5s`)** | Dùng `.smoky-halo` chỉ bọc sát chiều cao dòng chữ và blend light-leak màu hồng tím ở `0.52` opacity. | Thay bằng **Bottom Gradient Scrim `32%`** + **Top Scrim `<= 0.34`** full-width tan mịn không thấy mép, nâng chữ vàng `#FDE047`; thay light-leak tím bằng **Warm Amber Edge-Only** (`opacity <= 0.30`). | `docs/assets/v8_polish_check.jpg` + `brain/03_visual_motivation.md` |
| **8** | **Trùng nguồn clip/ảnh B-roll giữa các beat (`B01/B02` lặp sang `B07`, `B13` lặp sang `B14`)** | `before_after_cards` tái sử dụng ảnh trích từ `B01`/`B02`; `B14` chạy lại `screen_strip` gõ phím. | Tập `used_paths` toàn cục cấm tái sử dụng bất kỳ file clip nào trong 1 video; thay `B14` bằng **Social Editorial Comment Mockup** typing + Send pop. | Kiểm định `Unique == Total` (`10/10` ở v8) |
| **9** | **Lệch thời lượng video/audio ở bản full (`41.617s` vs `40.768s`)** | Input `-stream_loop -1` và `-loop 1` khiến nhánh `overlay` tiếp tục đẩy frame sau khi A-roll kết thúc dù có `-shortest`. | Tự động khóa tham số đầu ra `-t <video_duration_s>` theo `media_probe.py` cho mọi bản render full. | `master_gate.py` chặn cứng `av_duration_drift > 0.25s` |
| **10** | **Tách dấu tiếng Việt khi làm hiệu ứng lộ từng ký tự (`#12`)** | Cắt chuỗi theo từng codepoint thô ở dạng NFD hoặc chưa gom combining marks. | Chuẩn hóa toàn bộ text bằng `unicodedata.normalize("NFC", s)` + tách cụm ký tự `_graphemes_nfc()` gom mọi combining diacritics vào ký tự gốc. | `docs/assets/typo_specimen_9_to_12.jpg` |

---

## 4. Quy trình Train thêm Video Mẫu Mới (Không Phá Vỡ Style Ổn Định)

1. **Tạo symlink không dấu & giải phẫu định lượng:**
   ```bash
   ln -sfn "/đường/dẫn/thư/mục/mẫu" training/_ref_new_link
   ~/.venvs/video-skills/bin/python training/deconstruct_editor_ref.py \
     --input training/_ref_new_link/<ref>.mp4 --out-dir training/<ref_name>
   ```
2. **Đo Motion Strip `10 fps` (`0.8s–1.0s`):** Cắt dải khung hình đúng khoảnh khắc text/card/transition xuất hiện để đọc chính xác `duration_ms`, `stagger_ms` và đường cong easing từ pixel thật (không đoán mò).
3. **Phân loại trước khi tích hợp:**
   - Kỹ thuật **cùng chất thẩm mỹ** → chuẩn hóa bảng màu theo `styles/editorial_pinterest/FRAME.md`, bổ sung thành chiêu mới trong `styles/_shared/typography_layout_bible.md` và render specimen kiểm tra tiếng Việt NFC trước khi chạy full.
   - Kỹ thuật **khác hẳn gu** (ví dụ nền xanh chuối neon hoặc collage cắt dán stop-motion) → tách thành Style Pack mới trong `styles/<new_style>/FRAME.md` + `editor_dna.yaml`, tuyệt đối không pha tạp vào `editorial_pinterest`.
4. **Khóa mọi góp ý sau mỗi lần duyệt video bằng `notes_to_rules.py`:**
   ```bash
   ~/.venvs/video-skills/bin/python training/notes_to_rules.py \
     --notes my_review_notes.txt --style editorial_pinterest
   ```
   Sau khi sửa code, luôn chạy đủ 7 bộ kiểm định (`test_structure.py`, `test_engine.py`, `test_training.py`, `test_modes.py`, `test_neon_hud_style.py`, `test_cinema_podcast_style.py`, `test_style_hub.py`) và kiểm tra trực quan contact sheet trước khi commit.
