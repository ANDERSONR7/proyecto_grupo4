# Entrega del Integrante 2 al Integrante 3

Todo lo que necesitas para empezar el chatbot (`src/chatbot.py`).

## Qué recibes

| Qué | Dónde |
|---|---|
| API funcionando con el modelo real (`red_v2`, umbral 0.58) | `src/api.py` |
| Contrato de la API (entradas, salidas, errores) | `docs/contrato_api.md` |
| Arquitectura, qué pasa si algo falla y prueba del cable | `docs/arquitectura.md` |
| Diagrama y reglas del flujo del chatbot | `docs/flujo_chatbot.md` |
| 20 casos de prueba con la respuesta esperada | `docs/casos_prueba_chatbot.md` y `tests/casos_chatbot.json` |
| Latencia medida | `docs/contrato_api.md` y `scripts/medir_latencia.py` |
| Pruebas automáticas (45 en verde) | `tests/` |

## Cómo arrancar

```
python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
pytest                          # deben pasar las 45
uvicorn src.api:app --reload    # deja esta terminal abierta
```

En **otra terminal** (con el entorno activado) puedes probar la API y llamarla desde Python. Ejemplo de la llamada que hará el chatbot:

```python
import httpx

respuesta = httpx.post("http://127.0.0.1:8000/predecir", timeout=5.0, json={
    "temp_max": 17.0, "temp_min": 0.5, "humedad": 60.0, "precipitacion": 0.0, "mes": 7,
})
if respuesta.status_code == 200:
    datos = respuesta.json()     # riesgo, helada_probable, umbral, version_modelo
elif respuesta.status_code == 400:
    mensaje = respuesta.json()["error"]   # dato inválido: repreguntar
# httpx.ConnectError / httpx.TimeoutException -> la API no responde: avisar sin inventar
```

## Lo esencial del diseño

- El riesgo **siempre** viene de la API; el modelo de lenguaje solo interpreta y redacta.
- Valida los datos **antes** de enviarlos (rangos en `docs/flujo_chatbot.md`) y envía el `mes`.
- Máximo 3 intentos fallidos y luego derivas a una persona.
- API caída: avisas, sin ninguna cifra.
- En los niveles VIGILAR y BAJO aclara que no es una garantía.

## Lo que te toca decidir o completar

1. **Modelo de lenguaje:** servicio con clave de API o modelo local (decisión pendiente del grupo). Agrégalo a `requirements.txt`.
2. **Persona de contacto** a la que se deriva (hoy aparece como `[CONTACTO POR DEFINIR]`).
3. **Textos de orientación agronómica** (qué recomendar si la helada es probable) y su fuente.
4. **Revisar las bandas ALTO / VIGILAR / BAJO** de `docs/flujo_chatbot.md`: son una propuesta.
5. Implementar `src/chatbot.py`, correr los 20 casos y anotar los resultados en `docs/casos_prueba_chatbot.md`.
6. Pruebas con 5 personas ajenas, video y prueba del cable (ver `docs/arquitectura.md`).

## Aviso

Las pruebas de `tests/test_casos_chatbot.py` comparan los riesgos esperados con la API real. Si el Integrante 1 promueve otro modelo, fallarán a propósito: hay que regenerar los valores esperados.
