# Style DNA: `neon_hud_tutorial` (`v13.1.0` — Calibrated V5.1 Spec)

> **Origin:** Bóc tách từ video mẫu SaaS/AI Talking-Head Tutorial (`pin.it/3YoDxn9DJ`) và hiệu chỉnh thực chiến qua 5 vòng đạo diễn (`V1 → V5.1`) trên tiếng Việt LTR (`Be Vietnam Pro` NFC).
> **Nguyên tắc bất biến:** **Transcript-First Component Routing** — mọi block đồ họa, thẻ minh họa, số bước và từ khóa CTA đều bám chính xác word-level timestamps của lời thoại thực tế; TUYỆT ĐỐI CẤM ép khuôn template câm lệch lời nói.

---

## 1. Bảng màu & Typography (`Be Vietnam Pro` NFC — Offline `styles/_fonts/`)
| Vai trò | Mã Hex | Ứng dụng thực tế |
| :--- | :--- | :--- |
| **Acid-Lime Accent** | `#D8FA04` (`#DCFB02`) | Pill tiêu đề, viền HUD nhấn, badge số `1/2/3`, thanh gạt Before/After, số `NO.1/2/3` |
| **Dark Olive Glass** | `#14130D` (`rgba(20,19,13,0.90)`) | Hộp kính `PROMPT`, thẻ Split Inspector, thanh System Boot, thẻ PDF |
| **Bumper Canvas** | `#070802` + radial `#141904 → #D8FA04 (28%)` | Nền đặc 100% (không rò alpha) cho chuyển chương `NO.1 / NO.2 / NO.3` |
| **Primary Ink on Dark** | `#F5F4EE` | Dòng Active Line Focus (`opacity: 1.0`), tiêu đề phụ |
| **Dimmed Inactive Line** | `rgba(245,244,238,0.35)` | Các dòng chưa đọc trong `nh_prompt_terminal` |
| **Primary Ink on Lime** | `#11120A` | Chữ trên nền `#D8FA04` (độ tương phản `> 15:1`) |
| **Pain Warning Accent** | `#EF4444` | Gạch đỏ nỗi đau, kính soi lỗi, chromatic aberration đỏ |
| **Unified A-roll Grade** | `eq=contrast=1.10:brightness=0.06:saturation=1.08,colorbalance=rs=0.02:gs=0.01:bs=-0.015` | Áp đồng bộ 100% lên A-roll và foreground `rvm-matte` (0 nhảy sáng khi vào CTA) |

- **Typography & Bố cục:**
  - Chiều đọc **LTR (Trái → Phải)** chuẩn tiếng Việt NFC (`unicodedata.normalize("NFC")`).
  - **Không dùng phụ đề đáy liên tục** (`subtitle_mode: "none_or_short_cue"`).
  - **Headroom Guard bắt buộc:** Toàn bộ Upper HUD bị khóa trần dưới tại `min(770px, crown_y - 16px)` dựa trên `face_box` đo từ `media_probe.py` — tuyệt đối không đè mặt/tóc.
  - **Visual Density Rule ("Show, Don't Just Label"):** Không để chuỗi `> 4s` chỉ có chữ/icon nét mảnh; ưu tiên khung video/ảnh thành phẩm, Split Visual Inspector, Thumbnail Cards, Before/After Slider và Cinema Viewfinder.

---

## 2. Bộ Component Tham Số Hóa (`Transcript-First Routing`)
| Component ID | Engine | Trigger ngữ nghĩa (từ `beats.json`) | Hành vi động |
| :--- | :--- | :--- | :--- |
| **`nh_hero_product_card`** | Playwright | Beat mở đầu giới thiệu sản phẩm/thành phẩm | Khung media rộng `88%` (`920×506px`) + viền `#D8FA04` + slide-out `280ms expoInOut` |
| **`nh_before_3photos`** | HyperFrames | Beat nêu ảnh gốc / input / danh sách 3 ảnh | Slide-in `300ms expoOut` bám đuôi `nh_hero_product_card` (0 tường trống), 3 thẻ ảnh bật sớm tại `240/520/800ms` |
| **`nh_speaker_id_hud`** | Playwright | Beat tự giới thiệu tác giả / thương hiệu | CẤM che mặt bằng bumper; thẻ định danh gọn phía trên `crown_y - 16px` |
| **`nh_ai_context_chips`** | Playwright | Beat bối cảnh / chuyển tiếp sang vấn đề | Pill tiêu đề + 3 sub-chip quét trạng thái nối tiếp |
| **`nh_pain_split_inspector`** | HyperFrames | Beat nỗi đau / lỗi sai (`TENSION`) | Split Inspector: trái là khung soi ảnh lỗi + vòng ngắm đỏ, phải là 3 dòng gạch đỏ khớp nhịp thoại; thoát thu gọn lên trên `220ms` trước beat kế tiếp |
| **`nh_sysboot_roadmap`** | HyperFrames | Beat giới thiệu hệ thống / quy trình `N` bước | Quét scanline `#D8FA04` bung **System Boot Reveal** → morph sang `3 Visual Thumbnail Cards` lấy tiêu đề động từ các beat bước thực tế |
| **`nh_chapter_bumper`** | HyperFrames | J-cut `-0.14s` ngay trước mỗi beat `Bước 1/2/3` | Tổng **`1.00–1.02s`**: `230ms` vào (`expoOut`) + `535–555ms` giữ nhịp (`1.00×→1.045×`) + `235ms` **smooth directional wipe-up** (chữ tắt sạch trong `105ms` đầu → 0% bóng ma trên mặt) |
| **`nh_prompt_terminal`** | Playwright | Beat hướng dẫn chi tiết Bước 1 / quy trình | Tối đa `3–4` dòng lớn rõ với **Active Line Focus** (`100%` dòng đang đọc / `35%` dòng khác) + thẻ preview trượt mượt |
| **`nh_before_after_slider`** | HyperFrames | Beat so sánh / cải thiện ánh sáng & chất lượng | Khung ảnh lớn có thanh gạt `#D8FA04` kéo mượt qua lại giữa 2 nhãn động lấy từ lời thoại |
| **`nh_cinema_viewfinder`** | Playwright | Beat camera / ống kính / bước hoàn thiện cuối | Khung preview `42%` có lớp **Cinema Viewfinder HUD** (`REC ●`, khung ngắm 4 góc, thông số ống kính) |
| **`nh_cta_depth_100`** | HyperFrames (+ `rvm-matte` fallback) | Beat kết thúc / kêu gọi hành động (`CTA`) | Tự động trích từ khóa CTA từ lời thoại (ví dụ `PROMPT`, `QUÀ TẶNG`, `3 BƯỚC`), render bằng **native inline `<svg>` `<linearGradient>` + `<feGaussianBlur>`** (cấm `-webkit-background-clip: text` tránh rác pixel Chromium) phía sau đầu qua `rvm-matte`. **Graceful Fallback:** tự chuyển sang Upper-HUD CTA chuẩn nếu máy thiếu `rvm-matte`/GPU |

---

## 3. Bộ 5 Chuyển Cảnh (`nh_transitions`) & Camera Rhythm (V5.1 Locked)
1. **HUD ↔ HUD Shared-Axis Slide (`260–300ms`, `expoOut` `1 - 2^(-10t)`):** Tail-to-nose không tường trống, không bóng mờ chồng chữ.
2. **`T1` Refined RGB Chromatic Aberration (`220ms`):** Viền lệch đỏ/cyan mảnh `5–8px` + 3 đường hairline micro-jitter (cấm thanh chữ nhật dày) mở vào Pain Point.
3. **`T2` Diagonal Neon Light-Sweep (`230ms`):** Tia sáng chéo `#D8FA04` mở Bumper `NO.1`.
4. **`T3` Vertical Shutter Split (`230ms`):** Rèm mở từ tâm ra 2 chiều trên-dưới mở Bumper `NO.2`.
5. **`T4` Hyper-Zoom Punch-Through (`230ms`):** Phóng `1.36× → 1.00×` kèm speed-lines mở Bumper `NO.3`.
6. **`T5` Asymmetric Exposure Flash (`70ms + 225ms`):** Lóe sáng cục bộ trắng–vàng chanh quanh đường chân trời CTA (`70ms` attack + `225ms` mũ `2.4` decay, không phủ sương đục toàn màn hình).
7. **A-roll Elastic Scale-Kick:** `4` cú kick biên độ **`+3.0%`**, thời lượng **`340ms`** tắt dần mềm (`exp(-1.5·t/0.34)`), và **khóa cứng `1.000×`** suốt cửa sổ CTA depth matte để khớp từng pixel với `rvm-matte`.

---

## 4. Audio DNA
- Nhạc nền tech/electronic pulse liên tục (ducking `-18..-22 dB` dưới giọng đọc, resolve mượt `300ms` cuối).
- 3 tầng SFX khớp trọng âm câu thoại và mốc chuyển cảnh (`-10..-22 dB`, cấm đánh boom đè câu tự giới thiệu).
- Master khóa cứng: **`-14.0 ± 1.0 LUFS`**, True Peak **`<= -1.2 dBTP`**, `48 kHz stereo`.
