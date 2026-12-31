"""Index scans by user and creation time for the quota and diary queries

Revision ID: 8c1f4e2a7d90
Revises: 17df90c3c52b
Create Date: 2026-12-31
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "8c1f4e2a7d90"
down_revision: Union[str, None] = "17df90c3c52b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "ix_scans_user_id_created_at", "scans", ["user_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_scans_user_id_created_at", table_name="scans")
