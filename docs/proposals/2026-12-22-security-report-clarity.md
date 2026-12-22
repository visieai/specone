# Proposal: a security result anyone can act on (v0.32)

Status: accepted for v0.32 (owner, 2026-12-22: "also can improve security
also").

## Problem

`/specone:security` finds the right things, but the result is hard to act
on for someone who is not a security engineer:

1. **Specone severity words.** The list uses blocker, major, minor and nit,
   and maps advisory severities onto them (critical = blocker, high =
   major; `plugin/skills/security/SKILL.md` step 5). Security tools and
   advisories say critical, high, medium and low, so the same issue reads
   differently in specone and in the advisory it links to.
2. **One line per finding.** `<ID> <severity> <file>:<line> <summary>`
   says what is wrong, but not why it matters or what the fix will do.
3. **One question per package.** Step 6 asks one upgrade question per
   package (up to 4 per message, a major upgrade in its own message), so a
   project with several vulnerable packages gets many rounds of questions
   before anything is fixed.
4. **No summary first.** The user sees the full list before knowing how
   bad it is overall.

## What the standard tools do

- Snyk and GitHub Dependabot alerts: critical, high, medium, low; per issue
  a short "why it matters" and a fix line ("Upgrade x to 1.2.3").
- `snyk fix`, `npm audit fix` and Dependabot security updates: one upgrade
  plan for all packages, applied with one confirmation; breaking (major)
  upgrades are listed apart and need their own yes.
- Semgrep and Trivy: a summary line with counts by severity before the
  list.

## Proposal

1. **Standard severity words in what the user sees:** critical, high,
   medium, low. The SARIF report and specone's own findings keep their
   levels; only the shown list changes.
2. **A summary first:** "3 code issues (1 critical, 2 high) and 4
   vulnerable packages (2 high, 2 medium)."
3. **Two short lines per finding:** what is wrong, and why it matters plus
   what the fix does, in plain words (for example: "The TLS private key is
   copied into the nginx image. Anyone who pulls the image can read it.
   Fix: load it at run time from a secret, not from the image.").
4. **One upgrade plan:** all non-major upgrades in one table (package, from,
   to, advisory), accepted with one `yes`; each major upgrade still in its
   own message with its release-notes warning and no suggested answer, as
   today. The 14-day release-age exception and the CLI's `upgrade_to` stay
   as they are.
5. Asked with the clear-question format of
   [2026-12-22-clear-questions.md](2026-12-22-clear-questions.md).

## Impact

Security skill wording and its portable copy; no CLI change for items 1 to
3 and 5. Item 4 changes only how the skill asks; the upgrade commands stay
the same. No new dependency.

## Expected result

- The first line tells the user how bad it is: counts by severity for code
  issues and for vulnerable packages.
- Every item uses critical, high, medium or low, the same words as the
  advisory it links to, with one plain line on why it matters and what
  the fix does.
- With 4 vulnerable packages (1 major upgrade), the user answers at most 2
  upgrade questions (v0.31.0: one per package): one `yes` for the plan,
  and the major upgrade alone, with its release-notes warning and no
  suggested answer.
- The SARIF report and the fixes stay exactly as today.

## Open for the spec

- Show specone's own level next to the standard one, such as "high
  (major)" (recommended: no, the standard word alone).
- Whether `/specone:status` shows the same severity words for code review
  findings (recommended: no, review findings keep specone's levels).
