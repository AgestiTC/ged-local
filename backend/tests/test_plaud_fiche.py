"""Fiche de réunion PLAUD : noms des interlocuteurs, synthèse IA, PDF (docs/plan-connecteur-plaud.md, suite du 21/12/2026).
Données fictives, aucun réseau ; l'IA est un faux."""
import json

import fitz
import pytest
from sqlalchemy import select

from models.document import Document
from models.job import Job
from models.version import Version
from services import job_worker, modeles_externes
from services.plaud import documents, locuteurs, synthese, taches
from tests.test_plaud import CLE, URL, FauxOpenPlaud, _synchro, _tous, _un, base, faux  # noqa: F401 — fixtures

TEXTE = ("[Participant 1] Bonjour à tous. Le chiffre d'affaires atteint 451 000 € cette année.\n"
         "[Participant 2] Et la marge monte à 82 %. C'est mieux qu'en 2025.\n"
         "On passe aux forfaits.\n"
         "[Participant 1] Je propose une hausse légère pour 2027.\n")
LONG = TEXTE * 8


# ─── Fonctions pures ───────────────────────────────────────────────────────────────────────────────

def test_lister_et_nommer():
    assert locuteurs.lister(TEXTE) == [{"cle": "Participant 1", "prises": 2}, {"cle": "Participant 2", "prises": 1}]
    assert locuteurs.lister("[00:12] bonjour\n[...] suite") == []
    noms = locuteurs.valider({"Participant 1": " Thomas  Clément ", "Participant 2": ""}, TEXTE)
    assert noms == {"Participant 1": "Thomas Clément"}
    nomme = locuteurs.nommer(TEXTE, noms)
    assert nomme.startswith("[Thomas Clément] Bonjour") and "[Participant 2] Et la marge" in nomme
    assert locuteurs.nommer_prose("Participant 1 et Participant 10 parlent", {"Participant 1": "Léa"}) == "Léa et Participant 10 parlent"


@pytest.mark.parametrize("noms", [{"Participant 9": "X"}, {"Participant 1": "a" * 81}, {"Participant 1": "[x]"}])
def test_valider_refuse(noms):
    with pytest.raises(ValueError):
        locuteurs.valider(noms, TEXTE)


def test_passages_numerotes_et_coupes():
    p = locuteurs.passages(TEXTE)
    assert [x["cle"] for x in p][:3] == ["Participant 1", "Participant 2", "Participant 2"]   # la ligne nue continue
    assert p[2]["texte"] == "On passe aux forfaits."
    assert all(len(m) <= locuteurs.PASSAGE_MAX for m in locuteurs.couper("mot " * 1000))


def test_controler_jette_les_renvois_faux_et_marque_les_chiffres_inventes():
    brut = {"accroche": "Bilan 2026.", "indicateurs": [{"libelle": "CA", "valeur": "451 000 €", "passages": [1, 99]},
                                                       {"libelle": "Marge", "valeur": "90 %", "passages": "2"}],
            "sections": [{"titre": "Marges", "points": [{"titre": "", "texte": "La marge monte (Participant 2).", "passages": [2]}]}],
            "decisions": [{"texte": "Hausse des forfaits en 2027", "passages": [4]}]}
    s = synthese.controler(brut, TEXTE, 4)
    assert s["indicateurs"][0]["renvois"] == [1] and s["indicateurs"][0]["verifie"]
    assert s["indicateurs"][1]["renvois"] == [2] and not s["indicateurs"][1]["verifie"]
    assert s["sections"][0]["points"][0]["verifie"] and s["decisions"][0]["verifie"]
    assert synthese.nommee(s, {"Participant 2": "Marie"})["sections"][0]["points"][0]["texte"] == "La marge monte (Marie)."
    with pytest.raises(ValueError):
        synthese.controler({"sections": []}, TEXTE, 4)
    md = "\n".join(synthese.en_markdown(s))
    assert "**CA** : 451 000 €" in md and "90 % (chiffre à vérifier)" in md and "### Décisions" in md


def test_morceaux_respectent_le_budget():
    lots = synthese.morceaux([f"[{i}] " + "x" * 50 for i in range(40)], 600)
    assert len(lots) == 4 and all(len(l) <= 600 for l in lots)


# ─── Avec la base et l'API ──────────────────────────────────────────────────────────────────────────

async def test_nommer_change_le_document_sans_version(base, client, faux):
    faux.poser("r1", texte=TEXTE)
    await _synchro(base)
    e = await _un(base)
    r = await client.put(f"/api/plaud/enregistrements/{e.id}/locuteurs", json={"noms": {"Participant 1": "Thomas"}})
    assert r.status_code == 200
    assert r.json()["locuteurs"] == [{"cle": "Participant 1", "prises": 2, "nom": "Thomas"}, {"cle": "Participant 2", "prises": 1, "nom": ""}]
    (doc,) = await _tous(base, Document)
    assert "[Thomas] Bonjour" in doc.texte_extrait and (await _un(base)).transcription == TEXTE.strip()
    assert await _tous(base, Version) == []
    with fitz.open(doc.chemin) as pdf:
        assert "[Thomas]" in "".join(p.get_text() for p in pdf)
    assert (await client.put(f"/api/plaud/enregistrements/{e.id}/locuteurs", json={"noms": {"Inconnu": "X"}})).status_code == 400
    # Transcription refaite à la source : les noms tombent.
    faux.poser("r1", texte=TEXTE.replace("Participant 2", "Participant 3"))
    await _synchro(base)
    assert (await _un(base)).locuteurs == {}


async def test_synthese_demandee_puis_faite_par_un_faux_modele(base, client, faux, monkeypatch):
    faux.poser("r1", texte=LONG)
    await _synchro(base)
    e = await _un(base)
    r = await client.post(f"/api/plaud/enregistrements/{e.id}/synthese")
    assert r.status_code == 202
    (job,) = [j for j in await _tous(base, Job) if j.type == "plaud_synthese"]
    assert job.parametres["model"] and "origine" not in job.parametres
    assert (await client.post(f"/api/plaud/enregistrements/{e.id}/synthese")).status_code == 409

    appels = []

    class FauxOllama:
        async def generate(self, prompt, model=None, system=None, format=None, num_predict=None, **k):
            appels.append((format, len(prompt)))
            return json.dumps({"accroche": "Bilan 2026 et forfaits.", "indicateurs": [{"libelle": "CA", "valeur": "451 000 €", "passages": [1]}],
                               "sections": [{"titre": "Marges", "points": [{"titre": "Marge", "texte": "82 % selon Participant 2.", "passages": [2]}]}],
                               "decisions": [{"texte": "Hausse pour 2027", "passages": [4]}]})
    import services.ollama_service as os_
    monkeypatch.setattr(os_, "OllamaService", FauxOllama)
    monkeypatch.setattr(synthese, "AsyncSessionLocal", taches.AsyncSessionLocal)

    class Ctx:
        parametres, cancelled = job.parametres, False
        async def report(self, *a): return None
    assert (await synthese.handler_synthese(Ctx()))["message"] == "Synthèse prête."
    assert appels == [("json", appels[0][1])]
    e = await _un(base)
    assert synthese.a_jour(e) and e.synthese["modele"] == job.parametres["model"]
    fiche = (await client.get(f"/api/plaud/enregistrements/{e.id}")).json()
    assert fiche["synthese"]["indicateurs"][0]["valeur"] == "451 000 €" and not fiche["synthese"]["depassee"]
    (doc,) = await _tous(base, Document)
    assert "## Synthèse" in doc.texte_extrait and "**CA** : 451 000 €" in doc.texte_extrait
    # Nommer après coup : la synthèse suit, sans nouvel appel à l'IA.
    await client.put(f"/api/plaud/enregistrements/{e.id}/locuteurs", json={"noms": {"Participant 2": "Marie"}})
    fiche = (await client.get(f"/api/plaud/enregistrements/{e.id}")).json()
    assert fiche["synthese"]["sections"][0]["points"][0]["texte"] == "82 % selon Marie." and len(appels) == 1
    pdf = await client.get(f"/api/plaud/enregistrements/{e.id}/fiche.pdf")
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    with fitz.open(stream=pdf.content, filetype="pdf") as doc_pdf:
        texte = "".join(p.get_text() for p in doc_pdf)
    assert "Chiffres clés" in texte and "451 000 €" in texte and "Marie" in texte and "Participant 2" not in texte


async def test_synthese_trop_courte_et_longue_reunion_lue_par_parties(base, client, faux, monkeypatch):
    faux.poser("r1", texte="[Participant 1] Bonjour.")
    await _synchro(base)
    assert (await client.post(f"/api/plaud/enregistrements/{(await _un(base)).id}/synthese")).status_code == 409
    monkeypatch.setattr(synthese, "budget_documents", lambda *a, **k: 400)
    formats = []

    class FauxOllama:
        async def generate(self, prompt, model=None, system=None, format=None, num_predict=None, **k):
            formats.append(format)
            return "- note [1]" if format is None else json.dumps(
                {"accroche": "a", "sections": [{"titre": "T", "points": [{"texte": "p", "passages": [1]}]}]})
    import services.ollama_service as os_
    monkeypatch.setattr(os_, "OllamaService", FauxOllama)

    async def progres(*a): return None
    s = await synthese.produire("Réunion", LONG, "m", progres)
    assert formats[-1] == "json" and formats.count(None) >= 2 and s["sections"][0]["points"][0]["renvois"] == [1]


def test_la_synthese_est_une_tache_interactive_autorisee_vers_geco():
    from services import job_politique
    assert "plaud_synthese" in modeles_externes.TYPES_JOB_GECO and job_politique.priorite("plaud_synthese") == 0
    assert job_politique.classe_tache("plaud_synthese") == "gpu"
