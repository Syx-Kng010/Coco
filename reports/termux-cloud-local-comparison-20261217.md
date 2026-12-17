# Termux Whisper Local và Cloud AI stack — 2026-12-17

## Kết quả Local Whisper

Qwen3 0.6B được giữ làm model Local. Local launcher hiện dùng Whisper large-v3-turbo CT2 int8, beam 5, 4 thread và command-language-model rescoring. Không tải model mới; artifact Turbo đã có trong máy và đã được xác minh theo pin hiện tại.

Hai lượt mới chạy qua HTTP simulator trên 15 WAV trong `voice_new`, mỗi clip một lượt, `--reset-memory`, Qwen3 0.6B và Local fast router. Kết quả raw được lưu tại `evaluation/results/termux-qwen06-small-lm-rerun-20261217/` và `evaluation/results/termux-qwen06-turbo-lm-rerun-20261217/`.

| STT profile | Raw WER | Canonical WER | Critical terms exact | STT p50 / p95 | E2E p50 / p95 | Workflow correct |
|---|---:|---:|---:|---:|---:|---:|
| Whisper small, không rescoring (baseline 2026-12-17) | 47.02% | 26.02% | 5/15 | 5.95 / 10.14 s | 6.94 / 23.57 s | 8/15 |
| Whisper small + command LM | 45.08% | 24.13% | 6/15 | 5.21 / 7.45 s | 5.90 / 15.02 s | 9/15 |
| Whisper large-v3-turbo + command LM | 16.21% | 4.42% | 13/15 | 18.82 / 20.02 s | 19.56 / 30.49 s | 10/15 |

So với lượt small + LM, Turbo + LM giảm canonical WER **19.71 điểm phần trăm** (81.7% tương đối) và tăng critical terms exact từ **6/15 lên 13/15**. STT p50 tăng khoảng **3.6 lần** (5.21 → 18.82 giây). So với small không rescoring, canonical WER giảm **21.60 điểm phần trăm**, critical terms tăng **5/15 → 13/15**. Wake recall là 15/15 ở cả ba lượt.

Độ chính xác tốt hơn nhưng STT chậm đáng kể trên Z Flip5; cấu hình Local được đặt theo ưu tiên độ chính xác người dùng vừa chốt. Dấu E2E là số đo harness riêng của từng lượt, không phải kết luận so sánh tốc độ: mỗi lượt chỉ có 15 clip/1 repeat, chạy tuần tự, và TTS style của Turbo là gentle trong khi lượt small + LM còn natural. Workflow correctness cũng chịu ảnh hưởng response/LLM/TTS, không phải chỉ STT.

Để tăng tốc sau này mà không bỏ mức chính xác này, cần benchmark beam/threads và tối ưu model trên bộ dev rồi xác nhận holdout riêng; không được tự giảm beam hay đổi tiêu chí khi chưa có số liệu. Audio mẫu không đại diện mọi giọng/nhiễu tiếng Việt.

## Stack Cloud đã tích hợp

Cloud AI dùng Groq `whisper-large-v3` cho STT và Ultralytics dedicated inference endpoint cho YOLO. Theo yêu cầu ưu tiên miễn phí, Roro dùng Piper local với profile pitch cartoon khi Google TTS key chưa cấu hình; nếu key được thêm, Google Chirp 3 HD vẫn là tuỳ chọn. Worker LLM endpoint hiện chưa cấu hình trong `.env`, nên Cloud mode chưa thể chạy end-to-end.

- **Cloud STT:** WAV mono PCM16 16 kHz đã chuẩn hoá; gửi `language=vi`, `temperature=0` và prompt từ vựng có Roro. Endpoint mặc định là Groq transcription API; model có thể cấu hình. Tham khảo [Groq Speech-to-Text](https://console.groq.com/docs/speech-to-text).
- **Cloud YOLO:** đề xuất deploy YOLO26x object detection trên dedicated endpoint có GPU instance luôn ấm. Đây là model detection mới nhất; bảng COCO chính thức ghi mAP 57.5 với GPU latency 1.859 ms trong điều kiện benchmark của Ultralytics (không gồm mạng/đầu-cuối Coco). Endpoint nhận multipart `file`, `conf=0.5`, `imgsz=640`, `normalize=true`; adapter chuẩn hoá detections thành `{label, confidence, bbox}` như local, tối đa 32 detection. Chỉ gửi JPEG trong phiên camera đã gọi tường minh, tối đa 30 giây. API direct endpoint và response được tài liệu ở [Ultralytics inference](https://docs.ultralytics.com/platform/deploy/inference). YOLO26 dùng AGPL-3.0 hoặc Enterprise; cần xác nhận license phù hợp trước deployment cho công cụ private/closed-source theo [tài liệu license chính thức](https://docs.ultralytics.com/models/yolo26).
- **Cloud TTS:** Mặc định không cần API key: Roro dùng Piper hiện có với hiệu ứng pitch 1.28/tempo 1.04; Coco dùng pitch 0.90/tempo 0.96. Nếu cấu hình `COCO_CLOUD_TTS_KEY`, có thể dùng Google Chirp 3 HD (`vi-VN-Chirp3-HD-Puck`), nhưng dịch vụ có thể tính phí sau quota miễn phí. Google TTS chưa được thử nghe.
- **Persona/context:** wake word riêng “Cô cô” / “Rô rô”, prompt và lịch sử SQLite/in-memory được tách theo persona; worker source nhận `persona` allowlist. Schema 1.1, validator, semantic audit và dispatcher không đổi.
- **Auto switch:** health probe HTTPS mỗi 15 giây; cloud 429/error chuyển Local và không phát lại yêu cầu LLM đã lỗi. Thử Cloud lại sau 60 giây khi health phục hồi. Thông báo chuyển đổi được tạo bằng TTS theo mode mới.

Ở Cloud đầy đủ, launcher bỏ preload STT/Piper local và detector YOLO được khởi tạo lười khi Local cần; Local LLM vẫn chạy sẵn để fallback nhanh. Không bật Cloud nếu thiếu một trong các endpoint/credential dịch vụ. Camera vẫn request-driven và server bind loopback như cũ.

## TLS và credential

Các request Cloud chỉ phát sinh trong Python server. Endpoint phải là HTTPS; `httpx` giữ xác minh chứng thư TLS mặc định, redirect bị tắt. Groq/Ultralytics key dùng `Authorization: Bearer`; Google key dùng `X-Goog-Api-Key`, không đưa key vào query string, UI, log hay repo. Audio/ảnh không được đưa vào LLM Worker; worker chỉ nhận transcript và context allowlist. TLS mã hoá dữ liệu trên đường truyền thiết bị → provider, không tự bảo đảm chính sách lưu giữ của provider.

STT cloud đã được benchmark trên 15 file `voice_new` với transcript chuẩn qua HTTPS tới Groq; chỉ ghi aggregate metrics và audio hashes, không lưu raw transcripts. Kết quả và giới hạn được ghi ở phần tiếp theo. Chưa gửi ảnh camera lên cloud, chưa kiểm tra quota reset trong app, và chưa triển khai Worker đã sửa. Worker cần được deploy lại để nhận `persona`; không deploy từ repo thay người dùng.

## Cloud Whisper trên `voice_new` — 2026-12-18

Hai model chạy trên cùng 15 audio, một lượt mỗi clip, tiếng Việt, cùng domain prompt và 6.5 giây tối thiểu giữa request để tôn trọng Groq Free RPM. Kết quả tổng hợp được lưu tại `evaluation/results/cloud-stt-voice-new-throttled-20261218/`; không lưu transcript. Không có request lỗi ở lượt throttled.

| Model | Raw WER | Canonical WER (mean) | Exact transcript | Critical terms exact | Wake recall |
|---|---:|---:|---:|---:|---:|
| `whisper-large-v3` | 21.65% | 10.16% | 6/15 | 10/15 | 14/15 |
| `whisper-large-v3-turbo` | 29.01% | 9.93% | 7/15 | 10/15 | 13/15 |

Large-v3 giảm raw WER 7.37 điểm phần trăm so với Turbo và nhận wake-word tốt hơn 1 mẫu; cả hai giữ đúng các từ/lệnh trọng yếu ở 10/15. Vì vậy chọn `whisper-large-v3` cho Cloud nếu ưu tiên độ chính xác. Kết quả chưa đạt mục tiêu gần tuyệt đối; bộ chỉ có 15 câu, một người/điều kiện ghi âm hiện có và một lượt. Model chưa train thêm.

Tham chiếu định hướng trên cùng 15 clip: Local Whisper large-v3-turbo + command-LM đạt canonical WER 4.42%, critical terms 13/15 (xem phần Local phía trên), tốt hơn hai bản Groq trong lượt này. Đây không phải so sánh model thuần: decoder, prompt và đường xử lý khác nhau; nhưng cho thấy cloud Whisper có sẵn chưa vượt cấu hình Local ở accuracy trên bộ này.

Latency trong file summary có gồm khoảng chờ giới hạn request 6.5 giây, nên không dùng làm tốc độ suy luận của provider. Lượt chưa throttled trước đó gặp HTTP 429; [tài liệu Groq](https://console.groq.com/docs/rate-limits) ghi Free tier 10 RPM cho Whisper. Cần đo tốc độ riêng với request spacing phù hợp hoặc quota cao hơn để so sánh server latency.

Whisper API hosted của Groq nhận model ID inference, không nhận custom weights. Fine-tuning cần checkpoint Whisper mở (ví dụ `openai/whisper-large-v3`) trên máy/GPU do Coco quản lý, rồi host/convert checkpoint riêng; [Hugging Face có hướng dẫn multilingual fine-tuning](https://huggingface.co/learn/audio-course/chapter5/fine-tuning) và [PEFT/LoRA](https://huggingface.co/docs/transformers/peft). Hướng dẫn Whisper dùng GPU và ví dụ 8 giờ dữ liệu; 15 clip hiện có quá ít làm tập train độc lập. Cần thêm audio có transcript đã kiểm tra thủ công, tách speaker/điều kiện và holdout trước khi train để tránh học thuộc. Việc upload dữ liệu train hoặc thuê GPU cloud cần được chốt riêng; lượt benchmark vừa rồi chỉ gửi audio tới API inference.

## Cần người dùng cung cấp để bật Cloud

Không gửi secret trực tiếp trong chat. Tạo/cập nhật file `.env` ở thư mục repo (đã gitignore; giới hạn quyền file), điền các key này; có thể gửi endpoint công khai trong chat để tôi kiểm tra cấu trúc trước:

```dotenv
COCO_CLOUD_BACKEND_URL=https://<worker>/v1/ai/fallback
COCO_CLOUD_DEVICE_ID=<device-id>
COCO_CLOUD_DEVICE_TOKEN=<worker-device-token>
COCO_CLOUD_STT_KEY=<groq-api-key>
COCO_CLOUD_STT_MODEL=whisper-large-v3
COCO_CLOUD_YOLO_URL=https://<ultralytics-deployment>/predict
COCO_CLOUD_YOLO_KEY=<deployment-key>
# Tuỳ chọn: chỉ cần nếu muốn Google Chirp 3 HD thay Piper local
COCO_CLOUD_TTS_KEY=<google-cloud-api-key>
COCO_CLOUD_TTS_VOICE=vi-VN-Chirp3-HD-Puck
```

Worker vẫn cần các secret provider Groq và device token như tài liệu Cloud hiện có. Ultralytics cần một dedicated object-detection deployment; Google project cần bật Text-to-Speech và giới hạn API key theo dịch vụ. Sau khi endpoint/key sẵn sàng, chạy lại `sh scripts/run_termux.sh --stt-threads 4`; status sẽ bật Cloud khi đủ cấu hình.

## Chưa thể báo cáo / còn bước ngoài workspace

- `COCO_CLOUD_BACKEND_URL`, `COCO_CLOUD_DEVICE_ID` và `COCO_CLOUD_DEVICE_TOKEN` chưa có; Cloud LLM chưa thể chạy. STT và YOLO hiện đã được cấu hình; TTS dùng Piper miễn phí khi chưa có Google key.
- Chưa benchmark Cloud YOLO trên ảnh mẫu, chưa đo tốc độ end-to-end qua Worker và chưa nghe thử giọng TTS.
- Source Worker đã cập nhật persona nhưng cần người dùng deploy phiên bản đó.
- Chuyển Cloud→Local do 429/network đã có nhánh xử lý; quota reset Cloud phụ thuộc health check và thử lại sau 60 giây, chưa đo với provider thật.
- Chưa đánh giá false wake/false accept hoặc độ chính xác trên giọng người khác; 15 clip là bộ nhỏ.
- Mọi dispatch vẫn chỉ qua MockFirmware. Không có kết nối phần cứng thật.
