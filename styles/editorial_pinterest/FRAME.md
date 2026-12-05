# Style Pack: `editorial_pinterest` (9:16 Mixed Polarity Magazine & Split-Screen)

> Đã hiệu chuẩn đo lường 100% khung hình trên 3 clip mẫu (`Download (2), (3), (5).mp4`) — xem `editor_dna.yaml`, `timeline_ms.json`, và `refs/motion_strip_*.jpg` + `refs/ref_01..09.jpg`.

## 1. Bảng màu (Exact HEX — Đan xen Polarity Paper sáng & nền tối)
| Token | HEX | Ứng dụng |
|---|---|---|
| `bg_polarity_paper` | `#FAFAFA` | Nền trắng tinh tạp chí (xen kẽ 15–20% thời lượng để reset thị giác) |
| `bg_lavender_mist` | `#E9D5FF -> #F5F3FF` | Nền pastel tím nhạt chuyển sắc (`Download (2), (5)`) |
| `bg_studio_dark` | `#121318` | Nền tối chuẩn Agency/Editorial |
| `ink_on_paper` | `#141418` | Chữ đen đậm trên nền trắng/pastel (contrast `> 15:1`) |
| `ink_on_dark` | `#F8FAFC` | Chữ trắng tinh trên nền tối (`inactive opacity: 0.80` + shadow đen) |
| `accent_lavender_glow` | `#C4B5FD` | Chữ Serif nghiêng lớn phát sáng tím pastel (`bạn cần biết`) |
| `accent_soft_yellow` | `#FDE68A` | Micro-subtitle tiếng Anh/giải thích phụ trên nền đen |
| `accent_editorial_blue` | `#6366F1` | Viền/đổ bóng chữ tiêu đề trên Polarity Paper (`1 lỗi phổ biến`) |

## 2. Cặp Font & Safe Zone (9:16 `1080×1920`)
- **Hero / Emotional Word (Serif Italic):** `Playfair Display` (`Bold Italic` — dùng cho cụm nhấn: *`bạn cần biết`*, *`làm được`*, *`video`*)
- **Structure / UI / Body (Sans):** `Be Vietnam Pro` (`SemiBold` / `ExtraBold` / `Black`)
- **Safe Zone:** `x: 120..840, y: 252..1216`; trên bố cục Split-Screen (`Download (3)`), khung trên `y: 160..640` (người nói đóng khung tròn/bo góc căn `face_y`), khung dưới `y: 660..1360` (giao diện AI/sản phẩm), phụ đề gọn ở đáy khung hoặc giữa ranh giới.

## 3. 8 Mẫu Layout Cố định
1. `L1_POLARITY_PAPER_HOOK`: Nền sáng `#FAFAFA` / lavender + tiêu đề 2 tầng (Serif lớn + Sans nhỏ) + thẻ video người nói bo góc `28px` ở nửa dưới.
2. `L2_STACKED_SPLIT_CREATOR`: Pattern đặc trưng `Download (3)` — người nói đóng khung tròn/vuông bo góc ở nửa trên, màn hình sản phẩm/AI chiếm nửa dưới + thẻ chữ tóm tắt ở giữa.
3. `L3_MULTI_SIZE_OVERLAY`: Cụm chữ 3 tầng lệch kích cỡ ngay trước ngực/trên đầu (`tất tần tật` nhỏ + *`bạn cần biết`* Serif lớn glow tím + `những thứ` nhỏ).
4. `L4_RAPID_FONT_SWAP`: Nền trắng `#FAFAFA`, 1 từ khóa trung tâm (`fonts`) đổi qua 6–7 kiểu chữ mỗi `100ms` để tạo năng lượng Hook/Reset.
5. `L5_CHAR_WIPE_BRAND`: Biểu tượng trượt ngang + chữ lộ từng ký tự trên nền tối mờ (`invideo editor`).
6. `L6_LIST_123`: Thẻ danh sách đánh số tuần tự `01 / 02 / 03` (bộ đếm riêng, không lấy `beat_id`).
7. `L7_CLEAN_SUBTITLE`: Phụ đề gọn `4–5` từ/dòng trong Safe Zone, inactive `opacity: 0.80` + shadow tối.
8. `L8_ASSET_SLOT`: Khung split/bento sạch chờ ảnh/footage thật khi thoại có cụm chỉ trỏ (`"phía trên"`, `"3 ảnh"`, `"trước và sau"`).

## 4. Đặc tả Timing Chuyển động & Easing (Đo từ `motion_strip_*.jpg` & `editor_dna.yaml`)
- **Biên độ đo thực tế:** `shot_len_ms` `1650 / 2633 / 3717 ms` (p25/med/p75) · `motion_burst_ms` `125 / 133 / 200 ms` · `micro_pause_ms` `180 / 220 / 280 ms` · `av_sync_offset_ms` `-27 / +27 / +110 ms` (cắt cực sát hit-point `±27ms`).
- **Multi-Size Serif Snap-In (`120–150ms`, stagger nhỏ `100ms`/từ):**
  ```css
  @keyframes editorialSnap {
    0%   { opacity: 0; transform: scale(0.92) translateY(8px); filter: blur(3px); }
    100% { opacity: 1; transform: scale(1.0) translateY(0); filter: blur(0); }
  }
  /* animation: editorialSnap 140ms cubic-bezier(0.22, 1, 0.36, 1) forwards; */
  ```
- **Icon Glide + Character Wipe (`300ms` trượt + `500ms` lộ chữ, ~35ms/ký tự):**
  ```css
  /* Icon trượt ngang: 300ms cubic-bezier(0.65, 0, 0.35, 1) */
  /* Text mask wipe: clip-path inset(0 100% 0 0) -> inset(0 0 0 0) trong 480ms linear/ease-out */
  ```
- **Polarity Paper Rapid Font-Swap (`100ms/step`, `steps(1)`):** Hard-cut từ cảnh tối sang `#FAFAFA` trùng hit-point (`±25ms`), đổi font mỗi `100ms` qua `6–7` bước (`600–700ms` tổng), rồi hard-cut về A-roll.

## Editor Learned Rules
- `[TYPO @ 00:02]` Cấm Double Text (lặp nguyên câu phụ đề làm tiêu đề); headline chỉ 1–4 từ khóa, khác hẳn subtitle.
- `[TYPO @ 00:12]` Bỏ hộp nền đen mờ quanh tiêu đề; tăng Hero Serif nghiêng 82–108px có glow/tương phản rõ.
- `[TYPO @ 00:12]` Trên nền Polarity Paper sáng bắt buộc phụ đề mực tối #141418 + từ active #4F46E5, tắt hoàn toàn chữ trắng/bóng xám.
- `[TYPO @ 00:01]` Mọi headline_text bắt buộc chạy WAAPI entrance thật (260-420ms, stagger từng từ +110-150ms, overshoot + blur/clip-path), có continuous drift (scale 1.0->1.04) suốt beat và exit 140ms; giữ khoảng thở >= 36-48px trên mép card và tăng cỡ chữ chính +15-20%.
- `[TYPO @ 00:39]` Beat CTA cuối thay screen-strip lặp bằng mockup ô bình luận Social Editorial có typing từng ký tự + nút gửi bật sáng, không lỗi dấu ngoặc lệch, hiển thị trọn câu phụ đề cuối trước khi kết video và BGM resolve fade-out 300ms cuối.
