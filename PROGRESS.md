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
  `is_active`), `Product.selected_offer` (oferta curada visible al público,
  `is_provisional=True` por defecto hasta que el admin selecciona una oferta).

## Estado de verificación (todo en verde al cierre de la sesión anterior)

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
- `apps/catalog/models.py`: `Store.owner`, `Offer.supplier_sku/is_active`,
  `Product.selected_offer`.
- `apps/catalog/supplier_views.py` + `supplier_serializers.py` +
  `permissions.py` (`IsSupplier`): API de proveedor en
  `/api/v1/supplier/me/`, `/api/v1/supplier/products/`,
  `/api/v1/supplier/products/import-csv/`.
- `apps/payments/providers/transfer.py`: `TransferPaymentProvider` (sin
  webhooks, instrucciones bancarias desde `settings.BANK_TRANSFER_*`).
- `apps/payments/services.py`: `upload_receipt()`, `confirm_transfer()`
  (reutiliza el pipeline existente `process_event("transfer", event)`).
- `apps/accounts`: `RegisterSupplierSerializer`/`register_supplier()` en
  `POST /api/v1/auth/register-supplier/`.
- `apps/common/management/commands/seed_demo.py`: crea 2 proveedores con
  productos solapados para demostrar curación admin (auto-selecciona el más
  barato).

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

## Frontend (nuevo, en `frontend/`)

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
  con barra de progreso de "productos actualizados hoy", tarjetas de
  precio editable y botón fijo inferior "Guardar precios", consumiendo
  `/api/v1/supplier/products/`.
- Paleta verde oscuro/lavanda/blanco/gris, tipografía Fraunces (serif,
  títulos) + Inter (sans, contenido), bordes redondeados y sombras sutiles.
- Verificado: `npm run build` (tsc + vite build) y `npm run lint` pasan
  sin errores; `npm run dev` levanta correctamente en `localhost:5173`
  (proxy a `localhost:8000` para `/api/v1`). CORS para ese puerto ya
  estaba habilitado en `config/settings/local.py`, no se tocó el backend.
- **No probado end-to-end contra el backend real** en esta sesión (no se
  levantó el stack Docker). Pendiente: correr `docker compose up` y
  verificar visualmente los flujos completos (login, catálogo, carrito,
  checkout, pago, vista de proveedor).
- Nota de entorno: instalar/compilar el frontend desde WSL requiere invocar
  `npm` a través de `cmd.exe` (ver `/memories/repo/environment.md` para el
  comando exacto y un problema ya resuelto de `npm create vite` sobrescribiendo
  archivos).

