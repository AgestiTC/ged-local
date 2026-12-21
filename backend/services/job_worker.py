"""
Worker de tâches durables — file `jobs` en base
================================================
Un worker asyncio unique, démarré au startup, consomme les jobs `pending` de la table
`jobs` (FIFO), les exécute via un **handler enregistré par type**, écrit progression et
résultat **en base** (donc consultables depuis n'importe où / survivent au changement de
page ou à la fermeture du navigateur). Au démarrage, les jobs restés `running` après un
crash sont **remis en attente** (reprise).

Enregistrer un handler ::

    from services import job_worker

    @job_worker.register("mon_type")
    async def _handler(ctx: job_worker.JobContext) -> dict:
        await ctx.report(progress=50, message="à mi-parcours…")
        if ctx.cancelled:
            return {}
        return {"resultat": "..."}

Mettre un job en file (dans un endpoint) ::

    job_id = await job_worker.enqueue(db, "mon_type", {"param": 1})
"""

import asyncio
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import case, func, literal, or_, select, text, update

from database import AsyncSessionLocal
from logger import get_logger
from models.file_ia_etat import FileIAEtat
from models.job import Job
from services import acces_base, carte_occupee, classement_echecs
# Politique pure (classes, concurrences, priorités, étapes IA, reprises) : extraite dans `job_politique` ;
# ré-exportée ici, où le reste du code et les tests la cherchent depuis toujours.
from services.job_politique import (  # noqa: F401
    CLASSES, CLE_FILE_GPU, CONCURRENCE, CONCURRENCE_DEPOT, CONCURRENCE_FOND, CONCURRENCE_GPU,
    CONCURRENCE_IO, CONCURRENCE_PAR_CLASSE, DELAI_ETAPE_DEFAUT_MIN, DELAI_ETAPE_MAX, DELAI_ETAPE_MIN,
    DEPOT_TYPES, ESSAIS_MAX, ETAPES, FOND_TYPES, GPU_TYPES, INTERACTIF_TYPES, REPORTS_MIN, TIKA_FOND_TYPES,
    TYPES_ETAPE, TYPES_REPRISE_DIFFEREE, _BUDGET_MAX, _BUDGET_MIN, _ETAPE_DE_TYPE, _budget, _en_utc, choisir_etape,
    classe_tache, delai_de_report, delai_etape, etape_de, heure_locale, message_abandon, message_reprise,
    filtre_de, priorite, reprise_differee_possible,
)

log = get_logger(__name__)


def _eligible(maintenant: datetime):
    """Condition SQL : le job n'est pas reporté (ou son report est échu)."""
    return or_(Job.pas_avant.is_(None), Job.pas_avant <= maintenant)


# Un job reporté repart derrière ceux qui attendaient déjà quand il a été reporté : « fin de son étape ».
_RANG_FIFO = func.coalesce(Job.pas_avant, Job.created_at)


async def _gerer_incident_passager(job_id: str, type_job: str, exc: BaseException, annule: bool) -> str | None:
    """
    Le handler vient d'échouer : si c'est un incident IA PASSAGER d'un job de la chaîne, le REPORTE
    (retour en `pending`, `pas_avant`, `essais`+1) ou, passé `ESSAIS_MAX` reports, le marque `failed`
    avec un message lisible. Renvoie "reporte" | "abandonne" | "annule" | "ignore", ou None quand le cas
    ne relève pas de la reprise différée (l'appelant applique alors l'échec habituel).

    Seule l'exception TYPÉE `EchecPassager` compte : elle n'est levée qu'aux points d'appel de l'IA
    (enrichissement, lecture d'images, embeddings). Un délai ou un 500 de Tika, une erreur du NAS ou de
    l'antivirus, même sous forme d'erreur httpx, échouent tout de suite comme avant — rejouer ne ferait
    que relire le fichier et le repasser à Tika, avec un message « IA indisponible » faux.

    L'écriture est ATOMIQUE : `UPDATE … WHERE id = :id AND statut = 'running'`, compteur incrémenté dans
    le SET, nombre de lignes touchées vérifié. Si le job n'est plus `running` (repris par un autre
    process, annulé, terminé), on n'écrit RIEN (« ignore ») : l'appelant ne le marque pas non plus `failed`.
    """
    if not isinstance(exc, classement_echecs.EchecPassager) or type_job not in TYPES_REPRISE_DIFFEREE:
        return None
    motif = classement_echecs.decrire_echec(exc)
    try:
        async with AsyncSessionLocal() as db:
            ligne = (await db.execute(
                select(Job.essais, Job.priorite_forcee, Job.annulation_demandee).where(Job.id == uuid.UUID(job_id))
            )).first()
            if ligne is None or not reprise_differee_possible(type_job, bool(ligne.priorite_forcee)):
                return None
            essais = ligne.essais or 0
            maintenant = _now()
            garde = (Job.id == uuid.UUID(job_id), Job.statut == "running")
            if annule or ligne.annulation_demandee:   # annulation demandée pendant l'incident : on annule, on ne reporte pas
                valeurs = dict(statut="cancelled", completed_at=maintenant, pas_avant=None)
                resultat = "annule"
            elif essais >= ESSAIS_MAX:
                message = message_abandon(motif)
                valeurs = dict(statut="failed", completed_at=maintenant, pas_avant=None, erreur=message,
                               progress_message=message)
                resultat = "abandonne"
            else:
                pas_avant = maintenant + delai_de_report(essais + 1)
                valeurs = dict(statut="pending", started_at=None, completed_at=None, progress=0, pas_avant=pas_avant,
                               essais=func.coalesce(Job.essais, 0) + 1,
                               progress_message=message_reprise(pas_avant, essais + 1, motif))
                resultat = "reporte"
            touches = (await db.execute(update(Job).where(*garde).values(**valeurs))).rowcount
            await db.commit()
            if not touches:
                log.info("Report ignoré — le job n'est plus en cours", job_id=job_id, type=type_job)
                return "ignore"
            return resultat
    except Exception as e:  # noqa: BLE001 — impossible de reporter : l'échec habituel s'applique
        log.warning("Report du job impossible — échec habituel", job_id=job_id, erreur=str(e))
        return None


# Au-delà de ce nombre de reprises (running→pending après crash), un job est déclaré `failed`
# plutôt que relancé en boucle (jobs fantômes qui bloqueraient la file).
MAX_REPRISES = 3

# Un job `pending` d'un type SANS handler (ligne de suivi d'une background task API, et non tâche du
# worker) qui dépasse cet âge n'a jamais démarré → il est annulé (fantôme). Grâce assez longue pour
# laisser la background task le passer `running`. (`rapport` et `comparatif` ont désormais un handler.)
AGE_PENDING_FANTOME_MIN = 15.0

# Registre { type_de_job -> handler async(ctx) -> dict|None }
_HANDLERS: dict = {}
# Ids de jobs `running` dont l'annulation a été demandée (best effort : le handler doit
# vérifier `ctx.cancelled` à des points sûrs).
_cancel_requested: set[str] = set()
_worker_task: asyncio.Task | None = None
_planificateurs: dict[str, asyncio.Task] = {}   # tâches des planificateurs (cf. services/scheduler)


def register(job_type: str):
    """Décorateur : enregistre un handler pour un type de job."""
    def deco(fn):
        _HANDLERS[job_type] = fn
        return fn
    return deco


def _now() -> datetime:
    return datetime.now(tz=timezone.utc)


class JobContext:
    """Contexte passé au handler : paramètres du job + rapport de progression + annulation."""

    def __init__(self, job_id: str, type: str, parametres: dict | None, document_id, proprietaire_id=None):
        self.job_id = job_id
        self.type = type
        self.parametres = parametres or {}
        self.document_id = document_id
        self.proprietaire_id = proprietaire_id   # la personne (non administratrice) qui l'a lancée, sinon None

    @property
    def cancelled(self) -> bool:
        return self.job_id in _cancel_requested

    async def report(self, progress: int | None = None, message: str | None = None,
                     details: dict | None = None) -> None:
        """
        Écrit la progression du job en base (visible via GET /api/jobs/{id}).

        `details` : état STRUCTURÉ en cours de route (ex. `{"phase", "total", "fait"}`), rangé
        dans `resultat` le temps du job — le résultat final l'écrase à la fin. C'est ce qu'un
        autre process lit : jamais un dict en mémoire, que seul CE process verrait.
        """
        vals: dict = {}
        if progress is not None:
            vals["progress"] = max(0, min(100, int(progress)))
        if message is not None:
            vals["progress_message"] = message[:500]
        if details is not None:
            vals["resultat"] = details
        if not vals:
            return
        async with AsyncSessionLocal() as db:
            await db.execute(update(Job).where(Job.id == uuid.UUID(self.job_id)).values(**vals))
            await db.commit()


async def enqueue(db, type: str, parametres: dict | None = None, document_id=None) -> str:
    """
    Insère un job `pending` et renvoie son id (le commit reste à la charge de l'appelant).
    Injecte un **`correlation_id`** dans les paramètres s'il n'y en a pas → tout job est traçable
    de l'enfilement (API) jusqu'à son exécution (worker) sous le même identifiant (audit Phase 2).
    """
    from services import audit
    params = dict(parametres or {})
    cid = params.get("correlation_id") or audit.new_correlation_id()
    params["correlation_id"] = cid
    # Propriétaire (authentification, étape 5) : qui a lancé la tâche — seul, avec les admins, à
    # pouvoir l'arrêter ou la faire passer devant. Absent quand l'authentification est éteinte.
    if "proprietaire" not in params and audit.auteur_courant():
        params["proprietaire"] = audit.auteur_courant()
    # Rôle de l'auteur (« admin » | « utilisateur » | « jeton »), pour que le worker recontrôle qu'un job
    # GECO a bien été lancé par une session administrateur. Un identifiant de rôle, rien d'autre.
    if "proprietaire_role" not in params and audit.role_courant():
        params["proprietaire_role"] = audit.role_courant()
    job = Job(type=type, statut="pending", parametres=params, progress=0, document_id=document_id)
    db.add(job)
    await db.flush()
    await audit.emit(type, "queued", acteur="api", correlation_id=cid,
                     cible=params.get("cible") or (str(document_id) if document_id else None),
                     detail={"job_id": str(job.id)})
    return str(job.id)


async def _finaliser(job_id: str, statut: str, *, resultat: dict | None = None, erreur: str | None = None,
                     progress: int | None = None) -> None:
    async with AsyncSessionLocal() as db:
        job = await db.get(Job, uuid.UUID(job_id))
        if not job:
            return
        job.statut = statut
        job.completed_at = _now()
        if resultat is not None:
            job.resultat = resultat
        if erreur is not None:
            job.erreur = erreur[:1000]
        if progress is not None:
            job.progress = progress
        await db.commit()


async def _apres(ctx: "JobContext", statut: str, resultat: dict | None, erreur: str | None) -> None:
    """Suites d'une tâche finie — aujourd'hui la cloche du Rangement (étape 11). Jamais bloquant."""
    try:
        from services.rangement import alertes
        if ctx.type in alertes.TYPES_SUIVIS:
            await alertes.apres_tache(ctx.type, ctx.job_id, statut, ctx.parametres, resultat, erreur)
    except Exception:  # noqa: BLE001 — une notification ratée ne change pas l'issue de la tâche
        log.warning("Suites de la tâche impossibles", job_id=ctx.job_id, type=ctx.type, exc_info=True)


async def _run(job_id: str) -> None:
    """Exécute un job déjà passé en `running` : dispatch vers le handler, finalise le statut."""
    # Charger les paramètres (valeurs simples, détachées de la session)
    async with AsyncSessionLocal() as db:
        job = await db.get(Job, uuid.UUID(job_id))
        if not job:
            return
        ctx = JobContext(job_id, job.type, job.parametres, job.document_id, job.proprietaire_id)
        # Priorité déclarée à la passerelle IA pour TOUS les appels de ce job (`_run` est une tâche
        # asyncio : la ContextVar ne déborde pas sur les autres jobs).
        from services.ollama_service import priorite_ia
        priorite_ia("interactif" if priorite(job.type) == 0 else "batch")
        # Recharge la config runtime AVANT chaque job → le worker prend les derniers
        # réglages UI (URLs, tokens re-saisis) sans redémarrage du conteneur.
        try:
            from services import runtime_config
            await runtime_config.load(db)
        except Exception as e:  # noqa: BLE001 — un échec de reload ne doit pas bloquer le job
            log.warning("Reload runtime_config avant job impossible", erreur=str(e))

    # Audit (Phase 2) : `correlation_id` porté par les paramètres du job (posé à l'enqueue) →
    # relie l'événement worker à l'action API/UI qui l'a déclenché. `cible` = ce qui est traité.
    from services import audit
    import time as _time
    # Ce que la tâche inscrit au journal est signé de qui l'a lancée (tâche asyncio : sans débord).
    audit.definir_auteur((ctx.parametres or {}).get("proprietaire"))
    audit.definir_role((ctx.parametres or {}).get("proprietaire_role"))
    cid = ctx.parametres.get("correlation_id")
    cible = ctx.parametres.get("cible") or (str(ctx.document_id) if ctx.document_id else None)
    t0 = _time.monotonic()
    await audit.emit(ctx.type, "start", acteur="worker", correlation_id=cid, cible=cible,
                     detail={"job_id": job_id})

    # Recontrôle (plan liste-modeles, étape 5a) : un modèle `geco/…` figé dans le job n'est exécuté que
    # pour un type INTERACTIF portant la marque d'origine posée par la route. Sinon : échec propre.
    from services import modeles_externes
    refus = await modeles_externes.controle_job(ctx.type, ctx.parametres)
    if refus:
        log.warning("Job refusé : modèle GECO non autorisé", job_id=job_id, type=ctx.type)
        await _finaliser(job_id, "failed", erreur=refus)
        await audit.emit(ctx.type, "error", acteur="worker", correlation_id=cid, cible=cible, message=refus)
        _cancel_requested.discard(job_id)
        return

    handler = _HANDLERS.get(ctx.type)
    if handler is None:
        log.warning("Aucun handler pour le job", job_id=job_id, type=ctx.type)
        await _finaliser(job_id, "failed", erreur=f"Aucun handler pour le type '{ctx.type}'")
        await audit.emit(ctx.type, "error", acteur="worker", correlation_id=cid, cible=cible,
                         message=f"Aucun handler pour le type '{ctx.type}'")
        _cancel_requested.discard(job_id)
        return

    # Lancée par une personne non administratrice : le travail se fait avec SES droits (RLS), ou au moins
    # en son nom (TYPES_SANS_FILTRE). Fermé par défaut : filtre non vérifié dans ce processus = refus.
    filtre = filtre_de(ctx.type, ctx.proprietaire_id)
    if filtre and not await acces_base.filtre_disponible():
        log.error("Job refusé : filtre d'accès dans la base non installé", job_id=job_id, type=ctx.type)
        await _finaliser(job_id, "failed", erreur="Accès momentanément indisponible : réessayez plus tard.")
        _cancel_requested.discard(job_id)
        return

    def _ms() -> int:
        return int((_time.monotonic() - t0) * 1000)

    async def _travailler():
        with acces_base.endosser(filtre, str(ctx.proprietaire_id) if ctx.proprietaire_id else None):
            return await handler(ctx)

    try:
        # Liste blanche d'envoi GECO : ouverte ICI, après le recontrôle, pour un job interactif dont le
        # modèle figé est GECO et qui porte la marque d'origine. Tout autre job : aucune marque (= refus).
        from services.ollama_service import est_geco, sortie_geco_autorisee
        if (ctx.type in modeles_externes.TYPES_JOB_GECO and est_geco(ctx.parametres.get("model"))
                and ctx.parametres.get("origine") == modeles_externes.ORIGINE_GECO):
            with sortie_geco_autorisee(f"job:{ctx.type}"):
                resultat = await _travailler()
        elif modeles_externes.secours_du_job(ctx.type, ctx.parametres):
            from services import geco_secours
            with geco_secours.ouvrir(f"job:{ctx.type}") as secours:   # carte saturée : relais GECO permis
                resultat = await _travailler()
            if secours.utilise and isinstance(resultat, dict):
                resultat["relais_geco"] = True
        else:
            resultat = await _travailler()
        if ctx.cancelled:
            await _finaliser(job_id, "cancelled", resultat=resultat if isinstance(resultat, dict) else None)
            log.info("Job annulé", job_id=job_id, type=ctx.type)
            await audit.emit(ctx.type, "cancelled", acteur="worker", correlation_id=cid, cible=cible, duree_ms=_ms())
        else:
            await _finaliser(job_id, "completed", resultat=resultat if isinstance(resultat, dict) else {}, progress=100)
            log.info("Job terminé", job_id=job_id, type=ctx.type)
            await _apres(ctx, "completed", resultat if isinstance(resultat, dict) else None, None)
            await audit.emit(ctx.type, "success", acteur="worker", correlation_id=cid, cible=cible,
                             duree_ms=_ms(), detail=resultat if isinstance(resultat, dict) else None)
    except classement_echecs.EchecAttendu as e:
        # Refus attendu (ex. archive refusée par l'antivirus) : `failed` avec le motif, sans trace d'erreur.
        log.warning("Job refusé", job_id=job_id, type=ctx.type, motif=str(e))
        await _finaliser(job_id, "failed", erreur=str(e))
        await _apres(ctx, "failed", None, str(e))
        await audit.emit(ctx.type, "error", acteur="worker", correlation_id=cid, cible=cible,
                         duree_ms=_ms(), message=str(e))
    except Exception as e:  # noqa: BLE001 — un job qui échoue ne doit pas tuer le worker
        # Incident passager d'une étape IA : report (ou abandon lisible), pas un échec brut.
        suite = await _gerer_incident_passager(job_id, ctx.type, e, ctx.cancelled)
        motif = classement_echecs.decrire_echec(e) if suite else ""
        if suite == "reporte":
            log.warning("Job reporté (incident passager)", job_id=job_id, type=ctx.type, motif=motif)
            await audit.emit(ctx.type, "retry", acteur="worker", correlation_id=cid, cible=cible,
                             duree_ms=_ms(), message=motif)
        elif suite == "ignore":
            log.info("Job déjà pris en charge ailleurs — rien à écrire", job_id=job_id, type=ctx.type)
        elif suite == "annule":
            log.info("Job annulé", job_id=job_id, type=ctx.type)
            await audit.emit(ctx.type, "cancelled", acteur="worker", correlation_id=cid, cible=cible,
                             duree_ms=_ms())
        else:
            if suite == "abandonne":
                log.error("Job abandonné (IA indisponible)", job_id=job_id, type=ctx.type, motif=motif)
            else:
                log.error("Job échoué", job_id=job_id, type=ctx.type, erreur=str(e))
                # Délai de l'IA dépassé : l'écran dit « carte occupée », le journal garde l'erreur technique.
                message = carte_occupee.SANS_DOUTE_OCCUPEE if carte_occupee.delai_ia_depasse(e) else str(e)
                await _finaliser(job_id, "failed", erreur=message)
                await _apres(ctx, "failed", None, message)
            await audit.emit(ctx.type, "error", acteur="worker", correlation_id=cid, cible=cible,
                             duree_ms=_ms(), message=f"{type(e).__name__}: {e}")
    finally:
        _cancel_requested.discard(job_id)


async def _verrouiller_etat(db) -> FileIAEtat:
    """Ligne d'état de la file GPU, verrouillée (FOR UPDATE) jusqu'à la fin de la transaction.
    Deux process qui réclament en même temps se SÉRIALISENT ici : ils voient le même état, et
    l'un ne bascule pas d'étape dans le dos de l'autre. Créée à la première prise ; la course à
    la création est réglée par la base (ON CONFLICT DO NOTHING), puis on relit sous verrou."""
    requete = select(FileIAEtat).where(FileIAEtat.cle == CLE_FILE_GPU).with_for_update()
    etat = (await db.execute(requete)).scalar_one_or_none()
    if etat is not None:
        return etat
    if db.bind.dialect.name.startswith("postgres"):
        from sqlalchemy.dialects.postgresql import insert as _insert
    else:   # SQLite (tests)
        from sqlalchemy.dialects.sqlite import insert as _insert
    await db.execute(_insert(FileIAEtat).values(cle=CLE_FILE_GPU, nb_bascules=0, maj_le=_now())
                     .on_conflict_do_nothing(index_elements=["cle"]))
    return (await db.execute(requete)).scalar_one()


async def _pending_par_etape(db, types: list[str], exclus: list | None = None,
                             maintenant: datetime | None = None) -> dict[str, int]:
    """Y a-t-il des jobs `pending` PRÊTS par étape ? (1 / 0, un EXISTS par étape : pas de comptage de
    toute la file à chaque interrogation). `exclus` : ids déjà pris dans cette transaction. Un job
    REPORTÉ (`pas_avant` dans le futur) ne compte pas : sinon une étape qui n'en contient plus que
    des reportés garderait la file collante bloquée sur elle."""
    compte: dict[str, int] = {}
    maintenant = maintenant or _now()
    for etape in ETAPES:
        types_etape = [t for t in types if etape_de(t) == etape]
        if not types_etape:
            continue
        cond = [Job.statut == "pending", Job.type.in_(types_etape), _eligible(maintenant)]
        if exclus:
            cond.append(Job.id.notin_(exclus))
        if (await db.execute(select(Job.id).where(*cond).limit(1))).first():
            compte[etape] = 1
    return compte


def _changer_etape(etat: FileIAEtat, vers: str, maintenant: datetime) -> None:
    """Consigne un changement d'étape (en base, dans la transaction de la prise) + une ligne de journal."""
    log.info("File IA : changement d'étape", de=etat.etape, vers=vers,
             depuis=str(etat.depuis) if etat.depuis else None, bascules=(etat.nb_bascules or 0) + 1)
    etat.etape, etat.depuis = vers, maintenant
    etat.nb_bascules = (etat.nb_bascules or 0) + 1
    etat.maj_le = maintenant


async def _claim_lots_par_etape(db, types: list[str], libres: int, ordre) -> list:
    """Prise des lots GPU « collante par étape », dans la transaction ouverte par `_claim`.

    Autorisés : les interactifs, les types de l'étape choisie, et les lots GPU HORS étape
    (index_wiki, idées d'évolution…) qui gardent leur FIFO. Les types d'une autre étape attendent.
    Si l'étape choisie se vide avant que les places soient remplies, on recalcule UNE fois avec
    l'étape suivante : une place ne reste pas vide pendant qu'une autre étape a du travail."""
    # Sortie anticipée SANS verrou ni écriture : `_claim` est appelé toutes les 0,3 à 1 s, le plus
    # souvent pour rien. Sans job éligible, la ligne d'état n'est même pas lue.
    maintenant = _now()
    if not (await db.execute(select(Job.id).where(Job.statut == "pending", Job.type.in_(types),
                                                  _eligible(maintenant)).limit(1))).first():
        return []
    etat = await _verrouiller_etat(db)
    delai = delai_etape()
    compte = await _pending_par_etape(db, types, maintenant=maintenant)
    etape = choisir_etape(etat.etape, _en_utc(etat.depuis), compte, maintenant, delai)
    if etape is not None and etape != etat.etape:
        _changer_etape(etat, etape, maintenant)

    # Interactifs et lots hors chaîne : jamais retenus par l'étape courante.
    hors_chaine = [t for t in types if etape_de(t) is None]

    async def _prendre(etapes_ouvertes: list[str], n: int, avec_hors_chaine: bool, exclus: list) -> list:
        permis = (hors_chaine if avec_hors_chaine else []) + [t for t in types if etape_de(t) in etapes_ouvertes]
        if not permis or n <= 0:
            return []
        cond = [Job.statut == "pending", Job.type.in_(permis), _eligible(maintenant)]
        if exclus:
            cond.append(Job.id.notin_(exclus))
        return (await db.execute(
            select(Job.id, Job.type).where(*cond)
            .order_by(case((Job.priorite_forcee.is_(True), 0), else_=1), ordre, _RANG_FIFO)
            .limit(n).with_for_update(skip_locked=True)
        )).all()

    pris = await _prendre([etape] if etape else [], libres, True, [])
    if len(pris) < libres and etape is not None:
        # Ce qui reste en attente APRÈS cette prise, par étape ; la courante est peut-être vide.
        deja = [r[0] for r in pris]
        restant = await _pending_par_etape(db, types, deja, maintenant)
        suivante = choisir_etape(etape, _en_utc(etat.depuis), restant, maintenant, delai)
        if suivante is not None and suivante != etape:
            _changer_etape(etat, suivante, maintenant)
            # Seulement l'étape suivante : les interactifs et lots hors chaîne ont déjà été offerts à la
            # première prise (les rendre encore ferait partir deux `_run` pour le même job).
            pris += await _prendre([suivante], libres - len(pris), False, deja)
    ids_vus: set = set()
    return [i for i, _t in pris if not (i in ids_vus or ids_vus.add(i))]


async def _tika_principal_absent() -> bool:
    """`tika_service.principal_absent`, sans jamais lever : un doute ne doit pas figer la file."""
    try:
        from services.tika_service import principal_absent
        return await principal_absent()
    except Exception as e:  # noqa: BLE001
        log.warning("État du Tika principal illisible", erreur=str(e))
        return False


async def _claim(classe: str, libres: int, interactifs_seulement: bool = False,
                 exclus: frozenset[str] = frozenset()) -> list[str]:
    """Réserve atomiquement jusqu'à `libres` jobs pending d'une CLASSE donnée ('gpu'|'io'),
    pending → running (FOR UPDATE SKIP LOCKED), en FIFO au sein de la classe.

    Réclamer par classe (deux appels dans la boucle) garantit qu'une rafale de tâches GPU ne prive
    jamais les tâches I/O de leurs slots, et réciproquement — c'est tout l'intérêt du parallélisme
    par classe : synchro NAS / réorganisation tournent EN MÊME TEMPS que l'enrichissement IA.

    Lots GPU (hors pause, sans tâche forcée en attente) : file COLLANTE PAR ÉTAPE — voir
    `_claim_lots_par_etape`. Interactif, priorité forcée, pause IA et classe `io` n'ont aucune
    logique d'étape : leur ordre est inchangé.

    ⚠️ On ne réclame QUE les types possédant un handler enregistré. Certains « jobs » de la table ne
    sont PAS traités par ce worker mais par une *background task* FastAPI dans l'API — la ligne
    `jobs` ne sert qu'au suivi. Sans ce filtre, le worker rafle ces jobs, ne trouve pas de handler et
    les marque `failed` (vu le 23/07 avec `rapport`, qui a depuis son propre handler). C'était
    masqué tant que la file était saturée de synchros ; dès qu'elle se vide, la course se perd."""
    if libres <= 0:
        return []
    types = [t for t in _HANDLERS if classe_tache(t) == classe and t not in exclus]
    if interactifs_seulement:   # pause IA : seules les tâches de « Créer » partent
        types = [t for t in types if priorite(t) == 0]
    if not types:
        return []
    # Forcée (« Continuer »), puis interactif, puis FIFO (cf. `priorite`) : la liste IN est vide-safe,
    # `types` ne l'est jamais ici.
    interactifs = [t for t in types if priorite(t) == 0]
    ordre = (case((Job.type.in_(interactifs), 0), else_=1) if interactifs else literal(1))
    maintenant = _now()   # un job REPORTÉ (`pas_avant` futur) n'est ni pris, ni attendu, ni compté
    async with AsyncSessionLocal() as db:
        # Tant qu'une tâche forcée attend, aucun LOT ne prend de créneau : elle part au prochain libre.
        forcee_en_attente = bool((await db.execute(
            select(Job.id).where(Job.statut == "pending", Job.priorite_forcee.is_(True), Job.type.in_(types),
                                 _eligible(maintenant))
            .limit(1)
        )).first())
        if forcee_en_attente and interactifs:
            types = interactifs
        par_etape = classe == "gpu" and not interactifs_seulement and not (forcee_en_attente and interactifs)
        if par_etape:
            rows = await _claim_lots_par_etape(db, types, libres, ordre)
        else:
            rows = (await db.execute(
                select(Job.id).where(Job.statut == "pending", Job.type.in_(types), _eligible(maintenant))
                # `case` plutôt que `.desc()` : en Postgres, DESC place les NULL EN TÊTE.
                .order_by(case((Job.priorite_forcee.is_(True), 0), else_=1), ordre, _RANG_FIFO)
                .limit(libres).with_for_update(skip_locked=True)
            )).scalars().all()
        ids = [str(r) for r in rows]
        if ids:
            await db.execute(
                update(Job).where(Job.id.in_(rows)).values(statut="running", started_at=_now(), progress=0,
                                                           pas_avant=None)   # `essais` reste : il borne les reports
            )
        await db.commit()   # valide aussi l'état de la file (étape courante) : même transaction
        return ids


async def _purger_pending_fantomes() -> None:
    """
    Annule les jobs `pending` d'un type SANS handler (ex. `rapport`) plus vieux que
    `AGE_PENDING_FANTOME_MIN` : ils ne seront jamais réclamés par le worker (`_claim` filtre par
    type) et resteraient `pending` à vie. C'est ce qu'on a dû nettoyer à la main le 23/07.
    """
    types = list(_HANDLERS.keys())
    limite = _now() - timedelta(minutes=AGE_PENDING_FANTOME_MIN)
    async with AsyncSessionLocal() as db:
        cond = (Job.statut == "pending") & (Job.created_at < limite)
        if types:
            cond = cond & Job.type.notin_(types)
        res = await db.execute(update(Job).where(cond).values(
            statut="cancelled", completed_at=_now(),
            erreur="Annulé automatiquement (job pending fantôme : aucun handler)"))
        await db.commit()
        if res.rowcount:
            log.warning("Jobs pending fantômes annulés", nb=res.rowcount)


async def _relire_annulations() -> None:
    """
    Peuple `_cancel_requested` depuis la BASE : l'annulation est demandée par l'API (autre
    process) via la colonne `jobs.annulation_demandee`. Le worker la relit à chaque tick pour que
    `ctx.cancelled` (synchrone, lit le set local) la voie — c'est ce qui manquait (« Annuler »
    sans effet en déploiement API/worker séparés).
    """
    async with AsyncSessionLocal() as db:
        rows = (await db.execute(
            select(Job.id).where(Job.statut == "running", Job.annulation_demandee.is_(True))
        )).scalars().all()
    for r in rows:
        _cancel_requested.add(str(r))


async def _worker_loop() -> None:
    import time as _t

    from services import runtime_config

    # On mémorise la classe de chaque tâche en cours → budget de slots suivi PAR CLASSE.
    en_cours: dict[asyncio.Task, str] = {}
    prochaine_relecture = 0.0
    tika_absent_avant = False   # pour ne journaliser que les CHANGEMENTS d'état du Tika principal
    from services import battement_worker
    while True:
        try:
            # Battement du healthcheck Docker : écrit PAR cette boucle (au plus toutes les 30 s), donc
            # une boucle bloquée par un handler le laisse vieillir → conteneur « unhealthy ».
            await battement_worker.tick()
            await _relire_annulations()   # propage les annulations demandées via la base
            # Relit la config toutes les ~10 s (pas à chaque tick : lecture DB) → un changement de
            # budget dans les Paramètres s'applique à chaud, sans redéploiement du worker.
            if _t.monotonic() >= prochaine_relecture:
                try:
                    async with AsyncSessionLocal() as db:
                        # Silencieux : toutes les 10 s, « Runtime config chargée » noyait le
                        # journal du worker (la liste complète des surcharges, 6 fois par minute).
                        await runtime_config.load(db, journal=False)
                except Exception as e:  # noqa: BLE001 — un reload raté ne doit pas figer la file
                    log.warning("Reload config worker impossible", erreur=str(e))
                # Prompts système modifiés depuis Paramètres › Prompts (A5) : même cadence. Ne lève
                # jamais (un échec garde le cache), indépendant de la relecture de la config.
                from services import prompts as prompts_systeme
                await prompts_systeme.recharger()
                prochaine_relecture = _t.monotonic() + 10.0
            # PC-GAME arrêté ⇒ IA GECO pour les demandes interactives (relevé toutes les 20 s, ne lève jamais).
            from services import bascule_geco
            await bascule_geco.tick_worker()
            # PAUSE IA : on cesse de réclamer les LOTS GPU (analyses, indexation…) → Ollama se libère
            # pour un autre usage. Les tâches de « Créer » partent quand même (02/11/2026, décision 2) ;
            # les tâches en cours se terminent ; l'I/O (synchro, réorg) continue.
            # Hors de la PLAGE HORAIRE des lots (étape 4 du plan lots IA) : même conduite que la pause.
            ia_pause = runtime_config.lots_ia_suspendus()
            # Transcription Voxtral en cours (même carte) : même conduite que la pause (27/11/2026).
            if not ia_pause:
                from services.voxtral_pause import lots_retenus
                ia_pause = await lots_retenus()
            # Tika principal absent (PC-GAME éteint) : les tâches de fond qui passent par Tika attendent.
            tika_absent = await _tika_principal_absent()
            if tika_absent != tika_absent_avant:
                if tika_absent:
                    log.warning("Tika principal injoignable — tâches de fond en attente",
                                types=sorted(TIKA_FOND_TYPES))
                else:
                    log.info("Tika principal revenu — tâches de fond reprises")
                tika_absent_avant = tika_absent
            exclus = TIKA_FOND_TYPES if tika_absent else frozenset()
            claimed = 0
            for classe in CLASSES:
                actifs = sum(1 for c in en_cours.values() if c == classe)
                ids = await _claim(classe, _budget(classe) - actifs,
                                   interactifs_seulement=(classe == "gpu" and ia_pause), exclus=exclus)
                for jid in ids:
                    t = asyncio.create_task(_run(jid))
                    en_cours[t] = classe
                    t.add_done_callback(lambda tt: en_cours.pop(tt, None))  # retire la tâche finie
                claimed += len(ids)
            # Rythme : court s'il reste des slots occupés, plus long si tout est vide.
            await asyncio.sleep(0.3 if (claimed or en_cours) else 1.0)
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001 — le worker ne doit jamais s'arrêter sur une erreur
            log.error("Erreur dans la boucle worker", erreur=str(e))
            await asyncio.sleep(1.0)


# Clé de verrou d'avis Postgres pour la reprise des orphelins (arbitraire, propre à ce projet).
_REPRISE_LOCK = 918273645


async def reprendre_orphelins() -> tuple[int, int]:
    """
    Remet en attente les jobs restés `running` après un crash. Renvoie (remis, abandonnés).

    ⚠️ HYPOTHÈSE : UN SEUL processus worker actif à la fois (le conteneur `worker` dédié, ou l'API avec
    `RUN_WORKER=true` — jamais les deux). Le verrou d'avis protège de la concurrence, PAS de la
    succession : un second processus qui démarre plus tard remettrait en attente des jobs réellement en
    cours dans le premier (double traitement, usure de `MAX_REPRISES`). Aucun signal par job n'est
    exploitable pour l'éviter : `jobs` n'a pas de date de dernière activité, et le battement du worker
    (`battement_worker`) est global — s'y fier empêcherait aussi la reprise après un crash suivi d'un
    redémarrage immédiat (battement encore récent).

    PostgreSQL : sous verrou d'avis TRANSACTIONNEL — un seul process (API ou worker) fait la reprise.
    SQLite (tests, mono-processus) : sans verrou. Au-delà de `MAX_REPRISES`, le job est déclaré
    `failed` au lieu d'être relancé en boucle (un job qui fait tomber le worker le bloquerait).
    """
    async with AsyncSessionLocal() as db:
        # Verrou TRANSACTIONNEL : libéré par le commit. L'ancienne version prenait un verrou de
        # session puis committait avant de le relâcher — l'`unlock` tombait sur une autre
        # connexion du pool et le verrou FUYAIT, si bien que les démarrages suivants sautaient
        # définitivement la reprise (« déléguée à un autre worker » alors qu'il n'y en avait pas).
        if db.bind.dialect.name.startswith("postgres"):
            got = (await db.execute(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": _REPRISE_LOCK})).scalar()
        else:
            got = True
        if not got:
            log.info("Reprise des orphelins déléguée à un autre worker (verrou déjà pris)")
            return 0, 0
        morts = await db.execute(
            update(Job).where(Job.statut == "running", Job.reprises >= MAX_REPRISES)
            .values(statut="failed", completed_at=_now(),
                    erreur=f"Abandonné après {MAX_REPRISES} reprises (job instable)")
        )
        res = await db.execute(
            update(Job).where(Job.statut == "running")
            .values(statut="pending", started_at=None, progress=0,
                    annulation_demandee=False, reprises=Job.reprises + 1)
        )
        await db.commit()
        remis, abandonnes = res.rowcount or 0, morts.rowcount or 0
        if remis:
            log.warning("Jobs orphelins remis en attente au démarrage", nb=remis, abandonnes=abandonnes)
        return remis, abandonnes


async def start() -> None:
    """Démarre le worker : handlers, reprise des jobs orphelins, boucle de jobs, puis les planificateurs."""
    global _worker_task, _planificateurs
    # Les handlers d'abord : une seule liste de modules (API et worker), cf. `jobs_registry`. Les conditions
    # `exige_handler` des planificateurs lisent `_HANDLERS` : ils ne se lancent qu'APRÈS.
    from services import jobs_registry, purges, scheduler
    jobs_registry.charger_handlers()
    # Reprise : jobs restés 'running' après un crash → remis 'pending'.
    # ⚠️ En prod l'API tourne avec plusieurs process uvicorn (`--workers`), donc plusieurs boucles
    # worker. On protège la reprise par un **verrou d'avis Postgres** : UN SEUL process remet les
    # orphelins au démarrage (sinon double reset concurrent / risque de ré-injection d'un job en cours).
    await reprendre_orphelins()
    # Nettoie les temporaires laissés par un arrêt brutal précédent (fetch SMB interrompu).
    purges.purger_temporaires()
    _worker_task = asyncio.create_task(_worker_loop())
    _planificateurs = scheduler.lancer(set(_HANDLERS))
    log.info("Worker de jobs démarré", concurrence_gpu=CONCURRENCE_GPU, concurrence_io=CONCURRENCE_IO,
             handlers=sorted(_HANDLERS), planificateurs=sorted(_planificateurs))


async def stop() -> None:
    """Arrête proprement la boucle worker et TOUS les planificateurs."""
    global _worker_task
    from services import scheduler
    if _worker_task:
        _worker_task.cancel()
        try:
            await _worker_task
        except asyncio.CancelledError:
            pass
        _worker_task = None
    await scheduler.arreter(_planificateurs)


async def request_cancel(db, job_id: str) -> str | None:
    """
    Demande l'annulation d'un job. `pending` → annulé direct ; `running` → drapeau EN BASE
    (`annulation_demandee`) que le worker relit à chaque tick (`_relire_annulations`). On met
    aussi à jour le set local au cas où API et worker partagent le process (mono-conteneur).
    """
    job = await db.get(Job, uuid.UUID(job_id))
    if not job:
        return None
    if job.statut == "pending":
        job.statut = "cancelled"
        job.completed_at = _now()
        await db.commit()
    elif job.statut == "running":
        job.annulation_demandee = True
        await db.commit()
        _cancel_requested.add(str(job.id))
    return job.statut


# ─── Handler de démonstration (preuve de bout en bout, sans effet de bord) ──────────────
@register("demo")
async def _handler_demo(ctx: JobContext) -> dict:
    """Job de démo : progresse par étapes en dormant, pour valider le pipeline durable."""
    etapes = int(ctx.parametres.get("etapes", 5))
    for i in range(etapes):
        if ctx.cancelled:
            break
        await asyncio.sleep(1.0)
        await ctx.report(progress=round((i + 1) / etapes * 100), message=f"Étape {i + 1}/{etapes}")
    return {"message": "Démo terminée", "etapes": etapes}
