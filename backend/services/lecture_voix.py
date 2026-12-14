"""
Lire une réponse de l'IA à voix haute, par Home Assistant — 14/12/2026
======================================================================
Un clic fait dire un texte par un assistant vocal (`assist_satellite.*`) ou une enceinte
(`media_player.*` + une voix `tts.*`). Rien ne part seul.

**La voix peut sortir de la maison.** Piper tourne chez soi ; les voix de Google, de Microsoft ou de
Nabu Casa envoient le texte sur Internet. Home Assistant ne dit pas lesquelles : on ne tient pour
locales que celles qu'on reconnaît, ou que la personne a déclarées telles. Toute autre lecture exige
une confirmation, vérifiée ICI et pas seulement à l'écran.

`texte_a_lire()` et `voix_reconnue_locale()` sont PURES.
"""
from __future__ import annotations

import re

import httpx

from logger import get_logger
from services import rappels_vocaux
from services.rappels_vocaux import ErreurHA

log = get_logger(__name__)

LONGUEUR_MAX = 3000          # ≈ 3 min 30 de parole
BRUT_MAX = 30_000            # Markdown examiné : le reste ne serait pas lu, et borne le temps de nettoyage
ANNONCE = "assist_satellite/announce"
SUITE = " La suite est à l'écran."
MOTIF_CIBLE = r"^(assist_satellite|media_player)\.[a-z0-9_]+$"
MOTIF_TTS = r"^tts\.[a-z0-9_]+$"
_LOCALES = re.compile(r"^tts\.(.*_)?(piper|kokoro|coqui|marytts|picotts|espeak)(_.*)?$")

_EMOJI = re.compile("[\U0001F000-\U0001FAFF←-⇿⌀-➿⬀-⯿️‍]")


def voix_reconnue_locale(tts: str | None) -> bool:
    return bool(tts and _LOCALES.match(tts))


def texte_a_lire(markdown: str) -> str:
    """Markdown → phrases à dire : ni dièses, ni astérisques, ni adresses épelées ; tableaux et code signalés."""
    # Quantificateurs BORNÉS : sans fermeture (« <!-- » ou « [ » répétés), chaque ouverture relirait tout le reste.
    brut = markdown or ""
    t = brut[:BRUT_MAX].replace("\r\n", "\n")
    t = re.sub(r"```.*?(```|\Z)", "\nUn extrait de code est à l'écran.\n", t, flags=re.S)
    t = re.sub(r"<!--.{0,1000}?-->|</?[a-zA-Z][^<>]{0,500}>", " ", t, flags=re.S)
    t = re.sub(r"!\[[^\[\]]{0,300}\]\([^()]{0,1000}\)", " ", t)
    t = re.sub(r"\[([^\[\]]{1,300})\]\([^()]{0,1000}\)", r"\1", t)
    t = re.sub(r"https?://\S+", "adresse à l'écran", t)
    t = re.sub(r"\[\d{1,3}(?:, ?\d{1,3}){0,20}\]", "", t)                      # renvois [1], [2, 3]
    t = _EMOJI.sub(" ", t)

    lignes: list[str] = []
    dans_tableau = False
    for brute in t.split("\n"):
        ligne = brute.strip()
        if ligne.startswith("|"):
            if not dans_tableau:
                lignes.append("Un tableau est à l'écran.")
            dans_tableau = True
            continue
        dans_tableau = False
        if re.fullmatch(r"[-*_=\s]{3,}", ligne):                      # filet horizontal
            continue
        element = re.match(r"^(#{1,6}\s+|>\s*|[-*+•]\s+)+", ligne)
        if element:
            ligne = ligne[element.end():]
        ligne = re.sub(r"^\[[ xX]\]\s*", "", ligne)
        ligne = re.sub(r"(\*\*|__|~~|`)", "", ligne)
        ligne = re.sub(r"(?<![\w*])[*_](?=\S)|(?<=\S)[*_](?![\w*])", "", ligne)
        ligne = re.sub(r"\s+", " ", ligne).strip()
        if not re.search(r"\w", ligne):
            continue
        # Une pause entre titres, puces et paragraphes : la voix enchaînerait sinon.
        lignes.append(ligne if ligne[-1] in ".!?:;,…" else ligne + ".")
    texte = " ".join(lignes)
    if len(texte) <= LONGUEUR_MAX:
        return texte + SUITE if texte and len(brut) > BRUT_MAX else texte
    coupe = texte[:LONGUEUR_MAX]
    fin = max(coupe.rfind(s) for s in (". ", "! ", "? "))
    return (coupe[:fin + 1] if fin > LONGUEUR_MAX // 2 else coupe.rsplit(" ", 1)[0] + "…") + SUITE


def phrases_de_document(texte: str) -> str:
    """
    Texte extrait d'un PDF → lignes à dire. Un PDF coupe ses phrases au bord de la page : sans recoller, la voix
    marquerait une pause à chaque ligne. On recolle quand la ligne suivante continue en minuscule, et les mots coupés.
    """
    sortie: list[str] = []
    for brute in (texte or "")[:BRUT_MAX + 1].replace("\r\n", "\n").split("\n"):
        ligne = re.sub(r"\s+", " ", brute).strip()
        precedente = sortie[-1] if sortie else ""
        if ligne and precedente and ligne[0].islower() and precedente[-1] not in ".!?:;":
            coupe = len(precedente) > 1 and precedente[-1] in "-\u00ad" and precedente[-2].isalpha()
            sortie[-1] = precedente[:-1] + ligne if coupe else f"{precedente} {ligne}"
        else:
            sortie.append(ligne)
    return "\n".join(sortie)


async def appareils() -> dict:
    """Assistants vocaux, enceintes et voix que Home Assistant connaît."""
    e = await rappels_vocaux.entites()
    return {"assistants": e["satellites"], "enceintes": e["lecteurs"],
            "voix": [{**v, "locale": voix_reconnue_locale(v["entity_id"])} for v in e["voix"]]}


async def _service(chemin: str, corps: dict) -> None:
    try:
        async with rappels_vocaux._client() as c:
            # Une enceinte attend que la voix soit fabriquée : plus long qu'une annonce d'essai.
            attente = httpx.Timeout(10.0 if chemin == ANNONCE else 60.0, connect=5.0)
            rappels_vocaux._controler(await c.post(f"/api/services/{chemin}", json=corps, timeout=attente))
    except httpx.ReadTimeout as e:
        if chemin != ANNONCE:
            raise ErreurHA("Home Assistant n'a pas confirmé la lecture : l'appareil est-il allumé ?") from e
        # Home Assistant ne répond qu'à la FIN de l'annonce d'un assistant vocal : la demande est reçue,
        # la lecture est en cours (il la mène à terme même si nous raccrochons).
        log.info("Lecture en cours, Home Assistant répondra à la fin", service=chemin)
    except httpx.HTTPError as e:
        raise ErreurHA(f"Home Assistant injoignable ({type(e).__name__}).") from e


async def lire(cible: str, tts: str | None, texte: str) -> None:
    if cible.startswith("assist_satellite."):
        await _service(ANNONCE, {"entity_id": cible, "message": texte})
    else:
        await _service("tts/speak", {"entity_id": tts, "media_player_entity_id": cible, "message": texte,
                                     "cache": False})


async def arreter(cible: str) -> None:
    """Enceintes seulement : Home Assistant n'offre pas d'arrêt pour l'annonce d'un assistant vocal."""
    if not cible.startswith("media_player."):
        raise ErreurHA("La lecture sur un assistant vocal ne s'arrête pas d'ici.")
    await _service("media_player/media_stop", {"entity_id": cible})
