# Architecture: proj

<!-- Made up for the evals (QA-MASS constraints); edited by the team, not the init template. -->

## Layout

- One route file per feature in `src/routes/<feature>.js`. A route reads the
  request, calls one function of the feature and sends the answer. No logic
  in routes.
- Feature logic lives in `src/<feature>/`, one plain function per file
  (for example `src/todos/list.js`). No classes, no factories, no service
  layer.
- Tests sit next to the code as `<name>.test.js`.

## Rules

- Use what the project already has before adding a package.
