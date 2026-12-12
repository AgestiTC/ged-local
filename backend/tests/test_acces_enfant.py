"""
Rôle « enfant » — plan accès par dossier, étape 1 (12/12/2026, décision D5).

Critères d'acceptation :
  - le rôle est lu du groupe DSM `oidc_groupe_enfant` ; admin l'emporte, et enfant l'emporte sur utilisateur ;
  - chaque route des modules du foyer (FERME_AUX_ENFANTS) répond 403 « Réservé aux adultes du foyer » ;
  - la GED, la recherche, Créer et le wiki restent ouverts ; un utilisateur garde ses modules ;
  - les routes admin restent refusées à l'enfant, avec le message des administrateurs.
Données fictives, aucun appel réseau.
"""
import pytest

from services import acces, oidc_service, runtime_config
from tests.test_auth_protection import (ATTENDUE, SYNC, auth_on, chemin_factice, client, cookie,  # noqa: F401
                                        creer_session, toutes_les_routes)


class TestRoleDepuisGroupes:
    @pytest.mark.parametrize("groupes, role", [
        (["matotheque-enfants"], "enfant"),
        (["matotheque-utilisateurs"], "utilisateur"),
        (["matotheque-utilisateurs", "matotheque-enfants"], "enfant"),     # le plus restreint l'emporte
        (["matotheque-admin", "matotheque-enfants"], "admin"),
        (["users"], None),
    ])
    def test_groupes(self, groupes, role):
        assert oidc_service.role_depuis_groupes(groupes) == role

    def test_groupe_configurable(self):
        runtime_config._overrides["oidc_groupe_enfant"] = "famille-enfants"
        try:
            assert oidc_service.role_depuis_groupes(["famille-enfants"]) == "enfant"
            assert oidc_service.role_depuis_groupes(["matotheque-enfants"]) is None
        finally:
            runtime_config._overrides.pop("oidc_groupe_enfant", None)

    def test_groupe_vide_ne_donne_pas_le_role(self):
        runtime_config._overrides["oidc_groupe_enfant"] = "  "
        try:
            assert oidc_service.role_depuis_groupes([""]) is None
        finally:
            runtime_config._overrides.pop("oidc_groupe_enfant", None)


def _routes_fermees():
    return [(m, p) for m, p in toutes_les_routes()
            if p not in ATTENDUE and acces.classer(m, p) == acces.UTILISATEUR and acces.ferme_aux_enfants(p)]


class TestModulesDuFoyer:
    @pytest.mark.asyncio
    async def test_enfant_recoit_403_sur_chaque_module_du_foyer(self, client, auth_on, db_session):
        jeton = await creer_session(db_session, "enfant")
        manquants = []
        routes = _routes_fermees()
        for methode, path in routes:
            r = await client.request(methode, chemin_factice(path), headers={**cookie(jeton), **SYNC})
            if r.status_code != 403 or (methode != "HEAD" and r.json() != {"detail": "Réservé aux adultes du foyer"}):
                manquants.append((methode, path, r.status_code))
        assert len(routes) > 30
        assert manquants == []

    def test_chaque_motif_ferme_couvre_au_moins_une_route(self):
        routes = _routes_fermees()
        morts = [m for m in acces.FERME_AUX_ENFANTS if not any(acces._correspond(m, p) for _, p in routes)]
        assert morts == []          # une faute de frappe dans un motif laisserait le module ouvert

    @pytest.mark.asyncio
    @pytest.mark.parametrize("chemin", ["/api/prompts", "/api/rapports", "/api/templates", "/api/version",
                                        "/api/search/categories"])
    async def test_enfant_garde_la_ged_et_creer(self, client, auth_on, db_session, chemin):
        jeton = await creer_session(db_session, "enfant")
        r = await client.get(chemin, headers=cookie(jeton))
        assert r.status_code == 200, r.text

    @pytest.mark.asyncio
    async def test_utilisateur_garde_les_modules_du_foyer(self, client, auth_on, db_session):
        jeton = await creer_session(db_session, "utilisateur")
        r = await client.get("/api/taches/listes", headers=cookie(jeton))
        assert r.status_code != 403, r.text

    @pytest.mark.asyncio
    async def test_enfant_ne_passe_pas_les_routes_admin(self, client, auth_on, db_session):
        jeton = await creer_session(db_session, "enfant")
        r = await client.get("/api/system/config", headers=cookie(jeton))
        assert r.status_code == 403 and r.json() == {"detail": "Réservé aux administrateurs"}

    @pytest.mark.asyncio
    async def test_me_rend_le_role_enfant(self, client, auth_on, db_session):
        jeton = await creer_session(db_session, "enfant")
        r = await client.get("/api/auth/me", headers=cookie(jeton))
        assert r.status_code == 200 and r.json()["utilisateur"]["role"] == "enfant"
