"""Untrusted-input handling for the master password.

Master passwords are NOT normalized: NFC-normalizing now would change every
password derived by SECU <= 1.3.0. Instead the user gets told when their input
contains non-ASCII or surrounding whitespace, both of which are common sources
of "same password, different result" on another machine.
"""

import math
import os
from pathlib import Path

# Small embedded list of the most common passwords. Defence against the single
# most likely user behaviour; not a complete dictionary check.
COMMON_PASSWORDS = frozenset({
    "password", "password1", "password123", "123456", "12345678", "123456789",
    "1234567890", "qwerty", "qwerty123", "abc123", "letmein", "welcome",
    "monkey", "dragon", "football", "iloveyou", "admin", "login", "passw0rd",
    "master", "sunshine", "princess", "trustno1", "shadow", "superman",
    "qazwsx", "111111", "000000", "1q2w3e4r", "zaq12wsx", "qwertyuiop",
    "asdfghjkl", "p@ssw0rd", "p@ssword", "changeme", "secret", "root",
    "toor", "test", "guest", "admin123", "welcome1", "password!", "passw0rd!",
    "qwerty1", "1qaz2wsx", "iloveyou1",
})

_RAM_PROBE = Path("/proc/meminfo")


def master_entropy(password: str) -> float:
    """Rough entropy estimate of the master password, in bits.

    Character-class size times length. Deliberately simple: it is a warning
    signal, not a strength proof.
    """
    if not password:
        return 0.0
    size = 0
    if any(c.islower() for c in password):
        size += 26
    if any(c.isupper() for c in password):
        size += 26
    if any(c.isdigit() for c in password):
        size += 10
    if any(not c.isalnum() for c in password):
        size += 33
    return len(password) * math.log2(max(size, 1))


def assess_master(password: str) -> dict:
    """Return {'ok': bool, 'level': str, 'message': str} for the master password."""
    if not password:
        return {"ok": False, "level": "error", "message": "Master password cannot be empty."}

    if password.casefold() in COMMON_PASSWORDS:
        return {
            "ok": False,
            "level": "error",
            "message": "This master password is on the common-password list. Pick another.",
        }

    warnings = []
    if any(ord(c) > 127 for c in password):
        warnings.append(
            "Non-ASCII characters: the same text on another device may be stored "
            "as different Unicode forms and derive a different password."
        )
    if password != password.strip():
        warnings.append("Leading/trailing spaces are part of the master password.")
    if warnings:
        return {"ok": True, "level": "warn", "message": " ".join(warnings)}

    bits = master_entropy(password)
    if bits < 50:
        return {
            "ok": True,
            "level": "warn",
            "message": f"Master password looks weak (~{bits:.0f} bits). "
                       f"Use a random passphrase of at least 4 words.",
        }
    return {"ok": True, "level": "ok", "message": f"Master password strength: ~{bits:.0f} bits."}


def available_ram_bytes():
    """Best-effort available RAM in bytes, or None when unknown."""
    try:
        if os.name == "nt":
            import ctypes

            class _MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            status = _MEMORYSTATUSEX()
            status.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return int(status.ullAvailPhys)
        elif _RAM_PROBE.exists():
            for line in _RAM_PROBE.read_text().splitlines():
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        pass
    return None
