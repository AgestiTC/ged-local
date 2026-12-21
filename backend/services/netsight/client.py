"""
Lire NetSight sur le réseau local — LECTURE SEULE (route `export-droits`, NetSight ≥ 0.4.217)
================================================================================================
Matothèque ne lit jamais DSM : NetSight est la seule source des comptes, groupes et ACL du NAS
(docs/plan-rangement-partages-droits.md, D1). Mêmes règles que le client OpenPlaud :
- **Réseau local seulement** : une adresse publique est refusée, aucune redirection n'est suivie — la clé ne
  part qu'à l'adresse saisie par l'administrateur.
- **La clé** ne sort que dans l'en-tête `X-NetSight-Lecture`, jamais dans un message ni dans un journal.
- **NetSight arrêté n'est pas une panne de Matothèque** : `NetsightInjoignable`.
- La réponse est plafonnée (`REPONSE_MAX`) : un relevé réel pèse quelques dizaines de kilo-octets.
"""

from __future__ import annotations

import json

import httpx

from services.remarkable import tablette

TRANSPORT: httpx.AsyncBaseTransport | None = None   # les tests y mettent un faux NetSight
ENTETE = "X-NetSight-Lecture"
REPONSE_MAX = 16 * 1024 * 1024
_DELAI = httpx.Timeout(connect=5, read=60, write=10, pool=10)
REGLAGE = "Paramètres › Intégrations › NetSight (MATO)"


class ErreurNetsight(RuntimeError):
    """Cause lisible, à montrer telle quelle."""


class NetsightInjoignable(ErreurNetsight):
    """NetSight arrêté, ou réseau coupé."""


class CleRefusee(ErreurNetsight):
    """Clé absente, fausse, révoquée, ou liée à un autre site."""


class SansCle(ErreurNetsight):
    """NetSight n'a aucune clé de lecture générée (ou une empreinte illisible) : la route y est fermée (503)."""


def lire_url(url: str) -> str:
    """Forme canonique `http(s)://hôte[:port]`. Lève `ErreurNetsight`."""
    try:
        u = httpx.URL(url.strip())
        ok = (u.scheme in ("http", "https") and bool(u.host) and not u.userinfo and u.path in ("", "/")
              and not u.query and not u.fragment)
    except httpx.InvalidURL:
        ok = False
    if not ok:
        raise ErreurNetsight("Adresse illisible : attendu http://192.168.…:8095, sans rien après le port.")
    return str(u).rstrip("/")


def _port(u: httpx.URL) -> int:
    return u.port or (443 if u.scheme == "https" else 80)


async def verifier_adresse(url: str) -> str:
    """L'IP du réseau local à joindre. Lève `ErreurNetsight` (adresse publique) ou `NetsightInjoignable` (nom inconnu)."""
    u = httpx.URL(url)
    try:
        return await tablette.adresse_locale(u.host, _port(u))
    except tablette.ErreurTablette as e:
        if isinstance(e.__cause__, OSError):
            raise NetsightInjoignable(str(e)) from e
        raise ErreurNetsight("L'adresse de NetSight doit être sur le réseau local (ex. http://192.168.…:8095).") from e


class ClientNetsight:
    """`async with ClientNetsight(url, cle) as n: corps = await n.export_droits(site_id)`"""

    def __init__(self, url: str, cle: str) -> None:
        self._url, self._cle = lire_url(url), cle.strip()
        self._http: httpx.AsyncClient | None = None

    async def __aenter__(self) -> ClientNetsight:
        if not self._cle or not self._cle.isascii() or not self._cle.isprintable():
            raise CleRefusee(f"Clé de lecture NetSight absente ou illisible : ressaisis-la dans {REGLAGE}.")
        ip = await verifier_adresse(self._url)
        u = httpx.URL(self._url)
        # En http, la connexion vise l'IP VÉRIFIÉE : le nom n'est pas résolu une seconde fois.
        base = str(u.copy_with(host=ip)) if u.scheme == "http" else self._url
        self._http = httpx.AsyncClient(
            base_url=base, timeout=_DELAI, follow_redirects=False, trust_env=False, transport=TRANSPORT,
            headers={ENTETE: self._cle, "Accept": "application/json"})
        return self

    async def __aexit__(self, *exc) -> None:
        if self._http is not None:
            await self._http.aclose()

    @staticmethod
    def _detail(corps: bytes) -> str | None:
        try:
            d = json.loads(corps)
            return d.get("detail") if isinstance(d, dict) and isinstance(d.get("detail"), str) else None
        except ValueError:
            return None

    async def export_droits(self, site_id: int) -> dict:
        """Le relevé du NAS du site : comptes, groupes, partages avec ACL de racine, diagnostic. Tel quel."""
        assert self._http is not None
        try:
            async with self._http.stream("GET", f"/api/sites/{int(site_id)}/nas/export-droits") as rep:
                morceaux, taille = [], 0
                async for bloc in rep.aiter_bytes():
                    taille += len(bloc)
                    if taille > REPONSE_MAX:
                        raise ErreurNetsight("Réponse de NetSight trop volumineuse (plus de 16 Mio) : relevé refusé.")
                    morceaux.append(bloc)
                corps = b"".join(morceaux)
                code = rep.status_code
        except httpx.HTTPError as e:
            raise NetsightInjoignable(f"NetSight injoignable à {self._url} : {type(e).__name__}.") from e
        if code == 403:
            raise CleRefusee("NetSight refuse la clé (absente, invalide, ou liée à un autre site) : régénère-la dans "
                             "NetSight › Paramètres › Intégrations › Lecture par Matothèque, pour ce site.")
        if code == 503:
            raise SansCle("NetSight n'a pas de clé de lecture pour Matothèque : "
                          + (self._detail(corps) or "à générer dans NetSight › Paramètres › Intégrations."))
        if code == 404:
            raise ErreurNetsight("NetSight ne connaît pas ce site (supprimé ou archivé).")
        if code == 429:
            raise ErreurNetsight("NetSight demande de patienter (trop de requêtes).")
        if code != 200:
            raise ErreurNetsight(f"Réponse inattendue de NetSight (HTTP {code}).")
        try:
            d = json.loads(corps)
        except ValueError as e:
            raise ErreurNetsight("NetSight a rendu autre chose que du JSON.") from e
        if not isinstance(d, dict):
            raise ErreurNetsight("NetSight a rendu un JSON d'une forme inattendue.")
        return d
