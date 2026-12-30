# Pangea — Backend e-commerce (MVP, Ecuador)

API REST (Django + DRF + PostgreSQL + Redis + Celery) para un marketplace con tres roles: **proveedores** publican
sus propios productos (pueden ser muchos), un **administrador** decide para cada producto qué oferta/precio ve el
cliente (cuando varios proveedores venden "lo mismo"), y el **cliente** busca y compra una cantidad de cada producto.
El pago se hace únicamente por **transferencia bancaria**, confirmada manualmente por un administrador. Incluye
un frontend PWA para compradores y proveedores, además de Django Admin para la operación interna.

> Estado: MVP funcional ejecutable localmente. El proveedor de pagos `fake` (HMAC) solo existe para desarrollo y
> pruebas automatizadas; en producción el único medio real es la transferencia bancaria. Ver
> [DECISIONS.md](DECISIONS.md) (supuestos y pendientes).

## Arranque rápido (Docker)

```bash
cp .env.example .env            # opcional; compose funciona sin .env con valores locales
docker compose up --build       # db, redis, web, frontend, worker y beat
```

En otra terminal:

```bash
docker compose exec web python manage.py seed_demo --admin-email admin@example.com   # 2 proveedores + productos + cliente + admin (contraseñas aleatorias, se imprimen una vez)
# o solo un superusuario:
docker compose exec web python manage.py bootstrap_admin --email admin@example.com
```

- API: <http://localhost:8000/api/v1/> · Swagger: <http://localhost:8000/api/docs/> · Admin: <http://localhost:8000/admin/>
- Frontend: <http://localhost:5173/> (Vite en Docker, con proxy hacia la API y recarga en caliente)
- Salud: `/health/live/` y `/health/ready/`
- No hay contraseñas fijas: `seed_demo` y `bootstrap_admin` generan una aleatoria (o usan `DJANGO_SUPERUSER_PASSWORD`).
  `seed_demo` se niega a ejecutarse con `DEBUG=False` salvo `--force`.

Los cambios en `frontend/` se reflejan en caliente; si cambias dependencias de npm,
reconstruye el servicio con `docker compose build frontend`.

## Envío por distancia

El envío por zona anterior sigue activo hasta que el administrador configure y seleccione otro método:

1. En Google Cloud habilitar **Routes API** y **Maps JavaScript API**, con facturación. Crear una clave de
   servidor restringida a Routes API (`GOOGLE_ROUTES_API_KEY`) y otra de navegador restringida por sitio y a
   Maps JavaScript API (`VITE_GOOGLE_MAPS_API_KEY`). Configurarlas en `.env`; nunca compartir ni versionar
   la clave de servidor. En Compose, recrear los servicios para aplicar las variables:
   `docker compose up -d --build web frontend worker beat`.
2. En Django Admin, configurar la latitud y longitud de cada mercado. El cliente selecciona el punto de
   entrega en Google Maps; las direcciones anteriores sin coordenadas deben actualizarse antes de cotizar.
3. En **Delivery → Configuración de envío**, seleccionar un método global y configurar el recargo fijo de
   camión. Si se usa **por kilómetro**, configurar el precio por km; se cobra la distancia de la ruta en
   metros, redondeando solo el importe final a centavos. Para **rangos**, primero crear tarifas en
   **Rangos de distancia** y luego activar el método.

Los rangos se ordenan por límite superior: ese límite es exclusivo y el límite anterior es inclusivo. Por
ejemplo, al crear límites `10 km` y `15 km`, el segundo rango cubre desde `10 km` hasta menos de `15 km`.
La distancia desde el último límite queda sin cobertura hasta agregar otro rango. El recargo de camión se suma
cuando el subtotal de productos es **$500 o más**, antes de impuestos y envío; su valor inicial es $0.

Si faltan claves, coordenadas, ruta o tarifa aplicable, se informa el error y no se inventa un precio. Al
confirmar el pedido se vuelve a consultar la ruta y se requiere una nueva cotización si cambia el importe.
Esto consume solicitudes facturables de Google. Las coordenadas de entrega se guardan para el pedido y se
envían a Google para calcular la ruta; antes de producción, publicar una política de privacidad y revisar los
[términos y políticas de Google Maps](https://developers.google.com/maps/documentation/routes/policies).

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
- **Mercados**: antes de ver el catálogo, el cliente elige un mercado (por ejemplo, Sauces o Montebello). Cada
  proveedor pertenece a un solo mercado; el administrador asigna ese mercado a la tienda desde Django Admin.
  Los mercados tienen catálogos independientes.
- **Catálogo canónico + ofertas**: `Product` es el producto "de mercado"; cada proveedor publica su propia `Offer`
  (precio y stock) sobre ese producto. El administrador elige una oferta por producto y mercado en la sección
  "Selecciones por mercado" del producto. Solo se muestra la oferta elegida para el mercado activo; el cliente
  **nunca** ve ni compara proveedores.
- **Carrito por mercado**: cada carrito, cotización y pedido corresponde a un solo mercado. No se permite cambiar
  el mercado con productos en el carrito; primero hay que vaciarlo. El catálogo del mercado seleccionado es el que
  se usa para agregar productos.
- **Dinero**: `Decimal`, USD, serializado como cadena. Impuestos y tarifas por configuración (sin tasas asumidas).
- **Ganancia**: desde Django Admin, "Configuración general de ganancias" define el porcentaje global; en cada
  producto, "Tipo de ganancia" y "Ganancia del producto" permiten definir otro porcentaje o un valor fijo en
  dólares por unidad base. Ambos ajustes se suman al precio del proveedor: `precio + precio × (porcentaje general
  + porcentaje del producto) / 100 + valor fijo × factor de la presentación`. Se redondea a centavos antes
  de impuestos y entrega; el precio del proveedor no cambia. Si una cotización queda desactualizada por un
  cambio, se solicita confirmación de una nueva; los pedidos ya creados conservan su precio.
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
  (`/admin/`: crear el `User` en Accounts, luego la `Store` en Catalog con `owner` = ese usuario y asignarle
  un único mercado). En cada producto, el administrador elige qué oferta mostrar en cada mercado,
  usando "Selecciones por mercado". Con esas credenciales, el proveedor usa `/api/v1/supplier/*` para publicar y
  mantener sus propios productos, precios y stock. No ve ni edita ofertas de otros proveedores ni entra a Django Admin.
- **Operador** (grupo `Operator`) y **Administrador** (grupo `Administrator`): permisos explícitos definidos en
  `setup_roles`, operan desde Django Admin (curaduría de catálogo, pedidos, confirmación de transferencias). El
  superusuario se reserva para mantenimiento.
- **Repartidor** (grupo `Courier`): solo existe como asignable a entregas. **No** hay API de repartidor
  hasta confirmar ese rol comercial.

## Rendimiento

Mediciones de referencia (anteriores a este pivote de modelo de negocio) en [docs/PERFORMANCE.md](docs/PERFORMANCE.md).
