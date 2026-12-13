
import os
import numpy as np
import tensorflow as tf
from tensorflow import keras
from tensorflow.keras import layers
from pathlib import Path
import numpy as np
from tensorflow import keras
from src.datos import cargar_y_preparar_datos, escalar_sin_fuga
from src.modelo import construir_red_neuronal_base

RUTA_CSV = Path("datos/senamhi_huayao_2020_2026_unido.csv")
FECHA_CORTE = "2024-11-30"  # Verifica que coincida con tu partición acordada

train_df, test_df, cols_features = cargar_y_preparar_datos(RUTA_CSV, FECHA_CORTE)
X_train, X_test, _ = escalar_sin_fuga(
    train_df, test_df, cols_features, Path("modelos/escalador.joblib")
)

y_train = train_df["helada_noche_siguiente"].to_numpy(dtype=int)
y_test = test_df["helada_noche_siguiente"].to_numpy(dtype=int)

# Pesos de clase por el desbalance de heladas
n_neg = int((y_train == 0).sum())
n_pos = int((y_train == 1).sum())
class_weight = {0: 1.0, 1: n_neg / max(n_pos, 1)}

modelo = construir_red_neuronal_base(input_dim=X_train.shape[1])

callbacks = [
    keras.callbacks.EarlyStopping(
        monitor="val_loss", patience=10, restore_best_weights=True
    )
]

historia = modelo.fit(
    X_train,
    y_train,
    validation_split=0.2,
    epochs=80,
    batch_size=32,
    class_weight=class_weight,
    callbacks=callbacks,
    verbose=1,
)

Path("modelos").mkdir(exist_ok=True)
modelo.save("modelos/red_base_v1.keras")
print("Modelo guardado en modelos/red_base_v1.keras")


os.makedirs("modelos", exist_ok=True)
tf.keras.utils.set_random_seed(42)

# 1. Dataset sintético no lineal (ejemplo tipo XOR con ruido)
rng = np.random.default_rng(42)
n_por_cuadrante = 150

q1 = rng.normal(loc=[1.5, 1.5], scale=0.45, size=(n_por_cuadrante, 2))
q2 = rng.normal(loc=[-1.5, -1.5], scale=0.45, size=(n_por_cuadrante, 2))
q3 = rng.normal(loc=[-1.5, 1.5], scale=0.45, size=(n_por_cuadrante, 2))
q4 = rng.normal(loc=[1.5, -1.5], scale=0.45, size=(n_por_cuadrante, 2))

X = np.vstack([q1, q2, q3, q4])
y = np.array([0] * (2 * n_por_cuadrante) + [1] * (2 * n_por_cuadrante))

# Mezclar y dividir en entrenamiento (70%), validación (15%) y prueba (15%)
indices = rng.permutation(len(X))
X, y = X[indices], y[indices]

n_total = len(X)
n_train = int(0.70 * n_total)
n_val = int(0.85 * n_total)

X_train, y_train = X[:n_train], y[:n_train]
X_val, y_val = X[n_train:n_val], y[n_train:n_val]
X_test, y_test = X[n_val:], y[n_val:]

# Estandarización ajustada SOLO con X_train (evita fuga de datos)
mean = X_train.mean(axis=0)
std = np.where(X_train.std(axis=0) == 0, 1.0, X_train.std(axis=0))

X_train_scaled = (X_train - mean) / std
X_val_scaled = (X_val - mean) / std
X_test_scaled = (X_test - mean) / std


# 2. MLP Modelo 1 (Base: 1 capa oculta)
mlp_v1 = keras.Sequential(
    [
        layers.Input(shape=(X_train_scaled.shape[1],)),
        layers.Dense(16, activation="relu"),
        layers.Dense(1, activation="sigmoid"),
    ],
    name="mlp_v1",
)

mlp_v1.compile(
    optimizer=keras.optimizers.Adam(learning_rate=0.01),
    loss="binary_crossentropy",
    metrics=["accuracy"],
)

mlp_v1.fit(
    X_train_scaled,
    y_train,
    validation_data=(X_val_scaled, y_val),
    epochs=60,
    batch_size=32,
    verbose=0,
)

loss_v1, acc_v1 = mlp_v1.evaluate(X_test_scaled, y_test, verbose=0)
mlp_v1.save("modelos/mlp_v1.keras")
print(f"MLP v1 -> Test Accuracy: {acc_v1:.2%} | Test Loss: {loss_v1:.4f} | Guardado en modelos/mlp_v1.keras")


# 3. MLP Modelo 2 (2 capas ocultas + Dropout + Early Stopping)
mlp_v2 = keras.Sequential(
    [
        layers.Input(shape=(X_train_scaled.shape[1],)),
        layers.Dense(32, activation="relu"),
        layers.Dropout(0.2),
        layers.Dense(16, activation="relu"),
        layers.Dropout(0.1),
        layers.Dense(1, activation="sigmoid"),
    ],
    name="mlp_v2",
)

mlp_v2.compile(
    optimizer=keras.optimizers.Adam(learning_rate=0.01),
    loss="binary_crossentropy",
    metrics=["accuracy"],
)

early_stop = keras.callbacks.EarlyStopping(
    monitor="val_loss",
    patience=8,
    restore_best_weights=True,
)

history_v2 = mlp_v2.fit(
    X_train_scaled,
    y_train,
    validation_data=(X_val_scaled, y_val),
    epochs=100,
    batch_size=32,
    callbacks=[early_stop],
    verbose=0,
)

loss_v2, acc_v2 = mlp_v2.evaluate(X_test_scaled, y_test, verbose=0)
mlp_v2.save("modelos/mlp_v2.keras")
np.savez("modelos/mlp_scaler.npz", mean=mean, std=std)

epocas_v2 = len(history_v2.history["loss"])
print(
    f"MLP v2 -> Test Accuracy: {acc_v2:.2%} | Test Loss: {loss_v2:.4f} | "
    f"Épocas: {epocas_v2} | Guardado en modelos/mlp_v2.keras"
)