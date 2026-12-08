""" "Related to my role" matching, used to list relevant jobs first.

The role profile is a list of keywords from settings (JOBRADAR_ROLE_KEYWORDS). A job is
relevant when a keyword appears as a whole word in its title (strong signal) or, failing
that, in its description (weak signal). The same rule exists twice on purpose:

- `postgres_pattern`  -> used inside SQL `ORDER BY`, so relevance ordering works with
  pagination over the whole result set;
- `RoleMatcher`       -> used in Python for the `role_match` flag on API responses.
"""

import re
from collections.abc import Sequence

# Whole-word boundaries that also work for keywords such as "c++" or "c#".
_BOUNDARY_BEFORE = r"(^|[^[:alnum:]])"
_BOUNDARY_AFTER = r"($|[^[:alnum:]])"


def postgres_pattern(keywords: Sequence[str]) -> str | None:
    """POSIX regex for `column ~* pattern`; None when there are no keywords."""
    cleaned = [k.strip() for k in keywords if k.strip()]
    if not cleaned:
        return None
    alternation = "|".join(re.escape(k) for k in cleaned)
    return f"{_BOUNDARY_BEFORE}({alternation}){_BOUNDARY_AFTER}"


class RoleMatcher:
    def __init__(self, keywords: Sequence[str]) -> None:
        cleaned = [k.strip() for k in keywords if k.strip()]
        self._regex = (
            re.compile(
                r"(?<![A-Za-z0-9])(?:"
                + "|".join(re.escape(k) for k in cleaned)
                + r")(?![A-Za-z0-9])",
                re.IGNORECASE,
            )
            if cleaned
            else None
        )

    def score(self, title: str, description: str = "") -> int:
        """2 = keyword in the title, 1 = only in the description, 0 = unrelated."""
        if self._regex is None:
            return 0
        if self._regex.search(title):
            return 2
        return 1 if self._regex.search(description) else 0

    def matches(self, title: str) -> bool:
        """The `role_match` flag: only a keyword in the *title* counts. A passing mention in a
        long description (an actuary "using Python") is ordered slightly higher but not flagged."""
        return self.score(title) == 2
