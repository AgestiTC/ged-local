"""
« Mes mails » : lecture sécurisée (étape 15) et suivi par message (D2) — 25/11/2026
====================================================================================
Vérifié sans serveur réel : le HTML rendu ne peut rien exécuter ni rien appeler (scripts, gestionnaires,
images distantes retirés + politique de sécurité de contenu), images intégrées en data:, pièces jointes
listées ; lecture = BODY.PEEK puis drapeau Seen seulement si le mail n'était pas lu ; routes limitées
à SES boîtes, statut « par qui », compteurs, filtres. Mails et comptes FICTIFS.
"""
import uuid
from datetime import datetime, timezone
from email.message import EmailMessage
from unittest.mock import patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from models.auth import Utilisateur
from models.mail import MailCompte, MailMessage
from services.mail import lecture, releve


def _mail_html() -> bytes:
    m = EmailMessage()
    m["From"] = "Alice <alice@exemple.test>"
    m["To"] = "camille@exemple.test"
    m["Subject"] = "Facture"
    m.set_content("Bonjour, voici la facture.")
    m.add_alternative(
        '<p onclick="vol()">Bonjour</p><script>alert(1)</script>'
        '<img src="https://suivi.exemple.test/pixel.gif"><img src="cid:logo1">'
        '<a href="javascript:alert(2)">clic</a><iframe src="https://x.test"></iframe>'
        '<meta http-equiv="refresh" content="0;url=https://x.test">', subtype="html")
    m.get_payload()[1].add_related(b"\x89PNG-faux", maintype="image", subtype="png", cid="<logo1>")
    m.add_attachment(b"%PDF-1.4 faux", maintype="application", subtype="pdf", filename="facture.pdf")
    return m.as_bytes()


class TestAnalyse:
    def test_html_rendu_inoffensif(self):
        r = lecture.analyser_message(_mail_html())
        h = r["html"]
        assert "<script" not in h and "onclick" not in h and "javascript:" not in h
        assert "<iframe" not in h and "refresh" not in h
        assert "suivi.exemple.test" not in h and r["images_bloquees"] == 1
        assert "data:image/png;base64," in h, "l'image intégrée (cid:) est rendue sans appel réseau"
        assert "default-src 'none'" in h
        assert r["texte"].strip() == "Bonjour, voici la facture."
        assert r["pieces"] == [{"nom": "facture.pdf", "type": "application/pdf", "taille": 13}]
        assert r["objet"] == "Facture" and "alice@exemple.test" in r["de"]

    def test_texte_seul_echappe(self):
        m = EmailMessage()
        m["Subject"] = "x"
        m.set_content("<b>pas du html</b>")
        r = lecture.analyser_message(m.as_bytes())
        assert "&lt;b&gt;pas du html&lt;/b&gt;" in r["html"] and r["pieces"] == []


class FauxImap:
    def __init__(self, uidvalidity=7, corps=b"Subject: x\r\n\r\ncorps"):
        self.uidvalidity, self.corps = uidvalidity, corps
        self.lecture_seule = None
        self.commandes: list[tuple] = []

    def select(self, dossier, readonly=False):
        self.lecture_seule = readonly
        return "OK", [b"1"]

    def response(self, cle):
        return cle, [str(self.uidvalidity).encode()]

    def uid(self, commande, *args):
        self.commandes.append((commande, *args))
        if commande == "FETCH":
            return "OK", [(b"1 (UID 5 BODY[] {5}", self.corps), b")"]
        return "OK", [b""]

    def logout(self):
        pass


class TestLectureImap:
    def test_peek_puis_seen_si_non_lu(self):
        faux = FauxImap()
        with patch.object(releve, "_connecter", return_value=faux):
            brut = lecture._lire_sync(("h", 993, "ssl"), True, "u", "p", 7, 5, True)
        assert brut.endswith(b"corps") and faux.lecture_seule is False
        assert faux.commandes[0] == ("FETCH", "5", "(BODY.PEEK[])")
        assert faux.commandes[1] == ("STORE", "5", "+FLAGS", "(\\Seen)")

    def test_deja_lu_reste_en_lecture_seule(self):
        faux = FauxImap()
        with patch.object(releve, "_connecter", return_value=faux):
            lecture._lire_sync(("h", 993, "ssl"), True, "u", "p", 7, 5, False)
        assert faux.lecture_seule is True and [c[0] for c in faux.commandes] == ["FETCH"]

    def test_uidvalidity_change_refuse(self):
        with patch.object(releve, "_connecter", return_value=FauxImap(uidvalidity=8)):
            with pytest.raises(lecture.ErreurLecture, match="relevez"):
                lecture._lire_sync(("h", 993, "ssl"), True, "u", "p", 7, 5, False)


# ─── Routes ───────────────────────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def client(db_session):
    from database import get_db
    from main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    yield app, AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()


async def _personne(db, nom) -> Utilisateur:
    u = Utilisateur(emetteur="test", sub=str(uuid.uuid4()), nom=nom, role="utilisateur")
    db.add(u)
    await db.flush()
    return u


def _en_tant_que(app, qui):
    from routers.mail import exiger_utilisateur
    app.dependency_overrides[exiger_utilisateur] = lambda: qui


async def _boite_et_mails(db, qui, n=3) -> tuple[MailCompte, list[MailMessage]]:
    c = MailCompte(utilisateur_id=qui.id, fournisseur="imap", libelle="Perso", adresse="c@exemple.test",
                   imap_hote="imap.exemple.test", identifiant="c@exemple.test")
    db.add(c)
    await db.flush()
    mails = [MailMessage(compte_id=c.id, uidvalidity=7, uid=i + 1, objet=f"Objet {i}", lu=(i == 0),
                         expediteur=f"e{i}@exemple.test", date=datetime(2026, 11, 20 + i, tzinfo=timezone.utc))
             for i in range(n)]
    db.add_all(mails)
    await db.flush()
    return c, mails


class TestRoutes:
    @pytest.mark.asyncio
    async def test_statut_par_qui_et_compteurs(self, client, db_session):
        app, c = client
        camille = await _personne(db_session, "Camille")
        _b, mails = await _boite_et_mails(db_session, camille)
        _en_tant_que(app, camille)
        async with c:
            r = (await c.patch(f"/api/mail/messages/{mails[1].id}", json={"statut": "traite"})).json()
            mauvais = await c.patch(f"/api/mail/messages/{mails[1].id}", json={"statut": "n_importe"})
            tab = (await c.get("/api/mail/tableau")).json()
            traites = (await c.get("/api/mail/messages", params={"statut": "traite"})).json()
            non_lus = (await c.get("/api/mail/messages", params={"non_lus": "true"})).json()
            cherche = (await c.get("/api/mail/messages", params={"q": "objet 2"})).json()
        assert r["statut"] == "traite" and r["statut_par"] == "Camille" and r["statut_le"]
        assert mauvais.status_code == 422
        # `spam` : le dossier Spam du fournisseur, relevé en lecture et compté à part (M1b).
        assert tab["compteurs"] == {"total": 3, "non_lus": 2, "a_traiter": 0, "a_repondre": 0, "traites": 1, "spam": 0,
                                     "lettres_info": 0, "indesirables": 0, "douteux": 0,
                                     "proposes": 0, "a_trier": 3, "prioritaires": 0, "pj_a_ranger": 0,
                                     "a_decider": 0}   # M4 : aucun tri encore, 3 mails pour l'IA ; aucune suite à décider
        assert [b["libelle"] for b in tab["boites"]] == ["Perso"]
        assert traites["total"] == 1 and traites["messages"][0]["objet"] == "Objet 1"
        assert non_lus["total"] == 2
        assert [m["objet"] for m in cherche["messages"]] == ["Objet 2"]

    @pytest.mark.asyncio
    async def test_statut_en_lot_et_retrait(self, client, db_session):
        app, c = client
        camille = await _personne(db_session, "Camille")
        _b, mails = await _boite_et_mails(db_session, camille)
        _en_tant_que(app, camille)
        ids = [str(m.id) for m in mails]
        async with c:
            r = (await c.post("/api/mail/messages/statut", json={"ids": ids, "statut": "a_traiter"})).json()
            await c.patch(f"/api/mail/messages/{ids[0]}", json={"statut": None})
            sans = (await c.get("/api/mail/messages", params={"statut": "sans"})).json()
        assert r == {"modifies": 3}
        assert sans["total"] == 1 and sans["messages"][0]["statut_par"] is None

    @pytest.mark.asyncio
    async def test_mail_d_un_autre_introuvable(self, client, db_session):
        app, c = client
        camille, dominique = await _personne(db_session, "Camille"), await _personne(db_session, "Dominique")
        _b, mails = await _boite_et_mails(db_session, dominique)
        _en_tant_que(app, camille)
        async with c:
            lire = await c.get(f"/api/mail/messages/{mails[0].id}")
            statut = await c.patch(f"/api/mail/messages/{mails[0].id}", json={"statut": "traite"})
            lot = await c.post("/api/mail/messages/statut", json={"ids": [str(mails[0].id)], "statut": "traite"})
            bidon = await c.get("/api/mail/messages/pas-un-uuid")
        assert lire.status_code == statut.status_code == lot.status_code == bidon.status_code == 404

    @pytest.mark.asyncio
    async def test_lire_marque_lu_et_rend_le_contenu(self, client, db_session):
        app, c = client
        camille = await _personne(db_session, "Camille")
        _b, mails = await _boite_et_mails(db_session, camille)
        _en_tant_que(app, camille)
        faux = FauxImap(corps=_mail_html())
        with patch.object(releve, "_connecter", return_value=faux), \
                patch.object(releve, "secret_de", return_value="p"):
            async with c:
                r = await c.get(f"/api/mail/messages/{mails[1].id}")
        assert r.status_code == 200, r.text
        corps = r.json()
        assert corps["lu"] is True and corps["contenu"]["pieces"][0]["nom"] == "facture.pdf"
        assert "<script" not in corps["contenu"]["html"]
        assert ("STORE", "2", "+FLAGS", "(\\Seen)") in faux.commandes

    @pytest.mark.asyncio
    async def test_marquer_la_liste_lue(self, client, db_session):
        app, c = client
        camille = await _personne(db_session, "Camille")
        _b, mails = await _boite_et_mails(db_session, camille)
        _en_tant_que(app, camille)
        faux = FauxImap()
        with patch.object(releve, "_connecter", return_value=faux), \
                patch.object(releve, "secret_de", return_value="p"):
            async with c:
                r = (await c.post("/api/mail/messages/marquer-lus",
                                  json={"ids": [str(m.id) for m in mails]})).json()
                tab = (await c.get("/api/mail/tableau")).json()
        assert r == {"marques": 2, "erreurs": []}
        assert ("STORE", "2,3", "+FLAGS", "(\\Seen)") in faux.commandes, "un seul STORE, sans le mail déjà lu"
        assert tab["compteurs"]["non_lus"] == 0
