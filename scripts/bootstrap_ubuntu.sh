#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
source /etc/os-release
if [[ "$ID" != ubuntu ]]; then
  echo 'Run this bootstrap on the Ubuntu VM, not the local Arch workstation.' >&2
  exit 1
fi
if (( $(awk '/MemTotal/{print $2}' /proc/meminfo) < 7000000 )); then
  echo 'This simulation profile needs an Ubuntu VM with at least 8 GB RAM.' >&2
  exit 1
fi
sudo apt-get update
sudo apt-get install -y --no-install-recommends git cmake build-essential pkg-config \
  python3-venv python3-pip libssl-dev libcurl4-openssl-dev ffmpeg espeak-ng rsync
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-lock.txt
mkdir -p .runtime logs output models/llm models/whisper
for repo in llama.cpp whisper.cpp; do
  revision=$(python3 -c 'import json,sys; print(json.load(open("deploy/runtime-lock.json"))[sys.argv[1]])' "$repo")
  if [[ ! -d ".runtime/$repo/.git" ]]; then
    git init ".runtime/$repo"
    git -C ".runtime/$repo" remote add origin "https://github.com/ggml-org/$repo.git"
  fi
  git -C ".runtime/$repo" fetch --depth 1 origin "$revision"
  git -C ".runtime/$repo" checkout --detach FETCH_HEAD
  cmake -S ".runtime/$repo" -B ".runtime/$repo/build" -DCMAKE_BUILD_TYPE=Release \
    -DGGML_NATIVE=ON -DGGML_CUDA=OFF -DGGML_VULKAN=OFF -DGGML_METAL=OFF \
    -DGGML_BLAS=OFF
  if [[ "$repo" == llama.cpp ]]; then
    cmake --build ".runtime/$repo/build" --config Release --target llama-server -j2
  else
    cmake --build ".runtime/$repo/build" --config Release --target whisper-cli -j2
  fi
done
[[ -f .env ]] || cp .env.example .env
.venv/bin/python scripts/hardware_report.py --output logs/hardware.json
.venv/bin/python -m pytest -q
.venv/bin/python - <<'PY'
import json, platform, subprocess
from pathlib import Path
data = {"architecture": platform.machine(), "backend": "cpu", "revisions": {}, "versions": {}}
for repo in ['llama.cpp', 'whisper.cpp']:
    data['revisions'][repo] = subprocess.check_output(['git','-C',f'.runtime/{repo}','rev-parse','HEAD'],text=True).strip()
data['versions']['llama_server'] = subprocess.check_output(['.runtime/llama.cpp/build/bin/llama-server','--version'],stderr=subprocess.STDOUT,text=True).strip()
Path('deploy/runtime-manifest.json').write_text(json.dumps(data,indent=2))
PY
echo 'Ubuntu bootstrap finished. Models have not been downloaded yet.'
