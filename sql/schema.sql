
-- Schéma PostgreSQL : Job Market LLM Analysis

CREATE EXTENSION IF NOT EXISTS vector;

-- ------------------------------------------------------------
-- Table : entreprises
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS entreprises (
    id              SERIAL PRIMARY KEY,
    nom             TEXT NOT NULL UNIQUE,
    secteur         TEXT,
    taille          TEXT,           -- ex : 'TPE', 'PME', 'ETI', 'Grand groupe'
    created_at      TIMESTAMP DEFAULT NOW()
);

-- ------------------------------------------------------------
-- Table : offres
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS offres (
    id                  SERIAL PRIMARY KEY,
    source_id           TEXT UNIQUE,        -- identifiant de l'offre côté source (évite les doublons)
    source              TEXT NOT NULL,      -- 'france_travail', 'linkedin', 'wttj', etc.
    titre               TEXT NOT NULL,
    entreprise_id       INTEGER REFERENCES entreprises(id),
    description         TEXT NOT NULL,
    ville               TEXT,
    code_postal         TEXT,
    region              TEXT,
    type_contrat        TEXT,               -- CDI, CDD, freelance...
    seniorite           TEXT,               -- junior, confirmé, senior (brut, non nettoyé)
    salaire_min         NUMERIC,
    salaire_max         NUMERIC,
    date_publication    DATE,
    url                 TEXT,
    embedding           vector(768),        -- embedding de la description (nomic-embed-text = 768 dim)
    llm_traite          BOOLEAN DEFAULT FALSE,  -- flag : extraction LLM déjà faite ?
    created_at          TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_offres_source ON offres(source);
CREATE INDEX IF NOT EXISTS idx_offres_date ON offres(date_publication);
CREATE INDEX IF NOT EXISTS idx_offres_llm_traite ON offres(llm_traite);

-- Index vectoriel pour la recherche sémantique rapide (IVFFlat)
-- À créer une fois qu'il y a suffisamment de données (> 1000 lignes).
-- CREATE INDEX idx_offres_embedding ON offres USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);

-- ------------------------------------------------------------
-- Table : competences_extraites
-- Résultat structuré de l'extraction LLM à partir du texte libre
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS competences_extraites (
    id                  SERIAL PRIMARY KEY,
    offre_id            INTEGER NOT NULL REFERENCES offres(id) ON DELETE CASCADE,
    competence          TEXT NOT NULL,
    categorie           TEXT,       -- 'langage', 'outil', 'cloud', 'soft_skill', 'methode', 'framework'
    niveau_confiance    NUMERIC,    -- score de confiance donné par le LLM (0 à 1), optionnel
    created_at          TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_competences_offre ON competences_extraites(offre_id);
CREATE INDEX IF NOT EXISTS idx_competences_nom ON competences_extraites(competence);
CREATE INDEX IF NOT EXISTS idx_competences_categorie ON competences_extraites(categorie);

-- ------------------------------------------------------------
-- Table : seniorite_normalisee
-- Normalisation de la séniorité extraite par le LLM (junior/confirmé/senior/lead)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS offres_metadata_llm (
    offre_id            INTEGER PRIMARY KEY REFERENCES offres(id) ON DELETE CASCADE,
    seniorite_normalisee TEXT,      -- 'junior', 'confirmé', 'senior', 'lead/manager'
    annees_experience_min INTEGER,
    stack_principale     TEXT,      -- ex : 'Python/SQL/Spark'
    resume_llm           TEXT,      -- résumé en une phrase généré par le LLM
    created_at           TIMESTAMP DEFAULT NOW()
);

-- ------------------------------------------------------------
-- Vue : compétences les plus demandées
-- ------------------------------------------------------------
CREATE OR REPLACE VIEW v_top_competences AS
SELECT
    ce.competence,
    ce.categorie,
    COUNT(DISTINCT ce.offre_id) AS nb_offres,
    ROUND(100.0 * COUNT(DISTINCT ce.offre_id) / (SELECT COUNT(*) FROM offres), 2) AS pct_offres
FROM competences_extraites ce
GROUP BY ce.competence, ce.categorie
ORDER BY nb_offres DESC;

-- ------------------------------------------------------------
-- Vue : salaire moyen par compétence
-- ------------------------------------------------------------
CREATE OR REPLACE VIEW v_salaire_par_competence AS
SELECT
    ce.competence,
    COUNT(DISTINCT o.id) AS nb_offres,
    ROUND(AVG((o.salaire_min + o.salaire_max) / 2.0), 0) AS salaire_moyen_estime
FROM competences_extraites ce
JOIN offres o ON o.id = ce.offre_id
WHERE o.salaire_min IS NOT NULL AND o.salaire_max IS NOT NULL
GROUP BY ce.competence
HAVING COUNT(DISTINCT o.id) >= 5
ORDER BY salaire_moyen_estime DESC;

-- ------------------------------------------------------------
-- Vue : synthèse par région
-- ------------------------------------------------------------
CREATE OR REPLACE VIEW v_offres_par_region AS
SELECT
    region,
    COUNT(*) AS nb_offres,
    ROUND(AVG((salaire_min + salaire_max) / 2.0), 0) AS salaire_moyen_estime
FROM offres
WHERE region IS NOT NULL
GROUP BY region
ORDER BY nb_offres DESC;
