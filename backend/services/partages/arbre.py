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

from datetime import datetime, timezone

from services.partages.sorties import Cible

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


def markdown(c: Cible, auteur: str | None, quand: datetime | None = None) -> str:
    """L'arbre seul, en Markdown (listes imbriquées) : c'est ce que le PDF rend."""
    a = construire(c)
    quand = quand or datetime.now(timezone.utc)
    # Pas de `\\\\HOTE` dans un titre Markdown : la barre oblique inverse y est un caractère d'échappement ; le chemin UNC
    # va entre apostrophes inversées, où rien n'est interprété. Les sous-listes veulent QUATRE espaces (python-markdown).
    lignes = [f"# Arborescence cible — {a['hote']}", "",
              f"Serveur : `\\\\{a['hote']}` · générée par Matothèque le {quand.astimezone().strftime('%d/%m/%Y à %H:%M')}"
              + (f" pour {auteur}" if auteur else "") + ".",
              f"Partages et dossiers : **{a['compte']['validee']}** validé(s) · {a['compte']['proposee']} encore à décider"
              + (f" · {a['refuses']} refusé(s), hors de l'arbre." if a["refuses"] else "."),
              "", "> La cible telle que le gabarit, les règles et l'IA locale la proposent. Rien n'est appliqué au NAS :",
              "> la feuille de route (volet Sorties) donne les gestes, dans l'ordre.", ""]
    if not a["domaines"]:
        lignes += ["*Aucun partage dans la cible : charger le gabarit, ou « Proposer » après un relevé.*", ""]
    for dom in a["domaines"]:
        lignes += [f"## {dom['libelle']} ({len(dom['partages'])})", ""]
        for p in dom["partages"]:
            detail = [LIBELLE_ACTION.get(p["action"], p["action"]), LIBELLE_STATUT.get(p["statut"], p["statut"])]
            if p["reprend"]:
                detail.append("reprend " + ", ".join(p["reprend"]))
            lignes.append(f"- **{p['nom']}** — " + " · ".join(detail))
            if p["description"]:
                lignes.append(f"    *{p['description']}*")
            for d in p["dossiers"]:
                suite = f" ({', '.join(d['reprend'])})" if d["reprend"] else ""
                lignes.append(f"    - {d['nom']} — {LIBELLE_STATUT.get(d['statut'], d['statut'])}{suite}")
        lignes.append("")
    return "\n".join(lignes)
