# Style-Isolated Rules: `editorial_pinterest`

> Luật riêng của `editorial_pinterest` (tách biệt hoàn toàn với `brain/` toàn cục và không trộn sang style khác). Mọi ghi chú mới từ `notes_to_rules.py --style editorial_pinterest` sẽ được lưu tại đây.

- `[TYPO @ 00:02]` Cấm Double Text (lặp nguyên câu phụ đề làm tiêu đề); `headline_text` chỉ 1–4 từ khóa và phải giữ `>= 21%` nhịp thở không có tiêu đề.
- `[TYPO @ 00:12]` Bỏ hộp nền đen mờ quanh tiêu đề; ưu tiên No-Box Hero Serif Italic `82–108px` với glow mềm & tương phản rõ.
- `[TYPO @ 00:12]` Trên nền sáng `Paper 1.mp4` Polarity Cut bắt buộc chữ mực tối `#141418` + từ active `#4338CA` gạch chân, cấm chữ trắng/bóng xám.
- `[TYPO @ 00:01]` Mọi `headline_text` chạy WAAPI entrance thật (`280–380ms`, stagger `+120–150ms`/từ), có continuous breathing drift (`1.0 → 1.038`) và exit `140ms`; khoảng thở trên mép card `>= 42px`.
- `[VISUAL @ 00:35]` Trên cảnh B-roll sáng dùng Bottom Gradient Scrim `32%` + Top Scrim `<= 0.34` mềm không viền cứng (cấm dải đen hẹp); cấm lặp lại cùng 1 file clip/ảnh B-roll trong 1 video.
- `[TYPO @ 00:39]` Beat CTA cuối dùng **Social Editorial Comment Mockup** typing + Send pop, không lỗi dấu ngoặc lệch, hiển thị trọn phụ đề cuối trước khi kết video và BGM resolve fade-out `300ms`.
