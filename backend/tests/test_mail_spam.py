"""
Tests — dossier Spam du fournisseur relevé en lecture (plan mails-tri-pj, M1b). Serveur IMAP fictif.

- le dossier est trouvé par le drapeau \\Junk (RFC 6154), sinon par un nom connu ;
- il est ouvert en LECTURE SEULE, comme la réception ; un Spam absent n'est pas une erreur ;
- ses mails sont rangés à part (`dossier = "Spam"`) : ni dans la liste ni dans les compteurs de la
  vue principale, comptés à part ; la relève de la réception ne touche jamais au Spam.
"""
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from models.mail import MailCompte, MailMessage
from services.mail import releve
from tests.test_mail_releve import CAMILLE, _boite, _en_tant_que, client  # noqa: F401 — fixture

GMAIL = [b'(\\HasNoChildren) "/" "INBOX"', b'(\\HasChildren \\Noselect) "/" "[Gmail]"',
         b'(\\All \\HasNoChildren) "/" "[Gmail]/Tous les messages"', b'(\\HasNoChildren \\Junk) "/" "[Gmail]/Spam"',
         b'(\\HasNoChildren \\Trash) "/" "[Gmail]/Corbeille"']


def test_trouver_spam_par_drapeau_junk():
    assert releve.trouver_spam(GMAIL) == "[Gmail]/Spam"


def test_trouver_spam_par_nom_connu_sans_drapeau():
    assert releve.trouver_spam([b'(\\HasNoChildren) "." "INBOX"', b'(\\HasNoChildren) "." "Junk"']) == "Junk"
    assert releve.trouver_spam([b'(\\HasNoChildren) "/" "Courrier ind&AOk-sirable"']) == "Courrier ind&AOk-sirable"
    assert releve.trouver_spam([b'() NIL "INBOX.Spam"']) == "INBOX.Spam"


def test_pas_de_spam_ou_reponse_illisible():
    assert releve.trouver_spam([b'(\\HasNoChildren) "/" "INBOX"', b'(\\HasNoChildren) "/" "Archives"']) is None
    assert releve.trouver_spam([]) is None and releve.trouver_spam(None) is None
    assert releve.trouver_spam([b"n'importe quoi", ("tuple", b"x")]) is None


def test_nom_avec_espace_ou_guillemet_cite_pour_select():
    assert releve._quoter("INBOX") == "INBOX" and releve._quoter("[Gmail]/Spam") == "[Gmail]/Spam"
    assert releve._quoter("Junk E-mail") == '"Junk E-mail"'
    assert releve._quoter('a"b') == '"a\\"b"'
    assert releve.trouver_spam([b'(\\Junk) "/" "Dossier \\"x\\""']) == 'Dossier "x"'


class Serveur:
    """Réception (UID 1, 2) et Spam (UID 7 par défaut) sur un faux serveur ; chaque SELECT est noté."""

    def __init__(self, spam=True, uids_spam=(7,)):
        self.spam, self.uids_spam = spam, list(uids_spam)
        self.ouvert, self.selects = None, []

    def select(self, dossier, readonly=False):
        self.selects.append((dossier, readonly))
        if dossier != "INBOX" and not self.spam:
            return "NO", [b"inconnu"]
        self.ouvert = dossier
        return "OK", [b"1"]

    def response(self, cle):
        return cle, [b"5" if self.ouvert == "INBOX" else b"9"]

    def list(self, *args):
        return "OK", (GMAIL if self.spam else GMAIL[:1])

    def uid(self, commande, *args):
        uids = [1, 2] if self.ouvert == "INBOX" else self.uids_spam
        if commande == "SEARCH":
            return "OK", [" ".join(map(str, uids)).encode()]
        ensemble, quoi = args
        rep = []
        for u in (int(x) for x in ensemble.split(",") if x):
            if "HEADER" in quoi:
                sujet = b"Gagnez un iPhone" if self.ouvert != "INBOX" else b"Bonjour"
                rep += [(b"%d (UID %d FLAGS () RFC822.SIZE 50 BODY[...] {1}" % (u, u),
                         b"From: x@exemple.test\r\nSubject: " + sujet + b"\r\n\r\n"), b")"]
            elif "FLAGS" in quoi:
                rep.append(b"%d (UID %d FLAGS ())" % (u, u))
        return "OK", rep

    def logout(self):
        pass


def _sync(serveur, spam):
    with patch.object(releve, "_connecter", return_value=serveur):
        return releve._releve_sync(("imap.exemple.test", 993, "ssl"), True, "u", "p", 7, None, None,
                                   datetime(2026, 11, 26, tzinfo=timezone.utc), spam)


def test_releve_le_spam_en_lecture_seule():
    s = Serveur()
    r = _sync(s, {})
    assert r["spam_nom"] == "[Gmail]/Spam" and [e["uid"] for e in r["spam"]["nouveaux"]] == [7]
    assert all(lecture for _d, lecture in s.selects), "chaque dossier est ouvert en lecture seule"
    assert [d for d, _ in s.selects] == ["INBOX", "[Gmail]/Spam"]


def test_spam_absent_n_est_pas_une_erreur():
    r = _sync(Serveur(spam=False), {})
    assert r["spam"] is None and [e["uid"] for e in r["nouveaux"]] == [1, 2]
    assert "spam" not in _sync(Serveur(), None)        # sans demande de Spam : comme avant M1b


@pytest.mark.asyncio
async def test_relever_range_le_spam_a_part_et_incremental(test_engine):
    fabrique = async_sessionmaker(test_engine, expire_on_commit=False)
    async with fabrique() as db:
        c = MailCompte(utilisateur_id=uuid.uuid4(), fournisseur="imap", libelle="Perso", adresse="x@exemple.test",
                       imap_hote="imap.exemple.test", identifiant="x@exemple.test")
        db.add(c)
        await db.commit()
        cid = c.id
    serveur = Serveur()
    with patch.object(releve, "AsyncSessionLocal", fabrique), patch.object(releve, "_connecter", return_value=serveur), \
            patch.object(releve, "secret_de", AsyncMock(return_value="p")):
        stats = await releve.relever(cid)
        assert stats["nouveaux"] == 2 and stats["spam"]["nouveaux"] == 1
        stats2 = await releve.relever(cid)          # incrémental : rien de nouveau, rien de retiré
        assert stats2["nouveaux"] == 0 and stats2["spam"] == {"nouveaux": 0, "fenetre": 1, "retires": 0}
        serveur.uids_spam = []                      # le mail quitte le Spam côté serveur
        stats3 = await releve.relever(cid)
        assert stats3["spam"]["retires"] == 1 and stats3["retires"] == 0
    async with fabrique() as db:
        compte = await db.get(MailCompte, cid)
        assert compte.spam_dossier == "[Gmail]/Spam" and compte.spam_uidvalidity == 9 and compte.spam_dernier_uid == 7
        assert sorted(m.dossier for m in (await db.execute(select(MailMessage))).scalars().all()) == ["INBOX", "INBOX"]


@pytest.mark.asyncio
async def test_la_vue_principale_ecarte_le_spam_et_le_compte_a_part(client, db_session):
    app, http = client
    _en_tant_que(app, CAMILLE)
    c = await _boite(db_session, CAMILLE)
    for i, (dossier, objet) in enumerate([("INBOX", "Bonjour"), ("INBOX", "Facture"), ("Spam", "Gagnez un iPhone")]):
        db_session.add(MailMessage(compte_id=c.id, dossier=dossier, uidvalidity=1, uid=i + 1, objet=objet, lu=False))
    await db_session.flush()
    liste = (await http.get("/api/mail/messages")).json()
    assert liste["total"] == 2 and "Gagnez un iPhone" not in [m["objet"] for m in liste["messages"]]
    compteurs = (await http.get("/api/mail/tableau")).json()["compteurs"]
    assert compteurs["total"] == 2 and compteurs["non_lus"] == 2 and compteurs["spam"] == 1
