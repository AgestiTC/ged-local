"""Partages & droits, étape 6 — les sorties : feuille de route DSM ordonnée, référence NetSight, scripts `net use`.

Acceptation du plan : la feuille d'un jeu validé ne retire aucune personne d'une ACL avant que son groupe n'y soit ; la
référence a la forme que `services/acces_nas.instantane` de NetSight compare ; le `.cmd` ne contient que des `net use`.
Jeu : le gabarit du 13/11 entièrement validé face au relevé de test du NAS MATO.
"""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import pytest
from sqlalchemy import update

from models.partages_cible import DroitCible, GroupeCible, LecteurCible, PartageCible, PartageCibleDossier
from services import audit
from services.netsight import releves
from services.partages import gabarit, sorties

JEU = Path(__file__).parent / "donnees" / "nas_mato_audit_2026_11.json"
URL = "/api/rangement/partages/sorties"


def _releve() -> dict:
    a = json.loads(JEU.read_text(encoding="utf-8"))
    return {"schema": 1, "site": {"id": 1, "nom": "MATO", "identifiant": "mato"}, "releve_le": "2026-11-30T10:00:00+00:00",
            "hostname": a["hostname"], "actif": True, "raison": None, "comptes": a["comptes"], "groupes": a["groupes"],
            "shares": a["shares"], "erreurs": {}}


async def _tout_valider(db) -> None:
    for modele in (PartageCible, PartageCibleDossier, GroupeCible, DroitCible, LecteurCible):
        await db.execute(update(modele).values(statut="validee", decide_par="tclement"))
    await db.commit()


@pytest.fixture
async def cible_validee(db_session, monkeypatch):
    monkeypatch.setattr(audit, "auteur_courant", lambda: "tclement")
    await gabarit.charger(db_session)
    await releves.enregistrer(db_session, _releve(), "import")
    await _tout_valider(db_session)
    return await sorties.charger(db_session)


def _index(gestes, **crit):
    return [i for i, g in enumerate(gestes) if all(getattr(g, k) == v for k, v in crit.items())]


# ─── La feuille de route ──────────────────────────────────────────────────────────────────────────────

async def test_feuille_ordre_des_gestes(cible_validee):
    gestes = sorties.feuille_de_route(cible_validee)
    assert gestes and gestes == sorted(gestes, key=lambda g: g.phase)
    types = {g.type for g in gestes}
    assert {"retirer_everyone", "creer_groupe", "ajouter_ace", "retirer_ace", "svc_ged", "verification", "retirer_ace_homes",
            "renommer", "lecteurs", "bilan", "creer_partage", "membres_groupe"} <= types
    # 1. everyone : docker en premier, pile par pile ; Associations aussi (le gabarit le dit)
    assert gestes[0].type == "retirer_everyone" and gestes[0].partage == "docker" and "pile" in gestes[0].detail.lower()
    assert "Associations" in {g.partage for g in gestes if g.type == "retirer_everyone"}
    # 2. aucune personne retirée d'une ACL avant que son groupe n'y soit : tout « ajouter » d'un partage précède tout « retirer »
    for g in gestes:
        if g.type in ("retirer_ace", "retirer_ace_homes"):
            ajouts = _index(gestes, type="ajouter_ace", partage=g.partage)
            retrait = gestes.index(g)
            assert all(i < retrait for i in ajouts), (g.titre, [gestes[i].titre for i in ajouts])
    # Partage-Nas-Mato : grp-famille ajouté, puis Tom, MLB et le groupe photo retirés, puis renommage (sans dépendance de service)
    ajout = _index(gestes, type="ajouter_ace", partage="Partage-Nas-Mato")
    retraits = _index(gestes, type="retirer_ace", partage="Partage-Nas-Mato")
    renommage = _index(gestes, type="renommer", partage="Partage-Nas-Mato")
    assert ajout and retraits and renommage and max(ajout) < min(retraits) < renommage[0]
    assert "grp-famille" in gestes[ajout[0]].titre
    assert {gestes[i].titre.split()[1] for i in retraits} == {"MLB", "Tom", "photo"}
    assert gestes[renommage[0]].phase == 9
    # 3. homes : rien n'est ajouté à la racine ; l'ACE Tom part en phase 8, après la bascule GED (phase 7)
    assert not _index(gestes, type="ajouter_ace", partage="homes")
    tom_homes = _index(gestes, type="retirer_ace_homes")
    bascule = _index(gestes, type="verification")
    assert tom_homes and bascule and bascule[0] < tom_homes[0]
    assert "Tom" in gestes[tom_homes[0]].titre and gestes[tom_homes[0]].phase == 8
    # 4. svc-ged : dossier par dossier (phase 7), jamais un ajout à la racine
    assert all(g.phase == 7 for g in gestes if g.type == "svc_ged")
    assert not any(" à svc-ged sur " in g.titre for g in gestes if g.type == "ajouter_ace")
    assert any(" à svc-ged-rw sur Scan" in g.titre for g in gestes if g.type == "ajouter_ace")   # lui, à la racine : service propre
    # 5. renommages branchés (Partage-Geco : Hybrid Share ; Rapport-PDF : licitis) après les simples
    simples = [g.partage for g in gestes if g.type == "renommer" and g.phase == 9]
    branches = [g.partage for g in gestes if g.type == "renommer" and g.phase == 10]
    assert {"Partage-Nas-Mato", "Associations", "Formation", "Applications"} <= set(simples)
    assert {"Partage-Geco", "Rapport-PDF", "script", "HA-Data", "ha-backups"} <= set(branches)
    assert max(_index(gestes, phase=9)) < min(_index(gestes, phase=10))
    # 6. administrators : admin, ServiceHA, netsight à retirer (D7), en phase 6 ; grp-famille à créer avec ses membres
    admins = next(g for g in gestes if g.type == "membres_groupe" and g.titre.startswith("Retirer") and "administrators" in g.titre)
    assert admins.phase == 6 and "D7" in admins.detail
    assert all(m in admins.titre for m in ("admin", "ServiceHA", "netsight"))
    famille = next(g for g in gestes if g.type == "creer_groupe" and "grp-famille" in g.titre)
    assert "Tom, MLB" in famille.detail
    # 7. partages nouveaux (pro-agesti, fam-a-trier) : à créer, irréversible, déplacement par le Rangement
    agesti = next(g for g in gestes if g.type == "creer_partage" and g.partage == "pro-agesti")
    assert agesti.reversible is False and "Rangement" in agesti.detail and "homes/Tom/[01.Agesti]" in agesti.detail
    # 8. lecteurs de Tom, puis le bilan en dernier
    assert [g.type for g in gestes[-2:]] == ["bilan", "bilan"]
    lecteurs = next(g for g in gestes if g.type == "lecteurs")
    assert "Tom" in lecteurs.titre and "5 lecteur(s) à (re)monter, 3 à retirer" in lecteurs.detail
    # chaque geste cite sa justification
    assert all(g.justification for g in gestes if g.type != "bilan")


async def test_feuille_markdown_et_sans_rien(cible_validee, db_session):
    gestes = sorties.feuille_de_route(cible_validee)
    md = sorties.feuille_markdown(cible_validee, gestes, "tclement")
    assert md.startswith("# Feuille de route DSM") and "pour tclement" in md
    assert "encore à décider : 0." in md and "## Phase 1 — Protéger" in md and "## Phase 12 — Bilan" in md
    assert "| 1 | **Retirer everyone de l'ACL de docker** |" in md
    # une ligne remise en question n'y figure plus, et la feuille le dit
    await db_session.execute(update(DroitCible).values(statut="proposee"))
    await db_session.commit()
    c = await sorties.charger(db_session)
    md2 = sorties.feuille_markdown(c, sorties.feuille_de_route(c), None)
    assert "ne figurent pas ici" in md2 and "Retirer everyone" not in md2
    # rien de validé du tout
    for m in (PartageCible, PartageCibleDossier, GroupeCible, LecteurCible):
        await db_session.execute(update(m).values(statut="proposee"))
    await db_session.commit()
    c = await sorties.charger(db_session)
    assert sorties.feuille_de_route(c) == []
    assert "Aucune ligne validée" in sorties.feuille_markdown(c, [], None)


# ─── La référence NetSight ────────────────────────────────────────────────────────────────────────────

async def test_reference_au_format_netsight(cible_validee):
    ref = sorties.reference_netsight(cible_validee, "tclement")
    assert ref["format"] == "acces_nas_reference" and ref["version"] == 1 and ref["par"] == "tclement"
    assert ref["site"] == {"nom": "MATO", "hostname": "NAS-MATO"} and ref["releve_le"].startswith("2026-11-30")
    r = ref["reference"]
    assert set(r) == {"comptes", "groupes", "droits", "acl"}
    # ce que `instantane` de NetSight compare : comptes {nom: {actif}}, groupes {nom: [membres]}, droits/acl {partage: {"g:"|"u:": code}}
    assert len(r["comptes"]) == 14 and r["comptes"]["admin"] == {"actif": False}
    assert r["groupes"]["grp-famille"] == ["MLB", "Tom"] and r["groupes"]["administrators"] == ["tclement"]
    assert r["groupes"]["photo"] == ["MLB", "Tom"]                       # groupe actuel que la cible ne nomme pas : repris
    cle = re.compile(r"^(g|u):[^:]+$")
    for partage, d in r["droits"].items():
        assert all(cle.match(k) and v in ("RW", "RO") for k, v in d.items()), partage
        assert d["g:administrators"] == "RW"
    for partage, a in r["acl"].items():
        assert all(cle.match(k) and v in ("LE", "L") for k, v in a.items()), partage
    # les partages portent leur nom CIBLE ; svc-ged a le partage en lecture mais pas l'ACL de racine (D3) ; homes vide
    assert r["droits"]["fam-documents"] == {"g:administrators": "RW", "g:grp-famille": "RW", "u:svc-ged": "RO"}
    assert r["acl"]["fam-documents"] == {"g:administrators": "LE", "g:grp-famille": "LE"}
    assert r["acl"]["homes"] == {"g:administrators": "LE"} and r["droits"]["homes"]["g:grp-famille"] == "RW"
    assert r["acl"]["docker"] == {"g:administrators": "LE"} and "e:" not in json.dumps(r)
    assert "Partage-Nas-Mato" not in r["droits"]
    octets = sorties.reference_json(ref)
    assert json.loads(octets)["lignes"]["validee"] > 0


# ─── Les lecteurs réseau ──────────────────────────────────────────────────────────────────────────────

async def test_script_net_use_seulement(cible_validee):
    script = sorties.script_lecteurs("Tom", cible_validee.lecteurs)
    assert script.isascii() and "\r\n" in script
    lignes = [l for l in script.split("\r\n") if l]
    assert all(l.startswith(("net use ", "@echo off", "rem ")) for l in lignes), lignes
    assert "net use T: /delete /y" in lignes and r"net use T: \\NAS-MATO\fam-documents /persistent:yes" in lignes
    assert "net use L: /delete /y" in lignes and not any(l.startswith("net use L: \\") for l in lignes)
    # les retraits d'abord, puis les montages ; une personne sans ligne validée n'a que l'en-tête
    assert lignes.index("net use L: /delete /y") < lignes.index("net use T: /delete /y")
    assert [l for l in sorties.script_lecteurs("Bob", cible_validee.lecteurs).split("\r\n") if l.startswith("net use")] == []
    assert sorties.lecteurs_par_personne(cible_validee) == [{"personne": "Tom", "monter": ["K:", "O:", "P:", "T:", "X:"], "retirer": ["L:", "U:", "W:"], "poste": None}]


# ─── Les routes ───────────────────────────────────────────────────────────────────────────────────────

async def test_routes_des_sorties(client, cible_validee):
    r = await client.get(URL)
    assert r.status_code == 200
    corps = r.json()
    assert corps["releve"] is True and corps["feuille"]["total"] > 10 and corps["compte"]["proposee"] == 0
    # pas de phase 2 : le gabarit ne porte aucune description (R7 ou une correction en poseraient)
    assert [p["numero"] for p in corps["feuille"]["phases"]][:2] == [1, 3] and corps["feuille"]["phases"][0]["gestes"][0]["partage"] == "docker"
    # la référence ne porte que les partages dont la matrice est décidée (15 des 19 : TimeMachine, fam-a-trier… n'ont aucun droit)
    assert corps["reference"]["partages"] == len({d["partage"] for d in gabarit.DROITS}) == 15 and corps["lecteurs"][0]["personne"] == "Tom"

    r = await client.get(f"{URL}/feuille-de-route")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/markdown")
    assert "feuille-de-route-nas-mato-" in r.headers["content-disposition"] and r.text.startswith("# Feuille de route DSM")
    assert (await client.get(f"{URL}/feuille-de-route", params={"format": "xml"})).status_code == 400

    r = await client.get(f"{URL}/reference-netsight")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/json")
    assert r.json()["format"] == "acces_nas_reference" and "reference-netsight-nas-mato-" in r.headers["content-disposition"]

    r = await client.get(f"{URL}/lecteurs/Tom")
    assert r.status_code == 200 and r.headers["content-disposition"].endswith("lecteurs-reseau-Tom.cmd")
    assert r.text.startswith("@echo off") and "net use T:" in r.text
    assert (await client.get(f"{URL}/lecteurs/Bob")).status_code == 404


async def test_arborescence_markdown_et_route(client, cible_validee, db_session):
    """L'arbre cible (fenêtre « Voir l'arbre », 23/12) : partages par domaine dans l'ordre de la feuille de route, dossiers
    dessous, le refusé compté mais hors de l'arbre ; la route rend le PDF et le Markdown."""
    from services.partages import arbre
    a = arbre.construire(cible_validee)
    assert a["hote"] == "NAS-MATO" and [d["code"] for d in a["domaines"]][0] == "fam" and a["refuses"] == 0
    fam = next(p for d in a["domaines"] for p in d["partages"] if p["nom"] == "fam-documents")
    assert fam["statut"] == "validee" and "Partage-Nas-Mato" in fam["reprend"] and fam["dossiers"]
    md = arbre.markdown(cible_validee, "tclement", datetime(2026, 12, 23, 15, 0, tzinfo=timezone.utc))
    assert md.startswith("# Arborescence cible — NAS-MATO\n") and "Serveur : `\\\\NAS-MATO`" in md and "pour tclement" in md and "## " not in md
    # le dessin : des traits comme `tree`, le NAS en racine, les domaines, les partages [action · statut] ← repris, les dossiers
    lignes = arbre.dessin(a)
    assert lignes[0] == "\\\\NAS-MATO" and lignes[1].startswith("├── FAMILLE  (") and lignes[-1].startswith("    └── ")
    assert any(l.startswith("│   ├── fam-documents  [à renommer · validé]  ← Partage-Nas-Mato") for l in lignes)
    assert any(l.startswith(f"│   │   ├── {fam['dossiers'][0]['nom']}  [validé]  ← Partage-Nas-Mato/") for l in lignes)
    assert "```text\n\\\\NAS-MATO\n├── " in md and "Lecture : " in md
    # 23/12 : le PDF disait « 15:32 » à 16 h 32 (le conteneur vit en UTC) → les sorties datent en heure du foyer
    utc = datetime(2026, 12, 23, 15, 32, tzinfo=timezone.utc)
    assert "le 23/12/2026 à 16:32 pour tclement" in arbre.markdown(cible_validee, "tclement", quand=utc)
    assert "genere le 23/12/2026 16:32" in sorties.script_lecteurs("Tom", [], quand=utc)
    # un partage refusé sort de l'arbre, et il est compté
    p = next(x for x in cible_validee.partages if x.nom == "docker")
    p.statut = "refusee"
    await db_session.commit()
    c = await sorties.charger(db_session)
    a2 = arbre.construire(c)
    assert a2["refuses"] >= 1 and "docker" not in {x["nom"] for d in a2["domaines"] for x in d["partages"]}
    assert "refusé(s), hors de l'arbre" in arbre.markdown(c, None)
    r = await client.get(f"{URL.rsplit('/', 1)[0]}/arborescence", params={"format": "md"})
    assert r.status_code == 200 and r.text.startswith("# Arborescence cible") and "arborescence-cible-nas-mato-" in r.headers["content-disposition"]
    assert (await client.get(f"{URL.rsplit('/', 1)[0]}/arborescence", params={"format": "xml"})).status_code == 400
    pytest.importorskip("weasyprint")
    r = await client.get(f"{URL.rsplit('/', 1)[0]}/arborescence")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content.startswith(b"%PDF")


async def test_route_pdf(client, cible_validee):
    pytest.importorskip("weasyprint")
    r = await client.get(f"{URL}/feuille-de-route", params={"format": "pdf"})
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content.startswith(b"%PDF")
