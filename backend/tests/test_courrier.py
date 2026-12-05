"""
Courrier / mail — la tuile de Créer qui rédige sans document (25/11/2026)
=========================================================================
Écrire un courrier passait par « Rapport rédigé », bloqué sur « Sélectionnez des documents ». La tuile
« Courrier / mail » passe par le job `rapport` avec ses propres consignes. Vérifié ici : la demande
mise en forme (expéditeur depuis « Vos coordonnées », repères pour ce qui manque), le modèle « Auto »
qui reste LOCAL même en mode GECO, le job (consigne système, titre, pas de bloc « Sources »).
Personnes et adresses FICTIVES.
"""
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from models.job import Job
from services import courrier, prompts, rapport_jobs
from services.modeles_externes import ORIGINE_GECO, ModeleResolu

PROFIL = {"profil_nom": "Camille Exemple", "profil_adresse": "1 rue des Tests",
          "profil_code_postal": "75000", "profil_ville": "Paris", "profil_telephone": "01 00 00 00 00",
          "profil_email": "camille@exemple.test"}


class TestConsigne:
    def test_expediteur_depuis_vos_coordonnees(self):
        assert courrier.expediteur(PROFIL).splitlines() == [
            "Camille Exemple", "1 rue des Tests", "75000 Paris", "Tél. : 01 00 00 00 00", "camille@exemple.test"]

    def test_sans_coordonnees_un_repere_pas_une_invention(self):
        assert courrier.expediteur({}) == "[nom de l'expéditeur]"

    def test_la_demande_est_mise_en_forme(self):
        texte = courrier.consigne("courrier", "Service RH, Société Fictive", "Aménagement d'horaires",
                                  "formel", "Demander une heure par jour.", PROFIL)
        assert "lettre complète" in texte
        assert "Camille Exemple" in texte and "75000 Paris" in texte
        assert "Destinataire : Service RH, Société Fictive" in texte
        assert "Objet : Aménagement d'horaires" in texte
        assert "vouvoiement" in texte
        assert texte.rstrip().endswith("Demander une heure par jour.")

    def test_un_mail_n_a_ni_adresse_ni_date_en_tete(self):
        texte = courrier.consigne("mail", "", "", "cordial", "Remercier.", PROFIL)
        assert "un mail" in texte and "Pas d'adresse postale" in texte
        assert "Destinataire : [à préciser]" in texte and "Objet : [à préciser]" in texte

    def test_valeurs_inattendues_retombent_sur_le_defaut(self):
        texte = courrier.consigne("fax", "X", "Y", "sarcastique", "Z", PROFIL)
        assert "lettre complète" in texte and "vouvoiement" in texte

    def test_titre_de_l_historique(self):
        assert courrier.titre("mail", "Relance facture", "") == "Mail — Relance facture"
        assert courrier.titre("courrier", "", "Mairie") == "Courrier — à Mairie"
        assert courrier.titre("courrier", "", "") == "Courrier — sans objet"

    def test_consignes_au_registre(self):
        """Modifiables dans Paramètres › Prompts, comme les autres consignes."""
        assert prompts.prompt("courrier.systeme").usage == "rapport"
        assert "N'invente AUCUN fait" in prompts.texte("courrier.systeme")


# ─── Route : POST /api/generate/report, mode « courrier » ─────────────────────────────

@pytest_asyncio.fixture
async def client(db_session):
    from database import get_db
    from main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    yield AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()


async def _job(db_session, job_id: str) -> Job:
    return (await db_session.execute(select(Job).where(Job.id == uuid.UUID(job_id)))).scalar_one()


class TestRoute:
    @pytest.mark.asyncio
    async def test_courrier_sans_document_mis_en_file(self, client, db_session):
        local = ModeleResolu("ministral-3:14b", explicite=False)
        with patch("routers.generate._auto_local", AsyncMock(return_value=local)), \
             patch("routers.generate._resoudre_complet", AsyncMock()) as complet, \
             patch("services.courrier.lire_profil", return_value=PROFIL):
            async with client as c:
                r = await c.post("/api/generate/report", json={
                    "document_ids": [], "prompt": "Demander une heure par jour.", "mode": "courrier",
                    "courrier": {"genre": "courrier", "destinataire": "Service RH", "objet": "Horaires",
                                 "ton": "formel"}})
        assert r.status_code == 200, r.text
        assert r.json()["model"] == "ministral-3:14b"
        complet.assert_not_awaited()            # « Auto » : jamais la résolution qui peut choisir GECO
        p = (await _job(db_session, r.json()["job_id"])).parametres
        assert p["mode"] == "courrier" and p["systeme_cle"] == "courrier.systeme"
        assert p["titre"] == "Courrier — Horaires"
        assert "Destinataire : Service RH" in p["prompt"] and "Camille Exemple" in p["prompt"]

    @pytest.mark.asyncio
    async def test_un_modele_choisi_explicitement_suit_les_regles_habituelles(self, client):
        geco = ModeleResolu("geco/modele-fictif", origine=ORIGINE_GECO)
        with patch("routers.generate._resoudre_complet", AsyncMock(return_value=geco)) as complet, \
             patch("routers.generate._auto_local", AsyncMock()) as auto, \
             patch("services.courrier.lire_profil", return_value=PROFIL):
            async with client as c:
                r = await c.post("/api/generate/report", json={
                    "document_ids": [], "prompt": "Remercier.", "mode": "courrier",
                    "model": "geco/modele-fictif", "courrier": {"genre": "mail"}})
        assert r.status_code == 200, r.text
        complet.assert_awaited_once_with("geco/modele-fictif")
        auto.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_genre_inconnu_refuse(self, client):
        async with client as c:
            r = await c.post("/api/generate/report", json={
                "document_ids": [], "prompt": "x", "mode": "courrier", "courrier": {"genre": "fax"}})
        assert r.status_code == 422


class TestAutoLocal:
    @pytest.mark.asyncio
    async def test_auto_reste_local_meme_en_mode_geco(self):
        """« Auto » du courrier ne passe PAS par la résolution interactive (qui choisit GECO en mode GECO)."""
        from routers import generate
        with patch("services.runtime_config.model_for", return_value="ministral-3:14b"), \
             patch("services.runtime_config.model_candidates", AsyncMock(return_value=["ministral-3:14b"])), \
             patch("services.modeles_externes.resoudre_modele_interactif", AsyncMock()) as interactif:
            res = await generate._resoudre_courrier(None)
        assert res.nom == "ministral-3:14b" and not res.est_geco
        interactif.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_defaut_geco_refuse(self):
        from fastapi import HTTPException

        from routers import generate
        with patch("services.runtime_config.model_for", return_value="geco/x"):
            with pytest.raises(HTTPException) as e:
                await generate._auto_local("rapport")
        assert e.value.status_code == 400


# ─── Job : consigne système, titre, pas de bloc « Sources » ───────────────────────────

def _ctx(**params) -> MagicMock:
    ctx = MagicMock()
    ctx.job_id = str(uuid.uuid4())
    ctx.parametres = {"prompt": "Rédige une lettre.", "model": "m", "document_ids": [], "sources": [], **params}
    ctx.cancelled = False
    ctx.report = AsyncMock()
    return ctx


def _ollama(capture: dict):
    async def _gen(prompt, **k):
        capture["system"] = k.get("system")
        yield "Madame, Monsieur,\n\nCorps."
    o = MagicMock()
    o.generate_stream = _gen
    return o


class TestJob:
    @pytest.mark.asyncio
    async def test_un_courrier_n_emporte_pas_la_liste_des_sources(self):
        vu: dict = {}
        ctx = _ctx(mode="courrier", systeme_cle="courrier.systeme", titre="Courrier — Horaires",
                   sources=[{"id": "1", "nom": "certificat-fictif.pdf"}])
        with patch("services.ollama_service.OllamaService", return_value=_ollama(vu)), \
             patch.object(rapport_jobs, "_charger_documents", AsyncMock(return_value=[])), \
             patch.object(rapport_jobs, "_persister", AsyncMock()), \
             patch("services.rapport_jobs._archiver_rapport", AsyncMock()) as archiver:
            res = await rapport_jobs.handler_rapport(ctx)
        assert "certificat-fictif.pdf" not in res["rapport"]
        assert vu["system"] == prompts.texte_cadre("courrier.systeme")
        assert archiver.await_args.args[0] == "Courrier — Horaires"
        assert archiver.await_args.args[1] == "courrier"

    @pytest.mark.asyncio
    async def test_une_cle_systeme_hors_liste_est_ignoree(self):
        vu: dict = {}
        with patch("services.ollama_service.OllamaService", return_value=_ollama(vu)), \
             patch.object(rapport_jobs, "_charger_documents", AsyncMock(return_value=[])), \
             patch.object(rapport_jobs, "_persister", AsyncMock()), \
             patch("services.rapport_jobs._archiver_rapport", AsyncMock()):
            await rapport_jobs.handler_rapport(_ctx(systeme_cle="qa.extraire"))
        assert vu["system"] == prompts.texte_cadre("rapport.systeme")


class TestVosCoordonnees:
    @pytest.mark.asyncio
    async def test_les_coordonnees_sont_enregistrees(self, client):
        """Avant le 25/11/2026, `set_many` ignorait les clés `profil_*` : « Enregistré », rien de gardé."""
        from services import runtime_config
        async with client as c:
            r = await c.put("/api/system/config", json={"profil_nom": "Camille Exemple", "profil_ville": "Paris"})
            assert r.status_code == 200
            lu = (await c.get("/api/system/config")).json()["config"]
        assert lu["profil_nom"]["valeur"] == "Camille Exemple"
        assert courrier.lire_profil()["profil_ville"] == "Paris"
        runtime_config._overrides.pop("profil_nom", None)
        runtime_config._overrides.pop("profil_ville", None)
