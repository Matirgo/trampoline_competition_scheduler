"""
Fix text that TrampOnline exports with broken accents (mojibake).

TrampOnline writes UTF-8 text that is then read as Windows-1252, so "é" comes
out as "Ã©" and "ú" as "Ãº". Instead of listing every broken sequence by hand,
each broken sequence is turned back into its original bytes and decoded as
UTF-8 again. This covers every accented character, including all Irish fadas.
"""

import re

# Windows-1252 leaves five byte values undefined. TrampOnline's output keeps
# them as the matching control characters (for example "Á" becomes "Ã" + U+0081),
# so they are mapped straight back to their byte value.
_UNDEFINED_CP1252_BYTES = {0x81, 0x8D, 0x8F, 0x90, 0x9D}


def _byte_for(char):
    """Return the single Windows-1252 byte for a character, or None."""
    try:
        encoded = char.encode("cp1252")
    except UnicodeEncodeError:
        code = ord(char)
        return code if code in _UNDEFINED_CP1252_BYTES else None
    return encoded[0] if len(encoded) == 1 else None


def _chars_for_bytes(low, high):
    """All characters whose Windows-1252 byte falls in [low, high]."""
    chars = []
    for code in range(0x80, 0x2200):
        char = chr(code)
        byte = _byte_for(char)
        if byte is not None and low <= byte <= high:
            chars.append(re.escape(char))
    return "".join(chars)


# A broken sequence is a UTF-8 lead byte followed by one to three continuation
# bytes, all shown as Windows-1252 characters. The lead byte is 0xC2-0xF4 and
# each continuation byte is 0x80-0xBF.
_LEAD = _chars_for_bytes(0xC2, 0xF4)
_CONTINUATION = _chars_for_bytes(0x80, 0xBF)
_BROKEN_SEQUENCE = re.compile(f"[{_LEAD}][{_CONTINUATION}]{{1,3}}")


def _repair(match):
    sequence = match.group(0)
    try:
        return bytes(_byte_for(char) for char in sequence).decode("utf-8")
    except (TypeError, UnicodeDecodeError):
        # Not actually a broken sequence (for example a genuine "Ã" in a name).
        return sequence


def fix_mojibake(text):
    """
    Return text with any broken accent sequences repaired.

    Non-string values (numbers, missing values) are returned unchanged, so
    this can be applied to every cell of a data frame column.
    """
    if not isinstance(text, str):
        return text
    return _BROKEN_SEQUENCE.sub(_repair, text)
