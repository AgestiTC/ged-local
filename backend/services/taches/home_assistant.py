"""
Reprise d'une liste de tâches Home Assistant — plan mails/agenda, D6b (27/11/2026)
==================================================================================
Décision D-5 : les tâches vivent dans le Synology (CalDAV) et Home Assistant s'y branche par son
intégration CalDAV. La liste qui existait déjà dans HA (liste de courses `todo.shopping_list`…)
est REPRISE UNE FOIS : Matothèque la LIT (service `todo.get_items`) et recrée ses éléments dans
une liste du Synology. La liste HA n'est jamais modifiée : on la retire à la main, une fois la
nouvelle branchée.

Home Assistant est sur le réseau local, réglé dans Paramètres (`ha_url`, `ha_token` chiffré) —
les mêmes réglages que la diffusion sur les enceintes (`services/maison_service.py`).
Les fonctions `analyser_*` et `normaliser` sont PURES.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, timezone

import httpx

from services import maison_service

# Transport HTTP de remplacement (tests : faux Home Assistant). None = réseau réel.
TRANSPORT: httpx.AsyncBaseTransport | None = None
_TIMEOUT = httpx.Timeout(15.0, connect=5.0)
ELEMENTS_MAX = 500


class ErreurHA(Exception):
    """Échec lisible (français)."""


def normaliser(titre: str) -> str:
    """Clé de comparaison d'un titre : sans accents, casse ni espaces superflus (« Lait » = « lait  »)."""
    t = unicodedata.normalize("NFKD", titre or "")
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t).strip().casefold()


def analyser_etats(etats: list) -> list[dict]:
    """Les entités `todo.*` de `/api/states` : [{entity_id, nom, a_faire}] (état = nombre à faire)."""
    sortie = []
    for e in etats or []:
        eid = str(e.get("entity_id") or "")
        if not eid.startswith("todo."):
            continue
        try:
            a_faire = int(e.get("state"))
        except (TypeError, ValueError):
            a_faire = None          # « unavailable » : la liste existe mais ne répond pas
        sortie.append({"entity_id": eid, "nom": (e.get("attributes") or {}).get("friendly_name") or eid,
                       "a_faire": a_faire})
    return sorted(sortie, key=lambda x: x["nom"].lower())


def _echeance(v) -> date | datetime | None:
    if not v:
        return None
    s = str(v).strip()
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
            return date.fromisoformat(s)
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)
    except ValueError:
        return None


def analyser_elements(reponse: dict, entity_id: str) -> list[dict]:
    """Réponse de `todo.get_items` → [{titre, fait, echeance, description}]. Accepte la forme
    enveloppée (`service_response`, HA ≥ 2024.8) comme la forme nue."""
    corps = reponse.get("service_response", reponse) if isinstance(reponse, dict) else {}
    elements = ((corps or {}).get(entity_id) or {}).get("items") or []
    sortie = []
    for it in elements[:ELEMENTS_MAX]:
        titre = str(it.get("summary") or "").strip()
        if not titre:
            continue
        sortie.append({"titre": titre[:300], "fait": it.get("status") == "completed",
                       "echeance": _echeance(it.get("due")),
                       "description": (str(it.get("description")).strip()[:5000] or None)
                       if it.get("description") else None})
    return sortie


def _client() -> httpx.AsyncClient:
    if not maison_service.configure():
        raise ErreurHA("Home Assistant n'est pas configuré : renseignez son adresse et un jeton dans "
                       "Paramètres › Maison — diffusion.")
    return httpx.AsyncClient(base_url=maison_service._base(), headers=maison_service._entetes(),
                             timeout=_TIMEOUT, transport=TRANSPORT)


def _verifier(rep: httpx.Response) -> None:
    if rep.status_code == 401:
        raise ErreurHA("Home Assistant refuse le jeton (401).")
    if rep.status_code >= 300:
        raise ErreurHA(f"Home Assistant répond HTTP {rep.status_code}.")


async def listes() -> list[dict]:
    """Les listes de tâches (entités `todo.*`) connues de Home Assistant."""
    try:
        async with _client() as c:
            rep = await c.get("/api/states")
            _verifier(rep)
            return analyser_etats(rep.json())
    except httpx.HTTPError as e:
        raise ErreurHA(f"Home Assistant injoignable : {type(e).__name__}") from e


async def elements(entity_id: str) -> list[dict]:
    """Les éléments d'une liste HA (à faire ET faits), en LECTURE : la liste n'est pas modifiée."""
    if not re.fullmatch(r"todo\.[a-z0-9_]+", entity_id):
        raise ErreurHA("Liste Home Assistant invalide.")
    try:
        async with _client() as c:
            rep = await c.post("/api/services/todo/get_items?return_response",
                               json={"entity_id": entity_id, "status": ["needs_action", "completed"]})
            _verifier(rep)
            return analyser_elements(rep.json(), entity_id)
    except httpx.HTTPError as e:
        raise ErreurHA(f"Home Assistant injoignable : {type(e).__name__}") from e
