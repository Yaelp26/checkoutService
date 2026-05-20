"""
checkout_controller.py — Lógica de checkout y Saga.

Saga pattern en confirm():
  1. RESERVE_STOCK     → mock Equipo 2 (siempre ok)
  2. CREATE_ORDER      → se crea la orden con status CREATED *antes* de llamar a pagos,
                         para que Equipo 4 pueda validar el orderId
  3. REQUEST_PAYMENT   → POST /api/payments en Equipo 4
                         on fail: orden → CANCELLED, stock liberado (mock), 409
  4. REQUEST_FULFILLMENT → mock Equipo 5
                           on fail: reembolso (mock), orden → CANCELLED, stock liberado, 409
  5. COMPLETE          → checkout COMPLETED, orden actualizada

Idempotencia: si el checkout ya está COMPLETED con la misma idempotencyKey, retorna
el resultado original sin re-ejecutar la Saga.
"""

import uuid
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.models import Cart, CartItem, CheckoutSession, Order, SagaEventLog
from app.services import inventory_client, payments_client, fulfillment_client


# ---------------------------------------------------------------------------
# Helpers privados
# ---------------------------------------------------------------------------

def _log_saga(
    db: Session,
    checkout_id: UUID,
    step: str,
    status: str,
    payload: dict | None = None,
    response: dict | None = None,
) -> None:
    """Agrega una fila al log de Saga (append-only, nunca UPDATE)."""
    event = SagaEventLog(
        checkout_id=checkout_id,
        step=step,
        status=status,
        payload=payload,
        response=response,
    )
    db.add(event)
    db.flush()


def _set_checkout_status(db: Session, checkout: CheckoutSession, status: str) -> None:
    from sqlalchemy.sql import text as sa_text
    checkout.status = status
    checkout.last_event_at = db.execute(sa_text("SELECT now()")).scalar()
    db.flush()


def _snapshot_items(cart: Cart) -> list[dict]:
    """Convierte los items del carrito al formato JSONB del snapshot."""
    return [
        {
            "itemId": str(item.item_id),
            "productId": str(item.product_id),
            "qty": item.qty,
            "unitPrice": {"amount": float(item.unit_price), "currency": item.currency},
            "lineTotal": {"amount": float(item.line_total), "currency": item.currency},
            "nameSnapshot": item.name_snapshot,
        }
        for item in cart.items
    ]


def _calc_subtotal(snapshot: list[dict]) -> Decimal:
    return sum(Decimal(str(item["lineTotal"]["amount"])) for item in snapshot)


def _assert_ownership(checkout: CheckoutSession, user_id: str | None, guest_id: str | None, is_guest: bool) -> None:
    cart = checkout.cart
    if is_guest:
        if cart.guest_id != guest_id:
            raise HTTPException(
                status_code=403,
                detail={"code": "FORBIDDEN", "message": "El checkout no pertenece a este invitado"},
            )
    else:
        if cart.user_id != user_id:
            raise HTTPException(
                status_code=403,
                detail={"code": "FORBIDDEN", "message": "El checkout no pertenece a este usuario"},
            )


# ---------------------------------------------------------------------------
# Operaciones públicas
# ---------------------------------------------------------------------------

def create_checkout(
    db: Session,
    cart_id: UUID,
    shipping_address: dict | None,
    user_id: str | None,
    guest_id: str | None,
    is_guest: bool,
) -> dict:
    cart = db.get(Cart, cart_id)
    if not cart:
        raise HTTPException(
            status_code=404,
            detail={"code": "NOT_FOUND", "message": "Carrito no encontrado"},
        )

    if is_guest:
        if cart.guest_id != guest_id:
            raise HTTPException(
                status_code=403,
                detail={"code": "FORBIDDEN", "message": "El carrito no pertenece a este invitado"},
            )
    else:
        if cart.user_id != user_id:
            raise HTTPException(
                status_code=403,
                detail={"code": "FORBIDDEN", "message": "El carrito no pertenece a este usuario"},
            )

    if cart.status != "ACTIVE":
        raise HTTPException(
            status_code=409,
            detail={"code": "CONFLICT", "message": f"El carrito está en estado {cart.status}"},
        )

    if not cart.items:
        raise HTTPException(
            status_code=400,
            detail={"code": "VALIDATION_ERROR", "message": "El carrito está vacío"},
        )

    snapshot = _snapshot_items(cart)
    idempotency_key = str(uuid.uuid4())

    checkout = CheckoutSession(
        cart_id=cart_id,
        idempotency_key=idempotency_key,
        status="STARTED",
        items_snapshot=snapshot,
        shipping_address=shipping_address,
    )
    db.add(checkout)
    db.commit()
    db.refresh(checkout)

    return {
        "checkoutId": str(checkout.checkout_id),
        "idempotencyKey": idempotency_key,
        "status": checkout.status,
    }


def get_checkout(
    db: Session,
    checkout_id: UUID,
    user_id: str | None,
    guest_id: str | None,
    is_guest: bool,
) -> dict:
    checkout = db.get(CheckoutSession, checkout_id)
    if not checkout:
        raise HTTPException(
            status_code=404,
            detail={"code": "NOT_FOUND", "message": "Checkout no encontrado"},
        )
    _assert_ownership(checkout, user_id, guest_id, is_guest)

    return {
        "checkoutId": str(checkout.checkout_id),
        "status": checkout.status,
        "lastEventAt": checkout.last_event_at.isoformat() if checkout.last_event_at else None,
    }


def confirm(
    db: Session,
    checkout_id: UUID,
    idempotency_key: str,
    payment_method: str,
    user_id: str | None,
    guest_id: str | None,
    is_guest: bool,
    bearer_token: str | None = None,
) -> dict:
    checkout = db.get(CheckoutSession, checkout_id)
    if not checkout:
        raise HTTPException(
            status_code=404,
            detail={"code": "NOT_FOUND", "message": "Checkout no encontrado"},
        )

    _assert_ownership(checkout, user_id, guest_id, is_guest)

    # Validar que la idempotency_key coincide con la del checkout
    if checkout.idempotency_key != idempotency_key:
        raise HTTPException(
            status_code=409,
            detail={"code": "CONFLICT", "message": "idempotencyKey no coincide con el checkout"},
        )

    # Idempotencia: si ya completó, devolver la orden existente
    if checkout.status == "COMPLETED" and checkout.order:
        order = checkout.order
        return {
            "orderId": str(order.order_id),
            "paymentRef": order.payment_ref,
            "fulfillmentRef": order.fulfillment_ref,
        }

    # Solo se puede confirmar un checkout en estado STARTED
    if checkout.status != "STARTED":
        raise HTTPException(
            status_code=409,
            detail={
                "code": "CONFLICT",
                "message": f"El checkout no puede confirmarse en estado {checkout.status}",
            },
        )

    # Guardar el método de pago
    checkout.payment_method = payment_method
    db.flush()

    cart = checkout.cart
    snapshot = checkout.items_snapshot
    subtotal = _calc_subtotal(snapshot)
    currency = cart.currency or "MXN"

    # ------------------------------------------------------------------
    # PASO 1: Reservar stock (mock Equipo 2)
    # ------------------------------------------------------------------
    try:
        for item in snapshot:
            inventory_client.reserve_stock(item["productId"], item["qty"])

        _log_saga(db, checkout_id, "RESERVE_STOCK", "SUCCESS",
                  payload={"items": snapshot})
        _set_checkout_status(db, checkout, "STOCK_OK")
    except Exception as exc:
        _log_saga(db, checkout_id, "RESERVE_STOCK", "FAILED",
                  response={"error": str(exc)})
        _set_checkout_status(db, checkout, "STOCK_FAILED")
        db.commit()
        raise HTTPException(
            status_code=409,
            detail={"code": "CONFLICT", "message": "Reserva de stock fallida"},
        )

    # ------------------------------------------------------------------
    # PASO 2: Pre-crear la orden (status CREATED)
    # Necesario para que Equipo 4 pueda validar el orderId
    # ------------------------------------------------------------------
    order = Order(
        checkout_id=checkout_id,
        user_id=cart.user_id,
        guest_id=cart.guest_id,
        status="CREATED",
        subtotal=subtotal,
        currency=currency,
    )
    db.add(order)
    db.flush()
    db.refresh(order)

    _log_saga(db, checkout_id, "CREATE_ORDER", "SUCCESS",
              payload={"orderId": str(order.order_id)})
    _set_checkout_status(db, checkout, "ORDER_CREATED")

    # ------------------------------------------------------------------
    # PASO 3: Solicitar pago a Equipo 4
    # ------------------------------------------------------------------
    try:
        payment_result = payments_client.create_payment(
            order_id=str(order.order_id),
            amount=subtotal,
            currency=currency,
            method=payment_method,
            idempotency_key=idempotency_key,
            bearer_token=bearer_token,
        )
        payment_ref = payment_result.get("id") or payment_result.get("paymentId")
        order.payment_ref = payment_ref
        order.status = "PAID"

        _log_saga(db, checkout_id, "REQUEST_PAYMENT", "SUCCESS",
                  payload={"orderId": str(order.order_id), "amount": float(subtotal)},
                  response={"paymentRef": payment_ref})
        _set_checkout_status(db, checkout, "PAYMENT_AUTHORIZED")

    except payments_client.PaymentError as exc:
        # Compensar: liberar stock y cancelar la orden pre-creada
        for item in snapshot:
            inventory_client.release_stock(item["productId"], item["qty"])
        order.status = "CANCELLED"

        _log_saga(db, checkout_id, "REQUEST_PAYMENT", "FAILED",
                  response={"error": str(exc)})
        _set_checkout_status(db, checkout, "PAYMENT_FAILED")
        db.commit()
        raise HTTPException(
            status_code=409,
            detail={"code": "CONFLICT", "message": f"Pago rechazado: {exc}"},
        )

    # ------------------------------------------------------------------
    # PASO 4: Solicitar fulfillment (mock Equipo 5)
    # ------------------------------------------------------------------
    try:
        fulfillment_ref = fulfillment_client.request_fulfillment(
            order_id=str(order.order_id),
            items=snapshot,
            shipping_address=checkout.shipping_address,
        )
        order.fulfillment_ref = fulfillment_ref

        _log_saga(db, checkout_id, "REQUEST_FULFILLMENT", "SUCCESS",
                  payload={"orderId": str(order.order_id)},
                  response={"fulfillmentRef": fulfillment_ref})
        _set_checkout_status(db, checkout, "FULFILLMENT_REQUESTED")

    except Exception as exc:
        # Compensar: reembolso (mock) + liberar stock + cancelar orden
        payments_client.refund_payment(order.payment_ref or "", bearer_token=bearer_token)
        for item in snapshot:
            inventory_client.release_stock(item["productId"], item["qty"])
        order.status = "CANCELLED"

        _log_saga(db, checkout_id, "COMPENSATE_PAYMENT", "COMPENSATED",
                  response={"error": str(exc)})
        _set_checkout_status(db, checkout, "COMPENSATED")
        db.commit()
        raise HTTPException(
            status_code=409,
            detail={"code": "CONFLICT", "message": "Fulfillment fallido; pago reembolsado"},
        )

    # ------------------------------------------------------------------
    # PASO 5: Completar
    # ------------------------------------------------------------------
    # Marcar el carrito como CHECKED_OUT
    cart.status = "CHECKED_OUT"

    _set_checkout_status(db, checkout, "COMPLETED")
    db.commit()

    return {
        "orderId": str(order.order_id),
        "paymentRef": order.payment_ref,
        "fulfillmentRef": order.fulfillment_ref,
    }
