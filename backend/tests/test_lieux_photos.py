"""Lieu des photos (plan métadonnées en masse, étape 5) : communes hors ligne, photos voisines, noms de dossiers. Aucun réseau."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from models.document import Document
from models.document_infos import DocumentInfos
from services.rangement import lieux_photos as lx
from services.rangement.communes import Communes, Lieu, cle
from services.rangement.infos_documents import Valeur

JOUR = datetime(2026, 12, 21, tzinfo=timezone.utc)
MIDI = datetime(2019, 7, 14, 12)
RACINE = "smb://nas/homes/Tom/Photos"
QUIBERON, PESSAC = (47.484167, -3.119722), (44.8056, -0.6308)


@pytest.fixture(scope="module")
def communes():
    return Communes()


# ─── Une position ─────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("position, attendu", [
    (QUIBERON, ("Quiberon", "France")), (PESSAC, ("Pessac", "France")),           # le village le plus proche dirait Mérignac
    ((48.8584, 2.2945), ("Paris", "France")), ((-21.0, 55.28), ("Saint-Paul", "France")),
    ((43.7384, 7.4246), ("Monaco", "Monaco")), ((48.5725, 7.815), ("Kehl", "Allemagne")),
    ((41.3874, 2.1686), ("Barcelona", "Espagne")), ((51.5443, -0.1537), ("London", "Royaume-Uni")),                               # le quartier de Chalk Farm
    ((-33.8568, 151.2153), ("Sydney", "Australie")), ((46.2044, 6.1432), ("Geneva", "Suisse")),
    ((47.462, -3.105), ("Quiberon", "France")),                                    # en bateau, à 1 km du port
    ((46.0, -20.0), None), ((89.9, 10.0), None), ((-90.0, 180.0), None), ((0.0, -180.0), None),
])
def test_la_commune_d_une_position(communes, position, attendu):
    assert communes.lieu(*position) == attendu


@pytest.mark.parametrize("nom, attendu", [
    ("quiberon", "Quiberon"), ("SAINT ETIENNE", "Saint-Étienne"), ("Annecy", "Annecy"), ("Saint-Malo", "Saint-Malo"),
    ("La Montagne", None), ("Orange", None), ("Eu", None), ("Bretagne", None), ("Noël", None), ("", None),
])
def test_une_commune_par_son_nom(communes, nom, attendu):
    assert communes.nommee(nom) == (attendu and Lieu(attendu, "France"))


def test_cle():
    assert cle("Cœuvres-et-Valsery") == "coeuvres et valsery"


@pytest.mark.parametrize("dossier, attendu", [
    ("vacances hyeres aout 2007", "Hyères"), ("Sainte-maxime-athmle/STORIES", "Sainte-Maxime"), ("Paris 12-2006", "Paris"),
    ("2010 Saint-Pierre-Quiberon", "Saint-Pierre-Quiberon"), ("Jardin Le Doubs", None), ("CC Plaine Saone", None),
    ("2019-07 Quiberon", "Quiberon"), ("2019 Quiberon/DCIM", "Quiberon"), ("2019 Week-end à Annecy", "Annecy"),
    ("2019 Mariage - Saint-Malo", "Saint-Malo"), ("2019 Noël (Rennes)", "Rennes"), ("2019 Annecy - Rennes", None),
    ("2019 Vacances en Bretagne", None), ("quiberon", "Quiberon"), ("Annecy/Rennes", "Rennes"), ("2019 Anniversaire à la maison", None), ("2019", None),
])
def test_la_commune_d_un_dossier(communes, dossier, attendu):
    lieu = lx.commune_du_dossier(f"{RACINE}/{dossier}/a.jpg", communes)
    assert (lieu and lieu.commune) == attendu


# ─── Un dossier ───────────────────────────────────────────────────────────────────────────
def _photo(i, position=(None, None), minutes=None):
    return SimpleNamespace(id=i, latitude=position[0], longitude=position[1],
                           prise_le=None if minutes is None else MIDI + timedelta(minutes=minutes))


def test_les_voisines(communes):
    photos = [_photo("gps", QUIBERON, 0), _photo("proche", minutes=90), _photo("avant", minutes=-119), _photo("loin", minutes=121),
              _photo("sans_heure"), _photo("gps2", PESSAC, 600), _photo("gps3", QUIBERON, 660), _photo("entre", minutes=630)]
    r = lx.situer(photos, f"{RACINE}/Divers/a.jpg", JOUR, communes)
    assert r["gps"] == (Valeur("Quiberon", "gps", "posee"), "France")
    assert r["proche"] == r["avant"] == (Valeur("Quiberon", "voisines", "proposee"), "France")
    assert r["loin"] is r["sans_heure"] is r["entre"] is None              # « entre » : deux communes possibles
    r = lx.situer(photos, f"{RACINE}/2019 Annecy/a.jpg", JOUR, communes)
    assert r["loin"] == r["sans_heure"] == (Valeur("Annecy", "dossier", "proposee"), "France")
    assert r["proche"][0].source == "voisines" and r["entre"] is None      # le doute ne se tranche pas par le dossier


def test_une_horloge_jamais_reglee_ne_rapproche_rien(communes):
    zero = datetime(1980, 1, 1)
    photos = [SimpleNamespace(id=1, latitude=QUIBERON[0], longitude=QUIBERON[1], prise_le=zero),
              SimpleNamespace(id=2, latitude=None, longitude=None, prise_le=zero)]
    assert lx.situer(photos, f"{RACINE}/a.jpg", JOUR, communes)[2] is None


# ─── En base ──────────────────────────────────────────────────────────────────────────────
@pytest.fixture
async def fabrique(test_engine):
    f = async_sessionmaker(bind=test_engine, expire_on_commit=False, autoflush=False)

    async def vider():
        async with f() as db:
            for t in (DocumentInfos, Document):
                await db.execute(t.__table__.delete())
            await db.commit()
    await vider()
    yield f
    await vider()


async def _ajouter(f, chemin, **infos):
    async with f() as db:
        d = Document(nom=chemin.rsplit("/", 1)[-1], chemin=chemin, extension="jpg", hash_sha256=chemin[-60:], statut="catalogued")
        db.add(d)
        await db.flush()
        db.add(DocumentInfos(document_id=d.id, **{"entete_lu_le": JOUR, **infos}))
        await db.commit()
        return d.id


async def _completer(f, prefixe=None):
    return dict(await lx.completer(f, ("jpg",), lambda c: "/music/" in c, JOUR, prefixe))


async def test_seules_les_differences_s_ecrivent(fabrique):
    ou = dict(latitude=QUIBERON[0], longitude=QUIBERON[1], prise_le=MIDI)
    d = f"{RACINE}/2019 Annecy"
    ids = {
        "gps": await _ajouter(fabrique, f"{d}/a.jpg", **ou),
        "voisine": await _ajouter(fabrique, f"{d}/b.jpg", prise_le=MIDI),
        "dossier": await _ajouter(fabrique, f"{d}/c.jpg"),
        "main": await _ajouter(fabrique, f"{d}/d.jpg", **ou, lieu_valeur="Carnac", lieu_source="main", lieu_etat="posee"),
        "validee": await _ajouter(fabrique, f"{d}/e.jpg", lieu_valeur="Vannes", lieu_source="voisines", lieu_etat="posee"),
        "refusee": await _ajouter(fabrique, f"{d}/f.jpg", lieu_valeur="Annecy", lieu_source="dossier", lieu_etat="refusee"),
        "perimee": await _ajouter(fabrique, f"{RACINE}/Tri/g.jpg", lieu_valeur="Vannes", lieu_pays="France",
                                  lieu_source="dossier", lieu_etat="proposee"),
        "pas_lue": await _ajouter(fabrique, f"{d}/h.jpg", entete_lu_le=None),
        "pochette": await _ajouter(fabrique, "smb://nas/music/2019 Annecy/i.jpg"),
    }

    async def lieux():
        async with fabrique() as db:
            r = {}
            for nom, i in ids.items():
                x = await db.get(DocumentInfos, i)
                r[nom] = (x.lieu_valeur, x.lieu_pays, x.lieu_source, x.lieu_etat)
            return r

    assert await _completer(fabrique, f"{RACINE}/Tri") == {"lieu_retire": 1}
    assert await _completer(fabrique) == {"lieu_gps": 1, "lieu_voisines": 1, "lieu_dossier": 1}
    apres = await lieux()
    assert apres == {
        "gps": ("Quiberon", "France", "gps", "posee"), "voisine": ("Quiberon", "France", "voisines", "proposee"),
        "dossier": ("Annecy", "France", "dossier", "proposee"), "main": ("Carnac", None, "main", "posee"),
        "validee": ("Vannes", None, "voisines", "posee"), "refusee": ("Annecy", None, "dossier", "refusee"),
        "perimee": (None,) * 4, "pas_lue": (None,) * 4, "pochette": (None,) * 4}
    assert await _completer(fabrique) == {} and await lieux() == apres
