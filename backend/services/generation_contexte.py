"""
Contexte des documents pour les prompts IA — plan cohérence-structure, étape 11, lot D
=======================================================================================
Déplacé À L'OCTET PRÈS de `routers/generate.py` : la sortie est figée par tests/test_contexte_ia.py
(empreinte SHA-256). Sert le chat GED, les rapports et les regroupements sans importer un routeur.
"""
from models.document import Document
from services import prompts
from utils.contexte_ia import assembler_documents


def dates_doc(doc: Document) -> str:
    """Suffixe « (créé le … · modifié le …) » pour l'en-tête d'un document dans le contexte LLM."""
    from utils.file_utils import creation_date_from_tika

    parts = []
    creation = creation_date_from_tika(doc.tika_metadata)
    if creation:
        parts.append(f"créé le {creation[:10]}")
    if doc.date_modification_fichier:
        parts.append(f"modifié le {doc.date_modification_fichier.date().isoformat()}")
    return f" ({' · '.join(parts)})" if parts else ""


def message_extraits_ged(contexte: str) -> str:
    """Message système du chat GED : consigne + cadre « donnée non fiable » + extraits entre délimiteurs."""
    return prompts.texte_cadre("chat.ged.extraits") + "\n\n" + prompts.encadrer_donnee(contexte, "extraits GED")


def construire_contexte(docs: list[Document], prompt: str, max_chars: int = 80000) -> str:
    """
    Construit le contexte LLM à partir des documents sélectionnés, dans `max_chars` caractères
    (marge de 200 pour l'en-tête d'instruction), puis ajoute l'instruction.
    """
    contexte_docs = assembler_documents(
        docs, max_chars, entete=lambda d: f"\n--- Document : {d.nom}{dates_doc(d)} ---\n",
        marge=200, marque_budget="\n[... document tronqué ...]",
    )
    return f"{contexte_docs}\n\n--- Instruction ---\n{prompt}"


def construire_contexte_encadre(docs: list[Document], prompt: str, max_chars: int = 80000) -> str:
    """
    Comme `construire_contexte` (inchangé : sortie figée par tests/test_contexte_ia.py), mais le bloc
    des documents est placé entre délimiteurs « donnée non fiable » ; l'instruction reste HORS du bloc.
    """
    complet = construire_contexte(docs, prompt, max_chars)
    suffixe = f"\n\n--- Instruction ---\n{prompt}"
    bloc = complet[: len(complet) - len(suffixe)] if complet.endswith(suffixe) else complet
    return f"{prompts.encadrer_donnee(bloc, 'documents')}{suffixe}"
