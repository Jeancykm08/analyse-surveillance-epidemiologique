"""Indicateurs épidémiologiques : totaux, incidence, tendances et saisonnalité."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import Config
from .qualite import STATUTS_EXPLOITABLES


def totaux_annuels(net: pd.DataFrame, pop: pd.DataFrame) -> pd.DataFrame:
    """Cas notifiés, semaines exploitables, incidence brute et incidence annualisée pour 100 000 hab.

    L'incidence annualisée (moyenne hebdomadaire × 52) corrige les années incomplètes
    (ex. 2020 : 28 semaines publiées) ; elle suppose que les semaines manquantes ressemblent
    aux semaines publiées, hypothèse rappelée dans les limites.
    """
    d = net[net["statut"] != "hors_periode"].copy()
    d["exploitable"] = d["statut"].isin(STATUTS_EXPLOITABLES)
    t = (d.groupby(["code_maladie", "annee"])
           .agg(cas=("cas", "sum"), semaines_exploitables=("exploitable", "sum"), semaines_attendues=("semaine", "count"),
                moyenne_hebdo=("cas_ajustes", "mean"))
           .reset_index())
    t = t.merge(pop[["annee", "population"]], on="annee")
    t["incidence_100k"] = t["cas"] / t["population"] * 1e5
    t["incidence_annualisee_100k"] = t["moyenne_hebdo"] * 52 / t["population"] * 1e5
    t["annee_complete"] = t["semaines_exploitables"] >= 0.9 * t["semaines_attendues"]
    return t


def evolution_vs_reference(t: pd.DataFrame, annee_ref: int = 2019) -> pd.DataFrame:
    """Rapport de l'incidence annualisée de chaque année à celle de l'année de référence (pré-COVID)."""
    ref = t[t["annee"] == annee_ref].set_index("code_maladie")["incidence_annualisee_100k"]
    out = t.copy()
    out["rapport_vs_" + str(annee_ref)] = out["incidence_annualisee_100k"] / out["code_maladie"].map(ref).replace(0, np.nan)
    return out


def saisonnalite(net: pd.DataFrame, annees_exclues: list[int]) -> pd.DataFrame:
    """Profil saisonnier : médiane des cas (ajustés) par semaine, hors années perturbées."""
    d = net[~net["annee"].isin(annees_exclues)]
    prof = d.groupby(["code_maladie", "semaine"])["cas_ajustes"].median().reset_index(name="mediane")
    pic = prof.loc[prof.groupby("code_maladie")["mediane"].idxmax(), ["code_maladie", "semaine"]].rename(columns={"semaine": "semaine_pic"})
    return prof.merge(pic, on="code_maladie")


def tableau_synthese(t: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """Une ligne par maladie : cas et incidence annualisée par année, tendance 2023 vs 2019."""
    lib = cfg.table_maladies.set_index("code")
    piv_cas = t.pivot(index="code_maladie", columns="annee", values="cas").add_prefix("cas_")
    piv_inc = t.pivot(index="code_maladie", columns="annee", values="incidence_annualisee_100k").add_prefix("inc_")
    s = piv_cas.join(piv_inc)
    s.insert(0, "groupe", lib["groupe"])
    s.insert(0, "libelle", lib["libelle"])
    s["rapport_2023_2019"] = s["inc_2023"] / s["inc_2019"].replace(0, np.nan)
    ordre = list(cfg.table_maladies["code"])
    return s.loc[[c for c in ordre if c in s.index]].reset_index()
