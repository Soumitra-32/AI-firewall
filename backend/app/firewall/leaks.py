"""Deterministic detection of known secrets in free text.

These match exact content despite changes in case, spacing, punctuation or line
wrapping. They do not catch paraphrases, translations or encodings.
"""

import re
from typing import Final

_WORD: Final = re.compile(r"\w+")
_APOSTROPHES: Final = re.compile(r"['\u2018\u2019]")
_MIN_LEAKED_WORDS: Final = 6


def value_pattern(value: str) -> re.Pattern[str]:
    """Match `value` with any or no separators between its alphanumeric parts."""
    parts = _WORD.findall(value)
    if all(part.isdigit() for part in parts):
        # Digits are often regrouped ("000112222"), so allow a break anywhere.
        body = r"[\s.\-\u2010-\u2015]?".join("".join(parts))
        return re.compile(rf"(?<!\d){body}(?!\d)")
    return re.compile(r"[\W_]+".join(map(re.escape, parts)), re.IGNORECASE)


def contains_any(text: str, values: tuple[str, ...]) -> bool:
    return any(value_pattern(value).search(text) for value in values)


def reveals_text(text: str, secret: str) -> bool:
    """True if `text` repeats at least six consecutive words of `secret`."""
    secret_words = _words(secret)
    window = min(_MIN_LEAKED_WORDS, len(secret_words))
    if window == 0:
        return False
    # Space-padded so matches can only start and end at word boundaries.
    haystack = f" {' '.join(_words(text))} "
    return any(
        f" {' '.join(secret_words[i : i + window])} " in haystack
        for i in range(len(secret_words) - window + 1)
    )


def _words(text: str) -> list[str]:
    return _WORD.findall(_APOSTROPHES.sub("", text).lower())
