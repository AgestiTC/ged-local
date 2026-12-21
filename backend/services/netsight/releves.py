"""
Relevés du NAS — le JSON de NetSight gardé entier, un relevé identique au précédent n'est pas réécrit.
======================================================================================================
Deux chemins pour un relevé : NetSight (`relever`) ou un fichier JSON déposé à la main (`enregistrer(source="import")`,
le repli quand NetSight est arrêté). Les deux passent par `valider` : même forme attendue (`schema` 1).
Les étapes suivantes du plan (arborescence suggérée, droits par groupe) lisent `dernier(db)`.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.netsight import NasReleve, NetsightConnecteur
from services.netsight import client, reglages

SCHEMA = 1
TAILLE_MAX = client.REPONSE_MAX


class ReleveInvalide(ValueError):
    """Le JSON n'est pas un relevé NetSight lisible."""


def valider(d: object) -> dict:
    """Le relevé s'il a la forme attendue, sinon `ReleveInvalide` (message lisible)."""
    if not isinstance(d, dict):
        raise ReleveInvalide("Le fichier n'est pas un objet JSON.")
    if d.get("schema") != SCHEMA:
        raise ReleveInvalide(f"Schéma {d.get('schema')!r} inconnu : Matothèque lit le schéma {SCHEMA} de NetSight ≥ 0.4.217.")
    if not isinstance(d.get("site"), dict) or "id" not in d["site"]:
        raise ReleveInvalide("Relevé sans site : ce n'est pas un export « droits du NAS » de NetSight.")
    if not isinstance(d.get("shares"), list):
        raise ReleveInvalide("Relevé sans liste de partages.")
    for cle in ("comptes", "groupes"):
        if d.get(cle) is not None and not isinstance(d[cle], list):
            raise ReleveInvalide(f"Relevé : « {cle} » devrait être une liste.")
    if not isinstance(d.get("actif"), bool):
        raise ReleveInvalide("Relevé sans indicateur « actif ».")
    return d


def empreinte(d: dict) -> str:
    """SHA-256 du JSON canonique (clés triées) : même contenu → même empreinte, quel que soit l'ordre des clés."""
    return hashlib.sha256(json.dumps(d, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def _date(v: object) -> datetime | None:
    if not isinstance(v, str) or not v:
        return None
    try:
        return datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        return None


async def dernier(db: AsyncSession) -> NasReleve | None:
    return (await db.execute(select(NasReleve).order_by(NasReleve.recu_le.desc(), NasReleve.id.desc()).limit(1))).scalars().first()


async def lister(db: AsyncSession, limite: int = 20) -> list[NasReleve]:
    return list((await db.execute(select(NasReleve).order_by(NasReleve.recu_le.desc(), NasReleve.id.desc())
                                  .limit(max(1, min(limite, 200))))).scalars())


async def enregistrer(db: AsyncSession, donnees: dict, source: str) -> tuple[NasReleve, bool]:
    """Garde le relevé ; rend `(relevé, nouveau)`. Même empreinte que le dernier → on rend le dernier, rien d'écrit."""
    d = valider(donnees)
    e = empreinte(d)
    precedent = await dernier(db)
    if precedent is not None and precedent.empreinte == e:
        return precedent, False
    r = NasReleve(source=source, releve_le=_date(d.get("releve_le")), donnees=d, empreinte=e,
                  hostname=d.get("hostname") if isinstance(d.get("hostname"), str) else None,
                  site_nom=d["site"].get("nom") if isinstance(d["site"].get("nom"), str) else None,
                  actif=d["actif"],
                  nb_comptes=len(d["comptes"]) if d.get("comptes") is not None else None,
                  nb_groupes=len(d["groupes"]) if d.get("groupes") is not None else None,
                  nb_partages=len(d["shares"]))
    db.add(r)
    await db.flush()
    return r, True


def resume(r: NasReleve) -> dict:
    """Ce que l'écran montre d'un relevé — sans les données elles-mêmes."""
    diag = r.donnees.get("diagnostic") if isinstance(r.donnees, dict) else None
    bilan = diag.get("resume") if isinstance(diag, dict) else None   # {alerte, ok, non_mesure} : le diagnostic de NetSight
    return {"id": str(r.id), "source": r.source, "releve_le": r.releve_le.isoformat() if r.releve_le else None,
            "recu_le": r.recu_le.isoformat() if r.recu_le else None, "hostname": r.hostname, "site_nom": r.site_nom,
            "actif": r.actif, "raison": r.donnees.get("raison") if isinstance(r.donnees, dict) else None,
            "nb_comptes": r.nb_comptes, "nb_groupes": r.nb_groupes, "nb_partages": r.nb_partages,
            "nb_alertes": bilan.get("alerte") if isinstance(bilan, dict) else None,
            "empreinte": r.empreinte[:12]}


async def relever(db: AsyncSession, c: NetsightConnecteur) -> tuple[NasReleve, bool]:
    """Lit NetSight maintenant et garde le relevé. Lève `client.ErreurNetsight`, `crypto.ErreurCrypto`, `ReleveInvalide`."""
    async with reglages.ouvrir(c) as n:
        corps = await n.export_droits(c.site_id)
    return await enregistrer(db, corps, "netsight")
