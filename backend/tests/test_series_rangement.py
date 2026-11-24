"""
Règle de nommage des séries (Rangement, 15/11/2026) — `Series/<Titre>/S01/<épisodes>`.

Un pack téléchargé est VIDÉ dans sa saison (les fichiers gardent leur nom), un épisode égaré dans Films
rejoint sa série, ce qui est ambigu n'est pas touché, un doublon identique n'est pas renommé « _(2) ».
Données fictives, faux partage dans un dossier temporaire, dépôt en mémoire.
"""

from pathlib import Path

import pytest
from fakes.depot_memoire import DepotMemoire
from sqlalchemy import select

from models.plan_classement import PlanNoeud, PlanProposition
from services.rangement import deplacements, plan, series, service
from services.rangement.exclusions import Exclusions
from services.rangement.scan import Scanner


def _ecrire(p: Path, n: int = 10) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"x" * n)


# --------------------------------------------------------------------------- #
# Lecture des noms (pur)                                                       #
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(("nom", "attendu"), [
    ("Adolescence.S01.FRENCH.WEBRip.x264", ("Adolescence", 1)),
    ("Arcane.S02.MULTi.HDR.DV.1080p.WEB.H265-FW", ("Arcane", 2)),
    ("Outlander.Blood.of.My.Blood.S01E09.MULTi.HDR.2160p.WEB.H265-FW", ("Outlander Blood of My Blood", 1)),
    ("Young.Sherlock.2026.S01.MULTi.VFF.1080p.WEB.H265-TyHD", ("Young Sherlock 2026", 1)),
    ("Westworld.S01", ("Westworld", 1)),
    ("Breaking.Bad.S01E01.mkv", ("Breaking Bad", 1)),
    ("22.11.63.S01E03.FRENCH.mkv", ("22.11.63", 1)),          # le triple point est gardé
    ("Mr.Robot.S04E13-E14.mkv", ("Mr Robot", 4)),
    ("The_Office_S03E05.avi", ("The Office", 3)),
])
def test_lire_titre_et_saison(nom, attendu):
    ep = series.lire(nom)
    assert ep is not None and (ep.titre, ep.saison) == attendu


@pytest.mark.parametrize("nom", ["22.11.63", "Quantum.Leap.1989.iNTEGRALE.MULTi.1080p.WEB.H265-TyHD",
                                 "Livre 1", "Dark", "The Sinner [Integral 2017-2021]", "Season.S00"])
def test_un_nom_sans_saison_n_est_pas_un_episode(nom):
    assert series.lire(nom) is None


def test_le_triple_point_n_est_pas_touche():
    assert series.nettoyer_titre("22.11.63") == "22.11.63"
    assert series.nettoyer_titre("Stranger.Things") == "Stranger Things"


def test_dossier_de_saison_et_titre_existant():
    assert [series.saison_de_dossier(n) for n in ("S01", "S1", "Saison 2", "Season 03", "Livre 1", "1")] == \
        [1, 1, 2, 3, None, None]
    existants = {series.cle(n): n for n in ("STRANGER THINGS", "Rick et Morty", "L'amie prodigieuse")}
    assert series.dossier_serie("Stranger Things", existants) == "STRANGER THINGS"
    assert series.dossier_serie("L amie prodigieuse", existants) == "L'amie prodigieuse"
    assert series.dossier_serie("Nouvelle Serie", existants) == "Nouvelle Serie"


# --------------------------------------------------------------------------- #
# Plan : propositions                                                          #
# --------------------------------------------------------------------------- #
@pytest.fixture
def depot(monkeypatch) -> DepotMemoire:
    d = DepotMemoire()
    monkeypatch.setattr(service, "fabrique", lambda: d)
    return d


@pytest.fixture
async def media(tmp_path, depot):
    r = tmp_path / "media"
    _ecrire(r / "Films" / "Le Film (2020)" / "film.mkv", 500)
    _ecrire(r / "Films" / "Breaking.Bad.S01E01.mkv", 300)                               # épisode égaré
    # Un épisode en double : dans Films ET à la racine de Series (cas réel d'Outlander).
    for ou in ("Films", "Series"):
        _ecrire(r / ou / "Outlander.Blood.S01E09.FW" / "Outlander.Blood.S01E09.FW.mkv", 800)
        _ecrire(r / ou / "Outlander.Blood.S01E09.FW" / "Outlander.Blood.S01E09.FW.nfo", 7)
    _ecrire(r / "Series" / "Adolescence.S01.FRENCH" / "Adolescence.S01E01.mp4", 100)    # pack à la racine
    _ecrire(r / "Series" / "Adolescence.S01.FRENCH" / "Adolescence.S01E02.mp4", 100)
    _ecrire(r / "Series" / "Arcane" / "Arcane.S02.MULTi" / "Arcane.S02E01.mkv", 200)      # pack dans sa série
    _ecrire(r / "Series" / "Arcane" / "S01" / "Arcane.S01E01.mkv", 200)                   # déjà rangé
    _ecrire(r / "Series" / "Dark" / "Saison 2" / "Dark.S02E01.mkv", 150)                  # saison mal nommée
    _ecrire(r / "Series" / "22.11.63" / "1" / "ep1.mkv", 90)                              # ambigu : pas touché
    _ecrire(r / "Series" / "STRANGER THINGS" / "Stranger.Things.S05E01.mkv", 120)         # épisode isolé
    _ecrire(r / "Series" / "Stranger.Things.S04.VF" / "Stranger.Things.S04E01.mkv", 110)  # pack → titre existant
    emp = await depot.creer_emplacement("Médiathèque", str(r).replace("\\", "/"))
    await Scanner(depot, emp, Exclusions()).executer()
    return emp, r


async def _calcul(db, depot, emp):
    await plan.charger_modele_media(db, depot, emp)
    await plan.calculer(db, depot, emp, ia=None)
    return {p.chemin: p for p in (await db.execute(select(PlanProposition))).scalars().all()}


async def test_la_rubrique_series_prend_la_regle(db_session, depot, media):
    emp, _ = media
    await plan.charger_modele_media(db_session, depot, emp)
    n = (await db_session.execute(select(PlanNoeud).where(PlanNoeud.chemin == "Series"))).scalar_one()
    assert n.gabarit == series.GABARIT


async def test_propositions_des_series(db_session, depot, media):
    emp, _ = media
    props = await _calcul(db_session, depot, emp)
    att = {
        "Series/Adolescence.S01.FRENCH": ("Series/Adolescence/S01", True, "proposee"),
        "Series/Arcane/Arcane.S02.MULTi": ("Series/Arcane/S02", True, "proposee"),
        "Series/Arcane/S01": ("Series/Arcane/S01", True, "en_place"),
        "Series/Dark/Saison 2": ("Series/Dark/S02", True, "proposee"),
        "Series/STRANGER THINGS/Stranger.Things.S05E01.mkv": ("Series/STRANGER THINGS/S05", False, "proposee"),
        "Series/Stranger.Things.S04.VF": ("Series/STRANGER THINGS/S04", True, "proposee"),
        "Series/Outlander.Blood.S01E09.FW": ("Series/Outlander Blood/S01", True, "proposee"),
        "Films/Outlander.Blood.S01E09.FW": ("Series/Outlander Blood/S01", True, "proposee"),
        "Films/Breaking.Bad.S01E01.mkv": ("Series/Breaking Bad/S01", False, "proposee"),
    }
    for chemin, (dest, contenu, statut) in att.items():
        p = props[chemin]
        assert (p.destination, p.contenu, p.statut) == (dest, contenu, statut), chemin
    # Ambigu : ni le dossier « 22.11.63 », ni son « 1 » ne sont proposés.
    assert not any(c.startswith("Series/22.11.63") for c in props)
    # Les dossiers de série eux-mêmes ne sont plus des candidats.
    assert "Series/Arcane" not in props and "Series/Dark" not in props


async def test_ranger_puis_annuler_un_pack(db_session, depot, media):
    emp, r = media
    props = await _calcul(db_session, depot, emp)
    ids = []
    for chemin in ("Series/Adolescence.S01.FRENCH", "Films/Outlander.Blood.S01E09.FW",
                   "Series/Outlander.Blood.S01E09.FW", "Films/Breaking.Bad.S01E01.mkv"):
        await plan.decider(db_session, props[chemin], "validee", "tclement")
        ids.append(props[chemin].id)
    ops = await deplacements.apercu(db_session, depot, emp, ids)
    sources = sorted(o["source"] for o in ops)
    # Le pack donne une opération par épisode ; les deux Outlander identiques n'en donnent qu'UNE paire
    # (le second est un doublon : il reste où il est, jamais renommé « _(2) »).
    assert not any(o["renomme"] for o in ops)
    assert sum("Outlander" in s for s in sources) == 2
    assert "Series/Adolescence.S01.FRENCH/Adolescence.S01E01.mp4" in sources

    lot = await deplacements.creer_lot(db_session, depot, emp, "séries", "tclement", ids)
    lot = await deplacements.appliquer(db_session, lot, emp, racine_autorisee=None)
    assert lot.statut == "range", lot.message
    assert (r / "Series" / "Adolescence" / "S01" / "Adolescence.S01E01.mp4").is_file()
    assert (r / "Series" / "Adolescence" / "S01" / "Adolescence.S01E02.mp4").is_file()
    assert (r / "Series" / "Breaking Bad" / "S01" / "Breaking.Bad.S01E01.mkv").is_file()
    assert (r / "Series" / "Outlander Blood" / "S01" / "Outlander.Blood.S01E09.FW.mkv").is_file()
    assert not list((r / "Series" / "Adolescence.S01.FRENCH").iterdir())      # le pack reste, vide

    lot = await deplacements.annuler(db_session, lot, "tclement", emp)
    assert lot.statut == "annule", lot.message
    assert (r / "Series" / "Adolescence.S01.FRENCH" / "Adolescence.S01E01.mp4").is_file()
    assert (r / "Films" / "Breaking.Bad.S01E01.mkv").is_file()
    assert not list((r / "Series" / "Adolescence" / "S01").iterdir())


# --------------------------------------------------------------------------- #
# Dossier de série au nom « technique » : renommage proposé (16/11/2026)        #
# --------------------------------------------------------------------------- #
QUANTUM = "Quantum.Leap.1989.iNTEGRALE.MULTi.1080p.WEB.H265-TyHD"


@pytest.mark.parametrize(("nom", "attendu"), [
    (QUANTUM, "Quantum Leap 1989"),
    ("The Sinner [Integral 2017-2021]", "The Sinner"),
    ("Dark.COMPLETE.FRENCH.720p", "Dark"),
    ("Les.Revenants.VOSTFR", "Les Revenants"),
    ("Dark", None), ("22.11.63", None), ("STRANGER THINGS", None), ("Arcane", None),
    ("MULTi.1080p", None),                                   # rien avant le 1er marqueur : pas de titre
])
def test_nom_propre_d_un_dossier_de_serie(nom, attendu):
    assert series.nom_propre_serie(nom) == attendu


@pytest.fixture
async def quantum(tmp_path, depot):
    r = tmp_path / "media"
    for s in (2, 3):
        pack = r / "Series" / QUANTUM / f"Code.Quantum.S0{s}.MULTi.1080p.WEB.H265-TyHD"
        _ecrire(pack / f"Code.Quantum.S0{s}E01.mkv", 100)
        _ecrire(pack / f"Code.Quantum.S0{s}E02.mkv", 100)
    _ecrire(r / "Series" / "Dark" / "Saison 2" / "Dark.S02E01.mkv", 150)
    emp = await depot.creer_emplacement("Médiathèque", str(r).replace("\\", "/"))
    await Scanner(depot, emp, Exclusions()).executer()
    return emp, r


async def test_le_dossier_technique_est_renomme_avant_ses_saisons(db_session, depot, quantum):
    emp, r = quantum
    props = await _calcul(db_session, depot, emp)
    p = props[f"Series/{QUANTUM}"]
    assert (p.nouveau_nom, p.destination, p.est_dossier, p.statut) == ("Quantum Leap 1989", "Series", True, "proposee")
    # Ses packs attendent le nouveau nom : rien n'est proposé vers l'ancien.
    assert not any(c.startswith(f"Series/{QUANTUM}/") for c in props)
    assert props["Series/Dark/Saison 2"].destination == "Series/Dark/S02"     # un nom propre : pas touché
    assert "Series/Dark" not in props
    assert await plan.nouveaux_elements(db_session, depot, emp) == []          # pas de cloche pour eux

    # Valider puis ranger : le dossier est renommé sur place, rien d'autre ne bouge.
    await plan.decider(db_session, p, "validee", "tclement")
    ops = await deplacements.apercu(db_session, depot, emp, [p.id])
    assert [(o["source"], o["dossier"], o["nom"], o["est_dossier"]) for o in ops] == \
        [(f"Series/{QUANTUM}", "Series", "Quantum Leap 1989", True)]
    lot = await deplacements.creer_lot(db_session, depot, emp, "renommage", "tclement", [p.id])
    lot = await deplacements.appliquer(db_session, lot, emp, racine_autorisee=None)
    assert lot.statut == "range", lot.message
    assert (r / "Series" / "Quantum Leap 1989" / "Code.Quantum.S02.MULTi.1080p.WEB.H265-TyHD").is_dir()

    # Après le scan qui suit le rangement : les saisons sont proposées sous le NOUVEAU nom.
    await Scanner(depot, emp, Exclusions()).executer()
    await plan.calculer(db_session, depot, emp, ia=None)
    props = {x.chemin: x for x in (await db_session.execute(select(PlanProposition))).scalars().all()}
    s2 = props["Series/Quantum Leap 1989/Code.Quantum.S02.MULTi.1080p.WEB.H265-TyHD"]
    assert (s2.destination, s2.contenu, s2.statut) == ("Series/Quantum Leap 1989/S02", True, "proposee")
    assert "Series/Quantum Leap 1989" not in props                             # le nom propre ne bouge plus

    lot = await deplacements.annuler(db_session, lot, "tclement", emp)
    assert lot.statut == "annule", lot.message
    assert (r / "Series" / QUANTUM).is_dir() and not (r / "Series" / "Quantum Leap 1989").exists()


async def test_renommage_refuse_les_saisons_restent_sous_l_ancien_nom(db_session, depot, quantum):
    emp, _ = quantum
    props = await _calcul(db_session, depot, emp)
    await plan.decider(db_session, props[f"Series/{QUANTUM}"], "refusee", "tclement")
    await plan.calculer(db_session, depot, emp, ia=None)
    props = {x.chemin: x for x in (await db_session.execute(select(PlanProposition))).scalars().all()}
    assert props[f"Series/{QUANTUM}"].statut == "refusee"                      # la décision est gardée
    s2 = props[f"Series/{QUANTUM}/Code.Quantum.S02.MULTi.1080p.WEB.H265-TyHD"]
    assert s2.destination == f"Series/{QUANTUM}/S02"


async def test_nom_propre_deja_pris_pas_de_renommage(tmp_path, db_session, depot):
    r = tmp_path / "media"
    _ecrire(r / "Series" / QUANTUM / "Code.Quantum.S02.MULTi" / "Code.Quantum.S02E01.mkv", 100)
    _ecrire(r / "Series" / "Quantum Leap 1989" / "S01" / "Quantum.Leap.S01E01.mkv", 100)
    emp = await depot.creer_emplacement("Médiathèque", str(r).replace("\\", "/"))
    await Scanner(depot, emp, Exclusions()).executer()
    props = await _calcul(db_session, depot, emp)
    assert f"Series/{QUANTUM}" not in props                                    # ce serait une fusion
    assert props[f"Series/{QUANTUM}/Code.Quantum.S02.MULTi"].destination == f"Series/{QUANTUM}/S02"


async def test_serie_retelechargee_apres_renommage_ses_packs_sont_proposes(db_session, depot, quantum):
    """20/11/2026 : un renommage RANGÉ faisait encore attendre l'ancien nom. Si la série est retéléchargée
    sous son nom technique à côté du dossier renommé, ses packs restaient écartés pour toujours."""
    emp, r = quantum
    props = await _calcul(db_session, depot, emp)
    p = props[f"Series/{QUANTUM}"]
    await plan.decider(db_session, p, "validee", "tclement")
    lot = await deplacements.creer_lot(db_session, depot, emp, "renommage", "tclement", [p.id])
    lot = await deplacements.appliquer(db_session, lot, emp, racine_autorisee=None)
    assert lot.statut == "range", lot.message

    # Avant le scan qui suit le rangement, l'inventaire montre encore l'ancien dossier : on attend.
    assert await plan.nouveaux_elements(db_session, depot, emp) == []

    # Après ce scan, le renommage est terminé ; puis la série revient sous son nom technique (saison 6).
    await Scanner(depot, emp, Exclusions()).executer()
    _ecrire(r / "Series" / QUANTUM / "Code.Quantum.S06.MULTi.1080p.WEB.H265-TyHD" / "Code.Quantum.S06E01.mkv", 100)
    await Scanner(depot, emp, Exclusions()).executer()

    pack = f"Series/{QUANTUM}/Code.Quantum.S06.MULTi.1080p.WEB.H265-TyHD"
    assert pack in await plan.nouveaux_elements(db_session, depot, emp)        # la cloche le voit
    await plan.calculer(db_session, depot, emp, ia=None)
    props = {x.chemin: x for x in (await db_session.execute(select(PlanProposition))).scalars().all()}
    assert props[pack].statut == "proposee"
    assert props[pack].destination == f"Series/{QUANTUM}/S06"                  # jamais de fusion avec le voisin
    assert props[f"Series/{QUANTUM}"].statut == "rangee"                       # l'historique du renommage reste


# --------------------------------------------------------------------------- #
# Séries imbriquées (24/11/2026, cas de NCIS) : `Series/NCIS/{NCIS, NCIS Origins, Tony&Ziva}/NCIS.S17…`  #
# --------------------------------------------------------------------------- #
@pytest.fixture
async def ncis(tmp_path, depot):
    r = tmp_path / "media"
    base = r / "Series" / "NCIS"
    # Le sous-dossier qui RÉPÈTE la série : ses saisons remontent dans `Series/NCIS`.
    _ecrire(base / "NCIS" / "NCIS.S17" / "NCIS.S17E01.1080p.Multi.mkv", 300)
    _ecrire(base / "NCIS" / "NCIS.2003.S09.MULTi.1080p" / "NCIS.2003.S09E18.MULTi.mkv", 300)
    _ecrire(base / "NCIS" / "S03" / "NCIS.S03E01.mkv", 200)
    # D'autres séries rangées dans celle-ci : elles remontent dans la rubrique.
    _ecrire(base / "NCIS Origins" / "NCIS.Origins.S01" / "NCIS.Origins.S01E01.mkv", 100)
    _ecrire(base / "Tony&Ziva" / "NCIS.Tony.and.Ziva.S01E01.mkv", 100)
    # Ambigu (aucune saison reconnue dedans) : pas touché.
    _ecrire(base / "Bonus" / "making-of.mkv", 50)
    # Nom déjà pris dans la rubrique : ce serait une fusion, pas proposé.
    _ecrire(r / "Series" / "Lost" / "Missing Pieces" / "Lost.Missing.Pieces.S01E01.mkv", 40)
    _ecrire(r / "Series" / "Missing Pieces" / "S01" / "Lost.Missing.Pieces.S01E02.mkv", 40)
    emp = await depot.creer_emplacement("Médiathèque", str(r).replace("\\", "/"))
    await Scanner(depot, emp, Exclusions()).executer()
    return emp, r


async def test_series_imbriquees_propositions(db_session, depot, ncis):
    emp, _ = ncis
    props = await _calcul(db_session, depot, emp)
    att = {
        "Series/NCIS/NCIS/NCIS.S17": ("Series/NCIS/S17", True, "proposee"),
        "Series/NCIS/NCIS/NCIS.2003.S09.MULTi.1080p": ("Series/NCIS/S09", True, "proposee"),
        "Series/NCIS/NCIS/S03": ("Series/NCIS/S03", True, "proposee"),
        "Series/NCIS/NCIS Origins": ("Series", False, "proposee"),
        "Series/NCIS/Tony&Ziva": ("Series", False, "proposee"),
    }
    for chemin, (dest, contenu, statut) in att.items():
        p = props[chemin]
        assert (p.destination, p.contenu, p.statut, p.par) == (dest, contenu, statut, "regle"), chemin
    assert "remonte" in props["Series/NCIS/NCIS Origins"].raison
    assert "remontent" in props["Series/NCIS/NCIS/NCIS.S17"].raison
    assert not any(c.startswith("Series/NCIS/Bonus") for c in props)
    assert not any(c.startswith("Series/Lost/Missing Pieces") for c in props)
    assert "Series/NCIS/NCIS" not in props                     # le dossier répété n'est pas lui-même déplacé
    # Le calcul limité à `Series/NCIS` (« Limiter au dossier ») trouve les mêmes.
    await plan.calculer(db_session, depot, emp, ia=None, sous="Series/NCIS")
    assert set(att) <= set(await plan.chemins_candidats(depot, emp, {"Series"}, {"Series"}))


async def test_series_imbriquees_ranger_puis_saisons(db_session, depot, ncis):
    emp, r = ncis
    props = await _calcul(db_session, depot, emp)
    chemins = ["Series/NCIS/NCIS/NCIS.S17", "Series/NCIS/NCIS/S03", "Series/NCIS/NCIS Origins", "Series/NCIS/Tony&Ziva"]
    for c in chemins:
        await plan.decider(db_session, props[c], "validee", "tclement")
    lot = await deplacements.creer_lot(db_session, depot, emp, "NCIS", "tclement", [props[c].id for c in chemins])
    lot = await deplacements.appliquer(db_session, lot, emp, racine_autorisee=None)
    assert lot.statut == "range", lot.message
    assert (r / "Series" / "NCIS" / "S17" / "NCIS.S17E01.1080p.Multi.mkv").is_file()
    assert (r / "Series" / "NCIS" / "S03" / "NCIS.S03E01.mkv").is_file()
    assert (r / "Series" / "NCIS Origins" / "NCIS.Origins.S01" / "NCIS.Origins.S01E01.mkv").is_file()
    assert (r / "Series" / "Tony&Ziva" / "NCIS.Tony.and.Ziva.S01E01.mkv").is_file()

    # Après le scan : la sous-série remontée a ses saisons proposées comme toute série.
    await Scanner(depot, emp, Exclusions()).executer()
    await plan.calculer(db_session, depot, emp, ia=None)
    props = {x.chemin: x for x in (await db_session.execute(select(PlanProposition))).scalars().all()}
    p = props["Series/NCIS Origins/NCIS.Origins.S01"]
    assert (p.destination, p.contenu, p.statut) == ("Series/NCIS Origins/S01", True, "proposee")
    p = props["Series/Tony&Ziva/NCIS.Tony.and.Ziva.S01E01.mkv"]
    assert (p.destination, p.statut) == ("Series/Tony&Ziva/S01", "proposee")

    lot = await deplacements.annuler(db_session, lot, "tclement", emp)
    assert lot.statut == "annule", lot.message
    assert (r / "Series" / "NCIS" / "NCIS Origins" / "NCIS.Origins.S01" / "NCIS.Origins.S01E01.mkv").is_file()
    assert (r / "Series" / "NCIS" / "NCIS" / "NCIS.S17" / "NCIS.S17E01.1080p.Multi.mkv").is_file()
