"""
Politique du worker de jobs : classes de tâches, concurrences, priorité, étapes de la chaîne IA, reprises
différées et leurs messages. Fonctions PURES et constantes (aucun accès à la base, hors lecture de réglages).

Extrait de services/job_worker.py (plan cohérence-structure, étape 14, lot B) ; job_worker les ré-exporte.
"""
from datetime import datetime, timedelta, timezone


# Concurrence PAR CLASSE de tâche. Presque tout le travail « intelligent » tape sur le même
# GPU (Ollama) : enrichissement, vision, embeddings, transcription… Les faire tourner à 4 en
# parallèle ne va PAS plus vite (Ollama sérialise sur la VRAM, RTX 4080 16 Go) et risque l'OOM.
# On distingue donc deux budgets :
#   - `gpu` : tâches qui sollicitent Ollama (LLM/vision/embeddings) → plafond bas (VRAM) ;
#   - `io`  : tâches réseau/disque (synchro NAS sans changement, réorganisation) → slots EN PLUS,
#             elles tournent librement À CÔTÉ des tâches GPU au lieu d'attendre derrière.
CONCURRENCE_GPU = 2


CONCURRENCE_IO = 3


# Rétro-compat (logs de démarrage) : capacité totale théorique.
CONCURRENCE = CONCURRENCE_GPU + CONCURRENCE_IO


# Types qui sollicitent Ollama (GPU). Tout type ABSENT de cet ensemble est réputé « io »
# (réseau/disque). Le défaut « io » est volontaire : un nouveau handler oublié ici ne monopolisera
# jamais le budget GPU — au pire il partage les slots I/O. `sync_source` est classé `io` car sa
# raison d'être est d'être quasi gratuit quand rien n'a changé (ne réveille ni Tika ni Ollama).
GPU_TYPES: frozenset[str] = frozenset({
    "enrich", "analyze", "reprise_texte", "ia_contenu", "ia_enrich", "ia_embed", "musique", "video", "presentation", "fill_template", "analyse_regroupement", "comparatif", "rapport", "idees_evolution", "comparatif_reparer",
    "index_wiki",
    "mail_suite_objet",    # tâche / RDV lus dans un mail par l'IA locale (traitement automatique, étape 3)
    "mail_suite_brouillon",  # brouillon de réponse rédigé par l'IA locale (traitement automatique, étape 4)
    "dossier_indexer",     # ressources des Dossiers cherchables par le sens (plan GED-dossiers, lot 1)
    "dossier_episodes_indexer",   # titres d'épisodes de podcast, un LOT (~12 000) : Pause IA et nuit (lot 2)
    "plan_propositions",   # plan de classement : propositions de l'IA (Rangement, étape 9)
    "plan_sagas_ia",       # sagas de films proposées par l'IA locale, en lot, donc la nuit (plan sagas, D4)
    "plan_musique_ia",     # albums sans étiquettes reconnus par l'IA locale, en lot, donc la nuit (plan musique)
    "plan_livres_ia",      # livres audio douteux et orthographe des auteurs, par l'IA locale, la nuit (plan livres audio)
    "plan_noms_documents", # noms des documents mal nommés, lus par l'IA locale, en lot (plan noms de documents)
    "scan_finaliser",  # assemble puis indexe AVEC l'IA immédiate (`differer_ia=False` : l'utilisateur attend sa fiche)
    "scan_proposition", "scan_proposition_direct",   # scans : rangement proposé par l'IA locale (phase 5)
    "mail_tri",            # catégorie et statut proposés par l'IA locale (plan mails-tri-pj, M4) : un lot de fond
    "mail_indesirables",   # mails douteux tranchés par l'IA locale (plan mails-tri-pj, M2) : un lot de fond
    "briefing",            # briefing « tasse de café » (plan mails/agenda, D8) : IA locale, un texte court
    "theme_saison",        # thème du lendemain choisi par l'IA locale, un lot de nuit (plan thèmes, étape 7)
    "remarkable_transcription", "remarkable_lecture_directe",   # écriture manuscrite lue par la vision locale
    "remarkable_correction",
    "remarkable_relecture",   # pages lues contrôlées par un second modèle local (« à vérifier ») : un lot de fond
    "plaud_synthese",      # synthèse d'une réunion enregistrée, demandée à l'écran
    "mail_pj", "mail_pj_direct",   # rangement des pièces jointes proposé par l'IA locale (plan mails-tri-pj, M5)
    "partages_proposer",   # cible du NAS proposée par l'IA locale (plan Partages & droits, étape 4) ; `partages_regles` reste io
})
# `indexation` et `index_connector` ne sont PLUS des tâches GPU (étape 3 du plan lots IA) : depuis que
# `process_file` diffère l'IA (jobs `ia_enrich` / `ia_embed`), elles ne font que Tika, ClamAV, le
# catalogage et la transcription audio — aucun appel Ollama, ni direct ni via un service (vérifié par
# lecture : `_index_local`, `_index_smb`, `connector_jobs`). La transcription (Voxtral) sollicite pourtant
# la même carte : elle est bornée à UNE à la fois par processus (`transcription_service`), de sorte que
# les 3 slots io ne puissent pas lancer 3 transcriptions simultanées hors budget GPU.


# Classe « fond » (plan rangement + mails, étape 4) : les parcours d'inventaire du NAS. Un scan de 15 To
# dure des heures ; dans la classe `io`, il prendrait une des 3 places des synchros et de l'indexation.
# Il a donc SA place, une seule (un scan à la fois : le NAS respire, la mémoire du worker aussi), et ne
# dépend ni de la pause IA ni de la plage horaire des lots (aucun appel à Ollama).
FOND_TYPES: frozenset[str] = frozenset({"inventaire_scan", "inventaire_nuit", "inventaire_import",
                                       "inventaire_envoi", "inventaire_copies",
                                       "rangement_appliquer", "rangement_annuler", "rangement_retirer_vides"})


CONCURRENCE_FOND = 1


# Classe « dépôt » (étape 12 du plan cohérence-structure) : l'extraction d'un fichier déposé ou relancé
# depuis l'écran (upload, ZIP, « Relancer »). Elle a SA place (2) : un utilisateur qui dépose un fichier
# n'attend pas derrière les 3 synchros NAS de la classe `io`, et ne leur prend pas leurs places. Pas de
# réglage : Tika est de toute façon borné par le verrou partagé (`verrou_partage`, `tika_concurrence`).
DEPOT_TYPES: frozenset[str] = frozenset({"extraction"})


CONCURRENCE_DEPOT = 2


CLASSES: tuple[str, ...] = ("gpu", "io", "fond", "depot")


# Tâches de FOND qui passent par Tika (25/11/2026) : tant que le Tika principal (PC-GAME) ne répond
# pas et qu'un repli est réglé, le worker ne les DÉMARRE pas — elles attendent en file, sans échouer,
# et repartent seules quand il revient (`tika_service.principal_absent`). Le repli du LXC reste aux
# tâches qu'on attend devant l'écran (dépôt, upload, finalisation d'un scan). Une tâche déjà partie
# se termine comme avant (avec le repli si besoin) : c'est le flot de la nuit qu'on arrête.
TIKA_FOND_TYPES: frozenset[str] = frozenset({"sync_source", "indexation", "index_connector", "ia_contenu",
                                            "mail_pj"})


def classe_tache(type_job: str) -> str:
    """Classe d'une tâche pour le budget de concurrence : 'gpu' (Ollama), 'fond' (inventaire), 'depot'
    (extraction d'un fichier déposé) ou 'io'.
    Fonction PURE."""
    if type_job in GPU_TYPES:
        return "gpu"
    if type_job in DEPOT_TYPES:
        return "depot"
    return "fond" if type_job in FOND_TYPES else "io"


# Tâches qu'un utilisateur ATTEND devant son écran : elles passent devant les lots (analyse d'images,
# relance IA en masse…) au sein de leur classe. Sans ça, un tableau comparatif demandé pendant un lot
# de 2 000 analyses attendait des heures en FIFO (18/09/2026). Règle « interactif > batch » de la
# passerelle IA locale (docs/passerelle-ia-locale.md).
#
# 02/11/2026 (décision 2, docs/plan-file-ia-priorites.md) : ce sont les tâches de « Créer » — et la
# PAUSE IA ne les retient plus. Une pause oubliée du 31/10 au 02/11 avait bloqué deux comparatifs
# deux jours ; la pause sert à céder le GPU aux LOTS d'un autre usage, pas à refuser une demande
# faite à l'écran (AIGUILLEUR : « pause IA = priorité batch à zéro »).
INTERACTIF_TYPES: frozenset[str] = frozenset({
    "rapport", "comparatif", "comparatif_reparer", "presentation", "fill_template", "analyse_regroupement",
    "musique", "video",
    "scan_proposition_direct",   # dossier proposé à l'ouverture de la boîte : l'utilisateur attend
    "briefing",                  # tasse de café (D8) : demandé à l'écran, ou prêt pour le réveil
    "dossier_indexer",           # « Indexer ce dossier » : quelques dizaines de textes courts, attendus à l'écran
    "mail_pj_direct", "mail_pj_ranger",   # « Reproposer » / « Ranger » une pièce jointe de mail (M5)
    "mail_archiver",             # « Archiver dans la GED » un mail (.eml) : demandé à l'écran
    "remarkable_lecture_directe", "remarkable_correction", "remarkable_envoi",   # « Lire maintenant » / « Proposer une correction » / « Envoyer »
    "plaud_synthese",            # « Créer la synthèse » d'un enregistrement
    "extraction",                # fichier déposé / « Relancer » : l'utilisateur attend sa fiche
    "partages_proposer",         # « Proposer » (Partages & droits) : demandé à l'écran, jamais la nuit sans clic
})


# Tâches de l'APPLICATION : lancées parfois par une personne, mais qui créent ou traitent un document (extraire,
# enrichir, ranger) — sous le filtre d'accès, la base refuserait leurs écritures. Tout AUTRE type lancé par une
# personne non administratrice tourne avec SES droits (plan accès par dossier, étape 4) : un type nouveau,
# oublié ici, est filtré — il peut échouer, jamais en montrer trop. Ces tâches ne doivent rien RENDRE
# d'un document que la personne n'a pas déposé ou désigné elle-même.
TYPES_SANS_FILTRE: frozenset[str] = frozenset({
    "extraction", "ia_contenu", "ia_enrich", "ia_embed", "analyze", "enrich", "reprise_texte",
    "scan_capture", "scan_finaliser", "scan_ranger", "mail_pj_ranger", "mail_archiver",
    "dossier_indexer", "dossier_episodes", "dossier_episodes_indexer", "index_wiki",
})


def filtre_de(type_job: str, proprietaire_id) -> str | None:
    """Le périmètre (filtre RLS) sous lequel exécuter une tâche ; None = tout voir. Fonction PURE."""
    return None if proprietaire_id is None or type_job in TYPES_SANS_FILTRE else str(proprietaire_id)


def priorite(type_job: str) -> int:
    """0 = interactif (servi d'abord), 1 = lot. Fonction PURE — même règle que l'ORDER BY de `_claim`."""
    return 0 if type_job in INTERACTIF_TYPES else 1


# ─── Étapes du traitement d'un document (plan lots IA par modèle, étape 3) ───────────────────
# Un document passe par TROIS jobs chaînés, chacun limité à un modèle IA : le contenu (Tika, puis
# vision si le texte est vide), l'enrichissement (LLM), les embeddings. Avant, un seul job enchaînait
# les trois modèles : deux documents en vol demandaient deux modèles à la fois, et le troisième en
# évinçait un (~1 840 chargements de modèle par jour). `_claim` reste désormais sur la même étape
# tant qu'il en reste, pour que les places GPU travaillent sur le même modèle.
ETAPES: tuple[str, ...] = ("contenu", "enrich", "embed")


# Les anciens types (`analyze`, `enrich`, `reprise_texte`) restent acceptés le temps que la file se
# vide : ils déroulent la nouvelle chaîne et suivent l'étape qui correspond à leur premier travail.
TYPES_ETAPE: dict[str, frozenset[str]] = {
    "contenu": frozenset({"ia_contenu", "analyze", "reprise_texte"}),
    "enrich": frozenset({"ia_enrich", "enrich"}),
    "embed": frozenset({"ia_embed"}),
}


_ETAPE_DE_TYPE: dict[str, str] = {t: e for e, ts in TYPES_ETAPE.items() for t in ts}


CLE_FILE_GPU = "gpu"


# Délai maximal qu'une étape garde la carte quand les autres attendent (réglage, en minutes).
DELAI_ETAPE_DEFAUT_MIN, DELAI_ETAPE_MIN, DELAI_ETAPE_MAX = 20, 1, 240


def etape_de(type_job: str) -> str | None:
    """Étape de traitement d'un type de job ('contenu'|'enrich'|'embed'), None hors chaîne. PURE."""
    return _ETAPE_DE_TYPE.get(type_job)


def delai_etape() -> timedelta:
    """Délai maximal d'une étape (`lots_ia_etape_delai_min`, réglable à chaud), borné [1, 240] min."""
    from services import runtime_config
    try:
        minutes = int(float(runtime_config.effective("lots_ia_etape_delai_min") or DELAI_ETAPE_DEFAUT_MIN))
    except (TypeError, ValueError):
        minutes = DELAI_ETAPE_DEFAUT_MIN
    if minutes == 0:
        minutes = DELAI_ETAPE_DEFAUT_MIN
    return timedelta(minutes=max(DELAI_ETAPE_MIN, min(minutes, DELAI_ETAPE_MAX)))


def choisir_etape(courante: str | None, depuis: datetime | None, en_attente: dict[str, int],
                  maintenant: datetime, delai: timedelta) -> str | None:
    """
    Étape sur laquelle les lots GPU doivent travailler. Fonction PURE (testable sans base).

    - rien en attente → on garde la courante (None si elle est vide ou inconnue) ;
    - courante vide ou invalide → première étape du cycle qui a des jobs ;
    - courante avec des jobs, délai non dépassé → on la garde (c'est le but : un seul modèle) ;
    - sinon (étape vide, ou délai dépassé) → étape suivante du cycle qui a des jobs ;
    - aucune autre n'en a → on garde la courante.
    `depuis` inconnu compte comme un délai dépassé : mieux vaut tourner que faire attendre à vie.
    """
    avec = [e for e in ETAPES if en_attente.get(e, 0) > 0]
    valide = courante if courante in ETAPES else None
    if not avec:
        return valide
    if valide is None:
        return avec[0]
    expiree = depuis is None or maintenant - depuis >= delai
    if en_attente.get(valide, 0) > 0 and not expiree:
        return valide
    i = ETAPES.index(valide)
    for pas in range(1, len(ETAPES)):
        suivante = ETAPES[(i + pas) % len(ETAPES)]
        if en_attente.get(suivante, 0) > 0:
            return suivante
    return valide


# ─── Reprises sans tempête (plan lots IA par modèle, étape 5) ────────────────────────────────
# Un job de la chaîne IA dont le handler échoue sur un incident PASSAGER (délai dépassé, 504, passerelle
# qui dit « réessaie plus tard »…) n'est pas marqué `failed` : il retourne en `pending` avec un « pas
# avant » croissant, derrière les jobs déjà en attente, au lieu d'un échec suivi d'une relance immédiate
# qui rechargeait un modèle sur une carte déjà pleine. Au-delà de `ESSAIS_MAX` reports : `failed`.
# Interactifs (« Créer ») et priorité forcée gardent leur comportement : l'utilisateur est devant son
# écran, il vaut mieux lui montrer l'échec que le laisser attendre une heure.
TYPES_REPRISE_DIFFEREE: frozenset[str] = frozenset(_ETAPE_DE_TYPE)


REPORTS_MIN: tuple[int, ...] = (2, 5, 15, 30, 60)     # minutes avant la reprise n° 1, 2, 3, 4, 5


ESSAIS_MAX = len(REPORTS_MIN)                          # reports accordés ; le suivant fait passer `failed`


def delai_de_report(essai: int) -> timedelta:
    """Délai avant la reprise après le `essai`-ième incident passager (1 → 2 min … 5 → 60 min).
    Fonction PURE ; un rang hors bornes retombe sur le premier ou le dernier délai."""
    rang = max(1, min(int(essai), len(REPORTS_MIN)))
    return timedelta(minutes=REPORTS_MIN[rang - 1])


def reprise_differee_possible(type_job: str, forcee: bool) -> bool:
    """Ce job peut-il être reporté sur un incident passager ? Étapes de la chaîne IA seulement, et
    jamais une tâche à priorité forcée (« Continuer »). Fonction PURE."""
    return type_job in TYPES_REPRISE_DIFFEREE and not forcee


def heure_locale(quand: datetime) -> str:
    """« HH:MM » en heure de Paris ; « HH:MM UTC » si le fuseau n'est pas installé dans l'image.
    Une date naïve (SQLite) est de l'UTC. Fonction PURE."""
    quand = _en_utc(quand)
    try:
        from zoneinfo import ZoneInfo
        return quand.astimezone(ZoneInfo("Europe/Paris")).strftime("%H:%M")
    except Exception:  # noqa: BLE001 — pas de base de fuseaux : on le dit plutôt que de mentir
        return quand.strftime("%H:%M") + " UTC"


def message_reprise(pas_avant: datetime, essai: int, motif: str) -> str:
    """Message d'un job en attente de reprise (colonne `progress_message`, écran « Tâches »)."""
    return f"Reprise prévue à {heure_locale(pas_avant)} (essai {essai}/{ESSAIS_MAX}) — IA indisponible : {motif}"


def message_abandon(motif: str) -> str:
    """Message d'un job abandonné après `ESSAIS_MAX` reports."""
    return f"IA indisponible après {ESSAIS_MAX} reprises (dernier : {motif})"


# Budget de slots par classe — DÉFAUTS (surchargés à chaud par la config, cf. `_budget`).
CONCURRENCE_PAR_CLASSE: dict[str, int] = {"gpu": CONCURRENCE_GPU, "io": CONCURRENCE_IO,
                                          "fond": CONCURRENCE_FOND, "depot": CONCURRENCE_DEPOT}


# Borne de sécurité : même si un utilisateur saisit 999 dans les Paramètres, on ne dépasse pas
# (protège la VRAM / le pool de connexions Postgres). Minimum 1 (0 gèlerait la file).
_BUDGET_MIN, _BUDGET_MAX = 1, 8


def _budget(classe: str) -> int:
    """Budget de slots EFFECTIF d'une classe : config runtime (`concurrence_gpu`/`concurrence_io`,
    réglable à chaud dans les Paramètres) si valide, sinon le défaut ; borné [1, 8]."""
    from services import runtime_config
    defaut = CONCURRENCE_PAR_CLASSE.get(classe, 1)
    if classe == "fond":   # pas de réglage : un parcours du NAS à la fois, toujours
        return CONCURRENCE_FOND
    if classe == "depot":  # pas de réglage non plus : Tika est borné à part (verrou partagé)
        return CONCURRENCE_DEPOT
    cle = "concurrence_gpu" if classe == "gpu" else "concurrence_io"
    try:
        v = int(float(runtime_config.effective(cle) or defaut))
    except (TypeError, ValueError):
        v = defaut
    return max(_BUDGET_MIN, min(v, _BUDGET_MAX))


def _en_utc(d: datetime | None) -> datetime | None:
    """SQLite (tests) rend des dates naïves, PostgreSQL des dates avec fuseau : tout en UTC."""
    if d is None:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
