"""Golden-vector tests: the portable-determinism contract.

These vectors pin the exact KDF output for fixed inputs. They must pass on
every supported OS, otherwise the "same inputs, same password on any device"
promise is broken. Generated once and committed; never regenerated casually.
"""

import json
from pathlib import Path

import pytest

from secu.core.crypto_engine import (
    ARGON2_MEMORY_COST,
    ARGON2_TIME_COST,
    PROFILE_LEGACY,
    PROFILE_V2,
    CryptoEngine,
    HAS_ARGON,
    build_salt,
)

pytestmark = pytest.mark.skipif(not HAS_ARGON, reason="argon2-cffi not installed")

VECTORS = json.loads(
    (Path(__file__).parent / "vectors" / "kdf_v2.json").read_text()
)


def test_profile_is_fixed():
    """KDF parameters are constants, never adjusted at runtime."""
    assert VECTORS["profile"] == PROFILE_V2
    assert ARGON2_MEMORY_COST == 65536
    assert ARGON2_TIME_COST == 3


def test_salt_format_v2():
    salt = build_salt("google.com", 1)
    assert salt == f"{PROFILE_V2}::google.com:1"


def test_salt_format_legacy():
    salt = build_salt("google.com", 1, legacy=True)
    assert salt == f"{PROFILE_LEGACY}::google.com:1"


def test_salt_includes_device_tag():
    tag = "ab" * 32
    salt = build_salt("google.com", 1, tag)
    assert salt == f"{PROFILE_V2}:{tag}:google.com:1"


@pytest.mark.parametrize("vector", VECTORS["vectors"], ids=lambda v: v["master"][:12])
def test_golden_vector(vector):
    """Exact output for a fixed input. A failure here means every user password changes."""
    actual = CryptoEngine.derive_password(
        vector["master"],
        vector["salt"],
        vector["length"],
        vector["upper"],
        vector["lower"],
        vector["numbers"],
        vector["symbols"],
        legacy=vector.get("legacy", False),
    )
    assert actual == vector["expected"], (
        f"KDF output changed for {vector['master']!r} / {vector['salt']!r}. "
        "Existing users would lose access to their passwords. This needs a "
        "major version bump and a user notice."
    )
