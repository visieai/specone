import { getPost } from '../../../lib/db.js';

export default function handler(req, res) {
  if (req.method !== 'GET') return res.status(405).json({ error: 'Method not allowed' });
  const post = getPost(req.query.slug);
  if (!post) return res.status(404).json({ error: 'Post not found' });
  return res.status(200).json(post);
}
