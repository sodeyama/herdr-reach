#!/usr/bin/env python3
"""reach: do things elsewhere in Herdr without leaving your pane. Herdr runs these in a popup.

  say        see what this session and every other one is doing, go there or answer from here
  delegate   hand a request to a new agent in a worktree of its own
  compact    compact the Claude Code sessions whose context is nearly full
  open       open a link or file that is on screen
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import compact
from delegate import delegate, start
from host import ReachError, folder_of, get_snapshot, here, notify, read_config, request
import links
import status
from terminal import BOLD, DIM, MOVES, YELLOW, Terminal, choose, clean, edit, fit, mark

AGENT_KEYS = "123456789asdfghlzxvbnmpqwertyuio"  # without j and k, which move the selection
LINK_KEYS = "asdfghlqwertyuiopzxcvbnm123456789"
OPENER = "open" if sys.platform == "darwin" else "xdg-open"
# Opening one of these runs it, and any program can print a path. Show them in their folder instead.
RUNNABLE = {".action", ".app", ".command", ".desktop", ".jar", ".mpkg", ".pkg", ".terminal", ".tool", ".workflow"}


# --- say -------------------------------------------------------------------


def describe(agent):
    session = agent.get("agent_session") or {}
    try:
        newest = status.read_log(agent.get("agent"), session.get("value") if session.get("kind") == "id" else None)
    except OSError:
        newest = {}
    return status.describe(newest, working=agent["agent_status"] == "working")


def title_of(agent):
    title, kind = clean(agent.get("terminal_title_stripped") or ""), agent.get("agent") or "agent"
    # The title of a branched Claude session is an old prompt, and some agents show their command line.
    return "" if title.endswith("(Branch)") or title.startswith(f"{kind} -") else title or kind


def more(about):
    """What it was asked, what the job is about and where it stands, as far as the log tells."""
    request = fit(clean(status.plain(about["request"])), 300)
    latest = "" if about["summary"] == about["recap"] else clean(about["summary"])
    parts = (("Asked", request), ("Recap", clean(about["recap"])), ("Latest", latest))
    return [f"{name + ':':8}{text}" for name, text in parts if text]


def agent_items(snapshot, details, now):
    """Every agent, those that wait for you first, the longest wait on top.

    Each has the key homerow shows for it, or else the next free one.
    """
    tokens = {pane["pane_id"]: pane.get("tokens", {}).get("homerow") or "" for pane in snapshot["panes"]}
    workspaces = {workspace["workspace_id"]: workspace["label"] for workspace in snapshot["workspaces"]}
    keys = {pane: label[1:-1] for pane, label in tokens.items() if re.fullmatch(r"\[.\]", label)}
    keys = {pane: key for pane, key in keys.items() if key not in MOVES}
    free = iter([key for key in AGENT_KEYS if key not in keys.values()])
    items = []
    for agent, about in zip(snapshot["agents"], details):
        pane, state = agent["pane_id"], agent["agent_status"]
        key = keys.get(pane) or next(free, "")
        workspace = clean(workspaces.get(agent["workspace_id"], ""))
        title = title_of(agent)
        note, detail, rank = state, (clean(about["summary"]), DIM), (2, 0)
        if state == "blocked":
            note, detail, rank = "waiting", ("Has an open question.", YELLOW), (0, 0)
        elif about["question"]:
            note, detail = f"waiting {status.age(about['since'], now)}", (clean(about["question"]), YELLOW)
            rank = (1, about["since"].timestamp())
        items.append(
            {"key": key, "label": " · ".join(filter(None, (workspace, title))), "note": note, "detail": detail,
             "more": more(about), "rank": rank, "blocked": state == "blocked", "pane": pane, "about": about,
             "agent": agent}
        )  # fmt: skip
    return sorted(items, key=lambda item: item["rank"])


def own_lines(item):
    """The same about the agent in your own pane, to go above the list."""
    question = item["about"]["question"]
    asks = [(clean(question), YELLOW)] if question else []
    return [(f"This session · {item['label']} · {item['note']}", BOLD), *asks, *((line, "0") for line in item["more"])]


def context(about):
    """What to show above the answer: the recap, then the reply that is being answered."""
    reply = status.plain(about["reply"])
    parts = [part.strip() for part in re.split(r"\n\s*\n", reply) if part.strip()]
    if about["summary"] and about["summary"] not in reply:
        parts.append("↳ " + about["summary"])
    lines = [line for part in parts for line in (*part.split("\n"), "")]
    return ["".join(c for c in line if c.isprintable()) for line in lines[:-1]]


def list_agents():
    snapshot = get_snapshot()
    with ThreadPoolExecutor(8) as pool:
        details = list(pool.map(describe, snapshot["agents"]))
    return agent_items(snapshot, details, datetime.now(timezone.utc))


def say(terminal):
    agents, current = list_agents(), here()
    items = [item for item in agents if item["pane"] != current]
    above = [line for item in agents if item["pane"] == current for line in own_lines(item)]
    if not agents:
        return notify("No agents", "There is no agent in this Herdr session")
    waiting = sum(item["rank"][0] < 2 for item in items)
    heading, hint = f"Agents · {waiting or 'nobody'} waiting for you", "enter go there · tab answer from here · esc close"
    item = choose(terminal, heading, items, above, hint if items else "", tab=True)
    if item and (item["blocked"] or "tab" not in item):  # Herdr refuses to type into an open question
        request("agent.focus", target=item["pane"])
        return None
    text, problem = "", ""
    while item:
        text = edit(terminal, f"To [{item['key']}] {item['label']}", text, problem, context(item["about"]))
        if text is None:
            return None
        try:
            request("agent.prompt", target=item["pane"], text=text)
        except ReachError as error:  # keep what was typed
            problem = f"Not sent: {clean(str(error))}"
            continue
        return notify(f"Sent to {fit(item['label'], 40)}", fit(clean(text), 60))
    return None


# --- compact ---------------------------------------------------------------


def compact_item(item, screen, size, settings, current):
    """The same item for the list of sessions to compact, with the commands that one needs."""
    typed, percent = compact.look(screen)
    state, session = item["agent"]["agent_status"], (item["agent"].get("agent_session") or {}).get("value")
    locked = "open question" if item["blocked"] else "no input field" if typed is None else "unsent text" if typed else ""
    full = f"{percent}%" if percent is not None else f"{size // 1000}k tokens" if size else "?"
    where = "this session" if item["pane"] == current else ""
    saved = state != "working" and compact.is_saved(settings["saved"], session, item["about"]["replied"])
    return {
        **item, "note": " · ".join(filter(None, (where, locked or state, full))), "locked": bool(locked),
        "marked": not locked and percent is not None and percent >= settings["threshold"],
        "commands": [command for command in ("" if saved else settings["before"], settings["command"]) if command],
        "rank": (-1 if percent is None else percent, size or 0),
    }  # fmt: skip


def compact_sessions(terminal):
    settings, current = compact.read_settings(), here()
    items = [item for item in list_agents() if item["agent"].get("agent") == "claude"]
    if not items:
        return notify("Nothing to compact", "There is no Claude Code session in this Herdr session")

    def look(item):
        session = (item["agent"].get("agent_session") or {}).get("value")
        return compact_item(item, compact.read_screen(item["pane"]), status.context_size(session), settings, current)

    def tell(item):
        try:
            compact.send(item["pane"], item["commands"])
        except (ReachError, OSError) as error:
            return f"{fit(item['label'], 30)}: {clean(str(error))}"
        return None

    with ThreadPoolExecutor(8) as pool:
        items = sorted(pool.map(look, items), key=lambda item: item["rank"], reverse=True)
        marked = mark(terminal, "Compact", items, "enter compact the marked ones · space or key mark · esc cancel")
        if not marked:
            return None
        terminal.draw([("Sending…", BOLD)])
        failed = list(filter(None, pool.map(tell, marked)))
    if failed:
        return notify(f"{len(failed)} of {len(marked)} not compacted", " · ".join(failed))
    names = ", ".join(fit(item["label"], 30) for item in marked)
    return notify(f"Compacting {len(marked)} session{'s' * (len(marked) > 1)}", names)


# --- open ------------------------------------------------------------------


def read_rules():
    """The user's own commands: {"url": [...], "file": [...], ".md": [...]}"""
    rules = read_config().get("open", {})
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
    snapshot = get_snapshot()
    pane = next((pane for pane in snapshot["panes"] if pane["pane_id"] == here()), None)
    if not pane:
        raise ReachError("the pane is gone")
    rules = read_rules()
    folder = folder_of(pane)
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
    commands = {"say": say, "delegate": delegate, "compact": compact_sessions, "open": open_link}
    if len(arguments) == 2 and arguments[0] == "start":  # what delegate runs in the background
        start(json.loads(arguments[1]))
        return 0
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
