"""
Traitement automatique des mails — étapes 2 et 3 : EXÉCUTION des suites, et leur ANNULATION
(plan mails-traitement-automatique, § 5, décisions A1 et A2).

Quatre actions sont faites par Matothèque seule, quand la ligne est `prevue` et son mode `actif` :

- **marquer_traite** : le statut PROPOSÉ passe à « traité ». Jamais par-dessus un statut posé à la main
  (`MailMessage.statut`) : une ligne dont le mail a reçu un statut de la personne est annulée, pas faite.
  Le statut proposé d'avant est gardé (`objet_lie.avant`) pour l'annulation.
- **ranger_piece** (A2) : la pièce jointe n'est rangée seule que si la personne a DÉJÀ validé, à la main,
  une pièce du même expéditeur vers ce dossier (`expediteurs_valides`). Sinon la ligne passe « à décider »
  avec sa raison. Le rangement lui-même passe par le MÊME exécutant que le clic « Ranger » (job
  `mail_pj_ranger`, `pieces.ranger`) : un seul chemin d'écriture, un seul contrôle antivirus. La ligne est
  `en_cours` jusqu'au verdict du job (`noter_resultat`).
- **creer_tache** et **proposer_rdv** (étape 3, `services/mail/objets.py`) : un job GPU par ligne relit le mail,
  demande à l'IA locale la date / l'échéance, et crée l'objet sur le serveur CalDAV, lié au mail et marqué
  « proposé ». Date absente ou incohérente, agenda non réglé : « à décider ».
- **preparer_reponse** (étape 4, `services/mail/brouillons.py`) : un job GPU par ligne relit le mail et demande à
  l'IA locale le texte de réponse, gardé DANS Matothèque (A3) — rien n'est déposé dans la boîte ni envoyé.

**Annuler** (`annuler`) : « marquer traité » revient au statut proposé d'avant ; une pièce rangée part en
QUARANTAINE (`DOUBLON-MATOTEQUE`, à côté du dossier où elle avait été écrite — rien n'est supprimé), sa fiche
GED est retirée, la pièce redevient « à ranger », et le déplacement est journalisé dans `reorg_moves` (origine
`quarantaine`), le journal commun à tout ce qui déplace un fichier. Une copie exacte seulement LIÉE à un
document existant est simplement déliée. Une tâche / un RDV proposé est SUPPRIMÉ (serveur et copie locale) et
son lien retiré : c'est le « refus », gardé sur la ligne. Un brouillon préparé est OUBLIÉ (son texte retiré ; rien
n'avait été écrit dans la boîte). Une ligne `prevue` ou `a_decider` annulée = « ne rien faire » ; **« Faire quand
même »** (`forcer`, étape 5) fait une ligne `a_decider` sur décision de la personne, seuil et A2 levés.

Rejouable : une ligne `faite`, `en_cours` ou `annulee` n'est jamais refaite.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from logger import get_logger

log = get_logger(__name__)

#: Les actions que Matothèque fait seule (étapes 2 à 4) : toutes celles du tableau du plan.
EXECUTABLES = ("marquer_traite", "ranger_piece", "creer_tache", "proposer_rdv", "preparer_reponse")
#: Nom du dossier de quarantaine (le même que celui des doublons et du Rangement).
QUARANTAINE = "DOUBLON-MATOTEQUE"
ORIGINE_QUARANTAINE = "quarantaine"
MOTIF_MAIN = "statut posé à la main"
MOTIF_INCONNU = "expéditeur jamais validé vers ce dossier par vous"


class ErreurAnnulation(Exception):
    """Motif lisible, rendu tel quel (409)."""


def _maintenant() -> datetime:
    return datetime.now(tz=timezone.utc)


def _cle(texte: str | None) -> str:
    """Forme de comparaison d'un dossier : slashs normalisés, sans slash final, casse ignorée. PURE."""
    return (texte or "").strip().replace("\\", "/").rstrip("/").casefold()


def _adresse(texte: str | None) -> str:
    return (texte or "").strip().casefold()


def destination_validee(piece) -> str | None:
    """Le dossier où la personne a VRAIMENT rangé la pièce : sa correction si elle a choisi autrement,
    sinon la destination proposée qu'elle a suivie. PURE."""
    corr = (getattr(piece, "correction", None) or {}).get("choix") or {}
    if corr.get("dossier"):
        return corr["dossier"]
    return (getattr(piece, "proposition", None) or {}).get("destination")


def expediteur_connu(m, valides: set[str]) -> bool:
    """A2 : l'expéditeur du mail (adresse ou nom affiché) fait-il partie des expéditeurs déjà validés ? PURE."""
    return any(_adresse(x) in valides for x in (getattr(m, "expediteur", None), getattr(m, "expediteur_nom", None))
               if x)


# ─── A2 : ce que la personne a déjà validé ────────────────────────────────────────────────────────

async def expediteurs_valides(db, utilisateur_id, destination: str | None) -> set[str]:
    """
    Les expéditeurs (adresses et noms, en minuscules) dont la personne a rangé À LA MAIN une pièce vers
    `destination`. Les pièces rangées par l'automate ne comptent pas : une validation est un clic.
    """
    from sqlalchemy import select

    from models.mail import MailAction, MailCompte, MailMessage, MailPiece
    if not destination:
        return set()
    automate = set((await db.execute(select(MailAction.cible).where(
        MailAction.action == "ranger_piece", MailAction.etat.in_(("faite", "en_cours"))))).scalars().all())
    rows = (await db.execute(
        select(MailPiece, MailMessage.expediteur, MailMessage.expediteur_nom)
        .join(MailCompte, MailCompte.id == MailPiece.compte_id)
        .outerjoin(MailMessage, MailMessage.id == MailPiece.mail_id)
        .where(MailCompte.utilisateur_id == utilisateur_id, MailPiece.statut == "range"))).all()
    cible = _cle(destination)
    out: set[str] = set()
    for piece, adresse, nom in rows:
        if str(piece.id) in automate or _cle(destination_validee(piece)) != cible:
            continue
        out.update(_adresse(x) for x in (piece.expediteur, adresse, nom) if x)
    return out


# ─── Exécution d'une passe ────────────────────────────────────────────────────────────────────────

async def executer_lot(db, compte, actions: list, mails_par_id: dict, pieces_par_id: dict) -> dict:
    """
    Fait les lignes `prevue` + `actif` dont l'action est exécutable. Rend {"executees", "a_decider"}.
    Les écritures restent dans la session de l'appelant (qui committe).
    """
    from services.mail import brouillons, objets
    bilan = {"executees": 0, "a_decider": 0}
    cache_valides: dict[str, set[str]] = {}
    for a in actions:
        if a.etat != "prevue" or a.mode != "actif" or a.action not in EXECUTABLES:
            continue
        m = mails_par_id.get(a.mail_id)
        if m is None:
            continue
        if a.action == "marquer_traite":
            bilan["executees"] += int(marquer_traite(a, m))
            continue
        if a.action in objets.QUOI or a.action == brouillons.ACTION:
            if m.statut is not None:
                _annuler_ligne(a, MOTIF_MAIN)
            elif a.action == brouillons.ACTION:
                bilan["executees"] += int(await brouillons.enfiler(db, a))
            else:
                bilan["executees"] += int(await objets.enfiler(db, a))
            continue
        piece = pieces_par_id.get(a.cible)
        dest = destination_validee(piece) if piece is not None else None
        if dest not in cache_valides:
            cache_valides[dest] = await expediteurs_valides(db, compte.utilisateur_id, dest)
        fait = await ranger_piece(db, a, m, compte, piece, cache_valides[dest])
        bilan["executees" if fait else "a_decider"] += 1
    return bilan


def marquer_traite(a, m) -> bool:
    """Statut proposé → « traité ». Un statut posé à la main gagne toujours : la ligne est annulée."""
    if m.statut is not None:
        _annuler_ligne(a, MOTIF_MAIN)
        return False
    a.objet_lie = {"avant": m.statut_propose}
    m.statut_propose = "traite"
    a.etat, a.faite_le = "faite", _maintenant()
    return True


def _a_decider(a, motif: str) -> None:
    a.etat = "a_decider"
    a.raison = f"{a.raison} — {motif}" if a.raison else motif


def _annuler_ligne(a, motif: str) -> None:
    a.etat, a.annulee_le = "annulee", _maintenant()
    a.raison = f"{a.raison} — {motif}" if a.raison else motif


async def ranger_piece(db, a, m, compte, piece, valides: set[str]) -> bool:
    """A2 puis mise en file du rangement (même exécutant que le clic). Vrai si la tâche est partie."""
    from services import job_worker
    from services.mail import pieces as pieces_service

    if piece is None or piece.statut != "a_ranger" or piece.mail_id is None:
        _a_decider(a, "la pièce n'est plus à ranger")
        return False
    if not expediteur_connu(m, valides):
        _a_decider(a, MOTIF_INCONNU)
        return False
    prop = piece.proposition or {}
    params: dict = {"piece_id": str(piece.id), "cible": piece.nom, "action_id": str(a.id)}
    if not prop.get("deja"):
        choix = await profil_et_dossier(db, compte.utilisateur_id, prop.get("profil_id"), prop.get("destination"))
        if choix is None:
            _a_decider(a, "le dossier proposé n'est plus valable")
            return False
        params.update({"profil_id": choix[0], "dossier": choix[1], "nom": prop.get("nom")})
    piece.statut, piece.erreur = "en_cours", None
    job_id = await job_worker.enqueue(db, pieces_service.TYPE_RANGER, params)
    a.etat, a.objet_lie = "en_cours", {"job_id": job_id}
    return True


async def profil_et_dossier(db, utilisateur_id, profil_id: str | None, dossier: str | None) -> tuple[str, str] | None:
    """Le profil (visible par la personne) et le dossier, vérifié SOUS celui du profil — comme la route
    « Ranger », sans HTTP. None si quelque chose ne va pas (la ligne passe « à décider »)."""
    from models.scan import ScanProfil
    from services import scan_proposition, scan_service
    try:
        profil = await db.get(ScanProfil, uuid.UUID(profil_id or ""))
    except ValueError:
        return None
    if profil is None or not scan_proposition.profils_visibles([profil], utilisateur_id):
        return None
    try:
        base = scan_service.resoudre_destination(
            profil.destination, utilisateur=await scan_service.identifiant_utilisateur(db, utilisateur_id))
    except ValueError:
        return None
    d = (dossier or "").strip().replace("\\", "/").rstrip("/") or base
    return (str(profil.id), d) if scan_service.dans_dossier(d, base) else None


async def noter_resultat(db, action_id: str | None, *, resultat: dict | None = None, erreur: str | None = None) -> None:
    """Verdict du job de rangement sur la ligne `en_cours` : faite (avec document et chemin) ou à décider."""
    from models.mail import MailAction
    if not action_id:
        return
    try:
        a = await db.get(MailAction, uuid.UUID(action_id))
    except ValueError:
        a = None
    if a is None or a.etat != "en_cours":
        return
    if erreur:
        _a_decider(a, f"{'archivage' if a.action == 'archiver_ged' else 'rangement'} en échec : {erreur}")
        return
    r = resultat or {}
    a.objet_lie = {**(a.objet_lie or {}), "document_id": r.get("document_id"), "chemin": r.get("chemin"),
                   "deja": bool(r.get("deja"))}
    a.etat, a.faite_le = "faite", _maintenant()


# ─── « Faire quand même » (étape 5) ─────────────────────────────────────────────────────────────

async def forcer(db, a, compte, *, par=None) -> bool:
    """
    Une suite `a_decider` (ou `prevue` encore à blanc) est faite MAINTENANT, à la demande de la personne : son clic
    vaut validation, le seuil de confiance et la règle A2 (expéditeur jamais validé) ne s'appliquent plus. La ligne
    garde qui l'a demandé (`decide_par`) et `objet_lie.force`. Les écritures restent dans la session de l'appelant.
    Lève `ErreurAnnulation` (motif lisible) quand la ligne ne s'y prête pas ou que la suite reste impossible
    (pièce plus à ranger, dossier proposé plus valable…). Vrai si la suite est faite ou partie en tâche de fond.
    """
    from models.mail import MailMessage
    from services.mail import desabonnement
    if a.etat not in ("prevue", "a_decider"):
        raise ErreurAnnulation("Cette suite n'attend plus de décision.")
    if a.action == desabonnement.ACTION:
        # Étape 6 : une sortie Internet ne se force pas d'un clic sur la suite — AVANT toute mutation (la route commite).
        raise ErreurAnnulation(desabonnement.MOTIF_INTERNET)
    m = await db.get(MailMessage, a.mail_id) if a.mail_id else None
    if m is None:
        raise ErreurAnnulation("Le mail n'est plus dans Mes mails.")
    if m.statut is not None:
        _annuler_ligne(a, MOTIF_MAIN)
        raise ErreurAnnulation("Vous avez déjà posé un statut sur ce mail : la suite est annulée, rien à faire.")
    a.mode, a.decide_par, a.etat = "actif", par, "prevue"
    fait = await _dispatcher(db, a, m, compte)
    a.objet_lie = {**(a.objet_lie or {}), "force": True}     # après : chaque exécutant pose son propre objet_lie
    return fait


async def _dispatcher(db, a, m, compte) -> bool:
    from models.mail import MailPiece
    from services.mail import brouillons, desabonnement, objets, suites_boite
    if a.action == "marquer_traite":
        return marquer_traite(a, m)
    if a.action in objets.QUOI:
        return await objets.enfiler(db, a)
    if a.action == brouillons.ACTION:
        return await brouillons.enfiler(db, a)
    if a.action == "ranger_piece":
        try:
            piece = await db.get(MailPiece, uuid.UUID(a.cible or ""))
        except ValueError:
            piece = None
        valides = {_adresse(x) for x in (m.expediteur, m.expediteur_nom) if x}   # le clic vaut validation (A2)
        if await ranger_piece(db, a, m, compte, piece, valides):
            return True
        raise ErreurAnnulation(f"Impossible de ranger cette pièce : {(a.raison or '').rsplit(' — ', 1)[-1]}")
    if a.action in suites_boite.ACTIONS_BOITE:
        # Plan mails-ecrire-boite, étape 5 : archiver dans la GED, classer, corbeille — le clic vaut validation.
        return await suites_boite.forcer(db, a, m, compte)
    if a.action == desabonnement.ACTION_LISTE_NOIRE:
        # Étape 6 : liste noire de la personne (rien ne sort de Matothèque) ; `desinscrire` est refusé plus haut.
        return await desabonnement.liste_noire(db, a, m, compte, par=a.decide_par)
    raise ErreurAnnulation("Suite inconnue.")


# ─── Annulation ───────────────────────────────────────────────────────────────────────────────────

async def annuler(db, a, *, par=None) -> None:
    """Défait la ligne `a` (voir l'en-tête). Les écritures restent dans la session de l'appelant."""
    from models.mail import MailCompte, MailMessage
    from services.mail import brouillons, connexion, corbeille, deplacement, desabonnement, objets, suites_boite
    if a.action == corbeille.ACTION_DEFINITIF:
        raise ErreurAnnulation("Une suppression définitive ne se défait pas : le mail n'existe plus sur le serveur.")
    if a.action == desabonnement.ACTION and a.etat == "faite":
        raise ErreurAnnulation(desabonnement.MOTIF_IRREVERSIBLE)
    if a.etat == "annulee":
        raise ErreurAnnulation("Cette suite est déjà annulée.")
    if a.etat == "en_cours":
        raise ErreurAnnulation("Cette suite est en cours : attendez qu'elle se termine pour l'annuler.")
    if a.etat == "faite":
        if a.action == "marquer_traite":
            m = await db.get(MailMessage, a.mail_id) if a.mail_id else None
            defaire_traite(a, m)
        elif a.action == "ranger_piece":
            await defaire_rangement(db, a)
        elif a.action in objets.QUOI:
            await objets.defaire(db, a)
        elif a.action == brouillons.ACTION:
            brouillons.defaire(a)
        elif a.action == suites_boite.ACTION_ARCHIVER:
            # Étape 5 : le `.eml` archivé par l'automate part en quarantaine, sa fiche est retirée.
            await suites_boite.defaire_archive(db, a)
        elif a.action == desabonnement.ACTION_LISTE_NOIRE:
            # Étape 6 : l'expéditeur sort de la liste noire, le mail n'est plus indésirable.
            m = await db.get(MailMessage, a.mail_id) if a.mail_id else None
            compte = await db.get(MailCompte, a.compte_id)
            await desabonnement.defaire_liste_noire(db, a, m, compte)
        elif a.action in (deplacement.ACTION, corbeille.ACTION_CORBEILLE):
            # Plan mails-ecrire-boite, étapes 3 et 4 : le mail revient d'où il venait, sur le serveur (sort de la corbeille).
            try:
                await deplacement.defaire(db, a)
            except (deplacement.ErreurDeplacement, connexion.ErreurConnexion) as e:
                raise ErreurAnnulation(str(e)) from e
    a.etat, a.annulee_le, a.decide_par = "annulee", _maintenant(), par


def defaire_traite(a, m) -> None:
    """Le statut proposé revient à ce qu'il était — sauf si la personne a posé un statut entre-temps."""
    if m is not None and m.statut is None and m.statut_propose == "traite":
        m.statut_propose = (a.objet_lie or {}).get("avant")


def dossier_quarantaine(chemin: str) -> str:
    """`…/Factures/EDF/f.pdf` → `…/Factures/EDF/DOUBLON-MATOTEQUE` (local ou smb://). PURE."""
    parent = chemin.replace("\\", "/").rsplit("/", 1)[0]
    return f"{parent}/{QUARANTAINE}"


async def defaire_rangement(db, a) -> None:
    """La pièce rangée part en quarantaine (journalisée), sa fiche est retirée, elle redevient à ranger."""
    from models.document import Document
    from models.mail import MailPiece
    from models.reorg import ReorgMove
    from services import scan_service
    try:
        piece = await db.get(MailPiece, uuid.UUID(a.cible or ""))
    except ValueError:
        piece = None
    if piece is None or piece.statut != "range":
        return
    lie = a.objet_lie or {}
    if not lie.get("deja") and piece.chemin:
        nom = piece.chemin.replace("\\", "/").rsplit("/", 1)[-1]
        nouveau = await scan_service.deplacer(db, piece.chemin, dossier_quarantaine(piece.chemin), nom)
        db.add(ReorgMove(batch_id=a.id, document_id=piece.document_id, chemin_source=piece.chemin,
                         chemin_dest=nouveau, origine=ORIGINE_QUARANTAINE))
        if piece.document_id:
            doc = await db.get(Document, piece.document_id)
            if doc is not None:
                await db.delete(doc)
        log.info("PJ de mail rangée par l'automate mise en quarantaine", piece=str(piece.id), chemin=nouveau)
    piece.statut, piece.erreur = "a_ranger", None
    piece.chemin, piece.document_id, piece.range_le = None, None, None
