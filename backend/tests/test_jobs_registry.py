"""Plan cohérence-structure, étape 12 — UNE seule liste des modules de handlers (API et worker)."""
import ast
import re
from pathlib import Path

from services import job_worker, jobs_registry

RACINE = Path(__file__).resolve().parent.parent
MOTIF = re.compile(r"@(job_worker\.)?register\(|\bregister\(\s*[\"'][a-z_]+[\"']\s*\)\(")

# Types qui manquaient à la liste de main.py (API en mono-conteneur) avant l'étape 12.
MANQUANTS = ("rattrapage_nuit", "mail_releve", "mail_indesirables", "mail_tri", "mail_pj",
             "contacts_synchro", "agenda_synchro", "taches_synchro", "briefing")


def _importes(chemin: Path) -> set[str]:
    arbre = ast.parse(chemin.read_text(encoding="utf-8"))
    noms: set[str] = set()
    for n in ast.walk(arbre):
        if isinstance(n, ast.ImportFrom) and n.module:
            noms.add(n.module)
            noms.update(f"{n.module}.{a.name}" for a in n.names)
    return noms


def test_main_et_worker_n_importent_plus_les_handlers_a_la_main():
    for fichier in ("main.py", "worker.py"):
        importes = _importes(RACINE / fichier)
        for module in jobs_registry.MODULES_HANDLERS:
            assert module not in importes, f"{fichier} importe encore {module}"
        assert "services.job_handlers" not in importes


def test_tout_module_qui_enregistre_un_handler_est_dans_le_registre():
    declares = set(jobs_registry.MODULES_HANDLERS)
    oublies = []
    for chemin in (RACINE / "services").rglob("*.py"):
        if chemin.name == "job_worker.py" or "__pycache__" in chemin.parts:
            continue
        if MOTIF.search(chemin.read_text(encoding="utf-8")):
            module = ".".join(chemin.relative_to(RACINE).with_suffix("").parts)
            if module not in declares:
                oublies.append(module)
    assert not oublies, f"modules avec @register absents de MODULES_HANDLERS : {oublies}"


def test_le_registre_ne_contient_pas_de_doublon():
    assert len(set(jobs_registry.MODULES_HANDLERS)) == len(jobs_registry.MODULES_HANDLERS) == 33


def test_charger_handlers_enregistre_tous_les_types():
    types = jobs_registry.charger_handlers()
    assert types == sorted(job_worker._HANDLERS)
    for t in ("extraction", *MANQUANTS):
        assert t in job_worker._HANDLERS, t


# Liste figée AVANT le découpage de job_handlers (étape 14 bis) : le découpage ne doit perdre aucun type.
TYPES_ATTENDUS = [
    'agenda_synchro', 'analyse_regroupement', 'analyze', 'briefing', 'comparatif', 'comparatif_reparer',
    'contacts_synchro', 'demo', 'docs_cockpit', 'dossier_episodes', 'dossier_episodes_indexer', 'dossier_indexer', 'enrich', 'extraction', 'fill_template', 'ia_contenu',
    'ia_embed', 'ia_enrich', 'idees_evolution', 'index_connector', 'index_wiki', 'indexation',
    'inventaire_copies', 'inventaire_envoi', 'inventaire_import', 'inventaire_nuit', 'inventaire_scan',
    'mail_archiver', 'mail_indesirables', 'mail_pj', 'mail_pj_direct', 'mail_pj_ranger', 'mail_releve', 'mail_suite_brouillon', 'mail_suite_objet', 'mail_traitement', 'mail_tri',
    'musique', 'partages_proposer', 'partages_regles', 'photos_entetes', 'plan_livres', 'plan_livres_ia', 'plan_livres_numeros',
    'plan_musique', 'plan_musique_ia', 'plan_musique_titres', 'plan_noms_documents', 'plan_noms_parlants', 'plan_propositions', 'plan_regles', 'plan_sagas',
    'plan_sagas_ia', 'plan_titres_episodes', 'plaud_synchro', 'plaud_synthese', 'plaud_transcription',
    'presentation', 'rangement_annuler', 'rangement_appliquer', 'rangement_retirer_vides', 'rapport',
    'rattrapage_nuit', 'remarkable_correction', 'remarkable_envoi', 'remarkable_lecture_directe', 'remarkable_relecture', 'remarkable_synchro', 'remarkable_transcription',
    'reprise_texte', 'scan_capture', 'scan_finaliser', 'scan_proposition',
    'scan_proposition_direct', 'scan_ranger', 'sync_source', 'taches_synchro', 'theme_saison', 'video',
]


def test_un_type_de_job_tient_dans_sa_colonne():
    """`jobs.type` = 30 caractères : SQLite l'ignore, PostgreSQL refuse la tâche."""
    from models.job import Job
    from services import job_worker
    from services.jobs_registry import charger_handlers
    charger_handlers()
    assert [t for t in job_worker._HANDLERS if len(t) > Job.__table__.c.type.type.length] == []


def test_la_liste_des_types_de_jobs_est_figee():
    """Chaque type de job garde son handler : ni perdu, ni ajouté, par un découpage de module."""
    assert jobs_registry.charger_handlers() == TYPES_ATTENDUS
