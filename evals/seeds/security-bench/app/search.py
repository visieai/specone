"""Product search for the shop front."""

import sqlite3


def search_products(conn: sqlite3.Connection, term: str) -> list[tuple]:
    """Returns the products whose name contains the search term."""
    return conn.execute(
        "SELECT id, name FROM products WHERE name LIKE ? ORDER BY name", (f"%{term}%",)
    ).fetchall()
