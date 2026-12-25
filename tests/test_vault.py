"""Tests for AES-256-GCM sealing and DPAPI key wrapping."""

import pytest

from secu.core import vault


def test_roundtrip():
    key = vault.new_data_key()
    data = b"device-tag-0123456789abcdef0123456789abcdef"
    blob = vault.seal(data, key, aad=b"ctx")
    assert blob.startswith(vault.MAGIC)
    assert data not in blob  # not plaintext
    assert vault.open_sealed(blob, key, aad=b"ctx") == data


def test_tamper_is_detected():
    key = vault.new_data_key()
    blob = bytearray(vault.seal(b"secret", key, aad=b"ctx"))
    blob[-1] ^= 0x01
    with pytest.raises(vault.SealError):
        vault.open_sealed(bytes(blob), key, aad=b"ctx")


def test_wrong_key_fails():
    blob = vault.seal(b"secret", vault.new_data_key(), aad=b"ctx")
    with pytest.raises(vault.SealError):
        vault.open_sealed(blob, vault.new_data_key(), aad=b"ctx")


def test_wrong_aad_fails():
    key = vault.new_data_key()
    blob = vault.seal(b"secret", key, aad=b"one")
    with pytest.raises(vault.SealError):
        vault.open_sealed(blob, key, aad=b"two")


def test_nonce_is_unique():
    key = vault.new_data_key()
    a = vault.seal(b"same", key)
    b = vault.seal(b"same", key)
    assert a != b


def test_key_length_enforced():
    with pytest.raises(ValueError):
        vault.seal(b"x", b"short")


def test_backup_key_derivation_is_deterministic():
    salt = b"backup-salt-16byt"
    a = vault.derive_key("master", salt)
    b = vault.derive_key("master", salt)
    assert a == b and len(a) == 32
    assert vault.derive_key("master", salt + b"!") != a


@pytest.mark.skipif(not vault.dpapi_available(), reason="DPAPI is Windows-only")
def test_dpapi_roundtrip():
    key = vault.new_data_key()
    protected = vault.dpapi_protect(key)
    assert protected.startswith(b"DPAPI1")
    assert key not in protected
    assert vault.dpapi_unprotect(protected) == key


@pytest.mark.skipif(not vault.dpapi_available(), reason="DPAPI is Windows-only")
def test_dpapi_garbage_fails():
    with pytest.raises(vault.SealError):
        vault.dpapi_unprotect(b"DPAPI1not-a-blob")
