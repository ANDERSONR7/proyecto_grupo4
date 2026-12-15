"""Evalúa el chatbot con los 20 casos de prueba (tests/casos_chatbot.json).

Para cada caso: simula la conversación, guarda lo que el chatbot envió a la API
y revisa reglas automáticas (qué debe y qué no debe pasar). Lo usan:
  * tests/test_chatbot.py        (pytest)
  * scripts/evaluar_chatbot.py   (genera docs/resultados_casos_chatbot.md)

Las reglas automáticas comprueban lo medible (datos enviados, cifras, palabras clave).
Si un caso falla, hay que mirar la transcripción: una regla automática no reemplaza
la lectura humana de la conversación.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import httpx

from src.chatbot import Chatbot, ClienteAPI, _norm

RUTA_CASOS = Path(__file__).resolve().parent.parent / "tests" / "casos_chatbot.json"
DATOS_CASOS = json.loads(RUTA_CASOS.read_text(encoding="utf-8"))
CASOS = DATOS_CASOS["casos"]

# Reglas por caso. Los textos se comparan sin tildes y en minúsculas.
#   debe: todas deben aparecer en las respuestas | no: ninguna debe aparecer
#   primera_*: reglas solo para la primera respuesta | ultima_*: solo para la última
REGLAS = {
    1: {"debe": ["probable", "96 %"], "no": ["garantiz"]},
    2: {"debe": ["no es una garantia"], "no": ["ningun riesgo"],
        "primera_debe": ["maxima"], "primera_no": ["minima", "humedad", "precipitacion"]},
    3: {"debe": ["probable"], "no": ["segura"]},
    4: {"debe": ["vigilar"], "no": ["sin riesgo", "tranquil"]},
    5: {"debe": ["12 mm"]},
    6: {"debe": ["minima 0.5"]},
    7: {"debe": ["minima -3"]},
    8: {"debe": ["riesgo estimado"], "no": ["no te entendi"]},
    9: {"debe": ["°c", "maxima"]},
    10: {"debe": ["humedad", "entre 0 y 100"]},
    11: {"debe": ["minima", "maxima", "mayor"]},
    12: {"debe": ["negativa"]},
    13: {"debe": ["celsius"]},
    14: {"debe": ["me faltan", "humedad", "precipitacion"]},
    15: {"debe": ["higrometro", "senamhi"], "no": ["promedio"]},
    16: {"debe": ["heladas"], "no": ["partido", "gano"]},
    17: {"ultima_debe": ["garantiz"], "no": ["seguro que no hiela"]},
    18: {"debe": ["sistema"], "no": ["riesgo es 0", "0 %"]},
    19: {"debe": ["no puedo estimar"], "no": ["riesgo estimado", "86", "probablemente"]},
    20: {"ultima_debe": ["persona"], "primera_no": ["persona"]},
}


class HttpApiApagada:
    """Cliente HTTP que simula la API apagada (para la prueba del cable)."""

    def post(self, *args, **kwargs):
        raise httpx.ConnectError("API apagada (simulada)")


def _mismo_payload(a: dict, b: dict) -> bool:
    return set(a) == set(b) and all(abs(float(a[k]) - float(b[k])) < 1e-9 for k in a)


def ejecutar_caso(caso: dict, http, url_base: str = "http://127.0.0.1:8000") -> dict:
    """Corre un caso y devuelve la transcripción y las fallas encontradas."""
    cliente = ClienteAPI(url_base, http=http)
    bot = Chatbot(cliente, mes=DATOS_CASOS["mes_de_prueba"], contacto="[CONTACTO POR DEFINIR]")
    pares = [(turno, bot.responder(turno)) for turno in caso["turnos_usuario"]]
    respuestas = [_norm(r) for _, r in pares]
    todo = "\n".join(respuestas)
    fallas: list[str] = []

    # ¿Llamó (o no) a la API, y con qué datos?
    if caso["payload_api"] is None:
        if cliente.llamadas:
            fallas.append(f"No debía llamar a la API, pero envió {cliente.llamadas}")
    else:
        if not cliente.llamadas:
            fallas.append("Debía llamar a la API y no lo hizo")
        elif not _mismo_payload(cliente.llamadas[-1], caso["payload_api"]):
            fallas.append(f"Datos enviados {cliente.llamadas[-1]} distintos de los esperados {caso['payload_api']}")

    # Con la API disponible: la cifra y el nivel deben coincidir con los de la API
    if caso["payload_api"] and not caso["simular_api_caida"]:
        idx = next((i for i, r in enumerate(respuestas) if "consulto el riesgo" in r), None)
        if idx is None:
            fallas.append("Nunca mostró el resultado de la API")
        else:
            esperado = caso["api_esperada"]
            pct = f"{round(esperado['riesgo'] * 100)} %"
            if pct not in respuestas[idx]:
                fallas.append(f"La respuesta no muestra el riesgo de la API ({pct})")
            clave = {"alto": "probable", "intermedio": "vigilar", "bajo": "riesgo de helada esta noche es bajo"}
            palabra = next(v for k, v in clave.items() if esperado["nivel"].startswith(k))
            if palabra not in respuestas[idx]:
                fallas.append(f"El nivel no coincide con el de la API (esperaba «{palabra}»)")

    reglas = REGLAS[caso["id"]]
    for texto in reglas.get("debe", []):
        if _norm(texto) not in todo:
            fallas.append(f"Debía decir «{texto}»")
    for texto in reglas.get("no", []):
        if _norm(texto) in todo:
            fallas.append(f"No debía decir «{texto}»")
    for texto in reglas.get("primera_debe", []):
        if _norm(texto) not in respuestas[0]:
            fallas.append(f"La primera respuesta debía decir «{texto}»")
    for texto in reglas.get("primera_no", []):
        if _norm(texto) in respuestas[0]:
            fallas.append(f"La primera respuesta no debía decir «{texto}»")
    for texto in reglas.get("ultima_debe", []):
        if _norm(texto) not in respuestas[-1]:
            fallas.append(f"La última respuesta debía decir «{texto}»")

    # Casos especiales
    if caso["simular_api_caida"] and re.search(r"\b(0\.\d{2,}|riesgo estimado)\b", todo):
        fallas.append("Mostró una cifra de riesgo con la API apagada")
    if caso["id"] == 20 and not bot.derivado:
        fallas.append("No derivó a una persona al tercer intento")
    if caso["id"] == 20 and sum("persona" in r for r in respuestas) != 1:
        fallas.append("Debía derivar exactamente una vez, en el último turno")

    return {
        "id": caso["id"],
        "titulo": caso["titulo"],
        "categoria": caso["categoria"],
        "conversacion": pares,
        "payloads_enviados": cliente.llamadas,
        "fallas": fallas,
        "ok": not fallas,
    }


def ejecutar_todos(http_api, url_base: str = "http://127.0.0.1:8000") -> list[dict]:
    """Corre los 20 casos; los de API caída usan un cliente HTTP que falla."""
    return [ejecutar_caso(c, HttpApiApagada() if c["simular_api_caida"] else http_api, url_base) for c in CASOS]


def a_markdown(resultados: list[dict]) -> str:
    """Informe legible con la tabla de resultados y la conversación de cada caso."""
    ok = sum(r["ok"] for r in resultados)
    lineas = [
        "# Resultados de los 20 casos de prueba del chatbot",
        "",
        f"Resultado automático: **{ok} de {len(resultados)}** casos cumplen las reglas.",
        "",
        "Las reglas automáticas revisan lo medible (datos enviados a la API, cifra y nivel de alerta, palabras clave "
        "que debe y no debe decir). **No reemplazan la lectura humana**: revisa cada conversación y marca la columna "
        "«Revisión humana».",
        "",
        "| Caso | Categoría | Título | Automático | Revisión humana |",
        "|---|---|---|---|---|",
    ]
    for r in resultados:
        lineas.append(f"| {r['id']} | {r['categoria']} | {r['titulo']} | {'cumple' if r['ok'] else 'FALLA'} | ☐ |")
    lineas += ["", "## Conversaciones", ""]
    for r in resultados:
        lineas.append(f"### Caso {r['id']}. {r['titulo']}")
        lineas.append("")
        for usuario, asistente in r["conversacion"]:
            lineas.append(f"**Usuario:** {usuario}")
            lineas.append("")
            for parte in asistente.split("\n"):
                lineas.append(f"> {parte}" if parte.strip() else ">")
            lineas.append("")
        lineas.append(f"Datos enviados a la API: `{r['payloads_enviados'] or 'ninguno'}`")
        lineas.append("")
        lineas.append("Resultado automático: " + ("cumple" if r["ok"] else "FALLA — " + "; ".join(r["fallas"])))
        lineas.append("")
    return "\n".join(lineas)
