"""
Banc de BOUT EN BOUT — traitement automatique des mails, étape 6 (plan mails-traitement-automatique, § 6).

Une seule boîte fictive, cinq mails, l'IA locale simulée, un serveur CalDAV simulé : on déroule la chaîne telle que la
prod la vit, dans l'ordre des étapes du plan.

  1. à blanc    : les suites sont écrites et montrées, RIEN n'est fait (A1) ;
  2. actif      : « traité » posé, la pièce de l'expéditeur validé part au rangement, les tâches / rendez-vous /
                  brouillon partent en jobs ; la pièce d'un inconnu reste « à décider » (A2) ;
  3. les jobs   : tâche et rendez-vous créés sur le serveur, marqués « proposé » ; brouillon gardé dans Matothèque (A3) ;
  4. le résumé  : UN résumé du jour, qui compte reçus / traités seuls / à décider ;
  5. décisions  : « Faire quand même » sur la pièce de l'inconnu (le clic vaut validation) ; « Ne rien faire » ;
                  Annuler / Refuser / Oublier remettent tout en place ;
  6. rejouer    : une passe de plus n'écrit ni ne refait rien — le refus est gardé.

Chaque étape a déjà ses tests unitaires ; celui-ci vérifie qu'elles s'EMBOÎTENT.
"""
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from models.agenda import AgendaEvenement, AgendaSource
from models.auth import Utilisateur
from models.job import Job
from models.mail import MailAction, MailCompte, MailLien, MailMessage, MailPiece
from models.notification import Notification
from models.scan import ScanProfil
from models.taches import Tache, TacheListe
from services.job_worker import JobContext, _HANDLERS
from services.mail import brouillons, depuis_mail, execution, objets, pieces, reponse, resume, traitement
from tests.test_mail_releve import CAMILLE
from tests.test_mail_traitement import _reglages
from tests.test_taches import AGENDA, LISTE, _compte, faux  # noqa: F401 — fixture

DOSSIER = "/documents/Factures/EDF"
TOUTES = ("factures", "lettres_info", "rendez_vous", "famille")
RECU = datetime(2026, 12, 2, 8, 0, tzinfo=timezone.utc)
# Le même original sert à tous les mails relus : le texte porte les deux dates que l'IA simulée « lit ».
ORIGINAL = (b"From: Creche Les Lutins <direction@lutins.test>\r\nTo: camille@exemple.test\r\nSubject: Reunion de rentree\r\n"
            b"Date: Wed, 2 Dec 2026 09:00:00 +0100\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n"
            b"Reunion des parents le mardi 8 decembre a 18h30, salle des fetes.\r\n"
            b"La facture est a regler avant le mardi 15 decembre.\r\n")
REPONSES_IA = {
    "mail.rdv": '{"titre": "Réunion des parents", "date": "2026-12-08", "heure": "18:30", "lieu": "Salle des fêtes"}',
    "mail.tache": '{"titre": "Payer la facture EDF", "echeance": "2026-12-15", "priorite": 0}',
}
TEXTE_BROUILLON = "Bonjour,\n\nMerci : nous serons présents mardi à 18h30.\n\nBonne journée,"


async def _ia_objets(cle, prompt, _modele):
    assert "18h30" in prompt, "le mail relu est bien montré à l'IA"
    return REPONSES_IA[cle]


async def _ia_reponse(prompt, _modele):
    assert "Camille" in prompt, "l'IA écrit au nom de la personne"
    return TEXTE_BROUILLON + "\nCamille"   # la signature est retirée par `nettoyer_redaction`, comme dans « Répondre »


async def _original(_db, _c, _m):
    return ORIGINAL


def _simulations(fabrique):
    """Tout ce qui sortirait de la base : sessions, IA locale, original du mail, modèle choisi, rangement, worker."""
    return [patch.object(traitement, "AsyncSessionLocal", fabrique), patch.object(objets, "AsyncSessionLocal", fabrique),
            patch.object(brouillons, "AsyncSessionLocal", fabrique), patch.object(pieces, "AsyncSessionLocal", fabrique),
            patch.object(depuis_mail, "_appel_ollama", _ia_objets), patch.object(reponse, "_appel_ollama", _ia_reponse),
            patch("services.mail.originaux.lire_original", _original),
            patch("services.runtime_config.model_for", return_value="llama3.1:latest"),
            patch.object(JobContext, "report", AsyncMock())]


async def _jeu(fabrique):
    """Camille (qui a un nom), sa boîte ouverte, son agenda en écriture et sa liste par défaut ; un profil de
    rangement ; cinq mails : facture EDF (expéditeur déjà validé) avec PJ, lettre d'info, rendez-vous de la crèche,
    mail de famille « à répondre », facture d'un inconnu avec PJ."""
    async with fabrique() as db:
        db.add(Utilisateur(id=CAMILLE.id, emetteur="test", sub="camille-fictive", identifiant="camille", nom="Camille",
                           role="utilisateur"))
        dav = await _compte(db, CAMILLE)
        db.add(AgendaSource(utilisateur_id=CAMILLE.id, type="caldav", libelle="Perso", ecriture=True, dav_compte_id=dav.id, url=AGENDA))
        db.add(TacheListe(utilisateur_id=CAMILLE.id, dav_compte_id=dav.id, url=LISTE, libelle="Maison", defaut=True))
        boite = MailCompte(utilisateur_id=CAMILLE.id, fournisseur="imap", libelle="Perso", adresse="camille@exemple.test",
                           imap_hote="imap.exemple.test", identifiant="camille@exemple.test", traitement_auto=True)
        profil = ScanProfil(nom="Factures", destination=DOSSIER, classement="ia_confirme", actif=True)
        db.add_all([boite, profil])
        await db.flush()
        prop = {"profil_id": str(profil.id), "destination": DOSSIER, "confiance": 0.95, "nom": "2026-12_edf.pdf"}
        specs = [("Votre facture EDF", "compta@edf.test", "EDF", "factures", "a_traiter"),
                 ("Les nouveautés", "news@x.test", None, "lettres_info", None),
                 ("Réunion de rentrée", "direction@lutins.test", "Crèche Les Lutins", "rendez_vous", "a_traiter"),
                 ("Dimanche chez nous ?", "soeur@famille.test", "Ma sœur", "famille", "a_repondre"),
                 ("Facture n° 12", "inconnu@x.test", None, "factures", "a_traiter")]
        ms = []
        for i, (objet, de, nom, cat, propose) in enumerate(specs):
            m = MailMessage(compte_id=boite.id, dossier="INBOX", uidvalidity=1, uid=i + 1, objet=objet, expediteur=de,
                            expediteur_nom=nom, categorie=cat, categorie_par="regle", statut_propose=propose, lu=True,
                            a_pj=cat == "factures", indesirable=False, indesirable_par="regle", date=RECU)
            db.add(m)
            ms.append(m)
        await db.flush()
        p_edf = MailPiece(compte_id=boite.id, mail_id=ms[0].id, partie="2", nom="facture.pdf", statut="a_ranger", proposition=prop)
        p_inconnu = MailPiece(compte_id=boite.id, mail_id=ms[4].id, partie="2", nom="facture.pdf", statut="a_ranger", proposition=prop)
        validee = MailPiece(compte_id=boite.id, mail_id=None, partie="2", nom="novembre.pdf", statut="range",
                            expediteur="compta@edf.test", proposition={"destination": DOSSIER}, chemin=f"{DOSSIER}/novembre.pdf")
        db.add_all([p_edf, p_inconnu, validee])
        await db.commit()
        return boite.id, [m.id for m in ms], (p_edf.id, p_inconnu.id)


async def _suites(fabrique, mail_id) -> dict[str, MailAction]:
    async with fabrique() as db:
        rows = (await db.execute(select(MailAction).where(MailAction.mail_id == mail_id))).scalars().all()
    return {a.action: a for a in rows}


async def _jobs(fabrique, *types: str) -> list[Job]:
    async with fabrique() as db:
        return list((await db.execute(select(Job).where(Job.type.in_(types)).order_by(Job.created_at))).scalars().all())


JOUES: set = set()


async def _jouer_jobs(fabrique, *types: str) -> list[dict]:
    """Le worker, à la main : chaque job des types donnés passe UNE fois par son handler enregistré (le vrai worker
    ne rejoue jamais un job terminé)."""
    resultats = []
    for j in await _jobs(fabrique, *types):
        if j.id in JOUES:
            continue
        JOUES.add(j.id)
        ctx = JobContext(str(j.id), j.type, dict(j.parametres or {}), None)
        resultats.append(await _HANDLERS[j.type](ctx))
    return resultats


def _deplie(ics: str) -> str:
    return ics.replace("\r\n ", "")


@pytest.mark.asyncio
async def test_la_chaine_complete_a_blanc_actif_jobs_resume_decisions_rejeu(test_engine, faux):  # noqa: F811
    fabrique = async_sessionmaker(test_engine, expire_on_commit=False)
    JOUES.clear()
    cid, (edf, lettre, creche, famille, inconnu), (p_edf, p_inconnu) = await _jeu(fabrique)
    sims = _simulations(fabrique)
    for s in sims:
        s.start()
    try:
        # ── 1. À blanc : tout est montré, rien n'est fait ──────────────────────────────────────────
        with _reglages("a_blanc"):
            bilan = await traitement.calculer(cid)
        assert bilan["examines"] == 5 and bilan["ecrites"] == 7 and bilan["executees"] == 0, "2 + 1 + 1 + 1 + 2 suites"
        assert set((await _suites(fabrique, edf))) == {"ranger_piece", "creer_tache"}
        assert set((await _suites(fabrique, lettre))) == {"marquer_traite"}
        assert set((await _suites(fabrique, creche))) == {"proposer_rdv"}
        assert set((await _suites(fabrique, famille))) == {"preparer_reponse"}
        assert set((await _suites(fabrique, inconnu))) == {"ranger_piece", "creer_tache"}
        async with fabrique() as db:
            toutes = (await db.execute(select(MailAction))).scalars().all()
            assert {a.mode for a in toutes} == {"a_blanc"} and {a.etat for a in toutes} == {"prevue"}
            assert (await db.get(MailMessage, lettre)).statut_propose is None, "à blanc : pas même « traité »"
            assert (await db.get(MailPiece, p_edf)).statut == "a_ranger"
        assert await _jobs(fabrique, pieces.TYPE_RANGER, objets.TYPE_JOB, brouillons.TYPE_JOB) == []
        assert bilan["resume"] == 1, "le résumé du matin existe dès le mode à blanc"

        # ── 2. Actif, toutes les catégories ouvertes : les suites sans risque partent ──────────────
        with _reglages("actif", TOUTES):
            bilan = await traitement.calculer(cid)
        assert bilan["ecrites"] == 0, "rien de nouveau à écrire : les lignes existantes changent de mode"
        assert bilan["executees"] == 6, "traité + pièce EDF + 2 tâches + rendez-vous + brouillon"
        async with fabrique() as db:
            assert (await db.get(MailMessage, lettre)).statut_propose == "traite"
            assert (await db.get(MailPiece, p_edf)).statut == "en_cours"
            assert (await db.get(MailPiece, p_inconnu)).statut == "a_ranger", "expéditeur jamais validé : on attend"
        s_edf, s_inconnu = await _suites(fabrique, edf), await _suites(fabrique, inconnu)
        assert s_edf["ranger_piece"].etat == "en_cours" and s_edf["creer_tache"].etat == "en_cours"
        assert s_inconnu["ranger_piece"].etat == "a_decider" and execution.MOTIF_INCONNU in s_inconnu["ranger_piece"].raison
        assert s_inconnu["creer_tache"].etat == "en_cours"
        assert (await _suites(fabrique, creche))["proposer_rdv"].etat == "en_cours"
        assert (await _suites(fabrique, famille))["preparer_reponse"].etat == "en_cours"
        assert len(await _jobs(fabrique, pieces.TYPE_RANGER)) == 1
        assert len(await _jobs(fabrique, objets.TYPE_JOB)) == 3 and len(await _jobs(fabrique, brouillons.TYPE_JOB)) == 1

        # ── 3. Les jobs : objets créés sur le serveur, brouillon gardé dans Matothèque ─────────────
        doc_id = str(uuid.uuid4())
        range_ok = AsyncMock(return_value={"document_id": doc_id, "chemin": f"{DOSSIER}/2026-12_edf.pdf", "deja": False})
        with patch.object(pieces, "ranger", range_ok):
            await _jouer_jobs(fabrique, pieces.TYPE_RANGER)
        for r in await _jouer_jobs(fabrique, objets.TYPE_JOB, brouillons.TYPE_JOB):
            assert r["etat"] == "faite", r
        s_edf, s_creche, s_famille, s_inconnu = [await _suites(fabrique, i) for i in (edf, creche, famille, inconnu)]
        assert s_edf["ranger_piece"].etat == "faite" and s_edf["ranger_piece"].objet_lie["document_id"] == doc_id
        assert s_edf["creer_tache"].objet_lie["quoi"] == "tache" and s_edf["creer_tache"].objet_lie["date"] == "2026-12-15"
        assert s_inconnu["creer_tache"].etat == "faite", "la tâche d'une facture ne dépend pas de la validation de la PJ"
        assert s_creche["proposer_rdv"].objet_lie["quoi"] == "rdv" and s_creche["proposer_rdv"].objet_lie["date"] == "2026-12-08"
        assert s_famille["preparer_reponse"].objet_lie["texte"] == TEXTE_BROUILLON
        assert s_famille["preparer_reponse"].objet_lie["au_nom_de"] == "Camille"
        ics_rdv = _deplie(next(v for h, (_e, v) in faux.dav.items() if h.startswith(AGENDA) and "Réunion des parents" in v))
        assert "Proposé par Matothèque" in ics_rdv and "DTSTART:20261208T173000Z" in ics_rdv
        # Le serveur simulé porte déjà des tâches à lui : seules les deux de Matothèque nous regardent.
        todos = [_deplie(v) for h, (_e, v) in faux.dav.items() if h.startswith(LISTE) and "Payer la facture EDF" in v]
        assert len(todos) == 2 and all("Proposé par Matothèque" in t for t in todos)
        async with fabrique() as db:
            assert len((await db.execute(select(Tache))).scalars().all()) == 2
            assert len((await db.execute(select(AgendaEvenement))).scalars().all()) == 1
            liens = (await db.execute(select(MailLien))).scalars().all()
            assert len(liens) == 3 and all(lien.propose for lien in liens), "tout est marqué « proposé »"

        # ── 4. Le résumé du jour : une seule notification, mise à jour ─────────────────────────────
        with _reglages("actif", TOUTES):
            bilan = await traitement.calculer(cid)
        assert (bilan["ecrites"], bilan["executees"], bilan["resume"]) == (0, 0, 1)
        async with fabrique() as db:
            [n] = (await db.execute(select(Notification).where(Notification.type == resume.TYPE))).scalars().all()
        # La facture de l'inconnu compte des deux côtés : sa tâche est faite (traité seul), sa pièce attend (à décider).
        assert n.titre == "✉️ Mails : 5 reçus, 5 traités seuls, 1 à décider", n.titre
        assert n.lien == resume.LIEN and "inconnu" not in (n.contenu or "") and "EDF" not in (n.contenu or "")

        # ── 5. Décisions de la personne ────────────────────────────────────────────────────────────
        async with fabrique() as db:
            boite = await db.get(MailCompte, cid)
            # « Faire quand même » sur la pièce de l'inconnu : le clic vaut validation → job de rangement.
            a = await db.get(MailAction, s_inconnu["ranger_piece"].id)
            assert await execution.forcer(db, a, boite, par=CAMILLE.id) is True, "prise en charge : la pièce part en file"
            await db.commit()
            assert (a.etat, a.mode, a.decide_par) == ("en_cours", "actif", CAMILLE.id) and a.objet_lie["force"] is True
            assert (await db.get(MailPiece, p_inconnu)).statut == "en_cours"
        assert len(await _jobs(fabrique, pieces.TYPE_RANGER)) == 2
        with patch.object(pieces, "ranger", range_ok):
            await _jouer_jobs(fabrique, pieces.TYPE_RANGER)
        assert (await _suites(fabrique, inconnu))["ranger_piece"].etat == "faite"
        assert range_ok.await_count == 2, "un rangement par pièce : la pièce d'EDF n'a pas été rangée deux fois"
        async with fabrique() as db:
            boite = await db.get(MailCompte, cid)
            # Annuler « traité » : le statut proposé d'avant revient.
            a = await db.get(MailAction, (await _suites(fabrique, lettre))["marquer_traite"].id)
            await execution.annuler(db, a, par=CAMILLE.id)
            assert a.etat == "annulee" and (await db.get(MailMessage, lettre)).statut_propose is None
            # Refuser le rendez-vous : supprimé du serveur et en local, le lien aussi ; le refus reste écrit.
            a = await db.get(MailAction, s_creche["proposer_rdv"].id)
            await execution.annuler(db, a, par=CAMILLE.id)
            assert a.etat == "annulee" and a.annulee_le
            # Oublier le brouillon : le texte part, la trace reste.
            a = await db.get(MailAction, s_famille["preparer_reponse"].id)
            await execution.annuler(db, a, par=CAMILLE.id)
            assert a.etat == "annulee" and "texte" not in a.objet_lie and a.objet_lie["oublie"] is True
            await db.commit()
            assert not any(h.startswith(AGENDA) for h in faux.dav), "le téléphone ne voit plus le rendez-vous"
            assert (await db.execute(select(AgendaEvenement))).scalars().all() == []
            assert {lien.quoi for lien in (await db.execute(select(MailLien))).scalars().all()} == {"tache"}
            # « Ne rien faire » (= annuler) sur une suite à décider : rien n'est fait, la décision est gardée.
            douteuse = MailAction(compte_id=cid, mail_id=creche, action="creer_tache", cible="x", raison="test", confiance=0.3,
                                  etat="a_decider", mode="actif", categorie="rendez_vous")
            db.add(douteuse)
            await db.flush()
            await execution.annuler(db, douteuse, par=CAMILLE.id)
            await db.commit()
            assert douteuse.etat == "annulee" and douteuse.decide_par == CAMILLE.id
            with pytest.raises(execution.ErreurAnnulation):
                await execution.forcer(db, douteuse, boite, par=CAMILLE.id)

        # ── 6. Rejouer : rien de plus, le refus est gardé, les jobs ne se multiplient pas ──────────
        with _reglages("actif", TOUTES):
            bilan = await traitement.calculer(cid)
        assert (bilan["ecrites"], bilan["executees"]) == (0, 0)
        assert (await _suites(fabrique, creche))["proposer_rdv"].etat == "annulee", "pas recréé après refus"
        assert (await _suites(fabrique, lettre))["marquer_traite"].etat == "annulee"
        assert len(await _jobs(fabrique, pieces.TYPE_RANGER, objets.TYPE_JOB, brouillons.TYPE_JOB)) == 6
        async with fabrique() as db:
            assert len((await db.execute(select(Notification).where(Notification.type == resume.TYPE))).scalars().all()) == 1
            assert len((await db.execute(select(Tache))).scalars().all()) == 2, "les tâches gardées restent"
    finally:
        for s in sims:
            s.stop()


@pytest.mark.asyncio
async def test_une_boite_fermee_n_est_jamais_traitee_meme_en_actif(test_engine, faux):  # noqa: F811
    """A4 : le réglage est PAR BOÎTE. Boîte non ouverte → les suites sont montrées à blanc, rien n'est fait."""
    fabrique = async_sessionmaker(test_engine, expire_on_commit=False)
    cid, (_edf, lettre, *_r), (p_edf, _p) = await _jeu(fabrique)
    async with fabrique() as db:
        (await db.get(MailCompte, cid)).traitement_auto = False
        await db.commit()
    sims = _simulations(fabrique)
    for s in sims:
        s.start()
    try:
        with _reglages("actif", TOUTES):
            bilan = await traitement.calculer(cid)
        assert bilan["ecrites"] == 7 and bilan["executees"] == 0
        async with fabrique() as db:
            assert {a.mode for a in (await db.execute(select(MailAction))).scalars().all()} == {"a_blanc"}
            assert (await db.get(MailMessage, lettre)).statut_propose is None
            assert (await db.get(MailPiece, p_edf)).statut == "a_ranger"
        assert await _jobs(fabrique, pieces.TYPE_RANGER, objets.TYPE_JOB, brouillons.TYPE_JOB) == []
        # Une seule catégorie ouverte : seule la lettre d'info est faite.
        async with fabrique() as db:
            (await db.get(MailCompte, cid)).traitement_auto = True
            await db.commit()
        with _reglages("actif", ("lettres_info",)):
            bilan = await traitement.calculer(cid)
        assert bilan["executees"] == 1
        async with fabrique() as db:
            assert (await db.get(MailMessage, lettre)).statut_propose == "traite"
            assert (await db.get(MailPiece, p_edf)).statut == "a_ranger"
    finally:
        for s in sims:
            s.stop()
