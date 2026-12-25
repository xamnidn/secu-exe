# CHANGELOG — SECU

## v3.0.0 — code quality, hardening, documentation, and reproducible build

No cryptographic profile change: derived passwords are identical to v2.0.0
(same `argon2id$v=19$m=65536,t=3,p=4` salt profile and golden vectors).

### Security and stability (v2.0.0 hardening included)

- Backup: reject empty/cancelled master on export/import; reject common
  master on export; `import-backup` writes `device.json.bak` before replacing
  the tag; export/import require canonical lowercase 64-hex tags.
- Config storage: `device.json` corruption or unreadable legacy tags raise
  `ConfigError` and are preserved; atomic writes with fsync, lock directory,
  exclusive `device.key` creation, strict base64 validation, and I/O errors
  wrapped as `ConfigError`.
- CLI: `--version` bounded 1-999, `--length` 8-128, cancelled prompts treated
  as errors, startup and export validate the master password.
- Core: reject non-positive/oversized lengths and all-off character classes;
  wrap missing `argon2` as `RuntimeError`.
- Input handling: reject all Unicode category `C` characters in service names;
  common-password check is lowercase/casefold and includes `Passw0rd!`.
  Combined non-ASCII and leading/trailing-space warnings.
- GUI: all-off character classes are rejected; entropy label uses the
  generation-time charset snapshot; advanced overlay guards animation state;
  worker catches `Exception` only; startup catches config/seal errors and
  falls back to portable mode.

### Code quality

- Split `main_view.py` into `AdvancedPanel`, `GenerationController`, and
  `ClipboardController`; UI views only wire widgets and dialogs.
- Added controller unit tests with fake scheduler/clipboard; added headless
  CLI test proving `tkinter` is not imported on the CLI path.
- Replaced wildcard theme imports with explicit imports; removed unused
  `VERSION_TAG` and dead `_pick` parameter (output-compatible).
- `main.py` lazy-imports Tk only for the GUI path; DPI setup runs only there.
- Pinned runtime dependencies in `pyproject.toml` to match `requirements.txt`;
  added pinned `test` and `build` optional extras.
- Single canonical one-file spec `build.spec` (removed outdated
  `SECU_V2.spec`), correct `_argon2_cffi_bindings` hidden import, output
  `SECUV3.exe`.
- Updated README, THREAT_MODEL, help/About views, `docs/help.md`, and this
  changelog for actual v3 behavior and limits.

### Tests

- 142 tests pass (`python -m pytest -q`), including 23 new tests covering
  generation validation/controller, clipboard/timer controller, combined
  master warnings, and headless CLI import.

## v2.0.0

### Breaking change: derived passwords differ from v1.3.0

The salt format changed and character classes are now enforced. Passwords
created with SECU <= 1.3.0 are NOT reproduced by the default v2 profile.
Run `python main.py legacy --service <name>` to regenerate an old password,
then rotate to the new profile. The legacy profile keeps the old
salt format and skips class enforcement, but uses a fixed 64 MiB memory cost:
it reproduces v1.3.0 output only where v1.3.0 also used 64 MiB (always on
Windows/macOS, and on Linux with ≥ 512 MiB free RAM).

Reason: v1.3.0 adjusted the Argon2 memory cost from available RAM. Two machines
with different free memory derived different passwords from identical inputs,
which silently broke the "portable, same password everywhere" promise. The
memory cost is now a fixed constant.

### New files

- `secu/core/vault.py`: AES-256-GCM `seal`/`open_sealed` with versioned magic
  header, Argon2id `derive_key()`, DPAPI wrappers with correct 64-bit
  `argtypes`.
- `secu/core/backup.py`: encrypted device-tag backup
  (`SECUBK1 + salt(16) + AES-256-GCM sealed tag`).
- `secu/utils/master_pass.py`: `assess_master()` rejects common passwords and
  warns on weak/non-ASCII masters; master is never normalized.
- `tests/vectors/kdf_v2.json`: golden KDF vectors including one legacy vector.
- `docs/THREAT_MODEL.md`: protections, non-protections, and residual risks.

### Modified files

- `secu/core/crypto_engine.py`: fixed 64 MiB memory cost, `PROFILE_V2` and
  `PROFILE_LEGACY`, single `build_salt()`, deterministic class enforcement,
  legacy mode skips enforcement to preserve old output.
- `secu/core/config_manager.py`: sealed device tag, DPAPI-wrapped key, legacy
  plaintext migration, removed `sha256(home)` fallback.
- `secu/utils/normalizer.py`: rejects empty results and control characters.
- `secu/ui/views/main_view.py`: Tk values read on main thread, queue-based
  result poller with generation id, master assessment before derivation,
  readable entropy.
- `secu/ui/app.py`: clear clipboard/output on close; device-tag failure shows
  an error instead of crashing.
- `main.py`: corrected DPI call (`shcore.SetProcessDpiAwareness`).
- Documentation: README, help view, About view corrected (no auto-copy claim,
  fixed memory value, legacy and AES scope documented).

### Build (v2.0.0)

- `requirements.txt` pinned.
- `SECU_V2.spec`: one-file GUI build `SECU_V2.exe` with PyInstaller 6.22.3.
