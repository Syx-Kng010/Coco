# Theo dõi cải thiện STT Local — 2026-12-18

## Thử nghiệm decoder trên thiết bị

Chạy `benchmark.stt` bên trong Ubuntu proot trên thiết bị, model Whisper large-v3-turbo CT2 int8 đã cài sẵn, cùng 10 câu dev cố định (`1,2,3,4,6,7,9,10,11,12`), raw audio, beam 5, 4 threads. Chỉ thay trọng số command-LM; không dùng transcript chuẩn trong lúc nhận dạng. Cấu hình production mặc định (LM weight 0.4) không bị thay.

| LM weight | Canonical WER trung bình | Transcript khớp hoàn toàn | Critical terms đúng hoàn toàn | Wake recall | STT p50 / p95 |
|---:|---:|---:|---:|---:|---:|
| 0.2 | 3.61% | 7/10 | 8/10 | 10/10 | 19.68 / 22.47 s |
| 0.4 (production, baseline cùng dev) | 2.36%* | 8/10 | 9/10 | 10/10 | 19.15 s* |
| 0.6 | 2.36% | 8/10 | 9/10 | 10/10 | 22.33 / 22.96 s |

`*` Baseline .4 lấy từ lần thử dev trước đã ghi trong báo cáo 2026-12-18; số p50 của baseline đến từ cấu hình denoise, nên không phải A/B latency hoàn toàn đồng điều kiện. Kết quả .2 và .6 là lượt đo mới. WER và số chính xác vẫn được báo riêng, không quy đổi thành cam kết độ chính xác lệnh.

Weight .6 không tăng số câu đúng so với baseline, nhưng p50 cao hơn khoảng 16.6% so với mốc baseline 19.15 s; weight .2 kém baseline một critical command. Vì thế không thay cấu hình hiện tại. File profiles, manifest, hashes, transcript từng clip và resource samples của lần chạy nằm trong `evaluation/results/stt-decoder-weight-sweep-20261218/` ở máy chạy benchmark (thư mục kết quả này bị gitignore).

Các lỗi dev lặp lại cho thấy cần dữ liệu tốt hơn chứ không chỉ tăng LM: `đèn` bị nghe thành `điện` ở câu bật đèn phòng khách; câu lùi nhẹ có thể bị chèn từ `phải` ở weight .2. Weight .6 bỏ được từ chèn này nhưng không sửa lỗi `đèn/điện`. Đây là loại lỗi không nên sửa bằng thay thế từ hậu kỳ vì có thể đổi nghĩa câu khác.

## Đánh giá rộng hơn và bước tiếp theo

- Trên cả 15 clip, mốc Local hiện tại là canonical WER 4.42%, critical terms đúng 13/15 (86.7%), wake recall 15/15 và STT p50/p95 18.82/20.02 s theo lượt benchmark đã ghi trước đó. Bộ chỉ có 15 câu của một tập ghi âm; không đủ để khẳng định chính xác tổng quát hay đảm bảo trên 95%.
- Hai cấu hình Cloud Groq đã thử đều đúng critical terms 10/15. Local hiện là lựa chọn chính xác hơn trong dữ liệu này.
- Whisper fine-tuning trên chính 15 câu sẽ gây học thuộc/rò rỉ holdout, không phải cải thiện có ý nghĩa. Muốn huấn luyện cần nhiều giờ giọng tiếng Việt có transcript được người kiểm tra, gồm nhiều người nói, cách đọc tên riêng/số/đơn vị, các cặp dễ nhầm (`đèn/điện`), nhiễu và khoảng cách mic; tách speaker và thiết bị vào train/dev/holdout trước khi train.
- Notebook Colab/Kaggle đã được đổi để chỉ chọn model trên 10 câu dev và so checkpoint tiếng Việt `undertheseanlp/asr-1` với Whisper large-v3-turbo. Nó không tự upload, không fine-tune, và không chạy holdout. Model card công bố ASR-1 là Whisper large-v3 fine-tune cho tiếng Việt, dùng Common Voice 17.0 và VIVOS; đây là ứng viên cần được đo trên dev trước khi chuyển đổi/chạy thử cục bộ. Colab GPU miễn phí không được đảm bảo và giới hạn có thể thay đổi.
- Để tiến đến độ tin cậy cao khi vận hành, các hướng đáng thử tiếp theo là (1) đo ASR-1 trên dev, (2) thu thêm audio có transcript chuẩn và mở rộng benchmark, (3) A/B prompt/hotword theo tập từ thiết bị thực, và (4) nếu cho phép điều chỉnh tương tác, hỏi người dùng xác nhận/đọc lại khi nhiều giả thuyết hoặc confidence thấp. Mục (4) thay đổi hành vi workflow nên chưa được bật.

## Tham khảo model/GPU

- [UnderTheSea ASR-1 model card](https://huggingface.co/undertheseanlp/asr-1)
- [Hugging Face Whisper fine-tuning guide](https://huggingface.co/learn/audio-course/chapter5/fine-tuning)
- [Google Colab FAQ về GPU và giới hạn tài nguyên](https://research.google.com/colaboratory/faq.html)
