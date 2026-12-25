"""
Connexion OAuth2 des boîtes Microsoft 365 / Exchange / Outlook.com (étape 13 bis, 25/11/2026)
============================================================================================
Microsoft refuse le mot de passe en IMAP/SMTP : il faut un jeton OAuth2 (XOAUTH2). L'application
Matothèque est déclarée UNE fois dans Entra par l'administrateur (réglages `ms_oauth_*`) ; CHAQUE
utilisateur — administrateur ou non — connecte ensuite SA boîte : il se connecte chez Microsoft,
accepte l'accès, revient ; seul le jeton de rafraîchissement est gardé, CHIFFRÉ, sur SA boîte.

Le paramètre `state` est signé (Fernet) et porte l'utilisateur et une échéance : un retour qui ne
vient pas de la session qui l'a demandé est refusé. Fonctions `url_*`, `state_*` PURES.
"""
from __future__ import annotations

import base64
import json
import time
from urllib.parse import urlencode

import httpx

from services import crypto
from utils.erreurs import motif

LOGIN = "https://login.microsoftonline.com"
SCOPES = ("offline_access openid email "
          "https://outlook.office.com/IMAP.AccessAsUser.All https://outlook.office.com/SMTP.Send")
STATE_DUREE_S = 600
IMAP = ("outlook.office365.com", 993, "ssl")
SMTP = ("smtp.office365.com", 587, "starttls")


class ErreurOAuth(Exception):
    """Échec lisible, prêt à afficher."""


def reglages() -> dict:
    from services.runtime_config import effective
    redirect = (effective("ms_oauth_redirect_uri") or "").strip()
    if not redirect:
        # Même adresse publique que la connexion SSO : https://<domaine>/api/auth/callback
        sso = (effective("oidc_redirect_uri") or "").strip()
        if sso.endswith("/api/auth/callback"):
            redirect = sso[: -len("/api/auth/callback")] + "/api/mail/oauth/microsoft/callback"
    return {"client_id": (effective("ms_oauth_client_id") or "").strip(),
            "tenant": (effective("ms_oauth_tenant") or "organizations").strip() or "organizations",
            "secret": effective("ms_oauth_client_secret") or "", "redirect": redirect}


def configure(r: dict) -> bool:
    return bool(r["client_id"] and r["secret"] and r["redirect"].startswith("https://"))


def state_emettre(utilisateur_id: str, maintenant: float | None = None, malgre_doublon: bool = False) -> str:
    """`malgre_doublon` : la personne a confirmé vouloir connecter une boîte qu'une autre a déjà connectée."""
    charge = {"u": utilisateur_id, "exp": int((maintenant or time.time()) + STATE_DUREE_S)}
    if malgre_doublon:
        charge["d"] = 1
    return crypto.encrypt(json.dumps(charge))


def state_verifier(state: str, utilisateur_id: str, maintenant: float | None = None) -> bool:
    """Lève si le `state` n'est pas celui de cette session ; rend le drapeau « malgré le doublon »."""
    try:
        charge = json.loads(crypto.decrypt(state) or "{}")
    except (ValueError, crypto.CleChangee):   # state altéré ou émis avec une autre clé : illisible
        charge = {}
    if not charge:
        raise ErreurOAuth("Retour de Microsoft invalide (paramètre « state » illisible).")
    if charge.get("u") != utilisateur_id:
        raise ErreurOAuth("Ce retour de Microsoft ne correspond pas à votre session : recommencez la connexion.")
    if int(charge.get("exp", 0)) < (maintenant or time.time()):
        raise ErreurOAuth("Connexion Microsoft expirée (plus de 10 minutes) : recommencez.")
    return bool(charge.get("d"))


def url_autorisation(r: dict, state: str) -> str:
    return f"{LOGIN}/{r['tenant']}/oauth2/v2.0/authorize?" + urlencode({
        "client_id": r["client_id"], "response_type": "code", "redirect_uri": r["redirect"],
        "response_mode": "query", "scope": SCOPES, "state": state, "prompt": "select_account"})


def _adresse_du_jeton(id_token: str) -> str | None:
    try:
        charge = id_token.split(".")[1]
        charge += "=" * (-len(charge) % 4)
        claims = json.loads(base64.urlsafe_b64decode(charge))
    except (IndexError, ValueError):
        return None
    return claims.get("email") or claims.get("preferred_username")


async def _jeton(r: dict, donnees: dict, transport=None) -> dict:
    try:
        async with httpx.AsyncClient(timeout=20.0, transport=transport) as c:
            rep = await c.post(f"{LOGIN}/{r['tenant']}/oauth2/v2.0/token",
                               data={"client_id": r["client_id"], "client_secret": r["secret"],
                                     "scope": SCOPES, **donnees})
    except httpx.HTTPError as e:
        raise ErreurOAuth(f"Microsoft injoignable : {motif(e)}") from e
    try:
        corps = rep.json()
    except ValueError:
        corps = {}
    if rep.status_code != 200:
        detail = (corps.get("error_description") or "").splitlines()[0] if corps.get("error_description") else f"HTTP {rep.status_code}"
        raise ErreurOAuth(f"Microsoft a refusé : {detail}")
    return corps


async def echanger_code(r: dict, code: str, transport=None) -> dict:
    """{access_token, refresh_token, adresse} à partir du code de retour."""
    corps = await _jeton(r, {"grant_type": "authorization_code", "code": code, "redirect_uri": r["redirect"]}, transport)
    adresse = _adresse_du_jeton(corps.get("id_token", ""))
    if not corps.get("refresh_token") or not adresse:
        raise ErreurOAuth("Microsoft n'a pas renvoyé l'adresse ou le jeton de rafraîchissement (permission offline_access ?).")
    return {"access_token": corps["access_token"], "refresh_token": corps["refresh_token"], "adresse": adresse}


async def rafraichir(r: dict, refresh_token: str, transport=None) -> dict:
    """Nouveau jeton d'accès (et jeton de rafraîchissement, que Microsoft fait tourner)."""
    corps = await _jeton(r, {"grant_type": "refresh_token", "refresh_token": refresh_token}, transport)
    return {"access_token": corps["access_token"], "refresh_token": corps.get("refresh_token") or refresh_token}
