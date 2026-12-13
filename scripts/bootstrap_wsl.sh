#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
sudo apt-get update
sudo apt-get install -y --no-install-recommends git cmake build-essential pkg-config \
  python3-venv python3-pip libssl-dev libcurl4-openssl-dev ffmpeg espeak-ng
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-simulation.txt
mkdir -p .runtime logs output models
for repo in llama.cpp whisper.cpp; do
  revision=$(python3 -c 'import json,sys; print(json.load(open("deploy/runtime-lock.json"))[sys.argv[1]])' "$repo")
  if [[ ! -d ".runtime/$repo/.git" ]]; then
    git init ".runtime/$repo"
    git -C ".runtime/$repo" remote add origin "https://github.com/ggml-org/$repo.git"
  fi
  git -C ".runtime/$repo" fetch --depth 1 origin "$revision"
  git -C ".runtime/$repo" checkout --detach FETCH_HEAD
  cmake -S ".runtime/$repo" -B ".runtime/$repo/build" -DCMAKE_BUILD_TYPE=Release \
    -DGGML_NATIVE=ON -DGGML_CUDA=OFF -DGGML_VULKAN=OFF -DGGML_METAL=OFF -DGGML_BLAS=OFF
  target=llama-server
  [[ "$repo" != whisper.cpp ]] || target=whisper-cli
  cmake --build ".runtime/$repo/build" --target "$target" -j4
  if [[ "$repo" == whisper.cpp ]]; then
    cmake --build ".runtime/$repo/build" --target whisper-server -j4
  fi
done
.venv/bin/python scripts/fetch_models.py qwen25-3b qwen3-1.7b whisper-medium-q5 yolov8n piper-vi piper-vi-config qwen3-0.6b \
  whisper-small-model-bin whisper-small-config-json whisper-small-tokenizer-json whisper-small-vocabulary-txt
[[ -f .env ]] || cp .env.example .env
.venv/bin/python scripts/hardware_report.py --output logs/hardware.json
.venv/bin/python -m pip freeze > logs/requirements-wsl.txt
.venv/bin/python scripts/runtime_manifest.py
.venv/bin/python -m pytest -q
