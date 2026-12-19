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
    if re.search(r'\b(thoi tiet|pin)\b', text):
        return output('conversation', response='Coco chưa có dữ liệu này.')
    if re.search(r'\b(nhiet do|do am|muc nuoc|bon nuoc|be nuoc|luu luong|do sang|anh sang|cua|den|quat|o cam|may bom|bom|tu dong)\b', text) and re.search(r'\b(dang|kiem tra|do sang|bao nhieu|trang thai|the nao|khong)\b', text):
        sensors = context['state'].get('sensors', {})
        extra = context['state'].get('environment_extra', {})
        if any(w in text for w in ('nhiet do', 'do am')):
            reading = sensors.get('environment_sensor', {'value': None, 'status': 'unavailable'})
            if reading.get('status') != 'ok' or reading.get('value') is None:
                return output('conversation', response='Coco chưa có dữ liệu nhiệt độ tin cậy.')
            hum = extra.get('humidity')
            hum_txt = f", độ ẩm {int(round(hum))}%" if isinstance(hum, (int, float)) else ""
            return output('conversation', response=f"Nhiệt độ trong nhà hiện là {reading['value']}°C{hum_txt}.")
        if any(w in text for w in ('muc nuoc', 'bon nuoc', 'be nuoc')):
            reading = sensors.get('tank_distance_sensor', {'value': None, 'status': 'unavailable'})
            if reading.get('status') != 'ok' or reading.get('value') is None:
                return output('conversation', response='Coco chưa có dữ liệu cảm biến mực nước tin cậy.')
            cm = reading['value']
            pct = max(0, min(100, round((1 - cm / 25.0) * 100)))
            return output('conversation', response=f"Mực nước bể hiện khoảng {pct}% (cách mặt nước {cm} cm).")
        if 'luu luong' in text:
            reading = sensors.get('flow_sensor', {'value': None, 'status': 'unavailable'})
            if reading.get('status') != 'ok' or reading.get('value') is None:
                return output('conversation', response='Coco chưa có dữ liệu cảm biến lưu lượng tin cậy.')
            return output('conversation', response=f"Lưu lượng nước hiện là {reading['value']} lít/phút.")
        if any(w in text for w in ('do sang', 'anh sang')):
            reading = sensors.get('light_sensor', {'value': None, 'status': 'unavailable'})
            if reading.get('status') != 'ok' or reading.get('value') is None:
                return output('conversation', response='Coco chưa có dữ liệu cảm biến ánh sáng tin cậy.')
            label = 'đang sáng' if reading['value'] == 0 else 'đang tối'
            return output('conversation', response=f"Môi trường hiện {label}.")
        actuator_map = (
            (('cua',), 'door_servo', 'Cửa'),
            (('den',), 'main_light', 'Đèn chính'),
            (('quat',), 'fan', 'Quạt mát'),
            (('o cam',), 'outlet', 'Ổ cắm'),
            (('bom',), 'water_pump', 'Máy bơm'),
            (('tu dong',), 'auto_mode', 'Chế độ tự động'),
        )
        for words, key, label in actuator_map:
            if any(w in text for w in words):
                data = context['state']['smart_home'].get(key)
                if not data:
                    return output('conversation', response=f'Chưa có trạng thái {label}.')
                st = data['state']
                vi = {'on': 'bật', 'off': 'tắt', 'open': 'mở', 'closed': 'đóng', 'positioned': f"mở {data.get('angle', 0)} độ"}.get(st, st)
                return output('conversation', response=f"{label} hiện đang {vi}.")
    if re.search(r'\b(nhiet do|do am)\b', text):
        reading = context['state'].get('sensors', {}).get('environment_sensor', {'value': None, 'status': 'unavailable'})
        if reading.get('status') == 'ok' and reading.get('value') is not None:
            hum = context['state'].get('environment_extra', {}).get('humidity')
            hum_txt = f", độ ẩm {int(round(hum))}%" if isinstance(hum, (int, float)) else ""
            return output('conversation', response=f"Nhiệt độ trong nhà hiện là {reading['value']}°C{hum_txt}.")
        return output('conversation', response='Coco chưa có dữ liệu cảm biến nhiệt độ tin cậy.')
    if text in ('xin chao', 'chao', 'chao ban', 'ban la ai'):
        return output('conversation', response='Chào bạn, mình là Coco, robot quản gia trong mô phỏng.')
    return parse_commands(text)
