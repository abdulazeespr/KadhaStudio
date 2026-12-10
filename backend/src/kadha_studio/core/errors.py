"""Error codes (PRD section 9.4) and the single domain exception type."""

from enum import StrEnum
from typing import Any


class ErrorCode(StrEnum):
    PROVIDER_RATE_LIMITED = "PROVIDER_RATE_LIMITED"
    PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"
    INVALID_MODEL_OUTPUT = "INVALID_MODEL_OUTPUT"
    QUOTA_EXCEEDED = "QUOTA_EXCEEDED"
    ASSET_NOT_FOUND = "ASSET_NOT_FOUND"
    RENDER_FAILED = "RENDER_FAILED"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    # Added by ADR 0001.
    INVALID_STATE = "INVALID_STATE"
    NOT_FOUND = "NOT_FOUND"
    # Added by ADR 0006: the provider refused the request (bad key, plan, input). Not retried.
    PROVIDER_REJECTED = "PROVIDER_REJECTED"


RETRYABLE_CODES: frozenset[ErrorCode] = frozenset(
    {
        ErrorCode.PROVIDER_RATE_LIMITED,
        ErrorCode.PROVIDER_UNAVAILABLE,
        ErrorCode.RENDER_FAILED,
    }
)


class KadhaError(Exception):
    """A failure with a stable code. Adapters translate vendor errors into this."""

    def __init__(
        self,
        code: ErrorCode,
        message: str,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details: dict[str, Any] = details or {}

    @property
    def retryable(self) -> bool:
        return self.code in RETRYABLE_CODES

    def __repr__(self) -> str:
        return f"KadhaError({self.code.value!r}, {self.message!r})"
