"""
Parler à SeedMover sur le réseau local (plan docs/plan-integration-lycostorrent-seedmover.md, étape 2)
=====================================================================================================
SeedMover n'a pas encore de jeton d'API pour un programme. Deux modes :

- **jeton** (quand SeedMover en aura un) : en-tête `Authorization: Bearer …`, rien d'autre ;
- **compte** (aujourd'hui) : Matothèque se connecte comme un navigateur — formulaire `/login` avec le jeton
  CSRF lu dans la page, cookie de session, puis jeton CSRF de la session (balise `<meta name="csrf-token">`)
  envoyé en `X-CSRF-Token` sur toute écriture. La session est RÉUTILISÉE (gardée en base par l'appelant) :
  SeedMover n'accepte que 5 connexions par minute. Un 401 provoque UNE reconnexion, puis l'erreur.

Garde-fous (comme PLAUD) : réseau local seulement, connexion sur l'IP vérifiée, aucune redirection suivie
vers un autre hôte, le secret ne sort que vers l'adresse saisie et n'apparaît dans aucun message.
"""
from __future__ import annotations

import re
from typing import Any

import httpx

from services.remarkable import tablette

TRANSPORT: httpx.AsyncBaseTransport | None = None   # les tests y mettent un faux SeedMover
_DELAI = httpx.Timeout(connect=5, read=30, write=10, pool=10)
_CSRF_FORMULAIRE = re.compile(r'name="csrf"\s+value="([^"]+)"')
_CSRF_META = re.compile(r'<meta\s+name="csrf-token"\s+content="([^"]+)"')
REPONSE_MAX = 8 * 1024 * 1024


class ErreurSeedMover(RuntimeError):
    """Cause lisible, à montrer telle quelle."""


class SeedMoverInjoignable(ErreurSeedMover):
    """SeedMover arrêté, LXC redémarré, ou réseau coupé."""


class IdentifiantsRefuses(ErreurSeedMover):
    """Compte, mot de passe ou jeton refusé."""


class TropDeConnexions(ErreurSeedMover):
    """SeedMover limite les connexions (5 par minute) : réessayer plus tard."""


def lire_url(url: str) -> str:
    """Forme canonique `http(s)://hôte[:port]`. Lève `ErreurSeedMover`."""
    try:
        u = httpx.URL((url or "").strip())
        ok = (u.scheme in ("http", "https") and bool(u.host) and not u.userinfo and u.path in ("", "/")
              and not u.query and not u.fragment)
    except httpx.InvalidURL:
        ok = False
    if not ok:
        raise ErreurSeedMover("Adresse illisible : attendu http://192.168.…:8780, sans rien après le port.")
    return str(u).rstrip("/")


def _port(u: httpx.URL) -> int:
    return u.port or (443 if u.scheme == "https" else 80)


async def verifier_adresse(url: str) -> str:
    """L'IP du réseau local à joindre. Lève `ErreurSeedMover` (adresse publique) ou `SeedMoverInjoignable`."""
    u = httpx.URL(url)
    try:
        return await tablette.adresse_locale(u.host, _port(u))
    except tablette.ErreurTablette as e:
        if isinstance(e.__cause__, OSError):
            raise SeedMoverInjoignable(str(e)) from e
        raise ErreurSeedMover("L'adresse de SeedMover doit être sur le réseau local (ex. http://192.168.…:8780).") from e


def _message_erreur(rep: httpx.Response) -> str | None:
    """Le message d'erreur que SeedMover joint à un refus (« {"ok": false, "error": …} »), s'il y en a un."""
    try:
        corps = rep.json()
    except ValueError:
        return None
    if isinstance(corps, dict) and isinstance(corps.get("error"), str) and corps["error"].strip():
        return f"SeedMover : {corps['error'].strip()[:300]}"
    return None


class ClientSeedMover:
    """`async with ClientSeedMover(url, mode="compte", compte=…, secret=…, session=…) as sm: await sm.version()`

    Après usage, `sm.session` est la session à garder (dict `{cookies, csrf}`) et `sm.session_changee` dit s'il
    faut la réenregistrer."""

    def __init__(self, url: str, *, mode: str, secret: str, compte: str | None = None,
                 session: dict | None = None) -> None:
        if mode not in ("compte", "jeton"):
            raise ErreurSeedMover("Mode de connexion inconnu.")
        self._url, self._mode = lire_url(url), mode
        self._secret, self._compte = (secret or "").strip(), (compte or "").strip()
        self._session = session if isinstance(session, dict) else None
        self.session_changee = False
        self._http: httpx.AsyncClient | None = None

    @property
    def session(self) -> dict | None:
        return self._session

    async def __aenter__(self) -> ClientSeedMover:
        if not self._secret or not self._secret.isascii() or not self._secret.isprintable():
            raise IdentifiantsRefuses("Secret de SeedMover absent ou illisible : ressaisis-le dans "
                                      "Paramètres › Intégrations › Téléchargements.")
        if self._mode == "compte" and not self._compte:
            raise IdentifiantsRefuses("Nom du compte SeedMover absent.")
        ip = await verifier_adresse(self._url)
        u = httpx.URL(self._url)
        # En http, on vise l'IP VÉRIFIÉE : le nom n'est pas résolu une seconde fois (comme PLAUD).
        base = str(u.copy_with(host=ip)) if u.scheme == "http" else self._url
        entetes = {"Accept": "application/json"}
        if self._mode == "jeton":
            entetes["Authorization"] = f"Bearer {self._secret}"
        self._http = httpx.AsyncClient(base_url=base, timeout=_DELAI, follow_redirects=False, trust_env=False,
                                       transport=TRANSPORT, headers=entetes)
        if self._mode == "compte" and self._session:
            for nom, valeur in (self._session.get("cookies") or {}).items():
                self._http.cookies.set(nom, valeur)
        return self

    async def __aexit__(self, *exc) -> None:
        if self._http is not None:
            await self._http.aclose()

    # ─── Connexion « comme un navigateur » ────────────────────────────────────────────────────────

    async def _envoyer(self, methode: str, chemin: str, **kw) -> httpx.Response:
        assert self._http is not None
        try:
            return await self._http.request(methode, chemin, **kw)
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, httpx.RemoteProtocolError) as e:
            raise SeedMoverInjoignable("SeedMover ne répond pas : est-il démarré ?") from e

    async def _csrf_de_la_session(self) -> str:
        """Le jeton CSRF de la session ouverte : dans la page d'accueil (une redirection interne au plus)."""
        rep = await self._envoyer("GET", "/", headers={"Accept": "text/html"})
        if rep.status_code in (301, 302, 303, 307, 308):
            cible = httpx.URL(rep.headers.get("location", "/"))
            if cible.host or not cible.path.startswith("/") or cible.path.startswith("/login"):
                raise IdentifiantsRefuses("SeedMover n'a pas ouvert la session.")
            rep = await self._envoyer("GET", cible.path, headers={"Accept": "text/html"})
        trouve = _CSRF_META.search(rep.text[:200_000]) if rep.status_code == 200 else None
        if not trouve:
            raise ErreurSeedMover("Jeton de sécurité introuvable dans la page de SeedMover.")
        return trouve.group(1)

    async def _connecter(self) -> None:
        assert self._http is not None
        self._http.cookies.clear()
        page = await self._envoyer("GET", "/login", headers={"Accept": "text/html"})
        trouve = _CSRF_FORMULAIRE.search(page.text[:200_000]) if page.status_code == 200 else None
        if not trouve:
            raise ErreurSeedMover(f"Page de connexion de SeedMover illisible (HTTP {page.status_code}).")
        rep = await self._envoyer("POST", "/login", headers={"Accept": "text/html"},
                                  data={"csrf": trouve.group(1), "username": self._compte, "password": self._secret})
        if rep.status_code == 429:
            raise TropDeConnexions("SeedMover limite les connexions : réessaie dans une minute.")
        if rep.status_code not in (302, 303):
            raise IdentifiantsRefuses("SeedMover refuse le compte ou le mot de passe.")
        csrf = await self._csrf_de_la_session()
        self._session = {"cookies": dict(self._http.cookies.items()), "csrf": csrf}
        self.session_changee = True

    # ─── Appels de l'API ─────────────────────────────────────────────────────────────────────────

    @staticmethod
    def _juger(rep: httpx.Response) -> Any:
        if rep.status_code in (401, 403):
            raise IdentifiantsRefuses("SeedMover refuse l'accès : vérifie le compte ou le jeton.")
        if rep.status_code == 429:
            raise TropDeConnexions("SeedMover demande de patienter (trop de requêtes).")
        if rep.status_code == 404:
            raise ErreurSeedMover("Introuvable dans SeedMover.")
        if not 200 <= rep.status_code < 300:
            raise ErreurSeedMover(_message_erreur(rep) or f"Réponse inattendue de SeedMover (HTTP {rep.status_code}).")
        if len(rep.content) > REPONSE_MAX:
            raise ErreurSeedMover("Réponse de SeedMover trop grande.")
        try:
            donnees = rep.json() if rep.content else None
        except ValueError as e:
            raise ErreurSeedMover("Réponse de SeedMover illisible (pas du JSON).") from e
        # L'API de SeedMover enveloppe ses réponses : {"ok": true, "data": …} ou {"ok": false, "error": …}.
        if isinstance(donnees, dict) and isinstance(donnees.get("ok"), bool) and ("data" in donnees or "error" in donnees):
            if not donnees["ok"]:
                raise ErreurSeedMover(f"SeedMover : {str(donnees.get('error') or 'refus')[:300]}")
            return donnees.get("data")
        return donnees

    async def appeler(self, methode: str, chemin: str, *, json: Any = None, params: dict | None = None,
                      lecture_s: float | None = None) -> Any:
        """Un appel à `/api/…`. Mode compte : ouvre la session s'il le faut, reconnecte UNE fois après un 401."""
        if not chemin.startswith("/api/"):
            raise ErreurSeedMover("Seule l'API de SeedMover est appelée.")
        essais = 2 if self._mode == "compte" else 1
        for essai in range(essais):
            if self._mode == "compte" and not self._session:
                await self._connecter()
            entetes = {}
            if self._mode == "compte" and methode.upper() != "GET":
                entetes["X-CSRF-Token"] = (self._session or {}).get("csrf", "")
            extra = {"timeout": httpx.Timeout(connect=5, read=lecture_s, write=10, pool=10)} if lecture_s else {}
            rep = await self._envoyer(methode, chemin, json=json, params=params, headers=entetes, **extra)
            if rep.status_code == 401 and self._mode == "compte" and essai + 1 < essais:
                self._session = None       # session expirée chez SeedMover : on la rouvre une fois
                continue
            return self._juger(rep)
        raise IdentifiantsRefuses("SeedMover refuse l'accès.")   # pragma: no cover — la boucle rend toujours

    async def version(self) -> str:
        donnees = await self.appeler("GET", "/api/version")
        return str((donnees or {}).get("version") or "?")
