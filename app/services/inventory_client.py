"""
inventory_client.py — Cliente mock para Equipo 2 (Inventory Service).

El contrato de Equipo 2 no fue recibido. Todos los llamados retornan éxito.
Reemplazar cuando el contrato esté disponible.
"""

from decimal import Decimal


def reserve_stock(product_id: str, qty: int) -> bool:
    """Simula la reserva de stock. Siempre aprueba."""
    return True


def release_stock(product_id: str, qty: int) -> None:
    """Simula la liberación de stock."""
    pass


def get_product_price(product_id: str) -> tuple[Decimal, str]:
    """
    Retorna (unit_price, currency) para un producto.
    Mock: precio fijo de 100.00 MXN hasta recibir contrato de Equipo 2.
    """
    return Decimal("100.00"), "MXN"
