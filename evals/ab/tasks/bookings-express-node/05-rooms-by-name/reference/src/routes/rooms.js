import express from '../lib/mini-express.js';
import { notFound } from '../lib/errors.js';
import { requireInt, requireString } from '../lib/validate.js';

export function roomsRouter(store) {
  const router = express.Router();

  router.get('/', (req, res) => {
    const byName = (a, b) => a.name.localeCompare(b.name, 'en', { sensitivity: 'base' }) || a.id - b.id;
    res.json(store.listRooms().sort(byName));
  });

  router.post('/', (req, res) => {
    const name = requireString(req.body, 'name', { max: 50 });
    const capacity = requireInt(req.body, 'capacity', { min: 1, max: 50 });
    res.status(201).json(store.addRoom({ name, capacity }));
  });

  router.get('/:id', (req, res) => {
    const room = store.getRoom(Number(req.params.id));
    if (!room) throw notFound('room', req.params.id);
    res.json(room);
  });

  return router;
}
