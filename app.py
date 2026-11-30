import hashlib
import math
import re
import unicodedata
from io import BytesIO

import pandas as pd
from PIL import Image, ImageEnhance, ImageOps
import pytesseract
import streamlit as st


st.set_page_config(
    page_title="Detector de Goles (+2.5 / -2.5) - 10 Partidos",
    page_icon="⚽",
    layout="wide",
)

UMBRAL_XG_MIN_OVER_25_DEF = 2.55
UMBRAL_XG_MAX_UNDER_25_DEF = 2.55
PROB_MIN_SENAL_DEF = 50.0
EV_MIN_SENAL_DEF = 0.0
CUOTA_MAX_SENAL_DEF = 2.70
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


def obtener_factor_pais(pais: str) -> float:
    clave = normalizar_texto(pais or "")
    if not clave:
        return 1.0
    return FACTOR_PAIS_NORM.get(clave, 1.0)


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
    lam_seguro = max(0.01, float(lam))
    return math.exp(-lam_seguro + k * math.log(lam_seguro) - math.lgamma(k + 1))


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
    cuota_over: float | None = None,
    cuota_under: float | None = None,
    umbral_over: float = UMBRAL_XG_MIN_OVER_25_DEF,
    umbral_under: float = UMBRAL_XG_MAX_UNDER_25_DEF,
    prob_min_senal: float = PROB_MIN_SENAL_DEF,
    ev_min_senal: float = EV_MIN_SENAL_DEF,
    cuota_max_senal: float = CUOTA_MAX_SENAL_DEF,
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
    ev_over = ((prob_over_25 / 100.0) * cuota_over) - 1.0 if cuota_over else None
    ev_under = ((prob_under_25 / 100.0) * cuota_under) - 1.0 if cuota_under else None

    valido_over = prob_over_25 >= prob_min_senal and prob_over_25 > prob_under_25
    valido_under = prob_under_25 >= prob_min_senal and prob_under_25 > prob_over_25

    ok_cuota_over = (cuota_over is None) or (cuota_over <= cuota_max_senal)
    ok_cuota_under = (cuota_under is None) or (cuota_under <= cuota_max_senal)

    ok_ev_over = (ev_over is None) or (ev_over > 0.0 and ev_over >= ev_min_senal)
    ok_ev_under = (ev_under is None) or (ev_under > 0.0 and ev_under >= ev_min_senal)

    if valido_over and ok_cuota_over and ok_ev_over:
        senal = "SÍ APOSTAR +2.5"
    elif valido_under and ok_cuota_under and ok_ev_under:
        senal = "SÍ APOSTAR -2.5"
    else:
        senal = "NO APOSTAR"

    top_marcadores = sorted(
        marcadores_prob.items(), key=lambda item: item[1], reverse=True
    )[:5]

    return {
        "xg_total": xg_total,
        "prob_over_25": round(prob_over_25, 1),
        "prob_under_25": round(prob_under_25, 1),
        "prob_btts": round(prob_btts, 1),
        "ev_over": ev_over,
        "ev_under": ev_under,
        "senal": senal,
        "top_marcadores": [
            {"marcador": m, "prob": round(p * 100.0, 1)} for m, p in top_marcadores
        ],
    }


def _estilo_senal(val: str) -> str:
    texto = str(val or "").strip().upper()
    if texto.startswith("SÍ APOSTAR"):
        return (
            "background-color: #dcfce7; color: #166534; "
            "font-weight: 700; border-radius: 4px;"
        )
    if texto == "NO APOSTAR":
        return (
            "background-color: #fee2e2; color: #991b1b; "
            "font-weight: 700; border-radius: 4px;"
        )
    return ""


def _crear_estado_partido(idx: int) -> dict:
    return {
        "nombre": f"Partido {idx + 1}",
        "local": "",
        "visitante": "",
        "gf_l": 1.40,
        "gc_l": 1.25,
        "gf_v": 1.30,
        "gc_v": 1.25,
        "over_l": 50.0,
        "over_v": 50.0,
        "cuota_over_25": "",
        "cuota_x": "",
        "cuota_under_25": "",
        "marcadores_txt": "",
        "ocr_firma": "",
    }


def _limpiar_todo() -> None:
    st.session_state["lote_individual"] = [
        _crear_estado_partido(i) for i in range(NUM_PARTIDOS_LOTE)
    ]
    st.session_state["resumen_lote_individual"] = []
    st.session_state["uploader_version"] = st.session_state.get("uploader_version", 0) + 1
    st.session_state["pais_local_txt"] = ""
    st.session_state["pais_visitante_txt"] = ""
    st.session_state["umbral_over_input"] = UMBRAL_XG_MIN_OVER_25_DEF
    st.session_state["umbral_under_input"] = UMBRAL_XG_MAX_UNDER_25_DEF
    st.session_state["prob_min_input"] = PROB_MIN_SENAL_DEF
    st.session_state["ev_min_input"] = EV_MIN_SENAL_DEF
    st.session_state["cuota_max_input"] = CUOTA_MAX_SENAL_DEF
    st.session_state["solo_activos"] = False
    for idx in range(NUM_PARTIDOS_LOTE):
        st.session_state[f"loc_{idx}"] = ""
        st.session_state[f"vis_{idx}"] = ""
        st.session_state[f"gfl_{idx}"] = 1.40
        st.session_state[f"gcl_{idx}"] = 1.25
        st.session_state[f"gfv_{idx}"] = 1.30
        st.session_state[f"gcv_{idx}"] = 1.25
        st.session_state[f"ovl_{idx}"] = 50.0
        st.session_state[f"ovv_{idx}"] = 50.0
        st.session_state[f"cov25_{idx}"] = ""
        st.session_state[f"cx_{idx}"] = ""
        st.session_state[f"cun25_{idx}"] = ""


def _inicializar_estado() -> None:
    if "lote_individual" not in st.session_state:
        st.session_state["lote_individual"] = [
            _crear_estado_partido(i) for i in range(NUM_PARTIDOS_LOTE)
        ]
    if "resumen_lote_individual" not in st.session_state:
        st.session_state["resumen_lote_individual"] = []
    if "uploader_version" not in st.session_state:
        st.session_state["uploader_version"] = 0
    if "pais_local_txt" not in st.session_state:
        st.session_state["pais_local_txt"] = ""
    if "pais_visitante_txt" not in st.session_state:
        st.session_state["pais_visitante_txt"] = ""
    if "umbral_over_input" not in st.session_state:
        st.session_state["umbral_over_input"] = UMBRAL_XG_MIN_OVER_25_DEF
    if "umbral_under_input" not in st.session_state:
        st.session_state["umbral_under_input"] = UMBRAL_XG_MAX_UNDER_25_DEF
    if "prob_min_input" not in st.session_state:
        st.session_state["prob_min_input"] = PROB_MIN_SENAL_DEF
    if "ev_min_input" not in st.session_state:
        st.session_state["ev_min_input"] = EV_MIN_SENAL_DEF
    if "cuota_max_input" not in st.session_state:
        st.session_state["cuota_max_input"] = CUOTA_MAX_SENAL_DEF
    if "solo_activos" not in st.session_state:
        st.session_state["solo_activos"] = False


def _aplicar_ocr_automatico(idx: int, partido: dict, img_bytes: bytes) -> None:
    texto_ocr = ejecutar_ocr_bytes(img_bytes)
    texto_franja = ejecutar_ocr_franja_marcadores(img_bytes)
    datos = extraer_datos_captura_lote(texto_ocr, texto_franja)

    if datos["local"]:
        partido["local"] = datos["local"]
        st.session_state[f"loc_{idx}"] = datos["local"]
    if datos["visitante"]:
        partido["visitante"] = datos["visitante"]
        st.session_state[f"vis_{idx}"] = datos["visitante"]

    partido["gf_l"] = datos["gf_local"]
    partido["gc_l"] = datos["gc_local"]
    partido["gf_v"] = datos["gf_vis"]
    partido["gc_v"] = datos["gc_vis"]
    partido["over_l"] = datos["pct_over_local"]
    partido["over_v"] = datos["pct_over_vis"]
    partido["marcadores_txt"] = ", ".join(datos["marcadores"][:10])

    st.session_state[f"gfl_{idx}"] = datos["gf_local"]
    st.session_state[f"gcl_{idx}"] = datos["gc_local"]
    st.session_state[f"gfv_{idx}"] = datos["gf_vis"]
    st.session_state[f"gcv_{idx}"] = datos["gc_vis"]
    st.session_state[f"ovl_{idx}"] = datos["pct_over_local"]
    st.session_state[f"ovv_{idx}"] = datos["pct_over_vis"]


def main() -> None:
    _inicializar_estado()
    up_ver = st.session_state["uploader_version"]
    st.title("⚽ Detector de Goles (+2.5 / -2.5) — 10 Partidos Separados")

    col_top_1, col_top_2 = st.columns([4, 1])
    with col_top_1:
        st.caption(
            "Cada captura se lee automáticamente al subirla. Revisa o ajusta datos y cuotas, y pulsa Calcular todos los partidos."
        )
    with col_top_2:
        if st.button("🧹 Limpiar todo", key="btn_limpiar_arriba", use_container_width=True):
            _limpiar_todo()
            st.rerun()

    with st.sidebar:
        st.header("Ajustes")
        pais_local_txt = st.text_input("País / Liga Local (opcional)", key="pais_local_txt")
        pais_visitante_txt = st.text_input("País / Liga Visitante (opcional)", key="pais_visitante_txt")
        umbral_over_input = st.number_input(
            "Umbral xG mínimo +2.5",
            min_value=2.00,
            max_value=4.50,
            step=0.05,
            key="umbral_over_input",
        )
        umbral_under_input = st.number_input(
            "Umbral xG máximo -2.5",
            min_value=1.00,
            max_value=3.00,
            step=0.05,
            key="umbral_under_input",
        )
        prob_min_input = st.number_input(
            "Probabilidad mínima señal (%)",
            min_value=45.0,
            max_value=85.0,
            step=1.0,
            key="prob_min_input",
        )
        ev_min_input = st.number_input(
            "EV mínimo con cuota",
            min_value=-0.20,
            max_value=0.50,
            step=0.01,
            key="ev_min_input",
        )
        cuota_max_input = st.number_input(
            "Cuota máxima señal",
            min_value=1.50,
            max_value=4.00,
            step=0.05,
            key="cuota_max_input",
        )
        solo_activos = st.checkbox("Mostrar solo SÍ APOSTAR", key="solo_activos")
        if st.button("🧹 Limpiar todo", key="btn_limpiar_sidebar"):
            _limpiar_todo()
            st.rerun()

    for idx in range(NUM_PARTIDOS_LOTE):
        partido = st.session_state["lote_individual"][idx]
        titulo = f"Partido {idx + 1}"
        if partido["local"] or partido["visitante"]:
            titulo += f": {partido['local'] or 'Local'} vs {partido['visitante'] or 'Visitante'}"

        with st.expander(titulo, expanded=(idx == 0)):
            img_subida = st.file_uploader(
                f"Captura Partido {idx + 1} (se lee automáticamente al subir archivo)",
                type=["png", "jpg", "jpeg", "webp"],
                key=f"cap_{idx}_v{up_ver}",
            )

            if img_subida is not None:
                img_bytes = img_subida.getvalue()
                firma_actual = hashlib.md5(img_bytes).hexdigest()
                if partido.get("ocr_firma") != firma_actual:
                    partido["ocr_firma"] = firma_actual
                    _aplicar_ocr_automatico(idx, partido, img_bytes)
                    st.rerun()

                st.image(
                    img_subida,
                    caption=f"Captura {idx + 1} ({img_subida.name}) — leída automáticamente",
                    width=340,
                )
            elif partido.get("ocr_firma"):
                partido["ocr_firma"] = ""

            if partido["marcadores_txt"]:
                st.caption(f"Marcadores detectados: {partido['marcadores_txt']}")

            c_eq1, c_eq2 = st.columns(2)
            with c_eq1:
                partido["local"] = st.text_input(
                    "Equipo Local", value=partido["local"], key=f"loc_{idx}"
                )
            with c_eq2:
                partido["visitante"] = st.text_input(
                    "Equipo Visitante", value=partido["visitante"], key=f"vis_{idx}"
                )

            s1, s2, s3, s4, s5, s6 = st.columns(6)
            partido["gf_l"] = s1.number_input(
                "GF Local", min_value=0.0, max_value=8.0, step=0.05, value=float(partido["gf_l"]), key=f"gfl_{idx}"
            )
            partido["gc_l"] = s2.number_input(
                "GC Local", min_value=0.0, max_value=8.0, step=0.05, value=float(partido["gc_l"]), key=f"gcl_{idx}"
            )
            partido["gf_v"] = s3.number_input(
                "GF Vis.", min_value=0.0, max_value=8.0, step=0.05, value=float(partido["gf_v"]), key=f"gfv_{idx}"
            )
            partido["gc_v"] = s4.number_input(
                "GC Vis.", min_value=0.0, max_value=8.0, step=0.05, value=float(partido["gc_v"]), key=f"gcv_{idx}"
            )
            partido["over_l"] = s5.number_input(
                "% Over L", min_value=0.0, max_value=100.0, step=1.0, value=float(partido["over_l"]), key=f"ovl_{idx}"
            )
            partido["over_v"] = s6.number_input(
                "% Over V", min_value=0.0, max_value=100.0, step=1.0, value=float(partido["over_v"]), key=f"ovv_{idx}"
            )

            q_ov, q_x, q_un = st.columns(3)
            partido["cuota_over_25"] = q_ov.text_input("+ 2,5", value=partido["cuota_over_25"], key=f"cov25_{idx}")
            partido["cuota_x"] = q_x.text_input("Winamax X", value=partido["cuota_x"], key=f"cx_{idx}")
            partido["cuota_under_25"] = q_un.text_input("- 2,5", value=partido["cuota_under_25"], key=f"cun25_{idx}")

    st.divider()
    if st.button("🚀 Calcular todos los partidos", type="primary"):
        resultados = []
        for idx, partido in enumerate(st.session_state["lote_individual"]):
            c_ov = parsear_cuota(partido["cuota_over_25"])
            cx = parsear_cuota(partido["cuota_x"])
            c_un = parsear_cuota(partido["cuota_under_25"])

            xg_l, xg_v = calcular_xg_moderado(
                gf_local_10=float(partido["gf_l"]),
                gc_local_10=float(partido["gc_l"]),
                gf_vis_10=float(partido["gf_v"]),
                gc_vis_10=float(partido["gc_v"]),
                pais_local=pais_local_txt,
                pais_visitante=pais_visitante_txt,
                cuota_empate=cx,
                pct_over_local=float(partido["over_l"]),
                pct_over_vis=float(partido["over_v"]),
            )
            probs = calcular_probabilidades_goles(
                xg_local=xg_l,
                xg_visitante=xg_v,
                cuota_empate=cx,
                cuota_over=c_ov,
                cuota_under=c_un,
                umbral_over=float(umbral_over_input),
                umbral_under=float(umbral_under_input),
                prob_min_senal=float(prob_min_input),
                ev_min_senal=float(ev_min_input),
                cuota_max_senal=float(cuota_max_input),
            )

            ev_ov = f"{probs['ev_over']:+.3f}" if probs["ev_over"] is not None else "-"
            ev_un = f"{probs['ev_under']:+.3f}" if probs["ev_under"] is not None else "-"

            resultados.append(
                {
                    "Partido": f"Partido {idx + 1}",
                    "Cruce": f"{partido['local'].strip() or 'Local'} vs {partido['visitante'].strip() or 'Visitante'}",
                    "+2.5 / X / -2.5": f"{c_ov or '-'} / {cx or '-'} / {c_un or '-'}",
                    "xG (L / V)": f"{xg_l:.2f} / {xg_v:.2f}",
                    "xG Total": probs["xg_total"],
                    "Prob +2.5": f"{probs['prob_over_25']:.1f}%",
                    "Prob -2.5": f"{probs['prob_under_25']:.1f}%",
                    "EV +2.5 / -2.5": f"{ev_ov} / {ev_un}",
                    "Señal": probs["senal"],
                    "Top Marcadores": ", ".join(
                        f"{m['marcador']} ({m['prob']}%)" for m in probs["top_marcadores"][:3]
                    ),
                }
            )

        st.session_state["resumen_lote_individual"] = resultados

    if st.session_state["resumen_lote_individual"]:
        st.subheader("Resultados de los 10 partidos")
        tabla_total = st.session_state["resumen_lote_individual"]
        total_si = sum(1 for r in tabla_total if str(r["Señal"]).startswith("SÍ APOSTAR"))
        total_no = sum(1 for r in tabla_total if str(r["Señal"]) == "NO APOSTAR")

        m1, m2 = st.columns(2)
        m1.markdown(
            f"<div style='background:#dcfce7;color:#166534;padding:8px 12px;border-radius:6px;font-weight:700;'>🟢 SÍ APOSTAR: {total_si}</div>",
            unsafe_allow_html=True,
        )
        m2.markdown(
            f"<div style='background:#fee2e2;color:#991b1b;padding:8px 12px;border-radius:6px;font-weight:700;'>🔴 NO APOSTAR: {total_no}</div>",
            unsafe_allow_html=True,
        )

        tabla = tabla_total
        if solo_activos:
            tabla = [r for r in tabla if str(r["Señal"]).startswith("SÍ APOSTAR")]

        df_res = pd.DataFrame(tabla)
        if not df_res.empty and "Señal" in df_res.columns:
            estilo = df_res.style.map(_estilo_senal, subset=["Señal"])
            st.dataframe(
                estilo,
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.dataframe(
                df_res,
                use_container_width=True,
                hide_index=True,
            )


if __name__ == "__main__":
    main()
