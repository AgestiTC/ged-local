"""
Veille, relevé automatique (plan-veille-thematique, étape 2). Transport simulé : AUCUNE vraie sortie réseau.

Acceptation : interrupteur éteint = aucune requête ; allumé, seul un dossier coché est relevé ; un dossier relevé
il y a moins de 6 h n'est pas relu ; plafond de taille ; pause après 10 erreurs de suite.
"""
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from models.dossier import DossierThematique
from models.flux_rss import FluxRss, VeilleItem
from services import acces, rss_service, runtime_config, veille_auto

_FLUX = (b'<?xml version="1.0"?><rss version="2.0"><channel><title>Fictif</title>'
         b'<item><title>Article A</title><link>https://exemple.test/a</link><guid>a</guid></item>'
         b'<item><title>Article B</title><link>https://exemple.test/b</link><guid>b</guid></item>'
         b'</channel></rss>')
MAINTENANT = datetime(2026, 12, 26, 12, tzinfo=timezone.utc)


class Faux:
    """Faux serveur de flux : compte les requêtes, répond par `reponse` (ou 200 + _FLUX)."""

    def __init__(self, reponse=None):
        self.appels: list[str] = []
        self.reponse = reponse

    def transport(self) -> httpx.MockTransport:
        def repondre(req: httpx.Request) -> httpx.Response:
            self.appels.append(str(req.url))
            return self.reponse(req) if self.reponse else httpx.Response(200, content=_FLUX)
        return httpx.MockTransport(repondre)


@pytest.fixture
def reglages(monkeypatch):
    """Surcharges de réglages LOCALES au test (le cache des réglages est global au processus)."""
    monkeypatch.setattr(runtime_config, "_overrides", dict(runtime_config._overrides))

    def regler(active: bool, heures: int = 6):
        runtime_config._overrides["veille_auto_active"] = "true" if active else "false"
        runtime_config._overrides["veille_auto_heures"] = str(heures)
    return regler


async def _dossier(db, releve_auto=True, n_flux=1, veille_auto_le=None) -> DossierThematique:
    d = DossierThematique(titre="Veille fictive", slug=f"veille-{uuid.uuid4().hex[:8]}",
                          releve_auto=releve_auto, veille_auto_le=veille_auto_le)
    db.add(d)
    await db.flush()
    for i in range(n_flux):
        db.add(FluxRss(dossier_id=d.id, url=f"https://93.184.216.34/flux{i}-{d.slug}.xml"))
    await db.commit()
    return d


async def _items(db, d) -> int:
    return (await db.execute(select(func.count()).select_from(VeilleItem)
                             .where(VeilleItem.dossier_id == d.id))).scalar()


async def _flux(db, d) -> FluxRss:
    return (await db.execute(select(FluxRss).where(FluxRss.dossier_id == d.id))).scalar_one()


# ─── Les deux verrous ──────────────────────────────────────────────────────────

async def test_interrupteur_eteint_aucune_requete(db_session, reglages):
    reglages(active=False)
    await _dossier(db_session, releve_auto=True)
    faux = Faux()
    assert await veille_auto.passe(db_session, MAINTENANT, _transport=faux.transport()) == []
    assert faux.appels == []


async def test_par_defaut_tout_est_eteint(db_session):
    assert runtime_config.default_value("veille_auto_active") == "false"
    assert runtime_config.default_value("veille_auto_heures") == "6"
    d = DossierThematique(titre="Nouveau", slug=f"n-{uuid.uuid4().hex[:6]}")
    db_session.add(d)
    await db_session.commit()
    assert d.releve_auto is False


async def test_allume_seul_le_dossier_coche_est_releve(db_session, reglages):
    reglages(active=True)
    coche = await _dossier(db_session, releve_auto=True)
    pas_coche = await _dossier(db_session, releve_auto=False)
    faux = Faux()
    releves = await veille_auto.passe(db_session, MAINTENANT, _transport=faux.transport())
    assert [r["dossier_id"] for r in releves] == [str(coche.id)]
    assert len(faux.appels) == 1 and coche.slug in faux.appels[0]
    assert await _items(db_session, coche) == 2 and await _items(db_session, pas_coche) == 0
    await db_session.refresh(coche)
    assert coche.veille_auto_le is not None


# ─── Intervalle et réservation ─────────────────────────────────────────────────

async def test_releve_il_y_a_moins_de_6_h_pas_relu(db_session, reglages):
    reglages(active=True, heures=6)
    await _dossier(db_session, veille_auto_le=MAINTENANT - timedelta(hours=5))
    faux = Faux()
    assert await veille_auto.passe(db_session, MAINTENANT, _transport=faux.transport()) == []
    assert faux.appels == []
    # Une heure et une minute plus tard, il est dû.
    plus_tard = MAINTENANT + timedelta(hours=1, minutes=1)
    assert len(await veille_auto.passe(db_session, plus_tard, _transport=faux.transport())) == 1
    assert len(faux.appels) == 1


async def test_un_seul_processus_reserve_le_dossier(db_session, reglages):
    reglages(active=True)
    d = await _dossier(db_session)
    assert await veille_auto.reserver(db_session, d.id, MAINTENANT) is True
    assert await veille_auto.reserver(db_session, d.id, MAINTENANT) is False   # l'autre processus passe son tour


async def test_heures_bornees(reglages):
    reglages(active=True, heures=0)
    assert veille_auto.heures() == veille_auto.HEURES_MIN
    runtime_config._overrides["veille_auto_heures"] = "abc"
    assert veille_auto.heures() == 6


# ─── Plafond de taille ─────────────────────────────────────────────────────────

async def test_plafond_de_taille_lu_en_flux():
    enorme = b"<rss>" + b"x" * (rss_service.PLAFOND_VEILLE + 10) + b"</rss>"

    def en_morceaux(req):
        return httpx.Response(200, stream=httpx.ByteStream(enorme))   # sans Content-Length annoncé
    with pytest.raises(rss_service.FluxTropVolumineux):
        await rss_service.fetch_flux("https://93.184.216.34/gros.xml", _transport=httpx.MockTransport(en_morceaux))


async def test_plafond_annonce_coupe_avant_de_lire():
    lus = []

    class Corps(httpx.AsyncByteStream):
        async def __aiter__(self):
            lus.append(1)
            yield b"<rss/>"

    def annonce(req):
        return httpx.Response(200, headers={"Content-Length": str(rss_service.PLAFOND_VEILLE + 1)}, stream=Corps())
    with pytest.raises(rss_service.FluxTropVolumineux):
        await rss_service.fetch_flux("https://93.184.216.34/gros.xml", _transport=httpx.MockTransport(annonce))
    assert lus == []


async def test_un_catalogue_de_podcast_garde_un_plafond_plus_large():
    """6 Mo : coupé pour la veille, accepté pour la liste des épisodes (MAX_EPISODES)."""
    corps = _FLUX.replace(b"</channel>", b"<!--" + b"x" * (6 * 1024 * 1024) + b"--></channel>")
    t = httpx.MockTransport(lambda req: httpx.Response(200, content=corps))
    with pytest.raises(rss_service.FluxTropVolumineux):
        await rss_service.fetch_flux("https://93.184.216.34/p.xml", _transport=t)
    _, items = await rss_service.fetch_flux("https://93.184.216.34/p.xml", max_items=rss_service.MAX_EPISODES,
                                            _transport=t)
    assert len(items) == 2


async def test_flux_trop_gros_est_une_erreur_du_flux(db_session):
    d = await _dossier(db_session)
    t = httpx.MockTransport(lambda req: httpx.Response(200, content=b"x" * (rss_service.PLAFOND_VEILLE + 1)))
    recap = await rss_service.rafraichir_dossier(db_session, d.id, _transport=t)
    assert recap["flux"][0]["etat"].startswith("erreur: flux trop volumineux")


# ─── Pause après 10 erreurs ────────────────────────────────────────────────────

async def test_pause_apres_10_erreurs_puis_relance_manuelle(db_session, reglages):
    reglages(active=True)
    d = await _dossier(db_session)
    panne = Faux(lambda req: httpx.Response(403))
    for _ in range(rss_service.PAUSE_APRES):
        await rss_service.rafraichir_dossier(db_session, d.id, origine="auto", _transport=panne.transport())
    assert len(panne.appels) == rss_service.PAUSE_APRES
    f = await _flux(db_session, d)
    assert f.erreurs_suivies == rss_service.PAUSE_APRES

    # Le relevé AUTOMATIQUE saute désormais le flux : aucune requête.
    recap = await rss_service.rafraichir_dossier(db_session, d.id, origine="auto", _transport=panne.transport())
    assert len(panne.appels) == rss_service.PAUSE_APRES and recap["en_pause"] == 1

    # Le « Rafraîchir » MANUEL le retente ; un succès le relance.
    ok = Faux()
    recap = await rss_service.rafraichir_dossier(db_session, d.id, _transport=ok.transport())
    assert len(ok.appels) == 1 and recap["nouveaux"] == 2
    await db_session.refresh(f)
    assert f.erreurs_suivies == 0


async def test_un_succes_remet_le_compteur_a_zero(db_session):
    d = await _dossier(db_session)
    await rss_service.rafraichir_dossier(db_session, d.id, _transport=Faux(lambda r: httpx.Response(403)).transport())
    assert (await _flux(db_session, d)).erreurs_suivies == 1
    await rss_service.rafraichir_dossier(db_session, d.id, _transport=Faux().transport())
    f = await _flux(db_session, d)
    await db_session.refresh(f)
    assert f.erreurs_suivies == 0 and f.dernier_etat == "ok"


# ─── Routes : réservées aux administrateurs ────────────────────────────────────

@pytest_asyncio.fixture
async def client(db_session):
    from database import get_db
    from main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    yield AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()


def test_routes_du_releve_auto_reservees_aux_admins():
    assert acces.classer("GET", "/api/dossiers/veille/auto") == acces.ADMIN
    assert acces.classer("PUT", "/api/dossiers/veille/auto") == acces.ADMIN
    assert acces.classer("PUT", "/api/dossiers/{ref}/veille/releve-auto") == acces.ADMIN
    # Le reste de la veille reste ouvert aux utilisateurs.
    assert acces.classer("POST", "/api/dossiers/{ref}/veille/refresh") == acces.UTILISATEUR


async def test_cocher_le_dossier_et_allumer_l_interrupteur(client, db_session, reglages):
    reglages(active=False)
    d = await _dossier(db_session, releve_auto=False)

    r = await client.put(f"/api/dossiers/{d.slug}/veille/releve-auto", json={"actif": True})
    assert r.status_code == 200 and r.json() == {"releve_auto": True, "interrupteur": False}
    assert (await client.get(f"/api/dossiers/{d.slug}/flux")).json()["releve_auto"] is True

    r = await client.put("/api/dossiers/veille/auto", json={"active": True, "heures": 12})
    assert r.status_code == 200
    etat = r.json()
    assert etat["active"] is True and etat["heures"] == 12
    mien = next(x for x in etat["dossiers"] if x["slug"] == d.slug)
    assert mien["flux"][0]["url"].startswith("https://93.184.216.34/") and mien["flux"][0]["en_pause"] is False

    assert (await client.put("/api/dossiers/veille/auto", json={"heures": 0})).status_code == 422
