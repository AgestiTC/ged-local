"""
Date, lieu et évènement DANS LA GED (plan docs/plan-metadonnees-en-masse.md, étape 6, 21/12/2026)
==================================================================================================
Les filtres « Année » et « Lieu », ce que les fiches affichent, et la recherche par mots (« Quiberon 2019 »).

Partout sauf sur la fiche, seules les valeurs CONNUES comptent (`posee` : écrites par l'appareil, validées ou
saisies). Une proposition non validée n'est pas un fait : elle ne filtre pas et ne se cherche pas.
"""
from __future__ import annotations

import re
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from sqlalchemy import ColumnElement, extract, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from models.document_infos import DocumentInfos as I

# ─── La recherche par mots ────────────────────────────────────────────────────────────────────────
#: Sans accents, sans tiret ni apostrophe, des deux côtés : « hyeres » trouve Hyères, « saint malo » Saint-Malo.
_AVEC, _SANS = "àâäáãåçéèêëíìîïñóòôöõúùûüýÿ-'’", "aaaaaaceeeeiiiinooooouuuuyy   "
_TRADUCTION = str.maketrans(_AVEC, _SANS)

#: ⚠️ Au caractère près l'expression de l'index `idx_documents_infos_mots` (migration 0027) : si elle change, il
#: faut une nouvelle migration, sinon chaque recherche relit toute la table.
MOTS_SQL = (
    "to_tsvector('french', replace(translate(lower("
    "CASE WHEN lieu_etat = 'posee' THEN coalesce(lieu_valeur, '') || ' ' || coalesce(lieu_pays, '') ELSE '' END || ' ' || "
    "CASE WHEN evenement_etat = 'posee' THEN coalesce(evenement_valeur, '') ELSE '' END || ' ' || "
    "CASE WHEN date_etat = 'posee' AND date_valeur IS NOT NULL "
    "THEN CAST(CAST(extract(year FROM date_valeur) AS integer) AS text) ELSE '' END"
    f"), '{_AVEC.replace(chr(39), chr(39) * 2)}', '{_SANS}'), 'œ', 'oe'))"
)

#: « photos de Quiberon » : ces mots disent quoi montrer, pas où ni quand.
_GENERIQUES = frozenset({"photo", "photos", "image", "images", "video", "videos", "cliche", "cliches"})


def mots_cherches(q: str) -> str | None:
    """La requête, prête pour `MOTS_SQL`. None s'il ne reste qu'une année ou rien : « 2019 » seul rendrait des
    milliers de photos au milieu des documents, et le filtre « Année » fait mieux."""
    mots = [m for m in re.findall(r"\w+", q.lower().translate(_TRADUCTION).replace("œ", "oe")) if m not in _GENERIQUES]
    return " ".join(mots) if any(not m.isdigit() for m in mots) else None


async def chercher(db: AsyncSession, q: str, limit: int, filtre: str, params: dict) -> list[uuid.UUID]:
    """Le seul moyen de trouver par ses mots une photo cataloguée, qui n'a ni texte ni fiche IA. Tous les mots exigés ;
    les plus récentes d'abord. PostgreSQL seulement. `filtre` : la suite du WHERE (`search_service._filtre_sql`)."""
    if not (mots := mots_cherches(q)):
        return []
    return list((await db.execute(text(f"""
        SELECT i.document_id
        FROM documents_infos i JOIN documents d ON d.id = i.document_id
        WHERE {MOTS_SQL} @@ plainto_tsquery('french', :q)
          AND d.doublon_de IS NULL AND d.statut <> 'absent'{filtre}
        ORDER BY i.date_valeur DESC NULLS LAST, i.document_id
        LIMIT :limit
    """), {"q": mots, "limit": limit, **params})).scalars())


# ─── Les filtres ──────────────────────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class FiltreInfos:
    annee: int | None = None
    lieu: str | None = None
    pays: str | None = None        # deux communes peuvent porter le même nom

    def __bool__(self) -> bool:
        return self.annee is not None or bool(self.lieu)

    def conditions(self) -> list[ColumnElement[bool]]:
        c: list[ColumnElement[bool]] = []
        if self.annee is not None:
            c += [I.date_etat == "posee", I.date_valeur.between(date(self.annee, 1, 1), date(self.annee, 12, 31))]
        if self.lieu:
            c += [I.lieu_etat == "posee", I.lieu_valeur == self.lieu]
            if self.pays:
                c.append(I.lieu_pays == self.pays)
        return c

    def sql(self, colonne: str) -> tuple[str, dict]:
        """Les mêmes conditions pour les requêtes écrites en SQL (services/search_service.py)."""
        c, p = [], {}
        if self.annee is not None:
            c.append("fi.date_etat = 'posee' AND fi.date_valeur BETWEEN :f_du AND :f_au")
            p |= {"f_du": date(self.annee, 1, 1), "f_au": date(self.annee, 12, 31)}
        if self.lieu:
            c.append("fi.lieu_etat = 'posee' AND fi.lieu_valeur = :f_lieu")
            p["f_lieu"] = self.lieu
            if self.pays:
                c.append("fi.lieu_pays = :f_pays")
                p["f_pays"] = self.pays
        return f"{colonne} IN (SELECT fi.document_id FROM documents_infos fi WHERE {' AND '.join(c)})", p


async def choix(db: AsyncSession, filtre: FiltreInfos) -> dict:
    """Ce que proposent les deux listes, chacune comptée avec le choix fait dans l'autre."""
    annee = extract("year", I.date_valeur)
    annees = (await db.execute(
        select(annee, func.count()).where(I.date_etat == "posee", I.date_valeur.is_not(None),
                                          *FiltreInfos(lieu=filtre.lieu, pays=filtre.pays).conditions())
        .group_by(annee).order_by(annee.desc()))).all()
    lieux = (await db.execute(
        select(I.lieu_valeur, I.lieu_pays, func.count())
        .where(I.lieu_etat == "posee", I.lieu_valeur.is_not(None), *FiltreInfos(annee=filtre.annee).conditions())
        .group_by(I.lieu_valeur, I.lieu_pays))).all()
    return {"annees": [{"annee": int(a), "nb": n} for a, n in annees],
            "lieux": [{"lieu": v, "pays": p, "nb": n} for v, p, n in lieux]}


# ─── L'affichage ──────────────────────────────────────────────────────────────────────────────────
def connues(i: I) -> dict | None:
    """Pour une carte : les valeurs connues seulement."""
    d = {}
    if i.date_etat == "posee" and i.date_valeur:
        d |= {"date": i.date_valeur.isoformat(), "precision": i.date_precision}
    if i.lieu_etat == "posee" and i.lieu_valeur:
        d |= {"lieu": i.lieu_valeur, "pays": i.lieu_pays}
    if i.evenement_etat == "posee" and i.evenement_valeur:
        d["evenement"] = i.evenement_valeur
    return d or None


async def connues_pour(db: AsyncSession, ids: Iterable[uuid.UUID]) -> dict[str, dict]:
    ids = list(ids)
    if not ids:
        return {}
    lignes = (await db.execute(select(I).where(I.document_id.in_(ids)))).scalars()
    return {str(i.document_id): d for i in lignes if (d := connues(i))}


async def pour_fiche(db: AsyncSession, document_id: uuid.UUID) -> dict | None:
    """Pour la fiche : les propositions aussi, dites comme telles, et la position de l'appareil (décision D3)."""
    i = await db.get(I, document_id)
    if i is None:
        return None
    visible = {"posee", "proposee", "a_verifier"}
    d: dict = {}
    if i.date_valeur and i.date_etat in visible:
        d["date"] = {"valeur": i.date_valeur.isoformat(), "precision": i.date_precision, "connue": i.date_etat == "posee"}
    if i.lieu_valeur and i.lieu_etat in visible:
        d["lieu"] = {"valeur": i.lieu_valeur, "pays": i.lieu_pays, "connue": i.lieu_etat == "posee"}
    if i.evenement_valeur and i.evenement_etat in visible:
        d["evenement"] = {"valeur": i.evenement_valeur, "connue": i.evenement_etat == "posee"}
    if i.latitude is not None and i.longitude is not None:
        d["position"] = [i.latitude, i.longitude]
    return d or None
