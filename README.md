# reach

**English** | [日本語](README.ja.md)

Reach everything else in [Herdr](https://herdr.dev) from the pane you are in.

- **See what every agent is doing.** Yours on top, then those with a question for you. Go there, or answer from where you are.
- **Hand a request to a new agent.** Pick which one, type the request. It starts in a Git worktree of its own.
- **Compact the sessions that are nearly full.** All at once, instead of typing `/compact` in each.
- **Open a link or file that is on screen.** Every one gets a key. No mouse.

It pairs well with [homerow](https://github.com/sodeyama/herdr-homerow): when homerow is installed, reach shows the same key for each agent. Only `j` and `k` differ, because they move the selection.

## Install

You need Herdr 0.9.5 or later and Python 3.9 or later, on macOS or Linux.

```sh
git clone https://github.com/sodeyama/herdr-reach
herdr plugin link herdr-reach
```

Then choose four keys in Herdr's `config.toml` and run `herdr server reload-config`:

```toml
[[keys.command]]
key = "prefix+,"
type = "plugin_action"
command = "sodeyama.reach.say"
description = "what every session is doing"

[[keys.command]]
key = "prefix+0"
type = "plugin_action"
command = "sodeyama.reach.delegate"
description = "hand a request to a new agent"

[[keys.command]]
key = "prefix+m"
type = "plugin_action"
command = "sodeyama.reach.compact"
description = "compact the full sessions"

[[keys.command]]
key = "prefix+."
type = "plugin_action"
command = "sodeyama.reach.open"
description = "open a link or file"
```

## Use

In every list, press the key in brackets, or move with `j` and `k` or the arrows and press Enter. The arrows also work while an input method for Japanese, Chinese or Korean is on. Esc closes the popup.

In text fields, `ctrl+j` starts a new line, and pasted text never sends itself.

### Agents

```text
This session · shop · Speed up the search · working
Asked:  The search takes three seconds. Find out why.
Latest: The index is missing. Measuring how much it helps.
─────────────────────────────────────────────────────────────────────────────
Agents · 1 waiting for you
enter go there · tab answer from here · esc close
 [4] api · Rotate the signing keys                                 waiting 2d
     Shall I merge #48 now, or wait for the release?
 [1] web · Fix the login page                                         working
     Two of the five tests still fail. Looking at the redirect.
 [2] docs                                                                idle
     Rewriting the install guide. The next step is the Linux part.
```

On top is the session you are in: what you asked last, its recap and where it stands.

Herdr shows an agent as `idle` whether it is finished or asked you something at the end of its turn. reach tells the two apart and puts the questions on top, the longest wait first.

Below the list you see the same about the selected agent. Pick an agent to go there. To answer without leaving your pane, select it and press Tab: you see the end of its last reply and write back.

An agent in an approval or question dialog is marked too. Herdr doesn't type into those, so Tab takes you there as well.

**Where this comes from.** reach reads the end of the conversation logs that Claude Code and Codex keep on your machine. It sends nothing anywhere and asks no model. The recap is the one Claude Code writes itself. A question is a sentence with a question mark in the last paragraph, so a request without one is not noticed. Other agents are listed without a summary.

### New agent

1. Pick the agent. `0` switches to another repository that is open in Herdr.
2. Type the request.
3. Check the name of the branch and press Enter. Clear the name to work in the folder itself, without a worktree.

The worktree starts from the newest commit of the default branch on `origin`. You stay where you are, and a notification tells you when the agent is at work, or when it asks something first, such as whether to trust the folder. If anything goes wrong, the notification says where your request is saved. Requests are kept for a week.

### Compact

```text
Compact · 2 marked
enter compact the marked ones · space or key mark · esc cancel
 [4] ✓ api · Rotate the signing keys                              idle · 91%
     Shall I merge #48 now, or wait for the release?
 [1] ✓ web · Fix the login page                                working · 74%
     Two of the five tests still fail. Looking at the redirect.
 [2]   docs                                                unsent text · 66%
     Rewriting the install guide. The next step is the Linux part.
```

Your Claude Code sessions, the fullest on top. Those at 60% or more are marked. Change the marks if you like and press Enter: each marked session gets `/compact`, and you stay where you are. One that is working finishes its turn first.

reach leaves a session alone when you have typed something there without sending it, or when it is in an approval or question dialog.

The percentage comes from your [status line](https://code.claude.com/docs/en/statusline), if it shows one after `ctx` or `context`, like `ctx:84%`. Without it you see the number of tokens instead, and nothing is marked at first.

### Links and files

The list covers what the pane shows right now, starting from the bottom. Files are offered only when they exist. Relative paths start at the pane's current folder. A link that seems to continue on the next line is offered twice: whole, marked `joined lines`, and as it stands on its line.

Files that would run when opened, such as programs and `.command` or `.app` files, are shown in their folder instead.

## Configure

Create `config.toml` in the folder printed by `herdr plugin config-dir sodeyama.reach`. This needs Python 3.11 or later. Changes apply the next time you open a popup.

### Your agents

Without settings, reach offers those of `claude`, `codex`, `gemini` and `opencode` that are installed. List your own to choose between accounts, models or options:

```toml
[delegate]
# Where worktrees go. Without this, Herdr decides.
path = "~/src/{repo}-{branch}"

[[delegate.agents]]
name = "claude (work)"
command = "CLAUDE_CONFIG_DIR=~/.claude-work claude"

[[delegate.agents]]
name = "codex (fast)"
command = "codex --model gpt-6.2-sol"
```

They get the keys `1`, `2`, `3` and so on, in this order. The command is typed into a new shell with the request as its last argument, so your aliases and shell functions work too.

### Compacting

These are the defaults:

```toml
[compact]
threshold = 60        # mark sessions from this percentage on
command = "/compact"  # add what the summary should focus on, if you like
before = ""           # a command to send first
saved = ""            # the file that command writes
```

`before` is for a command of your own that writes down where the work stands, so that it survives compacting. Claude Code runs it to the end before it compacts. With `saved`, reach skips it when the session wrote that file at the end of its work. `{session}` stands for the session id:

```toml
[compact]
before = "/handoff"
saved = "~/.claude/handoff/{session}.md"
```

### Opening links and files

By default everything opens with `open` on macOS and `xdg-open` on Linux.

```toml
[open]
url = ["open", "-a", "Firefox"]
file = ["code"]
".md" = ["open", "-a", "Marked 2"]
```

The link or path is added as the last argument. A rule for an ending wins over `file`.

## Development

```sh
tests/run.sh   # unit tests, then a real Herdr in a throwaway sandbox
```

The tests never touch your Herdr config, sessions or conversation logs. Set `HERDR_BIN` to test against another Herdr binary.

## License

[MIT](LICENSE). reach is a community plugin and is not affiliated with Herdr.
