"""DGX B100/B200 nvfwupd workflow from nodefirmware.dgx."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

from nodetools_runtime.core.diagnostics import debug
from nodetools_runtime.errors import NodetoolsError, TransportError

MODELS = ("DGX B100", "DGX B200")
supports_config = True


def run(device, path, system, component, package, apply=False, reflash=False, config=None):
    variables = getattr(device, "vars", {})
    if (getattr(device, "role", None) != "compute" or variables.get("platform") != "hgx"
            or variables.get("oem") not in ("dgx", "nvidia")
            or system.get("Model") not in MODELS
            or path != "/redfish/v1/Systems/DGX"):
        raise NodetoolsError("nvfwupd requires the configured DGX B100/B200 host system")
    if component not in ("hgx", "mb"):
        raise NodetoolsError("DGX firmware component must be hgx or mb")
    if reflash:
        raise NodetoolsError("this nvfwupd adapter does not define a reflash override")
    package = Path(package)
    if package.suffix.lower() != ".fwpkg" or not package.is_file() or package.stat().st_size == 0:
        raise NodetoolsError("provide a nonempty vendor .fwpkg file")
    if config is None:
        raise NodetoolsError("DGX nvfwupd requires --config with the component-specific JSON file")
    config = Path(config)
    try:
        payload = json.loads(config.read_text())
    except (OSError, ValueError) as exc:
        raise NodetoolsError("cannot read nvfwupd JSON configuration: " + type(exc).__name__) from None
    if not isinstance(payload, (dict, list)) or not payload:
        raise NodetoolsError("nvfwupd configuration must be a nonempty JSON object or array")
    tool = shutil.which("nvfwupd")
    if not tool:
        raise NodetoolsError("nvfwupd not found on the management host")
    digest = hashlib.sha256()
    with package.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    report = f"DGX {component} package={package.name} SHA256={digest.hexdigest()} config={config.name}"
    if not apply:
        return report + "; preflight passed"
    user, password = device.cred("bmc_username"), device.cred("bmc_password")
    if not user or not password:
        raise NodetoolsError("DGX firmware update requires BMC credentials")
    options = getattr(device, "options", None)
    seconds = (getattr(options, "node_timeout", None)
               if not getattr(options, "node_timeout_default", True) else None) or 3600
    tracing = getattr(options, "debug", False)
    debug(tracing, "nvfwupd:" + device.name, f"update_fw component={component} package={package.name}")
    command = [tool, "-v", "-t", "ip=" + device.address, "user=" + user, "password=" + password,
               "update_fw", "-p", str(package.resolve()), "-y", "-s", str(config.resolve())]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=seconds)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise TransportError("nvfwupd " + type(exc).__name__
                             + "; inspect the update state before retrying") from None
    if result.returncode:
        raise TransportError(f"nvfwupd exited {result.returncode}; inspect the update state before retrying")
    debug(tracing, "nvfwupd:" + device.name, "update_fw exit=0")
    return report + "; nvfwupd completed. Verify installed versions; activate separately as required."
