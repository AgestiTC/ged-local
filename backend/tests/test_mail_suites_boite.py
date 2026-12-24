"""
Tests — écrire dans la boîte, étape 5 (plan mails-ecrire-boite) : les suites AUTOMATIQUES qui écrivent.

- deux interrupteurs à part : éteints, aucune suite d'écriture n'existe ; allumés, le mode suit celui du mail ;
- `archiver_ged` (B7) : à côté des pièces rangées, sinon sous la racine dans un dossier déjà utilisé à la main, sinon
  à décider ; job `mail_archiver` avec `action_id` → verdict sur la ligne ; Annuler = quarantaine ;
- `classer_dossier` (B3) : seulement vers le dernier dossier où la personne a classé cette catégorie à la main ;
- `supprimer` (B2) : indésirable confirmé > 7 j, lettre d'info traitée > 90 j, archivé et traité > 90 j ; jamais une
  facture non archivée ; une pièce jointe pas rangée → à décider ; l'IA seule ne suffit jamais ;
- à blanc rien ne bouge ; en actif le serveur est écrit, un aller-retour par dossier ; le classement attend l'archivage ;
- purge de la corbeille à N jours (mode actif, interrupteur, boîte ouverte, cache) ; réglages validés ; résumé.
"""
# ruff: noqa: F811
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from models.job import Job
from models.mail import MailAction, MailArchive, MailMessage, MailPiece
from routers import system
from services.job_worker import JobContext
from services.mail import archive, corbeille, deplacement, execution, resume, suites_boite, traitement
from tests.test_mail_corbeille import MAINTENANT, ServeurCorbeille
from tests.test_mail_deplacement import ServeurEcriture, _jeu, _serveur
from tests.test_mail_releve import CAMILLE, _boite
from tests.test_mail_traitement import _reglages

RACINE = "smb://nas/Documents"
R_BLANC = {"mode": "a_blanc", "seuil": 0.8, "categories": ("factures", "lettres_info")}
R_ACTIF = {"mode": "actif", "seuil": 0.8, "categories": ("factures", "lettres_info")}
RB_ETEINT = {"ecrire_boite": False, "archiver": False, "classer_categories": ("factures",),
             "archiver_categories": ("factures",), "corbeille_jours": 30}
RB_BOITE = {**RB_ETEINT, "ecrire_boite": True}
RB_ARCHIVER = {**RB_ETEINT, "archiver": True}
RB_TOUT = {**RB_BOITE, "archiver": True}


def _m(**k):
    base = dict(id=object(), dossier="INBOX", statut=None, date=MAINTENANT - timedelta(days=100), indesirable=False,
                indesirable_par=None, categorie="lettres_info", objet="x")
    base.update(k)
    return SimpleNamespace(**base)


# ─── Purs ─────────────────────────────────────────────────────────────────────────────────────────

def test_lire_bool_jours_et_mode_des_interrupteurs():
    assert suites_boite.lire_bool("1") and suites_boite.lire_bool(" oui ") and not suites_boite.lire_bool("0")
    assert not suites_boite.lire_bool(None)
    assert suites_boite.lire_jours("15") == 15 and suites_boite.lire_jours("") == 30 and suites_boite.lire_jours("abc") == 30
    assert suites_boite.lire_jours("-3") == 0 and suites_boite.lire_jours("99999") == suites_boite.CORBEILLE_JOURS_MAX
    assert suites_boite.mode_de("archiver_ged", "actif", RB_BOITE) == "a_blanc", "interrupteur archiver éteint"
    assert suites_boite.mode_de("archiver_ged", "actif", RB_TOUT) == "actif"
    assert suites_boite.mode_de("classer_dossier", "actif", RB_ETEINT) == "a_blanc"
    assert suites_boite.mode_de("supprimer", "actif", RB_BOITE) == "actif"
    assert suites_boite.mode_de("marquer_traite", "actif", RB_ETEINT) == "actif", "les autres suites n'en dépendent pas"
    assert suites_boite.mode_de("supprimer", "a_blanc", RB_BOITE) == "a_blanc", "jamais plus que le mode du mail"


def test_motif_suppression_b2():
    f = suites_boite.motif_suppression
    assert f(_m(), "traite", False, MAINTENANT) == suites_boite.RAISON_LETTRE
    assert f(_m(date=MAINTENANT - timedelta(days=60)), "traite", False, MAINTENANT) is None, "pas encore 90 jours"
    assert f(_m(), None, False, MAINTENANT) is None, "pas traitée"
    assert f(_m(categorie="factures"), "traite", False, MAINTENANT) is None, "une facture non archivée reste"
    assert f(_m(categorie="factures"), "traite", True, MAINTENANT) == suites_boite.RAISON_ARCHIVE
    assert f(_m(dossier="Factures"), "traite", False, MAINTENANT) is None, "seulement depuis la réception ou le Spam"
    assert f(_m(statut="traite"), "traite", False, MAINTENANT) is None, "statut posé à la main : jamais"
    assert f(_m(date=None), "traite", False, MAINTENANT) is None
    ind = dict(indesirable=True, indesirable_par="utilisateur", categorie=None, date=MAINTENANT - timedelta(days=8))
    assert f(_m(**ind), None, False, MAINTENANT) == suites_boite.RAISON_INDESIRABLE
    assert f(_m(**{**ind, "dossier": "Spam"}), None, False, MAINTENANT) == suites_boite.RAISON_INDESIRABLE
    assert f(_m(**{**ind, "date": MAINTENANT - timedelta(days=6)}), None, False, MAINTENANT) is None
    assert f(_m(**{**ind, "indesirable_par": "ia"}), None, False, MAINTENANT) is None, "l'IA seule ne suffit jamais"
    assert f(_m(**{**ind, "indesirable_par": "regle"}), None, False, MAINTENANT) == suites_boite.RAISON_INDESIRABLE
    assert f(_m(indesirable=True, indesirable_par="douteux"), "traite", False, MAINTENANT) is None


def test_dossier_archive_b7_et_piece_bloquante():
    m = _m(categorie="factures", date=MAINTENANT)
    pj = SimpleNamespace(statut="range", chemin=f"{RACINE}/Factures/2026/f.pdf", range_le=MAINTENANT, nom="f.pdf")
    vieille = SimpleNamespace(statut="range", chemin="smb://nas/Autre/v.pdf", range_le=MAINTENANT - timedelta(days=1), nom="v.pdf")
    assert suites_boite.dossier_archive(m, [vieille, pj], "", set()) == (f"{RACINE}/Factures/2026", suites_boite.RAISON_ARCHIVER_PIECES)
    assert suites_boite.dossier_archive(m, [], "", set()) == (None, suites_boite.MOTIF_SANS_RACINE)
    d = archive.dossier_sous_racine(RACINE, "factures", MAINTENANT)
    dossier, motif = suites_boite.dossier_archive(m, [], RACINE, set())
    assert dossier is None and "jamais servi" in motif, "sous la racine mais jamais utilisé : à décider"
    assert suites_boite.dossier_archive(m, [], RACINE, {d}) == (d, suites_boite.RAISON_ARCHIVER_DOSSIER)
    assert suites_boite.dossier_archive(m, [], RACINE, set(), force=True) == (d, suites_boite.RAISON_ARCHIVER_DOSSIER)
    a = SimpleNamespace(statut="a_proposer", nom="devis.pdf", chemin=None, range_le=None)
    assert suites_boite.piece_bloquante([pj, a], False) == "devis.pdf" and suites_boite.piece_bloquante([pj, a], True) is None
    assert suites_boite.piece_bloquante([pj], False) is None


def test_valider_les_reglages_d_ecriture():
    ok = {"mail_auto_ecrire_boite": "1", "mail_auto_archiver": "0", "mail_auto_classer_categories": "factures,banque",
          "mail_auto_archiver_categories": "", "mail_auto_corbeille_jours": " 45 "}
    system._valider_mail_auto(ok)
    assert ok["mail_auto_corbeille_jours"] == "45"
    for mauvais in ({"mail_auto_ecrire_boite": "oui"}, {"mail_auto_archiver": "2"}, {"mail_auto_classer_categories": "pub"},
                    {"mail_auto_archiver_categories": "factures,xyz"}, {"mail_auto_corbeille_jours": "-1"},
                    {"mail_auto_corbeille_jours": "abc"}, {"mail_auto_corbeille_jours": "4000"}):
        with pytest.raises(HTTPException) as e:
            system._valider_mail_auto(dict(mauvais))
        assert e.value.status_code == 422, mauvais


def test_composer_compte_les_gestes_sur_la_boite():
    titre, contenu = resume.composer(10, 8, 1)
    assert "Et sur la boîte" not in contenu
    titre2, contenu2 = resume.composer(10, 8, 1, {"archives": 2, "classes": 1, "corbeille": 0, "purges": 3})
    assert titre2 == titre, "le titre ne change pas"
    ligne = contenu2.splitlines()[2]
    assert ligne.startswith("- Et sur la boîte : **2 archivés dans la GED**, **1 classé dans un dossier du serveur**, "
                            "**3 supprimés définitivement de la corbeille**"), ligne
    assert "mis à la corbeille" not in ligne, "un compteur nul n'apparaît pas"


# ─── En base ──────────────────────────────────────────────────────────────────────────────────────

async def _classement_manuel(db, c, m, cible, *, quand, categorie="factures"):
    a = MailAction(compte_id=c.id, mail_id=m.id, action=deplacement.ACTION, cible=cible, etat="faite",
                   mode=deplacement.MODE_MANUEL, categorie=categorie, faite_le=quand, raison=deplacement.RAISON)
    db.add(a)
    await db.flush()
    return a


@pytest.mark.asyncio
async def test_dossiers_appris_b3(db_session):
    c = await _boite(db_session, CAMILLE)
    mails, f, _arbre = await _jeu(db_session, c)
    assert await suites_boite.dossiers_appris(db_session, c) == {}
    await _classement_manuel(db_session, c, f, "Factures/2026", quand=MAINTENANT - timedelta(days=2))
    await _classement_manuel(db_session, c, mails[2], "Factures", quand=MAINTENANT - timedelta(days=1))
    assert await suites_boite.dossiers_appris(db_session, c) == {"factures": "Factures"}, "le dernier classement à la main"
    await _classement_manuel(db_session, c, mails[1], "Corbeille", quand=MAINTENANT, categorie="lettres_info")
    await _classement_manuel(db_session, c, mails[0], "Disparu", quand=MAINTENANT, categorie="banque")
    db_session.add(MailAction(compte_id=c.id, mail_id=f.id, action=deplacement.ACTION, cible="Factures", etat="faite",
                              mode="actif", categorie="sante", faite_le=MAINTENANT))
    await db_session.flush()
    assert await suites_boite.dossiers_appris(db_session, c) == {"factures": "Factures"}, \
        "ni la corbeille, ni un dossier disparu, ni un geste de l'automate"


@pytest.mark.asyncio
async def test_a_blanc_les_suites_sont_ecrites_mais_rien_ne_bouge(db_session):
    c = await _boite(db_session, CAMILLE)
    mails, f, _arbre = await _jeu(db_session, c)
    await _classement_manuel(db_session, c, f, "Factures", quand=MAINTENANT)
    actions: list = []
    assert await suites_boite.ecrire(db_session, c, mails, [], actions, R_BLANC, RB_ETEINT) == \
        {"ecrites": 0, "a_decider": 0, "mails": [], "pieces": []}, "interrupteurs éteints : ces suites n'existent pas"
    bilan = await suites_boite.ecrire(db_session, c, mails, [], actions, R_BLANC, RB_BOITE, maintenant=MAINTENANT)
    assert (bilan["ecrites"], bilan["a_decider"]) == (3, 0)
    assert {(a.action, a.cible, a.etat, a.mode) for a in actions} == {("classer_dossier", "Factures", "prevue", "a_blanc")}
    assert all(a.raison == suites_boite.RAISON_CLASSER for a in actions)
    bilan = await suites_boite.ecrire(db_session, c, mails, [], actions, R_BLANC, RB_BOITE, maintenant=MAINTENANT)
    assert bilan["ecrites"] == 0 and len(actions) == 3, "rejouable"
    s = ServeurEcriture()
    p1, p2 = _serveur(s)
    with p1, p2:
        fait = await suites_boite.executer_lot(db_session, c, actions, {m.id: m for m in mails}, {})
    assert fait == {"executees": 0, "a_decider": 0, "reportees": 0} and s.commandes == [] and s.uids["INBOX"] == [1, 2, 3]


@pytest.mark.asyncio
async def test_actif_classe_vers_le_dossier_appris_et_met_a_la_corbeille(db_session):
    c = await _boite(db_session, CAMILLE)
    c.traitement_auto = True
    mails, f, _arbre = await _jeu(db_session, c)
    facture, devis, lettre = mails
    await _classement_manuel(db_session, c, f, "Factures", quand=MAINTENANT)
    # La lettre d'info : traitée (proposé) depuis 100 jours ; le devis : facture traitée depuis 100 jours, pas archivée.
    lettre.categorie, lettre.statut_propose, lettre.date = "lettres_info", "traite", MAINTENANT - timedelta(days=100)
    devis.statut_propose, devis.date = "traite", MAINTENANT - timedelta(days=100)
    # Hors du lot : un indésirable confirmé de 8 jours, un de 3 jours, un signalé par l'IA seule.
    vieux = MailMessage(compte_id=c.id, dossier="INBOX", uidvalidity=1, uid=4, objet="Gagnez", indesirable=True,
                        indesirable_par="utilisateur", date=MAINTENANT - timedelta(days=8))
    recent = MailMessage(compte_id=c.id, dossier="Spam", uidvalidity=1, uid=7, objet="Promo", indesirable=True,
                         indesirable_par="regle", date=MAINTENANT - timedelta(days=3))
    ia = MailMessage(compte_id=c.id, dossier="INBOX", uidvalidity=1, uid=5, objet="Douteux", indesirable=True,
                     indesirable_par="ia", date=MAINTENANT - timedelta(days=30))
    db_session.add_all([vieux, recent, ia])
    await db_session.flush()
    actions: list = []
    bilan = await suites_boite.ecrire(db_session, c, mails, [], actions, R_ACTIF, RB_BOITE, maintenant=MAINTENANT)
    assert (bilan["ecrites"], bilan["a_decider"]) == (4, 0) and [m.id for m in bilan["mails"]] == [vieux.id]
    par = {(a.mail_id, a.action): a for a in actions}
    assert set(par) == {(facture.id, "classer_dossier"), (devis.id, "classer_dossier"), (lettre.id, "supprimer"),
                        (vieux.id, "supprimer")}, "la facture traitée mais pas archivée reste"
    assert {a.mode for a in actions} == {"actif"} and {a.etat for a in actions} == {"prevue"}
    assert par[(lettre.id, "supprimer")].raison == suites_boite.RAISON_LETTRE
    assert par[(vieux.id, "supprimer")].raison == suites_boite.RAISON_INDESIRABLE
    assert par[(vieux.id, "supprimer")].cible == "Corbeille"

    s = ServeurEcriture(uids={"INBOX": [1, 2, 3, 4, 5], "Spam": [7], "Factures": [11, 12], "Factures/2026": [21], "Corbeille": []})
    p1, p2 = _serveur(s)
    with p1, p2:
        fait = await suites_boite.executer_lot(db_session, c, actions, {m.id: m for m in [*mails, vieux]}, {})
    assert fait == {"executees": 4, "a_decider": 0, "reportees": 0}
    assert s.uids["INBOX"] == [5] and len(s.uids["Factures"]) == 4 and len(s.uids["Corbeille"]) == 2
    assert len([x for x in s.commandes if x[0] == "UID MOVE"]) == 2, "un aller-retour serveur par dossier cible"
    assert {a.etat for a in actions} == {"faite"} and {a.mode for a in actions} == {"actif"}
    assert par[(facture.id, "classer_dossier")].raison == suites_boite.RAISON_CLASSER, "la raison de l'automate est gardée"
    assert (facture.dossier, devis.dossier, lettre.dossier, vieux.dossier) == ("Factures", "Factures", "Corbeille", "Corbeille")
    assert (recent.dossier, ia.dossier) == ("Spam", "INBOX")
    # Rejoué : rien de plus à écrire, rien à refaire.
    bilan = await suites_boite.ecrire(db_session, c, mails, [], actions, R_ACTIF, RB_BOITE, maintenant=MAINTENANT)
    assert bilan["ecrites"] == 0 and bilan["mails"] == []
    with p1, p2:
        assert (await suites_boite.executer_lot(db_session, c, actions, {m.id: m for m in [*mails, vieux]}, {}))["executees"] == 0
    # Annuler le classement de la facture : elle revient dans la réception, sur le serveur.
    with p1, p2:
        await execution.annuler(db_session, par[(facture.id, "classer_dossier")], par=CAMILLE.id)
    assert facture.dossier == "INBOX" and len(s.uids["INBOX"]) == 2 and par[(facture.id, "classer_dossier")].etat == "annulee"


@pytest.mark.asyncio
async def test_a_decider_sans_dossier_appris_ou_piece_pas_rangee_puis_faire_quand_meme(db_session):
    c = await _boite(db_session, CAMILLE)
    c.traitement_auto = True
    mails, _f, _arbre = await _jeu(db_session, c)
    facture, _devis, lettre = mails
    lettre.categorie, lettre.statut_propose, lettre.date = "lettres_info", "traite", MAINTENANT - timedelta(days=100)
    db_session.add(MailPiece(compte_id=c.id, mail_id=lettre.id, partie="2", nom="catalogue.pdf", statut="a_proposer"))
    await db_session.flush()
    pj = (await db_session.execute(select(MailPiece))).scalars().all()
    actions: list = []
    bilan = await suites_boite.ecrire(db_session, c, [facture, lettre], pj, actions, R_ACTIF, RB_BOITE, maintenant=MAINTENANT)
    assert (bilan["ecrites"], bilan["a_decider"]) == (2, 2)
    par = {a.action: a for a in actions}
    assert (par["classer_dossier"].etat, par["classer_dossier"].cible, par["classer_dossier"].raison) == \
        ("a_decider", "", suites_boite.MOTIF_SANS_DOSSIER)
    assert par["supprimer"].etat == "a_decider" and par["supprimer"].cible == "Corbeille" and "catalogue.pdf" in par["supprimer"].raison
    s = ServeurEcriture()
    p1, p2 = _serveur(s)
    with p1, p2:
        fait = await suites_boite.executer_lot(db_session, c, actions, {m.id: m for m in mails}, {str(p.id): p for p in pj})
    assert fait["executees"] == 0 and s.commandes == []
    # « Faire quand même » : le clic vaut validation — la corbeille, oui ; le classement sans dossier appris, non.
    with p1, p2:
        assert await execution.forcer(db_session, par["supprimer"], c, par=CAMILLE.id) is True
        with pytest.raises(execution.ErreurAnnulation, match="à la main"):
            await execution.forcer(db_session, par["classer_dossier"], c, par=CAMILLE.id)
    assert par["supprimer"].etat == "faite" and par["supprimer"].objet_lie["force"] is True
    assert lettre.dossier == "Corbeille" and s.uids["Corbeille"] == [100]


@pytest.mark.asyncio
async def test_archiver_ged_b7_job_verdict_annulation_et_faire_quand_meme(db_session):
    c = await _boite(db_session, CAMILLE)
    c.traitement_auto = True
    mails, _f, _arbre = await _jeu(db_session, c)
    facture, devis, _lettre = mails
    db_session.add(MailPiece(compte_id=c.id, mail_id=facture.id, partie="2", nom="f.pdf", statut="range",
                             chemin=f"{RACINE}/Factures/2026/f.pdf", range_le=MAINTENANT))
    await db_session.flush()
    pj = (await db_session.execute(select(MailPiece))).scalars().all()
    actions: list = []
    with patch.object(archive, "racine_reglee", return_value=RACINE):
        bilan = await suites_boite.ecrire(db_session, c, [facture, devis], pj, actions, R_ACTIF, RB_ARCHIVER, maintenant=MAINTENANT)
    assert (bilan["ecrites"], bilan["a_decider"]) == (2, 1)
    arch = {a.mail_id: a for a in actions}
    assert {a.action for a in actions} == {"archiver_ged"} and {a.mode for a in actions} == {"actif"}
    assert arch[facture.id].etat == "prevue" and arch[facture.id].raison == suites_boite.RAISON_ARCHIVER_PIECES
    assert arch[devis.id].etat == "a_decider" and "jamais servi" in arch[devis.id].raison

    with patch.object(archive, "racine_reglee", return_value=RACINE):
        fait = await suites_boite.executer_lot(db_session, c, actions, {m.id: m for m in mails}, {str(p.id): p for p in pj})
    assert fait == {"executees": 1, "a_decider": 0, "reportees": 0}
    a = arch[facture.id]
    archives = (await db_session.execute(select(MailArchive))).scalars().all()
    jobs = (await db_session.execute(select(Job).where(Job.type == archive.TYPE_JOB))).scalars().all()
    assert len(archives) == 1 and len(jobs) == 1
    assert a.etat == "en_cours" and a.objet_lie["dossier"] == f"{RACINE}/Factures/2026" == archives[0].dossier
    assert archives[0].statut == "en_cours" and a.objet_lie["archive_id"] == str(archives[0].id)
    assert jobs[0].parametres["archive_id"] == str(archives[0].id) and jobs[0].parametres["action_id"] == str(a.id)
    await db_session.commit()

    class Session:
        async def __aenter__(self):
            return db_session

        async def __aexit__(self, *_):
            return False

    async def ok(db, archive_, compte, mail, **k):
        archive_.statut, archive_.chemin = "archive", f"{archive_.dossier}/x.eml"
        return {"document_id": None, "chemin": archive_.chemin, "deja": False}

    ctx = JobContext(job_id=str(jobs[0].id), type=archive.TYPE_JOB, parametres=dict(jobs[0].parametres), document_id=None)
    with patch.object(archive, "AsyncSessionLocal", Session), patch.object(archive, "archiver", ok), \
            patch.object(JobContext, "report", AsyncMock()):
        await archive.handler_mail_archiver(ctx)
    assert a.etat == "faite" and a.objet_lie["chemin"].endswith("/x.eml"), "le verdict du job est sur la ligne"
    # Rejoué : la facture est archivée, rien de nouveau.
    with patch.object(archive, "racine_reglee", return_value=RACINE):
        assert (await suites_boite.ecrire(db_session, c, [facture, devis], pj, actions, R_ACTIF, RB_ARCHIVER))["ecrites"] == 0
    # Annuler : le .eml part en quarantaine, la fiche est retirée (même geste qu'à la main).
    with patch.object(archive, "annuler", AsyncMock()) as ann:
        await execution.annuler(db_session, a, par=CAMILLE.id)
    assert ann.await_count == 1 and ann.await_args.args[1].id == archives[0].id and a.etat == "annulee"
    # « Faire quand même » sur le devis : le dossier sous la racine n'a plus besoin d'avoir déjà servi.
    d = arch[devis.id]
    with patch.object(archive, "racine_reglee", return_value=RACINE):
        assert await execution.forcer(db_session, d, c, par=CAMILLE.id) is True
    assert d.etat == "en_cours" and d.objet_lie["dossier"] == archive.dossier_sous_racine(RACINE, "factures", devis.date)
    assert len((await db_session.execute(select(Job).where(Job.type == archive.TYPE_JOB))).scalars().all()) == 2
    # Le job échoue : la ligne attend une décision, avec le motif.
    ctx2 = JobContext(job_id="j2", type=archive.TYPE_JOB, parametres={"archive_id": d.objet_lie["archive_id"], "action_id": str(d.id)},
                      document_id=None)

    async def plante(db, archive_, compte, mail, **k):
        raise archive.ErreurArchive("Le dossier n'est pas accessible.")

    await db_session.commit()
    with patch.object(archive, "AsyncSessionLocal", Session), patch.object(archive, "archiver", plante), \
            patch.object(JobContext, "report", AsyncMock()):
        await archive.handler_mail_archiver(ctx2)
    assert d.etat == "a_decider" and "archivage en échec : Le dossier n'est pas accessible." in d.raison


@pytest.mark.asyncio
async def test_le_classement_attend_que_l_archivage_soit_fait(db_session):
    c = await _boite(db_session, CAMILLE)
    c.traitement_auto = True
    mails, f, _arbre = await _jeu(db_session, c)
    facture = mails[0]
    await _classement_manuel(db_session, c, f, "Factures", quand=MAINTENANT)
    db_session.add(MailPiece(compte_id=c.id, mail_id=facture.id, partie="2", nom="f.pdf", statut="range",
                             chemin=f"{RACINE}/Factures/2026/f.pdf", range_le=MAINTENANT))
    await db_session.flush()
    pj = (await db_session.execute(select(MailPiece))).scalars().all()
    actions: list = []
    s = ServeurEcriture()
    p1, p2 = _serveur(s)
    with patch.object(archive, "racine_reglee", return_value=RACINE):
        bilan = await suites_boite.ecrire(db_session, c, [facture], pj, actions, R_ACTIF, RB_TOUT, maintenant=MAINTENANT)
        assert bilan["ecrites"] == 2
        with p1, p2:
            fait = await suites_boite.executer_lot(db_session, c, actions, {facture.id: facture}, {str(p.id): p for p in pj})
    assert fait == {"executees": 1, "a_decider": 0, "reportees": 1} and s.commandes == [], "le classement attend l'archivage"
    par = {a.action: a for a in actions}
    assert par["archiver_ged"].etat == "en_cours" and par["classer_dossier"].etat == "prevue"
    await execution.noter_resultat(db_session, str(par["archiver_ged"].id), resultat={"document_id": None, "chemin": "x", "deja": False})
    assert par["archiver_ged"].etat == "faite"
    with p1, p2:
        fait = await suites_boite.executer_lot(db_session, c, actions, {facture.id: facture}, {str(p.id): p for p in pj})
    assert fait["executees"] == 1 and par["classer_dossier"].etat == "faite" and facture.dossier == "Factures"


@pytest.mark.asyncio
async def test_purge_de_la_corbeille_a_n_jours(db_session):
    c = await _boite(db_session, CAMILLE)
    c.traitement_auto = True
    await _jeu(db_session, c)
    vieux = MAINTENANT - timedelta(days=45)
    db_session.add(MailMessage(compte_id=c.id, dossier="Corbeille", uidvalidity=1, uid=5, objet="Vieille pub", date=vieux))
    db_session.add(MailMessage(compte_id=c.id, dossier="Corbeille", uidvalidity=1, uid=6, objet="Pub d'hier",
                               date=MAINTENANT - timedelta(days=1)))
    await db_session.flush()
    s = ServeurCorbeille(uids={"INBOX": [1, 2, 3], "Corbeille": [5, 6]}, dates={5: vieux})
    p1, p2 = _serveur(s)
    with p1, p2, patch.object(corbeille, "_maintenant", return_value=MAINTENANT):
        assert await suites_boite.purger_corbeille(db_session, c, R_BLANC, RB_BOITE, maintenant=MAINTENANT) is None, "à blanc : jamais"
        assert await suites_boite.purger_corbeille(db_session, c, R_ACTIF, RB_ETEINT, maintenant=MAINTENANT) is None, "éteint"
        assert await suites_boite.purger_corbeille(db_session, c, R_ACTIF, {**RB_BOITE, "corbeille_jours": 0},
                                                   maintenant=MAINTENANT) is None, "0 = jamais"
        assert await suites_boite.purger_corbeille(db_session, c, R_ACTIF, {**RB_BOITE, "corbeille_jours": 60},
                                                   maintenant=MAINTENANT) is None, "rien d'assez vieux dans le cache"
        c.traitement_auto = False
        assert await suites_boite.purger_corbeille(db_session, c, R_ACTIF, RB_BOITE, maintenant=MAINTENANT) is None, "boîte fermée"
        c.traitement_auto = True
        assert s.commandes == [], "sans raison d'y aller, pas d'aller-retour serveur"
        bilan = await suites_boite.purger_corbeille(db_session, c, R_ACTIF, RB_BOITE, maintenant=MAINTENANT)
    assert bilan == {"supprimes": 1, "gardes": 0} and s.uids["Corbeille"] == [6]
    assert [t["objet"] for t in await corbeille.traces(db_session, [c.id])] == ["Vieille pub"]
    trace = (await db_session.execute(select(MailAction).where(MailAction.action == corbeille.ACTION_DEFINITIF))).scalar_one()
    assert trace.mode == "actif" and trace.raison == suites_boite.RAISON_PURGE and trace.decide_par is None


@pytest.mark.asyncio
async def test_calculer_enchaine_ecrire_executer_et_resume(test_engine):
    """La passe de `traitement.calculer` : les suites d'écriture sont écrites, faites, comptées dans le résumé."""
    fabrique = async_sessionmaker(test_engine, expire_on_commit=False)
    s = ServeurEcriture()
    async with fabrique() as db:
        c = await _boite(db, CAMILLE)
        c.traitement_auto = True
        mails, f, _arbre = await _jeu(db, c)
        await _classement_manuel(db, c, f, "Factures", quand=MAINTENANT)
        await db.commit()
        cid, ids = c.id, [m.id for m in mails]
    p1, p2 = _serveur(s)
    with patch.object(traitement, "AsyncSessionLocal", fabrique), _reglages("actif", ("factures",)), \
            patch.object(suites_boite, "reglages", return_value=RB_BOITE), p1, p2:
        bilan = await traitement.calculer(cid)
    assert bilan["ecrites"] >= 3 and bilan["executees"] >= 3 and bilan["reportees"] == 0 and bilan["purge"] is None
    assert s.uids["INBOX"] == [] and len(s.uids["Factures"]) == 5
    async with fabrique() as db:
        rows = (await db.execute(select(MailAction).where(MailAction.action == "classer_dossier", MailAction.mode == "actif"))).scalars().all()
        assert len(rows) == 3 and {a.etat for a in rows} == {"faite"}
        dossiers = (await db.execute(select(MailMessage.dossier).where(MailMessage.id.in_(ids)))).scalars().all()
        assert set(dossiers) == {"Factures"}
        n = await resume.compter(db, CAMILLE.id, MAINTENANT - timedelta(days=1), datetime.now(tz=timezone.utc) + timedelta(minutes=1))
        assert n["ecrits"]["classes"] == 3 and n["ecrits"]["archives"] == 0
    # Interrupteurs éteints : la passe n'écrit ni ne fait rien de plus.
    with patch.object(traitement, "AsyncSessionLocal", fabrique), _reglages("actif", ("factures",)), \
            patch.object(suites_boite, "reglages", return_value=RB_ETEINT), p1, p2:
        bilan = await traitement.calculer(cid)
    assert bilan["ecrites"] == 0 and bilan["executees"] == 0
