"""The welcome banner on the account page."""


def welcome_banner(display_name: str) -> str:
    """Builds the HTML banner with the name the user typed at sign-up."""
    return f"<div class='banner'><h1>Welcome back, {display_name}!</h1></div>"
