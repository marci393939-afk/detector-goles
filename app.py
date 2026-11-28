st.subheader("Cuotas Winamax (1 / X / 2)")

col_q1, col_q2 = st.columns([2, 1])
with col_q1:
    raw_odds_input = st.text_input(
        "Pegar las 3 cuotas de golpe",
        key="winamax_raw_odds",
        placeholder="Ej. 1.78 2.02 3.25  o  1,78 / 2,02 / 3,25",
    )
with col_q2:
    st.caption("Acepta espacios, comas, `/` o `;`")

parsed_odds, odds_err = parse_winamax_odds(raw_odds_input)

if odds_err:
    st.warning(odds_err)
elif parsed_odds:
    q1, qx, q2 = parsed_odds
    c1, c2, c3 = st.columns(3)
    c1.metric("Cuota 1 (Local)", f"{q1:.2f}")
    c2.metric("Cuota X (Empate)", f"{qx:.2f}")
    c3.metric("Cuota 2 (Visitante)", f"{q2:.2f}")

    # Si ya tienes probabilidades de tu modelo (0 a 1), pásalas aquí:
    # ejemplo: model_probs = (0.55, 0.25, 0.20)
    ev_table = evaluate_odds_ev(parsed_odds, model_probs=None)
    st.dataframe(ev_table, use_container_width=True, hide_index=True)
