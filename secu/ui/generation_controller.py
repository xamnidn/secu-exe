"""Password-generation state without any Tk dependency.

The view collects widget values on the main thread, calls ``prepare_request``
and ``start``, then polls with ``poll`` from its Tk timer. The Argon2 work
runs on a worker thread and only touches a queue.
"""

import queue
import threading
from dataclasses import dataclass

from secu.core.crypto_engine import CryptoEngine, build_salt
from secu.utils.master_pass import assess_master
from secu.utils.normalizer import ServiceNormalizer


class InputError(Exception):
    """Validation error that the view should show in a dialog."""

    def __init__(self, title, message, *, error=False):
        super().__init__(message)
        self.title = title
        self.message = message
        self.error = error


@dataclass(frozen=True)
class GenerationRequest:
    master: str
    service_name: str
    rotation_version: int
    length: int
    flags: tuple
    charset_size: int
    service_salt: str
    warning: str | None = None


@dataclass(frozen=True)
class GenerationOutcome:
    ok: bool
    password: str = ""
    error: str = ""
    service_name: str = ""
    rotation_version: int = 0
    charset_size: int = 0
    warning: str | None = None


def prepare_request(
    master_pass,
    raw_service,
    flags,
    version,
    length,
    device_id,
    device_bind,
    *,
    master_placeholder="",
    service_placeholder="",
):
    """Validate inputs and build the immutable request passed to the worker."""
    if not master_pass or master_pass == master_placeholder:
        raise InputError("Warning", "Master password cannot be empty.")

    if not raw_service or raw_service == service_placeholder:
        raise InputError(
            "Service Name Required",
            "Service name is required as a unique salt per site.\n\n"
            "Without it, every site would receive an identical password.\n"
            "Enter a domain or service name (e.g., google.com).",
        )

    try:
        service_name = ServiceNormalizer.normalize(raw_service)
    except (TypeError, ValueError) as exc:
        raise InputError("Invalid Service Name", str(exc)) from exc

    verdict = assess_master(master_pass)
    if not verdict["ok"]:
        raise InputError("Weak Master Password", verdict["message"])
    warning = verdict["message"] if verdict["level"] == "warn" else None

    flags = tuple(bool(flag) for flag in flags)
    if len(flags) != 4:
        raise ValueError("flags must contain upper, lower, numbers, and symbols")
    if not any(flags):
        raise InputError(
            "No Character Class",
            "Enable at least one character class: uppercase, lowercase, "
            "numbers, or symbols.",
        )
    charset_size = CryptoEngine.charset_size(*flags)

    if device_bind and not device_id:
        raise InputError(
            "Device Tag Unavailable",
            "Device-bound mode needs the local device tag, but it could not be "
            "loaded. Turn off 'Bind to device' to use portable mode.",
            error=True,
        )
    device_component = device_id if device_bind else ""
    service_salt = build_salt(service_name, version, device_component)

    return GenerationRequest(
        master=master_pass,
        service_name=service_name,
        rotation_version=version,
        length=length,
        flags=flags,
        charset_size=charset_size,
        service_salt=service_salt,
        warning=warning,
    )


class GenerationController:
    """Run one derivation at a time and return its result on the main thread."""

    def __init__(self, derive=None):
        self._derive = derive or CryptoEngine.derive_password
        self._queue = queue.Queue()
        self._next_id = 0
        self._active_id = 0
        self._busy = False

    @property
    def busy(self):
        return self._busy

    def start(self, request):
        if self._busy:
            return None
        self._next_id += 1
        gen_id = self._next_id
        self._active_id = gen_id
        self._busy = True
        thread = threading.Thread(
            target=self._worker,
            args=(gen_id, request),
            daemon=True,
        )
        thread.start()
        return gen_id

    def _worker(self, gen_id, request):
        try:
            password = self._derive(
                request.master,
                request.service_salt,
                request.length,
                *request.flags,
            )
            outcome = GenerationOutcome(
                ok=True,
                password=password,
                service_name=request.service_name,
                rotation_version=request.rotation_version,
                charset_size=request.charset_size,
                warning=request.warning,
            )
        except Exception as exc:
            # Always answer, or the Generate button stays disabled forever.
            outcome = GenerationOutcome(
                ok=False,
                error=str(exc) or type(exc).__name__,
                service_name=request.service_name,
                rotation_version=request.rotation_version,
                charset_size=request.charset_size,
                warning=request.warning,
            )
        self._queue.put((gen_id, outcome))

    def poll(self):
        """Return the active result once, or None while still working."""
        result = None
        while True:
            try:
                gen_id, outcome = self._queue.get_nowait()
            except queue.Empty:
                break
            if gen_id != self._active_id:
                continue  # superseded request
            self._busy = False
            result = outcome
        return result
