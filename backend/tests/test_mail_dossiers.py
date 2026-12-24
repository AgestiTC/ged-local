"""
Tests — dossiers IMAP en lecture (plan mails-ecrire-boite, étape 1). Serveur IMAP fictif : cinq dossiers dont
`\\Trash`, `\\Junk` et un sous-dossier ; un dossier `\\Noselect`.

- l'arbre est juste (attributs RFC 6154, délimiteur, parent, UTF-7 modifié décodé) et relu à chaque relève ;
- seuls les dossiers SUIVIS sont relevés (B5) : cocher un dossier relève ses mails, en lecture seule ; la
  réception et le Spam restent comme avant ; un dossier disparu du serveur quitte l'arbre avec son cache ;
- la vue principale ne montre pas les mails d'un dossier suivi ; le filtre `dossier=` les montre ;
- routes : mes boîtes seulement ; réception / Spam / `\\Noselect` ne se (dé)cochent pas.
"""
# ruff: noqa: F811
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from models.job import Job
from models.mail import MailCompte, MailDossier, MailMessage
from services.mail import dossiers, releve
from tests.test_mail_releve import CAMILLE, DOMINIQUE, _boite, _en_tant_que, client  # noqa: F401 — fixture

LISTE = [b'(\\HasNoChildren) "/" "INBOX"',
         b'(\\HasChildren) "/" "Factures"',
         b'(\\HasNoChildren) "/" "Factures/2026"',
         b'(\\HasNoChildren \\Trash) "/" "Corbeille"',
         b'(\\HasNoChildren \\Junk) "/" "Spam"',
         b'(\\HasChildren \\Noselect) "/" "Archives"',
         b'(\\HasNoChildren) "/" "Archives/Courrier ind&AOk-sirable"']
QUAND = datetime(2026, 12, 24, tzinfo=timezone.utc)


# ─── Purs ─────────────────────────────────────────────────────────────────────────────

def test_decoder_utf7():
    assert dossiers.decoder_utf7("Courrier ind&AOk-sirable") == "Courrier indésirable"
    assert dossiers.decoder_utf7("R&-D") == "R&D"
    assert dossiers.decoder_utf7("&ZeVnLIqe-") == "日本語"
    assert dossiers.decoder_utf7("Factures") == "Factures"
    assert dossiers.decoder_utf7("&!!-x") == "&!!-x"        # pas de l'UTF-7 : laissé tel quel


def test_analyser_liste_attributs_et_ordre():
    liste = dossiers.analyser_liste(LISTE)
    assert [d["nom"] for d in liste] == ["INBOX", "Factures", "Factures/2026", "Corbeille", "Spam", "Archives",
                                         "Archives/Courrier ind&AOk-sirable"]
    par_nom = {d["nom"]: d for d in liste}
    assert par_nom["INBOX"]["usage"] == "inbox" and par_nom["Corbeille"]["usage"] == "trash"
    assert par_nom["Spam"]["usage"] == "junk" and par_nom["Factures"]["usage"] is None
    assert par_nom["Archives"]["selectionnable"] is False and par_nom["Archives"]["enfants"] is True
    assert par_nom["Factures/2026"]["delimiteur"] == "/"
    # Doublons (casse), lignes illisibles, délimiteur NIL.
    assert [d["nom"] for d in dossiers.analyser_liste([b'() NIL "inbox"', b'() NIL "INBOX"', b"n'importe quoi", ("t",)])] == ["inbox"]
    assert dossiers.analyser_liste([b'() NIL "Seul"'])[0]["delimiteur"] is None
    assert dossiers.analyser_liste(None) == []


def test_parent_chemin_libelle():
    assert dossiers.parent_de("Factures/2026", "/") == "Factures" and dossiers.parent_de("INBOX", "/") is None
    assert dossiers.parent_de("INBOX.Factures", ".") == "INBOX" and dossiers.parent_de("Seul", None) is None
    assert dossiers.chemin_de("Archives/Courrier ind&AOk-sirable", "/") == "Archives / Courrier indésirable"
    assert dossiers.libelle_de("Archives/Courrier ind&AOk-sirable", "/") == "Courrier indésirable"
    assert dossiers.libelle_de("Seul", None) == "Seul"


# ─── Faux serveur ─────────────────────────────────────────────────────────────────────

class Serveur:
    """Dossiers → UID ; chaque SELECT et chaque LIST sont notés. Un dossier absent de `uids` ne s'ouvre pas."""

    def __init__(self, uids: dict | None = None, liste=None):
        self.uids = uids if uids is not None else {"INBOX": [1, 2], "Spam": [7], "Factures": [11, 12], "Factures/2026": [21]}
        self.liste = list(liste if liste is not None else LISTE)
        self.ouvert, self.selects, self.lists = None, [], 0

    def select(self, dossier, readonly=False):
        dossier = dossier.strip('"')
        self.selects.append((dossier, readonly))
        if dossier not in self.uids:
            return "NO", [b"inconnu"]
        self.ouvert = dossier
        return "OK", [b"1"]

    def response(self, cle):
        return cle, [str(5 + len(self.ouvert)).encode()]

    def list(self, *args):
        self.lists += 1
        return "OK", list(self.liste)

    def uid(self, commande, *args):
        uids = self.uids[self.ouvert]
        if commande == "SEARCH":
            return "OK", [" ".join(map(str, uids)).encode()]
        ensemble, quoi = args
        rep = []
        for u in (int(x) for x in ensemble.split(",") if x):
            if "HEADER" in quoi:
                rep += [(b"%d (UID %d FLAGS () RFC822.SIZE 50 BODY[...] {1}" % (u, u),
                         b"From: edf@exemple.test\r\nSubject: " + self.ouvert.encode() + b" %d\r\n\r\n" % u), b")"]
            elif "FLAGS" in quoi:
                rep.append(b"%d (UID %d FLAGS ())" % (u, u))
        return "OK", rep

    def logout(self):
        pass


def _sync(serveur, spam, suivis):
    with patch.object(releve, "_connecter", return_value=serveur):
        return releve._releve_sync(("imap.exemple.test", 993, "ssl"), True, "u", "p", 7, None, None, QUAND, spam, suivis)


def test_releve_sync_lit_la_liste_et_les_dossiers_suivis_en_lecture_seule():
    s = Serveur()
    r = _sync(s, {}, [{"nom": "Factures", "uidvalidity": None, "dernier_uid": None}, {"nom": "Inconnu"}])
    assert [d["nom"] for d in r["liste"]][:2] == ["INBOX", "Factures"] and s.lists == 1
    assert r["spam_nom"] == "Spam" and [e["uid"] for e in r["spam"]["nouveaux"]] == [7]
    assert [e["uid"] for e in r["dossiers"]["Factures"]["nouveaux"]] == [11, 12]
    assert r["dossiers"]["Inconnu"] is None, "un dossier qui ne s'ouvre pas n'est pas une erreur"
    assert all(lecture for _d, lecture in s.selects), "chaque dossier est ouvert en lecture seule"
    assert [d for d, _ in s.selects] == ["INBOX", "Spam", "Factures", "Inconnu"]


def test_releve_sync_sans_demande_ne_lit_pas_la_liste():
    s = Serveur()
    r = _sync(s, None, None)
    assert "liste" not in r and s.lists == 0 and r["dossiers"] == {}


# ─── Relève en base ───────────────────────────────────────────────────────────────────

async def _compte(fabrique) -> uuid.UUID:
    async with fabrique() as db:
        c = MailCompte(utilisateur_id=uuid.uuid4(), fournisseur="imap", libelle="Perso", adresse="x@exemple.test",
                       imap_hote="imap.exemple.test", identifiant="x@exemple.test")
        db.add(c)
        await db.commit()
        return c.id


async def _arbre(fabrique, cid) -> dict:
    async with fabrique() as db:
        return {d.nom: d for d in (await db.execute(select(MailDossier).where(MailDossier.compte_id == cid))).scalars().all()}


async def _dossiers_du_cache(fabrique, cid) -> list[str]:
    async with fabrique() as db:
        return sorted(m.dossier for m in (await db.execute(select(MailMessage).where(MailMessage.compte_id == cid))).scalars().all())


@pytest.mark.asyncio
async def test_relever_construit_l_arbre_et_ne_releve_que_les_suivis(test_engine):
    fabrique = async_sessionmaker(test_engine, expire_on_commit=False)
    cid = await _compte(fabrique)
    serveur = Serveur()
    with patch.object(releve, "AsyncSessionLocal", fabrique), patch.object(releve, "_connecter", return_value=serveur), \
            patch.object(releve, "secret_de", AsyncMock(return_value="p")):
        stats = await releve.relever(cid)
        assert stats["nouveaux"] == 2 and stats["spam"]["nouveaux"] == 1 and stats["suivis"] == 0
        assert stats["dossiers"] == {"dossiers": 7, "nouveaux": 7, "disparus": 0}
        arbre = await _arbre(fabrique, cid)
        assert arbre["INBOX"].suivi and arbre["INBOX"].usage == "inbox"
        assert arbre["Spam"].suivi and arbre["Spam"].usage == "junk"
        assert arbre["Corbeille"].usage == "trash" and not arbre["Corbeille"].suivi
        assert arbre["Factures/2026"].parent_nom == "Factures" and arbre["Factures/2026"].chemin == "Factures / 2026"
        assert arbre["Archives"].selectionnable is False
        assert arbre["Archives/Courrier ind&AOk-sirable"].libelle == "Courrier indésirable"
        assert [d for d, _ in serveur.selects] == ["INBOX", "Spam"], "les dossiers non suivis ne sont pas ouverts"
        assert await _dossiers_du_cache(fabrique, cid) == ["INBOX", "INBOX", "Spam"]

        # La personne coche « Factures » : la relève suivante rapatrie ses mails, sous son nom serveur.
        async with fabrique() as db:
            d = (await db.execute(select(MailDossier).where(MailDossier.compte_id == cid, MailDossier.nom == "Factures"))).scalar_one()
            d.suivi = True
            await db.commit()
        serveur.selects.clear()
        stats2 = await releve.relever(cid)
        assert stats2["suivis"] == 2 and stats2["nouveaux"] == 0 and stats2["dossiers"]["nouveaux"] == 0
        assert [d for d, _ in serveur.selects] == ["INBOX", "Spam", "Factures"]
        assert await _dossiers_du_cache(fabrique, cid) == ["Factures", "Factures", "INBOX", "INBOX", "Spam"]
        arbre = await _arbre(fabrique, cid)
        assert arbre["Factures"].uidvalidity == 5 + len("Factures") and arbre["Factures"].dernier_uid == 12

        # Incrémental : un nouveau mail dans Factures, rien d'autre.
        serveur.uids["Factures"].append(13)
        stats3 = await releve.relever(cid)
        assert stats3["suivis"] == 1 and (await _arbre(fabrique, cid))["Factures"].dernier_uid == 13

        # Le dossier disparaît du serveur : il quitte l'arbre, et son cache avec lui ; la réception reste.
        serveur.liste = [ligne for ligne in serveur.liste if b"Factures" not in ligne]
        del serveur.uids["Factures"], serveur.uids["Factures/2026"]
        stats4 = await releve.relever(cid)
        assert stats4["dossiers"]["disparus"] == 2
        arbre = await _arbre(fabrique, cid)
        assert "Factures" not in arbre and "Factures/2026" not in arbre and "INBOX" in arbre
        assert await _dossiers_du_cache(fabrique, cid) == ["INBOX", "INBOX", "Spam"]


@pytest.mark.asyncio
async def test_une_liste_vide_ne_vide_pas_l_arbre(db_session):
    c = await _boite(db_session, CAMILLE)
    assert (await dossiers.synchroniser(db_session, c, dossiers.analyser_liste(LISTE)))["nouveaux"] == 7
    assert await dossiers.synchroniser(db_session, c, []) == {"dossiers": 0, "nouveaux": 0, "disparus": 0}
    assert len((await db_session.execute(select(MailDossier).where(MailDossier.compte_id == c.id))).scalars().all()) == 7


@pytest.mark.asyncio
async def test_spam_trouve_par_nom_devient_junk(db_session):
    c = await _boite(db_session, CAMILLE)
    liste = dossiers.analyser_liste([b'() "/" "INBOX"', b'() "/" "Junk"'])
    assert liste[1]["usage"] is None
    await dossiers.synchroniser(db_session, c, liste, nom_spam="Junk")
    d = (await db_session.execute(select(MailDossier).where(MailDossier.compte_id == c.id, MailDossier.nom == "Junk"))).scalar_one()
    assert d.usage == "junk" and d.suivi is True and dossiers.nom_cache(d) == "Spam"


# ─── Routes ───────────────────────────────────────────────────────────────────────────

async def _arbre_en_base(db, c) -> dict:
    await dossiers.synchroniser(db, c, dossiers.analyser_liste(LISTE))
    return {d.nom: d for d in (await db.execute(select(MailDossier).where(MailDossier.compte_id == c.id))).scalars().all()}


async def _mail(db, c, dossier, uid, objet, lu=False, **k):
    m = MailMessage(compte_id=c.id, dossier=dossier, uidvalidity=1, uid=uid, objet=objet, lu=lu, date=QUAND, **k)
    db.add(m)
    await db.flush()
    return m


@pytest.mark.asyncio
async def test_lister_mes_dossiers_avec_compteurs_du_cache(client, db_session):
    app, http = client
    _en_tant_que(app, CAMILLE)
    c = await _boite(db_session, CAMILLE)
    autre = await _boite(db_session, DOMINIQUE)
    arbre = await _arbre_en_base(db_session, c)
    await dossiers.synchroniser(db_session, autre, dossiers.analyser_liste([b'() "/" "INBOX"', b'() "/" "Secret"']))
    arbre["Factures"].suivi = True
    await _mail(db_session, c, "INBOX", 1, "Bonjour")
    await _mail(db_session, c, "INBOX", 2, "Facture", lu=True)
    await _mail(db_session, c, "Spam", 3, "Gagnez")
    await _mail(db_session, c, "Factures", 4, "EDF")
    await db_session.flush()
    r = (await http.get("/api/mail/dossiers")).json()["dossiers"]
    assert [d["nom"] for d in r] == [d["nom"] for d in dossiers.analyser_liste(LISTE)], "l'ordre du serveur, mes boîtes seulement"
    par_nom = {d["nom"]: d for d in r}
    assert par_nom["INBOX"] | {"nb": 2, "non_lus": 1, "toujours_suivi": True, "suivi": True} == par_nom["INBOX"]
    assert par_nom["Spam"]["nb"] == 1 and par_nom["Spam"]["usage"] == "junk"
    assert par_nom["Factures"]["nb"] == 1 and par_nom["Factures"]["suivi"] is True
    assert par_nom["Corbeille"]["nb"] == 0 and par_nom["Corbeille"]["suivi"] is False
    assert par_nom["Archives/Courrier ind&AOk-sirable"]["libelle"] == "Courrier indésirable"
    r2 = (await http.get(f"/api/mail/dossiers?compte_id={c.id}")).json()["dossiers"]
    assert len(r2) == 7
    assert (await http.get(f"/api/mail/dossiers?compte_id={autre.id}")).status_code == 404


@pytest.mark.asyncio
async def test_la_vue_principale_ignore_un_dossier_suivi_et_le_filtre_le_montre(client, db_session):
    app, http = client
    _en_tant_que(app, CAMILLE)
    c = await _boite(db_session, CAMILLE)
    arbre = await _arbre_en_base(db_session, c)
    arbre["Factures"].suivi = True
    await _mail(db_session, c, "INBOX", 1, "Bonjour")
    await _mail(db_session, c, "Factures", 2, "EDF")
    await _mail(db_session, c, "Factures", 3, "Pub", indesirable=True)
    await _mail(db_session, c, "Spam", 4, "Gagnez")
    await db_session.flush()
    liste = (await http.get("/api/mail/messages")).json()
    assert [m["objet"] for m in liste["messages"]] == ["Bonjour"]
    assert (await http.get("/api/mail/tableau")).json()["compteurs"]["total"] == 1
    factures = (await http.get(f"/api/mail/messages?dossier={arbre['Factures'].id}")).json()
    assert [m["objet"] for m in factures["messages"]] == ["EDF"], "les indésirables gardent leur tuile"
    spam = (await http.get(f"/api/mail/messages?dossier={arbre['Spam'].id}")).json()
    assert [m["objet"] for m in spam["messages"]] == ["Gagnez"]
    inbox = (await http.get(f"/api/mail/messages?dossier={arbre['INBOX'].id}")).json()
    assert [m["objet"] for m in inbox["messages"]] == ["Bonjour"]
    # Un filtre se combine (recherche) ; un dossier d'une autre personne ou inconnu : 404.
    assert (await http.get(f"/api/mail/messages?dossier={arbre['Factures'].id}&q=zzz")).json()["total"] == 0
    assert (await http.get(f"/api/mail/messages?dossier={uuid.uuid4()}")).status_code == 404
    assert (await http.get("/api/mail/messages?dossier=pas-un-id")).status_code == 404
    _en_tant_que(app, DOMINIQUE)
    assert (await http.get(f"/api/mail/messages?dossier={arbre['Factures'].id}")).status_code == 404


@pytest.mark.asyncio
async def test_suivre_un_dossier_lance_la_releve_et_decocher_vide_son_cache(client, db_session):
    app, http = client
    _en_tant_que(app, CAMILLE)
    c = await _boite(db_session, CAMILLE)
    arbre = await _arbre_en_base(db_session, c)
    r = await http.patch(f"/api/mail/dossiers/{arbre['Factures'].id}", json={"suivi": True})
    assert r.status_code == 200 and r.json()["dossier"]["suivi"] is True and r.json()["releve_lancee"] is True
    jobs = (await db_session.execute(select(Job).where(Job.type == "mail_releve"))).scalars().all()
    assert len(jobs) == 1 and jobs[0].parametres["compte_id"] == str(c.id)
    # Une seconde coche pendant que la relève attend : pas de second job.
    r = await http.patch(f"/api/mail/dossiers/{arbre['Factures/2026'].id}", json={"suivi": True})
    assert r.json()["releve_lancee"] is False
    assert len((await db_session.execute(select(Job).where(Job.type == "mail_releve"))).scalars().all()) == 1
    # Décocher : les mails du dossier quittent le cache, son suivi incrémental repart de zéro.
    await _mail(db_session, c, "Factures", 9, "EDF")
    await _mail(db_session, c, "INBOX", 1, "Bonjour")
    arbre["Factures"].uidvalidity, arbre["Factures"].dernier_uid = 5, 9
    await db_session.flush()
    r = await http.patch(f"/api/mail/dossiers/{arbre['Factures'].id}", json={"suivi": False})
    assert r.status_code == 200 and r.json()["dossier"]["suivi"] is False and r.json()["dossier"]["nb"] == 0
    restants = sorted(m.dossier for m in (await db_session.execute(select(MailMessage))).scalars().all())
    assert restants == ["INBOX"]
    await db_session.refresh(arbre["Factures"])
    assert arbre["Factures"].uidvalidity is None and arbre["Factures"].dernier_uid is None
    # Réception, Spam et dossier sans mails : refusés ; dossier d'une autre personne : 404.
    for nom in ("INBOX", "Spam", "Archives"):
        assert (await http.patch(f"/api/mail/dossiers/{arbre[nom].id}", json={"suivi": True})).status_code == 400
    assert (await http.patch(f"/api/mail/dossiers/{uuid.uuid4()}", json={"suivi": True})).status_code == 404
    _en_tant_que(app, DOMINIQUE)
    assert (await http.patch(f"/api/mail/dossiers/{arbre['Corbeille'].id}", json={"suivi": True})).status_code == 404
