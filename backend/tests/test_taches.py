"""
Tâches (plan mails/agenda, D6, 27/11/2026)
==========================================
VTODO : échéance jour / heure, priorité, état (COMPLETED sans STATUS), répétée, annulée ; écriture
relue telle quelle ; modification qui ne réécrit QUE les champs demandés (alarme, catégories gardées).
Routes contre un FAUX serveur CalDAV : ajout d'une liste (seules les collections à VTODO sont
proposées), synchro, création dans la liste par défaut, coche écrite sur le serveur, conflit (409),
tâche répétée en lecture seule, suppression, retrait sans rien effacer sur le serveur, cloisonnement.
Cloche : une notification par personne et par jour, les siennes seulement. Données FICTIVES.
"""
import uuid
from datetime import date, datetime, timedelta, timezone
from xml.sax.saxutils import escape

import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from models.auth import Utilisateur
from models.dav import DavCompte
from models.notification import Notification
from models.taches import Tache, TacheListe
from services import crypto, notifier
from services.dav import carnet
from services.taches import alertes, synchro, vtodo

UTC = timezone.utc
LISTE = "https://dav.exemple.test/caldav/camille/maison/"
AGENDA = "https://dav.exemple.test/caldav/camille/perso/"


def _cal(*vtodos: str) -> str:
    return "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n" + "".join(vtodos) + "END:VCALENDAR\r\n"


def _todo(*lignes: str) -> str:
    return "BEGIN:VTODO\r\n" + "".join(x + "\r\n" for x in lignes) + "END:VTODO\r\n"


# ─── VTODO ────────────────────────────────────────────────────────────────────────────

class TestVtodo:
    def test_lecture_des_champs(self):
        [a] = vtodo.lire_taches(_cal(_todo("UID:a", "SUMMARY:Acheter du pain\\, du lait", "DUE;VALUE=DATE:20261128",
                                           "PRIORITY:1", "DESCRIPTION:Boulangerie\\nrue haute")))
        assert a["titre"] == "Acheter du pain, du lait" and a["description"] == "Boulangerie\nrue haute"
        assert a["echeance"] == datetime(2026, 11, 28, tzinfo=UTC) and a["echeance_journee"]
        assert a["priorite"] == 1 and a["statut"] == "NEEDS-ACTION" and not a["fait"] and not a["recurrent"]
        [b] = vtodo.lire_taches(_cal(_todo("UID:b", "SUMMARY:Appeler", "DUE;TZID=Europe/Paris:20261128T090000")))
        assert b["echeance"] == datetime(2026, 11, 28, 8, tzinfo=UTC) and not b["echeance_journee"]

    def test_etats_repetee_et_date_illisible(self):
        [c] = vtodo.lire_taches(_cal(_todo("UID:c", "SUMMARY:Fait", "COMPLETED:20261120T100000Z")))
        assert c["fait"] and c["statut"] == "COMPLETED" and c["termine_le"] == datetime(2026, 11, 20, 10, tzinfo=UTC)
        [r] = vtodo.lire_taches(_cal(_todo("UID:r", "SUMMARY:Sortir les poubelles", "DUE;VALUE=DATE:20261201",
                                           "RRULE:FREQ=WEEKLY"),
                                     _todo("UID:r", "RECURRENCE-ID;VALUE=DATE:20261208", "SUMMARY:exception")))
        assert r["recurrent"] and r["titre"] == "Sortir les poubelles"
        [x] = vtodo.lire_taches(_cal(_todo("UID:x", "SUMMARY:Bizarre", "DUE:pas-une-date", "PRIORITY:z")))
        assert x["echeance"] is None and x["priorite"] == 0

    def test_creation_relue(self):
        texte, uid = vtodo.creer_tache(titre="Réserver; le gîte", echeance=date(2026, 12, 5), priorite=5,
                                       description="Pour Noël", maintenant=datetime(2026, 11, 27, tzinfo=UTC))
        [t] = vtodo.lire_taches(texte)
        assert t["uid"] == uid and t["titre"] == "Réserver; le gîte" and t["priorite"] == 5
        assert t["echeance"] == datetime(2026, 12, 5, tzinfo=UTC) and t["echeance_journee"]
        assert "PRODID:-//Matotheque//Taches//FR" in texte and texte.endswith("\r\n")

    def test_modification_ne_touche_que_les_champs_demandes(self):
        brut = _cal(_todo("UID:m", "SEQUENCE:2", "SUMMARY:Vidange", "DTSTART:20261210T080000Z",
                          "CATEGORIES:Voiture", "PRIORITY:9", "BEGIN:VALARM", "TRIGGER:-PT1H", "ACTION:DISPLAY",
                          "END:VALARM"))
        texte = vtodo.modifier_tache(brut, {"fait": True}, maintenant=datetime(2026, 11, 27, 9, tzinfo=UTC))
        [t] = vtodo.lire_taches(texte)
        assert t["fait"] and t["titre"] == "Vidange" and t["priorite"] == 9
        assert "CATEGORIES:Voiture" in texte and "BEGIN:VALARM" in texte and "SEQUENCE:3" in texte
        assert "PERCENT-COMPLETE:100" in texte
        # Décocher, retirer la priorité, poser une échéance AVANT le début : le début est retiré.
        texte = vtodo.modifier_tache(texte, {"fait": False, "priorite": 0, "echeance": date(2026, 12, 1)})
        [t] = vtodo.lire_taches(texte)
        assert not t["fait"] and t["priorite"] == 0 and t["echeance"] == datetime(2026, 12, 1, tzinfo=UTC)
        assert "COMPLETED:" not in texte and "DTSTART" not in texte and "CATEGORIES:Voiture" in texte
        texte = vtodo.modifier_tache(texte, {"echeance": None, "titre": "Vidange + pneus"})
        [t] = vtodo.lire_taches(texte)
        assert t["echeance"] is None and t["titre"] == "Vidange + pneus"

    def test_repetee_refusee(self):
        with pytest.raises(Exception, match="répétée"):
            vtodo.modifier_tache(_cal(_todo("UID:r", "SUMMARY:x", "RRULE:FREQ=DAILY")), {"fait": True})

    def test_garder_les_recentes_seulement(self):
        m = datetime(2026, 11, 27, tzinfo=UTC)
        base = {"statut": "NEEDS-ACTION", "fait": False, "termine_le": None}
        assert synchro.a_garder(base, m)
        assert not synchro.a_garder({**base, "statut": "CANCELLED"}, m)
        assert synchro.a_garder({**base, "statut": "COMPLETED", "fait": True, "termine_le": m - timedelta(days=3)}, m)
        assert not synchro.a_garder({**base, "statut": "COMPLETED", "fait": True,
                                     "termine_le": m - timedelta(days=40)}, m)


# ─── Faux serveur CalDAV ──────────────────────────────────────────────────────────────

class Faux:
    def __init__(self):
        self.dav: dict[str, tuple[str, str]] = {
            LISTE + "pain.ics": ('"e1"', _cal(_todo("UID:pain", "SUMMARY:Pain", "DUE;VALUE=DATE:20261128"))),
            LISTE + "poubelles.ics": ('"e1"', _cal(_todo("UID:poub", "SUMMARY:Poubelles", "RRULE:FREQ=WEEKLY"))),
            LISTE + "vieux.ics": ('"e1"', _cal(_todo("UID:vieux", "SUMMARY:Vieille", "STATUS:COMPLETED",
                                                     "COMPLETED:20250101T000000Z"))),
        }
        self.n = 1

    def __call__(self, req: httpx.Request) -> httpx.Response:
        url = str(req.url)
        if req.method == "GET":
            if url in self.dav:
                return httpx.Response(200, text=self.dav[url][1], headers={"ETag": self.dav[url][0]})
            return httpx.Response(404)
        if req.method == "REPORT":
            reps = "".join(
                f"<d:response><d:href>{escape(h.replace('https://dav.exemple.test', ''))}</d:href><d:propstat><d:prop>"
                f"<d:getetag>{escape(e)}</d:getetag><c:calendar-data>{escape(v)}</c:calendar-data></d:prop>"
                "<d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>"
                for h, (e, v) in self.dav.items() if h.startswith(url))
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
    monkeypatch.setattr(carnet, "TRANSPORT", httpx.MockTransport(f))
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


async def _personne(db, nom, identifiant=None) -> Utilisateur:
    u = Utilisateur(emetteur="test", sub=str(uuid.uuid4()), nom=nom, role="utilisateur", identifiant=identifiant)
    db.add(u)
    await db.flush()
    return u


async def _compte(db, qui) -> DavCompte:
    c = DavCompte(utilisateur_id=qui.id, libelle="Synology", url_caldav="https://dav.exemple.test/caldav/",
                  identifiant="camille", secret_chiffre=crypto.encrypt("mdp-fictif"), tls_verifier=True,
                  collections=[{"type": "agenda", "nom": "Perso", "url": AGENDA, "composants": ["VEVENT"]},
                               {"type": "agenda", "nom": "Maison", "url": LISTE, "composants": ["VTODO"]},
                               {"type": "carnet", "nom": "Contacts", "url": "https://dav.exemple.test/c/"}])
    db.add(c)
    await db.flush()
    return c


def _en_tant_que(app, qui):
    from routers.dav import exiger_utilisateur
    app.dependency_overrides[exiger_utilisateur] = lambda: qui


class TestRoutes:
    @pytest.mark.asyncio
    async def test_parcours_complet(self, client, db_session, faux):
        app, c = client
        camille = await _personne(db_session, "Camille")
        compte = await _compte(db_session, camille)
        await db_session.commit()
        _en_tant_que(app, camille)

        r = await c.post("/api/taches", json={"titre": "Sans liste"})
        assert r.status_code == 409 and "liste" in r.json()["detail"]
        r = await c.get("/api/taches/listes")
        # Seule la collection à VTODO est proposée (l'agenda « Perso » n'a que des VEVENT).
        assert [d["nom"] for d in r.json()["disponibles"]] == ["Maison"]
        r = await c.post("/api/taches/listes", json={"dav_compte_id": str(compte.id), "url": LISTE})
        assert r.status_code == 201 and r.json()["defaut"] and r.json()["erreur"] is None
        lid = r.json()["id"]
        assert (await c.post("/api/taches/listes", json={"dav_compte_id": str(compte.id), "url": LISTE})).status_code == 409

        taches = (await c.get("/api/taches")).json()["taches"]
        # La vieille tâche terminée (2025) n'est pas reprise ; « Pain » (échéance) avant « Poubelles » (sans).
        assert [t["titre"] for t in taches] == ["Pain", "Poubelles"]
        poub = taches[1]
        assert poub["recurrent"] and not poub["modifiable"]
        assert (await c.patch(f"/api/taches/{poub['id']}", json={"fait": True})).status_code == 409

        # Création dans la liste par défaut → écrite sur le serveur.
        r = await c.post("/api/taches", json={"titre": "Réserver le gîte", "echeance": "2026-12-05", "priorite": 1})
        assert r.status_code == 201
        nouvelle = r.json()
        assert nouvelle["echeance"].startswith("2026-12-05") and nouvelle["echeance_journee"]
        assert any("Réserver le gîte" in v for _e, v in faux.dav.values())

        # Cocher : le serveur reçoit STATUS:COMPLETED.
        pain = taches[0]
        r = await c.patch(f"/api/taches/{pain['id']}", json={"fait": True})
        assert r.status_code == 200 and r.json()["fait"]
        assert "STATUS:COMPLETED" in faux.dav[LISTE + "pain.ics"][1]
        # Échéance retirée (null) sans toucher au reste.
        r = await c.patch(f"/api/taches/{pain['id']}", json={"echeance": None})
        assert r.json()["echeance"] is None and r.json()["fait"]
        assert "DUE" not in faux.dav[LISTE + "pain.ics"][1]

        # Modifiée ailleurs (téléphone) entre-temps : 409, rien d'écrasé.
        etag, texte = faux.dav[LISTE + "pain.ics"]
        faux.dav[LISTE + "pain.ics"] = ('"autre"', texte.replace("SUMMARY:Pain", "SUMMARY:Pain complet"))
        r = await c.patch(f"/api/taches/{pain['id']}", json={"titre": "Pain de mie"})
        assert r.status_code == 409 and "ailleurs" in r.json()["detail"]
        assert "Pain complet" in faux.dav[LISTE + "pain.ics"][1]
        await c.post(f"/api/taches/listes/{lid}/synchroniser")
        apres = {t["id"]: t["titre"] for t in (await c.get("/api/taches")).json()["taches"]}
        # Même identifiant après la synchro : une page restée ouverte peut encore la cocher.
        assert apres[pain["id"]] == "Pain complet" and nouvelle["id"] in apres

        # Suppression : sur le serveur aussi.
        r = await c.delete(f"/api/taches/{nouvelle['id']}")
        assert r.status_code == 200 and not any("Réserver le gîte" in v for _e, v in faux.dav.values())

        # Retirer la liste : copie locale effacée, rien sur le serveur.
        avant = dict(faux.dav)
        assert (await c.delete(f"/api/taches/listes/{lid}")).status_code == 200
        assert faux.dav == avant
        assert (await db_session.execute(select(Tache))).scalars().all() == []

    @pytest.mark.asyncio
    async def test_cloisonnement(self, client, db_session, faux):
        app, c = client
        camille, dominique = await _personne(db_session, "Camille"), await _personne(db_session, "Dominique")
        compte = await _compte(db_session, camille)
        await db_session.commit()
        _en_tant_que(app, camille)
        lid = (await c.post("/api/taches/listes", json={"dav_compte_id": str(compte.id), "url": LISTE})).json()["id"]
        tid = (await c.get("/api/taches")).json()["taches"][0]["id"]
        _en_tant_que(app, dominique)
        assert (await c.get("/api/taches")).json()["taches"] == []
        assert (await c.get("/api/taches/listes")).json() == {"listes": [], "disponibles": []}
        assert (await c.patch(f"/api/taches/{tid}", json={"fait": True})).status_code == 404
        assert (await c.delete(f"/api/taches/{tid}")).status_code == 404
        assert (await c.patch(f"/api/taches/listes/{lid}", json={"actif": False})).status_code == 404
        assert (await c.post("/api/taches/listes", json={"dav_compte_id": str(compte.id), "url": LISTE})).status_code == 404

    @pytest.mark.asyncio
    async def test_liste_par_defaut_unique(self, client, db_session, faux):
        app, c = client
        camille = await _personne(db_session, "Camille")
        compte = await _compte(db_session, camille)
        compte.collections = [*compte.collections,
                              {"type": "agenda", "nom": "Perso tâches", "url": "https://dav.exemple.test/p/",
                               "composants": ["VEVENT", "VTODO"]}]
        await db_session.commit()
        _en_tant_que(app, camille)
        a = (await c.post("/api/taches/listes", json={"dav_compte_id": str(compte.id), "url": LISTE})).json()
        b = (await c.post("/api/taches/listes", json={"dav_compte_id": str(compte.id),
                                                       "url": "https://dav.exemple.test/p/"})).json()
        assert a["defaut"] and not b["defaut"] and a["couleur"] != b["couleur"]
        await c.patch(f"/api/taches/listes/{b['id']}", json={"defaut": True})
        listes = {x["id"]: x["defaut"] for x in (await c.get("/api/taches/listes")).json()["listes"]}
        assert listes == {a["id"]: False, b["id"]: True}
        r = await c.post("/api/taches", json={"titre": "Dans la nouvelle", "echeance": "2026-12-01T09:00:00+01:00"})
        assert r.json()["liste_id"] == b["id"] and r.json()["echeance"].startswith("2026-12-01T08:00")
        assert (await c.post("/api/taches", json={"titre": "x", "echeance": "2026-12-01T09:00"})).status_code == 422


# ─── Cloche ───────────────────────────────────────────────────────────────────────────

class TestAlertes:
    def test_resume(self):
        auj = date(2026, 11, 27)
        assert alertes.resume([("Loin", date(2026, 12, 9)), ("Très vieux", date(2026, 10, 1))], auj) is None
        titre, contenu = alertes.resume([("Pain", auj), ("Lait", auj), ("Gîte", date(2026, 11, 25))], auj)
        assert titre == "2 tâches pour aujourd'hui, 1 en retard" and contenu == "Pain · Lait · Gîte"

    def test_jour_local(self):
        # 23 h 30 UTC le 27 = 0 h 30 le 28 à Paris ; une échéance « jour » garde sa date.
        assert alertes.jour_local(datetime(2026, 11, 27, 23, 30, tzinfo=UTC), False) == date(2026, 11, 28)
        assert alertes.jour_local(datetime(2026, 11, 27, tzinfo=UTC), True) == date(2026, 11, 27)

    @pytest.mark.asyncio
    async def test_une_par_jour_et_seulement_la_sienne(self, db_session, monkeypatch):
        monkeypatch.setattr(notifier, "_auth_active", lambda: True)
        auj = date(2026, 11, 27)
        camille = await _personne(db_session, "Camille", "camille-fictif")
        await _personne(db_session, "Dominique", "dominique-fictif")
        compte = await _compte(db_session, camille)
        li = TacheListe(utilisateur_id=camille.id, dav_compte_id=compte.id, url=LISTE, libelle="Maison", defaut=True)
        db_session.add(li)
        await db_session.flush()
        for titre, jour, fait in (("Pain", auj, False), ("Gîte", date(2026, 11, 25), False),
                                  ("Déjà fait", auj, True), ("Plus tard", date(2026, 12, 3), False)):
            db_session.add(Tache(liste_id=li.id, utilisateur_id=camille.id, href=LISTE + titre, titre=titre,
                                 echeance=datetime(jour.year, jour.month, jour.day, tzinfo=UTC),
                                 echeance_journee=True, fait=fait))
        await db_session.commit()

        assert await alertes.signaler(db_session, auj) == 1
        [n] = (await db_session.execute(select(Notification))).scalars().all()
        assert n.utilisateur_id == camille.id and n.lien == "/taches" and n.type == alertes.TYPE
        assert n.titre == "1 tâche pour aujourd'hui, 1 en retard" and n.contenu == "Pain · Gîte"
        # Non lue : mise à jour, pas dupliquée ; lue : ne revient pas le même jour.
        assert await alertes.signaler(db_session, auj) == 1
        assert len((await db_session.execute(select(Notification))).scalars().all()) == 1
        n.lu = True
        await db_session.commit()
        assert await alertes.signaler(db_session, auj) == 0
        assert await alertes.signaler(db_session, auj + timedelta(days=1)) == 1


# ─── Reprise d'une liste Home Assistant (D6b) ─────────────────────────────────────────

from services import maison_service  # noqa: E402
from services.taches import home_assistant  # noqa: E402

HA_ITEMS = {"todo.shopping_list": {"items": [
    {"summary": "Lait", "uid": "1", "status": "needs_action"},
    {"summary": "pain", "uid": "2", "status": "needs_action"},          # déjà dans la liste (« Pain »)
    {"summary": "Pâtes", "uid": "3", "status": "needs_action", "due": "2026-11-30", "description": "complètes"},
    {"summary": "lait ", "uid": "4", "status": "needs_action"},         # doublon interne
    {"summary": "Œufs", "uid": "5", "status": "completed"},
    {"summary": "  ", "uid": "6", "status": "needs_action"},
]}}


class TestRepriseHA:
    def test_analyse_pure(self):
        etats = [{"entity_id": "todo.shopping_list", "state": "4", "attributes": {"friendly_name": "Liste de courses"}},
                 {"entity_id": "light.salon", "state": "on"}, {"entity_id": "todo.bricolage", "state": "unavailable"}]
        assert home_assistant.analyser_etats(etats) == [      # triées par nom
            {"entity_id": "todo.shopping_list", "nom": "Liste de courses", "a_faire": 4},
            {"entity_id": "todo.bricolage", "nom": "todo.bricolage", "a_faire": None}]
        enveloppe = home_assistant.analyser_elements({"changed_states": [], "service_response": HA_ITEMS},
                                                     "todo.shopping_list")
        nue = home_assistant.analyser_elements(HA_ITEMS, "todo.shopping_list")
        assert enveloppe == nue and len(nue) == 5
        pates = nue[2]
        assert pates["echeance"] == date(2026, 11, 30) and pates["description"] == "complètes"
        assert home_assistant.normaliser("  Pâtes  Complètes ") == home_assistant.normaliser("pates complètes")

    @pytest.mark.asyncio
    async def test_reprise_sans_doublon_et_ha_seulement_lu(self, client, db_session, faux, monkeypatch):
        appels: list[tuple[str, str]] = []

        def ha(req: httpx.Request) -> httpx.Response:
            appels.append((req.method, req.url.path))
            if req.url.path == "/api/states":
                return httpx.Response(200, json=[{"entity_id": "todo.shopping_list", "state": "4",
                                                  "attributes": {"friendly_name": "Liste de courses"}}])
            if req.url.path == "/api/services/todo/get_items":
                return httpx.Response(200, json={"changed_states": [], "service_response": HA_ITEMS})
            return httpx.Response(404)

        monkeypatch.setattr(maison_service, "configure", lambda: True)
        monkeypatch.setattr(maison_service, "_base", lambda: "http://ha.exemple.test")
        monkeypatch.setattr(maison_service, "_entetes", lambda: {"Authorization": "Bearer fictif"})
        monkeypatch.setattr(home_assistant, "TRANSPORT", httpx.MockTransport(ha))
        app, c = client
        camille = await _personne(db_session, "Camille")
        compte = await _compte(db_session, camille)
        await db_session.commit()
        _en_tant_que(app, camille)
        lid = (await c.post("/api/taches/listes", json={"dav_compte_id": str(compte.id), "url": LISTE})).json()["id"]
        r = await c.get("/api/taches/home-assistant")
        assert r.json() == {"configure": True, "listes": [
            {"entity_id": "todo.shopping_list", "nom": "Liste de courses", "a_faire": 4}]}

        r = await c.post(f"/api/taches/listes/{lid}/reprendre", json={"entity_id": "todo.shopping_list"})
        assert r.status_code == 200
        assert r.json() == {"repris": 2, "doublons": 2, "faites_ignorees": 1, "echecs": []}
        titres = [t["titre"] for t in (await c.get("/api/taches")).json()["taches"]]
        assert sorted(titres) == ["Lait", "Pain", "Poubelles", "Pâtes"]
        # Relancer ne recrée rien ; avec les faites, seuls les « Œufs » (cochés) arrivent, cochés.
        r = await c.post(f"/api/taches/listes/{lid}/reprendre", json={"entity_id": "todo.shopping_list"})
        assert r.json()["repris"] == 0
        r = await c.post(f"/api/taches/listes/{lid}/reprendre",
                         json={"entity_id": "todo.shopping_list", "avec_faites": True})
        assert r.json()["repris"] == 1
        oeufs = next(t for t in (await c.get("/api/taches")).json()["taches"] if t["titre"] == "Œufs")
        assert oeufs["fait"]
        # Home Assistant n'a reçu que des lectures.
        assert {p for _m, p in appels} == {"/api/states", "/api/services/todo/get_items"}
        assert all(m in ("GET", "POST") for m, _p in appels)
        assert (await c.post(f"/api/taches/listes/{lid}/reprendre",
                             json={"entity_id": "light.salon"})).status_code == 502

    @pytest.mark.asyncio
    async def test_non_configure(self, client, db_session, monkeypatch):
        monkeypatch.setattr(maison_service, "configure", lambda: False)
        app, c = client
        _en_tant_que(app, await _personne(db_session, "Camille"))
        assert (await c.get("/api/taches/home-assistant")).json() == {"configure": False, "listes": []}
