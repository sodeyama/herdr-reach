#!/bin/sh
# popup.sh say|delegate|compact|open: show that popup on top of the current pane.
exec "$HERDR_BIN_PATH" plugin pane open --plugin sodeyama.reach --entrypoint "$1"
