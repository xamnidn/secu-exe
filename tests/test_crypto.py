import pytest

from secu.core.crypto_engine import CryptoEngine, HAS_ARGON


@pytest.mark.skipif(not HAS_ARGON, reason="argon2-cffi not installed")
def test_password_generation():
    salt = "v1.3.0::google.com:1"
    password = CryptoEngine.derive_password("master", salt, 16, legacy=True)
    assert len(password) == 16
    # legacy profile preserves the exact v1.3.0 output
    assert password == "f~zf2#=!m>H&DYLV"


@pytest.mark.skipif(not HAS_ARGON, reason="argon2-cffi not installed")
def test_password_generation_v2():
    salt = "argon2id$v=19$m=65536,t=3,p=4::google.com:1"
    password = CryptoEngine.derive_password("master", salt, 16)
    assert len(password) == 16
    assert password != "f~zf2#=!m>H&DYLV"
