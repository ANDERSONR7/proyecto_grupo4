"""Pruebas de datos: etiqueta del día siguiente, S/D, calendario y ausencia de fuga."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src import datos


def _csv(tmp_path: Path, filas: list[tuple]) -> Path:
    """Crea un CSV con el formato de SENAMHI: (fecha, tmax, tmin, hum, prec)."""
    df = pd.DataFrame(filas, columns=list(datos.COLUMNAS_CSV.keys()))
    ruta = tmp_path / "senamhi.csv"
    df.to_csv(ruta, index=False, encoding="utf-8-sig")
    return ruta


def _serie_sintetica(n: int = 12) -> pd.DataFrame:
    fechas = pd.date_range("2024-06-01", periods=n, freq="D", name="fecha")
    rng = np.random.default_rng(0)
    return pd.DataFrame(
        {
            "temp_max": 18 + rng.normal(0, 1, n),
            "temp_min": rng.normal(1, 3, n),
            "humedad": 60 + rng.normal(0, 5, n),
            "precipitacion": np.zeros(n),
        },
        index=fechas,
    )


def test_etiqueta_usa_la_temperatura_minima_del_dia_siguiente(tmp_path):
    ruta = _csv(
        tmp_path,
        [
            ("01/06/2024", "20.0", "3.0", "70", "0.0"),   # mañana -1.0  -> 1
            ("02/06/2024", "19.0", "-1.0", "68", "0.0"),  # mañana 1.5   -> 0
            ("03/06/2024", "18.5", "1.5", "72", "1.2"),   # mañana 0.0   -> 1 (0 cuenta como helada)
            ("04/06/2024", "17.5", "0.0", "65", "0.0"),   # último día: sin D+1
        ],
    )
    ds = datos.construir_dataset(datos.cargar_serie_diaria(ruta))
    assert list(ds[datos.ETIQUETA]) == [1, 0, 1]
    assert pd.Timestamp("2024-06-04") not in ds.index


def test_sd_no_se_inventa_y_la_fila_se_excluye(tmp_path):
    ruta = _csv(
        tmp_path,
        [
            ("01/06/2024", "20.0", "3.0", "70", "0.0"),
            ("02/06/2024", "19.0", "S/D", "68", "0.0"),   # mañana de D=01 es S/D -> D=01 sin etiqueta
            ("03/06/2024", "18.5", "1.5", "S/D", "1.2"),  # humedad S/D -> sin features
            ("04/06/2024", "17.5", "-2.0", "65", "0.0"),
            ("05/06/2024", "17.0", "1.0", "60", "0.0"),
        ],
    )
    ds = datos.construir_dataset(datos.cargar_serie_diaria(ruta))
    # Se excluyen: D=01 (su D+1 es S/D), D=02 (Tmin S/D hoy), D=03 (humedad S/D) y D=05 (último día).
    # Solo queda D=04, con D+1 = 1.0 °C -> sin helada.
    assert list(ds.index.strftime("%d")) == ["04"]
    assert list(ds[datos.ETIQUETA]) == [0]
    assert not ds[datos.FEATURES].isna().any().any()


def test_dia_faltante_en_el_archivo_no_desplaza_la_etiqueta(tmp_path):
    # Falta el 02/06: el "día siguiente" de D=01 NO es la fila del 03/06.
    ruta = _csv(
        tmp_path,
        [
            ("01/06/2024", "20.0", "3.0", "70", "0.0"),
            ("03/06/2024", "18.5", "-5.0", "72", "0.0"),
            ("04/06/2024", "17.5", "2.0", "65", "0.0"),
        ],
    )
    serie = datos.cargar_serie_diaria(ruta)
    assert len(serie) == 4  # calendario completo
    ds = datos.construir_dataset(serie)
    assert pd.Timestamp("2024-06-01") not in ds.index  # su D+1 no existe: no se inventa
    assert ds.loc["2024-06-03", datos.ETIQUETA] == 0   # mañana 04/06 = 2.0 °C


def test_las_features_del_dia_D_no_dependen_de_lo_que_pasa_en_D_mas_1():
    serie = _serie_sintetica()
    alterada = serie.copy()
    alterada.loc[serie.index[6], ["temp_max", "temp_min", "humedad", "precipitacion"]] = [30.0, -15.0, 20.0, 99.0]
    a, b = datos.construir_dataset(serie), datos.construir_dataset(alterada)
    dia = serie.index[5]  # su día siguiente (índice 6) fue alterado
    assert np.allclose(a.loc[dia, datos.FEATURES].to_numpy(float), b.loc[dia, datos.FEATURES].to_numpy(float))


def test_particion_por_fechas_sin_cruce_y_en_orden():
    ds = datos.construir_dataset(_serie_sintetica(30))
    train, val, test = datos.partir_por_fechas(ds, "2024-06-12", "2024-06-20")
    assert train.index.max() < val.index.min() <= val.index.max() < test.index.min()
    assert len(train) + len(val) + len(test) == len(ds)


def test_particion_rechaza_cortes_desordenados():
    ds = datos.construir_dataset(_serie_sintetica(30))
    with pytest.raises(ValueError):
        datos.partir_por_fechas(ds, "2024-06-20", "2024-06-12")


def test_escalador_se_ajusta_solo_con_entrenamiento(tmp_path):
    ds = datos.construir_dataset(_serie_sintetica(30))
    train, val, test = datos.partir_por_fechas(ds, "2024-06-12", "2024-06-20")
    esc = datos.ajustar_escalador(train, tmp_path / "esc.joblib")
    assert (tmp_path / "esc.joblib").exists()
    assert np.allclose(esc.mean_, train[datos.FEATURES].to_numpy(float).mean(axis=0))
    assert not np.allclose(esc.mean_, ds[datos.FEATURES].to_numpy(float).mean(axis=0))


def test_fila_de_la_api_coincide_con_la_del_entrenamiento():
    serie = _serie_sintetica()
    ds = datos.construir_dataset(serie)
    dia = ds.index[3]
    fila = ds.loc[[dia], datos.FEATURES].to_numpy(float)
    r = ds.loc[dia]
    api = datos.fila_features(r["temp_max"], r["temp_min"], r["humedad"], r["precipitacion"], dia.month)
    assert np.allclose(fila, api)


def test_con_los_datos_reales_no_hay_cruce_entre_particiones():
    ruta = Path(__file__).resolve().parent.parent / "datos" / "senamhi_huayao_2020_2026_unido.csv"
    if not ruta.exists():
        pytest.skip("No está el archivo de datos")
    ds = datos.construir_dataset(datos.cargar_serie_diaria(ruta))
    train, val, test = datos.partir_por_fechas(ds)
    assert train.index.max() < val.index.min() and val.index.max() < test.index.min()
    for parte in (train, val, test):
        assert parte[datos.ETIQUETA].sum() > 0  # cada partición tiene heladas
