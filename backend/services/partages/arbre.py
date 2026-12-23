"""
Partages & droits › Arborescence cible — l'arbre que la fenêtre « Voir l'arbre » montre en grand, et son PDF
(demande de Thomas du 23/12/2026 : « une arborescence visuelle, dans une fenêtre, la page floutée derrière,
un X pour fermer et un bouton qui génère le PDF » ; le PDF ne contient que l'arbre).

L'arbre, c'est la cible telle que les règles et l'IA la proposent : les partages dans l'ordre de la feuille de
route, regroupés par domaine (famille, pro, système, sauvegardes, DSM), puis leurs dossiers de premier niveau.
Le validé et le « à décider » y sont ; le refusé n'est pas dans la cible, il est seulement compté.

Fonctions PURES (testables sans base) ; le PDF lui-même passe par `export_service.rendre_pdf`, comme la feuille
de route. Rien n'est appliqué au NAS.
"""

from __future__ import annotations

from datetime import datetime

from services.partages.sorties import Cible
from utils.fuseau import fuseau_local, maintenant_local

ORDRE_DOMAINES = ("fam", "pro", "sys", "bkp", "systeme")
LIBELLE_DOMAINE = {"fam": "Famille", "pro": "Pro", "sys": "Système", "bkp": "Sauvegardes", "systeme": "DSM / paquets"}
LIBELLE_ACTION = {"renommer": "à renommer", "deplacer": "à déplacer", "garder": "inchangé", "creer": "à créer", "trier": "à trier"}
LIBELLE_STATUT = {"proposee": "à décider", "validee": "validé"}


def _reprise(r: dict) -> str:
    return f"{r['partage']}/{r['dossier']}" if r.get("dossier") else str(r.get("partage"))


def construire(c: Cible) -> dict:
    """L'arbre : {"hote", "domaines": [{"code", "libelle", "partages": [...]}], "compte": {validee, proposee}, "refuses"}.
    Un partage : {"nom", "action", "statut", "description", "reprend": [str], "dossiers": [{"nom", "statut", "reprend"}]}."""
    dossiers: dict[int, list] = {}
    for d in c.dossiers:
        dossiers.setdefault(d.partage_id, []).append(d)
    domaines: dict[str, list[dict]] = {code: [] for code in ORDRE_DOMAINES}
    compte = {"validee": 0, "proposee": 0}
    refuses = 0
    for p in c.partages:                                  # déjà dans l'ordre de la feuille de route (ordre, nom)
        if p.statut == "refusee":
            refuses += 1
            continue
        compte[p.statut] = compte.get(p.statut, 0) + 1
        enfants = []
        for d in dossiers.get(p.id, []):
            if d.statut == "refusee":
                refuses += 1
                continue
            compte[d.statut] = compte.get(d.statut, 0) + 1
            enfants.append({"nom": d.nom, "statut": d.statut, "reprend": [_reprise(r) for r in (d.reprend or []) if isinstance(r, dict)]})
        domaines.setdefault(p.domaine, []).append({
            "nom": p.nom, "action": p.action, "statut": p.statut, "description": p.description,
            "reprend": [_reprise(r) for r in (p.reprend or []) if isinstance(r, dict)], "dossiers": enfants})
    hote = (c.releve_resume or {}).get("hostname") or "NAS-MATO"
    return {"hote": hote, "compte": compte, "refuses": refuses,
            "domaines": [{"code": code, "libelle": LIBELLE_DOMAINE.get(code, code), "partages": ps}
                         for code, ps in domaines.items() if ps]}


def dessin(a: dict) -> list[str]:
    """L'arbre dessiné avec des traits (│ ├── └──), comme `tree` : ce que Thomas voulait voir dans le PDF (« mode graphique »,
    23/12). Une ligne par nœud : le NAS, les domaines, les partages [action · statut] ← ce qu'ils reprennent, les dossiers."""
    lignes = [f"\\\\{a['hote']}"]
    doms = a["domaines"]
    for i, dom in enumerate(doms):
        fin_dom = i == len(doms) - 1
        lignes.append(f"{'└── ' if fin_dom else '├── '}{dom['libelle'].upper()}  ({len(dom['partages'])})")
        pre = "    " if fin_dom else "│   "
        for j, p in enumerate(dom["partages"]):
            fin_p = j == len(dom["partages"]) - 1
            etat = f"  [{LIBELLE_ACTION.get(p['action'], p['action'])} · {LIBELLE_STATUT.get(p['statut'], p['statut'])}]"
            reprend = f"  ← {', '.join(p['reprend'])}" if p["reprend"] else ""
            lignes.append(f"{pre}{'└── ' if fin_p else '├── '}{p['nom']}{etat}{reprend}")
            pre2 = pre + ("    " if fin_p else "│   ")
            if p["description"]:
                lignes.append(f"{pre2}{'│   ' if p['dossiers'] else '    '}« {p['description']} »")
            for k, d in enumerate(p["dossiers"]):
                fin_d = k == len(p["dossiers"]) - 1
                suite = f"  ← {', '.join(d['reprend'])}" if d["reprend"] else ""
                lignes.append(f"{pre2}{'└── ' if fin_d else '├── '}{d['nom']}  [{LIBELLE_STATUT.get(d['statut'], d['statut'])}]{suite}")
    return lignes


def markdown(c: Cible, auteur: str | None, quand: datetime | None = None) -> str:
    """L'arbre seul, dessiné (bloc à chasse fixe), avec son en-tête : c'est ce que le PDF rend."""
    a = construire(c)
    quand = quand or maintenant_local()
    # Pas de `\\\\HOTE` dans un titre Markdown : la barre oblique inverse y est un caractère d'échappement ; le chemin UNC
    # va entre apostrophes inversées (ou dans le bloc dessiné), où rien n'est interprété.
    lignes = [f"# Arborescence cible — {a['hote']}", "",
              f"Serveur : `\\\\{a['hote']}` · générée par Matothèque le {quand.astimezone(fuseau_local()).strftime('%d/%m/%Y à %H:%M')}"
              + (f" pour {auteur}" if auteur else "") + ".",
              f"Partages et dossiers : **{a['compte']['validee']}** validé(s) · {a['compte']['proposee']} encore à décider"
              + (f" · {a['refuses']} refusé(s), hors de l'arbre." if a["refuses"] else "."),
              "", "> La cible telle que le gabarit, les règles et l'IA locale la proposent. Rien n'est appliqué au NAS :",
              "> la feuille de route (volet Sorties) donne les gestes, dans l'ordre.", ""]
    if not a["domaines"]:
        lignes += ["*Aucun partage dans la cible : charger le gabarit, ou « Proposer » après un relevé.*", ""]
        return "\n".join(lignes)
    lignes += ["```text", *dessin(a), "```", "",
               "Lecture : `├──` / `└──` = contenu du nœud au-dessus ; `[action · statut]` ; `←` = ce que la cible reprend de l'actuel.", ""]
    return "\n".join(lignes)
