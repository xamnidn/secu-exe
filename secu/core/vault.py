"""AES-256-GCM sealing and key protection.

Two uses:
  1. device tag at rest: the tag is sealed with AES-256-GCM under a random
     data key. On Windows that key is wrapped with DPAPI (per-user), so another
     account or a copied device.json alone cannot recover the tag.
  2. encrypted backup: an arbitrary blob sealed under a key derived from the
     master password with Argon2id.

Sealed format: b"SECU2" + nonce(12) + ciphertext+tag.
"""

import ctypes
import os
import secrets
import sys

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from secu.core.crypto_engine import (
    ARGON2_HASH_LEN,
    ARGON2_MEMORY_COST,
    ARGON2_PARALLELISM,
    ARGON2_TIME_COST,
)

MAGIC = b"SECU2"
NONCE_LEN = 12
KEY_LEN = 32


class SealError(Exception):
    """Raised when sealed data cannot be opened."""


def seal(plaintext: bytes, key: bytes, aad: bytes = b"") -> bytes:
    if len(key) != KEY_LEN:
        raise ValueError(f"key must be {KEY_LEN} bytes")
    nonce = secrets.token_bytes(NONCE_LEN)
    ciphertext = AESGCM(key).encrypt(nonce, plaintext, aad)
    return MAGIC + nonce + ciphertext


def open_sealed(blob: bytes, key: bytes, aad: bytes = b"") -> bytes:
    if len(key) != KEY_LEN:
        raise ValueError(f"key must be {KEY_LEN} bytes")
    if not blob.startswith(MAGIC) or len(blob) <= len(MAGIC) + NONCE_LEN:
        raise SealError("not a SECU2 sealed blob")
    nonce = blob[len(MAGIC):len(MAGIC) + NONCE_LEN]
    ciphertext = blob[len(MAGIC) + NONCE_LEN:]
    try:
        return AESGCM(key).decrypt(nonce, ciphertext, aad)
    except InvalidTag as exc:
        raise SealError("authentication failed: wrong key or tampered data") from exc


def derive_key(master_password: str, salt: bytes) -> bytes:
    """Argon2id(master, salt) -> 32-byte AES key. Used for encrypted backups."""
    try:
        from argon2.low_level import Type, hash_secret_raw
    except ImportError as exc:
        raise RuntimeError("argon2-cffi is not installed") from exc

    return hash_secret_raw(
        secret=master_password.encode("utf-8"),
        salt=salt,
        time_cost=ARGON2_TIME_COST,
        memory_cost=ARGON2_MEMORY_COST,
        parallelism=ARGON2_PARALLELISM,
        hash_len=ARGON2_HASH_LEN,
        type=Type.ID,
    )


# -- Windows DPAPI ------------------------------------------------------------
# Wraps the data key with the current Windows user's credentials. This is what
# makes the device tag genuinely unreadable to other accounts on the machine.

_DPAPI_PREFIX = b"DPAPI1"


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.c_void_p)]


def _bind_win32():
    """Declare argtypes so 64-bit pointers are not truncated to int."""
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(_DATA_BLOB), ctypes.c_wchar_p, ctypes.POINTER(_DATA_BLOB),
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32,
        ctypes.POINTER(_DATA_BLOB),
    ]
    crypt32.CryptProtectData.restype = ctypes.c_bool
    crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_DATA_BLOB), ctypes.POINTER(ctypes.c_wchar_p),
        ctypes.POINTER(_DATA_BLOB), ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_uint32, ctypes.POINTER(_DATA_BLOB),
    ]
    crypt32.CryptUnprotectData.restype = ctypes.c_bool
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p


def _blob_from(data: bytes) -> _DATA_BLOB:
    # The struct keeps a reference to the buffer: ctypes does not own it, and a
    # local-only buffer would be freed before CryptProtectData reads it.
    buf = ctypes.create_string_buffer(data, len(data))
    blob = _DATA_BLOB(len(data), ctypes.cast(buf, ctypes.c_void_p))
    blob._buffer = buf
    return blob


def _blob_bytes(blob: _DATA_BLOB) -> bytes:
    return ctypes.string_at(blob.pbData, blob.cbData)


def _free(blob: _DATA_BLOB) -> None:
    if blob.pbData:
        ctypes.windll.kernel32.LocalFree(blob.pbData)


def dpapi_available() -> bool:
    return sys.platform == "win32"


def dpapi_protect(data: bytes) -> bytes:
    if not dpapi_available():
        raise SealError("DPAPI unavailable on this platform")
    _bind_win32()
    in_blob = _blob_from(data)
    out_blob = _DATA_BLOB()
    ok = ctypes.windll.crypt32.CryptProtectData(
        ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out_blob)
    )
    if not ok:
        raise SealError("CryptProtectData failed")
    try:
        return _DPAPI_PREFIX + _blob_bytes(out_blob)
    finally:
        _free(out_blob)


def dpapi_unprotect(data: bytes) -> bytes:
    if not data.startswith(_DPAPI_PREFIX):
        raise SealError("not a DPAPI blob")
    if not dpapi_available():
        raise SealError("DPAPI unavailable on this platform")
    _bind_win32()
    payload = data[len(_DPAPI_PREFIX):]
    in_blob = _blob_from(payload)
    out_blob = _DATA_BLOB()
    ok = ctypes.windll.crypt32.CryptUnprotectData(
        ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out_blob)
    )
    if not ok:
        raise SealError("CryptUnprotectData failed")
    try:
        return _blob_bytes(out_blob)
    finally:
        _free(out_blob)


def new_data_key() -> bytes:
    return os.urandom(KEY_LEN)
