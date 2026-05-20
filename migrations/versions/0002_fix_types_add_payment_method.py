"""Fix user_id/guest_id types and add payment_method to checkout_sessions

Revision ID: 0002_fix_types_add_payment_method
Revises: 0001_initial_schema
Create Date: 2026-05-19

Cambios:
  - carts.user_id: UUID → Text  (userId de Equipo 1 es string, ej. "usr_12345abc")
  - carts.guest_id: UUID → Text
  - orders.user_id: UUID → Text
  - orders.guest_id: UUID → Text
  - checkout_sessions.payment_method: nueva columna Text nullable
    (se llena en POST /api/checkout/{id}/confirm, se reenvía a Equipo 4)
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "0002_fix_user_types"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # carts: user_id y guest_id → Text
    op.alter_column(
        "carts", "user_id",
        existing_type=UUID(as_uuid=True),
        type_=sa.Text(),
        postgresql_using="user_id::text",
        existing_nullable=True,
    )
    op.alter_column(
        "carts", "guest_id",
        existing_type=UUID(as_uuid=True),
        type_=sa.Text(),
        postgresql_using="guest_id::text",
        existing_nullable=True,
    )

    # orders: user_id y guest_id → Text
    op.alter_column(
        "orders", "user_id",
        existing_type=UUID(as_uuid=True),
        type_=sa.Text(),
        postgresql_using="user_id::text",
        existing_nullable=True,
    )
    op.alter_column(
        "orders", "guest_id",
        existing_type=UUID(as_uuid=True),
        type_=sa.Text(),
        postgresql_using="guest_id::text",
        existing_nullable=True,
    )

    # checkout_sessions: agregar payment_method
    op.add_column(
        "checkout_sessions",
        sa.Column("payment_method", sa.Text(), nullable=True,
                  comment="card | cash — requerido por Equipo 4, capturado en /confirm"),
    )


def downgrade() -> None:
    op.drop_column("checkout_sessions", "payment_method")

    op.alter_column(
        "orders", "guest_id",
        existing_type=sa.Text(),
        type_=UUID(as_uuid=True),
        postgresql_using="guest_id::uuid",
        existing_nullable=True,
    )
    op.alter_column(
        "orders", "user_id",
        existing_type=sa.Text(),
        type_=UUID(as_uuid=True),
        postgresql_using="user_id::uuid",
        existing_nullable=True,
    )
    op.alter_column(
        "carts", "guest_id",
        existing_type=sa.Text(),
        type_=UUID(as_uuid=True),
        postgresql_using="guest_id::uuid",
        existing_nullable=True,
    )
    op.alter_column(
        "carts", "user_id",
        existing_type=sa.Text(),
        type_=UUID(as_uuid=True),
        postgresql_using="user_id::uuid",
        existing_nullable=True,
    )
