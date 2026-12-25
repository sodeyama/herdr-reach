"""Compact several Claude Code sessions at once.

Claude Code queues what it is sent while it works, and runs it when the turn ends. So each session
gets all its commands at once, and nothing has to stay behind and wait for it.
"""

from pathlib import Path
import re
import time

from host import ReachError, read_config, request, wait_for

DEFAULTS = {"threshold": 60, "command": "/compact", "before": "", "saved": ""}
RECENT = 300  # seconds
PROMPT = "❯"
ESCAPE = re.compile(r"\x1b\[([0-9;:]*)m|\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")
USAGE = re.compile(r"\b(?:ctx|context)\b[^\d%\n]{0,12}(\d{1,3})(?:\.\d+)?\s?%", re.I)


def read_settings():
    settings = {**DEFAULTS, **read_config().get("compact", {})}
    for name, default in DEFAULTS.items():
        if type(settings[name]) is not type(default):
            kind = "a whole number" if isinstance(default, int) else "text"
            raise ReachError(f"config.toml: {name} in [compact] must be {kind}")
    if not settings["command"]:
        raise ReachError("config.toml: command in [compact] is empty")
    return settings


def read_screen(pane):
    return request("pane.read", pane_id=pane, source="visible", format="ansi")["read"]["text"]


def split(row):
    """The row as (character, style) pairs, where the style is "", "dim" or "cursor"."""
    dim = cursor = False
    position, pairs = 0, []
    for match in [*ESCAPE.finditer(row), None]:
        style = "cursor" if cursor else "dim" if dim else ""
        pairs += [(character, style) for character in row[position : match.start() if match else None]]
        if not match:
            return pairs
        position = match.end()
        if match[1] is None:
            continue
        codes = iter(match[1].split(";"))
        for code in codes:
            if code in ("38", "48", "58"):  # a color: its numbers are no styles
                for _ in range(1 if next(codes, "") == "5" else 3):
                    next(codes, None)
            elif code in ("", "0"):
                dim = cursor = False
            elif code in ("2", "22"):
                dim = code == "2"
            elif code in ("7", "27"):
                cursor = code == "7"


def look(screen):
    """What is typed in the input field, and how full the context is in percent.

    The first is None when no input field is on screen, the second when the status line below it
    doesn't say. Text that Claude Code only suggests is dim, except for the letter under the cursor.
    """
    rows = [split(row) for row in screen.split("\n")]
    last = next((n for n in range(len(rows) - 1, -1, -1) if any(c == PROMPT for c, _ in rows[n])), None)
    if last is None:
        return None, None
    after = rows[last][next(n for n, (c, _) in enumerate(rows[last]) if c == PROMPT) + 1 :]
    after = [(c, style) for c, style in after if not c.isspace()]
    if any(style == "dim" for _, style in after):
        after = [(c, style) for c, style in after if style != "cursor"]
    typed = "".join(c for c, style in after if style != "dim")
    found = USAGE.findall("\n".join("".join(c for c, _ in row) for row in rows[last + 1 :]))
    return typed, int(found[-1]) if found else None


def is_saved(pattern, session, replied):
    """Whether the session wrote its notes at the end of its work, so that it needn't again."""
    if not (pattern and session and replied):
        return False
    try:
        written = Path(pattern.replace("{session}", session)).expanduser().stat().st_mtime
    except OSError:
        return False
    return replied.timestamp() - written < RECENT


def send(pane, commands):
    for index, command in enumerate(commands):
        if index:
            time.sleep(1)  # or Claude Code may take both for one text
        if not wait_for(lambda: look(read_screen(pane))[0] == "", 5):
            raise ReachError("something is typed there")
        request("agent.prompt", target=pane, text=command)
