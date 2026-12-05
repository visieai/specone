// Server-rendered HTML page. Writes go through the JSON API from a tiny
// inline script, then the page reloads.

export function escapeHtml(text) {
  return String(text)
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

function renderTask(task) {
  const priority = task.priority && task.priority !== 'normal'
    ? `<span class="priority ${escapeHtml(task.priority)}">${escapeHtml(task.priority)}</span>`
    : '';
  const due = task.dueDate ? `<span class="due">due ${escapeHtml(task.dueDate)}</span>` : '';
  return `<li data-id="${escapeHtml(task.id)}" class="${task.done ? 'done' : ''}">
      <label><input type="checkbox" class="toggle" ${task.done ? 'checked' : ''}> ${escapeHtml(task.title)}</label>
      ${priority} ${due}
      <button type="button" class="delete" aria-label="Delete">&times;</button>
    </li>`;
}

const SCRIPT = `
const api = (method, path, body) => fetch(path, {
  method,
  headers: body ? { 'Content-Type': 'application/json' } : {},
  body: body ? JSON.stringify(body) : undefined,
}).then(async (res) => {
  if (!res.ok) alert((await res.json()).error.message);
  else location.reload();
});
document.querySelector('#new-task').addEventListener('submit', (event) => {
  event.preventDefault();
  const form = event.target;
  api('POST', '/api/tasks', { title: form.title.value, dueDate: form.dueDate.value || null });
});
for (const item of document.querySelectorAll('#tasks li')) {
  const id = item.dataset.id;
  item.querySelector('.toggle').addEventListener('change', (e) =>
    api('PATCH', '/api/tasks/' + id, { done: e.target.checked }));
  item.querySelector('.delete').addEventListener('click', () => api('DELETE', '/api/tasks/' + id));
}
`;

export function renderPage(tasks) {
  const items = tasks.length
    ? tasks.map(renderTask).join('\n    ')
    : '<li class="empty">Nothing to do.</li>';
  return `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Tasks</title>
  <style>
    body { font-family: system-ui, sans-serif; max-width: 36rem; margin: 2rem auto; padding: 0 1rem; }
    li.done label { text-decoration: line-through; color: #777; }
    .priority { font-size: 0.75em; text-transform: uppercase; margin-left: 0.5rem; }
    .priority.high { color: #b00; }
    .due { color: #555; font-size: 0.85em; margin-left: 0.5rem; }
  </style>
</head>
<body>
  <h1>Tasks</h1>
  <form id="new-task">
    <input name="title" placeholder="What needs doing?" required maxlength="120">
    <input name="dueDate" type="date">
    <button>Add</button>
  </form>
  <ul id="tasks">
    ${items}
  </ul>
  <script>${SCRIPT}</script>
</body>
</html>
`;
}
