# bookings

Room bookings API. Node 22+, built-ins only.

**Express layout, Node built-ins only.** Express is not installed in this
benchmark, so `src/lib/mini-express.js` is a tiny stand-in with Express's
shape (`express()`, `Router`, `:params`, `req.body`, `res.status().json()`,
error middleware). Treat it like the framework: do not change it.

```sh
npm start     # or: node src/main.js
npm test      # or: node --test
```

## Endpoints

| Method | Path | Result |
|---|---|---|
| GET, POST | `/rooms` | list / create (`name`, `capacity` 1-50) |
| GET | `/rooms/:id` | one room |
| GET, POST | `/bookings` | list / create (`roomId`, `guest`, `start`, `end`) |
| GET | `/bookings/:id` | one booking |

Dates are `YYYY-MM-DD`. A booking holds the nights from `start` up to `end`
(the guest leaves on `end`).

## Conventions

- **Routes:** one router per resource in `src/routes/`, mounted in
  `src/app.js`.
- **Errors:** throw `HttpError` helpers from `src/lib/errors.js`; the error
  middleware sends `{ "error": { "code", "message", "field"? } }`.
- **Time:** use the injected `clock()`, never `new Date()` in routes.
- **Storage:** only `src/store.js` changes data.
- **Tests:** `node --test` with `test/support.js`.
