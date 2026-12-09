# Style-Isolated Rules: `neon_hud_tutorial`

> Luật riêng rút ra qua 5 vòng đạo diễn (`V1 → V5.1`) cho riêng `neon_hud_tutorial` (tuyệt đối không trộn sang `editorial_pinterest` hay các style khác).

- `[PACING @ 00:00]` Bắt buộc **Transcript-First Component Routing** — cấm ép khuôn thứ tự block cố định lệch câu thoại; cấm che mặt người nói bằng Bumper trong câu tự giới thiệu (`nh_speaker_id_hud`).
- `[VISUAL @ 00:11]` Cấm tuyệt đối chèn clip stock người lạ phá continuity ở Pain Point; dùng Split Visual Inspector hoặc asset thật (`--assets`) kèm `T1` Chromatic Aberration RGB mảnh (`5–8px / 220ms`, cấm thanh màu phẳng dày).
- `[PACING @ 00:02]` Mọi chuyển cảnh HUD ↔ HUD chạy `260–300ms` đường cong `expoOut` (`cubic-bezier(0.16, 1, 0.3, 1)`), nối đuôi không lộ tường trống (`02.50s`), và thu gọn dứt khoát trước khi beat sau mở (`0%` bóng mờ chồng chữ tại `14.83s`).
- `[PACING @ 00:21]` 3 Bumper chương `NO.1 / NO.2 / NO.3` giữ tổng thời lượng `1.00–1.02s` (J-cut `-140ms`, `230ms` vào + `~540ms` drift giữ nhịp đọc + `235ms` smooth directional wipe-up); số `NO.x` tắt sạch trong `105ms` đầu để đảm bảo `0%` bóng ma trên trán/mắt.
- `[VISUAL @ 00:37]` Chữ CTA sau đầu (`nh_cta_depth_100`) bắt buộc render bằng **native inline `<svg>` `<linearGradient>` + `<feGaussianBlur>`** (cấm `-webkit-background-clip: text` gây rác pixel nhấp nháy trên Chromium/ProRes 4444); đồng bộ 100% color grade giữa A-roll và `rvm-matte` và khóa cứng zoom `1.000×` suốt cửa sổ CTA.
- `[VISUAL @ 00:37]` Khi máy mới thiếu `rvm-matte` hoặc lỗi GPU matting, bắt buộc tự động chuyển mượt sang `nh_cta_upper_fallback` phía trên `crown_y - 16px` mà không gãy pipeline.
- `[PACING @ 00:02]` 4 cú A-roll Elastic Scale-Kick giữ độ dài `340ms`, biên độ `+3.0%` tắt dần mềm để hòa nhịp giọng nói điềm tĩnh.
