import math
import re
from dataclasses import dataclass
from typing import List, Tuple

import numpy as np
import pandas as pd
import streamlit as st

try:
    import pytesseract
    from PIL import Image, ImageOps

    OCR_AVAILABLE = True
except ImportError:
    pytesseract = None
    Image = None
    ImageOps = None
    OCR_AVAILABLE = False


st.set_page_config(page_title="Detector +2.5 / -2.5", page_icon="⚽", layout="wide")

DEFAULT_MIN_EDGE = 4.0
DEFAULT_XG_THRESHOLD = 2.65
DEFAULT_MIN_PROB = 51.0


@dataclass
class MatchInput:
    home_team: str
    away_team: str
    odd_home: float
    odd_draw: float
    odd_away: float
    odd_over_25: float
    odd_under_25: float
    home_scores: List[Tuple[int, int]]
    away_scores: List[Tuple[int, int]]
    raw_ocr_home: str = ""
    raw_ocr_away: str = ""
    filtered_lines_home: List[str] = None
    filtered_lines_away: List[str] = None

    def __post_init__(self):
        if self.filtered_lines_home is None:
            self.filtered_lines_home = []
        if self.filtered_lines_away is None:
            self.filtered_lines_away = []


def tesseract_installed() -> bool:
    if not OCR_AVAILABLE or pytesseract is None:
        return False
    try:
        _ = pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


def normalize_name(name: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9áéíóúüñÁÉÍÓÚÜÑ\s]", " ", (name or "").lower())
    return re.sub(r"\s+", " ", clean).strip()


def is_reserve_or_unwanted_line(line: str, target_team: str = "") -> bool:
    low = normalize_name(line)
    if not low:
        return False

    reserve_patterns = [
        r"\bu\s*1[5-9]\b",
        r"\bu\s*2[0-3]\b",
        r"\bsub\s*1[5-9]\b",
        r"\bsub\s*2[0-3]\b",
        r"\breserves?\b",
        r"\bfem\.?\b",
        r"\bwomen\b",
    ]
    for pat in reserve_patterns:
        if re.search(pat, low):
            return True

    target_norm = normalize_name(target_team)
    tokens = [
        t
        for t in target_norm.split()
        if len(t) > 2 and t not in {"fc", "cf", "sc", "cd", "ud", "sd", "ac", "ssu"}
    ]
    if tokens:
        team_stem = r"\b" + r"\s+".join(re.escape(t) for t in tokens[:2]) + r"\b"
        if re.search(team_stem + r"\s+(2|ii|b)\b", low):
            return True
    else:
        if re.search(r"\b[a-záéíóúñ]{3,}\s+(2|ii|b)\b", low):
            return True

    return False


def clean_ocr_text_for_team(raw_text: str, target_team: str = "") -> Tuple[str, List[str]]:
    if not raw_text:
        return "", []
    kept_lines: List[str] = []
    removed_lines: List[str] = []

    for line in raw_text.splitlines():
        s = line.strip()
        if not s:
            continue
        if is_reserve_or_unwanted_line(s, target_team=target_team):
            removed_lines.append(s)
        else:
            kept_lines.append(s)

    return "\n".join(kept_lines), removed_lines


def parse_scores_text(text: str) -> List[Tuple[int, int]]:
    matches = re.findall(r"\b(\d{1,2})\s*[-–:]\s*(\d{1,2})\b", text or "")
    return [(int(h), int(a)) for h, a in matches]


def extract_ocr_data(uploaded_file, target_team: str = "") -> Tuple[str, List[Tuple[int, int]], List[str]]:
    if not uploaded_file or not tesseract_installed() or Image is None:
        return "", [], []
    img = Image.open(uploaded_file)
    gray = ImageOps.grayscale(img)
    w, h = gray.size
    enlarged = gray.resize((max(1, w * 2), max(1, h * 2)))
    raw_text = pytesseract.image_to_string(enlarged, lang="spa+eng").strip()
    filtered_text, removed_lines = clean_ocr_text_for_team(raw_text, target_team=target_team)
    scores = parse_scores_text(filtered_text)
    return raw_text, scores, removed_lines


def poisson_pmf(k: int, lam: float) -> float:
    lam = max(0.05, lam)
    return (math.exp(-lam) * (lam ** k)) / math.factorial(k)


def estimate_xg(
    home_scores: List[Tuple[int, int]],
    away_scores: List[Tuple[int, int]],
    odd_home: float,
    odd_away: float,
) -> Tuple[float, float, float, float, float, float, float, float]:
    h_list = home_scores[:10] if home_scores else [(1, 1)] * 10
    a_list = away_scores[:10] if away_scores else [(1, 1)] * 10

    home_gf = float(np.mean([s[0] for s in h_list]))
    home_ga = float(np.mean([s[1] for s in h_list]))
    away_gf = float(np.mean([s[1] for s in a_list]))
    away_ga = float(np.mean([s[0] for s in a_list]))

    home_over_rate = float(np.mean([1.0 if (s[0] + s[1]) > 2 else 0.0 for s in h_list]) * 100.0)
    away_over_rate = float(np.mean([1.0 if (s[0] + s[1]) > 2 else 0.0 for s in a_list]) * 100.0)

    raw_home_xg = (home_gf + away_ga) / 2.0
    raw_away_xg = (away_gf + home_ga) / 2.0

    imp_h = 1.0 / max(1.01, odd_home)
    imp_a = 1.0 / max(1.01, odd_away)
    total_imp = max(0.01, imp_h + imp_a)
    market_share_h = imp_h / total_imp

    total_xg = float(np.clip(raw_home_xg + raw_away_xg, 1.10, 4.80))
    xg_home = float(np.clip(0.65 * raw_home_xg + 0.35 * (total_xg * market_share_h), 0.25, 3.50))
    xg_away = float(np.clip(0.65 * raw_away_xg + 0.35 * (total_xg * (1.0 - market_share_h)), 0.25, 3.50))

    return xg_home, xg_away, home_gf, home_ga, away_gf, away_ga, home_over_rate, away_over_rate


def evaluate_match(
    m: MatchInput,
    min_edge: float = DEFAULT_MIN_EDGE,
    xg_threshold: float = DEFAULT_XG_THRESHOLD,
    min_prob: float = DEFAULT_MIN_PROB,
    max_goals: int = 7,
) -> dict:
    xg_h, xg_a, h_gf, h_ga, a_gf, a_ga, h_ov, a_ov = estimate_xg(
        m.home_scores, m.away_scores, m.odd_home, m.odd_away
    )

    p_h = [poisson_pmf(i, xg_h) for i in range(max_goals + 1)]
    p_a = [poisson_pmf(j, xg_a) for j in range(max_goals + 1)]

    prob_over_25 = 0.0
    prob_under_25 = 0.0
    prob_draw = 0.0
    exact_scores = []

    for i in range(max_goals + 1):
        for j in range(max_goals + 1):
            p = p_h[i] * p_a[j]
            exact_scores.append((f"{i} - {j}", p, i, j))
            if (i + j) > 2:
                prob_over_25 += p
            else:
                prob_under_25 += p
            if i == j:
                prob_draw += p

    total_prob = prob_over_25 + prob_under_25
    prob_over_25 /= total_prob
    prob_under_25 /= total_prob

    exact_scores.sort(key=lambda x: x[1], reverse=True)
    top3 = exact_scores[:3]

    imp_over = 1.0 / max(1.01, m.odd_over_25)
    imp_under = 1.0 / max(1.01, m.odd_under_25)
    fair_over = imp_over / (imp_over + imp_under)
    fair_under = imp_under / (imp_over + imp_under)

    prob_over_pct = prob_over_25 * 100.0
    prob_under_pct = prob_under_25 * 100.0
    edge_over = prob_over_pct - (fair_over * 100.0)
    edge_under = prob_under_pct - (fair_under * 100.0)

    xg_total = xg_h + xg_a
    over_xg_ok = xg_total >= xg_threshold
    under_xg_ok = xg_total < xg_threshold

    over_ok = over_xg_ok and edge_over >= min_edge and prob_over_pct >= min_prob
    under_ok = under_xg_ok and edge_under >= min_edge and prob_under_pct >= min_prob

    if over_ok:
        decision = f"APOSTAR +2.5 goles @ {m.odd_over_25:.2f}"
        forecast = "+2.5 goles (mín. 3 goles)"
        short_decision = f"✅ +2.5 goles @ {m.odd_over_25:.2f}"
    elif under_ok:
        decision = f"APOSTAR -2.5 goles @ {m.odd_under_25:.2f}"
        forecast = "-2.5 goles (máx. 2 goles)"
        short_decision = f"✅ -2.5 goles @ {m.odd_under_25:.2f}"
    else:
        decision = "SIN ENTRADA / FILTRO"
        forecast = "+2.5 goles" if prob_over_pct >= prob_under_pct else "-2.5 goles"
        short_decision = "⏸️ Sin entrada"

    def build_filter_reason(edge_val: float, prob_val: float, xg_ok: bool, is_ok: bool, is_over: bool) -> str:
        if is_ok:
            return "OK"
        reasons = []
        if not xg_ok:
            if is_over:
                reasons.append(f"xG {xg_total:.2f} < {xg_threshold:.2f}")
            else:
                reasons.append(f"xG {xg_total:.2f} >= {xg_threshold:.2f}")
        if edge_val < min_edge:
            reasons.append(f"ventaja {edge_val:+.1f}% < {min_edge:.1f}%")
        if prob_val < min_prob:
            reasons.append(f"prob. {prob_val:.1f}% < {min_prob:.1f}%")
        return " · ".join(reasons) if reasons else "No cumple filtro"

    return {
        "partido": f"{m.home_team} vs {m.away_team}",
        "cuotas_1x2": f"{m.odd_home:.2f} / {m.odd_draw:.2f} / {m.odd_away:.2f}",
        "xg_total": round(xg_total, 2),
        "xg_home": round(xg_h, 2),
        "xg_away": round(xg_a, 2),
        "pronostico": forecast,
        "decision_corta": short_decision,
        "decision": decision,
        "prob_over_25": prob_over_pct,
        "prob_under_25": prob_under_pct,
        "prob_draw": prob_draw * 100.0,
        "fair_over": fair_over * 100.0,
        "fair_under": fair_under * 100.0,
        "imp_over": imp_over * 100.0,
        "imp_under": imp_under * 100.0,
        "edge_over": edge_over,
        "edge_under": edge_under,
        "min_edge": min_edge,
        "xg_threshold": xg_threshold,
        "min_prob": min_prob,
        "filtro_over": build_filter_reason(edge_over, prob_over_pct, over_xg_ok, over_ok, True),
        "filtro_under": build_filter_reason(edge_under, prob_under_pct, under_xg_ok, under_ok, False),
        "top3": top3,
        "home_count": len(m.home_scores),
        "away_count": len(m.away_scores),
        "home_scores": m.home_scores,
        "away_scores": m.away_scores,
        "h_gf": h_gf,
        "h_ga": h_ga,
        "a_gf": a_gf,
        "a_ga": a_ga,
        "h_ov": h_ov,
        "a_ov": a_ov,
        "raw_ocr_home": m.raw_ocr_home,
        "raw_ocr_away": m.raw_ocr_away,
        "filtered_lines_home": m.filtered_lines_home,
        "filtered_lines_away": m.filtered_lines_away,
        "odd_over_25": m.odd_over_25,
        "odd_under_25": m.odd_under_25,
        "odd_draw": m.odd_draw,
    }


def recalculate_stored_inputs() -> None:
    if st.session_state.get("last_inputs"):
        st.session_state["results"] = [
            evaluate_match(
                m,
                min_edge=st.session_state.get("flt_min_edge", DEFAULT_MIN_EDGE),
                xg_threshold=st.session_state.get("flt_xg_threshold", DEFAULT_XG_THRESHOLD),
                min_prob=st.session_state.get("flt_min_prob", DEFAULT_MIN_PROB),
            )
            for m in st.session_state["last_inputs"]
        ]


def reset_and_recalculate() -> None:
    st.session_state["flt_min_edge"] = DEFAULT_MIN_EDGE
    st.session_state["flt_xg_threshold"] = DEFAULT_XG_THRESHOLD
    st.session_state["flt_min_prob"] = DEFAULT_MIN_PROB
    recalculate_stored_inputs()


st.title("⚽ Detector +2.5 / -2.5")

if not tesseract_installed():
    st.warning(
        "⚠️ Aviso OCR: Tesseract no está instalado o no es accesible en este entorno. "
        "Puedes seguir usando la aplicación escribiendo los marcadores y cuotas manualmente."
    )

if "results" not in st.session_state:
    st.session_state["results"] = []
if "last_inputs" not in st.session_state:
    st.session_state["last_inputs"] = []

st.session_state.setdefault("flt_min_edge", DEFAULT_MIN_EDGE)
st.session_state.setdefault("flt_xg_threshold", DEFAULT_XG_THRESHOLD)
st.session_state.setdefault("flt_min_prob", DEFAULT_MIN_PROB)

num_matches = st.number_input("Número de partidos a analizar", min_value=1, max_value=10, value=1, step=1)

with st.expander("⚙️ Ajustes avanzados de filtros", expanded=False):
    f1, f2, f3 = st.columns(3)
    min_edge = f1.slider(
        "Umbral de ventaja real (%)",
        min_value=0.0,
        max_value=15.0,
        step=0.5,
        key="flt_min_edge",
        on_change=recalculate_stored_inputs,
    )
    xg_threshold = f2.slider(
        "Límite xG total (+2.5 / -2.5)",
        min_value=1.80,
        max_value=3.50,
        step=0.05,
        key="flt_xg_threshold",
        on_change=recalculate_stored_inputs,
    )
    min_prob = f3.slider(
        "Probabilidad mínima del modelo (%)",
        min_value=45.0,
        max_value=75.0,
        step=0.5,
        key="flt_min_prob",
        on_change=recalculate_stored_inputs,
    )
    st.button("Restablecer filtros", on_click=reset_and_recalculate)

inputs: List[MatchInput] = []

for idx in range(int(num_matches)):
    with st.expander(f"Partido {idx + 1}", expanded=(idx == 0)):
        c1, c2 = st.columns(2)
        home_team = c1.text_input("Equipo local", value="SSU Politehnica Timișoara", key=f"h_team_{idx}")
        away_team = c2.text_input("Equipo visitante", value="Corvinul Hunedoara", key=f"a_team_{idx}")

        q1, q2, q3, q4, q5 = st.columns(5)
        odd_home = q1.number_input("Cuota 1", min_value=1.01, value=6.75, step=0.05, key=f"o1_{idx}")
        odd_draw = q2.number_input("Cuota X", min_value=1.01, value=4.50, step=0.05, key=f"ox_{idx}")
        odd_away = q3.number_input("Cuota 2", min_value=1.01, value=1.37, step=0.05, key=f"o2_{idx}")
        odd_over = q4.number_input("Cuota +2.5", min_value=1.01, value=1.80, step=0.02, key=f"ov_{idx}")
        odd_under = q5.number_input("Cuota -2.5", min_value=1.01, value=1.92, step=0.02, key=f"un_{idx}")

        up1, up2 = st.columns(2)
        img_h = up1.file_uploader(
            f"Captura últimos partidos local (P{idx+1})", type=["png", "jpg", "jpeg"], key=f"img_h_{idx}"
        )
        img_a = up2.file_uploader(
            f"Captura últimos partidos visitante (P{idx+1})", type=["png", "jpg", "jpeg"], key=f"img_a_{idx}"
        )

        raw_h, ocr_h, filt_h = extract_ocr_data(img_h, target_team=home_team)
        raw_a, ocr_a, filt_a = extract_ocr_data(img_a, target_team=away_team)

        if len(ocr_h) < 10 or len(ocr_a) < 10:
            st.warning(
                f"⚠️ Partido {idx + 1} incompleto: se detectaron {len(ocr_h)} partidos del local y "
                f"{len(ocr_a)} del visitante (se recomiendan 10 por equipo). Revisa los campos de marcadores."
            )

        if filt_h or filt_a:
            st.info(
                f"🧹 Filtro anti-filiales activo en Partido {idx + 1}: se descartaron líneas sospechosas "
                f"(Local: {len(filt_h)} | Visitante: {len(filt_a)})."
            )

        default_h_str = ", ".join(f"{a}-{b}" for a, b in ocr_h) if ocr_h else "2-0, 0-1, 4-1, 0-0, 2-2, 1-1, 1-0, 0-1, 1-1, 3-4"
        default_a_str = ", ".join(f"{a}-{b}" for a, b in ocr_a) if ocr_a else "2-1, 0-4, 0-1, 2-0, 0-0, 0-3, 0-2, 0-3, 2-2, 0-2"

        m1, m2 = st.columns(2)
        txt_h = m1.text_input("Marcadores local (últimos 10)", value=default_h_str, key=f"m_h_{idx}")
        txt_a = m2.text_input("Marcadores visitante (últimos 10)", value=default_a_str, key=f"m_a_{idx}")

        parsed_h = parse_scores_text(txt_h)[:10]
        parsed_a = parse_scores_text(txt_a)[:10]

        inputs.append(
            MatchInput(
                home_team=home_team.strip() or f"Local {idx+1}",
                away_team=away_team.strip() or f"Visitante {idx+1}",
                odd_home=odd_home,
                odd_draw=odd_draw,
                odd_away=odd_away,
                odd_over_25=odd_over,
                odd_under_25=odd_under,
                home_scores=parsed_h,
                away_scores=parsed_a,
                raw_ocr_home=raw_h,
                raw_ocr_away=raw_a,
                filtered_lines_home=filt_h,
                filtered_lines_away=filt_a,
            )
        )

col_btn1, col_btn2 = st.columns([1, 4])
if col_btn1.button("Calcular todos los partidos", type="primary"):
    st.session_state["last_inputs"] = inputs
    st.session_state["results"] = [
        evaluate_match(
            m,
            min_edge=min_edge,
            xg_threshold=xg_threshold,
            min_prob=min_prob,
        )
        for m in inputs
    ]

if col_btn2.button("Limpiar resultados"):
    st.session_state["results"] = []
    st.session_state["last_inputs"] = []

results = st.session_state["results"]
if results:
    st.subheader(f"📊 Resumen de los {len(results)} partidos calculados")
    summary_rows = []
    for i, r in enumerate(results, start=1):
        top3_str = " · ".join(f"{sc} ({prob*100:.1f}%)" for sc, prob, _, _ in r["top3"])
        summary_rows.append(
            {
                "#": i,
                "Partido": r["partido"],
                "Cuotas 1X2": r["cuotas_1x2"],
                "xG total": f"{r['xg_total']:.2f}",
                "Pronóstico": r["pronostico"],
                "Decisión": r["decision_corta"],
                "Top 3 Exactos": top3_str,
            }
        )
    st.dataframe(pd.DataFrame(summary_rows), use_container_width=True, hide_index=True)

    for i, r in enumerate(results, start=1):
        with st.expander(f"Partido {i}: {r['partido']} — {r['decision']} (xG {r['xg_total']:.2f})", expanded=(i == 1)):
            if r["home_count"] < 10 or r["away_count"] < 10:
                st.warning(
                    f"⚠️ Partidos incompletos en el cálculo: Local tiene {r['home_count']}/10 y "
                    f"Visitante tiene {r['away_count']}/10 marcadores."
                )

            k1, k2, k3, k4 = st.columns(4)
            k1.metric("xG total", f"{r['xg_total']:.2f} ({r['xg_home']:.2f}-{r['xg_away']:.2f})")
            k2.metric("+2.5 goles", f"{r['prob_over_25']:.1f}%")
            k3.metric("-2.5 goles", f"{r['prob_under_25']:.1f}%")
            k4.metric("Empate (X)", f"{r['prob_draw']:.1f}%")

            st.caption(
                f"Lectura de goles: **{r['pronostico']}** · Cuotas 1X2: `{r['cuotas_1x2']}` · "
                f"Filtros: xG `{r['xg_threshold']:.2f}` | ventaja `{r['min_edge']:.1f}%` | prob. mín. `{r['min_prob']:.1f}%`"
            )

            st.markdown("### 🎯 Top 3 Resultados Exactos más seguros")
            t1, t2, t3 = st.columns(3)
            medals = ["🥇 1.º Más probable", "🥈 2.º Más probable", "🥉 3.º Más probable"]
            for col, medal, (sc, prob, gh, ga) in zip([t1, t2, t3], medals, r["top3"]):
                fair_odd = (1.0 / prob) if prob > 0 else 99.0
                trend = "Local (1)" if gh > ga else ("Visitante (2)" if ga > gh else "Empate (X)")
                ou_tag = "+2.5 goles" if (gh + ga) > 2 else "-2.5 goles"
                with col:
                    st.markdown(f"**{medal}**")
                    st.code(sc)
                    st.write(f"**Probabilidad:** `{prob*100:.1f}%`")
                    st.write(f"**Cuota justa:** `{fair_odd:.2f}`")
                    st.write(f"**Tendencia:** `{trend}` · `{ou_tag}`")

            all_20 = r["home_scores"] + r["away_scores"]
            scores_str = ", ".join(f"{a}-{b}" for a, b in all_20)
            st.caption(
                f"Marcadores OCR ({len(all_20)}): {scores_str} · "
                f"Local GF/GC {r['h_gf']:.2f}/{r['h_ga']:.2f} ({r['h_ov']:.0f}% +2.5) · "
                f"Visitante GF/GC {r['a_gf']:.2f}/{r['a_ga']:.2f} ({r['a_ov']:.0f}% +2.5)"
            )

            if r["filtered_lines_home"] or r["filtered_lines_away"]:
                st.caption(
                    f"Líneas filtradas — Local: {r['filtered_lines_home']} | "
                    f"Visitante: {r['filtered_lines_away']}"
                )

            if r["raw_ocr_home"]:
                st.text_area("OCR Completo Local (raw)", value=r["raw_ocr_home"], height=90, key=f"raw_h_{i}")
            if r["raw_ocr_away"]:
                st.text_area("OCR Completo Visitante (raw)", value=r["raw_ocr_away"], height=90, key=f"raw_a_{i}")

            market_df = pd.DataFrame(
                [
                    {
                        "Mercado": "+2.5 goles",
                        "Cuota": f"{r['odd_over_25']:.2f}",
                        "Prob. modelo": f"{r['prob_over_25']:.1f}%",
                        "Prob. sin margen": f"{r['fair_over']:.1f}%",
                        "Prob. implícita": f"{r['imp_over']:.1f}%",
                        "Ventaja real": f"{r['edge_over']:+.1f}%",
                        "Filtro": r["filtro_over"],
                    },
                    {
                        "Mercado": "-2.5 goles",
                        "Cuota": f"{r['odd_under_25']:.2f}",
                        "Prob. modelo": f"{r['prob_under_25']:.1f}%",
                        "Prob. sin margen": f"{r['fair_under']:.1f}%",
                        "Prob. implícita": f"{r['imp_under']:.1f}%",
                        "Ventaja real": f"{r['edge_under']:+.1f}%",
                        "Filtro": r["filtro_under"],
                    },
                    {
                        "Mercado": "Empate (X ref.)",
                        "Cuota": f"{r['odd_draw']:.2f}",
                        "Prob. modelo": f"{r['prob_draw']:.1f}%",
                        "Prob. sin margen": "—",
                        "Prob. implícita": f"{(1.0/max(1.01, r['odd_draw']))*100:.1f}%",
                        "Ventaja real": "—",
                        "Filtro": "Ref.",
                    },
                ]
            )
            st.dataframe(market_df, use_container_width=True, hide_index=True)
