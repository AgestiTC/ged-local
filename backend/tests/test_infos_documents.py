"""
Date, lieu, évènement : les règles et les tables (plan métadonnées en masse, étape 1).

Critères d'acceptation :
  - les formes de noms et de dossiers réellement présentes sur le NAS sont lues (relevé du 21/12/2026) ;
  - la date de l'appareil est posée d'office, SAUF si elle est impossible ou contredite par le dossier ;
  - une valeur saisie ou validée n'est jamais écrasée par un calcul ; un refus est mémorisé ;
  - la ligne d'une fiche suit la fusion de deux fiches, saisies comprises.
Noms fictifs.
"""
from datetime import date, datetime

import pytest

from services.rangement import infos_documents as inf
from services.rangement.infos_documents import DateLue, Valeur

M = datetime(2026, 12, 21, 10, 0)
RACINE = "smb://192.168.42.200/homes/Tom"


# ─── Lire ─────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("brut, attendu", [
    ("2019:07:14 12:30:05", datetime(2019, 7, 14, 12, 30, 5)),
    ("2019-07-14T12:30:05", datetime(2019, 7, 14, 12, 30, 5)),
    ("2019-07-14T12:30:05Z", datetime(2019, 7, 14, 12, 30, 5)),
    (["2019:07:14 12:30:05", "autre"], datetime(2019, 7, 14, 12, 30, 5)),
    ("0000:00:00 00:00:00", None), ("", None), (None, None), ([], None), ("hier", None),
])
def test_lire_exif(brut, attendu):
    assert inf.lire_exif(brut) == attendu


@pytest.mark.parametrize("nom, attendu", [
    ("IMG_20190714_123000.jpg", date(2019, 7, 14)),
    ("IMG-20190714-WA0003.jpg", date(2019, 7, 14)),
    ("20190714_123000.jpg", date(2019, 7, 14)),
    ("2019-07-14 12.30.11-1.jpg", date(2019, 7, 14)),
    ("2019 07 14 plage 012.jpg", date(2019, 7, 14)),
    ("Screenshot_2019-07-14-12-30-11-123_com.appli.x.jpg", date(2019, 7, 14)),
    ("IMG_2019.jpg", None),                 # un numéro d'appareil, pas une année
    ("DSC02019.jpg", None),
    ("20191340_x.jpg", None),               # 13e mois
    ("IMG_20300101_000000.jpg", None),      # futur
    ("1201907141.jpg", None),               # au milieu d'un nombre plus long
    ("20190714-20200101.jpg", None),        # deux jours : lequel ?
])
def test_date_du_nom(nom, attendu):
    assert inf.date_du_nom(nom, M) == attendu


@pytest.mark.parametrize("dossier, attendu", [
    ("2019", DateLue(date(2019, 1, 1), "annee")),
    ("Photos 2019", DateLue(date(2019, 1, 1), "annee")),
    ("Bretagne2019", DateLue(date(2019, 1, 1), "annee")),
    ("201907__", DateLue(date(2019, 7, 1), "mois")),
    ("2019-07 Bretagne", DateLue(date(2019, 7, 1), "mois")),
    ("2019-07-14 - Fête du village", DateLue(date(2019, 7, 14), "jour")),
    ("Mariage 14072019", DateLue(date(2019, 7, 14), "jour")),
    ("20190714", DateLue(date(2019, 7, 14), "jour")),
    ("201907-201908", DateLue(date(2019, 1, 1), "annee")),
    ("20190714-20190716", DateLue(date(2019, 7, 1), "mois")),
    ("201912-202001", None),                # à cheval sur deux ans
    ("2018-2019", None), ("2018-19", None),
    ("1920x1080", None), ("2048x1536", None), ("Icônes", None), ("2099", None),
])
def test_date_du_dossier(dossier, attendu):
    assert inf.date_du_dossier(f"{RACINE}/Photos/{dossier}/a.jpg", M) == attendu


def test_le_dossier_date_le_plus_proche_gagne_et_un_dossier_ambigu_arrete_la_recherche():
    assert inf.date_du_dossier(f"{RACINE}/2018/2019-07/DCIM/a.jpg", M) == DateLue(date(2019, 7, 1), "mois")
    assert inf.date_du_dossier(f"{RACINE}/2017/2018-2019/a.jpg", M) is None


def test_ni_machine_ni_partage_ni_personne():
    assert inf.dossiers(f"{RACINE}/Photos/2019/a.jpg") == ["2019", "Photos"]
    assert inf.dossiers("smb://nas/photo/2019/a.jpg") == ["2019"]
    assert inf.dossiers("smb://nas/photo/a.jpg") == []
    assert inf.dossiers("/mnt/media/Photos/a.jpg") == ["Photos", "media", "mnt"]


@pytest.mark.parametrize("sous, attendu", [
    ("2019 Bretagne", "Bretagne"),
    ("2019-07 Bretagne/DCIM/100CANON", "Bretagne"),
    ("2019/Mariage de Léa", "Mariage de Léa"),
    ("2019_07_14_Fête_du_village", "Fête du village"),
    ("2019-07-14 - Fête (soir)", "Fête (soir)"),
    ("Noël (2019)", "Noël"),
    ("Photos iPhone 2019", None), ("2019/07", None), ("2019 juillet", None),
    ("Icônes/Petites", None),               # sans date : un classement
])
def test_evenement(sous, attendu):
    assert inf.evenement_du_dossier(f"{RACINE}/Photos/{sous}/a.jpg", M) == attendu


# ─── Décider ──────────────────────────────────────────────────────────────────────────────
def _decide(prise, nom="IMG_1.jpg", dossier="Divers"):
    return inf.decider_date(prise, nom, f"{RACINE}/{dossier}/{nom}", M)


def test_la_date_de_l_appareil_est_posee_d_office():
    v = _decide(datetime(2019, 7, 14, 12), "IMG_20200101_1.jpg", "2019")
    assert (v.valeur, v.source, v.etat, v.precision) == (date(2019, 7, 14), "exif", "posee", "jour")
    # « Noël 2019 » continue en janvier.
    assert _decide(datetime(2020, 1, 3, 12), dossier="Noël 2019").etat == "posee"


@pytest.mark.parametrize("prise", [datetime(1980, 1, 1, 0, 0), datetime(2027, 1, 5, 9), datetime(2010, 1, 1, 0, 0, 12)])
def test_une_date_impossible_n_est_jamais_posee(prise):
    seule = _decide(prise)
    assert seule.etat == "a_verifier" and seule.note
    avec_dossier = _decide(prise, dossier="2019")
    assert (avec_dossier.source, avec_dossier.etat, avec_dossier.precision) == ("dossier", "proposee", "annee")
    assert avec_dossier.note


def test_appareil_et_dossier_en_desaccord():
    v = _decide(datetime(2022, 5, 3, 12), dossier="1995 Vacances")          # une vieille photo scannée
    assert (v.source, v.etat) == ("exif", "a_verifier") and "2022" in v.note and "1995" in v.note
    v = _decide(datetime(2022, 5, 3, 12), "IMG_20190714_1.jpg", "2019")     # le nom donne raison au dossier
    assert (v.valeur, v.source, v.etat) == (date(2019, 7, 14), "nom", "proposee")


def test_sans_appareil_le_nom_puis_le_dossier_puis_rien():
    assert _decide(None, "IMG-20190714-WA0001.jpg", "2018").source == "nom"
    assert _decide(None, dossier="2018").valeur == date(2018, 1, 1)
    assert _decide(None) is None


def test_evenement_propose():
    v = inf.decider_evenement(f"{RACINE}/2019 Bretagne/a.jpg", M)
    assert (v.valeur, v.source, v.etat) == ("Bretagne", "dossier", "proposee")
    assert inf.decider_evenement(f"{RACINE}/Divers/a.jpg", M) is None


# ─── Remplacer ────────────────────────────────────────────────────────────────────────────
MAIN = Valeur("Quiberon", "main", "posee")
AUTRE = Valeur("Carnac", "main", "posee")
GPS = Valeur("Quiberon", "gps", "posee")
PROPOSEE = Valeur("Bretagne", "dossier", "proposee")
REFUSEE = Valeur("Bretagne", "dossier", "refusee")
VALIDEE = Valeur("Bretagne", "dossier", "posee")


@pytest.mark.parametrize("actuelle, nouvelle, options, attendu", [
    (None, PROPOSEE, {}, True),
    # une personne
    (PROPOSEE, AUTRE, {}, True), (REFUSEE, AUTRE, {}, True),
    (GPS, AUTRE, {}, False), (GPS, AUTRE, {"remplacer": True}, True),
    (MAIN, AUTRE, {}, False), (MAIN, AUTRE, {"remplacer": True}, False),
    (MAIN, AUTRE, {"remplacer": True, "remplacer_main": True}, True),
    (MAIN, AUTRE, {"remplacer_main": True}, False),
    # un calcul
    (MAIN, GPS, {"remplacer": True, "remplacer_main": True}, False),
    (VALIDEE, PROPOSEE, {}, False), (VALIDEE, GPS, {}, False),
    (GPS, Valeur("Carnac", "gps", "posee"), {}, True),
    (PROPOSEE, GPS, {}, True),
    (REFUSEE, PROPOSEE, {}, False), (REFUSEE, Valeur("Carnac", "dossier", "proposee"), {}, True),
])
def test_peut_ecrire(actuelle, nouvelle, options, attendu):
    assert inf.peut_ecrire(actuelle, nouvelle, **options) is attendu


# ─── Tables ───────────────────────────────────────────────────────────────────────────────
async def _fiche(db, nom):
    from models.document import Document
    d = Document(nom=nom, chemin=f"{RACINE}/{nom}", extension="jpg", hash_sha256=nom, statut="catalogued")
    db.add(d)
    await db.flush()
    return d


async def test_un_etat_inconnu_est_refuse_par_la_base(db_session):
    from sqlalchemy.exc import IntegrityError

    from models.document_infos import DocumentInfos
    d = await _fiche(db_session, "a.jpg")
    db_session.add(DocumentInfos(document_id=d.id, date_etat="peut-etre"))
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


async def test_la_fusion_de_deux_fiches_garde_les_saisies(db_session):
    from models.document_infos import DocumentInfos
    from services.fusion_partages import _reporter_infos
    a, g, seule = [await _fiche(db_session, n) for n in ("a.jpg", "g.jpg", "seule.jpg")]
    db_session.add_all([
        DocumentInfos(document_id=a.id, lieu_valeur="Quiberon", lieu_source="main", lieu_etat="posee",
                      evenement_valeur="X", evenement_source="dossier", evenement_etat="proposee"),
        DocumentInfos(document_id=g.id, lieu_valeur="Bretagne", lieu_source="dossier", lieu_etat="proposee",
                      evenement_valeur="Y", evenement_source="main", evenement_etat="posee")])
    await db_session.flush()
    await _reporter_infos(db_session, a.id, g.id)
    gardee = await db_session.get(DocumentInfos, g.id, populate_existing=True)
    assert (gardee.lieu_valeur, gardee.lieu_source, gardee.lieu_etat) == ("Quiberon", "main", "posee")
    assert gardee.evenement_valeur == "Y"
    # La gardée n'a rien : la ligne entière la rejoint.
    await _reporter_infos(db_session, g.id, seule.id)
    assert (await db_session.get(DocumentInfos, seule.id)).evenement_valeur == "Y"
    assert await db_session.get(DocumentInfos, g.id, populate_existing=True) is None
