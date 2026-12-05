import { createPost, getPost, listPosts } from '../../../lib/db.js';
import { slugify } from '../../../lib/slug.js';
import { checkText, cleanTags } from '../../../lib/validate.js';

export default function handler(req, res) {
  if (req.method === 'GET') {
    const tag = typeof req.query.tag === 'string' ? req.query.tag.trim().toLowerCase() : undefined;
    return res.status(200).json(listPosts(tag));
  }
  if (req.method !== 'POST') return res.status(405).json({ error: 'Method not allowed' });
  const { title, body, tags } = req.body ?? {};
  const problem = checkText(title, 'title', 120) ?? checkText(body, 'body', 10000);
  if (problem) return res.status(400).json({ error: problem });
  const cleaned = cleanTags(tags);
  if (cleaned.error) return res.status(400).json({ error: cleaned.error });
  const slug = slugify(title);
  if (getPost(slug)) return res.status(409).json({ error: `a post with slug ${slug} exists` });
  return res.status(201).json(createPost({ slug, title: title.trim(), body: body.trim(), tags: cleaned.tags }));
}
