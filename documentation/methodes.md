# Note méthodologique

Tous les paramètres cités ici sont modifiables dans [`config/parametres.yaml`](../config/parametres.yaml).

## 1. Contrôle qualité

Principe : **ne jamais inventer de données et ne jamais corriger en silence.** Chaque règle produit une ligne
dans le journal ; seules les valeurs impossibles ou manifestement recopiées sont écartées.

1. **Semaines non publiées** (cellules vides) et **maladies non publiées** (`N/A`) : laissées manquantes.
   La complétude d'une série = semaines exploitables / semaines de la période (2023 : 43 semaines).
2. **Valeurs négatives** : écartées. Elles viennent du calcul « cumul de la semaine − cumul précédent »
   quand le cumul a été révisé à la baisse.
3. **Semaines recopiées** : une semaine dont ≥ 12 maladies ont exactement la valeur non nulle de la même
   semaine de l'année précédente est un copier-coller (cas des semaines 6 et 7 de 2020, 17 maladies identiques à 2019).
4. **Décalages de notification** : une semaine « creuse » (≤ 15 % de la médiane locale des ± 4 semaines) voisine
   d'une semaine « haute » (> 1,5 × la médiane locale) traduit un rapport arrivé en retard ou déclaré deux fois.
   Les deux semaines sont conservées dans `cas` et **moyennées** dans `cas_ajustes`, ce qui conserve le total
   tout en supprimant les dents de scie artificielles (par ex. la dengue en 2022). Un 0 isolé sans semaine haute
   voisine est écarté.
5. **Valeurs atypiques** : |x − médiane| / (1,4826 × MAD) > 6 dans l'année et ≥ 20 cas → signalées, jamais
   modifiées : une vraie flambée est, par définition, atypique.

Ces règles sont des heuristiques : elles ne remplacent pas la vérification auprès des équipes qui ont saisi les données.

## 2. Indicateurs

- **Incidence** = cas / population (Banque mondiale) × 100 000.
- **Incidence annualisée** = moyenne hebdomadaire des semaines exploitables × 52 / population × 100 000,
  pour comparer des années incomplètes (2020 : 28 semaines ; 2023 : 43 semaines). Hypothèse : les semaines
  manquantes ressemblent aux semaines publiées.
- **Évolution** = incidence annualisée de l'année / celle de 2019 (dernière année avant la COVID-19).

## 3. Détection des signaux

### EARS C2 (Centers for Disease Control and Prevention)
Pour la semaine t, la référence est formée des 7 semaines t−9 à t−3 (décalage de 2 semaines pour qu'une flambée
naissante ne gonfle pas sa propre référence). Score = (x − moyenne) / écart-type ; **alerte si score > 3 et x ≥ 5 cas**.
Un plancher d'écart-type (0,5) évite les alertes artificielles sur les séries presque constantes.
Il faut au moins 5 semaines de référence exploitables.

### Canal endémique
Seuil = moyenne + 2 écarts-types des semaines comparables (± 2 semaines) des **années antérieures**,
en excluant 2020 et 2021, dont la notification a été fortement perturbée par la COVID-19.
La méthode est prospective : une année n'est jamais comparée à des années postérieures.

### Épisodes
Les semaines en alerte séparées d'au plus une semaine sont regroupées en un épisode (début, fin, durée, pic).

### Validation
Les alertes de 2019 sont comparées à deux annonces officielles du ministère de la Santé :
- **Dengue** : alerte nationale à la mi-juillet 2019 (≈ semaine 29), épidémie nationale déclarée le 6 août 2019.
  Première alerte C2 : **semaine 25**, soit 4 semaines d’avance sur l’alerte nationale et environ 7 semaines avant la déclaration d’épidémie.
- **Rougeole** : flambée déclarée en février 2019 (≈ semaine 6). Première alerte C2 : semaine 12, soit
  **6 semaines de retard**. La flambée a commencé avant le début des données, et C2 n'a pas assez d'historique
  pour construire sa référence pendant les premières semaines : c'est une limite structurelle des méthodes à
  fenêtre glissante.

## 4. Limites

- Données **nationales** uniquement : pas d'analyse par région ni de cartographie.
- **Pas de décès** dans la source : la létalité ne peut pas être calculée.
- Cas **notifiés** (suspects et confirmés), qui dépendent de l'activité de surveillance autant que de la transmission.
- La date de début de chaque semaine est approchée (semaine du dimanche contenant le 1er janvier) ; elle ne sert
  qu'aux graphiques.
- Les seuils d'alerte sont des choix méthodologiques documentés, à calibrer avec les épidémiologistes du programme.
