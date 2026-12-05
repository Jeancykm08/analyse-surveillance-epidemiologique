# Dictionnaire de données

## Fichier source (`data/raw/Diseases_Data_for_NBL.csv`) — format large

| Colonne | Contenu |
|---|---|
| `Week` | Semaine de morbidité PIDSR (1 à 52), du dimanche au samedi |
| `<Maladie> - <Année>` | Cas notifiés de la maladie cette semaine-là (100 colonnes : 20 maladies × 2019-2023). Valeurs possibles : entier, vide (semaine non publiée), `N/A` (maladie non publiée cette année) |

## Base SQLite (`data/processed/surveillance.db`, régénérée par `make analyse`)

| Table | Une ligne par | Colonnes principales |
|---|---|---|
| `maladies` | maladie | `code` (ex. DENG), `nom_source`, `libelle` (français), `groupe` |
| `population` | année | `annee`, `population`, `source` |
| `observations_brutes` | année × semaine × maladie | `valeur_texte` (valeur exacte du fichier), `cas` (numérique ou NULL) |
| `journal_qualite` | anomalie détectée | `regle`, `valeur`, `action` |
| `observations_nettoyees` | année × semaine × maladie | `cas` (valeur retenue), `cas_ajustes` (décalages moyennés), `statut` |

Requêtes d'analyse : [`sql/requetes.sql`](../sql/requetes.sql) (complétude, totaux et incidence, synthèse du journal, semaine de pic par fonction de fenêtrage).

## Statuts qualité (`statut`)

| Statut | Signification | Traitement |
|---|---|---|
| `valide` | valeur plausible | retenue |
| `non_rapporte` | cellule vide : semaine non publiée | manquante |
| `non_disponible` | `N/A` : maladie non publiée cette année | manquante |
| `hors_periode` | après la dernière semaine publiée (2023-S43) | exclue des dénominateurs |
| `negatif` | valeur négative, artefact du passage cumul → hebdomadaire | écartée |
| `copie_annee_precedente` | semaine identique à la même semaine de l'année précédente pour ≥ 12 maladies | écartée |
| `zero_suspect` | 0 isolé dans une série habituellement ≥ 20 cas/semaine | écartée |
| `creux_compense` / `rattrapage_lisse` | semaine anormalement basse et semaine voisine anormalement haute (rapport en retard ou double déclaration) | conservées ; moyennées dans `cas_ajustes` (total inchangé) |
| `atypique_a_verifier` | valeur très éloignée de la médiane de l'année (score robuste > 6) | conservée telle quelle, signalée |

## Sorties (`sorties/`)

| Fichier | Contenu |
|---|---|
| `journal_qualite.csv` | une ligne par anomalie : année, semaine, maladie, règle, valeur, action |
| `anomalies_par_regle.csv`, `completude_par_annee.csv` | synthèses qualité (produites par requêtes SQL) |
| `indicateurs_annuels.csv` | cas, semaines exploitables, incidence brute et annualisée /100 000, rapport à 2019 |
| `synthese_par_maladie.csv` | une ligne par maladie : cas et incidence 2019-2023, rapport 2023/2019 |
| `saisonnalite.csv`, `semaine_pic.csv` | profil saisonnier médian et semaine de pic |
| `signaux_ears_c2.csv`, `signaux_canal_endemique.csv` | épisodes de signaux : début, fin, durée, pic |
| `validation_evenements_2019.csv` | première alerte face aux annonces officielles de 2019 |
| `comparaison_methodes.csv` | concordance des deux méthodes de détection |
