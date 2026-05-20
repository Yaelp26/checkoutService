"""
payments_client.py — Cliente HTTP para Equipo 4 (Payments Service).

Contrato: POST /api/payments
Headers: Idempotency-Key (requerido), Authorization: Bearer <jwt>
Body: { orderId, amount, currency, method }
Respuesta exitosa (201): { id, orderId, amount, currency, method, status, ... }
"""

import os
from decimal import Decimal
import httpx


TEAM4_BASE_URL = os.environ.get("TEAM4_BASE_URL", "").strip().rstrip("/")


class PaymentError(Exception):
    """Error al procesar el pago con Equipo 4."""
    def __init__(self, message: str, status_code: int = 0):
        super().__init__(message)
        self.status_code = status_code


def create_payment(
    order_id: str,
    amount: Decimal,
    currency: str,
    method: str,
    idempotency_key: str,
    bearer_token: str | None = None,
) -> dict:
    """
    Llama a POST /api/payments en Equipo 4.
    Retorna el objeto Payment completo.
    Lanza PaymentError si el pago es rechazado o hay error de red.
    """
    if not TEAM4_BASE_URL:
        raise PaymentError("TEAM4_BASE_URL no configurado")

    headers = {
        "Content-Type": "application/json",
        "Idempotency-Key": idempotency_key,
    }
    if bearer_token:
        headers["Authorization"] = f"Bearer {bearer_token}"

    body = {
        "orderId": order_id,
        "amount": float(amount),
        "currency": currency,
        "method": method,
    }

    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(f"{TEAM4_BASE_URL}/api/payments", json=body, headers=headers)
    except httpx.RequestError as exc:
        raise PaymentError(f"Error de red al contactar Equipo 4: {exc}")

    if resp.status_code in (200, 201):
        return resp.json()

    # Idempotencia: mismo pago ya existe
    if resp.status_code == 200:
        return resp.json()

    try:
        detail = resp.json()
        msg = detail.get("message", str(detail))
    except Exception:
        msg = resp.text

    raise PaymentError(f"Pago rechazado por Equipo 4: {msg}", status_code=resp.status_code)


def refund_payment(payment_ref: str, bearer_token: str | None = None) -> None:
    """
    Compensación: reembolso del pago.
    El contrato de Equipo 4 no expone endpoint de reembolso confirmado —
    mock hasta coordinarlo con ellos.
    """
    pass
