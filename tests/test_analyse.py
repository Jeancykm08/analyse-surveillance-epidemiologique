"""Tests automatisés : chargement, contrôle qualité, indicateurs, détection des signaux et pipeline complet."""
import shutil
from datetime import date

import numpy as np
import pandas as pd
import pytest

from surveillance import alertes, chargement, indicateurs, qualite
from surveillance.config import charger_config


@pytest.fixture(scope="module")
def cfg():
    return charger_config()


@pytest.fixture(scope="module")
def long(cfg):
    return chargement.format_long(chargement.lire_source(cfg), cfg)


def serie(valeurs, code="DENG", annee=2022, debut=1):
    """Fabrique une petite série au format long à partir d'une liste de valeurs texte."""
    v = [str(x) for x in valeurs]
    df = pd.DataFrame({"annee": annee, "semaine": range(debut, debut + len(v)), "code_maladie": code, "valeur_texte": v})
    df["cas"] = pd.to_numeric(df["valeur_texte"], errors="coerce")
    return df


# --- Chargement --------------------------------------------------------------------------------
def test_fichier_source_intact(long):
    """Le fichier source correspond exactement au classeur publié (5 200 cellules, total contrôlé)."""
    assert len(long) == 52 * 20 * 5
    assert long["code_maladie"].nunique() == 20
    assert long["cas"].sum() == 1_795_580
    assert (long["valeur_texte"] == "N/A").sum() == 104


def test_debut_semaine_calendrier_dimanche():
    assert chargement.debut_semaine(2023, 1) == date(2023, 1, 1)   # 1er janvier 2023 = dimanche
    assert chargement.debut_semaine(2023, 2) == date(2023, 1, 8)
    assert chargement.debut_semaine(2020, 1).weekday() == 6


def test_requetes_sql_disponibles(cfg):
    noms = chargement.requetes_nommees(cfg)
    assert {"completude_par_annee", "totaux_annuels", "anomalies_par_regle", "semaine_pic"} <= set(noms)


# --- Contrôle qualité --------------------------------------------------------------------------
def test_statuts_de_base(cfg):
    df = serie([100, "", "N/A", -40, 100, 100, 100, 100, 100, 100, 100, 100])
    df.loc[11, "valeur_texte"], df.loc[11, "cas"] = "", np.nan   # dernière semaine vide = fin des données
    res, journal = qualite.controler(df, cfg)
    st = res.set_index("semaine")["statut"]
    assert st[2] == "non_rapporte" and st[3] == "non_disponible" and st[4] == "negatif" and st[12] == "hors_periode"
    assert "valeur négative (différence de cumuls)" in set(journal["regle"])


def test_double_declaration_moyennee_total_conserve(cfg):
    """Pic suivi d'un creux (double déclaration) : les deux semaines sont moyennées, le total ne change pas."""
    valeurs = [1000, 1100, 950, 1050, 2000, 30, 1000, 980, 1020, 1010]
    res, _ = qualite.controler(serie(valeurs), cfg)
    net = qualite.nettoyer(res)
    st = net.set_index("semaine")["statut"]
    assert st[5] == "rattrapage_lisse" and st[6] == "creux_compense"
    assert net.set_index("semaine").loc[[5, 6], "cas_ajustes"].tolist() == [1015.0, 1015.0]
    assert net["cas"].sum() == net["cas_ajustes"].sum() == sum(valeurs)


def test_zero_isole_ecarte(cfg):
    res, _ = qualite.controler(serie([500, 520, 480, 0, 510, 495, 505, 490]), cfg)
    net = qualite.nettoyer(res)
    ligne = net[net["semaine"] == 4].iloc[0]
    assert ligne["statut"] == "zero_suspect" and np.isnan(ligne["cas"])


def test_copie_annee_precedente(cfg):
    """Une semaine identique à l'année précédente pour de nombreuses maladies est écartée."""
    lignes = []
    for k in range(15):
        lignes += [{"annee": 2019, "semaine": 6, "code_maladie": f"M{k}", "valeur_texte": str(10 + k)},
                   {"annee": 2020, "semaine": 6, "code_maladie": f"M{k}", "valeur_texte": str(10 + k)}]
    df = pd.DataFrame(lignes)
    df["cas"] = df["valeur_texte"].astype(float)
    copies = qualite.semaines_copiees(df, cfg.qc["seuil_copie_maladies"])
    assert list(zip(copies["annee"], copies["semaine"])) == [(2020, 6)]


def test_donnees_reelles_copies_2020_detectees(cfg, long):
    res, _ = qualite.controler(long, cfg)
    copies = res[res["statut"] == "copie_annee_precedente"]
    assert set(zip(copies["annee"], copies["semaine"])) == {(2020, 6), (2020, 7)}


# --- Indicateurs -------------------------------------------------------------------------------
def test_incidence_annualisee():
    net = pd.DataFrame({"code_maladie": "X", "annee": 2022, "semaine": [1, 2], "cas": [10.0, 30.0],
                        "cas_ajustes": [10.0, 30.0], "statut": "valide"})
    pop = pd.DataFrame({"annee": [2022], "population": [1_000_000]})
    t = indicateurs.totaux_annuels(net, pop).iloc[0]
    assert t["cas"] == 40 and t["incidence_100k"] == pytest.approx(4.0)
    assert t["incidence_annualisee_100k"] == pytest.approx(20 * 52 / 1e6 * 1e5)


# --- Détection des signaux ---------------------------------------------------------------------
def _net(valeurs, annee=2022):
    return pd.DataFrame({"code_maladie": "X", "annee": annee, "semaine": range(1, len(valeurs) + 1),
                         "cas_ajustes": np.array(valeurs, dtype=float), "statut": "valide"})


def test_ears_c2_detecte_une_rupture(cfg):
    valeurs = [20, 22, 19, 21, 20, 23, 18, 21, 20, 22, 60, 21]
    res = alertes.ears_c2(_net(valeurs), cfg.alertes["ears_c2"])
    assert res.loc[res["alerte_c2"], "semaine"].tolist() == [11]


def test_ears_c2_ignore_les_tres_petits_effectifs(cfg):
    valeurs = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 3, 0]
    assert not alertes.ears_c2(_net(valeurs), cfg.alertes["ears_c2"])["alerte_c2"].any()


def test_canal_endemique_exclut_les_annees_covid(cfg):
    base = [_net([30] * 20, a) for a in (2019, 2020, 2021)]
    base[1]["cas_ajustes"] = 1000.0                      # 2020 aberrante : ne doit pas servir de référence
    test = _net([30] * 9 + [90] + [30] * 10, 2022)
    res = alertes.canal_endemique(pd.concat(base + [test]), cfg.alertes["canal_endemique"])
    r22 = res[res["annee"] == 2022]
    assert set(r22["annees_reference"]) == {"2019"}
    assert r22.loc[r22["alerte_canal"], "semaine"].tolist() == [10]


def test_episodes_regroupe_les_semaines_consecutives():
    s = pd.DataFrame({"code_maladie": "X", "annee": 2022, "semaine": [3, 4, 6, 10], "cas_ajustes": [5, 9, 7, 4], "a": True})
    e = alertes.episodes(s, "a")
    assert e[["debut", "fin", "semaines_en_alerte"]].values.tolist() == [["2022-S03", "2022-S06", 3], ["2022-S10", "2022-S10", 1]]


# --- Bout en bout ------------------------------------------------------------------------------
def test_pipeline_complet(cfg, tmp_path):
    """Exécute toute l'analyse dans une copie isolée et vérifie les résultats clés."""
    from surveillance.pipeline import executer

    for d in ["config", "templates", "sql", "data/raw"]:
        shutil.copytree(cfg.racine / d, tmp_path / d)
    res = executer(cfg=charger_config(tmp_path))
    for f in ["docs/index.html", "docs/bulletin.html", "data/processed/surveillance.db", "sorties/journal_qualite.csv",
              "figures/01_qualite_des_donnees.png"]:
        assert (tmp_path / f).exists(), f
    net = res["net"]
    assert net["cas"].sum() == pytest.approx(net["cas_ajustes"].sum())          # le lissage conserve les totaux
    dengue = res["validation"].set_index("code_maladie").loc["DENG"]
    assert dengue["avance_semaines"] > 0                                         # dengue 2019 détectée avant l'alerte nationale
    assert res["bulletin"]["semaine"] == 43 and res["bulletin"]["annee"] == 2023
