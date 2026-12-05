"""
Tests — amorçage de la liste blanche réseau au déploiement (étape 2). Données fictives ; DNS simulé
(conftest : tout nom résout vers une adresse publique, sauf mention contraire).
"""

import uuid

import pytest
from sqlalchemy import select

from models.agenda import AgendaSource
from models.config import Config
from models.dav import DavCompte
from models.mail import MailCompte
from services import crypto, reseau_amorcage as ra
from services import runtime_config

UID = uuid.uuid4()


async def _valeur(db, cle):
    return (await db.execute(select(Config.valeur).where(Config.cle == cle))).scalar_one_or_none()


def _boite(imap="imap.exemple.test", smtp=None):
    return MailCompte(utilisateur_id=UID, libelle="b", adresse="a@exemple.test", imap_hote=imap,
                      identifiant="a", smtp_hote=smtp)


@pytest.mark.asyncio
async def test_compte_imap_lan_est_inscrit(db_session):
    db_session.add(_boite("192.168.42.50", smtp="192.168.42.51"))
    await db_session.commit()
    ajoutes = await ra.amorcer(db_session)
    assert ajoutes == ["192.168.42.50", "192.168.42.51"]
    assert await _valeur(db_session, "reseau_hotes_autorises") == "192.168.42.50, 192.168.42.51"
    assert await _valeur(db_session, ra.DRAPEAU) == "1"


@pytest.mark.asyncio
async def test_toutes_les_sources_sont_collectees_et_les_hotes_publics_ignores(db_session):
    db_session.add_all([
        _boite("imap.exemple.test"),                                  # public : ignoré
        DavCompte(utilisateur_id=UID, libelle="nas", identifiant="u", url_caldav="https://192.168.42.10:5001/caldav/",
                  url_carddav="https://192.168.42.10:5001/carddav/"),
        AgendaSource(utilisateur_id=UID, type="ics", libelle="i", url_chiffree=crypto.encrypt("http://10.0.0.7/a.ics")),
        AgendaSource(utilisateur_id=UID, type="caldav", libelle="c", url="https://192.168.42.11/dav/",
                     url_lecture_chiffree=crypto.encrypt("http://10.0.0.8/b.ics")),
    ])
    db_session.add(Config(cle="bookstack_url", valeur="http://192.168.42.20:6875"))   # hors garde : pas amorcé
    await db_session.commit()
    ajoutes = await ra.amorcer(db_session)
    assert set(ajoutes) == {"192.168.42.10", "10.0.0.7", "192.168.42.11", "10.0.0.8"}
    assert "192.168.42.20" not in ajoutes
    assert "imap.exemple.test" not in ajoutes


@pytest.mark.asyncio
async def test_nom_qui_resout_vers_le_lan_est_inscrit(db_session, monkeypatch):
    from services import destination_publique as dp
    monkeypatch.setattr(dp, "_resoudre_sync",
                        lambda h, p: {"192.168.42.9"} if h == "nas.maison" else {"93.184.216.34"})
    db_session.add(_boite("nas.maison"))
    await db_session.commit()
    assert await ra.amorcer(db_session) == ["nas.maison"]


@pytest.mark.asyncio
async def test_base_sans_comptes_cle_vide_et_drapeau_pose(db_session):
    assert await ra.amorcer(db_session) == []
    assert await _valeur(db_session, "reseau_hotes_autorises") is None
    assert await _valeur(db_session, ra.DRAPEAU) == "1"


@pytest.mark.asyncio
async def test_rejouee_ne_change_rien(db_session):
    db_session.add(_boite("192.168.42.50"))
    await db_session.commit()
    await ra.amorcer(db_session)
    db_session.add(_boite("192.168.42.99"))     # nouvel hôte LAN après le déploiement : à ajouter par l'admin
    await db_session.commit()
    assert await ra.amorcer(db_session) is None
    assert await _valeur(db_session, "reseau_hotes_autorises") == "192.168.42.50"


@pytest.mark.asyncio
async def test_liste_deja_renseignee_non_touchee(db_session):
    db_session.add_all([Config(cle="reseau_hotes_autorises", valeur="nas.maison"), _boite("192.168.42.50")])
    await db_session.commit()
    assert await ra.amorcer(db_session) == []
    assert await _valeur(db_session, "reseau_hotes_autorises") == "nas.maison"
    assert await _valeur(db_session, ra.DRAPEAU) == "1"


@pytest.mark.asyncio
async def test_resolution_qui_depasse_le_delai_hote_quand_meme_ajoute(db_session, monkeypatch):
    import time
    from services import destination_publique as dp
    monkeypatch.setattr(ra, "DELAI_HOTE_S", 0.05)

    def lent(hote, port):
        time.sleep(0.3)
        return {"93.184.216.34"}
    monkeypatch.setattr(dp, "_resoudre_sync", lent)
    db_session.add(_boite("nas.maison"))
    await db_session.commit()
    assert "nas.maison" in await ra.amorcer(db_session)
    assert await _valeur(db_session, ra.DRAPEAU) == "1"
    assert "nas.maison" in (await _valeur(db_session, "reseau_hotes_autorises"))


@pytest.mark.asyncio
async def test_resolution_qui_leve_timeout_hote_quand_meme_ajoute(db_session, monkeypatch):
    from services import destination_publique as dp

    def echec(hote, port):
        raise TimeoutError("dns")
    monkeypatch.setattr(dp, "_resoudre_sync", echec)
    db_session.add(_boite("nas.maison"))
    await db_session.commit()
    assert "nas.maison" in await ra.amorcer(db_session)
    assert await _valeur(db_session, ra.DRAPEAU) == "1"
