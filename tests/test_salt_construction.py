"""
tests/test_salt_construction.py
===============================
Salt format is the foundation of SECU's determinism.

v2:     argon2id$v=19$m=65536,t=3,p=4:{device}:{service}:{version}
legacy: v1.3.0:{device}:{service}:{version}

These tests call the real build_salt(), not a copy of it, so a change in
production code cannot pass unnoticed.
"""

import pytest

from secu.core.crypto_engine import PROFILE_LEGACY, PROFILE_V2, build_salt
from secu.utils.normalizer import ServiceNormalizer


class TestSaltFormat:
    def test_portable_salt_format(self):
        assert build_salt("google.com", 1) == f"{PROFILE_V2}::google.com:1"

    def test_device_bound_salt_format(self):
        tag = "abc123"
        assert build_salt("google.com", 1, tag) == f"{PROFILE_V2}:{tag}:google.com:1"

    def test_version_tag_present(self):
        assert build_salt("github.com", 1).startswith(PROFILE_V2)

    def test_legacy_prefix(self):
        assert build_salt("google.com", 1, legacy=True) == f"{PROFILE_LEGACY}::google.com:1"

    def test_service_lowercased_by_normalizer(self):
        lower = build_salt(ServiceNormalizer.normalize("google.com"), 1)
        upper = build_salt(ServiceNormalizer.normalize("GOOGLE.COM"), 1)
        mixed = build_salt(ServiceNormalizer.normalize("Google.Com"), 1)
        assert lower == upper == mixed

    def test_rotation_version_changes_salt(self):
        assert build_salt("google.com", 1) != build_salt("google.com", 2)

    def test_different_services_different_salts(self):
        assert build_salt("google.com", 1) != build_salt("github.com", 1)

    def test_portable_vs_device_bound_different(self):
        assert build_salt("google.com", 1) != build_salt("google.com", 1, "abc123")

    def test_v2_and_legacy_differ(self):
        assert build_salt("google.com", 1) != build_salt("google.com", 1, legacy=True)


class TestSaltDeterminism:
    def test_same_inputs_same_salt(self):
        a = build_salt("google.com", 1, "dev1")
        b = build_salt("google.com", 1, "dev1")
        assert a == b

    def test_salt_is_utf8_encodable(self):
        salt = build_salt("google.com", 1)
        assert isinstance(salt, str)
        assert len(salt.encode("utf-8")) > 0


class TestNormalizerFeedsSalt:
    """The normalizer and the salt builder must agree on what a service is."""

    def test_colon_is_rejected_before_salt(self):
        with pytest.raises(ValueError):
            ServiceNormalizer.normalize("my:bank")

    def test_whitespace_only_is_rejected(self):
        with pytest.raises(ValueError):
            ServiceNormalizer.normalize("   ")

    def test_control_char_rejected(self):
        with pytest.raises(ValueError):
            ServiceNormalizer.normalize("a\x00b")

    def test_nfc_normalization_is_cross_platform(self):
        composed = "caf\u00e9"
        decomposed = "cafe\u0301"
        assert (
            ServiceNormalizer.normalize(composed)
            == ServiceNormalizer.normalize(decomposed)
        )
