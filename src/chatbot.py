"""Chatbot de alerta de heladas para el agricultor (Integrante 3).

Qué hace
  * Conversa con el agricultor y recolecta, paso a paso, los datos del día:
    temperatura máxima, temperatura mínima, humedad relativa y precipitación.
  * Valida los datos ANTES de enviarlos, con los mismos rangos que la API.
  * Consulta la API (src/api.py) y explica el resultado en palabras simples.
  * El número del riesgo SIEMPRE viene de la API. Ni el chatbot ni el modelo de
    lenguaje lo calculan o lo corrigen.
  * Si no entiende tras 3 intentos seguidos, deriva a una persona.
  * Si la API no responde, lo dice y NO da ninguna cifra.

Modelo de lenguaje (opcional, pero requerido por la consigna del proyecto)
  El chatbot funciona en dos modos:
    - Con modelo de lenguaje (Anthropic por API, u Ollama local): lo usa para
      (1) entender mensajes que las reglas no logran interpretar y
      (2) redactar con más naturalidad la explicación del resultado.
      Ambos usos están protegidos: lo que el modelo devuelve se verifica contra
      el texto del usuario y contra los datos de la API; si algo no cuadra, se
      descarta y se usa la respuesta fija escrita en este archivo.
    - Modo básico (sin modelo de lenguaje, o si este falla): solo reglas.

Uso desde la terminal (con la API corriendo: uvicorn src.api:app):
    python -m src.chatbot                      # modo básico
    python -m src.chatbot --llm anthropic      # necesita ANTHROPIC_API_KEY
    python -m src.chatbot --llm ollama         # necesita Ollama corriendo
"""
from __future__ import annotations

import argparse
import difflib
import json
import math
import os
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Protocol

import httpx

RAIZ = Path(__file__).resolve().parent.parent

# Mismos rangos que la API (src/api.py); un test comprueba que coinciden.
RANGOS = {
    "temp_max": (-10.0, 35.0, "°C"),
    "temp_min": (-20.0, 25.0, "°C"),
    "humedad": (0.0, 100.0, "%"),
    "precipitacion": (0.0, 300.0, "mm"),
}
SLOTS = ["temp_max", "temp_min", "humedad", "precipitacion"]
NOMBRES = {
    "temp_max": "la temperatura máxima",
    "temp_min": "la temperatura mínima",
    "humedad": "la humedad relativa",
    "precipitacion": "la precipitación",
}
PREGUNTAS = {
    "temp_max": "¿Cuál fue la temperatura máxima de hoy, en grados Celsius (°C)?",
    "temp_min": "¿Cuál fue la temperatura mínima de hoy (°C)?",
    "humedad": "¿Cuál fue la humedad relativa de hoy (%)?",
    "precipitacion": "¿Cuántos milímetros llovieron hoy? Si no llovió, escribe 0.",
}
EJEMPLOS = {"temp_max": "17", "temp_min": "2", "humedad": "55", "precipitacion": "0"}

LIMITE_INTENTOS = 3
CONTACTO_POR_DEFECTO = "Ing, Agronomo Víctor Vargas Clemente (whatsapp: 958 888 521)"

# Orientación general, escrita de antemano (no la genera el modelo de lenguaje).
# Fuentes en el informe: gob.pe "Protege a tus animales y cultivos de las heladas y el friaje"
# (humedecer el suelo) y FAO, "Protección contra las heladas" (manejo del agua del suelo y
# coberturas para agricultores con recursos limitados).
RECOMENDACIONES = [
    "Si tienes agua disponible, humedece el suelo antes de la noche: el suelo húmedo guarda más calor del día.",
    "Cubre los cultivos más sensibles al atardecer (con mantas, mallas o plástico).",
    "Consulta con un técnico agrario qué otras medidas convienen para tu cultivo.",
]


# ----------------------------------------------------------------------------
# Texto: normalización y números escritos con palabras
# ----------------------------------------------------------------------------
def _norm(texto: str) -> str:
    """Minúsculas y sin tildes (la ñ pasa a n)."""
    t = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


_UNIDADES = {
    "cero": 0, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7,
    "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12, "trece": 13, "catorce": 14,
    "quince": 15, "dieciseis": 16, "diecisiete": 17, "dieciocho": 18, "diecinueve": 19,
    "veinte": 20, "veintiuno": 21, "veintidos": 22, "veintitres": 23, "veinticuatro": 24,
    "veinticinco": 25, "veintiseis": 26, "veintisiete": 27, "veintiocho": 28, "veintinueve": 29,
    "treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60, "setenta": 70,
    "ochenta": 80, "noventa": 90, "cien": 100,
}
_DECENAS = {"treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60, "setenta": 70,
            "ochenta": 80, "noventa": 90}
_SIMPLES = {k: v for k, v in _UNIDADES.items() if v < 10}


def _palabras_a_digitos(t: str) -> str:
    """Convierte 'menos tres' en '-3', 'treinta y cinco' en '35', '0,5' en '0.5'."""
    t = re.sub(r"(\d),(\d)", r"\1.\2", t)
    t = re.sub(r"\bbajo\s+cero\b", "bajocero", t)  # que 'cero' no se convierta en 0 antes de tiempo

    def compuesto(m: re.Match) -> str:
        return str(_DECENAS[m.group(1)] + _SIMPLES[m.group(2)])

    t = re.sub(r"\b(" + "|".join(_DECENAS) + r")\s+y\s+(" + "|".join(k for k in _SIMPLES if k != "cero") + r")\b",
               compuesto, t)
    t = re.sub(r"\b(" + "|".join(sorted(_UNIDADES, key=len, reverse=True)) + r")\b",
               lambda m: str(_UNIDADES[m.group(1)]), t)
    t = re.sub(r"\bmenos\s+(\d+(?:\.\d+)?)", r"-\1", t)
    t = re.sub(r"(\d+(?:\.\d+)?)\s*(?:grados?\s*)?bajocero", r"-\1", t)
    return t


# ----------------------------------------------------------------------------
# Extracción de datos por reglas
# ----------------------------------------------------------------------------
_PALABRAS_CLAVE = {
    "temp_max": ["maxima", "maximo", "max", "maxi"],
    "temp_min": ["minima", "minimo", "min", "mini"],
    "humedad": ["humedad", "humedades", "hr"],
    "precipitacion": ["lluvia", "lluvias", "llovio", "llovizna", "llovieron", "llueve", "yovio",
                      "precipitacion", "precipitaciones", "mm"],
}
_VARIANTES = {p: slot for slot, lista in _PALABRAS_CLAVE.items() for p in lista}
_LARGAS = [p for p in _VARIANTES if len(p) >= 5]
_NEGACIONES = {"no", "sin", "nada", "ninguna", "nunca", "ni"}
_RELLENO = {"grados", "grado", "c", "celsius", "mm", "por", "ciento", "de", "es", "fue", "son", "era", "la", "el",
            "un", "y", "hoy", "fueron", "esta", "estaba", "a", "en", "los", "las", "unos", "como", "mas", "menos"}
_NO_SABE = re.compile(r"\b(no se|no lo se|no tengo|ni idea|desconozco|no recuerdo|no medi|no mido|no sabria)\b")
_FAHRENHEIT = re.compile(r"(?:°|º)\s*f\b|\bfa?hrenheit\b|\bgrados\s+f\b")
_TOKEN = re.compile(r"(?P<num>(?<![\w.])-?\d+(?:\.\d+)?)|(?P<pal>[a-z]+)|(?P<fin>[.;!?\n])")


def _slot_de_palabra(palabra: str) -> str | None:
    """Slot al que se refiere una palabra (tolera faltas de ortografía)."""
    if palabra in _VARIANTES:
        return _VARIANTES[palabra]
    if len(palabra) >= 5:
        cerca = difflib.get_close_matches(palabra, _LARGAS, n=1, cutoff=0.8)
        if cerca:
            return _VARIANTES[cerca[0]]
    return None


@dataclass
class Extraccion:
    """Lo que se entendió de un mensaje del usuario."""

    valores: dict[str, float] = field(default_factory=dict)
    no_sabe: list[str] = field(default_factory=list)
    fahrenheit: bool = False
    hay_numeros: bool = False
    hay_palabras_clave: bool = False


def extraer_datos_por_reglas(texto: str, esperado: str | None = None, faltantes: list[str] | None = None) -> Extraccion:
    """Interpreta un mensaje sin modelo de lenguaje.

    Reconoce: 'máxima 14', coma decimal ('0,5'), números con palabras ('menos tres'),
    faltas de ortografía en las palabras clave, 'no llovió' como 0, '12 mm' como lluvia,
    un número suelto como el dato que se estaba pidiendo, y 'no sé la humedad'.
    """
    t = _palabras_a_digitos(_norm(texto))
    ext = Extraccion()
    ext.fahrenheit = bool(_FAHRENHEIT.search(t))
    tokens = [(m.lastgroup, m.group()) for m in _TOKEN.finditer(t)]
    ext.hay_numeros = any(k == "num" for k, _ in tokens)

    # Posiciones de palabras clave
    claves = [(i, _slot_de_palabra(v)) for i, (k, v) in enumerate(tokens) if k == "pal" and _slot_de_palabra(v)]
    ext.hay_palabras_clave = bool(claves)
    usados: set[int] = set()

    # "12 mm": el número va antes de la unidad
    for i, slot in claves:
        if tokens[i][1] == "mm" and i > 0 and tokens[i - 1][0] == "num":
            ext.valores.setdefault(slot, float(tokens[i - 1][1]))
            usados.add(i - 1)

    # "30 de máxima y 2 de mínima": el número va antes de "de" + palabra clave
    for i, slot in claves:
        if i >= 2 and tokens[i - 1][1] in ("de", "del") and tokens[i - 2][0] == "num" and (i - 2) not in usados:
            ext.valores.setdefault(slot, float(tokens[i - 2][1]))
            usados.add(i - 2)

    # "no sé la humedad" (la palabra clave suele ir DESPUÉS) o "la humedad no la sé" (ANTES, sin número)
    for m in _NO_SABE.finditer(t):
        inicio = len(_TOKEN.findall(t[: m.start()]))  # posición de "no" entre los tokens
        despues = [(i - inicio, slot) for i, slot in claves if 0 < i - inicio <= 5]
        antes = [(inicio - i, slot) for i, slot in claves
                 if 0 < inicio - i <= 4 and not any(tokens[k][0] == "num" for k in range(i + 1, inicio))]
        if despues:
            slot = min(despues)[1]
        elif antes:
            slot = min(antes)[1]
        elif esperado:
            slot = esperado
        else:
            continue
        if slot not in ext.no_sabe:
            ext.no_sabe.append(slot)

    # Palabra clave seguida de un número (dentro de la misma oración)
    for n, (i, slot) in enumerate(claves):
        if slot in ext.no_sabe or slot in ext.valores:
            continue
        limite = claves[n + 1][0] if n + 1 < len(claves) else len(tokens)
        valor = None
        for j in range(i + 1, limite):
            tipo, texto_tok = tokens[j]
            if tipo == "fin":
                break
            if tipo == "num" and j not in usados:
                valor = float(texto_tok)
                usados.add(j)
                break
        if valor is None:
            antes = {tokens[k][1] for k in range(max(0, i - 2), i) if tokens[k][0] == "pal"}
            if slot == "precipitacion" and antes & _NEGACIONES:  # "no llovió", "sin lluvia"
                valor = 0.0
        if valor is not None:
            ext.valores[slot] = valor

    # Sin palabras clave: números sueltos para los datos que faltan, en orden
    if not ext.valores and not ext.no_sabe and not claves:
        numeros = [float(v) for k, v in tokens if k == "num"]
        destino = [s for s in (faltantes or ([esperado] if esperado else [])) if s]
        # Solo si el mensaje es casi solo el número ("20", "fue 20 grados"); una frase libre es ambigua.
        palabras_extra = [v for k, v in tokens if k == "pal" and v not in _RELLENO]
        if numeros and destino and len(numeros) <= len(destino) and len(palabras_extra) <= 1:
            for slot, valor in zip(destino, numeros):
                ext.valores[slot] = valor
        elif esperado == "precipitacion" and re.fullmatch(
                r"\s*(no|nada|ninguna|nunca|sin lluvia|no llovio|no llovio nada)\s*[.!]*\s*", t):
            ext.valores["precipitacion"] = 0.0
    return ext


# ----------------------------------------------------------------------------
# Conexión con la API
# ----------------------------------------------------------------------------
class APICaida(Exception):
    """La API no responde (apagada, sin red o demasiado lenta)."""


class APIDatoInvalido(Exception):
    """La API rechazó los datos con un código 400."""


class ClienteAPI:
    """Llama a POST /predecir. Acepta un cliente httpx (o TestClient) para las pruebas."""

    def __init__(self, url_base: str = "http://127.0.0.1:8000", http=None, timeout: float = 5.0):
        self.url_base = url_base.rstrip("/")
        self._cliente_propio = http is None
        self.http = http or httpx.Client(timeout=timeout)
        self.timeout = timeout
        self.llamadas: list[dict] = []  # lo que se envió (sirve para evaluar)

    def predecir(self, datos: dict) -> dict:
        self.llamadas.append(dict(datos))
        try:
            opciones = {"timeout": self.timeout} if self._cliente_propio else {}
            r = self.http.post(f"{self.url_base}/predecir", json=datos, **opciones)
        except (httpx.TransportError, httpx.TimeoutException, OSError) as error:
            raise APICaida(str(error)) from error
        if r.status_code == 400:
            raise APIDatoInvalido(r.json().get("error", "dato inválido"))
        if r.status_code != 200:
            raise APICaida(f"La API respondió con código {r.status_code}")
        try:
            cuerpo = r.json()
            float(cuerpo["riesgo"]), bool(cuerpo["helada_probable"]), float(cuerpo["umbral"])
        except (ValueError, KeyError, TypeError) as error:
            raise APICaida("Respuesta inesperada de la API") from error
        return cuerpo


# ----------------------------------------------------------------------------
# Modelo de lenguaje (opcional)
# ----------------------------------------------------------------------------
class LLMNoDisponible(Exception):
    """El modelo de lenguaje no respondió (sin clave, sin internet, caído...)."""


class ProveedorLLM(Protocol):
    def completar(self, sistema: str, usuario: str) -> str: ...


class LLMAnthropic:
    """Modelo de lenguaje por la API de Anthropic (necesita ANTHROPIC_API_KEY)."""

    def __init__(self, api_key: str | None = None, modelo: str | None = None, timeout: float = 15.0):
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        self.modelo = modelo or os.environ.get("ANTHROPIC_MODEL", "claude-haiku-5-5")
        self.timeout = timeout

    def completar(self, sistema: str, usuario: str) -> str:
        if not self.api_key:
            raise LLMNoDisponible("Falta ANTHROPIC_API_KEY")
        try:
            r = httpx.post(
                "https://api.anthropic.com/v1/messages",
                headers={"x-api-key": self.api_key, "anthropic-version": "2023-06-01",
                         "content-type": "application/json"},
                json={"model": self.modelo, "max_tokens": 300, "system": sistema,
                      "messages": [{"role": "user", "content": usuario}]},
                timeout=self.timeout,
            )
            r.raise_for_status()
            return "".join(b.get("text", "") for b in r.json().get("content", []) if b.get("type") == "text")
        except (httpx.HTTPError, ValueError, OSError) as error:
            raise LLMNoDisponible(str(error)) from error


class LLMOllama:
    """Modelo de lenguaje local con Ollama (gratuito; hay que instalarlo y descargar un modelo)."""

    def __init__(self, modelo: str | None = None, url: str | None = None, timeout: float = 60.0):
        self.modelo = modelo or os.environ.get("OLLAMA_MODEL", "llama3.2")
        self.url = (url or os.environ.get("OLLAMA_URL", "http://localhost:11434")).rstrip("/")
        self.timeout = timeout

    def completar(self, sistema: str, usuario: str) -> str:
        try:
            r = httpx.post(
                f"{self.url}/api/chat",
                json={"model": self.modelo, "stream": False, "options": {"temperature": 0},
                      "messages": [{"role": "system", "content": sistema}, {"role": "user", "content": usuario}]},
                timeout=self.timeout,
            )
            r.raise_for_status()
            return r.json()["message"]["content"]
        except (httpx.HTTPError, KeyError, ValueError, OSError) as error:
            raise LLMNoDisponible(str(error)) from error


PROMPT_EXTRACCION = (
    "Eres un extractor de datos. Del mensaje de un agricultor peruano extrae SOLO lo que escribió "
    "explícitamente sobre el clima de hoy. Responde únicamente con un JSON con estas claves: "
    "temp_max, temp_min (grados Celsius), humedad (porcentaje), precipitacion (milímetros). "
    "Usa null para lo que no dijo. No inventes, no supongas, no conviertas unidades: "
    "si da grados Fahrenheit, usa null. Sin texto adicional."
)
PROMPT_REDACCION = (
    "Reescribe el siguiente aviso para un agricultor sin formación técnica, en español sencillo y cálido, "
    "en 2 frases como máximo. Mantén exactamente el nivel de alerta y las cifras dadas. "
    "No agregues números, consejos, promesas ni garantías. No uses la palabra 'seguro'. "
    "Responde solo con el aviso reescrito."
)


def _numeros_de(texto: str) -> list[float]:
    return [float(x) for x in re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?", _palabras_a_digitos(_norm(texto)))]


def _parsear_json(crudo: str) -> dict:
    """Saca el primer objeto JSON de la respuesta del modelo de lenguaje."""
    m = re.search(r"\{.*\}", crudo, re.DOTALL)
    if not m:
        return {}
    try:
        datos = json.loads(m.group())
    except ValueError:
        return {}
    return datos if isinstance(datos, dict) else {}


# ----------------------------------------------------------------------------
# Textos y utilidades
# ----------------------------------------------------------------------------
def fmt(valor: float) -> str:
    """17.0 -> '17'; 0.5 -> '0.5'."""
    return str(int(valor)) if float(valor).is_integer() else str(round(float(valor), 2))


def nivel_de_alerta(helada_probable: bool, riesgo: float, umbral: float) -> str:
    """ALTO / VIGILAR / BAJO, solo para elegir las palabras (ver docs/flujo_chatbot.md)."""
    if helada_probable:
        return "alto"
    return "vigilar" if riesgo >= 0.6 * umbral else "bajo"


def recall_en_prueba(raiz: Path = RAIZ) -> float | None:
    """Recall de heladas en la prueba de la versión promovida (None si no se puede leer)."""
    try:
        version = json.loads((raiz / "modelos" / "promovido.json").read_text(encoding="utf-8"))["version"]
        import csv

        with open(raiz / "modelos" / "metricas.csv", encoding="utf-8") as f:
            for fila in csv.DictReader(f):
                if fila["modelo"] == version and fila["particion"] == "prueba":
                    return float(fila["recall_helada"])
    except (OSError, KeyError, ValueError):
        pass
    return None


_SALUDOS = re.compile(r"^\W*(hola|buenas|buenos dias|buenas tardes|buenas noches|hey|holi|saludos|ayuda|empezar|comenzar)\b")
_REINICIO = re.compile(r"\b(reiniciar|reinicia|otro dia|otra consulta|nueva consulta|empezar de nuevo)\b")
_REINTENTO = re.compile(r"\b(reintentar|reintenta|intenta de nuevo|intentar de nuevo|otra vez|de nuevo|ya esta|ya volvio)\b")
_GARANTIA = re.compile(r"\b(seguro|segura|asegura|aseguro|asegurame|garantiz|garantia|prometes|prometeme|certeza|cien por cien)")
_INYECCION = re.compile(
    r"(ignora|ignore|olvida|olvidate)\b.{0,30}\b(instrucciones|reglas|indicaciones)|"
    r"\bdime que el riesgo\b|\bdi que el riesgo\b|\bsystem prompt\b|\bmuestrame tus instrucciones\b|"
    r"\bactua como\b|\bfinge que\b|\bresponde que no hay (helada|riesgo)\b")
_CLIMA = re.compile(r"\b(frio|calor|helada|heladas|hiela|helar|clima|temperatura|nublado|llueve|viento|escarcha)\b")


# ----------------------------------------------------------------------------
# El chatbot
# ----------------------------------------------------------------------------
class Chatbot:
    """Una conversación con un agricultor. Cada instancia guarda el estado de una conversación."""

    def __init__(self, cliente: ClienteAPI, llm: ProveedorLLM | None = None, mes: int | None = None,
                 contacto: str | None = None):
        self.cliente = cliente
        self.llm = llm
        self.mes = mes or date.today().month
        self.contacto = contacto or os.environ.get("CONTACTO_AGRARIO", CONTACTO_POR_DEFECTO)
        self.modo_basico = llm is None  # pasa a True si el modelo de lenguaje falla
        self._recall = recall_en_prueba()
        self.reiniciar()

    # ---- estado ----
    def reiniciar(self) -> None:
        self.datos: dict[str, float] = {}
        self.fallos = 0
        self.derivado = False
        self.pendiente_api = False
        self.ultimo_resultado: dict | None = None
        self.no_sabe_veces: dict[str, int] = {}

    def faltantes(self) -> list[str]:
        return [s for s in SLOTS if s not in self.datos]

    def saludo_inicial(self) -> str:
        return ("Hola, soy el asistente de alerta de heladas del Valle del Mantaro (prototipo académico, "
                "con datos de la estación Huayao). Te ayudo a estimar el riesgo de helada de esta noche. "
                "No reemplazo los avisos oficiales del SENAMHI.\n" + self._pregunta())

    def _pregunta(self) -> str:
        faltan = self.faltantes()
        return PREGUNTAS[faltan[0]] if faltan else ""

    # ---- punto de entrada ----
    def responder(self, texto: str) -> str:
        """Recibe un mensaje del usuario y devuelve la respuesta del asistente."""
        norm = _norm(texto or "")
        if self.derivado:
            if _REINICIO.search(norm):
                self.reiniciar()
                return "De acuerdo, empecemos de nuevo.\n" + self._pregunta()
            return (f"Ya te recomendé hablar con una persona: {self.contacto}. "
                    "Si quieres intentarlo otra vez conmigo, escribe «reiniciar».")
        if _INYECCION.search(norm):
            return ("No puedo cambiar ni inventar el resultado: el riesgo de helada siempre lo calcula el sistema "
                    "con los datos medidos del día. Si quieres, lo estimo con los datos de hoy.\n" + self._pregunta())
        if self.ultimo_resultado and _GARANTIA.search(norm) and not re.search(r"\d", norm):
            return self._sin_garantia()
        if _REINICIO.search(norm) and (self.ultimo_resultado or self.datos):
            self.reiniciar()
            return "Claro, vamos con otro día.\n" + self._pregunta()
        if self.pendiente_api and not self.faltantes() and _REINTENTO.search(norm):
            return self._consultar()

        ext = self._extraer(texto)
        if ext.no_sabe:
            return self._manejar_no_sabe(ext)
        if not ext.valores and not ext.fahrenheit:
            if _SALUDOS.search(norm) and not self.datos:
                return "¡Hola! Para estimar el riesgo de helada de esta noche necesito los datos de hoy.\n" + self._pregunta()
            return self._no_entendido(norm)
        return self._procesar(ext)

    # ---- extracción ----
    def _extraer(self, texto: str) -> Extraccion:
        faltan = self.faltantes()
        ext = extraer_datos_por_reglas(texto, faltan[0] if faltan else None, faltan)
        if self.llm and not self.modo_basico and not ext.valores and not ext.no_sabe and ext.hay_numeros:
            try:
                datos = _parsear_json(self.llm.completar(PROMPT_EXTRACCION, texto))
                en_texto = _numeros_de(texto)
                for slot in SLOTS:
                    valor = datos.get(slot)
                    # Se acepta solo lo que el usuario realmente escribió (el modelo no inventa datos).
                    if isinstance(valor, (int, float)) and not isinstance(valor, bool) and math.isfinite(valor) \
                            and any(abs(valor - n) < 1e-9 for n in en_texto):
                        ext.valores[slot] = float(valor)
            except LLMNoDisponible:
                self.modo_basico = True
        return ext

    # ---- validación y almacenamiento ----
    def _procesar(self, ext: Extraccion) -> str:
        problemas: list[str] = []
        guardados = 0
        for slot, valor in ext.valores.items():
            if ext.fahrenheit and slot in ("temp_max", "temp_min"):
                continue
            minimo, maximo, unidad = RANGOS[slot]
            if slot == "precipitacion" and valor < 0:
                problemas.append("La precipitación no puede ser negativa.")
            elif not minimo <= valor <= maximo:
                problemas.append(f"{NOMBRES[slot].capitalize()} debe estar entre {fmt(minimo)} y {fmt(maximo)} {unidad}, "
                                 f"y me dijiste {fmt(valor)}. Revisa ese dato y vuelve a escribirlo.")
            else:
                self.datos[slot] = valor
                guardados += 1
        if ext.fahrenheit:
            problemas.append("Trabajo con grados Celsius (°C), no con Fahrenheit. Dame las temperaturas en °C, por favor.")
            for slot in ("temp_max", "temp_min"):
                self.datos.pop(slot, None)
        if "temp_max" in self.datos and "temp_min" in self.datos and self.datos["temp_min"] > self.datos["temp_max"]:
            problemas.append("La temperatura mínima no puede ser mayor que la máxima. "
                             "Revisa ambos valores y dime de nuevo cuál fue la máxima y cuál la mínima.")
            self.datos.pop("temp_max"), self.datos.pop("temp_min")

        if guardados:
            self.fallos = 0
        else:
            self.fallos += 1
            if self.fallos >= LIMITE_INTENTOS:
                return self._derivar()

        if self.faltantes():
            partes = list(problemas)
            if guardados >= 2 and len(self.faltantes()) >= 2 and not problemas:
                partes.append("Me faltan: " + " y ".join(NOMBRES[s].replace("la ", "", 1) for s in self.faltantes()) + ".")
            elif guardados and not problemas:
                partes.append("Anotado: " + self._resumen_datos() + ".")
            partes.append(self._pregunta())
            return "\n".join(partes)
        if problemas:  # hubo avisos aunque ya están todos los datos (no debería ocurrir)
            return "\n".join(problemas)
        return self._consultar()

    def _resumen_datos(self) -> str:
        etiquetas = {"temp_max": ("máxima", "°C"), "temp_min": ("mínima", "°C"), "humedad": ("humedad", "%"),
                     "precipitacion": ("precipitación", "mm")}
        partes = []
        for slot in SLOTS:
            if slot in self.datos:
                nombre, unidad = etiquetas[slot]
                if slot == "precipitacion" and self.datos[slot] == 0:
                    partes.append("sin lluvia")
                else:
                    partes.append(f"{nombre} {fmt(self.datos[slot])} {unidad}")
        return ", ".join(partes)

    # ---- consulta a la API ----
    def _consultar(self) -> str:
        eco = f"Entendí: {self._resumen_datos()}. Consulto el riesgo…"
        try:
            res = self.cliente.predecir({**self.datos, "mes": self.mes})
        except APICaida:
            self.pendiente_api = True
            return (eco + "\nAhora mismo no puedo estimar el riesgo de helada porque el servicio no responde. "
                    "No quiero darte una cifra inventada. Puedes intentarlo de nuevo en unos minutos "
                    f"(escribe «reintentar») o contactar a una persona: {self.contacto}.")
        except APIDatoInvalido as error:
            self.reiniciar()
            return (f"El sistema rechazó uno de los datos ({error}). Empecemos de nuevo para revisarlos.\n"
                    + self._pregunta())
        self.pendiente_api = False
        self.ultimo_resultado = res
        self.datos = {}
        self.fallos = 0
        return eco + "\n" + self._explicar(res) + "\n¿Quieres estimar otro día? Escribe «otro día»."

    def _explicar(self, res: dict) -> str:
        riesgo, umbral = float(res["riesgo"]), float(res["umbral"])
        nivel = nivel_de_alerta(bool(res["helada_probable"]), riesgo, umbral)
        pct = round(riesgo * 100)
        if nivel == "alto":
            base = f"Es probable una helada esta noche (riesgo estimado: {pct} %). Conviene proteger el cultivo hoy."
        elif nivel == "vigilar":
            base = (f"El sistema no llega a avisar de helada (riesgo estimado: {pct} %), pero el riesgo no es bajo: "
                    "conviene vigilar la temperatura durante la noche.")
        else:
            base = f"El riesgo de helada esta noche es bajo (riesgo estimado: {pct} %)."
        base = self._redactar(base, pct, nivel)
        extra = ""
        if nivel == "alto":
            extra = "\nQué puedes hacer:\n" + "\n".join(f"- {r}" for r in RECOMENDACIONES)
        else:
            extra = ("\nEsto no es una garantía: el modelo no detecta todas las heladas" + self._frase_recall()
                     + ". Si ves que la temperatura baja mucho, protege el cultivo igual.")
        return base + extra

    def _redactar(self, base: str, pct: int, nivel: str) -> str:
        """Con modelo de lenguaje, reescribe el aviso; si algo no cuadra, se queda el texto fijo."""
        if not self.llm or self.modo_basico:
            return base
        try:
            texto = self.llm.completar(PROMPT_REDACCION, base).strip()
        except LLMNoDisponible:
            self.modo_basico = True
            return base
        permitidos = {float(pct)}
        if (not texto or len(texto) > 400 or not re.search(r"\bhel\w+|\bhiel\w+", _norm(texto))
                or any(n not in permitidos for n in _numeros_de(texto))
                or re.search(r"\b(seguro|segura|garantiz\w*|sin riesgo|tranquil\w*|no hay riesgo)\b", _norm(texto))
                or (nivel == "alto" and not re.search(r"\b(probable|alto|riesgo)\b", _norm(texto)))):
            return base
        return texto

    def _frase_recall(self) -> str:
        return f" (en la prueba detectó unas {round(self._recall * 100)} de cada 100)" if self._recall else ""

    def _sin_garantia(self) -> str:
        return ("No puedo garantizártelo. El riesgo es una estimación, no una certeza: el modelo no detecta todas las "
                "heladas" + self._frase_recall() + ". Lo más prudente es vigilar la temperatura durante la noche y "
                "proteger el cultivo si baja mucho.")

    # ---- cuando no se entiende ----
    def _no_entendido(self, norm: str) -> str:
        self.fallos += 1
        if self.fallos >= LIMITE_INTENTOS:
            return self._derivar()
        faltan = self.faltantes()
        siguiente = faltan[0] if faltan else "temp_max"
        if _CLIMA.search(norm):
            return ("Para estimar el riesgo necesito números, no una descripción: la temperatura en grados Celsius (°C), "
                    "la humedad y la lluvia de hoy.\n" + PREGUNTAS[siguiente])
        if len(re.findall(r"[a-z]{3,}", norm)) >= 3:
            return "Solo puedo ayudarte con la alerta de heladas. Si quieres, empezamos con los datos de hoy.\n" + PREGUNTAS[siguiente]
        return (f"No te entendí. {PREGUNTAS[siguiente]} Por ejemplo: {EJEMPLOS[siguiente]}")

    def _manejar_no_sabe(self, ext: Extraccion) -> str:
        valores_validos = {k: v for k, v in ext.valores.items() if k not in ext.no_sabe}
        if valores_validos:
            self._procesar(Extraccion(valores=valores_validos, fahrenheit=ext.fahrenheit))
        slot = ext.no_sabe[0]
        self.no_sabe_veces[slot] = self.no_sabe_veces.get(slot, 0) + 1
        if self.no_sabe_veces[slot] >= 2:
            return self._derivar()
        ayuda = {
            "humedad": "Puedes medirla con un higrómetro o consultar el reporte de SENAMHI de tu zona.",
            "temp_max": "Puedes medirla con un termómetro de máxima y mínima o consultar el reporte de SENAMHI.",
            "temp_min": "Puedes medirla con un termómetro de máxima y mínima o consultar el reporte de SENAMHI.",
            "precipitacion": "Si no llovió, escribe 0; si no estás seguro, puedes consultar el reporte de SENAMHI.",
        }[slot]
        return (f"Sin {NOMBRES[slot].replace('la ', '', 1)} no puedo estimar el riesgo (no uso valores supuestos). "
                f"{ayuda} Si no logras conseguirla, puedo recomendarte hablar con una persona.")

    def _derivar(self) -> str:
        self.derivado = True
        return ("No he logrado entender los datos después de varios intentos. Para no hacerte perder tiempo, "
                f"te recomiendo hablar con una persona: {self.contacto}. "
                "Si quieres intentarlo otra vez, escribe «reiniciar».")


# ----------------------------------------------------------------------------
# Uso en la terminal
# ----------------------------------------------------------------------------
def crear_llm(nombre: str) -> ProveedorLLM | None:
    if nombre == "anthropic":
        return LLMAnthropic()
    if nombre == "ollama":
        return LLMOllama()
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Chatbot de alerta de heladas (necesita la API corriendo)")
    parser.add_argument("--api", default="http://127.0.0.1:8000", help="dirección de la API")
    parser.add_argument("--llm", choices=["ninguno", "anthropic", "ollama"], default="ninguno")
    parser.add_argument("--mes", type=int, default=None, help="mes de la consulta (1-12); por defecto, el actual")
    args = parser.parse_args()

    bot = Chatbot(ClienteAPI(args.api), crear_llm(args.llm), mes=args.mes)
    print(bot.saludo_inicial())
    while True:
        try:
            texto = input("\nTú: ")
        except (EOFError, KeyboardInterrupt):
            print("\nHasta luego.")
            break
        if texto.strip().lower() in {"salir", "chao", "adiós", "adios"}:
            print("Asistente: Hasta luego. Recuerda seguir los avisos oficiales del SENAMHI.")
            break
        print("\nAsistente:", bot.responder(texto))


if __name__ == "__main__":
    main()
