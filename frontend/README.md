# Pangea — Frontend

PWA de compras mayoristas para Pangea, construida con React + TypeScript + Vite.

## Stack

- **React 19 + TypeScript + Vite** — build y dev server.
- **Tailwind CSS** + componentes propios estilo shadcn/ui (Radix UI + class-variance-authority).
- **TanStack Query** — toda la comunicación con el backend Django/DRF (`/api/v1/`).
- **Zustand** — estado global: sesión (`auth-store`, persistido) y listas de compra (`lists-store`, persistido).
- **React Router** — navegación.
- **vite-plugin-pwa** — manifest + service worker (instalable en escritorio/móvil).

## Arquitectura

Organización modular por funcionalidad, no por tipo de archivo:

```
src/
  app/            Router y guards de autenticación
  components/     UI genérica reutilizable (botón, input, card…) y layout (header, shell)
  features/       Un folder por dominio: auth, catalog, cart, checkout, orders, payments,
                  supplier, addresses, lists. Cada uno con api.ts (llamadas HTTP),
                  hooks.ts (TanStack Query), components/ y pages/.
  lib/            Cliente Axios (con refresh de JWT), utilidades, query client.
  stores/         Zustand.
  types/          Tipos TS que reflejan los serializers del backend.
```

El frontend está completamente desacoplado del backend: no duplica lógica de negocio
(precios, stock, impuestos, transiciones de pedido, etc. los calcula y valida siempre
el servidor). El cliente solo arma la solicitud y refleja la respuesta.

## Requisitos

- Node.js 20+.
- Backend Django corriendo en `http://localhost:8000` (ver README del repo raíz).

## Desarrollo

Con Docker Compose, desde la raíz del repositorio:

```bash
docker compose up --build
```

Vite queda disponible en `http://localhost:5173/`, usa el proxy del contenedor `web` para
la API y recarga los cambios de `frontend/`. Si cambias dependencias, reconstruye con
`docker compose build frontend`.

Sin Docker:

```bash
npm install
npm run dev
```

Vite sirve en `http://localhost:5173` y proxea `/api/v1/*` hacia `http://localhost:8000`
(configurable con `VITE_API_PROXY_TARGET`), así que no hace falta configurar CORS para
desarrollo local con el proxy. Si prefieres apuntar directo a una API ya desplegada,
define `VITE_API_BASE_URL` en un `.env` (ver `.env.example`).

## Build

```bash
npm run build   # type-check + build de producción en dist/
npm run preview
npm run lint
```

## Rutas principales

- `/` — catálogo público (tablas por categoría, búsqueda, listas de compra).
- `/iniciar-sesion`, `/registro`, `/registro-proveedor` — autenticación.
- `/checkout`, `/pedidos`, `/pedidos/:id` — flujo de compra y pago por transferencia.
- `/proveedor/precios` — vista móvil independiente para que un proveedor actualice precios
  (requiere que el usuario autenticado tenga una tienda propia).
