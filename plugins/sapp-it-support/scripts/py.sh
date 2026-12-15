#!/bin/sh
# Runs hook.py of this folder with the first Python 3.9+ that really runs: python3, python, then `py -3` (the Windows launcher).
# A candidate that only prints a message (the Microsoft Store stub) fails the probe and is skipped. hook.py's block code 3 becomes
# 2, which blocks; no Python, a crash or any other exit lets the call through (exit 0).
dir=$(dirname "$0")
input=$(cat)
for py in python3 python "py -3"; do
  # $py is unquoted on purpose: "py -3" is a program and its argument
  if $py -I -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' </dev/null >/dev/null 2>&1; then
    printf '%s' "$input" | $py -I -B "$dir/hook.py"
    [ $? -eq 3 ] && exit 2  # hook.py's block; Python's own exit 2 (cannot open the script) must not block
    exit 0
  fi
done
exit 0
