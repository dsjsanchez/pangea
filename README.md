# Pangea — Backend e-commerce (MVP, Ecuador)

API REST (Django + DRF + PostgreSQL + Redis + Celery) para un marketplace con tres roles: **proveedores** publican
sus propios productos (pueden ser muchos), un **administrador** decide para cada producto qué oferta/precio ve el
cliente (cuando varios proveedores venden "lo mismo"), y el **cliente** busca y compra una cantidad de cada producto.
El pago se hace únicamente por **transferencia bancaria**, confirmada manualmente por un administrador. Entrega
Django Admin para la operación interna. No incluye frontend ni app móvil.

> Estado: MVP funcional ejecutable localmente. El proveedor de pagos `fake` (HMAC) solo existe para desarrollo y
> pruebas automatizadas; en producción el único medio real es la transferencia bancaria. Ver
> [DECISIONS.md](DECISIONS.md) (supuestos y pendientes).

## Arranque rápido (Docker)

```bash
cp .env.example .env            # opcional; compose funciona sin .env con valores locales
docker compose up --build       # db, redis, web (migra y arranca gunicorn), worker y beat
```

En otra terminal:

```bash
docker compose exec web python manage.py seed_demo --admin-email admin@example.com   # 2 proveedores + productos + cliente + admin (contraseñas aleatorias, se imprimen una vez)
# o solo un superusuario:
docker compose exec web python manage.py bootstrap_admin --email admin@example.com
```

- API: <http://localhost:8000/api/v1/> · Swagger: <http://localhost:8000/api/docs/> · Admin: <http://localhost:8000/admin/>
- Salud: `/health/live/` y `/health/ready/`
- No hay contraseñas fijas: `seed_demo` y `bootstrap_admin` generan una aleatoria (o usan `DJANGO_SUPERUSER_PASSWORD`).
  `seed_demo` se niega a ejecutarse con `DEBUG=False` salvo `--force`.

## Desarrollo sin Docker

Requisitos: Python 3.12+, PostgreSQL 14+ (con la extensión `pg_trgm`, se crea en la migración) y Redis.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.lock          # o: pip install -e ".[dev]"
export DATABASE_URL=postgres://pangea:pangea@localhost:5432/pangea
export REDIS_URL=redis://localhost:6379/0
python manage.py migrate
python manage.py setup_roles                  # grupos Operator / Administrator / Courier
python manage.py bootstrap_admin --email admin@example.com
python manage.py runserver
celery -A config worker -l info               # worker (en otra terminal)
celery -A config beat -l info                 # UNA sola instancia de beat
```

## Comandos útiles

| Comando | Para qué |
|---|---|
| `python manage.py migrate` | Aplica migraciones |
| `python manage.py setup_roles` | Crea/actualiza grupos y permisos explícitos (idempotente) |
| `python manage.py bootstrap_admin --email X` | Superusuario con contraseña aleatoria |
| `python manage.py seed_demo` | Datos de demostración (2 proveedores, 1 cliente; solo DEBUG) |
| `python manage.py simulate_payment <referencia> --status succeeded` | Webhook firmado del proveedor `fake` (solo pruebas) |
| `python manage.py spectacular --file docs/openapi.yaml` | Exporta OpenAPI |

## Pruebas, lint y CI

Las pruebas usan **PostgreSQL real** (necesario para concurrencia):

```bash
docker run -d --name pangea-pg-test -e POSTGRES_USER=pangea -e POSTGRES_PASSWORD=pangea -e POSTGRES_DB=pangea -p 5433:5432 postgres:16
export DATABASE_URL=postgres://pangea:pangea@localhost:5433/pangea
ruff check .
python manage.py makemigrations --check --dry-run
pytest
```

CI (`.github/workflows/ci.yml`): ruff, migraciones sin cambios, `check --deploy` con settings de producción,
esquema OpenAPI y pytest contra PostgreSQL.

## Arquitectura

Monolito modular (`apps/`): `accounts`, `catalog`, `inventory`, `carts`, `orders`, `payments`, `delivery`, `common`.
La lógica transaccional está en `services.py` (con `transaction.atomic` y `select_for_update`); los serializers
validan entradas y las vistas orquestan. Sin lógica crítica en signals. Diagrama de entidades:
[docs/ERD.md](docs/ERD.md). OpenAPI exportado: [docs/openapi.yaml](docs/openapi.yaml).

Puntos clave:

- **Tres roles**: Proveedor (`Store.owner`, API `/api/v1/supplier/*`), Administrador (Django Admin) y Cliente
  (catálogo público + checkout). No hay scraping ni catálogo externo: cada proveedor carga sus propios productos
  (uno por uno o por CSV, hasta 5000 filas por archivo).
- **Catálogo canónico + ofertas**: `Product` es el producto "de mercado"; cada proveedor publica su propia `Offer`
  (precio y stock) sobre ese producto. Varios proveedores pueden ofertar el mismo producto con distinto precio.
- **Curaduría del administrador**: `Product.selected_offer` es la única oferta visible al cliente. Se elige desde
  Django Admin (en el detalle del producto, viendo todas las ofertas de los proveedores) — ahí también se fusionan
  productos duplicados reasignando el `product` de una oferta. El cliente **nunca** ve ni compara proveedores.
- **Dinero**: `Decimal`, USD, serializado como cadena. Impuestos y tarifas por configuración (sin tasas asumidas).
- **Inventario**: cada oferta (de cualquier proveedor) tiene su propio stock; reservar/liberar/consumir/reingresar
  con libro de movimientos idempotente.
- **Checkout**: `POST /checkout/quote/` congela precios (TTL configurable) → `POST /orders/` con `Idempotency-Key`
  revalida; si algo cambió responde 409 con una cotización nueva.
- **Pagos**: interfaz `PaymentProvider`; único medio real es `transfer` (transferencia bancaria): el cliente ve los
  datos de la cuenta y sube un comprobante, un administrador confirma o rechaza manualmente desde Django Admin
  (acción sobre `PaymentAttempt`, permiso `confirm_paymentattempt`). `fake` (HMAC) solo para desarrollo/pruebas.
  Pagos tardíos → `PAYMENT_REVIEW`.
- **Tareas Celery** (beat): expiración de pedidos (1 min), reconciliación de pagos (5 min), retención (04:30).

## Variables de entorno

Ver [.env.example](.env.example). Principales: `DJANGO_SETTINGS_MODULE`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`,
`DATABASE_URL`, `REDIS_URL`, `CELERY_BROKER_URL`, `DEFAULT_TAX_RATE`, `DELIVERY_FIXED_FEE`, `QUOTE_TTL_SECONDS`,
`PAYMENT_WINDOW_MINUTES`, `BANK_TRANSFER_*` (cuenta que ve el cliente), `PAYMENT_FAKE_*` (solo pruebas), `THROTTLE_*`,
`ALERT_EMAIL_RECIPIENTS`, `CATALOG_COUNT_CACHE_SECONDS` (caché del COUNT del listado, 60 s),
`WEB_CONCURRENCY` (workers de gunicorn, 4 en la imagen), `AWS_*` (S3 compatible, requiere `pip install ".[s3]"`).

## Despliegue

1. Usar `config.settings.production` (exige `DJANGO_SECRET_KEY` y `DJANGO_ALLOWED_HOSTS`; DEBUG apagado, HTTPS,
   HSTS, cookies seguras). Detrás de un proxy, enviar `X-Forwarded-Proto: https` y fijar `NUM_PROXIES`.
2. `PAYMENT_FAKE_ENABLED` debe quedar en `false`; Swagger/OpenAPI quedan restringidos a staff (`API_DOCS_PUBLIC=false`).
3. Configurar `BANK_TRANSFER_*` con la cuenta real y asignar el permiso `payments.confirm_paymentattempt` solo a
   quien deba confirmar transferencias.
4. Servicios: `web` (gunicorn), `worker` (uno o más), `beat` (**exactamente uno**), PostgreSQL y Redis administrados.
   `docker/entrypoint.sh` migra solo si `RUN_MIGRATIONS=1` (solo el servicio web).
5. Archivos de usuario (imágenes de producto, comprobantes de transferencia): S3 compatible mediante `AWS_*`; en
   local se usa disco.
6. Verificar: `python manage.py check --deploy` con el entorno de producción.
7. Redis no es fuente de verdad: solo caché/throttling y broker. Pedidos y stock viven en PostgreSQL.

### Backups y restauración

```bash
scripts/backup_db.sh ./backups                    # pg_dump -Fc con retención (BACKUP_RETENTION_DAYS)
scripts/restore_check.sh backups/pangea_XXXX.dump # restaura en una BD temporal y compara conteos
```

## Roles y permisos

- **Cliente**: se registra en `/auth/register/`; solo sus recursos y el catálogo público (filtros de propietario
  en cada consulta; IDs ajenos → 404).
- **Proveedor**: no se autoregistra. Un administrador le crea la cuenta y su `Store` desde Django Admin
  (`/admin/`: crear el `User` en Accounts, luego la `Store` en Catalog con `owner` = ese usuario). Con esas
  credenciales, el proveedor usa `/api/v1/supplier/*` para publicar y mantener sus propios productos, precios y
  stock. No ve ni edita ofertas de otros proveedores ni entra a Django Admin.
- **Operador** (grupo `Operator`) y **Administrador** (grupo `Administrator`): permisos explícitos definidos en
  `setup_roles`, operan desde Django Admin (curaduría de catálogo, pedidos, confirmación de transferencias). El
  superusuario se reserva para mantenimiento.
- **Repartidor** (grupo `Courier`): solo existe como asignable a entregas. **No** hay API de repartidor
  hasta confirmar ese rol comercial.

## Rendimiento

Mediciones de referencia (anteriores a este pivote de modelo de negocio) en [docs/PERFORMANCE.md](docs/PERFORMANCE.md).
