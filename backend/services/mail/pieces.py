"""
Pièces jointes rangées — plan mails-tri-pj, M5 (étape 17 du plan mails)
=======================================================================
Pour chaque pièce jointe UTILE d'un mail relevé (PDF, bureautique, image de document — pas les logos
ni les signatures), l'IA LOCALE propose où la ranger, avec LE MÊME CONTRAT que la proposition des
scans (`scan_proposition` : profils visibles de la personne, liste fermée des dossiers, nom nettoyé,
tags, confiance, raison) — réutilisé, pas recopié. Rien n'est écrit sans un clic :

1. **inventaire** (à la relève, sans IA ni réseau) : une ligne `mail_pieces` par PJ utile des mails de
   la réception (jamais un indésirable) ; une PJ non rangée dont le mail sort de la fenêtre est oubliée ;
2. **proposition** (lot de fond `mail_pj`, IA LOCALE, jamais GECO — D-8) : la pièce est lue sur la
   boîte en LECTURE SEULE (`BODY.PEEK`, dossier ouvert `readonly`), passée à ClamAV, puis à Tika ;
   même contenu déjà dans la GED → `deja` (aucune IA) ; texte presque identique → `proche` (v1.240.0) ;
3. **rangement** (clic, tâche `mail_pj_ranger`) : la pièce est relue, ré-examinée par ClamAV,
   écrite dans le dossier choisi (SMB ou local, nom libre trouvé), puis indexée (`process_file`) ; le
   lien PJ ↔ document est gardé (`mail_pieces.document_id`). Une copie EXACTE d'un document déjà
   indexé n'est pas réécrite : la PJ est liée à la fiche existante.
"""
from __future__ import annotations

import asyncio
import hashlib
import os
import re
import shutil
import tempfile
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from pathlib import Path
from types import SimpleNamespace
from typing import Awaitable, Callable

from logger import get_logger

log = get_logger(__name__)

# ─── Quelles pièces valent un rangement (pur) ─────────────────────────────────────────────────────

TYPES_DOCUMENT = frozenset({
    "application/pdf", "application/msword", "application/vnd.ms-excel", "application/vnd.ms-powerpoint",
    "application/rtf", "text/rtf", "text/csv",
    "application/vnd.oasis.opendocument.text", "application/vnd.oasis.opendocument.spreadsheet",
    "application/vnd.oasis.opendocument.presentation",
})
PREFIXE_OFFICE = "application/vnd.openxmlformats-officedocument."
TYPES_IMAGE = frozenset({"image/jpeg", "image/png", "image/tiff", "image/heic", "image/heif"})
EXTENSIONS_UTILES = frozenset({
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".odt", ".ods", ".odp", ".rtf", ".csv",
    ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".heic",
})
EXTENSIONS_IMAGE = frozenset({".jpg", ".jpeg", ".png", ".tif", ".tiff", ".heic"})
# Un logo, une icône de réseau social ou une signature pèse quelques Ko ; une photo de document, bien plus.
IMAGE_TAILLE_MIN = 40_000
PIECE_TAILLE_MAX = 20 * 1024 * 1024
_NOM_DECORATIF = re.compile(
    r"^(image\d*|img_?\d*|logo|signature|sig|outlook|banner|banniere|icon|icone|facebook|twitter|linkedin"
    r"|instagram|youtube|spacer|pixel)\b", re.IGNORECASE)
_PARTIE = re.compile(r"^\d{1,3}(\.\d{1,3}){0,9}$")


def extension(nom: str | None) -> str:
    return os.path.splitext((nom or "").strip().lower())[1]


def utile(piece: dict | None) -> bool:
    """Une PJ de l'inventaire M1 `{partie, type, nom, taille}` mérite-t-elle une proposition ? PURE."""
    if not isinstance(piece, dict) or not _PARTIE.match(str(piece.get("partie") or "")):
        return False
    typ = (piece.get("type") or "").lower()
    nom = piece.get("nom") or ""
    ext = extension(nom)
    taille = piece.get("taille")
    if isinstance(taille, int) and taille > PIECE_TAILLE_MAX:
        return False
    image = typ in TYPES_IMAGE or (typ in ("", "application/octet-stream") and ext in EXTENSIONS_IMAGE)
    if image:
        # Une image n'est un document que si elle pèse assez et ne porte pas un nom de décoration.
        return isinstance(taille, int) and taille >= IMAGE_TAILLE_MIN and not _NOM_DECORATIF.match(nom)
    if typ in TYPES_DOCUMENT or typ.startswith(PREFIXE_OFFICE):
        return True
    return typ in ("", "application/octet-stream", "binary/octet-stream") and ext in EXTENSIONS_UTILES


def a_proposer(pieces: list | None) -> list[dict]:
    """Les PJ utiles d'un mail, une seule fois par numéro de partie. PURE."""
    vues: set[str] = set()
    sortie = []
    for p in pieces or []:
        if utile(p) and p["partie"] not in vues:
            vues.add(p["partie"])
            sortie.append(p)
    return sortie


# ─── Retrouver une pièce dans le message (pur) ────────────────────────────────────────────────────

def _feuille(noeud) -> bool:
    return not noeud.is_multipart() or noeud.get_content_type() == "message/rfc822"


def _par_numero(msg, partie: str):
    """La partie IMAP `partie` (`1`, `2.1`…) — même numérotation que `structure.pieces_jointes`."""
    if _feuille(msg):
        return msg if partie == "1" else None
    noeud = msg
    for k in partie.split("."):
        if _feuille(noeud):
            return None
        enfants = noeud.get_payload()
        i = int(k) - 1
        if not isinstance(enfants, list) or not 0 <= i < len(enfants):
            return None
        noeud = enfants[i]
    return noeud if _feuille(noeud) else None


def _charge(p) -> bytes | None:
    if p.get_content_type() == "message/rfc822":
        sous = p.get_payload()
        return sous[0].as_bytes() if isinstance(sous, list) and sous else None
    return p.get_payload(decode=True)


def extraire_partie(brut: bytes, partie: str, nom: str | None = None) -> bytes | None:
    """
    Le contenu décodé de la partie `partie` du message brut, ou None. Si le numéro ne désigne plus une
    partie du même nom (structure relue entre-temps), on retombe sur la première partie qui porte ce nom.
    """
    if not _PARTIE.match(partie or ""):
        return None
    msg = BytesParser(policy=policy.default).parsebytes(brut)
    p = _par_numero(msg, partie)
    if p is not None and (not nom or not p.get_filename() or p.get_filename() == nom):
        return _charge(p)
    if nom:
        for q in msg.walk():
            if _feuille(q) and q.get_filename() == nom:
                return _charge(q)
    return _charge(p) if p is not None else None


# ─── Inventaire (à la relève) ─────────────────────────────────────────────────────────────────────

TYPE_LOT = "mail_pj"
TYPE_DIRECT = "mail_pj_direct"
TYPE_RANGER = "mail_pj_ranger"
A_RANGER = ("a_proposer", "a_ranger")


def vue_pieces(MailMessage, MailPiece):
    """Les PJ à montrer : celles d'un mail de la vue principale (jamais d'un indésirable)."""
    from sqlalchemy import and_, or_
    return and_(MailPiece.mail_id == MailMessage.id,
                or_(and_(MailMessage.dossier == "INBOX", MailMessage.indesirable.is_not(True)),
                    and_(MailMessage.dossier == "Spam", MailMessage.indesirable.is_(False))))


async def inventorier(db, compte_id) -> int:
    """
    Une ligne par PJ utile des mails de la boîte (réception, hors indésirables) qui n'en ont pas encore,
    et l'oubli des PJ non rangées dont le mail a quitté le cache. Écrit dans la session de l'appelant.
    """
    from sqlalchemy import delete, select

    from models.mail import MailMessage, MailPiece
    # Oubli d'abord : un mail sorti de la fenêtre a déjà mis `mail_id` à NULL (ou n'existe plus).
    await db.execute(delete(MailPiece).where(
        MailPiece.compte_id == compte_id, MailPiece.statut != "range",
        (MailPiece.mail_id.is_(None)) | (~MailPiece.mail_id.in_(select(MailMessage.id)))))
    deja = {(str(mid), partie) for mid, partie in (await db.execute(
        select(MailPiece.mail_id, MailPiece.partie).where(MailPiece.compte_id == compte_id))).all()}
    mails = (await db.execute(select(MailMessage).where(
        MailMessage.compte_id == compte_id, MailMessage.pieces.is_not(None),
        MailMessage.dossier == "INBOX", MailMessage.indesirable.is_not(True)))).scalars().all()
    n = 0
    for m in mails:
        for p in a_proposer(m.pieces):
            if (str(m.id), p["partie"]) in deja:
                continue
            db.add(MailPiece(compte_id=compte_id, mail_id=m.id, partie=p["partie"], nom=(p.get("nom") or "piece")[:200],
                             type=p.get("type"), taille=p.get("taille"), expediteur=m.expediteur_nom or m.expediteur,
                             objet=m.objet, date_mail=m.date, statut="a_proposer"))
            n += 1
    if n:
        await db.flush()
    return n


async def enfiler_si_besoin(db, compte_id, libelle: str | None = None) -> bool:
    """Une tâche `mail_pj` pour la boîte s'il reste des PJ à proposer et qu'aucune n'attend déjà."""
    from sqlalchemy import func, select, text

    from models.mail import MailPiece
    from services import job_worker
    n = (await db.execute(select(func.count()).where(
        MailPiece.compte_id == compte_id, MailPiece.statut == "a_proposer"))).scalar() or 0
    if not n:
        return False
    deja = (await db.execute(text(
        "SELECT 1 FROM jobs WHERE statut IN ('pending','running') AND type = :t "
        "AND parametres->>'compte_id' = :cid LIMIT 1"), {"t": TYPE_LOT, "cid": str(compte_id)})).scalar()
    if deja:
        return False
    await job_worker.enqueue(db, TYPE_LOT, {"compte_id": str(compte_id), "cible": libelle or "", "a_proposer": n})
    return True


# ─── Lire la pièce sur la boîte (lecture seule) ───────────────────────────────────────────────────

class ErreurPiece(Exception):
    """Motif lisible, affiché tel quel sur la carte de la PJ."""


#: (compte, mail, pièce) → contenu de la pièce. Injectable (tests sans IMAP).
Lecteur = Callable[[object, object, object], Awaitable[bytes]]


async def lire_sur_boite(db, compte, mail, piece) -> bytes:
    """La pièce, relue sur la boîte en LECTURE SEULE : le mail n'est ni marqué lu, ni déplacé."""
    from services.mail import lecture
    from services.mail.releve import secret_de

    if mail is None:
        raise ErreurPiece("Le mail n'est plus dans la fenêtre relevée : la pièce ne peut plus être lue.")
    if mail.taille and mail.taille > lecture.TAILLE_MAX:
        raise ErreurPiece("Mail trop volumineux pour être rapatrié.")
    try:
        dossier = lecture.dossier_imap(compte, mail)
        secret = await secret_de(db, compte)
        bruts = await asyncio.to_thread(
            lecture._lire_plusieurs_sync, (compte.imap_hote, compte.imap_port, compte.imap_chiffrement),
            compte.imap_verifier_tls, compte.identifiant, secret, dossier, mail.uidvalidity, [mail.uid])
    except lecture.ErreurLecture as e:
        raise ErreurPiece(str(e)) from e
    except Exception as e:  # noqa: BLE001 — tout échec IMAP devient un motif lisible
        from services.mail import connexion
        raise ErreurPiece(connexion.traduire(e, "IMAP")) from e
    brut = bruts.get(mail.uid)
    if brut is None:
        raise ErreurPiece("Ce mail n'est plus sur le serveur (supprimé, déplacé, ou boîte réorganisée).")
    contenu = extraire_partie(brut, piece.partie, piece.nom)
    if contenu is None:
        raise ErreurPiece("Pièce jointe introuvable dans le mail.")
    return contenu


def _temporaire(contenu: bytes, nom: str) -> Path:
    """Le contenu dans un fichier temporaire qui garde l'extension (Tika et ClamAV s'en servent)."""
    from services.scan_service import nom_sur
    dossier = Path(tempfile.mkdtemp(prefix="mats-pj-"))
    chemin = dossier / (nom_sur(nom) or "piece")
    chemin.write_bytes(contenu)
    return chemin


def _effacer(chemin: Path | None) -> None:
    if chemin is not None:
        shutil.rmtree(chemin.parent, ignore_errors=True)


async def _antivirus(chemin: Path) -> tuple[bool, str | None]:
    from services import clamav_service
    sain, signature, _etat = await clamav_service.scan_file(str(chemin))
    return sain, signature


async def deja_dans_la_ged(db, sha256: str) -> dict | None:
    """Le document ORIGINAL (pas une copie) qui porte exactement ce contenu, s'il existe."""
    from sqlalchemy import select

    from models.document import Document
    d = (await db.execute(select(Document.id, Document.nom, Document.chemin).where(
        Document.hash_sha256 == sha256, Document.doublon_de.is_(None))
        .order_by(Document.date_import).limit(1))).first()
    return {"document_id": str(d[0]), "nom": d[1], "chemin": d[2]} if d else None


@asynccontextmanager
async def _vue_de(db, compte):
    """La GED telle que la voit le propriétaire de la boîte : pour une personne non administratrice, un
    document fermé n'existe pas (ni son nom, ni son chemin). Administrateur : la session reçue."""
    from services import acces_base
    filtre = await acces_base.perimetre_de(db, compte.utilisateur_id)
    if filtre is None:
        yield db
        return
    async with acces_base.session_selon(db, filtre) as vue:
        yield vue


# ─── Proposition par l'IA LOCALE ──────────────────────────────────────────────────────────────────

LOT_MAX = 5
TEXTE_PLAFOND = 12_000
TOKENS_REPONSE = 400
CLE_PROMPT = "mail.pj_rangement"

#: Texte d'un fichier (Tika). Injectable (tests sans Tika).
Extracteur = Callable[[Path], Awaitable[str]]


async def _texte_tika(chemin: Path) -> str:
    from services.extraction import _contenu_tika
    from services.tika_service import TikaService
    meta = await TikaService().extract_metadata(chemin)
    return (_contenu_tika(meta[0]) if meta else "") or ""


async def _appel_ollama(prompt: str, modele: str) -> str:
    from services import prompts
    from services.ollama_service import OllamaService
    with prompts.usage_pour(CLE_PROMPT):
        return await OllamaService().generate(prompt, model=modele, format="json", num_predict=TOKENS_REPONSE)


def texte_mail(piece, mail) -> str:
    """D'où vient la pièce : c'est souvent l'indice le plus fort (une facture d'EDF vient d'EDF). PURE."""
    lignes = [f"- pièce jointe : {piece.nom}",
              f"- expéditeur : {piece.expediteur or '(inconnu)'}",
              f"- objet du mail : {piece.objet or '(sans objet)'}"]
    if piece.date_mail:
        lignes.append(f"- reçu le : {piece.date_mail.strftime('%Y-%m-%d')}")
    if mail is not None and getattr(mail, "categorie", None):
        lignes.append(f"- catégorie du mail : {mail.categorie}")
    return "\n".join(lignes)


async def corrections_recentes(db, utilisateur_id, proposables) -> list[dict]:
    """Dernières corrections de rangement de PJ de la MÊME personne, sur des profils qu'on lui montre."""
    from sqlalchemy import select

    from models.mail import MailCompte, MailPiece
    from services.scan_proposition import EXEMPLES_MAX
    lignes = (await db.execute(select(MailPiece.correction).join(MailCompte, MailCompte.id == MailPiece.compte_id)
                               .where(MailCompte.utilisateur_id == utilisateur_id, MailPiece.correction.is_not(None))
                               .order_by(MailPiece.range_le.desc().nullslast()).limit(50))).scalars().all()
    permis = {str(p.id) for p in proposables}
    return [c for c in lignes if isinstance(c, dict) and (c.get("choix") or {}).get("profil_id") in permis][:EXEMPLES_MAX]


async def profil_et_dossier(db, utilisateur_id, profil_id: str, dossier: str | None):
    """Le profil (visible par la personne) et le dossier, vérifié SOUS celui du profil.
    LookupError si le profil n'existe pas ou n'est pas visible ; ValueError si le dossier sort du profil."""
    from models.scan import ScanProfil
    from services import scan_proposition, scan_service
    try:
        profil = await db.get(ScanProfil, uuid.UUID(profil_id))
    except ValueError:
        profil = None
    if profil is None or not scan_proposition.profils_visibles([profil], utilisateur_id):
        raise LookupError("Profil introuvable")
    base = scan_service.resoudre_destination(
        profil.destination, utilisateur=await scan_service.identifiant_utilisateur(db, utilisateur_id))
    d = (dossier or "").strip().replace("\\", "/").rstrip("/") or base
    if not scan_service.dans_dossier(d, base):
        raise ValueError(f"Ce dossier n'est pas dans celui du profil « {profil.nom} » ({base})")
    return profil, d


async def contexte_rangement(db, utilisateur_id, *, lister=None, maintenant: datetime | None = None):
    """(profils proposables, liste fermée des dossiers) pour la personne — comme pour ses scans."""
    from sqlalchemy import select

    from models.scan import ScanProfil
    from services import scan_proposition, scan_service
    tous = (await db.execute(select(ScanProfil))).scalars().all()
    visibles = scan_proposition.profils_visibles(list(tous), utilisateur_id)
    compte_dsm = await scan_service.identifiant_utilisateur(db, utilisateur_id)
    destinations = await scan_proposition.destinations_candidates(
        visibles, lister or await scan_proposition.lister_reel(db), maintenant=maintenant, utilisateur=compte_dsm)
    return [p for p in visibles if str(p.id) in destinations], destinations


async def calculer(db, piece, compte, mail, *, texte: str, appel=None, lister=None,
                   maintenant: datetime | None = None) -> dict | None:
    """
    Proposition de l'IA LOCALE pour une PJ, pour le propriétaire de la boîte — contrat des scans
    (`scan_proposition.valider_proposition`). None si l'IA n'a rien dit d'utilisable. Ne range RIEN.
    Jamais GECO : un modèle GECO pour l'usage de rangement est refusé (D-8).
    """
    from services import prompts, runtime_config, scan_proposition, scan_service
    from services.ollama_service import est_geco
    from utils.contexte_ia import budget_documents
    from utils.json_ia import lire_objet

    from services import intentions
    modele = runtime_config.model_for(scan_proposition.USAGE_MODELE)
    if est_geco(modele):
        raise ErreurPiece("L'usage « classement_plan » désigne un modèle GECO : une pièce jointe de mail ne part "
                          "jamais vers GECO. Choisissez un modèle local pour cet usage, ou rangez à la main.")
    maintenant = maintenant or datetime.now(tz=timezone.utc)
    proposables, destinations = await contexte_rangement(db, compte.utilisateur_id, lister=lister, maintenant=maintenant)
    if not proposables:
        raise ErreurPiece("Aucun profil de rangement disponible (Paramètres › Scans › Profils).")
    indice = scan_service.proposer_profil(proposables, categorie=getattr(mail, "categorie", None), nom=piece.nom,
                                          texte=texte)
    exemples = scan_proposition.texte_exemples(await corrections_recentes(db, compte.utilisateur_id, proposables))
    variables = {"profils": scan_proposition.texte_profils(proposables),
                 "destinations": scan_proposition.texte_destinations(proposables, destinations),
                 "indices": scan_proposition.texte_indices(indice), "exemples": exemples,
                 "mail": texte_mail(piece, mail)}
    fixe = prompts.rendre(CLE_PROMPT, texte="", **variables)
    budget = budget_documents(TEXTE_PLAFOND, tokens_reponse=TOKENS_REPONSE, texte_fixe=fixe, modele=modele)
    prompt = prompts.rendre_cadre(CLE_PROMPT, texte=(texte or "(aucun texte lisible)")[:budget], **variables)
    brut = lire_objet(await (appel or _appel_ollama)(prompt, modele), strict=False)
    prop = scan_proposition.valider_proposition(brut, proposables, destinations, nom_origine=piece.nom,
                                                maintenant=maintenant)
    if prop is None:
        return None
    prop.update({"par": "local", "modele": intentions.modele_repondu(modele), "version_prompt": prompts.version_servie(CLE_PROMPT),
                 "cree_le": maintenant.isoformat()})
    return prop


async def proposer(db, piece, compte, mail, *, lecteur: Lecteur | None = None, extracteur: Extracteur | None = None,
                   appel=None, lister=None) -> None:
    """
    Lit la pièce (lecture seule), l'examine (ClamAV), cherche si elle est déjà dans la GED, puis demande
    à l'IA locale où la ranger. Écrit le résultat sur `piece` (le commit reste à l'appelant).
    """
    chemin = None
    try:
        contenu = await (lecteur or (lambda c, m, p: lire_sur_boite(db, c, m, p)))(compte, mail, piece)
        piece.sha256 = hashlib.sha256(contenu).hexdigest()
        chemin = _temporaire(contenu, piece.nom)
        sain, signature = await _antivirus(chemin)
        if not sain:
            piece.statut, piece.erreur, piece.proposition = "refuse", f"Menace détectée par l'antivirus : {signature}", None
            log.warning("PJ de mail INFECTÉE — non proposée", piece=str(piece.id), signature=signature)
            return
        async with _vue_de(db, compte) as vue:
            deja = await deja_dans_la_ged(vue, piece.sha256)
        if deja:
            # Même contenu déjà indexé : rien à proposer, la ranger = la lier à la fiche existante.
            piece.statut, piece.erreur, piece.proposition = "a_ranger", None, {"deja": deja}
            return
        try:
            texte = (await (extracteur or _texte_tika)(chemin)).strip()
        except Exception as e:  # noqa: BLE001 — sans texte, l'IA juge sur le mail et le nom de la pièce
            log.info("PJ de mail : texte non extrait", piece=str(piece.id), erreur=str(e) or type(e).__name__)
            texte = ""
        proche = None
        if texte:
            from services import scan_doublon
            try:
                async with _vue_de(db, compte) as vue:
                    proche = await scan_doublon.chercher(vue, SimpleNamespace(texte_extrait=texte, id=uuid.uuid4()))
            except Exception as e:  # noqa: BLE001 — une information, jamais un blocage
                log.info("PJ de mail : recherche de doublon en échec", erreur=str(e) or type(e).__name__)
        prop = await calculer(db, piece, compte, mail, texte=texte, appel=appel, lister=lister)
        piece.proposition = {**(prop or {}), **({"proche": proche} if proche else {})} or None
        piece.statut = "a_ranger"
        piece.erreur = None if prop else "L'IA n'a rien proposé d'utilisable : choisissez le dossier."
    except ErreurPiece as e:
        piece.statut, piece.erreur = "a_ranger", str(e)
    except Exception as e:  # noqa: BLE001 — l'IA muette ne bloque pas la PJ : la personne range à la main
        log.warning("PJ de mail : proposition en échec", piece=str(piece.id), erreur=str(e) or type(e).__name__)
        piece.statut, piece.erreur = "a_ranger", "La proposition a échoué : choisissez le dossier, ou reproposez."
    finally:
        _effacer(chemin)


async def proposer_lot(compte_id=None, piece_ids: list[str] | None = None, **injections) -> dict:
    """Les PJ à proposer d'une boîte (au plus LOT_MAX), ou des PJ désignées (« Reproposer »)."""
    from sqlalchemy import select

    from models.mail import MailCompte, MailMessage, MailPiece

    bilan = {"proposees": 0, "deja": 0, "refusees": 0, "echecs": 0}
    async with AsyncSessionLocal() as db:
        q = select(MailPiece)
        if piece_ids:
            q = q.where(MailPiece.id.in_([uuid.UUID(i) for i in piece_ids]), MailPiece.statut.in_(A_RANGER))
        else:
            q = q.where(MailPiece.compte_id == compte_id, MailPiece.statut == "a_proposer") \
                 .order_by(MailPiece.date_mail.desc().nullslast()).limit(LOT_MAX)
        lot = (await db.execute(q)).scalars().all()
        for piece in lot:
            compte = await db.get(MailCompte, piece.compte_id)
            mail = await db.get(MailMessage, piece.mail_id) if piece.mail_id else None
            if compte is None:
                continue
            await proposer(db, piece, compte, mail, **injections)
            await db.commit()
            if piece.statut == "refuse":
                bilan["refusees"] += 1
            elif (piece.proposition or {}).get("deja"):
                bilan["deja"] += 1
            elif piece.erreur:
                bilan["echecs"] += 1
            else:
                bilan["proposees"] += 1
        # Il en reste ? La suite au prochain lot (la relève repasse toutes les 5 min).
        # Les pièces viennent de recevoir leur proposition : la suite prévue des mails peut être complétée
        # (plan traitement automatique, étape 1).
        if lot and compte_id:
            from services.mail import traitement
            bilan["suites_en_file"] = await traitement.enfiler_si_besoin(db, compte_id)
            await db.commit()
    return bilan


# ─── Rangement (clic) ─────────────────────────────────────────────────────────────────────────────

def est_sure(piece, seuil: float) -> bool:
    """Rangeable d'un clic groupé : une copie exacte (simple lien), ou une proposition au-dessus du seuil
    sans document presque identique (l'utilisateur décide alors). PURE."""
    if piece.statut != "a_ranger":
        return False
    prop = piece.proposition or {}
    if prop.get("deja"):
        return True
    from services.scan_proposition import est_sure as sure_scan
    return not prop.get("proche") and sure_scan(prop, seuil)


async def _indexer(db, chemin_lu: Path, chemin_final: str) -> str:
    from services.embedding_service import EmbeddingService
    from services.extraction import ExtractionService
    from services.ollama_service import OllamaService
    from services.tika_service import TikaService
    ollama = OllamaService()
    service = ExtractionService(TikaService(), ollama, EmbeddingService(ollama))
    smb = chemin_final.startswith("smb://")
    return await service.process_file(chemin_lu, source="mail", db=db,
                                      chemin_logique=chemin_final if smb else None)


async def _ajouter_tags(db, document_id, tags: list[str]) -> None:
    from sqlalchemy import select

    from models.metadata import MetadonneeIA
    tags = list(dict.fromkeys(t.strip() for t in tags if isinstance(t, str) and t.strip()))
    if not tags:
        return
    meta = (await db.execute(select(MetadonneeIA).where(MetadonneeIA.document_id == document_id))).scalar_one_or_none()
    if meta is None:
        db.add(MetadonneeIA(document_id=document_id, tags=tags, niveau_confidentialite="normal"))
    else:
        meta.tags = list(meta.tags or []) + [t for t in tags if t not in (meta.tags or [])]
    await db.flush()


async def ranger(db, piece, compte, mail, *, profil=None, dossier: str | None = None, nom: str | None = None,
                 lecteur: Lecteur | None = None, indexer=None) -> dict:
    """
    Écrit la pièce dans `dossier` (déjà vérifié par l'appelant : sous le dossier de `profil`), sous `nom`
    (sinon la proposition, sinon le nom d'origine), puis l'indexe. Copie exacte d'un document indexé :
    aucun fichier écrit, la pièce est liée à la fiche existante. Le commit reste à l'appelant.
    """
    from services import scan_service

    contenu = await (lecteur or (lambda c, m, p: lire_sur_boite(db, c, m, p)))(compte, mail, piece)
    sha = hashlib.sha256(contenu).hexdigest()
    piece.sha256 = sha
    chemin = _temporaire(contenu, piece.nom)
    try:
        sain, signature = await _antivirus(chemin)
        if not sain:
            piece.statut, piece.erreur = "refuse", f"Menace détectée par l'antivirus : {signature}"
            raise ErreurPiece(piece.erreur)
        maintenant = datetime.now(tz=timezone.utc)
        async with _vue_de(db, compte) as vue:
            deja = await deja_dans_la_ged(vue, sha)
        if deja:
            piece.document_id, piece.chemin = uuid.UUID(deja["document_id"]), deja["chemin"]
            piece.statut, piece.erreur, piece.range_le = "range", None, maintenant
            log.info("PJ de mail déjà dans la GED — liée", piece=str(piece.id), document=deja["document_id"])
            return {"document_id": deja["document_id"], "chemin": deja["chemin"], "deja": True}
        if not dossier:
            raise ErreurPiece("Choisissez le dossier où ranger la pièce.")
        prop = piece.proposition or {}
        nom_final = scan_service.nom_sur(nom) if nom else (prop.get("nom") or scan_service.nom_sur(piece.nom))
        if not Path(nom_final).suffix:
            nom_final += extension(piece.nom) or ".pdf"
        # `deplacer` retire sa source une fois la copie écrite : on lui donne un double, l'original sert à l'indexation.
        double = chemin.parent / f"envoi-{uuid.uuid4().hex}{Path(nom_final).suffix}"
        shutil.copyfile(chemin, double)
        final = await scan_service.deplacer(db, str(double), dossier, nom_final)
        lu = chemin if final.startswith("smb://") else Path(final)
        try:
            doc_id = await (indexer or (lambda c, f: _indexer(db, c, f)))(lu, final)
        except Exception as e:  # noqa: BLE001 — le fichier EST écrit : un nouvel essai en ferait une 2ᵉ copie
            log.warning("PJ de mail écrite mais non indexée", piece=str(piece.id), chemin=final,
                        erreur=str(e) or type(e).__name__)
            await db.rollback()
            piece.statut, piece.chemin, piece.range_le, piece.sha256 = "range", final, maintenant, sha
            piece.erreur = ("Écrite dans le dossier, mais pas encore indexée : la synchronisation de la source "
                            "la reprendra.")
            return {"document_id": None, "chemin": final, "deja": False, "indexee": False}
        tags = list(prop.get("tags") or []) + list(getattr(profil, "tags", None) or [])
        await _ajouter_tags(db, uuid.UUID(doc_id), tags)
        piece.document_id, piece.chemin = uuid.UUID(doc_id), final
        piece.statut, piece.erreur, piece.range_le = "range", None, maintenant
        log.info("PJ de mail rangée", piece=str(piece.id), document=doc_id, chemin=final)
        return {"document_id": doc_id, "chemin": final, "deja": False}
    finally:
        _effacer(chemin)


# ─── Tâches du worker ─────────────────────────────────────────────────────────────────────────────

from database import AsyncSessionLocal  # noqa: E402
from services.job_worker import JobContext, register  # noqa: E402


@register(TYPE_LOT)
async def handler_mail_pj(ctx: JobContext) -> dict:
    return await proposer_lot(uuid.UUID(ctx.parametres["compte_id"]))


@register(TYPE_DIRECT)
async def handler_mail_pj_direct(ctx: JobContext) -> dict:
    return await proposer_lot(piece_ids=[ctx.parametres["piece_id"]])


@register(TYPE_RANGER)
async def handler_mail_pj_ranger(ctx: JobContext) -> dict:
    """Range une PJ (clic de l'utilisateur) : relue, ré-examinée, écrite, indexée."""
    from models.mail import MailCompte, MailMessage, MailPiece
    from models.scan import ScanProfil
    from services.mail import execution

    pid = ctx.parametres["piece_id"]
    await ctx.report(10, "Rangement de la pièce jointe…")
    async with AsyncSessionLocal() as db:
        piece = await db.get(MailPiece, uuid.UUID(pid))
        if piece is None or piece.statut == "range":
            return {"piece_id": pid, "ignore": True}
        compte = await db.get(MailCompte, piece.compte_id)
        mail = await db.get(MailMessage, piece.mail_id) if piece.mail_id else None
        profil_id = ctx.parametres.get("profil_id")
        profil = await db.get(ScanProfil, uuid.UUID(profil_id)) if profil_id else None
        try:
            r = await ranger(db, piece, compte, mail, profil=profil, dossier=ctx.parametres.get("dossier"),
                             nom=ctx.parametres.get("nom"))
            # Traitement automatique (étape 2) : la suite `en_cours` qui a demandé ce rangement reçoit le verdict.
            await execution.noter_resultat(db, ctx.parametres.get("action_id"), resultat=r)
            await db.commit()
        except Exception as e:  # noqa: BLE001 — la carte le dit, la PJ reste à ranger (ou refusée)
            refusee = piece.statut == "refuse"
            motif = str(e) if isinstance(e, (ErreurPiece, RuntimeError, ValueError)) else \
                "Rangement impossible : réessayez, ou vérifiez l'accès au dossier."
            await db.rollback()
            piece = await db.get(MailPiece, uuid.UUID(pid))
            if piece is not None:
                piece.statut, piece.erreur = ("refuse" if refusee else "a_ranger"), motif
                await execution.noter_resultat(db, ctx.parametres.get("action_id"), erreur=motif)
                await db.commit()
            log.warning("PJ de mail : rangement en échec", piece=pid, erreur=str(e) or type(e).__name__)
            raise
    return {"piece_id": pid, **r}
