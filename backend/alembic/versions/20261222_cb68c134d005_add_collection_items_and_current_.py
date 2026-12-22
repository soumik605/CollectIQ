"""add collection items and current collection json

Collections imported before this revision get their own JSON copied from the original, but no
items: import them again to browse their requests.

Revision ID: cb68c134d005
Revises: fff3fc2e102e
Create Date: 2026-12-22 22:54:03.181765

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "cb68c134d005"
down_revision: str | Sequence[str] | None = "fff3fc2e102e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "collection_items",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("collection_id", sa.Uuid(), nullable=False),
        sa.Column("parent_id", sa.Uuid(), nullable=True),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("postman_id", sa.Text(), nullable=True),
        sa.Column("source_path", sa.Text(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("method", sa.Text(), nullable=True),
        sa.Column("url", sa.Text(), nullable=True),
        sa.Column("path", sa.Text(), nullable=True),
        sa.Column("raw", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(kind = 'request') = (method IS NOT NULL)",
            name=op.f("ck_collection_items_method_on_requests"),
        ),
        sa.CheckConstraint("kind IN ('folder', 'request')", name=op.f("ck_collection_items_kind")),
        sa.ForeignKeyConstraint(
            ["collection_id"],
            ["collections.id"],
            name=op.f("fk_collection_items_collection_id_collections"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["collection_items.id"],
            name=op.f("fk_collection_items_parent_id_collection_items"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_collection_items")),
    )
    op.create_index(
        op.f("ix_collection_items_collection_id"),
        "collection_items",
        ["collection_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_collection_items_parent_id"), "collection_items", ["parent_id"], unique=False
    )
    op.add_column("collections", sa.Column("description", sa.Text(), nullable=True))
    op.add_column(
        "collections", sa.Column("raw", postgresql.JSONB(astext_type=sa.Text()), nullable=True)
    )
    op.execute(
        """
        UPDATE collections SET
            raw = original_json - 'item',
            description = CASE jsonb_typeof(original_json -> 'info' -> 'description')
                WHEN 'string' THEN original_json -> 'info' ->> 'description'
                WHEN 'object' THEN original_json -> 'info' -> 'description' ->> 'content'
            END
        """
    )
    op.alter_column("collections", "raw", nullable=False)

    # The imported original must stay exactly as it was. "UPDATE OF original_json" only fires
    # when an UPDATE sets that column, so ordinary updates pay nothing for this check.
    op.execute(
        """
        CREATE FUNCTION reject_original_json_change() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'collections.original_json is the imported original and cannot change';
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        """
        CREATE TRIGGER original_json_is_read_only
        BEFORE UPDATE OF original_json ON collections
        FOR EACH ROW EXECUTE FUNCTION reject_original_json_change()
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER original_json_is_read_only ON collections")
    op.execute("DROP FUNCTION reject_original_json_change()")
    op.drop_column("collections", "raw")
    op.drop_column("collections", "description")
    op.drop_index(op.f("ix_collection_items_parent_id"), table_name="collection_items")
    op.drop_index(op.f("ix_collection_items_collection_id"), table_name="collection_items")
    op.drop_table("collection_items")
