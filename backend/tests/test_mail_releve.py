"""
Relève des boîtes mail — en-têtes seulement, incrémentale (étape 14, 25/11/2026)
================================================================================
Vérifié sans serveur réel : décodage des en-têtes (MIME, dates), lecture d'une réponse FETCH
d'imaplib, relève incrémentale (seulement les nouveaux UID, boîte ouverte en lecture seule,
UIDVALIDITY changé → reconstruction), routes « Relever maintenant » (jamais deux à la fois) et liste
des mails limitée à SES boîtes. Mails et comptes FICTIFS.
"""
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from models.job import Job
from models.mail import MailCompte, MailMessage
from services.mail import releve

ENTETES = (b"From: =?UTF-8?Q?Alice_Exempl=C3=A9?= <Alice@Exemple.test>\r\n"
           b"To: camille@exemple.test\r\nCc: dom@exemple.test\r\n"
           b"Subject: =?UTF-8?B?RmFjdHVyZSBkZSBub3ZlbWJyZQ==?=\r\n"
           b"Date: Tue, 25 Nov 2026 09:15:00 +0100\r\nMessage-ID: <abc@exemple.test>\r\n"
           b"Content-Type: multipart/mixed; boundary=x\r\n\r\n")


class TestAnalyse:
    def test_entetes_decodes(self):
        e = releve.analyser_entetes(ENTETES)
        assert e["expediteur"] == "alice@exemple.test" and e["expediteur_nom"] == "Alice Exemplé"
        assert e["objet"] == "Facture de novembre" and e["a_pj"] is True
        assert e["destinataires"] == "camille@exemple.test, dom@exemple.test"
        assert e["date"] == datetime(2026, 11, 25, 8, 15, tzinfo=timezone.utc)

    def test_entetes_vides_ou_date_illisible(self):
        e = releve.analyser_entetes(b"Subject: x\r\nDate: pas une date\r\n\r\n")
        assert e["date"] is None and e["expediteur"] is None and e["a_pj"] is False

    def test_reponse_fetch(self):
        rep = [(b"1 (UID 41 FLAGS (\\Seen) RFC822.SIZE 2048 BODY[HEADER.FIELDS (FROM)] {10}", b"From: a\r\n\r\n"), b")",
               b"2 (UID 42 FLAGS ())"]
        assert releve.analyser_fetch(rep) == [
            {"uid": 41, "lu": True, "taille": 2048, "entetes": b"From: a\r\n\r\n"},
            {"uid": 42, "lu": False, "taille": None, "entetes": None}]


class FauxImap:
    """Serveur IMAP en mémoire : UIDVALIDITY, UID dans la fenêtre, FETCH d'en-têtes / de drapeaux."""

    def __init__(self, uidvalidity: int, uids: list[int], lus: set[int] = frozenset()):
        self.uidvalidity, self.uids, self.lus = uidvalidity, uids, set(lus)
        self.lecture_seule = None
        self.fetches: list[str] = []

    def select(self, dossier, readonly=False):
        self.lecture_seule = readonly
        return "OK", [str(len(self.uids)).encode()]

    def response(self, cle):
        return cle, [str(self.uidvalidity).encode()]

    def uid(self, commande, *args):
        if commande == "SEARCH":
            return "OK", [" ".join(str(u) for u in self.uids).encode()]
        ensemble, quoi = args
        self.fetches.append(quoi)
        rep = []
        for u in (int(x) for x in ensemble.split(",")):
            drapeaux = b"\\Seen" if u in self.lus else b""
            if "HEADER" in quoi:
                rep += [(b"%d (UID %d FLAGS (%s) RFC822.SIZE 100 BODY[...] {5}" % (u, u, drapeaux),
                         b"Subject: m%d\r\n\r\n" % u), b")"]
            elif "BODYSTRUCTURE" in quoi:
                rep.append(b'%d (UID %d BODYSTRUCTURE (("TEXT" "PLAIN" ("CHARSET" "UTF-8") NIL NIL "7BIT" 10 1 NIL NIL NIL)'
                           b'("APPLICATION" "PDF" ("NAME" "piece-%d.pdf") NIL NIL "BASE64" 2048 NIL '
                           b'("ATTACHMENT" ("FILENAME" "piece-%d.pdf")) NIL) "MIXED" ("BOUNDARY" "b") NIL NIL))'
                           % (u, u, u, u))
            else:
                rep.append(b"%d (UID %d FLAGS (%s))" % (u, u, drapeaux))
        return "OK", rep

    def logout(self):
        pass


def _relever(faux, uidvalidity_connue, dernier_uid):
    with patch.object(releve, "_connecter", return_value=faux):
        return releve._releve_sync(("imap.exemple.test", 993, "ssl"), True, "u", "p", 7,
                                   uidvalidity_connue, dernier_uid, datetime(2026, 11, 25, tzinfo=timezone.utc))


class TestReleveIncrementale:
    def test_premiere_releve_tout_en_lecture_seule(self):
        faux = FauxImap(7, [10, 11, 12], lus={11})
        r = _relever(faux, None, None)
        assert faux.lecture_seule is True, "la relève ne doit rien marquer comme lu"
        assert [e["uid"] for e in r["nouveaux"]] == [10, 11, 12] and r["lus"] == {}
        # Jamais BODY[] sans .PEEK (qui marquerait lu) ; BODYSTRUCTURE ne lit aucun corps.
        assert all("BODY[" not in f.replace("BODY.PEEK[", "") for f in faux.fetches)
        assert any("BODYSTRUCTURE" in f for f in faux.fetches)
        assert r["nouveaux"][0]["structure"] is not None

    def test_seulement_les_nouveaux_et_l_etat_lu_des_anciens(self):
        r = _relever(FauxImap(7, [10, 11, 12, 13], lus={10}), 7, 12)
        assert [e["uid"] for e in r["nouveaux"]] == [13]
        assert r["lus"] == {10: True, 11: False, 12: False} and r["reconstruire"] is False

    def test_uidvalidity_change_reconstruit(self):
        r = _relever(FauxImap(8, [1, 2]), 7, 500)
        assert r["reconstruire"] is True and [e["uid"] for e in r["nouveaux"]] == [1, 2]


# ─── Routes ───────────────────────────────────────────────────────────────────────────

CAMILLE = SimpleNamespace(id=uuid.uuid4())
DOMINIQUE = SimpleNamespace(id=uuid.uuid4())


@pytest_asyncio.fixture
async def client(db_session):
    from database import get_db
    from main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    yield app, AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()


def _en_tant_que(app, qui):
    from routers.mail import exiger_utilisateur
    app.dependency_overrides[exiger_utilisateur] = lambda: qui


async def _boite(db, qui) -> MailCompte:
    c = MailCompte(utilisateur_id=qui.id, fournisseur="imap", libelle="Perso", adresse="camille@exemple.test",
                   imap_hote="imap.exemple.test", identifiant="camille@exemple.test")
    db.add(c)
    await db.flush()
    return c


class TestRoutes:
    @pytest.mark.asyncio
    async def test_relever_maintenant_jamais_deux_fois(self, client, db_session):
        app, c = client
        _en_tant_que(app, CAMILLE)
        b = await _boite(db_session, CAMILLE)
        async with c:
            r1 = (await c.post(f"/api/mail/comptes/{b.id}/relever")).json()
            r2 = (await c.post(f"/api/mail/comptes/{b.id}/relever")).json()
        assert r1["en_file"] and "job_id" in r1 and r2.get("deja") is True
        jobs = (await db_session.execute(select(Job).where(Job.type == "mail_releve"))).scalars().all()
        assert len(jobs) == 1

    @pytest.mark.asyncio
    async def test_messages_de_ses_boites_seulement(self, client, db_session):
        app, c = client
        a, b = await _boite(db_session, CAMILLE), await _boite(db_session, DOMINIQUE)
        for compte, objet in ((a, "à moi"), (b, "pas à moi")):
            db_session.add(MailMessage(compte_id=compte.id, uidvalidity=1, uid=1, objet=objet,
                                       date=datetime(2026, 11, 25, tzinfo=timezone.utc)))
        await db_session.flush()
        _en_tant_que(app, CAMILLE)
        async with c:
            msgs = (await c.get("/api/mail/messages")).json()["messages"]
            autre = await c.get("/api/mail/messages", params={"compte_id": str(b.id)})
        assert [m["objet"] for m in msgs] == ["à moi"]
        assert autre.status_code == 404

    @pytest.mark.asyncio
    async def test_bouton_entete_releve_toutes_mes_boites(self, client, db_session):
        app, c = client
        _en_tant_que(app, CAMILLE)
        await _boite(db_session, CAMILLE)
        await _boite(db_session, CAMILLE)
        await _boite(db_session, DOMINIQUE)
        async with c:
            r1 = (await c.post("/api/mail/relever-tout")).json()
            r2 = (await c.post("/api/mail/relever-tout")).json()
        assert r1 == {"boites": 2, "lancees": 2} and r2 == {"boites": 2, "lancees": 0}
