"""
Gabarit du 13/11 — le plan NAS étudié à la main, chargé comme première proposition (D7)
=========================================================================================
Source : docs/plan-reorganisation-nas-mato.md, § 4.2 (groupes), § 4.3 (matrice des droits), § 5.2
(correspondance des partages) et § 6.2 (lecteurs sur `homes`). On ne repart pas de zéro : ces lignes arrivent
`par=gabarit`, `statut=proposee`, et Thomas les valide, les refuse ou les corrige dans Rangement › Partages & droits.

`charger` est idempotent : une ligne déjà là est mise à jour si elle est encore une proposition du gabarit,
et laissée telle quelle si elle a été décidée (`validee`, `refusee`) ou corrigée (`par=humain`).
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.partages_cible import DroitCible, GroupeCible, LecteurCible, PartageCible, PartageCibleDossier

SOURCE = "plan NAS du 13/11/2026"
NAS = r"\\NAS-MATO"
_PERSONNE = "Tom"   # les lecteurs cités par le plan sont ceux du poste de Thomas (D3 : déclarés à la main, à corriger)


def _r(section: str, texte: str) -> str:
    return f"{SOURCE}, {section} : {texte}"


# ─── § 5.2 Partages cibles — (nom, domaine, action, reprend, dépendances, ordre, raison, propriétaire) ───
PARTAGES: list[dict] = [
    dict(nom="fam-documents", domaine="fam", action="renommer", ordre=10, proprietaire="famille",
         reprend=[{"partage": "Partage-Nas-Mato", "dossier": None}, {"partage": "homes", "dossier": "Tom"}],
         dependances="GED (1 921 fiches), lecteur T: ; homes/Tom : GED (~132 000 fiches), Google Drive synchronisé",
         raison=_r("§ 5.2", "renommer Partage-Nas-Mato ; y déplacer homes/Tom hors Photos (perso)")),
    dict(nom="pro-agesti", domaine="pro", action="deplacer", ordre=40, proprietaire="Tom",
         reprend=[{"partage": "homes", "dossier": "Tom/[01.Agesti]"}],
         dependances="GED, Google Drive synchronisé",
         raison=_r("§ 5.2", "homes/Tom/[01.Agesti] devient un partage pro")),
    dict(nom="fam-a-trier", domaine="fam", action="trier", ordre=50, proprietaire="tclement",
         reprend=[{"partage": "homes", "dossier": "tclement/0-Trier-hdd-1TB"}],
         dependances="GED (~51 500 fiches)",
         raison=_r("§ 5.2", "temporaire : déplacer, puis trier (ou Bkp)")),
    dict(nom="fam-associations", domaine="fam", action="renommer", ordre=11, proprietaire="famille",
         reprend=[{"partage": "Associations", "dossier": None}], dependances="lecteur X:",
         raison=_r("§ 5.2", "renommer Associations (ou fusionner avec Formation) ; retirer everyone")),
    dict(nom="fam-formation", domaine="fam", action="renommer", ordre=12, proprietaire="famille",
         reprend=[{"partage": "Formation", "dossier": None}], dependances="lecteur X:",
         raison=_r("§ 5.2", "renommer Formation (ou fusionner avec Associations) ; retirer everyone")),
    dict(nom="pro-geco", domaine="pro", action="renommer", ordre=30, proprietaire="Tom",
         reprend=[{"partage": "Partage-Geco", "dossier": None}],
         dependances="Hybrid Share, geco-depot, lecteur K:",
         raison=_r("§ 5.2", "renommer Partage-Geco ; sortir Valheim* et l'installeur")),
    dict(nom="pro-rapports", domaine="pro", action="renommer", ordre=31, proprietaire="Tom",
         reprend=[{"partage": "Rapport-PDF", "dossier": None}],
         dependances="licitis, Matothèque, lecteur P:",
         raison=_r("§ 5.2", "renommer Rapport-PDF avec licitis et Matothèque")),
    dict(nom="sys-logitheque", domaine="sys", action="renommer", ordre=13, proprietaire="Tom",
         reprend=[{"partage": "Applications", "dossier": None}], dependances="lecteur O:",
         raison=_r("§ 5.2", "renommer Applications ; vider tmp, scoped_dir*, A trier")),
    dict(nom="sys-scripts", domaine="sys", action="renommer", ordre=20, proprietaire="tclement",
         reprend=[{"partage": "script", "dossier": None}], dependances="tâches planifiées DSM (annexe B)",
         raison=_r("§ 5.2", "renommer script si aucune tâche planifiée ne l'appelle")),
    dict(nom="bkp-divers", domaine="bkp", action="trier", ordre=60, proprietaire="tclement",
         reprend=[{"partage": "Bkp", "dossier": None}], dependances="srvbck, proxmoxback, Hyper Backup",
         raison=_r("§ 5.2", "trier Bkp (2024-09-22, old-glpi, vps-inonos…), puis éclater par origine")),
    dict(nom="sys-ha-data", domaine="sys", action="renommer", ordre=90, proprietaire="Home Assistant",
         reprend=[{"partage": "HA-Data", "dossier": None}], dependances="Home Assistant",
         raison=_r("§ 5.2", "en dernier, avec Home Assistant")),
    dict(nom="bkp-ha", domaine="bkp", action="renommer", ordre=91, proprietaire="Home Assistant",
         reprend=[{"partage": "ha-backups", "dossier": None}], dependances="Home Assistant, NetSight (contrôle des sauvegardes)",
         raison=_r("§ 5.2", "en dernier, avec Home Assistant")),
    # § 5.1 : restent tels quels (système, paquets, trop de dépendances)
    *[dict(nom=n, domaine="systeme", action="garder", ordre=100, proprietaire=None,
           reprend=[{"partage": n, "dossier": None}], dependances=None,
           raison=_r("§ 5.1", "inchangé" + (" (trop de dépendances)" if n in ("docker", "Scan") else " (partage système ou paquet)")))
      for n in ("docker", "Scan", "media", "music", "photo", "homes", "TimeMachine")],
]

# Dossiers de premier niveau cités par le plan — (partage, nom, raison, reprend)
DOSSIERS: list[dict] = [
    dict(partage="fam-documents", nom="[MaTo]", raison=_r("§ 5.2", "sous-dossier de Partage-Nas-Mato, reste"),
         reprend=[{"partage": "Partage-Nas-Mato", "dossier": "[MaTo]"}]),
    dict(partage="fam-documents", nom="[Sophie]", raison=_r("§ 5.2", "sous-dossier de Partage-Nas-Mato, reste"),
         reprend=[{"partage": "Partage-Nas-Mato", "dossier": "[Sophie]"}]),
]

# ─── § 4.2 Groupes cibles ───
GROUPES: list[dict] = [
    dict(nom="administrators", genre="systeme", membres=["tclement"], dans_acl=True,
         remplace="Tom, admin, netsight, ServiceHA dans administrators",
         description="tclement seul (+ netsight / ServiceHA si prouvé nécessaire) ; 2FA",
         raison=_r("§ 4.2", "administrators = tclement seul")),
    dict(nom="grp-famille", genre="grp", membres=["Tom", "MLB"], dans_acl=True,
         remplace="l'usage du groupe photo comme groupe de droits", description="la famille : documents, photos, scans",
         raison=_r("§ 4.2", "groupe de rôle famille")),
    dict(nom="grp-pro", genre="grp", membres=["Tom"], dans_acl=True,
         remplace="les droits pro donnés nommément à Tom", description="activité professionnelle (Geco, rapports)",
         raison=_r("§ 4.2", "groupe de rôle pro")),
    dict(nom="grp-medias", genre="grp", membres=["Tom", "MLB"], dans_acl=True,
         remplace="photo + matotheque-utilisateurs sur media", description="médias (vidéo, musique)",
         raison=_r("§ 4.2", "groupe de rôle médias")),
    dict(nom="grp-logitheque", genre="grp", membres=["Tom"], dans_acl=True,
         remplace="matotheque-utilisateurs sur Applications", description="la logithèque",
         raison=_r("§ 4.2", "groupe de rôle logithèque")),
    dict(nom="grp-services", genre="grp", dans_acl=True,
         membres=["netsight", "ServiceHA", "HA", "srv-ha-reva", "srvbck", "proxmoxback", "srvplex", "geco-depot", "licitis",
                  "svc-ged", "svc-rangement", "svc-ged-rw"],
         remplace=None, description="tous les comptes de service : leur refuser File Station, Photos, Drive… en un seul endroit",
         raison=_r("§ 4.2", "groupe des comptes de service")),
    dict(nom="app-photos", genre="app", membres=["Tom", "MLB"], dans_acl=False, remplace="photo (groupe actuel)",
         description="= photo actuel ; renommer facultatif, mais ne doit figurer dans aucune ACL",
         raison=_r("§ 4.2", "groupe d'application, retiré de toutes les ACL")),
    dict(nom="app-matotheque", genre="app", membres=[], dans_acl=False, remplace="matotheque-* (groupes actuels)",
         description="= matotheque-* actuels, inchangés (SSO) ; retirés de toutes les ACL",
         raison=_r("§ 4.2", "groupes d'application, retirés de toutes les ACL ; ne pas les renommer")),
]

# ─── § 4.3 Matrice des droits cible — (partage, groupe | None, compte | None, droit, portée, raison) ───
_SVC_GED = "lecture dossier par dossier (D3)"
DROITS: list[dict] = [
    dict(partage="fam-documents", groupe="grp-famille", droit="E"),
    dict(partage="fam-documents", compte="svc-ged", droit="L", portee=_SVC_GED),
    dict(partage="fam-associations", groupe="grp-famille", droit="E", raison="retirer everyone"),
    dict(partage="fam-associations", compte="svc-ged", droit="L", portee=_SVC_GED),
    dict(partage="fam-formation", groupe="grp-famille", droit="E", raison="retirer everyone"),
    dict(partage="fam-formation", compte="svc-ged", droit="L", portee=_SVC_GED),
    dict(partage="photo", groupe="grp-famille", droit="E", raison="nouveau pour MLB : la photothèque commune"),
    dict(partage="photo", compte="svc-ged", droit="L", portee=_SVC_GED),
    dict(partage="pro-geco", groupe="grp-pro", droit="E"),
    dict(partage="pro-geco", compte="geco-depot", droit="E", portee="service propre ; Hybrid Share, pas de svc-ged"),
    dict(partage="pro-rapports", groupe="grp-pro", droit="E"),
    dict(partage="pro-rapports", compte="svc-ged", droit="L", portee=_SVC_GED),
    dict(partage="pro-rapports", compte="licitis", droit="E", portee="service propre"),
    dict(partage="Scan", groupe="grp-famille", droit="E"),
    dict(partage="Scan", groupe="grp-pro", droit="E"),
    dict(partage="Scan", compte="svc-ged", droit="L", portee=_SVC_GED),
    dict(partage="Scan", compte="svc-ged-rw", droit="E", portee="boîte à scans et corbeille GED"),
    dict(partage="media", groupe="grp-medias", droit="E"),
    dict(partage="media", compte="srvplex", droit="L", portee="service propre"),
    dict(partage="music", groupe="grp-medias", droit="E"),
    dict(partage="music", compte="svc-ged", droit="L", portee=_SVC_GED),
    dict(partage="sys-logitheque", groupe="grp-logitheque", droit="E"),
    dict(partage="docker", groupe="administrators", droit="E", raison="administrateurs seuls ; retirer everyone (annexe C, pile par pile)"),
    dict(partage="sys-scripts", groupe="administrators", droit="E", raison="administrateurs seuls ; retirer everyone"),
    dict(partage="bkp-divers", compte="srvbck", droit="E", portee="leur service"),
    dict(partage="bkp-divers", compte="proxmoxback", droit="E", portee="leur service"),
    dict(partage="bkp-ha", compte="netsight", droit="L", portee="contrôle des sauvegardes"),
    dict(partage="homes", groupe="grp-famille", droit="E", portee="chacun SON home seulement",
         raison="retirer l'ACE Tom de la racine de homes (§ 6.2, la mesure qui compte le plus)"),
]

# ─── § 5.2 + § 6.2 Lecteurs réseau — (personne, lettre, chemin, action, raison) ───
LECTEURS: list[dict] = [
    dict(personne=_PERSONNE, lettre="T:", chemin=f"{NAS}\\fam-documents", action="garder", raison=_r("§ 5.2", "T: suit Partage-Nas-Mato → fam-documents")),
    dict(personne=_PERSONNE, lettre="X:", chemin=f"{NAS}\\fam-associations", action="garder", raison=_r("§ 5.2", "X: suit Associations → fam-associations")),
    dict(personne=_PERSONNE, lettre="K:", chemin=f"{NAS}\\pro-geco", action="garder", raison=_r("§ 5.2", "K: suit Partage-Geco → pro-geco")),
    dict(personne=_PERSONNE, lettre="P:", chemin=f"{NAS}\\pro-rapports", action="garder", raison=_r("§ 5.2", "P: suit Rapport-PDF → pro-rapports")),
    dict(personne=_PERSONNE, lettre="O:", chemin=f"{NAS}\\sys-logitheque", action="garder", raison=_r("§ 5.2", "O: suit Applications → sys-logitheque")),
    *[dict(personne=_PERSONNE, lettre=l, chemin=None, action="retirer", raison=_r("§ 6.2", "plus de lecteur réseau sur homes"))
      for l in ("L:", "U:", "W:")],
]


def _modifiable(ligne) -> bool:
    """Le gabarit ne touche qu'à ses propres propositions encore ouvertes."""
    return ligne.statut == "proposee" and ligne.par == "gabarit"


def _poser(ligne, valeurs: dict) -> bool:
    change = False
    for k, v in valeurs.items():
        if getattr(ligne, k) != v:
            setattr(ligne, k, v)
            change = True
    return change


class _Bilan(dict):
    def __init__(self) -> None:
        super().__init__(ajoutes=0, mis_a_jour=0, intacts=0)


async def _fusionner(db: AsyncSession, modele, existantes: dict, lignes: list[dict], cle, bilan: _Bilan) -> dict:
    """Insère ou met à jour chaque ligne ; rend {clé: objet} de toutes les lignes, anciennes comprises."""
    for valeurs in lignes:
        k = cle(valeurs)
        l = existantes.get(k)
        if l is None:
            l = modele(**valeurs, par="gabarit", statut="proposee")
            db.add(l)
            existantes[k] = l
            bilan["ajoutes"] += 1
        elif _modifiable(l):
            bilan["mis_a_jour" if _poser(l, valeurs) else "intacts"] += 1
        else:
            bilan["intacts"] += 1
    await db.flush()
    return existantes


async def charger(db: AsyncSession) -> dict:
    """Charge (ou recharge) le gabarit. Rend le bilan par volet : ajoutés, mis à jour, intacts."""
    bilan = {v: _Bilan() for v in ("partages", "dossiers", "groupes", "droits", "lecteurs")}

    partages = {p.nom: p for p in (await db.execute(select(PartageCible))).scalars()}
    partages = await _fusionner(db, PartageCible, partages, PARTAGES, lambda v: v["nom"], bilan["partages"])

    dossiers = {(d.partage_id, d.nom): d for d in (await db.execute(select(PartageCibleDossier))).scalars()}
    lignes = [{"partage_id": partages[d["partage"]].id, "nom": d["nom"], "raison": d["raison"], "reprend": d["reprend"]}
              for d in DOSSIERS if d["partage"] in partages]
    await _fusionner(db, PartageCibleDossier, dossiers, lignes, lambda v: (v["partage_id"], v["nom"]), bilan["dossiers"])

    groupes = {g.nom: g for g in (await db.execute(select(GroupeCible))).scalars()}
    groupes = await _fusionner(db, GroupeCible, groupes, GROUPES, lambda v: v["nom"], bilan["groupes"])

    droits = {(d.partage_id, d.groupe_id, d.compte): d for d in (await db.execute(select(DroitCible))).scalars()}
    lignes = []
    for d in DROITS:
        if d["partage"] not in partages or (d.get("groupe") and d["groupe"] not in groupes):
            continue
        lignes.append({"partage_id": partages[d["partage"]].id,
                       "groupe_id": groupes[d["groupe"]].id if d.get("groupe") else None,
                       "compte": d.get("compte"), "droit": d["droit"], "portee": d.get("portee"),
                       "raison": _r("§ 4.3", d["raison"]) if d.get("raison") else _r("§ 4.3", "matrice des droits cible")})
    await _fusionner(db, DroitCible, droits, lignes, lambda v: (v["partage_id"], v["groupe_id"], v["compte"]), bilan["droits"])

    lecteurs = {(l.personne, l.lettre): l for l in (await db.execute(select(LecteurCible))).scalars()}
    await _fusionner(db, LecteurCible, lecteurs, LECTEURS, lambda v: (v["personne"], v["lettre"]), bilan["lecteurs"])

    return {k: dict(v) for k, v in bilan.items()}
