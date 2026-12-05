# 0006: v1 answers: LLM providers, install, forks, store, license deferred

- Status: accepted
- Date: 2026-12-01
- Decided by: product owner (approved the v1 ACs and the suggested answer to every open question, 2026-12-01); recorded by the lead engineer

## Context
The 11 v1 specs held 19 open questions, each with a suggested answer. The
owner approved all specs with the suggested answers. Most answers only
confirm what the ACs already say (defaults, targets, severities). The ones
below shape the product or the code and are recorded here so they are not
lost in the specs.

## Decision
1. **LLM providers.** v1 supports Anthropic and any OpenAI-compatible
   endpoint, called over HTTPS with the Python standard library
   (`urllib.request`, `ssl`, `json`); no provider SDK. Inputs:
   `llm-provider` (`anthropic` or `openai`), `llm-base-url` (default: the
   provider's public API URL), `llm-model` (no default: a pinned model name
   goes out of date). ACTION-IO-AC02, REVIEW-INCREMENTAL-AC05.
2. **Install.** fspec-review is installed from the action's own checkout
   (`pip install "$GITHUB_ACTION_PATH"`), so no package registry is needed
   before a public release; fspec is installed at the version pinned in the
   release. ACTION-IO-AC01, decision 0002.
3. **License and public wrapper repo: deferred.** The Action's license and
   whether a thin public repo is kept for a Marketplace listing are decided
   by the owner before the first public release (decision 0005). Until then
   the repo stays "Proprietary, all rights reserved".
4. **Fork pull requests.** The two-job example runs the LLM checks on fork
   pull requests by default, capped by `budget-usd`, relying on GitHub's
   approval step for first-time contributors. LLM findings do not gate fork
   pull requests in v1 (no check runs). FORK-SECURITY, decision 0003.
5. **Findings store.** v1 keeps the state ref `refs/fspec-review/state`
   (no re-raise across pull requests is a core promise, fspec D0034);
   comment markers stay the fallback. Anyone with write access may accept
   or waive. FINDINGS-STORE-AC03, AC04.
6. **Fingerprints proposed to fspec.** The formulas in FINDINGS-STORE-AC01
   and AC02 are proposed to fspec as CLI-FINDINGS' fingerprint definition
   (a proposal in fspec, owner-approved there, D0011).
7. **Fail closed on LLM outage.** An LLM outage fails the job; teams that
   prefer to pass set `fail-on: never`. PARTIAL-RUNS-AC01.

Confirmed as written (no change): `budget-usd: 1.00`,
`max-input-tokens: 200000`, `max-files: 300`, `max-diff-lines: 5000`,
`unrequested-change` is major, `fspec map` with a front-matter fallback,
eval targets (precision 80%, recall 60%, agreement 80%, K = 3), and a v1
corpus of 30 pull requests (5 per defect type plus 10 clean) labelled by
the lead engineer and spot-checked by the owner.

## Consequences
- ACTION-IO-AC01 and AC02 and REVIEW-INCREMENTAL-AC05 changed minimally to
  match items 1 and 2 (listed in their History).
- No runtime dependency is added; the LLM and GitHub clients use only the
  standard library.
- Follow-up in fspec: a proposal for fingerprints in CLI-FINDINGS (item 6)
  and the pending `fspec map` proposal.
- `pip install` from the checkout needs a build backend in `pyproject.toml`;
  it is chosen in Phase 1 with the owner's approval (build-time only).
