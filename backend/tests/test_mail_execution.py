"""
Tests — traitement automatique des mails, étape 2 : EXÉCUTION des suites sans risque et leur ANNULATION
(plan mails-traitement-automatique, § 5, A1 et A2).

Acceptation du plan : un mail corrigé à la main n'est jamais retraité ; une pièce d'un expéditeur jamais validé
reste « à décider » ; annuler remet tout en place (statut proposé d'avant, fichier en quarantaine, fiche retirée,
pièce à ranger) ; rejouer le job ne refait pas une action faite. Et : à blanc rien n'est fait ; le job de
rangement rend son verdict à la suite ; la route n'annule que SES suites.
"""
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker

from models.document import Document
from models.mail import MailAction, MailCompte, MailMessage, MailPiece
from models.reorg import ReorgMove
from models.scan import ScanProfil
from services.mail import execution, pieces, traitement
from tests.test_mail_releve import CAMILLE, DOMINIQUE, _boite, _en_tant_que, client  # noqa: F401 — fixture
from tests.test_mail_traitement import _reglages

DOSSIER = "/documents/Factures/EDF"


# ─── Pur ──────────────────────────────────────────────────────────────────────────────────────────

def test_destination_validee_prefere_la_correction():
    suivie = SimpleNamespace(proposition={"destination": "/A"}, correction=None)
    corrigee = SimpleNamespace(proposition={"destination": "/A"}, correction={"choix": {"dossier": "/B"}})
    assert execution.destination_validee(suivie) == "/A" and execution.destination_validee(corrigee) == "/B"
    assert execution.destination_validee(SimpleNamespace(proposition=None, correction=None)) is None


def test_expediteur_connu_par_adresse_ou_nom_sans_casse():
    m = SimpleNamespace(expediteur="Compta@EDF.test", expediteur_nom="EDF Factures")
    assert execution.expediteur_connu(m, {"compta@edf.test"}) and execution.expediteur_connu(m, {"edf factures"})
    assert not execution.expediteur_connu(m, {"autre@x.test"}) and not execution.expediteur_connu(m, set())


def test_dossier_quarantaine_local_et_smb():
    assert execution.dossier_quarantaine("/documents/Factures/EDF/f.pdf") == "/documents/Factures/EDF/DOUBLON-MATOTEQUE"
    assert execution.dossier_quarantaine("smb://nas/docs/Factures/f.pdf") == "smb://nas/docs/Factures/DOUBLON-MATOTEQUE"
    assert execution.dossier_quarantaine("C:\\docs\\f.pdf") == "C:/docs/DOUBLON-MATOTEQUE"


# ─── Jeu : une boîte ouverte, un profil, des mails et des pièces ───────────────────────────────────

async def _jeu(fabrique):
    """Facture d'EDF (expéditeur déjà validé vers DOSSIER) avec PJ sûre ; lettre d'info ; facture d'un inconnu avec
    PJ sûre ; lettre traitée À LA MAIN qui garde une suite prévue d'avant ; une PJ rangée à la main (la validation)."""
    async with fabrique() as db:
        c = MailCompte(utilisateur_id=CAMILLE.id, fournisseur="imap", libelle="Perso", adresse="c@exemple.test",
                       imap_hote="imap.exemple.test", identifiant="c@exemple.test", traitement_auto=True)
        profil = ScanProfil(nom="Factures", destination=DOSSIER, classement="ia_confirme", actif=True)
        db.add_all([c, profil])
        await db.flush()
        prop = {"profil_id": str(profil.id), "destination": DOSSIER, "confiance": 0.95, "nom": "2026-12_edf.pdf"}
        specs = [("Votre facture EDF", "compta@edf.test", "factures", "a_traiter", None),
                 ("Les nouveautés", "news@x.test", "lettres_info", None, None),
                 ("Facture n° 12", "inconnu@x.test", "factures", "a_traiter", None),
                 ("Déjà lue", "news@x.test", "lettres_info", None, "traite")]
        ms = []
        for i, (objet, de, cat, propose, statut) in enumerate(specs):
            m = MailMessage(compte_id=c.id, dossier="INBOX", uidvalidity=1, uid=i + 1, objet=objet, expediteur=de,
                            categorie=cat, categorie_par="regle", statut_propose=propose, statut=statut,
                            indesirable=False, indesirable_par="regle")
            db.add(m)
            ms.append(m)
        await db.flush()
        p0 = MailPiece(compte_id=c.id, mail_id=ms[0].id, partie="2", nom="facture.pdf", statut="a_ranger", proposition=prop)
        p2 = MailPiece(compte_id=c.id, mail_id=ms[2].id, partie="2", nom="facture.pdf", statut="a_ranger", proposition=prop)
        validee = MailPiece(compte_id=c.id, mail_id=None, partie="2", nom="novembre.pdf", statut="range",
                            expediteur="compta@edf.test", proposition={"destination": DOSSIER}, chemin=f"{DOSSIER}/novembre.pdf")
        ancienne = MailAction(compte_id=c.id, mail_id=ms[3].id, action="marquer_traite", raison="Lettre d'info",
                              confiance=1.0, etat="prevue", mode="actif", categorie="lettres_info")
        db.add_all([p0, p2, validee, ancienne])
        await db.commit()
        return c.id, [m.id for m in ms], (p0.id, p2.id, validee.id)


def _actif():
    return _reglages("actif", ("factures", "lettres_info"))


async def _actions(fabrique, mail_id=None):
    async with fabrique() as db:
        q = select(MailAction) if mail_id is None else select(MailAction).where(MailAction.mail_id == mail_id)
        return (await db.execute(q)).scalars().all()


@pytest.mark.asyncio
async def test_actif_marque_traite_et_range_seulement_un_expediteur_valide(test_engine):
    fabrique = async_sessionmaker(test_engine, expire_on_commit=False)
    cid, ids, (p0, p2, _v) = await _jeu(fabrique)
    with patch.object(traitement, "AsyncSessionLocal", fabrique), _actif():
        bilan = await traitement.calculer(cid)
    assert bilan["executees"] == 4, "« traité » sur la lettre + rangement de la facture d'EDF + les deux tâches mises en file"
    async with fabrique() as db:
        m0, m1, m2, m3 = [await db.get(MailMessage, i) for i in ids]
        assert m1.statut_propose == "traite" and m1.statut is None, "proposé, jamais posé"
        assert m0.statut_propose == "a_traiter", "une facture n'est pas « traitée » : il reste à payer"
        assert (await db.get(MailPiece, p0)).statut == "en_cours" and (await db.get(MailPiece, p2)).statut == "a_ranger"
        jobs = (await db.execute(text("SELECT parametres FROM jobs WHERE type = 'mail_pj_ranger'"))).scalars().all()
    assert len(jobs) == 1
    lettre = {a.action: a for a in await _actions(fabrique, ids[1])}
    assert lettre["marquer_traite"].etat == "faite" and lettre["marquer_traite"].objet_lie == {"avant": None}
    edf = {a.action: a for a in await _actions(fabrique, ids[0])}
    assert edf["ranger_piece"].etat == "en_cours" and edf["ranger_piece"].objet_lie["job_id"]
    assert edf["creer_tache"].etat == "en_cours" and edf["creer_tache"].objet_lie["job_id"], "étape 3 : un job par tâche"
    inconnu = {a.action: a for a in await _actions(fabrique, ids[2])}
    assert inconnu["ranger_piece"].etat == "a_decider" and execution.MOTIF_INCONNU in inconnu["ranger_piece"].raison
    # Un mail traité À LA MAIN n'est jamais retraité : sa suite d'avant est annulée, son statut intact.
    (vieille,) = await _actions(fabrique, ids[3])
    assert vieille.etat == "annulee" and execution.MOTIF_MAIN in vieille.raison
    async with fabrique() as db:
        m3 = await db.get(MailMessage, ids[3])
        assert (m3.statut, m3.statut_propose) == ("traite", None)
    # Rejouer : rien de plus n'est écrit ni refait.
    with patch.object(traitement, "AsyncSessionLocal", fabrique), _actif():
        bis = await traitement.calculer(cid)
    assert (bis["ecrites"], bis["executees"]) == (0, 0)
    async with fabrique() as db:
        assert (await db.execute(text("SELECT COUNT(*) FROM jobs WHERE type = 'mail_pj_ranger'"))).scalar() == 1
        assert len((await db.execute(select(MailAction).where(MailAction.mail_id == ids[1]))).scalars().all()) == 1


@pytest.mark.asyncio
async def test_a_blanc_ne_fait_rien_et_le_mode_suit_les_reglages(test_engine):
    fabrique = async_sessionmaker(test_engine, expire_on_commit=False)
    cid, ids, (p0, _p2, _v) = await _jeu(fabrique)
    with patch.object(traitement, "AsyncSessionLocal", fabrique), _reglages("a_blanc"):
        bilan = await traitement.calculer(cid)
    assert bilan["executees"] == 0
    async with fabrique() as db:
        assert (await db.get(MailMessage, ids[1])).statut_propose is None
        assert (await db.get(MailPiece, p0)).statut == "a_ranger"
        assert (await db.execute(text("SELECT COUNT(*) FROM jobs WHERE type = 'mail_pj_ranger'"))).scalar() == 0
    assert {a.mode for a in await _actions(fabrique, ids[0])} == {"a_blanc"}
    # La personne passe en actif : les lignes encore ouvertes suivent, et sont faites à la passe suivante.
    with patch.object(traitement, "AsyncSessionLocal", fabrique), _actif():
        bilan = await traitement.calculer(cid)
    assert bilan["executees"] == 4
    assert {a.mode for a in await _actions(fabrique, ids[0])} == {"actif"}


@pytest.mark.asyncio
async def test_le_job_de_rangement_rend_son_verdict_a_la_suite(test_engine):
    from services.job_worker import JobContext, _HANDLERS
    fabrique = async_sessionmaker(test_engine, expire_on_commit=False)
    cid, ids, (p0, p2, _v) = await _jeu(fabrique)
    with patch.object(traitement, "AsyncSessionLocal", fabrique), _actif():
        await traitement.calculer(cid)
    edf = {a.action: a for a in await _actions(fabrique, ids[0])}
    aid = str(edf["ranger_piece"].id)
    doc_id = str(uuid.uuid4())
    ok = AsyncMock(return_value={"document_id": doc_id, "chemin": f"{DOSSIER}/2026-12_edf.pdf", "deja": False})
    ctx = JobContext(str(uuid.uuid4()), pieces.TYPE_RANGER, {"piece_id": str(p0), "action_id": aid, "dossier": DOSSIER}, None)
    with patch.object(pieces, "AsyncSessionLocal", fabrique), patch.object(pieces, "ranger", ok), \
            patch.object(JobContext, "report", AsyncMock()):
        r = await _HANDLERS[pieces.TYPE_RANGER](ctx)
    assert r["document_id"] == doc_id
    async with fabrique() as db:
        a = await db.get(MailAction, uuid.UUID(aid))
        assert a.etat == "faite" and a.faite_le and a.objet_lie["chemin"].endswith("2026-12_edf.pdf")
    # En échec : la pièce reste à ranger, la suite passe « à décider » avec le motif — la personne tranche.
    async with fabrique() as db:
        piece = await db.get(MailPiece, p2)
        piece.statut = "en_cours"
        a2 = (await db.execute(select(MailAction).where(MailAction.mail_id == ids[2], MailAction.action == "ranger_piece"))).scalar_one()
        a2.etat = "en_cours"   # comme si la personne avait dit « faire quand même »
        await db.commit()
        aid2 = str(a2.id)
    ko = AsyncMock(side_effect=RuntimeError("NAS injoignable"))
    ctx = JobContext(str(uuid.uuid4()), pieces.TYPE_RANGER, {"piece_id": str(p2), "action_id": aid2, "dossier": DOSSIER}, None)
    with patch.object(pieces, "AsyncSessionLocal", fabrique), patch.object(pieces, "ranger", ko), \
            patch.object(JobContext, "report", AsyncMock()), pytest.raises(RuntimeError):
        await _HANDLERS[pieces.TYPE_RANGER](ctx)
    async with fabrique() as db:
        a = await db.get(MailAction, uuid.UUID(aid2))
        assert a.etat == "a_decider" and "NAS injoignable" in a.raison
        assert (await db.get(MailPiece, p2)).statut == "a_ranger"


# ─── Annulation ───────────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_annuler_marquer_traite_remet_le_statut_propose(test_engine):
    fabrique = async_sessionmaker(test_engine, expire_on_commit=False)
    cid, ids, _ = await _jeu(fabrique)
    with patch.object(traitement, "AsyncSessionLocal", fabrique), _actif():
        await traitement.calculer(cid)
    async with fabrique() as db:
        a = (await db.execute(select(MailAction).where(MailAction.mail_id == ids[1]))).scalar_one()
        await execution.annuler(db, a, par=CAMILLE.id)
        await db.commit()
        m = await db.get(MailMessage, ids[1])
        assert m.statut_propose is None and a.etat == "annulee" and a.annulee_le and a.decide_par == CAMILLE.id
        with pytest.raises(execution.ErreurAnnulation):
            await execution.annuler(db, a)
    # Un statut posé à la main entre-temps n'est pas touché par l'annulation.
    m2 = SimpleNamespace(statut="a_repondre", statut_propose="traite")
    execution.defaire_traite(SimpleNamespace(objet_lie={"avant": "a_traiter"}), m2)
    assert m2.statut_propose == "traite"


@pytest.mark.asyncio
async def test_annuler_un_rangement_met_le_fichier_en_quarantaine(test_engine, tmp_path):
    from services import scan_service
    fabrique = async_sessionmaker(test_engine, expire_on_commit=False)
    cid, ids, (p0, _p2, _v) = await _jeu(fabrique)
    dossier = tmp_path / "Factures"
    dossier.mkdir()
    fichier = dossier / "2026-12_edf.pdf"
    fichier.write_bytes(b"%PDF-1.4 test")
    async with fabrique() as db:
        doc = Document(chemin=str(fichier), nom=fichier.name, extension="pdf", hash_sha256="a" * 64)
        db.add(doc)
        await db.flush()
        piece = await db.get(MailPiece, p0)
        piece.statut, piece.chemin, piece.document_id = "range", str(fichier), doc.id
        a = MailAction(compte_id=cid, mail_id=ids[0], action="ranger_piece", cible=str(p0), raison="facture.pdf → …",
                       confiance=0.95, etat="faite", mode="actif", categorie="factures",
                       objet_lie={"job_id": "j", "document_id": str(doc.id), "chemin": str(fichier), "deja": False})
        db.add(a)
        await db.commit()
        doc_id, aid = doc.id, a.id
    async with fabrique() as db:
        a = await db.get(MailAction, aid)
        with patch.object(scan_service, "local_autorise", return_value=True):
            await execution.annuler(db, a, par=CAMILLE.id)
        await db.commit()
    assert not fichier.exists() and (dossier / "DOUBLON-MATOTEQUE" / "2026-12_edf.pdf").read_bytes() == b"%PDF-1.4 test"
    async with fabrique() as db:
        assert await db.get(Document, doc_id) is None, "la fiche GED est retirée"
        piece = await db.get(MailPiece, p0)
        assert (piece.statut, piece.chemin, piece.document_id, piece.range_le) == ("a_ranger", None, None, None)
        assert piece.proposition["destination"] == DOSSIER, "la proposition reste : la personne peut ranger elle-même"
        mv = (await db.execute(select(ReorgMove).where(ReorgMove.batch_id == aid))).scalar_one()
        assert (mv.origine, mv.chemin_source, mv.document_id) == ("quarantaine", str(fichier), doc_id)
        assert mv.chemin_dest.replace("\\", "/").endswith("Factures/DOUBLON-MATOTEQUE/2026-12_edf.pdf")
        assert (await db.get(MailAction, aid)).etat == "annulee"


@pytest.mark.asyncio
async def test_annuler_une_copie_liee_delie_sans_toucher_au_document(test_engine):
    fabrique = async_sessionmaker(test_engine, expire_on_commit=False)
    cid, ids, (p0, _p2, _v) = await _jeu(fabrique)
    async with fabrique() as db:
        doc = Document(chemin="/documents/deja/la.pdf", nom="la.pdf", extension="pdf", hash_sha256="b" * 64)
        db.add(doc)
        await db.flush()
        piece = await db.get(MailPiece, p0)
        piece.statut, piece.chemin, piece.document_id = "range", doc.chemin, doc.id
        a = MailAction(compte_id=cid, mail_id=ids[0], action="ranger_piece", cible=str(p0), etat="faite", mode="actif",
                       objet_lie={"deja": True, "document_id": str(doc.id), "chemin": doc.chemin})
        db.add(a)
        await db.commit()
        await execution.annuler(db, a)
        await db.commit()
        assert (await db.get(Document, doc.id)) is not None and (await db.get(MailPiece, p0)).statut == "a_ranger"
        assert (await db.execute(select(ReorgMove))).scalars().all() == [], "rien n'a bougé : rien à journaliser"


@pytest.mark.asyncio
async def test_annuler_en_cours_refuse_et_prevue_vaut_ne_rien_faire():
    en_cours = SimpleNamespace(etat="en_cours", action="ranger_piece")
    with pytest.raises(execution.ErreurAnnulation):
        await execution.annuler(None, en_cours)
    prevue = SimpleNamespace(etat="prevue", action="creer_tache", mail_id=None)
    await execution.annuler(None, prevue, par="moi")
    assert prevue.etat == "annulee" and prevue.decide_par == "moi"


@pytest.mark.asyncio
async def test_route_annuler_seulement_ses_suites(client, db_session):  # noqa: F811 — fixture importée
    app, http = client
    _en_tant_que(app, CAMILLE)
    c = await _boite(db_session, CAMILLE)
    m = MailMessage(compte_id=c.id, dossier="INBOX", uidvalidity=1, uid=1, objet="Nouveautés", expediteur="b@x.test",
                    categorie="lettres_info", categorie_par="regle", statut_propose="traite", indesirable=False)
    db_session.add(m)
    await db_session.flush()
    a = MailAction(compte_id=c.id, mail_id=m.id, action="marquer_traite", raison="Lettre d'info", confiance=1.0,
                   etat="faite", mode="actif", categorie="lettres_info", objet_lie={"avant": None})
    db_session.add(a)
    await db_session.flush()
    r = await http.post(f"/api/mail/actions/{a.id}/annuler")
    assert r.status_code == 200 and r.json()["etat"] == "annulee" and r.json()["annulee_le"]
    await db_session.refresh(m)
    assert m.statut_propose is None
    assert (await http.post(f"/api/mail/actions/{a.id}/annuler")).status_code == 409
    assert (await http.post(f"/api/mail/actions/{uuid.uuid4()}/annuler")).status_code == 404
    _en_tant_que(app, DOMINIQUE)
    assert (await http.post(f"/api/mail/actions/{a.id}/annuler")).status_code == 404, "la suite d'un autre : inconnue"
    # La liste montre l'état et la date d'annulation.
    _en_tant_que(app, CAMILLE)
    (ligne,) = (await http.get("/api/mail/messages")).json()["messages"]
    assert [(s["etat"], bool(s["annulee_le"])) for s in ligne["suite"]] == [("annulee", True)]
