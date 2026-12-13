from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler

COLS_BASE = [
    "TEMPERATURA MÁXIMA (°C)",
    "TEMPERATURA MÍNIMA (°C)",
    "HUMEDAD RELATIVA (%)",
    "PRECIPITACIÓN (mm/día)",
]


def cargar_y_preparar_datos(
    ruta_csv: Path,
    fecha_fin_entrenamiento: str,
    limite_ffill: int = 2,
) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    """Prepara la serie sin fuga temporal y devuelve train_df, test_df y nombres de features."""
    df = pd.read_csv(ruta_csv, encoding="utf-8-sig")
    df.columns = [str(c).strip() for c in df.columns]

    df["fecha_dt"] = pd.to_datetime(df["FECHA"], format="%d/%m/%Y", errors="coerce")
    df = (
        df.dropna(subset=["fecha_dt"])
        .sort_values("fecha_dt")
        .drop_duplicates(subset=["fecha_dt"], keep="first")
        .reset_index(drop=True)
    )

    for col in COLS_BASE:
        s = (
            df[col]
            .astype(str)
            .str.strip()
            .replace({"": np.nan, "S/D": np.nan, "s/d": np.nan, "SD": np.nan, "sd": np.nan})
        )
        df[col] = pd.to_numeric(s, errors="coerce")

    # Etiqueta: helada (Tmin <= 0 °C) en la noche siguiente (día D+1)
    tmin_siguiente = df["TEMPERATURA MÍNIMA (°C)"].shift(-1)
    df["helada_noche_siguiente"] = np.where(
        tmin_siguiente.isna(),
        np.nan,
        (tmin_siguiente <= 0.0).astype(float),
    )

    corte = pd.Timestamp(fecha_fin_entrenamiento)
    mask_train_total = df["fecha_dt"] <= corte

    # Imputación causal: arrastre pasado limitado + mediana mensual solo de entrenamiento
    df["mes"] = df["fecha_dt"].dt.month
    cols_features = []
    for col in COLS_BASE:
        col_feat = f"{col}_imp"
        cols_features.append(col_feat)

        serie_imp = df[col].ffill(limit=limite_ffill)
        medianas_mes = serie_imp.loc[mask_train_total].groupby(df.loc[mask_train_total, "mes"]).median()
        mediana_global = serie_imp.loc[mask_train_total].median()

        faltan = serie_imp.isna()
        serie_imp.loc[faltan] = df.loc[faltan, "mes"].map(medianas_mes)
        serie_imp.loc[serie_imp.isna()] = mediana_global
        df[col_feat] = serie_imp

    # Solo filas con etiqueta conocida (sin inventar el día D+1)
    df_modelo = df.dropna(subset=["helada_noche_siguiente"]).copy()
    df_modelo["helada_noche_siguiente"] = df_modelo["helada_noche_siguiente"].astype(int)

    train_df = df_modelo[df_modelo["fecha_dt"] <= corte].copy().reset_index(drop=True)
    test_df = df_modelo[df_modelo["fecha_dt"] > corte].copy().reset_index(drop=True)
    return train_df, test_df, cols_features


def escalar_sin_fuga(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    cols_features: list[str],
    ruta_escalador: Path = Path("modelos/escalador.joblib"),
) -> tuple[np.ndarray, np.ndarray, StandardScaler]:
    """Ajusta StandardScaler únicamente en train_df y transforma train y test."""
    ruta_escalador.parent.mkdir(parents=True, exist_ok=True)
    scaler = StandardScaler()

    X_train_scaled = scaler.fit_transform(train_df[cols_features].to_numpy(dtype=float))
    X_test_scaled = scaler.transform(test_df[cols_features].to_numpy(dtype=float))

    joblib.dump(scaler, ruta_escalador)
    return X_train_scaled, X_test_scaled, scaler

train_df, test_df, cols_features = cargar_y_preparar_datos(
    Path("datos/senamhi_huayao_2020_2026_unido.csv"),
    fecha_fin_entrenamiento="2024-11-30",  # Ajusta según tu corte acordado
)
X_train, X_test, scaler = escalar_sin_fuga(train_df, test_df, cols_features)

print("Filas train:", len(train_df), "| Heladas en train:", int(train_df["helada_noche_siguiente"].sum()))
print("Filas test :", len(test_df), "| Heladas en test :", int(test_df["helada_noche_siguiente"].sum()))
print("¿Fechas separadas sin cruce?:", train_df["fecha_dt"].max() < test_df["fecha_dt"].min())
print("¿Sin NaN en etiquetas?:", not train_df["helada_noche_siguiente"].isna().any() and not test_df["helada_noche_siguiente"].isna().any())
print("¿Sin NaN en X_train / X_test?:", not np.isnan(X_train).any() and not np.isnan(X_test).any())
print("¿Existe escalador.joblib?:", Path("modelos/escalador.joblib").exists())
print("Media aprendida por el escalador (solo train):", np.round(scaler.mean_, 2))