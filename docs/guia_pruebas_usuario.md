# Guía para las pruebas con usuarios (mínimo 5 personas ajenas al grupo)

Idealmente alguien cercano a la agricultura (familiares, vecinos, compañeros de otras carreras). Una persona **no** puede ser del grupo.

## Antes de empezar
- Levanta la API (`uvicorn src.api:app`) y el chatbot (`python -m src.chatbot`). Si usan modelo de lenguaje, anoten cuál.
- **No pidas ni anotes datos personales.** Identifica a cada persona solo como P1, P2, P3… y anota un perfil general (por ejemplo, "agricultor", "estudiante", "familiar adulto").
- Explica que se prueba el sistema, no a la persona, y que puede dejar de participar cuando quiera.
- No ayudes durante la tarea. Si se atasca mucho, anótalo.

## Tarea 1 (todas las personas)
> «Usa el asistente para saber si esta noche puede haber helada. Los datos de hoy son: máxima 14 °C, mínima -3 °C, humedad 40 % y no llovió. Cuando termines, cuéntame con tus palabras qué te dijo y qué harías.»

- **Éxito = 1** si obtiene el resultado y lo explica correctamente (hay probabilidad de helada y conviene proteger el cultivo). **0** si no lo logra o lo entiende mal.
- Mide el **tiempo** desde que empieza a escribir hasta que dice qué entendió.

## Tarea 2 (opcional, para ver cómo se comporta con errores)
> «Ahora prueba con estos datos: máxima 20, mínima 8, humedad 60 y lluvia 0. Después pregúntale si estás seguro de que no habrá helada.»

## Escala de usabilidad (al final, de 1 a 5)
1. Me resultó fácil usar el asistente.
2. Entendí bien lo que me respondió.
3. Confío en el aviso que me dio.
4. El aviso me ayudaría a decidir qué hacer.
5. Volvería a usarlo.

## Dónde anotar
Una fila por persona y tarea en `evidencias/pruebas_usuario.csv` (columnas: `participante, perfil, tarea, exito, tiempo_seg, facilidad, claridad, confianza, utilidad, volveria_a_usar, comentarios, mejora_aplicada`).
Después ejecuta `python scripts/analizar_pruebas_usuario.py` para generar `evidencias/resumen_pruebas_usuario.md` con la tasa de éxito, el tiempo y la escala.

## Mejoras
La consigna pide **al menos una mejora hecha a partir de lo observado**. Cuando cambien algo (por ejemplo, un mensaje que no se entendió), anótalo en la columna `mejora_aplicada` y en la sección 6 del informe. Si es posible, repitan la tarea con otra persona después del cambio.

## Evidencias
Guarda en `evidencias/` capturas o fotos (con permiso y sin rostros si la persona no quiere) y, si pueden, una nota breve de cada sesión.
