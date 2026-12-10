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
    return bool(re.search(r"\b(nhin|camera|thay gi|nhan dien|cam gi|vat gi|anh nay|hinh nay)\b", text))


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
        example = {"schema_version": "1.0", "intent": "robot_control", "commands": [
            {"target": "robot", "device": "drive", "action": "backward", "parameters": {}}
        ], "response": "Mình sẽ lùi lại."}
        prompt += "\n<example><user>Lùi lại</user><assistant>" + escape(
            json.dumps(example, ensure_ascii=False)) + "</assistant></example>"
    # Dynamic data stays in a separate user message, not in trusted instructions.
    return [{"role": "system", "content": prompt},
            {"role": "user", "content": json.dumps({"request": transcript, "context": context}, ensure_ascii=False)}]
