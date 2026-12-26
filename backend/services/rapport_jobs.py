"""
Handler de job — rapport libre (`rapport`), généré en streaming.
================================================================
Avant le 18/09/2026, le rapport était produit par une BackgroundTask du process uvicorn qui avait
reçu la demande, le texte en cours s'accumulant dans un dict en mémoire (`_rapports_cache`). Avec
`--workers 2`, le flux SSE servi par l'AUTRE process ne voyait rien arriver, puis rendait un
rapport vide à la fin. Même défaut que le tableau comparatif (v1.110.0).

Désormais : tâche durable du worker. Le texte partiel est écrit dans `jobs.resultat["rapport"]`
environ une fois par seconde ; le flux SSE (routers/generate.py) le relit en base, depuis
n'importe quel process.
"""
import time
import uuid

from sqlalchemy import select

from database import AsyncSessionLocal
from logger import get_logger
from models.document import Document
from models.job import Job
from services import carte_occupee
from services.job_worker import JobContext, register

log = get_logger(__name__)

# Plafond de la réponse d'un rapport (≈ 10 pages). Sans lui, un prompt qui remplit le contexte
# (num_ctx 16 384) fait « glisser » la fenêtre et le modèle peut écrire sans fin en bloquant la file
# d'Ollama — vu sur la grille d'analyse le 01/10/2026 (300 s puis 504 de la passerelle).
TOKENS_RAPPORT_MAX = 4_096

# Consignes système qu'un job `rapport` peut demander (paramètre `systeme_cle`) : liste FERMÉE —
# une clé venue des paramètres ne choisit jamais un prompt arbitraire du registre.
SYSTEMES_PERMIS = frozenset({"rapport.systeme", "courrier.systeme", "wiki.tuto"})

# Fréquence d'écriture du texte partiel en base : assez pour un affichage fluide, sans écrire
# une ligne par token (un rapport en compte des milliers).
_PERSISTANCE_S = 1.0


def _bloc_sources(sources: list[dict] | None) -> str:
    """Bloc Markdown « Sources » ajouté À LA FIN du rapport. Vide si aucun document."""
    if not sources:
        return ""
    lignes = "\n".join(f"- {s.get('nom', '?')}" for s in sources)
    n = len(sources)
    return f"\n\n---\n\n**Sources** *({n} document{'s' if n > 1 else ''})* :\n{lignes}\n"


def _titre_rapport(contenu: str, prompt: str) -> str:
    """Titre de l'historique : 1er titre Markdown, sinon début du prompt, sinon générique."""
    for ligne in contenu.split("\n"):
        if ligne.strip().startswith("#"):
            return ligne.lstrip("# ").strip()[:120]
    if prompt.strip():
        return prompt.strip()[:80]
    return "Rapport"


async def _archiver_rapport(titre: str, mode: str, prompt: str, modele: str,
                            contenu: str, sources: list[dict] | None) -> None:
    """Enregistre le rapport terminé dans l'historique persistant (table `rapports`)."""
    from database import AsyncSessionLocal
    from models.rapport import Rapport
    try:
        async with AsyncSessionLocal() as db:
            db.add(Rapport(
                titre=titre, mode=mode, prompt=prompt, modele=modele,
                contenu=contenu, nb_caracteres=len(contenu), sources=sources or [],
            ))
            await db.commit()
    except Exception as e:  # noqa: BLE001 — l'archivage ne doit jamais faire échouer la génération
        log.warning("Archivage du rapport dans l'historique échoué", erreur=str(e))


async def _persister(job_id: str, rapport: str) -> None:
    async with AsyncSessionLocal() as db:
        job = await db.get(Job, uuid.UUID(job_id))
        if job is not None:
            job.resultat = {"rapport": rapport, "nb_chars": len(rapport)}
            await db.commit()


async def _charger_documents(ids: list[str]) -> list[Document]:
    uuids = []
    for x in ids:
        try:
            uuids.append(uuid.UUID(str(x)))
        except ValueError:
            continue
    if not uuids:
        return []
    async with AsyncSessionLocal() as db:
        docs = (await db.execute(select(Document).where(Document.id.in_(uuids)))).scalars().all()
    # Conserver l'ordre choisi par l'utilisateur (il structure souvent le rapport).
    rang = {u: i for i, u in enumerate(uuids)}
    return sorted(docs, key=lambda d: rang.get(d.id, 0))


@register("rapport")
async def handler_rapport(ctx: JobContext) -> dict:
    """Paramètres : `prompt`, `model`, `document_ids`, `mode`, `sources` [{id, nom}]."""
    from services.generation_contexte import construire_contexte_encadre as _construire_contexte_encadre
    from services import prompts
    from services.ollama_service import OllamaService, usage_ia

    p = ctx.parametres
    prompt = p.get("prompt")
    model = p.get("model")
    if not prompt or not model:
        # Ligne créée par l'ancienne API (avant le passage au worker) : rien à régénérer.
        raise ValueError("Paramètres de rapport incomplets (prompt/modèle) — relancer la génération")
    sources = p.get("sources") or []

    docs = await _charger_documents(p.get("document_ids") or [])
    from utils.contexte_ia import budget_documents
    cle_systeme = p.get("systeme_cle") if p.get("systeme_cle") in SYSTEMES_PERMIS else "rapport.systeme"
    systeme = prompts.texte_cadre(cle_systeme)   # + cadre « donnée non fiable »
    prompt_complet = _construire_contexte_encadre(docs, prompt, max_chars=budget_documents(
        80_000, tokens_reponse=TOKENS_RAPPORT_MAX, texte_fixe=prompt + systeme, modele=model))
    await ctx.report(10, f"Rédaction — modèle {model}…")

    morceaux: list[str] = []
    derniere_ecriture = time.monotonic()
    try:
        # `think=False` : pas de raisonnement visible (modèles Qwen) — cf. prompt « rapport.systeme ».
        with usage_ia("rapport"):   # déclaré à la passerelle, restauré en sortie du bloc
            async for chunk in OllamaService().generate_stream(prompt_complet, model=model,
                                                                system=systeme,
                                                                think=False, num_predict=TOKENS_RAPPORT_MAX):
                morceaux.append(chunk)
                if time.monotonic() - derniere_ecriture >= _PERSISTANCE_S:
                    await _persister(ctx.job_id, "".join(morceaux))
                    derniere_ecriture = time.monotonic()
                if ctx.cancelled:
                    log.info("Rapport annulé", job_id=ctx.job_id, nb_chars=sum(map(len, morceaux)))
                    break
    except Exception as e:  # noqa: BLE001 — on requalifie pour un message exploitable
        # ⚠️ `str(e)` est VIDE pour plusieurs exceptions httpx (ReadTimeout, RemoteProtocolError…) :
        # on garde le TYPE, sans quoi « failed » n'aide personne à distinguer timeout et modèle absent.
        cause = f"{type(e).__name__}: {str(e) or repr(e) or '(aucun message)'}"
        log.error("Erreur génération rapport", job_id=ctx.job_id, type_erreur=type(e).__name__,
                  erreur=cause, modele=model, exc_info=True)
        if carte_occupee.delai_ia_depasse(e):
            raise carte_occupee.CarteOccupee(carte_occupee.SANS_DOUTE_OCCUPEE) from e
        raise RuntimeError(cause) from e

    # Sources listées À LA FIN (reprises dans tous les exports : PDF/DOCX/MD/Wiki).
    # Un courrier ne se termine pas par la liste des documents consultés : elle partirait avec lui.
    courrier = p.get("mode") == "courrier"
    rapport_final = "".join(morceaux) + ("" if courrier else _bloc_sources(sources))
    if not ctx.cancelled:
        await _archiver_rapport(p.get("titre") or _titre_rapport(rapport_final, prompt),
                                p.get("mode") or "rapport_libre", prompt, model, rapport_final, sources)
    log.info("Rapport généré", job_id=ctx.job_id, nb_chars=len(rapport_final), modele=model)
    return {"rapport": rapport_final, "nb_chars": len(rapport_final)}
