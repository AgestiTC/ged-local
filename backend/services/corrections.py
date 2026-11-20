"""
Corrections de métadonnées faites à la main (plan prompts + RAG, étape B7)
==========================================================================
Une catégorie, des étiquettes, un résumé… corrigés par l'utilisateur sur la fiche d'un document
sont **marqués** (`metadonnees_ia.champs_manuels`) et ne sont plus écrasés :
  - ni par un nouvel enrichissement (« Relancer l'IA », rattrapage de nuit, lots IA) ;
  - ni par une nouvelle version du fichier (la fiche IA est refaite, les corrections restent) ;
  - ni par une règle de classement d'emplacement (posée avant l'IA).

La catégorie garde aussi son drapeau historique `categorie_manuelle` (A3a, regroupement sur la liste
fermée) : les deux sont tenus d'accord ici, nulle part ailleurs.

Les corrections servent en plus d'**exemples** à l'enrichissement : quelques documents proches
(même dossier d'abord) dont l'utilisateur a corrigé la catégorie sont montrés à l'IA, via le prompt
`enrichissement.exemples` du registre (modifiable dans Paramètres › Prompts système).
"""
from __future__ import annotations

import posixpath
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger
from models.document import Document
from models.metadata import MetadonneeIA

log = get_logger(__name__)

#: Champs de la fiche IA qu'une correction protège.
CHAMPS: tuple[str, ...] = ("categorie", "sous_categorie", "tags", "resume", "mots_cles", "entites",
                           "niveau_confidentialite")

NB_EXEMPLES = 3          # exemples montrés à l'IA par document
EXEMPLES_LUS = 300       # corrections examinées (les plus récentes) pour choisir les plus proches


def manuels(meta: MetadonneeIA | None) -> set[str]:
    """Champs corrigés à la main (la catégorie compte aussi par son drapeau historique)."""
    if meta is None:
        return set()
    champs = set(meta.champs_manuels or [])
    if meta.categorie_manuelle:
        champs.add("categorie")
    return champs & set(CHAMPS)


def marquer(meta: MetadonneeIA, champs: set[str] | list[str]) -> None:
    """Marque des champs comme corrigés à la main (et date la correction)."""
    nouveaux = set(champs) & set(CHAMPS)
    if nouveaux:
        _poser(meta, manuels(meta) | nouveaux)
        meta.corrige_le = datetime.now(timezone.utc)


def rendre_a_ia(meta: MetadonneeIA, champs: set[str] | list[str]) -> None:
    """Rend des champs à l'IA : leur valeur reste, le prochain enrichissement pourra la remplacer."""
    _poser(meta, manuels(meta) - set(champs))


def _poser(meta: MetadonneeIA, champs: set[str]) -> None:
    meta.champs_manuels = [c for c in CHAMPS if c in champs]   # ordre stable
    meta.categorie_manuelle = "categorie" in champs


def valeurs_a_ecrire(meta: MetadonneeIA | None, proposees: dict) -> dict:
    """Valeurs d'un enrichissement à écrire : celles de l'IA, sauf pour les champs corrigés à la main
    (la valeur de l'utilisateur reste). `categorie_origine` suit la catégorie. Fonction pure."""
    garder = manuels(meta)
    sortie = dict(proposees)
    for champ in garder:
        if champ in sortie:
            sortie[champ] = getattr(meta, champ)
    if "categorie" in garder and "categorie_origine" in sortie:
        sortie["categorie_origine"] = meta.categorie_origine
    return sortie


def instantane(meta: MetadonneeIA | None) -> dict | None:
    """Ce qu'il faut garder d'une fiche qu'on va supprimer (nouvelle version du fichier) : les champs
    corrigés à la main, leur marque et sa date. None si rien n'a été corrigé."""
    champs = manuels(meta)
    if not champs:
        return None
    valeurs = {c: getattr(meta, c) for c in champs}
    if "categorie" in champs:
        valeurs["categorie_origine"] = meta.categorie_origine
    return {"champs": champs, "valeurs": valeurs, "corrige_le": meta.corrige_le}


def reposer(document_id, garde: dict) -> MetadonneeIA:
    """Fiche IA réduite aux seules corrections, à ajouter après suppression de l'ancienne."""
    valeurs = dict(garde["valeurs"])
    if "entites" in valeurs and not isinstance(valeurs["entites"], dict):
        valeurs["entites"] = {}   # jamais le JSON `null` : le déclencheur de recherche le refuse
    meta = MetadonneeIA(document_id=document_id, **{"niveau_confidentialite": "normal", **valeurs})
    _poser(meta, garde["champs"])
    meta.corrige_le = garde.get("corrige_le")
    return meta


# ─── Exemples pour l'enrichissement ──────────────────────────────────────────────────────────────

def _dossier(chemin: str | None) -> list[str]:
    return posixpath.dirname((chemin or "").replace("\\", "/")).split("/")


def choisir_exemples(chemin: str | None, extension: str | None, corrections: list[dict],
                     nb: int = NB_EXEMPLES) -> list[dict]:
    """Les corrections les plus proches du document : plus long dossier commun (même dossier en tête),
    puis même extension ; à égalité, la plus récente (= ordre reçu). Fonction pure."""
    dossier = _dossier(chemin)
    ext = (extension or "").lower()

    def proximite(c: dict) -> tuple[int, int]:
        commun = 0
        for a, b in zip(dossier, _dossier(c.get("chemin"))):
            if a != b:
                break
            commun += 1
        return commun, int(bool(ext) and (c.get("extension") or "").lower() == ext)

    ordonnees = sorted(enumerate(corrections), key=lambda ic: (-proximite(ic[1])[0], -proximite(ic[1])[1], ic[0]))
    return [c for _, c in ordonnees[:nb]]


def formater_exemples(exemples: list[dict]) -> str:
    """Une ligne par exemple : nom du fichier → catégorie (sous-catégorie) ; étiquettes. Fonction pure."""
    lignes = []
    for e in exemples:
        cat = e["categorie"] + (f" ({e['sous_categorie']})" if e.get("sous_categorie") else "")
        ligne = f"- « {e['nom']} » → catégorie : {cat}"
        if e.get("tags"):
            ligne += f" ; étiquettes : {', '.join(e['tags'][:8])}"
        lignes.append(ligne)
    return "\n".join(lignes)


async def exemples_pour(db: AsyncSession, doc: Document) -> str:
    """Bloc d'exemples à ajouter au prompt d'enrichissement de `doc` ('' s'il n'y a aucune correction).
    Ne lève jamais : sans exemples, l'enrichissement se fait comme avant."""
    try:
        lignes = (await db.execute(
            select(Document.nom, Document.chemin, Document.extension, MetadonneeIA.categorie,
                   MetadonneeIA.sous_categorie, MetadonneeIA.tags, MetadonneeIA.champs_manuels)
            .join(MetadonneeIA, MetadonneeIA.document_id == Document.id)
            .where(MetadonneeIA.categorie_manuelle.is_(True), MetadonneeIA.categorie.isnot(None),
                   Document.id != doc.id)
            .order_by(MetadonneeIA.corrige_le.desc().nulls_last())
            .limit(EXEMPLES_LUS)
        )).all()
    except Exception as exc:  # noqa: BLE001 — les exemples sont un plus, jamais une cause d'échec
        log.warning("Exemples d'enrichissement non lus", doc_id=str(doc.id), erreur=str(exc))
        return ""
    if not lignes:
        return ""
    corrections = [{"nom": n, "chemin": ch, "extension": ext, "categorie": cat,
                    "sous_categorie": sc if "sous_categorie" in (cm or []) else None,
                    "tags": (tags or []) if "tags" in (cm or []) else []}
                   for n, ch, ext, cat, sc, tags, cm in lignes]
    from services import prompts
    return prompts.rendre("enrichissement.exemples",
                          exemples=formater_exemples(choisir_exemples(doc.chemin, doc.extension, corrections)))
