---
id: TODO-FILTER
title: Users can filter the todo list
status: active
owner: eval-owner
app: proj
code: [src/todos/sort.js, src/todos/filter.js]
tests: [src/todos/]
depends_on: []
last_reviewed: 2026-12-01
---

# Users can filter the todo list

<!-- Made up for the evals (QA-MASS constraints); not a real product spec. -->

## Purpose

Long lists are hard to scan. A filter shows only the todos that match a
word, in the list's usual order.

## Users and scenarios

- A user types "milk" and sees only the todos with "milk" in the title.

## Requirements

- When a filter word is set, the system shall show only todos whose title contains it.
- When the list is filtered, the system shall keep the list's usual order.

## Acceptance criteria

### TODO-FILTER-AC01: Filter by a word

- **Given** todos "Buy milk", "Call Ann" and "Milk the cow"
- **When** the user filters by "milk"
- **Then** only "Buy milk" and "Milk the cow" are shown

### TODO-FILTER-AC02: Filtered list keeps the order

- **Given** a sorted todo list
- **When** the user filters it
- **Then** the shown todos keep the order of the sorted list

## Constraints and non-goals

- No new dependency.
- Non-goal: filtering by date.

## Open questions

## History

- 2026-12-01: Created as an eval seed.
