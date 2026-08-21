"""
Extraction structurée des compétences et métadonnées à partir des descriptions
d'offres, via un LLM local servi par Ollama (aucune donnée envoyée en externe).

Usage :
    python src/extract_llm.py --batch-size 50
"""
import argparse
import json
import re
import time
from pathlib import Path

import ollama
from tqdm import tqdm

from src.config import OLLAMA_MODEL, OLLAMA_HOST
from src.db import get_offres_non_traitees, save_extraction_llm

PROMPT_TEMPLATE = Path("prompts/extraction_prompt.txt").read_text(encoding="utf-8")

client = ollama.Client(host=OLLAMA_HOST)


def extract_json(raw_text: str) -> dict | None:
    """
    Extrait le premier bloc JSON valide trouvé dans la réponse du LLM.
    Les LLMs ajoutent parfois du texte ou des balises ```json malgré la consigne.
    """
    match = re.search(r"\{.*\}", raw_text, re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None


def call_llm(titre: str, description: str, max_retries: int = 2) -> dict | None:
    """Appelle Ollama avec le prompt d'extraction et parse la réponse JSON."""
    prompt = PROMPT_TEMPLATE.format(titre=titre, description=description[:2500])

    for attempt in range(max_retries + 1):
        response = client.generate(
            model=OLLAMA_MODEL,
            prompt=prompt,
            options={
                "temperature": 0.1,  # peu de créativité : on veut de l'extraction fiable
                "num_predict": 400,   # plafonne la longueur de réponse -> accélère la génération
                "num_ctx": 2048,      # réduit la fenêtre de contexte -> accélère sur CPU
            },
        )
        parsed = extract_json(response["response"])
        if parsed is not None:
            return parsed
        time.sleep(1)  # petite pause avant retry

    return None


def process_batch(batch_size: int = 50) -> int:
    """Traite un lot d'offres non encore analysées par le LLM."""
    offres = get_offres_non_traitees(limit=batch_size)

    if offres.empty:
        return 0

    nb_traitees = 0
    for _, offre in tqdm(offres.iterrows(), total=len(offres), desc="Extraction LLM"):
        result = call_llm(offre["titre"], offre["description"])

        if result is None:
            print(f"⚠️  Échec de parsing JSON pour l'offre {offre['id']}, ignorée.")
            continue

        competences = result.get("competences", [])
        metadata = {
            "seniorite": result.get("seniorite"),
            "annees_experience_min": result.get("annees_experience_min"),
            "stack_principale": result.get("stack_principale"),
            "resume": result.get("resume"),
        }

        save_extraction_llm(offre["id"], competences, metadata)
        nb_traitees += 1

    return nb_traitees


def run(batch_size: int, max_batches: int) -> None:
    total = 0
    for i in range(max_batches):
        nb = process_batch(batch_size)
        if nb == 0:
            print("Plus aucune offre à traiter.")
            break
        total += nb
        print(f"Batch {i + 1} : {nb} offres traitées (total : {total}).")

    print(f"Extraction terminée. {total} offres analysées par le LLM local ({OLLAMA_MODEL}).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Extraction LLM des compétences depuis les offres")
    parser.add_argument("--batch-size", type=int, default=50, help="Nombre d'offres par batch")
    parser.add_argument("--max-batches", type=int, default=1000, help="Nombre maximal de batchs à traiter")
    args = parser.parse_args()

    run(args.batch_size, args.max_batches)