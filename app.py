import math
import re
from dataclasses import dataclass
from typing import List, Optional, Tuple

import numpy as np
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Detector +2.5 / -2.5", page_icon="⚽", layout="wide")

DEFAULT_MIN_EDGE = 4.0
DEFAULT_XG_THRESHOLD = 2.65
DEFAULT_MIN_PROB = 51.0
MAX_MATCHES = 10


@dataclass
class MatchInput:
    home_team: str
    away_team: str
    odd_home: Optional[float]
    odd_draw: Optional[float]
    odd_away: Optional[float]
    odd_over_25: Optional[float]
    odd_under_25: Optional[float]
    home_scores: List[Tuple[int, int]]
    away_scores: List[Tuple[int, int]]


def parse_scores_text(text: str) -> List[Tuple[int, int]]:
    matches = re.findall(r"\b(\d{1,2})\s*[-–:]\s*(\d{1,2})\b", text or "")
    return [(int(h), int(a)) for h, a in matches]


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


def min_odd_for_target_edge(
    prob_model_pct: float,
    other_odd: float,
    min_edge_pct: float,
) -> float:
    target_fair_prob = (prob_model_pct - min_edge_pct) / 100.0
    if target_fair_prob <= 0.01 or target_fair_prob >= 0.99:
        return 99.0
    imp_other = 1.0 / max(1.01, other_odd)
    required_imp_target = (target_fair_prob * imp_other) / (1.0 - target_fair_prob)
    if required_imp_target <= 0.005:
        return 99.0
    return round(1.0 / required_imp_target, 2)


def build_no_bet_guidance(
    xg_total: float,
    xg_threshold: float,
    min_edge: float,
    min_prob: float,
    prob_over_pct: float,
    prob_under_pct: float,
    edge_over: float,
    edge_under: float,
    odd_over: float,
    odd_under: float,
) -> Tuple[str, str]:
    fav_is_over = prob_over_pct >= prob_under_pct
    market_label = "+2.5 goles" if fav_is_over else "-2.5 goles"
    prob_fav = prob_over_pct if fav_is_over else prob_under_pct
    edge_fav = edge_over if fav_is_over else edge_under
    current_odd = odd_over if fav_is_over else odd_under
    other_odd = odd_under if fav_is_over else odd_over

    xg_side_ok = (xg_total >= xg_threshold) if fav_is_over else (xg_total < xg_threshold)
    prob_ok = prob_fav >= min_prob
    req_odd = min_odd_for_target_edge(prob_fav, other_odd, min_edge)

    if not xg_side_ok and not prob_ok:
        short_txt = "NO APOSTAR (descartar)"
        detail_txt = (
            f"**No apostar ni esperar en directo para {market_label}:** el **xG total ({xg_total:.2f})** "
            f"no encaja con el lado de {market_label} (límite `{xg_threshold:.2f}`) y la probabilidad del modelo "
            f"(**{prob_fav:.1f}%**) está por debajo del mínimo (**{min_prob:.1f}%**). Esperar a que empiece no corrige "
            f"un partido que no cumple los filtros base del modelo."
        )
        return short_txt, detail_txt

    if not xg_side_ok:
        short_txt = f"NO APOSTAR ({market_label} fuera de xG)"
        detail_txt = (
            f"**No entres prepartido en {market_label}:** aunque la probabilidad es **{prob_fav:.1f}%**, el **xG total "
            f"({xg_total:.2f})** queda fuera del rango de {market_label} frente al límite de `{xg_threshold:.2f}`. "
            f"Solo tendría sentido replantearlo en directo si el ritmo del partido y la cuota cambian a favor, "
            f"pero por sistema prepartido es **NO APOSTAR**."
        )
        return short_txt, detail_txt

    if not prob_ok:
        short_txt = f"NO APOSTAR (prob. < {min_prob:.1f}%)"
        detail_txt = (
            f"**No apostar:** {market_label} tiene una probabilidad del modelo de **{prob_fav:.1f}%**, por debajo "
            f"del mínimo exigido (**{min_prob:.1f}%**). No fuerces entrada esperando cuota: busca otro partido con "
            f"mayor probabilidad clara en el modelo."
        )
        return short_txt, detail_txt

    if req_odd < 99.0:
        short_txt = f"Esperar {market_label} >= {req_odd:.2f}"
        if fav_is_over:
            detail_txt = (
                f"**NO APOSTAR a {current_odd:.2f}** (ventaja actual **{edge_fav:+.1f}%** < `{min_edge:.1f}%`). "
                f"**A qué cuota entrar:** busca **+2.5 goles a partir de {req_odd:.2f}** (o superior). "
                f"**¿Esperar a que empiece?** **Sí, si ves valor en directo:** si el partido empieza y pasan unos minutos "
                f"sin goles (0-0), la cuota del **+2.5 goles** suele subir y puede alcanzar **{req_odd:.2f}+**; si marcan "
                f"rápido y la cuota baja, **se descarta**."
            )
        else:
            detail_txt = (
                f"**NO APOSTAR a {current_odd:.2f}** (ventaja actual **{edge_fav:+.1f}%** < `{min_edge:.1f}%`). "
                f"**A qué cuota entrar:** busca **-2.5 goles a partir de {req_odd:.2f}** (o superior). "
                f"**¿Esperar a que empiece?** **Solo si el partido arranca con ritmo alto/ocasiones o gol temprano** "
                f"que haga subir la cuota del **-2.5 goles** hasta **{req_odd:.2f}+**; si se juega cerrado y la cuota baja, "
                f"**no se entra**."
            )
    else:
        short_txt = "NO APOSTAR (cuota inalcanzable)"
        detail_txt = (
            f"**NO APOSTAR a {current_odd:.2f}** (ventaja **{edge_fav:+.1f}%** < `{min_edge:.1f}%`). "
            f"Con la cuota actual y la probabilidad del modelo (**{prob_fav:.1f}%**), alcanzar `{min_edge:.1f}%` "
            f"de ventaja real exige una cuota muy alta; mejor pasar de este partido."
        )

    return short_txt, detail_txt


def evaluate_match(
    m: MatchInput,
    min_edge: float = DEFAULT_MIN_EDGE,
    xg_threshold: float = DEFAULT_XG_THRESHOLD,
    min_prob: float = DEFAULT_MIN_PROB,
    max_goals: int = 7,
) -> dict:
    odd_home = float(m.odd_home)
    odd_draw = float(m.odd_draw)
    odd_away = float(m.odd_away)
    odd_over = float(m.odd_over_25)
    odd_under = float(m.odd_under_25)

    xg_h, xg_a, h_gf, h_ga, a_gf, a_ga, h_ov, a_ov = estimate_xg(
        m.home_scores, m.away_scores, odd_home, odd_away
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

    imp_over = 1.0 / max(1.01, odd_over)
    imp_under = 1.0 / max(1.01, odd_under)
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
        decision = f"APOSTAR +2.5 goles @ {odd_over:.2f}"
        forecast = "+2.5 goles (mín. 3 goles)"
        short_decision = f"✅ +2.5 goles @ {odd_over:.2f}"
        guidance_detail = (
            f"**Entrada válida ahora mismo en +2.5 goles @ {odd_over:.2f}** "
            f"(ventaja real **{edge_over:+.1f}%** >= `{min_edge:.1f}%`, xG **{xg_total:.2f}** >= `{xg_threshold:.2f}`, "
            f"prob. **{prob_over_pct:.1f}%** >= `{min_prob:.1f}%`). No necesitas esperar a que empiece "
            f"si ya te gusta la cuota; solo esperarías si quieres cazar una subida puntual en el arranque."
        )
    elif under_ok:
        decision = f"APOSTAR -2.5 goles @ {odd_under:.2f}"
        forecast = "-2.5 goles (máx. 2 goles)"
        short_decision = f"✅ -2.5 goles @ {odd_under:.2f}"
        guidance_detail = (
            f"**Entrada válida ahora mismo en -2.5 goles @ {odd_under:.2f}** "
            f"(ventaja real **{edge_under:+.1f}%** >= `{min_edge:.1f}%`, xG **{xg_total:.2f}** < `{xg_threshold:.2f}`, "
            f"prob. **{prob_under_pct:.1f}%** >= `{min_prob:.1f}%`). Cumple los filtros prepartido con tu cuota actual."
        )
    else:
        decision = "NO APOSTAR / FILTRO"
        forecast = "+2.5 goles" if prob_over_pct >= prob_under_pct else "-2.5 goles"
        short_decision, guidance_detail = build_no_bet_guidance(
            xg_total=xg_total,
            xg_threshold=xg_threshold,
            min_edge=min_edge,
            min_prob=min_prob,
            prob_over_pct=prob_over_pct,
            prob_under_pct=prob_under_pct,
            edge_over=edge_over,
            edge_under=edge_under,
            odd_over=odd_over,
            odd_under=odd_under,
        )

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
        "cuotas_1x2": f"{odd_home:.2f} / {odd_draw:.2f} / {odd_away:.2f}",
        "xg_total": round(xg_total, 2),
        "xg_home": round(xg_h, 2),
        "xg_away": round(xg_a, 2),
        "pronostico": forecast,
        "decision_corta": short_decision,
        "decision": decision,
        "guidance_detail": guidance_detail,
        "prob_over_25": prob_over_pct,
        "prob_under_25": prob_under_pct * 100.0 if False else prob_under_25 * 100.0,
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
        "odd_over_25": odd_over,
        "odd_under_25": odd_under,
        "odd_draw": odd_draw,
    }


def init_match_inputs() -> None:
    for idx in range(MAX_MATCHES):
        st.session_state.setdefault(f"h_team_{idx}", "")
        st.session_state.setdefault(f"a_team_{idx}", "")
        st.session_state.setdefault(f"o1_{idx}", None)
        st.session_state.setdefault(f"ox_{idx}", None)
        st.session_state.setdefault(f"o2_{idx}", None)
        st.session_state.setdefault(f"ov_{idx}", None)
        st.session_state.setdefault(f"un_{idx}", None)
        st.session_state.setdefault(f"m_h_{idx}", "")
        st.session_state.setdefault(f"m_a_{idx}", "")


def clear_all_entered_data() -> None:
    for idx in range(MAX_MATCHES):
        st.session_state[f"h_team_{idx}"] = ""
        st.session_state[f"a_team_{idx}"] = ""
        st.session_state[f"o1_{idx}"] = None
        st.session_state[f"ox_{idx}"] = None
        st.session_state[f"o2_{idx}"] = None
        st.session_state[f"ov_{idx}"] = None
        st.session_state[f"un_{idx}"] = None
        st.session_state[f"m_h_{idx}"] = ""
        st.session_state[f"m_a_{idx}"] = ""
    st.session_state["results"] = []
    st.session_state["last_inputs"] = []


st.title("⚽ Detector +2.5 / -2.5 (Manual)")

if "results" not in st.session_state:
    st.session_state["results"] = []
if "last_inputs" not in st.session_state:
    st.session_state["last_inputs"] = []

st.session_state.setdefault("flt_min_edge", DEFAULT_MIN_EDGE)
st.session_state.setdefault("flt_xg_threshold", DEFAULT_XG_THRESHOLD)
st.session_state.setdefault("flt_min_prob", DEFAULT_MIN_PROB)
init_match_inputs()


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


num_matches = st.number_input(
    "Número de partidos a analizar", min_value=1, max_value=MAX_MATCHES, value=1, step=1
)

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
        home_team = c1.text_input("Equipo local", placeholder="Ej. CE Santanyí", key=f"h_team_{idx}")
        away_team = c2.text_input("Equipo visitante", placeholder="Ej. CE Andratx", key=f"a_team_{idx}")

        q1, q2, q3, q4, q5 = st.columns(5)
        odd_home = q1.number_input("Cuota 1", min_value=1.01, step=0.05, key=f"o1_{idx}")
        odd_draw = q2.number_input("Cuota X", min_value=1.01, step=0.05, key=f"ox_{idx}")
        odd_away = q3.number_input("Cuota 2", min_value=1.01, step=0.05, key=f"o2_{idx}")
        odd_over = q4.number_input("Cuota +2.5", min_value=1.01, step=0.02, key=f"ov_{idx}")
        odd_under = q5.number_input("Cuota -2.5", min_value=1.01, step=0.02, key=f"un_{idx}")

        m1, m2 = st.columns(2)
        txt_h = m1.text_input(
            "Marcadores local (hasta 10, ej. 2-0, 1-1...)",
            placeholder="Ej. 2-0, 1-0, 3-1, 1-1, 2-1, 1-2",
            key=f"m_h_{idx}",
        )
        txt_a = m2.text_input(
            "Marcadores visitante (hasta 10, ej. 1-2, 0-3...)",
            placeholder="Ej. 2-5, 4-2, 2-3, 1-1, 1-0, 0-1",
            key=f"m_a_{idx}",
        )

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
            )
        )

col_btn1, col_btn2, col_btn3 = st.columns([1.4, 1.2, 2.4])
if col_btn1.button("Calcular todos los partidos", type="primary"):
    missing_odds = [
        idx + 1
        for idx, m in enumerate(inputs)
        if None in (m.odd_home, m.odd_draw, m.odd_away, m.odd_over_25, m.odd_under_25)
    ]
    if missing_odds:
        st.error(
            f"⚠️ Faltan cuotas por rellenar en el/los partido(s): {', '.join(map(str, missing_odds))}."
        )
    else:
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

if col_btn2.button("Borrar datos introducidos", on_click=clear_all_entered_data):
    pass

if col_btn3.button("Limpiar resultados"):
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
                "Decisión / Cuota": r["decision_corta"],
                "Top 3 Exactos": top3_str,
            }
        )
    st.dataframe(pd.DataFrame(summary_rows), use_container_width=True, hide_index=True)

    for i, r in enumerate(results, start=1):
        with st.expander(f"Partido {i}: {r['partido']} — {r['decision']} (xG {r['xg_total']:.2f})", expanded=(i == 1)):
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

            scores_str = ", ".join(f"{a}-{b}" for a, b in (r["home_scores"] + r["away_scores"]))
            st.caption(
                f"Marcadores ({r['home_count']} local + {r['away_count']} visitante): {scores_str} · "
                f"Local GF/GC {r['h_gf']:.2f}/{r['h_ga']:.2f} ({r['h_ov']:.0f}% +2.5) · "
                f"Visitante GF/GC {r['a_gf']:.2f}/{r['a_ga']:.2f} ({r['a_ov']:.0f}% +2.5)"
            )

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

            if r["decision"].startswith("NO APOSTAR"):
                st.warning(f"📌 **Aclaración de cuota y espera:** {r['guidance_detail']}")
            else:
                st.success(f"📌 **Aclaración de entrada:** {r['guidance_detail']}")
