"""Initial schema: Checkout Service

Revision ID: 0001_initial_schema
Revises: 
Create Date: 2026-03-05

Tablas:
  - carts
  - cart_items
  - checkout_sessions
  - saga_event_log
  - orders
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB, NUMERIC

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:

    # ------------------------------------------------------------------ #
    # carts                                                                #
    # ------------------------------------------------------------------ #
    op.create_table(
        "carts",
        sa.Column("cart_id",     UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id",     UUID(as_uuid=True), nullable=True,
                  comment="FK externa a identity_service.users (usuario registrado)"),
        sa.Column("guest_id",    UUID(as_uuid=True), nullable=True,
                  comment="ID generado para carrito de invitado"),
        sa.Column("guest_token", sa.Text(),           nullable=True,
                  comment="Token firmado para autenticar al invitado"),
        sa.Column("status",      sa.String(20),       nullable=False,
                  server_default="ACTIVE",
                  comment="ACTIVE | CHECKED_OUT | ABANDONED"),
        sa.Column("currency",    sa.String(5),        nullable=False,
                  server_default="MXN",
                  comment="ISO 4217 — moneda del carrito"),
        sa.Column("subtotal",    NUMERIC(12, 2),      nullable=False,
                  server_default="0.00",
                  comment="Subtotal desnormalizado (recalculado en cada operación de item)"),
        sa.Column("created_at",  sa.DateTime(timezone=True),       nullable=False,
                  server_default=sa.text("now()")),
        sa.Column("updated_at",  sa.DateTime(timezone=True),       nullable=False,
                  server_default=sa.text("now()")),
    )

    # Constraints
    op.create_unique_constraint("uq_carts_guest_token", "carts", ["guest_token"])
    op.create_check_constraint(
        "ck_carts_owner",
        "carts",
        "user_id IS NOT NULL OR guest_id IS NOT NULL",
    )
    op.create_check_constraint(
        "ck_carts_status",
        "carts",
        "status IN ('ACTIVE', 'CHECKED_OUT', 'ABANDONED')",
    )

    # ------------------------------------------------------------------ #
    # cart_items                                                           #
    # ------------------------------------------------------------------ #
    op.create_table(
        "cart_items",
        sa.Column("item_id",       UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("cart_id",       UUID(as_uuid=True), nullable=False,
                  comment="FK a carts.cart_id"),
        sa.Column("product_id",    UUID(as_uuid=True), nullable=False,
                  comment="FK externa a inventory_service.products"),
        sa.Column("qty",           sa.Integer(),       nullable=False,
                  comment="Cantidad — siempre > 0"),
        sa.Column("unit_price",    NUMERIC(12, 2),     nullable=False,
                  comment="Precio unitario al momento de agregar"),
        sa.Column("currency",      sa.String(5),       nullable=False,
                  comment="Moneda del precio"),
        sa.Column("line_total",    NUMERIC(12, 2),     nullable=False,
                  comment="qty × unit_price (desnormalizado)"),
        sa.Column("name_snapshot", sa.Text(),          nullable=True,
                  comment="Nombre del producto al momento de agregar (snapshot opcional)"),
        sa.Column("added_at",      sa.DateTime(timezone=True),      nullable=False,
                  server_default=sa.text("now()")),
    )

    op.create_foreign_key(
        "fk_cart_items_cart_id",
        "cart_items", "carts",
        ["cart_id"], ["cart_id"],
        ondelete="CASCADE",
    )
    op.create_unique_constraint(
        "uq_cart_items_cart_product",
        "cart_items",
        ["cart_id", "product_id"],
        comment="Evita duplicados; addItem hace UPSERT",
    )
    op.create_check_constraint(
        "ck_cart_items_qty",
        "cart_items",
        "qty > 0",
    )
    op.create_index("ix_cart_items_cart_id", "cart_items", ["cart_id"])

    # ------------------------------------------------------------------ #
    # checkout_sessions                                                    #
    # ------------------------------------------------------------------ #
    op.create_table(
        "checkout_sessions",
        sa.Column("checkout_id",      UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("cart_id",          UUID(as_uuid=True), nullable=False,
                  comment="FK a carts.cart_id (snapshot tomado al crear)"),
        sa.Column("idempotency_key",  sa.Text(),           nullable=False,
                  comment="Clave única para confirmar sin duplicar el cobro"),
        sa.Column("status",           sa.String(30),       nullable=False,
                  server_default="STARTED",
                  comment="STARTED|STOCK_OK|STOCK_FAILED|PAYMENT_AUTHORIZED|"
                           "PAYMENT_FAILED|ORDER_CREATED|FULFILLMENT_REQUESTED|"
                           "COMPLETED|COMPENSATED|FAILED"),
        sa.Column("items_snapshot",   JSONB(),             nullable=False,
                  comment="Copia de items+precios al iniciar — precio congelado"),
        sa.Column("shipping_address", JSONB(),             nullable=True,
                  comment="Dirección de envío capturada (si aplica)"),
        sa.Column("last_event_at",    sa.DateTime(timezone=True),       nullable=True),
        sa.Column("created_at",       sa.DateTime(timezone=True),       nullable=False,
                  server_default=sa.text("now()")),
    )

    op.create_foreign_key(
        "fk_checkout_sessions_cart_id",
        "checkout_sessions", "carts",
        ["cart_id"], ["cart_id"],
    )
    op.create_unique_constraint(
        "uq_checkout_sessions_idempotency_key",
        "checkout_sessions",
        ["idempotency_key"],
    )
    op.create_check_constraint(
        "ck_checkout_sessions_status",
        "checkout_sessions",
        "status IN ('STARTED','STOCK_OK','STOCK_FAILED','PAYMENT_AUTHORIZED',"
        "'PAYMENT_FAILED','ORDER_CREATED','FULFILLMENT_REQUESTED',"
        "'COMPLETED','COMPENSATED','FAILED')",
    )
    op.create_index("ix_checkout_sessions_cart_id", "checkout_sessions", ["cart_id"])

    # ------------------------------------------------------------------ #
    # saga_event_log  (append-only — nunca UPDATE)                        #
    # ------------------------------------------------------------------ #
    op.create_table(
        "saga_event_log",
        sa.Column("event_id",     UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("checkout_id",  UUID(as_uuid=True), nullable=False,
                  comment="FK a checkout_sessions.checkout_id"),
        sa.Column("step",         sa.String(40),      nullable=False,
                  comment="RESERVE_STOCK|REQUEST_PAYMENT|CREATE_ORDER|"
                           "REQUEST_FULFILLMENT|COMPENSATE_PAYMENT"),
        sa.Column("status",       sa.String(20),      nullable=False,
                  comment="SUCCESS | FAILED | COMPENSATED"),
        sa.Column("payload",      JSONB(),             nullable=True,
                  comment="Request enviado al servicio externo"),
        sa.Column("response",     JSONB(),             nullable=True,
                  comment="Respuesta recibida (o detalle del error)"),
        sa.Column("occurred_at",  sa.DateTime(timezone=True),      nullable=False,
                  server_default=sa.text("now()")),
    )

    op.create_foreign_key(
        "fk_saga_event_log_checkout_id",
        "saga_event_log", "checkout_sessions",
        ["checkout_id"], ["checkout_id"],
        ondelete="CASCADE",
    )
    op.create_check_constraint(
        "ck_saga_step",
        "saga_event_log",
        "step IN ('RESERVE_STOCK','REQUEST_PAYMENT','CREATE_ORDER',"
        "'REQUEST_FULFILLMENT','COMPENSATE_PAYMENT')",
    )
    op.create_check_constraint(
        "ck_saga_status",
        "saga_event_log",
        "status IN ('SUCCESS','FAILED','COMPENSATED')",
    )
    op.create_index("ix_saga_event_log_checkout_id", "saga_event_log", ["checkout_id"])

    # ------------------------------------------------------------------ #
    # orders                                                               #
    # ------------------------------------------------------------------ #
    op.create_table(
        "orders",
        sa.Column("order_id",        UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("checkout_id",     UUID(as_uuid=True), nullable=False,
                  comment="FK a checkout_sessions — relación 1:1"),
        sa.Column("user_id",         UUID(as_uuid=True), nullable=True,
                  comment="FK externa a identity_service.users"),
        sa.Column("guest_id",        UUID(as_uuid=True), nullable=True,
                  comment="ID de invitado si aplica"),
        sa.Column("status",          sa.String(20),      nullable=False,
                  server_default="CREATED",
                  comment="CREATED|PAID|FULFILLING|SHIPPED|CANCELLED|REFUNDED"),
        sa.Column("subtotal",        NUMERIC(12, 2),     nullable=False),
        sa.Column("currency",        sa.String(5),       nullable=False,
                  server_default="MXN"),
        sa.Column("payment_ref",     sa.Text(),          nullable=True,
                  comment="Referencia del cobro (payments_service)"),
        sa.Column("fulfillment_ref", sa.Text(),          nullable=True,
                  comment="Referencia del envío (fulfillment_service)"),
        sa.Column("created_at",      sa.DateTime(timezone=True),      nullable=False,
                  server_default=sa.text("now()")),
    )

    op.create_foreign_key(
        "fk_orders_checkout_id",
        "orders", "checkout_sessions",
        ["checkout_id"], ["checkout_id"],
    )
    op.create_unique_constraint(
        "uq_orders_checkout_id",
        "orders",
        ["checkout_id"],
        comment="Una sesión confirmada genera exactamente una orden",
    )
    op.create_check_constraint(
        "ck_orders_status",
        "orders",
        "status IN ('CREATED','PAID','FULFILLING','SHIPPED','CANCELLED','REFUNDED')",
    )
    op.create_index("ix_orders_user_id",   "orders", ["user_id"])
    op.create_index("ix_orders_guest_id",  "orders", ["guest_id"])


def downgrade() -> None:
    op.drop_table("orders")
    op.drop_table("saga_event_log")
    op.drop_table("checkout_sessions")
    op.drop_table("cart_items")
    op.drop_table("carts")
