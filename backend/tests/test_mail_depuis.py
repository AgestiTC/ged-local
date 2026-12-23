"""Tests — rendez-vous et tâche DEPUIS un mail (plan mails/agenda, D5c / D6c). IA simulée, serveur CalDAV
simulé (celui des tests de tâches), mails fictifs. Ce qui compte : l'IA ne fait que pré-remplir, une IA
muette ou GECO n'empêche pas d'ouvrir la fenêtre, rien n'est créé sans clic, et le lien vers le mail reste."""
from datetime import date, datetime, timezone
from unittest.mock import patch

import pytest
from sqlalchemy import select

from models.mail import MailLien, MailMessage
from services.mail import depuis_mail as dm
from tests.test_mail_releve import _boite
from tests.test_taches import AGENDA, LISTE, _compte, _personne, client, faux  # noqa: F401 — fixtures

AUJ = date(2026, 12, 3)

MAIL = (b"From: Creche Les Lutins <direction@lutins.test>\r\nTo: camille@exemple.test\r\n"
        b"Subject: Reunion de rentree\r\nDate: Wed, 02 Dec 2026 09:00:00 +0100\r\n"
        b"Message-ID: <rentree@lutins.test>\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n"
        b"Bonjour, la reunion des parents aura lieu mardi 8 decembre a 18h30, salle des fetes.\r\n")


# ─── Lecture de la réponse de l'IA (pur) ──────────────────────────────────────────────

class TestLecture:
    def test_rdv_complet_heures_normalisees(self):
        p = dm.lire_rdv('{"titre": "Réunion des parents", "date": "2026-12-08", "heure": "18h30", '
                        '"heure_fin": null, "lieu": "Salle des fêtes", "note": null}', objet="o", aujourd_hui=AUJ)
        assert (p["jour"], p["heure"], p["heure_fin"], p["journee"], p["trouve"]) == ("2026-12-08", "18:30", "19:30",
                                                                                      False, True)
        assert p["lieu"] == "Salle des fêtes" and p["note"] is None

    def test_rdv_sans_heure_est_une_journee_et_fin_avant_debut_corrigee(self):
        p = dm.lire_rdv('{"titre": "Portes ouvertes", "date": "2026-12-12", "heure": null}', objet="o", aujourd_hui=AUJ)
        assert p["journee"] is True and p["heure"] is None
        p = dm.lire_rdv('{"titre": "x", "date": "2026-12-12", "heure": "14:00", "heure_fin": "13:00"}',
                        objet="o", aujourd_hui=AUJ)
        assert p["heure_fin"] == "15:00"
        assert dm.lire_rdv('{"date": "2026-12-12", "heure": "23:30"}', objet="o", aujourd_hui=AUJ)["heure_fin"] == "23:59"

    @pytest.mark.parametrize("brut", ['{"date": "2031-01-01"}', '{"date": "1999-05-04"}', '{"date": "le 8"}',
                                      '{"date": "2026-13-40"}', '{"date": 20261208}', "pas du json"])
    def test_rdv_date_inventee_ou_illisible(self, brut):
        p = dm.lire_rdv(brut, objet="Réunion de rentrée", aujourd_hui=AUJ)
        assert p["jour"] is None and p["trouve"] is False
        assert p["titre"] == "Réunion de rentrée", "sans titre lisible, l'objet du mail"

    def test_tache_priorites_et_echeance(self):
        p = dm.lire_tache('{"titre": "Payer la facture", "echeance": "2026-12-15", "priorite": "Haute", '
                          '"note": "Réf. 42"}', objet="o", aujourd_hui=AUJ)
        assert (p["titre"], p["echeance"], p["priorite"], p["note"]) == ("Payer la facture", "2026-12-15", 1, "Réf. 42")
        assert dm.lire_tache('{"priorite": "basse"}', objet="o", aujourd_hui=AUJ)["priorite"] == 9
        assert dm.lire_tache('{"priorite": "énorme"}', objet="o", aujourd_hui=AUJ)["priorite"] == 0
        # Markdown glissé par le modèle : retiré, le texte reste (une multiplication « 2 * 3 » aussi).
        p = dm.lire_tache('{"titre": "Confirmer", "note": "Réunion le **mardi 6 janvier** à 18h30, *salle 2* ; 2 * 3"}',
                          objet="o", aujourd_hui=AUJ)
        assert p["note"] == "Réunion le mardi 6 janvier à 18h30, salle 2 ; 2 * 3"
        vide = dm.lire_tache(None, objet="Votre facture", aujourd_hui=AUJ)
        assert vide == {"titre": "Votre facture", "echeance": None, "priorite": 0, "note": None, "trouve": False}

    def test_jour_de_semaine_incoherent_signale(self):
        # Le 6 janvier 2027 est un MERCREDI : le mail se trompe, on le dit.
        alerte = dm.jour_incoherent("Réunion le mardi 6 janvier 2027 à 18h30.", "2027-01-06")
        assert alerte == ("Le mail dit « mardi 6 janvier », mais le 6 janvier 2027 est un mercredi : "
                          "vérifiez la date avant d'enregistrer.")
        assert dm.jour_incoherent("Réunion le mercredi 6 janvier.", "2027-01-06") is None
        assert dm.jour_incoherent("Le Mardi 1er Décembre, puis le jeudi 3 décembre", "2026-12-03") is None, \
            "une autre date citée ne compte pas"
        assert dm.jour_incoherent("vendredi 3 decembre", "2026-12-03") is not None, "sans accent aussi"
        assert dm.jour_incoherent("mardi 6 janvier", None) is None and dm.jour_incoherent(None, "2027-01-06") is None

    def test_ligne_source(self):
        recu = datetime(2026, 12, 2, 23, 30, tzinfo=timezone.utc)      # 3 décembre à Paris
        assert dm.ligne_source("Rentrée", "Crèche", "d@lutins.test", recu) == \
            "Depuis le mail « Rentrée » de Crèche <d@lutins.test>, reçu le 03/12/2026."
        assert dm.ligne_source(None, None, None, None) == "Depuis le mail « (sans objet) » de expéditeur inconnu."
        assert dm.avec_source(None, "S") == "S" and dm.avec_source("Note", "S") == "Note\n\nS"


# ─── Proposition : IA simulée ─────────────────────────────────────────────────────────

ENTETES = {"de": "Crèche <d@lutins.test>", "objet": "Réunion de rentrée", "date": "2 déc.", "texte": "mardi 18h30"}


class TestProposer:
    @pytest.mark.asyncio
    async def test_l_ia_propose_et_voit_la_date_du_jour(self):
        vu = {}

        async def appel(cle, prompt, modele):
            vu.update(cle=cle, prompt=prompt)
            return '{"titre": "Réunion des parents", "date": "2026-12-08", "heure": "18:30"}'

        with patch("services.runtime_config.model_for", return_value="llama3.1:latest"):
            r = await dm.proposer(ENTETES, "rdv", objet="Réunion de rentrée", aujourd_hui=AUJ, appel=appel)
        assert r["ia"] is True and r["motif"] is None and r["proposition"]["jour"] == "2026-12-08"
        assert vu["cle"] == "mail.rdv" and "jeudi 03/12/2026" in vu["prompt"] and "mardi 18h30" in vu["prompt"]
        # « mardi 18h30 » ne cite pas de date : rien à signaler. Une date fausse dans le mail, si.
        faux_jour = {**ENTETES, "texte": "Rendez-vous le jeudi 8 décembre à 18h30"}     # le 8/12/2026 est un mardi
        with patch("services.runtime_config.model_for", return_value="llama3.1:latest"):
            r = await dm.proposer(faux_jour, "rdv", objet="x", aujourd_hui=AUJ, appel=appel)
        assert "est un mardi" in r["motif"]

    @pytest.mark.asyncio
    async def test_ia_muette_ou_sans_date_la_fenetre_s_ouvre_quand_meme(self):
        async def muette(*_a):
            raise TimeoutError

        async def sans_date(*_a):
            return '{"titre": "Réunion", "date": null}'

        with patch("services.runtime_config.model_for", return_value="llama3.1:latest"):
            r = await dm.proposer(ENTETES, "tache", objet="Réunion de rentrée", aujourd_hui=AUJ, appel=muette)
            assert r["ia"] is False and "n'a pas répondu" in r["motif"]
            assert r["proposition"]["titre"] == "Réunion de rentrée"
            r = await dm.proposer(ENTETES, "rdv", objet="x", aujourd_hui=AUJ, appel=sans_date)
            assert r["ia"] is True and "pas trouvé de date" in r["motif"] and r["proposition"]["titre"] == "Réunion"

    @pytest.mark.asyncio
    async def test_jamais_geco(self):
        async def interdit(*_a):
            raise AssertionError("un mail ne part jamais vers GECO")

        with patch("services.runtime_config.model_for", return_value="geco:modele"), \
                patch("services.ollama_service.est_geco", return_value=True):
            r = await dm.proposer(ENTETES, "rdv", objet="x", aujourd_hui=AUJ, appel=interdit)
        assert r["ia"] is False and "GECO" in r["motif"]

    @pytest.mark.asyncio
    async def test_quoi_inconnu(self):
        with pytest.raises(ValueError):
            await dm.proposer(ENTETES, "courses", objet="x")


# ─── Routes : proposer, puis créer depuis le mail ─────────────────────────────────────

async def _mail(db, u, uid=7) -> MailMessage:
    boite = await _boite(db, u)
    m = MailMessage(compte_id=boite.id, dossier="INBOX", uidvalidity=1, uid=uid, expediteur="direction@lutins.test",
                    expediteur_nom="Crèche Les Lutins", objet="Réunion de rentrée", lu=True, a_pj=False,
                    date=datetime(2026, 12, 2, 8, 0, tzinfo=timezone.utc))
    db.add(m)
    await db.flush()
    return m


def _connecte(app, u):
    from routers.dav import exiger_utilisateur as qui_dav
    from routers.mail import exiger_utilisateur as qui_mail
    app.dependency_overrides[qui_dav] = lambda: u
    app.dependency_overrides[qui_mail] = lambda: u


class TestRoutes:
    @pytest.mark.asyncio
    async def test_proposer_rdv_puis_creer_avec_le_lien(self, client, db_session, faux):
        app, c = client
        u = await _personne(db_session, "Camille")
        m = await _mail(db_session, u)
        compte = await _compte(db_session, u)
        await db_session.commit()
        _connecte(app, u)

        async def brut(_db, _c, _m):
            return MAIL

        async def appel(cle, prompt, modele):
            assert "18h30" in prompt and "Lutins" in prompt
            return '{"titre": "Réunion des parents", "date": "2026-12-08", "heure": "18:30", "lieu": "Salle des fêtes"}'

        with patch("routers.mail_depuis._brut", brut), patch.object(dm, "_appel_ollama", appel), \
                patch("services.runtime_config.model_for", return_value="llama3.1:latest"):
            r = await c.post(f"/api/mail/messages/{m.id}/proposer", json={"quoi": "rdv"})
            assert (await c.post(f"/api/mail/messages/{m.id}/proposer", json={"quoi": "courses"})).status_code == 422
        assert r.status_code == 200, r.text
        p = r.json()["proposition"]
        assert (p["titre"], p["jour"], p["heure"], p["heure_fin"]) == ("Réunion des parents", "2026-12-08", "18:30", "19:30")
        assert p["note"].startswith("Depuis le mail « Réunion de rentrée » de Crèche Les Lutins <direction@lutins.test>")
        assert r.json()["mail"]["id"] == str(m.id)
        assert not any("Réunion des parents" in v for _e, v in faux.dav.values()), "proposer ne crée rien"

        # Création, avec le lien vers le mail.
        src = await c.post("/api/agenda/sources/caldav", json={"dav_compte_id": str(compte.id), "url": AGENDA})
        assert src.status_code == 201, src.text
        cree = await c.post("/api/agenda/evenements", json={
            "titre": p["titre"], "debut": "2026-12-08T18:30:00+01:00", "fin": "2026-12-08T19:30:00+01:00",
            "lieu": p["lieu"], "description": p["note"], "mail_id": str(m.id)})
        assert cree.status_code == 201, cree.text
        assert cree.json()["mail"] == {"mail_id": str(m.id), "objet": "Réunion de rentrée", "propose": False,
                                       "expediteur": "direction@lutins.test", "expediteur_nom": "Crèche Les Lutins"}
        ics = next(v for _e, v in faux.dav.values() if "Réunion des parents" in v)
        assert "Depuis le mail" in ics, "la note dit d'où vient le RDV, même sur le téléphone"
        evs = (await c.get("/api/agenda/evenements", params={"debut": "2026-12-01T00:00:00+01:00",
                                                             "fin": "2027-01-01T00:00:00+01:00"})).json()["evenements"]
        assert next(e for e in evs if e["titre"] == "Réunion des parents")["mail"]["mail_id"] == str(m.id)
        # La liste des mails le signale.
        assert (await c.get("/api/mail/messages")).json()["messages"][0]["liens"] == ["rdv"]

    @pytest.mark.asyncio
    async def test_tache_depuis_un_mail_et_cloisonnement(self, client, db_session, faux):
        app, c = client
        u = await _personne(db_session, "Camille")
        m = await _mail(db_session, u)
        m_autre = await _mail(db_session, await _personne(db_session, "Dominique"), uid=8)
        compte = await _compte(db_session, u)
        await db_session.commit()
        _connecte(app, u)
        assert (await c.post("/api/taches/listes", json={"dav_compte_id": str(compte.id), "url": LISTE})).status_code == 201

        r = await c.post("/api/taches", json={"titre": "Répondre à la crèche", "echeance": "2026-12-05", "priorite": 1,
                                              "mail_id": str(m.id)})
        assert r.status_code == 201, r.text
        assert r.json()["mail"]["objet"] == "Réunion de rentrée"
        taches = {x["titre"]: x for x in (await c.get("/api/taches")).json()["taches"]}
        assert taches["Répondre à la crèche"]["mail"]["mail_id"] == str(m.id)
        assert taches["Pain"]["mail"] is None, "une tâche sans mail n'a pas de lien"

        # Le mail d'un autre, ou un identifiant illisible : refusé AVANT toute écriture sur le serveur.
        avant = len(faux.dav)
        assert (await c.post("/api/taches", json={"titre": "Espionner", "mail_id": str(m_autre.id)})).status_code == 404
        assert (await c.post("/api/taches", json={"titre": "x", "mail_id": "pas-un-uuid"})).status_code == 404
        assert len(faux.dav) == avant

        # Le mail sort du cache : le lien reste lisible, sans identifiant.
        await db_session.delete(m)
        await db_session.commit()
        db_session.expire_all()
        lien = (await db_session.execute(select(MailLien))).scalars().one()
        assert lien.objet == "Réunion de rentrée" and lien.quoi == "tache"
