"""Password hashing with scrypt from the standard library."""
import base64
import hashlib
import hmac
import secrets

MIN_LENGTH = 12
# one of the scrypt settings OWASP recommends: 16 MB of memory per guess
N, R, P = 2**14, 8, 5


def _derive(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, maxmem=64 * 1024 * 1024)


def hash_password(password: str) -> str:
    if len(password) < MIN_LENGTH:
        raise ValueError(f"A password needs at least {MIN_LENGTH} characters.")
    salt = secrets.token_bytes(16)
    encoded = [base64.b64encode(x).decode() for x in (salt, _derive(password, salt, N, R, P))]
    return "$".join(["scrypt", str(N), str(R), str(P), *encoded])


def verify_password(password: str, stored: str) -> bool:
    _, n, r, p, salt, expected = stored.split("$")
    derived = _derive(password, base64.b64decode(salt), int(n), int(r), int(p))
    return hmac.compare_digest(derived, base64.b64decode(expected))
