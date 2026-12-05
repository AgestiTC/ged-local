"""
Indexation SMB au fil du parcours (ROADMAP « énumération SMB monolithique », 25/11/2026).
=========================================================================================
Avant : `_index_smb` attendait la liste COMPLÈTE du partage avant de créer la première fiche —
plusieurs minutes « Énumération des fichiers… » sur un gros `home`, sans rien voir arriver.
Attendu : chaque fichier est traité dès que le parcours le voit ; le total n'est posé qu'à la fin
du parcours ; une racine refusée échoue toujours ; sortir tôt arrête le parcours. Chemins FICTIFS.
"""
import asyncio
import threading
from unittest.mock import patch

import pytest
from smb.smb_structs import OperationFailure

from services import extraction_factory, smb_service
from services import indexation_sources as sources_mod


def _parcours_pilote(fichiers, attendre_apres_premier: threading.Event | None = None,
                     illisibles=(), erreur: Exception | None = None):
    """Remplace `_walk_files_sync` : livre `fichiers` un à un ; après le premier, attend que le
    test ait vu ce fichier (preuve que la livraison n'attend pas la fin du parcours)."""
    vus = []

    def faux(hote, partage, chemin, identifiant, secret, domaine, extensions,
             cancel_event=None, on_fichier=None):
        for i, rel in enumerate(fichiers):
            if cancel_event is not None and cancel_event.is_set():
                raise smb_service.WalkAnnule()
            entree = {"rel": rel, "taille": 10, "mtime": None}
            vus.append(entree)
            on_fichier(entree)
            if i == 0 and attendre_apres_premier is not None:
                assert attendre_apres_premier.wait(5), "le premier fichier n'a pas été livré à temps"
        if erreur is not None:
            raise erreur
        return smb_service.FichiersSMB(vus, illisibles)

    return faux


def _flux(**kw):
    return smb_service.FluxFichiersSMB("nas", "homes", "/Tom", "u", "p", None, {"pdf"}, **kw)


class TestFlux:
    @pytest.mark.asyncio
    async def test_le_premier_fichier_arrive_avant_la_fin_du_parcours(self):
        vu = threading.Event()
        flux = _flux()
        recus, fini_au_premier = [], None
        with patch.object(smb_service, "_walk_files_sync",
                          _parcours_pilote(["/Tom/a.pdf", "/Tom/b.pdf"], attendre_apres_premier=vu)):
            async for e in flux:
                recus.append(e["rel"])
                if len(recus) == 1:
                    fini_au_premier = flux.parcours_fini
                    vu.set()          # le parcours ne reprend QU'APRÈS : il n'était donc pas fini
        assert recus == ["/Tom/a.pdf", "/Tom/b.pdf"]
        assert fini_au_premier is False
        assert flux.parcours_fini and flux.trouves == 2

    @pytest.mark.asyncio
    async def test_les_dossiers_illisibles_sont_connus_a_la_fin(self):
        flux = _flux()
        with patch.object(smb_service, "_walk_files_sync",
                          _parcours_pilote(["/Tom/a.pdf"], illisibles=["/Tom/Rapport-PDF"])):
            assert [e["rel"] async for e in flux] == ["/Tom/a.pdf"]
        assert flux.illisibles == ["/Tom/Rapport-PDF"]

    @pytest.mark.asyncio
    async def test_une_racine_refusee_remonte_au_consommateur(self):
        with patch.object(smb_service, "_walk_files_sync",
                          _parcours_pilote([], erreur=OperationFailure("Unable to open directory", []))):
            with pytest.raises(OperationFailure):
                async for _ in _flux():
                    pass

    @pytest.mark.asyncio
    async def test_sortir_tot_arrete_le_parcours(self):
        vu = threading.Event()
        flux = _flux()
        with patch.object(smb_service, "_walk_files_sync",
                          _parcours_pilote(["/Tom/a.pdf", "/Tom/b.pdf", "/Tom/c.pdf"],
                                           attendre_apres_premier=vu)):
            gen = flux.__aiter__()
            await gen.__anext__()
            await gen.aclose()          # = boucle quittée (annulation, exception)
            assert flux.cancel_event.is_set()
            vu.set()
            await asyncio.wait_for(flux._fil, 5)   # le thread s'arrête sur WalkAnnule, sans pendre
        assert flux.trouves < 3


class _FauxService:
    def __init__(self, au_catalogue):
        self.au_catalogue = au_catalogue
        self.catalogues = []

    async def catalogue_media(self, chemin, nom, taille, source, date_modification, db):
        self.catalogues.append(chemin)
        self.au_catalogue()


class _FausseSession:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def commit(self):
        pass


class TestIndexation:
    @pytest.mark.asyncio
    async def test_une_fiche_est_creee_pendant_que_le_parcours_tourne(self):
        cle = "job-flux"
        vu = threading.Event()
        etats = []

        def au_catalogue():
            etats.append(dict(sources_mod._progression[cle]))
            vu.set()

        service = _FauxService(au_catalogue)
        sources_mod._prog_demarrer(cle)
        try:
            with patch.object(smb_service, "_walk_files_sync",
                              _parcours_pilote(["/Tom/a.mkv", "/Tom/b.mkv"], attendre_apres_premier=vu,
                                               illisibles=["/Tom/Prive"])), \
                 patch.object(extraction_factory, "creer_service_extraction", return_value=service), \
                 patch.object(sources_mod, "AsyncSessionLocal", _FausseSession), \
                 patch("services.folder_watcher.media_a_cataloguer", return_value=True):
                await sources_mod.index_smb("nas", "homes", "/Tom", "u", "p", None, cle_progression=cle)
            fin = sources_mod._progression[cle]
        finally:
            sources_mod._progression.pop(cle, None)

        assert service.catalogues == ["smb://nas/homes/Tom/a.mkv", "smb://nas/homes/Tom/b.mkv"]
        # Première fiche : parcours en cours, total inconnu, déjà un fichier trouvé.
        assert etats[0]["phase"] == "enumeration" and etats[0]["trouves"] == 1
        # Fin : total posé, tout compté, dossier illisible remonté au job.
        assert (fin["phase"], fin["total"], fin["fait"]) == ("termine", 2, 2)
        assert fin["illisibles"] == ["/Tom/Prive"]

    @pytest.mark.asyncio
    async def test_un_partage_vide_pose_un_total_nul(self):
        cle = "job-vide"
        sources_mod._prog_demarrer(cle)
        try:
            with patch.object(smb_service, "_walk_files_sync", _parcours_pilote([])), \
                 patch.object(extraction_factory, "creer_service_extraction", return_value=_FauxService(lambda: None)):
                await sources_mod.index_smb("nas", "homes", "/Tom", "u", "p", None, cle_progression=cle)
            fin = sources_mod._progression[cle]
        finally:
            sources_mod._progression.pop(cle, None)
        assert (fin["phase"], fin["total"], fin["fait"]) == ("termine", 0, 0)
