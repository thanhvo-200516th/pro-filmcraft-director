# 03. Visual Motivation (Cắt có động cơ & Bố cục sạch)

## 1. Luật "Cắt có động cơ"
Mọi thay đổi thị giác (punch-in zoom `100% <-> 112–118%`, chèn B-roll, hiện text card) **phải** phục vụ đúng 1 trong 3 mục đích:
1. **Proof (Chứng minh lời nói):** show footage thật, sản phẩm, màn hình, bảng số liệu.
2. **Emphasis (Nhấn mạnh từ khóa):** hiện từ khóa/số liệu ngắn (`<= 5` từ/dòng) đồng bộ lúc nói.
3. **Reset Attention (Chuyển nhịp):** đổi cỡ cảnh hoặc bố cục khi A-roll tĩnh quá `2.4–3.2s`.
- **Cấm tuyệt đối:** gắn icon hoạt hình 3D, icon tiền, thẻ vàng bóng hoặc hình minh họa ngẫu nhiên vô nghĩa.

## 2. Asset Slot Bắt buộc (Cho câu chỉ trỏ)
- **IF** lời thoại chứa cụm chỉ trỏ trực tiếp (`"phía trên"`, `"phía dưới"`, `"3 ảnh"`, `"sản phẩm"`, `"trước và sau"`) → **THEN** bắt buộc tạo `asset_slot` (ưu tiên lấy clip khớp từ `engine/footage_library.py` hoặc dựng khung `STACKED_SPLIT` / `BENTO_SLOT` sạch chờ thả ảnh/clip thật) — cấm gắn icon thay thế.

## 3. Tách nền có điều kiện (Chống răng cưa viền)
- `engine/media_probe.py` đo độ sáng trung bình (`mean_luma`) và tương phản chủ thể–nền (`fg_bg_contrast`).
- **IF** `mean_luma < 65` HOẶC `fg_bg_contrast < 25` (nền tối / áo trùng màu nền) → **CẤM behind-subject matting**.
- Tự động chuyển sang:
  - **`STACKED_SPLIT`:** khung trên hiển thị bằng chứng/B-roll, khung dưới là người nói (căn theo tọa độ mặt `face_y` để không cắt trán).
  - **`BENTO_CARD` / `FOREGROUND_PILL`:** thẻ nội dung sạch đặt hoàn toàn trong Safe Zone (`x: 120..840, y: 252..1216`).

## Editor Learned Rules
- `[VISUAL @ 00:01]` Đẩy phụ đề xuống dưới cằm/ngực (y=72%–76% trên 1920px), cấm chạm mặt/trán.
- `[VISUAL @ 00:03]` Cấm render nhãn nội bộ (TENSION, PROOF, HOOK, PAYOFF, SPLIT VIEW, VISUAL SHOWCASE, EDITORIAL) lên video.
- `[VISUAL @ 00:06]` Khung screen_strip bo góc 20px + viền mỏng + bóng mềm ở y=22%–42%, kéo hết trọn beat, đẩy Hero lên y=10%–18% cách tối thiểu 40px.
- `[VISUAL @ 00:05]` Cấm light-leak ám tím toàn mặt; chỉ dùng warm amber nhẹ ở viền (opacity <= 0.35) hoặc directional motion-blur whip 140ms; card B01/B02/B03 bắt buộc có exit animation 140ms và cấm in nhãn placeholder (Video Mẫu).
- `[VISUAL @ 00:35]` Trên B-roll cutaway sáng cấm dải smoky halo hẹp thành vệt đen; bắt buộc dùng bottom gradient scrim rộng mềm 32% + top scrim <= 0.35 sau tiêu đề; cấm lặp file clip/ảnh B-roll 2 lần trong cùng 1 video.
