# DECISIONS.md — supuestos, bloqueos y pendientes

Registro de decisiones tomadas durante la construcción del MVP y de lo que **no** se pudo (o no se debía) asumir.

## 1. Bloqueos (requieren información o autorización externa)

| Tema | Estado | Qué hay hoy |
|---|---|---|
| Datafast | **Bloqueado**: no hay documentación oficial, credenciales sandbox ni homologación | `PaymentProvider` (create_payment, verify_event, get_status, refund) + `FakePaymentProvider` (HMAC) solo para local/pruebas. `DatafastProvider` existe solo como marcador: lanza `ProviderUnavailable`. No se inventó ningún endpoint, firma ni campo. |
| Supermaxi / Mi Comisariato | **Bloqueado**: sin autorización, términos revisados ni acceso API/feed | `SourceAdapter` + adaptadores `fixture` y `synthetic` (claramente simulados). No hay scraping, Scrapy ni Playwright; no se descargan imágenes de terceros. |
| Facturación electrónica | Fuera del MVP | — |
| Proveedor de correo, S3 y hosting | Sin definir | Correo por consola; S3 compatible configurable por `AWS_*` (extra `s3`), disco local por defecto. |
| App/API de repartidor | Rol no confirmado | Existe el grupo `Courier` y la asignación en admin. **No** hay API de repartidor, comisiones ni liquidaciones. |

## 2. Supuestos de negocio (todos configurables; cambiar cuando se confirmen)

- **Impuestos**: no se asume ninguna tasa legal. `DEFAULT_TAX_RATE=0`; `Product.tax_rate` permite sobrescribir. Los precios se tratan como **sin impuesto** y el impuesto se suma (redondeo half-up por línea). Si el precio publicado incluye IVA, hay que cambiar `orders.services.price_cart`.
- **Entrega**: tarifa por `DeliveryZone` (coincidencia exacta de ciudad, sin distinguir mayúsculas); si no hay zona, `DELIVERY_FIXED_FEE` (por defecto 0.00) salvo `DELIVERY_REQUIRE_ZONE=true`. La zona `DEMO - Quito` de `seed_demo` es solo de demostración.
- **Recargo/margen sobre productos externos**: no se aplica (precio de la oferta = precio de la fuente).
- **Vigencias**: cotización 10 min (`QUOTE_TTL_SECONDS`), ventana de pago 30 min (`PAYMENT_WINDOW_MINUTES`).
- **Productos externos**: `EXTERNAL_ITEMS_POLICY=NOTICE` (aviso de disponibilidad no garantizada) o `CONFIRMATION` (el pedido pagado espera la confirmación de un operador antes de pasar a preparación).
- **Stock**: la reserva ocurre al crear el pedido; al confirmarse el pago se convierte en salida (`stock_on_hand` baja). Si se cancela un pedido pagado por personal, el stock se **reingresa** (`RETURN`) y el pedido queda con `refund_status=PENDING`.
- **Cancelación**: el cliente solo cancela pedidos `PENDING_PAYMENT`. Un pedido pagado nunca se cancela automáticamente; solo personal con motivo obligatorio, con compensación explícita y auditada. La devolución real se ejecuta por el proveedor solo si lo soporta (la acción de admin requiere el permiso `refund_paymentattempt`).
- **Carrito**: al crear el pedido el carrito se cierra; si el pedido se cancela o expira, el cliente debe volver a armarlo.
- **Pago tardío**: si llega un pago confirmado para un pedido ya cancelado/expirado, el intento queda `SUCCEEDED`, el pedido pasa a `PAYMENT_REVIEW` y se alerta; no se crea un pedido nuevo ni se descuenta stock. "Aceptar" la revisión solo es posible si el stock no fue liberado; de lo contrario se debe cancelar y devolver.
- **Montos distintos / moneda distinta** en un pago exitoso: el intento no se marca pagado y el pedido va a `PAYMENT_REVIEW`.
- **Pago duplicado** sobre un pedido ya pagado (otro intento): se registra y alerta (`DUPLICATE_PAYMENT`); requiere devolución manual.

## 3. Decisiones técnicas

- Django 5.2 LTS, DRF, Simple JWT (rotación + lista negra del refresh; el *access* sigue válido hasta su expiración de 15 min tras el logout, es la naturaleza de un JWT sin estado), drf-spectacular, PostgreSQL, Redis, Celery.
- **Bloqueo de importación en PostgreSQL** (no en Redis): `ImportRun` `RUNNING` único por fuente (índice parcial) + heartbeat por lote y expiración (`IMPORT_LOCK_TTL_SECONDS`). Así Redis nunca es fuente de verdad.
- **Beat estático** (`CELERY_BEAT_SCHEDULE`): sin `django-celery-beat`. La hora diaria de importación es por fuente (`ImportSource.schedule_time`, America/Guayaquil) y una tarea cada 5 min despacha las vencidas (máx. `IMPORT_MAX_ATTEMPTS_PER_DAY` fallidas/día). Debe correr **una sola** instancia de beat.
- Orden de bloqueo uniforme: usuario → pedido → intento de pago/entrega → inventario (por id de oferta) para evitar interbloqueos.
- Encolado con `transaction.on_commit` y tolerante a fallos del broker; lo crítico (expiración, reconciliación, importación) tiene tarea periódica de recuperación.
- Búsqueda de catálogo: `ILIKE` sobre `UPPER(name)` con índice GIN trigram (`pg_trgm`, creado en la migración 0001 de `catalog`; requiere rol con permiso de crear extensiones). Búsqueda por marca no tiene índice propio.
- La disponibilidad de ofertas propias se **deriva** del inventario (anotación SQL); la de externas es la reportada por la fuente (`UNKNOWN` si no se sabe).
- Productos importados nacen como `is_provisional=True` con SKU `<slug-tienda>-<external_id>`; **no se fusionan por nombre**. Un operador puede reasignar la oferta a otro producto en admin. La importación no pisa datos del producto ya existente, ni precios/inventario propios.
- Ofertas ausentes: solo tras una corrida **completa**, con umbrales (`max_absent_ratio` 20 %, `max_drop_ratio` 30 %, feed vacío); si no se cumplen se alerta y no se desactiva nada. Nunca se borran ofertas.
- Seguridad: throttling por alcance (login, registro, reset, checkout, pagos, webhook), validación de archivos CSV (2 MB, 5 000 filas, UTF-8, columnas conocidas), defensa SSRF (`assert_public_http_url`) disponible para adaptadores reales, logs JSON con `request_id`/`order_id` y sin tokens, payload de eventos de pago con *allowlist* (nunca PAN/CVV).
- El registro con un email ya existente responde 400 (revela existencia de la cuenta); se mitiga con throttling. Se puede cambiar a respuesta neutra + correo si el negocio lo prefiere.

## 4. Limitaciones conocidas

- No hay flujo de devoluciones parciales ni de sustituciones de productos.
- `FakePaymentProvider.get_status` lee el estado simulado guardado en el intento (lo escribe `simulate_payment`); un proveedor real debe consultar al proveedor.
- Las pruebas de rendimiento se hicieron en un entorno de laptop (ver [docs/PERFORMANCE.md](docs/PERFORMANCE.md)); no representan producción.
- Verificado localmente: `docker compose up --build` levanta db, redis, web, worker y beat; `scripts/smoke_test.py` pasa de punta a punta (registro → pedido → pago simulado → entrega) y el worker procesa las notificaciones. No se ha desplegado en un host real ni se probó el Compose con `config.settings.production` (requiere HTTPS/proxy).
- Las claves del `.env.example` son de ejemplo; no hay secretos reales en el repositorio.

## 5. Pendientes de confirmación (del brief)

1. Credenciales y contrato Datafast.
2. Autorización y mecanismo de acceso a los catálogos (API/feed/archivo).
3. Reglas de impuestos y facturación.
4. Recargos y margen sobre productos externos.
5. Disponibilidad y sustituciones.
6. Zonas y tarifas de entrega.
7. Cancelaciones y devoluciones (política y plazos).
8. Rol del repartidor (modelo comercial).
9. Proveedor de correo, S3 y hosting.
