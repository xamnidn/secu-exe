"""Generation controller and request validation tests (no Tk needed)."""

import threading
import time

import pytest

from secu.ui.generation_controller import (
    GenerationController,
    InputError,
    prepare_request,
)

MASTER = "correct horse battery staple"
TAG = "ab" * 32


def make_request(**overrides):
    kwargs = dict(
        master_pass=MASTER,
        raw_service="  Google.COM ",
        flags=(True, False, True, False),
        version=3,
        length=20,
        device_id="",
        device_bind=False,
    )
    kwargs.update(overrides)
    return prepare_request(**kwargs)


def test_prepare_request_normalizes_and_builds_salt():
    request = make_request()
    assert request.service_name == "google.com"
    assert request.service_salt == "argon2id$v=19$m=65536,t=3,p=4::google.com:3"
    assert request.charset_size == 36
    assert request.flags == (True, False, True, False)
    assert request.warning is None


def test_prepare_request_device_binding_uses_device_id():
    request = make_request(device_id=TAG, device_bind=True)
    assert request.service_salt == (
        "argon2id$v=19$m=65536,t=3,p=4:" + TAG + ":google.com:3"
    )
    portable = make_request(device_id=TAG, device_bind=False)
    assert TAG not in portable.service_salt


def test_prepare_request_carries_warning():
    request = make_request(master_pass="abc")
    assert request.warning and "weak" in request.warning.lower()


@pytest.mark.parametrize(
    "overrides, title, error",
    [
        ({"master_pass": ""}, "Warning", False),
        ({"master_pass": "Type master password..."}, "Warning", False),
        ({"raw_service": ""}, "Service Name Required", False),
        ({"raw_service": "e.g., google.com"}, "Service Name Required", False),
        ({"raw_service": "my:bank"}, "Invalid Service Name", False),
        ({"master_pass": "password123"}, "Weak Master Password", False),
        ({"flags": (False, False, False, False)}, "No Character Class", False),
        ({"device_bind": True, "device_id": ""}, "Device Tag Unavailable", True),
    ],
)
def test_prepare_request_rejects_invalid_input(overrides, title, error):
    with pytest.raises(InputError) as exc_info:
        make_request(
            master_placeholder="Type master password...",
            service_placeholder="e.g., google.com",
            **overrides,
        )
    assert exc_info.value.title == title
    assert exc_info.value.error is error
    assert exc_info.value.message


def test_controller_success_and_poll_once():
    calls = []

    def derive(master, salt, length, upper, lower, numbers, symbols):
        calls.append((master, salt, length, upper, lower, numbers, symbols))
        return "derived-password"

    controller = GenerationController(derive=derive)
    request = make_request()
    gen_id = controller.start(request)
    assert gen_id == 1
    assert controller.busy is True
    outcome = _wait_for(controller.poll)
    assert outcome.ok is True
    assert outcome.password == "derived-password"
    assert outcome.service_name == "google.com"
    assert outcome.rotation_version == 3
    assert outcome.charset_size == 36
    assert calls == [
        (MASTER, request.service_salt, 20, True, False, True, False)
    ]
    assert controller.busy is False
    assert controller.poll() is None


def test_controller_reports_worker_error():
    def derive(*args):
        raise RuntimeError("derive failed")

    controller = GenerationController(derive=derive)
    controller.start(make_request())
    outcome = _wait_for(controller.poll)
    assert outcome.ok is False
    assert outcome.error == "derive failed"
    assert controller.busy is False


def test_controller_reports_empty_error_type_name():
    def derive(*args):
        raise RuntimeError()

    controller = GenerationController(derive=derive)
    controller.start(make_request())
    outcome = _wait_for(controller.poll)
    assert outcome.ok is False
    assert outcome.error == "RuntimeError"


def test_controller_ignores_start_while_busy():
    entered = threading.Event()
    release = threading.Event()
    calls = []

    def derive(*args):
        calls.append(args)
        entered.set()
        release.wait(2)
        return "pw"

    controller = GenerationController(derive=derive)
    request = make_request()
    first = controller.start(request)
    assert entered.wait(2)
    assert controller.start(request) is None
    assert len(calls) == 1
    release.set()
    outcome = _wait_for(controller.poll)
    assert first == 1 and outcome.ok and outcome.password == "pw"


def _wait_for(poll, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        outcome = poll()
        if outcome is not None:
            return outcome
        time.sleep(0.005)
    raise AssertionError("controller did not finish in time")
