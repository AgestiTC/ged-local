"""
Grille d'analyse des offres — évaluation par l'IA (étape 14 bis : découpé de `grille_analyse.py`)
================================================================================================
Passages pertinents des documents d'un candidat, prompt, lecture de la réponse (avis + note) pour UN critère
et UN candidat. `grille_analyse` garde la lecture et l'écriture du classeur ; ses anciens noms d'évaluation
y restent accessibles (`__getattr__`).
"""
from __future__ import annotations

import json
import re

from logger import get_logger
from services.grille_analyse import (
    AVIS_ECHEC_IA,
    BUDGET_CRITERE,
    BUDGET_EXIGENCES,
    ESSAIS_EVALUATION,
    MAX_CHARS_PAR_DOC,
    NOTE_MAX_DEFAUT,
    TOKENS_AVIS_MAX,
    Critere,
    _norm,
    texte_bareme,
)
from services.ollama_service import ErreurGeco, avec_usage
from utils.contexte_ia import assembler_documents

log = get_logger(__name__)


def _mots_cles(texte: str) -> set[str]:
    return {m for m in re.findall(r"[a-z0-9]+", _norm(texte)) if len(m) >= 4 or m.isdigit()}


def _ordonner_documents(docs: list, indications: str) -> list:
    """Les pièces citées dans « Documents analysés » d'abord (recoupement des mots du nom)."""
    cles = _mots_cles(indications)
    if not cles:
        return list(docs)
    return sorted(docs, key=lambda d: -len(cles & _mots_cles(d.nom)))


def _contexte(docs: list, budget: int) -> str:
    return assembler_documents(
        docs, budget, entete=lambda d: f"\n--- {d.nom} ---\n", nettoyer=True,
        plafond_par_doc=MAX_CHARS_PAR_DOC, seuil=200,
        vide="(aucun texte exploitable dans les documents de ce candidat)",
    )


async def passages_pertinents(critere: Critere, docs: list, budget: int = BUDGET_CRITERE) -> str | None:
    """
    Les passages des documents du candidat les plus proches du critère (recherche sémantique
    sur les morceaux indexés, préfixe 1024-d). Un mémoire technique de 100 000 caractères ne
    tient pas dans le contexte : en prendre le début ratait les chapitres utiles. None si les
    vecteurs manquent (documents non vectorisés, Ollama indisponible) → repli sur `_contexte`.
    """
    from sqlalchemy import text

    from database import AsyncSessionLocal
    from services.search_service import embed_query
    from utils.vectors import matryoshka_prefix

    if not docs:
        return None
    requete = f"{critere.libelle}\n{critere.documents}"[:4000]
    vecteur = matryoshka_prefix(await embed_query(requete))
    if vecteur is None:
        return None
    noms = {str(d.id): d.nom for d in docs}
    qs = "[" + ",".join(str(v) for v in vecteur) + "]"
    try:
        async with AsyncSessionLocal() as db:
            rows = (await db.execute(text("""
                SELECT CAST(document_id AS TEXT), chunk_index, chunk_text
                FROM embeddings
                WHERE embedding_small IS NOT NULL AND document_id = ANY(CAST(:ids AS uuid[]))
                ORDER BY embedding_small <=> CAST(:qs AS vector)
                LIMIT 120
            """), {"qs": qs, "ids": list(noms)})).fetchall()
    except Exception as e:  # noqa: BLE001 — base sans pgvector (tests) ou colonne absente : repli
        log.warning("Grille : recherche de passages impossible", erreur=str(e) or type(e).__name__)
        return None
    if not rows:
        return None

    retenus, reste = [], budget
    for did, idx, extrait in rows:
        extrait = (extrait or "").strip()
        if not extrait or len(extrait) + 80 > reste:
            continue
        retenus.append((did, idx, extrait))
        reste -= len(extrait) + 80
    # Relus dans l'ordre des documents : des passages d'un même mémoire se lisent mieux à la suite.
    retenus.sort(key=lambda r: (noms.get(r[0], ""), r[1]))
    parts, courant = [], None
    for did, idx, extrait in retenus:
        if did != courant:
            parts.append(f"\n--- {noms.get(did, '?')} (extraits) ---")
            courant = did
        parts.append(f"[…] {extrait}")
    return "\n".join(parts)


# Une note écrite « 15/20 », « 15 / 20 », « 15,5 sur 20 », « Note : 15 »… Le 11/10/2026, un prompt
# d'utilisateur demandait « la note sous la forme 15/20 » : 8 notes sur 14 étaient perdues, la
# conversion directe en nombre échouant sur « 15/20 ».
_NOTE_TEXTE = re.compile(r"(-?\d+(?:[.,]\d+)?)\s*(?:/|sur)\s*(\d+(?:[.,]\d+)?)|(-?\d+(?:[.,]\d+)?)", re.I)


# Note écrite en TÊTE d'avis (« 15/20 — Délais garantis… ») : récupérable quand le champ note manque.
_NOTE_EN_TETE = re.compile(r"^\s*(?:note\s*:?\s*)?(\d+(?:[.,]\d+)?)\s*(?:/|sur)\s*(\d+(?:[.,]\d+)?)", re.I)


def _nombre(texte: str) -> float:
    return float(texte.replace(",", "."))


def _note(valeur: object, note_max: float = NOTE_MAX_DEFAUT) -> float | None:
    """
    Note bornée à [0, note_max]. Accepte un nombre, ou un texte « 15/20 » / « 15 sur 20 » / « 15 » ;
    une note donnée sur une AUTRE échelle (« 8/10 » pour une grille sur 20) est convertie.
    """
    if valeur is None or isinstance(valeur, bool):
        return None
    if isinstance(valeur, (int, float)):
        brut = float(valeur)
    else:
        m = _NOTE_TEXTE.search(str(valeur))
        if not m:
            return None
        if m.group(1):
            brut, echelle = _nombre(m.group(1)), _nombre(m.group(2))
            if echelle > 0 and echelle != note_max:
                brut = brut * note_max / echelle
        else:
            brut = _nombre(m.group(3))
    return round(max(0.0, min(note_max, brut)), 2)


def _note_depuis_avis(avis: str, note_max: float = NOTE_MAX_DEFAUT) -> float | None:
    """Note écrite au début de l'avis (« 15/20 — … »), ou None."""
    m = _NOTE_EN_TETE.match(avis or "")
    return _note(f"{m.group(1)}/{m.group(2)}", note_max) if m else None


def _nettoyer_avis(avis: str) -> str:
    """Avis lisible dans une cellule Excel : sans gras Markdown, sans lignes vides en série."""
    avis = avis.replace("\\n", "\n").replace("**", "")   # « \n » littéraux d'un JSON mal échappé
    lignes = [ligne.strip() for ligne in avis.splitlines()]
    propre: list[str] = []
    for ligne in lignes:
        if ligne or (propre and propre[-1]):
            propre.append(ligne)
    return "\n".join(propre).strip()


def _lire_reponse(reponse: str, note_max: float = NOTE_MAX_DEFAUT) -> tuple[str, float | None] | None:
    """
    Lit `{"avis": …, "note": …}`. Tolérant : le 01/10/2026, ministral-3 a rendu 6 avis sur 6
    avec des retours à la ligne BRUTS dans la chaîne (JSON strict invalide) — tout était jeté
    alors que le contenu était bon. `strict=False` les accepte ; à défaut (guillemets non
    échappés, réponse tronquée), les deux champs sont relevés à la main.
    """
    texte = reponse or ""
    data = None
    match = re.search(r"\{.*\}", texte, re.DOTALL)
    if match:
        try:
            data = json.loads(match.group(), strict=False)
        except json.JSONDecodeError:
            data = None
    if isinstance(data, dict):
        cles = {str(k).strip().lower(): v for k, v in data.items()}
        avis = str(cles.get("avis") or cles.get("justification") or cles.get("commentaire") or "")
        note = _note(cles.get("note", cles.get("score")), note_max)
        if not avis and note is None:
            # Réponse rangée SOUS LE NOM DU CRITÈRE (« {"Délais…": "15/20 — …"} ») : un prompt
            # d'utilisateur écrit pour le comparatif classique y pousse le modèle (11/10/2026 : un
            # candidat entier en échec). On prend la première valeur texte comme avis.
            avis = next((str(v) for v in data.values() if isinstance(v, str) and v.strip()), "")
    else:
        m_note = re.search(r'"note"\s*:\s*"?(-?\d+(?:[.,]\d+)?)', texte)
        m_avis = re.search(r'"avis"\s*:\s*"(.*?)"\s*,\s*"note"', texte, re.DOTALL)
        if m_avis:
            avis = m_avis.group(1)
        else:   # réponse coupée avant la note : on garde l'avis jusqu'où il va
            m_avis = re.search(r'"avis"\s*:\s*"(.*)', texte, re.DOTALL)
            avis = re.sub(r'"?\s*\}?\s*(```)?\s*$', "", m_avis.group(1)) if m_avis else ""
        note = _note(m_note.group(1), note_max) if m_note else None
    avis = _nettoyer_avis(avis)
    if note is None:
        note = _note_depuis_avis(avis, note_max)
    if not avis and note is None:
        return None
    return avis, note


@avec_usage("analyse")
async def evaluer_critere(
    candidat: str,
    critere: Critere,
    docs: list,
    instructions: str | None,
    model: str,
    ollama,
    contexte: str | None = None,
    note_max: float = NOTE_MAX_DEFAUT,
    exigences: str | None = None,
    bareme: list[dict] | None = None,
    causes: list[str] | None = None,
) -> tuple[str, float | None, bool]:
    """
    Rend `(avis, note sur note_max, ok)`. Échec → `(AVIS_ECHEC_IA, None, False)`, jamais une note inventée.
    `contexte` = passages déjà choisis (`passages_pertinents`) ; à défaut, début des pièces citées.
    `exigences` = passages des documents du marché (CCTP, règlement) sur ce critère : l'avis dit
    alors, exigence par exigence, si l'offre y répond.
    """
    if not contexte:
        budget = BUDGET_CRITERE - (BUDGET_EXIGENCES if exigences else 0)
        contexte = _contexte(_ordonner_documents(docs, critere.documents), budget)
    pieces = f"\nPièces à examiner en priorité :\n{critere.documents}\n" if critere.documents else ""
    bloc_exigences = (f"\nExigences du marché sur ce critère (extraits du CCTP / règlement de consultation) :\n"
                      f"{exigences}\n") if exigences else ""
    consigne_exigences = (
        "- Confronte l'offre aux exigences du marché ci-dessus : pour chacune, dis si l'offre y répond, "
        "y répond en partie, ou n'en dit rien. Une exigence non couverte pèse sur la note.\n"
    ) if exigences else ""
    consignes_utilisateur = f"\nConsignes de l'analyste : {instructions}\n" if instructions else ""
    bloc_bareme = (f"\nBarème de notation de la grille :\n{texte_bareme(bareme)}\n") if bareme else ""
    consigne_note = (
        f"- « note » : nombre de 0 à {note_max:g}, attribué selon le barème de la grille rappelé ci-dessus "
        "(une note entre deux niveaux est permise si l'offre est entre les deux).\n"
    ) if bareme else (
        f"- « note » : nombre de 0 à {note_max:g} (décimales autorisées) reflétant la qualité de l'offre sur CE critère.\n"
    )
    rappel_bareme = f"\nRappel du barème :\n{texte_bareme(bareme)}\n" if bareme else ""
    # Les consignes sont répétées APRÈS les documents : en cas de dépassement de contexte, Ollama
    # coupe le DÉBUT du prompt — ce qui a déjà vidé 1 220 enrichissements (16/09/2026).
    from services import prompts
    prompt = prompts.rendre_cadre(   # registre (prompts A3c)
        "grille.critere", candidat=candidat, libelle=critere.libelle, pieces=pieces, bloc_exigences=bloc_exigences,
        bloc_bareme=bloc_bareme, contexte=contexte, consigne_note=consigne_note.rstrip(),
        rappel_bareme=rappel_bareme, consigne_exigences=consigne_exigences,
        consignes_utilisateur=consignes_utilisateur, note_max=note_max)
    # La note d'abord : si la réponse est coupée (plafond de tokens), c'est l'avis qui s'arrête en
    # route, pas la note qui manque (01/10/2026 : avis de 3 300 caractères, note perdue).

    # Sortie JSON imposée + second essai : même défaut que celui corrigé dans le comparatif
    # (02/11/2026) — sans cela, un tirage sur deux pouvait finir en « Échec de l'IA ».
    from services import cause_echec_ia
    options = None
    for essai in range(1, ESSAIS_EVALUATION + 1):
        try:
            reponse = await ollama.generate(prompt, model=model, num_predict=TOKENS_AVIS_MAX, format="json",
                                            **({"options": options} if options else {}))
        except ErreurGeco:
            raise   # ErreurGeco : un refus définitif de GECO n'est jamais avalé (ni 2e essai : un renvoi renverrait le contenu)
        except Exception as e:  # noqa: BLE001 — appel KO : échec explicite ci-dessous
            cause = cause_echec_ia.cause_erreur(e)
            # Journal SANS nom de candidat ni contenu d'offre (confidentiel, 11/10/2026).
            log.warning("Grille : évaluation IA impossible", critere=critere.titre, cause=cause,
                        erreur=str(e) or type(e).__name__)
            if causes is not None:
                causes.append(cause)
            if cause == cause_echec_ia.BOUCLE and essai < ESSAIS_EVALUATION:
                options = cause_echec_ia.OPTIONS_ANTI_BOUCLE   # nouveau tirage qui pénalise la répétition
                continue
            return AVIS_ECHEC_IA, None, False
        lu = _lire_reponse(reponse, note_max)
        if lu:
            return lu[0] or AVIS_ECHEC_IA, lu[1], True
        cause = cause_echec_ia.cause_reponse(reponse)
        if causes is not None:
            causes.append(cause)
        log.warning("Grille : réponse IA inexploitable", critere=critere.titre, modele=model, essai=essai,
                    longueur=len(reponse or ""), json_ouvert="{" in (reponse or ""), cause=cause)
    return AVIS_ECHEC_IA, None, False


async def exigences_marche(critere: Critere, docs_marche: list) -> str | None:
    """
    Passages des documents du marché (CCTP, règlement…) les plus proches du critère — recherche
    sémantique, repli sur le début des pièces si les vecteurs manquent. None sans document du marché.
    """
    if not docs_marche:
        return None
    passages = await passages_pertinents(critere, docs_marche, budget=BUDGET_EXIGENCES)
    if passages:
        return passages
    texte = _contexte(docs_marche, BUDGET_EXIGENCES)
    return None if texte.startswith("(aucun texte") else texte
