# Coco — Project Context

> Cập nhật context/âm thanh 2026-12-12: `reports/context-voice-20261212.md`. `ai/conversation_memory.py` dùng SQLite `data/memory/coco.sqlite3` (gitignored), tối đa 200 lượt; facts tên/sở thích từ câu nói rõ, prompt tối đa 4 lượt/~1200 chars. Graph có memory node sau TTS, context đọc trước router; Simulator/CLI dùng DB bền vững, graph test default in-memory. `runtime_messages` chèn native user/assistant history, lọc profile không liên quan khỏi prompt; không phát lại lệnh lịch sử. UI xem/xóa bộ nhớ qua `/api/memory`, `/api/memory/clear`. TTS_STYLE=cartoon mặc định: Piper Việt + ffmpeg rubberband pitch1.28 tempo1.04 formant shifted; cache tính style, launcher warm đúng style; natural vẫn hỗ trợ. `.env`/example có TTS_STYLE/MEMORY_PATH. `simulation/idle_sound.js` sinh murmurs nhỏ 0.22–0.47s mỗi5–12s, UI có toggle/volume; dừng từ VAD, sau wake-only và suốt workflow/TTS/camera, trở lại sau khi TTS phát xong; wake-only không tự rearm theo timeout. Browser autoplay cần gesture. `coco-simulation-e2e.service` đã restart, live vẫn STT Turbo int8 beam5 LM0.4 threads8. 121 tests passed,57/57 command regression với lịch sử tích lũy; Chromium nhớ tên/sở thích qua reload/apprestart, followup hiểu chủ đề, wake-only mute/during-TTS mute/idle return/control/clear pass; mic thật STT trong fake browser+YOLO+cartoon WAV playback pass. Artifact `evaluation/results/context-voice-20261212`, voice sample `output/voice-preview/cartoon.wav` (F0 ước lượng242→311Hz). Không clone giọng trẻ em/nhân vật; chưa đánh giá loa/mic vật lý. Qwen1.7B vẫn có thể sai kiến thức (cá heo có lông trong thử nghiệm) dù hiểu chủ đề; memory không chứng minh factual accuracy. Bộ nhớ chung một robot, không multiuser; không lưu/khôi phục trạng thái firmware sau restart.

> Cập nhật workflow end-to-end 2026-12-12: xem `reports/workflow-e2e-20261212.md`. UI/CLI dùng cùng STT Turbo CT2 int8 + hotwords + beam 5 + LM 0,4; Qwen3-1.7B chỉ fallback hội thoại, Piper TTS, YOLOv8n. Đã sửa lệnh mơ hồ bị LLM hứa thực hiện, thiếu route độ ẩm, câu hỏi “thấy cái gì”, và response camera ghi đè clarification. UI trả full heard_transcript, STT timing và audio_to_response; PCM16/16k được bỏ qua ffmpeg, các format khác chỉ resample như benchmark. Chấm lại mọi baseline với cùng rubric chấp nhận cách nói tương đương thiếu cảm biến: 57 text × 3 đạt 100%, 15 reference text tăng 10/15 → 15/15, 15 WAV tăng 8/15 → 13/15; điểm gồm hỏi lại/từ chối đúng schema, không phải mọi tác vụ đã hoàn thành. STT transcript/WER 4,42% giữ nguyên, lỗi 4 (điện/đèn), 8 (Missy/Messi) chưa sửa. Full 8 threads p50/p95 3,84/5,14 s so với baseline 5,08/7,71 s; 4 threads mới 4,89/6,21 s. Không gồm ghi âm/VAD ~650 ms/phát giọng; model resident, TTS cache. `coco-simulation-e2e.service` đang chạy trên localhost:7860 với 8 threads, không quota/RAM cap; transient, mất sau WSL restart. Default và mẫu service 4 lõi vẫn giữ 4 threads. Chromium thật đã chạy mic giả lập WAV → VAD → STT → ACK → tải/phát TTS, camera fake stream thay bằng ảnh bus.jpg → YOLO thật → response và đóng camera; desktop/mobile không lỗi JS/HTTP/overflow. CLI audio có ACK/WAV. 111 tests passed, diff check đạt. Run 8 threads terminal bị ngắt giữ tại `final-8threads`; run hoàn chỉnh dùng `final-8threads-service`. Các đoạn lịch sử sau đây không phản ánh cập nhật mới này.

> Cập nhật STT 2026-12-12: xem `reports/khang1prompt-final-20261212.md`. Chọn Whisper large-v3-turbo CT2 CPU int8, beam 5 + hotwords + N-best word bigram LM (`config/stt/command-lm.json`, weight 0,4). Đã train LM từ 1.231 câu grammar độc lập; chưa fine-tune trọng số acoustic vì không có train audio riêng. Trên đúng 15 WAV × 3 lượt: canonical mean WER 4,42%, từ khóa khớp 13/15, wake 15/15; 4 threads p50/p95 4,69/4,86 s, 8 threads 3,83/3,98 s trên WSL không cgroup cap. Large-v3 đầy đủ đã tải/verify và đo đủ 15 × 3: WER 7,93%, p50 5,93 s; không chọn. Runtime mặc định giữ 4 threads, `.env` đã dùng decoder mới; service đang chạy cần khởi động lại. Kiểm tra cuối `97 passed in 2.95s`, `git diff --check` đạt; gọi hàm STT thực trên 15 WAV khớp benchmark. Chưa đạt 99–100%, năm câu ngoài tập tuning chưa cải thiện. Các mục lịch sử phía dưới mô tả trạng thái trước cập nhật này.

> Tài liệu bàn giao cho các phiên làm việc tiếp theo trên Codex CLI.
>
> Cập nhật lần cuối: 2026-12-10
> Đường dẫn project: `/home/syxkng/Downloads/Coco`
> Trạng thái Git: repository chưa có commit đầu tiên; các file hiện tại đang là thay đổi/untracked trong working tree.

## 1. Mục tiêu

Coco là robot quản gia AI local, có thể nghe lệnh tiếng Việt, trả lời hội thoại, nhìn khi người dùng yêu cầu, điều khiển robot và điều khiển thiết bị nhà thông minh. Workflow cần chạy offline và có thể chuyển phần lớn logic sang mini-PC được chế từ Samsung Galaxy Z Flip5.

Mục tiêu của harness hiện tại:

- Mô phỏng chu trình `audio/text → Whisper/STT → prompt builder → một lần LLM inference → JSON parse/schema/business validation → dispatcher → firmware giả lập → response/TTS`.
- Bắt buộc mọi response của LLM dùng một JSON schema cố định.
- Không đưa output model trực tiếp xuống firmware.
- Có thể phân biệt lỗi STT, lỗi LLM, lỗi JSON/validation và lỗi firmware.
- Benchmark cùng một bộ 45 câu cho nhiều model/prompt variant.
- Đo JSON validity, business validity, intent accuracy, exact command accuracy, WER, latency p50/p95, tokens/s và tài nguyên.
- Chuẩn bị môi trường Ubuntu ARM64 CPU-only có giới hạn tài nguyên gần điện thoại để benchmark trước khi đo trên Z Flip5 thật.

Các mục tiêu latency hiện chỉ là mục tiêu thử nghiệm, chưa phải kết quả đã đạt:

- LLM cho lệnh đơn: `≤ 1 s`.
- Text-to-JSON end-to-end: `≤ 1,5 s`.
- Audio-to-response: `≤ 2,5 s`.
- Lệnh thông thường: một lần inference; tối đa một retry khi JSON/schema validation thất bại.

Không được dùng benchmark CPU ARM VM để kết luận hiệu năng Snapdragon/Android. Kết luận cuối cùng phải đo trên Z Flip5 thật.

## 2. Kiến trúc hiện tại

### 2.1. Workflow phần mềm

```text
Text hoặc WAV PCM16 mono 16 kHz
        │
        ├── text: dùng transcript trực tiếp
        └── audio: ai/whisper_engine.py → transcript
                         │
                         ▼
                 Input node (giới hạn input)
                         │
                         ▼
                 Context node
                 - mock device state
                 - giờ local Asia/Ho_Chi_Minh
                 - weather unavailable offline
                 - YOLO JSON chỉ đọc khi request có ý định nhìn
                         │
                         ▼
                 Prompt builder
                 - base prompt + module
                 - plain / XML / XML + example
                         │
                         ▼
                 llama.cpp OpenAI-compatible API
                 - JSON Schema constrained output
                 - thinking tắt
                 - SDK retry tắt
                         │
                         ▼
                 JSON parser
                 - reject code fence/trailing text/duplicate keys/NaN
                         │
                         ▼
                 JSON Schema + Pydantic business validator
                         │
                ┌────────┴────────┐
                │                 │
          có commands         không commands
                │                 │
                ▼                 ▼
        Mock dispatcher     Response trực tiếp
                │                 │
                └────────┬────────┘
                         ▼
                       TTS tùy chọn
```

Điểm vào chính: `main.py`.

LangGraph được dùng để quản lý state và routing, không biến mỗi tác vụ thành một agent và không tạo agentic loop cho lệnh đơn.

### 2.2. JSON contract hiện tại

Schema nằm ở [config/coco_schema.json](/home/syxkng/Downloads/Coco/config/coco_schema.json), version `1.0`:

```json
{
  "schema_version": "1.0",
  "intent": "robot_control|smart_home_control|conversation|clarification|unsupported",
  "commands": [],
  "response": "..."
}
```

Command hiện hỗ trợ:

- Robot: `target=robot`, `device=drive`, action `forward`, `backward`, `turn_left`, `turn_right`, `stop`.
- Nhà thông minh: `target=smart_home`; `light`/`fan` dùng `on`/`off`; `door` dùng `open`/`close`.
- Parameters được giới hạn ở `distance_cm`, `angle_deg`, `room`; validator giới hạn movement tối đa 100 cm hoặc 180 độ.
- `robot_control` chỉ chứa command robot; `smart_home_control` chỉ chứa command nhà thông minh.
- `conversation`, `clarification`, `unsupported` luôn có `commands=[]`.

Schema này vẫn là schema benchmark/simulation. Nó chưa phải schema phần cứng cuối cùng vì ngoại vi thực tế chưa được chốt.

### 2.3. Mô phỏng firmware và tuyến giao tiếp

`simulation/mock_firmware.py` giữ state và trả ACK giả lập:

- Robot: `Mini-PC → STM32A`.
- Nhà thông minh: `Mini-PC → ESP32-S3 → ESP32-C3 → STM32B`.

Dispatcher kiểm tra cả batch trước khi có side effect; command không đăng ký trong simulation registry sẽ làm cả batch bị từ chối. Response thành công chỉ được phát sinh sau khi tất cả command nhận ACK thành công.

UART/MQTT thật chưa được bật. [communication/README.md](/home/syxkng/Downloads/Coco/communication/README.md) chỉ mô tả tuyến mô phỏng.

## 3. Những gì đã hoàn thành

### Mã nguồn

- `workflow/state.py`, `workflow/nodes.py`, `workflow/graph.py`: state và graph LangGraph.
- `ai/llama_client.py`: client llama.cpp, JSON Schema request, tắt thinking, tắt SDK retry, thu thập token/timing.
- `ai/prompt_builder.py`: module selection và ba prompt variant.
- `ai/whisper_engine.py`: wrapper Whisper CLI, kiểm tra WAV và đọc file `.txt`.
- `ai/vision.py`: adapter YOLO JSON, giới hạn kích thước/số detection/confidence.
- `ai/tts_engine.py`: TTS offline qua `espeak-ng`.
- `core/parser.py`: parser JSON nghiêm ngặt.
- `core/validator.py`: Draft 2020-12 + Pydantic + business rules.
- `core/dispatcher.py`: revalidate trước dispatch.
- `simulation/mock_firmware.py`: firmware/state/ACK simulation.
- `main.py`: CLI cho text/audio/vision/TTS/report.

### Benchmark và reproducibility

- `evaluation/test_cases.json`: 45 test case baseline cố định, gồm movement, distance/angle, smart-home, multi-command, conversation, state query, vision, clarification và unsupported.
- `evaluation/evaluator.py`: chạy lặp, lưu `manifest.json`, `requests.jsonl`, `summary.json`.
- `evaluation/metrics.py`: percentile, WER và summary metrics.
- `benchmark/run_matrix.py`: benchmark tuần tự, một model resident mỗi lần.
- `benchmark/performance.py`: lấy CPU/RAM của harness và các PID server được truyền vào.
- Model files có revision, size và SHA-256 trong `deploy/models.json`.
- Runtime revision được pin trong `deploy/runtime-lock.json`.

Model ứng viên hiện được khai báo:

- Qwen2.5 3B Instruct Q4_K_M.
- Qwen3 1.7B Q4_K_M từ `ggml-org/Qwen3-1.7B-GGUF`.
- Qwen3 4B Q4_K_M.
- Whisper medium Q5_0.

### Deployment

- [deploy/aws/main.tf](/home/syxkng/Downloads/Coco/deploy/aws/main.tf): Terraform AWS mẫu cho Ubuntu 24.04 ARM64, 4 vCPU, 8 GiB RAM, encrypted 40 GiB disk, SSH chỉ từ một IPv4 `/32`.
- `deploy/cloud-init.yaml`: package bootstrap tối thiểu.
- `scripts/bootstrap_ubuntu.sh`: build CPU-only llama.cpp/whisper.cpp, tạo venv, cài dependencies, hardware/runtime manifest, chạy tests.
- `scripts/deploy_ssh.py`: copy project và bootstrap một VM đã có.
- `scripts/fetch_models.py`: tải và xác minh model theo pin.
- `scripts/serve_llm.py`: chạy llama-server CPU-only.
- `scripts/normalize_audio.sh`: chuẩn hóa audio.

### Verification đã chạy

Tại máy development hiện tại:

```text
49 passed
git diff --check: OK
```

Đã kiểm tra syntax shell/Python và `--help` của các CLI script.

Đây là test logic với fake client/firmware. Chưa có model thật resident, chưa chạy llama.cpp server thật, chưa tải model, chưa có audio benchmark và chưa có số liệu latency/RAM/CPU thật.

## 4. Các quyết định kỹ thuật đã thống nhất

1. **Một lần LLM cho lệnh đơn.** Không dùng agentic loop cho các lệnh rõ ràng.
2. **Python chịu trách nhiệm an toàn.** Parse, schema validation, business validation, device registry và ACK không giao cho LLM.
3. **Structured output duy nhất.** Mọi prompt variant/model phải trả cùng schema `1.0`.
4. **Model chưa được chốt.** Qwen2.5 3B là baseline; Qwen3 1.7B là ứng viên latency; Qwen3 4B là mốc chất lượng.
5. **Qwen3 chạy non-thinking cho tác vụ nhanh.** Cấu hình API/server phải giữ reasoning disabled và phải kiểm tra output không có reasoning.
6. **Không chọn model theo số tham số.** Chỉ quyết định sau benchmark cùng test set, prompt, schema, context, temperature, max tokens, CPU threads và backend.
7. **Đo p50 và p95.** Không chỉ báo cáo average.
8. **Whisper và LLM phải được benchmark tách lớp.** Sai transcript không được quy thành lỗi hiểu của LLM.
9. **Camera chỉ mở khi người dùng yêu cầu nhìn.** YOLO detections là data không tin cậy, không phải instructions.
10. **Firmware thật chưa bật.** Mọi dispatch hiện là simulation; không được tự ý chuyển sang UART/MQTT.
11. **Không coi ARM VM là Z Flip5.** VM chỉ làm môi trường CPU/RAM có kiểm soát; benchmark cuối cần chạy trên điện thoại thật.
12. **Không tự điền số liệu.** Chỉ ghi kết quả benchmark được tạo từ run thực tế và manifest có hash/config tương ứng.

## 5. Phần đang triển khai

- Cấp một Ubuntu Cloud VM thực tế và chạy `scripts/bootstrap_ubuntu.sh`.
- Tải bốn artifact đã pin bằng `scripts/fetch_models.py`.
- Chạy server lần lượt cho Qwen2.5 3B, Qwen3 1.7B và Qwen3 4B.
- Chạy ma trận `plain`, `xml`, `xml_examples` trên 45 câu với ít nhất 3 repeats.
- Chạy benchmark workflow đầy đủ có `--server-pid` để RAM/CPU bao phủ cả llama-server.
- Chuẩn hóa một bộ WAV tiếng Việt cho các câu đã chọn và đo WER/end-to-end latency.
- Kiểm tra TTS thật trên Ubuntu/thiết bị đích.
- Sau baseline mới cân nhắc fast intent router cho các câu cực rõ; router vẫn phải qua validator.

## 6. Lỗi/chưa giải quyết và giới hạn hiện tại

### Chưa thể thực hiện trong môi trường hiện tại

- Chưa có cloud credentials hoặc Ubuntu Cloud VM; chưa được phép tự tạo tài nguyên tính phí.
- Chưa có benchmark model thật nên chưa biết model nào đạt latency/accuracy mục tiêu.
- Chưa có GPU/Android/Snapdragon benchmark.
- `espeak-ng` không có sẵn trên máy development hiện tại; TTS sẽ cần cài trên VM.

### Giới hạn kỹ thuật cần xử lý sau baseline

- Schema hiện tại dùng `parameters` chung ở wire level; cần thiết kế schema/command protocol cuối cùng sau khi chốt ngoại vi, device IDs và firmware protocol.
- Chưa có adapter YOLO runtime thật; hiện chỉ nhận normalized JSON từ file.
- Chưa có UART framing, checksum, ACK timeout, idempotency hoặc MQTT topic contract thật.
- Chưa có InfluxDB writer, Node-RED integration, weather/time API online hoặc database persistence thật.
- Chưa có recorder/microphone pipeline; chỉ hỗ trợ prerecorded WAV.
- `main.py` yêu cầu llama-server đang chạy sẵn; chưa có process supervisor cho production.
- Resource sampling có thể đếm shared RSS trùng giữa process; cần giữ cách tính nhất quán giữa các model và ghi rõ trong report.
- Không nên coi response text của model là xác nhận thành công; workflow đã override response sau ACK, nhưng schema/prompt cuối vẫn cần thống nhất wording.
- Cần kiểm tra lại compatibility của llama.cpp revision mới khi build trên Ubuntu ARM64; nếu CLI/API thay đổi phải pin revision mới có kiểm chứng, không sửa âm thầm.

## 7. Công việc tiếp theo đề xuất

### M0 — VM và runtime

1. Chọn tài khoản cloud và region; kiểm tra chi phí trước khi tạo.
2. Cập nhật `ssh_cidr` thành IP hiện tại `/32`.
3. Chạy Terraform, SSH vào target và chạy `scripts/deploy_ssh.py`.
4. Kiểm tra `logs/hardware.json`, `deploy/runtime-manifest.json`, test và disk còn trống.

### M1 — Model server

1. Tải model qua `scripts/fetch_models.py --all`.
2. Chạy từng model với cùng `--threads 4`, `--context 2048`, `--ngl 0`, một slot.
3. Gửi một request smoke test với structured output.
4. Kiểm tra model không sinh thinking/reasoning và finish reason không bị truncate.

### M2 — Benchmark

1. Chạy `benchmark.run_matrix` cho 3 repeats trước; tăng repeats nếu cần độ tin cậy.
2. Kiểm tra từng `manifest.json` có đúng model revision, schema/prompt/test hash và server PID.
3. So sánh trước hết exact command accuracy và unsupported rejection, sau đó mới latency/RAM.
4. Không thay expected output trong test set để cải thiện điểm.

### M3 — Audio/vision/TTS

1. Tạo bộ WAV cùng sample rate/độ dài, đo WER riêng.
2. Chỉ sau khi text workflow ổn định mới chạy audio-to-response.
3. Thay file YOLO mock bằng adapter runtime thật, giữ schema detections và giới hạn untrusted data.
4. Xác minh WAV TTS và thời điểm bắt đầu phát.

### M4 — Hardware contract

1. Chốt device registry và command IDs với STM32A/STM32B/ESP32-S3/ESP32-C3.
2. Thiết kế UART framing/checksum/ACK/retry/idempotency.
3. Thiết kế MQTT topics và timeout khi Wi-Fi mất.
4. Viết integration tests trước khi bật bất kỳ transport thật nào.

### M5 — Z Flip5

1. Build llama.cpp/whisper.cpp ARM64 trên thiết bị thật.
2. Đo RAM, nhiệt, nguồn, throttling và audio latency.
3. Port đường dẫn/runtime; giữ nguyên validator và business rules.
4. Chỉ thay execution adapter sau khi có approval và protocol đã chốt.

## 8. Codex CLI không được tự ý thay đổi

Các quy tắc dưới đây là ràng buộc của project, không phải gợi ý:

- Không tự ý đổi tên Coco, kiến trúc phần cứng, tuyến giao tiếp hoặc mục tiêu hệ thống trong `info.md`.
- Không tự ý sửa `AGENTS.md` hoặc `project_context.md` để che giấu trạng thái, test failure hay quyết định trước đó.
- Không tự ý thay `schema_version`, enum, giới hạn tham số, validation rule hoặc đường dispatch trong [config/coco_schema.json](/home/syxkng/Downloads/Coco/config/coco_schema.json), `core/validator.py`, `core/dispatcher.py`.
- Không tự ý đổi expected output, xóa test case, giảm số repeats hoặc nới metric để model có điểm tốt hơn.
- Không tự ý chọn model cuối cùng, đổi quantization, đổi context/threads/backend hoặc thay pinned revision mà không ghi lý do và cập nhật manifest.
- Không tự ý biến `EXECUTION_MODE=simulation` thành UART/MQTT/physical mode. Không gửi dữ liệu tới phần cứng, broker, Node-RED hay cloud service.
- Không tự ý mở camera liên tục; chỉ nạp detections khi transcript có explicit vision request.
- Không tự ý thêm agentic loop hoặc nhiều inference cho lệnh đơn. Retry tối đa một lần và chỉ cho lỗi validation được xác định là recoverable.
- Không tự ý coi model output là ACK hay tuyên bố hardware đã thành công.
- Không tự ý chạy `terraform apply`, tạo/xóa VM, tải model lớn, gửi SSH tới máy lạ, upload dữ liệu hoặc tạo chi phí cloud. Khi đã có target/credentials và authorization rõ ràng, vẫn phải ghi lại command/config trong manifest.
- Không commit, push, reset, clean hoặc xóa artifact/log/result/model nếu người dùng chưa yêu cầu trực tiếp.
- Không commit `.env`, private key, Terraform state, credentials, model files hoặc audio cá nhân.
- Không thay đổi `requirements-lock.txt`, runtime pins, SHA-256 model hoặc `deploy/aws/main.tf` chỉ để làm build pass; phải kiểm tra nguyên nhân và ghi quyết định.
- Không sửa prompt/test/schema cùng lúc rồi kết luận nguyên nhân cải thiện latency/accuracy. Mỗi benchmark comparison chỉ thay đổi một biến.
- Sau mỗi thay đổi workflow/validator/schema/benchmark, phải chạy `.venv/bin/python -m pytest -q` và ghi kết quả thực tế vào cập nhật bàn giao.
- Nếu yêu cầu mới mâu thuẫn với các quyết định ở mục 4 hoặc ràng buộc mục này, dừng ở mức phân tích và hỏi người dùng trước khi sửa mã.

## 9. Lệnh nhanh cho phiên Codex CLI tiếp theo

```bash
cd /home/syxkng/Downloads/Coco

# Kiểm tra trạng thái và test
git status --short
.venv/bin/python -m pytest -q

# Đọc ngữ cảnh trước khi sửa
sed -n '1,260p' project_context.md
sed -n '1,220p' info.md

# Bootstrap VM đã có
.venv/bin/python scripts/deploy_ssh.py ubuntu@VM_IP --identity ~/.ssh/id_ed25519

# Tải artifact đã pin trên VM
.venv/bin/python scripts/fetch_models.py --all

# Chạy benchmark matrix trên VM
.venv/bin/python -m benchmark.run_matrix --repeats 3 \
  --prompts plain xml xml_examples --workflow
```

Khi cập nhật project, hãy sửa mục trạng thái tương ứng trong file này, ghi ngày cập nhật và không ghi số liệu nếu chưa có artifact benchmark thực tế.
