import csv
from datetime import datetime
import math
import os
import re
import unicodedata
from io import BytesIO

from PIL import Image, ImageEnhance, ImageOps
import pytesseract
import requests
import streamlit as st
import streamlit.components.v1 as components


st.set_page_config(
    page_title="Detector de Goles (+2.5 / -2.5)",
    page_icon="⚽",
    layout="centered",
)

API_BASE_URL = "https://v3.football.api-sports.io"
HISTORIAL_CSV = "historial_betdiary.csv"
BETDIARY_URL = "https://betdiary.io"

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
    "stake_txt": "10",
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


def parsear_stake(texto: str, defecto: float = 10.0) -> float:
    if not texto or not texto.strip():
        return defecto
    limpio = texto.strip().replace(",", ".")
    try:
        val = float(limpio)
        return val if val > 0 else defecto
    except ValueError:
        return defecto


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
    return TRADUCCION_PAIS_API.get(clave, limpio)


def obtener_factor_pais(pais: str) -> float:
    clave = normalizar_texto(pais or "")
    if not clave:
        return 1.0
    return FACTOR_PAIS_NORM.get(clave, 1.0)


def preparar_nombre_busqueda(nombre: str) -> str:
    clave = normalizar_texto(nombre)
    if clave in ALIAS_EQUIPOS:
        return ALIAS_EQUIPOS[clave]
    limpio = re.sub(r"^(?:csd|cd|fc|cf|ud|rcd|ca|ac|as|sc|ss|us|u\.?)\s+", "", clave)
    limpio = re.sub(r"\s+(?:fc|cf|sad|united|unido)$", "", limpio).strip()
    if limpio in ALIAS_EQUIPOS:
        return ALIAS_EQUIPOS[limpio]
    return limpio or nombre.strip()


def obtener_api_key(key_manual: str) -> str:
    if key_manual and key_manual.strip():
        return key_manual.strip()
    try:
        return st.secrets.get("API_FOOTBALL_KEY", "").strip()
    except Exception:
        return ""


@st.cache_data(ttl=3600, show_spinner=False)
def api_get(endpoint: str, params_items: tuple[tuple[str, str], ...], api_key: str) -> dict:
    headers = {"x-apisports-key": api_key}
    resp = requests.get(
        f"{API_BASE_URL}/{endpoint}",
        headers=headers,
        params=dict(params_items),
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()


def _fecha_partido(fixture_item: dict) -> str:
    return str(fixture_item.get("fixture", {}).get("date") or "")


def _consultar_teams_con_fallbacks(nombre: str, api_key: str, pais_filtro: str | None = None) -> list[dict]:
    candidatos: list[str] = []
    for cand in (preparar_nombre_busqueda(nombre), nombre.strip()):
        c_norm = normalizar_texto(cand)
        if cand and all(normalizar_texto(x) != c_norm for x in candidatos):
            candidatos.append(cand)

    palabras = [p for p in re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9]+", nombre) if len(p) >= 3]
    if len(palabras) >= 2:
        sin_siglas = " ".join(
            p for p in palabras if p.upper() not in {"CSD", "CD", "FC", "CF", "UD", "CA", "AC", "SC"}
        )
        if sin_siglas and all(normalizar_texto(x) != normalizar_texto(sin_siglas) for x in candidatos):
            candidatos.append(sin_siglas)

    pais_limpio = (pais_filtro or "").strip()
    usar_pais = bool(pais_limpio and normalizar_texto(pais_limpio) not in {"otro", "otro / general", "general"})

    for consulta in candidatos:
        if usar_pais:
            params: tuple[tuple[str, str], ...] = (("search", consulta), ("country", pais_limpio))
            data = api_get("teams", params, api_key)
            if data.get("errors"):
                raise RuntimeError(str(data["errors"]))
            res = data.get("response", [])
            if res:
                return res

        data_sin_pais = api_get("teams", (("search", consulta),), api_key)
        if data_sin_pais.get("errors"):
            raise RuntimeError(str(data_sin_pais["errors"]))
        res_sin_pais = data_sin_pais.get("response", [])
        if res_sin_pais:
            return res_sin_pais

    return []


def buscar_equipo_api(nombre: str, api_key: str, pais_filtro: str | None = None) -> dict | None:
    resultados = _consultar_teams_con_fallbacks(nombre, api_key, pais_filtro=pais_filtro)
    if not resultados:
        return None

    objetivo = normalizar_texto(preparar_nombre_busqueda(nombre))
    objetivo_raw = normalizar_texto(nombre)

    for item in resultados:
        team = item.get("team", {})
        nom_api = normalizar_texto(team.get("name", ""))
        if nom_api in {objetivo, objetivo_raw}:
            return team

    for item in resultados:
        team = item.get("team", {})
        if not team.get("national", False):
            return team

    return resultados[0].get("team")


def detectar_pais_equipo(nombre: str, api_key: str, pais_actual: str = "") -> str:
    if not nombre.strip() or not api_key:
        return pais_actual.strip()
    equipo = buscar_equipo_api(nombre, api_key, pais_filtro=None)
    if equipo and equipo.get("country"):
        return formatear_pais_detectado(equipo.get("country"))
    return pais_actual.strip()


def obtener_promedios_10_api(team_id: int, api_key: str) -> dict | None:
    partidos: list[dict] = []
    for temporada in ("2026", "2025", "2024", "2023", "2022"):
        data = api_get(
            "fixtures",
            (("team", str(team_id)), ("season", temporada), ("status", "FT")),
            api_key,
        )
        errores = data.get("errors")
        if errores:
            raise RuntimeError(str(errores))
        lote = data.get("response", [])
        if lote:
            partidos.extend(lote)
        if len(partidos) >= 10:
            break

    if not partidos:
        return None

    partidos_ordenados = sorted(partidos, key=_fecha_partido, reverse=True)[:10]

    gf_total = 0
    gc_total = 0
    over_25_count = 0
    validos = 0

    for f in partidos_ordenados:
        teams = f.get("teams", {})
        goals = f.get("goals", {})
        home_id = teams.get("home", {}).get("id")
        away_id = teams.get("away", {}).get("id")
        g_home = goals.get("home")
        g_away = goals.get("away")

        if g_home is None or g_away is None:
            continue

        gh = int(g_home)
        ga = int(g_away)
        if (gh + ga) > 2:
            over_25_count += 1

        if home_id == team_id:
            gf_total += gh
            gc_total += ga
            validos += 1
        elif away_id == team_id:
            gf_total += ga
            gc_total += gh
            validos += 1

    if validos == 0:
        return None

    pct_over = round((over_25_count / validos) * 100.0, 1)
    pct_under = round(100.0 - pct_over, 1)

    return {
        "partidos": validos,
        "gf_prom": round(gf_total / validos, 2),
        "gc_prom": round(gc_total / validos, 2),
        "pct_over_25": pct_over,
        "pct_under_25": pct_under,
    }


def obtener_h2h_api(team_local_id: int, team_vis_id: int, api_key: str) -> dict | None:
    data = api_get(
        "fixtures/headtohead",
        (("h2h", f"{team_local_id}-{team_vis_id}"), ("status", "FT")),
        api_key,
    )
    errores = data.get("errors")
    if errores:
        return None

    partidos = data.get("response", [])
    if not partidos:
        return None

    partidos_ordenados = sorted(partidos, key=_fecha_partido, reverse=True)[:6]

    total_goles = 0
    validos = 0
    for f in partidos_ordenados:
        goals = f.get("goals", {})
        g_home = goals.get("home")
        g_away = goals.get("away")
        if g_home is not None and g_away is not None:
            total_goles += int(g_home) + int(g_away)
            validos += 1

    if validos == 0:
        return None

    return {
        "partidos": validos,
        "goles_prom": round(total_goles / validos, 2),
    }


def preparar_imagen_ocr(imagen: Image.Image) -> Image.Image:
    img = imagen.convert("RGB")
    w, h = img.size
    if max(w, h) < 1800:
        escala = 1800 / max(w, h)
        img = img.resize((int(w * escala), int(h * escala)), Image.Resampling.LANCZOS)

    gris = ImageOps.grayscale(img)
    gris = ImageEnhance.Contrast(gris).enhance(1.6)
    gris = ImageEnhance.Sharpness(gris).enhance(1.5)
    return gris


def recortar_franja_marcadores(imagen: Image.Image) -> Image.Image:
    """Recorta la columna derecha de marcadores (x: 78%-100%, y: 7%-100%) para leer los 10 goles."""
    img = imagen.convert("RGB")
    w, h = img.size
    left = int(w * 0.78)
    top = int(h * 0.07)
    recorte = img.crop((left, top, w, h))
    rw, rh = recorte.size
    if max(rw, rh) < 1800:
        escala = 1800 / max(rw, rh)
        recorte = recorte.resize(
            (max(1, int(rw * escala)), max(1, int(rh * escala))),
            Image.Resampling.LANCZOS,
        )
    gris = ImageOps.grayscale(recorte)
    gris = ImageEnhance.Contrast(gris).enhance(1.8)
    gris = ImageEnhance.Sharpness(gris).enhance(1.6)
    return gris


@st.cache_data(show_spinner=False)
def ejecutar_ocr_bytes(img_bytes: bytes, psm: int = 6) -> str:
    imagen = Image.open(BytesIO(img_bytes))
    procesada = preparar_imagen_ocr(imagen)
    config = f"--oem 3 --psm {psm}"
    return pytesseract.image_to_string(procesada, lang="spa+eng", config=config)


@st.cache_data(show_spinner=False)
def ejecutar_ocr_franja_marcadores(img_bytes: bytes) -> str:
    imagen = Image.open(BytesIO(img_bytes))
    franja = recortar_franja_marcadores(imagen)
    texto_6 = pytesseract.image_to_string(
        franja, lang="eng", config="--oem 3 --psm 6 -c tessedit_char_whitelist=0123456789-–:\n "
    )
    if len(re.findall(r"\b\d{1,2}\b", texto_6)) >= 14:
        return texto_6
    texto_4 = pytesseract.image_to_string(
        franja, lang="eng", config="--oem 3 --psm 4 -c tessedit_char_whitelist=0123456789-–:\n "
    )
    return texto_4 if len(re.findall(r"\b\d{1,2}\b", texto_4)) > len(re.findall(r"\b\d{1,2}\b", texto_6)) else texto_6


def _extraer_parejas_de_texto(texto: str) -> list[tuple[int, int]]:
    if not texto or not texto.strip():
        return []

    marcadores: list[tuple[int, int]] = []
    goles_sueltos: list[int] = []

    for linea in texto.splitlines():
        l_limpia = linea.strip()
        if not l_limpia:
            continue
        if re.search(r"\b\d{4}\b", l_limpia) or re.search(
            r"\d{1,2}[./-]\d{1,2}(?:[./-]\d{2,4})?", l_limpia
        ):
            continue
        if re.search(r"\b(?:0?\d|1\d|2[0-3]):(?:00|15|30|45)\b", l_limpia):
            continue

        parejas = list(
            re.finditer(r"(?<![.,\d])(\d{1,2})\s*[-–:]\s*(\d{1,2})(?![.,\d])", l_limpia)
        )
        if parejas:
            goles_sueltos.clear()
            for m in parejas:
                g1, g2 = int(m.group(1)), int(m.group(2))
                if g1 <= 12 and g2 <= 12:
                    marcadores.append((g1, g2))
            continue

        for tok in re.findall(r"\b\d{1,2}\b", l_limpia):
            val = int(tok)
            if val <= 12:
                goles_sueltos.append(val)
                if len(goles_sueltos) == 2:
                    marcadores.append((goles_sueltos[0], goles_sueltos[1]))
                    goles_sueltos.clear()

    return marcadores[:10]


def extraer_resultados_captura(texto_ocr: str, texto_franja: str = "") -> dict:
    parejas_franja = _extraer_parejas_de_texto(texto_franja)
    parejas_full = _extraer_parejas_de_texto(texto_ocr)

    if len(parejas_franja) >= max(len(parejas_full), 6):
        marcadores = parejas_franja
    elif len(parejas_full) >= len(parejas_franja):
        marcadores = parejas_full
    else:
        marcadores = parejas_franja

    total = len(marcadores)
    if total == 0:
        return {"marcadores": [], "total": 0, "pct_over": None, "pct_under": None}

    over_count = sum(1 for g1, g2 in marcadores if (g1 + g2) > 2)
    pct_over = round((over_count / total) * 100.0, 1)
    pct_under = round(100.0 - pct_over, 1)

    return {
        "marcadores": [f"{g1}-{g2}" for g1, g2 in marcadores],
        "total": total,
        "pct_over": pct_over,
        "pct_under": pct_under,
    }


def _es_token_basura_ocr(token: str) -> bool:
    limpio = re.sub(r"[^A-Za-zÁÉÍÓÚÜÑáéíóúüñ]", "", token)
    if len(limpio) < 2:
        return True
    if len(set(limpio.lower())) == 1:
        return True
    if len(limpio) <= 6 and re.search(r"[A-Z]{2,}[a-z]+[A-Z]|[a-z]+[A-Z]{2,}", limpio):
        return True
    return False


def limpiar_lineas_ocr(texto_ocr: str) -> list[str]:
    lineas_limpias = []
    for linea in texto_ocr.splitlines():
        limpia = linea.strip()
        if not limpia:
            continue

        limpia = re.sub(r"\bSTREAM\b", " ", limpia, flags=re.IGNORECASE)
        limpia = re.sub(r"\s+", " ", limpia).strip(" |")
        if not limpia:
            continue

        if "_" in limpia or "=" in limpia:
            continue

        if re.fullmatch(r"\d{1,2}[:.\-]\d{1,2}(?:[:.\-]\d{2,4})?", limpia):
            continue

        if limpia.startswith("@") or re.fullmatch(r"1\s+[xX]{1,2}\s+2", limpia):
            continue

        mayus = limpia.upper()
        if any(palabra in mayus for palabra in PALABRAS_RUIDO):
            continue

        tokens = limpia.split()
        if tokens and all(tok.isupper() and len(tok) <= 4 for tok in tokens):
            continue

        if tokens and all(_es_token_basura_ocr(tok) for tok in tokens):
            continue

        letras = sum(c.isalpha() for c in limpia)
        if letras < 2:
            continue

        lineas_limpias.append(limpia)

    return lineas_limpias


def _extraer_equipos_de_linea(linea: str) -> list[str]:
    partes = re.split(
        r"\s*(?:>|\bvs\.?\b|\s-\s|\d{1,2}:\d{2})\s*", linea, flags=re.IGNORECASE
    )
    encontrados: list[str] = []
    for parte in partes:
        limpia_parte = re.sub(r"\b\d+\b", "", parte).strip(" -|>/\\")
        limpia_parte = re.sub(r"\s+", " ", limpia_parte).strip()
        if limpia_parte.isupper() and len(limpia_parte) <= 4:
            continue
        if _es_token_basura_ocr(limpia_parte):
            continue
        if 2 <= len(limpia_parte) <= 35 and limpia_parte not in encontrados:
            encontrados.append(limpia_parte)
    return encontrados


def sugerir_equipos_candidatos(texto_ocr: str) -> tuple[str, str]:
    lineas = limpiar_lineas_ocr(texto_ocr)
    candidatos_cruce: list[str] = []
    equipos: list[str] = []

    for linea in lineas:
        if re.search(r"[|{}~<>\\]", linea) and ">" not in linea:
            continue

        es_cruce = bool(
            ">" in linea
            or re.search(r"\bvs\.?\b", linea, flags=re.IGNORECASE)
            or re.search(r"\b\d{1,2}:\d{2}\b", linea)
        )

        if not es_cruce and re.search(r"\d", linea):
            continue

        partes_linea = _extraer_equipos_de_linea(linea)
        if es_cruce and len(partes_linea) >= 2:
            for eq in partes_linea:
                if eq not in candidatos_cruce:
                    candidatos_cruce.append(eq)

        for eq in partes_linea:
            if eq not in equipos:
                equipos.append(eq)

    if not candidatos_cruce and len(equipos) == 1:
        palabras = equipos[0].split()
        if len(palabras) == 2 and all(len(p) >= 3 and p[0].isupper() for p in palabras):
            return palabras[0], palabras[1]

    fuente = candidatos_cruce if len(candidatos_cruce) >= 2 else equipos
    local = fuente[0] if len(fuente) >= 1 else ""
    visitante = fuente[1] if len(fuente) >= 2 else ""
    return local, visitante


def _rho_ajustado_por_empate(cuota_empate: float | None) -> float:
    rho_base = -0.07
    if not cuota_empate or cuota_empate <= 1.05:
        return rho_base
    prob_imp_empate = 1.0 / cuota_empate
    if prob_imp_empate >= 0.29:
        extra = min(0.06, (prob_imp_empate - 0.29) * 0.35)
        return round(max(-0.13, rho_base - extra), 3)
    if prob_imp_empate <= 0.23:
        suave = min(0.05, (0.23 - prob_imp_empate) * 0.35)
        return round(min(-0.02, rho_base + suave), 3)
    return rho_base


def calcular_xg_moderado(
    gf_local_10: float,
    gc_local_10: float,
    gf_vis_10: float,
    gc_vis_10: float,
    goles_h2h_prom: float | None = None,
    pais_local: str = "",
    pais_visitante: str = "",
    cuota_empate: float | None = None,
    pct_over_local: float | None = None,
    pct_over_vis: float | None = None,
    peso_h2h: float = 0.12,
    factor_localia: float = 0.05,
) -> tuple[float, float]:
    gf_l = min(max(gf_local_10, 0.15), 3.8)
    gc_l = min(max(gc_local_10, 0.15), 3.8)
    gf_v = min(max(gf_vis_10, 0.15), 3.8)
    gc_v = min(max(gc_vis_10, 0.15), 3.8)

    xg_local = ((gf_l + gc_v) / 2.0) * (1.0 + factor_localia)
    xg_visitante = ((gf_v + gc_l) / 2.0) * (1.0 - factor_localia)

    fac_pais_l = obtener_factor_pais(pais_local)
    fac_pais_v = obtener_factor_pais(pais_visitante)
    fac_pais_medio = (fac_pais_l + fac_pais_v) / 2.0
    xg_local *= fac_pais_medio
    xg_visitante *= fac_pais_medio

    if pct_over_local is not None and pct_over_vis is not None:
        pct_medio_over = (pct_over_local + pct_over_vis) / 2.0
        ajuste_tendencia = 1.0 + ((pct_medio_over - 50.0) / 100.0) * 0.90
        ajuste_tendencia = min(1.42, max(0.75, ajuste_tendencia))
        xg_local *= ajuste_tendencia
        xg_visitante *= ajuste_tendencia

    if min(gc_l, gc_v) < 0.80:
        xg_local *= 0.97
        xg_visitante *= 0.97

    if cuota_empate and cuota_empate > 1.05 and (1.0 / cuota_empate) >= 0.32:
        xg_local *= 0.97
        xg_visitante *= 0.97

    if goles_h2h_prom is not None and goles_h2h_prom > 0:
        h2h_mod = min(max(goles_h2h_prom, 0.5), 5.0)
        total_base = xg_local + xg_visitante
        total_ajustado = ((1.0 - peso_h2h) * total_base) + (peso_h2h * h2h_mod)
        if total_base > 0:
            factor = total_ajustado / total_base
            xg_local *= factor
            xg_visitante *= factor

    return round(max(0.15, xg_local), 2), round(max(0.15, xg_visitante), 2)


def poisson_pmf(k: int, lam: float) -> float:
    return (math.exp(-lam) * (lam ** k)) / math.factorial(k)


def _tau_dixon_coles(x: int, y: int, lam_x: float, lam_y: float, rho: float = -0.07) -> float:
    if x == 0 and y == 0:
        return max(0.05, 1.0 - (lam_x * lam_y * rho))
    if x == 0 and y == 1:
        return max(0.05, 1.0 + (lam_x * rho))
    if x == 1 and y == 0:
        return max(0.05, 1.0 + (lam_y * rho))
    if x == 1 and y == 1:
        return max(0.05, 1.0 - rho)
    return 1.0


def _calibrar_empate_matriz(
    matriz_bruta: dict[tuple[int, int], float],
    cuota_empate: float | None,
) -> dict[tuple[int, int], float]:
    total = sum(matriz_bruta.values())
    if total <= 0:
        return matriz_bruta

    norm = {k: v / total for k, v in matriz_bruta.items()}
    if not cuota_empate or cuota_empate <= 1.05:
        return norm

    prob_imp_empate = min(0.55, max(0.08, 1.0 / cuota_empate))
    empates_keys = [k for k in norm if k[0] == k[1]]
    no_empates_keys = [k for k in norm if k[0] != k[1]]

    p_emp_actual = sum(norm[k] for k in empates_keys)
    p_no_emp_actual = sum(norm[k] for k in no_empates_keys)

    if p_emp_actual <= 0 or p_no_emp_actual <= 0:
        return norm

    p_emp_obj = min(0.62, max(0.05, (0.70 * p_emp_actual) + (0.30 * prob_imp_empate)))
    p_no_emp_obj = 1.0 - p_emp_obj

    esc_emp = p_emp_obj / p_emp_actual
    esc_no_emp = p_no_emp_obj / p_no_emp_actual

    return {
        k: p * (esc_emp if k[0] == k[1] else esc_no_emp)
        for k, p in norm.items()
    }


def matriz_marcadores_dixon_coles(
    xg_local: float,
    xg_visitante: float,
    cuota_empate: float | None = None,
    max_goles: int = 6,
) -> dict[tuple[int, int], float]:
    lam_l = max(0.05, xg_local)
    lam_v = max(0.05, xg_visitante)
    rho = _rho_ajustado_por_empate(cuota_empate)

    probs_l = [poisson_pmf(i, lam_l) for i in range(max_goles + 1)]
    probs_v = [poisson_pmf(j, lam_v) for j in range(max_goles + 1)]

    bruta: dict[tuple[int, int], float] = {}
    for i in range(max_goles + 1):
        for j in range(max_goles + 1):
            tau = _tau_dixon_coles(i, j, lam_l, lam_v, rho=rho)
            bruta[(i, j)] = probs_l[i] * probs_v[j] * tau

    return _calibrar_empate_matriz(bruta, cuota_empate)


def probs_over_under_25(
    xg_local: float,
    xg_visitante: float,
    cuota_empate: float | None = None,
    max_goles: int = 6,
) -> dict[str, float]:
    matriz = matriz_marcadores_dixon_coles(
        xg_local, xg_visitante, cuota_empate=cuota_empate, max_goles=max_goles
    )
    p_under_25_bruta = sum(p for (i, j), p in matriz.items() if i + j <= 2)
    p_empate_bruta = sum(p for (i, j), p in matriz.items() if i == j)

    p_under_25 = min(0.98, max(0.02, p_under_25_bruta))
    p_over_25 = 1.0 - p_under_25
    p_empate = min(0.90, max(0.02, p_empate_bruta))

    return {
        "xg_total": round(max(0.05, xg_local) + max(0.05, xg_visitante), 2),
        "p_under_25": p_under_25,
        "p_over_25": p_over_25,
        "p_empate": p_empate,
        "rho": _rho_ajustado_por_empate(cuota_empate),
    }


def top_3_resultados_exactos(
    xg_local: float,
    xg_visitante: float,
    cuota_empate: float | None = None,
) -> list[dict]:
    matriz = matriz_marcadores_dixon_coles(
        xg_local, xg_visitante, cuota_empate=cuota_empate, max_goles=6
    )
    ordenados = sorted(matriz.items(), key=lambda item: item[1], reverse=True)[:3]

    top_3 = []
    for rango, ((i, j), p) in enumerate(ordenados, start=1):
        cuota_justa = (1.0 / p) if p > 0.005 else 99.0
        top_3.append(
            {
                "rango": rango,
                "marcador": f"{i} - {j}",
                "prob": round(p * 100, 1),
                "cuota_justa": round(cuota_justa, 2),
                "tipo": "Empate" if i == j else ("-2.5" if i + j <= 2 else "+2.5"),
            }
        )
    return top_3


def _motivo_fallo_filtro(
    edge: float,
    min_edge: float,
    cuota: float,
    min_cuota: float,
    prob: float,
    min_prob: float,
) -> str:
    fallos = []
    if edge < min_edge:
        fallos.append(f"ventaja {edge * 100:+.1f}% < {min_edge * 100:.1f}%")
    if prob < min_prob:
        fallos.append(f"prob. {prob * 100:.1f}% < {min_prob * 100:.1f}%")
    if cuota < min_cuota:
        fallos.append(f"cuota {cuota:.2f} < {min_cuota:.2f}")
    return " · ".join(fallos) if fallos else "OK"


def evaluar_entrada_25(
    xg_local: float,
    xg_visitante: float,
    cuota_over_25: float | None = None,
    cuota_under_25: float | None = None,
    cuota_empate: float | None = None,
    min_edge: float = 0.040,
    min_cuota_over: float = 1.45,
    min_cuota_under: float = 1.45,
    min_prob_over: float = 0.51,
    min_prob_under: float = 0.51,
) -> dict:
    probs = probs_over_under_25(xg_local, xg_visitante, cuota_empate=cuota_empate)
    p_over = probs["p_over_25"]
    p_under = probs["p_under_25"]
    p_empate = probs["p_empate"]

    opciones = []
    desglose = []

    if cuota_over_25 and cuota_over_25 > 1.0:
        imp_over = 1.0 / cuota_over_25
        edge_over = p_over - imp_over
        ev_over = (p_over * cuota_over_25) - 1.0
        pasa_over = (
            edge_over >= min_edge
            and cuota_over_25 >= min_cuota_over
            and p_over >= min_prob_over
        )
        motivo_o = _motivo_fallo_filtro(
            edge_over, min_edge, cuota_over_25, min_cuota_over, p_over, min_prob_over
        )
        desglose.append(
            {
                "Mercado": "+2.5 goles",
                "Cuota": f"{cuota_over_25:.2f}",
                "Prob. modelo": f"{p_over * 100:.1f}%",
                "Prob. implícita": f"{imp_over * 100:.1f}%",
                "Ventaja": f"{edge_over * 100:+.1f}%",
                "Filtro": "OK" if pasa_over else f"No ({motivo_o})",
            }
        )
        if pasa_over:
            opciones.append(
                {
                    "mercado": "+2.5 goles",
                    "cuota": cuota_over_25,
                    "prob_modelo": round(p_over * 100, 1),
                    "prob_implicita": round(imp_over * 100, 1),
                    "edge": round(edge_over * 100, 1),
                    "ev": round(ev_over, 3),
                }
            )

    if cuota_under_25 and cuota_under_25 > 1.0:
        imp_under = 1.0 / cuota_under_25
        edge_under = p_under - imp_under
        ev_under = (p_under * cuota_under_25) - 1.0
        pasa_under = (
            edge_under >= min_edge
            and cuota_under_25 >= min_cuota_under
            and p_under >= min_prob_under
        )
        motivo_u = _motivo_fallo_filtro(
            edge_under, min_edge, cuota_under_25, min_cuota_under, p_under, min_prob_under
        )
        desglose.append(
            {
                "Mercado": "-2.5 goles",
                "Cuota": f"{cuota_under_25:.2f}",
                "Prob. modelo": f"{p_under * 100:.1f}%",
                "Prob. implícita": f"{imp_under * 100:.1f}%",
                "Ventaja": f"{edge_under * 100:+.1f}%",
                "Filtro": "OK" if pasa_under else f"No ({motivo_u})",
            }
        )
        if pasa_under:
            opciones.append(
                {
                    "mercado": "-2.5 goles",
                    "cuota": cuota_under_25,
                    "prob_modelo": round(p_under * 100, 1),
                    "prob_implicita": round(imp_under * 100, 1),
                    "edge": round(edge_under * 100, 1),
                    "ev": round(ev_under, 3),
                }
            )

    if cuota_empate and cuota_empate > 1.0:
        imp_empate = 1.0 / cuota_empate
        edge_empate = p_empate - imp_empate
        desglose.append(
            {
                "Mercado": "Empate (X ref.)",
                "Cuota": f"{cuota_empate:.2f}",
                "Prob. modelo": f"{p_empate * 100:.1f}%",
                "Prob. implícita": f"{imp_empate * 100:.1f}%",
                "Ventaja": f"{edge_empate * 100:+.1f}%",
                "Filtro": "Ref.",
            }
        )

    if not opciones:
        motivo = (
            "Introduce al menos una cuota válida de Winamax (+2.5 o -2.5) en la sección 2."
            if not desglose
            else "Ningún mercado supera todos los filtros configurados (revisa la columna Filtro)."
        )
        return {
            "decision": "NO APOSTAR",
            "motivo": motivo,
            "xg_total": probs["xg_total"],
            "p_over_25": round(p_over * 100, 1),
            "p_under_25": round(p_under * 100, 1),
            "p_empate": round(p_empate * 100, 1),
            "desglose": desglose,
        }

    mejor = max(opciones, key=lambda x: x["ev"])
    return {
        "decision": "APOSTAR",
        "mercado": mejor["mercado"],
        "cuota": mejor["cuota"],
        "prob_modelo": mejor["prob_modelo"],
        "prob_implicita": mejor["prob_implicita"],
        "edge": mejor["edge"],
        "ev": mejor["ev"],
        "xg_total": probs["xg_total"],
        "p_over_25": round(p_over * 100, 1),
        "p_under_25": round(p_under * 100, 1),
        "p_empate": round(p_empate * 100, 1),
        "desglose": desglose,
    }


def guardar_apuesta_csv(fila: dict) -> str:
    columnas = [
        "fecha",
        "partido",
        "seleccion",
        "cuota",
        "stake",
        "beneficio_potencial",
        "top_3_marcadores",
        "bookie",
    ]
    archivo_existe = os.path.exists(HISTORIAL_CSV)
    with open(HISTORIAL_CSV, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columnas)
        if not archivo_existe:
            writer.writeheader()
        writer.writerow(fila)

    buf = BytesIO()
    buf.write((",".join(columnas) + "\n").encode("utf-8"))
    linea = ",".join(str(fila.get(c, "")).replace(",", ";") for c in columnas) + "\n"
    buf.write(linea.encode("utf-8"))
    return buf.getvalue().decode("utf-8")


def redirigir_a_betdiary(texto_resumen: str) -> None:
    seguro = texto_resumen.replace("\\", "\\\\").replace("'", "\\'").replace("\n", " ")
    html_redir = f"""
    <script>
      (function() {{
        try {{
          if (navigator.clipboard && navigator.clipboard.writeText) {{
            navigator.clipboard.writeText('{seguro}').catch(function(){{}});
          }}
        }} catch(e) {{}}
        window.open('{BETDIARY_URL}', '_blank', 'noopener,noreferrer');
      }})();
    </script>
    """
    components.html(html_redir, height=0)


def renderizar_resultado(
    resultado: dict,
    partido_label: str,
    xg_l: float,
    xg_v: float,
    top_3: list[dict],
    pct_eq: dict[str, float],
    ocr_res_1: dict,
    ocr_res_2: dict,
    cuota_over_25: float | None,
    cuota_under_25: float | None,
    stake_val: float,
) -> None:
    st.markdown(f"**Partido:** {partido_label}  |  **xG:** `{xg_l:.2f}` vs `{xg_v:.2f}`")

    if ocr_res_1.get("total", 0) > 0:
        st.info(
            f"📷 **Lectura Captura 1 ({ocr_res_1['total']} resultados: {', '.join(ocr_res_1['marcadores'])}):** "
            f"**{ocr_res_1['pct_over']:.0f}% de +2.5 goles** y **{ocr_res_1['pct_under']:.0f}% de -2.5 goles**"
        )
    if ocr_res_2.get("total", 0) > 0:
        st.info(
            f"📷 **Lectura Captura 2 ({ocr_res_2['total']} resultados: {', '.join(ocr_res_2['marcadores'])}):** "
            f"**{ocr_res_2['pct_over']:.0f}% de +2.5 goles** y **{ocr_res_2['pct_under']:.0f}% de -2.5 goles**"
        )

    r1, r2, r3, r4 = st.columns(4)
    r1.metric("Goles esperados (xG)", f"{resultado['xg_total']:.2f}")
    r2.metric("Prob. +2.5 goles", f"{resultado['p_over_25']:.1f}%")
    r3.metric("Prob. -2.5 goles", f"{resultado['p_under_25']:.1f}%")
    r4.metric("Prob. Empate (X)", f"{resultado['p_empate']:.1f}%")

    if resultado["decision"] == "APOSTAR":
        st.success(
            f"### ✅ APOSTAR → {resultado['mercado'].upper()}\n"
            f"**Cuota:** `{resultado['cuota']:.2f}` | "
            f"**Ventaja:** `+{resultado['edge']:.1f}%` | "
            f"**EV:** `{resultado['ev']:+.3f}`"
        )
    else:
        st.warning(f"### ⛔ NO APOSTAR\n{resultado['motivo']}")

    st.markdown("#### 📊 Partidos +2.5 y -2.5 por equipo")
    e1, e2, e3, e4 = st.columns(4)
    e1.metric("Local +2.5", f"{pct_eq['over_local']:.1f}%")
    e2.metric("Local -2.5", f"{pct_eq['under_local']:.1f}%")
    e3.metric("Visitante +2.5", f"{pct_eq['over_vis']:.1f}%")
    e4.metric("Visitante -2.5", f"{pct_eq['under_vis']:.1f}%")

    st.markdown("#### 🏆 3 resultados exactos más potentes")
    t3_cols = st.columns(3)
    medallas = ["🥇 1.º", "🥈 2.º", "🥉 3.º"]
    for idx, item in enumerate(top_3):
        with t3_cols[idx]:
            st.info(
                f"**{medallas[idx]} → `{item['marcador']}`**\n\n"
                f"Prob.: **{item['prob']:.1f}%**\n\n"
                f"Cuota justa: `{item['cuota_justa']:.2f}` · `{item['tipo']}`"
            )

    if resultado.get("desglose"):
        st.dataframe(resultado["desglose"], width="stretch", hide_index=True)

    if resultado["decision"] == "APOSTAR":
        sel_def = resultado["mercado"]
        cuota_def = float(resultado["cuota"])
    else:
        sel_def = (
            "+2.5 goles"
            if resultado["p_over_25"] >= resultado["p_under_25"]
            else "-2.5 goles"
        )
        cuota_def = (
            cuota_over_25
            if (sel_def == "+2.5 goles" and cuota_over_25)
            else (cuota_under_25 or 2.00)
        )

    beneficio_pot = round(stake_val * (cuota_def - 1.0), 2)
    top3_txt = " | ".join(f"{m['marcador']} ({m['prob']}%)" for m in top_3)
    resumen_linea = (
        f"Partido: {partido_label} | Selección: {sel_def} | "
        f"Cuota: {cuota_def:.2f} | Stake: {stake_val:.2f} | "
        f"Ganancia est.: +{beneficio_pot:.2f} | Top 3: {top3_txt}"
    )

    st.markdown("#### 📓 Campos listos para pegar en Betdiary (Track a New Bet)")
    bd_c1, bd_c2 = st.columns(2)
    with bd_c1:
        st.text_input("Event (copiar)", value=partido_label, key="bd_copy_event")
        st.text_input("Selection (copiar)", value=sel_def, key="bd_copy_sel")
    with bd_c2:
        st.text_input("Odds (copiar)", value=f"{cuota_def:.2f}", key="bd_copy_odds")
        st.text_input("Stake (copiar)", value=f"{stake_val:.0f}", key="bd_copy_stake")

    if st.button("🚀 Enviar e ir a Betdiary.io", type="primary"):
        fila = {
            "fecha": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "partido": partido_label,
            "seleccion": sel_def,
            "cuota": f"{cuota_def:.2f}",
            "stake": f"{stake_val:.2f}",
            "beneficio_potencial": f"{beneficio_pot:.2f}",
            "top_3_marcadores": top3_txt,
            "bookie": "Winamax",
        }
        csv_str = guardar_apuesta_csv(fila)
        st.session_state["ultimo_registro_betdiary"] = fila
        st.session_state["ultimo_csv_betdiary"] = csv_str
        st.session_state["ultimo_resumen_betdiary"] = resumen_linea
        redirigir_a_betdiary(resumen_linea)
        st.success("Apuesta guardada y abriendo Betdiary.io...")

    st.link_button("Abrir Betdiary.io directamente ↗", BETDIARY_URL)

    if "ultimo_registro_betdiary" in st.session_state:
        st.code(st.session_state["ultimo_resumen_betdiary"], language="text")
        st.download_button(
            "⬇️ Descargar CSV de esta apuesta",
            data=st.session_state["ultimo_csv_betdiary"],
            file_name="apuesta_betdiary.csv",
            mime="text/csv",
        )


if "reset_nonce" not in st.session_state:
    st.session_state["reset_nonce"] = 0

nonce = st.session_state["reset_nonce"]

CLAVES_DINAMICAS = {
    "pais_local_txt",
    "pais_visitante_txt",
    "gf_local_10",
    "gc_local_10",
    "gf_vis_10",
    "gc_vis_10",
    "pct_over_local_10",
    "pct_under_local_10",
    "pct_over_vis_10",
    "pct_under_vis_10",
    "goles_h2h_prom",
    "usar_h2h",
    "cuota_over_25_txt",
    "cuota_under_25_txt",
    "cuota_empate_txt",
    "stake_txt",
}

for clave, valor_ini in VALORES_POR_DEFECTO.items():
    clave_destino = f"{clave}_{nonce}" if clave in CLAVES_DINAMICAS else clave
    if clave_destino not in st.session_state:
        st.session_state[clave_destino] = valor_ini


def limpiar_todo_estado() -> None:
    st.session_state["reset_nonce"] = st.session_state.get("reset_nonce", 0) + 1
    nuevo_nonce = st.session_state["reset_nonce"]
    st.session_state["api_info_msg"] = ""
    st.session_state["api_warn_msg"] = ""
    st.session_state["ultimo_auto_fetch"] = ""
    st.session_state["ultimo_ocr_pct_sync"] = ""
    st.session_state["ultimo_eq_pais_loc"] = ""
    st.session_state["ultimo_eq_pais_vis"] = ""
    st.session_state[f"equipo_local_input_{nuevo_nonce}"] = ""
    st.session_state[f"equipo_visitante_input_{nuevo_nonce}"] = ""
    st.session_state[f"pais_local_txt_{nuevo_nonce}"] = ""
    st.session_state[f"pais_visitante_txt_{nuevo_nonce}"] = ""
    st.session_state[f"gf_local_10_{nuevo_nonce}"] = VALORES_POR_DEFECTO["gf_local_10"]
    st.session_state[f"gc_local_10_{nuevo_nonce}"] = VALORES_POR_DEFECTO["gc_local_10"]
    st.session_state[f"gf_vis_10_{nuevo_nonce}"] = VALORES_POR_DEFECTO["gf_vis_10"]
    st.session_state[f"gc_vis_10_{nuevo_nonce}"] = VALORES_POR_DEFECTO["gc_vis_10"]
    st.session_state[f"pct_over_local_10_{nuevo_nonce}"] = VALORES_POR_DEFECTO["pct_over_local_10"]
    st.session_state[f"pct_under_local_10_{nuevo_nonce}"] = VALORES_POR_DEFECTO["pct_under_local_10"]
    st.session_state[f"pct_over_vis_10_{nuevo_nonce}"] = VALORES_POR_DEFECTO["pct_over_vis_10"]
    st.session_state[f"pct_under_vis_10_{nuevo_nonce}"] = VALORES_POR_DEFECTO["pct_under_vis_10"]
    st.session_state[f"goles_h2h_prom_{nuevo_nonce}"] = VALORES_POR_DEFECTO["goles_h2h_prom"]
    st.session_state[f"usar_h2h_{nuevo_nonce}"] = VALORES_POR_DEFECTO["usar_h2h"]
    st.session_state[f"cuota_over_25_txt_{nuevo_nonce}"] = ""
    st.session_state[f"cuota_under_25_txt_{nuevo_nonce}"] = ""
    st.session_state[f"cuota_empate_txt_{nuevo_nonce}"] = ""
    st.session_state[f"stake_txt_{nuevo_nonce}"] = VALORES_POR_DEFECTO["stake_txt"]


st.title("⚽ Detector de Goles (+2.5 / -2.5)")
st.caption("Lectura OCR de resultados (% +2.5 / -2.5), 3 resultados exactos más potentes y envío directo a Betdiary.io.")

st.subheader("1. Capturas de partido y últimos 10 partidos (opcional)")
cap_col1, cap_col2 = st.columns(2)
with cap_col1:
    archivo_local = st.file_uploader(
        "Captura 1: Partido / 10 últimos Local",
        type=["png", "jpg", "jpeg", "webp"],
        key=f"uploader_local_{nonce}",
    )
with cap_col2:
    archivo_visitante = st.file_uploader(
        "Captura 2: 10 últimos Visitante",
        type=["png", "jpg", "jpeg", "webp"],
        key=f"uploader_visitante_{nonce}",
    )

with st.expander("Ajustes de API-Football, OCR y filtros"):
    api_key_input = st.text_input(
        "API-Football Key (opcional si ya está en st.secrets['API_FOOTBALL_KEY'])",
        type="password",
    )
    auto_fetch = st.checkbox(
        "Buscar promedios y país automáticamente al detectar o cambiar equipos", value=True
    )
    psm = st.selectbox("Modo de segmentación OCR (PSM)", options=[6, 4, 11, 3], index=0)
    min_edge_pct = st.slider(
        "Ventaja mínima sobre cuota (%)", min_value=2.0, max_value=25.0, value=4.0, step=0.5
    )
    min_prob_over_pct = st.slider(
        "Probabilidad mínima del modelo en +2.5 goles (%)",
        min_value=45.0,
        max_value=75.0,
        value=51.0,
        step=1.0,
    )
    min_prob_under_pct = st.slider(
        "Probabilidad mínima del modelo en -2.5 goles (%)",
        min_value=45.0,
        max_value=75.0,
        value=51.0,
        step=1.0,
    )
    min_cuota_over = st.slider(
        "Cuota mínima en +2.5 goles", min_value=1.30, max_value=2.50, value=1.45, step=0.05
    )
    min_cuota_under = st.slider(
        "Cuota mínima en -2.5 goles", min_value=1.30, max_value=3.00, value=1.45, step=0.05
    )

texto_ocr_1 = ""
texto_ocr_2 = ""
texto_franja_1 = ""
texto_franja_2 = ""
ocr_res_1: dict = {"marcadores": [], "total": 0, "pct_over": None, "pct_under": None}
ocr_res_2: dict = {"marcadores": [], "total": 0, "pct_over": None, "pct_under": None}
local_sugerido = ""
visitante_sugerido = ""
archivo_principal = archivo_local or archivo_visitante

if archivo_local is not None or archivo_visitante is not None:
    prev_cols = st.columns(2)
    with prev_cols[0]:
        if archivo_local is not None:
            img_1 = Image.open(BytesIO(archivo_local.getvalue()))
            st.image(
                img_1,
                caption=f"Captura 1 ({img_1.width}x{img_1.height} px)",
                width="stretch",
            )
            try:
                texto_ocr_1 = ejecutar_ocr_bytes(archivo_local.getvalue(), psm=psm)
                texto_franja_1 = ejecutar_ocr_franja_marcadores(archivo_local.getvalue())
                ocr_res_1 = extraer_resultados_captura(texto_ocr_1, texto_franja_1)
            except Exception as exc:
                st.error(f"Error OCR en Captura 1: {exc}")
    with prev_cols[1]:
        if archivo_visitante is not None:
            img_2 = Image.open(BytesIO(archivo_visitante.getvalue()))
            st.image(
                img_2,
                caption=f"Captura 2 ({img_2.width}x{img_2.height} px)",
                width="stretch",
            )
            try:
                texto_ocr_2 = ejecutar_ocr_bytes(archivo_visitante.getvalue(), psm=psm)
                texto_franja_2 = ejecutar_ocr_franja_marcadores(archivo_visitante.getvalue())
                ocr_res_2 = extraer_resultados_captura(texto_ocr_2, texto_franja_2)
            except Exception as exc:
                st.error(f"Error OCR en Captura 2: {exc}")

    if st.button("Reescanear capturas"):
        st.cache_data.clear()

    if ocr_res_1.get("total", 0) > 0:
        st.success(
            f"Captura 1 ({ocr_res_1['total']} resultados detectados): "
            f"**{ocr_res_1['pct_over']:.0f}% de +2.5 goles** y **{ocr_res_1['pct_under']:.0f}% de -2.5 goles**"
        )
    if ocr_res_2.get("total", 0) > 0:
        st.success(
            f"Captura 2 ({ocr_res_2['total']} resultados detectados): "
            f"**{ocr_res_2['pct_over']:.0f}% de +2.5 goles** y **{ocr_res_2['pct_under']:.0f}% de -2.5 goles**"
        )

    firma_ocr = f"{nonce}_{texto_ocr_1}_{texto_ocr_2}_{texto_franja_1}_{texto_franja_2}"
    if st.session_state.get("ultimo_ocr_pct_sync") != firma_ocr:
        if ocr_res_1.get("total", 0) >= 3 and ocr_res_1.get("pct_over") is not None:
            st.session_state[f"pct_over_local_10_{nonce}"] = float(ocr_res_1["pct_over"])
            st.session_state[f"pct_under_local_10_{nonce}"] = float(ocr_res_1["pct_under"])
        if ocr_res_2.get("total", 0) >= 3 and ocr_res_2.get("pct_over") is not None:
            st.session_state[f"pct_over_vis_10_{nonce}"] = float(ocr_res_2["pct_over"])
            st.session_state[f"pct_under_vis_10_{nonce}"] = float(ocr_res_2["pct_under"])
        st.session_state["ultimo_ocr_pct_sync"] = firma_ocr

    texto_ocr_combinado = "\n".join(t for t in (texto_ocr_1, texto_ocr_2) if t.strip())
    local_sugerido, visitante_sugerido = sugerir_equipos_candidatos(texto_ocr_combinado)

    with st.expander("Ver texto detectado automáticamente en las capturas"):
        if texto_ocr_1.strip():
            st.markdown("**Captura 1:**")
            st.text(texto_ocr_1)
        if texto_franja_1.strip():
            st.markdown("**Franja marcadores Captura 1:**")
            st.text(texto_franja_1)
        if texto_ocr_2.strip():
            st.markdown("**Captura 2:**")
            st.text(texto_ocr_2)
        if texto_franja_2.strip():
            st.markdown("**Franja marcadores Captura 2:**")
            st.text(texto_franja_2)
        if not texto_ocr_combinado.strip():
            st.text("No se detectó texto.")

api_key_activa = obtener_api_key(api_key_input)

loc_actual = st.session_state.get(f"equipo_local_input_{nonce}", "").strip()
vis_actual = st.session_state.get(f"equipo_visitante_input_{nonce}", "").strip()
clave_loc_pais = f"{nonce}:{normalizar_texto(loc_actual)}"
clave_vis_pais = f"{nonce}:{normalizar_texto(vis_actual)}"

if api_key_activa:
    try:
        if loc_actual and st.session_state.get("ultimo_eq_pais_loc") != clave_loc_pais:
            pais_det_l = detectar_pais_equipo(
                loc_actual, api_key_activa, st.session_state.get(f"pais_local_txt_{nonce}", "")
            )
            if pais_det_l and not st.session_state.get(f"pais_local_txt_{nonce}", "").strip():
                st.session_state[f"pais_local_txt_{nonce}"] = pais_det_l
            st.session_state["ultimo_eq_pais_loc"] = clave_loc_pais

        if vis_actual and st.session_state.get("ultimo_eq_pais_vis") != clave_vis_pais:
            pais_det_v = detectar_pais_equipo(
                vis_actual, api_key_activa, st.session_state.get(f"pais_visitante_txt_{nonce}", "")
            )
            if pais_det_v and not st.session_state.get(f"pais_visitante_txt_{nonce}", "").strip():
                st.session_state[f"pais_visitante_txt_{nonce}"] = pais_det_v
            st.session_state["ultimo_eq_pais_vis"] = clave_vis_pais
    except Exception:
        pass

st.subheader("2. Partido, país y cuotas manuales de Winamax")
col1, col2 = st.columns(2)
with col1:
    equipo_local = st.text_input(
        "Equipo Local",
        value=local_sugerido,
        key=f"equipo_local_input_{nonce}",
    )
    pais_local = st.text_input(
        "País Equipo Local",
        placeholder="Detección automática con API-Football",
        key=f"pais_local_txt_{nonce}",
    )
with col2:
    equipo_visitante = st.text_input(
        "Equipo Visitante",
        value=visitante_sugerido,
        key=f"equipo_visitante_input_{nonce}",
    )
    pais_visitante = st.text_input(
        "País Equipo Visitante",
        placeholder="Detección automática con API-Football",
        key=f"pais_visitante_txt_{nonce}",
    )


def actualizar_estadisticas_desde_api(
    loc: str, vis: str, key: str, p_loc: str, p_vis: str, cur_nonce: int
) -> None:
    st.session_state["api_info_msg"] = ""
    st.session_state["api_warn_msg"] = ""

    if not key:
        st.session_state["api_warn_msg"] = (
            "Falta la clave de API-Football (añádela en Secrets como API_FOOTBALL_KEY o en Ajustes)."
        )
        return

    if not loc.strip() or not vis.strip():
        st.session_state["api_warn_msg"] = "Introduce ambos equipos antes de buscar estadísticas."
        return

    try:
        team_l = buscar_equipo_api(loc, key, pais_filtro=p_loc or None) or buscar_equipo_api(
            loc, key, pais_filtro=None
        )
        team_v = buscar_equipo_api(vis, key, pais_filtro=p_vis or None) or buscar_equipo_api(
            vis, key, pais_filtro=None
        )

        if not team_l or not team_v:
            no_encontrado = loc if not team_l else vis
            st.session_state["api_warn_msg"] = (
                f"No se encontró '{no_encontrado}' en API-Football. Revisa el nombre o rellena los promedios a mano."
            )
            return

        if team_l.get("country"):
            st.session_state[f"pais_local_txt_{cur_nonce}"] = formatear_pais_detectado(
                team_l.get("country")
            )
        if team_v.get("country"):
            st.session_state[f"pais_visitante_txt_{cur_nonce}"] = formatear_pais_detectado(
                team_v.get("country")
            )

        stats_l = obtener_promedios_10_api(team_l["id"], key)
        stats_v = obtener_promedios_10_api(team_v["id"], key)

        if not stats_l or not stats_v:
            st.session_state["api_warn_msg"] = (
                "API-Football no devolvió partidos finalizados recientes para uno de los equipos."
            )
            return

        st.session_state[f"gf_local_10_{cur_nonce}"] = float(stats_l["gf_prom"])
        st.session_state[f"gc_local_10_{cur_nonce}"] = float(stats_l["gc_prom"])
        st.session_state[f"gf_vis_10_{cur_nonce}"] = float(stats_v["gf_prom"])
        st.session_state[f"gc_vis_10_{cur_nonce}"] = float(stats_v["gc_prom"])
        st.session_state[f"pct_over_local_10_{cur_nonce}"] = float(stats_l["pct_over_25"])
        st.session_state[f"pct_under_local_10_{cur_nonce}"] = float(stats_l["pct_under_25"])
        st.session_state[f"pct_over_vis_10_{cur_nonce}"] = float(stats_v["pct_over_25"])
        st.session_state[f"pct_under_vis_10_{cur_nonce}"] = float(stats_v["pct_under_25"])

        h2h = obtener_h2h_api(team_l["id"], team_v["id"], key)
        if h2h and h2h["partidos"] >= 2:
            st.session_state[f"goles_h2h_prom_{cur_nonce}"] = float(h2h["goles_prom"])
            st.session_state[f"usar_h2h_{cur_nonce}"] = True
            h2h_txt = f" | H2H ({h2h['partidos']} partidos): {h2h['goles_prom']:.2f} goles/partido"
        else:
            st.session_state[f"usar_h2h_{cur_nonce}"] = False
            h2h_txt = " | H2H sin datos suficientes"

        pais_l_mostrado = st.session_state.get(f"pais_local_txt_{cur_nonce}", "") or "-"
        pais_v_mostrado = st.session_state.get(f"pais_visitante_txt_{cur_nonce}", "") or "-"

        st.session_state["api_info_msg"] = (
            f"Datos cargados: **{team_l['name']}** [{pais_l_mostrado}] ({stats_l['partidos']} PJ: "
            f"GF {stats_l['gf_prom']:.2f}, GC {stats_l['gc_prom']:.2f}, "
            f"+2.5 {stats_l['pct_over_25']:.1f}% / -2.5 {stats_l['pct_under_25']:.1f}%) vs "
            f"**{team_v['name']}** [{pais_v_mostrado}] ({stats_v['partidos']} PJ: "
            f"GF {stats_v['gf_prom']:.2f}, GC {stats_v['gc_prom']:.2f}, "
            f"+2.5 {stats_v['pct_over_25']:.1f}% / -2.5 {stats_v['pct_under_25']:.1f}%){h2h_txt}"
        )
    except Exception as exc:
        st.session_state["api_warn_msg"] = f"Error al consultar API-Football: {exc}"


if (
    archivo_principal is not None
    and auto_fetch
    and api_key_activa
    and equipo_local.strip()
    and equipo_visitante.strip()
):
    id_1 = getattr(archivo_local, "file_id", "") if archivo_local else ""
    id_2 = getattr(archivo_visitante, "file_id", "") if archivo_visitante else ""
    par_id = f"{id_1}_{id_2}_{equipo_local.strip()}_{equipo_visitante.strip()}"
    if st.session_state.get("ultimo_auto_fetch") != par_id:
        with st.spinner("Consultando últimos 10 partidos y país en API-Football..."):
            actualizar_estadisticas_desde_api(
                equipo_local, equipo_visitante, api_key_activa, pais_local, pais_visitante, nonce
            )
        st.session_state["ultimo_auto_fetch"] = par_id

b_col1, b_col2 = st.columns([2, 1])
with b_col1:
    if st.button("🔄 Buscar promedios reales en API-Football"):
        with st.spinner("Consultando últimos 10 partidos, país y H2H en API-Football..."):
            actualizar_estadisticas_desde_api(
                equipo_local, equipo_visitante, api_key_activa, pais_local, pais_visitante, nonce
            )
with b_col2:
    st.button("🧹 Limpiar todo", on_click=limpiar_todo_estado)

if st.session_state["api_info_msg"]:
    st.success(st.session_state["api_info_msg"])
if st.session_state["api_warn_msg"]:
    st.warning(st.session_state["api_warn_msg"])

c_over, c_under, c_empate = st.columns(3)
with c_over:
    usar_over = st.checkbox("Evaluar +2.5 goles", value=True)
    cuota_over_txt = st.text_input(
        "Cuota +2.5 (Winamax)",
        placeholder="Ej. 1,75",
        disabled=not usar_over,
        key=f"cuota_over_25_txt_{nonce}",
    )
with c_under:
    usar_under = st.checkbox("Evaluar -2.5 goles", value=True)
    cuota_under_txt = st.text_input(
        "Cuota -2.5 (Winamax)",
        placeholder="Ej. 2,05",
        disabled=not usar_under,
        key=f"cuota_under_25_txt_{nonce}",
    )
with c_empate:
    usar_empate_ref = st.checkbox("Usar cuota empate (X)", value=True)
    cuota_empate_txt = st.text_input(
        "Cuota Empate X (Winamax)",
        placeholder="Ej. 3,20",
        disabled=not usar_empate_ref,
        key=f"cuota_empate_txt_{nonce}",
    )

stake_txt = st.text_input(
    "Importe / Stake (€ o unidades para Betdiary)",
    key=f"stake_txt_{nonce}",
)
stake_val = parsear_stake(stake_txt, defecto=10.0)

cuota_over_25 = parsear_cuota(cuota_over_txt)
cuota_under_25 = parsear_cuota(cuota_under_txt)
cuota_empate = parsear_cuota(cuota_empate_txt)

with st.expander("3. Promedios y % +2.5 / -2.5 por equipo"):
    m1, m2 = st.columns(2)
    with m1:
        gf_local_10 = st.number_input(
            "Goles a favor Local (prom. 10)",
            min_value=0.0,
            max_value=6.0,
            step=0.05,
            key=f"gf_local_10_{nonce}",
        )
        gc_local_10 = st.number_input(
            "Goles en contra Local (prom. 10)",
            min_value=0.0,
            max_value=6.0,
            step=0.05,
            key=f"gc_local_10_{nonce}",
        )
        pct_over_local_10 = st.number_input(
            "% partidos +2.5 goles Local",
            min_value=0.0,
            max_value=100.0,
            step=1.0,
            key=f"pct_over_local_10_{nonce}",
        )
        pct_under_local_10 = st.number_input(
            "% partidos -2.5 goles Local",
            min_value=0.0,
            max_value=100.0,
            step=1.0,
            key=f"pct_under_local_10_{nonce}",
        )
    with m2:
        gf_vis_10 = st.number_input(
            "Goles a favor Visitante (prom. 10)",
            min_value=0.0,
            max_value=6.0,
            step=0.05,
            key=f"gf_vis_10_{nonce}",
        )
        gc_vis_10 = st.number_input(
            "Goles en contra Visitante (prom. 10)",
            min_value=0.0,
            max_value=6.0,
            step=0.05,
            key=f"gc_vis_10_{nonce}",
        )
        pct_over_vis_10 = st.number_input(
            "% partidos +2.5 goles Visitante",
            min_value=0.0,
            max_value=100.0,
            step=1.0,
            key=f"pct_over_vis_10_{nonce}",
        )
        pct_under_vis_10 = st.number_input(
            "% partidos -2.5 goles Visitante",
            min_value=0.0,
            max_value=100.0,
            step=1.0,
            key=f"pct_under_vis_10_{nonce}",
        )

    usar_h2h = st.checkbox("Incluir promedio de goles en H2H", key=f"usar_h2h_{nonce}")
    goles_h2h_prom = None
    if usar_h2h:
        goles_h2h_prom = st.number_input(
            "Promedio goles totales H2H",
            min_value=0.0,
            max_value=8.0,
            step=0.10,
            key=f"goles_h2h_prom_{nonce}",
        )

cuota_x_activa = cuota_empate if usar_empate_ref else None

xg_l, xg_v = calcular_xg_moderado(
    gf_local_10=gf_local_10,
    gc_local_10=gc_local_10,
    gf_vis_10=gf_vis_10,
    gc_vis_10=gc_vis_10,
    goles_h2h_prom=goles_h2h_prom,
    pais_local=pais_local,
    pais_visitante=pais_visitante,
    cuota_empate=cuota_x_activa,
    pct_over_local=pct_over_local_10,
    pct_over_vis=pct_over_vis_10,
)

resultado_actual = evaluar_entrada_25(
    xg_local=xg_l,
    xg_visitante=xg_v,
    cuota_over_25=cuota_over_25 if usar_over else None,
    cuota_under_25=cuota_under_25 if usar_under else None,
    cuota_empate=cuota_x_activa,
    min_edge=min_edge_pct / 100.0,
    min_cuota_over=min_cuota_over,
    min_cuota_under=min_cuota_under,
    min_prob_over=min_prob_over_pct / 100.0,
    min_prob_under=min_prob_under_pct / 100.0,
)

top_3 = top_3_resultados_exactos(
    xg_local=xg_l,
    xg_visitante=xg_v,
    cuota_empate=cuota_x_activa,
)

pct_eq = {
    "over_local": pct_over_local_10,
    "under_local": pct_under_local_10,
    "over_vis": pct_over_vis_10,
    "under_vis": pct_under_vis_10,
}

label_loc = f"{equipo_local or 'Local'}{f' ({pais_local.strip()})' if pais_local.strip() else ''}"
label_vis = f"{equipo_visitante or 'Visitante'}{f' ({pais_visitante.strip()})' if pais_visitante.strip() else ''}"
partido_label = f"{label_loc} vs {label_vis}"

st.divider()
st.subheader("4. Análisis del modelo")
if st.button("Calcular recomendación", type="primary"):
    renderizar_resultado(
        resultado_actual,
        partido_label,
        xg_l,
        xg_v,
        top_3,
        pct_eq,
        ocr_res_1,
        ocr_res_2,
        cuota_over_25 if usar_over else None,
        cuota_under_25 if usar_under else None,
        stake_val,
    )
