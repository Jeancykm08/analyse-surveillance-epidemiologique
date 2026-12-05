"""Chargement des paramètres et des chemins du projet."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import yaml

RACINE = Path(__file__).resolve().parents[2]


@dataclass
class Config:
    parametres: dict
    racine: Path = RACINE

    def chemin(self, relatif: str) -> Path:
        return self.racine / relatif

    @property
    def qc(self) -> dict:
        return self.parametres["controle_qualite"]

    @property
    def alertes(self) -> dict:
        return self.parametres["alertes"]

    @property
    def table_maladies(self) -> pd.DataFrame:
        """Une ligne par maladie : code, nom_source, libelle, groupe (dans l'ordre du fichier de config)."""
        lignes = [{"code": v["code"], "nom_source": k, "libelle": v["libelle"], "groupe": v["groupe"]}
                  for k, v in self.parametres["maladies"].items()]
        return pd.DataFrame(lignes)

    def libelles(self) -> dict[str, str]:
        return dict(zip(self.table_maladies["code"], self.table_maladies["libelle"]))


def charger_config(racine: Path = RACINE) -> Config:
    texte = (racine / "config" / "parametres.yaml").read_text(encoding="utf-8")
    return Config(parametres=yaml.safe_load(texte), racine=racine)
