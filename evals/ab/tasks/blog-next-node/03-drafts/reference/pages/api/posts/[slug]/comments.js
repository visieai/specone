import { addComment, getPublishedPost, listComments } from '../../../../lib/db.js';
import { checkText } from '../../../../lib/validate.js';

export default function handler(req, res) {
  const post = getPublishedPost(req.query.slug);
  if (!post) return res.status(404).json({ error: 'Post not found' });
  if (req.method === 'GET') return res.status(200).json(listComments(post.slug));
  if (req.method !== 'POST') return res.status(405).json({ error: 'Method not allowed' });
  const { author, body } = req.body ?? {};
  const problem = checkText(author, 'author', 60) ?? checkText(body, 'body', 2000);
  if (problem) return res.status(400).json({ error: problem });
  return res.status(201).json(addComment(post.slug, { author: author.trim(), body: body.trim() }));
}
