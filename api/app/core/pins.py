"""Phone numbers and PINs for signing in.

A PIN is 6 digits: with 5 tries per 15 minutes, guessing one would take years (a 4-digit PIN,
weeks). PINs are stored as scrypt hashes with their own salt, never as text.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets

PIN_LENGTH = 6
_N, _R, _P = 2**14, 8, 1


class PinError(ValueError):
    pass


def normalise_phone(raw: str) -> str:
    """An Indian mobile number as +91XXXXXXXXXX, from '98450 12345', '+91-98450-12345', '098450 12345'."""
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) != 10 or digits[0] not in "6789":
        raise PinError("Enter a 10-digit Indian mobile number")
    return "+91" + digits


def check_pin(pin: str) -> None:
    """Raise PinError with a message for the person if this PIN cannot be used."""
    if not re.fullmatch(rf"\d{{{PIN_LENGTH}}}", pin or ""):
        raise PinError(f"The PIN must be {PIN_LENGTH} digits")
    if len(set(pin)) == 1 or pin in "0123456789012345" or pin in "9876543210987654" or pin[:3] == pin[3:]:
        raise PinError("That PIN is too easy to guess. Avoid repeats and runs like 123456")


def hash_pin(pin: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(pin.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return f"scrypt${_N}${_R}${_P}${_b64(salt)}${_b64(dk)}"


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def verify_pin(pin: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt, want = stored.split("$")
    except ValueError:
        return False
    if algo != "scrypt":
        return False
    got = hashlib.scrypt((pin or "").encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p), dklen=32)
    return hmac.compare_digest(got, base64.b64decode(want))


def new_token() -> tuple[str, str]:
    """-> (token for the link, its hash to store)."""
    token = secrets.token_urlsafe(32)
    return token, token_hash(token)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
