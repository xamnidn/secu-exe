"""Tests for character-class guarantees and deterministic enforcement."""

import string

import pytest

from secu.core.crypto_engine import CryptoEngine, HAS_ARGON

pytestmark = pytest.mark.skipif(not HAS_ARGON, reason="argon2-cffi not installed")

CLASSES = [
    string.ascii_uppercase,
    string.ascii_lowercase,
    string.digits,
    "!@#$%^&*()_+-=[]{}|;:,.<>?/~",
]


def _has_all_classes(pw, active):
    for charset in active:
        if not any(c in charset for c in pw):
            return False
    return True


def test_every_password_has_all_classes_enabled():
    """With every class on, each generated password contains one of each."""
    charset = CryptoEngine.build_charset()
    required = CryptoEngine.required_sets()
    for i in range(200):
        seed = b"seed-%d" % i
        pw = CryptoEngine.generate_password_deterministic(
            seed, charset, 8, required
        )
        assert len(pw) == 8
        assert _has_all_classes(pw, CLASSES), f"{pw!r} missing a class"


def test_every_password_has_only_selected_classes():
    """Disabled classes must not appear in the output."""
    charset = CryptoEngine.build_charset(symbols=False)
    required = CryptoEngine.required_sets(symbols=False)
    for i in range(50):
        pw = CryptoEngine.generate_password_deterministic(
            b"nosymbol%d" % i, charset, 16, required
        )
        assert _has_all_classes(pw, CLASSES[:3])
        assert all(c not in CLASSES[3] for c in pw)


def test_enforcement_is_deterministic():
    charset = CryptoEngine.build_charset()
    required = CryptoEngine.required_sets()
    a = CryptoEngine.generate_password_deterministic(b"det", charset, 16, required)
    b = CryptoEngine.generate_password_deterministic(b"det", charset, 16, required)
    assert a == b


def test_length_one_still_contains_a_class():
    """Shorter than the class count: a deterministic subset is enforced."""
    charset = CryptoEngine.build_charset()
    required = CryptoEngine.required_sets()
    pw = CryptoEngine.generate_password_deterministic(b"one", charset, 1, required)
    assert len(pw) == 1
    assert pw in charset
    assert pw == CryptoEngine.generate_password_deterministic(
        b"one", charset, 1, required
    )


def test_length_below_class_count_is_stable():
    charset = CryptoEngine.build_charset()
    required = CryptoEngine.required_sets()
    for i in range(20):
        seed = b"short-%d" % i
        a = CryptoEngine.generate_password_deterministic(seed, charset, 2, required)
        b = CryptoEngine.generate_password_deterministic(seed, charset, 2, required)
        assert a == b and len(a) == 2


def test_longer_password_is_not_a_prefix():
    """A 24-char password must not start with the 16-char one for same inputs."""
    charset = CryptoEngine.build_charset()
    required = CryptoEngine.required_sets()
    short = CryptoEngine.generate_password_deterministic(
        b"same-input", charset, 16, required
    )
    long = CryptoEngine.generate_password_deterministic(
        b"same-input", charset, 24, required
    )
    assert not long.startswith(short)


def test_raw_expansion_still_rejects_bias():
    """Without required classes, expansion must be unbiased rejection sampling."""
    charset = CryptoEngine.build_charset()
    counts = {}
    for i in range(1000):
        pw = CryptoEngine.generate_password_deterministic(
            b"bias-%d" % i, charset, 4
        )
        for c in pw:
            counts[c] = counts.get(c, 0) + 1
    assert set(counts) <= set(charset)
    assert len(counts) > 40
