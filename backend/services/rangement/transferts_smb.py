"""
Ranger d'un emplacement à l'autre par SMB (plan docs/plan-photos-synology.md, étape 4)
=====================================================================================
Un renommage ne traverse pas les partages : `homes/tclement/…` → `photo/…`, ou `homes/Tom/…` → `homes/MLB/Photos`.
Ici, une photo change donc de place en trois temps, et l'original n'est retiré qu'une fois la copie PROUVÉE :

1. **copie** : le fichier est lu en entier (son empreinte SHA-256 calculée), puis écrit à sa place d'arrivée ;
2. **contrôle** : la copie est RELUE depuis le NAS et son empreinte comparée à celle de l'original. Au moindre écart, la
   copie est mise de côté (`mettre_de_cote`) et l'original ne bouge pas ;
3. **quarantaine** : l'original est déplacé (renommage, même partage) dans `DOUBLON-MATOTEQUE/<son chemin>` à la racine
   de SON emplacement. Rien n'est supprimé : vider la quarantaine reste un geste de Thomas.

Annuler défait dans l'autre sens : l'original revient de la quarantaine (ligne « rangement » du journal, défaite par
`RangeurSmb.remettre`), puis la copie est mise de côté (ligne « rangement_copie ») — seulement si l'original est bien
revenu : on ne retire jamais le seul exemplaire. Une copie mise de côté va dans la corbeille DSM de son partage quand elle
existe (Synology Photos indexe tout `photo` : une quarantaine y serait visible), sinon en quarantaine.

`DOUBLON-MATOTEQUE` est déjà ignoré à toute profondeur par l'inventaire (`exclusions.NOMS_VERROUILLES`) : une photo en
quarantaine n'est pas reproposée. Hors de `Photos/`, Synology Photos ne la montre pas.
"""

from __future__ import annotations

import hashlib
import posixpath
import tempfile
from collections.abc import Awaitable, Callable
from typing import Any

from smb.smb_structs import OperationFailure

from logger import get_logger
from services import smb_chemins
from services.rangement.corbeille import CORBEILLE
from services.rangement.deplacements_smb import Coupure, EcritureRefusee, RangeurSmb, nom_libre_sans_casse, refus_d_ecrire
from services.rangement.erreurs import RangementRefuse

log = get_logger(__name__)

#: Le dossier de quarantaine, à la racine de l'emplacement (le même nom que celui de la page Doublons).
QUARANTAINE = "DOUBLON-MATOTEQUE"
#: Origine, dans `reorg_moves`, de la ligne qui note une COPIE (l'original, lui, part en quarantaine par une ligne
#: « rangement » ordinaire), et de celle qui note une copie retirée par une annulation.
ORIGINE_COPIE = "rangement_copie"
ORIGINE_QUARANTAINE = "quarantaine"
#: Au-delà, la copie de travail passe de la mémoire à un fichier temporaire.
_EN_MEMOIRE = 32 * 1024 * 1024
_BLOC = 1024 * 1024


def chemin_quarantaine(relatif: str) -> str:
    """Où va un élément de l'emplacement mis en quarantaine (relatif à l'emplacement). PURE."""
    return f"{QUARANTAINE}/{relatif.strip('/')}"


def est_transfert(op: dict) -> bool:
    return bool(op.get("transfert"))


class CopieGardee(Coupure):
    """Coupure pendant la mise en quarantaine de l'original : son sort est incertain, la copie PROUVÉE est gardée et
    doit être journalisée (l'annulation ne la retirera que si l'original est à sa place)."""

    def __init__(self, motif: str, original: str, copie: str) -> None:
        super().__init__(motif)
        self.original, self.copie = original, copie


async def _lu(appel: Awaitable[Any]) -> Any:
    """Une lecture SMB : refus → RangementRefuse ; coupure → Coupure (jamais d'exception brute qui figerait le lot)."""
    try:
        return await appel
    except OperationFailure as exc:
        raise RangementRefuse("le NAS a refusé cette lecture") from exc
    except (RangementRefuse, EcritureRefusee, Coupure):
        raise
    except ValueError as exc:
        raise RangementRefuse("chemin hors de l'emplacement") from exc
    except Exception as exc:  # noqa: BLE001
        raise Coupure(type(exc).__name__) from exc


async def _place_libre(rangeur: RangeurSmb, dossier: str, nom: str) -> str:
    """`dossier/nom`, ou `nom_(2)`… si la place est prise — comparé SANS casse, sur la liste du dossier : écrire un
    fichier sur le NAS ÉCRASE sans prévenir, et « A.JPG » y est la même place que « a.jpg »."""
    pris = {x.nom for x in await _lu(rangeur.session.lister(dossier))}
    return posixpath.join(dossier, nom_libre_sans_casse(nom, pris, False))


def _empreinte(fichier: Any) -> str:
    fichier.seek(0)
    h = hashlib.sha256()
    while bloc := fichier.read(_BLOC):
        h.update(bloc)
    return h.hexdigest()


def _travail() -> Any:
    return tempfile.SpooledTemporaryFile(max_size=_EN_MEMOIRE)


async def _ecrit(appel: Awaitable[Any]) -> Any:
    """Une écriture SMB : refus de droit → EcritureRefusee ; autre refus → RangementRefuse ; coupure → Coupure."""
    try:
        return await appel
    except OperationFailure as exc:
        if refus_d_ecrire(exc):
            raise EcritureRefusee() from exc
        raise RangementRefuse("le NAS a refusé cette écriture") from exc
    except (RangementRefuse, EcritureRefusee, Coupure):
        raise
    except ValueError as exc:
        raise RangementRefuse("chemin hors de l'emplacement") from exc
    except Exception as exc:  # noqa: BLE001 — coupure (déjà retentée une fois par la session si rejouable)
        raise Coupure(type(exc).__name__) from exc


async def mettre_en_quarantaine(rangeur: RangeurSmb, chemin: str) -> str:
    """Déplace `chemin` (dans le partage) en quarantaine de l'emplacement de `rangeur`. Rend sa nouvelle place (dans le
    partage). Un nom pris reçoit `_(2)` : la quarantaine ne s'écrase jamais."""
    base = rangeur.base.rstrip("/")
    relatif = chemin[len(base):] if base and chemin.casefold().startswith(base.casefold() + "/") else chemin
    cible = rangeur.dans_le_partage(chemin_quarantaine(relatif))
    dossier = posixpath.dirname(cible)
    await _ecrit(rangeur.session.creer_dossier(dossier))
    cible = await _place_libre(rangeur, dossier, posixpath.basename(cible))
    await rangeur._renommer(chemin, cible)
    return cible


async def mettre_de_cote(rangeur: RangeurSmb, chemin: str) -> str:
    """Retire une COPIE faite par Matothèque (l'original existe ailleurs) : dans la corbeille DSM du partage si
    l'emplacement en est la racine et qu'elle existe — Synology Photos indexe tout `photo`, une quarantaine y serait
    visible —, sinon en quarantaine. Rend sa nouvelle place (dans le partage)."""
    if rangeur.base == "/" and await _lu(rangeur.session.stat(f"/{CORBEILLE}")) is not None:
        cible = smb_chemins.normaliser_rel(f"/{CORBEILLE}/{chemin}")
        dossier = posixpath.dirname(cible)
        await _ecrit(rangeur.session.creer_dossier(dossier))
        cible = await _place_libre(rangeur, dossier, posixpath.basename(cible))
        await rangeur._renommer(chemin, cible)
        return cible
    return await mettre_en_quarantaine(rangeur, chemin)


class TransfertSmb:
    """Range les opérations « transfert » d'un lot : de l'emplacement du lot (`depart`) vers un autre emplacement SMB,
    dont le rangeur est ouvert à la demande par `arrivee(emplacement_id)` (une session par emplacement, pour le lot)."""

    def __init__(self, depart: RangeurSmb, arrivee: Callable[[int], Awaitable[RangeurSmb]]) -> None:
        self.depart = depart
        self.arrivee = arrivee

    async def transferer(self, op: dict) -> tuple[str, str, str]:
        """Copie, contrôle, quarantaine. Rend les URI (original, copie, original en quarantaine) pour le journal."""
        if op.get("est_dossier"):
            raise RangementRefuse("un dossier ne change pas de partage ici, seulement des fichiers")
        d = self.depart
        try:
            source = d.dans_le_partage(op["source"])
        except ValueError as exc:
            raise RangementRefuse("hors de l'emplacement") from exc
        a = await self.arrivee(int(op["vers_emplacement_id"]))
        dossier = a.depuis_uri(op["dossier"])   # refuse une arrivée hors de son emplacement
        with _travail() as original, _travail() as relu:
            try:
                e = await d.session.stat(source)
                if e is None or e.est_dossier:
                    raise RangementRefuse("introuvable (déjà bougé ou disparu)")
                if int(op.get("taille") or 0) and e.taille != int(op["taille"]):
                    raise RangementRefuse("a changé depuis l'aperçu : refaire « Préparer »")
                lus = await d.session.telecharger(source, original)
                apres = await d.session.stat(source)
            except RangementRefuse:
                raise
            except OperationFailure as exc:
                raise RangementRefuse("le NAS a refusé la lecture") from exc
            except Exception as exc:  # noqa: BLE001
                raise Coupure(type(exc).__name__) from exc
            if apres is None or lus != e.taille or apres.taille != e.taille or apres.mtime != e.mtime:
                raise RangementRefuse("modifié pendant la lecture : rien n'a bougé")
            empreinte = _empreinte(original)

            await _ecrit(a.session.creer_dossier(dossier))
            copie = await _place_libre(a, dossier, op["nom"])   # prise depuis l'aperçu : nom suivant libre
            try:
                ecrits = await _ecrit(a.session.deposer(copie, original))
            except (Coupure, RangementRefuse, EcritureRefusee):
                # Écriture interrompue (coupure, disque plein, quota, droit) : une copie partielle a pu rester. Elle
                # n'est pas journalisée ; on la met de côté si on peut, sans jamais toucher à l'original.
                await self._ecarter(a, copie)
                raise
            try:
                await a.session.telecharger(copie, relu)
            except Exception as exc:  # noqa: BLE001
                await self._ecarter(a, copie)
                raise RangementRefuse(f"copie illisible après écriture ({type(exc).__name__}) : original laissé "
                                      "en place") from exc
            if ecrits != e.taille or _empreinte(relu) != empreinte:
                await self._ecarter(a, copie)
                raise RangementRefuse("la copie ne correspond pas à l'original (empreinte) : original laissé en place, "
                                      "copie mise de côté")

        try:
            # L'original n'a-t-il pas changé pendant la copie (une nouvelle version enregistrée entre-temps) ?
            maintenant = await _lu(d.session.stat(source))
            if maintenant is None or maintenant.taille != e.taille or maintenant.mtime != e.mtime:
                raise RangementRefuse("l'original a changé pendant la copie : il reste en place, copie mise de côté")
            quarantaine = await mettre_en_quarantaine(d, source)
        except (RangementRefuse, EcritureRefusee):
            # L'original est resté : pas de double place, la copie est écartée.
            await self._ecarter(a, copie)
            raise
        except Coupure as exc:
            # Le sort de l'original est incertain → la copie, prouvée, est GARDÉE (jamais retirer le seul exemplaire),
            # et l'appelant la journalise.
            raise CopieGardee(str(exc), d.uri(source), a.uri(copie)) from exc
        return d.uri(source), a.uri(copie), d.uri(quarantaine)

    async def _ecarter(self, a: RangeurSmb, copie: str) -> None:
        """Met en quarantaine de l'arrivée une copie qui ne doit pas rester. Jamais d'exception : on a déjà la sienne."""
        try:
            if await _lu(a.session.stat(copie)) is not None:
                await mettre_de_cote(a, copie)
        except Exception as exc:  # noqa: BLE001
            log.warning("Copie non écartée", emplacement_id=a.emp.id, erreur=type(exc).__name__)


async def retirer_copie(depart: RangeurSmb, arrivee: RangeurSmb, uri_original: str, uri_copie: str) -> str:
    """Annulation : la copie part en quarantaine de l'arrivée, SEULEMENT si l'original est revenu à sa place avec la
    même taille. Rend l'URI de la copie en quarantaine."""
    original, copie = depart.depuis_uri(uri_original), arrivee.depuis_uri(uri_copie)
    try:
        o = await depart.session.stat(original)
        c = await arrivee.session.stat(copie)
    except Exception as exc:  # noqa: BLE001
        raise Coupure(type(exc).__name__) from exc
    if o is None:
        raise RangementRefuse("l'original n'est pas revenu à sa place : la copie est gardée")
    if c is None:
        raise RangementRefuse("introuvable à sa nouvelle place (déplacé depuis ?)")
    if o.taille != c.taille:
        raise RangementRefuse("la copie a changé depuis : gardée")
    return arrivee.uri(await mettre_de_cote(arrivee, copie))
