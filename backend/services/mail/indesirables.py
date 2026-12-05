"""
Indésirables — règles d'abord, IA locale pour les cas douteux (plan mails-tri-pj, M2, 26/11/2026)
=================================================================================================
Un mail relevé reçoit un VERDICT :

- **indésirable** (`indesirable = True`) : masqué de la vue principale, revu dans la tuile
  « Indésirables » ;
- **sain** (`indesirable = False`) ;
- **douteux** (`indesirable = None`, `indesirable_par = "douteux"`) : un indice faible seulement —
  l'IA LOCALE tranche en lot de fond (`handler_mail_indesirables`).

Les règles, dans l'ordre (la première qui parle l'emporte) :

1. la **liste blanche** de l'utilisateur (adresse, ou `@domaine`) → sain, toujours ;
2. sa **liste noire** → indésirable ;
3. le mail vient du **dossier Spam** du fournisseur, ou `X-Spam-Flag: YES`, ou `X-Spam-Status: Yes` ;
4. l'**authentification** (`Authentication-Results`) : DMARC en échec avec une politique `reject` ou
   `quarantine`, ou SPF en échec franc sans signature DKIM valide ;
5. le **nom affiché montre une AUTRE adresse** que celle de l'expéditeur (« service@banque.fr »
   <x@ailleurs.ru>) ;
6. indices faibles → douteux : DMARC en échec sans politique, SPF/DKIM en échec, nom affiché d'un
   organisme sensible (banque, impôts, colis…) alors que le domaine ne lui ressemble pas et sans DKIM valide.

Rien n'est DÉPLACÉ dans la boîte (T-1) : le verdict vit dans Matothèque. Une correction de
l'utilisateur (`indesirable_par = "utilisateur"`) n'est jamais réécrite, ni par une règle ni par l'IA.
Les règles sont PURES (testées sans serveur).
"""
from __future__ import annotations

import re
import unicodedata

INDESIRABLE = "indesirable"
SAIN = "sain"
DOUTEUX = "douteux"

BLANCHE = "blanche"
NOIRE = "noire"

_METHODE = re.compile(r"\b(spf|dkim|dmarc)\s*=\s*([a-z]+)", re.I)
_POLITIQUE_DMARC = re.compile(r"\bdmarc\s*=\s*fail\b[^;]*?\bp\s*=\s*([a-z]+)", re.I)
_ADRESSE = re.compile(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)", re.I)

# Organismes qu'on usurpe pour hameçonner (nom affiché) : mot cherché → fragments de domaine légitimes.
# Un nom affiché qui en parle, venu d'un domaine sans aucun de ces fragments et sans DKIM valide, est
# DOUTEUX (pas indésirable : une vraie banque peut écrire depuis un prestataire d'envoi).
SENSIBLES: dict[str, tuple[str, ...]] = {
    "banque": ("banque", "bank", "credit", "bnp", "societegenerale", "sg.fr", "lcl", "boursorama", "caisse",
               "cic", "labanquepostale", "hellobank", "fortuneo", "monabanq", "shine", "qonto"),
    "impots": ("impots.gouv", "dgfip", "gouv.fr"),
    "ameli": ("ameli", "assurance-maladie", "cpam"),
    "caf": ("caf.fr",),
    "urssaf": ("urssaf",),
    "colis": ("laposte", "colissimo", "chronopost", "dhl", "ups", "fedex", "mondialrelay", "relaiscolis", "gls",
              "dpd", "amazon"),
    "la poste": ("laposte",),
    "paypal": ("paypal",),
    "antai": ("antai.gouv", "gouv.fr"),
    "amende": ("antai.gouv", "gouv.fr"),
    "netflix": ("netflix",),
    "apple": ("apple", "icloud"),
    "microsoft": ("microsoft", "outlook", "office", "live.com"),
    "police": ("interieur.gouv", "gouv.fr"),
    "gendarmerie": ("interieur.gouv", "gouv.fr", "gendarmerie"),
}


def _plat(texte: str | None) -> str:
    """Minuscules sans accents. PURE."""
    s = unicodedata.normalize("NFKD", (texte or "").lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def domaine(adresse: str | None) -> str:
    """`Jean@Exemple.FR` → `exemple.fr` ; rien d'exploitable → ''."""
    a = (adresse or "").strip().lower()
    return a.rsplit("@", 1)[1] if "@" in a else ""


def _meme_domaine(a: str, b: str) -> bool:
    """`a` et `b` désignent le même organisme : égaux, ou l'un sous-domaine de l'autre."""
    return bool(a and b) and (a == b or a.endswith("." + b) or b.endswith("." + a))


def lire_authentification(ar: str | None) -> dict[str, str]:
    """
    `Authentication-Results` → {"spf": …, "dkim": …, "dmarc": …} (valeurs en minuscules), plus
    `dmarc_politique` si un échec DMARC la donne (`p=REJECT`). Plusieurs signatures DKIM : une seule
    valide suffit (`pass`). Méthode absente = clé absente.
    """
    resultats: dict[str, list[str]] = {}
    for methode, valeur in _METHODE.findall(ar or ""):
        resultats.setdefault(methode.lower(), []).append(valeur.lower())
    sortie = {m: ("pass" if "pass" in v else v[0]) for m, v in resultats.items()}
    if sortie.get("dmarc") == "fail" and (p := _POLITIQUE_DMARC.search(ar or "")):
        sortie["dmarc_politique"] = p.group(1).lower()
    return sortie


def normaliser_motif(motif: str | None) -> str | None:
    """Une entrée de liste : une adresse (`a@b.fr`) ou un domaine (`@b.fr`), en minuscules ; None si vide."""
    m = (motif or "").strip().lower()
    if not m:
        return None
    if m.startswith("@"):
        return m if "." in m[1:] else None
    return m if "@" in m and "." in m.rsplit("@", 1)[1] else None


def chercher_liste(expediteur: str | None, listes: dict[str, str] | None) -> tuple[str, str] | None:
    """(liste, motif) qui couvre `expediteur` : l'adresse exacte d'abord, puis son domaine et ses parents."""
    if not listes or not expediteur:
        return None
    a = expediteur.strip().lower()
    if a in listes:
        return listes[a], a
    d = domaine(a)
    while d and "." in d:
        if (cle := "@" + d) in listes:
            return listes[cle], cle
        d = d.split(".", 1)[1]
    return None


def _usurpation_flagrante(expediteur: str | None, nom: str | None) -> str | None:
    """Le nom affiché montre une adresse d'un AUTRE domaine que l'expéditeur → cette adresse."""
    d = domaine(expediteur)
    for m in _ADRESSE.finditer(nom or ""):
        if d and not _meme_domaine(m.group(1).lower(), d):
            return m.group(0)
    return None


def _organisme_imite(expediteur: str | None, nom: str | None) -> str | None:
    """Le nom affiché cite un organisme sensible dont le domaine de l'expéditeur ne porte aucune trace."""
    n, d = _plat(nom), domaine(expediteur)
    if not n or not d:
        return None
    for mot, fragments in SENSIBLES.items():
        if re.search(rf"\b{re.escape(mot)}\b", n) and not any(f in d for f in fragments):
            return mot
    return None


def juger(entetes: dict | None, expediteur: str | None, expediteur_nom: str | None, dossier: str | None,
          listes: dict[str, str] | None = None) -> tuple[str, str | None]:
    """(verdict, raison lisible) — verdict `indesirable` | `sain` | `douteux`. PURE."""
    e = entetes or {}
    trouve = chercher_liste(expediteur, listes)
    if trouve and trouve[0] == BLANCHE:
        return SAIN, f"liste blanche ({trouve[1]})"
    if trouve and trouve[0] == NOIRE:
        return INDESIRABLE, f"liste noire ({trouve[1]})"
    if dossier == "Spam":
        return INDESIRABLE, "rangé en Spam par votre fournisseur"
    if (e.get("x-spam-flag") or "").strip().lower().startswith("yes"):
        return INDESIRABLE, "marqué comme spam par le serveur (X-Spam-Flag)"
    if (e.get("x-spam-status") or "").strip().lower().startswith("yes"):
        return INDESIRABLE, "marqué comme spam par le serveur (X-Spam-Status)"

    auth = lire_authentification(e.get("authentication-results"))
    dkim_ok = auth.get("dkim") == "pass"
    if auth.get("dmarc") == "fail" and auth.get("dmarc_politique") in ("reject", "quarantine"):
        return INDESIRABLE, f"authentification DMARC en échec (politique {auth['dmarc_politique']})"
    if auth.get("spf") == "fail" and not dkim_ok:
        return INDESIRABLE, "expéditeur non autorisé par son domaine (SPF en échec, sans signature DKIM valide)"
    if adresse := _usurpation_flagrante(expediteur, expediteur_nom):
        return INDESIRABLE, f"le nom affiché montre une autre adresse ({adresse[:80]})"

    if auth.get("dmarc") == "fail":
        return DOUTEUX, "authentification DMARC en échec"
    if auth.get("spf") in ("fail", "softfail") and not dkim_ok:
        return DOUTEUX, f"SPF en échec ({auth['spf']})"
    if auth.get("dkim") == "fail":
        return DOUTEUX, "signature DKIM invalide"
    if not dkim_ok and (mot := _organisme_imite(expediteur, expediteur_nom)):
        return DOUTEUX, f"le nom affiché cite « {mot} » mais le domaine ({domaine(expediteur)}) ne lui ressemble pas"
    return SAIN, None


def poser(message, entetes: dict | None, listes: dict[str, str] | None = None) -> bool:
    """
    Pose le verdict des RÈGLES sur un mail. Ne touche jamais un verdict de l'utilisateur, ni un verdict
    déjà rendu par l'IA (sauf si une liste parle : c'est encore un choix de l'utilisateur). Rend vrai si
    quelque chose a changé.
    """
    par = getattr(message, "indesirable_par", None)
    if par == "utilisateur":
        return False
    verdict, raison = juger(entetes, getattr(message, "expediteur", None), getattr(message, "expediteur_nom", None),
                            getattr(message, "dossier", None), listes)
    par_liste = bool(raison and raison.startswith(("liste blanche", "liste noire")))
    if par in ("ia", "ia_echec") and not par_liste:
        return False
    if verdict == DOUTEUX:
        nouveau = (None, DOUTEUX, raison)
    else:
        nouveau = (verdict == INDESIRABLE, "regle", raison)
    if (getattr(message, "indesirable", None), par, getattr(message, "indesirable_raison", None)) == nouveau:
        return False
    message.indesirable, message.indesirable_par, message.indesirable_raison = nouveau
    return True


# ─── IA locale pour les cas douteux ────────────────────────────────────────────────────

CLE_PROMPT = "mail.indesirable"
USAGE_MODELE = "enrichissement"   # classement court : le modèle de l'enrichissement, aucun réglage neuf
TEXTE_MAX = 1500                  # début du texte envoyé à l'IA
CONFIANCE_MIN = 0.7               # en dessous, le doute profite au mail : il reste dans la réception
LOT_MAX = 20                      # mails douteux traités par passe
TOKENS_REPONSE = 200


def texte_entetes(entetes: dict | None, expediteur: str | None, nom: str | None, objet: str | None,
                  raison: str | None) -> str:
    """Ce que l'IA voit d'un mail, hors corps : expéditeur, objet, authentification, indice de la règle."""
    e = entetes or {}
    lignes = [f"Expéditeur : {(nom or '').strip()} <{expediteur or '?'}>".strip(),
              f"Objet : {objet or '(sans objet)'}"]
    if e.get("reply-to"):
        lignes.append(f"Répondre à : {e['reply-to'][:200]}")
    if e.get("authentication-results"):
        auth = lire_authentification(e["authentication-results"])
        lignes.append("Authentification : " + (", ".join(f"{k}={v}" for k, v in auth.items()) or "inconnue"))
    if raison:
        lignes.append(f"Indice relevé : {raison}")
    return "\n".join(lignes)


def lire_verdict_ia(brut: dict | None) -> tuple[bool, str] | None:
    """Réponse de l'IA → (indésirable ?, raison). Une réponse illisible → None. Le doute profite au mail."""
    if not isinstance(brut, dict) or "indesirable" not in brut:
        return None
    v = brut.get("indesirable")
    if isinstance(v, str):
        v = v.strip().lower() in ("true", "oui", "yes", "1")
    try:
        confiance = float(brut.get("confiance", 0))
    except (TypeError, ValueError):
        confiance = 0.0
    raison = str(brut.get("raison") or "").strip()[:200] or None
    if bool(v) and confiance >= CONFIANCE_MIN:
        return True, f"IA locale : {raison or 'mail jugé indésirable'}"
    if bool(v):
        return False, f"IA locale, peu sûre ({confiance:.0%}) : gardé dans la réception"
    return False, f"IA locale : {raison or 'mail légitime'}"


# ─── Tâche de fond : l'IA locale tranche les mails douteux ────────────────────────────

TYPE_JOB = "mail_indesirables"


async def _appel_ollama(prompt: str, modele: str) -> str:
    from services import prompts
    from services.ollama_service import OllamaService
    with prompts.usage_pour(CLE_PROMPT):
        return await OllamaService().generate(prompt, model=modele, format="json", num_predict=TOKENS_REPONSE)


async def enfiler_si_douteux(db, compte_id, libelle: str | None = None) -> bool:
    """Une tâche `mail_indesirables` pour la boîte s'il reste des mails douteux et qu'aucune n'attend déjà.
    Écrit dans la session `db` de l'appelant (la relève), qui valide."""
    from sqlalchemy import func, select, text

    from models.mail import MailMessage
    from services import job_worker
    n = (await db.execute(select(func.count()).where(
        MailMessage.compte_id == compte_id, MailMessage.indesirable_par == DOUTEUX))).scalar() or 0
    if not n:
        return False
    deja = (await db.execute(text(
        "SELECT 1 FROM jobs WHERE statut IN ('pending','running') AND type = :t "
        "AND parametres->>'compte_id' = :cid LIMIT 1"), {"t": TYPE_JOB, "cid": str(compte_id)})).scalar()
    if deja:
        return False
    await job_worker.enqueue(db, TYPE_JOB, {"compte_id": str(compte_id), "cible": libelle or "", "douteux": n})
    return True


async def trancher(compte_id, *, appel=None) -> dict:
    """
    Les mails douteux d'une boîte (au plus LOT_MAX) → verdict de l'IA LOCALE : en-têtes, objet et début du
    texte (lu en lecture seule, borné). Jamais GECO (D-8) : un usage réglé sur un modèle GECO est refusé.
    Chaque verdict est écrit SEULEMENT si le mail est encore douteux (un geste de l'utilisateur entre-temps
    l'emporte). Réponse illisible ou IA muette : le mail reste dans la réception (`ia_echec`).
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
        douteux = (await db.execute(select(MailMessage).where(
            MailMessage.compte_id == compte_id, MailMessage.indesirable_par == DOUTEUX)
            .order_by(MailMessage.date.desc().nullslast()).limit(LOT_MAX))).scalars().all()
        if not douteux:
            return {"traites": 0}

        async def poser_verdict(m, valeurs: dict) -> None:
            await db.execute(update(MailMessage).where(
                MailMessage.id == m.id, MailMessage.indesirable_par == DOUTEUX).values(**valeurs))
            await db.commit()

        modele = runtime_config.model_for(USAGE_MODELE)
        if est_geco(modele):
            for m in douteux:
                await poser_verdict(m, {"indesirable": False, "indesirable_par": "ia_echec",
                                        "indesirable_raison": "un mail ne part jamais vers GECO : gardé dans la réception "
                                                              f"(indice : {m.indesirable_raison or '?'})"})
            return {"traites": 0, "refuse_geco": len(douteux)}
        try:
            textes = await lecture.debuts_textes(db, c, douteux, TEXTE_MAX)
        except Exception as e:  # noqa: BLE001 — sans le texte, l'IA juge sur les en-têtes
            log.warning("Mails douteux : texte non lu", compte=str(compte_id), erreur=str(e))
            textes = {}
        bilan = {"traites": 0, "indesirables": 0, "echecs": 0}
        for m in douteux:
            prompt = prompts.rendre_cadre(CLE_PROMPT, entetes=texte_entetes(
                m.entetes_tri, m.expediteur, m.expediteur_nom, m.objet, m.indesirable_raison),
                texte=textes.get(m.id) or "(texte non lu)")
            try:
                verdict = lire_verdict_ia(lire_objet(await (appel or _appel_ollama)(prompt, modele), strict=False))
            except Exception as e:  # noqa: BLE001 — une IA muette ne masque jamais un mail
                log.warning("Mail douteux : IA sans réponse", erreur=str(e))
                verdict = None
            if verdict is None:
                bilan["echecs"] += 1
                await poser_verdict(m, {"indesirable": False, "indesirable_par": "ia_echec",
                                        "indesirable_raison": "l'IA n'a pas su trancher : gardé dans la réception "
                                                              f"(indice : {m.indesirable_raison or '?'})"})
                continue
            bilan["traites"] += 1
            bilan["indesirables"] += int(verdict[0])
            await poser_verdict(m, {"indesirable": verdict[0], "indesirable_par": "ia", "indesirable_raison": verdict[1]})
        return bilan


from database import AsyncSessionLocal  # noqa: E402
from services.job_worker import JobContext, register  # noqa: E402


@register(TYPE_JOB)
async def handler_mail_indesirables(ctx: JobContext) -> dict:
    import uuid
    return await trancher(uuid.UUID(ctx.parametres["compte_id"]))
