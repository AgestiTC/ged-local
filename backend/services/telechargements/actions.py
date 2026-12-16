"""
SeedMover — actions depuis Matothèque (étape 4 du plan lycostorrent + SeedMover).

Chaque action est un appel à l'API de SeedMover, exactement ce que son écran ferait ; les réponses sont remises
sous la forme de Matothèque. L'essai à blanc et « lancer maintenant » font lister la seedbox par SeedMover :
c'est une sortie sur Internet, confirmée à l'écran (D3) — d'où aussi leur délai d'attente plus long.
"""
from __future__ import annotations

from typing import Any

from services.telechargements.client import ClientSeedMover, ErreurSeedMover

DELAI_SEEDBOX_S = 120.0
ESSAI_MAX = 50


def _entier(x: Any) -> int:
    try:
        return max(0, int(x or 0))
    except (TypeError, ValueError):
        return 0


async def mettre_en_pause(sm: ClientSeedMover, en_pause: bool) -> dict:
    r = await sm.appeler("POST", "/api/transfer/pause", json={"paused": en_pause})
    return {"en_pause": bool(r.get("paused")) if isinstance(r, dict) else en_pause}


async def annuler(sm: ClientSeedMover, transfert: int) -> dict:
    r = await sm.appeler("POST", f"/api/transfer/{transfert}/cancel")
    return {"id": transfert, "statut": str(r.get("status") or "cancelled") if isinstance(r, dict) else "cancelled"}


async def activer_regle(sm: ClientSeedMover, regle: int, active: bool) -> dict:
    r = await sm.appeler("PUT", f"/api/auto-download/rules/{regle}", json={"enabled": active})
    return {"id": regle, "active": bool(r.get("enabled")) if isinstance(r, dict) else active}


async def essai_a_blanc(sm: ClientSeedMover, regle: int) -> dict:
    r = await sm.appeler("POST", f"/api/auto-download/rules/{regle}/dry-run", lecture_s=DELAI_SEEDBOX_S)
    if not isinstance(r, dict):
        raise ErreurSeedMover("Réponse de SeedMover inattendue.")
    elements = [e for e in (r.get("matches") or []) if isinstance(e, dict)][:ESSAI_MAX]
    return {
        "erreur": str(r["error"])[:300] if r.get("error") else None,
        "elements": [{
            "nom": str(e.get("name") or "?")[:300],
            "taille": _entier(e.get("size")),
            "destination": str(e.get("dst_path") or "")[:500],
            "rangement_par_defaut": bool((e.get("placement") or {}).get("is_fallback")),
        } for e in elements],
    }


async def lancer(sm: ClientSeedMover, regle: int) -> dict:
    r = await sm.appeler("POST", f"/api/auto-download/rules/{regle}/run-now", lecture_s=DELAI_SEEDBOX_S)
    if not isinstance(r, dict):
        raise ErreurSeedMover("Réponse de SeedMover inattendue.")
    erreurs = r.get("errors") or []
    return {
        "trouves": _entier(r.get("matched")),
        "ajoutes": _entier(r.get("enqueued")),
        "deja_vus": _entier(r.get("skipped_seen")),
        "deja_presents": _entier(r.get("skipped_exists")),
        "erreurs": [str(x)[:300] for x in erreurs][:20] if isinstance(erreurs, list) else [],
    }
