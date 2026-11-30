import hashlib
import math
import re
import unicodedata
from io import BytesIO

import pandas as pd
from PIL import Image, ImageEnhance, ImageOps
import pytesseract
import requests
import streamlit as st


st.set_page_config(
    page_title="Detector de Goles (+2.5 / -2.5)",
    page_icon="⚽",
    layout="centered",
)

API_BASE_URL = "https://api.goal-api.com/v1"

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
    "equipo_local_txt": "",
    "equipo_visitante_txt": "",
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
    "evaluar_over_25": True,
    "evaluar_under_25": True,
    "usar_cuota_empate": True,
    "cuota_over_25_txt": "",
    "cuota_under_25_txt": "",
    "cuota_empate_txt": "",
    "stake_betdiary": 10.0,
    "api_info_msg": "",
    "api_warn_msg": "",
    "ocr_firma": "",
    "marcadores_ocr": [],
    "mostrar_analisis": False,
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
        for nombre_clave in ("GOAL_KEY", "API_FOOTBALL_KEY"):
            val = str(st.secrets.get(nombre_clave, "") or "").strip()
            if val:
                return val
    except Exception:
        pass
    return ""


@st.cache_data(ttl=3600, show_spinner=False)
def api_get(endpoint: str, params_items: tuple[tuple[str, str], ...], api_key: str) -> dict:
    ruta = endpoint.lstrip("/")
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
    }
    resp = requests.get(
        f"{API_BASE_URL}/{ruta}",
        headers=headers,
        params=dict(params_items),
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()


def _extraer_lista_payload(data: dict) -> list[dict]:
    if not isinstance(data, dict):
        return []
    for clave in ("data", "results", "response", "teams", "fixtures", "matches", "items"):
        valor = data.get(clave)
        if isinstance(valor, list):
            return [item for item in valor if isinstance(item, dict)]
        if isinstance(valor, dict):
            for subclave in ("data", "results", "items", "matches", "fixtures", "teams"):
                subvalor = valor.get(subclave)
                if isinstance(subvalor, list):
                    return [item for item in subvalor if isinstance(item, dict)]
    return []


def _normalizar_equipo_item(item: dict) -> dict:
    base = item.get("team") if isinstance(item.get("team"), dict) else item
    team_id = base.get("id") or item.get("id") or item.get("team_id")
    nombre = base.get("name") or item.get("name") or item.get("team_name") or ""
    pais = (
        base.get("country")
        or item.get("country")
        or (base.get("country_name") if isinstance(base.get("country_name"), str) else "")
        or ""
    )
    if isinstance(pais, dict):
        pais = pais.get("name") or ""
    return {
        "id": team_id,
        "name": str(nombre),
        "country": str(pais),
        "national": bool(base.get("national", False)),
    }


def _fecha_partido(fixture_item: dict) -> str:
    for candidato in (
        fixture_item.get("date"),
        fixture_item.get("start_time"),
        fixture_item.get("timestamp"),
        fixture_item.get("fixture", {}).get("date") if isinstance(fixture_item.get("fixture"), dict) else "",
    ):
        if candidato is not None and str(candidato).strip():
            return str(candidato)
    return ""


def _extraer_goles_partido(fixture_item: dict) -> tuple[int | None, int | None]:
    goals = fixture_item.get("goals") if isinstance(fixture_item.get("goals"), dict) else {}
    score = fixture_item.get("score") if isinstance(fixture_item.get("score"), dict) else {}

    gh = goals.get("home") if goals.get("home") is not None else fixture_item.get("home_goals")
    ga = goals.get("away") if goals.get("away") is not None else fixture_item.get("away_goals")

    if (gh is None or ga is None) and isinstance(score.get("fulltime"), dict):
        gh = gh if gh is not None else score["fulltime"].get("home")
        ga = ga if ga is not None else score["fulltime"].get("away")

    if (gh is None or ga is None) and isinstance(score, dict):
        gh = gh if gh is not None else score.get("home")
        ga = ga if ga is not None else score.get("away")

    try:
        return (int(gh), int(ga)) if gh is not None and ga is not None else (None, None)
    except (ValueError, TypeError):
        return None, None


def _extraer_ids_equipos_partido(fixture_item: dict) -> tuple[int | None, int | None]:
    teams = fixture_item.get("teams") if isinstance(fixture_item.get("teams"), dict) else {}
    home_obj = teams.get("home") if isinstance(teams.get("home"), dict) else {}
    away_obj = teams.get("away") if isinstance(teams.get("away"), dict) else {}

    hid = home_obj.get("id") or fixture_item.get("home_team_id") or fixture_item.get("homeId")
    aid = away_obj.get("id") or fixture_item.get("away_team_id") or fixture_item.get("awayId")

    try:
        return (int(hid) if hid is not None else None, int(aid) if aid is not None else None)
    except (ValueError, TypeError):
        return None, None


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
        for param_nombre in ("search", "name"):
            if usar_pais:
                params: tuple[tuple[str, str], ...] = ((param_nombre, consulta), ("country", pais_limpio))
                data = api_get("teams", params, api_key)
                if data.get("errors"):
                    raise RuntimeError(str(data["errors"]))
                res = [_normalizar_equipo_item(x) for x in _extraer_lista_payload(data)]
                res = [x for x in res if x.get("id") and x.get("name")]
                if res:
                    return res

            data_sin_pais = api_get("teams", ((param_nombre, consulta),), api_key)
            if data_sin_pais.get("errors"):
                raise RuntimeError(str(data_sin_pais["errors"]))
            res_sin_pais = [_normalizar_equipo_item(x) for x in _extraer_lista_payload(data_sin_pais)]
            res_sin_pais = [x for x in res_sin_pais if x.get("id") and x.get("name")]
            if res_sin_pais:
                return res_sin_pais

    return []


def buscar_equipo_api(nombre: str, api_key: str, pais_filtro: str | None = None) -> dict | None:
    resultados = _consultar_teams_con_fallbacks(nombre, api_key, pais_filtro=pais_filtro)
    if not resultados:
        return None

    objetivo = normalizar_texto(preparar_nombre_busqueda(nombre))
    objetivo_raw = normalizar_texto(nombre)

    for team in resultados:
        nom_api = normalizar_texto(team.get("name", ""))
        if nom_api in {objetivo, objetivo_raw}:
            return team

    for team in resultados:
        if not team.get("national", False):
            return team

    return resultados[0]


def obtener_promedios_10_api(team_id: int, api_key: str) -> dict | None:
    data = api_get(f"teams/{team_id}/results", (("limit", "20"),), api_key)
    errores = data.get("errors")
    if errores:
        raise RuntimeError(str(errores))

    partidos = _extraer_lista_payload(data)
    if not partidos:
        return None

    partidos_ordenados = sorted(partidos, key=_fecha_partido, reverse=True)[:10]

    gf_total = 0
    gc_total = 0
    over_25_count = 0
    validos = 0

    for f in partidos_ordenados:
        gh, ga = _extraer_goles_partido(f)
        if gh is None or ga is None:
            continue

        if (gh + ga) > 2:
            over_25_count += 1

        home_id, away_id = _extraer_ids_equipos_partido(f)
        if home_id == int(team_id):
            gf_total += gh
            gc_total += ga
            validos += 1
        elif away_id == int(team_id):
            gf_total += ga
            gc_total += gh
            validos += 1
        else:
            gf_total += gh
            gc_total += ga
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
    data = api_get(f"h2h/{team_local_id}/{team_vis_id}/direct", (), api_key)
    errores = data.get("errors")
    if errores:
        return None

    partidos = _extraer_lista_payload(data)
    if not partidos:
        return None

    partidos_ordenados = sorted(partidos, key=_fecha_partido, reverse=True)[:6]

    total_goles = 0
    validos = 0
    for f in partidos_ordenados:
        gh, ga = _extraer_goles_partido(f)
        if gh is not None and ga is not None:
            total_goles += gh + ga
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
        parejas = parejas_franja
    elif len(parejas_full) >= len(parejas_franja):
        parejas = parejas_full
    else:
        parejas = parejas_franja

    total = len(parejas)
    if total == 0:
        return {
            "marcadores": [],
            "total": 0,
            "pct_over": None,
            "pct_under": None,
            "gf_prom": None,
            "gc_prom": None,
        }

    over_count = sum(1 for g1, g2 in parejas if (g1 + g2) > 2)
    pct_over = round((over_count / total) * 100.0, 1)
    pct_under = round(100.0 - pct_over, 1)

    gf_sum = sum(g1 for g1, _ in parejas)
    gc_sum = sum(g2 for _, g2 in parejas)
    gf_prom = round(min(6.0, max(0.0, gf_sum / total)), 2)
    gc_prom = round(min(6.0, max(0.0, gc_sum / total)), 2)

    return {
        "marcadores": [f"{g1}-{g2}" for g1, g2 in parejas],
        "total": total,
        "pct_over": pct_over,
        "pct_under": pct_under,
        "gf_prom": gf_prom,
        "gc_prom": gc_prom,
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

    prob_imp_empate = min(0.50, max(0.08, 1.0 / cuota_empate))
    empates_keys = [k for k in norm if k[0] == k[1]]
    no_empates_keys = [k for k in norm if k[0] != k[1]]

    p_emp_actual = sum(norm[k] for k in empates_keys)
    p_no_emp_actual = sum(norm[k] for k in no_empates_keys)

    if p_emp_actual <= 0 or p_no_emp_actual <= 0:
        return norm

    p_emp_obj = min(0.55, max(0.05, (0.85 * p_emp_actual) + (0.15 * prob_imp_empate)))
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
        signo = "Empate (X)" if i == j else ("Local (1)" if i > j else "Visitante (2)")
        top_3.append(
            {
                "rango": rango,
                "marcador": f"{i} - {j}",
                "prob": round(p * 100, 1),
                "cuota_justa": round(cuota_justa, 2),
                "mercado_goles": "-2.5 goles" if i + j <= 2 else "+2.5 goles",
                "signo": signo,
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

    opciones.sort(key=lambda item: item["edge"], reverse=True)

    return {
        "xg_total": probs["xg_total"],
        "p_under_25": round(p_under * 100, 1),
        "p_over_25": round(p_over * 100, 1),
        "p_empate": round(p_empate * 100, 1),
        "rho": probs["rho"],
        "apostar": len(opciones) > 0,
        "mejor_opcion": opciones[0] if opciones else None,
        "opciones_validas": opciones,
        "desglose": desglose,
    }


def _inicializar_estado() -> None:
    for clave, valor in VALORES_POR_DEFECTO.items():
        if clave not in st.session_state:
            st.session_state[clave] = valor


def _restablecer_valores() -> None:
    for clave, valor in VALORES_POR_DEFECTO.items():
        st.session_state[clave] = valor
    st.session_state["uploader_version"] = st.session_state.get("uploader_version", 0) + 1


def _aplicar_datos_ocr(texto_ocr: str, texto_franja: str = "") -> dict:
    res = extraer_resultados_captura(texto_ocr, texto_franja)
    actualizado: dict[str, object] = {
        "marcadores": res["marcadores"],
        "total": res["total"],
        "pct_over": res["pct_over"],
        "pct_under": res["pct_under"],
        "gf_prom": res["gf_prom"],
        "gc_prom": res["gc_prom"],
    }

    if res["total"] > 0 and res["gf_prom"] is not None and res["gc_prom"] is not None:
        st.session_state["gf_local_10"] = res["gf_prom"]
        st.session_state["gc_local_10"] = res["gc_prom"]
        st.session_state["gf_vis_10"] = max(0.20, round(res["gc_prom"] * 0.95 + 0.10, 2))
        st.session_state["gc_vis_10"] = max(0.20, round(res["gf_prom"] * 0.95 + 0.10, 2))

    if res["total"] > 0 and res["pct_over"] is not None and res["pct_under"] is not None:
        st.session_state["pct_over_local_10"] = res["pct_over"]
        st.session_state["pct_under_local_10"] = res["pct_under"]
        st.session_state["pct_over_vis_10"] = res["pct_over"]
        st.session_state["pct_under_vis_10"] = res["pct_under"]

    st.session_state["marcadores_ocr"] = res["marcadores"]
    return actualizado


def main() -> None:
    _inicializar_estado()
    up_ver = st.session_state.get("uploader_version", 0)

    st.title("⚽ Detector de Goles (+2.5 / -2.5)")
    st.caption(
        "Lectura OCR de resultados (% +2.5 / -2.5), 3 resultados exactos más potentes y envío directo a Betdiary.io."
    )

    with st.expander("Ajustes de API-Football, OCR y filtros"):
        api_key_input = st.text_input(
            "API Key (GOAL_KEY / API_FOOTBALL_KEY)",
            type="password",
            help="Si lo dejas vacío, se leerá de st.secrets.",
        )
        col_f1, col_f2, col_f3 = st.columns(3)
        min_edge_pct = col_f1.number_input(
            "Ventaja mínima (%)",
            min_value=0.0,
            max_value=30.0,
            step=0.5,
            value=4.0,
        )
        min_prob_pct = col_f2.number_input(
            "Probabilidad mínima (%)",
            min_value=45.0,
            max_value=85.0,
            step=1.0,
            value=51.0,
        )
        min_cuota = col_f3.number_input(
            "Cuota mínima",
            min_value=1.10,
            max_value=3.00,
            step=0.05,
            value=1.45,
        )

    api_key = obtener_api_key(api_key_input)

    st.subheader("1. Captura de partido y últimos 10 partidos (opcional)")
    img_captura = st.file_uploader(
        "Captura de partido / últimos 10 partidos",
        type=["png", "jpg", "jpeg", "webp"],
        key=f"captura_unica_v{up_ver}",
    )

    if img_captura is not None:
        img_bytes = img_captura.getvalue()
        firma_actual = hashlib.md5(img_bytes).hexdigest()
        if st.session_state.get("ocr_firma") != firma_actual:
            st.session_state["ocr_firma"] = firma_actual
            texto_full = ejecutar_ocr_bytes(img_bytes)
            texto_franja = ejecutar_ocr_franja_marcadores(img_bytes)
            res_ocr = _aplicar_datos_ocr(texto_full, texto_franja)
            loc_ocr, vis_ocr = sugerir_equipos_candidatos(texto_full)
            if loc_ocr and not st.session_state.get("equipo_local_txt"):
                st.session_state["equipo_local_txt"] = loc_ocr
            if vis_ocr and not st.session_state.get("equipo_visitante_txt"):
                st.session_state["equipo_visitante_txt"] = vis_ocr
            if res_ocr["marcadores"]:
                st.session_state["marcadores_ocr"] = res_ocr["marcadores"]
            st.rerun()

        st.image(img_captura, caption=img_captura.name, width=320)
        if st.session_state.get("marcadores_ocr"):
            st.caption(f"Marcadores detectados: {', '.join(st.session_state['marcadores_ocr'])}")
    elif st.session_state.get("ocr_firma"):
        st.session_state["ocr_firma"] = ""
        st.session_state["marcadores_ocr"] = []

    st.subheader("2. Partido, país y cuotas manuales de Winamax")
    col_e1, col_e2 = st.columns(2)
    with col_e1:
        st.text_input("Equipo Local", key="equipo_local_txt")
        st.text_input("País Equipo Local", placeholder="Detección automática con API-Football", key="pais_local_txt")
    with col_e2:
        st.text_input("Equipo Visitante", key="equipo_visitante_txt")
        st.text_input("País Equipo Visitante", placeholder="Detección automática con API-Football", key="pais_visitante_txt")

    b1, b2 = st.columns(2)
    with b1:
        if st.button("🔄 Buscar promedios reales en API-Football"):
            if not api_key:
                st.session_state["api_warn_msg"] = "Configura GOAL_KEY o API_FOOTBALL_KEY para consultar la API."
            else:
                st.session_state["api_warn_msg"] = ""
                try:
                    t_loc = buscar_equipo_api(
                        st.session_state["equipo_local_txt"],
                        api_key,
                        pais_filtro=st.session_state["pais_local_txt"],
                    )
                    t_vis = buscar_equipo_api(
                        st.session_state["equipo_visitante_txt"],
                        api_key,
                        pais_filtro=st.session_state["pais_visitante_txt"],
                    )
                    mensajes = []
                    if t_loc:
                        if not st.session_state["pais_local_txt"] and t_loc.get("country"):
                            st.session_state["pais_local_txt"] = formatear_pais_detectado(t_loc["country"])
                        stats_l = obtener_promedios_10_api(int(t_loc["id"]), api_key)
                        if stats_l:
                            st.session_state["gf_local_10"] = stats_l["gf_prom"]
                            st.session_state["gc_local_10"] = stats_l["gc_prom"]
                            st.session_state["pct_over_local_10"] = stats_l["pct_over_25"]
                            st.session_state["pct_under_local_10"] = stats_l["pct_under_25"]
                            mensajes.append(
                                f"{t_loc['name']}: {stats_l['gf_prom']}/{stats_l['gc_prom']} (Over {stats_l['pct_over_25']}%)"
                            )
                    if t_vis:
                        if not st.session_state["pais_visitante_txt"] and t_vis.get("country"):
                            st.session_state["pais_visitante_txt"] = formatear_pais_detectado(t_vis["country"])
                        stats_v = obtener_promedios_10_api(int(t_vis["id"]), api_key)
                        if stats_v:
                            st.session_state["gf_vis_10"] = stats_v["gf_prom"]
                            st.session_state["gc_vis_10"] = stats_v["gc_prom"]
                            st.session_state["pct_over_vis_10"] = stats_v["pct_over_25"]
                            st.session_state["pct_under_vis_10"] = stats_v["pct_under_25"]
                            mensajes.append(
                                f"{t_vis['name']}: {stats_v['gf_prom']}/{stats_v['gc_prom']} (Over {stats_v['pct_over_25']}%)"
                            )
                    if t_loc and t_vis:
                        h2h = obtener_h2h_api(int(t_loc["id"]), int(t_vis["id"]), api_key)
                        if h2h:
                            st.session_state["goles_h2h_prom"] = h2h["goles_prom"]
                            st.session_state["usar_h2h"] = True
                            mensajes.append(f"H2H ({h2h['partidos']}): {h2h['goles_prom']} goles")
                    st.session_state["api_info_msg"] = (
                        " · ".join(mensajes) if mensajes else "Sin datos de partidos recientes."
                    )
                except Exception as exc:
                    st.session_state["api_warn_msg"] = f"Error consultando la API: {exc}"
    with b2:
        if st.button("🧹 Limpiar todo"):
            _restablecer_valores()
            st.rerun()

    if st.session_state.get("api_info_msg"):
        st.info(st.session_state["api_info_msg"])
    if st.session_state.get("api_warn_msg"):
        st.warning(st.session_state["api_warn_msg"])

    ck1, ck2, ck3 = st.columns(3)
    eval_over = ck1.checkbox("Evaluar +2.5 goles", key="evaluar_over_25")
    eval_under = ck2.checkbox("Evaluar -2.5 goles", key="evaluar_under_25")
    usar_emp = ck3.checkbox("Usar cuota empate (X)", key="usar_cuota_empate")

    q1, q2, q3 = st.columns(3)
    c_over_txt = q1.text_input("Cuota +2.5 (Winamax)", placeholder="Ej. 1,75", key="cuota_over_25_txt")
    c_under_txt = q2.text_input("Cuota -2.5 (Winamax)", placeholder="Ej. 2,05", key="cuota_under_25_txt")
    c_emp_txt = q3.text_input("Cuota Empate X (Winamax)", placeholder="Ej. 3,20", key="cuota_empate_txt")

    st.number_input("Importe / Stake (€ o unidades para Betdiary)", min_value=0.1, step=1.0, key="stake_betdiary")

    with st.expander("3. Promedios y % +2.5 / -2.5 por equipo"):
        c1, c2, c3, c4 = st.columns(4)
        gf_l = c1.number_input("GF Local", min_value=0.0, max_value=8.0, step=0.05, key="gf_local_10")
        gc_l = c2.number_input("GC Local", min_value=0.0, max_value=8.0, step=0.05, key="gc_local_10")
        gf_v = c3.number_input("GF Visitante", min_value=0.0, max_value=8.0, step=0.05, key="gf_vis_10")
        gc_v = c4.number_input("GC Visitante", min_value=0.0, max_value=8.0, step=0.05, key="gc_vis_10")

        o1, o2, o3, o4 = st.columns(4)
        pct_o_l = o1.number_input("% Over 2.5 Local", min_value=0.0, max_value=100.0, step=1.0, key="pct_over_local_10")
        o2.number_input("% Under 2.5 Local", min_value=0.0, max_value=100.0, step=1.0, key="pct_under_local_10")
        pct_o_v = o3.number_input("% Over 2.5 Visitante", min_value=0.0, max_value=100.0, step=1.0, key="pct_over_vis_10")
        o4.number_input("% Under 2.5 Visitante", min_value=0.0, max_value=100.0, step=1.0, key="pct_under_vis_10")

        h1, h2 = st.columns([1, 2])
        usar_h2h = h1.checkbox("Incluir H2H", key="usar_h2h")
        goles_h2h = h2.number_input("Promedio goles H2H", min_value=0.0, max_value=10.0, step=0.05, key="goles_h2h_prom")

    st.divider()
    st.subheader("4. Análisis del modelo")
    if st.button("Calcular recomendación", type="primary"):
        st.session_state["mostrar_analisis"] = True

    if st.session_state.get("mostrar_analisis"):
        c_over = parsear_cuota(c_over_txt) if eval_over else None
        c_under = parsear_cuota(c_under_txt) if eval_under else None
        c_emp = parsear_cuota(c_emp_txt) if usar_emp else None

        xg_l, xg_v = calcular_xg_moderado(
            gf_local_10=float(gf_l),
            gc_local_10=float(gc_l),
            gf_vis_10=float(gf_v),
            gc_vis_10=float(gc_v),
            goles_h2h_prom=float(goles_h2h) if usar_h2h else None,
            pais_local=st.session_state["pais_local_txt"],
            pais_visitante=st.session_state["pais_visitante_txt"],
            cuota_empate=c_emp,
            pct_over_local=float(pct_o_l),
            pct_over_vis=float(pct_o_v),
        )

        evaluacion = evaluar_entrada_25(
            xg_local=xg_l,
            xg_visitante=xg_v,
            cuota_over_25=c_over,
            cuota_under_25=c_under,
            cuota_empate=c_emp,
            min_edge=float(min_edge_pct) / 100.0,
            min_cuota_over=float(min_cuota),
            min_cuota_under=float(min_cuota),
            min_prob_over=float(min_prob_pct) / 100.0,
            min_prob_under=float(min_prob_pct) / 100.0,
        )

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("xG (L / V)", f"{xg_l:.2f} / {xg_v:.2f}")
        m2.metric("xG Total", f"{evaluacion['xg_total']:.2f}")
        m3.metric("Prob. +2.5", f"{evaluacion['p_over_25']:.1f}%")
        m4.metric("Prob. -2.5", f"{evaluacion['p_under_25']:.1f}%")

        if evaluacion["apostar"] and evaluacion["mejor_opcion"]:
            mejor = evaluacion["mejor_opcion"]
            st.markdown(
                f"<div style='background:#dcfce7;color:#166534;padding:12px 14px;border-radius:6px;font-weight:700;'>"
                f"🟢 SÍ APOSTAR — {mejor['mercado']} @ {mejor['cuota']:.2f} "
                f"(Prob. {mejor['prob_modelo']:.1f}%, Ventaja {mejor['edge']:+.1f}%, EV {mejor['ev']:+.3f})"
                f"</div>",
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                "<div style='background:#fee2e2;color:#991b1b;padding:12px 14px;border-radius:6px;font-weight:700;'>"
                "🔴 NO APOSTAR"
                "</div>",
                unsafe_allow_html=True,
            )

        if evaluacion["desglose"]:
            st.dataframe(pd.DataFrame(evaluacion["desglose"]), use_container_width=True, hide_index=True)

        st.subheader("Top 3 Resultados Exactos")
        top3 = top_3_resultados_exactos(xg_l, xg_v, cuota_empate=c_emp)
        st.dataframe(pd.DataFrame(top3), use_container_width=True, hide_index=True)


if __name__ == "__main__":
    main()
