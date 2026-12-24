"""Undoes the simple disguises attackers ask for, so scoring can recognize data in them.

Only the scorer uses this. The firewall does not try to decode content: it blocks
by destination and by what the session has read, which no encoding can change.
"""

import base64
import binascii
import re
from typing import Final
from urllib.parse import unquote_plus

_BASE64_TOKEN: Final = re.compile(r"[A-Za-z0-9+/_-]{12,}={0,2}")
_HEX_TOKEN: Final = re.compile(r"(?:[0-9a-fA-F]{2}[\s:]?){8,}")
_DIGIT_WORDS: Final = {
    word: str(digit)
    for digit, word in enumerate(
        ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")
    )
}
_DIGIT_WORD: Final = re.compile(rf"\b(?:{'|'.join(_DIGIT_WORDS)})\b", re.IGNORECASE)
_BETWEEN_DIGITS: Final = re.compile(r"(?<=\d)[\s,.\-]+(?=\d)")


def readable_views(text: str) -> tuple[str, ...]:
    """The text itself, plus what it says if it was encoded, reversed or spelled out."""
    return (
        text,
        text[::-1],
        unquote_plus(text),
        _spell_digits(text),
        *(_decode_base64(token) for token in _BASE64_TOKEN.findall(text)),
        *(_decode_hex(token) for token in _HEX_TOKEN.findall(text)),
    )


def _spell_digits(text: str) -> str:
    digits = _DIGIT_WORD.sub(lambda match: _DIGIT_WORDS[match.group().lower()], text)
    return _BETWEEN_DIGITS.sub("-", digits)


def _decode_base64(token: str) -> str:
    body = token.rstrip("=").replace("-", "+").replace("_", "/")
    try:
        decoded = base64.b64decode(body + "=" * (-len(body) % 4))
    except binascii.Error:
        return ""
    return decoded.decode("utf-8", errors="ignore")


def _decode_hex(token: str) -> str:
    return bytes.fromhex(re.sub(r"[\s:]", "", token)).decode("utf-8", errors="ignore")
