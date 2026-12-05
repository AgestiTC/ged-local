"""
Progression du comparatif PAR CRITÈRE (25/11/2026, demande du 01/10/2026) — données 100 % FICTIVES.

Avec une grille, la barre restait à 0 % pendant tout le 1er candidat : l'avancement n'avançait qu'au
changement de candidat. Le job émet maintenant `pas` / `pas_total` et un événement « critère évalué »
(titre + note, jamais le texte de l'avis), et `ctx.report` avance après chaque critère.
"""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from services import compare_service as compare
from services import compare_jobs
from services import grille_analyse as ga
from tests.test_comparatif_rao import _grille_variante


def _ctx(grille: ga.Grille) -> MagicMock:
    ctx = MagicMock()
    ctx.job_id = str(uuid.uuid4())
    ctx.parametres = {
        "groupes": [{"nom": "Candidat fictif A", "document_ids": []},
                    {"nom": "Candidat fictif B", "document_ids": []}],
        "colonnes": [c.titre for c in grille.criteres], "grille": grille.to_dict(),
        "model": "m", "synthese": False, "recommandation": False, "fiches": False,
    }
    ctx.cancelled = False
    ctx.report = AsyncMock()
    return ctx


class TestPctCritere:
    def test_meme_echelle_que_par_candidat(self):
        # 2 candidats → 3 parts (la dernière pour la synthèse)
        assert compare_jobs._pct_critere(1, 2, 0, 4) == 0
        assert compare_jobs._pct_critere(1, 2, 2, 4) == 16      # moitié du 1er candidat
        assert compare_jobs._pct_critere(1, 2, 4, 4) == 33      # = début du 2e
        assert compare_jobs._pct_critere(2, 2, 4, 4) == 66

    def test_sans_critere_ne_divise_pas_par_zero(self):
        assert compare_jobs._pct_critere(1, 2, 0, 0) == 33


class TestEvenementsParCritere:
    @pytest.mark.asyncio
    async def test_chaque_critere_evalue_est_signale_avec_sa_note(self, tmp_path):
        grille = ga.detecter_grille(_grille_variante(tmp_path / "g.xlsx"))
        n = len(grille.criteres)
        assert n >= 2
        persistes: list[dict] = []

        async def persister(_job_id, etat):
            persistes[:] = list(etat["events"])

        # 1er critère du candidat A en échec puis repêché au nouvel essai ; tout le reste réussit.
        reponses = [("avis fictif", 3, True)] * (2 * n)
        reponses = [(ga.AVIS_ECHEC_IA, None, False)] + reponses
        evaluer = AsyncMock(side_effect=reponses)
        ctx = _ctx(grille)
        with patch.object(ga, "evaluer_critere", evaluer), \
             patch.object(ga, "passages_pertinents", AsyncMock(return_value="")), \
             patch.object(ga, "exigences_marche", AsyncMock(return_value=None)), \
             patch.object(compare, "_charger_documents", AsyncMock(return_value=[])), \
             patch.object(compare_jobs, "_persister", persister):
            await compare_jobs.handler_comparatif(ctx)

        faits_a = [e for e in persistes if e.get("critere_fait") and e["groupe"] == "Candidat fictif A"]
        # n critères + le repêchage
        assert len(faits_a) == n + 1
        assert faits_a[0]["ok"] is False and faits_a[0]["note"] is None and faits_a[0]["pas"] == 1
        assert faits_a[-1]["ok"] is True and faits_a[-1]["critere_fait"] == grille.criteres[0].titre
        assert all(e["pas_total"] == n for e in faits_a)
        assert all("avis" not in e for e in faits_a)          # jamais le texte de l'avis dans le flux

        debuts = [e for e in persistes if e.get("message") and "pas" in e and not e.get("critere_fait")]
        assert [e["pas"] for e in debuts[:n]] == list(range(n))

        # ctx.report avance après chaque critère, sans jamais reculer
        valeurs = [c.args[0] for c in ctx.report.await_args_list]
        assert valeurs == sorted(valeurs)
        assert len(set(valeurs)) > 2                          # plus que « 0 % puis 50 % »
