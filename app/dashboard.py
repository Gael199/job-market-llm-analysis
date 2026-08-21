"""
Dashboard Streamlit pour explorer les résultats de l'analyse du marché
de l'emploi Data Science.

Usage :
    streamlit run app/dashboard.py
"""
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))

import plotly.express as px
import streamlit as st

from src.db import run_query

st.set_page_config(page_title="Job Market LLM Analysis", layout="wide", page_icon="📊")

st.title("📊 Analyse du marché de l'emploi Data Science")
st.caption("Pipeline PostgreSQL + LLM local (Ollama) — analyse d'offres réelles collectées automatiquement.")

# --- KPIs globaux ---
kpi = run_query("""
    SELECT
        COUNT(*) AS nb_offres,
        COUNT(*) FILTER (WHERE llm_traite) AS nb_traitees,
        ROUND(AVG((salaire_min + salaire_max) / 2.0)) AS salaire_moyen
    FROM offres
""")

col1, col2, col3 = st.columns(3)
col1.metric("Offres collectées", int(kpi["nb_offres"][0] or 0))
col2.metric("Offres analysées par le LLM", int(kpi["nb_traitees"][0] or 0))
col3.metric("Salaire moyen estimé", f"{int(kpi['salaire_moyen'][0] or 0):,} €".replace(",", " "))

st.divider()

# --- Top compétences ---
st.subheader("🏆 Compétences les plus demandées")
top_competences = run_query("SELECT * FROM v_top_competences LIMIT 20")

if not top_competences.empty:
    fig = px.bar(
        top_competences.sort_values("nb_offres"),
        x="nb_offres",
        y="competence",
        color="categorie",
        orientation="h",
        title="Top 20 des compétences citées dans les offres",
    )
    st.plotly_chart(fig, use_container_width=True)
else:
    st.info("Aucune donnée pour l'instant — lance le pipeline d'extraction LLM.")

st.divider()

# --- Salaire par compétence ---
st.subheader("💰 Salaire moyen estimé par compétence")
salaires = run_query("SELECT * FROM v_salaire_par_competence LIMIT 20")

if not salaires.empty:
    fig2 = px.bar(
        salaires.sort_values("salaire_moyen_estime"),
        x="salaire_moyen_estime",
        y="competence",
        orientation="h",
        title="Compétences associées aux salaires les plus élevés",
    )
    st.plotly_chart(fig2, use_container_width=True)
else:
    st.info("Pas assez de données de salaire pour cette vue.")

st.divider()

# --- Répartition géographique ---
st.subheader("🗺️ Répartition des offres")
regions = run_query("SELECT * FROM v_offres_par_region")

if not regions.empty:
    fig3 = px.pie(regions, names="region", values="nb_offres", title="Répartition des offres par région")
    st.plotly_chart(fig3, use_container_width=True)

st.divider()
st.caption("Toutes les extractions ont été réalisées avec un LLM tournant localement via Ollama — aucune donnée envoyée à une API externe.")
