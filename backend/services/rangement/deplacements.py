"""
Le SEUL exécutant des déplacements du Rangement (décision d'architecture n° 7) — étape 10.

Règles, chacune pour une raison :
- **Déplacer, jamais supprimer** : un déplacement est un `os.rename` dans le MÊME partage (même
  montage). Entre deux montages (ex. vers l'autre NAS), `rename` échoue : refusé, jamais « copier
  puis effacer » ici.
- **Jamais renommer ET déplacer** : le nom ne change que si la place est prise (`nom_(2)`), ou par un
  renommage sur place validé. La fiche de la GED suit son fichier dans la même transaction que le journal
  (`suivre_fiche`), sinon la synchronisation verrait « supprimé + nouveau » et ré-extrairait le document.
- **Aperçu obligatoire** : un lot n'est que l'aperçu validé ; à l'application, chaque ligne est
  revérifiée sur le disque (source présente, pas un lien, rien hors de l'emplacement).
- **Un seul journal** : `reorg_moves`, origine `rangement`, une ligne par déplacement, écrite et validée
  aussitôt (un arrêt brutal laisse un journal juste). **Annuler un lot désigné** remet en place ce qui
  peut l'être et date l'annulation ; **aucune ligne n'est supprimée** (décision n° 3).
- **Lecture seule respectée** : sur un montage `:ro` (la prod tant que Thomas n'a pas ouvert
  l'écriture), le lot est refusé avant le premier déplacement.
- **Emplacement SMB** (étape 6 du plan « Rangement sur Sources SMB ») : mêmes règles, par une session
  SMB avec le compte de la Source (`deplacements_smb.RangeurSmb`) ; le journal est en `smb://…`.
- **D'un emplacement SMB à un autre** (photos, étape 4 du plan photos) : une proposition dont la destination est une
  URI `smb://` d'un AUTRE emplacement devient une opération « transfert » : copie, contrôle de l'empreinte, puis
  original en quarantaine (`transferts_smb`). C'est la seule exception à « jamais copier puis effacer », et elle
  n'efface rien : l'original reste dans `DOUBLON-MATOTEQUE`.
"""

import asyncio
import errno
import os
import posixpath
import uuid
from datetime import datetime, timezone
from typing import Any

from smb.smb_structs import OperationFailure
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger
from models.plan_classement import PlanLot, PlanProposition
from models.reorg import ReorgMove
from services import audit
from services.rangement.corbeille import CORBEILLE, CORBEILLE_ABSENTE, dossier_corbeille, est_suppression
from services.rangement.deplacements_smb import Coupure, EcritureRefusee, RangeurSmb, nom_libre_sans_casse
from services.rangement.depot import Connu, Depot, Emplacement, chemin_enfant
from services.rangement.erreurs import InventaireRefus, RangementRefuse
from services.rangement.noms_documents_plan import suivre_fiche
from services.rangement.plan import dans_le_dossier, normaliser_sous
from services.rangement.scan import contient
from services.rangement.transferts_smb import (ORIGINE_COPIE, ORIGINE_QUARANTAINE, CopieGardee, TransfertSmb,
                                               est_transfert, retirer_copie)

log = get_logger(__name__)
ORIGINE = "rangement"

__all__ = ["RangementRefuse", "annuler", "apercu", "appliquer", "creer_lot", "nom_libre", "retirer_dossiers_vides"]

#: Ce qu'un dossier « vidé » peut encore contenir sans que ce soit à l'utilisateur : l'index de vignettes
#: que le Synology dépose dans chaque dossier de médias. Il est retiré avec le dossier (DSM le recrée).
RESIDUS = frozenset({"@eadir"})


def nom_libre(nom: str, pris: set[str], est_dossier: bool) -> str:
    """`nom`, ou `nom_(2)`, `nom_(3)`… si la place est prise. L'extension d'un fichier est gardée. PURE."""
    if nom not in pris:
        return nom
    base, ext = (nom, "") if est_dossier else posixpath.splitext(nom)
    n = 2
    while f"{base}_({n}){ext}" in pris:
        n += 1
    return f"{base}_({n}){ext}"


async def apercu(db: AsyncSession, depot: Depot, emp: Emplacement,
                 proposition_ids: list[int] | None = None, sous: str | None = None,
                 origine: str | None = None) -> list[dict]:
    """Ce que ferait un lot : les propositions VALIDÉES (toutes, ou celles désignées), avec leur nom
    final. Calculé dans l'inventaire (l'API ne voit pas le disque) ; revérifié au moment de ranger.
    `proposition_ids` : la sélection cochée — une liste VIDE ne désigne rien (avant le 21/11/2026, elle
    valait « tout », et décocher tout aurait rangé toutes les validées). `sous` : seulement ce dossier.
    `origine` : seulement les propositions de cette origine (`par`, ex. « photos » pour *Rangement › Photos*)."""
    if not (emp.sur_serveur or emp.est_smb):
        raise RangementRefuse("Seul un emplacement du NAS se range depuis le serveur.")
    if proposition_ids is not None and not proposition_ids:
        return []
    try:
        sous = normaliser_sous(sous)
    except ValueError as exc:
        raise RangementRefuse(str(exc)) from exc
    q = select(PlanProposition).where(PlanProposition.emplacement_id == emp.id,
                                      PlanProposition.statut == "validee",
                                      PlanProposition.destination.is_not(None))
    if proposition_ids is not None:
        q = q.where(PlanProposition.id.in_(proposition_ids))
    if origine is not None:
        q = q.where(PlanProposition.par == origine)
    props = [p for p in (await db.execute(q.order_by(PlanProposition.chemin))).scalars().all()
             if dans_le_dossier(p.chemin, sous)]
    deja_pris: dict[str, dict[str, Connu]] = {}
    ops: list[dict] = []
    # SMB ne distingue pas la casse : « Photo.jpg » prend la place de « photo.jpg ».
    libre = nom_libre_sans_casse if emp.est_smb else nom_libre
    arrivees: list[Emplacement] | None = None
    for p in props:
        if _est_smb(p.destination):
            # Vers un AUTRE emplacement (photos, étape 4) : un fichier, copié puis contrôlé.
            if arrivees is None:
                arrivees = [e for e in await depot.emplacements(actifs_seulement=True) if e.est_smb and e.id != emp.id]
            op = await _apercu_transfert(depot, emp, p, arrivees, deja_pris)
            if op is not None:
                ops.append(op)
            continue
        dest_dossier = p.destination.strip("/")
        if p.nouveau_nom:
            # Renommage sur place (titre d'épisode, dossier de série) : le nom VOULU, jamais suffixé « _(2) ».
            if dest_dossier not in deja_pris:
                deja_pris[dest_dossier] = dict(await depot.enfants(emp.id, dest_dossier))
            place = deja_pris[dest_dossier]
            actuel = posixpath.basename(p.chemin)
            if p.nouveau_nom == actuel or (p.nouveau_nom.casefold() in {n.casefold() for n in place}
                                           and p.nouveau_nom.casefold() != actuel.casefold()):
                continue   # déjà fait, ou le nom est pris : on ne l'écrase pas
            place[p.nouveau_nom] = Connu(p.nouveau_nom, p.est_dossier, p.taille, None)
            ops.append({"proposition_id": p.id, "source": p.chemin, "dossier": dest_dossier, "nom": p.nouveau_nom,
                        "renomme": False, "renommage": True, "est_dossier": p.est_dossier, "taille": p.taille,
                        "nom_prevu": None})
            continue
        # Aperçu seulement (24/11/2026) : le nom que l'épisode recevra de « Titres des épisodes (Plex) ».
        # Le lot range sous `nom` ; `nom_prevu` ne sert qu'à l'affichage.
        prevus = dict(p.noms_prevus["noms"]) if p.noms_prevus else {}
        if p.contenu:
            # Pack de série vidé dans sa saison : chaque élément qu'il contient part, sous SON nom.
            if dest_dossier == p.chemin:
                continue
            elements = [(chemin_enfant(p.chemin, nom), nom, c.est_dossier, _taille(c))
                        for nom, c in sorted((await depot.enfants(emp.id, p.chemin)).items())]
        else:
            if est_suppression(dest_dossier):
                # « Supprimer » : dans la corbeille du NAS, sous son dossier d'origine (comme DSM).
                dest_dossier = dossier_corbeille(p.chemin)
            if posixpath.dirname(p.chemin) == dest_dossier:
                continue   # déjà au bon endroit
            if dest_dossier == p.chemin or dest_dossier.startswith(p.chemin + "/"):
                continue   # un dossier ne se range pas dans lui-même
            elements = [(p.chemin, posixpath.basename(p.chemin), p.est_dossier, p.taille)]
        if dest_dossier not in deja_pris:
            deja_pris[dest_dossier] = dict(await depot.enfants(emp.id, dest_dossier))
        place = deja_pris[dest_dossier]
        for source, nom, est_dossier, taille in elements:
            if dest_dossier == source or dest_dossier.startswith(source + "/"):
                continue
            meme = next((c for n, c in place.items() if n.casefold() == nom.casefold()), None)
            if meme is not None and meme.est_dossier == est_dossier and _taille(meme) == taille:
                # Le MÊME élément est déjà là (même nom, même taille) : un doublon, pas un « nom_(2) ».
                # Il reste où il est ; la page Doublons s'en charge (cas d'Outlander, 15/11/2026).
                continue
            final = libre(nom, set(place), est_dossier)
            place[final] = Connu(final, est_dossier, taille, None)
            ops.append({"proposition_id": p.id, "source": source, "dossier": dest_dossier,
                        "nom": final, "renomme": final != nom, "est_dossier": est_dossier, "taille": taille,
                        "nom_prevu": prevus.get(nom), "suppression": est_suppression(p.destination)})
    return ops


def _arrivee(emps: list[Emplacement], uri: str) -> Emplacement | None:
    """L'emplacement (le plus profond) qui contient l'URI `uri`. Comparaison sans casse, comme SMB. PURE."""
    u = uri.rstrip("/").casefold()
    bons = [e for e in emps if u == e.racine.rstrip("/").casefold() or u.startswith(e.racine.rstrip("/").casefold() + "/")]
    return max(bons, key=lambda e: len(e.racine), default=None)


async def _apercu_transfert(depot: Depot, emp: Emplacement, p: PlanProposition, arrivees: list[Emplacement],
                            deja_pris: dict[str, dict[str, Connu]]) -> dict | None:
    if p.est_dossier or not emp.est_smb:
        return None   # seuls des fichiers, et seulement par SMB, changent d'emplacement
    vers = p.destination.rstrip("/")
    a = _arrivee(arrivees, vers)
    if a is None:
        return None   # l'emplacement d'arrivée n'est plus déclaré (ou plus actif) : rien à ranger
    rel = vers[len(a.racine.rstrip("/")):].strip("/")
    cle = f"{a.id}:{rel.casefold()}"
    if cle not in deja_pris:
        deja_pris[cle] = dict(await depot.enfants(a.id, rel))
    place = deja_pris[cle]
    nom = posixpath.basename(p.chemin)
    meme = next((c for n, c in place.items() if n.casefold() == nom.casefold()), None)
    if meme is not None and not meme.est_dossier and _taille(meme) == p.taille:
        return None   # déjà arrivée (même nom, même taille) : un doublon, la page Doublons s'en charge
    final = nom_libre_sans_casse(nom, set(place), False)
    place[final] = Connu(final, False, p.taille, None)
    return {"proposition_id": p.id, "source": p.chemin, "dossier": vers, "nom": final, "renomme": final != nom,
            "est_dossier": False, "taille": p.taille, "nom_prevu": None, "suppression": False,
            "transfert": True, "vers_emplacement_id": a.id}


def _taille(c: Connu) -> int:
    return (c.totaux[0] if c.totaux else 0) if c.est_dossier else c.taille


async def creer_lot(db: AsyncSession, depot: Depot, emp: Emplacement, libelle: str, par: str | None,
                    proposition_ids: list[int] | None = None, sous: str | None = None,
                    origine: str | None = None) -> PlanLot:
    ops = await apercu(db, depot, emp, proposition_ids, sous, origine)
    if not ops:
        raise RangementRefuse("Rien à ranger : aucune proposition validée à déplacer.")
    lot = PlanLot(id=uuid.uuid4(), emplacement_id=emp.id, libelle=(libelle or "").strip()[:200] or "Lot de rangement",
                  operations=ops, nb=len(ops), octets=sum(o["taille"] for o in ops), cree_par=par, statut="pret")
    db.add(lot)
    await db.commit()
    return lot


def _verifier_racine(racine: str, autorisee: str | None) -> None:
    if autorisee and not contient(os.path.realpath(autorisee), os.path.realpath(racine)):
        raise RangementRefuse("La racine de l'emplacement n'est pas sous la racine autorisée.")
    if not os.path.isdir(racine):
        raise RangementRefuse(f"Racine introuvable : {racine}")
    if not os.access(racine, os.W_OK):
        raise RangementRefuse("Le NAS est monté en LECTURE SEULE pour Matothèque : rien n'a été déplacé. "
                              "Ouvrir l'écriture est un geste séparé (étape 10, montage rw + group_add).")


def _deplacer(racine: str, op: dict) -> tuple[str, str]:
    """Un déplacement sur le disque (synchrone, dans un fil). Rend (source, destination) absolues."""
    source = os.path.join(racine, *op["source"].split("/"))
    dossier = os.path.join(racine, *op["dossier"].split("/"))
    os.lstat(source)   # FileNotFoundError : déjà bougé ou disparu
    if op.get("suppression") and not os.path.isdir(os.path.join(racine, CORBEILLE)):
        raise RangementRefuse(CORBEILLE_ABSENTE)   # jamais de fausse corbeille créée à la main
    if os.path.islink(source):
        raise RangementRefuse("lien symbolique : jamais déplacé")
    reel = os.path.realpath(racine)
    cible = os.path.realpath(dossier) if os.path.exists(dossier) else os.path.normpath(dossier)
    if not contient(reel, os.path.realpath(source)) or not contient(reel, cible):
        raise RangementRefuse("hors de l'emplacement")
    os.makedirs(dossier, exist_ok=True)
    nom = op["nom"]
    if os.path.lexists(os.path.join(dossier, nom)):   # pris depuis l'aperçu : nom suivant libre
        nom = nom_libre(nom, set(os.listdir(dossier)), os.path.isdir(source))
    destination = os.path.join(dossier, nom)
    os.rename(source, destination)   # même montage : instantané, rien n'est copié ni supprimé
    return source, destination


async def appliquer(db: AsyncSession, lot: PlanLot, emp: Emplacement, *, racine_autorisee: str | None,
                    arret=None, depot: Depot | None = None) -> PlanLot:
    """Range le lot. Une ligne de journal par déplacement réussi, validée aussitôt."""
    if lot.statut != "pret":
        raise RangementRefuse(f"Ce lot est « {lot.statut} » : il ne se range qu'une fois.")
    if emp.est_smb:
        return await _appliquer_smb(db, lot, emp, arret, depot)
    if any(est_transfert(op) for op in lot.operations):
        raise RangementRefuse("Ce lot change des fichiers d'emplacement : il ne se range que par SMB.")
    try:
        await asyncio.to_thread(_verifier_racine, emp.racine, racine_autorisee)
    except RangementRefuse as exc:
        lot.statut, lot.message = "refuse", str(exc)
        await db.commit()
        raise
    lot.statut = "en_cours"
    await db.commit()
    reussis, erreurs = 0, []
    for op in lot.operations:
        if arret is not None and arret():
            erreurs.append("arrêté à la demande")
            break
        try:
            source, destination = await asyncio.to_thread(_deplacer, emp.racine, op)
        except (OSError, RangementRefuse) as exc:
            if isinstance(exc, OSError) and exc.errno in (errno.EROFS, errno.EACCES, errno.EPERM):
                erreurs.append(f"{op['source']} : écriture refusée par le NAS")
            elif isinstance(exc, OSError) and exc.errno == errno.EXDEV:
                erreurs.append(f"{op['source']} : autre disque, jamais copié puis effacé ici")
            else:
                erreurs.append(f"{op['source']} : {exc}")
            continue
        await _journaliser(db, lot, op, source, destination)
        reussis += 1
    return await _clore_lot(db, lot, reussis, erreurs)


async def _clore_lot(db: AsyncSession, lot: PlanLot, reussis: int, erreurs: list[str]) -> PlanLot:
    lot.statut = "range" if not erreurs else ("partiel" if reussis else "refuse")
    lot.message = (f"{reussis} déplacé(s)" + (f", {len(erreurs)} en échec : " + " ; ".join(erreurs[:10]) if erreurs else ""))[:2000]
    lot.range_le = datetime.now(timezone.utc)
    await db.commit()
    log.info("Lot de rangement appliqué", lot=str(lot.id), reussis=reussis, erreurs=len(erreurs))
    return lot


async def _journaliser(db: AsyncSession, lot: PlanLot, op: dict, source: str, destination: str) -> None:
    db.add(ReorgMove(batch_id=lot.id, document_id=None, chemin_source=source, chemin_dest=destination,
                     origine=ORIGINE, est_dossier=op["est_dossier"]))
    p = await db.get(PlanProposition, op["proposition_id"])
    if p is not None:
        p.statut = "rangee"
    if not op["est_dossier"] and not op.get("suppression"):
        await suivre_fiche(db, source, destination)   # la GED garde la même fiche (13/12/2026)
    await db.commit()   # chaque déplacement journalisé aussitôt
    if op.get("suppression"):
        # Journal d'activité : qui a mis quoi à la corbeille, et combien (28/11/2026).
        await audit.emit("rangement_suppression", "info", cible=source, auteur=lot.cree_par,
                         message="Mis à la corbeille du NAS par un lot de rangement",
                         detail={"lot": str(lot.id), "taille": op.get("taille"), "corbeille": destination})


async def _session_ouverte(emp: Emplacement) -> Any:
    """La session SMB de l'emplacement, OUVERTE ; refus lisible si la Source ou le NAS manque."""
    from services.rangement import emplacement_smb

    try:
        session = await emplacement_smb.session_de(emp)
    except InventaireRefus as exc:
        raise RangementRefuse(exc.message) from exc
    try:
        await session.__aenter__()
    except Exception as exc:  # noqa: BLE001 — NAS éteint, compte refusé
        raise RangementRefuse(f"Le partage « {emp.partage} » est injoignable ({type(exc).__name__}) : "
                              "rien n'a été déplacé.") from exc
    return session


_ECRITURE_REFUSEE = ("Le compte de la Source n'a pas le droit d'écrire sur ce partage (droit DSM en lecture "
                     "seule) : rien de plus n'a bougé. Donner l'écriture est un geste séparé, dans DSM.")


async def _appliquer_smb(db: AsyncSession, lot: PlanLot, emp: Emplacement, arret, depot: Depot | None = None) -> PlanLot:
    """`appliquer` pour un emplacement SMB : une session pour tout le lot, mêmes règles."""
    arrivees = _Arrivees(depot)
    try:
        session = await _session_ouverte(emp)
    except RangementRefuse as exc:
        lot.statut, lot.message = "refuse", str(exc)
        await db.commit()
        raise
    try:
        rangeur = RangeurSmb(session, emp)
        try:
            await rangeur.verifier()
        except Exception as exc:  # noqa: BLE001
            message = str(exc) if isinstance(exc, RangementRefuse) else (
                f"Le partage « {emp.partage} » est illisible ({type(exc).__name__}) : rien n'a été déplacé.")
            lot.statut, lot.message = "refuse", message
            await db.commit()
            raise RangementRefuse(message) from exc
        lot.statut = "en_cours"
        await db.commit()
        reussis, erreurs = 0, []
        transfert = TransfertSmb(rangeur, arrivees.rangeur)
        for op in lot.operations:
            if arret is not None and arret():
                erreurs.append("arrêté à la demande")
                break
            try:
                if est_transfert(op):
                    original, copie, quarantaine = await transfert.transferer(op)
                    await _journaliser_transfert(db, lot, op, original, copie, quarantaine)
                    reussis += 1
                    continue
                source, destination = await rangeur.deplacer(op)
            except CopieGardee as exc:
                # La copie est prouvée, l'original peut-être parti en quarantaine : la copie est journalisée pour que
                # l'annulation la retrouve (elle ne la retirera que si l'original est à sa place).
                db.add(ReorgMove(batch_id=lot.id, chemin_source=exc.original, chemin_dest=exc.copie,
                                 origine=ORIGINE_COPIE, est_dossier=False))
                await db.commit()
                erreurs.append(f"{op['source']} : NAS injoignable ({exc}) pendant la mise en quarantaine ; copie gardée, "
                               "original à vérifier — le lot s'arrête ici")
                break
            except RangementRefuse as exc:
                erreurs.append(f"{op['source']} : {exc}")
                continue
            except EcritureRefusee:
                erreurs.append(_ECRITURE_REFUSEE)
                break
            except Coupure as exc:
                erreurs.append(f"{op['source']} : NAS injoignable ({exc}), le lot s'arrête ici")
                break
            except Exception as exc:  # noqa: BLE001 — jamais un lot figé « en_cours » : on s'arrête, journal juste
                log.exception("Lot de rangement interrompu", lot=str(lot.id))
                erreurs.append(f"{op['source']} : erreur inattendue ({type(exc).__name__}), le lot s'arrête ici")
                break
            await _journaliser(db, lot, op, source, destination)
            reussis += 1
        return await _clore_lot(db, lot, reussis, erreurs)
    finally:
        await arrivees.fermer()
        await session.__aexit__(None, None, None)


class _Arrivees:
    """Les rangeurs des emplacements d'arrivée d'un lot, ouverts à la première opération qui en a besoin, fermés à la
    fin. Un emplacement d'arrivée injoignable arrête le lot (comme une coupure) : rien n'est copié à moitié."""

    def __init__(self, depot: Depot | None) -> None:
        self.depot = depot
        self._ouverts: dict[int, tuple[Any, RangeurSmb]] = {}

    async def rangeur(self, emplacement_id: int) -> RangeurSmb:
        if emplacement_id in self._ouverts:
            return self._ouverts[emplacement_id][1]
        emp = await self.depot.emplacement(emplacement_id) if self.depot is not None else None
        if emp is None or not emp.est_smb or not emp.actif:
            raise RangementRefuse("l'emplacement d'arrivée n'est plus déclaré, ou n'est plus lu par SMB")
        try:
            session = await _session_ouverte(emp)
        except RangementRefuse as exc:
            raise Coupure(str(exc)) from exc
        r = RangeurSmb(session, emp)
        self._ouverts[emplacement_id] = (session, r)
        try:
            await r.verifier()
        except Exception as exc:  # noqa: BLE001
            raise Coupure(f"emplacement d'arrivée « {emp.libelle} » illisible ({type(exc).__name__})") from exc
        return r

    async def pour_uri(self, emps: list[Emplacement], uri: str) -> RangeurSmb:
        a = _arrivee([e for e in emps if e.est_smb], uri)
        if a is None:
            raise RangementRefuse("l'emplacement de la copie n'est plus déclaré")
        return await self.rangeur(a.id)

    async def fermer(self) -> None:
        for session, _ in self._ouverts.values():
            try:
                await session.__aexit__(None, None, None)
            except Exception:  # noqa: BLE001
                pass
        self._ouverts.clear()


async def _journaliser_transfert(db: AsyncSession, lot: PlanLot, op: dict, original: str, copie: str,
                                 quarantaine: str) -> None:
    """Deux lignes, validées ensemble : la copie (`rangement_copie`) et l'original en quarantaine (`rangement`, défait
    par l'annulation ordinaire). La fiche de la GED suit le fichier jusqu'à sa copie."""
    db.add(ReorgMove(batch_id=lot.id, chemin_source=original, chemin_dest=copie, origine=ORIGINE_COPIE, est_dossier=False))
    db.add(ReorgMove(batch_id=lot.id, chemin_source=original, chemin_dest=quarantaine, origine=ORIGINE, est_dossier=False))
    p = await db.get(PlanProposition, op["proposition_id"])
    if p is not None:
        p.statut = "rangee"
    await suivre_fiche(db, original, copie)
    await db.commit()


async def _retirer_copies(db: AsyncSession, lot: PlanLot, copies: list[ReorgMove], depart: RangeurSmb | None,
                          depot: Depot | None, par: str | None, restees: set[str] = frozenset()) -> list[str]:
    """Annulation d'un transfert, second temps : chaque copie dont l'original est revenu est mise de côté (corbeille
    ou quarantaine de l'arrivée), et la fiche de la GED revient à l'original. Rend les erreurs."""
    if depart is None or depot is None:
        return ["copies d'un autre emplacement : l'annulation ne peut pas les atteindre ici"]
    erreurs: list[str] = []
    arrivees = _Arrivees(depot)
    emps = await depot.emplacements(actifs_seulement=True)
    try:
        for m in copies:
            if m.chemin_source.casefold() in restees:
                # Son original est toujours en quarantaine (son retour a échoué) : la copie est le seul exemplaire en place.
                erreurs.append(f"{m.chemin_dest} : l'original n'est pas revenu de la quarantaine, la copie est gardée")
                continue
            try:
                a = await arrivees.pour_uri(emps, m.chemin_dest)
                ecartee = await retirer_copie(depart, a, m.chemin_source, m.chemin_dest)
            except RangementRefuse as exc:
                erreurs.append(f"{m.chemin_dest} : {exc}")
                continue
            except EcritureRefusee:
                erreurs.append(_ECRITURE_REFUSEE)
                break
            except Coupure as exc:
                erreurs.append(f"NAS injoignable ({exc}) : l'annulation s'arrête ici, à reprendre")
                break
            m.annule_le, m.annule_par = datetime.now(timezone.utc), par
            db.add(ReorgMove(batch_id=lot.id, chemin_source=m.chemin_dest, chemin_dest=ecartee,
                             origine=ORIGINE_QUARANTAINE, est_dossier=False))
            await suivre_fiche(db, m.chemin_dest, m.chemin_source)
            await db.commit()
    finally:
        await arrivees.fermer()
    return erreurs


def _est_smb(chemin: str) -> bool:
    return chemin[:6].lower() == "smb://"


def _remettre(source: str, destination: str) -> None:
    if not os.path.lexists(destination):
        raise RangementRefuse("introuvable à sa nouvelle place (déplacé depuis ?)")
    if os.path.lexists(source):
        raise RangementRefuse("l'ancienne place est reprise par un autre fichier")
    os.makedirs(os.path.dirname(source), exist_ok=True)
    os.rename(destination, source)


# --------------------------------------------------------------------------- #
# Retirer les dossiers vidés (option demandée par Thomas, 15/11/2026)          #
# --------------------------------------------------------------------------- #
async def dossiers_vides(db: AsyncSession, lot: PlanLot) -> list[str]:
    """Les dossiers dont ce lot a sorti le CONTENU (packs de série, « Saison 1 »…), du plus profond au
    moins profond. Seuls eux sont candidats : le Rangement ne retire jamais un dossier qu'il n'a pas vidé."""
    ids = {op["proposition_id"] for op in lot.operations}
    chemins = set()
    for pid in ids:
        p = await db.get(PlanProposition, pid)
        if p is not None and p.contenu:
            chemins.add(p.chemin)
    return sorted(chemins, key=lambda c: (-c.count("/"), c))


def _retirer_local(racine: str, relatif: str) -> bool:
    """Retire `racine/relatif` s'il ne contient plus que des résidus (`@eaDir`). Vrai si retiré."""
    import shutil
    dossier = os.path.join(racine, *relatif.split("/"))
    if not os.path.isdir(dossier) or os.path.islink(dossier):
        return False
    reel = os.path.realpath(racine)
    if not contient(reel, os.path.realpath(dossier)) or os.path.realpath(dossier) == reel:
        raise RangementRefuse("hors de l'emplacement")
    restes = os.listdir(dossier)
    if any(n.casefold() not in RESIDUS for n in restes):
        return False
    for n in restes:
        shutil.rmtree(os.path.join(dossier, n))
    os.rmdir(dossier)
    return True


async def _vider_residu_smb(session: Any, chemin: str) -> None:
    for e in await session.lister(chemin):
        sous = posixpath.join(chemin, e.nom)
        if e.est_dossier:
            await _vider_residu_smb(session, sous)
            await session.supprimer_dossier_vide(sous)
        else:
            await session.supprimer_fichier(sous)


async def _retirer_smb(session: Any, rangeur: RangeurSmb, relatif: str) -> bool:
    try:
        chemin = rangeur.dans_le_partage(relatif)
    except ValueError as exc:
        raise RangementRefuse("hors de l'emplacement") from exc
    if chemin == rangeur.base:
        raise RangementRefuse("la racine de l'emplacement ne se retire pas")
    e = await session.stat(chemin)
    if e is None or not e.est_dossier:
        return False
    restes = await session.lister(chemin)
    if any(x.nom.casefold() not in RESIDUS for x in restes):
        return False
    for x in restes:
        sous = posixpath.join(chemin, x.nom)
        await _vider_residu_smb(session, sous)
        await session.supprimer_dossier_vide(sous)
    await session.supprimer_dossier_vide(chemin)
    return True


async def retirer_dossiers_vides(db: AsyncSession, lot: PlanLot, emp: Emplacement) -> dict:
    """Retire les dossiers que ce lot a VIDÉS, s'ils ne contiennent plus rien (ou seulement `@eaDir`).
    Un dossier où il reste quoi que ce soit est gardé. Réversible : annuler le lot recrée le dossier
    d'origine de chaque fichier remis à sa place."""
    if lot.statut not in ("range", "partiel"):
        raise RangementRefuse(f"Ce lot est « {lot.statut} » : rien à retirer.")
    chemins = await dossiers_vides(db, lot)
    retires: list[str] = []
    gardes: list[str] = []
    erreurs: list[str] = []
    if emp.est_smb:
        session = await _session_ouverte(emp)
        try:
            rangeur = RangeurSmb(session, emp)
            for c in chemins:
                try:
                    (retires if await _retirer_smb(session, rangeur, c) else gardes).append(c)
                except (RangementRefuse, OperationFailure) as exc:
                    erreurs.append(f"{c} : {exc if isinstance(exc, RangementRefuse) else 'refusé par le NAS'}")
        finally:
            await session.__aexit__(None, None, None)
    else:
        for c in chemins:
            try:
                (retires if await asyncio.to_thread(_retirer_local, emp.racine, c) else gardes).append(c)
            except (OSError, RangementRefuse) as exc:
                erreurs.append(f"{c} : {exc}")
    bilan = f"{len(retires)} dossier(s) vidé(s) retiré(s)" + (f", {len(gardes)} gardé(s) (pas vides)" if gardes else "") \
        + (f", {len(erreurs)} en échec : " + " ; ".join(erreurs[:5]) if erreurs else "")
    lot.message = (f"{lot.message} — {bilan}" if lot.message else bilan)[:2000]
    await db.commit()
    log.info("Dossiers vidés retirés", lot=str(lot.id), retires=len(retires), gardes=len(gardes), erreurs=len(erreurs))
    return {"statut": "termine" if not erreurs else "partiel", "message": bilan, "retires": len(retires),
            "gardes": len(gardes)}


async def annuler(db: AsyncSession, lot: PlanLot, par: str | None, emp: Emplacement | None = None,
                  depot: Depot | None = None) -> PlanLot:
    """Annule CE lot (et lui seul) : chaque déplacement est défait en sens inverse. Les lignes du journal
    restent, datées de leur annulation ; ce qui ne peut pas revenir est signalé, jamais forcé."""
    if lot.statut not in ("range", "partiel", "annule_partiel"):
        raise RangementRefuse(f"Ce lot est « {lot.statut} » : rien à annuler.")
    tout = (await db.execute(select(ReorgMove).where(
        ReorgMove.batch_id == lot.id, ReorgMove.origine.in_((ORIGINE, ORIGINE_COPIE)), ReorgMove.annule_le.is_(None))
        .order_by(ReorgMove.applied_at.desc(), ReorgMove.id))).scalars().all()
    # Les copies d'un transfert se défont APRÈS le retour des originaux (on ne retire jamais le seul exemplaire).
    moves = [m for m in tout if m.origine == ORIGINE]
    copies = [m for m in tout if m.origine == ORIGINE_COPIE]
    erreurs: list[str] = []
    coupe = False
    rangeur: RangeurSmb | None = None
    session: Any = None
    if any(_est_smb(m.chemin_dest) for m in [*moves, *copies]):
        # Journal en smb:// : l'annulation passe par la session de l'emplacement DU LOT.
        if emp is None or not emp.est_smb:
            raise RangementRefuse("Ce lot a été rangé par SMB, mais son emplacement n'est plus lu par SMB.")
        session = await _session_ouverte(emp)
        rangeur = RangeurSmb(session, emp)
    try:
        for m in reversed(sorted(moves, key=lambda x: x.applied_at or datetime.min.replace(tzinfo=timezone.utc))):
            try:
                if rangeur is not None and _est_smb(m.chemin_dest):
                    await rangeur.remettre(m.chemin_source, m.chemin_dest)
                else:
                    await asyncio.to_thread(_remettre, m.chemin_source, m.chemin_dest)
            except (OSError, RangementRefuse) as exc:
                erreurs.append(f"{m.chemin_dest} : {exc}")
                continue
            except EcritureRefusee:
                erreurs.append(_ECRITURE_REFUSEE)
                break
            except Coupure as exc:
                erreurs.append(f"NAS injoignable ({exc}) : l'annulation s'arrête ici, à reprendre")
                coupe = True
                break
            m.annule_le, m.annule_par = datetime.now(timezone.utc), par
            if not m.est_dossier:
                await suivre_fiche(db, m.chemin_dest, m.chemin_source)
            await db.commit()
        if copies and not coupe:
            restees = {m.chemin_source.casefold() for m in moves if m.annule_le is None}
            erreurs += await _retirer_copies(db, lot, copies, rangeur, depot, par, restees)
    finally:
        if session is not None:
            await session.__aexit__(None, None, None)
    for op in lot.operations:
        p = await db.get(PlanProposition, op["proposition_id"])
        if p is not None and p.statut == "rangee":
            p.statut = "validee"
    lot.statut = "annule" if not erreurs else "annule_partiel"
    lot.annule_le, lot.annule_par = datetime.now(timezone.utc), par
    remis = sum(m.annule_le is not None for m in moves)
    lot.message = (f"{remis} remis à leur place" + (" ; annulation incomplète : " + " ; ".join(erreurs[:10]) if erreurs else ""))[:2000]
    await db.commit()
    log.info("Lot de rangement annulé", lot=str(lot.id), erreurs=len(erreurs))
    return lot
