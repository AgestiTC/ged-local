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
from services import job_handlers, job_handlers_scan, runtime_config
from services import job_worker as jw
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
    with patch.object(job_handlers_scan, "AsyncSessionLocal", f), patch.object(jw, "AsyncSessionLocal", f):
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
    # Le rattachement n'est plus fait à l'ouverture de la boîte (étape 15) : la tâche de fond s'en charge.
    from services import scan_service
    assert await scan_service.rattacher_nouveaux(db_session) == 1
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


# ─── Second avis GECO (phase 5.3) ──────────────────────────────────────────────────────

from unittest.mock import AsyncMock  # noqa: E402

from models.metadata import MetadonneeIA  # noqa: E402
from services import (  # noqa: E402
    audit,
    modeles_externes,
    ollama_service,  # noqa: E402
)

GECO = "geco/modele-fictif"


def test_scan_sensible():
    assert sp.est_sensible(MetadonneeIA(categorie="santé", niveau_confidentialite="normal"))
    assert sp.est_sensible(MetadonneeIA(categorie="Santé", niveau_confidentialite=None))
    assert sp.est_sensible(MetadonneeIA(categorie="facture", niveau_confidentialite="confidentiel"))
    assert not sp.est_sensible(MetadonneeIA(categorie="facture", niveau_confidentialite="normal"))
    assert not sp.est_sensible(None)
    assert "« santé »" in sp.avertissement(MetadonneeIA(categorie="santé"), 1200) and "1200" in \
        sp.avertissement(MetadonneeIA(categorie="santé"), 1200)


async def test_calculer_geco_ecrit_a_part_et_refuse_un_nom_local(db_session):
    await _profils(db_session)
    scan = await _scan(db_session)
    scan.proposition_ia = {"local": {"nom": "a.pdf"}}
    ia = FausseIA(reponse())
    prop = await sp.calculer(db_session, scan, appel=ia, lister=faux_nas, maintenant=MAINTENANT, modele_geco=GECO)
    assert prop["par"] == "geco" and ia.modeles == [GECO]
    assert scan.proposition_ia["local"] == {"nom": "a.pdf"} and scan.proposition_ia["geco"] == prop
    with pytest.raises(ValueError):
        await sp.calculer(db_session, scan, appel=ia, lister=faux_nas, modele_geco="llama3.1")


@pytest.fixture
def geco_pret(monkeypatch):
    """Administrateur, bouton IA GECO activé : la résolution rend un modèle GECO. Le calcul est simulé et
    note si la sortie GECO était ouverte au moment de l'appel (c'est la route qui doit l'ouvrir)."""
    monkeypatch.setattr(audit, "role_courant", lambda: "admin")
    monkeypatch.setattr(audit, "auteur_courant", lambda: "admin-fictif")
    monkeypatch.setattr(modeles_externes, "resoudre_modele_interactif",
                        AsyncMock(return_value=modeles_externes.ModeleResolu(GECO, modeles_externes.ORIGINE_GECO)))
    appels: list[dict] = []

    async def faux_calcul(db, scan, **kw):
        appels.append({"modele_geco": kw.get("modele_geco"), "sortie": ollama_service._SORTIE_GECO.get()})
        scan.proposition_ia = {**(scan.proposition_ia or {}), "geco": {"par": "geco", "nom": "x.pdf"}}
        return scan.proposition_ia["geco"]
    monkeypatch.setattr(sp, "calculer", faux_calcul)
    journal = AsyncMock()
    monkeypatch.setattr(audit, "emit_strict", journal)
    return appels, journal


async def _scan_meta(db, categorie="facture", confidentialite="normal") -> Scan:
    scan = await _scan(db)
    db.add(MetadonneeIA(document_id=scan.document_id, categorie=categorie, niveau_confidentialite=confidentialite,
                        tags=[]))
    await db.flush()
    return scan


async def test_geco_ouvre_la_sortie_et_ecrit_la_proposition(client, db_session, geco_pret):
    appels, journal = geco_pret
    scan = await _scan_meta(db_session)
    r = await client.post(f"/api/scan/{scan.id}/proposer-ia", json={"destination": "geco"})
    assert r.status_code == 202, r.text
    assert r.json()["par"] == "geco" and r.json()["sensible"] is False
    assert appels == [{"modele_geco": GECO, "sortie": "/api/scan/proposer-ia"}]
    assert ollama_service._SORTIE_GECO.get() is None      # refermée après la requête
    journal.assert_not_called()                             # pas sensible : pas de consentement à tracer


async def test_geco_refuse_a_un_non_administrateur(client, db_session, geco_pret, monkeypatch):
    appels, _ = geco_pret
    monkeypatch.setattr(audit, "role_courant", lambda: "utilisateur")
    scan = await _scan_meta(db_session)
    r = await client.post(f"/api/scan/{scan.id}/proposer-ia", json={"destination": "geco"})
    assert r.status_code == 403 and appels == []


async def test_geco_refuse_aux_automates(client, db_session, geco_pret, monkeypatch):
    appels, _ = geco_pret
    monkeypatch.setattr(audit, "auteur_courant", lambda: "jeton:script")
    scan = await _scan_meta(db_session)
    r = await client.post(f"/api/scan/{scan.id}/proposer-ia", json={"destination": "geco"})
    assert r.status_code == 403 and appels == []


async def test_geco_refuse_bouton_sur_local(client, db_session, geco_pret, monkeypatch):
    appels, _ = geco_pret
    monkeypatch.setattr(modeles_externes, "resoudre_modele_interactif",
                        AsyncMock(return_value=modeles_externes.ModeleResolu("llama3.1:latest")))
    scan = await _scan_meta(db_session)
    r = await client.post(f"/api/scan/{scan.id}/proposer-ia", json={"destination": "geco"})
    assert r.status_code == 400 and "IA GECO" in r.json()["detail"] and appels == []


@pytest.mark.parametrize("categorie, confidentialite", [("santé", "normal"), ("facture", "confidentiel")])
async def test_geco_scan_sensible_exige_le_consentement(client, db_session, geco_pret, categorie, confidentialite):
    appels, journal = geco_pret
    scan = await _scan_meta(db_session, categorie, confidentialite)
    r = await client.post(f"/api/scan/{scan.id}/proposer-ia", json={"destination": "geco"})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "consentement_requis"
    assert "hors de votre réseau" in r.json()["detail"]["message"]
    assert appels == [] and journal.call_count == 0          # rien d'envoyé, rien de tracé

    r = await client.post(f"/api/scan/{scan.id}/proposer-ia", json={"destination": "geco", "consentement": True})
    assert r.status_code == 202 and r.json()["sensible"] is True and len(appels) == 1
    journal.assert_awaited_once()
    assert journal.await_args.args[0] == "scan_geco_consentement"
    assert journal.await_args.kwargs["cible"] == str(scan.id)


async def test_geco_sans_journal_pas_d_envoi(client, db_session, geco_pret, monkeypatch):
    appels, _ = geco_pret
    monkeypatch.setattr(audit, "emit_strict", AsyncMock(side_effect=RuntimeError("base du journal indisponible")))
    scan = await _scan_meta(db_session, "santé")
    with pytest.raises(RuntimeError):
        await client.post(f"/api/scan/{scan.id}/proposer-ia", json={"destination": "geco", "consentement": True})
    assert appels == []


async def test_geco_erreur_sans_contenu(client, db_session, geco_pret, monkeypatch):
    async def panne(db, scan, **kw):
        raise ConnectionError("détail interne avec texte OCR : Montant TTC 84,20")
    monkeypatch.setattr(sp, "calculer", panne)
    scan = await _scan_meta(db_session)
    r = await client.post(f"/api/scan/{scan.id}/proposer-ia", json={"destination": "geco"})
    assert r.status_code == 502 and "Montant" not in r.text


async def test_proposer_ia_local_par_defaut_et_corps_invalide(client, db_session):
    scan = await _scan_meta(db_session)
    assert (await client.post(f"/api/scan/{scan.id}/proposer-ia", json={"destination": "local"})).status_code == 202
    assert (await client.post(f"/api/scan/{scan.id}/proposer-ia", json={"destination": "ailleurs"})).status_code == 422


# ─── Bout en bout : route → calculer → OllamaService → faux AIGUILLEUR ─────────────────
# Rien n'est simulé entre la route et l'envoi : les vraies barrières d'`ollama_service` jouent
# (sortie ouverte par la route, destination relue « en base », journal `sortie_geco` avant envoi).

from tests.test_ia_geco import (  # noqa: E402
    CHEMIN_GECO,
    _faux_client,
    _liste_geco,
    _regler,
    _reponse_chat,
    acteur_admin,
    journal,
    mode_geco,
)
from tests.test_ia_geco import (
    GECO as GECO_T,
)

_ = (acteur_admin, journal, mode_geco)   # fixtures importées pour ce module


@pytest.fixture
def aiguilleur():
    vues: list = []

    def handler(request):
        vues.append(request)
        if request.url.path == CHEMIN_GECO:
            return _reponse_chat(reponse(confiance=0.7))
        return _liste_geco(GECO_T)
    _regler(modeles_externes_url="http://aiguilleur.test/modeles/externes")
    with _faux_client(handler):
        yield vues
    runtime_config._overrides.pop("modeles_externes_url", None)
    runtime_config._overrides.pop("ia_destination", None)
    runtime_config._overrides.pop("geco_modele", None)


async def test_bout_en_bout_geco_scan_sensible(client, db_session, mode_geco, journal, aiguilleur):
    await _profils(db_session)
    scan = await _scan_meta(db_session, "santé")
    assert (await client.post(f"/api/scan/{scan.id}/proposer-ia", json={"destination": "geco"})).status_code == 409
    assert not [r for r in aiguilleur if r.url.path == CHEMIN_GECO]          # rien n'est parti

    r = await client.post(f"/api/scan/{scan.id}/proposer-ia", json={"destination": "geco", "consentement": True})
    assert r.status_code == 202, r.text
    envois = [v for v in aiguilleur if v.url.path == CHEMIN_GECO]
    assert len(envois) == 1 and envois[0].headers["X-AI-Sortie"] == "geco"
    corps = json.loads(envois[0].content)
    assert corps["model"] == GECO_T and "Montant TTC" in corps["messages"][-1]["content"]
    actions = [e["action"] for e in journal]
    assert actions.index("scan_geco_consentement") < actions.index("sortie_geco")
    prop = r.json()["proposition"]
    assert prop["par"] == "geco" and prop["modele"] == GECO_T and prop["confiance"] == 0.7
    await db_session.refresh(scan)
    assert scan.proposition_ia["geco"]["nom"] == "2026-11-12_EDF_facture-electricite.pdf"


async def test_bout_en_bout_bouton_local_rien_ne_part(client, db_session, mode_geco, journal, aiguilleur):
    _regler(ia_destination="local")
    scan = await _scan_meta(db_session)
    r = await client.post(f"/api/scan/{scan.id}/proposer-ia", json={"destination": "geco"})
    assert r.status_code == 400
    assert not [v for v in aiguilleur if v.url.path == CHEMIN_GECO]
    assert "sortie_geco" not in [e["action"] for e in journal]


# ─── Écran de la boîte : sous-dossier, propositions sûres, seuil, profils « à moi » (5.4) ──

async def _scan_propose(db, facture, *, confiance=0.9, destination="smb://nas/Documents/Factures/2026/Énergie",
                        chemin=f"{BOITE}/s.pdf", pour=None):
    scan = await _scan(db, chemin=chemin)
    scan.proposition_ia = {"local": {"profil_id": str(facture.id), "profil_nom": "Facture", "destination": destination,
                                     "nom": "2026-11-12_EDF.pdf", "confiance": confiance, "pour_utilisateur_id": pour}}
    await db.flush()
    return scan


async def test_ranger_dans_un_sous_dossier_valide_ou_refuse(client, db_session):
    facture, _ = await _profils(db_session)
    scan = await _scan(db_session)
    annee = datetime.now(tz=timezone.utc).year
    ok = await client.post(f"/api/scan/{scan.id}/ranger", json={
        "profil_id": str(facture.id), "nom": "a.pdf", "dossier": f"smb://nas/Documents/Factures/{annee}/Énergie"})
    assert ok.status_code == 202
    job = await db_session.get(Job, uuid.UUID(ok.json()["job_id"]))
    assert job.parametres["dossier"] == f"smb://nas/Documents/Factures/{annee}/Énergie"
    for ailleurs in ("smb://nas/Documents/Santé", f"smb://nas/Documents/Factures/{annee}/../../Secret"):
        r = await client.post(f"/api/scan/{scan.id}/ranger", json={"profil_id": str(facture.id), "dossier": ailleurs})
        assert r.status_code == 400, ailleurs


async def test_valider_les_propositions_sures(client, db_session, monkeypatch):
    facture, _ = await _profils(db_session)
    annee = datetime.now(tz=timezone.utc).year
    dest = f"smb://nas/Documents/Factures/{annee}/Énergie"
    sure = await _scan_propose(db_session, facture, destination=dest, chemin=f"{BOITE}/1.pdf")
    faible = await _scan_propose(db_session, facture, confiance=0.5, destination=dest, chemin=f"{BOITE}/2.pdf")
    perimee = await _scan_propose(db_session, facture, destination=dest, chemin=f"{BOITE}/3.pdf",
                                  pour=str(uuid.uuid4()))   # calculée pour quelqu'un d'autre
    hors = await _scan_propose(db_session, facture, destination="smb://nas/Ailleurs", chemin=f"{BOITE}/4.pdf")
    r = await client.post("/api/scan/ranger-sures", json={"ids": [str(s.id) for s in (sure, faible, perimee, hors)]})
    assert r.status_code == 202
    corps = r.json()
    assert [j["scan_id"] for j in corps["jobs"]] == [str(sure.id)] and corps["ignores"] == 3
    job = await db_session.get(Job, uuid.UUID(corps["jobs"][0]["job_id"]))
    assert job.type == "scan_ranger" and job.parametres["dossier"] == dest and job.parametres["nom"] == "2026-11-12_EDF.pdf"
    # Seuil abaissé : la proposition « faible » devient sûre.
    runtime_config._overrides["scan_seuil_sure"] = "0.5"
    r = await client.post("/api/scan/ranger-sures", json={"ids": [str(faible.id)]})
    assert len(r.json()["jobs"]) == 1


async def test_seuil_reglable_par_la_config_des_scans(client, db_session):
    assert (await client.get("/api/scan/config")).json()["seuil_sure"] == 0.8
    r = await client.put("/api/scan/config", json={"seuil_sure": 0.65})
    assert r.status_code == 200 and r.json()["seuil_sure"] == 0.65
    assert sp.seuil_sure() == 0.65
    assert (await client.put("/api/scan/config", json={"seuil_sure": 1.5})).status_code == 422
    # N'envoyer que le seuil ne touche pas au dossier de la boîte.
    runtime_config._overrides["scan_boite_chemin"] = BOITE
    r = await client.put("/api/scan/config", json={"seuil_sure": 0.7})
    assert r.json()["boite_chemin"] == BOITE


def test_profil_prive_visible_de_son_seul_proprietaire():
    from routers.scan import _visible
    tom, autre = uuid.uuid4(), uuid.uuid4()
    prive = ScanProfil(nom="Santé Tom", destination="x", proprietaire_id=tom)
    partage = ScanProfil(nom="Maison", destination="x")
    assert _visible(prive, tom) and not _visible(prive, autre) and not _visible(prive, None)
    assert _visible(partage, None) and _visible(partage, autre)


async def test_profil_a_moi_sans_connexion_refuse(client):
    r = await client.post("/api/scan/profils", json={"nom": "Perso", "destination": "smb://nas/homes/{utilisateur}/F",
                                                     "prive": True})
    assert r.status_code == 400
    r = await client.post("/api/scan/profils", json={"nom": "Perso", "destination": "smb://nas/homes/{utilisateur}/F"})
    assert r.status_code == 201 and r.json()["proprietaire_id"] is None and r.json()["a_moi"] is False


# ─── Apprendre des corrections (5.5) ───────────────────────────────────────────────────

def _prop_locale(pid, **champs):
    base = {"profil_id": pid, "profil_nom": "Facture", "destination": "smb://nas/Documents/Factures/2026",
            "nom": "2026-11-12_EDF.pdf", "confiance": 0.7, "pour_utilisateur_id": None,
            "reconnaissance": {"type": "Facture", "emetteur": "EDF", "objet": "électricité", "date": "2026-11-12"}}
    base.update(champs)
    return base


def test_noter_correction_seulement_si_l_utilisateur_change():
    p = _prop_locale("p1")
    suivi = sp.noter_correction(p, profil_id="p1", profil_nom="Facture",
                                dossier="smb://nas/Documents/Factures/2026/", nom=None)
    assert suivi is None                                            # même profil, même dossier (slash ignoré), même nom
    assert sp.noter_correction(None, profil_id="p1", profil_nom="F", dossier="x", nom=None) is None
    autre_dossier = sp.noter_correction(p, profil_id="p1", profil_nom="Facture",
                                        dossier="smb://nas/Documents/Factures/2026/Énergie", nom=None)
    assert autre_dossier["choix"]["dossier"].endswith("Énergie") and autre_dossier["ia"]["destination"].endswith("2026")
    assert autre_dossier["reconnaissance"]["emetteur"] == "EDF"
    autre_nom = sp.noter_correction(p, profil_id="p1", profil_nom="Facture",
                                    dossier="smb://nas/Documents/Factures/2026", nom="EDF_octobre.pdf")
    assert autre_nom["choix"]["nom"] == "EDF_octobre.pdf"
    autre_profil = sp.noter_correction(p, profil_id="p2", profil_nom="Énergie",
                                       dossier="smb://nas/Documents/Factures/2026", nom=None)
    assert autre_profil["choix"]["profil_nom"] == "Énergie"


def test_texte_exemples():
    assert sp.texte_exemples([]) == ""
    c = sp.noter_correction(_prop_locale("p1"), profil_id="p1", profil_nom="Facture",
                            dossier="smb://nas/Documents/Factures/2026/Énergie", nom="EDF_octobre.pdf")
    t = sp.texte_exemples([c] * 8)
    assert t.count("\n- ") == sp.EXEMPLES_MAX
    assert "Facture · EDF · électricité" in t and "« smb://nas/Documents/Factures/2026/Énergie »" in t
    assert "sous le nom « EDF_octobre.pdf »" in t


async def test_ranger_autrement_garde_la_correction(client, db_session):
    facture, _ = await _profils(db_session)
    annee = datetime.now(tz=timezone.utc).year
    scan = await _scan(db_session)
    scan.proposition_ia = {"local": _prop_locale(str(facture.id), destination=f"smb://nas/Documents/Factures/{annee}")}
    await db_session.flush()
    r = await client.post(f"/api/scan/{scan.id}/ranger", json={
        "profil_id": str(facture.id), "dossier": f"smb://nas/Documents/Factures/{annee}/Énergie"})
    assert r.status_code == 202
    await db_session.refresh(scan)
    assert scan.correction_ia["choix"]["dossier"].endswith("/Énergie")


async def test_confirmer_tel_quel_ne_note_rien(client, db_session):
    facture, _ = await _profils(db_session)
    annee = datetime.now(tz=timezone.utc).year
    dest = f"smb://nas/Documents/Factures/{annee}"
    scan = await _scan(db_session)
    scan.proposition_ia = {"local": _prop_locale(str(facture.id), destination=dest)}
    await db_session.flush()
    r = await client.post(f"/api/scan/{scan.id}/ranger", json={
        "profil_id": str(facture.id), "dossier": dest, "nom": "2026-11-12_EDF.pdf"})
    assert r.status_code == 202
    await db_session.refresh(scan)
    assert scan.correction_ia is None
    # Sans dossier précisé : le dossier du profil, donc toujours la proposition suivie.
    r = await client.post(f"/api/scan/{scan.id}/ranger", json={"profil_id": str(facture.id)})
    await db_session.refresh(scan)
    assert scan.correction_ia is None


async def test_les_corrections_deviennent_des_exemples_du_meme_utilisateur(db_session):
    tom = await _tom(db_session)
    autre = Utilisateur(emetteur="sso", sub="autre-ex", identifiant="Autre", role="utilisateur")
    db_session.add(autre)
    await db_session.flush()
    facture, sante = await _profils(db_session, tom.id)
    def corr(pid, nom_profil, dossier, emetteur):
        return {"le": "2026-11-25T10:00:00+00:00", "reconnaissance": {"type": "Facture", "emetteur": emetteur},
                "ia": {"destination": "smb://nas/Documents/Factures/2026"},
                "choix": {"profil_id": pid, "profil_nom": nom_profil, "dossier": dossier, "nom": None}}
    passe = await _scan(db_session, utilisateur_id=tom.id, chemin=f"{BOITE}/old1.pdf")
    passe.correction_ia = corr(str(facture.id), "Facture", "smb://nas/Documents/Factures/2026/Énergie", "EDF-TOM")
    d_autre = await _scan(db_session, utilisateur_id=autre.id, chemin=f"{BOITE}/old2.pdf")
    d_autre.correction_ia = corr(str(facture.id), "Facture", "smb://nas/X", "EMETTEUR-AUTRE")
    prive = await _scan(db_session, utilisateur_id=tom.id, chemin=f"{BOITE}/old3.pdf")
    prive.correction_ia = corr(str(uuid.uuid4()), "Profil disparu", "smb://nas/Y", "EMETTEUR-PROFIL-INCONNU")
    await db_session.flush()

    scan = await _scan(db_session, utilisateur_id=tom.id)
    ia = FausseIA(reponse())
    await sp.calculer(db_session, scan, appel=ia, lister=faux_nas, maintenant=MAINTENANT)
    assert "Corrections récentes" in ia.prompts[0] and "EDF-TOM" in ia.prompts[0]
    assert "EMETTEUR-AUTRE" not in ia.prompts[0]                 # les papiers d'un autre restent à lui
    assert "EMETTEUR-PROFIL-INCONNU" not in ia.prompts[0]        # profil absent de ceux montrés à l'IA


async def test_sans_correction_pas_de_bloc_exemples(db_session):
    await _profils(db_session)
    scan = await _scan(db_session)
    ia = FausseIA(reponse())
    await sp.calculer(db_session, scan, appel=ia, lister=faux_nas, maintenant=MAINTENANT)
    assert "Corrections récentes" not in ia.prompts[0]
