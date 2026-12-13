import pytest

from ai.stt_decoder import WordLanguageModel, protected, select_hypothesis


class PreferAlternative:
    def score(self, text):
        return 0 if text.startswith('preferred:') else -100


@pytest.mark.parametrize('baseline,alternative', [
    ('Coco tiến 12 cm', 'Coco tiến 20 cm'),
    ('Coco lùi 2,5 cm', 'Coco lùi 25 cm'),
    ('Coco tiến 2 cm', 'Coco tiến 2 m'),
    ('Coco quay trái 30 độ', 'Coco quay phải 30 độ'),
    ('Coco quay sang bên trái 30 độ', 'Coco quay sang bên phải 30 độ'),
    ('Coco đừng tiến lên', 'Coco tiến lên'),
    ('Coco dừng lại', 'Coco đừng lại'),
    ('Coco bật quạt', 'Coco tắt quạt'),
    ('Coco đi lên 15 cm', 'Coco đi lùi 15 cm'),
])
def test_lm_cannot_change_quantities_units_directions_or_negation(baseline, alternative):
    candidates = [{'text': baseline, 'acoustic_score': -.1},
                  {'text': 'preferred: ' + alternative, 'acoustic_score': -.11}]
    assert select_hypothesis(candidates, PreferAlternative()) == candidates[0]


def test_rescorer_only_selects_acoustically_close_candidates():
    candidates = [{'text': 'Coco bật điện', 'acoustic_score': -.1},
                  {'text': 'preferred: Coco bật đèn', 'acoustic_score': -.6}]
    assert select_hypothesis(candidates, PreferAlternative()) == candidates[0]
    candidates[1]['acoustic_score'] = -.11
    assert select_hypothesis(candidates, PreferAlternative()) == candidates[1]


def test_equivalent_spoken_numbers_are_eligible():
    assert protected('Coco tiến hai mươi cm') == protected('Coco tiến 20 cm')


def test_training_uses_independent_corpus(tmp_path):
    import json
    sentences = ['Coco bật đèn', 'Coco bật quạt', 'Coco lùi 15 cm']
    destination = tmp_path / 'lm.json'
    destination.write_text(json.dumps(WordLanguageModel.train(sentences)))
    lm = WordLanguageModel(destination)
    assert lm.score('Coco bật đèn') > lm.score('Coco bật bóng đá')
