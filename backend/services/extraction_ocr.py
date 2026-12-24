"""
Extraction — OCR / vision de secours (étape 14 bis : découpé de `extraction.py`)
=============================================================================
Quand Tika ne rend aucun texte (image, PDF scanné), `ExtractionService` demande une transcription ou une
description au modèle vision d'Ollama. Mixin hérité par `ExtractionService` : `self.ollama` vient de lui.
"""

import asyncio
import re
from pathlib import Path

from logger import get_logger
from services import classement_echecs, prompts

log = get_logger(__name__)

# ─── OCR / vision de secours (Phase 2) ────────────────────────────────────────
# Quand Tika ne rend aucun texte (image, PDF scanné), on tente une transcription via un
# modèle vision Ollama (réglage « vision_model », qwen2.5vl:7b par défaut). Les PDF sont rastérisés page par page (pymupdf).
_IMAGE_EXTS = {"jpg", "jpeg", "png", "gif", "bmp", "webp", "tif", "tiff"}


_OCR_EXTS = _IMAGE_EXTS | {"pdf"}


_VISION_MAX_AVIS_VIDES = 2  # modèles interrogés au plus quand tout revient vide


_OCR_MAX_PAGES = 10  # plafond de pages OCR par PDF (coût vision élevé)


# Consigne UNIQUE de la vision : une seule demande par image ou par page (plan lots IA, étape 2).
# Avant : une passe « transcription » puis, si rien n'en sortait, une seconde passe « description »
# sur toutes les pages — un PDF de photos coûtait 20 appels à la carte partagée. Choix de la
# consigne :
#  - la transcription passe EN PREMIER, et la description n'est demandée que « s'il n'y a aucune
#    écriture » : une page de texte reste transcrite à l'identique (pas de commentaire parasite) ;
#  - on n'impose PLUS de répondre « (aucun texte) » : sur une photo, le modèle doit directement
#    décrire. S'il écrit quand même la sentinelle (seule, ou suivie d'une description), `_propre`
#    la retire ; seule une réponse sans rien d'autre est jugée vide ;
#  - la description est bornée (3 à 5 phrases, factuelle, rien d'inventé) pour rester exploitable
#    par l'enrichissement (catégorie / tags / résumé) sans noyer un vrai texte.
# Texte de la consigne : registre `services/prompts.py`, clé « vision ».
# Sentinelle que les anciennes consignes imposaient : le modèle la produit encore parfois.
_SENTINELLE_AUCUN_TEXTE = re.compile(r"[(\[]\s*aucun\s+texte\s*[)\]]", re.IGNORECASE)


def _rasteriser_pdf(chemin: str, max_pages: int, dpi: int = 150) -> list[bytes]:
    """Rend les premières pages d'un PDF en PNG (bytes). Bloquant → à appeler via to_thread."""
    import fitz  # pymupdf

    pages: list[bytes] = []
    with fitz.open(chemin) as pdf:
        for i, page in enumerate(pdf):
            if i >= max_pages:
                break
            pages.append(page.get_pixmap(dpi=dpi).tobytes("png"))
    return pages


class VisionMixin:
    """Lecture d'images par le modèle vision (usage « vision »)."""

    async def _ocr_fallback(self, file_path: Path, ext: str) -> str:
        """Usage « vision » déclaré à la passerelle pour tous les appels de l'OCR/description."""
        from services.ollama_service import usage_ia
        with usage_ia("vision"):
            return await self._ocr_fallback_sans_usage(file_path, ext)

    async def _ocr_fallback_sans_usage(self, file_path: Path, ext: str) -> str:
        """
        Texte de secours quand Tika ne rend rien : envoie l'image (ou chaque page rastérisée d'un
        PDF scanné) au modèle vision Ollama, en UNE demande par image/page — transcription du
        texte visible, sinon description (cf. clé « vision » de `services/prompts.py`). Robuste aux
        échecs (retourne "" si rien d'exploitable). Pages jointes par deux sauts de ligne.

        Un modèle ABSENT (404) ou une erreur définitive fait basculer sur le suivant (document entier
        rejoué) ; un incident PASSAGER (délai dépassé, 504…) lève `EchecPassager` sans appeler d'autre
        modèle (plan lots IA, étape 5). Un modèle qui
        répond VIDE sur toutes les pages fait essayer UN autre modèle, pas plus : sans cela, un
        modèle mal choisi (non-vision) laisserait tous les scans sans texte, en silence ; mais
        rejouer un document réellement vide sur chaque modèle installé chargerait autant de modèles
        sur la carte partagée pour un résultat qui ne viendra pas.
        """
        import base64

        from services import runtime_config

        ext = ext.lower()
        # Modèles vision à essayer : configuré pour l'usage « vision », puis fallback sur les
        # autres modèles vision INSTALLÉS (même famille). On garde le 1er qui répond sans erreur.
        candidats = await runtime_config.model_candidates("vision")
        if not candidats:
            # Dernier recours : le réglage « vision_model » (défaut de la configuration), jamais un nom écrit ici
            # (reste de l'étape 13 du plan Cohérence, soldé le 24/12/2026).
            candidats = [m for m in (runtime_config.usage_model("vision") or runtime_config.effective("vision_model"),) if m]

        def _propre(t: str) -> str:
            t = (t or "").strip()
            if not t:
                return ""
            # Retire la sentinelle « (aucun texte) » (le modèle la répète parfois, seule ou avant
            # une description). S'il ne reste rien de significatif → pas de contenu exploitable.
            # Seule la forme entre parenthèses est retirée du texte rendu : une phrase légitime
            # contenant « aucun texte » reste intacte, et la mise en page de la transcription aussi.
            net = _SENTINELLE_AUCUN_TEXTE.sub("", t).strip()
            lache = re.sub(r"[(\[]?\s*aucun\s+texte\s*[)\]]?", "", t, flags=re.IGNORECASE)
            if len(re.sub(r"\s+", " ", lache).strip()) < 3:
                return ""
            return net

        try:
            if ext in _IMAGE_EXTS:
                images = [base64.b64encode(await asyncio.to_thread(file_path.read_bytes)).decode()]
            elif ext == "pdf":
                pages = await asyncio.to_thread(_rasteriser_pdf, str(file_path), _OCR_MAX_PAGES)
                images = [base64.b64encode(png).decode() for png in pages][:_OCR_MAX_PAGES]
            else:
                return ""

            vides = 0
            for model in candidats:
                try:
                    log.info("Vision (une passe)", fichier=file_path.name, nb_pages=len(images), modele=model)
                    morceaux: list[str] = []
                    for b64 in images:
                        t = _propre(await self.ollama.generate(prompts.texte("vision"), model=model, images=[b64],
                                                               rejouer_apres_attente=False))
                        if t:
                            morceaux.append(t)
                    if morceaux:
                        return "\n\n".join(morceaux).strip()
                    # Tout est vide : un second avis, un seul (cf. docstring).
                    vides += 1
                    if vides >= _VISION_MAX_AVIS_VIDES:
                        return ""
                    log.info("Vision — réponse vide partout, essai d'un autre modèle",
                             fichier=file_path.name, modele=model)
                except Exception as e:  # noqa: BLE001 — conduite selon la nature de l'échec
                    nature = classement_echecs.classer_echec(e)
                    if nature == classement_echecs.PASSAGER:
                        # Délai dépassé, 504, connexion… : AUCUN autre modèle (un de plus à charger sur une
                        # carte saturée). Le job `ia_contenu` est reporté par le worker.
                        raise classement_echecs.EchecPassager(
                            classement_echecs.decrire_echec(e), "la lecture d'images") from e
                    # Modèle absent OU erreur définitive : modèle suivant, comme avant l'étape 5.
                    log.warning("Vision — bascule modèle suivant", fichier=file_path.name, modele=model,
                                nature=nature, erreur=str(e))
        except classement_echecs.EchecPassager:
            raise                                            # à reporter, pas « rien d'exploitable »
        except Exception as e:  # noqa: BLE001 — la vision est un « best effort »
            log.warning("OCR fallback échoué", fichier=file_path.name, erreur=str(e))
        return ""
