"""Tests for the encrypted device-tag backup."""

import pytest

from secu.core import backup, vault

TAG = "2f34d8288bb2f1c1b4277f17d0947c7869899d89f127b94ace19904d0859846d"
MASTER = "correct horse battery staple"


def test_roundtrip():
    blob = backup.export_backup(TAG, MASTER)
    assert blob.startswith(backup.MAGIC)
    assert bytes.fromhex(TAG) not in blob
    assert backup.import_backup(blob, MASTER) == TAG


def test_wrong_master_fails():
    blob = backup.export_backup(TAG, MASTER)
    with pytest.raises(backup.BackupError):
        backup.import_backup(blob, "wrong master password")


def test_tamper_fails():
    blob = bytearray(backup.export_backup(TAG, MASTER))
    blob[-1] ^= 1
    with pytest.raises(backup.BackupError):
        backup.import_backup(bytes(blob), MASTER)


def test_salt_is_random_per_export():
    a = backup.export_backup(TAG, MASTER)
    b = backup.export_backup(TAG, MASTER)
    assert a != b
    assert backup.import_backup(a, MASTER) == backup.import_backup(b, MASTER) == TAG


def test_garbage_rejected():
    with pytest.raises(backup.BackupError):
        backup.import_backup(b"nonsense", MASTER)


def test_invalid_tag_rejected():
    with pytest.raises(backup.BackupError):
        backup.export_backup("not-hex", MASTER)
    with pytest.raises(backup.BackupError):
        backup.export_backup("aabb", MASTER)


def test_backup_uses_aes_gcm_magic():
    blob = backup.export_backup(TAG, MASTER)
    assert vault.MAGIC in blob


def test_empty_master_rejected():
    with pytest.raises(backup.BackupError):
        backup.export_backup(TAG, "")
    blob = backup.export_backup(TAG, MASTER)
    with pytest.raises(backup.BackupError):
        backup.import_backup(blob, "")


def test_non_canonical_tag_rejected():
    with pytest.raises(backup.BackupError):
        backup.export_backup(TAG.upper(), MASTER)
    with pytest.raises(backup.BackupError):
        backup.export_backup(" " + TAG[:-1], MASTER)
