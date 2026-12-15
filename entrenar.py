"""Corre todo el entrenamiento y deja los modelos y fichas en modelos/.

Uso (desde la carpeta del proyecto):
    python entrenar.py

Orden:
  1. Carga y limpia los datos; arma la etiqueta del día siguiente.
  2. Parte por fechas (entrenamiento, validación, prueba) y ajusta el
     escalador solo con entrenamiento.
  3. Entrena línea base trivial, línea base simple y dos redes (red_v1, red_v2).
  4. Elige el umbral de cada modelo y la red ganadora SOLO con validación.
  5. Evalúa en prueba UNA sola vez, guarda fichas JSON y promueve la red.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np

from src import datos, evaluacion, modelo

CARPETA = Path("modelos")
SEMILLA_FINAL = 42
SEMILLAS_VARIABILIDAD = [42, 1, 2, 3, 4]


def _notas(nombre: str, ganadora: str, variabilidad: dict) -> str:
    """Texto corto para la ficha: si fue la promovida y su variabilidad."""
    texto = "PROMOVIDA. " if nombre == ganadora else ""
    if nombre in variabilidad:
        v = variabilidad[nombre]
        texto += (f"F2 en validación con {len(v['semillas'])} semillas: media {v['f2_validacion_media']}, "
                  f"desviación {v['f2_validacion_desviacion']}.")
    return texto


def main() -> None:
    CARPETA.mkdir(exist_ok=True)

    # 1 y 2. Datos
    serie = datos.cargar_serie_diaria()
    dataset = datos.construir_dataset(serie)
    train, val, test = datos.partir_por_fechas(dataset)
    resumen_datos = datos.resumen_particiones(train, val, test)
    resumen_datos["dias_en_archivo"] = int(len(serie))
    resumen_datos["dias_usables"] = int(len(dataset))
    resumen_datos["archivo"] = str(datos.RUTA_DATOS)
    print("Particiones:")
    for nombre, info in resumen_datos.items():
        if isinstance(info, dict):
            print(f"  {nombre}: {info}")

    escalador = datos.ajustar_escalador(train, CARPETA / "escalador.joblib")
    X_train, X_val, X_test = (datos.matriz_features(p, escalador) for p in (train, val, test))
    y_train, y_val, y_test = (p[datos.ETIQUETA].to_numpy() for p in (train, val, test))

    # 3. Modelos
    modelos: dict[str, object] = {
        "linea_base_trivial": modelo.LineaBaseTrivial().fit(X_train, y_train),
        "linea_base_simple": modelo.LineaBaseSimple(SEMILLA_FINAL).fit(X_train, y_train),
    }
    variabilidad: dict[str, dict] = {}
    for nombre in ("red_v1", "red_v2"):
        f2_por_semilla = []
        for semilla in SEMILLAS_VARIABILIDAD:
            red = modelo.entrenar_red(nombre, X_train, y_train, X_val, y_val, semilla)
            prob = modelo.probabilidad_helada(red, X_val)
            umbral = evaluacion.elegir_umbral_en_validacion(y_val, prob)
            f2_por_semilla.append(evaluacion.calcular_metricas(y_val, prob, umbral)["f2_helada"])
            if semilla == SEMILLA_FINAL:
                modelos[nombre] = red
        variabilidad[nombre] = {
            "semillas": SEMILLAS_VARIABILIDAD,
            "f2_validacion_por_semilla": [round(v, 4) for v in f2_por_semilla],
            "f2_validacion_media": round(float(np.mean(f2_por_semilla)), 4),
            "f2_validacion_desviacion": round(float(np.std(f2_por_semilla)), 4),
        }
        print(f"{nombre}: F2 validación por semilla = {variabilidad[nombre]['f2_validacion_por_semilla']}")

    # 4. Umbral por modelo y elección de la red ganadora, solo con validación
    prob_val = {n: modelo.probabilidad_helada(m, X_val) for n, m in modelos.items()}
    umbrales = {
        n: (0.5 if n == "linea_base_trivial" else evaluacion.elegir_umbral_en_validacion(y_val, p))
        for n, p in prob_val.items()
    }
    metricas_val = {n: evaluacion.calcular_metricas(y_val, prob_val[n], umbrales[n]) for n in modelos}

    ganadora = max(("red_v1", "red_v2"), key=lambda n: (metricas_val[n]["f2_helada"], n == "red_v1"))
    razon = (
        f"{ganadora} tuvo el mayor F2 de heladas en validación entre las redes "
        f"(red_v1={metricas_val['red_v1']['f2_helada']:.3f}, red_v2={metricas_val['red_v2']['f2_helada']:.3f}); "
        "se promueve una red porque el proyecto exige una red neuronal consumida por la API."
    )

    # 5. Prueba: se evalúa UNA sola vez, ya con todo decidido
    prob_test = {n: modelo.probabilidad_helada(m, X_test) for n, m in modelos.items()}
    metricas_test = {n: evaluacion.calcular_metricas(y_test, prob_test[n], umbrales[n]) for n in modelos}

    # Guardar redes y fichas
    parametros = {
        "red_v1": {"arquitectura": "8-4-1 (relu, sigmoide)", **modelo.PARAMETROS_ENTRENAMIENTO},
        "red_v2": {"arquitectura": "16-8-1, dropout 0.2, L2 1e-3", **modelo.PARAMETROS_ENTRENAMIENTO},
        "linea_base_simple": {"modelo": "regresion logistica, class_weight=balanced"},
        "linea_base_trivial": {"modelo": "siempre 'no habra helada'"},
    }
    for nombre, red in modelos.items():
        archivos = {}
        if nombre.startswith("red_"):
            red.save(CARPETA / f"{nombre}.keras")
            archivos["modelo"] = f"modelos/{nombre}.keras"
            archivos["escalador"] = "modelos/escalador.joblib"
        evaluacion.guardar_ficha_version(
            nombre,
            CARPETA,
            parametros={**parametros[nombre], "semilla": SEMILLA_FINAL, "features": datos.FEATURES},
            datos=resumen_datos,
            metricas_validacion=metricas_val[nombre],
            metricas_prueba=metricas_test[nombre],
            archivos=archivos,
            notas=_notas(nombre, ganadora, variabilidad),
        )

    evaluacion.promover_version(CARPETA, ganadora, umbrales[ganadora], datos.FEATURES, razon)

    # Conclusión honesta: ¿la red mejora a la línea base?
    f2_red = metricas_test[ganadora]["f2_helada"]
    f2_base = metricas_test["linea_base_simple"]["f2_helada"]
    diferencia = f2_red - f2_base
    ruido = variabilidad[ganadora]["f2_validacion_desviacion"]
    margen = max(2 * ruido, 0.02)  # diferencia mínima para decir que una es mejor
    if diferencia > margen:
        veredicto = "la red supera a la línea base simple por más que el margen de ruido"
    elif diferencia < -margen:
        veredicto = "la red es peor que la línea base simple por más que el margen de ruido"
    else:
        veredicto = "la diferencia con la línea base simple es menor que el margen de ruido (el mayor entre 0.02 y dos veces la desviación entre semillas): no se puede afirmar que la red sea mejor"
    conclusion = (
        f"En prueba, F2 de heladas: {ganadora}={f2_red:.3f} vs linea_base_simple={f2_base:.3f} "
        f"(diferencia {diferencia:+.3f}; desviación entre semillas en validación {ruido:.3f}): {veredicto}."
    )
    (CARPETA / "resumen_entrenamiento.json").write_text(
        json.dumps(
            {
                "datos": resumen_datos,
                "version_promovida": ganadora,
                "umbral_promovido": umbrales[ganadora],
                "umbrales": umbrales,
                "variabilidad_validacion": variabilidad,
                "conclusion": conclusion,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    with open(CARPETA / "metricas.csv", "w", newline="", encoding="utf-8") as f:
        escritor = csv.writer(f)
        columnas = list(metricas_val[ganadora].keys())
        escritor.writerow(["modelo", "particion"] + columnas)
        for particion, metricas in (("validacion", metricas_val), ("prueba", metricas_test)):
            for nombre in modelos:
                fila = metricas[nombre]
                escritor.writerow([nombre, particion] + [round(fila[c], 4) if isinstance(fila[c], float) else fila[c] for c in columnas])

    print("\nRed promovida:", ganadora, "| umbral:", umbrales[ganadora])
    print(conclusion)
    print("Listo. Resultados en modelos/ (metricas.csv, fichas/, promovido.json).")


if __name__ == "__main__":
    main()
