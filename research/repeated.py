"""After a change of the library: is a stored result still that of the code?

The studies store the digests of the files they rest on, and ``check`` fails when one of them has changed. If only files of
the library changed, ``confirm`` calculates a part of the study again. When the numbers are the same it stores the new digests and
says which part was repeated. A change of the declaration, the data or the code of the study itself needs a new run.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

#: Relative difference of two numbers that count as the same: the stored ones are rounded.
SAME = 1e-4


def changed_files(stored: Mapping[str, str], now: Mapping[str, str]) -> list[str]:
    """Files that changed since the calculation; refuses with the reason if one of them does not belong to the library."""
    changed = [name for name, value in now.items() if stored[name] != value]
    own = [name for name in changed if not name.startswith("src/")]
    if own:
        raise SystemExit(f"{', '.join(own)} changed: calculate the study again.")
    return changed


def largest_change(before: Any, after: Any, place: str = "") -> tuple[float, str]:
    """Largest relative difference of two results of the same form, and where it is."""
    if isinstance(before, Mapping):
        pairs: Sequence[tuple[Any, Any, str]] = [(before[key], after[key], f"{place}/{key}") for key in before]
    elif isinstance(before, list | tuple):
        if len(before) != len(after):
            return float("inf"), place
        pairs = [(one, two, f"{place}/{k}") for k, (one, two) in enumerate(zip(before, after, strict=True))]
    elif isinstance(before, float) or isinstance(after, float):
        size = max(abs(before), abs(after))
        return (abs(before - after) / size if size else 0.0), place
    else:
        return (0.0 if before == after else float("inf")), place
    return max((largest_change(*pair) for pair in pairs), default=(0.0, place))


def confirmed(stored: dict[str, Any], digests: Mapping[str, str], part: str, before: Any, after: Any) -> dict[str, Any]:
    """The stored result with the digests of the present code, if the repeated part gives the same numbers."""
    changed = changed_files(stored["digests"], digests)
    difference, place = largest_change(before, after)
    if not difference <= SAME:
        raise SystemExit(f"{place} changed by {difference:.1e}: calculate the study again.")
    print(f"{part}: largest change {difference:.1e}. Confirmed after a change of {', '.join(changed) or 'nothing'}.")
    return {**stored, "digests": dict(digests), "confirmed": {"part": part, "largest_change": float(f"{difference:.1e}"), "changed": changed}}
