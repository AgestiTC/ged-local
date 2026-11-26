"""
Tests — indésirables (plan mails-tri-pj, M2). En-têtes, serveurs et IA fictifs.

Acceptation du plan : sur un jeu fictif (X-Spam-Flag, SPF en échec, usurpation, mails sains), chaque cas
est bien rangé ; un mail en liste blanche n'est jamais indésirable ; rien n'est déplacé dans la boîte (T-1).
Et : l'IA locale ne voit que les cas douteux, un verdict de l'utilisateur n'est jamais réécrit, GECO jamais.
"""
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from models.mail import MailCompte, MailListeExpediteur, MailMessage
from services.mail import indesirables as ind
from tests.test_mail_releve import CAMILLE, _boite, _en_tant_que, client  # noqa: F401 — fixture

GMAIL_OK = ("mx.google.com; dkim=pass header.i=@banque.test; spf=pass smtp.mailfrom=banque.test; "
            "dmarc=pass (p=REJECT sp=REJECT dis=NONE) header.from=banque.test")


def _auth(spf="pass", dkim="pass", dmarc="pass", p="NONE"):
    return {"authentication-results": f"mx.google.com; dkim={dkim} header.i=@x.test; spf={spf}; "
                                      f"dmarc={dmarc} (p={p} sp={p} dis=NONE) header.from=x.test"}


# ─── Règles (pur) ──────────────────────────────────────────────────────────────────────

def test_lire_authentification():
    assert ind.lire_authentification(GMAIL_OK) == {"dkim": "pass", "spf": "pass", "dmarc": "pass"}
    a = ind.lire_authentification(_auth(spf="softfail", dkim="fail", dmarc="fail", p="QUARANTINE")["authentication-results"])
    assert a == {"dkim": "fail", "spf": "softfail", "dmarc": "fail", "dmarc_politique": "quarantine"}
    # Deux signatures DKIM : une valide suffit.
    assert ind.lire_authentification("x; dkim=fail header.i=@a; dkim=pass header.i=@b")["dkim"] == "pass"
    assert ind.lire_authentification(None) == {} and ind.lire_authentification("n'importe quoi") == {}


@pytest.mark.parametrize("entetes, expediteur, nom, dossier, attendu", [
    # Le jeu de l'acceptation
    ({"x-spam-flag": "YES"}, "promo@x.test", "Promo", "INBOX", ind.INDESIRABLE),
    ({"x-spam-status": "Yes, score=7.1 required=5.0"}, "a@x.test", None, "INBOX", ind.INDESIRABLE),
    ({}, "a@x.test", None, "Spam", ind.INDESIRABLE),
    (_auth(spf="fail", dkim="none"), "a@x.test", None, "INBOX", ind.INDESIRABLE),
    (_auth(dmarc="fail", p="REJECT", dkim="fail"), "a@x.test", None, "INBOX", ind.INDESIRABLE),
    ({}, "x@pirate.test", "service@mabanque.test", "INBOX", ind.INDESIRABLE),    # le nom montre une autre adresse
    # Sains
    ({"authentication-results": GMAIL_OK}, "conseiller@banque.test", "Ma Banque", "INBOX", ind.SAIN),
    ({}, "camille@exemple.test", "Camille", "INBOX", ind.SAIN),
    ({}, "x@mabanque.test", "x@mabanque.test", "INBOX", ind.SAIN),                # sa propre adresse
    ({}, "x@info.mabanque.test", "contact@mabanque.test", "INBOX", ind.SAIN),     # sous-domaine du même organisme
    ({"x-spam-flag": "NO"}, "a@x.test", None, "INBOX", ind.SAIN),
    (_auth(spf="fail", dkim="pass"), "a@x.test", None, "INBOX", ind.SAIN),         # DKIM valide : SPF cassé par un transfert
    # Douteux → l'IA locale
    (_auth(dmarc="fail", p="NONE", dkim="fail"), "a@x.test", None, "INBOX", ind.DOUTEUX),
    (_auth(spf="softfail", dkim="none", dmarc="none"), "a@x.test", None, "INBOX", ind.DOUTEUX),
    (_auth(dkim="fail", dmarc="none"), "a@x.test", None, "INBOX", ind.DOUTEUX),
    ({}, "alerte@secure-login.test", "Ma Banque", "INBOX", ind.DOUTEUX),         # « Ma Banque » <x@domaine-inconnu>
    ({}, "suivi@colis-express.test", "Votre colis", "INBOX", ind.DOUTEUX),
    ({}, "info@laposte.test", "Votre colis", "INBOX", ind.SAIN),
])
def test_juger(entetes, expediteur, nom, dossier, attendu):
    assert ind.juger(entetes, expediteur, nom, dossier)[0] == attendu


def test_listes_blanche_et_noire():
    listes = {"ami@x.test": ind.BLANCHE, "@pub.test": ind.NOIRE}
    # Liste blanche : JAMAIS indésirable, même rangé en Spam ou marqué par le serveur.
    assert ind.juger({"x-spam-flag": "YES"}, "ami@x.test", None, "Spam", listes) == (ind.SAIN, "liste blanche (ami@x.test)")
    # Liste noire par domaine, sous-domaines compris.
    assert ind.juger({}, "promo@news.pub.test", None, "INBOX", listes) == (ind.INDESIRABLE, "liste noire (@pub.test)")
    assert ind.juger({}, "autre@x.test", None, "INBOX", listes)[0] == ind.SAIN
    assert ind.normaliser_motif(" Ami@X.Test ") == "ami@x.test" and ind.normaliser_motif("@pub.test") == "@pub.test"
    assert ind.normaliser_motif("pas une adresse") is None and ind.normaliser_motif(None) is None


def _m(**k):
    base = dict(indesirable=None, indesirable_par=None, indesirable_raison=None, expediteur="a@x.test",
                expediteur_nom=None, dossier="INBOX")
    return SimpleNamespace(**{**base, **k})


def test_poser_respecte_l_utilisateur_et_l_ia():
    m = _m()
    assert ind.poser(m, {"x-spam-flag": "YES"}) is True and (m.indesirable, m.indesirable_par) == (True, "regle")
    assert ind.poser(m, {"x-spam-flag": "YES"}) is False                   # idempotent
    d = _m()
    ind.poser(d, _auth(dkim="fail", dmarc="none"))
    assert (d.indesirable, d.indesirable_par) == (None, ind.DOUTEUX)
    u = _m(indesirable=False, indesirable_par="utilisateur")
    assert ind.poser(u, {"x-spam-flag": "YES"}, {"a@x.test": ind.NOIRE}) is False and u.indesirable is False
    ia = _m(indesirable=True, indesirable_par="ia", indesirable_raison="IA locale : arnaque")
    assert ind.poser(ia, {}) is False and ia.indesirable is True              # l'IA n'est pas défaite par une règle
    assert ind.poser(ia, {}, {"a@x.test": ind.BLANCHE}) is True and ia.indesirable is False   # une liste, si


def test_lire_verdict_ia():
    assert ind.lire_verdict_ia({"indesirable": True, "confiance": 0.9, "raison": "arnaque"}) == (True, "IA locale : arnaque")
    peu_sur = ind.lire_verdict_ia({"indesirable": True, "confiance": 0.4})
    assert peu_sur[0] is False and "peu sûre" in peu_sur[1]                   # le doute profite au mail
    assert ind.lire_verdict_ia({"indesirable": "non", "confiance": 0.9})[0] is False
    assert ind.lire_verdict_ia({"autre": 1}) is None and ind.lire_verdict_ia(None) is None


# ─── Relève : verdict posé, rien n'est déplacé ─────────────────────────────────────────

class Serveur:
    """Réception : 1 sain, 2 X-Spam-Flag, 3 douteux. Toute écriture (STORE, COPY, MOVE…) est notée."""

    def __init__(self):
        self.ecritures, self.ouvert = [], None

    def select(self, dossier, readonly=False):
        if not readonly:
            self.ecritures.append(("SELECT rw", dossier))
        self.ouvert = dossier
        return "OK", [b"1"]

    def response(self, cle):
        return cle, [b"5"]

    def list(self, *args):
        return "OK", [b'(\\HasNoChildren) "/" "INBOX"']

    def uid(self, commande, *args):
        if commande.upper() not in ("SEARCH", "FETCH"):
            self.ecritures.append((commande, args))
        if commande == "SEARCH":
            return "OK", [b"1 2 3"]
        ensemble, quoi = args
        entetes = {1: b"From: Camille <camille@exemple.test>\r\nSubject: Bonjour\r\n\r\n",
                   2: b"From: promo@x.test\r\nSubject: Gagnez\r\nX-Spam-Flag: YES\r\n\r\n",
                   3: b"From: Ma Banque <alerte@secure-login.test>\r\nSubject: Compte suspendu\r\n\r\n"}
        rep = []
        for u in (int(x) for x in ensemble.split(",") if x):
            if "HEADER" in quoi:
                rep += [(b"%d (UID %d FLAGS () RFC822.SIZE 50 BODY[...] {1}" % (u, u), entetes[u]), b")"]
            elif "FLAGS" in quoi:
                rep.append(b"%d (UID %d FLAGS ())" % (u, u))
        return "OK", rep

    def logout(self):
        pass


@pytest.mark.asyncio
async def test_releve_pose_le_verdict_et_enfile_l_ia_sans_rien_ecrire_dans_la_boite(test_engine):
    from services.mail import releve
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
        assert stats["douteux_en_file"] is True
        assert (await releve.relever(cid))["douteux_en_file"] is False      # une tâche attend déjà : pas deux
    assert serveur.ecritures == [], "rien n'est déplacé ni marqué dans la boîte (T-1)"
    async with fabrique() as db:
        verdicts = {m.uid: (m.indesirable, m.indesirable_par)
                    for m in (await db.execute(select(MailMessage))).scalars().all()}
        assert verdicts == {1: (False, "regle"), 2: (True, "regle"), 3: (None, ind.DOUTEUX)}
        from sqlalchemy import text
        assert (await db.execute(text("SELECT COUNT(*) FROM jobs WHERE type = 'mail_indesirables'"))).scalar() == 1


# ─── IA locale : seulement les douteux, jamais GECO, jamais par-dessus l'utilisateur ───

async def _compte_et_mails(fabrique, *specs):
    async with fabrique() as db:
        c = MailCompte(utilisateur_id=uuid.uuid4(), fournisseur="imap", libelle="Perso", adresse="x@exemple.test",
                       imap_hote="imap.exemple.test", identifiant="x@exemple.test")
        db.add(c)
        await db.flush()
        for i, (par, objet) in enumerate(specs):
            db.add(MailMessage(compte_id=c.id, dossier="INBOX", uidvalidity=1, uid=i + 1, objet=objet,
                               expediteur=f"e{i}@x.test", indesirable_par=par,
                               indesirable=False if par == "regle" else None,
                               indesirable_raison="SPF en échec (softfail)" if par == ind.DOUTEUX else None))
        await db.commit()
        return c.id


@pytest.mark.asyncio
async def test_l_ia_ne_voit_que_les_douteux(test_engine):
    from services.mail import lecture
    fabrique = async_sessionmaker(test_engine, expire_on_commit=False)
    cid = await _compte_et_mails(fabrique, (ind.DOUTEUX, "Compte suspendu"), (ind.DOUTEUX, "Votre facture"),
                                 ("regle", "Bonjour"))
    vus = []

    async def appel(prompt, modele):
        vus.append(prompt)
        return '{"indesirable": true, "confiance": 0.95, "raison": "hameçonnage"}' if "suspendu" in prompt \
            else '{"indesirable": false, "confiance": 0.9, "raison": "facture attendue"}'

    with patch.object(ind, "AsyncSessionLocal", fabrique), \
            patch.object(lecture, "debuts_textes", AsyncMock(return_value={})), \
            patch("services.runtime_config.model_for", return_value="llama3.1:latest"):
        bilan = await ind.trancher(cid, appel=appel)
    assert bilan == {"traites": 2, "indesirables": 1, "echecs": 0} and len(vus) == 2
    assert all("Bonjour" not in p for p in vus), "un mail jugé par règle n'appelle pas l'IA"
    async with fabrique() as db:
        par_objet = {m.objet: (m.indesirable, m.indesirable_par)
                     for m in (await db.execute(select(MailMessage))).scalars().all()}
    assert par_objet == {"Compte suspendu": (True, "ia"), "Votre facture": (False, "ia"), "Bonjour": (False, "regle")}


@pytest.mark.asyncio
async def test_ia_muette_ou_illisible_le_mail_reste_visible(test_engine):
    from services.mail import lecture
    fabrique = async_sessionmaker(test_engine, expire_on_commit=False)
    cid = await _compte_et_mails(fabrique, (ind.DOUTEUX, "a"), (ind.DOUTEUX, "b"))
    reponses = iter(["pas du json", RuntimeError("Ollama injoignable")])

    async def appel(prompt, modele):
        r = next(reponses)
        if isinstance(r, Exception):
            raise r
        return r

    with patch.object(ind, "AsyncSessionLocal", fabrique), \
            patch.object(lecture, "debuts_textes", AsyncMock(return_value={})), \
            patch("services.runtime_config.model_for", return_value="llama3.1:latest"):
        assert (await ind.trancher(cid, appel=appel))["echecs"] == 2
    async with fabrique() as db:
        assert {(m.indesirable, m.indesirable_par) for m in (await db.execute(select(MailMessage))).scalars().all()} \
            == {(False, "ia_echec")}


@pytest.mark.asyncio
async def test_jamais_geco(test_engine):
    fabrique = async_sessionmaker(test_engine, expire_on_commit=False)
    cid = await _compte_et_mails(fabrique, (ind.DOUTEUX, "a"))
    appel = AsyncMock()
    with patch.object(ind, "AsyncSessionLocal", fabrique), \
            patch("services.runtime_config.model_for", return_value="geco/gpt-x"):
        assert (await ind.trancher(cid, appel=appel))["refuse_geco"] == 1
    appel.assert_not_called()


@pytest.mark.asyncio
async def test_un_geste_pendant_l_ia_l_emporte(test_engine):
    from services.mail import lecture
    fabrique = async_sessionmaker(test_engine, expire_on_commit=False)
    cid = await _compte_et_mails(fabrique, (ind.DOUTEUX, "a"))

    async def appel(prompt, modele):
        async with fabrique() as db:     # l'utilisateur répond « pas indésirable » pendant que l'IA réfléchit
            m = (await db.execute(select(MailMessage))).scalar_one()
            m.indesirable, m.indesirable_par = False, "utilisateur"
            await db.commit()
        return '{"indesirable": true, "confiance": 0.99, "raison": "spam"}'

    with patch.object(ind, "AsyncSessionLocal", fabrique), \
            patch.object(lecture, "debuts_textes", AsyncMock(return_value={})), \
            patch("services.runtime_config.model_for", return_value="llama3.1:latest"):
        await ind.trancher(cid, appel=appel)
    async with fabrique() as db:
        m = (await db.execute(select(MailMessage))).scalar_one()
        assert (m.indesirable, m.indesirable_par) == (False, "utilisateur")


# ─── Routes : vue principale, tuile, gestes ────────────────────────────────────────────

@pytest.mark.asyncio
async def test_vue_principale_tuile_et_gestes(client, db_session):
    app, http = client
    _en_tant_que(app, CAMILLE)
    c = await _boite(db_session, CAMILLE)
    specs = [("INBOX", "camille@exemple.test", "Bonjour", False), ("INBOX", "promo@x.test", "Gagnez", True),
             ("INBOX", "promo@x.test", "Gagnez encore", True), ("Spam", "facture@edf.test", "Votre facture", True),
             ("INBOX", "ami@y.test", "Douteux", None)]
    ids = []
    for i, (dossier, expediteur, objet, verdict) in enumerate(specs):
        m = MailMessage(compte_id=c.id, dossier=dossier, uidvalidity=1, uid=i + 1, expediteur=expediteur,
                        objet=objet, lu=False, indesirable=verdict,
                        indesirable_par="douteux" if verdict is None else "regle")
        db_session.add(m)
        ids.append(m)
    await db_session.flush()

    principale = [m["objet"] for m in (await http.get("/api/mail/messages")).json()["messages"]]
    assert sorted(principale) == ["Bonjour", "Douteux"]          # un douteux reste visible tant que l'IA n'a rien dit
    tuile = (await http.get("/api/mail/messages", params={"indesirables": True})).json()
    assert sorted(m["objet"] for m in tuile["messages"]) == ["Gagnez", "Gagnez encore", "Votre facture"]
    compteurs = (await http.get("/api/mail/tableau")).json()["compteurs"]
    assert (compteurs["total"], compteurs["indesirables"], compteurs["douteux"]) == (2, 3, 1)

    # « Ce n'est pas indésirable » sur la facture rangée en Spam par le fournisseur : elle revient dans la vue,
    # son expéditeur entre en liste blanche.
    r = await http.post(f"/api/mail/messages/{ids[3].id}/indesirable", json={"indesirable": False})
    assert r.status_code == 200 and r.json()["liste"] == "blanche"
    assert "Votre facture" in [m["objet"] for m in (await http.get("/api/mail/messages")).json()["messages"]]

    # « Toujours indésirable » : la liste noire rattrape l'autre mail de l'expéditeur.
    db_session.add(MailMessage(compte_id=c.id, dossier="INBOX", uidvalidity=1, uid=9, expediteur="ami@y.test",
                               objet="Encore lui", indesirable=False, indesirable_par="regle"))
    await db_session.flush()
    r = await http.post(f"/api/mail/messages/{ids[4].id}/indesirable", json={"indesirable": True})
    assert r.json() == {"liste": "noire", "motif": "ami@y.test", "rejuges": 1}
    principale = [m["objet"] for m in (await http.get("/api/mail/messages")).json()["messages"]]
    assert sorted(principale) == ["Bonjour", "Votre facture"]
    listes = {(x.motif, x.liste) for x in (await db_session.execute(select(MailListeExpediteur))).scalars().all()}
    assert listes == {("facture@edf.test", "blanche"), ("ami@y.test", "noire")}

    # Revenir sur un geste : la même adresse passe d'une liste à l'autre (pas de doublon).
    await http.post(f"/api/mail/messages/{ids[4].id}/indesirable", json={"indesirable": False})
    assert (await db_session.execute(select(MailListeExpediteur).where(
        MailListeExpediteur.motif == "ami@y.test"))).scalar_one().liste == "blanche"


@pytest.mark.asyncio
async def test_geste_sur_le_mail_d_un_autre_refuse(client, db_session):
    app, http = client
    autre = SimpleNamespace(id=uuid.uuid4(), nom="Autre", identifiant="autre", role="utilisateur")
    c = await _boite(db_session, autre)
    m = MailMessage(compte_id=c.id, dossier="INBOX", uidvalidity=1, uid=1, expediteur="a@x.test", objet="x")
    db_session.add(m)
    await db_session.flush()
    _en_tant_que(app, CAMILLE)
    assert (await http.post(f"/api/mail/messages/{m.id}/indesirable", json={"indesirable": True})).status_code == 404
