"""Encrypted device-tag backup (AES-256-GCM, key from master via Argon2id).

The device tag is sealed at rest with a DPAPI-wrapped key, which means a copied
device.json does not migrate to another machine. To keep the documented
"move to a new machine" path working, the tag can be exported as an encrypted
backup that only the master password opens.

Format: b"SECUBK1" + salt(16) + sealed (SECU2 + nonce + ciphertext+tag).
"""

import os

from secu.core import vault

MAGIC = b"SECUBK1"
SALT_LEN = 16
AAD = b"secu-device-backup"


class BackupError(Exception):
    """Raised when a backup cannot be read or does not authenticate."""


def export_backup(tag_hex: str, master_password: str) -> bytes:
    if not master_password:
        raise BackupError("master password cannot be empty")
    if not isinstance(tag_hex, str):
        raise BackupError("invalid device tag")
    try:
        tag = bytes.fromhex(tag_hex)
    except ValueError as exc:
        raise BackupError("invalid device tag") from exc
    if len(tag) != 32 or tag.hex() != tag_hex:
        raise BackupError("invalid device tag length or format")
    salt = os.urandom(SALT_LEN)
    key = vault.derive_key(master_password, salt)
    return MAGIC + salt + vault.seal(tag, key, AAD)


def import_backup(data: bytes, master_password: str) -> str:
    if not master_password:
        raise BackupError("master password cannot be empty")
    if not data.startswith(MAGIC) or len(data) <= len(MAGIC) + SALT_LEN:
        raise BackupError("not a SECU device backup")
    salt = data[len(MAGIC):len(MAGIC) + SALT_LEN]
    blob = data[len(MAGIC) + SALT_LEN:]
    key = vault.derive_key(master_password, salt)
    try:
        tag = vault.open_sealed(blob, key, AAD)
    except vault.SealError as exc:
        raise BackupError("wrong master password or tampered backup") from exc
    if len(tag) != 32:
        raise BackupError("corrupt device tag")
    return tag.hex()
