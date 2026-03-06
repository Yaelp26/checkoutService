# Integration Guide — Checkout Service

> **Team 3 · ShopScale · Spring 2026**  
> For integration questions, contact the Checkout Service PO.

---

## What this service does

The Checkout Service owns the shopping cart and orchestrates the full purchase flow. When a user confirms a checkout, this service runs a **Saga** that calls your services in sequence and handles compensation (automatic refund) if anything fails downstream.

---

## Conventions

All teams agreed on the following:

| Rule | Value |
|------|-------|
| Language | English |
| Naming style | camelCase (JSON fields, query params) |
| Resource naming | Singular (`/cart`, `/order`, not `/carts`) |
| IDs | UUID v4 (`string`, `format: uuid`) |
| Timestamps | ISO 8601 with timezone (`date-time`) |
| Amounts | `{ amount: number, currency: string }` — see `Money` schema |
| Currency default | `MXN` |

---

## Base URL

```
https://api.example.com
```

> Replace with the actual deployed URL once available.

---

## Authentication

Two schemes are supported:

**Registered user** — include a JWT in the `Authorization` header:
```
Authorization: Bearer <jwt>
```
JWT is issued by the **Identity Service (Team 1)**.

**Guest user** — include the token returned on cart creation:
```
X-Guest-Token: <guestToken>
```

---

## Full API contract

See [`openapi.yaml`](./openapi.yaml) for the complete spec.  
You can paste it into [editor.swagger.io](https://editor.swagger.io) to browse it visually.

---

## Per-team integration notes

### Team 1 — Identity Service

**What we need from you:**
- A valid JWT that includes `userId` (UUID) in its claims, so we can associate carts and orders to registered users.
- Confirmation of the JWT signing algorithm and public key / JWKS endpoint so we can validate tokens without calling you on every request.

**What you might consume from us:**
- `GET /api/order/{orderId}` — if you plan to show purchase history in the user profile. You can query orders by `userId` on your side, or we can discuss publishing order events.

**Pending to agree:** Who owns the "purchase history" feature visible in the user profile — you query our orders, or we emit events?

---

### Team 2 — Inventory Service

**What we need from you:**

Two calls during the Saga (step 1):

1. **Stock reservation** — we send you `productId` + `qty` and you either reserve or reject.
2. **Price lookup** — we need the unit price at checkout time to freeze it in the snapshot. This can be the same call or a separate endpoint.

> ⚠️ **Critical:** Confirm the type of `productId`. We are using `UUID`. If you use a different type, our migration and contract will need to be updated.

**What you consume from us:** Nothing directly — you do not call us.

**Pending to agree:**
- Endpoint signature for stock reservation and price lookup.
- What happens to the reservation if the payment fails? Do you release it automatically via our Saga compensation, or do you need us to call a release endpoint?

---

### Team 4 — Payments Service

**What we need from you:**

One call during the Saga (step 2):

- **Charge request** — we send `orderId`, `amount`, `currency`, and our `idempotencyKey`. You process the payment and return a `paymentRef`.
- On retry, the same `idempotencyKey` must return the same result without double-charging (your idempotency guarantee).

**What you consume from us:** Nothing directly.

**Pending to agree:**
- Exact request/response schema for the charge endpoint.
- How you communicate a payment failure vs. a network timeout (we need to distinguish to decide whether to retry or compensate).

---

### Team 5 — Fulfillment Service

**What we need from you:**

One call during the Saga (step 3):

- **Fulfillment request** — we send `orderId`, item list, and `shippingAddress`. You return a `fulfillmentRef` and handle shipment asynchronously.

**What you consume from us:** Nothing directly — you receive the request from us.

**Pending to agree:**
- Exact schema for the fulfillment request, especially `shippingAddress` structure.
- Do you need us to send a cancellation call if the Saga compensates after you've already accepted the request?

---

## Saga flow (for reference)

```
POST /api/checkout/{checkoutId}/confirm
        │
        ▼
 1. Reserve stock        →  Team 2 (Inventory)
        │ fail → stop, return 409
        ▼
 2. Request payment      →  Team 4 (Payments)
        │ fail → release stock, return 409
        ▼
 3. Create order
        │
        ▼
 4. Request fulfillment  →  Team 5 (Fulfillment)
        │ fail → refund payment, release stock
        ▼
 5. Return { orderId, paymentRef, fulfillmentRef }
```

If compensation runs, the checkout status will be `COMPENSATED`.  
You can poll `GET /api/checkout/{checkoutId}` to track the current Saga state.

---

## Error format

All errors follow this structure:

```json
{
  "code": "VALIDATION_ERROR",
  "message": "qty must be > 0",
  "details": {}
}
```

Common codes:

| Code | Meaning |
|------|---------|
| `VALIDATION_ERROR` | Invalid request body or params |
| `NOT_FOUND` | Resource does not exist |
| `FORBIDDEN` | Cart/order does not belong to caller |
| `CONFLICT` | Idempotency key already used, stock failure, or payment failure |
| `INTERNAL_ERROR` | Unhandled Saga error |