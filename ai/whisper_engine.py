from pathlib import Path
import os
import hashlib
import subprocess
import tempfile
import wave
import httpx
from functools import lru_cache
from threading import RLock

_STT_LOCK = RLock()


@lru_cache(maxsize=1)
def faster_model(path, threads, decoder_lm='', lm_weight=.4):
    if decoder_lm:
        from ai.stt_decoder import rescoring_model
        return rescoring_model(path, threads, decoder_lm, weight=lm_weight)
    from faster_whisper import WhisperModel
    return WhisperModel(path, device="cpu", compute_type="int8", cpu_threads=threads, num_workers=1, local_files_only=True)


from config.settings import Settings, project_path


def stt_runtime(settings):
    threads=settings.whisper_threads
    if hasattr(os,'sched_getaffinity'):
        threads=min(threads,len(os.sched_getaffinity(0)))
    decoder=project_path(settings.stt_decoder_lm) if settings.stt_decoder_lm else None
    return {'model':settings.whisper_model,'backend':settings.stt_backend,'compute_type':'int8',
            'beam_size':settings.stt_beam_size,'threads':threads,'decoder':settings.stt_decoder_lm,
            'lm_weight':settings.stt_lm_weight,
            'decoder_sha256':hashlib.sha256(decoder.read_bytes()).hexdigest() if decoder else None}


def load_stt(settings):
    runtime=stt_runtime(settings)
    return faster_model(str(project_path(settings.whisper_model)),runtime['threads'],
                        str(project_path(settings.stt_decoder_lm)) if settings.stt_decoder_lm else '',
                        settings.stt_lm_weight)


def transcribe(audio_path: str, settings: Settings, *, backend="local", http_client=None) -> str:
    audio = Path(audio_path).resolve(strict=True)
    with wave.open(str(audio), "rb") as wav:
        if (wav.getnchannels(), wav.getframerate(), wav.getsampwidth(), wav.getcomptype()) != (1, 16000, 2, "NONE"):
            raise ValueError("Audio must be mono 16 kHz PCM16 WAV; normalize with scripts/normalize_audio.sh")
        if not 0 < wav.getnframes() / wav.getframerate() <= 30:
            raise ValueError("Expected between 0 and 30 seconds of command audio")
    if backend == "cloud":
        from ai.cloud_media import transcribe_cloud
        return transcribe_cloud(str(audio), settings, http_client=http_client)
    if settings.stt_backend == "faster_whisper":
        with _STT_LOCK:
            model = load_stt(settings)
            import numpy as np
            with wave.open(str(audio), "rb") as wav:
                samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").astype(np.float32) / 32768
            # Input is already checked PCM16/16k; avoid decoding it a second time.
            hotwords = settings.whisper_hotwords or None
            segments, info = model.transcribe(samples, language="vi", beam_size=settings.stt_beam_size,
                best_of=1, temperature=0, condition_on_previous_text=False, vad_filter=True,
                vad_parameters={"min_silence_duration_ms": 400, "speech_pad_ms": 200},
                without_timestamps=True,
                initial_prompt=None if hotwords else settings.whisper_prompt or None,
                hotwords=hotwords)
            text = " ".join(segment.text.strip() for segment in segments).strip()
        if not text:
            raise ValueError("Whisper returned an empty transcript")
        return text
    if settings.whisper_url:
        # A resident server avoids process/model startup per utterance.
        with audio.open("rb") as file:
            response = httpx.post(settings.whisper_url.rstrip("/") + "/inference",
                                  files={"file": ("command.wav", file, "audio/wav")},
                                  data={"language": "vi", "response_format": "json", "temperature": "0",
                                        "temperature_inc": "0", "beam_size": "1", "best_of": "1",
                                        "no_language_probabilities": "true", "prompt": settings.whisper_prompt},
                                  timeout=settings.whisper_timeout)
        response.raise_for_status()
        text = response.json().get("text", "").strip()
        if not text:
            raise ValueError("Whisper returned an empty transcript")
        return text
    binary, model = project_path(settings.whisper_bin), project_path(settings.whisper_model)
    if not binary.is_file() or not model.is_file():
        raise FileNotFoundError("Whisper binary/model missing; run VM bootstrap and fetch_models.py")
    with tempfile.TemporaryDirectory(prefix="coco-stt-") as temp:
        output = Path(temp) / "transcript"
        subprocess.run([str(binary), "-m", str(model), "-f", str(audio), "-l", "vi",
                        "-t", str(settings.whisper_threads), "-ng", "-nf", "-bs", "1", "-bo", "1",
                        "--prompt", settings.whisper_prompt, "-otxt", "-of", str(output), "-np"],
                       capture_output=True, text=True, check=True, timeout=settings.whisper_timeout)
        text = output.with_suffix(".txt").read_text(encoding="utf-8").strip()
    if not text:
        raise ValueError("Whisper returned an empty transcript")
    return text
