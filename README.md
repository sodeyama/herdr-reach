<div align="center">

**English** | [日本語](README.ja.md)

<img src="assets/logo.svg" alt="reach" width="338">

**Reply to another agent without leaving your [Herdr](https://herdr.dev) pane.**

![Herdr 0.9.5+](https://img.shields.io/badge/Herdr-0.9.5%2B-bb9af7)
![macOS and Linux](https://img.shields.io/badge/macOS%20%7C%20Linux-7aa2f7)
![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-9ece6a)
[![MIT](https://img.shields.io/badge/license-MIT-e0af68)](LICENSE)

<img src="assets/demo/demo.gif" alt="Open the agent list with Ctrl+B then comma, select with j and k, reply with Tab, then use Ctrl+B and period to pick a file or URL" width="860">

<sub>Recorded in Herdr with Reach, mock agents, sample conversations and a test file opener.</sub>

</div>

You're checking the test results in `storefront` when the agent in `orders` asks whether to add a timeout test. Press `Ctrl+B`, then `,`. Find the question with `j` and `k`, press `Tab` to write a reply and `Enter` to send it. Your test results stay on screen.

| Keys in the demo | Action |
|---|---|
| `Ctrl+B` then `,` | Find waiting agents. Press `Enter` to go there or `Tab` to reply. |
| `Ctrl+B` then `.` | Pick a visible URL or file and open it. |
| `Ctrl+B` then `0` | [Start a new agent](#new-agent), optionally in its own Git worktree. |
| `Ctrl+B` then `m` | [Select Claude Code sessions to compact together](#compact). |

The example below binds these four keys. If you changed your Herdr prefix, use it in place of `Ctrl+B`.

## Install

You need Herdr 0.9.5 or later and Python 3.9 or later, on macOS or Linux.

```sh
git clone https://github.com/sodeyama/herdr-reach
herdr plugin link herdr-reach
```

Add the following bindings to Herdr's `config.toml` and run `herdr server reload-config`. Press `Ctrl+B`, then `,` to check the agent list.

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

Move through lists with `j` and `k` or the arrow keys. The arrows also work with an input method active. Press `Esc` to close the popup.

In text fields, `ctrl+j` starts a new line, and pasted text never sends itself.

### Agents and replies

The top of the popup shows your current session's request and latest reply when available. Agents with an open dialog come first, followed by agents whose last reply ends in a question, longest wait first.

- Select with `j` or `k`. Press `Enter` or the key in brackets to focus that agent.
- Press `Tab` to read the last reply and write back. If the agent has an open approval or question dialog, `Tab` takes you there instead.

**Conversation logs**

Reach reads the tail of local Claude Code and Codex logs when Herdr provides a session ID. Building the list uses no external API or model. The popup can display parts of conversations during screen sharing. Requests without a question mark can be missed.

### Links and files

Press `Ctrl+B`, then `.` to list URLs and existing files from the bottom of the visible pane up. In the demo, `j` selects the URL, `k` returns to `report.md` and `Enter` passes it to the configured opener. Relative paths start in the pane's working directory. For a URL that might wrap, Reach also offers a combined version labeled `joined lines`.

Unless you configure an extension-specific command, Reach shows the location of extensionless executables and certain file types such as `.command` and `.app` in their folder.

### Pair with homerow

With [homerow](https://github.com/sodeyama/herdr-homerow), Reach reuses the sidebar keys except for `j` and `k`, which move the selection. If homerow uses `m`, choose a free key for Reach or remove `m` from the homerow `agents` setting and rerun setup.

For SSH connections, use the [multi-machine client and companion plugin](https://github.com/sodeyama/herdr-homerow/blob/main/client/README.md#リモートで使えるショートカット). With a remote pane selected, `Ctrl+B` followed by `.` opens URLs locally and previews files read-only on the remote machine. Press `Tab` in the URL list to see files.

### New agent

<img src="assets/demo/tasks.gif" alt="Choose Codex with Ctrl+B then 0 and review the proposed branch. Open Compact with Ctrl+B then m and change the selection with Space." width="860">

The demo stops at the proposed branch name and the compact selection. Both actions are canceled with `Esc`.

1. Press `Ctrl+B`, then `0` to choose an agent. Press `0` in the list to pick another repository open in Herdr.
2. Write the request and press `Enter`. Outside a Git repository, this starts work in that folder.
3. In a repository, review the proposed branch name and press `Enter` to start. Clear the name to work in the same checkout.

For a worktree, Reach attempts to fetch `origin`, then looks for its default branch, `origin/main` or `origin/master`, in that order. It falls back to the current commit if none is available.

Requests are stored as plain text under `requests` in the plugin state directory and passed as the last argument to the agent command. Keep secrets out of requests. Files older than seven days are removed the next time you launch a task.

### Compact

Press `Ctrl+B`, then `m` to see Claude Code sessions sorted by context usage. Eligible sessions at 60% or above are marked by default. Toggle marks with `Space` or the key in brackets. Press `Enter` to send `/compact` to the selected sessions. Reach skips open dialogs, unsent drafts and panes with no detectable input field.

Reach looks for a percentage after `ctx` or `context` in the status line, such as `ctx:84%`. When the percentage is missing, Reach shows the token count if available and leaves the session unmarked.

## Configure

Create `config.toml` in the folder printed by `herdr plugin config-dir sodeyama.reach`. This needs Python 3.11 or later. Changes apply the next time you open a popup.

### Your agents

Without settings, reach offers those of `claude`, `codex`, `gemini` and `opencode` that are installed. List your own to choose between accounts, models or options:

```toml
[delegate]
# Where worktrees go. Without this, Herdr decides.
path = "~/src/{repo}-{branch}"

[[delegate.agents]]
name = "Claude Code"
command = "claude"

[[delegate.agents]]
name = "Codex"
command = "codex"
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

`before` is for a command of your own that writes down where the work stands, so that it survives compacting. Reach waits one second and checks that the input field is empty before sending the compact command. It does not verify completion of the first command. With `saved`, reach skips it when the session wrote that file at the end of its work. `{session}` stands for the session id:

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

See [Recording the demos](assets/demo/README.md) to reproduce both GIFs.

## License

[MIT](LICENSE). reach is a community plugin and is not affiliated with Herdr.
