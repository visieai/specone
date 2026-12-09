# Common knowledge

Knowledge that applies to every app in this project. `specone init` copied
these starter files from specone into `.specone/knowledge/common/`. This project
owns them now: edit them like any other file and commit them with your code.
`specone init` only adds a starter file that is missing; it never overwrites
one (D0035).

specone agents read these files before writing specs, plans, code and
reviews. They never write to this folder: at the end of each spec, the done
step writes new app knowledge to `.specone/knowledge/apps/<app>/` and only
shows changes to common knowledge as a proposal, for a person to copy by
hand.

| File | What goes in it |
|---|---|
| `conventions.md` | Coding style, naming and patterns that apply to every app |
| `security.md` | Security rules every change must follow |
| `dependency-policy.md` | Rules for adding third-party packages |
| `review-checklist.md` | What every code review checks |
| `lessons.md` | Mistakes we have made and must not repeat |
| `patterns.md` | How we do X here: one canonical `file:line` and the helper to reuse (still read; new patterns go to `.specone/knowledge/apps/<app>/patterns/<spec-id-lower>.md`, written by the done step) |

## Rules for entries

1. One rule or fact per bullet, written so it can be checked.
2. Every entry ends with a source and date comment, for example
   `<!-- source: LOGIN-AC03, updated: 2026-11-30 -->`.
3. Keep each file under its token budget (default 1,500 tokens). Summarize
   or remove old entries instead of letting a file grow.
4. Knowledge for one app does not belong here. It goes in the app's
   `.specone/knowledge/apps/<app>/` folder.
5. No secrets, credentials, customer data or internal hostnames.
