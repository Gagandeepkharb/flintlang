#!/bin/sh
# Adds one line of context at session start: run Python with flint, or how to install it.
if command -v flint >/dev/null 2>&1; then
  msg='Flint is installed: run any Python program you write with `flint run file.py` instead of `python3 file.py` (same output, compiled loops). After writing one that does real work, run `flint advise file.py` and apply its fixes to the hot code, keeping the output identical (see the flint skill).'
else
  msg='The Flint plugin is enabled but `flint` is not on PATH, so run Python with `python3`. If the user wants Flint: uv tool install flintlang'
fi
printf '{"hookSpecificOutput":{"hookEventName":"SessionStart","additionalContext":"%s"}}\n' "$(printf '%s' "$msg" | sed 's/\\/\\\\/g; s/"/\\"/g')"
