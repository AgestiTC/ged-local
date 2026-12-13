"""
Tests — connexion par un lien reçu par mail, et relance du SSO après un refus de l'échange.
Données 100 % fictives ; l'envoi SMTP est remplacé par une liste.
"""
import re
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, update

import database
from models.auth import LienConnexion, SessionAuth, Utilisateur
from models.mail import MailCompte
from services import acces, audit, auth_flux, connexion_mail, oidc_service, runtime_config
from services.mail import reponse

ISSUER, ORIGINE = "https://sso.test.invalid/webman/sso", "https://ged.test.invalid"
ADRESSE = "camille@exemple.test"
maintenant = lambda: datetime.now(timezone.utc)  # noqa: E731


@pytest_asyncio.fixture
async def app_testee(db_session, monkeypatch):
    from main import app

    async def override_get_db():
        yield db_session

    @asynccontextmanager
    async def session():
        yield db_session

    app.dependency_overrides[database.get_db] = override_get_db
    monkeypatch.setattr(connexion_mail, "AsyncSessionLocal", session)
    runtime_config._overrides.update({
        "auth_active": "true", "oidc_issuer": ISSUER, "oidc_client_id": "matotheque-test",
        "oidc_redirect_uri": f"{ORIGINE}/api/auth/callback"})
    yield app
    app.dependency_overrides.clear()


def navigateur(app) -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url=ORIGINE,
                       headers={"Sec-Fetch-Site": "same-origin", "X-Forwarded-Proto": "https"})


@pytest_asyncio.fixture
async def nav(app_testee):
    async with navigateur(app_testee) as c:
        yield c


@pytest.fixture
def mails(monkeypatch):
    """Les mails « envoyés »."""
    liste = []

    async def faux_envoi(db, compte, msg):
        liste.append(msg)
        return "secret"

    monkeypatch.setattr(reponse, "envoyer_seul", faux_envoi)
    return liste


@pytest.fixture(autouse=True)
def evenements(monkeypatch):
    liste = []

    async def faux_emit(action, statut, **kw):
        liste.append((action, statut, kw))

    monkeypatch.setattr(audit, "emit", faux_emit)
    return liste


async def personne(db, nav=None, *, ident="camille", role="utilisateur", mail=None, sso_age=timedelta(),
                   methode="sso", age=timedelta(), bloque=False) -> Utilisateur:
    u = Utilisateur(emetteur=ISSUER, sub=f"sub-{ident}", role=role, bloque=bloque, identifiant=ident, nom=ident.title(),
                    groupes=[], derniere_connexion_sso=None if sso_age is None else maintenant() - sso_age,
                    mail_connexion=mail)
    db.add(u)
    await db.flush()
    if nav is not None:
        db.add(SessionAuth(id=oidc_service.hacher_jeton(f"j-{ident}"), utilisateur_id=u.id, creee=maintenant() - age,
                           methode=methode, derniere_activite=maintenant(), expire_max=maintenant() + timedelta(days=1)))
        nav.cookies.set("matotheque_session", f"j-{ident}", domain="ged.test.invalid", path="/")
    await db.commit()
    return u


async def boite(db, proprio, *, smtp="smtp.exemple.test") -> MailCompte:
    b = MailCompte(utilisateur_id=proprio.id, libelle="Foyer", adresse="foyer@exemple.test", imap_hote="imap.exemple.test",
                   identifiant="foyer", smtp_hote=smtp)
    db.add(b)
    await db.commit()
    return b


@pytest_asyncio.fixture
async def option(db_session, app_testee):
    """Option allumée : un admin et sa boîte d'envoi."""
    admin = await personne(db_session, ident="admin", role="admin")
    b = await boite(db_session, admin)
    runtime_config._overrides.update({"auth_mail_active": "true", "auth_mail_compte": str(b.id)})
    return SimpleNamespace(admin=admin, boite=b)


def jeton_de(msg) -> str:
    return re.search(r"/connexion-mail#(\S+)", msg.get_content()).group(1)


async def demander(nav, adresse=ADRESSE, **suite):
    return await nav.post("/api/auth/mail/demande", json={"adresse": adresse, **suite})


# ─── Demande et connexion ─────────────────────────────────────────────────────

async def test_parcours_complet(nav, db_session, option, mails, evenements):
    u = await personne(db_session, mail=ADRESSE)
    assert (await nav.get("/api/auth/me")).json()["connexion_mail"] is True
    r = await demander(nav, " Camille@Exemple.test ", retour="/ged?q=x")
    assert r.status_code == 200 and r.json() == {"demande": True}
    assert len(mails) == 1 and mails[0]["To"] == ADRESSE and mails[0]["From"].endswith("<foyer@exemple.test>")
    assert f"{ORIGINE}/connexion-mail#" in mails[0].get_content()
    jeton = jeton_de(mails[0])
    ligne = (await db_session.execute(select(LienConnexion))).scalar_one()
    assert jeton not in (ligne.empreinte, ligne.retour)          # la base n'a que l'empreinte

    r = await nav.post("/api/auth/mail/connexion", json={"jeton": jeton})
    assert r.status_code == 200 and r.json() == {"retour": "/ged?q=x"}
    cookie = r.headers["set-cookie"]
    assert "matotheque_session=" in cookie and "HttpOnly" in cookie and "Secure" in cookie
    assert (await nav.get("/api/auth/me")).json()["utilisateur"]["identifiant"] == "camille"
    sess = (await db_session.execute(select(SessionAuth).where(SessionAuth.utilisateur_id == u.id))).scalar_one()
    assert sess.methode == "mail"
    assert ("auth_connexion_mail", "success") in [(a, s) for a, s, _ in evenements]

    # Usage unique.
    async with navigateur(nav._transport.app) as autre:
        r = await autre.post("/api/auth/mail/connexion", json={"jeton": jeton})
        assert r.status_code == 403 and r.json()["detail"] == connexion_mail.REFUS
        assert "set-cookie" not in r.headers


@pytest.mark.parametrize("adresse", ["inconnue@exemple.test", "pas une adresse", "", None, 12, ["a@b.fr"],
                                     "camille@exemple.test, autre@exemple.test", "a@b.fr\nBcc: c@d.fr"])
async def test_adresse_inconnue_meme_reponse_sans_mail(nav, db_session, option, mails, adresse):
    await personne(db_session, mail=ADRESSE)
    r = await demander(nav, adresse)
    assert r.status_code == 200 and r.json() == {"demande": True} and mails == []


async def test_lien_perime(nav, db_session, option, mails):
    await personne(db_session, mail=ADRESSE)
    await demander(nav)
    await db_session.execute(update(LienConnexion).values(creee=maintenant() - timedelta(minutes=16)))
    await db_session.commit()
    assert (await nav.post("/api/auth/mail/connexion", json={"jeton": jeton_de(mails[0])})).status_code == 403


@pytest.mark.parametrize("cas", ["bloque", "sso_ancien", "sso_refuse", "adresse_retiree"])
async def test_les_droits_restent_ceux_du_nas(nav, db_session, option, mails, cas):
    """Entre l'envoi et le clic : bloquée, SSO trop ancien ou refusé, adresse retirée → pas de session."""
    u = await personne(db_session, mail=ADRESSE)
    await demander(nav)
    valeurs = {"bloque": {"bloque": True}, "sso_ancien": {"derniere_connexion_sso": maintenant() - timedelta(days=31)},
               "sso_refuse": {"derniere_connexion_sso": None}, "adresse_retiree": {"mail_connexion": None}}[cas]
    await db_session.execute(update(Utilisateur).where(Utilisateur.id == u.id).values(**valeurs))
    await db_session.commit()
    r = await nav.post("/api/auth/mail/connexion", json={"jeton": jeton_de(mails[0])})
    assert r.status_code == 403
    assert ("compte du NAS" in r.json()["detail"]) is cas.startswith("sso")
    assert (await db_session.execute(select(func.count()).select_from(SessionAuth))).scalar_one() == 0


async def test_personne_bloquee_ne_recoit_rien(nav, db_session, option, mails):
    await personne(db_session, mail=ADRESSE, bloque=True)
    assert (await demander(nav)).json() == {"demande": True} and mails == []


async def test_limites(nav, db_session, option, mails):
    await personne(db_session, mail=ADRESSE)
    codes = [(await demander(nav)).status_code for _ in range(6)]
    assert codes == [200] * 5 + [429]
    assert len(mails) == connexion_mail.MAX_PAR_PERSONNE       # les suivantes se taisent
    # La limite ne dit pas si l'adresse existe.
    assert (await demander(nav, "inconnue@exemple.test")).status_code == 429


async def test_option_eteinte(nav, db_session, app_testee, mails):
    await personne(db_session, mail=ADRESSE)
    assert (await nav.get("/api/auth/me")).json()["connexion_mail"] is False
    assert (await demander(nav)).status_code == 503
    assert (await nav.post("/api/auth/mail/connexion", json={"jeton": "x"})).status_code == 503


async def test_envoi_en_echec_silencieux_mais_journalise(nav, db_session, option, monkeypatch, evenements):
    async def panne(db, compte, msg):
        raise reponse.ErreurReponse("SMTP : connexion impossible")
    monkeypatch.setattr(reponse, "envoyer_seul", panne)
    await personne(db_session, mail=ADRESSE)
    assert (await demander(nav)).json() == {"demande": True}
    assert [(a, s) for a, s, _ in evenements] == [("auth_lien_mail", "error")]


async def test_retour_externe_neutralise(nav, db_session, option, mails):
    await personne(db_session, mail=ADRESSE)
    await demander(nav, retour="https://pirate.invalid/")
    r = await nav.post("/api/auth/mail/connexion", json={"jeton": jeton_de(mails[0])})
    assert r.json() == {"retour": "/"}


async def test_jeton_illisible(nav, db_session, option):
    for jeton in (None, "", 3, "x" * 5000, {"a": 1}):
        assert (await nav.post("/api/auth/mail/connexion", json={"jeton": jeton})).status_code == 403


# ─── Mon adresse ──────────────────────────────────────────────────────────────

def code_de(msg) -> str:
    return re.search(r"^([A-Z2-9]{4} [A-Z2-9]{4})\s*$", msg.get_content(), re.M).group(1)


async def test_ajouter_confirmer_retirer(nav, db_session, option, mails):
    u = await personne(db_session, nav)
    assert (await nav.get("/api/auth/mail/adresse")).json() == {
        "active": True, "adresse": None, "adresse_nas": None, "ajout_possible": True}
    r = await nav.post("/api/auth/mail/adresse", json={"adresse": ADRESSE})
    assert r.status_code == 200 and r.json() == {"envoye_a": ADRESSE}
    assert (await nav.get("/api/auth/mail/adresse")).json()["adresse"] is None      # rien avant le code
    assert (await nav.post("/api/auth/mail/adresse/confirmer", json={"code": "AAAA AAAA"})).status_code == 422
    r = await nav.post("/api/auth/mail/adresse/confirmer", json={"code": code_de(mails[0]).lower()})
    assert r.status_code == 200 and r.json() == {"adresse": ADRESSE}
    await db_session.refresh(u)
    assert u.mail_connexion == ADRESSE
    assert (await nav.delete("/api/auth/mail/adresse")).json() == {"retiree": True}
    assert (await nav.get("/api/auth/mail/adresse")).json()["adresse"] is None
    assert (await nav.delete("/api/auth/mail/adresse")).status_code == 404


async def test_code_faux_ou_d_une_autre_personne(app_testee, db_session, option, mails):
    async with navigateur(app_testee) as a, navigateur(app_testee) as b:
        await personne(db_session, a, ident="camille")
        autre = await personne(db_session, b, ident="dominique")
        await a.post("/api/auth/mail/adresse", json={"adresse": ADRESSE})
        r = await b.post("/api/auth/mail/adresse/confirmer", json={"code": code_de(mails[0])})
        assert r.status_code >= 400 and r.json()["detail"] == connexion_mail.REFUS_CODE
        await db_session.refresh(autre)
        assert autre.mail_connexion is None


async def test_le_code_n_ouvre_pas_de_session(nav, db_session, option, mails):
    await personne(db_session, nav)
    await nav.post("/api/auth/mail/adresse", json={"adresse": ADRESSE})
    for essai in (code_de(mails[0]), code_de(mails[0]).replace(" ", "")):
        assert (await nav.post("/api/auth/mail/connexion", json={"jeton": essai})).status_code == 403


@pytest.mark.parametrize("kw", [{"methode": "cle"}, {"methode": "mail"}, {"age": timedelta(minutes=16)}])
async def test_ajout_exige_une_session_sso_recente(nav, db_session, option, mails, kw):
    """Sinon une session laissée ouverte (ou un premier lien) suffirait à s'inscrire durablement."""
    await personne(db_session, nav, **kw)
    r = await nav.post("/api/auth/mail/adresse", json={"adresse": ADRESSE})
    assert r.status_code == 403 and mails == []


async def test_adresse_deja_prise(nav, db_session, option, mails):
    await personne(db_session, ident="dominique", mail=ADRESSE)
    await personne(db_session, nav)
    assert (await nav.post("/api/auth/mail/adresse", json={"adresse": ADRESSE.upper()})).status_code == 409


async def test_echec_d_envoi_du_code_est_dit(nav, db_session, option, monkeypatch):
    async def panne(db, compte, msg):
        raise reponse.ErreurReponse("SMTP : identifiant ou mot de passe refusé.")
    monkeypatch.setattr(reponse, "envoyer_seul", panne)
    await personne(db_session, nav)
    r = await nav.post("/api/auth/mail/adresse", json={"adresse": ADRESSE})
    assert r.status_code == 503 and "SMTP" in r.json()["detail"]


# ─── Réglage ──────────────────────────────────────────────────────────────────

async def test_reglage_par_un_admin(nav, db_session, app_testee, mails):
    admin = await personne(db_session, nav, ident="chef", role="admin")
    sans_smtp = await boite(db_session, admin, smtp=None)
    b = await boite(db_session, admin)
    etat = (await nav.get("/api/auth/mail/reglages")).json()
    assert etat["active"] is False and [x["id"] for x in etat["boites"]] == [str(b.id)]
    for corps in ({"active": True}, {"active": True, "compte_id": str(sans_smtp.id)}):
        assert (await nav.put("/api/auth/mail/reglages", json=corps)).status_code >= 400
    r = await nav.put("/api/auth/mail/reglages", json={"active": True, "compte_id": str(b.id)})
    assert r.status_code == 200 and r.json()["active"] is True and r.json()["compte_id"] == str(b.id)
    assert connexion_mail.active()

    # Éteindre annule les liens déjà partis.
    await personne(db_session, mail=ADRESSE)
    await demander(nav)
    assert (await nav.put("/api/auth/mail/reglages", json={"active": False, "compte_id": str(b.id)})).status_code == 200
    assert not connexion_mail.active()
    assert (await db_session.execute(select(func.count()).select_from(LienConnexion))).scalar_one() == 0


async def test_reglage_refuse_la_boite_d_un_autre(nav, db_session, app_testee):
    autre = await personne(db_session, ident="dominique")
    b = await boite(db_session, autre)
    await personne(db_session, nav, ident="chef", role="admin")
    assert (await nav.put("/api/auth/mail/reglages", json={"active": True, "compte_id": str(b.id)})).status_code == 404


async def test_admin_retire_une_adresse(nav, db_session, option):
    u = await personne(db_session, mail=ADRESSE)
    await personne(db_session, nav, ident="chef", role="admin")
    assert [p["adresse"] for p in (await nav.get("/api/auth/mail/reglages")).json()["personnes"]] == [ADRESSE]
    r = await nav.delete(f"/api/auth/mail/reglages/personnes/{u.id}")
    assert r.status_code == 200 and r.json()["personnes"] == []


async def test_roles_et_session_exiges(nav, db_session, option):
    assert (await nav.get("/api/auth/mail/adresse")).status_code == 401
    assert (await nav.get("/api/auth/mail/reglages")).status_code == 401
    await personne(db_session, nav)
    assert (await nav.get("/api/auth/mail/reglages")).status_code == 403
    assert (await nav.put("/api/auth/mail/reglages", json={"active": False})).status_code == 403


def test_reglages_absents_de_la_configuration_generale():
    """`PUT /system/config` ne doit pas contourner le contrôle de la boîte."""
    from routers.system import ConfigUpdate
    assert not {"auth_mail_active", "auth_mail_compte"} & set(ConfigUpdate.model_fields)
    assert not {"auth_mail_active", "auth_mail_compte"} & set(runtime_config.all_effective())


# ─── Relance du SSO après un refus de l'échange ───────────────────────────────

@pytest.fixture
def sso(monkeypatch):
    """Le retour du SSO, réduit à son issue : `refus` refus d'échange, puis une session."""
    etat = SimpleNamespace(refus=1, code="echange_refuse")

    async def terminer(db, **_):
        if etat.refus > 0:
            etat.refus -= 1
            raise auth_flux.ErreurConnexion(etat.code, "/ged")
        return "jeton", "/ged"

    monkeypatch.setattr(auth_flux, "terminer_connexion", terminer)
    return etat


async def retour_sso(nav):
    return await nav.get("/api/auth/callback?code=c&state=s")


async def test_refus_de_l_echange_relance_tout_seul(nav, sso):
    r = await retour_sso(nav)
    assert r.status_code == 302 and r.headers["location"] == "/api/auth/login?retour=%2Fged"
    r = await retour_sso(nav)
    assert r.headers["location"] == "/ged"
    assert "matotheque_reessai" not in nav.cookies


async def test_pas_de_boucle(nav, sso):
    sso.refus = 10
    lieux = [(await retour_sso(nav)).headers["location"] for _ in range(4)]
    assert lieux == ["/api/auth/login?retour=%2Fged"] * 2 + ["/?auth_erreur=echange_refuse"] * 2


async def test_les_autres_refus_ne_relancent_pas(nav, sso):
    sso.code = "acces_refuse"
    assert (await retour_sso(nav)).headers["location"] == "/?auth_erreur=acces_refuse"


async def test_cookie_de_relance_forge(nav, sso):
    nav.cookies.set("matotheque_reessai", "-9", domain="ged.test.invalid", path="/api/auth")
    assert (await retour_sso(nav)).headers["location"] == "/?auth_erreur=echange_refuse"


@pytest.mark.parametrize("rep,attendu", [
    (httpx.Response(400, json={"error": "invalid_grant", "error_description": "expired"}), "invalid_grant — expired"),
    (httpx.Response(400, json={}), "sans motif"), (httpx.Response(400, json=[1]), "réponse inattendue"),
    (httpx.Response(400, text="<html>"), "réponse non JSON")])
def test_motif_du_refus(rep, attendu):
    assert oidc_service._motif_refus(rep) == attendu


def test_routes_publiques_limitees_a_deux():
    publiques = {p for p in acces.LISTE_BLANCHE if p.startswith("/api/auth/mail")}
    assert publiques == {"/api/auth/mail/demande", "/api/auth/mail/connexion"}
