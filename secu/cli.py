"""Command-line access for the two jobs the GUI does not expose.

The GUI has no recovery or backup screens, so these live here:

  legacy           regenerate a password created by SECU <= 1.3.0
  export-backup    write the device tag sealed with AES-256-GCM
  import-backup    restore that tag on another machine

Run `python main.py --help`.
"""

import argparse
import getpass
import sys

from secu.core.backup import BackupError, export_backup, import_backup
from secu.core.config_manager import ConfigError, ConfigManager
from secu.core.crypto_engine import CryptoEngine, HAS_ARGON, build_salt
from secu.utils.master_pass import assess_master
from secu.utils.normalizer import ServiceNormalizer


def ask_secret(prompt):
    """Ask for a secret.

    The frozen windowed EXE has no stdin/stdout, so getpass cannot work there.
    When stdin is not a tty, use a Tk dialog instead.
    """
    if sys.stdin is not None and sys.stdin.isatty():
        try:
            return getpass.getpass(prompt)
        except (KeyboardInterrupt, EOFError):
            return None
    import tkinter as tk
    from tkinter import simpledialog

    root = tk.Tk()
    root.withdraw()
    try:
        return simpledialog.askstring("SECU", prompt, show="*", parent=root)
    finally:
        root.destroy()


def _has_console():
    """True when there is a real console to print to (source run or console build)."""
    if getattr(sys, "frozen", False) and sys.stdout is None:
        return False
    try:
        return sys.stdout.isatty() or not getattr(sys, "frozen", False)
    except (AttributeError, ValueError):
        return False


def emit(text, title="SECU"):
    """Show a result. The windowed EXE has no console, so fall back to a dialog."""
    if _has_console():
        print(text)
        return
    import tkinter as tk
    from tkinter import messagebox

    root = tk.Tk()
    root.withdraw()
    try:
        messagebox.showinfo(title, text, parent=root)
    finally:
        root.destroy()


def generate(service, version, length=16, legacy=False, device_bind=False,
             upper=True, lower=True, numbers=True, symbols=True, master=None):
    """Derive one password. `master` is required; callers prompt for it."""
    if not HAS_ARGON:
        raise RuntimeError("argon2-cffi is not installed")

    service_name = ServiceNormalizer.normalize(service)

    if master is None:
        master = ask_secret("Master password:")
    if not master:
        raise ValueError("master password cannot be empty")

    device_tag = ""
    if device_bind:
        device_tag = ConfigManager().get_device_id()
    salt = build_salt(service_name, version, device_tag, legacy=legacy)
    return CryptoEngine.derive_password(
        master, salt, length, upper, lower, numbers, symbols, legacy=legacy
    )


def _warn(text):
    """Show a warning. The windowed EXE has no stderr; use a dialog there."""
    if getattr(sys, "frozen", False):
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        try:
            messagebox.showwarning("SECU", text, parent=root)
        finally:
            root.destroy()
    else:
        print(text, file=sys.stderr)


def _cmd_generate(args):
    _warn(
        "Legacy profile: salt prefix 'v1.3.0'. This only matches SECU <= 1.3.0 "
        "output where v1.3.0 used a 64 MiB memory cost."
    )
    password = generate(
        args.service, args.version, args.length, True, args.device,
        args.upper, args.lower, args.numbers, args.symbols,
    )
    emit(password, title="SECU - legacy password")


def _cmd_export(args):
    master = ask_secret("Master password:")
    if not master:
        raise ValueError("master password cannot be empty")
    confirm = ask_secret("Repeat master password:")
    if confirm != master:
        emit("Master passwords do not match.", title="SECU - error")
        return 2
    verdict = assess_master(master)
    if not verdict["ok"]:
        emit(verdict["message"], title="SECU - error")
        return 2
    if verdict["level"] == "warn":
        _warn(verdict["message"])
    tag = ConfigManager().get_device_id()
    data = export_backup(tag, master)
    with open(args.out, "wb") as fh:
        fh.write(data)
    emit(f"Encrypted device backup written to {args.out}",
         title="SECU - export complete")
    return 0


def _cmd_import(args):
    with open(args.path, "rb") as fh:
        data = fh.read()
    master = ask_secret("Master password for the backup:")
    if not master:
        raise ValueError("master password cannot be empty")
    tag = import_backup(data, master)
    ConfigManager().set_device_id(tag)
    emit("Device tag restored.", title="SECU - import complete")
    return 0


def _bounded_int(min_value, max_value):
    def parse(value):
        try:
            number = int(value)
        except ValueError:
            raise argparse.ArgumentTypeError(f"invalid int value: {value!r}")
        if not min_value <= number <= max_value:
            raise argparse.ArgumentTypeError(
                f"must be between {min_value} and {max_value}"
            )
        return number
    return parse


def build_parser():
    parser = argparse.ArgumentParser(
        prog="SECU",
        description="Deterministic password generator. Without a subcommand the GUI starts.",
    )
    sub = parser.add_subparsers(dest="command")

    gen = sub.add_parser("legacy", help="regenerate a password from SECU <= 1.3.0")
    gen.add_argument("--service", required=True, help="service name, e.g. google.com")
    gen.add_argument("--version", type=_bounded_int(1, 999), default=1,
                     help="rotation version (1-999)")
    gen.add_argument("--length", type=_bounded_int(8, 128), default=16,
                     help="password length (8-128)")
    gen.add_argument("--device", action="store_true", help="include the local device tag")
    gen.add_argument("--upper", action="store_true", default=True)
    gen.add_argument("--no-upper", dest="upper", action="store_false")
    gen.add_argument("--lower", action="store_true", default=True)
    gen.add_argument("--no-lower", dest="lower", action="store_false")
    gen.add_argument("--numbers", action="store_true", default=True)
    gen.add_argument("--no-numbers", dest="numbers", action="store_false")
    gen.add_argument("--symbols", action="store_true", default=True)
    gen.add_argument("--no-symbols", dest="symbols", action="store_false")
    gen.set_defaults(func=_cmd_generate)

    exp = sub.add_parser("export-backup", help="write an encrypted device-tag backup")
    exp.add_argument("--out", required=True, help="output file, e.g. secu.secubackup")
    exp.set_defaults(func=_cmd_export)

    imp = sub.add_parser("import-backup", help="restore a device tag from a backup")
    imp.add_argument("--in", dest="path", required=True, help="backup file")
    imp.set_defaults(func=_cmd_import)

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 0
    try:
        return args.func(args)
    except (BackupError, ConfigError, ValueError, RuntimeError, OSError) as exc:
        if getattr(sys, "frozen", False):
            import tkinter as tk
            from tkinter import messagebox

            root = tk.Tk()
            root.withdraw()
            try:
                messagebox.showerror("SECU - error", str(exc), parent=root)
            finally:
                root.destroy()
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 1
