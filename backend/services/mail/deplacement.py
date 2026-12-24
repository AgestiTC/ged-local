"""
Déplacer un mail d'un dossier à un autre, sur le serveur — plan mails-ecrire-boite, étape 3
=========================================================================================
Première écriture de Matothèque dans la boîte au-delà du drapeau « lu » : `UID MOVE` (RFC 6851) quand le serveur
l'annonce, sinon `UID COPY` + `\\Deleted` + `UID EXPUNGE` (UIDPLUS) ou `EXPUNGE`. Le cache suit grâce à `COPYUID`
(nouveau dossier, nouveau UID) : le mail garde sa ligne (statut, catégorie, pièces, suites). Sans `COPYUID`, la
ligne est mise hors de toute vue et la relève du dossier cible retrouvera le mail.

Chaque déplacement est écrit au journal `mail_actions` (action `classer_dossier`, mode `manuel`, état `faite`) avec
d'où et vers où, et **Annuler** = le déplacement en sens inverse (`defaire`, appelé par `execution.annuler`). Un
groupe (dossier, UIDVALIDITY) à la fois ; un UIDVALIDITY qui a changé refuse le geste (relever d'abord). Le dossier
cible devient SUIVI (B5) : un mail classé ne disparaît pas de Matothèque.
"""

from __future__ import annotations

import asyncio
import re
from datetime import datetime, timezone

from sqlalchemy import select

from logger import get_logger
from services.mail import connexion
from services.mail import dossiers as dossiers_imap

log = get_logger(__name__)

ACTION = "classer_dossier"
MODE_MANUEL = "manuel"
RAISON = "déplacé par vous"
LOT_MAX = 500
PERDU = "\x1fperdu"      # suffixe de `mail_messages.dossier` d'un mail déplacé sans COPYUID : hors de toute vue


class ErreurDeplacement(Exception):
    """Motif lisible : dossier introuvable, UIDVALIDITY changé, serveur qui refuse."""


# ─── Purs ─────────────────────────────────────────────────────────────────────────────

def _ensemble_uids(texte: str) -> list[int]:
    """`1:3,7` → [1, 2, 3, 7] (ensemble UID d'IMAP, bornes comprises). PURE."""
    out: list[int] = []
    for partie in texte.split(","):
        partie = partie.strip()
        if not partie:
            continue
        if ":" in partie:
            a, b = (int(x) for x in partie.split(":", 1))
            out.extend(range(min(a, b), max(a, b) + 1))
        else:
            out.append(int(partie))
    return out


def analyser_copyuid(donnees) -> tuple[int | None, dict[int, int]]:
    """Réponse `COPYUID <uidvalidity> <uids source> <uids cible>` (RFC 4315) → (UIDVALIDITY du dossier cible,
    {uid source: uid cible}). (None, {}) si le serveur ne l'a pas donnée. PURE."""
    for brut in donnees or []:
        if not isinstance(brut, (bytes, bytearray)):
            continue
        m = re.match(rb"^\s*(\d+)\s+([\d:,]+)\s+([\d:,]+)", bytes(brut))
        if not m:
            continue
        source = _ensemble_uids(m.group(2).decode())
        cible = _ensemble_uids(m.group(3).decode())
        if len(source) != len(cible):
            return int(m.group(1)), {}
        return int(m.group(1)), dict(zip(source, cible))
    return None, {}


def nom_serveur(compte, dossier_cache: str) -> str:
    """Nom, sur le serveur, d'un dossier du cache : `INBOX`, le Spam relevé, sinon le nom tel quel."""
    if dossier_cache == dossiers_imap.NOM_CACHE_INBOX:
        return "INBOX"
    if dossier_cache == dossiers_imap.NOM_CACHE_SPAM:
        if not getattr(compte, "spam_dossier", None):
            raise ErreurDeplacement("Le dossier Spam de cette boîte n'est plus connu : relevez-la d'abord.")
        return compte.spam_dossier
    return dossier_cache


def nom_cache_de(compte, nom: str | None) -> str:
    """L'inverse : nom serveur → nom dans le cache (`INBOX`, `Spam`, sinon tel quel)."""
    if not nom or nom.upper() == "INBOX":
        return dossiers_imap.NOM_CACHE_INBOX
    if getattr(compte, "spam_dossier", None) and nom == compte.spam_dossier:
        return dossiers_imap.NOM_CACHE_SPAM
    return nom


# ─── IMAP (thread) ────────────────────────────────────────────────────────────────────

def _deplacer_sync(imap: tuple, verifier: bool, identifiant: str, secret: str, source: str, uidvalidity: int,
                   uids: list[int], cible: str) -> dict:
    """Déplace `uids` de `source` vers `cible`. Rend {uidvalidity_cible, correspondance {uid source: uid cible}}."""
    from services.mail.releve import _connecter, _quoter
    m = _connecter(*imap, verifier, identifiant, secret)
    try:
        typ, _ = m.select(_quoter(source))
        if typ != "OK":
            raise ErreurDeplacement(f"Dossier « {source} » introuvable sur le serveur.")
        if int((m.response("UIDVALIDITY")[1] or [b"0"])[0] or 0) != uidvalidity:
            raise ErreurDeplacement(f"Le dossier « {source} » a changé sur le serveur : relevez la boîte, puis recommencez.")
        ensemble = ",".join(str(u) for u in uids)
        capacites = {str(c).upper() for c in (m.capabilities or ())}
        if "MOVE" in capacites:
            typ, rep = m.uid("MOVE", ensemble, _quoter(cible))
            if typ != "OK":
                raise ErreurDeplacement(f"Le serveur refuse le déplacement : {(rep or [b''])[0]!r}")
        else:
            typ, rep = m.uid("COPY", ensemble, _quoter(cible))
            if typ != "OK":
                raise ErreurDeplacement(f"Le serveur refuse la copie : {(rep or [b''])[0]!r}")
            m.uid("STORE", ensemble, "+FLAGS.SILENT", "(\\Deleted)")
            if "UIDPLUS" in capacites:
                m.uid("EXPUNGE", ensemble)
            else:
                m.expunge()
        validite, correspondance = analyser_copyuid(m.response("COPYUID")[1])
        return {"uidvalidity_cible": validite, "correspondance": correspondance}
    finally:
        try:
            m.logout()
        except Exception:  # noqa: BLE001
            pass


# ─── Service ──────────────────────────────────────────────────────────────────────────

def _maintenant() -> datetime:
    return datetime.now(timezone.utc)


async def _ecrire_sur_le_serveur(db, compte, source: str, uidvalidity: int, uids: list[int], cible: str) -> dict:
    from services.mail.releve import secret_de
    secret = await secret_de(db, compte)
    try:
        return await asyncio.to_thread(
            _deplacer_sync, (compte.imap_hote, compte.imap_port, compte.imap_chiffrement), compte.imap_verifier_tls,
            compte.identifiant, secret, source, uidvalidity, uids, cible)
    except (ErreurDeplacement, connexion.ErreurConnexion):
        raise
    except Exception as e:  # noqa: BLE001 — tout échec IMAP devient un motif lisible
        raise ErreurDeplacement(connexion.traduire(e, "IMAP")) from e


def _suivre_cache(mails: list, r: dict, cache_cible: str) -> int:
    """Le cache suit le serveur : nouveau dossier et nouvel UID quand `COPYUID` les donne ; sinon la ligne est
    mise hors de toute vue (la relève du dossier cible retrouvera le mail). Rend le nombre de lignes retrouvées."""
    retrouves = 0
    for m in mails:
        nouvel_uid = r["correspondance"].get(m.uid)
        if nouvel_uid is not None and r["uidvalidity_cible"] is not None:
            m.dossier, m.uidvalidity, m.uid = cache_cible, r["uidvalidity_cible"], nouvel_uid
            retrouves += 1
        else:
            m.dossier = cache_cible + PERDU
    return retrouves


async def _journal(db, compte, m, cible_nom: str, *, de: str, uid_avant: int, uidvalidity_avant: int, par,
                   action: str = ACTION, raison: str | None = RAISON, mode: str = MODE_MANUEL):
    """La ligne du journal du mail (`classer_dossier`, ou `supprimer` pour la corbeille — étape 4), réutilisée si
    le même déplacement a déjà eu lieu (unicité mail/action/cible) — c'est ainsi qu'une suite `prevue` de l'automate
    (étape 5, `mode` actif) devient `faite` sans doublon ; `raison=None` garde alors la raison déjà écrite."""
    from models.mail import MailAction
    a = (await db.execute(select(MailAction).where(
        MailAction.mail_id == m.id, MailAction.action == action, MailAction.cible == cible_nom))).scalar_one_or_none()
    if a is None:
        a = MailAction(compte_id=compte.id, mail_id=m.id, action=action, cible=cible_nom, categorie=m.categorie,
                       objet=m.objet, expediteur=m.expediteur, confiance=None)
        db.add(a)
    a.etat, a.mode, a.decide_par, a.faite_le, a.annulee_le = "faite", mode, par, _maintenant(), None
    if raison is not None or not a.raison:
        a.raison = raison if raison is not None else RAISON
    a.objet_lie = {"de": de, "vers": cible_nom, "uid_avant": uid_avant, "uidvalidity_avant": uidvalidity_avant,
                   "message_id": m.message_id}
    return a


async def deplacer(db, compte, mails: list, cible, *, par=None, action: str = ACTION, raison: str | None = RAISON,
                   mode: str = MODE_MANUEL) -> list:
    """
    Déplace les `mails` (du cache, tous de la boîte `compte`) vers le dossier `cible` (`MailDossier`), un groupe
    (dossier source, UIDVALIDITY) à la fois. Les mails déjà dans ce dossier sont ignorés. Rend les lignes du journal
    (`action` / `raison` : `classer_dossier` par défaut ; `supprimer` quand la cible est la corbeille — étape 4).
    Lève `ErreurDeplacement` / `ErreurConnexion` (motif lisible) ; les écritures restent dans la session de l'appelant.
    """
    if not cible.selectionnable:
        raise ErreurDeplacement("Ce dossier ne peut pas contenir de mails (seulement des sous-dossiers).")
    cache_cible = dossiers_imap.nom_cache(cible)
    groupes: dict[tuple[str, int], list] = {}
    for m in mails:
        if m.compte_id != compte.id:
            raise ErreurDeplacement("Un mail d'une autre boîte ne peut pas être déplacé ici.")
        if m.dossier == cache_cible or m.dossier.endswith(PERDU):
            continue
        groupes.setdefault((m.dossier, m.uidvalidity), []).append(m)
    actions = []
    for (source_cache, uidvalidity), lot in groupes.items():
        source = nom_serveur(compte, source_cache)
        for i in range(0, len(lot), LOT_MAX):
            morceau = lot[i:i + LOT_MAX]
            avant = [(m.uid, m.uidvalidity) for m in morceau]
            r = await _ecrire_sur_le_serveur(db, compte, source, uidvalidity, [m.uid for m in morceau], cible.nom)
            _suivre_cache(morceau, r, cache_cible)
            for m, (uid_avant, validite_avant) in zip(morceau, avant):
                actions.append(await _journal(db, compte, m, cible.nom, de=source_cache, uid_avant=uid_avant,
                                              uidvalidity_avant=validite_avant, par=par, action=action, raison=raison,
                                              mode=mode))
    if actions and not cible.suivi and cible.usage not in dossiers_imap.TOUJOURS_SUIVIS:
        cible.suivi = True        # B5 : un mail classé ne disparaît pas de Matothèque
    await db.flush()
    log.info("Mails déplacés", compte=str(compte.id), vers=cible.nom, nb=len(actions))
    return actions


async def defaire(db, a) -> None:
    """Annuler un déplacement : le mail revient d'où il venait (même geste, en sens inverse). Appelé par
    `execution.annuler` sur une ligne `faite`. Lève `ErreurDeplacement` si le mail ou les dossiers ont bougé."""
    from models.mail import MailCompte, MailDossier, MailMessage
    lie = a.objet_lie or {}
    m = await db.get(MailMessage, a.mail_id) if a.mail_id else None
    compte = await db.get(MailCompte, a.compte_id)
    if m is None or compte is None or m.dossier.endswith(PERDU):
        raise ErreurDeplacement("Le mail n'est plus dans Mes mails : relevez le dossier, puis déplacez-le à la main.")
    if m.dossier != nom_cache_de(compte, lie.get("vers")):
        raise ErreurDeplacement("Le mail a de nouveau bougé depuis : rien n'est défait.")
    origine = lie.get("de", dossiers_imap.NOM_CACHE_INBOX)
    retour = (await db.execute(select(MailDossier).where(
        MailDossier.compte_id == compte.id, MailDossier.nom == nom_serveur(compte, origine)))).scalar_one_or_none()
    if retour is None:
        raise ErreurDeplacement("Le dossier d'origine n'existe plus sur le serveur.")
    r = await _ecrire_sur_le_serveur(db, compte, nom_serveur(compte, m.dossier), m.uidvalidity, [m.uid], retour.nom)
    _suivre_cache([m], r, origine)
    a.objet_lie = {**lie, "retour": True}
