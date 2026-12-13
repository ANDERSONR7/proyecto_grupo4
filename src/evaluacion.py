"""Métricas, elección del umbral, fichas JSON por versión y promoción.

Reglas:
  * La versión y el umbral se eligen SOLO con validación.
  * La prueba se evalúa una única vez, después de elegir.
  * Costo de errores: no avisar una helada que sí ocurre es peor que una
    falsa alarma. Por eso el umbral se elige maximizando F2 (da más peso
    al recall que a la precisión).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from sklearn.metrics import average_precision_score, fbeta_score, precision_score, recall_score, roc_auc_score

CARPETA_MODELOS = Path("modelos")


def calcular_metricas(y_real: np.ndarray, prob: np.ndarray, umbral: float) -> dict:
    """Métricas centradas en detectar heladas (clase 1)."""
    y = np.asarray(y_real).astype(int)
    pred = (np.asarray(prob) >= umbral).astype(int)
    tp = int(((pred == 1) & (y == 1)).sum())
    fp = int(((pred == 1) & (y == 0)).sum())
    fn = int(((pred == 0) & (y == 1)).sum())
    tn = int(((pred == 0) & (y == 0)).sum())
    hay_ambas_clases = len(np.unique(y)) == 2
    return {
        "umbral": float(umbral),
        "recall_helada": float(recall_score(y, pred, zero_division=0)),
        "precision_helada": float(precision_score(y, pred, zero_division=0)),
        "f1_helada": float(fbeta_score(y, pred, beta=1.0, zero_division=0)),
        "f2_helada": float(fbeta_score(y, pred, beta=2.0, zero_division=0)),
        "exactitud": float((pred == y).mean()),
        "pr_auc": float(average_precision_score(y, prob)) if hay_ambas_clases else float("nan"),
        "roc_auc": float(roc_auc_score(y, prob)) if hay_ambas_clases else float("nan"),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
    }


def elegir_umbral_en_validacion(y_val: np.ndarray, prob_val: np.ndarray, beta: float = 2.0) -> float:
    """Busca el umbral que maximiza F-beta en validación (beta=2: prioriza recall).

    Si hay empate, se prefiere el umbral más bajo (avisa más, más seguro).
    """
    y = np.asarray(y_val).astype(int)
    mejor_umbral, mejor_valor = 0.5, -1.0
    for umbral in np.round(np.arange(0.05, 0.96, 0.01), 2):
        pred = (np.asarray(prob_val) >= umbral).astype(int)
        valor = fbeta_score(y, pred, beta=beta, zero_division=0)
        if valor > mejor_valor + 1e-12:
            mejor_umbral, mejor_valor = float(umbral), float(valor)
    return mejor_umbral


def guardar_ficha_version(
    nombre: str,
    carpeta: Path,
    parametros: dict,
    datos: dict,
    metricas_validacion: dict,
    metricas_prueba: dict | None = None,
    archivos: dict | None = None,
    notas: str = "",
) -> Path:
    """Guarda la ficha JSON de una versión (fecha, datos, parámetros, métricas)."""
    carpeta = Path(carpeta)
    (carpeta / "fichas").mkdir(parents=True, exist_ok=True)
    ficha = {
        "version": nombre,
        "fecha_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "datos": datos,
        "parametros": parametros,
        "archivos": archivos or {},
        "metricas_validacion": metricas_validacion,
        "metricas_prueba": metricas_prueba,
        "notas": notas,
    }
    ruta = carpeta / "fichas" / f"{nombre}.json"
    ruta.write_text(json.dumps(ficha, indent=2, ensure_ascii=False), encoding="utf-8")
    return ruta


def promover_version(carpeta: Path, nombre: str, umbral: float, features: list[str], razon: str) -> Path:
    """Marca la versión promovida (la que carga la API)."""
    ruta = Path(carpeta) / "promovido.json"
    contenido = {
        "version": nombre,
        "archivo_modelo": f"modelos/{nombre}.keras",
        "archivo_escalador": "modelos/escalador.joblib",
        "umbral": float(umbral),
        "features": features,
        "fecha_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "razon": razon,
    }
    ruta.write_text(json.dumps(contenido, indent=2, ensure_ascii=False), encoding="utf-8")
    return ruta


def cargar_promovido(carpeta: Path = CARPETA_MODELOS) -> dict:
    """Lee promovido.json (lanza un error claro si no existe)."""
    ruta = Path(carpeta) / "promovido.json"
    if not ruta.exists():
        raise FileNotFoundError(f"No existe {ruta}. Ejecuta primero: python entrenar.py")
    return json.loads(ruta.read_text(encoding="utf-8"))
