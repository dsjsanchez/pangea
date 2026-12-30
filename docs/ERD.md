# Diagrama de entidades

```mermaid
erDiagram
    User ||--o{ Address : tiene
    User ||--o| Store : "es proveedor de (opcional)"
    Market ||--o{ Store : "asigna un mercado único"
    User ||--o{ Cart : tiene
    Cart ||--o{ CartItem : contiene
    Offer ||--o{ CartItem : "referenciada por"
    Store ||--o{ Offer : publica
    Product ||--o{ Offer : "tiene ofertas de proveedores"
    Market ||--o{ MarketProductSelection : "selecciona"
    Product ||--o{ MarketProductSelection : "catálogo por mercado"
    Offer ||--o| MarketProductSelection : "oferta curada"
    Category ||--o{ Product : clasifica
    Category ||--o{ Category : "padre/hijo"
    Offer ||--o{ PriceHistory : registra
    Offer ||--o| Inventory : "stock del proveedor"
    Inventory ||--o{ StockMovement : "libro de movimientos"
    User ||--o{ Quote : solicita
    Quote ||--o| Order : "se consume en"
    User ||--o{ Order : realiza
    Order ||--|{ OrderItem : "snapshot"
    Order ||--o{ OrderStatusHistory : historial
    Order ||--o{ PaymentAttempt : "intentos de pago"
    PaymentAttempt ||--o{ PaymentEvent : "eventos (webhook o confirmación manual)"
    Order ||--o| Delivery : "se crea al pagar"
    Delivery ||--o{ DeliveryEvent : "estados e incidencias"
    User ||--o{ Delivery : "repartidor (opcional)"
    DeliveryZone }o--o{ Address : "tarifa por ciudad"
    User ||--o{ AuditLog : actor

    User { bigint id PK
           string email "único, normalizado (minúsculas)"
           string phone
           bool is_active }
    Market { bigint id PK
             string name
             string slug UK }
    Store { string slug UK
            bigint owner_id FK "OneToOne con User (el proveedor)"
            bigint market_id FK "un único mercado, asignado por el administrador"
            string status "ACTIVE | INACTIVE" }
    MarketProductSelection { bigint market_id FK
                             bigint product_id FK
                             bigint offer_id FK "única oferta visible en ese mercado" }
    Product { string internal_sku UK
              string barcode
              bool is_provisional "pendiente de revisión del administrador"
              decimal tax_rate "opcional" }
    Offer { bigint product_id FK
            bigint store_id FK
            string supplier_sku "informativo, no único globalmente"
            decimal price
            bool is_active "el proveedor puede pausarla" }
    Inventory { int stock_on_hand "CHECK >= 0"
                int reserved "CHECK <= stock_on_hand" }
    Order { uuid id PK
            string idempotency_key "UK con user"
            string status
            decimal total
            string refund_status }
    PaymentAttempt { uuid id PK
                     string provider "fake (pruebas) | transfer (real)"
                     string reference UK
                     string status
                     decimal amount
                     file receipt "comprobante de transferencia" }
    PaymentEvent { string provider_event_id "UK con provider"
                   string result }
```

## Restricciones relevantes en BD

| Tabla | Restricción |
|---|---|
| `catalog_offer` | `UNIQUE (store, product)` (un proveedor no duplica oferta sobre el mismo producto), `CHECK price >= 0`, índices `(product, store)`, `(store, is_active)` |
| `catalog_marketproductselection` | `UNIQUE (market, product)` (una oferta visible por producto y mercado) |
| `catalog_store` | `owner` único (`OneToOneField` a `User`); exactamente un `market` asignado por el administrador |
| `inventory_inventory` | `CHECK stock_on_hand >= 0`, `CHECK reserved >= 0`, `CHECK reserved <= stock_on_hand` (aplica a la oferta de cualquier proveedor) |
| `inventory_stockmovement` | `UNIQUE (order, inventory, movement_type)` -> reservar/liberar/consumir/reingresar es idempotente |
| `carts_cart` | un carrito activo por usuario (índice único parcial) |
| `carts_cartitem` | `UNIQUE (cart, offer)`, `CHECK quantity > 0` |
| `orders_order` | `UNIQUE (user, idempotency_key)` |
| `payments_paymentattempt` | `reference` único; un único intento abierto (CREATED/PENDING) por pedido; permisos `refund_paymentattempt` y `confirm_paymentattempt` |
| `payments_paymentevent` | `UNIQUE (provider, provider_event_id)` — también cubre las confirmaciones manuales de transferencia (`event_id` sintético) |
