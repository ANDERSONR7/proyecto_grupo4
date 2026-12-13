"""Mide la latencia de la API levantada (por HTTP real, no en el mismo proceso).

Uso (con la API corriendo en otra terminal: uvicorn src.api:app):
    python scripts/medir_latencia.py
    python scripts/medir_latencia.py --url http://127.0.0.1:8000 --n 200

Imprime la mediana, el percentil 95 y el máximo, de dos formas:
  - total: lo que ve el cliente (incluye la red y el JSON).
  - servidor: el campo 'latencia_ms' que devuelve la API (solo la predicción).
"""
import argparse
import statistics
import time

import httpx

CUERPO = {"temp_max": 17.0, "temp_min": 0.5, "humedad": 60.0, "precipitacion": 0.0, "mes": 7}


def percentil(valores, p):
    orden = sorted(valores)
    return orden[min(len(orden) - 1, round(p / 100 * (len(orden) - 1)))]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--n", type=int, default=200)
    args = ap.parse_args()

    with httpx.Client(base_url=args.url, timeout=10.0) as cliente:
        try:
            cliente.get("/salud").raise_for_status()
        except httpx.HTTPError as error:
            raise SystemExit(f"No se pudo conectar con la API en {args.url}: {error}\n"
                             "¿Está corriendo 'uvicorn src.api:app'?")
        for _ in range(5):  # calentamiento (la primera llamada es más lenta)
            cliente.post("/predecir", json=CUERPO)
        total, servidor = [], []
        for _ in range(args.n):
            t0 = time.perf_counter()
            r = cliente.post("/predecir", json=CUERPO)
            total.append((time.perf_counter() - t0) * 1000.0)
            r.raise_for_status()
            servidor.append(r.json()["latencia_ms"])

    print(f"{args.n} solicitudes a {args.url}/predecir (tras 5 de calentamiento)")
    for nombre, v in (("total (cliente)", total), ("servidor", servidor)):
        print(f"  {nombre:16} mediana {statistics.median(v):6.2f} ms | "
              f"p95 {percentil(v, 95):6.2f} ms | máx {max(v):6.2f} ms")


if __name__ == "__main__":
    main()
