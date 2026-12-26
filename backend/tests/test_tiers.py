"""Factures des tiers, étape 1 : registre des Tiers (validation, CRUD, préremplissage, accès)."""
import uuid

import pytest
from sqlalchemy import select

from models.auth import Utilisateur
from models.tiers import Tiers
from services import acces
from services import tiers as tiers_service


# ── Validation ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("brut, attendu", [
    ("edf.fr", "edf.fr"), ("@EDF.fr", "edf.fr"), (" Factures@Free-Mobile.fr ", "factures@free-mobile.fr"),
    ("no-reply@mail.veolia.fr", "no-reply@mail.veolia.fr"),
])
def test_expediteur_valide(brut, attendu):
    assert tiers_service.normaliser_expediteur(brut) == attendu


@pytest.mark.parametrize("brut", ["edf", "http://edf.fr", "a@b", "edf .fr", "@"])
def test_expediteur_refuse(brut):
    with pytest.raises(ValueError):
        tiers_service.normaliser_expediteur(brut)


def test_expediteurs_sans_doublon_ni_vide():
    assert tiers_service.normaliser_expediteurs(["edf.fr", "", "EDF.FR", "@edf.fr", "x@edf.fr"]) == ["edf.fr", "x@edf.fr"]


def test_voies_dans_l_ordre_de_preference():
    assert tiers_service.normaliser_voies(["portail", "mail", "mail"]) == ["mail", "portail"]
    with pytest.raises(ValueError):
        tiers_service.normaliser_voies(["fax"])


# ── Préremplissage ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_preremplir_idempotent_et_desactive(db_session):
    db_session.add(Tiers(nom="free", categorie="telecom", voies=["mail"], expediteurs=[]))   # déjà là (casse)
    await db_session.commit()
    assert await tiers_service.preremplir(db_session) == 5
    assert await tiers_service.preremplir(db_session) == 0
    tous = (await db_session.execute(select(Tiers))).scalars().all()
    noms = sorted(t.nom for t in tous)
    assert noms == ["Amazon", "CDC", "EDF", "Foncia", "Veolia", "free"]
    prerem = [t for t in tous if t.nom != "free"]
    assert all(not t.actif and t.expediteurs == [] for t in prerem)
    assert next(t for t in prerem if t.nom == "CDC").categorie == "autre"      # D7 ouverte


# ── Routes ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_crud(client, db_session):
    vide = (await client.get("/api/tiers")).json()
    assert vide["tiers"] == [] and "energie" in vide["categories"] and vide["voies"] == ["mail", "depot", "portail"]

    r = await client.post("/api/tiers", json={
        "nom": "  EDF  ", "categorie": "energie", "voies": ["depot", "mail"],
        "expediteurs": ["@EDF.fr", "edf.fr"], "dossier_cible": " Factures/EDF ", "periodicite": "mensuelle",
    })
    assert r.status_code == 200, r.text
    edf = r.json()
    assert (edf["nom"], edf["voies"], edf["expediteurs"], edf["dossier_cible"], edf["actif"]) == (
        "EDF", ["mail", "depot"], ["edf.fr"], "Factures/EDF", False)

    assert (await client.post("/api/tiers", json={"nom": "EDF"})).status_code == 409
    for mauvais in ({"nom": "X", "categorie": "fusee"}, {"nom": "X", "periodicite": "jamais"},
                    {"nom": "X", "expediteurs": ["pas un domaine"]}, {"nom": "X", "voies": ["fax"]}):
        assert (await client.post("/api/tiers", json=mauvais)).status_code == 422, mauvais

    r = await client.put(f"/api/tiers/{edf['id']}", json={**edf, "actif": True, "periodicite": ""})
    assert r.status_code == 200 and r.json()["actif"] is True and r.json()["periodicite"] is None

    assert (await client.put(f"/api/tiers/{uuid.uuid4()}", json={"nom": "Y"})).status_code == 404
    assert (await client.delete("/api/tiers/pas-un-id")).status_code == 400
    assert (await client.delete(f"/api/tiers/{edf['id']}")).json() == {"supprime": True}
    assert (await client.get("/api/tiers")).json()["tiers"] == []


@pytest.mark.asyncio
async def test_proprietaire(client, db_session):
    personne = Utilisateur(emetteur="", sub="sub-fictif", identifiant="marie", nom="Marie", role="utilisateur")
    db_session.add(personne)
    await db_session.commit()
    r = await client.post("/api/tiers", json={"nom": "Veolia", "proprietaire_id": str(personne.id)})
    assert r.status_code == 200 and r.json()["proprietaire_id"] == str(personne.id)
    r = await client.post("/api/tiers", json={"nom": "Foncia", "proprietaire_id": str(uuid.uuid4())})
    assert r.status_code == 400


def test_reserve_aux_administrateurs():
    for methode, chemin in (("GET", "/api/tiers"), ("POST", "/api/tiers"),
                            ("PUT", "/api/tiers/{tiers_id}"), ("DELETE", "/api/tiers/{tiers_id}")):
        assert acces.classer(methode, chemin) == acces.ADMIN
