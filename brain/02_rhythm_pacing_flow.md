# 02. Rhythm, Pacing & Flow (Hiệu chuẩn theo số đo mili-giây thực tế)

> Mọi thông số dưới đây được đo 100% khung hình & word-level Whisper trên 10 clip mẫu trong `styles/*/editor_dna.yaml`.

## 1. Bảng Nhịp Thực tế Theo Style Pack (Đo bằng mili-giây)
| Style Pack | `shot_len_ms` (p25 / med / p75) | `micro_pause_ms` (p25 / med / p75) | `motion_burst_ms` (p25 / med / p75) | `av_sync_offset_ms` (p25 / med / p75) | Tốc độ nói |
|---|---|---|---|---|---|
| **`dviet_dark_tutorial`** (9:16) | `1317 / 2700 / 4008` | `140 / 200 / 260` | `100 / 200 / 292` | `-77 / +17 / +115` | `4.75 từ/s` |
| **`editorial_pinterest`** (9:16) | `1650 / 2633 / 3717` | `180 / 220 / 280` | `125 / 133 / 200` | `-27 / +27 / +110` | `4.73 từ/s` |
| **`cinematic_essay_43`** (4:3) | `1050 / 2458 / 3938` | `170 / 220 / 280` | `133 / 167 / 271` | `-58 / +63 / +136` | `4.48 từ/s` |

## 2. Non-Metronomic Pacing (Cấm cắt đều tăm tắp như máy)
- **Hook / Liệt kê nhanh (`HOOK`, `BUILDUP`):** dùng biên dưới `p25` (`1.0–1.7s`).
- **Giải thích / Demo (`TENSION`, `PROOF`):** dùng vùng trung vị (`2.4–2.7s`).
- **Chốt ý / Cảm xúc (`PAYOFF`):** giữ tới vùng `p75` (`3.7–4.0s`) để người xem thấm.
- Độ lệch chuẩn độ dài beat bắt buộc `> 350ms`.

## 3. Luật "Nhịp thở có chủ đích" (Micro-Pause)
- Đo thực tế bằng word-level gap (không dùng `silencedetect` dB do có nhạc nền): biên độ nghỉ tự nhiên nằm chuẩn ở **`140–280ms`** (trung vị **`200–220ms`**).
- **Cấm cắt phăng mọi khoảng lặng:** luôn giữ lại `180–280ms` trước câu lật ý/chốt ý và khóa `speech_padding_ms = 100–120ms` ở đầu/cuối đoạn cắt.

## 4. Âm thanh dẫn hình (`av_sync_offset_ms`)
- **Tutorial & Editorial 9:16:** cắt sát hit-point âm thanh (`med = +17..+27ms`, biên J-cut tới `-77ms` cho SFX/tiếng đi trước hình `2–3 frames`).
- **Cinematic Essay 4:3:** thiên về **L-cut (`med = +63ms`, p75 `+136ms` ≈ `3–4 frames @ 24fps`)** để giữ mạch cảm xúc trước khi đổi cảnh.
- **Chuẩn âm thanh:** `-14.0 LUFS`, True Peak `<= -1.2 dBTP`, nhạc nền `-24 dB` khi có thoại.

## Editor Learned Rules
- `[PACING @ 00:05]` Cấm chặt đôi cụm từ/mệnh đề tiếng Việt ("ảnh sản", "mà khách", "Thành, hiện", "giả trân và").
- `[FLOW @ 00:08]` Cấm giữ 1 góc máy tĩnh; bắt buộc punch-in zoom V1 (1.00x<->1.12x) + Full-Screen Polarity Cut thật (#FAFAFA/pastel) hoặc Stacked Split thật.
- `[PACING @ 00:12]` Neo Polarity Cut, Paper 1.mp4, flash_hit SFX và BGM vacuum 300ms vào đúng keyword_start_ms của Whisper (±25ms), cấm bắn sớm đầu beat.
- `[FLOW @ 00:14]` Tách sạch câu "Tại phòng ban..." sang đầu beat mới; nối liền trang phụ đề không để khoảng trống mất chữ và cấm rớt 1 từ đơn lẻ.
- `[AUDIO @ 00:00]` Mở đầu B01 dùng foley_air_puff/pop mềm tại +120ms; áp color grade nhẹ + film grain cho A-roll tối (mean_luma < 50).
- `[PACING @ 00:02]` Đồng bộ SFX theo mô hình Event-Driven 3 tầng âm lượng (Tầng 1 Impact/Transition -9..-12 dB, Tầng 2 Card/Polaroid/B-roll -14..-17 dB, Tầng 3 Micro-SFX chữ chính -19..-23 dB) bám mọi sự kiện visual_events, giữ chống lặp 6s và master -14.0 LUFS / -1.2 dBTP.
- `[FLOW @ 00:12]` Polarity Cut chuỗi nhiều từ khóa phải đấm nối tiếp đúng word-timestamp (Giả Trân boom -9 dB + micro-shake -> Bóng Bẩy tick -15 dB -> Nhựa hit -12 dB + micro-shake); trên nền giấy sáng cấm hộp kính mờ quanh phụ đề, chỉ dùng màu chàm đậm #4338CA + gạch chân editorial mảnh; cấm ngắt lơ lửng chữ "hiện" cuối dòng phụ đề.
- `[PACING @ 00:13]` Polarity 3-punch phải kéo mốc nổ Punch #2 khớp sát thời điểm bắt đầu cụm chuyển ý ("trông rất là bóng bẩy" ~13.2s) để chữ trước không kéo trễ sang câu sau.
- `[PACING @ 00:21]` Cấm mở beat Bước 1 trước khi dứt hẳn từ cuối câu trước; và cấm cắt beat CTA trễ sau chữ "Hãy bình luận".
- `[FLOW @ 00:23]` Beat dài > 3.5s (như B09 4.2s) phải có sub-pill/micro-reveal giữa beat (+1.6s) kèm micro-tick Tầng 3 để không bị trũng tĩnh.
