"""Employers and title words you chose to hide from My hunt (they go to the filtered-out group)."""

import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Mutes:
    employer_ids: frozenset[int] = frozenset()
    words: tuple[str, ...] = field(default_factory=tuple)

    def reason(self, employer_id: int, title: str) -> str | None:
        if employer_id in self.employer_ids:
            return "Muted employer"
        for word in self.words:
            if re.search(rf"(?i)\b{re.escape(word)}\b", title):
                return f"Muted title word \u201c{word}\u201d"
        return None
