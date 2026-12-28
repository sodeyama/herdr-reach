# Recording the Reach demos

Run these commands from this directory with Python 3.11+, Herdr 0.9.5, VHS, ttyd, Chrome or Chromium, FFmpeg and MonaspiceNe Nerd Font Mono. Set `HERDR_BIN` to an absolute path to choose a different Herdr binary.

```sh
python3 record.py
vhs demo.tape
vhs tasks.tape
```

The [test sandbox](../../tests/sandbox.py) creates a temporary home and session for each recording. The real Reach popups read synthetic logs and receive key presses. The first demo checks that the mock agent received the reply, the configured test opener received the file path, and focus stayed in the original pane. The second cancels both actions before launching an agent or sending a command.

Inspect the captions and popup contents before publishing. The intermediate JSON files can contain terminal control sequences and machine metadata. Keep them out of Git.
