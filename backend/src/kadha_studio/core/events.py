"""Inngest event names per pipeline step (PRD section 9.2)."""

from kadha_studio.core.domain import StepName

STEP_EVENTS: dict[StepName, str] = {
    StepName.RESEARCH: "project/research.requested",
    StepName.SCRIPT: "project/script.requested",
    StepName.VOICEOVER: "project/voiceover.requested",
    StepName.ASSETS: "project/assets.requested",
    StepName.RENDER: "project/render.requested",
}
