"""
Lire l'écriture manuscrite et proposer des corrections — IA LOCALE seulement.

Tesseract ne sait pas lire le manuscrit : c'est le modèle de vision (usage `transcription_manuscrit`, à
défaut celui de l'usage « vision ») qui transcrit, page par page, en Markdown, avec `[?]` là où il ne
lit pas. Il se trompe : d'où la vue côte à côte et la correction.
"""

from __future__ import annotations

import base64
import re

from logger import get_logger
from services import classement_echecs, prompts, runtime_config
from services.carte_occupee import ATTENTE_PREMIER_MOT_S
from services.ollama_service import OllamaService, avec_usage

log = get_logger(__name__)

CLE_LECTURE = "remarkable.transcription"
CLE_CORRECTION = "remarkable.correction"
TEXTE_MAX = 12_000
TAILLE_MAX_SECOND = 12_000_000_000   # octets : au-delà, un modèle pris d'office déborde des 16 Go de la carte
_VIDE = re.compile(r"[(\[]?\s*(?:page\s+vide|aucun\s+texte)\s*[)\]]?\.?", re.IGNORECASE)


class LectureImpossible(RuntimeError):
    """L'IA n'a rien rendu d'utilisable : cause lisible."""


def nettoyer(brut: str) -> str:
    """Retire ce que le modèle ajoute autour du texte (bloc de code, « (page vide) ») et ses boucles."""
    t = (brut or "").replace("\x00", "").strip()
    m = re.fullmatch(r"```[a-zA-Z]*\s*\n(.*?)\n?```", t, re.DOTALL)
    t = (m[1] if m else t).strip()
    if _VIDE.fullmatch(t):
        return ""
    lignes, repetitions = [], 0
    for ligne in t.split("\n"):
        repetitions = repetitions + 1 if lignes and ligne.strip() and ligne.strip() == lignes[-1].strip() else 0
        if repetitions < 3:   # un modèle de vision qui s'emballe répète la même ligne sans fin
            lignes.append(ligne.rstrip())
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lignes)).strip()


async def _lire(png: bytes, modele: str) -> str:
    image = base64.b64encode(png).decode()
    return nettoyer(await OllamaService().generate(prompts.texte(CLE_LECTURE), model=modele, images=[image], num_predict=2500,
                                                   options={"temperature": 0}, rejouer_apres_attente=False))


@avec_usage("vision")
async def lire_page(png: bytes) -> tuple[str, str]:
    """(transcription, modèle). `EchecPassager` si l'IA est occupée (à reprendre plus tard)."""
    candidats = await runtime_config.model_candidates("transcription_manuscrit")
    derniere: Exception | None = None
    for modele in candidats[:3]:
        try:
            return await _lire(png, modele), modele
        except Exception as e:  # noqa: BLE001 — conduite selon la nature de l'échec
            if classement_echecs.classer_echec(e) == classement_echecs.PASSAGER:
                raise classement_echecs.EchecPassager(classement_echecs.decrire_echec(e), "la lecture du manuscrit") from e
            log.warning("Manuscrit : modèle suivant", modele=modele, erreur=str(e))
            derniere = e
    raise LectureImpossible("Aucun modèle de vision local ne peut lire cette page (Paramètres › Services & modèles IA)"
                            + (f" : {classement_echecs.decrire_echec(derniere)}" if derniere else "."))


async def second_lecteur(premier: str) -> str | None:
    """Un AUTRE modèle local qui voit les images, pour contrôler `premier` : celui de l'usage `relecture_manuscrit`,
    à défaut celui des rapports, à défaut le plus gros installé qui tient sur la carte. None s'il n'y en a pas."""
    from services.ollama_service import est_geco
    try:
        installes = sorted(await OllamaService().list_models_detailed(), key=lambda m: -(m.get("size") or 0))
        noms = [m["name"] for m in installes if m.get("name")]
        choisis = [runtime_config.usage_model("relecture_manuscrit"), runtime_config.model_for("rapport")]
        candidats = [m for m in choisis if m in noms] + [m["name"] for m in installes if 0 < (m.get("size") or 0) <= TAILLE_MAX_SECOND]
        for modele in dict.fromkeys(m for m in candidats if m != premier and not est_geco(m)):
            if await OllamaService().voit_les_images(modele):
                return modele
    except Exception as e:  # noqa: BLE001 — Ollama absent : on redemandera
        if classement_echecs.classer_echec(e) == classement_echecs.PASSAGER:
            raise classement_echecs.EchecPassager(classement_echecs.decrire_echec(e), "le contrôle du manuscrit") from e
        raise
    return None


@avec_usage("vision")
async def relire_page(png: bytes, modele: str) -> str:
    """Seconde lecture, par `modele` et lui seul. `EchecPassager` si l'IA est occupée."""
    try:
        return await _lire(png, modele)
    except Exception as e:  # noqa: BLE001
        if classement_echecs.classer_echec(e) == classement_echecs.PASSAGER:
            raise classement_echecs.EchecPassager(classement_echecs.decrire_echec(e), "le contrôle du manuscrit") from e
        raise


def _mots(texte: str) -> list[str]:
    return re.findall(r"\w+", texte.casefold())


def correction_credible(avant: str, apres: str) -> bool:
    """Une correction garde l'essentiel des mots : sinon l'IA a résumé, répondu ou inventé."""
    a, b = _mots(avant), _mots(apres)
    if not a or not b or not 0.6 <= len(b) / len(a) <= 1.6:
        return False
    import difflib
    return difflib.SequenceMatcher(None, " ".join(a), " ".join(b), autojunk=False).ratio() >= 0.6


@avec_usage("analyse")
async def proposer_correction(texte: str) -> tuple[str, str]:
    """(texte proposé, modèle). Rien n'est enregistré : l'utilisateur accepte ou refuse chaque différence."""
    if not texte.strip():
        raise LectureImpossible("Cette page n'a pas de texte à corriger.")
    if len(texte) > TEXTE_MAX:
        raise LectureImpossible("Cette page est trop longue pour une correction d'un seul tenant.")
    modele = runtime_config.usage_model("correction_note") or runtime_config.model_for("rapport")
    from services.ollama_service import est_geco
    if est_geco(modele):
        modele = runtime_config.effective("default_model")   # une note personnelle reste locale
    brut = await OllamaService().generate(prompts.rendre_cadre(CLE_CORRECTION, texte=prompts.encadrer_donnee(texte, "note")),
                                          model=modele, num_predict=4000, options={"temperature": 0},
                                          rejouer_apres_attente=False, attente_max=ATTENTE_PREMIER_MOT_S)
    propose = nettoyer(brut).replace("<<<FIN_DONNEE>>>", "").strip()
    if not correction_credible(texte, propose):
        raise LectureImpossible("L'IA a réécrit la note au lieu de la corriger : proposition écartée.")
    return propose, modele
