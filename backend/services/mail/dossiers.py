"""
Dossiers IMAP d'une boîte, en LECTURE — plan mails-ecrire-boite, étape 1
========================================================================
À chaque relève, `LIST "" "*"` donne tous les dossiers du serveur (attributs RFC 6154 : `\\Trash`, `\\Junk`,
`\\Sent`, `\\Drafts`, `\\Archive` ; `\\Noselect` ; délimiteur) ; ils sont gardés dans `mail_dossiers` (un par
boîte et nom serveur), avec un chemin lisible (UTF-7 modifié décodé) pour l'arbre de « Mes mails ».

Décision B5 : Matothèque ne relève que les dossiers SUIVIS — la réception et le Spam comme toujours (jamais
décochables), plus ceux que la personne coche. Un dossier suivi a son propre suivi incrémental (UIDVALIDITY,
dernier UID) ; ses mails entrent dans le cache sous `mail_messages.dossier = <nom serveur>`. La réception reste
`INBOX` et le dossier des indésirables reste `Spam` (nom logique) : rien ne change pour l'existant.

Rien n'est écrit sur le serveur ici (déplacer / créer / renommer : étape 3).
"""

from __future__ import annotations

import base64
import re
from datetime import datetime, timezone

from sqlalchemy import delete, func, select, text

from logger import get_logger

log = get_logger(__name__)

# Attribut RFC 6154 (ou `\\Inbox` de quelques serveurs) → usage spécial, dans l'ordre où l'on tranche.
USAGES = (
    (b"\\inbox", "inbox"), (b"\\trash", "trash"), (b"\\junk", "junk"), (b"\\archive", "archive"),
    (b"\\sent", "sent"), (b"\\drafts", "drafts"), (b"\\flagged", "flagged"), (b"\\all", "all"),
    (b"\\important", "important"),
)
# Relevés comme aujourd'hui, sous leur nom logique dans le cache ; jamais décochables.
TOUJOURS_SUIVIS = ("inbox", "junk")
NOM_CACHE_INBOX = "INBOX"
NOM_CACHE_SPAM = "Spam"

_LISTE = re.compile(rb'^\((?P<drapeaux>[^)]*)\)\s+(?P<delim>"(?:[^"\\]|\\.)*"|NIL)\s+(?P<nom>.+)$', re.I)


def _nom_liste(brut: bytes) -> str:
    """Nom de dossier tel que LIST le donne : guillemets retirés, échappements `\\"` et `\\\\` défaits."""
    nom = brut.strip()
    if nom.startswith(b'"') and nom.endswith(b'"') and len(nom) >= 2:
        nom = re.sub(rb"\\(.)", lambda m: m.group(1), nom[1:-1])
    return nom.decode("utf-8", "replace")


def decoder_utf7(nom: str) -> str:
    """UTF-7 modifié (RFC 3501 §5.1.3) → texte lisible : `Courrier ind&AOk-sirable` → `Courrier indésirable`,
    `&-` → `&`. Une séquence illisible est laissée telle quelle. PURE."""
    def _rempl(m: re.Match) -> str:
        b = m.group(1)
        if not b:
            return "&"
        b = b.replace(",", "/") + "=" * (-len(b) % 4)
        try:
            return base64.b64decode(b).decode("utf-16-be")
        except Exception:  # noqa: BLE001 — pas de l'UTF-7 : on garde le texte
            return m.group(0)
    return re.sub(r"&([A-Za-z0-9+,]*)-", _rempl, nom)


def analyser_liste(lignes) -> list[dict]:
    """
    Réponse de `LIST "" "*"` → dossiers dans l'ordre du serveur : `{nom, delimiteur, usage, selectionnable,
    enfants}`. `usage` = attribut RFC 6154 (inbox, trash, junk, archive, sent, drafts, flagged, all, important)
    ou None ; `INBOX` est reconnu par son nom (RFC 3501, insensible à la casse). PURE.
    """
    out: list[dict] = []
    vus: set[str] = set()
    for ligne in lignes or []:
        if not isinstance(ligne, (bytes, bytearray)):
            continue
        m = _LISTE.match(bytes(ligne).strip())
        if not m:
            continue
        nom = _nom_liste(m.group("nom"))
        if not nom or nom.lower() in vus:
            continue
        vus.add(nom.lower())
        drapeaux = {d.lower() for d in m.group("drapeaux").split()}
        delim = None if m.group("delim") == b"NIL" else (_nom_liste(m.group("delim")) or None)
        usage = next((u for attribut, u in USAGES if attribut in drapeaux), None)
        if usage is None and nom.upper() == "INBOX":
            usage = "inbox"
        out.append({"nom": nom, "delimiteur": delim, "usage": usage,
                    "selectionnable": not ({b"\\noselect", b"\\nonexistent"} & drapeaux),
                    "enfants": b"\\haschildren" in drapeaux})
    return out


def parent_de(nom: str, delimiteur: str | None) -> str | None:
    """`INBOX.Factures` (délimiteur `.`) → `INBOX` ; `[Gmail]/Spam` → `[Gmail]` ; un dossier racine → None."""
    if delimiteur and delimiteur in nom:
        return nom.rsplit(delimiteur, 1)[0] or None
    return None


def chemin_de(nom: str, delimiteur: str | None) -> str:
    """Chemin lisible, segments décodés et séparés par ` / `."""
    segments = nom.split(delimiteur) if delimiteur else [nom]
    return " / ".join(decoder_utf7(s) for s in segments)


def libelle_de(nom: str, delimiteur: str | None) -> str:
    """Le dernier segment, décodé : ce que l'arbre affiche."""
    return decoder_utf7(nom.rsplit(delimiteur, 1)[-1] if delimiteur else nom)


def nom_cache(d) -> str:
    """Le nom sous lequel les mails du dossier vivent dans `mail_messages.dossier` : `INBOX`, `Spam` (nom
    logique du dossier des indésirables), sinon le nom serveur tel quel."""
    if d.usage == "inbox":
        return NOM_CACHE_INBOX
    if d.usage == "junk":
        return NOM_CACHE_SPAM
    return d.nom


def dossier_dict(d, nb: int = 0, non_lus: int = 0) -> dict:
    return {
        "id": str(d.id), "compte_id": str(d.compte_id), "nom": d.nom, "chemin": d.chemin, "libelle": d.libelle,
        "parent_nom": d.parent_nom, "delimiteur": d.delimiteur, "usage": d.usage,
        "selectionnable": bool(d.selectionnable), "suivi": bool(d.suivi),
        "toujours_suivi": d.usage in TOUJOURS_SUIVIS, "rang": d.rang, "nb": nb, "non_lus": non_lus,
        "vu_le": d.vu_le.isoformat() if d.vu_le else None,
    }


async def synchroniser(db, compte, liste: list[dict], nom_spam: str | None = None) -> dict:
    """
    Le résultat de LIST → `mail_dossiers` de la boîte : lignes créées, mises à jour (attributs, chemin, rang),
    retirées quand le dossier n'est plus sur le serveur (ses mails en cache partent avec lui, sauf la réception
    et le Spam). `nom_spam` = le dossier des indésirables trouvé par nom quand aucun attribut `\\Junk` ne le dit.
    Une liste vide ne touche à rien (un LIST en échec ne doit pas vider l'arbre).
    """
    from models.mail import MailDossier, MailMessage
    if not liste:
        return {"dossiers": 0, "nouveaux": 0, "disparus": 0}
    maintenant = datetime.now(timezone.utc)
    existants = {d.nom: d for d in (await db.execute(
        select(MailDossier).where(MailDossier.compte_id == compte.id))).scalars().all()}
    vus: set[str] = set()
    nouveaux = 0
    for rang, e in enumerate(liste):
        usage = e["usage"]
        if usage is None and nom_spam and e["nom"] == nom_spam:
            usage = "junk"
        d = existants.get(e["nom"])
        if d is None:
            d = MailDossier(compte_id=compte.id, nom=e["nom"])
            db.add(d)
            nouveaux += 1
        d.delimiteur = e["delimiteur"]
        d.parent_nom = parent_de(e["nom"], e["delimiteur"])
        d.libelle = libelle_de(e["nom"], e["delimiteur"])
        d.chemin = chemin_de(e["nom"], e["delimiteur"])
        d.usage = usage
        d.selectionnable = bool(e["selectionnable"])
        d.rang = rang
        d.vu_le = maintenant
        if usage in TOUJOURS_SUIVIS:
            d.suivi = True
        vus.add(e["nom"])
    disparus = [d for nom, d in existants.items() if nom not in vus]
    for d in disparus:
        if d.usage not in TOUJOURS_SUIVIS:
            await db.execute(delete(MailMessage).where(MailMessage.compte_id == compte.id,
                                                       MailMessage.dossier == d.nom))
        await db.delete(d)
    await db.flush()
    return {"dossiers": len(liste), "nouveaux": nouveaux, "disparus": len(disparus)}


async def a_relever(db, compte_id) -> list[dict]:
    """Les dossiers suivis à relever EN PLUS de la réception et du Spam : `{nom, uidvalidity, dernier_uid}`."""
    from models.mail import MailDossier
    rows = (await db.execute(select(MailDossier).where(
        MailDossier.compte_id == compte_id, MailDossier.suivi.is_(True), MailDossier.selectionnable.is_(True),
        MailDossier.usage.is_(None) | MailDossier.usage.not_in(TOUJOURS_SUIVIS)).order_by(MailDossier.rang))).scalars().all()
    return [{"nom": d.nom, "uidvalidity": d.uidvalidity, "dernier_uid": d.dernier_uid} for d in rows]


async def compteurs(db, compte_ids: list) -> dict[tuple, tuple[int, int]]:
    """{(compte_id, nom en cache): (mails, non lus)} pour les boîtes données — depuis le cache, jamais le serveur."""
    from sqlalchemy import case
    from models.mail import MailMessage
    if not compte_ids:
        return {}
    rows = (await db.execute(select(
        MailMessage.compte_id, MailMessage.dossier, func.count(),
        func.sum(case((MailMessage.lu.is_(False), 1), else_=0))
    ).where(MailMessage.compte_id.in_(compte_ids)).group_by(MailMessage.compte_id, MailMessage.dossier))).all()
    return {(cid, dossier): (int(n or 0), int(nl or 0)) for cid, dossier, n, nl in rows}


async def lister(db, comptes: list) -> list[dict]:
    """L'arbre des boîtes données (ordre du serveur), avec les compteurs du cache."""
    from models.mail import MailDossier
    ids = [c.id for c in comptes]
    if not ids:
        return []
    rows = (await db.execute(select(MailDossier).where(MailDossier.compte_id.in_(ids))
                             .order_by(MailDossier.compte_id, MailDossier.rang))).scalars().all()
    nombres = await compteurs(db, ids)
    rang_compte = {c.id: i for i, c in enumerate(comptes)}
    rows.sort(key=lambda d: (rang_compte.get(d.compte_id, 99), d.rang or 0))
    return [dossier_dict(d, *nombres.get((d.compte_id, nom_cache(d)), (0, 0))) for d in rows]


async def dossier_a_moi(db, dossier_id, utilisateur_id):
    """Le dossier s'il appartient à une boîte de l'utilisateur, sinon None."""
    import uuid
    from models.mail import MailCompte, MailDossier
    try:
        did = uuid.UUID(str(dossier_id))
    except ValueError:
        return None
    return (await db.execute(select(MailDossier).join(MailCompte, MailCompte.id == MailDossier.compte_id).where(
        MailDossier.id == did, MailCompte.utilisateur_id == utilisateur_id))).scalar_one_or_none()


async def changer_suivi(db, d, suivi: bool) -> None:
    """Cocher / décocher « suivre ce dossier ». Décocher retire ses mails du cache (ils ne sont plus relevés) ;
    recocher les relèvera à nouveau dans la fenêtre. Lève ValueError pour la réception, le Spam (toujours
    relevés) et un dossier non sélectionnable (qui ne contient que des sous-dossiers)."""
    from models.mail import MailMessage
    if d.usage in TOUJOURS_SUIVIS:
        raise ValueError("La réception et le dossier des indésirables sont toujours relevés.")
    if not d.selectionnable:
        raise ValueError("Ce dossier ne contient pas de mails, seulement des sous-dossiers.")
    if not suivi and d.suivi:
        await db.execute(delete(MailMessage).where(MailMessage.compte_id == d.compte_id,
                                                   MailMessage.dossier == d.nom))
        d.uidvalidity, d.dernier_uid = None, None
    d.suivi = bool(suivi)
    await db.flush()


async def enfiler_releve(db, compte) -> bool:
    """Une relève de la boîte, sauf si une attend déjà (même garde que le bouton 🔄)."""
    from services import job_worker
    deja = (await db.execute(text(
        "SELECT 1 FROM jobs WHERE statut IN ('pending','running') AND type = 'mail_releve' "
        "AND parametres->>'compte_id' = :cid LIMIT 1"), {"cid": str(compte.id)})).scalar()
    if deja:
        return False
    await job_worker.enqueue(db, "mail_releve", {"compte_id": str(compte.id), "cible": compte.libelle})
    return True
