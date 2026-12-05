"""
Service Template Filler — Remplissage de templates DOCX
========================================================
Utilise docxtpl (Jinja2) pour remplir les champs {{ champ }}
d'un template DOCX avec les valeurs extraites par le LLM.

Flux :
  1. Charger le template + détecter ses champs
  2. Construire le contexte documentaire (textes extraits)
  3. Demander au LLM de retourner un JSON {champ: valeur}
  4. Remplir avec docxtpl → sauvegarder dans storage/exports/
"""

from services.ollama_service import avec_usage  # usage IA déclaré (prompts A3b)
import json
import re
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings
from logger import get_logger
from utils.json_ia import lire_objet
from utils.contexte_ia import assembler_documents

log = get_logger(__name__)
settings = get_settings()

# Nombre max de chars de contexte documentaire
MAX_CONTEXT_CHARS = 60_000

# Prompt de remplissage : registre `services/prompts.py`, clé « modele.remplissage » (prompts A3c).


def tokens_remplissage(nb_champs: int) -> int:
    """Réponse attendue : un JSON {champ: valeur}. 150 tokens par champ, 1 000 au moins — même règle que
    les valeurs d'un candidat du comparatif (un JSON coupé en route ne remplit rien)."""
    return max(1_000, 150 * nb_champs)


def _construire_contexte(docs: list, budget: int | None = None) -> str:
    """Construit le contexte documentaire en concaténant les textes extraits (budget : défaut lu à l'appel)."""
    return assembler_documents(
        docs, MAX_CONTEXT_CHARS if budget is None else budget, entete=lambda d: f"\n--- Document : {d.nom} ---\n",
        marge=100, marque_budget="\n[...tronqué...]", vide="Aucun texte extrait disponible.",
    )


class TemplateFiller:
    """Remplit les templates DOCX avec des données extraites par IA."""

    def __init__(self, ollama_service):
        self.ollama = ollama_service
        self.exports_dir = Path(settings.storage_exports)
        self.exports_dir.mkdir(parents=True, exist_ok=True)

    def detect_fields(self, template_path: Path) -> list[dict]:
        """
        Détecte les champs Jinja2/docxtpl dans un template DOCX.

        Returns:
            Liste de {nom, type, description}
        """
        try:
            from docx import Document as DocxDocument
            doc = DocxDocument(str(template_path))

            # Collecter tout le texte (paragraphes + cellules de tableau)
            textes = [p.text for p in doc.paragraphs]
            for table in doc.tables:
                for row in table.rows:
                    for cell in row.cells:
                        textes.append(cell.text)

            texte_complet = "\n".join(textes)

            # Extraire les {{ champ }}
            champs = re.findall(r"\{\{\s*(\w+)\s*\}\}", texte_complet)

            # Dédupliquer en préservant l'ordre
            vus: set[str] = set()
            champs_uniques = []
            for c in champs:
                if c not in vus:
                    vus.add(c)
                    champs_uniques.append({"nom": c, "type": "texte", "description": None})

            return champs_uniques

        except Exception as e:
            log.warning("Impossible de détecter les champs DOCX", erreur=str(e))
            return []

    @avec_usage("rapport")
    async def fill(
        self,
        template_id: str,
        document_ids: list[str],
        instructions: str | None,
        model: str | None,
        db: AsyncSession,
    ) -> Path:
        """
        Remplit un template avec les données extraites des documents.

        Returns:
            Chemin vers le fichier DOCX rempli
        """
        from models.document import Document
        from models.template import Template

        # 1. Charger le template depuis la DB
        result = await db.execute(
            select(Template).where(Template.id == uuid.UUID(template_id))
        )
        template = result.scalar_one_or_none()
        if not template:
            raise ValueError(f"Template '{template_id}' non trouvé")

        if template.type != "docx":
            raise ValueError("Seuls les templates DOCX sont supportés pour le remplissage")

        template_path = Path(template.chemin_fichier)
        if not template_path.exists():
            raise FileNotFoundError(f"Fichier template introuvable : {template_path}")

        # 2. Charger les documents
        doc_uuids = [uuid.UUID(d) for d in document_ids]
        result = await db.execute(
            select(Document).where(Document.id.in_(doc_uuids))
        )
        docs = result.scalars().all()

        if not docs:
            raise ValueError("Aucun document trouvé pour les IDs fournis")

        # 3. Détecter les champs (depuis la DB ou re-détection)
        champs = template.champs or self.detect_fields(template_path)
        noms_champs = [c["nom"] for c in champs]

        if not noms_champs:
            raise ValueError("Aucun champ {{ ... }} détecté dans le template")

        log.info(
            "Remplissage template",
            template=template.nom,
            nb_docs=len(docs),
            champs=noms_champs,
        )

        # 4. Construire le contexte — dans ce qui TIENT dans le contexte du modèle (24/11/2026) :
        # la consigne, les instructions et la réponse JSON attendue sont retirées du budget.
        from services import prompts, runtime_config
        from utils.contexte_ia import budget_documents
        model_utilise = model or runtime_config.model_for("rapport")
        consigne = dict(instructions=instructions or "Aucune instruction supplémentaire",
                        champs=json.dumps(noms_champs, ensure_ascii=False))
        tokens_reponse = tokens_remplissage(len(noms_champs))
        budget = budget_documents(MAX_CONTEXT_CHARS, tokens_reponse=tokens_reponse, modele=model_utilise,
                                  texte_fixe=prompts.rendre("modele.remplissage", contexte="", **consigne))
        contexte = _construire_contexte(docs, budget)

        # 5. Demander au LLM les valeurs
        prompt = prompts.rendre_cadre("modele.remplissage", contexte=contexte, **consigne)
        reponse = await self.ollama.generate(prompt, model=model_utilise, num_predict=tokens_reponse)
        valeurs = lire_objet(reponse)
        if valeurs is None:
            log.warning("Impossible d'extraire JSON du LLM", texte_debut=reponse[:200])
            valeurs = {}

        # S'assurer que tous les champs ont une valeur (même vide)
        for champ in noms_champs:
            if champ not in valeurs:
                valeurs[champ] = ""

        log.info("Valeurs extraites", nb_champs_remplis=sum(1 for v in valeurs.values() if v))

        # 6. Remplir avec docxtpl
        try:
            from docxtpl import DocxTemplate
            tpl = DocxTemplate(str(template_path))
            tpl.render(valeurs)
        except Exception as e:
            log.error("Erreur docxtpl", erreur=str(e))
            raise RuntimeError(f"Erreur remplissage template : {e}") from e

        # 7. Sauvegarder
        nom_export = f"{template_path.stem}_rempli_{uuid.uuid4().hex[:8]}.docx"
        chemin_sortie = self.exports_dir / nom_export
        tpl.save(str(chemin_sortie))

        log.info("Template rempli", fichier=nom_export)
        return chemin_sortie
