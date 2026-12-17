#!/data/data/com.termux/files/usr/bin/sh
# Run the pinned small-model profile on the phone's ARM64 Ubuntu proot.
set -eu
repo=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
termux_prefix=${PREFIX:-/data/data/com.termux/files/usr}
exec proot-distro login ubuntu -w "$repo" \
  -e PATH=/usr/bin:/bin \
  -e LLAMA_SERVER_BIN="$termux_prefix/bin/llama-server" \
  -e LLAMA_MODEL="${COCO_LLAMA_MODEL:-qwen3-0.6b}" \
  -e PROMPT_VARIANT=vietnamese \
  -e FAST_ROUTER="${COCO_FAST_ROUTER:-1}" \
  -e WHISPER_MODEL="${COCO_WHISPER_MODEL:-models/whisper/small-ct2}" \
  -e STT_BACKEND=faster_whisper \
  -e STT_DECODER_LM="${COCO_STT_DECODER_LM-}" \
  -e TTS_BACKEND=piper \
  -e TTS_STYLE=natural \
  -e MEMORY_PATH=:memory: \
  -- "$repo/.venv-termux/bin/python" "$repo/scripts/run_simulation.py" "$@"
