from pathlib import Path
import numpy as np
import pandas as pd
from src.datos import cargar_y_preparar_datos


def test_etiqueta_dia_siguiente_y_limpieza_sd(tmp_path: Path):
    # 5 días consecutivos:
    # Día 1 (2024-06-01): Tmin hoy = 3.0, Tmin mañana = -1.0  -> etiqueta debe ser 1
    # Día 2 (2024-06-02): Tmin hoy = -1.0, Tmin mañana = 1.5  -> etiqueta debe ser 0
    # Día 3 (2024-06-03): Tmin hoy = 1.5, Tmin mañana = S/D   -> sin etiqueta válida, debe excluirse
    # Día 4 (2024-06-04): Tmin hoy = S/D, Tmin mañana = 0.0   -> etiqueta debe ser 1 (0.0 <= 0)
    # Día 5 (2024-06-05): Tmin hoy = 0.0, último día        -> sin día siguiente, debe excluirse
    fechas = pd.date_range("2024-06-01", periods=5, freq="D")
    df_sint = pd.DataFrame({
        "FECHA": fechas.strftime("%d/%m/%Y"),
        "TEMPERATURA MÁXIMA (°C)": ["20.0", "19.0", "18.5", "S/D", "17.5"],
        "TEMPERATURA MÍNIMA (°C)": ["3.0", "-1.0", "1.5", "S/D", "0.0"],
        "HUMEDAD RELATIVA (%)": ["70.0", "68.0", "72.0", "75.0", "65.0"],
        "PRECIPITACIÓN (mm/día)": ["0.0", "0.0", "1.2", "S/D", "0.0"],
    })
    csv_path = tmp_path / "senamhi_etiqueta_test.csv"
    df_sint.to_csv(csv_path, index=False, encoding="utf-8-sig")
    contenido_antes = csv_path.read_text(encoding="utf-8-sig")

    train_df, test_df, cols_features = cargar_y_preparar_datos(
        csv_path,
        fecha_fin_entrenamiento="2024-06-03",
    )

    # 1. El archivo CSV original en disco no debe haberse modificado
    assert csv_path.read_text(encoding="utf-8-sig") == contenido_antes

    # 2. En train (hasta 2024-06-03) solo quedan días 1 y 2 (día 3 tenía mañana = S/D)
    assert len(train_df) == 2
    assert list(train_df["helada_noche_siguiente"]) == [1, 0]

    # 3. En test (después de 2024-06-03) solo queda día 4 (día 5 no tiene D+1)
    assert len(test_df) == 1
    assert list(test_df["helada_noche_siguiente"]) == [1]

    # 4. Las features imputadas en test no deben contener NaN pese a tener 'S/D' el día 4
    assert not np.isnan(test_df[cols_features].to_numpy(dtype=float)).any()