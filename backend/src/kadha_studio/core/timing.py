"""Scene timing for the render (PRD section 14)."""

SCENE_PADDING_S = 0.25
MIN_SCENE_S = 2.0


def scene_duration(voice_duration_s: float) -> float:
    """`duration_i = max(voiceover_i.duration_s + 0.25, 2.0)`."""
    return round(max(voice_duration_s + SCENE_PADDING_S, MIN_SCENE_S), 3)
