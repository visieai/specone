import { listPosts } from '../lib/db.js';
import { escapeHtml } from '../lib/html.js';

export function getServerSideProps() {
  return { props: { posts: listPosts() } };
}

export default function Home({ posts }) {
  const items = posts
    .map((p) => `<li><a href="/posts/${escapeHtml(p.slug)}">${escapeHtml(p.title)}</a></li>`)
    .join('');
  return `<h1>Blog</h1><ul class="posts">${items}</ul>`;
}
