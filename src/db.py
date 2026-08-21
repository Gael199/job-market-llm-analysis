"""
Helpers de connexion et de requêtage PostgreSQL.
Utilise SQLAlchemy pour la connexion et psycopg2 en sous-couche.
"""
from contextlib import contextmanager

import pandas as pd
from sqlalchemy import create_engine, text

from src.config import DATABASE_URL

_engine = None


def get_engine():
    """Retourne un engine SQLAlchemy (singleton)."""
    global _engine
    if _engine is None:
        _engine = create_engine(DATABASE_URL, pool_pre_ping=True)
    return _engine


@contextmanager
def get_connection():
    """Context manager pour obtenir une connexion brute."""
    engine = get_engine()
    conn = engine.connect()
    try:
        yield conn
    finally:
        conn.close()


def run_query(sql: str, params: dict | None = None) -> pd.DataFrame:
    """Exécute une requête SELECT et retourne un DataFrame pandas."""
    with get_engine().connect() as conn:
        result = conn.execute(text(sql), params or {})
        rows = result.fetchall()
        columns = result.keys()
    return pd.DataFrame(rows, columns=columns)


def execute(sql: str, params: dict | None = None) -> None:
    """Exécute une requête d'écriture (INSERT/UPDATE/DELETE) avec commit."""
    with get_engine().begin() as conn:
        conn.execute(text(sql), params or {})


def upsert_entreprise(nom: str, secteur: str | None = None, taille: str | None = None) -> int:
    """Insère une entreprise si elle n'existe pas, retourne son id."""
    sql = """
        INSERT INTO entreprises (nom, secteur, taille)
        VALUES (:nom, :secteur, :taille)
        ON CONFLICT (nom) DO UPDATE SET nom = EXCLUDED.nom
        RETURNING id;
    """
    with get_engine().begin() as conn:
        result = conn.execute(text(sql), {"nom": nom, "secteur": secteur, "taille": taille})
        return result.scalar()


def insert_offre(offre: dict) -> int | None:
    """
    Insère une offre d'emploi. Retourne l'id inséré, ou None si l'offre
    existait déjà (grâce à la contrainte UNIQUE sur source_id).
    """
    sql = """
        INSERT INTO offres (
            source_id, source, titre, entreprise_id, description,
            ville, code_postal, region, type_contrat, seniorite,
            salaire_min, salaire_max, date_publication, url
        ) VALUES (
            :source_id, :source, :titre, :entreprise_id, :description,
            :ville, :code_postal, :region, :type_contrat, :seniorite,
            :salaire_min, :salaire_max, :date_publication, :url
        )
        ON CONFLICT (source_id) DO NOTHING
        RETURNING id;
    """
    with get_engine().begin() as conn:
        result = conn.execute(text(sql), offre)
        row = result.fetchone()
        return row[0] if row else None


def get_offres_non_traitees(limit: int = 100) -> pd.DataFrame:
    """Récupère les offres qui n'ont pas encore été traitées par le LLM."""
    sql = """
        SELECT id, titre, description
        FROM offres
        WHERE llm_traite = FALSE
        ORDER BY id
        LIMIT :limit;
    """
    return run_query(sql, {"limit": limit})


def save_extraction_llm(offre_id: int, competences: list[dict], metadata: dict) -> None:
    """
    Sauvegarde le résultat d'une extraction LLM :
    - insère les compétences détectées
    - insère les métadonnées (séniorité, résumé, stack)
    - marque l'offre comme traitée
    """
    with get_engine().begin() as conn:
        for c in competences:
            conn.execute(
                text(
                    """
                    INSERT INTO competences_extraites (offre_id, competence, categorie, niveau_confiance)
                    VALUES (:offre_id, :competence, :categorie, :niveau_confiance)
                    """
                ),
                {
                    "offre_id": offre_id,
                    "competence": c.get("nom"),
                    "categorie": c.get("categorie"),
                    "niveau_confiance": c.get("confiance", 1.0),
                },
            )

        conn.execute(
            text(
                """
                INSERT INTO offres_metadata_llm (
                    offre_id, seniorite_normalisee, annees_experience_min,
                    stack_principale, resume_llm
                ) VALUES (
                    :offre_id, :seniorite, :annees_exp, :stack, :resume
                )
                ON CONFLICT (offre_id) DO UPDATE SET
                    seniorite_normalisee = EXCLUDED.seniorite_normalisee,
                    annees_experience_min = EXCLUDED.annees_experience_min,
                    stack_principale = EXCLUDED.stack_principale,
                    resume_llm = EXCLUDED.resume_llm
                """
            ),
            {
                "offre_id": offre_id,
                "seniorite": metadata.get("seniorite"),
                "annees_exp": metadata.get("annees_experience_min"),
                "stack": metadata.get("stack_principale"),
                "resume": metadata.get("resume"),
            },
        )

        conn.execute(
            text("UPDATE offres SET llm_traite = TRUE WHERE id = :id"),
            {"id": offre_id},
        )


def save_embedding(offre_id: int, embedding: list[float]) -> None:
    """Sauvegarde l'embedding d'une offre (nécessite pgvector)."""
    with get_engine().begin() as conn:
        conn.execute(
            text("UPDATE offres SET embedding = :embedding WHERE id = :id"),
            {"id": offre_id, "embedding": str(embedding)},
        )
