from dataclasses import replace
from io import BytesIO
import json
import wave

import pytest

from ai.conversation_memory import ConversationMemory
from ai.prompt_builder import runtime_messages
from config.settings import Settings
from simulation.mock_firmware import MockFirmware
from tests.test_workflow import FakeClient
from workflow.graph import build_graph


def conversation(text):
    return {'schema_version':'1.0','intent':'conversation','commands':[],'response':text}


def test_name_and_preference_persist_after_restart(tmp_path):
    path=tmp_path/'coco.sqlite3'
    memory=ConversationMemory(path)
    graph=build_graph(FakeClient(),Settings(fast_router=True),memory=memory)
    graph.invoke({'transcript':'Tôi tên là An'})
    graph.invoke({'transcript':'Tôi thích màu xanh'})
    memory.close()
    memory=ConversationMemory(path)
    try:
        graph=build_graph(FakeClient(),Settings(fast_router=True),memory=memory)
        assert 'An' in graph.invoke({'transcript':'Tên tôi là gì?'})['final_response']
        assert 'màu xanh' in graph.invoke({'transcript':'Tôi thích gì?'})['final_response']
        assert memory.snapshot()['facts']=={'user_name':'An','user_likes':'màu xanh'}
    finally:
        memory.close()


@pytest.mark.parametrize('text',['Tôi tên là gì?','Tôi thích gì','Tôi tên An và bật đèn','Tôi thích gì?'])
def test_questions_and_compound_requests_do_not_become_facts(text):
    memory=ConversationMemory()
    try:
        assert memory.observe(text)=={}
        assert not memory.snapshot()['facts']
    finally:
        memory.close()


def test_topic_followup_receives_prior_dialogue_without_replaying_command():
    memory=ConversationMemory()
    firmware=MockFirmware()
    client=FakeClient(conversation('Cá heo là động vật có vú.'),conversation('Chúng sống dưới nước.'))
    graph=build_graph(client,Settings(fast_router=True),firmware,memory=memory)
    graph.invoke({'transcript':'Tiến 3 cm'})
    graph.invoke({'transcript':'Kể về cá heo'})
    result=graph.invoke({'transcript':'Chúng sống ở đâu?'})
    previous=client.calls[-1][1]['conversation']['recent_turns']
    assert previous[-1]['assistant']=='Cá heo là động vật có vú.'
    assert previous[0]['outcome']=='executed'
    assert len(firmware.history)==1
    assert result['final_output']['commands']==[]
    messages=runtime_messages('Chúng sống ở đâu?',client.calls[-1][1],Settings(fast_router=True))
    assert any('Cá heo' in message['content'] for message in messages[1:-1])
    assert 'không thực thi lại lệnh cũ' in messages[0]['content']
    memory.close()


def test_memory_retention_prompt_budget_clear_and_failed_ack():
    memory=ConversationMemory(max_turns=4,max_chars=1200,retain_turns=5)
    client=FakeClient()
    graph=build_graph(client,Settings(fast_router=True),MockFirmware(fail_devices=['drive']),memory=memory)
    result=graph.invoke({'transcript':'Tiến 3 cm'})
    assert result['memory']['recent_turns'][-1]['outcome']!='executed'
    for i in range(9):
        memory.remember({'transcript':f'Câu {i} '+'x'*250,'final_output':conversation('y'*250)})
    snap=memory.snapshot()
    assert snap['stored_turns']==5
    assert len(json.dumps(snap['recent_turns'],ensure_ascii=False))<=1200
    memory.clear()
    assert memory.snapshot()=={'facts':{},'recent_turns':[],'stored_turns':0}
    memory.close()


def test_unknown_name_is_not_invented_and_correction_overwrites():
    memory=ConversationMemory()
    graph=build_graph(FakeClient(),Settings(fast_router=True),memory=memory)
    assert 'chưa biết' in graph.invoke({'transcript':'Tôi tên gì?'})['final_response']
    graph.invoke({'transcript':'Tôi tên là An'})
    graph.invoke({'transcript':'Tôi tên là Bình'})
    assert 'Bình' in graph.invoke({'transcript':'Tôi tên gì?'})['final_response']
    memory.close()


def test_unrelated_personal_facts_do_not_contaminate_new_topic_prompt():
    context={'conversation':{'facts':{'user_name':'An','user_likes':'màu xanh'},'recent_turns':[
        {'user':'Tôi thích màu xanh','assistant':'Coco đã nhớ bạn thích màu xanh.'},
        {'user':'Kể về cá heo','assistant':'Cá heo là động vật có vú.'}]}}
    messages=runtime_messages('Chúng sống ở đâu?',context,Settings(fast_router=True))
    data=json.dumps(messages[1:],ensure_ascii=False)
    assert 'màu xanh' not in data
    assert 'Cá heo' in data
    assert 'màu xanh' in json.dumps(runtime_messages('Tôi thích gì?',context,Settings(fast_router=True)),ensure_ascii=False)


def test_cartoon_tts_processes_pitch_and_caches_by_style(tmp_path,monkeypatch):
    from ai.tts_engine import piper_audio,synthesize
    from types import SimpleNamespace
    class Voice:
        def synthesize_wav(self,text,wav):
            wav.setparams((1,2,22050,0,'NONE','not compressed'))
            wav.writeframes(b'\1\0'*2205)
    monkeypatch.setattr('ai.tts_engine.piper_voice',lambda _:Voice())
    filters=[]
    def process(args,**kwargs):
        filters.append(args[args.index('-af')+1])
        # ffmpeg's streaming WAV marks data size unknown; it must be rewritten.
        streamed=bytearray(kwargs['input'])
        streamed[4:8]=b'\xff'*4
        streamed[40:44]=b'\xff'*4
        return SimpleNamespace(stdout=bytes(streamed))
    monkeypatch.setattr('ai.tts_engine.subprocess.run',process)
    piper_audio.cache_clear()
    settings=Settings(tts_backend='piper',tts_style='cartoon')
    synthesize('Xin chào',str(tmp_path/'cartoon.wav'),settings)
    synthesize('Xin chào',str(tmp_path/'repeat.wav'),settings)
    synthesize('Xin chào',str(tmp_path/'natural.wav'),replace(settings,tts_style='natural'))
    assert len(filters)==1 and 'pitch=1.28' in filters[0] and 'tempo=1.04' in filters[0]
    with wave.open(str(tmp_path/'cartoon.wav')) as wav:
        assert wav.getnframes()==2205
    piper_audio.cache_clear()
