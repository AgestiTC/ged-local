"""
Plan GED-dossiers, lot 3 — la PROPOSITION : depuis un document ou un jalon, les ressources et
épisodes des Dossiers qui parlent du même sujet.

Rien ne se lance tout seul : ces fonctions ne sont appelées que sur un clic (« Proposer… »),
elles ne lisent aucun flux et ne diffusent rien. Elles réutilisent l'index des lots 1 et 2 :
une requête = un texte court tiré du document ou du jalon, passé aux mêmes recherches que la
barre de la GED, avec le même filtre de pertinence.
"""
from __future__ import annotations

import re
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger
from models.document import Document
from models.jalon import Jalon
from models.metadata import MetadonneeIA
from services import episodes_ged, pertinence, ressources_ged

log = get_logger(__name__)

LIMITE = 5
# Une proposition part d'un TEXTE (le sujet d'un document, d'un jalon), pas d'une requête tapée :
# le seuil absolu de la recherche (0,72) n'y tient pas. Mesuré sur PostgreSQL : « Préparer la chambre
# de bébé » + son détail met l'épisode « Aménager la chambre de bébé » à 0,718 (refusé), et le titre
# seul met TOUS les épisodes « bébé » au-dessus de 0,73 (trop large). D'où un filtre RELATIF : le
# meilleur, et ce qui le suit de près, au-dessus du seuil bas.
MARGE = 5   # points de pertinence (%) sous le meilleur
# Le texte passé à la recherche reste court : un résumé entier noie le sujet, et le cosinus
# d'un long texte contre un titre d'épisode tombe sous le seuil même quand le thème est le bon.
MAX_TEXTE = 400


def _court(s: str | None, n: int) -> str:
    s = re.sub(r"\s+", " ", (s or "")).strip()
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0]


def _nom_lisible(nom: str) -> str:
    """« compte-rendu_echo_T2.pdf » → « compte rendu echo T2 » : le nom porte souvent le sujet."""
    base = nom.rsplit(".", 1)[0] if "." in nom else nom
    return re.sub(r"[_\-.]+", " ", base).strip()


def texte_document(doc: Document, meta: MetadonneeIA | None) -> str:
    """Le sujet du document, en peu de mots : nom, catégorie, tags, puis le début du résumé."""
    morceaux = [_nom_lisible(doc.nom)]
    if meta is not None:
        morceaux += [meta.categorie or "", meta.sous_categorie or ""]
        morceaux += list(meta.tags or [])[:6]
        morceaux.append(_court(meta.resume, 250))
    return _court(" ".join(m for m in morceaux if m), MAX_TEXTE)


def texte_jalon(j: Jalon) -> str:
    return _court(f"{j.titre} {j.detail or ''}", MAX_TEXTE)


def retenir(resultats: list[dict], bas: float) -> list[dict]:
    """
    Filtre d'une proposition, sur une recherche SANS gate (inclure_non_pertinents), déjà classée.
    Avec un cosinus : au-dessus du seuil bas ET à moins de MARGE points du meilleur. Sans cosinus (IA
    locale indisponible) : ce que le gate de la recherche juge pertinent, c'est-à-dire un match par les mots.
    """
    scores = [r["pertinence"] for r in resultats if r.get("pertinence") is not None]
    meilleur = max(scores, default=None)
    garde = [
        r for r in resultats
        if (r.get("pertinence") is not None and r["pertinence"] >= bas * 100 and r["pertinence"] >= meilleur - MARGE)
        or (r.get("pertinence") is None and r.get("pertinent"))
    ]
    return garde[:LIMITE]


async def _chercher(q: str, db: AsyncSession, dossiers: list[uuid.UUID] | None, par_le_sens: bool) -> tuple[list, list, bool]:
    """
    Ressources et épisodes (sans gate), et si la mesure par le sens a eu lieu pour les deux. Sans le sens
    (repli), un seul mot commun suffit : « Préparer la chambre de bébé » doit trouver « Aménager la
    chambre de bébé », que l'exigence de TOUS les mots écarterait.
    """
    m_r: dict = {}
    m_e: dict = {}
    options = {"inclure_non_pertinents": True, "limite": ressources_ged.CANDIDATS, "dossiers": dossiers,
               "par_le_sens": par_le_sens, "un_mot": not par_le_sens}
    # SAVEPOINT : une erreur SQL ne laisse pas la transaction de la requête inutilisable.
    async with db.begin_nested():
        ressources = await ressources_ged.rechercher_ressources(q, db, mesure=m_r, **options)
    async with db.begin_nested():
        episodes = await episodes_ged.rechercher_episodes(q, db, mesure=m_e, **options)
    return ressources, episodes, bool(m_r.get("sens") and m_e.get("sens"))


async def proposer(q: str, db: AsyncSession, *, dossiers: list[uuid.UUID] | None = None,
                   court: str | None = None) -> dict:
    """
    Ressources et épisodes pour le texte `q`. `dossiers` restreint la recherche elle-même (le jalon ne
    propose que ce que SON dossier contient), avant la limite des candidats.

    Si l'IA locale ne répond pas, le repli cherche `court` (nom du document, titre du jalon) par les mots,
    un seul mot commun suffisant : sur le texte de 400 caractères, l'exigence de tous les mots ne laisserait rien.
    """
    if not q.strip():
        return {"requete": q, "par_le_sens": False, "ressources": [], "episodes": []}
    try:
        ressources, episodes, sens = await _chercher(q, db, dossiers, True)
        if not sens and court and court.strip() and court != q:
            ressources, episodes, _ = await _chercher(court, db, dossiers, False)
    except Exception as e:  # noqa: BLE001 — une proposition ne doit jamais casser la fiche
        log.warning("Proposition impossible", erreur=str(e) or type(e).__name__)
        ressources, episodes, sens = [], [], False
    _haut, bas = pertinence.seuils()
    return {"requete": q, "par_le_sens": sens,
            "ressources": retenir(ressources, bas), "episodes": retenir(episodes, bas)}


async def pour_document(db: AsyncSession, document_id: uuid.UUID) -> dict | None:
    doc = await db.get(Document, document_id)
    if doc is None:
        return None
    meta = (await db.execute(
        select(MetadonneeIA).where(MetadonneeIA.document_id == document_id)
    )).scalar_one_or_none()
    return await proposer(texte_document(doc, meta), db, court=_nom_lisible(doc.nom))


async def pour_jalon(db: AsyncSession, jalon_id: uuid.UUID) -> dict | None:
    j = await db.get(Jalon, jalon_id)
    if j is None:
        return None
    famille = await ressources_ged.ids_famille(db, j.dossier_id)
    return await proposer(texte_jalon(j), db, dossiers=famille, court=j.titre)
