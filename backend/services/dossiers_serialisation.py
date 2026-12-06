"""
Sérialiseurs des dossiers thématiques — plan cohérence-structure, étape 11 bis
==============================================================================
Modèles `DossierThematique` / `Ressource` → dicts de la réponse JSON de `/api/dossiers`. Déplacés de
`routers/dossiers.py`, qui ne garde que les routes.
"""
from models.dossier import DossierThematique, Ressource


def resume_dossier(d: DossierThematique, nb: int = 0, nb_sous: int = 0) -> dict:
    return {
        "id": str(d.id), "titre": d.titre, "slug": d.slug,
        "description": d.description, "origine": d.origine,
        "parent_id": str(d.parent_id) if d.parent_id else None,
        "nb_ressources": nb,
        "nb_sous_dossiers": nb_sous,
        # Capacités : ce qui décide des onglets supplémentaires côté front.
        "modules": d.modules or {},
        "created_at": d.created_at.isoformat() if d.created_at else None,
        "updated_at": d.updated_at.isoformat() if d.updated_at else None,
    }


def serialiser_ressource(r: Ressource) -> dict:
    return {
        "id": str(r.id), "dossier_id": str(r.dossier_id),
        "titre": r.titre, "auteur": r.auteur, "type": r.type, "url": r.url,
        "langue": r.langue, "groupe": r.groupe, "note": r.note, "contenu": r.contenu,
        "resume_ia": r.resume_ia, "flux_url": r.flux_url,
        "tags": r.tags or [], "position": r.position,
        "favori": r.favori, "active": r.active,
    }
