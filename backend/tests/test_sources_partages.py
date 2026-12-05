"""Tests — plan partages NAS, étape 3 (04/12/2026) : `source_partages` rempli DEPUIS L'INDEX, rattaché à la
source qui lit l'hôte aujourd'hui (la plus ancienne source GED), sans jamais écraser un réglage, idempotent,
aucune fiche touchée. Données fictives."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from models.document import Document
from models.job import Job
from models.source import Source, SourcePartage
from services.sources_partages import lignes_a_creer, remplir_depuis_index

T0 = datetime(2026, 12, 1, tzinfo=timezone.utc)


class TestLignesACreer:
    def test_la_plus_ancienne_source_ged_de_l_hote_lit_le_partage(self):
        a, b = uuid.uuid4(), uuid.uuid4()
        lignes = lignes_a_creer({("nas", "homes"), ("nas", "music"), ("autre", "x"), ("nas", "")},
                                [{"id": a, "hote": "nas"}, {"id": b, "hote": "nas"}],
                                {(str(a), "music"): T0}, existantes=set())
        assert [(lg["source_id"], lg["partage"], lg["suivi"], lg["dernier_sync"]) for lg in lignes] == [
            (a, "homes", True, None), (a, "music", True, T0)], "hôte sans source GED et partage vide ignorés"

    def test_une_ligne_existante_n_est_jamais_recree(self):
        a = uuid.uuid4()
        assert lignes_a_creer({("nas", "homes")}, [{"id": a, "hote": "nas"}], {}, {(str(a), "homes")}) == []


async def _source(db, libelle, usage="ged", age=0) -> Source:
    s = Source(libelle=libelle, type="smb", hote="192.168.42.200", identifiant=libelle, usage=usage,
               created_at=T0 - timedelta(days=age))
    db.add(s)
    await db.flush()
    return s


@pytest.mark.asyncio
async def test_rempli_depuis_l_index_sans_rien_ecraser(db_session):
    await _source(db_session, "svc-rangement", usage="rangement", age=30)
    tom = await _source(db_session, "Tom", age=20)
    await _source(db_session, "svc-ged", age=1)
    for i, ch in enumerate(["homes/Tom/a.pdf", "homes/MLB/b.pdf", "music/x.mp3", "photo/IMG.jpg"]):
        db_session.add(Document(chemin=f"smb://192.168.42.200/{ch}", nom=ch.rsplit("/", 1)[1], extension="pdf",
                                hash_sha256=str(i) * 64))
    db_session.add(Document(chemin="/app/documents/local.pdf", nom="local.pdf", extension="pdf", hash_sha256="9" * 64))
    db_session.add_all([
        Job(type="sync_source", statut="completed", parametres={"source_id": str(tom.id), "partage": "music"},
            completed_at=T0),
        Job(type="sync_source", statut="completed", parametres={"source_id": str(tom.id), "partage": "music"},
            completed_at=T0 + timedelta(hours=1)),
        Job(type="sync_source", statut="failed", parametres={"source_id": str(tom.id), "partage": "photo"},
            completed_at=T0 + timedelta(hours=2)),
    ])
    # Un réglage déjà fait (photo : plus suivi) ne doit pas être écrasé.
    db_session.add(SourcePartage(source_id=tom.id, partage="photo", suivi=False))
    await db_session.flush()

    assert await remplir_depuis_index(db_session) == 2
    assert await remplir_depuis_index(db_session) == 0, "idempotent"
    lignes = {p.partage: p for p in (await db_session.execute(select(SourcePartage))).scalars().all()}
    assert set(lignes) == {"homes", "music", "photo"}
    assert {p.source_id for p in lignes.values()} == {tom.id}, \
        "la source du Rangement et la source GED plus récente ne lisent pas ces partages"
    assert lignes["homes"].suivi and lignes["music"].suivi and not lignes["photo"].suivi
    assert lignes["music"].dernier_sync.replace(tzinfo=timezone.utc) == T0 + timedelta(hours=1), \
        "dernière synchro RÉUSSIE"
    assert lignes["homes"].dernier_sync is None and lignes["music"].profil == "complet"
    assert lignes["music"].etat == "ok"
    assert not lignes["homes"].decouverte and lignes["music"].decouverte,         "homes = un dossier par compte : pas de découverte d'office"


# ─── Étape 4a : périmètres par partage, racine, panne ───────────────────────────────────────────────────

from unittest.mock import AsyncMock, patch  # noqa: E402

from services import sources_partages, sync_service  # noqa: E402
from services.sources_partages import perimetres, perimetres_source  # noqa: E402

EXT = {"pdf", "jpg"}


def _d(nom):
    return {"nom": nom, "dossier": True, "taille": 0}


def _f(nom, taille=10):
    return {"nom": nom, "dossier": False, "taille": taille, "mtime": 1_700_000_000.0}


class TestPerimetres:
    def test_sans_decouverte_un_nouveau_dossier_est_signale_pas_synchronise(self):
        r = perimetres("homes", [_d("Tom"), _d("geco-depot"), _d("svc-ged"), _d(".Maildir")], {"Tom"},
                       False, EXT, decouverte=False)
        assert [s["chemin"] for s in r["scopes"]] == ["/Tom"]
        assert r["nouveaux"] == ["geco-depot", "svc-ged"], "signalés ; les dossiers cachés sont ignorés"

    def test_racine_du_nas_reunie_a_l_index_sans_la_casse(self):
        r = perimetres("Scan", [_d("FACTURE"), _d("Contrats"), _d("#recycle"), _d(".TemporaryItems"), _f("a.pdf")],
                       {"facture", "Ancien"}, idx_racine=False, extensions=EXT)
        assert [(s["chemin"], s["recursive"]) for s in r["scopes"]] == [
            ("/Contrats", True), ("/facture", True), ("/", False)], \
            "nom de l'INDEX gardé (même adresse), dossier nouveau découvert, système ignoré, racine non récursive"
        assert r["nouveaux"] == ["Contrats"] and r["disparus"] == ["Ancien"], "un dossier disparu n'est pas synchronisé"

    def test_pas_de_perimetre_racine_sans_fichier_retenu(self):
        r = perimetres("homes", [_d("Tom"), _f("Thumbs.db"), _f("note.xyz")], {"Tom"}, False, EXT)
        assert [s["chemin"] for s in r["scopes"]] == ["/Tom"]
        r = perimetres("photo", [_d("MaTo")], {"MaTo"}, idx_racine=True, extensions=EXT)
        assert r["scopes"][-1] == {"chemin": "/", "partage": "photo", "recursive": False}, \
            "des fiches à la racine : la racine est relue (pour les voir disparaître)"


@pytest.mark.asyncio
async def test_panne_signalee_une_fois_puis_retour(db_session):
    tom = await _source(db_session, "Tom", age=20)
    autre = await _source(db_session, "svc-ged", age=1)
    db_session.add(Document(chemin="smb://192.168.42.200/photo/MaTo/a.jpg", nom="a.jpg", extension="jpg",
                            hash_sha256="a" * 64))
    db_session.add_all([SourcePartage(source_id=tom.id, partage="photo", suivi=True, intervalle_minutes=120),
                        SourcePartage(source_id=tom.id, partage="Scans_Epson", suivi=True),
                        SourcePartage(source_id=tom.id, partage="docker", suivi=False)])
    await db_session.flush()
    notifier = AsyncMock(return_value=1)
    with patch("services.smb_service.list_shares", AsyncMock(return_value=["photo", "docker"])), \
         patch("services.smb_service.browse", AsyncMock(return_value=[_d("MaTo"), _d("Nouveau"), _f("IMG.jpg")])), \
         patch("services.notifier.notifier", notifier), \
         patch("services.runtime_config.effective_extensions", return_value=EXT):
        scopes = await perimetres_source(db_session, tom)
        await perimetres_source(db_session, tom)
        assert await perimetres_source(db_session, autre) == [], "une source sans partage suivi ne voit rien"
    assert [(s["partage"], s["chemin"], s["recursive"], s["intervalle"]) for s in scopes] == [
        ("photo", "/MaTo", True, 120), ("photo", "/Nouveau", True, 120), ("photo", "/", False, 120)]
    epson = (await db_session.execute(select(SourcePartage).where(SourcePartage.partage == "Scans_Epson"))).scalar_one()
    assert epson.etat == "injoignable" and "n'existe plus" in epson.erreur
    assert notifier.await_count == 1, "signalé UNE fois, pas à chaque passage"
    with patch("services.smb_service.list_shares", AsyncMock(return_value=["photo", "Scans_Epson"])), \
         patch("services.smb_service.browse", AsyncMock(return_value=[_d("Non classé")])), \
         patch("services.runtime_config.effective_extensions", return_value=EXT):
        await perimetres_source(db_session, tom)
    assert epson.etat == "ok" and epson.erreur is None and epson.erreur_depuis is None


@pytest.mark.asyncio
async def test_nas_injoignable_aucun_perimetre(db_session):
    tom = await _source(db_session, "Tom")
    db_session.add(SourcePartage(source_id=tom.id, partage="photo", suivi=True))
    await db_session.flush()
    with patch("services.smb_service.list_shares", AsyncMock(side_effect=ConnectionError("refusée"))), \
         patch("services.notifier.notifier", AsyncMock(return_value=1)):
        assert await perimetres_source(db_session, tom) == []
    sp = (await db_session.execute(select(SourcePartage))).scalar_one()
    assert sp.etat == "injoignable" and "NAS injoignable" in sp.erreur


@pytest.mark.asyncio
async def test_source_sans_ligne_prend_les_partages_de_l_index_si_elle_lit_l_hote(db_session):
    tom = await _source(db_session, "Tom", age=20)
    autre = await _source(db_session, "svc-ged", age=1)
    db_session.add(Document(chemin="smb://192.168.42.200/homes/Tom/a.pdf", nom="a.pdf", extension="pdf",
                            hash_sha256="b" * 64))
    await db_session.flush()
    assert [sp.partage for sp in await sources_partages.partages_suivis(db_session, tom)] == ["homes"]
    assert await sources_partages.partages_suivis(db_session, autre) == []
    assert (await db_session.execute(select(SourcePartage))).first() is None, "rien n'est écrit"


@pytest.mark.asyncio
async def test_synchro_de_la_racine_ne_lit_que_les_fichiers_de_racine():
    src = type("S", (), {"type": "smb", "hote": "nas", "identifiant": "Tom", "domaine": None, "libelle": "NAS"})()
    lister_index = AsyncMock(return_value={})
    with patch("services.smb_service.browse", AsyncMock(return_value=[_d("MaTo"), _f("IMG.jpg"), _f("x.tmp")])), \
         patch("services.runtime_config.effective_extensions", return_value=EXT), \
         patch.object(sync_service, "_lister_index", lister_index), \
         patch.object(sync_service, "_lister_smb", AsyncMock(side_effect=AssertionError("pas de parcours récursif"))), \
         patch.object(sync_service, "_traiter_fichier", AsyncMock(return_value=False)) as traiter, \
         patch.object(sync_service, "_profil_partage", AsyncMock(return_value="complet")), \
         patch.object(sync_service, "_appliquer_deplacements", AsyncMock(return_value=0)), \
         patch.object(sync_service, "_marquer_absents", AsyncMock(return_value=0)), \
         patch.object(sync_service, "_reactiver", AsyncMock(return_value=0)), \
         patch("services.extraction_factory.creer_service_extraction", return_value=object()):
        recap = await sync_service.synchroniser(src, "photo", "/", None, recursif=False)
    lister_index.assert_awaited_once_with("smb://nas/photo/", directs=True)
    assert [c.args[4]["chemin"] for c in traiter.await_args_list] == ["smb://nas/photo/IMG.jpg"]
    assert recap["nouveaux"] == 1 and recap["echecs"] == 0


# ─── Étape 4b : une source lectrice par partage ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_la_source_qui_suit_le_partage_le_lit(db_session):
    from services import crypto, file_access, scan_service
    from services.sources_partages import source_lectrice
    tom = await _source(db_session, "Tom", age=20)
    svc = await _source(db_session, "svc-ged", age=1)
    tom.secret_chiffre, svc.secret_chiffre = crypto.encrypt("mdp-tom"), crypto.encrypt("mdp-svc")
    db_session.add_all([SourcePartage(source_id=tom.id, partage="homes", suivi=True),
                        SourcePartage(source_id=svc.id, partage="Partage-Nas-Mato", suivi=True),
                        SourcePartage(source_id=svc.id, partage="music", suivi=False)])
    await db_session.flush()
    h = "192.168.42.200"
    assert (await source_lectrice(db_session, h, "partage-nas-mato")).id == svc.id, "suivie, sans la casse"
    assert (await source_lectrice(db_session, h, "homes")).id == tom.id
    assert (await source_lectrice(db_session, h, "music")).id == tom.id, "non suivi : la plus ancienne de l'hôte"
    assert (await source_lectrice(db_session, h)).id == tom.id
    assert await source_lectrice(db_session, "autre-nas", "homes") is None
    assert (await file_access._source_smb(db_session, h, "Partage-Nas-Mato")).id == svc.id
    assert await scan_service.creds_smb(db_session, h, "Partage-Nas-Mato") == ("svc-ged", "mdp-svc", None)
    assert await scan_service.creds_smb(db_session, h, "Scan") == ("Tom", "mdp-tom", None)


# ─── Étape 4c : déplacement en deux temps ───────────────────────────────────────────────────────────────

from sqlalchemy.ext.asyncio import async_sessionmaker  # noqa: E402

from models.metadata import MetadonneeIA  # noqa: E402
from services.sync_service import _rattacher_differes, recente_remplacable  # noqa: E402

R = "smb://nas/Partage-Nas-Mato/"


def test_la_recente_ne_cede_que_si_elle_n_a_rien_d_irremplacable():
    assert recente_remplacable({"statut": "catalogued"}, {"statut": "catalogued"})
    assert recente_remplacable({"statut": "enriched"}, {"statut": "extracted"})
    assert not recente_remplacable({"statut": "catalogued"}, {"statut": "enriched"}), "plus avancée : gardée"
    assert not recente_remplacable({"statut": "enriched"}, {"statut": "catalogued", "manuel": True})
    assert not recente_remplacable({"statut": "enriched"}, {"statut": "catalogued", "versions": True})


async def _fiche(db, rel, statut, taille=100, texte=None):
    d = Document(chemin=R + rel, nom=rel.rsplit("/", 1)[1], extension="jpg", hash_sha256=rel.ljust(64, "0")[:64],
                 taille_octets=taille, statut=statut, texte_extrait=texte)
    db.add(d)
    await db.flush()
    return d


@pytest.mark.asyncio
async def test_nouveau_recolle_sur_une_fiche_deja_absente(db_session, monkeypatch):
    monkeypatch.setattr(sync_service, "AsyncSessionLocal", async_sessionmaker(db_session.bind, expire_on_commit=False))
    ancienne = await _fiche(db_session, "[MaTo]/Dossier mariage/MAT_0878.jpg", "absent", texte="légende")
    db_session.add(MetadonneeIA(document_id=ancienne.id, categorie="Photos", tags=[], mots_cles=[], entites={}))
    homonyme = await _fiche(db_session, "[MaTo]/Autre/MAT_0001.jpg", "absent")
    await db_session.commit()
    nouveau = {"chemin": R + "[MaTo]/Dossier mariage/Photos-Mathilde/MAT_0878.jpg", "taille": 100, "mtime": None}
    autre = {"chemin": R + "[MaTo]/Dossier mariage/Photos-Mathilde/MAT_9999.jpg", "taille": 100, "mtime": None}
    ecarts = {"nouveaux": [nouveau, autre], "absents": []}
    assert await _rattacher_differes(ecarts, R, R + "[MaTo]/Dossier mariage/Photos-Mathilde/") == 1
    assert ecarts["nouveaux"] == [autre], "le recollé n'est plus traité comme nouveau"
    await db_session.refresh(ancienne)
    assert ancienne.chemin == nouveau["chemin"] and ancienne.statut == "enriched", "fiche IA gardée : enriched"
    await db_session.refresh(homonyme)
    assert homonyme.statut == "absent"


@pytest.mark.asyncio
async def test_disparu_reprend_l_adresse_d_une_copie_recente_sans_valeur(db_session, monkeypatch):
    monkeypatch.setattr(sync_service, "AsyncSessionLocal", async_sessionmaker(db_session.bind, expire_on_commit=False))
    ancienne = await _fiche(db_session, "[MaTo]/Dossier mariage/A.jpg", "enriched")
    recente = await _fiche(db_session, "[Famille-CLEMENT]/A.jpg", "catalogued")
    protegee_anc = await _fiche(db_session, "[MaTo]/Dossier mariage/B.jpg", "catalogued", taille=7)
    protegee = await _fiche(db_session, "[Famille-CLEMENT]/B.jpg", "enriched", taille=7)
    await db_session.commit()
    absents = [{"id": d.id, "chemin": d.chemin, "taille": d.taille_octets, "statut": d.statut}
               for d in (ancienne, protegee_anc)]
    ecarts = {"nouveaux": [], "absents": list(absents)}
    assert await _rattacher_differes(ecarts, R, R + "[MaTo]/") == 1
    assert [a["chemin"] for a in ecarts["absents"]] == [protegee_anc.chemin], \
        "la copie récente plus avancée est gardée : l'ancienne passera absente comme avant"
    await db_session.refresh(ancienne)
    assert ancienne.chemin == R + "[Famille-CLEMENT]/A.jpg" and ancienne.statut == "enriched"
    restants = set((await db_session.execute(select(Document.id))).scalars().all())
    assert recente.id not in restants, "la récente, sans valeur propre, est retirée"
    assert protegee.id in restants


# ─── Étape 6 : un bloc par partage dans Paramètres › Sources ─────────────────────────────────────────────

from services.sources_partages import (  # noqa: E402
    ReglageRefuse, assembler, regler_partage, resume_recap, tableau_partages,
)


def test_compte_rendu_additionne_les_perimetres():
    r = resume_recap({"/a": {"nouveaux": 2, "echecs": 1, "date": "2026-12-04T10:00"},
                      "/b": {"nouveaux": 1, "absents": 3, "date": "2026-12-04T11:00"}})
    assert (r["nouveaux"], r["absents"], r["echecs"], r["date"], r["perimetres"]) == (3, 3, 1, "2026-12-04T11:00", 2)
    assert resume_recap(None) is None


def test_un_partage_par_nom_sans_la_casse_suivis_d_abord():
    out = assembler(
        [{"partage": "homes", "suivi": True}, {"partage": "home", "suivi": False}],
        ["homes", "music", "docker", "HOME"],
        {"homes": {"fiches": 10}, "Music": {"fiches": 50}, "Scans_Epson": {"fiches": 4}},
        {"music": "Docs-application"}, {"homes": 2})
    assert [p["partage"] for p in out] == ["homes", "Music", "Scans_Epson", "docker", "home"]
    par = {p["partage"]: p for p in out}
    assert par["homes"]["en_cours"] == 2 and par["homes"]["sur_nas"] is True
    assert par["Music"]["suivi_par"] == "Docs-application" and par["Music"]["suivi"] is False
    assert par["Scans_Epson"]["sur_nas"] is False, "indexé mais disparu du NAS"
    assert par["docker"]["fiches"] == 0
    assert assembler([], None, {"x": {"fiches": 1}}, {}, {})[0]["sur_nas"] is None, "NAS injoignable : inconnu"


@pytest.mark.asyncio
async def test_tableau_et_reglages_d_une_source(db_session, monkeypatch):
    from services import smb_service
    tom = await _source(db_session, "Tom", age=20)
    autre = await _source(db_session, "svc-ged", age=1)
    db_session.add_all([SourcePartage(source_id=tom.id, partage="homes", suivi=True),
                        SourcePartage(source_id=autre.id, partage="Formation", suivi=True)])
    for i, ch in enumerate(["homes/Tom/a.pdf", "homes/MLB/b.pdf", "music/x.mp3"]):
        db_session.add(Document(chemin=f"smb://192.168.42.200/{ch}", nom="f", extension="pdf",
                                hash_sha256=str(i) * 64, taille_octets=100, statut="absent" if i == 2 else "enriched"))
    await db_session.flush()

    async def partages(*a, **k):
        return ["homes", "music", "Formation", "docker"]
    monkeypatch.setattr(smb_service, "list_shares", partages)
    t = await tableau_partages(db_session, tom)
    par = {p["partage"]: p for p in t["partages"]}
    assert t["nas_joignable"] is True
    assert (par["homes"]["fiches"], par["homes"]["volume"], par["homes"]["suivi"]) == (2, 200, True)
    assert (par["music"]["absentes"], par["music"]["suivi"]) == (1, False)
    assert par["Formation"]["suivi_par"] == "svc-ged"

    with pytest.raises(ReglageRefuse, match="déjà suivi par la source « svc-ged »"):
        await regler_partage(db_session, tom, "formation", suivi=True)
    sp = await regler_partage(db_session, tom, "music", suivi=True, intervalle_minutes=1440, intervalle_fourni=True)
    assert (sp.partage, sp.suivi, sp.intervalle_minutes, sp.decouverte) == ("music", True, 1440, True)
    sp = await regler_partage(db_session, tom, "homes", suivi=False)
    assert sp.suivi is False
    assert (await db_session.execute(select(Document).where(Document.chemin.like("%/homes/%")))).scalars().all(), \
        "ne plus suivre ne retire aucune fiche"
    with pytest.raises(ReglageRefuse):
        await regler_partage(db_session, tom, "a/b", suivi=True)


@pytest.mark.asyncio
async def test_nas_injoignable_le_tableau_s_affiche_quand_meme(db_session, monkeypatch):
    from services import smb_service
    tom = await _source(db_session, "Tom")
    db_session.add(Document(chemin="smb://192.168.42.200/photo/a.jpg", nom="a.jpg", extension="jpg", hash_sha256="a" * 64))
    await db_session.flush()

    async def panne(*a, **k):
        raise OSError("down")
    monkeypatch.setattr(smb_service, "list_shares", panne)
    t = await tableau_partages(db_session, tom)
    assert t["nas_joignable"] is False and "injoignable" in t["erreur_nas"]
    assert [(p["partage"], p["fiches"], p["sur_nas"]) for p in t["partages"]] == [("photo", 1, None)]
