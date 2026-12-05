"""Détection des signaux : deux méthodes complémentaires, comparées entre elles et validées sur des événements réels.

1. EARS C2 (CDC) : chaque semaine est comparée aux 7 semaines qui précèdent, avec un décalage
   de 2 semaines pour qu'une flambée naissante ne « contamine » pas sa propre référence.
   Ne demande pas d'historique pluriannuel : adaptée aux séries courtes ou perturbées.
2. Canal endémique : chaque semaine est comparée aux mêmes semaines (± fenêtre) des années
   antérieures (hors années COVID-19). Tient compte de la saisonnalité, mais demande un historique.

Un signal n'est pas une épidémie confirmée : il doit être vérifié puis investigué.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import Config


def _ordre_chrono(net: pd.DataFrame) -> pd.DataFrame:
    return net[net["statut"] != "hors_periode"].sort_values(["code_maladie", "annee", "semaine"]).reset_index(drop=True)


def ears_c2(net: pd.DataFrame, p: dict) -> pd.DataFrame:
    """Score C2 = (x - moyenne de référence) / écart-type de référence, semaine par semaine."""
    d = _ordre_chrono(net)
    sorties = []
    n_ref, lag = p["semaines_reference"], p["decalage"]
    for code, g in d.groupby("code_maladie", sort=False):
        x = g["cas_ajustes"].to_numpy(dtype=float)
        moy = np.full(len(x), np.nan)
        et = np.full(len(x), np.nan)
        for i in range(len(x)):
            ref = x[max(0, i - lag - n_ref): max(0, i - lag)]
            ref = ref[~np.isnan(ref)]
            if len(ref) >= 5:  # au moins 5 semaines de référence exploitables
                moy[i], et[i] = ref.mean(), max(ref.std(ddof=1), p["ecart_type_min"])
        g = g.assign(reference_moyenne=moy, reference_et=et)
        g["score_c2"] = (g["cas_ajustes"] - g["reference_moyenne"]) / g["reference_et"]
        g["seuil_c2"] = g["reference_moyenne"] + p["seuil"] * g["reference_et"]
        g["alerte_c2"] = (g["score_c2"] > p["seuil"]) & (g["cas_ajustes"] >= p["cas_min"])
        sorties.append(g)
    return pd.concat(sorties, ignore_index=True)


def canal_endemique(net: pd.DataFrame, p: dict) -> pd.DataFrame:
    """Seuil = moyenne + k × écart-type des semaines comparables des années antérieures retenues."""
    d = _ordre_chrono(net)
    exclues, w, k = set(p["annees_reference_exclues"]), p["fenetre_semaines"], p["k_alerte"]
    annees = sorted(d["annee"].unique())
    res = []
    for code, g in d.groupby("code_maladie", sort=False):
        for annee in annees:
            refs = [a for a in annees if a < annee and a not in exclues]
            cur = g[g["annee"] == annee]
            if not refs:
                res.append(cur.assign(canal_moyenne=np.nan, canal_seuil=np.nan, annees_reference=""))
                continue
            hist = g[g["annee"].isin(refs)]
            moy, seuil = [], []
            for s in cur["semaine"]:
                v = hist.loc[(hist["semaine"] - s).abs() <= w, "cas_ajustes"].dropna()
                if len(v) >= 3:
                    moy.append(v.mean()); seuil.append(v.mean() + k * v.std(ddof=1))
                else:
                    moy.append(np.nan); seuil.append(np.nan)
            res.append(cur.assign(canal_moyenne=moy, canal_seuil=seuil, annees_reference="+".join(map(str, refs))))
    out = pd.concat(res, ignore_index=True)
    out["alerte_canal"] = (out["cas_ajustes"] > out["canal_seuil"]) & (out["cas_ajustes"] >= p["cas_min"])
    return out


def episodes(signaux: pd.DataFrame, colonne: str, ecart_max: int = 1) -> pd.DataFrame:
    """Regroupe les semaines en alerte consécutives (trou ≤ ecart_max) en épisodes : début, fin, durée, pic."""
    a = signaux[signaux[colonne]].sort_values(["code_maladie", "annee", "semaine"]).copy()
    if a.empty:
        return pd.DataFrame(columns=["code_maladie", "debut", "fin", "semaines_en_alerte", "pic_cas"])
    a["t"] = a["annee"] * 53 + a["semaine"]
    a["nouveau"] = (a["code_maladie"] != a["code_maladie"].shift()) | (a["t"] - a["t"].shift() > ecart_max + 1)
    a["episode"] = a["nouveau"].cumsum()
    e = a.groupby("episode").agg(code_maladie=("code_maladie", "first"),
                                 annee_debut=("annee", "first"), semaine_debut=("semaine", "first"),
                                 annee_fin=("annee", "last"), semaine_fin=("semaine", "last"),
                                 semaines_en_alerte=("semaine", "size"), pic_cas=("cas_ajustes", "max"))
    e["debut"] = e["annee_debut"].astype(str) + "-S" + e["semaine_debut"].map("{:02d}".format)
    e["fin"] = e["annee_fin"].astype(str) + "-S" + e["semaine_fin"].map("{:02d}".format)
    return e.reset_index(drop=True)


def valider(c2: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """Compare la première alerte C2 de l'année à la date d'annonce officielle de l'événement."""
    codes = {k: v["code"] for k, v in cfg.parametres["maladies"].items()}
    lignes = []
    for ev in cfg.parametres["evenements_reference"]:
        code = codes[ev["maladie"]]
        g = c2[(c2["code_maladie"] == code) & (c2["annee"] == ev["annee"]) & c2["alerte_c2"]]
        premiere = int(g["semaine"].min()) if len(g) else None
        lignes.append({"code_maladie": code, "annee": ev["annee"], "evenement": ev["description"],
                       "semaine_annonce": ev["semaine_annonce"], "premiere_alerte_c2": premiere,
                       "avance_semaines": None if premiere is None else ev["semaine_annonce"] - premiere})
    return pd.DataFrame(lignes)


def comparer(c2: pd.DataFrame, canal: pd.DataFrame, annees: list[int]) -> pd.DataFrame:
    """Concordance des deux méthodes sur les années où le canal endémique est calculable."""
    m = c2.merge(canal[["code_maladie", "annee", "semaine", "canal_seuil", "alerte_canal"]],
                 on=["code_maladie", "annee", "semaine"])
    m = m[m["annee"].isin(annees) & m["canal_seuil"].notna() & m["reference_moyenne"].notna()]
    return (m.groupby("code_maladie")
             .agg(semaines_evaluees=("semaine", "size"), alertes_c2=("alerte_c2", "sum"),
                  alertes_canal=("alerte_canal", "sum"),
                  alertes_communes=("alerte_c2", lambda s: int((s & m.loc[s.index, "alerte_canal"]).sum())))
             .reset_index())
