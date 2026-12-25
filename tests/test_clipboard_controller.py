"""Clipboard/timer controller tests with a fake scheduler and clipboard."""

from secu.ui.clipboard_controller import ClipboardController


class FakeRoot:
    def __init__(self):
        self._next_id = 1
        self.tasks = {}

    def after(self, delay, callback):
        task_id = self._next_id
        self._next_id += 1
        self.tasks[task_id] = (delay, callback)
        return task_id

    def after_cancel(self, task_id):
        self.tasks.pop(task_id, None)

    def run_next(self):
        assert self.tasks, "no scheduled task"
        task_id = next(iter(self.tasks))
        delay, callback = self.tasks.pop(task_id)
        callback()
        return delay


class FakeClipboard:
    def __init__(self):
        self.copied = []
        self.overwrites = 0

    def copy(self, root, text):
        self.copied.append(text)

    def overwrite(self, root):
        self.overwrites += 1


class Recorder:
    def __init__(self):
        self.events = []

    def callback(self, name):
        def record(*args):
            self.events.append((name,) + args)

        return record


def make_controller():
    root = FakeRoot()
    clipboard = FakeClipboard()
    recorder = Recorder()
    controller = ClipboardController(
        root,
        clipboard,
        on_clear_display=recorder.callback("clear_display"),
        on_countdown=recorder.callback("countdown"),
        on_status=recorder.callback("status"),
        on_restore_tip=recorder.callback("restore_tip"),
        on_copied=recorder.callback("copied"),
        on_copy_reset=recorder.callback("copy_reset"),
    )
    return controller, root, clipboard, recorder.events


def test_copy_schedules_feedback_and_overwrite():
    controller, root, clipboard, events = make_controller()
    assert controller.copy("secret") is True
    assert clipboard.copied == ["secret"]
    assert controller.clipboard_dirty is True
    assert controller.clear_timer is not None
    assert ("clear_display",) in events
    assert ("copied",) in events
    assert ("status", "Copied! Clipboard clears in 10s") in events

    assert root.run_next() == 1500  # copy button reset
    assert ("copy_reset",) in events
    assert clipboard.overwrites == 0

    assert root.run_next() == 10000  # clipboard clear
    assert clipboard.overwrites == 1
    assert controller.clipboard_dirty is False
    assert controller.clear_timer is None
    assert ("status", "Clipboard cleared!") in events

    assert root.run_next() == 1500  # restore status bar
    assert ("restore_tip", "Clipboard cleared!") in events
    assert root.tasks == {}


def test_empty_copy_is_ignored():
    controller, root, clipboard, events = make_controller()
    assert controller.copy("") is False
    assert clipboard.copied == []
    assert clipboard.overwrites == 0
    assert events == []
    assert root.tasks == {}


def test_countdown_clears_after_ten_ticks():
    controller, root, clipboard, events = make_controller()
    controller.begin_countdown("google.com", 2)
    assert ("countdown", "google.com v2 \u2013 clears in 10s") in events
    assert controller.remaining == 9

    for _ in range(9):
        assert root.run_next() == 1000
    countdowns = [e[1] for e in events if e[0] == "countdown"]
    assert len(countdowns) == 10
    assert countdowns[-1] == "google.com v2 \u2013 clears in 1s"
    assert controller.remaining == 0

    assert root.run_next() == 1000  # reaches zero -> clear
    assert ("clear_display",) in events
    assert ("status", "Cleared!") in events
    assert clipboard.overwrites == 0  # clipboard was never touched
    assert controller.remaining == 0
    assert controller.current_service == ""
    assert controller.current_version == 0

    assert root.run_next() == 1500
    assert ("restore_tip", "Cleared!") in events
    assert root.tasks == {}


def test_copy_cancels_countdown_and_still_overwrites():
    controller, root, clipboard, events = make_controller()
    controller.begin_countdown("google.com", 1)
    assert controller.countdown_id is not None

    assert controller.copy("secret") is True
    assert controller.countdown_id is None
    assert ("clear_display",) in events

    root.run_next()  # copy feedback
    root.run_next()  # clipboard clear
    assert clipboard.overwrites == 1
    assert root.tasks  # restore status remains


def test_force_clear_overwrites_dirty_clipboard_and_cancels_timers():
    controller, root, clipboard, events = make_controller()
    controller.copy("secret")
    controller.force_clear()
    assert clipboard.overwrites == 1
    assert controller.clipboard_dirty is False
    assert controller.clear_timer is None
    assert controller.countdown_id is None
    assert ("status", "Cleared!") in events
    # Copy feedback + transient restore remain; clear/countdown timers are gone.
    assert len(root.tasks) == 2


def test_copy_twice_reschedules_feedback_and_clear():
    controller, root, clipboard, events = make_controller()
    controller.copy("first")
    controller.copy("second")
    assert clipboard.copied == ["first", "second"]
    assert len(root.tasks) == 2  # one feedback + one clear
    root.run_next()
    assert ("copy_reset",) in events
    root.run_next()
    assert clipboard.overwrites == 1
