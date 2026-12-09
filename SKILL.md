---
name: pro-filmcraft-director
description: >-
  Editor-grade AI video editing director (v13.2.0) with a modular Editor Brain (story/emotion arc, non-metronomic rhythm & micro-pauses, motivated visuals, emotional editing DNA), Plug & Play Multi-Style Hub (`styles/registry.json`, `--list-styles`, `--style {editorial_pinterest,neon_hud_tutorial,cinema_podcast_coral}`, default `editorial_pinterest`), 4-mode hybrid production engine (`fast-mp4`, `filmcraft-only`, `filmcraft+playwright`, `filmcraft+hyperframes` with automatic Playwright & `rvm-matte` fallback), FilmCraft 0.21.0 `.fcproj` NLE timeline adapter, HyperFrames v0.10.15 ProRes 4444 alpha motion adapter, Measure-First FFmpeg engine (exact float src_fps, bt709/tv, -14 LUFS, Approve-First 15s preview, Partial Re-render, 12-style WAAPI overlays, CLIP B-roll, 3-tier SFX), and Editor-DNA training tools. Do NOT use for multi-character AI short dramas (use flow-dr-studio / short-drama-studio) or standalone React/HTML frameworks (use remotion-* / hyperframes-*).
metadata:
  version: "13.2.0"
---

# Pro FilmCraft Director (`v13.2.0`) — Multi-Style Hub + FilmCraft/HyperFrames Hybrid Architecture

## 1. Kiến trúc 5 Khối (Tuyệt đối không đọc `_archive_legacy/`)
- **`brain/`** — Bộ não Video Editor (đọc trước khi lên storyboard):
  - [01_story_emotion_arc.md](./brain/01_story_emotion_arc.md): 6 nhãn cảm xúc/năng lượng (`HOOK` → `BUILDUP` → `TENSION` → `PROOF` → `PAYOFF` → `CTA`), cấm năng lượng phẳng.
  - [02_rhythm_pacing_flow.md](./brain/02_rhythm_pacing_flow.md): nhịp cắt không đều máy, giữ micro-pause `150–300ms`, J/L-cut `3–4 frames`, Polarity 3 nhịp đấm chuẩn word-timestamp.
  - [03_visual_motivation.md](./brain/03_visual_motivation.md): cắt có động cơ, chống tường trống, bottom/top gradient scrim mềm trên B-roll sáng, cấm trùng lặp nguồn B-roll.
  - [04_ai_editing_patterns.md](./brain/04_ai_editing_patterns.md): 5 pattern kiến trúc chuẩn (Design System, Approve-First, Partial Re-render, Notes→Rules, Alpha Overlay).
  - [05_emotional_editing_dna.md](./brain/05_emotional_editing_dna.md): DNA dựng giàu cảm xúc (mật độ biến đổi thị giác, nhịp thở camera, dynamic 2-tier subtitle, soundscape 3 tầng).
- **`engine/`** — Lõi kỹ thuật xác định (black-box: luôn chạy `--help` trước, không đọc full source):
  - `media_probe.py`: Measure-First đo `src_fps` dạng `float`, `duration`, `mean_luma`, `fg_bg_contrast`, `face_box`.
  - `transcribe_and_beat.py`: Whisper `large-v3-turbo → small → base` + `asr_fixes.py` → xuất `beats.json` + `beat_plan.md` xoay vòng 12 kiểu animation không lặp liền kề.
  - `broll_director.py`: truy vấn kho 256-clip CLIP (`~/.venvs/footage`) với `--assets` / `--demo-fill` (`product_video_card`, `polaroid_fan_3`, `before_after_cards`, `cta_comment_mockup`, `screen_strip`, `cutaway`), cấm trùng lặp nguồn.
  - `overlay_renderer.py`: render alpha `.mov` 12 phong cách WAAPI chuẩn tiếng Việt NFC (`styles/_fonts/`) + xuất `visual_events.json`.
  - `audio_designer.py`: phối 3 tầng Event-Driven SFX (`-9..-23 dB`, chống lặp 6s) + BGM ducking/swell + resolve `300ms` cuối → master `-14.0 LUFS / <= -1.2 dBTP`.
  - `style_hub.py`: Sổ đăng ký trung tâm nạp động `styles/registry.json` → `manifest.json` + `preset.json` + `adapter.py` (không dùng `if/elif` cứng trong lõi engine).
  - `composer.py`: Multi-Style Hub Router (`--list-styles`, `--style <style_id>` mặc định `editorial_pinterest`) + 4 chế độ `--mode` (`fast-mp4`, `filmcraft-only`, `filmcraft+playwright`, `filmcraft+hyperframes` tự fallback Playwright khi thiếu CLI).
  - `neon_hud_engine.py`: động cơ tham số hóa Transcript-First cho `styles/neon_hud_tutorial/adapter.py` (Acid-Lime `#D8FA04`/`#14130D`, 5 sắc thái chuyển cảnh `nh_transitions` V5.1, bumper `1.0s` wipe-up, scale-kick `+3.0%/340ms`, CTA SVG depth + graceful fallback khi thiếu `rvm-matte`).
  - `cinema_podcast_engine.py`: động cơ tham số hóa Transcript-First cho `styles/cinema_podcast_coral/adapter.py` (A24/DaVinci warm moody studio, chữ `Playfair Display Italic` đỏ san hô `#E0634D` sau đầu + fallback, micro-caption trắng `1–3` từ không hộp, tấm chuyển cảnh đỏ san hô `#F85A41→#DA4939`, chùm B-roll `0.8s`, Tension Breath chống khung đen chết & Optical Rack-Focus).
  - `adapters/filmcraft_adapter.py` & `adapters/hyperframes_adapter.py`: xuất `.fcproj` mở chuẩn trên FilmCraft `0.21.0` (`missingMedia: 0`) và render HyperFrames `v0.10.15` có fallback an toàn.
  - `master_gate.py`: cổng chặn cứng lệch A/V `> 0.25s`, sai `color_range`, placeholder rác, vi phạm Safe Zone.
- **`styles/`** — **Multi-Style Hub** độc lập Plug & Play ([`registry.json`](./styles/registry.json) + mỗi gói `styles/<style_id>/{manifest.json, style_dna.md, preset.json, rules.md, [adapter.py]}` + `_fonts/`).
- **`training/`** — Học gu dựng (`deconstruct_editor_ref.py`, `notes_to_rules.py --style <id> --style-only`).
- **`presets/`** — Thông số định lượng (`edit_bible_talking_head.yaml`, `asr_fixes_vi.json`, `sfx_catalog.json`, `sfx_micro_sync_rules.json`, `platform_safe_zones.json`).

## 2. Hai Giao thức Bắt buộc của Agent (Multi-Style Hub)

### Protocol A — Chọn Style khi Edit (`EDIT MODE`)
1. Khi người dùng đưa video source + tên hoặc mô tả style (vd *"dựng kiểu neon hud"*, *"edit theo editorial cũ"*), Agent **bắt buộc** tra [`styles/registry.json`](./styles/registry.json) (hoặc chạy `engine/composer.py --list-styles`), đối chiếu đúng `style_id` / `aliases`, rồi thực thi pipeline với `--style <style_id> --mode <mode>` theo nguyên tắc **Transcript-First** (bám word-level timestamps).
2. Nếu người dùng **chưa nêu rõ style**, Agent chạy `python engine/composer.py --list-styles` và liệt kê danh sách style hiện có để người dùng chọn 1 dòng trước khi bắt đầu render.

### Protocol B — Lưu Style Mới sau khi Train (`TRAINING -> GRADUATE MODE`)
1. Mọi đợt train video mẫu mới **luôn chạy 100% trong sandbox `/tmp/ag_session_<id>/`** (tuyệt đối không sửa repo chính) cho đến khi người dùng duyệt bản final.
2. Khi người dùng ra lệnh *"lưu thành style mới `<style_id>`"*, Agent thực hiện tuần tự trên nhánh mới:
   - Đóng gói chuẩn vào `styles/<style_id>/`: `manifest.json`, `style_dna.md`, `preset.json`, `rules.md`, và `adapter.py` (nếu có bộ component/transition riêng).
   - Đăng ký thêm 1 mục vào [`styles/registry.json`](./styles/registry.json) (KHÔNG sửa logic style cũ).
   - Viết test mới cho `<style_id>` và chạy **toàn bộ `tests/`** xác nhận **100% PASS** (0 thoái hóa `editorial_pinterest` và mọi style trước đó).

## 3. Quy trình Thực thi 7 Bước (2 Trạm Khóa Approve-First)
1. **Measure-First:** `media_probe.py --input <in.mp4> --out <work>/probe.json`
2. **Trạm 1 — Beat Plan:** `transcribe_and_beat.py --input <in.mp4> --work-dir <work> --style <style_id>` → duyệt `<work>/beat_plan.md` trong 30 giây.
3. **B-roll & Asset Slots:** `broll_director.py --beats <work>/beats.json --out <work>/broll_plan.json [--assets <dir> | --demo-fill]`
4. **Alpha Overlays & Visual Events:** *(cho `editorial_pinterest`)* `overlay_renderer.py --beats <work>/beats.json --probe <work>/probe.json --broll-plan <work>/broll_plan.json --events-out <work>/visual_events.json --overlay-dir <work>/overlays --use-real-paper-bg`
5. **3-Tier Audio Master:** `audio_designer.py --input <in.mp4> --beats <work>/beats.json --broll-plan <work>/broll_plan.json --visual-events <work>/visual_events.json --out-wav <work>/audio_mix.wav --cue-sheet <work>/audio_cue_sheet.json`
6. **Trạm 2 — Compose (`--preview-sample` 15s trước):** `composer.py --style <style_id> --mode {fast-mp4|filmcraft-only|filmcraft+playwright|filmcraft+hyperframes} --input <in.mp4> --probe <work>/probe.json --beats <work>/beats.json --audio-mix <work>/audio_mix.wav --out <out.mp4>`
7. **QA Gate (Bắt buộc):** `master_gate.py --master <out.mp4> --work <work>` (và `filmcraft_cli.py --project <out.fcproj> open` cho các mode `.fcproj`) — chỉ bàn giao khi `verdict == "PASS"` (exit `0`). Xem đầy đủ tại [`README.md`](./README.md) và [`docs/BUILD_PLAYBOOK.md`](./docs/BUILD_PLAYBOOK.md).
