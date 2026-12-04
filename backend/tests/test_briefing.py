"""
Briefing « tasse de café » (plan mails/agenda, D8, 27/11/2026)
==============================================================
Acceptation du plan : le briefing ne cite que des éléments RÉELS (base vide → « rien de prévu », l'IA
n'est même pas appelée ; une heure absente des faits → la liste sans IA) ; IA indisponible → liste
brute, jamais d'écran vide ; jamais GECO ; Home Assistant lit le texte avec un jeton PERSONNEL (et
seulement le sien) ; préparation vers 6 h. Données FICTIVES.
"""
import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from models.agenda import AgendaEvenement, AgendaSource
from models.auth import Utilisateur
from models.briefing import Briefing
from models.dav import DavCompte
from models.job import Job
from models.mail import MailCompte, MailMessage
from models.taches import Tache, TacheListe
from services import briefing as br
from services import crypto, rappels_vocaux as rv

yaml = pytest.importorskip("yaml")

AUJ = date(2026, 11, 27)            # un vendredi
LISTE = "https://dav.exemple.test/caldav/maison/"


def _faits(**kw) -> br.Faits:
    return br.Faits(jour=AUJ, **kw)


class TestListeEtGardeFous:
    def test_rien_de_prevu(self):
        t = br.liste_brute(_faits())
        assert "vendredi 27 novembre" in t and br.RIEN in t
        assert br.sources(_faits()) == []

    def test_phrases_des_faits(self):
        f = _faits(rdv=[(None, "Congés", None), ("09:30", "Dentiste", "Cabinet du centre")],
                   anniversaires=["Dominique (40 ans)"], taches_jour=["Pain"], taches_retard=[("Gîte", 2)],
                   mails=[("Banque", "Échéance de prêt")], mails_reste=2, jalons=[(1, "Échographie", "Devenir parent")])
        t = br.liste_brute(f)
        assert "toute la journée : Congés" in t and "à 9 h 30 : Dentiste (Cabinet du centre)" in t
        assert "Anniversaire : Dominique (40 ans)." in t and "Tâches du jour : Pain." in t
        assert "Gîte (depuis 2 jours)" in t and "3 mails prioritaires" in t and "et 2 autres" in t
        assert f"{br.PREFIXE_FOYER} demain, Échographie (dossier Devenir parent)" in t
        assert [s["type"] for s in br.sources(f)] == ["rdv", "rdv", "anniversaire", "tache", "tache", "mail", "jalon"]

    def test_heure_inventee_refusee(self):
        liste = br.liste_brute(_faits(rdv=[("09:30", "Dentiste", None)]))
        ok, motif = br.verifier_ia("Bonjour ! Ce matin, dentiste à 9 h 30. Bonne journée !", liste)
        assert ok and motif is None
        ok, motif = br.verifier_ia("Bonjour ! Dentiste à 9 h 30, puis réunion à 14h. Bonne journée !", liste)
        assert ok is None and "heure absente" in motif
        assert br.verifier_ia("", liste) == (None, "l'IA n'a rien répondu")
        assert br.verifier_ia("x" * (br.TEXTE_MAX + 1), liste)[1] == "réponse de l'IA trop longue"
        # Le Markdown ne se lit pas à voix haute : retiré.
        assert br.verifier_ia("## Briefing\n- **Dentiste** à 9 h 30, pense à partir tôt.", liste)[0] == \
            "Briefing\nDentiste à 9 h 30, pense à partir tôt."

    def test_un_jalon_du_foyer_n_est_jamais_attribue_a_la_personne(self):
        """29/11/2026, briefing de Thomas : « tu devras passer le 5ème examen prénatal pour ta grossesse »."""
        f = _faits(rdv=[("09:30", "Dentiste", None)], jalons=[(3, "5e examen prénatal", "Devenir parent")],
                   titulaire="Thomas")
        liste = br.liste_brute(f)
        assert "Pour le foyer (personne concernée non précisée) : dans 3 jours, 5e examen prénatal" in liste
        # La réponse réellement servie en prod : refusée, c'est la liste qui sera lue.
        ok, motif = br.verifier_ia("Bonjour ! Mais rappel, dans 3 jours, tu devras passer le 5ème examen "
                                   "prénatal pour ta grossesse. Bonne journée !", liste, f)
        assert ok is None and "5e examen prénatal" in motif
        assert br.verifier_ia("Bonjour ! Dans 3 jours, ton examen prénatal.", liste, f)[0] is None
        # Dit pour le foyer, sans deviner de qui : accepté, et le tutoiement reste permis pour SES rendez-vous.
        ok, _ = br.verifier_ia("Bonjour ! Tu as le dentiste à 9 h 30. Pour le foyer, dossier Devenir parent : "
                               "dans 3 jours, le 5e examen prénatal.", liste, f)
        assert ok

    def test_un_jalon_dit_qui_il_concerne(self):
        """Réglage « concerne » d'un jalon : « Pour Mlb : … », le sien sous « Dossiers : », le reste au foyer."""
        f = _faits(jalons=[(3, "5e examen prénatal", "Devenir parent", "Mlb"),
                           (2, "Déclaration CAF", "Devenir parent", "thomas"),
                           (5, "Choisir la crèche", "Devenir parent", None)], titulaire="Thomas Clément")
        liste = br.liste_brute(f)
        assert "Pour Mlb : dans 3 jours, 5e examen prénatal (dossier Devenir parent)." in liste
        assert "Dossiers : dans 2 jours, Déclaration CAF (dossier Devenir parent)." in liste
        assert f"{br.PREFIXE_FOYER} dans 5 jours, Choisir la crèche" in liste
        s = {x["titre"]: x for x in br.sources(f)}
        assert (s["5e examen prénatal"]["concerne"], s["5e examen prénatal"]["personne"]) == ("autre", "Mlb")
        assert s["Déclaration CAF"]["concerne"] == "titulaire" and s["Choisir la crèche"]["concerne"] == "inconnue"
        # Tutoyer pour l'examen de Mlb : refusé ; pour SA déclaration CAF : permis ; Mlb à la 3e personne : accepté.
        assert "de Mlb" in br.verifier_ia("Bonjour ! Dans 3 jours, tu as ton 5e examen prénatal.", liste, f)[1]
        assert br.verifier_ia("Bonjour ! Dans 2 jours, pense à ta déclaration CAF.", liste, f)[0]
        assert br.verifier_ia("Bonjour ! Dans 3 jours, Mlb a son 5e examen prénatal.", liste, f)[0]

    def test_briefing_du_foyer(self):
        """Compte HA « famille » : les seules échéances des dossiers, sans tutoyer, la famille ou la personne nommée."""
        jalons = [(0, "Déclaration CAF", "Devenir parent", None), (3, "5e examen prénatal", "Devenir parent", "Mlb")]
        texte = br.liste_foyer(AUJ, jalons)
        assert texte.startswith("Bonjour la famille ! Nous sommes vendredi 27 novembre.")
        assert "Pour la famille : aujourd'hui, Déclaration CAF (dossier Devenir parent)." in texte
        assert "Pour Mlb : dans 3 jours, 5e examen prénatal (dossier Devenir parent)." in texte
        assert " tu " not in f" {texte.lower()} " and "Dossiers :" not in texte
        assert br.liste_foyer(AUJ, []).endswith(br.RIEN_FOYER)

    def test_le_titulaire_se_reconnait_prudemment(self):
        assert br.est_titulaire("Thomas", "Thomas Clément") and br.est_titulaire("thomas clément", "Thomas Clément")
        assert not br.est_titulaire("Mlb", "Thomas Clément") and not br.est_titulaire(None, "Thomas")
        assert not br.est_titulaire("Thomas", None)                 # titulaire inconnu : jamais « tu »

    def test_la_meteo_n_est_pas_connue(self):
        """28/11/2026 : « profite de ce samedi ensoleillé » — le briefing ne reçoit aucune météo."""
        liste = br.liste_brute(_faits(taches_jour=["Pain"]))
        assert br.verifier_ia("Bonjour ! Pense au pain. Profite de ce samedi ensoleillé !", liste)[1] == \
            "l'IA parlait de la météo, qu'elle ne connaît pas"

    def test_chaque_element_dit_a_qui_il_se_rapporte(self):
        f = _faits(rdv=[("09:30", "Dentiste", None)], anniversaires=["Dominique"], taches_retard=[("Gîte", 2)],
                   mails=[("Banque", "Prêt")], jalons=[(3, "5e examen prénatal", "Devenir parent")], titulaire="Thomas")
        s = {x["titre"]: x for x in br.sources(f)}
        assert (s["Dentiste"]["concerne"], s["Dentiste"]["personne"], s["Dentiste"]["date"]) == \
            ("titulaire", "Thomas", "2026-11-27")
        assert (s["Dominique"]["concerne"], s["Dominique"]["personne"]) == ("autre", "Dominique")
        assert s["Gîte"]["date"] == "2026-11-25" and s["Prêt"]["date"] is None
        jalon = s["5e examen prénatal"]
        assert (jalon["concerne"], jalon["personne"], jalon["date"]) == ("inconnue", None, "2026-11-30")
        # Ce que reçoit Home Assistant.
        assert br.element_voix(jalon) == {"type": "jalon", "titre": "5e examen prénatal", "concerne": "inconnue",
                                          "personne": None, "date": "2026-11-30", "source": "dossier Devenir parent"}
        assert br.element_voix(s["Prêt"])["source"] == "mails (de Banque)"
        # Un briefing rangé avant le 29/11 n'a pas ces champs : personne « inconnue », jamais supposée.
        assert br.element_voix({"type": "rdv", "titre": "Dentiste", "detail": "09:30"})["concerne"] == "inconnue"

    def test_matin(self):
        assert not br.matin_du(datetime(2026, 11, 27, 4, 59, tzinfo=UTC))      # 5 h 59 à Paris
        assert br.matin_du(datetime(2026, 11, 27, 5, 0, tzinfo=UTC))           # 6 h
        assert not br.matin_du(datetime(2026, 11, 27, 11, 0, tzinfo=UTC))      # midi


# ─── Base ─────────────────────────────────────────────────────────────────────────────

async def _personne(db, nom) -> Utilisateur:
    u = Utilisateur(emetteur="test", sub=str(uuid.uuid4()), nom=nom, role="utilisateur")
    db.add(u)
    await db.flush()
    return u


async def _journee(db, qui, *, mail_traite=False, jour=AUJ):
    """Un RDV à 9 h 30 (Paris), un RDV le lendemain, une tâche du jour, une en retard, un mail prioritaire."""
    s = AgendaSource(utilisateur_id=qui.id, type="ics", libelle="Perso")
    db.add(s)
    c = DavCompte(utilisateur_id=qui.id, libelle="Synology", url_caldav="https://dav.exemple.test/caldav/",
                  identifiant="camille", secret_chiffre=crypto.encrypt("mdp-fictif"), tls_verifier=True, collections=[])
    db.add(c)
    await db.flush()
    for titre, debut in (("Dentiste", datetime(jour.year, jour.month, jour.day, 8, 30, tzinfo=UTC)),
                         ("Demain", datetime(jour.year, jour.month, jour.day, 8, 30, tzinfo=UTC) + timedelta(days=1))):
        db.add(AgendaEvenement(source_id=s.id, utilisateur_id=qui.id, titre=titre, debut=debut,
                               fin=debut + timedelta(hours=1), lieu="Cabinet du centre"))
    li = TacheListe(utilisateur_id=qui.id, dav_compte_id=c.id, url=LISTE, libelle="Maison", defaut=True)
    db.add(li)
    await db.flush()
    for titre, j in (("Pain", jour), ("Gîte", jour - timedelta(days=2))):
        db.add(Tache(liste_id=li.id, utilisateur_id=qui.id, href=LISTE + titre, titre=titre,
                     echeance=datetime(j.year, j.month, j.day, tzinfo=UTC), echeance_journee=True))
    m = MailCompte(utilisateur_id=qui.id, libelle="Perso", adresse="camille@exemple.test",
                   imap_hote="imap.exemple.test", identifiant="camille")
    db.add(m)
    await db.flush()
    veille = datetime(jour.year, jour.month, jour.day, tzinfo=UTC) - timedelta(hours=6)
    db.add(MailMessage(compte_id=m.id, dossier="INBOX", uidvalidity=1, uid=1, expediteur="banque@exemple.test",
                       expediteur_nom="Banque", objet="Échéance de prêt", categorie="prioritaire",
                       date=veille, statut="traite" if mail_traite else None))
    db.add(MailMessage(compte_id=m.id, dossier="INBOX", uidvalidity=1, uid=2, expediteur="info@exemple.test",
                       objet="Lettre d'info", categorie="lettres_info", date=veille))
    await db.commit()


@pytest.fixture
def modele(monkeypatch):
    from services import runtime_config
    monkeypatch.setattr(runtime_config, "model_for", lambda usage: "modele-local:fictif")


class TestGeneration:
    @pytest.mark.asyncio
    async def test_base_vide_rien_de_prevu_sans_ia(self, db_session, modele):
        u = await _personne(db_session, "Camille")
        appels = []

        async def ia(prompt, m):
            appels.append(prompt)
            return "Tu as un rendez-vous à 10 h."

        b = await br.generer(db_session, u.id, AUJ, appel=ia)
        assert b.par == "liste" and br.RIEN in b.texte and appels == [] and b.repli == "rien à résumer"

    @pytest.mark.asyncio
    async def test_faits_reels_et_ia(self, db_session, modele):
        u = await _personne(db_session, "Camille")
        await _journee(db_session, u)
        f = await br.collecter(db_session, u.id, AUJ)
        assert f.rdv == [("09:30", "Dentiste", "Cabinet du centre")]          # « Demain » n'est pas aujourd'hui
        assert f.taches_jour == ["Pain"] and f.taches_retard == [("Gîte", 2)]
        assert f.mails == [("Banque", "Échéance de prêt")]                     # pas la lettre d'info

        recus = []

        async def ia(prompt, m):
            recus.append((prompt, m))
            return "Bonjour Camille ! Dentiste à 9 h 30 au cabinet du centre, du pain à acheter."

        b = await br.generer(db_session, u.id, AUJ, appel=ia)
        assert b.par == "ia" and b.modele == "modele-local:fictif" and "9 h 30" in b.texte
        assert "Dentiste" in recus[0][0] and "vendredi 27 novembre" in recus[0][0]

        async def menteuse(prompt, m):
            return "Bonjour ! Dentiste à 9 h 30 puis rendez-vous chez le notaire à 15 h."

        # Régénérer remplace le briefing du jour, sans doublon ; l'heure inventée fait servir la liste.
        b = await br.generer(db_session, u.id, AUJ, appel=menteuse)
        assert b.par == "liste" and "notaire" not in b.texte and "heure absente" in b.repli
        assert len((await db_session.execute(select(Briefing))).scalars().all()) == 1

    @pytest.mark.asyncio
    async def test_ia_indisponible_ou_geco(self, db_session, monkeypatch):
        from services import runtime_config
        u = await _personne(db_session, "Camille")
        await _journee(db_session, u, mail_traite=True)

        async def panne(prompt, m):
            raise ConnectionError("Ollama injoignable")

        monkeypatch.setattr(runtime_config, "model_for", lambda usage: "modele-local:fictif")
        b = await br.generer(db_session, u.id, AUJ, appel=panne)
        assert b.par == "liste" and b.repli == "IA indisponible" and "Dentiste" in b.texte
        assert "Échéance de prêt" not in b.texte                                # mail traité : plus cité

        appels = []

        async def ia(prompt, m):
            appels.append(m)
            return "Bonjour ! Dentiste à 9 h 30."

        monkeypatch.setattr(runtime_config, "model_for", lambda usage: "GECO/modele-distant")
        b = await br.generer(db_session, u.id, AUJ, appel=ia)
        assert appels == [] and b.par == "liste" and "GECO" in b.repli

    @pytest.mark.asyncio
    async def test_preparation_du_matin(self, db_session):
        camille, dominique = await _personne(db_session, "Camille"), await _personne(db_session, "Dominique")
        await _personne(db_session, "Sans rien")
        await _journee(db_session, camille)
        db_session.add(AgendaSource(utilisateur_id=dominique.id, type="ics", libelle="Perso"))
        db_session.add(Briefing(utilisateur_id=dominique.id, jour=AUJ, texte="déjà prêt", liste="déjà prêt"))
        await db_session.commit()
        assert await br.preparer_matin(db_session, datetime(2026, 11, 27, 3, 0, tzinfo=UTC)) == 0     # 4 h
        assert await br.preparer_matin(db_session, datetime(2026, 11, 27, 5, 10, tzinfo=UTC)) == 1    # 6 h 10
        assert await br.preparer_matin(db_session, datetime(2026, 11, 27, 6, 10, tzinfo=UTC)) == 0    # déjà en file
        [job] = (await db_session.execute(select(Job).where(Job.type == br.TYPE_JOB))).scalars().all()
        assert job.parametres["utilisateur_id"] == str(camille.id)


# ─── Home Assistant : automatisation ──────────────────────────────────────────────────

REGLAGES = {"calendrier": None, "personne": "person.camille", "mode": "satellite",
            "cible": "assist_satellite.salon", "tts": None}


class TestAutomatisationBriefing:
    def test_au_premier_mouvement(self):
        r = rv.automatisation_briefing(REGLAGES, base="https://ged.exemple.test", nom="Camille Dupont",
                                       capteur="binary_sensor.mouvement_cuisine")
        assert r["commande"] == "matotheque_briefing_camille_dupont"
        assert r["secrets"].startswith('matotheque_briefing_camille_dupont: "Bearer ')
        conf = yaml.safe_load(r["configuration"].replace("!secret ", ""))
        cmd = conf["rest_command"]["matotheque_briefing_camille_dupont"]
        assert cmd["url"] == "https://ged.exemple.test/api/briefing/voix" and cmd["method"] == "GET"
        a = yaml.safe_load(r["automatisation"])
        assert a["trigger"] == [{"platform": "state", "entity_id": "binary_sensor.mouvement_cuisine", "to": "on"}]
        presence, fenetre, une_fois = a["condition"]
        assert presence == {"condition": "state", "entity_id": "person.camille", "state": "home"}
        assert fenetre == {"condition": "time", "after": "06:00:00", "before": "11:00:00"}
        assert "last_triggered" in une_fois["value_template"]
        appel, controle, annonce = a["action"]
        assert appel == {"service": "rest_command.matotheque_briefing_camille_dupont", "response_variable": "briefing"}
        assert "200" in controle["value_template"]
        assert annonce["service"] == "assist_satellite.announce"
        assert "briefing['content']['texte']" in annonce["data"]["message"]

    def test_heure_fixe_et_enceinte(self):
        r = rv.automatisation_briefing({**REGLAGES, "mode": "tts", "cible": "media_player.cuisine", "tts": "tts.piper"},
                                       base="http://192.168.1.10:3003", heure="07:15")
        a = yaml.safe_load(r["automatisation"])
        assert a["trigger"] == [{"platform": "time", "at": "07:15:00"}] and len(a["condition"]) == 1
        assert a["action"][2]["service"] == "tts.speak" and r["commande"] == "matotheque_briefing"

    def test_refus(self):
        with pytest.raises(ValueError, match="la personne"):
            rv.automatisation_briefing({**REGLAGES, "personne": None}, base="https://ged.exemple.test")
        with pytest.raises(ValueError, match="Adresse"):
            rv.automatisation_briefing(REGLAGES, base="javascript:alert(1)")
        with pytest.raises(ValueError, match="Capteur"):
            rv.automatisation_briefing(REGLAGES, base="https://ged.exemple.test", capteur="light.salon")

    def test_capteurs_de_mouvement(self):
        e = rv.analyser_entites([
            {"entity_id": "binary_sensor.mouvement", "state": "off", "attributes": {"device_class": "motion"}},
            {"entity_id": "binary_sensor.porte", "state": "off", "attributes": {"device_class": "door"}}])
        assert [x["entity_id"] for x in e["capteurs"]] == ["binary_sensor.mouvement"]


# ─── Routes ───────────────────────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def client(db_session):
    from database import get_db
    from main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    yield app, AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()


def _en_tant_que(app, qui):
    from routers.dav import exiger_utilisateur
    app.dependency_overrides[exiger_utilisateur] = lambda: qui


class TestRoutes:
    @pytest.mark.asyncio
    async def test_briefing_et_jeton_personnel(self, client, db_session):
        app, c = client
        aujourdhui = datetime.now(br.FUSEAU).date()
        camille, dominique = await _personne(db_session, "Camille"), await _personne(db_session, "Dominique")
        await _journee(db_session, camille, jour=aujourdhui)
        _en_tant_que(app, camille)
        r = (await c.get("/api/assistant/briefing")).json()
        assert r["par"] == "liste" and r["en_cours"] is False and r["cree_le"] is None
        assert "Pain" in r["texte"] and {s["type"] for s in r["sources"]} >= {"tache", "mail"}
        r = (await c.post("/api/assistant/briefing")).json()
        assert r["en_cours"] and r["job_id"]
        assert (await c.post("/api/assistant/briefing")).json()["job_id"] is None          # déjà en file
        assert (await c.get("/api/assistant/briefing")).json()["en_cours"] is True

        # Sans jeton, ou un faux : 401.
        assert (await c.get("/api/briefing/voix")).status_code == 401
        assert (await c.get("/api/briefing/voix",
                            headers={"Authorization": "Bearer brf_faux"})).status_code == 401
        assert (await c.get("/api/assistant/briefing/acces")).json()["actif"] is False
        jeton = (await c.post("/api/assistant/briefing/acces")).json()["jeton"]
        db_session.add(Briefing(utilisateur_id=camille.id, jour=aujourdhui,
                                texte="Bonjour Camille, dentiste à 9 h 30.", liste="…", par="ia"))
        db_session.add(Briefing(utilisateur_id=dominique.id, jour=aujourdhui, texte="Bonjour Dominique.", liste="…"))
        await db_session.commit()
        r = await c.get("/api/briefing/voix", headers={"Authorization": f"Bearer {jeton}"})
        assert r.status_code == 200 and r.json()["texte"] == "Bonjour Camille, dentiste à 9 h 30."
        assert r.json()["elements"] == []                      # rangé sans sources : rien à contrôler
        etat = (await c.get("/api/assistant/briefing/acces")).json()
        assert etat["actif"] and etat["utilise_le"]
        # Un nouveau jeton remplace l'ancien ; révoqué, plus rien.
        nouveau = (await c.post("/api/assistant/briefing/acces")).json()["jeton"]
        assert (await c.get("/api/briefing/voix",
                            headers={"Authorization": f"Bearer {jeton}"})).status_code == 401
        assert (await c.delete("/api/assistant/briefing/acces")).json() == {"actif": False}
        assert (await c.get("/api/briefing/voix",
                            headers={"Authorization": f"Bearer {nouveau}"})).status_code == 401

    @pytest.mark.asyncio
    async def test_briefing_du_foyer_avec_le_jeton_d_un_membre(self, client, db_session, monkeypatch):
        """`/briefing/foyer` : n'importe quel jeton de membre, et RIEN de ses données (ni tâche, ni mail)."""
        app, c = client
        aujourdhui = datetime.now(br.FUSEAU).date()
        camille = await _personne(db_session, "Camille")
        await _journee(db_session, camille, jour=aujourdhui)          # tâches + mail de Camille : à ne pas lire
        _en_tant_que(app, camille)
        assert (await c.get("/api/briefing/foyer")).status_code == 401
        assert (await c.get("/api/briefing/foyer", headers={"Authorization": "Bearer brf_faux"})).status_code == 401
        jeton = (await c.post("/api/assistant/briefing/acces")).json()["jeton"]

        async def jalons(db, jour):
            return [(2, "Choisir la crèche", "Devenir parent", None), (4, "Visite PMI", "Devenir parent", "Camille")]
        monkeypatch.setattr(br, "jalons_semaine", jalons)
        r = await c.get("/api/briefing/foyer", headers={"Authorization": f"Bearer {jeton}"})
        assert r.status_code == 200
        b = r.json()
        assert b["par"] == "liste" and b["jour"] == aujourdhui.isoformat()
        assert "Pour la famille : dans 2 jours, Choisir la crèche" in b["texte"]
        assert "Pour Camille : dans 4 jours, Visite PMI" in b["texte"]
        assert "Pain" not in b["texte"] and "mail" not in b["texte"].lower()
        assert {e["type"] for e in b["elements"]} == {"jalon"}
        e = {x["titre"]: x for x in b["elements"]}
        assert (e["Choisir la crèche"]["concerne"], e["Choisir la crèche"]["personne"]) == ("inconnue", None)
        assert (e["Visite PMI"]["concerne"], e["Visite PMI"]["personne"]) == ("autre", "Camille")
        assert e["Visite PMI"]["date"] == (aujourdhui + timedelta(days=4)).isoformat()
        assert (await c.get("/api/assistant/briefing/acces")).json()["utilise_le"]

    @pytest.mark.asyncio
    async def test_configuration_home_assistant(self, client, db_session):
        from models.rappels import RappelVocal
        app, c = client
        camille = await _personne(db_session, "Camille")
        await db_session.commit()
        _en_tant_que(app, camille)
        q = {"base": "https://ged.exemple.test", "heure": "07:30"}
        r = await c.get("/api/assistant/briefing/home-assistant", params=q)
        assert r.status_code == 422 and "rappels vocaux" in r.json()["detail"]
        db_session.add(RappelVocal(utilisateur_id=camille.id, personne="person.camille", mode="satellite",
                                   cible="assist_satellite.salon"))
        await db_session.commit()
        r = (await c.get("/api/assistant/briefing/home-assistant", params=q)).json()
        assert r["commande"] == "matotheque_briefing_camille" and "07:30:00" in r["automatisation"]
