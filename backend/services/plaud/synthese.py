"""
La synthèse d'une réunion PLAUD : chiffres clés, thèmes, décisions — chacun avec les passages d'où il vient.

- Une longue réunion est lue par MORCEAUX (notes), puis synthétisée : au-delà du contexte, Ollama couperait le début en silence.
- L'IA cite les numéros des passages ; un numéro qui n'existe pas est jeté.
- Un nombre ABSENT de la transcription est marqué « à vérifier » : l'IA peut en inventer, l'écran et le PDF le disent.
- Les étiquettes d'origine (« Participant 2 ») restent dans ce qui est enregistré : renommer ne redemande rien à l'IA.
"""

from __future__ import annotations

import asyncio
import hashlib
import re
import uuid
from datetime import datetime, timezone

from database import AsyncSessionLocal
from logger import get_logger
from models.plaud import PlaudEnregistrement
from services import carte_occupee, classement_echecs, prompts
from services.job_worker import JobContext, register
from services.plaud import documents, locuteurs
from services.plaud.documents import propre
from utils.contexte_ia import budget_documents
from utils.json_ia import lire_objet

log = get_logger(__name__)

SYNTHESE = "plaud_synthese"
PLAFOND, TOKENS_REPONSE, TOKENS_NOTES = 45_000, 4_096, 1_200
INDICATEURS_MAX, SECTIONS_MAX, POINTS_MAX, DECISIONS_MAX, RENVOIS_MAX = 6, 8, 10, 12, 4
TEXTE_MIN = 200   # en dessous, la transcription se lit plus vite que sa synthèse
_NOMBRE = re.compile(r"\d(?:[\d\s.,  ]*\d)?")


def empreinte(texte: str) -> str:
    return hashlib.sha256(texte.encode()).hexdigest()


# ─── Contrôler ce que rend l'IA (pur) ───────────────────────────────────────────────────────────────

def nombres(texte: str) -> set[str]:
    """Les nombres d'un texte, sans séparateur : « 451 000 », « 451.000 » et « 451000 » se valent."""
    return {re.sub(r"\D", "", m) for m in _NOMBRE.findall(texte)}


def _texte(v: object, maxi: int) -> str:
    v = str(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else v
    return " ".join(propre(v).replace("**", "").split())[:maxi]


def _renvois(v: object, nb: int) -> list[int]:
    lus = (int(x) for x in re.findall(r"\d{1,6}", str(v))) if isinstance(v, (list, int, str)) else ()
    return list(dict.fromkeys(n for n in lus if 1 <= n <= nb))[:RENVOIS_MAX]


def _objets(v: object, maxi: int) -> list[dict]:
    return [x for x in v if isinstance(x, dict)][:maxi] if isinstance(v, list) else []


def controler(brut: dict | None, transcription: str, nb_passages: int) -> dict:
    """La synthèse prête à enregistrer. Lève `ValueError` si l'IA n'a rien rendu d'utilisable."""
    connus = nombres(transcription)

    def verifie(*textes: str) -> bool:
        # « Participant 2 » n'est pas un chiffre de la réunion.
        sans = " ".join(re.sub(r"(?i)\b(?:participant|speaker|locuteur|intervenant)[ _]?\d+", "", t) for t in textes)
        return nombres(sans) <= connus

    brut = brut or {}
    indicateurs = []
    for x in _objets(brut.get("indicateurs"), INDICATEURS_MAX * 2):
        libelle, valeur, detail = _texte(x.get("libelle"), 80), _texte(x.get("valeur"), 30), _texte(x.get("detail"), 160)
        if libelle and valeur:
            indicateurs.append({"libelle": libelle, "valeur": valeur, "detail": detail,
                                "renvois": _renvois(x.get("passages"), nb_passages), "verifie": verifie(valeur, detail)})
    sections = []
    for s in _objets(brut.get("sections"), SECTIONS_MAX):
        points = []
        for p in _objets(s.get("points"), POINTS_MAX):
            titre, texte = _texte(p.get("titre"), 120), _texte(p.get("texte"), 800)
            if texte:
                points.append({"titre": titre, "texte": texte, "renvois": _renvois(p.get("passages"), nb_passages),
                               "verifie": verifie(titre, texte)})
        if points:
            sections.append({"titre": _texte(s.get("titre"), 120) or "À retenir", "points": points})
    if not sections:
        raise ValueError("L'IA n'a pas rendu de synthèse lisible.")
    decisions = []
    for d in _objets(brut.get("decisions"), DECISIONS_MAX):
        if texte := _texte(d.get("texte"), 400):
            decisions.append({"texte": texte, "renvois": _renvois(d.get("passages"), nb_passages), "verifie": verifie(texte)})
    accroche = _texte(brut.get("accroche"), 600)
    return {"accroche": accroche, "accroche_verifiee": verifie(accroche), "indicateurs": indicateurs[:INDICATEURS_MAX],
            "sections": sections, "decisions": decisions}


def nommee(synthese: dict | None, noms: dict[str, str]) -> dict | None:
    """La synthèse avec les noms choisis. Rien d'autre ne change."""
    def n(v):
        if isinstance(v, str):
            return locuteurs.nommer_prose(v, noms)
        if isinstance(v, list):
            return [n(x) for x in v]
        return {k: n(x) for k, x in v.items()} if isinstance(v, dict) else v
    if not synthese:
        return None
    contenu = ("accroche", "indicateurs", "sections", "decisions")
    return {k: n(v) if k in contenu else v for k, v in synthese.items()}


def a_jour(e: PlaudEnregistrement) -> bool:
    return bool(e.synthese and e.transcription and e.synthese.get("empreinte") == empreinte(e.transcription))


def en_markdown(s: dict) -> list[str]:
    """Les blocs du document de la GED (synthèse déjà nommée)."""
    def doute(x: dict) -> str:
        return "" if x.get("verifie", True) else " (chiffre à vérifier)"
    blocs = ["## Synthèse", s.get("accroche") or ""]
    if s.get("indicateurs"):
        blocs.append("\n".join(f"- **{i['libelle']}** : {i['valeur']}" + (f" — {i['detail']}" if i["detail"] else "") + doute(i)
                               for i in s["indicateurs"]))
    for sec in s.get("sections", []):
        blocs += [f"### {sec['titre']}", "\n".join(
            "- " + (f"**{p['titre']}** : " if p["titre"] else "") + p["texte"] + doute(p) for p in sec["points"])]
    if s.get("decisions"):
        blocs += ["### Décisions", "\n".join(f"- {d['texte']}{doute(d)}" for d in s["decisions"])]
    return [b for b in blocs if b]


# ─── Demander à l'IA ────────────────────────────────────────────────────────────────────────────────

def numeroter(passages: list[dict]) -> list[str]:
    return [f"[{i}] {p['cle'] + ' : ' if p['cle'] else ''}{p['texte']}" for i, p in enumerate(passages, 1)]


def morceaux(lignes: list[str], budget: int) -> list[str]:
    rendu, courant, taille = [], [], 0
    for x in lignes:
        if courant and taille + len(x) + 1 > budget:
            rendu.append("\n".join(courant))
            courant, taille = [], 0
        courant.append(x)
        taille += len(x) + 1
    return rendu + (["\n".join(courant)] if courant else [])


async def _demander(consigne: str, entete: str, donnee: str, modele: str, tokens: int, *, en_json: bool) -> str:
    from services.ollama_service import OllamaService, usage_ia
    with usage_ia("rapport"):
        return await OllamaService().generate(
            f"{entete}\n\n{prompts.encadrer_donnee(donnee, 'transcription')}", model=modele,
            system=prompts.texte_cadre(consigne), format="json" if en_json else None, num_predict=tokens)


async def produire(titre: str, transcription: str, modele: str, progres, arrete=lambda: False) -> dict:
    """Lit toute la transcription et rend la synthèse contrôlée. Lève `ValueError` si l'IA ne rend rien d'utilisable."""
    lues = locuteurs.passages(transcription)
    lignes = numeroter(lues)
    entete = f"Titre de l'enregistrement : {titre}"
    budget = budget_documents(PLAFOND, tokens_reponse=TOKENS_REPONSE, modele=modele,
                              texte_fixe=prompts.texte_cadre("plaud.synthese") + entete)
    lots = morceaux(lignes, budget)
    if len(lots) > 1:
        notes = []
        for i, lot in enumerate(lots):
            if arrete():
                raise asyncio.CancelledError
            await progres(5 + 70 * i // len(lots), f"Lecture de la réunion… partie {i + 1} / {len(lots)}")
            notes.append((await _demander("plaud.notes", f"{entete}\nPartie {i + 1} sur {len(lots)}.", lot, modele,
                                          TOKENS_NOTES, en_json=False)).strip())
        part = budget // len(notes)   # une très longue réunion : chaque partie garde sa place
        donnee = "\n\n".join(f"Partie {i} :\n{n[:part - 20]}" for i, n in enumerate(notes, 1))
    else:
        donnee = lots[0]
    for essai in (1, 2):
        if arrete():
            raise asyncio.CancelledError
        await progres(80, "Rédaction de la synthèse…")
        brut = await _demander("plaud.synthese", entete, donnee, modele, TOKENS_REPONSE, en_json=True)
        try:
            return controler(lire_objet(brut, strict=False), transcription, len(lues))
        except ValueError:
            log.warning("Synthèse PLAUD illisible", essai=essai, modele=modele, nb_chars=len(brut))
            if essai == 2:
                raise
    raise AssertionError("inatteignable")


@register(SYNTHESE)
async def handler_synthese(ctx: JobContext) -> dict:
    eid, modele = uuid.UUID(ctx.parametres["enregistrement_id"]), ctx.parametres["model"]
    async with AsyncSessionLocal() as db:
        e = await db.get(PlaudEnregistrement, eid)
        if e is None or not e.transcription:
            raise classement_echecs.EchecAttendu("Cet enregistrement n'a pas de transcription.")
        titre, transcription = e.titre, e.transcription
    try:
        s = await produire(titre, transcription, modele, ctx.report, lambda: ctx.cancelled)
    except asyncio.CancelledError:
        if ctx.cancelled:
            return {"message": "Synthèse annulée."}
        raise
    except ValueError as err:
        raise classement_echecs.EchecAttendu(f"{err} Relance la synthèse.") from err
    except Exception as err:
        if carte_occupee.delai_ia_depasse(err):
            raise carte_occupee.CarteOccupee(carte_occupee.SANS_DOUTE_OCCUPEE) from err
        raise
    async with AsyncSessionLocal() as db:
        e = await documents.verrouiller(db, eid)
        if e is None:
            raise classement_echecs.EchecAttendu("Cet enregistrement a été supprimé entre-temps.")
        # L'empreinte est celle du texte LU : s'il a changé pendant ce temps, l'écran dira que la synthèse est dépassée.
        e.synthese = {**s, "modele": modele, "faite_le": datetime.now(timezone.utc).isoformat(),
                      "empreinte": empreinte(transcription)}
        await documents.publier(db, eid, sans_version=True)
        await db.commit()
    return {"message": "Synthèse prête."}
