// In-memory data (stands in for a database client). Only this module
// changes posts and comments.
import { now } from './clock.js';

let posts = new Map();
let comments = [];
let nextComment = 1;

export function resetDb() {
  posts = new Map();
  comments = [];
  nextComment = 1;
}

export function createPost({ slug, title, body }) {
  const post = { slug, title, body, createdAt: now().toISOString() };
  posts.set(slug, post);
  return withCount(post);
}

const withCount = (p) => ({ ...p, commentCount: comments.filter((c) => c.slug === p.slug).length });

export const getPost = (slug) => (posts.has(slug) ? withCount(posts.get(slug)) : null);

// Newest first.
export const listPosts = () => [...posts.values()].reverse().map(withCount);

export function addComment(slug, { author, body }) {
  const comment = { id: nextComment++, slug, author, body, createdAt: now().toISOString() };
  comments.push(comment);
  return { ...comment };
}

export const listComments = (slug) => comments.filter((c) => c.slug === slug).map((c) => ({ ...c }));
