"""
tests/test_crypto_engine.py
===========================
Unit tests for SECU CryptoEngine.

Run with:
    pip install pytest
    pytest tests/ -v
"""

import math

import pytest

from secu.core.crypto_engine import (
    ARGON2_HASH_LEN,
    ARGON2_MEMORY_COST,
    ARGON2_PARALLELISM,
    ARGON2_TIME_COST,
    CryptoEngine,
)


# -- Charset Consistency ------------------------------------------------------

class TestCharsetConsistency:
    """Validate single source of truth: charset_size always matches build_charset."""

    def test_all_flags_consistent(self):
        flag_combos = [
            (u, l, n, s)
            for u in [True, False]
            for l in [True, False]
            for n in [True, False]
            for s in [True, False]
        ]
        for u, l, n, s in flag_combos:
            charset = CryptoEngine.build_charset(u, l, n, s)
            size = CryptoEngine.charset_size(u, l, n, s)
            assert len(charset) == size

    def test_symbol_count(self):
        full = CryptoEngine.build_charset(upper=False, lower=False,
                                           numbers=False, symbols=True)
        assert len(full) == 28

    def test_full_charset_size(self):
        """26 upper + 26 lower + 10 digits + 28 symbols = 90."""
        assert CryptoEngine.charset_size(True, True, True, True) == 90

    def test_alphanumeric_only(self):
        assert CryptoEngine.charset_size(True, True, True, False) == 62

    def test_no_charset_fallback(self):
        size = CryptoEngine.charset_size(False, False, False, False)
        assert size >= 1

    def test_charset_no_duplicates(self):
        charset = CryptoEngine.build_charset()
        assert len(charset) == len(set(charset))


# -- Deterministic Output -----------------------------------------------------

class TestDeterministicOutput:
    """Identical inputs must always produce identical passwords."""

    def test_same_seed_same_output(self):
        seed = b"secu_test_seed_abc123"
        charset = CryptoEngine.build_charset()
        pw1 = CryptoEngine.generate_password_deterministic(seed, charset, 16)
        pw2 = CryptoEngine.generate_password_deterministic(seed, charset, 16)
        assert pw1 == pw2

    def test_output_length_respected(self):
        seed = b"length_test_seed"
        charset = CryptoEngine.build_charset()
        for length in [8, 16, 32, 64, 128]:
            pw = CryptoEngine.generate_password_deterministic(seed, charset, length)
            assert len(pw) == length

    def test_different_seeds_different_output(self):
        charset = CryptoEngine.build_charset()
        pw1 = CryptoEngine.generate_password_deterministic(b"seed_aaa", charset, 32)
        pw2 = CryptoEngine.generate_password_deterministic(b"seed_bbb", charset, 32)
        assert pw1 != pw2

    def test_output_only_contains_charset_chars(self):
        seed = b"charset_validation_seed"
        charset = CryptoEngine.build_charset(upper=True, lower=True,
                                              numbers=True, symbols=False)
        pw = CryptoEngine.generate_password_deterministic(seed, charset, 32)
        for ch in pw:
            assert ch in charset

    def test_golden_vectors_cover_regression(self):
        """Fixed-output regression is in tests/test_vectors.py; see it there."""
        pytest.importorskip("json")

    def test_non_positive_length_rejected(self):
        charset = CryptoEngine.build_charset()
        for bad in (0, -1):
            with pytest.raises(ValueError):
                CryptoEngine.generate_password_deterministic(b"seed", charset, bad)

    def test_excessive_length_rejected(self):
        charset = CryptoEngine.build_charset()
        with pytest.raises(ValueError):
            CryptoEngine.generate_password_deterministic(b"seed", charset, 65536)


# -- Argon2 Parameters --------------------------------------------------------

class TestArgon2Parameters:
    """Validate Argon2 parameters meet OWASP minimum recommendations."""

    def test_memory_cost_fixed(self):
        assert ARGON2_MEMORY_COST == 65536

    def test_time_cost_minimum(self):
        assert ARGON2_TIME_COST >= 3

    def test_parallelism(self):
        assert ARGON2_PARALLELISM == 4

    def test_hash_len_minimum(self):
        assert ARGON2_HASH_LEN >= 32


# -- Entropy Calculation ------------------------------------------------------

class TestEntropyCalculation:
    def test_entropy_formula(self):
        assert CryptoEngine.entropy(16, 90) == pytest.approx(16 * math.log2(90))
        assert CryptoEngine.entropy(32, 62) == pytest.approx(32 * math.log2(62))
        assert CryptoEngine.entropy(128, 90) == pytest.approx(128 * math.log2(90))

    def test_entropy_increases_with_length(self):
        e16 = CryptoEngine.entropy(16, 90)
        e32 = CryptoEngine.entropy(32, 90)
        e128 = CryptoEngine.entropy(128, 90)
        assert e16 < e32 < e128

    def test_entropy_increases_with_charset(self):
        e_small = CryptoEngine.entropy(16, 26)
        e_large = CryptoEngine.entropy(16, 90)
        assert e_small < e_large
