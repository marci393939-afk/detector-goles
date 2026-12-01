import math
import re
import unicodedata
from io import BytesIO

from PIL import Image, ImageEnhance, ImageOps
import pytesseract
import requests
import streamlit as st


st.set_page_config(
    page_title="Detector de Goles (+2.5 / -2.5)",
    page_icon="⚽",
    layout="wide",
)

API_BASE_URL = "https://api.goal-api.com/v1"

UMBRAL_XG_MIN_OVER_25 = 2.65
UMBRAL_XG_MAX_UNDER_25 = 2.35
MAX_XG_TOTAL_REALISTA = 3.85
NUM_PARTIDOS_LOTE = 10

FACTOR_PAIS_NORM = {
    "espana": 0.99,
    "inglaterra": 1.03,
    "alemania": 1.05,
    "italia": 0.98,
    "francia": 1.00,
    "portugal": 1.00,
    "paises bajos": 1.05,
    "holanda": 1.05,
    "belgica": 1.02,
    "colombia": 0.97,
    "argentina": 0.96,
    "brasil": 0.98,
    "venezuela": 0.97,
    "chile": 0.99,
    "peru": 0.98,
    "uruguay": 0.97,
    "mexico": 1.00,
    "guatemala": 0.98,
    "estados unidos": 1.03,
    "eeuu": 1.03,
    "japon": 1.00,
    "corea del sur": 0.98,
    "australia": 1.03,
    "macedonia del norte": 0.99,
    "polonia": 1.00,
    "singapur": 1.04,
    "otro / general": 1.00,
}

TRADUCCION_PAIS_API = {
    "spain": "España",
    "england": "Inglaterra",
    "germany": "Alemania",
    "italy": "Italia",
    "france": "Francia",
    "portugal": "Portugal",
    "netherlands": "Países Bajos",
    "belgium": "Bélgica",
    "colombia": "Colombia",
    "argentina": "Argentina",
    "brazil": "Brasil",
    "venezuela": "Venezuela",
    "chile": "Chile",
    "peru": "Perú",
    "uruguay": "Uruguay",
    "mexico": "México",
    "guatemala": "Guatemala",
    "usa": "Estados Unidos",
    "united states": "Estados Unidos",
    "japan": "Japón",
    "south korea": "Corea del Sur",
    "australia": "Australia",
    "north macedonia": "Macedonia del Norte",
    "poland": "Polonia",
    "singapore": "Singapur",
    "bulgaria": "Bulgaria",
}

ALIAS_EQUIPOS = {
    "marsella": "Marseille",
    "olympique marsella": "Marseille",
    "olympique de marsella": "Marseille",
    "psg": "Paris Saint Germain",
    "paris sg": "Paris Saint Germain",
    "bayern": "Bayern Munich",
    "bayern munich": "Bayern Munich",
    "inter": "Inter",
    "inter milan": "Inter",
    "ac milan": "AC Milan",
    "milan": "AC Milan",
    "atletico": "Atletico Madrid",
    "atletico madrid": "Atletico Madrid",
    "atletico de madrid": "Atletico Madrid",
    "athletic": "Athletic Club",
    "athletic bilbao": "Athletic Club",
    "betis": "Real Betis",
    "celta": "Celta Vigo",
    "celta de vigo": "Celta Vigo",
    "espanyol": "Espanyol",
    "espanol": "Espanyol",
    "sevilla": "Sevilla",
    "barcelona": "Barcelona",
    "fc barcelona": "Barcelona",
    "real madrid": "Real Madrid",
    "manchester utd": "Manchester United",
    "manchester united": "Manchester United",
    "manchester city": "Manchester City",
    "newcastle": "Newcastle",
    "tottenham": "Tottenham",
    "sporting": "Sporting CP",
    "sporting lisboa": "Sporting CP",
    "oporto": "FC Porto",
    "porto": "FC Porto",
    "benfica": "Benfica",
    "estrasburgo": "Strasbourg",
    "niza": "Nice",
    "lyon": "Lyon",
    "monaco": "Monaco",
    "lille": "Lille",
    "colonia": "FC Koln",
    "maguncia": "FSV Mainz 05",
    "friburgo": "SC Freiburg",
    "eintracht": "Eintracht Frankfurt",
    "dortmund": "Borussia Dortmund",
    "borussia dortmund": "Borussia Dortmund",
    "leverkusen": "Bayer Leverkusen",
    "napoles": "Napoli",
    "napoli": "Napoli",
    "juventus": "Juventus",
    "roma": "AS Roma",
    "lazio": "Lazio",
    "fiorentina": "Fiorentina",
    "coquimbo": "Coquimbo Unido",
    "limache": "Deportes Limache",
    "coban imperial": "Coban Imperial",
    "csd coban imperial": "Coban Imperial",
}

PALABRAS_RUIDO = {
    "TIEMPO",
    "STREAM",
    "ANUNCIO",
    "CUOTAS",
    "H2H",
    "CLASIFICACION",
    "ALINEACIONES",
    "ESTAD",
    "ESTADIS",
    "DIRECTO",
    "PREPARTIDO",
    "PROXIMO GOL",
    "MAS DE/MENOS DE",
    "AMBOS",
    "FLASHSCORE",
    "PARTIDO",
    "PARTIDOS",
    "PARTICOS",
    "RESUMEN",
    "ESTADISTICAS",
    "BET>",
    "BET365",
    "SPORTIUM",
    "1XBET",
    "WINAMAX",
    "APUESTA EN",
    "DISPONIBLES",
    "JORNADA",
    "NUEVA VENTANA",
    "PREMIER LEAGUE",
    "HANDICAP ASIATICO",
    "HACER UNA APUESTA",
    "CASA DE APUESTAS",
    "DOBLE OPORTUNID",
    "RESULTADO EXACTO",
    "MAS SELECCIONES",
    "MÁS SELECCIONES",
    "ULTIMOS PARTIDOS",
    "MOSTRAR MAS PARTIDOS",
    "TRAS PRORR",
    "LOCAR",
    "VISITANTE",
    "GLTIMOS",
    "PARTIOOS",
    "COPAN",
    "CASA",
    "GLINMOS",
    "MUSEIIC",
    "MUNA",
    "ONT",
    "ARO",
    "MESTER",
    "PACETSBS",
    "AACTIOOS",
    "WWITTE",
    "RAMA",
    "WROTE",
    "BUR",
    "NACIORET",
    "PETES",
}

VALORES_POR_DEFECTO = {
    "pais_local_txt": "",
    "pais_visitante_txt": "",
    "gf_local_10": 1.40,
    "gc_local_10": 1.25,
    "gf_vis_10": 1.30,
    "gc_vis_10": 1.25,
    "pct_over_local_10": 50.0,
    "pct_under_local_10": 50.0,
    "pct_over_vis_10": 50.0,
    "pct_under_vis_10": 50.0,
    "goles_h2h_prom": 2.50,
    "usar_h2h": False,
    "cuota_over_25_txt": "",
    "cuota_under_25_txt": "",
    "cuota_empate_txt": "",
    "api_info_msg": "",
    "api_warn_msg": "",
}


def parsear_cuota(texto: str) -> float | None:
    if not texto or not texto.strip():
        return None
    limpio = texto.strip().replace(",", ".")
    try:
        valor = float(limpio)
        return valor if valor > 1.01 else None
    except ValueError:
        return None


def normalizar_texto(texto: str) -> str:
    sin_tildes = "".join(
        c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn"
    )
    return re.sub(r"\s+", " ", sin_tildes).strip().lower()


def formatear_pais_detectado(pais_api: str | None) -> str:
    if not pais_api or not pais_api.strip():
        return ""
    limpio = pais_api.strip()
    clave = normalizar_texto(limpio)
    return TRADUCCION
