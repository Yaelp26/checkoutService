from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.config.database import get_db
from app.middleware.auth import get_auth
from app.controllers import order_controller

router = APIRouter(prefix="/api", tags=["Order"])


@router.get("/order/{orderId}")
def get_order(
    orderId: UUID,
    request: Request,
    db: Session = Depends(get_db),
    _auth=Depends(get_auth),
):
    return order_controller.get_order(
        db=db,
        order_id=orderId,
        user_id=request.state.user_id,
        guest_id=request.state.guest_id,
        is_guest=request.state.is_guest,
    )
