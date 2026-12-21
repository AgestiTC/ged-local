"""
Router PLAUD — /api/plaud (administrateur seulement : ce sont des réunions enregistrées)
=========================================================================================
  GET/PUT/DELETE /plaud/reglages                 l'OpenPlaud du réseau local (adresse, clé chiffrée, rythme)
  POST /plaud/reglages/tester                    se connecter avec la clé
  POST /plaud/synchroniser                       tâche `plaud_synchro`
  GET  /plaud/enregistrements · /{id}            la liste, la fiche
  GET  /plaud/enregistrements/{id}/audio         le son, relayé (la clé reste au serveur), jamais copié
  POST /plaud/enregistrements/{id}/relire        relire la fiche dans OpenPlaud maintenant
  POST /plaud/enregistrements/{id}/transcrire    tâche `plaud_transcription` (Voxtral, en local)
  POST /plaud/enregistrements/{id}/publier       remettre dans la GED un document supprimé
  PUT  /plaud/enregistrements/{id}/locuteurs     nommer les interlocuteurs (« Participant 2 » → « Marie »)
  POST /plaud/enregistrements/{id}/synthese      tâche `plaud_synthese` : chiffres clés, thèmes, décisions (IA)
  GET  /plaud/enregistrements/{id}/fiche.pdf     la fiche de réunion en PDF
  POST /plaud/actions/{id}/tache                 créer la tâche dans ma liste par défaut
  PUT  /plaud/actions/{id}/ecartee               écarter une action, ou revenir en arrière

Rien n'est jamais écrit dans OpenPlaud.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack
from datetime import datetime

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.dav import DavCompte
from models.plaud import PlaudAction, PlaudConnecteur, PlaudEnregistrement
from models.taches import TacheListe
from services import acces, crypto, modeles_externes, runtime_config, transcription_service
from services.dav import carnet
from services.dav.client import ErreurDav
from services.ollama_service import destination_en_base
from services.plaud import client, documents, fiche_pdf, locuteurs, synthese, taches
from services.taches import creation
from utils import son
from utils.boucles import en_boucle

log = get_logger(__name__)
router = APIRouter(prefix="/plaud")

_PORTION = re.compile(r"^bytes=(\d+-\d*|-\d+)$")
_PAS_REGLE = "Règle d'abord OpenPlaud dans Paramètres › Intégrations › PLAUD."
TITRE_MAX = 300


class ReglagesIn(BaseModel):
    url: str = Field(min_length=8, max_length=300)
    # Absente ou vide = inchangée : elle n'est jamais renvoyée à l'écran.
    cle: str | None = Field(default=None, max_length=500)
    actif: bool = True
    intervalle_minutes: int = Field(default=15, ge=0, le=1440)


class EcarteeIn(BaseModel):
    ecartee: bool


class LocuteursIn(BaseModel):
    """{étiquette de la transcription: nom} ; un nom vide rend l'étiquette d'origine."""
    noms: dict[str, str] = Field(max_length=200)


def _uuid(v: str, quoi: str) -> uuid.UUID:
    try:
        return uuid.UUID(v)
    except ValueError:
        raise HTTPException(404, f"{quoi} introuvable") from None


async def _enregistrement(db: AsyncSession, eid: str) -> PlaudEnregistrement:
    e = await db.get(PlaudEnregistrement, _uuid(eid, "Enregistrement"), populate_existing=True)
    if e is None:
        raise HTTPException(404, "Enregistrement introuvable")
    return e


async def _connecteur(db: AsyncSession) -> PlaudConnecteur:
    c = await taches.connecteur(db)
    if c is None:
        raise HTTPException(409, _PAS_REGLE)
    return c


def _iso(d: datetime | None) -> str | None:
    return d.isoformat() if d else None


def _reglages_dict(c: PlaudConnecteur | None) -> dict:
    return {"voxtral": transcription_service.is_enabled(), "reglages": None if c is None else {
        "url": c.url, "cle_definie": bool(c.cle_chiffree), "actif": c.actif, "intervalle_minutes": c.intervalle_minutes,
        "dernier_essai": _iso(c.dernier_essai), "derniere_synchro": _iso(c.derniere_synchro),
        "dernier_etat": c.dernier_etat}}


def _resume_dict(e: PlaudEnregistrement, actions: int) -> dict:
    return {"id": str(e.id), "titre": e.titre, "enregistre_le": _iso(e.enregistre_le), "duree_ms": e.duree_ms,
            "appareil": e.appareil, "statut": e.statut, "erreur": e.erreur, "presente": e.presente,
            "document_id": str(e.document_id) if e.document_id else None, "publie": e.publie_le is not None,
            "actions_a_valider": actions}


def _action_dict(a: PlaudAction) -> dict:
    return {"id": str(a.id), "texte": a.texte, "etat": a.etat}


async def _fiche_dict(db: AsyncSession, e: PlaudEnregistrement) -> dict:
    actions = await documents.actions_de(db, e.id)
    noms = e.locuteurs or {}
    s = synthese.nommee(e.synthese, noms)
    return {**_resume_dict(e, sum(a.etat == "proposee" for a in actions)),
            "resume": e.resume, "points_cles": e.points_cles or [], "transcription": e.transcription,
            "transcription_en_boucle": en_boucle(e.transcription),
            "transcription_a_trous": transcription_service.a_trous(e.transcription),
            "origine_texte": e.origine_texte, "langue": e.langue, "actions": [_action_dict(a) for a in actions],
            "transcription_en_cours": await taches.en_file(db, taches.TRANSCRIPTION, str(e.id)),
            # Les étiquettes telles qu'elles sont dans le texte : l'écran les remplace à l'affichage.
            "locuteurs": [{**x, "nom": noms.get(x["cle"], "")} for x in locuteurs.lister(e.transcription)],
            "passages": locuteurs.passages(e.transcription),   # numérotés dès 1 : la synthèse et le PDF citent ces numéros
            "synthese": {**s, "depassee": not synthese.a_jour(e)} if s else None,
            "synthese_en_cours": await taches.en_file(db, synthese.SYNTHESE, str(e.id)),
            "synthese_possible": len(e.transcription or "") >= synthese.TEXTE_MIN}


def _http(e: Exception) -> HTTPException:
    if isinstance(e, client.EnregistrementAbsent):
        return HTTPException(404, "Cet enregistrement n'est plus dans OpenPlaud.")
    return HTTPException(503 if isinstance(e, client.PlaudInjoignable) else 502, str(e))


# ─── Réglages ────────────────────────────────────────────────────────────────────────────────────────

@router.get("/reglages")
async def lire_reglages(db: AsyncSession = Depends(get_db)) -> dict:
    return _reglages_dict(await taches.connecteur(db))


@router.put("/reglages")
async def regler(body: ReglagesIn, db: AsyncSession = Depends(get_db)) -> dict:
    nouvelle = (body.cle or "").strip()
    if not nouvelle.isascii() or not nouvelle.isprintable():
        raise HTTPException(400, "Clé illisible : recopie-la depuis les réglages d'OpenPlaud.")
    try:
        url = client.lire_url(body.url)
        await client.verifier_adresse(url)
    except client.ErreurPlaud as e:
        raise HTTPException(400, str(e)) from e
    c = await taches.connecteur(db)
    if not nouvelle:
        if c is None or not c.cle_chiffree:
            raise HTTPException(400, "Saisis la clé d'API créée dans OpenPlaud.")
        if c.url != url:
            raise HTTPException(400, "Nouvelle adresse : ressaisis la clé, l'ancienne n'est pas envoyée à un autre serveur.")
    if c is None:
        c = PlaudConnecteur(url=url)
        db.add(c)
    c.url, c.actif, c.intervalle_minutes = url, body.actif, body.intervalle_minutes
    if nouvelle:
        c.cle_chiffree = crypto.encrypt(nouvelle)
    c.dernier_etat = c.dernier_essai = None
    await db.commit()
    return _reglages_dict(c)


@router.delete("/reglages")
async def oublier(db: AsyncSession = Depends(get_db)) -> dict:
    """Oublie l'adresse et la clé. Les enregistrements déjà reçus et leurs documents restent."""
    c = await taches.connecteur(db)
    if c is not None:
        await db.delete(c)
        await db.commit()
    return {"supprime": c is not None}


@router.post("/reglages/tester")
async def tester(db: AsyncSession = Depends(get_db)) -> dict:
    c = await _connecteur(db)
    try:
        async with taches.ouvrir(c) as p:
            fiches, suite = await p.page()
        ok, c.dernier_etat = True, "ok"
        message = (f"Connexion réussie : au moins {len(fiches)} enregistrements." if suite
                   else f"Connexion réussie : {len(fiches)} enregistrement(s).")
    except (client.ErreurPlaud, crypto.ErreurCrypto) as e:
        ok, message, c.dernier_etat = False, str(e), taches.etat_de(e)
    await db.commit()
    return {"ok": ok, "message": message, **_reglages_dict(c)}


@router.post("/synchroniser", status_code=202)
async def synchroniser(db: AsyncSession = Depends(get_db)) -> dict:
    await _connecteur(db)
    job = await taches.demander_synchro(db)
    await db.commit()
    if job is None:
        raise HTTPException(409, "Une synchronisation est déjà en cours.")
    return {"job_id": job}


# ─── Enregistrements ─────────────────────────────────────────────────────────────────────────────────

@router.get("/enregistrements")
async def lister(q: str = "", limite: int = 50, decalage: int = 0, db: AsyncSession = Depends(get_db)) -> dict:
    """Tous les mots de `q` doivent se trouver dans le titre, le résumé ou la transcription."""
    limite, decalage = max(1, min(limite, 200)), max(0, decalage)
    filtre = [or_(*(col.icontains(mot, autoescape=True) for col in (
        PlaudEnregistrement.titre, PlaudEnregistrement.resume, PlaudEnregistrement.transcription)))
        for mot in q.replace("\0", "").split()[:8]]
    total = (await db.execute(select(func.count()).select_from(PlaudEnregistrement).where(*filtre))).scalar() or 0
    lignes = list((await db.execute(select(PlaudEnregistrement).where(*filtre).order_by(
        PlaudEnregistrement.enregistre_le.desc().nulls_last(), PlaudEnregistrement.created_at.desc())
        .limit(limite).offset(decalage))).scalars())
    a_valider = dict((await db.execute(select(PlaudAction.enregistrement_id, func.count()).where(
        PlaudAction.enregistrement_id.in_([e.id for e in lignes]), PlaudAction.etat == "proposee")
        .group_by(PlaudAction.enregistrement_id))).tuples().all())
    return {"total": total, "enregistrements": [_resume_dict(e, a_valider.get(e.id, 0)) for e in lignes],
            "synchro_en_cours": await taches.en_file(db, taches.SYNCHRO), **_reglages_dict(await taches.connecteur(db))}


@router.get("/enregistrements/{eid}")
async def fiche(eid: str, db: AsyncSession = Depends(get_db)) -> dict:
    return await _fiche_dict(db, await _enregistrement(db, eid))


class _Ecoute(StreamingResponse):
    """Le son relayé. La connexion à OpenPlaud se ferme ICI, une fois la réponse finie ou le lecteur parti : fermée
    dans le générateur, elle l'était par le ramasse-miettes, en pleine lecture (« generator is already running »)."""

    def __init__(self, pile: AsyncExitStack, contenu: AsyncIterator[bytes], **kw) -> None:
        super().__init__(contenu, **kw)
        self._pile = pile

    async def __call__(self, scope, receive, send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            await self._pile.aclose()


@router.get("/enregistrements/{eid}/audio")
async def ecouter(eid: str, request: Request, db: AsyncSession = Depends(get_db)) -> StreamingResponse:
    e, c = await _enregistrement(db, eid), await _connecteur(db)
    ident, portion = e.identifiant, request.headers.get("Range", "")
    pile = AsyncExitStack()
    try:
        p = taches.ouvrir(c)
        await db.close()   # l'écoute peut durer une heure : elle ne garde pas de connexion à la base
        p = await pile.enter_async_context(p)
        rep = await pile.enter_async_context(p.audio(ident, portion if _PORTION.match(portion) else None))
        morceaux = rep.aiter_raw()
        premier = await anext(morceaux, b"")
    except (client.ErreurPlaud, crypto.ErreurCrypto) as err:
        await pile.aclose()
        raise _http(err) from err
    except httpx.HTTPError as err:
        await pile.aclose()
        raise HTTPException(503, "OpenPlaud a coupé la lecture du son.") from err

    async def flux():
        yield premier
        async for morceau in morceaux:
            yield morceau

    genre = rep.headers.get("Content-Type", "").split(";")[0].strip().lower()
    gardes = {k: rep.headers[k] for k in ("Content-Length", "Content-Range", "Accept-Ranges") if k in rep.headers}
    # OpenPlaud annonce « audio/mpeg » pour de l'Ogg : on dit le vrai type, que certains navigateurs exigent.
    if not portion.strip() or portion.strip().startswith("bytes=0-"):
        genre = {"ogg": "audio/ogg", "mp3": "audio/mpeg"}.get(son.genre(premier) or "", genre)
    return _Ecoute(pile, flux(), status_code=rep.status_code,
                   media_type=genre if genre in client.EXTENSIONS else "application/octet-stream",
                   headers={**gardes, "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.post("/enregistrements/{eid}/relire")
async def relire(eid: str, db: AsyncSession = Depends(get_db)) -> dict:
    e, c = await _enregistrement(db, eid), await _connecteur(db)
    cle = e.id
    try:
        async with taches.ouvrir(c) as p:
            await taches.relire(db, p, cle)
    except (client.ErreurPlaud, crypto.ErreurCrypto) as err:
        raise _http(err) from err
    return await _fiche_dict(db, await _enregistrement(db, eid))


@router.post("/enregistrements/{eid}/transcrire", status_code=202)
async def transcrire(eid: str, db: AsyncSession = Depends(get_db)) -> dict:
    """S'il n'y a pas encore de transcription, si elle tourne en boucle (même venue de la source) ou s'il lui manque des passages. Lisible,
    celle de la source n'est jamais remplacée."""
    e = await _enregistrement(db, eid)
    await _connecteur(db)
    refaire = taches.a_refaire(e)
    if e.transcription and not refaire:
        raise HTTPException(409, "Cet enregistrement a déjà sa transcription.")
    if not e.presente:
        raise HTTPException(409, "Le son n'est plus dans OpenPlaud.")
    admin = modeles_externes.acteur_administrateur()
    geco = admin and await destination_en_base() == modeles_externes.DESTINATION_GECO   # le bouton de l'en-tête
    if not geco and not transcription_service.is_enabled():
        raise HTTPException(409, "La transcription locale (Voxtral) n'est pas réglée dans Paramètres.")
    job = await taches.demander_transcription(db, e, geco=geco, secours=admin)
    if job is None:
        raise HTTPException(409, "La transcription est déjà en cours.")
    e.erreur = None
    if not refaire:   # refaite : l'ancien texte et son statut restent jusqu'au nouveau
        e.statut, e.tentatives = "a_transcrire", 0
        e.prochain_essai = taches.maintenant() + taches.DELAI_TRANSCRIPTION
    await db.commit()
    return {"job_id": job}


@router.post("/enregistrements/{eid}/publier")
async def publier(eid: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Demande explicite : remet dans la GED le document qui en a été supprimé."""
    e = await _enregistrement(db, eid)
    if not (e.transcription or e.resume):
        raise HTTPException(409, "Rien à mettre dans la GED pour l'instant : ni transcription, ni résumé.")
    await documents.publier(db, e.id, forcer=True)
    await db.commit()
    return await _fiche_dict(db, await _enregistrement(db, eid))


@router.put("/enregistrements/{eid}/locuteurs")
async def nommer_locuteurs(eid: str, body: LocuteursIn, db: AsyncSession = Depends(get_db)) -> dict:
    """La transcription reste telle quelle : les noms s'appliquent à l'écran, dans la GED et dans le PDF."""
    e = await documents.verrouiller(db, _uuid(eid, "Enregistrement"))
    if e is None:
        raise HTTPException(404, "Enregistrement introuvable")
    try:
        e.locuteurs = locuteurs.valider(body.noms, e.transcription)
    except ValueError as err:
        raise HTTPException(400, str(err)) from err
    await documents.publier(db, e.id, sans_version=True)
    await db.commit()
    return await _fiche_dict(db, await _enregistrement(db, eid))


@router.post("/enregistrements/{eid}/synthese", status_code=202)
async def demander_synthese(eid: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Suit le bouton IA LOCAL | IA GECO : en GECO, la transcription entière part chez GECO."""
    e = await _enregistrement(db, eid)
    if len(e.transcription or "") < synthese.TEXTE_MIN:
        raise HTTPException(409, "Pas assez de texte pour une synthèse : la transcription se lit plus vite.")
    resolu = await modeles_externes.resoudre_modele_interactif(None, "rapport")
    from services import job_worker
    await taches._seul(db)
    if await taches.en_file(db, synthese.SYNTHESE, str(e.id)):
        raise HTTPException(409, "La synthèse est déjà en cours.")
    job = await job_worker.enqueue(db, synthese.SYNTHESE, {
        "enregistrement_id": str(e.id), "cible": e.titre, "model": resolu.nom, **modeles_externes.marque_origine(resolu)})
    await db.commit()
    return {"job_id": job}


@router.get("/enregistrements/{eid}/fiche.pdf")
async def fiche_en_pdf(eid: str, db: AsyncSession = Depends(get_db)) -> Response:
    e = await _enregistrement(db, eid)
    actions = [a.texte for a in await documents.actions_de(db, e.id) if a.etat != "ecartee"]
    import asyncio
    octets = await asyncio.to_thread(fiche_pdf.rendre, e, actions)
    nom = documents.nom_document(e).encode("ascii", "ignore").decode().replace('"', "") or "reunion.pdf"
    return Response(octets, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{nom}"', "Cache-Control": "private, no-store"})


# ─── Actions ─────────────────────────────────────────────────────────────────────────────────────────

async def _action(db: AsyncSession, aid: str) -> PlaudAction:
    """Sous verrou : deux clics se suivent, le second voit ce que le premier a fait."""
    a = (await db.execute(select(PlaudAction).where(PlaudAction.id == _uuid(aid, "Action")).with_for_update()
                          .execution_options(populate_existing=True))).scalar_one_or_none()
    if a is None:
        raise HTTPException(404, "Action introuvable")
    return a


@router.post("/actions/{aid}/tache")
async def creer_tache(aid: str, db: AsyncSession = Depends(get_db), qui=Depends(acces.exiger_utilisateur)) -> dict:
    """La tâche va dans MA liste par défaut. Son identifiant est celui de l'action : rejouer n'en crée pas deux."""
    a = await _action(db, aid)
    if a.etat == "creee":
        return _action_dict(a)
    li = (await db.execute(select(TacheListe).where(TacheListe.utilisateur_id == qui.id, TacheListe.defaut.is_(True))
                           .limit(1))).scalars().first()
    if li is None:
        raise HTTPException(409, "Ajoute d'abord une liste de tâches (Paramètres › Agendas et contacts).")
    compte = await db.get(DavCompte, li.dav_compte_id)
    if compte is None:
        raise HTTPException(409, "Le compte DAV de cette liste a été retiré.")
    e = await db.get(PlaudEnregistrement, a.enregistrement_id)
    d, titre = documents.a_paris(e.enregistre_le), " ".join(a.texte.split())
    lignes = [a.texte] if len(titre) > TITRE_MAX else []
    lignes.append(f"Enregistrement « {e.titre} »" + (f" du {d:%d/%m/%Y}" if d else ""))
    origine = acces.origine_http(runtime_config.effective("oidc_redirect_uri") or "")
    if origine and e.document_id:
        lignes.append(f"{origine}/ged?doc={e.document_id}")
    try:
        await creation.creer(db, li, compte, titre=titre if len(titre) <= TITRE_MAX else titre[:TITRE_MAX - 1] + "…",
                             description="\n".join(lignes), uid=f"plaud-{a.id}@matotheque")
    except carnet.ConflitDav:
        pass   # déjà sur le serveur : la prochaine synchronisation des tâches l'apportera
    except ErreurDav as err:
        raise HTTPException(502, str(err)) from err
    a.etat = "creee"
    await db.commit()
    log.info("Action PLAUD devenue tâche", action=str(a.id))
    return _action_dict(a)


@router.put("/actions/{aid}/ecartee")
async def ecarter(aid: str, body: EcarteeIn, db: AsyncSession = Depends(get_db)) -> dict:
    """Le document de la GED suivra à sa prochaine mise à jour : pas une nouvelle version par action écartée."""
    a = await _action(db, aid)
    if a.etat == "creee":
        raise HTTPException(409, "La tâche existe déjà : supprime-la depuis l'écran Tâches.")
    a.etat = "ecartee" if body.ecartee else "proposee"
    await db.commit()
    return _action_dict(a)
