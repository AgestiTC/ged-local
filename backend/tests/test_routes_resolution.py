"""Garde-fou des découpages de routeurs (plan cohérence-structure, étape 14, lot 0).

`services/acces.py::_modele_de_route` prend la PREMIÈRE route de `app.router.routes` qui correspond à
la requête, puis `classer()` en déduit le rôle exigé. Si un découpage change l'ordre d'enregistrement
(`/documents/{document_id}` placé avant `/documents/tree`), la route servie change ET le rôle appliqué
avec elle. Ce test construit, pour CHAQUE route, un chemin concret et vérifie que la résolution retombe
sur cette même route, pour chacune de ses méthodes.
"""
import re

import pytest
from starlette.requests import Request

_PARAMETRE = re.compile(r"\{[^}]+\}")


def _chemin_concret(modele: str) -> str:
    """`/a/{id}/b/{jid}.ics` -> `/a/x0/b/x0.ics` (les convertisseurs `{p:path}` sont traités de même)."""
    return _PARAMETRE.sub("x0", modele)


def _cas() -> list[tuple[str, str]]:
    from main import app
    cas: list[tuple[str, str]] = []
    for route in app.router.routes:
        methodes = getattr(route, "methods", None)
        chemin = getattr(route, "path", None)
        if not methodes or not chemin:
            continue
        for m in sorted(methodes - {"HEAD", "OPTIONS"}):
            cas.append((m, chemin))
    return cas


def _requete(app, methode: str, chemin: str) -> Request:
    scope = {"type": "http", "method": methode, "path": chemin, "headers": [], "query_string": b"",
             "app": app, "router": app.router, "root_path": "", "scheme": "http", "server": ("t", 80)}
    return Request(scope)


def test_il_y_a_des_routes_a_verifier():
    assert len(_cas()) > 200


def test_nombre_de_routes_fige():
    from main import app
    assert len(app.router.routes) == 579, "mettre à jour ce nombre après un ajout/une suppression volontaire de route"


def test_chaque_route_se_resout_vers_elle_meme():
    from main import app
    from services import acces

    ecarts = []
    for methode, modele in _cas():
        resolu = acces._modele_de_route(_requete(app, methode, _chemin_concret(modele)))
        if resolu != modele:
            ecarts.append((methode, modele, resolu))
    assert not ecarts, f"routes masquées par une route enregistrée avant elles : {ecarts}"


@pytest.mark.parametrize("modele", ["/api/documents/tree", "/api/documents/dossiers",
                                    "/api/documents/groups", "/api/documents/stats"])
def test_les_routes_fixes_de_documents_passent_avant_le_parametre(modele):
    """Cas qui motive le test : `/documents/{document_id}` avalerait ces quatre routes."""
    from main import app
    from services import acces

    assert acces._modele_de_route(_requete(app, "GET", modele)) == modele
