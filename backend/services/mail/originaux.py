"""
Relecture du mail d'origine — plan cohérence-structure, étape 11, lot C
=======================================================================
Relit un mail en LECTURE SEULE sur le serveur IMAP (partagé par « répondre » et « créer depuis un mail »).
"""
import asyncio

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession


async def lire_original(db: AsyncSession, compte, mail) -> bytes:
    """Le mail d'origine, relu en LECTURE SEULE. 502 avec le motif sinon."""
    from services.mail import connexion, lecture
    from services.mail import oauth_microsoft as msoauth
    from services.mail.releve import secret_de
    if mail.taille and mail.taille > lecture.TAILLE_MAX:
        raise HTTPException(502, "Mail trop volumineux pour être relu.")
    try:
        dossier = lecture.dossier_imap(compte, mail)
        secret = await secret_de(db, compte)
        bruts = await asyncio.to_thread(
            lecture._lire_plusieurs_sync, (compte.imap_hote, compte.imap_port, compte.imap_chiffrement),
            compte.imap_verifier_tls, compte.identifiant, secret, dossier, mail.uidvalidity, [mail.uid])
    except (lecture.ErreurLecture, msoauth.ErreurOAuth) as e:
        raise HTTPException(502, str(e)) from e
    except Exception as e:  # noqa: BLE001 — tout échec IMAP devient un motif lisible
        raise HTTPException(502, connexion.traduire(e, "IMAP")) from e
    brut = bruts.get(mail.uid)
    if brut is None:
        raise HTTPException(502, "Ce mail n'est plus sur le serveur (supprimé ou déplacé).")
    return brut
