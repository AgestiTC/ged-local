"""
Désabonnement PROPOSÉ (plan mails-ecrire-boite, étape 6 — décision B4 : « proposé + lot confirmé, jamais automatique »)
=========================================================================================================================
Le désabonnement est une SORTIE INTERNET : Matothèque le propose, la personne le confirme — jamais seul.

- **Proposer** : règle « lettre d'info jamais ouverte » — au moins `MIN_MAILS` lettres d'un même expéditeur sur
  `FENETRE_JOURS` jours, AUCUNE ouverte (drapeau `\\Seen` relu par la relève), et un moyen de se désinscrire → une suite
  `desinscrire` **toujours à décider** sur la lettre la plus récente qui porte le lien. Une lettre ouverte ou moins de
  lettres : la proposition s'annule d'elle-même ; un refus (« Ne rien faire ») est gardé.
- **Faire** : depuis « Mes abonnements » (une ligne ou un lot, UNE confirmation), par la route — un clic RFC 8058
  (POST du serveur, destination publique vérifiée), sinon le `mailto:` ENVOYÉ depuis la boîte de la personne (SMTP
  existant), sinon le lien rendu au navigateur. « Faire quand même » sur la suite est refusé : il renvoie vers
  « Mes abonnements » (la confirmation ne se négocie pas).
- **Après** : « désabonné le … » retenu (`mail_desabonnements`) ; une lettre qui revient `RETOUR_JOURS` jours plus tard
  → suite `marquer_indesirable` à décider (Faire = liste noire, comme « Toujours indésirable ») ; la mise à la
  corbeille des lettres de l'expéditeur est proposée par l'interface (route `supprimer` existante).
"""
from __future__ import annotations

import email.utils
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from urllib.parse import parse_qs, unquote, urlsplit

from sqlalchemy import select

from logger import get_logger

log = get_logger(__name__)

ACTION = "desinscrire"
ACTION_LISTE_NOIRE = "marquer_indesirable"
MIN_MAILS = 5
FENETRE_JOURS = 60
RETOUR_JOURS = 15
LOT_MAX = 50
MODE_UN_CLIC, MODE_MAILTO, MODE_LIEN = "un_clic", "mailto", "lien"
SUJET_DEFAUT = "unsubscribe"
OUVERTS = ("prevue", "a_decider")
MOTIF_OUVERTE = "une lettre de cet expéditeur a été ouverte"
MOTIF_MOINS = f"moins de {MIN_MAILS} lettres sur {FENETRE_JOURS} jours"
MOTIF_INTERNET = ("La désinscription est une sortie Internet : elle se fait depuis « Mes abonnements », avec votre "
                  "accord — une ligne ou toute une sélection, une seule confirmation.")
MOTIF_IRREVERSIBLE = "Une désinscription envoyée ne se défait pas : réabonnez-vous chez l'expéditeur."
_MIN = datetime.min.replace(tzinfo=timezone.utc)


class ErreurDesinscription(Exception):
    """Motif lisible + code HTTP à rendre tel quel."""

    def __init__(self, detail: str, code: int = 400):
        super().__init__(detail)
        self.detail, self.code = detail, code


def _maintenant() -> datetime:
    return datetime.now(tz=timezone.utc)


def _utc(d: datetime | None) -> datetime:
    if d is None:
        return _MIN
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def cle(expediteur: str | None) -> str:
    return (expediteur or "").strip().lower()


def raison_proposition(nb: int) -> str:
    return f"{nb} lettres en {FENETRE_JOURS} jours, aucune ouverte — se désinscrire ?"


def raison_retour(jours: int) -> str:
    return f"revient {jours} jours après votre désinscription — le marquer indésirable (liste noire) ?"


# ─── Purs ─────────────────────────────────────────────────────────────────────────────────────────

def recentes(lettres, maintenant: datetime) -> list:
    """PURE : les lettres datées dans la fenêtre (une lettre sans date ne compte pas)."""
    limite = maintenant - timedelta(days=FENETRE_JOURS)
    return [m for m in lettres if m.date is not None and _utc(m.date) >= limite]


def grouper(lettres) -> dict[str, dict]:
    """PURE : {expéditeur: {nb, ouverte, porteur}} — `porteur` = la lettre la plus récente qui donne un moyen de se
    désinscrire (c'est elle qui portera la suite)."""
    out: dict[str, dict] = {}
    for m in lettres:
        k = cle(m.expediteur)
        if not k:
            continue
        g = out.setdefault(k, {"nb": 0, "ouverte": False, "porteur": None})
        g["nb"] += 1
        g["ouverte"] = g["ouverte"] or bool(m.lu)
        if m.abonnement and (g["porteur"] is None or _utc(m.date) > _utc(g["porteur"].date)):
            g["porteur"] = m
    return out


def proposable(g: dict) -> bool:
    return g["nb"] >= MIN_MAILS and not g["ouverte"] and g["porteur"] is not None


def lire_mailto(mailto: str) -> tuple[str, str, str]:
    """PURE : « mailto:a@b.test?subject=stop&body=… » → (adresse, sujet, corps). La première adresse seulement."""
    reste = mailto.strip()
    if reste.lower().startswith("mailto:"):
        reste = reste[7:]
    parts = urlsplit("mailto:" + reste)
    adresse = unquote(parts.path.split(",")[0].strip())
    q = parse_qs(parts.query, keep_blank_values=True)
    sujet = (q.get("subject") or [""])[0].strip()
    corps = (q.get("body") or [""])[0].strip()
    if "@" not in adresse:
        raise ErreurDesinscription("L'adresse de désinscription du mail est illisible.")
    return adresse, sujet, corps


def message_desinscription(compte, mailto: str) -> EmailMessage:
    """Le mail de désinscription tel que le demande l'expéditeur (sujet / corps du `mailto:`), envoyé AU NOM de la boîte."""
    adresse, sujet, corps = lire_mailto(mailto)
    msg = EmailMessage()
    msg["From"] = compte.adresse
    msg["To"] = adresse
    msg["Subject"] = sujet or SUJET_DEFAUT
    msg["Date"] = email.utils.format_datetime(_maintenant())
    msg["Message-ID"] = email.utils.make_msgid(domain=(compte.adresse or "x@matotheque.local").split("@")[-1])
    msg.set_content(corps or SUJET_DEFAUT)
    return msg


# ─── Proposer (appelé par la passe du traitement automatique) ────────────────────────────────────

async def _lettres(db, compte) -> list:
    from models.mail import MailMessage
    return list((await db.execute(select(MailMessage).where(
        MailMessage.compte_id == compte.id, MailMessage.dossier == "INBOX", MailMessage.indesirable.is_not(True),
        MailMessage.categorie == "lettres_info"))).scalars().all())


async def desabonnes(db, compte) -> dict:
    """{expéditeur: MailDesabonnement} — les désinscriptions faites depuis cette boîte."""
    from models.mail import MailDesabonnement
    rows = (await db.execute(select(MailDesabonnement).where(MailDesabonnement.compte_id == compte.id))).scalars().all()
    return {d.expediteur: d for d in rows}


async def _lignes(db, compte) -> tuple[dict[str, list], set[str]]:
    """Les suites `desinscrire` de la boîte : {expéditeur: lignes ouvertes}, {expéditeurs à ligne close (refus, fait)}."""
    from models.mail import MailAction
    rows = (await db.execute(select(MailAction).where(
        MailAction.compte_id == compte.id, MailAction.action == ACTION))).scalars().all()
    ouvertes: dict[str, list] = {}
    closes: set[str] = set()
    for a in rows:
        if a.etat in OUVERTS:
            ouvertes.setdefault(a.cible, []).append(a)
        else:
            closes.add(a.cible)
    return ouvertes, closes


def _ligne(c, m, action: str, cible: str, raison: str, mode: str):
    from models.mail import MailAction
    return MailAction(compte_id=c.id, mail_id=m.id, action=action, cible=cible, raison=raison, confiance=None,
                      etat="a_decider", mode=mode, categorie=m.categorie, objet=m.objet, expediteur=m.expediteur)


async def proposer(db, c, actions: list, *, mode: str, maintenant: datetime | None = None) -> dict:
    """
    Écrit (dans la session et dans `actions`) la suite `desinscrire`, à décider, des expéditeurs « jamais ouverts » ;
    annule celles qui ne tiennent plus (une lettre ouverte, moins de lettres) ; ne repropose jamais un expéditeur
    déjà désabonné, ni une proposition refusée. Rend {ecrites, annulees}.
    """
    from services.mail import execution
    maintenant = maintenant or _maintenant()
    groupes = grouper(recentes(await _lettres(db, c), maintenant))
    deja = await desabonnes(db, c)
    ouvertes, closes = await _lignes(db, c)
    bilan = {"ecrites": 0, "annulees": 0}
    for k, g in groupes.items():
        if proposable(g):
            if k in ouvertes:
                for a in ouvertes.pop(k):
                    a.raison = raison_proposition(g["nb"])
            elif k not in deja and k not in closes:
                a = _ligne(c, g["porteur"], ACTION, k, raison_proposition(g["nb"]), mode)
                db.add(a)
                actions.append(a)
                bilan["ecrites"] += 1
        elif k in ouvertes:
            for a in ouvertes.pop(k):
                execution._annuler_ligne(a, MOTIF_OUVERTE if g["ouverte"] else MOTIF_MOINS)
                bilan["annulees"] += 1
    for lst in ouvertes.values():                      # plus aucune lettre récente de cet expéditeur
        for a in lst:
            execution._annuler_ligne(a, MOTIF_MOINS)
            bilan["annulees"] += 1
    return bilan


async def proposer_liste_noire(db, c, lot: list, actions: list, *, mode: str) -> int:
    """Une lettre d'un expéditeur dont la personne s'est désinscrite, reçue `RETOUR_JOURS` jours ou plus après :
    suite `marquer_indesirable` à décider (Faire = liste noire). Rend le nombre de lignes écrites."""
    deja = await desabonnes(db, c)
    if not deja:
        return 0
    vus = {(a.mail_id, a.action) for a in actions}
    n = 0
    for m in lot:
        d = deja.get(cle(m.expediteur))
        if d is None or m.indesirable or m.date is None or (m.id, ACTION_LISTE_NOIRE) in vus:
            continue
        jours = (_utc(m.date) - _utc(d.desabonne_le)).days
        if jours < RETOUR_JOURS:
            continue
        a = _ligne(c, m, ACTION_LISTE_NOIRE, cle(m.expediteur), raison_retour(jours), mode)
        db.add(a)
        actions.append(a)
        vus.add((m.id, ACTION_LISTE_NOIRE))
        n += 1
    return n


# ─── Faire : se désinscrire (confirmé), liste noire ───────────────────────────────────────────────

async def _un_clic(url: str, expediteur: str) -> dict:
    import httpx

    from services import audit
    from services.destination_publique import DestinationInterdite, crochet_requete, transport_garde, verifier_url
    try:
        await verifier_url(url)
    except DestinationInterdite as e:
        raise ErreurDesinscription(f"Lien de désinscription refusé : {e}") from e
    await audit.emit_strict("mail_desinscription", "info", cible=expediteur,
                            message="Désinscription en un clic (RFC 8058) confirmée par l'utilisateur",
                            detail={"hote": httpx.URL(url).host})
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=True, transport=transport_garde(),
                                     event_hooks={"request": [crochet_requete]}) as http:
            rep = await http.post(url, content=b"List-Unsubscribe=One-Click",
                                  headers={"Content-Type": "application/x-www-form-urlencoded"})
    except DestinationInterdite as e:
        raise ErreurDesinscription(f"Lien de désinscription refusé : {e}") from e
    except httpx.HTTPError as e:
        raise ErreurDesinscription(f"L'expéditeur n'a pas répondu ({type(e).__name__}).", 502) from e
    return {"mode": MODE_UN_CLIC, "fait": rep.status_code < 400, "statut_http": rep.status_code}


async def _par_mail(db, compte, mailto: str, expediteur: str) -> dict:
    from services import audit
    from services.mail import reponse
    if not compte.smtp_hote:
        raise ErreurDesinscription("Cette boîte n'a pas de serveur d'envoi (SMTP) : réglez l'envoi dans Mes mails › Mes boîtes, "
                                   "ou ouvrez le lien de désinscription.", 502)
    msg = message_desinscription(compte, mailto)
    await audit.emit_strict("mail_desinscription", "info", cible=expediteur,
                            message="Mail de désinscription envoyé depuis la boîte, confirmé par l'utilisateur",
                            detail={"a": msg["To"]})
    try:
        await reponse.envoyer_seul(db, compte, msg)
    except reponse.ErreurReponse as e:
        raise ErreurDesinscription(str(e), 502) from e
    return {"mode": MODE_MAILTO, "fait": True, "envoye_a": msg["To"]}


async def desinscrire_un(db, compte, m, *, par=None) -> dict:
    """
    La désinscription d'UNE lettre, après l'accord de la personne (vérifié par la route). Un clic RFC 8058 → le
    serveur poste `List-Unsubscribe=One-Click` sur l'URL https (destination publique vérifiée, journal AVANT l'envoi) ;
    sinon le `mailto:` est ENVOYÉ depuis la boîte ; sinon le lien est rendu au navigateur. Rend {mode, fait, …} ;
    lève `ErreurDesinscription` (motif, code). Quand c'est fait : « désabonné le … » retenu, suite(s) marquée(s) faite(s).
    """
    a = m.abonnement or {}
    if not a:
        raise ErreurDesinscription("Ce mail ne donne aucun moyen de se désinscrire.", 404)
    if a.get("un_clic"):
        r = await _un_clic(a["url"], m.expediteur)
    elif a.get("mailto"):
        r = await _par_mail(db, compte, a["mailto"], m.expediteur)
    else:
        r = {"mode": MODE_LIEN, "fait": False, "url": a.get("url"), "mailto": None}
    if r["fait"]:
        await _retenir(db, compte, m, r, par)
    return r


async def _retenir(db, compte, m, r: dict, par) -> None:
    """« Désabonné le … » (une ligne par expéditeur et par boîte) ; les suites `desinscrire` ouvertes de cet
    expéditeur deviennent faites, avec le résultat."""
    from models.mail import MailAction, MailDesabonnement
    k, quand = cle(m.expediteur), _maintenant()
    d = (await db.execute(select(MailDesabonnement).where(
        MailDesabonnement.compte_id == compte.id, MailDesabonnement.expediteur == k))).scalar_one_or_none()
    if d is None:
        d = MailDesabonnement(compte_id=compte.id, utilisateur_id=par or compte.utilisateur_id, expediteur=k)
        db.add(d)
    d.mode, d.desabonne_le = r["mode"], quand
    lignes = (await db.execute(select(MailAction).where(
        MailAction.compte_id == compte.id, MailAction.action == ACTION, MailAction.cible == k,
        MailAction.etat.in_(OUVERTS)))).scalars().all()
    for a in lignes:
        a.etat, a.faite_le, a.decide_par = "faite", quand, par
        a.objet_lie = {**(a.objet_lie or {}), **{x: y for x, y in r.items() if x != "fait"}}
    log.info("Désinscription faite", compte=str(compte.id), mode=r["mode"], suites=len(lignes))


async def _autres_du_meme_expediteur(db, utilisateur_id, m) -> list:
    from models.mail import MailCompte, MailMessage
    mes = select(MailCompte.id).where(MailCompte.utilisateur_id == utilisateur_id)
    return list((await db.execute(select(MailMessage).where(
        MailMessage.compte_id.in_(mes), MailMessage.id != m.id, MailMessage.expediteur == m.expediteur))).scalars().all())


async def liste_noire(db, a, m, compte, *, par=None) -> bool:
    """« Faire » la suite `marquer_indesirable` : même geste que « Toujours indésirable » (liste noire de la personne,
    le mail et ses frères rejugés). Rien ne sort de Matothèque."""
    from models.mail import MailListeExpediteur
    from services.mail import execution, indesirables
    from services.mail.releve import listes_de
    motif = indesirables.normaliser_motif(m.expediteur)
    if motif is None:
        raise execution.ErreurAnnulation("Ce mail n'a pas d'adresse d'expéditeur lisible.")
    uid = par or compte.utilisateur_id
    existant = (await db.execute(select(MailListeExpediteur).where(
        MailListeExpediteur.utilisateur_id == uid, MailListeExpediteur.motif == motif))).scalar_one_or_none()
    if existant:
        existant.liste = indesirables.NOIRE
    else:
        db.add(MailListeExpediteur(utilisateur_id=uid, motif=motif, liste=indesirables.NOIRE))
    m.indesirable, m.indesirable_par = True, "utilisateur"
    m.indesirable_raison = "vous l'avez marqué « toujours indésirable » (revenu après votre désinscription)"
    await db.flush()
    listes = await listes_de(db, uid)
    rejuges = sum(1 for x in await _autres_du_meme_expediteur(db, uid, m) if indesirables.poser(x, x.entetes_tri, listes))
    a.objet_lie = {**(a.objet_lie or {}), "motif": motif, "rejuges": rejuges}
    a.etat, a.faite_le = "faite", _maintenant()
    return True


async def defaire_liste_noire(db, a, m, compte) -> None:
    """Annuler : l'expéditeur sort de la liste noire ; le mail n'est plus indésirable (verdict de la personne gardé,
    pour qu'une règle ne le remette pas)."""
    from models.mail import MailListeExpediteur
    motif = (a.objet_lie or {}).get("motif")
    if motif:
        for row in (await db.execute(select(MailListeExpediteur).where(
                MailListeExpediteur.motif == motif, MailListeExpediteur.liste == "noire",
                MailListeExpediteur.utilisateur_id == (a.decide_par or compte.utilisateur_id)))).scalars().all():
            await db.delete(row)
        await db.flush()
    if m is not None:
        m.indesirable, m.indesirable_par, m.indesirable_raison = False, "utilisateur", "liste noire annulée par vous"
