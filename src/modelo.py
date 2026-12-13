import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, confusion_matrix, f1_score, recall_score


def evaluar_lineas_base(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_test: np.ndarray,
    y_test: np.ndarray,
) -> dict:
    """Entrena y evalúa una línea base trivial (siempre 0) y regresión logística."""
    # 1. Línea base trivial: predecir siempre "sin helada" (0)
    pred_trivial = np.zeros_like(y_test, dtype=int)

    # 2. Línea base simple: regresión logística con peso balanceado
    clf = LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42)
    clf.fit(X_train, y_train)
    pred_lr = clf.predict(X_test)
    prob_lr = clf.predict_proba(X_test)[:, 1]

    resultados = {
        "trivial": {
            "recall_helada": float(recall_score(y_test, pred_trivial, zero_division=0)),
            "f1_helada": float(f1_score(y_test, pred_trivial, zero_division=0)),
            "matriz_confusion": confusion_matrix(y_test, pred_trivial).tolist(),
        },
        "regresion_logistica": {
            "recall_helada": float(recall_score(y_test, pred_lr, zero_division=0)),
            "f1_helada": float(f1_score(y_test, pred_lr, zero_division=0)),
            "matriz_confusion": confusion_matrix(y_test, pred_lr).tolist(),
            "reporte": classification_report(y_test, pred_lr, zero_division=0),
        },
        "modelo_lr": clf,
        "prob_lr_test": prob_lr,
    }
    return resultados


def construir_red_neuronal_base(input_dim: int):
    """Crea una red neuronal sencilla en Keras para clasificación binaria de helada."""
    from tensorflow import keras
    from tensorflow.keras import layers

    keras.utils.set_random_seed(42)
    modelo = keras.Sequential([
        layers.Input(shape=(input_dim,)),
        layers.Dense(16, activation="relu"),
        layers.Dense(8, activation="relu"),
        layers.Dense(1, activation="sigmoid"),
    ])
    modelo.compile(
        optimizer=keras.optimizers.Adam(learning_rate=1e-3),
        loss="binary_crossentropy",
        metrics=[
            keras.metrics.BinaryAccuracy(name="accuracy"),
            keras.metrics.Recall(name="recall"),
            keras.metrics.AUC(curve="PR", name="pr_auc"),
        ],
    )
    return modelo