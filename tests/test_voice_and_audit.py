import pytest
from ai.commands import parse_commands
from ai.voice_gate import VoiceGate
from config.settings import Settings
from simulation.mock_firmware import MockFirmware
from tests.test_workflow import FakeClient
from tests.test_safety import output
from workflow.graph import build_graph


@pytest.mark.parametrize('text,key,value', [
    ('cô cô tiến lên trước hai mươi cm', 'distance_cm', 20),
    ('Tiến 0,25 mét', 'distance_cm', 25),
    ('Lùi mười lăm cm', 'distance_cm', 15),
    ('Quay sang trái chín mươi độ', 'angle_deg', 90),
    ('Quay phải 135 độ', 'angle_deg', 135),
])
def test_explicit_amount_is_preserved_without_llm(text, key, value):
    client = FakeClient()
    result = build_graph(client, Settings(fast_router=True)).invoke({'transcript': text})
    assert not result['error']
    assert result['final_output']['commands'][0]['parameters'] == {key: value}
    assert result['semantic_audit']['passed']
    assert not client.calls


@pytest.mark.parametrize('text,proposal', [
    ('Tiến 20 cm', output('forward')),  # schema-valid but dropped amount
    ('Lùi 20 cm', output('forward', parameters={'distance_cm': 20})),
    ('Đừng tiến lên', output('forward')),
    ('Nếu tôi nói tiến 20 cm thì sao?', output('forward', parameters={'distance_cm': 20})),
    ('Bật điều hòa', output('on', intent='smart_home_control', target='smart_home', device='light')),
    ('Tiến 20 cm và quay trái 90 độ', output('forward', parameters={'distance_cm': 20})),
])
def test_semantic_audit_rejects_omissions_negation_and_wrong_commands(text, proposal):
    firmware = MockFirmware()
    result = build_graph(FakeClient(proposal), Settings(), firmware).invoke({'transcript': text})
    assert not result['semantic_audit']['passed']
    assert not firmware.history
    assert result['final_output']['commands'] == []


def test_wake_gate_ignores_ambient_and_expires():
    now = [100.]
    gate = VoiceGate(clock=lambda: now[0])
    assert not gate.accept('bật camera')['accepted']
    assert not gate.accept('người ta gọi cô cô ở ngoài')['accepted']
    assert gate.accept('Cô cô')['state'] == 'awaiting_command'
    assert gate.accept('bật camera')['accepted']
    gate.complete(keep_listening=True)
    assert gate.accept('đây là gì')['accepted']
    gate.complete()
    assert not gate.accept('tiến 20 cm')['accepted']
    assert gate.accept('Cô cô ơi, tiến 20 cm')['command'] == 'tiến 20 cm'
    now[0] += 13
    assert not gate.accept('tiến 20 cm')['accepted']


def test_camera_requires_wake_then_closes_after_question():
    from ai.camera import CameraSession
    camera = CameraSession(schedule=False)
    graph = build_graph(FakeClient(), Settings(fast_router=True), camera=camera)
    result = graph.invoke({'transcript': 'bật cam'})
    assert not result['camera']['active']
    graph.invoke({'transcript': 'bật cam', 'wake_authorized': True})
    assert camera.snapshot()['active']
    camera.accept(camera.generation, [{'label': 'cốc'}])
    result = graph.invoke({'transcript': 'đây là gì'})
    assert 'cốc' in result['final_response']
    assert not camera.snapshot()['active']


def test_progress_reflects_actual_nodes_and_audit_precedes_dispatch():
    events = []
    result = build_graph(FakeClient(), Settings(fast_router=True)).invoke({'transcript': 'tiến 12 cm'},
        config={'configurable': {'progress': lambda stage, status, details: events.append((stage, status))}})
    assert not result['error']
    assert events.index(('audit', 'done')) < events.index(('dispatch', 'running'))
    assert ('llm', 'running') not in events


def test_faster_whisper_receives_validated_pcm_without_redecoding(tmp_path, monkeypatch):
    import wave
    from types import SimpleNamespace
    from ai.whisper_engine import transcribe
    audio = tmp_path / 'voice.wav'
    with wave.open(str(audio), 'wb') as wav:
        wav.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
        wav.writeframes(b'\x01\x00' * 1600)
    class Model:
        def transcribe(self, samples, **kwargs):
            assert samples.shape == (1600,)
            assert kwargs['language'] == 'vi'
            assert kwargs['condition_on_previous_text'] is False
            assert kwargs['without_timestamps'] is True
            assert kwargs['hotwords'] == Settings.whisper_hotwords
            assert kwargs['initial_prompt'] is None
            assert kwargs['beam_size'] == Settings.stt_beam_size
            return [SimpleNamespace(text='Cô cô bật đèn.')], None
    monkeypatch.setattr('ai.whisper_engine.faster_model', lambda *args: Model())
    assert transcribe(str(audio), Settings(stt_backend='faster_whisper')) == 'Cô cô bật đèn.'


def test_voice_api_gates_wake_camera_and_next_question():
    from time import monotonic, sleep
    from simulation.web import Simulator
    class Detector:
        def detect(self, data):
            return [{'label': 'cốc', 'confidence': .9, 'bbox': [0., 0., 1., 1.]}]
    app = Simulator(Settings(fast_router=True,memory_path=':memory:'), client=FakeClient(), detector=Detector(), speaker=lambda t,p,s:p)
    def hear(text):
        app.listen = lambda body: {'transcript': text, 'stt_ms': 1, 'observation_id': None}
        return app.voice(b'valid audio')
    def complete(response):
        deadline = monotonic() + 3
        while monotonic() < deadline:
            job = app.job(response['job_id'])
            if job['status'] != 'running':
                assert job['status'] == 'done', job
                return job['result']
            sleep(.01)
        raise AssertionError('Job did not complete')
    try:
        assert not hear('bật camera')['accepted']
        assert not app.camera.snapshot()['active']
        assert hear('cô cô')['state'] == 'awaiting_command'
        result = complete(hear('bật cam'))
        assert result['camera']['active']
        app.camera.accept(app.camera.generation, Detector().detect(b'frame'))
        result = complete(hear('đây là gì'))
        assert result['final_response'] == 'Coco thấy: cốc.'
        assert not result['camera']['active']
        assert not hear('tiến 20 cm')['accepted']
    finally:
        app.close()


def test_spoken_seven_is_not_mistaken_for_fly():
    result = parse_commands('quay trái bảy mươi độ')
    assert result['commands'][0]['parameters'] == {'angle_deg': 70}


def test_dropped_entire_command_is_an_audit_failure():
    firmware = MockFirmware()
    result = build_graph(FakeClient({'schema_version':'1.0','intent':'conversation','commands':[],'response':'OK'}),
                         Settings(), firmware).invoke({'transcript':'Tiến 20 cm'})
    assert not result['semantic_audit']['passed']
    assert not firmware.history


@pytest.mark.parametrize('text', ['Tiến hai ba cm', 'Quay trái chín hai độ', 'Tiến một hai mươi cm'])
def test_ambiguous_spoken_digits_are_not_added_into_a_command(text):
    proposal = parse_commands(text)
    assert proposal['intent'] == 'clarification'
    assert proposal['commands'] == []
