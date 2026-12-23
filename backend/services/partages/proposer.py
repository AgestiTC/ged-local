"""
Proposition par l'IA locale — après les règles (plan Partages & droits, étape 4, D6 : local seulement)
=========================================================================================================
L'IA reçoit des MÉTADONNÉES : le relevé NetSight (partages, groupes et leurs membres, ACL de racine), les grands
dossiers de chaque partage (Carte, quand elle est là), les personnes connues de Matothèque et leur compte DSM, et
les lignes déjà décidées (qu'elle ne doit pas contredire). Jamais le contenu d'un document.

Sa réponse est un JSON à quatre volets, avec une raison et une confiance par ligne. Chaque ligne est CONTRÔLÉE :
un compte, un groupe ou un partage absent du relevé (et absent des lignes qu'elle propose elle-même) la fait
rejeter — l'IA invente des noms. Le reste est écrit `par="ia"`, par la même fusion que les règles : une ligne
validée, refusée, corrigée à la main, ou posée par le gabarit ou une règle, n'est pas touchée.

Le modèle est celui de l'usage `classement_plan` (local). Le bouton « IA GECO » de l'en-tête ne change rien ici :
ce traitement ne lit pas le modèle demandé et ne passe jamais par GECO.
"""

from __future__ import annotations

import html
import json
from dataclasses import dataclass, field
from typing import Awaitable, Callable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger
from models.partages_cible import (
    ACTIONS_LECTEUR,
    ACTIONS_PARTAGE,
    DOMAINES,
    DROITS,
    GENRES_GROUPE,
    DroitCible,
    GroupeCible,
    LecteurCible,
    PartageCible,
)
from services.ollama_service import avec_usage
from services.partages import gabarit, regles

log = get_logger(__name__)

PAR = "ia"
NUM_PREDICT = 8000       # plafond de la réponse ; à 4 000, le JSON complet de la cible était coupé (23/12, 12 800 caractères)


class ReponseIllisible(ValueError):
    """Le modèle a répondu, mais sans JSON lisible (le plus souvent : réponse coupée au plafond)."""

    def __init__(self, longueur: int) -> None:
        super().__init__(f"Réponse de l'IA illisible ({longueur} caractères, sans doute coupée) : "
                         "les propositions IA précédentes sont conservées, relancer plus tard.")
CLE_PROMPT = "rangement.arborescence"
LIGNES_MAX = 120          # au-delà, la réponse est tronquée : on ne garde que les premières lignes de chaque volet


@dataclass
class Contexte:
    dossiers_par_partage: dict[str, list[str]] = field(default_factory=dict)
    personnes: dict[str, str] = field(default_factory=dict)        # compte DSM → nom affiché
    validees: list[str] = field(default_factory=list)              # lignes décidées, en clair


#: (relevé, contexte) → réponse JSON de l'IA. Injectable (tests sans Ollama).
Modele = Callable[[dict, Contexte], Awaitable[dict]]


@dataclass
class Resultat:
    bilan: dict
    retenues: int
    rejets: list[dict]


# ─── Le contexte donné à l'IA ────────────────────────────────────────────────────────────────────────────

def _ace_en_clair(a: dict) -> str:
    qui = a.get("nom") or a.get("titulaire")
    if a.get("titulaire") in ("group", "user") and a.get("nom"):
        qui = f"{'groupe' if a['titulaire'] == 'group' else 'compte'} {a['nom']}"
    droit = "écriture" if a.get("ecriture") else "lecture" if a.get("lecture") else "rien"
    return f"{qui} : {'refus' if a.get('effet') == 'deny' else droit}"


def releve_en_clair(donnees: dict, ctx: Contexte) -> str:
    lignes = ["Partages (ACL de la racine) :"]
    for s in donnees.get("shares") or []:
        acl = ", ".join(_ace_en_clair(a) for a in (s.get("acl") or [])[:12]) or "aucune ACL lue"
        dossiers = ctx.dossiers_par_partage.get(s["name"])
        contenu = f" ; grands dossiers : {', '.join(dossiers[:8])}" if dossiers else ""
        commentaire = f" — « {s['comment']} »" if s.get("comment") else ""
        lignes.append(f"- {s['name']}{commentaire}{' (caché)' if s.get('hidden') else ''} : {acl}{contenu}")
    lignes.append("Groupes et membres :")
    for g in donnees.get("groupes") or []:
        lignes.append(f"- {g['nom']} : {', '.join(g.get('membres') or []) or '(vide)'}")
    lignes.append("Comptes :")
    for c in donnees.get("comptes") or []:
        etat = "désactivé" if c.get("actif") is False else "actif"
        genre = "service" if regles.est_service(c["nom"], c) else "personne"
        lignes.append(f"- {c['nom']} ({genre}, {etat})")
    return "\n".join(lignes)


async def contexte_depuis_base(db: AsyncSession) -> Contexte:
    """Personnes de Matothèque (compte DSM → nom) et lignes déjà décidées, en clair."""
    from models.auth import Utilisateur
    ctx = Contexte()
    for identifiant, nom in (await db.execute(select(Utilisateur.identifiant, Utilisateur.nom)
                                              .where(Utilisateur.identifiant.is_not(None)))).all():
        ctx.personnes[identifiant] = nom or identifiant
    partages = {p.id: p for p in (await db.execute(select(PartageCible))).scalars()}
    groupes = {g.id: g for g in (await db.execute(select(GroupeCible))).scalars()}
    for p in partages.values():
        if p.statut != "proposee":
            ctx.validees.append(f"partage {p.nom} ({p.domaine}, {p.action}) : {p.statut}")
    for g in groupes.values():
        if g.statut != "proposee":
            ctx.validees.append(f"groupe {g.nom} = {', '.join(g.membres or [])} : {g.statut}")
    for d in (await db.execute(select(DroitCible))).scalars():
        if d.statut != "proposee" and d.partage_id in partages:
            qui = groupes[d.groupe_id].nom if d.groupe_id in groupes else d.compte
            ctx.validees.append(f"droit {partages[d.partage_id].nom} × {qui} = {d.droit} : {d.statut}")
    for l in (await db.execute(select(LecteurCible))).scalars():
        if l.statut != "proposee":
            ctx.validees.append(f"lecteur {l.personne} {l.lettre} → {l.chemin or '(retiré)'} : {l.statut}")
    return ctx


@avec_usage("analyse")
async def proposer_par_ia(donnees: dict, ctx: Contexte) -> dict:
    """La réponse brute (JSON lu) du modèle local de l'usage `classement_plan`. Jamais GECO (D6)."""
    from services import prompts, runtime_config
    from services.ollama_service import OllamaService
    from utils.json_ia import lire_objet

    personnes = "\n".join(f"- {c} : {n}" for c, n in sorted(ctx.personnes.items())) or "- (aucune personne connue)"
    validees = "\n".join(f"- {v}" for v in ctx.validees[:60]) or "- (aucune pour l'instant)"
    demande = prompts.rendre_cadre(CLE_PROMPT, releve=prompts.encadrer_donnee(releve_en_clair(donnees, ctx), "relevé du NAS"),
                                   personnes=personnes, validees=validees)
    brut = await OllamaService().generate(demande, model=runtime_config.model_for("classement_plan"),
                                          format="json", num_predict=NUM_PREDICT)
    objet = lire_objet(brut, strict=False)
    if objet is None:
        # 23/12 en prod : 12 800 caractères coupés au plafond, pris pour « l'IA n'a rien à ajouter », statut ok —
        # et toutes ses propositions précédentes retirées. Une réponse illisible est un échec, dit comme tel.
        raise ReponseIllisible(len(brut or ""))
    return objet


# ─── Contrôle de la réponse ──────────────────────────────────────────────────────────────────────────────

def _texte(v, maximum: int = 300) -> str | None:
    if v is None:
        return None
    t = html.unescape(str(v)).strip()
    return t[:maximum] or None


def _confiance(v) -> float:
    try:
        return max(0.0, min(1.0, float(v)))
    except (TypeError, ValueError):
        return 0.0


def _liste(reponse: dict, volet: str) -> list[dict]:
    v = reponse.get(volet) if isinstance(reponse, dict) else None
    return [x for x in v if isinstance(x, dict)][:LIGNES_MAX] if isinstance(v, list) else []


def _serveur_unc(chemin) -> str | None:
    """`\\\\NAS-MATO\\fam-documents` → `NAS-MATO` ; None quand ce n'est pas un chemin UNC."""
    if not isinstance(chemin, str) or not chemin.startswith("\\\\"):
        return None
    return chemin[2:].split("\\", 1)[0].strip().upper() or None


def controler(reponse: dict, donnees: dict, connus: dict) -> tuple[regles.Propositions, list[dict]]:
    """Trie la réponse : ce qui cite des noms connus devient des propositions, le reste est rejeté avec sa raison.
    `connus` : {"partages": noms cibles déjà en base, "groupes": idem} — ce que l'IA peut citer sans le redéfinir ;
    facultatifs, "reprises" : {partage actuel: nom cible qui le reprend déjà} (un second nom pour la même source est
    rejeté : recette du 23/12, l'IA redoublait quatre lignes du gabarit), "hotes" : serveurs admis dans le chemin
    d'un lecteur (le NAS du relevé ; un lecteur vers un autre serveur est rejeté) et "inchanges" : partages actuels que
    le plan garde tels quels (media, photo, music…) : un nouveau partage taillé dans un de leurs dossiers est rejeté.
    Toujours : un partage proposé porte un préfixe de domaine (fam-, pro-, sys-, bkp-), sauf un partage actuel gardé
    sous son nom (5ᵉ garde-fou, 23/12 : « media-documents » pour media/Series, « photo-documents » pour photo/MaTo)."""
    comptes = {c["nom"] for c in donnees.get("comptes") or [] if c.get("nom")}
    partages_actuels = {s["name"] for s in donnees.get("shares") or []}
    groupes_actuels = {g["nom"] for g in donnees.get("groupes") or [] if g.get("nom")}
    reprises: dict[str, str] = connus.get("reprises") or {}
    hotes = {h.upper() for h in connus.get("hotes") or set()}
    inchanges = set(connus.get("inchanges") or ())
    p = regles.Propositions()
    rejets: list[dict] = []

    def rejeter(volet: str, ligne: dict, raison: str) -> None:
        rejets.append({"volet": volet, "ligne": json.dumps(ligne, ensure_ascii=False)[:300], "raison": raison})

    for x in _liste(reponse, "partages"):
        nom = _texte(x.get("nom"), 80)
        if not nom:
            rejeter("partages", x, "partage sans nom")
            continue
        reprend: list[dict] | None = []
        for r in x.get("reprend") or []:
            if not isinstance(r, dict) or r.get("partage") not in partages_actuels:
                cite = r.get("partage") if isinstance(r, dict) else r
                rejeter("partages", x, f"reprend un partage absent du relevé : {cite!r}")
                reprend = None
                break
            if not r.get("dossier") and reprises.get(r["partage"]) not in (None, nom):
                rejeter("partages", x, f"{r['partage']!r} est déjà repris par la cible sous le nom {reprises[r['partage']]!r}")
                reprend = None
                break
            if r.get("dossier") and r["partage"] in inchanges:
                rejeter("partages", x, f"{r['partage']!r} est inchangé dans le plan : pas de nouveau partage taillé dans ses dossiers")
                reprend = None
                break
            reprend.append({"partage": r["partage"], "dossier": _texte(r.get("dossier"), 200)})
        if reprend is None:
            continue
        domaine = x.get("domaine") if x.get("domaine") in DOMAINES else regles.domaine_de(nom)
        if x.get("action") in ACTIONS_PARTAGE:
            action = x["action"]
        else:
            action = "creer" if not reprend else ("renommer" if reprend[0]["partage"] != nom else "garder")
        if not nom.startswith(regles.PREFIXES) and not (action == "garder" and nom in partages_actuels):
            rejeter("partages", x, f"nom sans préfixe de domaine (attendu fam-, pro-, sys- ou bkp-) : {nom}")
            continue
        p.partages[nom] = dict(nom=nom, domaine=domaine, action=action, reprend=reprend, description=_texte(x.get("description")),
                               proprietaire=_texte(x.get("proprietaire"), 80), raison=_texte(x.get("raison")) or "proposé par l'IA",
                               confiance=_confiance(x.get("confiance")), ordre=100)

    for x in _liste(reponse, "groupes"):
        nom = _texte(x.get("nom"), 80)
        membres = x.get("membres") if isinstance(x.get("membres"), list) else []
        inconnus = [m for m in membres if m not in comptes]
        if not nom:
            rejeter("groupes", x, "groupe sans nom")
        elif inconnus:
            rejeter("groupes", x, f"membre(s) absent(s) du relevé : {', '.join(map(str, inconnus))}")
        else:
            genre = x.get("genre") if x.get("genre") in GENRES_GROUPE else ("app" if nom.startswith("app-") else "grp")
            p.groupes[nom] = dict(nom=nom, genre=genre, membres=[str(m) for m in membres], dans_acl=genre != "app",
                                  description=_texte(x.get("description")), remplace=_texte(x.get("remplace")),
                                  raison=_texte(x.get("raison")) or "proposé par l'IA", confiance=_confiance(x.get("confiance")))

    partages_cibles = connus.get("partages", set()) | set(p.partages)
    groupes_cibles = connus.get("groupes", set()) | set(p.groupes) | groupes_actuels
    for x in _liste(reponse, "droits"):
        partage, groupe, compte = _texte(x.get("partage"), 80), _texte(x.get("groupe"), 80), _texte(x.get("compte"), 80)
        droit = x.get("droit")
        if partage not in partages_cibles:
            rejeter("droits", x, f"partage inconnu : {partage}")
        elif droit not in DROITS:
            rejeter("droits", x, f"droit inconnu : {droit!r} (attendu E, L ou -)")
        elif groupe and groupe not in groupes_cibles:
            rejeter("droits", x, f"groupe inconnu : {groupe}")
        elif compte and compte not in comptes and compte != "everyone":
            rejeter("droits", x, f"compte absent du relevé : {compte}")
        elif not groupe and not compte:
            rejeter("droits", x, "droit sans titulaire")
        else:
            p.droits[(partage, groupe or None, None if groupe else compte)] = dict(
                partage=partage, groupe=groupe or None, compte=None if groupe else compte, droit=droit,
                portee=_texte(x.get("portee"), 200), raison=_texte(x.get("raison")) or "proposé par l'IA",
                confiance=_confiance(x.get("confiance")))

    for x in _liste(reponse, "lecteurs"):
        personne, lettre = _texte(x.get("personne"), 80), _texte(x.get("lettre"), 3)
        action = x.get("action")
        if personne not in comptes:
            rejeter("lecteurs", x, f"personne absente du relevé : {personne}")
        elif not lettre or len(lettre) != 2 or not lettre[0].isalpha() or lettre[1] != ":":
            rejeter("lecteurs", x, f"lettre de lecteur invalide : {lettre!r}")
        elif action not in ACTIONS_LECTEUR:
            rejeter("lecteurs", x, f"action inconnue : {action!r}")
        elif action != "retirer" and hotes and (serveur := _serveur_unc(x.get("chemin"))) and serveur not in hotes:
            rejeter("lecteurs", x, f"serveur inconnu dans le chemin : {serveur} (attendu {', '.join(sorted(hotes))})")
        else:
            chemin = _texte(x.get("chemin"), 300) if action != "retirer" else None
            p.lecteurs[(personne, lettre.upper())] = dict(personne=personne, lettre=lettre.upper(), chemin=chemin, action=action,
                                                          poste=_texte(x.get("poste"), 80),
                                                          raison=_texte(x.get("raison")) or "proposé par l'IA",
                                                          confiance=_confiance(x.get("confiance")))
    return p, rejets


async def connus_depuis_base(db: AsyncSession, donnees: dict) -> dict:
    """Ce que l'IA peut citer : noms cibles, sources déjà reprises (partage entier) et serveurs admis pour les lecteurs
    (ceux des lecteurs cibles déjà posés, le NAS du gabarit, le NAS du relevé). Les propositions OUVERTES de l'IA
    elle-même ne comptent pas : elles vont être recalculées, et le 23/12 elles s'étaient validées entre elles (le
    `\\\\NAS` d'un lecteur IA de la veille admettait ceux du jour)."""
    partages = list((await db.execute(select(PartageCible))).scalars())
    siennes = lambda l: l.par == PAR and l.statut == "proposee"   # noqa: E731
    reprises = {r["partage"]: p.nom for p in partages if not siennes(p)
                for r in (p.reprend or []) if isinstance(r, dict) and not r.get("dossier")}
    inchanges = {r["partage"] for p in partages if not siennes(p) and p.action == "garder"
                 for r in (p.reprend or []) if isinstance(r, dict) and not r.get("dossier")}
    hotes = {h for l in (await db.execute(select(LecteurCible))).scalars() if not siennes(l) and (h := _serveur_unc(l.chemin))}
    hotes.add(_serveur_unc(gabarit.NAS + "\\x"))
    if donnees.get("hostname"):
        hotes.add(str(donnees["hostname"]).upper())
    return {"partages": {p.nom for p in partages},
            "groupes": {n for (n,) in (await db.execute(select(GroupeCible.nom))).all()},
            "reprises": reprises, "hotes": hotes, "inchanges": inchanges}


async def executer(db: AsyncSession, donnees: dict, modele: Modele = proposer_par_ia,
                   ctx: Contexte | None = None) -> Resultat:
    """Demande, contrôle, écrit (`par=ia`). Rend le bilan, le nombre de lignes retenues et les rejets."""
    ctx = ctx or await contexte_depuis_base(db)
    reponse = await modele(donnees, ctx)
    connus = await connus_depuis_base(db, donnees)
    p, rejets = controler(reponse, donnees, connus)
    retenues = len(p.partages) + len(p.groupes) + len(p.droits) + len(p.lecteurs)
    bilan = await regles.ecrire(db, p, PAR)
    if rejets:
        log.info("partages_ia_rejets", nb=len(rejets), exemples=[r["raison"] for r in rejets[:3]])
    return Resultat(bilan=bilan, retenues=retenues, rejets=rejets)
