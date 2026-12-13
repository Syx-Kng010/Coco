#!/usr/bin/env python3
"""Train a small command language model without reading evaluation recordings.

This trains decoder word statistics, not Whisper's acoustic weights.
"""
import argparse
import hashlib
import itertools
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ai.stt_decoder import WordLanguageModel


def training_sentences():
    homes = [f'{verb} {device}{room}' for verb, device, room in itertools.product(
        ('bật', 'tắt'), ('đèn', 'quạt'), ('', ' phòng khách', ' phòng ngủ'))]
    moves = [f'{verb} {amount} {unit}' for verb, amount, unit in itertools.product(
        ('tiến', 'tiến lên', 'đi tới', 'lùi', 'lùi lại'),
        ('1', '2', '3', '5', '10', '15', '20', '25', '30', '50', '75', '100', '0,5', '2,5', 'một', 'hai', 'ba', 'mười'),
        ('cm', 'xăng ti mét'))]
    turns = [f'{verb} {angle} độ' for verb, angle in itertools.product(
        ('quay trái', 'quay phải', 'xoay trái', 'xoay phải'), ('15', '30', '45', '60', '90', '120', '180'))]
    other = ['bật camera', 'tắt camera', 'mở cửa', 'đóng cửa', 'dừng lại',
             'kiểm tra nhiệt độ', 'kiểm tra độ ẩm', 'mấy giờ rồi', 'xin chào',
             'bạn tên là gì', 'cảm ơn', 'xoay tại chỗ một vòng', 'lùi lại một chút']
    commands = homes + moves + turns + other
    sentences = [f'{wake}{command}' for wake, command in itertools.product(('', 'Coco ', 'Cô cô '), commands)]
    sentences += [f'Coco {left} và {right}' for left, right in itertools.product(homes + other[:4], repeat=2)]
    # Independent combinations; no exact evaluation transcripts are imported.
    sentences += [f'Coco {left} và {right}' for left, right in itertools.product(moves[::8], homes)]
    return sentences


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'config/stt/command-lm.json')
    args = parser.parse_args()
    sentences = training_sentences()
    corpus = '\n'.join(sentences) + '\n'
    model = WordLanguageModel.train(sentences)
    model['training'] = {'source': 'scripts/train_stt_lm.py independent command grammar',
                         'sentences': len(sentences), 'corpus_sha256': hashlib.sha256(corpus.encode()).hexdigest(),
                         'evaluation_audio_used': False, 'acoustic_weights_updated': False}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(model, ensure_ascii=False, indent=2) + '\n')
    args.output.with_suffix('.txt').write_text(corpus)
    print(json.dumps(model['training']))


if __name__ == '__main__':
    main()
