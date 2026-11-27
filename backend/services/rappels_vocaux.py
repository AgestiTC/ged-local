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
# Capteurs qui peuvent réveiller le briefing du matin (D8) : mouvement, occupation, présence.
CLASSES_CAPTEUR = {"motion", "occupancy", "presence"}
MESSAGE_ESSAI = "Ceci est un essai des rappels de rendez-vous de Matothèque."


class ErreurHA(Exception):
    """Échec lisible (français), prêt à afficher."""


def analyser_entites(etats: list) -> dict:
    """`/api/states` → {calendriers, personnes, satellites, lecteurs, voix, capteurs} : [{entity_id, nom, etat}]."""
    sortie: dict[str, list] = {v: [] for v in DOMAINES.values()}
    sortie["capteurs"] = []
    for e in etats or []:
        eid = str(e.get("entity_id") or "")
        domaine = eid.split(".", 1)[0]
        attributs = e.get("attributes") or {}
        if not MOTIF_ENTITE.match(eid):
            continue
        ligne = {"entity_id": eid, "etat": e.get("state"), "nom": attributs.get("friendly_name") or eid}
        if domaine in DOMAINES:
            sortie[DOMAINES[domaine]].append(ligne)
        elif domaine == "binary_sensor" and attributs.get("device_class") in CLASSES_CAPTEUR:
            sortie["capteurs"].append(ligne)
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


def nom_technique(nom: str) -> str:
    """« Camille Dupont » → « camille_dupont » (nom de commande / de secret HA). PURE."""
    import unicodedata
    t = unicodedata.normalize("NFKD", nom or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", t).strip("_")[:30]


def automatisation_briefing(r: dict, *, base: str, nom: str = "", heure: str = "07:30",
                            capteur: str | None = None) -> dict:
    """
    Briefing du matin lu par Home Assistant (D8) — trois morceaux à coller : la ligne du jeton dans
    `secrets.yaml`, la commande REST dans `configuration.yaml`, l'automatisation. Déclencheur : le premier
    mouvement du matin (capteur, une fois par jour entre 6 h et 11 h) ou une heure fixe ; condition : la
    personne est à la maison (HA décide, comme D7). Réutilise la personne et le haut-parleur des rappels.
    """
    manques = [m for m in verifier(r) if m != "l'agenda"]
    if manques:
        raise ValueError("Choisissez d'abord, dans les rappels vocaux : " + ", ".join(manques) + ".")
    if not re.match(r"^https?://[^\s/]+$", base or ""):
        raise ValueError("Adresse de Matothèque invalide.")
    if not MOTIF_HEURE.match(heure or ""):
        raise ValueError(f"Heure invalide : {heure!r} (HH:MM attendu).")
    if capteur and not (capteur.startswith("binary_sensor.") and MOTIF_ENTITE.match(capteur)):
        raise ValueError("Capteur invalide (binary_sensor.* attendu).")
    suffixe = nom_technique(nom)
    commande = "matotheque_briefing" + (f"_{suffixe}" if suffixe else "")
    secrets = f'{commande}: "Bearer COLLEZ_ICI_LE_JETON"\n'
    configuration = "\n".join([
        "rest_command:", f"  {commande}:", f'    url: "{base}/api/briefing/voix"', "    method: GET",
        "    headers:", f"      Authorization: !secret {commande}", "    timeout: 20"]) + "\n"
    titre = "Matothèque — briefing du matin" + (f" ({nom})" if nom else "")
    lignes = [f"alias: {_chaine(titre)}",
              "description: " + _chaine(
                  "Généré par Matothèque. Lit le briefing du jour " +
                  (f"au premier passage devant {capteur} (entre 06:00 et 11:00)" if capteur else f"à {heure}") +
                  f", seulement si {r['personne']} est à la maison."),
              "mode: single", "trigger:"]
    if capteur:
        lignes += ["  - platform: state", f"    entity_id: {capteur}", '    to: "on"']
    else:
        lignes += ["  - platform: time", f'    at: "{heure}:00"']
    lignes += ["condition:", "  - condition: state", f"    entity_id: {r['personne']}", "    state: home"]
    if capteur:
        lignes += ["  - condition: time", '    after: "06:00:00"', '    before: "11:00:00"',
                   "  - condition: template",
                   "    value_template: >-",
                   "      {{ this.attributes.last_triggered is none or",
                   "         as_local(this.attributes.last_triggered).date() != now().date() }}"]
    lignes += ["action:", f"  - service: rest_command.{commande}", "    response_variable: briefing",
               "  - condition: template", "    value_template: \"{{ briefing['status'] == 200 }}\"",
               *_action(r, ["      message: \"{{ briefing['content']['texte'] }}\""])]
    return {"secrets": secrets, "configuration": configuration, "automatisation": "\n".join(lignes) + "\n",
            "commande": commande}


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
