"""
Tests — clés d'accès (passkeys / WebAuthn)
==========================================
Authentificateur LOGICIEL écrit ici (EC P-256, CBOR) : la vraie bibliothèque vérifie de vraies signatures.
Données 100 % fictives, aucun appel réseau.
"""
import base64
import hashlib
import json
import os
import uuid
from datetime import datetime, timedelta, timezone

import cbor2
import pytest
import pytest_asyncio
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, update

from models.auth import CleAcces, DefiWebauthn, OidcTentative, SessionAuth, Utilisateur
from services import audit, auth_flux, cles_acces, oidc_service, runtime_config
from services.erreurs_metier import Indisponible

ISSUER = "https://sso.test.invalid/webman/sso"
ORIGINE, RP = "https://ged.test.invalid", "ged.test.invalid"
SYNC = {"Sec-Fetch-Site": "same-origin"}
UP, UV, AT = 0x01, 0x04, 0x40


def b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


class Authentificateur:
    """Une clé d'accès logicielle : fabrique les réponses de `navigator.credentials`."""

    def __init__(self, compteur: int = 0):
        self.prive = ec.generate_private_key(ec.SECP256R1())
        self.id = os.urandom(32)
        self.compteur = compteur
        self.user_handle = b""

    def _client_data(self, type_: str, defi: str, origine: str) -> bytes:
        return json.dumps({"type": type_, "challenge": defi, "origin": origine, "crossOrigin": False}).encode()

    def _auth_data(self, rp: str, drapeaux: int, suite: bytes = b"") -> bytes:
        return hashlib.sha256(rp.encode()).digest() + bytes([drapeaux]) + self.compteur.to_bytes(4, "big") + suite

    def creer(self, options: dict, *, origine=ORIGINE, rp=RP, uv=True) -> dict:
        n = self.prive.public_key().public_numbers()
        cose = cbor2.dumps({1: 2, 3: -7, -1: 1, -2: n.x.to_bytes(32, "big"), -3: n.y.to_bytes(32, "big")})
        self.user_handle = base64.urlsafe_b64decode(options["user"]["id"] + "==")
        data = self._auth_data(rp, UP | AT | (UV if uv else 0),
                               bytes(16) + len(self.id).to_bytes(2, "big") + self.id + cose)
        return {"id": b64(self.id), "rawId": b64(self.id), "type": "public-key", "response": {
            "clientDataJSON": b64(self._client_data("webauthn.create", options["challenge"], origine)),
            "attestationObject": b64(cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": data}))}}

    def signer(self, options: dict, *, origine=ORIGINE, rp=RP, uv=True, fausse=False, handle=None, defi=None) -> dict:
        data = self._auth_data(rp, UP | (UV if uv else 0))
        client = self._client_data("webauthn.get", defi or options["challenge"], origine)
        cle = ec.generate_private_key(ec.SECP256R1()) if fausse else self.prive
        sig = cle.sign(data + hashlib.sha256(client).digest(), ec.ECDSA(hashes.SHA256()))
        return {"id": b64(self.id), "rawId": b64(self.id), "type": "public-key", "response": {
            "clientDataJSON": b64(client), "authenticatorData": b64(data), "signature": b64(sig),
            "userHandle": b64(self.user_handle if handle is None else handle)}}


# ─── Banc ─────────────────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def app_testee(db_session):
    from database import get_db
    from main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    runtime_config._overrides.update({
        "auth_active": "true", "oidc_issuer": ISSUER, "oidc_client_id": "matotheque-test",
        "oidc_redirect_uri": f"{ORIGINE}/api/auth/callback"})
    yield app
    app.dependency_overrides.clear()


def navigateur(app) -> AsyncClient:
    """Un navigateur : ses cookies sont les siens."""
    return AsyncClient(transport=ASGITransport(app=app), base_url="https://ged.test.invalid",
                       headers={**SYNC, "X-Forwarded-Proto": "https"})


@pytest_asyncio.fixture
async def nav(app_testee):
    async with navigateur(app_testee) as c:
        yield c


@pytest.fixture
def evenements(monkeypatch):
    liste = []

    async def faux_emit(action, statut, **kw):
        liste.append((action, statut, kw))

    monkeypatch.setattr(audit, "emit", faux_emit)
    return liste


def maintenant() -> datetime:
    return datetime.now(timezone.utc)


async def personne(db, nav=None, *, role="utilisateur", methode="sso", age=timedelta(), sso_age=timedelta()) -> Utilisateur:
    """Fiche + session (ouverte par le SSO, à l'instant) ; pose le cookie dans `nav`."""
    ident = f"{role}-{uuid.uuid4().hex[:6]}"
    u = Utilisateur(emetteur=ISSUER, sub=f"sub-{ident}", role=role, bloque=False, identifiant=ident,
                    nom=f"{ident} Fictif", groupes=[], derniere_connexion=maintenant() - sso_age,
                    derniere_connexion_sso=maintenant() - sso_age)
    db.add(u)
    await db.flush()
    jeton = f"jeton-{ident}"
    db.add(SessionAuth(id=oidc_service.hacher_jeton(jeton), utilisateur_id=u.id, creee=maintenant() - age,
                       methode=methode, derniere_activite=maintenant(), expire_max=maintenant() + timedelta(days=1)))
    await db.commit()
    if nav is not None:
        nav.cookies.set("matotheque_session", jeton, domain="ged.test.invalid", path="/")
    return u


async def inscrire(nav, *, nom="Téléphone", auth=None, **kw):
    """Options puis ajout ; rend `(réponse, authentificateur)`."""
    auth = auth or Authentificateur()
    r = await nav.post("/api/auth/cles/options")
    assert r.status_code == 200, r.text
    rep = await nav.post("/api/auth/cles", json={"nom": nom, "credential": auth.creer(r.json()["publicKey"], **kw)})
    return rep, auth


async def connecter(nav, auth, retour="/", **kw):
    r = await nav.post("/api/auth/cle/options", json={"retour": retour})
    assert r.status_code == 200, r.text
    return await nav.post("/api/auth/cle/connexion", json={"credential": auth.signer(r.json()["publicKey"], **kw)})


@pytest_asyncio.fixture
async def cle(app_testee, nav, db_session):
    """Une personne, sa clé enregistrée ; `nav` est ensuite déconnecté. Rend `(personne, authentificateur)`."""
    u = await personne(db_session, nav)
    rep, auth = await inscrire(nav)
    assert rep.status_code == 201, rep.text
    nav.cookies.clear()
    return u, auth


async def nb_sessions_cle(db) -> int:
    return len((await db.execute(select(SessionAuth).where(SessionAuth.methode == "cle"))).scalars().all())


# ─── Parcours complet ─────────────────────────────────────────────────────────

class TestParcours:
    @pytest.mark.asyncio
    async def test_inscription_puis_connexion(self, app_testee, db_session, evenements):
        async with navigateur(app_testee) as n:
            u = await personne(db_session, n)
            avant_sso = u.derniere_connexion_sso
            r = await n.post("/api/auth/cles/options")
            o = r.json()["publicKey"]
            assert o["rp"]["id"] == RP and o["attestation"] == "none"
            assert o["authenticatorSelection"]["residentKey"] == "required"
            assert o["authenticatorSelection"]["userVerification"] == "required"
            assert base64.urlsafe_b64decode(o["user"]["id"] + "==") == u.id.bytes
            pose = r.headers["set-cookie"].lower()
            assert "httponly" in pose and "samesite=strict" in pose and "secure" in pose and "path=/api/auth" in pose
            auth = Authentificateur()
            rep = await n.post("/api/auth/cles", json={"nom": "  Mon  téléphone ", "credential": auth.creer(o)})
            assert rep.status_code == 201, rep.text
            assert rep.json()["nom"] == "Mon téléphone" and rep.headers["cache-control"] == "no-store"
            assert 'matotheque_cle=""' in rep.headers["set-cookie"]
        async with navigateur(app_testee) as n:   # un navigateur neuf, sans session
            assert (await n.get("/api/prompts")).status_code == 401
            r = await n.post("/api/auth/cle/options", json={"retour": "/ged?q=a"})
            o = r.json()["publicKey"]
            assert o["rpId"] == RP and o["userVerification"] == "required" and not o.get("allowCredentials")
            rep = await n.post("/api/auth/cle/connexion", json={"credential": auth.signer(o)})
            assert rep.status_code == 200 and rep.json() == {"retour": "/ged?q=a"}
            pose = [c for c in rep.headers.get_list("set-cookie") if c.startswith("matotheque_session=")][0].lower()
            assert "httponly" in pose and "samesite=lax" in pose and "secure" in pose
            assert f"max-age={oidc_service.duree_max_s()}" in pose
            assert (await n.get("/api/auth/me")).json()["utilisateur"]["identifiant"] == u.identifiant
            assert (await n.get("/api/prompts")).status_code == 200
            fiche = (await n.get("/api/auth/cles")).json()
            assert fiche["cles"][0]["derniere_utilisation"] and fiche["ajout_possible"] is False
            # Avec une session ouverte par une clé : ajouter est refusé, retirer marche.
            r = await n.post("/api/auth/cles/options")
            assert r.status_code == 403 and "compte du NAS" in r.json()["detail"]
            assert (await n.delete(f"/api/auth/cles/{fiche['cles'][0]['id']}")).status_code == 200
        await db_session.refresh(u)
        assert u.derniere_connexion_sso.replace(tzinfo=None) == avant_sso.replace(tzinfo=None)   # seul le NAS l'avance
        assert u.derniere_connexion.replace(tzinfo=None) > avant_sso.replace(tzinfo=None)
        assert [a for a, _, _ in evenements] == ["auth_cle_ajoutee", "auth_connexion_cle", "auth_cle_retiree"]

    @pytest.mark.asyncio
    @pytest.mark.parametrize("retour", ["https://pirate.invalid", "//pirate.invalid", "/\\pirate.invalid", "x", 12, None])
    async def test_retour_valide_comme_celui_du_sso(self, nav, cle, retour):
        rep = await connecter(nav, cle[1], retour=retour)
        assert rep.status_code == 200 and rep.json()["retour"] == "/"

    @pytest.mark.asyncio
    async def test_compteur_qui_avance_accepte_et_retenu(self, nav, cle, db_session):
        u, auth = cle
        for n in (3, 4):
            auth.compteur = n
            assert (await connecter(nav, auth)).status_code == 200
        assert (await db_session.execute(select(CleAcces.compteur))).scalar_one() == 4

    @pytest.mark.asyncio
    async def test_cle_retiree_ne_connecte_plus(self, nav, cle, db_session):
        await db_session.execute(CleAcces.__table__.delete())
        await db_session.commit()
        assert (await connecter(nav, cle[1])).status_code == 403


# ─── Connexions refusées ──────────────────────────────────────────────────────

class TestConnexionRefusee:
    async def _neutre(self, rep, db):
        assert rep.status_code == 403 and rep.json() == {"detail": cles_acces.REFUS}, rep.text
        assert not any(c.startswith("matotheque_session=") for c in rep.headers.get_list("set-cookie"))
        assert await nb_sessions_cle(db) == 0

    @pytest.mark.asyncio
    @pytest.mark.parametrize("kw", [
        {"origine": "https://pirate.invalid"}, {"origine": "http://ged.test.invalid"},
        {"origine": "https://ged.test.invalid:8443"}, {"rp": "test.invalid"}, {"uv": False}, {"fausse": True},
        {"handle": b""}, {"handle": uuid.uuid4().bytes}, {"defi": b64(os.urandom(32))},
    ], ids=["origine", "http", "port", "rp", "uv-absent", "signature", "sans-handle", "handle-autrui", "defi"])
    async def test_reponse_fausse(self, nav, cle, db_session, kw):
        await self._neutre(await connecter(nav, cle[1], **kw), db_session)

    @pytest.mark.asyncio
    async def test_cle_inconnue(self, nav, cle, db_session):
        autre = Authentificateur()
        autre.user_handle = cle[0].id.bytes
        await self._neutre(await connecter(nav, autre), db_session)

    @pytest.mark.asyncio
    @pytest.mark.parametrize("corps", [b"", b"pas du json", b"[1]", b'{"credential": 3}', b'{"credential": {"id": "x"}}',
                                       b'{"credential": ' + b"[" * 5000])
    async def test_corps_illisible(self, nav, cle, db_session, corps):
        await nav.post("/api/auth/cle/options")
        await self._neutre(await nav.post("/api/auth/cle/connexion", content=corps), db_session)

    @pytest.mark.asyncio
    async def test_corps_enorme_413(self, nav, cle):
        gros = b'{"x": "' + b"a" * 70_000 + b'"}'
        assert (await nav.post("/api/auth/cle/options", content=gros)).status_code == 413
        assert (await nav.post("/api/auth/cle/connexion", content=gros)).status_code == 413

    @pytest.mark.asyncio
    async def test_en_tetes_de_la_requete_sans_effet_sur_l_origine(self, nav, cle, db_session):
        r = await nav.post("/api/auth/cle/options", headers={"X-Forwarded-Host": "pirate.invalid", "Host": "pirate.invalid"})
        assert r.json()["publicKey"]["rpId"] == RP

    @pytest.mark.asyncio
    async def test_defi_rejoue(self, nav, cle, db_session):
        auth = cle[1]
        r = await nav.post("/api/auth/cle/options")
        secret = nav.cookies["matotheque_cle"]
        reponse = auth.signer(r.json()["publicKey"])
        assert (await nav.post("/api/auth/cle/connexion", json={"credential": reponse})).status_code == 200
        nav.cookies.clear()
        rep = await nav.post("/api/auth/cle/connexion", json={"credential": reponse},
                             headers={"Cookie": f"matotheque_cle={secret}"})
        assert rep.status_code == 403 and rep.json()["detail"] == cles_acces.REFUS_DEFI

    @pytest.mark.asyncio
    async def test_defi_consomme_meme_par_un_echec(self, nav, cle):
        r = await nav.post("/api/auth/cle/options")
        secret, o = nav.cookies["matotheque_cle"], r.json()["publicKey"]
        assert (await nav.post("/api/auth/cle/connexion", json={"credential": cle[1].signer(o, fausse=True)})).status_code == 403
        nav.cookies.clear()
        rep = await nav.post("/api/auth/cle/connexion", json={"credential": cle[1].signer(o)},
                             headers={"Cookie": f"matotheque_cle={secret}"})
        assert rep.status_code == 403

    @pytest.mark.asyncio
    async def test_defi_perime(self, nav, cle, db_session):
        r = await nav.post("/api/auth/cle/options")
        await db_session.execute(update(DefiWebauthn).values(creee=maintenant() - timedelta(minutes=5, seconds=1)))
        await db_session.commit()
        rep = await nav.post("/api/auth/cle/connexion", json={"credential": cle[1].signer(r.json()["publicKey"])})
        assert rep.status_code == 403 and rep.json()["detail"] == cles_acces.REFUS_DEFI

    @pytest.mark.asyncio
    async def test_defi_d_un_autre_navigateur(self, app_testee, nav, cle, db_session):
        o = (await nav.post("/api/auth/cle/options")).json()["publicKey"]
        reponse = cle[1].signer(o)
        async with navigateur(app_testee) as autre:
            assert (await autre.post("/api/auth/cle/connexion", json={"credential": reponse})).status_code == 403
            await autre.post("/api/auth/cle/options")      # même avec SON propre défi
            await self._neutre(await autre.post("/api/auth/cle/connexion", json={"credential": reponse}), db_session)
        # … et la demande du vrai navigateur n'en a pas souffert.
        assert (await nav.post("/api/auth/cle/connexion", json={"credential": reponse})).status_code == 200

    @pytest.mark.asyncio
    async def test_defi_d_inscription_ne_vaut_pas_pour_une_connexion(self, nav, cle, db_session):
        await personne(db_session, nav)
        o = (await nav.post("/api/auth/cles/options")).json()["publicKey"]
        rep = await nav.post("/api/auth/cle/connexion", json={"credential": cle[1].signer(o)})
        assert rep.status_code == 403 and await nb_sessions_cle(db_session) == 0

    @pytest.mark.asyncio
    @pytest.mark.parametrize("stocke,recu", [(5, 4), (5, 5), (5, 0)])
    async def test_compteur_en_regression(self, nav, cle, db_session, evenements, stocke, recu):
        await db_session.execute(update(CleAcces).values(compteur=stocke))
        await db_session.commit()
        cle[1].compteur = recu
        await self._neutre(await connecter(nav, cle[1]), db_session)
        assert evenements[-1][0] == "auth_cle_refusee" and "régression" in evenements[-1][2]["message"]

    @pytest.mark.asyncio
    async def test_fausse_signature_n_ecrit_rien_au_journal_d_audit(self, nav, cle, db_session, evenements):
        """Un anonyme ne doit pas pouvoir accuser une clé de « régression » ni remplir le journal."""
        await db_session.execute(update(CleAcces).values(compteur=5))
        await db_session.commit()
        await self._neutre(await connecter(nav, cle[1], fausse=True), db_session)
        assert evenements == []

    @pytest.mark.asyncio
    async def test_utilisateur_bloque(self, nav, cle, db_session, evenements):
        cle[0].bloque = True
        await db_session.commit()
        await self._neutre(await connecter(nav, cle[1]), db_session)
        assert "bloqué" in evenements[-1][2]["message"]

    @pytest.mark.asyncio
    async def test_sans_role(self, nav, cle, db_session):
        cle[0].role = ""
        await db_session.commit()
        await self._neutre(await connecter(nav, cle[1]), db_session)

    @pytest.mark.asyncio
    @pytest.mark.parametrize("age,code", [(timedelta(days=29, hours=23), 200), (timedelta(days=30, minutes=1), 403), (None, 403)])
    async def test_derniere_connexion_sso(self, nav, cle, db_session, age, code):
        cle[0].derniere_connexion_sso = None if age is None else maintenant() - age
        await db_session.commit()
        rep = await connecter(nav, cle[1])
        assert rep.status_code == code
        if code == 403:
            assert rep.json()["detail"] == cles_acces.REFUS_SSO_ANCIEN

    @pytest.mark.asyncio
    async def test_role_relu_de_la_fiche(self, nav, cle, db_session):
        cle[0].role = "admin"
        await db_session.commit()
        await connecter(nav, cle[1])
        assert (await nav.get("/api/auth/me")).json()["utilisateur"]["role"] == "admin"

    @pytest.mark.asyncio
    async def test_bloquer_coupe_la_session_ouverte_par_une_cle(self, nav, cle, db_session):
        await connecter(nav, cle[1])
        assert (await nav.get("/api/prompts")).status_code == 200
        await db_session.execute(update(Utilisateur).values(bloque=True))
        await db_session.commit()
        assert (await nav.get("/api/prompts")).status_code == 401


# ─── Droit retiré au NAS ──────────────────────────────────────────────────────

class TestDroitRetireAuNas:
    async def _retour_sso(self, db, monkeypatch, u, groupes):
        async def claims(*_a):
            return {"sub": u.sub, "groups": groupes, "preferred_username": u.identifiant}

        monkeypatch.setattr(auth_flux, "_valider_retour", claims)
        db.add(OidcTentative(state="etat", nonce="n", code_verifier="v", retour="/", ip="",
                             navigateur=hashlib.sha256(b"nav").hexdigest(), creee=maintenant()))
        await db.commit()
        return await auth_flux.terminer_connexion(db, code="c", state="etat", error="", cookie_navigateur="nav")

    @pytest.mark.asyncio
    async def test_refus_du_sso_rend_les_cles_inutilisables_jusqu_au_prochain_accord(self, nav, cle, db_session, monkeypatch):
        u, auth = cle
        with pytest.raises(auth_flux.ErreurConnexion):
            await self._retour_sso(db_session, monkeypatch, u, ["autre"])
        assert (await connecter(nav, auth)).json()["detail"] == cles_acces.REFUS_SSO_ANCIEN
        await self._retour_sso(db_session, monkeypatch, u, ["matotheque-utilisateurs"])
        sess = (await db_session.execute(select(SessionAuth))).scalars().all()
        assert [s.methode for s in sess] == ["sso"]
        assert (await connecter(nav, auth)).status_code == 200


# ─── Inscription ──────────────────────────────────────────────────────────────

class TestInscription:
    @pytest.mark.asyncio
    @pytest.mark.parametrize("methode,age,code", [
        ("sso", timedelta(minutes=14), 200), ("sso", timedelta(minutes=15, seconds=5), 403), ("cle", timedelta(), 403)])
    async def test_session_sso_recente_exigee(self, nav, db_session, methode, age, code):
        await personne(db_session, nav, methode=methode, age=age)
        r = await nav.post("/api/auth/cles/options")
        assert r.status_code == code
        assert (await nav.get("/api/auth/cles")).json()["ajout_possible"] is (code == 200)

    @pytest.mark.asyncio
    async def test_session_reverifiee_a_l_enregistrement(self, nav, db_session):
        await personne(db_session, nav)
        o = (await nav.post("/api/auth/cles/options")).json()["publicKey"]
        await db_session.execute(update(SessionAuth).values(creee=maintenant() - timedelta(minutes=16)))
        await db_session.commit()
        rep = await nav.post("/api/auth/cles", json={"nom": "x", "credential": Authentificateur().creer(o)})
        assert rep.status_code == 403 and rep.json()["detail"] == cles_acces.REFUS_SESSION

    @pytest.mark.asyncio
    @pytest.mark.parametrize("kw", [{"origine": "https://pirate.invalid"}, {"rp": "pirate.invalid"}, {"uv": False}])
    async def test_reponse_fausse(self, nav, db_session, kw):
        await personne(db_session, nav)
        rep, _ = await inscrire(nav, **kw)
        assert rep.status_code == 422 and rep.json()["detail"] == cles_acces.REFUS_AJOUT
        assert (await nav.get("/api/auth/cles")).json()["cles"] == []

    @pytest.mark.asyncio
    async def test_defi_d_une_autre_personne(self, nav, db_session):
        await personne(db_session, nav)
        o = (await nav.post("/api/auth/cles/options")).json()["publicKey"]
        await personne(db_session, nav)            # même navigateur, autre session
        rep = await nav.post("/api/auth/cles", json={"nom": "x", "credential": Authentificateur().creer(o)})
        assert rep.status_code == 403 and rep.json()["detail"] == cles_acces.REFUS_DEFI

    @pytest.mark.asyncio
    async def test_defi_de_connexion_ne_vaut_pas_pour_une_inscription(self, nav, db_session):
        u = await personne(db_session, nav)
        o = (await nav.post("/api/auth/cle/options")).json()["publicKey"]
        o["user"] = {"id": b64(u.id.bytes)}
        rep = await nav.post("/api/auth/cles", json={"nom": "x", "credential": Authentificateur().creer(o)})
        assert rep.status_code == 403

    @pytest.mark.asyncio
    async def test_dix_cles_au_plus_et_exclusion_des_existantes(self, nav, db_session):
        await personne(db_session, nav)
        for i in range(10):
            o = (await nav.post("/api/auth/cles/options")).json()["publicKey"]
            assert len(o.get("excludeCredentials") or []) == i
            auth = Authentificateur()
            rep = await nav.post("/api/auth/cles", json={"nom": f"Clé {i}", "credential": auth.creer(o)})
            assert rep.status_code == 201
        assert o["excludeCredentials"][-1]["type"] == "public-key"
        r = await nav.post("/api/auth/cles/options")
        assert r.status_code == 409 and "10" in r.json()["detail"]

    @pytest.mark.asyncio
    async def test_maximum_reverifie_a_l_enregistrement(self, nav, db_session, monkeypatch):
        await personne(db_session, nav)
        o = (await nav.post("/api/auth/cles/options")).json()["publicKey"]
        monkeypatch.setattr(cles_acces, "MAX_CLES", 0)
        rep = await nav.post("/api/auth/cles", json={"nom": "x", "credential": Authentificateur().creer(o)})
        assert rep.status_code == 409

    @pytest.mark.asyncio
    async def test_meme_cle_deux_fois(self, nav, db_session):
        await personne(db_session, nav)
        _, auth = await inscrire(nav)
        rep, _ = await inscrire(nav, auth=auth)
        assert rep.status_code == 409

    @pytest.mark.asyncio
    async def test_nom_obligatoire(self, nav, db_session):
        await personne(db_session, nav)
        for nom in ("", "   ", "x" * 61):
            rep, _ = await inscrire(nav, nom=nom)
            assert rep.status_code == 422


# ─── Chacun les siennes ───────────────────────────────────────────────────────

class TestChacunLesSiennes:
    @pytest.mark.asyncio
    async def test_cle_d_autrui_404(self, nav, cle, db_session):
        u, _ = cle
        autre = await personne(db_session, nav, role="admin")      # même un administrateur
        cid = (await db_session.execute(select(CleAcces.id))).scalar_one()
        assert autre.id != u.id and (await nav.get("/api/auth/cles")).json()["cles"] == []
        assert (await nav.patch(f"/api/auth/cles/{cid}", json={"nom": "volée"})).status_code == 404
        assert (await nav.delete(f"/api/auth/cles/{cid}")).status_code == 404
        assert (await db_session.execute(select(CleAcces.nom))).scalar_one() == "Téléphone"

    @pytest.mark.asyncio
    async def test_renommer_la_sienne(self, nav, db_session):
        await personne(db_session, nav)
        rep, _ = await inscrire(nav)
        r = await nav.patch(f"/api/auth/cles/{rep.json()['id']}", json={"nom": "Portable"})
        assert r.status_code == 200 and (await nav.get("/api/auth/cles")).json()["cles"][0]["nom"] == "Portable"

    @pytest.mark.asyncio
    async def test_la_fiche_ne_montre_que_l_utile(self, nav, db_session):
        await personne(db_session, nav)
        rep, _ = await inscrire(nav)
        assert set(rep.json()) == {"id", "nom", "creee", "derniere_utilisation"}

    @pytest.mark.asyncio
    async def test_sans_session_401_meme_auth_eteinte(self, nav):
        for eteinte in (False, True):
            runtime_config._overrides["auth_active"] = "false" if eteinte else "true"
            cid = uuid.uuid4()
            for methode, url, corps in [("GET", "/api/auth/cles", None), ("POST", "/api/auth/cles/options", None),
                                        ("POST", "/api/auth/cles", {"nom": "x", "credential": {}}),
                                        ("PATCH", f"/api/auth/cles/{cid}", {"nom": "x"}),
                                        ("DELETE", f"/api/auth/cles/{cid}", None)]:
                r = await nav.request(methode, url, json=corps)
                assert r.status_code == 401, (methode, url, r.status_code)

    @pytest.mark.asyncio
    async def test_csrf_origine_etrangere(self, nav, db_session):
        await personne(db_session, nav)
        r = await nav.post("/api/auth/cles/options", headers={"Origin": "https://autre.tclement.invalid"})
        assert r.status_code == 403


# ─── Débit et purge ───────────────────────────────────────────────────────────

class TestDebit:
    @pytest.mark.asyncio
    async def test_limite_par_ip_commune_au_sso(self, nav, db_session):
        db_session.add_all([OidcTentative(state=f"s{i}", nonce="n", code_verifier="v", ip="203.0.113.7", navigateur="x",
                                          creee=maintenant()) for i in range(15)])
        await db_session.commit()
        runtime_config._overrides["proxys_confiance"] = "127.0.0.1"
        ip = {"X-Forwarded-For": "203.0.113.7"}
        codes = [(await nav.post("/api/auth/cle/options", headers=ip)).status_code for _ in range(6)]
        assert codes == [200] * 5 + [429]
        assert (await nav.post("/api/auth/cle/options", headers={"X-Forwarded-For": "203.0.113.8"})).status_code == 200

    @pytest.mark.asyncio
    async def test_un_defi_consomme_compte_encore(self, nav):
        codes = []
        for _ in range(21):
            r = await nav.post("/api/auth/cle/options")
            codes.append(r.status_code)
            await nav.post("/api/auth/cle/connexion", json={"credential": {}})
        assert codes == [200] * 20 + [429]

    @pytest.mark.asyncio
    async def test_perimes_purges(self, nav, db_session):
        await nav.post("/api/auth/cle/options")
        await db_session.execute(update(DefiWebauthn).values(creee=maintenant() - timedelta(minutes=6)))
        await db_session.commit()
        await nav.post("/api/auth/cle/options")
        assert len((await db_session.execute(select(DefiWebauthn.id))).all()) == 1


# ─── Adresse du site ──────────────────────────────────────────────────────────

class TestSite:
    @pytest.mark.parametrize("uri,attendu", [
        ("https://ged.test.invalid/api/auth/callback", ("ged.test.invalid", "https://ged.test.invalid")),
        ("https://GED.test.invalid:443/x", ("ged.test.invalid", "https://ged.test.invalid")),
        ("https://ged.test.invalid:8443/x", ("ged.test.invalid", "https://ged.test.invalid:8443")),
        ("http://localhost:5173/x", ("localhost", "http://localhost:5173")),
    ])
    def test_valide(self, uri, attendu):
        runtime_config._overrides["oidc_redirect_uri"] = uri
        assert cles_acces.site() == attendu

    @pytest.mark.parametrize("uri", ["/relatif", "http://ged.test.invalid/x", "https://192.168.42.83/x",
                                     "https://[::1]/x", "https://ged.test.invalid:abc/x", "ftp://ged.test.invalid"])
    def test_refuse(self, uri):
        runtime_config._overrides["oidc_redirect_uri"] = uri
        with pytest.raises(Indisponible):
            cles_acces.site()

    @pytest.mark.asyncio
    async def test_sans_adresse_https_503(self, nav):
        runtime_config._overrides["oidc_redirect_uri"] = "http://192.168.42.83:3003/api/auth/callback"
        assert (await nav.post("/api/auth/cle/options")).status_code == 503
        assert (await nav.post("/api/auth/cle/connexion", json={})).status_code == 503
