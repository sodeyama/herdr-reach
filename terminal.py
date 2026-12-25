"""The little terminal UI that both popups share: a list to pick from and a text field."""

import codecs
import os
import re
import select
import shutil
import signal
import sys
import termios
import tty
import unicodedata

PASTE_START, PASTE_END = "\x1b[200~", "\x1b[201~"
KEY = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|O.|\r|\n)|[\s\S]")
UNFINISHED = re.compile(r"\x1b(?:\[[0-?]*[ -/]*|O)?")
NAMES = {
    "\r": "enter", "\x1b": "cancel", "\x03": "cancel", "\n": "newline", "\x1b\r": "newline", "\x1b\n": "newline",
    "\x7f": "backspace", "\x08": "backspace", "\x1b[3~": "delete", "\x04": "delete",
    "\x1b[A": "up", "\x1bOA": "up", "\x10": "up", "\x1b[B": "down", "\x1bOB": "down", "\x0e": "down",
    "\x1b[C": "right", "\x1bOC": "right", "\x06": "right", "\x1b[D": "left", "\x1bOD": "left", "\x02": "left",
    "\x1b[H": "home", "\x1bOH": "home", "\x01": "home", "\x1b[F": "end", "\x1bOF": "end", "\x05": "end",
    "\x15": "clear", "\x17": "word", "\t": "tab",
}  # fmt: skip
MOVES = {"j": "down", "k": "up"}  # in lists, so no item can have these keys
BOLD, DIM, REVERSE, RED, YELLOW = "1", "2", "7", "31", "33"


def cells(character):
    if unicodedata.combining(character):
        return 0
    return 2 if unicodedata.east_asian_width(character) in "WF" else 1


def width(text):
    return sum(map(cells, text))


def clean(text):
    """One printable line: titles and screen contents must not be able to drive the terminal."""
    return "".join(character for character in " ".join(text.split()) if character.isprintable())


def take(text, room):
    """As much of the beginning as fits."""
    used = 0
    for index, character in enumerate(text):
        used += cells(character)
        if used > room:
            return text[:index]
    return text


def fit(text, room, middle=False):
    if width(text) <= room:
        return text
    if room < 1:
        return ""
    tail = take(text[::-1], (room - 1) // 2)[::-1] if middle else ""
    return take(text, room - 1 - width(tail)) + "…" + tail


def wrap(text, cursor, room):
    """Rows of text, and the row and column where the cursor belongs."""
    rows, used, position = [""], 0, (0, 0)
    for index, character in enumerate(text + "\0"):
        size = 0 if character == "\n" else cells(character)
        if used + size > room:
            rows.append("")
            used = 0
        if index == cursor:
            position = (len(rows) - 1, used)
        if character == "\n":
            rows.append("")
            used = 0
        elif character != "\0":
            rows[-1] += " " if character == "\t" else character
            used += size
    return rows, position


class Terminal:
    def __enter__(self):
        self.saved = termios.tcgetattr(0)
        self.decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self.buffer = ""
        self.resized, wake = os.pipe()  # becomes readable when the popup changes size
        os.set_blocking(wake, False)
        signal.set_wakeup_fd(wake)
        signal.signal(signal.SIGWINCH, lambda *_: None)
        tty.setraw(0)
        self.write("\x1b[?2004h")
        return self

    def __exit__(self, *_):
        self.write("\x1b[?2004l")
        termios.tcsetattr(0, termios.TCSADRAIN, self.saved)

    def write(self, text):
        sys.stdout.write(text)
        sys.stdout.flush()

    def draw(self, lines, cursor=None):
        """Lines are (text, style) pairs. Without a cursor position the cursor is hidden."""
        # Erase before writing: after a full row, erasing would take its last character.
        body = "\r\n".join(f"\x1b[K\x1b[{style}m{text}\x1b[0m" for text, style in lines)
        where = f"\x1b[{cursor[0] + 1};{cursor[1] + 1}H\x1b[?25h" if cursor else ""
        self.write(f"\x1b[?25l\x1b[H{body}\x1b[J{where}")

    def fill(self):
        data = os.read(0, 4096)
        if not data:
            raise EOFError
        self.buffer += self.decoder.decode(data)

    def key(self):
        """The next key as (name, text). Typed and pasted characters are both called "text".

        Both are empty for keys without a meaning and after a resize: time to draw again.
        """
        while not self.buffer:
            if self.resized in select.select([0, self.resized], [], [])[0]:
                os.read(self.resized, 64)
                return "", ""
            self.fill()
        while UNFINISHED.fullmatch(self.buffer) and select.select([0], [], [], 0.05)[0]:
            self.fill()
        if self.buffer.startswith(PASTE_START):
            while PASTE_END not in self.buffer:
                self.fill()
            pasted, self.buffer = self.buffer[len(PASTE_START) :].split(PASTE_END, 1)
            pasted = pasted.replace("\r\n", "\n").replace("\r", "\n")
            return "text", "".join(c for c in pasted if c.isprintable() or c in "\n\t")
        match = KEY.match(self.buffer)
        self.buffer = self.buffer[match.end() :]
        name = NAMES.get(match.group())
        if name:
            return name, ""
        return ("text", match.group()) if match.group().isprintable() else ("", "")


def draw_list(terminal, heading, items, selected, above=(), hint=""):
    """A heading, a hint and as many of the items around the selected one as fit."""
    size = 2 if any("detail" in item for item in items) else 1
    columns, lines = shutil.get_terminal_size()
    top = [(row, style) for text, style in above for row in wrap(text, 0, columns)[0]][: max(0, min(lines // 3, lines - 5))]
    top += [("─" * columns, DIM)] * bool(top)
    room = max(1, (lines - 2 - len(top)) // size)
    first = max(0, min(selected - room // 2, len(items) - room))
    shown = [*top, (fit(heading, columns), BOLD), (fit(hint, columns), DIM)]
    for index, item in enumerate(items[first : first + room], first):
        key = f" [{item['key']}] " if item["key"] else "     "
        note = f"  {item['note']} " if item["note"] else ""
        label = fit(item["label"], columns - width(key + note), middle=True)
        gap = " " * (columns - width(key + label + note))
        style = REVERSE if index == selected else item.get("style", "0")
        shown.append((fit(key + label + gap + note, columns), style))
        if size == 2:
            detail, style = item.get("detail", ("", DIM))
            shown.append((fit("     " + detail, columns), style))
    more = items[selected].get("more", ()) if items else ()
    below = [row for line in more for row in wrap(line, 0, columns)[0]]
    spare = lines - len(shown) - 1
    if below and spare > 1:
        shown += [("─" * columns, DIM), *((row, "0") for row in below[:spare])]
    terminal.draw(shown)


def list_key(terminal, items, selected):
    """The next key in a list: its name, the item it belongs to if any, and what is selected now."""
    name, text = terminal.key()
    # Full-width letters come from input methods that are still switched on.
    key = unicodedata.normalize("NFKC", text)
    name = MOVES.get(key, "space" if key == " " else name)
    if items and name in ("up", "down"):
        selected = (selected + (1 if name == "down" else -1)) % len(items)
    return name, next((item for item in items if key and key == item["key"]), None), selected


def choose(terminal, heading, items, above=(), hint="", tab=False):
    """Pick one of the items with its key, or with j, k, the arrows and Enter. None when cancelled.

    An item is a dict with key, label and note. With a detail, a (text, style) pair, every item
    takes a second line. If there is room below the list, it shows the lines the selected item has
    under "more". The (text, style) pairs in above go on top, in a third of the screen at most.
    With tab, that key picks the selected item too, and the result has "tab" set.
    """
    selected = 0
    while True:
        draw_list(terminal, heading, items, selected, above, hint)
        name, item, selected = list_key(terminal, items, selected)
        if name == "cancel":
            return None
        if tab and items and name == "tab":
            return {**items[selected], "tab": True}
        if item or (items and name == "enter"):
            return item or items[selected]


def mark(terminal, heading, items, hint=""):
    """Tick off items with their key or with Space. Enter returns those that are ticked, Esc None.

    The items are like those of choose. "marked" says which are ticked at first, and those that
    are "locked" can't be.
    """
    marked, selected = [bool(item.get("marked")) for item in items], 0
    while True:
        shown = [
            {**item, "label": ("✓ " if ticked else "  ") + item["label"], "style": "0" if ticked else DIM}
            for item, ticked in zip(items, marked)
        ]
        draw_list(terminal, f"{heading} · {sum(marked) or 'none'} marked", shown, selected, hint=hint)
        name, item, selected = list_key(terminal, items, selected)
        if name == "cancel":
            return None
        if item:
            selected = items.index(item)
        if (item or name == "space") and items and not items[selected].get("locked"):
            marked[selected] = not marked[selected]
        if name == "enter" and any(marked):
            return [item for item, ticked in zip(items, marked) if ticked]


def edit(terminal, heading, text="", problem="", above=(), action="send", hint="", optional=False):
    """A text field below some lines to refer to. Enter returns the text, Esc returns None."""
    cursor = len(text)
    hint = hint or f"enter {action} · ctrl+j new line · esc cancel"
    while True:
        columns, lines = shutil.get_terminal_size()
        rows, (row, column) = wrap(text, cursor, columns)
        # Of the lines above, the end matters most: that is where a question stands.
        context = [line for part in above for line in wrap(part, 0, columns)[0]][-max(0, lines - 9) :]
        top = [(line, DIM) for line in context] + [("─" * columns, DIM)] * bool(context)
        room = max(1, lines - 4 - len(top))
        first = max(0, row - room + 1)
        footer = (problem, RED) if problem else (hint, DIM)
        body = [(line, "0") for line in rows[first : first + room]]
        shown = [(fit(heading, columns), BOLD), ("", "0"), *top, *body, ("", "0"), (fit(footer[0], columns), footer[1])]
        terminal.draw(shown, (row - first + 2 + len(top), column))
        name, typed = terminal.key()
        problem = ""
        if name == "newline":
            typed = "\n"
        if name == "cancel":
            return None
        if name == "enter" and (optional or text.strip()):
            return text
        if typed:
            text = text[:cursor] + typed + text[cursor:]
            cursor += len(typed)
        elif name == "backspace" and cursor:
            text = text[: cursor - 1] + text[cursor:]
            cursor -= 1
        elif name == "delete":
            text = text[:cursor] + text[cursor + 1 :]
        elif name == "word":
            kept = re.sub(r"\S*\s*$", "", text[:cursor])
            text, cursor = kept + text[cursor:], len(kept)
        elif name == "clear":
            text, cursor = text[cursor:], 0
        elif name in ("left", "right"):
            cursor = max(0, min(len(text), cursor + (1 if name == "right" else -1)))
        elif name == "home":
            cursor = text.rfind("\n", 0, cursor) + 1
        elif name == "end":
            cursor = (text + "\n").index("\n", cursor)
