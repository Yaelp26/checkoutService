"""
fulfillment_client.py — Cliente mock para Equipo 5 (Fulfillment Service).

El contrato de Equipo 5 está corrupto. Mock hasta recibirlo.
"""


def request_fulfillment(order_id: str, items: list, shipping_address: dict | None) -> str:
    """Simula la solicitud de fulfillment. Retorna una referencia mock."""
    return f"fulfillment-mock-{order_id[:8]}"


def cancel_fulfillment(fulfillment_ref: str) -> None:
    """Simula la cancelación de un fulfillment."""
    pass
