"""Import/export round-trip through ConfigManager (backup -> set_device_id)."""

import pytest

from secu.core import backup
from secu.core.config_manager import ConfigManager

MASTER = "correct horse battery staple"


def test_backup_restores_tag_on_new_install(tmp_path):
    old = ConfigManager(config_dir=tmp_path / "old")
    tag = old.get_device_id()
    blob = backup.export_backup(tag, MASTER)

    new = ConfigManager(config_dir=tmp_path / "new")
    new_tag = new.get_device_id()
    assert new_tag != tag  # different installation, different tag

    restored = backup.import_backup(blob, MASTER)
    new.set_device_id(restored)
    assert new.get_device_id() == tag
    assert ConfigManager(config_dir=tmp_path / "new").get_device_id() == tag


def test_set_device_id_rejects_bad_input(tmp_path):
    cfg = ConfigManager(config_dir=tmp_path)
    with pytest.raises(Exception):
        cfg.set_device_id("not-hex")
    with pytest.raises(Exception):
        cfg.set_device_id("ab" * 31)
