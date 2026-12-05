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

# Only a plan write needs the CLI (a coarse text match; the CLI's Python
# filter is the real one). Every other Write or Edit returns at once.
case $input in
  *docs*superpowers*plans*) ;;  # any path separator, JSON-escaped or not
  *) exit 0 ;;
esac

if out=$(printf '%s' "$input" | sh "$cli" superpowers hook 2>/dev/null); then
  if [ -n "$out" ]; then
    printf '%s\n' "$out"
  fi
  exit 0
fi

# The CLI did not run on a plan write: say so.
if command -v python3 >/dev/null 2>&1; then
  printf '%s\n' '{"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": "specone could not run, so this Superpowers plan was not adopted. Run `specone adopt` with the plan path to see why."}}'
else
  printf '%s\n' '{"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": "specone could not run (it needs Python 3.11 or newer: https://www.python.org/downloads/), so this Superpowers plan was not adopted."}}'
fi
exit 0
