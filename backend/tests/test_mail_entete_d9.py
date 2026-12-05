"""Tests — ✉ de l'en-tête (plan mails/agenda, D9) : nombre de mails PRIORITAIRES NON TRAITÉS de mes boîtes,
servi avec la cloche (/api/notifications). Données fictives."""
import pytest

from models.mail import MailMessage
from services.mail.vues import compteurs_entete
from tests.test_mail_releve import CAMILLE, DOMINIQUE, _boite, _en_tant_que, client  # noqa: F401 — fixture


async def _mails(db_session, c, specs):
    for i, (objet, cat, statut, propose, indes, lu) in enumerate(specs):
        db_session.add(MailMessage(compte_id=c.id, dossier="INBOX", uidvalidity=1, uid=i + 1, expediteur=f"e{i}@x.test",
                                   objet=objet, lu=lu, categorie=cat, statut=statut, statut_propose=propose,
                                   indesirable=indes))
    await db_session.flush()


CAMILLE_MAILS = [  # objet, catégorie, statut posé, statut proposé, indésirable, lu
    ("Urgent : contrat", "prioritaire", None, None, False, False),            # compte
    ("Urgent : déjà vu", "prioritaire", None, "a_repondre", False, True),     # compte (lu, mais pas traité)
    ("Urgent : réglé", "prioritaire", "traite", None, False, True),           # traité à la main : non
    ("Urgent : réglé par l'IA", "prioritaire", None, "traite", False, False), # traité proposé : non
    ("Repris à la main", "prioritaire", "a_traiter", "traite", False, False), # le statut posé l'emporte : compte
    ("Urgent ?!", "prioritaire", None, None, True, False),                    # indésirable : hors de la vue
    ("Facture", "factures", None, None, False, False),
    ("Nouveautés", "lettres_info", None, None, False, False),
]


@pytest.mark.asyncio
async def test_prioritaires_non_traites_de_mes_boites_seulement(db_session):
    assert await compteurs_entete(db_session, CAMILLE.id) == {"boites": 0, "non_lus": 0, "prioritaires": 0}
    await _mails(db_session, await _boite(db_session, CAMILLE), CAMILLE_MAILS)
    await _mails(db_session, await _boite(db_session, DOMINIQUE), [("À Dominique", "prioritaire", None, None, False, False)])
    assert await compteurs_entete(db_session, CAMILLE.id) == {"boites": 1, "non_lus": 5, "prioritaires": 3}
    # Lettres d'info masquées dans Mes mails : les non-lus de l'en-tête suivent, les prioritaires ne bougent pas.
    assert await compteurs_entete(db_session, CAMILLE.id, sans_lettres=True) == {"boites": 1, "non_lus": 4,
                                                                                 "prioritaires": 3}
    assert (await compteurs_entete(db_session, DOMINIQUE.id))["prioritaires"] == 1


@pytest.mark.asyncio
async def test_le_compteur_baisse_quand_un_mail_est_traite(client, db_session):
    app, http = client
    _en_tant_que(app, CAMILLE)
    await _mails(db_session, await _boite(db_session, CAMILLE), CAMILLE_MAILS)
    urgent = next(m for m in (await http.get("/api/mail/messages", params={"categorie": "prioritaire"})).json()["messages"]
                  if m["objet"] == "Urgent : contrat")
    r = await http.post("/api/mail/messages/statut", json={"ids": [urgent["id"]], "statut": "traite"},
                        headers={"Origin": "http://test"})
    assert r.status_code == 200, r.text
    assert (await compteurs_entete(db_session, CAMILLE.id))["prioritaires"] == 2


@pytest.mark.asyncio
async def test_la_cloche_sans_personne_connectee_ne_parle_pas_de_mails(client):
    _app, http = client
    r = await http.get("/api/notifications")
    assert r.status_code == 200
    assert r.json()["mails"] is None
