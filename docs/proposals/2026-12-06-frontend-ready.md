# Frontend-ready specone (planned after the eval review)

**Status: accepted by the owner 2026-12-06 ("yes add it to the plan").**
Scheduled after the owner's Codex eval review is finalized.

specone already works on JavaScript and TypeScript projects (npm, pnpm,
yarn, Next.js app and pages routers, monorepos; `*.test.*`, `*.spec.*` and
`__tests__` test files; npm advisories through OSV). The gaps are guidance
and checks, not the core:

1. **A missing UI test runner is found early.** When a frontend app has no
   test runner, specone says so before the build and suggests the standard
   setup: Vitest (or Jest) with Testing Library for components, Playwright
   for end-to-end. It installs nothing without the owner's approval
   (D0003); the CLI detects the gap, the skill asks.
2. **UI acceptance criteria are checkable behaviour.** The spec skill
   writes frontend ACs as behaviour a test can check ("clicking Save shows
   'Saved'"); purely visual details (colour, spacing) go under Constraints
   for human review instead of becoming ACs.
3. **JS test files that do not load get a clear message.** Today the
   syntax pre-check covers Python tests only; a JS collection error still
   shows as a failed run, with a less precise message.

Testing stays lean: CI plus at most a few eval scenarios on the existing
Node apps (`tasks-web-node`, `blog-next-node`).
