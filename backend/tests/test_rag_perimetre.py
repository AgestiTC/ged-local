"""
Périmètre GED d'un jeton d'automate (plan RAG ouvert aux applis, étape 1, D2) — services/rag_perimetre.py.
Refus par défaut, lieux par préfixe de chemin, catégories qui restreignent, seconde barrière en Python.
"""
import uuid

import pytest

from models.auth import JetonApi, JetonPerimetre
from models.source import USAGE_RANGEMENT, Source
from services import jetons_api, rag_perimetre, search_service
from services.erreurs_metier import Invalide
from services.rag_perimetre import Perimetre


def _smb(hote="nas", base=None, usage="ged"):
    return Source(id=uuid.uuid4(), libelle=f"NAS {hote}", type="smb", hote=hote, chemin_base=base, usage=usage)


class TestFonctionsPures:
    def test_prefixe_source_smb_et_local(self):
        assert rag_perimetre.prefixe_source(_smb()) == "smb://nas"
        assert rag_perimetre.prefixe_source(_smb(base="/docker/")) == "smb://nas/docker"
        assert rag_perimetre.prefixe_source(Source(type="local", chemin_base="/app/documents/nas/")) == "/app/documents/nas"
        assert rag_perimetre.prefixe_source(Source(type="local", chemin_base="")) is None
        assert rag_perimetre.prefixe_source(Source(type="smb", hote=None)) is None

    def test_prefixe_partage(self):
        assert rag_perimetre.prefixe_partage(_smb(), "docker") == "smb://nas/docker"
        assert rag_perimetre.prefixe_partage(_smb(), "/homes/Tom/") == "smb://nas/homes/Tom"
        assert rag_perimetre.prefixe_partage(_smb(), "") is None
        assert rag_perimetre.prefixe_partage(Source(type="local", chemin_base="/x"), "docker") is None

    def test_decouper_partage_et_personnel(self):
        assert rag_perimetre.decouper_partage("abc:docker") == ("abc", "docker")
        assert rag_perimetre.decouper_partage("sans-separateur") == ("", "")
        assert rag_perimetre.personnel("homes") and rag_perimetre.personnel("/homes/Tom")
        assert not rag_perimetre.personnel("docker")


class TestAdmet:
    P = Perimetre(prefixes=("smb://nas/docker",), categories=frozenset())

    def test_vide_refuse_tout(self):
        assert Perimetre().vide
        assert not Perimetre().admet("smb://nas/docker/a.pdf", None)

    def test_frontiere_de_dossier(self):
        assert self.P.admet("smb://nas/docker/compose/a.yml", None)
        assert not self.P.admet("smb://nas/docker2/a.yml", None)     # même début, autre partage
        assert not self.P.admet("smb://nas/docker", None)             # le dossier lui-même n'est pas un document
        assert not self.P.admet(None, None)

    def test_categories_restreignent_insensibles_a_la_casse(self):
        p = Perimetre(prefixes=("smb://nas/docker",), categories=frozenset({"factures"}))
        assert p.admet("smb://nas/docker/f.pdf", "Factures")
        assert not p.admet("smb://nas/docker/f.pdf", "Santé")
        assert not p.admet("smb://nas/docker/f.pdf", None)
        assert not p.admet("smb://nas/homes/Tom/f.pdf", "Factures")   # une catégorie seule n'ouvre pas un lieu

    def test_conditions_sql(self):
        conds, params = Perimetre().conditions_sql()
        assert conds == ["1 = 0"] and params == {}
        p = Perimetre(prefixes=("smb://nas/docker", "/app/documents"), categories=frozenset({"factures", "banque"}))
        conds, params = p.conditions_sql()
        assert "~>=~ :pp0d" in conds[0] and "~<~ :pp1f" in conds[0]
        assert params["pp0d"] == "smb://nas/docker/" and params["pp0f"] == "smb://nas/docker0"
        assert "lower(fm.categorie) IN (:pc0, :pc1)" == conds[1] and params["pc0"] == "banque"

    def test_filtre_sql_de_la_recherche_integre_le_perimetre(self):
        p = Perimetre(prefixes=("smb://nas/docker",), categories=frozenset({"factures"}))
        sql, params = search_service._filtre_sql("d.id", None, None, None, p)
        assert "JOIN metadonnees_ia fm" in sql and "fd.chemin ~>=~ :pp0d" in sql and "lower(fm.categorie)" in sql
        assert params["pc0"] == "factures"
        sql_vide, _ = search_service._filtre_sql("d.id", None, None, None, Perimetre())
        assert "1 = 0" in sql_vide
        assert search_service._filtre_sql("d.id", None, None, None, None) == ("", {})

    def test_fiche(self):
        p = Perimetre(prefixes=("smb://nas/docker",), entrees=(("partage", "x:docker"), ("categorie", "Factures")))
        f = p.fiche()
        assert f["vide"] is False and f["resume"] == {"source": 0, "partage": 1, "categorie": 1}
        assert f["entrees"][0] == {"type": "partage", "valeur": "x:docker"}


async def _jeton(db, portee="lecture") -> JetonApi:
    j = JetonApi(nom=f"appli-{uuid.uuid4().hex[:6]}", empreinte=jetons_api.empreinte(jetons_api.nouveau_jeton()),
                 role="utilisateur", portee=portee)
    db.add(j)
    await db.commit()
    return j


class TestBase:
    @pytest.mark.asyncio
    async def test_charger_compose_lieux_et_categories(self, db_session):
        ged, rangement = _smb(), _smb(hote="nas", usage=USAGE_RANGEMENT)
        db_session.add_all([ged, rangement])
        j = await _jeton(db_session)
        db_session.add_all([
            JetonPerimetre(jeton_id=j.id, type="partage", valeur=f"{ged.id}:docker"),
            JetonPerimetre(jeton_id=j.id, type="source", valeur=str(rangement.id)),   # source du Rangement : ignorée
            JetonPerimetre(jeton_id=j.id, type="source", valeur=str(uuid.uuid4())),   # source disparue : ignorée
            JetonPerimetre(jeton_id=j.id, type="categorie", valeur="Factures"),
        ])
        await db_session.commit()
        p = await rag_perimetre.charger(db_session, j.id)
        assert p.prefixes == ("smb://nas/docker",) and p.categories == frozenset({"factures"})
        assert len(p.entrees) == 4 and not p.vide

    @pytest.mark.asyncio
    async def test_charger_sans_ligne_est_vide(self, db_session):
        j = await _jeton(db_session)
        assert (await rag_perimetre.charger(db_session, j.id)).vide

    @pytest.mark.asyncio
    async def test_remplacer_verifie_puis_ecrit(self, db_session):
        ged = _smb()
        db_session.add(ged)
        j = await _jeton(db_session)
        p = await rag_perimetre.remplacer(db_session, j, [{"type": "partage", "valeur": f"{ged.id}:docker"},
                                                          {"type": "partage", "valeur": f"{ged.id}:docker"},
                                                          {"type": "categorie", "valeur": "Banque"}], "admin-test")
        assert p.prefixes == ("smb://nas/docker",) and len(p.entrees) == 2      # doublon replié
        p2 = await rag_perimetre.remplacer(db_session, j, [], "admin-test")
        assert p2.vide and (await rag_perimetre.charger(db_session, j.id)).vide

    @pytest.mark.asyncio
    @pytest.mark.parametrize("entree", [
        {"type": "dossier", "valeur": "x"}, {"type": "source", "valeur": ""},
        {"type": "source", "valeur": "pas-un-uuid"}, {"type": "partage", "valeur": "sans-separateur"},
    ])
    async def test_remplacer_refuse_l_illisible(self, db_session, entree):
        j = await _jeton(db_session)
        with pytest.raises(Invalide):
            await rag_perimetre.remplacer(db_session, j, [entree], "admin-test")

    @pytest.mark.asyncio
    async def test_remplacer_refuse_source_du_rangement_et_jeton_de_poste(self, db_session):
        rangement = _smb(usage=USAGE_RANGEMENT)
        db_session.add(rangement)
        j = await _jeton(db_session)
        with pytest.raises(Invalide):
            await rag_perimetre.remplacer(db_session, j, [{"type": "source", "valeur": str(rangement.id)}], "a")
        poste = await _jeton(db_session, portee="agent")
        with pytest.raises(Invalide):
            await rag_perimetre.remplacer(db_session, poste, [], "a")
