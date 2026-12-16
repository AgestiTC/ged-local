"""
SeedMover — lecture de l'état pour l'écran Téléchargements (étape 3 du plan lycostorrent + SeedMover).

Quatre appels dans la même session (file, historique, règles, connexions), remis sous une forme propre à
Matothèque. Seuls les champs utiles passent : rien de `extra` des connexions (hôtes, comptes) n'est relayé.
"""
from __future__ import annotations

from typing import Any

from services.telechargements.client import ClientSeedMover, ErreurSeedMover

HISTORIQUE_MAX = 50


def _liste(x: Any, cle: str | None = None) -> list[dict]:
    if cle is not None:
        x = x.get(cle) if isinstance(x, dict) else None
    if not isinstance(x, list):
        raise ErreurSeedMover("Réponse de SeedMover inattendue.")
    return [e for e in x if isinstance(e, dict)]


def _entier(x: Any) -> int:
    try:
        return max(0, int(x or 0))
    except (TypeError, ValueError):
        return 0


def _texte(x: Any, n: int = 500) -> str | None:
    return str(x)[:n] if x not in (None, "") else None


def _transfert(t: dict, noms: dict[str, str]) -> dict:
    return {
        "id": _entier(t.get("id")),
        "nom": _texte(t.get("name"), 300) or "?",
        "statut": _texte(t.get("status"), 20) or "?",
        "source": noms.get(str(t.get("src_conn")), _texte(t.get("src_conn"), 100)),
        "destination": noms.get(str(t.get("dst_conn")), _texte(t.get("dst_conn"), 100)),
        "chemin_destination": _texte(t.get("dst_path")),
        "octets_faits": _entier(t.get("bytes_done")),
        "octets_total": _entier(t.get("bytes_total")),
        "mis_en_file": _texte(t.get("enqueued_at"), 40),
        "debut": _texte(t.get("started_at"), 40),
        "fin": _texte(t.get("finished_at"), 40),
        "erreur": _texte(t.get("error")),
    }


def _regle(r: dict, noms: dict[str, str]) -> dict:
    sous = _texte(r.get("source_subfolder"), 300)
    source = noms.get(str(r.get("source_conn")), _texte(r.get("source_conn"), 100))
    return {
        "id": _entier(r.get("id")),
        "nom": _texte(r.get("name"), 200) or "?",
        "active": bool(r.get("enabled")),
        "source": f"{source} › {sous}" if sous else source,
        "filtre": _texte(r.get("name_regex"), 300),
        "destination": f"{noms.get(str(r.get('dest_conn')), _texte(r.get('dest_conn'), 100))} › "
                       f"{_texte(r.get('dest_root'), 300) or '/'}",
        "si_existe": _texte(r.get("on_existing"), 20),
        "deja_vus": _entier(r.get("seen_count")),
        # Les valeurs brutes, pour modifier la règle.
        "source_conn": _texte(r.get("source_conn"), 100),
        "sous_dossier": _texte(r.get("source_subfolder"), 300),
        "dest_conn": _texte(r.get("dest_conn"), 100),
        "dest_root": _texte(r.get("dest_root"), 300),
        "strategie": _texte(r.get("strategy"), 50),
    }


async def etat(sm: ClientSeedMover) -> dict:
    connexions = _liste(await sm.appeler("GET", "/api/connections"))
    noms = {str(c.get("id")): _texte(c.get("name"), 100) or str(c.get("id")) for c in connexions}
    file = await sm.appeler("GET", "/api/queue")
    historique = await sm.appeler("GET", "/api/history", params={"limit": HISTORIQUE_MAX})
    regles = _liste(await sm.appeler("GET", "/api/auto-download/rules"))
    return {
        "en_pause": bool(file.get("paused")) if isinstance(file, dict) else False,
        "file": [_transfert(t, noms) for t in _liste(file, "transfers")],
        "historique": [_transfert(t, noms) for t in _liste(historique, "transfers")],
        "regles": [_regle(r, noms) for r in regles],
        "connexions": [{"id": _texte(c.get("id"), 100), "nom": noms[str(c.get("id"))],
                        "type": _texte(c.get("kind"), 30), "lecture_seule": bool(c.get("readonly"))}
                       for c in connexions],
    }
