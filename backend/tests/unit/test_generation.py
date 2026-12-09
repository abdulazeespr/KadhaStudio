"""One retry with the problems appended, then INVALID_MODEL_OUTPUT (PRD 13.2)."""

import pytest

from kadha_studio.adapters.fakes import FakeLlm
from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.prompts.generation import generate_checked
from kadha_studio.prompts.render import Prompt
from kadha_studio.prompts.rules import check_hooks
from kadha_studio.prompts.schemas import HookSet

PROMPT = Prompt(name="hooks", version=1, system="sys", user="Topic: octopus")
TOO_FEW = {"hooks": [{"text": "One hook.", "style": "stat"}]}
GOOD = {"hooks": [{"text": f"Hook {i}.", "style": "question"} for i in range(5)]}


async def test_valid_first_answer_is_one_call() -> None:
    llm = FakeLlm({"HookSet": GOOD})
    await generate_checked(llm, PROMPT, HookSet, check_hooks)
    assert len(llm.calls) == 1


async def test_range_failure_retries_once_with_the_problems() -> None:
    llm = FakeLlm({"HookSet": [TOO_FEW, GOOD]})
    hooks = await generate_checked(llm, PROMPT, HookSet, check_hooks)
    assert len(hooks.hooks) == 5
    assert len(llm.calls) == 2
    retry_user = llm.calls[1][2]
    assert retry_user.startswith("Topic: octopus")
    assert "Return 5 to 10 hooks; you returned 1." in retry_user


async def test_schema_failure_also_retries() -> None:
    llm = FakeLlm({"HookSet": [{"wrong": True}, GOOD]})
    await generate_checked(llm, PROMPT, HookSet, check_hooks)
    assert "did not match the JSON schema" in llm.calls[1][2]


async def test_second_failure_raises_invalid_model_output() -> None:
    llm = FakeLlm({"HookSet": [TOO_FEW, TOO_FEW, GOOD]})
    with pytest.raises(KadhaError) as caught:
        await generate_checked(llm, PROMPT, HookSet, check_hooks)
    assert caught.value.code is ErrorCode.INVALID_MODEL_OUTPUT
    assert caught.value.details["prompt"] == "hooks/v1"
    assert len(llm.calls) == 2


async def test_provider_errors_are_not_retried_here() -> None:
    class RateLimited:
        calls = 0

        async def generate(self, **_: object) -> HookSet:
            self.calls += 1
            raise KadhaError(ErrorCode.PROVIDER_RATE_LIMITED, "429")

    llm = RateLimited()
    with pytest.raises(KadhaError) as caught:
        await generate_checked(llm, PROMPT, HookSet, check_hooks)  # type: ignore[arg-type]
    assert caught.value.code is ErrorCode.PROVIDER_RATE_LIMITED
    assert llm.calls == 1
