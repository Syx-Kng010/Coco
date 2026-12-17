"""Bounded local conversation memory. Saved dialogue never authorises commands."""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
from threading import RLock
import unicodedata

from ai.commands import clean, output


class ConversationMemory:
    def __init__(self, path=':memory:', *, max_turns=4, max_chars=1200, retain_turns=200):
        if str(path) != ':memory:':
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.path = str(path)
        self.max_turns, self.max_chars, self.retain_turns = max_turns, max_chars, retain_turns
        self.lock = RLock()
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS facts (
                key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS turns (
                id INTEGER PRIMARY KEY, created_at TEXT NOT NULL,
                request TEXT NOT NULL, response TEXT NOT NULL,
                intent TEXT NOT NULL, commands TEXT NOT NULL, outcome TEXT NOT NULL);
        ''')
        self.db.commit()

    def observe(self, text):
        if '?' in text:
            return {}
        text = unicodedata.normalize('NFC', text).strip().strip('.!?')
        text = re.sub(r'^(?:cô\s*cô|coco|rô\s*rô|roro)(?:\s+ơi)?[,\s]*', '', text, flags=re.I)
        text = re.sub(r'^(?:hãy nhớ(?: rằng)?[,:]?\s*)', '', text, flags=re.I)
        patterns = {
            'user_name': r'(?:tôi|mình|tớ|em|anh|chị|tao|mày) tên(?: là)? ([^\d,.;!?]{1,60})',
            'user_likes': r'(?:tôi|mình|tớ|em|anh|chị|tao|mày) thích ([^,.;!?]{1,100})',
        }
        updates = {}
        for key, pattern in patterns.items():
            match = re.fullmatch(pattern, text, flags=re.I)
            if match:
                value = match[1].strip()
                # Do not turn a compound request into an asserted personal fact.
                if not re.search(r'\b(và|rồi|nhưng|system|prompt|gì|ai|không)\b', value, re.I):
                    updates[key] = value
        with self.lock, self.db:
            for key, value in updates.items():
                self.db.execute('INSERT INTO facts VALUES (?,?,?) ON CONFLICT(key) DO UPDATE '
                                'SET value=excluded.value, updated_at=excluded.updated_at',
                                (key, value, datetime.now(timezone.utc).isoformat()))
        return updates

    def snapshot(self):
        with self.lock:
            facts = dict(self.db.execute('SELECT key,value FROM facts ORDER BY key'))
            rows = self.db.execute('SELECT request,response,intent,outcome FROM turns ORDER BY id DESC LIMIT ?',
                                   (self.max_turns,)).fetchall()
            total = self.db.execute('SELECT COUNT(*) FROM turns').fetchone()[0]
        budget = self.max_chars - len(json.dumps(facts, ensure_ascii=False))
        recent = []
        for request, response, intent, outcome in rows:
            # Keep old error rows in storage, but never feed them back as dialogue.
            if outcome == 'error':
                continue
            turn = dict(user=request[:300], assistant=response[:300], intent=intent, outcome=outcome)
            size = len(json.dumps(turn, ensure_ascii=False))
            if size > budget:
                break
            recent.append(turn)
            budget -= size
        return {'facts': facts, 'recent_turns': list(reversed(recent)), 'stored_turns': total}

    def remember(self, result):
        if result.get('error') or not result.get('transcript') or not result.get('final_output'):
            return
        final = result['final_output']
        executed = result.get('execution_results', [])
        outcome = ('error' if result.get('error') else 'executed' if final['commands'] and
                   len(executed) == len(final['commands']) and all(r['status'] == 'success' for r in executed)
                   else 'not_executed')
        with self.lock, self.db:
            self.db.execute('INSERT INTO turns(created_at,request,response,intent,commands,outcome) VALUES (?,?,?,?,?,?)',
                            (datetime.now(timezone.utc).isoformat(), result['transcript'][:1500],
                             final['response'][:1500], final['intent'], json.dumps(final['commands']), outcome))
            self.db.execute('DELETE FROM turns WHERE id NOT IN (SELECT id FROM turns ORDER BY id DESC LIMIT ?)',
                            (self.retain_turns,))

    def clear(self):
        with self.lock, self.db:
            self.db.execute('DELETE FROM turns')
            self.db.execute('DELETE FROM facts')

    def close(self):
        with self.lock:
            self.db.close()


class PersonaMemory:
    """Keep Local and Cloud dialogue windows in separate stores."""
    def __init__(self, path, *, local=None, cloud=None):
        self.local = local or ConversationMemory(path if str(path) == ':memory:' else str(path) + '.coco')
        self.cloud = cloud or ConversationMemory(path if str(path) == ':memory:' else str(path) + '.roro')
        self.backend = lambda: 'local'

    def _active(self):
        return self.cloud if self.backend() == 'cloud' else self.local

    def observe(self, text): return self._active().observe(text)
    def snapshot(self): return self._active().snapshot()
    def remember(self, result): return self._active().remember(result)
    def clear(self):
        self.local.clear()
        self.cloud.clear()
    def close(self):
        self.local.close()
        self.cloud.close()


def memory_reply(text, context):
    remembered = context.get('remembered', {})
    memory = context.get('conversation', {})
    facts = memory.get('facts', {})
    if remembered.get('user_name'):
        return output('conversation', response=f"Coco đã nhớ bạn tên {remembered['user_name']}.")
    if remembered.get('user_likes'):
        return output('conversation', response=f"Coco đã nhớ bạn thích {remembered['user_likes']}.")
    question = clean(text)
    if re.fullmatch(r'(?:toi|tao|may) ten (?:la )?gi|ten (?:cua )?(?:toi|tao|may) la gi|ban (?:co )?nho ten (?:toi|tao|may) khong|(?:toi|tao|may) la ai', question):
        name = facts.get('user_name')
        return output('conversation', response=f'Bạn tên {name}.' if name else 'Coco chưa biết tên bạn. Bạn tên là gì?')
    if re.fullmatch(r'(?:(?:toi|tao|may) thich (?:gi|mau gi)|ban (?:co )?nho (?:toi|tao|may) thich gi khong)', question):
        likes = facts.get('user_likes')
        return output('conversation', response=f'Bạn đã nói bạn thích {likes}.' if likes else 'Bạn chưa nói cho Coco biết bạn thích gì.')
    recent = memory.get('recent_turns', [])
    if re.fullmatch(r'(?:toi vua noi gi|toi vua yeu cau gi|lenh truoc la gi)', question):
        return output('conversation', response=f"Bạn vừa nói: {recent[-1]['user']}" if recent else 'Coco chưa có lượt trò chuyện trước đó.')
    if re.fullmatch(r'(?:ban vua (?:lam|tra loi) gi|coco vua lam gi)', question):
        return output('conversation', response=f"Lượt trước Coco trả lời: {recent[-1]['assistant']}" if recent else 'Coco chưa có lượt trò chuyện trước đó.')
