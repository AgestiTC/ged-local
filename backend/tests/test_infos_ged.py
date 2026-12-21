"""Filtres « Année » et « Lieu » de la GED, lieu et évènement dans la recherche (plan métadonnées en masse, étape 6).
Le SQL propre à PostgreSQL (index de mots) est vérifié sur une vraie base à la livraison."""
import importlib
import uuid
from datetime import date, datetime
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from models.document import Document
from models.document_infos import DocumentInfos
from services import infos_ged as ig
from services import search_service as rech
from services.infos_ged import FiltreInfos


@pytest_asyncio.fixture
async def client(db_session):
    from database import get_db
    from main import app

    async def _db():
        yield db_session

    app.dependency_overrides[get_db] = _db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


async def _photo(db, nom, **infos):
    d = Document(id=uuid.uuid4(), chemin=f"smb://nas/photo/{nom}", nom=nom, extension="jpg", hash_sha256=nom, statut="catalogued")
    db.add(d)
    await db.flush()
    if infos:
        db.add(DocumentInfos(document_id=d.id, **infos))
    await db.commit()
    return d


def _date(a, m=1, j=1, etat="posee"):
    return {"date_valeur": date(a, m, j), "date_precision": "jour", "date_source": "exif", "date_etat": etat}


def _lieu(nom, pays="France", etat="posee"):
    return {"lieu_valeur": nom, "lieu_pays": pays, "lieu_source": "gps", "lieu_etat": etat}


@pytest_asyncio.fixture
async def photos(db_session):
    db = db_session
    return {
        "matin": await _photo(db, "matin.jpg", **_date(2019, 7, 14), **_lieu("Quiberon"), prise_le=datetime(2019, 7, 14, 9)),
        "soir": await _photo(db, "soir.jpg", **_date(2019, 7, 14), **_lieu("Quiberon"), prise_le=datetime(2019, 7, 14, 21)),
        "reveillon": await _photo(db, "reveillon.jpg", **_date(2019, 12, 31), **_lieu("London", "Royaume-Uni")),
        "canada": await _photo(db, "canada.jpg", **_date(2020), **_lieu("London", "Canada")),
        "doute": await _photo(db, "doute.jpg", **_date(2019, etat="proposee"), **_lieu("Quiberon", etat="proposee"),
                              evenement_valeur="Bretagne", evenement_etat="proposee", latitude=47.48, longitude=-3.12),
        "refus": await _photo(db, "refus.jpg", **_date(2019, etat="refusee")),
        "rien": await _photo(db, "rien.jpg"),
    }


async def _noms(client, **p):
    r = await client.get("/api/documents", params=p)
    assert r.status_code == 200, r.text
    assert r.json()["total"] == len(r.json()["documents"]) and not r.json()["total_approx"]
    return [d["nom"] for d in r.json()["documents"]]


@pytest.mark.asyncio
async def test_la_liste_filtree_dans_l_ordre_de_prise_de_vue(client, photos):
    assert await _noms(client, annee=2019) == ["reveillon.jpg", "soir.jpg", "matin.jpg"]
    assert await _noms(client, lieu="Quiberon") == ["soir.jpg", "matin.jpg"]
    assert await _noms(client, lieu="London", pays="Canada") == ["canada.jpg"]
    assert await _noms(client, annee=2019, lieu="London", pays="Royaume-Uni") == ["reveillon.jpg"]
    assert await _noms(client, annee=2020, lieu="Quiberon") == []
    assert len(await _noms(client)) == 7


@pytest.mark.asyncio
async def test_la_liste_dit_ce_qui_est_connu(client, photos):
    docs = {d["nom"]: d["infos"] for d in (await client.get("/api/documents")).json()["documents"]}
    assert docs["matin.jpg"] == {"date": "2019-07-14", "precision": "jour", "lieu": "Quiberon", "pays": "France"}
    assert docs["doute.jpg"] is docs["refus.jpg"] is docs["rien.jpg"] is None


@pytest.mark.asyncio
async def test_une_annee_impossible_est_refusee(client, photos):
    assert (await client.get("/api/documents", params={"annee": 0})).status_code == 422


@pytest.mark.asyncio
async def test_les_choix_se_comptent_l_un_avec_l_autre(client, photos):
    async def choix(**p):
        r = (await client.get("/api/documents/filtres", params=p)).json()
        return [(a["annee"], a["nb"]) for a in r["annees"]], {(x["lieu"], x["pays"]): x["nb"] for x in r["lieux"]}

    quiberon, londres, london = ("Quiberon", "France"), ("London", "Royaume-Uni"), ("London", "Canada")
    assert await choix() == ([(2020, 1), (2019, 3)], {quiberon: 2, londres: 1, london: 1})
    assert await choix(annee=2019) == ([(2020, 1), (2019, 3)], {quiberon: 2, londres: 1})
    assert await choix(lieu="London", pays="Canada") == ([(2020, 1)], {quiberon: 2, londres: 1, london: 1})


@pytest.mark.asyncio
async def test_la_fiche_dit_ce_qui_reste_a_valider(client, photos):
    async def detail(cle):
        return (await client.get(f"/api/documents/{photos[cle].id}")).json()["infos_detail"]

    d = await detail("doute")
    assert d["lieu"] == {"valeur": "Quiberon", "pays": "France", "connue": False}
    assert d["evenement"] == {"valeur": "Bretagne", "connue": False} and d["position"] == [47.48, -3.12]
    assert (await detail("matin"))["date"] == {"valeur": "2019-07-14", "precision": "jour", "connue": True}
    assert await detail("refus") is None and await detail("rien") is None


# ─── La recherche ─────────────────────────────────────────────────────────────────────────
def test_l_index_et_la_recherche_ont_la_meme_expression():
    migration = importlib.import_module("migrations.0027_infos_cherchables")
    assert migration.EXPRESSION == ig.MOTS_SQL
    assert len(ig._AVEC) == len(ig._SANS)


@pytest.mark.parametrize("q, attendu", [
    ("photos de Quiberon en 2019", "de quiberon en 2019"), ("Hyères", "hyeres"), ("Saint-Malo", "saint malo"),
    ("Sacré-Cœur", "sacre coeur"), ("2019", None), ("photos 2019", None), ("photos", None), ("  ?! ", None),
])
def test_mots_cherches(q, attendu):
    assert ig.mots_cherches(q) == attendu


def test_le_filtre_descend_dans_le_sql_en_parametres():
    sql, p = rech._filtre_sql("d.id", None, "jpg", FiltreInfos(2019, "L'Haÿ'; DROP", "France"))
    assert "fd.id IN (SELECT fi.document_id FROM documents_infos fi WHERE" in sql and "DROP" not in sql
    assert p == {"f_ext": "jpg", "f_du": date(2019, 1, 1), "f_au": date(2019, 12, 31), "f_lieu": "L'Haÿ'; DROP", "f_pays": "France"}
    assert rech._filtre_sql("d.id", None, None, FiltreInfos()) == ("", {})


def _signaux(**listes):
    return [patch(f"services.search_service._recherche_{n}", AsyncMock(return_value=listes.get(n, [])))
            for n in ("fulltext", "semantique", "nom", "meta_ou", "infos")]


async def _chercher(client, signaux, **p):
    for s in signaux:
        s.start()
    try:
        return (await client.get("/api/search", params={"q": "Quiberon", **p})).json()
    finally:
        for s in signaux:
            s.stop()


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["hybrid", "text"])
async def test_une_photo_trouvee_par_son_lieu_est_pertinente(client, photos, mode):
    """Sa description par l'IA peut ne pas parler de Quiberon : un cosinus bas ne l'écarte pas."""
    photo, autre = photos["matin"], photos["rien"]
    with patch("services.search_service._cosinus_pour", AsyncMock(return_value={str(photo.id): 0.4})):
        r = await _chercher(client, _signaux(infos=[(photo, None, 1.0)], semantique=[(autre, None, 0.3)]), type=mode)
    vus = {x["nom"]: x for x in r["resultats"]}
    assert vus["matin.jpg"]["pertinent"] and vus["matin.jpg"]["infos"]["lieu"] == "Quiberon"
    assert "rien.jpg" not in vus or not vus["rien.jpg"]["pertinent"]


@pytest.mark.asyncio
async def test_les_filtres_vont_a_tous_les_signaux(client, photos):
    signaux = _signaux()
    mocks = [s.new for s in signaux]
    await _chercher(client, signaux, annee=2019, lieu="Quiberon", pays="France")
    assert [m.await_args.kwargs["infos"] for m in mocks] == [FiltreInfos(2019, "Quiberon", "France")] * 5


@pytest.mark.asyncio
async def test_les_questions_a_l_ia_ne_cherchent_pas_les_photos_par_leur_lieu(client, photos):
    signaux = _signaux()
    infos = signaux[-1].new
    await _chercher(client, signaux, sans_docs_wiki=True)
    assert not infos.await_count
    await _chercher(client, signaux)
    assert infos.await_count == 1
