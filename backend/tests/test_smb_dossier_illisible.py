"""
GED — un dossier SMB illisible ne fait plus échouer toute l'indexation (ROADMAP, constaté le 14/11/2026).
=======================================================================================================
Cas réel : `homes/Tom/Rapport-PDF` fermé au compte `svc-rangement` — la première erreur « Unable to open
directory » arrêtait le parcours, et l'indexation entière échouait sans créer une seule fiche. Attendu :
passer le dossier refusé, continuer, le NOMMER en fin de tâche ; une racine refusée reste un échec franc.
Et une synchro ne doit pas croire « absents » les documents d'un dossier qu'elle n'a pas pu lire.
Chemins FICTIFS.
"""
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from smb.smb_structs import OperationFailure

from services import smb_service, sync_service


def _entree(nom, dossier=False, taille=10):
    return SimpleNamespace(filename=nom, isDirectory=dossier, file_size=taille, last_write_time=0)


class _Connexion:
    """Partage fictif : {dossier: [entrées]} ; un dossier dans `refuses` lève comme le NAS."""

    def __init__(self, arbre, refuses=()):
        self.arbre, self.refuses, self.lus = arbre, set(refuses), []

    def listPath(self, partage, chemin):
        self.lus.append(chemin)
        if chemin in self.refuses:
            raise OperationFailure("Unable to open directory", [])
        return [_entree("."), _entree("..")] + self.arbre.get(chemin, [])

    def close(self):
        pass


ARBRE = {
    "/Tom": [_entree("a.pdf"), _entree("Rapport-PDF", dossier=True), _entree("Factures", dossier=True)],
    "/Tom/Rapport-PDF": [_entree("secret.pdf")],
    "/Tom/Factures": [_entree("f1.pdf"), _entree("f2.pdf")],
}


def _parcourir(conn, chemin="/Tom"):
    with patch.object(smb_service, "_connect", return_value=conn):
        return smb_service._walk_files_sync("nas", "homes", chemin, "u", "p", None, ["pdf"])


class TestParcours:
    def test_un_sous_dossier_refuse_est_saute_et_nomme(self):
        conn = _Connexion(ARBRE, refuses={"/Tom/Rapport-PDF"})
        fichiers = _parcourir(conn)
        assert sorted(f["rel"] for f in fichiers) == ["/Tom/Factures/f1.pdf", "/Tom/Factures/f2.pdf", "/Tom/a.pdf"]
        assert fichiers.illisibles == ["/Tom/Rapport-PDF"]
        assert "/Tom/Factures" in conn.lus                     # le parcours a CONTINUÉ après le refus

    def test_sans_refus_rien_ne_change(self):
        fichiers = _parcourir(_Connexion(ARBRE))
        assert len(fichiers) == 4 and fichiers.illisibles == []
        assert isinstance(fichiers, list)                      # les appelants lisent toujours une liste

    def test_la_racine_refusee_reste_un_echec_franc(self):
        with pytest.raises(OperationFailure):
            _parcourir(_Connexion(ARBRE, refuses={"/Tom"}))


# ─── Synchro : un dossier non lu n'est pas « disparu » ──────────────────────────────────────────

def _index(chemin):
    return {"id": chemin, "chemin": chemin, "taille": 10, "mtime": None, "import": None, "statut": "enriched"}


@pytest.mark.asyncio
async def test_la_synchro_ne_marque_pas_absents_les_documents_d_un_dossier_non_lu():
    base = "smb://nas/homes"
    distants = smb_service.FichiersSMB([{"rel": "/Tom/a.pdf", "taille": 10, "mtime": None}],
                                       illisibles=["/Tom/Rapport-PDF"])
    indexes = {c: _index(c) for c in (f"{base}/Tom/a.pdf", f"{base}/Tom/Rapport-PDF/secret.pdf",
                                      f"{base}/Tom/vraiment-supprime.pdf")}
    src = SimpleNamespace(type="smb", hote="nas", identifiant="u", domaine=None, libelle="NAS fictif")
    marquer = AsyncMock(side_effect=lambda absents: len(absents))
    with patch.object(smb_service, "walk_files", AsyncMock(return_value=distants)), \
         patch.object(sync_service, "_lister_index", AsyncMock(return_value=indexes)), \
         patch.object(sync_service, "_appliquer_deplacements", AsyncMock(return_value=0)),          patch.object(sync_service, "_rattacher_differes", AsyncMock(return_value=0)), \
         patch.object(sync_service, "_marquer_absents", marquer), \
         patch.object(sync_service, "_reactiver", AsyncMock(return_value=0)):
        r = await sync_service.synchroniser(src, "homes", "/Tom", "p")
    absents = [a["chemin"] for a in marquer.await_args.args[0]]
    assert absents == [f"{base}/Tom/vraiment-supprime.pdf"]    # le dossier non lu n'y est pas
    assert r["nb_dossiers_illisibles"] == 1 and r["dossiers_illisibles"] == [f"{base}/Tom/Rapport-PDF"]


@pytest.mark.asyncio
async def test_sans_dossier_non_lu_le_recapitulatif_ne_change_pas():
    src = SimpleNamespace(type="smb", hote="nas", identifiant="u", domaine=None, libelle="NAS fictif")
    distants = smb_service.FichiersSMB([{"rel": "/Tom/a.pdf", "taille": 10, "mtime": None}])
    with patch.object(smb_service, "walk_files", AsyncMock(return_value=distants)), \
         patch.object(sync_service, "_lister_index", AsyncMock(return_value={})), \
         patch.object(sync_service, "_appliquer_deplacements", AsyncMock(return_value=0)),          patch.object(sync_service, "_rattacher_differes", AsyncMock(return_value=0)), \
         patch.object(sync_service, "_marquer_absents", AsyncMock(return_value=0)), \
         patch.object(sync_service, "_reactiver", AsyncMock(return_value=0)), \
         patch.object(sync_service, "_traiter_fichier", AsyncMock(return_value=False)), \
         patch.object(sync_service, "_profil_partage", AsyncMock(return_value="complet")), \
         patch("services.extraction_factory.creer_service_extraction", return_value=object()):
        r = await sync_service.synchroniser(src, "homes", "/Tom", "p")
    assert "dossiers_illisibles" not in r and r["traites"] == 1
