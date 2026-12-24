"""
Tests — désabonnement PROPOSÉ (plan mails-ecrire-boite, étape 6, décision B4). Serveurs fictifs.

- la règle « jamais ouverte » (pur) : 5 lettres sur 60 jours, aucune lue, un moyen de se désinscrire ;
- `proposer` écrit UNE suite `desinscrire` à décider par expéditeur, rejouable, qui s'annule quand une lettre est
  ouverte ; un refus n'est pas reproposé ; un expéditeur désabonné non plus ;
- « Faire quand même » sur la suite est REFUSÉ (sortie Internet) sans toucher la ligne ;
- la route de lot : jamais sans accord ; le `mailto:` est ENVOYÉ depuis la boîte (SMTP patché), retenu
  (« désabonné le »), la suite passe à faite ; une ligne en erreur n'arrête pas les autres ;
- une lettre qui revient 15 jours après → suite `marquer_indesirable` ; Faire = liste noire ; Annuler la défait ;
- `calculer` (le job) enchaîne tout ça.
"""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from models.mail import MailAction, MailCompte, MailDesabonnement, MailListeExpediteur, MailMessage
from services.mail import abonnements as ab
from services.mail import desabonnement as ds
from services.mail import execution, traitement
from tests.test_mail_releve import CAMILLE, _boite, _en_tant_que, client  # noqa: F401 — fixture
from tests.test_mail_traitement import _reglages

MAILTO = {"list-unsubscribe": "<mailto:desabo@exemple.test?subject=stop%20news>"}
LIEN = {"list-unsubscribe": "<https://x.test/page>"}
MAINTENANT = datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)


def _lettre(expediteur, jours, lu=False, abonnement=None):
    return SimpleNamespace(expediteur=expediteur, lu=lu, abonnement=abonnement, date=MAINTENANT - timedelta(days=jours))


async def _lettres(db, c, expediteur, n, *, entetes=MAILTO, lu=(), jours_depuis=0, uid0=1):
    out = []
    for i in range(n):
        m = MailMessage(compte_id=c.id, dossier="INBOX", uidvalidity=1, uid=uid0 + i, expediteur=expediteur,
                        objet=f"Lettre {i}", lu=i in lu, entetes_tri=entetes,
                        date=MAINTENANT - timedelta(days=jours_depuis + i * 3))
        ab.poser(m, entetes)
        db.add(m)
        out.append(m)
    await db.flush()
    return out


async def _suites(db, action=ds.ACTION):
    return (await db.execute(select(MailAction).where(MailAction.action == action))).scalars().all()


# ─── Purs ──────────────────────────────────────────────────────────────────────────────

def test_regle_jamais_ouverte():
    lettres = [_lettre("News@Exemple.test", i * 7, abonnement={"mailto": "mailto:d@x.test"} if i == 2 else None)
               for i in range(5)]
    g = ds.grouper(ds.recentes(lettres, MAINTENANT))
    assert list(g) == ["news@exemple.test"] and g["news@exemple.test"]["nb"] == 5
    assert ds.proposable(g["news@exemple.test"]) and g["news@exemple.test"]["porteur"] is lettres[2]
    # une lettre ouverte : non ; moins de 5 : non ; aucun moyen de se désinscrire : non ; hors fenêtre : pas comptée
    assert not ds.proposable(ds.grouper([*lettres[:4], _lettre("news@exemple.test", 1, lu=True)])["news@exemple.test"])
    assert not ds.proposable(ds.grouper(lettres[:4])["news@exemple.test"])
    assert not ds.proposable(ds.grouper([_lettre("a@b.test", i) for i in range(6)])["a@b.test"])
    vieilles = [*lettres[:4], _lettre("news@exemple.test", ds.FENETRE_JOURS + 1)]
    assert ds.grouper(ds.recentes(vieilles, MAINTENANT))["news@exemple.test"]["nb"] == 4
    assert ds.recentes([SimpleNamespace(expediteur="a@b.test", lu=False, abonnement=None, date=None)], MAINTENANT) == []


def test_lire_mailto_et_message():
    assert ds.lire_mailto("mailto:d@x.test?subject=stop%20news&body=Bye") == ("d@x.test", "stop news", "Bye")
    assert ds.lire_mailto("MAILTO:a@x.test,b@x.test") == ("a@x.test", "", "")
    with pytest.raises(ds.ErreurDesinscription):
        ds.lire_mailto("mailto:pas-une-adresse")
    msg = ds.message_desinscription(SimpleNamespace(adresse="camille@exemple.test"), "mailto:d@x.test")
    assert (msg["From"], msg["To"], msg["Subject"]) == ("camille@exemple.test", "d@x.test", ds.SUJET_DEFAUT)
    assert msg.get_content().strip() == ds.SUJET_DEFAUT and msg["Message-ID"].endswith("@exemple.test>")


# ─── Proposer ──────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_proposer_une_suite_a_decider_rejouable_qui_s_annule_a_la_lecture(db_session):
    c = await _boite(db_session, CAMILLE)
    news = await _lettres(db_session, c, "news@exemple.test", 5)
    await _lettres(db_session, c, "promo@boutique.test", 3, uid0=10)                        # trop peu
    await _lettres(db_session, c, "ami@exemple.test", 6, lu=(0,), uid0=20)                  # une lettre ouverte
    actions: list = []
    assert await ds.proposer(db_session, c, actions, mode="a_blanc", maintenant=MAINTENANT) == {"ecrites": 1, "annulees": 0}
    await db_session.flush()
    (a,) = await _suites(db_session)
    assert (a.etat, a.cible, a.mail_id) == ("a_decider", "news@exemple.test", news[0].id)   # la plus récente
    assert a.raison == ds.raison_proposition(5) and a.confiance is None
    # rejouable : rien de plus
    assert await ds.proposer(db_session, c, actions, mode="a_blanc", maintenant=MAINTENANT) == {"ecrites": 0, "annulees": 0}
    assert len(await _suites(db_session)) == 1
    # la personne ouvre une lettre : la proposition tombe
    news[3].lu = True
    assert (await ds.proposer(db_session, c, actions, mode="a_blanc", maintenant=MAINTENANT))["annulees"] == 1
    assert a.etat == "annulee" and a.raison.endswith(ds.MOTIF_OUVERTE)


@pytest.mark.asyncio
async def test_un_refus_ou_un_desabonnement_ne_sont_pas_reproposes(db_session):
    c = await _boite(db_session, CAMILLE)
    await _lettres(db_session, c, "news@exemple.test", 5)
    await _lettres(db_session, c, "deja@exemple.test", 5, uid0=10)
    db_session.add(MailDesabonnement(compte_id=c.id, utilisateur_id=CAMILLE.id, expediteur="deja@exemple.test",
                                     mode="mailto", desabonne_le=MAINTENANT - timedelta(days=2)))
    await db_session.flush()
    actions: list = []
    assert (await ds.proposer(db_session, c, actions, mode="a_blanc", maintenant=MAINTENANT))["ecrites"] == 1
    await db_session.flush()
    (a,) = await _suites(db_session)
    assert a.cible == "news@exemple.test"
    await execution.annuler(db_session, a, par=CAMILLE.id)                                  # « Ne rien faire »
    assert a.etat == "annulee"
    assert (await ds.proposer(db_session, c, actions, mode="a_blanc", maintenant=MAINTENANT))["ecrites"] == 0


@pytest.mark.asyncio
async def test_faire_quand_meme_est_refuse_sans_toucher_la_ligne(db_session):
    c = await _boite(db_session, CAMILLE)
    await _lettres(db_session, c, "news@exemple.test", 5)
    actions: list = []
    await ds.proposer(db_session, c, actions, mode="a_blanc", maintenant=MAINTENANT)
    await db_session.flush()
    (a,) = await _suites(db_session)
    with pytest.raises(execution.ErreurAnnulation, match="Mes abonnements"):
        await execution.forcer(db_session, a, c, par=CAMILLE.id)
    assert (a.etat, a.mode, a.decide_par) == ("a_decider", "a_blanc", None)


# ─── Routes : lot confirmé, mailto envoyé, retenu ──────────────────────────────────────

@pytest.mark.asyncio
async def test_lot_jamais_sans_accord_puis_mailto_envoye_et_retenu(client, db_session):
    app, http = client
    _en_tant_que(app, CAMILLE)
    c = await _boite(db_session, CAMILLE)
    c.smtp_hote = "smtp.exemple.test"
    news = await _lettres(db_session, c, "news@exemple.test", 5)
    (lien,) = await _lettres(db_session, c, "lien@exemple.test", 1, entetes=LIEN, uid0=10)
    (rien,) = await _lettres(db_session, c, "rien@exemple.test", 1, entetes={"precedence": "bulk"}, uid0=20)
    actions: list = []
    await ds.proposer(db_session, c, actions, mode="a_blanc", maintenant=MAINTENANT)
    await db_session.flush()
    ids = [str(news[0].id), str(lien.id), str(rien.id)]
    assert (await http.post("/api/mail/abonnements/desinscrire-lot", json={"message_ids": ids})).status_code == 400
    avant = (await http.get("/api/mail/abonnements")).json()["abonnements"]
    assert [x["a_decider"] for x in avant] == [True, False, False] and avant[0]["desabonne_le"] is None

    envoyer, journal = AsyncMock(return_value="secret"), AsyncMock()
    with patch("services.mail.reponse.envoyer_seul", envoyer), patch("services.audit.emit_strict", journal):
        r = (await http.post("/api/mail/abonnements/desinscrire-lot", json={"message_ids": ids, "confirme": True})).json()
    assert r["faits"] == 1
    fait, a_finir, erreur = r["resultats"]
    assert (fait["mode"], fait["fait"], fait["envoye_a"]) == ("mailto", True, "desabo@exemple.test")
    assert (a_finir["mode"], a_finir["fait"], a_finir["url"]) == ("lien", False, "https://x.test/page")
    assert erreur["fait"] is False and "aucun moyen" in erreur["erreur"]
    msg = envoyer.await_args.args[2]
    assert (msg["To"], msg["Subject"], msg["From"]) == ("desabo@exemple.test", "stop news", "camille@exemple.test")
    journal.assert_awaited_once()
    assert journal.await_args.args[0] == "mail_desinscription" and journal.await_args.kwargs["cible"] == "news@exemple.test"

    d = (await db_session.execute(select(MailDesabonnement))).scalar_one()
    assert (d.expediteur, d.mode, d.utilisateur_id) == ("news@exemple.test", "mailto", CAMILLE.id) and d.desabonne_le
    (a,) = await _suites(db_session)
    assert (a.etat, a.decide_par, a.objet_lie["mode"], a.objet_lie["envoye_a"]) == ("faite", CAMILLE.id, "mailto",
                                                                                       "desabo@exemple.test")
    apres = (await http.get("/api/mail/abonnements")).json()["abonnements"][0]
    assert apres["a_decider"] is False and apres["desabonne_le"] and apres["desabonne_mode"] == "mailto"
    with pytest.raises(execution.ErreurAnnulation, match="ne se défait pas"):
        await execution.annuler(db_session, a, par=CAMILLE.id)


@pytest.mark.asyncio
async def test_route_unitaire_mailto_envoye_et_smtp_absent_en_502(client, db_session):
    app, http = client
    _en_tant_que(app, CAMILLE)
    c = await _boite(db_session, CAMILLE)
    (m,) = await _lettres(db_session, c, "news@exemple.test", 1)
    r = await http.post("/api/mail/abonnements/desinscrire", json={"message_id": str(m.id), "confirme": True})
    assert r.status_code == 502 and "SMTP" in r.json()["detail"]          # pas de serveur d'envoi : rien n'est retenu
    assert (await db_session.execute(select(MailDesabonnement))).scalars().all() == []
    c.smtp_hote = "smtp.exemple.test"
    with patch("services.mail.reponse.envoyer_seul", AsyncMock(return_value="s")), patch("services.audit.emit_strict", AsyncMock()):
        r = (await http.post("/api/mail/abonnements/desinscrire", json={"message_id": str(m.id), "confirme": True})).json()
    assert r == {"mode": "mailto", "fait": True, "envoye_a": "desabo@exemple.test"}


# ─── Retour après désinscription : liste noire proposée, faite, défaite ────────────────

@pytest.mark.asyncio
async def test_retour_apres_desinscription_liste_noire_proposee_faite_defaite(db_session):
    c = await _boite(db_session, CAMILLE)
    db_session.add(MailDesabonnement(compte_id=c.id, utilisateur_id=CAMILLE.id, expediteur="news@exemple.test",
                                     mode="mailto", desabonne_le=MAINTENANT - timedelta(days=20)))
    (revenue,) = await _lettres(db_session, c, "news@exemple.test", 1)                    # datée d'aujourd'hui
    (tot,) = await _lettres(db_session, c, "news@exemple.test", 1, jours_depuis=10, uid0=5)   # 10 j après : trop tôt
    (autre,) = await _lettres(db_session, c, "autre@exemple.test", 1, uid0=9)
    actions: list = []
    assert await ds.proposer_liste_noire(db_session, c, [revenue, tot, autre], actions, mode="a_blanc") == 1
    assert await ds.proposer_liste_noire(db_session, c, [revenue, tot, autre], actions, mode="a_blanc") == 0
    await db_session.flush()
    (a,) = await _suites(db_session, ds.ACTION_LISTE_NOIRE)
    assert (a.etat, a.mail_id, a.cible) == ("a_decider", revenue.id, "news@exemple.test") and "20 jours" in a.raison

    assert await execution.forcer(db_session, a, c, par=CAMILLE.id) is True
    assert (a.etat, a.objet_lie["rejuges"]) == ("faite", 1) and a.objet_lie["force"] is True
    assert revenue.indesirable is True and revenue.indesirable_par == "utilisateur" and tot.indesirable is True
    (noire,) = (await db_session.execute(select(MailListeExpediteur))).scalars().all()
    assert noire.liste == "noire" and noire.utilisateur_id == CAMILLE.id and autre.indesirable is not True

    await execution.annuler(db_session, a, par=CAMILLE.id)
    assert a.etat == "annulee" and revenue.indesirable is False
    assert (await db_session.execute(select(MailListeExpediteur))).scalars().all() == []


# ─── Le job enchaîne tout ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_calculer_propose_le_desabonnement_sans_jamais_le_faire(test_engine):
    fabrique = async_sessionmaker(test_engine, expire_on_commit=False)
    async with fabrique() as db:
        c = MailCompte(utilisateur_id=CAMILLE.id, fournisseur="imap", libelle="Perso", adresse="c@exemple.test",
                       imap_hote="imap.exemple.test", identifiant="c@exemple.test", traitement_auto=True)
        db.add(c)
        await db.flush()
        for i in range(5):
            m = MailMessage(compte_id=c.id, dossier="INBOX", uidvalidity=1, uid=i + 1, expediteur="news@exemple.test",
                            objet=f"Lettre {i}", lu=False, entetes_tri=MAILTO, categorie_par="regle",
                            date=datetime.now(tz=timezone.utc) - timedelta(days=i))
            ab.poser(m, MAILTO)
            db.add(m)
        await db.commit()
        cid = c.id
    envoyer = AsyncMock()
    with patch.object(traitement, "AsyncSessionLocal", fabrique), _reglages("actif", ("lettres_info",)), \
            patch("services.mail.reponse.envoyer_seul", envoyer):
        bilan = await traitement.calculer(cid)
    assert bilan["desabonnements"] == {"ecrites": 1, "annulees": 0}
    envoyer.assert_not_awaited()                                   # proposé, jamais fait par l'automate
    async with fabrique() as db:
        (a,) = (await db.execute(select(MailAction).where(MailAction.action == ds.ACTION))).scalars().all()
        assert (a.etat, a.mode, a.cible) == ("a_decider", "actif", "news@exemple.test")
        assert (await db.execute(select(MailDesabonnement))).scalars().all() == []
