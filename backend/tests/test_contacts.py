"""
Contacts — base commune sur le serveur CardDAV (plan mails/agenda, D4, 25/11/2026)
=================================================================================
Vérifié contre un FAUX serveur CardDAV en mémoire (REPORT, PUT avec If-Match / If-None-Match, DELETE) :
lecture / écriture vCard (ce que Matothèque ne gère pas survit à une modification), synchro (ajout,
mise à jour par ETag, retrait), création / modification / suppression écrites sur le serveur, conflit
412 → 409, doublons proposés jamais fusionnés seuls, fusion décidée, « qui est cet expéditeur ? »,
cloisonnement par utilisateur. Contacts FICTIFS.
"""
import uuid
from xml.sax.saxutils import escape

import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from models.auth import Utilisateur
from models.contacts import ContactCache
from models.dav import DavCompte
from services import crypto
from services.contacts import doublons, synchro
from services.dav import carnet, vcard

CARNET = "https://dav.exemple.test/carddav/camille/perso/"

FICHE_ANDROID = ("BEGIN:VCARD\r\nVERSION:3.0\r\nUID:alice-1\r\nFN:Alice Exemple\r\nN:Exemple;Alice;;;\r\n"
                 "EMAIL;TYPE=work:Alice@Exemple.test\r\nTEL;TYPE=cell:+33 6 12 34 56 78\r\n"
                 "PHOTO;ENCODING=b;TYPE=JPEG:QUJD\r\nX-ANDROID-CUSTOM:vnd.android.cursor.item/nickname;Ali\r\n"
                 "NOTE:Ligne 1\\nLigne 2\\, avec virgule\r\nEND:VCARD\r\n")


# ─── vCard ────────────────────────────────────────────────────────────────────────────

class TestVcard:
    def test_lire(self):
        f = vcard.lire(FICHE_ANDROID)
        assert f["uid"] == "alice-1" and f["nom_affiche"] == "Alice Exemple"
        assert (f["prenom"], f["nom"]) == ("Alice", "Exemple")
        assert f["emails"] == ["alice@exemple.test"] and f["telephones"] == ["+33 6 12 34 56 78"]
        assert f["note"] == "Ligne 1\nLigne 2, avec virgule"

    def test_lignes_pliees_et_nom_par_defaut(self):
        f = vcard.lire("BEGIN:VCARD\r\nEMAIL:bob@\r\n exemple.test\r\nEND:VCARD\r\n")
        assert f["emails"] == ["bob@exemple.test"] and f["nom_affiche"] == "bob@exemple.test"

    def test_modifier_garde_photo_et_champs_android(self):
        texte = vcard.modifier(FICHE_ANDROID, {"prenom": "Alice", "nom": "Exemple-Martin",
                                               "emails": ["alice@exemple.test", "a.martin@exemple.test"],
                                               "telephones": [], "note": ""})
        assert "PHOTO;ENCODING=b;TYPE=JPEG:QUJD" in texte and "X-ANDROID-CUSTOM" in texte and "UID:alice-1" in texte
        f = vcard.lire(texte)
        assert f["nom_affiche"] == "Alice Exemple-Martin" and f["telephones"] == [] and f["note"] == ""
        assert f["emails"] == ["alice@exemple.test", "a.martin@exemple.test"]
        assert texte.count("BEGIN:VCARD") == 1 and texte.count("VERSION") == 1

    def test_creer_puis_relire_et_plier(self):
        texte, uid = vcard.creer({"organisation": "Crèche des Lutins", "note": "x" * 200,
                                  "adresses": ["1 rue de l'Exemple, 75000 Paris"]})
        assert f"UID:{uid}" in texte and all(len(ligne.encode()) <= 75 for ligne in texte.split("\r\n"))
        f = vcard.lire(texte)
        assert f["nom_affiche"] == "Crèche des Lutins" and f["note"] == "x" * 200
        assert f["adresses"] == ["1 rue de l'Exemple, 75000 Paris"]

    def test_telephone_normalise(self):
        assert vcard.normaliser_telephone("+33 6 12 34 56 78") == "0612345678"
        assert vcard.normaliser_telephone("0033612345678") == "0612345678"
        assert vcard.normaliser_telephone("06.12.34.56.78") == "0612345678"


# ─── Doublons ─────────────────────────────────────────────────────────────────────────

class TestDoublons:
    def test_meme_email_ou_telephone_en_chaine(self):
        cs = [{"id": "a", "emails": ["x@exemple.test"], "telephones": []},
              {"id": "b", "emails": ["X@Exemple.test"], "telephones": ["06 12 34 56 78"]},
              {"id": "c", "emails": [], "telephones": ["+33612345678"]},
              {"id": "d", "emails": ["autre@exemple.test"], "telephones": ["112"]},
              {"id": "e", "emails": [], "telephones": ["112"]}]
        gs = doublons.groupes(cs)
        assert [sorted(g["ids"]) for g in gs] == [["a", "b", "c"]], "112 (numéro court) ne lie personne"
        assert any("x@exemple.test" in r for r in gs[0]["raisons"])

    def test_fusion_ne_perd_rien(self):
        f = doublons.fusionner_champs(
            {"nom_affiche": "Alice", "emails": ["a@exemple.test"], "telephones": ["0612345678"], "note": "n1"},
            {"nom_affiche": "Alice E.", "organisation": "Org", "emails": ["A@exemple.test", "b@exemple.test"],
             "telephones": ["+33 6 12 34 56 78", "0700000000"], "note": "n2"})
        assert f["nom_affiche"] == "Alice" and f["organisation"] == "Org"
        assert f["emails"] == ["a@exemple.test", "b@exemple.test"]
        assert f["telephones"] == ["0612345678", "0700000000"] and f["note"] == "n1\n\nn2"


# ─── Faux serveur CardDAV ─────────────────────────────────────────────────────────────

class FauxCardDav:
    def __init__(self):
        self.fiches: dict[str, tuple[str, str]] = {}    # href absolu → (etag, vcard)
        self.n = 0
        self.requetes: list[tuple[str, str]] = []

    def poser(self, nom: str, texte: str) -> str:
        self.n += 1
        self.fiches[CARNET + nom] = (f'"e{self.n}"', texte)
        return CARNET + nom

    def __call__(self, req: httpx.Request) -> httpx.Response:
        url = str(req.url)
        self.requetes.append((req.method, url))
        if req.method == "REPORT":
            reps = "".join(
                f"<d:response><d:href>{escape(h.replace('https://dav.exemple.test', ''))}</d:href><d:propstat><d:prop>"
                f"<d:getetag>{escape(e)}</d:getetag><card:address-data>{escape(v)}</card:address-data></d:prop>"
                "<d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>"
                for h, (e, v) in self.fiches.items())
            corps = ('<?xml version="1.0"?><d:multistatus xmlns:d="DAV:" '
                     f'xmlns:card="urn:ietf:params:xml:ns:carddav">{reps}</d:multistatus>')
            return httpx.Response(207, content=corps.encode())
        if req.method == "PUT":
            actuel = self.fiches.get(url)
            if req.headers.get("If-None-Match") == "*" and actuel:
                return httpx.Response(412)
            si = req.headers.get("If-Match")
            if si and si != "*" and (not actuel or actuel[0] != si):
                return httpx.Response(412)
            self.n += 1
            etag = f'"e{self.n}"'
            self.fiches[url] = (etag, req.content.decode())
            return httpx.Response(201 if not actuel else 204, headers={"ETag": etag})
        if req.method == "DELETE":
            actuel = self.fiches.get(url)
            if actuel and req.headers.get("If-Match") and req.headers["If-Match"] != actuel[0]:
                return httpx.Response(412)
            self.fiches.pop(url, None)
            return httpx.Response(204)
        return httpx.Response(405)


@pytest.fixture
def serveur(monkeypatch):
    faux = FauxCardDav()
    monkeypatch.setattr(carnet, "TRANSPORT", httpx.MockTransport(faux))
    return faux


async def _personne(db, nom) -> Utilisateur:
    u = Utilisateur(emetteur="test", sub=str(uuid.uuid4()), nom=nom, role="utilisateur")
    db.add(u)
    await db.flush()
    return u


async def _compte(db, qui) -> DavCompte:
    c = DavCompte(utilisateur_id=qui.id, libelle="Synology", url_carddav="https://dav.exemple.test/carddav/",
                  identifiant="camille", secret_chiffre=crypto.encrypt("mdp-fictif"), tls_verifier=True,
                  collections=[{"type": "carnet", "nom": "Perso", "url": CARNET, "composants": []},
                               {"type": "agenda", "nom": "Agenda", "url": "https://dav.exemple.test/cal/",
                                "composants": ["VEVENT"]}])
    db.add(c)
    await db.flush()
    return c


class TestSynchro:
    @pytest.mark.asyncio
    async def test_ajout_mise_a_jour_retrait(self, db_session, serveur):
        camille = await _personne(db_session, "Camille")
        compte = await _compte(db_session, camille)
        h1 = serveur.poser("alice.vcf", FICHE_ANDROID)
        serveur.poser("bob.vcf", "BEGIN:VCARD\r\nVERSION:3.0\r\nFN:Bob\r\nEND:VCARD\r\n")
        r = await synchro.synchroniser_compte(db_session, compte)
        assert r == {"carnets": 1, "ajoutes": 2, "modifies": 0, "retires": 0}
        assert (await synchro.synchroniser_compte(db_session, compte))["modifies"] == 0
        # Alice modifiée sur le téléphone, Bob supprimé.
        serveur.fiches[h1] = ('"e99"', FICHE_ANDROID.replace("Alice Exemple", "Alice Modifiée"))
        serveur.fiches.pop(CARNET + "bob.vcf")
        r = await synchro.synchroniser_compte(db_session, compte)
        assert (r["modifies"], r["retires"]) == (1, 1)
        noms = (await db_session.execute(select(ContactCache.nom_affiche))).scalars().all()
        assert noms == ["Alice Modifiée"] and compte.contacts_synchro_le is not None
        assert all(m == "REPORT" for m, _ in serveur.requetes), "la synchro n'écrit jamais sur le serveur"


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
    async def test_creer_modifier_supprimer_sur_le_serveur(self, client, db_session, serveur):
        app, c = client
        camille = await _personne(db_session, "Camille")
        await _compte(db_session, camille)
        _en_tant_que(app, camille)
        async with c:
            cree = await c.post("/api/contacts", json={"carnet_url": CARNET, "prenom": "Dominique", "nom": "Exemple",
                                                       "emails": ["dom@exemple.test"], "telephones": ["06 00 00 00 01"]})
            assert cree.status_code == 201, cree.text
            cid = cree.json()["id"]
            assert len(serveur.fiches) == 1, "la fiche est écrite sur le serveur (donc visible sur Android)"
            href = next(iter(serveur.fiches))
            # Le téléphone y ajoute une photo : la modification depuis Matothèque doit la garder.
            etag, texte = serveur.fiches[href]
            serveur.fiches[href] = ('"photo"', texte.replace("END:VCARD", "PHOTO;ENCODING=b:QUJD\r\nEND:VCARD"))
            await c.post("/api/contacts/synchroniser")
            mod = await c.patch(f"/api/contacts/{cid}", json={"prenom": "Dominique", "nom": "Exemple",
                                                              "organisation": "Mairie", "emails": ["dom@exemple.test"]})
            assert mod.status_code == 200, mod.text
            assert mod.json()["organisation"] == "Mairie" and mod.json()["telephones"] == []
            assert "PHOTO;ENCODING=b:QUJD" in serveur.fiches[href][1]
            cherche = (await c.get("/api/contacts", params={"q": "mairie"})).json()
            assert cherche["total"] == 1 and cherche["comptes"][0]["carnets"] == [{"url": CARNET, "nom": "Perso"}]
            par_tel = (await c.get("/api/contacts", params={"q": "+33 6 00"})).json()
            vide = await c.post("/api/contacts", json={"carnet_url": CARNET})
            sup = await c.delete(f"/api/contacts/{cid}")
        assert par_tel["total"] == 0, "le téléphone a été retiré de la fiche"
        assert vide.status_code == 422
        assert sup.status_code == 200 and serveur.fiches == {}

    @pytest.mark.asyncio
    async def test_conflit_si_modifiee_ailleurs(self, client, db_session, serveur):
        app, c = client
        camille = await _personne(db_session, "Camille")
        compte = await _compte(db_session, camille)
        h = serveur.poser("alice.vcf", FICHE_ANDROID)
        await synchro.synchroniser_compte(db_session, compte)
        cid = str((await db_session.execute(select(ContactCache.id))).scalar())
        serveur.fiches[h] = ('"autre"', FICHE_ANDROID)     # modifiée sur le téléphone, pas encore resynchronisée
        _en_tant_que(app, camille)
        async with c:
            r = await c.patch(f"/api/contacts/{cid}", json={"prenom": "Alice"})
        assert r.status_code == 409 and "ailleurs" in r.json()["detail"]
        assert serveur.fiches[h][0] == '"autre"', "rien n'a été écrasé"

    @pytest.mark.asyncio
    async def test_doublons_proposes_puis_fusion_decidee(self, client, db_session, serveur):
        app, c = client
        camille = await _personne(db_session, "Camille")
        compte = await _compte(db_session, camille)
        serveur.poser("a.vcf", FICHE_ANDROID)
        serveur.poser("b.vcf", "BEGIN:VCARD\r\nVERSION:3.0\r\nUID:b\r\nFN:A. Exemple\r\n"
                               "TEL:06 12 34 56 78\r\nEMAIL:alice.perso@exemple.test\r\nEND:VCARD\r\n")
        await synchro.synchroniser_compte(db_session, compte)
        _en_tant_que(app, camille)
        async with c:
            gs = (await c.get("/api/contacts/doublons")).json()["groupes"]
            assert len(gs) == 1 and len(serveur.fiches) == 2, "proposé, pas fusionné"
            ids = {x["nom_affiche"]: x["id"] for x in gs[0]["contacts"]}
            r = await c.post("/api/contacts/fusionner",
                             json={"garder": ids["Alice Exemple"], "retirer": ids["A. Exemple"]})
            assert r.status_code == 200, r.text
            apres = (await c.get("/api/contacts/doublons")).json()["groupes"]
            connu = (await c.get("/api/contacts/par-email", params={"adresse": "ALICE.perso@exemple.test"})).json()
            inconnu = (await c.get("/api/contacts/par-email", params={"adresse": "x@exemple.test"})).json()
        assert sorted(r.json()["emails"]) == ["alice.perso@exemple.test", "alice@exemple.test"]
        assert apres == [] and len(serveur.fiches) == 1
        assert "PHOTO" in next(iter(serveur.fiches.values()))[1]
        assert connu["contact"]["nom_affiche"] == "Alice Exemple" and inconnu["contact"] is None

    @pytest.mark.asyncio
    async def test_contacts_d_un_autre_invisibles(self, client, db_session, serveur):
        app, c = client
        camille, dominique = await _personne(db_session, "Camille"), await _personne(db_session, "Dominique")
        compte = await _compte(db_session, dominique)
        serveur.poser("a.vcf", FICHE_ANDROID)
        await synchro.synchroniser_compte(db_session, compte)
        cid = str((await db_session.execute(select(ContactCache.id))).scalar())
        _en_tant_que(app, camille)
        async with c:
            liste = (await c.get("/api/contacts")).json()
            mod = await c.patch(f"/api/contacts/{cid}", json={"prenom": "X"})
            sup = await c.delete(f"/api/contacts/{cid}")
            creer = await c.post("/api/contacts", json={"carnet_url": CARNET, "prenom": "X"})
            bidon = await c.delete("/api/contacts/pas-un-uuid")
        assert liste["total"] == 0 and liste["comptes"] == []
        assert mod.status_code == sup.status_code == creer.status_code == bidon.status_code == 404
        assert len(serveur.fiches) == 1
