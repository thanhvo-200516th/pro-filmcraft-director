# 04. AI Video Editing Architecture Patterns (Tổng hợp từ 5 Video Chuẩn)

Chắt lọc từ 5 video hướng dẫn build AI Video Editing Skill (Ben AI `tHhlKXpJEHE`, Jason Cooperson `XeTAlZiIWHE`, Jack Roberts `tYBXBUG0g0g`, Matt Loui `U-AdnIz1jIk`, Weekend Build `a16q-PJt7lw`):

1. **Tách biệt Video Design System (`FRAME.md`) khỏi Engine dựng (Ben AI + Matt Loui):**
   - Không nhồi CSS/màu/font vào code Python hay prompt dài. Đóng gói mỗi gu thẩm mỹ thành 1 gói `styles/<style>/FRAME.md` + thư mục `refs/` chứa ảnh mẫu Pinterest để đổi gu không cần sửa engine.
2. **Approve-First — Duyệt 1 mẫu & 15s đầu trước khi render full (Matt Loui + Jack Roberts):**
   - Luôn xuất `beat_plan.md` để editor duyệt trong 30 giây, sau đó chạy `composer.py --preview-sample` (render 15s đầu + 1 mẫu graphic) để chốt gu trước khi render cả video.
3. **Second Pass — Partial Re-render theo từng beat (Jason Cooperson):**
   - Không render lại toàn bộ video khi chỉ có 1–2 đoạn bị cấn. Dùng `composer.py --only-beats B03,B07` để chỉ dựng lại đúng beat lỗi rồi ghép lại nhanh.
4. **Time-Stamped Notes → Rules vĩnh viễn (Jack Roberts — "The Command Trick"):**
   - Mọi góp ý chỉnh sửa theo mốc giây (`MM:SS [TAG] mô tả`) phải đi qua `training/notes_to_rules.py` để chuyển hóa thành luật cố định trong `brain/` hoặc `FRAME.md`, giúp skill không lặp lại lỗi cũ.
5. **HyperFrames / Web Alpha Overlay + B-roll thực tế tiếng Việt (Ben AI + Jason Cooperson + Weekend Build):**
   - Thay thế toàn bộ code vẽ icon 3D thủ công bằng cổng nhận overlay nền trong suốt (`.mov`/`.webm` alpha từ HyperFrames/HTML) kết hợp B-roll thực tế từ `footage_library.py` và xuất file project NLE để con người tinh chỉnh cuối.
