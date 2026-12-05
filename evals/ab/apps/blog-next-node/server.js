import { createServer } from './lib/next-mini.js';

const port = Number(process.env.PORT ?? 3000);
(await createServer()).listen(port, () => console.log(`blog on http://localhost:${port}`));
