# Pangea — Backend e-commerce (MVP, Ecuador)

API REST (Django + DRF + PostgreSQL + Redis + Celery) para una tienda de productos propios y de supermercados
externos. Entrega Django Admin para la operación interna. No incluye frontend ni app móvil.

> Estado: MVP funcional ejecutable localmente con proveedores **simulados** (pagos y fuentes de catálogo).
> Las integraciones reales (Datafast, Supermaxi, Mi Comisariato) están bloqueadas por falta de contrato,
> credenciales y autorización. Ver [DECISIONS.md](DECISIONS.md) (supuestos y pendientes).

## Arranque rápido (Docker)

```bash
cp .env.example .env            # opcional; compose funciona sin .env con valores locales
docker compose up --build       # db, redis, web (migra y arranca gunicorn), worker y beat
```

En otra terminal:

```bash
docker compose exec web python manage.py seed_demo --admin-email admin@example.com   # datos demo + contraseñas aleatorias (se imprimen una vez)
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
| `python manage.py seed_demo` | Datos de demostración (solo DEBUG) |
| `python manage.py import_catalog --source fixture` | Importación manual de una fuente configurada |
| `python manage.py import_catalog --synthetic 48000 [--day 1]` | 48 000 ofertas sintéticas (simula días distintos con `--day`) |
| `python manage.py simulate_payment <referencia> --status succeeded` | Webhook firmado del proveedor `fake` |
| `python manage.py spectacular --file docs/openapi.yaml` | Exporta OpenAPI |

## Pruebas, lint y CI

Las pruebas usan **PostgreSQL real** (necesario para concurrencia):

```bash
docker run -d --name pangea-pg-test -e POSTGRES_USER=pangea -e POSTGRES_PASSWORD=pangea -e POSTGRES_DB=pangea -p 5433:5432 postgres:16
export DATABASE_URL=postgres://pangea:pangea@localhost:5433/pangea
ruff check .
python manage.py makemigrations --check --dry-run
pytest                      # excluye las marcadas "slow"
pytest -m slow              # volumen: 48 000 ofertas dos veces
```

CI (`.github/workflows/ci.yml`): ruff, migraciones sin cambios, `check --deploy` con settings de producción,
esquema OpenAPI y pytest contra PostgreSQL.

## Arquitectura

Monolito modular (`apps/`): `accounts`, `catalog`, `inventory`, `carts`, `orders`, `payments`, `delivery`,
`integrations`, `common`. La lógica transaccional está en `services.py` (con `transaction.atomic` y
`select_for_update`); los serializers validan entradas y las vistas orquestan. Sin lógica crítica en signals.
Diagrama de entidades: [docs/ERD.md](docs/ERD.md). OpenAPI exportado: [docs/openapi.yaml](docs/openapi.yaml).

Puntos clave:

- **Dinero**: `Decimal`, USD, serializado como cadena. Impuestos y tarifas por configuración (sin tasas asumidas).
- **Inventario**: solo ofertas propias; reservar/liberar/consumir/reingresar con libro de movimientos idempotente.
- **Checkout**: `POST /checkout/quote/` congela precios (TTL configurable) → `POST /orders/` con `Idempotency-Key`
  revalida; si algo cambió responde 409 con una cotización nueva.
- **Pagos**: interfaz `PaymentProvider`; `FakePaymentProvider` (HMAC) para local/pruebas; Datafast **no implementado**.
  Solo un webhook auténtico marca pagado; reconciliación periódica; pagos tardíos → `PAYMENT_REVIEW`.
- **Importación**: `SourceAdapter` (fetch/parse/normalize), lock por fuente con heartbeat/expiración, lotes de 500,
  upsert por `(store, external_id)`, historial de precio solo si cambia, métricas por `ImportRun`,
  sin desactivación masiva ante corridas parciales o caídas anómalas.
- **Tareas Celery** (beat): expiración de pedidos (1 min), reconciliación de pagos (5 min), despacho de importaciones
  diarias (cada 5 min; hora configurable por fuente, por defecto 03:00 America/Guayaquil), retención (04:30).

## Variables de entorno

Ver [.env.example](.env.example). Principales: `DJANGO_SETTINGS_MODULE`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`,
`DATABASE_URL`, `REDIS_URL`, `CELERY_BROKER_URL`, `DEFAULT_TAX_RATE`, `DELIVERY_FIXED_FEE`, `QUOTE_TTL_SECONDS`,
`PAYMENT_WINDOW_MINUTES`, `EXTERNAL_ITEMS_POLICY`, `PAYMENT_FAKE_*`, `THROTTLE_*`, `ALERT_EMAIL_RECIPIENTS`,
`CATALOG_COUNT_CACHE_SECONDS` (caché del COUNT del listado, 60 s), `WEB_CONCURRENCY` (workers de gunicorn, 4 en la imagen),
`AWS_*` (S3 compatible, requiere `pip install ".[s3]"`).

## Despliegue

1. Usar `config.settings.production` (exige `DJANGO_SECRET_KEY` y `DJANGO_ALLOWED_HOSTS`; DEBUG apagado, HTTPS,
   HSTS, cookies seguras). Detrás de un proxy, enviar `X-Forwarded-Proto: https` y fijar `NUM_PROXIES`.
2. `PAYMENT_FAKE_ENABLED` debe quedar en `false`; Swagger/OpenAPI quedan restringidos a staff (`API_DOCS_PUBLIC=false`).
3. Servicios: `web` (gunicorn), `worker` (uno o más), `beat` (**exactamente uno**), PostgreSQL y Redis administrados.
   `docker/entrypoint.sh` migra solo si `RUN_MIGRATIONS=1` (solo el servicio web).
4. Archivos de usuario: S3 compatible mediante `AWS_*`; en local se usa disco.
5. Verificar: `python manage.py check --deploy` con el entorno de producción.
6. Redis no es fuente de verdad: solo caché/throttling y broker. Pedidos y stock viven en PostgreSQL.

### Backups y restauración

```bash
scripts/backup_db.sh ./backups                    # pg_dump -Fc con retención (BACKUP_RETENTION_DAYS)
scripts/restore_check.sh backups/pangea_XXXX.dump # restaura en una BD temporal y compara conteos
```

## Roles y permisos

- **Cliente**: solo sus recursos y el catálogo público (filtros de propietario en cada consulta; IDs ajenos → 404).
- **Operador** (grupo `Operator`) y **Administrador** (grupo `Administrator`): permisos explícitos definidos en
  `setup_roles`. El superusuario se reserva para mantenimiento.
- **Repartidor** (grupo `Courier`): solo existe como asignable a entregas. **No** hay API de repartidor
  hasta confirmar ese rol comercial.

## Rendimiento

Mediciones reales y entorno en [docs/PERFORMANCE.md](docs/PERFORMANCE.md).
