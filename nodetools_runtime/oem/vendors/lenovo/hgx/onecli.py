"""Lenovo HGX AC cycle via XClarity Essentials OneCLI."""

import shutil
import subprocess
import tempfile
import time

from nodetools_runtime.errors import TransportError


def reseat(device):
    tool = shutil.which("onecli") or shutil.which("/opt/lenovo/onecli/onecli")
    if not tool:
        raise TransportError(
            "OneCLI missing. Run nodetools_runtime/oem/vendors/lenovo/hgx/ins-onecli.sh --install"
        )
    opts = device.options
    user = device.cred("bmc_username")
    password = opts.password if opts.password is not None else device.cred("bmc_password")
    if not (user and password and device.address):
        raise TransportError("OneCLI requires BMC address and credentials")
    timeout = opts.timeout if opts.timeout_explicit else 60
    if device.deadline_start is not None:
        timeout = min(timeout, device.deadline_start + opts.node_timeout - time.monotonic())
    if timeout <= 0:
        raise TransportError("deadline exceeded before OneCLI reseat")
    try:
        with tempfile.TemporaryDirectory() as work:
            result = subprocess.run(
                [tool, "ospower", "acpower", "--bmc", f"{user}:{password}@{device.address}"],
                cwd=work, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, timeout=timeout,
            )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise TransportError(f"OneCLI {type(exc).__name__}; verify state before retrying") from None
    if result.returncode:
        raise TransportError(f"OneCLI exited {result.returncode}; verify state before retrying")
    return [f"{device.name}: AC cycle requested via OneCLI"]
