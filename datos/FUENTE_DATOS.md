# Fuente de Datos — Estación Huayao (SENAMHI)

## 1. Identificación de la fuente
* **Entidad pública:** Servicio Nacional de Meteorología e Hidrología del Perú (SENAMHI)
* **Carácter de los datos:** Datos meteorológicos de acceso público
* **Estación meteorológica:** Huayao (Valle del Mantaro, Junín, Perú)
* **Portal / URL de origen:** `https://observatorio.senamhi.gob.pe/investigadores/datos`
* **Fecha de consulta / descarga:** `12/12/26`
* **Archivo guardado en el repositorio:** `datos/datos-000635-202412-202611.csv`

## 2. Cobertura temporal y variables
* **Rango de fechas:** `01/12/2024` al `29/11/2026`
* **Granularidad:** Diaria
* **Columnas del conjunto de datos:**
  * `fecha`: Fecha del registro meteorológico (`YYYY-MM-DD` o formato original)
  * `temperatura_maxima`: Temperatura máxima diaria (°C)
  * `temperatura_minima`: Temperatura mínima diaria (°C)
  * `humedad_relativa`: Humedad relativa (%)
  * `precipitacion`: Precipitación acumulada diaria (mm/día)

## 3. Notas de integridad y preprocesamiento previo
* **Estado del archivo crudo:** `Descargado en .excel y transformado a .csv`
* **Observaciones iniciales:** `[Anotar aquí el total de días registrados, cuántos días presentan helada (temperatura mínima <= 0 °C) y si se detectaron datos faltantes o fechas saltadas; las reglas de limpieza se implementan en src/datos.py]`

## 4. Cita sugerida para el informe
> Servicio Nacional de Meteorología e Hidrología del Perú (SENAMHI). *Datos meteorológicos diarios de la estación Huayao (01/12/2024 – 29/11/2026)* [Conjunto de datos públicos]. Consultado el `12/12/26` en `https://observatorio.senamhi.gob.pe/investigadores/datos``.