"""Garde-fou : services/acces.py classe les routes en parcourant app.router.routes. Si une montée de
FastAPI cesse d'aplatir les routes (_IncludedRouter, dès 0.137), le contrôle des rôles serait faussé."""
from starlette.requests import Request


def test_routes_aplaties():
    from main import app
    routes = app.router.routes
    assert len(routes) > 50
    assert all(hasattr(r, "path") for r in routes)


def test_modele_de_route_rend_un_chemin():
    from main import app
    from services import acces
    scope = {"type": "http", "method": "GET", "path": "/api/version", "headers": [], "query_string": b"",
             "app": app, "router": app.router, "root_path": "", "scheme": "http", "server": ("t", 80)}
    assert acces._modele_de_route(Request(scope)) == "/api/version"
