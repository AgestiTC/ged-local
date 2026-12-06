"""Exceptions métier : un service lève `ErreurMetier`, UN gestionnaire la rend en JSON au bon code."""
import pytest
from fastapi import Depends, FastAPI
from httpx import ASGITransport, AsyncClient

from services.erreurs_metier import (
    Conflit, ErreurMetier, Indisponible, Interdit, Introuvable, NonAuthentifie, ServiceAmont,
)


@pytest.mark.parametrize("classe,code", [
    (NonAuthentifie, 401), (Interdit, 403), (Introuvable, 404), (Conflit, 409),
    (ServiceAmont, 502), (Indisponible, 503), (ErreurMetier, 400),
])
def test_code_par_defaut(classe, code):
    e = classe("message")
    assert e.statut == code == e.status_code and e.detail == "message" and str(e) == "message"


def test_code_explicite_et_en_tetes():
    e = ErreurMetier("trop long", statut=413, headers={"X-A": "1"})
    assert e.statut == 413 and e.headers == {"X-A": "1"}


def test_ne_derive_pas_de_httpexception():
    from fastapi import HTTPException
    assert not issubclass(ErreurMetier, HTTPException)


@pytest.mark.asyncio
async def test_le_gestionnaire_de_main_traduit_en_json():
    """Le vrai gestionnaire de main.py, branché sur une application jetable : même code, même corps."""
    import main

    app = FastAPI()
    app.add_exception_handler(ErreurMetier, main.erreur_metier_handler)

    async def dep():
        raise NonAuthentifie("Jeton requis", headers={"WWW-Authenticate": "Bearer"})

    @app.get("/introuvable")
    async def introuvable():
        raise Introuvable("Dossier introuvable")

    @app.get("/dep")
    async def avec_dep(_=Depends(dep)):
        return {}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        r = await c.get("/introuvable")
        assert r.status_code == 404 and r.json() == {"detail": "Dossier introuvable"}
        r = await c.get("/dep")
        assert r.status_code == 401 and r.json() == {"detail": "Jeton requis"}
        assert r.headers["www-authenticate"] == "Bearer"


def test_le_gestionnaire_est_enregistre_sur_l_application():
    import main
    assert ErreurMetier in main.app.exception_handlers
