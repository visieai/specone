// A tiny stand-in for Next.js (pages router), Node built-ins only.
//
// Next.js is not installed in this benchmark, so this file keeps its shape:
// files under pages/ are routes ([slug] is a parameter, index is the folder),
// pages/api/** export a default handler(req, res), and other pages export a
// default component (here: a function returning an HTML string) plus an
// optional getServerSideProps({ params, query }) that returns { props } or
// { notFound: true }. Treat it like the framework: do not change it.
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

function findPages(dir, prefix = '') {
  const routes = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      routes.push(...findPages(full, `${prefix}/${entry.name}`));
    } else if (entry.name.endsWith('.js')) {
      const name = entry.name.slice(0, -3);
      const route = name === 'index' ? prefix || '/' : `${prefix}/${name}`;
      routes.push({ route, file: full });
    }
  }
  return routes;
}

function compile(route) {
  const keys = [];
  const source = route.replace(/\[(\w+)\]/g, (_, key) => {
    keys.push(key);
    return '([^/]+)';
  });
  // Static segments win over parameters, as in Next.js.
  return { regex: new RegExp(`^${source}$`), keys, weight: keys.length };
}

function readBody(req) {
  return new Promise((resolve) => {
    const chunks = [];
    req.on('data', (c) => chunks.push(c));
    req.on('end', () => resolve(Buffer.concat(chunks).toString('utf8')));
  });
}

function apiResponse(res) {
  res.status = (code) => {
    res.statusCode = code;
    return res;
  };
  res.json = (body) => {
    res.setHeader('Content-Type', 'application/json; charset=utf-8');
    res.end(JSON.stringify(body));
    return res;
  };
  return res;
}

const page = (body) =>
  `<!doctype html><html><head><meta charset="utf-8"><title>Blog</title></head><body>${body}</body></html>`;

export async function createServer({ pagesDir = path.join(ROOT, 'pages') } = {}) {
  const routes = [];
  for (const { route, file } of findPages(pagesDir)) {
    routes.push({ route, ...compile(route), module: await import(pathToFileURL(file).href) });
  }
  routes.sort((a, b) => a.weight - b.weight);

  return http.createServer(async (req, res) => {
    const url = new URL(req.url, 'http://localhost');
    const pathname = url.pathname.length > 1 ? url.pathname.replace(/\/$/, '') : url.pathname;
    const found = routes.find((r) => r.regex.test(pathname));
    const query = {};
    for (const key of new Set(url.searchParams.keys())) {
      const values = url.searchParams.getAll(key);
      query[key] = values.length > 1 ? values : values[0];
    }
    if (!found) {
      res.statusCode = 404;
      res.setHeader('Content-Type', 'text/html; charset=utf-8');
      return res.end(page('<h1>404: This page could not be found.</h1>'));
    }
    const match = found.regex.exec(pathname);
    const params = Object.fromEntries(found.keys.map((k, i) => [k, decodeURIComponent(match[i + 1])]));
    try {
      if (found.route.startsWith('/api/')) {
        req.query = { ...query, ...params };
        const text = await readBody(req);
        try {
          req.body = text ? JSON.parse(text) : undefined;
        } catch {
          return apiResponse(res).status(400).json({ error: 'Invalid JSON' });
        }
        return await found.module.default(req, apiResponse(res));
      }
      const gssp = found.module.getServerSideProps;
      const result = gssp ? await gssp({ params, query }) : { props: {} };
      res.setHeader('Content-Type', 'text/html; charset=utf-8');
      if (result.notFound) {
        res.statusCode = 404;
        return res.end(page('<h1>404: This page could not be found.</h1>'));
      }
      return res.end(page(found.module.default(result.props)));
    } catch (err) {
      console.error(err);
      res.statusCode = 500;
      return res.end('Internal Server Error');
    }
  });
}
