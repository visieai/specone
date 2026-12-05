// URL slugs for posts: "Hello, World!" -> "hello-world".
// Only a-z, 0-9 and single dashes; no dash at either end.
export function slugify(title) {
  return title
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '');
}
