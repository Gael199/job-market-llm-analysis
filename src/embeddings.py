"""
Génère les embeddings sémantiques des descriptions d'offres via Ollama
(modèle nomic-embed-text), et les stocke dans PostgreSQL (colonne pgvector).

Ces embeddings permettent :
- la recherche sémantique ("offres qui ressemblent à mon profil")
- le clustering des offres pour révéler des familles de métiers cachées
- le calcul de similarité entre un CV et les offres (voir matching.py)

Usage :
    python src/embeddings.py --batch-size 100
"""
import argparse

import ollama
from tqdm import tqdm

from src.config import OLLAMA_EMBED_MODEL, OLLAMA_HOST
from src.db import run_query, save_embedding

client = ollama.Client(host=OLLAMA_HOST)


def get_offres_sans_embedding(limit: int = 100):
    sql = """
        SELECT id, titre, description
        FROM offres
        WHERE embedding IS NULL
        ORDER BY id
        LIMIT :limit;
    """
    return run_query(sql, {"limit": limit})


def compute_embedding(text: str) -> list[float]:
    """Calcule l'embedding d'un texte via Ollama."""
    response = client.embeddings(model=OLLAMA_EMBED_MODEL, prompt=text[:8000])
    return response["embedding"]


def process_batch(batch_size: int = 100) -> int:
    offres = get_offres_sans_embedding(limit=batch_size)
    if offres.empty:
        return 0

    for _, offre in tqdm(offres.iterrows(), total=len(offres), desc="Génération embeddings"):
        texte_complet = f"{offre['titre']}\n\n{offre['description']}"
        embedding = compute_embedding(texte_complet)
        save_embedding(offre["id"], embedding)

    return len(offres)


def run(batch_size: int, max_batches: int) -> None:
    total = 0
    for i in range(max_batches):
        nb = process_batch(batch_size)
        if nb == 0:
            print("Toutes les offres ont déjà un embedding.")
            break
        total += nb
        print(f"Batch {i + 1} : {nb} embeddings générés (total : {total}).")

    print(f"Terminé. {total} embeddings générés avec {OLLAMA_EMBED_MODEL}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Génération des embeddings des offres")
    parser.add_argument("--batch-size", type=int, default=100)
    parser.add_argument("--max-batches", type=int, default=1000)
    args = parser.parse_args()

    run(args.batch_size, args.max_batches)
