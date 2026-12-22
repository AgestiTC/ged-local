"""
Rangement › Photos, étape 4 : d'un emplacement à l'autre (copie, contrôle de l'empreinte, original en quarantaine).

Deux partages en mémoire (`homes` et `photo`), aucun réseau, données fictives. On vérifie que l'original ne quitte sa
place qu'une fois la copie relue et identique, que rien n'est jamais supprimé, et que l'annulation ne retire une copie
que si l'original est revenu.
"""

from datetime import datetime

import pytest
from fakes.depot_memoire import DepotMemoire
from smb.base import NotConnectedError
from smb.smb_structs import OperationFailure
from sqlalchemy import select
from test_scan_smb import ConnexionNas, NasFictif

from models.document import Document
from models.plan_classement import PlanProposition
from models.reorg import ReorgMove
from services.rangement import deplacements, emplacement_smb, service
from services.rangement import photos_decisions as pd
from services.rangement.photos_a_ranger import situer
from services.smb_session import SessionSmb

HOTE = "192.0.2.70"
ORIGINAL = b"\xff\xd8photo-de-vacances" * 50
VERS = f"smb://{HOTE}/photo/2024/2024-10"


class _Refus:
    status = 0xC0000022   # STATUS_ACCESS_DENIED


class ConnexionFichiers(ConnexionNas):
    """La connexion du faux NAS, plus la lecture d'un fichier entier et l'écriture (`storeFile`)."""

    def retrieveFile(self, partage, chemin, fh, **_):
        self._verifier("retrieveFile")
        if self.srv.arbre.get(chemin) is None:
            raise OperationFailure("absent", [])
        fh.write(self.srv.arbre[chemin])
        return 0, len(self.srv.arbre[chemin])

    def storeFile(self, partage, chemin, fh, **_):
        self._verifier("storeFile")
        if self.srv.refuser_ecriture:
            raise OperationFailure("refusé", [_Refus()])
        donnees = fh.read()
        self.srv.arbre[chemin] = self.srv.abimer(donnees)
        return len(donnees)


class Partage(NasFictif):
    def __init__(self, arbre):
        super().__init__(arbre)
        self.refuser_ecriture = False
        self.abimer = lambda d: d

    def connecter(self):
        self.connexions += 1
        return ConnexionFichiers(self)


@pytest.fixture
def depot(monkeypatch) -> DepotMemoire:
    d = DepotMemoire()
    monkeypatch.setattr(service, "fabrique", lambda: d)
    return d


@pytest.fixture
def partages(monkeypatch) -> dict[str, Partage]:
    p = {"homes": Partage({"/tclement": None, "/tclement/Vacances": None, "/tclement/Vacances/a.jpg": ORIGINAL}),
         "photo": Partage({"/#recycle": None})}

    async def session_de(emp, ouvrir=None):
        return SessionSmb(HOTE, emp.partage, "svc", "fictif", connecter=p[emp.partage].connecter)
    monkeypatch.setattr(emplacement_smb, "session_de", session_de)
    return p


async def _pret(db, depot, destination=VERS):
    for t in (PlanProposition, ReorgMove, Document):
        await db.execute(t.__table__.delete())
    depart = await depot.creer_emplacement("tclement", f"smb://{HOTE}/homes/tclement", source="smb", source_id="s",
                                           partage="homes", sous_dossier="/tclement")
    arrivee = await depot.creer_emplacement("Photos", f"smb://{HOTE}/photo", source="smb", source_id="s",
                                            partage="photo", sous_dossier="/")
    db.add(PlanProposition(emplacement_id=depart.id, chemin="Vacances/a.jpg", est_dossier=False, taille=len(ORIGINAL),
                           destination=destination, par="photos", statut="validee"))
    db.add(Document(chemin=f"{depart.racine}/Vacances/a.jpg", nom="a.jpg", extension="jpg", hash_sha256="h" * 64,
                    taille_octets=len(ORIGINAL), statut="catalogued"))
    await db.commit()
    return depart, arrivee


async def _journal(db):
    return {(m.origine, m.chemin_source, m.chemin_dest, m.annule_le is not None)
            for m in (await db.execute(select(ReorgMove))).scalars().all()}


async def _fiche(db):
    return (await db.execute(select(Document.chemin))).scalar_one()


# --------------------------------------------------------------------------- #
# Copier, contrôler, mettre en quarantaine — puis annuler                       #
# --------------------------------------------------------------------------- #
async def test_transfert_puis_annulation(db_session, depot, partages):
    depart, arrivee = await _pret(db_session, depot)
    ops = await deplacements.apercu(db_session, depot, depart, origine="photos")
    assert ops == [{"proposition_id": ops[0]["proposition_id"], "source": "Vacances/a.jpg", "dossier": VERS,
                    "nom": "a.jpg", "renomme": False, "est_dossier": False, "taille": len(ORIGINAL), "nom_prevu": None,
                    "suppression": False, "transfert": True, "vers_emplacement_id": arrivee.id}]

    lot = await deplacements.creer_lot(db_session, depot, depart, "essai", "tclement", origine="photos")
    await deplacements.appliquer(db_session, lot, depart, racine_autorisee=None, depot=depot)
    assert lot.statut == "range", lot.message
    homes, photo = partages["homes"].arbre, partages["photo"].arbre
    assert photo["/2024/2024-10/a.jpg"] == ORIGINAL                                   # la copie, identique
    assert "/tclement/Vacances/a.jpg" not in homes                                    # l'original a quitté sa place…
    assert homes["/tclement/DOUBLON-MATOTEQUE/Vacances/a.jpg"] == ORIGINAL            # … pour la quarantaine, intact
    src = f"smb://{HOTE}/homes/tclement/Vacances/a.jpg"
    copie = f"smb://{HOTE}/photo/2024/2024-10/a.jpg"
    assert await _journal(db_session) == {
        ("rangement_copie", src, copie, False),
        ("rangement", src, f"smb://{HOTE}/homes/tclement/DOUBLON-MATOTEQUE/Vacances/a.jpg", False)}
    assert await _fiche(db_session) == copie                                          # la fiche GED suit la photo
    p = (await db_session.execute(select(PlanProposition))).scalar_one()
    assert p.statut == "rangee"

    await deplacements.annuler(db_session, lot, "tclement", depart, depot)
    assert lot.statut == "annule", lot.message
    assert homes["/tclement/Vacances/a.jpg"] == ORIGINAL                              # l'original est revenu
    assert "/2024/2024-10/a.jpg" not in photo
    assert photo["/#recycle/2024/2024-10/a.jpg"] == ORIGINAL                          # la copie : corbeille, pas effacée
    assert await _fiche(db_session) == src
    journal = await _journal(db_session)
    assert ("quarantaine", copie, f"smb://{HOTE}/photo/#recycle/2024/2024-10/a.jpg", False) in journal
    assert all(annule for origine, *_, annule in journal if origine != "quarantaine")


async def test_une_copie_abimee_ne_retire_pas_l_original(db_session, depot, partages):
    depart, _ = await _pret(db_session, depot)
    partages["photo"].abimer = lambda d: d[:-1] + b"?"
    lot = await deplacements.creer_lot(db_session, depot, depart, "essai", "tclement", origine="photos")
    await deplacements.appliquer(db_session, lot, depart, racine_autorisee=None, depot=depot)
    assert lot.statut == "refuse" and "empreinte" in lot.message
    assert partages["homes"].arbre["/tclement/Vacances/a.jpg"] == ORIGINAL            # l'original n'a pas bougé
    assert "/2024/2024-10/a.jpg" not in partages["photo"].arbre                       # la mauvaise copie est écartée
    assert "/#recycle/2024/2024-10/a.jpg" in partages["photo"].arbre
    assert await _journal(db_session) == set()


async def test_sans_droit_d_ecrire_sur_photo_rien_ne_bouge(db_session, depot, partages):
    depart, _ = await _pret(db_session, depot)
    partages["photo"].refuser_ecriture = True
    lot = await deplacements.creer_lot(db_session, depot, depart, "essai", "tclement", origine="photos")
    await deplacements.appliquer(db_session, lot, depart, racine_autorisee=None, depot=depot)
    assert lot.statut == "refuse" and "droit d'écrire" in lot.message
    assert partages["homes"].arbre["/tclement/Vacances/a.jpg"] == ORIGINAL
    assert await _journal(db_session) == set()


async def test_une_place_prise_a_l_arrivee_donne_un_nom_suffixe(db_session, depot, partages):
    depart, _ = await _pret(db_session, depot)
    partages["photo"].arbre.update({"/2024": None, "/2024/2024-10": None, "/2024/2024-10/A.JPG": b"autre"})
    lot = await deplacements.creer_lot(db_session, depot, depart, "essai", "tclement", origine="photos")
    await deplacements.appliquer(db_session, lot, depart, racine_autorisee=None, depot=depot)
    assert lot.statut == "range", lot.message
    assert partages["photo"].arbre["/2024/2024-10/A.JPG"] == b"autre"                 # rien d'écrasé
    assert partages["photo"].arbre["/2024/2024-10/a_(2).jpg"] == ORIGINAL


async def test_l_annulation_garde_la_copie_si_l_original_ne_revient_pas(db_session, depot, partages):
    depart, _ = await _pret(db_session, depot)
    lot = await deplacements.creer_lot(db_session, depot, depart, "essai", "tclement", origine="photos")
    await deplacements.appliquer(db_session, lot, depart, racine_autorisee=None, depot=depot)
    partages["homes"].arbre["/tclement/Vacances/a.jpg"] = b"un autre fichier"         # la place a été reprise
    await deplacements.annuler(db_session, lot, "tclement", depart, depot)
    assert lot.statut == "annule_partiel", lot.message
    assert partages["photo"].arbre["/2024/2024-10/a.jpg"] == ORIGINAL                 # la copie reste : seul exemplaire
    assert partages["homes"].arbre["/tclement/DOUBLON-MATOTEQUE/Vacances/a.jpg"] == ORIGINAL


async def test_sans_emplacement_d_arrivee_rien_n_est_propose(db_session, depot, partages):
    depart, _ = await _pret(db_session, depot, destination=f"smb://{HOTE}/homes/MLB/Photos")
    assert await deplacements.apercu(db_session, depot, depart, origine="photos") == []


async def test_un_lot_de_transferts_ne_se_range_pas_par_le_montage(db_session, depot, partages):
    depart, _ = await _pret(db_session, depot)
    lot = await deplacements.creer_lot(db_session, depot, depart, "essai", "tclement", origine="photos")
    local = await depot.creer_emplacement("disque", "/srv/x")
    with pytest.raises(deplacements.RangementRefuse):
        await deplacements.appliquer(db_session, lot, local, racine_autorisee=None, depot=depot)


# --------------------------------------------------------------------------- #
# Règles                                                                        #
# --------------------------------------------------------------------------- #
def test_la_quarantaine_et_la_corbeille_ne_sont_jamais_a_ranger():
    assert situer(f"smb://{HOTE}/homes/Tom/DOUBLON-MATOTEQUE/Vacances/a.jpg")[0] == "ignoree"
    assert situer(f"smb://{HOTE}/homes/Tom/#recycle/a.jpg")[0] == "ignoree"
    assert situer(f"smb://{HOTE}/homes/Tom/Vacances/a.jpg")[0] == "ailleurs"


def test_preparer_vers_photo_garde_l_adresse_d_arrivee():
    le = datetime(2024, 10, 2, 9, 30)
    tom = f"smb://{HOTE}/homes/Tom"
    retenues, _ = pd.choisir([(f"{tom}/Vacances/a.jpg", 10, le)], {f"{tom}/Vacances": ("commun", "mois")}, tom,
                             [f"smb://{HOTE}/photo"])
    assert [(c.chemin, c.vers) for c in retenues] == [(f"{tom}/Vacances/a.jpg", VERS)]


async def test_un_quota_atteint_pendant_l_ecriture_ne_laisse_pas_de_copie_partielle(db_session, depot, partages):
    depart, _ = await _pret(db_session, depot)
    srv = partages["photo"]

    def ecrire_a_moitie(self, partage, chemin, fh, **_):
        srv.arbre[chemin] = fh.read()[:10]
        raise OperationFailure("disque plein", [])
    ConnexionFichiers.storeFile, ancien = ecrire_a_moitie, ConnexionFichiers.storeFile
    try:
        lot = await deplacements.creer_lot(db_session, depot, depart, "essai", "tclement", origine="photos")
        await deplacements.appliquer(db_session, lot, depart, racine_autorisee=None, depot=depot)
    finally:
        ConnexionFichiers.storeFile = ancien
    assert lot.statut == "refuse"
    assert "/2024/2024-10/a.jpg" not in srv.arbre                                     # la copie tronquée est écartée
    assert partages["homes"].arbre["/tclement/Vacances/a.jpg"] == ORIGINAL


async def test_une_coupure_pendant_la_quarantaine_garde_et_journalise_la_copie(db_session, depot, partages):
    depart, _ = await _pret(db_session, depot)
    homes = partages["homes"]

    renommer, attributs = ConnexionFichiers.rename, ConnexionFichiers.getAttributes

    def couper(self, partage, src, dst, **kw):
        if self.srv is not homes:
            return renommer(self, partage, src, dst, **kw)
        homes.eteint = True                     # le NAS tombe pendant le renommage : on ne sait plus où est l'original
        raise ConnectionResetError("coupure")

    def stat_coupe(self, partage, chemin, **kw):
        if self.srv.eteint:
            raise NotConnectedError("coupure")
        return attributs(self, partage, chemin, **kw)
    ConnexionFichiers.rename, ConnexionFichiers.getAttributes = couper, stat_coupe
    try:
        lot = await deplacements.creer_lot(db_session, depot, depart, "essai", "tclement", origine="photos")
        await deplacements.appliquer(db_session, lot, depart, racine_autorisee=None, depot=depot)
    finally:
        ConnexionFichiers.rename, ConnexionFichiers.getAttributes = renommer, attributs
        homes.eteint = False
    assert lot.statut == "refuse" and "copie gardée" in lot.message
    assert partages["photo"].arbre["/2024/2024-10/a.jpg"] == ORIGINAL                 # la copie prouvée reste
    assert homes.arbre["/tclement/Vacances/a.jpg"] == ORIGINAL                        # l'original n'a pas bougé
    src = f"smb://{HOTE}/homes/tclement/Vacances/a.jpg"
    assert await _journal(db_session) == {("rangement_copie", src, f"smb://{HOTE}/photo/2024/2024-10/a.jpg", False)}
