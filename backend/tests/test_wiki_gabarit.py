"""
Pré-formatage selon le « Modèle de tuto » du wiki (page BookStack 123) — 26/12/2026.

Deux moitiés : la mise en forme déterministe à la publication (`services/wiki_gabarit.py`,
case « Mettre en forme » de la fenêtre de publication) et la consigne de rédaction du mode
« Tuto wiki » (`wiki.tuto`). BookStack et Ollama SIMULÉS, contenus fictifs.
"""
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from models.job import Job
from services import bookstack_service as bs
from services import prompts, rapport_jobs
from services.modeles_externes import ModeleResolu
from services.wiki_gabarit import mettre_en_forme

BRUT = """Ce tuto explique comment installer un service fictif.

## Prérequis
- Un serveur Docker
- Un nom de domaine

## Installer le conteneur
1. Créer le dossier.
2. Lancer :
```
docker compose up -d
# un commentaire, pas un titre
```
> Astuce : garder une sauvegarde.

# Configurer
> **Note :** le port est [port].
> Note de frais à rendre

## 7) Vérification
Ouvrir l'adresse.
---
## Bonnes pratiques
- Sauvegarder.
"""


class TestMiseEnForme:
    def test_page_conforme_au_modele(self):
        sortie = mettre_en_forme(BRUT, "Installer le service")
        lignes = sortie.splitlines()
        assert lignes[0] == "# Installer le service"
        # Un seul H1 : « # Configurer » devient une section ; « # un commentaire » est DANS le code.
        assert [l for l in lignes if l.startswith("# ")] == ["# Installer le service", "# un commentaire, pas un titre"]
        assert "> **Prérequis**\n> - Un serveur Docker\n> - Un nom de domaine" in sortie
        titres = [l for l in lignes if l.startswith("## ")]
        assert titres == ["## 1. Installer le conteneur", "## 2. Configurer", "## 3. Vérification",
                          "## Bonnes pratiques"]
        # Un séparateur entouré de lignes vides avant chaque section.
        for t in titres:
            assert f"\n\n---\n\n{t}" in sortie, t

    def test_blocs_de_code_langue_ajoutee_contenu_intact(self):
        sortie = mettre_en_forme(BRUT, "T")
        assert "```text\ndocker compose up -d\n# un commentaire, pas un titre\n```" in sortie

    def test_encarts_normalises_et_citations_ordinaires_gardees(self):
        sortie = mettre_en_forme(BRUT, "T")
        assert "> 💡 **Astuce** — garder une sauvegarde." in sortie
        assert "> ℹ️ **Info** — le port est [port]." in sortie
        assert "> Note de frais à rendre" in sortie
        assert "> ⚠️ **Attention** — rien" in mettre_en_forme("> [!WARNING] rien", "T")

    def test_idempotente(self):
        une = mettre_en_forme(BRUT, "Installer le service")
        assert mettre_en_forme(une, "Installer le service") == une

    def test_h1_existant_en_tete_garde(self):
        sortie = mettre_en_forme("# Mon titre\n\nTexte.\n", "Autre titre")
        assert sortie.startswith("# Mon titre\n") and "Autre titre" not in sortie

    def test_pas_de_separateur_sous_le_titre(self):
        sortie = mettre_en_forme("# Titre\n\n## Étape 1 : Démarrer\n\nTexte.\n")
        assert sortie == "# Titre\n\n## 1. Démarrer\n\nTexte.\n"

    def test_bloc_sources_d_un_rapport_conserve(self):
        texte = "Corps.\n\n---\n\n**Sources** *(1 document)* :\n- fiche-fictive.pdf\n"
        sortie = mettre_en_forme(texte, "Rapport")
        assert sortie.endswith("---\n\n**Sources** *(1 document)* :\n- fiche-fictive.pdf\n")

    def test_commentaire_html_intact(self):
        texte = "# T\n\n<!--\n## pas une section\n```\n-->\n\nFin.\n"
        assert "<!--\n## pas une section\n```\n-->" in mettre_en_forme(texte)


# --- Publication -----------------------------------------------------------------------------

PAGE = {"id": 41, "slug": "tuto-fictif", "book_slug": "maison", "book_id": 3}


@pytest_asyncio.fixture
async def client(db_session):
    from database import get_db
    from main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    yield AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()


class TestPublication:
    @pytest.mark.asyncio
    @pytest.mark.parametrize("gabarit", [True, False])
    async def test_case_cochee_seulement(self, client, gabarit):
        creer = AsyncMock(return_value=PAGE)
        with patch.object(bs.BookStackService, "configured", new=True), \
             patch.object(bs.BookStackService, "create_page", creer):
            async with client as c:
                r = await c.post("/api/bookstack/publish", json={
                    "titre": "Tuto fictif", "markdown": BRUT, "book_id": 3, "gabarit_tuto": gabarit})
        assert r.status_code == 200, r.text
        envoye = creer.await_args.kwargs["markdown"]
        if gabarit:
            assert envoye == mettre_en_forme(BRUT, "Tuto fictif")
        else:
            assert envoye == BRUT


# --- Rédaction (mode « Tuto wiki ») ----------------------------------------------------------

class TestRedaction:
    def test_consigne_enregistree(self):
        p = prompts.prompt("wiki.tuto")
        assert p.usage == "rapport" and p.sortie == "texte"
        for morceau in ("> **Prérequis**", "## 1.", "Bonnes pratiques / Maintenance", "N'invente AUCUNE"):
            assert morceau in p.texte, morceau
        assert "wiki.tuto" in rapport_jobs.SYSTEMES_PERMIS

    @pytest.mark.asyncio
    async def test_mode_wiki_mis_en_file_avec_la_consigne(self, client, db_session):
        local = ModeleResolu("ministral-3:14b", explicite=False)
        with patch("routers.generate._resoudre_complet", AsyncMock(return_value=local)):
            async with client as c:
                r = await c.post("/api/generate/report", json={
                    "document_ids": [], "prompt": "Rédige un tuto d'installation.", "mode": "wiki"})
        assert r.status_code == 200, r.text
        job = (await db_session.execute(
            select(Job).where(Job.id == uuid.UUID(r.json()["job_id"])))).scalar_one()
        assert job.parametres["mode"] == "wiki" and job.parametres["systeme_cle"] == "wiki.tuto"

    @pytest.mark.asyncio
    async def test_le_job_envoie_la_consigne_du_tuto(self):
        vu: dict = {}

        async def _gen(prompt, **k):
            vu["system"] = k.get("system")
            yield "# Tuto\n\nTexte."

        ollama = MagicMock()
        ollama.generate_stream = _gen
        ctx = MagicMock()
        ctx.job_id = str(uuid.uuid4())
        ctx.parametres = {"prompt": "Rédige un tuto.", "model": "m", "document_ids": [], "sources": [],
                          "mode": "wiki", "systeme_cle": "wiki.tuto"}
        ctx.cancelled = False
        ctx.report = AsyncMock()
        with patch("services.ollama_service.OllamaService", return_value=ollama), \
             patch.object(rapport_jobs, "_charger_documents", AsyncMock(return_value=[])), \
             patch.object(rapport_jobs, "_persister", AsyncMock()), \
             patch("services.rapport_jobs._archiver_rapport", AsyncMock()):
            await rapport_jobs.handler_rapport(ctx)
        assert vu["system"] == prompts.texte_cadre("wiki.tuto")
