"""Entry-point tests."""

import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_cli_help_works_without_tkinter():
    code = """
import builtins
import sys

real_import = builtins.__import__

def blocked_import(name, *args, **kwargs):
    if name == "tkinter" or name.startswith("tkinter."):
        raise ImportError("tkinter blocked for this test")
    return real_import(name, *args, **kwargs)

builtins.__import__ = blocked_import
import main

assert "tkinter" not in sys.modules
try:
    main.main(["--help"])
except SystemExit as exc:
    assert exc.code == 0
else:
    raise AssertionError("--help did not exit")
print("HEADLESS_CLI_OK")
"""
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert "HEADLESS_CLI_OK" in result.stdout
    assert "legacy" in result.stdout
