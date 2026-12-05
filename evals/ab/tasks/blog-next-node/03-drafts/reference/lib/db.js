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

export function createPost({ slug, title, body, status = 'published' }) {
  const createdAt = now().toISOString();
  const publishedAt = status === 'published' ? createdAt : null;
  const post = { slug, title, body, status, createdAt, publishedAt };
  posts.set(slug, post);
  return { ...post };
}

export const getPost = (slug) => (posts.has(slug) ? { ...posts.get(slug) } : null);

// A post readers may see: published only.
export function getPublishedPost(slug) {
  const post = getPost(slug);
  return post && post.status === 'published' ? post : null;
}

export function publishPost(slug) {
  const post = posts.get(slug);
  post.status = 'published';
  post.publishedAt = now().toISOString();
  return { ...post };
}

// Newest first; published posts unless another status is asked for.
export const listPosts = (status = 'published') =>
  [...posts.values()]
    .reverse()
    .filter((p) => p.status === status)
    .map((p) => ({ ...p }));

export function addComment(slug, { author, body }) {
  const comment = { id: nextComment++, slug, author, body, createdAt: now().toISOString() };
  comments.push(comment);
  return { ...comment };
}

export const listComments = (slug) => comments.filter((c) => c.slug === slug).map((c) => ({ ...c }));
