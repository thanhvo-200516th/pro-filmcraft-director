# Style Pack: `dark_agency_bento` (Clean Agency / Minimal Glassmorphism)

> Thả 3–5 ảnh mẫu Pinterest vào `styles/dark_agency_bento/refs/` để hiệu chuẩn màu/bố cục.

## 1. Bảng màu (Tương phản cao, chống chìm phụ đề trên nền/áo đen)
| Token | Hex | Mục đích |
|---|---|---|
| `bg_obsidian` | `#0E1015` | Nền tối sâu Agency |
| `glass_surface` | `rgba(22,25,34,0.82)` | Bề mặt thẻ glassmorphism (viền 1px `rgba(255,255,255,0.16)`) |
| `ink_primary` | `#F8FAFC` | Chữ active (trắng sáng) |
| `ink_inactive` | `#CBD5E1` (`opacity: 0.82`) | Chữ chưa đọc — sáng rõ, kèm `text-shadow` đen chống chìm áo đen |
| `accent_signal` | `#FFD60A` | Màu nhấn Hook / số liệu quan trọng |
| `accent_mint` | `#00E5A0` | Màu nhấn Keyword / trạng thái thành công |
| `accent_light_ink` | `#059669` | Màu nhấn khi đặt trên thẻ sáng `#FAFAFA` |

## 2. Cặp Font (Sans + Serif, đủ dấu tiếng Việt NFC)
- **Display / UI / Subtitle (Sans):** `Be Vietnam Pro` (SemiBold / ExtraBold)
- **Accent / Editorial Pull-Quote (Serif):** `Playfair Display` (Bold Italic)
- **Cỡ chữ tối thiểu:** `>= 64px` (trên canvas `1080×1920`), khóa chặt trong L-Safe-Zone (`x: 120..840, y: 252..1216`).

## 3. 8 Mẫu Layout Cố định (Thay thế hoàn toàn icon 3D cũ)
1. `L1_HOOK_AGENCY`: Tiêu đề Sans đậm vùng trên/giữa + thanh nhấn mảnh 3px màu `accent_signal`.
2. `L2_STACKED_SPLIT`: Khung trên 50% B-roll/sản phẩm, khung dưới 50% A-roll căn theo `face_y` chống cắt trán.
3. `L3_BENTO_GRID`: Thẻ glassmorphism bo góc `20px` hiển thị 2–3 ý chính dạng vector nét mảnh.
4. `L4_LIST_123`: Thẻ liệt kê `1 / 2 / 3` đánh số tuần tự theo danh sách (không nhảy theo `beat_id`).
5. `L5_BEFORE_AFTER`: Khung chia đôi trái–phải có nhãn `TRƯỚC` / `SAU` sạch.
6. `L6_KEY_METRIC`: Hộp số liệu lớn + nhãn đơn vị gọn cho beat `PROOF`.
7. `L7_CLEAN_SUBTITLE`: Phụ đề 4–5 từ/dòng trong pill tối mờ `rgba(14,16,21,0.72)`, inactive `opacity: 0.82`.
8. `L8_ASSET_SLOT`: Khung chờ footage/ảnh thật cho câu chỉ trỏ (`"phía trên"`, `"phía dưới"`, `"3 ảnh"`, `"sản phẩm"`).
