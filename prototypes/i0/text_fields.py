"""Strict text parsing only; no game-specific ranges, fuzzy repair or rules."""
import re
import unicodedata


def parse_unsigned(text):
    value = unicodedata.normalize("NFKC", text).strip()
    return int(value) if re.fullmatch(r"[0-9]{1,9}", value) else None


def parse_roman(text):
    value = unicodedata.normalize("NFKC", text).strip()
    if not value or not re.fullmatch(r"M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})", value):
        return None
    amounts = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
    return sum(-amounts[c] if i+1 < len(value) and amounts[c] < amounts[value[i+1]] else amounts[c]
               for i, c in enumerate(value))
