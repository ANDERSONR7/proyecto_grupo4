"""Líneas base y redes neuronales para predecir helada de la noche siguiente.

  * LineaBaseTrivial : siempre dice "no habrá helada".
  * LineaBaseSimple  : regresión logística.
  * red_v1           : red pequeña (8-4) sin regularización fuerte.
  * red_v2           : red más grande con dropout y regularización L2.

Todas se entrenan con pesos de clase, porque las heladas son pocas
(la exactitud engaña: la línea base trivial ya saca ~87 %).
"""
from __future__ import annotations

import os

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")

import numpy as np
from sklearn.linear_model import LogisticRegression
from tensorflow import keras
from tensorflow.keras import layers, regularizers


class LineaBaseTrivial:
    """Predice siempre la misma clase (por defecto, 0 = no habrá helada)."""

    def __init__(self, clase_fija: int = 0):
        self.clase_fija = clase_fija

    def fit(self, X: np.ndarray, y: np.ndarray) -> "LineaBaseTrivial":
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        """Probabilidad de helada (clase 1): constante."""
        return np.full(len(X), float(self.clase_fija))


class LineaBaseSimple:
    """Regresión logística con pesos de clase balanceados."""

    def __init__(self, semilla: int = 42):
        self.modelo = LogisticRegression(class_weight="balanced", max_iter=1000, random_state=semilla)

    def fit(self, X: np.ndarray, y: np.ndarray) -> "LineaBaseSimple":
        self.modelo.fit(X, y)
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        return self.modelo.predict_proba(X)[:, 1]


def calcular_pesos_de_clase(y: np.ndarray) -> dict[int, float]:
    """Pesos inversos a la frecuencia: cada helada pesa más que un día normal."""
    y = np.asarray(y).astype(int)
    total, n1 = len(y), int(y.sum())
    n0 = total - n1
    if n0 == 0 or n1 == 0:
        raise ValueError("Se necesitan días con y sin helada en entrenamiento")
    return {0: total / (2.0 * n0), 1: total / (2.0 * n1)}


def crear_red_v1(n_entradas: int) -> keras.Model:
    """Red pequeña: 8 -> 4 -> 1."""
    modelo = keras.Sequential(
        [
            layers.Input(shape=(n_entradas,)),
            layers.Dense(8, activation="relu"),
            layers.Dense(4, activation="relu"),
            layers.Dense(1, activation="sigmoid"),
        ],
        name="red_v1",
    )
    modelo.compile(optimizer=keras.optimizers.Adam(1e-3), loss="binary_crossentropy")
    return modelo


def crear_red_v2(n_entradas: int) -> keras.Model:
    """Red mayor con regularización: 16 -> 8 -> 1, dropout 0.2 y L2."""
    l2 = regularizers.l2(1e-3)
    modelo = keras.Sequential(
        [
            layers.Input(shape=(n_entradas,)),
            layers.Dense(16, activation="relu", kernel_regularizer=l2),
            layers.Dropout(0.2),
            layers.Dense(8, activation="relu", kernel_regularizer=l2),
            layers.Dropout(0.2),
            layers.Dense(1, activation="sigmoid"),
        ],
        name="red_v2",
    )
    modelo.compile(optimizer=keras.optimizers.Adam(1e-3), loss="binary_crossentropy")
    return modelo


CONSTRUCTORES = {"red_v1": crear_red_v1, "red_v2": crear_red_v2}

PARAMETROS_ENTRENAMIENTO = {
    "epocas_maximas": 200,
    "batch_size": 64,
    "paciencia_parada_temprana": 12,
    "optimizador": "adam",
    "tasa_aprendizaje": 1e-3,
}


def entrenar_red(
    nombre: str,
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray,
    y_val: np.ndarray,
    semilla: int = 42,
) -> keras.Model:
    """Entrena una red con parada temprana vigilando la pérdida en validación."""
    keras.utils.set_random_seed(semilla)
    modelo = CONSTRUCTORES[nombre](X_train.shape[1])
    parada = keras.callbacks.EarlyStopping(
        monitor="val_loss",
        patience=PARAMETROS_ENTRENAMIENTO["paciencia_parada_temprana"],
        restore_best_weights=True,
    )
    modelo.fit(
        X_train,
        y_train,
        validation_data=(X_val, y_val),
        epochs=PARAMETROS_ENTRENAMIENTO["epocas_maximas"],
        batch_size=PARAMETROS_ENTRENAMIENTO["batch_size"],
        class_weight=calcular_pesos_de_clase(y_train),
        callbacks=[parada],
        verbose=0,
    )
    return modelo


def probabilidad_helada(modelo, X: np.ndarray) -> np.ndarray:
    """Probabilidad de helada (clase 1) para cualquiera de los modelos."""
    if isinstance(modelo, keras.Model):
        return np.asarray(modelo(X, training=False)).reshape(-1)
    return np.asarray(modelo.predict_proba(X)).reshape(-1)
