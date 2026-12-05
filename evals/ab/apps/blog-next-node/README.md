# blog

A small blog: posts, comments, a home page and a post page. Node 22+,
built-ins only.

**Next.js layout (pages router), Node built-ins only.** Next.js is not
installed in this benchmark, so `lib/next-mini.js` is a tiny stand-in:
files in `pages/` are routes, `pages/api/**` export `handler(req, res)`,
pages export a component (a function returning HTML) and
`getServerSideProps`. Treat it like the framework: do not change it.

```sh
npm start    # or: node server.js
npm test     # or: node --test
```

## Routes

| Method | Path | Result |
|---|---|---|
| GET | `/` | home page: posts, newest first |
| GET | `/posts/[slug]` | post page with comments |
| GET, POST | `/api/posts` | list / create (`title`, `body`) |
| GET | `/api/posts/[slug]` | one post |
| GET, POST | `/api/posts/[slug]/comments` | list / add (`author`, `body`) |

## Conventions

- **API routes** answer errors as `{ "error": "message" }` with 400, 404,
  405 or 409. Input checks live in `lib/validate.js`.
- **Data:** only `lib/db.js` changes posts and comments.
- **HTML:** pages build strings; every user value goes through
  `escapeHtml` from `lib/html.js`.
- **Time:** `now()` from `lib/clock.js`; tests call `setClock`.
- **Tests:** `node --test` with `test/support.js`.
