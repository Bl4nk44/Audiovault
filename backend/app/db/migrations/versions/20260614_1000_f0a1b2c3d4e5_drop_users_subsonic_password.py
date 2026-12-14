"""drop unused users.subsonic_password (unsalted MD5 of the password)

Revision ID: f0a1b2c3d4e5
Revises: e9f0a1b2c3d4
Create Date: 2026-12-14 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f0a1b2c3d4e5"
down_revision: str | None = "e9f0a1b2c3d4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Column was write-only (never read); Subsonic auth uses subsonic_auth_tokens / hashed_password.
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_column("subsonic_password")


def downgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(sa.Column("subsonic_password", sa.String(length=100), nullable=True))
