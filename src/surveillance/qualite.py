"""Contrôle qualité des séries hebdomadaires.

Chaque valeur reçoit un *statut* et chaque anomalie produit une ligne de journal.
Les règles sont volontairement simples, explicables et paramétrées dans config/parametres.yaml.

Statuts possibles :
  valide                  valeur retenue telle quelle
  hors_periode            semaine postérieure à la dernière semaine publiée (fin du jeu de données)
  non_rapporte            cellule vide : semaine sans rapport publié
  non_disponible          « N/A » : maladie non publiée cette année-là
  negatif                 valeur négative (artefact du passage cumul -> hebdomadaire) -> écartée
  copie_annee_precedente  semaine recopiée de l'année précédente -> écartée
  zero_suspect            0 isolé dans une série habituellement élevée (rapport manquant) -> écarté
  creux_compense          semaine anormalement basse dont les cas sont reportés sur la semaine voisine
  rattrapage_lisse        semaine voisine anormalement haute (rattrapage ou double déclaration)
                          -> creux et pic sont conservés et moyennés pour l'analyse (total inchangé)
  atypique_a_verifier     valeur très éloignée de la médiane -> conservée, signalée
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import Config

STATUTS_EXPLOITABLES = ["valide", "rattrapage_lisse", "creux_compense", "atypique_a_verifier"]


def _journal(df: pd.DataFrame, masque: pd.Series, regle: str, action: str) -> pd.DataFrame:
    j = df.loc[masque, ["annee", "semaine", "code_maladie", "valeur_texte"]].rename(columns={"valeur_texte": "valeur"})
    j["regle"], j["action"] = regle, action
    return j


def semaines_copiees(long: pd.DataFrame, seuil: int) -> pd.DataFrame:
    """Semaines où au moins `seuil` maladies ont exactement la valeur (non nulle) de la même semaine l'année précédente."""
    prec = long[["annee", "semaine", "code_maladie", "cas"]].copy()
    prec["annee"] += 1
    m = long.merge(prec, on=["annee", "semaine", "code_maladie"], suffixes=("", "_prec"))
    egal = (m["cas"] == m["cas_prec"]) & (m["cas"] > 0)
    compte = m[egal].groupby(["annee", "semaine"]).size().rename("maladies_identiques").reset_index()
    return compte[compte["maladies_identiques"] >= seuil]


def score_robuste(x: pd.Series) -> pd.Series:
    """|x - médiane| / (1,4826 × MAD) : distance à la médiane en « écarts-types robustes »."""
    med = x.median()
    mad = (x - med).abs().median() * 1.4826
    return (x - med).abs() / mad if mad > 0 else pd.Series(0.0, index=x.index)


def controler(long: pd.DataFrame, cfg: Config) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Attribue un statut à chaque observation et retourne (observations avec statut, journal)."""
    p = cfg.qc
    df = long.copy()
    df["statut"] = "valide"
    journal = []

    # Fin du jeu de données : semaines après la dernière semaine renseignée de la dernière année
    derniere_annee = df["annee"].max()
    derniere_sem = df.loc[(df["annee"] == derniere_annee) & (df["valeur_texte"] != ""), "semaine"].max()
    hors = (df["annee"] == derniere_annee) & (df["semaine"] > derniere_sem)
    df.loc[hors, "statut"] = "hors_periode"

    vide = (df["valeur_texte"] == "") & ~hors
    df.loc[vide, "statut"] = "non_rapporte"
    journal.append(_journal(df, vide, "semaine non rapportée (cellule vide)", "laissée manquante"))

    na = df["valeur_texte"] == cfg.parametres["source"]["valeur_non_disponible"]
    df.loc[na, "statut"] = "non_disponible"
    journal.append(_journal(df, na, "maladie non disponible cette année (N/A)", "laissée manquante"))

    neg = df["cas"] < 0
    df.loc[neg, "statut"] = "negatif"
    journal.append(_journal(df, neg, "valeur négative (différence de cumuls)", "écartée"))

    copies = semaines_copiees(df[df["statut"] == "valide"], p["seuil_copie_maladies"])
    cle = df.set_index(["annee", "semaine"]).index
    copie = pd.Series(cle.isin(copies.set_index(["annee", "semaine"]).index), index=df.index) & df["statut"].eq("valide")
    df.loc[copie, "statut"] = "copie_annee_precedente"
    journal.append(_journal(df, copie, "semaine identique à l'année précédente (copier-coller)", "écartée"))

    # Décalages de notification : un « creux » (0 ou valeur très faible) adjacent à un « pic » qui
    # contient manifestement les cas de la semaine creuse. Repérés par rapport à la médiane locale
    # (± 4 semaines, valeurs valides), série par série et dans l'ordre chronologique.
    df = df.sort_values(["code_maladie", "annee", "semaine"]).copy()
    df["groupe_rattrapage"] = np.nan
    df["mediane_locale"] = np.nan
    w = p["fenetre_mediane_locale"]
    for _, g in df.groupby("code_maladie", sort=False):
        idx = g.index.to_list()
        val = g["cas"].where(g["statut"].eq("valide")).to_numpy(dtype=float)
        med = np.array([np.nanmedian(np.r_[val[max(0, i - w):i], val[i + 1:i + 1 + w]]) if
                        np.isfinite(np.r_[val[max(0, i - w):i], val[i + 1:i + 1 + w]]).any() else np.nan for i in range(len(val))])
        df.loc[idx, "mediane_locale"] = med
        creux = (val <= p["facteur_creux"] * med) & (med >= p["mediane_min_zero_suspect"])
        pic = val > p["facteur_rattrapage"] * med
        i = 0
        while i < len(idx):
            if not creux[i]:
                i += 1
                continue
            j = i
            while j < len(idx) and creux[j]:
                j += 1
            # voisin « pic » disponible : après (rattrapage) ou avant (double déclaration) ; le plus élevé l'emporte
            apres = j if j < len(idx) and pic[j] else None
            avant = i - 1 if i > 0 and pic[i - 1] and np.isnan(df.loc[idx[i - 1], "groupe_rattrapage"]) else None
            if apres is not None and (avant is None or val[apres] >= val[avant]):
                groupe, sommet = list(range(i, j + 1)), apres
            elif avant is not None:
                groupe, sommet = list(range(i - 1, j)), avant
            else:
                groupe = None
            if groupe is not None:
                for k in groupe:
                    df.loc[idx[k], "statut"] = "creux_compense"
                    df.loc[idx[k], "groupe_rattrapage"] = idx[sommet]
                df.loc[idx[sommet], "statut"] = "rattrapage_lisse"
            else:
                for k in range(i, j):
                    if val[k] == 0:
                        df.loc[idx[k], "statut"] = "zero_suspect"
            i = j
    zero = df["statut"] == "zero_suspect"
    journal.append(_journal(df, zero, "zéro isolé dans une série habituellement élevée", "écarté"))
    cre = df["statut"] == "creux_compense"
    journal.append(_journal(df, cre, "creux lié à un décalage de notification", "conservé ; moyenné avec le pic voisin"))
    rat = df["statut"] == "rattrapage_lisse"
    journal.append(_journal(df, rat, "pic de rattrapage / double déclaration", "conservé ; moyenné avec le(s) creux voisin(s)"))

    # Valeurs atypiques : signalées pour vérification, jamais modifiées (une vraie flambée est atypique !)
    ok = df["statut"] == "valide"
    scores = df[ok].groupby(["code_maladie", "annee"])["cas"].transform(score_robuste)
    aty = pd.Series(False, index=df.index)
    aty.loc[scores.index] = (scores > p["seuil_score_robuste"]) & (df.loc[scores.index, "cas"] >= p["effectif_min_atypique"])
    df.loc[aty, "statut"] = "atypique_a_verifier"
    journal.append(_journal(df, aty, f"valeur atypique (score robuste > {p['seuil_score_robuste']})", "conservée ; à vérifier"))

    j = pd.concat([x for x in journal if len(x)], ignore_index=True)
    return df, j[["annee", "semaine", "code_maladie", "regle", "valeur", "action"]]


def nettoyer(df: pd.DataFrame) -> pd.DataFrame:
    """Produit `cas` (valeurs retenues) et `cas_ajustes` (rattrapages répartis, pour tendances et alertes)."""
    out = df.copy()
    out["cas_net"] = np.where(out["statut"].isin(STATUTS_EXPLOITABLES), out["cas"], np.nan)
    out["cas_ajustes"] = out["cas_net"]
    for _, g in out.dropna(subset=["groupe_rattrapage"]).groupby("groupe_rattrapage"):
        out.loc[g.index, "cas_ajustes"] = g["cas"].sum() / len(g)  # le total du groupe est conservé
    return (out.drop(columns=["cas"]).rename(columns={"cas_net": "cas"})
               [["annee", "semaine", "code_maladie", "valeur_texte", "cas", "cas_ajustes", "statut"]])


def completude(net: pd.DataFrame) -> pd.DataFrame:
    """Part des semaines exploitables par maladie et par année (semaines hors période exclues du dénominateur)."""
    d = net[net["statut"] != "hors_periode"]
    t = d.assign(ok=d["statut"].isin(STATUTS_EXPLOITABLES)).groupby(["code_maladie", "annee"])["ok"].mean()
    return t.unstack("annee")
