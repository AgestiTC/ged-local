"""
Menus fermés par personne — lecture et écriture en base (plan docs/plan-menus-par-personne.md, étape 2)
=====================================================================================================
La règle (quel chemin relève de quel module, qui peut être réglé) est dans `services/modules_acces.py` ;
ici, seulement la table `acces_modules_fermes`. Le contrôle d'accès lit les fermetures avec la session
(et les garde dans son cache de 5 s) ; un administrateur n'en a jamais : on ne les lit même pas.
"""
from __future__ import annotations

import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.acces import AccesModuleFerme
from services import modules_acces


async def lire(db: AsyncSession, utilisateur_id: uuid.UUID, role: str) -> frozenset[str]:
    """Modules fermés à cette personne, limités à ce que son rôle permet de fermer (D3)."""
    fermables = modules_acces.fermables(role)
    if not fermables:
        return frozenset()
    lignes = (await db.execute(select(AccesModuleFerme.module)
                               .where(AccesModuleFerme.utilisateur_id == utilisateur_id))).scalars().all()
    return frozenset(m for m in lignes if m in fermables)


async def par_personne(db: AsyncSession, roles: dict[uuid.UUID, str]) -> dict[uuid.UUID, frozenset[str]]:
    """Modules fermés de plusieurs personnes en UNE requête (liste des personnes), même filtre que `lire`."""
    lignes = (await db.execute(select(AccesModuleFerme.utilisateur_id, AccesModuleFerme.module))).all()
    par: dict[uuid.UUID, set[str]] = {}
    for uid, mid in lignes:
        if uid in roles and mid in modules_acces.fermables(roles[uid]):
            par.setdefault(uid, set()).add(mid)
    return {uid: frozenset(ms) for uid, ms in par.items()}


async def remplacer(db: AsyncSession, utilisateur_id: uuid.UUID, voulus: frozenset[str],
                    auteur: str | None) -> tuple[list[str], list[str]]:
    """
    Fixe la liste des modules fermés (sans commit). Rend `(fermés à l'instant, rouverts)`. L'appelant a
    vérifié que chaque module est fermable pour le rôle de la personne.
    """
    actuels = set((await db.execute(select(AccesModuleFerme.module)
                                    .where(AccesModuleFerme.utilisateur_id == utilisateur_id))).scalars().all())
    a_fermer = sorted(voulus - actuels)
    a_ouvrir = sorted(actuels - voulus)
    if a_ouvrir:
        await db.execute(delete(AccesModuleFerme).where(AccesModuleFerme.utilisateur_id == utilisateur_id,
                                                         AccesModuleFerme.module.in_(a_ouvrir))
                         .execution_options(synchronize_session=False))
    for mid in a_fermer:
        db.add(AccesModuleFerme(utilisateur_id=utilisateur_id, module=mid, cree_par=auteur))
    return a_fermer, a_ouvrir
