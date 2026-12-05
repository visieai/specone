import { getPost, publishPost } from '../../../../lib/db.js';

export default function handler(req, res) {
  if (req.method !== 'POST') return res.status(405).json({ error: 'Method not allowed' });
  const post = getPost(req.query.slug);
  if (!post) return res.status(404).json({ error: 'Post not found' });
  if (post.status === 'published') return res.status(409).json({ error: 'Post is already published' });
  return res.status(200).json(publishPost(post.slug));
}
