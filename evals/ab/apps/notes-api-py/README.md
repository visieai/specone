# notes-api

A small JSON API for notes. Python 3.11+, standard library only.

```sh
python -m notes_api --port 8000 --data notes.json   # omit --data to keep notes in memory
python -m unittest                                  # run the tests
```

## Endpoints

| Method | Path          | Result                                   |
|--------|---------------|------------------------------------------|
| GET    | `/health`     | `{"status": "ok"}`                       |
| GET    | `/notes`      | all notes, oldest first                  |
| POST   | `/notes`      | create a note (`title`, `body?`, `tags?`) |
| GET    | `/notes/<id>` | one note                                 |
| DELETE | `/notes/<id>` | delete a note (204)                      |

A note looks like
`{"id": "3f2a9c1b7d4e", "title": "Groceries", "body": "milk", "tags": ["home"], "created_at": "2026-05-01T09:00:00Z"}`.

## Conventions

- **Routing:** handlers live in `notes_api/handlers.py`, take a `Request` and
  return a `Response` (`json_response(...)`, `no_content()`); register them in
  `ROUTES` in `notes_api/server.py`.
- **Errors:** raise the helpers in `notes_api/errors.py` (`bad_request`,
  `not_found`, ...). Never build error JSON by hand. Every error body is
  `{"error": {"code", "message", "field"?}}`.
- **Validation:** all input checks live in `notes_api/validation.py` as
  `clean_*` / `validate_*` functions that return cleaned data or raise
  `bad_request` with the field name. Query parameters are read with
  `request.query_param(name)`.
- **Storage:** only `notes_api/store.py` touches the notes dict or the JSON
  file; it is thread-safe and writes atomically.
- **Tests:** `unittest`, through real HTTP with `tests/support.py`.
