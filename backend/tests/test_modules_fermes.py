"""
Menus fermés par personne — plan docs/plan-menus-par-personne.md, étape 2 (26/12/2026).

Critères d'acceptation :
  - chaque route d'un module fermé répond 403 `module_ferme` ; une route commune ne se ferme jamais (D4) ;
  - un administrateur n'est jamais touché, même avec une ligne en base ; on ne peut rien lui fermer (D3) ;
  - un enfant garde ses refus « Réservé aux adultes » ; on ne lui ferme pas ce que son rôle ferme déjà ;
  - le briefing est refusé dès que l'agenda, les mails ou les tâches sont fermés (D5), Home Assistant compris ;
  - les alertes d'un module fermé quittent la cloche ; `/api/auth/me` rend `modules_fermes` ;
  - chaque changement est au journal d'audit, avec son auteur.
Données fictives, aucun appel réseau.
"""
import pytest
from sqlalchemy import select

from models.acces import AccesModuleFerme
from models.auth import Utilisateur
from models.notification import Notification
from services import acces, audit, modules_acces
from tests.test_auth_protection import (ATTENDUE, SYNC, auth_on, chemin_factice, client, cookie,  # noqa: F401
                                        creer_session, toutes_les_routes)

TOUS = frozenset(modules_acces.MODULES_PAR_ID)


@pytest.fixture
def evenements(monkeypatch):
    liste = []

    async def faux_emit(action, statut, **kw):
        liste.append((action, kw))

    monkeypatch.setattr(audit, "emit", faux_emit)
    return liste


async def _personne(db, role: str, identifiant: str) -> tuple[str, Utilisateur]:
    jeton = await creer_session(db, role, identifiant=identifiant)
    u = (await db.execute(select(Utilisateur).where(Utilisateur.identifiant == identifiant))).scalar_one()
    return jeton, u


async def _fermer(db, u: Utilisateur, *modules: str) -> None:
    for m in modules:
        db.add(AccesModuleFerme(utilisateur_id=u.id, module=m, cree_par="test"))
    await db.commit()


def _routes_utilisateur():
    return [(m, p) for m, p in toutes_les_routes()
            if p not in ATTENDUE and acces.classer(m, p) == acces.UTILISATEUR]


# ─── La règle, sans base ──────────────────────────────────────────────────────

class TestRegle:
    @pytest.mark.parametrize("chemin, fermes, attendu", [
        ("/api/taches/listes", {"taches"}, "taches"),
        ("/api/taches/listes", {"mails"}, None),
        ("/api/mail/comptes", {"mails"}, "mails"),
        ("/api/documents", TOUS, None),                 # commune : jamais fermée
        ("/api/search", TOUS, None),
        ("/api/assistant/briefing", {"agenda"}, "agenda"),
        ("/api/assistant/briefing/acces", {"taches"}, "taches"),
        ("/api/assistant/briefing", {"wiki"}, None),
        ("/api/maison/voix", {"mails"}, None),          # foyer : pas d'un module
        ("/api/taches", frozenset(), None),
    ])
    def test_module_ferme(self, chemin, fermes, attendu):
        assert modules_acces.module_ferme(chemin, frozenset(fermes)) == attendu

    def test_fermables_par_role(self):
        assert modules_acces.fermables("admin") == ()
        assert set(modules_acces.fermables("utilisateur")) == TOUS
        enfant = set(modules_acces.fermables("enfant"))
        assert enfant == {m.id for m in modules_acces.MODULES if not m.adulte}
        assert "mails" not in enfant and "creer" in enfant

    def test_notifications_fermees(self):
        assert modules_acces.notifications_fermees(frozenset({"taches"})) == ("taches_echeance",)
        assert modules_acces.notifications_fermees(frozenset()) == ()


# ─── La barrière ──────────────────────────────────────────────────────────────

class TestBarriere:
    @pytest.mark.asyncio
    async def test_tout_ferme_refuse_chaque_route_de_module(self, client, auth_on, db_session):
        jeton, u = await _personne(db_session, "utilisateur", "mlb-tout-ferme")
        await _fermer(db_session, u, *TOUS)
        a_refuser = [(m, p, modules_acces.module_ferme(p, TOUS)) for m, p in _routes_utilisateur()]
        a_refuser = [r for r in a_refuser if r[2] is not None]
        restees = []
        for methode, path, module in a_refuser:
            r = await client.request(methode, chemin_factice(path), headers={**cookie(jeton), **SYNC})
            if r.status_code != 403 or (methode != "HEAD" and r.json().get("module") != module):
                restees.append((methode, path, r.status_code))
        assert len(a_refuser) > 100
        assert restees == []     # une route de module restée ouverte

    def test_les_communes_et_le_foyer_ne_se_ferment_jamais(self):
        # Seules les routes d'un module, et le briefing (D5), tombent avec un module (D4).
        for _, path in _routes_utilisateur():
            if modules_acces.module_ferme(path, TOUS) is not None:
                assert modules_acces.modules_de(path) or any(
                    modules_acces.correspond(b, path) for b in modules_acces.BRIEFING), path
        assert modules_acces.module_ferme("/api/notifications", TOUS) is None
        assert modules_acces.module_ferme("/api/corbeille", TOUS) is None

    @pytest.mark.asyncio
    async def test_un_seul_module_ferme(self, client, auth_on, db_session):
        jeton, u = await _personne(db_session, "utilisateur", "mlb-taches")
        await _fermer(db_session, u, "taches")
        r = await client.get("/api/taches/listes", headers=cookie(jeton))
        assert r.status_code == 403
        assert r.json() == {"detail": "Ce menu n'est pas ouvert à votre compte", "code": "module_ferme",
                            "module": "taches"}
        assert (await client.get("/api/prompts", headers=cookie(jeton))).status_code == 200
        # D5 : le briefing tombe avec les tâches.
        assert (await client.get("/api/assistant/briefing", headers=cookie(jeton))).json()["module"] == "taches"

    @pytest.mark.asyncio
    async def test_admin_jamais_touche(self, client, auth_on, db_session):
        jeton, u = await _personne(db_session, "admin", "admin-ligne-en-base")
        await _fermer(db_session, u, "creer", "taches")     # ligne laissée là par un ancien rôle
        assert (await client.get("/api/prompts", headers=cookie(jeton))).status_code == 200
        assert (await client.get("/api/taches/listes", headers=cookie(jeton))).status_code != 403

    @pytest.mark.asyncio
    async def test_enfant_garde_ses_refus_et_perd_ce_qu_on_lui_ferme(self, client, auth_on, db_session):
        jeton, u = await _personne(db_session, "enfant", "enfant-creer")
        await _fermer(db_session, u, "creer")
        r = await client.get("/api/prompts", headers=cookie(jeton))
        assert r.status_code == 403 and r.json()["code"] == "module_ferme"
        r = await client.get("/api/taches/listes", headers=cookie(jeton))
        assert r.json() == {"detail": "Réservé aux adultes du foyer"}


# ─── Les routes d'administration ──────────────────────────────────────────────

class TestRoutesAdmin:
    @pytest.mark.asyncio
    async def test_regler_puis_lire_et_journal(self, client, auth_on, db_session, evenements):
        admin, _ = await _personne(db_session, "admin", "thomas")
        mlb, u = await _personne(db_session, "utilisateur", "mlb")
        url = f"/api/auth/utilisateurs/{u.id}/modules"
        r = await client.put(url, json={"fermes": ["mails", "taches"]}, headers={**cookie(admin), **SYNC})
        assert r.status_code == 200, r.text
        assert r.json()["fermes"] == ["mails", "taches"] and r.json()["modifiable"] is True
        # Effet immédiat pour la personne.
        assert (await client.get("/api/taches/listes", headers=cookie(mlb))).status_code == 403
        me = (await client.get("/api/auth/me", headers=cookie(mlb))).json()
        assert me["modules_fermes"] == ["mails", "taches"]
        # On rouvre les tâches.
        r = await client.put(url, json={"fermes": ["mails"]}, headers={**cookie(admin), **SYNC})
        assert r.json()["fermes"] == ["mails"]
        assert (await client.get("/api/taches/listes", headers=cookie(mlb))).status_code != 403
        etat = (await client.get(url, headers=cookie(admin))).json()
        assert len(etat["modules"]) == len(modules_acces.MODULES)
        assert {m["id"]: m["ferme"] for m in etat["modules"]}["mails"] is True
        events = [kw for action, kw in evenements if action == "acces_modules"]
        assert [e["detail"]["fermes"] for e in events] == [["mails", "taches"], []]
        assert [e["detail"]["ouverts"] for e in events] == [[], ["taches"]]
        assert all(e["acteur"] == "thomas" and e["cible"] == "mlb" for e in events)
        assert "rouvert : Tâches" in events[1]["message"]

    @pytest.mark.asyncio
    async def test_refus(self, client, auth_on, db_session):
        admin, a = await _personne(db_session, "admin", "thomas-refus")
        _, enfant = await _personne(db_session, "enfant", "enfant-refus")
        _, u = await _personne(db_session, "utilisateur", "mlb-refus")
        h = {**cookie(admin), **SYNC}
        assert (await client.put(f"/api/auth/utilisateurs/{a.id}/modules", json={"fermes": ["creer"]},
                                 headers=h)).status_code == 422          # un admin a tout
        assert (await client.put(f"/api/auth/utilisateurs/{enfant.id}/modules", json={"fermes": ["mails"]},
                                 headers=h)).status_code == 422          # déjà fermé par le rôle
        assert (await client.put(f"/api/auth/utilisateurs/{u.id}/modules", json={"fermes": ["inconnu"]},
                                 headers=h)).status_code == 422
        etat = (await client.get(f"/api/auth/utilisateurs/{enfant.id}/modules", headers=cookie(admin))).json()
        raisons = {m["id"]: m["raison"] for m in etat["modules"]}
        assert raisons["mails"] == "Déjà fermé par le rôle enfant." and raisons["creer"] is None

    @pytest.mark.asyncio
    async def test_liste_des_personnes_compte_les_modules_fermes(self, client, auth_on, db_session):
        """Étape 3 (D6) : « N modules fermés » sous l'état ; une ligne orpheline d'un admin ne compte pas."""
        admin, a = await _personne(db_session, "admin", "thomas-liste")
        _, u = await _personne(db_session, "utilisateur", "mlb-liste")
        _, enfant = await _personne(db_session, "enfant", "enfant-liste")
        await _fermer(db_session, u, "mails", "scans", "liens")
        await _fermer(db_session, enfant, "mails", "ged")      # « mails » : déjà fermé par le rôle, ne compte pas
        await _fermer(db_session, a, "creer")                   # jamais appliqué à un admin
        r = await client.get("/api/auth/utilisateurs", headers=cookie(admin))
        par_id = {p["identifiant"]: p["modules_fermes"] for p in r.json()["utilisateurs"]}
        assert par_id["mlb-liste"] == 3 and par_id["enfant-liste"] == 1 and par_id["thomas-liste"] == 0

    @pytest.mark.asyncio
    async def test_reserve_aux_admins(self, client, auth_on, db_session):
        jeton, u = await _personne(db_session, "utilisateur", "mlb-seule")
        r = await client.put(f"/api/auth/utilisateurs/{u.id}/modules", json={"fermes": []},
                             headers={**cookie(jeton), **SYNC})
        assert r.status_code == 403


# ─── Ce qui découle d'un module fermé ─────────────────────────────────────────

class TestEffets:
    @pytest.mark.asyncio
    async def test_banc_fermer_puis_rouvrir(self, client, auth_on, db_session, evenements):
        """Banc de l'étape 4 : Mails et GED fermés → refus serveur, briefing refusé, `/me` les liste ;
        réouverture → tout revient, SANS reconnexion (même cookie de session)."""
        admin, _ = await _personne(db_session, "admin", "thomas-banc")
        mlb, u = await _personne(db_session, "utilisateur", "mlb-banc")
        url, h = f"/api/auth/utilisateurs/{u.id}/modules", {**cookie(admin), **SYNC}
        fictif = "/api/presentations/00000000-0000-0000-0000-000000000000"
        assert (await client.put(url, json={"fermes": ["ged", "mails"]}, headers=h)).status_code == 200
        for chemin, module in (("/api/mail/comptes", "mails"), (fictif, "ged"), ("/api/assistant/briefing/acces", "mails")):
            r = await client.get(chemin, headers=cookie(mlb))
            assert r.status_code == 403 and r.json()["code"] == "module_ferme" and r.json()["module"] == module, chemin
        assert (await client.get("/api/auth/me", headers=cookie(mlb))).json()["modules_fermes"] == ["ged", "mails"]
        # Les routes communes restent ouvertes : la GED fermée ne cache pas les documents (D4).
        assert (await client.get("/api/documents", headers=cookie(mlb))).status_code == 200
        # Réouverture : même session, plus aucun refus.
        assert (await client.put(url, json={"fermes": []}, headers=h)).json()["fermes"] == []
        assert (await client.get("/api/mail/comptes", headers=cookie(mlb))).status_code == 200
        assert (await client.get(fictif, headers=cookie(mlb))).status_code == 404
        assert (await client.get("/api/auth/me", headers=cookie(mlb))).json()["modules_fermes"] == []
        assert [kw["detail"]["fermes_en_tout"] for a, kw in evenements if a == "acces_modules"] == [["ged", "mails"], []]

    @pytest.mark.asyncio
    async def test_cloche_sans_les_alertes_du_module_ferme(self, client, auth_on, db_session):
        jeton, u = await _personne(db_session, "utilisateur", "mlb-cloche")
        db_session.add(Notification(type="taches_echeance", titre="Tâche à faire", contenu="", utilisateur_id=u.id))
        db_session.add(Notification(type="ged_nouveaux_documents", titre="Nouveaux", contenu="", utilisateur_id=u.id))
        await db_session.commit()
        avant = (await client.get("/api/notifications", headers=cookie(jeton))).json()
        assert {n["type"] for n in avant["notifications"]} == {"taches_echeance", "ged_nouveaux_documents"}
        await _fermer(db_session, u, "taches", "mails")
        apres = (await client.get("/api/notifications", headers=cookie(jeton))).json()
        assert [n["type"] for n in apres["notifications"]] == ["ged_nouveaux_documents"]
        assert apres["non_lues"] == 1 and apres["mails"] is None

    @pytest.mark.asyncio
    async def test_briefing_home_assistant_refuse(self, client, db_session):
        from datetime import datetime, timezone

        from models.briefing import BriefingAcces
        from services import jetons_api
        _, u = await _personne(db_session, "utilisateur", "mlb-ha")
        db_session.add(BriefingAcces(utilisateur_id=u.id, empreinte=jetons_api.empreinte("brf_fictif"),
                                     cree_le=datetime.now(timezone.utc)))
        await _fermer(db_session, u, "agenda")
        r = await client.get("/api/briefing/voix", headers={"Authorization": "Bearer brf_fictif"})
        assert r.status_code == 403
