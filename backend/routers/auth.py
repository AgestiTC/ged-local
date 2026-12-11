"""
Router /api/auth — connexion par le SSO du NAS (OpenID Connect, code + PKCE)
============================================================================
login → (SSO) → callback → cookie de session → me / logout. Sessions et tentatives en base.
Étape 1 du plan : AUCUNE route existante n'est protégée ici ; `utilisateur_courant` est fournie
pour l'étape 2. Les journaux ne contiennent jamais de jeton, de code ni de secret.
"""

import ipaddress
import json
import re
from datetime import timedelta
from urllib.parse import urlencode, urlsplit

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.auth import JetonApi, SessionAuth, Utilisateur
from services import acces, audit, auth_flux, cles_acces, jetons_api, oidc_service, runtime_config
from services.acces import admin_identifie
from services.auth_flux import COOKIE_NAVIGATEUR, TENTATIVE_TTL, ErreurConnexion, nom_cookie_navigateur
from services.erreurs_metier import ErreurMetier, TropVolumineux
from services.oidc_service import OidcError
from services.session_auth import COOKIE, session_valide, utc as _utc, utilisateur_courant

log = get_logger(__name__)
router = APIRouter()


def _https(request: Request) -> bool:
    proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    return proto == "https" or (not proto and request.url.scheme == "https")


def _erreur(code: str) -> RedirectResponse:
    return RedirectResponse(f"/?{urlencode({'auth_erreur': code})}", status_code=302)


# ─── Session courante (réutilisée par l'étape 2) ──────────────────────────────

# ─── Routes ───────────────────────────────────────────────────────────────────

def _no_store(rep):
    """Réponses d'authentification : jamais mises en cache (par le navigateur ou un proxy)."""
    rep.headers["Cache-Control"] = "no-store"
    return rep


def _reseaux_de_confiance() -> list:
    """Réglage `proxys_confiance` : adresses ou réseaux CIDR (virgules/espaces) des proxys qui posent `X-Forwarded-For`."""
    brut = runtime_config.effective("proxys_confiance") or ""
    reseaux = []
    for morceau in re.split(r"[,;\s]+", brut):
        if morceau:
            try:
                reseaux.append(ipaddress.ip_network(morceau, strict=False))
            except ValueError:
                log.warning("proxys_confiance : entrée ignorée (ni adresse ni réseau)", entree=morceau[:64])
    return reseaux


def _ip(texte: str):
    """Adresse valide (IPv4-mappée ramenée à l'IPv4), ou None pour tout texte libre (« unknown »…)."""
    try:
        ip = ipaddress.ip_address((texte or "").strip().strip("[]"))
    except ValueError:
        return None
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        return ip.ipv4_mapped
    return ip


def _dans(adresse: str, reseaux: list) -> bool:
    ip = _ip(adresse)
    return ip is not None and any(ip in r for r in reseaux if r.version == ip.version)


_RESEAUX_INTERNES = tuple(ipaddress.ip_network(n) for n in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8", "169.254.0.0/16",
    "::1/128", "fc00::/7", "fe80::/10"))


def _pair_interne(ip) -> bool:
    """Pair interne (RFC1918, boucle locale, lien local, fc00::/7) : un proxy de notre réseau.
    Liste explicite : `is_private` compte aussi les plages de documentation (203.0.113.0/24…)."""
    return ip is not None and any(ip in r for r in _RESEAUX_INTERNES if r.version == ip.version)


def ip_source(request: Request) -> str:
    """
    Adresse du client.
    - `proxys_confiance` renseigné : `X-Forwarded-For` n'est cru QUE si le pair est dans la liste. On lit
      l'en-tête de droite à gauche en sautant les proxys de confiance : la première adresse restante est
      celle que le premier proxy a vue (ce qui est écrit plus à gauche par l'appelant ne compte pas).
    - `proxys_confiance` vide (défaut) : si le pair est INTERNE (réseau Docker, LAN, boucle locale) et que
      l'en-tête est présent, on prend sa DERNIÈRE entrée, celle qu'a ajoutée le nginx du frontend. Suppose que
      ce dernier proxy écrit l'adresse qu'il voit à droite (`X-Forwarded-For $proxy_add_x_forwarded_for`,
      frontend/nginx.conf). Un pair public n'est jamais cru : son en-tête forgé est ignoré.
    - Entrée qui n'est pas une adresse (« unknown », texte libre) : ignorée, on garde l'adresse du pair.
    """
    pair = (request.client.host if request.client else "")[:64]
    brut = [p.strip() for p in (request.headers.get("x-forwarded-for") or "").split(",") if p.strip()]
    reseaux = _reseaux_de_confiance()
    if reseaux:
        if not _dans(pair, reseaux):
            return pair
        for candidate in reversed(brut):
            if _ip(candidate) is None:
                return pair
            if not _dans(candidate, reseaux):
                return str(_ip(candidate))
        return pair
    if brut and _pair_interne(_ip(pair)) and _ip(brut[-1]) is not None:
        return str(_ip(brut[-1]))
    return pair


@router.get("/auth/login")
async def login(request: Request, retour: str = "/", db: AsyncSession = Depends(get_db)):
    """Démarre la connexion : tentative en base (state, nonce, PKCE) puis 302 vers le SSO."""
    return _no_store(await _login(request, retour, db))


async def _login(request: Request, retour: str, db: AsyncSession):
    """Lit la requête (IP), délègue au flux, rend la redirection vers le SSO et le cookie de liaison."""
    try:
        url, secret_nav, nom_cookie = await auth_flux.demarrer_connexion(db, ip_source(request), retour)
    except ErreurMetier as e:   # SSO absent / injoignable (503), trop de tentatives (429)
        return JSONResponse({"detail": e.detail}, status_code=e.statut)
    rep = RedirectResponse(url, status_code=302)
    rep.set_cookie(nom_cookie, secret_nav, max_age=int(TENTATIVE_TTL.total_seconds()), httponly=True,
                   samesite="lax", path="/api/auth", secure=_https(request))
    return rep


@router.get("/auth/callback")
async def callback(request: Request, code: str = "", state: str = "", error: str = "",
                   db: AsyncSession = Depends(get_db)):
    """Retour du SSO : valide, ouvre la session, pose le cookie. Toute erreur → /?auth_erreur=code."""
    rep = _no_store(await _callback(request, code, state, error, db))
    # Le cookie de liaison n'a servi qu'une fois : effacé quelle que soit l'issue (celui de la tentative,
    # et l'ancien nom unique s'il traîne). Les cookies des AUTRES tentatives restent : elles peuvent aboutir.
    noms = [COOKIE_NAVIGATEUR] + ([nom_cookie_navigateur(state)] if state else [])
    for nom in noms:
        rep.delete_cookie(nom, path="/api/auth", httponly=True, samesite="lax", secure=_https(request))
    return rep


async def _callback(request: Request, code: str, state: str, error: str, db: AsyncSession):
    """Lit la requête (cookie de liaison), délègue au flux, pose le cookie de session et redirige."""
    try:
        jeton, retour = await auth_flux.terminer_connexion(
            db, code=code, state=state, error=error,
            cookie_navigateur=_cookie_de_tentative(request, state))
    except ErreurConnexion as e:
        return _erreur(e.code)
    return _poser_session(request, RedirectResponse(oidc_service.retour_sur(retour), status_code=302), jeton)


def _cookie_de_tentative(request: Request, state: str) -> str:
    """Le secret de liaison de CETTE tentative ; à défaut l'ancien cookie unique (transition)."""
    if state:
        propre = request.cookies.get(nom_cookie_navigateur(state), "")
        if propre:
            return propre
    return request.cookies.get(COOKIE_NAVIGATEUR, "")


def _poser_session(request: Request, rep, jeton: str):
    """Le cookie de session, identique pour le SSO et les clés d'accès."""
    rep.set_cookie(COOKIE, jeton, max_age=oidc_service.duree_max_s(), httponly=True,
                   samesite="lax", path="/", secure=_https(request))
    return rep


@router.post("/auth/logout")
async def logout(request: Request, db: AsyncSession = Depends(get_db)) -> JSONResponse:
    """Supprime la session, efface le cookie, indique où clore la session côté SSO."""
    jeton = request.cookies.get(COOKIE)
    if jeton:
        empreinte = oidc_service.hacher_jeton(jeton)
        await db.execute(delete(SessionAuth).where(SessionAuth.id == empreinte)
                         .execution_options(synchronize_session=False))
        await db.commit()
        acces.invalider_session(empreinte)   # cache de session : refus dès la requête suivante (ce process)
    fin = None
    if oidc_service.configure():
        try:
            fin = (await oidc_service.discover()).get("end_session_endpoint")
        except OidcError:
            fin = None
    rep = JSONResponse({"deconnecte": True, "end_session_endpoint": fin})
    rep.delete_cookie(COOKIE, path="/", httponly=True, samesite="lax", secure=_https(request))
    return rep


def _lien_wiki() -> str | None:
    """URL BookStack si c'est un lien http(s) sans identifiants intégrés, sinon None."""
    url = (runtime_config.effective("bookstack_url") or "").strip()
    try:
        p = urlsplit(url)
    except ValueError:
        return None
    if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password:
        return None
    return url


@router.get("/auth/me")
async def me(request: Request, response: Response, db: AsyncSession = Depends(get_db)) -> dict:
    """État d'authentification courant (n'échoue jamais : pas de session = utilisateur null)."""
    _no_store(response)
    user = await utilisateur_courant(request, db)
    etat = {
        "auth_active": oidc_service.auth_active(),
        # Origine (schéma + hôte + port) de la redirect_uri OIDC : la route TLS par laquelle se connecter.
        "adresse_connexion": acces.origine_http(runtime_config.effective("oidc_redirect_uri")),
        # Simple lien vers le wiki (le menu Wiki en a besoin pour TOUS les rôles ; la config, elle, reste
        # réservée aux admins). Jamais montré à un anonyme quand l'authentification est active.
        "wiki_url": _lien_wiki() if (user is not None or not oidc_service.auth_active()) else None,
        "utilisateur": None if user is None else {
            "id": str(user.id), "identifiant": user.identifiant, "nom": user.nom, "email": user.email,
            "role": user.role},
    }
    if not etat["auth_active"]:
        # Pas une suspension (celle-ci garde `auth_active` vrai) : l'authentification est ÉTEINTE, l'API est
        # ouverte à quiconque joint le serveur. L'interface l'affiche en bandeau rouge.
        etat["alerte"] = acces.ALERTE_AUTH_ETEINTE
    if etat["auth_active"]:
        # Accès de secours en cours (commande sur le LXC) : l'interface l'affiche en bandeau.
        try:
            fin = await acces.suspension_jusqua(db)
        except Exception:  # noqa: BLE001 — `me` n'échoue jamais ; le contrôle d'accès, lui, échoue fermé
            fin = None
        if fin is not None:
            etat["suspension_jusqua"] = fin.isoformat()
    return etat


# ─── Clés d'accès (passkeys) : connexion directe, et « Mes clés » de chacun ───
# La logique (défis, vérification, règles) est dans services/cles_acces.py ; ici : IP, cookies, réponses.

CORPS_CLE_MAX = 64 * 1024   # routes SANS session : un anonyme n'envoie pas un corps de 500 Mo


async def _corps_borne(request: Request) -> dict:
    """Corps JSON (objet) d'au plus 64 Ko ; illisible = vide, donc refusé plus loin."""
    lu = bytearray()
    async for morceau in request.stream():
        lu.extend(morceau)
        if len(lu) > CORPS_CLE_MAX:
            raise TropVolumineux("Demande trop volumineuse.")
    try:
        corps = json.loads(lu or b"{}")
    except (ValueError, RecursionError):
        return {}
    return corps if isinstance(corps, dict) else {}


def _reponse_options(request: Request, options: dict, secret_nav: str) -> JSONResponse:
    rep = JSONResponse({"publicKey": options})
    # Jamais porté par une navigation inter-sites (contrairement au SSO) : `strict` suffit.
    rep.set_cookie(cles_acces.COOKIE_NAVIGATEUR, secret_nav, max_age=int(cles_acces.DEFI_TTL.total_seconds()),
                   httponly=True, samesite="strict", path="/api/auth", secure=_https(request))
    return _no_store(rep)


def _fin_defi(request: Request, rep):
    """Le cookie du défi n'a servi qu'une fois : effacé quelle que soit l'issue."""
    rep.delete_cookie(cles_acces.COOKIE_NAVIGATEUR, path="/api/auth", httponly=True, samesite="strict",
                      secure=_https(request))
    return _no_store(rep)


async def session_personnelle(request: Request, db: AsyncSession = Depends(get_db)) -> tuple[SessionAuth, Utilisateur]:
    """
    La session de la PERSONNE (lue en base) : le middleware laisse tout passer quand l'authentification est
    éteinte ou suspendue, une clé d'accès exige de savoir à qui elle est.
    """
    courante = await session_valide(request, db)
    if courante is None or courante[1].role not in (acces.ADMIN, acces.UTILISATEUR):
        raise HTTPException(401, "Authentification requise")
    return courante


@router.post("/auth/cle/options")
async def options_connexion_cle(request: Request, db: AsyncSession = Depends(get_db)) -> JSONResponse:
    """Démarre une connexion par clé d'accès : le défi (en base) et le cookie qui le lie à ce navigateur."""
    retour = (await _corps_borne(request)).get("retour")
    options, secret = await cles_acces.demarrer_connexion(
        db, ip_source(request), retour if isinstance(retour, str) else "/")
    return _reponse_options(request, options, secret)


@router.post("/auth/cle/connexion")
async def connexion_cle(request: Request, db: AsyncSession = Depends(get_db)) -> JSONResponse:
    """Vérifie la réponse de la clé, ouvre la session et dit où revenir (chemin validé comme celui du SSO)."""
    try:
        corps = await _corps_borne(request)
        jeton, retour = await cles_acces.terminer_connexion(
            db, corps.get("credential"), request.cookies.get(cles_acces.COOKIE_NAVIGATEUR, ""))
    except ErreurMetier as e:
        return _fin_defi(request, JSONResponse({"detail": e.detail}, status_code=e.statut))
    return _fin_defi(request, _poser_session(request, JSONResponse({"retour": oidc_service.retour_sur(retour)}), jeton))


class CleNomIn(BaseModel):
    nom: str = Field(min_length=1, max_length=cles_acces.NOM_MAX)


class CleIn(CleNomIn):
    credential: dict


@router.get("/auth/cles")
async def lister_cles(response: Response, courante=Depends(session_personnelle),
                      db: AsyncSession = Depends(get_db)) -> dict:
    """MES clés d'accès, et si cette session peut en ajouter une (ouverte par le SSO il y a peu)."""
    _no_store(response)
    sess, user = courante
    return {"cles": [cles_acces.fiche(c) for c in await cles_acces.lister(db, user.id)],
            "maximum": cles_acces.MAX_CLES, "ajout_possible": cles_acces.session_sso_recente(sess)}


@router.post("/auth/cles/options")
async def options_inscription_cle(request: Request, courante=Depends(session_personnelle),
                                  db: AsyncSession = Depends(get_db)) -> JSONResponse:
    """Démarre l'ajout d'une clé (session SSO de moins de 15 min exigée)."""
    options, secret = await cles_acces.demarrer_inscription(db, *courante, ip_source(request))
    return _reponse_options(request, options, secret)


@router.post("/auth/cles", status_code=201)
async def ajouter_cle(corps: CleIn, request: Request, courante=Depends(session_personnelle),
                      db: AsyncSession = Depends(get_db)) -> JSONResponse:
    """Vérifie la clé créée par l'appareil et l'enregistre."""
    try:
        cle = await cles_acces.terminer_inscription(
            db, *courante, corps.credential, corps.nom, request.cookies.get(cles_acces.COOKIE_NAVIGATEUR, ""))
    except ErreurMetier as e:
        return _fin_defi(request, JSONResponse({"detail": e.detail}, status_code=e.statut))
    return _fin_defi(request, JSONResponse(cles_acces.fiche(cle), status_code=201))


@router.patch("/auth/cles/{cle_id}")
async def renommer_cle(cle_id: UUID, corps: CleNomIn, response: Response, courante=Depends(session_personnelle),
                       db: AsyncSession = Depends(get_db)) -> dict:
    """Renomme une de MES clés."""
    _no_store(response)
    return cles_acces.fiche(await cles_acces.renommer(db, courante[1], cle_id, corps.nom))


@router.delete("/auth/cles/{cle_id}")
async def retirer_cle(cle_id: UUID, response: Response, courante=Depends(session_personnelle),
                      db: AsyncSession = Depends(get_db)) -> dict:
    """Retire une de MES clés (possible aussi depuis une session ouverte par une clé)."""
    _no_store(response)
    await cles_acces.retirer(db, courante[1], cle_id)
    return {"retiree": True}


# ─── Gestion des personnes (Paramètres › Utilisateurs, admins) ────────────────
# Pas de création de compte : les comptes viennent du SSO. Ici : voir, couper les sessions, bloquer.

def _nom_affiche(user: Utilisateur) -> str:
    return user.identifiant or user.nom or "inconnu"


def _requete_admins():
    """TOUS les admins, verrouillés dans un ordre stable (id) : deux blocages simultanés se sérialisent
    au lieu de s'interbloquer, et aucun ne peut passer sous le dernier admin actif. (FOR UPDATE : PostgreSQL.)"""
    return (select(Utilisateur.id, Utilisateur.bloque).where(Utilisateur.role == acces.ADMIN)
            .order_by(Utilisateur.id).with_for_update())


async def _autres_admins_actifs(db: AsyncSession, exclu: UUID) -> int:
    """Admins non bloqués autres que `exclu` (tous les admins sont verrouillés pendant le compte)."""
    lignes = (await db.execute(_requete_admins())).all()
    return sum(1 for ident, bloque in lignes if ident != exclu and not bloque)


async def _fiche(db: AsyncSession, utilisateur_id: UUID) -> Utilisateur:
    user = (await db.execute(select(Utilisateur).where(Utilisateur.id == utilisateur_id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(404, "Utilisateur introuvable")
    return user


async def _revoquer_jetons_de(db: AsyncSession, utilisateur_id: UUID, par: str) -> int:
    res = await db.execute(update(JetonApi).where(JetonApi.createur_id == utilisateur_id, JetonApi.revoque.is_(None))
                           .values(revoque=oidc_service.maintenant(), revoque_par=par)
                           .execution_options(synchronize_session=False))
    return max(res.rowcount or 0, 0)


async def _couper_sessions(db: AsyncSession, utilisateur_id: UUID) -> int:
    res = await db.execute(delete(SessionAuth).where(SessionAuth.utilisateur_id == utilisateur_id)
                           .execution_options(synchronize_session=False))
    # L'invalidation du cache de session se fait par l'APPELANT, APRÈS le commit : avant, une requête
    # concurrente du même process relirait la session encore valide en base et la remettrait en cache.
    return max(res.rowcount or 0, 0)


@router.get("/auth/utilisateurs")
async def lister_utilisateurs(response: Response, _: Utilisateur = Depends(admin_identifie),
                              db: AsyncSession = Depends(get_db)) -> dict:
    """Personnes connues (fiches créées à la première connexion) + nombre de sessions ouvertes."""
    _no_store(response)
    now = oidc_service.maintenant()
    ouvertes = dict((await db.execute(
        select(SessionAuth.utilisateur_id, func.count()).where(
            SessionAuth.expire_max > now,
            SessionAuth.derniere_activite > now - timedelta(seconds=oidc_service.inactivite_s()))
        .group_by(SessionAuth.utilisateur_id))).all())
    fiches = (await db.execute(select(Utilisateur).order_by(Utilisateur.role, Utilisateur.identifiant))).scalars().all()
    return {"utilisateurs": [{
        "id": str(u.id), "identifiant": u.identifiant, "nom": u.nom, "email": u.email, "role": u.role,
        "groupes": u.groupes or [], "bloque": bool(u.bloque),
        "premiere_connexion": u.premiere_connexion.isoformat() if u.premiere_connexion else None,
        "derniere_connexion": u.derniere_connexion.isoformat() if u.derniere_connexion else None,
        "sessions": ouvertes.get(u.id, 0),
    } for u in fiches]}


@router.post("/auth/utilisateurs/{utilisateur_id}/deconnecter")
async def deconnecter_utilisateur(utilisateur_id: UUID, response: Response,
                                  acteur: Utilisateur = Depends(admin_identifie),
                                  db: AsyncSession = Depends(get_db)) -> dict:
    """« Déconnecter partout » : supprime toutes les sessions de la personne (journalisé)."""
    _no_store(response)
    cible = await _fiche(db, utilisateur_id)
    n = await _couper_sessions(db, cible.id)
    await db.commit()
    acces.invalider_utilisateur(cible.id)   # après le commit (voir `_couper_sessions`)
    log.warning("Sessions coupées par un administrateur", acteur=_nom_affiche(acteur), cible=_nom_affiche(cible), sessions=n)
    await audit.emit("auth_deconnexion_forcee", "info", acteur=_nom_affiche(acteur), cible=_nom_affiche(cible),
                     message=f"Sessions de {_nom_affiche(cible)} coupées ({n})", detail={"sessions": n})
    return {"sessions_supprimees": n}


class BlocageIn(BaseModel):
    bloque: bool


@router.post("/auth/utilisateurs/{utilisateur_id}/bloquer")
async def bloquer_utilisateur(utilisateur_id: UUID, corps: BlocageIn, response: Response,
                              acteur: Utilisateur = Depends(admin_identifie),
                              db: AsyncSession = Depends(get_db)) -> dict:
    """Bloque / débloque dans Matothèque (refus même si le SSO accepte). Bloquer coupe les sessions."""
    _no_store(response)
    cible = await _fiche(db, utilisateur_id)
    qui = _nom_affiche(acteur)   # lu AVANT un éventuel rollback (qui expire les fiches)
    try:
        if corps.bloque:
            if cible.id == acteur.id:
                raise HTTPException(409, "Vous ne pouvez pas vous bloquer vous-même.")
            if cible.role == acces.ADMIN and not cible.bloque and await _autres_admins_actifs(db, cible.id) == 0:
                raise HTTPException(409, "Impossible de bloquer le dernier administrateur actif.")
        cible.bloque = corps.bloque
        n = await _couper_sessions(db, cible.id) if corps.bloque else 0
        # Bloquer confine VRAIMENT : les jetons d'automates qu'elle a créés tombent aussi (définitif).
        nj = await _revoquer_jetons_de(db, cible.id, qui) if corps.bloque else 0
        await db.commit()
        acces.invalider_utilisateur(cible.id)   # après le commit (voir `_couper_sessions`)
    except DBAPIError:
        # Interblocage ou conflit de sérialisation avec une autre demande simultanée : rien n'est appliqué.
        await db.rollback()
        log.warning("Blocage : conflit de concurrence", acteur=qui)
        raise HTTPException(409, "Une autre modification est en cours, réessayez dans un instant.")
    action = "auth_blocage" if corps.bloque else "auth_deblocage"
    log.warning("Blocage modifié par un administrateur", acteur=_nom_affiche(acteur), cible=_nom_affiche(cible),
                bloque=corps.bloque)
    await audit.emit(action, "info", acteur=_nom_affiche(acteur), cible=_nom_affiche(cible),
                     message=f"{_nom_affiche(cible)} {'bloqué' if corps.bloque else 'débloqué'} dans Matothèque",
                     detail={"bloque": corps.bloque, "sessions": n, "jetons_revoques": nj})
    return {"bloque": corps.bloque, "sessions_supprimees": n, "jetons_revoques": nj}


# ─── Jetons d'automates (Paramètres › Utilisateurs, admins) — étape 4 ─────────
# Créés par un admin IDENTIFIÉ (le journal dit qui), montrés une seule fois, révoqués pour de bon.
# Un jeton ne peut pas appeler ces routes, ni la passerelle wiki (plafond dans services/acces.py) :
# il ne fabrique aucun autre jeton. Bloquer son créateur le révoque.

class JetonIn(BaseModel):
    nom: str = Field(min_length=1, max_length=100)
    role: Literal["admin", "utilisateur"] = "utilisateur"
    # `agent` = jeton de poste (agent du rangement) : /api/agent/* seulement, rôle ignoré.
    portee: Literal["lecture", "ecriture", "agent"] = "lecture"
    # Obligatoire et borné : un jeton oublié finit par s'éteindre de lui-même.
    expire_jours: int = Field(default=365, ge=1, le=730)


def _fiche_jeton(j: JetonApi) -> dict:
    """Ce qu'on montre d'un jeton : JAMAIS l'empreinte (ni, évidemment, le jeton)."""
    def iso(dt):
        return _utc(dt).isoformat() if dt else None
    now = oidc_service.maintenant()
    return {"id": str(j.id), "nom": j.nom, "role": j.role, "portee": j.portee, "createur": j.createur,
            "cree": iso(j.cree), "derniere_utilisation": iso(j.derniere_utilisation), "expire": iso(j.expire),
            "revoque": iso(j.revoque), "revoque_par": j.revoque_par, "actif": jetons_api.valide(j, now)}


@router.get("/auth/jetons")
async def lister_jetons(response: Response, _: Utilisateur = Depends(admin_identifie),
                        db: AsyncSession = Depends(get_db)) -> dict:
    """Jetons d'automates, actifs d'abord."""
    _no_store(response)
    jetons = (await db.execute(select(JetonApi).order_by(JetonApi.revoque.is_not(None), JetonApi.nom))).scalars().all()
    return {"jetons": [_fiche_jeton(j) for j in jetons]}


@router.post("/auth/jetons", status_code=201)
async def creer_jeton(corps: JetonIn, response: Response, acteur: Utilisateur = Depends(admin_identifie),
                      db: AsyncSession = Depends(get_db)) -> dict:
    """Crée un jeton et le rend EN CLAIR — la seule fois : seule son empreinte est conservée."""
    _no_store(response)
    nom = corps.nom.strip()
    if not nom:
        raise HTTPException(422, "Nom vide")
    if corps.portee == jetons_api.PORTEE_AGENT:
        corps.role = "utilisateur"     # un jeton de poste ne porte jamais le rôle admin
    clair = jetons_api.nouveau_jeton()
    now = oidc_service.maintenant()
    j = JetonApi(nom=nom, empreinte=jetons_api.empreinte(clair), role=corps.role, portee=corps.portee,
                 createur=_nom_affiche(acteur), createur_id=acteur.id, cree=now,
                 expire=now + timedelta(days=corps.expire_jours))
    db.add(j)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, f"Un jeton nommé « {nom} » existe déjà.")
    log.warning("Jeton d'automate créé", acteur=_nom_affiche(acteur), jeton=nom, role=corps.role, portee=corps.portee)
    await audit.emit("auth_jeton_cree", "info", acteur=_nom_affiche(acteur), cible=f"jeton:{nom}",
                     message=f"Jeton d'automate « {nom} » créé ({corps.role}, {corps.portee})",
                     detail={"role": corps.role, "portee": corps.portee, "expire_jours": corps.expire_jours})
    return {**_fiche_jeton(j), "jeton": clair}


@router.post("/auth/jetons/{jeton_id}/revoquer")
async def revoquer_jeton(jeton_id: UUID, response: Response, acteur: Utilisateur = Depends(admin_identifie),
                         db: AsyncSession = Depends(get_db)) -> dict:
    """Révocation DÉFINITIVE (refusé dès la requête suivante, sur les deux process). Idempotente."""
    _no_store(response)
    j = (await db.execute(select(JetonApi).where(JetonApi.id == jeton_id))).scalar_one_or_none()
    if j is None:
        raise HTTPException(404, "Jeton introuvable")
    if j.revoque is None:
        j.revoque, j.revoque_par = oidc_service.maintenant(), _nom_affiche(acteur)
        await db.commit()
        log.warning("Jeton d'automate révoqué", acteur=_nom_affiche(acteur), jeton=j.nom)
        await audit.emit("auth_jeton_revoque", "info", acteur=_nom_affiche(acteur), cible=f"jeton:{j.nom}",
                         message=f"Jeton d'automate « {j.nom} » révoqué")
    return _fiche_jeton(j)
