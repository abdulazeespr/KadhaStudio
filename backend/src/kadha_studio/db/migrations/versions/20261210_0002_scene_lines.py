"""Scene narration becomes lines; one voiceover per line (ADR 0005 §4, spec W5 3.1).

Every existing scene becomes one narrator line. The downgrade joins the lines back.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-10 09:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "scenes", sa.Column("lines", postgresql.JSONB(astext_type=sa.Text()), nullable=True)
    )
    op.execute(
        "UPDATE scenes SET lines ="
        " jsonb_build_array(jsonb_build_object('speaker', 'narrator', 'text', narration))"
    )
    op.alter_column("scenes", "lines", nullable=False)
    op.drop_column("scenes", "narration")

    op.add_column(
        "voiceovers",
        sa.Column("line_index", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "voiceovers",
        sa.Column("speaker", sa.String(length=64), nullable=False, server_default="narrator"),
    )
    op.alter_column("voiceovers", "line_index", server_default=None)
    op.alter_column("voiceovers", "speaker", server_default=None)


def downgrade() -> None:
    op.drop_column("voiceovers", "speaker")
    op.drop_column("voiceovers", "line_index")

    op.add_column("scenes", sa.Column("narration", sa.String(length=600), nullable=True))
    op.execute(
        "UPDATE scenes SET narration = ("
        " SELECT string_agg(line->>'text', ' ' ORDER BY ordinality)"
        " FROM jsonb_array_elements(lines) WITH ORDINALITY AS t(line, ordinality))"
    )
    op.alter_column("scenes", "narration", nullable=False)
    op.drop_column("scenes", "lines")
