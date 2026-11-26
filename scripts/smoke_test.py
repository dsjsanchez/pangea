"""Smoke test E2E contra un servidor en ejecución (proveedor de pagos FAKE).

Uso (tras `docker compose up --build` y `seed_demo`):
    python scripts/smoke_test.py --url http://localhost:8000 --webhook-secret local-fake-webhook-secret

Registra un cliente nuevo, agrega un producto propio, cotiza, crea el pedido, inicia el pago, envía el webhook
firmado y consulta pedido y entrega. Sale con código != 0 si algo falla.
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
    args = ap.parse_args()
    base = args.url.rstrip("/")

    expect("health live", call(base, "GET", "/health/live/")[0], 200)
    expect("health ready", call(base, "GET", "/health/ready/")[0], 200)

    email = f"smoke-{uuid.uuid4().hex[:8]}@example.com"
    password = f"Sm0ke-{uuid.uuid4().hex}"
    status, reg = call(base, "POST", "/api/v1/auth/register/", {"email": email, "password": password})
    expect("register", status, 201)
    token = reg["access"]

    status, products = call(base, "GET", "/api/v1/stores/")
    own = next(s for s in products["results"] if s["store_type"] == "OWN")
    status, listing = call(base, "GET", f"/api/v1/products/?store={own['slug']}&availability=AVAILABLE")
    expect("catalog list", status, 200)
    product = listing["results"][0]
    status, offers = call(base, "GET", f"/api/v1/products/{product['id']}/offers/")
    offer = offers["results"][0]

    status, addr = call(base, "POST", "/api/v1/addresses/", {"address_line": "Av. Smoke 1", "city": "Quito"}, token)
    expect("create address", status, 201)
    status, _ = call(base, "POST", "/api/v1/cart/items/", {"offer_id": offer["id"], "quantity": 1}, token)
    expect("add to cart", status, 201)
    status, quote = call(base, "POST", "/api/v1/checkout/quote/", {"address_id": addr["id"]}, token)
    expect("quote", status, 201)
    key = f"smoke-{uuid.uuid4().hex}"
    status, order = call(base, "POST", "/api/v1/orders/", {"quote_id": quote["id"]}, token, {"Idempotency-Key": key})
    expect("create order", status, 201)
    status, again = call(base, "POST", "/api/v1/orders/", {"quote_id": quote["id"]}, token, {"Idempotency-Key": key})
    expect("idempotent replay returns same order", (status, again["id"]), (200, order["id"]))

    status, attempt = call(base, "POST", f"/api/v1/orders/{order['id']}/payments/", {}, token)
    expect("create payment", status, 201)

    body = json.dumps({
        "event_id": uuid.uuid4().hex, "reference": attempt["reference"], "status": "SUCCEEDED",
        "amount": attempt["amount"], "currency": attempt["currency"],
    }).encode()
    sig = hmac.new(args.webhook_secret.encode(), body, hashlib.sha256).hexdigest()
    status, hook = call(base, "POST", "/api/v1/webhooks/payments/fake/", raw=body, headers={"X-Fake-Signature": sig})
    expect("signed webhook", (status, hook["result"]), (200, "PROCESSED"))
    status, bad = call(base, "POST", "/api/v1/webhooks/payments/fake/", raw=body, headers={"X-Fake-Signature": "bad"})
    expect("forged webhook rejected", status, 401)

    status, detail = call(base, "GET", f"/api/v1/orders/{order['id']}/", token=token)
    expect("order is preparing", (status, detail["status"]), (200, "PREPARING"))
    status, delivery = call(base, "GET", f"/api/v1/orders/{order['id']}/delivery/", token=token)
    expect("delivery visible", (status, delivery["status"]), (200, "PENDING"))

    status, other = call(base, "POST", "/api/v1/auth/register/", {"email": f"o-{email}", "password": password})
    status, _ = call(base, "GET", f"/api/v1/orders/{order['id']}/", token=other["access"])
    expect("another customer cannot read the order", status, 404)
    print("SMOKE TEST OK")


if __name__ == "__main__":
    main()
