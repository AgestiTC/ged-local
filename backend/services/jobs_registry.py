"""
Registre des modules de handlers de jobs (plan cohérence-structure, étape 12)
=============================================================================
UNE seule liste des modules qui enregistrent des handlers (`@register`), partagée par l'API (mode
mono-conteneur, `RUN_WORKER=true`) et par le worker dédié. Avant, deux listes à la main (11 modules dans
`main.py`, 20 dans `worker.py`) : un type de job oublié côté API restait `pending` pour toujours, ou
était annulé par la purge des fantômes.

`job_worker.start()` appelle `charger_handlers()` en tout premier. Ajouter un handler = l'ajouter ICI
(le test `test_jobs_registry` échoue si un module de `services/` utilise `@register` sans y figurer).
"""
from __future__ import annotations

import importlib

MODULES_HANDLERS: tuple[str, ...] = (
    "services.job_handlers",        # extraction, ia_*, presentation, fill_template…
    "services.job_handlers_scan",    # scan_capture, scan_finaliser, scan_proposition*, scan_ranger
    "services.connector_jobs",      # index_connector
    "services.regroupement_jobs",   # analyse_regroupement
    "services.compare_jobs",        # comparatif
    "services.rapport_jobs",        # rapport
    "services.wiki_jobs",           # index_wiki
    "services.musique_jobs",        # musique
    "services.video_jobs",          # video
    "services.idees_evolution",     # idees_evolution (cloche)
    "services.rangement.jobs",      # inventaire_scan / nuit / import…
    "services.docs_cockpit",        # docs du cockpit → BookStack
    "services.rattrapage_nuit",     # rattrapage de nuit (erreurs, IA, vecteurs)
    "services.mail.releve",         # relève des boîtes mail
    "services.mail.indesirables",   # mails douteux, IA locale
    "services.mail.tri",            # catégorie et statut proposés, IA locale
    "services.mail.pieces",         # pièces jointes rangées, IA locale
    "services.mail.traitement",     # suite prévue de chaque mail (traitement automatique, étape 1)
    "services.mail.objets",         # tâche / RDV créés par le traitement automatique, IA locale (étape 3)
    "services.mail.brouillons",     # brouillon de réponse préparé par le traitement automatique, IA locale (étape 4)
    "services.mail.archive",        # mail archivé (.eml) dans la GED (plan mails-ecrire-boite, étape 2)
    "services.contacts.synchro",    # synchro des carnets
    "services.agenda.synchro",      # synchro des agendas
    "services.taches.synchro",      # synchro des listes de tâches
    "services.briefing",            # briefing « tasse de café », IA locale
    "services.rangement.lecture_photos",   # date et position des photos, début des fichiers, la nuit
    "services.theme_ia",            # thème des saisons du lendemain, IA locale
    "services.plaud.taches",        # enregistrements PLAUD : synchro, transcription
    "services.plaud.synthese",      # … et la synthèse d'une réunion, demandée à l'écran
    "services.remarkable.envoi",    # un document de la GED envoyé sur la tablette
    "services.remarkable.relecture",   # … et le contrôle par un second modèle (« à vérifier »)
    "services.remarkable.taches",   # notes de la tablette : synchro, transcription, correction
    "services.partages.taches",     # Partages & droits : règles puis IA locale sur le relevé NetSight (étape 4)
)


def charger_handlers() -> list[str]:
    """Importe tous les modules de handlers (leurs `@register` peuplent `job_worker._HANDLERS`) et renvoie
    les types enregistrés, triés. Aucune exception n'est attrapée : un module cassé doit se voir au démarrage."""
    from services import job_worker
    for module in MODULES_HANDLERS:
        importlib.import_module(module)
    return sorted(job_worker._HANDLERS)
