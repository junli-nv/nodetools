"""ipmitool wrapper.

Password passing honours both conventions:

* default: ``-U user -P pass`` on the command line (matches the legacy scripts);
* environment mode (``use_env=True`` or ``NODETOOLS_IPMI_ENV``): ``-U user -E``
  with the value supplied through ``IPMI_PASSWORD`` so it never appears in the
  process table.
"""

import os
import shlex
import shutil
import subprocess
import time

from nodetools_runtime.core.diagnostics import debug
from ..errors import TransportError, TransportTimeout

_FALLBACK_TOOL = "/cm/local/apps/ipmitool/1.8.19/ipmitool"


def debug_ipmi_command(label, argv, *, password_env=None):
    if not label:
        return
    safe = list(argv)
    if "-P" in safe:
        index = safe.index("-P")
        safe[index:index + 2] = ["-E"]
    for index in range(len(safe) - 4):
        if safe[index:index + 3] == ["user", "set", "password"]:
            safe[index + 4] = "[redacted]"
    command = shlex.join(safe)
    debug(True, "ipmi:" + label, command)


def find_ipmitool():
    found = shutil.which("ipmitool")
    if found:
        return found
    if os.path.exists(_FALLBACK_TOOL):
        return _FALLBACK_TOOL
    return None


def env_mode_default():
    return os.environ.get("NODETOOLS_IPMI_ENV", "").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )


class Ipmi:
    def __init__(self, address, user, password, use_env=None, timeout=10, tool=None):
        self.address = address
        self.debug_label = None
        self.user = user
        self.password = password
        self.timeout = timeout
        self.retry_interval = 2
        self.retries = 1
        self.tool = tool or find_ipmitool()
        self.use_env = env_mode_default() if use_env is None else use_env
        self._deadline = None
        self.transport_errors = 0

    def set_deadline(self, deadline):
        """Absolute time.monotonic() value past which no new command is run."""
        self._deadline = deadline

    def _remaining(self):
        if self._deadline is None:
            return None
        return self._deadline - time.monotonic()

    def _argv(self, command):
        argv = [self.tool, "-I", "lanplus", "-H", self.address]
        if self.user:
            argv += ["-U", self.user]
        if self.use_env:
            argv += ["-E"]
        elif self.password is not None:
            argv += ["-P", self.password]
        argv += ["-N", str(self.retry_interval), "-R", str(self.retries)]
        return argv + list(command)

    def _run(self, command):
        if not self.user or not self.password:
            raise TransportError("IPMI credentials are missing")
        label = "ipmi:" + (self.debug_label or "")
        operation = command[0]
        if not self.tool:
            raise TransportError("ipmitool not found")
        remaining = self._remaining()
        if remaining is not None and remaining <= 0:
            raise TransportTimeout("node deadline exceeded before IPMI request")
        timeout = self.timeout
        if remaining is not None:
            timeout = min(timeout, remaining)
        env = dict(os.environ)
        if self.use_env:
            env["IPMI_PASSWORD"] = self.password or ""
        argv = self._argv(command)
        debug_ipmi_command(self.debug_label, argv,
                           password_env=env["IPMI_PASSWORD"] if self.use_env else None)
        try:
            proc = subprocess.run(
                argv,
                capture_output=True,
                text=True,
                timeout=timeout,
                env=env,
            )
        except subprocess.TimeoutExpired:
            debug(self.debug_label, label, "ipmitool {} timed out".format(operation))
            self.transport_errors += 1
            raise TransportTimeout("IPMI request timed out after {:.2g}s".format(timeout)) from None
        except OSError as exc:
            self.transport_errors += 1
            raise TransportError("ipmitool failed to start: {}".format(exc)) from exc
        debug(self.debug_label, label, "ipmitool {} exit={}".format(operation, proc.returncode))
        if proc.returncode != 0:
            self.transport_errors += 1
            safe_command = list(command)
            secrets = [self.password]
            if safe_command[:3] == ["user", "set", "password"] and len(safe_command) >= 5:
                secrets.append(safe_command[4])
                safe_command[4] = "[redacted]"
            message = "ipmitool {} exited {}".format(" ".join(safe_command), proc.returncode)
            detail = " ".join((proc.stderr or "").split())
            if detail:
                for secret in secrets:
                    if secret:
                        detail = detail.replace(secret, "[credential]")
                message += ": " + detail[:400]
            raise TransportError(message)
        return proc.stdout

    def sdr(self, sdr_type=None):
        """Return {sensor_name: first_value_token} for an ``sdr`` query."""
        command = ["sdr"]
        if sdr_type:
            command += ["type", sdr_type]
        out = self._run(command)
        readings = {}
        for line in out.splitlines():
            if "|" not in line:
                continue
            name, _, rest = line.partition("|")
            name = name.strip()
            if not name:
                continue
            # Typed SDR rows use sensor ID | status | entity | reading.
            fields = rest.split("|")
            if sdr_type and len(fields) >= 4 and fields[0].strip().lower().endswith("h"):
                rest = fields[3]
            tokens = rest.split()
            value = tokens[0] if tokens else ""
            readings[name] = value
        return readings

    def raw(self, *payload):
        out = self._run(["raw"] + [hex(b) if isinstance(b, int) else b for b in payload])
        return out.strip()

    def run(self, *command):
        """Run an arbitrary ipmitool command, returning raw stdout."""
        return self._run(list(command))

    def power(self, action):
        """``ipmitool ... power <action>`` (status/on/off/cycle/reset)."""
        if action != "status":
            return self._run(["power", "soft" if action == "shutdown" else action])
        # Only this idempotent read may be repeated. Keep packet retries and
        # per-process timeouts unchanged; _run also clamps to the node deadline.
        for attempt in range(1, 4):
            try:
                return self._run(["power", "soft" if action == "shutdown" else action])
            except TransportError as exc:
                message = str(exc).lower()
                fatal = ("password", "authentication", "unauthorized", "privilege",
                         "invalid user", "invalid command", "unsupported", "cipher")
                transient = ("unable to get chassis power status",
                             "get device id command failed", "no valid response",
                             "session timeout", "timed out", "temporarily unavailable",
                             "bmc busy", "node busy")
                if (any(word in message for word in fatal)
                        or not any(word in message for word in transient)):
                    raise
                delay = 0.25 * attempt
                remaining = self._remaining()
                if attempt == 3 or (remaining is not None and remaining <= delay):
                    raise type(exc)(
                        "{} (power status failed after {} attempt(s))".format(exc, attempt)
                    ) from None
                debug(self.debug_label, "ipmi:" + (self.debug_label or ""),
                      "power status retry {}/3 after a transport failure".format(attempt + 1))
                time.sleep(delay)
