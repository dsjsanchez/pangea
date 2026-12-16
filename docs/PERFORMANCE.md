# Rendimiento — mediciones reales

> **Nota (2026-12-16)**: estas mediciones son **anteriores al pivote** a un modelo de 3 roles (proveedor /
> administrador / cliente) descrito en [DECISIONS.md](../DECISIONS.md). Se hicieron sobre el modelo anterior
> (tienda propia + "supermercados externos" importados), que ya no existe: los parámetros `store=` y `availability=`
> del listado de productos se removieron, y `min_price` ahora es `price` (un único precio curado por producto).
> La optimización de fondo (semi-join / agregación en vez de subconsulta correlacionada, `ANALYZE` tras cargas
> masivas, caché del `COUNT`) sigue vigente porque el listado público sigue siendo un join simple contra
> `selected_offer`. No se repitió la medición con el modelo nuevo.

Todo lo de este documento se midió en una sola máquina de desarrollo; **no** es una garantía para producción.

## Entorno

| Elemento | Valor |
|---|---|
| Host | Windows + WSL2, Intel Core Ultra 7 155U (14 CPU lógicas visibles), 15,7 GB RAM |
| Docker | 28.0.1; `docker compose` del repo (PostgreSQL 16-alpine **sin tuning**, Redis 7, web con gunicorn sync) |
| Web | `config.settings.local` con `DJANGO_DEBUG=false`, `WEB_CONCURRENCY=4`, `THROTTLE_ANON=1000000/min` |
| Generador de carga | `scripts/load_test_products.py` en la **misma máquina** (compite por CPU) |
| Datos | 48 000 productos/ofertas sintéticas de una tienda externa (+ 5 propios + 12 de fixture), generados con `import_catalog --synthetic 48000` |

## Importación de 48 000 ofertas (`import_catalog --synthetic 48000`, lotes de 500)

| Corrida | Resultado | Duración |
|---|---|---|
| 1.ª (carga inicial) | 48 000 creadas | 14,3 s |
| 2.ª (mismos datos) | 0 creadas, 0 actualizadas, 48 000 sin cambios | 4,8 s |
| 3.ª (`--day 1`, ~5 % cambia de precio) | 2 400 actualizadas, 45 600 sin cambios | 7,8 s |

Después de las tres corridas: 48 000 ofertas, 48 000 productos y 2 400 filas en `catalog_pricehistory` (sin duplicados;
solo hay historial cuando el precio cambió). La prueba `pytest -m slow` (dos importaciones de 48 000 sobre PostgreSQL) tarda ~13 s.

## Listado paginado `GET /api/v1/products/` (objetivo: p95 ≤ 500 ms a 20 solicitudes/s)

La prueba mezcla 5 formas de consulta (páginas 1-20, `page_size=20`, búsqueda `leche`, orden por precio,
filtro de disponibilidad + rango de precio) durante 30 s.

| Versión | Carga | p50 | p95 | p99 | Errores |
|---|---|---|---|---|---|
| Primera implementación (subconsulta correlacionada + estadísticas viejas) | 20 rps | 1 269 ms | **1 936 ms** | 2 049 ms | 63 (el script pedía páginas inexistentes; error del script, ya corregido) |
| Optimizada | **20 rps** | 48 ms | **147 ms** | 221 ms | 0 |
| Optimizada | 50 rps (referencia de holgura) | 148 ms | 464 ms | 536 ms | 0 |

Conclusión: el objetivo **se cumple** en este entorno (p95 147 ms ≪ 500 ms a 20 rps). Con 50 rps el p95 sigue bajo 500 ms,
pero el p99 ya lo supera: es lo esperable con 4 workers y el generador compartiendo CPU.

### Consultas lentas encontradas y corregidas

Se detectaron con `pg_stat_activity` y `EXPLAIN (ANALYZE)` (no se habilitó `pg_stat_statements`):

1. **Estadísticas del planner obsoletas tras la carga masiva.** Con las tablas recién cargadas el planner estimaba 400 filas
   en vez de 48 000 y elegía un `HashAggregate` + sort completo: página 187 ms y `COUNT` 167 ms.
   Tras `ANALYZE`: página 0,4 ms y `COUNT` 27 ms. Corrección: la importación ejecuta `ANALYZE catalog_product, catalog_offer`
   al terminar cuando hubo ≥ 1 000 altas/cambios (`integrations.services._analyze_catalog_tables`).
2. **Subconsulta correlacionada por producto** (`min_price IS NOT NULL`, 48 000 evaluaciones). Reemplazada por un semi-join
   (`product_id IN (SELECT ...)`) y, para ordenar por precio, una agregación con join (49 ms vs ~240 ms).
3. **`COUNT(*)` del paginador** en cada petición. Se cachea `CATALOG_COUNT_CACHE_SECONDS` (60 s) por combinación de filtros.
   Trade-off: el `count` puede estar desfasado hasta 60 s; los resultados de la página no.
4. Índices añadidos: `(name, id)` para el orden estable por nombre con `LIMIT`, y trigram sobre `UPPER(brand)`
   (el de `UPPER(name)` ya existía). Con un término muy frecuente (p. ej. `leche`, 5 % de las filas) el planner prefiere
   un `Seq Scan` (22 ms), lo cual es correcto.
5. **Throttling**: durante la prueba a 50 rps aparecieron 429 inesperados. Causa: `UserRateThrottle` de DRF también cuenta a los
   anónimos (por IP) en el ámbito `user` (600/min). Corregido con `AuthenticatedRateThrottle` (solo usuarios autenticados);
   hay una prueba que lo cubre.

## Cómo repetirlo

```bash
printf 'DJANGO_DEBUG=false\nTHROTTLE_ANON=1000000/min\n' > .env
docker compose up --build -d
docker compose exec web python manage.py import_catalog --synthetic 48000
docker compose exec web python manage.py import_catalog --synthetic 48000 --day 1
python scripts/load_test_products.py --url http://localhost:8000 --rps 20 --seconds 30
```

## Backup y restauración

`scripts/backup_db.sh` + `scripts/restore_check.sh` se ejecutaron contra la base con los 48 017 productos:
dump de 1,7 MB, restauración en una base temporal y conteos idénticos en `accounts_user`, `catalog_product`, `catalog_offer`,
`orders_order`, `payments_paymentattempt` e `inventory_inventory`.

## Limitaciones

- Una sola tienda externa y pocas categorías: con varias tiendas y más ofertas por producto, el costo de `min_price` crece.
- No se midió el checkout bajo carga; la concurrencia se verifica con pruebas (`tests/test_concurrency.py`), no con carga sostenida.
- PostgreSQL sin tuning, sin réplica, sin PgBouncer.
