# 38. Auto-Footage CLIP B-Roll Sourcing (`scripts/footage/`)

Module hợp nhất từ `auto-footage`: tự tìm hoặc tạo B-roll (video cảnh chèn / ảnh) theo nội dung hình ảnh bằng CLIP.

## 1. Môi trường Python riêng
Để không làm nặng venv chính (`~/.venvs/video-skills`), module này dùng `~/.venvs/footage/bin/python` (chứa `torch` CPU + `open_clip_torch`).

## 2. Các lệnh chính (`scripts/footage/footage.py`)
- `transcribe`: bóc lời từ video nguồn để chia cảnh.
- `draft`: tạo khung danh sách cảnh `scenes.json` (4–8.5 s / cảnh) để agent điền truy vấn tiếng Anh.
- `index`: lập chỉ mục CLIP cho kho B-roll nội bộ (`AUTO_FOOTAGE_ROOT`, mặc định `~/Thanh/Media/TNEDIT/06_B-Roll`).
- `search` / `run`: tìm theo điểm CLIP (ngưỡng 0.27) trong kho local + Pexels + Pixabay + Mixkit; fallback tạo bằng Muse AI (`muse.py`, `chain.py`) nếu không đạt ngưỡng; chuẩn hoá H.264 30fps / bỏ tiếng / xoá metadata; xuất `sheet.jpg` + `review.html`.
- `pick` / `render`: đổi lựa chọn dự phòng cho từng cảnh và vẽ lại bảng duyệt.

## 3. Tự kiểm offline
Chạy `~/.venvs/footage/bin/python scripts/footage/selftest.py` (hoặc `~/.venvs/video-skills/bin/python scripts/footage/selftest.py`) — không cần mạng hay API key.
