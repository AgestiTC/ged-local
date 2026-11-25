"""
Tests — proposition de rangement d'un scan par l'IA LOCALE (plan scans, phase 5.2)
=================================================================================
Sans Ollama ni NAS : l'appel du modèle et le listage des dossiers sont injectés (réponses fictives).

- chaque scan reçoit une proposition (nom + dossier), écrite en base, POUR son utilisateur ;
- un scan arrivé seul n'a que les profils partagés ; à l'ouverture de la boîte il est attribué
  à la personne connectée et le dossier lui est reproposé (tâche directe) ;
- rien n'est rangé : le fichier ne bouge pas tant que l'utilisateur n'a pas validé ;
- jamais GECO depuis une tâche de fond ; pas de tâche en double ; seuil « sûre » réglable.
"""
import json
import uuid
from datetime import datetime, timezone
from unittest.mock import patch

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from models.auth import Utilisateur
from models.document import Document
from models.job import Job
from models.scan import Scan, ScanProfil
from services import job_handlers, job_worker as jw, runtime_config
from services import scan_proposition as sp
from services.job_worker import JobContext

MAINTENANT = datetime(2026, 11, 25, 10, 0, tzinfo=timezone.utc)
BOITE = "smb://nas/Documents/Scans"
TEXTE = "EDF — Facture d'électricité du 12/11/2026. Montant TTC 84,20 €. Échéance 01/12/2026."


@pytest.fixture(autouse=True)
def _propre():
    sp.vider_cache()
    runtime_config._overrides.pop("scan_seuil_sure", None)
    yield
    sp.vider_cache()
    runtime_config._overrides.pop("scan_seuil_sure", None)
    runtime_config._overrides.pop("scan_boite_chemin", None)


def reponse(**champs) -> str:
    base = {"type": "Facture", "emetteur": "EDF", "date": "2026-11-12", "objet": "électricité",
            "nom": "2026-11-12_EDF_facture-electricite", "profil": "Facture",
            "destination": "smb://nas/Documents/Factures/2026/Énergie", "tags": ["énergie"],
            "confiance": 0.9, "raison": "En-tête EDF, montant TTC"}
    base.update(champs)
    return json.dumps(base)


class FausseIA:
    def __init__(self, texte: str):
        self.texte, self.prompts, self.modeles = texte, [], []

    async def __call__(self, prompt: str, modele: str) -> str:
        self.prompts.append(prompt)
        self.modeles.append(modele)
        return self.texte


async def faux_nas(chemin: str) -> list[str]:
    return {"smb://nas/Documents/Factures/2026": ["Énergie", "Téléphone"],
            "smb://nas/homes/Tom/Santé": ["Ordonnances"]}.get(chemin, [])


async def _scan(db, *, utilisateur_id=None, texte=TEXTE, chemin=f"{BOITE}/scan001.pdf") -> Scan:
    d = Document(chemin=chemin, nom=chemin.rsplit("/", 1)[-1], extension="pdf", hash_sha256=uuid.uuid4().hex * 2,
                 statut="enriched", source="watch", texte_extrait=texte)
    db.add(d)
    await db.flush()
    s = Scan(document_id=d.id, statut="indexe", origine="boite", utilisateur_id=utilisateur_id)
    db.add(s)
    await db.flush()
    return s


async def _tom(db) -> Utilisateur:
    u = Utilisateur(emetteur="sso", sub=f"tom-{uuid.uuid4().hex[:6]}", identifiant="Tom", role="utilisateur")
    db.add(u)
    await db.flush()
    return u


async def _profils(db, tom_id=None):
    facture = ScanProfil(nom="Facture", destination="smb://nas/Documents/Factures/{annee}", mots_cles=["facture"],
                         tags=[], actif=True, position=0)
    sante = ScanProfil(nom="Santé Tom", destination="smb://nas/homes/{utilisateur}/Santé", tags=[], actif=True,
                       position=1, proprietaire_id=tom_id)
    db.add_all([facture, sante])
    await db.flush()
    return facture, sante


# ─── calculer ──────────────────────────────────────────────────────────────────────────

async def test_proposition_ecrite_en_base_sans_rien_ranger(db_session):
    facture, _ = await _profils(db_session)
    scan = await _scan(db_session)
    ia = FausseIA(reponse())
    prop = await sp.calculer(db_session, scan, appel=ia, lister=faux_nas, maintenant=MAINTENANT)

    assert prop["profil_id"] == str(facture.id)
    assert prop["destination"] == "smb://nas/Documents/Factures/2026/Énergie"
    assert prop["nom"] == "2026-11-12_EDF_facture-electricite.pdf" and prop["nom_par"] == "ia"
    assert prop["par"] == "local" and prop["pour_utilisateur_id"] is None
    assert prop["accord_mots_cles"] is True and prop["mots_cles"]["nom"] == "Facture"
    assert scan.proposition_ia["local"] == prop
    # Rien n'a bougé : le document est toujours dans la boîte, le scan toujours « indexe ».
    doc = await db_session.get(Document, scan.document_id)
    assert doc.chemin == f"{BOITE}/scan001.pdf" and scan.statut == "indexe"
    # Le prompt montre la liste fermée et le texte OCR ; le modèle est celui de l'usage existant.
    assert "smb://nas/Documents/Factures/2026/Téléphone" in ia.prompts[0] and "Montant TTC" in ia.prompts[0]
    assert ia.modeles[0] == runtime_config.model_for("classement_plan")


async def test_scan_sans_utilisateur_ne_voit_que_les_profils_partages(db_session):
    tom = await _tom(db_session)
    await _profils(db_session, tom.id)
    scan = await _scan(db_session)
    ia = FausseIA(reponse(profil="Santé Tom", destination="smb://nas/homes/Tom/Santé"))
    prop = await sp.calculer(db_session, scan, appel=ia, lister=faux_nas, maintenant=MAINTENANT)
    assert "Santé Tom" not in ia.prompts[0] and "homes" not in ia.prompts[0]
    # L'IA a cité un profil qu'on ne lui a pas montré : pas de profil, mais le nom reste.
    assert prop["profil_id"] is None and prop["nom"] == "2026-11-12_EDF_facture-electricite.pdf"


async def test_scan_de_tom_voit_ses_profils_et_son_dossier_perso(db_session):
    tom = await _tom(db_session)
    _, sante = await _profils(db_session, tom.id)
    scan = await _scan(db_session, utilisateur_id=tom.id)
    ia = FausseIA(reponse(profil="Santé Tom", destination="smb://nas/homes/Tom/Santé/Ordonnances"))
    prop = await sp.calculer(db_session, scan, appel=ia, lister=faux_nas, maintenant=MAINTENANT)
    assert "smb://nas/homes/Tom/Santé/Ordonnances" in ia.prompts[0]
    assert prop["profil_id"] == str(sante.id) and prop["destination"] == "smb://nas/homes/Tom/Santé/Ordonnances"
    assert prop["pour_utilisateur_id"] == str(tom.id) and sp.a_jour_pour(scan)


async def test_profil_d_un_autre_utilisateur_jamais_propose(db_session):
    tom = await _tom(db_session)
    autre = Utilisateur(emetteur="sso", sub="autre", identifiant="Autre", role="utilisateur")
    db_session.add(autre)
    await db_session.flush()
    await _profils(db_session, tom.id)
    scan = await _scan(db_session, utilisateur_id=autre.id)
    ia = FausseIA(reponse(profil="Santé Tom", destination="smb://nas/homes/Tom/Santé"))
    prop = await sp.calculer(db_session, scan, appel=ia, lister=faux_nas, maintenant=MAINTENANT)
    assert "Santé Tom" not in ia.prompts[0] and prop["profil_id"] is None


@pytest.mark.parametrize("brut", ["", "pas du json", "{}", json.dumps({"profil": None, "type": None})])
async def test_reponse_inutilisable_rien_d_ecrit(db_session, brut):
    await _profils(db_session)
    scan = await _scan(db_session)
    assert await sp.calculer(db_session, scan, appel=FausseIA(brut), lister=faux_nas, maintenant=MAINTENANT) is None
    assert scan.proposition_ia is None


async def test_sans_texte_pas_d_appel(db_session):
    await _profils(db_session)
    scan = await _scan(db_session, texte="   ")
    ia = FausseIA(reponse())
    assert await sp.calculer(db_session, scan, appel=ia, lister=faux_nas) is None and ia.prompts == []


async def test_jamais_geco_en_tache_de_fond(db_session, monkeypatch):
    await _profils(db_session)
    scan = await _scan(db_session)
    monkeypatch.setattr(runtime_config, "model_for", lambda usage: "geco/gpt-x")
    ia = FausseIA(reponse())
    with pytest.raises(RuntimeError, match="reste locale"):
        await sp.calculer(db_session, scan, appel=ia, lister=faux_nas)
    assert ia.prompts == [] and scan.proposition_ia is None


async def test_la_proposition_geco_est_conservee(db_session):
    await _profils(db_session)
    scan = await _scan(db_session)
    scan.proposition_ia = {"geco": {"profil_nom": "Facture"}}
    await sp.calculer(db_session, scan, appel=FausseIA(reponse()), lister=faux_nas, maintenant=MAINTENANT)
    assert set(scan.proposition_ia) == {"geco", "local"}


async def test_texte_ocr_borne_par_le_contexte(db_session):
    await _profils(db_session)
    scan = await _scan(db_session, texte="x" * 200_000)
    ia = FausseIA(reponse())
    await sp.calculer(db_session, scan, appel=ia, lister=faux_nas, maintenant=MAINTENANT)
    assert ia.prompts[0].count("x") <= sp.TEXTE_PLAFOND + 50


# ─── Seuil « sûre » ────────────────────────────────────────────────────────────────────

def test_seuil_sure_reglable():
    assert sp.seuil_sure() == 0.8
    runtime_config._overrides["scan_seuil_sure"] = "0,65"
    assert sp.seuil_sure() == 0.65
    runtime_config._overrides["scan_seuil_sure"] = "7"
    assert sp.seuil_sure() == 1.0
    runtime_config._overrides["scan_seuil_sure"] = "beaucoup"
    assert sp.seuil_sure() == 0.8


def test_est_sure():
    ok = {"profil_id": "p", "destination": "d", "confiance": 0.8}
    assert sp.est_sure(ok, 0.8) and not sp.est_sure(ok, 0.81)
    assert not sp.est_sure({**ok, "profil_id": None}, 0.1) and not sp.est_sure(None, 0.0)


# ─── File de tâches ────────────────────────────────────────────────────────────────────

async def test_demander_sans_doublon(db_session):
    scan = await _scan(db_session)
    assert await sp.demander(db_session, scan)
    assert await sp.demander(db_session, scan, direct=True) is None
    jobs = (await db_session.execute(select(Job).where(Job.type.in_(sp.TYPES)))).scalars().all()
    assert len(jobs) == 1 and jobs[0].type == sp.TYPE_LOT and jobs[0].parametres["scan_id"] == str(scan.id)


def test_types_classes_gpu_et_direct_interactif():
    assert jw.classe_tache(sp.TYPE_LOT) == "gpu" and jw.classe_tache(sp.TYPE_DIRECT) == "gpu"
    assert jw.priorite(sp.TYPE_DIRECT) == 0 and jw.priorite(sp.TYPE_LOT) == 1


@pytest_asyncio.fixture
async def fabrique(test_engine):
    f = async_sessionmaker(test_engine, expire_on_commit=False)
    with patch.object(job_handlers, "AsyncSessionLocal", f), patch.object(jw, "AsyncSessionLocal", f):
        yield f


async def test_handler_ecrit_la_proposition(fabrique, monkeypatch):
    async with fabrique() as db:
        await _profils(db)
        scan = await _scan(db)
        await db.commit()
        sid = str(scan.id)
    vrai = sp.calculer

    async def calcul_injecte(db, s, **_kw):
        return await vrai(db, s, appel=FausseIA(reponse()), lister=faux_nas, maintenant=MAINTENANT)
    monkeypatch.setattr(sp, "calculer", calcul_injecte)
    r = await jw._HANDLERS[sp.TYPE_DIRECT](JobContext(str(uuid.uuid4()), sp.TYPE_DIRECT, {"scan_id": sid}, None))
    assert r["proposition"] is True and r["profil"] == "Facture"
    async with fabrique() as db:
        assert (await db.get(Scan, uuid.UUID(sid))).proposition_ia["local"]["nom"].startswith("2026-11-12_EDF")


async def test_fin_d_enrichissement_d_un_scan_de_la_boite_demande_une_proposition(fabrique):
    runtime_config._overrides["scan_boite_chemin"] = BOITE
    async with fabrique() as db:
        dans = Document(chemin=f"{BOITE}/scan.pdf", nom="scan.pdf", extension="pdf", hash_sha256="b" * 64,
                        statut="extracted", texte_extrait=TEXTE)
        hors = Document(chemin="smb://nas/Documents/Autre/x.pdf", nom="x.pdf", extension="pdf", hash_sha256="c" * 64,
                        statut="extracted", texte_extrait=TEXTE)
        db.add_all([dans, hors])
        await db.flush()
        assert await job_handlers.proposer_si_scan_de_la_boite(db, hors) is None
        jid = await job_handlers.proposer_si_scan_de_la_boite(db, dans)
        assert jid and await job_handlers.proposer_si_scan_de_la_boite(db, dans) is None   # pas de doublon
        await db.commit()
        scan = (await db.execute(select(Scan).where(Scan.document_id == dans.id))).scalar_one()
        assert scan.origine == "boite" and scan.statut == "indexe" and scan.utilisateur_id is None


# ─── Ouverture de la boîte ─────────────────────────────────────────────────────────────

async def test_ouverture_attribue_et_repropose(db_session):
    from routers.scan import _attribuer_et_proposer
    tom = await _tom(db_session)
    a_personne = await _scan(db_session, chemin=f"{BOITE}/a.pdf")
    a_personne.proposition_ia = {"local": {"pour_utilisateur_id": None, "nom": "x.pdf"}}
    deja_a_tom = await _scan(db_session, utilisateur_id=tom.id, chemin=f"{BOITE}/b.pdf")
    deja_a_tom.proposition_ia = {"local": {"pour_utilisateur_id": str(tom.id)}}
    await db_session.flush()

    n = await _attribuer_et_proposer(db_session, tom.id)
    assert a_personne.utilisateur_id == tom.id and n == 1   # b est déjà à jour pour Tom
    (job,) = (await db_session.execute(select(Job).where(Job.type.in_(sp.TYPES)))).scalars().all()
    assert job.type == sp.TYPE_DIRECT and job.parametres["scan_id"] == str(a_personne.id)


async def test_ouverture_sans_authentification_n_attribue_pas(db_session):
    from routers.scan import _attribuer_et_proposer
    scan = await _scan(db_session)
    assert await _attribuer_et_proposer(db_session, None) == 1 and scan.utilisateur_id is None


async def test_boite_et_reproposer_par_l_api(client, db_session):
    runtime_config._overrides["scan_boite_chemin"] = BOITE
    db_session.add(Document(chemin=f"{BOITE}/facture.pdf", nom="facture.pdf", extension="pdf", hash_sha256="d" * 64,
                            statut="enriched", source="watch", texte_extrait=TEXTE))
    await db_session.flush()
    boite = (await client.get("/api/scan/inbox")).json()
    assert boite["seuil_sure"] == 0.8 and boite["propositions_en_file"] == 1
    item = boite["scans"][0]
    assert item["proposition_ia"] is None and item["proposition_sure"] is False

    r = await client.post(f"/api/scan/{item['id']}/proposer-ia")
    assert r.status_code == 202 and r.json()["deja_en_file"] is True   # celle de l'ouverture attend encore

    scan = await db_session.get(Scan, uuid.UUID(item["id"]))
    scan.proposition_ia = {"local": {"profil_id": "p", "destination": "d", "confiance": 0.95,
                                     "pour_utilisateur_id": None}}
    await db_session.flush()
    item = (await client.get("/api/scan/inbox")).json()["scans"][0]
    assert item["proposition_sure"] is True
    runtime_config._overrides["scan_seuil_sure"] = "0.99"
    assert (await client.get("/api/scan/inbox")).json()["scans"][0]["proposition_sure"] is False
