"""
Rendez-vous et tâche DEPUIS un mail — plan mails/agenda, D5c et D6c
====================================================================
« 📅 Rendez-vous » et « ✓ Tâche » dans le volet de lecture de *Mes mails* : l'IA LOCALE lit le mail
et PROPOSE (titre, date, heure, lieu / échéance, priorité, note) ; la personne corrige, puis enregistre
dans son agenda Matothèque ou sa liste de tâches (CalDAV : téléphone, Synology, Home Assistant).

Rien n'est créé sans son clic. L'IA ne fait que pré-remplir : muette, absente ou GECO, la fenêtre
s'ouvre quand même, avec l'objet du mail en titre (D-8 : un mail ne part jamais vers GECO).
Le lien vers le mail est gardé (`models.mail.MailLien`, par l'UID iCalendar), et la note dit d'où
vient le RDV : c'est ce qui se lit sur le téléphone.

Usage du modèle : `rapport` (ministral-3:14b), comme « Répondre » — pas d'usage `mail_extraction` à
créer ni à régler (le plan l'envisageait). Mesuré le 03/12/2026 sur le vrai Ollama : `llama3.1`
(enrichissement) écrit les accents en `\\u00XX` et s'y trompe une fois sur deux (« crìhe », « dâpporter »),
même sans `format="json"` ; ministral-3:14b rend un texte juste, la durée comprise, en ~1,5 s une fois
chargé. Et c'est une demande INTERACTIVE : un usage de fond (`enrichissement`) n'a rien à y faire.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

from logger import get_logger

log = get_logger(__name__)

FUSEAU = ZoneInfo("Europe/Paris")
USAGE_MODELE = "rapport"
CLES = {"rdv": "mail.rdv", "tache": "mail.tache"}
TEXTE_MAX = 4000          # caractères du mail montrés à l'IA (en-têtes compris)
TOKENS_REPONSE = 300
TITRE_MAX = 200
LIEU_MAX = 300
NOTE_MAX = 1500
#: Priorités iCalendar (RFC 5545) : 1 la plus haute, 5 normale, 9 la plus basse.
PRIORITES = {"haute": 1, "normale": 5, "basse": 9}
_JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
_HEURE = re.compile(r"^\s*([01]?\d|2[0-3])\s*[:hH]\s*([0-5]\d)?\s*$")


# ─── Lecture de la réponse de l'IA (pur) ───────────────────────────────────────────────

def _texte(v: object, n: int) -> str | None:
    if not isinstance(v, str):
        return None
    # Le gras / l'italique Markdown que le modèle glisse parfois (« **mardi 6 janvier** ») se lirait tel quel
    # sur le téléphone : on le retire (vu le 03/12/2026 avec ministral-3:14b).
    t = re.sub(r"\*\*|__|(?<!\w)\*(?=\S)|(?<=\S)\*(?!\w)", "", v)
    t = re.sub(r"[ \t]+", " ", t).strip()
    return t[:n] or None


def _jour(v: object, aujourd_hui: date) -> str | None:
    """« AAAA-MM-JJ » plausible (de l'an dernier à dans trois ans), sinon None : une date hors de ces
    bornes est presque toujours une invention ou une année mal lue."""
    if not isinstance(v, str):
        return None
    try:
        d = date.fromisoformat(v.strip()[:10])
    except ValueError:
        return None
    if not (aujourd_hui.year - 1 <= d.year <= aujourd_hui.year + 3):
        return None
    return d.isoformat()


def _heure(v: object) -> str | None:
    """« 14:30 », « 9h », « 14 h 05 » → « HH:MM » ; sinon None."""
    if not isinstance(v, str):
        return None
    m = _HEURE.match(v)
    return f"{int(m.group(1)):02d}:{m.group(2) or '00'}" if m else None


def _plus_une_heure(hhmm: str) -> str:
    h, m = (int(x) for x in hhmm.split(":"))
    return "23:59" if h >= 23 else f"{h + 1:02d}:{m:02d}"


def lire_rdv(brut: str | None, *, objet: str | None, aujourd_hui: date) -> dict:
    """La proposition de RDV, valeurs locales (Europe/Paris) prêtes pour le formulaire. Ce qui manque ou
    ne se lit pas reste vide : la personne le saisit. PURE."""
    from utils.json_ia import lire_objet
    o = lire_objet(brut, strict=False) or {}
    jour = _jour(o.get("date"), aujourd_hui)
    heure = _heure(o.get("heure")) if jour else None
    heure_fin = _heure(o.get("heure_fin")) if heure else None
    if heure and (heure_fin is None or heure_fin <= heure):
        heure_fin = _plus_une_heure(heure)          # durée non dite : une heure, la personne ajuste
    return {
        "titre": _texte(o.get("titre"), TITRE_MAX) or (objet or "").strip()[:TITRE_MAX] or "Rendez-vous",
        "journee": bool(jour) and heure is None,
        "jour": jour, "jour_fin": jour,
        "heure": heure, "heure_fin": heure_fin,
        "lieu": _texte(o.get("lieu"), LIEU_MAX),
        "note": _texte(o.get("note"), NOTE_MAX),
        "trouve": jour is not None,
    }


def lire_tache(brut: str | None, *, objet: str | None, aujourd_hui: date) -> dict:
    """La proposition de tâche : titre, échéance (jour), priorité iCalendar, note. PURE."""
    from utils.json_ia import lire_objet
    o = lire_objet(brut, strict=False) or {}
    priorite = o.get("priorite")
    return {
        "titre": _texte(o.get("titre"), TITRE_MAX) or (objet or "").strip()[:TITRE_MAX] or "Tâche",
        "echeance": _jour(o.get("echeance"), aujourd_hui),
        "priorite": PRIORITES.get(priorite.strip().lower(), 0) if isinstance(priorite, str) else 0,
        "note": _texte(o.get("note"), NOTE_MAX),
        "trouve": bool(o),
    }


def ligne_source(objet: str | None, nom: str | None, adresse: str | None, recu: datetime | None) -> str:
    """La ligne ajoutée à la note : d'où vient ce RDV / cette tâche (lisible sur le téléphone). PURE."""
    qui = f"{nom} <{adresse}>" if nom and adresse else (nom or adresse or "expéditeur inconnu")
    quand = f", reçu le {recu.astimezone(FUSEAU):%d/%m/%Y}" if recu else ""
    return f"Depuis le mail « {(objet or '(sans objet)').strip()} » de {qui}{quand}."


def avec_source(note: str | None, source: str) -> str:
    return f"{note}\n\n{source}" if note else source


def aujourdhui_lisible(d: date) -> str:
    return f"{_JOURS[d.weekday()]} {d:%d/%m/%Y} ({d.isoformat()})"


_MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
         "novembre", "décembre")
_JOUR_ET_DATE = re.compile(r"\b(lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)\s+(\d{1,2})(?:er)?\s+"
                           r"(janvier|f[ée]vrier|mars|avril|mai|juin|juillet|ao[ûu]t|septembre|octobre|novembre|"
                           r"d[ée]cembre)\b", re.IGNORECASE)


def jour_incoherent(texte: str | None, jour_iso: str | None) -> str | None:
    """
    Le mail dit « mardi 6 janvier » alors que la date retenue, le 6 janvier, tombe un mercredi ? On le
    signale — l'erreur est dans le mail lui-même, et c'est elle qui fait rater un rendez-vous. Vérifié en
    CODE : un modèle de langue calcule mal les jours de la semaine (vu le 03/12/2026, date gardée sans
    rien dire). Seules comptent les mentions du même jour et du même mois que la date retenue. PURE.
    """
    if not texte or not jour_iso:
        return None
    d = date.fromisoformat(jour_iso)
    vrai = _JOURS[d.weekday()]
    for m in _JOUR_ET_DATE.finditer(texte):
        nom, numero, mois = m.group(1).lower(), int(m.group(2)), m.group(3).lower()
        mois = mois.replace("fevrier", "février").replace("aout", "août").replace("decembre", "décembre")
        if numero == d.day and _MOIS.index(mois) + 1 == d.month and nom != vrai:
            return (f"Le mail dit « {m.group(0)} », mais le {d.day} {_MOIS[d.month - 1]} {d.year} est un {vrai} : "
                    "vérifiez la date avant d'enregistrer.")
    return None


# ─── Proposition par l'IA LOCALE ────────────────────────────────────────────────────────

async def _appel_ollama(cle: str, prompt: str, modele: str) -> str:
    from services import prompts
    from services.ollama_service import OllamaService
    with prompts.usage_pour(cle):
        return await OllamaService().generate(prompt, model=modele, format="json", num_predict=TOKENS_REPONSE)


async def proposer(entetes: dict, quoi: str, *, objet: str | None, aujourd_hui: date | None = None,
                   appel=None) -> dict:
    """
    `{proposition, ia, motif, modele}` — `ia` faux quand l'IA n'a rien pu proposer (GECO refusé, muette) :
    la proposition est alors le formulaire vide, titre = objet du mail, et `motif` dit pourquoi. Jamais
    d'exception pour une IA défaillante : la personne complète à la main.
    """
    from services import prompts, runtime_config
    from services.mail.reponse import texte_pour_ia
    from services.ollama_service import est_geco

    if quoi not in CLES:
        raise ValueError(f"quoi inconnu : {quoi}")
    jour = aujourd_hui or datetime.now(FUSEAU).date()
    lire = lire_rdv if quoi == "rdv" else lire_tache
    vide = lire(None, objet=objet, aujourd_hui=jour)

    def sans_ia(motif: str) -> dict:
        return {"proposition": vide, "ia": False, "motif": motif, "modele": None}

    modele = runtime_config.model_for(USAGE_MODELE)
    if est_geco(modele):
        return sans_ia(f"L'usage « {USAGE_MODELE} » désigne un modèle GECO : un mail ne part jamais vers GECO. "
                       "Complétez à la main.")
    prompt = prompts.rendre_cadre(CLES[quoi], aujourdhui=aujourdhui_lisible(jour), mail=texte_pour_ia(entetes)[:TEXTE_MAX])
    try:
        brut = await (appel or _appel_ollama)(CLES[quoi], prompt, modele)
    except Exception as e:  # noqa: BLE001 — l'IA muette ne bloque pas : on saisit soi-même
        log.warning("Depuis un mail : IA sans réponse", quoi=quoi, erreur=str(e) or type(e).__name__)
        return sans_ia("L'IA locale n'a pas répondu : complétez à la main.")
    p = lire(brut, objet=objet, aujourd_hui=jour)
    if not p["trouve"]:
        motif = ("L'IA n'a pas trouvé de date dans ce mail : choisissez-la." if quoi == "rdv"
                 else "L'IA n'a rien pu lire de ce mail : complétez à la main.")
        return {"proposition": p, "ia": True, "motif": motif, "modele": modele}
    alerte = jour_incoherent(entetes.get("texte"), p.get("jour") or p.get("echeance"))
    return {"proposition": p, "ia": True, "motif": alerte, "modele": modele,
            "version_prompt": prompts.version_servie(CLES[quoi])}


# ─── Le lien mail → RDV / tâche ─────────────────────────────────────────────────────────

async def mail_a_moi(db, mail_id: str | None, utilisateur_id):
    """Le mail `mail_id` s'il est dans une boîte que je peux LIRE (la mienne, ou une boîte commune ouverte à
    moi) ; None si `mail_id` est vide. 404 sinon — vérifié AVANT d'écrire sur le serveur DAV, pour ne rien
    créer à moitié."""
    import uuid as _uuid

    from sqlalchemy import select

    from models.mail import MailMessage
    from services.erreurs_metier import Introuvable
    from services.mail import proprietaire
    if not mail_id:
        return None
    try:
        mid = _uuid.UUID(str(mail_id))
    except ValueError:
        raise Introuvable("Mail introuvable") from None
    m = (await db.execute(select(MailMessage).where(
        MailMessage.id == mid,
        MailMessage.compte_id.in_(proprietaire.boites_accessibles(utilisateur_id))))).scalar_one_or_none()
    if m is None:
        raise Introuvable("Mail introuvable")
    return m


def lier(db, utilisateur_id, mail, quoi: str, uid: str, *, propose: bool = False) -> None:
    """Garde le lien (dans la session de l'appelant, qui valide). `propose` : créé par le traitement automatique
    (étape 3), pas par un clic — l'écran le dit."""
    from models.mail import MailLien
    db.add(MailLien(utilisateur_id=utilisateur_id, mail_id=mail.id, quoi=quoi, uid=uid, objet=mail.objet,
                    expediteur=mail.expediteur, expediteur_nom=mail.expediteur_nom, propose=propose))


def lien_du_mail(mail) -> dict:
    """Le lien tel que l'API le rend, juste après la création (le mail est sous la main)."""
    return {"mail_id": str(mail.id), "objet": mail.objet, "expediteur": mail.expediteur,
            "expediteur_nom": mail.expediteur_nom, "propose": False}


def lien_dict(lien) -> dict:
    return {"mail_id": str(lien.mail_id) if lien.mail_id else None, "objet": lien.objet,
            "expediteur": lien.expediteur, "expediteur_nom": lien.expediteur_nom, "propose": bool(lien.propose)}


async def liens_par_uid(db, utilisateur_id, quoi: str, uids) -> dict[str, dict]:
    """{uid: lien_dict} pour les RDV / tâches de la liste affichée : une seule requête."""
    from sqlalchemy import select

    from models.mail import MailLien
    uids = [u for u in set(uids) if u]
    if not uids:
        return {}
    rows = (await db.execute(select(MailLien).where(
        MailLien.utilisateur_id == utilisateur_id, MailLien.quoi == quoi, MailLien.uid.in_(uids)))).scalars().all()
    return {r.uid: lien_dict(r) for r in rows}


async def liens_par_mail(db, mail_ids, utilisateur_id=None) -> dict[str, list[str]]:
    """{mail_id: ["rdv", "tache"]} pour les mails de la liste : la puce « 📅 / ✓ » dans Mes mails. Avec
    `utilisateur_id`, seulement SES liens : dans une boîte commune, chacun ne voit que ses RDV et ses tâches."""
    from sqlalchemy import select

    from models.mail import MailLien
    ids = list(mail_ids)
    if not ids:
        return {}
    out: dict[str, list[str]] = {}
    req = select(MailLien.mail_id, MailLien.quoi).where(MailLien.mail_id.in_(ids))
    if utilisateur_id is not None:
        req = req.where(MailLien.utilisateur_id == utilisateur_id)
    for mid, quoi in (await db.execute(req)).all():
        liste = out.setdefault(str(mid), [])
        if quoi not in liste:
            liste.append(quoi)
    return out
