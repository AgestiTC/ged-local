"""Plan cohérence-structure, étape 11 — la logique métier ne dépend plus des routeurs.

Règles (vérifiées par AST, sans rien importer) :
- services/, utils/, models/, connectors/ et worker.py n'importent jamais `routers` ;
- un routeur n'importe pas un autre routeur (la logique partagée vit dans un service).

Les EXCEPTIONS_* listent les paires (fichier, module) tolérées : vides depuis le lot F. Le cliquet
`test_exceptions_a_jour` échoue dès qu'une exception n'est plus utile.
"""
import ast
import subprocess
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent

DOSSIERS_METIER = ("services", "utils", "models", "connectors", "migrations")

# (fichier relatif, module routeur importé) tolérés : VIDES depuis le lot F. Ne rien ajouter ici —
# extraire la logique partagée dans un service.
EXCEPTIONS_SERVICES: frozenset = frozenset()
EXCEPTIONS_ROUTEURS: frozenset = frozenset()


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
    assert not EXCEPTIONS_SERVICES and not EXCEPTIONS_ROUTEURS
    assert not _paires_services() and not _paires_routeurs()


# Fichiers de services autorisés à nommer HTTPException : VIDE. Un service lève une `ErreurMetier`
# (services/erreurs_metier.py), traduite en réponse HTTP par UN gestionnaire de main.py.
EXCEPTIONS_HTTPEXCEPTION: frozenset = frozenset()


def _fichiers_services() -> list[Path]:
    return sorted(f for f in (RACINE / "services").rglob("*.py"))


def _nomme_httpexception(arbre: ast.AST) -> bool:
    for n in ast.walk(arbre):
        if isinstance(n, ast.Name) and n.id == "HTTPException":
            return True
        if isinstance(n, ast.Attribute) and n.attr == "HTTPException":
            return True
        if isinstance(n, (ast.ImportFrom, ast.Import)) and any(
                a.name.split(".")[-1] == "HTTPException" for a in n.names):
            return True
    return False


def test_aucun_httpexception_dans_les_services():
    en_trop = sorted(_rel(f) for f in _fichiers_services()
                     if _nomme_httpexception(ast.parse(f.read_text(encoding="utf-8")))
                     and _rel(f) not in EXCEPTIONS_HTTPEXCEPTION)
    assert not en_trop, f"HTTPException dans la logique métier (lever une ErreurMetier) : {en_trop}"


def test_exceptions_httpexception_vides():
    assert not EXCEPTIONS_HTTPEXCEPTION


MODULES_SANS_ROUTEURS = [
    "services.erreurs_metier", "services.documents_purge", "services.sources_perimetre", "services.auth_flux",
    "services.dossiers_serialisation", "services.indexation_sources", "services.modeles_externes", "services.jetons_api",
    "services.search_service", "services.doc_applications", "services.extraction_factory",
    "services.session_auth", "services.acces",
    "services.compare_service", "services.generation_contexte", "services.documents_maintenance",
    "services.jalons_planning", "services.agenda.vevent", "services.dossiers_thematiques",
    "services.mail.vues", "services.mail.proprietaire", "services.mail.originaux",
    "services.emploi_domicile.contrat_calcul", "services.job_worker", "services.job_handlers",
    "services.compare_jobs", "services.rapport_jobs", "migrations", "migrations.permanentes",
    "services.reglages_systeme", "services.scheduler", "services.job_politique", "services.purges",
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
    "services/compare_jobs.py", "services/rapport_jobs.py", "utils/reponses_http.py",
    "routers/search.py", "routers/compare.py", "routers/generate.py", "routers/upload.py",
    "routers/sources.py", "routers/documents.py", "routers/dossiers.py", "routers/mail.py",
    "routers/mail_reponse.py", "routers/mail_depuis.py", "routers/auth.py", "routers/dav.py",
    "routers/doc_applications.py", "routers/export.py", "routers/emploi_domicile_contrats.py",
    "database.py", "migrations/__init__.py", "migrations/_contexte.py", "migrations/permanentes.py",
    "migrations/0011_metadonnees_ia_tsv.py", "migrations/0008_colonnes_garanties.py",
    "services/reglages_systeme.py", "routers/system.py", "routers/system_ia.py", "routers/system_modeles.py",
    "routers/system_services.py", "routers/system_internet.py", "routers/system_logs.py",
    "services/scheduler/__init__.py", "services/scheduler/sauvegarde.py", "services/scheduler/synchro.py",
    "services/scheduler/prewarm.py", "services/scheduler/notifications.py", "services/scheduler/echeances.py",
    "services/scheduler/matryoshka.py", "services/scheduler/requetes.py", "services/scheduler/inventaire.py",
    "services/scheduler/docs_cockpit.py", "services/scheduler/rattrapage.py", "services/job_worker.py",
    "services/job_politique.py", "services/purges.py",
    "routers/documents_explorateur.py", "routers/documents_maintenance.py", "routers/dossiers_veille.py",
    "routers/dossiers_planning.py", "services/extraction.py", "services/diagnostic_ia.py",
    "services/emploi_domicile/contrat.py",
]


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
