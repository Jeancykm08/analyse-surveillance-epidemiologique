# Sources des données brutes

Les fichiers de ce dossier sont conservés **tels que publiés** ; aucune correction n'y est faite
(les corrections sont appliquées par le code et tracées dans `sorties/journal_qualite.csv`).

## `Diseases_Data_for_NBL.csv`

- **Jeu de données** : Parreño, Samuel John (2023). *Philippine Epidemiological Data*. Mendeley Data, V1.
  DOI : [10.17632/v98325dpxv.1](https://doi.org/10.17632/v98325dpxv.1) — licence **CC BY 4.0**.
- **Origine** : rapports hebdomadaires de surveillance PIDSR / EDCS de la Public Health Surveillance Division
  (Epidemiology Bureau, ministère de la Santé des Philippines).
- **Fichier d'origine** : `Diseases Data (for NBL).xlsx` (36 319 octets, une seule feuille), téléchargé le 5 décembre 2026
  puis converti en CSV **sans modification** : 52 lignes × 101 colonnes, 4 453 cellules numériques
  (total 1 795 580), 104 cellules « N/A », 643 cellules vides. Le test `test_fichier_source_intact` vérifie ces valeurs.
- **Remarque** : la description du jeu annonce la période 2017-2023, mais le fichier publié couvre 2019 à 2023
  (semaines 1 à 43 pour 2023).

## `population_philippines_banque_mondiale.csv`

- **Source** : Banque mondiale, indicateur `SP.POP.TOTL` (population totale), API v2,
  `https://api.worldbank.org/v2/country/PHL/indicator/SP.POP.TOTL?format=json&date=2019:2023`
  (mise à jour de la source : 11 novembre 2026, consultée le 5 décembre 2026).
