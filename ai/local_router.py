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
    if re.search(r'\b(den|nhiet do|do am|muc nuoc|bon nuoc|cua|luu luong)\b', text) and re.search(r'\b(dang|kiem tra|do sang|bao nhieu|trang thai)\b', text):
        sensor_name = next((name for words, name in (
            (('do sang', 'den'), 'light_sensor'),
            (('nhiet do', 'do am'), 'environment_sensor'),
            (('muc nuoc', 'bon nuoc'), 'tank_distance_sensor'),
            (('cua',), 'door_distance_sensor'),
            (('luu luong',), 'flow_sensor'),
        ) if any(word in text for word in words)), None)
        if sensor_name:
            reading = context['state'].get('sensors', {}).get(sensor_name, {'value': None, 'status': 'unavailable'})
            if reading.get('status') != 'ok' or reading.get('value') is None:
                return output('conversation', response='Coco chưa có dữ liệu cảm biến tin cậy.')
            return output('conversation', response=f"Giá trị {sensor_name} hiện có là {reading['value']}.")
        if 'quat' in text:
            return output('unsupported', response='Coco không có actuator quạt trong phần cứng đã cấu hình.')
        actuator = 'door_servo' if 'cua' in text else 'water_pump'
        data = context['state']['smart_home'].get(actuator)
        if not data:
            return output('conversation', response='Chưa có trạng thái actuator trong mô phỏng.')
        state = data['state']
        return output('conversation', response=f"Actuator đang {state}.")
    if text in ('xin chao', 'chao', 'chao ban', 'ban la ai'):
        return output('conversation', response='Chào bạn, mình là Coco, robot quản gia trong mô phỏng.')
    return parse_commands(text)
