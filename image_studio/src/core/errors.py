"""Shared processing errors."""


class CancelledError(RuntimeError):
    """Raised when the user cancels a long-running job mid-image."""
