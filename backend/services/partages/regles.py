"""
Règles de proposition — appliquées AVANT l'IA sur le relevé NetSight (plan Partages & droits, étape 4)
=========================================================================================================
Sept règles, chacune un petit lecteur du relevé (`shares[]`, `comptes[]`, `groupes[]`) qui rend des lignes de la
cible (`par="regle"`) :

- R1  une ACE nominative (un compte de personne, directement sur la racine) → passer par le groupe de rôle ;
- R2  `everyone` dans une ACL → le retirer (case « - »), et proposer le groupe de rôle à la place ;
- R3  un compte de service hors de `grp-services` → l'y mettre (le groupe est proposé s'il n'existe pas) ;
- R4  un membre actif de `administrators` autre que `tclement` → le sortir, sauf exception validée ;
- R5  préfixe de domaine manquant → renommage proposé (hors partages système et paquets DSM) ;
- R6  un lecteur réseau qui pointe sur `homes` → le retirer ;
- R7  un partage sans description → en proposer une d'après son contenu (la Carte).

Une règle ne touche jamais une ligne validée, refusée ou corrigée à la main (`par=humain`), ni une proposition du
gabarit (le plan étudié à la main vaut mieux qu'une règle générique) — sauf R7, qui ne fait que REMPLIR une
description vide. Ses propres propositions sont recalculées à chaque passage : celles que le nouveau relevé ne
justifie plus disparaissent.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.partages_cible import DroitCible, GroupeCible, LecteurCible, PartageCible
from services.partages import gabarit

PAR = "regle"
ADMIN = "tclement"

#: Partages DSM ou de paquets, gardés tels quels : pas de renommage (R5) ni de description (R7).
PAQUETS_DSM = frozenset({"homes", "docker", "Scan", "TimeMachine", "photo", "music", "media", "MailPlus",
                         "surveillance", "PlexMediaServer", "ActiveBackupforBusiness", "web", "video", "NetBackup",
                         "ActiveBackupforWorkstations", "Hyper Backup", "download"})
PREFIXES = ("fam-", "pro-", "sys-", "bkp-")

#: Le groupe de rôle à proposer pour un partage cible : par nom d'abord, par domaine sinon.
GROUPE_DE_PARTAGE = {"media": "grp-medias", "music": "grp-medias", "sys-logitheque": "grp-logitheque",
                     "Scan": "grp-famille", "photo": "grp-famille", "homes": "grp-famille"}
GROUPE_PAR_DOMAINE = {"fam": "grp-famille", "pro": "grp-pro", "sys": "administrators", "bkp": "administrators",
                      "systeme": "administrators"}
#: Comptes de service : ceux du plan, plus les motifs de nom usuels.
_SERVICES_MOTIF = re.compile(r"^(svc|srv)[-_a-z0-9]*$|back|^netsight$|^ha$|^serviceha$|^licitis$|^geco-", re.IGNORECASE)

_GABARIT_GROUPES = {g["nom"]: g for g in gabarit.GROUPES}
_GABARIT_PARTAGES = {p["nom"]: p for p in gabarit.PARTAGES}
#: partage actuel → partage cible du plan (correspondance § 5.2, racine entière seulement).
CORRESPONDANCE = {r["partage"]: p["nom"] for p in gabarit.PARTAGES for r in p.get("reprend", []) if r.get("dossier") is None}


@dataclass
class Contexte:
    """Ce que les règles savent en plus du relevé : le contenu des partages (Carte), optionnel."""
    dossiers_par_partage: dict[str, list[str]] = field(default_factory=dict)


@dataclass
class Propositions:
    partages: dict[str, dict] = field(default_factory=dict)          # nom cible → valeurs
    groupes: dict[str, dict] = field(default_factory=dict)           # nom → valeurs
    droits: dict[tuple[str, str | None, str | None], dict] = field(default_factory=dict)   # (partage, groupe, compte)
    lecteurs: dict[tuple[str, str], dict] = field(default_factory=dict)                   # (personne, lettre)
    descriptions: dict[str, str] = field(default_factory=dict)       # R7 : nom cible → description


# ─── Lecture du relevé ───────────────────────────────────────────────────────────────────────────────────

def _slug(nom: str) -> str:
    s = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "partage"


def cible_de(partage: str) -> str:
    """Le nom cible d'un partage actuel : la correspondance du plan, sinon le nom tel quel."""
    return CORRESPONDANCE.get(partage, partage)


def domaine_de(nom_cible: str) -> str:
    g = _GABARIT_PARTAGES.get(nom_cible)
    if g:
        return g["domaine"]
    for p in PREFIXES:
        if nom_cible.startswith(p):
            return p[:-1]
    return "systeme"


def groupe_pour(nom_cible: str) -> str:
    return GROUPE_DE_PARTAGE.get(nom_cible) or GROUPE_PAR_DOMAINE[domaine_de(nom_cible)]


def _comptes(donnees: dict) -> dict[str, dict]:
    return {c["nom"]: c for c in donnees.get("comptes") or [] if c.get("nom")}


_PERSONNES_DU_PLAN = {m for g in gabarit.GROUPES if g["nom"] != "grp-services" for m in g["membres"]}


def est_service(compte: str, fiche: dict | None = None) -> bool:
    """Un compte de service : ceux du plan, sinon le motif du nom. `connexion_interdite` ne compte PAS : sur le NAS
    MATO, Tom et MLB l'ont aussi (DSM leur est fermé, pas les partages)."""
    if compte in _PERSONNES_DU_PLAN:
        return False
    if compte in _GABARIT_GROUPES["grp-services"]["membres"]:
        return True
    return bool(_SERVICES_MOTIF.search(compte))


def personnes(donnees: dict) -> set[str]:
    """Les comptes de personnes : actifs, pas de service, pas les comptes DSM (`admin`, `guest`)."""
    return {n for n, f in _comptes(donnees).items()
            if f.get("actif", True) and n not in ("admin", "guest") and not est_service(n, f)}


def _groupes_de(personne: str) -> list[str]:
    """Les groupes de rôle du plan où la personne figure (grp-* seulement)."""
    return [g["nom"] for g in gabarit.GROUPES if g["genre"] == "grp" and personne in g["membres"]]


def _groupe_role(personne: str, nom_cible: str) -> str | None:
    """Le groupe de rôle par lequel une personne devrait accéder au partage : celui que le plan lui donne
    sur ce partage, sinon le groupe du partage si elle en est, sinon rien (R1 ne sait pas)."""
    candidats = _groupes_de(personne)
    for d in gabarit.DROITS:
        if d["partage"] == nom_cible and d.get("groupe") in candidats:
            return d["groupe"]
    g = groupe_pour(nom_cible)
    return g if g in candidats else None


def _droit(ace: dict) -> str:
    return "E" if ace.get("ecriture") else ("L" if ace.get("lecture") else "-")


def _ajouter_groupe(p: Propositions, nom: str, raison: str, confiance: float, **extra) -> None:
    """Propose un groupe (celui du plan s'il y est). Une règle qui en sait plus (`extra` : les membres, R3/R4)
    complète la ligne déjà posée par une autre règle, et sa raison s'ajoute."""
    if nom in p.groupes:
        if extra:
            p.groupes[nom].update(extra)
            p.groupes[nom]["raison"] = f"{p.groupes[nom]['raison']} ; {raison}"
            p.groupes[nom]["confiance"] = min(p.groupes[nom]["confiance"], confiance)
        return
    g = _GABARIT_GROUPES.get(nom)
    valeurs = dict(nom=nom, genre=g["genre"] if g else "grp", membres=list(g["membres"]) if g else [],
                   dans_acl=g["dans_acl"] if g else True, description=g.get("description") if g else None,
                   remplace=g.get("remplace") if g else None, raison=raison, confiance=confiance)
    valeurs.update(extra)
    p.groupes[nom] = valeurs


def _ajouter_partage(p: Propositions, actuel: str, raison: str, confiance: float) -> str:
    """S'assure que le partage cible d'un partage actuel est proposé ; rend son nom."""
    cible = cible_de(actuel)
    if cible not in p.partages:
        g = _GABARIT_PARTAGES.get(cible)
        p.partages[cible] = dict(nom=cible, domaine=domaine_de(cible), action=(g or {}).get("action", "garder"),
                                 reprend=[{"partage": actuel, "dossier": None}], raison=raison, confiance=confiance,
                                 proprietaire=(g or {}).get("proprietaire"), dependances=(g or {}).get("dependances"),
                                 ordre=(g or {}).get("ordre", 100))
    return cible


def _ajouter_droit(p: Propositions, partage: str, groupe: str | None, compte: str | None, droit: str,
                   raison: str, confiance: float, portee: str | None = None) -> None:
    cle = (partage, groupe, compte)
    if cle in p.droits:
        d = p.droits[cle]
        if droit == "E" and d["droit"] == "L":
            d["droit"] = "E"
        if raison not in d["raison"]:
            d["raison"] = f"{d['raison']} ; {raison}"
        return
    p.droits[cle] = dict(partage=partage, groupe=groupe, compte=compte, droit=droit, raison=raison,
                         confiance=confiance, portee=portee)


# ─── Les règles ───────────────────────────────────────────────────────────────────────────────────────────

def r1_ace_nominatives(donnees: dict, p: Propositions) -> None:
    gens = personnes(donnees)
    for s in donnees.get("shares") or []:
        if s["name"] == "homes":
            continue        # la racine de homes est le § 6.2 : R6 et le gabarit s'en occupent
        for ace in s.get("acl") or []:
            if ace.get("titulaire") != "user" or ace.get("effet") != "allow" or ace.get("nom") not in gens:
                continue
            cible = _ajouter_partage(p, s["name"], f"R1 : ACE nominative « {ace['nom']} » sur {s['name']}", 0.7)
            groupe = _groupe_role(ace["nom"], cible)
            if groupe is None:
                continue
            _ajouter_groupe(p, groupe, f"R1 : groupe de rôle à la place des ACE nominatives ({ace['nom']})", 0.7)
            _ajouter_droit(p, cible, groupe, None, _droit(ace),
                           f"R1 : remplacer l'ACE nominative « {ace['nom']} » de {s['name']} par le groupe {groupe}", 0.7)


def r2_everyone(donnees: dict, p: Propositions) -> None:
    for s in donnees.get("shares") or []:
        aces = [a for a in s.get("acl") or [] if a.get("titulaire") == "everyone" and a.get("effet") == "allow"
                and (a.get("lecture") or a.get("ecriture"))]
        if not aces:
            continue
        cible = _ajouter_partage(p, s["name"], f"R2 : everyone dans l'ACL de {s['name']}", 0.8)
        n = len(aces)
        _ajouter_droit(p, cible, None, "everyone", "-",
                       f"R2 : retirer {'les ' + str(n) + ' ACE' if n > 1 else 'l’ACE'} everyone de {s['name']}", 0.9)
        groupe = groupe_pour(cible)
        _ajouter_groupe(p, groupe, f"R2 : groupe de rôle à la place de everyone ({s['name']})", 0.6)
        # Le groupe de rôle reçoit ce qu'everyone avait — sans jamais descendre sous ce que l'ACL lui donne déjà.
        deja = [a for a in s.get("acl") or [] if a.get("titulaire") == "group" and a.get("nom") == groupe and a.get("effet") == "allow"]
        droit = "E" if any(a.get("ecriture") for a in aces + deja) else "L"
        _ajouter_droit(p, cible, groupe, None, droit,
                       f"R2 : {groupe} à la place de everyone sur {s['name']}" + (" (déjà dans l'ACL, droit conservé)" if deja else ""), 0.6)


def r3_comptes_de_service(donnees: dict, p: Propositions) -> None:
    comptes = _comptes(donnees)
    services = sorted(n for n, f in comptes.items() if f.get("actif", True) and est_service(n, f))
    if not services:
        return
    actuel = next((g for g in donnees.get("groupes") or [] if g.get("nom") == "grp-services"), None)
    deja = set(actuel.get("membres") or []) if actuel else set()
    manquants = [s for s in services if s not in deja]
    if not manquants:
        return
    raison = (f"R3 : comptes de service hors de grp-services : {', '.join(manquants)}" if actuel
              else f"R3 : créer grp-services avec les {len(services)} comptes de service du relevé")
    _ajouter_groupe(p, "grp-services", raison, 0.8, membres=sorted(deja | set(services)))


def r4_administrators(donnees: dict, p: Propositions) -> None:
    comptes = _comptes(donnees)
    admins = next((g for g in donnees.get("groupes") or [] if g.get("nom") == "administrators"), None)
    if not admins:
        return
    de_trop = [m for m in admins.get("membres") or [] if m != ADMIN and comptes.get(m, {}).get("actif", True)]
    if not de_trop:
        return
    _ajouter_groupe(p, "administrators", f"R4 : sortir {', '.join(de_trop)} de administrators (à confirmer : un "
                    "service qui a besoin d'être administrateur se valide comme exception)", 0.6, membres=[ADMIN])


def _cible_hors_plan(nom: str) -> tuple[str, str, float]:
    """Un partage que le plan ne nomme pas : déjà préfixé mais pas en minuscules (FAM-COMMUN) → la casse seulement,
    jamais un second préfixe ; sinon un domaine deviné d'après le nom, à confirmer."""
    bas = nom.lower()
    if bas.startswith(PREFIXES):
        return _slug(nom), f"R5 : {nom} s'écrit en minuscules, comme les autres partages cibles", 0.7
    if "bkp" in bas or "backup" in bas or "sauvegarde" in bas:
        prefixe = "bkp"
    elif "script" in bas or "app" in bas or "log" in bas:
        prefixe = "sys"
    else:
        prefixe = "fam"
    return f"{prefixe}-{_slug(nom)}", f"R5 : préfixe de domaine manquant sur {nom} ; domaine « {prefixe} » à confirmer", 0.4


def r5_prefixes(donnees: dict, p: Propositions) -> None:
    for s in donnees.get("shares") or []:
        nom = s["name"]
        if nom in PAQUETS_DSM or nom.startswith(PREFIXES) or s.get("hidden"):
            continue
        cible = CORRESPONDANCE.get(nom)
        if cible is None:
            cible, raison, confiance = _cible_hors_plan(nom)
        else:
            raison, confiance = f"R5 : {nom} devient {cible} (correspondance du plan)", 0.8
        if cible not in p.partages:
            g = _GABARIT_PARTAGES.get(cible)
            p.partages[cible] = dict(nom=cible, domaine=domaine_de(cible), action="renommer",
                                     reprend=[{"partage": nom, "dossier": None}], raison=raison, confiance=confiance,
                                     proprietaire=(g or {}).get("proprietaire"), dependances=(g or {}).get("dependances"),
                                     ordre=(g or {}).get("ordre", 100))
        else:
            p.partages[cible]["action"] = "renommer"


def r6_lecteurs_homes(lecteurs: list[LecteurCible], p: Propositions) -> None:
    for l in lecteurs:
        chemin = (l.chemin or "").lower().replace("/", "\\")
        if l.action != "retirer" and ("\\homes" in chemin or "\\home\\" in chemin or chemin.endswith("\\home")):
            p.lecteurs[(l.personne, l.lettre)] = dict(
                personne=l.personne, lettre=l.lettre, chemin=None, action="retirer", poste=l.poste, confiance=0.9,
                raison=f"R6 : {l.lettre} pointe sur homes ({l.chemin}) ; plus de lecteur réseau sur homes (§ 6.2)")


def r7_descriptions(donnees: dict, ctx: Contexte, p: Propositions) -> None:
    for s in donnees.get("shares") or []:
        if s["name"] in PAQUETS_DSM or (s.get("comment") or "").strip():
            continue
        dossiers = ctx.dossiers_par_partage.get(s["name"]) or ctx.dossiers_par_partage.get(cible_de(s["name"]))
        if not dossiers:
            continue
        p.descriptions[cible_de(s["name"])] = "Contient : " + ", ".join(dossiers[:6]) + (" …" if len(dossiers) > 6 else "")


def calculer(donnees: dict, lecteurs: list[LecteurCible] | None = None, ctx: Contexte | None = None) -> Propositions:
    """Toutes les règles sur un relevé. Fonction PURE (hors base) : testable sur le jeu de NetSight."""
    ctx = ctx or Contexte()
    p = Propositions()
    r1_ace_nominatives(donnees, p)
    r2_everyone(donnees, p)
    r3_comptes_de_service(donnees, p)
    r4_administrators(donnees, p)
    r5_prefixes(donnees, p)
    r6_lecteurs_homes(lecteurs or [], p)
    r7_descriptions(donnees, ctx, p)
    return p


# ─── Écriture en base (commune aux règles et à l'IA) ───────────────────────────────────────────────────────

def _ouverte(ligne, par: str) -> bool:
    return ligne.statut == "proposee" and ligne.par == par


def _poser(ligne, valeurs: dict) -> bool:
    change = False
    for k, v in valeurs.items():
        if getattr(ligne, k) != v:
            setattr(ligne, k, v)
            change = True
    return change


class Bilan(dict):
    def __init__(self) -> None:
        super().__init__(ajoutes=0, mis_a_jour=0, intacts=0, retires=0)


async def _retirer(db: AsyncSession, ligne) -> None:
    if isinstance(ligne, PartageCible):
        await db.execute(delete(DroitCible).where(DroitCible.partage_id == ligne.id))
    if isinstance(ligne, GroupeCible):
        await db.execute(delete(DroitCible).where(DroitCible.groupe_id == ligne.id))
    await db.delete(ligne)


async def _fusionner(db: AsyncSession, modele, existantes: dict, lignes: dict, par: str, bilan: Bilan) -> dict:
    """Insère les clés absentes, met à jour ses propres propositions ouvertes, laisse tout le reste ; retire ses
    propositions ouvertes que ce passage ne produit plus. Rend {clé: objet} de toutes les lignes."""
    for cle, valeurs in lignes.items():
        l = existantes.get(cle)
        if l is None:
            l = modele(**valeurs, par=par, statut="proposee")
            db.add(l)
            existantes[cle] = l
            bilan["ajoutes"] += 1
        elif _ouverte(l, par):
            bilan["mis_a_jour" if _poser(l, valeurs) else "intacts"] += 1
        else:
            bilan["intacts"] += 1
    perimees = [cle for cle, l in existantes.items() if _ouverte(l, par) and cle not in lignes]
    for cle in perimees:
        await _retirer(db, existantes.pop(cle))
        bilan["retires"] += 1
    await db.flush()
    return existantes


async def ecrire(db: AsyncSession, p: Propositions, par: str) -> dict:
    """Pose des propositions (`par` = regle | ia) dans les tables de la cible. Rend le bilan par volet."""
    bilan = {v: Bilan() for v in ("partages", "groupes", "droits", "lecteurs")}

    partages = {x.nom: x for x in (await db.execute(select(PartageCible))).scalars()}
    partages = await _fusionner(db, PartageCible, partages, p.partages, par, bilan["partages"])
    groupes = {x.nom: x for x in (await db.execute(select(GroupeCible))).scalars()}
    groupes = await _fusionner(db, GroupeCible, groupes, p.groupes, par, bilan["groupes"])

    droits = {(x.partage_id, x.groupe_id, x.compte): x for x in (await db.execute(select(DroitCible))).scalars()}
    lignes = {}
    for (partage, groupe, compte), v in p.droits.items():
        if partage not in partages or (groupe and groupe not in groupes):
            continue
        gid = groupes[groupe].id if groupe else None
        lignes[(partages[partage].id, gid, compte)] = dict(partage_id=partages[partage].id, groupe_id=gid, compte=compte,
                                                           droit=v["droit"], portee=v.get("portee"), raison=v["raison"],
                                                           confiance=v.get("confiance"))
    await _fusionner(db, DroitCible, droits, lignes, par, bilan["droits"])

    lecteurs = {(x.personne, x.lettre): x for x in (await db.execute(select(LecteurCible))).scalars()}
    # Un lecteur « à retirer » (R6) corrige une ligne existante encore ouverte, quelle que soit son origine : le
    # gabarit et l'IA ne connaissent pas mieux que la règle la consigne « plus de lecteur sur homes ». Seul ce cas
    # traverse les origines : le 23/12, l'IA avait réécrit le T: du gabarit vers un autre serveur.
    for cle, v in list(p.lecteurs.items()):
        l = lecteurs.get(cle)
        if l is not None and v.get("action") == "retirer" and l.statut == "proposee" and l.par not in ("humain", par):
            bilan["lecteurs"]["mis_a_jour" if _poser(l, dict(v, par=par)) else "intacts"] += 1
            p.lecteurs.pop(cle)
            lecteurs.pop(cle)
    await _fusionner(db, LecteurCible, lecteurs, p.lecteurs, par, bilan["lecteurs"])

    # R7 : remplir une description vide, sans toucher au reste de la ligne.
    for nom, description in p.descriptions.items():
        l = partages.get(nom)
        if l is not None and l.statut == "proposee" and l.par != "humain" and not l.description:
            l.description = description
            bilan["partages"]["mis_a_jour"] += 1
    await db.flush()
    return {k: dict(v) for k, v in bilan.items()}


async def appliquer(db: AsyncSession, donnees: dict, ctx: Contexte | None = None) -> dict:
    """Les règles sur un relevé, écrites en base (`par=regle`). Rend le bilan par volet."""
    lecteurs = list((await db.execute(select(LecteurCible))).scalars())
    return await ecrire(db, calculer(donnees, lecteurs, ctx), PAR)
