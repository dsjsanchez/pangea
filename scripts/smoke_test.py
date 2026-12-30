"""Smoke test E2E contra un servidor en ejecución (comprador + proveedor; confirmación de pago vía proveedor FAKE,
ya que la transferencia real requiere confirmación manual de un administrador en Django Admin).

Uso (tras `docker compose up --build` y `seed_demo`):
    python scripts/smoke_test.py --url http://localhost:8000 --webhook-secret local-fake-webhook-secret

Las cuentas de proveedor ya no se autoregistran: las crea un administrador en Django Admin
(User + Store con owner=user). Para ejercitar el flujo de proveedor (publicar producto oculto
hasta revisión), pase --supplier-email/--supplier-password de una cuenta ya creada; si se omiten,
esa parte se salta y solo se valida el flujo de comprador contra el catálogo ya curado por seed_demo.
Sale con código != 0 si algo falla.
"""

import argparse
import hashlib
import hmac
import json
import sys
import urllib.error
import urllib.request
import uuid


def call(base, method, path, body=None, token=None, headers=None, raw=None):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request(base + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            payload = resp.read()
            return resp.status, json.loads(payload) if payload else None
    except urllib.error.HTTPError as exc:
        payload = exc.read()
        return exc.code, json.loads(payload) if payload else None


def expect(label, got, want):
    ok = got == want
    print(f"[{'OK' if ok else 'FAIL'}] {label}: {got}")
    if not ok:
        sys.exit(1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8000")
    ap.add_argument("--webhook-secret", default="local-fake-webhook-secret")
    ap.add_argument("--supplier-email", help="Cuenta de proveedor ya creada por un administrador (opcional).")
    ap.add_argument("--supplier-password", help="Contraseña de --supplier-email.")
    args = ap.parse_args()
    base = args.url.rstrip("/")
    password = f"Sm0ke-{uuid.uuid4().hex}"

    expect("health live", call(base, "GET", "/health/live/")[0], 200)
    expect("health ready", call(base, "GET", "/health/ready/")[0], 200)

    # --- Proveedor (opcional): publica un producto que queda oculto hasta que lo revise un administrador ---
    if args.supplier_email and args.supplier_password:
        status, login = call(base, "POST", "/api/v1/auth/login/", {"email": args.supplier_email, "password": args.supplier_password})
        expect("supplier login", status, 200)
        supplier_token = login["access"]
        status, new_offer = call(
            base, "POST", "/api/v1/supplier/products/",
            {"name": "Producto de prueba", "price": "3.33", "stock": 10}, supplier_token,
        )
        expect("supplier creates product", status, 201)
        status, _ = call(
            base, "GET", f"/api/v1/products/{new_offer['product_id']}/?market=sauces", token=supplier_token
        )
        expect("unreviewed product is hidden from the public catalog", status, 404)
    else:
        print("[SKIP] flujo de proveedor: pase --supplier-email/--supplier-password para probarlo.")

    # --- Comprador: usa el catálogo ya curado por seed_demo ---
    email = f"smoke-{uuid.uuid4().hex[:8]}@example.com"
    status, reg = call(base, "POST", "/api/v1/auth/register/", {"email": email, "password": password})
    expect("register customer", status, 201)
    token = reg["access"]

    status, listing = call(base, "GET", "/api/v1/products/?market=sauces&in_stock=true&page_size=1")
    expect("catalog list", status, 200)
    product = listing["results"][0]
    expect("product has a single curated price", product["price"] is not None, True)
    product_unit_id = product["units"][0]["product_unit_id"]

    status, addr = call(base, "POST", "/api/v1/addresses/", {"address_line": "Av. Smoke 1", "city": "Quito"}, token)
    expect("create address", status, 201)
    status, _ = call(
        base, "POST", "/api/v1/cart/items/",
        {
            "market_id": product["market_id"],
            "offer_id": product["offer_id"],
            "product_unit_id": product_unit_id,
            "quantity": 1,
        }, token,
    )
    expect("add to cart", status, 201)
    status, quote = call(base, "POST", "/api/v1/checkout/quote/", {"address_id": addr["id"]}, token)
    expect("quote", status, 201)
    key = f"smoke-{uuid.uuid4().hex}"
    status, order = call(base, "POST", "/api/v1/orders/", {"quote_id": quote["id"]}, token, {"Idempotency-Key": key})
    expect("create order", status, 201)
    status, again = call(base, "POST", "/api/v1/orders/", {"quote_id": quote["id"]}, token, {"Idempotency-Key": key})
    expect("idempotent replay returns same order", (status, again["id"]), (200, order["id"]))

    # Transferencia bancaria: el cliente ve las instrucciones; no hay webhook automático.
    status, transfer_attempt = call(base, "POST", f"/api/v1/orders/{order['id']}/payments/", {"provider": "transfer"}, token)
    expect("create transfer payment", status, 201)
    expect("transfer has bank instructions", bool(transfer_attempt["instructions"]), True)
    status, webhook_rejected = call(base, "POST", "/api/v1/webhooks/payments/transfer/", {})
    expect("transfer has no automatic webhook", status, 400)

    # Para probar el pago de punta a punta sin un administrador, usamos un segundo pedido con el proveedor simulado.
    status, _ = call(
        base, "POST", "/api/v1/cart/items/",
        {
            "market_id": product["market_id"],
            "offer_id": product["offer_id"],
            "product_unit_id": product_unit_id,
            "quantity": 1,
        }, token,
    )
    expect("add to cart (second order)", status, 201)
    status, quote2 = call(base, "POST", "/api/v1/checkout/quote/", {"address_id": addr["id"]}, token)
    expect("quote (second order)", status, 201)
    status, order2 = call(
        base, "POST", "/api/v1/orders/", {"quote_id": quote2["id"]}, token, {"Idempotency-Key": f"smoke-{uuid.uuid4().hex}"},
    )
    expect("create order (second order)", status, 201)
    status, attempt = call(base, "POST", f"/api/v1/orders/{order2['id']}/payments/", {"provider": "fake"}, token)
    expect("create fake payment", status, 201)

    body = json.dumps({
        "event_id": uuid.uuid4().hex, "reference": attempt["reference"], "status": "SUCCEEDED",
        "amount": attempt["amount"], "currency": attempt["currency"],
    }).encode()
    sig = hmac.new(args.webhook_secret.encode(), body, hashlib.sha256).hexdigest()
    status, hook = call(base, "POST", "/api/v1/webhooks/payments/fake/", raw=body, headers={"X-Fake-Signature": sig})
    expect("signed webhook", (status, hook["result"]), (200, "PROCESSED"))
    status, bad = call(base, "POST", "/api/v1/webhooks/payments/fake/", raw=body, headers={"X-Fake-Signature": "bad"})
    expect("forged webhook rejected", status, 401)

    status, detail = call(base, "GET", f"/api/v1/orders/{order2['id']}/", token=token)
    expect("order is preparing", (status, detail["status"]), (200, "PREPARING"))
    status, delivery = call(base, "GET", f"/api/v1/orders/{order2['id']}/delivery/", token=token)
    expect("delivery visible", (status, delivery["status"]), (200, "PENDING"))

    status, other = call(base, "POST", "/api/v1/auth/register/", {"email": f"o-{email}", "password": password})
    status, _ = call(base, "GET", f"/api/v1/orders/{order2['id']}/", token=other["access"])
    expect("another customer cannot read the order", status, 404)
    print("SMOKE TEST OK")


if __name__ == "__main__":
    main()
