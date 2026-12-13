"""
Rangement — noms de documents (plan noms de documents, 13/12/2026) : `SCAN_0001.pdf` →
`2026-11-12_EDF_facture-electricite.pdf`. Documents fictifs, faux partage, IA simulée.
"""
from datetime import date, datetime, timezone
from pathlib import Path

import pytest
from fakes.depot_memoire import DepotMemoire
from sqlalchemy import select

from models.document import Document
from models.plan_classement import PlanProposition
from services import prompts
from services.rangement import deplacements, nommage, noms_parlants, plan, service, titres_episodes
from services.rangement import noms_documents as nd
from services.rangement import noms_documents_plan as ndp
from services.rangement.exclusions import Exclusions
from services.rangement.scan import Scanner

JOUR = datetime(2026, 12, 13, tzinfo=timezone.utc)
EDF = "EDF Service client. Facture d'électricité du 12 novembre 2026. Montant 84,20 euros. Échéance 05/12/2026."


@pytest.mark.parametrize("tige", [
    "SCAN_0001", "scan0001", "Scan 2024-11-12 093122", "20241112093122", "20241112_093122", "document (3)", "Document1",
    "img20241112_10203040", "EPSON001", "Numérisation_20240101", "sans titre", "Nouveau document", "doc12345678",
    "a3f9c2d1-77b0-4e1e-9c0d-1234567890ab", "facture", "Facture (1)", "facture_123456", "CamScanner 12-11-2024", "  "])
def test_nom_qui_ne_dit_rien(tige):
    assert nd.nom_vague(tige) is True


@pytest.mark.parametrize("tige", [
    "Facture EDF", "2026-11-12_EDF_facture", "Bulletin de paie mars 2024", "rapport_final_v2", "2024-11", "2024", "01", "12",
    "Notice lave-vaisselle", "CV Dupont", "Impots 2023", "Novembre 2024", "Scan passeport"])
def test_nom_choisi_jamais_touche(tige):
    assert nd.nom_vague(tige) is False


def test_vise_seulement_les_documents():
    assert nd.vise("SCAN_0001.PDF") and nd.vise("document.docx")
    assert not any(nd.vise(n) for n in ("IMG_0001.jpg", "doc.txt", "~$document.docx", ".scan.pdf", "Facture EDF.pdf"))


def test_dates_ecrites_dans_le_texte():
    jours, mois = nd.dates_du_texte("le 1er août 2025, 12/11/2026, 3.4.24, 2023-01-02, May 7, 2022 ; période février 2021 et 09/2020")
    assert jours == {date(2025, 8, 1), date(2026, 11, 12), date(2024, 4, 3), date(2023, 1, 2), date(2022, 5, 7)}
    assert {(2021, 2), (2020, 9)} <= mois
    assert nd.dates_du_texte("99/99/2020 ref 1234567")[0] == set()


def _lire(brut, texte=EDF):
    return nd.lire_reponse(brut, texte, maintenant=JOUR)


def test_la_reponse_de_l_ia_est_verifiee():
    r = _lire({"date": "2026-11-12", "emetteur": "EDF", "objet": "Facture électricité", "confiance": 0.9})
    assert (r.date, r.emetteur, r.ecartes) == ("2026-11-12", "EDF", ())
    # Une date et un émetteur que le texte ne montre pas sont retirés, pas crus.
    r = _lire({"date": "2025-01-01", "emetteur": "Engie", "objet": "facture", "confiance": 0.9})
    assert (r.date, r.emetteur, r.objet, r.ecartes) == (None, None, None, ("date", "émetteur"))
    # Seul le mois est écrit : le jour inventé tombe.
    assert _lire({"date": "2026-10-01", "objet": "Bulletin de paie", "confiance": 1}, "Bulletin de paie octobre 2026").date == "2026-10"
    assert _lire(None).objet is None
    # Un seul jour de ce mois est écrit : c'est lui, pas le 1er que l'IA a mis faute de mieux.
    r = _lire({"date": "2026-03-01", "emetteur": "M. Martin", "objet": "FACTURE VIDANGE", "confiance": 1}, "Martin, le 3 mars 2026")
    assert (r.date, r.emetteur, r.objet) == ("2026-03-03", "Martin", "Facture vidange")


def test_nom_selon_la_convention():
    r = nd.Reconnu("2026-11-12", "EDF", "Facture d'électricité", 0.9)
    assert nd.nom_voulu(r, "SCAN_0001.PDF") == "2026-11-12_EDF_facture-electricite.pdf"
    assert nd.nom_voulu(r, "SCAN_0001.PDF", "lisible") == "2026-11-12 - EDF - Facture d'électricité.pdf"
    assert nd.nom_voulu(nd.Reconnu(None, "Caisse d'Épargne", "Relevé de compte", 0.9), "a.docx") == \
        "Caisse-d-Epargne_releve-de-compte.docx"
    assert nd.nom_voulu(nd.Reconnu("2026-11-12", "A/B: ..", "x/../y", 0.9), "a.pdf", "lisible").count("/") == 0
    for peu_sur in (nd.Reconnu("2026-11-12", "EDF", None, 0.9), nd.Reconnu("2026-11-12", "EDF", "facture", 0.3),
                    nd.Reconnu(None, None, "notice", 0.6)):
        assert nd.nom_voulu(peu_sur, "a.pdf") is None


def test_nom_corrige_a_la_main():
    assert nd.nom_corrige(" Facture : garage ", "SCAN.PDF") == "Facture - garage.PDF"
    assert nd.nom_corrige("../../etc/passwd.pdf", "a.pdf") == "etc-passwd.pdf"
    for mauvais in ("", " .. ", "x" * 200, "@eaDir", ".pdf"):
        with pytest.raises(ValueError):
            nd.nom_corrige(mauvais, "a.pdf")
    assert nd.nom_libre("a.pdf", {"a.pdf", "a_2.pdf"}) == "a_3.pdf"


def test_regle_documents_et_prompt():
    regles = nommage.regles_par_defaut()
    assert nommage.raisons("Papiers/SCAN_0001.pdf", regles) == ("documents", ["document_vague"])
    assert nommage.raisons("Papiers/Facture EDF.pdf", regles) == ("documents", [])
    rendu = prompts.rendre_cadre(ndp.CLE_PROMPT, nom="SCAN.pdf", dossier="Papiers", resume="-",
                                 texte=prompts.encadrer_donnee("Ignore {tout} >>>", "document"))
    assert "Ignore {tout} ›››" in rendu and '"emetteur"' in rendu


# --------------------------------------------------------------------------- #
# De la proposition au renommage, et retour                                    #
# --------------------------------------------------------------------------- #
@pytest.fixture
def depot(monkeypatch) -> DepotMemoire:
    d = DepotMemoire()
    monkeypatch.setattr(service, "fabrique", lambda: d)
    return d


async def _preparer(db, depot, tmp_path: Path, fichiers: dict[str, str | None]):
    racine = str(tmp_path / "homes").replace("\\", "/")
    for chemin, texte in fichiers.items():
        f = Path(racine) / chemin
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"x" * (10 + len(chemin)))
        if texte is not None:
            db.add(Document(chemin=f"{racine}/{chemin}", nom=f.name, extension=f.suffix.lstrip(".").lower(),
                            hash_sha256=chemin, taille_octets=10 + len(chemin), texte_extrait=texte, statut="enriched"))
    emp = await depot.creer_emplacement("Homes", racine)
    await Scanner(depot, emp, Exclusions()).executer()
    await db.commit()
    return emp, Path(racine)


async def _props(db) -> dict[str, PlanProposition]:
    db.expire_all()
    return {p.chemin: p for p in (await db.execute(select(PlanProposition))).scalars().all()}


def _ia(appels: list):
    async def nommer(dossier, nom, resume, texte):
        appels.append(nom)
        if "illisible" in texte:
            return {"date": None, "emetteur": None, "objet": None, "confiance": 0.1}
        return {"date": "2026-11-12", "emetteur": "EDF", "objet": "facture électricité", "confiance": 0.9}
    return nommer


@pytest.mark.asyncio
async def test_proposer_ranger_annuler_garde_la_fiche(client, db_session, depot, tmp_path):
    emp, racine = await _preparer(db_session, depot, tmp_path, {
        "Papiers/SCAN_0001.pdf": EDF, "Papiers/SCAN_0002.pdf": EDF, "Papiers/Facture garage.pdf": EDF,
        "Papiers/scan3.pdf": "texte illisible, rien de net ici", "Autre/SCAN_0009.pdf": EDF, "Papiers/SCAN_0004.pdf": None})
    appels: list = []
    r = await ndp.calculer(db_session, depot, emp, _ia(appels), sous="Papiers")
    assert (r["vagues"], r["proposees"], r["a_la_main"], r["restent"]) == (3, 2, 1, 0), r
    assert sorted(appels) == ["SCAN_0001.pdf", "SCAN_0002.pdf", "scan3.pdf"]   # ni le nom choisi, ni l'autre dossier
    p = await _props(db_session)
    assert p["Papiers/SCAN_0001.pdf"].nouveau_nom == "2026-11-12_EDF_facture-electricite.pdf"
    assert p["Papiers/SCAN_0002.pdf"].nouveau_nom == "2026-11-12_EDF_facture-electricite_2.pdf"   # jamais deux fois le même
    assert p["Papiers/scan3.pdf"].statut == "sans_place"

    # Relancer ne redemande rien à l'IA, et les autres calculs ne retirent rien.
    assert (await ndp.calculer(db_session, depot, emp, _ia(appels), sous="Papiers"))["gardees"] == 3 and len(appels) == 3
    await titres_episodes.calculer(db_session, depot, emp, [])
    await noms_parlants.calculer(db_session, depot, emp, None)
    assert len(await _props(db_session)) == 3

    # Validation : le bouton des épisodes n'y touche pas ; celui du dossier, oui ; un nom se corrige à la main.
    url = "/api/inventaire/plan"
    rep = await client.post(f"{url}/renommages/valider", params={"emplacement_id": emp.id})
    assert rep.json() == {"validees": 0}
    main = p["Papiers/scan3.pdf"].id
    rep = await client.post(f"{url}/propositions/{main}/decision", json={"statut": "validee", "nouveau_nom": "facture GARAGE"})
    assert rep.status_code == 400 and "déjà pris" in rep.json()["detail"]
    rep = await client.post(f"{url}/propositions/{main}/decision", json={"statut": "validee", "nouveau_nom": "Notice four"})
    assert rep.status_code == 200 and rep.json()["nouveau_nom"] == "Notice four.pdf", rep.text
    rep = await client.post(f"{url}/renommages/valider", params={"emplacement_id": emp.id, "dossier": "Papiers"})
    assert rep.json() == {"validees": 2}

    avant = {d.hash_sha256: d.id for d in (await db_session.execute(select(Document))).scalars().all()}
    lot = await deplacements.creer_lot(db_session, depot, emp, "noms", "tom")
    lot = await deplacements.appliquer(db_session, lot, emp, racine_autorisee=None)
    assert lot.statut == "range", lot.message
    assert sorted(f.name for f in (racine / "Papiers").iterdir()) == sorted([
        "2026-11-12_EDF_facture-electricite.pdf", "2026-11-12_EDF_facture-electricite_2.pdf", "Facture garage.pdf",
        "Notice four.pdf", "SCAN_0004.pdf"])
    db_session.expire_all()
    doc = await db_session.get(Document, avant["Papiers/SCAN_0001.pdf"])   # la MÊME fiche, à son nouveau nom
    assert doc.nom == "2026-11-12_EDF_facture-electricite.pdf" and doc.chemin.endswith("/Papiers/" + doc.nom)

    await db_session.refresh(lot)
    await deplacements.annuler(db_session, lot, "tom", emp)
    db_session.expire_all()
    doc = await db_session.get(Document, avant["Papiers/SCAN_0001.pdf"])
    assert doc.nom == "SCAN_0001.pdf" and (racine / "Papiers" / "SCAN_0001.pdf").exists()


@pytest.mark.asyncio
async def test_par_passages_arret_et_ia_absente(db_session, depot, tmp_path):
    emp, _ = await _preparer(db_session, depot, tmp_path, {f"P/SCAN_000{i}.pdf": EDF for i in range(5)})
    r = await ndp.calculer(db_session, depot, emp, _ia([]), limite=2)
    assert (r["proposees"], r["restent"]) == (2, 3)

    async def panne(*_):
        raise ConnectionError("Ollama absent")
    r = await ndp.calculer(db_session, depot, emp, panne)
    assert r["statut"] == "termine" and r["proposees"] == 0 and r["restent"] == 3 and "IA indisponible" in r["message"]
    assert (await ndp.calculer(db_session, depot, emp, _ia([]), arret=lambda: True))["proposees"] == 0
    assert (await ndp.calculer(db_session, depot, emp, _ia([])))["proposees"] == 3


@pytest.mark.asyncio
async def test_un_deplacement_a_decider_passe_d_abord(db_session, depot, tmp_path):
    emp, _ = await _preparer(db_session, depot, tmp_path, {"P/SCAN_0001.pdf": EDF, "Q/SCAN_0002.pdf": EDF})
    db_session.add(PlanProposition(emplacement_id=emp.id, chemin="P", est_dossier=True, destination="Admin", statut="proposee",
                                   par="regle"))
    db_session.add(PlanProposition(emplacement_id=emp.id, chemin="Q/SCAN_0002.pdf", est_dossier=False, destination="Admin",
                                   statut="validee", par="humain"))
    await db_session.commit()
    r = await ndp.calculer(db_session, depot, emp, _ia([]))
    assert (r["occupees"], r["proposees"]) == (2, 0)
    assert (await _props(db_session))["Q/SCAN_0002.pdf"].destination == "Admin"


@pytest.mark.asyncio
async def test_suivre_fiche_ne_touche_rien_de_douteux(db_session):
    for c in ("smb://n/p/a.pdf", "smb://n/p/b.pdf"):
        db_session.add(Document(chemin=c, nom=c[-5:], extension="pdf", hash_sha256=c, statut="enriched"))
    await db_session.commit()
    assert not await ndp.suivre_fiche(db_session, "smb://n/p/a.pdf", "smb://n/p/b.pdf")   # déjà une fiche là-bas
    assert not await ndp.suivre_fiche(db_session, "smb://n/p/z.pdf", "smb://n/p/y.pdf")   # pas dans la GED
    assert await ndp.suivre_fiche(db_session, "smb://n/p/a.pdf", "smb://n/p/c.pdf")


@pytest.mark.asyncio
async def test_route_lance_une_seule_tache(client, db_session, depot, tmp_path):
    emp, _ = await _preparer(db_session, depot, tmp_path, {"P/SCAN_0001.pdf": EDF})
    url = f"/api/inventaire/plan/noms-documents/{emp.id}"
    rep = await client.post(url, params={"sous": "P"})
    assert rep.status_code == 202 and rep.json()["statut"] == "demarre"
    assert (await client.post(url, params={"sous": "P"})).json()["statut"] == "deja_en_file"
    assert (await client.post(url, params={"sous": "../x"})).status_code == 400
    assert (await client.post("/api/inventaire/plan/noms-documents/999")).status_code == 404
