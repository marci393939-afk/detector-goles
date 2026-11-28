import io
import re
import unicodedata
from typing import Dict, Optional, Tuple

from PIL import Image
import streamlit as st

st.set_page_config(
    page_title="Football Analytics & OCR",
    page_icon="⚽",
    layout="wide",
)

# ---------------------------------------------------------------------------
# 1. Diccionario de equipos -> país (ampliable fácilmente)
# ---------------------------------------------------------------------------
TEAM_TO_COUNTRY: Dict[str, str] = {
    # España
    "real madrid": "España",
    "barcelona": "España",
    "atletico madrid": "España",
    "athletic bilbao": "España",
    "real sociedad": "España",
    "real betis": "España",
    "villarreal": "España",
    "sevilla": "España",
    "valencia": "España",
    "levante": "España",
    "celta": "España",
    "osasuna": "España",
    "getafe": "España",
    "girona": "España",
    "mallorca": "España",
    "alaves": "España",
    "las palmas": "España",
    "rayo vallecano": "España",
    "espanyol": "España",
    "valladolid": "España",
    "elche": "España",
    # Inglaterra
    "arsenal": "Inglaterra",
    "aston villa": "Inglaterra",
    "bournemouth": "Inglaterra",
    "brentford": "Inglaterra",
    "brighton": "Inglaterra",
    "chelsea": "Inglaterra",
    "crystal palace": "Inglaterra",
    "everton": "Inglaterra",
    "fulham": "Inglaterra",
    "ipswich": "Inglaterra",
    "leicester": "Inglaterra",
    "liverpool": "Inglaterra",
    "manchester city": "Inglaterra",
    "man city": "Inglaterra",
    "manchester united": "Inglaterra",
    "man utd": "Inglaterra",
    "newcastle": "Inglaterra",
    "nottingham forest": "Inglaterra",
    "southampton": "Inglaterra",
    "tottenham": "Inglaterra",
    "west ham": "Inglaterra",
    "wolves": "Inglaterra",
    # Italia
    "inter": "Italia",
    "inter milan": "Italia",
    "milan": "Italia",
    "juventus": "Italia",
    "napoli": "Italia",
    "atalanta": "Italia",
    "roma": "Italia",
    "lazio": "Italia",
    "fiorentina": "Italia",
    "bologna": "Italia",
    "torino": "Italia",
    "udinese": "Italia",
    "genoa": "Italia",
    "como": "Italia",
    "parma": "Italia",
    "verona": "Italia",
    "cagliari": "Italia",
    "empoli": "Italia",
    "lecce": "Italia",
    "monza": "Italia",
    # Alemania
    "bayern munich": "Alemania",
    "bayern": "Alemania",
    "borussia dortmund": "Alemania",
    "dortmund": "Alemania",
    "bayer leverkusen": "Alemania",
    "leverkusen": "Alemania",
    "rb leipzig": "Alemania",
    "leipzig": "Alemania",
    "stuttgart": "Alemania",
    "eintracht frankfurt": "Alemania",
    "frankfurt": "Alemania",
    "freiburg": "Alemania",
    "wolfsburg": "Alemania",
    "hoffenheim": "Alemania",
    "werder bremen": "Alemania",
    "mainz": "Alemania",
    "augsburg": "Alemania",
    "bochum": "Alemania",
    "heidenheim": "Alemania",
    "st pauli": "Alemania",
    # Francia
    "psg": "Francia",
    "paris saint germain": "Francia",
    "marseille": "Francia",
    "lyon": "Francia",
    "monaco": "Francia",
    "lille": "Francia",
    "nice": "Francia",
    "lens": "Francia",
    "rennes": "Francia",
    "strasbourg": "Francia",
    "toulouse": "Francia",
    "nantes": "Francia",
    "montpellier": "Francia",
    "reims": "Francia",
    "auxerre": "Francia",
    "angers": "Francia",
    "brest": "Francia",
    "le havre": "Francia",
    # Portugal
    "benfica": "Portugal",
    "porto": "Portugal",
    "sporting cp": "Portugal",
    "sporting lisboa": "Portugal",
    "braga": "Portugal",
    "vitoria guimaraes": "Portugal",
    # Países Bajos
    "ajax": "Países Bajos",
    "psv": "Países Bajos",
    "feyenoord": "Países Bajos",
    "az alkmaar": "Países Bajos",
    "twente": "Países Bajos",
    "utrecht": "Países Bajos",
}

COUNTRIES = [
    "Otro / Seleccionar",
    "España",
    "Inglaterra",
    "Italia",
    "Alemania",
    "Francia",
    "Portugal",
    "Países Bajos",
]


def normalize_text(value: str) -> str:
    """Elimina tildes, símbolos y espacios extra para comparar nombres."""
    if not value:
        return ""
    decomposed = unicodedata.normalize("NFD", value.lower().strip())
    without_accents = "".join(
        ch for ch in decomposed if unicodedata.category(ch) != "Mn"
    )
    cleaned = re.sub(r"[^a-z0-9\s]", " ", without_accents)
    return re.sub(r"\s+", " ", cleaned).strip()


def detect_country_from_teams(home_team: str, away_team: str) -> Optional[str]:
    """Detecta el país a partir del equipo local o del visitante."""
    for team in (home_team, away_team):
        norm = normalize_text(team)
        if not norm:
            continue

        # 1. Coincidencia exacta
        if norm in TEAM_TO_COUNTRY:
            return TEAM_TO_COUNTRY[norm]

        # 2. Coincidencia por palabra/subcadena (priorizando nombres más largos)
        for key in sorted(TEAM_TO_COUNTRY.keys(), key=len, reverse=True):
            pattern = rf"(?:^|\s){re.escape(key)}(?:$|\s)"
            if re.search(pattern, norm):
                return TEAM_TO_COUNTRY[key]

    return None


def load_image_to_rgb(source) -> Tuple[Optional[Image.Image], Optional[bytes], Optional[str]]:
    """
    Lee una imagen desde UploadedFile, bytes o PIL.Image, la normaliza a RGB
    y devuelve (imagen_rgb, bytes_png, mensaje_error).
    """
    if source is None:
        return None, None, None

    try:
        if isinstance(source, Image.Image):
            img = source
        elif isinstance(source, (bytes, bytearray)):
            if len(source) == 0:
                return None, None, "La imagen pegada está vacía (0 bytes)."
            img = Image.open(io.BytesIO(source))
        else:
            raw_bytes = source.getvalue()
            if not raw_bytes:
                return None, None, "El archivo o captura no contiene datos."
            img = Image.open(io.BytesIO(raw_bytes))

        img.load()
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        elif img.mode == "L":
            img = img.convert("RGB")

        buf = io.BytesIO()
        img.save(buf, format="PNG")
        png_bytes = buf.getvalue()
        return img, png_bytes, None

    except Exception as exc:
        return None, None, f"No se pudo leer la imagen: {exc}"


# ---------------------------------------------------------------------------
# 2. Inicialización segura de st.session_state
# ---------------------------------------------------------------------------
defaults = {
    "home_team": "",
    "away_team": "",
    "country": "Otro / Seleccionar",
    "last_auto_country": None,
    "home_img_bytes": None,
    "home_img_size": None,
    "home_img_err": None,
    "away_img_bytes": None,
    "away_img_size": None,
    "away_img_err": None,
}
for k, v in defaults.items():
    if k not in st.session_state:
        st.session_state[k] = v


def on_team_change() -> None:
    """Actualiza el país automáticamente cuando cambian los equipos."""
    detected = detect_country_from_teams(
        st.session_state.get("home_team", ""),
        st.session_state.get("away_team", ""),
    )
    if detected and detected in COUNTRIES:
        # Solo sobreescribe si el usuario no eligió manualmente otro país distinto
        if (
            st.session_state["country"] in ("Otro / Seleccionar", st.session_state["last_auto_country"])
        ):
            st.session_state["country"] = detected
            st.session_state["last_auto_country"] = detected


def on_country_change() -> None:
    """Marca que el usuario seleccionó el país manualmente."""
    if st.session_state["country"] != st.session_state["last_auto_country"]:
        st.session_state["last_auto_country"] = None


# ---------------------------------------------------------------------------
# 3. Interfaz principal
# ---------------------------------------------------------------------------
st.title("⚽ Análisis de Partido y Capturas (Últimos 10)")

col_top_1, col_top_2, col_top_3 = st.columns([2, 2, 1.5])
with col_top_1:
    st.text_input(
        "Equipo Local",
        key="home_team",
        placeholder="Ej. Valencia, Arsenal, Inter...",
        on_change=on_team_change,
    )
with col_top_2:
    st.text_input(
        "Equipo Visitante",
        key="away_team",
        placeholder="Ej. Levante, Chelsea, Milan...",
        on_change=on_team_change,
    )
with col_top_3:
    st.selectbox(
        "País (auto)",
        options=COUNTRIES,
        key="country",
        on_change=on_country_change,
    )

st.divider()

# ---------------------------------------------------------------------------
# 4. Capturas de los últimos 10 partidos (Local y Visitante independientes)
# ---------------------------------------------------------------------------
st.subheader("Capturas de los últimos 10 partidos")

col_home_cap, col_away_cap = st.columns(2)

with col_home_cap:
    st.markdown("**Captura Local (últimos 10)**")
    home_upload = st.file_uploader(
        "Pega o sube captura del equipo local",
        type=["png", "jpg", "jpeg", "webp"],
        key="uploader_home_10",
        label_visibility="collapsed",
    )
    if home_upload is not None:
        img_h, bytes_h, err_h = load_image_to_rgb(home_upload)
        st.session_state["home_img_err"] = err_h
        if img_h is not None and bytes_h is not None:
            st.session_state["home_img_bytes"] = bytes_h
            st.session_state["home_img_size"] = img_h.size

    if st.session_state["home_img_err"]:
        st.error(st.session_state["home_img_err"])
    elif st.session_state["home_img_bytes"]:
        st.image(
            st.session_state["home_img_bytes"],
            caption=f"Local — {st.session_state['home_img_size'][0]}x{st.session_state['home_img_size'][1]}px",
            use_container_width=True,
        )
    else:
        st.info("Sin captura local cargada todavía.")

with col_away_cap:
    st.markdown("**Captura Visitante (últimos 10)**")
    away_upload = st.file_uploader(
        "Pega o sube captura del equipo visitante",
        type=["png", "jpg", "jpeg", "webp"],
        key="uploader_away_10",
        label_visibility="collapsed",
    )
    if away_upload is not None:
        img_a, bytes_a, err_a = load_image_to_rgb(away_upload)
        st.session_state["away_img_err"] = err_a
        if img_a is not None and bytes_a is not None:
            st.session_state["away_img_bytes"] = bytes_a
            st.session_state["away_img_size"] = img_a.size

    if st.session_state["away_img_err"]:
        st.error(st.session_state["away_img_err"])
    elif st.session_state["away_img_bytes"]:
        st.image(
            st.session_state["away_img_bytes"],
            caption=f"Visitante — {st.session_state['away_img_size'][0]}x{st.session_state['away_img_size'][1]}px",
            use_container_width=True,
        )
    else:
        st.info("Sin captura visitante cargada todavía.")

st.divider()

# ---------------------------------------------------------------------------
# 5. Botón de limpieza rápida
# ---------------------------------------------------------------------------
if st.button("Limpiar partido y capturas", type="secondary"):
    for key in (
        "home_team",
        "away_team",
        "last_auto_country",
        "home_img_bytes",
        "home_img_size",
        "home_img_err",
        "away_img_bytes",
        "away_img_size",
        "away_img_err",
    ):
        st.session_state[key] = None if "img" in key or key == "last_auto_country" else ""
    st.session_state["country"] = "Otro / Seleccionar"
    st.rerun()
