# Style DNA: `cinema_podcast_coral` (`v13.2.0` — A24 / DaVinci Dark Podcast Storytelling)

> **Origin:** Bóc tách định lượng từ video mẫu Podcast DaVinci Resolve (`pin.it/3CqqDPyDJ`, đo riêng trên phân đoạn đã dựng `00.00–21.40s`) và chuẩn hóa tiếng Việt NFC LTR (`Playfair Display Italic` + `Be Vietnam Pro`).
> **Nguyên tắc bất biến:** **Transcript-First Component Routing** — mọi thẻ chữ đỏ san hô, tấm tuyên ngôn, chùm B-roll `0.8s` và nhịp Rack-Focus đều được điều phối động theo ngữ nghĩa lời thoại.

## 1. Bảng màu & Typography (`styles/_fonts/` Offline NFC)
| Vai trò | Mã HEX | Ứng dụng thực tế |
| :--- | :--- | :--- |
| **Coral-Terracotta Hero Serif** | `#E0634D` (`#CB6E5E`–`#D47661`) | Từ khóa lớn **`Playfair Display` Bold Italic** (`114–162 px`), glow mềm ấm |
| **Coral Accent Statement Plate** | `#F85A41 → #DA4939 → #B83324` | Tấm Polarity Reset toàn màn hình (`1.1–1.25s`) kèm câu tuyên ngôn trắng kéo nét |
| **Muted Terracotta Counterpoint** | `rgba(212, 118, 97, 0.72)` | Tầng Serif đối trọng phía dưới (`lower-third`) tạo chiều sâu thị giác 2 tầng |
| **Pure Crisp Micro-Caption** | `#FAFAFA` (shadow `0 4px 18px rgba(0,0,0,0.78)`) | Phụ đề tối giản **`1–3` từ/nhịp** (`Be Vietnam Pro` SemiBold `38–44px`), KHÔNG hộp nền |
| **Tension Breath Warm Charcoal** | `#0E0B0B` + film grain nhẹ | Thay thế màn hình đen chết của bản gốc (`0.60–0.80s`, luôn có texture/từ khóa giữ nhịp) |
| **Warm Moody Studio Grade** | `eq=contrast=1.12:brightness=-0.02:saturation=0.94,colorbalance=rs=0.04:gs=0.005:bs=-0.035` | Tông da ấm điện ảnh, bóng tối sạch, đồng bộ 100% giữa A-roll và foreground `rvm-matte` |

## 2. Nhịp dựng, Cỡ cảnh & Chuyển cảnh đặc trưng
- **Luân phiên cỡ cảnh:** Medium (`1.00×`) ↔ Tight Emotional Close-Up (`1.24×`) phá vỡ sự tĩnh của talking-head 1 góc máy; **khóa cứng `1.000×`** trong các cửa sổ `rvm-matte` depth.
- **Optical Rack-Focus Pull (`cp_rack_focus_transition`):** Kéo nét quang học (`blur 12px → 0px`, `300ms expoOut`) khi trở lại A-roll từ Tension Breath Card, Coral Plate hoặc B-Roll Montage.
- **Rapid Rhythmic B-Roll Montage (`cp_rapid_broll_montage`):** Chuỗi `3–4` clip tối ấm cắt nhanh **`0.80s / clip`** minh họa trực tiếp các động từ/hành động trong lời thoại, kèm micro-caption `1–2` từ giữa màn hình.
- **Behind-Head Depth Serif (`cp_depth_serif_stack`):** Render bằng **native inline `<svg>` `<linearGradient>` + `<feGaussianBlur>`** (chống rác pixel Chromium) phía sau lớp `rvm-matte`; tự động fallback mượt sang `cp_upper_clear_dual_font` phía trên `crown_y - 16px` nếu máy thiếu `rvm-matte`.

## 3. Audio DNA
- Giọng ấm dày nén chặt, BGM ambient piano/dark-pulse ducking `-20..-24 dB`, 3 tầng SFX (`~15 transients/10s`: sub-drop trên Tension Breath & Coral Plate, soft shutter/whoosh theo chuỗi B-roll `0.8s`, air-swell nhẹ khi Rack-Focus lấy nét).
- Master khóa chuẩn **`-14.0 ± 1.0 LUFS`**, True Peak **`<= -1.2 dBTP`**, `48 kHz stereo`.
