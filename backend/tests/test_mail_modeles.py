"""Modèles de mail (plan mails, étape 16) : défauts retouchables avec ↺, modèles à soi, marqueurs."""
import pytest

from services.mail import modeles
from tests.test_mail_releve import CAMILLE, DOMINIQUE, _en_tant_que, client  # noqa: F401 — fixture


# ─── Pur ───────────────────────────────────────────────────────────────────────────────

def test_valider_nettoie_et_refuse():
    v = modeles.valider("  Relance   douce ", " Suite  à ", "Bonjour [[EXPEDITEUR]],\r\n\r\nMerci.  \n")
    assert v == {"nom": "Relance douce", "objet": "Suite à", "texte": "Bonjour [[EXPEDITEUR]],\n\nMerci."}
    for nom, texte, motif in (("", "x", "nom"), ("x", "  ", "vide"), ("x", "Bonjour [[CIVILITE]]", "CIVILITE")):
        with pytest.raises(modeles.ErreurModele, match=motif):
            modeles.valider(nom, "", texte)
    with pytest.raises(modeles.ErreurModele, match="LOGO"):
        modeles.valider("x", "[[MAIL_LOGO_ENTETE]]", "texte")


def test_les_defauts_n_utilisent_que_des_marqueurs_connus():
    for d in modeles.DEFAUTS.values():
        assert modeles.valider(d["nom"], d["objet"], d["texte"]) == d


def test_marqueurs_inconnus_sans_doublon():
    assert modeles.marqueurs_inconnus("[[A]] [[PRENOM]] [[A]]", "[[B]]") == ["A", "B"]


# ─── Routes ────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_defaut_retouche_puis_revenir_au_defaut(client, db_session):
    app, http = client
    _en_tant_que(app, CAMILLE)
    r = (await http.get("/api/mail/modeles")).json()
    assert [m["id"] for m in r["modeles"]] == [f"defaut:{k}" for k in modeles.DEFAUTS]
    assert {x["cle"] for x in r["marqueurs"]} == set(modeles.MARQUEURS)
    relance = "defaut:relance"
    r = await http.put(f"/api/mail/modeles/{relance}",
                       json={"nom": "Relance", "objet": "Relance", "texte": "Bonjour, une relance."})
    m = next(x for x in r.json()["modeles"] if x["id"] == relance)
    assert (m["modifie"], m["texte"], m["defaut"]["texte"]) == (True, "Bonjour, une relance.",
                                                              modeles.DEFAUTS["relance"]["texte"])
    # La retouche est PERSONNELLE.
    _en_tant_que(app, DOMINIQUE)
    m = next(x for x in (await http.get("/api/mail/modeles")).json()["modeles"] if x["id"] == relance)
    assert m["modifie"] is False
    # ↺ revenir au défaut
    _en_tant_que(app, CAMILLE)
    r = await http.delete(f"/api/mail/modeles/{relance}")
    m = next(x for x in r.json()["modeles"] if x["id"] == relance)
    assert (m["modifie"], m["texte"]) == (False, modeles.DEFAUTS["relance"]["texte"])
    assert (await http.delete(f"/api/mail/modeles/{relance}")).status_code == 409
    assert (await http.put("/api/mail/modeles/defaut:inconnu", json={"nom": "x", "texte": "y"})).status_code == 404


@pytest.mark.asyncio
async def test_retoucher_jusqu_au_defaut_ne_garde_pas_de_copie(client, db_session):
    app, http = client
    _en_tant_que(app, CAMILLE)
    d = modeles.DEFAUTS["remerciement"]
    await http.put("/api/mail/modeles/defaut:remerciement", json={**d, "texte": d["texte"] + " Merci !"})
    r = await http.put("/api/mail/modeles/defaut:remerciement", json=d)
    assert next(x for x in r.json()["modeles"] if x["id"] == "defaut:remerciement")["modifie"] is False


@pytest.mark.asyncio
async def test_modele_a_soi_personnel(client, db_session):
    app, http = client
    _en_tant_que(app, CAMILLE)
    r = await http.post("/api/mail/modeles",
                        json={"nom": "Devis", "objet": "Votre devis", "texte": "Bonjour [[EXPEDITEUR]], voici le devis."})
    assert r.status_code == 200
    mid = r.json()["id"]
    mien = next(x for x in r.json()["modeles"] if x["id"] == mid)
    assert (mien["a_moi"], mien["objet"]) == (True, "Votre devis")
    assert (await http.post("/api/mail/modeles", json={"nom": "x", "texte": "[[INCONNU]]"})).status_code == 422
    r = await http.put(f"/api/mail/modeles/{mid}", json={"nom": "Devis", "texte": "Bonjour, le devis."})
    assert next(x for x in r.json()["modeles"] if x["id"] == mid)["texte"] == "Bonjour, le devis."
    _en_tant_que(app, DOMINIQUE)
    assert mid not in [x["id"] for x in (await http.get("/api/mail/modeles")).json()["modeles"]]
    assert (await http.put(f"/api/mail/modeles/{mid}", json={"nom": "x", "texte": "y"})).status_code == 404
    assert (await http.delete(f"/api/mail/modeles/{mid}")).status_code == 404
    _en_tant_que(app, CAMILLE)
    r = await http.delete(f"/api/mail/modeles/{mid}")
    assert mid not in [x["id"] for x in r.json()["modeles"]]
