from __future__ import annotations

import os
from typing import Any
import numpy as np
import tensorflow as tf
from tensorflow import keras
from tensorflow.keras import layers
from sklearn.linear_model import LogisticRegression
from sklearn.utils.class_weight import compute_class_weight


# =====================================================================
# 1. LÍNEAS BASE
# =====================================================================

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


# =====================================================================
# 2. UTILIDAD PARA PESOS DE CLASE (DESBALANCE DE HELADAS)
# =====================================================================

def calcular_class_weight(y: np.ndarray) -> dict[int, float]:
    """Calcula pesos balanceados para mitigar el desbalance de clases."""
    y_arr = np.asarray(y, dtype=int).ravel()
    clases = np.unique(y_arr)
    pesos = compute_class_weight(class_weight="balanced", classes=clases, y=y_arr)
    return {int(c): float(w) for c, w in zip(clases, pesos)}


# =====================================================================
# 3. RED NEURONAL KERAS — VERSIÓN 1 (BASE)
# =====================================================================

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


# =====================================================================
# 4. RED NEURONAL KERAS — VERSIÓN 2+ (DROPOUT + EARLY STOPPING + CLASS_WEIGHT)
# =====================================================================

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


# =====================================================================
# 5. GUARDADO Y CARGA DE MODELOS KERAS
# =====================================================================

def guardar_modelo_keras(modelo: keras.Model, ruta: str) -> str:
    carpeta = os.path.dirname(ruta)
    if carpeta:
        os.makedirs(carpeta, exist_ok=True)
    modelo.save(ruta)
    return ruta


def cargar_modelo_keras(ruta: str) -> keras.Model:
    return keras.models.load_model(ruta)