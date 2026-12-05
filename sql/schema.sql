-- Schéma de la base SQLite du projet (créée par `python -m surveillance`).
-- Les données brutes sont stockées telles quelles ; les corrections vivent dans une table séparée.

DROP TABLE IF EXISTS observations_nettoyees;
DROP TABLE IF EXISTS journal_qualite;
DROP TABLE IF EXISTS observations_brutes;
DROP TABLE IF EXISTS population;
DROP TABLE IF EXISTS maladies;

CREATE TABLE maladies (
    code        TEXT PRIMARY KEY,          -- code court, ex. DENG
    nom_source  TEXT NOT NULL UNIQUE,      -- nom anglais du fichier source
    libelle     TEXT NOT NULL,             -- libellé français
    groupe      TEXT NOT NULL              -- groupe épidémiologique
);

CREATE TABLE population (
    annee       INTEGER PRIMARY KEY,
    population  INTEGER NOT NULL CHECK (population > 0),
    source      TEXT NOT NULL
);

CREATE TABLE observations_brutes (
    annee        INTEGER NOT NULL,
    semaine      INTEGER NOT NULL CHECK (semaine BETWEEN 1 AND 53),
    code_maladie TEXT    NOT NULL REFERENCES maladies(code),
    valeur_texte TEXT,                     -- valeur exacte du fichier ('' , 'N/A', '-371', ...)
    cas          INTEGER,                  -- valeur numérique si elle existe, sinon NULL
    PRIMARY KEY (annee, semaine, code_maladie)
);

CREATE TABLE journal_qualite (
    annee        INTEGER NOT NULL,
    semaine      INTEGER NOT NULL,
    code_maladie TEXT    NOT NULL REFERENCES maladies(code),
    regle        TEXT    NOT NULL,         -- règle de contrôle déclenchée
    valeur       TEXT,                     -- valeur concernée
    action       TEXT    NOT NULL          -- traitement appliqué
);

CREATE TABLE observations_nettoyees (
    annee        INTEGER NOT NULL,
    semaine      INTEGER NOT NULL,
    code_maladie TEXT    NOT NULL REFERENCES maladies(code),
    cas          REAL,                     -- cas retenus (NULL si non fiable ou absent)
    cas_ajustes  REAL,                     -- série lissée des rattrapages (pour tendances et alertes)
    statut       TEXT    NOT NULL,         -- valide / non_rapporte / non_disponible / corrige / ...
    PRIMARY KEY (annee, semaine, code_maladie)
);

CREATE INDEX idx_obs_maladie ON observations_nettoyees (code_maladie, annee, semaine);
