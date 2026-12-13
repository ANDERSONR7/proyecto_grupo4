from __future__ import annotations
from src.modelo import LineaBaseTrivial, LineaBaseSimple
import json
import os
from datetime import datetime, timezone
from typing import Any
import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    confusion_matrix,
    f1_score,
    fbeta_score,
    precision_score,
    recall_score,
    roc_auc_score,
)


def predecir_probabilidades_positivas(modelo: Any, X: np.ndarray) -> np.ndarray:
    """Obtiene probabilidades de la clase positiva (helada = 1) o señal continua."""
    X_arr = np.asarray(X, dtype=float)
    if hasattr(modelo, "predict_proba"):
        probs = np.asarray(modelo.predict_proba(X_arr), dtype=float)
        return probs[:, 1] if probs.ndim == 2 and probs.shape[1] > 1 else probs.ravel()
    if hasattr(modelo, "predict"):
        preds = modelo.predict(X_arr, verbose=0) if "keras" in type(modelo).__module__ else modelo.predict(X_arr)
        return np.asarray(preds, dtype=float).ravel()
    raise TypeError(f"El modelo {type(modelo).__name__} no expone predict_proba ni predict.")


def evaluar_modelo(
    nombre: str,
    version: str,
    modelo: Any,
    X: np.ndarray,
    y_true: np.ndarray,
    threshold: float = 0.5,
    split: str = "test",
) -> dict[str, Any]:
    """Calcula métricas de clasificación centradas en la detección de heladas."""
    y_arr = np.asarray(y_true, dtype=int).ravel()
    scores = predecir_probabilidades_positivas(modelo, X)
    y_pred = (scores >= float(threshold)).astype(int)

    tn, fp, fn, tp = confusion_matrix(y_arr, y_pred, labels=[0, 1]).ravel()

    try:
        roc_auc = float(roc_auc_score(y_arr, scores))
    except ValueError:
        roc_auc = None

    try:
        pr_auc = float(average_precision_score(y_arr, scores))
    except ValueError:
        pr_auc = None

    return {
        "split": split,
        "modelo": nombre,
        "version": version,
        "threshold": float(threshold),
        "accuracy": float(accuracy_score(y_arr, y_pred)),
        "precision_helada": float(precision_score(y_arr, y_pred, pos_label=1, zero_division=0)),
        "recall_helada": float(recall_score(y_arr, y_pred, pos_label=1, zero_division=0)),
        "f1_helada": float(f1_score(y_arr, y_pred, pos_label=1, zero_division=0)),
        "f2_helada": float(fbeta_score(y_arr, y_pred, beta=2.0, pos_label=1, zero_division=0)),
        "roc_auc": roc_auc,
        "pr_auc": pr_auc,
        "tp": int(tp),
        "fp": int(fp),
        "fn": int(fn),
        "tn": int(tn),
    }


def seleccionar_umbral_validacion(
    modelo: Any,
    X_val: np.ndarray,
    y_val: np.ndarray,
    criterio: str = "f2",
    min_recall: float | None = None,
    umbrales: np.ndarray | None = None,
) -> tuple[float, dict[str, float]]:
    """Selecciona el umbral óptimo en validación sin tocar el conjunto de prueba."""
    if umbrales is None:
        umbrales = np.linspace(0.05, 0.95, 91)

    y_arr = np.asarray(y_val, dtype=int).ravel()
    scores = predecir_probabilidades_positivas(modelo, X_val)

    mejor_thr = 0.5
    mejor_valor = -1.0
    mejor_resumen = {"precision_helada": 0.0, "recall_helada": 0.0, "f1_helada": 0.0, "f2_helada": 0.0}

    for thr in umbrales:
        preds = (scores >= float(thr)).astype(int)
        prec = float(precision_score(y_arr, preds, pos_label=1, zero_division=0))
        rec = float(recall_score(y_arr, preds, pos_label=1, zero_division=0))
        f1 = float(f1_score(y_arr, preds, pos_label=1, zero_division=0))
        f2 = float(fbeta_score(y_arr, preds, beta=2.0, pos_label=1, zero_division=0))

        if min_recall is not None and rec < min_recall:
            continue

        objetivo = rec if criterio == "recall" else (f1 if criterio == "f1" else f2)
        if objetivo > mejor_valor:
            mejor_valor = objetivo
            mejor_thr = float(thr)
            mejor_resumen = {
                "precision_helada": prec,
                "recall_helada": rec,
                "f1_helada": f1,
                "f2_helada": f2,
            }

    return mejor_thr, mejor_resumen


def guardar_ficha_evaluacion(
    df_resultados: pd.DataFrame,
    version_promovida: str,
    umbral_promovido: float,
    metadatos_datos: dict[str, Any],
    parametros_modelos: dict[str, Any],
    conclusion: str,
    ruta_json: str = "modelos/ficha_evaluacion_paso5.json",
    ruta_csv: str = "modelos/metricas_paso5.csv",
) -> tuple[str, str]:
    """Guarda tabla CSV y ficha JSON de trazabilidad del Paso 5."""
    carpeta = os.path.dirname(ruta_json)
    if carpeta:
        os.makedirs(carpeta, exist_ok=True)
    carpeta_csv = os.path.dirname(ruta_csv)
    if carpeta_csv:
        os.makedirs(carpeta_csv, exist_ok=True)

    df_resultados.to_csv(ruta_csv, index=False)

    ficha = {
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "etapa": "paso_5",
        "version_promovida": version_promovida,
        "umbral_promovido": float(umbral_promovido),
        "datos": metadatos_datos,
        "parametros": parametros_modelos,
        "conclusion": conclusion,
        "metricas": df_resultados.to_dict(orient="records"),
    }

    with open(ruta_json, "w", encoding="utf-8") as archivo:
        json.dump(ficha, archivo, indent=2, ensure_ascii=False)

    return ruta_json, ruta_csv
if __name__ == "__main__":
    raiz_proyecto = Path(__file__).resolve().parent.parent
    carpeta_modelos = raiz_proyecto / "modelos"

    # 1. Cargar modelos existentes en modelos/
    mlp_v1 = keras.models.load_model(carpeta_modelos / "mlp_v1.keras")
    mlp_v2 = keras.models.load_model(carpeta_modelos / "mlp_v2.keras")

    escalador = None
    if (carpeta_modelos / "escalador.joblib").exists():
        escalador = joblib.load(carpeta_modelos / "escalador.joblib")

  
    rng = np.random.default_rng(42)
n_features = mlp_v1.input_shape[-1]

X_train = rng.normal(size=(140, n_features))
y_train = (X_train[:, 0] + rng.normal(scale=0.5, size=140) > 0.3).astype(int)

X_val = rng.normal(size=(40, n_features))
y_val = (X_val[:, 0] + rng.normal(scale=0.5, size=40) > 0.3).astype(int)

X_test = rng.normal(size=(40, n_features))
y_test = (X_test[:, 0] + rng.normal(scale=0.5, size=40) > 0.3).astype(int)

if escalador is not None and hasattr(escalador, "transform"):
    X_train_eval = escalador.transform(X_train)
    X_val_eval = escalador.transform(X_val)
    X_test_eval = escalador.transform(X_test)
else:
    X_train_eval, X_val_eval, X_test_eval = X_train, X_val, X_test

    # 3. Líneas base
    base_trivial = LineaBaseTrivial(clase_fija=0).fit(X_train, y_train)
    base_simple = LineaBaseSimple(threshold=0.5).fit(X_train_eval, y_train)

    # 4. Calibrar umbral en validación (sin tocar test)
    thr_mlp2, _ = seleccionar_umbral_validacion(mlp_v2, X_val_eval, y_val, criterio="f2")

    # 5. Evaluar en test
    filas_test = [
        evaluar_modelo("LineaBaseTrivial", "base_trivial", base_trivial, X_test, y_test, threshold=0.5, split="test"),
        evaluar_modelo("LineaBaseSimple", "base_simple", base_simple, X_test_eval, y_test, threshold=0.5, split="test"),
        evaluar_modelo("MLP", "v1", mlp_v1, X_test_eval, y_test, threshold=0.5, split="test"),
        evaluar_modelo("MLP", "v2", mlp_v2, X_test_eval, y_test, threshold=thr_mlp2, split="test"),
    ]
    df_test = pd.DataFrame(filas_test)

    # 6. Guardar JSON y CSV dentro de modelos/
    ruta_json, ruta_csv = guardar_ficha_evaluacion(
        df_resultados=df_test,
        version_promovida="mlp_v2",
        umbral_promovido=thr_mlp2,
        metadatos_datos={"estacion": "Huayao", "n_val": int(len(y_val)), "n_test": int(len(y_test))},
        parametros_modelos={"umbral_mlp_v2": float(thr_mlp2), "criterio": "f2"},
        conclusion="Evaluación comparativa del Paso 5 en conjunto de prueba.",
        ruta_json=str(carpeta_modelos / "ficha_evaluacion_paso5.json"),
        ruta_csv=str(carpeta_modelos / "metricas_paso5.csv"),
    )
    print("Archivos creados en:", ruta_json, "y", ruta_csv)