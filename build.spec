# -*- mode: python ; coding: utf-8 -*-
"""One-file GUI build of SECU v3.0.0 as SECUV3.exe.

Build (PyInstaller 6.22.3):
    pyinstaller --clean --noconfirm --distpath "%USERPROFILE%\\Desktop" build.spec
"""

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

ARGON2_BINARIES = collect_dynamic_libs("argon2")
ARGON2_DATAS = collect_data_files("argon2")

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=ARGON2_BINARIES,
    datas=ARGON2_DATAS,
    hiddenimports=[
        "argon2",
        "argon2.low_level",
        "argon2._password_hasher",
        "_argon2_cffi_bindings",
        "cryptography",
        "cryptography.hazmat.primitives.ciphers.aead",
        "cryptography.hazmat.bindings._rust",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter.test",
        "unittest",
        "pytest",
        "email",
        "http",
        "xml",
        "xmlrpc",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="SECUV3",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="secu.ico",
)
