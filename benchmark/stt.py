"""Compare local STT profiles against numbered, human-annotated recordings.

References are used only for scoring, never supplied to the recognizer.
Run with: python -m benchmark.stt --profiles profiles.json --output results-dir
"""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time
import unicodedata
import wave

import numpy as np

from ai.commands import NUMBER, number
from ai.prompt_builder import normalize
from ai.voice_gate import VoiceGate
from benchmark.performance import ResourceSampler, hardware_info
from config.settings import ROOT, Settings
from evaluation.metrics import percentile, word_error_rate


# Fixed before evaluating any candidate; the remaining five clips are held out.
DEV_IDS = {1, 2, 3, 4, 6, 7, 9, 10, 11, 12}


def canonical(text):
    """Scoring equivalences only: spelling of wake name, numbers and units."""
    text = unicodedata.normalize('NFC', text.lower())
    text = re.sub(r'\b(?:cô\s*cô|co co|coco)\b', 'coco', text)
    text = re.sub(r'\b(?:xăng ti mét|xen ti mét|xentimet|centimet(?:re)?)\b', 'cm', text)
    text = re.sub(r'(\d)[,.](\d)', r'\1.\2', text)
    text = re.sub(r'(\d)(cm|m)\b', r'\1 \2', text)
    # Keep accents in all nonnumeric words; errors in negation/direction matter.
    words = re.findall(r'\d+(?:\.\d+)?|[^\W\d_]+|°', text)
    converted = []
    index = 0
    while index < len(words):
        match = None
        for end in range(min(len(words), index + 8), index, -1):
            phrase = normalize(' '.join(words[index:end]))
            if not re.fullmatch(NUMBER, phrase):
                continue
            try:
                match = (end, format(number(phrase), 'g'))
                break
            except ValueError:
                pass
        if match:
            index, value = match
            converted.append(value)
        else:
            converted.append(words[index])
            index += 1
    return ' '.join(converted)


def critical_terms(text):
    """Ordered action/quantity/device terms, NOT a full intent-accuracy score."""
    text = canonical(text)
    text = re.sub(r'\bđi (?:lên|tới|thẳng)\b', 'tiến', text)
    return re.findall(r'\d+(?:\.\d+)?|\b(?:tiến|lùi|bật|tắt|mở|đóng|xoay|quay|'
                      r'trái|phải|cm|mét|độ|vòng|đèn|quạt|camera|cam|khách|ngủ|'
                      r'nhiệt|ẩm|không|đừng)\b', text)


def load_cases(directory):
    reference_file = directory / 'Exact_Transcript.md'
    references = {}
    for line in reference_file.read_text(encoding='utf-8-sig').splitlines():
        match = re.match(r'^\s*(\d+)\.\s+(.+?)\s*$', line)
        if match:
            key = int(match[1])
            if key in references:
                raise ValueError(f'Duplicate reference: {key}')
            references[key] = match[2]
    files = {int(p.stem): p for p in directory.glob('*.wav') if p.stem.isdigit()}
    if not references or files.keys() != references.keys():
        raise ValueError(f'Audio/reference mismatch: audio={sorted(files)}, references={sorted(references)}')
    return [{'id': key, 'source': str(files[key].resolve()), 'reference': references[key],
             'split': 'dev' if key in DEV_IDS else 'holdout',
             'sha256': hashlib.sha256(files[key].read_bytes()).hexdigest()}
            for key in sorted(files)]


def prepare_audio(case, output, preprocessing):
    destination = output / 'audio' / preprocessing / f"{case['id']}.wav"
    destination.parent.mkdir(parents=True, exist_ok=True)
    filters = {'raw': None, 'bandpass': 'highpass=f=80,lowpass=f=7600',
               'denoise': 'highpass=f=60,afftdn=nf=-25,loudnorm=I=-20:TP=-2:LRA=11',
               'normalize': 'loudnorm=I=-20:TP=-2:LRA=11'}
    if preprocessing not in filters:
        raise ValueError(f'Unknown preprocessing: {preprocessing}')
    command = ['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', case['source']]
    if filters[preprocessing]:
        command += ['-af', filters[preprocessing]]
    command += ['-ac', '1', '-ar', '16000', '-c:a', 'pcm_s16le', str(destination)]
    subprocess.run(command, capture_output=True, check=True, timeout=40)
    with wave.open(str(destination)) as wav:
        samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype='<i2').astype(np.float32) / 32768
    return destination, samples


def summarize(rows):
    times = [r['latency_ms'] for r in rows]
    words = sum(len(re.findall(r'\w+', r['reference'])) for r in rows)
    return {'count': len(rows), 'errors': sum(bool(r['error']) for r in rows),
            'wer': sum(r['wer'] * len(re.findall(r'\w+', r['reference'])) for r in rows) / max(1, words),
            'canonical_mean_wer': sum(r['canonical_wer'] for r in rows) / len(rows),
            'canonical_exact': sum(r['canonical_exact'] for r in rows) / len(rows),
            'critical_terms_exact': sum(r['critical_terms_exact'] for r in rows) / len(rows),
            'wake_recall': sum(r['wake_detected'] for r in rows) / len(rows),
            'p50_ms': percentile(times, .5), 'p95_ms': percentile(times, .95),
            'mean_rtf': sum(r['latency_ms'] / (r['duration_seconds'] * 1000) for r in rows) / len(rows)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, default=ROOT / 'voice_new')
    parser.add_argument('--profiles', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--split', choices=('dev', 'holdout', 'all'), default='dev')
    parser.add_argument('--repeats', type=int, default=1)
    parser.add_argument('--threads', type=int, default=4)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error('--repeats must be positive')
    if args.threads < 1:
        parser.error('--threads must be positive')
    args.output.mkdir(parents=True, exist_ok=True)
    cases = load_cases(args.data)
    profiles = json.loads(args.profiles.read_text())
    artifact_paths = set()
    for profile in profiles:
        model_dir = ROOT / profile['model']
        required = {model_dir / 'config.json', model_dir / 'model.bin'}
        missing = [str(path) for path in required if not path.is_file()]
        if missing:
            raise FileNotFoundError(f"Incomplete CTranslate2 model: {', '.join(missing)}")
        artifact_paths.update(required)
        artifact_paths.update(path for name in ('tokenizer.json', 'vocabulary.json', 'preprocessor_config.json')
                              if (path := model_dir / name).is_file())
    artifact_paths.update(ROOT / profile['decoder_lm'] for profile in profiles if profile.get('decoder_lm'))
    source_paths = [ROOT / name for name in ('benchmark/stt.py', 'ai/stt_decoder.py', 'config/settings.py')]
    hashes = {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
              for path in sorted(artifact_paths | set(source_paths))}
    manifest = {'cases': cases, 'profiles': profiles, 'split': args.split, 'hashes': hashes,
                'repeats': args.repeats, 'threads': args.threads, 'hardware': hardware_info(),
                'note': 'Local CPU, resident model; latency excludes model loading and audio normalization. '
                        'Reference text is never passed to inference. Development split fixed in code.'}
    manifest_path = args.output / 'manifest.json'
    if manifest_path.exists():
        previous = json.loads(manifest_path.read_text())
        for key in ('cases', 'profiles', 'split', 'repeats', 'threads', 'hashes'):
            if key in previous and previous[key] != manifest[key]:
                raise ValueError(f'Resume manifest mismatch: {key}; use a new output directory')
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    selected = [c for c in cases if args.split == 'all' or c['split'] == args.split]
    if not selected:
        raise ValueError('No selected cases')
    summaries = {}
    for profile in profiles:
        name = profile['name']
        destination = args.output / f'{name}.json'
        saved = None
        if destination.exists():
            saved = json.loads(destination.read_text())
            if saved.get('profile') != profile or saved.get('split') != args.split:
                raise ValueError(f'Result/config mismatch: {destination}')
            if saved.get('complete'):
                summaries[name] = saved['summary']
                print('Already complete:', name, flush=True)
                continue
            print('Resuming partial result:', name, len(saved.get('rows', [])), flush=True)
        from faster_whisper import WhisperModel
        start = time.perf_counter()
        if profile.get('encoder_padding') is not None:
            raise ValueError('Short encoder experiment was rejected: severe repetition on dev audio')
        if profile.get('decoder_lm'):
            from ai.stt_decoder import rescoring_model
            model = rescoring_model(ROOT / profile['model'], args.threads,
                                    ROOT / profile['decoder_lm'] if profile.get('decoder_lm') else None,
                                    compute_type=profile.get('compute_type', 'int8'),
                                    weight=profile.get('lm_weight', .4))
        else:
            model = WhisperModel(str(ROOT / profile['model']), device='cpu',
                                 compute_type=profile.get('compute_type', 'int8'),
                                 cpu_threads=args.threads, num_workers=1, local_files_only=True)
        load_ms = (time.perf_counter() - start) * 1000
        options = {'language': 'vi', 'beam_size': 1, 'best_of': 1, 'temperature': 0,
                   'condition_on_previous_text': False, 'vad_filter': True,
                   'vad_parameters': {'min_silence_duration_ms': 400, 'speech_pad_ms': 200},
                   'initial_prompt': Settings.whisper_prompt}
        options.update(profile.get('options', {}))
        preprocessing = profile.get('preprocessing', 'bandpass')
        rows = list(saved.get('rows', [])) if saved else []
        done = {(row['repeat'], row['id']) for row in rows}
        with ResourceSampler() as sampler:
            for repeat in range(args.repeats):
                for case in selected:
                    if (repeat, case['id']) in done:
                        continue
                    audio_file, samples = prepare_audio(case, args.output, preprocessing)
                    start = time.perf_counter()
                    segments = []
                    try:
                        generated, info = model.transcribe(samples, **options)
                        segments = list(generated)
                        transcript = ' '.join(s.text.strip() for s in segments).strip()
                        error = None if transcript else 'Empty transcript'
                    except Exception as exc:
                        transcript, error = '', str(exc)
                    elapsed = (time.perf_counter() - start) * 1000
                    row = {**case, 'repeat': repeat, 'transcript': transcript, 'error': error,
                           'latency_ms': elapsed, 'duration_seconds': len(samples) / 16000,
                           'wer': word_error_rate(case['reference'], transcript),
                           'canonical_wer': word_error_rate(canonical(case['reference']), canonical(transcript)),
                           'canonical_exact': canonical(case['reference']) == canonical(transcript),
                           'reference_terms': critical_terms(case['reference']), 'hypothesis_terms': critical_terms(transcript),
                           'critical_terms_exact': critical_terms(case['reference']) == critical_terms(transcript),
                           'wake_detected': VoiceGate().accept(transcript)['wake_detected'],
                           'segments': [{'text': s.text, 'start': s.start, 'end': s.end,
                                         'avg_logprob': s.avg_logprob, 'no_speech_prob': s.no_speech_prob}
                                        for s in segments]}
                    if hasattr(model, 'decoder_trace'):
                        row['decoder_trace'] = model.decoder_trace
                    rows.append(row)
                    done.add((repeat, case['id']))
                    result = {'profile': profile, 'options': options, 'split': args.split,
                              'load_ms': load_ms, 'rows': rows, 'complete': False}
                    destination.write_text(json.dumps(result, ensure_ascii=False, indent=2))
                    print(name, case['id'], f'{elapsed:.0f}ms', transcript or error, flush=True)
        result.update(complete=True, summary=summarize(rows), resources=sampler.report())
        destination.write_text(json.dumps(result, ensure_ascii=False, indent=2))
        summaries[name] = result['summary']
        print(name, json.dumps(result['summary']), flush=True)
        del model
        import gc
        gc.collect()
        (args.output / 'summary.json').write_text(json.dumps(summaries, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
