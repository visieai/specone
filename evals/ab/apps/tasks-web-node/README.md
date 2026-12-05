# tasks-web

A small task list: a JSON API plus one HTML page. Node 22+, built-in modules
only (no dependencies).

```sh
npm start        # or: node src/main.js   (PORT defaults to 3000)
npm test         # or: node --test
```

## Endpoints

| Method | Path             | Result                                    |
|--------|------------------|-------------------------------------------|
| GET    | `/`              | HTML page with the task list              |
| GET    | `/health`        | `{"status": "ok"}`                        |
| GET    | `/api/tasks`     | all tasks, in creation order              |
| POST   | `/api/tasks`     | create a task (`title`, `dueDate?`)       |
| GET    | `/api/tasks/:id` | one task                                  |
| PATCH  | `/api/tasks/:id` | change `title`, `done` and/or `dueDate`   |
| DELETE | `/api/tasks/:id` | delete a task (204)                       |

A task looks like
`{"id": "1", "title": "Buy milk", "done": false, "dueDate": "2026-05-03", "createdAt": "2026-05-01T09:00:00.000Z"}`.
`dueDate` is a calendar date (`YYYY-MM-DD`, no time zone) or `null`.

## Conventions

- **Routing:** handlers live in `src/routes/`, receive a context
  `{ req, url, params, store, clock, readJson }` and return `{ status, body }`;
  register them in `ROUTES` in `src/app.js`.
- **Errors:** throw the helpers in `src/errors.js` (`badRequest`, `notFound`,
  ...). Every error body is `{ "error": { "code", "message", "field"? } }`.
- **Validation:** all input checks live in `src/validation.js`; query
  parameters are read with `queryParam(url, name)` from `src/http-utils.js`.
- **Time:** never call `new Date()` in a route; use the injected `clock`
  (`createApp({ clock })`) so tests can fix the time.
- **Tests:** `node:test` through real HTTP with `test/support/server.js`.
