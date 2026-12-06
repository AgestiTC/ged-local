"""
Tests — doublon de re-scan (plan scans, phase 4). Textes fictifs.

- le même papier rescanné, même avec des fautes d'OCR, est reconnu ;
- la facture du mois suivant du même fournisseur NE l'est PAS (ses nombres diffèrent) ;
- un doublon probable s'affiche, mais n'entre jamais dans « Valider les propositions sûres » ;
- rien n'est supprimé ni déplacé.
"""
import uuid
from datetime import datetime, timezone
from unittest.mock import patch

import pytest_asyncio
from sqlalchemy.ext.asyncio import async_sessionmaker

from models.document import Document
from models.scan import Scan, ScanProfil
from services import job_handlers_scan, runtime_config
from services import job_worker as jw
from services import scan_doublon as sd
from services import scan_proposition as sp
from services.job_worker import JobContext

FACTURE = """ENERGIE FICTIVE SA - Facture n° 2026-118733 du 12/11/2026
Client : M. Exemple, 4 rue des Lilas 31000 Toulouse. Référence client 7788990011
Période du 01/10/2026 au 31/10/2026. Consommation électricité 412 kWh.
Abonnement 12,40 EUR. Consommation 61,30 EUR. Taxes 10,50 EUR. Montant TTC 84,20 EUR.
À payer avant le 01/12/2026 par prélèvement."""
RESCAN = (FACTURE.replace("électricité", "electricite").replace("Lilas", "Li1as")
          .replace("prélèvement", "prelevernent").replace("Toulouse", "Toul0use"))
MOIS_SUIVANT = (FACTURE.replace("118733", "131904").replace("12/11/2026", "12/12/2026")
                .replace("01/10/2026", "01/11/2026").replace("31/10/2026", "30/11/2026").replace("412", "455")
                .replace("61,30", "67,90").replace("10,50", "11,10").replace("84,20", "91,40")
                .replace("01/12/2026", "01/01/2027"))
AUTRE = "Mairie fictive. Inscription scolaire de votre enfant pour l'année 2027. Merci de fournir un justificatif."


# ─── Ressemblance ──────────────────────────────────────────────────────────────────────

def test_meme_papier_rescanne_reconnu():
    assert sd.similarite(FACTURE, RESCAN) >= sd.SEUIL_DOUBLON


def test_facture_du_mois_suivant_pas_un_doublon():
    assert sd.similarite(FACTURE, MOIS_SUIVANT) < sd.SEUIL_DOUBLON


def test_papier_sans_rapport():
    assert sd.similarite(FACTURE, AUTRE) < 0.1
    assert sd.similarite("", "") == 0.0


def test_sans_aucun_nombre_jamais_au_dessus_du_plafond():
    texte = "Courrier fictif de la mairie concernant le ramassage des encombrants dans le quartier"
    assert sd.similarite(texte, texte) == 0.75 < sd.SEUIL_DOUBLON


def test_jetons_distinctifs():
    assert sd.jetons_distinctifs(FACTURE) == ["7788990011", "118733", "31000"]
    assert sd.jetons_distinctifs(AUTRE) == ["justificatif", "inscription", "scolaire"]   # sans numéro : mots longs
    assert sd.jetons_distinctifs("") == []


def test_meilleur_doublon():
    candidats = [("d1", "mois-suivant.pdf", "smb://nas/F/2026/a.pdf", MOIS_SUIVANT),
                 ("d2", "facture.pdf", "smb://nas/F/2026/b.pdf", FACTURE),
                 ("d3", "autre.pdf", "smb://nas/A/c.pdf", AUTRE)]
    m = sd.meilleur_doublon(RESCAN, candidats)
    assert m["document_id"] == "d2" and m["nom"] == "facture.pdf" and m["similarite"] >= sd.SEUIL_DOUBLON
    assert sd.meilleur_doublon(RESCAN, candidats[:1]) is None
    assert sd.meilleur_doublon(RESCAN, []) is None


# ─── Recherche ─────────────────────────────────────────────────────────────────────────

async def test_chercher_avec_chercheur_injecte(db_session):
    doc = Document(chemin="smb://nas/Scans/s.pdf", nom="s.pdf", extension="pdf", hash_sha256="a" * 64,
                   statut="enriched", texte_extrait=RESCAN)
    db_session.add(doc)
    await db_session.flush()
    vus = {}

    async def chercheur(jetons, exclus):
        vus["jetons"], vus["exclus"] = jetons, exclus
        return [("d2", "facture.pdf", "smb://nas/F/b.pdf", FACTURE)]
    trouve = await sd.chercher(db_session, doc, chercheur=chercheur)
    assert trouve["document_id"] == "d2"
    assert vus["exclus"] == [str(doc.id)] and "7788990011" in vus["jetons"]


async def test_sans_postgresql_ni_chercheur_rien(db_session):
    doc = Document(chemin="x", nom="x.pdf", extension="pdf", hash_sha256="b" * 64, statut="enriched",
                   texte_extrait=FACTURE)
    db_session.add(doc)
    await db_session.flush()
    assert await sd.chercher(db_session, doc) is None          # SQLite : pas d'index plein texte
    vide = Document(chemin="y", nom="y.pdf", extension="pdf", hash_sha256="c" * 64, statut="enriched", texte_extrait="  ")
    assert await sd.chercher(db_session, vide, chercheur=lambda *a: None) is None


# ─── Dans la proposition et la boîte ───────────────────────────────────────────────────

@pytest_asyncio.fixture
async def fabrique(test_engine):
    f = async_sessionmaker(test_engine, expire_on_commit=False)
    with patch.object(job_handlers_scan, "AsyncSessionLocal", f), patch.object(jw, "AsyncSessionLocal", f):
        yield f


async def _scan_en_base(f, texte, nom):
    async with f() as db:
        doc = Document(chemin=f"smb://nas/Scans/{nom}", nom=nom, extension="pdf", hash_sha256=uuid.uuid4().hex * 2,
                       statut="enriched", texte_extrait=texte)
        db.add(doc)
        await db.flush()
        scan = Scan(document_id=doc.id, statut="indexe", origine="boite")
        db.add(scan)
        await db.commit()
        return str(scan.id)


async def test_le_job_note_le_doublon_meme_si_l_ia_ne_dit_rien(fabrique, monkeypatch):
    sid = await _scan_en_base(fabrique, RESCAN, "s.pdf")

    async def faux_chercher(db, document, **_):
        return {"document_id": "d2", "nom": "facture.pdf", "chemin": "smb://nas/F/b.pdf", "similarite": 0.9}

    async def ia_muette(db, s, **_):
        return None
    monkeypatch.setattr(sd, "chercher", faux_chercher)
    monkeypatch.setattr(sp, "calculer", ia_muette)
    await jw._HANDLERS[sp.TYPE_LOT](JobContext(str(uuid.uuid4()), sp.TYPE_LOT, {"scan_id": sid}, None))
    async with fabrique() as db:
        s = await db.get(Scan, uuid.UUID(sid))
        assert s.proposition_ia["doublon"]["document_id"] == "d2"
        assert (await db.get(Document, s.document_id)).chemin == "smb://nas/Scans/s.pdf"   # rien n'a bougé


async def test_une_panne_de_la_recherche_n_empeche_pas_la_proposition(fabrique, monkeypatch):
    sid = await _scan_en_base(fabrique, FACTURE, "t.pdf")
    appels = []

    async def panne(*a, **k):
        raise RuntimeError("index indisponible")

    async def ia(db, s, **_):
        appels.append(s.id)
        return None
    monkeypatch.setattr(sd, "chercher", panne)
    monkeypatch.setattr(sp, "calculer", ia)
    await jw._HANDLERS[sp.TYPE_LOT](JobContext(str(uuid.uuid4()), sp.TYPE_LOT, {"scan_id": sid}, None))
    assert len(appels) == 1


async def test_un_doublon_n_est_jamais_dans_les_propositions_sures(client, db_session):
    runtime_config._overrides["scan_boite_chemin"] = "smb://nas/Scans"
    try:
        annee = datetime.now(tz=timezone.utc).year
        profil = ScanProfil(nom="Facture", destination="smb://nas/Documents/Factures/{annee}", tags=[], actif=True,
                            position=0)
        db_session.add(profil)
        doc = Document(chemin="smb://nas/Scans/s.pdf", nom="s.pdf", extension="pdf", hash_sha256="f" * 64,
                       statut="enriched", texte_extrait=RESCAN)
        db_session.add(doc)
        await db_session.flush()
        prop = {"profil_id": str(profil.id), "destination": f"smb://nas/Documents/Factures/{annee}", "nom": "a.pdf",
                "confiance": 0.99, "pour_utilisateur_id": None}
        scan = Scan(document_id=doc.id, statut="indexe", origine="boite", proposition_ia={
            "local": prop, "doublon": {"document_id": "d2", "nom": "facture.pdf", "chemin": "x", "similarite": 0.9}})
        db_session.add(scan)
        await db_session.flush()

        item = (await client.get("/api/scan/inbox")).json()["scans"][0]
        assert item["proposition_sure"] is False and item["proposition_ia"]["doublon"]["nom"] == "facture.pdf"
        r = (await client.post("/api/scan/ranger-sures", json={"ids": [str(scan.id)]})).json()
        assert r["jobs"] == [] and r["ignores"] == 1
        # Sans doublon, la même proposition est sûre.
        scan.proposition_ia = {"local": prop}
        await db_session.flush()
        assert (await client.get("/api/scan/inbox")).json()["scans"][0]["proposition_sure"] is True
    finally:
        runtime_config._overrides.pop("scan_boite_chemin", None)
