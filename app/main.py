from fastapi import FastAPI

from app.api.v1 import carts, checkouts, orders

app = FastAPI(
    title="Checkout Service",
    version="1.0.0",
    description="ShopScale — Team 3. Gestiona el carrito y orquesta el flujo de compra vía Saga.",
)

app.include_router(carts.router)
app.include_router(checkouts.router)
app.include_router(orders.router)


@app.get("/health")
def health():
    return {"status": "ok"}
