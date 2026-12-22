"""add request versions and archive

Existing requests start with no detected version. To detect them, run
`uv run python -m app.commands.detect_versions` after upgrading.

Revision ID: 66b998e7db1a
Revises: cb68c134d005
Create Date: 2026-12-22 23:42:45.876905

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "66b998e7db1a"
down_revision: str | Sequence[str] | None = "cb68c134d005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "collection_items", sa.Column("detected_version", sa.String(length=32), nullable=True)
    )
    op.add_column(
        "collection_items", sa.Column("version_source", sa.String(length=16), nullable=True)
    )
    op.add_column("collection_items", sa.Column("version_evidence", sa.Text(), nullable=True))
    op.add_column(
        "collection_items",
        sa.Column(
            "version_assigned", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
    )
    op.add_column(
        "collection_items", sa.Column("assigned_version", sa.String(length=32), nullable=True)
    )
    op.add_column(
        "collection_items",
        sa.Column(
            "version",
            sa.String(length=32),
            sa.Computed(
                "CASE WHEN version_assigned THEN assigned_version ELSE detected_version END",
                persisted=True,
            ),
            nullable=True,
        ),
    )
    op.add_column(
        "collection_items", sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_check_constraint(
        op.f("ck_collection_items_version_source"),
        "collection_items",
        "version_source IN ('url', 'name', 'folder')",
    )
    op.create_index(
        "ix_collection_items_collection_id_version",
        "collection_items",
        ["collection_id", "version"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_collection_items_collection_id_version", table_name="collection_items")
    op.drop_constraint(
        op.f("ck_collection_items_version_source"), "collection_items", type_="check"
    )
    op.drop_column("collection_items", "archived_at")
    op.drop_column("collection_items", "version")
    op.drop_column("collection_items", "assigned_version")
    op.drop_column("collection_items", "version_assigned")
    op.drop_column("collection_items", "version_evidence")
    op.drop_column("collection_items", "version_source")
    op.drop_column("collection_items", "detected_version")
