from pathlib import Path

import numpy as np
import pandas as pd
RUTA_ARCHIVO = Path("datos/senamhi_huayao_2020_2026_unido.csv")


def limpiar_texto_celda(val) -> str:
    if pd.isna(val):
        return ""
    return str(val).strip()


def serie_a_numerica(s: pd.Series) -> pd.Series:
    limpia = s.map(limpiar_texto_celda).replace(
        {"": pd.NA, "S/D": pd.NA, "s/d": pd.NA, "SD": pd.NA, "sd": pd.NA}
    )
    return pd.to_numeric(limpia, errors="coerce")


df = pd.read_csv(RUTA_ARCHIVO, encoding="utf-8-sig")
df.columns = [str(c).strip() for c in df.columns]

col_fecha = df.columns[0]
col_tmax = next((c for c in df.columns if "MÁX" in c.upper() or "MAX" in c.upper()), None)
col_tmin = next((c for c in df.columns if "MÍN" in c.upper() or "MIN" in c.upper()), None)
col_hum = next((c for c in df.columns if "HUMEDAD" in c.upper()), None)
col_prec = next((c for c in df.columns if "PRECIP" in c.upper()), None)

print("=== 1. RESUMEN GENERAL ===")
print(f"Total de filas: {len(df)}")
print(f"Columnas: {list(df.columns)}")

# Revisión de fechas
fechas = pd.to_datetime(df[col_fecha], format="%d/%m/%Y", errors="coerce")
print(f"Fechas inválidas / no parseadas: {int(fechas.isna().sum())}")
print(f"Fechas duplicadas: {int(fechas.duplicated().sum())}")

fechas_ok = fechas.dropna().sort_values()
rango_esperado = pd.date_range(fechas_ok.min(), fechas_ok.max(), freq="D")
faltantes_dias = rango_esperado.difference(fechas_ok)
print(f"Rango: {fechas_ok.min().date()} -> {fechas_ok.max().date()}")
print(f"Días esperados en calendario: {len(rango_esperado)} | Faltantes en calendario: {len(faltantes_dias)}")
if len(faltantes_dias) > 0:
    print("Ejemplos de fechas faltantes:", [d.strftime("%d/%m/%Y") for d in faltantes_dias[:15]])

# Revisión de faltantes (vacíos / espacios / S/D) por columna
print("\n=== 2. DATOS FALTANTES (VACÍOS / ESPACIOS / S/D) ===")
df_str = df.apply(lambda col: col.map(limpiar_texto_celda))
es_vacio = df_str.eq("")
es_sd = df_str.apply(lambda col: col.str.upper().eq("S/D"))

for col in df.columns:
    n_vac = int(es_vacio[col].sum())
    n_sd = int(es_sd[col].sum())
    n_tot = int((es_vacio[col] | es_sd[col]).sum())
    pct = (n_tot / len(df)) * 100 if len(df) > 0 else 0.0
    print(f"  - {col}: {n_tot} faltantes ({pct:.1f}%) [vacíos/espacios: {n_vac}, S/D: {n_sd}]")

filas_con_faltantes = int((es_vacio | es_sd).any(axis=1).sum())
print(f"Filas con al menos un faltante: {filas_con_faltantes} de {len(df)}")

# Conversión numérica y revisión de anomalías físicas
tmax_num = serie_a_numerica(df[col_tmax]) if col_tmax else pd.Series(dtype="float64")
tmin_num = serie_a_numerica(df[col_tmin]) if col_tmin else pd.Series(dtype="float64")
hum_num = serie_a_numerica(df[col_hum]) if col_hum else pd.Series(dtype="float64")
prec_num = serie_a_numerica(df[col_prec]) if col_prec else pd.Series(dtype="float64")

if col_tmax and col_tmin:
    incongruentes = df[tmin_num > tmax_num]
    print(f"Filas con temp. mínima > temp. máxima: {len(incongruentes)}")
    if len(incongruentes) > 0:
        print(incongruentes[[col_fecha, col_tmax, col_tmin]].head(10).to_string(index=False))

# Conteo de heladas (temperatura mínima <= 0 °C)
print("\n=== 3. HELADAS (TEMPERATURA MÍNIMA <= 0 °C) ===")
if col_tmin:
    helada_mask = tmin_num <= 0
    total_heladas = int(helada_mask.sum())
    validos_tmin = int(tmin_num.notna().sum())
    pct_sobre_validos = (total_heladas / validos_tmin) * 100 if validos_tmin > 0 else 0.0

    print(f"Días con temp. mínima válida: {validos_tmin} | Sin dato: {int(tmin_num.isna().sum())}")
    print(f"Total días con helada (<= 0 °C): {total_heladas} ({pct_sobre_validos:.1f}% de días válidos)")
    print(f"Temp. mínima más baja: {tmin_num.min()} °C")
    print(f"Temp. mínima promedio (días válidos): {tmin_num.mean():.2f} °C")

    # Desglose por año
    df_analis = pd.DataFrame({
        "anio": fechas.dt.year,
        "mes": fechas.dt.month,
        "tmin_valida": tmin_num.notna(),
        "helada": helada_mask.fillna(False),
    })

    resumen_anual = (
        df_analis.groupby("anio", dropna=True)
        .agg(
            filas=("tmin_valida", "count"),
            tmin_validas=("tmin_valida", "sum"),
            heladas=("helada", "sum"),
        )
        .reset_index()
    )
    print("\nHeladas por año:")
    print(resumen_anual.to_string(index=False))

    # Top meses con más heladas
    resumen_mes = (
        df_analis.groupby("mes", dropna=True)["helada"]
        .sum()
        .reset_index()
        .sort_values("helada", ascending=False)
    )
    print("\nHeladas por mes (ordenado de mayor a menor):")
    print(resumen_mes.to_string(index=False))
RUTA_ARCHIVO = Path("datos/senamhi_huayao_2020_2026_unido.csv")


def limpiar_texto_celda(val) -> str:
    if pd.isna(val):
        return ""
    return str(val).strip()


def serie_a_numerica(s: pd.Series) -> pd.Series:
    limpia = s.map(limpiar_texto_celda).replace(
        {"": pd.NA, "S/D": pd.NA, "s/d": pd.NA, "SD": pd.NA, "sd": pd.NA}
    )
    return pd.to_numeric(limpia, errors="coerce")


df = pd.read_csv(RUTA_ARCHIVO, encoding="utf-8-sig")
df.columns = [str(c).strip() for c in df.columns]

col_fecha = df.columns[0]
col_tmax = next((c for c in df.columns if "MÁX" in c.upper() or "MAX" in c.upper()), None)
col_tmin = next((c for c in df.columns if "MÍN" in c.upper() or "MIN" in c.upper()), None)
col_hum = next((c for c in df.columns if "HUMEDAD" in c.upper()), None)
col_prec = next((c for c in df.columns if "PRECIP" in c.upper()), None)

print("=== 1. RESUMEN GENERAL ===")
print(f"Total de filas: {len(df)}")
print(f"Columnas: {list(df.columns)}")

# Revisión de fechas
fechas = pd.to_datetime(df[col_fecha], format="%d/%m/%Y", errors="coerce")
print(f"Fechas inválidas / no parseadas: {int(fechas.isna().sum())}")
print(f"Fechas duplicadas: {int(fechas.duplicated().sum())}")

fechas_ok = fechas.dropna().sort_values()
rango_esperado = pd.date_range(fechas_ok.min(), fechas_ok.max(), freq="D")
faltantes_dias = rango_esperado.difference(fechas_ok)
print(f"Rango: {fechas_ok.min().date()} -> {fechas_ok.max().date()}")
print(f"Días esperados en calendario: {len(rango_esperado)} | Faltantes en calendario: {len(faltantes_dias)}")
if len(faltantes_dias) > 0:
    print("Ejemplos de fechas faltantes:", [d.strftime("%d/%m/%Y") for d in faltantes_dias[:15]])

# Revisión de faltantes (vacíos / espacios / S/D) por columna
print("\n=== 2. DATOS FALTANTES (VACÍOS / ESPACIOS / S/D) ===")
df_str = df.apply(lambda col: col.map(limpiar_texto_celda))
es_vacio = df_str.eq("")
es_sd = df_str.apply(lambda col: col.str.upper().eq("S/D"))

for col in df.columns:
    n_vac = int(es_vacio[col].sum())
    n_sd = int(es_sd[col].sum())
    n_tot = int((es_vacio[col] | es_sd[col]).sum())
    pct = (n_tot / len(df)) * 100 if len(df) > 0 else 0.0
    print(f"  - {col}: {n_tot} faltantes ({pct:.1f}%) [vacíos/espacios: {n_vac}, S/D: {n_sd}]")

filas_con_faltantes = int((es_vacio | es_sd).any(axis=1).sum())
print(f"Filas con al menos un faltante: {filas_con_faltantes} de {len(df)}")

# Conversión numérica y revisión de anomalías físicas
tmax_num = serie_a_numerica(df[col_tmax]) if col_tmax else pd.Series(dtype="float64")
tmin_num = serie_a_numerica(df[col_tmin]) if col_tmin else pd.Series(dtype="float64")
hum_num = serie_a_numerica(df[col_hum]) if col_hum else pd.Series(dtype="float64")
prec_num = serie_a_numerica(df[col_prec]) if col_prec else pd.Series(dtype="float64")

if col_tmax and col_tmin:
    incongruentes = df[tmin_num > tmax_num]
    print(f"Filas con temp. mínima > temp. máxima: {len(incongruentes)}")
    if len(incongruentes) > 0:
        print(incongruentes[[col_fecha, col_tmax, col_tmin]].head(10).to_string(index=False))

# Conteo de heladas (temperatura mínima <= 0 °C)
print("\n=== 3. HELADAS (TEMPERATURA MÍNIMA <= 0 °C) ===")
if col_tmin:
    helada_mask = tmin_num <= 0
    total_heladas = int(helada_mask.sum())
    validos_tmin = int(tmin_num.notna().sum())
    pct_sobre_validos = (total_heladas / validos_tmin) * 100 if validos_tmin > 0 else 0.0

    print(f"Días con temp. mínima válida: {validos_tmin} | Sin dato: {int(tmin_num.isna().sum())}")
    print(f"Total días con helada (<= 0 °C): {total_heladas} ({pct_sobre_validos:.1f}% de días válidos)")
    print(f"Temp. mínima más baja: {tmin_num.min()} °C")
    print(f"Temp. mínima promedio (días válidos): {tmin_num.mean():.2f} °C")

    # Desglose por año
    df_analis = pd.DataFrame({
        "anio": fechas.dt.year,
        "mes": fechas.dt.month,
        "tmin_valida": tmin_num.notna(),
        "helada": helada_mask.fillna(False),
    })

    resumen_anual = (
        df_analis.groupby("anio", dropna=True)
        .agg(
            filas=("tmin_valida", "count"),
            tmin_validas=("tmin_valida", "sum"),
            heladas=("helada", "sum"),
        )
        .reset_index()
    )
    print("\nHeladas por año:")
    print(resumen_anual.to_string(index=False))

    # Top meses con más heladas
    resumen_mes = (
        df_analis.groupby("mes", dropna=True)["helada"]
        .sum()
        .reset_index()
        .sort_values("helada", ascending=False)
    )
    print("\nHeladas por mes (ordenado de mayor a menor):")
    print(resumen_mes.to_string(index=False))