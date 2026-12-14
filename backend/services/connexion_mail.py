"""
Connexion par un lien reçu par mail (13/12/2026)
================================================
Pour entrer quand le SSO du NAS ne va pas. Le NAS reste la source des droits : mêmes règles qu'une clé d'accès (SSO
accepté il y a moins de 30 jours, rôle et blocage de la fiche), et même session.

- Option éteinte par défaut ; un administrateur l'allume et désigne UNE DE SES boîtes pour l'envoi.
- Chacun ajoute SA propre adresse (session SSO récente), confirmée par un code envoyé à cette adresse : un administrateur
  qui saisirait l'adresse des autres pourrait ouvrir leur session, donc leurs mails et leur agenda. Il peut retirer.
- Lien : 256 bits, empreinte seule en base, 15 min, usage unique (UPDATE conditionnel). Il est porté par le FRAGMENT de
  l'adresse (jamais envoyé au serveur ni journalisé) et ne sert que sur un clic : l'antivirus d'une messagerie qui
  ouvre les liens ne le consomme pas.
- Même réponse que l'adresse soit connue ou non ; l'envoi se fait APRÈS la réponse (le temps ne dit rien non plus).
"""
import secrets
from datetime import timedelta
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from database import AsyncSessionLocal
from logger import get_logger
from models.auth import LienConnexion, SessionAuth, Utilisateur
from models.mail import MailCompte
from services import acces, audit, auth_flux, cles_acces, oidc_service, runtime_config
from services.erreurs_metier import Conflit, Indisponible, Interdit, Introuvable, Invalide, TropDeDemandes
from services.mail import reponse
from services.session_auth import utc as _utc

log = get_logger(__name__)

TTL = timedelta(minutes=15)
MAX_PAR_IP = 5          # demandes par adresse réseau, sur la durée d'un lien
MAX_PAR_PERSONNE = 3    # mails par personne, idem : on ne noie pas sa boîte
MAX_TOTAL = 40          # idem, toutes adresses confondues (borne la table et les envois)
ADRESSE_MAX = 254
PAGE = "/connexion-mail"
CONNEXION, CONFIRMATION = "connexion", "confirmation"
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # sans I, O, 0, 1 : un code se recopie à la main
LONGUEUR_CODE = 8       # 40 bits, et seulement depuis la session de la personne

REFUS = "Ce lien a expiré ou a déjà servi. Demandez-en un nouveau."
REFUS_CODE = "Code incorrect ou expiré. Vérifiez-le, ou demandez-en un nouveau."
REFUS_SESSION = "Pour ajouter votre adresse, reconnectez-vous avec le compte du NAS."
DEJA_PRISE = "Cette adresse sert déjà à une autre personne."
ETEINTE = "La connexion par mail n'est pas activée."


# ─── État et réglages ─────────────────────────────────────────────────────────

def active() -> bool:
    """Option allumée, boîte d'envoi désignée et adresse du site connue (le lien doit mener quelque part)."""
    return (runtime_config.effective("auth_mail_active") == "true" and bool(runtime_config.effective("auth_mail_compte"))
            and oidc_service.configure() and bool(adresse_site()))


def adresse_site() -> str | None:
    """L'adresse du site vient du RÉGLAGE, jamais de la requête : un en-tête Host forgé détournerait le lien."""
    return acces.origine_http(runtime_config.effective("oidc_redirect_uri"))


def _exiger_active() -> None:
    if not active():
        raise Indisponible(ETEINTE)


async def _boite(db: AsyncSession) -> MailCompte | None:
    try:
        ident = UUID(runtime_config.effective("auth_mail_compte"))
    except ValueError:
        return None
    return await db.get(MailCompte, ident)


async def reglages(db: AsyncSession, admin: Utilisateur) -> dict:
    """Pour Paramètres › Authentification : l'option, MES boîtes capables d'envoyer, qui a une adresse."""
    boite = await _boite(db)
    boites = (await db.execute(select(MailCompte).where(
        MailCompte.utilisateur_id == admin.id, MailCompte.smtp_hote.is_not(None), MailCompte.smtp_hote != "")
        .order_by(MailCompte.libelle))).scalars().all()
    personnes = (await db.execute(select(Utilisateur).where(Utilisateur.mail_connexion.is_not(None))
                                  .order_by(Utilisateur.identifiant)
                                  .execution_options(populate_existing=True))).scalars().all()
    return {
        "active": runtime_config.effective("auth_mail_active") == "true",
        "compte_id": str(boite.id) if boite else None,
        "compte_a_un_autre": boite is not None and boite.utilisateur_id != admin.id,
        "boites": [{"id": str(b.id), "libelle": b.libelle, "adresse": b.adresse} for b in boites],
        "personnes": [{"id": str(p.id), "nom": p.nom or p.identifiant, "adresse": p.mail_connexion} for p in personnes],
    }


async def regler(db: AsyncSession, admin: Utilisateur, actif: bool, compte_id: UUID | None) -> None:
    """Allume / éteint, et désigne la boîte d'envoi : une de MES boîtes (ou celle déjà désignée, inchangée)."""
    qui = cles_acces._qui(admin)
    actuelle = await _boite(db)
    if compte_id is not None and (actuelle is None or actuelle.id != compte_id):
        boite = await db.get(MailCompte, compte_id)
        if boite is None or boite.utilisateur_id != admin.id:
            raise Introuvable("Boîte mail introuvable.")
        if not boite.smtp_hote:
            raise Invalide("Cette boîte ne sait pas envoyer (SMTP) : réglez l'envoi dans Mes mails › Mes boîtes.")
    if actif and compte_id is None:
        raise Invalide("Choisissez la boîte qui enverra les liens.")
    if not actif:   # éteindre ferme tout de suite : un lien déjà parti ne vaut plus rien
        await db.execute(delete(LienConnexion).execution_options(synchronize_session=False))
    await runtime_config.set_many(db, {"auth_mail_active": "true" if actif else "false",
                                       "auth_mail_compte": str(compte_id or "")})
    await db.commit()
    log.warning("Connexion par mail réglée", acteur=qui, active=actif)
    await audit.emit("config_authentification", "info", acteur=qui, cible="connexion par mail",
                     message="Connexion par un lien reçu par mail " + ("activée" if actif else "désactivée"))


# ─── Limites et envoi ─────────────────────────────────────────────────────────

async def _compter(db: AsyncSession, *conditions) -> int:
    return (await db.execute(select(func.count()).select_from(LienConnexion).where(*conditions))).scalar_one()


async def _limiter(db: AsyncSession, ip: str, now) -> None:
    """Purge les périmés, puis borne par adresse réseau et au total (429). Ne dépend JAMAIS de l'adresse demandée."""
    await db.execute(delete(LienConnexion).where(LienConnexion.creee < now - TTL)
                     .execution_options(synchronize_session=False))
    if await _compter(db, LienConnexion.ip == ip) >= MAX_PAR_IP or await _compter(db) >= MAX_TOTAL:
        await db.commit()
        log.warning("Connexion par mail : trop de demandes", ip=ip)
        raise TropDeDemandes("Trop de demandes, réessayez dans un quart d'heure.")


async def envoyer(db: AsyncSession, adresse: str, objet: str, texte: str) -> None:
    """Un mail court par la boîte désignée, sans copie dans Envoyés. Lève `ErreurReponse` (motif lisible)."""
    boite = await _boite(db)
    if boite is None:
        raise reponse.ErreurReponse(
            "la boîte qui envoie les liens n'existe plus, un administrateur doit en choisir une autre.")
    msg = reponse.construire(de_nom="Matothèque", de_adresse=boite.adresse, a=[adresse], objet=objet, texte=texte,
                             signature=None, entetes={}, mode="nouveau")
    msg["Auto-Submitted"] = "auto-generated"
    await reponse.envoyer_seul(db, boite, msg)


# ─── Demander un lien, s'en servir ────────────────────────────────────────────

def _normaliser(adresse: object) -> str | None:
    """L'adresse en minuscules, ou None si ce n'en est pas UNE."""
    texte = adresse.strip().lower() if isinstance(adresse, str) else ""
    if not texte or len(texte) > ADRESSE_MAX:
        return None
    try:
        trouvees = reponse.adresses_valides(texte)
    except reponse.ErreurReponse:
        return None
    return texte if trouvees == [texte] else None


async def demander(db: AsyncSession, adresse: object, ip: str, retour: str) -> tuple[UUID, str] | None:
    """
    Prépare un lien. Rend `(personne, jeton)` à envoyer APRÈS la réponse, ou None — que l'appelant ne doit pas
    laisser voir : la personne qui demande reçoit toujours la même réponse.
    """
    _exiger_active()
    now = oidc_service.maintenant()
    await _limiter(db, ip, now)
    propre = _normaliser(adresse)
    user = None
    if propre:
        user = (await db.execute(select(Utilisateur).where(Utilisateur.mail_connexion == propre))).scalar_one_or_none()
    if user is not None and (user.bloque or user.role not in acces.ROLES_PERSONNES):
        log.warning("Connexion par mail : compte bloqué ou sans rôle", identifiant=user.identifiant)
        user = None
    if user is not None and await _compter(db, LienConnexion.utilisateur_id == user.id) >= MAX_PAR_PERSONNE:
        log.warning("Connexion par mail : trop de liens pour cette personne", identifiant=user.identifiant)
        user = None
    jeton = secrets.token_urlsafe(32)
    ident = user.id if user is not None else None
    db.add(LienConnexion(empreinte=oidc_service.hacher_jeton(jeton), usage=CONNEXION, ip=ip, creee=now,
                         utilisateur_id=ident, retour=oidc_service.retour_sur(retour)))
    await db.commit()
    return (ident, jeton) if ident is not None else None


async def envoyer_lien(utilisateur_id: UUID, jeton: str) -> None:
    """Tâche d'après-réponse : le mail. Un échec n'est dit qu'au journal (l'écran, lui, ne sait rien)."""
    async with AsyncSessionLocal() as db:
        user = await db.get(Utilisateur, utilisateur_id)
        if user is None or not user.mail_connexion:
            return
        qui, adresse = cles_acces._qui(user), user.mail_connexion
        try:
            await envoyer(db, adresse, "Votre lien de connexion à Matothèque", (
                f"Bonjour,\n\nPour ouvrir votre session Matothèque, suivez ce lien :\n\n{adresse_site()}{PAGE}#{jeton}\n\n"
                "Il sert une seule fois, pendant 15 minutes.\n\n"
                "Vous n'avez rien demandé ? Ne cliquez pas et ignorez ce mail : sans ce lien, personne n'entre.\n"))
        except Exception as e:  # noqa: BLE001 — hors requête : tout échec doit finir au journal
            motif = str(e) if isinstance(e, reponse.ErreurReponse) else type(e).__name__
            log.error("Lien de connexion non envoyé", identifiant=qui, motif=motif)
            await audit.emit("auth_lien_mail", "error", acteur=qui, auteur=qui, cible="connexion par mail",
                             message=f"Lien de connexion non envoyé : {motif}")
            return
    log.info("Lien de connexion envoyé", identifiant=qui)
    await audit.emit("auth_lien_mail", "success", acteur=qui, auteur=qui, cible="connexion par mail",
                     message=f"Lien de connexion envoyé à {qui}")


async def _consommer(db: AsyncSession, usage: str, secret: str, *conditions):
    """Usage unique ATOMIQUE (deux processus) : l'UPDATE conditionnel est commité avant toute autre vérification."""
    now = oidc_service.maintenant()
    ligne = (await db.execute(update(LienConnexion).where(
        LienConnexion.empreinte == oidc_service.hacher_jeton(secret), LienConnexion.usage == usage,
        LienConnexion.consomme.is_(None), LienConnexion.creee > now - TTL,
        LienConnexion.utilisateur_id.is_not(None), *conditions)
        .values(consomme=now)
        .returning(LienConnexion.utilisateur_id, LienConnexion.retour, LienConnexion.adresse)
        .execution_options(synchronize_session=False))).first()
    await db.commit()
    return ligne


async def terminer(db: AsyncSession, jeton: object) -> tuple[str, str]:
    """Le lien est suivi ET confirmé : ouvre la session. Rend `(jeton de session, adresse de retour)`."""
    _exiger_active()
    ligne = await _consommer(db, CONNEXION, jeton) if isinstance(jeton, str) and 0 < len(jeton) <= 200 else None
    if ligne is None:
        log.warning("Connexion par mail : lien inconnu, périmé ou déjà utilisé")
        raise Interdit(REFUS)
    user = await db.get(Utilisateur, ligne.utilisateur_id, populate_existing=True)
    now = oidc_service.maintenant()
    sso = _utc(user.derniere_connexion_sso) if user is not None else None
    raison = message = None
    if user is None or user.bloque or user.role not in acces.ROLES_PERSONNES or not user.mail_connexion:
        raison, message = "compte bloqué, sans rôle ou adresse retirée", REFUS
    elif sso is None or now - sso > cles_acces.SSO_VALIDE:
        raison, message = "dernière connexion par le NAS trop ancienne", cles_acces.REFUS_SSO_ANCIEN
    qui = cles_acces._qui(user) if user is not None else "inconnu"
    if raison:
        log.warning("Connexion par mail refusée", identifiant=qui, raison=raison)
        await audit.emit("auth_connexion_mail", "error", acteur=qui, cible="connexion par mail",
                         message=f"Connexion par mail refusée : {raison}")
        raise Interdit(message)
    role = user.role
    user.derniere_connexion = now   # PAS `derniere_connexion_sso` : seul le NAS la fait avancer
    session = auth_flux.ouvrir_session(db, user, now, "mail")
    await db.commit()
    log.info("Connexion par mail réussie", identifiant=qui, role=role)
    await audit.emit("auth_connexion_mail", "success", acteur=qui, auteur=qui, cible="connexion par mail",
                     message=f"{qui} connecté par un lien reçu par mail")
    return session, ligne.retour


# ─── Mon adresse ──────────────────────────────────────────────────────────────

def mon_etat(sess: SessionAuth, user: Utilisateur) -> dict:
    return {"active": active(), "adresse": user.mail_connexion, "adresse_nas": user.email,
            "ajout_possible": cles_acces.session_sso_recente(sess)}


async def proposer_adresse(db: AsyncSession, sess: SessionAuth, user: Utilisateur, adresse: str, ip: str) -> str:
    """Envoie un code à l'adresse (échec d'envoi DIT : la personne est connue). Rien ne change avant le code."""
    _exiger_active()
    if not cles_acces.session_sso_recente(sess):
        raise Interdit(REFUS_SESSION)
    propre = _normaliser(adresse)
    if propre is None:
        raise Invalide("Cette adresse mail n'est pas valide.")
    ident, qui = user.id, cles_acces._qui(user)
    if (await db.execute(select(Utilisateur.id).where(
            Utilisateur.mail_connexion == propre, Utilisateur.id != ident))).first() is not None:
        raise Conflit(DEJA_PRISE)
    now = oidc_service.maintenant()
    await _limiter(db, ip, now)
    code = "".join(secrets.choice(ALPHABET) for _ in range(LONGUEUR_CODE))
    db.add(LienConnexion(empreinte=oidc_service.hacher_jeton(f"{ident}:{code}"), usage=CONFIRMATION, ip=ip,
                         creee=now, utilisateur_id=ident, adresse=propre))
    await db.commit()
    try:
        await envoyer(db, propre, "Votre code Matothèque", (
            f"Bonjour,\n\nCode à recopier dans Matothèque pour confirmer cette adresse :\n\n{code[:4]} {code[4:]}\n\n"
            "Il est valable 15 minutes. Vous n'avez rien demandé ? Ignorez ce mail.\n"))
    except Exception as e:  # noqa: BLE001 — la personne doit savoir que le code n'arrivera pas
        motif = str(e) if isinstance(e, reponse.ErreurReponse) else "la boîte d'envoi ne répond pas."
        log.error("Code de confirmation non envoyé", identifiant=qui, erreur=type(e).__name__, motif=motif)
        raise Indisponible(f"Le mail n'est pas parti : {motif}") from e
    return propre


async def _oublier_liens(db: AsyncSession, utilisateur_id: UUID) -> None:
    """Les liens partis vers l'ancienne adresse ne valent plus rien."""
    await db.execute(delete(LienConnexion).where(LienConnexion.utilisateur_id == utilisateur_id)
                     .execution_options(synchronize_session=False))


async def confirmer_adresse(db: AsyncSession, sess: SessionAuth, user: Utilisateur, code: str) -> str:
    """Le code reçu confirme l'adresse : elle reçoit désormais les liens de connexion."""
    _exiger_active()
    if not cles_acces.session_sso_recente(sess):
        raise Interdit(REFUS_SESSION)
    ident, qui = user.id, cles_acces._qui(user)
    propre = "".join(code.split()).upper()
    ligne = await _consommer(db, CONFIRMATION, f"{ident}:{propre}", LienConnexion.utilisateur_id == ident)
    if ligne is None:
        raise Invalide(REFUS_CODE)
    try:
        await db.execute(update(Utilisateur).where(Utilisateur.id == ident).values(mail_connexion=ligne.adresse)
                         .execution_options(synchronize_session=False))
        await _oublier_liens(db, ident)
        await db.commit()
    except IntegrityError:   # prise entre-temps par quelqu'un d'autre
        await db.rollback()
        raise Conflit(DEJA_PRISE) from None
    await audit.emit("auth_adresse_mail", "info", acteur=qui, cible="connexion par mail",
                     message=f"{qui} peut se connecter par un lien reçu par mail")
    return ligne.adresse


async def retirer_adresse(db: AsyncSession, utilisateur_id: UUID, par: str) -> None:
    """La personne elle-même, ou un administrateur. Les liens en attente tombent aussi."""
    res = await db.execute(update(Utilisateur).where(
        Utilisateur.id == utilisateur_id, Utilisateur.mail_connexion.is_not(None)).values(mail_connexion=None)
        .execution_options(synchronize_session=False))
    if not res.rowcount:
        raise Introuvable("Aucune adresse à retirer.")
    await _oublier_liens(db, utilisateur_id)
    await db.commit()
    await audit.emit("auth_adresse_mail", "info", acteur=par, cible="connexion par mail",
                     message="Adresse de connexion par mail retirée")
