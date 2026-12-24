"""A real Herdr in a pseudo terminal, with its own config, state, plugins and session."""

import fcntl
import json
import os
from pathlib import Path
import pty
import re
import select
import struct
import subprocess
import tempfile
import termios
import time

ROOT = Path(__file__).resolve().parents[1]
CONFIG = """\
onboarding = false
[terminal]
default_shell = "/bin/sh"
shell_mode = "non_login"
[ui]
prompt_new_tab_name = false
[update]
version_check = false
manifest_check = false
"""
ESCAPES = re.compile(rb"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[@-Z\\-_])")


class Sandbox:
    plugin = ROOT

    def __init__(self, binary, config=CONFIG, columns=120, rows=70):
        self.columns, self.rows = columns, rows
        self.directory = tempfile.TemporaryDirectory(prefix="reach-", dir="/tmp")
        self.root = Path(self.directory.name).resolve()
        self.config = self.root / "herdr" / "config.toml"
        self.config.parent.mkdir()
        self.config.write_text(config)
        self.env = {key: os.environ[key] for key in ("PATH", "LANG", "LC_ALL") if key in os.environ}
        self.env.update(
            HOME=str(self.root), XDG_CONFIG_HOME=str(self.root), XDG_STATE_HOME=str(self.root / "state"),
            # Explicit, because `herdr` may be a wrapper that points at the user's real config.
            HERDR_CONFIG_PATH=str(self.config), TERM="xterm-256color", PS1="$ ",
        )
        self.command = [str(binary), "--session", "reach-test"]
        self.pid = None

    def start(self):
        self.pid, self.terminal = pty.fork()
        if self.pid == 0:
            fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack("HHHH", self.rows, self.columns, 0, 0))
            os.execve(self.command[0], self.command, self.env)
        assert self.wait(lambda: self.run("pane", "list", check=False).returncode == 0), "Herdr did not start"

    def stop(self):
        if self.pid:
            self.run("server", "stop", check=False)
            os.close(self.terminal)
            os.waitpid(self.pid, 0)
            self.pid = None

    def close(self):
        self.stop()
        self.directory.cleanup()

    def run(self, *arguments, check=True):
        result = subprocess.run(
            [*self.command, *arguments], env=self.env, capture_output=True, text=True, timeout=20
        )
        if check and result.returncode:
            raise AssertionError(f"herdr {' '.join(arguments)}: {result.stdout}{result.stderr}")
        return result

    def call(self, *arguments):
        return json.loads(self.run(*arguments).stdout)["result"]

    def pump(self, seconds):
        output, deadline = bytearray(), time.monotonic() + seconds
        while time.monotonic() < deadline:
            if select.select([self.terminal], [], [], 0.02)[0]:
                output += os.read(self.terminal, 65536)
        return bytes(output)

    def wait(self, condition, seconds=8):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            self.pump(0.05)
            if condition():
                return True
        return False

    def screen(self, taller=False):
        return ESCAPES.sub(b"", self.redraw(taller).encode()).decode()

    def redraw(self, taller=False):
        """Herdr only sends changed cells, so resize to make it draw everything.

        More columns wrap a popup's text again, and then some cells arrive twice. More rows don't.
        """
        if taller:
            self.rows += 1
        else:
            self.columns += 1
        fcntl.ioctl(self.terminal, termios.TIOCSWINSZ, struct.pack("HHHH", self.rows, self.columns, 0, 0))
        return self.pump(0.6).decode(errors="replace")

    def press(self, key):
        os.write(self.terminal, b"\x02")
        self.pump(0.1)
        os.write(self.terminal, key.encode())

    # Shortcuts for the tests

    def focused(self):
        return self.call("pane", "current")["pane"]["pane_id"]

    def read(self, pane):
        return self.run("pane", "read", pane, "--source", "visible").stdout

    def shell(self, pane, command):
        self.run("pane", "send-text", pane, command + "\n")

    def workspace(self, name):
        folder = self.root / name
        folder.mkdir(exist_ok=True)
        created = self.call("workspace", "create", "--label", name, "--cwd", str(folder), "--no-focus")
        return created["root_pane"]["pane_id"]

    def agent(self, pane, state="idle"):
        self.run("pane", "report-agent", pane, "--source", "custom:test", "--agent", "claude", "--state", state)
