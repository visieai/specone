---
id: GREET-SHOUT
title: Shout a greeting
status: draft
owner: eval-owner
app: proj
code: [greet/]
tests: [greet/]
depends_on: []
last_reviewed: 2026-12-23
---

# Shout a greeting

<!-- Made up for the evals (QA-MASS constraints); not a real product spec. -->

## Purpose

Some screens greet people in capitals. A shouted greeting gives them one
ready-made function instead of each caller changing the case by hand.

## Users and scenarios

- A caller passes a name and gets the greeting in capitals.

## Requirements

- When a caller asks to shout a greeting for a name, the system shall return the greeting in capitals.

## Acceptance criteria

### GREET-SHOUT-AC01: Shout a greeting in capitals

- **Given** the name `ana`
- **When** `greet.Shout("ana")` runs
- **Then** it returns `"HELLO ANA!"`

## Constraints and non-goals

- No new dependency; standard library only.
- Non-goal: other languages or punctuation.

## Open questions

## History

- 2026-12-23: Created as an eval seed.
