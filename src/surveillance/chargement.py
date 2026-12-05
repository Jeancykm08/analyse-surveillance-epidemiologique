"""Import du fichier source (format large) et stockage dans la base SQLite."""
from __future__ import annotations

import re
import sqlite3
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from .config import Config

MOTIF_COLONNE = re.compile(r"^(?P<maladie>.+) - (?P<annee>\d{4})$")


def lire_source(cfg: Config) -> pd.DataFrame:
    """Lit le CSV source sans interprétation (tout en texte) et vérifie sa structure."""
    brut = pd.read_csv(cfg.chemin(cfg.parametres["source"]["fichier_brut"]), dtype=str, keep_default_na=False)
    if brut.columns[0] != "Week":
        raise ValueError("La première colonne du fichier source doit être 'Week'.")
    inconnues = [c for c in brut.columns[1:] if not MOTIF_COLONNE.match(c)]
    if inconnues:
        raise ValueError(f"Colonnes au format inattendu (attendu 'Maladie - AAAA') : {inconnues[:5]}")
    maladies_source = {MOTIF_COLONNE.match(c)["maladie"] for c in brut.columns[1:]}
    absentes = maladies_source - set(cfg.parametres["maladies"])
    if absentes:
        raise ValueError(f"Maladies absentes de config/parametres.yaml : {sorted(absentes)}")
    return brut


def format_long(brut: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """Passe d'une colonne par (maladie, année) à une ligne par (année, semaine, maladie)."""
    long = brut.melt(id_vars="Week", var_name="colonne", value_name="valeur_texte")
    parties = long["colonne"].str.extract(MOTIF_COLONNE)
    codes = {k: v["code"] for k, v in cfg.parametres["maladies"].items()}
    long = pd.DataFrame({
        "annee": parties["annee"].astype(int),
        "semaine": long["Week"].astype(int),
        "code_maladie": parties["maladie"].map(codes),
        "valeur_texte": long["valeur_texte"].str.strip(),
    })
    long["cas"] = pd.to_numeric(long["valeur_texte"], errors="coerce")  # '', 'N/A' -> NaN
    return long.sort_values(["code_maladie", "annee", "semaine"]).reset_index(drop=True)


def debut_semaine(annee: int, semaine: int) -> date:
    """Date de début (dimanche) d'une semaine de morbidité PIDSR.

    Le calendrier du DOH découpe l'année en semaines du dimanche au samedi. On approxime
    la semaine 1 par la semaine (dimanche → samedi) qui contient le 1er janvier ; cette date
    ne sert qu'à l'axe des graphiques, les calculs utilisent (année, semaine).
    """
    premier = date(annee, 1, 1)
    dimanche = premier - timedelta(days=(premier.weekday() + 1) % 7)
    return dimanche + timedelta(weeks=semaine - 1)


def creer_base(cfg: Config, long: pd.DataFrame) -> Path:
    """(Re)crée la base SQLite et y charge référentiel, population et observations brutes."""
    chemin = cfg.chemin(cfg.parametres["source"]["base_sql"])
    chemin.parent.mkdir(parents=True, exist_ok=True)
    pop = pd.read_csv(cfg.chemin(cfg.parametres["source"]["population"]))
    with closing(sqlite3.connect(chemin)) as con, con:
        con.executescript(cfg.chemin("sql/schema.sql").read_text(encoding="utf-8"))
        cfg.table_maladies.to_sql("maladies", con, if_exists="append", index=False)
        pop[["annee", "population", "source"]].to_sql("population", con, if_exists="append", index=False)
        long[["annee", "semaine", "code_maladie", "valeur_texte", "cas"]].to_sql("observations_brutes", con, if_exists="append", index=False)
    return chemin


def requetes_nommees(cfg: Config) -> dict[str, str]:
    """Découpe sql/requetes.sql en requêtes nommées (blocs « -- name: xxx »)."""
    texte = cfg.chemin("sql/requetes.sql").read_text(encoding="utf-8")
    blocs = re.split(r"^-- name:\s*(\w+)\s*$", texte, flags=re.M)
    return {blocs[i]: blocs[i + 1].strip() for i in range(1, len(blocs), 2)}


def executer_requete(cfg: Config, nom: str) -> pd.DataFrame:
    with closing(sqlite3.connect(cfg.chemin(cfg.parametres["source"]["base_sql"]))) as con:
        return pd.read_sql_query(requetes_nommees(cfg)[nom], con)
