"""Exécute toute l'analyse : import → SQL → contrôle qualité → nettoyage → indicateurs → signaux → rapports.

Usage :
    python -m surveillance                     # analyse complète, bulletin sur la dernière semaine
    python -m surveillance --semaine 2023-S30  # bulletin d'une semaine précise
"""
from __future__ import annotations

import argparse
import logging
import sqlite3
from contextlib import closing
import time

import numpy as np
import pandas as pd

from . import alertes, chargement, indicateurs, qualite, rapports
from .config import Config, charger_config

log = logging.getLogger("surveillance")


def contexte_bulletin(net, c2, canal, synth, cfg: Config, annee: int, semaine: int) -> dict:
    """Situation des 4 dernières semaines jusqu'à (annee, semaine) : cas, comparaison N-1 et canal, signaux actifs."""
    lib = cfg.libelles()
    fen = list(range(semaine - 3, semaine + 1))
    cur = net[(net["annee"] == annee) & net["semaine"].isin(fen)]
    prec = net[(net["annee"] == annee - 1) & net["semaine"].isin(fen)]
    can = canal[(canal["annee"] == annee) & canal["semaine"].isin(fen)]
    sig = c2[(c2["annee"] == annee) & c2["semaine"].isin(fen)]
    lignes = []
    for code in cfg.table_maladies["code"]:
        c = cur[cur["code_maladie"] == code]
        n = c["cas_ajustes"].sum(min_count=1)
        n_prec = prec.loc[prec["code_maladie"] == code, "cas_ajustes"].sum(min_count=1)
        attendu = can.loc[can["code_maladie"] == code, "canal_moyenne"].sum(min_count=1)
        lignes.append({"code": code, "libelle": lib[code], "cas": n, "cas_prec": n_prec,
                       "variation": (n / n_prec - 1) if n_prec and n_prec > 0 and not np.isnan(n) else np.nan,
                       "attendu": attendu, "rapport_attendu": n / attendu if attendu and attendu > 0 else np.nan,
                       "semaines_ok": int(c["statut"].isin(qualite.STATUTS_EXPLOITABLES).sum()),
                       "alertes_c2": int(sig.loc[sig["code_maladie"] == code, "alerte_c2"].sum()),
                       "alertes_canal": int(can.loc[can["code_maladie"] == code, "alerte_canal"].sum())})
    t = pd.DataFrame(lignes)
    messages = []
    actifs = t[(t["alertes_c2"] > 0) | (t["alertes_canal"] > 0)].sort_values("rapport_attendu", ascending=False)
    for r in actifs.itertuples():
        meth = " et ".join(x for x, v in [("EARS C2", r.alertes_c2), ("canal endémique", r.alertes_canal)] if v)
        comp = f", soit {r.rapport_attendu:.1f} fois le niveau attendu".replace(".", ",") if not np.isnan(r.rapport_attendu) else ""
        n_cas = f"{int(r.cas):,}".replace(",", "\u202f")
        messages.append(f"<b>{r.libelle}</b> : {n_cas} cas sur 4 semaines{comp} — signal {meth}.")
    hausse = t[(t["variation"] > 0.5) & (t["cas"] >= 20) & ~t["code"].isin(actifs["code"])]
    for r in hausse.itertuples():
        messages.append(f"<b>{r.libelle}</b> : hausse de {100 * r.variation:.0f} % par rapport à la même période de {annee - 1}, sans franchissement de seuil.")
    incomplet = t[t["semaines_ok"] < 4]
    if len(incomplet):
        messages.append(f"<b>Qualité</b> : {len(incomplet)} maladie(s) avec au moins une semaine manquante ou écartée sur la période ; interprétation prudente.")
    return {"annee": annee, "semaine": semaine, "periode": f"{annee}-S{fen[0]:02d} → {annee}-S{fen[-1]:02d}",
            "tableau": t.to_dict(orient="records"), "messages": messages}


def executer(semaine_bulletin: str | None = None, cfg: Config | None = None) -> dict:
    t0 = time.time()
    cfg = cfg or charger_config()
    R = cfg.racine
    for d in ["sorties", "docs", "figures", "data/processed"]:
        (R / d).mkdir(parents=True, exist_ok=True)

    log.info("1/7 Lecture du fichier source et chargement dans SQLite")
    long = chargement.format_long(chargement.lire_source(cfg), cfg)
    base = chargement.creer_base(cfg, long)

    log.info("2/7 Contrôle qualité")
    controle, journal = qualite.controler(long, cfg)

    log.info("3/7 Nettoyage")
    net = qualite.nettoyer(controle)
    with closing(sqlite3.connect(base)) as con, con:
        journal.to_sql("journal_qualite", con, if_exists="append", index=False)
        net[["annee", "semaine", "code_maladie", "cas", "cas_ajustes", "statut"]].to_sql("observations_nettoyees", con, if_exists="append", index=False)
    net.to_csv(R / "data/processed/observations_nettoyees.csv", index=False)
    journal.to_csv(R / "sorties/journal_qualite.csv", index=False)
    compl = qualite.completude(net)
    chargement.executer_requete(cfg, "completude_par_annee").to_csv(R / "sorties/completude_par_annee.csv", index=False)
    chargement.executer_requete(cfg, "anomalies_par_regle").to_csv(R / "sorties/anomalies_par_regle.csv", index=False)

    log.info("4/7 Indicateurs (population Banque mondiale)")
    pop = pd.read_csv(cfg.chemin(cfg.parametres["source"]["population"]))
    tot = indicateurs.evolution_vs_reference(indicateurs.totaux_annuels(net, pop))
    synth = indicateurs.tableau_synthese(tot, cfg)
    sais = indicateurs.saisonnalite(net, cfg.alertes["canal_endemique"]["annees_reference_exclues"])
    tot.to_csv(R / "sorties/indicateurs_annuels.csv", index=False)
    synth.to_csv(R / "sorties/synthese_par_maladie.csv", index=False)
    sais.to_csv(R / "sorties/saisonnalite.csv", index=False)
    chargement.executer_requete(cfg, "semaine_pic").to_csv(R / "sorties/semaine_pic.csv", index=False)

    log.info("5/7 Détection des signaux (EARS C2 et canal endémique)")
    c2 = alertes.ears_c2(net, cfg.alertes["ears_c2"])
    canal = alertes.canal_endemique(net, cfg.alertes["canal_endemique"])
    ep_c2, ep_canal = alertes.episodes(c2, "alerte_c2"), alertes.episodes(canal, "alerte_canal")
    validation = alertes.valider(c2, cfg)
    annees_canal = sorted(canal.loc[canal["canal_seuil"].notna(), "annee"].unique().tolist())
    comparaison = alertes.comparer(c2, canal, annees_canal)
    ep_c2.to_csv(R / "sorties/signaux_ears_c2.csv", index=False)
    ep_canal.to_csv(R / "sorties/signaux_canal_endemique.csv", index=False)
    validation.to_csv(R / "sorties/validation_evenements_2019.csv", index=False)
    comparaison.to_csv(R / "sorties/comparaison_methodes.csv", index=False)

    log.info("6/7 Figures")
    lib = cfg.libelles()
    ordre = list(cfg.table_maladies["code"])
    codes_src = {k: v["code"] for k, v in cfg.parametres["maladies"].items()}
    figs = {
        "qualite": rapports.fig_qualite(net, lib, ordre, R / "figures/01_qualite_des_donnees.png"),
        "series": rapports.fig_series(net, ["DENG", "SG", "ROUG", "TYPH", "LEPTO", "COQ"], lib, R / "figures/02_series_hebdomadaires.png"),
        "evolution": rapports.fig_evolution(synth, R / "figures/03_evolution_2023_vs_2019.png"),
        "validation": rapports.fig_validation(c2, cfg.parametres["evenements_reference"], codes_src, lib, R / "figures/04_validation_2019.png"),
        "methodes": rapports.fig_methodes(c2, canal, "COQ", 2023, lib["COQ"], R / "figures/05_comparaison_methodes_coqueluche_2023.png"),
    }

    log.info("7/7 Bulletin et tableau de bord")
    derniere = net[net["statut"] != "hors_periode"][["annee", "semaine"]].drop_duplicates().sort_values(["annee", "semaine"]).iloc[-1]
    if semaine_bulletin:
        a, s = semaine_bulletin.upper().split("-S")
        annee_b, sem_b = int(a), int(s)
    else:
        annee_b, sem_b = int(derniere["annee"]), int(derniere["semaine"])
    bull = contexte_bulletin(net, c2, canal, synth, cfg, annee_b, sem_b)
    resume_journal = journal.groupby(["regle", "action"]).size().rename("n").reset_index().sort_values("n", ascending=False)
    html = rapports.rendre(R, "bulletin.html.j2", b=bull, figs=figs, synth=synth.to_dict(orient="records"),
                           journal=resume_journal.to_dict(orient="records"), validation=validation.to_dict(orient="records"),
                           comparaison=comparaison.assign(libelle=comparaison["code_maladie"].map(lib)).to_dict(orient="records"),
                           p=cfg.parametres, n_valeurs=len(net[net["statut"] != "hors_periode"]))
    (R / "docs/bulletin.html").write_text(html, encoding="utf-8")
    data = rapports.donnees_dashboard(net, c2, canal, synth, ep_c2, ep_canal, compl, cfg)
    (R / "docs/index.html").write_text(rapports.rendre(R, "dashboard.html.j2", data_json=data), encoding="utf-8")
    (R / "docs/.nojekyll").touch()

    log.info("Terminé en %.1f s", time.time() - t0)
    return {"net": net, "journal": journal, "synthese": synth, "c2": c2, "canal": canal,
            "validation": validation, "comparaison": comparaison, "bulletin": bull}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="python -m surveillance", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--semaine", help="semaine du bulletin, format AAAA-Sxx (défaut : dernière semaine disponible)")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    executer(args.semaine)


if __name__ == "__main__":
    main()
