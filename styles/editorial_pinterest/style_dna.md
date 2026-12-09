# Style DNA: `editorial_pinterest` (`v13.0.0` Golden Baseline)

> **Origin:** Hiệu chuẩn từ 3 clip Pinterest gốc (`Download (2), (3), (5).mp4`) + `@xuanart.visual` + 4 clip Pinterest expand (`#9 → #12`). Chi tiết khung ảnh xem tại [`FRAME.md`](./FRAME.md) và [`styles/_shared/typography_layout_bible.md`](../_shared/typography_layout_bible.md).

## 1. Bảng màu & Typography (NFC Offline `styles/_fonts/`)
- **Nền sáng Polarity:** `#FAFAFA` / `Paper 1.mp4` (`#E9D5FF → #F5F3FF`), chữ mực tối `#141418` + từ active `#4338CA` (cấm chữ trắng trên giấy sáng).
- **Nền tối A-roll / Studio:** chữ trắng ngà `#F8FAFC`, accent tím lavender `#C4B5FD`, vàng kem `#FDE68A`, đỏ rượu nhấn `#B91C1C → #DC2626`.
- **Bộ Font 3 tầng:** `Be Vietnam Pro` (Sans cấu trúc/phụ đề) · `Playfair Display Italic` (Hero cảm xúc) · `Dancing Script` (Chữ ký viết tay & CTA).
- **Phụ đề 2 tầng động:** Khóa cứng ở `y = 72%–76%` (`top: 1392px`, dưới cằm `>= 28px`), spring pop theo nhịp đọc + 1 từ nhấn Serif Italic; có Bottom Gradient Scrim `32%` trên cảnh B-roll sáng.

## 2. Nhịp dựng, 12 Kiểu Animation & Chuyển cảnh
- **12 kiểu WAAPI xoay vòng (cấm lặp 2 beat liền kề):** `#1 blur_in_glow` → `#12 smoky_halo_ink_sweep` (chạy deterministic qua `window.__setTimeMs`, entrance `320–360ms`, stagger `+125–150ms`, breathing drift `1.00 → 1.038`, exit `140ms`).
- **Phân bổ Hybrid `v13.0.0`:** ~65–70% FilmCraft `.fcproj` timeline + ~30–35% HyperFrames `v0.10.15` ProRes 4444 (`polarity_rapid_font_swap`, `vector_bbox_masked_rise`, `brush_highlight_3font`, `smoky_halo_ink_sweep`, `handwritten_script_glow`), tự fallback Playwright `v12.5`.
- **Camera & Transition:** Continuous push-in (`1.00 → 1.08`) / punch-out (`1.10 → 1.045`), dual impact micro-shake `150ms` trên Polarity, warm amber edge-only light-leak (`opacity <= 0.30`).
- **Visual Assets:** `product_video_card`, `polaroid_fan_3`, `before_after_cards`, `cta_comment_mockup`, `screen_strip`, `cutaway` — cấm tuyệt đối tái sử dụng trùng 1 file clip/ảnh trong cùng video.

## 3. Audio DNA
- Event-Driven 3-Tier SFX (`12–15 SFX/10s`, chống lặp 6s, `-9..-23 dB`) + BGM ducking/swell + resolve mượt `300ms` cuối → Master `-14.0 LUFS / <= -1.2 dBTP`.
