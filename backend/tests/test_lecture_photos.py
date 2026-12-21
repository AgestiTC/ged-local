"""Lecture des photos (plan métadonnées en masse, étape 2) : en-têtes JPEG/HEIC, passe de nuit, reprise. Aucun réseau."""
import io
import struct
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from PIL import Image
from smb.smb_structs import OperationFailure
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from models.document import Document
from models.document_infos import DocumentInfos
from models.job import Job
from services import runtime_config
from services.rangement import entete_photo as ep
from services.rangement import lecture_photos as lp
from services.rangement import noms_documents_plan as ndp

PRISE = datetime(2019, 7, 14, 12, 30)
OU = (47.484167, -3.119722)
RACINE = "smb://nas/homes/Tom/Photos"


def _exif(prise="2019:07:14 12:30:00", gps=True) -> bytes:
    e = Image.Exif()
    e[0x0132] = "2024:01:02 03:04:05"            # retouche : ne doit jamais servir
    if prise:
        e.get_ifd(0x8769)[0x9003] = prise
    if gps:
        e.get_ifd(0x8825).update({1: "N", 2: (47.0, 29.0, 3.0), 3: "W", 4: (3.0, 7.0, 11.0)})
    return e.tobytes()


def _jpeg(exif: bytes | None = None, avant: bytes = b"") -> bytes:
    tampon = io.BytesIO()
    Image.new("RGB", (8, 8)).save(tampon, "JPEG", **({"exif": exif} if exif else {}))
    d = tampon.getvalue()
    return d[:2] + avant + d[2:]


def _boite(nom: bytes, contenu: bytes) -> bytes:
    return struct.pack(">I4s", 8 + len(contenu), nom) + contenu


def _heic(exif: bytes, ecart: int = 0, version: int = 0) -> bytes:
    """Un HEIC réduit à ses tables : l'EXIF est `ecart` octets après elles."""
    infe = _boite(b"infe", b"\x02\0\0\0" + struct.pack(">HH4s", 7, 0, b"Exif") + b"\0")
    autre = _boite(b"infe", b"\x02\0\0\0" + struct.pack(">HH4s", 1, 0, b"hvc1") + b"\0")
    iinf = _boite(b"iinf", b"\0\0\0\0" + struct.pack(">H", 2) + autre + infe)
    charge = struct.pack(">I", 0) + exif

    def meta(debut: int) -> bytes:
        def element(numero, d, n):
            methode = struct.pack(">H", 0) if version else b""
            return struct.pack(">H", numero) + methode + struct.pack(">HHII", 0, 1, d, n)
        iloc = _boite(b"iloc", bytes([version, 0, 0, 0, 0x44, 0]) + struct.pack(">H", 2)
                      + element(1, 0, 10) + element(7, debut, len(charge)))
        return _boite(b"meta", b"\0\0\0\0" + iinf + iloc)
    tete = _boite(b"ftyp", b"heic\0\0\0\0mif1heic")
    debut = len(tete) + len(meta(0)) + 8 + ecart
    return tete + meta(debut) + _boite(b"mdat", b"\0" * ecart + charge)


async def _lire(contenu: bytes):
    async def lire(depuis, longueur):
        return contenu[depuis:depuis + longueur]
    return await ep.lire_entete(lire)


# ─── En-têtes ─────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("contenu", [
    _jpeg(_exif()),
    _jpeg(_exif(), avant=b"\xff\xe2" + struct.pack(">H", 60_002) + b"x" * 60_000),      # EXIF à cheval sur deux blocs
    _heic(_exif()), _heic(_exif(), version=1),
    _heic(_exif(), ecart=3_000_000),                                                     # EXIF loin dans le fichier
], ids=["jpeg", "jpeg-loin", "heic", "heic-v1", "heic-loin"])
async def test_date_et_position(contenu):
    entete, octets = await _lire(contenu)
    assert entete.prise == PRISE
    assert (entete.latitude, entete.longitude) == pytest.approx(OU, abs=1e-5)
    assert octets <= 3 * ep.BLOC


@pytest.mark.parametrize("contenu", [
    b"", b"\xff\xd8", b"\xff\xd8\xff\xe1\xff\xff", b"GIF89a" + b"\0" * 50, _jpeg(), _jpeg(_exif())[:80],
    _heic(_exif())[:120], _heic(b"\xff" * 40), b"\0\0\0\x18ftypheic" + b"\0" * 200,
    _boite(b"ftyp", b"heic\0\0\0\0") + _boite(b"meta", b"\xff" * 64), b"\xff\xd8" + b"\xff" * 300_000,
    _jpeg(b"Exif\0\0MM\0*\0\0\0\x08\xff\xff" + b"\xff" * 60),
], ids=lambda c: f"{c[:4].hex()}-{len(c)}")
async def test_un_entete_abime_n_est_pas_une_erreur(contenu):
    entete, octets = await _lire(contenu)
    assert entete == ep.Entete()
    assert octets <= ep.OCTETS_MAX


async def test_la_date_de_retouche_ne_sert_pas():
    assert (await _lire(_jpeg(_exif(prise=None, gps=False))))[0] == ep.Entete()


@pytest.mark.parametrize("lat, lon, attendu", [
    ("46.308636", "6.295825", (46.308636, 6.295825)), (0, 0, None), (float("nan"), 3, None), (95, 3, None),
    (45, 200, None), (None, None, None), ("nord", "sud", None),
])
def test_position_credible(lat, lon, attendu):
    assert ep.position(lat, lon) == attendu


@pytest.mark.parametrize("meta, attendu", [
    ({"exif:DateTimeOriginal": "2019-07-14T12:30:00", "geo:lat": "46.3", "geo:long": "6.2"}, ep.Entete(PRISE, 46.3, 6.2)),
    ({"img:Exif SubIFD:Date/Time Original": "2019:07:14 12:30:00"}, ep.Entete(PRISE)),
    ({"Exif SubIFD:Date/Time Digitized": ["2019:07:14 12:30:00"]}, ep.Entete(PRISE)),
    ({"dcterms:modified": "2024-01-01T00:00:00", "img:Exif IFD0:Date/Time": "2024:01:01 00:00:00"}, ep.Entete()),
])
def test_ce_que_tika_a_deja_lu(meta, attendu):
    assert ep.entete_de_tika(meta) == attendu


# ─── La passe ─────────────────────────────────────────────────────────────────────────────
class FauxNas:
    """Remplace `SessionSmb` : un contenu, ou l'erreur à lever, par chemin relatif au partage."""

    def __init__(self, fichiers):
        self.fichiers, self.lus, self.ouvertures, self.fermetures = fichiers, [], [], 0

    async def ouvrir(self, hote, partage):
        self.ouvertures.append(partage)
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        self.fermetures += 1

    async def lire(self, chemin, depuis, longueur):
        self.lus.append(chemin)
        contenu = self.fichiers[chemin]
        if isinstance(contenu, Exception):
            raise contenu
        return contenu[depuis:depuis + longueur]


@pytest.fixture
def fabrique(test_engine):
    return async_sessionmaker(bind=test_engine, expire_on_commit=False, autoflush=False)


async def _doc(fabrique, chemin, **champs):
    nom = chemin.rsplit("/", 1)[-1]
    async with fabrique() as db:
        d = Document(nom=nom, chemin=chemin, extension=nom.rsplit(".", 1)[-1].lower(),
                     **{"hash_sha256": chemin[-60:], "statut": "catalogued", **champs})
        db.add(d)
        await db.commit()
        return d.id


async def _infos(fabrique, i) -> DocumentInfos | None:
    async with fabrique() as db:
        return await db.get(DocumentInfos, i)


@pytest.fixture(autouse=True)
async def _table_rase(fabrique):
    async def vider():
        async with fabrique() as db:
            for table in (DocumentInfos, Document, Job):
                await db.execute(table.__table__.delete())
            await db.commit()
    await vider()
    yield
    await vider()


async def test_une_passe_complete(fabrique):
    a = await _doc(fabrique, f"{RACINE}/2019 Bretagne/IMG_1.jpg")
    b = await _doc(fabrique, f"{RACINE}/2018 Alpes/b.heic")
    lue = await _doc(fabrique, f"{RACINE}/c.jpg", statut="enriched", date_derniere_extraction=datetime.now(timezone.utc),
                     tika_metadata={"exif:DateTimeOriginal": "2019-07-14T12:30:00", "geo:lat": "46.3", "geo:long": "6.2"})
    await _doc(fabrique, "smb://nas/photo/z.jpg")
    pochette = await _doc(fabrique, "smb://nas/music/Abba/2005 - Gold/cover.jpg")
    absente = await _doc(fabrique, f"{RACINE}/partie.jpg", statut="absent")
    autre = await _doc(fabrique, f"{RACINE}/2019/notes.pdf")
    nas = FauxNas({"/Tom/Photos/2019 Bretagne/IMG_1.jpg": _jpeg(_exif()), "/Tom/Photos/2018 Alpes/b.heic": _jpeg(),
                   "/z.jpg": _jpeg()})
    bilan = await lp.lire(fabrique, 100, ouvrir=nas.ouvrir)

    i = await _infos(fabrique, a)
    assert (i.date_valeur, i.date_precision, i.date_source, i.date_etat) == (date(2019, 7, 14), "jour", "exif", "posee")
    assert (i.latitude, i.longitude) == pytest.approx(OU, abs=1e-5)
    assert (i.evenement_valeur, i.evenement_etat) == ("Bretagne", "proposee") and i.prise_le == PRISE
    assert (i.lieu_valeur, i.lieu_pays, i.lieu_source, i.lieu_etat) == ("Quiberon", "France", "gps", "posee")
    j = await _infos(fabrique, b)
    assert (j.date_valeur, j.date_precision, j.date_source, j.date_etat) == (date(2018, 1, 1), "annee", "dossier", "proposee")
    k = await _infos(fabrique, lue)
    assert (k.date_etat, k.latitude) == ("posee", 46.3)
    for hors in (pochette, absente, autre):
        assert await _infos(fabrique, hors) is None
    assert nas.lus[0] == "/z.jpg" and "/Tom/Photos/c.jpg" not in nas.lus       # `photo` d'abord ; Tika a déjà lu c.jpg
    assert nas.ouvertures == ["photo", "homes"] and nas.fermetures == 2
    assert (bilan["traitees"], bilan["deja_en_base"], bilan["lues_sur_le_nas"], bilan["restantes"]) == (4, 1, 3, 0)
    assert (bilan["avec_prise_de_vue"], bilan["avec_position"], bilan["date_inconnue"], bilan["lieu_gps"]) == (2, 2, 1, 2)

    # Rien à refaire la nuit suivante ; un fichier changé est relu.
    nas.lus.clear()
    assert (await lp.lire(fabrique, 100, ouvrir=nas.ouvrir))["restantes"] == 0 and nas.lus == []
    async with fabrique() as db:
        (await db.get(Document, b)).hash_sha256 = "autre"
        await db.commit()
    await lp.lire(fabrique, 100, ouvrir=nas.ouvrir)
    assert set(nas.lus) == {"/Tom/Photos/2018 Alpes/b.heic"}


async def test_le_plafond_et_l_arret(fabrique):
    for n in range(3):
        await _doc(fabrique, f"{RACINE}/{n}.jpg")
    nas = FauxNas({f"/Tom/Photos/{n}.jpg": _jpeg() for n in range(3)})
    assert (await lp.lire(fabrique, 1, ouvrir=nas.ouvrir))["restantes"] == 2
    assert (await lp.lire(fabrique, 9, ouvrir=nas.ouvrir, arret=lambda: True))["restantes"] == 2
    assert (await lp.lire(fabrique, 9, ouvrir=nas.ouvrir, duree_max=-1))["restantes"] == 2


async def test_fichier_refuse_retente_plus_tard(fabrique):
    a = await _doc(fabrique, f"{RACINE}/2019/a.jpg")
    nas = FauxNas({"/Tom/Photos/2019/a.jpg": OperationFailure("refusé", [])})
    assert (await lp.lire(fabrique, 9, ouvrir=nas.ouvrir))["refusees"] == 1
    i = await _infos(fabrique, a)
    assert (i.date_source, i.entete_empreinte) == ("dossier", None) and i.entete_lu_le is not None
    nas.lus.clear()
    await lp.lire(fabrique, 9, ouvrir=nas.ouvrir)
    assert nas.lus == []
    async with fabrique() as db:
        (await db.get(DocumentInfos, a)).entete_lu_le = datetime.now(timezone.utc) - timedelta(days=lp.RETENTER_JOURS + 1)
        await db.commit()
    nas.fichiers["/Tom/Photos/2019/a.jpg"] = _jpeg(_exif())
    await lp.lire(fabrique, 9, ouvrir=nas.ouvrir)
    assert (await _infos(fabrique, a)).date_etat == "posee"


async def test_nas_coupe_rien_n_est_enregistre_et_on_n_insiste_pas(fabrique):
    ids = [await _doc(fabrique, f"{RACINE}/2019/{n}.jpg") for n in range(9)]
    nas = FauxNas({f"/Tom/Photos/2019/{n}.jpg": ConnectionError("coupé") for n in range(9)})
    bilan = await lp.lire(fabrique, 99, ouvrir=nas.ouvrir)
    assert len(nas.lus) == lp.COUPURES_MAX and bilan["partages_laisses"] == ["homes"] and bilan["restantes"] == 9
    assert [await _infos(fabrique, i) for i in ids] == [None] * 9


async def test_une_saisie_n_est_jamais_ecrasee_et_un_deplacement_refait_les_propositions(fabrique):
    a = await _doc(fabrique, f"{RACINE}/2019 Bretagne/a.jpg", hash_sha256="h")
    nas = FauxNas({"/Tom/Photos/2019 Bretagne/a.jpg": _jpeg(), "/Tom/Photos/Tri/a.jpg": _jpeg()})
    await lp.lire(fabrique, 9, ouvrir=nas.ouvrir)
    async with fabrique() as db:
        i = await db.get(DocumentInfos, a)
        i.date_valeur, i.date_source, i.date_etat = date(2001, 5, 6), "main", "posee"
        assert await ndp.suivre_fiche(db, f"{RACINE}/2019 Bretagne/a.jpg", f"{RACINE}/Tri/a.jpg")
        await db.commit()
    await lp.lire(fabrique, 9, ouvrir=nas.ouvrir)
    i = await _infos(fabrique, a)
    assert (i.date_valeur, i.date_source) == (date(2001, 5, 6), "main")
    assert (i.evenement_valeur, i.evenement_etat) == (None, None)     # « Tri » n'appuie plus « Bretagne »
    assert i.entete_empreinte == "h"


async def test_un_fichier_local(fabrique, tmp_path):
    p = tmp_path / "a.jpg"
    p.write_bytes(_jpeg(_exif()))
    a, manque = await _doc(fabrique, str(p)), await _doc(fabrique, str(tmp_path / "non.jpg"))
    assert (await lp.lire(fabrique, 9))["refusees"] == 1
    assert (await _infos(fabrique, a)).date_etat == "posee" and (await _infos(fabrique, manque)).entete_empreinte is None


# ─── Planification et réglages ────────────────────────────────────────────────────────────
async def test_une_fois_par_nuit(fabrique, monkeypatch):
    import database
    monkeypatch.setattr(database, "AsyncSessionLocal", fabrique)
    paris = ZoneInfo("Europe/Paris")
    valeurs = {"photos_lecture_heure": "02:30", "photos_lecture_plafond": "10"}
    monkeypatch.setattr(runtime_config, "effective", lambda c: valeurs.get(c, ""))
    monkeypatch.setattr(lp, "maintenant_local", lambda: datetime.now(paris).replace(hour=15))
    assert await lp.planifier() is None                               # en journée : non
    monkeypatch.setattr(lp, "maintenant_local", lambda: datetime.now(paris).replace(hour=3) + timedelta(days=1))
    valeurs["photos_lecture_plafond"] = "0"
    assert await lp.planifier() is None                               # coupé
    valeurs["photos_lecture_plafond"] = "10"
    assert await lp.planifier() is not None
    async with fabrique() as db:
        (await db.execute(select(Job))).scalar_one().created_at = datetime.now(timezone.utc) + timedelta(days=1)
        await db.commit()
    assert await lp.planifier() is None                               # déjà fait


@pytest.mark.parametrize("valeur, attendu", [("", lp.PLAFOND_DEFAUT), (None, lp.PLAFOND_DEFAUT), ("x", lp.PLAFOND_DEFAUT),
                                             ("0", 0), ("-3", 0), ("500", 500), ("999999999", lp.PLAFOND_MAX)])
def test_lire_plafond(valeur, attendu):
    assert lp.lire_plafond(valeur) == attendu


@pytest.mark.parametrize("cle, valeur", [("photos_lecture_heure", "2h"), ("photos_lecture_plafond", "beaucoup"),
                                         ("photos_lecture_plafond", str(lp.PLAFOND_MAX + 1))])
async def test_un_reglage_impossible_est_refuse(client, cle, valeur):
    r = await client.put("/api/system/config", json={cle: valeur})
    assert r.status_code == 422 and cle in r.json()["detail"]
