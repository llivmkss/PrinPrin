"""create restaurant schema

Revision ID: 009327e6b016
Revises:
Create Date: 2026-11-08 23:02:15.656717+00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "009327e6b016"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "admins",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("login", sa.String(length=50), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_admins")),
        sa.UniqueConstraint("login", name=op.f("uq_admins_login")),
    )
    op.create_table(
        "features",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_features")),
        sa.UniqueConstraint("name", name=op.f("uq_features_name")),
    )
    op.create_table(
        "tables",
        sa.Column("number", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.Column("zone", sa.String(length=50), nullable=False),
        sa.Column("is_available", sa.Boolean(), nullable=False),
        sa.CheckConstraint("capacity > 0", name=op.f("ck_tables_capacity_positive")),
        sa.CheckConstraint("number > 0", name=op.f("ck_tables_number_positive")),
        sa.PrimaryKeyConstraint("number", name=op.f("pk_tables")),
    )
    op.create_table(
        "bookings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("table_number", sa.Integer(), nullable=False),
        sa.Column("guests", sa.Integer(), nullable=False),
        sa.Column("start", sa.DateTime(), nullable=False),
        sa.Column("customer_name", sa.String(length=50), nullable=False),
        sa.Column("customer_phone", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.CheckConstraint(
            "status IN ('active', 'cancelled')", name=op.f("ck_bookings_status_valid")
        ),
        sa.CheckConstraint("guests > 0", name=op.f("ck_bookings_guests_positive")),
        sa.ForeignKeyConstraint(
            ["table_number"],
            ["tables.number"],
            name=op.f("fk_bookings_table_number_tables"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_bookings")),
    )
    op.create_index(
        op.f("ix_bookings_table_number"), "bookings", ["table_number"], unique=False
    )
    op.create_table(
        "table_features",
        sa.Column("table_number", sa.Integer(), nullable=False),
        sa.Column("feature_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["feature_id"],
            ["features.id"],
            name=op.f("fk_table_features_feature_id_features"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["table_number"],
            ["tables.number"],
            name=op.f("fk_table_features_table_number_tables"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "table_number", "feature_id", name=op.f("pk_table_features")
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("table_features")
    op.drop_index(op.f("ix_bookings_table_number"), table_name="bookings")
    op.drop_table("bookings")
    op.drop_table("tables")
    op.drop_table("features")
    op.drop_table("admins")
