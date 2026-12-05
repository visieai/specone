# Patterns

How we do things here. One entry per pattern: reuse it; never add a second way.

## Input validation

- Use: `src/lib/validate.js:14` (`requireString`, `requireInt`, `requireDate`)
- Paths: `src/routes/**`
- Bad input is a 400 `{ "error": { "code": "validation_error", "message", "field" } }`, thrown by these helpers. <!-- source: src/lib/validate.js:1, updated: 2026-11-26 -->
