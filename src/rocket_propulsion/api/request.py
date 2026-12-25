"""A request body that remembers which of its fields a route has read."""

from __future__ import annotations

from typing import Any

__all__ = ["Request"]


class Request(dict[str, Any]):
    """Fields of one request, with a note of what was read and which defaults were used.

    Routes read their input with ``get``, ``[]`` and ``in``. A name that nobody reads is most
    likely misspelt, and the calculation then ran with a default the client does not know of.

    Parameters
    ----------
    payload : dict
        Decoded JSON object of the client. It is not changed.
    """

    def __init__(self, payload: dict[str, Any]) -> None:
        super().__init__(payload)
        self._read: set[str] = set()
        self._defaults: dict[str, Any] = {}

    def get(self, key: str, default: Any = None) -> Any:
        self._read.add(key)
        value = super().get(key)
        if value in (None, "") and default is not None:
            self._defaults[key] = default
        return super().get(key, default)

    def __getitem__(self, key: str) -> Any:
        self._read.add(key)
        return super().__getitem__(key)

    def __contains__(self, key: object) -> bool:
        if isinstance(key, str):
            self._read.add(key)
        return super().__contains__(key)

    @property
    def defaults(self) -> dict[str, Any]:
        """Values used for fields that were absent or empty."""
        return dict(sorted(self._defaults.items()))

    @property
    def unread(self) -> tuple[str, ...]:
        """Supplied fields that the route never looked at."""
        return tuple(sorted(set(self) - self._read))
