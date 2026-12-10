from pathlib import Path
import subprocess
import tempfile
import wave

from config.settings import Settings, project_path


def transcribe(audio_path: str, settings: Settings) -> str:
    audio = Path(audio_path).resolve(strict=True)
    with wave.open(str(audio), "rb") as wav:
        if (wav.getnchannels(), wav.getframerate(), wav.getsampwidth(), wav.getcomptype()) != (1, 16000, 2, "NONE"):
            raise ValueError("Audio must be mono 16 kHz PCM16 WAV; normalize with scripts/normalize_audio.sh")
        if not 0 < wav.getnframes() / wav.getframerate() <= 30:
            raise ValueError("Expected between 0 and 30 seconds of command audio")
    binary, model = project_path(settings.whisper_bin), project_path(settings.whisper_model)
    if not binary.is_file() or not model.is_file():
        raise FileNotFoundError("Whisper binary/model missing; run VM bootstrap and fetch_models.py")
    with tempfile.TemporaryDirectory(prefix="coco-stt-") as temp:
        output = Path(temp) / "transcript"
        subprocess.run([str(binary), "-m", str(model), "-f", str(audio), "-l", "vi",
                        "-t", str(settings.whisper_threads), "-ng", "-otxt", "-of", str(output), "-np"],
                       capture_output=True, text=True, check=True, timeout=settings.whisper_timeout)
        text = output.with_suffix(".txt").read_text(encoding="utf-8").strip()
    if not text:
        raise ValueError("Whisper returned an empty transcript")
    return text
