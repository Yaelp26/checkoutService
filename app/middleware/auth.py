"""
auth.py — Extracción de identidad desde JWT (sin verificación de firma por ahora).

Dos esquemas soportados:
  - Authorization: Bearer <jwt>  → user registrado  → request.state.user_id
  - X-Guest-Token: <jwt>         → invitado          → request.state.guest_id

Pendiente: cuando Equipo 1 entregue el JWKS, reemplazar options={"verify_signature": False}
por la validación real con la clave pública.
"""

from typing import Optional
import jwt
from fastapi import HTTPException, Request


def _decode_unsafe(token: str) -> dict:
    """Decodifica un JWT sin verificar la firma ni la expiración."""
    return jwt.decode(
        token,
        options={"verify_signature": False, "verify_exp": False},
        algorithms=["HS256", "RS256", "HS512"],
    )


def get_auth(request: Request) -> None:
    """
    Dependency de FastAPI que extrae la identidad del caller y la guarda en
    request.state. Lanza HTTPException 401 si no se provee ningún token válido.
    """
    auth_header: Optional[str] = request.headers.get("Authorization")
    guest_token: Optional[str] = request.headers.get("X-Guest-Token")

    if auth_header and auth_header.startswith("Bearer "):
        raw = auth_header[7:].strip()
        try:
            payload = _decode_unsafe(raw)
        except Exception:
            raise HTTPException(
                status_code=401,
                detail={"code": "UNAUTHORIZED", "message": "Token JWT inválido"},
            )

        user_id = payload.get("userId") or payload.get("sub")
        if not user_id:
            raise HTTPException(
                status_code=401,
                detail={"code": "UNAUTHORIZED", "message": "userId no encontrado en el token"},
            )

        request.state.user_id = str(user_id)
        request.state.guest_id = None
        request.state.is_guest = False
        return

    if guest_token:
        try:
            payload = _decode_unsafe(guest_token)
        except Exception:
            raise HTTPException(
                status_code=401,
                detail={"code": "UNAUTHORIZED", "message": "X-Guest-Token inválido"},
            )

        # Equipo 1 devuelve sessionId en la sesión de invitado
        guest_id = (
            payload.get("sessionId")
            or payload.get("guestId")
            or payload.get("sub")
        )
        if not guest_id:
            raise HTTPException(
                status_code=401,
                detail={"code": "UNAUTHORIZED", "message": "guestId no encontrado en el token"},
            )

        request.state.user_id = None
        request.state.guest_id = str(guest_id)
        request.state.is_guest = True
        return

    raise HTTPException(
        status_code=401,
        detail={"code": "UNAUTHORIZED", "message": "Se requiere Authorization o X-Guest-Token"},
    )
