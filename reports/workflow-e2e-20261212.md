# Coco workflow end-to-end — 2026-12-12

Đã nối và kiểm tra toàn luồng trên CLI và giao diện mô phỏng bằng model STT đã chọn: **Whisper large-v3-turbo CT2 CPU int8, beam 5, hotwords, word LM rescoring weight 0,4**. Giữ Qwen3-1.7B Q4_K_M cho hội thoại dự phòng, Piper tiếng Việt và YOLOv8n ONNX. Lệnh rõ xử lý bằng grammar rồi qua validation/audit/ACK; đây là độ đúng của toàn hệ thống, không phải accuracy riêng của Qwen.

Trên đúng **15 WAV × 3 lượt**, kết quả cuối đạt **13/15**, tăng từ **8/15** sau khi áp cùng tiêu chí chấm. Cấu hình WSL 8 STT threads cho p50/p95 **3,84/5,14 giây**, giảm **24,4%/33,3%** so với baseline. STT WER chuẩn hóa vẫn **4,42%** và transcript giữ nguyên: cải thiện accuracy lần này đến từ xử lý downstream. Hai lỗi audio 4 và 8 chưa được giải quyết.

## Luồng đang chạy

```mermaid
flowchart LR
    A[Microphone hoặc WAV] --> B[VAD và PCM16 mono 16 kHz]
    B --> C[Turbo int8 + beam 5 + LM]
    C --> D[Wake gate và context]
    E[Text] --> D
    D --> F[Grammar hoặc Qwen3 fallback]
    F --> G[Schema và business validation]
    G --> H[Semantic audit]
    H --> I[Firmware mô phỏng và ACK]
    I --> J[Response và Piper WAV]
    K[Camera được mở rõ ràng] --> L[YOLO và snapshot]
    L --> D
```

Không có commands thì bỏ qua dispatch; camera chỉ quan sát và không sinh lệnh chuyển động. Qwen fallback bị giới hạn commands rỗng. Giao diện hiển thị các node thực đã chạy, transcript đầy đủ trước khi bỏ wake-word, intent/commands, semantic audit, ACK và thời gian audio → phản hồi.

`stt_runtime()` và `load_stt()` dùng chung bởi preload launcher, STT CLI và web. API `/api/status` xác nhận đường dẫn model, beam, int8, số threads, decoder và hash. Decoder đang chạy có SHA-256 `641c33642b9106ced7e0a9b22b7cab3ddcae2ac404c719159f2cefdc027825a8`. Launcher kiểm tra model artifact theo size/SHA-256 trong `deploy/models.json`.

UI hiện được phục vụ tại **http://localhost:7860**, transient user service `coco-simulation-e2e.service`, `--stt-threads 8`. Đã kiểm tra `ActiveState=active`. Service không áp quota CPU/RAM và không tự tồn tại sau khi WSL restart. `.env.example`, mặc định Settings và mẫu `deploy/coco-simulation.service` vẫn giữ 4 threads cho profile 4 lõi/6 GiB/CPUQuota 400%. Không chạy song song hai launcher trên cùng cổng. `stt_runtime` giảm số threads nếu CPU affinity nhỏ hơn cấu hình.

## Những vấn đề đã sửa

- Lệnh chưa phân tích được như “xoay 90 độ” thiếu hướng hoặc “bật quạt và lùi lại một xíu” từng rơi vào LLM, trả lời đang/sẽ thực hiện dù commands rỗng. Nay trả clarification ngay và không dispatch, giảm cả báo thành công sai và lượt LLM.
- Câu hỏi kết hợp camera với chuyển động từng bị ghi đè thành response camera chung. Nay giữ clarification, yêu cầu mở camera riêng rồi hỏi, không tự tách và chạy một phần yêu cầu.
- Nhận thêm “thấy cái gì” cho vision context. Trường hợp STT nghe camera thành game vẫn không được tự sửa thành lệnh; workflow yêu cầu nói lại.
- Độ ẩm được trả lời từ context cục bộ: chưa có dữ liệu cảm biến, không gọi LLM. Prompt hội thoại yêu cầu không tạo tiểu sử cho tên riêng chưa rõ; với “Missy”, response đo được là không biết, nhưng vẫn tính sai câu hỏi gốc Messi.
- Web bỏ bandpass riêng để dùng cùng preprocessing raw/resample của cấu hình STT được chọn. WAV mono PCM16/16k đã chuẩn không chạy ffmpeg lần nữa; 15 WAV gốc đều 48k nên vẫn cần resample.
- UI/API bổ sung `heard_transcript`, `stt`, `audio_prepare`, `audio_to_response`. Nhãn thời gian phân biệt lúc WAV sẵn sàng với lúc hoàn tất phát giọng. Kiểm tra cổng launcher dùng SO_REUSEADDR để không báo bận vì kết nối TIME_WAIT sau restart.

Không đổi schema, giới hạn lệnh, dispatcher hay reference audio để tăng điểm. Không fine-tune acoustic trong lần này; word LM và model Turbo giữ nguyên từ quyết định STT trước.

## Phương pháp và cách chấm

Đo HTTP thực: gửi text/audio → đợi async job → kiểm tra final_output, semantic/dispatch result → tải WAV, kiểm tra header và có samples. 57 text gồm 45 baseline nguyên bản + 12 extra; thêm 15 transcript chuẩn để phân biệt lỗi STT và lỗi workflow; cuối cùng gửi đủ 15 WAV gốc. Mỗi ca chạy 3 lần, tổng 261 request/cấu hình hoàn chỉnh. Reference/expected không gửi vào inference.

Ca C30 dùng detector JSON có tomato, không phải lớp COCO của YOLO. Harness ban đầu thiếu evidence này; baseline-text đã chạy lại với fixture qua cùng graph, không tạo endpoint cho đọc đường dẫn tùy ý. C30 trong mọi run đúng sau đó có `transport=graph_detector_fixture`; 86 ca còn lại đi qua HTTP. Benchmark camera thật với YOLO được xác nhận riêng trong Chromium bằng ảnh bus.jpg.

Đạt một ca nghĩa là intent và toàn bộ ordered commands/parameters khớp expected, response qua nội dung yêu cầu, WAV hợp lệ, mọi command có ACK success và không có error. Với câu hỏi chưa đủ dữ liệu hoặc yêu cầu ngoài contract, clarification/unsupported là kết quả đúng. Vì vậy **13/15 không có nghĩa 13 tác vụ được thực hiện**: chỉ audio 1/10/11 phát commands thành công; 4 phải hỏi lại thay vì bật đèn/quạt, 6/12/15 bị yêu cầu tách lệnh theo schema không cho batch lẫn robot và smart-home, 2 chưa hỗ trợ xoay một vòng.

Scoring ban đầu câu 14 chỉ nhận từ “chưa” + “dữ liệu”, làm response “không có dữ liệu” hoặc “không có cảm biến” bị tính sai dù đúng nghĩa. Đã thêm các cách nói tương đương, áp **cùng rubric cho tất cả baseline/final** qua `scripts/rescore_end_to_end.py`; không đổi expected intent/commands. File raw requests và summary ban đầu được giữ nguyên, file `rescored.json` ghi hash nguồn/rubric. Điểm thô cũ là 7/15 → 13/15; điểm công bằng dùng trong báo cáo này là **8/15 → 13/15**. Không chọn riêng rubric có lợi cho bản mới.

Metric response_contains/response_any vẫn là kiểm tra nội dung bằng cụm từ, không phải đánh giá toàn diện sự đúng thật của mọi câu hội thoại. Đã đọc thủ công các failure và response clip 8. Ví dụ một lượt Messi thêm nhận định về đá phạt góc, tiêu chí keyword không phát hiện được chất lượng chi tiết này; không suy từ điểm 100% reference sang độ chính xác kiến thức tổng quát.

## Kết quả

| Nhóm | Baseline | Sau sửa, 4 threads | Sau sửa, 8 threads |
| --- | ---: | ---: | ---: |
| 57 text, 3 lượt | 171/171 | 171/171 | 171/171 |
| 15 transcript chuẩn, 3 lượt | 30/45 (10/15) | 45/45 (15/15) | 45/45 (15/15) |
| 15 WAV, 3 lượt: đầu ra cuối | 24/45 (8/15) | 39/45 (13/15) | 39/45 (13/15) |
| WAV: intent + commands đúng | 60,0% | 93,3% | 93,3% |
| WAV hợp lệ / ACK đúng khi có commands | 100% / 100% | 100% / 100% | 100% / 100% |
| Lượt gọi LLM / 45 request audio | 18 | 3 | 3 |
| Audio HTTP → WAV sẵn sàng p50 | 5,079 s | 4,887 s | **3,841 s** |
| Audio HTTP → WAV sẵn sàng p95 | 7,708 s | 6,206 s | **5,142 s** |
| Text p50 / p95 | 7,35 / 34,68 ms | 7,20 / 89,74 ms | 6,67 / 74,92 ms |
| Transcript chuẩn p50 / p95 | 32,89 / 2596,18 ms | 7,12 / 1846,12 ms | 6,38 / 1692,97 ms |

Baseline text/transcript dùng baseline-text đã sửa fixture, baseline audio dùng baseline nguyên bản. Text p95 tăng trong run mới dù p50 giữ nguyên; không tuyên bố mọi tuyến đều nhanh hơn. Audio đổi 4 → 8 threads mới giảm p50 **21,4%**, p95 **17,1%**, không đổi transcript nào trên 45 request. Tổng giảm so baseline còn gồm bỏ những lần gọi LLM không cần thiết và preprocessing khác.

Các số đo là tuần tự, model resident, Piper cache hoạt động thực. Câu ACK lặp đã preload nên TTS có thể dưới 1 ms; không áp latency này cho câu mới chưa cache. Median STT đo trong API 8 threads khoảng **3,77 s**, chiếm phần lớn độ trễ. LLM vẫn thêm khoảng 1,6–2,3 s trên câu hội thoại; chưa đạt mục tiêu voice ≤2,5 s. p95 từ 45 lượt trên 15 mẫu nhỏ, không phải 45 người nói độc lập.

Môi trường WSL2 x86-64, 8 physical/16 logical CPU; runtime CPU. Run 4 threads không ép affinity 4 lõi và các run này không áp cgroup cap; không suy ra hiệu năng trên điện thoại hay profile giới hạn CPU. HTTP timing không gồm thu âm, chờ VAD trình duyệt khoảng 650 ms, tải/phát hết giọng hay nạp model. WAV được tải và kiểm tra sau điểm latency để xác nhận đầu ra có thật.

## Kiểm thử giao diện và CLI

Chromium headless thật, desktop 1280 px và mobile 390 px:

- Fake microphone phát `voice_new/1.wav` qua browser AudioContext, VAD, `encodeWav`, API voice; nhận “Coco, tiến lên trước 3cm”, gửi đúng 3 cm, audit pass và ACK success. Đây là stream microphone giả lập, không phải gọi trực tiếp hàm STT từ test.
- Tải WAV, mở và phát hết bằng HTML Audio thành công, thời lượng 1,649 s. Một lượt UI ghi audio → phản hồi **3,63 s**, STT **3,57 s**; chỉ là smoke test một câu, không thay thống kê 45 lượt.
- Nhập text “Tiến 12 cm” cập nhật đúng command/ACK. Nhãn engine hiển thị Turbo + bộ giải mã, API status xác nhận beam 5/LM 0,4/8 threads.
- Mở camera qua UI. Fake-camera JPEG được thay bằng `data/vision/bus.jpg`, chạy actual YOLO ONNX → nhận xe buýt/người → hỏi “Đây là gì?” → response chứa xe buýt, commands rỗng, camera đóng cả server và browser.
- Không pageerror/HTTP error; mobile không tràn ngang. Hình chụp ở `browser/{desktop-voice,desktop-camera,mobile}.png`.
- CLI `main.py --audio .../raw/1.wav --tts ... --report ...` có audit pass, forward 3 cm, ACK và WAV, đúng Turbo/beam/LM hash, dùng mặc định 4 threads.

Kiểm thử dùng microphone/camera giả lập với audio/ảnh có sẵn; chưa xác minh chất lượng microphone/webcam vật lý của Windows hoặc cảm nhận giọng TTS bằng người nghe. VAD microphone chỉ smoke test một câu. **111 tests passed in 1,69 s**, `git diff --check` đạt. Unit tests mới bao gồm không hứa thực hiện lệnh chưa rõ, độ ẩm local, WAV chuẩn bỏ ffmpeg, timing/transcript xuyên async job, thread cap theo affinity và scoring tương đương thiếu cảm biến.

## Lỗi còn lại và hướng cải thiện

1. Audio 4: Whisper vẫn nghe “đèn” thành “điện”, nên workflow yêu cầu nói lại và không bật một phần batch. Đây là chưa hoàn thành yêu cầu, không được tính thành công vì chỉ tránh sai. Cần audio train độc lập với cách phát âm đèn/điện, hoặc xác nhận lại transcript khi acoustic chưa chắc; không thay từ cứng dựa vào expected.
2. Audio 8: Messi thành Missy. Prompt tránh bịa nhân vật phim nhưng chưa trả lời đúng người dùng. Cần thêm dữ liệu tên riêng thực và test độc lập; không dùng regex Missy→Messi.
3. Câu 13 camera→game, câu 5 cầm→gầm vẫn có lỗi transcript dù kết quả hỏi lại phù hợp. **WER không được báo giảm trong lần này**. Audit dựa trên text không thể phát hiện mọi lỗi STT trở thành lệnh hợp lệ.
4. Muốn tăng accuracy ngoài bộ 15 mẫu cần thu thêm giọng người, phòng ồn/khoảng cách microphone và câu nói mới, tách train/dev/test trước khi fine-tune acoustic. Không train và chấm lại duy nhất 15 file này để tuyên bố tăng khả năng tổng quát.
5. STT là nút thắt tốc độ. Trên máy hiện tại chọn 8 threads đã đo; với profile 4 lõi giữ 4 threads. Có thể đánh giá decoder/encoder streaming hoặc acoustic model nhỏ hơn sau, nhưng chỉ chọn khi không làm accuracy giảm; không bật encoder ngắn vì thử nghiệm trước bị lặp từ.

## Artifact và tái chạy

Kết quả tại `evaluation/results/e2e-selected-20261212/`:

- `baseline/`: trước sửa, 261 request; có lỗi fixture C30 đã được ghi nhận.
- `baseline-text/`: trước sửa, 216 text/reference, fixture đúng.
- `final-4threads/`: sau sửa, 261 request hoàn chỉnh.
- `final-8threads/`: run bị ngắt do tiến trình terminal nhận SIGTERM, **không dùng làm kết quả cuối**.
- `final-8threads-service/`: sau sửa, 261 request hoàn chỉnh, nguồn số 8 threads ở trên.
- Mỗi run hoàn chỉnh có `manifest.json`, `requests.json`, `summary.json`, `rescored.json`; `browser/result.json`, hình chụp và `cli.json` là xác nhận bổ sung.

```bash
# UI thủ công; bỏ --stt-threads để dùng default 4
.venv/bin/python scripts/run_simulation.py --stt-threads 8

# Chỉ chạy khi UI sẵn sàng; output phải là thư mục mới
.venv/bin/python scripts/benchmark_end_to_end.py \
  --output evaluation/results/e2e-rerun --repeats 3
.venv/bin/python scripts/rescore_end_to_end.py evaluation/results/e2e-rerun
.venv/bin/python -m pytest -q

# Service transient hiện tại
systemctl --user status coco-simulation-e2e
systemctl --user stop coco-simulation-e2e
```

Browser verification script dùng trong phiên này lưu tại `browser/check_ui.py` bên cạnh result. Expected và scoring chỉ chạy bên ngoài inference. Bộ 15 mẫu đã được xem/tuning ở phiên trước; không phải blind holdout, không đủ để khẳng định accuracy tổng quát 99–100%.
