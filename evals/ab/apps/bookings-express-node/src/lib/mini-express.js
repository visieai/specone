// A tiny stand-in for Express, Node built-ins only.
//
// Express is not installed in this benchmark, so this file keeps Express's
// shape: express(), app.use(), express.Router(), route methods with :params,
// req.params / req.query / req.body, res.status().json(), and error
// middleware with four arguments. Treat it like the framework: do not change it.
import http from 'node:http';

function compile(path) {
  const keys = [];
  const source = path.replace(/:(\w+)/g, (_, key) => {
    keys.push(key);
    return '([^/]+)';
  });
  return { regex: new RegExp(`^${source}/?$`), keys };
}

function makeRouter() {
  const layers = [];
  const router = (req, res, next) => handle(layers, req, res, next);
  router.layers = layers;
  router.use = (pathOrFn, maybeFn) => {
    const [prefix, fn] = typeof pathOrFn === 'string' ? [pathOrFn, maybeFn] : ['', pathOrFn];
    layers.push({ prefix, fn });
    return router;
  };
  for (const method of ['get', 'post', 'put', 'patch', 'delete']) {
    router[method] = (path, ...fns) => {
      layers.push({ method: method.toUpperCase(), ...compile(path), fns });
      return router;
    };
  }
  return router;
}

function handle(layers, req, res, done) {
  let index = 0;
  const basePath = req.path;
  const next = (err) => {
    req.path = basePath;
    const layer = layers[index++];
    if (!layer) return done(err);
    try {
      if (layer.fn) {
        if (!basePath.startsWith(layer.prefix)) return next(err);
        const isErrorHandler = layer.fn.length === 4;
        if (err && !isErrorHandler) return next(err);
        if (!err && isErrorHandler) return next();
        req.path = basePath.slice(layer.prefix.length) || '/';
        return err ? layer.fn(err, req, res, next) : layer.fn(req, res, next);
      }
      if (err) return next(err);
      const match = layer.regex.exec(basePath);
      if (!match) return next();
      if (layer.method !== req.method) {
        req.allowed = [...(req.allowed ?? []), layer.method];
        return next();
      }
      req.params = Object.fromEntries(layer.keys.map((k, i) => [k, decodeURIComponent(match[i + 1])]));
      let i = 0;
      const step = (e) => {
        if (e) return next(e);
        const fn = layer.fns[i++];
        if (!fn) return next();
        const result = fn(req, res, step);
        if (result && typeof result.catch === 'function') result.catch(next);
      };
      return step();
    } catch (e) {
      return next(e);
    }
  };
  next();
}

function decorate(res) {
  res.status = (code) => {
    res.statusCode = code;
    return res;
  };
  res.set = (name, value) => {
    res.setHeader(name, value);
    return res;
  };
  res.json = (body) => {
    const text = JSON.stringify(body);
    res.setHeader('Content-Type', 'application/json; charset=utf-8');
    res.end(text);
    return res;
  };
  res.send = (text) => {
    if (!res.getHeader('Content-Type')) res.setHeader('Content-Type', 'text/html; charset=utf-8');
    res.end(text);
    return res;
  };
  return res;
}

export default function express() {
  const router = makeRouter();
  const app = (req, res) => {
    const url = new URL(req.url, 'http://localhost');
    req.path = url.pathname;
    req.query = Object.fromEntries(
      [...new Set(url.searchParams.keys())].map((k) => {
        const values = url.searchParams.getAll(k);
        return [k, values.length > 1 ? values : values[0]];
      }),
    );
    decorate(res);
    router(req, res, (err) => {
      if (err) {
        res.status(500).json({ error: { code: 'internal', message: 'Internal error' } });
      } else if (req.allowed) {
        res.set('Allow', [...new Set(req.allowed)].join(', '));
        res.status(405).json({ error: { code: 'method_not_allowed', message: `${req.method} not allowed` } });
      } else {
        res.status(404).json({ error: { code: 'not_found', message: `No route for ${req.path}` } });
      }
    });
  };
  Object.assign(app, router);
  app.use = router.use;
  for (const m of ['get', 'post', 'put', 'patch', 'delete']) app[m] = router[m];
  app.listen = (...args) => http.createServer(app).listen(...args);
  return app;
}

express.Router = makeRouter;

// Parses JSON bodies into req.body (like express.json()).
express.json = () => (req, res, next) => {
  if (!['POST', 'PUT', 'PATCH'].includes(req.method)) return next();
  const chunks = [];
  req.on('data', (c) => chunks.push(c));
  req.on('end', () => {
    const text = Buffer.concat(chunks).toString('utf8');
    if (!text) {
      req.body = {};
      return next();
    }
    try {
      req.body = JSON.parse(text);
      next();
    } catch {
      const err = new Error('Request body must be valid JSON');
      err.status = 400;
      err.code = 'invalid_json';
      next(err);
    }
  });
};
