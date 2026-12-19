from ai.conversation_memory import ConversationMemory, PersonaMemory
from ai.prompt_builder import runtime_messages
from ai.voice_gate import VoiceGate
from config.settings import Settings


def test_voice_gate_uses_separate_coco_and_roro_wake_words():
    gate = VoiceGate(clock=lambda: 1)
    assert gate.accept('Rô rô, bật đèn', 'cloud')['command'] == 'bật đèn'
    gate.complete()
    assert not gate.accept('Cô cô, bật đèn', 'cloud')['accepted']
    assert gate.accept('Cô cô, bật đèn', 'local')['command'] == 'bật đèn'
    gate.complete()
    assert not gate.accept('Rô rô, bật đèn', 'local')['accepted']


def test_persona_memories_do_not_share_turns_or_facts():
    local, cloud = ConversationMemory(), ConversationMemory()
    memory = PersonaMemory(':memory:', local=local, cloud=cloud)
    profile = ['local']
    memory.backend = lambda: profile[0]
    local.observe('Tôi tên là An')
    profile[0] = 'cloud'
    assert memory.snapshot()['facts'] == {}
    cloud.observe('Tôi tên là Bình')
    profile[0] = 'local'
    assert memory.snapshot()['facts']['user_name'] == 'An'
    profile[0] = 'cloud'
    assert memory.snapshot()['facts']['user_name'] == 'Bình'
    memory.close()


def test_local_persona_prompt_uses_coco_name_and_refers_to_roro_as_ro():
    messages = runtime_messages('Bạn là ai?', {'persona': 'coco'},
                                Settings(prompt_variant='vietnamese', fast_router=True))
    prompt = messages[0]['content']
    assert 'Bạn là Cô cô' in prompt
    assert 'Dạ, tôi là Cô cô.' in prompt
    assert 'gọi anh ấy là Rô' in prompt
