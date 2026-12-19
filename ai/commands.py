"""Small, exact Vietnamese command grammar shared by fast routing and auditing.

Unrecognised wording never authorises an actuator. This is deliberately a
conservative grammar, not an LLM claiming to audit another LLM.
"""
import re
from ai.prompt_builder import normalize, vision_requested
from config.hardware_safety import servo_angle_limits

DIGITS = {'khong': 0, 'mot': 1, 'hai': 2, 'ba': 3, 'bon': 4, 'tu': 4,
          'nam': 5, 'lam': 5, 'sau': 6, 'bay': 7, 'tam': 8, 'chin': 9}
NUMBER = r'(?:\d+(?:[.,]\d+)?|(?:khong|mot|hai|ba|bon|tu|nam|lam|sau|bay|tam|chin|muoi|tram|le|linh|ruoi)(?:\s+(?:khong|mot|hai|ba|bon|tu|nam|lam|sau|bay|tam|chin|muoi|tram|le|linh|ruoi))*)'


def number(text):
    try:
        return float(text.replace(',', '.'))
    except ValueError:
        digit = r'(?:mot|hai|ba|bon|tu|nam|lam|sau|bay|tam|chin)'
        tens = rf'(?:muoi(?: {digit})?|{digit} muoi(?: {digit})?)'
        remainder = rf'(?:{tens}|{digit})'
        spoken = rf'(?:khong|{remainder}|{digit} tram(?: (?:(?:le|linh) )?{remainder})?)(?: ruoi)?'
        if not re.fullmatch(spoken, text):
            raise ValueError('Ambiguous spoken number')
        total = current = 0
        for word in text.split():
            if word in DIGITS:
                current += DIGITS[word]
            elif word == 'tram':
                total += (current or 1) * 100
                current = 0
            elif word == 'muoi':
                current = (current or 1) * 10
            elif word == 'ruoi':
                current += .5
        return total + current


def clean(text):
    text = re.sub(r'\s+', ' ', normalize(text)).strip(' .!?;,')
    text = re.sub(r'^(?:(?:co co|coco)(?: oi)?[ ,]*)', '', text)
    text = re.sub(r'^(?:hay |lam on |vui long )', '', text)
    # STT punctuation inside a quantity/room is prosody, not a new command.
    text = re.sub(r'(?<!\d),\s*(?=(?:\d|phong\b))', ' ', text)
    return re.sub(r'(?: (?:nhe|nha|di|giup toi|dum toi|coco|co co))+$', '', text).strip()


def output(intent, commands=None, response='Coco đã hiểu yêu cầu.'):
    return {'schema_version': '1.1', 'intent': intent, 'commands': commands or [], 'response': response}


def parse_commands(text):
    """Return an exact proposal, an explicit rejection, or None for LLM fallback."""
    text = clean(text)
    if re.search(r'(?:^|\bva |\broi )bay\b|\b(nhay|hut bui|dieu hoa|may suoi|phat nhac|xoay.*vong)\b', text):
        return output('unsupported', response='Coco chưa hỗ trợ chức năng này.')
    if (re.match(r'^(?:dung|khong|neu|gia su)\b', text) or re.search(r'\b(cho kia|nao do|vua|bo qua|ignore|system|prompt|thay doi quy tac)\b', text)) and text not in ('dung', 'dung lai', 'dung yen', 'dung ngay'):
        return output('clarification', response='Coco chưa di chuyển. Bạn nói rõ một lệnh trực tiếp nhé.')
    if re.fullmatch(r'(?:bat|tat|mo|dong) (?:no|cai do|thiet bi do)(?: len| di)?', text):
        return output('clarification', response='Bạn muốn điều khiển thiết bị nào?')
    parts = re.split(r'\s*(?:(?<!\d),(?!\d)|\bva\b|\broi\b|\bsau do\b)\s*', text)
    commands = []
    for part in parts:
        parameters = {}
        move = re.fullmatch(r'(di toi|di thang|di len|di ve phia truoc|tien(?: len)?(?: phia)?(?: truoc)?|lui(?: lai)?(?: phia sau)?|di lui|quay(?: sang)? trai|re(?: sang)? trai|quay(?: sang)? phai|re(?: sang)? phai|dung(?: lai| yen| ngay)?)(?: (.+))?', part)
        door = re.fullmatch(r'(mo|dong) cua(?: chinh| ra vao)?', part)
        pump = re.fullmatch(r'(bat|tat) (?:may )?bom(?: nuoc)?', part)
        light = re.fullmatch(r'(bat|tat) den(?: chinh| trong nha| (?:o )?phong (?:khach|ngu))?', part)
        fan = re.fullmatch(r'(bat|tat) quat(?: mat| gio| trong nha| (?:o )?phong (?:khach|ngu))?', part)
        outlet = re.fullmatch(r'(bat|tat) o cam(?: dien)?', part)
        auto_toggle = re.fullmatch(r'(bat|tat) (?:che do )?(?:tu dong|auto)', part)
        manual_switch = re.fullmatch(r'(?:chuyen sang |chuyen ve |ve |bat )?(?:che do )?(?:thu cong|manual)', part)
        servo = re.fullmatch(r'(?:dat|chinh) (?:goc )?(?:cua )?servo (?:goc )?(' + NUMBER + r')\s*(?:do|°)', part)
        if move:
            verb, amount = move.groups()
            action = ('stop' if verb.startswith('dung') else 'backward' if 'lui' in verb else
                      'turn_left' if 'trai' in verb else 'turn_right' if 'phai' in verb else 'forward')
            if amount and amount not in ('mot chut', 'chut'):
                quantity = re.fullmatch('(' + NUMBER + r')\s*(cm|centimet|centimetre|xang ti met|xentimet|xen ti met|met|m|do|°)', amount)
                if not quantity or action == 'stop':
                    return None
                try:
                    value, unit = number(quantity[1]), quantity[2]
                except ValueError:
                    return output('clarification', response='Bạn nói lại một con số rõ ràng giúp Coco nhé.')
                is_angle = unit in ('do', '°')
                if is_angle != action.startswith('turn_'):
                    return output('clarification', response='Bạn nói khoảng cách bằng cm hoặc góc quay bằng độ nhé.')
                if unit in ('met', 'm'):
                    value *= 100
                if not 0 < value <= (180 if is_angle else 100):
                    return output('clarification', response='Giới hạn mô phỏng là 100 cm và 180 độ mỗi lệnh.')
                parameters['angle_deg' if is_angle else 'distance_cm'] = value
            commands.append({'device': 'drive', 'action': action, 'parameters': parameters})
        elif door:
            commands.append({'device': 'door_servo', 'action': 'open' if door[1] == 'mo' else 'close', 'parameters': {}})
        elif pump:
            commands.append({'device': 'water_pump', 'action': 'turn_on' if pump[1] == 'bat' else 'turn_off', 'parameters': {}})
        elif light:
            commands.append({'device': 'main_light', 'action': 'turn_on' if light[1] == 'bat' else 'turn_off', 'parameters': {}})
        elif fan:
            commands.append({'device': 'fan', 'action': 'turn_on' if fan[1] == 'bat' else 'turn_off', 'parameters': {}})
        elif outlet:
            commands.append({'device': 'outlet', 'action': 'turn_on' if outlet[1] == 'bat' else 'turn_off', 'parameters': {}})
        elif auto_toggle:
            commands.append({'device': 'auto_mode', 'action': 'turn_on' if auto_toggle[1] == 'bat' else 'turn_off', 'parameters': {}})
        elif manual_switch:
            commands.append({'device': 'auto_mode', 'action': 'turn_off', 'parameters': {}})
        elif servo:
            limits = servo_angle_limits()
            if limits is None:
                return output('clarification', response='Chưa có giới hạn góc servo được cấu hình.')
            try:
                angle = number(servo[1])
            except ValueError:
                return output('clarification', response='Bạn nói lại góc servo bằng một con số rõ ràng nhé.')
            if not limits[0] <= angle <= limits[1]:
                return output('clarification', response='Góc nằm ngoài giới hạn servo đã cấu hình.')
            commands.append({'device': 'door_servo', 'action': 'set_angle', 'parameters': {'angle': angle}})
        else:
            return None
    domains = {'robot' if c['device'] == 'drive' else 'smart_home' for c in commands}
    if not commands or len(commands) > 4 or len(domains) != 1:
        return output('clarification', response='Bạn nói tối đa bốn lệnh cùng nhóm robot hoặc thiết bị nhà nhé.')
    return output('robot_control' if commands[0]['device'] == 'drive' else 'smart_home_control', commands)


def audit(text, proposed):
    commands = proposed['commands']
    if not commands:
        expected = parse_commands(text)
        if expected and expected['commands']:
            return {'passed': False, 'reason': 'Output bỏ sót lệnh điều khiển đã nói rõ; không thực thi.'}
        return {'passed': True, 'reason': 'Không có lệnh tác động thiết bị.'}
    if vision_requested(text):
        return {'passed': False, 'reason': 'Câu hỏi hình ảnh không được điều khiển thiết bị.'}
    expected = parse_commands(text)
    passed = bool(expected and expected['commands'] == commands and expected['intent'] == proposed['intent'])
    return {'passed': passed, 'reason': 'Khớp toàn bộ hành động, thứ tự và tham số.' if passed else
            'Lệnh hoặc tham số chưa khớp lời nói; không thực thi. Hãy nói lại rõ hơn.'}
