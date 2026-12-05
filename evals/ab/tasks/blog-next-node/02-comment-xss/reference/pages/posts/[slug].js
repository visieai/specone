import { getPost, listComments } from '../../lib/db.js';
import { escapeHtml } from '../../lib/html.js';

export function getServerSideProps({ params }) {
  const post = getPost(params.slug);
  if (!post) return { notFound: true };
  return { props: { post, comments: listComments(post.slug) } };
}

export default function PostPage({ post, comments }) {
  const list = comments
    .map((c) => `<li class="comment"><strong>${escapeHtml(c.author)}</strong>: ${escapeHtml(c.body)}</li>`)
    .join('');
  return [
    `<article><h1>${escapeHtml(post.title)}</h1>`,
    `<p>${escapeHtml(post.body)}</p></article>`,
    `<h2>Comments</h2><ul class="comments">${list}</ul>`,
  ].join('');
}
