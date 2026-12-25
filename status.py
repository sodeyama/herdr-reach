"""What an agent is doing and what it asked, read from the end of its own conversation log.

Claude Code and Codex keep these logs on this machine. Nothing is sent anywhere, and no model is
asked: Claude Code writes a recap of its own, and a question is a sentence with a question mark.
"""

from datetime import datetime
import json
import os
from pathlib import Path
import re

TAIL = 1_500_000  # bytes; logs grow to hundreds of megabytes and only the end matters
LOGS = {
    "claude": ".claude*/projects/*/{}.jsonl",
    "codex": ".codex*/sessions/*/*/*/rollout-*-{}.jsonl",
}
CODE = re.compile(r"```.*?(?:```|\Z)", re.S)
LINK = re.compile(r"\[([^\]\n]*)\]\([^)\s]*\)")
MARKUP = re.compile(r"\*\*|__|`|^\s*(?:#+|>|[-*•])\s+", re.M)
SENTENCE = re.compile(r"(?<=[。！？!?])|(?<=\.)\s+|\n")
CLOSING = "」』）)】]\"'”’*_ "


def find_log(agent, session):
    pattern = LOGS.get(agent)
    if not pattern or not re.fullmatch(r"[A-Za-z0-9-]+", session or ""):
        return None
    patterns = [pattern.format(session)]
    if agent == "codex":  # its ids begin with the time, which names the folder: much faster to look there
        try:
            started = datetime.fromtimestamp(int(session.replace("-", "")[:12], 16) / 1000)
            patterns.insert(0, patterns[0].replace("*/*/*", started.strftime("%Y/%m/%d")))
        except (ValueError, OverflowError, OSError):
            pass
    for pattern in patterns:
        found = {path.resolve() for path in Path.home().glob(pattern) if path.is_file()}
        if found:
            return max(found, key=lambda path: path.stat().st_mtime)
    return None


def last_lines(path):
    """The end of the log, newest line first."""
    with open(path, "rb") as stream:
        size = stream.seek(0, os.SEEK_END)
        stream.seek(max(0, size - TAIL))
        lines = stream.read().decode("utf-8", "replace").split("\n")
    return reversed(lines if size <= TAIL else lines[1:])  # the first one may be cut


def text_of(content, kind="text"):
    if isinstance(content, str):
        return content.strip()
    parts = [part.get("text", "") for part in content or [] if isinstance(part, dict) and part.get("type") == kind]
    return "\n\n".join(filter(None, parts)).strip()


def read_claude(entry):
    """(what it is, its text): a reply, a request of the user, or a recap."""
    if entry.get("isSidechain") or entry.get("isMeta"):
        return None, ""
    if entry.get("type") == "system" and entry.get("subtype") == "away_summary":
        return "recap", entry.get("content", "").split(" (turn off recaps")[0]
    content = (entry.get("message") or {}).get("content")
    if entry.get("type") == "assistant":
        return "reply", text_of(content)
    if entry.get("type") == "user":
        text = text_of(content)
        return "request", "" if text.startswith(("<", "[Request interrupted")) else text
    return None, ""


def read_codex(entry):
    message = entry.get("payload") or {}
    if entry.get("type") != "response_item" or message.get("type") != "message":
        return None, ""
    if message.get("role") == "assistant":
        return "reply", text_of(message.get("content"), "output_text")
    if message.get("role") == "user":
        text = text_of(message.get("content"), "input_text")
        return "request", "" if text.startswith(("<", "# AGENTS.md")) else text
    return None, ""


READERS = {"claude": read_claude, "codex": read_codex}


def read_log(agent, session):
    """The newest reply, request and recap as {kind: (time, text)}."""
    path, newest = find_log(agent, session), {}
    for line in last_lines(path) if path else ():
        try:
            entry = json.loads(line)
            kind, text = READERS[agent](entry)
            if kind and text and kind not in newest:
                newest[kind] = (datetime.fromisoformat(entry["timestamp"].replace("Z", "+00:00")), text)
        except (ValueError, KeyError, TypeError, AttributeError):  # cut off, or a format we don't know
            continue
        if len(newest) == 3:
            break
    return newest


def context_size(session):
    """The tokens a Claude Code session holds, or None when it can't tell, as right after compacting."""
    path = find_log("claude", session)
    for line in last_lines(path) if path else ():
        try:
            entry = json.loads(line)
            if entry.get("subtype") == "compact_boundary":
                return None
            usage = (entry.get("message") or {}).get("usage") if not entry.get("isSidechain") else None
            size = sum(usage.get(f"{kind}input_tokens") or 0 for kind in ("", "cache_creation_", "cache_read_")) if usage else 0
        except (ValueError, TypeError, AttributeError):
            continue
        if size:
            return size
    return None


def plain(text):
    return MARKUP.sub("", LINK.sub(r"\1", CODE.sub("", text))).strip()


def question_in(text):
    """The question a reply ends with. Only its last paragraph counts: earlier ones are rhetorical."""
    paragraphs = [part for part in re.split(r"\n\s*\n", plain(text)) if part.strip()]
    if not paragraphs:
        return ""
    last = re.sub(r"https?://\S+", "", paragraphs[-1])
    questions = [part.strip() for part in SENTENCE.split(last) if part and part.rstrip(CLOSING).endswith(("?", "？"))]
    return questions[-1] if questions else ""


def describe(newest, working=False):
    """{question, since, summary, reply, replied, recap, request}; since is when a question began to wait."""
    never = (None, "")
    (replied, reply), (asked, request), (recapped, recap) = (newest.get(k, never) for k in ("reply", "request", "recap"))
    answered = bool(asked and replied and asked > replied)
    question = "" if working or answered else question_in(reply)
    if recap and not working and not (asked and asked > recapped):
        summary = recap
    else:  # while it works, its latest remark says more than an old recap
        summary = next((line.strip() for line in plain(reply).split("\n") if line.strip()), "") or recap
    since = replied if question else None
    return {
        "question": question, "since": since, "summary": summary, "reply": reply, "replied": replied,
        "recap": recap, "request": request,
    }  # fmt: skip


def age(since, now):
    """How long ago, in one unit: 5m, 3h, 2d."""
    minutes = max(0, int((now - since).total_seconds() // 60))
    if minutes < 60:
        return f"{minutes}m"
    return f"{minutes // 60}h" if minutes < 48 * 60 else f"{minutes // 1440}d"
