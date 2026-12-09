"""Pure text helpers for hooks and narration (SCR-1, SCR-2, SCR-3)."""

import re
import string

# PRD 13.2: speaking-rate estimate for `est_duration_s`, English.
WORDS_PER_SECOND = 2.5

_WORD = re.compile(r"\w+", re.UNICODE)
# Punctuation and spaces left between a removed hook and the rest (incl. en and em dashes).
_SEPARATORS = string.whitespace + ".,;:!?-" + chr(0x2013) + chr(0x2014)


def word_count(text: str) -> int:
    return len(text.split())


def _words(text: str) -> list[str]:
    return [w.casefold() for w in _WORD.findall(text)]


def starts_with(text: str, prefix: str) -> bool:
    """True when `text` begins with the words of `prefix`, ignoring case and punctuation."""
    head = _words(prefix)
    return bool(head) and _words(text)[: len(head)] == head


def _strip_opening(text: str, prefix: str) -> str:
    """`text` without its first `len(words(prefix))` words. Caller checks `starts_with`."""
    remaining = len(_words(prefix))
    for match in _WORD.finditer(text):
        remaining -= 1
        if remaining == 0:
            return text[match.end() :].lstrip(_SEPARATORS)
    return ""


def ensure_opening(narration: str, hook: str) -> str:
    """Scene 0 narration that begins with `hook` (SCR-3). Prepends the hook if missing."""
    if starts_with(narration, hook):
        return narration
    return f"{hook.strip()} {narration.strip()}".strip()


def replace_opening(narration: str, old_hook: str | None, new_hook: str) -> str:
    """Swap the hook at the start of scene 0 narration for `new_hook` (SCR-2).

    When the narration does not begin with `old_hook` (the user rewrote it), the new hook is
    put in front of the whole narration.
    """
    if old_hook and starts_with(narration, old_hook):
        rest = _strip_opening(narration, old_hook)
        return f"{new_hook.strip()} {rest}".strip()
    return ensure_opening(narration, new_hook)


def estimate_seconds(text: str) -> float:
    return round(word_count(text) / WORDS_PER_SECOND, 1)
