"""
cart_controller.py — Lógica de negocio para el carrito.

Patrón: Route → Controller → Model
Los controllers reciben la sesión de BD y la identidad del caller;
retornan dicts listos para serializar o lanzan HTTPException.
"""

from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.models import Cart, CartItem
from app.services.inventory_client import get_product_price


# ---------------------------------------------------------------------------
# Helpers privados
# ---------------------------------------------------------------------------

def _assert_ownership(cart: Cart, user_id: str | None, guest_id: str | None, is_guest: bool) -> None:
    """Lanza 403 si el caller no es el dueño del carrito."""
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


def _recalculate_subtotal(db: Session, cart: Cart) -> None:
    """Recalcula y persiste el subtotal del carrito."""
    total = sum(item.line_total for item in cart.items)
    cart.subtotal = total


def _cart_to_dict(cart: Cart) -> dict:
    """Serializa el carrito al formato del contrato."""
    currency = cart.currency or "MXN"
    return {
        "cartId": str(cart.cart_id),
        "status": cart.status,
        "items": [
            {
                "itemId": str(item.item_id),
                "productId": str(item.product_id),
                "qty": item.qty,
                "unitPrice": {"amount": float(item.unit_price), "currency": item.currency},
                "lineTotal": {"amount": float(item.line_total), "currency": item.currency},
                "nameSnapshot": item.name_snapshot,
            }
            for item in cart.items
        ],
        "subtotal": {"amount": float(cart.subtotal), "currency": currency},
        "updatedAt": cart.updated_at.isoformat() if cart.updated_at else None,
    }


# ---------------------------------------------------------------------------
# Operaciones públicas
# ---------------------------------------------------------------------------

def create_cart(
    db: Session,
    user_id: str | None,
    guest_id: str | None,
    is_guest: bool,
    metadata: dict | None = None,
) -> dict:
    cart = Cart(
        user_id=user_id,
        guest_id=guest_id,
        guest_token=None,   # el guest token lo maneja Equipo 1, no lo generamos aquí
        status="ACTIVE",
        currency="MXN",
        subtotal=Decimal("0.00"),
    )
    db.add(cart)
    db.commit()
    db.refresh(cart)

    result = {"cartId": str(cart.cart_id)}
    # guestToken: el cliente ya lo tiene desde Equipo 1; lo echamos null
    if is_guest:
        result["guestToken"] = None
    return result


def get_cart(
    db: Session,
    cart_id: UUID,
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
    _assert_ownership(cart, user_id, guest_id, is_guest)
    return _cart_to_dict(cart)


def add_item(
    db: Session,
    cart_id: UUID,
    product_id: UUID,
    qty: int,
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
    _assert_ownership(cart, user_id, guest_id, is_guest)

    if cart.status != "ACTIVE":
        raise HTTPException(
            status_code=409,
            detail={"code": "CONFLICT", "message": f"El carrito está en estado {cart.status}"},
        )

    # Obtener precio (mock de Equipo 2 hasta recibir contrato)
    unit_price, currency = get_product_price(str(product_id))
    line_total = unit_price * qty

    # UPSERT: si el producto ya está en el carrito, sumamos la cantidad
    existing = (
        db.query(CartItem)
        .filter(CartItem.cart_id == cart_id, CartItem.product_id == product_id)
        .first()
    )
    if existing:
        existing.qty += qty
        existing.line_total = existing.unit_price * existing.qty
    else:
        item = CartItem(
            cart_id=cart_id,
            product_id=product_id,
            qty=qty,
            unit_price=unit_price,
            currency=currency,
            line_total=line_total,
            name_snapshot=None,
        )
        db.add(item)

    db.flush()
    db.refresh(cart)
    _recalculate_subtotal(db, cart)
    db.commit()
    db.refresh(cart)
    return _cart_to_dict(cart)


def update_item(
    db: Session,
    cart_id: UUID,
    item_id: UUID,
    qty: int,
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
    _assert_ownership(cart, user_id, guest_id, is_guest)

    item = db.get(CartItem, item_id)
    if not item or item.cart_id != cart_id:
        raise HTTPException(
            status_code=404,
            detail={"code": "NOT_FOUND", "message": "Item no encontrado en el carrito"},
        )

    item.qty = qty
    item.line_total = item.unit_price * qty
    _recalculate_subtotal(db, cart)
    db.commit()
    db.refresh(cart)
    return _cart_to_dict(cart)


def remove_item(
    db: Session,
    cart_id: UUID,
    item_id: UUID,
    user_id: str | None,
    guest_id: str | None,
    is_guest: bool,
) -> None:
    cart = db.get(Cart, cart_id)
    if not cart:
        raise HTTPException(
            status_code=404,
            detail={"code": "NOT_FOUND", "message": "Carrito no encontrado"},
        )
    _assert_ownership(cart, user_id, guest_id, is_guest)

    item = db.get(CartItem, item_id)
    if not item or item.cart_id != cart_id:
        raise HTTPException(
            status_code=404,
            detail={"code": "NOT_FOUND", "message": "Item no encontrado en el carrito"},
        )

    db.delete(item)
    db.flush()
    db.refresh(cart)
    _recalculate_subtotal(db, cart)
    db.commit()
