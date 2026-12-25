import ctypes
import sys


def _enable_dpi_awareness():
    try:
        PROCESS_PER_MONITOR_DPI_AWARE = 2
        ctypes.windll.shcore.SetProcessDpiAwareness(PROCESS_PER_MONITOR_DPI_AWARE)
    except Exception:
        pass


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv:
        from secu.cli import main as cli_main

        return cli_main(argv)

    _enable_dpi_awareness()
    import tkinter as tk
    from secu.ui.app import SecuApp

    root = tk.Tk()
    root._secu_app = SecuApp(root)  # keep a strong reference; Tk does not
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
