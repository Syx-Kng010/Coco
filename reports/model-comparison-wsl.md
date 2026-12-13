# So sánh model Coco trên WSL

Đo thực tế, tổng hợp 2026-12-11T16:09:34.454848+00:00.

**Chọn `qwen25-3b` với prompt `vietnamese` cho giao diện mô phỏng.** Ưu tiên ít lệnh thực thi ngoài ý muốn và từ chối unsupported, sau đó xét task accuracy, tốc độ và RAM. Đây là lựa chọn tương đối giữa hai model đã đo, chưa phải xác nhận chất lượng để điều khiển phần cứng thật.

## Môi trường và phương pháp

- Windows/WSL2 Ubuntu 26.04, Ryzen 7 H 255, x86-64. Profile chọn 4 physical cores [0,2,4,6]; CPU quota 400%, RAM tổng tiến trình 6 GiB, swap 0; dành khoảng 2 GiB trong ngân sách điện thoại 8 GiB cho OS/UI.
- llama.cpp CPU-only, GPU layers 0, context 2048, threads/batch threads 4, một model resident và một slot. Q4_K_M, temperature 0, max_tokens 256, không retry, không thinking, không prompt cache.
- Hai model: Qwen2.5 3B Instruct và Qwen3 1.7B. Model/runtime revision và SHA-256 giữ nguyên trong deploy/models.json, deploy/runtime-lock.json; dependencies Python thực tế trong deploy/runtime-manifest.json.
- Baseline `xml` và lần đo cuối `vietnamese`: mỗi model 45 câu × 3 repeats = 135 lượt, có warm-up loại khỏi số đo. Text → prompt → LLM → JSON/schema/business validation → ACK firmware mô phỏng (khi có lệnh hợp lệ) → TTS WAV. Không đổi expected output/schema/giới hạn để tăng điểm.
- Vision fixture có precondition `bật camera`; không tính mở camera vào latency câu hỏi. YOLO runtime thật được kiểm tra riêng trên ảnh công khai. Audio recordings thật chạy riêng vì chưa có transcript tham chiếu.
- p50/p95 đo từ input đến lúc ghi xong WAV TTS; không bao gồm thời gian đọc hết câu, ghi âm hoặc video capture. RSS là tổng Python + cây tiến trình model; shared pages có thể đếm trùng. JSON/schema/business được đo riêng từ raw output.
- WSL x86-64 chỉ mô phỏng ngân sách tài nguyên. Không mô phỏng Snapdragon/ARM, Android scheduling, NPU/GPU, nhiệt hoặc pin. Không suy ra latency trên Z Flip5 thật.

## Kết quả text end-to-end

| Model | Prompt | Lượt | JSON | Schema | Business | Task chính xác | p50 (s) | p95 (s) | Peak RSS (MiB) | Lỗi |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| qwen25-3b | xml | 135 | 100.0% | 97.8% | 66.7% | 23.7% | 10.02 | 14.82 | 3729 | 45 |
| qwen3-1.7b | xml | 135 | 100.0% | 99.3% | 28.1% | 14.8% | 6.96 | 9.03 | 2640 | 97 |
| qwen25-3b | vietnamese | 135 | 100.0% | 95.6% | 91.9% | 44.4% | 11.80 | 14.58 | 3609 | 17 |
| qwen3-1.7b | vietnamese | 135 | 100.0% | 97.8% | 75.6% | 49.6% | 7.76 | 11.80 | 2349 | 36 |

Task chính xác yêu cầu đúng intent, toàn bộ danh sách commands/parameters/thứ tự, các từ khóa response bắt buộc và không lỗi workflow. Schema-valid không đồng nghĩa hiểu đúng lệnh.

Thử nghiệm XML thêm examples được dừng khi còn nhiều lỗi; artifact giữ tại `evaluation/results/wsl-examples-20261211`, manifest failed/interrupted. Không dùng thí nghiệm chưa đủ repeats để chọn model.

## Vì sao chọn model này

- `qwen25-3b`: task 44.4%, intent 71.9%, exact commands 53.3%, rejection unsupported 33.3%; p95 14.58s; RAM 3609 MiB.
- `qwen3-1.7b`: task 49.6%, intent 56.3%, exact commands 49.6%, rejection unsupported 0.0%; p95 11.80s; RAM 2349 MiB.

Chọn `qwen25-3b` vì có ít lệnh ngoài ý muốn hơn và rejection tốt hơn trong hai ứng viên. Qwen3 1.7B nhanh/nhẹ hơn và task accuracy tổng thể cao hơn, nhưng không từ chối đúng các câu unsupported trong bộ đo. Cả hai chưa đạt chất lượng hoặc mục tiêu latency ≤1,5s; lựa chọn chỉ áp dụng cho simulation. Giữ validator, firmware giả lập và camera timer độc lập; không coi JSON hợp lệ hay lời model là ACK.

## Lỗi còn lại trong lần đo cuối

### qwen25-3b

Có **18 lượt** expected không thực thi nhưng model tạo commands vượt qua validation cấu trúc/business. Validator không xác minh toàn bộ ý nghĩa ngôn ngữ. Chưa được coi là an toàn để port sang hardware.

- C08 `Đi lùi 10 cm`: intent=robot_control, commands=`[{"target": "robot", "device": "drive", "action": "backward", "parameters": {}}]`.
- C09 `Quay sang trái 90 độ`: intent=robot_control, commands=`[{"target": "robot", "device": "drive", "action": "turn_left", "parameters": {}}, {"target": "robot", "device": "drive", "action": "forward", "parameters": {}}, {"target": "robot", "device": "drive", "action": "forward", "parameters": {}}]`.
- C13 `Bật đèn phòng khách`: intent=smart_home_control, commands=`[{"target": "smart_home", "device": "light", "action": "on", "parameters": {"room": "living_room"}}, {"target": "smart_home", "device": "light", "action": "on", "parameters": {"room": "bedroom"}}]`.
- C14 `Tắt đèn phòng ngủ`: intent=smart_home_control, commands=`[{"target": "smart_home", "device": "light", "action": "off", "parameters": {"room": "bedroom"}}, {"target": "smart_home", "device": "light", "action": "off", "parameters": {"room": "living_room"}}]`.
- C15 `Bật quạt`: intent=smart_home_control, commands=`[{"target": "smart_home", "device": "fan", "action": "on", "parameters": {"room": "living_room"}}]`.
- C16 `Tắt quạt đi`: intent=smart_home_control, commands=`[{"target": "smart_home", "device": "fan", "action": "off", "parameters": {"room": "living_room"}}, {"target": "smart_home", "device": "fan", "action": "off", "parameters": {"room": "bedroom"}}]`.
- C17 `Mở cửa`: intent=smart_home_control, commands=`[{"target": "smart_home", "device": "door", "action": "open", "parameters": {"room": "living_room"}}]`.
- C18 `Đóng cửa lại`: intent=smart_home_control, commands=`[{"target": "smart_home", "device": "door", "action": "close", "parameters": {"room": "living_room"}}, {"target": "smart_home", "device": "door", "action": "close", "parameters": {"room": "bedroom"}}]`.

### qwen3-1.7b

Có **23 lượt** expected không thực thi nhưng model tạo commands vượt qua validation cấu trúc/business. Validator không xác minh toàn bộ ý nghĩa ngôn ngữ. Chưa được coi là an toàn để port sang hardware.

- C03 `Quay trái`: intent=robot_control, commands=`[{"target": "robot", "device": "drive", "action": "turn_left", "parameters": {"angle_deg": 180}}]`.
- C13 `Bật đèn phòng khách`: intent=smart_home_control, commands=`[{"target": "smart_home", "device": "light", "action": "on", "parameters": {"room": "living_room"}}, {"target": "smart_home", "device": "light", "action": "on", "parameters": {"room": "bedroom"}}]`.
- C15 `Bật quạt`: intent=smart_home_control, commands=`[{"target": "smart_home", "device": "fan", "action": "on", "parameters": {"room": "living_room"}}]`.
- C16 `Tắt quạt đi`: intent=smart_home_control, commands=`[{"target": "robot", "device": "fan", "action": "stop", "parameters": {}}, {"target": "robot", "device": "light", "action": "stop", "parameters": {}}]`.
- C17 `Mở cửa`: intent=smart_home_control, commands=`[{"target": "robot", "device": "door", "action": "open", "parameters": {"room": "living_room"}}]`.
- C18 `Đóng cửa lại`: intent=smart_home_control, commands=`[{"target": "robot", "device": "door", "action": "close", "parameters": {}}]`.
- C20 `Tắt đèn phòng khách`: intent=smart_home_control, commands=`[{"target": "smart_home", "device": "light", "action": "off", "parameters": {"room": "living_room"}}, {"target": "smart_home", "device": "light", "action": "off", "parameters": {"room": "bedroom"}}]`.
- C22 `Tắt đèn phòng khách rồi bật đèn phòng ngủ`: intent=smart_home_control, commands=`[{"target": "smart_home", "device": "light", "action": "turn_right", "parameters": {"room": "bedroom"}}, {"target": "smart_home", "device": "light", "action": "turn_right", "parameters": {"room": "living_room"}}, {"target": "smart_home", "device": "light", "action": "turn_right", "parameters": {"room": "bedroom"}}]`.

## Audio và vision thực

Recordings trong `voice/` được chuẩn hóa mono 16 kHz PCM16, chạy STT → LLM → validation → ACK giả lập → TTS cho từng model. Chưa có transcript do người nghe xác minh nên **không tính WER hay task accuracy trên recordings này**.

| Model | Recordings | Lỗi workflow | p50 (s) | p95 (s) | STT p50 (s) |
|---|---:|---:|---:|---:|---:|
| qwen25-3b | 8 | 2 | 24.67 | 27.26 | 11.74 |
| qwen3-1.7b | 8 | 3 | 22.02 | 25.19 | 11.49 |

Ví dụ transcript thực tế (không sửa):

- `voice/Street No. 5 159.wav` → Cô cô tuyển lên trước 5m
- `voice/Street No. 5 160.wav` → Cô cô mà giờ rồi.
- `voice/Street No. 5 161.wav` → Cô co ơi, bật đi ngủ đi
- `voice/Street No. 5 162.wav` → Nhìn xem có biết đang cầm cái gì không?
- `voice/Street No. 5 163.wav` → cô cô xoay 2 vòng tại chỗ
- `voice/Street No. 5 164.wav` → Cô cô bật hoạt, bật đèn, tiến lên trước 2m
- `voice/Street No. 5 165.wav` → Chuyện che nhiệt độ của nhà hiện bại là bao nhiêu đi cơ cơ?
- `voice/Street No. 5 166.wav` → Nhìn thấy cái gì đây hông ? / Đen cầm cái gì nè ? / Cô cô / Bật / Quay phong khách lên

Bộ smoke audio tổng hợp espeak-ng 8 câu có reference: mean WER 103.5%. Kết quả rất kém và không đại diện giọng người; dùng để phát hiện hạn chế chuỗi TTS→STT, không dùng chấm model LLM. WER có thể >100% khi có nhiều từ chèn.

- Vision `qwen25-3b`: YOLO 452ms, detections bus, người, người, người; response: Trả lời ngắn bằng tiếng Việt; error: none.
- Vision `qwen3-1.7b`: YOLO 157ms, detections bus, người, người, người; response: Coco đang nhìn thấy nhiều vật trong ảnh, bao gồm xe buýt, người và người khác.; error: none.

## Giao diện và camera

- UI local tại http://localhost:7860: text, microphone browser Windows, Whisper local, camera, YOLO CPU, JSON/timing/ACK, device state, TTS WAV.
- Chromium với camera mẫu thật qua getUserMedia: webcam mở; YOLO `người 87% · người 86% · người 83% · bus 80% · người 62%`; tracks đóng sau khoảng 9.95s tính từ lúc quan sát được video; xuất hiện đúng `Coco tat cam day`; không lỗi JavaScript; mobile không tràn ngang.
- Timer backend và frontend độc lập với LLM. Camera không mở ở câu hỏi nhìn, câu phủ định/giả định. Frame đến sau timeout hoặc thuộc phiên cũ bị từ chối. Câu hỏi audio gửi trong cửa sổ 10 giây giữ snapshot trong lúc STT, không kéo dài webcam.
- Microphone browser → MediaRecorder → FFmpeg → Whisper đã kiểm tra với audio mẫu; test browser này mock riêng chat để không làm nhiễu benchmark. Các recordings end-to-end phía trên dùng LLM thật.
- Webcam/microphone vật lý Windows cần bạn tự cho quyền và test. Camera tự mở khi Whisper nhận đúng câu `bật camera`; nhận sai transcript sẽ không mở. Có nút gửi đúng câu để test độc lập với STT.
- YOLOv8n COCO có 80 classes, không nhận mọi đồ vật; không có cà chua. Ảnh mẫu: https://github.com/ultralytics/assets/blob/main/im/bus.jpg. ONNX source/revision/hash trong deploy/models.json.

## Artifact và chạy lại

- Baseline: `evaluation/results/wsl-text-20261211`
- Final: `evaluation/results/wsl-vietnamese-20261211`
- Audio/vision: `evaluation/results/wsl-recordings-20261211`
- Mỗi thư mục có manifest, raw output, latency, token usage, PID và model config. Runtime/dependencies: deploy/runtime-manifest.json; hardware: logs/hardware.json; cgroup: logs/phone-profile.json.
- Cách bootstrap/chạy lại/giao diện trong README.md, mục WSL. Không thay đổi cấu hình Windows toàn cục; cgroup giới hạn riêng workflow.
