from pathlib import Path
import numpy as np
import pandas as pd
from src.datos import cargar_y_preparar_datos, escalar_sin_fuga


def test_particion_temporal_y_escalado_sin_fuga(tmp_path: Path):
    # Crear un CSV sintético de prueba con 10 días consecutivos
    fechas = pd.date_range("2024-06-01", periods=10, freq="D")
    df_sint = pd.DataFrame({
        "FECHA": fechas.strftime("%d/%m/%Y"),
        "TEMPERATURA MÁXIMA (°C)": [18.0 + i * 0.2 for i in range(10)],
        "TEMPERATURA MÍNIMA (°C)": [2.0, -1.0, 1.5, -2.5, 3.0, 0.5, -1.5, 2.2, -0.5, 1.0],
        "HUMEDAD RELATIVA (%)": [70.0 + i for i in range(10)],
        "PRECIPITACIÓN (mm/día)": [0.0] * 10,
    })
    csv_path = tmp_path / "senamhi_test.csv"
    df_sint.to_csv(csv_path, index=False, encoding="utf-8-sig")

    corte = "2024-06-06"
    train_df, test_df, cols_features = cargar_y_preparar_datos(csv_path, corte)

    assert not train_df.empty and not test_df.empty
    assert train_df["fecha_dt"].max() <= pd.Timestamp(corte)
    assert test_df["fecha_dt"].min() > pd.Timestamp(corte)

    # Sin fechas repetidas entre train y test
    interseccion = set(train_df["fecha_dt"]).intersection(set(test_df["fecha_dt"]))
    assert len(interseccion) == 0

    # Escalado sin NaN ni infinitos y guardando en ruta temporal
    ruta_scaler = tmp_path / "escalador.joblib"
    X_train, X_test, _ = escalar_sin_fuga(train_df, test_df, cols_features, ruta_scaler)

    assert ruta_scaler.exists()
    assert not np.isnan(X_train).any() and not np.isinf(X_train).any()
    assert not np.isnan(X_test).any() and not np.isinf(X_test).any()