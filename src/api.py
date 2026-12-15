"""API del sistema de alerta de heladas (FastAPI).

Endpoints:
  GET  /salud     -> estado del servicio y versión del modelo cargado.
  POST /predecir  -> riesgo de helada para la noche siguiente.

El modelo y el escalador se cargan UNA vez, al arrancar el servidor.
Las entradas inválidas devuelven código 400 con un mensaje claro en español.

Ejecutar (desde la carpeta del proyecto):
    uvicorn src.api:app --reload
"""
from __future__ import annotations

import json
import math
import os
import time
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")

import joblib
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from tensorflow import keras

from src import datos

RAIZ = Path(__file__).resolve().parent.parent

# Rangos físicamente razonables para la estación Huayao (≈ 3 300 m).
RANGOS = {
    "temp_max": (-10.0, 35.0, "°C"),
    "temp_min": (-20.0, 25.0, "°C"),
    "humedad": (0.0, 100.0, "%"),
    "precipitacion": (0.0, 300.0, "mm"),
}
NOMBRES = {
    "temp_max": "temperatura máxima",
    "temp_min": "temperatura mínima",
    "humedad": "humedad relativa",
    "precipitacion": "precipitación",
}


class ErrorEntrada(ValueError):
    """Entrada inválida: se responde con código 400."""


def cargar_artefactos(raiz: Path = RAIZ) -> dict:
    """Carga la versión promovida: modelo, escalador, umbral y versión."""
    ficha = json.loads((raiz / "modelos" / "promovido.json").read_text(encoding="utf-8"))
    return {
        "modelo": keras.models.load_model(raiz / ficha["archivo_modelo"]),
        "escalador": joblib.load(raiz / ficha["archivo_escalador"]),
        "umbral": float(ficha["umbral"]),
        "version": ficha["version"],
    }


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    app.state.artefactos = cargar_artefactos()
    yield


app = FastAPI(
    title="Alerta de heladas - Valle del Mantaro",
    description="Estima el riesgo de helada de la noche siguiente (proyecto académico).",
    lifespan=ciclo_de_vida,
)


def _numero(cuerpo: dict, campo: str) -> float:
    """Valida que el campo exista, sea un número real y esté en rango."""
    if campo not in cuerpo or cuerpo[campo] is None:
        raise ErrorEntrada(f"Falta el campo '{campo}' ({NOMBRES[campo]}).")
    valor = cuerpo[campo]
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise ErrorEntrada(f"El campo '{campo}' ({NOMBRES[campo]}) debe ser un número, no texto.")
    if not math.isfinite(valor):
        raise ErrorEntrada(f"El campo '{campo}' ({NOMBRES[campo]}) no es un número válido.")
    minimo, maximo, unidad = RANGOS[campo]
    if not minimo <= valor <= maximo:
        raise ErrorEntrada(
            f"El campo '{campo}' ({NOMBRES[campo]}) está fuera de rango: "
            f"debe estar entre {minimo:g} y {maximo:g} {unidad}."
        )
    return float(valor)


def validar_entrada(cuerpo: object) -> dict:
    """Valida el cuerpo de la solicitud y devuelve los valores limpios."""
    if not isinstance(cuerpo, dict):
        raise ErrorEntrada("El cuerpo debe ser un objeto JSON con los datos del día.")
    valores = {campo: _numero(cuerpo, campo) for campo in RANGOS}
    if valores["temp_min"] > valores["temp_max"]:
        raise ErrorEntrada("La temperatura mínima no puede ser mayor que la máxima.")

    mes = cuerpo.get("mes")
    if mes is None:
        mes = date.today().month
    if isinstance(mes, bool) or not isinstance(mes, int) or not 1 <= mes <= 12:
        raise ErrorEntrada("El campo 'mes' debe ser un número entero entre 1 y 12.")
    valores["mes"] = mes
    return valores


@app.get("/salud")
def salud(request: Request) -> dict:
    """Indica que el servicio está vivo y qué modelo tiene cargado."""
    art = request.app.state.artefactos
    return {"estado": "ok", "version_modelo": art["version"], "umbral": art["umbral"]}


CUERPO_DOCS = {
    "required": True,
    "content": {"application/json": {
        "schema": {
            "type": "object",
            "required": ["temp_max", "temp_min", "humedad", "precipitacion"],
            "properties": {
                "temp_max": {"type": "number", "description": "Temperatura máxima del día (°C)"},
                "temp_min": {"type": "number", "description": "Temperatura mínima del día (°C)"},
                "humedad": {"type": "number", "description": "Humedad relativa (%)"},
                "precipitacion": {"type": "number", "description": "Precipitación del día (mm)"},
                "mes": {"type": "integer", "description": "Mes 1-12 (opcional; si falta se usa el mes actual)"},
            },
        },
        "example": {"temp_max": 17.0, "temp_min": 0.5, "humedad": 60.0, "precipitacion": 0.0, "mes": 7},
    }},
}


@app.post("/predecir", openapi_extra={"requestBody": CUERPO_DOCS})
async def predecir(request: Request):
    """Devuelve el riesgo (probabilidad) de helada de la noche siguiente."""
    inicio = time.perf_counter()
    try:
        cuerpo = await request.json()
    except Exception:
        return JSONResponse(status_code=400, content={"error": "El cuerpo no es un JSON válido."})
    try:
        v = validar_entrada(cuerpo)
    except ErrorEntrada as error:
        return JSONResponse(status_code=400, content={"error": str(error)})

    art = request.app.state.artefactos
    fila = datos.fila_features(v["temp_max"], v["temp_min"], v["humedad"], v["precipitacion"], v["mes"])
    entrada = art["escalador"].transform(fila)
    riesgo = float(art["modelo"](entrada, training=False).numpy().reshape(-1)[0])
    return {
        "riesgo": round(riesgo, 4),
        "helada_probable": riesgo >= art["umbral"],
        "umbral": art["umbral"],
        "version_modelo": art["version"],
        "latencia_ms": round((time.perf_counter() - inicio) * 1000.0, 2),
    }
