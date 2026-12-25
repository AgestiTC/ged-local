"""Boîte commune (plan-boite-commune, étape 1) : membres, et ce que le droit « lecture » ouvre ou non."""
import uuid
from datetime import datetime, timezone

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from models.auth import Utilisateur
from models.mail import MailCompte, MailCompteAcces, MailLien, MailMessage
from services.mail import proprietaire, vues


@pytest_asyncio.fixture
async def client(db_session):
    from database import get_db
    from main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    yield app, AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()


async def _personne(db, nom, role="utilisateur") -> Utilisateur:
    u = Utilisateur(emetteur="test", sub=str(uuid.uuid4()), nom=nom, role=role)
    db.add(u)
    await db.flush()
    return u


def _en_tant_que(app, qui):
    from routers.mail import exiger_utilisateur
    app.dependency_overrides[exiger_utilisateur] = lambda: qui


async def _boite(db, qui, n=2) -> tuple[MailCompte, list[MailMessage]]:
    c = MailCompte(utilisateur_id=qui.id, fournisseur="imap", libelle="Famille", adresse="famille@exemple.test",
                   imap_hote="imap.exemple.test", identifiant="famille@exemple.test")
    db.add(c)
    await db.flush()
    mails = [MailMessage(compte_id=c.id, uidvalidity=7, uid=i + 1, objet=f"Objet {i}", lu=False,
                         expediteur=f"e{i}@exemple.test", date=datetime(2026, 12, 20 + i, tzinfo=timezone.utc))
             for i in range(n)]
    db.add_all(mails)
    await db.flush()
    return c, mails


@pytest.mark.asyncio
async def test_le_proprietaire_ouvre_sa_boite_et_le_membre_la_lit(client, db_session):
    app, c = client
    dominique, camille, sacha = [await _personne(db_session, n) for n in ("Dominique", "Camille", "Sacha")]
    await _personne(db_session, "Louise", role="enfant")
    boite, mails = await _boite(db_session, dominique)
    async with c:
        _en_tant_que(app, camille)
        avant = await c.get("/api/mail/messages")
        pas_a_moi = await c.get(f"/api/mail/comptes/{boite.id}/membres")
        _en_tant_que(app, dominique)
        vide = (await c.get(f"/api/mail/comptes/{boite.id}/membres")).json()
        ajout = await c.put(f"/api/mail/comptes/{boite.id}/membres/{camille.id}", json={"droit": "lecture"})
        soi = await c.put(f"/api/mail/comptes/{boite.id}/membres/{dominique.id}", json={"droit": "envoi"})
        inconnu = await c.put(f"/api/mail/comptes/{boite.id}/membres/{uuid.uuid4()}", json={"droit": "lecture"})
        faux_droit = await c.put(f"/api/mail/comptes/{boite.id}/membres/{sacha.id}", json={"droit": "tout"})
        _en_tant_que(app, camille)
        liste = (await c.get("/api/mail/messages")).json()
        filtree = await c.get("/api/mail/messages", params={"compte_id": str(boite.id)})
        tableau = (await c.get("/api/mail/tableau")).json()
        dossiers = await c.get("/api/mail/dossiers")
        statut = await c.patch(f"/api/mail/messages/{mails[0].id}", json={"statut": "traite"})
        membres = await c.get(f"/api/mail/comptes/{boite.id}/membres")
        reglage = await c.patch(f"/api/mail/comptes/{boite.id}", json={"libelle": "À moi"})
        suppression = await c.delete(f"/api/mail/comptes/{boite.id}")
        _en_tant_que(app, sacha)
        tiers = (await c.get("/api/mail/messages")).json()
        tiers_boite = await c.get("/api/mail/messages", params={"compte_id": str(boite.id)})
        _en_tant_que(app, dominique)
        a_moi = (await c.get("/api/mail/tableau")).json()
        retrait = await c.delete(f"/api/mail/comptes/{boite.id}/membres/{camille.id}")
        deja = await c.delete(f"/api/mail/comptes/{boite.id}/membres/{camille.id}")
        _en_tant_que(app, camille)
        apres = (await c.get("/api/mail/messages")).json()
    assert avant.json()["total"] == 0 and pas_a_moi.status_code == 404
    assert vide["membres"] == [] and [p["nom"] for p in vide["candidats"]] == ["Camille", "Sacha"], "ni soi, ni l'enfant"
    assert ajout.status_code == 200 and ajout.json()["membres"] == [
        {"utilisateur_id": str(camille.id), "nom": "Camille", "droit": "lecture"}]
    assert soi.status_code == 422 and inconnu.status_code == 404 and faux_droit.status_code == 422
    assert liste["total"] == 2 and filtree.status_code == 200
    assert [(b["droit"], b["proprietaire"]) for b in tableau["boites"]] == [("lecture", "Dominique")]
    assert tableau["compteurs"]["total"] == 2 and dossiers.status_code == 200
    # Lecture seule : ni traitement, ni réglage, ni membres — et on le dit (403), la boîte étant connue.
    assert statut.status_code == membres.status_code == reglage.status_code == suppression.status_code == 403
    assert tiers["total"] == 0 and tiers_boite.status_code == 404
    assert [(b["droit"], b["proprietaire"]) for b in a_moi["boites"]] == [("proprietaire", None)]
    assert retrait.status_code == 200 and retrait.json()["membres"] == [] and deja.status_code == 404
    assert apres["total"] == 0
    assert (await db_session.get(MailCompte, boite.id)).libelle == "Famille"


@pytest.mark.asyncio
async def test_droits_emboites_et_compteur_d_entete(db_session):
    dominique, camille = await _personne(db_session, "Dominique"), await _personne(db_session, "Camille")
    boite, mails = await _boite(db_session, dominique)
    db_session.add(MailCompteAcces(compte_id=boite.id, utilisateur_id=camille.id, droit="traitement"))
    await db_session.flush()
    assert (await proprietaire.la_mienne(db_session, str(boite.id), camille, droit="lecture")).id == boite.id
    assert (await proprietaire.message_a_moi(db_session, str(mails[0].id), camille, droit="traitement"))[1].id == boite.id
    with pytest.raises(Exception) as trop:
        await proprietaire.la_mienne(db_session, str(boite.id), camille, droit="envoi")
    with pytest.raises(Exception) as reserve:
        await proprietaire.la_mienne(db_session, str(boite.id), camille)
    assert trop.value.status_code == reserve.value.status_code == 403
    assert "lecture et traitement" in trop.value.detail and "propriétaire" in reserve.value.detail
    assert await vues.compteurs_entete(db_session, camille.id) == {"boites": 1, "non_lus": 2, "prioritaires": 0}


@pytest.mark.asyncio
async def test_les_puces_rdv_et_tache_restent_personnelles(client, db_session):
    app, c = client
    dominique, camille = await _personne(db_session, "Dominique"), await _personne(db_session, "Camille")
    boite, mails = await _boite(db_session, dominique, n=1)
    db_session.add_all([MailCompteAcces(compte_id=boite.id, utilisateur_id=camille.id, droit="lecture"),
                        MailLien(utilisateur_id=dominique.id, mail_id=mails[0].id, quoi="rdv", uid="rdv-1")])
    await db_session.flush()
    async with c:
        _en_tant_que(app, dominique)
        chez_lui = (await c.get("/api/mail/messages")).json()["messages"][0]["liens"]
        _en_tant_que(app, camille)
        chez_elle = (await c.get("/api/mail/messages")).json()["messages"][0]["liens"]
    assert chez_lui == ["rdv"] and chez_elle == []


@pytest.mark.asyncio
async def test_traitement_puis_envoi_selon_le_droit(client, db_session):
    from models.mail import MailListeExpediteur, MailTriExemple
    from sqlalchemy import select
    app, c = client
    dominique, camille = await _personne(db_session, "Dominique"), await _personne(db_session, "Camille")
    boite, mails = await _boite(db_session, dominique)
    acces = MailCompteAcces(compte_id=boite.id, utilisateur_id=camille.id, droit="traitement")
    db_session.add(acces)
    await db_session.flush()
    un, deux = str(mails[0].id), str(mails[1].id)
    async with c:
        _en_tant_que(app, camille)
        statut = await c.patch(f"/api/mail/messages/{un}", json={"statut": "traite"})
        lot = await c.post("/api/mail/messages/statut", json={"ids": [deux], "statut": "a_repondre"})
        categorie = await c.patch(f"/api/mail/messages/{un}/categorie", json={"categorie": "famille"})
        indesirable = await c.post(f"/api/mail/messages/{deux}/indesirable", json={"indesirable": True})
        definitif = await c.post("/api/mail/messages/supprimer-definitivement", json={"ids": [un]})
        nouveau_refuse = await c.get(f"/api/mail/comptes/{boite.id}/nouveau")
        reponse_refusee = await c.get(f"/api/mail/messages/{un}/reponse")
        acces.droit = "envoi"
        await db_session.flush()
        nouveau = await c.get(f"/api/mail/comptes/{boite.id}/nouveau")
        _en_tant_que(app, dominique)
        vu_par_lui = (await c.get("/api/mail/messages")).json()["messages"]
    assert statut.status_code == 200 and statut.json()["statut_par"] == "Camille"
    assert lot.status_code == 200
    assert categorie.status_code == 200 and categorie.json()["categorie"] == "famille"
    assert indesirable.status_code == 200 and indesirable.json()["liste"] is None
    assert definitif.status_code == 403, "effacer pour de bon reste au propriétaire, et on le dit"
    assert nouveau_refuse.status_code == reponse_refusee.status_code == 403
    assert nouveau.status_code == 200 and nouveau.json()["mode"] == "nouveau"
    # Le propriétaire voit qui a traité ; ni ses listes ni ses exemples n'ont été touchés par le membre.
    assert {m["statut_par"] for m in vu_par_lui} == {"Camille"}
    assert (await db_session.execute(select(MailListeExpediteur))).scalars().all() == []
    assert (await db_session.execute(select(MailTriExemple))).scalars().all() == []


@pytest.mark.asyncio
async def test_boite_deja_connectee_par_un_autre_propose_le_partage(client, db_session, monkeypatch):
    from services.mail import connexion, depuis_mail

    async def tester(**_):
        return {"inbox": 0, "dossiers": 1}
    monkeypatch.setattr(connexion, "tester", tester)
    app, c = client
    dominique, camille = await _personne(db_session, "Dominique"), await _personne(db_session, "Camille")
    boite, mails = await _boite(db_session, dominique)
    corps = {"libelle": "Famille", "adresse": "Famille@Exemple.test", "imap_hote": "imap.exemple.test",
             "identifiant": "famille@exemple.test", "secret": "x"}
    async with c:
        _en_tant_que(app, camille)
        refus = await c.post("/api/mail/comptes", json=corps)
        force = await c.post("/api/mail/comptes", json={**corps, "malgre_doublon": True})
    assert refus.status_code == 409 and "déjà connectée par Dominique" in refus.json()["detail"]
    assert force.status_code == 201, force.text
    # Un RDV ou une tâche depuis un mail d'une boîte commune : lire suffit ; sans accès, introuvable.
    sacha = await _personne(db_session, "Sacha")
    db_session.add(MailCompteAcces(compte_id=boite.id, utilisateur_id=sacha.id, droit="lecture"))
    await db_session.flush()
    assert (await depuis_mail.mail_a_moi(db_session, str(mails[0].id), sacha.id)).id == mails[0].id
    etranger = await _personne(db_session, "Alex")
    with pytest.raises(Exception) as introuvable:
        await depuis_mail.mail_a_moi(db_session, str(mails[0].id), etranger.id)
    assert introuvable.value.status_code == 404
