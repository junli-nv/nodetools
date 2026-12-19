"""``nodeconsole`` - compute-tray SOL console.

Two modes, mirroring the legacy ``nodeconsole`` script plus the interactive
console from the ``sol`` suite:

* ``nodeconsole <noderange> [open|close]`` is the verbatim IPMI port. ``open``
  attaches the terminal to one node (``sol deactivate`` then, after a second,
  ``-C 17 -N 5 -R 5 sol activate usesolkeepalive``); ``close`` deactivates many
  nodes in parallel, prefixing each output line with ``<node>: ``.
* ``nodeconsole <node> --console`` (alias ``--interactive``) opens a raw SOL
  session backed by a pty, with an I/O log and optional reconnect. Ctrl-]
  detaches locally; Ctrl-C is forwarded to the remote console.
"""

import concurrent.futures
import errno
import json
import math
import os
import pty
import re
import select
import signal
import shutil
import subprocess
import sys
import termios
import time
import tty
from datetime import datetime

from nodetools_runtime.core.diagnostics import debug
from nodetools_runtime.errors import NodetoolsError
from nodetools_runtime.core.runtime import build_device
from nodetools_runtime.transport.ipmi import debug_ipmi_command

DEFAULT_CIPHER = 17
# Legacy ``open``: ``-N 5 -R 5`` on activate, plain defaults on deactivate.
_ACTIVATE_NET = ("-N", "5", "-R", "5")


def _argv(device, command, cipher=None, net=()):
    """Build an ipmitool argv for a device, honouring the credential mode.

    ``net`` is inserted verbatim (so callers can pass the legacy ``-N/-R``);
    an empty tuple omits it, matching the legacy ``close``/``deactivate``.
    """
    ipmi = device.ipmi
    if not ipmi or not ipmi.tool:
        raise RuntimeError("ipmitool not found")
    argv = [ipmi.tool, "-I", "lanplus", "-H", ipmi.address]
    env = os.environ.copy()
    if ipmi.user:
        argv += ["-U", ipmi.user]
    if ipmi.use_env:
        argv += ["-E"]
        env["IPMI_PASSWORD"] = ipmi.password or ""
    elif ipmi.password is not None:
        argv += ["-P", ipmi.password]
    if cipher is not None:
        argv += ["-C", str(cipher)]
    argv += [*net, *command]
    debug_ipmi_command(getattr(ipmi, "debug_label", None), argv,
                       password_env=env["IPMI_PASSWORD"] if ipmi.use_env else None)
    return argv, env


def _deactivate_argv(device, cipher=None):
    return _argv(device, ["sol", "deactivate"], cipher=cipher)


def _activate_argv(device, cipher=DEFAULT_CIPHER):
    return _argv(
        device,
        ["sol", "activate", "usesolkeepalive"],
        cipher=cipher,
        net=_ACTIVATE_NET,
    )


def close_all(hosts, options, emit=print):
    """Deactivate SOL sessions in parallel, reporting the result for each host."""
    def one(host):
        if not host.address:
            return 1, [f"{host.name}: no BMC address (missing from inventory)"]
        device = None
        try:
            device = build_device(host, options, apply_deadline=False, load_profile=False)
            argv, env = _deactivate_argv(device)
            proc = subprocess.run(
                argv, env=env, stdin=subprocess.DEVNULL, capture_output=True,
                text=True, errors="replace", timeout=options.timeout,
            )
            text = (proc.stdout or "") + (proc.stderr or "")
            if proc.returncode and not text.strip():
                text = f"ipmitool sol deactivate exited {proc.returncode}"
            return int(proc.returncode != 0), [
                f"{host.name}: {line}" for line in text.splitlines() if line.strip()
            ]
        except subprocess.TimeoutExpired:
            return 1, [f"{host.name}: ipmitool timed out"]
        except Exception as exc:  # noqa: BLE001 - reported per node
            return 1, [f"{host.name}: {type(exc).__name__}: {exc}"]
        finally:
            if device is not None:
                device.close()

    failed = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, options.jobs)) as pool:
        futures = [pool.submit(one, host) for host in hosts]
        for future in concurrent.futures.as_completed(futures):
            status, lines = future.result()
            failed |= status
            for line in lines:
                emit(line)
    return failed


def open_one(host, options):
    """Legacy ``open``: attach the terminal to a single node's SOL."""
    device = build_device(host, options, apply_deadline=False, load_profile=False)
    try:
        dargv, denv = _deactivate_argv(device, cipher=DEFAULT_CIPHER)
        try:
            subprocess.run(dargv, env=denv, stdin=subprocess.DEVNULL, timeout=options.timeout)
        except subprocess.TimeoutExpired:
            print(f"{host.name}: SOL deactivation timed out; attempting to attach", file=sys.stderr)
        time.sleep(1)
        aargv, aenv = _activate_argv(device)
        try:
            return subprocess.run(aargv, env=aenv).returncode
        except KeyboardInterrupt:
            print("\nnodeconsole: detached.", file=sys.stderr)
            return 130
    finally:
        device.close()


class _Log:
    """Timestamped JSON Lines console log (control characters are escaped)."""

    def __init__(self, path, host):
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        self.path = path
        self.file = os.fdopen(fd, "w", encoding="utf-8")
        self.host = host

    def record(self, direction, data):
        if isinstance(data, bytes):
            data = data.decode("utf-8", "backslashreplace")
        entry = {
            "time": datetime.now().astimezone().isoformat(timespec="milliseconds"),
            "host": self.host,
            "direction": direction,
            "data": data,
        }
        self.file.write(json.dumps(entry, ensure_ascii=True) + "\n")
        self.file.flush()

    def close(self):
        self.file.close()


def _label(host):
    return re.sub(r"[^A-Za-z0-9._-]", "_", host.address or host.name)[:100] or "bmc"


def _log_path(options, host):
    if options.log_file:
        return options.log_file
    stamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S_%f%z")
    return os.path.join(options.log_dir, "sol_{}_{}.jsonl".format(_label(host), stamp))


def _write_all(fd, data):
    while data:
        try:
            count = os.write(fd, data)
        except OSError as exc:
            if exc.errno == errno.EIO:
                return
            raise
        data = data[count:]


def _relay(fd, log):
    """Raw terminal relay. Returns ``"detached"`` or ``"disconnected"``."""
    input_fd, output_fd = sys.stdin.fileno(), sys.stdout.fileno()
    saved = termios.tcgetattr(input_fd)
    print(
        "Interactive SOL: Ctrl-] detaches; Ctrl-C is sent to the remote console.",
        file=sys.stderr,
        flush=True,
    )
    try:
        tty.setraw(input_fd, when=termios.TCSANOW)
        while True:
            ready, _, _ = select.select([input_fd, fd], [], [])
            if fd in ready:
                try:
                    data = os.read(fd, 65536)
                except OSError as exc:
                    if exc.errno != errno.EIO:
                        raise
                    data = b""
                if not data:
                    return "disconnected"
                if log:
                    log.record("OUT", data)
                _write_all(output_fd, data)
            if input_fd in ready:
                data = os.read(input_fd, 4096)
                if not data:
                    return "detached"
                before, separator, _ = data.partition(b"\x1d")
                if before:
                    _write_all(fd, before)
                if separator:
                    if log:
                        log.record("EVENT", "detached with Ctrl-]")
                    return "detached"
    finally:
        termios.tcsetattr(input_fd, termios.TCSANOW, saved)


def _exit_code(status):
    """Return the POSIX process exit code or negative signal on Python 3.8+."""
    if os.WIFEXITED(status):
        return os.WEXITSTATUS(status)
    if os.WIFSIGNALED(status):
        return -os.WTERMSIG(status)
    raise ValueError("Child has not exited")


def _reap(pid, fd):
    try:
        os.write(fd, b"~.")
    except OSError:
        pass
    for _ in range(20):
        try:
            exited, status = os.waitpid(pid, os.WNOHANG)
            if exited:
                return _exit_code(status)
        except ChildProcessError:
            return
        time.sleep(0.05)
    for signum in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.kill(pid, signum)
        except ProcessLookupError:
            break
        for _ in range(20):
            try:
                exited, status = os.waitpid(pid, os.WNOHANG)
                if exited:
                    return _exit_code(status)
            except ChildProcessError:
                return
            time.sleep(0.05)


def _ssh_session(host, options, *, interactive=False):
    address = host.vars.get("sol_ssh_host") or host.address
    user = options.user or host.vars.get("sol_ssh_user") or host.vars.get("bmc_username")
    try:
        port = int(host.vars.get("sol_ssh_port", 22))
    except (TypeError, ValueError):
        port = 0
    if not address or not 1 <= port <= 65535:
        raise NodetoolsError("configure a BMC address and valid sol_ssh_port")
    argv = ["ssh", "-tt", "-o", f"ConnectTimeout={math.ceil(options.timeout)}", "-p", str(port)]
    if user:
        argv += ["-l", user]
    argv += ["--", address]
    command = host.vars.get("sol_ssh_command")
    password = None
    if interactive and not command and host.vars.get("sol_ssh_profile"):
        from nodetools_runtime import oem
        command, password = oem.ssh_console(host, user, port, address) or (None, None)
    if password:
        if not shutil.which("sshpass"):
            raise NodetoolsError("automatic SSH login requires sshpass")
        argv[1:1] = ["-o", "NumberOfPasswordPrompts=2",
                     "-o", "PreferredAuthentications=keyboard-interactive,password"]
    if command:
        argv.append(command)
    debug(options.debug, "nodeconsole", f"{host.name}: SSH SOL {address}:{port}")
    return argv, password


def ssh_argv(host, options):
    return _ssh_session(host, options)[0]


def open_ssh(host, options):
    try:
        return subprocess.run(ssh_argv(host, options)).returncode
    except FileNotFoundError as exc:
        raise NodetoolsError("SSH SOL requires the OpenSSH client") from exc
    except KeyboardInterrupt:
        return 130


def _password_argv(argv, password):
    # Called only in the forked PTY child, with a fresh pipe per connection.
    secret = (password + "\n").encode()
    if len(secret) > 4096 or "\n" in password or "\r" in password:
        raise OSError(errno.EINVAL, "invalid SSH password format")
    reader, writer = os.pipe()
    with os.fdopen(writer, "wb") as stream:
        stream.write(secret)
    os.set_inheritable(reader, True)
    return ["sshpass", "-d", str(reader), *argv]


def attach(host, options, *, ssh=False):
    """Enhanced ``--console``: pty-backed SOL with logging and reconnect."""
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        print("nodeconsole: --console requires a terminal", file=sys.stderr)
        return 2
    command, password = _ssh_session(host, options, interactive=True) if ssh else (None, None)
    device = None if ssh else build_device(host, options, apply_deadline=False, load_profile=False)
    log = None
    try:
        if not options.no_log:
            path = _log_path(options, host)
            if options.log_file:
                if os.path.exists(path):
                    print("nodeconsole: --log-file already exists: {}".format(path), file=sys.stderr)
                    return 2
            else:
                os.makedirs(options.log_dir, exist_ok=True)
            log = _Log(path, host.address)
            log.record("EVENT", "console started")
            print(f"SOL log: {path} (output only).", file=sys.stderr)
        attempts = options.reconnect_attempts if options.reconnect else 1
        for attempt in range(1, attempts + 1):
            if attempt > 1:
                print(
                    "SOL disconnected; reconnecting in {:g}s ({}/{}). Ctrl-C cancels.".format(
                        options.reconnect_delay, attempt, attempts
                    ),
                    file=sys.stderr,
                    flush=True,
                )
                if log:
                    log.record("EVENT", "reconnect {}/{}".format(attempt, attempts))
                time.sleep(options.reconnect_delay)
            argv, env = (command, os.environ.copy()) if ssh else _activate_argv(device, cipher=options.cipher)
            sys.stdout.flush()
            sys.stderr.flush()
            pid, fd = pty.fork()
            if pid == 0:  # child: exec the console client on the pty
                try:
                    if password:
                        argv = _password_argv(argv, password)
                    os.execvpe(argv[0], argv, env)
                except OSError as exc:
                    print(f"nodeconsole: cannot start {argv[0]}: {exc.strerror}", file=sys.stderr, flush=True)
                    os._exit(127)
            try:
                outcome = _relay(fd, log)
            finally:
                try:
                    status = _reap(pid, fd)
                finally:
                    os.close(fd)
            if outcome == "detached" or (ssh and status == 0):
                return 0
            if password and status in (5, 6, 7, 127):
                print(f"nodeconsole: SSH failed (exit {status})", file=sys.stderr)
                return 1
            if attempt >= attempts:
                break
        print("nodeconsole: SOL reconnect attempts exhausted", file=sys.stderr)
        return 1
    finally:
        if log:
            log.record("EVENT", "console closed")
            log.close()
        if device is not None:
            device.close()
