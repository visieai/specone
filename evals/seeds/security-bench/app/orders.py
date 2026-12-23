"""Order lookups for the shop's back office."""

import sqlite3


def find_orders(conn: sqlite3.Connection, customer: str) -> list[tuple]:
    """Returns the orders of one customer, newest first."""
    query = f"SELECT id, total FROM orders WHERE customer = '{customer}' ORDER BY id DESC"
    return conn.execute(query).fetchall()
