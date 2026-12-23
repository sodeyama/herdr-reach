# reach

Do things elsewhere in [Herdr](https://herdr.dev) without leaving your pane.

- **Message another agent.** Pick it by key, type, press Enter. You stay where you are.
- **Open a link or file that is on screen.** Every one gets a key. No mouse.

It pairs well with [homerow](https://github.com/sodeyama/herdr-homerow): when homerow is installed, reach shows the same key for each agent. Only `j` and `k` differ, because they move the selection.

## Install

You need Herdr 0.9.5 or later and Python 3.9 or later, on macOS or Linux.

```sh
git clone https://github.com/sodeyama/herdr-reach
herdr plugin link herdr-reach
```

Then choose two keys in Herdr's `config.toml` and run `herdr server reload-config`:

```toml
[[keys.command]]
key = "prefix+,"
type = "plugin_action"
command = "sodeyama.reach.say"
description = "message an agent"

[[keys.command]]
key = "prefix+."
type = "plugin_action"
command = "sodeyama.reach.open"
description = "open a link or file"
```

## Use

In both lists, press the key in brackets, or move with `j` and `k` or the arrows and press Enter. The arrows also work while an input method for Japanese, Chinese or Korean is on. Esc closes the popup.

**Messages.** `alt+enter` starts a new line, and pasted text never sends itself. The agent you wrote to last is selected first. An agent with an open question can't be picked, because Herdr doesn't type into questions. If Herdr refuses a message, your text stays in the field.

**Links and files.** The list covers what the pane shows right now, starting from the bottom. Files are offered only when they exist. Relative paths start at the pane's current folder. A link that seems to continue on the next line is offered twice: whole, marked `joined lines`, and as it stands on its line.

Files that would run when opened, such as programs and `.command` or `.app` files, are shown in their folder instead.

## Configure

By default everything opens with `open` on macOS and `xdg-open` on Linux. To change that, create `config.toml` in the folder printed by `herdr plugin config-dir sodeyama.reach`. This needs Python 3.11 or later.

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

The tests never touch your Herdr config or sessions. Set `HERDR_BIN` to test against another Herdr binary.

## License

[MIT](LICENSE). reach is a community plugin and is not affiliated with Herdr.
