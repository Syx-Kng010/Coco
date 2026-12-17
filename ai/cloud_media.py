"""HTTPS-only adapters for cloud speech recognition, vision and speech synthesis."""
import base64
from dataclasses import replace
from io import BytesIO
import json
from xml.sax.saxutils import escape

import httpx


def _client(client, timeout):
    # httpx verifies TLS by default; redirects are disabled to prevent credential forwarding.
    return client or httpx.Client(timeout=timeout, follow_redirects=False)


def transcribe_cloud(audio_path, settings, *, http_client=None):
    if not settings.cloud_stt_configured:
        raise RuntimeError("Cloud Whisper requires COCO_CLOUD_STT_URL and COCO_CLOUD_STT_KEY")
    with open(audio_path, "rb") as audio:
        response = _client(http_client, settings.whisper_timeout).post(
            settings.cloud_stt_url,
            headers={"Authorization": f"Bearer {settings.cloud_stt_key}"},
            data={"model": settings.cloud_stt_model, "language": "vi",
                  "response_format": "json", "temperature": "0",
            "prompt": settings.whisper_prompt.replace('Cô cô', 'Rô rô').replace('Coco', 'Roro')[:900]},
            files={"file": ("command.wav", audio, "audio/wav")},
            timeout=settings.whisper_timeout,
        )
    response.raise_for_status()
    text = response.json().get("text", "").strip()
    if not text:
        raise RuntimeError("Cloud Whisper returned an empty transcript")
    return text


def detect_cloud(image_bytes, settings, *, http_client=None):
    if not settings.cloud_yolo_configured:
        raise RuntimeError("Cloud YOLO requires COCO_CLOUD_YOLO_URL and COCO_CLOUD_YOLO_KEY")
    try:
        import cv2
        import numpy as np
        frame = cv2.imdecode(np.frombuffer(image_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
        if frame is None or max(frame.shape[:2]) > 1920:
            raise ValueError("Expected a JPEG frame of at most 1920 pixels per side")
        local_height, local_width = frame.shape[:2]
    except ImportError as error:
        raise RuntimeError('OpenCV is required to validate cloud camera frames') from error
    response = _client(http_client, settings.cloud_timeout).post(
        settings.cloud_yolo_url,
        headers={"Authorization": f"Bearer {settings.cloud_yolo_key}"},
        files={"file": ("camera.jpg", image_bytes, "image/jpeg")},
        data={"conf": "0.5", "imgsz": "640", "normalize": "true"},
        timeout=settings.cloud_timeout,
    )
    response.raise_for_status()
    payload = response.json()
    from ai.yolo_engine import VI
    items = payload.get("detections", payload.get("predictions", payload.get("results", [])))
    if not items and isinstance(payload.get('images'), list) and payload['images']:
        items = payload['images'][0].get('results', [])
    width, height = payload.get("image_width", local_width), payload.get("image_height", local_height)
    detections = []
    for item in items[:32]:
        box = item.get("bbox", item.get("box", {}))
        if isinstance(box, dict):
            x1, y1, x2, y2 = (box.get(k) for k in ("x1", "y1", "x2", "y2"))
        else:
            x1, y1, x2, y2 = box
        # Ultralytics commonly returns pixel xyxy. Normalize to the established contract.
        if width and height and max(abs(x1), abs(x2)) > 1:
            x1, x2 = x1 / width, x2 / width
            y1, y2 = y1 / height, y2 / height
        confidence = float(item.get("confidence", item.get("score", 0)))
        box = [max(0.0, min(1.0, float(value))) for value in (x1, y1, x2, y2)]
        if .5 <= confidence <= 1:
            label = str(item.get("label", item.get("name", "object")))
            detections.append({"label": VI.get(label, label)[:80],
                               "confidence": confidence, "bbox": box})
    return detections


def synthesize_cloud(text, destination, settings, *, http_client=None):
    if not settings.cloud_tts_configured:
        raise RuntimeError("Cloud TTS requires COCO_CLOUD_TTS_KEY")
    spoken = text.replace('Roro', 'Rô rô').replace('Coco', 'Cô cô')
    markup = f'<speak><prosody rate="110%" pitch="+2st">{escape(spoken)}</prosody></speak>'
    response = _client(http_client, settings.cloud_timeout).post(
        "https://texttospeech.googleapis.com/v1/text:synthesize",
        headers={"X-Goog-Api-Key": settings.cloud_tts_key,
                 "Content-Type": "application/json"},
        json={"input": {"ssml": markup},
              "voice": {"languageCode": "vi-VN", "name": settings.cloud_tts_voice},
              "audioConfig": {"audioEncoding": "LINEAR16", "sampleRateHertz": 24000}},
        timeout=settings.cloud_timeout,
    )
    response.raise_for_status()
    audio = base64.b64decode(response.json()["audioContent"], validate=True)
    if len(audio) <= 44:
        raise RuntimeError("Google Cloud TTS returned empty audio")
    from pathlib import Path
    output = Path(destination).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(audio)
    return str(output)


def synthesize_cloud_or_local(text, destination, settings, local_speaker, *, http_client=None):
    """Use paid cloud TTS only when configured; otherwise use free local Piper.

    The local fallback uses the existing speaker with the playful Roro pitch
    profile. This does not transmit response audio or text to a TTS provider.
    """
    if settings.cloud_tts_configured:
        return synthesize_cloud(text, destination, settings, http_client=http_client)
    return local_speaker(text, destination, replace(settings, tts_style="cartoon"))
