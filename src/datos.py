"""Carga, limpieza, etiqueta y partición de los datos de SENAMHI (Huayao).

Problema: dado lo medido durante el día D (temperaturas, humedad, lluvia),
predecir si la noche siguiente (día D+1) habrá helada (temperatura mínima
de D+1 menor o igual a 0 °C).

Reglas contra la fuga de información:
  * Las variables de entrada son solo del día D (y el mes). Nunca se usa
    nada del día D+1 como entrada.
  * La etiqueta se calcula sobre un calendario diario completo, así que
    "D+1" es realmente el día siguiente (no la siguiente fila del archivo).
  * Los datos "S/D" (sin dato) no se inventan: esas filas se excluyen.
  * La partición es por fechas (entrenamiento < validación < prueba).
  * El escalador se ajusta solo con entrenamiento.
Este módulo no ejecuta nada al importarse.
"""
from __future__ import annotations

from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler

RUTA_DATOS = Path("datos/senamhi_huayao_2020_2026_unido.csv")
RUTA_ESCALADOR = Path("modelos/escalador.joblib")

# Corte de las particiones (último día de cada tramo, inclusive).
FIN_ENTRENAMIENTO = "2023-11-30"  # inviernos 2021, 2022 y 2023
FIN_VALIDACION = "2024-11-30"     # invierno 2024; el resto es prueba (2025 y 2026)

UMBRAL_HELADA_C = 0.0  # helada = temperatura mínima <= 0 °C

COLUMNAS_CSV = {
    "FECHA": "fecha",
    "TEMPERATURA MÁXIMA (°C)": "temp_max",
    "TEMPERATURA MÍNIMA (°C)": "temp_min",
    "HUMEDAD RELATIVA (%)": "humedad",
    "PRECIPITACIÓN (mm/día)": "precipitacion",
}
VARIABLES_MEDIDAS = ["temp_max", "temp_min", "humedad", "precipitacion"]
FEATURES = VARIABLES_MEDIDAS + ["mes_sin", "mes_cos"]
ETIQUETA = "helada_noche_siguiente"


def cargar_serie_diaria(ruta: Path = RUTA_DATOS) -> pd.DataFrame:
    """Lee el CSV de SENAMHI y devuelve una tabla con un día por fila.

    Los valores "S/D" o vacíos pasan a NaN. Se reindexa a un calendario diario
    completo: si falta un día en el archivo, aparece como fila con NaN.
    """
    df = pd.read_csv(ruta, encoding="utf-8-sig", dtype=str)
    df.columns = [str(c).strip() for c in df.columns]
    df = df.rename(columns=COLUMNAS_CSV)

    df["fecha"] = pd.to_datetime(df["fecha"].str.strip(), format="%d/%m/%Y", errors="coerce")
    df = df.dropna(subset=["fecha"]).drop_duplicates(subset=["fecha"], keep="first")

    for col in VARIABLES_MEDIDAS:
        texto = df[col].astype(str).str.strip().str.upper().replace({"S/D": "", "SD": "", "NAN": ""})
        df[col] = pd.to_numeric(texto, errors="coerce")

    df = df.set_index("fecha").sort_index()
    calendario = pd.date_range(df.index.min(), df.index.max(), freq="D", name="fecha")
    return df[VARIABLES_MEDIDAS].reindex(calendario)


def calcular_features_mes(mes: pd.Series | np.ndarray | int) -> tuple[np.ndarray, np.ndarray]:
    """Codifica el mes de forma cíclica (diciembre queda cerca de enero)."""
    angulo = 2.0 * np.pi * (np.asarray(mes, dtype=float) - 1.0) / 12.0
    return np.sin(angulo), np.cos(angulo)


def construir_dataset(serie: pd.DataFrame) -> pd.DataFrame:
    """Agrega features y etiqueta; deja solo filas completas (sin inventar datos)."""
    df = serie.copy()
    mes_sin, mes_cos = calcular_features_mes(df.index.month)
    df["mes_sin"], df["mes_cos"] = mes_sin, mes_cos

    # Etiqueta: ¿la temperatura mínima del día SIGUIENTE es <= 0 °C?
    # Con el calendario completo, shift(-1) es exactamente el día D+1.
    tmin_siguiente = df["temp_min"].shift(-1)
    df[ETIQUETA] = np.where(tmin_siguiente.isna(), np.nan, (tmin_siguiente <= UMBRAL_HELADA_C).astype(float))

    completo = df[FEATURES + [ETIQUETA]].notna().all(axis=1)
    df = df.loc[completo].copy()
    df[ETIQUETA] = df[ETIQUETA].astype(int)
    return df


def partir_por_fechas(
    dataset: pd.DataFrame,
    fin_entrenamiento: str = FIN_ENTRENAMIENTO,
    fin_validacion: str = FIN_VALIDACION,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Parte en entrenamiento, validación y prueba, en orden cronológico."""
    f1, f2 = pd.Timestamp(fin_entrenamiento), pd.Timestamp(fin_validacion)
    if not f1 < f2:
        raise ValueError("fin_entrenamiento debe ser anterior a fin_validacion")
    train = dataset.loc[dataset.index <= f1]
    val = dataset.loc[(dataset.index > f1) & (dataset.index <= f2)]
    test = dataset.loc[dataset.index > f2]
    return train, val, test


def ajustar_escalador(train: pd.DataFrame, ruta: Path | None = RUTA_ESCALADOR) -> StandardScaler:
    """Ajusta el escalador SOLO con entrenamiento y lo guarda (si hay ruta)."""
    escalador = StandardScaler().fit(train[FEATURES].to_numpy(dtype=float))
    if ruta is not None:
        ruta = Path(ruta)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(escalador, ruta)
    return escalador


def matriz_features(df: pd.DataFrame, escalador: StandardScaler) -> np.ndarray:
    """Devuelve las features escaladas de una tabla ya construida."""
    return escalador.transform(df[FEATURES].to_numpy(dtype=float))


def fila_features(temp_max: float, temp_min: float, humedad: float, precipitacion: float, mes: int) -> np.ndarray:
    """Arma UNA fila de entrada igual a la del entrenamiento (la usa la API)."""
    mes_sin, mes_cos = calcular_features_mes(mes)
    return np.array([[temp_max, temp_min, humedad, precipitacion, float(mes_sin), float(mes_cos)]], dtype=float)


def resumen_particiones(train: pd.DataFrame, val: pd.DataFrame, test: pd.DataFrame) -> dict:
    """Cuenta filas y heladas por partición (para la ficha y el informe)."""
    resumen = {}
    for nombre, parte in (("entrenamiento", train), ("validacion", val), ("prueba", test)):
        resumen[nombre] = {
            "filas": int(len(parte)),
            "heladas": int(parte[ETIQUETA].sum()),
            "desde": str(parte.index.min().date()) if len(parte) else None,
            "hasta": str(parte.index.max().date()) if len(parte) else None,
        }
    return resumen
