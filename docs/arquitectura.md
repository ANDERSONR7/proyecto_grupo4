# Arquitectura del sistema

![Arquitectura](arquitectura.png)

Fuente editable del diagrama: `arquitectura.dot` (se regenera con `dot -Tpng arquitectura.dot -o arquitectura.png`).

## Componentes

| Componente | Archivo | Responsable | Qué hace |
|---|---|---|---|
| Red neuronal | `modelos/` (`red_v2.keras`, `escalador.joblib`, `promovido.json`) | Integrante 1 | Estima la probabilidad de helada de la noche siguiente. |
| API | `src/api.py` | Integrante 2 | Carga el modelo **una vez** al arrancar, valida las entradas y responde `/salud` y `/predecir`. |
| Chatbot | `src/chatbot.py` | Integrante 3 | Conversa con el agricultor, recolecta y valida los datos, consulta la API y explica el resultado. |
| Modelo de lenguaje | por decidir | Integrante 3 | Entiende el texto libre del usuario y redacta las respuestas. **No calcula el riesgo.** |

## Qué viaja entre los componentes

| De → A | Formato | Contenido |
|---|---|---|
| Agricultor ↔ Chatbot | Texto | Los datos del día y las respuestas del asistente. |
| Chatbot → API | JSON (HTTP POST `/predecir`) | `temp_max`, `temp_min`, `humedad`, `precipitacion`, `mes`. |
| API → Chatbot | JSON | `riesgo`, `helada_probable`, `umbral`, `version_modelo`, `latencia_ms`; o `{"error": "..."}` con código 400. |
| API ↔ Modelo | Llamada en memoria | Vector de 6 entradas escaladas (el mes entra como `mes_sin` y `mes_cos`). |

Contrato completo: `contrato_api.md`.

## Qué pasa si algo falla

| Falla | Qué hace el sistema | Dónde se resuelve |
|---|---|---|
| **La API está caída** o no responde (error de conexión o tiempo agotado) | El chatbot avisa que no puede estimar el riesgo ahora, **no da ninguna cifra**, sugiere reintentar y ofrece contactar a una persona. | Chatbot (`try/except` en la llamada) |
| **La API responde 400** (dato inválido) | El chatbot muestra el mensaje de `error` en lenguaje simple y vuelve a preguntar ese dato. Como el chatbot ya valida antes de enviar, un 400 indica un fallo de la validación local. | Chatbot |
| **El modelo de lenguaje no responde** | El chatbot sigue en un modo básico con preguntas fijas (un dato por mensaje, números simples) y respuestas ya preparadas. El riesgo no depende del modelo de lenguaje, así que se puede seguir estimando. | Chatbot |
| **No se pudo cargar el modelo al arrancar** (faltan archivos en `modelos/`) | La API no arranca y el error aparece al iniciar; así no se responde con un modelo inexistente. | API |
| **El usuario da datos imposibles o incompletos** | El chatbot los detecta antes de llamar a la API y repregunta; después de 3 intentos fallidos deriva a una persona. | Chatbot |

## Prueba del cable

Para la defensa:

1. **Apagar la API** (`Ctrl+C` en su terminal) y escribir los datos del día en el chatbot. Debe responder que no puede estimar el riesgo, sin ninguna cifra.
2. **Cambiar el modelo promovido** (editar `modelos/promovido.json` para apuntar a `red_v1` y reiniciar la API). El `version_modelo` y, en general, el `riesgo` de la respuesta del chatbot deben cambiar.

El caso 19 de `casos_prueba_chatbot.md` cubre el primero.
