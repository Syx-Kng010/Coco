# Coco STT — kết quả khang1prompt.md, 2026-12-12

## Quyết định

Chọn duy nhất **Whisper large-v3-turbo CTranslate2 CPU int8 + hotwords + N-best word language model rescoring**, beam 5, trọng số LM 0,4. Runtime mặc định giữ 4 threads theo profile 4 lõi; máy WSL hiện tại có thể dùng 8 threads để giảm latency. Không dùng ensemble hay LLM để viết lại transcript.

Đã tải xong và kiểm tra checksum Whisper large-v3 đầy đủ, thử decoder mới và đo lặp. **Chưa đạt 99–100%.** Đã huấn luyện language model của decoder; không fine-tune trọng số acoustic Whisper vì chưa có bộ train giọng người tách khỏi 15 tệp đánh giá.

## Dữ liệu và phương pháp

- Đúng 15 WAV và 15 reference trong `voice_new/Exact_Transcript.md`, không yêu cầu “5 tệp còn thiếu”. Audio SHA-256, reference và các metric không thay đổi để tăng điểm.
- Giữ 10 ID phát triển: 1, 2, 3, 4, 6, 7, 9, 10, 11, 12. Chỉnh cấu hình/LM weight trên nhóm này. Năm ID còn lại là 5, 8, 13, 14, 15; chúng đã từng được xem trong phiên trước, vì vậy không phải blind holdout mới.
- Reference chỉ phục vụ scoring, không đưa vào inference. Runtime chỉ nhận audio, hotwords chung và LM grammar. Hai lỗi chính tả trong reference (“hiên tại”, “hiển tại”) vẫn được giữ và tính lỗi khi model trả “hiện tại”.
- WER chuẩn hóa trung bình: trung bình WER từng câu sau chuẩn hóa cách viết wake name, số, đơn vị bằng `benchmark.stt.canonical`. Khớp từ khóa là metric `critical_terms_exact`, **không phải exact command accuracy**. Khớp toàn câu sau chuẩn hóa là `canonical_exact`.
- Đo cuối trên 15 tệp × 3 lượt/cấu hình; đây vẫn là 15 mẫu độc lập, không phải 45 giọng nói. Latency gồm VAD, feature extraction, encoder, decoder và rescoring nhưng loại trừ nạp model, chuẩn hóa WAV và downstream workflow.
- Máy đo: WSL2 x86-64, 8 physical/16 logical CPU, khoảng 13,55 GiB RAM. Các run STT dùng CPU, không có cgroup quota/RAM cap; `threads=4` không đồng nghĩa đã giả lập Z Flip5 hoặc giới hạn tiến trình vào 4 physical core.

## Kết quả cùng 15 tệp × 3 lượt

| Cấu hình | WER chuẩn hóa TB | WER gốc | Khớp toàn câu | Khớp toàn bộ từ khóa | Wake recall | p50 | p95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Turbo int8 + hotwords, beam 1, 4 threads (baseline) | 5,99% | 14,66% | 7/15 | 11/15 | 15/15 | 4,81 s | 4,96 s |
| **Turbo int8 + LM, beam 5, 4 threads** | **4,42%** | 14,66% | **9/15** | **13/15** | **15/15** | **4,69 s** | **4,86 s** |
| **Turbo int8 + LM, beam 5, 8 threads** | **4,42%** | 14,66% | **9/15** | **13/15** | **15/15** | **3,83 s** | **3,98 s** |
| Large-v3 đầy đủ int8 + hotwords, beam 5, 4 threads | 7,93% | 26,72% | 6/15 | 10/15 | 15/15 | 5,93 s | 6,64 s |

Mỗi cấu hình trả transcript giống nhau qua ba lượt. Transcript Turbo LM ở 4 và 8 threads cũng khớp từng ID/lượt. So với baseline trong cùng lần đo, WER chuẩn hóa giảm 26,3% tương đối, khớp từ khóa tăng từ 73,3% lên 86,7%. WER gốc không giảm: khác cách viết “Coco/Cô cô” làm mất lợi ích trên metric gốc. Không quy đổi WER thành “95,58% lệnh đúng”.

Đổi 4 → 8 threads, giữ model/decoder/input, giảm p50 **18,4%** (4,69 → 3,83 s), tương đương tốc độ 1,23×. Đây là tối ưu trên máy WSL đang có, chưa xác nhận cho Snapdragon. Không áp dụng 8 threads khi service đang bị giới hạn 4 lõi/CPUQuota=400%.

Kết quả cũ đủ 15 câu: PhoWhisper-medium + vocab có WER chuẩn hóa 10,59%, từ khóa 9/15, p50 3,56 s; EraX Turbo không hotwords 23,80%, từ khóa 7/15, p50 4,34 s. Chúng kém về accuracy nên không được chọn; số latency này thuộc run cũ, không dùng để kết luận tăng tốc của thay đổi mới.

## Decoder đã triển khai và huấn luyện

`scripts/train_stt_lm.py` sinh **1.231 câu grammar độc lập**, huấn luyện word bigram LM có smoothing. Model có 74 token và 262 bigram, lưu khoảng 7 KiB tại `config/stt/command-lm.json`. Corpus đầy đủ lưu tại `config/stt/command-lm.txt`, có SHA-256 và metadata training. Script không đọc audio hay reference đánh giá. Bốn câu dev (2, 3, 4, 11) trùng sau chuẩn hóa với câu do grammar tự sinh; đây là ngôn ngữ miền lệnh đã biết, không phải dữ liệu acoustic huấn luyện.

`ai/stt_decoder.py` lấy năm hypotheses cùng acoustic score từ **một lần encode và một beam search** của model đang resident, rồi chọn theo acoustic score + 0,4 × LM score. Chỉ xét hypothesis có acoustic score không cách baseline quá 0,25 và cùng chữ ký số, đơn vị, động tác, hướng quay, phủ định/dừng. Hướng “trái/phải” đi với động từ quay được bảo vệ; từ “phải” dùng như modal verb có thể được chọn lại theo acoustic/LM. Đây là quy tắc bảo thủ, không bảo đảm toàn bộ ngữ nghĩa luôn đúng.

Hai lỗi được sửa trên dev:

- Câu 6: “bật điện” → “bật đèn”.
- Câu 12: “phải, lùi lại” → “và lùi lại”.

Trọng số được chọn từ grid 0,04 / 0,08 / 0,15 / 0,25 / 0,4 trên hypotheses dev đã lưu. Không tuning bằng reference của năm câu còn lại. Decoder chỉ chọn transcript Whisper sinh ra, không thay từ bằng regex hay điền expected transcript.

Không fine-tune acoustic trên 15 tệp rồi chấm lại cùng bộ này: không có dữ liệu train giọng người độc lập và chưa có bằng chứng fine-tuning như vậy cải thiện khả năng dùng thực tế. Phần đã train là **language model của decoder**, không phải checkpoint Whisper mới. Không phát sinh chi phí/cloud hoặc upload audio.

## Những phương án đã thử và loại

| Thử nghiệm trên 10 câu dev | WER chuẩn hóa TB | Từ khóa | Kết luận |
| --- | ---: | ---: | --- |
| Turbo hotwords beam 1/3/5 | 4,72% | 70% | Tăng beam đơn thuần không giúp |
| Turbo LM beam 5, weight 0,4 | **2,36%** | **90%** | Chọn |
| Turbo LM beam 10, weight 0,08 | 3,61% | 80% | Chậm hơn beam 5, không tăng coverage cần thiết |
| Turbo LM domain prompt, beam 10 | 4,72% | 70% | Không cải thiện |
| Turbo LM bandpass/denoise | 2,36% | 90% | Cùng canonical accuracy với raw, thêm preprocessing; giữ raw |
| Turbo float32 + LM, 8 threads | 2,36% | 90% | Canonical accuracy giữ nguyên, p50 7,32 s; giữ int8 |
| Large-v3 + cùng LM, 8 threads | 7,64% | 60% | Decoder không cứu được accuracy; Turbo tốt hơn |
| Encoder ngắn bỏ đệm 30 s | >1.000% | 10% | Lặp từ nghiêm trọng; loại khỏi mã runtime |

Thử nghiệm encoder ngắn vẫn lưu artifact thất bại để kiểm tra. `chunk_length=10` ở API cấp cao trước đó không tăng tốc vì Faster-Whisper vẫn đệm segment lên 3.000 frame trước encoder.

## Giới hạn và lỗi còn lại

- Trên 10 dev, WER chuẩn hóa giảm 4,72% → 2,36%, từ khóa 70% → 90%. Trên 5 câu ngoài nhóm tuning, WER **giữ nguyên 8,52%**, từ khóa giữ 80%. Chưa chứng minh được cải thiện với giọng/ngữ cảnh mới.
- Câu 4 vẫn nghe “đèn” thành “điện”; câu 13 vẫn nghe “camera” thành “game”. Câu 5 vẫn sai “cầm”; câu 8 sai tên Messi. Rescoring không sửa được từ đúng nếu nó không nằm trong hypotheses đủ điều kiện.
- Semantic audit đối chiếu JSON lệnh với transcript, không biết audio gốc nên có thể không phát hiện STT nghe sai thành một lệnh hợp lệ. Bộ 15 tệp không đủ để cam kết 99–100%.
- RAM sampler trong run tuần tự có thể giữ allocator của model đã unload; không dùng RSS giữa các profile như phép đo memory độc lập.

## Runtime, kiểm chứng và tái chạy

Đã cập nhật `Settings`, `.env.example`, các biến STT beam/LM trong `.env`, preload STT của `scripts/run_simulation.py`, và `reports/selected-model.json`. `WHISPER_MODEL` giữ một model Turbo. Mặc định `STT_BEAM_SIZE=5`, `STT_DECODER_LM=config/stt/command-lm.json`, `STT_LM_WEIGHT=0.4`, `WHISPER_THREADS=4`. Service đang chạy phải khởi động lại để nạp thay đổi; không tự thay giới hạn 4 lõi.

Đã gọi hàm `ai.whisper_engine.transcribe()` thực tế trên đủ 15 WAV chuẩn hóa: cả 15 output khớp với benchmark cấu hình 8 threads (`runtime-validation.json`). Kiểm tra cuối: **97 passed in 2.95s**. Các test mới kiểm tra decoder không đổi số, đơn vị, hướng, phủ định, on/off và không chọn hypothesis có acoustic score quá thấp. `git diff --check` đạt. Huấn luyện lại word LM cho cùng unigram/bigram; tất cả artifact large-v3 đầy đủ được kiểm tra lại size/SHA-256 thành công.

```bash
# Huấn luyện lại word LM (không đọc voice_new)
.venv/bin/python scripts/train_stt_lm.py

# So sánh baseline, decoder mới và large-v3 trên 15 x 3, 4 threads
.venv/bin/python -m benchmark.stt --profiles config/stt/profiles.json \
  --output evaluation/results/stt-rerun --split all --threads 4 --repeats 3

# Chạy trên WSL không áp dụng profile giới hạn 4 lõi
WHISPER_THREADS=8 .venv/bin/python scripts/run_simulation.py
```

Artifacts: `evaluation/results/voice-accuracy-20261212/{final-4threads,final-8threads,large-v3,large-lm-dev,rescore,tuned,beam10,preprocessing,float32,speed}`. Manifest final lưu hash code, model, tokenizer, LM, audio, cấu hình, threads và phần cứng; script từ chối resume khi hash/config khác. `downloaded-models.json` pin revision/kích thước/SHA-256 large-v3. Protocol lựa chọn và training provenance ở `selection-method.json`.

Kết quả đáp ứng lựa chọn một STT runtime dựa trên phép đo hoàn chỉnh, bổ sung decoder đã train và xác minh cách tăng tốc. Fine-tuning acoustic không được báo là đã làm; accuracy tổng quát 99–100% chưa đạt.
