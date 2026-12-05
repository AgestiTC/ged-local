"""Plan cohérence-structure, étape 11 — la logique métier ne dépend plus des routeurs.

Règles (vérifiées par AST, sans rien importer) :
- services/, utils/, models/, connectors/ et worker.py n'importent jamais `routers` ;
- un routeur n'importe pas un autre routeur (la logique partagée vit dans un service).

Les EXCEPTIONS_* listent les paires (fichier, module) encore tolérées : elles ne font que
diminuer. Le cliquet `test_exceptions_a_jour` échoue dès qu'une exception n'est plus utile.
"""
import ast
import subprocess
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent

DOSSIERS_METIER = ("services", "utils", "models", "connectors")

# (fichier relatif, module routeur importé) encore tolérés — à vider d'ici le lot F.
EXCEPTIONS_SERVICES: frozenset = frozenset({
    ('services/connector_jobs.py', 'routers.upload'),
    ('services/job_handlers.py', 'routers.sources'),
    ('services/job_handlers.py', 'routers.upload'),
    ('services/job_worker.py', 'routers.sources'),
    ('services/sync_service.py', 'routers.sources'),
    ('services/wiki_jobs.py', 'routers.upload'),
    ('services/acces.py', 'routers.auth'),
    ('services/agenda/jalons.py', 'routers.dossiers'),
    ('services/alertes_jalons.py', 'routers.dossiers'),
    ('services/apprentissage_rag.py', 'routers.search'),
    ('services/briefing.py', 'routers.mail'),
    ('services/compare_jobs.py', 'routers.compare'),
    ('services/dossiers_ged.py', 'routers.documents'),
    ('services/grille_analyse.py', 'routers.search'),
    ('services/passages.py', 'routers.search'),
    ('services/qa_service.py', 'routers.doc_applications'),
    ('services/qa_service.py', 'routers.search'),
    ('services/rapport_jobs.py', 'routers.generate'),
    ('services/rattrapage_nuit.py', 'routers.documents'),
    ('services/regroupement_jobs.py', 'routers.generate'),
    ('services/reponses_validees.py', 'routers.search'),
})
EXCEPTIONS_ROUTEURS: frozenset = frozenset({
    ('routers/extract.py', 'routers.upload'),
    ('routers/agenda.py', 'routers.dav'),
    ('routers/assistant.py', 'routers.search'),
    ('routers/briefing.py', 'routers.dav'),
    ('routers/compare.py', 'routers.export'),
    ('routers/conges.py', 'routers.dossiers'),
    ('routers/contacts.py', 'routers.dav'),
    ('routers/contacts.py', 'routers.mail'),
    ('routers/emploi_domicile_contrats.py', 'routers.dossiers'),
    ('routers/emploi_domicile_journal.py', 'routers.emploi_domicile_contrats'),
    ('routers/emploi_domicile_visites.py', 'routers.dossiers'),
    ('routers/generate.py', 'routers.search'),
    ('routers/inventaire.py', 'routers.auth'),
    ('routers/mail_depuis.py', 'routers.mail'),
    ('routers/mail_depuis.py', 'routers.mail_reponse'),
    ('routers/mail_modeles.py', 'routers.mail'),
    ('routers/mail_pieces.py', 'routers.mail'),
    ('routers/mail_reponse.py', 'routers.mail'),
    ('routers/notifications.py', 'routers.mail'),
    ('routers/rappels.py', 'routers.dav'),
    ('routers/search.py', 'routers.doc_applications'),
    ('routers/taches.py', 'routers.dav'),
    ('routers/templates.py', 'routers.export'),
})


def _fichiers_metier() -> list[Path]:
    fichiers: list[Path] = []
    for d in DOSSIERS_METIER:
        fichiers += sorted((RACINE / d).rglob("*.py"))
    fichiers.append(RACINE / "worker.py")
    return [f for f in fichiers if f.exists()]


def _rel(f: Path) -> str:
    return f.relative_to(RACINE).as_posix()


def _imports_routers(arbre: ast.AST) -> set[str]:
    """Modules `routers[.x]` importés (y compris import_module / __import__)."""
    trouves: set[str] = set()
    for n in ast.walk(arbre):
        if isinstance(n, ast.Import):
            for a in n.names:
                if a.name == "routers" or a.name.startswith("routers."):
                    trouves.add(a.name)
        elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
            if n.module == "routers":
                for a in n.names:
                    trouves.add(f"routers.{a.name}")
            elif n.module.startswith("routers."):
                trouves.add(n.module)
        elif isinstance(n, ast.Call):
            f = n.func
            nom = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
            if nom in ("import_module", "__import__") and n.args:
                a0 = n.args[0]
                if (isinstance(a0, ast.Constant) and isinstance(a0.value, str)
                        and (a0.value == "routers" or a0.value.startswith("routers."))):
                    trouves.add(a0.value)
    return trouves


def _paires_services() -> set[tuple[str, str]]:
    paires = set()
    for f in _fichiers_metier():
        for m in _imports_routers(ast.parse(f.read_text(encoding="utf-8"))):
            paires.add((_rel(f), m))
    return paires


def _paires_routeurs() -> set[tuple[str, str]]:
    paires = set()
    for f in sorted((RACINE / "routers").glob("*.py")):
        if f.name == "__init__.py":
            continue
        arbre = ast.parse(f.read_text(encoding="utf-8"))
        for m in _imports_routers(arbre):
            paires.add((_rel(f), m))
        for n in ast.walk(arbre):
            if isinstance(n, ast.ImportFrom) and n.level > 0:
                paires.add((_rel(f), "." * n.level + (n.module or "")))
    return paires


def test_services_n_importent_pas_les_routeurs():
    en_trop = _paires_services() - EXCEPTIONS_SERVICES
    assert not en_trop, f"imports de routers depuis la logique métier : {sorted(en_trop)}"


def test_routeurs_n_importent_pas_d_autre_routeur():
    en_trop = _paires_routeurs() - EXCEPTIONS_ROUTEURS
    assert not en_trop, f"routeur importé depuis un routeur : {sorted(en_trop)}"


def test_exceptions_a_jour():
    inutiles = (EXCEPTIONS_SERVICES - _paires_services()) | (EXCEPTIONS_ROUTEURS - _paires_routeurs())
    assert not inutiles, f"exceptions devenues inutiles, à retirer : {sorted(inutiles)}"


def test_exceptions_vides():
    if EXCEPTIONS_SERVICES or EXCEPTIONS_ROUTEURS:
        pytest.skip("migration en cours : actif au lot F")
    assert not _paires_services() and not _paires_routeurs()


MODULES_SANS_ROUTEURS = [
    "services.search_service", "services.doc_applications", "services.extraction_factory",
    "services.indexation_sources", "services.session_auth", "services.acces",
    "services.compare_service", "services.generation_contexte", "services.documents_maintenance",
    "services.jalons_planning", "services.agenda.vevent", "services.dossiers_thematiques",
    "services.mail.vues", "services.mail.proprietaire", "services.mail.originaux",
    "services.emploi_domicile.contrat_calcul", "services.job_worker", "services.job_handlers",
    "services.compare_jobs", "services.rapport_jobs",
]


def test_graphe_d_import_sans_routers():
    """Importer la logique métier dans un processus neuf ne charge aucun routeur."""
    code = (
        "import importlib, sys\n"
        f"for m in {MODULES_SANS_ROUTEURS!r}:\n"
        "    try:\n"
        "        importlib.import_module(m)\n"
        "    except ModuleNotFoundError as e:\n"
        "        if e.name != m: raise\n"
        "bad = sorted(k for k in sys.modules if k == 'routers' or k.startswith('routers.'))\n"
        "print('ROUTERS:' + ','.join(bad))\n"
    )
    r = subprocess.run([sys.executable, "-c", code], cwd=RACINE, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-2000:]
    ligne = [l for l in r.stdout.splitlines() if l.startswith("ROUTERS:")][-1]
    assert ligne == "ROUTERS:", ligne


FICHIERS_TOUCHES = [
    "services/search_service.py", "services/doc_applications.py", "services/extraction_factory.py",
    "services/indexation_sources.py", "services/session_auth.py", "services/acces.py",
    "services/compare_service.py", "services/generation_contexte.py",
    "services/documents_maintenance.py", "services/jalons_planning.py", "services/agenda/vevent.py",
    "services/dossiers_thematiques.py", "services/mail/vues.py", "services/mail/proprietaire.py",
    "services/mail/originaux.py", "services/emploi_domicile/contrat_calcul.py",
    "services/rapport_jobs.py", "utils/reponses_http.py",  # + compare_jobs.py au lot D (découpe)
    "routers/search.py", "routers/compare.py", "routers/generate.py", "routers/upload.py",
    "routers/sources.py", "routers/documents.py", "routers/dossiers.py", "routers/mail.py",
    "routers/mail_reponse.py", "routers/mail_depuis.py", "routers/auth.py", "routers/dav.py",
    "routers/doc_applications.py", "routers/export.py", "routers/emploi_domicile_contrats.py",
]
# Exclusions assumées (étape 14) : job_worker.py, job_handlers.py, sync_service.py, extraction.py.


def _longueur(n: ast.AST) -> int:
    return (n.end_lineno or n.lineno) - n.lineno + 1


@pytest.mark.parametrize("fichier", FICHIERS_TOUCHES)
def test_aucune_fonction_de_plus_de_150_lignes(fichier):
    chemin = RACINE / fichier
    if not chemin.exists():
        pytest.skip("module pas encore créé")
    arbre = ast.parse(chemin.read_text(encoding="utf-8"))
    longues = [(n.name, _longueur(n)) for n in ast.walk(arbre)
               if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and _longueur(n) > 150]
    assert not longues, f"fonctions de plus de 150 lignes : {longues}"
