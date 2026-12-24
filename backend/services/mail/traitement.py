"""
Traitement automatique des mails — la SUITE PRÉVUE (plan mails-traitement-automatique, étape 1, 23/12/2026)
=====================================================================================================
Chaque mail trié (catégorie posée par une règle, l'IA locale ou la personne) reçoit une **suite prévue**,
d'après le tableau du plan (§ 4) :

| Catégorie                                   | Suite                                                         |
|---------------------------------------------|---------------------------------------------------------------|
| Factures, Banque, Santé, Administratif      | `ranger_piece` (chaque PJ dont la proposition est sûre) + `creer_tache` |
| Rendez-vous                                 | `proposer_rdv`                                                |
| Commandes                                   | `marquer_traite` + `creer_tache` (suivi de livraison, si une date est lue — étape 3) |
| statut proposé « à répondre » (Famille…)    | `preparer_reponse`                                            |
| Information, Lettres d'info, Supervision    | `marquer_traite`                                              |

**Étape 1 = à blanc** : ce module ÉCRIT les suites dans `mail_actions` (état `prevue` ou `a_decider`) et
n'en EXÉCUTE aucune lui-même — l'exécution est dans `execution.py` (étapes 2 à 4 : `marquer_traite`, `ranger_piece`,
`creer_tache`, `proposer_rdv`, `preparer_reponse`), appelée en fin de passe pour les lignes `prevue` + `actif`.

Trois garde-fous (plan § 4) : le **seuil de confiance** (`mail_auto_seuil`, en dessous : `a_decider`, avec la
raison) ; le **journal** (une ligne par suite, rejouable : unicité mail + action + cible) ; les
**interrupteurs** — mode global (`mail_auto_mode` : eteint | a_blanc | actif), catégories ouvertes (A1,
`mail_auto_categories`) et boîte ouverte par sa personne (A4, `MailCompte.traitement_auto`). Une suite n'est
« actif » que si les trois le permettent ; sinon elle est `a_blanc` (montrée, jamais faite).

Un mail dont la personne a posé le statut à la main n'a pas de suite : elle s'en est occupée. Un mail dont
une pièce jointe attend encore la proposition de l'IA n'a pas encore de suite pour cette pièce : la
prochaine passe (après le lot `mail_pj`) la complétera.
"""
from __future__ import annotations

from logger import get_logger
from services.mail import tri

log = get_logger(__name__)

TYPE_JOB = "mail_traitement"
MODES = ("eteint", "a_blanc", "actif")
ETATS = ("prevue", "a_decider", "en_cours", "faite", "annulee")

#: Libellés des actions (codes partagés avec le frontend, utils/mails.ts).
ACTIONS: dict[str, str] = {
    "ranger_piece": "ranger la pièce jointe",
    "creer_tache": "créer une tâche",
    "proposer_rdv": "proposer le rendez-vous",
    "preparer_reponse": "préparer un brouillon de réponse",
    "marquer_traite": "marquer traité",
    # Plan mails-ecrire-boite, étape 3 : déplacement fait par la personne (mode « manuel »), annulable.
    "classer_dossier": "classer dans un dossier",
    # Étape 4 : mise à la corbeille (annulable) et suppression définitive (trace sans mail, jamais annulable).
    "supprimer": "mettre à la corbeille",
    "supprimer_definitivement": "supprimer définitivement",
    # Étape 5 : archivage (.eml) dans la GED par l'automate — avec `classer_dossier` et `supprimer` en automatique,
    # voir `suites_boite.py`.
    "archiver_ged": "archiver dans la GED",
    # Étape 6 : désabonnement PROPOSÉ (toujours à décider, fait depuis « Mes abonnements » avec l'accord de la
    # personne — sortie Internet), et liste noire proposée quand une lettre revient après la désinscription.
    "desinscrire": "se désinscrire",
    "marquer_indesirable": "marquer indésirable (liste noire)",
}
A_RANGER_ET_TACHE = ("factures", "banque", "sante", "administratif")
TRAITE_SANS_RIEN = ("information", "lettres_info", "supervision")
#: Confiance attribuée au tri selon qui l'a posé : une règle ou la personne ne se trompent pas ; l'IA locale
#: n'annonce pas de score gardé (le statut n'est déjà proposé qu'au-dessus de `tri.STATUT_CONFIANCE_MIN`) : on
#: lui prête le seuil par défaut (0,8) — monter le seuil au-dessus envoie tout tri par l'IA en « à décider ».
CONFIANCE_TRI = {"regle": 1.0, "utilisateur": 1.0, "ia": 0.8}
LOT_MAX = 200     # mails examinés par passe


# ─── Pur ──────────────────────────────────────────────────────────────────────────────────────────

def confiance_du_tri(categorie_par: str | None) -> float | None:
    return CONFIANCE_TRI.get(categorie_par or "")


def lire_categories(texte: str | None) -> tuple[str, ...]:
    """« factures, banque » → ('factures', 'banque'), sans doublon ni inconnue."""
    vues: list[str] = []
    for brut in (texte or "").split(","):
        c = brut.strip().lower()
        if c in tri.CATEGORIES and c not in vues:
            vues.append(c)
    return tuple(vues)


def categories_inconnues(texte: str | None) -> list[str]:
    return [b.strip() for b in (texte or "").split(",") if b.strip() and b.strip().lower() not in tri.CATEGORIES]


def _suite(action: str, raison: str, confiance: float | None, seuil: float, cible: str = "") -> dict:
    """Une action, `prevue` si la confiance atteint le seuil (ou n'est pas mesurable), sinon `a_decider`."""
    sous_seuil = confiance is not None and confiance < seuil
    return {"action": action, "cible": cible, "raison": raison, "confiance": confiance,
            "etat": "a_decider" if sous_seuil else "prevue"}


def suite_prevue(categorie: str | None, statut: str | None, pieces: list | None, confiance: float | None, *,
                 seuil: float = 0.8) -> list[dict]:
    """
    La suite prévue d'un mail — PURE. `categorie` : liste fermée D-10 (None = pas encore trié : rien) ;
    `statut` : le statut proposé (ou posé) ; `pieces` : objets avec `id`, `statut` et `proposition` (les
    `MailPiece` du mail, ou leurs doubles en test) ; `confiance` : celle du tri (None = inconnue).
    Rend des dicts {action, cible, raison, confiance, etat}.
    """
    if not categorie or categorie not in tri.CATEGORIES:
        return []
    suites: list[dict] = []
    if categorie in tri.SANS_STATUT:
        statut = None   # T-4 : une information n'est jamais « à traiter » ni « à répondre »
    libelle = tri.LIBELLES.get(categorie, categorie)
    if statut == "a_repondre":
        suites.append(_suite("preparer_reponse", f"{libelle} : une réponse est attendue", confiance, seuil))
        return suites
    if categorie in A_RANGER_ET_TACHE:
        suites.extend(_suites_pieces(pieces or [], seuil))
        suites.append(_suite("creer_tache", f"{libelle} : à payer ou à contrôler, avec l'échéance lue dans le mail",
                             confiance, seuil))
    elif categorie == "rendez_vous":
        suites.append(_suite("proposer_rdv", "Rendez-vous : à proposer dans l'agenda, à accepter ou refuser",
                             confiance, seuil))
    elif categorie == "commandes":
        suites.append(_suite("marquer_traite", "Commande : rien à faire sauf litige", confiance, seuil))
        # Étape 3 : la date de livraison est lue dans le mail par le job ; sans date, la ligne s'annule d'elle-même.
        suites.append(_suite("creer_tache", "Commande : suivre la livraison, si une date est lue dans le mail",
                             confiance, seuil, cible="livraison"))
    elif categorie in TRAITE_SANS_RIEN:
        suites.append(_suite("marquer_traite", f"{libelle} : aucune action attendue", confiance, seuil))
    # Prioritaire et Famille sans question : la personne décide, rien d'automatique (plan § 4).
    return suites


def _suites_pieces(pieces: list, seuil: float) -> list[dict]:
    """Une suite par pièce jointe dont l'IA a fait une proposition : sûre → prévue ; douteuse → à décider.
    Une pièce pas encore proposée (`a_proposer`, `en_cours`) attend ; une pièce rangée, ignorée ou refusée n'a rien."""
    from services.mail import pieces as _pieces
    suites = []
    for p in pieces:
        if getattr(p, "statut", None) != "a_ranger":
            continue
        prop = getattr(p, "proposition", None) or {}
        cible = str(getattr(p, "id", "") or "")
        nom = getattr(p, "nom", None) or "pièce jointe"
        if _pieces.est_sure(p, seuil):
            dest = prop.get("destination") or "le dossier proposé"
            suites.append({"action": "ranger_piece", "cible": cible, "confiance": float(prop.get("confiance") or 1.0),
                           "raison": f"{nom} → {dest}", "etat": "prevue"})
        else:
            pourquoi = ("un document presque identique existe déjà" if prop.get("proche")
                        else "proposition de rangement peu sûre" if prop.get("destination")
                        else "aucune proposition de rangement")
            suites.append({"action": "ranger_piece", "cible": cible,
                           "confiance": float(prop["confiance"]) if prop.get("confiance") is not None else None,
                           "raison": f"{nom} : {pourquoi}", "etat": "a_decider"})
    return suites


def mode_effectif(mode_global: str, categorie: str | None, categories_ouvertes: tuple[str, ...],
                  boite_ouverte: bool) -> str:
    """`actif` seulement quand le mode global l'est, la catégorie est ouverte (A1) et la boîte aussi (A4)."""
    if mode_global == "actif" and categorie in categories_ouvertes and boite_ouverte:
        return "actif"
    return "a_blanc"


# ─── Réglages ─────────────────────────────────────────────────────────────────────────────────────

def reglages() -> dict:
    from services import runtime_config
    mode = (runtime_config.effective("mail_auto_mode") or "eteint").strip()
    try:
        seuil = float((runtime_config.effective("mail_auto_seuil") or "0.8").replace(",", "."))
    except ValueError:
        seuil = 0.8
    return {"mode": mode if mode in MODES else "eteint", "seuil": min(1.0, max(0.0, seuil)),
            "categories": lire_categories(runtime_config.effective("mail_auto_categories"))}


# ─── Lot de fond ──────────────────────────────────────────────────────────────────────────────────

async def enfiler_si_besoin(db, compte_id, libelle: str | None = None) -> bool:
    """Une passe de calcul des suites pour cette boîte, sauf mode éteint ou passe déjà en attente."""
    from sqlalchemy import text

    from services.job_worker import enqueue
    if reglages()["mode"] == "eteint":
        return False
    deja = (await db.execute(text(
        "SELECT 1 FROM jobs WHERE type = :t AND statut IN ('pending', 'running') "
        "AND parametres->>'compte_id' = :c LIMIT 1"), {"t": TYPE_JOB, "c": str(compte_id)})).first()
    if deja:
        return False
    await enqueue(db, TYPE_JOB, {"compte_id": str(compte_id), "libelle": libelle or ""})
    return True


def candidats(MailMessage):
    """Les mails qui ont une suite à calculer : triés (catégorie posée), sans statut posé à la main, dans la
    vue principale (pas les indésirables)."""
    from sqlalchemy import and_, or_
    return and_(MailMessage.categorie.is_not(None), MailMessage.statut.is_(None),
                MailMessage.indesirable.is_not(True),
                or_(MailMessage.dossier == "INBOX", MailMessage.indesirable.is_(False)))


async def calculer(compte_id) -> dict:
    """
    Écrit les suites prévues manquantes des mails d'une boîte (au plus LOT_MAX, les plus récents d'abord), puis
    FAIT celles qui sont `prevue` et `actif` parmi les actions sans risque (étape 2 : `execution.EXECUTABLES`).
    Rejouable : une suite déjà écrite (même mail, action, cible) n'est jamais réécrite — ni une annulée — et une
    suite faite n'est jamais refaite. Le mode des lignes encore ouvertes suit les réglages du moment.
    Puis le résumé du jour de la personne est écrit ou mis à jour (étape 5, `resume.signaler`).
    Plan mails-ecrire-boite, étape 5 : les suites qui ÉCRIVENT (archiver dans la GED, classer, corbeille) et la
    purge de la corbeille sont dans `suites_boite`, appelé ici dans le même ordre : écrire, exécuter, purger.
    """
    from sqlalchemy import select

    from models.mail import MailAction, MailCompte, MailMessage, MailPiece
    from services.mail import desabonnement, execution, resume, suites_boite

    r = reglages()
    if r["mode"] == "eteint":
        return {"ignore": True, "mode": "eteint"}
    rb = suites_boite.reglages()
    async with AsyncSessionLocal() as db:
        c = await db.get(MailCompte, compte_id)
        if c is None:
            return {"ignore": True}
        await _annuler_posees_a_la_main(db, compte_id)
        lot = (await db.execute(select(MailMessage).where(MailMessage.compte_id == compte_id, candidats(MailMessage))
                                .order_by(MailMessage.date.desc().nullslast()).limit(LOT_MAX))).scalars().all()
        ids = [m.id for m in lot]
        pieces = list((await db.execute(select(MailPiece).where(MailPiece.mail_id.in_(ids)))).scalars().all()) if ids else []
        actions = list((await db.execute(select(MailAction).where(MailAction.mail_id.in_(ids)))).scalars().all()) if ids else []
        bilan = {"examines": len(lot), "mode": r["mode"], **_ecrire_suites(db, c, lot, pieces, actions, r, rb)}
        ecrit = await suites_boite.ecrire(db, c, lot, pieces, actions, r, rb)
        bilan["ecrites"] += ecrit["ecrites"]
        bilan["a_decider"] += ecrit["a_decider"]
        # Étape 6 : désabonnement proposé (jamais fait seul) et liste noire après un retour — toujours à décider.
        mode_lettres = mode_effectif(r["mode"], "lettres_info", r["categories"], bool(c.traitement_auto))
        prop = await desabonnement.proposer(db, c, actions, mode=mode_lettres)
        prop["ecrites"] += await desabonnement.proposer_liste_noire(db, c, lot, actions, mode=mode_lettres)
        bilan["ecrites"] += prop["ecrites"]
        bilan["a_decider"] += prop["ecrites"]
        bilan["desabonnements"] = prop
        await db.flush()
        mails_par_id = {m.id: m for m in [*lot, *ecrit["mails"]]}
        pieces_par_id = {str(p.id): p for p in [*pieces, *ecrit["pieces"]]}
        fait = await execution.executer_lot(db, c, actions, mails_par_id, pieces_par_id)
        boite = await suites_boite.executer_lot(db, c, actions, mails_par_id, pieces_par_id)
        bilan["executees"] = fait["executees"] + boite["executees"]
        bilan["a_decider"] += fait["a_decider"] + boite["a_decider"]
        bilan["reportees"] = boite["reportees"]
        await db.flush()
        bilan["purge"] = await suites_boite.purger_corbeille(db, c, r, rb)
        bilan["resume"] = await resume.signaler(db, c.utilisateur_id)   # étape 5 : un résumé par jour et par personne
        await db.commit()
        if bilan["ecrites"] or bilan["executees"]:
            log.info("Suites des mails calculées", compte=str(compte_id), **{k: v for k, v in bilan.items() if k != "mode"})
        return bilan


def _ecrire_suites(db, c, lot, pieces, actions: list, r: dict, rb: dict | None = None) -> dict:
    """Ajoute à `actions` (et à la session) les suites manquantes ; remet le mode des lignes ouvertes."""
    from models.mail import MailAction
    from services.mail import suites_boite
    pieces_par_mail: dict = {}
    for p in pieces:
        pieces_par_mail.setdefault(p.mail_id, []).append(p)
    deja = {(a.mail_id, a.action, a.cible) for a in actions}
    bilan = {"ecrites": 0, "a_decider": 0}
    for m in lot:
        mode = mode_effectif(r["mode"], m.categorie, r["categories"], bool(c.traitement_auto))
        for a in actions:
            if a.mail_id == m.id and a.etat in ("prevue", "a_decider"):
                a.mode = suites_boite.mode_de(a.action, mode, rb) if rb is not None else mode
        for s in suite_prevue(m.categorie, m.statut_propose, pieces_par_mail.get(m.id), confiance_du_tri(m.categorie_par),
                              seuil=r["seuil"]):
            if (m.id, s["action"], s["cible"]) in deja:
                continue
            a = MailAction(compte_id=c.id, mail_id=m.id, action=s["action"], cible=s["cible"], raison=s["raison"],
                           confiance=s["confiance"], etat=s["etat"], mode=mode, categorie=m.categorie, objet=m.objet,
                           expediteur=m.expediteur)
            db.add(a)
            actions.append(a)
            deja.add((m.id, s["action"], s["cible"]))
            bilan["ecrites"] += 1
            bilan["a_decider"] += int(s["etat"] == "a_decider")
    return bilan


async def _annuler_posees_a_la_main(db, compte_id) -> int:
    """Un mail dont la personne a posé le statut n'est JAMAIS retraité : ses suites encore ouvertes sont annulées."""
    from datetime import datetime, timezone

    from sqlalchemy import func, select, update

    from models.mail import MailAction, MailMessage
    from services.mail.execution import MOTIF_MAIN
    posees = select(MailMessage.id).where(MailMessage.compte_id == compte_id, MailMessage.statut.is_not(None))
    res = await db.execute(update(MailAction).where(
        MailAction.compte_id == compte_id, MailAction.etat.in_(("prevue", "a_decider")), MailAction.mail_id.in_(posees))
        .values(etat="annulee", annulee_le=datetime.now(tz=timezone.utc),
                raison=func.coalesce(MailAction.raison, "") + f" — {MOTIF_MAIN}")
        .execution_options(synchronize_session=False))
    return res.rowcount or 0


# ─── Lecture pour l'écran ─────────────────────────────────────────────────────────────────────────

def action_dict(a) -> dict:
    return {"id": str(a.id), "action": a.action, "libelle": ACTIONS.get(a.action, a.action), "cible": a.cible or None,
            "raison": a.raison, "confiance": a.confiance, "etat": a.etat, "mode": a.mode,
            "faite_le": a.faite_le.isoformat() if a.faite_le else None,
            "annulee_le": a.annulee_le.isoformat() if a.annulee_le else None,
            # Étape 3 : l'objet créé (tâche / RDV), pour le montrer sous la ligne ; étape 4 : le brouillon préparé.
            "objet": objet_cree(a), "brouillon": brouillon_prepare(a)}


def objet_cree(a) -> dict | None:
    lie = a.objet_lie or {}
    if a.etat != "faite" or not lie.get("uid"):
        return None
    return {"quoi": lie.get("quoi"), "titre": lie.get("titre"), "date": lie.get("date"), "id": lie.get("id")}


def brouillon_prepare(a) -> dict | None:
    from services.mail import brouillons
    return brouillons.resume(a)


async def suites_par_mail(db, mail_ids) -> dict[str, list[dict]]:
    """{id du mail: [suites]} pour la liste « Mes mails » — une requête pour toute la page."""
    from sqlalchemy import select

    from models.mail import MailAction
    ids = [i for i in mail_ids if i]
    if not ids:
        return {}
    rows = (await db.execute(select(MailAction).where(MailAction.mail_id.in_(ids))
                             .order_by(MailAction.created_at, MailAction.action))).scalars().all()
    out: dict[str, list[dict]] = {}
    for a in rows:
        out.setdefault(str(a.mail_id), []).append(action_dict(a))
    return out


def a_decider(MailMessage):
    """Filtre « À décider » : les mails dont au moins une suite attend la personne."""
    from sqlalchemy import exists, select

    from models.mail import MailAction
    return exists(select(MailAction.id).where(MailAction.mail_id == MailMessage.id, MailAction.etat == "a_decider"))


from database import AsyncSessionLocal  # noqa: E402
from services.job_worker import JobContext, register  # noqa: E402


@register(TYPE_JOB)
async def handler_mail_traitement(ctx: JobContext) -> dict:
    import uuid
    return await calculer(uuid.UUID(ctx.parametres["compte_id"]))
