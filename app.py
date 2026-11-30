import math
import re
import unicodedata
from io import BytesIO

from PIL import Image, ImageEnhance, ImageOps
import pytesseract
import requests
import streamlit as st


st.set_page_config(
    page_title="Detector de Goles (+2.5 / -2.5) - 10 Partidos",
    page_icon="⚽",
    layout="wide",
)

API_BASE_URL = "https://api.goal-api.com/v1"

UMBRAL_XG_MIN_OVER_25 = 2.65
UMBRAL_XG_MAX_UNDER_25 = 2.35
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


def preparar_imagen_ocr(imagen: Image.Image) -> Image.Image:
    img = imagen.convert("RGB")
    w, h = img.size
    if max(w, h) > 0 and max(w, h) < 1800:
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
    if max(rw, rh) > 0 and max(rw, rh) < 1800:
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
    return (
        texto_4
        if len(re.findall(r"\b\d{1,2}\b", texto_4)) > len(re.findall(r"\b\d{1,2}\b", texto_6))
        else texto_6
    )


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

    return marcadores[:20]


def _detectar_equipo_titulo_ocr(texto_ocr: str) -> str:
    for linea in texto_ocr.splitlines():
        m = re.search(r"ULTIMOS PARTIDOS:\s*(.+)", linea.strip(), flags=re.IGNORECASE)
        if m:
            return normalizar_texto(m.group(1))
    return ""


def _estimar_gf_gc_por_posicion(
    texto_ocr: str, parejas: list[tuple[int, int]]
) -> tuple[float | None, float | None]:
    if not parejas:
        return None, None

    equipo_obj = _detectar_equipo_titulo_ocr(texto_ocr)
    tokens_obj = [
        t
        for t in re.findall(r"[a-z]{3,}", equipo_obj)
        if t not in {"fc", "cd", "csd", "cf", "ud", "atl", "ind"}
    ]
    if not tokens_obj:
        return None, None

    lineas_utiles = []
    for linea in texto_ocr.splitlines():
        l_limpia = linea.strip()
        if not l_limpia:
            continue
        if re.search(r"ULTIMOS PARTIDOS:", l_limpia, flags=re.IGNORECASE):
            continue
        if re.search(r"\b\d{4}\b", l_limpia) or re.search(
            r"\d{1,2}[./-]\d{1,2}(?:[./-]\d{2,4})?", l_limpia
        ):
            continue
        if re.search(r"\b(?:0?\d|1\d|2[0-3]):(?:00|15|30|45)\b", l_limpia):
            continue
        lineas_utiles.append(l_limpia)

    idx_marcadores = [
        idx
        for idx, l in enumerate(lineas_utiles)
        if re.search(r"(?<![.,\d])\d{1,2}\s*[-–:]\s*\d{1,2}(?![.,\d])", l)
    ]

    if len(idx_marcadores) != len(parejas):
        return None, None

    gf_sum = 0.0
    gc_sum = 0.0
    resueltos = 0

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
            pos_eq = n_misma.find(tokens_obj[0])
            m_match = re.search(r"(?<![.,\d])\d{1,2}\s*[-–:]\s*\d{1,2}(?![.,\d])", n_misma)
            if m_match and pos_eq >= 0:
                if pos_eq < m_match.start():
                    gf_sum += g1
                    gc_sum += g2
                else:
                    gf_sum += g2
                    gc_sum += g1
                resueltos += 1
            else:
                gf_sum += g1
                gc_sum += g2
                resueltos += 1
        else:
            gf_sum += g1
            gc_sum += g2
            resueltos += 1

    if resueltos == 0:
        return None, None

    total = len(parejas)
    return (
        round(min(6.0, max(0.0, gf_sum / total)), 2),
        round(min(6.0, max(0.0, gc_sum / total)), 2),
    )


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
            "parejas": [],
        }

    over_count = sum(1 for g1, g2 in parejas if (g1 + g2) > 2)
    pct_over = round((over_count / total) * 100.0, 1)
    pct_under = round(100.0 - pct_over, 1)

    gf_pos, gc_pos = _estimar_gf_gc_por_posicion(texto_ocr, parejas)
    if gf_pos is not None and gc_pos is not None:
        gf_prom = gf_pos
        gc_prom = gc_pos
    else:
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
        "parejas": parejas,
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


def extraer_datos_captura_lote(texto_ocr: str, texto_franja: str = "") -> dict:
    """Extrae datos de una captura que contiene los equipos y sus últimos 10 partidos."""
    res = extraer_resultados_captura(texto_ocr, texto_franja)
    local_sug, vis_sug = sugerir_equipos_candidatos(texto_ocr)
    parejas = res.get("parejas", [])

    if parejas:
        if len(parejas) >= 12:
            mitad = len(parejas) // 2
            p_eq1 = parejas[:mitad]
            p_eq2 = parejas[mitad:]
            gf_l = round(sum(g1 for g1, _ in p_eq1) / len(p_eq1), 2)
            gc_l = round(sum(g2 for _, g2 in p_eq1) / len(p_eq1), 2)
            gf_v = round(sum(g1 for g1, _ in p_eq2) / len(p_eq2), 2)
            gc_v = round(sum(g2 for _, g2 in p_eq2) / len(p_eq2), 2)
            pct_o_l = round(sum(1 for a, b in p_eq1 if a + b > 2) / len(p_eq1) * 100.0, 1)
            pct_o_v = round(sum(1 for a, b in p_eq2 if a + b > 2) / len(p_eq2) * 100.0, 1)
        else:
            gf_l = res["gf_prom"] if res["gf_prom"] is not None else 1.40
            gc_l = res["gc_prom"] if res["gc_prom"] is not None else 1.25
            gf_v = max(0.35, round(gc_l * 0.95 + 0.10, 2))
            gc_v = max(0.35, round(gf_l * 0.95 + 0.10, 2))
            pct_o_l = res["pct_over"] if res["pct_over"] is not None else 50.0
            pct_o_v = pct_o_l
    else:
        gf_l, gc_l = 1.40, 1.25
        gf_v, gc_v = 1.30, 1.25
        pct_o_l, pct_o_v = 50.0, 50.0

    return {
        "local": local_sug,
        "visitante": vis_sug,
        "gf_local": gf_l,
        "gc_local": gc_l,
        "gf_vis": gf_v,
        "gc_vis": gc_v,
        "pct_over_local": pct_o_l,
        "pct_under_local": round(100.0 - pct_o_l, 1),
        "pct_over_vis": pct_o_v,
        "pct_under_vis": round(100.0 - pct_o_v, 1),
        "total_marcadores": res["total"],
        "marcadores": res["marcadores"],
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

    if cuota_local and cuota_vis and cuota_local > 1.05 and cuota_vis > 1.05:
        imp_l = 1.0 / cuota_local
        imp_v = 1.0 / cuota_vis
        if (imp_l + imp_v) > 0:
            ratio_1x2 = imp_l / (imp_l + imp_v)
            sesgo = 1.0 + ((ratio_1x2 - 0.50) * 0.22)
            sesgo = min(1.12, max(0.88, sesgo))
            xg_local *= sesgo
            xg_visitante *= (2.0 - sesgo)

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


def calcular_probabilidades_goles(
    xg_local: float,
    xg_visitante: float,
    cuota_empate: float | None = None,
    max_goles: int = 8,
) -> dict:
    rho = _rho_ajustado_por_empate(cuota_empate)

    prob_over_25 = 0.0
    prob_under_25 = 0.0
    prob_btts = 0.0
    marcadores_prob: dict[str, float] = {}

    for x in range(max_goles + 1):
        px = poisson_pmf(x, xg_local)
        for y in range(max_goles + 1):
            py = poisson_pmf(y, xg_visitante)
            tau = _tau_dixon_coles(x, y, xg_local, xg_visitante, rho=rho)
            prob = max(0.0, px * py * tau)

            marcadores_prob[f"{x}-{y}"] = prob
            if (x + y) > 2:
                prob_over_25 += prob
            else:
                prob_under_25 += prob

            if x > 0 and y > 0:
                prob_btts += prob

    total_masa = prob_over_25 + prob_under_25
    if total_masa > 0:
        prob_over_25 = (prob_over_25 / total_masa) * 100.0
        prob_under_25 = (prob_under_25 / total_masa) * 100.0
        prob_btts = min(100.0, (prob_btts / total_masa) * 100.0)

    xg_total = round(xg_local + xg_visitante, 2)
    if xg_total >= UMBRAL_XG_MIN_OVER_25:
        senal = "OVER +2.5"
    elif xg_total <= UMBRAL_XG_MAX_UNDER_25:
        senal = "UNDER -2.5"
    else:
        senal = "NEUTRO / SIN SEÑAL"

    top_marcadores = sorted(
        marcadores_prob.items(), key=lambda item: item[1], reverse=True
    )[:5]

    return {
        "xg_total": xg_total,
        "prob_over_25": round(prob_over_25, 1),
        "prob_under_25": round(prob_under_25, 1),
        "prob_btts": round(prob_btts, 1),
        "senal": senal,
        "top_marcadores": [
            {"marcador": m, "prob": round(p * 100.0, 1)} for m, p in top_marcadores
        ],
    }


def _crear_partidos_vacios(cantidad: int = NUM_PARTIDOS_LOTE) -> list[dict]:
    return [
        {
            "Partido": f"Partido {i + 1}",
            "Captura": "",
            "Local": "",
            "Visitante": "",
            "GF_L": 1.40,
            "GC_L": 1.25,
            "GF_V": 1.30,
            "GC_V": 1.25,
            "Over_L_%": 50.0,
            "Over_V_%": 50.0,
            "Cuota_1": "",
            "Cuota_X": "",
            "Cuota_2": "",
            "Marcadores_OCR": "",
        }
        for i in range(cantidad)
    ]


def _inicializar_estado() -> None:
    if "partidos_10" not in st.session_state:
        st.session_state["partidos_10"] = _crear_partidos_vacios(NUM_PARTIDOS_LOTE)
    if "resultados_10_calculados" not in st.session_state:
        st.session_state["resultados_10_calculados"] = []


def main() -> None:
    _inicializar_estado()
    st.title("⚽ Detector de Goles (+2.5 / -2.5) — Lote de 10 Partidos")
    st.caption(
        "Sube hasta 10 capturas (1 por partido con los últimos 10 partidos de cada equipo), "
        "rellena las cuotas 1X2 de Winamax y pulsa el botón para calcular todos los partidos."
    )

    with st.sidebar:
        st.header("Ajustes Generales")
        pais_local_txt = st.text_input("País / Liga Local (opcional)", value="")
        pais_visitante_txt = st.text_input("País / Liga Visitante (opcional)", value="")
        if st.button("🧹 Limpiar los 10 partidos"):
            st.session_state["partidos_10"] = _crear_partidos_vacios(NUM_PARTIDOS_LOTE)
            st.session_state["resultados_10_calculados"] = []
            st.rerun()

    st.subheader("1. Subir las 10 capturas (una por partido)")
    capturas = st.file_uploader(
        "Selecciona hasta 10 capturas de pantalla",
        type=["png", "jpg", "jpeg", "webp"],
        accept_multiple_files=True,
        key="uploader_10_capturas",
    )

    if capturas:
        if len(capturas) > NUM_PARTIDOS_LOTE:
            st.warning(f"Has subido {len(capturas)} capturas; se procesarán las primeras {NUM_PARTIDOS_LOTE}.")
        if st.button("📷 Leer las capturas con OCR"):
            partidos_actualizados = list(st.session_state["partidos_10"])
            for idx, archivo in enumerate(capturas[:NUM_PARTIDOS_LOTE]):
                img_bytes = archivo.getvalue()
                texto_ocr = ejecutar_ocr_bytes(img_bytes)
                texto_franja = ejecutar_ocr_franja_marcadores(img_bytes)
                datos = extraer_datos_captura_lote(texto_ocr, texto_franja)

                fila = partidos_actualizados[idx]
                fila["Captura"] = archivo.name
                if datos["local"]:
                    fila["Local"] = datos["local"]
                if datos["visitante"]:
                    fila["Visitante"] = datos["visitante"]
                fila["GF_L"] = datos["gf_local"]
                fila["GC_L"] = datos["gc_local"]
                fila["GF_V"] = datos["gf_vis"]
                fila["GC_V"] = datos["gc_vis"]
                fila["Over_L_%"] = datos["pct_over_local"]
                fila["Over_V_%"] = datos["pct_over_vis"]
                fila["Marcadores_OCR"] = ", ".join(datos["marcadores"][:10])

            st.session_state["partidos_10"] = partidos_actualizados
            st.success(f"Se procesaron {min(len(capturas), NUM_PARTIDOS_LOTE)} capturas en los partidos.")
            st.rerun()

    st.subheader("2. Datos de los 10 partidos y cuotas Winamax 1X2")
    df_editado = st.data_editor(
        st.session_state["partidos_10"],
        num_rows="fixed",
        use_container_width=True,
        key="editor_10_partidos_winamax",
    )

    st.subheader("3. Calcular todos los partidos")
    if st.button("🚀 Calcular todos los partidos", type="primary"):
        st.session_state["partidos_10"] = df_editado
        calculos = []

        for fila in df_editado:
            loc = str(fila.get("Local") or "").strip()
            vis = str(fila.get("Visitante") or "").strip()

            c1 = parsear_cuota(str(fila.get("Cuota_1") or ""))
            cx = parsear_cuota(str(fila.get("Cuota_X") or ""))
            c2 = parsear_cuota(str(fila.get("Cuota_2") or ""))

            gf_l = float(fila.get("GF_L") or 1.40)
            gc_l = float(fila.get("GC_L") or 1.25)
            gf_v = float(fila.get("GF_V") or 1.30)
            gc_v = float(fila.get("GC_V") or 1.25)
            ov_l = float(fila.get("Over_L_%") or 50.0)
            ov_v = float(fila.get("Over_V_%") or 50.0)

            xg_l, xg_v = calcular_xg_moderado(
                gf_local_10=gf_l,
                gc_local_10=gc_l,
                gf_vis_10=gf_v,
                gc_vis_10=gc_v,
                pais_local=pais_local_txt,
                pais_visitante=pais_visitante_txt,
                cuota_empate=cx,
                pct_over_local=ov_l,
                pct_over_vis=ov_v,
                cuota_local=c1,
                cuota_vis=c2,
            )
            probs = calcular_probabilidades_goles(
                xg_local=xg_l,
                xg_visitante=xg_v,
                cuota_empate=cx,
            )

            calculos.append(
                {
                    "Partido": fila.get("Partido"),
                    "Captura": fila.get("Captura") or "-",
                    "Cruce": f"{loc or 'Local'} vs {vis or 'Visitante'}",
                    "1X2 Winamax": f"{c1 or '-'} / {cx or '-'} / {c2 or '-'}",
                    "xG (L / V)": f"{xg_l:.2f} / {xg_v:.2f}",
                    "xG Total": probs["xg_total"],
                    "Prob +2.5": f"{probs['prob_over_25']:.1f}%",
                    "Prob -2.5": f"{probs['prob_under_25']:.1f}%",
                    "Señal": probs["senal"],
                    "Top Marcadores": ", ".join(
                        f"{m['marcador']} ({m['prob']}%)" for m in probs["top_marcadores"][:3]
                    ),
                }
            )

        st.session_state["resultados_10_calculados"] = calculos

    if st.session_state["resultados_10_calculados"]:
        st.dataframe(
            st.session_state["resultados_10_calculados"],
            use_container_width=True,
            hide_index=True,
        )


if __name__ == "__main__":
    main()
