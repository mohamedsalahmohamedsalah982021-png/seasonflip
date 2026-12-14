"""A unified diff between a profile as it is and as it would be."""

from __future__ import annotations

import difflib

__all__ = ["unified_diff"]


def unified_diff(
    before: str,
    after: str,
    *,
    from_label: str,
    to_label: str,
    context: int = 3,
) -> str:
    """Render a unified diff, or an empty string when nothing changed."""
    if before == after:
        return ""
    lines = difflib.unified_diff(
        before.splitlines(keepends=True),
        after.splitlines(keepends=True),
        fromfile=from_label,
        tofile=to_label,
        n=context,
        lineterm="\n",
    )
    return "".join(line if line.endswith("\n") else line + "\n" for line in lines)
