"""
Tests — traitement automatique des mails, étape 3 : la TÂCHE et le RENDEZ-VOUS créés par Matothèque seule
(plan mails-traitement-automatique, § 5).

Acceptation du plan : une facture avec échéance crée une tâche datée ; une date incohérente ne crée rien ; refuser un
rendez-vous proposé le supprime (serveur compris) et garde le refus ; pas de doublon si le mail est relevé deux fois.
Et : sans agenda réglé → à décider ; une commande sans date de livraison → rien à suivre ; le job ne refait pas une
ligne faite ; `executer_lot` met un job par ligne.
"""
from datetime import date, datetime, timezone
from unittest.mock import patch

import pytest
from sqlalchemy import select, text

from models.agenda import AgendaEvenement, AgendaSource
from models.mail import MailAction, MailLien, MailMessage
from models.taches import Tache, TacheListe
from services.mail import execution, objets, traitement
from tests.test_mail_releve import CAMILLE, _boite, _en_tant_que, client  # noqa: F401 — fixture
from tests.test_taches import AGENDA, LISTE, _compte, faux  # noqa: F401 — fixture

AUJ = date(2026, 12, 3)
MAIL = (b"From: Creche Les Lutins <direction@lutins.test>\r\nTo: c@exemple.test\r\nSubject: Reunion de rentree\r\n"
        b"Date: Wed, 2 Dec 2026 09:00:00 +0100\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n"
        b"Reunion des parents le mardi 8 decembre a 18h30, salle des fetes.\r\n")


def _deplie(ics: str) -> str:
    """Les lignes iCal sont pliées à 75 octets (RFC 5545) : on les déplie pour chercher un texte."""
    return ics.replace("\r\n ", "")


# ─── Pur ──────────────────────────────────────────────────────────────────────────────────────────

def test_bornes_rdv_journee_et_heures():
    d0, d1 = objets.bornes_rdv({"jour": "2026-12-08", "journee": True})
    assert (d0, d1) == (date(2026, 12, 8), date(2026, 12, 9)), "journée entière : fin exclusive"
    t0, t1 = objets.bornes_rdv({"jour": "2026-12-08", "heure": "18:30", "heure_fin": "19:30"})
    assert (t0, t1) == (datetime(2026, 12, 8, 17, 30, tzinfo=timezone.utc), datetime(2026, 12, 8, 18, 30, tzinfo=timezone.utc))
    t0, t1 = objets.bornes_rdv({"jour": "2026-12-08", "heure": "18:30", "heure_fin": "18:00"})
    assert t1 == datetime(2026, 12, 8, 18, 30, tzinfo=timezone.utc), "fin avant début : une heure"
    assert objets.bornes_rdv({"jour": "2026-12-08", "heure": None}) == (date(2026, 12, 8), date(2026, 12, 9))


def test_note_dit_la_source_et_la_proposition():
    m = type("M", (), {"objet": "Réunion", "expediteur_nom": "Crèche", "expediteur": "d@l.test",
                       "date": datetime(2026, 12, 2, 8, tzinfo=timezone.utc)})()
    n = objets.note_de({"note": "Apporter un gâteau"}, m)
    assert n.startswith("Apporter un gâteau\n\nDepuis le mail « Réunion » de Crèche <d@l.test>, reçu le 02/12/2026.")
    assert n.endswith(objets.MENTION)


# ─── Jeu ──────────────────────────────────────────────────────────────────────────────────────────

async def _jeu(db, *, categorie="rendez_vous", action="proposer_rdv", avec_agenda=True, avec_liste=True):
    """Une boîte ouverte, un compte DAV avec agenda d'écriture et liste par défaut, un mail, sa ligne `en_cours`."""
    compte = await _compte(db, CAMILLE)
    if avec_agenda:
        db.add(AgendaSource(utilisateur_id=CAMILLE.id, type="caldav", libelle="Perso", ecriture=True,
                            dav_compte_id=compte.id, url=AGENDA))
    if avec_liste:
        db.add(TacheListe(utilisateur_id=CAMILLE.id, dav_compte_id=compte.id, url=LISTE, libelle="Maison", defaut=True))
    boite = await _boite(db, CAMILLE)
    boite.traitement_auto = True
    m = MailMessage(compte_id=boite.id, dossier="INBOX", uidvalidity=1, uid=7, expediteur="direction@lutins.test",
                    expediteur_nom="Crèche Les Lutins", objet="Réunion de rentrée", lu=True, a_pj=False,
                    categorie=categorie, categorie_par="regle", date=datetime(2026, 12, 2, 8, 0, tzinfo=timezone.utc))
    db.add(m)
    await db.flush()
    a = MailAction(compte_id=boite.id, mail_id=m.id, action=action, cible="livraison" if categorie == "commandes" else "",
                   raison="test", confiance=1.0, etat="en_cours", mode="actif", categorie=categorie, objet=m.objet,
                   expediteur=m.expediteur, objet_lie={"job_id": "j"})
    db.add(a)
    await db.commit()
    return boite, m, a


def _ia(reponse: str):
    async def appel(_cle, prompt, _modele):
        assert "18h30" in prompt, "le mail relu est bien montré à l'IA"
        return reponse
    return appel


async def _brut(_db, _c, _m):
    return MAIL



# ─── Le job ──────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_rdv_cree_sur_le_serveur_lie_et_propose(db_session, faux):  # noqa: F811
    _boite_, m, a = await _jeu(db_session)
    with patch("services.mail.originaux.lire_original", _brut), \
            patch("services.runtime_config.model_for", return_value="llama3.1:latest"):
        etat = await objets.executer(db_session, a, aujourd_hui=AUJ, appel=_ia(
            '{"titre": "Réunion des parents", "date": "2026-12-08", "heure": "18:30", "lieu": "Salle des fêtes"}'))
    await db_session.commit()
    assert etat == "faite" and a.faite_le and a.objet_lie["quoi"] == "rdv" and a.objet_lie["date"] == "2026-12-08"
    ics = _deplie(next(v for h, (_e, v) in faux.dav.items() if h.startswith(AGENDA) and "Réunion des parents" in v))
    assert "Depuis le mail" in ics and "Proposé par Matothèque" in ics, "le téléphone lit d'où ça vient, et que c'est proposé"
    assert "DTSTART:20261208T173000Z" in ics
    e = (await db_session.execute(select(AgendaEvenement))).scalars().one()
    assert e.uid == a.objet_lie["uid"] and e.titre == "Réunion des parents" and e.lieu == "Salle des fêtes"
    lien = (await db_session.execute(select(MailLien))).scalars().one()
    assert (lien.quoi, lien.uid, lien.propose, lien.mail_id) == ("rdv", e.uid, True, m.id)
    # Rejouer le job : la ligne est faite, rien de plus.
    assert await objets.executer(db_session, a, aujourd_hui=AUJ, appel=_ia("{}")) == "faite"
    assert len([1 for h, (_e, v) in faux.dav.items() if "Réunion des parents" in v]) == 1
    assert traitement.action_dict(a)["objet"] == {"quoi": "rdv", "titre": "Réunion des parents", "date": "2026-12-08",
                                                   "id": str(e.id)}


@pytest.mark.asyncio
async def test_facture_avec_echeance_cree_une_tache_datee(db_session, faux):  # noqa: F811
    _b, m, a = await _jeu(db_session, categorie="factures", action="creer_tache")
    with patch("services.mail.originaux.lire_original", _brut), \
            patch("services.runtime_config.model_for", return_value="llama3.1:latest"):
        etat = await objets.executer(db_session, a, aujourd_hui=AUJ, appel=_ia(
            '{"titre": "Payer la crèche", "echeance": "2026-12-15", "priorite": "haute", "note": "Virement"}'))
    await db_session.commit()
    assert etat == "faite"
    t = (await db_session.execute(select(Tache))).scalars().one()
    assert (t.titre, t.priorite, t.echeance_journee) == ("Payer la crèche", 1, True) and t.echeance.date() == date(2026, 12, 15)
    assert t.description.startswith("Virement\n\nDepuis le mail « Réunion de rentrée »")
    ics = _deplie(faux.dav[t.href][1])
    assert "DUE;VALUE=DATE:20261215" in ics and "Proposé par Matothèque" in ics
    assert (await db_session.execute(select(MailLien.propose))).scalar_one() is True


@pytest.mark.asyncio
async def test_sans_date_lue_ne_cree_rien(db_session, faux):  # noqa: F811
    _b, _m, a = await _jeu(db_session)
    avant = len(faux.dav)
    with patch("services.mail.originaux.lire_original", _brut), \
            patch("services.runtime_config.model_for", return_value="llama3.1:latest"):
        etat = await objets.executer(db_session, a, aujourd_hui=AUJ, appel=_ia('{"titre": "Réunion", "date": null}'))
    assert etat == "a_decider" and "pas trouvé de date" in a.raison
    assert len(faux.dav) == avant and not (await db_session.execute(select(MailLien))).scalars().all()


@pytest.mark.asyncio
async def test_mail_qui_se_trompe_de_jour_envoie_a_decider(db_session, faux):  # noqa: F811
    """Le mail dit « jeudi 8 décembre » ; le 8/12/2026 est un mardi : le garde-fou du plan refuse de créer."""
    faux_mail = MAIL.replace(b"mardi 8 decembre", b"jeudi 8 decembre")
    async def brut(_db, _c, _m):
        return faux_mail
    _b, _m, a = await _jeu(db_session)
    with patch("services.mail.originaux.lire_original", brut), \
            patch("services.runtime_config.model_for", return_value="llama3.1:latest"):
        etat = await objets.executer(db_session, a, aujourd_hui=AUJ,
                                     appel=_ia('{"titre": "Réunion", "date": "2026-12-08", "heure": "18:30"}'))
    assert etat == "a_decider" and "est un mardi" in a.raison
    assert not any("Réunion" in v for _e, v in faux.dav.values())


@pytest.mark.asyncio
async def test_sans_agenda_ni_liste_a_decider_et_ia_muette(db_session, faux):  # noqa: F811
    _b, _m, a = await _jeu(db_session, avec_agenda=False)
    with patch("services.mail.originaux.lire_original", _brut), \
            patch("services.runtime_config.model_for", return_value="llama3.1:latest"):
        assert await objets.executer(db_session, a, aujourd_hui=AUJ, appel=_ia("{}")) == "a_decider"
        assert objets.MOTIF_SANS_AGENDA in a.raison
        # IA muette : à décider aussi, et la boîte a bien été relue avant.
        a2 = MailAction(compte_id=a.compte_id, mail_id=a.mail_id, action="creer_tache", cible="", raison="t",
                        etat="en_cours", mode="actif", categorie="factures")
        db_session.add(a2)
        await db_session.flush()
        async def muette(*_a):
            raise TimeoutError
        assert await objets.executer(db_session, a2, aujourd_hui=AUJ, appel=muette) == "a_decider"
        assert "n'a pas répondu" in a2.raison


@pytest.mark.asyncio
async def test_commande_sans_date_de_livraison_rien_a_suivre(db_session, faux):  # noqa: F811
    _b, _m, a = await _jeu(db_session, categorie="commandes", action="creer_tache")
    with patch("services.mail.originaux.lire_original", _brut), \
            patch("services.runtime_config.model_for", return_value="llama3.1:latest"):
        etat = await objets.executer(db_session, a, aujourd_hui=AUJ, appel=_ia('{"titre": "Commande", "echeance": null}'))
    assert etat == "annulee" and objets.MOTIF_LIVRAISON in a.raison and a.annulee_le
    assert not (await db_session.execute(select(Tache))).scalars().all()


@pytest.mark.asyncio
async def test_deja_cree_a_la_main_pas_de_doublon(db_session, faux):  # noqa: F811
    _b, m, a = await _jeu(db_session)
    db_session.add(MailLien(utilisateur_id=CAMILLE.id, mail_id=m.id, quoi="rdv", uid="main@tel", objet=m.objet))
    await db_session.flush()
    with patch("services.mail.originaux.lire_original", _brut), \
            patch("services.runtime_config.model_for", return_value="llama3.1:latest"):
        assert await objets.executer(db_session, a, aujourd_hui=AUJ, appel=_ia("{}")) == "annulee"
    assert objets.MOTIF_DEJA in a.raison


# ─── Refuser ─────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_refuser_supprime_le_rdv_du_serveur_et_garde_le_refus(db_session, faux):  # noqa: F811
    _b, _m, a = await _jeu(db_session)
    with patch("services.mail.originaux.lire_original", _brut), \
            patch("services.runtime_config.model_for", return_value="llama3.1:latest"):
        await objets.executer(db_session, a, aujourd_hui=AUJ,
                              appel=_ia('{"titre": "Réunion des parents", "date": "2026-12-08", "heure": "18:30"}'))
    await db_session.commit()
    href = (await db_session.execute(select(AgendaEvenement.href))).scalar_one()
    assert href in faux.dav
    await execution.annuler(db_session, a, par=CAMILLE.id)
    await db_session.commit()
    assert href not in faux.dav, "supprimé du serveur, donc du téléphone"
    assert not (await db_session.execute(select(AgendaEvenement))).scalars().all()
    assert not (await db_session.execute(select(MailLien))).scalars().all()
    assert (a.etat, a.decide_par) == ("annulee", CAMILLE.id) and a.annulee_le
    # Rejouer le calcul des suites : la ligne annulée n'est pas réécrite (le refus tient).
    assert (a.mail_id, a.action, a.cible) in {(x.mail_id, x.action, x.cible)
                                               for x in (await db_session.execute(select(MailAction))).scalars().all()}


@pytest.mark.asyncio
async def test_refuser_une_tache_deja_effacee_du_telephone(db_session, faux):  # noqa: F811
    _b, _m, a = await _jeu(db_session, categorie="factures", action="creer_tache")
    with patch("services.mail.originaux.lire_original", _brut), \
            patch("services.runtime_config.model_for", return_value="llama3.1:latest"):
        await objets.executer(db_session, a, aujourd_hui=AUJ, appel=_ia('{"titre": "Payer", "echeance": "2026-12-15"}'))
    await db_session.flush()
    t = (await db_session.execute(select(Tache))).scalars().one()
    await db_session.delete(t)        # la synchro l'a retirée : plus de copie locale
    await db_session.commit()
    await execution.annuler(db_session, a, par=CAMILLE.id)
    assert a.etat == "annulee" and not (await db_session.execute(select(MailLien))).scalars().all()


# ─── Depuis le calcul des suites ─────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_executer_lot_met_un_job_par_ligne_et_respecte_le_statut_pose(db_session):
    boite, m, a = await _jeu(db_session, avec_agenda=False, avec_liste=False)
    a.etat = "prevue"
    m2 = MailMessage(compte_id=boite.id, dossier="INBOX", uidvalidity=1, uid=8, objet="Déjà vue", statut="traite",
                     categorie="factures", categorie_par="regle")
    db_session.add(m2)
    await db_session.flush()
    a2 = MailAction(compte_id=boite.id, mail_id=m2.id, action="creer_tache", cible="", raison="t", etat="prevue",
                    mode="actif", categorie="factures")
    db_session.add(a2)
    await db_session.flush()
    bilan = await execution.executer_lot(db_session, boite, [a, a2], {m.id: m, m2.id: m2}, {})
    await db_session.commit()
    assert bilan == {"executees": 1, "a_decider": 0}
    assert a.etat == "en_cours" and a.objet_lie["job_id"]
    assert a2.etat == "annulee" and execution.MOTIF_MAIN in a2.raison
    jobs = (await db_session.execute(text("SELECT parametres FROM jobs WHERE type = 'mail_suite_objet'"))).scalars().all()
    assert len(jobs) == 1 and str(a.id) in str(jobs[0])
    with pytest.raises(execution.ErreurAnnulation):
        await execution.annuler(db_session, a)


@pytest.mark.asyncio
async def test_route_annuler_un_rdv_propose(client, db_session, faux):  # noqa: F811
    app, c = client
    _b, _m, a = await _jeu(db_session)
    with patch("services.mail.originaux.lire_original", _brut), \
            patch("services.runtime_config.model_for", return_value="llama3.1:latest"):
        await objets.executer(db_session, a, aujourd_hui=AUJ,
                              appel=_ia('{"titre": "Réunion des parents", "date": "2026-12-08", "heure": "18:30"}'))
    await db_session.commit()
    _en_tant_que(app, CAMILLE)
    r = await c.post(f"/api/mail/actions/{a.id}/annuler")
    assert r.status_code == 200, r.text
    assert r.json()["etat"] == "annulee" and r.json()["objet"] is None
    assert not any("Réunion des parents" in v for _e, v in faux.dav.values())
