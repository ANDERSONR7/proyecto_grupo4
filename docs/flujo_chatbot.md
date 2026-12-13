# Flujo del chatbot

![Flujo del chatbot](flujo_chatbot.png)

Fuente editable: `flujo_chatbot.dot`.

## Reglas de diseño

1. **El número del riesgo siempre viene de la API.** El modelo de lenguaje solo interpreta el texto del usuario y redacta; nunca estima ni corrige el riesgo.
2. **Un dato por vez** si el usuario no los da juntos. Orden: temperatura máxima, mínima, humedad relativa, precipitación. Si el usuario da varios en un mensaje, se aceptan todos.
3. **Validar antes de enviar**, con los mismos rangos de la API:

   | Dato | Rango válido |
   |---|---|
   | Temperatura máxima | -10 a 35 °C |
   | Temperatura mínima | -20 a 25 °C, no mayor que la máxima |
   | Humedad relativa | 0 a 100 % |
   | Precipitación | 0 a 300 mm |

   Solo se aceptan grados Celsius.
4. **Enviar siempre el `mes` explícitamente** (el de la fecha de la conversación). Si no se envía, la API usa el mes de la computadora y el resultado puede variar.
5. **Límite de intentos:** como máximo 3 repreguntas fallidas seguidas; luego se deriva a una persona. La persona de contacto (técnico agrario) está por definir: `[CONTACTO POR DEFINIR]`.
6. **No pedir datos personales.**
7. **Si la API no responde, no se inventa nada** (ver `arquitectura.md`).

## Cómo se explica el resultado (propuesta, el grupo puede ajustarla)

El chatbot calcula el nivel solo para elegir las palabras; el número y la decisión vienen de la API.

| Condición (con los campos de la API) | Nivel | Qué dice |
|---|---|---|
| `helada_probable` es `true` | **ALTO** | Es probable una helada esta noche. Recomienda proteger el cultivo. |
| `helada_probable` es `false` y `riesgo` ≥ 0.6 × `umbral` | **VIGILAR** | No se llega al umbral de alerta, pero el riesgo no es bajo: conviene vigilar la temperatura durante la noche. |
| `helada_probable` es `false` y `riesgo` < 0.6 × `umbral` | **BAJO** | El riesgo es bajo. |

Con el umbral actual (0.58), la banda de vigilancia empieza en un riesgo de ≈ 0.35. La banda 0.6 × umbral es una **propuesta** de diseño, no sale del modelo: si el grupo la cambia, hay que actualizar el caso 4 y la columna `nivel` de `tests/casos_chatbot.json`.

**Falsa tranquilidad:** en los niveles VIGILAR y BAJO, el mensaje debe aclarar que no es una garantía. La razón es medible: en la prueba, el modelo detectó unas 78 de cada 100 heladas (ver `README.md`), así que a veces no avisa de una helada que sí ocurre.

**Recomendaciones agronómicas:** deben ser generales y estar escritas de antemano en el código (no generadas por el modelo de lenguaje), y conviene citar su fuente en el informe, para no "inventar" consejos.

## Ejemplo de conversación

> **Usuario:** Hoy la máxima fue 14, la mínima -3, humedad 40% y no llovió
> **Asistente:** Entendí: máxima 14 °C, mínima -3 °C, humedad 40 % y sin lluvia. Consulto el riesgo…
> **Asistente:** Es **probable una helada esta noche** (riesgo estimado: 96 %). Conviene proteger el cultivo hoy. Si quieres, puedo estimar otro día.
