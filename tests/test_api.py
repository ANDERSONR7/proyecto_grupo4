"""Pruebas de la API: caso exitoso y casos de error (código 400)."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.api import app

VALIDO = {"temp_max": 17.0, "temp_min": 0.5, "humedad": 60.0, "precipitacion": 0.0, "mes": 7}


@pytest.fixture(scope="module")
def cliente():
    if not (Path(__file__).resolve().parent.parent / "modelos" / "promovido.json").exists():
        pytest.skip("Falta modelos/promovido.json: ejecuta python entrenar.py")
    with TestClient(app) as c:  # arranca la app y carga el modelo una vez
        yield c


def test_salud(cliente):
    r = cliente.get("/salud")
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["estado"] == "ok" and cuerpo["version_modelo"]


def test_prediccion_exitosa_devuelve_riesgo_decision_y_version(cliente):
    r = cliente.post("/predecir", json=VALIDO)
    assert r.status_code == 200
    c = r.json()
    assert 0.0 <= c["riesgo"] <= 1.0
    assert isinstance(c["helada_probable"], bool)
    assert c["version_modelo"] and c["umbral"] > 0
    assert c["latencia_ms"] >= 0


def test_noche_fria_y_seca_tiene_mas_riesgo_que_dia_calido_y_humedo(cliente):
    frio = cliente.post("/predecir", json={**VALIDO, "temp_min": -3.0, "humedad": 35.0}).json()
    calido = cliente.post("/predecir", json={**VALIDO, "temp_min": 9.0, "humedad": 85.0, "precipitacion": 6.0, "mes": 1}).json()
    assert frio["riesgo"] > calido["riesgo"]


def test_mes_es_opcional(cliente):
    sin_mes = {k: v for k, v in VALIDO.items() if k != "mes"}
    assert cliente.post("/predecir", json=sin_mes).status_code == 200


@pytest.mark.parametrize(
    "cambio, texto",
    [
        ({"temp_max": None}, "Falta el campo 'temp_max'"),
        ({"humedad": "alta"}, "debe ser un número"),
        ({"humedad": "60"}, "debe ser un número"),
        ({"temp_min": True}, "debe ser un número"),
        ({"humedad": 140.0}, "fuera de rango"),
        ({"precipitacion": -2.0}, "fuera de rango"),
        ({"temp_max": 80.0}, "fuera de rango"),
        ({"temp_min": 20.0, "temp_max": 10.0}, "no puede ser mayor"),
        ({"mes": 13}, "entre 1 y 12"),
        ({"mes": "julio"}, "entre 1 y 12"),
    ],
)
def test_entradas_invalidas_devuelven_400_con_mensaje_claro(cliente, cambio, texto):
    r = cliente.post("/predecir", json={**VALIDO, **cambio})
    assert r.status_code == 400
    assert texto in r.json()["error"]


def test_campo_faltante_devuelve_400(cliente):
    sin_humedad = {k: v for k, v in VALIDO.items() if k != "humedad"}
    r = cliente.post("/predecir", json=sin_humedad)
    assert r.status_code == 400 and "humedad" in r.json()["error"]


def test_json_invalido_devuelve_400(cliente):
    r = cliente.post("/predecir", content="esto no es json", headers={"Content-Type": "application/json"})
    assert r.status_code == 400


def test_cuerpo_que_no_es_objeto_devuelve_400(cliente):
    assert cliente.post("/predecir", json=[1, 2, 3]).status_code == 400
