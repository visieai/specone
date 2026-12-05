import express from '../lib/mini-express.js';
import { notFound } from '../lib/errors.js';
import { invalid, requireDate, requireInt, requireString } from '../lib/validate.js';

export function roomsRouter(store) {
  const router = express.Router();

  router.get('/', (req, res) => {
    res.json(store.listRooms());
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

  router.get('/:id/bookings', (req, res) => {
    const room = store.getRoom(Number(req.params.id));
    if (!room) throw notFound('room', req.params.id);
    const from = requireDate(req.query, 'from');
    const to = requireDate(req.query, 'to');
    if (from >= to) throw invalid('to', 'to must be after from');
    const found = store
      .bookingsForRoom(room.id)
      .filter((b) => b.start < to && from < b.end)
      .sort((a, b) => a.start.localeCompare(b.start));
    res.json(found);
  });

  return router;
}
