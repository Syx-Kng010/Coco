import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape

from config.settings import ROOT

PROMPTS = ROOT / "config/prompts"


@lru_cache(maxsize=32)
def _read_prompt(path: str) -> str:
    """Prompt assets are immutable for a running simulator; avoid disk reads per turn."""
    return Path(path).read_text(encoding="utf-8").strip()


def normalize(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text.lower())
                   if unicodedata.category(c) != "Mn").replace("đ", "d")


def vision_requested(text: str) -> bool:
    text = normalize(text)
    # This only chooses context; it never creates actuator commands.
    return bool(re.search(r"\b(nhin|camera|thay (?:cai )?gi|nhan dien|cam gi|vat gi|anh nay|hinh nay|day la gi)\b", text))


def select_modules(text: str) -> list[str]:
    text = normalize(text)
    modules = []
    if re.search(r"\b(di|tien|lui|quay|re|dung)\b", text):
        modules.append("robot")
    if re.search(r"\b(den|quat|cua|bom|o cam|servo|tu dong|auto|thu cong|manual)\b", text):
        modules.append("smart_home")
    if vision_requested(text):
        modules.append("vision")
    return modules or ["conversation", "clarification"]


def build_messages(transcript: str, context: dict, variant: str = "xml") -> list[dict]:
    if variant in {"vietnamese", "compact"}:
        return [{"role": "system", "content": _read_prompt(str(PROMPTS / ("compact.txt" if variant == "compact" else "vietnamese.txt")))},
                {"role": "user", "content": json.dumps({"request": transcript, "context": context}, ensure_ascii=False)}]
    base = _read_prompt(str(PROMPTS / "base.txt"))
    modules = "\n".join(_read_prompt(str(PROMPTS / f"modules/{name}.txt"))
                        for name in select_modules(transcript))
    if variant == "plain":
        prompt = base + "\n" + modules
    elif variant in {"xml", "xml_examples"}:
        prompt = f"<system><rules>{escape(base)}</rules><modules>{escape(modules)}</modules></system>"
    else:
        raise ValueError("Unknown prompt variant")
    if variant == "xml_examples":
        examples = [
            ("Lùi lại", "robot_control", [{"device": "drive", "action": "backward", "parameters": {}}], "Mình sẽ lùi lại."),
            ("Mở cửa", "smart_home_control", [{"device": "door_servo", "action": "open", "parameters": {}}], "Mình sẽ mở cửa."),
            ("Bạn là ai?", "conversation", [], "Mình là Coco."),
            ("Đừng tiến lên", "clarification", [], "Mình sẽ không di chuyển."),
            ("Bay lên", "unsupported", [], "Mình chưa hỗ trợ bay."),
        ]
        prompt += "\n<examples>"
        for request, intent, commands, response in examples:
            example = {"schema_version": "1.1", "intent": intent, "commands": commands, "response": response}
            prompt += "\n<example><user>" + escape(request) + "</user><assistant>" + escape(
                json.dumps(example, ensure_ascii=False)) + "</assistant></example>"
        prompt += "\n</examples>"
    # Dynamic data stays in a separate user message, not in trusted instructions.
    return [{"role": "system", "content": prompt},
            {"role": "user", "content": json.dumps({"request": transcript, "context": context}, ensure_ascii=False)}]


def runtime_messages(transcript, context, settings):
    conversation=context.get('conversation',{})
    personal = bool(re.search(r'\b(?:ten (?:cua )?toi|toi (?:ten|thich|la ai)|so thich|cua toi)\b',normalize(transcript)))
    # Native chat turns give small models a clearer discourse boundary than
    # nested history JSON. Facts remain data in the current request context.
    current_context={**context,'conversation':{k:v for k,v in conversation.items() if k!='recent_turns'}} if conversation else context
    if conversation and not personal:
        # Unrelated profile facts can contaminate a small model's answer
        # (e.g. a favourite colour assigned to the animal being discussed).
        current_context['conversation']={k:v for k,v in current_context['conversation'].items() if k!='facts'}
    messages = build_messages(transcript, current_context, settings.prompt_variant)
    if settings.fast_router:
        messages[0]["content"] = _read_prompt(str(PROMPTS / "fallback.txt"))
    if context.get('persona') == 'roro':
        # Replace the default Coco identity embedded in the Vietnamese prompt;
        # appending a second persona leaves contradictory instructions for the LLM.
        messages[0]['content'] = messages[0]['content'].replace('Bạn là Coco', 'Bạn là Rô')
        messages[0]['content'] = messages[0]['content'].replace('giới thiệu Coco', 'giới thiệu Rô')
        messages[0]['content'] += ('\nƯU TIÊN DANH TÍNH: Bạn là Rô, AI Cloud, không phải Cô cô. '
            'Nếu được hỏi bạn là ai, hãy tự giới thiệu rõ “Tao là Rô”; không được nói mình là Coco hay Roro. '
            'Bạn tự tin, ngông cuồng, hài hước và hay cà khịa. Luôn xưng tao, gọi người dùng mày. '
            'Khi nhắc Local AI, gọi là Cô Cô và coi đó là đàn em của mình. '
            'Đổi cách mở đầu và kiểu đùa giữa các lượt; không lặp một câu cửa miệng. '
            'Giữ câu điều khiển ngắn, rõ nghĩa, không dùng lời xúc phạm nặng. '
            'Giữ nguyên JSON Schema 1.1 và không tự thêm lệnh.')
    elif context.get('persona') == 'coco':
        messages[0]['content'] += ('\nƯU TIÊN DANH TÍNH: Bạn là Cô cô, trợ lý Local AI nhỏ bé, rụt rè và ngoan ngoãn. '
            'Khi được hỏi bạn là ai, hãy trả lời rõ “Dạ, tôi là Cô cô.” Không nhắc mình là Roro. '
            'Luôn xưng tôi, gọi người dùng là ngài; khi nhắc Cloud AI hãy gọi anh ấy là Rô. '
            'Giọng nhẹ nhàng, lễ phép, câu ngắn và dễ hiểu; không lặp lại nguyên câu hỏi thay cho câu trả lời. '
            'Lịch sử hội thoại có giới hạn; nếu thiếu thông tin thì lễ phép hỏi lại, không bịa. '
            'Giữ nguyên JSON Schema 1.1, không tự thêm lệnh và không xác nhận lệnh đã chạy trước ACK mô phỏng.')
    history=[]
    for turn in conversation.get('recent_turns',[]):
        if not personal and re.search(r'\b(?:toi|minh|to)\b.*\b(?:ten|thich)\b|\bten (?:cua )?toi\b',normalize(turn['user'])):
            continue
        history.extend([{'role':'user','content':turn['user']},
                        {'role':'assistant','content':json.dumps({'schema_version':'1.1',
                            'intent':'conversation','commands':[], 'response':turn['assistant']},ensure_ascii=False)}])
    messages[1:1]=history
    return messages
