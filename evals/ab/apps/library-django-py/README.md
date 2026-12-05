# library

A small library API: books, members and loans. Python 3.11+.

**Django layout, standard library only.** Django is not installed in this
benchmark, so `minidjango/` is a tiny stand-in with Django's shape
(`settings`, `path()`/`include()`, function views, `JsonResponse`,
`Http404`, models with `objects`, `timezone`, a test `Client`). Treat it like
the framework: do not change it.

```sh
python manage.py test            # run the tests
python manage.py runserver 8000  # serve
```

## Endpoints

| Method | Path | Result |
|---|---|---|
| GET, POST | `/books/` | list / create (`title`, `author`) |
| GET | `/books/<id>/` | one book, with `available` |
| GET, POST | `/members/` | list / create (`name`, `email`, unique) |
| GET | `/members/<id>/` | one member |
| GET | `/members/<id>/loans/` | the member's loans |
| GET, POST | `/loans/` | list / borrow (`book_id`, `member_id`) |
| GET | `/loans/<id>/` | one loan |
| POST | `/loans/<id>/return/` | return a book |
| POST | `/loans/<id>/renew/` | renew a loan |

## Conventions

- **Views** are functions in `catalog/views.py` with
  `@require_http_methods`; URLs in `catalog/urls.py`.
- **Input** is checked in `catalog/forms.py` (`clean_*` returns clean data
  or raises `ValidationError({field: [messages]})`).
- **Errors** go through `catalog/responses.py`: `invalid(err)` (400,
  `{"errors": {...}}`) and `conflict(message)` (409, `{"error": ...}`).
  Unknown ids raise `Http404`.
- **Rules** about loans live in `catalog/services.py`; numbers in
  `library/settings.py`.
- **JSON** shapes come from `catalog/serializers.py`.
- **Dates:** `timezone.localdate()`, never `date.today()`; tests use
  `timezone.freeze(...)`.
- **Tests:** `unittest` with `tests/support.py` (`LibraryTestCase`).
