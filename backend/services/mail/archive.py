"""
Archiver un mail dans la GED — plan mails-ecrire-boite, étape 2 (24/12/2026)
=============================================================================
Le mail d'origine (`.eml`, tel que le serveur le garde) est relu en LECTURE SEULE sur la boîte, examiné par
l'antivirus, écrit sur le NAS puis indexé comme n'importe quel document — la même chaîne que le rangement
d'une pièce jointe (`pieces.ranger`). Rien n'est écrit dans la boîte, rien n'y est effacé.

Où (décision B7) : à côté des pièces jointes déjà rangées de ce mail s'il y en a, sinon
`<racine d'archivage>/Mails/<Catégorie>/<AAAA>` — la racine se règle dans Paramètres › Communication
(`mail_archive_racine`) ; sans racine et sans pièce rangée, la personne choisit le dossier dans la liste
fermée de ses profils de rangement. Nom : `AAAA-MM-JJ_<expéditeur>_<objet>.eml`.

Un mail archivé deux fois = un seul fichier (la ligne `mail_archives` est unique par mail ; une copie exacte déjà
dans la GED est seulement liée). « Annuler » : le `.eml` part en quarantaine `DOUBLON-MATOTEQUE` à côté de son
dossier, journalisé, sa fiche est retirée — comme une pièce (`execution.defaire_rangement`).
"""

from __future__ import annotations

import re
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

from logger import get_logger

log = get_logger(__name__)

TYPE_JOB = "mail_archiver"
SOUS_DOSSIER = "Mails"
OBJET_MAX = 60
TAG = "mail archivé"

STATUTS = ("en_cours", "archive", "erreur", "annule")


class ErreurArchive(Exception):
    """Motif lisible d'un archivage impossible (message pour la personne)."""


# ─── Pur ──────────────────────────────────────────────────────────────────────────────────────────

def _segment(texte: str | None, defaut: str) -> str:
    t = re.sub(r"[\\/:*?\"<>|\x00-\x1f]+", "", texte or "")
    t = re.sub(r"[\s_]+", " ", t).strip(" .")
    return t or defaut


def nom_eml(mail) -> str:
    """`AAAA-MM-JJ_<expéditeur>_<objet>.eml`, sûr pour un NAS. PURE."""
    from services.scan_service import nom_sur
    quand = mail.date or datetime.now(tz=timezone.utc)
    exp = mail.expediteur_nom or (mail.expediteur or "").split("@", 1)[0]
    objet = _segment(mail.objet, "sans objet")
    if len(objet) > OBJET_MAX:
        objet = objet[:OBJET_MAX].rstrip(" -,;")
    nom = f"{quand.strftime('%Y-%m-%d')}_{_segment(exp, 'inconnu')}_{objet}.eml"
    return nom_sur(nom) or f"{quand.strftime('%Y-%m-%d')}_mail.eml"


def dossier_sous_racine(racine: str, categorie: str | None, quand: datetime | None) -> str:
    """`<racine>/Mails/<Catégorie>/<AAAA>` (B7). PURE."""
    from services.mail.tri import LIBELLES
    quand = quand or datetime.now(tz=timezone.utc)
    libelle = LIBELLES.get(categorie or "", "Divers")
    base = racine.strip().replace("\\", "/").rstrip("/")
    return f"{base}/{SOUS_DOSSIER}/{_segment(libelle, 'Divers')}/{quand.strftime('%Y')}"


def racine_valide(racine: str) -> str | None:
    """Motif de refus d'une racine d'archivage, ou None. `smb://hote/partage[/…]`, ou un dossier local absolu
    sous la racine documents. Vide = pas de racine (choix à la main)."""
    from services import scan_service
    r = (racine or "").strip().replace("\\", "/")
    if not r:
        return None
    if "/../" in f"/{r}/" or r.startswith("../"):
        return "remontée de dossier interdite"
    if r.startswith("smb://"):
        return None if scan_service.parse_smb(r) else "forme attendue : smb://hote/partage/dossier"
    if not r.startswith("/"):
        return "un dossier smb://hote/partage/… ou un chemin absolu sous la racine documents"
    return None if scan_service.local_autorise(r) else "ce dossier local n'est pas sous la racine documents"


def racine_reglee() -> str:
    from services import runtime_config
    return (runtime_config.effective("mail_archive_racine") or "").strip()


def archive_dict(a) -> dict | None:
    if a is None:
        return None
    return {"id": str(a.id), "mail_id": str(a.mail_id) if a.mail_id else None, "statut": a.statut,
            "dossier": a.dossier, "nom": a.nom, "chemin": a.chemin,
            "document_id": str(a.document_id) if a.document_id else None, "erreur": a.erreur,
            "archive_le": a.archive_le.isoformat() if a.archive_le else None}


# ─── Où archiver ──────────────────────────────────────────────────────────────────────────────────

def _parent(chemin: str) -> str:
    return chemin.replace("\\", "/").rsplit("/", 1)[0]


async def dossier_des_pieces(db, mail) -> str | None:
    """Le dossier d'une pièce jointe de CE mail déjà rangée (la plus récente), ou None."""
    from sqlalchemy import select

    from models.mail import MailPiece
    chemin = (await db.execute(select(MailPiece.chemin).where(
        MailPiece.mail_id == mail.id, MailPiece.statut == "range", MailPiece.chemin.is_not(None))
        .order_by(MailPiece.range_le.desc().nullslast()).limit(1))).scalar_one_or_none()
    return _parent(chemin) if chemin else None


async def dossier_propose(db, mail) -> tuple[str | None, str]:
    """(dossier, origine) : `pieces` (à côté des PJ rangées), `racine` (réglage), ou (None, `aucun`)."""
    d = await dossier_des_pieces(db, mail)
    if d:
        return d, "pieces"
    racine = racine_reglee()
    if racine:
        return dossier_sous_racine(racine, mail.categorie, mail.date), "racine"
    return None, "aucun"


def dossier_autorise(dossier: str, *, pieces: str | None, racine: str) -> bool:
    """Un dossier choisi « libre » n'est accepté que sous celui des PJ rangées ou sous la racine réglée. PURE."""
    from services.scan_service import dans_dossier
    d = (dossier or "").strip().replace("\\", "/").rstrip("/")
    if not d:
        return False
    if pieces and dans_dossier(d, pieces):
        return True
    return bool(racine) and dans_dossier(d, racine.replace("\\", "/").rstrip("/"))


# ─── Archiver ─────────────────────────────────────────────────────────────────────────────────────

async def archive_du_mail(db, mail):
    from sqlalchemy import select

    from models.mail import MailArchive
    return (await db.execute(select(MailArchive).where(MailArchive.mail_id == mail.id))).scalar_one_or_none()


def preparer(db, archive, compte, mail, *, dossier: str, nom: str | None):
    """Crée ou remet la ligne d'archivage en `en_cours` (dans la session de l'appelant)."""
    from models.mail import MailArchive
    if archive is None:
        archive = MailArchive(compte_id=compte.id, mail_id=mail.id)
        db.add(archive)
    archive.expediteur, archive.expediteur_nom, archive.objet = mail.expediteur, mail.expediteur_nom, mail.objet
    archive.date_mail, archive.categorie = mail.date, mail.categorie
    archive.statut, archive.erreur = "en_cours", None
    archive.dossier, archive.nom = dossier, nom or nom_eml(mail)
    archive.chemin, archive.document_id, archive.sha256, archive.archive_le = None, None, None, None
    return archive


async def archiver(db, archive, compte, mail, *, lecteur=None, indexer=None) -> dict:
    """
    Écrit le mail (`.eml`) dans `archive.dossier` sous `archive.nom`, puis l'indexe. Copie exacte d'un document
    indexé : aucun fichier écrit, l'archive est liée à la fiche existante. Le commit reste à l'appelant.
    """
    import hashlib

    from services import scan_service
    from services.mail import pieces
    from services.mail.originaux import lire_original
    from services.mail.tri import LIBELLES

    contenu = await (lecteur or (lambda c, m: lire_original(db, c, m)))(compte, mail)
    sha = hashlib.sha256(contenu).hexdigest()
    archive.sha256 = sha
    chemin = pieces._temporaire(contenu, archive.nom)
    try:
        sain, signature = await pieces._antivirus(chemin)
        if not sain:
            raise ErreurArchive(f"Menace détectée par l'antivirus : {signature}")
        maintenant = datetime.now(tz=timezone.utc)
        async with pieces._vue_de(db, compte) as vue:
            deja = await pieces.deja_dans_la_ged(vue, sha)
        if deja:
            archive.document_id, archive.chemin = uuid.UUID(deja["document_id"]), deja["chemin"]
            archive.statut, archive.erreur, archive.archive_le = "archive", None, maintenant
            log.info("Mail déjà dans la GED — lié", archive=str(archive.id), document=deja["document_id"])
            return {"document_id": deja["document_id"], "chemin": deja["chemin"], "deja": True}
        if not archive.dossier:
            raise ErreurArchive("Choisissez le dossier où archiver ce mail.")
        double = chemin.parent / f"envoi-{uuid.uuid4().hex}.eml"
        shutil.copyfile(chemin, double)
        final = await scan_service.deplacer(db, str(double), archive.dossier, archive.nom)
        # Collision de nom : `deplacer` a écrit `…_(1).eml` — la ligne garde le nom RÉEL (l'annulation s'y fie).
        archive.nom = final.replace("\\", "/").rsplit("/", 1)[-1]
        lu = chemin if final.startswith("smb://") else Path(final)
        try:
            doc_id = await (indexer or (lambda c, f: pieces._indexer(db, c, f)))(lu, final)
        except Exception as e:  # noqa: BLE001 — le fichier EST écrit : un nouvel essai en ferait une 2ᵉ copie
            log.warning("Mail archivé mais non indexé", archive=str(archive.id), chemin=final,
                        erreur=str(e) or type(e).__name__)
            await db.rollback()
            archive.statut, archive.chemin, archive.archive_le, archive.sha256 = "archive", final, maintenant, sha
            archive.erreur = ("Écrit dans le dossier, mais pas encore indexé : la synchronisation de la source "
                              "le reprendra.")
            return {"document_id": None, "chemin": final, "deja": False, "indexee": False}
        tags = [TAG] + ([LIBELLES[mail.categorie]] if mail.categorie in LIBELLES else [])
        await pieces._ajouter_tags(db, uuid.UUID(doc_id), tags)
        archive.document_id, archive.chemin = uuid.UUID(doc_id), final
        archive.statut, archive.erreur, archive.archive_le = "archive", None, maintenant
        log.info("Mail archivé dans la GED", archive=str(archive.id), document=doc_id, chemin=final)
        return {"document_id": doc_id, "chemin": final, "deja": False}
    finally:
        pieces._effacer(chemin)


async def annuler(db, archive) -> None:
    """Le `.eml` part en quarantaine (journalisé), sa fiche est retirée ; une copie liée est seulement déliée."""
    from models.document import Document
    from models.reorg import ReorgMove
    from services import scan_service
    from services.mail import execution
    if archive.statut != "archive":
        raise ErreurArchive("Ce mail n'est pas archivé.")
    # Copie exacte liée (pas écrite par nous) : le chemin de la fiche n'est pas `dossier/nom` → on délie seulement.
    deja = bool(archive.chemin and archive.chemin.replace("\\", "/") != f"{archive.dossier}/{archive.nom}")
    if archive.chemin and not deja:
        nom = archive.chemin.replace("\\", "/").rsplit("/", 1)[-1]
        nouveau = await scan_service.deplacer(db, archive.chemin, execution.dossier_quarantaine(archive.chemin), nom)
        db.add(ReorgMove(batch_id=archive.id, document_id=archive.document_id, chemin_source=archive.chemin,
                         chemin_dest=nouveau, origine=execution.ORIGINE_QUARANTAINE))
        if archive.document_id:
            doc = await db.get(Document, archive.document_id)
            if doc is not None:
                await db.delete(doc)
                await db.flush()
        log.info("Mail archivé mis en quarantaine", archive=str(archive.id), chemin=nouveau)
    archive.statut, archive.erreur = "annule", None
    archive.chemin, archive.document_id, archive.archive_le = None, None, None


async def archives_par_mail(db, mail_ids) -> dict[str, dict]:
    """{id du mail: archive} pour la liste « Mes mails » — une requête pour toute la page."""
    from sqlalchemy import select

    from models.mail import MailArchive
    ids = [i for i in mail_ids if i]
    if not ids:
        return {}
    rows = (await db.execute(select(MailArchive).where(MailArchive.mail_id.in_(ids),
                                                        MailArchive.statut != "annule"))).scalars().all()
    return {str(a.mail_id): archive_dict(a) for a in rows}


# ─── Tâche du worker ──────────────────────────────────────────────────────────────────────────────

from database import AsyncSessionLocal  # noqa: E402
from services.job_worker import JobContext, register  # noqa: E402


@register(TYPE_JOB)
async def handler_mail_archiver(ctx: JobContext) -> dict:
    """Archive un mail (clic de la personne, ou suite `archiver_ged` de l'automate — étape 5, `action_id` : la ligne
    du journal reçoit le verdict, faite ou à décider) : relu, examiné, écrit, indexé."""
    from models.mail import MailArchive, MailCompte, MailMessage
    from services.mail import execution

    aid, action_id = ctx.parametres["archive_id"], ctx.parametres.get("action_id")
    await ctx.report(10, "Archivage du mail…")
    async with AsyncSessionLocal() as db:
        archive = await db.get(MailArchive, uuid.UUID(aid))
        if archive is None or archive.statut != "en_cours":
            await execution.noter_resultat(db, action_id, erreur="l'archive n'est plus en cours")
            await db.commit()
            return {"archive_id": aid, "ignore": True}
        compte = await db.get(MailCompte, archive.compte_id)
        mail = await db.get(MailMessage, archive.mail_id) if archive.mail_id else None
        if mail is None:
            archive.statut, archive.erreur = "erreur", "Le mail n'est plus dans la fenêtre relevée : il ne peut plus être lu."
            await execution.noter_resultat(db, action_id, erreur=archive.erreur)
            await db.commit()
            return {"archive_id": aid, "erreur": archive.erreur}
        try:
            r = await archiver(db, archive, compte, mail)
            await execution.noter_resultat(db, action_id, resultat=r)
            await db.commit()
        except Exception as e:  # noqa: BLE001 — la fenêtre le dit, l'archive reste à refaire
            motif = str(e) if isinstance(e, (ErreurArchive, RuntimeError, ValueError)) else \
                "Archivage impossible : réessayez, ou vérifiez l'accès au dossier."
            await db.rollback()
            archive = await db.get(MailArchive, uuid.UUID(aid))
            if archive is not None:
                archive.statut, archive.erreur = "erreur", motif
            await execution.noter_resultat(db, action_id, erreur=motif)
            await db.commit()
            log.warning("Archivage d'un mail échoué", archive=aid, erreur=str(e) or type(e).__name__)
            return {"archive_id": aid, "erreur": motif}
    await ctx.report(100, "Mail archivé")
    return {"archive_id": aid, **r}
