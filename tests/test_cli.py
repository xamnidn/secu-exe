"""CLI tests: legacy recovery and the encrypted device-tag backup path."""

import pytest

from secu.cli import build_parser, generate, main
from secu.core.crypto_engine import HAS_ARGON

pytestmark = pytest.mark.skipif(not HAS_ARGON, reason="argon2-cffi not installed")

LEGACY_VECTOR = "f~zf2#=!m>H&DYLV"


def test_legacy_matches_v130_output():
    assert generate("google.com", 1, 16, legacy=True, master="master") == LEGACY_VECTOR


def test_v2_differs_from_legacy():
    v2 = generate("google.com", 1, 16, master="master")
    assert v2 != LEGACY_VECTOR


def test_service_is_normalized():
    a = generate("  Google.COM ", 1, 16, master="correct horse battery staple")
    b = generate("google.com", 1, 16, master="correct horse battery staple")
    assert a == b


def test_empty_master_rejected():
    with pytest.raises(ValueError):
        generate("google.com", 1, 16, master="")


def test_invalid_service_rejected():
    with pytest.raises(ValueError):
        generate("   ", 1, 16, master="master")
    with pytest.raises(ValueError):
        generate("my:bank", 1, 16, master="master")


def test_symbols_can_be_disabled():
    pw = generate("github.com", 1, 16, symbols=False,
                  master="correct horse battery staple")
    assert not any(c in "!@#$%^&*()_+-=[]{}|;:,.<>?/~" for c in pw)


def test_no_character_class_rejected():
    with pytest.raises(ValueError):
        generate("github.com", 1, 16, upper=False, lower=False,
                 numbers=False, symbols=False, master="master")


def test_invalid_length_rejected():
    with pytest.raises(ValueError):
        generate("github.com", 1, 0, legacy=True, master="master")


def test_length_and_version_bounds_enforced():
    parser = build_parser()
    for bad in (["--length", "0"], ["--length", "129"], ["--version", "0"],
                ["--version", "1000"]):
        with pytest.raises(SystemExit):
            parser.parse_args(["legacy", "--service", "google.com"] + bad)
    args = parser.parse_args(
        ["legacy", "--service", "google.com", "--length", "8", "--version", "999"]
    )
    assert args.length == 8 and args.version == 999


def test_parser_has_expected_subcommands():
    parser = build_parser()
    for cmd in ("legacy", "export-backup", "import-backup"):
        with pytest.raises(SystemExit) as exc:
            parser.parse_args([cmd, "--help"])
        assert exc.value.code == 0


def test_main_without_command_prints_help(capsys):
    assert main([]) == 0
    assert "legacy" in capsys.readouterr().out


def test_main_reports_errors(capsys):
    code = main(["legacy", "--service", "   "])
    assert code == 1
    assert "Error:" in capsys.readouterr().err


def test_export_rejects_cancelled_master(monkeypatch, tmp_path):
    import secu.cli as cli
    monkeypatch.setattr(cli, "ask_secret", lambda prompt: None)
    out = tmp_path / "backup.secubackup"
    assert cli.main(["export-backup", "--out", str(out)]) == 1
    assert not out.exists()


def test_export_rejects_common_master(monkeypatch, tmp_path):
    import secu.cli as cli
    monkeypatch.setattr(cli, "ask_secret", lambda prompt: "password123")
    out = tmp_path / "backup.secubackup"
    assert cli.main(["export-backup", "--out", str(out)]) == 2
    assert not out.exists()
