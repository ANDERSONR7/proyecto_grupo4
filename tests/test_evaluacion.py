"""Pruebas de métricas, umbral y promoción."""
import json

import numpy as np
import pytest

from src import evaluacion


def test_metricas_cuentan_bien_la_matriz_de_confusion():
    y = np.array([1, 1, 0, 0, 1])
    prob = np.array([0.9, 0.2, 0.8, 0.1, 0.7])
    m = evaluacion.calcular_metricas(y, prob, 0.5)
    assert (m["tp"], m["fp"], m["fn"], m["tn"]) == (2, 1, 1, 1)
    assert m["recall_helada"] == pytest.approx(2 / 3)
    assert m["precision_helada"] == pytest.approx(2 / 3)


def test_umbral_prioriza_no_dejar_pasar_heladas():
    y = np.array([1, 1, 1, 0, 0, 0, 0, 0])
    prob = np.array([0.40, 0.45, 0.90, 0.30, 0.35, 0.10, 0.05, 0.20])
    umbral = evaluacion.elegir_umbral_en_validacion(y, prob)
    m = evaluacion.calcular_metricas(y, prob, umbral)
    assert m["recall_helada"] == 1.0  # con F2 conviene detectar las 3 heladas


def test_ficha_y_promocion_se_guardan(tmp_path):
    evaluacion.guardar_ficha_version("red_x", tmp_path, {"a": 1}, {"filas": 3}, {"f2": 0.5}, None)
    ficha = json.loads((tmp_path / "fichas" / "red_x.json").read_text(encoding="utf-8"))
    assert ficha["version"] == "red_x" and "fecha_utc" in ficha
    evaluacion.promover_version(tmp_path, "red_x", 0.4, ["f1"], "prueba")
    assert evaluacion.cargar_promovido(tmp_path)["version"] == "red_x"


def test_cargar_promovido_da_error_claro_si_no_existe(tmp_path):
    with pytest.raises(FileNotFoundError, match="entrenar.py"):
        evaluacion.cargar_promovido(tmp_path)
