# proyecto_grupo4 — Alerta de heladas en el Valle del Mantaro

Proyecto final de Tecnologías Emergentes (ISO46B), Facultad de Ingeniería de Sistemas, UNCP.

Un agricultor le escribe a un chatbot los datos del día; el chatbot consulta una **API**;
la API usa una **red neuronal** para estimar el riesgo de helada de la **noche siguiente**
y el chatbot se lo explica en palabras simples (ruta D de la consigna).

**Estado:** red neuronal, API y chatbot listos. Falta: elegir el modelo de lenguaje definitivo, la persona de contacto, las pruebas con 5 usuarios y el video (ver `docs/`).

## Problema
- **Predice:** si la noche siguiente (día D+1) tendrá helada, es decir, temperatura mínima ≤ 0 °C.
- **Momento de la predicción:** al final de la tarde del día D, con lo medido ese día.
- **Entradas:** temperatura máxima, temperatura mínima, humedad relativa, precipitación del día D, y el mes.
- **Error más costoso:** no avisar una helada que sí ocurre (falsa tranquilidad). Por eso la métrica principal es el **recall de heladas** y el umbral se elige con **F2** (da más peso al recall que a la precisión).

## Datos
SENAMHI, estación Huayao (código 000635), del 01/12/2020 al 29/11/2026. Ver `datos/FUENTE_DATOS.md`.
Días usables: 2034 (de 2190 días de calendario; los `S/D` no se rellenan).

| Partición | Periodo | Filas | Noches con helada |
|---|---|---|---|
| Entrenamiento | 2020-12-01 a 2023-11-30 | 1074 | 148 |
| Validación | 2023-12-01 a 2024-11-28 | 349 | 56 |
| Prueba | 2024-12-01 a 2026-11-28 | 611 | 51 |

La partición es por fechas (sin mezclar al azar) y el escalador se ajusta solo con entrenamiento.

## Resultados
Versión promovida: **red_v2** (umbral 0.58). Se eligió solo con validación.

**Validación**

| Modelo | Umbral | Recall heladas | Precisión | F2 | PR-AUC | Heladas detectadas / perdidas / falsas alarmas |
|---|---|---|---|---|---|---|
| linea_base_trivial | 0.5 | 0.00 | 0.00 | 0.00 | 0.16 | 0 / 56 / 0 |
| linea_base_simple | 0.59 | 0.93 | 0.61 | 0.84 | 0.84 | 52 / 4 / 33 |
| red_v1 | 0.6 | 0.89 | 0.62 | 0.82 | 0.83 | 50 / 6 / 31 |
| red_v2 | 0.58 | 0.95 | 0.62 | 0.86 | 0.85 | 53 / 3 / 32 |

**Prueba (evaluada una sola vez, al final)**

| Modelo | Umbral | Recall heladas | Precisión | F2 | PR-AUC | Heladas detectadas / perdidas / falsas alarmas |
|---|---|---|---|---|---|---|
| linea_base_trivial | 0.5 | 0.00 | 0.00 | 0.00 | 0.08 | 0 / 51 / 0 |
| linea_base_simple | 0.59 | 0.78 | 0.46 | 0.69 | 0.71 | 40 / 11 / 47 |
| red_v1 | 0.6 | 0.78 | 0.45 | 0.68 | 0.70 | 40 / 11 / 48 |
| red_v2 | 0.58 | 0.78 | 0.48 | 0.70 | 0.70 | 40 / 11 / 43 |

**Conclusión (generada por `entrenar.py`):** En prueba, F2 de heladas: red_v2=0.697 vs linea_base_simple=0.687 (diferencia +0.010; desviación entre semillas en validación 0.005): la diferencia con la línea base simple es menor que el margen de ruido (el mayor entre 0.02 y dos veces la desviación entre semillas): no se puede afirmar que la red sea mejor.

Variabilidad entre semillas (F2 en validación, 5 semillas): red_v1 0.8425 ± 0.0138; red_v2 0.8474 ± 0.0052.

### Limitaciones conocidas
- **El rendimiento baja de validación a prueba** (F2 de ~0.85 a ~0.70). El invierno de 2025 casi no tiene datos (hueco del 03/06 al 31/08/2025) y la prueba mezcla 2025 y 2026.
- **La red no supera claramente a la regresión logística:** la diferencia es menor que el ruido. Es un resultado honesto con pocos datos y una sola estación.
- Una sola estación (Huayao): no representa a todo el Valle del Mantaro.
- Con el umbral elegido hay falsas alarmas (precisión de ~0.48 en prueba con la red promovida: de cada 100 avisos, unos 52 son falsas alarmas).

## Chatbot
`src/chatbot.py` conversa con el agricultor, recolecta los 4 datos del día, los valida **antes** de enviarlos, consulta la API y explica el resultado (alto / vigilar / bajo) con recomendaciones generales.

- **El riesgo siempre viene de la API.** El chatbot no lo calcula ni lo corrige.
- Si no entiende, repregunta; tras **3 intentos fallidos** deriva a una persona. Si la API no responde, lo dice y **no da ninguna cifra**.
- **Modelo de lenguaje (opcional):** sin él funciona en modo básico (reglas). Con él, entiende mensajes que las reglas no interpretan y redacta el aviso; todo lo que devuelve se verifica contra el texto del usuario y los datos de la API, y si algo no cuadra se usa el texto fijo.
  - Servicio de Anthropic: `ANTHROPIC_API_KEY` (y opcional `ANTHROPIC_MODEL`) y `python -m src.chatbot --llm anthropic`.
  - Local con Ollama: instalar Ollama, descargar un modelo (`OLLAMA_MODEL`, por defecto `llama3.2`) y `python -m src.chatbot --llm ollama`.
- **Contacto de derivación:** se configura con la variable de entorno `CONTACTO_AGRARIO`; si no, aparece `[CONTACTO POR DEFINIR]`.

```
uvicorn src.api:app                      # terminal 1
python -m src.chatbot                    # terminal 2
python scripts/evaluar_chatbot.py        # corre los 20 casos y escribe docs/resultados_casos_chatbot.md
```
Los 20 casos se evalúan con reglas automáticas (en `pytest`) y además hay que leer las conversaciones en `docs/resultados_casos_chatbot.md`. El chatbot **no se ha probado todavía contra un modelo de lenguaje real**: las pruebas usan un modelo simulado.

## Instalación desde cero

**Windows (PowerShell)**
```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```
**Linux / macOS**
```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```
Requiere Python 3.10 o superior.

## Cómo ejecutar
Desde la carpeta del proyecto (con el entorno activado):

```
python entrenar.py            # entrena todo y deja modelos y fichas en modelos/ (unos 4 minutos)
pytest                        # pruebas automáticas (45)
uvicorn src.api:app --reload  # levanta la API en http://127.0.0.1:8000
```
Documentación interactiva de la API: http://127.0.0.1:8000/docs

Con la API levantada, en otra terminal, se mide la latencia real por HTTP:
```
python scripts/medir_latencia.py
```

Ejemplo de uso:
```
curl -X POST http://127.0.0.1:8000/predecir -H "Content-Type: application/json" \
  -d '{"temp_max": 17, "temp_min": 0.5, "humedad": 60, "precipitacion": 0, "mes": 7}'
```
El contrato completo (entradas, salidas y errores) está en `docs/contrato_api.md`.

`modelos/` ya trae un entrenamiento hecho, así que la API funciona sin volver a entrenar.

## Estructura
```
README.md  requirements.txt  entrenar.py
src/        chatbot.py  evaluacion_chatbot.py  datos.py  modelo.py  evaluacion.py  api.py   (chatbot.py: pendiente)
scripts/    medir_latencia.py
tests/      test_datos.py  test_evaluacion.py  test_api.py  test_casos_chatbot.py  casos_chatbot.json
datos/      datos de SENAMHI, FUENTE_DATOS.md y limpio.py (revisión exploratoria)
modelos/    redes .keras, escalador, fichas/ (JSON por versión), promovido.json, metricas.csv
docs/       contrato_api.md  arquitectura.md  flujo_chatbot.md  casos_prueba_chatbot.md  ENTREGA_INTEGRANTE_3.md (y los diagramas .png/.dot)
evidencias/ pruebas con usuarios
bitacora_ia.md
```
