# Pro FilmCraft Director — Session Handoff Snapshot (`v13.0.0`)

> **Mục đích:** Tài liệu "1-file context" đóng băng toàn bộ lịch sử quyết định kiến trúc, bản đồ hệ thống, lỗi thực tế đã vá (gotchas), cấu hình máy `vmiz`, và Bootstrap Prompt để bất kỳ phiên New Chat nào (Antigravity / Claude Code) hoặc thành viên mới trong team đều có thể tiếp quản đúng mạch trong 60 giây.
> **Mốc Git hiện tại:** `main` @ tag **`v13.0.0`** (`0a6982d`, kế thừa trực tiếp Golden Baseline `v12.5.0` @ `1a1f6cb`).
> **Repo:** `https://github.com/thanhvo-200516th/pro-filmcraft-director`

---

## 1. Lịch sử Tiến hóa & Quyết định Kiến trúc

| Giai đoạn | Mốc / Commit | Quyết định cốt lõi & Kết quả đã kiểm chứng |
| :--- | :--- | :--- |
| **Giai đoạn 1 — Polish & Khóa chất lượng (`v8`)** | Tiền `v12.5.0` | Vá dứt điểm 6 lỗi trên bản Full 40.8s: sync Punch #2 `Bóng Bẩy` theo word-timestamp, dứt sạch biên `B08→B09` & `B13→B14`, bỏ vệt đen hẹp thay bằng Bottom/Top Gradient Scrim mềm, cấm lặp nguồn B-roll (`10/10` nguồn độc lập), lấp điểm trũng `4.2s` ở `B09` bằng sub-pill check, thay CTA bằng Social Comment Mockup + BGM fade-out `300ms`. Đạt **`-14.06 LUFS / -1.2 dBTP`**, `43` SFX 3 tầng, `master_gate.py` `PASS`. |
| **Giai đoạn 2 — Golden Baseline** | `v12.5.0` (`1a1f6cb`) | Đóng băng kiến trúc 5 khối Editor-Brain (`brain/`, `styles/`, `engine/`, `presets/`, `training/`), 12 kiểu Typography & Motion chuẩn WAAPI (`#1→#12`, tiếng Việt NFC), 6 ảnh kiểm chứng trong `docs/assets/`, `README.md` + `docs/BUILD_PLAYBOOK.md`, dọn sạch file tạm và push lên `main`. |
| **Giai đoạn 3 — Kiến trúc 4 chế độ Hybrid** | `v13.0.0` (`0a6982d`) | Bổ sung cờ `--mode {fast-mp4,filmcraft-only,filmcraft+playwright,filmcraft+hyperframes}` (mặc định `fast-mp4` giữ tương thích 100% `v12.5.0`) cùng 2 adapter `engine/adapters/filmcraft_adapter.py` và `engine/adapters/hyperframes_adapter.py`. Nghiệm thu Full Master 40.8s (`14` beat): `5/14` beat (`35.7%`) render bằng HyperFrames `v0.10.15` ProRes 4444 (`0` lỗi fallback), `master_40s_v13_hf.fcproj` mở `ok: true, missingMedia: 0`, `master_gate.py` & `4/4` bộ test `PASS`. |

### Lý do chọn tỷ lệ ~65–70% FilmCraft + ~30–35% HyperFrames (và KHÔNG dùng Native Text cho chế độ Hybrid)
1. **Vai trò phân tách rõ ràng:**
   - **FilmCraft `0.21.0` (~65–70% lõi NLE):** Quản lý trục timeline đa track (`V1_Aroll`, `V2_Broll_Paper`, `V3_Alpha_Overlays`, `A1_Master_Audio`), điểm cắt, B-roll, `Paper 1.mp4`, âm thanh `-14 LUFS`, `14` beat markers — cho phép editor mở `.fcproj` chỉnh sửa trực tiếp bằng GUI bất cứ lúc nào.
   - **HyperFrames `v0.10.15` (~30–35% motion-graphics cao cấp):** Render `5/14` beat đồ họa/motion chủ lực thành **ProRes 4444 alpha 12-bit (`yuva444p12le`)**, giữ trọn độ mịn chữ, glow, đường gióng và khả năng mở chỉnh từng scene trong HyperFrames Desktop App.
   - **Playwright `v12.5`:** Render nhanh `9/14` beat tiêu chuẩn (subtitle 2 tầng, nhịp thở) và đóng vai trò **lưới an toàn fallback tự động** khi thiếu hoặc lỗi HyperFrames CLI.
2. **Vì sao KHÔNG dùng Text Native của FilmCraft cho chế độ Hybrid:**
   - Native Text (`graphics.newText`) của FilmCraft chỉ phù hợp tiêu đề/phụ đề cơ bản (font, size, màu, drop shadow), **không thể tái hiện** 12 chiêu biên đạo WAAPI/CSS như vệt brush đỏ rượu 3 font (`#9`), khung Vector Bounding-Box 8 chấm neo (`#10`), Polarity 3 nhịp đấm đồng bộ từng millisecond (`B05`), ink sweep giữ dấu NFC (`#12`) hay Social Comment Mockup (`B14`).
   - Do đó, `native_text` (`T1_Headlines_Native`, `T2_Subtitles_Native`) được tách riêng cho `--mode filmcraft-only`, còn `--mode filmcraft+playwright` và `--mode filmcraft+hyperframes` đặt lớp đồ họa alpha `.mov` lên track `V3_Alpha_Overlays`.

---

## 2. Bản đồ Hệ thống Đầy đủ

- **5 Khối Cốt lõi (KHÔNG đọc `_archive_legacy/`):**
  - `brain/`: `01_story_emotion_arc.md` → `05_emotional_editing_dna.md` (tư duy biên tập, cảm xúc, nhịp cắt, động cơ thị giác).
  - `styles/`: `_shared/typography_layout_bible.md` (12 kiểu `#1→#12`), `_fonts/` (10 file `.ttf` tiếng Việt NFC offline), 4 Style Packs (`editorial_pinterest`, `dviet_dark_tutorial`, `cinematic_essay_43`, `dark_agency_bento`).
  - `engine/`: 7 CLI xác định (`media_probe.py`, `transcribe_and_beat.py`, `broll_director.py`, `overlay_renderer.py`, `audio_designer.py`, `composer.py`, `master_gate.py`) + `asr_fixes.py`, `footage_library.py`.
  - `presets/`: `edit_bible_talking_head.yaml`, `asr_fixes_vi.json`, `sfx_catalog.json`, `sfx_micro_sync_rules.json`, `platform_safe_zones.json`.
  - `training/`: `deconstruct_editor_ref.py`, `notes_to_rules.py` (mọi kết quả chạy thử lưu trong `training/station*/` đã được `.gitignore` chặn).
- **Lớp Adapter `v13.0.0` (`engine/adapters/`):**
  - `engine/adapters/filmcraft_adapter.py`: chuyển `beats.json`, `broll_plan.json`, `overlays/*.mov`, `audio_mix.wav` → `*.craft.json` (được `fc_build.validate()` kiểm tra 0 lỗi) → gọi vendored `fc_build_fast.py` + `Xvfb` dựng `.fcproj` → tự động mở kiểm chứng qua `scripts/tools/filmcraft_cli.py --project <out.fcproj> open`.
  - `engine/adapters/hyperframes_adapter.py`:
    - **`HYPERFRAMES_MOTION_STYLES`** (`5` kiểu hero ~30–35% video):
      1. `polarity_rapid_font_swap` (`B05`)
      2. `vector_bbox_masked_rise` (`B06`)
      3. `brush_highlight_3font` (`B10`)
      4. `smoky_halo_ink_sweep` (`B12`)
      5. `handwritten_script_glow` (`B14`)
      *(Có thể ghi đè bằng `--hf-styles` hoặc ép 100% bằng `--hf-all`.)*
    - **Cơ chế Fallback tự động:** Nếu `HYPERFRAMES_BIN` không tồn tại, `hyperframes` chưa cài trên `PATH`/`~/.local/bin/`, CLI lỗi hoặc bất kỳ beat nào render thất bại → ghi log stderr `[hyperframes_adapter] FALLBACK -> playwright_v12.5 | beat=<id> | reason: ...`, tự gọi `overlay_renderer.py --only-beats ...` bù đúng các beat thiếu, và ghi đầy đủ phân bổ vào `hyperframes_adapter_report.json`.
- **Kiểm thử tự động (`tests/` — 4/4 PASS):** `test_structure.py`, `test_engine.py`, `test_training.py`, `test_modes.py`.

---

## 3. Các Lỗi Thực tế & Quy tắc Đã khóa (Gotchas)

1. **Lỗi quyền `/home/vmiz/.cache` chặn HyperFrames Chrome:**
   - Nếu `~/.cache` mở quyền ghi cho group/other (`drwxrwxr-x`), HyperFrames `v0.10.15` sẽ từ chối khởi chạy Chrome. **Khắc phục bắt buộc:** `chmod go-w ~/.cache && hyperframes doctor`.
2. **HyperFrames chặn nạp tài nguyên `file:///` trong browser:**
   - `build_hyperframes_composition()` tự động quét mọi URI `file:///...` (font `.ttf` trong `styles/_fonts/` và ảnh cục bộ), tạo symlink sang `<comp_dir>/assets/local/<name>` và viết lại đường dẫn tương đối `assets/local/...` → xóa sạch 100% `[Browser:ERROR]`.
3. **Cầu nối thời gian Zero-CDN (`window.__timelines[id]` → `window.__setTimeMs`):**
   - Thay vì tải GSAP từ CDN, `hyperframes_adapter.py` đăng ký controller tối giản lên `window.__timelines[comp_id]` gọi thẳng `window.__setTimeMs(cur * 1000)` trên mỗi frame seek của HyperFrames → render offline 100%, tốc độ ~6s/beat, khớp từng millisecond với WAAPI `v8`.
4. **Hệ đơn vị & chống overlap của FilmCraft `fc_build.py`:**
   - FilmCraft dùng **phần trăm (`0..100+`)** cho `motion.scale` (`100.0` = 100%, `68.0` = 68%) và `shadow.opacity` (`85.0`, `92.0`), **pixel** cho `position` (`[540.0, 555.0]`), và báo lỗi cứng nếu 2 clip trên cùng 1 track chồng thời gian → `_sanitize_non_overlapping()` luôn giữ khe an toàn `>= 17ms` và kẹp độ dài `src_dur - 0.05s`.
5. **10 Luật chống thoái hóa (`master_gate.py` & `notes_to_rules.py`):**
   - Khóa `color_range=tv`, `bt709`, `lutyuv=y='clip(val,22,233)'`, `-14.0 LUFS / <= -1.2 dBTP`, khóa `-t <video_duration_s>` chống lệch A/V `> 0.25s`.
   - Khóa tiếng Việt `NFC` (`_graphemes_nfc`), cấm Double Text, cấm badge nội bộ (`TENSION`, `SPLIT VIEW`...), cấm placeholder (`Mong muốn`, `Điểm nhấn 1`), phụ đề cố định `y = 72%–76%` dưới cằm (`face_box`), cấm lặp nguồn B-roll trong cùng 1 video.

---

## 4. Bản đồ Môi trường & Tài sản Cục bộ trên máy `vmiz`

| Thành phần | Đường dẫn thực tế trên máy `vmiz` | Phiên bản / Vai trò |
| :--- | :--- | :--- |
| **Repo chính** | `/home/vmiz/opa-software/pro-filmcraft-director` | Nhánh `main` @ `v13.0.0` |
| **Python Main Venv** | `/home/vmiz/.venvs/video-skills/bin/python` | `Python 3.12.3` (`playwright`, `faster-whisper`, `opencv`, `pillow`, `pyyaml`, `numpy`) |
| **Python CLIP Venv** | `/home/vmiz/.venvs/footage/bin/python` | `Python 3.12.3` (`torch 2.15.0+cpu`, `open_clip_torch 3.3.0`) |
| **FilmCraft NLE** | `/home/vmiz/.local/bin/filmcraft` | `0.21.0` (chạy headless với `/usr/bin/Xvfb` qua `craftctl.py`) |
| **HyperFrames CLI** | `/home/vmiz/.local/bin/hyperframes` | `0.10.15` (`~/.local/opt/node/lib/node_modules/hyperframes/bin/hyperframes.mjs`) |
| **FFmpeg / FFprobe** | `/home/vmiz/.local/bin/ffmpeg` · `/home/vmiz/.local/bin/ffprobe` | `n8.1.3-25-g611cec792a-20261028` |
| **Chrome & Xvfb** | `/usr/bin/google-chrome` · `/usr/bin/Xvfb` | `Google Chrome 158.0.8127.36` |
| **Kho Media `TNEDIT`** | `/home/vmiz/Thanh/Media/TNEDIT/` | `02_SFX/`, `06_B-Roll/.footage_index/index.json`, `07_Assets/` (`Paper 1.mp4`, Vignette), `08_Nhac_Nen/` |
| **Gói Backup Cục bộ** | `/home/vmiz/opa-software/releases/pro-filmcraft-director-v13.0.0/` | Mã nguồn sạch `.zip` + `acceptance_proof/` + `MANIFEST.txt` (SHA-256) |

> Danh sách khóa đầy đủ phiên bản package & lệnh cài máy mới xem tại [`docs/ENV_SNAPSHOT_v13.md`](./ENV_SNAPSHOT_v13.md).

---

## 5. Bootstrap Prompt cho New Chat sau

Copy nguyên khối dưới đây khi mở phiên mới trên Antigravity hoặc Claude Code:

```text
Làm việc trong repo `/home/vmiz/opa-software/pro-filmcraft-director` (nhánh `main`, mốc `v13.0.0`, KHÔNG đọc `_archive_legacy/`).
Trước khi thao tác, hãy đọc nhanh đúng 2 file: `SKILL.md` và `docs/SESSION_HANDOFF_v13.md` (tra thêm `docs/ENV_SNAPSHOT_v13.md` nếu liên quan môi trường).
Quy tắc bất biến:
- Giữ nguyên kiến trúc 5 khối (`brain/`, `styles/`, `engine/`, `presets/`, `training/`) + 4 chế độ `--mode` (`fast-mp4`, `filmcraft-only`, `filmcraft+playwright`, `filmcraft+hyperframes`) và cơ chế tự fallback Playwright `v12.5`.
- Mọi thay đổi code phải chạy qua `tests/test_structure.py`, `tests/test_engine.py`, `tests/test_training.py`, `tests/test_modes.py` (100% PASS) và `engine/master_gate.py` (`PASS`).
- Không commit file media nặng (`*.mp4`, `*.mov`, `*.wav`, `*.fcproj`) hay thư mục scratch `training/station*/` vào Git; dùng venv `~/.venvs/video-skills/bin/python` và `~/.venvs/footage/bin/python`.
- Tuân thủ quy trình Approve-First (duyệt `beat_plan.md` → preview 15s `--preview-sample` → full master).

Yêu cầu của phiên này: <điền mục tiêu mới ở đây>
```

---

## 6. Backlog Kế tiếp (Đã thống nhất, chưa triển khai)

1. **Test thực chiến footage mới + `--assets` sản phẩm thật:** Chạy trọn quy trình 2 trạm khóa trên video quay thật mới cùng ảnh/video sản phẩm của khách hàng (`B01.mp4`, `B02_1..3.jpg`, `B07_before/after.jpg`) ở chế độ `--mode filmcraft+hyperframes` và kiểm chứng mở chỉnh tay trên FilmCraft GUI.
2. **Đồng bộ bản copy cũ bên `video-agent-server` (nếu cần):** Đánh giá và nâng cấp bản copy `v11` trong workspace `video-agent-server` (đang được giữ nguyên độc lập theo yêu cầu) sang chuẩn `v13.0.0` khi sẵn sàng rollout sang server.
3. **Mở rộng kho block/motion HyperFrames cho `v13.1+`:** Khai thác trực tiếp registry block của HyperFrames (biểu đồ động, kinetic 3D card, transitions nâng cao) và thiết kế thêm Style Pack tách biệt (`neon_creator_showcase`, `mixed_media_docu`) mà không pha tạp vào `editorial_pinterest`.
