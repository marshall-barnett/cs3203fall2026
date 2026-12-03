"""ISBN helpers: clean up, validate and convert book numbers.

Every book in the database is keyed by its 13-digit ISBN, so the same edition
from different stores lines up even if one store prints ISBN-10 and another
adds dashes.
"""

import re

ISBN10_LENGTH = 10
ISBN13_LENGTH = 13
ISBN10_BODY_LENGTH = 9
ISBN13_BODY_LENGTH = 12
ISBN13_PREFIX = "978"
ISBN10_MODULUS = 11
ISBN13_MODULUS = 10
ISBN13_WEIGHTS = (1, 3)
CHECK_DIGIT_TEN = "X"
CHECK_DIGIT_TEN_VALUE = 10
NOT_ISBN_CHARACTERS = re.compile(r"[^0-9Xx]")


def normalize_isbn(raw) -> str | None:
    """Return the ISBN-13 for an ISBN-10 or ISBN-13, or None if it isn't valid.

    Dashes and spaces are ignored: "0-547-92822-7" -> "9780547928227".
    """
    digits = NOT_ISBN_CHARACTERS.sub("", str(raw or "")).upper()
    convert = _CONVERTERS.get(len(digits))
    return convert(digits) if convert else None


def _isbn10_as_isbn13(digits: str) -> str | None:
    return _isbn10_to_isbn13(digits) if _is_valid_isbn10(digits) else None


def _isbn13_if_valid(digits: str) -> str | None:
    return digits if _is_valid_isbn13(digits) else None


def _is_valid_isbn10(digits: str) -> bool:
    body, check = digits[:ISBN10_BODY_LENGTH], digits[ISBN10_BODY_LENGTH]
    if not body.isdigit():
        return False
    check_value = CHECK_DIGIT_TEN_VALUE if check == CHECK_DIGIT_TEN else int(check)
    weighted = sum((ISBN10_LENGTH - position) * int(digit) for position, digit in enumerate(body))
    return (weighted + check_value) % ISBN10_MODULUS == 0


def _is_valid_isbn13(digits: str) -> bool:
    return digits.isdigit() and _isbn13_check_digit(digits[:ISBN13_BODY_LENGTH]) == digits[ISBN13_BODY_LENGTH]


def _isbn10_to_isbn13(digits: str) -> str:
    body = ISBN13_PREFIX + digits[:ISBN10_BODY_LENGTH]
    return body + _isbn13_check_digit(body)


def _isbn13_check_digit(body: str) -> str:
    weights = ISBN13_WEIGHTS * (ISBN13_BODY_LENGTH // len(ISBN13_WEIGHTS))
    total = sum(weight * int(digit) for weight, digit in zip(weights, body))
    return str(-total % ISBN13_MODULUS)


_CONVERTERS = {ISBN10_LENGTH: _isbn10_as_isbn13, ISBN13_LENGTH: _isbn13_if_valid}
