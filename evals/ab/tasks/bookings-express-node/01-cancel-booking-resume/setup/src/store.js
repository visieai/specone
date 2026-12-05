// In-memory data. Only this module changes rooms and bookings.
export function createStore() {
  const rooms = new Map();
  const bookings = new Map();
  let nextRoom = 1;
  let nextBooking = 1;
  return {
    addRoom(fields) {
      const room = { id: nextRoom++, ...fields };
      rooms.set(room.id, room);
      return room;
    },
    listRooms: () => [...rooms.values()],
    getRoom: (id) => rooms.get(id),
    addBooking(fields) {
      const booking = { id: nextBooking++, ...fields };
      bookings.set(booking.id, booking);
      return booking;
    },
    listBookings: () => [...bookings.values()],
    getBooking: (id) => bookings.get(id),
    cancelBooking(id, at) {
      const booking = bookings.get(id);
      booking.status = 'cancelled';
      booking.cancelledAt = at;
      return booking;
    },
    bookingsForRoom: (roomId) => [...bookings.values()].filter((b) => b.roomId === roomId),
  };
}
