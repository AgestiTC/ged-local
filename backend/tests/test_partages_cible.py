"""Partages & droits, étape 3 — la cible : gabarit du 13/11, décisions signées, corrections, remise à zéro."""
import copy

import pytest
from sqlalchemy import select

from models.partages_cible import DroitCible, GroupeCible, LecteurCible, PartageCible, PartageCibleDossier
from services import audit
from services.partages import gabarit

URL = "/api/rangement/partages"


async def _tous(db, modele) -> list:
    return list((await db.execute(select(modele).execution_options(populate_existing=True))).scalars())


@pytest.fixture
def auteur(monkeypatch):
    monkeypatch.setattr(audit, "auteur_courant", lambda: "tclement")
    return "tclement"


# ─── Gabarit ─────────────────────────────────────────────────────────────────────────────────────────

async def test_le_gabarit_charge_le_plan_du_13_11(db_session):
    bilan = await gabarit.charger(db_session)
    await db_session.commit()
    assert bilan["partages"]["ajoutes"] == len(gabarit.PARTAGES) and bilan["groupes"]["ajoutes"] == len(gabarit.GROUPES)
    assert bilan["droits"]["ajoutes"] == len(gabarit.DROITS) and bilan["lecteurs"]["ajoutes"] == len(gabarit.LECTEURS)
    groupes = {g.nom: g for g in await _tous(db_session, GroupeCible)}
    assert groupes["grp-famille"].membres == ["Tom", "MLB"] and groupes["grp-famille"].par == "gabarit"
    assert groupes["administrators"].membres == ["tclement"] and groupes["app-photos"].dans_acl is False
    partages = {p.nom: p for p in await _tous(db_session, PartageCible)}
    assert partages["fam-documents"].reprend[0] == {"partage": "Partage-Nas-Mato", "dossier": None}
    assert partages["pro-geco"].action == "renommer" and partages["docker"].domaine == "systeme"
    assert all(p.statut == "proposee" and p.decide_par is None for p in partages.values())
    # § 4.3 : la matrice É / L
    droits = await _tous(db_session, DroitCible)
    groupes_par_id = {g.id: g.nom for g in groupes.values()}

    def cases(nom):
        p = partages[nom]
        return {(groupes_par_id.get(d.groupe_id) or d.compte): d.droit for d in droits if d.partage_id == p.id}

    assert cases("fam-documents") == {"grp-famille": "E", "svc-ged": "L"}
    assert cases("Scan") == {"grp-famille": "E", "grp-pro": "E", "svc-ged": "L", "svc-ged-rw": "E"}
    assert cases("media") == {"grp-medias": "E", "srvplex": "L"}
    assert cases("docker") == {"administrators": "E"}
    # § 5.2 + § 6.2 : les lecteurs
    lecteurs = {x.lettre: x for x in await _tous(db_session, LecteurCible)}
    assert lecteurs["T:"].chemin.endswith("fam-documents") and lecteurs["T:"].action == "garder"
    assert lecteurs["L:"].action == "retirer" and lecteurs["L:"].chemin is None
    dossiers = await _tous(db_session, PartageCibleDossier)
    assert {d.nom for d in dossiers} == {"[MaTo]", "[Sophie]"}


async def test_recharger_le_gabarit_est_idempotent_et_respecte_les_decisions(db_session):
    await gabarit.charger(db_session)
    await db_session.commit()
    g = (await db_session.execute(select(GroupeCible).where(GroupeCible.nom == "grp-famille"))).scalar_one()
    g.statut, g.membres, g.decide_par = "validee", ["Tom", "MLB", "Sophie"], "tclement"
    p = (await db_session.execute(select(PartageCible).where(PartageCible.nom == "sys-scripts"))).scalar_one()
    p.statut = "refusee"
    h = (await db_session.execute(select(LecteurCible).where(LecteurCible.lettre == "T:"))).scalar_one()
    h.par, h.chemin = "humain", r"\\NAS-MATO\fam-documents\Tom"
    o = (await db_session.execute(select(PartageCible).where(PartageCible.nom == "pro-geco"))).scalar_one()
    o.action = "garder"              # une proposition du gabarit modifiée hors décision : le gabarit la reprend
    await db_session.commit()

    bilan = await gabarit.charger(db_session)
    await db_session.commit()
    assert bilan["partages"]["ajoutes"] == 0 and bilan["groupes"]["ajoutes"] == 0 and bilan["droits"]["ajoutes"] == 0
    assert bilan["partages"]["mis_a_jour"] == 1 and bilan["partages"]["intacts"] == len(gabarit.PARTAGES) - 1
    groupes = {x.nom: x for x in await _tous(db_session, GroupeCible)}
    assert groupes["grp-famille"].membres == ["Tom", "MLB", "Sophie"] and groupes["grp-famille"].statut == "validee"
    partages = {x.nom: x for x in await _tous(db_session, PartageCible)}
    assert partages["sys-scripts"].statut == "refusee"
    assert partages["pro-geco"].action == "renommer"
    lecteurs = {x.lettre: x for x in await _tous(db_session, LecteurCible)}
    assert lecteurs["T:"].chemin.endswith(r"\Tom") and lecteurs["T:"].par == "humain"
    assert len(await _tous(db_session, DroitCible)) == len(gabarit.DROITS)


# ─── Routes ─────────────────────────────────────────────────────────────────────────────────────────

async def test_lecture_vide_puis_gabarit_par_la_route(client):
    d = (await client.get(URL)).json()
    assert d == {"partages": [], "groupes": [], "droits": [], "lecteurs": [], "releve": None,
                 "compte": {"proposee": 0, "validee": 0, "refusee": 0},
                 "proposition": {"en_cours": None, "derniere": None}, "netsight": None}
    r = await client.post(f"{URL}/gabarit")
    assert r.status_code == 200
    d = r.json()
    assert d["bilan"]["groupes"]["ajoutes"] == len(gabarit.GROUPES)
    assert d["partages"][0]["nom"] == gabarit.PARTAGES[0]["nom"]                                  # par ordre
    fam = next(p for p in d["partages"] if p["nom"] == "fam-documents")
    assert [x["nom"] for x in fam["dossiers"]] == ["[MaTo]", "[Sophie]"]
    droit = next(x for x in d["droits"] if x["partage"] == "fam-documents" and x["groupe"] == "grp-famille")
    assert droit["droit"] == "E" and droit["par"] == "gabarit" and droit["statut"] == "proposee"
    attendu = sum(len(x) for x in (gabarit.PARTAGES, gabarit.DOSSIERS, gabarit.GROUPES, gabarit.DROITS, gabarit.LECTEURS))
    assert d["compte"] == {"proposee": attendu, "validee": 0, "refusee": 0}
    # rejouer ne double rien
    d2 = (await client.post(f"{URL}/gabarit")).json()
    assert d2["bilan"]["partages"]["ajoutes"] == 0 and len(d2["droits"]) == len(d["droits"])


async def test_le_lien_vers_les_conseils_netsight_suit_le_connecteur(client, db_session):
    """Demande de Thomas du 23/12 : un lien vers les conseils d'autorisations de NetSight (fiche du site, onglet NAS,
    panneau « Comptes et droits »). Sans connecteur : null ; avec : l'URL du site et le chemin restant, en clair."""
    from models.netsight import NetsightConnecteur
    assert (await client.get(URL)).json()["netsight"] is None
    db_session.add(NetsightConnecteur(url="https://netsight.fictif", site_id=7))
    await db_session.commit()
    n = (await client.get(URL)).json()["netsight"]
    assert n == {"url": "https://netsight.fictif/sites/7?onglet=nas", "chemin": "NAS › icône à côté de « NAS Synology » › Comptes et droits"}


async def test_decision_horodatee_et_signee(client, auteur):
    d = (await client.post(f"{URL}/gabarit")).json()
    g = next(x for x in d["groupes"] if x["nom"] == "grp-famille")
    r = await client.put(f"{URL}/groupes/{g['id']}/decision", json={"statut": "validee"})
    assert r.status_code == 200
    j = r.json()
    assert j["statut"] == "validee" and j["decide_par"] == "tclement" and j["decide_le"]
    assert j["raison"] == g["raison"]                                     # la raison du gabarit reste
    r = await client.put(f"{URL}/groupes/{g['id']}/decision", json={"statut": "refusee", "raison": "on garde photo"})
    assert r.json()["statut"] == "refusee" and r.json()["raison"] == "on garde photo"
    compte = (await client.get(URL)).json()["compte"]
    assert compte["refusee"] == 1
    r = await client.put(f"{URL}/groupes/{g['id']}/decision", json={"statut": "proposee"})
    assert r.json()["statut"] == "proposee" and r.json()["decide_par"] is None and r.json()["decide_le"] is None
    assert (await client.put(f"{URL}/groupes/{g['id']}/decision", json={"statut": "en_place"})).status_code == 400
    assert (await client.put(f"{URL}/groupes/999999/decision", json={"statut": "validee"})).status_code == 404
    assert (await client.put(f"{URL}/inconnu/{g['id']}/decision", json={"statut": "validee"})).status_code == 404
    compte = (await client.get(URL)).json()["compte"]
    assert compte["validee"] == 0 and compte["refusee"] == 0


async def test_correction_humaine(client, auteur):
    d = (await client.post(f"{URL}/gabarit")).json()
    p = next(x for x in d["partages"] if x["nom"] == "fam-a-trier")
    r = await client.patch(f"{URL}/partages/{p['id']}",
                           json={"nom": " bkp-a-trier ", "domaine": "bkp", "description": "le vrac du vieux disque"})
    assert r.status_code == 200
    j = r.json()
    assert j["nom"] == "bkp-a-trier" and j["domaine"] == "bkp" and j["par"] == "humain" and j["statut"] == "validee"
    assert j["decide_par"] == "tclement" and j["decide_le"]
    assert (await client.patch(f"{URL}/partages/{p['id']}", json={"domaine": "perso"})).status_code == 400
    assert (await client.patch(f"{URL}/partages/{p['id']}", json={"statut": "refusee"})).status_code == 400
    assert (await client.patch(f"{URL}/partages/{p['id']}", json={"nom": "  "})).status_code == 400
    assert (await client.patch(f"{URL}/partages/{p['id']}", json={})).status_code == 400
    assert (await client.patch(f"{URL}/partages/{p['id']}", json={"nom": "pro-geco"})).status_code == 409   # nom déjà pris
    assert (await client.get(URL)).json()["compte"]["validee"] == 1                                        # rien de cassé après
    lect = next(x for x in d["lecteurs"] if x["lettre"] == "T:")
    r = await client.patch(f"{URL}/lecteurs/{lect['id']}", json={"poste": "PC-GAME", "action": "garder"})
    assert r.json()["poste"] == "PC-GAME" and r.json()["par"] == "humain"
    dr = next(x for x in d["droits"] if x["partage"] == "media" and x["compte"] == "srvplex")
    assert (await client.patch(f"{URL}/droits/{dr['id']}", json={"droit": "E"})).json()["droit"] == "E"
    assert (await client.patch(f"{URL}/droits/{dr['id']}", json={"droit": "RW"})).status_code == 400
    # le gabarit rechargé ne reprend pas la main sur ces lignes
    d2 = (await client.post(f"{URL}/gabarit")).json()
    assert next(x for x in d2["partages"] if x["id"] == p["id"])["nom"] == "bkp-a-trier"
    assert next(x for x in d2["lecteurs"] if x["id"] == lect["id"])["poste"] == "PC-GAME"


async def test_remise_a_zero_d_un_volet(client, auteur, db_session):
    d = (await client.post(f"{URL}/gabarit")).json()
    g = next(x for x in d["groupes"] if x["nom"] == "grp-pro")
    await client.put(f"{URL}/groupes/{g['id']}/decision", json={"statut": "validee"})
    r = await client.post(f"{URL}/groupes/remise-a-zero", json={"tout": False})
    assert r.status_code == 200 and r.json()["effacees"] == len(gabarit.GROUPES) - 1
    assert [x["nom"] for x in r.json()["groupes"]] == ["grp-pro"]
    # les droits des groupes effacés sont partis avec eux ; ceux de grp-pro et des comptes de service restent
    assert all(x["groupe"] in (None, "grp-pro") for x in r.json()["droits"])
    assert any(x["groupe"] == "grp-pro" for x in r.json()["droits"])
    assert any(x["compte"] == "svc-ged" for x in r.json()["droits"])
    r = await client.post(f"{URL}/partages/remise-a-zero", json={"tout": True})
    assert r.json()["partages"] == [] and r.json()["droits"] == []
    assert not await _tous(db_session, PartageCibleDossier)
    assert len(r.json()["lecteurs"]) == len(gabarit.LECTEURS)          # un autre volet, intact
    assert (await client.post(f"{URL}/inconnu/remise-a-zero", json={})).status_code == 404


async def test_tout_valider_un_volet(client, auteur):
    """« Tout valider ce volet » (étape 5) : les propositions ouvertes passent validées et signées ; une ligne refusée
    ne bouge pas, même citée ; une sous-liste d'ids ne valide qu'elle."""
    d = (await client.post(f"{URL}/gabarit")).json()
    refuse = d["lecteurs"][0]
    await client.put(f"{URL}/lecteurs/{refuse['id']}/decision", json={"statut": "refusee"})
    seul = d["groupes"][0]
    r = await client.post(f"{URL}/groupes/valider-tout", json={"ids": [seul["id"]]})
    assert r.status_code == 200 and r.json()["validees"] == 1
    groupes = {g["id"]: g for g in r.json()["groupes"]}
    assert groupes[seul["id"]]["statut"] == "validee" and groupes[seul["id"]]["decide_par"] == auteur
    assert sum(1 for g in groupes.values() if g["statut"] == "proposee") == len(gabarit.GROUPES) - 1
    r = await client.post(f"{URL}/lecteurs/valider-tout", json={})
    assert r.json()["validees"] == len(gabarit.LECTEURS) - 1
    lecteurs = {x["id"]: x for x in r.json()["lecteurs"]}
    assert lecteurs[refuse["id"]]["statut"] == "refusee"                       # une décision prise reste prise
    assert all(x["statut"] == "validee" and x["decide_le"] for x in lecteurs.values() if x["id"] != refuse["id"])
    assert r.json()["compte"]["proposee"] == len(gabarit.PARTAGES) + len(gabarit.DOSSIERS) + len(gabarit.DROITS) + len(gabarit.GROUPES) - 1
    assert (await client.post(f"{URL}/inconnu/valider-tout", json={})).status_code == 404


async def test_la_lecture_montre_le_dernier_releve_netsight(client, db_session):
    from services.netsight import releves
    from tests.test_netsight import EXPORT

    await releves.enregistrer(db_session, copy.deepcopy(EXPORT), "import")
    await db_session.commit()
    d = (await client.get(URL)).json()
    assert d["releve"]["site_nom"] == EXPORT["site"]["nom"]
    assert d["releve"]["nb_partages"] == len(EXPORT["shares"])
