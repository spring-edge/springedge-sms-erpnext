import re

from .errors import ValidationError


def normalize_phone(value):
    """Turns a phone number as people type it into the form the API expects:
    Indian numbers as 91XXXXXXXXXX, other countries as +<country><number>.
    Ten digits without a country code are read as Indian, as the API itself does."""
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        value = str(value)
    if not isinstance(value, str):
        raise ValidationError("Phone number is missing")
    raw = value.strip()
    if raw == "":
        raise ValidationError("Phone number is missing")
    if not re.fullmatch(r"\+?[0-9 ().\-]+", raw):
        raise ValidationError('Phone number "%s" has characters that are not digits' % raw)
    international = raw.startswith("+")
    digits = re.sub(r"\D", "", raw)
    if not international and digits.startswith("00"):
        international = True
        digits = digits[2:]
    n = len(digits)
    if international:
        if n < 8 or n > 15 or digits.startswith("0"):
            raise ValidationError('Phone number "%s" is not a valid international number' % raw)
        if n == 12 and digits.startswith("91"):
            return digits
        return "+" + digits
    if n == 10 and not digits.startswith("0"):
        return "91" + digits
    if n == 11 and digits.startswith("0") and digits[1] != "0":
        return "91" + digits[1:]
    if n == 12 and digits.startswith("91"):
        return digits
    if n == 13 and digits.startswith("091"):
        return digits[1:]
    if 11 <= n <= 15 and not digits.startswith("0"):
        return "+" + digits
    raise ValidationError('Phone number "%s" is not a valid mobile number' % raw)
