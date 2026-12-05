import { createPost, getPost, listPosts } from '../../../lib/db.js';
import { slugify } from '../../../lib/slug.js';
import { checkText } from '../../../lib/validate.js';

const STATUSES = ['draft', 'published'];

export default function handler(req, res) {
  if (req.method === 'GET') {
    const status = req.query.status ?? 'published';
    if (!STATUSES.includes(status)) return res.status(400).json({ error: 'status must be draft or published' });
    return res.status(200).json(listPosts(status));
  }
  if (req.method !== 'POST') return res.status(405).json({ error: 'Method not allowed' });
  const { title, body, status = 'published' } = req.body ?? {};
  const problem = checkText(title, 'title', 120) ?? checkText(body, 'body', 10000);
  if (problem) return res.status(400).json({ error: problem });
  if (!STATUSES.includes(status)) return res.status(400).json({ error: 'status must be draft or published' });
  const slug = slugify(title);
  if (getPost(slug)) return res.status(409).json({ error: `a post with slug ${slug} exists` });
  return res.status(201).json(createPost({ slug, title: title.trim(), body: body.trim(), status }));
}
