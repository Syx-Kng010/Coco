from pathlib import Path
import shutil
import subprocess

from config.settings import Settings


def synthesize(text: str, destination: str, settings: Settings) -> str:
    binary = shutil.which(settings.tts_bin)
    if not binary:
        raise FileNotFoundError("Offline TTS needs espeak-ng (install on VM)")
    output = Path(destination).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([binary, "-v", settings.tts_voice, "-w", str(output), "--stdin"],
                   input=text, text=True, capture_output=True, check=True, timeout=30)
    if not output.is_file() or output.stat().st_size <= 44:
        raise RuntimeError("TTS did not produce audio")
    return str(output)
