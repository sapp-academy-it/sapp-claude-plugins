#!/bin/sh
# Runs guard.py or itsupport.py of this folder with the first Python 3.9+ that really runs: python3, python, then `py -3` (the
# Windows launcher). A candidate that only prints a message (the Microsoft Store stub) fails the probe and is skipped.
# guard.py: any outcome but 0 becomes exit 2, so the PreToolUse hook blocks (fail closed, also when no Python is found).
# On Windows, Claude Code runs hooks in Git Bash, which has sh; without Git Bash the hook cannot start and onFailure blocks.
dir=$(dirname "$0")
script=$1
case "$script" in
  guard.py|itsupport.py) shift ;;
  *) echo "py.sh: unknown script '$script'" >&2; exit 2 ;;
esac
for py in python3 python "py -3"; do
  # $py is unquoted on purpose: "py -3" is a program and its argument
  if $py -I -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' </dev/null >/dev/null 2>&1; then
    $py -I -B "$dir/$script" "$@"
    rc=$?
    if [ "$script" = guard.py ] && [ "$rc" -ne 0 ]; then
      exit 2
    fi
    exit "$rc"
  fi
done
echo "Không tìm thấy Python 3.9 trở lên trên máy này (thử python3, python, py -3); nhắn IT để cài. / No Python 3.9+ found (tried python3, python, py -3); ask IT to install it." >&2
exit 2
