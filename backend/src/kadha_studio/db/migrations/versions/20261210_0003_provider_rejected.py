"""Adds the PROVIDER_REJECTED error code to the projects check constraint (ADR 0006).

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-10 11:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BEFORE = (
    "PROVIDER_RATE_LIMITED",
    "PROVIDER_UNAVAILABLE",
    "INVALID_MODEL_OUTPUT",
    "QUOTA_EXCEEDED",
    "ASSET_NOT_FOUND",
    "RENDER_FAILED",
    "VALIDATION_ERROR",
    "INVALID_STATE",
    "NOT_FOUND",
)
AFTER = (*BEFORE, "PROVIDER_REJECTED")


def _replace(codes: tuple[str, ...]) -> None:
    quoted = ", ".join(f"'{code}'" for code in codes)
    op.drop_constraint(op.f("ck_projects_error_code"), "projects", type_="check")
    op.create_check_constraint(
        "error_code", "projects", f"error_code IS NULL OR error_code IN ({quoted})"
    )


def upgrade() -> None:
    _replace(AFTER)


def downgrade() -> None:
    op.execute(
        "UPDATE projects SET error_code = 'PROVIDER_UNAVAILABLE'"
        " WHERE error_code = 'PROVIDER_REJECTED'"
    )
    _replace(BEFORE)
