# Coco local workflow harness

Đây là harness mô phỏng workflow offline của Coco: voice/text → wake-word/STT khi dùng microphone → context → router trực tiếp hoặc prompt/LLM → parse/schema/business validation → semantic audit → firmware giả lập/ACK → phản hồi/TTS.

Mã nguồn không tự điều khiển phần cứng. Mọi command phải khớp `config/coco_schema.json`, qua `core/validator.py`, rồi mới đi tới `simulation/mock_firmware.py`. Firmware giả lập trả ACK và cập nhật state; phản hồi thành công chỉ được tạo sau ACK.

## Bộ nhớ và âm thanh của Coco

Coco lưu bộ nhớ local tại **`data/memory/coco.sqlite3`** (SQLite, được gitignore). Lưu tối đa 200 lượt gần nhất, giữ thông tin người dùng đã nói rõ như tên/sở thích; mỗi prompt chỉ nhận tối đa 4 lượt trong ngân sách khoảng 1.200 ký tự. Ví dụ nói `Tôi tên là An`, `Tôi thích màu xanh`, sau đó hỏi `Tôi tên gì?`, `Tôi thích gì?`; dữ liệu vẫn còn sau tải lại trang hoặc restart service. Lịch sử gần đây cũng được đưa vào chat messages để nối tiếp chủ đề. Thông tin cá nhân không liên quan được lọc khỏi prompt để hạn chế làm sai chủ đề mới.

Trong UI, phần **Bộ nhớ của Coco** hiển thị số lượt/thông tin và nút **Xóa bộ nhớ**. Đây là bộ nhớ chung của một robot local, dùng chung giữa các tab và CLI, chưa tách nhiều người dùng. Tên/sở thích được trích bằng mẫu câu rõ; không tự tạo profile từ phỏng đoán LLM. Lịch sử không cấp quyền phát lại lệnh; trạng thái thiết bị vẫn lấy từ firmware hiện tại. Dùng `MEMORY_PATH` để đổi vị trí, hoặc `:memory:` để chạy phiên không ghi disk.

TTS mặc định **`TTS_STYLE=cartoon`**: giọng Việt Piper đã pin + hiệu ứng pitch/formant ×1,28, tempo ×1,04 bằng FFmpeg rubberband, đọc offline. Đây là hiệu ứng giọng hoạt hình, không phải clone nhân vật hay checkpoint huấn luyện từ giọng trẻ em. Đặt `TTS_STYLE=natural` nếu muốn giọng gốc. Có mẫu nghe ở `output/voice-preview/cartoon.wav`. Cache TTS phân biệt cả style, nên không dùng nhầm audio cũ.

UI phát tiếng robot “rè rè” nhỏ, dài khoảng 0,22–0,47 giây mỗi 5–12 giây khi nghỉ. Âm thanh dừng ngay từ khi VAD bắt đầu thu câu nói, không phát trong STT, sau wake-word, khi chờ lệnh, đang xử lý, chờ camera hoặc đang phát TTS. Chỉ trở lại sau workflow và phát giọng hoàn tất; wake-only không tự bật lại theo timeout. Có checkbox và thanh âm lượng riêng; tab ẩn sẽ im lặng. Trình duyệt có thể cần một lần chạm/nhấn phím để cho phát âm thanh. Chi tiết thiết kế/kiểm chứng và giới hạn: **[reports/context-voice-20261212.md](reports/context-voice-20261212.md)**.

## Termux trên Galaxy Z Flip5

Runtime Android dùng `llama-server` của Termux và Python 3.12 trong Ubuntu ARM64 qua `proot-distro` vì CTranslate2/Piper không có wheel cho Python Android trực tiếp. Từ thư mục repo:

```sh
pkg install -y proot-distro llama-cpp
proot-distro install ubuntu:24.04
proot-distro login ubuntu -- bash -c 'apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends python3 python3-venv python3-pip ffmpeg espeak-ng libgomp1 libsndfile1 git ca-certificates'
proot-distro login ubuntu -w "$PWD" -- /usr/bin/python3 -m venv "$PWD/.venv-termux"
proot-distro login ubuntu -w "$PWD" -e PATH=/usr/bin:/bin -- "$PWD/.venv-termux/bin/python" -m pip install -r requirements-simulation.txt
python scripts/fetch_models.py qwen3-0.6b whisper-small-config-json whisper-small-model-bin whisper-small-tokenizer-json whisper-small-vocabulary-txt piper-vi piper-vi-config yolov8n
sh scripts/run_termux.sh --stt-threads 4
```

Launcher dùng Qwen3 0.6B, Whisper small int8, Piper giọng tự nhiên, YOLOv8n và router cục bộ; chỉ gửi lệnh tới firmware mô phỏng. Khi dịch vụ sẵn sàng ở `http://127.0.0.1:7860`, mở terminal khác để đo 15 WAV và transcript chuẩn:

```sh
proot-distro login ubuntu -w "$PWD" -e PATH=/usr/bin:/bin -- "$PWD/.venv-termux/bin/python" scripts/benchmark_end_to_end.py --voice-only --reset-memory --output evaluation/results/termux-rerun --repeats 3
```

`--reset-memory` chỉ dùng với dịch vụ benchmark riêng vì xóa bộ nhớ hội thoại trước mỗi ca. Báo cáo và artifact đo trên điện thoại: [reports/termux-e2e-20261213.md](reports/termux-e2e-20261213.md).

## WSL trên Windows (cập nhật 2026-12-12)

Bootstrap: `bash scripts/bootstrap_wsl.sh`. Runtime CPU-only được pin revision; model trong `deploy/models.json` có revision, kích thước và SHA-256. `requirements-simulation.txt` dùng cho WSL/Python 3.14; manifest môi trường thực tế ở `deploy/runtime-manifest.json`, `logs/requirements-wsl.txt`.

Cấu hình mặc định trong `.env.example`:

- **Qwen3 1.7B Q4_K_M**: hội thoại dự phòng, non-thinking, prompt cache. Command rõ được xử lý trực tiếp bằng Python; LLM dự phòng không được sinh command điều khiển.
- **Whisper large-v3-turbo / CTranslate2 CPU int8**, model resident, 4 threads, beam 5, hotwords và N-best rescoring bằng word language model đã huấn luyện. Chỉ chọn giữa các transcript Whisper sinh ra; giữ số, đơn vị, hướng và phủ định của phương án acoustic đầu tiên.
- **Piper `vi_VN-vais1000-medium`** local, model resident, cache câu lặp; vẫn giữ espeak làm backend tùy chọn.
- **YOLOv8n ONNX** CPU, chỉ xử lý khung hình trong phiên camera đã được mở.

Profile: 4 physical cores, context 2048, GPU off. Cgroup giới hạn **tổng workflow và mọi process con: RAM 6 GiB, swap 0, CPU quota 400%**. Đây là giới hạn tài nguyên trên Ryzen x86-64; không giả lập Snapdragon/ARM, Android scheduler hoặc nhiệt độ Z Flip5.

Chạy dịch vụ tạm thời (dừng bằng `systemctl --user stop coco-simulation.service`):

```bash
systemd-run --user --unit=coco-simulation --working-directory="$PWD" \
  -p MemoryMax=6G -p MemorySwapMax=0 -p CPUQuota=400% \
  -p Restart=on-failure -p RestartSec=3 \
  .venv/bin/python scripts/phone_profile.py .venv/bin/python scripts/run_simulation.py
```

Mở **http://localhost:7860** trên Chrome/Edge Windows, cho phép microphone/webcam. Không cần USB passthrough vào WSL. Dịch vụ tạm thời cần khởi động lại sau khi WSL tắt; mẫu user service có sẵn ở `deploy/coco-simulation.service` (điều chỉnh đường dẫn nếu cần).

1. Microphone **tự bật khi mở trang** và liên tục chờ **“cô cô”** sau mỗi lệnh. Cho phép truy cập microphone khi trình duyệt hỏi; nếu hiện yêu cầu chạm vào trang, chạm hoặc nhấn phím bất kỳ để bắt đầu nghe. Gọi **“cô cô”**, đợi phản hồi rồi nói lệnh; hoặc nói trong một câu **“cô cô, quay trái chín mươi độ”**. VAD tự ngắt sau khoảng 650 ms im lặng, tối đa 12 giây mỗi câu. Nút **Dừng nghe** đóng microphone; **Bắt đầu nghe** bật lại khi cần.
2. Wake-word được nhận trên transcript STT local, chưa phải acoustic keyword spotter chuyên dụng; không cần model/cloud wake-word. Khi ngủ, âm thanh không có wake-word bị bỏ qua. Camera còn mở thì nhận tiếp câu hỏi không cần gọi lại.
3. Muốn camera: **“cô cô, bật cam”** hoặc gọi “cô cô”, đợi, rồi nói “bật camera”. Đưa vật vào hình, hỏi **“đây là gì?”**. Python chụp snapshot detections và đóng camera trước inference; hết **30 giây** cũng tự tắt và thông báo **`Coco tat cam day`**. Gọi lại trong cùng phiên không gia hạn. `tắt camera` dừng sớm.
4. Thanh tiến trình thể hiện wake-word, STT, ngữ cảnh, router/prompt, LLM, output validation, semantic audit, ACK, phản hồi và TTS. Bước không cần chạy được đánh dấu bỏ qua. Mở phần chi tiết để xem prompt thực tế, JSON, tham số và thời gian từng node.
5. Nhập text để kiểm tra độc lập STT. Ví dụ `tiến 20 cm`, `quay trái 90 độ`, `bật đèn phòng khách`. Không nói khoảng cách/góc thì `{}` vẫn hợp lệ theo contract cũ; nói rõ số thì audit bắt buộc output khớp số, đơn vị và hướng. Mỗi lệnh giới hạn 100 cm / 180 độ.

Tất cả command qua schema, business validation, semantic audit rồi mới tới firmware giả lập. Audit so toàn bộ command, thứ tự, phòng và tham số với grammar bảo thủ; cách nói không xác minh được phải nói lại. Không dùng model output làm ACK. YOLO nhận 80 lớp COCO, không nhận mọi đồ vật.

Báo cáo đầy đủ, lựa chọn model, số đo và giới hạn: **[reports/khang-workflow-20261212.md](reports/khang-workflow-20261212.md)**. Báo cáo cũ `reports/model-comparison-wsl.md` giữ lại để đối chiếu lịch sử.

Benchmark STT mới nhất: **[reports/khang1prompt-final-20261212.md](reports/khang1prompt-final-20261212.md)**, 15 WAV × 3 lượt. Turbo + decoder đạt WER chuẩn hóa trung bình **4,42%**, khớp toàn bộ từ khóa **13/15 câu**, nhận wake word 100%, p50/p95 **4,69/4,86 giây** với 4 threads. Large-v3 đầy đủ kém hơn (WER 7,93%, p50 5,93 giây). Trên máy WSL hiện tại, 8 threads cho cùng transcript, p50/p95 **3,83/3,98 giây**, nhanh hơn 18,4% về p50. Số đo loại trừ nạp model và chuẩn hóa audio, chưa phải end-to-end hay kết quả trên Z Flip5.

Mặc định giữ 4 threads cho profile 4 lõi. Khi chạy WSL không áp dụng giới hạn 4 lõi, dùng `WHISPER_THREADS=8 .venv/bin/python scripts/run_simulation.py`. Dịch vụ đang chạy cần khởi động lại để nhận cấu hình decoder mới. Decoder được huấn luyện từ 1.231 câu grammar độc lập (`scripts/train_stt_lm.py`); chưa fine-tune trọng số acoustic vì không có tập train giọng người riêng. WER trên 5 câu đánh giá ngoài tập chỉnh cấu hình chưa cải thiện. Bộ 15 câu không chứng minh độ chính xác tổng quát 99–100%; semantic audit so với transcript cũng không phát hiện được mọi lỗi STT.

Workflow end-to-end và UI đã được đo lại: **[reports/workflow-e2e-20261212.md](reports/workflow-e2e-20261212.md)**. Cùng một model Turbo + decoder được preload và dùng bởi microphone UI/CLI. Trên 15 WAV × 3 lượt, đầu ra cuối (intent, commands, nội dung phản hồi, ACK, WAV) tăng từ **8/15 lên 13/15** sau khi chấm cùng tiêu chí. Điểm này có tính trường hợp hỏi lại/từ chối đúng contract, không phải hoàn thành mọi yêu cầu tác động. STT WER giữ 4,42%; cải thiện nằm ở workflow. Với 8 threads trên WSL không quota, audio → WAV sẵn sàng có p50/p95 **3,84/5,14 s**, so với baseline **5,08/7,71 s**. Không gồm thu âm, VAD trình duyệt khoảng 650 ms và phát âm thanh. Còn lỗi “đèn” → “điện”, “Messi” → “Missy”.

Giao diện hiện chạy qua transient user service **`coco-simulation-e2e.service`**, dùng `--stt-threads 8`. Dừng bằng `systemctl --user stop coco-simulation-e2e`. Service này không áp profile 4 lõi/RAM; mẫu `deploy/coco-simulation.service` vẫn giữ profile 4 threads, 6 GiB, CPUQuota=400%. Transient service không tự tồn tại sau khi WSL khởi động lại. Chạy thủ công bằng `.venv/bin/python scripts/run_simulation.py --stt-threads 8`, hoặc bỏ tham số để giữ mặc định 4 threads. Hai cách dùng chung model/decoder; số threads được giảm theo CPU affinity. Không chạy đồng thời hai launcher vì chúng dùng chung cổng.

Tái đo toàn luồng khi UI sẵn sàng:

```bash
.venv/bin/python scripts/benchmark_end_to_end.py \
  --output evaluation/results/e2e-rerun --repeats 3
```

Manifest và từng request được lưu riêng. Ca C30 dùng detector JSON fixture qua cùng graph, các ca còn lại qua HTTP. Scoring có thể chạy lại từ response đã lưu bằng `scripts/rescore_end_to_end.py RESULTS_DIR`; file gốc được giữ nguyên. Kiểm thử Chromium đã chạy microphone giả lập từ WAV, VAD/encode WAV của trang, ACK, tải và phát TTS, mở camera, nhận dạng ảnh fixture bằng YOLO thật rồi đóng camera; chưa phải phép đo microphone/webcam vật lý trên Windows.

Tái chạy benchmark STT: `.venv/bin/python -m benchmark.stt --profiles config/stt/profiles.json --output evaluation/results/stt-rerun --split all --threads 4 --repeats 3`. Artifact large-v3 có manifest tải/kiểm tra tại `evaluation/results/voice-accuracy-20261212/downloaded-models.json`; để tải lại dùng `scripts/fetch_stt_candidates.py --candidate large-v3-ct2 --manifest evaluation/results/voice-accuracy-20261212/downloaded-models.json`.

Chạy benchmark workflow (dừng UI trước để giải phóng cổng 8080):

```bash
systemd-run --user --scope --unit=coco-benchmark \
  -p MemoryMax=6G -p MemorySwapMax=0 -p CPUQuota=400% \
  .venv/bin/python scripts/phone_profile.py .venv/bin/python -m benchmark.run_matrix \
  --models qwen25-3b qwen3-1.7b --prompts vietnamese --repeats 3 --workflow --tts
```

Muốn đo khả năng LLM độc lập, đặt `FAST_ROUTER=0` và bỏ `--workflow --tts`. Không so metric của router với độ chính xác LLM. `evaluation/test_cases.json` giữ nguyên 45 câu baseline; `evaluation/workflow_extra_cases.json` có 12 câu bổ sung. Các file `voice/` chưa có transcript do người gán nên không tự tính WER giọng người. WER audio tổng hợp chỉ là phép kiểm tra nhỏ, không thay thế đánh giá trên microphone thật.

Có mẫu `deploy/wslconfig.example` nếu cần giới hạn toàn WSL; chưa tự áp dụng vì nó ảnh hưởng mọi distro. Cgroup đã giới hạn riêng workflow.

## Chạy kiểm tra tại máy phát triển

```bash
cd /home/coco/Project/Coco/Coco
.venv/bin/python -m pytest -q
```

Kết quả kiểm tra mới nằm trong `reports/model-comparison-wsl.md` và `project_context.md`. Unit tests kiểm tra logic; benchmark LLM thật được lưu riêng theo manifest.

## Cấp Ubuntu VM và bootstrap

Máy hiện tại không có cloud credentials hay VM, vì vậy repo chứa cấu hình Terraform thay vì tự tạo tài nguyên có tính phí. Cấu hình AWS mẫu dùng Ubuntu 24.04 ARM64, 4 vCPU, 8 GiB RAM, disk mã hóa 40 GiB và chỉ mở SSH từ một IPv4 `/32`. Chạy từ máy có AWS credentials:

```bash
cd deploy/aws
terraform init
terraform apply \
  -var='ssh_public_key='"$(cat ~/.ssh/id_ed25519.pub)" \
  -var='ssh_cidr=YOUR.PUBLIC.IP/32'
terraform output -raw ssh_target
```

Xác nhận có `terraform output` trước khi truyền target cho script; không commit `*.tfvars` hoặc state. Sau đó bootstrap và tải model:

```bash
cd /home/syxkng/Downloads/Coco
.venv/bin/python scripts/deploy_ssh.py ubuntu@VM_IP --identity ~/.ssh/id_ed25519 --fetch-models
```

`bootstrap_ubuntu.sh` pin revision của llama.cpp/whisper.cpp, build CPU-only với `-j2`, tạo virtualenv, ghi hardware/runtime manifest và chạy tests. `fetch_models.py` chỉ chấp nhận file GGUF/Whisper đã pin revision + kích thước + SHA-256 trong `deploy/models.json`; file tải dở bị xóa.

VM này mô phỏng memory/CPU budget ARM64 gần điện thoại. Nó không mô phỏng chính xác Snapdragon, GPU, thermal throttling hay Android scheduler. Kết luận hiệu năng cuối cùng phải đo trên Z Flip5 thật.

## Chạy một yêu cầu text

Khởi động server ở terminal VM:

```bash
.venv/bin/python scripts/serve_llm.py models/llm/qwen3-1.7b-q4_k_m.gguf \
  --threads 4 --context 2048 --port 8080
```

Sau đó:

```bash
LLAMA_MODEL=qwen3-1.7b .venv/bin/python main.py \
  --text 'Lùi lại 10 cm' --report output/last-run.json
```

`main.py` ghi đúng một Coco JSON ra stdout; timing, token usage, resource sample và lỗi nằm trong report tùy chọn. Muốn TTS offline, thêm `--tts output/reply.wav`.

WAV phải là mono 16 kHz PCM16, tối đa 30 giây:

```bash
bash scripts/normalize_audio.sh input.m4a data/audio/input.wav
.venv/bin/python main.py --audio data/audio/input.wav --tts output/reply.wav
```

YOLO chỉ được đọc khi phiên camera đã mở bằng `bật camera` và transcript có yêu cầu nhìn. Dùng giao diện nhiều lượt để mở camera rồi hỏi. Dữ liệu normalized từ adapter trong `ai/vision.py` có dạng `{ "detections": [...] }`; benchmark fixture tự tạo precondition mở camera trước câu hỏi.

## Benchmark 45 câu

`evaluation/test_cases.json` gồm 45 câu baseline cố định: di chuyển, tham số khoảng cách/góc, smart-home, multi-command, hội thoại, truy vấn trạng thái, vision, mơ hồ và unsupported. Không sửa expected output để làm model tốt hơn.

Chạy một model thật sau khi server sẵn sàng:

```bash
LLAMA_MODEL=qwen3-1.7b .venv/bin/python -m evaluation.evaluator \
  --repeats 3 --server-pid "$(pgrep -n -f llama-server)"
```

Chạy ma trận tuần tự, một model resident mỗi lần:

```bash
.venv/bin/python -m benchmark.run_matrix --repeats 3 \
  --prompts plain xml xml_examples --workflow
```

Mỗi result lưu manifest gồm hardware, revision, schema/prompt/test hash, server PID, latency từng request, p50/p95, JSON/schema/business validity, intent/exact-command accuracy, WER cho audio, tokens/s và peak RSS. Khi không truyền `--server-pid`, metric RAM/CPU chỉ bao phủ harness Python; benchmark production phải truyền PID của `llama-server`.

Mục tiêu ≤1 giây LLM và ≤1,5 giây text-to-JSON là mục tiêu kiểm thử, không phải số liệu đã đạt. Không điền số liệu dự đoán vào report.

## Giao tiếp phần cứng sau này

`communication/README.md` ghi tuyến mô phỏng hiện tại. UART/MQTT thật chưa bật cho đến khi schema ngoại vi và protocol firmware được chốt. Vì thế workflow có thể port sang ARM64/Termux mà không buộc thay đổi LangGraph, validator hoặc dispatcher.
