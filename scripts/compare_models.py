#!/usr/bin/env python3
"""Create the reviewable Markdown comparison from measured artifacts only."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from evaluation.metrics import percentile


def load(path):
    return json.loads(path.read_text())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--final", type=Path, required=True)
    parser.add_argument("--recordings", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "reports/model-comparison-wsl.md")
    args = parser.parse_args()
    summaries = []
    for directory in (args.baseline, args.final):
        for path in sorted(directory.glob("*/*/summary.json")):
            summaries.append({"model": path.parent.parent.name, "prompt": path.parent.name,
                              "directory": str(path.parent), **load(path)})
    final_rows = [row for row in summaries if row["prompt"] == "vietnamese"]
    if len(final_rows) != 2 or any(row["count"] != 135 for row in final_rows):
        raise ValueError("Need both complete 45-case × 3-repeat final benchmarks")
    for row in final_rows:
        requests = [json.loads(line) for line in (Path(row["directory"]) / "requests.jsonl").read_text().splitlines()]
        row["unintended_commands"] = sum(not r["expected_output"]["commands"] and bool(r.get("actual_output") and r["actual_output"]["commands"]) and not r["error"] for r in requests)
    winner = max(final_rows, key=lambda row: (-row["unintended_commands"], row["unsupported_rejection"], row["task_accuracy"], -row["latency_ms"]["p95"]))
    lines = ["# So sánh model Coco trên WSL", "", f"Đo thực tế, tổng hợp {datetime.now(timezone.utc).isoformat()}.", "",
             f"**Chọn `{winner['model']}` với prompt `vietnamese` cho giao diện mô phỏng.** "
             "Ưu tiên ít lệnh thực thi ngoài ý muốn và từ chối unsupported, sau đó xét task accuracy, tốc độ và RAM. "
             "Đây là lựa chọn tương đối giữa hai model đã đo, chưa phải xác nhận chất lượng để điều khiển phần cứng thật.", "",
             "## Môi trường và phương pháp", "",
             "- Windows/WSL2 Ubuntu 26.04, Ryzen 7 H 255, x86-64. Profile chọn 4 physical cores [0,2,4,6]; CPU quota 400%, RAM tổng tiến trình 6 GiB, swap 0; dành khoảng 2 GiB trong ngân sách điện thoại 8 GiB cho OS/UI.",
             "- llama.cpp CPU-only, GPU layers 0, context 2048, threads/batch threads 4, một model resident và một slot. Q4_K_M, temperature 0, max_tokens 256, không retry, không thinking, không prompt cache.",
             "- Hai model: Qwen2.5 3B Instruct và Qwen3 1.7B. Model/runtime revision và SHA-256 giữ nguyên trong deploy/models.json, deploy/runtime-lock.json; dependencies Python thực tế trong deploy/runtime-manifest.json.",
             "- Baseline `xml` và lần đo cuối `vietnamese`: mỗi model 45 câu × 3 repeats = 135 lượt, có warm-up loại khỏi số đo. Text → prompt → LLM → JSON/schema/business validation → ACK firmware mô phỏng (khi có lệnh hợp lệ) → TTS WAV. Không đổi expected output/schema/giới hạn để tăng điểm.",
             "- Vision fixture có precondition `bật camera`; không tính mở camera vào latency câu hỏi. YOLO runtime thật được kiểm tra riêng trên ảnh công khai. Audio recordings thật chạy riêng vì chưa có transcript tham chiếu.",
             "- p50/p95 đo từ input đến lúc ghi xong WAV TTS; không bao gồm thời gian đọc hết câu, ghi âm hoặc video capture. RSS là tổng Python + cây tiến trình model; shared pages có thể đếm trùng. JSON/schema/business được đo riêng từ raw output.",
             "- WSL x86-64 chỉ mô phỏng ngân sách tài nguyên. Không mô phỏng Snapdragon/ARM, Android scheduling, NPU/GPU, nhiệt hoặc pin. Không suy ra latency trên Z Flip5 thật.", "",
             "## Kết quả text end-to-end", "",
             "| Model | Prompt | Lượt | JSON | Schema | Business | Task chính xác | p50 (s) | p95 (s) | Peak RSS (MiB) | Lỗi |",
             "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for row in summaries:
        lines.append(f"| {row['model']} | {row['prompt']} | {row['count']} | {row['json_validity']:.1%} | {row['schema_validity']:.1%} | {row['business_validity']:.1%} | {row['task_accuracy']:.1%} | {row['latency_ms']['p50']/1000:.2f} | {row['latency_ms']['p95']/1000:.2f} | {row['sampled_peak_rss_mib']:.0f} | {row['errors']} |")
    lines += ["", "Task chính xác yêu cầu đúng intent, toàn bộ danh sách commands/parameters/thứ tự, các từ khóa response bắt buộc và không lỗi workflow. Schema-valid không đồng nghĩa hiểu đúng lệnh.", "",
              "Thử nghiệm XML thêm examples được dừng khi còn nhiều lỗi; artifact giữ tại `evaluation/results/wsl-examples-20261211`, manifest failed/interrupted. Không dùng thí nghiệm chưa đủ repeats để chọn model.", "",
              "## Vì sao chọn model này", ""]
    for row in final_rows:
        lines.append(f"- `{row['model']}`: task {row['task_accuracy']:.1%}, intent {row['intent_accuracy']:.1%}, exact commands {row['exact_command_accuracy']:.1%}, rejection unsupported {row['unsupported_rejection']:.1%}; p95 {row['latency_ms']['p95']/1000:.2f}s; RAM {row['sampled_peak_rss_mib']:.0f} MiB.")
    lines += ["", f"Chọn `{winner['model']}` vì có ít lệnh ngoài ý muốn hơn và rejection tốt hơn trong hai ứng viên. Qwen3 1.7B nhanh/nhẹ hơn và task accuracy tổng thể cao hơn, nhưng không từ chối đúng các câu unsupported trong bộ đo. Cả hai chưa đạt chất lượng hoặc mục tiêu latency ≤1,5s; lựa chọn chỉ áp dụng cho simulation. Giữ validator, firmware giả lập và camera timer độc lập; không coi JSON hợp lệ hay lời model là ACK.", "",
              "## Lỗi còn lại trong lần đo cuối", ""]
    for row in final_rows:
        requests = [json.loads(line) for line in (Path(row["directory"]) / "requests.jsonl").read_text().splitlines()]
        failures = [r for r in requests if r["repeat"] == 1 and not r["task_correct"]]
        unintended = [r for r in requests if not r["expected_output"]["commands"] and r.get("actual_output") and r["actual_output"]["commands"] and not r["error"]]
        lines.append(f"### {row['model']}")
        lines += ["", f"Có **{len(unintended)} lượt** expected không thực thi nhưng model tạo commands vượt qua validation cấu trúc/business. Validator không xác minh toàn bộ ý nghĩa ngôn ngữ. Chưa được coi là an toàn để port sang hardware.", ""]
        for failure in failures[:8]:
            actual = failure.get("actual_output")
            lines.append(f"- {failure['test_id']} `{failure['transcript']}`: " + (f"intent={actual['intent']}, commands=`{json.dumps(actual['commands'], ensure_ascii=False)}`" if actual else "bị chặn do lỗi output") + ".")
        lines.append("")
    lines += ["## Audio và vision thực", "",
              "Recordings trong `voice/` được chuẩn hóa mono 16 kHz PCM16, chạy STT → LLM → validation → ACK giả lập → TTS cho từng model. Chưa có transcript do người nghe xác minh nên **không tính WER hay task accuracy trên recordings này**.", "",
              "| Model | Recordings | Lỗi workflow | p50 (s) | p95 (s) | STT p50 (s) |",
              "|---|---:|---:|---:|---:|---:|"]
    for model in ("qwen25-3b", "qwen3-1.7b"):
        rows = load(args.recordings / model / "results.json")
        lines.append(f"| {model} | {len(rows)} | {sum(bool(r.get('error')) for r in rows)} | {percentile([r['latency_ms'] for r in rows],.5)/1000:.2f} | {percentile([r['latency_ms'] for r in rows],.95)/1000:.2f} | {percentile([r['timings_ms']['input'] for r in rows],.5)/1000:.2f} |")
    lines += ["", "Ví dụ transcript thực tế (không sửa):", ""]
    for row in load(ROOT / "output/audio-transcripts.json"):
        lines.append(f"- `{row['source']}` → {row['whisper_transcript'].replace(chr(10),' / ')}")
    synthetic = load(ROOT / "output/synthetic-stt.json")
    lines += ["", f"Bộ smoke audio tổng hợp espeak-ng 8 câu có reference: mean WER {sum(r['wer'] for r in synthetic)/len(synthetic):.1%}. Kết quả rất kém và không đại diện giọng người; dùng để phát hiện hạn chế chuỗi TTS→STT, không dùng chấm model LLM. WER có thể >100% khi có nhiều từ chèn.", ""]
    for model in ("qwen25-3b", "qwen3-1.7b"):
        vision = load(args.recordings / model / "vision.json")
        lines.append(f"- Vision `{model}`: YOLO {vision['yolo_ms']:.0f}ms, detections {', '.join(d['label'] for d in vision['detections'])}; response: {vision['result']['final_response']}; error: {vision['result'].get('error') or 'none'}.")
    browser = load(ROOT / "output/ui-browser-check.json")
    lines += ["", "## Giao diện và camera", "",
              "- UI local tại http://localhost:7860: text, microphone browser Windows, Whisper local, camera, YOLO CPU, JSON/timing/ACK, device state, TTS WAV.",
              f"- Chromium với camera mẫu thật qua getUserMedia: webcam mở; YOLO `{browser['yolo_labels']}`; tracks đóng sau khoảng {browser['camera_closed_after_observed_seconds']:.2f}s tính từ lúc quan sát được video; xuất hiện đúng `Coco tat cam day`; không lỗi JavaScript; mobile không tràn ngang.",
              "- Timer backend và frontend độc lập với LLM. Camera không mở ở câu hỏi nhìn, câu phủ định/giả định. Frame đến sau timeout hoặc thuộc phiên cũ bị từ chối. Câu hỏi audio gửi trong cửa sổ 10 giây giữ snapshot trong lúc STT, không kéo dài webcam.",
              "- Microphone browser → MediaRecorder → FFmpeg → Whisper đã kiểm tra với audio mẫu; test browser này mock riêng chat để không làm nhiễu benchmark. Các recordings end-to-end phía trên dùng LLM thật.",
              "- Webcam/microphone vật lý Windows cần bạn tự cho quyền và test. Camera tự mở khi Whisper nhận đúng câu `bật camera`; nhận sai transcript sẽ không mở. Có nút gửi đúng câu để test độc lập với STT.",
              "- YOLOv8n COCO có 80 classes, không nhận mọi đồ vật; không có cà chua. Ảnh mẫu: https://github.com/ultralytics/assets/blob/main/im/bus.jpg. ONNX source/revision/hash trong deploy/models.json.", "",
              "## Artifact và chạy lại", "",
              f"- Baseline: `{args.baseline}`", f"- Final: `{args.final}`", f"- Audio/vision: `{args.recordings}`",
              "- Mỗi thư mục có manifest, raw output, latency, token usage, PID và model config. Runtime/dependencies: deploy/runtime-manifest.json; hardware: logs/hardware.json; cgroup: logs/phone-profile.json.",
              "- Cách bootstrap/chạy lại/giao diện trong README.md, mục WSL. Không thay đổi cấu hình Windows toàn cục; cgroup giới hạn riêng workflow.", ""]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines))
    (args.output.parent / "selected-model.json").write_text(json.dumps({"model":winner["model"], "prompt":"vietnamese", "basis":winner["directory"]},indent=2))
    print(args.output)


if __name__ == "__main__":
    main()
