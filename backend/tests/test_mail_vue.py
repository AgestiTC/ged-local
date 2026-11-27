"""Tests — vue « Mes mails » remplie (plan mails-tri-pj, M6) : puces de catégories, filtre par catégorie,
tuile « Prioritaires », lettres d'info masquables, nombre de pièces jointes. Données fictives."""
import pytest

from models.mail import MailMessage
from tests.test_mail_releve import CAMILLE, _boite, _en_tant_que, client  # noqa: F401 — fixture


async def _mails(db_session, c):
    specs = [  # objet, catégorie, dossier, indésirable, pièces
        ("Urgent : contrat", "prioritaire", "INBOX", False, [{"nom": "contrat.pdf"}, {"nom": "annexe.pdf"}]),
        ("Facture novembre", "factures", "INBOX", False, [{"nom": "facture.pdf"}]),
        ("Les nouveautés", "lettres_info", "INBOX", False, None),
        ("Encore des nouveautés", "lettres_info", "INBOX", False, []),
        ("Pas encore trié", None, "INBOX", None, None),
        ("Gagnez un iPhone", None, "INBOX", True, None),          # indésirable : hors de la vue
    ]
    for i, (objet, cat, dossier, indes, pieces) in enumerate(specs):
        db_session.add(MailMessage(compte_id=c.id, dossier=dossier, uidvalidity=1, uid=i + 1,
                                   expediteur=f"e{i}@x.test", objet=objet, lu=False, categorie=cat,
                                   indesirable=indes, pieces=pieces, a_pj=bool(pieces)))
    await db_session.flush()


@pytest.mark.asyncio
async def test_puces_de_categories_et_prioritaires(client, db_session):
    app, http = client
    _en_tant_que(app, CAMILLE)
    await _mails(db_session, await _boite(db_session, CAMILLE))
    tab = (await http.get("/api/mail/tableau")).json()
    assert tab["categories"] == {"prioritaire": 1, "factures": 1, "lettres_info": 2, "sans": 1}
    assert (tab["compteurs"]["prioritaires"], tab["compteurs"]["total"], tab["compteurs"]["non_lus"]) == (1, 5, 5)


@pytest.mark.asyncio
async def test_lettres_d_info_masquees_au_choix(client, db_session):
    app, http = client
    _en_tant_que(app, CAMILLE)
    await _mails(db_session, await _boite(db_session, CAMILLE))
    tab = (await http.get("/api/mail/tableau", params={"sans_lettres": "true"})).json()
    # Les tuiles suivent la vue affichée ; les puces gardent toutes les catégories, pour y revenir.
    assert (tab["compteurs"]["total"], tab["compteurs"]["non_lus"]) == (3, 3)
    assert tab["categories"]["lettres_info"] == 2

    async def objets(params):
        r = (await http.get("/api/mail/messages", params=params)).json()
        return sorted(m["objet"] for m in r["messages"])

    assert await objets({"sans_lettres": "true"}) == ["Facture novembre", "Pas encore trié", "Urgent : contrat"]
    # Demandées par leur catégorie, les lettres d'info s'affichent même masquées.
    assert await objets({"sans_lettres": "true", "categorie": "lettres_info"}) == ["Encore des nouveautés", "Les nouveautés"]
    assert await objets({"categorie": "sans"}) == ["Pas encore trié"]
    assert await objets({"indesirables": "true", "sans_lettres": "true"}) == ["Gagnez un iPhone"]
    assert (await http.get("/api/mail/messages", params={"categorie": "voyages"})).status_code == 422


@pytest.mark.asyncio
async def test_nombre_de_pieces_jointes(client, db_session):
    app, http = client
    _en_tant_que(app, CAMILLE)
    await _mails(db_session, await _boite(db_session, CAMILLE))
    par_objet = {m["objet"]: m["nb_pj"] for m in (await http.get("/api/mail/messages")).json()["messages"]}
    assert par_objet["Urgent : contrat"] == 2 and par_objet["Facture novembre"] == 1
    assert par_objet["Encore des nouveautés"] == 0
    assert par_objet["Les nouveautés"] is None   # relevé avant M1 : on ne sait pas
