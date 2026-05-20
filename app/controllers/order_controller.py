"""
order_controller.py — Consulta de órdenes.
"""

from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.models import Order, SagaEventLog


def _order_to_dict(order: Order) -> dict:
    checkout = order.checkout_session
    snapshot = checkout.items_snapshot if checkout else []

    # Historial simplificado: los eventos del saga log son los pasos de la orden
    history = []
    if checkout:
        # El historial de estado de la orden se puede inferir del saga log,
        # pero el contrato pide OrderStatus (CREATED, PAID, etc.)
        # Mapeamos el status actual de la orden como único evento disponible
        history = [
            {
                "status": order.status,
                "at": order.created_at.isoformat() if order.created_at else None,
                "note": None,
            }
        ]

    return {
        "orderId": str(order.order_id),
        "status": order.status,
        "items": snapshot,
        "subtotal": {
            "amount": float(order.subtotal),
            "currency": order.currency,
        },
        "paymentRef": order.payment_ref,
        "fulfillmentRef": order.fulfillment_ref,
        "history": history,
    }


def get_order(
    db: Session,
    order_id: UUID,
    user_id: str | None,
    guest_id: str | None,
    is_guest: bool,
) -> dict:
    order = db.get(Order, order_id)
    if not order:
        raise HTTPException(
            status_code=404,
            detail={"code": "NOT_FOUND", "message": "Orden no encontrada"},
        )

    if is_guest:
        if order.guest_id != guest_id:
            raise HTTPException(
                status_code=403,
                detail={"code": "FORBIDDEN", "message": "La orden no pertenece a este invitado"},
            )
    else:
        if order.user_id != user_id:
            raise HTTPException(
                status_code=403,
                detail={"code": "FORBIDDEN", "message": "La orden no pertenece a este usuario"},
            )

    return _order_to_dict(order)
