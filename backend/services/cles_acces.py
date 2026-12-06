"""
Clés d'accès (passkeys / WebAuthn) — connexion directe dans Matothèque, sans mot de passe
==========================================================================================
Le SSO du NAS reste la source des droits : il faut s'y être connecté il y a moins de 15 min pour AJOUTER une
clé, et il y a moins de 30 jours pour s'en SERVIR. Une clé ne donne jamais plus que la fiche (rôle, blocage).

- Origine et RP ID attendus : ceux de `oidc_redirect_uri` (réglage), JAMAIS des en-têtes de la requête.
- Défis en base (2 processus), 5 min, usage unique (UPDATE conditionnel), liés au navigateur par cookie ; un défi
  d'inscription ne vaut pas pour une connexion et appartient à une personne.
- Échecs : message public neutre, détail au journal.
"""
import hashlib
import ipaddress
import json
import secrets
from datetime import timedelta
from urllib.parse import urlsplit
from uuid import UUID

import webauthn
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from webauthn.helpers import bytes_to_base64url, parse_authentication_credential_json
from webauthn.helpers.structs import (
    AttestationConveyancePreference,
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from logger import get_logger
from models.auth import CleAcces, DefiWebauthn, SessionAuth, Utilisateur
from services import acces, audit, auth_flux, oidc_service, runtime_config
from services.erreurs_metier import Conflit, Indisponible, Interdit, Introuvable, Invalide, TropDeDemandes
from services.session_auth import utc as _utc

log = get_logger(__name__)

COOKIE_NAVIGATEUR = "matotheque_cle"   # lie le défi au navigateur qui l'a demandé
DEFI_TTL = timedelta(minutes=5)
SESSION_RECENTE = timedelta(minutes=15)
SSO_VALIDE = timedelta(days=30)
MAX_CLES = 10
MAX_DEFIS = 200        # défis en attente, toutes adresses confondues (borne la table)
NOM_MAX = 60
NOM_RP = "Matothèque"

INSCRIPTION, CONNEXION = "inscription", "connexion"

REFUS = "Cette clé d'accès n'a pas permis de vous connecter. Utilisez le compte du NAS."
REFUS_AJOUT = "Cette clé d'accès n'a pas pu être enregistrée. Recommencez."
REFUS_DEFI = "La demande a expiré ou vient d'un autre navigateur. Recommencez."
REFUS_SSO_ANCIEN = ("Votre dernière connexion avec le compte du NAS est trop ancienne : "
                    "reconnectez-vous une fois avec le compte du NAS.")
REFUS_SESSION = "Pour ajouter une clé d'accès, reconnectez-vous avec le compte du NAS."


def _est_ip(hote: str) -> bool:
    try:
        ipaddress.ip_address(hote)
        return True
    except ValueError:
        return False


def site() -> tuple[str, str]:
    """
    `(RP ID, origine)` de l'adresse de connexion réglée. https exigé (http toléré pour `localhost`, contexte sécurisé
    du navigateur) ; une adresse IP ne peut pas être un RP ID. Lève `Indisponible` (503) sinon.
    """
    try:
        p = urlsplit(acces.origine_http(runtime_config.effective("oidc_redirect_uri")) or "")
        schema, hote, port = p.scheme, p.hostname or "", p.port
    except ValueError:
        schema, hote, port = "", "", None
    if not hote or _est_ip(hote) or not (schema == "https" or hote == "localhost"):
        raise Indisponible("Les clés d'accès demandent une adresse de connexion en https (Paramètres › Authentification).")
    # Le navigateur n'écrit jamais le port par défaut dans l'origine.
    defaut = 443 if schema == "https" else 80
    return hote, f"{schema}://{hote}" + (f":{port}" if port and port != defaut else "")


def _qui(user: Utilisateur) -> str:
    return user.identifiant or user.nom or "inconnu"


def _empreinte(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


# ─── Défis ────────────────────────────────────────────────────────────────────

async def _nouveau_defi(db: AsyncSession, usage: str, ip: str, *, utilisateur_id: UUID | None = None,
                        retour: str = "/") -> tuple[bytes, str]:
    """Enregistre un défi ; rend `(défi, secret du navigateur)`. Purge les périmés, borne le débit (429)."""
    now = oidc_service.maintenant()
    await db.execute(delete(DefiWebauthn).where(DefiWebauthn.creee < now - DEFI_TTL)
                     .execution_options(synchronize_session=False))
    await auth_flux.purger_tentatives(db, now)
    await auth_flux.limiter_par_ip(db, ip, now)
    en_attente = (await db.execute(select(func.count()).select_from(DefiWebauthn).where(
        DefiWebauthn.consomme.is_(None)))).scalar_one()
    if en_attente >= MAX_DEFIS:
        await db.commit()
        raise TropDeDemandes("Trop de tentatives de connexion en cours, réessayez dans quelques minutes.")
    defi, secret = secrets.token_bytes(32), secrets.token_urlsafe(32)
    db.add(DefiWebauthn(defi=bytes_to_base64url(defi), usage=usage, utilisateur_id=utilisateur_id, ip=ip,
                        navigateur=_empreinte(secret), retour=oidc_service.retour_sur(retour), creee=now))
    await db.commit()
    return defi, secret


async def _consommer_defi(db: AsyncSession, usage: str, secret: str,
                          utilisateur_id: UUID | None = None) -> tuple[bytes, str]:
    """
    `(défi, retour)` de CE navigateur, pour CET usage (et cette personne). Usage unique ATOMIQUE : l'UPDATE
    conditionnel tranche entre deux processus, et il est commité AVANT toute vérification.
    """
    ligne = None
    now = oidc_service.maintenant()
    if secret:
        personne = (DefiWebauthn.utilisateur_id.is_(None) if utilisateur_id is None
                    else DefiWebauthn.utilisateur_id == utilisateur_id)
        res = await db.execute(update(DefiWebauthn).where(
            DefiWebauthn.navigateur == _empreinte(secret), DefiWebauthn.usage == usage, personne,
            DefiWebauthn.consomme.is_(None), DefiWebauthn.creee > now - DEFI_TTL)
            .values(consomme=now).returning(DefiWebauthn.defi, DefiWebauthn.retour)
            .execution_options(synchronize_session=False))
        ligne = res.first()
        await db.commit()
    if ligne is None:
        log.warning("Clé d'accès : défi absent, déjà utilisé, périmé ou d'un autre navigateur", usage=usage)
        raise Interdit(REFUS_DEFI)
    return webauthn.base64url_to_bytes(ligne.defi), ligne.retour


# ─── Connexion ────────────────────────────────────────────────────────────────

async def demarrer_connexion(db: AsyncSession, ip: str, retour: str) -> tuple[dict, str]:
    """Options de `navigator.credentials.get` (clé découvrable : aucun identifiant saisi) et secret du navigateur."""
    rp_id, _ = site()
    defi, secret = await _nouveau_defi(db, CONNEXION, ip, retour=retour)
    options = webauthn.generate_authentication_options(
        rp_id=rp_id, challenge=defi, timeout=int(DEFI_TTL.total_seconds() * 1000),
        user_verification=UserVerificationRequirement.REQUIRED)
    return json.loads(webauthn.options_to_json(options)), secret


async def _cle_et_personne(db: AsyncSession, reponse) -> tuple[CleAcces, Utilisateur] | None:
    """La clé nommée par la réponse et sa personne, si le « user handle » rendu par l'appareil est bien le sien."""
    ligne = (await db.execute(
        select(CleAcces, Utilisateur).join(Utilisateur, Utilisateur.id == CleAcces.utilisateur_id)
        .where(CleAcces.identifiant_cle == bytes_to_base64url(reponse.raw_id))
        .execution_options(populate_existing=True))).first()
    if ligne is None or reponse.response.user_handle != ligne[1].id.bytes:
        return None
    return ligne[0], ligne[1]


async def _refuser(user: Utilisateur, cle: CleAcces, raison: str, message: str = REFUS) -> None:
    """Refus d'une clé dont la signature est BONNE : tracé au journal d'audit, puis `Interdit`."""
    log.warning("Connexion par clé refusée", identifiant=user.identifiant, raison=raison)
    await audit.emit("auth_cle_refusee", "error", acteur=_qui(user), cible=f"cle:{cle.nom}", auteur=user.identifiant,
                     message=f"Connexion par clé d'accès refusée : {raison}")
    raise Interdit(message)


async def terminer_connexion(db: AsyncSession, credential, cookie_navigateur: str) -> tuple[str, str]:
    """
    Vérifie la réponse de la clé et ouvre la session : `(jeton de session, adresse de retour)`. Tout refus lève
    `Interdit` (403) ; seul le SSO trop ancien a son message, les autres sont neutres.
    """
    rp_id, origine = site()
    defi, retour = await _consommer_defi(db, CONNEXION, cookie_navigateur)
    try:
        reponse = parse_authentication_credential_json(credential)
    except Exception as e:  # noqa: BLE001 — entrée d'un anonyme : toute forme inattendue est un refus
        log.warning("Clé d'accès : réponse illisible", erreur=type(e).__name__)
        raise Interdit(REFUS) from None
    trouvee = await _cle_et_personne(db, reponse)
    if trouvee is None:
        log.warning("Clé d'accès inconnue, ou présentée pour une autre personne")
        raise Interdit(REFUS)
    cle, user = trouvee
    try:
        # Compteur passé à 0 : la bibliothèque le juge AVANT la signature ; on le juge nous-mêmes, après.
        verifiee = webauthn.verify_authentication_response(
            credential=reponse, expected_challenge=defi, expected_rp_id=rp_id, expected_origin=origine,
            credential_public_key=cle.cle_publique, credential_current_sign_count=0,
            require_user_verification=True)
    except Exception as e:  # noqa: BLE001 — idem
        log.warning("Clé d'accès : vérification refusée", identifiant=user.identifiant, detail=str(e)[:200])
        raise Interdit(REFUS) from None

    now = oidc_service.maintenant()
    ancien, nouveau = cle.compteur, verifiee.new_sign_count
    if (ancien or nouveau) and nouveau <= ancien:
        await _refuser(user, cle, f"compteur de signature en régression ({nouveau} après {ancien}), clé peut-être copiée")
    if user.bloque:
        await _refuser(user, cle, "compte bloqué")
    if user.role not in (acces.ADMIN, acces.UTILISATEUR):
        await _refuser(user, cle, "aucun rôle")
    sso = _utc(user.derniere_connexion_sso)
    if sso is None or now - sso > SSO_VALIDE:
        await _refuser(user, cle, "dernière connexion par le NAS trop ancienne", REFUS_SSO_ANCIEN)

    # Conditionnel : deux réponses de même compteur, ou une clé retirée entre-temps, n'ouvrent pas de session.
    res = await db.execute(update(CleAcces).where(CleAcces.id == cle.id, CleAcces.compteur == ancien)
                           .values(compteur=nouveau, derniere_utilisation=now)
                           .execution_options(synchronize_session=False))
    if not res.rowcount:
        await db.rollback()
        log.warning("Clé d'accès : retirée ou utilisée en même temps ailleurs")
        raise Interdit(REFUS)
    user.derniere_connexion = now   # PAS `derniere_connexion_sso` : seul le NAS la fait avancer
    jeton = auth_flux.ouvrir_session(db, user, now, "cle")
    await db.commit()
    log.info("Connexion par clé d'accès réussie", identifiant=user.identifiant, role=user.role)
    await audit.emit("auth_connexion_cle", "success", acteur=_qui(user), cible=f"cle:{cle.nom}",
                     auteur=user.identifiant, message=f"{_qui(user)} connecté par la clé d'accès « {cle.nom} »")
    return jeton, retour


# ─── Mes clés ─────────────────────────────────────────────────────────────────

def session_sso_recente(sess: SessionAuth) -> bool:
    """Session ouverte par le SSO (pas par une clé) il y a 15 min au plus : exigée pour ajouter une clé."""
    return sess.methode == "sso" and oidc_service.maintenant() - _utc(sess.creee) <= SESSION_RECENTE


def fiche(c: CleAcces) -> dict:
    """Ce qu'on montre d'une clé."""
    def iso(dt):
        return _utc(dt).isoformat() if dt else None
    return {"id": str(c.id), "nom": c.nom, "creee": iso(c.creee), "derniere_utilisation": iso(c.derniere_utilisation)}


async def lister(db: AsyncSession, utilisateur_id: UUID) -> list[CleAcces]:
    return list((await db.execute(select(CleAcces).where(CleAcces.utilisateur_id == utilisateur_id)
                                  .order_by(CleAcces.creee))).scalars().all())


def _nom_propre(nom: str) -> str:
    propre = " ".join((nom or "").split())[:NOM_MAX]
    if not propre or not propre.isprintable():
        raise Invalide("Donnez un nom à cette clé.")
    return propre


def _verifier_place(nombre: int) -> None:
    if nombre >= MAX_CLES:
        raise Conflit(f"Vous avez déjà {MAX_CLES} clés d'accès : retirez-en une d'abord.")


async def demarrer_inscription(db: AsyncSession, sess: SessionAuth, user: Utilisateur, ip: str) -> tuple[dict, str]:
    """Options de `navigator.credentials.create` et secret du navigateur."""
    if not session_sso_recente(sess):
        raise Interdit(REFUS_SESSION)
    rp_id, _ = site()
    cles = await lister(db, user.id)
    _verifier_place(len(cles))
    defi, secret = await _nouveau_defi(db, INSCRIPTION, ip, utilisateur_id=user.id)
    options = webauthn.generate_registration_options(
        rp_id=rp_id, rp_name=NOM_RP, user_id=user.id.bytes, user_name=_qui(user),
        user_display_name=user.nom or _qui(user), challenge=defi, timeout=int(DEFI_TTL.total_seconds() * 1000),
        attestation=AttestationConveyancePreference.NONE,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.REQUIRED, user_verification=UserVerificationRequirement.REQUIRED),
        exclude_credentials=[PublicKeyCredentialDescriptor(id=webauthn.base64url_to_bytes(c.identifiant_cle))
                             for c in cles])
    return json.loads(webauthn.options_to_json(options)), secret


async def terminer_inscription(db: AsyncSession, sess: SessionAuth, user: Utilisateur, credential: dict, nom: str,
                               cookie_navigateur: str) -> CleAcces:
    """Vérifie la clé créée et l'enregistre. Le défi est consommé quoi qu'il arrive ensuite."""
    if not session_sso_recente(sess):
        raise Interdit(REFUS_SESSION)
    nom, qui, uid = _nom_propre(nom), _qui(user), user.id
    rp_id, origine = site()
    defi, _ = await _consommer_defi(db, INSCRIPTION, cookie_navigateur, uid)
    try:
        verifiee = webauthn.verify_registration_response(
            credential=credential, expected_challenge=defi, expected_rp_id=rp_id, expected_origin=origine,
            require_user_verification=True)
    except Exception as e:  # noqa: BLE001 — toute forme inattendue est un refus
        log.warning("Ajout d'une clé d'accès refusé", identifiant=qui, detail=str(e)[:200])
        raise Invalide(REFUS_AJOUT) from None
    # Fiche verrouillée (PostgreSQL) : deux ajouts simultanés ne dépassent pas le maximum.
    await db.execute(select(Utilisateur.id).where(Utilisateur.id == uid).with_for_update())
    _verifier_place((await db.execute(select(func.count()).select_from(CleAcces).where(
        CleAcces.utilisateur_id == uid))).scalar_one())
    cle = CleAcces(utilisateur_id=uid, identifiant_cle=bytes_to_base64url(verifiee.credential_id),
                   cle_publique=verifiee.credential_public_key, compteur=verifiee.sign_count, nom=nom,
                   creee=oidc_service.maintenant())
    db.add(cle)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        log.warning("Ajout d'une clé d'accès refusé : identifiant déjà enregistré", identifiant=qui)
        raise Conflit("Cette clé d'accès est déjà enregistrée.") from None
    log.warning("Clé d'accès ajoutée", identifiant=qui, nom=nom)
    await audit.emit("auth_cle_ajoutee", "info", acteur=qui, cible=f"cle:{nom}", auteur=qui,
                     message=f"Clé d'accès « {nom} » ajoutée par {qui}")
    return cle


async def _la_mienne(db: AsyncSession, user: Utilisateur, cle_id: UUID) -> CleAcces:
    """Une clé de CETTE personne ; celle d'un autre est « introuvable »."""
    cle = (await db.execute(select(CleAcces).where(
        CleAcces.id == cle_id, CleAcces.utilisateur_id == user.id))).scalar_one_or_none()
    if cle is None:
        raise Introuvable("Clé d'accès introuvable")
    return cle


async def renommer(db: AsyncSession, user: Utilisateur, cle_id: UUID, nom: str) -> CleAcces:
    cle = await _la_mienne(db, user, cle_id)
    cle.nom = _nom_propre(nom)
    await db.commit()
    return cle


async def retirer(db: AsyncSession, user: Utilisateur, cle_id: UUID) -> None:
    cle = await _la_mienne(db, user, cle_id)
    nom, qui = cle.nom, _qui(user)
    await db.execute(delete(CleAcces).where(CleAcces.id == cle.id).execution_options(synchronize_session=False))
    await db.commit()
    log.warning("Clé d'accès retirée", identifiant=qui, nom=nom)
    await audit.emit("auth_cle_retiree", "info", acteur=qui, cible=f"cle:{nom}", auteur=qui,
                     message=f"Clé d'accès « {nom} » retirée par {qui}")
