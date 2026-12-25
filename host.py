"""Talking to Herdr, and reach's own settings."""

import json
import os
from pathlib import Path
import socket
import time


class ReachError(Exception):
    pass


def request(method, **params):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(30)
        connection.connect(os.environ["HERDR_SOCKET_PATH"])
        message = {"id": "reach", "method": method, "params": params}
        connection.sendall(json.dumps(message).encode() + b"\n")
        with connection.makefile("rb") as stream:
            reply = json.loads(stream.readline() or b"{}")
    if "result" not in reply:
        raise ReachError(reply.get("error", {}).get("message", "no reply from Herdr"))
    return reply["result"]


def get_snapshot():
    return request("session.snapshot")["snapshot"]


def notify(title, body=""):
    request("notification.show", title=title, body=body)


def here():
    """The pane below the popup."""
    return json.loads(os.environ["HERDR_PLUGIN_CONTEXT_JSON"]).get("focused_pane_id")


def folder_of(pane):
    return pane.get("foreground_cwd") or pane.get("cwd") or str(Path.home())


def config_path():
    return Path(os.environ["HERDR_PLUGIN_CONFIG_DIR"], "config.toml")


def read_config():
    path = config_path()
    if not path.exists():
        return {}
    try:
        import tomllib
    except ImportError:
        raise ReachError("config.toml needs Python 3.11 or later") from None
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise ReachError(f"config.toml: {error}") from None


def state_path(name):
    return Path(os.environ["HERDR_PLUGIN_STATE_DIR"], name)


def wait_for(condition, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.2)
    return False
