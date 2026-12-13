# Fuente de Datos — Estación Huayao (SENAMHI)

## 1. Identificación de la fuente
* **Entidad pública:** Servicio Nacional de Meteorología e Hidrología del Perú (SENAMHI)
* **Carácter de los datos:** Datos meteorológicos de acceso público
* **Estación meteorológica:** Huayao — Código `000635` (Valle del Mantaro, Junín, Perú)
* **Portal / URL de origen:** `https://observatorio.senamhi.gob.pe/investigadores/datos`
* **Fecha de consulta / descarga:** `12/12/2026`
* **Archivos crudos descargados en `datos/`:**
  * `datos/datos-000635-202012-202211.csv` (`01/12/2020` – `30/11/2022`)
  * `datos/datos-000635-202212-202411.csv` (`01/12/2022` – `30/11/2024`)
  * `datos/datos-000635-202412-202611.csv` (`01/12/2024` – `29/11/2026`)
* **Archivo unificado generado:** `datos/senamhi_huayao_2020_2026_unido.csv`

## 2. Cobertura temporal y variables
* **Rango de fechas consolidado:** `01/12/2020` al `29/11/2026` (6 años / 6 temporadas de heladas)
* **Motivo de la ampliación:** Por acuerdo del equipo técnico, se amplió la ventana original (`2024–2026`, que contaba con solo 2 inviernos y 53 eventos de helada) hacia diciembre de 2020 para disponer de mayor historial climático y mejor representación de temporadas de heladas.
* **Granularidad:** Diaria
* **Columnas del conjunto de datos:**
  * `FECHA`: Fecha del registro meteorológico (`DD/MM/YYYY`)
  * `TEMPERATURA MÁXIMA (°C)`: Temperatura máxima diaria (°C)
  * `TEMPERATURA MÍNIMA (°C)`: Temperatura mínima diaria (°C)
  * `HUMEDAD RELATIVA (%)`: Humedad relativa (%)
  * `PRECIPITACIÓN (mm/día)`: Precipitación acumulada diaria (mm/día)

## 3. Notas de integridad y preprocesamiento previo
* **Unificación de archivos:** Los tres archivos CSV descargados por tramos bianuales desde SENAMHI se concatenaron cronológicamente sin alterar los valores originales (`S/D` conservado en el archivo unificado crudo).
* **Resumen de calidad y eventos detectados (2020–2026):**
  * Total de filas consolidadas: `2188`
  * Registros con `S/D` (Sin Dato) en temperatura mínima: `101`
  * Días con helada (`TEMPERATURA MÍNIMA <= 0 °C`): `2087`
  * Temperatura mínima más baja registrada: `-6.0 °C`
  * Las reglas de imputación/filtrado y la construcción de la variable objetivo ("helada la noche siguiente" sin fuga de información) se implementan en `src/datos.py`.

## 4. Cita sugerida para el informe
> Servicio Nacional de Meteorología e Hidrología del Perú (SENAMHI). *Datos meteorológicos diarios de la estación Huayao, código 000635 (01/12/2020 – 29/11/2026)* datos públicos. Consultado el `12/12/2026` en `https://observatorio.senamhi.gob.pe/investigadores/datos`.
