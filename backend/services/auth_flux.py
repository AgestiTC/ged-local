"""
Flux de connexion SSO (OIDC) — plan cohérence-structure, étape 11 bis
=====================================================================
La logique de `/api/auth/login` et `/api/auth/callback`, déplacée de `routers/auth.py` : tentative en
base (state, nonce, PKCE), limites de débit, échange du code, validation du jeton d'identité, création ou
mise à jour de la fiche, ouverture de la session. Le routeur ne garde que la lecture de la requête (IP,
cookies, schéma HTTPS) et la réponse (cookies, redirection).

Deux sorties d'échec :
- `Indisponible` (503), `TropDeDemandes` (429) : refus de DÉMARRER la connexion, rendu en JSON par le routeur ;
- `ErreurConnexion(code)` : échec du RETOUR du SSO, rendu en redirection `/?auth_erreur=<code>`.
"""
import hashlib
import hmac
import secrets
from datetime import timedelta
from urllib.parse import urlencode

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger
from models.auth import DefiWebauthn, OidcTentative, SessionAuth, Utilisateur
from services import acces, oidc_service, runtime_config
from services.erreurs_metier import Indisponible, TropDeDemandes
from services.oidc_service import OidcError
from services.session_auth import utc as _utc

log = get_logger(__name__)

COOKIE_NAVIGATEUR = "matotheque_oidc"   # lie le state au navigateur qui a lancé la connexion
# Un cookie PAR tentative (`matotheque_oidc_<empreinte du state>`) : deux lancements rapprochés (double
# clic, deux onglets) ne s'écrasent plus — avec un nom unique, le 2e remplaçait le secret du 1er et le
# retour du SSO pour le 1er finissait en « etat_invalide » (constaté en prod le 11/12/2026).
# L'ancien nom unique reste LU (transition : tentative lancée juste avant un déploiement).


def nom_cookie_navigateur(state: str) -> str:
    """Nom du cookie de liaison d'UNE tentative, dérivé du state (jamais le state lui-même)."""
    return f"{COOKIE_NAVIGATEUR}_{hashlib.sha256(state.encode()).hexdigest()[:16]}"

TENTATIVE_TTL = timedelta(minutes=10)

MAX_TENTATIVES = 200   # connexions en cours simultanées (borne la table face à des appels en boucle)
# Par IP : 20 démarrages de connexion par minute (fenêtre glissante, EN BASE : 2 workers), et au plus 50
# en attente (TTL 10 min) — une seule IP ne peut donc jamais atteindre la borne globale.
MAX_PAR_MINUTE_PAR_IP = 20
FENETRE_IP = timedelta(minutes=1)
MAX_TENTATIVES_PAR_IP = 50

PORTEES = ("openid", "profile", "email", "groups")


class ErreurConnexion(Exception):
    """Le retour du SSO est refusé : `code` est celui de `/?auth_erreur=<code>`, `retour` où la personne allait."""

    def __init__(self, code: str, retour: str = "/"):
        super().__init__(code)
        self.code = code
        self.retour = retour


def _portees(disco: dict) -> str:
    """
    Portées demandées : celles qu'on veut ET que le SSO annonce (`scopes_supported`). Le SSO Server
    Synology n'annonce pas « profile » (relevé le 31/10/2026) : la demander risquerait un refus.
    Sans liste annoncée, on demande tout. « openid » est toujours demandé.
    """
    annoncees = disco.get("scopes_supported")
    if not isinstance(annoncees, list):
        return " ".join(PORTEES)
    return " ".join(p for p in PORTEES if p == "openid" or p in annoncees)


def _identifiant(claims: dict) -> object:
    """Identifiant de connexion : « preferred_username » (standard) ou « username » (Synology)."""
    return claims.get("preferred_username") or claims.get("username")


async def _utilisateur_par_sub(db: AsyncSession, emetteur: str, sub: str) -> Utilisateur | None:
    """Fiche d'un compte : le `sub` n'est unique que PAR émetteur."""
    return (await db.execute(select(Utilisateur).where(
        Utilisateur.emetteur == emetteur, Utilisateur.sub == sub))).scalar_one_or_none()


async def purger_tentatives(db: AsyncSession, now) -> None:
    """Efface les tentatives SSO et les défis de clés d'accès périmés (sans commit)."""
    for table in (OidcTentative, DefiWebauthn):
        await db.execute(delete(table).where(table.creee < now - TENTATIVE_TTL)
                         .execution_options(synchronize_session=False))


async def limiter_par_ip(db: AsyncSession, ip: str, now) -> None:
    """
    Limite de connexion PAR IP, commune au SSO et aux clés d'accès : une IP qui insiste n'écrit rien de plus et
    ne bloque qu'ELLE-MÊME. Lève `TropDeDemandes` (429). Les périmés ont été purgés par l'appelant.
    """
    recentes = en_attente = 0
    for table in (OidcTentative, DefiWebauthn):
        recentes += (await db.execute(select(func.count()).select_from(table).where(
            table.ip == ip, table.creee > now - FENETRE_IP))).scalar_one()
        en_attente += (await db.execute(select(func.count()).select_from(table).where(
            table.ip == ip))).scalar_one()
    if recentes >= MAX_PAR_MINUTE_PAR_IP or en_attente >= MAX_TENTATIVES_PAR_IP:
        await db.commit()
        log.warning("Connexion : trop de tentatives depuis une adresse", ip=ip)
        raise TropDeDemandes("Trop de tentatives de connexion depuis cette adresse, réessayez dans une minute.")


def ouvrir_session(db: AsyncSession, user: Utilisateur, now, methode: str) -> str:
    """La SEULE fabrique de session (SSO, clé d'accès, lien par mail) : ajoute la ligne, rend le jeton du cookie. Sans commit."""
    jeton = oidc_service.nouveau_jeton()
    db.add(SessionAuth(id=oidc_service.hacher_jeton(jeton), utilisateur_id=user.id, creee=now, methode=methode,
                       derniere_activite=now, expire_max=now + timedelta(seconds=oidc_service.duree_max_s())))
    return jeton


async def demarrer_connexion(db: AsyncSession, ip: str, retour: str) -> tuple[str, str, str]:
    """
    Ouvre une tentative de connexion. Renvoie `(url du SSO, secret du navigateur, nom du cookie)` : le
    routeur redirige vers l'URL et pose le secret dans le cookie de CETTE tentative. Lève `Indisponible` (503) si le SSO n'est pas configuré ou
    injoignable, `ErreurMetier` 429 si l'IP (ou la table) a trop de tentatives.
    """
    if not oidc_service.configure():
        raise Indisponible("Connexion SSO non configurée (Paramètres › Authentification).")
    try:
        disco = await oidc_service.discover()
        endpoint = disco.get("authorization_endpoint")
        if not isinstance(endpoint, str) or not endpoint:
            raise OidcError("sso_indisponible")
    except OidcError:
        raise Indisponible("SSO injoignable.") from None

    now = oidc_service.maintenant()
    await purger_tentatives(db, now)
    await db.execute(delete(SessionAuth).where(
        (SessionAuth.expire_max < now)
        | (SessionAuth.derniere_activite < now - timedelta(seconds=oidc_service.inactivite_s())))
        .execution_options(synchronize_session=False))
    await limiter_par_ip(db, ip, now)
    en_cours = (await db.execute(select(func.count()).select_from(OidcTentative))).scalar_one()
    if en_cours >= MAX_TENTATIVES:
        await db.commit()
        raise TropDeDemandes("Trop de tentatives de connexion en cours, réessayez dans quelques minutes.")
    verifier, challenge = oidc_service.pkce_paire()
    state, nonce = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    secret_nav = secrets.token_urlsafe(32)
    db.add(OidcTentative(state=state, nonce=nonce, code_verifier=verifier, creee=now, ip=ip,
                         retour=oidc_service.retour_sur(retour),
                         navigateur=hashlib.sha256(secret_nav.encode()).hexdigest()))
    await db.commit()
    params = {
        "response_type": "code",
        "client_id": runtime_config.effective("oidc_client_id"),
        "redirect_uri": runtime_config.effective("oidc_redirect_uri"),
        "scope": _portees(disco),
        "state": state, "nonce": nonce,
        "code_challenge": challenge, "code_challenge_method": "S256",
    }
    sep = "&" if "?" in endpoint else "?"
    return f"{endpoint}{sep}{urlencode(params)}", secret_nav, nom_cookie_navigateur(state)


async def _consommer_tentative(db: AsyncSession, state: str, cookie_nav: str):
    """La tentative du `state` (usage unique, ATOMIQUE), après contrôle du navigateur et de l'âge."""
    if not state:
        raise ErreurConnexion("etat_invalide")
    # Usage unique ATOMIQUE : le DELETE ... RETURNING tranche entre deux workers (un seul reçoit la
    # ligne), et la suppression est commitée AVANT toute validation, quoi qu'il arrive ensuite.
    res = await db.execute(delete(OidcTentative).where(OidcTentative.state == state).returning(
        OidcTentative.nonce, OidcTentative.code_verifier, OidcTentative.retour, OidcTentative.creee,
        OidcTentative.navigateur))
    tent = res.first()
    await db.commit()
    if tent is None:
        log.warning("Callback OIDC : state inconnu ou rejoué")
        raise ErreurConnexion("etat_invalide")
    # Le state doit revenir dans le navigateur qui a lancé la connexion (sinon : login CSRF, un
    # attaquant ferait ouvrir à la victime une session sur le compte de l'attaquant).
    if not cookie_nav or not hmac.compare_digest(
            hashlib.sha256(cookie_nav.encode()).hexdigest().encode(), tent.navigateur.encode()):
        log.warning("Callback OIDC : state non lié à ce navigateur")
        raise ErreurConnexion("etat_invalide")
    if oidc_service.maintenant() - _utc(tent.creee) > TENTATIVE_TTL:
        log.warning("Callback OIDC : tentative expirée")
        raise ErreurConnexion("etat_expire")
    return tent


async def _valider_retour(code: str, verifier: str, nonce: str) -> dict:
    """Échange le code et valide le jeton d'identité : renvoie ses revendications."""
    try:
        disco = await oidc_service.discover()
        jetons = await oidc_service.exchange_code(disco, code, verifier)
        jwks_uri = disco.get("jwks_uri") or ""
        jwks = await oidc_service.get_jwks(jwks_uri)
        id_token = jetons["id_token"]
        kid = oidc_service.entete_jeton(id_token).get("kid")
        if not any(k.get("kid") == kid for k in jwks.get("keys", []) if isinstance(k, dict)):
            jwks = await oidc_service.get_jwks(jwks_uri, forcer=True)  # rotation de clé côté SSO
        return oidc_service.validate_id_token(
            id_token, jwks, issuer=oidc_service.emetteur_configure(),
            client_id=runtime_config.effective("oidc_client_id").strip(), nonce=nonce)
    except OidcError as e:
        log.warning("Connexion SSO refusée", code=e.code, detail=str(e))
        raise ErreurConnexion(e.code) from None


async def _fiche_utilisateur(db: AsyncSession, claims: dict, role: str, now) -> Utilisateur:
    """Retrouve (ou crée) la fiche du compte, la met à jour depuis les revendications."""
    emetteur = oidc_service.emetteur_configure()
    user = await _utilisateur_par_sub(db, emetteur, claims["sub"])
    if user is None:
        # Création dans un savepoint : si une autre connexion du même `sub` s'est glissée entre la
        # lecture et l'insertion (UNIQUE), on relit la fiche au lieu de planter en 500.
        try:
            async with db.begin_nested():
                user = Utilisateur(emetteur=emetteur, sub=claims["sub"], role=role, bloque=False, premiere_connexion=now)
                db.add(user)
                await db.flush()
        except IntegrityError:
            user = await _utilisateur_par_sub(db, emetteur, claims["sub"])
            if user is None:
                raise ErreurConnexion("sso_indisponible") from None
    if user.bloque:
        log.warning("Connexion refusée : compte bloqué", identifiant=user.identifiant)
        raise ErreurConnexion("compte_bloque")
    return user


async def terminer_connexion(db: AsyncSession, *, code: str, state: str, error: str,
                             cookie_navigateur: str) -> tuple[str, str]:
    """
    Retour du SSO : valide, crée ou met à jour la fiche, ouvre la session. Renvoie
    `(jeton de session en clair, adresse de retour)` ; le routeur pose le cookie et redirige.
    Lève `ErreurConnexion(code)` pour tout échec.
    """
    tent = await _consommer_tentative(db, state, cookie_navigateur)
    if error or not code:
        log.warning("Callback OIDC : refus côté SSO")
        raise ErreurConnexion("sso_refuse")
    if not oidc_service.configure():
        raise ErreurConnexion("non_configure")

    try:
        claims = await _valider_retour(code, tent.code_verifier, tent.nonce)
    except ErreurConnexion as e:
        e.retour = tent.retour
        raise

    groupes = oidc_service.groupes_de(claims)
    role = oidc_service.role_depuis_groupes(groupes)
    if role is None:
        log.warning("Connexion refusée : groupe absent", identifiant=oidc_service.texte_borne(_identifiant(claims)))
        # Exigence 9 : une personne CONNUE qui n'a plus aucun des deux groupes (retirée au NAS) perd
        # ses sessions ouvertes — sinon elles resteraient valides jusqu'à 12 h d'inactivité / 7 jours.
        connu = await _utilisateur_par_sub(db, oidc_service.emetteur_configure(), claims["sub"])
        if connu is not None:
            await db.execute(delete(SessionAuth).where(SessionAuth.utilisateur_id == connu.id)
                             .execution_options(synchronize_session=False))
            connu.derniere_connexion_sso = None   # ses clés d'accès ne valent plus rien avant un SSO accepté
            await db.commit()
            acces.invalider_utilisateur(connu.id)   # cache de session
            log.warning("Sessions supprimées : accès retiré", identifiant=connu.identifiant)
        raise ErreurConnexion("acces_refuse")

    now = oidc_service.maintenant()
    user = await _fiche_utilisateur(db, claims, role, now)
    user.identifiant = oidc_service.texte_borne(_identifiant(claims))
    user.nom = oidc_service.texte_borne(claims.get("name")) or user.identifiant
    user.email = oidc_service.texte_borne(claims.get("email"))
    user.groupes, user.role, user.derniere_connexion = oidc_service.groupes_a_stocker(groupes), role, now
    user.derniere_connexion_sso = now
    await db.flush()

    jeton = ouvrir_session(db, user, now, "sso")
    await db.commit()
    acces.invalider_utilisateur(user.id)   # APRÈS le commit : rôle/groupes relus du SSO, le cache repart de la base
    log.info("Connexion SSO réussie", identifiant=user.identifiant, role=role)
    return jeton, tent.retour
