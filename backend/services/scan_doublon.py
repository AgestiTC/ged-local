"""
Doublon de re-scan — « ce papier est-il déjà rangé ? » (plan scans, phase 4)
===========================================================================
Deux scans du même papier n'ont jamais la même empreinte SHA-256 (bruit du capteur, cadrage) :
la détection des copies exactes (`documents.doublon_de`) ne les voit pas. On compare donc les
TEXTES OCR, en deux temps :

1. **candidats** (PostgreSQL) : les documents qui contiennent les mêmes jetons distinctifs que le
   scan — numéros de 5 chiffres et plus (n° de facture, de client, IBAN…), sinon ses mots les plus
   longs — par l'index plein texte (`documents.tsv`, GIN). Aucune relecture des 56 000 textes ;
2. **ressemblance** (pur, testable) : mots en commun ET nombres en commun. Les mots seuls ne
   suffisent pas — deux factures EDF de mois différents partagent presque tout leur texte ; ce
   sont leurs nombres (références, montants, dates) qui les distinguent.

Le résultat est une INFORMATION sur la carte du scan (« déjà rangé dans … »), jamais une
suppression : l'utilisateur décide. Un doublon probable n'entre pas dans « Valider les
propositions sûres ».
"""
from __future__ import annotations

import re
import unicodedata
from typing import Awaitable, Callable

from logger import get_logger

log = get_logger(__name__)

SEUIL_DOUBLON = 0.8          # au-delà : « ce papier semble déjà rangé »
TEXTE_COMPARE_MAX = 20_000   # caractères comparés (le début d'un papier suffit à le reconnaître)
CANDIDATS_MAX = 20
JETONS_MAX = 3
NOMBRE_MIN_CHIFFRES = 5
MOT_MIN_LETTRES = 8

#: (jetons, ids à exclure) → [(document_id, nom, chemin, texte)]. Injectable (tests sans PostgreSQL).
Chercheur = Callable[[list[str], list[str]], Awaitable[list[tuple[str, str, str, str]]]]


# ─── Ressemblance (pur) ────────────────────────────────────────────────────────────────

def _normaliser(texte: str) -> str:
    t = unicodedata.normalize("NFKD", (texte or "")[:TEXTE_COMPARE_MAX]).encode("ascii", "ignore").decode()
    return t.lower()


def _mots(texte: str) -> set[str]:
    return set(re.findall(r"[a-z]{3,}", _normaliser(texte)))


def _nombres(texte: str) -> set[str]:
    """Nombres d'au moins 2 chiffres, séparateurs internes retirés (`84,20` → `8420`)."""
    t = re.sub(r"(?<=\d)[ .,](?=\d)", "", _normaliser(texte))
    return set(re.findall(r"\d{2,}", t))


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 0.0
    return len(a & b) / len(a | b)


def similarite(a: str, b: str) -> float:
    """
    0 à 1. Moyenne des mots en commun et des nombres en commun (Jaccard). Sans nombre d'un côté
    ni de l'autre, seuls les mots comptent — mais plafonnés à 0,75 : un texte sans aucune référence
    ne suffit pas à affirmer que c'est le même papier.
    """
    mots = _jaccard(_mots(a), _mots(b))
    na, nb = _nombres(a), _nombres(b)
    if not na and not nb:
        return round(min(mots, 0.75), 3)
    return round((mots + _jaccard(na, nb)) / 2, 3)


def jetons_distinctifs(texte: str) -> list[str]:
    """
    De quoi retrouver des candidats par l'index plein texte : les plus longs numéros (≥ 5 chiffres),
    sinon les mots les plus longs (≥ 8 lettres). Au plus `JETONS_MAX`, du plus long au plus court.
    """
    t = _normaliser(texte)
    nombres = sorted({n for n in re.findall(r"\d+", t) if len(n) >= NOMBRE_MIN_CHIFFRES}, key=lambda n: (-len(n), n))
    if nombres:
        return nombres[:JETONS_MAX]
    mots = sorted({m for m in re.findall(r"[a-z]+", t) if len(m) >= MOT_MIN_LETTRES}, key=lambda m: (-len(m), m))
    return mots[:JETONS_MAX]


def meilleur_doublon(texte: str, candidats: list[tuple[str, str, str, str]],
                     seuil: float = SEUIL_DOUBLON) -> dict | None:
    """Le candidat le plus ressemblant, s'il atteint le seuil ; None sinon. PURE."""
    meilleur: dict | None = None
    for doc_id, nom, chemin, autre in candidats:
        s = similarite(texte, autre or "")
        if s >= seuil and (meilleur is None or s > meilleur["similarite"]):
            meilleur = {"document_id": str(doc_id), "nom": nom, "chemin": chemin, "similarite": s}
    return meilleur


# ─── Candidats (PostgreSQL) ────────────────────────────────────────────────────────────

def chercheur_postgres(db) -> Chercheur:
    """
    Candidats par l'index plein texte `documents.tsv` : UN jeton suffit (OU), les plus riches en
    jetons d'abord — l'OCR d'un re-scan lit parfois mal un numéro, un ET le rendrait introuvable.
    Les jetons ne contiennent que `[a-z0-9]` (cf. `jetons_distinctifs`) : sûrs pour `to_tsquery`.
    """
    from sqlalchemy import text

    async def chercher_candidats(jetons: list[str], exclus: list[str]) -> list[tuple[str, str, str, str]]:
        jetons = [j for j in jetons if re.fullmatch(r"[a-z0-9]+", j)]
        if not jetons:
            return []
        rows = (await db.execute(text(
            "SELECT id::text, nom, chemin, LEFT(texte_extrait, :n) FROM documents, "
            "to_tsquery('french', :q) AS q "
            "WHERE tsv @@ q AND doublon_de IS NULL AND NOT (id::text = ANY(:exclus)) "
            "ORDER BY ts_rank(tsv, q) DESC LIMIT :lim"),
            {"q": " | ".join(jetons), "exclus": exclus, "n": TEXTE_COMPARE_MAX, "lim": CANDIDATS_MAX})).all()
        return [tuple(r) for r in rows]

    return chercher_candidats


async def chercher(db, document, *, chercheur: Chercheur | None = None) -> dict | None:
    """
    Le document déjà présent qui ressemble le plus à `document` (le texte du scan), ou None.
    Sans PostgreSQL et sans `chercheur` injecté : rien (l'index plein texte n'existe pas).
    """
    texte = (document.texte_extrait or "").strip() if document else ""
    if not texte:
        return None
    if chercheur is None:
        if not db.bind.dialect.name.startswith("postgres"):
            return None
        chercheur = chercheur_postgres(db)
    candidats = await chercheur(jetons_distinctifs(texte), [str(document.id)])
    trouve = meilleur_doublon(texte, candidats)
    if trouve:
        log.info("Scan — papier déjà présent", document=str(document.id), semblable=trouve["document_id"],
                 similarite=trouve["similarite"])
    return trouve
