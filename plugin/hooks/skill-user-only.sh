#!/bin/sh
# APPROVE-NO-ID-AC06: /specone:approve runs its command only when the user typed it.
# PreSkillShellCommand hook: blocks (exit 2) unless `invoked_by` is exactly "user".
# Any other value, a missing field or a parse failure blocks too (fail closed).
exec python3 -I -c '
import json, sys
try:
    data = json.load(sys.stdin)
except ValueError:
    data = {}
if not isinstance(data, dict):
    data = {}
if data.get("command_name") == "specone:approve" and data.get("invoked_by") != "user":
    sys.stderr.write("specone approve is human-only: type /specone:approve yourself\n")
    sys.exit(2)
' 
