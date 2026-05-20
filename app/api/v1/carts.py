from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config.database import get_db
from app.middleware.auth import get_auth
from app.controllers import cart_controller

router = APIRouter(prefix="/api", tags=["Cart"])


# ---------------------------------------------------------------------------
# Schemas de entrada
# ---------------------------------------------------------------------------

class CreateCartBody(BaseModel):
    metadata: Optional[dict] = None


class AddItemBody(BaseModel):
    productId: UUID
    qty: int = Field(gt=0)


class UpdateItemBody(BaseModel):
    qty: int = Field(gt=0)


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post("/cart", status_code=201)
def create_cart(
    request: Request,
    body: Optional[CreateCartBody] = None,
    db: Session = Depends(get_db),
    _auth=Depends(get_auth),
):
    return cart_controller.create_cart(
        db=db,
        user_id=request.state.user_id,
        guest_id=request.state.guest_id,
        is_guest=request.state.is_guest,
        metadata=body.metadata if body else None,
    )


@router.get("/cart/{cartId}")
def get_cart(
    cartId: UUID,
    request: Request,
    db: Session = Depends(get_db),
    _auth=Depends(get_auth),
):
    return cart_controller.get_cart(
        db=db,
        cart_id=cartId,
        user_id=request.state.user_id,
        guest_id=request.state.guest_id,
        is_guest=request.state.is_guest,
    )


@router.post("/cart/{cartId}/item")
def add_item(
    cartId: UUID,
    body: AddItemBody,
    request: Request,
    db: Session = Depends(get_db),
    _auth=Depends(get_auth),
):
    return cart_controller.add_item(
        db=db,
        cart_id=cartId,
        product_id=body.productId,
        qty=body.qty,
        user_id=request.state.user_id,
        guest_id=request.state.guest_id,
        is_guest=request.state.is_guest,
    )


@router.put("/cart/{cartId}/item/{itemId}")
def update_item(
    cartId: UUID,
    itemId: UUID,
    body: UpdateItemBody,
    request: Request,
    db: Session = Depends(get_db),
    _auth=Depends(get_auth),
):
    return cart_controller.update_item(
        db=db,
        cart_id=cartId,
        item_id=itemId,
        qty=body.qty,
        user_id=request.state.user_id,
        guest_id=request.state.guest_id,
        is_guest=request.state.is_guest,
    )


@router.delete("/cart/{cartId}/item/{itemId}", status_code=204)
def remove_item(
    cartId: UUID,
    itemId: UUID,
    request: Request,
    db: Session = Depends(get_db),
    _auth=Depends(get_auth),
):
    cart_controller.remove_item(
        db=db,
        cart_id=cartId,
        item_id=itemId,
        user_id=request.state.user_id,
        guest_id=request.state.guest_id,
        is_guest=request.state.is_guest,
    )
