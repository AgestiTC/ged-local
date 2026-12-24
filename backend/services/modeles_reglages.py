"""
Réglages qui désignent un modèle IA par son nom (option « Administration des modèles IA »).
Garde-fou de la suppression d'un modèle depuis Paramètres › Services & modèles IA : un usage qui
pointe vers un modèle supprimé échoue en silence (CLAUDE.md, « avant tout ménage de modèles »).
Ne lit les réglages que par `runtime_config` (un seul point d'entrée, cf. test_config_unique).
"""
import json

from services import runtime_config


def references_modele(nom: str) -> list[str]:
    """
    Les réglages qui désignent ce modèle PAR SON NOM, en clair pour l'utilisateur : modèle par défaut,
    usages, vision, embeddings (et leur repli), modèle épinglé. Vide = plus rien ne le nomme.
    """
    nom = (nom or "").strip()
    if not nom:
        return []
    refs: list[str] = []
    if runtime_config.effective("default_model").strip() == nom:
        refs.append("modèle par défaut")
    try:
        usages = json.loads(runtime_config.effective("usage_models") or "{}")
    except (ValueError, TypeError):
        usages = {}
    if isinstance(usages, dict):
        refs.extend(f"usage « {u} »" for u, m in sorted(usages.items()) if (m or "").strip() == nom)
    if runtime_config.effective("vision_model").strip() == nom:
        refs.append("modèle vision")
    if runtime_config.modele_embeddings() == nom and "usage « embeddings »" not in refs:
        refs.append("embeddings")
    if runtime_config.modele_embeddings_repli() == nom:
        refs.append("repli des embeddings")
    if runtime_config.modele_epingle() == nom:
        refs.append("modèle épinglé (environnement)")
    return refs
