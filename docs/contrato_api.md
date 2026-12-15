# Contrato de la API de alerta de heladas

Base: `http://127.0.0.1:8000` (al correr `uvicorn src.api:app`). Documentación interactiva en `/docs`.
El modelo y el escalador se cargan una sola vez, al arrancar.

## GET /salud
Respuesta `200`:
```json
{"estado": "ok", "version_modelo": "red_v2", "umbral": 0.58}
```

## POST /predecir
Estima el riesgo de helada de la **noche siguiente** con lo medido hoy.

**Entrada (JSON)**

| Campo | Tipo | Obligatorio | Rango válido |
|---|---|---|---|
| `temp_max` | número | sí | -10 a 35 °C |
| `temp_min` | número | sí | -20 a 25 °C (no mayor que `temp_max`) |
| `humedad` | número | sí | 0 a 100 % |
| `precipitacion` | número | sí | 0 a 300 mm |
| `mes` | entero | no | 1 a 12 (si falta, se usa el mes actual) |

Los números deben ir como número, no como texto (`60`, no `"60"`).

Ejemplo:
```json
{"temp_max": 17.0, "temp_min": 0.5, "humedad": 60.0, "precipitacion": 0.0, "mes": 7}
```

**Respuesta `200`**
```json
{
  "riesgo": 0.8609,
  "helada_probable": true,
  "umbral": 0.58,
  "version_modelo": "red_v2",
  "latencia_ms": 2.34
}
```
- `riesgo`: probabilidad (0 a 1) de helada la noche siguiente.
- `helada_probable`: `true` si `riesgo >= umbral`. El umbral se eligió en validación para no dejar pasar heladas.
- `version_modelo`: versión promovida que respondió.
- `latencia_ms`: tiempo de la predicción dentro del servidor.

**Errores `400`** (siempre con un mensaje en español en `error`)
```json
{"error": "El campo 'humedad' (humedad relativa) está fuera de rango: debe estar entre 0 y 100 %."}
```
| Caso | Mensaje (resumen) |
|---|---|
| Falta un campo | `Falta el campo '...'` |
| Texto o booleano en lugar de número | `... debe ser un número, no texto` |
| Valor fuera de rango | `... está fuera de rango` |
| `temp_min` > `temp_max` | `La temperatura mínima no puede ser mayor que la máxima` |
| `mes` inválido | `El campo 'mes' debe ser un número entero entre 1 y 12` |
| Cuerpo que no es JSON | `El cuerpo no es un JSON válido` |
| JSON que no es un objeto | `El cuerpo debe ser un objeto JSON con los datos del día` |

## Latencia
Medida con `python scripts/medir_latencia.py` (200 solicitudes seguidas por HTTP real contra `uvicorn`, tras 5 de calentamiento, en un entorno de pruebas de Linux): total visto por el cliente, mediana ≈ 5 ms y p95 ≈ 6 ms; tiempo de la predicción dentro del servidor (`latencia_ms`), mediana ≈ 4 ms y p95 ≈ 5 ms. La primera solicitud tras arrancar es más lenta (decenas de ms). **Para el informe, repetir la medición en la computadora del grupo** y usar esos valores.

## Para el chatbot
El chatbot debe pedirle al agricultor los cuatro datos del día, validarlos antes de enviarlos, enviar siempre el `mes` y tratar un `400` como "dato inválido, repreguntar". Si la API no responde, debe avisarlo sin inventar un riesgo. Ver `flujo_chatbot.md`.
