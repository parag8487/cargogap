"""let a rejected file be filed again

Revision ID: 0003
Revises: 0002
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("uq_document_versions_case_id_sha256", "document_versions")
    op.create_index(
        "uq_document_versions_live_file",
        "document_versions",
        ["case_id", "sha256"],
        unique=True,
        postgresql_where=sa.text("status <> 'rejected'"),
    )


def downgrade() -> None:
    op.drop_index("uq_document_versions_live_file", table_name="document_versions")
    op.create_unique_constraint(
        "uq_document_versions_case_id_sha256", "document_versions", ["case_id", "sha256"]
    )
