from backend.metrics import compare


def test_normalized_agreement():
    assert compare("L’acqua, è fredda!", "l'acqua è FREdda")["wer"] == 0


def test_insertion_and_omission():
    score = compare("alpha bravo charlie", "alpha charlie delta")
    assert score["word_errors"] == 2
    assert score["wer"] == 2 / 3
    assert score["cer"] > 0
