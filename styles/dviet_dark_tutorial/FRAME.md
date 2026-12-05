# Style Pack: `dviet_dark_tutorial` (9:16 Dark Filmic Screen-Strip Tutorial)

> Đã hiệu chuẩn đo lường 100% khung hình trên 5 clip mẫu (`Download (4), (6), (7), (8), (9).mp4`) — xem `editor_dna.yaml`, `timeline_ms.json`, và `refs/motion_strip_*.jpg` + `refs/ref_01..09.jpg`.

## 1. Bảng màu (Exact HEX — Tương phản cao chống chìm phụ đề)
| Token | HEX | Ứng dụng |
|---|---|---|
| `bg_filmic_dark` | `#0F1115` | Nền tối mờ sau `screen_strip` NLE |
| `surface_strip_frame` | `#1A1D24` | Viền/khung cửa sổ thao tác Premiere/CapCut (border `1px solid rgba(255,255,255,0.14)`) |
| `ink_primary` | `#F8FAFC` | Chữ tiêu đề chính & phụ đề active (`text-shadow: 0 2px 12px rgba(0,0,0,0.88)`) |
| `ink_inactive` | `#CBD5E1` (`opacity: 0.80`) | Từ chưa đọc trong phụ đề 1 dòng — sáng rõ, không chìm vào áo đen |
| `accent_script_gold` | `#FACC15` | Chữ viết tay phát sáng (`Lưu lại`, nhấn điểm chính) |
| `accent_burn_amber` | `#F59E0B` | Light-leak / film burn chuyển cảnh (`#D97706 -> #F59E0B`) |
| `accent_cutting_mat` | `#14532D` | Nền xanh đậm tactile (bảng cắt / thẻ giấy `#F5F2EB` chữ `#18181B`) |
| `accent_signal_red` | `#EF4444` | Đường kẻ chia khung / highlight cảnh báo |

## 2. Cặp Font & Safe Zone (9:16 `1080×1920`)
- **Display / Step Header (Sans Bold):** `Be Vietnam Pro` (`ExtraBold` / `Black`, chữ thường gọn: `bước một:`, `production`)
- **Emphasis / Contrast (Serif Italic):** `Playfair Display` (`Bold Italic` + soft outer glow `0 0 18px rgba(255,255,255,0.35)`)
- **Handwritten CTA:** `Great Vibes` / `Dancing Script` (`#FACC15` glow)
- **Safe Zone:** `x: 120..840` (tránh cột nút TikTok bên phải), vùng tiêu đề trên `y: 260..540`, khung `screen_strip` giữa `y: 560..1120`, phụ đề 1 dòng gọn ngay dưới strip `y: 1140..1216` (`>= 64px` cho tiêu đề, `42–52px` đậm cho micro-caption dưới strip).

## 3. 8 Mẫu Layout Cố định
1. `L1_TACTILE_PAPER_HOOK`: Hai mảnh giấy/thẻ bo rách đặt nghiêng (`-6deg -> -2deg`) trượt vào giữa khung ở 0–1.5s đầu.
2. `L2_SCREEN_STRIP_CENTER`: Màn hình NLE/ứng dụng đóng khung ngang giữa (`88%` bề rộng, bo góc `16px`) trên nền tối mờ + tiêu đề trên đầu.
3. `L3_STEP_HEADER`: Tiêu đề bước (`bước một:`, `bước hai:`, `bước ba:`) căn giữa trên đầu `screen_strip`, đánh số tuần tự riêng.
4. `L4_WORD_STAGGER_GLOW`: Cụm 2–4 từ xuất hiện tuần tự, xen kẽ 1 từ Serif nghiêng phát sáng (`trông` + *`thế`* + `thôi`).
5. `L5_SILHOUETTE_WALL_TITLE`: Flash silhouette 1 frame (`~100ms`) + chữ lớn gắn tường theo phối cảnh (`CLONE`) kèm sub-script viết tay.
6. `L6_STACKED_SPLIT`: Khung trên hiển thị sản phẩm/kết quả, khung dưới người nói căn theo `face_y` (khi `allow_behind_matte == false`).
7. `L7_SCRIPT_CTA_GLOW`: Chữ viết tay vàng phát sáng (`Lưu lại`) đặt lệch tâm + blur nhẹ hậu cảnh.
8. `L8_ASSET_SLOT`: Khung trống có viền nét mảnh chờ footage/ảnh thật cho câu chỉ trỏ (`"phía trên"`, `"3 ảnh"`, `"sản phẩm"`).

## 4. Đặc tả Timing Chuyển động & Easing (Đo từ `motion_strip_*.jpg` & `editor_dna.yaml`)
- **Biên độ đo thực tế:** `shot_len_ms` `1317 / 2700 / 4008 ms` (p25/med/p75) · `motion_burst_ms` `100 / 200 / 292 ms` · `micro_pause_ms` `140 / 200 / 260 ms` · `av_sync_offset_ms` `-77 / +17 / +115 ms`.
- **Card / Paper Slide-In (`200–300ms`, stagger `+100ms`):**
  ```css
  /* 0% -> 100% trong 220ms; dừng êm, giữ tĩnh >= 650ms để mắt đọc */
  @keyframes paperSlideIn {
    0%   { transform: translateY(-90px) rotate(-6deg); opacity: 0; filter: blur(6px); }
    100% { transform: translateY(0) rotate(-2deg); opacity: 1; filter: blur(0); }
  }
  /* animation: paperSlideIn 220ms cubic-bezier(0.16, 1, 0.3, 1) forwards; */
  ```
- **Word-by-Word Reveal (`100ms` blur-in, stagger `150–200ms`/từ):**
  ```css
  @keyframes wordPop {
    0%   { opacity: 0; transform: translateY(10px) scale(0.95); filter: blur(4px); }
    100% { opacity: 1; transform: translateY(0) scale(1); filter: blur(0); }
  }
  /* animation: wordPop 120ms cubic-bezier(0.22, 1, 0.36, 1) forwards; */
  ```
- **Warm Film Burn / Silhouette Flash (`100–300ms`):** Light-leak peak tại `+150ms` (`duration: 300ms`, `ease-in-out`); Silhouette flash đúng `100ms` (`3 frames @ 30fps`) rồi cắt cứng sang chữ gắn tường fade-in `200ms`.
