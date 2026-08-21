"""
Collecte des offres d'emploi via l'API officielle France Travail (ex Pôle Emploi).
API gratuite et légale : https://francetravail.io

Usage :
    python src/scraper_france_travail.py --query "data scientist" --max-results 5000
"""
import argparse
import time

import requests
from tqdm import tqdm

from src.config import (
    FRANCE_TRAVAIL_CLIENT_ID,
    FRANCE_TRAVAIL_CLIENT_SECRET,
    FRANCE_TRAVAIL_TOKEN_URL,
    FRANCE_TRAVAIL_API_URL,
)
from src.db import insert_offre, upsert_entreprise

PAGE_SIZE = 150  # max autorisé par l'API par requête


def get_access_token() -> str:
    """Authentification OAuth2 (client credentials) auprès de France Travail."""
    payload = {
        "grant_type": "client_credentials",
        "client_id": FRANCE_TRAVAIL_CLIENT_ID,
        "client_secret": FRANCE_TRAVAIL_CLIENT_SECRET,
        "scope": "api_offresdemploiv2 o2dsoffre",
    }
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    resp = requests.post(FRANCE_TRAVAIL_TOKEN_URL, data=payload, headers=headers, timeout=30)
    resp.raise_for_status()
    return resp.json()["access_token"]


def fetch_offres(token: str, query: str, start: int, end: int) -> dict:
    """Récupère une page d'offres (pagination par intervalle range)."""
    headers = {"Authorization": f"Bearer {token}"}
    params = {
        "motsCles": query,
        "range": f"{start}-{end}",
        "sort": "1",  # tri par date de publication décroissante
    }
    resp = requests.get(FRANCE_TRAVAIL_API_URL, headers=headers, params=params, timeout=30)
    if resp.status_code not in (200, 206):
        resp.raise_for_status()
    return resp.json()


def parse_offre(raw: dict) -> dict:
    """Transforme une offre brute de l'API en dict prêt pour insertion en base."""
    entreprise_nom = (raw.get("entreprise") or {}).get("nom") or "Entreprise non renseignée"
    entreprise_id = upsert_entreprise(entreprise_nom)

    lieu = raw.get("lieuTravail") or {}
    salaire_libelle = (raw.get("salaire") or {}).get("libelle", "")
    salaire_min, salaire_max = parse_salaire(salaire_libelle)

    return {
        "source_id": raw.get("id"),
        "source": "france_travail",
        "titre": raw.get("intitule", ""),
        "entreprise_id": entreprise_id,
        "description": raw.get("description", ""),
        "ville": lieu.get("libelle"),
        "code_postal": lieu.get("codePostal"),
        "region": None,  # à enrichir éventuellement via un référentiel code postal -> région
        "type_contrat": raw.get("typeContratLibelle"),
        "seniorite": raw.get("experienceLibelle"),
        "salaire_min": salaire_min,
        "salaire_max": salaire_max,
        "date_publication": (raw.get("dateCreation") or "")[:10] or None,
        "url": (raw.get("origineOffre") or {}).get("urlOrigine"),
    }


def parse_salaire(libelle: str) -> tuple[float | None, float | None]:
    """Extraction naïve d'une fourchette de salaire depuis un libellé texte."""
    import re

    nums = re.findall(r"(\d{2,3}[.,]?\d{3}|\d{2,3})", libelle.replace(" ", ""))
    nums = [float(n.replace(",", ".").replace(".", "")) for n in nums if n]
    if not nums:
        return None, None
    if len(nums) == 1:
        return nums[0], nums[0]
    return min(nums), max(nums)


def run(query: str, max_results: int) -> None:
    print(f"Authentification auprès de France Travail...")
    token = get_access_token()

    nb_inserted = 0
    start = 0
    pbar = tqdm(total=max_results, desc="Collecte des offres")

    while start < max_results:
        end = min(start + PAGE_SIZE - 1, max_results - 1)
        data = fetch_offres(token, query, start, end)
        offres_brutes = data.get("resultats", [])

        if not offres_brutes:
            print("Plus aucune offre disponible, arrêt de la collecte.")
            break

        for raw in offres_brutes:
            offre = parse_offre(raw)
            inserted_id = insert_offre(offre)
            if inserted_id:
                nb_inserted += 1

        pbar.update(len(offres_brutes))
        start += PAGE_SIZE
        time.sleep(0.3)  # respect du rate-limit de l'API

    pbar.close()
    print(f"Terminé. {nb_inserted} nouvelles offres insérées en base.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Collecte d'offres d'emploi via France Travail")
    parser.add_argument("--query", type=str, default="data scientist", help="Mots-clés de recherche")
    parser.add_argument("--max-results", type=int, default=1000, help="Nombre maximal d'offres à collecter")
    args = parser.parse_args()

    run(args.query, args.max_results)
