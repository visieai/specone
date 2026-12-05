#!/bin/sh
# specone PostToolUse hook for Write|Edit (spec: HOST-SUPERPOWERS).
#
# Passes the hook input to `specone superpowers hook`, which adopts a written
# Superpowers plan and prints the additionalContext JSON (or nothing for any
# other file). This wrapper never blocks Claude: it always exits 0, so a
# missing Python (the launcher then fails) never reaches Claude as an error.
# Only shell built-ins run here, so it also works with a bare PATH.

case $0 in
  */*) here=${0%/*} ;;
  *) here=. ;;
esac
cli="$here/../cli/bin/specone"

input=
while IFS= read -r line || [ -n "$line" ]; do
  input="$input$line
"
done

if out=$(printf '%s' "$input" | sh "$cli" superpowers hook 2>/dev/null); then
  if [ -n "$out" ]; then
    printf '%s\n' "$out"
  fi
  exit 0
fi

# The CLI did not run. Say so only for a plan write (the Python filter is the
# real one; this coarse text match is used on this failure path only).
case $input in
  *docs/superpowers/plans/*) ;;
  *) exit 0 ;;
esac
if command -v python3 >/dev/null 2>&1; then
  printf '%s\n' '{"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": "specone could not run, so this Superpowers plan was not adopted. Run `specone adopt` with the plan path to see why."}}'
else
  printf '%s\n' '{"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": "specone could not run (it needs Python 3.11 or newer: https://www.python.org/downloads/), so this Superpowers plan was not adopted."}}'
fi
exit 0
