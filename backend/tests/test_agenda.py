"""
Agenda unique (plan mails/agenda, D5, 26/11/2026)
=================================================
iCalendar : fuseaux (IANA, Windows, UTC), journées entières, durée, répétitions (RRULE / UNTIL / EXDATE),
occurrence déplacée (RECURRENCE-ID), annulation, rappels ignorés ; écriture d'un RDV relue telle quelle.
Routes contre un FAUX abonnement iCal et un FAUX serveur CalDAV : ajout vérifié (rien d'enregistré si
l'adresse n'est pas un agenda), adresse secrète jamais rendue, vue unique, RDV créé sur le serveur de
l'agenda Matothèque, abonnements en lecture seule, retrait sans rien effacer chez le fournisseur,
cloisonnement. Agendas FICTIFS.
"""
import uuid
from datetime import date, datetime, timezone
from xml.sax.saxutils import escape

import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from models.agenda import AgendaEvenement, AgendaSource
from models.auth import Utilisateur
from models.dav import DavCompte
from services import crypto
from services.agenda import anniversaires, ical, jalons, synchro
from services.dav import carnet

UTC = timezone.utc
NOV = (datetime(2026, 11, 1, tzinfo=UTC), datetime(2026, 12, 31, tzinfo=UTC))


def _cal(*vevents: str) -> str:
    return "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n" + "".join(vevents) + "END:VCALENDAR\r\n"


def _ev(*lignes: str) -> str:
    return "BEGIN:VEVENT\r\n" + "".join(x + "\r\n" for x in lignes) + "END:VEVENT\r\n"


# ─── iCalendar ────────────────────────────────────────────────────────────────────────

class TestIcal:
    def test_fuseau_paris_et_lieu(self):
        o = ical.occurrences(_cal(_ev("UID:a", "DTSTART;TZID=Europe/Paris:20261126T090000",
                                      "DTEND;TZID=Europe/Paris:20261126T103000", "SUMMARY:Réunion\\, chantier",
                                      "LOCATION:Mairie", "BEGIN:VALARM", "TRIGGER:-PT15M", "END:VALARM")), *NOV)
        assert len(o) == 1
        assert o[0]["debut"] == datetime(2026, 11, 26, 8, 0, tzinfo=UTC)   # 9 h à Paris = 8 h UTC en hiver
        assert o[0]["fin"] == datetime(2026, 11, 26, 9, 30, tzinfo=UTC)
        assert o[0]["titre"] == "Réunion, chantier" and o[0]["lieu"] == "Mairie" and not o[0]["journee"]

    def test_journee_entiere_et_duree(self):
        o = ical.occurrences(_cal(
            _ev("UID:b", "DTSTART;VALUE=DATE:20261224", "DTEND;VALUE=DATE:20261226", "SUMMARY:Noël"),
            _ev("UID:c", "DTSTART:20261127T130000Z", "DURATION:PT1H30M", "SUMMARY:Dentiste"),
            _ev("UID:d", "DTSTART;TZID=Romance Standard Time:20261128T100000", "SUMMARY:Outlook"),
        ), *NOV)
        noel = next(x for x in o if x["uid"] == "b")
        assert noel["journee"] and noel["debut"] == datetime(2026, 12, 24, tzinfo=UTC)
        assert noel["fin"] == datetime(2026, 12, 26, tzinfo=UTC)
        dentiste = next(x for x in o if x["uid"] == "c")
        assert dentiste["fin"] == datetime(2026, 11, 27, 14, 30, tzinfo=UTC)
        assert next(x for x in o if x["uid"] == "d")["debut"] == datetime(2026, 11, 28, 9, 0, tzinfo=UTC)

    def test_repetition_exception_deplacement_annulation(self):
        o = ical.occurrences(_cal(
            _ev("UID:r", "DTSTART;TZID=Europe/Paris:20261102T180000", "DTEND;TZID=Europe/Paris:20261102T190000",
                "RRULE:FREQ=WEEKLY;UNTIL=20261130", "EXDATE;TZID=Europe/Paris:20261109T180000", "SUMMARY:Sport"),
            _ev("UID:r", "RECURRENCE-ID;TZID=Europe/Paris:20261116T180000",
                "DTSTART;TZID=Europe/Paris:20261117T190000", "DTEND;TZID=Europe/Paris:20261117T200000",
                "SUMMARY:Sport (déplacé)"),
            _ev("UID:x", "DTSTART:20261120T100000Z", "STATUS:CANCELLED", "SUMMARY:Annulé"),
        ), *NOV)
        sport = [(x["debut"].day, x["titre"]) for x in o if x["uid"] == "r"]
        # 2, (9 exclu), 16 → déplacé au 17, 23, 30 (UNTIL date seule, inclus)
        assert sport == [(2, "Sport"), (17, "Sport (déplacé)"), (23, "Sport"), (30, "Sport")]
        assert all(x["recurrent"] for x in o if x["uid"] == "r")
        assert not any(x["uid"] == "x" for x in o)

    def test_repetition_journee_et_fenetre(self):
        o = ical.occurrences(_cal(_ev("UID:anniv", "DTSTART;VALUE=DATE:19900315", "RRULE:FREQ=YEARLY",
                                      "SUMMARY:Anniversaire")),
                             datetime(2026, 1, 1, tzinfo=UTC), datetime(2028, 1, 1, tzinfo=UTC))
        assert [x["debut"].date() for x in o] == [date(2026, 3, 15), date(2027, 3, 15)]
        assert all(x["journee"] for x in o)

    def test_pas_un_agenda(self):
        with pytest.raises(ical.ErreurIcal):
            ical.occurrences("<html>connexion</html>", *NOV)

    def test_ecrire_puis_relire(self):
        texte, uid = ical.creer_evenement(titre="RDV notaire; signature", debut=datetime(2026, 12, 3, 14, tzinfo=UTC),
                                          fin=datetime(2026, 12, 3, 15, tzinfo=UTC), lieu="Étude, centre-ville",
                                          description="Apporter\nles papiers")
        o = ical.occurrences(texte, *NOV)[0]
        assert (o["uid"], o["titre"], o["lieu"]) == (uid, "RDV notaire; signature", "Étude, centre-ville")
        assert o["description"] == "Apporter\nles papiers" and o["debut"].hour == 14
        texte2, _ = ical.creer_evenement(titre="Vacances", debut=date(2026, 12, 20), fin=date(2027, 1, 4))
        o2 = ical.occurrences(texte2, *NOV)[0]
        assert o2["journee"] and o2["fin"] == datetime(2027, 1, 4, tzinfo=UTC)


# ─── Faux serveurs ────────────────────────────────────────────────────────────────────

ICS_URL = "https://calendar.exemple.test/ical/secret123/basic.ics"
AGENDA = "https://dav.exemple.test/caldav/camille/perso/"
ICS_GMAIL = _cal(_ev("UID:g1", "DTSTART:20261201T090000Z", "DTEND:20261201T100000Z", "SUMMARY:Réunion Gmail"))


class Faux:
    def __init__(self):
        self.ics = {ICS_URL: ICS_GMAIL, "https://calendar.exemple.test/page.html": "<html>pas un agenda</html>"}
        self.dav: dict[str, tuple[str, str]] = {
            AGENDA + "a.ics": ('"e1"', _cal(_ev("UID:s1", "DTSTART:20261202T080000Z", "DTEND:20261202T090000Z",
                                                "SUMMARY:Synology")))}
        self.n = 1
        self.requetes: list[tuple[str, str]] = []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        url = str(req.url)
        self.requetes.append((req.method, url))
        if req.method == "GET":
            if url in self.dav:
                return httpx.Response(200, text=self.dav[url][1], headers={"ETag": self.dav[url][0]})
            return httpx.Response(200, text=self.ics[url]) if url in self.ics else httpx.Response(404)
        if req.method == "REPORT":
            reps = "".join(
                f"<d:response><d:href>{escape(h.replace('https://dav.exemple.test', ''))}</d:href><d:propstat><d:prop>"
                f"<d:getetag>{escape(e)}</d:getetag><c:calendar-data>{escape(v)}</c:calendar-data></d:prop>"
                "<d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>"
                for h, (e, v) in self.dav.items())
            return httpx.Response(207, content=('<?xml version="1.0"?><d:multistatus xmlns:d="DAV:" '
                                                f'xmlns:c="urn:ietf:params:xml:ns:caldav">{reps}</d:multistatus>').encode())
        if req.method == "PUT":
            if req.headers.get("If-None-Match") == "*" and url in self.dav:
                return httpx.Response(412)
            si = req.headers.get("If-Match")
            if si and si != "*" and (url not in self.dav or self.dav[url][0] != si):
                return httpx.Response(412)
            self.n += 1
            self.dav[url] = (f'"e{self.n}"', req.content.decode())
            return httpx.Response(201, headers={"ETag": f'"e{self.n}"'})
        if req.method == "DELETE":
            self.dav.pop(url, None)
            return httpx.Response(204)
        return httpx.Response(405)


@pytest.fixture
def faux(monkeypatch):
    f = Faux()
    t = httpx.MockTransport(f)
    monkeypatch.setattr(carnet, "TRANSPORT", t)
    monkeypatch.setattr(synchro, "TRANSPORT", t)
    return f


@pytest_asyncio.fixture
async def client(db_session):
    from database import get_db
    from main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    yield app, AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()


async def _personne(db, nom) -> Utilisateur:
    u = Utilisateur(emetteur="test", sub=str(uuid.uuid4()), nom=nom, role="utilisateur")
    db.add(u)
    await db.flush()
    return u


async def _compte(db, qui) -> DavCompte:
    c = DavCompte(utilisateur_id=qui.id, libelle="Synology", url_caldav="https://dav.exemple.test/caldav/",
                  identifiant="camille", secret_chiffre=crypto.encrypt("mdp-fictif"), tls_verifier=True,
                  collections=[{"type": "agenda", "nom": "Perso", "url": AGENDA, "composants": ["VEVENT", "VTODO"]},
                               {"type": "agenda", "nom": "Tâches", "url": "https://dav.exemple.test/t/",
                                "composants": ["VTODO"]},
                               {"type": "carnet", "nom": "Contacts", "url": "https://dav.exemple.test/c/"}])
    db.add(c)
    await db.flush()
    return c


def _en_tant_que(app, qui):
    from routers.dav import exiger_utilisateur
    app.dependency_overrides[exiger_utilisateur] = lambda: qui


DECEMBRE = {"debut": "2026-12-01T00:00:00Z", "fin": "2027-01-01T00:00:00Z"}


class TestRoutes:
    @pytest.mark.asyncio
    async def test_vue_unique_ics_et_caldav_puis_rdv(self, client, db_session, faux, monkeypatch):
        monkeypatch.setattr(synchro, "fenetre", lambda maintenant=None: NOV)
        app, c = client
        camille = await _personne(db_session, "Camille")
        compte = await _compte(db_session, camille)
        _en_tant_que(app, camille)
        async with c:
            dispo = (await c.get("/api/agenda/sources")).json()["disponibles"]
            assert [d["nom"] for d in dispo] == ["Perso"], "ni la liste de tâches seule, ni le carnet"
            dav = await c.post("/api/agenda/sources/caldav", json={"dav_compte_id": str(compte.id), "url": AGENDA})
            assert dav.status_code == 201, dav.text
            assert dav.json()["ecriture"] is True, "le premier agenda CalDAV devient l'agenda Matothèque"
            ics = await c.post("/api/agenda/sources/ics",
                               json={"libelle": "Gmail perso", "url": ICS_URL.replace("https", "webcal")})
            assert ics.status_code == 201, ics.text
            assert ics.json()["url"] is None and ics.json()["couleur"] != dav.json()["couleur"]
            evs = (await c.get("/api/agenda/evenements", params=DECEMBRE)).json()["evenements"]
            assert sorted(e["titre"] for e in evs) == ["Réunion Gmail", "Synology"]
            gmail = next(e for e in evs if e["titre"] == "Réunion Gmail")
            assert gmail["source"] == "Gmail perso" and gmail["supprimable"] is False
            # RDV créé ici → écrit sur le serveur CalDAV de l'agenda Matothèque.
            cree = await c.post("/api/agenda/evenements", json={
                "titre": "Notaire", "debut": "2026-12-03T14:00:00+01:00", "fin": "2026-12-03T15:00:00+01:00",
                "lieu": "Étude"})
            assert cree.status_code == 201, cree.text
            assert cree.json()["debut"].startswith("2026-12-03T13:00") and cree.json()["supprimable"] is True
            assert any("Notaire" in v for _e, v in faux.dav.values())
            journee = await c.post("/api/agenda/evenements", json={"titre": "Congés", "journee": True,
                                                                   "debut": "2026-12-21", "fin": "2026-12-23"})
            assert journee.json()["fin"].startswith("2026-12-24"), "fin incluse côté écran, exclusive en iCal"
            lecture_seule = await c.delete(f"/api/agenda/evenements/{gmail['id']}")
            sup = await c.delete(f"/api/agenda/evenements/{cree.json()['id']}")
            apres = (await c.get("/api/agenda/evenements", params=DECEMBRE)).json()["evenements"]
            # Retirer l'abonnement : sa copie disparaît, rien n'est demandé au fournisseur.
            avant = len(faux.requetes)
            retrait = await c.delete(f"/api/agenda/sources/{ics.json()['id']}")
            sans_gmail = (await c.get("/api/agenda/evenements", params=DECEMBRE)).json()["evenements"]
        assert lecture_seule.status_code == 409
        assert sup.status_code == 200 and not any("Notaire" in v for _e, v in faux.dav.values())
        assert sorted(e["titre"] for e in apres) == ["Congés", "Réunion Gmail", "Synology"]
        assert retrait.status_code == 200 and len(faux.requetes) == avant
        assert sorted(e["titre"] for e in sans_gmail) == ["Congés", "Synology"]
        src = (await db_session.execute(select(AgendaSource))).scalars().all()
        assert len(src) == 1 and src[0].type == "caldav"

    @pytest.mark.asyncio
    async def test_ics_refuse_si_pas_un_agenda(self, client, db_session, faux):
        app, c = client
        camille = await _personne(db_session, "Camille")
        _en_tant_que(app, camille)
        async with c:
            html = await c.post("/api/agenda/sources/ics",
                                json={"libelle": "x", "url": "https://calendar.exemple.test/page.html"})
            absent = await c.post("/api/agenda/sources/ics",
                                  json={"libelle": "x", "url": "https://calendar.exemple.test/rien.ics"})
            ftp = await c.post("/api/agenda/sources/ics", json={"libelle": "x", "url": "ftp://exemple.test/a.ics"})
            sans_ecriture = await c.post("/api/agenda/evenements", json={"titre": "x", "journee": True,
                                                                         "debut": "2026-12-01", "fin": "2026-12-01"})
        assert html.status_code == absent.status_code == ftp.status_code == 422
        assert "iCal" in html.json()["detail"] and "réinitialisée" in absent.json()["detail"]
        assert sans_ecriture.status_code == 409
        assert (await db_session.execute(select(AgendaSource))).scalars().all() == []

    @pytest.mark.asyncio
    async def test_agendas_d_un_autre_invisibles(self, client, db_session, faux, monkeypatch):
        monkeypatch.setattr(synchro, "fenetre", lambda maintenant=None: NOV)
        app, c = client
        camille, dominique = await _personne(db_session, "Camille"), await _personne(db_session, "Dominique")
        compte = await _compte(db_session, dominique)
        s = AgendaSource(utilisateur_id=dominique.id, type="caldav", libelle="Perso", dav_compte_id=compte.id,
                         url=AGENDA, ecriture=True)
        db_session.add(s)
        await db_session.flush()
        await synchro.synchroniser_source(db_session, s)
        eid = str((await db_session.execute(select(AgendaEvenement.id))).scalar())
        _en_tant_que(app, camille)
        async with c:
            evs = (await c.get("/api/agenda/evenements", params=DECEMBRE)).json()["evenements"]
            sources = (await c.get("/api/agenda/sources")).json()
            mod = await c.patch(f"/api/agenda/sources/{s.id}", json={"actif": False})
            sup = await c.delete(f"/api/agenda/evenements/{eid}")
            dav = await c.post("/api/agenda/sources/caldav", json={"dav_compte_id": str(compte.id), "url": AGENDA})
            periode = await c.get("/api/agenda/evenements", params={"debut": "2026-01-01T00:00:00Z",
                                                                    "fin": "2028-01-01T00:00:00Z"})
        assert evs == [] and sources["sources"] == [] and sources["disponibles"] == []
        assert mod.status_code == sup.status_code == dav.status_code == 404
        assert periode.status_code == 422


# ─── D5b : anniversaires des contacts ─────────────────────────────────────────────────

class TestAnniversaires:
    def test_formats_bday(self):
        assert anniversaires.lire("1985-04-12") == (1985, 4, 12)
        assert anniversaires.lire("19850412") == (1985, 4, 12)
        assert anniversaires.lire("--04-12") == (None, 4, 12)
        assert anniversaires.lire("--0412") == (None, 4, 12)
        assert anniversaires.lire("1604-04-12") == (None, 4, 12), "année inconnue chez Apple"
        assert anniversaires.lire("2026-02-30") is None and anniversaires.lire("") is None

    def test_occurrences_age_bissextile_et_doublon(self):
        contacts = [("a", "Alix", "1990-12-31"), ("b", "Bao", "--02-29"), ("c", "alix", "1990-12-31"),
                    ("d", "Sans date", None)]
        o = anniversaires.occurrences(contacts, datetime(2026, 12, 15, tzinfo=UTC), datetime(2027, 3, 15, tzinfo=UTC))
        assert [(e["titre"], e["debut"][:10]) for e in o] == [
            ("Anniversaire de Alix (36 ans)", "2026-12-31"), ("Anniversaire de Bao", "2027-02-28")]
        assert all(e["journee"] and not e["supprimable"] and e["source_id"] == "anniversaires" for e in o)
        assert o[0]["fin"].startswith("2027-01-01")


# ─── D5b : jalons des dossiers publiés dans l'agenda Matothèque ───────────────────────

async def _dossier_avec_jalons(db):
    from models.dossier import DossierThematique
    from models.jalon import Jalon
    d = DossierThematique(titre="Devenir parent", slug=f"devenir-parent-{uuid.uuid4().hex[:6]}")
    db.add(d)
    await db.flush()
    rdv = Jalon(dossier_id=d.id, mois=0, titre="Échographie", date_reelle=date(2026, 12, 10), heure_debut="14:00")
    examen = Jalon(dossier_id=d.id, mois=-1, sa=36, titre="Consultation 9e mois")
    periode = Jalon(dossier_id=d.id, mois=1, titre="Préparer la valise")
    db.add_all([rdv, examen, periode])
    await db.flush()
    return d, rdv, examen, periode


class TestJalonsPublies:
    @pytest.mark.asyncio
    async def test_publication_mise_a_jour_et_retrait(self, client, db_session, faux, monkeypatch):
        from services import jalons_planning
        monkeypatch.setattr(synchro, "fenetre", lambda maintenant=None: (datetime(2026, 11, 1, tzinfo=UTC),
                                                                         datetime(2027, 3, 1, tzinfo=UTC)))
        monkeypatch.setattr(jalons_planning, "ancre_courante", lambda *a: date(2027, 2, 10))
        app, c = client
        camille = await _personne(db_session, "Camille")
        compte = await _compte(db_session, camille)
        d, rdv, examen, periode = await _dossier_avec_jalons(db_session)
        _en_tant_que(app, camille)
        puts = lambda: [u for m, u in faux.requetes if m == "PUT"]          # noqa: E731
        async with c:
            src = (await c.post("/api/agenda/sources/caldav", json={"dav_compte_id": str(compte.id), "url": AGENDA})).json()
            liste = (await c.get("/api/agenda/sources")).json()
            choix = await c.patch(f"/api/agenda/sources/{src['id']}", json={"jalons_dossiers": [str(d.id)]})
            await c.post(f"/api/agenda/sources/{src['id']}/synchroniser")
            evs = (await c.get("/api/agenda/evenements", params={"debut": "2026-12-01T00:00:00Z",
                                                                 "fin": "2027-01-01T00:00:00Z"})).json()["evenements"]
            echo = next(e for e in evs if e["titre"] == "Échographie")
            refus_suppr = await c.delete(f"/api/agenda/evenements/{echo['id']}")
            refus_modif = await c.put(f"/api/agenda/evenements/{echo['id']}", json={
                "titre": "x", "debut": "2026-12-03T14:00:00+01:00", "fin": "2026-12-03T15:00:00+01:00"})
            n_puts = len(puts())
            await c.post(f"/api/agenda/sources/{src['id']}/synchroniser")
            sans_changement = len(puts()) - n_puts
            rdv.titre = "Échographie T3"
            await db_session.flush()
            await c.post(f"/api/agenda/sources/{src['id']}/synchroniser")
            apres_modif = len(puts()) - n_puts
            await db_session.delete(examen)
            await db_session.flush()
            await c.post(f"/api/agenda/sources/{src['id']}/synchroniser")
            restants = sorted(u for u in faux.dav if "matotheque-jalon" in u)
            await c.patch(f"/api/agenda/sources/{src['id']}", json={"jalons_dossiers": []})
            await c.post(f"/api/agenda/sources/{src['id']}/synchroniser")
        assert liste["dossiers"] == [{"id": str(d.id), "titre": "Devenir parent", "jalons_dates": 2}]
        assert choix.status_code == 200 and choix.json()["jalons_dossiers"] == [str(d.id)]
        # Le rendez-vous daté et l'examen en SA ; jamais le repère de période.
        assert [e["titre"] for e in evs] == ["Synology", "Échographie"], "le jalon une seule fois, relu depuis l'agenda"
        assert sorted(u for u in faux.dav if "matotheque-jalon" in u) == []
        assert echo["jalon"] is True and echo["modifiable"] is False and echo["supprimable"] is False
        assert refus_suppr.status_code == 409 and refus_modif.status_code == 409
        assert "planning du dossier" in refus_suppr.json()["detail"]
        assert n_puts == 2 and sans_changement == 0 and apres_modif == 1
        assert restants == [AGENDA + jalons.nom_ressource(rdv.id)]
        assert not any("Préparer la valise" in v for _e, v in faux.dav.values())

    @pytest.mark.asyncio
    async def test_seulement_dans_l_agenda_matotheque(self, client, db_session, faux):
        app, c = client
        camille = await _personne(db_session, "Camille")
        d, *_ = await _dossier_avec_jalons(db_session)
        _en_tant_que(app, camille)
        async with c:
            ics = (await c.post("/api/agenda/sources/ics", json={"libelle": "Gmail", "url": ICS_URL})).json()
            refus = await c.patch(f"/api/agenda/sources/{ics['id']}", json={"jalons_dossiers": [str(d.id)]})
        assert refus.status_code == 422

    @pytest.mark.asyncio
    async def test_anniversaires_de_mes_contacts(self, client, db_session, faux):
        from models.contacts import ContactCache
        app, c = client
        camille, dominique = await _personne(db_session, "Camille"), await _personne(db_session, "Dominique")
        for qui, nom in ((camille, "Alix Martin"), (dominique, "Inconnu")):
            cpt = await _compte(db_session, qui)
            db_session.add(ContactCache(utilisateur_id=qui.id, dav_compte_id=cpt.id, carnet_url="https://dav.exemple.test/c/",
                                        href=f"https://dav.exemple.test/c/{nom}.vcf", nom_affiche=nom,
                                        anniversaire="1990-12-15", vcard="BEGIN:VCARD\r\nEND:VCARD\r\n"))
        await db_session.flush()
        _en_tant_que(app, camille)
        async with c:
            r = (await c.get("/api/agenda/evenements", params=DECEMBRE)).json()
        assert [e["titre"] for e in r["evenements"]] == ["Anniversaire de Alix Martin (36 ans)"]
        assert r["anniversaires"] is True


# ─── D5 : modifier un rendez-vous de l'agenda Matothèque ──────────────────────────────

class TestModifierIcal:
    TELEPHONE = _cal(_ev("UID:t1", "DTSTAMP:20261101T080000Z", "SEQUENCE:2",
                         "DTSTART;TZID=Europe/Paris:20261203T140000", "DURATION:PT1H", "SUMMARY:Notaire",
                         "LOCATION:Étude", "ATTENDEE;CN=Dominique:mailto:dominique@exemple.test",
                         "BEGIN:VALARM", "ACTION:DISPLAY", "TRIGGER:-PT30M", "DESCRIPTION:Rappel", "END:VALARM"))

    def test_garde_ce_que_le_formulaire_ne_connait_pas(self):
        t = ical.modifier_evenement(self.TELEPHONE, titre="Notaire, signature", lieu=None, description="Apporter le RIB",
                                    debut=datetime(2026, 12, 4, 9, tzinfo=UTC), fin=datetime(2026, 12, 4, 10, tzinfo=UTC),
                                    maintenant=datetime(2026, 11, 27, tzinfo=UTC))
        assert "UID:t1" in t and "ATTENDEE;CN=Dominique" in t and "TRIGGER:-PT30M" in t
        assert "DESCRIPTION:Rappel" in t, "la description de l'ALARME n'est pas celle du rendez-vous"
        assert "SEQUENCE:3" in t and "DURATION" not in t and "LOCATION" not in t and "TZID" not in t
        o = ical.occurrences(t, *NOV)
        assert len(o) == 1 and o[0]["titre"] == "Notaire, signature" and o[0]["description"] == "Apporter le RIB"
        assert o[0]["debut"] == datetime(2026, 12, 4, 9, tzinfo=UTC) and o[0]["fin"] == datetime(2026, 12, 4, 10, tzinfo=UTC)

    def test_journee_entiere(self):
        t = ical.modifier_evenement(self.TELEPHONE, titre="Congés", debut=date(2026, 12, 21), fin=date(2026, 12, 24))
        o = ical.occurrences(t, *NOV)[0]
        assert o["journee"] and "DTSTART;VALUE=DATE:20261221" in t and "DTEND;VALUE=DATE:20261224" in t

    def test_refuse_une_repetition(self):
        repete = _cal(_ev("UID:r1", "DTSTART:20261201T090000Z", "DTEND:20261201T100000Z", "RRULE:FREQ=WEEKLY",
                          "SUMMARY:Sport"))
        with pytest.raises(ical.ErreurIcal):
            ical.modifier_evenement(repete, titre="x", debut=date(2026, 12, 1), fin=date(2026, 12, 2))


class TestModifierRoute:
    @pytest.mark.asyncio
    async def test_modifier_puis_conflit_avec_le_telephone(self, client, db_session, faux, monkeypatch):
        monkeypatch.setattr(synchro, "fenetre", lambda maintenant=None: NOV)
        app, c = client
        camille = await _personne(db_session, "Camille")
        compte = await _compte(db_session, camille)
        _en_tant_que(app, camille)
        async with c:
            await c.post("/api/agenda/sources/caldav", json={"dav_compte_id": str(compte.id), "url": AGENDA})
            ics = (await c.post("/api/agenda/sources/ics", json={"libelle": "Gmail", "url": ICS_URL})).json()
            cree = (await c.post("/api/agenda/evenements", json={
                "titre": "Notaire", "debut": "2026-12-03T14:00:00+01:00", "fin": "2026-12-03T15:00:00+01:00",
                "lieu": "Étude"})).json()
            assert cree["modifiable"] is True and cree["jalon"] is False
            href = next(u for u, (_e, v) in faux.dav.items() if "Notaire" in v)
            # Le téléphone ajoute une alarme : nouvel ETag côté serveur, Matothèque ne le sait pas encore.
            etag, texte = faux.dav[href]
            faux.dav[href] = ('"tel"', texte.replace("END:VEVENT", "BEGIN:VALARM\r\nACTION:DISPLAY\r\n"
                                                                    "TRIGGER:-PT1H\r\nEND:VALARM\r\nEND:VEVENT"))
            corps = {"titre": "Notaire — signature", "debut": "2026-12-03T16:00:00+01:00",
                     "fin": "2026-12-03T17:30:00+01:00", "lieu": "", "description": "Apporter le RIB"}
            conflit = await c.put(f"/api/agenda/evenements/{cree['id']}", json=corps)
            await c.post("/api/agenda/synchroniser")
            evs = (await c.get("/api/agenda/evenements", params=DECEMBRE)).json()["evenements"]
            rdv = next(e for e in evs if e["titre"] == "Notaire")
            modif = await c.put(f"/api/agenda/evenements/{rdv['id']}", json=corps)
            gmail = next(e for e in evs if e["source_id"] == ics["id"])
            lecture_seule = await c.put(f"/api/agenda/evenements/{gmail['id']}", json=corps)
            inverse = await c.put(f"/api/agenda/evenements/{rdv['id']}", json={
                **corps, "debut": "2026-12-03T18:00:00+01:00", "fin": "2026-12-03T17:00:00+01:00"})
            await c.post("/api/agenda/synchroniser")
            relu = (await c.get("/api/agenda/evenements", params=DECEMBRE)).json()["evenements"]
        assert conflit.status_code == 409 and "modifié ailleurs" in conflit.json()["detail"]
        assert modif.status_code == 200, modif.text
        m = modif.json()
        assert m["titre"] == "Notaire — signature" and m["lieu"] is None and m["description"] == "Apporter le RIB"
        assert m["debut"].startswith("2026-12-03T15:00") and m["fin"].startswith("2026-12-03T16:30")
        serveur = faux.dav[href][1]
        assert "TRIGGER:-PT1H" in serveur, "l'alarme posée depuis le téléphone est gardée"
        assert "SEQUENCE:1" in serveur and serveur.count("BEGIN:VEVENT") == 1
        assert lecture_seule.status_code == 409 and inverse.status_code == 422
        assert [e["titre"] for e in relu if e["source_id"] != ics["id"]] == ["Synology", "Notaire — signature"]


# ─── D5 : participants ↔ contacts ─────────────────────────────────────────────────────

REUNION = _ev("UID:p1", "DTSTART:20261210T090000Z", "DTEND:20261210T100000Z", "SUMMARY:Point travaux",
              "ORGANIZER;CN=Camille:mailto:camille@exemple.test",
              "ATTENDEE;CN=Camille;PARTSTAT=ACCEPTED:mailto:CAMILLE@exemple.test",
              "ATTENDEE;CN=\"Alix Martin\";PARTSTAT=TENTATIVE:mailto:alix@exemple.test",
              "ATTENDEE;PARTSTAT=NEEDS-ACTION:mailto:inconnu@exemple.test",
              "ATTENDEE;CUTYPE=ROOM;CN=Salle B:mailto:salle-b@exemple.test")


class TestParticipantsIcal:
    def test_organisateur_et_invites_une_ligne_par_personne(self):
        o = ical.occurrences(_cal(REUNION), *NOV)[0]
        assert o["participants"] == [
            {"nom": "Camille", "email": "camille@exemple.test", "organisateur": True, "reponse": "accepte"},
            {"nom": "Alix Martin", "email": "alix@exemple.test", "organisateur": False, "reponse": "peut-etre"},
            {"nom": None, "email": "inconnu@exemple.test", "organisateur": False, "reponse": "en-attente"},
        ]

    def test_sans_participants(self):
        o = ical.occurrences(_cal(_ev("UID:x", "DTSTART:20261210T090000Z", "SUMMARY:Seul")), *NOV)[0]
        assert o["participants"] == []


class TestParticipantsRoutes:
    @pytest.mark.asyncio
    async def test_relies_aux_contacts_et_rdv_du_contact(self, client, db_session, faux, monkeypatch):
        from models.contacts import ContactCache
        from models.mail import MailCompte
        from routers import agenda as routeur
        monkeypatch.setattr(synchro, "fenetre", lambda maintenant=None: NOV)
        monkeypatch.setattr(routeur, "_maintenant", lambda: datetime(2026, 12, 5, tzinfo=UTC))
        app, c = client
        camille, dominique = await _personne(db_session, "Camille"), await _personne(db_session, "Dominique")
        compte = await _compte(db_session, camille)
        db_session.add(MailCompte(utilisateur_id=camille.id, libelle="Perso", adresse="Camille@exemple.test", imap_hote="imap.exemple.test", identifiant="camille",
                                  fournisseur="imap"))
        alix = ContactCache(utilisateur_id=camille.id, dav_compte_id=compte.id, carnet_url="https://dav.exemple.test/c/",
                            href="https://dav.exemple.test/c/alix.vcf", nom_affiche="Alix Martin",
                            emails=["Alix@Exemple.test"], vcard="BEGIN:VCARD\r\nEND:VCARD\r\n")
        db_session.add(alix)
        # La même adresse dans le carnet de Dominique : elle ne doit pas fuiter chez Camille.
        cpt_d = await _compte(db_session, dominique)
        db_session.add(ContactCache(utilisateur_id=dominique.id, dav_compte_id=cpt_d.id, carnet_url="x", href="y",
                                    nom_affiche="Fiche de Dominique", emails=["inconnu@exemple.test"], vcard="z"))
        await db_session.flush()
        ancien = _ev("UID:p0", "DTSTART:20261201T090000Z", "DTEND:20261201T100000Z", "SUMMARY:Visite",
                     "ATTENDEE;CN=Alix:mailto:alix@exemple.test")
        faux.dav[AGENDA + "p.ics"] = ('"p1"', _cal(REUNION))
        faux.dav[AGENDA + "p0.ics"] = ('"p0"', _cal(ancien))
        _en_tant_que(app, camille)
        async with c:
            await c.post("/api/agenda/sources/caldav", json={"dav_compte_id": str(compte.id), "url": AGENDA})
            evs = (await c.get("/api/agenda/evenements", params=DECEMBRE)).json()["evenements"]
            du_contact = (await c.get(f"/api/agenda/contact/{alix.id}")).json()
            _en_tant_que(app, dominique)
            interdit = await c.get(f"/api/agenda/contact/{alix.id}")
        point = next(e for e in evs if e["titre"] == "Point travaux")
        par_email = {p["email"]: p for p in point["participants"]}
        assert par_email["camille@exemple.test"]["moi"] is True
        assert par_email["alix@exemple.test"]["contact_id"] == str(alix.id)
        assert par_email["alix@exemple.test"]["contact_nom"] == "Alix Martin"
        assert par_email["inconnu@exemple.test"]["contact_id"] is None
        assert next(e for e in evs if e["titre"] == "Synology")["participants"] == []
        assert [e["titre"] for e in du_contact["a_venir"]] == ["Point travaux"]
        assert [e["titre"] for e in du_contact["passes"]] == ["Visite"]
        assert interdit.status_code == 404


# ─── Relecture CalDAV lente (30/11/2026 : Dolibarr de PRO-MIS) ─────────────────────────────

@pytest.mark.asyncio
async def test_caldav_trop_lent_dit_lentement_pas_injoignable():
    """Un serveur qui RÉPOND mais trop lentement n'est pas « injoignable » ; le délai de lecture est propre."""
    vus = {}

    def lent(requete: httpx.Request):
        vus["timeout"] = requete.extensions.get("timeout")
        raise httpx.ReadTimeout("trop long", request=requete)

    async with httpx.AsyncClient(transport=httpx.MockTransport(lent), timeout=15.0) as cl:
        with pytest.raises(synchro.ErreurDav) as e:
            await synchro.lire_caldav(cl, "https://dav.exemple.test/cal/", datetime(2026, 1, 1, tzinfo=timezone.utc),
                                      datetime(2026, 2, 1, tzinfo=timezone.utc))
    assert "trop de temps" in str(e.value) and "injoignable" not in str(e.value)
    assert vus["timeout"]["read"] == synchro.DELAI_LECTURE_S == 60.0     # pas les 15 s du client DAV
    assert vus["timeout"]["connect"] == 10.0                             # un vrai injoignable reste vite signalé


@pytest.mark.asyncio
async def test_caldav_relecture_normale_inchangee():
    corps = ('<?xml version="1.0"?><d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">'
             '</d:multistatus>').encode()
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(207, content=corps))) as cl:
        assert await synchro.lire_caldav(cl, "https://dav.exemple.test/cal/", datetime(2026, 1, 1, tzinfo=timezone.utc),
                                         datetime(2026, 2, 1, tzinfo=timezone.utc)) == []


# ─── Agenda CalDAV relu par son lien iCal (30/11/2026 : PRO-MIS) ───────────────────────────

ICS_PROMIS = "https://mis.exemple.test/custom/cdav/ics.php?token=fictif"


@pytest.mark.asyncio
async def test_caldav_relu_par_lien_ical_ecriture_inchangee(client, db_session, faux, monkeypatch):
    """Relu par le lien iCal : plus de REPORT ; ce que Matothèque a écrit reste modifiable et supprimable (son
    adresse CalDAV est retrouvée par l'UID) ; un rendez-vous propre au fournisseur reste en lecture seule."""
    monkeypatch.setattr(synchro, "fenetre", lambda maintenant=None: NOV)
    app, c = client
    camille = await _personne(db_session, "Camille")
    compte = await _compte(db_session, camille)
    _en_tant_que(app, camille)
    async with c:
        dav = (await c.post("/api/agenda/sources/caldav", json={"dav_compte_id": str(compte.id), "url": AGENDA})).json()
        cree = (await c.post("/api/agenda/evenements", json={
            "titre": "Notaire", "debut": "2026-12-03T14:00:00+01:00", "fin": "2026-12-03T15:00:00+01:00"})).json()
        # Le lien iCal du fournisseur rend ce qu'il y a sur le serveur (dont « Notaire ») ET ses propres RDV.
        texte_notaire = next(v for _e, v in faux.dav.values() if "Notaire" in v)
        ev_notaire = texte_notaire.split("BEGIN:VEVENT", 1)[1].split("END:VEVENT", 1)[0]
        faux.ics[ICS_PROMIS] = _cal("BEGIN:VEVENT" + ev_notaire + "END:VEVENT\r\n" + _ev(
            "UID:promis-42", "DTSTART:20261204T080000Z", "DTEND:20261204T090000Z", "SUMMARY:Réunion PRO-MIS"))
        refus = await c.put(f"/api/agenda/sources/{dav['id']}/lecture-ical", json={"url": "https://calendar.exemple.test/page.html"})
        regle = await c.put(f"/api/agenda/sources/{dav['id']}/lecture-ical", json={"url": ICS_PROMIS})
        avant = len(faux.requetes)
        sy = (await c.post(f"/api/agenda/sources/{dav['id']}/synchroniser")).json()
        reports = [m for m, _u in faux.requetes[avant:] if m == "REPORT"]
        evs = (await c.get("/api/agenda/evenements", params=DECEMBRE)).json()["evenements"]
        assert sy.get("erreur") is None, sy
        notaire = next(e for e in evs if e["titre"] == "Notaire")
        promis = next(e for e in evs if e["titre"] == "Réunion PRO-MIS")
        modif = await c.put(f"/api/agenda/evenements/{notaire['id']}", json={
            "titre": "Notaire (déplacé)", "debut": "2026-12-03T16:00:00+01:00", "fin": "2026-12-03T17:00:00+01:00"})
        lecture_seule = await c.delete(f"/api/agenda/evenements/{promis['id']}")
        source = next(s for s in (await c.get("/api/agenda/sources")).json()["sources"] if s["id"] == dav["id"])
        retire = await c.put(f"/api/agenda/sources/{dav['id']}/lecture-ical", json={"url": ""})
        avant = len(faux.requetes)
        await c.post(f"/api/agenda/sources/{dav['id']}/synchroniser")
        reports_apres = [m for m, _u in faux.requetes[avant:] if m == "REPORT"]
    assert refus.status_code == 422                                          # pas un agenda : refusé
    assert regle.status_code == 200 and regle.json()["lecture_ical"] is True
    assert "url_lecture" not in regle.json() and ICS_PROMIS not in regle.text  # le lien secret n'est jamais rendu
    assert reports == []                                                     # plus de relecture CalDAV
    assert notaire["modifiable"] and notaire["supprimable"] and not promis["supprimable"]
    assert modif.status_code == 200, modif.text
    assert any("Notaire (déplacé)" in v for _e, v in faux.dav.values())       # l'écriture reste en CalDAV
    assert lecture_seule.status_code == 409
    assert source["lecture_ical"] is True and cree["supprimable"] is True
    assert retire.json()["lecture_ical"] is False and reports_apres == ["REPORT"]


# ─── Lecture « par liste », comme DAVx⁵ (02/12/2026 : PRO-MIS) ─────────────────────────────

class FauxLent(Faux):
    """Un serveur qui ne finit JAMAIS un calendar-query borné en dates (Dolibarr de PRO-MIS), mais liste ses
    événements (PROPFIND) et les rend par paquets (calendar-multiget) sans difficulté."""

    def __init__(self):
        super().__init__()
        self.dav = {}
        for i in range(120):
            self.dav[AGENDA + f"ev{i}.ics"] = (f'"v{i}"', _cal(_ev(f"UID:pm{i}", "DTSTART:20261205T080000Z",
                                                                   "DTEND:20261205T090000Z", f"SUMMARY:PRO-MIS {i}")))
        self.dav[AGENDA + "casse.ics"] = ('"x"', "BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nDTSTART:pas-une-date\r\nEND:VCALENDAR\r\n")
        self.multigets = 0

    def __call__(self, req: httpx.Request) -> httpx.Response:
        url = str(req.url)
        corps = req.content.decode() if req.method in ("REPORT", "PROPFIND") else ""
        if req.method == "REPORT" and "calendar-query" in corps:
            self.requetes.append(("REPORT-query", url))
            raise httpx.ReadTimeout("trop long", request=req)
        if req.method == "PROPFIND" and req.headers.get("Depth") == "1":
            self.requetes.append(("PROPFIND", url))
            chemin = AGENDA.replace("https://dav.exemple.test", "")
            reps = [f"<d:response><d:href>{chemin}</d:href><d:propstat><d:prop><d:resourcetype><d:collection/>"
                    "</d:resourcetype></d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>"]
            reps += [f"<d:response><d:href>{escape(h.replace('https://dav.exemple.test', ''))}</d:href><d:propstat>"
                     f"<d:prop><d:getetag>{escape(e)}</d:getetag><d:getcontenttype>text/calendar; charset=utf-8"
                     "</d:getcontenttype><d:resourcetype/></d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat>"
                     "</d:response>" for h, (e, _v) in self.dav.items()]
            return httpx.Response(207, content=('<?xml version="1.0"?><d:multistatus xmlns:d="DAV:">'
                                                + "".join(reps) + "</d:multistatus>").encode())
        if req.method == "REPORT" and "calendar-multiget" in corps:
            self.multigets += 1
            voulus = {"https://dav.exemple.test" + h.split("</d:href>")[0]
                      for h in corps.split("<d:href>")[1:]}
            reps = "".join(
                f"<d:response><d:href>{escape(h.replace('https://dav.exemple.test', ''))}</d:href><d:propstat><d:prop>"
                f"<d:getetag>{escape(e)}</d:getetag><c:calendar-data>{escape(v)}</c:calendar-data></d:prop>"
                "<d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>"
                for h, (e, v) in self.dav.items() if h in voulus)
            return httpx.Response(207, content=('<?xml version="1.0"?><d:multistatus xmlns:d="DAV:" '
                                                f'xmlns:c="urn:ietf:params:xml:ns:caldav">{reps}</d:multistatus>').encode())
        return super().__call__(req)


@pytest.fixture
def faux_lent(monkeypatch):
    f = FauxLent()
    t = httpx.MockTransport(f)
    monkeypatch.setattr(carnet, "TRANSPORT", t)
    monkeypatch.setattr(synchro, "TRANSPORT", t)
    return f


@pytest.mark.asyncio
async def test_caldav_lent_bascule_en_lecture_par_liste_et_s_en_souvient(client, db_session, faux_lent, monkeypatch):
    monkeypatch.setattr(synchro, "fenetre", lambda maintenant=None: NOV)
    app, c = client
    camille = await _personne(db_session, "Camille")
    compte = await _compte(db_session, camille)
    _en_tant_que(app, camille)
    async with c:
        dav = (await c.post("/api/agenda/sources/caldav", json={"dav_compte_id": str(compte.id), "url": AGENDA})).json()
        sy1 = (await c.post(f"/api/agenda/sources/{dav['id']}/synchroniser")).json()
        evs = (await c.get("/api/agenda/evenements", params=DECEMBRE)).json()["evenements"]
        source = next(s for s in (await c.get("/api/agenda/sources")).json()["sources"] if s["id"] == dav["id"])
        faux_lent.requetes.clear()
        faux_lent.multigets = 0
        sy2 = (await c.post(f"/api/agenda/sources/{dav['id']}/synchroniser")).json()
    assert sy1.get("erreur") is None and sy2.get("erreur") is None, (sy1, sy2)
    assert len(evs) == 120                                               # l'événement mal formé est ignoré, pas fatal
    assert source["lecture_liste"] is True                               # bascule mémorisée
    assert not any(m == "REPORT-query" for m, _u in faux_lent.requetes)  # plus d'attente de 60 s ensuite
    assert faux_lent.multigets == 3                                      # 121 événements → paquets de 50


def test_analyser_liste_ignore_l_agenda_et_les_collections():
    corps = ('<?xml version="1.0"?><d:multistatus xmlns:d="DAV:">'
             '<d:response><d:href>/cal/</d:href><d:propstat><d:prop><d:resourcetype><d:collection/></d:resourcetype>'
             '</d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>'
             '<d:response><d:href>/cal/a.ics</d:href><d:propstat><d:prop><d:getcontenttype>text/calendar'
             '</d:getcontenttype></d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>'
             '<d:response><d:href>/cal/sous/</d:href><d:propstat><d:prop><d:resourcetype><d:collection/></d:resourcetype>'
             '</d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>'
             '<d:response><d:href>/cal/b-sans-extension</d:href><d:propstat><d:prop><d:getcontenttype>text/calendar;'
             ' component=vevent</d:getcontenttype></d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>'
             '</d:multistatus>').encode()
    assert synchro.analyser_liste(corps, "https://dav.exemple.test/cal") == ["/cal/a.ics", "/cal/b-sans-extension"]


# ─── Choisir l'agenda où poser un RDV (25/12/2026) ───────────────────────────────────────

AGENDA_FOYER = "https://dav.exemple.test/caldav/camille/foyer/"


@pytest.mark.asyncio
async def test_rdv_dans_un_autre_agenda_seulement_s_il_est_ouvert(client, db_session, faux, monkeypatch):
    monkeypatch.setattr(synchro, "fenetre", lambda maintenant=None: NOV)
    app, c = client
    camille, dominique = await _personne(db_session, "Camille"), await _personne(db_session, "Dominique")
    compte = await _compte(db_session, camille)
    perso = AgendaSource(utilisateur_id=camille.id, type="caldav", libelle="Perso", dav_compte_id=compte.id,
                         url=AGENDA, ecriture=True)
    foyer = AgendaSource(utilisateur_id=camille.id, type="caldav", libelle="Foyer", dav_compte_id=compte.id,
                         url=AGENDA_FOYER)
    ics = AgendaSource(utilisateur_id=camille.id, type="ics", libelle="Gmail")
    autre = AgendaSource(utilisateur_id=dominique.id, type="caldav", libelle="Dominique",
                         dav_compte_id=(await _compte(db_session, dominique)).id, url=AGENDA_FOYER, ecriture=True)
    db_session.add_all([perso, foyer, ics, autre])
    await db_session.flush()
    rdv = {"titre": "Pédiatre", "debut": "2026-12-03T14:00:00+01:00", "fin": "2026-12-03T15:00:00+01:00"}
    _en_tant_que(app, camille)
    async with c:
        ferme = await c.post("/api/agenda/evenements", json={**rdv, "source_id": str(foyer.id)})
        pas_a_moi = await c.post("/api/agenda/evenements", json={**rdv, "source_id": str(autre.id)})
        ical = await c.patch(f"/api/agenda/sources/{ics.id}", json={"inscriptible": True})
        ouvre = await c.patch(f"/api/agenda/sources/{foyer.id}", json={"inscriptible": True})
        cree = await c.post("/api/agenda/evenements", json={**rdv, "source_id": str(foyer.id)})
        defaut = await c.post("/api/agenda/evenements", json={**rdv, "titre": "Notaire"})
        modif = await c.put(f"/api/agenda/evenements/{cree.json()['id']}", json={**rdv, "titre": "Pédiatre (reporté)"})
        sup = await c.delete(f"/api/agenda/evenements/{cree.json()['id']}")
    assert ferme.status_code == 409 and "lecture seule" in ferme.json()["detail"]
    assert pas_a_moi.status_code == 404
    assert ical.status_code == 422
    assert ouvre.status_code == 200 and ouvre.json()["inscriptible"] is True and ouvre.json()["ecriture"] is False
    assert cree.status_code == 201, cree.text
    assert cree.json()["source_id"] == str(foyer.id) and cree.json()["modifiable"] is True
    assert defaut.json()["source_id"] == str(perso.id), "sans choix : l'agenda Matothèque"
    assert modif.status_code == 200, modif.text
    assert sup.status_code == 200
    ecrits = {u.rsplit("/", 2)[1] for m, u in faux.requetes if m == "PUT"}
    assert ecrits == {"foyer", "perso"}
    assert not any("Pédiatre" in v for _e, v in faux.dav.values()), "supprimé sur le serveur aussi"
