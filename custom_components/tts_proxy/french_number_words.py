"""Speech-oriented adjustments of French number words.

num2words renders French numbers in their written form. Some of those written
forms are mispronounced by espeak-ng, the phonemizer behind Piper and other
local TTS engines, and num2words misspells a few plural ordinals. The helpers
below rewrite only the affected forms into spellings that every French reader
pronounces correctly, so the spoken result matches how the digits are read.
"""

from __future__ import annotations

import re

# num2words keeps the plural mark in ordinals ("quatre-vingtsième").
_PLURAL_ORDINAL_RE = re.compile(r"(vingt|cent|million|milliard)sième")

# espeak-ng sounds the final "t" of "vingt" in "quatre-vingt-deux". The plural
# "quatre-vingts" followed by a separate word is read without it, and without
# the "z" liaison a hyphenated plural would add before a vowel. "un", "dix"
# and "douze" to "seize" are already read correctly and stay untouched.
_QUATRE_VINGT_UNIT_RE = re.compile(
    r"\bquatre-vingt-(?="
    r"(?:deux|trois|quatre|cinq|six|sept|huit|neuf|onze"
    r"|deuxième|troisième|quatrième|cinquième|sixième|septième|huitième"
    r"|neuvième|onzième)\b)"
)

# espeak-ng reads "centième" or "trentième" with "sj" as in "-tion". French
# always reads "th" as "t", so "centhième" keeps the right sound.
_NTIEME_RE = re.compile(r"ntième")


def is_french_language(language: str) -> bool:
    """Return if a language code or locale is a French variant."""
    return str(language or "").replace("-", "_").lower().split("_", 1)[0] == "fr"


def speakable_number_words(words: str, language: str) -> str:
    """Return spelled-out number words adjusted for speech when French."""
    if not is_french_language(language):
        return words
    words = _PLURAL_ORDINAL_RE.sub(r"\1ième", words)
    words = _QUATRE_VINGT_UNIT_RE.sub("quatre-vingts ", words)
    return _NTIEME_RE.sub("nthième", words)
