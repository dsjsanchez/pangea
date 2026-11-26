# Diagrama de entidades

```mermaid
erDiagram
    User ||--o{ Address : tiene
    User ||--o{ Cart : tiene
    Cart ||--o{ CartItem : contiene
    Offer ||--o{ CartItem : "referenciada por"
    Store ||--o{ Offer : publica
    Product ||--o{ Offer : "tiene ofertas"
    Category ||--o{ Product : clasifica
    Category ||--o{ Category : "padre/hijo"
    Offer ||--o{ PriceHistory : registra
    Offer ||--o| Inventory : "solo tienda propia"
    Inventory ||--o{ StockMovement : "libro de movimientos"
    User ||--o{ Quote : solicita
    Quote ||--o| Order : "se consume en"
    User ||--o{ Order : realiza
    Order ||--|{ OrderItem : "snapshot"
    Order ||--o{ OrderStatusHistory : historial
    Order ||--o{ PaymentAttempt : "intentos de pago"
    PaymentAttempt ||--o{ PaymentEvent : "eventos del proveedor"
    Order ||--o| Delivery : "se crea al pagar"
    Delivery ||--o{ DeliveryEvent : "estados e incidencias"
    User ||--o{ Delivery : "repartidor (opcional)"
    Store ||--o{ ImportSource : alimenta
    ImportSource ||--o{ ImportRun : ejecuta
    DeliveryZone }o--o{ Address : "tarifa por ciudad"
    User ||--o{ AuditLog : actor

    User { bigint id PK
           string email "único, normalizado (minúsculas)"
           string phone
           bool is_active }
    Store { string slug UK
            string store_type "OWN | EXTERNAL (un solo OWN)"
            string status }
    Product { string internal_sku UK
              string barcode
              bool is_provisional
              decimal tax_rate "opcional" }
    Offer { string external_id "UK con store"
            decimal price
            string availability "AVAILABLE | UNAVAILABLE | UNKNOWN"
            datetime last_seen_at }
    Inventory { int stock_on_hand "CHECK >= 0"
                int reserved "CHECK <= stock_on_hand" }
    Order { uuid id PK
            string idempotency_key "UK con user"
            string status
            decimal total
            string refund_status }
    PaymentAttempt { uuid id PK
                     string reference UK
                     string status
                     decimal amount }
    PaymentEvent { string provider_event_id "UK con provider"
                   string result }
    ImportRun { string status
                bool is_complete
                int found
                int created }
```

## Restricciones relevantes en BD

| Tabla | Restricción |
|---|---|
| `catalog_offer` | `UNIQUE (store, external_id)`, `CHECK price >= 0`, índices `(product, store)`, `(store, last_seen_at)` |
| `catalog_store` | un único `store_type = 'OWN'` (índice único parcial) |
| `catalog_product` | índice GIN trigram sobre `UPPER(name)` (búsqueda `icontains`) |
| `inventory_inventory` | `CHECK stock_on_hand >= 0`, `CHECK reserved >= 0`, `CHECK reserved <= stock_on_hand` |
| `inventory_stockmovement` | `UNIQUE (order, inventory, movement_type)` -> reservar/liberar/consumir/reingresar es idempotente |
| `carts_cart` | un carrito activo por usuario (índice único parcial) |
| `carts_cartitem` | `UNIQUE (cart, offer)`, `CHECK quantity > 0` |
| `orders_order` | `UNIQUE (user, idempotency_key)` |
| `payments_paymentattempt` | `reference` único; un único intento abierto (CREATED/PENDING) por pedido |
| `payments_paymentevent` | `UNIQUE (provider, provider_event_id)` |
| `integrations_importrun` | una sola corrida `RUNNING` por fuente (bloqueo) |
