"""Find the links and files that a screen full of text mentions."""

import os
from pathlib import Path
import re

from terminal import width

URL = re.compile(r"https?://[!#-&(-;=?-_a-~]+")  # ASCII without quotes, <, > and `
WORD = re.compile(r"[^\s\"'`<>|「」『』【】、。]+")
PAIRS = {")": "(", "]": "[", "}": "{"}
EDGE = 6  # programs keep a margin of a few cells when they wrap long lines themselves


def trim(url):
    """Drop punctuation that belongs to the sentence around the link."""
    while url:
        last = url[-1]
        if last in ".,;:!?*" or (last in PAIRS and url.count(last) > url.count(PAIRS[last])):
            url = url[:-1]
        else:
            break
    return url


def spellings(word):
    """What a word on screen may mean as a path: `Read(a.py)`, `a.py:12:`, `b/a.py`, `a.pyを`."""
    ascii_only = re.match(r"[!-~]*", word).group()
    for part in (word, ascii_only, *re.split(r"[()\[\]{}=,]", word)):
        bare = part.strip("()[]{}:,;!?*")
        for path in (part, bare, bare.rstrip("."), re.sub(r"(:\d+)+\D*$", "", part)):
            yield path
            if path[:2] in ("a/", "b/"):  # git diff
                yield path[2:]


def existing_file(word, folder):
    if "/" not in word and "." not in word:
        return None  # plain words are never meant as files, even when a folder has that name
    for path in spellings(word):
        if not re.search(r"\w", path) or ("/" not in path and "." not in path):
            continue
        try:
            full = Path(folder, os.path.expanduser(path))
            if full.exists():
                return os.path.normpath(full)
        except (OSError, ValueError, RuntimeError):  # too long, not a path at all
            continue
    return None


def continued(lines, index, end, pattern, columns):
    """The rest of a match that was cut off at the right edge and goes on in the next lines."""
    rest = []
    while index + 1 < len(lines):
        line = lines[index].rstrip()
        if end != len(line) or width(line) < columns - EDGE:
            break
        index += 1
        start = len(lines[index]) - len(lines[index].lstrip())
        match = pattern.match(lines[index], start)
        if not match:
            break
        rest.append(match.group())
        end = match.end()
    return rest


def find(text, folder, columns):
    """Targets as (kind, target, joined), the ones closest to the bottom of the screen first.

    `joined` marks links put together from several lines.
    """
    lines = text.split("\n")
    found = {}
    tail = re.compile(URL.pattern.replace("https?://", ""))
    for index in range(len(lines) - 1, -1, -1):
        line = lines[index]
        for match in URL.finditer(line):
            rest = continued(lines, index, match.end(), tail, columns)
            if rest:  # or the link just happened to end at the edge, so offer both
                found.setdefault(("url", trim(match.group() + "".join(rest))), True)
            found.setdefault(("url", trim(match.group())), False)
        for match in WORD.finditer(URL.sub(lambda url: " " * len(url.group()), line)):
            rest = continued(lines, index, match.end(), WORD, columns)
            words = ["".join((match.group(), *rest[:count])) for count in range(len(rest), -1, -1)]
            path = next(filter(None, (existing_file(word, folder) for word in words)), None)
            if path:
                found.setdefault(("file", path), False)
    return [(kind, target, joined) for (kind, target), joined in found.items()]
