#!/usr/bin/env python3
"""reach: do things elsewhere in Herdr without leaving your pane. Herdr runs these in a popup.

  say    message another agent
  open   open a link or file that is on screen
"""

import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys

import links
from terminal import MOVES, Terminal, choose, clean, edit, fit

AGENT_KEYS = "123456789asdfghlzxvbnmpqwertyuio"  # without j and k, which move the selection
LINK_KEYS = "asdfghlqwertyuiopzxcvbnm123456789"
OPENER = "open" if sys.platform == "darwin" else "xdg-open"
# Opening one of these runs it, and any program can print a path. Show them in their folder instead.
RUNNABLE = {".action", ".app", ".command", ".desktop", ".jar", ".mpkg", ".pkg", ".terminal", ".tool", ".workflow"}


class ReachError(Exception):
    pass


def request(method, **params):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(10)
        connection.connect(os.environ["HERDR_SOCKET_PATH"])
        message = {"id": "reach", "method": method, "params": params}
        connection.sendall(json.dumps(message).encode() + b"\n")
        with connection.makefile("rb") as stream:
            reply = json.loads(stream.readline() or b"{}")
    if "result" not in reply:
        raise ReachError(reply.get("error", {}).get("message", "no reply from Herdr"))
    return reply["result"]


def notify(title, body=""):
    request("notification.show", title=title, body=body)


def here():
    """The pane below the popup."""
    return json.loads(os.environ["HERDR_PLUGIN_CONTEXT_JSON"]).get("focused_pane_id")


# --- say -------------------------------------------------------------------


def agent_items(snapshot, current):
    """Every other agent, under the key homerow shows for it, or else under the next free one."""
    tokens = {pane["pane_id"]: pane.get("tokens", {}).get("homerow") or "" for pane in snapshot["panes"]}
    workspaces = {workspace["workspace_id"]: workspace["label"] for workspace in snapshot["workspaces"]}
    keys = {pane: label[1:-1] for pane, label in tokens.items() if re.fullmatch(r"\[.\]", label)}
    keys = {pane: key for pane, key in keys.items() if key not in MOVES}
    free = iter([key for key in AGENT_KEYS if key not in keys.values()])
    items = []
    for agent in snapshot["agents"]:
        pane, status = agent["pane_id"], agent["agent_status"]
        key = keys.get(pane) or next(free, "")
        if pane == current:
            continue
        workspace = clean(workspaces.get(agent["workspace_id"], ""))
        title = clean(agent.get("terminal_title_stripped") or "") or agent.get("agent") or "agent"
        blocked = status == "blocked"  # Herdr refuses to type into an open question
        note = "has a question for you" if blocked else status
        items.append(
            {"key": key, "label": f"{workspace} · {title}", "note": note, "disabled": blocked, "pane": pane}
        )
    return items


def last_target():
    name = re.sub(r"[^A-Za-z0-9]", "_", os.environ["HERDR_SOCKET_PATH"])
    return Path(os.environ["HERDR_PLUGIN_STATE_DIR"], name + ".last")


def say(terminal):
    items = agent_items(request("session.snapshot")["snapshot"], here())
    if not items:
        return notify("Nobody to message", "There is no other agent")
    last = last_target()
    previous = last.read_text() if last.exists() else ""
    selected = next((index for index, item in enumerate(items) if item["pane"] == previous), 0)
    item = choose(terminal, "Message which agent?", items, selected)
    text, problem = "", ""
    while item:
        text = edit(terminal, f"To [{item['key']}] {item['label']}", text, problem)
        if text is None:
            return None
        try:
            request("agent.prompt", target=item["pane"], text=text)
        except ReachError as error:  # keep what was typed
            problem = f"Not sent: {clean(str(error))}"
            continue
        last.parent.mkdir(parents=True, exist_ok=True)
        last.write_text(item["pane"])
        return notify(f"Sent to {fit(item['label'], 40)}", fit(clean(text), 60))
    return None


# --- open ------------------------------------------------------------------


def read_rules():
    """The user's own commands: {"url": [...], "file": [...], ".md": [...]}"""
    path = Path(os.environ["HERDR_PLUGIN_CONFIG_DIR"], "config.toml")
    if not path.exists():
        return {}
    try:
        import tomllib
    except ImportError:
        raise ReachError("config.toml needs Python 3.11 or later") from None
    try:
        rules = tomllib.loads(path.read_text(encoding="utf-8")).get("open", {})
    except ValueError as error:
        raise ReachError(f"config.toml: {error}") from None
    for name, command in rules.items():
        if not (isinstance(command, list) and command and all(isinstance(part, str) for part in command)):
            raise ReachError(f'config.toml: "{name}" must be a list like ["code", "--goto"]')
    return rules


def opener(kind, target, rules):
    if kind == "url":
        return [*rules.get("url", [OPENER]), target]
    path = Path(target)
    if path.suffix in rules:
        return [*rules[path.suffix], target]
    program = path.is_file() and not path.suffix and os.access(path, os.X_OK)
    if path.suffix.lower() in RUNNABLE or program:
        return [OPENER, "-R", target] if OPENER == "open" else [OPENER, str(path.parent)]
    return [*rules.get("file", [OPENER]), target]


def shorten_path(path, folder):
    for base, prefix in ((folder, ""), (str(Path.home()), "~/")):
        if base and path.startswith(base.rstrip("/") + "/"):
            return prefix + path[len(base.rstrip("/")) + 1 :]
    return path


def open_link(terminal):
    snapshot = request("session.snapshot")["snapshot"]
    pane = next((pane for pane in snapshot["panes"] if pane["pane_id"] == here()), None)
    if not pane:
        raise ReachError("the pane is gone")
    rules = read_rules()
    folder = pane.get("foreground_cwd") or pane.get("cwd") or str(Path.home())
    columns = next(
        shown["rect"]["width"]
        for layout in snapshot["layouts"]
        for shown in layout["panes"]
        if shown["pane_id"] == pane["pane_id"]
    )
    screen = request("pane.read", pane_id=pane["pane_id"], source="visible")
    targets = links.find(screen.get("read", screen)["text"], folder, columns)
    if not targets:
        return notify("Nothing to open", "No link or file is on this screen")
    items = []
    for index, (kind, target, joined) in enumerate(targets):
        label = clean(target if kind == "url" else shorten_path(target, folder))
        key = LINK_KEYS[index] if index < len(LINK_KEYS) else ""
        items.append({"key": key, "label": label, "note": "joined lines" if joined else "", "kind": kind, "target": target})
    item = choose(terminal, "Open which link or file?", items)
    if item:
        launch(opener(item["kind"], item["target"], rules), folder)
    return None


def launch(command, folder):
    try:
        process = subprocess.Popen(  # a session of its own, so that it outlives the popup
            command, cwd=folder, start_new_session=True,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )  # fmt: skip
        failed = process.wait(timeout=3) != 0
    except subprocess.TimeoutExpired:  # still running: an editor, for example
        failed = False
    except OSError as error:
        raise ReachError(f"{command[0]}: {error.strerror}") from None
    if failed:
        raise ReachError(f"{command[0]} could not open {clean(command[-1])}")


def main(arguments):
    commands = {"say": say, "open": open_link}
    if len(arguments) != 1 or arguments[0] not in commands or "HERDR_PLUGIN_CONTEXT_JSON" not in os.environ:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    try:
        with Terminal() as terminal:
            commands[arguments[0]](terminal)
    except (EOFError, BrokenPipeError):
        return 1
    except (ReachError, OSError) as error:
        notify("reach", str(error))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
