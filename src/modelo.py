from __future__ import annotations

import os
from typing import Any
import numpy as np
import tensorflow as tf
from tensorflow import keras
from tensorflow.keras import layers
from sklearn.linear_model import LogisticRegression
from sklearn.utils.class_weight import compute_class_weight


class LineaBaseTrivial:
    """Predice siempre una clase fija (por defecto 0 = sin helada)."""

    def __init__(self, clase_fija: int = 0):
        self.clase_fija = int(clase_fija)

    def fit(self, X: np.ndarray, y: np.ndarray) -> "LineaBaseTrivial":
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        n = len(np.asarray(X))
        return np.full(shape=n, fill_value=self.clase_fija, dtype=int)

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        preds = self.predict(X).astype(float)
        return np.column_stack([1.0 - preds, preds])


class LineaBaseSimple:
    """Línea base lineal sencilla (Regresión Logística) con umbral configurable."""

    def __init__(self, threshold: float = 0.5, max_iter: int = 500, random_state: int = 42):
        self.threshold = float(threshold)
        self.model = LogisticRegression(max_iter=max_iter, random_state=random_state)

    def fit(self, X: np.ndarray, y: np.ndarray) -> "LineaBaseSimple":
        X = np.asarray(X, dtype=float)
        y = np.asarray(y, dtype=int).ravel()
        self.model.fit(X, y)
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        X = np.asarray(X, dtype=float)
        return self.model.predict_proba(X)

    def predict(self, X: np.ndarray) -> np.ndarray:
        probs_pos = self.predict_proba(X)[:, 1]
        return (probs_pos >= self.threshold).astype(int)



def calcular_class_weight(y: np.ndarray) -> dict[int, float]:
    """Calcula pesos balanceados para mitigar el desbalance de clases."""
    y_arr = np.asarray(y, dtype=int).ravel()
    clases = np.unique(y_arr)
    pesos = compute_class_weight(class_weight="balanced", classes=clases, y=y_arr)
    return {int(c): float(w) for c, w in zip(clases, pesos)}



def crear_red_v1(input_dim: int, learning_rate: float = 1e-3) -> keras.Model:
    """Crea una red multicapa base sencilla en Keras."""
    modelo = keras.Sequential(
        [
            layers.Input(shape=(input_dim,)),
            layers.Dense(16, activation="relu"),
            layers.Dense(1, activation="sigmoid"),
        ],
        name="red_heladas_v1",
    )
    modelo.compile(
        optimizer=keras.optimizers.Adam(learning_rate=learning_rate),
        loss="binary_crossentropy",
        metrics=["accuracy"],
    )
    return modelo


def entrenar_red_v1(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray | None = None,
    y_val: np.ndarray | None = None,
    epochs: int = 50,
    batch_size: int = 32,
    learning_rate: float = 1e-3,
    seed: int = 42,
    verbose: int = 0,
) -> tuple[keras.Model, keras.callbacks.History]:
    """Entrena la red base v1."""
    tf.keras.utils.set_random_seed(seed)
    X_train = np.asarray(X_train, dtype=float)
    y_train = np.asarray(y_train, dtype=int).ravel()

    validation_data = None
    if X_val is not None and y_val is not None:
        validation_data = (np.asarray(X_val, dtype=float), np.asarray(y_val, dtype=int).ravel())

    modelo = crear_red_v1(input_dim=X_train.shape[1], learning_rate=learning_rate)
    history = modelo.fit(
        X_train,
        y_train,
        validation_data=validation_data,
        epochs=epochs,
        batch_size=batch_size,
        verbose=verbose,
    )
    return modelo, history



def crear_red_v2(
    input_dim: int,
    dropout_rate: float = 0.2,
    learning_rate: float = 1e-3,
) -> keras.Model:
    """Crea una red multicapa v2 con Dropout para regularización."""
    modelo = keras.Sequential(
        [
            layers.Input(shape=(input_dim,)),
            layers.Dense(32, activation="relu"),
            layers.Dropout(dropout_rate),
            layers.Dense(16, activation="relu"),
            layers.Dropout(dropout_rate / 2),
            layers.Dense(1, activation="sigmoid"),
        ],
        name="red_heladas_v2",
    )
    modelo.compile(
        optimizer=keras.optimizers.Adam(learning_rate=learning_rate),
        loss="binary_crossentropy",
        metrics=["accuracy"],
    )
    return modelo


def entrenar_red_v2(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray | None = None,
    y_val: np.ndarray | None = None,
    epochs: int = 100,
    batch_size: int = 32,
    dropout_rate: float = 0.2,
    learning_rate: float = 1e-3,
    patience: int = 10,
    usar_class_weight: bool = True,
    class_weight: dict[int, float] | None = None,
    seed: int = 42,
    verbose: int = 0,
) -> tuple[keras.Model, keras.callbacks.History, dict[int, float] | None]:
    """Entrena la red v2 con Early Stopping y class_weight para clases desbalanceadas."""
    tf.keras.utils.set_random_seed(seed)
    X_train = np.asarray(X_train, dtype=float)
    y_train = np.asarray(y_train, dtype=int).ravel()

    pesos_clase: dict[int, float] | None = None
    if usar_class_weight:
        pesos_clase = class_weight if class_weight is not None else calcular_class_weight(y_train)

    callbacks: list[keras.callbacks.Callback] = []
    validation_data = None
    if X_val is not None and y_val is not None:
        validation_data = (np.asarray(X_val, dtype=float), np.asarray(y_val, dtype=int).ravel())
        callbacks.append(
            keras.callbacks.EarlyStopping(
                monitor="val_loss",
                patience=patience,
                restore_best_weights=True,
            )
        )
    else:
        callbacks.append(
            keras.callbacks.EarlyStopping(
                monitor="loss",
                patience=patience,
                restore_best_weights=True,
            )
        )

    modelo = crear_red_v2(
        input_dim=X_train.shape[1],
        dropout_rate=dropout_rate,
        learning_rate=learning_rate,
    )
    history = modelo.fit(
        X_train,
        y_train,
        validation_data=validation_data,
        epochs=epochs,
        batch_size=batch_size,
        class_weight=pesos_clase,
        callbacks=callbacks,
        verbose=verbose,
    )
    return modelo, history, pesos_clase


def guardar_modelo_keras(modelo: keras.Model, ruta: str) -> str:
    carpeta = os.path.dirname(ruta)
    if carpeta:
        os.makedirs(carpeta, exist_ok=True)
    modelo.save(ruta)
    return ruta


def cargar_modelo_keras(ruta: str) -> keras.Model:
    return keras.models.load_model(ruta)
import numpy as np
from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    confusion_matrix,
    roc_auc_score,
    average_precision_score,
)


def predecir_con_umbral(modelo: Any, X: np.ndarray, threshold: float = 0.5) -> tuple[np.ndarray, np.ndarray]:
    """Devuelve (clases_predichas, probabilidades_clase_1) para modelos con predict_proba o Keras."""
    X = np.asarray(X, dtype=float)

    if hasattr(modelo, "predict_proba"):
        probs = np.asarray(modelo.predict_proba(X), dtype=float)
        probs_pos = probs[:, 1] if probs.ndim == 2 and probs.shape[1] > 1 else probs.ravel()
    else:
        probs_pos = np.asarray(modelo.predict(X, verbose=0), dtype=float).ravel()

    preds = (probs_pos >= float(threshold)).astype(int)
    return preds, probs_pos


def evaluar_clasificador_heladas(
    nombre: str,
    modelo: Any,
    X: np.ndarray,
    y_true: np.ndarray,
    threshold: float = 0.5,
) -> dict[str, Any]:
    """Calcula métricas clave para heladas (clase 1 = helada) con umbral configurable."""
    y_arr = np.asarray(y_true, dtype=int).ravel()
    y_pred, probs_pos = predecir_con_umbral(modelo, X, threshold=threshold)

    tn, fp, fn, tp = confusion_matrix(y_arr, y_pred, labels=[0, 1]).ravel()

    try:
        roc_auc = float(roc_auc_score(y_arr, probs_pos))
    except ValueError:
        roc_auc = np.nan

    try:
        pr_auc = float(average_precision_score(y_arr, probs_pos))
    except ValueError:
        pr_auc = np.nan

    return {
        "modelo": nombre,
        "threshold": float(threshold),
        "accuracy": float(accuracy_score(y_arr, y_pred)),
        "precision_helada": float(precision_score(y_arr, y_pred, pos_label=1, zero_division=0)),
        "recall_helada": float(recall_score(y_arr, y_pred, pos_label=1, zero_division=0)),
        "f1_helada": float(f1_score(y_arr, y_pred, pos_label=1, zero_division=0)),
        "roc_auc": roc_auc,
        "pr_auc": pr_auc,
        "tp": int(tp),
        "fp": int(fp),
        "fn": int(fn),
        "tn": int(tn),
    }


def buscar_mejor_umbral(
    modelo: Any,
    X_val: np.ndarray,
    y_val: np.ndarray,
    metrica: str = "f1",
    min_recall: float | None = None,
    umbrales: np.ndarray | None = None,
) -> tuple[float, dict[str, float]]:
    """
    Busca el mejor umbral sobre validación (nunca sobre test) según 'f1' o 'recall'.
    Si se indica min_recall, filtra umbrales que alcancen al menos ese recall en la clase 1.
    """
    if umbrales is None:
        umbrales = np.linspace(0.10, 0.90, 81)

    y_arr = np.asarray(y_val, dtype=int).ravel()
    _, probs_pos = predecir_con_umbral(modelo, X_val, threshold=0.5)

    mejor_umbral = 0.5
    mejor_puntaje = -1.0
    mejor_detalle = {"precision": 0.0, "recall": 0.0, "f1": 0.0}

    for thr in umbrales:
        preds = (probs_pos >= float(thr)).astype(int)
        prec = float(precision_score(y_arr, preds, pos_label=1, zero_division=0))
        rec = float(recall_score(y_arr, preds, pos_label=1, zero_division=0))
        f1 = float(f1_score(y_arr, preds, pos_label=1, zero_division=0))

        if min_recall is not None and rec < min_recall:
            continue

        puntaje = rec if metrica == "recall" else f1
        if puntaje > mejor_puntaje:
            mejor_puntaje = puntaje
            mejor_umbral = float(thr)
            mejor_detalle = {"precision": prec, "recall": rec, "f1": f1}

    return mejor_umbral, mejor_detalle