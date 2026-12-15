#!/bin/sh
# Runs hook.py or helper.py of this folder with the first Python 3.9+ that really runs: python3, python, then `py -3` (the
# Windows launcher). A candidate that only prints a message (the Microsoft Store stub) fails the probe and is skipped.
# hook.py fails open: a call whose command or file path names none of the words hook.py looks at passes before any Python starts; no
# Python, a crash or any exit but hook.py's block code 3 lets the call through (exit 0); 3 becomes 2, which blocks.
dir=$(dirname "$0")
script=$1
# the call's folder, or one above it up to its git root, holds the IT marker: hook.py judges every call there (IT's setup of the
# repo is protected from any command); a cwd it cannot read as a plain path counts as marked
marked() {
  d=$(printf '%s' "$input" | sed -nE 's/.*"cwd"[[:space:]]*:[[:space:]]*"(([^"\\]|\\.)*)".*/\1/p')
  case "$d" in *'\u'*|*'\"'*) return 0 ;; esac
  d=$(printf '%s' "$d" | sed 's/\\\\/\//g')
  while [ -n "$d" ]; do
    [ -f "$d/.vibemaestro/it-support.json" ] && return 0
    [ -e "$d/.git" ] && return 1
    up=$(dirname "$d")
    [ "$up" = "$d" ] && return 1
    d=$up
  done
  return 1
}
case "$script" in
  hook.py)
    shift
    input=$(cat)
    case "$input" in
      *'"agent_type"'*) ;;  # a subagent's call: hook.py decides (the it-support agent is held to its list)
      *)
        # the command's (or edited file's) JSON string, then the words hook.py looks for as plain substrings (a wider net); a
        # missing tool skips the filter, so hook.py decides
        if command -v sed >/dev/null 2>&1 && command -v tr >/dev/null 2>&1 && command -v grep >/dev/null 2>&1; then
          printf '%s' "$input" |
            sed -nE 's/.*"(command|file_path|notebook_path)"[[:space:]]*:[[:space:]]*"(([^"\\]|\\.)*)".*/\2/p' |
            tr -d "\"'\\\\^\`" | grep -qiE 'git|gh|curl|wget|iwr|irm|invoke-webrequest|invoke-restmethod|claude|vibema'
          [ $? -eq 1 ] && ! marked && exit 0
        fi ;;
    esac ;;
  helper.py) shift ;;
  *) echo "py.sh: unknown script '$script'" >&2; exit 64 ;;
esac
for py in python3 python "py -3"; do
  # $py is unquoted on purpose: "py -3" is a program and its argument
  if $py -I -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' </dev/null >/dev/null 2>&1; then
    if [ "$script" = hook.py ]; then
      printf '%s' "$input" | $py -I -B "$dir/hook.py"
      [ $? -eq 3 ] && exit 2  # hook.py's block; Python's own exit 2 (cannot open the script) must not block
      exit 0
    fi
    exec $py -I -B "$dir/$script" "$@"
  fi
done
[ "$script" = hook.py ] && exit 0
echo "Không tìm thấy Python 3.9 trở lên trên máy này (thử python3, python, py -3); nhắn IT qua kênh liên hệ nội bộ để cài. / No Python 3.9+ found (tried python3, python, py -3); ask IT to install it." >&2
exit 2
