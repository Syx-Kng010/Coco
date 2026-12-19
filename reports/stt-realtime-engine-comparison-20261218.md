# STT engines and simulator realtime transport — 2026-12-18

## Decision

Keep Coco's existing Faster-Whisper path: `large-v3-turbo` CTranslate2 int8, beam size 5, four CPU threads, with the existing command-language rescoring at weight 0.4. This was the most accurate tested option on the fixed 10-clip dev split and it already plugs into the live simulator path. Do not replace it with WhisperX or PhoWhisper-small based on these results.

## Measurements

All accuracy measurements below use only the fixed dev clips 1, 2, 3, 4, 6, 7, 9, 10, 11 and 12 from `voice_new`. Exact transcript uses Coco's canonical scoring for wake-word, number and unit equivalences. Critical terms are command-bearing words, not a complete intent metric.

| Option | How it was run | Canonical exact | Critical terms exact | Wake recall | STT p50 / p95 |
|---|---|---:|---:|---:|---:|
| Faster-Whisper large-v3-turbo + existing command-LM weight 0.4 | Actual Termux simulator `/api/voice`; job completion watched on its WebSocket; resident model | 8/10 | 9/10 | 10/10 | 23.57 / 24.78 s |
| WhisperX 3.8.6 using the same large-v3-turbo CT2 model, beam 5, batch 1, no alignment | Isolated temporary venv, same device/runtime; short clips passed through unchanged to isolate ASR; no command-LM | 6/10 | 7/10 | 10/10 | 19.48 / 22.34 s |
| PhoWhisper-small CT2 + Faster-Whisper, command-LM weight 0.4 | Prior benchmark on the same dev split | 2/10 | 5/10 | 8/10 | 7.37 / 7.97 s |

The live Faster-Whisper UI run scored canonical mean WER 2.36%. Its audio-to-response latency was 24.36 s p50 and 26.03 s p95. This is much slower than a useful conversational target, even though it is the accuracy winner in this comparison. The prior baseline p50 of 19.15 s came from a different run/condition; the live run above is the current observed end-to-end figure. The WhisperX run is ASR-only and was not concurrent with the simulator, so its latency is not an apples-to-apples end-to-end speed win.

WhisperX is a pipeline built around Faster-Whisper that adds batched inference, VAD, optional word alignment and diarization. Here it used the same acoustic checkpoint but omitted Coco's custom command-LM. It did not improve recognition: two fewer exact transcripts and two fewer critical-term matches than the live production path. Word alignment and diarization produce timestamps/speaker labels; they do not fix the observed `đèn`/`điện` acoustic confusion. The test deliberately measured the ASR wrapper without alignment, which would add work without helping the transcript contract. Upstream describes WhisperX as using a Faster-Whisper backend and targeting word timestamps/diarization; Faster-Whisper itself is already Coco's production backend. ([WhisperX](https://github.com/m-bain/WhisperX), [Faster-Whisper](https://github.com/SYSTRAN/faster-whisper))

## Realtime UI communication audit

Realtime traffic has **not** all moved to WebSocket:

- Browser uploads microphone WAV with `POST /api/voice` over HTTP.
- Text submission uses `POST /api/jobs` over HTTP.
- The browser watches job progress/results on WebSocket; it falls back to `GET /api/jobs/{id}` if WebSocket is unavailable.
- Camera frames use binary WebSocket messages when connected, with HTTP `POST /api/frame` fallback.
- Status, settings, memory, camera status fallback, and generated TTS audio retrieval still use HTTP.
- External cloud provider requests are HTTPS; they are request/response API calls rather than the local UI event stream.

The UI endpoint test sent the 10 dev WAV clips through `/api/voice`, watched each workflow job on WebSocket, and completed all 10. This verifies the simulated API transport using saved recordings; it does not verify a physical microphone/camera or firmware transport. No protocol or workflow change was made.

## Reproducibility and limits

- Current UI run: `evaluation/results/termux-realtime-dev-20261218/` (ignored benchmark artifacts).
- WhisperX ASR-only run: `evaluation/results/whisperx-turbo-dev-20261218/` (ignored artifacts). WhisperX 3.8.6 and its CPU/PyTorch dependencies were installed only in `/tmp/coco-whisperx-venv`; production requirements and launcher configuration were not changed.
- The dev set contains 10 short clips from one small corpus. These results are enough to select among these tested settings, not to claim 95%+ accuracy on all speakers/environments. Holdout clips were not used.
- The temporary WhisperX test used a pass-through VAD for these pre-segmented short commands and did not run alignment or diarization. Full WhisperX extras were not shown to improve command transcription here.
