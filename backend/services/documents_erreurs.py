"""
Documents en erreur — le relevé que Paramètres › Maintenance ne donnait pas (28/11/2026).
==========================================================================================
Un document en erreur portait déjà son message (`documents.erreur`), mais seulement sur SA fiche :
352 fichiers du NAS remplis de zéros n'étaient visibles qu'un par un, et la liste a dû être refaite
à la main. Ce service regroupe les erreurs par CAUSE (ce qui dit quoi faire) et par DOSSIER (ce qui
dit où agir), les liste, les exporte, et relance l'analyse d'un groupe une fois la cause traitée.

Les copies (`doublon_de`) sont exclues : leur original porte déjà l'erreur.
"""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.document import Document
from models.job import Job


@dataclass(frozen=True)
class Cause:
    cle: str
    libelle: str
    conseil: str


#: Ordre = ordre d'affichage ; `autre` en dernier. Le classement est fait par `classer`.
CAUSES: tuple[Cause, ...] = (
    Cause("fichier_nul", "Fichier rempli de zéros",
          "Le fichier sur le NAS ne contient que des octets nuls : son contenu est perdu à cet endroit. "
          "Le restaurer depuis une sauvegarde du NAS (Hyper Backup, disque USB), puis « Relancer »."),
    Cause("menace", "Menace détectée par l'antivirus",
          "Le fichier a été refusé à l'indexation. Vérifier le fichier (ou le supprimer) sur le NAS."),
    Cause("boucle", "Transcription en boucle",
          "L'IA a répété le même passage au lieu de transcrire : le texte a été refusé. Écouter le fichier (son "
          "faible, musique, long silence ?), puis « Relancer » ; si l'erreur revient, cette IA n'y arrive pas."),
    Cause("delai", "Délai dépassé",
          "Tika (ou l'IA) n'a pas répondu à temps — souvent un gros fichier ou un service surchargé. "
          "« Relancer » quand la file de tâches est calme."),
    Cause("injoignable", "Service injoignable",
          "Tika, l'IA ou le NAS ne répondait pas au moment de l'analyse. « Relancer » une fois le service revenu."),
    Cause("introuvable", "Fichier introuvable",
          "Le fichier a été déplacé ou supprimé depuis son indexation. Une synchronisation de la source le retirera."),
    Cause("refus", "Fichier refusé par l'extraction",
          "Tika a renvoyé une erreur sur ce fichier : souvent un fichier corrompu, chiffré ou d'un format "
          "mal pris en charge. Ouvrir le fichier pour vérifier ; « Relancer » ne change rien s'il est abîmé."),
    Cause("sans_message", "Erreur sans message",
          "L'échec n'a pas laissé d'explication (anciens traitements). « Relancer » pour obtenir un message à jour."),
    Cause("autre", "Autre erreur", "Voir le message de chaque document."),
)
_PAR_CLE = {c.cle: c for c in CAUSES}


def classer(erreur: str | None) -> str:
    """Cause d'un message d'erreur. Fonction PURE : l'ordre des tests compte (le plus précis d'abord)."""
    m = (erreur or "").strip()
    if not m:
        return "sans_message"
    bas = m.lower()
    if m.startswith("Fichier vide"):
        return "fichier_nul"
    if "antivirus" in bas or "menace" in bas:
        return "menace"
    if m.startswith("Transcription en boucle"):
        return "boucle"
    if "timeout" in bas or "délai" in bas or "timed out" in bas:
        return "delai"
    if "connecterror" in bas or "injoignable" in bas or "connection refused" in bas:
        return "injoignable"
    if "no such file" in bas or "introuvable" in bas or "not found" in bas or "notfound" in bas \
            or "object_name_not_found" in bas:
        return "introuvable"
    if "httpstatuserror" in bas or "status code" in bas or "tika" in bas:
        return "refus"
    return "autre"


def racine(chemin: str) -> str:
    """Partage + premier dossier, pour regrouper lisiblement : `smb://hôte/home/[01.Agesti]/N26/x.pdf`
    → `home/[01.Agesti]`. Un chemin cloud garde son schéma (`gdrive:/…`)."""
    c = (chemin or "").replace("\\", "/")
    if "://" in c:
        schema, reste = c.split("://", 1)
        morceaux = [p for p in reste.split("/") if p]
        if schema == "smb" and len(morceaux) > 1:
            morceaux = morceaux[1:]                 # l'hôte n'apprend rien : un seul NAS
        else:
            morceaux = [schema + ":"] + morceaux
    else:
        morceaux = [p for p in c.split("/") if p]
    dossiers = morceaux[:-1]                        # le dernier élément est le fichier
    return "/".join(dossiers[:2]) or "(racine)"


async def _lignes(db: AsyncSession, cause: str | None = None, dossier: str | None = None) -> list:
    """Les documents en erreur, filtrés en Python : quelques centaines de lignes au plus, et le classement
    reste UNE fonction (`classer`) plutôt qu'un CASE SQL à tenir synchrone."""
    lignes = (await db.execute(
        select(Document.id, Document.nom, Document.chemin, Document.erreur, Document.taille_octets,
               Document.updated_at)
        .where(Document.statut == "error", Document.doublon_de.is_(None))
        .order_by(Document.chemin)
    )).all()
    if cause:
        lignes = [r for r in lignes if classer(r.erreur) == cause]
    if dossier:
        lignes = [r for r in lignes if racine(r.chemin) == dossier]
    return lignes


async def resume(db: AsyncSession) -> dict:
    """Nombre d'erreurs par cause, et pour chaque cause les dossiers touchés (les plus nombreux d'abord)."""
    groupes: dict[str, dict[str, int]] = {}
    for r in await _lignes(db):
        par_dossier = groupes.setdefault(classer(r.erreur), {})
        d = racine(r.chemin)
        par_dossier[d] = par_dossier.get(d, 0) + 1
    causes = []
    for c in CAUSES:
        if c.cle not in groupes:
            continue
        dossiers = sorted(groupes[c.cle].items(), key=lambda kv: (-kv[1], kv[0]))
        causes.append({"cle": c.cle, "libelle": c.libelle, "conseil": c.conseil,
                       "nombre": sum(n for _, n in dossiers),
                       "dossiers": [{"dossier": d, "nombre": n} for d, n in dossiers]})
    return {"total": sum(c["nombre"] for c in causes), "causes": causes}


async def lister(db: AsyncSession, cause: str | None, dossier: str | None, offset: int, limit: int) -> dict:
    lignes = await _lignes(db, cause, dossier)
    return {"total": len(lignes), "items": [
        {"id": str(r.id), "nom": r.nom, "chemin": r.chemin, "erreur": r.erreur, "cause": classer(r.erreur),
         "taille_octets": r.taille_octets, "maj": r.updated_at.isoformat() if r.updated_at else None}
        for r in lignes[offset:offset + limit]]}


async def exporter_csv(db: AsyncSession, cause: str | None, dossier: str | None) -> str:
    """CSV au point-virgule avec BOM : s'ouvre tel quel dans Excel, accents compris."""
    tampon = io.StringIO()
    tampon.write("﻿")
    w = csv.writer(tampon, delimiter=";")
    w.writerow(["Cause", "Dossier", "Fichier", "Chemin complet", "Taille (octets)", "Message", "Id Matothèque"])
    for r in await _lignes(db, cause, dossier):
        w.writerow([_PAR_CLE[classer(r.erreur)].libelle, racine(r.chemin), r.nom, r.chemin,
                    r.taille_octets if r.taille_octets is not None else "", (r.erreur or "")[:500], str(r.id)])
    return tampon.getvalue()


async def relancer(db: AsyncSession, cause: str | None, dossier: str | None) -> dict:
    """Remet en file l'analyse de contenu (`ia_contenu`, comme « Analyser » sur une fiche) des documents
    du groupe, sauf ceux déjà en file. Sans commit : c'est la route qui valide."""
    from services import job_worker

    en_file = set((await db.execute(
        select(Job.document_id).where(Job.type.in_(("ia_contenu", "analyze")),
                                      Job.statut.in_(("pending", "running")), Job.document_id.isnot(None))
    )).scalars().all())
    groupe = await _lignes(db, cause, dossier)
    a_relancer = [r for r in groupe if r.id not in en_file]
    for r in a_relancer:
        await job_worker.enqueue(db, "ia_contenu", {"document_id": str(r.id), "cible": r.nom,
                                                    "origine": "documents_en_erreur"}, document_id=r.id)
    return {"relances": len(a_relancer), "deja_en_file": len(groupe) - len(a_relancer)}
