import express from './lib/mini-express.js';
import { errorHandler } from './lib/errors.js';
import { bookingsRouter } from './routes/bookings.js';
import { roomsRouter } from './routes/rooms.js';
import { createStore } from './store.js';

// createApp({ clock }) returns an Express-style app; app.listen() starts it.
export function createApp({ clock = () => new Date(), store = createStore() } = {}) {
  const app = express();
  app.use(express.json());
  app.get('/health', (req, res) => res.json({ status: 'ok' }));
  app.use('/rooms', roomsRouter(store));
  app.use('/bookings', bookingsRouter(store, clock));
  app.use(errorHandler);
  return app;
}
