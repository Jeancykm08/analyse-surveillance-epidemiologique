"""Figures (README, bulletin), bulletin HTML et données du tableau de bord interactif."""
from __future__ import annotations

import base64
import io
import json
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from jinja2 import Environment, FileSystemLoader, select_autoescape  # noqa: E402
from matplotlib.colors import ListedColormap  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

from . import __version__  # noqa: E402
from .chargement import debut_semaine  # noqa: E402

# Palette : bleu = série principale, orange = 2e série, statuts réservés aux états qualité / alertes
BLEU, BLEU_CLAIR, ORANGE, AQUA = "#257de0", "#9dc8f7", "#f47230", "#00b894"
CRITIQUE, SERIEUX, VIGILANCE = "#dc3c3d", "#f18a59", "#fbb315"
TEXTE, TEXTE2, GRILLE = "#191919", "#666666", "#eeeeee"

STATUTS = [  # (statut, libellé, couleur) — ordre de la légende
    ("valide", "Valeur retenue", BLEU_CLAIR),
    ("atypique_a_verifier", "Atypique (conservée, à vérifier)", VIGILANCE),
    ("rattrapage_lisse", "Pic de rattrapage (moyenné)", SERIEUX),
    ("creux_compense", "Creux compensé (moyenné)", "#f7c6a9"),
    ("zero_suspect", "Zéro isolé suspect (écarté)", "#b0413e"),
    ("copie_annee_precedente", "Copie de l'année précédente (écartée)", CRITIQUE),
    ("negatif", "Valeur négative (écartée)", "#7a1f1f"),
    ("non_rapporte", "Non rapportée", "#e3e3e3"),
    ("non_disponible", "Non disponible (N/A)", "#9e9e9e"),
    ("hors_periode", "Hors période", "#ffffff"),
]

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": "#bbbbbb", "axes.labelcolor": TEXTE2, "xtick.color": TEXTE2, "ytick.color": TEXTE2,
                     "axes.titleweight": "bold", "axes.titlesize": 10, "axes.titlecolor": TEXTE, "axes.titlelocation": "left"})


def _sauver(fig, chemin: Path | None) -> str:
    """Enregistre la figure (PNG) si un chemin est donné et renvoie aussi une version base64 pour le HTML."""
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
    if chemin is not None:
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_bytes(buf.getvalue())
    plt.close(fig)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def _dates(df: pd.DataFrame) -> pd.Series:
    return pd.to_datetime([debut_semaine(a, s) for a, s in zip(df["annee"], df["semaine"])])


def fig_qualite(net: pd.DataFrame, libelles: dict, ordre: list[str], chemin: Path | None = None) -> str:
    """Carte de chaleur : statut qualité de chaque valeur (maladie × semaine)."""
    codes = {s: i for i, (s, _, _) in enumerate(STATUTS)}
    d = net.assign(t=(net["annee"] - net["annee"].min()) * 52 + net["semaine"] - 1)
    mat = d.pivot(index="code_maladie", columns="t", values="statut").reindex(ordre).replace(codes).astype(float)
    fig, ax = plt.subplots(figsize=(11, 6.2))
    ax.imshow(mat.to_numpy(), aspect="auto", interpolation="nearest",
              cmap=ListedColormap([c for _, _, c in STATUTS]), vmin=-0.5, vmax=len(STATUTS) - 0.5)
    ax.set_yticks(range(len(ordre)), [libelles[c] for c in ordre], fontsize=8)
    annees = sorted(net["annee"].unique())
    ax.set_xticks([i * 52 + 26 for i in range(len(annees))], annees)
    for i in range(1, len(annees)):
        ax.axvline(i * 52 - 0.5, color="#ffffff", lw=2)
    ax.tick_params(length=0)
    ax.spines[:].set_visible(False)
    ax.set_title("Statut qualité de chaque valeur hebdomadaire (1 colonne = 1 semaine)")
    ax.legend(handles=[Patch(facecolor=c, edgecolor="#cccccc", label=l) for s, l, c in STATUTS if s != "hors_periode"],
              loc="upper center", bbox_to_anchor=(0.5, -0.07), ncol=4, frameon=False, fontsize=8)
    return _sauver(fig, chemin)


def fig_evolution(synth: pd.DataFrame, chemin: Path | None = None) -> str:
    """Rapport d'incidence 2023 / 2019 par maladie (échelle logarithmique, 1 = pas de changement)."""
    d = synth.dropna(subset=["rapport_2023_2019"]).sort_values("rapport_2023_2019")
    fig, ax = plt.subplots(figsize=(8, 6))
    couleurs = [ORANGE if r > 1 else BLEU for r in d["rapport_2023_2019"]]
    ax.barh(d["libelle"], d["rapport_2023_2019"], color=couleurs, height=0.65, left=0)
    ax.set_xscale("log")
    ax.axvline(1, color=TEXTE2, lw=1)
    for y, r in enumerate(d["rapport_2023_2019"]):
        ax.text(r * (1.08 if r > 1 else 0.92), y, f"×{r:.2f}".replace(".", ","), va="center",
                ha="left" if r > 1 else "right", fontsize=8, color=TEXTE)
    ax.set_xlim(0.02, 15)
    ax.xaxis.grid(True, color=GRILLE); ax.set_axisbelow(True)
    ax.set_xlabel("Incidence annualisée 2023 / incidence 2019 (échelle log)")
    ax.set_title("Évolution 2023 par rapport à 2019 (avant COVID-19)")
    fig.text(0.01, -0.02, "Orange : hausse ; bleu : baisse. L'hépatite virale aiguë n'était pas publiée en 2019.", color=TEXTE2, fontsize=8)
    return _sauver(fig, chemin)


def fig_validation(c2: pd.DataFrame, evenements: list[dict], codes: dict, libelles: dict, chemin: Path | None = None) -> str:
    """Les alertes EARS C2 face aux déclarations officielles de 2019 (rougeole, dengue)."""
    fig, axes = plt.subplots(1, len(evenements), figsize=(11, 3.8))
    for ax, ev in zip(np.atleast_1d(axes), evenements):
        code = codes[ev["maladie"]]
        g = c2[(c2["code_maladie"] == code) & (c2["annee"] == ev["annee"])].sort_values("semaine")
        ax.bar(g["semaine"], g["cas_ajustes"], color=BLEU_CLAIR, width=0.8, label="Cas notifiés (ajustés)")
        ax.plot(g["semaine"], g["seuil_c2"], color=TEXTE2, lw=1.2, ls="--", label="Seuil C2")
        a = g[g["alerte_c2"]]
        ax.scatter(a["semaine"], a["cas_ajustes"], color=CRITIQUE, s=28, zorder=3, label="Alerte C2")
        ax.axvline(ev["semaine_annonce"], color=ORANGE, lw=2)
        ax.text(ev["semaine_annonce"] + 0.6, ax.get_ylim()[1] * 0.92, ev.get("libelle_court", "annonce officielle"), color=ORANGE, fontsize=8, va="top")
        ax.set_title(f"{libelles[code]} {ev['annee']}")
        ax.set_xlabel("Semaine"); ax.set_ylabel("cas")
        ax.yaxis.grid(True, color=GRILLE); ax.set_axisbelow(True)
    np.atleast_1d(axes)[0].legend(frameon=False, fontsize=8, loc="upper right")
    fig.tight_layout()
    return _sauver(fig, chemin)


def fig_methodes(c2: pd.DataFrame, canal: pd.DataFrame, code: str, annee: int, libelle: str, chemin: Path | None = None) -> str:
    """Deux méthodes, deux logiques : seuil glissant C2 et canal endémique, sur une même série."""
    g = c2[(c2["code_maladie"] == code) & (c2["annee"] == annee)].merge(
        canal[["code_maladie", "annee", "semaine", "canal_seuil", "alerte_canal", "annees_reference"]], on=["code_maladie", "annee", "semaine"])
    fig, ax = plt.subplots(figsize=(9, 3.6))
    ax.bar(g["semaine"], g["cas_ajustes"], color=BLEU_CLAIR, width=0.8, label="Cas notifiés")
    ax.plot(g["semaine"], g["seuil_c2"], color=BLEU, lw=1.6, label="Seuil EARS C2 (7 semaines récentes)")
    ax.plot(g["semaine"], g["canal_seuil"], color=ORANGE, lw=1.6, label=f"Canal endémique (réf. {g['annees_reference'].iloc[0]})")
    for col, coul, dy, lab in [("alerte_c2", BLEU, 1.12, "C2"), ("alerte_canal", ORANGE, 1.24, "Canal")]:
        a = g[g[col]]
        ax.scatter(a["semaine"], np.full(len(a), g["cas_ajustes"].max() * dy), marker="v", color=coul, s=30, label=f"Semaine en alerte ({lab})")
    ax.set_title(f"{libelle} {annee} : deux méthodes de détection")
    ax.set_xlabel("Semaine"); ax.set_ylabel("cas")
    ax.yaxis.grid(True, color=GRILLE); ax.set_axisbelow(True)
    ax.legend(frameon=False, fontsize=8, ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.18))
    return _sauver(fig, chemin)


def fig_series(net: pd.DataFrame, codes: list[str], libelles: dict, chemin: Path | None = None) -> str:
    """Petits multiples : cas hebdomadaires 2019-2023 des principales maladies (trous = données manquantes)."""
    fig, axes = plt.subplots(len(codes), 1, figsize=(10, 1.7 * len(codes)), sharex=True)
    for ax, code in zip(axes, codes):
        g = net[(net["code_maladie"] == code) & (net["statut"] != "hors_periode")].sort_values(["annee", "semaine"])
        ax.plot(_dates(g), g["cas_ajustes"], color=BLEU, lw=1.2)
        ax.set_title(libelles[code], fontsize=9)
        ax.yaxis.grid(True, color=GRILLE); ax.set_axisbelow(True)
    axes[-1].xaxis.set_major_locator(mdates.YearLocator()); axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    fig.text(0.01, -0.01, "Cas hebdomadaires ajustés (rattrapages répartis). Les interruptions correspondent aux semaines non publiées (notamment 2020).",
             color=TEXTE2, fontsize=8)
    fig.tight_layout()
    return _sauver(fig, chemin)


# --------------------------------------------------------------------------- HTML
def _env(racine: Path) -> Environment:
    env = Environment(loader=FileSystemLoader(racine / "templates"), autoescape=select_autoescape(["html"]))
    vide = lambda v: v is None or (isinstance(v, float) and np.isnan(v))  # noqa: E731
    env.filters["n"] = lambda v: "–" if vide(v) else f"{v:,.0f}".replace(",", " ")
    env.filters["d1"] = lambda v: "–" if vide(v) else f"{v:,.1f}".replace(",", " ").replace(".", ",")
    env.filters["d2"] = lambda v: "–" if vide(v) else f"{v:.2f}".replace(".", ",")
    env.filters["pct"] = lambda v: "–" if vide(v) else f"{100 * v:.0f} %"
    return env


def rendre(racine: Path, gabarit: str, **ctx) -> str:
    return _env(racine).get_template(gabarit).render(**ctx, version=__version__, genere_le=datetime.now().strftime("%d/%m/%Y %H:%M"))


def donnees_dashboard(net, c2, canal, synth, ep_c2, ep_canal, compl, cfg) -> str:
    """JSON compact (agrégé, aucune donnée individuelle) consommé par docs/index.html."""
    d = net[net["statut"] != "hors_periode"].merge(
        c2[["code_maladie", "annee", "semaine", "seuil_c2", "alerte_c2"]], on=["code_maladie", "annee", "semaine"], how="left").merge(
        canal[["code_maladie", "annee", "semaine", "canal_seuil", "alerte_canal"]], on=["code_maladie", "annee", "semaine"], how="left")
    d = d.sort_values(["code_maladie", "annee", "semaine"])
    arr = lambda s: [None if (v is None or (isinstance(v, float) and np.isnan(v))) else round(float(v), 1) for v in s]  # noqa: E731
    tm = cfg.table_maladies.set_index("code")
    out = {"maladies": [{"code": c, "libelle": tm.loc[c, "libelle"], "groupe": tm.loc[c, "groupe"]} for c in tm.index],
           "statuts": [{"code": s, "libelle": l, "couleur": c} for s, l, c in STATUTS], "series": {}, "synthese": {}, "episodes": {}}
    for code, g in d.groupby("code_maladie"):
        out["series"][code] = {"annee": g["annee"].tolist(), "semaine": g["semaine"].tolist(),
                               "date": [debut_semaine(a, s).isoformat() for a, s in zip(g["annee"], g["semaine"])],
                               "cas_bruts": arr(pd.to_numeric(g["valeur_texte"], errors="coerce")), "cas": arr(g["cas_ajustes"]),
                               "statut": g["statut"].tolist(), "seuil_c2": arr(g["seuil_c2"]), "alerte_c2": g["alerte_c2"].fillna(False).astype(bool).tolist(),
                               "canal_seuil": arr(g["canal_seuil"]), "alerte_canal": g["alerte_canal"].fillna(False).astype(bool).tolist()}
    for r in synth.itertuples():
        out["synthese"][r.code_maladie] = {a: {"cas": None if np.isnan(getattr(r, f"cas_{a}")) else int(getattr(r, f"cas_{a}")),
                                              "inc": None if np.isnan(getattr(r, f"inc_{a}")) else round(float(getattr(r, f"inc_{a}")), 2),
                                              "compl": round(float(compl.loc[r.code_maladie, a]), 3)} for a in range(2019, 2024)}
    for code in tm.index:
        lst = []
        for nom, ep in [("C2", ep_c2), ("Canal", ep_canal)]:
            for e in ep[ep["code_maladie"] == code].itertuples():
                lst.append({"methode": nom, "debut": e.debut, "fin": e.fin, "semaines": int(e.semaines_en_alerte), "pic": round(float(e.pic_cas), 0)})
        out["episodes"][code] = sorted(lst, key=lambda x: x["debut"], reverse=True)
    return json.dumps(out, ensure_ascii=False)
