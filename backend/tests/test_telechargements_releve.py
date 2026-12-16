"""
SeedMover piloté par Matothèque — étape 5, la relève : les transferts terminés ou en échec arrivent dans la cloche,
une seule fois. Données FICTIVES.
"""
import httpx
import pytest
from sqlalchemy import select

from models.notification import Notification
from models.telechargements import SeedmoverConnecteur
from services import crypto, scheduler
from services.telechargements import client as sm_client
from services.telechargements import releve
from tests.test_telechargements_connexion import COMPTE, MDP, URL, FauxSeedMover


def _t(i, statut, nom, erreur=None):
    return {"id": i, "name": nom, "status": statut, "error": erreur, "src_conn": "sb", "dst_conn": "nas"}


class FauxHistorique(FauxSeedMover):
    def __init__(self) -> None:
        super().__init__()
        self.historique: list[dict] = []
        self.eteint = False

    def __call__(self, req: httpx.Request) -> httpx.Response:
        if self.eteint:
            raise httpx.ConnectError("éteint")
        rep = super().__call__(req)
        if rep.status_code == 200 and req.url.path == "/api/history":
            return httpx.Response(200, json={"ok": True, "data": {"limit": 100, "offset": 0,
                                                                   "transfers": list(reversed(self.historique))}})
        return rep


@pytest.fixture
def faux(monkeypatch):
    f = FauxHistorique()
    monkeypatch.setattr(sm_client, "TRANSPORT", httpx.MockTransport(f))
    return f


@pytest.fixture
async def connecteur(db_session):
    c = SeedmoverConnecteur(url=URL, mode="compte", compte=COMPTE, secret_chiffre=crypto.encrypt(MDP))
    db_session.add(c)
    await db_session.commit()
    return c


async def _cloche(db):
    return list((await db.execute(select(Notification).order_by(Notification.created_at))).scalars())


@pytest.mark.asyncio
async def test_premiere_releve_ne_deverse_pas_l_historique(db_session, faux, connecteur):
    faux.historique = [_t(1, "done", "Ancien film"), _t(2, "error", "Ancien échec", "disque plein")]
    assert await releve.relever(db_session) == {"etat": "ok", "termines": 0, "echecs": 0}
    assert connecteur.dernier_transfert_signale == 2 and await _cloche(db_session) == []


@pytest.mark.asyncio
async def test_signale_une_seule_fois(db_session, faux, connecteur):
    connecteur.dernier_transfert_signale = 2
    faux.historique = [_t(1, "done", "Ancien"), _t(3, "done", "Film A"), _t(4, "cancelled", "Annulé"),
                       _t(5, "error", "Série B", "Espace disque insuffisant"), _t(6, "done", "Film C")]
    r = await releve.relever(db_session)
    await db_session.commit()
    assert r == {"etat": "ok", "termines": 2, "echecs": 1}
    notifs = await _cloche(db_session)
    assert {n.type for n in notifs} == {"telechargements_termines", "telechargements_echecs"}
    termines = next(n for n in notifs if n.type == "telechargements_termines")
    assert termines.titre == "2 téléchargements terminés" and "Film A" in termines.contenu and "Annulé" not in termines.contenu
    echec = next(n for n in notifs if n.type == "telechargements_echecs")
    assert echec.titre == "1 téléchargement en échec" and "Espace disque insuffisant" in echec.contenu
    assert all(n.pour_role == "admin" for n in notifs)
    # Relève suivante sans rien de neuf : rien de plus.
    assert await releve.relever(db_session) == {"etat": "ok", "termines": 0, "echecs": 0}
    assert len(await _cloche(db_session)) == 2 and connecteur.dernier_transfert_signale == 6


@pytest.mark.asyncio
async def test_longue_liste_abregee(db_session, faux, connecteur):
    connecteur.dernier_transfert_signale = 0
    faux.historique = [_t(i, "done", f"Épisode {i}") for i in range(1, 13)]
    await releve.relever(db_session)
    await db_session.commit()
    (n,) = await _cloche(db_session)
    assert n.titre == "12 téléchargements terminés" and n.contenu.endswith("… et 4 autres")


@pytest.mark.asyncio
async def test_eteint_sans_bruit(db_session, faux, connecteur):
    connecteur.dernier_transfert_signale = 0
    faux.eteint = True
    assert (await releve.relever(db_session))["etat"] == "injoignable"
    assert await _cloche(db_session) == [] and connecteur.dernier_transfert_signale == 0


@pytest.mark.asyncio
async def test_identifiants_refuses_pas_d_insistance(db_session, faux, connecteur):
    connecteur.secret_chiffre = crypto.encrypt("faux-mot-de-passe")
    assert (await releve.relever(db_session))["etat"] == "refuse"
    connexions = faux.connexions
    assert (await releve.relever(db_session))["etat"] == "inactif"
    assert faux.connexions == connexions          # la relève ne retente pas : le compte ne se verrouille pas


@pytest.mark.asyncio
async def test_pas_reglee(db_session):
    assert (await releve.relever(db_session))["etat"] == "inactif"


def test_planificateur_declare():
    assert "seedmover" in [p.nom for p in scheduler.PLANIFICATEURS]
