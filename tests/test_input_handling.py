"""Normalizer and master-password assessment tests."""

import pytest

from secu.utils.master_pass import assess_master, master_entropy
from secu.utils.normalizer import ServiceNormalizer


class TestServiceNormalizer:
    def test_lowercase_and_strip(self):
        assert ServiceNormalizer.normalize("  Google.COM ") == "google.com"

    def test_nfc_equivalence(self):
        composed = "caf\u00e9"
        decomposed = "cafe\u0301"
        assert (
            ServiceNormalizer.normalize(composed)
            == ServiceNormalizer.normalize(decomposed)
        )

    def test_empty_rejected(self):
        with pytest.raises(ValueError):
            ServiceNormalizer.normalize("   ")

    def test_control_characters_rejected(self):
        with pytest.raises(ValueError):
            ServiceNormalizer.normalize("a\x00b")
        with pytest.raises(ValueError):
            ServiceNormalizer.normalize("a\nb")
        with pytest.raises(ValueError):
            ServiceNormalizer.normalize("pay\u200bpal.com")

    def test_colon_rejected(self):
        with pytest.raises(ValueError):
            ServiceNormalizer.normalize("my:bank")

    def test_non_string_rejected(self):
        with pytest.raises(TypeError):
            ServiceNormalizer.normalize(123)

    def test_is_valid(self):
        assert ServiceNormalizer.is_valid("google.com")
        assert not ServiceNormalizer.is_valid("google:com")
        assert not ServiceNormalizer.is_valid("   ")

    def test_preview_never_raises(self):
        assert ServiceNormalizer.preview("my:bank") == "my:bank"
        assert ServiceNormalizer.preview(123) == ""


class TestMasterAssessment:
    def test_common_password_rejected(self):
        verdict = assess_master("password123")
        assert verdict["ok"] is False

    def test_common_password_rejected_case_insensitively(self):
        for candidate in ("Password1", "Passw0rd!", "PASSW0RD!"):
            assert assess_master(candidate)["ok"] is False

    def test_short_password_warns(self):
        verdict = assess_master("abc")
        assert verdict["ok"] is True
        assert verdict["level"] == "warn"
        assert "weak" in verdict["message"].lower()

    def test_non_ascii_warns(self):
        verdict = assess_master("correct horse caf\u00e9 staple")
        assert verdict["ok"] is True
        assert verdict["level"] == "warn"
        assert "non-ascii" in verdict["message"].lower()

    def test_leading_space_warns(self):
        verdict = assess_master(" correct horse battery staple")
        assert verdict["ok"] is True
        assert verdict["level"] == "warn"

    def test_non_ascii_and_space_warnings_are_combined(self):
        verdict = assess_master(" caf\u00e9 passphrase ")
        assert verdict["ok"] is True
        assert verdict["level"] == "warn"
        assert "non-ascii" in verdict["message"].lower()
        assert "spaces" in verdict["message"].lower()

    def test_strong_passphrase_ok(self):
        verdict = assess_master("correct horse battery staple")
        assert verdict["ok"] is True
        assert verdict["level"] == "ok"

    def test_entropy_monotonic_in_length(self):
        assert master_entropy("abc") < master_entropy("abcdef")
        assert master_entropy("") == 0
