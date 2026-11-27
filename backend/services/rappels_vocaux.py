"""
Rappels vocaux de rendez-vous par Home Assistant — plan mails/agenda, D7 (27/11/2026)
=====================================================================================
Matothèque ne déclenche AUCUN rappel et ne connaît la position de personne (décision D-6). Elle :

1. liste ce que Home Assistant connaît (agendas `calendar.*`, personnes `person.*`, assistants
   vocaux `assist_satellite.*`, enceintes `media_player.*`, moteurs de voix `tts.*`) pour qu'on
   CHOISISSE au lieu de taper un identifiant ;
2. joue une ANNONCE D'ESSAI sur demande (un clic, jamais en fond) ;
3. GÉNÈRE l'automatisation à coller dans HA : déclencheur « début d'un rendez-vous − N minutes »,
   condition « la personne est à la maison », plage silencieuse, journées entières ignorées.
   C'est HA qui l'exécute, avec SA connaissance de la présence (appli compagnon du téléphone).

HA est sur le réseau local, réglé dans Paramètres (`ha_url`, `ha_token` chiffré, partagés avec la
diffusion sur les enceintes). `automatisation()` et `analyser_entites()` sont PURES.
"""
from __future__ import annotations

import json
import re

import httpx

from services import maison_service

# Transport HTTP de remplacement (tests : faux Home Assistant). None = réseau réel.
TRANSPORT: httpx.AsyncBaseTransport | None = None
_TIMEOUT = httpx.Timeout(15.0, connect=5.0)

DOMAINES = {"calendar": "calendriers", "person": "personnes", "assist_satellite": "satellites",
            "media_player": "lecteurs", "tts": "voix"}
MOTIF_ENTITE = re.compile(r"^[a-z_]+\.[a-z0-9_]+$")
MOTIF_HEURE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
MESSAGE_ESSAI = "Ceci est un essai des rappels de rendez-vous de Matothèque."


class ErreurHA(Exception):
    """Échec lisible (français), prêt à afficher."""


def analyser_entites(etats: list) -> dict:
    """`/api/states` → {calendriers, personnes, satellites, lecteurs, voix} : [{entity_id, nom, etat}]."""
    sortie: dict[str, list] = {v: [] for v in DOMAINES.values()}
    for e in etats or []:
        eid = str(e.get("entity_id") or "")
        domaine = eid.split(".", 1)[0]
        if domaine in DOMAINES and MOTIF_ENTITE.match(eid):
            sortie[DOMAINES[domaine]].append({"entity_id": eid, "etat": e.get("state"),
                                              "nom": (e.get("attributes") or {}).get("friendly_name") or eid})
    for liste in sortie.values():
        liste.sort(key=lambda x: str(x["nom"]).lower())
    return sortie


def verifier(r: dict) -> list[str]:
    """Ce qui manque ou cloche dans des réglages ; [] = complets."""
    manques = []
    attendus = {"calendrier": "calendar.", "personne": "person.",
                "cible": "assist_satellite." if r.get("mode") != "tts" else "media_player."}
    if r.get("mode") == "tts":
        attendus["tts"] = "tts."
    libelles = {"calendrier": "l'agenda", "personne": "la personne", "cible": "où annoncer", "tts": "la voix"}
    for champ, prefixe in attendus.items():
        v = r.get(champ) or ""
        if not (v.startswith(prefixe) and MOTIF_ENTITE.match(v)):
            manques.append(libelles[champ])
    return manques


def _chaine(texte: str) -> str:
    """Chaîne YAML entre guillemets doubles (échappements JSON, compatibles YAML)."""
    return json.dumps(texte, ensure_ascii=False)


def _action(r: dict, message_yaml: list[str]) -> list[str]:
    if r.get("mode") == "tts":
        return ["  - service: tts.speak", "    target:", f"      entity_id: {r['tts']}", "    data:",
                f"      media_player_entity_id: {r['cible']}", *message_yaml]
    return ["  - service: assist_satellite.announce", "    target:", f"      entity_id: {r['cible']}", "    data:",
            *message_yaml]


def automatisation(r: dict, nom: str = "") -> str:
    """
    L'automatisation Home Assistant (YAML, à coller dans « Modifier en YAML » d'une nouvelle
    automatisation). Syntaxe historique `trigger/platform`, `service:` : acceptée par toutes les
    versions de HA qui ont le déclencheur calendrier. Lève ValueError si les réglages sont incomplets.
    """
    manques = verifier(r)
    if manques:
        raise ValueError("Réglages incomplets : " + ", ".join(manques) + ".")
    delai = max(0, min(240, int(r.get("delai_minutes") or 0)))
    debut, fin = r.get("silence_debut") or "", r.get("silence_fin") or ""
    for h in (debut, fin):
        if not MOTIF_HEURE.match(h):
            raise ValueError(f"Heure invalide : {h!r} (HH:MM attendu).")
    quand = f"Dans {delai} minutes" if delai else "Maintenant"
    message = ["      message: >-",
               f"        {quand} : {{{{ trigger.calendar_event.summary }}}}, à",
               "        {{ as_timestamp(trigger.calendar_event.start) | timestamp_custom('%H:%M') }}"
               "{% if trigger.calendar_event.location %}, {{ trigger.calendar_event.location }}{% endif %}."]
    titre = "Matothèque — rappel de rendez-vous" + (f" ({nom})" if nom else "")
    lignes = [
        f"alias: {_chaine(titre)}",
        "description: " + _chaine(
            f"Généré par Matothèque. Annonce chaque rendez-vous de {r['calendrier']} {delai} min avant, "
            f"seulement si {r['personne']} est à la maison"
            + (f", jamais entre {debut} et {fin}." if debut != fin else ".")),
        "mode: queued",
        "trigger:",
        "  - platform: calendar",
        "    event: start",
        f"    entity_id: {r['calendrier']}",
        f'    offset: "-{delai // 60}:{delai % 60:02d}:00"',
        "condition:",
        "  - condition: state",
        f"    entity_id: {r['personne']}",
        "    state: home",
        "  - condition: template",
        '    value_template: "{{ not trigger.calendar_event.all_day }}"',
    ]
    if debut != fin:
        # Fenêtre AUTORISÉE = de la fin du silence à son début (HA gère le passage de minuit).
        lignes += ["  - condition: time", f'    after: "{fin}:00"', f'    before: "{debut}:00"']
    lignes += ["action:", *_action(r, message)]
    return "\n".join(lignes) + "\n"


# ─── Réseau ───────────────────────────────────────────────────────────────────────────

def _client() -> httpx.AsyncClient:
    if not maison_service.configure():
        raise ErreurHA("Home Assistant n'est pas relié à Matothèque : un administrateur renseigne son adresse "
                       "et un jeton dans Paramètres › Maison — diffusion.")
    return httpx.AsyncClient(base_url=maison_service._base(), headers=maison_service._entetes(),
                             timeout=_TIMEOUT, transport=TRANSPORT)


def _controler(rep: httpx.Response) -> None:
    if rep.status_code == 401:
        raise ErreurHA("Home Assistant refuse le jeton (401).")
    if rep.status_code == 400:
        raise ErreurHA("Home Assistant refuse l'annonce (entité inconnue, ou service absent de cette version ?).")
    if rep.status_code >= 300:
        raise ErreurHA(f"Home Assistant répond HTTP {rep.status_code}.")


async def entites() -> dict:
    try:
        async with _client() as c:
            rep = await c.get("/api/states")
            _controler(rep)
            return analyser_entites(rep.json())
    except httpx.HTTPError as e:
        raise ErreurHA(f"Home Assistant injoignable ({type(e).__name__}).") from e


async def annoncer(r: dict, message: str = MESSAGE_ESSAI) -> None:
    """Fait dire `message` par HA, comme le ferait l'automatisation. Acte explicite (un clic)."""
    manques = [m for m in verifier(r) if m not in ("l'agenda", "la personne")]
    if manques:
        raise ErreurHA("Choisissez d'abord " + " et ".join(manques) + ".")
    if r.get("mode") == "tts":
        chemin, corps = "/api/services/tts/speak", {"entity_id": r["tts"], "media_player_entity_id": r["cible"],
                                                    "message": message}
    else:
        chemin, corps = "/api/services/assist_satellite/announce", {"entity_id": r["cible"], "message": message}
    try:
        async with _client() as c:
            _controler(await c.post(chemin, json=corps))
    except httpx.HTTPError as e:
        raise ErreurHA(f"Home Assistant injoignable ({type(e).__name__}).") from e
