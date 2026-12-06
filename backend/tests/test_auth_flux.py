"""Flux SSO (service) : refus lisibles sans passer par HTTP ; le détail du flux est couvert par test_auth_oidc."""
import pytest

from services import auth_flux
from services.erreurs_metier import Indisponible


def test_portees_sans_liste_annoncee_demande_tout():
    assert auth_flux._portees({}) == "openid profile email groups"


def test_portees_filtrees_par_le_sso_openid_toujours_present():
    assert auth_flux._portees({"scopes_supported": ["email", "groups"]}) == "openid email groups"
    assert auth_flux._portees({"scopes_supported": []}) == "openid"


def test_identifiant_standard_puis_synology():
    assert auth_flux._identifiant({"preferred_username": "alice", "username": "a"}) == "alice"
    assert auth_flux._identifiant({"username": "bob"}) == "bob"


@pytest.mark.asyncio
async def test_demarrer_sans_sso_configure_503(db_session, monkeypatch):
    monkeypatch.setattr(auth_flux.oidc_service, "configure", lambda: False)
    with pytest.raises(Indisponible) as e:
        await auth_flux.demarrer_connexion(db_session, "10.0.0.1", "/")
    assert e.value.statut == 503 and "non configurée" in e.value.detail


@pytest.mark.asyncio
async def test_terminer_sans_state_refuse_avec_son_code(db_session):
    with pytest.raises(auth_flux.ErreurConnexion) as e:
        await auth_flux.terminer_connexion(db_session, code="c", state="", error="", cookie_navigateur="x")
    assert e.value.code == "etat_invalide"


@pytest.mark.asyncio
async def test_terminer_state_inconnu_refuse(db_session):
    with pytest.raises(auth_flux.ErreurConnexion) as e:
        await auth_flux.terminer_connexion(db_session, code="c", state="inconnu", error="", cookie_navigateur="x")
    assert e.value.code == "etat_invalide"
