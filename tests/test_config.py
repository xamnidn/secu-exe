"""Device tag storage tests. Never touches the real user config directory."""

import json

import pytest

from secu.core.config_manager import ConfigError, ConfigManager


def make(tmp_path):
    return ConfigManager(config_dir=tmp_path)


def test_creates_64_hex_tag(tmp_path):
    cfg = make(tmp_path)
    tag = cfg.get_device_id()
    assert len(tag) == 64
    assert all(c in "0123456789abcdef" for c in tag)


def test_tag_is_stable_across_instances(tmp_path):
    a = make(tmp_path).get_device_id()
    b = make(tmp_path).get_device_id()
    assert a == b


def test_tag_is_not_stored_in_plaintext(tmp_path):
    cfg = make(tmp_path)
    tag = cfg.get_device_id()
    raw = cfg.device_file.read_text()
    assert tag not in raw
    payload = json.loads(raw)
    assert "device_id" not in payload
    assert payload["version"] == 2


def test_sealed_tag_requires_key(tmp_path):
    cfg = make(tmp_path)
    tag = cfg.get_device_id()
    cfg.key_file.unlink()  # simulated copy of only device.json
    with pytest.raises(ConfigError):
        make(tmp_path).get_device_id()
    assert tag  # silence unused


def test_tampered_sealed_tag_fails(tmp_path):
    cfg = make(tmp_path)
    cfg.get_device_id()
    payload = json.loads(cfg.device_file.read_text())
    sealed = bytearray(__import__("base64").b64decode(payload["sealed_tag"]))
    sealed[-1] ^= 1
    payload["sealed_tag"] = __import__("base64").b64encode(bytes(sealed)).decode()
    cfg.device_file.write_text(json.dumps(payload))
    with pytest.raises(ConfigError):
        make(tmp_path).get_device_id()


def test_legacy_plaintext_is_migrated(tmp_path):
    legacy_tag = "a" * 64
    (tmp_path / "device.json").write_text(json.dumps({"device_id": legacy_tag}))
    cfg = make(tmp_path)
    assert cfg.get_device_id() == legacy_tag
    payload = json.loads(cfg.device_file.read_text())
    assert payload["version"] == 2
    assert "device_id" not in payload
    # and it stays readable afterwards
    assert make(tmp_path).get_device_id() == legacy_tag


def test_invalid_legacy_refuses_to_replace_tag(tmp_path):
    path = tmp_path / "device.json"
    original = json.dumps({"device_id": "not-hex"})
    path.write_text(original)
    with pytest.raises(ConfigError):
        make(tmp_path).get_device_id()
    assert path.read_text() == original


@pytest.mark.parametrize("legacy", ["A" * 64, "a" * 63 + " ", " " + "a" * 63])
def test_non_canonical_legacy_tag_rejected(tmp_path, legacy):
    path = tmp_path / "device.json"
    path.write_text(json.dumps({"device_id": legacy}))
    with pytest.raises(ConfigError):
        make(tmp_path).get_device_id()
    assert json.loads(path.read_text())["device_id"] == legacy


def test_corrupt_device_json_is_preserved(tmp_path):
    path = tmp_path / "device.json"
    path.write_text("{not valid json")
    with pytest.raises(ConfigError):
        make(tmp_path).get_device_id()
    assert path.read_text() == "{not valid json"


def test_import_backs_up_existing_device_file(tmp_path):
    cfg = make(tmp_path)
    cfg.get_device_id()
    old_raw = cfg.device_file.read_text()
    new_tag = "b" * 64
    cfg.set_device_id(new_tag)
    assert (tmp_path / "device.json.bak").read_text() == old_raw
    assert make(tmp_path).get_device_id() == new_tag


def test_set_device_id_rejects_non_canonical_tag(tmp_path):
    cfg = make(tmp_path)
    for bad in ("B" * 64, "b" * 63 + " ", " " + "b" * 63):
        with pytest.raises(ConfigError):
            cfg.set_device_id(bad)


def test_no_home_path_fallback(tmp_path):
    """A failed read must raise, not silently derive a guessable tag."""
    (tmp_path / "device.json").write_text(
        json.dumps({"sealed_tag": "U0VDVTIA"})  # truncated
    )
    with pytest.raises(ConfigError):
        make(tmp_path).get_device_id()


def test_key_file_is_created_and_permissions_restricted(tmp_path):
    cfg = make(tmp_path)
    cfg.get_device_id()
    assert cfg.key_file.exists()
    if __import__("os").name != "nt":
        mode = cfg.key_file.stat().st_mode & 0o777
        assert mode == 0o600
    assert cfg.device_file.stat().st_size > 0
