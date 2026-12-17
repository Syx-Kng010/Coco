"""Offline TTS. Piper stays resident and caches repeated utterances."""
from functools import lru_cache
from io import BytesIO
import json
from pathlib import Path
import shutil
import subprocess
from threading import RLock
import wave

from config.settings import Settings, project_path

_LOCK = RLock()


@lru_cache(maxsize=1)
def piper_voice(model):
    import onnxruntime as ort
    from piper_tts import PiperVoice
    from piper_tts.config import PiperConfig
    ort.disable_telemetry_events()
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    options.inter_op_num_threads = 1
    return PiperVoice(config=PiperConfig.from_dict(json.loads(Path(model + '.json').read_text())),
                      session=ort.InferenceSession(model, sess_options=options, providers=['CPUExecutionProvider']))


@lru_cache(maxsize=128)
def piper_audio(text, model, style='natural'):
    with _LOCK:
        buffer = BytesIO()
        with wave.open(buffer, 'wb') as wav:
            piper_voice(model).synthesize_wav(text.replace('Coco', 'Cô cô').replace('tat cam day', 'tắt cam đây'), wav)
        audio = buffer.getvalue()
        if style in ('cartoon', 'gentle'):
            # Raise pitch/formants with only a small tempo change; Vietnamese
            # pronunciation stays with the pinned native-language Piper voice.
            result = subprocess.run(['ffmpeg','-nostdin','-v','error','-i','pipe:0',
                '-af',('rubberband=pitch=1.28:tempo=1.04:formant=shifted:pitchq=quality' if style == 'cartoon'
                       else 'rubberband=pitch=0.90:tempo=0.96:formant=shifted:pitchq=quality'),
                '-acodec','pcm_s16le','-f','wav','pipe:1'],input=audio,capture_output=True,
                check=True,timeout=20)
            # Rebuild a seekable WAV header; streaming ffmpeg uses unknown sizes.
            with wave.open(BytesIO(result.stdout),'rb') as wav:
                params, frames = wav.getparams(), wav.readframes(wav.getnframes())
            fixed=BytesIO()
            with wave.open(fixed,'wb') as wav:
                wav.setparams(params._replace(nframes=len(frames)//(params.sampwidth*params.nchannels)))
                wav.writeframes(frames)
            return fixed.getvalue()
        return audio


def synthesize(text: str, destination: str, settings: Settings) -> str:
    output = Path(destination).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    if settings.tts_backend == 'piper':
        output.write_bytes(piper_audio(text, str(project_path(settings.tts_model)), settings.tts_style))
    elif settings.tts_backend == 'espeak':
        binary = shutil.which(settings.tts_bin)
        if not binary:
            raise FileNotFoundError('Offline espeak TTS binary missing')
        subprocess.run([binary, '-v', settings.tts_voice, '-w', str(output), '--stdin'],
                       input=text, text=True, capture_output=True, check=True, timeout=30)
    else:
        raise ValueError('Unknown TTS_BACKEND')
    if not output.is_file() or output.stat().st_size <= 44:
        raise RuntimeError('TTS did not produce audio')
    return str(output)
