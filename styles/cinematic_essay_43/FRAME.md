# Style Pack: `cinematic_essay_43` (4:3 Horizontal Moody Storytelling & Essay)

> Gói riêng cho khổ ngang `4:3` (`768×576` / `1440×1080`, `24fps` hoặc `30fps`), hiệu chuẩn từ `Download (1).mp4` & `Download.mp4` — KHÔNG trộn vào 2 gói dọc 9:16. Xem `editor_dna.yaml`, `timeline_ms.json`, `refs/`.

## 1. Bảng màu (Exact HEX — Moody Cinema 4:3)
| Token | HEX | Ứng dụng |
|---|---|---|
| `bg_cinema_teal` | `#121B1E` | Shadow trầm hơi ám xanh rêu/teal điện ảnh |
| `accent_amber_key` | `#F59E0B` | Ánh đèn ấm thực tế & từ khóa nhấn vàng (`editor`, `sản phẩm`) |
| `accent_keycap_green` | `#22C55E` | Điểm nhấn lưới phím/thẻ xanh lá (`Download (1)`) |
| `ink_editorial_white` | `#F4F4F5` | Chữ chính tạp chí đặt ở khoảng âm (negative space) |
| `ink_muted` | `#A1A1AA` | Dòng phụ/chú thích nhỏ |

## 2. Cặp Font & Safe Zone (4:3 Horizontal)
- **Display (Sans Condensed / Heavy):** `Be Vietnam Pro` (`ExtraBold` / `Black`)
- **Accent (Serif Italic):** `Playfair Display` (`Bold Italic`)
- **Safe Zone 4:3:** Action Safe cách biên `5%`, Title Safe cách biên `10%`; ưu tiên đặt chữ ở 1/3 khoảng âm bên cạnh chủ thể (Rule of Thirds), tránh đè mặt.

## 3. 8 Mẫu Layout Cố định (4:3)
1. `L1_NEGATIVE_SPACE_TITLE`: Chủ thể ở 1/3 trái hoặc phải, tiêu đề 2 tầng đặt gọn trong khoảng âm đối diện.
2. `L2_KEYCAP_WORD_GRID`: Lưới thẻ vuông tối + 2–3 thẻ sáng màu nhấn (`#22C55E`) cho đoạn liệt kê khái niệm.
3. `L3_SILHOUETTE_BACKLIGHT`: Chủ thể ngược sáng + tiêu đề vàng/trắng lớn xếp sau/cạnh đường viền vai.
4. `L4_MINIMAL_SUB_BOTTOM`: Phụ đề 1 dòng gọn ở biên dưới `8%`, không hộp nền nặng.
5. `L5_CHAPTER_CARD_43`: Thẻ chuyển chương nền tối `#121B1E` + số thứ tự & tiêu đề Serif.
6. `L6_BROLL_AMBIENT_HOLD`: Cảnh B-roll điện ảnh giữ `2.5–4.0s` với âm thanh môi trường + L-cut thoại.
7. `L7_DESK_WORKFLOW_SHOT`: Góc máy rộng bàn làm việc + 1 dòng chú thích mảnh.
8. `L8_ASSET_SLOT_43`: Khung chia đôi 50/50 ngang cho cảnh so sánh / minh họa sản phẩm.

## 4. Đặc tả Timing Chuyển động & Easing (Đo từ `editor_dna.yaml`)
- **Biên độ đo thực tế:** `shot_len_ms` `1050 / 2458 / 3938 ms` (p25/med/p75) · `motion_burst_ms` `133 / 167 / 271 ms` · `micro_pause_ms` `170 / 220 / 280 ms` · `av_sync_offset_ms` `-58 / +63 / +136 ms` (thiên về **L-cut `+63ms`** để giữ dư âm cảm xúc).
- **Chuyển động chữ:** Fade + subtle rise `160–220ms`, `cubic-bezier(0.22, 1, 0.36, 1)`; ưu tiên hard cut sạch & L-cut `3–4 frames` (`125–165ms @ 24fps`).
