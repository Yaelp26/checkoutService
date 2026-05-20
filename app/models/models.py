"""
models.py — SQLAlchemy ORM models para el Checkout Service.
Estas clases son la fuente de verdad de los modelos;
Alembic las usa en autogenerate para detectar cambios futuros.
"""

import uuid
from sqlalchemy import (
    Column, String, Integer, Text, Numeric, CheckConstraint,
    UniqueConstraint, ForeignKey, Index, DateTime,
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.sql import text
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


class Cart(Base):
    __tablename__ = "carts"
    __table_args__ = (
        CheckConstraint(
            "user_id IS NOT NULL OR guest_id IS NOT NULL",
            name="ck_carts_owner",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'CHECKED_OUT', 'ABANDONED')",
            name="ck_carts_status",
        ),
        UniqueConstraint("guest_token", name="uq_carts_guest_token"),
    )

    cart_id     = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id     = Column(Text, nullable=True)   # string de Equipo 1, ej. "usr_12345abc"
    guest_id    = Column(Text, nullable=True)   # sessionId del guest token de Equipo 1
    guest_token = Column(Text, nullable=True, unique=True)
    status      = Column(String(20), nullable=False, server_default="ACTIVE")
    currency    = Column(String(5),  nullable=False, server_default="MXN")
    subtotal    = Column(Numeric(12, 2), nullable=False, server_default=text("0.00"))
    created_at  = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    updated_at  = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    items            = relationship("CartItem",         back_populates="cart", cascade="all, delete-orphan")
    checkout_sessions = relationship("CheckoutSession", back_populates="cart")


class CartItem(Base):
    __tablename__ = "cart_items"
    __table_args__ = (
        UniqueConstraint("cart_id", "product_id", name="uq_cart_items_cart_product"),
        CheckConstraint("qty > 0", name="ck_cart_items_qty"),
        Index("ix_cart_items_cart_id", "cart_id"),
    )

    item_id       = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    cart_id       = Column(UUID(as_uuid=True), ForeignKey("carts.cart_id", ondelete="CASCADE"), nullable=False)
    product_id    = Column(UUID(as_uuid=True), nullable=False)
    qty           = Column(Integer, nullable=False)
    unit_price    = Column(Numeric(12, 2), nullable=False)
    currency      = Column(String(5), nullable=False)
    line_total    = Column(Numeric(12, 2), nullable=False)
    name_snapshot = Column(Text, nullable=True)
    added_at      = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    cart = relationship("Cart", back_populates="items")


class CheckoutSession(Base):
    __tablename__ = "checkout_sessions"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_checkout_sessions_idempotency_key"),
        CheckConstraint(
            "status IN ('STARTED','STOCK_OK','STOCK_FAILED','PAYMENT_AUTHORIZED',"
            "'PAYMENT_FAILED','ORDER_CREATED','FULFILLMENT_REQUESTED',"
            "'COMPLETED','COMPENSATED','FAILED')",
            name="ck_checkout_sessions_status",
        ),
        Index("ix_checkout_sessions_cart_id", "cart_id"),
    )

    checkout_id      = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    cart_id          = Column(UUID(as_uuid=True), ForeignKey("carts.cart_id"), nullable=False)
    idempotency_key  = Column(Text, nullable=False, unique=True)
    status           = Column(String(30), nullable=False, server_default="STARTED")
    items_snapshot   = Column(JSONB, nullable=False)
    shipping_address = Column(JSONB, nullable=True)
    payment_method   = Column(Text, nullable=True)   # card | cash — requerido por Equipo 4
    last_event_at    = Column(DateTime(timezone=True), nullable=True)
    created_at       = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    cart        = relationship("Cart", back_populates="checkout_sessions")
    saga_events = relationship("SagaEventLog", back_populates="checkout_session", cascade="all, delete-orphan")
    order       = relationship("Order", back_populates="checkout_session", uselist=False)


class SagaEventLog(Base):
    __tablename__ = "saga_event_log"
    __table_args__ = (
        CheckConstraint(
            "step IN ('RESERVE_STOCK','REQUEST_PAYMENT','CREATE_ORDER',"
            "'REQUEST_FULFILLMENT','COMPENSATE_PAYMENT')",
            name="ck_saga_step",
        ),
        CheckConstraint(
            "status IN ('SUCCESS','FAILED','COMPENSATED')",
            name="ck_saga_status",
        ),
        Index("ix_saga_event_log_checkout_id", "checkout_id"),
    )

    event_id    = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    checkout_id = Column(UUID(as_uuid=True),
                         ForeignKey("checkout_sessions.checkout_id", ondelete="CASCADE"),
                         nullable=False)
    step        = Column(String(40), nullable=False)
    status      = Column(String(20), nullable=False)
    payload     = Column(JSONB, nullable=True)
    response    = Column(JSONB, nullable=True)
    occurred_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    checkout_session = relationship("CheckoutSession", back_populates="saga_events")


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("checkout_id", name="uq_orders_checkout_id"),
        CheckConstraint(
            "status IN ('CREATED','PAID','FULFILLING','SHIPPED','CANCELLED','REFUNDED')",
            name="ck_orders_status",
        ),
        Index("ix_orders_user_id",  "user_id"),
        Index("ix_orders_guest_id", "guest_id"),
    )

    order_id        = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    checkout_id     = Column(UUID(as_uuid=True),
                             ForeignKey("checkout_sessions.checkout_id"),
                             nullable=False, unique=True)
    user_id         = Column(Text, nullable=True)   # string de Equipo 1
    guest_id        = Column(Text, nullable=True)
    status          = Column(String(20), nullable=False, server_default="CREATED")
    subtotal        = Column(Numeric(12, 2), nullable=False)
    currency        = Column(String(5), nullable=False, server_default="MXN")
    payment_ref     = Column(Text, nullable=True)
    fulfillment_ref = Column(Text, nullable=True)
    created_at      = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    checkout_session = relationship("CheckoutSession", back_populates="order")