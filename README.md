# Analyse de la surveillance épidémiologique hebdomadaire — Philippines, 2019-2023

[![CI](https://github.com/Jeancykm08/analyse-surveillance-epidemiologique/actions/workflows/ci.yml/badge.svg)](https://github.com/Jeancykm08/analyse-surveillance-epidemiologique/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.10%2B-blue) ![SQL](https://img.shields.io/badge/SQL-SQLite-lightgrey) ![Licence](https://img.shields.io/badge/licence-MIT-green)

**📊 Tableau de bord interactif : https://jeancykm08.github.io/analyse-surveillance-epidemiologique/**
**📄 Bulletin et rapport d'analyse : https://jeancykm08.github.io/analyse-surveillance-epidemiologique/bulletin.html**

Analyse reproductible, de la donnée brute au rapport de décision, de **5 ans de surveillance hebdomadaire de
20 maladies à déclaration obligatoire** publiées par le système de surveillance intégrée des Philippines
(PIDSR / EDCS) : stockage SQL, contrôle qualité, nettoyage tracé, indicateurs, détection automatique des signaux
validée sur des épidémies réelles, tableau de bord et bulletin générés par une seule commande.

> Analyse indépendante réalisée à partir de données publiques (CC BY 4.0) ; ce n'est pas une publication officielle
> du ministère de la Santé des Philippines.

---

## Résultats clés

**1. Les données brutes contenaient des erreurs qui auraient faussé l'analyse.** Sur 5 020 valeurs hebdomadaires :
- **2020 très incomplète** : 28 semaines publiées sur 52 ;
- **38 valeurs recopiées** : les semaines 6 et 7 de 2020 sont identiques à 2019 pour 17 maladies → écartées ;
- **95 décalages de notification** (rapports en retard ou déclarés deux fois) qui créaient des dents de scie
  artificielles, par exemple la dengue en 2022 (13 175 cas puis 393 la semaine suivante) → moyennés, total inchangé ;
- 1 valeur négative et 10 zéros isolés écartés ; 65 valeurs atypiques signalées pour vérification, sans être modifiées.

![Statut qualité de chaque valeur](figures/01_qualite_des_donnees.png)

**2. La détection automatique repère la dengue de 2019 avant l'alerte nationale.** La méthode EARS C2 déclenche
sa première alerte en semaine 25, **4 semaines avant l'alerte nationale** de la mi-juillet et environ 7 semaines avant
la déclaration d'épidémie du 6 août 2019. En revanche, la rougeole de 2019 n'est détectée qu'avec **6 semaines de
retard** : la flambée avait commencé avant le début des données, et une méthode à fenêtre glissante a besoin
d'historique. Cette limite est documentée plutôt que masquée.

![Validation sur les événements de 2019](figures/04_validation_2019.png)

**3. Deux méthodes complémentaires.** EARS C2 réagit aux ruptures brutales ; le canal endémique (hors années COVID-19)
repère les niveaux durablement anormaux, comme la hausse continue de la **coqueluche en 2023** (19 semaines
consécutives au-dessus du canal, à un niveau médian 13 fois supérieur à la normale saisonnière).

![Comparaison des méthodes](figures/05_comparaison_methodes_coqueluche_2023.png)

**4. Tendances 2023 par rapport à 2019** (incidence annualisée) : forte baisse de la rougeole (×0,05), de l'hépatite A
et de la dengue (×0,48) ; hausse du tétanos non néonatal (×4,9), de la coqueluche (×3,8), du chikungunya (×2,9) et de
la leptospirose (×2,0). Ces variations peuvent refléter l'activité de surveillance autant que la transmission.

![Évolution 2023 / 2019](figures/03_evolution_2023_vs_2019.png)

---

## Démarche

| # | Étape | Ce qui est fait | Où |
|---|---|---|---|
| 1 | Acquisition | Fichier source conservé tel quel, intégrité vérifiée par un test (5 200 cellules, total 1 795 580) | `data/raw/`, [`SOURCE.md`](data/raw/SOURCE.md) |
| 2 | Stockage SQL | Base SQLite : référentiel, population, données brutes, données nettoyées, journal ; requêtes d'analyse (agrégations, fenêtrage) | `sql/`, `chargement.py` |
| 3 | Contrôle qualité | 8 règles explicites : semaines manquantes, N/A, valeurs négatives, copies, décalages de notification, zéros isolés, valeurs atypiques | `qualite.py` |
| 4 | Nettoyage tracé | Aucune donnée inventée ; chaque correction journalisée ligne par ligne | `sorties/journal_qualite.csv` |
| 5 | Dénominateurs | Population annuelle de la Banque mondiale (seconde source) | `data/raw/` |
| 6 | Indicateurs | Incidence brute et annualisée /100 000, évolution vs 2019, saisonnalité, semaine de pic | `indicateurs.py` |
| 7 | Signaux | EARS C2 + canal endémique, regroupement en épisodes, validation sur événements réels, comparaison des méthodes | `alertes.py` |
| 8 | Tableau de bord | Page interactive (filtres maladie / année, seuils, statut qualité, épisodes) publiée sur GitHub Pages | `docs/index.html` |
| 9 | Bulletin | Messages clés rédigés automatiquement, situation des 4 dernières semaines, bilan, méthodes et limites | `docs/bulletin.html` |
| 10 | Reproductibilité | Paramètres externalisés, 14 tests automatisés, intégration continue à chaque modification | `config/`, `tests/`, `.github/` |

Détails : [note méthodologique](documentation/methodes.md) · [dictionnaire de données](documentation/dictionnaire_donnees.md).

## Reproduire l'analyse

```bash
git clone https://github.com/Jeancykm08/analyse-surveillance-epidemiologique.git
cd analyse-surveillance-epidemiologique
pip install -r requirements.txt

make tout                          # tests + analyse complète (≈ 5 secondes)
# ou sans make :
python -m pytest -q
PYTHONPATH=src python -m surveillance                       # bulletin sur la dernière semaine (2023-S43)
PYTHONPATH=src python -m surveillance --semaine 2023-S30    # bulletin d'une autre semaine
```

Sous Windows (PowerShell) : `$env:PYTHONPATH="src"; python -m surveillance`.
La base `data/processed/surveillance.db` peut ensuite être interrogée directement : `sqlite3 data/processed/surveillance.db < sql/requetes.sql`.

## Structure

```
config/parametres.yaml     tous les choix méthodologiques (seuils, règles qualité, événements de validation)
data/raw/                  données sources intactes + SOURCE.md
data/processed/            données nettoyées (CSV) et base SQLite régénérée
sql/                       schéma et requêtes d'analyse
src/surveillance/          chargement, qualite, indicateurs, alertes, rapports, pipeline
templates/                 gabarits du bulletin et du tableau de bord
tests/                     tests automatisés (pytest)
docs/                      site publié (tableau de bord + bulletin)
figures/, sorties/         graphiques et tables produits par l'analyse
documentation/             note méthodologique et dictionnaire de données
```

## Limites

Données nationales uniquement (pas de carte) ; pas de décès dans la source (pas de létalité) ; cas notifiés et non
incidence réelle ; 2020 très incomplète ; seuils d'alerte à calibrer avec les épidémiologistes d'un programme réel.

## Sources

- Parreño, S. J. (2023). *Philippine Epidemiological Data*. Mendeley Data, V1. [doi:10.17632/v98325dpxv.1](https://doi.org/10.17632/v98325dpxv.1) (CC BY 4.0), d'après les rapports PIDSR/EDCS du ministère de la Santé des Philippines.
- Banque mondiale, *Population, total* (SP.POP.TOTL).
- Hutwagner, L. et al. (2003). *The bioterrorism preparedness and response Early Aberration Reporting System (EARS)*. Journal of Urban Health — méthode C2.

---

### English summary

Reproducible analysis of 5 years (2019-2023) of weekly national surveillance data for 20 notifiable diseases in the
Philippines (PIDSR/EDCS): SQLite storage, rule-based data-quality checks with a full audit log (copied weeks,
reporting delays, negative values), annualised incidence, outbreak signal detection (CDC EARS C2 and endemic channel)
validated against the 2019 dengue and measles outbreaks, an interactive dashboard and an auto-generated bulletin.
Python, pandas, SQL, matplotlib, Plotly, pytest, GitHub Actions.

**Auteur** : Jeancy Kabengele Mudimbe — analyste de données en santé publique.
