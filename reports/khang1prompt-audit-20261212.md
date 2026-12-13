# Kiểm tra khang1prompt.md sau gián đoạn — 2026-12-12

Bản ghi lịch sử tại thời điểm gián đoạn. Công việc đã được tiếp tục; kết quả mới và quyết định cuối ở [khang1prompt-final-20261212.md](khang1prompt-final-20261212.md).

**Kết luận: chưa hoàn tất toàn bộ yêu cầu.** Model hiện dùng là Whisper large-v3-turbo + hotwords, tốt nhất trong các phép đo đã hoàn thành; chưa có fine-tuning, bộ giải mã bổ sung hoặc kết quả Whisper large-v3 đầy đủ.

## Đã xác minh

- Có đúng 15 WAV và 15 reference trong `voice_new/Exact_Transcript.md`. SHA-256 audio và reference khớp manifest của cả benchmark cũ và lần thử decoder mới.
- Các kết quả trong `evaluation/results/voice-new-20261212/final-all/` có `complete=true`, đủ 15 ID duy nhất, mỗi tệp một lượt. Tính lại điểm từng dòng và summary từ transcript đã lưu cho kết quả khớp.
- Runtime từ `Settings.from_env()` dùng `models/whisper/large-v3-turbo-ct2`, Faster-Whisper CPU int8, 4 threads, beam 1, hotwords, VAD và bỏ timestamp. Năm artifact của model Turbo khớp kích thước/SHA-256 trong `deploy/models.json`.
- Chạy lại `.venv/bin/python -m pytest -q`: **85 passed in 2.31s**. Bộ test HTTP nội bộ được chạy ngoài sandbox vì cần tạo socket.
- `git diff --check`: không có lỗi whitespace. Không chạy lại inference trong lần đối soát này; các latency dưới đây là số đo đã lưu.

## Kết quả trên cùng 15 tệp

| Model/cấu hình | WER chuẩn hóa trung bình | Khớp toàn câu sau chuẩn hóa | Khớp toàn bộ từ khóa | Wake recall | p50 | p95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Whisper large-v3-turbo + hotwords** | **5,99%** | 7/15 (46,7%) | **11/15 (73,3%)** | **15/15** | 4,56 s | 4,72 s |
| PhoWhisper-medium + vocab | 10,59% | 7/15 (46,7%) | 9/15 (60,0%) | 14/15 | 3,56 s | 3,93 s |
| EraX Turbo, không hotwords | 23,80% | 4/15 (26,7%) | 7/15 (46,7%) | 14/15 | 4,34 s | 4,54 s |
| EraX Turbo + hotwords | 98,67% | 0/15 | 1/15 (6,7%) | 0/15 | 4,37 s | 4,46 s |

WER chuẩn hóa là trung bình WER từng câu sau quy đổi wake name, số và đơn vị bằng `benchmark.stt.canonical`; không phải tỷ lệ câu/lệnh đúng. WER gốc của Turbo là 14,66%. Khớp từ khóa chỉ đo các từ được `critical_terms()` trích xuất, không phải exact command accuracy. Latency loại trừ nạp model và chuẩn hóa audio, không phải end-to-end; mỗi tệp mới có một lần đo.

Reference được giữ nguyên, kể cả “hiên tại” ở câu 7 và “hiển tại” ở câu 14; model trả “hiện tại” vẫn bị tính lỗi theo reference. Không sửa reference để tăng điểm.

Các lỗi từ khóa còn lại của Turbo:

- Câu 4 và 6: “bật đèn” thành “bật điện”.
- Câu 12: “và lùi lại” thành “phải, lùi lại”.
- Câu 13: “bật camera” thành “bật game”.

## Thử decoder và tốc độ đã hoàn thành

`evaluation/results/voice-accuracy-20261212/decoder/` có đủ năm profile, mỗi profile chạy một lượt trên 10 câu dev cố định:

| Cấu hình Turbo | WER chuẩn hóa trung bình | Khớp toàn bộ từ khóa | p50 |
| --- | ---: | ---: | ---: |
| Hotwords, beam 1 | 4,72% | 70% | 4,63 s |
| Hotwords, beam 3 | 4,72% | 70% | 4,70 s |
| Hotwords, beam 5 | 4,72% | 70% | 4,72 s |
| Vocab prompt, beam 5 | 4,72% | 70% | 4,53 s |
| Hotwords, chunk_length=10 | 4,72% | 70% | 4,70 s |

Chưa có cải thiện độ chính xác hoặc tăng tốc ổn định được chứng minh từ các thử nghiệm mới. Runtime đã có cache model resident, int8, đọc PCM trực tiếp và bỏ timestamp; chưa có phép đo trước/sau đủ để gán mức tăng tốc riêng cho từng thay đổi. Beam search hiện là decoder có sẵn của Whisper; chưa thêm bộ giải mã riêng hoặc language-model rescoring.

## Phần chưa hoàn tất

1. **Fine-tuning:** chưa có script huấn luyện, checkpoint hoặc training/evaluation log. Bộ 15 tệp đang dùng để đánh giá; huấn luyện rồi chấm lại trên cùng các tệp không chứng minh khả năng tổng quát.
2. **Bộ giải mã bổ sung:** chưa triển khai; chỉ thử tham số decoder có sẵn và hotwords.
3. **Whisper large-v3 đầy đủ:** manifest đã pin revision `edaa852ec7e145841d8ffdb056a99866b5f0a478`, nhưng `model.bin` chỉ khoảng 1,7 GB so với 3.087.284.237 byte yêu cầu; ba file tokenizer/preprocessor/vocabulary đang 0 byte. Chỉ `config.json` khớp hash. Không có benchmark cho ứng viên này; không thể xem là đã được so sánh.
4. **Chốt model sau toàn bộ thử nghiệm ưu tiên accuracy:** chưa hoàn tất. Turbo là lựa chọn hiện tại có bằng chứng tốt nhất, chưa phải model được chứng minh tốt nhất sau tất cả phương án dự kiến.

Đã đồng bộ trường STT trong `reports/selected-model.json` với runtime Turbo và sửa báo cáo cũ ghi nhầm “thiếu 5 câu”. Quyết định Qwen3-1.7B trong file đó thuộc LLM hội thoại, không phải STT.

## Lựa chọn hiện tại

Giữ duy nhất **Whisper large-v3-turbo CTranslate2 int8 + hotwords, beam 1** cho STT runtime: WER thấp nhất, khớp từ khóa cao nhất và wake recall tốt nhất trong các kết quả đủ 15 tệp. PhoWhisper-medium nhanh hơn nhưng accuracy thấp hơn, không phù hợp ưu tiên mới. Beam lớn hơn chưa tăng accuracy nên chưa có lý do đổi runtime.

Mức 99–100% chưa đạt. Semantic audit chỉ đối chiếu output với transcript; nếu STT nghe sai nhưng tạo một lệnh hợp lệ thì audit có thể không phát hiện được. Cần hoàn thành phần còn lại và có dữ liệu kiểm chứng riêng trước khi tuyên bố chất lượng tổng quát.
