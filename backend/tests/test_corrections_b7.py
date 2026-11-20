"""
Corrections de métadonnées faites à la main (plan prompts + RAG, étape B7). Données FICTIVES.

Acceptation du plan : un réenrichissement ne défait plus une correction. Plus : une nouvelle version du
fichier ni une règle d'emplacement non plus ; « rendre à l'IA » lève la protection ; les corrections
proches servent d'exemples à l'enrichissement.
"""
import json
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import select

from models.document import Document
from models.metadata import MetadonneeIA
from services import corrections


async def _doc(db, chemin="/fictif/paies/2024/janvier.pdf", **meta) -> tuple[Document, MetadonneeIA | None]:
    d = Document(chemin=chemin, nom=chemin.rsplit("/", 1)[-1], extension="pdf", hash_sha256=uuid.uuid4().hex,
                 statut="enriched", texte_extrait="Texte fictif.")
    db.add(d)
    await db.flush()
    m = None
    if meta:
        m = MetadonneeIA(document_id=d.id, entites={}, **meta)
        db.add(m)
        await db.flush()
    return d, m


async def _meta(db, doc_id) -> MetadonneeIA | None:
    db.expire_all()
    return (await db.execute(select(MetadonneeIA).where(MetadonneeIA.document_id == doc_id))).scalar_one_or_none()


def _ollama(reponse: dict):
    o = MagicMock()
    o.generate = AsyncMock(return_value=json.dumps(reponse))
    return o


async def _enrichir(db, doc, reponse: dict):
    from services.extraction import ExtractionService
    ollama = _ollama(reponse)
    with patch("services.runtime_config.model_candidates", new=AsyncMock(return_value=["modele-fictif"])):
        assert await ExtractionService(None, ollama, None)._enrich(doc, "Texte fictif.", db) is True
    return ollama.generate.await_args.args[0]   # prompt envoyé


IA = {"categorie": "contrat", "sous_categorie": "travail", "tags": ["ia-tag"], "resume": "Résumé de l'IA.",
      "langue": "fr", "mots_cles": ["ia"], "entites": {"personnes": []}}


# ─── Marquage par la fiche document ──────────────────────────────────────────────────────────────

class TestRoute:
    @pytest.mark.asyncio
    async def test_chaque_champ_corrige_est_marque_et_date(self, client, db_session):
        d, _ = await _doc(db_session, categorie="note", tags=["a"])
        await db_session.commit()
        r = await client.patch(f"/api/documents/{d.id}/metadata",
                               json={"tags": ["perso"], "categorie": "facture", "sous_categorie": "électricité"})
        assert r.status_code == 200
        corps = r.json()
        assert corps["corrige_main"] == ["categorie", "sous_categorie", "tags"]
        assert corps["corrige_le"]
        m = await _meta(db_session, d.id)
        assert m.categorie_manuelle is True and m.tags == ["perso"]

    @pytest.mark.asyncio
    async def test_rendre_a_l_ia_leve_la_marque_et_garde_la_valeur(self, client, db_session):
        d, _ = await _doc(db_session, categorie="facture", tags=["perso"], categorie_manuelle=True,
                          champs_manuels=["categorie", "tags"])
        await db_session.commit()
        r = await client.patch(f"/api/documents/{d.id}/metadata", json={"rendre_a_ia": ["categorie"]})
        assert r.json()["corrige_main"] == ["tags"]
        m = await _meta(db_session, d.id)
        assert m.categorie == "facture" and m.categorie_manuelle is False

    @pytest.mark.asyncio
    async def test_un_champ_inconnu_a_rendre_est_refuse(self, client, db_session):
        d, _ = await _doc(db_session, categorie="note")
        await db_session.commit()
        r = await client.patch(f"/api/documents/{d.id}/metadata", json={"rendre_a_ia": ["langue"]})
        assert r.status_code == 422

    @pytest.mark.asyncio
    async def test_la_liste_proposee_finit_par_autre(self, client):
        corps = (await client.get("/api/search/categories")).json()
        assert corps["liste"][0] == "contrat" and corps["liste"][-1] == "autre"


# ─── Réenrichissement ────────────────────────────────────────────────────────────────────────────

class TestReenrichissement:
    @pytest.mark.asyncio
    async def test_les_champs_corriges_restent_l_ia_remplit_le_reste(self, db_session):
        d, m = await _doc(db_session, categorie="facture", sous_categorie="eau", tags=["perso"],
                          resume="Mon résumé.", categorie_manuelle=True,
                          champs_manuels=["categorie", "sous_categorie", "tags", "resume"])
        await _enrichir(db_session, d, IA)
        m = await _meta(db_session, d.id)
        assert (m.categorie, m.sous_categorie, m.tags, m.resume) == ("facture", "eau", ["perso"], "Mon résumé.")
        assert m.langue == "fr" and m.mots_cles == ["ia"]   # non corrigés : ceux de l'IA

    @pytest.mark.asyncio
    async def test_sans_correction_l_ia_remplace_comme_avant(self, db_session):
        d, m = await _doc(db_session, categorie="note", tags=["dossier"], resume="Ancien.")
        await _enrichir(db_session, d, IA)
        m = await _meta(db_session, d.id)
        assert m.categorie == "contrat" and m.resume == "Résumé de l'IA."
        assert "dossier" in m.tags and "ia-tag" in m.tags   # étiquettes non corrigées : fusion habituelle


# ─── Nouvelle version du fichier ─────────────────────────────────────────────────────────────────

class TestNouvelleVersion:
    @pytest.mark.asyncio
    async def test_les_corrections_survivent_le_reste_part(self, db_session, tmp_path):
        from services.extraction import ExtractionService
        d, _ = await _doc(db_session, categorie="facture", tags=["perso"], resume="Résumé IA ancien.",
                          categorie_manuelle=True, champs_manuels=["categorie", "tags"])
        fichier = tmp_path / "janvier.pdf"
        fichier.write_bytes(b"contenu fictif v2")
        await ExtractionService(None, None, None)._update_version(d, "b" * 64, fichier, db_session)
        m = await _meta(db_session, d.id)
        assert (m.categorie, m.tags, m.resume) == ("facture", ["perso"], None)
        assert corrections.manuels(m) == {"categorie", "tags"}

    @pytest.mark.asyncio
    async def test_sans_correction_la_fiche_part_comme_avant(self, db_session, tmp_path):
        from services.extraction import ExtractionService
        d, _ = await _doc(db_session, categorie="note", tags=["a"])
        fichier = tmp_path / "janvier.pdf"
        fichier.write_bytes(b"contenu fictif v2")
        await ExtractionService(None, None, None)._update_version(d, "b" * 64, fichier, db_session)
        assert await _meta(db_session, d.id) is None


# ─── Règle de classement d'emplacement ───────────────────────────────────────────────────────────

class TestRegle:
    @pytest.mark.asyncio
    async def test_une_regle_fixe_ne_defait_pas_une_correction(self, db_session):
        from models.regle_classement import RegleClassement
        from services import regles_classement
        d, _ = await _doc(db_session, categorie="facture", tags=["perso"], categorie_manuelle=True,
                          champs_manuels=["categorie", "tags"])
        regle = RegleClassement(libelle="Règle fictive", prefixe_chemin="/fictif", classement="fixe",
                                categorie="documentation technique", tags=["regle"])
        await regles_classement.appliquer(db_session, d, regle)
        m = await _meta(db_session, d.id)
        assert m.categorie == "facture" and m.tags == ["perso"]


# ─── Exemples pour l'enrichissement ──────────────────────────────────────────────────────────────

class TestExemples:
    def test_le_plus_proche_d_abord(self):
        corr = [{"nom": "loin.pdf", "chemin": "/fictif/autre/loin.pdf", "extension": "pdf"},
                {"nom": "voisin.docx", "chemin": "/fictif/paies/2024/voisin.docx", "extension": "docx"},
                {"nom": "cousin.pdf", "chemin": "/fictif/paies/2023/cousin.pdf", "extension": "pdf"},
                {"nom": "frere.pdf", "chemin": "/fictif/paies/2024/frere.pdf", "extension": "pdf"}]
        noms = [c["nom"] for c in corrections.choisir_exemples("/fictif/paies/2024/janvier.pdf", "pdf", corr)]
        assert noms == ["frere.pdf", "voisin.docx", "cousin.pdf"]

    def test_format(self):
        assert corrections.formater_exemples([
            {"nom": "a.pdf", "categorie": "facture", "sous_categorie": "eau", "tags": ["x", "y"]},
            {"nom": "b.pdf", "categorie": "note", "sous_categorie": None, "tags": []},
        ]) == "- « a.pdf » → catégorie : facture (eau) ; étiquettes : x, y\n- « b.pdf » → catégorie : note"

    @pytest.mark.asyncio
    async def test_les_corrections_proches_sont_montrees_a_l_ia(self, db_session):
        await _doc(db_session, "/fictif/paies/2024/fevrier.pdf", categorie="finances", sous_categorie="paie",
                   tags=["salaire"], categorie_manuelle=True, champs_manuels=["categorie", "tags"])
        await _doc(db_session, "/fictif/paies/2024/mars.pdf", categorie="note")   # non corrigé : pas d'exemple
        d, _ = await _doc(db_session)
        prompt = await _enrichir(db_session, d, IA)
        assert "corrigé le classement à la main" in prompt
        assert "- « fevrier.pdf » → catégorie : finances ; étiquettes : salaire" in prompt
        assert "mars.pdf" not in prompt
        assert prompt.index("fevrier.pdf") < prompt.index("Nom du fichier : janvier.pdf")

    @pytest.mark.asyncio
    async def test_sans_correction_le_prompt_ne_change_pas(self, db_session):
        d, _ = await _doc(db_session)
        prompt = await _enrichir(db_session, d, IA)
        assert "corrigé le classement à la main" not in prompt


class TestEntitesAbsentes:
    @pytest.mark.asyncio
    async def test_une_reponse_sans_entites_ecrit_un_objet_vide(self, db_session):
        # Le JSON `null` est refusé par le déclencheur de recherche sous PostgreSQL : tout l'enrichissement
        # échouait (constaté sur pile jetable le 20/11/2026).
        d, _ = await _doc(db_session)
        await _enrichir(db_session, d, {k: v for k, v in IA.items() if k != "entites"})
        assert (await _meta(db_session, d.id)).entites == {}
