"""Tests — fin de D4 (04/12/2026) : une fiche contact reliée, par e-mail ou téléphone, aux intervenants du
module Nounou (et à leur dossier) et aux mails reçus ; et l'inverse (« cette personne est-elle dans mes
contacts ? »). Cloisonné par utilisateur. Données FICTIVES."""
from datetime import datetime, timezone

import pytest

from models.contacts import ContactCache
from models.dossier import DossierThematique
from models.emploi_domicile import Intervenant
from models.mail import MailMessage
from services.contacts import liens
from tests.test_contacts import CARNET, _compte, _en_tant_que, _personne, client  # noqa: F401 — fixture
from tests.test_mail_releve import _boite


class TestCorrespondance:
    def test_email_et_telephone_normalises(self):
        cle = liens.cles(["Alice@Exemple.test", ""], ["+33 6 12 34 56 78", "15"])
        assert cle == ({"alice@exemple.test"}, {"0612345678"}), "vides et numéros courts écartés"
        assert liens.raisons(cle, " ALICE@exemple.test ", "06.12.34.56.78") == ["e-mail", "téléphone"]
        assert liens.raisons(cle, None, "0033612345678") == ["téléphone"]

    def test_rien_ne_correspond_a_rien(self):
        assert liens.raisons(liens.cles([], ["15"]), "", "15") == [], "un numéro court n'identifie personne"
        assert liens.raisons(liens.cles(["a@exemple.test"], []), "b@exemple.test", None) == []


async def _contact(db, qui, compte, nom, emails=(), tels=()) -> ContactCache:
    c = ContactCache(utilisateur_id=qui.id, dav_compte_id=compte.id, carnet_url=CARNET, href=f"{CARNET}{nom}.vcf",
                     nom_affiche=nom, emails=list(emails), telephones=list(tels), vcard="BEGIN:VCARD\r\nEND:VCARD\r\n")
    db.add(c)
    await db.flush()
    return c


@pytest.mark.asyncio
async def test_liens_du_contact_et_inverse(client, db_session):  # noqa: F811
    app, c = client
    camille, autre = await _personne(db_session, "Camille"), await _personne(db_session, "Dominique")
    compte = await _compte(db_session, camille)
    alice = await _contact(db_session, camille, compte, "Alice Exemple", ["alice@exemple.test"], ["06 12 34 56 78"])
    seul = await _contact(db_session, camille, compte, "Sans lien", ["rien@exemple.test"])
    d = DossierThematique(titre="Devenir parent", slug="devenir-parent")
    db_session.add(d)
    await db_session.flush()
    db_session.add_all([
        Intervenant(dossier_id=d.id, nom="Exemple", prenom="Alice", telephone="+33612345678", statut="entretien"),
        Intervenant(dossier_id=d.id, nom="Autre", email="autre@exemple.test"),
    ])
    mien, sien = await _boite(db_session, camille), await _boite(db_session, autre)
    for i, (boite, dossier, indesirable) in enumerate([(mien, "INBOX", None), (mien, "INBOX", True),
                                                       (sien, "INBOX", None)]):
        db_session.add(MailMessage(compte_id=boite.id, dossier=dossier, uidvalidity=1, uid=i + 1,
                                   expediteur="Alice@Exemple.test", objet=f"Objet {i}", indesirable=indesirable,
                                   date=datetime(2026, 12, 1 + i, tzinfo=timezone.utc)))
    await db_session.flush()

    _en_tant_que(app, camille)
    async with c:
        r = (await c.get(f"/api/contacts/{alice.id}/liens")).json()
        vide = (await c.get(f"/api/contacts/{seul.id}/liens")).json()
        inverse = (await c.get("/api/contacts/correspondance", params={"telephone": "06 12 34 56 78"})).json()
        inconnu = (await c.get("/api/contacts/correspondance", params={"email": "personne@exemple.test"})).json()
        _en_tant_que(app, autre)
        cloison = await c.get(f"/api/contacts/{alice.id}/liens")
        cloison_inverse = (await c.get("/api/contacts/correspondance", params={"email": "alice@exemple.test"})).json()

    assert [(i["prenom"], i["raisons"]) for i in r["intervenants"]] == [("Alice", ["téléphone"])]
    assert r["dossiers"] == [{"slug": "devenir-parent", "titre": "Devenir parent"}]
    assert r["nb_mails"] == 1 and [m["objet"] for m in r["mails"]] == ["Objet 0"], \
        "mes boîtes seulement, indésirables écartés"
    assert vide == {"intervenants": [], "dossiers": [], "mails": [], "nb_mails": 0}
    assert [x["id"] for x in inverse["contacts"]] == [str(alice.id)] and inverse["contacts"][0]["raisons"] == ["téléphone"]
    assert inconnu["contacts"] == []
    assert cloison.status_code == 404 and cloison_inverse["contacts"] == [], "les contacts de Camille restent à elle"
