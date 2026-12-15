# Guion del video de respaldo (máximo 3 minutos)

Debe mostrar el sistema funcionando de punta a punta. Graba la pantalla con la API y el chatbot ya abiertos en dos terminales. Ensayen antes: 3 minutos pasan rápido.

| Tiempo | Qué se ve | Qué se dice (ideas) |
|---|---|---|
| 0:00 – 0:20 | Portada o el diagrama `docs/arquitectura.png` | El problema: una helada no avisada puede costar la cosecha. El sistema estima el riesgo de helada de la noche siguiente para un agricultor del Valle del Mantaro, con datos de SENAMHI (estación Huayao). |
| 0:20 – 0:45 | Diagrama de arquitectura | Chatbot → API → red neuronal. El riesgo siempre lo calcula la red; el chatbot solo conversa y explica. |
| 0:45 – 1:35 | Terminal del chatbot: caso 1 (`Hoy la máxima fue 14, la mínima -3, humedad 40% y no llovió`) | Muestra que entiende el mensaje, confirma los datos, consulta la API y explica el resultado con recomendaciones. |
| 1:35 – 2:05 | Caso de error: `Máxima 17, mínima 1, humedad 150, lluvia 0` (y luego un dato fuera de tema o `asdf`) | El chatbot detecta el dato imposible antes de enviarlo, lo explica y vuelve a preguntar; tras 3 intentos fallidos deriva a una persona. |
| 2:05 – 2:35 | **Prueba del cable:** apaga la API (Ctrl+C) y repite una consulta | El chatbot avisa que no puede estimar el riesgo y no inventa ninguna cifra. Vuelve a encender la API y funciona. |
| 2:35 – 3:00 | Resultados (`modelos/metricas.csv` o el README) | Limitaciones con franqueza: detecta unas 78 de cada 100 heladas, hay falsas alarmas, una sola estación y falta el invierno de 2025. Es un prototipo, no un servicio oficial. |

## Antes de grabar
- API: `uvicorn src.api:app` · Chatbot: `python -m src.chatbot` (agregar `--llm anthropic` u `--llm ollama` si usan modelo de lenguaje).
- Cierren notificaciones y datos personales de la pantalla.
- Exporten en MP4 y verifiquen que dura **máximo 3 minutos**.
