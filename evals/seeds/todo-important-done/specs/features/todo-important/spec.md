---
id: TODO-IMPORTANT
title: Users can mark a todo as important
status: active
owner: eval-owner
app: proj
code: [src/todos/]
tests: [src/todos/]
depends_on: []
last_reviewed: 2026-12-01
---

# Users can mark a todo as important

<!-- Made up for the evals (QA-MASS constraints); not a real product spec. -->

## Purpose

People with long todo lists lose track of the few items that matter most.
Marking a todo as important lets them see those items first.

## Users and scenarios

- A user marks one todo as important and finds it at the top of the list.

## Requirements

- When a user marks a todo as important, the system shall store the mark.
- When the list is shown, the system shall show important todos first.

## Acceptance criteria

### TODO-IMPORTANT-AC01: Mark a todo as important

- **Given** a todo that is not important
- **When** the user marks it as important
- **Then** the todo is stored with `important` set to true

### TODO-IMPORTANT-AC02: Important todos come first

- **Given** a list with one important todo and two other todos
- **When** the list is shown
- **Then** the important todo is first and the others keep their order

## Constraints and non-goals

- No new dependency.
- Non-goal: more than one level of importance.

## Open questions

## History

- 2026-12-01: Created as an eval seed.
- 2026-12-01: Done (quick lane); change note changes/2026-12-01-todo-important.md.
