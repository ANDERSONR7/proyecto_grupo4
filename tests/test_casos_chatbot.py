"""Verifica que los 20 casos de prueba del chatbot sean coherentes con la API real.

Si se promueve otro modelo, los riesgos esperados cambian: este test avisa.
"""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.api import app

RUTA = Path(__file__).resolve().parent / "casos_chatbot.json"
DATOS = json.loads(RUTA.read_text(encoding="utf-8"))
CASOS = DATOS["casos"]
CAMPOS = {"id", "categoria", "titulo", "turnos_usuario", "simular_api_caida", "payload_api",
          "api_esperada", "payload_invalido", "status_api_invalido",
          "comportamiento_esperado", "no_debe"}


@pytest.fixture(scope="module")
def cliente():
    with TestClient(app) as c:
        yield c


def test_hay_20_casos_con_ids_unicos_y_campos_completos():
    assert len(CASOS) == 20
    assert sorted(c["id"] for c in CASOS) == list(range(1, 21))
    for c in CASOS:
        assert CAMPOS <= set(c), f"Caso {c['id']}: faltan campos"
        assert c["turnos_usuario"] and c["comportamiento_esperado"] and c["no_debe"]


def test_el_umbral_coincide_con_el_modelo_promovido(cliente):
    assert cliente.get("/salud").json()["umbral"] == DATOS["umbral"]


@pytest.mark.parametrize("caso", [c for c in CASOS if c["payload_api"]], ids=lambda c: f"caso{c['id']}")
def test_riesgo_esperado_coincide_con_la_api(cliente, caso):
    r = cliente.post("/predecir", json=caso["payload_api"])
    assert r.status_code == 200
    cuerpo = r.json()
    esperado = caso["api_esperada"]
    assert cuerpo["riesgo"] == pytest.approx(esperado["riesgo"], abs=1e-4)
    assert cuerpo["helada_probable"] == esperado["helada_probable"]


@pytest.mark.parametrize("caso", [c for c in CASOS if c["payload_invalido"]], ids=lambda c: f"caso{c['id']}")
def test_los_datos_invalidos_dan_400(cliente, caso):
    r = cliente.post("/predecir", json=caso["payload_invalido"])
    assert r.status_code == caso["status_api_invalido"] == 400
    assert r.json()["error"]
