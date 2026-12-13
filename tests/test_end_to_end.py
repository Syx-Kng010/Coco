from io import BytesIO
import wave

import pytest

from config.settings import Settings
from simulation.web import Simulator
from tests.test_workflow import FakeClient
from workflow.graph import build_graph


@pytest.mark.parametrize('text', [
    'xoay 90 độ đi', 'bật điện phòng khách và bật quạt',
    'bật quạt và lùi lại một xíu', 'tiến lên một đoạn ngắn',
    'bật camera đi rồi lùi lại 1 cm', 'bật game đi, lùi lại 1cm, thấy cái gì không?',
])
def test_unresolved_actuator_request_does_not_reach_llm_or_claim_ack(text):
    client=FakeClient()
    result=build_graph(client,Settings(fast_router=True)).invoke({'transcript':text})
    assert result['final_output']['intent']=='clarification'
    assert result['final_output']['commands']==[]
    assert not result.get('execution_results')
    assert not client.calls
    assert not result['error']


def test_humidity_uses_local_unavailable_context():
    client=FakeClient()
    result=build_graph(client,Settings(fast_router=True)).invoke({'transcript':'kiểm tra độ ẩm hiện tại'})
    assert result['final_output']['intent']=='conversation'
    assert 'chưa có dữ liệu' in result['final_response']
    assert not client.calls


@pytest.mark.parametrize('response,expected',[
    ('Coco chưa có dữ liệu độ ẩm.',True),
    ('Coco không có dữ liệu về độ ẩm hiện tại.',True),
    ('Không thể kiểm tra do không có cảm biến độ ẩm trong mô phỏng.',True),
    ('Độ ẩm hiện tại là 60 phần trăm.',False),
])
def test_sensor_response_scoring_accepts_unavailable_wordings(response,expected):
    import json
    from config.settings import ROOT
    from scripts.benchmark_end_to_end import response_correct
    case=next(c for c in json.loads((ROOT/'evaluation/voice_workflow_cases.json').read_text()) if c['id']==14)
    assert response_correct(case,response)==expected


def test_selected_stt_threads_respect_cpu_affinity(monkeypatch):
    from ai.whisper_engine import stt_runtime
    monkeypatch.setattr('ai.whisper_engine.os.sched_getaffinity',lambda _: {0,2,4,6})
    runtime=stt_runtime(Settings(whisper_threads=8))
    assert runtime['threads']==4
    assert runtime['beam_size']==5
    assert runtime['decoder_sha256']=='641c33642b9106ced7e0a9b22b7cab3ddcae2ac404c719159f2cefdc027825a8'


def test_normalized_ui_audio_uses_selected_stt_without_ffmpeg(monkeypatch):
    body=BytesIO()
    with wave.open(body,'wb') as wav:
        wav.setparams((1,2,16000,0,'NONE','not compressed'))
        wav.writeframes(b'\0\0'*1600)
    def recognize(path,settings):
        assert settings.whisper_model.endswith('large-v3-turbo-ct2')
        assert settings.stt_beam_size==5 and settings.stt_decoder_lm
        return 'Coco tiến 12 cm'
    monkeypatch.setattr('simulation.web.transcribe',recognize)
    monkeypatch.setattr('simulation.web.subprocess.run',lambda *a,**k:pytest.fail('Unnecessary audio conversion'))
    app=Simulator(Settings(memory_path=':memory:'),client=FakeClient(),detector=object(),speaker=lambda *args:args[1])
    try:
        result=app.listen(body.getvalue())
        assert result['transcript']=='Coco tiến 12 cm'
        assert result['audio_prepare_ms']>=0
    finally:
        app.close()


def test_voice_timings_and_full_transcript_survive_job():
    from time import monotonic,sleep
    app=Simulator(Settings(fast_router=True,memory_path=':memory:'),client=FakeClient(),detector=object(),speaker=lambda *args:args[1])
    app.listen=lambda body:{'transcript':'Coco tiến 12 cm','stt_ms':9,'audio_prepare_ms':2}
    try:
        reply=app.voice(b'audio')
        deadline=monotonic()+3
        while monotonic()<deadline:
            job=app.job(reply['job_id'])
            if job['status']!='running':break
            sleep(.01)
        assert job['status']=='done'
        result=job['result']
        assert result['heard_transcript']=='Coco tiến 12 cm'
        assert result['transcript']=='tiến 12 cm'
        assert result['timings_ms']['stt']==9
        assert result['timings_ms']['audio_prepare']==2
        assert 'audio_to_response' in result['timings_ms']
    finally:
        app.close()
