"""
GET /documents/tree — agrégation SQL niveau par niveau (item « 8 bis » de l'épic cohérence-structure)
=====================================================================================================
La route chargeait TOUS les chemins sous le préfixe pour compter en Python (229 000 documents en prod).
Ces tests figent le contrat sur un jeu FICTIF : un ORACLE Python (l'ancien algorithme, gardé ici comme
référence) donne la réponse attendue, et la route — désormais en SQL — doit lui être identique, sous SQLite
(suite normale) comme sous PostgreSQL (`PG_TEST_DATABASE_URL`, base jetable).
"""
import os
import uuid
from collections import defaultdict

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from models.document import Document
from services.dossiers_ged import label_noeud, racine_chemin

PG_URL = os.environ.get("PG_TEST_DATABASE_URL", "")

# (chemin, texte, doublon) — texte None = pas de texte extrait
JEU = [
    ("/app/documents/Clients/a.pdf", "aa", False),
    ("/app/documents/Clients/sub/b.pdf", "bbb", False),
    ("/app/documents/Clients/sub/c.pdf", None, False),            # sans texte
    ("/app/documents/100%_vrai/x.pdf", "x", False),                # % et _ dans un nom de dossier
    ("/app/documents/100%_vrai/y/z.pdf", "z", False),
    ("/app/documents/100xvrai/leak.pdf", "l", False),              # ne doit PAS être pris par le motif
    ("/app/documents/a_b/f.pdf", "f", False),
    ("/app/documents/aXb/g.pdf", "g", False),
    ("/app/documents/Café é/h.pdf", "h", False),                   # Unicode
    ("/app/autre/o.pdf", "o", False),
    ("/app/documents/d1/u.pdf", "u", False),                       # d1 / d10 : voisins au préfixe commun
    ("/app/documents/d10/v.pdf", "v", False),
    ("/top.pdf", "t", False),
    ("smb://10.0.0.1/partage/Dossier/h.pdf", "h", False),
    ("smb://10.0.0.1/partage/i.pdf", "i", False),
    ("smb://10.0.0.1/partage/copie.pdf", "i", True),               # copie : comptée comme avant
    ("smb://10.0.0.2", "racine nue", False),
    ("smb://h/x.pdf", "x", False),                                 # smb://h / smb://h2 : idem
    ("smb://h2/y.pdf", "y", False),
    ("gdrive://3f1b0c9e-1111-2222-3333-444455556666/Mon Drive/j.pdf", "j", False),
    ("wiki://12", "w1", False),
    ("wiki://13", "w2", False),
    ("C:\\Users\\x\\k.pdf", "k", False),                           # chemin Windows : une seule « racine »
    ("", "vide", False),
]
PREFIXES = [
    "", "/app/documents", "/app/documents/", "/app/documents/Clients", "/app/documents/Clients/sub/",
    "/app/documents/100%_vrai", "/app/documents/100%_vrai/", "/app/documents/a_b", "/app/documents/Café é",
    "/app", "smb://10.0.0.1", "smb://10.0.0.1/", "smb://10.0.0.1/partage", "smb://10.0.0.1/partage/Dossier",
    "/app/documents/d1", "/app/documents/d1/", "smb://h", "smb://h/", "smb://h2", "wiki://", "gdrive://3f1b0c9e-1111-2222-3333-444455556666", "/introuvable", "/app/documents/Clients/a.pdf",
]


def _ancien_algo(lignes, prefixe, texte):
    """Référence : l'algorithme Python d'avant (ne garde que ce qui sert à comparer).

    ÉCART VOULU avec l'ancien code : un préfixe sans `/` final (`…/d1`, `smb://h`) ne capte plus les voisins
    (`…/d10`, `smb://h2`) — l'ancien `startswith(prefixe)` les prenait. Le préfixe est donc normalisé en
    `prefixe/` avant la comparaison ; `wiki://` et les préfixes déjà terminés par `/` sont inchangés."""
    dossiers: dict[str, int] = defaultdict(int)
    fichiers = []
    base = prefixe.rstrip("/")
    normal = prefixe if not prefixe or prefixe.endswith("/") else prefixe + "/"
    for chemin, avec_texte, _copie in lignes:
        if texte and not avec_texte:
            continue
        if normal and not chemin.startswith(normal):
            continue
        if not prefixe:
            dossiers[racine_chemin(chemin)] += 1
            continue
        reste = chemin[len(normal):].lstrip("/")
        if not reste:
            continue
        if "/" in reste:
            dossiers[f"{base}/{reste.split('/', 1)[0]}"] += 1
        else:
            fichiers.append(chemin)
    return dossiers, sorted(fichiers)


def _lignes():
    return [(c, bool(t), cp) for c, t, cp in JEU]


def _attendu(prefixe, texte, libelles=None):
    dossiers, fichiers = _ancien_algo(_lignes(), prefixe, texte)
    sortie = sorted(({"chemin": c, "nom": label_noeud(c, prefixe, libelles or {}), "nb": n}
                     for c, n in dossiers.items()), key=lambda d: d["nom"].lower())
    return sortie, fichiers


def _jeu_documents() -> list[Document]:
    docs, originaux = [], {}
    for i, (chemin, texte, copie) in enumerate(JEU):
        d = Document(id=uuid.uuid4(), chemin=chemin, nom=chemin.rsplit("/", 1)[-1] or "vide", extension="pdf",
                     hash_sha256=f"{i:064d}", statut="extracted", texte_extrait=texte, taille_octets=100 + i)
        if copie:
            d.doublon_de = originaux["smb://10.0.0.1/partage/i.pdf"]
        originaux[chemin] = d.id
        docs.append(d)
    return docs


def _normaliser(rep):
    """Les fichiers sont comparés par chemin (ordre = nom minuscule, ex æquo laissés au moteur)."""
    return rep["dossiers"], sorted(f["chemin"] for f in rep["fichiers"])


@pytest_asyncio.fixture
async def client(db_session):
    from database import get_db
    from main import app

    async def surcharge():
        yield db_session

    app.dependency_overrides[get_db] = surcharge
    yield AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def jeu(db_session):
    for d in _jeu_documents():
        db_session.add(d)
    await db_session.flush()


@pytest.mark.parametrize("texte", [True, False])
@pytest.mark.parametrize("prefixe", PREFIXES)
async def test_tree_identique_a_l_ancien_algorithme(client, jeu, prefixe, texte):
    r = await client.get("/api/documents/tree", params={"prefixe": prefixe, "texte": texte})
    assert r.status_code == 200, r.text
    rep = r.json()
    dossiers, fichiers = _attendu(prefixe, texte)
    assert rep["prefixe"] == prefixe
    assert (rep["dossiers"], sorted(f["chemin"] for f in rep["fichiers"])) == (dossiers, fichiers)


async def test_tree_racines_litterales(client, jeu):
    rep = (await client.get("/api/documents/tree", params={"texte": False})).json()
    assert {d["chemin"]: d["nb"] for d in rep["dossiers"]} == {
        "/app": 12, "/top.pdf": 1, "smb://10.0.0.1": 3, "smb://10.0.0.2": 1, "smb://h": 1, "smb://h2": 1,
        "gdrive://3f1b0c9e-1111-2222-3333-444455556666": 1, "wiki://": 2, "/C:\\Users\\x\\k.pdf": 1, "/": 1}
    assert rep["fichiers"] == []


async def test_tree_pourcent_et_souligne_litteraux(client, jeu):
    """`100%_vrai` ne déborde ni sur `100xvrai`, ni `a_b` sur `aXb`."""
    rep = (await client.get("/api/documents/tree", params={"prefixe": "/app/documents/"})).json()
    noms = {d["nom"]: d["nb"] for d in rep["dossiers"]}
    assert noms["100%_vrai"] == 2 and noms["100xvrai"] == 1 and noms["a_b"] == 1 and noms["aXb"] == 1
    rep = (await client.get("/api/documents/tree", params={"prefixe": "/app/documents/100%_vrai/"})).json()
    assert [f["nom"] for f in rep["fichiers"]] == ["x.pdf"]
    assert [d["chemin"] for d in rep["dossiers"]] == ["/app/documents/100%_vrai/y"]


async def test_tree_prefixe_avec_et_sans_barre_finale(client, jeu):
    a = (await client.get("/api/documents/tree", params={"prefixe": "/app/documents/Clients"})).json()
    b = (await client.get("/api/documents/tree", params={"prefixe": "/app/documents/Clients/"})).json()
    assert [f["nom"] for f in a["fichiers"]] == [f["nom"] for f in b["fichiers"]] == ["a.pdf"]
    assert a["dossiers"] == b["dossiers"] == [{"chemin": "/app/documents/Clients/sub", "nom": "sub", "nb": 1}]


async def test_tree_fichiers_details_et_filtre_texte(client, jeu):
    rep = (await client.get("/api/documents/tree", params={"prefixe": "/app/documents/Clients/sub/",
                                                           "texte": False})).json()
    assert len(rep["fichiers"]) == 2
    sans = next(f for f in rep["fichiers"] if f["exploitable"] is False)
    assert set(sans) == {"id", "nom", "extension", "statut", "taille_octets", "chemin", "copie",
                         "texte_longueur", "exploitable"}
    assert sans["texte_longueur"] == 0 and sans["copie"] is False and sans["extension"] == "pdf"
    rep = (await client.get("/api/documents/tree", params={"prefixe": "/app/documents/Clients/sub/"})).json()
    assert [(f["nom"], f["exploitable"], f["texte_longueur"]) for f in rep["fichiers"]] == [("b.pdf", True, 3)]


async def test_tree_copie_signalee(client, jeu):
    rep = (await client.get("/api/documents/tree", params={"prefixe": "smb://10.0.0.1/partage/"})).json()
    assert {f["nom"]: f["copie"] for f in rep["fichiers"]} == {"i.pdf": False, "copie.pdf": True}


async def test_tree_tri_insensible_a_la_casse(client, db_session):
    for i, n in enumerate(["b", "A", "c"]):
        db_session.add(Document(chemin=f"/d/{n}/f.pdf", nom="f.pdf", extension="pdf",
                                hash_sha256=f"{i:064d}", statut="extracted", texte_extrait="t"))
    await db_session.flush()
    rep = (await client.get("/api/documents/tree", params={"prefixe": "/d/"})).json()
    assert [d["nom"] for d in rep["dossiers"]] == ["A", "b", "c"]


async def test_tree_flat_champs(client, jeu):
    rep = (await client.get("/api/documents/tree", params={"prefixe": "/app/documents/Clients/", "flat": True,
                                                           "texte": False})).json()
    assert rep["prefixe"] == "/app/documents/Clients/"
    assert len(rep["fichiers"]) == 3
    f = next(x for x in rep["fichiers"] if x["nom"] == "a.pdf")
    assert f["taille_octets"] == 100 and f["texte_longueur"] == 2 and set(f) == {"id", "nom", "taille_octets",
                                                                                "texte_longueur"}
    # texte_len NULL (base d'avant la colonne) → repli sur octet_length(texte_extrait), jamais « vide »
    sans = next(x for x in rep["fichiers"] if x["texte_longueur"] == 0)
    assert sans["nom"] == "c.pdf"


async def test_tree_voisins_d1_d10_et_smb_h_h2(client, jeu):
    """Un préfixe sans `/` final ne déborde pas sur le dossier voisin (niveau ET flat)."""
    for pre, attendu in [("/app/documents/d1", {"u.pdf"}), ("smb://h", {"x.pdf"})]:
        niv = (await client.get("/api/documents/tree", params={"prefixe": pre})).json()
        assert {f["nom"] for f in niv["fichiers"]} == attendu and niv["dossiers"] == []
        plat = (await client.get("/api/documents/tree", params={"prefixe": pre, "flat": True})).json()
        assert {f["nom"] for f in plat["fichiers"]} == attendu
    rep = (await client.get("/api/documents/tree", params={"prefixe": "/app/documents/"})).json()
    assert {d["nom"]: d["nb"] for d in rep["dossiers"]}["d1"] == 1


async def test_tree_prefixe_wiki_inchange_et_prefixe_fichier(client, jeu):
    rep = (await client.get("/api/documents/tree", params={"prefixe": "wiki://"})).json()
    assert sorted(f["chemin"] for f in rep["fichiers"]) == ["wiki://12", "wiki://13"]
    rep = (await client.get("/api/documents/tree", params={"prefixe": "/app/documents/Clients/a.pdf"})).json()
    assert rep["dossiers"] == [] and rep["fichiers"] == []


async def test_tree_plafond_fichiers_du_niveau(client, jeu, monkeypatch):
    from services import arbre_documents
    monkeypatch.setattr(arbre_documents, "FICHIERS_NIVEAU_MAX", 1)
    rep = (await client.get("/api/documents/tree", params={"prefixe": "/app/documents/Clients/sub/",
                                                           "texte": False})).json()
    assert rep["tronque"] is True and [f["nom"] for f in rep["fichiers"]] == ["b.pdf"]   # tri par nom conservé
    monkeypatch.setattr(arbre_documents, "FICHIERS_NIVEAU_MAX", 2)
    rep = (await client.get("/api/documents/tree", params={"prefixe": "/app/documents/Clients/sub/",
                                                           "texte": False})).json()
    assert "tronque" not in rep and len(rep["fichiers"]) == 2


async def test_tree_plafond_flat(client, jeu, monkeypatch):
    from services import arbre_documents
    monkeypatch.setattr(arbre_documents, "FICHIERS_PLAT_MAX", 2)
    rep = (await client.get("/api/documents/tree", params={"prefixe": "/app/documents/Clients/", "flat": True,
                                                           "texte": False})).json()
    assert rep["tronque"] is True and len(rep["fichiers"]) == 2
    monkeypatch.setattr(arbre_documents, "FICHIERS_PLAT_MAX", 3)
    rep = (await client.get("/api/documents/tree", params={"prefixe": "/app/documents/Clients/", "flat": True,
                                                           "texte": False})).json()
    assert "tronque" not in rep and len(rep["fichiers"]) == 3


async def test_tree_longueur_inconnue_est_none_pas_zero(client, db_session):
    """ni `texte_len` ni `texte_extrait` : longueur INCONNUE → None (jamais 0, que le front croirait exact)."""
    from sqlalchemy import update
    db_session.add(Document(chemin="/z/a.pdf", nom="a.pdf", extension="pdf", hash_sha256="1" * 64,
                            statut="pending", texte_extrait="abc"))
    await db_session.flush()
    await db_session.execute(update(Document).values(texte_len=None, texte_extrait=None))
    for params in ({"prefixe": "/z/", "texte": False}, {"prefixe": "/z/", "flat": True, "texte": False}):
        rep = (await client.get("/api/documents/tree", params=params)).json()
        assert rep["fichiers"][0]["texte_longueur"] is None, params
    # texte_len NULL mais texte présent : repli octet_length
    await db_session.execute(update(Document).values(texte_extrait="abcd"))
    rep = (await client.get("/api/documents/tree", params={"prefixe": "/z/", "flat": True})).json()
    assert rep["fichiers"][0]["texte_longueur"] == 4


async def test_tree_flat_filtre_texte(client, jeu):
    rep = (await client.get("/api/documents/tree", params={"prefixe": "/app/documents/Clients/", "flat": True})).json()
    assert sorted(f["nom"] for f in rep["fichiers"]) == ["a.pdf", "b.pdf"]


async def test_tree_ne_charge_pas_tous_les_chemins(client, jeu, requetes):
    """Plus aucune requête ne rapatrie une ligne par document : agrégat (GROUP BY) + fichiers directs."""
    requetes.clear()
    await client.get("/api/documents/tree", params={"prefixe": "/app/documents/"})
    gros = [s for s in requetes if "FROM documents" in s and "GROUP BY" not in s.upper() and "chemin IN" in s]
    assert not gros
    assert any("GROUP BY" in s.upper() for s in requetes)


@pytest.fixture
def requetes(test_engine):
    from sqlalchemy import event
    vues = []
    ecoute = lambda conn, cur, stmt, params, ctx, many: vues.append(stmt)  # noqa: E731
    event.listen(test_engine.sync_engine, "before_cursor_execute", ecoute)
    yield vues
    event.remove(test_engine.sync_engine, "before_cursor_execute", ecoute)


# ─── PostgreSQL réel (base jetable) : même jeu, même réponse ───────────────────────────────────

pg_seulement = pytest.mark.skipif(not PG_URL, reason="PG_TEST_DATABASE_URL non définie")


@pytest_asyncio.fixture
async def session_pg():
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
    from models.source import Source

    moteur = create_async_engine(PG_URL)
    async with moteur.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
        await conn.execute(text("DROP TABLE IF EXISTS documents, sources CASCADE"))
        for table in (Source.__table__, Document.__table__):
            await conn.run_sync(lambda c, t=table: t.create(c))
        await conn.execute(text("CREATE INDEX IF NOT EXISTS idx_documents_chemin_motif "
                                "ON documents (chemin text_pattern_ops)"))
    async with async_sessionmaker(moteur, class_=AsyncSession, expire_on_commit=False)() as s:
        for d in _jeu_documents():
            s.add(d)
        await s.commit()
        yield s
    async with moteur.begin() as conn:
        await conn.execute(text("DROP TABLE IF EXISTS documents, sources CASCADE"))
    await moteur.dispose()


@pg_seulement
@pytest.mark.parametrize("texte", [True, False])
@pytest.mark.parametrize("prefixe", PREFIXES)
async def test_pg_tree_identique_a_l_ancien_algorithme(session_pg, prefixe, texte):
    from services import arbre_documents
    rep = await arbre_documents.niveau_arbre(session_pg, prefixe, texte)
    dossiers, fichiers = _attendu(prefixe, texte)
    assert (rep["dossiers"], sorted(f["chemin"] for f in rep["fichiers"])) == (dossiers, fichiers)


@pg_seulement
async def test_pg_flat_et_plan_d_execution(session_pg):
    from sqlalchemy import text
    from services import arbre_documents
    plat, tronque = await arbre_documents.fichiers_a_plat(session_pg, "/app/documents/Clients/", False)
    assert tronque is False
    assert sorted(f["nom"] for f in plat) == ["a.pdf", "b.pdf", "c.pdf"]
    # Sans index le test n'a pas de valeur : le plan doit passer par l'index de motif quand la table est grosse.
    await session_pg.execute(text("SET enable_seqscan = off"))
    stmt = arbre_documents.requete_agregat(session_pg, "/app/documents/Clients/", True)
    plan = "\n".join(r[0] for r in (await session_pg.execute(
        text("EXPLAIN " + str(stmt.compile(session_pg.get_bind(), compile_kwargs={"literal_binds": True}))))).all())
    assert "idx_documents_chemin_motif" in plan, plan
