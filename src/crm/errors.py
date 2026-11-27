"""Errors a user can cause (unknown id, duplicate name, bad date)."""


class UserError(ValueError):
    """Raised with a message meant to be printed as-is."""
