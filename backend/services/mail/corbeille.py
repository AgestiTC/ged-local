"""
Corbeille et suppression définitive, à la main — plan mails-ecrire-boite, étape 4 (décision B1)
=================================================================================================
Deux temps, comme tout client mail :

1. **Supprimer** = déplacer le mail vers la **corbeille du serveur** (`\\Trash` RFC 6154, sinon un dossier au nom
   connu : Trash, Corbeille, Deleted Items…). C'est le déplacement de l'étape 3 (`deplacement.deplacer`), journalisé
   sous l'action `supprimer` (mode manuel) ; **Restaurer** = l'annuler (retour au dossier d'origine) ; un mail mis à la
   corbeille par le téléphone (sans trace) revient dans la réception.
2. **Supprimer définitivement** = `\\Deleted` + `EXPUNGE`. **Irréversible**, donc confiné : seulement des mails déjà
   dans la corbeille, confirmation par le texte « SUPPRIMER » dès deux mails (toujours pour « Vider la corbeille »).
   Refusé pour un mail dont une pièce jointe n'est pas rangée dans la GED ET qui n'y est pas archivé (la pièce serait
   perdue) ; « Vider » garde ces mails-là et le dit.

Une **trace** de chaque mail supprimé définitivement est écrite dans `mail_actions` (action
`supprimer_definitivement`, sans mail : sa ligne du cache est effacée) — dossier, UID, `Message-ID`, objet, date, qui a
décidé — et purgée après 30 jours (`purger_traces`, à la relève). Rien n'est jamais expurgé hors de la corbeille.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select

from logger import get_logger
from services.mail import connexion, deplacement
from services.mail import dossiers as dossiers_imap

log = get_logger(__name__)

ACTION_CORBEILLE = "supprimer"
ACTION_DEFINITIF = "supprimer_definitivement"
CONFIRMATION = "SUPPRIMER"
TRACE_JOURS = 30
LOT_MAX = 500
#: Statuts d'une pièce jointe PAS encore rangée dans la GED : elle bloque la suppression définitive du mail.
NON_RANGEES = ("a_proposer", "a_ranger", "en_cours")
RAISON_CORBEILLE = "mis à la corbeille par vous"
RAISON_RESTAURE = "restauré par vous"
RAISON_DEFINITIF = "supprimé définitivement par vous"


class ErreurCorbeille(Exception):
    """Motif lisible : pas de corbeille, mail hors de la corbeille, pièce jointe non rangée, serveur qui refuse."""


class ErreurConfirmation(ErreurCorbeille):
    """Le texte de confirmation manque ou ne correspond pas (geste irréversible)."""


# ─── Purs ─────────────────────────────────────────────────────────────────────────────

def _maintenant() -> datetime:
    return datetime.now(timezone.utc)


def uids_de(donnees) -> list[int]:
    """Réponse de `UID SEARCH` (`[b"3 7 12"]`) → [3, 7, 12]. PURE."""
    out: list[int] = []
    for brut in donnees or []:
        if isinstance(brut, (bytes, bytearray)):
            out.extend(int(x) for x in bytes(brut).split() if x.isdigit())
    return out


def verifier_confirmation(nb: int, confirmation: str | None, *, toujours: bool = False) -> None:
    """Dès deux mails (ou toujours, pour vider), le texte « SUPPRIMER » doit avoir été tapé. PURE."""
    if (nb > 1 or toujours) and (confirmation or "").strip().upper() != CONFIRMATION:
        raise ErreurConfirmation(f"Tapez {CONFIRMATION} pour confirmer : cette suppression est définitive, "
                                 "le mail n'existera plus sur le serveur.")


def bloques(mails: list, pieces_par_mail: dict, archives: set) -> dict:
    """{mail_id: motif} des mails qu'on ne supprime PAS définitivement : une pièce jointe non rangée et pas
    d'archive `.eml` dans la GED (`pieces_par_mail` = {mail_id: [noms des pièces non rangées]}). PURE."""
    out: dict = {}
    for m in mails:
        if m.id in archives:
            continue
        noms = pieces_par_mail.get(m.id) or []
        if noms:
            suite = f" (+{len(noms) - 1})" if len(noms) > 1 else ""
            out[m.id] = f"pièce jointe « {noms[0]} »{suite} non rangée"
    return out


def est_corbeille(d) -> bool:
    return getattr(d, "usage", None) == "trash"


def trace_dict(a, noms: dict | None = None) -> dict:
    lie = a.objet_lie or {}
    return {"id": str(a.id), "objet": a.objet, "expediteur": a.expediteur, "categorie": a.categorie,
            "dossier": lie.get("dossier"), "message_id": lie.get("message_id"), "date": lie.get("date"),
            "faite_le": a.faite_le.isoformat() if a.faite_le else None,
            "par": (noms or {}).get(a.decide_par) if a.decide_par else None, "raison": a.raison}


# ─── IMAP (thread) ────────────────────────────────────────────────────────────────────

def _expurger_sync(imap: tuple, verifier: bool, identifiant: str, secret: str, dossier: str,
                   uidvalidity: int | None, uids: list[int] | None, avant: datetime | None, exclure: set[int]) -> dict:
    """
    Dans `dossier` (TOUJOURS la corbeille) : `\\Deleted` + `UID EXPUNGE` (UIDPLUS, sinon `EXPUNGE`) sur les `uids`
    donnés — ou, `uids` None, sur tout le dossier (plus vieux qu'`avant` s'il est donné, par `UID SEARCH`), moins
    `exclure`. Rend {uidvalidity, supprimes: [uid]}. Un UIDVALIDITY connu qui a changé refuse le geste.
    """
    from services.mail.releve import _connecter, _date_imap, _quoter
    m = _connecter(*imap, verifier, identifiant, secret)
    try:
        typ, _ = m.select(_quoter(dossier))
        if typ != "OK":
            raise ErreurCorbeille(f"Dossier « {dossier} » introuvable sur le serveur.")
        validite = int((m.response("UIDVALIDITY")[1] or [b"0"])[0] or 0)
        if uidvalidity is not None and validite != uidvalidity:
            raise ErreurCorbeille("La corbeille a changé sur le serveur : relevez la boîte, puis recommencez.")
        if uids is None:
            critere = ("BEFORE", _date_imap(avant)) if avant else ("ALL",)
            typ, donnees = m.uid("SEARCH", *critere)
            if typ != "OK":
                raise ErreurCorbeille("Le serveur refuse la recherche dans la corbeille.")
            uids = uids_de(donnees)
        uids = [u for u in uids if u not in exclure]
        capacites = {str(c).upper() for c in (m.capabilities or ())}
        for i in range(0, len(uids), LOT_MAX):
            ensemble = ",".join(str(u) for u in uids[i:i + LOT_MAX])
            typ, rep = m.uid("STORE", ensemble, "+FLAGS.SILENT", "(\\Deleted)")
            if typ != "OK":
                raise ErreurCorbeille(f"Le serveur refuse la suppression : {(rep or [b''])[0]!r}")
            if "UIDPLUS" in capacites:
                m.uid("EXPUNGE", ensemble)
            else:
                m.expunge()
        return {"uidvalidity": validite, "supprimes": uids}
    finally:
        try:
            m.logout()
        except Exception:  # noqa: BLE001
            pass


async def _expurger(db, compte, dossier: str, uidvalidity: int | None, uids: list[int] | None,
                    avant: datetime | None, exclure: set[int]) -> dict:
    from services.mail.releve import secret_de
    secret = await secret_de(db, compte)
    try:
        return await asyncio.to_thread(
            _expurger_sync, (compte.imap_hote, compte.imap_port, compte.imap_chiffrement), compte.imap_verifier_tls,
            compte.identifiant, secret, dossier, uidvalidity, uids, avant, exclure)
    except (ErreurCorbeille, connexion.ErreurConnexion):
        raise
    except Exception as e:  # noqa: BLE001 — tout échec IMAP devient un motif lisible
        raise ErreurCorbeille(connexion.traduire(e, "IMAP")) from e


# ─── Service ──────────────────────────────────────────────────────────────────────────

async def corbeille_de(db, compte):
    """Le dossier `\\Trash` de la boîte (ou reconnu par son nom à la relève). Sans lui, rien ne se supprime."""
    from models.mail import MailDossier
    d = (await db.execute(select(MailDossier).where(
        MailDossier.compte_id == compte.id, MailDossier.usage == "trash").order_by(MailDossier.rang))).scalars().first()
    if d is None:
        raise ErreurCorbeille("Aucune corbeille connue sur cette boîte : créez un dossier « Corbeille » (ou « Trash ») "
                              "depuis le volet Dossiers, puis relevez la boîte.")
    return d


async def _reception_de(db, compte):
    from models.mail import MailDossier
    d = (await db.execute(select(MailDossier).where(
        MailDossier.compte_id == compte.id, MailDossier.usage == "inbox"))).scalars().first()
    if d is None:
        raise ErreurCorbeille("La réception de cette boîte n'est pas connue : relevez-la d'abord.")
    return d


async def mettre_a_la_corbeille(db, compte, mails: list, *, par=None) -> tuple[list, object]:
    """« Supprimer » : les mails vont dans la corbeille du serveur (déplacement journalisé `supprimer`, annulable).
    Rend (lignes du journal, dossier corbeille). Lève `ErreurCorbeille` / `ErreurDeplacement` / `ErreurConnexion`."""
    corbeille = await corbeille_de(db, compte)
    actions = await deplacement.deplacer(db, compte, mails, corbeille, par=par, action=ACTION_CORBEILLE,
                                         raison=RAISON_CORBEILLE)
    return actions, corbeille


async def restaurer(db, compte, mails: list, *, par=None) -> int:
    """
    « Restaurer » : les mails de la corbeille en ressortent. Ceux que Matothèque y a mis reviennent dans leur dossier
    d'origine (c'est l'annulation de la mise à la corbeille) ; les autres (mis là par le téléphone, ou dont l'origine a
    disparu) vont dans la réception. Les mails hors de la corbeille sont ignorés. Rend le nombre de mails restaurés.
    """
    from models.mail import MailAction
    from services.mail import execution
    corbeille = await corbeille_de(db, compte)
    cache = dossiers_imap.nom_cache(corbeille)
    dans = [m for m in mails if m.dossier == cache and m.compte_id == compte.id]
    if not dans:
        return 0
    traces = {a.mail_id: a for a in (await db.execute(select(MailAction).where(
        MailAction.mail_id.in_([m.id for m in dans]), MailAction.action == ACTION_CORBEILLE,
        MailAction.etat == "faite"))).scalars().all()}
    n, vers_reception = 0, []
    for m in dans:
        a = traces.get(m.id)
        if a is not None:
            try:
                await execution.annuler(db, a, par=par)
                n += 1
                continue
            except execution.ErreurAnnulation as e:
                log.info("Restauration : retour impossible, vers la réception", mail=str(m.id), motif=str(e))
        vers_reception.append(m)
    if vers_reception:
        reception = await _reception_de(db, compte)
        n += len(await deplacement.deplacer(db, compte, vers_reception, reception, par=par, raison=RAISON_RESTAURE))
    return n


async def mails_bloques(db, mails: list) -> dict:
    """{mail_id: motif} — voir `bloques` : pièce jointe non rangée (statut `NON_RANGEES`) et pas d'archive GED."""
    from models.mail import MailArchive, MailPiece
    ids = [m.id for m in mails]
    if not ids:
        return {}
    par_mail: dict = {}
    for mid, nom in (await db.execute(select(MailPiece.mail_id, MailPiece.nom).where(
            MailPiece.mail_id.in_(ids), MailPiece.statut.in_(NON_RANGEES)).order_by(MailPiece.nom))).all():
        par_mail.setdefault(mid, []).append(nom)
    archives = set((await db.execute(select(MailArchive.mail_id).where(
        MailArchive.mail_id.in_(ids), MailArchive.statut == "archive"))).scalars().all())
    return bloques(mails, par_mail, archives)


def _trace(db, compte, m, cible: str, *, par, raison: str = RAISON_DEFINITIF, mode: str = deplacement.MODE_MANUEL):
    """La trace d'un mail supprimé définitivement : une ligne `mail_actions` SANS mail (sa ligne du cache part).
    `raison` / `mode` : la purge automatique (étape 5) y écrit les siens."""
    from models.mail import MailAction
    a = MailAction(compte_id=compte.id, mail_id=None, action=ACTION_DEFINITIF, cible=cible, categorie=m.categorie,
                   objet=m.objet, expediteur=m.expediteur, confiance=None, etat="faite", mode=mode,
                   decide_par=par, faite_le=_maintenant(), raison=raison,
                   objet_lie={"dossier": m.dossier, "uid": m.uid, "uidvalidity": m.uidvalidity,
                              "message_id": m.message_id, "date": m.date.isoformat() if m.date else None})
    db.add(a)
    return a


def _motifs(mails: list, bloq: dict, max_: int = 3) -> str:
    lignes = [f"« {m.objet or '(sans objet)'} » : {bloq[m.id]}" for m in mails if m.id in bloq]
    return " ; ".join(lignes[:max_]) + (f" ; et {len(lignes) - max_} autre(s)" if len(lignes) > max_ else "")


async def supprimer_definitivement(db, compte, mails: list, *, par=None, confirmation: str | None = None) -> list:
    """
    `\\Deleted` + `EXPUNGE` des `mails`, qui doivent TOUS être dans la corbeille de la boîte. Confirmation par texte
    dès deux mails. Refus (rien n'est supprimé) si un mail porte une pièce jointe non rangée sans être archivé dans la
    GED. Rend les traces écrites ; les lignes du cache sont effacées. Les écritures restent dans la session de l'appelant.
    """
    corbeille = await corbeille_de(db, compte)
    cache = dossiers_imap.nom_cache(corbeille)
    if any(m.compte_id != compte.id for m in mails):
        raise ErreurCorbeille("Un mail d'une autre boîte ne peut pas être supprimé ici.")
    if any(m.dossier != cache for m in mails):
        raise ErreurCorbeille("Seuls les mails de la corbeille se suppriment définitivement : mettez-les d'abord à la "
                              "corbeille (bouton « Supprimer »).")
    verifier_confirmation(len(mails), confirmation)
    bloq = await mails_bloques(db, mails)
    if bloq:
        raise ErreurCorbeille(f"Rien n'est supprimé : {_motifs(mails, bloq)}. Rangez la pièce jointe (Pièces jointes à "
                              "ranger) ou archivez le mail dans la GED, puis recommencez.")
    groupes: dict[int, list] = {}
    for m in mails:
        groupes.setdefault(m.uidvalidity, []).append(m)
    traces = []
    for validite, lot in groupes.items():
        r = await _expurger(db, compte, corbeille.nom, validite, [m.uid for m in lot], None, set())
        faits = set(r["supprimes"])
        for m in lot:
            if m.uid in faits:
                traces.append(_trace(db, compte, m, corbeille.nom, par=par))
                await db.delete(m)
    await db.flush()
    log.info("Mails supprimés définitivement", compte=str(compte.id), nb=len(traces))
    return traces


async def vider(db, compte, corbeille, *, par=None, jours: int | None = None, confirmation: str | None = None,
                raison: str = RAISON_DEFINITIF, mode: str = deplacement.MODE_MANUEL) -> dict:
    """
    « Vider la corbeille » : tout ce que le SERVEUR y garde (mails mis là par le téléphone compris), ou seulement ce qui
    a plus de `jours` jours ; confirmation par texte toujours. Les mails connus du cache dont une pièce jointe n'est pas
    rangée (et qui ne sont pas archivés) sont GARDÉS et nommés. Rend {supprimes, gardes, motifs, traces}.
    La purge automatique (étape 5) passe par ici aussi, avec sa `raison` et son `mode` pour la trace.
    """
    from models.mail import MailMessage
    if not est_corbeille(corbeille) or corbeille.compte_id != compte.id:
        raise ErreurCorbeille("Ce dossier n'est pas la corbeille de cette boîte.")
    verifier_confirmation(2, confirmation, toujours=True)
    avant = _maintenant() - timedelta(days=jours) if jours else None
    cache = dossiers_imap.nom_cache(corbeille)
    connus = (await db.execute(select(MailMessage).where(
        MailMessage.compte_id == compte.id, MailMessage.dossier == cache))).scalars().all()
    bloq = await mails_bloques(db, list(connus))
    exclure = {m.uid for m in connus if m.id in bloq}
    r = await _expurger(db, compte, corbeille.nom, None, None, avant, exclure)
    faits = set(r["supprimes"])
    traces = 0
    for m in connus:
        if m.uid in faits and m.uidvalidity == r["uidvalidity"]:
            _trace(db, compte, m, corbeille.nom, par=par, raison=raison, mode=mode)
            await db.delete(m)
            traces += 1
    await db.flush()
    log.info("Corbeille vidée", compte=str(compte.id), supprimes=len(faits), gardes=len(exclure), jours=jours)
    return {"supprimes": len(faits), "gardes": len(exclure), "motifs": _motifs(list(connus), bloq), "traces": traces}


async def traces(db, compte_ids: list, *, jours: int = TRACE_JOURS) -> list[dict]:
    """Les suppressions définitives des `jours` derniers jours pour ces boîtes, la plus récente d'abord."""
    from models.mail import MailAction
    from services.mail.vues import noms_utilisateurs
    if not compte_ids:
        return []
    rows = (await db.execute(select(MailAction).where(
        MailAction.compte_id.in_(compte_ids), MailAction.action == ACTION_DEFINITIF,
        MailAction.faite_le >= _maintenant() - timedelta(days=jours)).order_by(MailAction.faite_le.desc()).limit(500))).scalars().all()
    noms = await noms_utilisateurs(db, {a.decide_par for a in rows if a.decide_par})
    return [trace_dict(a, noms) for a in rows]


async def purger_traces(db, compte_id) -> int:
    """Les traces de plus de `TRACE_JOURS` jours partent (appelé à la relève). Rend le nombre de lignes retirées."""
    from models.mail import MailAction
    r = await db.execute(delete(MailAction).where(
        MailAction.compte_id == compte_id, MailAction.action == ACTION_DEFINITIF,
        MailAction.faite_le < _maintenant() - timedelta(days=TRACE_JOURS)))
    return int(r.rowcount or 0)
