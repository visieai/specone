"""A tiny stand-in for Django, standard library only.

Django is not installed in this benchmark, so this package keeps Django's
shape: `settings` with `ROOT_URLCONF`, `path()` URL patterns, function views
taking a request, `JsonResponse`/`HttpResponse`, `Http404`, models with an
`objects` manager, `timezone.localdate()` and a test `Client`. Treat it like
the framework: do not change it.
"""
