# 05. Emotional AI-Editing DNA (`@xuanart.visual` vs. v4 Baseline)

> Nguồn đo thực tế (frame-accurate 8.130 frames @ 60fps + Whisper word-level + phổ âm thanh 20ms): `training/xuanart_ref/ref_xuanart.mp4` (`135.50s`, `1080×1920`), dữ liệu thô tại `training/xuanart_ref/xuanart_dna.yaml`, kiểm chứng trực quan trên `xuanart_atlas.jpg` (16 khung), `xuanart_hook_0_6s.jpg` và 3 chuỗi motion strip 10fps (`strip1_hook_3col.jpg`, `strip2_ui_card.jpg`, `strip3_timeline_pill.jpg`).

---

## 1. Visual Density & Hook (0–5s)
- **`@xuanart.visual`:**
  - Hard cut thưa (`29` lần / `135.5s`, trung bình `4.67s`), nhưng **trạng thái thị giác đổi liên tục `83` lần** — trung bình **`1.63s/lần`**, trung vị **`1.06s/lần`** (P25–P75: `0.51s–2.14s`).
  - Riêng **5 giây đầu có 5 biến đổi hình ảnh rõ rệt** (`0.0s` Talking-head + Reply Sticker → `1.0s` Liquid-Glass Pill `SKILL EDIT` pop-in → `1.5–2.0s` nhịp thở + nhấn cử chỉ → `2.5s` blur-out tan mềm `100ms` → `2.9s` **3-Column Live Video Proof Showcase** rơi thẳng vào giữa khung hình, 3 bản dựng chạy song song kèm tiếng demo thật).
  - Trong 15 giây đầu có tới **`12` biến đổi thị giác**.
- **Bản v4 hiện tại của ta:**
  - 0–5s chỉ có **`2` biến đổi** (`0.0s` chữ `Video Sản Phẩm`, `2.52s` chữ `3 Ảnh Chụp Vội`), cả 5.78 giây mở đầu chỉ là tường phòng tối + chữ, chưa có hình minh họa thật.
- **Chuẩn kỹ thuật cần áp:**
  - Hook `0–5s` bắt buộc đạt **`>= 4–5` visual state changes** (`0.8s–1.4s/nhịp`).
  - Câu nào nhắc tới proof/kết quả (`"video sản phẩm"`, `"3 ảnh chụp vội"`) **phải show minh họa ngay trong vòng `<= 300ms`** kể từ lúc nói, cấm để trống 2.5s đầu.

---

## 2. Camera & Depth Motion ("Nhịp Thở" & Chiều Sâu)
- **`@xuanart.visual`:**
  - A-roll có chiều sâu bokeh tự nhiên + chuyển động nền sống động liên tục (`optical flow 2s = 3.83px`), không bao giờ tạo cảm giác khung hình chết.
  - Ở **14 cảnh Full-Screen Motion Graphic (`45.0%` thời lượng)**, nền đêm `#0B0816` luôn có **2–3 quầng sáng bokeh tím/hồng trôi chậm liên tục** (breathing radial orbs) kết hợp micro-animation tuần tự cách nhau `100–200ms` (`strip2`: orb drift → pill rỗng trồi lên → giãn ngang kèm motion-blur thành `GÓI PRO` → tick checkbox #1 → tick checkbox #2 → nút `ĐÃ MUA` bật dấu ✓).
  - Chuyển ra khỏi text/pill dùng **Gaussian Blur-Out `100ms`** (`filter: blur(8px); opacity: 0.45 → 0`, xem `strip1 +200ms`), tuyệt đối không tắt bụp cứng.
- **Bản v4 hiện tại của ta:**
  - Chỉ có step-zoom tĩnh (`1.00x ↔ 1.12x`) trên nền tường tối đồng nhất; đồ họa và phụ đề cắt tắt cứng theo ranh giới beat, chưa có depth-blur hậu cảnh khi hiện card hay ambient glow trôi nền.
- **Chuẩn kỹ thuật cần áp:**
  - Thêm slow Ken Burns breathing (`1.00x → 1.05x` mượt suốt beat A-roll) + **làm mờ tối nhẹ hậu cảnh (`blur + dim`)** mỗi khi bật card minh họa/ảnh collage để tách tiền cảnh.
  - Mọi cảnh full-screen graphic/polarity phải có **ambient bokeh drift hoặc film-grain/paper sống** + **exit blur-out `100–140ms`** thay vì cắt cụt.

---

## 3. Minh họa & Storytelling Layer (Chống Tường Trống)
- **`@xuanart.visual`:**
  - Tỷ lệ phân bổ khung hình đo thực tế: **`45.0%`** Full-Screen Custom UI Motion Graphics (14 cảnh: thẻ `ĐÃ MUA / GÓI PRO`, video player + scrub bar, thẻ `AI` + 5 sao `ĐẸP RỒI`, bàn dựng NLE Timeline với playhead quét & từng block clip nhích nhịp `TỪNG TÍ MỘT`) + **`7.9%`** 3-Column Live Video Showcase + **`20.1%`** A-roll có Liquid-Glass Punch Pill = **`73.1%` màn hình giàu thị giác** (`52.9%` là lớp minh họa chuyên biệt), chỉ chừa **`26.9%`** A-roll trơn để thở cảm xúc.
  - Minh họa bám nghĩa từng câu (nói mua gói pro → hiện form checkout; nói cắt từng tí một → hiện timeline có playhead & clip nhích từng nhịp).
- **Bản v4 hiện tại của ta:**
  - `35.1%` B-roll dồn hết vào `5.78–11.04s`; còn **`B01` (`Video Sản Phẩm`) thiếu video mẫu minh họa** và **`B02` (`3 Ảnh Chụp Vội`) thiếu bộ 3 thẻ ảnh sản phẩm xòe quạt/collage** (đúng 2 lỗi bị chấm đỏ trên contact sheet v4).
- **Chuẩn kỹ thuật cần áp:**
  - Đạt **`>= 55–70%`** thời lượng có lớp minh họa có chủ đích (B-roll thật, video mẫu trong khung mockup, xòe 3 thẻ ảnh polaroid/product card stagger `120ms`, hoặc full-screen UI motion card).
  - Cấm để A-roll tường trống khi lời thoại nhắc tới vật thể/số lượng cụ thể (`"video sản phẩm"` → nhúng clip mẫu chạy thật ngay; `"3 ảnh chụp vội"` → xòe 3 thẻ ảnh nghiêng `-6° / 0° / +6°` nổi trên hậu cảnh làm mờ).

---

## 4. Dynamic Subtitle (Text Phụ Có Hồn)
- **`@xuanart.visual`:**
  - Phá bỏ kiểu phụ đề 1 cấp đều đều bằng **hệ thống 2 tầng bất đối xứng (Asymmetric 2-Tier Subtitle)**:
    1. **Tầng dẫn ý (Setup / Breathing):** Chữ sans-serif trắng nhỏ gọn (`34–38px`), căn trái (`x ≈ 8%`), đổ bóng tối mảnh, không hộp — giữ nhịp nói tự nhiên (`"Mình có train"`, `"Nếu các bạn"`, `"Quan trọng là ở bản thân"`).
    2. **Tầng nhấn cảm xúc (Liquid-Glass Keyword Pill — ~`20–25%` số cụm từ):** Từ khóa đắt giá phóng lớn gần gấp đôi (`68–76px`, **ALL-CAPS ExtraBold**), bọc trong **viên thuốc kính mờ (`backdrop-filter: blur(14px)`, nền `rgba(255,255,255,0.16)`, viền phản quang `1.5px solid rgba(255,255,255,0.55)`, vệt sheen sáng bên trong)**.
  - Chuyển động có "trọng lượng": capsule rỗng trồi ra rồi **giãn ngang + motion-blur morph `150–200ms`** vào nét (`GÓI PRO`, `SKILL EDIT`, `TỪNG TÍ MỘT`) và tan bằng **blur-out `100ms`**.
- **Bản v4 hiện tại của ta:**
  - Phụ đề đáy phẳng 1 cỡ `42px` căn giữa từ đầu tới cuối, chỉ đổi màu vàng `#FDE68A` từ đang đọc — đúng nhận xét *"text phụ còn đơn giản quá"*, thiếu tương phản tỷ lệ và thiếu chuyển động có lực.
- **Chuẩn kỹ thuật cần áp:**
  - Nâng cấp phụ đề lên **2 tầng động**: câu dẫn giữ cỡ mảnh `36–40px` sạch mắt; từ khóa đắt giá trong từng câu (1–3 từ, không lạm dụng mọi câu) tự động bật **Scale Pop (`1.25x–1.55x`) + Frosted Glass Pill / Serif Italic Accent + Spring Overshoot (`cubic-bezier(0.34, 1.56, 0.64, 1)`) + Exit Blur-Out `100ms`**.

---

## 5. Emotional Soundscape (BGM Arc + Micro-SFX)
- **`@xuanart.visual`:**
  - Âm lượng chặt và đầy cảm xúc: **`-12.3 LUFS`**, dải động gọn **`LRA = 2.6 LU`**, True Peak `-0.1 dBFS`.
  - **Nhịp thoại & Micro-pause:** Tốc độ nói dứt khoát `255 WPM`, khoảng nghỉ ngắn có chủ đích **`median = 200ms`** (P25–P75: `160–275ms`), không kéo dài khoảng chết.
  - **Đường cong năng lượng BGM (đo trên khoảng nghỉ thoại mỗi 15s):**
    - `0–15s` (Hook + demo): nền ấm `-23.3 dBFS`.
    - `15–30s` (Full-screen UI arc #1): **BGM swell lên `-17.46 dBFS`** (`+5.8 dB`) đẩy cao trào nhập đề.
    - `30–75s` (Phân tích sâu): lùi mềm về `-23.6 .. -19.3 dBFS` nhường thoại.
    - `90–105s` (Climax `ĐẸP RỒI` / `TỪNG TÍ MỘT`): **swell lần 2 lên `-17.40 dBFS`** trước khi hạ lắng kết bài (`-22.3 dBFS`).
  - **Mật độ Micro-SFX:** **`~11.7 transient cues / 10s`** (`159` cue / `135.5s`) — các tiếng micro-foley rất tinh tế (pop kính, click/tick checkbox, soft whoosh chuyển thẻ, sub-thump nhẹ khi mở full-screen UI) điểm đúng từng bước micro-animation chứ không chỉ đặt 1 tiếng to ở đầu beat.
- **Bản v4 hiện tại của ta:**
  - `-14.17 LUFS`, chỉ có **`3.3 SFX / 10s`** (`5` cue trong `15s`), BGM giữ mặt bằng phẳng chưa có đường cong build-up / swell theo chương đoạn (chỉ có 1 điểm vacuum tại `12.66s`).
- **Chuẩn kỹ thuật cần áp:**
  - Nâng mật độ micro-SFX lên **`6–10 cues / 10s`** (ưu tiên micro-SFX âm lượng nhỏ `-18..-12 dB`: pop khi bật pill/card, shutter/paper flick khi xòe từng ảnh trong bộ 3 ảnh, riser `400ms` trước điểm nổ, impact trầm đúng word-timestamp).
  - Tạo **BGM Energy Envelope** (không chạy phẳng): giữ nền ấm trong micro-pause `160–275ms`, **swell `+3 đến +5 dB`** ở các cảnh minh họa/full-screen visual không lời hoặc cao trào, và duck mượt `-6 dB` khi thoại dày.
