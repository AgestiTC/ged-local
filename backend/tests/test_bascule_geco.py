"""
Tests — bascule AUTOMATIQUE sur IA GECO quand PC-GAME est arrêté (docs/plan-bascule-auto-geco.md)
=================================================================================================
Décision (pure), relevés du worker, destination effective (cache ET base), résolution « Auto »,
clic « IA LOCAL » pendant une bascule, voyant des services. Aucun appel réseau réel ; données fictives.
"""

from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from models.config import Config
from models.notification import Notification
from services import bascule_geco, modeles_externes, runtime_config
from services.bascule_geco import BASCULER, DISPONIBLE, INCONNU, INDISPONIBLE, REFUS, REVENIR, decider

GECO = "geco/modele-fictif"
SYNC = {"Sec-Fetch-Site": "same-origin"}


def _regler(**reglages: str) -> None:
    runtime_config._overrides.update(reglages)


@pytest.fixture
def acteur_admin(monkeypatch):
    from services import audit
    monkeypatch.setattr(audit, "role_courant", lambda: "admin")
    monkeypatch.setattr(audit, "auteur_courant", lambda: "admin-fictif")


@pytest.fixture
def acteur_utilisateur(monkeypatch):
    from services import audit
    monkeypatch.setattr(audit, "role_courant", lambda: "utilisateur")
    monkeypatch.setattr(audit, "auteur_courant", lambda: "marie-fictive")


@pytest.fixture(autouse=True)
def authentification_active(monkeypatch):
    """Authentification active (relue en base par `geco_pret` et le voyant) ; délai entre essais GECO remis à zéro."""
    monkeypatch.setattr("services.ollama_service.authentification_en_base", AsyncMock(return_value=True))
    monkeypatch.setattr(bascule_geco, "_prochain_essai_geco", 0.0)


@pytest.fixture
def liste_geco(monkeypatch):
    """Liste GECO disponible, contenant le modèle choisi."""
    monkeypatch.setattr(modeles_externes, "lire_externes", AsyncMock(return_value=(
        modeles_externes.ETAT_DISPONIBLE, [{"name": GECO, "origine": "GECO", "selectionnable": True}])))


# ─── Décision ─────────────────────────────────────────────────────────────────

class TestDecider:
    def test_deux_releves_indisponibles_pour_basculer(self):
        releves, action = decider(INDISPONIBLE, "", False)
        assert (releves, action) == ("down:1", None)
        assert decider(INDISPONIBLE, releves, False) == ("down:2", BASCULER)

    def test_compteur_plafonne_plus_rien_a_ecrire(self):
        assert decider(INDISPONIBLE, "down:2", True) == ("down:2", None)

    def test_deux_releves_disponibles_pour_revenir(self):
        assert decider(DISPONIBLE, "down:2", True) == ("up:1", None)
        assert decider(DISPONIBLE, "up:1", True) == ("up:2", REVENIR)

    def test_pas_de_retour_sans_bascule(self):
        assert decider(DISPONIBLE, "up:2", False) == ("up:2", None)

    def test_inconnu_ne_decide_ni_ne_compte(self):
        assert decider(INCONNU, "down:1", False) == ("down:1", None)
        assert decider(INCONNU, "up:1", True) == ("up:1", None)

    def test_battement_remet_le_compteur_a_un(self):
        assert decider(DISPONIBLE, "down:1", False) == ("up:1", None)
        assert decider(INDISPONIBLE, "up:1", True) == ("down:1", None)

    def test_refus_attend_de_revoir_pc_game(self):
        assert decider(INDISPONIBLE, REFUS, False) == (REFUS, None)
        assert decider(DISPONIBLE, REFUS, False) == ("up:1", None)

    def test_releves_illisibles_repartent_de_zero(self):
        assert decider(INDISPONIBLE, "n'importe quoi", False) == ("down:1", None)


class TestEtat:
    def test_en_cours_suit_l_interrupteur(self):
        _regler(ia_bascule_auto="2026-12-19T09:00:00+00:00")
        assert bascule_geco.en_cours()
        _regler(geco_bascule_auto="false")
        assert not bascule_geco.en_cours()

    def test_en_cours_d_apres_la_base(self):
        assert bascule_geco.en_cours_d_apres({"ia_bascule_auto": "2026-12-19T09:00:00+00:00"})   # défaut : activé
        assert not bascule_geco.en_cours_d_apres({"ia_bascule_auto": "x", "geco_bascule_auto": "false"})
        assert not bascule_geco.en_cours_d_apres({"ia_bascule_auto": ""})

    def test_heure_locale_paris(self):
        assert bascule_geco.heure_locale("2026-12-19T09:05:00+00:00") == "10:05"
        assert bascule_geco.heure_locale("pas une date") == ""

    def test_destination_et_motif(self):
        assert modeles_externes.destination_ia() == "local" and modeles_externes.motif_destination() is None
        _regler(ia_bascule_auto="2026-12-19T09:00:00+00:00")
        assert modeles_externes.destination_ia() == "geco" and modeles_externes.motif_destination() == "auto"
        _regler(ia_destination="geco")
        assert modeles_externes.motif_destination() == "manuel"


# ─── Relevés du worker ────────────────────────────────────────────────────────

async def _valeur(db, cle: str) -> str:
    ligne = await db.get(Config, cle)
    return (ligne.valeur if ligne else "") or ""


@pytest.fixture
def pc_game(monkeypatch):
    """`pc_game.etat = …` : ce que le prochain relevé verra."""
    class Etat:
        etat = INDISPONIBLE
    monkeypatch.setattr(bascule_geco, "etat_ia_locale", AsyncMock(side_effect=lambda: Etat.etat))
    return Etat


class TestTick:
    @pytest.mark.asyncio
    async def test_bascule_puis_retour_avec_notifications(self, db_session, pc_game, liste_geco):
        await runtime_config.set_many(db_session, {"geco_modele": GECO})
        await db_session.commit()
        assert await bascule_geco.tick(db_session, forcer=True) is None
        assert await bascule_geco.tick(db_session, forcer=True) == BASCULER
        assert await _valeur(db_session, "ia_bascule_auto")
        assert modeles_externes.destination_ia() == "geco"
        notes = (await db_session.execute(select(Notification).where(Notification.cle == "ia_bascule_geco"))).scalars().all()
        assert len(notes) == 1 and "IA GECO prend le relais" in notes[0].titre
        # Relevés suivants identiques : rien de plus (pas une notification par relevé).
        assert await bascule_geco.tick(db_session, forcer=True) is None

        pc_game.etat = DISPONIBLE
        assert await bascule_geco.tick(db_session, forcer=True) is None
        assert await bascule_geco.tick(db_session, forcer=True) == REVENIR
        assert await _valeur(db_session, "ia_bascule_auto") == ""
        assert modeles_externes.destination_ia() == "local"
        notes = (await db_session.execute(select(Notification).where(Notification.cle == "ia_bascule_geco"))).scalars().all()
        assert len(notes) == 1 and "retour à l'IA locale" in notes[0].titre    # la non lue est remplacée

    @pytest.mark.asyncio
    async def test_pas_de_bascule_sans_modele_geco(self, db_session, pc_game, liste_geco):
        for _ in range(3):
            assert await bascule_geco.tick(db_session, forcer=True) is None
        assert await _valeur(db_session, "ia_bascule_auto") == ""

    @pytest.mark.asyncio
    async def test_pas_de_bascule_si_la_liste_geco_est_muette(self, db_session, pc_game, monkeypatch):
        await runtime_config.set_many(db_session, {"geco_modele": GECO})
        monkeypatch.setattr(modeles_externes, "lire_externes",
                            AsyncMock(return_value=(modeles_externes.ETAT_INJOIGNABLE, [])))
        for _ in range(3):
            assert await bascule_geco.tick(db_session, forcer=True) is None
        assert modeles_externes.destination_ia() == "local"

    @pytest.mark.asyncio
    async def test_pas_de_bascule_sans_authentification(self, db_session, pc_game, liste_geco, monkeypatch):
        """Authentification éteinte : la barrière refuserait tout, donc pas d'annonce de bascule."""
        monkeypatch.setattr("services.ollama_service.authentification_en_base", AsyncMock(return_value=False))
        await runtime_config.set_many(db_session, {"geco_modele": GECO})
        for _ in range(3):
            assert await bascule_geco.tick(db_session, forcer=True) is None
        assert modeles_externes.destination_ia() == "local"

    @pytest.mark.asyncio
    async def test_geco_muet_n_est_reinterroge_qu_apres_le_delai(self, db_session, pc_game, monkeypatch):
        lire = AsyncMock(return_value=(modeles_externes.ETAT_INJOIGNABLE, []))
        monkeypatch.setattr(modeles_externes, "lire_externes", lire)
        await runtime_config.set_many(db_session, {"geco_modele": GECO})
        for _ in range(5):
            await bascule_geco.tick(db_session, forcer=True)
        assert lire.await_count == 1        # 1 essai, puis attente de REESSAI_GECO_S

    @pytest.mark.asyncio
    async def test_interrupteur_coupe(self, db_session, pc_game, liste_geco):
        await runtime_config.set_many(db_session, {"geco_modele": GECO, "geco_bascule_auto": "false"})
        for _ in range(3):
            assert await bascule_geco.tick(db_session, forcer=True) is None
        assert modeles_externes.destination_ia() == "local"

    @pytest.mark.asyncio
    async def test_bouton_manuel_sur_geco_leve_la_bascule_auto(self, db_session, pc_game, liste_geco):
        await runtime_config.set_many(db_session, {"geco_modele": GECO, "ia_bascule_auto": "2026-12-19T09:00:00+00:00",
                                                   "ia_bascule_releves": "down:2", "ia_destination": "geco"})
        await db_session.commit()
        assert await bascule_geco.tick(db_session, forcer=True) is None
        assert await _valeur(db_session, "ia_bascule_auto") == ""
        assert modeles_externes.motif_destination() == "manuel"

    @pytest.mark.asyncio
    async def test_choix_local_empeche_de_rebasculer_tant_que_pc_game_n_est_pas_revu(self, db_session, pc_game,
                                                                                        liste_geco):
        await runtime_config.set_many(db_session, {"geco_modele": GECO, "ia_bascule_auto": "2026-12-19T09:00:00+00:00",
                                                   "ia_bascule_releves": "down:2"})
        await bascule_geco.annuler_par_choix(db_session)
        await db_session.commit()
        for _ in range(3):
            assert await bascule_geco.tick(db_session, forcer=True) is None
        assert modeles_externes.destination_ia() == "local"
        pc_game.etat = DISPONIBLE
        await bascule_geco.tick(db_session, forcer=True)
        pc_game.etat = INDISPONIBLE
        await bascule_geco.tick(db_session, forcer=True)
        assert await bascule_geco.tick(db_session, forcer=True) == BASCULER


# ─── Destination relue en base (barrière d'envoi) ─────────────────────────────

class TestBarriere:
    @pytest.mark.asyncio
    async def test_destination_en_base_suit_la_bascule(self, db_session, monkeypatch, test_engine):
        from sqlalchemy.ext.asyncio import async_sessionmaker

        from services import ollama_service
        monkeypatch.setattr(ollama_service, "AsyncSessionLocal", async_sessionmaker(bind=test_engine, expire_on_commit=False))
        await runtime_config.set_many(db_session, {"ia_destination": "local"})
        await db_session.commit()
        assert await ollama_service.destination_en_base() == "local"
        await runtime_config.set_many(db_session, {"ia_bascule_auto": "2026-12-19T09:00:00+00:00"})
        await db_session.commit()
        assert await ollama_service.destination_en_base() == "geco"
        await runtime_config.set_many(db_session, {"geco_bascule_auto": "false"})
        await db_session.commit()
        assert await ollama_service.destination_en_base() == "local"


# ─── Résolution « Auto » ──────────────────────────────────────────────────────

class TestResolution:
    @pytest.mark.asyncio
    async def test_auto_admin_part_sur_geco(self, acteur_admin, liste_geco):
        _regler(geco_modele=GECO, ia_bascule_auto="2026-12-19T09:00:00+00:00")
        resolu = await modeles_externes.resoudre_modele_interactif(None, "rapport")
        assert resolu.est_geco and resolu.nom == GECO

    @pytest.mark.asyncio
    async def test_utilisateur_reste_local(self, acteur_utilisateur, liste_geco):
        _regler(geco_modele=GECO, ia_bascule_auto="2026-12-19T09:00:00+00:00")
        resolu = await modeles_externes.resoudre_modele_interactif(None, "rapport")
        assert not resolu.est_geco

    @pytest.mark.asyncio
    async def test_job_de_fond_toujours_refuse(self, acteur_admin, liste_geco, monkeypatch):
        _regler(geco_modele=GECO, ia_bascule_auto="2026-12-19T09:00:00+00:00")
        monkeypatch.setattr(modeles_externes, "destination_en_base", AsyncMock(return_value="geco"))
        message = await modeles_externes.controle_job("enrichissement", {"model": GECO, "origine": "GECO"})
        assert message and "traitements de fond" in message


# ─── Routes ───────────────────────────────────────────────────────────────────

class TestRoutes:
    @pytest.mark.asyncio
    async def test_destination_dit_le_motif(self, client, acteur_admin):
        _regler(geco_modele=GECO, ia_bascule_auto="2026-12-19T09:00:00+00:00")
        corps = (await client.get("/api/system/ia/destination")).json()
        assert corps["destination"] == "geco" and corps["motif"] == "auto"
        assert corps["depuis"] == "2026-12-19T09:00:00+00:00" and corps["bascule_auto"] is True

    @pytest.mark.asyncio
    async def test_clic_ia_local_pendant_la_bascule(self, client, db_session):
        await runtime_config.set_many(db_session, {"ia_bascule_auto": "2026-12-19T09:00:00+00:00",
                                                   "ia_bascule_releves": "down:2"})
        await db_session.commit()
        r = await client.put("/api/system/config", json={"ia_destination": "local"}, headers=SYNC)
        assert r.status_code == 200
        assert modeles_externes.destination_ia() == "local"
        assert runtime_config.effective("ia_bascule_releves") == REFUS

    @pytest.mark.asyncio
    async def test_interrupteur_valide(self, client):
        r = await client.put("/api/system/config", json={"geco_bascule_auto": "peut-etre"}, headers=SYNC)
        assert r.status_code == 422
        r = await client.put("/api/system/config", json={"geco_bascule_auto": "false"}, headers=SYNC)
        assert r.status_code == 200 and not bascule_geco.active()

    @pytest.mark.asyncio
    async def test_etat_interne_absent_de_la_config(self, client):
        corps = (await client.get("/api/system/config")).json()
        config = corps.get("config", corps)
        assert "ia_bascule_auto" not in config and "geco_bascule_auto" in config


# ─── Voyant des services ──────────────────────────────────────────────────────

@pytest.fixture
def services_fictifs(monkeypatch):
    from routers import system_services
    from services import clamav_service, transcription_service
    from services.tika_service import TikaService
    monkeypatch.setattr(TikaService, "check_health", AsyncMock(return_value=True))
    monkeypatch.setattr(clamav_service, "check_health", AsyncMock(return_value=True))
    monkeypatch.setattr(transcription_service, "is_enabled", lambda: True)
    monkeypatch.setattr(transcription_service, "check_health", AsyncMock(return_value=False))
    monkeypatch.setattr(system_services, "_sonde_ollama", AsyncMock(return_value={
        "etat": "down", "source": "aiguilleur", "libelle": "IA injoignable depuis 3551 min"}))


class TestVoyant:
    @pytest.mark.asyncio
    async def test_pc_game_arrete_et_geco_relaie_aucun_rouge(self, client, services_fictifs, liste_geco):
        _regler(geco_modele=GECO, ia_bascule_auto="2026-12-19T09:00:00+00:00")
        corps = (await client.get("/api/system/services")).json()
        assert corps["ollama"]["etat"] == "geco" and "10:00" in corps["ollama"]["libelle"]
        assert corps["transcription"]["etat"] == "geco"

    @pytest.mark.asyncio
    async def test_sans_bascule_le_rouge_reste(self, client, services_fictifs, liste_geco):
        corps = (await client.get("/api/system/services")).json()
        assert corps["ollama"]["etat"] == "down" and "etat" not in corps["transcription"]

    @pytest.mark.asyncio
    async def test_geco_muet_le_rouge_reste(self, client, services_fictifs, monkeypatch):
        _regler(geco_modele=GECO, ia_bascule_auto="2026-12-19T09:00:00+00:00")
        monkeypatch.setattr(modeles_externes, "lire_externes",
                            AsyncMock(return_value=(modeles_externes.ETAT_INJOIGNABLE, [])))
        corps = (await client.get("/api/system/services")).json()
        assert corps["ollama"]["etat"] == "down"
