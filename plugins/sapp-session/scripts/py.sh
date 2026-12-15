#!/bin/sh
# Runs session.py <mode> with the first Python 3.9+ that really runs: python3, python, then `py -3` (the Windows launcher). A
# candidate that only prints a message (the Microsoft Store stub) fails the probe and is skipped. Fails silent: no Python, a crash
# or any exit code becomes exit 0 with nothing on stderr, so the session never shows a hook error.
dir=$(dirname "$0")
mode=$1
input=$(cat)
key=
if [ "$mode" = send ]; then
  # runs on every prompt: start no Python unless the session has a custom title (the endpoint is checked below)
  case "$input" in *'"session_title"'*) ;; *) exit 0 ;; esac
  key=reason
elif [ "$mode" = context ]; then
  # runs on every Stop: the organisation turned the context record off, nothing to do
  case "$CLAUDE_PLUGIN_OPTION_CONTEXT_METRICS" in [Ff][Aa][Ll][Ss][Ee]|0|[Nn][Oo]|[Oo][Ff][Ff]) exit 0 ;; esac
  key=context_reason
fi
if [ -n "$key" ] && [ -z "$CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT" ]; then
  # no endpoint: Python records no_endpoint once per session; once the state file says so, the next hooks start no Python
  sid=$(printf '%s' "$input" | sed -n 's/.*"session_id" *: *"\([A-Za-z0-9_-]*\)".*/\1/p')
  [ -n "$sid" ] && grep -qs "\"$key\": \"no_endpoint\"" "$CLAUDE_PLUGIN_DATA/sessions/$sid.json" && exit 0
fi
for py in python3 python "py -3"; do
  # $py is unquoted on purpose: "py -3" is a program and its argument
  if $py -I -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' </dev/null >/dev/null 2>&1; then
    printf '%s' "$input" | $py -I -B "$dir/session.py" "$mode" 2>/dev/null
    exit 0
  fi
done
exit 0
