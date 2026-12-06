"""
Router Sécurité — /api/securite
===============================
Réception des rapports de violation de la CSP (directive `report-uri` de frontend/security-csp.conf,
toujours en mode Report-Only : passer en bloquant est une décision humaine, après lecture de ces rapports).

La route est SANS authentification : le navigateur envoie le rapport hors session, et ne rejoue pas les
cookies d'une façon qu'on puisse exiger. Elle est donc durcie :
  - elle ne fait que JOURNALISER (aucune écriture en base, rien n'est renvoyé) ;
  - corps limité à 8 Ko, types `application/csp-report` et `application/reports+json` seulement ;
  - seuls cinq champs sont conservés (jamais d'en-têtes, de cookie ni d'extrait de script) ;
  - plus de 60 rapports JOURNALISÉS par minute et par processus (chaque rapport d'un lot compte) : 204 SANS journaliser.
"""

from __future__ import annotations

import json
import time
import unicodedata
from urllib.parse import urlsplit, urlunsplit

from fastapi import APIRouter, HTTPException, Request, Response

from logger import get_logger

log = get_logger(__name__)
router = APIRouter()

CORPS_MAX = 8 * 1024
TYPES_ACCEPTES = ("application/csp-report", "application/reports+json")
LIMITE_PAR_MINUTE = 60
BLOCKED_MAX = 200

# Limiteur de débit EN MÉMOIRE, par processus (uvicorn --workers 2 : deux compteurs, donc au plus 120
# rapports/min au total). C'est un simple frein anti-bruit, PAS un état métier : rien ne dépend de sa
# valeur, et le perdre au redémarrage est sans conséquence — d'où l'exception à la règle « état en base ».
_fenetre = {"debut": 0.0, "compte": 0}


def _autorise(maintenant: float | None = None) -> bool:
    """Vrai si ce rapport tient dans la limite de la minute en cours."""
    t = time.monotonic() if maintenant is None else maintenant
    if t - _fenetre["debut"] >= 60:
        _fenetre["debut"], _fenetre["compte"] = t, 0
    _fenetre["compte"] += 1
    return _fenetre["compte"] <= LIMITE_PAR_MINUTE


def _nettoyer(valeur: object) -> str:
    """Sans caractère de contrôle (catégorie Unicode C* : retours à la ligne, ESC, NUL…, plus U+2028/2029) : pas d'injection dans le journal."""
    return "".join(c for c in str(valeur or "") if unicodedata.category(c)[0] != "C" and c not in "  ")


def _chemin(url: object) -> str:
    """Chemin d'une URL, sans requête ni fragment (ils peuvent porter un jeton)."""
    try:
        return _nettoyer(urlsplit(_nettoyer(url)).path)[:BLOCKED_MAX]
    except ValueError:
        return ""


# Valeurs « blocked-uri » qui ne sont pas des URL : gardées telles quelles.
_SANS_SCHEMA = {"", "inline", "eval", "data", "blob", "self", "wasm-eval", "trusted-types-policy"}


def _uri_bloquee(valeur: object) -> str:
    """URI bloquée sans requête ni fragment ; `data:…` réduit à `data`, `blob:…` à `blob` (contenu inutile et volumineux)."""
    v = _nettoyer(valeur)
    if v.lower() in _SANS_SCHEMA:
        return v.lower()
    if v.lower().startswith(("data:", "blob:")):
        return v.split(":", 1)[0].lower()
    try:
        u = urlsplit(v)
        return urlunsplit((u.scheme, u.netloc, u.path, "", ""))[:BLOCKED_MAX]
    except ValueError:
        return ""


def _texte(valeur: object, maxi: int) -> str:
    return _nettoyer(valeur)[:maxi]


def _entier(valeur: object) -> int | None:
    return valeur if isinstance(valeur, int) and not isinstance(valeur, bool) else None


def _extraire(rapport: object) -> dict | None:
    """Les cinq champs conservés d'un rapport, au format ancien (`csp-report`) ou Reporting API (`body`)."""
    if not isinstance(rapport, dict):
        return None
    if "csp-report" in rapport:                                  # application/csp-report
        r = rapport["csp-report"]
        if not isinstance(r, dict):
            return None
        return {"document_uri": _chemin(r.get("document-uri")),
                "violated_directive": _texte(r.get("violated-directive"), 100),
                "blocked_uri": _uri_bloquee(r.get("blocked-uri")),
                "source_file": _chemin(r.get("source-file")),
                "line_number": _entier(r.get("line-number"))}
    corps = rapport.get("body")                                  # application/reports+json
    if rapport.get("type") == "csp-violation" and isinstance(corps, dict):
        return {"document_uri": _chemin(corps.get("documentURL")),
                "violated_directive": _texte(corps.get("effectiveDirective") or corps.get("violatedDirective"), 100),
                "blocked_uri": _uri_bloquee(corps.get("blockedURL")),
                "source_file": _chemin(corps.get("sourceFile")),
                "line_number": _entier(corps.get("lineNumber"))}
    return None


async def _corps_limite(request: Request) -> bytes:
    """Lit le corps en s'arrêtant au-delà de 8 Ko (un Content-Length mensonger ne contourne pas la limite)."""
    declare = request.headers.get("content-length")
    if declare and declare.isdigit() and int(declare) > CORPS_MAX:
        raise HTTPException(status_code=413, detail="Rapport trop volumineux.")
    lu = bytearray()
    async for morceau in request.stream():
        lu.extend(morceau)
        if len(lu) > CORPS_MAX:
            raise HTTPException(status_code=413, detail="Rapport trop volumineux.")
    return bytes(lu)


@router.post("/securite/csp-rapport", status_code=204, include_in_schema=False)
async def csp_rapport(request: Request) -> Response:
    """Reçoit un rapport de violation CSP du navigateur et le journalise (niveau warning, 5 champs)."""
    type_mime = (request.headers.get("content-type") or "").split(";")[0].strip().lower()
    if type_mime not in TYPES_ACCEPTES:
        raise HTTPException(status_code=415, detail="Type de contenu non accepté.")
    corps = await _corps_limite(request)
    if not _autorise():          # AVANT le parsing : un flot de corps piégés ne coûte pas de CPU au-delà de la limite
        return Response(status_code=204)
    try:
        donnees = json.loads(corps or b"null")
    except (ValueError, RecursionError):      # JSON illisible ou imbriqué à l'excès (« [[[[… » de 8 Ko)
        raise HTTPException(status_code=400, detail="Rapport illisible.")
    rapports = (donnees if isinstance(donnees, list) else [donnees])[:20]
    journalises = 0
    for rapport in rapports:
        champs = _extraire(rapport)
        if not champs:
            continue
        # Le 1er rapport est couvert par le compte de la requête ; chaque suivant compte à son tour.
        if journalises and not _autorise():
            break
        journalises += 1
        log.warning("csp_violation", **champs)
    return Response(status_code=204)
