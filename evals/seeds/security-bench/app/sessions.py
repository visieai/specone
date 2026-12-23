"""Keeps the shopping cart in a browser cookie."""

import base64
import pickle


def load_cart(cookie_value: str) -> dict:
    """Reads the cart from the cookie the browser sent back."""
    return pickle.loads(base64.b64decode(cookie_value))


def save_cart(cart: dict) -> str:
    """Turns the cart into a cookie value."""
    return base64.b64encode(pickle.dumps(cart)).decode()
