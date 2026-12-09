"""One LLM call with code checks and a single retry (PRD 13.2)."""

from collections.abc import Callable

from pydantic import BaseModel

from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.ports import LlmProvider
from kadha_studio.prompts.render import Prompt

type Check[T: BaseModel] = Callable[[T], list[str]]


def retry_message(user: str, problems: list[str]) -> str:
    lines = "\n".join(f"- {p}" for p in problems)
    return (
        f"{user}\n\nYour previous answer was rejected:\n{lines}\n"
        "Return a corrected answer that fixes every point."
    )


async def generate_checked[T: BaseModel](
    llm: LlmProvider,
    prompt: Prompt,
    schema: type[T],
    check: Check[T] | None = None,
    *,
    temperature: float = 0.7,
) -> T:
    """Call the model; on a schema or range failure retry once with the problems appended.

    A second failure raises `INVALID_MODEL_OUTPUT` with the problems in `details`.
    """
    user = prompt.user
    problems: list[str] = []
    for _ in range(2):
        try:
            output = await llm.generate(
                system=prompt.system, user=user, schema=schema, temperature=temperature
            )
        except KadhaError as exc:
            if exc.code is not ErrorCode.INVALID_MODEL_OUTPUT:
                raise
            problems = [f"The answer did not match the JSON schema: {exc.message}"]
        else:
            problems = check(output) if check else []
            if not problems:
                return output
        user = retry_message(prompt.user, problems)
    raise KadhaError(
        ErrorCode.INVALID_MODEL_OUTPUT,
        f"{schema.__name__} from prompt {prompt.ref} failed validation twice",
        details={"prompt": prompt.ref, "problems": problems},
    )
