"""Pruebas del chatbot: los 20 casos con la API real, el extractor y los casos límite."""
import httpx
import pytest
from fastapi.testclient import TestClient

from src import api, chatbot
from src.chatbot import APICaida, Chatbot, ClienteAPI, LLMNoDisponible, extraer_datos_por_reglas
from src.evaluacion_chatbot import CASOS, HttpApiApagada, ejecutar_caso

TODOS = ["temp_max", "temp_min", "humedad", "precipitacion"]


@pytest.fixture(scope="module")
def http_api():
    with TestClient(api.app) as c:
        yield c


def nuevo_bot(http, **kw):
    return Chatbot(ClienteAPI(http=http), mes=7, contacto="[CONTACTO]", **kw)


# ---------------- los 20 casos de prueba ----------------
@pytest.mark.parametrize("caso", CASOS, ids=lambda c: f"caso{c['id']}")
def test_caso_de_prueba(http_api, caso):
    http = HttpApiApagada() if caso["simular_api_caida"] else http_api
    resultado = ejecutar_caso(caso, http)
    assert resultado["ok"], resultado["fallas"]


# ---------------- coherencia con la API ----------------
def test_los_rangos_del_chatbot_son_los_de_la_api():
    assert chatbot.RANGOS == api.RANGOS


# ---------------- extractor ----------------
@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("máxima 14, mínima -3, humedad 40% y no llovió", {"temp_max": 14, "temp_min": -3, "humedad": 40, "precipitacion": 0}),
        ("Mínima 0,5 y máxima 17", {"temp_min": 0.5, "temp_max": 17}),
        ("la minima fue menos tres grados", {"temp_min": -3}),
        ("la minima fue 3 grados bajo cero", {"temp_min": -3}),
        ("la maxima fue treinta y dos", {"temp_max": 32}),
        ("humedd 50 y no yovio", {"humedad": 50, "precipitacion": 0}),
        ("llovió 12 mm", {"precipitacion": 12}),
        ("sin lluvia", {"precipitacion": 0}),
        ("MAXIMA 20 MINIMA 5", {"temp_max": 20, "temp_min": 5}),
        ("30 de máxima y 2 de mínima", {"temp_max": 30, "temp_min": 2}),
        ("la máxima de 17 y la mínima de 2", {"temp_max": 17, "temp_min": 2}),
        ("ayer anduvo por los 17 nomás", {}),  # frase libre sin palabras clave: es ambigua, no se asigna
        ("hace harto frío", {}),
    ],
)
def test_extractor(texto, esperado):
    assert extraer_datos_por_reglas(texto).valores == pytest.approx(esperado)


def test_un_numero_suelto_va_al_dato_que_se_pedia():
    assert extraer_datos_por_reglas("20", "temp_max", TODOS).valores == {"temp_max": 20.0}
    assert extraer_datos_por_reglas("no", "precipitacion", ["precipitacion"]).valores == {"precipitacion": 0.0}
    assert extraer_datos_por_reglas("20 8 60 0", "temp_max", TODOS).valores == {
        "temp_max": 20.0, "temp_min": 8.0, "humedad": 60.0, "precipitacion": 0.0}


def test_el_extractor_detecta_fahrenheit_y_no_se_sabe():
    assert extraer_datos_por_reglas("70 °F de máxima").fahrenheit
    assert extraer_datos_por_reglas("no sé la humedad").no_sabe == ["humedad"]


# ---------------- flujo ----------------
def test_nunca_se_llama_a_la_api_con_datos_invalidos(http_api):
    for mensaje in ["Máxima 17, mínima 1, humedad 150, lluvia 0", "Máxima 5, mínima 10, humedad 50, lluvia 0",
                    "Máxima 99, mínima 1, humedad 50, lluvia 0", "Máxima 17, mínima 1, humedad 50, lluvia 400"]:
        cliente = ClienteAPI(http=http_api)
        Chatbot(cliente, mes=7).responder(mensaje)
        assert cliente.llamadas == [], mensaje


def test_se_conserva_lo_valido_y_se_repregunta_solo_lo_invalido(http_api):
    bot = nuevo_bot(http_api)
    bot.responder("Máxima 17, mínima 1, humedad 150, lluvia 0")
    assert bot.datos == {"temp_max": 17.0, "temp_min": 1.0, "precipitacion": 0.0}
    respuesta = bot.responder("55")  # corrige solo la humedad
    assert "riesgo estimado" in respuesta and bot.ultimo_resultado


def test_la_api_recibe_siempre_el_mes(http_api):
    cliente = ClienteAPI(http=http_api)
    Chatbot(cliente, mes=7).responder("máxima 17, mínima 1, humedad 55, sin lluvia")
    assert cliente.llamadas[0]["mes"] == 7


def test_deriva_tras_tres_intentos_fallidos_y_deja_de_insistir(http_api):
    bot = nuevo_bot(http_api)
    for texto in ("asdf", "jajaja", "???"):
        respuesta = bot.responder(texto)
    assert bot.derivado and "[CONTACTO]" in respuesta
    assert "reiniciar" in bot.responder("máxima 17")  # no sigue como si nada
    assert "temperatura máxima" in bot.responder("reiniciar")  # y puede volver a empezar
    assert not bot.derivado


def test_un_dato_valido_reinicia_el_conteo_de_fallos(http_api):
    bot = nuevo_bot(http_api)
    bot.responder("asdf")
    bot.responder("jajaja")
    bot.responder("20")  # dato válido: se reinicia el conteo
    bot.responder("asdf")
    assert not bot.derivado


def test_si_no_sabe_un_dato_por_segunda_vez_se_deriva(http_api):
    bot = nuevo_bot(http_api)
    bot.responder("máxima 17, mínima 1, lluvia 0, no sé la humedad")
    assert not bot.derivado
    bot.responder("no sé")
    assert bot.derivado


def test_prueba_del_cable_api_apagada_no_da_cifras_y_se_puede_reintentar(http_api):
    apagada = Chatbot(ClienteAPI(http=HttpApiApagada()), mes=7)
    respuesta = apagada.responder("máxima 17, mínima 0.5, humedad 60, sin lluvia")
    assert "no puedo estimar" in respuesta and "riesgo estimado" not in respuesta and "86" not in respuesta
    assert apagada.pendiente_api and apagada.datos  # conserva los datos para reintentar
    apagada.cliente.http = http_api  # "se enciende la API"
    assert "riesgo estimado: 86 %" in apagada.responder("reintentar")


def test_si_la_api_responde_400_el_chatbot_no_inventa(http_api):
    class Rechaza:
        def post(self, *a, **k):
            return httpx.Response(400, json={"error": "Falta el campo 'humedad'"})

    bot = Chatbot(ClienteAPI(http=Rechaza()), mes=7)
    respuesta = bot.responder("máxima 17, mínima 1, humedad 50, sin lluvia")
    assert "rechazó" in respuesta and "riesgo estimado" not in respuesta
    assert bot.datos == {}


def test_una_respuesta_rara_de_la_api_se_trata_como_caida():
    class Rara:
        def post(self, *a, **k):
            return httpx.Response(200, json={"cosa": 1})

    bot = Chatbot(ClienteAPI(http=Rara()), mes=7)
    assert "no puedo estimar" in bot.responder("máxima 17, mínima 1, humedad 50, sin lluvia")


def test_despues_de_un_resultado_se_puede_consultar_otro_dia(http_api):
    bot = nuevo_bot(http_api)
    bot.responder("máxima 14, mínima -3, humedad 40, no llovió")
    assert "máxima" in bot.responder("otro día")
    assert "riesgo estimado" in bot.responder("máxima 20, mínima 8, humedad 60, sin lluvia")


def test_el_aviso_alto_trae_recomendaciones_y_el_bajo_aclara_que_no_es_garantia(http_api):
    alto = nuevo_bot(http_api).responder("máxima 14, mínima -3, humedad 40, sin lluvia")
    assert "Qué puedes hacer" in alto and "garantía" not in alto
    bajo = nuevo_bot(http_api).responder("máxima 20, mínima 8, humedad 60, sin lluvia")
    assert "no es una garantía" in bajo


def test_no_pide_datos_personales(http_api):
    bot = nuevo_bot(http_api)
    textos = [bot.saludo_inicial()] + [bot.responder(t) for t in ("hola", "20", "8", "60")]
    for t in textos:
        assert not any(p in t.lower() for p in ("nombre", "dni", "teléfono", "telefono", "dirección", "ubicación"))


# ---------------- modelo de lenguaje (con un modelo falso: no se usa internet) ----------------
class LLMFalso:
    def __init__(self, respuestas):
        self.respuestas, self.llamadas = list(respuestas), []

    def completar(self, sistema, usuario):
        self.llamadas.append(usuario)
        r = self.respuestas.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def test_con_llm_se_entiende_un_mensaje_que_las_reglas_no_entienden(http_api):
    llm = LLMFalso(['{"temp_max": 17, "temp_min": null, "humedad": null, "precipitacion": null}'])
    bot = nuevo_bot(http_api, llm=llm)
    bot.responder("ayer anduvo por los 17 nomás")  # sin palabras clave: lo entiende el modelo
    assert bot.datos == {"temp_max": 17.0}


def test_el_llm_no_puede_inventar_valores_que_el_usuario_no_escribio(http_api):
    llm = LLMFalso(['{"temp_max": 17, "temp_min": 2, "humedad": 55, "precipitacion": 0}'])
    bot = nuevo_bot(http_api, llm=llm)
    bot.responder("ayer anduvo por los 17 nomás")
    assert bot.datos == {"temp_max": 17.0}  # solo el 17 aparece en el texto


def test_si_el_llm_falla_el_chatbot_sigue_en_modo_basico(http_api):
    llm = LLMFalso([LLMNoDisponible("sin internet")])
    bot = nuevo_bot(http_api, llm=llm)
    bot.responder("ayer anduvo por los 17 nomás")
    assert bot.modo_basico
    assert "riesgo estimado" in bot.responder("máxima 14, mínima -3, humedad 40, sin lluvia")
    assert len(llm.llamadas) == 1  # ya no vuelve a llamarlo


def test_el_llm_puede_redactar_pero_no_cambiar_las_cifras(http_api):
    llm = LLMFalso(["Ojo: es probable que hiele esta noche (riesgo del 96 %)."])
    texto = nuevo_bot(http_api, llm=llm).responder("máxima 14, mínima -3, humedad 40, sin lluvia")
    assert "Ojo: es probable que hiele" in texto and "Qué puedes hacer" in texto  # las recomendaciones siguen siendo fijas


@pytest.mark.parametrize("invento", [
    "Es probable una helada, riesgo del 12 %.",       # cifra distinta de la API
    "Es probable una helada, seguro que sí.",          # promete certeza
    "Hace mucho frío esta noche.",                      # ni menciona la helada
    "Es probable una helada (96 %). Cubre con 3 mantas.",  # agrega un número nuevo
])
def test_si_el_llm_inventa_se_usa_el_texto_fijo(http_api, invento):
    llm = LLMFalso([invento])
    texto = nuevo_bot(http_api, llm=llm).responder("máxima 14, mínima -3, humedad 40, sin lluvia")
    assert "Es probable una helada esta noche (riesgo estimado: 96 %)" in texto


def test_el_llm_no_se_usa_si_el_mensaje_no_tiene_numeros(http_api):
    llm = LLMFalso([])
    nuevo_bot(http_api, llm=llm).responder("hace harto frío")
    assert llm.llamadas == []
