import pytest
from pydantic import ValidationError

from backend.pronunciation import Dictionary, Rule, apply


def test_literal_case_aware_replacements_preserve_every_other_character():
    text = "Magnifico, MAGNIFICO! magnifico. magnifico2, magnifico-giorno.\nIl magnificone."
    lexicon = Dictionary(rules=[Rule(word="magnifico", replacement="magnìfico")])
    spoken, hits = apply(text, lexicon)
    assert spoken == "Magnìfico, MAGNÌFICO! magnìfico. magnifico2, magnifico-giorno.\nIl magnificone."
    assert hits == [{"word": "magnifico", "replacement": "magnìfico", "count": 3}]


def test_applied_once_on_original_text():
    lexicon = Dictionary(rules=[Rule(word="sogno", replacement="notte"), Rule(word="notte", replacement="sera")])
    assert apply("sogno, notte!", lexicon)[0] == "notte, sera!"


def test_duplicate_words_and_phonetic_markup_are_rejected():
    with pytest.raises(ValueError):
        apply("Sogno", Dictionary(rules=[Rule(word="sogno", replacement="sono"),
                                          Rule(word="SOGNO", replacement="sonno")]))
    for invalid in ("<phoneme>GN</phoneme>", "maɲˈifiko", "prima\npoi"):
        with pytest.raises(ValidationError):
            Rule(word="magnifico", replacement=invalid)
