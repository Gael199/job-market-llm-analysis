"""
Compare un CV (fichier texte) au marché de l'emploi analysé, pour :
1. Trouver les offres les plus proches sémantiquement du profil (via pgvector).
2. Identifier, parmi les compétences les plus demandées sur le marché,
   celles qui sont absentes du CV ("gap analysis").
3. Générer une synthèse en langage naturel via le LLM local.

Usage :
    python src/matching.py --cv mon_cv.txt --top-n 10
"""
import argparse
from pathlib import Path

import ollama

from src.config import OLLAMA_MODEL, OLLAMA_EMBED_MODEL, OLLAMA_HOST
from src.db import run_query, get_engine
from sqlalchemy import text

client = ollama.Client(host=OLLAMA_HOST)


def compute_embedding(texte: str) -> list[float]:
    response = client.embeddings(model=OLLAMA_EMBED_MODEL, prompt=texte[:8000])
    return response["embedding"]


def find_offres_similaires(cv_embedding: list[float], top_n: int = 10):
    """Recherche des offres les plus proches sémantiquement du CV (cosine distance via pgvector)."""
    sql = """
        SELECT id, titre, ville, url,
               1 - (embedding <=> :cv_embedding) AS similarite
        FROM offres
        WHERE embedding IS NOT NULL
        ORDER BY embedding <=> :cv_embedding
        LIMIT :top_n;
    """
    with get_engine().connect() as conn:
        result = conn.execute(text(sql), {"cv_embedding": str(cv_embedding), "top_n": top_n})
        rows = result.fetchall()
        columns = result.keys()
    import pandas as pd
    return pd.DataFrame(rows, columns=columns)


def extract_competences_cv(cv_text: str) -> list[str]:
    """Demande au LLM d'extraire la liste des compétences techniques présentes dans le CV."""
    prompt = f"""
Voici un CV :

{cv_text[:6000]}

Liste uniquement, sous forme de tableau JSON de chaînes de caractères,
les compétences techniques (langages, outils, frameworks, cloud) mentionnées
dans ce CV. Exemple de format attendu : ["Python", "SQL", "Docker"]
Réponds uniquement avec le JSON, rien d'autre.
"""
    response = client.generate(model=OLLAMA_MODEL, prompt=prompt, options={"temperature": 0.1})
    import json
    import re

    match = re.search(r"\[.*\]", response["response"], re.DOTALL)
    if not match:
        return []
    try:
        return [c.strip().lower() for c in json.loads(match.group(0))]
    except json.JSONDecodeError:
        return []


def gap_analysis(cv_competences: list[str], top_n: int = 15):
    """Compare les compétences du CV aux compétences les plus demandées du marché."""
    df_marche = run_query(
        "SELECT competence, nb_offres, pct_offres FROM v_top_competences ORDER BY nb_offres DESC LIMIT :n",
        {"n": top_n * 3},
    )
    df_marche["competence_lower"] = df_marche["competence"].str.lower()

    manquantes = df_marche[~df_marche["competence_lower"].isin(cv_competences)]
    return manquantes.head(top_n)[["competence", "nb_offres", "pct_offres"]]


def generate_synthese(offres_similaires, competences_manquantes) -> str:
    """Génère un court rapport en langage naturel avec le LLM local."""
    prompt = f"""
Tu es un conseiller carrière en Data Science. Voici deux éléments d'analyse :

1. Les {len(offres_similaires)} offres d'emploi les plus proches du profil du candidat.
2. Les compétences les plus demandées sur le marché mais absentes du CV du candidat :
{competences_manquantes.to_string(index=False)}

Rédige une synthèse courte (5-6 phrases maximum) et actionnable en français, qui :
- commente la cohérence globale du profil avec le marché,
- recommande les 3 compétences prioritaires à développer,
- reste factuel et bienveillant, sans blabla superflu.
"""
    response = client.generate(model=OLLAMA_MODEL, prompt=prompt, options={"temperature": 0.4})
    return response["response"].strip()


def run(cv_path: str, top_n: int) -> None:
    cv_text = Path(cv_path).read_text(encoding="utf-8")

    print("1/4 — Extraction des compétences du CV via le LLM local...")
    cv_competences = extract_competences_cv(cv_text)
    print(f"   → Compétences détectées : {', '.join(cv_competences) if cv_competences else 'aucune'}")

    print("2/4 — Calcul de l'embedding du CV...")
    cv_embedding = compute_embedding(cv_text)

    print("3/4 — Recherche des offres les plus proches sémantiquement...")
    offres_similaires = find_offres_similaires(cv_embedding, top_n)

    print("4/4 — Gap analysis vs marché...")
    competences_manquantes = gap_analysis(cv_competences)

    print("\n=== OFFRES LES PLUS PROCHES DU PROFIL ===")
    print(offres_similaires.to_string(index=False))

    print("\n=== COMPÉTENCES DEMANDÉES SUR LE MARCHÉ MAIS ABSENTES DU CV ===")
    print(competences_manquantes.to_string(index=False))

    print("\n=== SYNTHÈSE GÉNÉRÉE PAR LE LLM LOCAL ===")
    synthese = generate_synthese(offres_similaires, competences_manquantes)
    print(synthese)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Gap analysis CV vs marché de l'emploi")
    parser.add_argument("--cv", type=str, required=True, help="Chemin vers le fichier texte du CV")
    parser.add_argument("--top-n", type=int, default=10, help="Nombre d'offres similaires à afficher")
    args = parser.parse_args()

    run(args.cv, args.top_n)
