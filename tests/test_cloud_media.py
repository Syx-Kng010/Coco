import base64
import json

import httpx
import pytest
import cv2
import numpy as np

from ai.cloud_media import detect_cloud, synthesize_cloud, synthesize_cloud_or_local, transcribe_cloud
from config.settings import Settings


def jpeg_frame():
    ok, encoded = cv2.imencode('.jpg', np.zeros((16, 16, 3), dtype=np.uint8))
    assert ok
    return encoded.tobytes()


def configured(**kwargs):
    return Settings(cloud_stt_key='stt-secret', cloud_yolo_url='https://vision.example/predict',
                   cloud_yolo_key='vision-secret', cloud_tts_key='tts-secret', **kwargs)


def test_cloud_persona_uses_free_local_tts_when_no_cloud_key():
    settings = Settings(tts_backend='piper', tts_style='gentle')
    calls = []

    def speaker(text, destination, selected):
        calls.append((text, destination, selected.tts_style))
        return destination

    result = synthesize_cloud_or_local('Rô rô trả lời', '/tmp/roro.wav', settings, speaker)
    assert result == '/tmp/roro.wav'
    assert calls == [('Rô rô trả lời', '/tmp/roro.wav', 'cartoon')]


def test_cloud_stt_sends_audio_and_auth_only_to_https_endpoint(tmp_path):
    audio = tmp_path / 'speech.wav'
    audio.write_bytes(b'RIFF-test-audio')
    seen = []

    def respond(request):
        seen.append(request)
        return httpx.Response(200, json={'text': 'bật đèn'})

    with httpx.Client(transport=httpx.MockTransport(respond), follow_redirects=False) as client:
        assert transcribe_cloud(audio, configured(), http_client=client) == 'bật đèn'
    assert seen[0].url.scheme == 'https'
    assert seen[0].headers['authorization'] == 'Bearer stt-secret'
    assert b'command.wav' in seen[0].read()


def test_cloud_yolo_normalizes_response_and_preserves_detection_contract():
    request_seen = []

    def respond(request):
        request_seen.append(request)
        return httpx.Response(200, json={'image_width': 100, 'image_height': 80,
            'results': [{'name': 'cup', 'confidence': .9,
                         'box': {'x1': 10, 'y1': 8, 'x2': 90, 'y2': 72}},
                        {'name': 'low', 'confidence': .2,
                         'box': {'x1': 1, 'y1': 1, 'x2': 2, 'y2': 2}}]})

    with httpx.Client(transport=httpx.MockTransport(respond), follow_redirects=False) as client:
        result = detect_cloud(jpeg_frame(), configured(), http_client=client)
    assert request_seen[0].url.scheme == 'https'
    assert request_seen[0].headers['authorization'] == 'Bearer vision-secret'
    assert 'multipart/form-data' in request_seen[0].headers['content-type']
    assert b'name="file"' in request_seen[0].read()
    assert result == [{'label': 'cốc', 'confidence': .9, 'bbox': [.1, .1, .9, .9]}]


def test_cloud_google_tts_uses_header_key_and_writes_audio(tmp_path):
    seen = []

    def respond(request):
        seen.append(request)
        return httpx.Response(200, json={'audioContent': base64.b64encode(b'RIFF' + b'x' * 64).decode()})

    destination = tmp_path / 'answer.wav'
    with httpx.Client(transport=httpx.MockTransport(respond), follow_redirects=False) as client:
        assert synthesize_cloud('Xin chào', destination, configured(), http_client=client) == str(destination.resolve())
    assert seen[0].url.scheme == 'https'
    assert seen[0].headers['x-goog-api-key'] == 'tts-secret'
    assert 'key=' not in str(seen[0].url)
    request_data = json.loads(seen[0].content)
    assert '<prosody rate="110%" pitch="+2st">' in request_data['input']['ssml']
    assert '&lt;' in request_data['input']['ssml'] or '<speak>' in request_data['input']['ssml']
    assert destination.read_bytes().startswith(b'RIFF')


@pytest.mark.parametrize('url', ['http://groq.example/stt', 'https://user:pass@vision.example/predict',
                                 'https://vision.example/predict?token=x'])
def test_cloud_media_urls_require_https_without_embedded_secrets(url):
    with pytest.raises(ValueError):
        Settings(cloud_stt_url=url)
