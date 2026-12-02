import math
import re
import unicodedata
from collections import Counter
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
    "PANTIOOS",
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


def registrar_aviso_ocr(mensaje: str) -> None:
    if not mensaje:
        return
    actual = str(st.session_state.get("ocr_error_msg", "") or "")
    if mensaje not in actual:
        st.session_state["ocr_error_msg"] = f"{actual} | {mensaje}".strip(" |") if actual else mensaje


@st.cache_data(show_spinner=False)
def comprobar_tesseract_instalado() -> tuple[bool, str]:
    try:
        version = pytesseract.get_tesseract_version()
        return True, str(version)
    except pytesseract.TesseractNotFoundError:
        return False, "No se encontró el ejecutable de Tesseract OCR en el sistema."
    except Exception as exc:
        return False, f"No se pudo verificar Tesseract OCR: {exc}"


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
        fixture_item.get("fixture", {}).get("date")
        if isinstance(fixture_item.get("fixture"), dict)
        else "",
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


def _consultar_teams_con_fallbacks(
    nombre: str, api_key: str, pais_filtro: str | None = None
) -> list[dict]:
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
        if sin_siglas and all(
            normalizar_texto(x) != normalizar_texto(sin_siglas) for x in candidatos
        ):
            candidatos.append(sin_siglas)

    pais_limpio = (pais_filtro or "").strip()
    usar_pais = bool(
        pais_limpio and normalizar_texto(pais_limpio) not in {"otro", "otro / general", "general"}
    )

    for consulta in candidatos:
        for param_nombre in ("search", "name"):
            if usar_pais:
                params: tuple[tuple[str, str], ...] = (
                    (param_nombre, consulta),
                    ("country", pais_limpio),
                )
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
            res_sin_pais = [
                _normalizar_equipo_item(x) for x in _extraer_lista_payload(data_sin_pais)
            ]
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


def preparar_imagen_ocr(imagen: Image.Image, escala_minima: int = 2200) -> Image.Image:
    img = imagen.convert("RGB")
    w, h = img.size
    if max(w, h) < escala_minima:
        escala = escala_minima / max(w, h)
        img = img.resize(
            (max(1, int(w * escala)), max(1, int(h * escala))),
            Image.Resampling.LANCZOS,
        )

    gris = ImageOps.grayscale(img)
    gris = ImageEnhance.Contrast(gris).enhance(1.75)
    gris = ImageEnhance.Sharpness(gris).enhance(1.65)
    return gris


def recortar_columna_marcadores(imagen: Image.Image) -> Image.Image:
    """Prepara una captura recortada de marcadores (o toma la franja derecha si es pantalla completa)."""
    img = imagen.convert("RGB")
    w, h = img.size
    if w < int(h * 0.65) or max(w, h) <= 900:
        recorte = ImageOps.expand(img, border=24, fill=(255, 255, 255))
    else:
        left = int(w * 0.45)
        top = int(h * 0.02)
        recorte = ImageOps.expand(img.crop((left, top, w, h)), border=20, fill=(255, 255, 255))

    rw, rh = recorte.size
    if max(rw, rh) < 2200:
        escala = 2200 / max(rw, rh)
        recorte = recorte.resize(
            (max(1, int(rw * escala)), max(1, int(rh * escala))),
            Image.Resampling.LANCZOS,
        )
    gris = ImageOps.grayscale(recorte)
    gris = ImageEnhance.Contrast(gris).enhance(1.85)
    gris = ImageEnhance.Sharpness(gris).enhance(1.75)
    return gris


def _correr_tesseract(imagen_proc: Image.Image, psm: int, solo_digitos: bool = False) -> str:
    whitelist_arg = (
        " -c tessedit_char_whitelist=0123456789-–:\n " if solo_digitos else ""
    )
    config = f"--oem 3 --psm {psm}{whitelist_arg}"
    if solo_digitos:
        return pytesseract.image_to_string(imagen_proc, lang="eng", config=config)
    try:
        return pytesseract.image_to_string(imagen_proc, lang="spa+eng", config=config)
    except pytesseract.TesseractError:
        return pytesseract.image_to_string(imagen_proc, lang="eng", config=config)


@st.cache_data(show_spinner=False)
def _ocr_bytes_cached(img_bytes: bytes, psm: int = 6) -> tuple[str, str]:
    try:
        imagen = Image.open(BytesIO(img_bytes))
        procesada = preparar_imagen_ocr(imagen, escala_minima=2200)
        texto = _correr_tesseract(procesada, psm=psm, solo_digitos=False)
        if len(_extraer_parejas_de_texto(texto, limite=20)) < 4:
            for psm_alt in (4, 11):
                if psm_alt == psm:
                    continue
                texto_alt = _correr_tesseract(procesada, psm=psm_alt, solo_digitos=False)
                if len(_extraer_parejas_de_texto(texto_alt, limite=20)) > len(
                    _extraer_parejas_de_texto(texto, limite=20)
                ):
                    texto = texto_alt
        return texto, ""
    except pytesseract.TesseractNotFoundError:
        return "", "Tesseract OCR no está instalado o no figura en el PATH del sistema."
    except Exception as exc:
        return "", f"Error al ejecutar OCR en la imagen: {exc}"


def ejecutar_ocr_bytes(img_bytes: bytes, psm: int = 6) -> str:
    texto, err = _ocr_bytes_cached(img_bytes, psm=psm)
    if err:
        registrar_aviso_ocr(err)
    return texto


@st.cache_data(show_spinner=False)
def _ocr_columna_marcadores_cached(img_bytes: bytes) -> tuple[str, str]:
    try:
        imagen = Image.open(BytesIO(img_bytes))
        col = recortar_columna_marcadores(imagen)
        texto_4 = _correr_tesseract(col, psm=4, solo_digitos=True)
        texto_6 = _correr_tesseract(col, psm=6, solo_digitos=True)
        p4 = len(_extraer_parejas_de_texto(texto_4, limite=20))
        p6 = len(_extraer_parejas_de_texto(texto_6, limite=20))
        if p4 >= p6:
            return texto_4, ""
        return texto_6, ""
    except pytesseract.TesseractNotFoundError:
        return "", "Tesseract OCR no está instalado o no figura en el PATH del sistema."
    except Exception as exc:
        return "", f"Error al leer la columna de marcadores con OCR: {exc}"


def ejecutar_ocr_columna_marcadores(img_bytes: bytes) -> str:
    texto, err = _ocr_columna_marcadores_cached(img_bytes)
    if err:
        registrar_aviso_ocr(err)
    return texto


def _seleccionar_lineas_fila_equipo(texto_ocr: str, nombre_equipo: str) -> list[str]:
    lineas_utiles = [l.strip() for l in texto_ocr.splitlines() if l.strip()]
    if not lineas_utiles:
        return []

    tokens_eq = [
        t
        for t in re.findall(r"[a-z]{3,}", normalizar_texto(nombre_equipo))
        if t not in {"fc", "cd", "csd", "cf", "ud", "atl", "ind", "club", "deportes", "sp"}
    ]
    if not tokens_eq:
        return lineas_utiles

    coincidentes: list[str] = []
    for idx, linea in enumerate(lineas_utiles):
        n_linea = normalizar_texto(linea)
        if any(tok in n_linea for tok in tokens_eq):
            coincidentes.append(linea)
            if idx + 1 < len(lineas_utiles) and re.search(r"\d", lineas_utiles[idx + 1]):
                coincidentes.append(lineas_utiles[idx + 1])

    if coincidentes:
        con_par = [
            l
            for l in coincidentes
            if re.search(
                r"(?<![A-Za-z0-9])\d+(?:[.,]\d+)?\s*[:/]\s*\d+(?:[.,]\d+)?(?![A-Za-z0-9])", l
            )
        ]
        return con_par if con_par else coincidentes

    return lineas_utiles


def extraer_gf_gc_de_captura(texto_ocr: str, nombre_equipo: str = "") -> dict | None:
    """Extrae GF y GC (promedios o calculados desde G:GC y PJ) de la fila del equipo."""
    if not texto_ocr or not texto_ocr.strip():
        return None

    pool_lineas = _seleccionar_lineas_fila_equipo(texto_ocr, nombre_equipo)
    texto_objetivo = "\n".join(pool_lineas)

    m_par = re.search(
        r"(?<![A-Za-z0-9])(\d+(?:[.,]\d+)?)\s*[:/]\s*(\d+(?:[.,]\d+)?)(?![A-Za-z0-9])",
        texto_objetivo,
    )
    if not m_par:
        m_par = re.search(
            r"(?<![A-Za-z0-9])(\d+(?:[.,]\d+)?)\s*[-–]\s*(\d+(?:[.,]\d+)?)(?![A-Za-z0-9])",
            texto_objetivo,
        )

    if not m_par:
        return None

    gf_raw = float(m_par.group(1).replace(",", "."))
    gc_raw = float(m_par.group(2).replace(",", "."))

    pj = 0
    texto_antes_par = texto_objetivo[: m_par.start()]
    nums_antes = [int(x) for x in re.findall(r"\b(\d{1,2})\b", texto_antes_par)]
    for n in nums_antes:
        if 5 <= n <= 50 and float(n) != gf_raw and float(n) != gc_raw:
            pj = n
            break

    if not pj:
        for linea in pool_lineas:
            nums_int = [int(x) for x in re.findall(r"\b(\d{1,2})\b", linea)]
            for n in nums_int:
                if 5 <= n <= 50 and float(n) != gf_raw and float(n) != gc_raw:
                    pj = n
                    break
            if pj:
                break

    if gf_raw > 6.0 or gc_raw > 6.0:
        divisor = pj if pj >= 1 else 10
        gf_prom = round(min(4.50, max(0.20, gf_raw / divisor)), 2)
        gc_prom = round(min(4.50, max(0.20, gc_raw / divisor)), 2)
        origen = f"tabla ({gf_raw:g}:{gc_raw:g} / {divisor} PJ)"
    else:
        gf_prom = round(min(4.50, max(0.20, gf_raw)), 2)
        gc_prom = round(min(4.50, max(0.20, gc_raw)), 2)
        origen = f"directo ({gf_raw:.2f} / {gc_raw:.2f})"

    return {
        "gf": gf_prom,
        "gc": gc_prom,
        "origen": origen,
        "raw": texto_ocr.strip(),
    }


def _linea_es_fecha_o_hora(linea: str) -> bool:
    if re.search(r"\b\d{4}\b", linea):
        return True
    if re.search(r"\b\d{1,2}[./-]\d{1,2}(?:[./-]\d{1,4})?\b", linea):
        return True
    if re.search(r"\b(?:0?\d|1\d|2[0-3]):(?:00|15|30|45)\b", linea):
        return True
    return False


def _linea_parece_encabezado_o_cruce(linea: str) -> bool:
    bajo = normalizar_texto(linea)
    if re.search(r"\bvs\.?\b", bajo) or "@" in linea:
        return True
    if any(
        palabra in bajo.upper()
        for palabra in {"ULTIMOS PARTIDOS", "PARTICOS", "PARTIDOS", "ROAD", "HOME", "AWAY"}
    ):
        return True
    return False


def _extraer_parejas_de_texto(texto: str, limite: int = 10) -> list[tuple[int, int]]:
    if not texto or not texto.strip():
        return []

    marcadores_directos: list[tuple[int, int]] = []
    digitos_fila: list[int] = []

    for linea in texto.splitlines():
        l_limpia = linea.strip()
        if not l_limpia or _linea_es_fecha_o_hora(l_limpia):
            continue

        if re.search(r"[$¢€£¥©®™°|{}~<>\\#_*=]", l_limpia):
            continue

        parejas = list(
            re.finditer(r"(?<![.,\d])(\d)\s*[-–:]\s*(\d)(?![.,\d])", l_limpia)
        )
        if parejas:
            for m in parejas:
                g1, g2 = int(m.group(1)), int(m.group(2))
                if 0 <= g1 <= 9 and 0 <= g2 <= 9:
                    marcadores_directos.append((g1, g2))
            continue

        if _linea_parece_encabezado_o_cruce(l_limpia):
            continue

        sin_competicion = re.sub(
            r"\b(?:2D|1D|3D|SL|CUP|AC|U19|U21|CCC|TPL|CHN|L2|L1)\b",
            " ",
            l_limpia,
            flags=re.IGNORECASE,
        )
        tokens_num = re.findall(r"(?:^|[\s:])([0-9])(?=$|[\s:])", sin_competicion)
        if len(tokens_num) > 3:
            continue

        for tok in tokens_num:
            digitos_fila.append(int(tok))

    if len(marcadores_directos) >= max(4, len(digitos_fila) // 2):
        return marcadores_directos[:limite] if limite > 0 else marcadores_directos

    parejas_apiladas: list[tuple[int, int]] = []
    for idx in range(0, len(digitos_fila) - 1, 2):
        parejas_apiladas.append((digitos_fila[idx], digitos_fila[idx + 1]))

    if parejas_apiladas:
        return parejas_apiladas[:limite] if limite > 0 else parejas_apiladas

    return marcadores_directos[:limite] if limite > 0 else marcadores_directos


def _detectar_equipos_bloques_ultimos_partidos(texto_ocr: str) -> list[str]:
    encontrados: list[str] = []
    for linea in texto_ocr.splitlines():
        n_linea = normalizar_texto(linea)
        if not any(
            etiqueta in n_linea
            for etiqueta in ("ultimos partidos:", "ultimos particos:", "uliimos pantioos:")
        ):
            continue
        m = re.search(
            r"(?:ultimos partidos|ultimos particos|uliimos pantioos):\s*(.+)",
            n_linea,
            flags=re.IGNORECASE,
        )
        if m:
            limpio = re.sub(r"[^a-z0-9\s]", " ", m.group(1)).strip()
            limpio = re.sub(r"\s+", " ", limpio)
            candidato = limpio.title()
            if _es_nombre_equipo_valido(candidato) and candidato not in encontrados:
                encontrados.append(candidato)
    return encontrados


def _detectar_equipo_dominante_en_historial(texto_ocr: str) -> str:
    bloques = _detectar_equipos_bloques_ultimos_partidos(texto_ocr)
    if bloques:
        return bloques[0].lower()

    conteo: Counter[str] = Counter()
    for linea in texto_ocr.splitlines():
        l_limpia = linea.strip()
        if (
            not l_limpia
            or _linea_es_fecha_o_hora(l_limpia)
            or _linea_parece_encabezado_o_cruce(l_limpia)
        ):
            continue
        limpia_nom = re.sub(r"[^A-Za-zÁÉÍÓÚÜØÑáéíóúüøñ\s]", " ", l_limpia)
        limpia_nom = re.sub(r"\s+", " ", limpia_nom).strip()
        if _es_nombre_equipo_valido(limpia_nom):
            conteo[normalizar_texto(limpia_nom)] += 1

    if conteo:
        mejor_eq, veces = conteo.most_common(1)[0]
        if veces >= 2:
            return mejor_eq
    return ""


def _estimar_gf_gc_por_posicion(
    texto_ocr: str, parejas: list[tuple[int, int]]
) -> tuple[float | None, float | None]:
    if not parejas:
        return None, None

    equipo_obj = _detectar_equipo_dominante_en_historial(texto_ocr)
    tokens_obj = [
        t
        for t in re.findall(r"[a-z]{3,}", normalizar_texto(equipo_obj))
        if t not in {"fc", "cd", "csd", "cf", "ud", "atl", "ind", "ssu", "club", "deportes"}
    ]
    if not tokens_obj:
        return None, None

    lineas_utiles = []
    for linea in texto_ocr.splitlines():
        l_limpia = linea.strip()
        if not l_limpia or _linea_es_fecha_o_hora(l_limpia):
            continue
        if re.search(r"ultimos partidos:", normalizar_texto(l_limpia), flags=re.IGNORECASE):
            continue
        lineas_utiles.append(l_limpia)

    idx_marcadores = [
        idx
        for idx, l in enumerate(lineas_utiles)
        if re.search(r"(?<![.,\d])\d\s*[-–:]\s*\d(?![.,\d])", l)
    ]

    gf_sum = 0.0
    gc_sum = 0.0
    resueltos = 0

    if len(idx_marcadores) == len(parejas):
        for pos_idx, (g1, g2) in enumerate(parejas):
            m_idx = idx_marcadores[pos_idx]
            prev_idx = idx_marcadores[pos_idx - 1] + 1 if pos_idx > 0 else max(0, m_idx - 3)
            next_idx = (
                idx_marcadores[pos_idx + 1]
                if pos_idx + 1 < len(idx_marcadores)
                else min(len(lineas_utiles), m_idx + 3)
            )

            n_arriba = normalizar_texto(" ".join(lineas_utiles[prev_idx:m_idx]))
            n_misma = normalizar_texto(lineas_utiles[m_idx])
            n_abajo = normalizar_texto(" ".join(lineas_utiles[m_idx + 1 : next_idx]))

            match_arriba = any(tok in n_arriba for tok in tokens_obj)
            match_abajo = any(tok in n_abajo for tok in tokens_obj)
            match_misma = any(tok in n_misma for tok in tokens_obj)

            if match_arriba and not match_abajo:
                gf_sum += g1
                gc_sum += g2
                resueltos += 1
            elif match_abajo and not match_arriba:
                gf_sum += g2
                gc_sum += g1
                resueltos += 1
            elif match_misma:
                pos_eq = min(
                    (n_misma.find(tok) for tok in tokens_obj if n_misma.find(tok) >= 0),
                    default=-1,
                )
                m_match = re.search(r"(?<![.,\d])\d\s*[-–:]\s*\d(?![.,\d])", n_misma)
                if m_match and pos_eq >= 0:
                    if pos_eq < m_match.start():
                        gf_sum += g1
                        gc_sum += g2
                    else:
                        gf_sum += g2
                        gc_sum += g1
                    resueltos += 1

    if resueltos == 0:
        return None, None

    total = len(parejas)
    if resueltos < total:
        media_gf = gf_sum / resueltos
        media_gc = gc_sum / resueltos
        gf_sum += media_gf * (total - resueltos)
        gc_sum += media_gc * (total - resueltos)

    return (
        round(min(2.60, max(0.30, gf_sum / total)), 2),
        round(min(2.60, max(0.30, gc_sum / total)), 2),
    )


def _resumen_bloque_equipo(texto_bloque: str, parejas_bloque: list[tuple[int, int]]) -> dict:
    total = len(parejas_bloque)
    if total == 0:
        return {
            "gf": 1.25,
            "gc": 1.15,
            "pct_over": 50.0,
            "pct_under": 50.0,
            "marcadores": [],
        }

    over_count = sum(1 for a, b in parejas_bloque if (a + b) > 2)
    pct_over = round((over_count / total) * 100.0, 1)
    pct_under = round(100.0 - pct_over, 1)

    gf_pos, gc_pos = _estimar_gf_gc_por_posicion(texto_bloque, parejas_bloque)
    if gf_pos is not None and gc_pos is not None:
        gf_prom, gc_prom = gf_pos, gc_pos
    else:
        gf_prom = round(min(2.60, max(0.30, sum(a for a, _ in parejas_bloque) / total)), 2)
        gc_prom = round(min(2.60, max(0.30, sum(b for _, b in parejas_bloque) / total)), 2)

    return {
        "gf": gf_prom,
        "gc": gc_prom,
        "pct_over": pct_over,
        "pct_under": pct_under,
        "marcadores": [f"{a}-{b}" for a, b in parejas_bloque],
    }


def extraer_resultados_captura(
    texto_ocr: str, texto_columna: str = "", texto_gfgc: str = "", nombre_equipo: str = ""
) -> dict:
    parejas_full = _extraer_parejas_de_texto(texto_ocr, limite=10)
    parejas_col = _extraer_parejas_de_texto(texto_columna, limite=10)

    if len(parejas_col) >= len(parejas_full) and parejas_col:
        parejas = parejas_col
    else:
        parejas = parejas_full

    total = len(parejas)
    resumen = (
        _resumen_bloque_equipo(texto_ocr, parejas)
        if total > 0
        else {
            "gf": None,
            "gc": None,
            "pct_over": None,
            "pct_under": None,
            "marcadores": [],
        }
    )

    gfgc_info = extraer_gf_gc_de_captura(texto_gfgc, nombre_equipo=nombre_equipo)
    gf_final = gfgc_info["gf"] if gfgc_info else resumen["gf"]
    gc_final = gfgc_info["gc"] if gfgc_info else resumen["gc"]

    return {
        "marcadores": resumen["marcadores"],
        "total": total,
        "pct_over": resumen["pct_over"],
        "pct_under": resumen["pct_under"],
        "gf_prom": gf_final,
        "gc_prom": gc_final,
        "gfgc_origen": gfgc_info["origen"] if gfgc_info else "marcadores/defecto",
        "parejas": parejas,
        "raw_ocr": texto_ocr.strip(),
        "raw_columna": texto_columna.strip(),
        "raw_gfgc": texto_gfgc.strip(),
    }


def _es_token_basura_ocr(token: str) -> bool:
    limpio = re.sub(r"[^A-Za-zÁÉÍÓÚÜØÑáéíóúüøñ]", "", token)
    bajo = normalizar_texto(limpio)
    if len(bajo) < 3:
        return True
    if bajo.upper() in PALABRAS_RUIDO:
        return True
    if len(set(bajo)) == 1:
        return True
    if len(bajo) <= 7 and re.search(r"[A-Z]{2,}[a-z]+[A-Z]|[a-z]+[A-Z]{2,}", limpio):
        return True
    if re.search(
        r"(?:aaa|eee|iii|ooo|uuu|aa|ee|ii|oo|uu|ww|bb|dd|ff|gg|hh|jj|kk|mm|pp|qq|rr|tt|vv|xx|yy|zz|bs|ts|ck|xz|zq|nr|tl)",
        bajo,
    ):
        return True
    if len(bajo) >= 5 and not re.search(r"[aeiouø]", bajo):
        return True
    return False


def _es_nombre_equipo_valido(nombre: str) -> bool:
    if any(ch in nombre for ch in (":", "/", "\\", "#", "!", "?", "@", "$", "%", "&", "*")):
        return False
    limpio = re.sub(r"[^A-Za-zÁÉÍÓÚÜØÑáéíóúüøñ0-9\s.]", "", nombre).strip()
    if len(limpio) < 4 or len(limpio) > 26:
        return False
    palabras = limpio.split()
    if not palabras or len(palabras) > 3:
        return False
    if len(palabras) == 1 and len(palabras[0]) < 4:
        return False
    if any(len(p) <= 2 for p in palabras):
        return False
    if all(len(p) <= 4 for p in palabras):
        return False
    if normalizar_texto(limpio) in {"casa", "fuera", "local", "visitante"}:
        return False
    mayus = normalizar_texto(limpio).upper()
    if any(palabra in mayus for palabra in PALABRAS_RUIDO):
        return False
    if any(_es_token_basura_ocr(p) for p in palabras):
        return False
    if sum(c.isalpha() for c in limpio) < 4:
        return False
    return True


def limpiar_lineas_ocr(texto_ocr: str) -> list[str]:
    lineas_limpias = []
    for linea in texto_ocr.splitlines():
        limpia = re.sub(r"[«»©®™°|{}~<>\\#!$%&*?]", " ", linea).strip()
        if not limpia or _linea_es_fecha_o_hora(limpia):
            continue

        limpia = re.sub(r"\bSTREAM\b", " ", limpia, flags=re.IGNORECASE)
        limpia = re.sub(r"\s+", " ", limpia).strip(" -.")
        if not limpia:
            continue

        if "_" in limpia or "=" in limpia:
            continue

        if limpia.startswith("@") or re.fullmatch(r"1\s+[xX]{1,2}\s+2", limpia):
            continue

        mayus = normalizar_texto(limpia).upper()
        if any(palabra in mayus for palabra in PALABRAS_RUIDO):
            continue

        tokens = limpia.split()
        if tokens and all(tok.isupper() and len(tok) <= 4 for tok in tokens):
            continue

        if tokens and all(_es_token_basura_ocr(tok) for tok in tokens):
            continue

        letras = sum(c.isalpha() for c in limpia)
        if letras < 4:
            continue

        lineas_limpias.append(limpia)

    return lineas_limpias


def _extraer_equipos_de_linea(linea: str) -> list[str]:
    partes = re.split(
        r"\s*(?:\bvs\.?\b|\s+-\s+|\d{1,2}:\d{2})\s*", linea, flags=re.IGNORECASE
    )
    encontrados: list[str] = []
    for parte in partes:
        if ":" in parte:
            continue
        limpia_parte = re.sub(r"\b\d+\b", "", parte).strip(" -./")
        limpia_parte = re.sub(r"\s+", " ", limpia_parte).strip()
        if not _es_nombre_equipo_valido(limpia_parte):
            continue
        if limpia_parte.isupper() and len(limpia_parte) <= 4:
            continue
        if limpia_parte not in encontrados:
            encontrados.append(limpia_parte)
    return encontrados


def sugerir_equipos_candidatos(texto_ocr: str) -> tuple[str, str]:
    bloques_eq = _detectar_equipos_bloques_ultimos_partidos(texto_ocr)
    if len(bloques_eq) >= 2:
        return bloques_eq[0], bloques_eq[1]

    lineas = limpiar_lineas_ocr(texto_ocr)
    candidatos_cruce: list[str] = []
    equipos: list[str] = []

    for linea in lineas:
        es_cruce = bool(
            re.search(r"\bvs\.?\b", linea, flags=re.IGNORECASE)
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

    if len(candidatos_cruce) >= 2:
        return candidatos_cruce[0], candidatos_cruce[1]

    if len(equipos) >= 2:
        return equipos[0], equipos[1]

    if bloques_eq:
        return bloques_eq[0], "Visitante"

    return "", ""


def extraer_datos_captura_lote(
    texto_ocr_1: str,
    texto_col_1: str = "",
    texto_ocr_2: str = "",
    texto_col_2: str = "",
    texto_gfgc_1: str = "",
    texto_gfgc_2: str = "",
    nombre_local: str = "",
    nombre_vis: str = "",
) -> dict:
    texto_combinado = "\n".join(t for t in (texto_ocr_1, texto_ocr_2) if t.strip())
    local_sug, vis_sug = sugerir_equipos_candidatos(texto_combinado)
    nom_l_ref = nombre_local or local_sug
    nom_v_ref = nombre_vis or vis_sug

    r1 = (
        extraer_resultados_captura(texto_ocr_1, texto_col_1, texto_gfgc_1, nom_l_ref)
        if any(x.strip() for x in (texto_ocr_1, texto_col_1, texto_gfgc_1))
        else None
    )
    r2 = (
        extraer_resultados_captura(texto_ocr_2, texto_col_2, texto_gfgc_2, nom_v_ref)
        if any(x.strip() for x in (texto_ocr_2, texto_col_2, texto_gfgc_2))
        else None
    )

    if r1 is not None and r2 is not None:
        res_l = {
            "gf": r1["gf_prom"] if r1["gf_prom"] is not None else 1.25,
            "gc": r1["gc_prom"] if r1["gc_prom"] is not None else 1.15,
            "pct_over": r1["pct_over"] if r1["pct_over"] is not None else 50.0,
            "pct_under": r1["pct_under"] if r1["pct_under"] is not None else 50.0,
            "marcadores": r1["marcadores"],
        }
        res_v = {
            "gf": r2["gf_prom"] if r2["gf_prom"] is not None else 1.20,
            "gc": r2["gc_prom"] if r2["gc_prom"] is not None else 1.15,
            "pct_over": r2["pct_over"] if r2["pct_over"] is not None else 50.0,
            "pct_under": r2["pct_under"] if r2["pct_under"] is not None else 50.0,
            "marcadores": r2["marcadores"],
        }
        parejas_combinadas = (r1["parejas"][:10] + r2["parejas"][:10])[:20]
        raw_ocr = (
            f"--- CAPTURA LOCAL ---\n{texto_ocr_1.strip()}\n\n--- CAPTURA VISITANTE ---\n{texto_ocr_2.strip()}"
        ).strip()
        raw_col = (
            f"--- COLUMNA LOCAL ---\n{texto_col_1.strip()}\n\n--- COLUMNA VISITANTE ---\n{texto_col_2.strip()}"
        ).strip()
        raw_gfgc = (
            f"--- GF/GC LOCAL ({r1['gfgc_origen']}) ---\n{texto_gfgc_1.strip()}\n\n"
            f"--- GF/GC VISITANTE ({r2['gfgc_origen']}) ---\n{texto_gfgc_2.strip()}"
        ).strip()
        return {
            "local": local_sug,
            "visitante": vis_sug,
            "gf_local": res_l["gf"],
            "gc_local": res_l["gc"],
            "gf_vis": res_v["gf"],
            "gc_vis": res_v["gc"],
            "pct_over_local": res_l["pct_over"],
            "pct_under_local": res_l["pct_under"],
            "pct_over_vis": res_v["pct_over"],
            "pct_under_vis": res_v["pct_under"],
            "total_marcadores": len(parejas_combinadas),
            "marcadores": [f"{a}-{b}" for a, b in parejas_combinadas],
            "marcadores_local": res_l["marcadores"],
            "marcadores_vis": res_v["marcadores"],
            "raw_ocr": raw_ocr,
            "raw_columna": raw_col,
            "raw_gfgc": raw_gfgc,
        }

    if r1 is not None and (r1["total"] > 0 or r1["gf_prom"] is not None):
        p_l = r1["parejas"][:10]
        res_l = _resumen_bloque_equipo(texto_ocr_1, p_l)
        if r1["gf_prom"] is not None:
            res_l["gf"] = r1["gf_prom"]
        if r1["gc_prom"] is not None:
            res_l["gc"] = r1["gc_prom"]
        res_v = {
            "gf": max(0.45, round(res_l["gc"] * 0.90 + 0.05, 2)),
            "gc": max(0.45, round(res_l["gf"] * 0.90 + 0.05, 2)),
            "pct_over": res_l["pct_over"],
            "pct_under": res_l["pct_under"],
            "marcadores": [],
        }
        return {
            "local": local_sug,
            "visitante": vis_sug,
            "gf_local": res_l["gf"],
            "gc_local": res_l["gc"],
            "gf_vis": res_v["gf"],
            "gc_vis": res_v["gc"],
            "pct_over_local": res_l["pct_over"],
            "pct_under_local": res_l["pct_under"],
            "pct_over_vis": res_v["pct_over"],
            "pct_under_vis": res_v["pct_under"],
            "total_marcadores": len(p_l),
            "marcadores": [f"{a}-{b}" for a, b in p_l],
            "marcadores_local": res_l["marcadores"],
            "marcadores_vis": [],
            "raw_ocr": texto_ocr_1.strip(),
            "raw_columna": texto_col_1.strip(),
            "raw_gfgc": texto_gfgc_1.strip(),
        }

    if r2 is not None and (r2["total"] > 0 or r2["gf_prom"] is not None):
        p_v = r2["parejas"][:10]
        res_v = _resumen_bloque_equipo(texto_ocr_2, p_v)
        if r2["gf_prom"] is not None:
            res_v["gf"] = r2["gf_prom"]
        if r2["gc_prom"] is not None:
            res_v["gc"] = r2["gc_prom"]
        res_l = {
            "gf": max(0.45, round(res_v["gc"] * 0.90 + 0.05, 2)),
            "gc": max(0.45, round(res_v["gf"] * 0.90 + 0.05, 2)),
            "pct_over": res_v["pct_over"],
            "pct_under": res_v["pct_under"],
            "marcadores": [],
        }
        return {
            "local": local_sug,
            "visitante": vis_sug,
            "gf_local": res_l["gf"],
            "gc_local": res_l["gc"],
            "gf_vis": res_v["gf"],
            "gc_vis": res_v["gc"],
            "pct_over_local": res_l["pct_over"],
            "pct_under_local": res_l["pct_under"],
            "pct_over_vis": res_v["pct_over"],
            "pct_under_vis": res_v["pct_under"],
            "total_marcadores": len(p_v),
            "marcadores": [f"{a}-{b}" for a, b in p_v],
            "marcadores_local": [],
            "marcadores_vis": res_v["marcadores"],
            "raw_ocr": texto_ocr_2.strip(),
            "raw_columna": texto_col_2.strip(),
            "raw_gfgc": texto_gfgc_2.strip(),
        }

    return {
        "local": local_sug,
        "visitante": vis_sug,
        "gf_local": 1.25,
        "gc_local": 1.15,
        "gf_vis": 1.20,
        "gc_vis": 1.15,
        "pct_over_local": 50.0,
        "pct_under_local": 50.0,
        "pct_over_vis": 50.0,
        "pct_under_vis": 50.0,
        "total_marcadores": 0,
        "marcadores": [],
        "marcadores_local": [],
        "marcadores_vis": [],
        "raw_ocr": texto_combinado.strip(),
        "raw_columna": "\n".join(t for t in (texto_col_1, texto_col_2) if t.strip()).strip(),
        "raw_gfgc": "\n".join(t for t in (texto_gfgc_1, texto_gfgc_2) if t.strip()).strip(),
    }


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
    cuota_local: float | None = None,
    cuota_vis: float | None = None,
    cuota_over_25: float | None = None,
    cuota_under_25: float | None = None,
    peso_h2h: float = 0.12,
    factor_localia: float = 0.05,
) -> tuple[float, float]:
    gf_l = min(max(gf_local_10, 0.25), 2.50)
    gc_l = min(max(gc_local_10, 0.25), 2.50)
    gf_v = min(max(gf_vis_10, 0.25), 2.50)
    gc_v = min(max(gc_vis_10, 0.25), 2.50)

    sin_datos_ocr_reales = (
        pct_over_local is not None
        and pct_over_vis is not None
        and abs(pct_over_local - 50.0) < 0.01
        and abs(pct_over_vis - 50.0) < 0.01
    )

    xg_local = ((gf_l + gc_v) / 2.0) * (1.0 + factor_localia)
    xg_visitante = ((gf_v + gc_l) / 2.0) * (1.0 - factor_localia)

    fac_pais_l = obtener_factor_pais(pais_local)
    fac_pais_v = obtener_factor_pais(pais_visitante)
    fac_pais_medio = (fac_pais_l + fac_pais_v) / 2.0
    xg_local *= fac_pais_medio
    xg_visitante *= fac_pais_medio

    if pct_over_local is not None and pct_over_vis is not None and not sin_datos_ocr_reales:
        pct_medio_over = (pct_over_local + pct_over_vis) / 2.0
        ajuste_tendencia = 1.0 + ((pct_medio_over - 50.0) / 100.0) * 0.35
        ajuste_tendencia = min(1.14, max(0.86, ajuste_tendencia))
        xg_local *= ajuste_tendencia
        xg_visitante *= ajuste_tendencia

    if cuota_local and cuota_vis and cuota_local > 1.05 and cuota_vis > 1.05:
        imp_l = 1.0 / cuota_local
        imp_v = 1.0 / cuota_vis
        if (imp_l + imp_v) > 0:
            ratio_1x2 = imp_l / (imp_l + imp_v)
            intensidad_1x2 = 0.55 if sin_datos_ocr_reales else 0.38
            sesgo = 1.0 + ((ratio_1x2 - 0.50) * intensidad_1x2)
            sesgo = min(1.26, max(0.74, sesgo))
            xg_local *= sesgo
            xg_visitante *= (2.0 - sesgo)

            if ratio_1x2 < 0.25 and xg_local > xg_visitante * 1.15:
                total_par = xg_local + xg_visitante
                xg_visitante = total_par * 0.62
                xg_local = total_par * 0.38
            elif ratio_1x2 > 0.75 and xg_visitante > xg_local * 1.15:
                total_par = xg_local + xg_visitante
                xg_local = total_par * 0.62
                xg_visitante = total_par * 0.38

            if sin_datos_ocr_reales:
                desequilibrio = abs(ratio_1x2 - 0.50) * 2.0
                if desequilibrio >= 0.45:
                    f_fav = min(1.14, 1.0 + ((desequilibrio - 0.45) * 0.25))
                    xg_local *= f_fav
                    xg_visitante *= f_fav

    if cuota_over_25 and cuota_under_25 and cuota_over_25 > 1.05 and cuota_under_25 > 1.05:
        imp_o = 1.0 / cuota_over_25
        imp_u = 1.0 / cuota_under_25
        if (imp_o + imp_u) > 0:
            prob_o_mercado = imp_o / (imp_o + imp_u)
            if prob_o_mercado < 0.48:
                f_under = max(0.72, 0.86 - ((0.48 - prob_o_mercado) * 0.60))
                xg_local *= f_under
                xg_visitante *= f_under
            elif prob_o_mercado > 0.56:
                f_over = min(1.14, 1.0 + ((prob_o_mercado - 0.56) * 0.45))
                xg_local *= f_over
                xg_visitante *= f_over

    if min(gc_l, gc_v) < 0.80:
        xg_local *= 0.97
        xg_visitante *= 0.97

    if cuota_empate and cuota_empate > 1.05 and (1.0 / cuota_empate) >= 0.32:
        xg_local *= 0.97
        xg_visitante *= 0.97

    if goles_h2h_prom is not None and goles_h2h_prom > 0:
        h2h_mod = min(max(goles_h2h_prom, 0.5), 4.0)
        total_base = xg_local + xg_visitante
        total_ajustado = ((1.0 - peso_h2h) * total_base) + (peso_h2h * h2h_mod)
        if total_base > 0:
            factor = total_ajustado / total_base
            xg_local *= factor
            xg_visitante *= factor

    xg_local = max(0.20, xg_local)
    xg_visitante = max(0.20, xg_visitante)
    suma_xg = xg_local + xg_visitante
    if suma_xg > MAX_XG_TOTAL_REALISTA:
        escala = MAX_XG_TOTAL_REALISTA / suma_xg
        xg_local *= escala
        xg_visitante *= escala

    return round(xg_local, 2), round(xg_visitante, 2)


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


def _prob_referencia_sin_margen(
    cuota_objetivo: float | None, cuota_opuesta: float | None
) -> float | None:
    if not cuota_objetivo or cuota_objetivo <= 1.0:
        return None
    imp_obj = 1.0 / cuota_objetivo
    if cuota_opuesta and cuota_opuesta > 1.0:
        imp_op = 1.0 / cuota_opuesta
        suma_imp = imp_obj + imp_op
        if suma_imp > 0:
            return imp_obj / suma_imp
    return imp_obj


def _motivo_fallo_filtro(
    edge: float,
    min_edge: float,
    cuota: float,
    min_cuota: float,
    prob: float,
    min_prob: float,
    xg_total: float,
    mercado: str,
) -> str:
    fallos = []
    if mercado == "+2.5 goles" and xg_total < UMBRAL_XG_MIN_OVER_25:
        fallos.append(f"xG {xg_total:.2f} < {UMBRAL_XG_MIN_OVER_25:.2f} (pide ≥3 goles)")
    if mercado == "-2.5 goles" and xg_total > UMBRAL_XG_MAX_UNDER_25:
        fallos.append(f"xG {xg_total:.2f} > {UMBRAL_XG_MAX_UNDER_25:.2f} (pide ≤2 goles)")
    if edge < min_edge:
        fallos.append(f"ventaja real {edge * 100:+.1f}% < {min_edge * 100:.1f}%")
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
    xg_total = probs["xg_total"]
    p_over = probs["p_over_25"]
    p_under = probs["p_under_25"]
    p_empate = probs["p_empate"]

    opciones = []
    desglose = []

    if cuota_over_25 and cuota_over_25 > 1.0:
        imp_over = 1.0 / cuota_over_25
        ref_over = _prob_referencia_sin_margen(cuota_over_25, cuota_under_25) or imp_over
        edge_over = p_over - ref_over
        ev_over = (p_over * cuota_over_25) - 1.0
        cumple_volumen_over = xg_total >= UMBRAL_XG_MIN_OVER_25
        pasa_over = (
            cumple_volumen_over
            and edge_over >= min_edge
            and cuota_over_25 >= min_cuota_over
            and p_over >= min_prob_over
        )
        motivo_o = _motivo_fallo_filtro(
            edge_over,
            min_edge,
            cuota_over_25,
            min_cuota_over,
            p_over,
            min_prob_over,
            xg_total,
            "+2.5 goles",
        )
        desglose.append(
            {
                "Mercado": "+2.5 goles",
                "Cuota": f"{cuota_over_25:.2f}",
                "Prob. modelo": f"{p_over * 100:.1f}%",
                "Prob. sin margen": f"{ref_over * 100:.1f}%",
                "Prob. implícita": f"{imp_over * 100:.1f}%",
                "Ventaja real": f"{edge_over * 100:+.1f}%",
                "Filtro": "OK" if pasa_over else f"No ({motivo_o})",
            }
        )
        if pasa_over:
            opciones.append(
                {
                    "mercado": "+2.5 goles",
                    "cuota": cuota_over_25,
                    "prob_modelo": round(p_over * 100, 1),
                    "prob_implicita": round(ref_over * 100, 1),
                    "edge": round(edge_over * 100, 1),
                    "ev": round(ev_over, 3),
                }
            )

    if cuota_under_25 and cuota_under_25 > 1.0:
        imp_under = 1.0 / cuota_under_25
        ref_under = _prob_referencia_sin_margen(cuota_under_25, cuota_over_25) or imp_under
        edge_under = p_under - ref_under
        ev_under = (p_under * cuota_under_25) - 1.0
        cumple_volumen_under = xg_total <= UMBRAL_XG_MAX_UNDER_25
        pasa_under = (
            cumple_volumen_under
            and edge_under >= min_edge
            and cuota_under_25 >= min_cuota_under
            and p_under >= min_prob_under
        )
        motivo_u = _motivo_fallo_filtro(
            edge_under,
            min_edge,
            cuota_under_25,
            min_cuota_under,
            p_under,
            min_prob_under,
            xg_total,
            "-2.5 goles",
        )
        desglose.append(
            {
                "Mercado": "-2.5 goles",
                "Cuota": f"{cuota_under_25:.2f}",
                "Prob. modelo": f"{p_under * 100:.1f}%",
                "Prob. sin margen": f"{ref_under * 100:.1f}%",
                "Prob. implícita": f"{imp_under * 100:.1f}%",
                "Ventaja real": f"{edge_under * 100:+.1f}%",
                "Filtro": "OK" if pasa_under else f"No ({motivo_u})",
            }
        )
        if pasa_under:
            opciones.append(
                {
                    "mercado": "-2.5 goles",
                    "cuota": cuota_under_25,
                    "prob_modelo": round(p_under * 100, 1),
                    "prob_implicita": round(ref_under * 100, 1),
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
                "Prob. sin margen": f"{imp_empate * 100:.1f}%",
                "Prob. implícita": f"{imp_empate * 100:.1f}%",
                "Ventaja real": f"{edge_empate * 100:+.1f}%",
                "Filtro": "Ref.",
            }
        )

    if not opciones:
        motivo = (
            "Mete al menos una cuota (+2.5 o -2.5)."
            if not desglose
            else "Ningún mercado pasa los filtros actuales (revisa el desglose)."
        )
        return {
            "decision": "NO APOSTAR",
            "motivo": motivo,
            "xg_total": xg_total,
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
        "xg_total": xg_total,
        "p_over_25": round(p_over * 100, 1),
        "p_under_25": round(p_under * 100, 1),
        "p_empate": round(p_empate * 100, 1),
        "desglose": desglose,
    }


def renderizar_bloque_top_3(top_3: list[dict]) -> None:
    prob_acumulada_top3 = round(sum(item["prob"] for item in top_3), 1)
    st.markdown(
        f"#### 🎯 Top 3 Resultados Exactos más seguros (Cobertura total: **{prob_acumulada_top3:.1f}%**)"
    )

    t3_cols = st.columns(3)
    medallas = ["🥇 1.º Más probable", "🥈 2.º Más probable", "🥉 3.º Más probable"]
    for idx, item in enumerate(top_3):
        with t3_cols[idx]:
            with st.container(border=True):
                st.caption(medallas[idx])
                st.markdown(f"### `{item['marcador']}`")
                st.markdown(
                    f"**Probabilidad:** `{item['prob']:.1f}%`  \n"
                    f"**Cuota justa:** `{item['cuota_justa']:.2f}`  \n"
                    f"**Tendencia:** {item['signo']} · `{item['mercado_goles']}`"
                )


def renderizar_resultado_rapido(
    resultado: dict,
    partido_label: str,
    xg_l: float,
    xg_v: float,
    top_3: list[dict],
    pct_eq: dict[str, float],
    ocr_res_1: dict,
    ocr_res_2: dict,
) -> None:
    if resultado["decision"] == "APOSTAR":
        st.success(
            f"### ✅ APOSTAR → {resultado['mercado'].upper()} @ `{resultado['cuota']:.2f}`  "
            f"| Ventaja real `+{resultado['edge']:.1f}%` · EV `{resultado['ev']:+.3f}`"
        )
    else:
        st.warning(f"### ⛔ NO APOSTAR — {resultado['motivo']}")

    r1, r2, r3, r4 = st.columns(4)
    r1.metric("xG total", f"{resultado['xg_total']:.2f} ({xg_l:.2f}-{xg_v:.2f})")
    r2.metric("+2.5 goles", f"{resultado['p_over_25']:.1f}%")
    r3.metric("-2.5 goles", f"{resultado['p_under_25']:.1f}%")
    r4.metric("Empate (X)", f"{resultado['p_empate']:.1f}%")

    renderizar_bloque_top_3(top_3)

    with st.expander("Detalle completo (OCR, % equipos y filtros)", expanded=False):
        st.markdown(f"**{partido_label}**")
        if ocr_res_1.get("total", 0) > 0 or ocr_res_1.get("gf_prom") is not None:
            st.caption(
                f"Local: {', '.join(ocr_res_1.get('marcadores') or []) or 'sin marcadores'} → "
                f"GF {ocr_res_1.get('gf_prom', 0):.2f} / GC {ocr_res_1.get('gc_prom', 0):.2f} "
                f"[{ocr_res_1.get('gfgc_origen', '')}]"
            )
        if ocr_res_1.get("raw_gfgc"):
            st.text_area("OCR GF/GC Local (raw)", value=ocr_res_1["raw_gfgc"], height=85)
        if ocr_res_1.get("raw_columna"):
            st.text_area("OCR Columna Local (raw)", value=ocr_res_1["raw_columna"], height=95)
        if ocr_res_1.get("raw_ocr"):
            st.text_area("OCR Completo Local (raw)", value=ocr_res_1["raw_ocr"], height=115)

        if ocr_res_2.get("total", 0) > 0 or ocr_res_2.get("gf_prom") is not None:
            st.caption(
                f"Visitante: {', '.join(ocr_res_2.get('marcadores') or []) or 'sin marcadores'} → "
                f"GF {ocr_res_2.get('gf_prom', 0):.2f} / GC {ocr_res_2.get('gc_prom', 0):.2f} "
                f"[{ocr_res_2.get('gfgc_origen', '')}]"
            )
        if ocr_res_2.get("raw_gfgc"):
            st.text_area("OCR GF/GC Visitante (raw)", value=ocr_res_2["raw_gfgc"], height=85)
        if ocr_res_2.get("raw_columna"):
            st.text_area("OCR Columna Visitante (raw)", value=ocr_res_2["raw_columna"], height=95)
        if ocr_res_2.get("raw_ocr"):
            st.text_area("OCR Completo Visitante (raw)", value=ocr_res_2["raw_ocr"], height=115)

        st.caption(
            f"Local: {pct_eq['over_local']:.1f}% +2.5 / {pct_eq['under_local']:.1f}% -2.5 · "
            f"Visitante: {pct_eq['over_vis']:.1f}% +2.5 / {pct_eq['under_vis']:.1f}% -2.5"
        )
        if resultado.get("desglose"):
            st.dataframe(resultado["desglose"], width="stretch", hide_index=True)


def procesar_lote_10_partidos(
    filas_entrada: list[dict],
    psm: int,
    min_edge_pct: float,
    min_cuota_over: float,
    min_cuota_under: float,
    min_prob_over_pct: float,
    min_prob_under_pct: float,
) -> list[dict]:
    resultados_lote: list[dict] = []

    for idx, fila in enumerate(filas_entrada, start=1):
        archivo_1 = fila.get("archivo_1")
        archivo_2 = fila.get("archivo_2")
        archivo_gfgc_1 = fila.get("archivo_gfgc_1")
        archivo_gfgc_2 = fila.get("archivo_gfgc_2")
        local_manual = (fila.get("local_manual") or "").strip()
        vis_manual = (fila.get("vis_manual") or "").strip()
        cuota_1 = parsear_cuota(fila.get("cuota_1", ""))
        cuota_x = parsear_cuota(fila.get("cuota_x", ""))
        cuota_2 = parsear_cuota(fila.get("cuota_2", ""))
        cuota_o25 = parsear_cuota(fila.get("cuota_o25", ""))
        cuota_u25 = parsear_cuota(fila.get("cuota_u25", ""))

        if (
            archivo_1 is None
            and archivo_2 is None
            and archivo_gfgc_1 is None
            and archivo_gfgc_2 is None
            and not local_manual
            and not vis_manual
            and not any([cuota_1, cuota_x, cuota_2, cuota_o25, cuota_u25])
        ):
            continue

        datos_ocr = {
            "local": local_manual or f"Local {idx}",
            "visitante": vis_manual or f"Visitante {idx}",
            "gf_local": 1.25,
            "gc_local": 1.15,
            "gf_vis": 1.20,
            "gc_vis": 1.15,
            "pct_over_local": 50.0,
            "pct_under_local": 50.0,
            "pct_over_vis": 50.0,
            "pct_under_vis": 50.0,
            "total_marcadores": 0,
            "marcadores": [],
            "marcadores_local": [],
            "marcadores_vis": [],
            "raw_ocr": "",
            "raw_columna": "",
            "raw_gfgc": "",
        }

        if any(x is not None for x in (archivo_1, archivo_2, archivo_gfgc_1, archivo_gfgc_2)):
            t_full_1 = ""
            t_col_1 = ""
            t_full_2 = ""
            t_col_2 = ""
            t_gfgc_1 = ""
            t_gfgc_2 = ""

            if archivo_1 is not None:
                raw_1 = archivo_1.getvalue()
                t_full_1 = ejecutar_ocr_bytes(raw_1, psm=psm)
                t_col_1 = ejecutar_ocr_columna_marcadores(raw_1)
            if archivo_2 is not None:
                raw_2 = archivo_2.getvalue()
                t_full_2 = ejecutar_ocr_bytes(raw_2, psm=psm)
                t_col_2 = ejecutar_ocr_columna_marcadores(raw_2)
            if archivo_gfgc_1 is not None:
                t_gfgc_1 = ejecutar_ocr_bytes(archivo_gfgc_1.getvalue(), psm=psm)
            if archivo_gfgc_2 is not None:
                t_gfgc_2 = ejecutar_ocr_bytes(archivo_gfgc_2.getvalue(), psm=psm)

            extraido = extraer_datos_captura_lote(
                t_full_1,
                t_col_1,
                t_full_2,
                t_col_2,
                t_gfgc_1,
                t_gfgc_2,
                nombre_local=local_manual,
                nombre_vis=vis_manual,
            )
            datos_ocr.update(extraido)
            datos_ocr["local"] = local_manual or (datos_ocr["local"] or f"Local {idx}")
            datos_ocr["visitante"] = vis_manual or (datos_ocr["visitante"] or f"Visitante {idx}")
        else:
            datos_ocr["local"] = local_manual or f"Local {idx}"
            datos_ocr["visitante"] = vis_manual or f"Visitante {idx}"

        xg_l, xg_v = calcular_xg_moderado(
            gf_local_10=datos_ocr["gf_local"],
            gc_local_10=datos_ocr["gc_local"],
            gf_vis_10=datos_ocr["gf_vis"],
            gc_vis_10=datos_ocr["gc_vis"],
            cuota_empate=cuota_x,
            pct_over_local=datos_ocr["pct_over_local"],
            pct_over_vis=datos_ocr["pct_over_vis"],
            cuota_local=cuota_1,
            cuota_vis=cuota_2,
            cuota_over_25=cuota_o25,
            cuota_under_25=cuota_u25,
        )

        evaluacion = evaluar_entrada_25(
            xg_local=xg_l,
            xg_visitante=xg_v,
            cuota_over_25=cuota_o25,
            cuota_under_25=cuota_u25,
            cuota_empate=cuota_x,
            min_edge=min_edge_pct / 100.0,
            min_cuota_over=min_cuota_over,
            min_cuota_under=min_cuota_under,
            min_prob_over=min_prob_over_pct / 100.0,
            min_prob_under=min_prob_under_pct / 100.0,
        )

        top_3 = top_3_resultados_exactos(
            xg_local=xg_l,
            xg_visitante=xg_v,
            cuota_empate=cuota_x,
        )

        xg_total = evaluacion["xg_total"]
        if xg_total >= UMBRAL_XG_MIN_OVER_25:
            pronostico_goles = "+2.5 goles (mín. 3 goles)"
        elif xg_total <= UMBRAL_XG_MAX_UNDER_25:
            pronostico_goles = "-2.5 goles (máx. 2 goles)"
        else:
            pronostico_goles = "Zona neutra (2–3 goles)"

        resultados_lote.append(
            {
                "n": idx,
                "partido": f"{datos_ocr['local']} vs {datos_ocr['visitante']}",
                "xg_l": xg_l,
                "xg_v": xg_v,
                "xg_total": xg_total,
                "pronostico_goles": pronostico_goles,
                "cuotas_1x2": f"{cuota_1:.2f} / {cuota_x:.2f} / {cuota_2:.2f}"
                if (cuota_1 and cuota_x and cuota_2)
                else f"1:{cuota_1 or '-'} · X:{cuota_x or '-'} · 2:{cuota_2 or '-'}",
                "evaluacion": evaluacion,
                "top_3": top_3,
                "datos_ocr": datos_ocr,
            }
        )

    return resultados_lote


if "reset_nonce" not in st.session_state:
    st.session_state["reset_nonce"] = 0
if "pendiente_api_updates" not in st.session_state:
    st.session_state["pendiente_api_updates"] = {}
if "resultados_lote_10" not in st.session_state:
    st.session_state["resultados_lote_10"] = []
if "ocr_error_msg" not in st.session_state:
    st.session_state["ocr_error_msg"] = ""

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
}

for clave, valor_ini in VALORES_POR_DEFECTO.items():
    clave_destino = f"{clave}_{nonce}" if clave in CLAVES_DINAMICAS else clave
    if clave_destino not in st.session_state:
        st.session_state[clave_destino] = valor_ini


def aplicar_updates_pendientes() -> None:
    pendientes: dict = st.session_state.get("pendiente_api_updates", {})
    if not pendientes:
        return
    for k, v in pendientes.items():
        st.session_state[k] = v
    st.session_state["pendiente_api_updates"] = {}


aplicar_updates_pendientes()


def limpiar_todo_estado() -> None:
    st.session_state["reset_nonce"] = st.session_state.get("reset_nonce", 0) + 1
    nuevo_nonce = st.session_state["reset_nonce"]
    st.session_state["pendiente_api_updates"] = {}
    st.session_state["resultados_lote_10"] = []
    st.session_state["api_info_msg"] = ""
    st.session_state["api_warn_msg"] = ""
    st.session_state["ocr_error_msg"] = ""
    st.session_state["ultimo_auto_fetch"] = ""
    st.session_state["ultimo_ocr_pct_sync"] = ""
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
    for idx_lote in range(1, NUM_PARTIDOS_LOTE + 1):
        st.session_state[f"lote_loc_{idx_lote}_{nuevo_nonce}"] = ""
        st.session_state[f"lote_vis_{idx_lote}_{nuevo_nonce}"] = ""
        st.session_state[f"lote_c1_{idx_lote}_{nuevo_nonce}"] = ""
        st.session_state[f"lote_cx_{idx_lote}_{nuevo_nonce}"] = ""
        st.session_state[f"lote_c2_{idx_lote}_{nuevo_nonce}"] = ""
        st.session_state[f"lote_co_{idx_lote}_{nuevo_nonce}"] = ""
        st.session_state[f"lote_cu_{idx_lote}_{nuevo_nonce}"] = ""


def encolar_estadisticas_desde_api(
    loc: str, vis: str, key: str, p_loc: str, p_vis: str, cur_nonce: int
) -> None:
    st.session_state["api_info_msg"] = ""
    st.session_state["api_warn_msg"] = ""
    updates: dict = {}

    if not key:
        st.session_state["api_warn_msg"] = "Falta la clave de GOAL API (en Secrets o Ajustes)."
        return
    if not loc.strip() or not vis.strip():
        st.session_state["api_warn_msg"] = "Indica Local y Visitante."
        return

    try:
        team_l = buscar_equipo_api(loc, key, pais_filtro=p_loc or None) or buscar_equipo_api(
            loc, key, pais_filtro=None
        )
        team_v = buscar_equipo_api(vis, key, pais_filtro=p_vis or None) or buscar_equipo_api(
            vis, key, pais_filtro=None
        )

        if not team_l or not team_v:
            st.session_state["api_warn_msg"] = (
                f"No encontrado en GOAL API: '{loc if not team_l else vis}'."
            )
            return

        if team_l.get("country"):
            updates[f"pais_local_txt_{cur_nonce}"] = formatear_pais_detectado(
                team_l.get("country")
            )
        if team_v.get("country"):
            updates[f"pais_visitante_txt_{cur_nonce}"] = formatear_pais_detectado(
                team_v.get("country")
            )

        stats_l = obtener_promedios_10_api(team_l["id"], key)
        stats_v = obtener_promedios_10_api(team_v["id"], key)

        if not stats_l or not stats_v:
            st.session_state["api_warn_msg"] = (
                "Sin resultados recientes en GOAL API para uno de los equipos."
            )
            return

        updates[f"gf_local_10_{cur_nonce}"] = float(stats_l["gf_prom"])
        updates[f"gc_local_10_{cur_nonce}"] = float(stats_l["gc_prom"])
        updates[f"gf_vis_10_{cur_nonce}"] = float(stats_v["gf_prom"])
        updates[f"gc_vis_10_{cur_nonce}"] = float(stats_v["gc_prom"])
        updates[f"pct_over_local_10_{cur_nonce}"] = float(stats_l["pct_over_25"])
        updates[f"pct_under_local_10_{cur_nonce}"] = float(stats_l["pct_under_25"])
        updates[f"pct_over_vis_10_{cur_nonce}"] = float(stats_v["pct_over_25"])
        updates[f"pct_under_vis_10_{cur_nonce}"] = float(stats_v["pct_under_25"])

        h2h = obtener_h2h_api(team_l["id"], team_v["id"], key)
        if h2h and h2h["partidos"] >= 2:
            updates[f"goles_h2h_prom_{cur_nonce}"] = float(h2h["goles_prom"])
            updates[f"usar_h2h_{cur_nonce}"] = True
        else:
            updates[f"usar_h2h_{cur_nonce}"] = False

        st.session_state["pendiente_api_updates"] = updates
        st.session_state["api_info_msg"] = (
            f"{team_l['name']} (GF {stats_l['gf_prom']:.2f} / GC {stats_l['gc_prom']:.2f} · "
            f"+2.5 {stats_l['pct_over_25']:.0f}%) vs "
            f"{team_v['name']} (GF {stats_v['gf_prom']:.2f} / GC {stats_v['gc_prom']:.2f} · "
            f"+2.5 {stats_v['pct_over_25']:.0f}%)"
        )
    except Exception as exc:
        st.session_state["api_warn_msg"] = f"Error GOAL API: {exc}"


top_h1, top_h2 = st.columns([4, 1])
with top_h1:
    st.title("⚽ Detector +2.5 / -2.5 (OCR Capturas + GF/GC)")
with top_h2:
    st.button("🧹 Limpiar", on_click=limpiar_todo_estado, use_container_width=True)

tess_ok, tess_info = comprobar_tesseract_instalado()
if not tess_ok:
    registrar_aviso_ocr(tess_info)

if st.session_state.get("ocr_error_msg"):
    st.warning(
        f"⚠️ **Aviso OCR:** {st.session_state['ocr_error_msg']} "
        "Puedes seguir usando la app escribiendo Local/Visitante y cuotas a mano."
    )

with st.expander("Ajustes API, OCR y filtros", expanded=False):
    api_key_input = st.text_input(
        "GOAL API / API Key",
        type="password",
        placeholder="Opcional si ya está en Secrets",
        key=f"api_key_input_{nonce}",
    )
    auto_fetch = st.checkbox(
        "Auto-cargar API al detectar/cambiar equipos (modo 1 partido)",
        value=False,
        key=f"auto_fetch_{nonce}",
    )
    psm = st.selectbox("PSM OCR", options=[6, 4, 11, 3], index=0, key=f"psm_{nonce}")
    f1, f2, f3 = st.columns(3)
    with f1:
        min_edge_pct = st.number_input(
            "Ventaja mín. (%)", min_value=1.0, max_value=25.0, value=4.0, step=0.5
        )
        min_prob_over_pct = st.number_input(
            "Prob. mín. +2.5 (%)", min_value=45.0, max_value=75.0, value=51.0, step=1.0
        )
    with f2:
        min_prob_under_pct = st.number_input(
            "Prob. mín. -2.5 (%)", min_value=45.0, max_value=75.0, value=51.0, step=1.0
        )
        min_cuota_over = st.number_input(
            "Cuota mín. +2.5", min_value=1.20, max_value=2.50, value=1.45, step=0.05
        )
    with f3:
        min_cuota_under = st.number_input(
            "Cuota mín. -2.5", min_value=1.20, max_value=3.00, value=1.45, step=0.05
        )
        if st.button("Reescanear OCR"):
            st.session_state["ocr_error_msg"] = ""
            st.cache_data.clear()

tab_lote, tab_simple = st.tabs(
    ["📦 Lote de 10 partidos", "🎯 Partido único"]
)

with tab_lote:
    st.markdown(
        f"Sube la captura de los 10 partidos y/o de **GF/GC** del **Local** y del **Visitante** "
        f"(hasta **{NUM_PARTIDOS_LOTE} partidos**), rellena las cuotas **1X2** de Winamax "
        "(y opcionalmente `+2.5` / `-2.5`) y pulsa **Calcular todos los partidos**."
    )

    with st.form(key=f"form_lote_10_{nonce}", clear_on_submit=False):
        entradas_lote: list[dict] = []
        for i in range(1, NUM_PARTIDOS_LOTE + 1):
            with st.container(border=True):
                c_img1, c_img2, c_loc, c_vis = st.columns([1.8, 1.8, 1.5, 1.5])
                with c_img1:
                    arch1_i = st.file_uploader(
                        f"P{i} Captura Local (10 partidos)",
                        type=["png", "jpg", "jpeg", "webp"],
                        key=f"lote_img1_{i}_{nonce}",
                    )
                with c_img2:
                    arch2_i = st.file_uploader(
                        f"P{i} Captura Visitante (10 partidos)",
                        type=["png", "jpg", "jpeg", "webp"],
                        key=f"lote_img2_{i}_{nonce}",
                    )
                with c_loc:
                    loc_i = st.text_input(
                        f"Local (P{i})",
                        placeholder="Opcional",
                        key=f"lote_loc_{i}_{nonce}",
                    )
                with c_vis:
                    vis_i = st.text_input(
                        f"Visitante (P{i})",
                        placeholder="Opcional",
                        key=f"lote_vis_{i}_{nonce}",
                    )

                g_c1, g_c2, _ = st.columns([1.8, 1.8, 3.0])
                with g_c1:
                    gfgc1_i = st.file_uploader(
                        f"P{i} Captura GF/GC Local",
                        type=["png", "jpg", "jpeg", "webp"],
                        key=f"lote_gfgc1_{i}_{nonce}",
                    )
                with g_c2:
                    gfgc2_i = st.file_uploader(
                        f"P{i} Captura GF/GC Visitante",
                        type=["png", "jpg", "jpeg", "webp"],
                        key=f"lote_gfgc2_{i}_{nonce}",
                    )

                if any(x is not None for x in (arch1_i, arch2_i, gfgc1_i, gfgc2_i)):
                    v_col1, v_col2, v_col3, v_col4 = st.columns(4)
                    with v_col1:
                        if arch1_i is not None:
                            st.image(arch1_i, caption=f"P{i} · Local 10p", width=180)
                    with v_col2:
                        if arch2_i is not None:
                            st.image(arch2_i, caption=f"P{i} · Vis 10p", width=180)
                    with v_col3:
                        if gfgc1_i is not None:
                            st.image(gfgc1_i, caption=f"P{i} · GF/GC Local", width=180)
                    with v_col4:
                        if gfgc2_i is not None:
                            st.image(gfgc2_i, caption=f"P{i} · GF/GC Vis", width=180)

                c_1, c_x, c_2, c_o, c_u = st.columns(5)
                with c_1:
                    c1_txt = st.text_input(
                        f"1 (P{i})", placeholder="1.90", key=f"lote_c1_{i}_{nonce}"
                    )
                with c_x:
                    cx_txt = st.text_input(
                        f"X (P{i})", placeholder="3.30", key=f"lote_cx_{i}_{nonce}"
                    )
                with c_2:
                    c2_txt = st.text_input(
                        f"2 (P{i})", placeholder="3.80", key=f"lote_c2_{i}_{nonce}"
                    )
                with c_o:
                    co_txt = st.text_input(
                        f"+2.5 (P{i})", placeholder="1.80", key=f"lote_co_{i}_{nonce}"
                    )
                with c_u:
                    cu_txt = st.text_input(
                        f"-2.5 (P{i})", placeholder="2.00", key=f"lote_cu_{i}_{nonce}"
                    )

                entradas_lote.append(
                    {
                        "archivo_1": arch1_i,
                        "archivo_2": arch2_i,
                        "archivo_gfgc_1": gfgc1_i,
                        "archivo_gfgc_2": gfgc2_i,
                        "local_manual": loc_i,
                        "vis_manual": vis_i,
                        "cuota_1": c1_txt,
                        "cuota_x": cx_txt,
                        "cuota_2": c2_txt,
                        "cuota_o25": co_txt,
                        "cuota_u25": cu_txt,
                    }
                )

        btn_calcular_lote = st.form_submit_button(
            "🚀 Calcular todos los partidos", type="primary", use_container_width=True
        )

    if btn_calcular_lote:
        with st.spinner("Leyendo capturas con OCR, GF/GC, xG, +2.5/-2.5 y Top 3..."):
            st.session_state["resultados_lote_10"] = procesar_lote_10_partidos(
                filas_entrada=entradas_lote,
                psm=psm,
                min_edge_pct=min_edge_pct,
                min_cuota_over=min_cuota_over,
                min_cuota_under=min_cuota_under,
                min_prob_over_pct=min_prob_over_pct,
                min_prob_under_pct=min_prob_under_pct,
            )

    res_lote = st.session_state.get("resultados_lote_10", [])
    if res_lote:
        st.divider()
        st.subheader(f"📊 Resumen de los {len(res_lote)} partidos calculados")

        tabla_resumen = []
        for item in res_lote:
            ev = item["evaluacion"]
            t3_txt = " · ".join(f"{m['marcador']} ({m['prob']:.1f}%)" for m in item["top_3"])
            tabla_resumen.append(
                {
                    "#": item["n"],
                    "Partido": item["partido"],
                    "Cuotas 1X2": item["cuotas_1x2"],
                    "xG total": f"{item['xg_total']:.2f}",
                    "Pronóstico": item["pronostico_goles"],
                    "Decisión": f"✅ {ev['mercado']} @ {ev['cuota']:.2f}"
                    if ev["decision"] == "APOSTAR"
                    else "⛔ NO APOSTAR",
                    "Top 3 Exactos": t3_txt,
                }
            )
        st.dataframe(tabla_resumen, width="stretch", hide_index=True)

        for item in res_lote:
            ev = item["evaluacion"]
            if ev["decision"] == "APOSTAR":
                etiqueta_dec = f"✅ APOSTAR {ev['mercado']} @ {ev['cuota']:.2f}"
            else:
                etiqueta_dec = "⛔ NO APOSTAR"
            cabecera = (
                f"Partido {item['n']}: {item['partido']} — "
                f"{etiqueta_dec} (xG {item['xg_total']:.2f})"
            )
            with st.expander(cabecera, expanded=False):
                m1, m2, m3, m4 = st.columns(4)
                m1.metric("xG total", f"{item['xg_total']:.2f} ({item['xg_l']:.2f}-{item['xg_v']:.2f})")
                m2.metric("+2.5 goles", f"{ev['p_over_25']:.1f}%")
                m3.metric("-2.5 goles", f"{ev['p_under_25']:.1f}%")
                m4.metric("Empate (X)", f"{ev['p_empate']:.1f}%")

                st.caption(
                    f"Lectura de goles: **{item['pronostico_goles']}** · Cuotas 1X2: `{item['cuotas_1x2']}`"
                )
                renderizar_bloque_top_3(item["top_3"])

                d_ocr = item["datos_ocr"]
                marc_l_txt = ", ".join(d_ocr.get("marcadores_local") or []) or "ninguno"
                marc_v_txt = ", ".join(d_ocr.get("marcadores_vis") or []) or "ninguno"
                st.caption(
                    f"Local ({len(d_ocr.get('marcadores_local') or [])}): {marc_l_txt} → "
                    f"GF/GC {d_ocr['gf_local']:.2f}/{d_ocr['gc_local']:.2f} ({d_ocr['pct_over_local']:.0f}% +2.5) · "
                    f"Visitante ({len(d_ocr.get('marcadores_vis') or [])}): {marc_v_txt} → "
                    f"GF/GC {d_ocr['gf_vis']:.2f}/{d_ocr['gc_vis']:.2f} ({d_ocr['pct_over_vis']:.0f}% +2.5)"
                )
                if d_ocr.get("raw_gfgc"):
                    st.text_area(
                        f"OCR GF/GC P{item['n']} (raw)",
                        value=d_ocr["raw_gfgc"],
                        height=85,
                        key=f"raw_gfgc_p{item['n']}_{nonce}",
                    )
                if d_ocr.get("raw_columna"):
                    st.text_area(
                        f"OCR Columnas P{item['n']} (raw)",
                        value=d_ocr["raw_columna"],
                        height=85,
                        key=f"raw_col_p{item['n']}_{nonce}",
                    )
                if d_ocr.get("raw_ocr"):
                    st.text_area(
                        f"OCR Completo P{item['n']} (raw)",
                        value=d_ocr["raw_ocr"],
                        height=115,
                        key=f"raw_full_p{item['n']}_{nonce}",
                    )
                if ev.get("desglose"):
                    st.dataframe(ev["desglose"], width="stretch", hide_index=True)

with tab_simple:
    cap_col1, cap_col2 = st.columns(2)
    with cap_col1:
        archivo_local = st.file_uploader(
            "Captura Local (últimos 10 partidos)",
            type=["png", "jpg", "jpeg", "webp"],
            key=f"uploader_local_{nonce}",
        )
        archivo_gfgc_local = st.file_uploader(
            "Captura GF/GC Local",
            type=["png", "jpg", "jpeg", "webp"],
            key=f"uploader_gfgc_local_{nonce}",
        )
    with cap_col2:
        archivo_visitante = st.file_uploader(
            "Captura Visitante (últimos 10 partidos)",
            type=["png", "jpg", "jpeg", "webp"],
            key=f"uploader_visitante_{nonce}",
        )
        archivo_gfgc_visitante = st.file_uploader(
            "Captura GF/GC Visitante",
            type=["png", "jpg", "jpeg", "webp"],
            key=f"uploader_gfgc_visitante_{nonce}",
        )

    prev_1, prev_2, prev_3, prev_4 = st.columns(4)
    with prev_1:
        if archivo_local is not None:
            st.image(archivo_local, caption="Local 10p", width=180)
    with prev_2:
        if archivo_gfgc_local is not None:
            st.image(archivo_gfgc_local, caption="GF/GC Local", width=180)
    with prev_3:
        if archivo_visitante is not None:
            st.image(archivo_visitante, caption="Visitante 10p", width=180)
    with prev_4:
        if archivo_gfgc_visitante is not None:
            st.image(archivo_gfgc_visitante, caption="GF/GC Visitante", width=180)

    texto_ocr_1 = ""
    texto_ocr_2 = ""
    texto_col_1 = ""
    texto_col_2 = ""
    texto_gfgc_1 = ""
    texto_gfgc_2 = ""
    ocr_res_1: dict = {
        "marcadores": [],
        "total": 0,
        "pct_over": None,
        "pct_under": None,
        "gf_prom": None,
        "gc_prom": None,
        "gfgc_origen": "",
        "raw_ocr": "",
        "raw_columna": "",
        "raw_gfgc": "",
    }
    ocr_res_2: dict = {
        "marcadores": [],
        "total": 0,
        "pct_over": None,
        "pct_under": None,
        "gf_prom": None,
        "gc_prom": None,
        "gfgc_origen": "",
        "raw_ocr": "",
        "raw_columna": "",
        "raw_gfgc": "",
    }
    local_sugerido = ""
    visitante_sugerido = ""
    archivo_principal = (
        archivo_local or archivo_visitante or archivo_gfgc_local or archivo_gfgc_visitante
    )

    if any(
        x is not None
        for x in (archivo_local, archivo_visitante, archivo_gfgc_local, archivo_gfgc_visitante)
    ):
        if archivo_local is not None:
            raw_l = archivo_local.getvalue()
            texto_ocr_1 = ejecutar_ocr_bytes(raw_l, psm=psm)
            texto_col_1 = ejecutar_ocr_columna_marcadores(raw_l)
        if archivo_gfgc_local is not None:
            texto_gfgc_1 = ejecutar_ocr_bytes(archivo_gfgc_local.getvalue(), psm=psm)

        if archivo_visitante is not None:
            raw_v = archivo_visitante.getvalue()
            texto_ocr_2 = ejecutar_ocr_bytes(raw_v, psm=psm)
            texto_col_2 = ejecutar_ocr_columna_marcadores(raw_v)
        if archivo_gfgc_visitante is not None:
            texto_gfgc_2 = ejecutar_ocr_bytes(archivo_gfgc_visitante.getvalue(), psm=psm)

        texto_ocr_combinado = "\n".join(
            t for t in (texto_ocr_1, texto_ocr_2, texto_gfgc_1, texto_gfgc_2) if t.strip()
        )
        local_sugerido, visitante_sugerido = sugerir_equipos_candidatos(texto_ocr_combinado)

        ocr_res_1 = extraer_resultados_captura(
            texto_ocr_1, texto_col_1, texto_gfgc_1, nombre_equipo=local_sugerido
        )
        ocr_res_2 = extraer_resultados_captura(
            texto_ocr_2, texto_col_2, texto_gfgc_2, nombre_equipo=visitante_sugerido
        )

        firma_ocr = (
            f"{nonce}_{texto_ocr_1}_{texto_ocr_2}_{texto_col_1}_{texto_col_2}_"
            f"{texto_gfgc_1}_{texto_gfgc_2}"
        )
        if st.session_state.get("ultimo_ocr_pct_sync") != firma_ocr:
            if ocr_res_1.get("total", 0) >= 3 and ocr_res_1.get("pct_over") is not None:
                st.session_state[f"pct_over_local_10_{nonce}"] = float(ocr_res_1["pct_over"])
                st.session_state[f"pct_under_local_10_{nonce}"] = float(ocr_res_1["pct_under"])
            if ocr_res_1.get("gf_prom") is not None:
                st.session_state[f"gf_local_10_{nonce}"] = float(ocr_res_1["gf_prom"])
            if ocr_res_1.get("gc_prom") is not None:
                st.session_state[f"gc_local_10_{nonce}"] = float(ocr_res_1["gc_prom"])

            if ocr_res_2.get("total", 0) >= 3 and ocr_res_2.get("pct_over") is not None:
                st.session_state[f"pct_over_vis_10_{nonce}"] = float(ocr_res_2["pct_over"])
                st.session_state[f"pct_under_vis_10_{nonce}"] = float(ocr_res_2["pct_under"])
            if ocr_res_2.get("gf_prom") is not None:
                st.session_state[f"gf_vis_10_{nonce}"] = float(ocr_res_2["gf_prom"])
            if ocr_res_2.get("gc_prom") is not None:
                st.session_state[f"gc_vis_10_{nonce}"] = float(ocr_res_2["gc_prom"])

            st.session_state["ultimo_ocr_pct_sync"] = firma_ocr

    api_key_activa = obtener_api_key(api_key_input)

    eq_c1, eq_c2, eq_c3, eq_c4 = st.columns([2.2, 1.3, 2.2, 1.3])
    with eq_c1:
        equipo_local = st.text_input("Local", value=local_sugerido, key=f"equipo_local_input_{nonce}")
    with eq_c2:
        pais_local = st.text_input("País L", placeholder="Auto", key=f"pais_local_txt_{nonce}")
    with eq_c3:
        equipo_visitante = st.text_input(
            "Visitante", value=visitante_sugerido, key=f"equipo_visitante_input_{nonce}"
        )
    with eq_c4:
        pais_visitante = st.text_input("País V", placeholder="Auto", key=f"pais_visitante_txt_{nonce}")

    def _on_click_api() -> None:
        cur_n = st.session_state.get("reset_nonce", 0)
        loc_val = st.session_state.get(f"equipo_local_input_{cur_n}", "")
        vis_val = st.session_state.get(f"equipo_visitante_input_{cur_n}", "")
        pl_val = st.session_state.get(f"pais_local_txt_{cur_n}", "")
        pv_val = st.session_state.get(f"pais_visitante_txt_{cur_n}", "")
        manual_k = st.session_state.get(f"api_key_input_{cur_n}", "")
        key_act = obtener_api_key(manual_k)
        encolar_estadisticas_desde_api(loc_val, vis_val, key_act, pl_val, pv_val, cur_n)
        aplicar_updates_pendientes()

    q_c1, q_c2, q_c3, q_c4 = st.columns([1.3, 1.3, 1.3, 1.2])
    with q_c1:
        cuota_over_txt = st.text_input("+2.5", placeholder="1.75", key=f"cuota_over_25_txt_{nonce}")
    with q_c2:
        cuota_under_txt = st.text_input("-2.5", placeholder="2.05", key=f"cuota_under_25_txt_{nonce}")
    with q_c3:
        cuota_empate_txt = st.text_input(
            "Empate X", placeholder="3.20", key=f"cuota_empate_txt_{nonce}"
        )
    with q_c4:
        st.write("")
        st.write("")
        st.button("🔄 API", use_container_width=True, on_click=_on_click_api)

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
            encolar_estadisticas_desde_api(
                equipo_local, equipo_visitante, api_key_activa, pais_local, pais_visitante, nonce
            )
            st.session_state["ultimo_auto_fetch"] = par_id
            if st.session_state.get("pendiente_api_updates"):
                aplicar_updates_pendientes()
                st.rerun()

    if st.session_state["api_info_msg"]:
        st.caption(f"✅ {st.session_state['api_info_msg']}")
    if st.session_state["api_warn_msg"]:
        st.warning(st.session_state["api_warn_msg"])

    with st.expander("Promedios GF/GC, % +2.5/-2.5 y H2H", expanded=False):
        m1, m2 = st.columns(2)
        with m1:
            gf_local_10 = st.number_input(
                "GF Local", min_value=0.0, max_value=6.0, step=0.05, key=f"gf_local_10_{nonce}"
            )
            gc_local_10 = st.number_input(
                "GC Local", min_value=0.0, max_value=6.0, step=0.05, key=f"gc_local_10_{nonce}"
            )
            pct_over_local_10 = st.number_input(
                "% +2.5 Local", min_value=0.0, max_value=100.0, step=1.0, key=f"pct_over_local_10_{nonce}"
            )
            pct_under_local_10 = st.number_input(
                "% -2.5 Local", min_value=0.0, max_value=100.0, step=1.0, key=f"pct_under_local_10_{nonce}"
            )
        with m2:
            gf_vis_10 = st.number_input(
                "GF Visitante", min_value=0.0, max_value=6.0, step=0.05, key=f"gf_vis_10_{nonce}"
            )
            gc_vis_10 = st.number_input(
                "GC Visitante", min_value=0.0, max_value=6.0, step=0.05, key=f"gc_vis_10_{nonce}"
            )
            pct_over_vis_10 = st.number_input(
                "% +2.5 Visitante", min_value=0.0, max_value=100.0, step=1.0, key=f"pct_over_vis_10_{nonce}"
            )
            pct_under_vis_10 = st.number_input(
                "% -2.5 Visitante", min_value=0.0, max_value=100.0, step=1.0, key=f"pct_under_vis_10_{nonce}"
            )

        usar_h2h = st.checkbox("Incluir H2H", key=f"usar_h2h_{nonce}")
        goles_h2h_prom = (
            st.number_input(
                "Goles prom. H2H", min_value=0.0, max_value=8.0, step=0.10, key=f"goles_h2h_prom_{nonce}"
            )
            if usar_h2h
            else None
        )

    cuota_over_25 = parsear_cuota(cuota_over_txt)
    cuota_under_25 = parsear_cuota(cuota_under_txt)
    cuota_empate = parsear_cuota(cuota_empate_txt)

    xg_l, xg_v = calcular_xg_moderado(
        gf_local_10=gf_local_10,
        gc_local_10=gc_local_10,
        gf_vis_10=gf_vis_10,
        gc_vis_10=gc_vis_10,
        goles_h2h_prom=goles_h2h_prom,
        pais_local=pais_local,
        pais_visitante=pais_visitante,
        cuota_empate=cuota_empate,
        pct_over_local=pct_over_local_10,
        pct_over_vis=pct_over_vis_10,
        cuota_over_25=cuota_over_25,
        cuota_under_25=cuota_under_25,
    )

    resultado_actual = evaluar_entrada_25(
        xg_local=xg_l,
        xg_visitante=xg_v,
        cuota_over_25=cuota_over_25,
        cuota_under_25=cuota_under_25,
        cuota_empate=cuota_empate,
        min_edge=min_edge_pct / 100.0,
        min_cuota_over=min_cuota_over,
        min_cuota_under=min_cuota_under,
        min_prob_over=min_prob_over_pct / 100.0,
        min_prob_under=min_prob_under_pct / 100.0,
    )

    top_3 = top_3_resultados_exactos(
        xg_local=xg_l,
        xg_visitante=xg_v,
        cuota_empate=cuota_empate,
    )

    pct_eq = {
        "over_local": pct_over_local_10,
        "under_local": pct_under_local_10,
        "over_vis": pct_over_vis_10,
        "under_vis": pct_under_vis_10,
    }

    label_loc = (
        f"{equipo_local or 'Local'}{f' ({pais_local.strip()})' if pais_local.strip() else ''}"
    )
    label_vis = (
        f"{equipo_visitante or 'Visitante'}"
        f"{f' ({pais_visitante.strip()})' if pais_visitante.strip() else ''}"
    )
    partido_label = f"{label_loc} vs {label_vis}"

    st.divider()
    renderizar_resultado_rapido(
        resultado_actual,
        partido_label,
        xg_l,
        xg_v,
        top_3,
        pct_eq,
        ocr_res_1,
        ocr_res_2,
    )
