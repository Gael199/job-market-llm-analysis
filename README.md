# 📊 Job Market LLM Analysis

**Analyse de milliers d'offres d'emploi Data Scientist grâce à un pipeline PostgreSQL + LLM local (Ollama), pour identifier les compétences réellement demandées sur le marché.**

Ce projet répond à une question très concrète : *plutôt que de lire des centaines d'offres à la main, peut-on construire un pipeline data qui les analyse automatiquement et me dise exactement quoi apprendre pour être compétitif ?*

---

## 🎯 Objectifs

1. Collecter automatiquement des offres d'emploi (API officielle France Travail).
2. Stocker les données dans un schéma **PostgreSQL** propre et normalisé.
3. Utiliser un **LLM local via Ollama** (aucune donnée envoyée à une API externe) pour :
   - extraire des informations structurées depuis du texte libre (compétences, séniorité, stack technique) ;
   - générer des embeddings sémantiques pour la recherche et le clustering ;
   - produire un rapport de synthèse en langage naturel.
4. Analyser les tendances dans **Jupyter Notebook** (compétences, salaires, clusters de métiers).
5. Comparer son propre profil (CV) aux offres pour identifier les compétences manquantes (*gap analysis*).
6. Visualiser les résultats dans un mini-dashboard **Streamlit**.

## 📊 Résultats de l'analyse

### Compétences les plus demandées

![Top 25 des compétences les plus citées](assets/newplot1.png)

### Compétences et salaires

![Salaire moyen estimé par compétence](assets/newplot2.png)

### Choix du nombre de clusters

![Score de silhouette](assets/newplot4.png)

### Clustering sémantique des offres

![Projection PCA des clusters](assets/newplot3.png)

## 🏗️ Architecture

```
France Travail API ──▶ scraper_france_travail.py ──▶ PostgreSQL (table offres)
                                                              │
                                                              ▼
                                            extract_llm.py (Ollama : extraction JSON)
                                                              │
                                                              ▼
                                     PostgreSQL (table competences_extraites)
                                                              │
                                                              ▼
                                   embeddings.py (Ollama : nomic-embed-text)
                                                              │
                                                              ▼
                                        PostgreSQL + pgvector (recherche sémantique)
                                                              │
                              ┌───────────────────────────────┼───────────────────────────┐
                              ▼                                ▼                           ▼
                    notebooks/01_analysis.ipynb      matching.py (gap analysis CV)   app/dashboard.py
```

## 🛠️ Stack technique

| Composant | Usage |
|---|---|
| **PostgreSQL** (+ pgvector) | Stockage relationnel + recherche vectorielle |
| **Ollama** (`llama3.1`, `nomic-embed-text`) | Extraction NLP structurée + embeddings, 100% local |
| **Jupyter Notebook** | Analyse exploratoire et storytelling |
| **Python** (pandas, SQLAlchemy, scikit-learn, plotly) | ETL, clustering, visualisation |
| **Streamlit** | Dashboard interactif (bonus) |

## 📁 Structure du projet

```
job-market-llm-analysis/
├── README.md
├── requirements.txt
├── .env.example
├── sql/
│   └── schema.sql              # Schéma PostgreSQL complet
├── src/
│   ├── config.py                # Config centralisée (.env)
│   ├── db.py                    # Connexion + helpers PostgreSQL
│   ├── scraper_france_travail.py  # Collecte des offres (API officielle)
│   ├── extract_llm.py           # Extraction structurée via Ollama
│   ├── embeddings.py            # Génération d'embeddings + pgvector
│   └── matching.py              # Gap analysis CV vs offres
├── prompts/
│   └── extraction_prompt.txt    # Prompt d'extraction utilisé par le LLM
├── notebooks/
│   └── 01_analysis.ipynb        # Analyse complète + visualisations
└── app/
    └── dashboard.py              # Dashboard Streamlit
```

## 🚀 Installation

### 1. Prérequis
- PostgreSQL 14+ (idéalement avec l'extension `pgvector`)
- [Ollama](https://ollama.com) installé localement
- Python 3.10+

### 2. Cloner et installer les dépendances

```bash
git clone <ton-repo>
cd job-market-llm-analysis
python -m venv venv
source venv/bin/activate   # Windows : venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Télécharger les modèles Ollama

```bash
ollama pull llama3.1          # extraction structurée + rapports
ollama pull nomic-embed-text  # embeddings pour la recherche sémantique
```

### 4. Configurer la base de données

```bash
createdb job_market
psql job_market -f sql/schema.sql
```

### 5. Configurer les variables d'environnement

```bash
cp .env.example .env
# éditer .env avec tes identifiants PostgreSQL et ta clé API France Travail
```

> 🔑 La clé API France Travail (gratuite) s'obtient sur https://francetravail.io après création d'un compte développeur.

### 6. Lancer le pipeline

```bash
# 1. Collecte des offres
python src/scraper_france_travail.py --query "data scientist" --max-results 5000

# 2. Extraction des compétences via LLM local
python src/extract_llm.py

# 3. Génération des embeddings
python src/embeddings.py

# 4. Ouvrir le notebook d'analyse
jupyter notebook notebooks/01_analysis.ipynb

# 5. (optionnel) Lancer le dashboard
streamlit run app/dashboard.py

# 6. (optionnel) Comparer ton CV aux offres
python src/matching.py --cv mon_cv.txt
```

## 📈 Résultats attendus

- Classement des compétences techniques les plus demandées (par séniorité, région, secteur).
- Corrélation entre stack technique citée et salaire proposé.
- Clusters sémantiques d'offres révélant des "familles de métiers" cachées derrière des intitulés flous (ex : "Data Scientist" qui est en réalité un poste de Data Analyst ou de MLOps Engineer).
- Rapport de synthèse généré automatiquement par le LLM local.
- Score de correspondance personnel entre un CV et le marché, avec liste des compétences à combler.

## 🔒 Pourquoi un LLM local (Ollama) plutôt qu'une API cloud ?

- **Confidentialité** : les descriptions d'offres et le CV personnel ne quittent jamais la machine.
- **Coût** : traiter 5 000 à 15 000 offres via une API payante peut coûter cher ; en local, c'est gratuit après le téléchargement du modèle.
- **Reproductibilité** : pas de dépendance à un service tiers qui peut changer de prix ou de disponibilité.

## 📌 Prochaines étapes possibles

- Ajouter d'autres sources (LinkedIn, Welcome to the Jungle) pour croiser les tendances.
- Fine-tuner un petit modèle sur les extractions validées pour améliorer la précision.
- Suivre l'évolution des tendances dans le temps (cron job + historisation).

---

*Projet réalisé dans le cadre d'une recherche d'emploi active en Data Science — un exemple concret d'application de la donnée à un problème personnel.*
