"""create users table and seed default user

Revision ID: 288990ef20c0
Revises:
Create Date: 2026-12-22 21:35:36.269659

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "288990ef20c0"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Copied rather than imported: a migration must not change when app code changes later.
DEFAULT_USER_EMAIL = "default@collectiq.local"
DEFAULT_USER_NAME = "Default User"


def upgrade() -> None:
    users = op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("display_name", sa.String(length=200), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
    )
    op.bulk_insert(users, [{"email": DEFAULT_USER_EMAIL, "display_name": DEFAULT_USER_NAME}])


def downgrade() -> None:
    op.drop_table("users")
