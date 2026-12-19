# Đánh giá repo/model STT tiếng Việt cho workflow Coco — 2026-12-18

## Phạm vi

Đã khảo sát các dự án STT phổ biến có hỗ trợ tiếng Việt và thử một checkpoint có thể chạy trực tiếp qua lớp Faster-Whisper hiện tại. Benchmark chạy trên Galaxy Z Flip5 trong Ubuntu proot, 4 CPU threads, chỉ 10 câu dev cố định `voice_new` (ID 1, 2, 3, 4, 6, 7, 9, 10, 11, 12). Không dùng 5 câu holdout để chọn model. Các số liệu là của bộ 10 câu này, không phải cam kết độ chính xác tổng quát.

## Kết quả tích hợp thử

| Ứng viên/cấu hình | Hỗ trợ tiếng Việt và độ phổ biến | Ghép workflow hiện tại | Kết quả 10 câu dev |
|---|---|---|---|
| Coco baseline: Whisper large-v3-turbo CT2 + command-LM weight 0.4 | Đang dùng trong Coco | Đã tích hợp | Canonical WER 2.36%; transcript đúng 8/10; critical terms đúng 9/10; wake 10/10. P50 tham chiếu 19.15 s (đo cũ, preprocessing không hoàn toàn cùng điều kiện). |
| PhoWhisper-small CT2 + Faster-Whisper, raw | PhoWhisper của VinAI có 279 stars; fine-tune Whisper trên 844 giờ tiếng Việt đa giọng | Cắm trực tiếp được, không đổi API `transcribe()` | WER 53.03%; canonical WER 20.44%; transcript đúng 2/10; critical terms 3/10; wake 7/10; P50 5.20 s, P95 6.81 s. |
| PhoWhisper-small CT2 + command-LM weight 0.4 | Cùng checkpoint | Cắm trực tiếp được; dùng decoder LM sẵn có | WER 48.48%; canonical WER 16.08%; transcript đúng 2/10; critical terms 5/10; wake 8/10; P50 7.37 s, P95 7.97 s. |
| Qwen3-ASR 0.6B / 1.7B | Repo chính thức QwenLM có khoảng 4.0k stars; model hỗ trợ tiếng Việt | Chưa cắm vào harness hiện tại: Coco dùng Faster-Whisper/CT2, còn Qwen có backend/runtime riêng và yêu cầu bộ Transformers/Qwen-ASR mới | Chưa chạy inference trên thiết bị. Môi trường Coco hiện tại không có `torch`, `transformers` hay `qwen_asr`; chưa có số đo cùng corpus để kết luận accuracy/latency. |
| whisper.cpp | Repo runtime rất phổ biến, có build CPU/ARM | Là runtime thay thế cho Whisper; không phải checkpoint tiếng Việt mới, nên cần adapter/runtime riêng | Chưa benchmark; không có cơ sở kỳ vọng tự nó tăng độ chính xác so với cùng họ Whisper. |

PhoWhisper-small nhanh hơn nhiều trên máy này, nhưng giảm mạnh cả critical-term accuracy lẫn wake recall. Command-LM giúp tăng critical terms từ 3/10 lên 5/10 và wake từ 7/10 lên 8/10, vẫn kém baseline lần lượt 4 và 2 câu. Không chọn checkpoint này cho production. Tốc độ không bù được việc nghe sai wake-word/hướng/thiết bị.

Qwen3-ASR là ứng viên đáng thử tiếp theo nếu chấp nhận dựng một runtime tách biệt. Vì workflow hiện tại nhận dạng thông qua một interface hẹp `transcribe()` nhưng benchmark và production khởi tạo model Faster-Whisper trực tiếp, Qwen cần adapter mới cùng dependency nặng hơn. Chưa cài dependency hay đổi runtime production; do đó phần Qwen mới là đánh giá tương thích tĩnh, không phải kết quả kiểm thử inference.

## Thay đổi harness và artifacts

`benchmark/stt.py` hiện cho phép nhận dạng artifact CT2 có `vocabulary.json` thay vì bắt buộc `tokenizer.json`; config/model bắt buộc vẫn được kiểm tra. Cách tính điểm, dev/holdout, baseline và output benchmark không đổi. Model PhoWhisper tải để thử ở `models/whisper/phowhisper-small-ct2/`; benchmark artifacts được giữ trong `evaluation/results/phowhisper-small-dev-rerun-20261218/` (các thư mục này bị gitignore).

Đã kiểm tra `git diff --check -- benchmark/stt.py` thành công. Đã chạy benchmark dev hoàn tất với cả hai profile PhoWhisper. Chưa chạy lại benchmark tổng thể hoặc kiểm thử phần cứng khác vì không thay code production.

## Nguồn

- [Qwen3-ASR repo chính thức](https://github.com/QwenLM/Qwen3-ASR): số sao hiện tại, giấy phép, runtime và ngôn ngữ hỗ trợ.
- [PhoWhisper repo chính thức của VinAI](https://github.com/VinAIResearch/PhoWhisper): 279 stars, BSD-3-Clause, fine-tune trên 844 giờ tiếng Việt đa giọng.
- [PhoWhisper-small CTranslate2 mirror](https://huggingface.co/vudang449/PhoWhisper-small-ct2): hướng dẫn tương thích Faster-Whisper; số benchmark của model card là của Mac Mini M4/VIVOS, không phải số đo Coco.
