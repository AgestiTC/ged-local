"""
Tests — traitement automatique des mails, étape 5 : le RÉSUMÉ DU MATIN et la file « À décider »
(plan mails-traitement-automatique, § 4 et § 5).

Acceptation du plan : deux relèves dans la journée ne donnent qu'un résumé ; zéro mail = pas de résumé ; le résumé
porte le lien vers `/mails?vue=a_decider` et respecte les réglages d'alertes. « Faire quand même » fait une suite à
décider sur décision de la personne (seuil et A2 levés) ; « Ne rien faire » = annuler. La route ne touche que SES suites.
"""
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker

from models.mail import MailAction, MailCompte, MailMessage, MailPiece
from models.notification import POSTE_LOCAL, Notification, NotificationPreference
from services.mail import execution, resume, traitement
from tests.test_mail_execution import _actif, _jeu as _jeu_exec
from tests.test_mail_releve import CAMILLE, DOMINIQUE, _boite, _en_tant_que, client  # noqa: F401 — fixture

MAINTENANT = datetime(2026, 12, 24, 7, 0, tzinfo=timezone.utc)


async def _notifs(db) -> list[Notification]:
    return list((await db.execute(select(Notification).where(Notification.type == resume.TYPE)
                                  .order_by(Notification.created_at))).scalars().all())


async def _jeu(db, *, qui=CAMILLE, recus=3, faites=2, a_decider=1):
    """Une boîte, `recus` mails relevés à l'instant (dont `faites` traités seuls et `a_decider` en attente)."""
    boite = await _boite(db, qui)
    boite.traitement_auto = True
    mails = []
    for i in range(recus):
        m = MailMessage(compte_id=boite.id, dossier="INBOX", uidvalidity=1, uid=i + 1, objet=f"Mail {i}", lu=False,
                        a_pj=False, indesirable=False, categorie="lettres_info", categorie_par="regle",
                        created_at=MAINTENANT - timedelta(minutes=5), date=MAINTENANT - timedelta(hours=1))
        db.add(m)
        mails.append(m)
    await db.flush()
    for m in mails[:faites]:
        db.add(MailAction(compte_id=boite.id, mail_id=m.id, action="marquer_traite", raison="t", etat="faite", mode="actif",
                          categorie="lettres_info", faite_le=MAINTENANT - timedelta(minutes=2)))
    for m in mails[faites:faites + a_decider]:
        db.add(MailAction(compte_id=boite.id, mail_id=m.id, action="marquer_traite", raison="Lettre : confiance basse",
                          confiance=0.5, etat="a_decider", mode="actif", categorie="lettres_info"))
    await db.commit()
    return boite, mails


# ─── Pur ──────────────────────────────────────────────────────────────────────────────────────────

def test_composer_dit_les_nombres_et_rien_du_contenu():
    titre, contenu = resume.composer(42, 35, 7)
    assert titre == "✉️ Mails : 42 reçus, 35 traités seuls, 7 à décider"
    assert "42 mails reçus" in contenu and "7 mails attendent votre décision" in contenu and "Faire quand même" in contenu
    titre1, contenu1 = resume.composer(1, 1, 0)
    assert titre1.startswith("✉️ Mails : 1 reçu, 1 traité seul, 0 à décider") and "Rien n'attend votre décision" in contenu1
    assert resume.cle_du_jour(None, MAINTENANT.date()) == "mail-resume:poste:2026-12-24"


# ─── Le résumé ───────────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_un_seul_resume_par_jour_mis_a_jour_puis_fige_une_fois_lu(db_session):
    boite, _m = await _jeu(db_session)
    assert await resume.signaler(db_session, CAMILLE.id, maintenant=MAINTENANT) == 1
    await db_session.commit()
    [n] = await _notifs(db_session)
    assert n.titre == "✉️ Mails : 3 reçus, 2 traités seuls, 1 à décider" and n.lien == "/mails?vue=a_decider"
    assert n.cle == "mail-resume:poste:2026-12-24" and n.utilisateur_id is None and n.pour_role is None
    # Deuxième relève, deux heures plus tard, un mail de plus : la MÊME notification est mise à jour.
    db_session.add(MailMessage(compte_id=boite.id, dossier="INBOX", uidvalidity=1, uid=99, objet="Encore", lu=False, a_pj=False,
                               indesirable=False, created_at=MAINTENANT + timedelta(hours=1)))
    await db_session.commit()
    assert await resume.signaler(db_session, CAMILLE.id, maintenant=MAINTENANT + timedelta(hours=2)) == 1
    await db_session.commit()
    [n] = await _notifs(db_session)
    assert n.titre.startswith("✉️ Mails : 4 reçus")
    # Lue : plus rien ce jour-là, même si une relève passe encore. (La date d'écriture est posée à la main : la
    # vraie horloge ne doit pas entrer dans le test.)
    n.lu, n.created_at = True, MAINTENANT + timedelta(hours=2)
    await db_session.commit()
    assert await resume.signaler(db_session, CAMILLE.id, maintenant=MAINTENANT + timedelta(hours=3)) == 0
    assert len(await _notifs(db_session)) == 1
    # Le lendemain : un nouveau résumé, qui ne compte que depuis le précédent (un seul mail arrivé depuis).
    db_session.add(MailMessage(compte_id=boite.id, dossier="INBOX", uidvalidity=1, uid=100, objet="Nuit", lu=False, a_pj=False,
                               indesirable=False, created_at=MAINTENANT + timedelta(hours=20)))
    await db_session.commit()
    assert await resume.signaler(db_session, CAMILLE.id, maintenant=MAINTENANT + timedelta(days=1)) == 1
    await db_session.commit()
    _hier, demain = sorted(await _notifs(db_session), key=lambda n: n.cle or "")
    assert demain.cle == "mail-resume:poste:2026-12-25" and demain.titre.startswith("✉️ Mails : 1 reçu,")


@pytest.mark.asyncio
async def test_zero_mail_recu_pas_de_resume(db_session):
    boite, _m = await _jeu(db_session, recus=0, faites=0, a_decider=0)
    assert await resume.signaler(db_session, CAMILLE.id, maintenant=MAINTENANT) == 0
    # Des mails, mais trop vieux pour la fenêtre : rien non plus.
    db_session.add(MailMessage(compte_id=boite.id, dossier="INBOX", uidvalidity=1, uid=5, objet="Vieux", lu=True, a_pj=False,
                               indesirable=False, created_at=MAINTENANT - timedelta(days=3)))
    await db_session.commit()
    assert await resume.signaler(db_session, CAMILLE.id, maintenant=MAINTENANT) == 0
    assert await _notifs(db_session) == []


@pytest.mark.asyncio
async def test_les_indesirables_ne_comptent_pas_et_l_alerte_se_coupe(db_session):
    boite, _m = await _jeu(db_session, recus=2, faites=0, a_decider=0)
    db_session.add(MailMessage(compte_id=boite.id, dossier="INBOX", uidvalidity=1, uid=50, objet="Pub", lu=False, a_pj=False,
                               indesirable=True, created_at=MAINTENANT - timedelta(minutes=1)))
    await db_session.commit()
    assert (await resume.compter(db_session, CAMILLE.id, MAINTENANT - timedelta(days=1), MAINTENANT))["recus"] == 2
    # Alerte coupée dans Paramètres › Alertes : rien n'est écrit.
    db_session.add(NotificationPreference(utilisateur_id=POSTE_LOCAL, alertes={resume.TYPE: False}))
    await db_session.commit()
    assert await resume.signaler(db_session, CAMILLE.id, maintenant=MAINTENANT) == 0
    assert await _notifs(db_session) == []


@pytest.mark.asyncio
async def test_la_passe_de_calcul_ecrit_le_resume(test_engine):
    fabrique = async_sessionmaker(test_engine, expire_on_commit=False)
    cid, _ids, _p = await _jeu_exec(fabrique)
    with patch.object(traitement, "AsyncSessionLocal", fabrique), _actif():
        bilan = await traitement.calculer(cid)
        assert bilan["resume"] == 1
        bis = await traitement.calculer(cid)      # deux relèves : un seul résumé, mis à jour
        assert (bis["ecrites"], bis["executees"], bis["resume"]) == (0, 0, 1)
    async with fabrique() as db:
        notifs = await _notifs(db)
    assert len(notifs) == 1 and notifs[0].titre.startswith("✉️ Mails : 4 reçus, 1 traité seul, 1 à décider"), \
        "la lettre marquée traitée ; la pièce et les tâches sont en file, pas encore faites"


# ─── « Faire quand même » ────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_faire_quand_meme_marque_traite_et_garde_qui_a_decide(db_session):
    boite, _mails = await _jeu(db_session)
    a = (await db_session.execute(select(MailAction).where(MailAction.etat == "a_decider"))).scalar_one()
    assert await execution.forcer(db_session, a, boite, par=CAMILLE.id) is True
    await db_session.commit()
    assert (a.etat, a.mode, a.decide_par, a.objet_lie["force"]) == ("faite", "actif", CAMILLE.id, True)
    assert (await db_session.get(MailMessage, a.mail_id)).statut_propose == "traite"
    with pytest.raises(execution.ErreurAnnulation):
        await execution.forcer(db_session, a, boite)          # faite : plus rien à décider


@pytest.mark.asyncio
async def test_faire_quand_meme_range_la_piece_d_un_inconnu(test_engine):
    fabrique = async_sessionmaker(test_engine, expire_on_commit=False)
    cid, ids, (_p0, p2, _v) = await _jeu_exec(fabrique)
    with patch.object(traitement, "AsyncSessionLocal", fabrique), _actif():
        await traitement.calculer(cid)
    async with fabrique() as db:
        a = (await db.execute(select(MailAction).where(MailAction.mail_id == ids[2], MailAction.action == "ranger_piece"))).scalar_one()
        assert a.etat == "a_decider" and execution.MOTIF_INCONNU in a.raison
        boite = await db.get(MailCompte, cid)
        assert await execution.forcer(db, a, boite, par=CAMILLE.id) is True
        await db.commit()
        assert a.etat == "en_cours" and a.objet_lie["job_id"] and a.objet_lie["force"] is True
        assert (await db.get(MailPiece, p2)).statut == "en_cours"
        assert (await db.execute(text("SELECT COUNT(*) FROM jobs WHERE type = 'mail_pj_ranger'"))).scalar() == 2


@pytest.mark.asyncio
async def test_faire_quand_meme_refuse_un_statut_pose_ou_un_mail_parti(db_session):
    boite, _mails = await _jeu(db_session)
    a = (await db_session.execute(select(MailAction).where(MailAction.etat == "a_decider"))).scalar_one()
    m = await db_session.get(MailMessage, a.mail_id)
    m.statut = "traite"
    await db_session.commit()
    with pytest.raises(execution.ErreurAnnulation, match="déjà posé un statut"):
        await execution.forcer(db_session, a, boite)
    assert a.etat == "annulee" and execution.MOTIF_MAIN in a.raison
    db_session.add(MailAction(compte_id=boite.id, mail_id=None, action="creer_tache", raison="t", etat="a_decider", mode="actif"))
    await db_session.commit()
    orpheline = (await db_session.execute(select(MailAction).where(MailAction.mail_id.is_(None)))).scalar_one()
    with pytest.raises(execution.ErreurAnnulation, match="n'est plus dans Mes mails"):
        await execution.forcer(db_session, orpheline, boite)


@pytest.mark.asyncio
async def test_faire_quand_meme_relance_le_job_d_une_tache(db_session):
    boite, mails = await _jeu(db_session, recus=1, faites=0, a_decider=0)
    a = MailAction(compte_id=boite.id, mail_id=mails[0].id, action="creer_tache", raison="Factures — aucune date lue",
                   etat="a_decider", mode="actif", categorie="factures")
    db_session.add(a)
    await db_session.commit()
    assert await execution.forcer(db_session, a, boite, par=CAMILLE.id) is True
    await db_session.commit()
    assert a.etat == "en_cours"
    jobs = (await db_session.execute(text("SELECT parametres FROM jobs WHERE type = 'mail_suite_objet'"))).scalars().all()
    assert len(jobs) == 1 and str(a.id) in str(jobs[0])


@pytest.mark.asyncio
async def test_route_faire_et_ne_rien_faire_sur_ses_suites_seulement(client, db_session):  # noqa: F811
    app, c = client
    _boite_, _mails = await _jeu(db_session, recus=2, faites=0, a_decider=2)
    a1, a2 = (await db_session.execute(select(MailAction).where(MailAction.etat == "a_decider")
                                       .order_by(MailAction.created_at, MailAction.id))).scalars().all()
    _en_tant_que(app, DOMINIQUE)
    assert (await c.post(f"/api/mail/actions/{a1.id}/faire")).status_code == 404
    _en_tant_que(app, CAMILLE)
    r = await c.post(f"/api/mail/actions/{a1.id}/faire")
    assert r.status_code == 200, r.text
    assert r.json()["etat"] == "faite"
    assert (await c.post(f"/api/mail/actions/{a1.id}/faire")).status_code == 409
    # « Ne rien faire » = la route d'annulation existante : la ligne est annulée, rien n'a été fait.
    r = await c.post(f"/api/mail/actions/{a2.id}/annuler")
    assert r.status_code == 200 and r.json()["etat"] == "annulee"
    await db_session.refresh(a2)
    assert a2.decide_par == CAMILLE.id and (await db_session.get(MailMessage, a2.mail_id)).statut_propose is None
