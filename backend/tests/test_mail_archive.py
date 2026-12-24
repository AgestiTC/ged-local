"""Tests — archiver un mail (.eml) dans la GED (plan mails-ecrire-boite, étape 2) : nom et dossier proposés
(B7 : à côté des PJ rangées, sinon <racine>/Mails/<Catégorie>/<AAAA>), chaîne d'archivage (antivirus, empreinte,
écriture, indexation, tags), copie exacte liée, deux fois = un seul fichier, annulation = quarantaine + fiche
retirée, routes et réglage. Données fictives ; ni IMAP, ni Tika, ni NAS."""
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from sqlalchemy import select, text

from models.document import Document
from models.mail import MailArchive
from models.metadata import MetadonneeIA
from models.reorg import ReorgMove
from services.mail import archive, pieces
from tests.test_mail_pieces import _boite, _mail, _piece
from tests.test_mail_releve import CAMILLE, DOMINIQUE, _en_tant_que, client  # noqa: F401 — fixture

# ruff: noqa: F811 — `client` est une fixture importée, redéclarée par les paramètres des tests

EML = b"From: EDF <factures@edf.test>\r\nSubject: Votre facture\r\n\r\nBonjour, voici votre facture.\r\n"
QUAND = datetime(2026, 11, 12, 9, 30, tzinfo=timezone.utc)
NOM = "2026-11-27_EDF_Votre facture.eml"      # `_mail` date du 27/11/2026


async def _lecteur(compte, mail):
    return EML


async def _sain(chemin):
    return True, None


@pytest.fixture(autouse=True)
def _sans_antivirus_ni_racine():
    with patch.object(pieces, "_antivirus", _sain), patch.object(archive, "racine_reglee", return_value=""):
        yield


def _indexeur(db):
    async def indexer(lu, final):
        assert lu.read_bytes() == EML, "le fichier indexé est le mail d'origine"
        doc = Document(chemin=final, nom=final.rsplit("/", 1)[-1], extension="eml", hash_sha256="x", statut="extracted",
                       source="mail")
        db.add(doc)
        await db.flush()
        return str(doc.id)
    return indexer


async def _deplacer(db, source, dossier, nom):
    return f"{dossier}/{nom}"


# ─── Pur ──────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("mail, attendu", [
    (SimpleNamespace(date=QUAND, expediteur="factures@edf.test", expediteur_nom="EDF", objet="Votre facture : novembre"),
     "2026-11-12_EDF_Votre facture novembre.eml"),
    (SimpleNamespace(date=QUAND, expediteur="no-reply@banque.test", expediteur_nom=None, objet=None),
     "2026-11-12_no-reply_sans objet.eml"),
    (SimpleNamespace(date=QUAND, expediteur=None, expediteur_nom="../Crèche/Les Lutins", objet="A" * 80),
     "2026-11-12_CrècheLes Lutins_" + "A" * 60 + ".eml"),
])
def test_nom_eml(mail, attendu):
    assert archive.nom_eml(mail) == attendu


def test_dossier_sous_racine():
    assert archive.dossier_sous_racine("smb://nas/Documents/", "factures", QUAND) == "smb://nas/Documents/Mails/Factures/2026"
    assert archive.dossier_sous_racine("smb://nas/Documents", "ecole", QUAND) == "smb://nas/Documents/Mails/Crèche école/2026"
    assert archive.dossier_sous_racine("/app/documents/GED", None, QUAND) == "/app/documents/GED/Mails/Divers/2026"


def test_racine_valide():
    assert archive.racine_valide("") is None
    assert archive.racine_valide("smb://nas/Documents/Archives") is None
    assert archive.racine_valide("smb://nas") is not None, "un partage au moins"
    assert archive.racine_valide("smb://nas/Documents/../Autre") is not None
    assert archive.racine_valide("Documents/Archives") is not None, "relatif refusé"
    with patch("services.scan_service.local_autorise", return_value=True):
        assert archive.racine_valide("/app/documents/Archives") is None


def test_dossier_autorise():
    assert archive.dossier_autorise("smb://nas/Documents/Factures/2026", pieces="smb://nas/Documents/Factures/2026", racine="")
    assert archive.dossier_autorise("smb://nas/Documents/Factures/2026/EDF", pieces="smb://nas/Documents/Factures/2026", racine="")
    assert archive.dossier_autorise("smb://nas/Archives/Mails/Banque/2026", pieces=None, racine="smb://nas/Archives/")
    assert not archive.dossier_autorise("smb://nas/Ailleurs", pieces="smb://nas/Documents/Factures/2026", racine="smb://nas/Archives")
    assert not archive.dossier_autorise("", pieces=None, racine="smb://nas/Archives")


# ─── Où archiver ──────────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_dossier_propose_pieces_puis_racine_puis_rien(db_session):
    c = await _boite(db_session, CAMILLE)
    m = await _mail(db_session, c, categorie="factures")
    assert await archive.dossier_propose(db_session, m) == (None, "aucun")
    with patch.object(archive, "racine_reglee", return_value="smb://nas/Archives"):
        assert await archive.dossier_propose(db_session, m) == ("smb://nas/Archives/Mails/Factures/2026", "racine")
        await _piece(db_session, c, m, statut="range", chemin="smb://nas/Documents/Factures/2026/Énergie/f.pdf",
                     range_le=QUAND)
        assert await archive.dossier_propose(db_session, m) == ("smb://nas/Documents/Factures/2026/Énergie", "pieces"), \
            "à côté des pièces jointes d'abord (B7)"


# ─── Archiver ─────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_archiver_ecrit_indexe_et_etiquette(db_session):
    c = await _boite(db_session, CAMILLE)
    m = await _mail(db_session, c, categorie="factures")
    a = archive.preparer(db_session, None, c, m, dossier="smb://nas/Archives/Mails/Factures/2026", nom=None)
    await db_session.flush()
    ecrits = {}

    async def deplacer(db, source, dossier, nom):
        with open(source, "rb") as f:
            ecrits["contenu"] = f.read()
        return f"{dossier}/{nom}"

    with patch("services.scan_service.deplacer", deplacer):
        r = await archive.archiver(db_session, a, c, m, lecteur=_lecteur, indexer=_indexeur(db_session))
    assert ecrits["contenu"] == EML
    assert r["chemin"] == f"smb://nas/Archives/Mails/Factures/2026/{NOM}"
    assert a.statut == "archive" and a.chemin == r["chemin"] and str(a.document_id) == r["document_id"]
    assert a.sha256 and a.archive_le is not None and a.erreur is None
    meta = (await db_session.execute(select(MetadonneeIA).where(MetadonneeIA.document_id == a.document_id))).scalar_one()
    assert meta.tags == ["mail archivé", "Factures"]


@pytest.mark.asyncio
async def test_archiver_copie_exacte_liee_sans_ecrire(db_session):
    import hashlib
    c = await _boite(db_session, CAMILLE)
    m = await _mail(db_session, c)
    existant = Document(chemin="smb://nas/Archives/deja.eml", nom="deja.eml", extension="eml",
                        hash_sha256=hashlib.sha256(EML).hexdigest(), statut="enriched")
    db_session.add(existant)
    await db_session.flush()
    a = archive.preparer(db_session, None, c, m, dossier="smb://nas/Archives/Mails/Divers/2026", nom=None)
    with patch("services.scan_service.deplacer") as deplacer:
        r = await archive.archiver(db_session, a, c, m, lecteur=_lecteur)
    deplacer.assert_not_called()
    assert r["deja"] is True and a.statut == "archive" and a.document_id == existant.id
    assert a.chemin == "smb://nas/Archives/deja.eml"


@pytest.mark.asyncio
async def test_archiver_refuse_par_antivirus(db_session):
    c = await _boite(db_session, CAMILLE)
    m = await _mail(db_session, c)
    a = archive.preparer(db_session, None, c, m, dossier="smb://nas/Archives", nom=None)

    async def infecte(chemin):
        return False, "Eicar-Test"

    with patch.object(pieces, "_antivirus", infecte), patch("services.scan_service.deplacer") as deplacer, \
            pytest.raises(archive.ErreurArchive, match="antivirus"):
        await archive.archiver(db_session, a, c, m, lecteur=_lecteur)
    deplacer.assert_not_called()


@pytest.mark.asyncio
async def test_annuler_quarantaine_et_fiche_retiree(db_session):
    c = await _boite(db_session, CAMILLE)
    m = await _mail(db_session, c)
    a = archive.preparer(db_session, None, c, m, dossier="smb://nas/Archives/Mails/Divers/2026", nom=None)
    await db_session.flush()
    with patch("services.scan_service.deplacer", _deplacer):
        await archive.archiver(db_session, a, c, m, lecteur=_lecteur, indexer=_indexeur(db_session))
        doc_id = a.document_id
        await archive.annuler(db_session, a)
    assert a.statut == "annule" and a.chemin is None and a.document_id is None
    assert await db_session.get(Document, doc_id) is None, "la fiche est retirée"
    mv = (await db_session.execute(select(ReorgMove).where(ReorgMove.batch_id == a.id))).scalar_one()
    assert mv.chemin_dest == f"smb://nas/Archives/Mails/Divers/2026/DOUBLON-MATOTEQUE/{NOM}"
    assert mv.origine == "quarantaine"
    with pytest.raises(archive.ErreurArchive):
        await archive.annuler(db_session, a)


@pytest.mark.asyncio
async def test_collision_de_nom_le_nom_reel_est_garde_et_la_quarantaine_le_suit(db_session):
    c = await _boite(db_session, CAMILLE)
    m = await _mail(db_session, c)
    a = archive.preparer(db_session, None, c, m, dossier="smb://nas/Archives/Mails/Divers/2026", nom=None)
    await db_session.flush()
    deplaces = []

    async def deplacer(db, source, dossier, nom):
        deplaces.append((dossier, nom))
        return f"{dossier}/{nom[:-4]}_(1).eml" if len(deplaces) == 1 else f"{dossier}/{nom}"

    with patch("services.scan_service.deplacer", deplacer):
        r = await archive.archiver(db_session, a, c, m, lecteur=_lecteur, indexer=_indexeur(db_session))
        assert a.nom == f"{NOM[:-4]}_(1).eml" and r["chemin"].endswith(a.nom), "le nom réellement écrit"
        await archive.annuler(db_session, a)
    assert deplaces[1] == ("smb://nas/Archives/Mails/Divers/2026/DOUBLON-MATOTEQUE", f"{NOM[:-4]}_(1).eml"), \
        "mis en quarantaine, pas seulement délié"
    assert a.statut == "annule"


@pytest.mark.asyncio
async def test_annuler_une_copie_liee_delie_seulement(db_session):
    import hashlib
    c = await _boite(db_session, CAMILLE)
    m = await _mail(db_session, c)
    existant = Document(chemin="smb://nas/Archives/deja.eml", nom="deja.eml", extension="eml",
                        hash_sha256=hashlib.sha256(EML).hexdigest(), statut="enriched")
    db_session.add(existant)
    await db_session.flush()
    a = archive.preparer(db_session, None, c, m, dossier="smb://nas/Archives", nom=None)
    with patch("services.scan_service.deplacer") as deplacer:
        await archive.archiver(db_session, a, c, m, lecteur=_lecteur)
        await archive.annuler(db_session, a)
    deplacer.assert_not_called()
    assert a.statut == "annule" and await db_session.get(Document, existant.id) is not None


# ─── Tâche du worker ──────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_handler_archive_et_note_l_echec(db_session):
    from services.job_worker import JobContext
    c = await _boite(db_session, CAMILLE)
    m = await _mail(db_session, c)
    a = archive.preparer(db_session, None, c, m, dossier="smb://nas/Archives/Mails/Divers/2026", nom=None)
    await db_session.commit()

    class Session:
        async def __aenter__(self):
            return db_session

        async def __aexit__(self, *_):
            return False

    async def ok(db, archive_, compte, mail, **k):
        archive_.statut, archive_.chemin = "archive", "smb://nas/Archives/Mails/Divers/2026/x.eml"
        return {"document_id": None, "chemin": archive_.chemin, "deja": False}

    async def rapport(*_a, **_k):
        return None

    ctx = JobContext(job_id="j1", type=archive.TYPE_JOB, parametres={"archive_id": str(a.id)}, document_id=None)
    with patch.object(archive, "AsyncSessionLocal", Session), patch.object(archive, "archiver", ok), \
            patch.object(JobContext, "report", rapport):
        r = await archive.handler_mail_archiver(ctx)
    assert r["chemin"].endswith("x.eml") and a.statut == "archive"
    # Rejouée : l'archive n'est plus `en_cours`, rien n'est refait.
    with patch.object(archive, "AsyncSessionLocal", Session), patch.object(JobContext, "report", rapport):
        assert (await archive.handler_mail_archiver(ctx))["ignore"] is True

    a.statut = "en_cours"
    await db_session.commit()

    async def plante(db, archive_, compte, mail, **k):
        raise archive.ErreurArchive("Choisissez le dossier où archiver ce mail.")

    with patch.object(archive, "AsyncSessionLocal", Session), patch.object(archive, "archiver", plante), \
            patch.object(JobContext, "report", rapport):
        r = await archive.handler_mail_archiver(ctx)
    assert a.statut == "erreur" and a.erreur == r["erreur"] == "Choisissez le dossier où archiver ce mail."


# ─── Routes ───────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_routes_archivage_personnel_et_proposition(client, db_session):
    app, http = client
    _en_tant_que(app, CAMILLE)
    c = await _boite(db_session, CAMILLE)
    m = await _mail(db_session, c, categorie="banque")
    r = (await http.get(f"/api/mail/messages/{m.id}/archivage")).json()
    assert r == {"archive": None, "dossier_propose": None, "origine": "aucun", "nom_propose": NOM, "racine_reglee": False}
    # Sans dossier proposé ni choisi : on le dit (409), rien n'est enfilé.
    assert (await http.post(f"/api/mail/messages/{m.id}/archiver", json={})).status_code == 409
    assert (await db_session.execute(text("SELECT COUNT(*) FROM jobs WHERE type = 'mail_archiver'"))).scalar() == 0
    with patch.object(archive, "racine_reglee", return_value="smb://nas/Archives"):
        r = (await http.get(f"/api/mail/messages/{m.id}/archivage")).json()
        assert r["dossier_propose"] == "smb://nas/Archives/Mails/Banque/2026" and r["origine"] == "racine"
        hors = await http.post(f"/api/mail/messages/{m.id}/archiver", json={"dossier": "smb://nas/Ailleurs"})
        assert hors.status_code == 400
        _en_tant_que(app, DOMINIQUE)
        assert (await http.get(f"/api/mail/messages/{m.id}/archivage")).status_code == 404
        assert (await http.post(f"/api/mail/messages/{m.id}/archiver", json={})).status_code == 404


@pytest.mark.asyncio
async def test_routes_archiver_enfile_une_fois_puis_annule(client, db_session):
    app, http = client
    _en_tant_que(app, CAMILLE)
    c = await _boite(db_session, CAMILLE)
    m = await _mail(db_session, c, categorie="factures")
    await _piece(db_session, c, m, statut="range", chemin="smb://nas/Documents/Factures/2026/Énergie/f.pdf", range_le=QUAND)
    r = await http.post(f"/api/mail/messages/{m.id}/archiver", json={"nom": "facture EDF"})
    assert r.status_code == 202, r.text
    corps = r.json()
    assert corps["archive"]["statut"] == "en_cours" and corps["archive"]["nom"] == "facture EDF.eml"
    assert corps["archive"]["dossier"] == "smb://nas/Documents/Factures/2026/Énergie", "à côté de la pièce jointe"
    assert (await db_session.execute(text("SELECT COUNT(*) FROM jobs WHERE type = 'mail_archiver'"))).scalar() == 1
    # Déjà en cours : 409, pas de deuxième tâche.
    assert (await http.post(f"/api/mail/messages/{m.id}/archiver", json={})).status_code == 409
    assert (await db_session.execute(text("SELECT COUNT(*) FROM jobs WHERE type = 'mail_archiver'"))).scalar() == 1
    # La liste des mails porte l'archive.
    liste = (await http.get("/api/mail/messages")).json()["messages"]
    assert next(x for x in liste if x["id"] == str(m.id))["archive"]["statut"] == "en_cours"

    a = (await db_session.execute(select(MailArchive).where(MailArchive.mail_id == m.id))).scalar_one()
    a.statut, a.chemin = "archive", f"{a.dossier}/{a.nom}"
    doc = Document(chemin=a.chemin, nom=a.nom, extension="eml", hash_sha256="x", statut="extracted", source="mail")
    db_session.add(doc)
    await db_session.flush()
    a.document_id = doc.id
    await db_session.commit()
    assert (await http.post(f"/api/mail/messages/{m.id}/archiver", json={})).status_code == 409, "déjà archivé = un seul fichier"
    # La fiche GED renvoie au mail — à sa seule propriétaire.
    from routers.documents import _mails_d_origine
    origines = await _mails_d_origine(db_session, doc.id, CAMILLE)
    assert [{**x, "date": x["date"][:10]} for x in origines] == [
        {"expediteur": "factures@edf.test", "objet": "Votre facture", "date": "2026-11-27", "piece": None, "mail_id": str(m.id)}]
    assert await _mails_d_origine(db_session, doc.id, DOMINIQUE) == []
    _en_tant_que(app, DOMINIQUE)
    assert (await http.post(f"/api/mail/archives/{a.id}/annuler")).status_code == 404
    _en_tant_que(app, CAMILLE)
    with patch("services.scan_service.deplacer", _deplacer):
        r = await http.post(f"/api/mail/archives/{a.id}/annuler")
    assert r.status_code == 200 and r.json()["archive"]["statut"] == "annule"
    assert await db_session.get(Document, doc.id) is None
    assert (await http.get(f"/api/mail/messages/{m.id}/archivage")).json()["archive"] is None
    # Après annulation, on peut archiver à nouveau (même ligne, remise en cours).
    assert (await http.post(f"/api/mail/messages/{m.id}/archiver", json={})).status_code == 202
    assert (await db_session.execute(text("SELECT COUNT(*) FROM mail_archives"))).scalar() == 1


@pytest.mark.asyncio
async def test_reglage_racine_valide(client, db_session):
    _app, http = client
    r = await http.put("/api/system/config", json={"mail_archive_racine": "Documents/relatif"})
    assert r.status_code == 422 and "mail_archive_racine" in r.text
    r = await http.put("/api/system/config", json={"mail_archive_racine": "smb://nas/Archives/Mails/"})
    assert r.status_code == 200, r.text
    from services import runtime_config
    assert runtime_config.effective("mail_archive_racine") == "smb://nas/Archives/Mails"
    assert (await http.put("/api/system/config", json={"mail_archive_racine": ""})).status_code == 200
