"""
Sorties de « Partages & droits » (plan docs/plan-rangement-partages-droits.md, étape 6)
=======================================================================================
La cible VALIDÉE (et elle seule) devient trois choses, qu'on télécharge et qu'on applique soi-même :

- la **feuille de route DSM** : les gestes dans l'ordre du § 10 du plan NAS du 13/11 — protéger d'abord (everyone),
  créer les groupes, les AJOUTER aux ACL avant de retirer quiconque, la GED (svc-ged) avant l'ACE `Tom` de `homes`,
  les renommages sans dépendance avant ceux qui sont branchés à un service, les lecteurs réseau, le bilan. Chaque geste
  cite la ligne validée qui le justifie ;
- la **référence NetSight** : la cible au format `acces_nas_reference` de NetSight (D5 : Matothèque propose, NetSight
  surveille ensuite les écarts) ;
- un **script `net use`** par personne, à lancer sur son poste. Matothèque ne l'exécute jamais.

Rien ici n'écrit quoi que ce soit : ni en base, ni dans DSM, ni dans NetSight. Une ligne encore « à décider » ou
refusée n'apparaît dans aucune sortie — la feuille de route dit combien en restent.
"""

from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from utils.fuseau import fuseau_local, maintenant_local

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.partages_cible import DroitCible, GroupeCible, LecteurCible, PartageCible, PartageCibleDossier
from services import audit
from services.netsight import releves

GROUPE_ADMIN = "administrators"
# Un renommage est « branché » quand ses dépendances citent un service qui lit le partage par son nom : il va en
# dernier, avec le réglage du service (§ 10, étape 11). Les autres (lecteur réseau, GED) sont sans dépendance (étape 9).
_SERVICES = ("hybrid", "geco-depot", "licitis", "tâche", "tache", "srvbck", "proxmoxback", "hyper backup",
             "home assistant", "netsight", "plex", "matothèque", "matotheque")
# Droits de la cible → ce que NetSight compare (`services/acces_nas.py` : LIBELLES_DROIT et LIBELLES_ACL).
_DROIT_NETSIGHT = {"E": "RW", "L": "RO"}
_ACL_NETSIGHT = {"E": "LE", "L": "L"}

PHASES: list[tuple[int, str]] = [
    (1, "Protéger : retirer everyone des ACL qui l'ouvrent"),
    (2, "Décrire les partages"),
    (3, "Créer les groupes et y mettre les comptes"),
    (4, "Créer les partages nouveaux"),
    (5, "Ajouter les groupes et les comptes de service aux ACL — sans rien retirer encore"),
    (6, "Retirer des ACL : personnes nommées, groupes d'application, membres en trop"),
    (7, "GED : svc-ged dossier par dossier, puis bascule de la source"),
    (8, "homes : retirer l'ACE Tom de la racine — en dernier"),
    (9, "Renommages sans dépendance"),
    (10, "Renommages branchés avec leur service"),
    (11, "Lecteurs réseau, poste par poste"),
    (12, "Bilan : relever NetSight, charger la référence"),
]


@dataclass
class Geste:
    phase: int
    type: str
    titre: str
    partage: str | None = None
    detail: str | None = None
    justification: str | None = None
    dependances: str | None = None
    reversible: bool = True
    ordre: tuple = ()

    def rendu(self) -> dict:
        return {"phase": self.phase, "type": self.type, "titre": self.titre, "partage": self.partage, "detail": self.detail,
                "justification": self.justification, "dependances": self.dependances, "reversible": self.reversible}


@dataclass
class Cible:
    """La cible lue en base, tout statut confondu ; les propriétés `*_valides` ne rendent que le validé."""
    partages: list[PartageCible]
    dossiers: list[PartageCibleDossier]
    groupes: list[GroupeCible]
    droits: list[DroitCible]
    lecteurs: list[LecteurCible]
    releve: dict | None = None            # données du dernier relevé NetSight (schéma 1), ou None
    releve_resume: dict | None = None
    groupes_par_id: dict[int, GroupeCible] = field(init=False)

    def __post_init__(self) -> None:
        self.groupes_par_id = {g.id: g for g in self.groupes}

    @property
    def partages_valides(self) -> list[PartageCible]:
        return [p for p in self.partages if p.statut == "validee"]

    @property
    def groupes_valides(self) -> list[GroupeCible]:
        return [g for g in self.groupes if g.statut == "validee"]

    @property
    def lecteurs_valides(self) -> list[LecteurCible]:
        return [l for l in self.lecteurs if l.statut == "validee"]

    def droits_valides(self, p: PartageCible) -> list[DroitCible]:
        return [d for d in self.droits if d.partage_id == p.id and d.statut == "validee"]

    def titulaire(self, d: DroitCible) -> str:
        """Le nom qui figure dans l'ACL : le groupe cible, ou le compte de service."""
        if d.groupe_id is not None and d.groupe_id in self.groupes_par_id:
            return self.groupes_par_id[d.groupe_id].nom
        return d.compte or "?"

    def compte(self) -> dict[str, int]:
        lignes = self.partages + self.dossiers + self.groupes + self.droits + self.lecteurs
        return {s: sum(1 for l in lignes if l.statut == s) for s in ("proposee", "validee", "refusee")}

    # ── L'actuel ──
    @property
    def shares(self) -> dict[str, dict]:
        return {s["name"]: s for s in (self.releve or {}).get("shares") or [] if isinstance(s, dict) and s.get("name")}

    @property
    def groupes_actuels(self) -> dict[str, list[str] | None]:
        out: dict[str, list[str] | None] = {}
        for g in (self.releve or {}).get("groupes") or []:
            if isinstance(g, dict) and g.get("nom"):
                m = g.get("membres")
                out[g["nom"]] = sorted(m) if isinstance(m, list) else None
        return out

    def nom_actuel(self, p: PartageCible) -> str | None:
        """Le partage du NAS qui porte aujourd'hui cette cible : même nom, sinon celui qu'elle reprend en entier."""
        shares = self.shares
        if p.nom in shares:
            return p.nom
        for r in p.reprend or []:
            if isinstance(r, dict) and r.get("dossier") is None and r.get("partage") in shares:
                return r["partage"]
        return None


async def charger(db: AsyncSession) -> Cible:
    partages = list((await db.execute(select(PartageCible).order_by(PartageCible.ordre, PartageCible.nom))).scalars())
    dossiers = list((await db.execute(select(PartageCibleDossier).order_by(PartageCibleDossier.nom))).scalars())
    groupes = list((await db.execute(select(GroupeCible).order_by(GroupeCible.genre, GroupeCible.nom))).scalars())
    droits = list((await db.execute(select(DroitCible).order_by(DroitCible.id))).scalars())
    lecteurs = list((await db.execute(select(LecteurCible).order_by(LecteurCible.personne, LecteurCible.lettre))).scalars())
    dernier = await releves.dernier(db)
    donnees = dernier.donnees if dernier is not None and isinstance(dernier.donnees, dict) else None
    return Cible(partages, dossiers, groupes, droits, lecteurs, donnees, releves.resume(dernier) if dernier else None)


# ─── Petits outils ────────────────────────────────────────────────────────────────────────────────────

def _ouvre(ace: dict) -> bool:
    """Une ACE qui donne quelque chose (lecture ou écriture) — pas une traversée seule ni un refus."""
    return ace.get("effet") == "allow" and bool(ace.get("lecture") or ace.get("ecriture"))


def _niveau(ace: dict) -> str:
    return "E" if ace.get("ecriture") else "L" if ace.get("lecture") else "-"


_RANG = {"-": 0, "L": 1, "E": 2}
_LIBELLE_DROIT = {"E": "lecture/écriture", "L": "lecture", "-": "rien"}


def _branche(dependances: str | None) -> bool:
    d = (dependances or "").lower()
    return any(s in d for s in _SERVICES)


def _ligne(volet: str, l) -> str:
    """« ligne validée » : d'où vient la décision, et qui l'a prise."""
    qui = f" ; décidé par {l.decide_par}" if getattr(l, "decide_par", None) else ""
    raison = f" — {l.raison}" if getattr(l, "raison", None) else ""
    return f"{volet} #{l.id} ({l.par}){raison}{qui}"


def _dossier_par_dossier(d: DroitCible) -> bool:
    return "dossier par dossier" in (d.portee or "").lower()


def _son_home(d: DroitCible) -> bool:
    return "son home" in (d.portee or "").lower()


def _cell(s: str | None) -> str:
    return (s or "").replace("|", "\\|").replace("\n", " ")


# ─── La feuille de route ──────────────────────────────────────────────────────────────────────────────

def feuille_de_route(c: Cible) -> list[Geste]:
    """Les gestes DSM, dans l'ordre : phases du § 10 du plan NAS, puis l'ordre des partages (`ordre`, nom).

    Garantie testée : aucune personne n'est retirée d'une ACL (phase 6, 8) avant que son groupe n'y soit (phase 5) ;
    l'ACE `Tom` de `homes` vient après la bascule de la GED (phase 7) ; un renommage branché à un service vient après
    les renommages simples.
    """
    partages = c.partages_valides
    rang = {p.id: i for i, p in enumerate(partages)}
    gestes = (_phase_everyone(c, partages, rang) + _phase_descriptions(c, partages, rang)
              + _phase_groupes(c) + _phase_nouveaux_partages(c, partages, rang)
              + _phase_ajouts_acl(c, partages, rang) + _phase_retraits_acl(c, partages, rang)
              + _phase_renommages(c, partages, rang) + _phase_lecteurs(c))
    gestes += _phase_bilan(gestes)
    gestes.sort(key=lambda g: (g.phase, g.ordre))
    return gestes


def _phase_everyone(c: Cible, partages: list, rang: dict) -> list[Geste]:
    """Phase 1 — everyone : la ligne « everyone : - » validée, ou une matrice validée qui ne le cite pas, sur une ACL qui l'ouvre."""
    gestes: list[Geste] = []
    shares = c.shares
    for p in partages:
        nom = c.nom_actuel(p)
        if nom is None:
            continue
        aces = [a for a in shares[nom].get("acl") or [] if isinstance(a, dict) and a.get("titulaire") == "everyone" and _ouvre(a)]
        if not aces:
            continue
        droits = c.droits_valides(p)
        ligne = next((d for d in droits if d.compte == "everyone" and d.droit == "-"), None)
        if ligne is None and not droits:
            continue    # rien de décidé sur ce partage : on n'invente pas
        plus_haut = max((_niveau(a) for a in aces), key=_RANG.get)
        detail = f"{len(aces)} entrée(s) everyone, {_LIBELLE_DROIT[plus_haut]}."
        if nom == "docker":
            detail += " Pile par pile (annexe C du plan NAS) : les conteneurs non root en dépendent, on ne retire pas tout d'un coup."
        gestes.append(Geste(1, "retirer_everyone", f"Retirer everyone de l'ACL de {nom}", nom, detail,
                            _ligne("droits", ligne) if ligne else f"la matrice validée de {p.nom} ne cite pas everyone",
                            p.dependances, ordre=(0 if nom == "docker" else 1, rang[p.id])))
    return gestes


def _phase_descriptions(c: Cible, partages: list, rang: dict) -> list[Geste]:
    """Phase 2 — descriptions."""
    gestes: list[Geste] = []
    for p in partages:
        nom = c.nom_actuel(p)
        if nom and p.description and (c.shares[nom].get("comment") or "").strip() != p.description.strip():
            gestes.append(Geste(2, "description", f"Décrire {nom} : « {p.description} »", nom, None, _ligne("partages", p), ordre=(rang[p.id],)))
    return gestes


def _phase_groupes(c: Cible) -> list[Geste]:
    """Phase 3 — groupes : créer, ajouter des membres (les retraits de membres attendent la phase 6)."""
    gestes: list[Geste] = []
    groupes_actuels = c.groupes_actuels
    for i, g in enumerate(c.groupes_valides):
        actuel = groupes_actuels.get(g.nom)
        if g.nom not in groupes_actuels:
            detail = ("Membres : " + ", ".join(g.membres) if g.membres else "Sans membre pour l'instant") + "."
            if g.remplace:
                detail += f" Remplace : {g.remplace}."
            if not g.dans_acl:
                detail += " Groupe d'application : ne doit figurer dans aucune ACL."
            gestes.append(Geste(3, "creer_groupe", f"Créer le groupe {g.nom}", None, detail, _ligne("groupes", g), ordre=(i,)))
        elif actuel is not None:
            ajouter = [m for m in g.membres if m not in actuel]
            if ajouter:
                gestes.append(Geste(3, "membres_groupe", f"Ajouter {', '.join(ajouter)} au groupe {g.nom}", None, None,
                                    _ligne("groupes", g), ordre=(i,)))
    return gestes


def _phase_nouveaux_partages(c: Cible, partages: list, rang: dict) -> list[Geste]:
    """Phase 4 — partages nouveaux (seulement face à un relevé : sans actuel, on ne sait pas ce qui manque)."""
    gestes: list[Geste] = []
    for p in partages:
        if c.releve is not None and c.nom_actuel(p) is None:
            reprend = ", ".join(f"{r.get('partage')}/{r['dossier']}" if r.get("dossier") else str(r.get("partage"))
                                for r in (p.reprend or []) if isinstance(r, dict))
            detail = f"Domaine {p.domaine}" + (f", propriétaire {p.proprietaire}" if p.proprietaire else "") + (f" — « {p.description} »" if p.description else "") + "."
            if reprend:
                detail += f" Y déplacer ensuite : {reprend} — par le Rangement (lots annulables), jamais à la main avec la synchro GED active."
            gestes.append(Geste(4, "creer_partage", f"Créer le partage {p.nom}", p.nom, detail, _ligne("partages", p), p.dependances,
                                reversible=False, ordre=(rang[p.id],)))
    return gestes


def _phase_ajouts_acl(c: Cible, partages: list, rang: dict) -> list[Geste]:
    """Phase 5 — ajouter aux ACL (groupes d'abord, puis comptes de service) ; phase 7 — svc-ged dossier par dossier."""
    gestes: list[Geste] = []
    shares = c.shares
    svc_ged = False
    for p in partages:
        nom = c.nom_actuel(p) or p.nom
        acl = (shares.get(nom) or {}).get("acl") if nom in shares else None
        presents = {a.get("nom"): a for a in acl or [] if isinstance(a, dict) and a.get("effet") == "allow" and a.get("titulaire") != "owner"}
        for d in sorted(c.droits_valides(p), key=lambda d: (d.groupe_id is None, c.titulaire(d))):
            if d.droit == "-" or d.compte == "everyone":
                continue
            if _son_home(d) or (nom == "homes" and d.groupe_id is not None):
                continue    # homes : chacun n'a que son home, DSM le fait seul — rien à la racine (phase 8)
            qui = c.titulaire(d)
            if _dossier_par_dossier(d):
                svc_ged = True
                gestes.append(Geste(7, "svc_ged", f"Donner à {qui} la lecture, dossier par dossier, dans {nom}", nom,
                                    "Pas à la racine du partage (D3) : seulement les dossiers que la GED doit lire. Dans les droits du PARTAGE, "
                                    "lecture seule, pour que le compte y entre.", _ligne("droits", d), ordre=(0, rang[p.id])))
                continue
            ace = presents.get(qui)
            if ace is not None and _RANG[_niveau(ace)] >= _RANG[d.droit]:
                continue    # déjà là, au moins à ce niveau
            quoi = "Relever" if ace is not None else "Donner"
            detail = (_LIBELLE_DROIT[d.droit] + (f" (aujourd'hui {_LIBELLE_DROIT[_niveau(ace)]})" if ace is not None else "")
                      + (f" — {d.portee}" if d.portee else "") + (f". Partage futur : {p.nom}." if nom != p.nom else "."))
            gestes.append(Geste(5, "ajouter_ace", f"{quoi} {_LIBELLE_DROIT[d.droit]} à {qui} sur {nom}", nom, detail,
                                _ligne("droits", d), ordre=(rang[p.id], 0 if d.groupe_id is not None else 1, qui)))
    if svc_ged:
        gestes.append(Geste(7, "verification", "Basculer la source GED sur svc-ged", None,
                            "Avant : fusion home → homes/Tom (plan partages NAS, étapes 1 à 5), puis la source NAS-MATO de la GED passe de Tom à "
                            "svc-ged. Vérifier qu'aucune fiche ne passe « absente ». Seulement ensuite, la phase 8.",
                            "§ 8 du plan NAS du 13/11 : l'ACE Tom sur homes donne aujourd'hui ~53 000 fiches à la GED", ordre=(1, 0)))
    return gestes


def _phase_retraits_acl(c: Cible, partages: list, rang: dict) -> list[Geste]:
    """Phase 6 — retirer des ACL ce que la matrice validée ne cite pas, et les membres en trop ; phase 8 — l'ACE Tom de homes."""
    gestes: list[Geste] = []
    shares, groupes_actuels = c.shares, c.groupes_actuels
    hors_acl = {g.nom for g in c.groupes if not g.dans_acl}
    for p in partages:
        nom = c.nom_actuel(p)
        droits = c.droits_valides(p)
        if nom is None or not droits:
            continue
        attendus = {c.titulaire(d) for d in droits if d.droit != "-"} | {GROUPE_ADMIN}
        for a in shares[nom].get("acl") or []:
            if not isinstance(a, dict) or a.get("effet") != "allow" or a.get("titulaire") in ("owner", "everyone"):
                continue
            qui = a.get("nom") or ""
            if qui in attendus or not _ouvre(a):
                continue
            genre = "groupe d'application" if qui in hors_acl else "groupe" if a.get("titulaire") == "group" else "compte"
            justification = f"la matrice validée de {p.nom} ne cite que : {', '.join(sorted(attendus))}"
            if nom == "homes" and a.get("titulaire") == "user":
                gestes.append(Geste(8, "retirer_ace_homes", f"Retirer l'ACE {qui} de la racine de homes", nom,
                                    "La mesure qui compte le plus pour la vie privée (§ 6.2) — et celle qui ferait perdre ~53 000 fiches à la GED si la "
                                    "phase 7 n'est pas faite. Chacun garde son home.", justification, p.dependances, ordre=(rang[p.id], qui)))
            else:
                gestes.append(Geste(6, "retirer_ace", f"Retirer {qui} ({genre}, {_LIBELLE_DROIT[_niveau(a)]}) de l'ACL de {nom}", nom,
                                    "Son groupe de rôle est en place depuis la phase 5." if genre == "compte" else None,
                                    justification, p.dependances, ordre=(0, rang[p.id], qui)))
    # membres en trop (administrators : D7, tester le service sans le groupe avant)
    for i, g in enumerate(c.groupes_valides):
        actuel = groupes_actuels.get(g.nom)
        if actuel is None:
            continue
        retirer = [m for m in actuel if m not in g.membres]
        if retirer:
            detail = ("D7 : relever ce que chaque service lit ou écrit, lui donner ces droits-là, puis tester sans administrators."
                      if g.nom == GROUPE_ADMIN else None)
            gestes.append(Geste(6, "membres_groupe", f"Retirer {', '.join(retirer)} du groupe {g.nom}", None, detail, _ligne("groupes", g), ordre=(1, i)))
    return gestes


def _phase_renommages(c: Cible, partages: list, rang: dict) -> list[Geste]:
    """Phases 9 / 10 — renommages : les simples d'abord, ceux branchés à un service ensuite."""
    gestes: list[Geste] = []
    for p in partages:
        nom = c.nom_actuel(p)
        if p.action == "renommer" and nom and nom != p.nom:
            phase = 10 if _branche(p.dependances) else 9
            detail = f"Avec : {p.dependances}." if phase == 10 else (f"À suivre : {p.dependances}." if p.dependances else None)
            if detail:
                detail += " Toute fiche GED du partage change d'adresse smb:// : la synchro reconnaît « même nom + même taille »."
            gestes.append(Geste(phase, "renommer", f"Renommer {nom} en {p.nom}", nom, detail, _ligne("partages", p), p.dependances, ordre=(rang[p.id],)))
    return gestes


def _phase_lecteurs(c: Cible) -> list[Geste]:
    """Phase 11 — lecteurs réseau, une ligne par personne."""
    gestes: list[Geste] = []
    par_personne: dict[str, list[LecteurCible]] = {}
    for l in c.lecteurs_valides:
        par_personne.setdefault(l.personne, []).append(l)
    for i, (personne, ls) in enumerate(sorted(par_personne.items())):
        monter = [l for l in ls if l.action in ("monter", "garder")]
        retirer = [l for l in ls if l.action == "retirer"]
        poste = next((l.poste for l in ls if l.poste), None)
        detail = (f"{len(monter)} lecteur(s) à (re)monter, {len(retirer)} à retirer — script net use à télécharger, à lancer sur le poste"
                  + (f" {poste}" if poste else "") + ".")
        gestes.append(Geste(11, "lecteurs", f"Lecteurs réseau de {personne}", None, detail, f"lecteurs validés : {', '.join(l.lettre for l in ls)}", ordre=(i,)))
    return gestes


def _phase_bilan(gestes: list[Geste]) -> list[Geste]:
    """Phase 12 — bilan : seulement s'il y a eu des gestes à faire."""
    if not gestes:
        return []
    return [Geste(12, "bilan", "Relever NetSight et comparer", None,
                  "Dans Rangement › Partages & droits : « Relever (NetSight) », puis l'onglet Écarts doit être vide.", ordre=(0,)),
            Geste(12, "bilan", "Charger la référence dans NetSight", None,
                  "Le fichier reference-netsight.json : la cible validée au format de la référence approuvée ; NetSight signale ensuite "
                  "tout écart (D5).", ordre=(1,))]


def feuille_par_phase(gestes: list[Geste]) -> list[dict]:
    return [{"numero": n, "titre": t, "gestes": [g.rendu() for g in gestes if g.phase == n]} for n, t in PHASES if any(g.phase == n for g in gestes)]


def feuille_markdown(c: Cible, gestes: list[Geste], auteur: str | None, quand: datetime | None = None) -> str:
    quand = quand or maintenant_local()
    compte = c.compte()
    r = c.releve_resume or {}
    lignes = ["# Feuille de route DSM — NAS-MATO, partages & droits", "",
              f"Générée par Matothèque le {quand.astimezone(fuseau_local()).strftime('%d/%m/%Y à %H:%M')}" + (f" pour {auteur}" if auteur else "") + ".",
              f"Lignes validées : **{compte['validee']}** · refusées : {compte['refusee']} · encore à décider : {compte['proposee']}"
              + (" — **elles ne figurent pas ici** : décider d'abord, puis régénérer." if compte["proposee"] else "."),
              (f"Actuel : relevé NetSight {r.get('site_nom') or ''} ({r.get('hostname') or '?'}) du {r.get('releve_le') or r.get('recu_le') or '?'}."
               if r else "Aucun relevé NetSight : les gestes qui comparent à l'actuel (everyone, ACL à retirer, membres) manquent."),
              "", "> Rien n'est appliqué par Matothèque. L'ordre des phases est celui du § 10 du plan NAS du 13/11 : les groupes sont",
              "> **ajoutés** aux ACL avant qu'une personne en soit retirée ; la GED bascule sur `svc-ged` **avant** l'ACE `Tom` de `homes`.", ""]
    if not gestes:
        lignes += ["*Aucune ligne validée : rien à faire pour l'instant.*", ""]
    for phase in feuille_par_phase(gestes):
        lignes += [f"## Phase {phase['numero']} — {phase['titre']}", "", "| # | Geste | Détail | Pourquoi (ligne validée) | Réversible |", "|---|---|---|---|---|"]
        for i, g in enumerate(phase["gestes"], 1):
            deps = f" Dépendances : {g['dependances']}." if g["dependances"] else ""
            lignes.append(f"| {i} | **{_cell(g['titre'])}** | {_cell((g['detail'] or '') + deps)} | {_cell(g['justification'])} | {'oui' if g['reversible'] else 'non'} |")
        lignes.append("")
    return "\n".join(lignes)


# ─── La référence NetSight ────────────────────────────────────────────────────────────────────────────

def reference_netsight(c: Cible, auteur: str | None, quand: datetime | None = None) -> dict:
    """La cible validée au format `acces_nas_reference` (NetSight `services/acces_nas.instantane`) :
    `{comptes: {nom: {actif}}, groupes: {nom: [membres]}, droits: {partage: {"g:x"|"u:x": RW|RO}}, acl: {partage: {…: LE|L}}}`.

    Règles, dites dans l'enveloppe : `administrators` garde lecture/écriture sur chaque partage (DSM) ; un compte lu
    « dossier par dossier » (svc-ged) a le partage en lecture (droits) mais n'est pas dans l'ACL de racine ; `homes`
    n'a personne à sa racine ; un groupe actuel que la cible ne nomme pas est repris tel quel.
    """
    quand = quand or maintenant_local()
    comptes = {co["nom"]: {"actif": co.get("actif")} for co in (c.releve or {}).get("comptes") or [] if isinstance(co, dict) and co.get("nom")}
    groupes: dict[str, list[str] | None] = {}
    noms_cible = {g.nom for g in c.groupes}
    for nom, membres in c.groupes_actuels.items():
        if nom not in noms_cible:
            groupes[nom] = membres
    for g in c.groupes_valides:
        groupes[g.nom] = sorted(g.membres)
    droits: dict[str, dict[str, str]] = {}
    acl: dict[str, dict[str, str]] = {}
    for p in c.partages_valides:
        lignes = c.droits_valides(p)
        if not lignes:
            continue
        d_part = {f"g:{GROUPE_ADMIN}": "RW"}
        a_part = {f"g:{GROUPE_ADMIN}": "LE"}
        for d in lignes:
            if d.droit == "-" or d.compte == "everyone":
                continue
            cle = f"{'g' if d.groupe_id is not None else 'u'}:{c.titulaire(d)}"
            d_part[cle] = _DROIT_NETSIGHT[d.droit]
            if not _dossier_par_dossier(d) and not _son_home(d) and p.nom != "homes":
                a_part[cle] = _ACL_NETSIGHT[d.droit]
        droits[p.nom], acl[p.nom] = d_part, a_part
    r = c.releve_resume or {}
    return {
        "format": "acces_nas_reference", "version": 1, "source": "Matothèque — Rangement › Partages & droits",
        "genere_le": quand.isoformat(), "par": auteur,
        "site": {"nom": r.get("site_nom"), "hostname": r.get("hostname")},
        "releve_le": r.get("releve_le"),
        "avertissement": "Référence CIBLE : à charger dans NetSight une fois les gestes de la feuille de route faits, pas avant — "
                         "sinon chaque geste restant est un écart.",
        "lignes": c.compte(),
        "regles": [f"{GROUPE_ADMIN} garde lecture/écriture sur chaque partage (DSM)",
                   "un compte lu « dossier par dossier » a le partage en lecture mais n'est pas dans l'ACL de racine (D3)",
                   "homes : personne à la racine, chacun son home (§ 6.2)",
                   "un groupe actuel que la cible ne nomme pas est repris tel quel",
                   "les partages sont nommés comme la cible (après renommage)"],
        "reference": {"comptes": comptes, "groupes": groupes, "droits": droits, "acl": acl},
    }


def reference_json(ref: dict) -> bytes:
    return json.dumps(ref, ensure_ascii=False, indent=2).encode("utf-8")


# ─── Les lecteurs réseau ──────────────────────────────────────────────────────────────────────────────

def _ascii(s: str) -> str:
    """`cmd` lit la page de code OEM : on n'écrit que de l'ASCII (les chemins UNC du NAS le sont déjà)."""
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")


def script_lecteurs(personne: str, lecteurs: list[LecteurCible], quand: datetime | None = None) -> str:
    """Le `.cmd` d'une personne : `net use` seulement (plus `@echo off` et des `rem`). Un lecteur à (re)monter est
    d'abord détaché (`/delete /y`, le chemin a pu changer) puis monté `/persistent:yes` ; un lecteur à retirer est détaché."""
    quand = quand or maintenant_local()
    valides = [l for l in lecteurs if l.statut == "validee" and l.personne == personne]
    lignes = ["@echo off",
              _ascii(f"rem Matotheque - lecteurs reseau de {personne} - genere le {quand.astimezone(fuseau_local()).strftime('%d/%m/%Y %H:%M')} - lignes validees seulement"),
              "rem Rien n'est execute par Matotheque : relire, puis lancer sur le poste de la personne (session ouverte avec SON compte)."]
    for l in sorted(valides, key=lambda l: (l.action != "retirer", l.lettre)):
        lettre = l.lettre if l.lettre.endswith(":") else l.lettre + ":"
        lignes.append(f"net use {lettre} /delete /y")
        if l.action in ("monter", "garder") and l.chemin:
            lignes.append(_ascii(f"net use {lettre} {l.chemin} /persistent:yes"))
    return "\r\n".join(lignes) + "\r\n"


def lecteurs_par_personne(c: Cible) -> list[dict]:
    out: dict[str, dict] = {}
    for l in c.lecteurs_valides:
        e = out.setdefault(l.personne, {"personne": l.personne, "monter": [], "retirer": [], "poste": l.poste})
        (e["retirer"] if l.action == "retirer" else e["monter"]).append(l.lettre)
    return [out[p] for p in sorted(out)]


# ─── Le résumé pour l'écran ───────────────────────────────────────────────────────────────────────────

def resume(c: Cible) -> dict:
    gestes = feuille_de_route(c)
    ref = reference_netsight(c, audit.auteur_courant())
    return {"compte": c.compte(), "releve": c.releve is not None,
            "feuille": {"total": len(gestes), "phases": feuille_par_phase(gestes)},
            "reference": {"partages": len(ref["reference"]["droits"]), "groupes": len(ref["reference"]["groupes"]),
                          "comptes": len(ref["reference"]["comptes"])},
            "lecteurs": lecteurs_par_personne(c)}
