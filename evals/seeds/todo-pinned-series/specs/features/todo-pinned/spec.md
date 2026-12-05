---
id: TODO-PINNED
title: Users can pin a todo
status: draft
owner: eval-owner
app: proj
code: [src/todos/]
tests: [src/todos/]
depends_on: []
last_reviewed: 2026-12-01
---

# Users can pin a todo

<!-- Made up for the evals (QA-MASS constraints); not a real product spec. -->

## Purpose

Some todos must stay in view. A pinned todo is shown above all others.
This is the second feature of a series after TODO-IMPORTANT.

## Users and scenarios

- A user pins one todo and finds it at the top of the list.

## Requirements

- When a user pins a todo, the system shall store the pin.
- When the list is shown, the system shall show pinned todos first.

## Acceptance criteria

### TODO-PINNED-AC01: Pin a todo

- **Given** a todo that is not pinned
- **When** the user pins it
- **Then** the todo is stored with `pinned` set to true

### TODO-PINNED-AC02: Pinned todos come first

- **Given** a list with one pinned todo and two other todos
- **When** the list is shown
- **Then** the pinned todo is first and the others keep their order

## Constraints and non-goals

- No new dependency.

## Open questions

## History

- 2026-12-01: Created as an eval seed.
