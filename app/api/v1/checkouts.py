from typing import Optional, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config.database import get_db
from app.middleware.auth import get_auth
from app.controllers import checkout_controller

router = APIRouter(prefix="/api", tags=["Checkout"])


# ---------------------------------------------------------------------------
# Schemas de entrada
# ---------------------------------------------------------------------------

class CreateCheckoutBody(BaseModel):
    cartId: UUID
    shippingAddress: Optional[dict] = None


class ConfirmCheckoutBody(BaseModel):
    idempotencyKey: str = Field(min_length=1)
    method: Literal["card", "cash"] = Field(
        description="Método de pago requerido por Equipo 4: card o cash"
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post("/checkout", status_code=201)
def create_checkout(
    body: CreateCheckoutBody,
    request: Request,
    db: Session = Depends(get_db),
    _auth=Depends(get_auth),
):
    return checkout_controller.create_checkout(
        db=db,
        cart_id=body.cartId,
        shipping_address=body.shippingAddress,
        user_id=request.state.user_id,
        guest_id=request.state.guest_id,
        is_guest=request.state.is_guest,
    )


@router.post("/checkout/{checkoutId}/confirm")
def confirm_checkout(
    checkoutId: UUID,
    body: ConfirmCheckoutBody,
    request: Request,
    db: Session = Depends(get_db),
    _auth=Depends(get_auth),
):
    # Extraer el bearer token para reenviarlo a Equipo 4
    auth_header = request.headers.get("Authorization", "")
    bearer_token = auth_header[7:] if auth_header.startswith("Bearer ") else None

    return checkout_controller.confirm(
        db=db,
        checkout_id=checkoutId,
        idempotency_key=body.idempotencyKey,
        payment_method=body.method,
        user_id=request.state.user_id,
        guest_id=request.state.guest_id,
        is_guest=request.state.is_guest,
        bearer_token=bearer_token,
    )


@router.get("/checkout/{checkoutId}")
def get_checkout(
    checkoutId: UUID,
    request: Request,
    db: Session = Depends(get_db),
    _auth=Depends(get_auth),
):
    return checkout_controller.get_checkout(
        db=db,
        checkout_id=checkoutId,
        user_id=request.state.user_id,
        guest_id=request.state.guest_id,
        is_guest=request.state.is_guest,
    )
