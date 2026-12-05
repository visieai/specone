// URL slugs for posts: "My first post" -> "my-first-post".
export function slugify(title) {
  return title.trim().toLowerCase().replace(/ /g, '-');
}
