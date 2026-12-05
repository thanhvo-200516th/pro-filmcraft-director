# Typography & Layout Bible (`1080×1920` · 9:16)

> Chưng cất trực tiếp từ 16 khung hình [`training/ref_layout_atlas.jpg`](../../training/ref_layout_atlas.jpg) và 4 dải chuyển động 10fps [`training/ref_text_anim_01..04.jpg`](../../training/ref_text_anim_01.jpg).

---

## 1. Bản đồ Tọa độ Vùng (`y%` trên `1920px`, `x: 11%–78%` = `120–840px`)

| Vùng | Tọa độ `y%` (`px`) | Quy tắc sử dụng |
|---|---|---|
| **Vùng Hero trên đầu** | `14%–32%` (`268–614px`) | Tiêu đề 1–4 từ khóa **KHÔNG hộp đen** (No-Box + glow/shadow); tuyệt đối nằm trên đỉnh đầu (`< crown_y`). |
| **Vùng Screen-Strip / Stacked Split trên** | `14%–50%` (`268–960px`) | Đặt giao diện sản phẩm/NLE/ảnh chứng minh (nửa trên khi `STACKED_SPLIT`, hoặc giữa `34%–64%` khi `SCREEN_STRIP`). |
| **Vùng Cấm Mặt (Face Exclusion)** | `face_y - 60px` → `face_y + face_h + 40px` | Cấm đặt phụ đề, badge hay thẻ đè qua mắt/mũi/miệng. |
| **Vùng Phụ đề Tối giản (Caption Rail)** | **`72%–76%`** (`1382–1459px`) | Dưới cằm / ngang ngực, căn giữa, 1–2 dòng (`4–5` từ/dòng), tránh hoàn toàn khu vực mô tả TikTok (`> 78%`). |

### Điều kiện chọn Chế độ Bố cục (4 chế độ chuẩn)
- **No-Box Floating Typo (mặc định A-roll):** Dùng cho mọi câu nhấn/Hook trên A-roll; **cấm hộp đen mờ quanh tiêu đề**, chỉ dùng glow + `text-shadow`.
- **Full-Screen Polarity Cut (`#FAFAFA` / `#F5F3FF` / `#1E0B36`):** Phủ **100% khung hình** (cắt thẳng khỏi A-roll `0.6–1.4s`) khi chuyển chương, nhấn từ khóa cốt lõi (`fonts`, `mình tìm được`) hoặc đổi nhịp.
- **Screen-Strip (`y: 34%–64%`):** Dùng khi demo phần mềm/NLE trên nền tối mờ + tiêu đề trên đầu (`y: 20%–30%`).
- **Stacked Split (`y: 12%–50%` trên + `50%–100%` dưới):** Bắt buộc khi thoại có cụm chỉ trỏ (`"phía trên"`, `"phía dưới"`, `"3 ảnh"`, `"sản phẩm"`) hoặc khi `allow_behind_matte == false`.

---

## 2. Thông số Typography & Luật Chống Rác

| Cấp độ | Cỡ chữ (`px` @ 1920h) | Font & Weight | `line-height` | Hiệu ứng nổi (thay hộp đen) | Giới hạn |
|---|---|---|---|---|---|
| **Hero Serif Italic** | **`82–108px`** | `Playfair Display` Bold Italic (`800`) | `1.08–1.15` (`padding-top: 0.14em`) | `text-shadow: 0 0 28px rgba(196,181,253,0.55), 0 4px 18px rgba(0,0,0,0.88)` | **1–4 từ khóa**, cấm lặp câu phụ đề |
| **Hero Sans Bold** | `74–96px` | `Be Vietnam Pro` ExtraBold/Black (`800–900`) | `1.05–1.12` | `text-shadow: 0 0 20px rgba(255,255,255,0.28), 0 4px 16px rgba(0,0,0,0.90)` | 1–4 từ khóa, tracking `-0.02em` |
| **Script Accent** | `80–98px` | `Dancing Script` Bold (`700`) | `1.12–1.18` | `color: #FDE68A; text-shadow: 0 0 26px rgba(250,204,21,0.55), 0 3px 14px rgba(0,0,0,0.9)` | 1–3 từ chốt / CTA |
| **Sub-line / Kicker** | `34–44px` | `Be Vietnam Pro` SemiBold (`600`) | `1.22` | `text-shadow: 0 2px 12px rgba(0,0,0,0.92)` | Không in nhãn hệ thống (`HOOK/TENSION/...`) |
| **Bottom Caption** | `40–46px` | `Be Vietnam Pro` Bold (`700`) | `1.30` | Active `#F8FAFC`/`#FDE68A`, Inactive `#CBD5E1` (`opacity: 0.82`) + `text-shadow: 0 2px 10px rgba(0,0,0,0.95)` (không hộp nặng hoặc pill rất mảnh `rgba(14,16,21,0.45)`) | `4–5` từ/dòng, tối đa `2` dòng, không chặt đôi cụm từ |

---

## 3. Bảng 12 Kiểu Text Animation Chuẩn (CSS / WAAPI — `#1..#8` Core + `#9..#12` Editorial Expand)

| # | Kiểu Animation | `duration_ms` | `stagger_ms` | Easing | Thuộc tính `transform / filter / clip-path` |
|---|---|---|---|---|---|
| **1** | **Blur-in Glow** (`blur_in_glow`) | `280–340ms` | `140ms`/từ | `cubic-bezier(0.22, 0.88, 0.32, 1)` | `opacity: 0→1`, `filter: blur(12px)→0`, `translateY(34px→0) scale(0.86→1)` |
| **2** | **Multi-size Editorial Stack** (`multi_size_editorial_stack`) | `300–340ms` | `130ms`/tầng | `cubic-bezier(0.22, 0.88, 0.32, 1)` | Tầng 1 số/nhỏ → Tầng 2 Bold Sans → Tầng 3 `Dancing Script` gold glow; `scale(0.84→1.04→1)` + `blur(10px→0)` |
| **3** | **Vertical Kinetic Stack** (`vertical_kinetic_stack`) | `320–360ms` | `125–135ms`/từ | `cubic-bezier(0.22, 0.88, 0.32, 1)` | Dòng trên Serif Italic + dòng dưới Heavy Sans; từng từ `translateY(62px→0) scale(0.84→1)` + `blur(12px→0)` |
| **4** | **Polarity Paper + Rapid Font-Swap** (`polarity_rapid_font_swap`) | `540ms`/vòng · 3 nhịp đấm | theo word-ms | `steps(1)` + `punchSlam` | Full-screen `Paper 1.mp4` + đấm nối tiếp 3 từ khóa (`Giả Trân` → `Bóng Bẩy` → `Nhựa`), phụ đề mực tối `#18181B` + chàm `#4338CA` gạch chân |
| **5** | **Clip-path / Mask Reveal** (`clip_path_mask_reveal`) | `360ms`/từ | `150ms`/từ | `cubic-bezier(0.28, 0.82, 0.36, 1)` | `clip-path: inset(0 100% 0 0) → inset(0 0 0 0)` + `translateX(-28px→0)` + `blur(7px→0)` |
| **6** | **Tactile Paper Card Slide** (`tactile_paper_card_slide`) | `320–340ms` | `130ms`/thẻ | `cubic-bezier(0.16, 1, 0.3, 1)` | `translateY(-90px→0) rotate(-6deg→-2deg)`, `filter: blur(8px→0)`, giữ tĩnh `>= 650ms` |
| **7** | **Handwritten Script Glow** (`handwritten_script_glow`) | `360ms` | `50ms` | `cubic-bezier(0.28, 0.82, 0.36, 1)` | `clip-path: inset(0 100% 0 0) → inset(0 0 0 0)` + `text-shadow` vàng kem `#FDE68A` |
| **8** | **Clean Minimal Bottom Caption** (`clean_minimal_caption`) | `140–150ms` | theo word-ms | `cubic-bezier(0.34, 1.56, 0.64, 1)` | Giữ cố định tại `y: 72%–76%`, spring pop-in trang mới + nhấn 1 từ khóa `Playfair Display` Italic `52px` |
| **9** | **Crimson Brush-Highlight 3-Font Overlap** (`brush_highlight_3font`, từ V1) | `140ms` brush + `220ms` script | `+320ms` script | `cubic-bezier(0.22, 1, 0.36, 1)` | Dòng dẫn mảnh trên → vệt highlight đỏ rượu (`#B91C1C→#DC2626`) quét trái→phải sau từ đậm → từ chốt `Dancing Script` chồng nhẹ mép dưới-phải |
| **10** | **Vector Bounding-Box Masked Rise** (`vector_bbox_masked_rise`, từ V2) | `200ms` rise + `120ms` tag | `+320ms` tag | `cubic-bezier(0.16, 1, 0.3, 1)` | 2 đường gióng đứng `1px` lavender mờ + khung hộp 8 chấm neo trắng; từ Serif Italic trồi từ mép đáy (`translateY(+36px→0)`, `blur(6px→0)`), từ đệm chốt góc phải |
| **11** | **Editorial Odometer + Before/After Dual-Card** (`before_after_odometer`, từ V3) | `750ms` counter + `260ms` cards | `+140ms` After | `ease-out` (cubic) | Bộ đếm số cuốn mượt (`0 → N`) palette kem/lavender + thẻ kép `Before` (nhỏ, B&W lùi trái) & `After` (màu nổi đè trước phải, 2 nhãn pill tinh tế; cấm nền xanh chuối/tiền bay) |
| **12** | **Smoky Feathered Halo + Per-Char Ink-Glow Sweep** (`smoky_halo_ink_sweep`, từ V4) | `~35ms`/ký tự (`280–360ms`) | `35ms`/ký tự | `cubic-bezier(0.22, 1, 0.36, 1)` | Tự động bọc **Smoky Feathered Halo** (radial blur backdrop không viền cứng) sau phụ đề trên mọi beat B-roll cutaway; tiêu đề/từ khóa lộ từng ký tự có mép phát sáng tím/vàng kem |
