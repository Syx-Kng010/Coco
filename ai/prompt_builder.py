import json
import re
import unicodedata
from xml.sax.saxutils import escape

from config.settings import ROOT

PROMPTS = ROOT / "config/prompts"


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
    if re.search(r"\b(den|quat|cua)\b", text):
        modules.append("smart_home")
    if vision_requested(text):
        modules.append("vision")
    return modules or ["conversation", "clarification"]


def build_messages(transcript: str, context: dict, variant: str = "xml") -> list[dict]:
    if variant in {"vietnamese", "compact"}:
        return [{"role": "system", "content": (PROMPTS / ("compact.txt" if variant == "compact" else "vietnamese.txt")).read_text().strip()},
                {"role": "user", "content": json.dumps({"request": transcript, "context": context}, ensure_ascii=False)}]
    base = (PROMPTS / "base.txt").read_text(encoding="utf-8").strip()
    modules = "\n".join((PROMPTS / f"modules/{name}.txt").read_text(encoding="utf-8").strip()
                        for name in select_modules(transcript))
    if variant == "plain":
        prompt = base + "\n" + modules
    elif variant in {"xml", "xml_examples"}:
        prompt = f"<system><rules>{escape(base)}</rules><modules>{escape(modules)}</modules></system>"
    else:
        raise ValueError("Unknown prompt variant")
    if variant == "xml_examples":
        examples = [
            ("Lùi lại", "robot_control", [{"target": "robot", "device": "drive", "action": "backward", "parameters": {}}], "Mình sẽ lùi lại."),
            ("Bật đèn phòng ngủ", "smart_home_control", [{"target": "smart_home", "device": "light", "action": "on", "parameters": {"room": "bedroom"}}], "Mình sẽ bật đèn phòng ngủ."),
            ("Bạn là ai?", "conversation", [], "Mình là Coco."),
            ("Đừng tiến lên", "clarification", [], "Mình sẽ không di chuyển."),
            ("Bay lên", "unsupported", [], "Mình chưa hỗ trợ bay."),
        ]
        prompt += "\n<examples>"
        for request, intent, commands, response in examples:
            example = {"schema_version": "1.0", "intent": intent, "commands": commands, "response": response}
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
        messages[0]["content"] = (PROMPTS / "fallback.txt").read_text().strip()
    history=[]
    for turn in conversation.get('recent_turns',[]):
        if not personal and re.search(r'\b(?:toi|minh|to)\b.*\b(?:ten|thich)\b|\bten (?:cua )?toi\b',normalize(turn['user'])):
            continue
        history.extend([{'role':'user','content':turn['user']},
                        {'role':'assistant','content':json.dumps({'schema_version':'1.0',
                            'intent':'conversation','commands':[], 'response':turn['assistant']},ensure_ascii=False)}])
    messages[1:1]=history
    return messages
