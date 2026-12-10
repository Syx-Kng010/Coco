#!/usr/bin/env bash
set -euo pipefail
if [[ $# != 2 ]]; then
  echo 'Usage: bash scripts/normalize_audio.sh input.m4a output.wav' >&2
  exit 2
fi
ffmpeg -nostdin -n -i "$1" -ar 16000 -ac 1 -c:a pcm_s16le "$2"
