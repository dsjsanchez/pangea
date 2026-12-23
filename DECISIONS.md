# DECISIONS.md — supuestos, bloqueos y pendientes

Registro de decisiones tomadas durante la construcción del MVP y de lo que **no** se pudo (o no se debía) asumir.

> **Pivote de modelo de negocio (2026-12-16)**: el proyecto pasó de "catálogo propio + supermercados externos
> escaneados + Datafast" a un modelo de **3 roles** (proveedor, administrador, cliente) con **transferencia
> bancaria** como único medio de pago real. Se retiró por completo el adaptador Datafast y el sistema de
> importación/scraping de supermercados (`apps/integrations`, `SourceAdapter`, `ImportRun`). Las secciones de
> abajo reflejan el estado actual; las menciones a Datafast/Supermaxi/Mi Comisariato de versiones anteriores de
> este documento quedaron obsoletas y se eliminaron.

## 1. Modelo de negocio actual

- **Proveedor**: no se autoregistra (`POST /auth/register-supplier/` fue retirado el 2026-12-20). Un administrador
  crea su `User` y su `Store` (con `owner` = ese usuario) desde Django Admin. Con esas credenciales, el proveedor
  publica sus propios productos vía `POST /supplier/products/` (uno por uno) o CSV
  (`POST /supplier/products/import-csv/`, hasta 5000 filas). Mantiene su propio precio y stock
  (`PATCH /supplier/products/{id}/`). No ve ni edita ofertas de otros proveedores; no tiene acceso a Django Admin.
- **Administrador**: opera desde Django Admin. Cuando varios proveedores publican "el mismo" producto, ve todas
  sus ofertas (precio, proveedor, stock) en el detalle del `Product` y elige cuál es `selected_offer` — la única
  que verá el cliente. También puede **fusionar duplicados**: si dos proveedores crearon productos distintos para
  lo mismo, reasigna el campo `product` de una `Offer` al producto canónico desde el admin de `Offer`.
- **Cliente**: ve una lista de productos con **un solo precio y proveedor por producto** (el elegido por el
  administrador), puede buscar/filtrar y comprar una cantidad determinada. Nunca ve ni compara ofertas de
  distintos proveedores para el mismo producto.

## 2. Bloqueos (requieren información o autorización externa)

| Tema | Estado | Qué hay hoy |
|---|---|---|
| Transferencia bancaria | **Confirmación manual, sin integración bancaria real** | `TransferPaymentProvider` solo genera instrucciones (cuenta configurada por `BANK_TRANSFER_*`) y acepta un comprobante subido por el cliente (`PaymentAttempt.receipt`). Un administrador confirma o rechaza desde Django Admin (permiso `payments.confirm_paymentattempt`); internamente reutiliza el mismo camino que un webhook (`payments.services.process_event`), así que no duplica pagos ni pedidos. No hay conciliación automática con ningún banco. |
| Facturación electrónica | Fuera del MVP | — |
| Proveedor de correo, S3 y hosting | Sin definir | Correo por consola; S3 compatible configurable por `AWS_*` (extra `s3`), disco local por defecto. |
| App/API de repartidor | Rol no confirmado | Existe el grupo `Courier` y la asignación en admin. **No** hay API de repartidor, comisiones ni liquidaciones. |
| Verificación/onboarding de proveedores | Sin definir | El registro de proveedor es autoservicio e inmediato (sin aprobación previa); el administrador puede desactivar una `Store` (`status=INACTIVE`) si hay un problema, lo que oculta todas sus ofertas. |

## 3. Supuestos de negocio (todos configurables; cambiar cuando se confirmen)

- **Impuestos**: no se asume ninguna tasa legal. `DEFAULT_TAX_RATE=0`; `Product.tax_rate` permite sobrescribir. Los precios se tratan como **sin impuesto** y el impuesto se suma (redondeo half-up por línea). Si el precio publicado incluye IVA, hay que cambiar `orders.services.price_cart`.
- **Entrega**: tarifa por `DeliveryZone` (coincidencia exacta de ciudad, sin distinguir mayúsculas); si no hay zona, `DELIVERY_FIXED_FEE` (por defecto 0.00) salvo `DELIVERY_REQUIRE_ZONE=true`. La zona `DEMO - Quito` de `seed_demo` es solo de demostración.
- **Comisión de la plataforma sobre ventas de proveedores**: no se implementa (el precio de la oferta es el que paga el cliente, íntegro). Si el negocio cobra comisión, hay que definir cómo y dónde se registra (no asumido).
- **Vigencias**: cotización 10 min (`QUOTE_TTL_SECONDS`), ventana de pago 30 min (`PAYMENT_WINDOW_MINUTES`).
- **Stock**: cada oferta (de cualquier proveedor) tiene su propio inventario. La reserva ocurre al crear el pedido; al confirmarse el pago se convierte en salida (`stock_on_hand` baja). Si se cancela un pedido pagado por personal, el stock se **reingresa** (`RETURN`) y el pedido queda con `refund_status=PENDING`.
- **Cancelación**: el cliente solo cancela pedidos `PENDING_PAYMENT`. Un pedido pagado nunca se cancela automáticamente; solo personal con motivo obligatorio, con compensación explícita y auditada. La devolución de una transferencia ya confirmada se gestiona fuera del sistema (reverso bancario); `TransferPaymentProvider.supports_refund = False`.
- **Carrito**: al crear el pedido el carrito se cierra; si el pedido se cancela o expira, el cliente debe volver a armarlo.
- **Pago tardío**: si llega una confirmación para un pedido ya cancelado/expirado, el intento queda `SUCCEEDED`, el pedido pasa a `PAYMENT_REVIEW` y se alerta; no se crea un pedido nuevo ni se descuenta stock. "Aceptar" la revisión solo es posible si el stock no fue liberado; de lo contrario se debe cancelar.
- **Montos distintos / moneda distinta** en una confirmación: el intento no se marca pagado y el pedido va a `PAYMENT_REVIEW` (no debería ocurrir con transferencia ya que el monto lo fija el sistema, pero el código lo valida igual por consistencia con `fake`).

## 4. Decisiones técnicas

- Django 5.2 LTS, DRF, Simple JWT (rotación + lista negra del refresh; el *access* sigue válido hasta su expiración de 15 min tras el logout, es la naturaleza de un JWT sin estado), drf-spectacular, PostgreSQL, Redis, Celery.
- **Catálogo = canónico + ofertas**: `Product` (canónico, con `selected_offer`) y `Offer` (proveedor + precio + stock). `UniqueConstraint(store, product)`: un proveedor no puede tener dos ofertas sobre el mismo producto.
- **Curaduría en Django Admin, no en una API nueva**: el detalle de `Product` muestra un inline de todas sus `Offer` y un campo `selected_offer` restringido (vía `ModelAdmin.get_form`) a las ofertas de ese mismo producto. Fusionar duplicados es reasignar `Offer.product` desde el admin de `Offer`. Se evitó construir un "panel de administrador" aparte porque Django Admin ya cumple ese rol, como pide el resto del proyecto.
- **Transferencia reutiliza el pipeline de pagos**: `confirm_transfer()` arma un `ProviderEvent` sintético y lo pasa por el mismo `process_event()` que procesan los webhooks reales (`fake`), así que toda la lógica de mismatch, pago tardío, idempotencia y auditoría es una sola implementación.
- Orden de bloqueo uniforme: usuario → pedido → intento de pago/entrega → inventario (por id de oferta) para evitar interbloqueos.
- Encolado con `transaction.on_commit` y tolerante a fallos del broker; lo crítico (expiración, reconciliación) tiene tarea periódica de recuperación.
- Búsqueda de catálogo: `ILIKE` sobre `UPPER(name)`/`UPPER(brand)` con índices GIN trigram (`pg_trgm`, creado en la migración 0001 de `catalog`; requiere rol con permiso de crear extensiones).
- Productos nuevos de un proveedor nacen como `is_provisional=True`; **no se fusionan automáticamente por nombre** (ver fusión manual arriba).
- Seguridad: throttling por alcance (login, registro, reset, checkout, pagos, webhook), validación de archivos CSV (2 MB, 5 000 filas, UTF-8, columnas conocidas) y de comprobantes de transferencia (5 MB, solo pdf/jpg/jpeg/png), logs JSON con `request_id`/`order_id` y sin tokens, payload de eventos de pago con *allowlist* (nunca PAN/CVV/datos bancarios del cliente).
- El registro con un email ya existente responde 400 (revela existencia de la cuenta); se mitiga con throttling. Se puede cambiar a respuesta neutra + correo si el negocio lo prefiere.

## 5. Limitaciones conocidas

- No hay flujo de devoluciones parciales ni de sustituciones de productos.
- No hay aprobación previa de proveedores ni verificación de identidad/RUC antes de vender.
- `FakePaymentProvider` existe solo para desarrollo/pruebas automatizadas del pipeline de pagos; **nunca** debe habilitarse en producción (`PAYMENT_FAKE_ENABLED=false` por defecto fuera de `local`).
- Las pruebas de rendimiento del catálogo (ver [docs/PERFORMANCE.md](docs/PERFORMANCE.md)) son anteriores a este pivote: midieron el modelo con tienda propia + supermercados externos, no el modelo de proveedores actual. Las consultas cambiaron (ya no hay comparación de ofertas en el listado público), pero no se repitió la medición.
- Verificado localmente tras el pivote: `docker compose up --build` levanta db, redis, web, worker y beat sobre un volumen limpio; `scripts/smoke_test.py` cubre registro de proveedor → producto oculto hasta curarlo → cliente compra con `transfer` (ve instrucciones, sin webhook automático) → segundo pedido pagado con `fake` de punta a punta → entrega. No se ha desplegado en un host real ni se probó con `config.settings.production`.
- Las claves del `.env.example` son de ejemplo; no hay secretos reales en el repositorio.

## 6. Pendientes de confirmación

1. Cuenta(s) bancaria(s) reales para `BANK_TRANSFER_*` y quién(es) tendrá el permiso `confirm_paymentattempt`.
2. Si la plataforma cobra comisión a los proveedores y cómo se liquida.
3. Si los proveedores necesitan aprobación/verificación antes de poder vender.
4. Reglas de impuestos y facturación.
5. Zonas y tarifas de entrega.
6. Cancelaciones y devoluciones (política y plazos) más allá de lo ya implementado.
7. Rol del repartidor (modelo comercial).
8. Proveedor de correo, S3 y hosting.
