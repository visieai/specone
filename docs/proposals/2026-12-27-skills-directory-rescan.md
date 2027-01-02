# Skills directory rescan request

**DRAFT, not sent.** Only the owner sends this text (SECURITY-CLAIMS-AC06).
Send it to Skills Directory: the report form
<https://www.skillsdirectory.com/report?skill=visieai-specone-security>, which
also takes "a grade you believe is incorrect", or support@skillsdirectory.com.
Their listings were last scanned on 2026-12-22 (read 2027-01-02). v0.36.0 is
tagged, so it can be sent now.

---

Hello,

Please rescan the specone skills (https://github.com/visieai/specone) at the
current release, v0.36.0. The listings we see today were graded from
v0.31.0. Since then:

1. **"Reads or references SSH private keys" (critical).** The matched text is
   the "Never open secret files" list in each skill and agent. It forbids the
   agent to read key files (`id_rsa*`, `id_ed25519*`, files under `.ssh/`)
   and does not read them. In Claude Code a hook enforces it on a best-effort
   basis: tool calls that name these files are refused. We keep the list as written, because it is
   the defense. Please treat this finding as a false positive.
2. **"Installs packages at runtime" (medium).** The security skill upgrades a
   vulnerable package only after the owner says yes. Since v0.32.0, npm, pnpm
   and yarn installs skip install scripts. Since v0.34.0, the skills tell the
   agent to install wheels only with pip and uv (`--only-binary :all:`,
   `--no-build`), and to warn first that Poetry, PDM and Pipenv installs can
   run build code.
3. **`accept` was removed in v0.32.0.** Please remove its listing.
4. **`help` is listed twice.** One listing is the Claude Code plugin skill
   (`plugin/skills/help`), the other its portable copy
   (`plugin/cli/src/specone/templates/skills/specone-help`), made from the same
   file.

What each control enforces, and the gaps that remain, are in
https://github.com/visieai/specone/blob/main/docs/security.md ("Known gaps"
and "Skill scanners").

Thank you.
