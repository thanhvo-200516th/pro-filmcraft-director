# 37. A-Roll / B-Roll Production, Batch & Studio Helpers (`scripts/production/`)

Module hợp nhất từ `opa-video-studio v3.6.6` (phần tiền kỳ, chạy lô, tách phông xanh và thao tác nhanh trên `.fcproj`).

## 1. Tách kịch bản A-Roll (HeyGen) & B-Roll (Google Flow / Muse)
- `scripts/production/analyze_and_scaffold.py`: phân tích kịch bản thành thư mục đánh số `01_a-roll-1.mp4`, `02_b-roll-1.mp4` + `02_voice-b-roll-1.mp3` + báo cáo `00_BAO_CAO_PHAN_TICH_AROLL_BROLL.md`.
- `scripts/production/render_heygen_aroll.py` + `aroll_bank.py` + `heygen_looks.py`: tạo/quản lý A-Roll từ HeyGen (key do người dùng cung cấp).
- `scripts/production/render_muse_broll.py` + `muse_gen.py` + `broll_fix.py`: tạo/chuẩn hoá B-Roll không giọng, không chữ (`no_voice`, `no_text`).
- `scripts/production/normalize_tts.py`: chuẩn hoá âm lượng voice-off TTS trước khi ghép timeline.

## 2. Chạy lô nhiều video (Batch)
- `scripts/production/batch_plan.py`: lập kế hoạch chạy lô nhiều kịch bản / nhiều video.
- `scripts/production/batch_report.py`: tổng hợp báo cáo chất lượng & đường dẫn xuất cho cả lô.

## 3. Phông xanh, Framing & Tiện ích FilmCraft
- `scripts/production/chroma_studio.py`: tách phông xanh / thay nền studio.
- `scripts/production/studio_plate.py` & `frame_person.py`: căn khung nhân vật và nền studio.
- `scripts/production/open_in_app.py`: mở `.fcproj` trực tiếp trong cửa sổ FilmCraft để người dùng duyệt.
- `scripts/production/fc_fast_patch.py`: vá nhanh thuộc tính trực tiếp vào `.fcproj` (< 0.05 s) khi tinh chỉnh hậu kỳ.
- `scripts/production/contact_sheet.py`: xuất bảng khung hình kiểm tra nhanh.
