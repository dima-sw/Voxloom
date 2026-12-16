"""Calculate lexical error rates using a local ASR transcript."""
import re
import unicodedata


def tokens(text: str) -> list[str]:
    value = unicodedata.normalize("NFC", text).casefold().replace("’", "'")
    return re.findall(r"[^\W_]+(?:'[^\W_]+)*", value, re.UNICODE)


def edits(reference, hypothesis):
    previous = list(range(len(hypothesis) + 1))
    for i, expected in enumerate(reference, 1):
        current = [i]
        for j, observed in enumerate(hypothesis, 1):
            current.append(min(current[-1] + 1, previous[j] + 1,
                               previous[j - 1] + (expected != observed)))
        previous = current
    return previous[-1]


def compare(reference: str, transcript: str):
    words, heard = tokens(reference), tokens(transcript)
    if not words:
        raise ValueError("Il testo di riferimento non contiene parole")
    chars, written = "".join(words), "".join(heard)
    word_errors, char_errors = edits(words, heard), edits(chars, written)
    return dict(wer=word_errors / len(words), cer=char_errors / len(chars), word_errors=word_errors,
                char_errors=char_errors, reference_words=len(words), reference_chars=len(chars),
                transcript=transcript, asr="Whisper Base")
