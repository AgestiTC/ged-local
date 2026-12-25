"""
Tri des mails — catégorie et statut PROPOSÉS (plan mails-tri-pj, M4 = étape D3, 27/11/2026)
=========================================================================================
Chaque mail relevé reçoit une **catégorie** de la liste fermée D-10 et, s'il demande une action, un
**statut proposé** (`a_traiter` : facture, échéance, rendez-vous, démarche ; `a_repondre` : une question
adressée à la boîte). Le statut proposé est DISTINCT du statut posé à la main (`statut` / `statut_par`) :
la vue affiche le statut posé, sinon la proposition, marquée « proposé ».

1. **Règles d'abord** (pures, sans IA), dans cet ordre : lettre d'info par ses en-têtes de liste (M3) >
   domaine connu de l'expéditeur (banques, impôts, santé, école, transporteurs…) > objet ou pièce
   explicite (facture, invitation, commande, alerte de supervision) > message automatique ou adresse
   « ne pas répondre » (Information, M3). Un mail couvert par une règle n'appelle JAMAIS l'IA.
2. **IA locale sinon** (consigne `mail.tri` du registre, usage `enrichissement` : aucun réglage neuf),
   en lot de fond (job `mail_tri`, plage horaire des lots). Jamais GECO (D-8). Une catégorie hors de la
   liste est refusée ; un statut peu sûr n'est pas proposé ; une lettre d'info n'est jamais « à traiter » (T-4).
3. **Corrections** : changer la catégorie ou le statut d'un mail FIGE son tri (`categorie_par =
   "utilisateur"` : ni règle ni IA ne le réécrivent) et devient un **exemple** montré à l'IA pour les
   mails suivants (table `mail_tri_exemples`, comme les scans v1.237.0).

Les indésirables (M2) ne sont pas triés : ils sont hors de la vue ; un douteux attend le verdict de M2.
"""
from __future__ import annotations

import re
import unicodedata

from services.mail import abonnements

# ─── Liste fermée D-10 (codes partagés avec le frontend, utils/mails.ts) ──────────────────────────

LIBELLES: dict[str, str] = {
    "prioritaire": "Prioritaire", "famille": "Famille", "administratif": "Administratif",
    "factures": "Factures", "banque": "Banque", "sante": "Santé", "ecole": "Crèche / école",
    "commandes": "Commandes", "rendez_vous": "Rendez-vous", "supervision": "Supervision",
    "information": "Information", "lettres_info": "Lettres d'info",
}
#: Ce que l'IA ou la personne peuvent choisir — toute la liste sauf *Indésirable*, verdict de M2.
CATEGORIES = tuple(LIBELLES)
AIDES: dict[str, str] = {
    "prioritaire": "urgent ou important, à voir tout de suite",
    "famille": "proches, amis, vie personnelle",
    "administratif": "impôts, CAF, sécurité sociale, mairie, assurances, démarches",
    "factures": "facture, avis d'échéance, relevé à payer",
    "banque": "banque, compte, carte, virement, prêt",
    "sante": "médecin, mutuelle, Assurance maladie, pharmacie",
    "ecole": "crèche, école, collège, activités des enfants",
    "commandes": "achat en ligne, commande, livraison, colis",
    "rendez_vous": "invitation, rendez-vous, réunion, réservation",
    "supervision": "alerte technique, serveur, sauvegarde, supervision",
    "information": "notification ou avis automatique, sans action",
    "lettres_info": "lettre d'information, publicité, envoi en masse",
}
STATUTS_PROPOSES = ("a_traiter", "a_repondre")
SANS_STATUT = ("lettres_info", "information")   # T-4 : une information n'est jamais « à traiter »

# ─── Règles ───────────────────────────────────────────────────────────────────────────────────

#: Domaine de l'expéditeur → catégorie. Un sous-domaine compte (`mail.ameli.fr` → ameli.fr) ; le
#: suffixe le plus long l'emporte (`education.gouv.fr` avant `gouv.fr`).
DOMAINES: dict[str, str] = {
    # Banques
    "credit-agricole.fr": "banque", "labanquepostale.fr": "banque", "societegenerale.fr": "banque",
    "bnpparibas.com": "banque", "mabanque.bnpparibas": "banque", "lcl.fr": "banque", "boursorama.fr": "banque",
    "boursobank.com": "banque", "creditmutuel.fr": "banque", "cic.fr": "banque", "caisse-epargne.fr": "banque",
    "banquepopulaire.fr": "banque", "hellobank.fr": "banque", "fortuneo.fr": "banque", "ing.fr": "banque",
    "monabanq.com": "banque", "revolut.com": "banque", "n26.com": "banque", "qonto.com": "banque",
    # Santé
    "ameli.fr": "sante", "assurance-maladie.fr": "sante", "doctolib.fr": "sante", "maiia.com": "sante",
    "keldoc.com": "sante", "mgen.fr": "sante", "harmonie-mutuelle.fr": "sante", "alan.com": "sante",
    # Administratif
    "impots.gouv.fr": "administratif", "dgfip.finances.gouv.fr": "administratif", "caf.fr": "administratif",
    "service-public.fr": "administratif", "ants.gouv.fr": "administratif", "urssaf.fr": "administratif",
    "francetravail.fr": "administratif", "pole-emploi.fr": "administratif", "msa.fr": "administratif",
    "net-entreprises.fr": "administratif", "info-retraite.fr": "administratif",
    "lassuranceretraite.fr": "administratif", "gouv.fr": "administratif",
    # Crèche / école
    "education.gouv.fr": "ecole", "ecoledirecte.com": "ecole", "index-education.net": "ecole",
    "toutemonannee.com": "ecole", "klassroom.co": "ecole", "monenfant.fr": "ecole",
    # Commandes et transporteurs
    "amazon.fr": "commandes", "amazon.com": "commandes", "cdiscount.com": "commandes", "fnac.com": "commandes",
    "darty.com": "commandes", "boulanger.com": "commandes", "leroymerlin.fr": "commandes", "ikea.com": "commandes",
    "vinted.fr": "commandes", "aliexpress.com": "commandes", "colissimo.fr": "commandes",
    "chronopost.fr": "commandes", "dpd.fr": "commandes", "ups.com": "commandes", "mondialrelay.fr": "commandes",
    "relaiscolis.com": "commandes",
    # Supervision
    "uptimerobot.com": "supervision", "healthchecks.io": "supervision", "statuscake.com": "supervision",
    "betteruptime.com": "supervision",
}
_SUFFIXES = sorted(DOMAINES, key=len, reverse=True)
_ACADEMIE = re.compile(r"(^|\.)ac-[a-z-]+\.fr$")

_FACTURE = re.compile(r"\b(factur(e|es|ation)|avis d.[ée]ch[ée]ance|[ée]ch[ée]ancier)\b", re.I)
_INVITATION = re.compile(r"^\s*(invitation|invitation mise [àa] jour|updated invitation|nouvel [ée]v[ée]nement)\s*:"
                         r"|\brendez-vous\b|\brdv\b", re.I)
_COMMANDE = re.compile(r"\b(votre commande|commande n|confirmation de commande|a [ée]t[ée] exp[ée]di[ée]e?|"
                       r"exp[ée]dition de votre|livraison pr[ée]vue|votre colis)", re.I)
_SUPERVISION = re.compile(r"zabbix|^\s*(problem|resolved|recovery|probl[èe]me|r[ée]solu)\s*:"
                          r"|\[(alerte|alert|firing|resolved)\]", re.I)


def domaine_de(expediteur: str | None) -> str:
    e = (expediteur or "").strip().lower()
    return e.rsplit("@", 1)[1] if "@" in e else ""


def categorie_du_domaine(expediteur: str | None) -> tuple[str, str] | None:
    """(catégorie, domaine reconnu) d'après l'adresse de l'expéditeur, ou None. PURE."""
    d = domaine_de(expediteur)
    if not d:
        return None
    for s in _SUFFIXES:
        if d == s or d.endswith("." + s):
            return DOMAINES[s], s
    if _ACADEMIE.search(d):
        return "ecole", d
    return None


def _noms_pieces(pieces: list | None) -> list[str]:
    return [str(p.get("nom") or "") for p in (pieces or []) if isinstance(p, dict)]


def _a_invitation(pieces: list | None) -> bool:
    return any(isinstance(p, dict) and str(p.get("type") or "").lower() == "text/calendar" for p in (pieces or []))


def classer(entetes: dict | None, expediteur: str | None, objet: str | None,
            pieces: list | None = None) -> tuple[str, str, str | None] | None:
    """
    (catégorie, raison lisible, statut proposé) par RÈGLE, ou None (rien de sûr : l'IA verra). PURE.
    Ordre : lettre d'info (en-têtes de liste) > domaine connu > objet / pièce explicite > message
    automatique (Information).
    """
    masse = abonnements.classer(entetes, expediteur)
    if masse and masse[0] == abonnements.LETTRES_INFO:
        return masse[0], masse[1], None
    o = objet or ""
    dom = categorie_du_domaine(expediteur)
    if dom:
        cat, d = dom
        # Une facture d'un organisme connu reste dans sa catégorie mais demande une action.
        statut = "a_traiter" if _FACTURE.search(o) else None
        return cat, f"expéditeur connu ({d})", statut
    if _SUPERVISION.search(o):
        return "supervision", "alerte de supervision (objet)", None
    if _a_invitation(pieces):
        return "rendez_vous", "invitation d'agenda jointe", "a_traiter"
    if _FACTURE.search(o) or any(_FACTURE.search(n) for n in _noms_pieces(pieces)):
        return "factures", "facture (objet ou pièce jointe)", "a_traiter"
    if _INVITATION.search(o):
        return "rendez_vous", "rendez-vous ou invitation (objet)", "a_traiter"
    if _COMMANDE.search(o):
        return "commandes", "commande ou livraison (objet)", None
    if masse:
        return masse[0], masse[1], None
    return None


def poser(message, entetes: dict | None) -> bool:
    """
    Applique les règles à un mail. Ne touche JAMAIS un tri de l'utilisateur ni de l'IA ; un tri par règle
    est rejoué (les règles s'enrichissent), un mail sans règle reste à l'IA. Rend vrai si quelque chose change.
    """
    par = getattr(message, "categorie_par", None)
    if par not in (None, "regle"):
        return False
    if par is None and getattr(message, "categorie", None):
        return False     # catégorie d'origine inconnue : on n'y touche pas
    trouve = classer(entetes, getattr(message, "expediteur", None), getattr(message, "objet", None),
                     getattr(message, "pieces", None))
    if trouve is None:
        return False
    cat, raison, statut = trouve
    abo = abonnements.lire_desabonnement(entetes) if cat == abonnements.LETTRES_INFO else None
    nouveau = {"categorie": cat, "tri_raison": raison, "categorie_par": "regle", "statut_propose": statut,
               "abonnement": abo}
    change = False
    for k, v in nouveau.items():
        if getattr(message, k, None) != v:
            setattr(message, k, v)
            change = True
    return change


def a_trier(MailMessage):
    """Les mails que l'IA doit trier : sans catégorie ni décision, dans la vue principale, pas douteux."""
    from sqlalchemy import and_, or_
    return and_(MailMessage.categorie.is_(None), MailMessage.categorie_par.is_(None),
                MailMessage.indesirable.is_not(True),
                or_(MailMessage.indesirable_par.is_(None), MailMessage.indesirable_par != "douteux"),
                or_(MailMessage.dossier == "INBOX", MailMessage.indesirable.is_(False)))


# ─── IA locale ──────────────────────────────────────────────────────────────────────────────────

CLE_PROMPT = "mail.tri"
USAGE_MODELE = "enrichissement"   # classement court : le modèle de l'enrichissement, aucun réglage neuf
TEXTE_MAX = 1500                  # début du texte envoyé à l'IA
LOT_MAX = 20                      # mails triés par passe
TOKENS_REPONSE = 250
STATUT_CONFIANCE_MIN = 0.6        # en dessous, aucun statut n'est proposé (la catégorie reste)
EXEMPLES_MAX = 6                  # corrections montrées à l'IA
EXEMPLES_GARDES = 200             # corrections gardées par utilisateur


def texte_categories() -> str:
    return "\n".join(f"- {c} : {LIBELLES[c]} ({AIDES[c]})" for c in CATEGORIES)


def texte_mail(m, adresse_boite: str | None) -> str:
    """Ce que l'IA voit d'un mail, hors corps : boîte, expéditeur, destinataires, objet, pièces."""
    nom = (getattr(m, "expediteur_nom", None) or "").strip()
    lignes = [f"Boîte de la personne : {adresse_boite or '?'}",
              f"Expéditeur : {nom} <{getattr(m, 'expediteur', None) or '?'}>".replace(":  <", ": <"),
              f"Destinataires : {(getattr(m, 'destinataires', None) or '?')[:300]}",
              f"Objet : {getattr(m, 'objet', None) or '(sans objet)'}"]
    noms = [n for n in _noms_pieces(getattr(m, "pieces", None)) if n][:8]
    if noms:
        lignes.append("Pièces jointes : " + ", ".join(noms))
    return "\n".join(lignes)


def _sans_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


_ALIAS = {"lettre_d'info": "lettres_info", "lettres_d'info": "lettres_info", "newsletter": "lettres_info",
          "facture": "factures", "rendez-vous": "rendez_vous", "rdv": "rendez_vous", "creche_/_ecole": "ecole",
          "creche": "ecole", "creche/ecole": "ecole", "commande": "commandes", "notification": "information"}


def normaliser_categorie(brut) -> str | None:
    """Code ou libellé de la liste fermée → code ; hors liste → None. PURE."""
    s = _sans_accents(str(brut or "")).strip().lower().replace(" ", "_")
    if s in CATEGORIES:
        return s
    if s in _ALIAS:
        return _ALIAS[s]
    for code, libelle in LIBELLES.items():
        if _sans_accents(libelle).lower().replace(" ", "_") == s:
            return code
    return None


def normaliser_statut(brut) -> str | None:
    s = _sans_accents(str(brut or "")).strip().lower().replace(" ", "_").replace("-", "_")
    return s if s in STATUTS_PROPOSES else None


def lire_tri_ia(brut: dict | None) -> tuple[str, str | None, str] | None:
    """Réponse de l'IA → (catégorie, statut proposé, raison) ; catégorie hors liste ou illisible → None. PURE."""
    if not isinstance(brut, dict):
        return None
    cat = normaliser_categorie(brut.get("categorie"))
    if cat is None:
        return None
    statut = normaliser_statut(brut.get("statut"))
    try:
        confiance = float(brut.get("confiance", 0))
    except (TypeError, ValueError):
        confiance = 0.0
    if cat in SANS_STATUT or confiance < STATUT_CONFIANCE_MIN:
        statut = None
    raison = str(brut.get("raison") or "").strip()[:200]
    return cat, statut, f"IA locale : {raison or LIBELLES[cat]}"


def _libelle_statut(s: str | None) -> str:
    return {"a_traiter": "à traiter", "a_repondre": "à répondre"}.get(s or "", "rien à faire")


def texte_exemples(exemples: list) -> str:
    """Les dernières corrections de la personne, en exemples à suivre. Vide = rien. PURE."""
    lignes = []
    for e in exemples[:EXEMPLES_MAX]:
        p, c = getattr(e, "propose", None) or {}, getattr(e, "choisi", None) or {}
        quoi = f"de {getattr(e, 'expediteur', None) or '?'}, « {(getattr(e, 'objet', None) or '')[:80]} »"
        avant = (f"proposé {LIBELLES.get(p.get('categorie'), 'sans catégorie')} / {_libelle_statut(p.get('statut'))}"
                 if p.get("categorie") or p.get("statut") else "rien de proposé")
        lignes.append(f"- Mail {quoi} : {avant} ; la personne a choisi "
                      f"{LIBELLES.get(c.get('categorie'), c.get('categorie') or '?')} / {_libelle_statut(c.get('statut'))}")
    if not lignes:
        return ""
    return ("Corrections récentes de la personne : pour un mail semblable, fais comme elle.\n"
            + "\n".join(lignes) + "\n\n")


async def exemples_de(db, utilisateur_id) -> list:
    from sqlalchemy import select

    from models.mail import MailTriExemple
    return list((await db.execute(select(MailTriExemple).where(MailTriExemple.utilisateur_id == utilisateur_id)
                                  .order_by(MailTriExemple.created_at.desc()).limit(EXEMPLES_MAX))).scalars().all())


async def corriger(db, utilisateur_id, m, *, categorie: str | None, statut: str | None,
                   exemple: bool = True) -> None:
    """
    La personne corrige le tri de `m` (catégorie et/ou statut). Le tri est FIGÉ (`categorie_par =
    "utilisateur"`) et la correction est gardée en exemple (bornée à EXEMPLES_GARDES par personne).
    `exemple=False` : le MEMBRE d'une boîte commune corrige le message sans nourrir d'exemples — l'IA de
    la boîte n'apprend que de son propriétaire (plan-boite-commune, conséquence 2).
    """
    from sqlalchemy import delete, select

    from models.mail import MailTriExemple
    propose = {"categorie": m.categorie, "statut": m.statut_propose, "par": m.categorie_par}
    if categorie is not None:
        m.categorie = categorie
    m.categorie_par, m.tri_raison = "utilisateur", "choisi par vous"
    m.statut_propose = None
    if not exemple:
        return
    db.add(MailTriExemple(utilisateur_id=utilisateur_id, expediteur=m.expediteur, objet=(m.objet or "")[:300],
                          propose=propose, choisi={"categorie": m.categorie, "statut": statut}))
    await db.flush()
    vieux = (await db.execute(select(MailTriExemple.id).where(MailTriExemple.utilisateur_id == utilisateur_id)
                              .order_by(MailTriExemple.created_at.desc()).offset(EXEMPLES_GARDES))).scalars().all()
    if vieux:
        await db.execute(delete(MailTriExemple).where(MailTriExemple.id.in_(vieux)))


def est_correction_statut(m, nouveau: str | None) -> bool:
    """Le statut posé à la main CONTREDIT-il le tri ? « Traité » est un avancement, jamais une correction ;
    confirmer la proposition non plus. Seul un mail déjà trié (règle ou IA) peut être corrigé. PURE."""
    if nouveau == "traite":
        return False
    trie = getattr(m, "categorie_par", None) in ("regle", "ia") or getattr(m, "statut_propose", None)
    if not trie:
        return False
    return nouveau != getattr(m, "statut_propose", None)


# ─── Tâche de fond : l'IA locale trie les mails sans règle ────────────────────────────────────────

TYPE_JOB = "mail_tri"


async def _appel_ollama(prompt: str, modele: str) -> str:
    from services import prompts
    from services.ollama_service import OllamaService
    with prompts.usage_pour(CLE_PROMPT):
        return await OllamaService().generate(prompt, model=modele, format="json", num_predict=TOKENS_REPONSE)


async def enfiler_si_besoin(db, compte_id, libelle: str | None = None) -> bool:
    """Une tâche `mail_tri` pour la boîte s'il reste des mails à trier et qu'aucune n'attend déjà.
    Écrit dans la session `db` de l'appelant (la relève), qui valide."""
    from sqlalchemy import func, select, text

    from models.mail import MailMessage
    from services import job_worker
    n = (await db.execute(select(func.count()).where(MailMessage.compte_id == compte_id, a_trier(MailMessage)))).scalar() or 0
    if not n:
        return False
    deja = (await db.execute(text(
        "SELECT 1 FROM jobs WHERE statut IN ('pending','running') AND type = :t "
        "AND parametres->>'compte_id' = :cid LIMIT 1"), {"t": TYPE_JOB, "cid": str(compte_id)})).scalar()
    if deja:
        return False
    await job_worker.enqueue(db, TYPE_JOB, {"compte_id": str(compte_id), "cible": libelle or "", "a_trier": n})
    return True


async def trier(compte_id, *, appel=None) -> dict:
    """
    Les mails à trier d'une boîte (au plus LOT_MAX) → catégorie et statut proposés par l'IA LOCALE :
    en-têtes, objet, pièces et début du texte (lu en lecture seule, borné), plus les corrections récentes
    de la personne. Jamais GECO (D-8). Chaque tri est écrit SEULEMENT si le mail est encore à trier (un
    geste de l'utilisateur entre-temps l'emporte). Réponse hors liste ou IA muette : `ia_echec`, sans
    catégorie (la personne choisira) — jamais de nouvel essai en boucle.
    """
    from sqlalchemy import select, update

    from logger import get_logger
    from models.mail import MailCompte, MailMessage
    from services import prompts, runtime_config
    from services.mail import lecture
    from services.ollama_service import est_geco
    from utils.json_ia import lire_objet

    log = get_logger(__name__)
    async with AsyncSessionLocal() as db:
        c = await db.get(MailCompte, compte_id)
        if c is None:
            return {"ignore": True}
        lot = (await db.execute(select(MailMessage).where(MailMessage.compte_id == compte_id, a_trier(MailMessage))
                                .order_by(MailMessage.date.desc().nullslast()).limit(LOT_MAX))).scalars().all()
        if not lot:
            return {"tries": 0}

        async def poser_tri(m, valeurs: dict) -> None:
            await db.execute(update(MailMessage).where(
                MailMessage.id == m.id, MailMessage.categorie.is_(None), MailMessage.categorie_par.is_(None))
                .values(**valeurs))
            await db.commit()

        modele = runtime_config.model_for(USAGE_MODELE)
        if est_geco(modele):
            for m in lot:
                await poser_tri(m, {"categorie_par": "ia_echec",
                                    "tri_raison": "un mail ne part jamais vers GECO : à classer à la main"})
            return {"tries": 0, "refuse_geco": len(lot)}
        try:
            textes = await lecture.debuts_textes(db, c, lot, TEXTE_MAX)
        except Exception as e:  # noqa: BLE001 — sans le texte, l'IA trie sur les en-têtes
            log.warning("Tri des mails : texte non lu", compte=str(compte_id), erreur=str(e))
            textes = {}
        exemples = texte_exemples(await exemples_de(db, c.utilisateur_id))
        categories = texte_categories()
        bilan = {"tries": 0, "proposes": 0, "echecs": 0}
        for m in lot:
            prompt = prompts.rendre_cadre(CLE_PROMPT, categories=categories, exemples=exemples,
                                    mail=texte_mail(m, c.adresse), texte=textes.get(m.id) or "(texte non lu)")
            try:
                tri = lire_tri_ia(lire_objet(await (appel or _appel_ollama)(prompt, modele), strict=False))
            except Exception as e:  # noqa: BLE001 — une IA muette laisse le mail sans catégorie
                log.warning("Tri des mails : IA sans réponse", erreur=str(e))
                tri = None
            if tri is None:
                bilan["echecs"] += 1
                await poser_tri(m, {"categorie_par": "ia_echec", "tri_raison": "l'IA n'a pas su classer ce mail"})
                continue
            bilan["tries"] += 1
            bilan["proposes"] += int(tri[1] is not None)
            await poser_tri(m, {"categorie": tri[0], "categorie_par": "ia", "statut_propose": tri[1],
                                "tri_raison": tri[2]})
        # Les mails que l'IA vient de trier reçoivent leur suite prévue (plan traitement automatique, étape 1).
        from services.mail import traitement
        if await traitement.enfiler_si_besoin(db, compte_id):
            await db.commit()
        return bilan


from database import AsyncSessionLocal  # noqa: E402
from services.job_worker import JobContext, register  # noqa: E402


@register(TYPE_JOB)
async def handler_mail_tri(ctx: JobContext) -> dict:
    import uuid
    return await trier(uuid.UUID(ctx.parametres["compte_id"]))
