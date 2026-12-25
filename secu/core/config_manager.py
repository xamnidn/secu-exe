"""Device tag storage.

The tag is a per-installation random identifier mixed into the salt for
device-bound passwords. It is not a cryptographic secret, but it is sealed at
rest with AES-256-GCM so that copying device.json alone does not reproduce
device-bound passwords.

Key handling:
  - Windows: the AES key is wrapped with DPAPI (per-user). Another account on
    the same machine cannot unwrap it.
  - Other platforms: the AES key lives in a 0600 file next to device.json.
    This protects against casual copying, not against the same user.

Legacy migration: device.json from SECU <= 1.3.0 holds a plaintext 64-hex
"device_id". It is read as-is so existing device-bound passwords keep working,
then re-saved in the sealed format.
"""

import base64
import contextlib
import json
import os
import secrets
import tempfile
import time

from secu.core.vault import (
    KEY_LEN,
    SealError,
    dpapi_available,
    dpapi_protect,
    dpapi_unprotect,
    new_data_key,
    open_sealed,
    seal,
)
from secu.utils.path import get_config_dir

TAG_BYTES = 32
_LOCK_TIMEOUT = 5.0
_LOCK_STALE = 30.0


class ConfigError(Exception):
    """Raised when the device tag cannot be created or read."""


class ConfigManager:
    def __init__(self, config_dir=None):
        self.config_dir = config_dir or get_config_dir()
        try:
            self.config_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ConfigError("config directory cannot be created") from exc
        self.device_file = self.config_dir / "device.json"
        self.key_file = self.config_dir / "device.key"
        self._lock_dir = self.config_dir / ".lock"
        self._tag = None

    # -- locking / atomic file I/O -------------------------------------------

    @contextlib.contextmanager
    def _lock(self):
        deadline = time.monotonic() + _LOCK_TIMEOUT
        while True:
            try:
                self._lock_dir.mkdir()
                break
            except FileExistsError:
                try:
                    if time.time() - self._lock_dir.stat().st_mtime > _LOCK_STALE:
                        self._lock_dir.rmdir()
                        continue
                except OSError:
                    pass
                if time.monotonic() >= deadline:
                    raise ConfigError("config directory is locked by another SECU process")
                time.sleep(0.05)
            except OSError as exc:
                raise ConfigError("config directory cannot be locked") from exc
        try:
            yield
        finally:
            try:
                self._lock_dir.rmdir()
            except OSError:
                pass

    @staticmethod
    def _write_atomic(path, data):
        fd, tmp = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
        ConfigManager._restrict(path)

    def _write_key_exclusive(self, blob):
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
        fd = os.open(self.key_file, flags, 0o600)
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(blob)
                fh.flush()
                os.fsync(fh.fileno())
        except BaseException:
            try:
                os.unlink(self.key_file)
            except OSError:
                pass
            raise
        self._restrict(self.key_file)

    # -- key storage ---------------------------------------------------------

    def _load_data_key(self):
        if not self.key_file.exists():
            key = new_data_key()
            try:
                blob = dpapi_protect(key) if dpapi_available() else key
            except SealError as exc:
                raise ConfigError("device key cannot be protected on this account") from exc
            try:
                self._write_key_exclusive(blob)
                return key
            except FileExistsError:
                pass  # another process created the key first; read it below
            except OSError as exc:
                raise ConfigError("device key file cannot be written") from exc

        try:
            raw = self.key_file.read_bytes()
        except OSError as exc:
            raise ConfigError("device key file cannot be read") from exc
        try:
            key = dpapi_unprotect(raw) if dpapi_available() else raw
        except SealError as exc:
            raise ConfigError("device key cannot be unwrapped on this account") from exc
        if len(key) != KEY_LEN:
            raise ConfigError("device key file is corrupt")
        return key

    @staticmethod
    def _restrict(path):
        try:
            if os.name != "nt":
                os.chmod(path, 0o600)
        except OSError:
            pass

    # -- tag -----------------------------------------------------------------

    def get_device_id(self):
        """Return the 64-hex device tag, creating it on first use.

        Raises ConfigError instead of silently weakening to a derived value:
        a device tag that can be recomputed from the home path is not a device
        binding at all.
        """
        if self._tag is not None:
            return self._tag

        with self._lock():
            if self._tag is not None:
                return self._tag

            data = {}
            if self.device_file.exists():
                try:
                    data = json.loads(self.device_file.read_text(encoding="utf-8"))
                except OSError as exc:
                    raise ConfigError("device.json cannot be read") from exc
                except ValueError as exc:
                    raise ConfigError(
                        "device.json is corrupt; refusing to replace it"
                    ) from exc
                if not isinstance(data, dict):
                    raise ConfigError("device.json is corrupt; refusing to replace it")

            if "device_id" in data:
                legacy = data.get("device_id")
                if isinstance(legacy, str) and self._valid_hex(legacy):
                    self._save(legacy, data)
                    self._tag = legacy
                    return legacy
                raise ConfigError(
                    "device.json has an invalid legacy device_id; refusing to replace it"
                )

            if "sealed_tag" in data:
                sealed = data.get("sealed_tag")
                if not isinstance(sealed, str):
                    raise ConfigError("device.json has an invalid sealed_tag")
                if not self.key_file.exists():
                    raise ConfigError(
                        "device key is missing; device-bound passwords cannot be "
                        "regenerated here"
                    )
                try:
                    key = self._load_data_key()
                    raw = open_sealed(
                        base64.b64decode(sealed, validate=True), key,
                        aad=b"secu-device-tag",
                    )
                except ConfigError:
                    raise
                except (SealError, ValueError, OSError) as exc:
                    raise ConfigError(
                        "device.json cannot be opened with this account's key. "
                        "Device-bound passwords cannot be regenerated here."
                    ) from exc
                if len(raw) != TAG_BYTES:
                    raise ConfigError("device.json contains a corrupt device tag")
                self._tag = raw.hex()
                return self._tag

            new_tag = secrets.token_hex(TAG_BYTES)
            self._save(new_tag, {})
            self._tag = new_tag
            return new_tag

    def set_device_id(self, tag_hex):
        """Replace the stored device tag (used by backup import)."""
        if not isinstance(tag_hex, str) or not self._valid_hex(tag_hex):
            raise ConfigError("invalid device tag")
        with self._lock():
            existing = {}
            if self.device_file.exists():
                try:
                    existing = json.loads(self.device_file.read_text(encoding="utf-8"))
                    if not isinstance(existing, dict):
                        existing = {}
                except (OSError, ValueError):
                    existing = {}
                self._backup_device_file()
            self._save(tag_hex, existing)
            self._tag = tag_hex

    def _backup_device_file(self):
        try:
            raw = self.device_file.read_bytes()
            self._write_atomic(self.device_file.with_name("device.json.bak"), raw)
        except OSError as exc:
            raise ConfigError(
                "existing device.json cannot be backed up; import aborted"
            ) from exc

    def _save(self, tag_hex, existing):
        key = self._load_data_key()
        sealed = seal(bytes.fromhex(tag_hex), key, aad=b"secu-device-tag")
        payload = dict(existing)
        payload.pop("device_id", None)
        payload["version"] = 2
        payload["sealed_tag"] = base64.b64encode(sealed).decode("ascii")
        try:
            self._write_atomic(
                self.device_file, json.dumps(payload, indent=2).encode("utf-8")
            )
        except OSError as exc:
            raise ConfigError("device.json cannot be written") from exc

    @staticmethod
    def _valid_hex(value):
        if not isinstance(value, str) or len(value) != TAG_BYTES * 2:
            return False
        # Require canonical lowercase hex: bytes.fromhex() also accepts
        # uppercase and whitespace, which would change the salt on migration.
        return value == value.lower() and all(c in "0123456789abcdef" for c in value)
