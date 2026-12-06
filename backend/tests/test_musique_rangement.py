"""Rangement — la musique par artiste et album (06/12/2026). Données fictives, aucun réseau."""

import httpx
import pytest
from fakes.depot_memoire import DepotMemoire
from sqlalchemy import select

from models.document import Document
from models.job import Job
from models.plan_classement import PlanAlbum, PlanProposition
from services import job_worker, prompts, runtime_config
from services.rangement import deplacements, musique, musique_plan, musique_plex, plan, service
from services.rangement import plex as plex_client
from services.rangement.depot import Element
from services.rangement.musique import Piste
from services.rangement.plex import BibliothequeMusique, PistePlex

B = "Musiques"


def _p(chemin, artiste="", album="", annee=None, artiste_album="", h="", taille=10):
    return Piste(chemin, taille, h or chemin, artiste, artiste_album, album, annee)


def _album(dossier, n, artiste, album, annee=None, **k):
    return [_p(f"{dossier}/{i:02d}.mp3", artiste, album, annee, **k) for i in range(1, n + 1)]


def _dest(p):
    return musique.destination(B, p.artiste, p.album, p.annee, p.compilation, p.disque)


# ── textes ────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("a, b", [("The Beatles", "Beatles"), ("Téléphone", "TELEPHONE"),
                                  ("Simon & Garfunkel", "Simon and Garfunkel"), ("AC/DC", "AC-DC")])
def test_cle(a, b):
    assert musique.cle(a) == musique.cle(b)


@pytest.mark.parametrize("brut, attendu", [
    ("Unknown Artist", ""), ("Artiste inconnu (1)", ""), (None, ""), ('["Placebo", "x"]', "Placebo"),
    ("BÃ©nabar", ""), ("  Air \x00", "Air"), ("www.site.example", ""), ("Track 3", "")])
def test_etiquettes_douteuses(brut, attendu):
    assert musique.texte_etiquette(brut) == attendu


def test_destination_et_noms_de_dossier():
    assert musique.destination(B, "AC/DC", "Live: 1992.", 1992, False) == "Musiques/AC-DC/Live- 1992"
    assert musique.destination(B, "", "Hits", 2001, True) == "Musiques/Compilations/Hits (2001)"
    assert musique.destination(B, "..", "x", None, False) == ""          # jamais de remontée de dossier
    assert musique.destination("", "Air", "Moon Safari", 1998, False, "CD 2") == "Air/Moon Safari (1998)/CD 2"
    assert musique.album_sans_disque("Alchemy (CD 2)") == ("Alchemy", "CD 2")
    assert musique.album_sans_disque("CD 1") == ("CD 1", "")


@pytest.mark.parametrize("partage, sous, attendu", [("music", "/", "Musiques"), ("music", "/Musiques", ""),
                                                    ("media", "/", None), ("music", "/Livres Audio", None)])
def test_base(partage, sous, attendu):
    assert musique.base_de(partage, sous) == attendu


# ── albums ────────────────────────────────────────────────────────────────
def test_un_dossier_d_un_seul_album_part_entier_et_l_orthographe_est_unifiee():
    a = musique.analyser(_album(f"{B}/02. Rock/x", 10, "The Beatles", "Help!", 1965)
                         + _album(f"{B}/y", 3, "Beatles", "Revolver", 1966), B)
    assert [(p.chemin, p.fichiers, _dest(p)) for p in a.proposees] == [
        (f"{B}/02. Rock/x", None, "Musiques/The Beatles/Help! (1965)"),
        (f"{B}/y", None, "Musiques/The Beatles/Revolver (1966)")]


def test_un_dossier_existant_l_emporte_sur_l_orthographe_des_etiquettes():
    [p] = musique.analyser(_album(f"{B}/x", 4, "PLACEBO", "Meds"), B, ["Placebo"]).proposees
    assert p.artiste == "Placebo"


def test_compilation_par_nombre_d_artistes_ou_artistes_divers():
    ps = [_p(f"{B}/c/{i}.mp3", f"Artiste {i}", "Hits", 1981) for i in range(8)]
    assert _dest(musique.analyser(ps, B).proposees[0]) == "Musiques/Compilations/Hits (1981)"
    ps = _album(f"{B}/d", 2, "X", "Duo", artiste_album="Various Artists")
    assert musique.analyser(ps, B).proposees[0].compilation


def test_invites_et_artiste_d_album_ne_font_pas_une_compilation():
    ps = [_p(f"{B}/a/{i}.mp3", f"Soprano feat. Invité {i}", "Cosmo") for i in range(6)]
    p = musique.analyser(ps, B).proposees[0]
    assert (p.artiste, p.compilation) == ("Soprano", False)


def test_deja_en_place_et_dossiers_personnels_laisses():
    a = musique.analyser(_album(f"{B}/Air/Moon Safari (1998)", 5, "Air", "Moon Safari", 1998)
                         + _album(f"{B}/[1- Favoris]/z", 5, "Z", "Zed"), B)
    assert a.proposees == [] and a.en_place == 1 and a.personnelles == 5
    assert musique.analyser(_album(f"{B}/[3- A ranger]/z", 5, "Z", "Zed"), B).proposees


def test_cd1_cd2_suivent_le_dossier_de_l_album():
    ps = _album(f"{B}/Live/CD1", 5, "Air", "Live", 2000) + _album(f"{B}/Live/Disc 2", 5, "Air", "Live", 2000)
    [p] = musique.analyser(ps, B).proposees
    assert p.chemin == f"{B}/Live" and p.fichiers is None and p.nb_pistes == 10


def test_un_dossier_qui_contient_d_autres_albums_ne_part_jamais_entier():
    ps = _album(f"{B}/Air", 4, "Air", "Talkie Walkie", 2004) + _album(f"{B}/Air/autre", 4, "Air", "10 000 Hz", 2001)
    par = {p.chemin: p for p in musique.analyser(ps, B).proposees}
    assert par[f"{B}/Air"].fichiers == ["01.mp3", "02.mp3", "03.mp3", "04.mp3"]
    assert par[f"{B}/Air/autre"].fichiers is None


def test_dossier_melange_seuls_les_groupes_sortent():
    ps = [_p(f"{B}/vrac{i}.mp3", "A", "Un") for i in range(3)] + [_p(f"{B}/seul.mp3", "B", "Deux")]
    a = musique.analyser(ps, B)
    assert [(p.chemin, p.fichiers) for p in a.proposees] == [(B, ["vrac0.mp3", "vrac1.mp3", "vrac2.mp3"])] and a.vrac == 1


def test_sans_etiquettes_a_identifier_puis_nom_du_dossier():
    a = musique.analyser([_p(f"{B}/TOTO - The Best Of/{i}.mp3") for i in range(3)], B)
    assert [d for d, _ in a.a_identifier] == [f"{B}/TOTO - The Best Of"] and not a.proposees
    assert musique.identite_du_nom(f"{B}/TOTO - The Best Of", B) == ("TOTO", "The Best Of", None)
    assert musique.identite_du_nom(f"{B}/01. Blues/Dan P/2016 - Intro", B) == ("Dan P", "Intro", 2016)
    assert musique.identite_du_nom(f"{B}/01. Blues/2016 - Intro", B) is None
    assert musique.identite_du_nom(f"{B}/GOLDMAN", B) is None
    assert musique.identite_du_nom(f"{B}/Avatar - Forest (2025) [FLAC 16Bits]", B) == ("Avatar", "Forest", 2025)


def test_noms_de_dossier_vus_sur_le_nas():
    n = musique.identite_du_nom
    assert n(f"{B}/Placebo/Black Market - VBR320", B) is None
    assert n(f"{B}/D B - L'intégrale/1978 - Le chanteur", B) == ("D B", "Le chanteur", 1978)
    assert n(f"{B}/Bee Gees 1963-2003/1977 - Andy Gibb - Flowing", B) == ("Andy Gibb", "Flowing", 1977)
    assert n(f"{B}/x/1977 - Live/1977 - Live (Disc 2)", B) is None


def test_annee_dans_l_album_et_artistes_multiples():
    p = musique.analyser(_album(f"{B}/a", 3, "Foo", "2007 - Echoes", 2010), B).proposees[0]
    assert _dest(p) == "Musiques/Foo/Echoes (2007)"
    p = musique.analyser([_p(f"{B}/b/{i}.mp3", f"Groupe, Invité {i}", "Zoo") for i in range(6)], B).proposees[0]
    assert (p.artiste, p.compilation) == ("Groupe", False)
    p = musique.analyser(_album(f"{B}/c", 3, "Acdc/Acdc", "Live"), B).proposees[0]
    assert p.artiste == "Acdc"


def test_reponse_ia_verifiee():
    r = {"dossiers": [{"numero": 1, "artiste": "Air", "album": "Moon", "annee": "1998", "confiance": 3},
                      {"numero": 9, "artiste": "X", "album": "Y"}, {"numero": "x"}, "n'importe quoi",
                      {"numero": 2, "artiste": "", "album": "Sans artiste"}]}
    lu = musique.lire_reponse_ia(r, 2)
    assert list(lu) == [1] and lu[1]["annee"] == 1998 and lu[1]["confiance"] == 1.0
    assert musique.lire_reponse_ia({}, 2) == {}


# ── copies ────────────────────────────────────────────────────────────────
def _inv(*pistes):
    return {p.chemin: p.taille for p in pistes}


def test_copies_a_la_racine_et_dossier_entier_double():
    garde = _album(f"{B}/Air", 5, "Air", "Moon")
    racine = _p("01.mp3", h=garde[0].chemin)
    double = [_p(f"{B}/vieux/Air/{i:02d}.mp3", h=garde[i].chemin) for i in (1, 2)]
    inv = _inv(*garde, racine, *double) | {f"{B}/vieux/Air/cover.jpg": 3}
    r = {c.chemin: c for c in musique.copies([*garde, racine, *double], inv, B, set())}
    assert set(r) == {"", f"{B}/vieux"} and r[""].fichiers == ["01.mp3"] and r[f"{B}/vieux"].fichiers is None


def test_copies_ne_casse_jamais_un_album_ni_un_dossier_personnel_ni_livres_audio():
    garde = _album(f"{B}/Air", 5, "Air", "Moon")
    melange = [_p(f"{B}/best/1.mp3", h=garde[0].chemin), _p(f"{B}/best/2.mp3")]
    perso = [_p(f"{B}/[1- Favoris]/a.mp3", h="p"), _p(f"{B}/[1- Nostalgie]/a.mp3", h="p")]
    livre = [_p("Livres Audio/l/1.mp3", h=garde[1].chemin)]
    tout = [*garde, *melange, *perso, *livre]
    assert musique.copies(tout, _inv(*tout), B, set()) == []


def test_une_copie_changee_depuis_l_indexation_n_en_est_pas_une():
    garde, copie = _p(f"{B}/a/1.mp3", h="h"), _p("1.mp3", h="h")
    assert musique.copies([garde, copie], {garde.chemin: 10, "1.mp3": 99}, B, set()) == []
    assert musique.copies([garde, copie], {"1.mp3": 10}, B, set()) == []   # l'exemplaire gardé a disparu


def test_un_exemplaire_est_toujours_garde():
    a = [_p(f"{B}/a/{i}.mp3", h=f"h{i}") for i in range(3)]
    b = [_p(f"{B}/b/{i}.mp3", h=f"h{i}") for i in range(3)]
    r = musique.copies([*a, *b], _inv(*a, *b), B, set())
    assert [c.chemin for c in r] == [f"{B}/b"]


def test_copies_d_un_autre_partage():
    ps = [_p("hdd/01. Musique/x/1.mp3", h="h1"), _p("hdd/01. Musique/y/2.mp3", h="h2"), _p("hdd/divers/3.mp3", h="h1")]
    inv = _inv(*ps) | {"hdd/divers/papier.pdf": 4}
    r = {c.chemin: c.fichiers for c in musique.copies(ps, inv, None, {"h1", "h2"})}
    assert r == {"hdd/01. Musique": None, "hdd/divers": ["3.mp3"]}


# ── base, routes, lots ────────────────────────────────────────────────────
@pytest.fixture
def depot(monkeypatch) -> DepotMemoire:
    d = DepotMemoire()
    monkeypatch.setattr(service, "fabrique", lambda: d)
    return d


async def _poser(db, depot, emp, pistes):
    """Pistes indexées ET vues au scan."""
    scan = await depot.ouvrir_scan(emp.id, "test")
    faits: set[str] = set()
    for p in pistes:
        morceaux = p.chemin.split("/")
        for i in range(1, len(morceaux)):
            d = "/".join(morceaux[:i])
            if d not in faits:
                faits.add(d)
                await depot.ajouter(emp.id, scan, "/".join(morceaux[:i - 1]),
                                    [Element(nom=morceaux[i - 1], est_dossier=True, taille=0, mtime=None)])
        await depot.ajouter(emp.id, scan, p.dossier,
                            [Element(nom=morceaux[-1], est_dossier=False, taille=p.taille, mtime=None)])
        meta = {"xmpDM:artist": p.artiste, "xmpDM:album": p.album, "xmpDM:releaseDate": str(p.annee or "")}
        db.add(Document(chemin=f"{emp.racine}/{p.chemin}", nom=morceaux[-1], extension="mp3", hash_sha256=p.hash,
                        taille_octets=p.taille, tika_metadata={k: v for k, v in meta.items() if v}))
    await db.commit()


@pytest.fixture
async def emp(depot, db_session):
    e = await depot.creer_emplacement("Musique", "smb://192.0.2.1/music", source="smb", source_id="s",
                                      partage="music", sous_dossier="/")
    air = _album(f"{B}/02. Rock/Moon", 3, "Air", "Moon Safari", 1998)
    await _poser(db_session, depot, e, [*air, *_album(f"{B}/inconnu", 3, "", ""), _p("01.mp3", h=air[0].chemin)])
    return e


async def _lignes(db):
    return {x.cle: x for x in (await db.execute(select(PlanAlbum))).scalars().all()}


ALBUM = f"album|{B}/02. Rock/Moon"


async def test_calcul_acceptation_lot(db_session, depot, emp):
    r = await musique_plan.calculer(db_session, depot, emp)
    assert (r["albums"], r["copies"], r["a_identifier"]) == (1, 1, 1)
    lignes = await _lignes(db_session)
    b = await musique_plan.accepter(db_session, depot, emp, list(lignes.values()), "tclement")
    assert b == {"acceptees": 2, "elements": 2, "deja_decides": 0, "introuvables": 0}
    ops = await deplacements.apercu(db_session, depot, emp)
    assert {(o["source"], o["dossier"], o["nom"]) for o in ops} == {
        ("01.mp3", "_Copies musique", "01.mp3"),
        *((f"{B}/02. Rock/Moon/0{i}.mp3", f"{B}/Air/Moon Safari (1998)", f"0{i}.mp3") for i in (1, 2, 3))}
    assert not any(o["suppression"] for o in ops)

    # le calcul du plan ne retire pas ces propositions, un recalcul musique garde l'acceptation
    await plan.calculer(db_session, depot, emp)
    await musique_plan.calculer(db_session, depot, emp)
    props = (await db_session.execute(select(PlanProposition).where(PlanProposition.par == "musique"))).scalars().all()
    assert len(props) == 2 and all(p.statut == "validee" for p in props)
    assert (await _lignes(db_session))[ALBUM].statut == "acceptee"

    assert (await musique_plan.revenir(db_session, [(await _lignes(db_session))[ALBUM]]))["reprises"] == 1
    assert len((await db_session.execute(select(PlanProposition).where(PlanProposition.par == "musique"))).scalars().all()) == 1


async def test_decision_prise_ailleurs_gardee(db_session, depot, emp):
    await musique_plan.calculer(db_session, depot, emp)
    db_session.add(PlanProposition(emplacement_id=emp.id, chemin=f"{B}/02. Rock/Moon", statut="refusee", taille=1))
    await db_session.commit()
    x = (await _lignes(db_session))[ALBUM]
    b = await musique_plan.accepter(db_session, depot, emp, [x], "t")
    assert b["deja_decides"] == 1 and b["acceptees"] == 0 and x.statut == "proposee"


async def test_ia_de_nuit(db_session, depot, emp):
    await musique_plan.calculer(db_session, depot, emp)
    vus = []

    async def ia(liste):
        vus.append(liste)
        return {"dossiers": [{"numero": 1, "artiste": "Zazie", "album": "Zen", "confiance": 0.8}]}

    async def panne(liste):
        raise TimeoutError

    assert "IA indisponible" in (await musique_plan.identifier_par_ia(db_session, depot, emp, panne))["message"]
    r = await musique_plan.identifier_par_ia(db_session, depot, emp, ia)
    assert r["reconnus"] == 1 and f"1. {B}/inconnu" in vus[0]
    assert (await _lignes(db_session))[f"album|{B}/inconnu"].source == "ia"
    await musique_plan.calculer(db_session, depot, emp)                       # un recalcul garde l'IA
    assert f"album|{B}/inconnu" in await _lignes(db_session)
    assert (await musique_plan.identifier_par_ia(db_session, depot, emp, ia))["vus"] == 0


async def test_emplacement_sans_scan_ou_autre_partage(db_session, depot, emp):
    autre = await depot.creer_emplacement("Homes", "smb://192.0.2.1/homes/x", source="smb", source_id="s",
                                          partage="homes", sous_dossier="/x")
    assert (await musique_plan.calculer(db_session, depot, autre))["statut"] == "ignore"
    await _poser(db_session, depot, autre, [_p("hdd/a/1.mp3", h=f"{B}/02. Rock/Moon/01.mp3")])
    r = await musique_plan.calculer(db_session, depot, autre)
    assert (r["albums"], r["copies"]) == (0, 1)
    x = next(x for x in (await _lignes(db_session)).values() if x.emplacement_id == autre.id)
    assert x.chemin == "hdd" and musique_plan.destination_de(autre, x) == "_Copies musique"


def test_classes_et_prompt():
    assert job_worker.classe_tache("plan_musique") == "io" and job_worker.classe_tache("plan_musique_ia") == "gpu"
    assert '"dossiers"' in prompts.rendre("rangement.musique", liste="1. x")


async def test_routes(client, db_session, depot, emp):
    u = "/api/inventaire/plan/musique"
    r1, r2 = await client.post(f"{u}/{emp.id}/chercher"), await client.post(f"{u}/{emp.id}/chercher")
    assert r1.status_code == 202 and r2.json()["statut"] == "deja_en_file"
    await musique_plan.calculer(db_session, depot, emp)
    d = (await client.get(u, params={"emplacement_id": emp.id})).json()
    assert d["concerne"] and d["musique"] and len(d["lignes"]) == 2
    album = next(x for x in d["lignes"] if x["type"] == "album")
    assert album["destination"] == "Musiques/Air/Moon Safari (1998)"
    i = album["id"]

    r = await client.patch(f"{u}/{emp.id}/{i}", json={"artiste": "Air", "album": "Moon", "annee": 1999})
    assert r.json()["destination"] == "Musiques/Air/Moon (1999)"
    await musique_plan.calculer(db_session, depot, emp)
    assert (await _lignes(db_session))[ALBUM].album == "Moon"                 # correction gardée
    assert (await client.patch(f"{u}/{emp.id}/{i}", json={"artiste": "", "album": "x"})).status_code == 400

    assert (await client.post(f"{u}/{emp.id}/ignorer", json={"ids": [i]})).json() == {"ignorees": 1}
    assert (await client.post(f"{u}/{emp.id}/reprendre", json={"ids": [i]})).json()["reprises"] == 1
    assert (await client.post(f"{u}/{emp.id}/accepter", json={"ids": [i, 9999]})).status_code == 404
    assert (await client.post(f"{u}/{emp.id}/accepter", json={"ids": []})).status_code == 422
    db_session.add(Job(type="plan_regles", statut="running", parametres={"emplacement_id": emp.id}))
    await db_session.commit()
    assert (await client.post(f"{u}/{emp.id}/accepter", json={"ids": [i]})).status_code == 409
    (await db_session.execute(select(Job).where(Job.statut == "running"))).scalar_one().statut = "completed"
    await db_session.commit()
    assert (await client.post(f"{u}/{emp.id}/accepter", json={"ids": [i]})).json()["acceptees"] == 1
    assert (await client.get(u, params={"emplacement_id": 999})).status_code == 404


# ── Plex ──────────────────────────────────────────────────────────────────
def _x(chemin, numero=1, titre="T", artiste="Air", album="Moon Safari", annee=1998, disque=1, **k):
    base = {"album_id": "a", "identifiee": True, "morceau_identifie": True}
    return PistePlex(f"/volume1/music/{chemin}", artiste, album, annee, disque, numero, titre, **(base | k))


def _index(*xs):
    return musique_plex.index([BibliothequeMusique(("/volume1/music/Musiques",), tuple(xs)),
                               BibliothequeMusique(("/volume1/music/Livres Audio",), (_x("Livres Audio/l.mp3"),))], B)


def test_plex_passe_avant_les_etiquettes():
    ps = _album(f"{B}/x", 3, "Acdc/Acdc", "flic of")
    plex = _index(*(_x(p.chemin, artiste="AC/DC", album="Flick of the Switch", annee=1983) for p in ps))
    assert len(plex) == 3                                                        # les livres audio n'y sont pas
    [p] = musique.analyser(musique_plex.completer(ps, plex), B).proposees
    assert (_dest(p), p.source) == (f"{B}/AC-DC/Flick of the Switch (1983)", "plex")
    # un album que Plex n'a pas reconnu : les étiquettes restent
    flou = _index(*(_x(p.chemin, artiste="?", identifiee=False) for p in ps))
    assert musique_plex.completer(ps, flou) == ps


def test_plex_disques_et_compilation():
    a, b = _album(f"{B}/x1", 3, "", ""), _album(f"{B}/x2", 3, "", "")
    plex = _index(*(_x(p.chemin, disque=n) for n, g in ((1, a), (2, b)) for p in g))
    r = musique.analyser(musique_plex.completer([*a, *b], plex), B).proposees
    assert [_dest(p) for p in r] == [f"{B}/Air/Moon Safari (1998)/CD 1", f"{B}/Air/Moon Safari (1998)/CD 2"]
    plex = _index(*(_x(p.chemin, artiste="Various Artists", album="Hits", artiste_piste=f"A{i}") for i, p in enumerate(a)))
    [p] = musique.analyser(musique_plex.completer(a, plex), B).proposees
    assert _dest(p) == f"{B}/Compilations/Hits (1998)"


def test_noms_des_morceaux():
    nom = musique_plex.nom_piste
    assert nom(_x("a", 3, "Sexy Boy"), "mp3") == "03 - Sexy Boy.mp3"
    assert nom(_x("a", 3, "Qui? / Moi", disque=2), "mp3", True) == "2-03 - Qui- - Moi.mp3"
    assert nom(_x("a", 3, "T", artiste="Various Artists", artiste_piste="Eternal"), "flac") == "03 - Eternal - T.flac"
    assert nom(_x("a", 0), "mp3") is None and nom(_x("a", morceau_identifie=False), "mp3") is None
    d = f"{B}/Air/M"
    plex = _index(_x(f"{d}/a.mp3", 1, "Un"), _x(f"{d}/b.mp3", 2, "Deux"), _x(f"{d}/c.mp3", 2, "Deux"),
                  _x(f"{d}/d.mp3", 4, "Pris"))
    r, conflits = musique_plex.renommages_du_dossier(d, ["a.mp3", "a.lrc", "b.mp3", "c.mp3", "d.mp3", "04 - Pris.mp3"], plex)
    assert r == {"a.mp3": "01 - Un.mp3", "a.lrc": "01 - Un.lrc"} and conflits == 3


async def test_titres_seulement_sur_les_albums_ranges(db_session, depot):
    emp = await depot.creer_emplacement("Musique", "smb://192.0.2.1/music", source="smb", source_id="s",
                                        partage="music", sous_dossier="/")
    ranges = _album(f"{B}/Air/Moon Safari (1998)", 2, "Air", "Moon Safari", 1998)
    await _poser(db_session, depot, emp, [*ranges, *_album(f"{B}/02. Rock/Moon", 3, "Air", "Autre", 1999)])
    plex = _index(*(_x(p.chemin, i, f"T{i}") for i, p in enumerate(ranges, 1)),
                  *(_x(f"{B}/02. Rock/Moon/0{i}.mp3", i) for i in (1, 2, 3)))
    r = await musique_plex.proposer_titres(db_session, depot, emp, plex)
    assert (r["dossiers"], r["proposees"]) == (1, 2)
    props = (await db_session.execute(select(PlanProposition))).scalars().all()
    assert {(p.chemin, p.nouveau_nom, p.statut) for p in props} == {
        (ranges[0].chemin, "01 - T1.mp3", "proposee"), (ranges[1].chemin, "02 - T2.mp3", "proposee")}
    props[0].statut = "validee"
    await db_session.commit()
    ops = await deplacements.apercu(db_session, depot, emp)
    assert [(o["renommage"], o["dossier"]) for o in ops] == [(True, f"{B}/Air/Moon Safari (1998)")]
    r = await musique_plex.proposer_titres(db_session, depot, emp, {})     # Plex ne connaît plus : l'ouverte part
    assert r["retirees"] == 1


async def test_route_titres_choisit_la_tache(client, db_session, depot, emp, monkeypatch):
    lu = runtime_config.effective
    monkeypatch.setattr(runtime_config, "effective", lambda c: "http://192.0.2.9:32400" if c == "plex_url" else lu(c))
    assert (await client.post(f"/api/inventaire/plan/titres/{emp.id}")).status_code == 202
    assert [j.type for j in (await db_session.execute(select(Job))).scalars()] == ["plan_musique_titres"]


async def test_lecture_de_la_bibliotheque_plex():
    def rep(req):
        assert req.headers["X-Plex-Token"] == "j"
        if req.url.path == "/library/sections":
            return httpx.Response(200, json={"MediaContainer": {"Directory": [
                {"key": "3", "type": "artist", "Location": [{"path": "/v/Livres Audio"}]},
                {"key": "7", "type": "artist", "Location": [{"path": "/v/Musiques"}]}]}})
        assert req.url.path == "/library/sections/7/all" and req.url.params["type"] == "10"
        return httpx.Response(200, json={"MediaContainer": {"Metadata": [{
            "title": "L’Été", "grandparentTitle": "Jean‐Jacques", "parentTitle": "X", "parentYear": 2001, "index": 5,
            "guid": "local://1", "parentGuid": "plex://album/1", "Media": [{"Part": [{"file": "/v/Musiques/a.mp3"}]}]}]}})
    async with httpx.AsyncClient(transport=httpx.MockTransport(rep)) as c:
        [b] = await plex_client.bibliotheques_musique("http://p/", "j\n", "Musiques", c)
    [p] = b.pistes
    assert (p.artiste, p.titre, p.numero, p.identifiee, p.morceau_identifie) == ("Jean-Jacques", "L'Été", 5, True, False)


def test_deux_exemplaires_du_meme_album_ne_se_melangent_pas():
    a = _album(f"{B}/a", 3, "Air", "Moon", 1998, taille=90)
    b = _album(f"{B}/b", 3, "Air", "Moon", 1998, taille=20)
    r = {p.chemin: _dest(p) for p in musique.analyser([*a, *b], B).proposees}
    assert r == {f"{B}/a": f"{B}/Air/Moon (1998)", f"{B}/b": f"{B}/Air/Moon (version 2) (1998)"}
    # une fois rangés tous les deux, plus rien à proposer ; et le premier rangé garde sa place
    range_a = _album(f"{B}/Air/Moon (1998)", 3, "Air", "Moon", 1998)
    range_b = _album(f"{B}/Air/Moon (version 2) (1998)", 3, "Air", "Moon", 1998)
    assert musique.analyser([*range_a, *range_b], B).proposees == []
    assert [_dest(p) for p in musique.analyser([*range_a, *b], B).proposees] == [f"{B}/Air/Moon (version 2) (1998)"]
