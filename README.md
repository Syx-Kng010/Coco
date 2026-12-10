# Coco local workflow harness

Đây là harness mô phỏng workflow offline của Coco: text hoặc WAV → Whisper (khi có audio) → prompt builder → một request tới llama.cpp → parse/schema/business validation → firmware giả lập → phản hồi/TTS tùy chọn.

Mã nguồn không tự điều khiển phần cứng. Mọi command phải khớp `config/coco_schema.json`, qua `core/validator.py`, rồi mới đi tới `simulation/mock_firmware.py`. Firmware giả lập trả ACK và cập nhật state; phản hồi thành công chỉ được tạo sau ACK.

## Chạy kiểm tra tại máy phát triển

```bash
cd /home/syxkng/Downloads/Coco
.venv/bin/python -m pytest -q
```

Kết quả hiện tại: 49 tests passed. Đây là kiểm tra logic, chưa phải benchmark LLM.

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

YOLO chỉ được đọc khi transcript có yêu cầu nhìn; dữ liệu phải là JSON dạng `{ "detections": [...] }` theo adapter trong `ai/vision.py`:

```bash
.venv/bin/python main.py --text 'Coco nhìn ảnh này có vật gì?' \
  --detections data/vision/tomato.json
```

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
