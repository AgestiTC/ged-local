"""
Tâches du worker pour l'inventaire (module Rangement) — classe « fond » (`job_worker.FOND_TYPES`).

- `inventaire_scan`   : scan manuel d'un emplacement, ouvert par l'API (`{emplacement_id, scan_id}`) ;
- `inventaire_nuit`   : la tournée de nuit, emplacement par emplacement (`scan.planifier_et_scanner`) ;
- `inventaire_import` : un export WizTree déposé sur le NAS (`{nom_pc, libelle, chemin}`) ;
- `inventaire_envoi`  : l'inventaire envoyé par un agent de poste (`{emplacement_id, envoi_id, scan_id}`) ;
- `inventaire_copies` : une passe des copies sur disque, à la demande (la nuit, elle suit la tournée).

Ces tâches tournent **dans le worker seulement** : c'est lui qui porte le montage du NAS (décision
d'architecture n° 5). `planifier_nuit` est appelé par l'ordonnanceur du worker : il n'enfile la
tournée que dans la fenêtre de nuit, à l'intervalle réglé, et jamais deux fois à la fois.
"""

from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from sqlalchemy import select, text

from logger import get_logger
from services import job_worker
from services.rangement import agent, copies, reglages, service, wiztree
from services.rangement.depot import Depot, ScanEnCours
from services.rangement.scan import (
    Scanner,
    dans_fenetre,
    exclusions_de,
    planifier_et_scanner,
    source_pour,
)

log = get_logger(__name__)

#: Verrou d'avis Postgres de l'enfilement de la tournée (arbitraire, propre à ce module).
_VERROU_NUIT = 461_203_877


class InventaireIndisponible(RuntimeError):
    """Pas de base d'inventaire (SQLite, ou PostgreSQL injoignable)."""


def _depot() -> Depot:
    depot = service.fabrique()
    if depot is None:
        raise InventaireIndisponible("Base de l'inventaire indisponible (PostgreSQL requis).")
    return depot


async def executer_scan(depot: Depot, emplacement_id: int, scan_id: int | None,
                        arret: Callable[[], bool] | None = None) -> dict:
    """Corps du scan manuel. Le scan a été ouvert par l'API ; s'il a été clos entre-temps (scan
    orphelin interrompu, reprise du worker), on en ouvre un nouveau plutôt que d'écrire dans un scan
    fermé."""
    emp = await depot.emplacement(emplacement_id)
    if emp is None:
        if scan_id:
            await service.clore_en_echec(depot, scan_id, "emplacement supprimé")
        return {"statut": "echec", "message": "emplacement inconnu"}
    dernier = await depot.dernier_scan(emp.id)
    if not (scan_id and dernier and dernier.get("id") == scan_id and dernier.get("statut") == "en_cours"):
        try:
            scan_id = await depot.ouvrir_scan(emp.id, "manuel")
        except ScanEnCours:
            return {"statut": "ignore", "message": "un autre scan de cet emplacement tourne déjà"}
    r = reglages.lire()
    try:
        exclusions = await exclusions_de(depot, emp, r.exclusions)
        resultat = await Scanner(depot, emp, exclusions, profondeur_instantane=r.profondeur_instantane,
                                 pause_s=r.pause_ms / 1000, declencheur="manuel",
                                 racine_autorisee=r.racine_autorisee or None, arret=arret,
                                 source=await source_pour(emp, exclusions)).executer(scan_id)
        await depot.purger_instantanes(emp.id, r.instantanes_gardes)
    except Exception as exc:
        await service.clore_en_echec(depot, scan_id, type(exc).__name__)
        raise
    c = resultat.compteurs
    return {"statut": resultat.statut, "scan_id": resultat.scan_id, "message": resultat.message,
            "fichiers": c.nb_fichiers, "ajouts": c.nb_ajouts, "modifs": c.nb_modifs,
            "disparus": c.nb_disparus, "erreurs": c.nb_erreurs}


@job_worker.register(service.JOB_SCAN)
async def _handler_scan(ctx: job_worker.JobContext) -> dict:
    p = ctx.parametres
    return await executer_scan(_depot(), int(p["emplacement_id"]), p.get("scan_id"),
                               arret=lambda: ctx.cancelled)


async def _bilan(depot: Depot) -> dict | None:
    try:
        ids = [e.id for e in await depot.emplacements(actifs_seulement=True)]
        b = await depot.bilan_identiques(ids)
        return {"nb_groupes": b.nb_groupes, "recuperable": b.recuperable}
    except Exception:  # noqa: BLE001 — le bilan sert la cloche, jamais au prix de la passe
        log.warning("Bilan des copies illisible", exc_info=True)
        return None


async def _passe_copies(depot: Depot, a_la_demande: bool, arret) -> dict:
    """Une passe des copies, encadrée par le bilan avant/après : la cloche signale les NOUVELLES
    copies (étape 11), pas celles déjà connues."""
    rc = reglages.lire_copies()
    avant = await _bilan(depot)
    resultat = await copies.executer(depot, reglages.lire(), taille_min=rc.taille_min, limite_nuit=rc.limite_nuit,
                                     horloge=service.maintenant_local, a_la_demande=a_la_demande, arret=arret)
    if resultat.get("statut") not in ("ignore",):
        resultat["bilan_avant"], resultat["bilan_apres"] = avant, await _bilan(depot)
    return resultat


@job_worker.register(service.JOB_NUIT)
async def _handler_nuit(ctx: job_worker.JobContext) -> dict:
    """La tournée : les scans d'abord, puis — s'il reste de la nuit — une passe des copies sur disque.
    Les deux dans la même tâche : la classe « fond » n'a qu'une place, et une passe ne lit jamais
    pendant un scan."""
    depot = _depot()
    resultats = await planifier_et_scanner(depot, reglages.lire(), service.maintenant_local(),
                                           arret=lambda: ctx.cancelled)
    passe = None if ctx.cancelled else await _passe_copies(depot, False, lambda: ctx.cancelled)
    return {"scans": [{"scan_id": r.scan_id, "statut": r.statut} for r in resultats], "copies": passe}


@job_worker.register(service.JOB_COPIES)
async def _handler_copies(ctx: job_worker.JobContext) -> dict:
    """Passe des copies à la demande : à toute heure, dans la même limite de lecture par nuit."""
    return await _passe_copies(_depot(), True, lambda: ctx.cancelled)


@job_worker.register(service.JOB_IMPORT)
async def _handler_import(ctx: job_worker.JobContext) -> dict:
    p = ctx.parametres
    return await wiztree.importer(_depot(), str(p.get("nom_pc", "")), str(p.get("libelle", "")),
                                  str(p.get("chemin", "")), reglages.lire().racine_autorisee)


# --------------------------------------------------------------------------- #
# Ordonnanceur de nuit                                                         #
# --------------------------------------------------------------------------- #
def tournee_due(maintenant_local: datetime, derniere: datetime | None, r: reglages.ReglagesInventaire,
                maintenant_utc: datetime) -> bool:
    """Faut-il enfiler la tournée maintenant ? PURE.

    Non si les scans automatiques sont coupés (intervalle 0), hors de la fenêtre de nuit, ou si la
    dernière tournée date de moins d'un intervalle. Le délai minimal ENTRE DEUX SCANS d'un même
    emplacement est appliqué par la tournée elle-même.
    """
    if r.intervalle_min <= 0:
        return False
    if not dans_fenetre(maintenant_local.hour, r.heure_debut, r.heure_fin):
        return False
    if derniere is None:
        return True
    if derniere.tzinfo is None:
        derniere = derniere.replace(tzinfo=timezone.utc)
    return (maintenant_utc - derniere).total_seconds() >= r.intervalle_min * 60


async def planifier_nuit() -> str | None:
    """Enfile la tournée de nuit si elle est due. Rend l'identifiant du job créé, ou None."""
    from database import AsyncSessionLocal, engine
    from models.job import Job

    if not engine.dialect.name.startswith("postgres"):
        return None  # pas de tables d'inventaire sous SQLite
    r = reglages.lire()
    async with AsyncSessionLocal() as db:
        # Un seul enfilement à la fois, même si plusieurs process font tourner l'ordonnanceur.
        if not (await db.execute(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": _VERROU_NUIT})).scalar():
            return None
        en_vol = (await db.execute(
            select(Job.id).where(Job.type == service.JOB_NUIT, Job.statut.in_(("pending", "running"))).limit(1)
        )).first()
        if en_vol:
            return None
        derniere = (await db.execute(
            select(Job.created_at).where(Job.type == service.JOB_NUIT)
            .order_by(Job.created_at.desc()).limit(1)
        )).scalar()
        if not tournee_due(service.maintenant_local(), derniere, r, datetime.now(timezone.utc)):
            await db.rollback()
            return None
        job_id = await job_worker.enqueue(db, service.JOB_NUIT, {"cible": "inventaire"})
        await db.commit()
    log.info("Tournée d'inventaire enfilée", job_id=job_id)
    return job_id


@job_worker.register(service.JOB_ENVOI)
async def _handler_envoi(ctx: job_worker.JobContext) -> dict:
    """Le scan d'un envoi d'agent : mêmes règles que le NAS (`SourceEnvoi`). L'envoi est effacé."""
    p = ctx.parametres
    depot = _depot()
    envoi_id, scan_id = int(p["envoi_id"]), int(p["scan_id"])
    emp = await depot.emplacement(int(p["emplacement_id"]))
    if emp is None:
        await depot.clore_envoi(envoi_id, "abandonne")
        await service.clore_en_echec(depot, scan_id, "emplacement supprimé")
        return {"statut": "echec", "message": "emplacement inconnu"}
    try:
        statut = await agent.traiter_envoi(depot, emp, envoi_id, scan_id, "agent")
    except Exception as exc:  # noqa: BLE001 — un scan ouvert ne reste jamais « en cours »
        await service.clore_en_echec(depot, scan_id, type(exc).__name__)
        raise
    return {"statut": statut, "scan_id": scan_id, "emplacement_id": emp.id}


# --------------------------------------------------------------------------- #
# Plan de classement (étape 9)                                                 #
# --------------------------------------------------------------------------- #
@job_worker.register("plan_propositions")
@job_worker.register("plan_regles")
async def _handler_plan(ctx: job_worker.JobContext) -> dict:
    """Recalcule les propositions du plan pour un emplacement ; l'IA locale pour ce qu'aucune règle
    ne place. `plan_propositions` : classe GPU (elle interroge Ollama, en priorité « lot », donc dans la
    plage horaire des lots). `plan_regles` (« Règles seules ») : AUCUN appel à Ollama, classe `io` — il
    part tout de suite, à toute heure (16/11/2026 : retenu jusqu'à 22:00 alors qu'il n'utilise pas le GPU)."""
    from database import AsyncSessionLocal
    from services.rangement import plan

    p = ctx.parametres
    depot = _depot()
    emp = await depot.emplacement(int(p["emplacement_id"]))
    if emp is None:
        return {"statut": "echec", "message": "emplacement inconnu"}
    async with verrou_plan(emp.id):
        async with AsyncSessionLocal() as db:
            avec_ia = ctx.type != "plan_regles" and p.get("ia", True)
            return await plan.calculer(db, depot, emp, ia=plan.proposer_par_ia if avec_ia else None,
                                       arret=lambda: ctx.cancelled,
                                       nouveaux_seulement=bool(p.get("nouveaux_seulement")),
                                       sous=p.get("sous"))


def cle_verrou_plan(emplacement_id: int) -> str:
    return f"plan_classement:{emplacement_id}"


@asynccontextmanager
async def verrou_plan(emplacement_id: int):
    """Un seul calcul du plan à la fois PAR EMPLACEMENT (18/11/2026). « Règles seules » (classe io) et le
    calcul IA (classe gpu) écrivent la même table : lancés ensemble, l'un des deux tombait sur
    `uq_plan_proposition` (nuit du 16 au 17/11). Le second ATTEND le premier, puis travaille sur ce qui
    reste. Verrou d'avis PostgreSQL de session, sur une connexion dédiée ; sans effet sous SQLite (tests)."""
    from database import engine
    if not engine.dialect.name.startswith("postgres"):
        yield
        return
    async with engine.connect() as conn:
        cle = cle_verrou_plan(emplacement_id)
        await conn.execute(text("SELECT pg_advisory_lock(hashtext(:k))"), {"k": cle})
        try:
            yield
        finally:
            await conn.execute(text("SELECT pg_advisory_unlock(hashtext(:k))"), {"k": cle})



# --------------------------------------------------------------------------- #
# Ranger par lots (étape 10)                                                   #
# --------------------------------------------------------------------------- #
async def _lot_et_emplacement(db, lot_id: str):
    import uuid as _uuid

    from models.plan_classement import PlanLot
    lot = await db.get(PlanLot, _uuid.UUID(lot_id))
    if lot is None:
        raise ValueError("lot inconnu")
    depot = _depot()
    emp = await depot.emplacement(lot.emplacement_id)
    if emp is None:
        raise ValueError("emplacement inconnu")
    return lot, emp, depot


async def _rescanner(depot, emp) -> None:
    """Après un rangement ou une annulation, l'inventaire se remet à jour par un scan."""
    from database import AsyncSessionLocal
    try:
        scan_id = await service.ouvrir_scan_manuel(depot, emp.id)
    except Exception:  # noqa: BLE001 — un scan tourne déjà, ou la tournée de nuit s'en chargera
        return
    async with AsyncSessionLocal() as db:
        await job_worker.enqueue(db, service.JOB_SCAN, {"emplacement_id": emp.id, "scan_id": scan_id,
                                                        "cible": f"emplacement:{emp.id}"})
        await db.commit()


async def _rescanner_lot(depot, emp, lot) -> None:
    """L'emplacement du lot, et ceux où il a copié des photos (étape 4 des photos)."""
    await _rescanner(depot, emp)
    for autre in sorted({int(op["vers_emplacement_id"]) for op in (lot.operations or []) if op.get("transfert")}):
        if autre != emp.id and (a := await depot.emplacement(autre)) is not None:
            await _rescanner(depot, a)


def _resume(lot, emp, annulation: bool = False) -> dict:
    """Ce que la notification de fin de lot doit dire (24/11/2026) : quel lot, où, combien, d'où, vers où."""
    from services.rangement.alertes import resume_lot
    return {"lot": lot.libelle, "emplacement": emp.libelle, "octets": lot.octets,
            **resume_lot(list(lot.operations or []), annulation=annulation)}


@job_worker.register("rangement_appliquer")
async def _handler_ranger(ctx: job_worker.JobContext) -> dict:
    from database import AsyncSessionLocal
    from services.rangement import deplacements
    async with AsyncSessionLocal() as db:
        lot, emp, depot = await _lot_et_emplacement(db, ctx.parametres["lot_id"])
        try:
            lot = await deplacements.appliquer(db, lot, emp, racine_autorisee=reglages.lire().racine_autorisee or None,
                                               arret=lambda: ctx.cancelled, depot=depot)
        except deplacements.RangementRefuse as exc:
            return {"statut": "refuse", "message": str(exc)}
        if ctx.parametres.get("retirer_vides") and lot.statut in ("range", "partiel"):
            try:
                await deplacements.retirer_dossiers_vides(db, lot, emp)
            except deplacements.RangementRefuse as exc:   # le rangement est fait : on le dit, sans échouer
                lot.message = f"{lot.message} — dossiers vidés non retirés : {exc}"[:2000]
                await db.commit()
        resultat = {"statut": lot.statut, "message": lot.message, **_resume(lot, emp)}
    await _rescanner_lot(depot, emp, lot)
    return resultat


@job_worker.register("plan_titres_episodes")
async def _handler_titres(ctx: job_worker.JobContext) -> dict:
    """Titres des épisodes d'après Plex : des PROPOSITIONS de renommage, rien n'est renommé ici."""
    from database import AsyncSessionLocal
    from services import runtime_config
    from services.crypto import decrypt
    from services.rangement import plex, titres_episodes
    depot = _depot()
    emp = await depot.emplacement(int(ctx.parametres["emplacement_id"]))
    if emp is None:
        return {"statut": "refuse", "message": "emplacement inconnu"}
    url = (runtime_config.effective("plex_url") or "").strip()
    jeton = decrypt(runtime_config.effective("plex_token") or "").strip()
    if not url or not jeton:
        return {"statut": "refuse", "message": "Plex n'est pas configuré (Paramètres › Plex)"}
    try:
        bibliotheques = await plex.bibliotheques_series(url, jeton)
    except plex.PlexIndisponible as exc:
        return {"statut": "refuse", "message": str(exc)}
    async with AsyncSessionLocal() as db:
        return await titres_episodes.calculer(db, depot, emp, bibliotheques)


@job_worker.register("plan_noms_parlants")
async def _handler_noms_parlants(ctx: job_worker.JobContext) -> dict:
    """Noms parlants des films (plan noms parlants, 09/12/2026) : des PROPOSITIONS de renommage, rien n'est
    renommé ici. Plex facultatif : absent ou injoignable, le nom de chaque fichier suffit."""
    from database import AsyncSessionLocal
    from services import runtime_config
    from services.crypto import decrypt
    from services.rangement import nommage, noms_parlants, plex
    depot = _depot()
    emp = await depot.emplacement(int(ctx.parametres["emplacement_id"]))
    if emp is None:
        return {"statut": "refuse", "message": "emplacement inconnu"}
    url = (runtime_config.effective("plex_url") or "").strip()
    jeton = decrypt(runtime_config.effective("plex_token") or "").strip()
    bibliotheques, plex_message = None, None
    if url and jeton:
        try:
            bibliotheques = await plex.bibliotheques_films(url, jeton)
        except plex.PlexIndisponible as exc:
            plex_message = f"{exc} : noms tirés des fichiers seuls"
    regle = nommage.lire().get("films")
    avec_annee = regle is None or regle.format != "titre"
    async with AsyncSessionLocal() as db:
        resultat = await noms_parlants.calculer(db, depot, emp, bibliotheques, avec_annee=avec_annee)
    if plex_message:
        resultat["message"] = f"{resultat.get('message', '')} {plex_message}.".strip()
    return resultat


@job_worker.register("plan_noms_documents")
async def _handler_noms_documents(ctx: job_worker.JobContext) -> dict:
    """Noms de documents lus par l'IA locale (13/12/2026) : des PROPOSITIONS de renommage, rien n'est renommé."""
    from database import AsyncSessionLocal
    from services.rangement import nommage, noms_documents_plan
    depot = _depot()
    emp = await depot.emplacement(int(ctx.parametres["emplacement_id"]))
    if emp is None:
        return {"statut": "refuse", "message": "emplacement inconnu"}
    regle = nommage.lire()["documents"]
    if not regle.actif:
        return {"statut": "refuse", "message": "la règle « Documents » est éteinte (Paramètres › Rangement)"}
    async with AsyncSessionLocal() as db:
        return await noms_documents_plan.calculer(
            db, depot, emp, sous=ctx.parametres.get("sous"), fmt=regle.format, arret=lambda: ctx.cancelled,
            progres=lambda pct, texte: ctx.report(progress=pct, message=texte))


@job_worker.register("plan_sagas")
async def _handler_sagas(ctx: job_worker.JobContext) -> dict:
    """Sagas de films d'après Plex (classe `io`, tout de suite), puis enfile l'IA pour le reste
    (`plan_sagas_ia`, classe GPU en lot : elle attend la plage de nuit — D4). Plex absent ou injoignable :
    ses sagas déjà connues restent, et l'IA est enfilée quand même."""
    from database import AsyncSessionLocal
    from services import runtime_config
    from services.crypto import decrypt
    from services.rangement import plex, sagas
    p = ctx.parametres
    depot = _depot()
    emp = await depot.emplacement(int(p["emplacement_id"]))
    if emp is None:
        return {"statut": "refuse", "message": "emplacement inconnu"}
    url = (runtime_config.effective("plex_url") or "").strip()
    jeton = decrypt(runtime_config.effective("plex_token") or "").strip()
    bibliotheques, plex_message = None, None
    if not url or not jeton:
        plex_message = "Plex n'est pas configuré (Paramètres › Plex) : l'IA seule cherchera les sagas."
    else:
        try:
            bibliotheques = await plex.bibliotheques_films(url, jeton)
        except plex.PlexIndisponible as exc:
            plex_message = f"{exc} : les sagas déjà trouvées restent, l'IA cherchera le reste."
    async with AsyncSessionLocal() as db:
        resultat = await sagas.calculer(db, depot, emp, bibliotheques=bibliotheques)
        if p.get("ia", True) and resultat.get("statut") != "ignore":
            from sqlalchemy import select

            from models.job import Job
            attend = any(int((params or {}).get("emplacement_id", -1)) == emp.id for (params,) in (await db.execute(
                select(Job.parametres).where(Job.type == "plan_sagas_ia", Job.statut == "pending"))).all())
            if not attend:   # une IA qui attend déjà la nuit pour cet emplacement fera le travail
                await job_worker.enqueue(db, "plan_sagas_ia", {"emplacement_id": emp.id,
                                                               "cible": f"emplacement:{emp.id}"})
                await db.commit()
            resultat["ia_enfilee"] = True
    if plex_message:
        resultat["message"] = plex_message
    return resultat


@job_worker.register("plan_sagas_ia")
async def _handler_sagas_ia(ctx: job_worker.JobContext) -> dict:
    """L'IA locale propose des sagas pour les films qu'aucune saga connue ne couvre (la nuit)."""
    from database import AsyncSessionLocal
    from services.rangement import sagas
    depot = _depot()
    emp = await depot.emplacement(int(ctx.parametres["emplacement_id"]))
    if emp is None:
        return {"statut": "refuse", "message": "emplacement inconnu"}
    async with AsyncSessionLocal() as db:
        return await sagas.calculer(db, depot, emp, ia=sagas.proposer_par_ia, arret=lambda: ctx.cancelled)


async def _plex_musique(emp) -> dict | None:
    """Les pistes connues de Plex pour cet emplacement ; None si Plex n'est pas réglé ou si ce n'est pas de la musique.
    Plex réglé mais injoignable LÈVE : recalculer sans lui remplacerait ses albums par les étiquettes."""
    from services import runtime_config
    from services.crypto import decrypt
    from services.rangement import musique, musique_plan, musique_plex, plex
    base = musique_plan.base_de(emp)
    url = (runtime_config.effective("plex_url") or "").strip()
    jeton = decrypt(runtime_config.effective("plex_token") or "").strip()
    if base is None or not url or not jeton:
        return None
    return musique_plex.index(await plex.bibliotheques_musique(url, jeton, musique.BASE), base)


@job_worker.register("plan_musique")
@job_worker.register("plan_musique_ia")
@job_worker.register("plan_musique_titres")
async def _handler_musique(ctx: job_worker.JobContext) -> dict:
    """Albums et copies d'un emplacement (plan musique) : d'après Plex et les étiquettes en base (`plan_musique`, classe
    `io`, tout de suite), qui enfile l'IA de nuit s'il reste des dossiers à reconnaître (`plan_musique_ia`).
    `plan_musique_titres` : le nom des morceaux des albums rangés, d'après Plex (propositions)."""
    from database import AsyncSessionLocal
    from services.rangement import musique_plan, musique_plex, plex
    depot = _depot()
    emp = await depot.emplacement(int(ctx.parametres["emplacement_id"]))
    if emp is None:
        return {"statut": "refuse", "message": "emplacement inconnu"}
    try:
        connus = await _plex_musique(emp)
    except plex.PlexIndisponible as exc:
        return {"statut": "refuse", "message": f"{exc} : réessaie quand Plex répond"}
    async with AsyncSessionLocal() as db:
        if ctx.type == "plan_musique_titres":
            if connus is None:
                return {"statut": "refuse", "message": "Plex n'est pas configuré (Paramètres › Plex)"}
            return await musique_plex.proposer_titres(db, depot, emp, connus)
        if ctx.type == "plan_musique_ia":
            return await musique_plan.identifier_par_ia(db, depot, emp, musique_plan.proposer_par_ia,
                                                        arret=lambda: ctx.cancelled, plex=connus)
        resultat = await musique_plan.calculer(db, depot, emp, connus)
        if resultat.get("a_identifier") and await musique_plan.tache_en_attente(db, emp.id, "plan_musique_ia") is None:
            await job_worker.enqueue(db, "plan_musique_ia", {"emplacement_id": emp.id, "cible": f"emplacement:{emp.id}"})
            await db.commit()
        return resultat


@job_worker.register("plan_livres")
@job_worker.register("plan_livres_ia")
@job_worker.register("plan_livres_numeros")
async def _handler_livres(ctx: job_worker.JobContext) -> dict:
    """Livres audio d'un emplacement (plan livres audio) : d'après le nom des dossiers (`plan_livres`, classe `io`,
    tout de suite), qui enfile l'IA de nuit s'il reste des cas douteux (`plan_livres_ia`). `plan_livres_numeros` :
    `001.mp3`, `002.mp3`… pour les pistes des livres déjà rangés (propositions)."""
    from database import AsyncSessionLocal
    from services.rangement import livres_plan, musique_plan
    depot = _depot()
    emp = await depot.emplacement(int(ctx.parametres["emplacement_id"]))
    if emp is None:
        return {"statut": "refuse", "message": "emplacement inconnu"}
    async with AsyncSessionLocal() as db:
        if ctx.type == "plan_livres_numeros":
            return await livres_plan.proposer_numeros(db, depot, emp)
        if ctx.type == "plan_livres_ia":
            return await livres_plan.identifier_par_ia(db, depot, emp, livres_plan.proposer_livres_par_ia,
                                                       livres_plan.proposer_auteurs_par_ia, arret=lambda: ctx.cancelled)
        resultat = await livres_plan.calculer(db, depot, emp)
        if resultat.get("a_identifier") and await musique_plan.tache_en_attente(db, emp.id, "plan_livres_ia") is None:
            await job_worker.enqueue(db, "plan_livres_ia", {"emplacement_id": emp.id, "cible": f"emplacement:{emp.id}"})
            await db.commit()
        return resultat


@job_worker.register("rangement_retirer_vides")
async def _handler_retirer_vides(ctx: job_worker.JobContext) -> dict:
    from database import AsyncSessionLocal
    from services.rangement import deplacements
    async with AsyncSessionLocal() as db:
        lot, emp, depot = await _lot_et_emplacement(db, ctx.parametres["lot_id"])
        try:
            resultat = await deplacements.retirer_dossiers_vides(db, lot, emp)
        except deplacements.RangementRefuse as exc:
            return {"statut": "refuse", "message": str(exc)}
    await _rescanner(depot, emp)
    return resultat


@job_worker.register("rangement_annuler")
async def _handler_annuler(ctx: job_worker.JobContext) -> dict:
    from database import AsyncSessionLocal
    from services.rangement import deplacements
    async with AsyncSessionLocal() as db:
        lot, emp, depot = await _lot_et_emplacement(db, ctx.parametres["lot_id"])
        try:
            lot = await deplacements.annuler(db, lot, ctx.parametres.get("par"), emp, depot)
        except deplacements.RangementRefuse as exc:
            return {"statut": "refuse", "message": str(exc)}
        resultat = {"statut": lot.statut, "message": lot.message, **_resume(lot, emp, annulation=True)}
    await _rescanner_lot(depot, emp, lot)
    return resultat
