"""
GED « dossier par dossier » (plan explorateur, étape 2) : agrégats SQL. Données FICTIVES.
Racines nommées comme leur source, niveau intermédiaire, fichiers du niveau, chemins avec `_`/`%`,
copies exclues, documents sans texte / en cours / en erreur comptés.
"""
import uuid

import pytest

from models.document import Document
from models.source import Source
from services import dossiers_ged

HOTE = "smb://10.0.0.1"


async def _doc(db, chemin, *, texte="Texte fictif.", statut="enriched", doublon_de=None) -> Document:
    d = Document(chemin=chemin, nom=chemin.rsplit("/", 1)[-1], extension=chemin.rsplit(".", 1)[-1],
                 hash_sha256=uuid.uuid4().hex, statut=statut, texte_extrait=texte, doublon_de=doublon_de)
    db.add(d)
    await db.flush()
    return d


@pytest.fixture
async def corpus(db_session):
    db = db_session
    db.add(Source(libelle="NAS-MATO", type="smb", hote="10.0.0.1"))
    original = await _doc(db, f"{HOTE}/home/Factures/2025/edf.pdf")
    await _doc(db, f"{HOTE}/home/Factures/2025/eau.pdf", texte="")
    await _doc(db, f"{HOTE}/home/Factures/2026/edf.pdf", statut="pending", texte=None)
    await _doc(db, f"{HOTE}/home/Factures/releve.pdf", statut="error", texte=None)
    await _doc(db, f"{HOTE}/home/Copie/edf.pdf", doublon_de=original.id)           # copie : exclue
    await _doc(db, f"{HOTE}/home/100%_net/a.pdf")                                  # `%` et `_` dans un nom
    await _doc(db, f"{HOTE}/home/100xxnet/b.pdf")                                  # piège du LIKE non échappé
    await _doc(db, "wiki://12")
    await _doc(db, "wiki://13")
    await db.commit()
    return db


@pytest.mark.asyncio
async def test_emplacements_nommes_et_comptes(corpus):
    r = await dossiers_ged.emplacements(corpus)
    par = {e["chemin"]: e for e in r["emplacements"]}
    assert set(par) == {HOTE, "wiki://"}
    assert par[HOTE]["libelle"] == "NAS-MATO" and par["wiki://"]["libelle"] == "Wiki"
    nas = par[HOTE]
    assert (nas["documents"], nas["sans_texte"], nas["en_cours"], nas["erreurs"]) == (6, 3, 1, 1)
    assert r["emplacements"][0]["chemin"] == HOTE          # le plus fourni d'abord
    assert r["totaux"]["documents"] == 8


@pytest.mark.asyncio
async def test_niveau_intermediaire_et_fichiers(corpus):
    r = await dossiers_ged.niveau(corpus, f"{HOTE}/home/Factures")
    assert [d["nom"] for d in r["dossiers"]] == ["2025", "2026"]
    d2025 = r["dossiers"][0]
    assert (d2025["chemin"], d2025["documents"], d2025["sans_texte"]) == (f"{HOTE}/home/Factures/2025", 2, 1)
    assert [f["nom"] for f in r["fichiers"]] == ["releve.pdf"]
    assert r["fichiers"][0]["statut"] == "error" and r["fichiers"][0]["exploitable"] is False
    assert r["totaux"] == {"documents": 4, "sans_texte": 3, "en_cours": 1, "erreurs": 1, "dossiers": 2, "fichiers": 1}
    assert [e["libelle"] for e in r["fil"]] == ["NAS-MATO", "home", "Factures"]
    assert r["fil"][-1]["chemin"] == f"{HOTE}/home/Factures"


@pytest.mark.asyncio
async def test_racine_d_une_source_et_copies_exclues(corpus):
    r = await dossiers_ged.niveau(corpus, HOTE)
    assert [d["nom"] for d in r["dossiers"]] == ["home"]
    home = await dossiers_ged.niveau(corpus, f"{HOTE}/home")
    noms = {d["nom"] for d in home["dossiers"]}
    assert "Copie" not in noms                              # seul document = une copie
    assert noms == {"Factures", "100%_net", "100xxnet"}


@pytest.mark.asyncio
async def test_like_echappe(corpus):
    r = await dossiers_ged.niveau(corpus, f"{HOTE}/home/100%_net")
    assert [f["nom"] for f in r["fichiers"]] == ["a.pdf"]   # pas b.pdf de « 100xxnet »


@pytest.mark.asyncio
async def test_wiki_et_route(corpus, client):
    r = await dossiers_ged.niveau(corpus, "wiki://")
    assert sorted(f["nom"] for f in r["fichiers"]) == ["12", "13"] and r["dossiers"] == []
    rep = await client.get("/api/documents/dossiers")
    assert rep.status_code == 200 and {e["chemin"] for e in rep.json()["emplacements"]} == {HOTE, "wiki://"}
    rep = await client.get("/api/documents/dossiers", params={"chemin": f"{HOTE}/home/Factures"})
    assert rep.status_code == 200 and rep.json()["totaux"]["dossiers"] == 2


@pytest.mark.asyncio
async def test_desindexer_echappe_le_like_et_retire_tout_le_contenu(corpus, client):
    """Retirer « 100%_net » ne retire pas « 100xxnet » (LIKE échappé) ; « Factures » part avec ses sous-dossiers."""
    from sqlalchemy import select
    source = (await corpus.execute(select(Source))).scalars().first()
    r = await client.post(f"/api/sources/{source.id}/deindex", json={"chemins": [f"{HOTE}/home/100%_net", f"{HOTE}/home/Factures"]})
    assert r.status_code == 200 and r.json()["retires"] == 5
    corpus.expire_all()
    restants = set((await corpus.execute(select(Document.chemin))).scalars().all())
    assert f"{HOTE}/home/100xxnet/b.pdf" in restants
    assert not any(c.startswith(f"{HOTE}/home/Factures") for c in restants)


def test_prefixe_et_fil():
    assert dossiers_ged.prefixe_de("wiki://") == "wiki://"
    assert dossiers_ged.prefixe_de(f"{HOTE}/home") == f"{HOTE}/home/"
    assert [e["chemin"] for e in dossiers_ged.fil(f"{HOTE}/home/x", {})] == [HOTE, f"{HOTE}/home", f"{HOTE}/home/x"]
