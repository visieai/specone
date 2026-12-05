# 0005: Business model: free Action, paid hosted App later

- Status: accepted (direction, by the product owner in fspec D0011 and D0033); license and pricing details are proposed
- Superseded: 2026-12-02 by [D0038](../0038-review-is-free-and-in-specone.md): the Action is free (MIT) and no paid App is planned.
- Date: 2026-12-01
- Decided by: product owner (direction); details proposed by the lead engineer

## Context
fspec D0011: fspec stays open source; paid products live in separate repos.
fspec D0033: a GitHub Action first, with the customer's own LLM key and no
servers for us; a hosted GitHub App (paid SaaS) once quality is proven.
Research (section 2): GitHub Marketplace paid plans are documented for
Apps only, and a listed Action's source must be public, so a license-key
check inside it is easy to remove.

## Decision
1. **v1 Action: free.** Customers pay their LLM provider directly. It is the
   funnel and the proof of quality.
2. **v2 hosted App: paid.** No workflow to maintain, org-wide settings,
   dashboards and churn metrics. Billing through GitHub Marketplace or
   directly; decided before v2.
3. No license-key gating in v1 (simplest thing; fspec D0021).
4. The Action's license is decided by the owner before the first public
   release. Until then the repo is "Proprietary, all rights reserved".

## Open
- License of the Action (proprietary source-available, or open source).
- Pricing of the App.
