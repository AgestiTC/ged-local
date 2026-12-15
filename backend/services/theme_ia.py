"""
Thème du lendemain choisi par l'IA locale (plan docs/plan-navbar-themes-saisons.md, étape 7)
============================================================================================
Une fois par nuit, à `theme_ia_heure` (23:30 par défaut, heure de Paris), un LOT GPU (`theme_saison`)
demande à l'IA locale le thème du lendemain. Garde-fous :

- l'IA ne reçoit QUE la date et une liste courte (`theme_saison.candidats`) : le thème du calendrier et
  les fêtes voisines. Aucune donnée personnelle ;
- un seul candidat (le cas de presque toute l'année) = aucun appel : le calendrier suffit ;
- réponse illisible, hors liste, IA absente ou modèle GECO = le thème du calendrier, raison dite ;
- le choix est rangé dans `theme_ia_choix` (configuration interne) : {jour, theme, raison, par, modele}.
  L'écran ne s'en sert que pour CE jour-là et seulement pour qui suit le calendrier sans plages à lui ;
  un choix manquant ou périmé n'a aucun effet (l'écran calcule le calendrier lui-même).

Rien en mémoire : le dernier job `theme_saison` sert de repère, comme pour le rattrapage de nuit.
"""
from __future__ import annotations

import json
from datetime import date, timedelta, timezone

from sqlalchemy import select

from logger import get_logger
from models.job import Job
from services import job_worker, runtime_config, theme_saison
from services.rattrapage_nuit import maintenant_local, passage_du

log = get_logger(__name__)

JOB = "theme_saison"
USAGE_MODELE = "theme_saison"
CLE_PROMPT = "apparence.theme_du_jour"
CLE_CHOIX = "theme_ia_choix"
TOKENS_REPONSE = 120
RAISON_MAX = 160


def actif() -> bool:
    return (runtime_config.effective("theme_ia_actif") or "true").strip().lower() not in ("false", "0", "non")


def jour_vise(maintenant) -> date:
    """Le jour pour lequel on choisit : le lendemain le soir, le jour même après minuit (job en retard). PURE."""
    return maintenant.date() + timedelta(days=1) if maintenant.hour >= 12 else maintenant.date()


def lire_reponse(brut: str | None, possibles: list[str]) -> tuple[str, str] | None:
    """(thème, raison) si la réponse est un JSON dont le thème est dans `possibles`, sinon None. PURE."""
    try:
        donnees = json.loads((brut or "").strip())
    except ValueError:
        return None
    if not isinstance(donnees, dict):
        return None
    theme = str(donnees.get("theme") or "").strip().lower()
    if theme not in possibles:
        return None
    raison = " ".join(str(donnees.get("raison") or "").split())[:RAISON_MAX]
    return theme, raison


async def _appel_ollama(prompt: str, modele: str) -> str:
    from services import prompts
    from services.ollama_service import OllamaService
    with prompts.usage_pour(CLE_PROMPT):
        return await OllamaService().generate(prompt, model=modele, format="json", num_predict=TOKENS_REPONSE)


async def choisir(jour: date, *, appel=None) -> dict:
    """Le choix pour `jour` : {jour, theme, raison, par: 'ia'|'calendrier', modele}. Ne lève jamais."""
    from services import prompts
    from services.briefing import date_parlee
    from services.ollama_service import est_geco

    calendrier = theme_saison.theme_du_calendrier(jour)
    possibles = theme_saison.candidats(jour)
    choix = {"jour": jour.isoformat(), "theme": calendrier, "raison": "", "par": "calendrier", "modele": None}
    if len(possibles) <= 1:
        choix["raison"] = "calendrier (un seul thème possible ce jour-là)"
        return choix
    modele = runtime_config.model_for(USAGE_MODELE)
    if not modele or est_geco(modele):
        choix["raison"] = "calendrier (aucun modèle local réglé)"
        return choix
    liste = "\n".join(f"- {t} : {theme_saison.DESCRIPTIONS[t]}" for t in possibles)
    try:
        prompt = prompts.rendre(CLE_PROMPT, jour=f"{date_parlee(jour)} {jour.year}",
                                calendrier=calendrier, choix=liste)
        lu = lire_reponse(await (appel or _appel_ollama)(prompt, modele), possibles)
    except Exception as e:  # noqa: BLE001 — IA indisponible : le calendrier, jamais d'erreur à l'écran
        log.warning("Thème du jour : IA indisponible, calendrier", erreur=str(e))
        choix["raison"] = "calendrier (IA indisponible)"
        return choix
    if lu is None:
        choix["raison"] = "calendrier (réponse de l'IA hors liste)"
        return choix
    choix.update(theme=lu[0], raison=lu[1], par="ia", modele=modele)
    return choix


@job_worker.register(JOB)
async def _handler(ctx: job_worker.JobContext) -> dict:
    from database import AsyncSessionLocal

    jour = date.fromisoformat(ctx.parametres.get("jour") or jour_vise(maintenant_local()).isoformat())
    await ctx.report(10, f"Thème du {jour.isoformat()}…")
    choix = await choisir(jour)
    async with AsyncSessionLocal() as db:
        await runtime_config.set_many(db, {CLE_CHOIX: json.dumps(choix, ensure_ascii=False)})
        await db.commit()
    log.info("Thème du jour choisi", **{k: v for k, v in choix.items() if k != "raison"})
    return choix


async def planifier() -> str | None:
    """Enfile le choix du thème s'il est dû. Rend l'identifiant du job créé, ou None."""
    from sqlalchemy import text

    from database import AsyncSessionLocal, engine

    heure = runtime_config.lire_heure(runtime_config.effective("theme_ia_heure"))
    if not actif() or heure is None:
        return None
    maintenant = maintenant_local()
    async with AsyncSessionLocal() as db:
        if engine.dialect.name.startswith("postgres") and not (await db.execute(
                text("SELECT pg_try_advisory_xact_lock(hashtext('theme_saison'))"))).scalar():
            return None
        dernier = (await db.execute(
            select(Job.created_at).where(Job.type == JOB).order_by(Job.created_at.desc()).limit(1))).scalar()
        if dernier is not None and dernier.tzinfo is None:
            dernier = dernier.replace(tzinfo=timezone.utc)   # SQLite (tests) : dates naïves = UTC
        if not passage_du(maintenant, heure, dernier):
            await db.rollback()
            return None
        jour = jour_vise(maintenant)
        job_id = await job_worker.enqueue(db, JOB, {"jour": jour.isoformat(), "cible": f"thème du {jour.isoformat()}"})
        await db.commit()
    log.info("Choix du thème planifié", job_id=job_id, jour=jour.isoformat())
    return job_id
