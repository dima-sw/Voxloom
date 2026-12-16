"""Opt-in Italian spelling substitutions for VoxCPM2."""
import json
import re
import subprocess
from collections import Counter

from pydantic import BaseModel, ConfigDict, Field

from . import models


_LATIN = "A-Za-zÀ-ÖØ-öø-ÿĀ-ž"
_FORM = rf"[{_LATIN}]+(?:[-'’][{_LATIN}]+)*"
_BOUNDARY = r"[\w'’\-]"


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    word: str = Field(pattern=rf"^{_FORM}$", max_length=80)
    replacement: str = Field(pattern=rf"^{_FORM}(?: {_FORM})*$", max_length=160)


class Dictionary(BaseModel):
    rules: list[Rule] = Field(max_length=250)

    def indexed(self):
        index = {rule.word.casefold(): rule for rule in self.rules}
        if len(index) != len(self.rules):
            raise ValueError("Ogni parola può comparire una sola volta nel dizionario")
        return index


class Preview(Dictionary):
    text: str


def load():
    from .store import fetch

    value = fetch("settings", "pronunciation-it", False)
    return Dictionary(rules=value["rules"] if value else [])


def save(dictionary: Dictionary):
    from .store import put

    dictionary.indexed()
    put("settings", {"id": "pronunciation-it", **dictionary.model_dump()})
    return dictionary


def apply(text, dictionary: Dictionary):
    index = dictionary.indexed()
    if not index:
        return text, []
    alternatives = "|".join(re.escape(rule.word) for rule in dictionary.rules)
    matcher = re.compile(rf"(?<!{_BOUNDARY})(?:{alternatives})(?!{_BOUNDARY})", re.IGNORECASE)
    counts = Counter()

    def replace(match):
        word = match.group()
        rule = index.get(word.casefold())
        if rule is None:
            return word
        replacement = rule.replacement
        if word.isupper():
            replacement = replacement.upper()
        elif word.istitle():
            replacement = replacement[0].upper() + replacement[1:]
        if word == replacement:
            return word
        counts[word.casefold()] += 1
        return replacement

    spoken = matcher.sub(replace, text)
    return spoken, [dict(**index[key].model_dump(), count=count) for key, count in counts.items()]


class Phonetics(BaseModel):
    words: list[Rule] = Field(min_length=1, max_length=20)


_espeak_python = models.ROOT / ".runtime" / "kokoro" / "Scripts" / "python.exe"
_espeak_module = models.ROOT / ".runtime" / "kokoro" / "Lib" / "site-packages" / "espeakng_loader"


def espeak_available():
    return _espeak_python.is_file() and _espeak_module.is_dir()


def phonetics(rows):
    if not espeak_available():
        raise ValueError("eSpeak NG non è presente nell'ambiente locale di Kokoro")
    try:
        run = subprocess.run(
            [str(_espeak_python), str(models.ROOT / "scripts" / "espeak_it.py")],
            input=json.dumps([item for row in rows for item in (row.word, row.replacement)]),
            capture_output=True, encoding="utf-8", timeout=15, check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError("eSpeak NG locale non disponibile") from exc
    if run.returncode:
        raise ValueError("eSpeak NG locale non disponibile")
    return json.loads(run.stdout)
