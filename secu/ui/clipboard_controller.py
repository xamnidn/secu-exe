"""Clipboard lifecycle and clear timers, independent of Tk widgets.

The view supplies callbacks for display changes and a Tk-like scheduler
(``after`` / ``after_cancel``). Tests can pass a fake scheduler and clipboard.
"""

from secu.utils.platform import ClipboardManager


class ClipboardController:
    FEEDBACK_MS = 1500
    CLEAR_MS = 10000
    TICK_MS = 1000
    COUNTDOWN_SECONDS = 10

    def __init__(
        self,
        root,
        clipboard=ClipboardManager,
        *,
        after=None,
        after_cancel=None,
        on_clear_display=None,
        on_countdown=None,
        on_status=None,
        on_restore_tip=None,
        on_copied=None,
        on_copy_reset=None,
    ):
        self._root = root
        self._clipboard = clipboard
        self._after = after or root.after
        self._after_cancel = after_cancel or root.after_cancel
        self._on_clear_display = on_clear_display or (lambda: None)
        self._on_countdown = on_countdown or (lambda text: None)
        self._on_status = on_status or (lambda text: None)
        self._on_restore_tip = on_restore_tip or (lambda text: None)
        self._on_copied = on_copied or (lambda: None)
        self._on_copy_reset = on_copy_reset or (lambda: None)

        self.clear_timer = None
        self.countdown_id = None
        self.remaining = 0
        self.current_service = ""
        self.current_version = 0
        self._clipboard_dirty = False
        self._copy_reset_id = None
        self._restore_id = None

    @property
    def clipboard_dirty(self):
        return self._clipboard_dirty

    def _cancel(self, attr):
        timer_id = getattr(self, attr)
        if timer_id is not None:
            self._after_cancel(timer_id)
            setattr(self, attr, None)

    def _show_transient_status(self, text):
        self._on_status(text)
        self._cancel("_restore_id")
        self._restore_id = self._after(
            self.FEEDBACK_MS, lambda: self._restore_status(text)
        )

    def _restore_status(self, text):
        self._restore_id = None
        self._on_restore_tip(text)

    def copy(self, text):
        if not text:
            return False
        self._clipboard.copy(self._root, text)
        self._clipboard_dirty = True
        self._on_copied()
        self._on_status("Copied! Clipboard clears in 10s")
        self._cancel("_copy_reset_id")
        self._copy_reset_id = self._after(
            self.FEEDBACK_MS, self._finish_copy_feedback
        )
        self.cancel_auto_clear()
        self._on_clear_display()
        self.clear_timer = self._after(self.CLEAR_MS, self._finalize_clipboard_clear)
        return True

    def _finish_copy_feedback(self):
        self._copy_reset_id = None
        self._on_copy_reset()

    def _finalize_clipboard_clear(self):
        if self._clipboard_dirty:
            self._clipboard.overwrite(self._root)
            self._clipboard_dirty = False
        self._show_transient_status("Clipboard cleared!")
        self.clear_timer = None

    def cancel_auto_clear(self):
        self._cancel("clear_timer")
        self._cancel("countdown_id")

    def begin_countdown(self, service, version):
        self.current_service = service
        self.current_version = version
        self.remaining = self.COUNTDOWN_SECONDS
        self.update_countdown()

    def update_countdown(self):
        if self.remaining > 0:
            self._on_countdown(
                f"{self.current_service} v{self.current_version} "
                f"\u2013 clears in {self.remaining}s"
            )
            self.remaining -= 1
            self.countdown_id = self._after(self.TICK_MS, self.update_countdown)
        else:
            self._perform_clear()

    def _perform_clear(self):
        self._on_clear_display()
        if self._clipboard_dirty:
            self._clipboard.overwrite(self._root)
            self._clipboard_dirty = False
        self._show_transient_status("Cleared!")
        self.clear_timer = None
        self.countdown_id = None
        self.remaining = 0
        self.current_service = ""
        self.current_version = 0

    def force_clear(self):
        self.cancel_auto_clear()
        self._perform_clear()
