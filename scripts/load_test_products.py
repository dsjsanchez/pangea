"""Prueba de carga simple del listado paginado (sin dependencias externas).

Uso: python scripts/load_test_products.py --url http://localhost:8000 --rps 20 --seconds 30

Envía peticiones a tasa constante (rps) con un pool de hilos y reporta latencias p50/p95/p99 y errores.
Mezcla páginas, búsquedas y filtros para no medir solo la caché del SO. Requiere throttling alto en el
servidor bajo prueba (THROTTLE_ANON=100000/min) porque todas las peticiones salen de una misma IP.
"""

import argparse
import json
import statistics
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

PATHS = [
    "/api/v1/products/?market=sauces&page={page}",
    "/api/v1/products/?market=sauces&page={page}&page_size=20",
    "/api/v1/products/?market=sauces&search=leche&page={page}",
    "/api/v1/products/?market=sauces&ordering=price&page={page}",
    "/api/v1/products/?market=sauces&availability=AVAILABLE&min_price=5&max_price=30&page={page}",
]


def fetch(url):
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            resp.read()
            code = resp.status
    except urllib.error.HTTPError as exc:
        code = exc.code
    except Exception:
        code = 0
    return time.perf_counter() - start, code


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--rps", type=int, default=20)
    parser.add_argument("--seconds", type=int, default=30)
    parser.add_argument("--workers", type=int, default=32)
    args = parser.parse_args()

    total = args.rps * args.seconds
    futures = []
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for i in range(total):
            target = started + i / args.rps
            time.sleep(max(0, target - time.perf_counter()))
            url = args.url + PATHS[i % len(PATHS)].format(page=1 + (i * 7) % 20)
            futures.append(pool.submit(fetch, url))
        results = [f.result() for f in futures]
    wall = time.perf_counter() - started

    lat = sorted(r[0] * 1000 for r in results)
    errors = sum(1 for _, code in results if code != 200)

    def pct(p):
        return lat[min(len(lat) - 1, int(len(lat) * p / 100))]

    print(json.dumps({
        "requests": total, "target_rps": args.rps, "achieved_rps": round(total / wall, 1), "errors": errors,
        "p50_ms": round(pct(50), 1), "p95_ms": round(pct(95), 1), "p99_ms": round(pct(99), 1),
        "mean_ms": round(statistics.mean(lat), 1), "max_ms": round(lat[-1], 1),
    }, indent=2))


if __name__ == "__main__":
    main()
