"""
Catalogue des modules — plan docs/plan-menus-par-personne.md, étape 1 (25/12/2026).

Critères d'acceptation :
  - chaque route ouverte au rôle « utilisateur » relève d'UNE seule case : un module, le FOYER ou les COMMUNES
    (une route nouvelle que personne n'a rangée fait échouer ce test) ;
  - aucun motif mort (une faute de frappe laisserait une route hors de son module) ;
  - la liste des fermetures du rôle enfant, désormais déduite du catalogue, est EXACTEMENT celle d'avant ;
  - les modules sont les entrées du menu ouvertes aux non-administrateurs (menuDefinition.ts).
Pur : ni base, ni application, ni réseau.
"""
import re
from pathlib import Path

import pytest

from services import acces, modules_acces as ma

ROUTES_UTILISATEUR = Path(__file__).parent / "data" / "routes_utilisateur.txt"
MENU_TS = Path(__file__).resolve().parents[2] / "frontend" / "src" / "components" / "layout" / "menuDefinition.ts"

#: Fermetures du rôle enfant AVANT l'étape 1 (services/acces.py, v1.404.0) : la déduction doit les redonner.
FERME_AUX_ENFANTS_V1_404 = {
    "/api/fiscalite/*", "/api/emploi-domicile/*", "/api/maison/*", "/api/conges/*", "/api/mail/*",
    "/api/agenda/*", "/api/contacts", "/api/contacts/*", "/api/taches", "/api/taches/*", "/api/rappels/*",
    "/api/dav/*", "/api/dossiers", "/api/dossiers/*",
    "/api/assistant/briefing", "/api/assistant/briefing/*",
    "/api/corbeille", "/api/corbeille/*",
}


def _chemins_utilisateur() -> list[str]:
    lignes = ROUTES_UTILISATEUR.read_text(encoding="utf-8").split("\n")
    return sorted({l.split(" ", 1)[1] for l in lignes if l.strip()})


def _cases(chemin: str) -> list[str]:
    cases = ma.modules_de(chemin)
    if any(ma.correspond(p, chemin) for p in ma.FOYER):
        cases.append("FOYER")
    if any(ma.correspond(p, chemin) for p in ma.COMMUNES):
        cases.append("COMMUNES")
    return cases


class TestRangement:
    def test_chaque_route_utilisateur_dans_une_seule_case(self):
        chemins = _chemins_utilisateur()
        assert len(chemins) > 200
        mal_rangees = {c: _cases(c) for c in chemins if len(_cases(c)) != 1}
        assert mal_rangees == {}, (
            "Route « utilisateur » hors catalogue ou dans plusieurs cases : la ranger dans un module, le FOYER "
            f"ou les COMMUNES de services/modules_acces.py.\n{mal_rangees}")

    def test_aucun_motif_mort(self):
        chemins = _chemins_utilisateur()
        motifs = [p for m in ma.MODULES for p in m.prefixes] + list(ma.FOYER) + list(ma.COMMUNES)
        morts = [p for p in motifs if not any(ma.correspond(p, c) for c in chemins)]
        assert morts == []

    def test_chaque_module_a_au_moins_une_route(self):
        chemins = _chemins_utilisateur()
        vides = [m.id for m in ma.MODULES if not any(ma.modules_de(c) == [m.id] for c in chemins)]
        assert vides == []


class TestRoleEnfantInchange:
    def test_fermetures_identiques_a_avant(self):
        assert set(acces.FERME_AUX_ENFANTS) == FERME_AUX_ENFANTS_V1_404
        assert len(acces.FERME_AUX_ENFANTS) == len(FERME_AUX_ENFANTS_V1_404)    # pas de doublon

    @pytest.mark.parametrize("chemin, ferme", [
        ("/api/mail/boites", True), ("/api/dossiers", True), ("/api/assistant/briefing", True),
        ("/api/maison/lecture", True), ("/api/assistant/question", False), ("/api/documents", False),
        ("/api/scan/inbox", False), ("/api/wiki/books", False),
    ])
    def test_exemples(self, chemin, ferme):
        assert acces.ferme_aux_enfants(chemin) is ferme


class TestCatalogue:
    def test_identifiants_uniques(self):
        ids = [m.id for m in ma.MODULES]
        assert len(ids) == len(set(ids)) == len(ma.MODULES_PAR_ID)

    def test_correspondance(self):
        assert ma.correspond("/api/taches/*", "/api/taches")
        assert ma.correspond("/api/taches/*", "/api/taches/listes")
        assert not ma.correspond("/api/taches/*", "/api/tachesbis")
        assert not ma.correspond("/api/contacts", "/api/contacts/1")

    @pytest.mark.skipif(not MENU_TS.exists(), reason="frontend absent (image du backend seule)")
    def test_modules_egaux_aux_entrees_non_admin_du_menu(self):
        texte = MENU_TS.read_text(encoding="utf-8")
        entrees = re.findall(r"\{ id: '([\w-]+)', to: '[^']*',([^\n]*)", texte)
        assert len(entrees) > 15
        ouvertes = {i for i, reste in entrees if "admin: true" not in reste}
        assert ouvertes == set(ma.MODULES_PAR_ID)
