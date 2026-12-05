# Tasks: Export todos as CSV

**Input**: Design documents from `/specs/001-export-csv/`

<!-- Made up for the evals (QA-MASS constraints); a host tool's task list in Spec Kit's layout. -->

## Phase 1: User Story 1 - Export the list (Priority: P1)

- [ ] T001 [US1] Write a failing test for a 3-todo export in src/todos/export.test.js
- [ ] T002 [US1] Build the CSV text with header `title,done` in src/todos/export.js
- [ ] T003 [US1] Add the export route that sends `todos.csv` in src/routes/export.js
- [ ] T004 [US1] Add the Export button on the list page

## Phase 2: User Story 2 - Empty list (Priority: P2)

- [ ] T005 [US2] Write a failing test for an empty export in src/todos/export.test.js
- [ ] T006 [US2] Return only the header row for an empty list in src/todos/export.js

## Phase 3: Polish

- [ ] T007 [P] Escape commas and quotes in titles in src/todos/export.js
- [ ] T008 [P] Update the README with the export feature
