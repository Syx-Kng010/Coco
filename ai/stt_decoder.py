"""Acoustic N-best rescoring with a small, independently trained word LM.

Only hypotheses produced by Whisper are eligible. Never manufacture text or
change quantities, negation, or direction to satisfy the command vocabulary.
"""
from collections import Counter
import json
import math
from pathlib import Path
import re
from types import SimpleNamespace

from ai.commands import NUMBER, number
from ai.prompt_builder import normalize


def words(text):
    return re.findall(r"\d+(?:[.,]\d+)?|[^\W\d_]+", text.lower())


def protected(text):
    # Preserve accented negation/stop words too: normalize() folds đừng/dừng.
    accented = [token for token in words(text) if token in {'đừng', 'dừng', 'không', 'chớ', 'chưa'}]
    text = re.sub(r'\b(?:xăng ti mét|xen ti mét|centimet)\b', 'cm', text.lower())
    tokens = words(normalize(text))
    result = [('negation', token) for token in accented]
    # "phải" is also a modal verb ("phải bật quạt"); protect directions
    # when attached to a turn verb, including "quay sang bên phải".
    directions = re.findall(r'\b(?:quay|xoay|re)(?: sang)?(?: ben)? (trai|phai)\b', normalize(text))
    result.extend(('direction', token) for token in directions)
    result.extend(('motion', token) for token in re.findall(
        r'\bdi (?:len|toi|thang|lui)\b', normalize(text)))
    index = 0
    while index < len(tokens):
        for end in range(min(len(tokens), index + 8), index, -1):
            phrase = ' '.join(tokens[index:end])
            if re.fullmatch(NUMBER, phrase):
                try:
                    value = number(phrase)
                except ValueError:
                    continue
                result.append(('number', value))
                index = end
                break
        else:
            if tokens[index] in {'khong', 'dung', 'tien', 'lui', 'bat', 'tat', 'mo', 'dong',
                                 'cm', 'm', 'met', 'do', 'vong'}:
                result.append(('word', tokens[index]))
            index += 1
    return result


class WordLanguageModel:
    def __init__(self, path):
        self.data = json.loads(Path(path).read_text())
        self.unigrams = self.data['unigrams']
        self.bigrams = self.data['bigrams']
        self.vocabulary = len(self.unigrams) + 1

    def score(self, text):
        tokens = ['<s>', *words(text), '</s>']
        values = [math.log((self.bigrams.get(left + '\t' + right, 0) + .1) /
                           (self.unigrams.get(left, 0) + .1 * self.vocabulary))
                  for left, right in zip(tokens, tokens[1:])]
        return sum(values) / len(values)

    @staticmethod
    def train(sentences):
        unigrams, bigrams = Counter(), Counter()
        for sentence in sentences:
            tokens = ['<s>', *words(sentence), '</s>']
            unigrams.update(tokens)
            bigrams.update(left + '\t' + right for left, right in zip(tokens, tokens[1:]))
        return {'version': 1, 'unigrams': dict(unigrams), 'bigrams': dict(bigrams)}


def select_hypothesis(candidates, language_model, weight=.08, max_acoustic_gap=.25):
    baseline = candidates[0]
    signature = protected(baseline['text'])
    eligible = [c for c in candidates
                if baseline['acoustic_score'] - c['acoustic_score'] <= max_acoustic_gap
                and protected(c['text']) == signature]
    return max(eligible, key=lambda c: c['acoustic_score'] + weight * language_model.score(c['text']))


def rescoring_model(path, threads, lm_path=None, *, compute_type='int8', weight=.4):
    from faster_whisper import WhisperModel
    from faster_whisper.transcribe import get_compression_ratio

    class RescoringModel(WhisperModel):
        def __init__(self):
            super().__init__(str(path), device='cpu', compute_type=compute_type,
                             cpu_threads=threads, num_workers=1, local_files_only=True)
            self.language_model = WordLanguageModel(lm_path) if lm_path else None
            self.decoder_trace = []

        def transcribe(self, *args, **kwargs):
            self.decoder_trace = []
            return super().transcribe(*args, **kwargs)

        def generate_with_fallback(self, encoder_output, prompt, tokenizer, options):
            if self.language_model is None:
                return super().generate_with_fallback(encoder_output, prompt, tokenizer, options)
            if list(options.temperatures) != [0] or not options.without_timestamps:
                raise ValueError('N-best decoder requires temperature=0 and without_timestamps=True')
            result = self.model.generate(
                encoder_output, [prompt], beam_size=options.beam_size,
                num_hypotheses=options.beam_size, patience=options.patience,
                length_penalty=options.length_penalty,
                repetition_penalty=options.repetition_penalty,
                no_repeat_ngram_size=options.no_repeat_ngram_size,
                max_length=self.max_length if options.max_new_tokens is None else min(
                    self.max_length, len(prompt) + options.max_new_tokens),
                return_scores=True, return_no_speech_prob=True,
                suppress_blank=options.suppress_blank, suppress_tokens=options.suppress_tokens,
            )[0]
            candidates = [{'text': tokenizer.decode(tokens).strip(), 'tokens': tokens,
                           'acoustic_score': score}
                          for tokens, score in zip(result.sequences_ids, result.scores)]
            selected = select_hypothesis(candidates, self.language_model, weight)
            self.decoder_trace.append({'candidates': candidates, 'selected': selected['text']})
            tokens, score = selected['tokens'], selected['acoustic_score']
            selected_result = SimpleNamespace(sequences_ids=[tokens], no_speech_prob=result.no_speech_prob)
            avg_logprob = score * len(tokens) ** options.length_penalty / (len(tokens) + 1)
            return selected_result, avg_logprob, 0, get_compression_ratio(selected['text'])

    return RescoringModel()
