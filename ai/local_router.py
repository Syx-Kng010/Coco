"""Deterministic paths for explicit commands and factual local context."""
from datetime import datetime
import re
from ai.commands import clean, output, parse_commands
from ai.prompt_builder import vision_requested
from ai.conversation_memory import memory_reply


def resolve_local(text, context):
    remembered = memory_reply(text, context)
    if remembered:
        return remembered
    command_text = clean(text)
    proposal = parse_commands(text)
    if proposal:
        return proposal
    if re.match(r'^(?:bat|tat|mo|dong|tien|lui|di|quay|xoay|re|dung)\b', command_text):
        # Unresolved actuator requests must never become an LLM promise to act.
        message = ('Bạn nói riêng “bật camera”, rồi hỏi về hình ảnh nhé. Coco chưa di chuyển.'
                   if vision_requested(text) else
                   'Coco chưa thực hiện lệnh này. Bạn nói rõ thiết bị, hướng và khoảng cách nhé.')
        return output('clarification', response=message)
    if vision_requested(text):
        labels = list(dict.fromkeys(d['label'] for d in context.get('detections', [])))
        message = ('Coco thấy: ' + ', '.join(labels) + '.' if labels else
                   'Bạn gọi cô cô rồi nói bật camera trước nhé.' if not context.get('camera', {}).get('active') else
                   'Coco chưa nhận ra vật rõ ràng. Bạn đưa vật gần hơn nhé.')
        return output('conversation', response=message)
    text = clean(text)
    if re.search(r'\b(may gio|bay gio la|gio roi)\b', text):
        now = datetime.fromisoformat(context['local_time'])
        return output('conversation', response=f'Bây giờ là {now.hour} giờ {now.minute:02d} phút.')
    if re.search(r'\b(thoi tiet|nhiet do|do am|pin)\b', text):
        return output('conversation', response='Coco chưa có dữ liệu cảm biến này trong mô phỏng.')
    if re.search(r'\b(den|quat|cua)\b', text) and re.search(r'\b(dang|kiem tra|do sang|bao nhieu)\b', text):
        device = 'light' if 'den' in text else 'fan' if 'quat' in text else 'door'
        room = 'bedroom' if 'phong ngu' in text else 'living_room'
        data = context['state']['smart_home'].get(f'{device}:{room}')
        if not data:
            return output('conversation', response='Chưa có thiết bị đó trong mô phỏng.')
        if 'do sang' in text and 'brightness_percent' in data:
            return output('conversation', response=f"Độ sáng hiện là {data['brightness_percent']} phần trăm.")
        return output('conversation', response='Thiết bị đang ' + {'on': 'bật', 'off': 'tắt', 'open': 'mở', 'close': 'đóng'}[data['state']] + '.')
    if text in ('xin chao', 'chao', 'chao ban', 'ban la ai'):
        return output('conversation', response='Chào bạn, mình là Coco, robot quản gia trong mô phỏng.')
    return parse_commands(text)
