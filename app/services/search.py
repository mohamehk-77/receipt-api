"""Shared helpers for LIKE-based text search."""


def escape_like(value: str) -> str:
    """Escape SQL LIKE wildcards so a search term is matched literally."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
