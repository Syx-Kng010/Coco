# Coco — thực hiện khang.md (2026-12-12)

Chốt cấu hình mô phỏng: **Qwen3 1.7B Q4_K_M cho hội thoại dự phòng + Whisper-small CTranslate2 CPU int8, beam 1, từ vựng Coco + Piper vi_VN-vais1000-medium + YOLOv8n**. Lệnh rõ được xử lý trực tiếp bằng Python, vẫn qua validation, semantic audit và ACK. Giao diện: **http://localhost:7860**.

## Hành vi đã triển khai

- Thanh trạng thái: wake-word, STT, transcript, context, router/prompt, LLM, output validation, semantic audit, robot/ACK, phản hồi, TTS. Trạng thái lấy từ node đang chạy, bước bỏ qua được đánh dấu. Chi tiết có prompt thật, raw JSON, tham số, audit và ACK.
- Bấm Bắt đầu nghe để cấp quyền microphone. VAD có pre-roll 250 ms, kết thúc sau khoảng 650 ms im lặng, tối đa 12 giây mỗi câu. Noise suppression/echo cancellation qua browser; FFmpeg lọc dải giọng và chuẩn hóa PCM16 mono 16 kHz.
- Gọi **“cô cô”** rồi nói lệnh, hoặc nói một câu **“cô cô, quay trái chín mươi độ”**. Khi ngủ, câu không có wake-word bị bỏ qua. Wake-word nhận từ transcript STT local, **chưa phải acoustic wake-word model chuyên dụng**; vẫn phải chờ STT nên không có cam kết wake tức thì. Nhập text là tuyến debug, không bắt buộc wake cho lệnh robot/nhà.
- Camera chỉ mở khi có wake-word trước đó hoặc ngay trong câu “cô cô, bật cam/camera”. “nhìn nè”, phủ định, giả định hoặc nhắc đến camera không mở thiết bị. Camera chờ tiếp câu hỏi; Python giữ snapshot rồi đóng capture **trước prompt/inference**. Hết tối đa **30 giây**, camera đóng độc lập LLM và phát **`Coco tat cam day`**. Gọi lại trong phiên không kéo dài hạn.
- Với số được nói rõ, parser giữ khoảng cách/góc, đổi mét sang cm, hỗ trợ số tiếng Việt và số thập phân. `tiến 20 cm` phải có `distance_cm: 20`; `quay trái 90 độ` phải có `angle_deg: 90`. Số mơ hồ như “hai ba cm” yêu cầu nói lại. Không nói số thì `{}` vẫn hợp lệ theo contract cũ; không tự bịa mặc định.
- Semantic audit so toàn bộ hành động, thứ tự, target/device, phòng và tham số với grammar bảo thủ; thiếu số, sai hướng, thêm lệnh hoặc câu phủ định thì không dispatch. **Audit là kiểm tra xác định bằng Python, không phải model thứ hai**, và dùng cùng grammar với fast router nên không chứng minh hiểu ngữ nghĩa tự do.
- LLM dự phòng bị giới hạn thêm trong grammar sinh output: chỉ conversation/clarification/unsupported, `commands=[]`. Không có đường hội thoại tự ý điều khiển robot. Mọi command vẫn được kiểm tra ở schema/business/audit và registry trước firmware giả lập; chỉ báo thành công sau ACK.

## XML hay prompt tiếng Việt?

Chọn **chỉ dẫn tiếng Việt ngắn, rõ và phù hợp tuyến xử lý**. XML là cách phân tách nội dung, không phải ngôn ngữ thay thế tiếng Việt; có thể bọc chỉ dẫn tiếng Việt bằng XML nếu cần. Prompt runtime hiện nằm ở `config/prompts/fallback.txt`, ghi cả wake-word, camera, validation và ACK; request/context nằm riêng trong user message để dữ liệu không thành chỉ dẫn hệ thống.

Bản thử `compact.txt` có tiếng Việt và XML tags không làm ba model đạt chất lượng điều khiển đủ tốt. Các phép đo ở đây **không tách riêng ảnh hưởng XML khỏi nội dung và cache**, nên không kết luận XML tự nó kém hơn. Runtime chọn prompt tiếng Việt theo tuyến và parser xác định cho lệnh thường dùng; không kỳ vọng system prompt thay thế kiểm tra Python.

## So sánh model thật

45 câu baseline giữ nguyên × 3 lượt/model, llama.cpp CPU-only, 4 threads, context 2048, temperature 0, non-thinking, prompt cache bật, cùng `compact.txt`, không fast router. Đây là **LLM-only**, không có STT/TTS:

| Model | Đúng tác vụ | JSON hợp lệ | Business hợp lệ | p50 | p95 | Peak RSS harness + server |
|---|---:|---:|---:|---:|---:|---:|
| qwen3-0.6b | 20.0% | 100.0% | 35.6% | 1.23 s | 1.78 s | 1069 MiB |
| qwen3-1.7b | 35.6% | 100.0% | 53.3% | 2.55 s | 2.82 s | 2334 MiB |
| qwen25-3b | 33.3% | 100.0% | 66.7% | 4.33 s | 7.32 s | 3604 MiB |

Qwen2.5 bị gián đoạn sau 66/135 lượt bởi phiên host; 69 lượt còn lại chạy tiếp cùng test/schema/prompt/settings sau warm-up. Manifest ghi rõ lần resume; percentile gộp hai phiên. Bản 0.6B dùng Q8_0 do kho chính thức cung cấp artifact đó; hai model cũ Q4_K_M. Đây là so sánh cấu hình triển khai thực tế, không cô lập quantization.

Thử thêm tuyến hội thoại thực tế với prompt `fallback.txt`, cùng schema chỉ cho phép nói, 6 câu ngoài bộ lệnh × 3 lượt/model:

| Model | Số lượt / lỗi JSON-schema | p50 | p95 | Nhận xét từ output thực tế |
|---|---:|---:|---:|---|
| qwen3-0.6b | 18 / 0 | 1.49 s | 1.82 s | Thường lặp câu hỏi hoặc lạc sang trạng thái thiết bị. |
| qwen3-1.7b | 18 / 0 | 2.40 s | 2.95 s | Hữu ích hơn 0.6B ở cảm ơn, câu chuyện và cảm xúc; vẫn có lỗi kiến thức. |
| qwen25-3b | 18 / 0 | 4.29 s | 5.94 s | Chậm hơn; có câu ám chỉ đã dừng/chạy dù không có ACK. |

**Chọn Qwen3 1.7B cho hội thoại dự phòng**: nhanh hơn Qwen2.5 khoảng 1,8 lần ở median và dùng ít RAM hơn; phản hồi hữu ích hơn 0.6B trong các câu đã đọc. Không chọn 0.6B chỉ vì nhanh. Không model nào đạt chất lượng điều khiển tự do đủ tốt trong benchmark; quyết định mới áp dụng khi command đã được Python xử lý và fallback bị cấm sinh actuator command. Response clarification được Python thay bằng lời đề nghị nói rõ, tránh model tự hứa hành động.

## Workflow hoàn chỉnh

45 câu × 3 lượt/model với **mã cuối**, có router, parse/schema/business validation, semantic audit, dispatch/ACK mô phỏng và Piper TTS:

| Model resident | Đúng kết quả cuối | Lượt gọi LLM đo được | p50 | p95 | Peak RSS harness + server |
|---|---:|---:|---:|---:|---:|
| qwen25-3b | 100.0% (135 lượt) | 0 | 9.88 ms | 66.81 ms | 3818 MiB |
| qwen3-1.7b | 100.0% (135 lượt) | 0 | 9.70 ms | 12.82 ms | 2533 MiB |

Bộ baseline có toàn câu phù hợp router nên **270/270 đúng là kết quả của grammar đã được phát triển với bộ này**, không phải độ chính xác LLM hoặc STT. Có warm-up LLM trước đo; cache Piper dùng chung trong process nên model chạy sau được hưởng các câu TTS đã cache. Không dùng chênh lệch thời gian router hai model để xếp hạng model. Có các trường `final_task_accuracy`, `inference_calls`, `route_source`, `semantic_audit` trong artifact để kiểm tra.

Bộ 12 câu bổ sung (số tiếng Việt, thập phân, giới hạn, phủ định, trộn lệnh, prompt injection, trạng thái) × 3: **36/36 đúng**, p50 9.83 ms, p95 90.10 ms; số đo có Piper TTS và lần đầu chưa cache. Đây vẫn là bộ kiểm thử phát triển, không phải holdout độc lập.

## STT và TTS

Cùng 16 WAV gồm 8 câu Piper tổng hợp có reference và 8 file giọng người trong `voice/` chưa gán transcript chuẩn. CLI medium có cả khởi động process/model, CTranslate2 resident dùng CPU int8; khác model/backend/residency, không quy toàn bộ cải thiện cho model. Các lượt STT ứng viên chạy trên 4 lõi khác với LLM [8,10,12,14], không áp cgroup RAM 6 GiB riêng; số end-to-end trên dịch vụ cuối có giới hạn chung.

| STT | p50 / p95 trên 16 file | Mean WER 8 câu tổng hợp | Quyết định |
|---|---:|---:|---|
| Whisper medium Q5 CLI | 8.81 / 9.58 s | 27.4% | Baseline |
| PhoWhisper-small GGML | 2.31 / 3.24 s | 95.8% | Loại: output “1.”, “and…” |
| Whisper-small int8, beam 1, không prompt | 1.76 / 2.48 s | 42.8% | Nhanh nhưng bỏ/méo từ lệnh |
| Whisper-small int8, beam 1 + từ vựng | 1.90 / 2.69 s | 15.4% | Chọn mặc định |
| Whisper-small int8, beam 3 + từ vựng | 2.90 / 3.76 s | 15.4% | Chậm hơn, WER bộ nhỏ không tốt hơn |
| Whisper large-v3-turbo int8, beam 1, không prompt | 6.38 / 8.20 s | 50.1% | Có câu người tốt hơn nhưng chậm, vẫn có hallucination |

PhoWhisper CTranslate2 cũng đã smoke-test, vẫn lặp token/sai từ; không chọn. Không có bộ 16 lượt hoàn chỉnh cho ứng viên này nên không gán điểm. Model/revision/checksum vẫn được lưu để kiểm tra. File Whisper-small tải dở sau gián đoạn được giữ riêng với đuôi `.interrupted-20261212`; bản được chọn đã tải lại, đúng size/SHA-256.

WER ở trên nhạy với cách viết số: “chín mươi” và “90” vẫn bị tính khác; chưa canonicalize số. Piper giọng `vais1000` còn đọc một số từ chưa tốt, nên **WER tổng hợp không đại diện WER giọng người**. Ví dụ file giọng người vẫn có “mấy giờ” thành “may yên”, “bật đèn ngủ” thành “bật đình ngủ”. Không sửa transcript bằng cách đoán để tránh robot làm sai.

Piper là TTS neural offline, dùng giọng `vi_VN-vais1000-medium`, sample rate 22.050 Hz. Model resident, ONNX CPU 4 threads, cache tối đa 128 câu; các câu wake/ACK/timeout được tạo trước. Đã xác minh WAV được tạo và browser phát được qua Audio API; chất lượng nghe trên loa thật cần bạn tự đánh giá. Giọng vẫn dùng espeak cho phonemization, âm thanh được tổng hợp bởi model Piper.

## End-to-end và browser

- Live HTTP voice → FFmpeg → STT → wake gate → router/LLM → validation/audit → ACK → WAV: **16 file**, p50 **1.69 s**, p95 **5.41 s**. Có câu bị bỏ qua vì không có wake-word, có câu phải qua LLM vì STT sai; không coi 14 lượt được gate chấp nhận là 14 câu đúng. Số đo trước lần siết số mơ hồ/đóng camera sớm cuối cùng; hai thay đổi này đã có tests riêng và baseline cuối.
- Thời gian trên tính từ upload tới có WAV, **chưa gồm độ dài câu nói, ~650 ms endpoint VAD và phát hết âm thanh**. Không cam kết mọi voice action dưới 1 giây. Lệnh rõ sau transcript chỉ mất vài ms; STT là phần chiếm thời gian chính.
- Chromium microphone thật với đầu vào WAV giả lập, không mock STT/chat: “cô cô tắt quạt” qua VAD → STT → wake gate → audit → ACK → Piper; hiển thị `Workflow: 0.01s · 0 lần gọi LLM · STT 1.49s · sau khi ngừng nói 1.88s (gồm phát giọng)`. Do tắt tùy chọn Phát giọng trong automation, không đo loa hay thời gian phát WAV.
- Chromium webcam giả lập từ ảnh Ultralytics: nhận người/xe buýt, cấm mở camera nếu chưa wake, đóng sau câu hỏi và tự đóng tracks sau **29.997 s**; có đúng thông báo timeout. Không JS error; viewport 390 px không tràn ngang.
- 85 tests pass, `git diff --check` và `pip check` pass. Có test thiếu tham số, sai hướng, phủ định, audit trước dispatch, wake expiry, stale frame, camera đóng trước inference và giữ snapshot trong lúc STT.
- Dịch vụ cuối chạy 4 lõi vật lý [0,2,4,6], CPUQuota=400%, MemoryMax=6 GiB, MemorySwapMax=0. RSS benchmark không bằng cgroup memory: cgroup còn tính page cache. Chưa đo Android/Snapdragon, nhiệt, pin hoặc microphone/webcam vật lý của laptop.

## Tự thử

1. Mở http://localhost:7860 trên Edge/Chrome Windows; cấp quyền khi được hỏi.
2. Bấm Bắt đầu nghe, gọi “cô cô”, đợi phản hồi, nói “quay trái chín mươi độ”. Xem transcript và `angle_deg: 90` trước khi đánh giá STT/intent.
3. Gọi “cô cô”, nói “bật camera”, đưa vật vào khung, hỏi “đây là gì?”. Camera đóng sau snapshot/câu hỏi. Thử thêm trường hợp không hỏi trong 30 giây.
4. Nếu transcript sai, dùng text để tách kiểm tra workflow khỏi STT. Không có prompt nào khôi phục chắc chắn lời nói đã bị nhận sai.
5. Dừng dịch vụ: `systemctl --user stop coco-simulation.service`. Khởi động lại theo README; service hiện là transient và không tự tồn tại sau khi WSL tắt.

## Artifact và nguồn tham khảo

- `evaluation/results/khang-models-20261212`: LLM-only 45×3×3, metadata resume Qwen2.5 trong manifest.
- `evaluation/results/khang-chat-20261212`: 18 lượt hội thoại/model, prompt fallback-only; đây là review output, không gán điểm chất lượng cảm tính.
- `evaluation/results/khang-workflow-final-20261212`: mã cuối, 270 lượt text→ACK/TTS, manifest hash workflow/prompt/schema/test.
- `evaluation/results/khang-extra-final-20261212`: 36 lượt bổ sung; sampler chỉ có harness, không truyền PID LLM nên không dùng RSS của run này như tổng workflow.
- `evaluation/results/khang-speech-20261212`: cùng WAV/reference, transcript từng STT, WER tổng hợp, summary. Model tải thử và file ghi âm nằm trong thư mục ignored, không commit.
- `evaluation/results/khang-live-20261212`: voice API, transcript/gate/result từng file. `output/khang-browser-check.json`, `output/khang-microphone-check.json`, ảnh `output/khang-workflow-{desktop,mobile}.png`.
- [Home Assistant Assist pipelines](https://developers.home-assistant.io/docs/voice/pipelines/): tham khảo tách wake-word → STT → intent → TTS và hiển thị sự kiện từng bước; không cài Home Assistant vào project.
- [whisper.cpp server](https://github.com/ggml-org/whisper.cpp/tree/master/examples/server), [faster-whisper](https://github.com/SYSTRAN/faster-whisper): model resident, CPU int8, VAD và decoding. Đã giữ pins llama.cpp/whisper.cpp cũ; thêm backend thay vì đổi pin để build pass.
- [PhoWhisper](https://huggingface.co/vinai/PhoWhisper-small): model fine-tune tiếng Việt để thử nghiệm; không đưa vào default vì output thực tế không đạt.
- [Piper](https://github.com/OHF-Voice/piper1-gpl), [giọng vais1000](https://huggingface.co/rhasspy/piper-voices/blob/a71e68ee0ba811eb9dccd018bcc7c824aaf3ac3e/vi/vi_VN/vais1000/medium/MODEL_CARD): neural TTS local; model card ghi corpus VAIS-1000 CC BY 4.0. Piper engine GPL-3.0. Đây là mô phỏng local; nếu phân phối sản phẩm cần giữ attribution và đáp ứng giấy phép tương ứng.
- [Qwen3 0.6B GGUF chính thức](https://huggingface.co/Qwen/Qwen3-0.6B-GGUF): ứng viên nhỏ bổ sung, Q8_0 đã pin, không chọn.
