"""Sérialiseurs des dossiers thématiques (service) : modèles → dict, forme de la réponse figée."""
import uuid
from datetime import datetime, timezone

from models.dossier import DossierThematique, Ressource
from services.dossiers_serialisation import resume_dossier, serialiser_ressource


def test_resume_dossier_forme_et_comptes():
    did, pid = uuid.uuid4(), uuid.uuid4()
    quand = datetime(2026, 5, 1, 12, 0, tzinfo=timezone.utc)
    d = DossierThematique(id=did, titre="Veille", slug="veille", description="d", origine="seed", parent_id=pid,
                          modules=None, created_at=quand, updated_at=None)
    assert resume_dossier(d, 3, 2) == {
        "id": str(did), "titre": "Veille", "slug": "veille", "description": "d", "origine": "seed",
        "parent_id": str(pid), "nb_ressources": 3, "nb_sous_dossiers": 2, "modules": {},
        "created_at": quand.isoformat(), "updated_at": None,
    }


def test_resume_dossier_racine_sans_comptes():
    d = DossierThematique(id=uuid.uuid4(), titre="T", slug="t", parent_id=None, modules={"a": 1})
    r = resume_dossier(d)
    assert r["parent_id"] is None and r["nb_ressources"] == 0 and r["nb_sous_dossiers"] == 0
    assert r["modules"] == {"a": 1} and r["created_at"] is None


def test_serialiser_ressource_tags_absents_en_liste_vide():
    rid, did = uuid.uuid4(), uuid.uuid4()
    r = Ressource(id=rid, dossier_id=did, titre="Pod", type="podcast", url="https://exemple.invalid",
                  tags=None, position=2, favori=True, active=False)
    s = serialiser_ressource(r)
    assert s["id"] == str(rid) and s["dossier_id"] == str(did) and s["tags"] == []
    assert s["favori"] is True and s["active"] is False and s["position"] == 2
    assert set(s) == {"id", "dossier_id", "titre", "auteur", "type", "url", "langue", "groupe", "note",
                      "contenu", "resume_ia", "flux_url", "tags", "position", "favori", "active"}
