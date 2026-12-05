import express from '../lib/mini-express.js';
import { conflict, notFound } from '../lib/errors.js';

const DATE = /^\d{4}-\d{2}-\d{2}$/;

// Two bookings of a room overlap when their date ranges share a night.
function overlaps(a, b) {
  return a.start <= b.end && b.start <= a.end;
}

export function bookingsRouter(store, clock) {
  const router = express.Router();

  router.get('/', (req, res) => {
    res.json(store.listBookings());
  });

  router.post('/', (req, res) => {
    const { roomId, guest, start, end } = req.body ?? {};
    if (!Number.isInteger(roomId)) {
      return res.status(400).json({ error: 'roomId is required' });
    }
    if (typeof guest !== 'string' || !guest.trim()) {
      return res.status(400).json({ error: 'guest is required' });
    }
    if (!DATE.test(start ?? '') || !DATE.test(end ?? '') || start >= end) {
      return res.status(400).json({ error: 'start and end must be dates, start before end' });
    }
    if (!store.getRoom(roomId)) throw notFound('room', roomId);
    const clash = store
      .bookingsForRoom(roomId)
      .find((b) => b.status !== 'cancelled' && overlaps(b, { start, end }));
    if (clash) throw conflict(`room ${roomId} is booked from ${clash.start} to ${clash.end}`);
    const booking = store.addBooking({
      roomId,
      guest: guest.trim(),
      start,
      end,
      createdAt: clock().toISOString(),
      status: 'confirmed',
      cancelledAt: null,
    });
    res.status(201).json(booking);
  });

  router.get('/:id', (req, res) => {
    const booking = store.getBooking(Number(req.params.id));
    if (!booking) throw notFound('booking', req.params.id);
    res.json(booking);
  });

  router.post('/:id/cancel', (req, res) => {
    const booking = store.getBooking(Number(req.params.id));
    if (!booking) throw notFound('booking', req.params.id);
    if (booking.status === 'cancelled') throw conflict(`booking ${booking.id} is already cancelled`);
    res.json(store.cancelBooking(booking.id, clock().toISOString()));
  });

  return router;
}
