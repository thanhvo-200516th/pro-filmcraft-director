# 39. Video Style Trainer (`scripts/tools/style_trainer.py`)

Module hợp nhất từ `video-style-trainer`: học phong cách dựng từ video mẫu theo quy trình 5 Phase + 4 Round Feedback Loop và kết nối với Track A (`scripts/tools/learn_from_reference.py`) của `pro-filmcraft-director`.

## 1. Quy trình 5 Phase
1. **Extract**: trích thông số khung hình, nhịp cắt, vùng chữ, bảng màu, độ lớn âm thanh từ video mẫu.
2. **Analyze**: phân loại layout, typography, chuyển cảnh, mật độ B-roll / icon.
3. **Synthesize**: sinh hộp Style-DNA (`styles/<name>.dna.json`) tương thích `scene_graph_compiler.py`.
4. **Iterate (4 Rounds)**: dựng thử mẫu ngắn, đối chiếu với video tham chiếu bằng `style_match_critic.py`, tinh chỉnh.
5. **Lock**: lưu preset vào `styles/` và kiểm chứng qua `master_gate.py`.

## 2. Giao hàng sạch metadata (`scripts/tools/strip_metadata.py`)
Trước khi giao MP4/ảnh cuối cho người dùng, chạy `scripts/tools/strip_metadata.py <file>...` để xoá toàn bộ EXIF, XMP, IPTC, C2PA, AI prompt, GPS ngay trên máy (bỏ qua nếu người dùng yêu cầu giữ metadata).
