"""Encrypted files, written and read in chunks.

Layout: magic, salt, then [4-byte length][AES-256-GCM chunk] repeated. Each chunk's nonce holds
its position and whether it is the last, so chunks cannot be reordered, dropped or cut off.
"""
import hashlib
import os
import struct
from typing import BinaryIO, Iterable, Iterator

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b"CMBK1"
SALT_BYTES = 16
CHUNK = 1024 * 1024
MIN_SECRET = 32


class BadBackup(RuntimeError):
    pass


def _cipher(secret: str, salt: bytes) -> AESGCM:
    if len(secret) < MIN_SECRET:
        raise ValueError(f"The backup key needs at least {MIN_SECRET} characters.")
    return AESGCM(hashlib.scrypt(secret.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32))


def _nonce(position: int, last: bool) -> bytes:
    return position.to_bytes(11, "big") + bytes([last])


def encrypt(chunks: Iterable[bytes], out: BinaryIO, secret: str) -> None:
    salt = os.urandom(SALT_BYTES)
    cipher = _cipher(secret, salt)
    out.write(MAGIC + salt)
    position, held = 0, None

    def write(data: bytes, last: bool):
        sealed = cipher.encrypt(_nonce(position, last), data, MAGIC + salt)
        out.write(struct.pack(">I", len(sealed)) + sealed)

    # hold one chunk back, to know which one is the last
    for chunk in chunks:
        if held is not None:
            write(held, False)
            position += 1
        held = chunk
    write(held or b"", True)


def decrypt(source: BinaryIO, secret: str) -> Iterator[bytes]:
    """Yields the chunks as they were given. Each is checked before it is handed over."""
    header = source.read(len(MAGIC) + SALT_BYTES)
    if len(header) != len(MAGIC) + SALT_BYTES or not header.startswith(MAGIC):
        raise BadBackup("This is not a CreditMind backup.")
    cipher = _cipher(secret, header[len(MAGIC):])
    position, length = 0, source.read(4)
    while True:
        if len(length) != 4:
            raise BadBackup("The backup is cut short.")
        size = struct.unpack(">I", length)[0]
        # a damaged length must not make us read gigabytes
        if size > CHUNK + 16:
            raise BadBackup("The backup is damaged.")
        sealed = source.read(size)
        length = source.read(4)
        last = not length
        try:
            data = cipher.decrypt(_nonce(position, last), sealed, header)
        except InvalidTag:
            raise BadBackup("Wrong backup key, or the file was changed or cut short.") from None
        yield data
        if last:
            return
        position += 1
