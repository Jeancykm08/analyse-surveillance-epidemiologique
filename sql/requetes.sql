-- Requêtes d'analyse utilisées par le pipeline (chaque bloc est nommé par « -- name: »).
-- Elles peuvent aussi être exécutées directement : sqlite3 data/processed/surveillance.db < sql/requetes.sql

-- name: completude_par_annee
-- Nombre de semaines avec une valeur exploitable, par maladie et par année (complétude des séries).
SELECT m.libelle,
       o.annee,
       SUM(CASE WHEN o.statut IN ('valide', 'rattrapage_lisse', 'atypique_a_verifier') THEN 1 ELSE 0 END) AS semaines_exploitables,
       COUNT(*)                                                                               AS semaines_attendues,
       ROUND(100.0 * SUM(CASE WHEN o.statut IN ('valide', 'rattrapage_lisse', 'atypique_a_verifier') THEN 1 ELSE 0 END) / COUNT(*), 1) AS completude_pct
FROM observations_nettoyees o
JOIN maladies m ON m.code = o.code_maladie
WHERE o.statut <> 'hors_periode'
GROUP BY m.libelle, o.annee
ORDER BY m.libelle, o.annee;

-- name: totaux_annuels
-- Cas notifiés par maladie et par année, avec incidence pour 100 000 habitants.
SELECT m.code,
       m.libelle,
       m.groupe,
       o.annee,
       SUM(o.cas)                                   AS cas,
       COUNT(o.cas)                                 AS semaines_avec_donnees,
       p.population,
       ROUND(100000.0 * SUM(o.cas) / p.population, 2) AS incidence_100k
FROM observations_nettoyees o
JOIN maladies   m ON m.code  = o.code_maladie
JOIN population p ON p.annee = o.annee
GROUP BY m.code, o.annee
ORDER BY m.code, o.annee;

-- name: anomalies_par_regle
-- Synthèse du journal qualité : combien de valeurs ont déclenché chaque règle.
SELECT regle, action, COUNT(*) AS occurrences
FROM journal_qualite
GROUP BY regle, action
ORDER BY occurrences DESC;

-- name: semaine_pic
-- Semaine de plus forte notification pour chaque maladie et chaque année (fonction de fenêtrage).
SELECT code_maladie, annee, semaine, cas_ajustes
FROM (
    SELECT code_maladie, annee, semaine, cas_ajustes,
           ROW_NUMBER() OVER (PARTITION BY code_maladie, annee ORDER BY cas_ajustes DESC) AS rang
    FROM observations_nettoyees
    WHERE cas_ajustes IS NOT NULL
)
WHERE rang = 1
ORDER BY code_maladie, annee;
