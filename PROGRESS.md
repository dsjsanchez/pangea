# Estado del proyecto Pangea (checkpoint de contexto)

> Generado automáticamente para continuar trabajo en una nueva sesión/conversación.
> Este documento resume TODO el proyecto: la especificación original y el
> pivote de negocio aplicado sobre ella (que la reemplaza parcialmente, ver
> sección "Qué cambió respecto a la especificación original").

## Qué es Pangea (contexto general del proyecto)

Backend de e-commerce MVP para Ecuador, construido a partir de
[Especificacion_Backend_Ecommerce.md](Especificacion_Backend_Ecommerce.md)
(spec original en español, brief para agente de programación). Stack:
Django 5.2 + DRF + PostgreSQL + Redis + Celery/Beat, Docker Compose,
JWT (Simple JWT con rotación/blacklist), drf-spectacular (OpenAPI),
monolito modular por apps (no microservicios). Dinero siempre como
Decimal/USD (nunca float); persistencia en UTC, presentación en
America/Guayaquil. API versionada en `/api/v1/`.

La spec original pedía 5 fases (config/Docker/CI/catálogo/admin →
inventario/carrito/checkout → pagos Datafast/delivery → importador de
48k ofertas de supermercados externos (Supermaxi, Mi Comisariato) →
hardening/docs/despliegue) y **se completaron todas** en sesiones
anteriores a este checkpoint, incluyendo el importador de catálogo externo,
Datafast como proveedor de pago, y el modelo multi-oferta (varios
comercios ofreciendo el mismo producto con precio/disponibilidad propios).

### Qué cambió respecto a la especificación original (pivote de negocio)

El usuario decidió abandonar dos partes de la spec original:
1. **Scraping/importación de supermercados externos** (`apps/integrations/`,
   `ImportRun`, adaptadores de fuente, Celery Beat diario) → **eliminado
   por completo**.
2. **Datafast como pasarela de pago** → **reemplazado** por transferencia
   bancaria con confirmación manual del admin (sin webhooks de banco).

Y se introdujo un modelo de negocio nuevo no contemplado en la spec
original (la spec decía explícitamente "No incluye marketplace de
vendedores autónomos ... salvo aprobación posterior" — esta aprobación
ocurrió en esta sesión):
- **3 roles**: Proveedor (se auto-registra y publica sus propios
  productos/ofertas vía API o CSV), Administrador (cura qué oferta de
  qué proveedor ve el cliente por producto, puede fusionar duplicados),
  Comprador (ve un precio único y simple por producto, sin comparar
  ofertas).

Todo lo demás de la spec original (modelo de usuarios/direcciones,
carrito, checkout con cotización e idempotencia, estados de pedido,
inventario con reservas atómicas, delivery básico, Django Admin,
seguridad/CORS/rate-limits, criterios de aceptación de concurrencia)
**se mantiene vigente tal cual la spec** y sigue implementado y testeado.

## Resumen del pivote de negocio (COMPLETADO)

Se eliminó por completo Datafast y el scraping de supermercados externos
(`apps/integrations/`), reemplazando el modelo por:

- **3 roles**: Proveedor (self-publica productos/ofertas), Administrador (cura
  qué oferta ve el cliente), Comprador.
- **Pago único**: transferencia bancaria con confirmación manual del admin
  (subida de comprobante + acción admin confirm/reject). Se mantiene el
  proveedor `fake` solo para tests/dev.
- `Store.owner` (OneToOne a User), `Offer` por proveedor (`supplier_sku`,
  `is_active`), `Market` y `MarketProductSelection` (el administrador cura
  una oferta por producto y mercado). `Product.is_provisional=True` hasta
  que existe al menos una selección.

## Estado de verificación anterior a la funcionalidad de mercados

- ✅ 110/110 tests pasando (`pytest -q`)
- ✅ `ruff check .` limpio
- ✅ `makemigrations --check --dry-run` sin cambios pendientes
- ✅ `manage.py check --deploy --fail-level WARNING` sin issues
- ✅ `manage.py spectacular --fail-on-warn` sin warnings (31 endpoints)
- ✅ Validación en vivo con `docker compose up --build` (volumen limpio) +
  `scripts/smoke_test.py` reescrito end-to-end
- ✅ README.md, DECISIONS.md, docs/ERD.md reescritos
- ⚠️ `docs/PERFORMANCE.md`: solo se añadió una nota de "desactualizado",
  no se volvió a medir con las queries nuevas (simplificadas)
- ⚠️ `docs/postman/Pangea-API.postman_collection.json`: **NO actualizada**,
  todavía describe el modelo viejo (Datafast + multi-oferta). Es el ítem
  pendiente más concreto.

## Git

- Todo commiteado localmente: commit `e2f2d94` sobre
  `90affc3 (origin/master)` / `5adeabc`.
- **El commit NO ha sido pusheado a origin.** Pendiente de confirmación
  explícita del usuario antes de hacer `git push origin master`.
- Identidad git local configurada en esta sesión (`Daniel Roberto Sanchez
  Jarrin <sanchezdanie@ecuador.h.local>`), coincide con el autor previo.

## Entorno de desarrollo (WSL + Docker Desktop en Windows)

- Este WSL **no tiene** `docker` nativo ni sudo sin contraseña. Usar
  `docker.exe` (alias en PATH apuntando a
  `/mnt/c/Program Files/Docker/Docker/resources/bin/docker.exe`).
- Si el engine no corre (`docker.exe ps` falla con error de pipe), lanzar
  `"/mnt/c/Program Files/Docker/Docker/Docker Desktop.exe" &` y esperar ~30-60s.
- Postgres de test: contenedor existente `pangea-pg-test` (user/pass/db=
  `pangea`), puerto 5433. Arrancar con `docker.exe start pangea-pg-test`
  (NO usar `docker.exe run` de nuevo, el nombre ya existe).
- venv persistente: `~/venvs/pangea`. Antes de correr manage.py/pytest:
  ```bash
  source ~/venvs/pangea/bin/activate
  export DATABASE_URL=postgres://pangea:pangea@localhost:5433/pangea
  ```
- Detalles completos guardados en memoria del repo
  (`/memories/repo/environment.md`).

## Arquitectura (apps)

`accounts`, `catalog`, `inventory`, `carts`, `orders`, `payments`,
`delivery`, `common`. `apps/integrations` fue **eliminada por completo**.

Puntos clave de código tras el pivote:
- `apps/catalog/models.py`: `Store.owner`, `Store.market` (un único mercado),
  `Offer.supplier_sku/is_active` y `MarketProductSelection` para curar una
  oferta por producto y mercado.
- `apps/catalog/supplier_views.py` + `supplier_serializers.py` +
  `permissions.py` (`IsSupplier`): API de proveedor en
  `/api/v1/supplier/me/`, `/api/v1/supplier/products/`,
  `/api/v1/supplier/products/import-csv/`.
- `apps/payments/providers/transfer.py`: `TransferPaymentProvider` (sin
  webhooks, instrucciones bancarias desde `settings.BANK_TRANSFER_*`).
- `apps/payments/services.py`: `upload_receipt()`, `confirm_transfer()`
  (reutiliza el pipeline existente `process_event("transfer", event)`).
- **(2026-12-20, revertido)** El autoregistro de proveedor
  (`/auth/register-supplier/`) fue **eliminado**. Los proveedores ya NO se
  autoregistran: un administrador crea el `User` y la `Store` (con
  `owner`=ese user) desde Django Admin. Ver `apps/accounts/views.py` (ya no
  existe `RegisterSupplierView`).
- **(2026-12-21) Modelo de precio por unidad de venta, admin-managed:**
  `apps/catalog/models.py` tiene `SaleUnit` (catálogo global de unidades,
  ej. "Quintal (100 lb)" factor=100; **solo el admin** las crea/edita),
  `ProductUnit` (qué unidades están habilitadas por producto — **lo asigna
  el admin**) y `OfferUnitPrice` (el precio que **cada proveedor** fija por
  cada unidad habilitada de su oferta). `Product.unit` (texto libre) y
  `Offer.price` (precio único) fueron **eliminados**; un mismo producto
  puede tener varios precios, uno por unidad. El stock sigue siendo uno
  solo por `Offer` en "unidades base"; comprar 1 unidad con factor F
  consume F unidades base (conversión automática, sin fraccionar stock por
  separado). Carrito/orders ahora llevan `product_unit` además de `offer`.
  Ver `/memories/repo/environment.md` para el resumen técnico corto.
- `apps/common/management/commands/seed_demo.py`: crea 2 proveedores,
  uno por mercado, con productos solapados para demostrar ofertas separadas;
  a "Arroz Diana" le da 2 unidades de venta con precios distintos.

## Mercados y carrito (implementado)

- El comprador debe seleccionar un mercado antes de ver el catálogo.
  Sauces y Montebello tienen selecciones de ofertas independientes.
- En Django Admin, el administrador asigna exactamente un mercado a cada
  proveedor en `Store` y elige la oferta visible por producto y mercado en
  "Selecciones por mercado", dentro del producto.
- Cada carrito, cotización y pedido corresponde a un solo mercado. No se
  permite cambiar de mercado mientras haya artículos; la API también valida
  que cada oferta corresponda al mercado único del proveedor.
- La migración `catalog.0004` conserva el mercado de proveedores que ya
  tenían uno y asigna Montebello a los que estaban en ambos (según la decisión
  del usuario); elimina las selecciones incompatibles.
- Verificación del cambio: 112 pruebas backend pasan; no hay migraciones
  pendientes; Ruff y OpenAPI pasan sin errores.

## Ganancia sobre precios

- Django Admin tiene una configuración de porcentaje general y, dentro de
  cada producto, un tipo y valor de ganancia (porcentaje o dólares por unidad
  base). El valor predeterminado de ambos ajustes es cero.
- Precio final = precio del proveedor + porcentaje general y porcentaje del
  producto calculados sobre ese precio + valor fijo multiplicado por el
  factor de la presentación. Se redondea a centavos antes de impuestos.
- Catálogo, filtros/orden por precio, carrito y checkout usan el precio final;
  el precio fijado por el proveedor no cambia. Cambiar ganancias puede
  invalidar una cotización previa; un pedido ya creado conserva su precio.
- Validado con 116 pruebas backend, migraciones, Ruff, OpenAPI y build/lint
  del frontend. La migración deja la ganancia general en 0% inicialmente.

## Envío por ruta y recargo de camión

- Los mercados admiten latitud y longitud; el cliente selecciona el punto de
  entrega en Google Maps. Routes API calcula la distancia de conducción.
- El administrador elige una tarifa global por kilómetro exacto o por rangos
  `[límite anterior, límite siguiente)` y configura un recargo fijo cuando el
  subtotal de productos es de al menos $500. Las distancias sin rango no se
  cotizan. El precio y la ubicación se revalidan antes de crear el pedido.
- La cotización y el pedido conservan el recargo aplicado e indican si
  requieren camión; el administrador puede filtrar esos pedidos.
- La migración conserva inicialmente el método anterior por zona y el recargo
  en $0. Para activar distancia se requieren dos claves de Google con
  restricciones separadas, ubicaciones de mercados y tarifas; ver README.
- No se ha probado Google Maps real sin claves. Las solicitudes a Google en
  las pruebas están simuladas; consultar requisitos de privacidad y licencia
  antes de producción.
- Verificado con 125 pruebas backend, Ruff, migraciones, OpenAPI y build/lint
  del frontend. Después se ampliaron las aserciones del umbral $499.99/$500 y
  pasaron las 15 pruebas de `tests/test_delivery.py`.
- Servicios Docker actualizados y migraciones aplicadas; `/health/ready/` y el
  frontend respondieron 200.

### Dónde van las claves de Google

- Se obtienen en [Google Cloud Console](https://console.cloud.google.com/):
  crear proyecto, activar facturación (puede generar costos; configurar alertas
  de presupuesto), habilitar **Maps JavaScript API** y **Routes API**, y crear
  una clave para cada una.
- Van en `.env`, en la raíz (excluido de Git; nunca pegarlas en chats ni en el
  código):
  - `VITE_GOOGLE_MAPS_API_KEY`: mapa del navegador. Restringir a Maps
    JavaScript API y al sitio (`http://localhost:5173/*` en local; luego el
    dominio real).
  - `GOOGLE_ROUTES_API_KEY`: solo servidor. Restringir a Routes API y, cuando
    sea posible, por IP.
- Tras cambiarlas: `docker compose up -d --force-recreate web frontend worker beat`.

### Cómo configurar el envío (Django Admin, `http://localhost:8000/admin/`)

1. Poner latitud y longitud en **cada mercado**, con máximo 6 decimales (el
   admin rechaza más). Un punto dado por el usuario para uno de los mercados:
   `-2,088859`, `-79,944179`. El mapa del cliente ya redondea a 6.
2. En "rangos de distancia", cada fila indica "hasta menos de (km)" y su tarifa.
3. En "configuración de envío", elegir el método (por zona anterior, por
   kilómetro o por rangos) y el recargo por camión. "Precio por kilómetro" solo
   se usa en el método por kilómetro. Rangos y recargo son globales.

Estado visto en capturas del usuario (2026-12-29):

| Distancia de manejo | Tarifa |
|---|---|
| 0 a menos de 5 km | $5 |
| 5 a menos de 10 km | $10 |
| 10 a menos de 15 km | $15 |
| 15 km o más | Sin cobertura: no permite comprar |

- Método seleccionado: por rangos (confirmar que quedó guardado).
- Recargo de camión: $0. Ejemplo ilustrativo con recargo de $40 a 12 km:
  compra de $200 paga $15; compra de $600 paga $55.

### Pendiente del envío

- [ ] Pegar las claves en `.env` y recargar servicios (no verificado).
- [ ] Confirmar coordenadas guardadas en Sauces y Montebello.
- [ ] Agregar rangos para 15 km o más, hasta donde se quiera entregar.
- [ ] Definir el valor del recargo de camión.
- [ ] Probar en la tienda con Google real: agregar productos, marcar la entrega
  en el mapa y revisar el envío en la cotización.

## Notas de trabajo y preguntas frecuentes

- El usuario tiene **créditos de IA limitados**: responder corto, en español, y
  evitar trabajo o verificaciones innecesarias.
- El entorno actual es Windows/PowerShell y se usa `docker compose`
  directamente (las notas de WSL de arriba son de sesiones anteriores). `git`
  no está disponible en el PATH de PowerShell.
- Los cambios recientes (frontend en Docker, mercados, ganancias y envío) no
  se han confirmado en Git desde estas sesiones; la sección "Git" es anterior.
- PostgreSQL no requiere instalación aparte: corre en el servicio `db` de
  `compose.yaml` con el volumen `pgdata`. En producción faltan contraseñas
  propias y respaldos; no borrar el volumen.
- En `compose.yaml`, el backend es `web`; `worker` y `beat` usan el mismo código
  para tareas; `frontend` es la tienda, `db` PostgreSQL y `redis` la cola/caché.
- Pruebas backend con el código actual:
  ```powershell
  $workspace = (Get-Location).Path
  docker compose run --rm --user root -e DJANGO_SETTINGS_MODULE=config.settings.test -v "${workspace}:/app" --entrypoint sh web -c 'pip install -r requirements-dev.lock >/dev/null && pytest -q && ruff check .'
  ```

## Desarrollo realizado (detalle técnico)

1. **Frontend en Docker:** `frontend/Dockerfile`, `frontend/.dockerignore`
   y servicio `frontend` en `compose.yaml`, con proxy de Vite hacia `web`.
2. **Mercados:** modelos `Market` y `MarketProductSelection`, `Store.market`
   (un mercado por proveedor), mercado en carrito, cotización y pedido, API
   `GET /markets/` y `PUT /cart/market/`, y selector de mercado en
   `CatalogPage.tsx`. Migraciones `catalog.0003`, `catalog.0004`,
   `orders.0003`.
3. **Ganancias:** porcentaje general y ganancia por producto (porcentual o
   fija), aplicados en catálogo, filtros, carrito y checkout. Migración
   `catalog.0005`.
4. **Envío por distancia y camión:**
   - `apps/catalog/models.py` y `serializers.py`: coordenadas del mercado
     (`catalog.0006`).
   - `apps/delivery/models.py`, `admin.py`, `services.py`: `DeliveryPricing`,
     `DeliveryDistanceTier`, cálculo y recargo (`delivery.0002`).
   - `apps/delivery/routes.py`: cliente de Google Routes API; la distancia no
     se almacena.
   - `GET /api/v1/delivery/settings/`: indica si el checkout pide ubicación.
   - `apps/orders/`: cotización con ruta consultada fuera de la transacción y
     revalidada al confirmar; campos `delivery_truck_surcharge` y
     `delivery_requires_truck` (`orders.0004`), visibles y filtrables en admin.
   - `apps/accounts/management/commands/setup_roles.py`: permisos del
     administrador sobre tarifas y rangos.
   - Frontend: `features/addresses/components/DeliveryMap.tsx`, checkout y
     detalle del pedido.
   - `compose.yaml`, `config/settings/base.py`, `.env.example`, `README.md`:
     variables y documentación.
   - Pruebas: `tests/test_delivery.py` y `tests/test_concurrency.py`.

### Corrección de pantalla en blanco por HTTP (2026-12-30)

- La captura del despliegue por IP y HTTP mostró
  `crypto.randomUUID is not a function` al inicializar las listas.
- Se agregó `frontend/src/lib/uuid.ts`: usa `randomUUID` cuando está disponible
  y, en HTTP, genera UUID v4 con `crypto.getRandomValues` (sin `Math.random`).
  Se reutiliza en listas, notificaciones y clave de idempotencia del checkout.
  No cambia las listas ya guardadas.
- Pruebas de regresión: `frontend/tests/uuid.test.mjs`, ejecutables desde
  `frontend` con `node --test tests/uuid.test.mjs`.
- Producción debe usar HTTPS; esta compatibilidad no reemplaza TLS.
- Validación pendiente: el sandbox bloqueó la lectura de la configuración de
  Docker, por lo que no se pudo ejecutar el build ni las pruebas en Docker.

Detalle conocido sin resolver: si Google Maps falla al cargar en
`DeliveryMap.tsx`, hay que recargar la página para reintentar. El bundle del
frontend supera 500 KB (advertencia de Vite, no error).

## Próximos pasos sugeridos (ninguno urgente, a decisión del usuario)

1. Hacer `git push origin master` si el usuario confirma.
2. Reescribir `docs/postman/Pangea-API.postman_collection.json` para el
   nuevo modelo (registro de proveedor, CRUD de ofertas, import CSV,
   transferencia bancaria + subida de comprobante + confirmación admin;
   quitar Datafast y `/products/{id}/offers/`).
3. Re-medir `docs/PERFORMANCE.md` con las queries simplificadas del nuevo
   `ProductViewSet`.
4. Decisiones de negocio pendientes (ver `DECISIONS.md` sección "Pendientes
   de confirmación"): cuenta bancaria real, quién tiene permiso
   `confirm_paymentattempt`, comisión de plataforma, verificación de
   proveedores, impuestos/facturación, zonas/tarifas de entrega, política de
   cancelación/reembolso, rol de repartidor, proveedor de email/S3/hosting.

## Frontend (en `frontend/`)

Se creó desde cero un frontend PWA que consume el backend Django/DRF de
este mismo repo (no hay backend FastAPI separado; se descartó esa opción
al inicio de la tarea). Stack: React 19 + TypeScript + Vite + Tailwind CSS
+ componentes propios estilo shadcn/ui (Radix UI) + TanStack Query +
Zustand + React Router + `vite-plugin-pwa`.

- Arquitectura modular por feature en `frontend/src/features/`
  (`auth`, `catalog`, `cart`, `checkout`, `orders`, `payments`, `supplier`,
  `addresses`, `lists`), cada una con `api.ts`/`hooks.ts`/`components/`/`pages/`.
- Catálogo público: tablas agrupadas por categoría (desktop) / tarjetas
  (móvil), navegación de categorías con scroll, barra de búsqueda sticky,
  múltiples "listas de compra" locales (Zustand persistido) que se
  sincronizan con el carrito real del backend solo al ir a pagar.
- Checkout: selección/creación de dirección → cotización
  (`/checkout/quote/`) → creación de pedido con `Idempotency-Key`.
- Pago: flujo de transferencia bancaria (instrucciones + subida de
  comprobante), reutilizando el backend tal cual (sin lógica de negocio
  duplicada en el cliente).
- Vista de proveedor (`/proveedor/precios`): pantalla móvil independiente,
  con barra de progreso de "productos actualizados hoy", tarjetas con **una
  fila de precio editable por cada unidad de venta habilitada** (modelo
  multi-unidad), botón fijo inferior "Guardar precios", consumiendo
  `/api/v1/supplier/products/`.
- Catálogo: el selector de "unidad de venta" por producto es un dropdown
  real (no decorativo): cambiarlo cambia el precio y el subtotal mostrados.
- Ya no existe `/registro-proveedor` ni link en el login (los proveedores
  los crea el admin, ver arriba).
- Paleta verde oscuro/lavanda/blanco/gris, tipografía Fraunces (serif,
  títulos) + Inter (sans, contenido), bordes redondeados y sombras sutiles.
- Verificado: `npm run build` (tsc + vite build) y `npm run lint` pasan
  sin errores. **Probado end-to-end en vivo** contra `docker compose up`
  (volumen reseteado tras el cambio de modelo), incluyendo login, catálogo
  con 2 unidades/precios distintos para "Arroz Diana", y proxy de Vite a
  `localhost:8000`.
- Nota de entorno: instalar/compilar el frontend desde WSL requiere invocar
  `npm` a través de `cmd.exe` (ver `/memories/repo/environment.md` para el
  comando exacto y problemas ya resueltos: `npm create vite` sobrescribiendo
  archivos, y nunca enviar "yes" suelto a una terminal persistente).
- **Dockerizado para desarrollo**: servicio `frontend` en `compose.yaml`,
  basado en `frontend/Dockerfile`, con Vite accesible en `localhost:5173`,
  recarga en caliente desde `frontend/` y proxy `/api/v1` hacia `web:8000`.
  Para cambios en dependencias, reconstruir con
  `docker compose build frontend`.

## Cómo levantar el proyecto (resumen rápido)

```bash
# Todo el proyecto (backend + frontend + Postgres + Redis + Celery), desde la raíz:
docker.exe compose up -d --build

# Solo frontend ya construido:
docker.exe compose up -d --build frontend
```

Backend: http://localhost:8000 (admin en `/admin/`). Frontend: http://localhost:5173/.
Si la BD está vacía,
sembrar datos demo: `docker.exe compose exec web python manage.py seed_demo`.
Credenciales demo quedan documentadas en la salida de ese comando (se
generan al azar); para fijarlas manualmente usar `set_password` vía
`docker.exe compose exec web python manage.py shell`.

