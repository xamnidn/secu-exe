# Threat Model — SECU v3.0.0

## What SECU protects against

- **Password theft from storage.** Passwords are never written to disk or sent
  over the network. A stolen disk image does not contain your site passwords.
- **Offline guessing of one password.** Derivation is Argon2id
  (`m=64 MiB, t=3, p=4`), so each guess costs ~0.1–0.2 s and 64 MiB on a normal
  CPU. A strong master password makes guessing infeasible.
- **Cross-service reuse.** A unique salt per service/version yields a unique
  password per site.
- **Device-tag confidentiality at rest.** `device.json` holds the tag sealed
  with AES-256-GCM. On Windows the data key is wrapped with DPAPI (current
  user), so another account or a copied `device.json` alone cannot reproduce
  device-bound passwords.
- **Accidental tag replacement.** Writes are atomic under a lock directory;
  a corrupt or non-canonical `device.json` raises `ConfigError` and is left
  untouched instead of being replaced with a new tag. Backup import keeps the
  previous file as `device.json.bak`.
- **Weak backup master choices.** `export-backup` rejects an empty master,
  a cancelled dialog, and common-password masters; `import-backup` rejects an
  empty master and non-canonical tags. The backup is AES-256-GCM under an
  Argon2id-derived key with a random salt.
- **Casual clipboard exposure.** The clipboard is overwritten with random data
  10 seconds after COPY, and on app close.
- **Salt injection via the service name.** `:` and every Unicode category `C`
  character (control, format, surrogate, private-use, unassigned) are
  rejected before salt construction.
- **Out-of-range CLI parameters.** `--version` is bounded to 1-999 and
  `--length` to 8-128; the core also rejects non-positive or oversized length
  and an all-off character-class set.

## What SECU does NOT protect against

- **A weak master password.** This is the single most likely failure. If your
  master is a common password or short phrase, every derived password falls
  quickly. The app refuses known-common passwords and warns on low estimated
  entropy, but cannot prove strength.
- **Malware on the same machine.** A keylogger, screen recorder, or process
  reading clipboard history while the password is displayed/copied can capture
  it. "Bind to device" is not protection against this: DPAPI unwraps for the
  same logged-in user.
- **OS clipboard history and third-party managers.** Windows Clipboard History
  (Win+V), macOS Universal Clipboard, Ditto, CopyQ, etc. may retain a copy.
  Disable them for use with SECU.
- **Unicode-normalization confusion in the master password.** The master is
  taken byte-for-byte after UTF-8 encoding. The same visual text typed in a
  different normalization form produces a different password. The app warns
  when non-ASCII characters are present but does not normalize.
- **A forgotten master password.** There is no recovery mechanism.
- **Single-device loss (device-bound mode).** If "Bind to device" is on and the
  device tag or its DPAPI-protected key is lost, device-bound passwords cannot
  be regenerated on another machine. `python main.py export-backup` writes an
  encrypted backup opened only with the master password; that is the
  documented migration path.
- **Legacy v1.3.0 passwords.** These used a different salt and a memory cost
  that depended on the machine. Use the legacy profile; do not expect the v2/v3
  output to match.
- **An unsigned binary.** The packaged EXE is not code-signed, so SmartScreen
  and antivirus reputation are not proof of origin. Verify the hash out of band.

## Trust boundaries

- Master password: entered in the UI, held in a Python string during derivation.
  Not persisted.
- Derived password: shown in the output field and clipboard, cleared after 10 s.
- Device tag: stored sealed in `%APPDATA%/secu/device.json`; key in
  `%APPDATA%/secu/device.key`, DPAPI-wrapped on Windows, 0600 elsewhere.
- CLI backup: written only to the user-supplied output path and protected by
  the master password.
- No network, no telemetry, no cloud sync.

## Residual risks accepted

- Python's immutable strings may leave copies in process memory until garbage
  collection.
- Tkinter widgets retain the displayed password briefly; it is cleared from the
  widget after 10 seconds and on close.
- Clipboard overwrite still races with a third-party clipboard manager that
  copies the value before the 10-second timer fires.
- A stale lock directory left by a crashed process is removed only after 30
  seconds; concurrent startup waits up to 5 seconds before raising `ConfigError`.
- Argon2id parameters are fixed at `m=64 MiB`; lower values were rejected to
  preserve the cross-device "same password" promise.
- No independent third-party cryptographic audit has been performed; assurance
  comes from the test suite and code review.
