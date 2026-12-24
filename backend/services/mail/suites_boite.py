"""
Suites qui ÉCRIVENT — dans la boîte (classer, corbeille) et dans la GED (archiver) : plan mails-ecrire-boite,
étape 5 (24/12/2026)
=====================================================================================================================
Le traitement automatique (`traitement.py`) savait marquer traité, ranger une pièce jointe, créer une tâche ou un
rendez-vous, préparer un brouillon : rien qui touche la boîte. Ce module ajoute trois suites qui, elles, écrivent :

| Suite             | Quand (décisions B2, B3, B7 du plan)                                                   | Interrupteur             |
|-------------------|-----------------------------------------------------------------------------------------|--------------------------|
| `archiver_ged`    | catégorie à archiver (`mail_auto_archiver_categories` : Factures, Banque, Santé,        | `mail_auto_archiver`     |
|                   | Administratif par défaut) ; le `.eml` va À CÔTÉ des pièces jointes rangées, sinon dans   |                          |
|                   | `Mails/<Catégorie>/<AAAA>` sous la racine réglée — seulement si ce dossier a déjà servi   |                          |
|                   | à archiver un mail à la main ; sinon « à décider »                                       |                          |
| `classer_dossier` | catégorie à classer (`mail_auto_classer_categories`) vers le dossier où LA PERSONNE a    | `mail_auto_ecrire_boite` |
|                   | déjà classé un mail de cette catégorie à la main (B3) ; jamais appris → « à décider »    |                          |
| `supprimer`       | indésirables CONFIRMÉS (par vous, votre liste noire, une règle — jamais l'IA seule) de   | `mail_auto_ecrire_boite` |
|                   | plus de 7 jours ; lettres d'info marquées traitées depuis plus de 90 jours ; un mail      |                          |
|                   | archivé dans la GED et traité depuis 90 jours. Jamais une facture, un relevé, un mail de  |                          |
|                   | santé, administratif, de famille, prioritaire ou un rendez-vous non archivé              |                          |

Et la **purge de la corbeille** : les mails de la corbeille de plus de `mail_auto_corbeille_jours` jours (30 ; 0 =
jamais) sont supprimés définitivement, trace gardée 30 jours, pièces jointes non rangées protégées (`corbeille.vider`).

Mêmes garde-fous que les autres suites — mode global, catégorie ouverte (A1), boîte ouverte par sa personne (A4) —
PLUS l'interrupteur de la famille : éteint, ces suites n'existent pas (rien n'est montré, rien n'est fait) ; allumé,
elles sont écrites et suivent le mode (à blanc : montrées ; actif : faites). Dans un même mail, l'archivage passe
d'abord : le classement et la corbeille attendent qu'il soit fait. Une pièce jointe pas rangée et pas archivée bloque
la corbeille (« à décider »). Un échec de connexion laisse les lignes `prevue` : elles sont reportées à la passe
suivante. Rien n'est jamais supprimé définitivement d'un geste automatique hors de la corbeille.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from logger import get_logger
from services.mail import archive, connexion, corbeille, deplacement, execution
from services.mail import dossiers as dossiers_imap

log = get_logger(__name__)

ACTION_ARCHIVER = "archiver_ged"
ACTION_CLASSER = deplacement.ACTION             # classer_dossier
ACTION_SUPPRIMER = corbeille.ACTION_CORBEILLE   # supprimer (= mettre à la corbeille)
ACTIONS_BOITE = (ACTION_ARCHIVER, ACTION_CLASSER, ACTION_SUPPRIMER)
MODE_ACTIF = "actif"
INDESIRABLES_JOURS = 7
LETTRES_JOURS = 90
CORBEILLE_JOURS_DEFAUT = 30
CORBEILLE_JOURS_MAX = 3650
LOT_MAX = 200
ARCHIVER_DEFAUT = "factures,banque,sante,administratif"
JAMAIS_SUPPRIMEES = ("factures", "banque", "sante", "administratif", "famille", "prioritaire", "rendez_vous")
#: Verdict « indésirable » tenu pour CONFIRMÉ : posé par la personne, ou par une règle (sa liste noire, le dossier
#: Spam du fournisseur, les en-têtes) — jamais par l'IA locale seule.
INDESIRABLE_CONFIRME = ("utilisateur", "regle")
USAGES_FERMES_AU_CLASSEMENT = ("inbox", "junk", "trash")
RAISON_ARCHIVER_PIECES = "archivé seul : à côté de ses pièces jointes rangées"
RAISON_ARCHIVER_DOSSIER = "archivé seul : dossier déjà utilisé pour archiver"
RAISON_CLASSER = "classé seul : dossier déjà utilisé par vous pour cette catégorie"
RAISON_INDESIRABLE = f"indésirable confirmé depuis plus de {INDESIRABLES_JOURS} jours"
RAISON_LETTRE = f"lettre d'info traitée depuis plus de {LETTRES_JOURS} jours"
RAISON_ARCHIVE = f"archivé dans la GED et traité depuis plus de {LETTRES_JOURS} jours"
RAISON_PURGE = "purge automatique de la corbeille"
MOTIF_SANS_DOSSIER = "aucun dossier appris : classez un mail de cette catégorie à la main une fois, Matothèque suivra"
MOTIF_SANS_CORBEILLE = "aucune corbeille connue sur cette boîte : créez un dossier « Corbeille »"
MOTIF_SANS_RACINE = "pas de pièce jointe rangée et aucune racine d'archivage réglée"
MOTIF_ARCHIVE_ANNULEE = "vous aviez annulé l'archivage de ce mail"
MOTIF_ARCHIVE_ATTEND = "l'archivage dans la GED attend votre décision"


# ─── Pur ──────────────────────────────────────────────────────────────────────────────────────────

def _maintenant() -> datetime:
    return datetime.now(tz=timezone.utc)


def lire_bool(texte: str | None) -> bool:
    return (texte or "").strip().lower() in ("1", "oui", "true", "on")


def lire_jours(texte: str | None) -> int:
    """« 30 » → 30 ; vide ou illisible → 30 ; borné à [0, 3650]. 0 = jamais."""
    try:
        v = int((texte or "").strip() or CORBEILLE_JOURS_DEFAUT)
    except ValueError:
        v = CORBEILLE_JOURS_DEFAUT
    return min(CORBEILLE_JOURS_MAX, max(0, v))


def reglages() -> dict:
    from services import runtime_config
    from services.mail.traitement import lire_categories
    return {"ecrire_boite": lire_bool(runtime_config.effective("mail_auto_ecrire_boite")),
            "archiver": lire_bool(runtime_config.effective("mail_auto_archiver")),
            "classer_categories": lire_categories(runtime_config.effective("mail_auto_classer_categories")),
            "archiver_categories": lire_categories(runtime_config.effective("mail_auto_archiver_categories")),
            "corbeille_jours": lire_jours(runtime_config.effective("mail_auto_corbeille_jours"))}


def interrupteur(action: str, rb: dict) -> bool:
    """Vrai si la famille de cette action est allumée (une action d'une autre famille l'est toujours)."""
    if action == ACTION_ARCHIVER:
        return bool(rb.get("archiver"))
    if action in (ACTION_CLASSER, ACTION_SUPPRIMER):
        return bool(rb.get("ecrire_boite"))
    return True


def mode_de(action: str, mode: str, rb: dict) -> str:
    """Le mode d'une ligne : celui du mail — sauf une suite d'écriture dont l'interrupteur est éteint : à blanc."""
    return mode if interrupteur(action, rb) else "a_blanc"


def age_jours(quand: datetime | None, maintenant: datetime) -> float | None:
    if quand is None:
        return None
    quand = quand if quand.tzinfo else quand.replace(tzinfo=timezone.utc)
    return (maintenant - quand).total_seconds() / 86400


def indesirable_confirme(m) -> bool:
    return m.indesirable is True and m.indesirable_par in INDESIRABLE_CONFIRME


def motif_suppression(m, statut_effectif: str | None, archivee: bool, maintenant: datetime) -> str | None:
    """PURE (B2) : la raison de mettre ce mail à la corbeille, ou None. Seulement depuis la réception ou le Spam."""
    if m.dossier not in (dossiers_imap.NOM_CACHE_INBOX, dossiers_imap.NOM_CACHE_SPAM) or m.statut is not None:
        return None
    age = age_jours(m.date, maintenant)
    if age is None:
        return None
    if indesirable_confirme(m):
        return RAISON_INDESIRABLE if age > INDESIRABLES_JOURS else None
    if m.indesirable or statut_effectif != "traite" or age <= LETTRES_JOURS:
        return None
    if m.categorie == "lettres_info":
        return RAISON_LETTRE
    return RAISON_ARCHIVE if archivee else None


def dossier_archive(m, pieces_du_mail: list, racine: str, dossiers_manuels: set, *, force: bool = False) -> tuple:
    """PURE (B7) : (dossier, raison) où archiver seul, ou (None, motif « à décider »). `force` = clic de la personne :
    un dossier sous la racine n'a plus besoin d'avoir déjà servi."""
    rangees = sorted((p for p in pieces_du_mail if p.statut == "range" and p.chemin),
                     key=lambda p: (p.range_le is None, p.range_le), reverse=True)
    if rangees:
        return archive._parent(rangees[0].chemin), RAISON_ARCHIVER_PIECES
    if not racine:
        return None, MOTIF_SANS_RACINE
    d = archive.dossier_sous_racine(racine, m.categorie, m.date)
    if force or d in dossiers_manuels:
        return d, RAISON_ARCHIVER_DOSSIER
    return None, f"le dossier « {d} » n'a encore jamais servi à archiver un mail : archivez-en un à la main une fois"


def piece_bloquante(pieces_du_mail: list, archivee: bool) -> str | None:
    """Le nom d'une pièce jointe pas rangée (le mail n'étant pas archivé), ou None — même règle que la corbeille."""
    if archivee:
        return None
    return next((p.nom for p in pieces_du_mail if p.statut in corbeille.NON_RANGEES), None)


# ─── Ce que la personne a déjà fait (B3, B7) ──────────────────────────────────────────────────────

async def dossiers_appris(db, compte) -> dict[str, str]:
    """{catégorie: nom du dossier serveur} — le dernier classement fait À LA MAIN par la personne, par catégorie,
    parmi les dossiers qui existent encore et peuvent recevoir des mails (B3)."""
    from models.mail import MailAction, MailDossier
    valides = set((await db.execute(select(MailDossier.nom).where(
        MailDossier.compte_id == compte.id, MailDossier.selectionnable.is_(True),
        MailDossier.usage.is_(None) | MailDossier.usage.not_in(USAGES_FERMES_AU_CLASSEMENT)))).scalars().all())
    rows = (await db.execute(select(MailAction.categorie, MailAction.cible).where(
        MailAction.compte_id == compte.id, MailAction.action == ACTION_CLASSER, MailAction.mode == deplacement.MODE_MANUEL,
        MailAction.etat == "faite", MailAction.categorie.is_not(None)).order_by(MailAction.faite_le.desc()))).all()
    out: dict[str, str] = {}
    for categorie, cible in rows:
        if categorie not in out and cible in valides:
            out[categorie] = cible
    return out


async def dossiers_archives_manuels(db, compte) -> set[str]:
    """Les dossiers où la personne a archivé un mail ELLE-MÊME (archives faites, moins celles de l'automate)."""
    from models.mail import MailAction, MailArchive
    auto = set()
    for lie in (await db.execute(select(MailAction.objet_lie).where(
            MailAction.compte_id == compte.id, MailAction.action == ACTION_ARCHIVER,
            MailAction.etat.in_(("faite", "en_cours"))))).scalars().all():
        if (lie or {}).get("archive_id"):
            auto.add(lie["archive_id"])
    rows = (await db.execute(select(MailArchive.id, MailArchive.dossier).where(
        MailArchive.compte_id == compte.id, MailArchive.statut == "archive", MailArchive.dossier.is_not(None)))).all()
    return {dossier for aid, dossier in rows if str(aid) not in auto}


async def _archives_par_mail(db, mail_ids: list) -> dict:
    from models.mail import MailArchive
    if not mail_ids:
        return {}
    rows = (await db.execute(select(MailArchive.mail_id, MailArchive.statut).where(
        MailArchive.mail_id.in_(mail_ids), MailArchive.statut != "annule"))).all()
    return dict(rows)


async def _indesirables_confirmes(db, compte, maintenant: datetime, deja_vus: set) -> list:
    """Les indésirables confirmés de plus de 7 jours de la boîte (hors du lot courant), les plus vieux d'abord."""
    from models.mail import MailMessage
    limite = maintenant - timedelta(days=INDESIRABLES_JOURS)
    if not db.bind.dialect.name.startswith("postgres"):
        limite = limite.replace(tzinfo=None)      # SQLite (tests) compare des chaînes
    rows = (await db.execute(select(MailMessage).where(
        MailMessage.compte_id == compte.id, MailMessage.indesirable.is_(True),
        MailMessage.indesirable_par.in_(INDESIRABLE_CONFIRME), MailMessage.statut.is_(None),
        MailMessage.dossier.in_((dossiers_imap.NOM_CACHE_INBOX, dossiers_imap.NOM_CACHE_SPAM)),
        MailMessage.date < limite).order_by(MailMessage.date).limit(LOT_MAX))).scalars().all()
    return [m for m in rows if m.id not in deja_vus]


# ─── Écrire les suites ────────────────────────────────────────────────────────────────────────────

def _ajouter(db, c, m, actions: list, deja: set, *, action: str, cible: str, raison: str, etat: str, mode: str) -> dict:
    from models.mail import MailAction
    a = MailAction(compte_id=c.id, mail_id=m.id, action=action, cible=cible, raison=raison, confiance=None, etat=etat,
                   mode=mode, categorie=m.categorie, objet=m.objet, expediteur=m.expediteur)
    db.add(a)
    actions.append(a)
    deja.add((m.id, action, cible))
    return {"ecrites": 1, "a_decider": int(etat == "a_decider")}


def _cumuler(bilan: dict, ajout: dict) -> None:
    for k in ("ecrites", "a_decider"):
        bilan[k] += ajout.get(k, 0)


def _a_deja(deja: set, mail_id, action: str) -> bool:
    return any(k[0] == mail_id and k[1] == action for k in deja)


async def ecrire(db, c, lot: list, pieces: list, actions: list, r: dict, rb: dict, *, maintenant=None) -> dict:
    """
    Ajoute à `actions` (et à la session) les suites d'écriture manquantes des mails du `lot` et des indésirables
    confirmés de la boîte. Rend {ecrites, a_decider, mails, pieces} — `mails` et `pieces` : les indésirables
    ajoutés et leurs pièces, pour l'exécution. Rejouable : une suite déjà écrite (mail, action) ne l'est pas deux fois.
    """
    from models.mail import MailPiece
    from services.mail import traitement
    bilan = {"ecrites": 0, "a_decider": 0, "mails": [], "pieces": []}
    if not (rb["archiver"] or rb["ecrire_boite"]):
        return bilan
    maintenant = maintenant or _maintenant()
    boite = bool(c.traitement_auto)
    pieces_par_mail: dict = {}
    for p in pieces:
        pieces_par_mail.setdefault(p.mail_id, []).append(p)
    deja = {(a.mail_id, a.action, a.cible) for a in actions}
    archiver = rb["archiver"] and bool(rb["archiver_categories"])
    classer = rb["ecrire_boite"] and bool(rb["classer_categories"])
    archives = await _archives_par_mail(db, [m.id for m in lot])
    racine, manuels = (archive.racine_reglee(), await dossiers_archives_manuels(db, c)) if archiver else ("", set())
    appris = await dossiers_appris(db, c) if classer else {}
    corb = None
    if rb["ecrire_boite"]:
        try:
            corb = await corbeille.corbeille_de(db, c)
        except corbeille.ErreurCorbeille:
            corb = None

    def _supprimer(m, mode: str, statut_effectif, archivee: bool) -> None:
        motif = motif_suppression(m, statut_effectif, archivee, maintenant)
        if motif is None or _a_deja(deja, m.id, ACTION_SUPPRIMER):
            return
        bloque = piece_bloquante(pieces_par_mail.get(m.id, []), archivee)
        if corb is None:
            etat, cible, raison = "a_decider", "", f"{motif} — {MOTIF_SANS_CORBEILLE}"
        elif bloque:
            etat, cible, raison = "a_decider", corb.nom, (f"{motif} — pièce jointe « {bloque} » pas rangée dans la GED : "
                                                           "rangez-la ou archivez le mail")
        else:
            etat, cible, raison = "prevue", corb.nom, motif
        _cumuler(bilan, _ajouter(db, c, m, actions, deja, action=ACTION_SUPPRIMER, cible=cible, raison=raison,
                                 etat=etat, mode=mode))

    for m in lot:
        mode = traitement.mode_effectif(r["mode"], m.categorie, r["categories"], boite)
        archivee = archives.get(m.id) == "archive"
        if archiver and m.categorie in rb["archiver_categories"] and m.id not in archives \
                and not _a_deja(deja, m.id, ACTION_ARCHIVER):
            dossier, raison = dossier_archive(m, pieces_par_mail.get(m.id, []), racine, manuels)
            _cumuler(bilan, _ajouter(db, c, m, actions, deja, action=ACTION_ARCHIVER, cible="", raison=raison,
                                     etat="prevue" if dossier else "a_decider", mode=mode_de(ACTION_ARCHIVER, mode, rb)))
        if classer and m.categorie in rb["classer_categories"] and m.dossier == dossiers_imap.NOM_CACHE_INBOX \
                and not _a_deja(deja, m.id, ACTION_CLASSER):
            cible = appris.get(m.categorie)
            _cumuler(bilan, _ajouter(db, c, m, actions, deja, action=ACTION_CLASSER, cible=cible or "",
                                     raison=RAISON_CLASSER if cible else MOTIF_SANS_DOSSIER,
                                     etat="prevue" if cible else "a_decider", mode=mode_de(ACTION_CLASSER, mode, rb)))
        if rb["ecrire_boite"]:
            _supprimer(m, mode_de(ACTION_SUPPRIMER, mode, rb), m.statut or m.statut_propose, archivee)

    if rb["ecrire_boite"]:
        # Les indésirables ne sont pas dans le lot des suites (ils n'ont pas de catégorie ouverte) : la corbeille,
        # pour eux, ne dépend que du mode, de la boîte ouverte et de l'interrupteur.
        mode_ind = traitement.mode_effectif(r["mode"], "indesirable", ("indesirable",), boite)
        vieux = await _indesirables_confirmes(db, c, maintenant, {m.id for m in lot})
        if vieux:
            from models.mail import MailAction
            ids = [m.id for m in vieux]
            for a in (await db.execute(select(MailAction).where(MailAction.mail_id.in_(ids)))).scalars().all():
                if (a.mail_id, a.action, a.cible) not in deja:
                    actions.append(a)
                    deja.add((a.mail_id, a.action, a.cible))
                if a.action == ACTION_SUPPRIMER and a.etat in ("prevue", "a_decider"):
                    a.mode = mode_de(ACTION_SUPPRIMER, mode_ind, rb)      # le mode suit les réglages du moment
            pj = (await db.execute(select(MailPiece).where(MailPiece.mail_id.in_(ids)))).scalars().all()
            for p in pj:
                pieces_par_mail.setdefault(p.mail_id, []).append(p)
            bilan["pieces"] = list(pj)
            for m in vieux:
                _supprimer(m, mode_de(ACTION_SUPPRIMER, mode_ind, rb), None, False)
            bilan["mails"] = list(vieux)
    return bilan


# ─── Exécuter ─────────────────────────────────────────────────────────────────────────────────────

async def _archiver(db, a, m, compte, pieces_du_mail: list, manuels: set, *, force: bool = False) -> bool | None:
    """Met l'archivage en file (`mail_archiver`, avec `action_id` pour le verdict). Vrai = parti ou déjà fait ;
    Faux = à décider ; None = reporté (une archive est déjà en cours par ailleurs)."""
    from services import job_worker
    existante = await archive.archive_du_mail(db, m)
    if existante is not None and existante.statut == "archive":
        a.objet_lie = {**(a.objet_lie or {}), "archive_id": str(existante.id),
                       "document_id": str(existante.document_id) if existante.document_id else None,
                       "chemin": existante.chemin, "deja": True}
        a.etat, a.faite_le = "faite", _maintenant()
        return True
    if existante is not None and existante.statut == "en_cours":
        return None
    if existante is not None and existante.statut == "annule" and not force:
        execution._a_decider(a, MOTIF_ARCHIVE_ANNULEE)
        return False
    dossier, raison = dossier_archive(m, pieces_du_mail, archive.racine_reglee(), manuels, force=force)
    if not dossier:
        execution._a_decider(a, raison)
        return False
    arch = archive.preparer(db, existante, compte, m, dossier=dossier, nom=None)
    await db.flush()
    job_id = await job_worker.enqueue(db, archive.TYPE_JOB, {"archive_id": str(arch.id), "action_id": str(a.id)})
    a.raison, a.etat = raison, "en_cours"
    a.objet_lie = {**(a.objet_lie or {}), "job_id": job_id, "archive_id": str(arch.id), "dossier": dossier}
    return True


async def _dossiers_de(db, compte) -> dict:
    from models.mail import MailDossier
    rows = (await db.execute(select(MailDossier).where(MailDossier.compte_id == compte.id))).scalars().all()
    return {d.nom: d for d in rows}


async def _deplacer_groupe(db, compte, action: str, cible: str, paires: list, dossiers: dict, bilan: dict) -> None:
    """Un groupe (action, dossier cible) : un seul aller-retour serveur pour tous ses mails."""
    d = dossiers.get(cible)
    if d is None or not d.selectionnable:
        for a, _m in paires:
            execution._a_decider(a, f"le dossier « {cible} » n'existe plus sur le serveur")
        bilan["a_decider"] += len(paires)
        return
    if action == ACTION_SUPPRIMER and not corbeille.est_corbeille(d):
        for a, _m in paires:
            execution._a_decider(a, f"« {cible} » n'est plus la corbeille de cette boîte")
        bilan["a_decider"] += len(paires)
        return
    await db.flush()      # les lignes `prevue` doivent être en base : `_journal` les réutilise (unicité mail/action/cible)
    try:
        faites = await deplacement.deplacer(db, compte, [m for _a, m in paires], d, action=action, raison=None, mode=MODE_ACTIF)
    except (deplacement.ErreurDeplacement, connexion.ErreurConnexion) as e:
        log.warning("Suite d'écriture reportée", compte=str(compte.id), action=action, vers=cible, erreur=str(e))
        bilan["reportees"] += len(paires)
        return
    bilan["executees"] += len(faites)
    for a, _m in paires:
        if a.etat == "prevue":          # déjà dans ce dossier (déplacé par le téléphone, par exemple) : rien à faire
            execution._annuler_ligne(a, "le mail était déjà dans ce dossier")


async def executer_lot(db, compte, actions: list, mails_par_id: dict, pieces_par_id: dict) -> dict:
    """
    Fait les lignes `prevue` + `actif` des trois suites. L'archivage d'abord (mis en file) ; le classement et la
    corbeille d'un mail attendent que son archivage soit fait ; groupés par dossier cible (un aller-retour serveur
    par groupe). Rend {executees, a_decider, reportees}. Les écritures restent dans la session de l'appelant.
    """
    bilan = {"executees": 0, "a_decider": 0, "reportees": 0}
    ouvertes = [a for a in actions if a.etat == "prevue" and a.mode == MODE_ACTIF and a.action in ACTIONS_BOITE
                and a.mail_id in mails_par_id]
    if not ouvertes:
        return bilan
    pieces_par_mail: dict = {}
    for p in pieces_par_id.values():
        pieces_par_mail.setdefault(p.mail_id, []).append(p)
    manuels = None
    for a in [a for a in ouvertes if a.action == ACTION_ARCHIVER]:
        if manuels is None:
            manuels = await dossiers_archives_manuels(db, compte)
        r = await _archiver(db, a, mails_par_id[a.mail_id], compte, pieces_par_mail.get(a.mail_id, []), manuels)
        bilan["executees" if r else ("reportees" if r is None else "a_decider")] += 1
    en_archivage = {a.mail_id for a in actions if a.action == ACTION_ARCHIVER and a.etat in ("prevue", "en_cours")}
    attend = {a.mail_id for a in actions if a.action == ACTION_ARCHIVER and a.etat == "a_decider"}
    groupes: dict[tuple[str, str], list] = {}
    for a in [a for a in ouvertes if a.action in (ACTION_CLASSER, ACTION_SUPPRIMER)]:
        if a.mail_id in en_archivage:
            bilan["reportees"] += 1
            continue
        if a.action == ACTION_SUPPRIMER and a.mail_id in attend:
            execution._a_decider(a, MOTIF_ARCHIVE_ATTEND)
            bilan["a_decider"] += 1
            continue
        groupes.setdefault((a.action, a.cible or ""), []).append((a, mails_par_id[a.mail_id]))
    if groupes:
        dossiers = await _dossiers_de(db, compte)
        for (action, cible), paires in groupes.items():
            await _deplacer_groupe(db, compte, action, cible, paires, dossiers, bilan)
    return bilan


# ─── « Faire quand même » et annulation ───────────────────────────────────────────────────────────

async def forcer(db, a, m, compte) -> bool:
    """La suite est tentée MAINTENANT sur le clic de la personne (qui vaut validation : dossier sous la racine
    jamais utilisé, pièce jointe pas rangée). Lève `ErreurAnnulation` si elle reste impossible."""
    from models.mail import MailPiece
    if a.action == ACTION_ARCHIVER:
        pj = (await db.execute(select(MailPiece).where(MailPiece.mail_id == m.id))).scalars().all()
        r = await _archiver(db, a, m, compte, list(pj), await dossiers_archives_manuels(db, compte), force=True)
        if r is None:
            raise execution.ErreurAnnulation("L'archivage de ce mail est déjà en cours : attendez qu'il se termine.")
        if not r:
            raise execution.ErreurAnnulation(f"Impossible d'archiver ce mail : {(a.raison or '').rsplit(' — ', 1)[-1]}")
        return True
    if a.action == ACTION_SUPPRIMER and not a.cible:
        try:
            a.cible = (await corbeille.corbeille_de(db, compte)).nom
        except corbeille.ErreurCorbeille as e:
            raise execution.ErreurAnnulation(str(e)) from e
    if a.action == ACTION_CLASSER and not a.cible:
        raise execution.ErreurAnnulation("Aucun dossier appris pour cette catégorie : classez ce mail à la main, "
                                         "Matothèque s'en souviendra pour les suivants.")
    d = (await _dossiers_de(db, compte)).get(a.cible or "")
    if d is None:
        raise execution.ErreurAnnulation(f"Le dossier « {a.cible} » n'existe plus sur le serveur.")
    await db.flush()
    try:
        faites = await deplacement.deplacer(db, compte, [m], d, action=a.action, raison=None, mode=MODE_ACTIF)
    except (deplacement.ErreurDeplacement, connexion.ErreurConnexion) as e:
        raise execution.ErreurAnnulation(str(e)) from e
    if not faites:
        raise execution.ErreurAnnulation("Le mail est déjà dans ce dossier.")
    return True


async def defaire_archive(db, a) -> None:
    """Annuler un archivage fait par l'automate : le `.eml` part en quarantaine, sa fiche est retirée (même geste
    qu'« Annuler l'archivage » à la main). Une archive déjà annulée ou disparue : rien à défaire."""
    from models.mail import MailArchive
    aid = (a.objet_lie or {}).get("archive_id")
    arch = await db.get(MailArchive, uuid.UUID(aid)) if aid else None
    if arch is None or arch.statut != "archive":
        return
    await archive.annuler(db, arch)


# ─── Purge de la corbeille ────────────────────────────────────────────────────────────────────────

async def purger_corbeille(db, compte, r: dict, rb: dict, *, maintenant=None) -> dict | None:
    """Supprime définitivement, du serveur, les mails de la corbeille de plus de N jours — seulement en mode actif,
    interrupteur allumé, boîte ouverte, et s'il y a quelque chose d'assez vieux dans le cache (pas d'aller-retour
    serveur pour rien). Rend le bilan de `corbeille.vider`, ou None si rien n'était à faire."""
    from models.mail import MailMessage
    jours = rb.get("corbeille_jours", 0)
    if r.get("mode") != MODE_ACTIF or not rb.get("ecrire_boite") or not compte.traitement_auto or jours <= 0:
        return None
    try:
        corb = await corbeille.corbeille_de(db, compte)
    except corbeille.ErreurCorbeille:
        return None
    limite = (maintenant or _maintenant()) - timedelta(days=jours)
    if not db.bind.dialect.name.startswith("postgres"):
        limite = limite.replace(tzinfo=None)
    vieux = (await db.execute(select(func.count()).select_from(MailMessage).where(
        MailMessage.compte_id == compte.id, MailMessage.dossier == dossiers_imap.nom_cache(corb),
        MailMessage.date < limite))).scalar() or 0
    if not vieux:
        return None
    try:
        bilan = await corbeille.vider(db, compte, corb, par=None, jours=jours, confirmation=corbeille.CONFIRMATION,
                                      raison=RAISON_PURGE, mode=MODE_ACTIF)
    except (corbeille.ErreurCorbeille, connexion.ErreurConnexion) as e:
        log.warning("Purge de la corbeille reportée", compte=str(compte.id), erreur=str(e))
        return {"erreur": str(e)}
    log.info("Corbeille purgée par l'automate", compte=str(compte.id), jours=jours, supprimes=bilan["supprimes"],
             gardes=bilan["gardes"])
    return {k: bilan[k] for k in ("supprimes", "gardes")}
