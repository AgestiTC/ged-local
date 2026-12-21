"""Connecteur NetSight (plan Partages & droits, étape 2) — contre un faux NetSight. Données fictives, aucun réseau."""
import copy
import json
import uuid

import httpx
import pytest
from sqlalchemy import select

from models.netsight import NasReleve, NetsightConnecteur
from services import crypto
from services.netsight import client as netsight
from services.netsight import releves

URL = "http://192.168.42.83:8095"
CLE = "ns_cle_fictive_ABC123"
SITE = 7

EXPORT = {
    "schema": 1,
    "site": {"id": SITE, "nom": "MATO", "identifiant": "mato"},
    "releve_le": "2026-12-21T10:00:00+00:00",
    "hostname": "NAS-FICTIF",
    "actif": True, "raison": None,
    "comptes": [{"nom": "alice", "actif": True, "expiration": None, "description": "", "connexion_interdite": False,
                 "derniere_connexion": None},
                {"nom": "svc-ged", "actif": True, "expiration": None, "description": "lecture GED", "connexion_interdite": True,
                 "derniere_connexion": None}],
    "groupes": [{"nom": "famille", "description": "", "membres": ["alice"]}],
    "shares": [
        {"name": "docker", "volume": "/volume1", "comment": "", "hidden": False, "encryption": False,
         "permissions": [{"name": "everyone", "is_group": True, "permission": "RW"}],
         "acl": [{"titulaire": "group", "nom": "everyone", "effet": "allow", "lecture": True, "ecriture": True,
                  "traversee": True, "administration": False, "heritage": True}], "acl_erreur": None},
        {"name": "homes", "volume": "/volume1", "comment": "", "hidden": True, "encryption": False,
         "permissions": [{"name": "alice", "is_group": False, "permission": "RW"}], "acl": [], "acl_erreur": None},
    ],
    "erreurs": {},
    "diagnostic": {"actif": True, "criteres": [{"code": "everyone_rw", "libelle": "…", "nature": "faute", "etat": "alerte",
                                                  "raison": None, "objets": ["docker"]}],
                   "par_partage": {}, "comptes": [], "resume": {"alerte": 1, "ok": 3, "non_mesure": 0}},
}


class FauxNetsight:
    """La route `export-droits` de NetSight 0.4.217, en petit."""

    def __init__(self):
        self.export = copy.deepcopy(EXPORT)
        self.demandes: list[httpx.Request] = []
        self.eteint = False
        self.sans_cle = False
        self.site_lie = SITE
        self.code_force: int | None = None
        self.corps_force: bytes | None = None

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.demandes.append(req)
        if self.eteint:
            raise httpx.ConnectError("refusé", request=req)
        if self.code_force is not None:
            return httpx.Response(self.code_force, content=self.corps_force or b"")
        morceaux = req.url.path.strip("/").split("/")
        if morceaux[:2] != ["api", "sites"] or morceaux[3:] != ["nas", "export-droits"]:
            return httpx.Response(401, json={"detail": "Non authentifié"})
        if self.sans_cle:
            return httpx.Response(503, json={"detail": "Aucune clé de lecture Matothèque n'est générée."})
        if req.headers.get("X-NetSight-Lecture") != CLE or int(morceaux[2]) != self.site_lie:
            return httpx.Response(403, json={"detail": "Clé de lecture refusée"})
        return httpx.Response(200, json=self.export)


@pytest.fixture
def faux(monkeypatch):
    f = FauxNetsight()
    monkeypatch.setattr(netsight, "TRANSPORT", httpx.MockTransport(f))
    return f


async def _regler(db, cle=CLE, site=SITE):
    db.add(NetsightConnecteur(url=URL, site_id=site, cle_chiffree=crypto.encrypt(cle)))
    await db.commit()


async def _tous(db, modele) -> list:
    return list((await db.execute(select(modele).execution_options(populate_existing=True))).scalars())


# ─── Client ──────────────────────────────────────────────────────────────────────────────────────────

async def test_client_lit_l_export_avec_la_cle_dans_l_en_tete(faux):
    async with netsight.ClientNetsight(URL + "/", CLE) as n:
        d = await n.export_droits(SITE)
    assert d["site"]["nom"] == "MATO" and len(d["shares"]) == 2
    (req,) = faux.demandes
    assert req.headers["X-NetSight-Lecture"] == CLE and req.url.path == f"/api/sites/{SITE}/nas/export-droits"
    assert req.url.host == "192.168.42.83" and req.url.port == 8095


async def test_client_distingue_les_refus(faux):
    with pytest.raises(netsight.CleRefusee):
        async with netsight.ClientNetsight(URL, "mauvaise") as n:
            await n.export_droits(SITE)
    with pytest.raises(netsight.CleRefusee, match="autre site"):
        async with netsight.ClientNetsight(URL, CLE) as n:
            await n.export_droits(SITE + 1)
    faux.sans_cle = True
    with pytest.raises(netsight.SansCle, match="Aucune clé"):
        async with netsight.ClientNetsight(URL, CLE) as n:
            await n.export_droits(SITE)
    faux.sans_cle, faux.eteint = False, True
    with pytest.raises(netsight.NetsightInjoignable):
        async with netsight.ClientNetsight(URL, CLE) as n:
            await n.export_droits(SITE)
    faux.eteint, faux.code_force = False, 404
    with pytest.raises(netsight.ErreurNetsight, match="ne connaît pas ce site"):
        async with netsight.ClientNetsight(URL, CLE) as n:
            await n.export_droits(SITE)
    faux.code_force, faux.corps_force = 200, b"<html>pas du json"
    with pytest.raises(netsight.ErreurNetsight, match="JSON"):
        async with netsight.ClientNetsight(URL, CLE) as n:
            await n.export_droits(SITE)


async def test_client_refuse_une_adresse_publique_ou_une_cle_vide(faux):
    with pytest.raises(netsight.ErreurNetsight, match="réseau local"):
        async with netsight.ClientNetsight("http://93.184.216.34:8095", CLE):
            pass
    with pytest.raises(netsight.CleRefusee):
        async with netsight.ClientNetsight(URL, "   "):
            pass
    with pytest.raises(netsight.ErreurNetsight):
        netsight.lire_url("http://192.168.42.83:8095/api")
    assert not faux.demandes   # rien n'est parti


async def test_client_plafonne_la_reponse(faux, monkeypatch):
    monkeypatch.setattr(netsight, "REPONSE_MAX", 100)
    with pytest.raises(netsight.ErreurNetsight, match="volumineuse"):
        async with netsight.ClientNetsight(URL, CLE) as n:
            await n.export_droits(SITE)


# ─── Relevés ─────────────────────────────────────────────────────────────────────────────────────────

def test_valider_refuse_ce_qui_n_est_pas_un_export():
    for mauvais in ([], {"schema": 2}, {"schema": 1}, {"schema": 1, "site": {"id": 1}},
                    {"schema": 1, "site": {"id": 1}, "shares": [], "actif": "oui"},
                    {**EXPORT, "comptes": "alice"}):
        with pytest.raises(releves.ReleveInvalide):
            releves.valider(mauvais)
    assert releves.valider(copy.deepcopy(EXPORT))["actif"] is True


def test_empreinte_ignore_l_ordre_des_cles():
    a = {"schema": 1, "site": {"id": 1, "nom": "x"}}
    b = {"site": {"nom": "x", "id": 1}, "schema": 1}
    assert releves.empreinte(a) == releves.empreinte(b)
    assert releves.empreinte(a) != releves.empreinte({**a, "schema": 2})


async def test_enregistrer_garde_le_releve_et_ne_double_pas(db_session):
    r, nouveau = await releves.enregistrer(db_session, copy.deepcopy(EXPORT), "netsight")
    await db_session.commit()
    assert nouveau and r.nb_comptes == 2 and r.nb_groupes == 1 and r.nb_partages == 2 and r.actif
    assert r.hostname == "NAS-FICTIF" and r.site_nom == "MATO" and r.releve_le is not None
    assert r.donnees["shares"][0]["acl"][0]["nom"] == "everyone"   # gardé tel quel
    r2, nouveau2 = await releves.enregistrer(db_session, copy.deepcopy(EXPORT), "netsight")
    assert not nouveau2 and r2.id == r.id
    modifie = copy.deepcopy(EXPORT)
    modifie["shares"].append({"name": "photo", "permissions": [], "acl": []})
    r3, nouveau3 = await releves.enregistrer(db_session, modifie, "import")
    await db_session.commit()
    assert nouveau3 and r3.id != r.id and r3.nb_partages == 3 and r3.source == "import"
    assert (await releves.dernier(db_session)).id == r3.id
    assert releves.resume(r3)["nb_alertes"] == 1


async def test_enregistrer_un_releve_module_inactif(db_session):
    inactif = {**copy.deepcopy(EXPORT), "actif": False, "raison": "Module non activé", "comptes": None, "groupes": None,
               "shares": [], "diagnostic": None}
    r, _ = await releves.enregistrer(db_session, inactif, "netsight")
    assert r.actif is False and r.nb_comptes is None and r.nb_groupes is None and r.nb_partages == 0
    assert releves.resume(r)["raison"] == "Module non activé" and releves.resume(r)["nb_alertes"] is None


# ─── Routes ─────────────────────────────────────────────────────────────────────────────────────────

async def test_reglages_la_cle_ne_ressort_jamais(db_session, client, faux):
    assert (await client.get("/api/netsight/reglages")).json() == {"reglages": None, "dernier_releve": None}
    corps = {"url": URL + "/", "site_id": SITE}
    assert (await client.put("/api/netsight/reglages", json=corps)).status_code == 400          # pas de clé la 1re fois
    publique = {**corps, "url": "http://93.184.216.34:8095", "cle": CLE}
    assert (await client.put("/api/netsight/reglages", json=publique)).status_code == 400       # adresse publique
    assert (await client.put("/api/netsight/reglages", json={**corps, "cle": "clé accentuée"})).status_code == 400
    r = await client.put("/api/netsight/reglages", json={**corps, "cle": CLE})
    assert r.status_code == 200
    assert r.json()["reglages"] == {"url": URL, "site_id": SITE, "cle_definie": True, "dernier_essai": None, "dernier_etat": None}
    t = await client.post("/api/netsight/reglages/tester")
    assert t.json()["ok"] and "MATO, 2 comptes, 1 groupes, 2 partages" in t.json()["message"]
    assert t.json()["reglages"]["dernier_etat"] == "ok" and t.json()["reglages"]["dernier_essai"]
    assert t.json()["dernier_releve"] is None   # tester ne garde rien
    textes = [r.text, t.text, (await client.get("/api/netsight/reglages")).text]
    assert not any(CLE in x for x in textes)
    (c,) = await _tous(db_session, NetsightConnecteur)
    assert CLE not in c.cle_chiffree
    # Autre adresse sans la clé : refusé, sinon l'ancienne clé partirait vers un serveur inconnu.
    r = await client.put("/api/netsight/reglages", json={**corps, "url": "http://192.168.42.99:8095"})
    assert r.status_code == 400 and "ressaisis" in r.json()["detail"]
    # Changer de site en gardant la clé : accepté (NetSight dira 403 si la clé est liée à l'autre site).
    r = await client.put("/api/netsight/reglages", json={**corps, "site_id": SITE + 1})
    assert r.status_code == 200 and r.json()["reglages"]["site_id"] == SITE + 1
    t = await client.post("/api/netsight/reglages/tester")
    assert not t.json()["ok"] and t.json()["reglages"]["dernier_etat"] == "refuse" and CLE not in t.text
    assert (await client.delete("/api/netsight/reglages")).json() == {"supprime": True}
    assert (await client.delete("/api/netsight/reglages")).json() == {"supprime": False}
    assert (await client.post("/api/netsight/reglages/tester")).status_code == 409
    assert (await client.post("/api/netsight/releve")).status_code == 409


async def test_tester_quand_le_module_est_inactif(db_session, client, faux):
    await _regler(db_session)
    faux.export.update(actif=False, raison="Module « comptes et droits » non activé", comptes=None, groupes=None,
                       shares=[], diagnostic=None)
    t = await client.post("/api/netsight/reglages/tester")
    assert t.json()["ok"] and "non activé" in t.json()["message"]


async def test_releve_est_garde_puis_pas_double(db_session, client, faux):
    await _regler(db_session)
    r = await client.post("/api/netsight/releve")
    assert r.status_code == 200 and r.json()["nouveau"] is True
    rel = r.json()["releve"]
    assert rel["source"] == "netsight" and rel["nb_partages"] == 2 and rel["nb_alertes"] == 1 and rel["site_nom"] == "MATO"
    r2 = await client.post("/api/netsight/releve")
    assert r2.json()["nouveau"] is False and r2.json()["releve"]["id"] == rel["id"]
    assert len(await _tous(db_session, NasReleve)) == 1
    etat = (await client.get("/api/netsight/reglages")).json()
    assert etat["reglages"]["dernier_etat"] == "ok" and etat["dernier_releve"]["id"] == rel["id"]
    liste = (await client.get("/api/netsight/releves")).json()["releves"]
    assert [x["id"] for x in liste] == [rel["id"]]
    d = (await client.get(f"/api/netsight/releves/{rel['id']}/donnees")).json()
    assert d["donnees"]["comptes"][1]["nom"] == "svc-ged" and d["nb_comptes"] == 2
    assert (await client.get(f"/api/netsight/releves/{uuid.uuid4()}/donnees")).status_code == 404
    assert (await client.get("/api/netsight/releves/pas-un-id/donnees")).status_code == 404


async def test_releve_en_echec_garde_l_etat_sans_la_cle(db_session, client, faux):
    await _regler(db_session)
    faux.eteint = True
    r = await client.post("/api/netsight/releve")
    assert r.status_code == 503 and "injoignable" in r.json()["detail"]
    assert (await client.get("/api/netsight/reglages")).json()["reglages"]["dernier_etat"] == "injoignable"
    faux.eteint, faux.sans_cle = False, True
    r = await client.post("/api/netsight/releve")
    assert r.status_code == 502 and "Aucune clé" in r.json()["detail"]
    assert (await client.get("/api/netsight/reglages")).json()["reglages"]["dernier_etat"] == "sans_cle"
    faux.sans_cle, faux.code_force, faux.corps_force = False, 200, json.dumps({"schema": 9}).encode()
    r = await client.post("/api/netsight/releve")
    assert r.status_code == 502 and "Schéma" in r.json()["detail"]
    assert (await client.get("/api/netsight/reglages")).json()["reglages"]["dernier_etat"].startswith("erreur : Schéma")
    assert not await _tous(db_session, NasReleve)
    assert CLE not in r.text


async def test_releve_avec_une_cle_illisible_en_base(db_session, client, faux, monkeypatch):
    """Clé chiffrée avec une autre clé maître (secret_key changé) : erreur claire, pas de 500."""
    await _regler(db_session)

    def _casse(_):
        raise crypto.ErreurCrypto("Secret illisible : la clé maître a changé.")
    monkeypatch.setattr(crypto, "decrypt", _casse)
    r = await client.post("/api/netsight/releve")
    assert r.status_code == 502 and "clé maître" in r.json()["detail"]


async def test_import_d_un_releve_json(db_session, client, faux):
    fichier = ("export.json", json.dumps(EXPORT).encode(), "application/json")
    r = await client.post("/api/netsight/releve/import", files={"fichier": fichier})
    assert r.status_code == 200 and r.json()["nouveau"] and r.json()["releve"]["source"] == "import"
    assert (await client.get("/api/netsight/reglages")).json()["dernier_releve"]["source"] == "import"   # sans réglages
    r = await client.post("/api/netsight/releve/import", files={"fichier": ("x.json", b"pas du json", "application/json")})
    assert r.status_code == 400 and "JSON" in r.json()["detail"]
    r = await client.post("/api/netsight/releve/import", files={"fichier": ("x.json", b'{"schema": 3}', "application/json")})
    assert r.status_code == 400 and "Schéma" in r.json()["detail"]
    assert len(await _tous(db_session, NasReleve)) == 1
    assert not faux.demandes   # l'import ne parle pas à NetSight


async def test_tables_declarees_dans_les_modeles():
    import models
    assert "NasReleve" in models.__all__ and "NetsightConnecteur" in models.__all__
