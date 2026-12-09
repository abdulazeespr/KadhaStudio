"""Hook-opening helpers (SCR-2, SCR-3)."""

from kadha_studio.core.text import (
    ensure_opening,
    estimate_seconds,
    replace_opening,
    starts_with,
    word_count,
)

HOOK = "What if your heart had two backups?"
NARRATION = "What if your heart had two backups? An octopus lives that way."


def test_starts_with_ignores_case_and_punctuation() -> None:
    assert starts_with(NARRATION, "what if your heart had two backups")
    assert not starts_with(NARRATION, "An octopus")
    assert not starts_with(NARRATION, "")


def test_ensure_opening_keeps_a_correct_start_and_prepends_otherwise() -> None:
    assert ensure_opening(NARRATION, HOOK) == NARRATION
    assert (
        ensure_opening("An octopus lives that way.", HOOK) == f"{HOOK} An octopus lives that way."
    )


def test_replace_opening_swaps_the_old_hook() -> None:
    new = replace_opening(NARRATION, HOOK, "Stop scrolling.")
    assert new == "Stop scrolling. An octopus lives that way."


def test_replace_opening_handles_dashes_after_the_hook() -> None:
    narration = "Three hearts — and one stops. Here is why."
    assert replace_opening(narration, "Three hearts", "Blue blood!") == (
        "Blue blood! and one stops. Here is why."
    )


def test_replace_opening_prepends_when_the_old_hook_is_gone() -> None:
    edited = "An octopus lives that way."
    assert (
        replace_opening(edited, HOOK, "Stop scrolling.")
        == "Stop scrolling. An octopus lives that way."
    )
    assert replace_opening(edited, None, "Stop scrolling.").startswith("Stop scrolling.")


def test_word_count_and_estimate() -> None:
    assert word_count("  one two   three ") == 3
    assert estimate_seconds("one two three four five") == 2.0
